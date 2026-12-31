from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.device_sessions import linked_employee
from app.models.entities import (
    Employee,
    EmployeeOffice,
)
from app.models.entities import MobileRevision as Revision
from app.models.entities import RosterAssignment as Duty

FEATURES = (
    "attendance",
    "patrol",
    "cleaning",
    "driver",
    "visitors",
    "leave",
    "sos",
    "announcements",
    "corrections",
)
SERVICES = ("security", "cleaning", "manpower", "driver")


async def latest(db, scopes):
    versions = (
        select(func.max(Revision.version))
        .where(Revision.scope.in_(scopes))
        .group_by(Revision.scope)
    )
    rows = await db.scalars(select(Revision).where(Revision.version.in_(versions)))
    return {r.scope: r for r in rows}


def resolve(scopes, rows):
    # A lower layer can only restrict. A missing key inherits its parent.
    result = {
        key: {"value": True, "source": "default", "version": 0, "activated_at": None}
        for key in FEATURES
    }
    for scope in scopes:
        row = rows.get(scope)
        if row:
            for key, value in row.settings.items():
                if result.get(key, {}).get("value") is not False:
                    result[key] = {
                        "value": value,
                        "source": scope,
                        "version": row.version,
                        "activated_at": row.activated_at,
                    }
    return result


async def personal(db, user):
    employee = await db.scalar(select(Employee).where(*linked_employee(user)))
    if not employee:
        raise HTTPException(403, "active_employee_required")
    org = user.organization_id
    duties = (
        await db.execute(
            select(Duty.office_id, Duty.service_line).where(
                Duty.organization_id == org,
                Duty.employee_id == employee.id,
                Duty.status.in_(("assigned", "checked_in")),
                Duty.planned_start <= func.now(),
                Duty.planned_end > func.now(),
            )
        )
    ).all()
    offices = {d.office_id for d in duties}
    if not offices:
        offices = set(
            await db.scalars(
                select(EmployeeOffice.office_id).where(
                    EmployeeOffice.employee_id == employee.id, EmployeeOffice.organization_id == org
                )
            )
        )
    services = {d.service_line for d in duties} or {employee.service_line}
    scopes = ["platform", f"organization:{org}"]
    scopes.extend(f"service:{org}:{s}" for s in sorted(services))
    scopes.extend(f"office:{org}:{o}" for o in sorted(offices))
    result = resolve(scopes, await latest(db, scopes))
    # Do not choose an arbitrary emergency number across simultaneous sites.
    if len(offices) != 1:
        result.pop("emergency", None)
        result.pop("operations_phone", None)
    return result


def route_feature(path):
    if "corrections" in path:
        return "corrections"
    if path.startswith(("/guard/sos", "/driver/sos")):
        return "sos"
    if path.startswith("/guard/visitors"):
        return "visitors"
    if path.startswith(
        (
            "/guard/routes",
            "/guard/route-assignments",
            "/guard/scans",
            "/guard/checkpoints",
            "/guard/manageable-rounds",
        )
    ):
        return "patrol"
    if path == "/attendance/check-in":
        return "attendance"
    if path.startswith(("/driver/", "/cleaning/", "/announcements/", "/leave/")):
        return path.split("/")[1]
    return None


async def enforce_mobile(db, user, path):
    key = route_feature(path)
    if not key:
        return
    # Preserve legacy behaviour for accounts without employee profiles.
    scopes = ["platform", f"organization:{user.organization_id}"]
    if not await db.scalar(
        select(Revision.version)
        .where(Revision.scope.in_(scopes) | Revision.scope.like(f"%:{user.organization_id}:%"))
        .limit(1)
    ):
        return
    if await db.scalar(select(Employee.id).where(*linked_employee(user))):
        effective = await personal(db, user)
    else:
        effective = resolve(scopes, await latest(db, scopes))
    if not effective[key]["value"]:
        raise HTTPException(403, "mobile_feature_disabled")
