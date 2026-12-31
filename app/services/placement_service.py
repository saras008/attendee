"""Snapshots preserve past placements while employee_offices remains the live projection."""

import asyncio
import logging
from datetime import datetime, time

from sqlalchemy import select

from app.attendance.schemas import PolicyPreview
from app.attendance.services.policy_versions import effective_layers
from app.core.database import AsyncSessionLocal
from app.core.device_sessions import eligible_users
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceRecord,
    BkoAssignment,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    EmployeeScheduleAssignment,
    EmployeeShiftAssignment,
    Office,
    Organization,
    PlacementChange,
    RosterAssignment,
    ShiftRotationAssignment,
    User,
    utcnow,
)
from app.permissions.dependencies import get_tenant_context
from app.services import employment_access
from app.services.audit_service import log_audit

logger = logging.getLogger(__name__)


async def locations(db, person):
    rows = await db.execute(
        select(Office.id, Office.name, EmployeeOffice.is_primary)
        .join(EmployeeOffice, Office.id == EmployeeOffice.office_id)
        .where(
            EmployeeOffice.organization_id == person.organization_id,
            Office.organization_id == person.organization_id,
            EmployeeOffice.employee_id == person.id,
        )
        .order_by(Office.id)
    )
    return [{"id": str(site), "name": name, "primary": primary} for site, name, primary in rows]


async def snapshot(db, person, actor, kind):
    db.add(
        PlacementChange(
            organization_id=person.organization_id,
            employee_id=person.id,
            actor_id=actor,
            kind=kind,
            effective_at=utcnow(),
            state="applied",
            locations=await locations(db, person),
        )
    )


async def authorized(db, ctx, employee_id):
    ctx.assert_read_only()
    person = await db.scalar(
        select(Employee)
        .where(Employee.id == employee_id, Employee.deleted_at.is_(None))
        .with_for_update()
    )
    if not person:
        raise NotFoundError("Karyawan tidak ditemukan")
    org_id = person.organization_id
    if not ctx.can_manage_organization(org_id) or not (
        ctx.is_super_admin
        or any(
            g.name == "hr_admin" and g.organization_id == org_id and g.office_id is None
            for g in ctx.grants
        )
    ):
        raise ForbiddenError("Perlu akses HR organisasi")
    return person


def timeline(person):
    return select(PlacementChange).where(
        PlacementChange.employee_id == person.id,
        PlacementChange.organization_id == person.organization_id,
    )


async def impact(db, person, target, day):
    org = await db.get(Organization, person.organization_id)
    if (
        org.deleted_at
        or org.status != "active"
        or person.status != "active"
        or person.employment_status == "terminated"
    ):
        raise ValidationError("Organisasi atau profil tidak aktif")
    if person.service_line == "driver":
        raise ValidationError("Gunakan alur penempatan kontrak Driver")
    office = await db.scalar(
        select(Office)
        .where(
            Office.organization_id == org.id,
            Office.id == target,
            Office.deleted_at.is_(None),
            Office.status == "active",
        )
        .with_for_update(read=True)
    )
    if not office:
        raise ValidationError("Lokasi tujuan tidak aktif atau di luar organisasi")
    previous = await db.scalar(
        timeline(person)
        .where(PlacementChange.state == "applied")
        .order_by(
            PlacementChange.effective_at.desc(),
            PlacementChange.recorded_at.desc(),
            PlacementChange.id.desc(),
        )
        .limit(1)
    )
    current = await locations(db, person)
    primary = next((site for site in current if site["primary"]), None)
    if not primary or primary["id"] == str(target):
        raise ValidationError("Pilih lokasi berbeda dari lokasi utama yang sudah ditetapkan")
    duties = (
        await db.execute(
            select(
                RosterAssignment.id,
                RosterAssignment.bko_assignment_id,
                RosterAssignment.office_id,
                RosterAssignment.updated_at,
            )
            .where(
                RosterAssignment.organization_id == org.id,
                RosterAssignment.employee_id == person.id,
                RosterAssignment.duty_date >= day,
                RosterAssignment.status.in_(("assigned", "checked_in")),
            )
            .order_by(RosterAssignment.id)
        )
    ).all()
    patterns = []
    for model in (EmployeeScheduleAssignment, EmployeeShiftAssignment, ShiftRotationAssignment):
        rows = await db.execute(
            select(model.id, model.effective_from, model.effective_until)
            .where(
                model.organization_id == org.id,
                model.employee_id == person.id,
                model.effective_until >= day,
            )
            .order_by(model.id)
        )
        patterns.extend(f"{key}:{start}:{end}" for key, start, end in rows)
    cells = await db.execute(
        select(EmployeeDailyShift.id, EmployeeDailyShift.updated_at)
        .where(
            EmployeeDailyShift.organization_id == org.id,
            EmployeeDailyShift.employee_id == person.id,
            EmployeeDailyShift.work_date >= day,
        )
        .order_by(EmployeeDailyShift.id)
    )
    bko = await db.scalars(
        select(BkoAssignment.id).where(
            BkoAssignment.organization_id == org.id,
            BkoAssignment.status == "active",
            BkoAssignment.duty_date >= day,
            (BkoAssignment.replaces_employee_id == person.id)
            | (BkoAssignment.replacement_employee_id == person.id),
        )
    )
    bko_ids = set(bko) | {row.bko_assignment_id for row in duties if row.bko_assignment_id}
    records = (
        await db.execute(
            select(
                AttendanceRecord.id,
                AttendanceRecord.actual_check_out,
                AttendanceRecord.actual_check_in,
                AttendanceRecord.status,
            )
            .where(
                AttendanceRecord.organization_id == org.id,
                AttendanceRecord.employee_id == person.id,
                (
                    (AttendanceRecord.actual_check_in.is_not(None))
                    & (AttendanceRecord.actual_check_out.is_(None))
                )
                | (AttendanceRecord.status == "pending_review"),
            )
            .order_by(AttendanceRecord.id)
        )
    ).all()
    policies = await effective_layers(
        db, org.id, PolicyPreview(office_id=target, position_id=person.position_id, on_date=day)
    )
    if person.user_id:
        await db.get(User, person.user_id, with_for_update=True)
    rights = await employment_access.scopes(db, person)
    grants = [g["id"] for g in rights if g["office"] == primary["id"]]
    manager = await db.scalar(
        select(Employee.full_name).where(
            Employee.organization_id == org.id, Employee.id == person.manager_id
        )
    )
    return {
        "effective_on": day.isoformat(),
        "previous_change": str(previous.id) if previous else None,
        "target_id": str(target),
        "from": primary,
        "to": office.name,
        "timezone": org.timezone,
        "current": current,
        "manager": manager,
        "manager_id": str(person.manager_id),
        "service": person.service_line,
        "profile_version": person.updated_at.isoformat(),
        "target_version": office.updated_at.isoformat(),
        "policies": [f"{row.code} v{row.version}" for row in policies],
        "policy_ids": [str(row.id) for row in policies],
        "duties": [f"{row.id}:{row.updated_at.isoformat()}" for row in duties],
        "bko": len(bko_ids),
        "bko_ids": sorted(map(str, bko_ids)),
        "patterns": patterns,
        "daily": [f"{key}:{updated.isoformat()}" for key, updated in cells],
        "replacement": sum(str(row.office_id) == primary["id"] for row in duties),
        "open": sum(
            row.actual_check_in is not None and row.actual_check_out is None for row in records
        ),
        "pending": sum(row.status == "pending_review" for row in records),
        "records": [str(row.id) for row in records],
        "access_before": rights,
        "access_after": [g for g in rights if g["id"] not in grants],
        "old_grants": [str(item) for item in grants],
    }


async def apply(db, person, change):
    old = await db.get(EmployeeOffice, (person.id, change.impact["from"]["id"]))
    await employment_access.remove_site(db, person, old.office_id, change.actor_id)
    await db.delete(old)
    await db.flush()
    destination = await db.get(EmployeeOffice, (person.id, change.target_id))
    if destination:
        destination.is_primary = True
    else:
        db.add(
            EmployeeOffice(
                employee_id=person.id,
                organization_id=person.organization_id,
                office_id=change.target_id,
                is_primary=True,
            )
        )
    await db.flush()
    change.locations = await locations(db, person)
    change.state = "applied"
    await audit(db, change, change.actor_id)


async def audit(db, change, actor):
    await log_audit(
        db,
        None,
        organization_id=change.organization_id,
        actor_id=actor,
        action="placement." + change.state,
        resource_type="employee",
        resource_id=change.employee_id,
        after={
            "change_id": str(change.id),
            "office_id": str(change.target_id),
            "effective_at": change.effective_at.isoformat(),
        },
    )


async def schedule(db, ctx, person, body):
    now = utcnow()
    details = await impact(db, person, body.office_id, body.effective_on)
    zone = local_zone(details["timezone"])
    today = now.astimezone(zone).date()
    if body.effective_on < today:
        raise ValidationError("Mutasi tidak dapat berlaku surut")
    if body.preview is None:
        return details
    if body.preview != details:
        raise ConflictError("Dampak berubah, periksa ulang")
    if await db.scalar(timeline(person).where(PlacementChange.state == "scheduled")):
        raise ConflictError("Masih ada mutasi terjadwal")
    immediate = today == body.effective_on
    if immediate and details["open"]:
        raise ConflictError("Selesaikan kehadiran terbuka terlebih dahulu")
    await employment_access.review_removal(db, ctx, person, details["from"]["id"], details)
    change = PlacementChange(
        organization_id=person.organization_id,
        employee_id=person.id,
        actor_id=ctx.user.id,
        target_id=body.office_id,
        kind="transfer",
        state="scheduled",
        impact=details,
        locations=[],
        effective_at=now if immediate else datetime.combine(body.effective_on, time.min, zone),
    )
    db.add(change)
    await db.flush()
    if immediate:
        await apply(db, person, change)
    else:
        await audit(db, change, ctx.user.id)
    return {"id": change.id, "state": change.state}


async def execute_due(db, change_id, now):
    change = await db.scalar(
        select(PlacementChange)
        .where(
            PlacementChange.id == change_id,
            PlacementChange.state == "scheduled",
            PlacementChange.effective_at <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if not change:
        return
    try:
        user = await db.scalar(eligible_users().where(User.id == change.actor_id))
        if not user:
            raise ForbiddenError("Akun pengaju tidak aktif")
        ctx = await get_tenant_context(user, db)
        person = await authorized(db, ctx, change.employee_id)
        day = change.effective_at.astimezone(local_zone(change.impact["timezone"])).date()
        current = await impact(db, person, change.target_id, day)
        if current != change.impact or current["open"]:
            raise ConflictError("Perlu tinjauan ulang")
    except AppError:
        change.state = "review"
        await audit(db, change, change.actor_id)
        return
    await apply(db, person, change)


async def run_periodically():
    while True:
        try:
            now = utcnow()
            async with AsyncSessionLocal() as db:
                ids = list(
                    await db.scalars(
                        select(PlacementChange.id)
                        .where(
                            PlacementChange.state == "scheduled",
                            PlacementChange.effective_at <= now,
                        )
                        .order_by(PlacementChange.effective_at)
                        .limit(100)
                    )
                )
            for change_id in ids:
                try:
                    async with AsyncSessionLocal.begin() as db:
                        await execute_due(db, change_id, now)
                except Exception:  # noqa: BLE001 - retry independently without leaking database errors
                    logger.error(
                        "Placement transaction failed", extra={"change_id": str(change_id)}
                    )
        except Exception:  # noqa: BLE001 - keep polling after database recovery
            logger.error("Placement queue unavailable")
        await asyncio.sleep(30)
