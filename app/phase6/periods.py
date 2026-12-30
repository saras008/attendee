from sqlalchemy import select
from app.core.exceptions import ConflictError
from app.models.entities import Office, ReportEdition


async def require_open(db, office_id, day, *, payroll_only=False):
    if not day:
        return
    # Serialize corrections and finalization for the same location.
    await db.execute(select(Office.id).where(Office.id == office_id).with_for_update())
    query = select(ReportEdition.id).where(
        ReportEdition.office_id == office_id, ReportEdition.start <= day, ReportEdition.end >= day,
        ReportEdition.state.in_(("locked", "published")),
    )
    if payroll_only:
        query = query.where(ReportEdition.payroll.is_(True))
    if await db.scalar(query):
        raise ConflictError("Periode terkunci. Minta Super Admin membuka revisi terlebih dahulu.")

