"""Apply due transfers at a duty boundary, never in the middle of a shift."""
import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.driver.reminders import queue_expiry, queue_trip_alerts, queue_open_duties
from app.models.entities import AttendanceRecord, DriverTransfer, Employee, Organization, RosterAssignment
from app.services.audit_service import log_audit


async def busy(db, org_id, ids, now):
    opened = select(AttendanceRecord.employee_id).where(
        AttendanceRecord.organization_id == org_id, AttendanceRecord.employee_id.in_(ids),
        AttendanceRecord.actual_check_in.is_not(None), AttendanceRecord.actual_check_out.is_(None),
        AttendanceRecord.status != "rejected",
    )
    current = select(RosterAssignment.employee_id).where(
        RosterAssignment.organization_id == org_id, RosterAssignment.employee_id.in_(ids),
        RosterAssignment.planned_start <= now, RosterAssignment.planned_end > now,
        RosterAssignment.status.in_(("assigned", "checked_in")),
    )
    return set(await db.scalars(opened.union(current)))


async def apply_due(db, org, now, ids=None):
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    rows = (await db.execute(
        select(DriverTransfer, Employee)
        .join(Employee, Employee.id == DriverTransfer.employee_id)
        .where(Employee.id.in_(ids) if ids is not None else True)
        .where(DriverTransfer.organization_id == org.id, Employee.organization_id == org.id,
               DriverTransfer.applied_at.is_(None), DriverTransfer.effective_date <= today,
               Employee.service_line == "manpower", Employee.deleted_at.is_(None),
               Employee.status == "active", Employee.employment_status != "terminated")
        .order_by(Employee.id).with_for_update(skip_locked=True)
    )).all()
    if not rows:
        return
    active = await busy(db, org.id, [e.id for _, e in rows], now)
    for transfer, employee in rows:
        if employee.id in active:
            continue
        employee.service_line = "driver"
        transfer.applied_at = now
        await log_audit(
            db, None, action="driver.transfer_applied", resource_type="employee",
            resource_id=employee.id, organization_id=org.id, actor_id=transfer.requested_by,
            before={"service_line": "manpower"}, after={"service_line": "driver"},
        )


async def run(session_factory=AsyncSessionLocal):
    failed = False
    async with session_factory() as db:
        orgs = list(await db.scalars(select(Organization).where(
            Organization.driver_enabled.is_(True), Organization.status == "active",
            Organization.deleted_at.is_(None),
        )))
        org_ids = [org.id for org in orgs]
    for org_id in org_ids:
        try:
            async with session_factory() as db:
                org = await db.get(Organization, org_id)
                if org and org.driver_enabled and not org.deleted_at and org.status == "active":
                    now = datetime.now(timezone.utc)
                    await apply_due(db, org, now)
                    from app.driver.placements import apply_placements
                    from app.driver.portal import remind
                    await apply_placements(db, org, now)
                    await remind(db, org, now)
                    if org.driver_outsourcing:
                        from app.driver.reminders import contract_expiry
                        from app.driver.operations import process
                        await contract_expiry(db, org, now)
                        await process(db, org, now)
                    await queue_expiry(db, org, now)
                    await queue_trip_alerts(db, org, now)
                    await queue_open_duties(db, org, now)
                    await db.commit()
        except Exception as exc:
            logging.error("Transfer failed for organization %s (%s)", org_id, type(exc).__name__)
            failed = True
    if failed:
        raise RuntimeError("Incomplete driver transfer cycle")


if __name__ == "__main__":
    asyncio.run(run())
