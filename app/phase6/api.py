from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context, require_org_admin
from app.phase6 import dashboard_summary, services
from app.phase6.schemas import (
    AdminUserCreate, AdminUserPasswordReset, AdminUserStatusUpdate, DashboardResponse,
    AdminUserRolesUpdate, DashboardSummaryResponse, GovernanceReportResponse, PermissionResponse,
    RoleItem, SystemHealthResponse, UserListItem,
)
from app.schemas.common import PaginatedResponse

router = APIRouter()


@router.get("/auth/permissions", response_model=PermissionResponse)
async def permissions(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await services.permissions_payload(db, ctx)


@router.get("/admin/dashboard/summary", response_model=DashboardSummaryResponse)
async def summary_dashboard(
    office_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    service_line: str | None = Query(default=None, pattern="^(security|cleaning|manpower)$"),
    days: int = Query(default=7, ge=7, le=30),
    activity_page: int | None = Query(default=None, ge=1),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await dashboard_summary.summary(
        db, ctx, office_id=office_id, days=days, organization_id=organization_id, service_line=service_line,
        activity_page=activity_page,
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
