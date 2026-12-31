"""Serialize hold changes against cleanup and deletion decisions."""

from sqlalchemy import select, text

from app.models.entities import PrivacyCase as Case


async def lock_holds(db, *, write=False):
    # A separate statement ensures the next READ COMMITTED snapshot sees new holds.
    fn = "pg_advisory_xact_lock" if write else "pg_advisory_xact_lock_shared"
    await db.execute(text(f"SELECT {fn}(9701, 1)"))


def held(org, employee=None, *, actor=None):
    subject = Case.employee_id == employee if actor is None else Case.subject_user == actor
    return (
        select(Case.id)
        .where(
            Case.organization_id == org,
            subject,
            Case.kind == "hold",
            Case.state.in_(("pending", "held")),
        )
        .exists()
    )
