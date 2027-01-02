from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.models.entities import ClientServiceContract, Office, ReportEdition
from app.models.period_closing import ReportPeriod


async def require_open(db, office_id, day, *, payroll_only=False):
    if not day:
        return
    # Serialize corrections and finalization for the same location.
    org = await db.scalar(
        select(Office.organization_id).where(Office.id == office_id).with_for_update()
    )
    if await db.scalar(
        select(ReportPeriod.id).where(
            ReportPeriod.organization_id == org,
            ReportPeriod.kind == "payroll",
            ReportPeriod.start <= day,
            ReportPeriod.end >= day,
            ReportPeriod.state.in_(("locked", "revision_requested")),
        )
    ):
        raise ConflictError("Periode payroll organisasi terkunci. Ajukan revisi resmi.")
    query = select(ReportEdition.id).where(
        ReportEdition.office_id == office_id,
        ReportEdition.start <= day,
        ReportEdition.end >= day,
        ReportEdition.state.in_(("locked", "published")),
    )
    if payroll_only:
        query = query.where(ReportEdition.payroll.is_(True))
    if await db.scalar(query):
        raise ConflictError("Periode terkunci. Minta Super Admin membuka revisi terlebih dahulu.")


async def require_billing_open(db, run):
    # Legacy runs cover a whole site/service. They cannot bypass a narrower contract lock.
    query = (
        select(ReportPeriod.id)
        .join(ClientServiceContract, ClientServiceContract.id == ReportPeriod.contract_id)
        .where(
            ReportPeriod.organization_id == run.organization_id,
            ClientServiceContract.organization_id == run.organization_id,
            ReportPeriod.kind == "billing",
            ReportPeriod.state.in_(("locked", "revision_requested")),
            ReportPeriod.start <= run.period_end,
            ReportPeriod.end >= run.period_start,
        )
    )
    if run.office_id:
        query = query.where(ClientServiceContract.office_id == run.office_id)
    if run.service_line:
        query = query.where(ClientServiceContract.service_line == run.service_line)
    if await db.scalar(query):
        raise ConflictError("Periode penagihan kontrak terkunci. Ajukan revisi resmi.")
