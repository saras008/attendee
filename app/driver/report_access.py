from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from app.core.release_features import portal_pilot_scope
from app.models.entities import ClientCompany, ClientCompanyUser, Office
from app.models.entities import ClientServiceContract as Contract
from app.phase6.report_modes import report_permissions


def local_context(ctx):
    grants = [g for g in ctx.grants if g.organization_id == ctx.organization_id or g.name == "super_admin"]
    return replace(ctx, grants=grants, roles={g.name for g in grants})


async def access(db, ctx, org):
    if not org or not org.driver_enabled or org.deleted_at or org.status != "active":
        return False, False
    ctx = local_context(ctx)
    if not ctx.is_client_viewer:
        return report_permissions(ctx)["reports.read"], False
    today = datetime.now(UTC).astimezone(ZoneInfo(org.timezone)).date()
    lines = set(await db.scalars(active_contracts(ctx, org, today).with_only_columns(Contract.service_line)))
    if org.driver_outsourcing and await settlement_contracts(db, ctx, org, today):
        lines.add("driver")
    return "driver" in lines, lines == {"driver"}


def active_contracts(ctx, org, today):
    offices = {g.office_id for g in ctx.grants if g.name == "client_viewer" and g.office_id}
    stmt = (select(Contract.id).join(ClientCompany, ClientCompany.id == Contract.client_company_id)
            .join(ClientCompanyUser, ClientCompanyUser.client_company_id == ClientCompany.id)
            .join(Office, Office.id == Contract.office_id)
            .where(*(m.organization_id == org.id for m in (Office, Contract, ClientCompany, ClientCompanyUser)),
                   ClientCompanyUser.user_id == ctx.user.id, ClientCompany.status == "active",
                   Office.status == "active", Office.deleted_at.is_(None),
                   Contract.status == "active", Contract.start_date <= today,
                   or_(Contract.end_date.is_(None), Contract.end_date >= today)))
    if ctx.pic_contract_id:
        stmt = stmt.where(Contract.id == ctx.pic_contract_id)
    pilots = portal_pilot_scope()
    if pilots is not None:
        stmt = stmt.where(Contract.client_company_id.in_(pilots))
    if offices:
        stmt = stmt.where(Office.id.in_(offices))
    return stmt


async def settlement_contracts(db, ctx, org, today):
    """Only expired-by-date contracts. Explicit revocation always wins."""
    from app.driver.outsourcing import effective
    from app.driver.placements import contracts

    offices = {g.office_id for g in ctx.grants if g.organization_id == org.id
               and g.name == "client_viewer" and g.office_id}
    stmt = contracts(org.id).join(ClientCompanyUser,
        ClientCompanyUser.client_company_id == Contract.client_company_id).where(
        ClientCompanyUser.organization_id == org.id, ClientCompanyUser.user_id == ctx.user.id,
        Contract.end_date < today)
    if ctx.pic_contract_id:
        stmt = stmt.where(Contract.id == ctx.pic_contract_id)
    pilots = portal_pilot_scope()
    if pilots is not None:
        stmt = stmt.where(Contract.client_company_id.in_(pilots))
    if offices:
        stmt = stmt.where(Contract.office_id.in_(offices))
    return {c.id for c in await db.scalars(stmt)
            if (today-c.end_date).days <= (effective(c,c.end_date) or {}).get("settlement_days",0)}
