from datetime import date, datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.driver.placements import router as placement_router
from app.driver.portal import router as portal_router
from app.driver.reports import router as reports_router
from app.driver.offline import router as offline_router
from app.driver.alerts import router as alerts_router
from app.driver.monitor import router as monitor_router
from app.driver.reviews import router as reviews_router
from app.driver.policy import LocationRule, require_driver_admin, require_enabled
from app.driver.registry import router as registry_router
from app.driver.retention import router as retention_router
from app.driver.trips import router as trips_router
from app.driver.transfers import apply_due, busy
from app.models.entities import DriverTransfer, Employee, Organization, RosterAssignment
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.tenant import require_active_organization
from app.services.audit_service import log_audit

from app.driver.outsourcing import fleet_only, router as outsourcing_router
from app.driver.files import router as file_router

router = APIRouter(prefix="/driver", tags=["Driver"])
router.include_router(file_router)
router.include_router(outsourcing_router)
router.include_router(placement_router)
router.include_router(portal_router)
router.include_router(reports_router)
router.include_router(registry_router)
router.include_router(retention_router)
router.include_router(trips_router, dependencies=[Depends(fleet_only)])
router.include_router(reviews_router, dependencies=[Depends(fleet_only)])
router.include_router(monitor_router)
router.include_router(offline_router, dependencies=[Depends(fleet_only)])
router.include_router(alerts_router)


@router.get("/organizations/{organization_id}")
async def status(
    organization_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    require_driver_admin(ctx, organization_id)
    org = await require_active_organization(db, organization_id)
    return {"enabled": org.driver_enabled}


@router.put("/organizations/{organization_id}/activation")
async def activate(
    organization_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenError("Hanya Super Admin dapat mengaktifkan layanan Driver")
    org = await require_active_organization(db, organization_id)
    await db.refresh(org, with_for_update=True)
    if not org.driver_enabled:
        org.driver_enabled = True
        await log_audit(
            db, ctx, action="driver.activated", resource_type="organization",
            organization_id=organization_id, resource_id=organization_id,
            before={"driver_enabled": False}, after={"driver_enabled": True}, request=request,
        )
        await db.commit()
    return {"enabled": True}


@router.put("/assignments/{assignment_id}/location")
async def configure_location(
    assignment_id: UUID,
    payload: LocationRule,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    duty = await db.get(RosterAssignment, assignment_id, with_for_update=True)
    if not duty or duty.service_line != "driver":
        raise NotFoundError("Penugasan Driver tidak ditemukan")
    require_driver_admin(ctx, duty.organization_id)
    await require_enabled(db, duty.organization_id)
    if duty.status != "assigned" or duty.planned_start <= datetime.now(timezone.utc):
        raise ConflictError("Penugasan sudah dimulai atau tidak aktif")
    before = duty.driver_location
    duty.driver_location = payload.model_dump()
    await log_audit(
        db, ctx, action="driver.location_updated", resource_type="roster_assignment",
        resource_id=duty.id, organization_id=duty.organization_id, request=request,
        before={"mode": (before or {}).get("mode", "free")}, after={"mode": payload.mode},
    )
    await db.commit()
    return payload


class TransferRequest(BaseModel):
    employee_ids: set[UUID] = Field(min_length=1, max_length=500)
    effective_date: date
    confirm: StrictBool = False


@router.post("/organizations/{organization_id}/transfers")
async def transfer(
    organization_id: UUID,
    payload: TransferRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    org = await require_active_organization(db, organization_id)
    now = datetime.now(timezone.utc)
    if payload.effective_date < now.astimezone(ZoneInfo(org.timezone)).date():
        raise ValidationError("Tanggal efektif tidak boleh mundur")
    ids = set(await db.scalars(select(Employee.id).where(
        Employee.organization_id == organization_id, Employee.id.in_(payload.employee_ids),
        Employee.service_line == "manpower", Employee.deleted_at.is_(None),
        Employee.status == "active", Employee.employment_status != "terminated",
    ).order_by(Employee.id).with_for_update()))
    if ids != payload.employee_ids:
        raise ValidationError("Pilih karyawan Manpower aktif dalam organisasi ini")
    if await db.scalar(select(DriverTransfer.employee_id).where(DriverTransfer.employee_id.in_(ids))):
        raise ConflictError("Perpindahan sudah dijadwalkan")
    active = await busy(db, organization_id, ids, now)
    if payload.confirm:
        for employee_id in sorted(ids):
            db.add(DriverTransfer(
                employee_id=employee_id, organization_id=organization_id,
                effective_date=payload.effective_date, requested_by=ctx.user.id,
            ))
        await log_audit(
            db, ctx, action="driver.transfer_scheduled", resource_type="organization",
            resource_id=organization_id, organization_id=organization_id, request=request,
            after={"employees": sorted(map(str, ids)), "effective_date": payload.effective_date.isoformat()},
        )
        await db.flush()
        await apply_due(db, org, now, ids)
        await db.commit()
    return {"confirmed": payload.confirm, "count": len(ids), "currently_busy": sorted(active),
            "effective_date": payload.effective_date}


@router.get("/organizations")
async def organizations(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    query = select(Organization.id, Organization.name, Organization.driver_enabled).where(
        Organization.deleted_at.is_(None), Organization.status == "active",
    )
    if not ctx.is_super_admin:
        allowed = [g.organization_id for g in ctx.all_grants if g.name == "hr_admin" and not g.office_id]
        if not allowed:
            raise ForbiddenError("Akses HR organisasi diperlukan")
        query = query.where(Organization.id.in_(allowed), Organization.driver_enabled.is_(True))
    return (await db.execute(query.order_by(Organization.name, Organization.id))).mappings().all()


@router.get("/organizations/{organization_id}/transfers")
async def transfer_candidates(
    organization_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    rows = await db.execute(select(
        Employee.id, Employee.employee_number, Employee.full_name, DriverTransfer.effective_date,
    ).outerjoin(DriverTransfer, (DriverTransfer.employee_id == Employee.id) &
                (DriverTransfer.organization_id == organization_id)).where(
        Employee.organization_id == organization_id, Employee.deleted_at.is_(None),
        Employee.service_line == "manpower", Employee.status == "active",
        Employee.employment_status != "terminated", DriverTransfer.applied_at.is_(None),
    ).order_by(Employee.full_name, Employee.id))
    return rows.mappings().all()


@router.get("/dashboard")
async def mobile_dashboard(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    from app.driver.dashboard import dashboard

    return await dashboard(db, ctx)
