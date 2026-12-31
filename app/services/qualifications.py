"""Task eligibility uses the duty date. Never load licence document bytes."""

from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.models.entities import DriverLicense, EmployeeQualification, QualificationRule

DEFAULT_DAYS = [90, 60, 30, 14, 7]


async def credentials(db, org, person):
    rows = await db.scalars(
        select(EmployeeQualification)
        .where(
            EmployeeQualification.organization_id == org,
            EmployeeQualification.employee_id == person,
            EmployeeQualification.revoked_at.is_(None),
        )
        .order_by(EmployeeQualification.valid_from.desc())
    )
    items = [
        {"id": row.id, "code": row.code, "valid_from": row.valid_from, "expires_on": row.expires_on}
        for row in rows
    ]
    expiry = await db.scalar(
        select(DriverLicense.expires_on).where(
            DriverLicense.organization_id == org, DriverLicense.employee_id == person
        )
    )
    if expiry:
        items.append({"id": None, "code": "SIM", "valid_from": None, "expires_on": expiry})
    return items


def valid(item, day):
    return (not item["valid_from"] or item["valid_from"] <= day) and (
        not item["expires_on"] or day <= item["expires_on"]
    )


def rules(org, service):
    return select(QualificationRule).where(
        QualificationRule.organization_id == org, QualificationRule.service_line == service
    )


async def require_for_duty(db, org, employee, service, site, post, day, *, start=None, zone=None):
    required = set(
        await db.scalars(
            rules(org, service)
            .with_only_columns(QualificationRule.code)
            .where(
                QualificationRule.mandatory,
                QualificationRule.office_id.is_(None) | (QualificationRule.office_id == site),
                QualificationRule.post_id.is_(None) | (QualificationRule.post_id == post),
            )
        )
    )
    if not required:
        return
    if start is not None:
        from app.core.timezones import local_zone

        if start.tzinfo is None or start.astimezone(local_zone(zone)).date() != day:
            raise ConflictError("Tanggal tugas harus sesuai waktu mulai di lokasi.")
    available = {item["code"] for item in await credentials(db, org, employee) if valid(item, day)}
    if required - available:
        raise ConflictError("Persyaratan wajib belum terpenuhi pada tanggal tugas. Hubungi HR.")


def describe(item, day, offsets):
    remaining = (item["expires_on"] - day).days if item["expires_on"] else None
    state = "valid"
    reminder = None
    if item["valid_from"] and item["valid_from"] > day:
        state = "future"
    elif remaining is not None:
        if remaining < 0:
            state = "expired"
        elif remaining == 0:
            state = "today"
        else:
            reminder = min((n for n in offsets if n >= remaining), default=None)
            if reminder:
                state = "expiring"
    return {**item, "state": state, "days": remaining, "threshold": reminder}


async def reminders(db, org, service, day):
    """Return the latest started evidence per person and code, including overdue items."""
    from app.models.entities import Employee

    offsets = {}
    for rule in await db.scalars(rules(org, service)):
        offsets.setdefault(rule.code, set()).update(rule.reminders)
    staff = (
        Employee.organization_id == org,
        Employee.service_line == service,
        Employee.deleted_at.is_(None),
        Employee.status == "active",
        Employee.employment_status != "terminated",
    )
    documents = await db.execute(
        select(
            Employee.id,
            Employee.full_name,
            EmployeeQualification.code,
            EmployeeQualification.expires_on,
        )
        .join(EmployeeQualification, EmployeeQualification.employee_id == Employee.id)
        .where(
            *staff,
            EmployeeQualification.organization_id == org,
            EmployeeQualification.revoked_at.is_(None),
            EmployeeQualification.valid_from <= day,
        )
        .order_by(EmployeeQualification.valid_from)
    )
    expiry = {(uid, name, code): end for uid, name, code, end in documents}
    licenses = await db.execute(
        select(Employee.id, Employee.full_name, DriverLicense.expires_on)
        .join(DriverLicense, DriverLicense.employee_id == Employee.id)
        .where(*staff, DriverLicense.organization_id == org)
    )
    expiry.update({(uid, name, "SIM"): end for uid, name, end in licenses})
    alerts = []
    for (uid, name, code), end in expiry.items():
        if not end:
            continue
        row = describe(
            {"employee_id": uid, "name": name, "code": code, "expires_on": end, "valid_from": None},
            day,
            offsets.get(code, DEFAULT_DAYS),
        )
        if row["state"] != "valid":
            alerts.append(row)
    return sorted(alerts, key=lambda r: (r["days"], r["name"], r["code"]))
