"""Independent renewal decisions, closure planning and limited post-contract access."""

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.release_features import enabled, portal_company_enabled, require
from app.core.timezones import local_zone
from app.models.contract_renewal import ContractRenewal as Policy
from app.models.entities import ClientCompanyUser, DriverPlacement, Employee
from app.models.entities import RosterAssignment as Roster
from app.models.service_complaints import ServiceComplaint
from app.services.audit_service import log_audit
from app.site_clients import terms
from app.site_clients.lifecycle import DEFAULT_DAYS, live
from app.site_clients.terms import DB, Actor, Contract

router = APIRouter(prefix="/contract-renewals", tags=["Perpanjangan"])


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0)
    action: Literal["review", "propose", "approve", "reject"]
    end: date
    note: str = Field(min_length=3, max_length=500)
    extend: date | None = None
    document: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9./_-]{1,100}$")
    reminders: list[int] | None = Field(default=None, min_length=6, max_length=6)
    settlement_days: int | None = Field(default=None, ge=0, le=365)


def pending(row):
    return row.history[-1] if row.history and row.history[-1]["action"] == "propose" else None


async def policy(db, c):
    return await db.get(Policy, c.id) or Policy(
        contract_id=c.id, history=[], reminders=DEFAULT_DAYS, settlement_days=30
    )


@router.get("/settlement")
async def settlement(db: DB, ctx: Actor, response: Response, request: Request):
    from app.client_portal.pic import permitted_ids

    require("client_portal")
    if ctx.roles != {"client_viewer"}:
        raise ForbiddenError("Hanya PIC klien")
    grants = [
        g
        for g in ctx.grants
        if g.name == "client_viewer" and g.organization_id == ctx.organization_id
    ]
    if not grants:
        raise ForbiddenError("Lingkup klien tidak aktif")
    offices = {g.office_id for g in grants if g.office_id}
    allowed = await permitted_ids(db, ctx.user.id)
    query = (
        live()
        .join(ClientCompanyUser, ClientCompanyUser.client_company_id == Contract.client_company_id)
        .where(
            ClientCompanyUser.user_id == ctx.user.id,
            ClientCompanyUser.organization_id == ctx.organization_id,
            Contract.organization_id == ctx.organization_id,
            Contract.service_line != "driver",
        )
    )
    items = []
    for c, site, row in await db.execute(query):
        if (
            (offices and site.id not in offices)
            or (allowed is not None and c.id not in allowed)
            or not portal_company_enabled(c.client_company_id)
        ):
            continue
        days = row.settlement_days if row else 30
        if not 1 <= (terms.today(site) - c.end_date).days <= days:
            continue
        item = {
            "site": site.name,
            "service": c.service_line,
            "end": c.end_date,
            "until": c.end_date + timedelta(days=days),
            "cases": [],
        }
        if enabled("client_complaints"):
            zone = local_zone(site.timezone)
            cases = await db.scalars(
                select(ServiceComplaint)
                .where(
                    ServiceComplaint.contract_id == c.id,
                    ServiceComplaint.organization_id == c.organization_id,
                    ServiceComplaint.office_id == c.office_id,
                    ServiceComplaint.company_id == c.client_company_id,
                    ServiceComplaint.service_line == c.service_line,
                    ServiceComplaint.opened_at
                    >= datetime.combine(c.start_date, datetime.min.time(), zone),
                    ServiceComplaint.opened_at
                    < datetime.combine(c.end_date + timedelta(days=1), datetime.min.time(), zone),
                )
                .order_by(ServiceComplaint.opened_at.desc())
                .limit(50)
            )
            item["cases"] = [
                {
                    "category": case.category,
                    "status": case.status,
                    "response": next(
                        (e["response"] for e in reversed(case.history) if e.get("response")), None
                    ),
                }
                for case in cases
            ]
        items.append(item)
    response.headers["Cache-Control"] = "private, no-store"
    if items:
        await log_audit(
            db,
            ctx,
            action="contract.settlement_read",
            organization_id=ctx.organization_id,
            resource_type="client_company",
            request=request,
            after={"contracts": len(items)},
        )
        await db.commit()
    return items


@router.get("/{key}")
async def inspect_end(key: UUID, db: DB, ctx: Actor, response: Response, request: Request):
    result = (await db.execute(terms.scope(ctx).where(Contract.id == key))).one_or_none()
    if not result or not result[0].end_date:
        raise ForbiddenError("Kontrak bertanggal akhir tidak tersedia")
    c, office, _ = result
    row = await policy(db, c)
    roster = select(Roster).where(
        Roster.organization_id == c.organization_id,
        Roster.office_id == c.office_id,
        Roster.service_line == c.service_line,
        Roster.status != "cancelled",
        Roster.duty_date >= max(c.start_date, c.end_date - timedelta(days=30)),
    )
    workers = set(await db.scalars(roster.with_only_columns(Roster.employee_id)))
    if c.service_line == "driver":
        workers = {
            p.employee_id
            for p in await db.scalars(
                select(DriverPlacement).where(
                    DriverPlacement.organization_id == c.organization_id,
                    DriverPlacement.client_id == c.client_company_id,
                    DriverPlacement.start_date <= c.end_date,
                    or_(DriverPlacement.end_date.is_(None), DriverPlacement.end_date >= c.end_date),
                )
            )
            if str(c.id) in p.contract_ids
        }
    people = list(
        await db.scalars(
            select(Employee.full_name)
            .where(Employee.organization_id == c.organization_id, Employee.id.in_(workers))
            .order_by(Employee.full_name)
        )
    )
    open_duties = await db.scalar(
        roster.where(Roster.status.in_(("assigned", "checked_in"))).with_only_columns(
            func.count(Roster.id)
        )
    )
    cases = await db.scalar(
        select(func.count(ServiceComplaint.id)).where(
            ServiceComplaint.organization_id == c.organization_id,
            ServiceComplaint.contract_id == key,
            ServiceComplaint.status != "closed",
        )
    )
    proposal = pending(row)
    response.headers["Cache-Control"] = "private, no-store"
    await log_audit(
        db,
        ctx,
        action="contract.closure_read",
        organization_id=c.organization_id,
        resource_type="client_service_contract",
        resource_id=key,
        request=request,
    )
    result = {
        "end": c.end_date,
        "reminders": row.reminders,
        "settlement_days": row.settlement_days,
        "people": people,
        "open_duties": open_duties,
        "complaints": cases,
        "history": row.history,
        "can_review": bool(proposal and proposal["actor"] != str(ctx.user.id)),
        "pending": bool(proposal),
        "expired": terms.today(office) > c.end_date,
    }
    await db.commit()
    return result


@router.post("/{key}")
async def change(key: UUID, body: Change, db: DB, ctx: Actor, request: Request):
    c, day, versions = await terms.locked(db, ctx, key)
    row = await policy(db, c)
    if body.end != c.end_date or body.revision != len(row.history):
        raise ConflictError("Kontrak berubah. Muat ulang.")
    proposal = pending(row)
    action = body.action
    if bool(proposal) != (action in ("approve", "reject")):
        raise ConflictError("Periksa tahap perpanjangan")
    entry = {
        "actor": str(ctx.user.id),
        "action": action,
        "note": body.note,
        "end": str(c.end_date),
        "at": datetime.now(UTC).isoformat(),
    }
    if action == "review":
        days = body.reminders
        if not days or days != sorted(set(days), reverse=True) or days[-1] < 1 or days[0] > 366:
            raise ValidationError("Isi enam ambang menurun antara 1 dan 366 hari")
        row.reminders = days
        entry["reminders"] = days
    if action in ("propose", "approve") and (
        day > c.end_date
        or c.status != "active"
        or any(v.status in ("draft", "pending") for v in versions)
    ):
        raise ConflictError("Periksa masa berlaku dan amandemen terbuka")
    if action == "propose":
        if (
            not body.document
            or (not body.extend and body.settlement_days is None)
            or (body.extend and body.extend <= c.end_date)
        ):
            raise ValidationError("Isi referensi dokumen dan tanggal baru atau durasi penyelesaian")
        if c.service_line == "driver" and body.settlement_days is not None:
            raise ValidationError("Gunakan kebijakan khusus Driver")
        entry.update(
            extend=str(body.extend) if body.extend else None,
            document=body.document,
            settlement_days=body.settlement_days,
            terms_version=len(versions),
        )
    if proposal:
        if proposal["actor"] == entry["actor"]:
            raise ForbiddenError("Pemeriksa harus orang berbeda")
        if action == "approve":
            if len(versions) != proposal["terms_version"]:
                raise ConflictError("Amandemen berubah, tolak dan ajukan ulang")
            if proposal["extend"]:
                end = date.fromisoformat(proposal["extend"])
                if await db.scalar(
                    select(Contract.id).where(
                        Contract.id != key,
                        Contract.organization_id == c.organization_id,
                        Contract.office_id == c.office_id,
                        Contract.service_line == c.service_line,
                        Contract.status == "active",
                        Contract.start_date <= end,
                        or_(Contract.end_date.is_(None), Contract.end_date > c.end_date),
                    )
                ):
                    raise ConflictError("Perpanjangan bertumpang tindih")
                c.end_date = end
            if proposal["settlement_days"] is not None:
                row.settlement_days = proposal["settlement_days"]
    row.history = [*row.history, entry]
    db.add(row)
    await log_audit(
        db,
        ctx,
        action="contract.renewal_" + action,
        resource_type="client_service_contract",
        resource_id=key,
        organization_id=c.organization_id,
        request=request,
        after={"revision": len(row.history), "end": str(c.end_date)},
    )
    result = {"revision": len(row.history), "end": c.end_date}
    await db.commit()
    return result
