"""Identity review and immediate employment changes, within the caller's transaction."""

import unicodedata
from difflib import SequenceMatcher

from sqlalchemy import select, text

from app.core.exceptions import ConflictError, ValidationError
from app.models.entities import Employee, EmploymentHistory, utcnow
from app.repositories.employees import build_employee_query

RESTRICTED = {"draft", "suspended", "archived"}
ENDED = {"terminated", "archived"}


def normalized(name):
    return " ".join(
        "".join(
            c if c.isalnum() else " " for c in unicodedata.normalize("NFKC", name).casefold()
        ).split()
    )


def similar(left, right):
    if left == right or sorted(left.split()) == sorted(right.split()):
        return True
    if (
        min(len(left), len(right)) < 9
        or not left.replace(" ", "").isalpha()
        or not right.replace(" ", "").isalpha()
    ):
        return False
    return (
        abs(len(left) - len(right)) <= 1
        and SequenceMatcher(None, left, right, autojunk=False).ratio() >= 0.90
    )


async def review_name(db, ctx, org, name, reviewed, exclude=None):
    key = normalized(name)
    if not key:
        raise ValidationError("Nama karyawan wajib diisi")
    # Serialize concurrent create/rename checks, including the first employee.
    await db.execute(text("SELECT pg_advisory_xact_lock(1901, hashtext(:org))"), {"org": str(org)})
    query = (
        build_employee_query(ctx)
        .where(Employee.organization_id == org)
        .with_only_columns(Employee.full_name)
    )
    if exclude:
        query = query.where(Employee.id != exclude)
    names = await db.stream_scalars(query.execution_options(yield_per=250))
    try:
        async for existing in names:
            if similar(key, normalized(existing)):
                if not reviewed:
                    raise ConflictError(
                        "Ada nama serupa dalam lingkup Anda. Periksa identitas dan riwayat kerja sebelum melanjutkan.",
                        code="employee_identity_review",
                    )
                return True
    finally:
        await names.close()
    return False


def record(db, employee, period=1, source="created", *, effective_at=None):
    db.add(
        EmploymentHistory(
            organization_id=employee.organization_id,
            employee_id=employee.id,
            period=period,
            employment_status=employee.employment_status,
            hire_date=employee.hire_date,
            source=source,
            effective_at=effective_at or utcnow(),
        )
    )


def history(employee):
    return (
        select(EmploymentHistory)
        .where(
            EmploymentHistory.organization_id == employee.organization_id,
            EmploymentHistory.employee_id == employee.id,
        )
        .order_by(EmploymentHistory.id.desc())
    )


async def record_change(db, employee, previous):
    if previous == (employee.employment_status, employee.hire_date):
        return
    with db.no_autoflush:
        latest = await db.scalar(history(employee).limit(1))
    period = latest.period if latest else 1
    if previous[0] in ENDED and employee.employment_status not in ENDED:
        period += 1
    record(db, employee, period, "change")
