from datetime import date
from typing import Literal
from uuid import UUID

from datetime import datetime, timezone
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.models.entities import AttendanceRecord, ReportOvertimeRequest
from app.core.exceptions import ConflictError, ValidationError
from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context, require_org_admin
from app.phase6.periods import require_open
from app.phase6 import editions, report_files, dashboard_summary, report_modes, reports, services
from app.phase6.schemas import (
    AdminUserCreate, AdminUserPasswordReset, AdminUserStatusUpdate, DashboardResponse,
    AdminUserRolesUpdate, DashboardSummaryResponse, GovernanceReportResponse, PermissionResponse,
    ReportResponse, RoleItem, SystemHealthResponse, UserListItem,
)
from app.schemas.common import PaginatedResponse
from app.services.audit_service import log_audit

router = APIRouter()
router.include_router(editions.router)
router.include_router(report_files.router)


class AttendanceReportParams:
    def __init__(
        self,
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
        group_by: Literal["day", "month", "employee", "department", "office", "status"] = Query(default="day"),
        organization_id: UUID | None = Query(default=None),
        office_id: UUID | None = Query(default=None),
        department_id: UUID | None = Query(default=None),
        employee_id: UUID | None = Query(default=None),
        attendance_status: Literal["present", "late", "pending_review", "rejected", "absent", "corrected"] | None = Query(default=None),
        approval_status: Literal["not_required", "pending", "approved", "rejected", "not_applicable"] | None = Query(default=None),
    ):
        self.date_from = date_from
        self.date_to = date_to
        self.group_by = group_by
        self.organization_id = organization_id
        self.office_id = office_id
        self.department_id = department_id
        self.employee_id = employee_id
        self.attendance_status = attendance_status
        self.approval_status = approval_status


@router.get("/auth/permissions", response_model=PermissionResponse)
async def permissions(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await services.permissions_payload(db, ctx)


@router.get("/admin/dashboard/summary", response_model=DashboardSummaryResponse, response_model_exclude_unset=True)
async def summary_dashboard(
    office_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    service_line: str | None = Query(default=None, pattern="^(security|cleaning|manpower)$"),
    days: int = Query(default=7, ge=7, le=30),
    activity_page: int | None = Query(default=None, ge=1),
    target_date: date | None = Query(default=None),
    section: Literal["all", "live", "queue", "trends"] = Query(default="all"),
    sections: str | None = Query(default=None),
    roster_page: int | None = Query(default=None, ge=1),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await dashboard_summary.summary(
        db, ctx, office_id=office_id, days=days, organization_id=organization_id, service_line=service_line,
        activity_page=activity_page, target_date=target_date, section=section,
        sections=sections, roster_page=roster_page,
    )


@router.get("/admin/dashboard", response_model=DashboardResponse)
async def dashboard(
    organization_id: UUID | None = Query(default=None),
    office_id: UUID | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await services.dashboard_payload(
        db, ctx,
        organization_id=organization_id, office_id=office_id,
        date_from=date_from, date_to=date_to,
    )


@router.get("/admin/system-health", response_model=SystemHealthResponse)
async def system_health(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenError("Super admin permission required")
    return await services.system_health_payload(db)

@router.get("/reports/governance", response_model=GovernanceReportResponse)
async def governance_report(
    organization_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await services.governance_report_payload(
        db, ctx, organization_id=organization_id
    )


async def _audited_attendance_report(
    request: Request, params: AttendanceReportParams, ctx: TenantContext, db: AsyncSession, *, action: str, include_detail: bool = False,
):
    report_modes.assert_report_read(ctx)
    rights = report_modes.report_permissions(ctx)
    if action == "reports.attendance_exported" and not rights["reports.export"]:
        raise ForbiddenError("Ekspor laporan tidak diizinkan")
    if not rights["reports.personal_detail"] and (
        params.group_by in {"employee", "department"} or params.employee_id or params.department_id
        or params.approval_status
    ):
        raise ForbiddenError("Hanya ringkasan agregat yang diizinkan")
    payload = await reports.attendance_report(
        db, ctx,
        date_from=params.date_from, date_to=params.date_to, group_by=params.group_by,
        organization_id=params.organization_id, office_id=params.office_id,
        department_id=params.department_id, employee_id=params.employee_id,
        attendance_status=params.attendance_status, approval_status=params.approval_status,
        include_detail=include_detail and rights["reports.personal_detail"],
    )
    await log_audit(
        db, ctx, action=action, resource_type="report",
        after={"format": request.query_params.get("format", "csv") if action == "reports.attendance_exported" else "json",
               "detail": payload.get("detail") is not None, "group_by": params.group_by, "date_from": str(payload["date_from"]),
               "date_to": str(payload["date_to"])},
        request=request,
    )
    await db.commit()  # audit log
    return payload


@router.get("/reports/attendance", response_model=ReportResponse)
async def attendance_report(
    request: Request,
    include_detail: bool = Query(default=False),
    params: AttendanceReportParams = Depends(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await _audited_attendance_report(
        request, params, ctx, db, action="reports.attendance_viewed", include_detail=include_detail,
    )


@router.get("/reports/attendance/export")
async def attendance_report_export(
    request: Request,
    file_format: Literal["csv", "xlsx"] = Query(default="csv", alias="format"),
    params: AttendanceReportParams = Depends(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    payload = await _audited_attendance_report(
        request, params, ctx, db, action="reports.attendance_exported", include_detail=file_format == "xlsx",
    )
    if file_format == "xlsx":
        from starlette.concurrency import run_in_threadpool
        from app.phase6.report_excel import render
        content = await run_in_threadpool(render, payload, vars(params))
        name = f"laporan-kehadiran-{payload['date_from']}-{payload['date_to']}.xlsx"
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"},
        )
    filename = f"laporan-kehadiran-{payload['date_from']}-{payload['date_to']}.csv"
    return Response(
        content=reports.attendance_csv(payload),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/users", response_model=PaginatedResponse[UserListItem])
async def list_users(
    pagination: PaginationParams = Depends(),
    search: str | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    office_id: UUID | None = Query(default=None),
    work_office_id: UUID | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    service_line: Literal["security", "cleaning", "manpower"] | None = None,
    device_bound: bool | None = None,
    access_scope: Literal["single_site", "multiple_sites", "organization"] | None = None,
    last_login: Literal["unrecorded", "30", "60", "90"] | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await services.list_users(
        db, ctx,
        page=pagination.page, page_size=pagination.page_size,
        search=search, organization_id=organization_id, office_id=office_id, work_office_id=work_office_id,
        role=role, is_active=is_active, service_line=service_line, device_bound=device_bound,
        access_scope=access_scope, last_login=last_login,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=(total + pagination.page_size - 1) // pagination.page_size,
    )


@router.post("/admin/users", response_model=UserListItem, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: AdminUserCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await services.create_user_account(db, ctx, payload, request)
    await db.commit()
    return item


@router.patch("/admin/users/{user_id}/status", response_model=UserListItem)
async def update_user_status(
    user_id: UUID,
    payload: AdminUserStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await services.update_user_status(db, ctx, user_id, payload.is_active, request)
    await db.commit()
    return item


@router.get("/admin/users/{user_id}/role-history")
async def user_role_history(
    user_id: UUID, pagination: PaginationParams = Depends(),
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    items, total = await services.user_role_history(db, ctx, user_id, page=pagination.page, page_size=pagination.page_size)
    size = pagination.page_size
    return PaginatedResponse(items=items, total=total, page=pagination.page,
                             page_size=size, pages=(total + size - 1) // size)


@router.patch("/admin/users/{user_id}/roles", response_model=UserListItem)
async def replace_user_roles(
    user_id: UUID,
    payload: AdminUserRolesUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await services.replace_user_roles(db, ctx, user_id, payload.roles, request,
                                            reason=payload.reason, expected_grant_ids=payload.expected_grant_ids)
    await db.commit()
    return item


@router.post("/admin/users/{user_id}/reset-password", response_model=UserListItem)
async def reset_user_password(
    user_id: UUID,
    payload: AdminUserPasswordReset,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await services.reset_user_password(db, ctx, user_id, payload.new_password, request)
    await db.commit()
    return item


@router.delete("/admin/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await services.delete_user_account(db, ctx, user_id, request)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/roles", response_model=list[RoleItem])
async def list_roles(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await services.list_roles(db)


@router.get("/employees/{employee_id}/account")
async def get_account(
    employee_id: UUID,
    ctx: TenantContext = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
):
    return await services.get_account(db, ctx, employee_id)


class OvertimeAction(BaseModel):
    action: Literal["request", "approve", "reject"]
    minutes: int = Field(strict=True, ge=0)


@router.post("/reports/overtime/{record_id}")
async def overtime_action(
    record_id: UUID, payload: OvertimeAction, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    ctx.assert_read_only()
    rights = report_modes.report_permissions(ctx)
    if not rights["reports.personal_detail"] or (payload.action != "request" and not rights["reports.approve"]):
        raise ForbiddenError("Akses lembur ditolak")
    row = await db.scalar(select(AttendanceRecord).where(
        AttendanceRecord.id == record_id,
        AttendanceRecord.employee_id.in_(services.report_employee_ids(ctx)),
    ).with_for_update())
    if not row or not ctx.can_access_office(row.organization_id, row.office_id):
        raise ForbiddenError("Di luar cakupan laporan")
    await require_open(db, row.office_id, row.attendance_date, payroll_only=True)
    if payload.action != "reject" and (
        not row.actual_check_in or not row.actual_check_out or row.assignment_review_required
        or row.approval_status in ("pending", "rejected") or row.attendance_status not in ("present", "late")
        or not 0 < payload.minutes <= row.overtime_minutes
    ):
        raise ValidationError("Periksa status absensi dan batas menit lembur")
    item = await db.get(ReportOvertimeRequest, record_id)
    if payload.action == "request":
        if item:
            raise ConflictError("Lembur sudah diajukan")
        item = ReportOvertimeRequest(record_id=record_id, requested_by=ctx.user.id,
                                     requested_minutes=payload.minutes, status="pending")
        db.add(item)
    else:
        if not item or item.status != "pending":
            raise ConflictError("Tidak ada pengajuan aktif")
        if item.requested_by == ctx.user.id or ctx.employee_id == row.employee_id:
            raise ForbiddenError("Keputusan memerlukan pemeriksa lain")
        if payload.minutes > item.requested_minutes or (payload.action == "reject" and payload.minutes):
            raise ValidationError("Jumlah menit tidak valid")
        item.approved_minutes = payload.minutes
        item.status = "approved" if payload.action == "approve" else "rejected"
        item.decided_at = datetime.now(timezone.utc)
        item.decided_by = ctx.user.id
    result = {"status": item.status, "minutes": payload.minutes}
    await log_audit(db, ctx, action="reports.overtime_" + item.status, resource_type="attendance_record",
                    resource_id=row.id, organization_id=row.organization_id, after=result, request=request)
    await db.commit()
    return result

@router.get("/reports/operations")
async def operations_report(
    request: Request, date_from: date | None = None, date_to: date | None = None,
    organization_id: UUID | None = None, office_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    from app.phase6.operations import operations
    report_modes.assert_report_read(ctx)
    start, end = reports.resolve_date_range(date_from, date_to)
    result = await operations(db, ctx, start, end, organization_id, office_id)
    await log_audit(db, ctx, action="reports.operations_viewed", resource_type="report",
                    after={"date_from": str(start), "date_to": str(end), "bko": len(result["bko"])}, request=request)
    await db.commit()
    return result



@router.post("/reports/bko/{assignment_id}/confirm")
async def confirm_bko(
    assignment_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    from app.models.entities import BkoAssignment, RosterAssignment
    ctx.assert_read_only()
    if not report_modes.report_permissions(ctx)["reports.approve"]:
        raise ForbiddenError("Konfirmasi BKO memerlukan izin pemeriksa")
    item = await db.scalar(select(BkoAssignment).join(RosterAssignment, RosterAssignment.bko_assignment_id == BkoAssignment.id)
        .where(BkoAssignment.id == assignment_id, RosterAssignment.status.notin_(("cancelled", "replaced")),
               RosterAssignment.employee_id == BkoAssignment.replacement_employee_id,
               RosterAssignment.office_id == BkoAssignment.office_id,
               RosterAssignment.organization_id == BkoAssignment.organization_id,
               RosterAssignment.employee_id.in_(services.report_employee_ids(ctx))).with_for_update())
    if not item or not ctx.can_access_office(item.organization_id, item.office_id) or item.created_by == ctx.user.id:
        raise ForbiddenError("Perlu pemeriksa lain dalam cakupan BKO")
    await require_open(db, item.office_id, item.duty_date, payroll_only=True)
    if item.status == "cancelled" or (item.metadata_json or {}).get("confirmed_at"):
        raise ConflictError("BKO telah dibatalkan atau dikonfirmasi")
    decision = {"confirmed_at": datetime.now(timezone.utc).isoformat(), "confirmed_by": str(ctx.user.id)}
    item.metadata_json = {**(item.metadata_json or {}), **decision}
    await log_audit(db, ctx, action="reports.bko_confirmed", resource_type="bko_assignment",
                    resource_id=item.id, organization_id=item.organization_id, after=decision, request=request)
    await db.commit()
    return decision
