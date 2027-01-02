"""Approved terms for a single client, site and service. Dates are local to the site."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.contract_terms import ContractTerm as Term
from app.models.entities import ClientCompany, Office
from app.models.entities import ClientServiceContract as Contract
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter(prefix="/contract-terms", tags=["Kontrak layanan"])
DB = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Text = Annotated[str, Field(min_length=1, max_length=150)]
Reference = Annotated[str, Field(pattern=r"^[A-Za-z0-9._/-]{1,100}$")]


class Terms(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version: int = Field(ge=0)
    effective: date
    operation: Literal["amend", "suspend", "resume", "terminate", "cancel", "archive"] = "amend"
    draft: bool = False
    parent: Reference
    title: Text
    minimum: int = Field(strict=True, ge=1, le=1000000)
    competencies: Text
    hours: Text
    pattern: Text
    sla: Text
    standard: Text
    provider_pic: Text
    client_pic: Text
    document: Reference
    sharing: Text
    reason: Text
    amount_idr: int | None = Field(default=None, strict=True, ge=0, le=999999999999999)
    billing_method: Text | None = None


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["submit", "approve", "reject", "withdraw"]
    note: Text


async def guard_legacy(db, contract, *, replacement=None):
    """Lock the source before testing for protected terms, even on legacy writes."""
    with db.no_autoflush:
        from app.models.contract_renewal import ContractRenewal
        prior = await db.scalar(select(Contract.end_date).where(Contract.id == contract.id).with_for_update())
        end = replacement[1] if replacement else contract.end_date
        if prior and (end is None or end > prior):
            raise ConflictError("Ajukan perpanjangan dan tunggu persetujuan.")
        if await db.get(ContractRenewal, contract.id):
            raise ConflictError("Gunakan alur kontrak dengan riwayat penyelesaian.")
        if await db.scalar(select(Term.id).where(Term.contract_id == contract.id).limit(1)):
            raise ConflictError("Gunakan alur amandemen untuk kontrak berversi.")


def scope(ctx):
    ctx.assert_read_only()
    if ctx.roles.intersection({"client_viewer", "auditor"}) or not ctx.roles.intersection(
        {"super_admin", "hr_admin"}
    ):
        raise ForbiddenError("Akses pengelola kontrak diperlukan")
    return (
        select(Contract, Office, ClientCompany)
        .join(Office, Office.id == Contract.office_id)
        .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
        .where(
            Office.deleted_at.is_(None),
            Office.organization_id == Contract.organization_id,
            ClientCompany.organization_id == Contract.organization_id,
            True
            if ctx.is_super_admin
            else Contract.organization_id.in_(
                [g.organization_id for g in ctx.grants if g.name == "hr_admin" and not g.office_id]
            ),
        )
    )


def today(office):
    return datetime.now(UTC).astimezone(local_zone(office.timezone)).date()


def state(contract, versions, day):
    latest = next(
        (
            t
            for t in versions
            if t.status == "approved" and t.operation != "amend" and t.effective <= day
        ),
        None,
    )
    if latest and latest.operation != "resume":
        return latest.operation
    if (
        not latest
        and contract.status != "active"
        and not any(t.status == "approved" for t in versions)
    ):
        return "inactive"
    if day < contract.start_date:
        return "scheduled"
    if contract.end_date and day > contract.end_date:
        return "ended"
    return "active"


def project(t, ctx):
    details = t.details.copy()
    if not ctx.is_super_admin:
        for field in ("amount_idr", "billing_method"):
            details.pop(field, None)
    return {
        "id": t.id,
        "version": t.version,
        "operation": t.operation,
        "effective": t.effective,
        "status": t.status,
        "details": details,
        "decision_note": t.decision_note,
        "created_at": t.created_at,
        "reviewed_at": t.reviewed_at,
        "own": t.author_id == ctx.user.id,
        "can_review": t.status == "pending"
        and t.author_id != ctx.user.id
        and (ctx.is_super_admin or not t.details.get("commercial_change")),
    }


@router.get("/{office_id}")
async def history(
    office_id: UUID,
    db: DB,
    ctx: Actor,
    response: Response,
    request: Request,
    day: date | None = None,
):
    rows = (
        await db.execute(
            scope(ctx)
            .where(Contract.office_id == office_id)
            .order_by(ClientCompany.name, Contract.service_line, Contract.id)
        )
    ).all()
    response.headers["Cache-Control"] = "private, no-store"
    versions = {c.id: [] for c, _, _ in rows}
    if not rows:
        return []
    for term in await db.scalars(
        select(Term).where(Term.contract_id.in_(versions.keys())).order_by(Term.version.desc())
    ):
        versions[term.contract_id].append(term)
    result = []
    for c, office, client in rows:
        terms = versions[c.id]
        as_of = day or today(office)
        effective = next(
            (
                t
                for t in terms
                if t.status == "approved" and t.operation == "amend" and t.effective <= as_of
            ),
            None,
        )
        result.append(
            {
                "id": c.id,
                "reference": c.contract_reference,
                "client": client.name,
                "company_id": client.id,
                "service": c.service_line,
                "start": c.start_date,
                "end": c.end_date,
                "day": as_of,
                "today": today(office),
                "state": state(c, terms, as_of),
                "commercial": ctx.is_super_admin,
                "effective_version": effective.version if effective else None,
                "versions": [project(t, ctx) for t in terms],
            }
        )
    await log_audit(
        db,
        ctx,
        action="contract_terms.read",
        resource_type="office",
        resource_id=office_id,
        organization_id=rows[0][0].organization_id,
        after={"commercial": ctx.is_super_admin},
        request=request,
    )
    await db.commit()
    return result


async def locked(db, ctx, key):
    row = (
        await db.execute(scope(ctx).where(Contract.id == key).with_for_update(of=Contract))
    ).one_or_none()
    if not row:
        raise ForbiddenError("Kontrak tidak tersedia")
    c, office, _company = row
    ctx.assert_org_manage(c.organization_id)
    terms = list(
        await db.scalars(select(Term).where(Term.contract_id == key).order_by(Term.version.desc()))
    )
    return c, today(office), terms


async def save(db, ctx, request, c, t):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="contract_terms." + t.status,
        resource_type="client_service_contract",
        resource_id=c.id,
        organization_id=c.organization_id,
        request=request,
        after={
            "version": t.version,
            "operation": t.operation,
            "effective": t.effective.isoformat(),
        },
    )
    result = project(t, ctx)
    await db.commit()
    return result


def validate(c, day, terms, operation, effective):
    current = state(c, terms, day)
    if operation == "amend":
        previous = next(
            (t for t in terms if t.status == "approved" and t.operation == "amend"), None
        )
        if (
            current not in ("scheduled", "active")
            or effective < c.start_date
            or (c.end_date and effective > c.end_date)
        ):
            raise ValidationError("Tanggal di luar kontrak aktif")
        if previous and (effective <= previous.effective or effective < day):
            raise ValidationError("Tanggal amandemen tidak boleh berlaku surut atau menimpa versi")
        if not previous and effective != c.start_date:
            raise ValidationError("Catat ketentuan awal sejak tanggal mulai kontrak")
    elif (
        effective != day
        or current
        not in {
            "cancel": {"scheduled"},
            "suspend": {"active"},
            "resume": {"suspend"},
            "terminate": {"active", "suspend"},
            "archive": {"ended", "terminate", "cancel", "inactive"},
        }[operation]
        or (operation == "resume" and c.end_date and c.end_date < day)
    ):
        raise ValidationError("Perubahan status tidak diizinkan pada tanggal ini")


@router.post("/{key}", status_code=201)
async def propose(key: UUID, body: Terms, db: DB, ctx: Actor, request: Request):
    c, day, terms = await locked(db, ctx, key)
    if body.version != len(terms) or any(t.status in ("draft", "pending") for t in terms):
        raise ConflictError("Versi berubah atau masih ada pengajuan")
    validate(c, day, terms, body.operation, body.effective)
    details = body.model_dump(exclude={"version", "effective", "operation", "draft"})
    previous = next((t for t in terms if t.status == "approved" and t.operation == "amend"), None)
    if previous and previous.details["parent"] != body.parent:
        raise ConflictError("Perjanjian induk tidak dapat diganti")
    commercial = {"amount_idr", "billing_method"}
    if commercial.intersection(body.model_fields_set):
        if body.operation != "amend":
            raise ValidationError("Perubahan komersial memerlukan amandemen")
        if not ctx.is_super_admin:
            raise ForbiddenError("Akses komersial diperlukan")
        if body.amount_idr is None or not body.billing_method:
            raise ValidationError("Isi nilai dan metode penagihan")
        details["commercial_change"] = True
    elif previous:
        details.update({k: previous.details.get(k) for k in commercial})
    t = Term(
        contract_id=c.id,
        version=len(terms) + 1,
        effective=body.effective,
        operation=body.operation,
        status="draft" if body.draft else "pending",
        details=details,
        author_id=ctx.user.id,
    )
    db.add(t)
    return await save(db, ctx, request, c, t)


@router.post("/{key}/{term_id}")
async def decide(key: UUID, term_id: UUID, body: Decision, db: DB, ctx: Actor, request: Request):
    c, day, terms = await locked(db, ctx, key)
    if not terms or terms[0].id != term_id or terms[0].status not in ("pending", "draft"):
        raise ConflictError("Versi tidak tersedia")
    t = terms[0]
    if body.action == "withdraw":
        if t.author_id != ctx.user.id:
            raise ForbiddenError("Hanya pembuat dapat menarik pengajuan")
        t.status = "withdrawn"
    elif body.action == "submit":
        if t.status != "draft" or t.author_id != ctx.user.id:
            raise ForbiddenError("Hanya pembuat dapat mengajukan draf")
        t.status = "pending"
    else:
        if not project(t, ctx)["can_review"]:
            raise ForbiddenError("Perlu peninjau lain yang berwenang")
        if body.action == "approve":
            validate(c, day, terms, t.operation, t.effective)
            if t.operation != "amend":
                c.status = "active" if t.operation == "resume" else "inactive"
            t.status = "approved"
        else:
            t.status = "rejected"
        t.reviewer_id = ctx.user.id
    if body.action != "submit":
        t.reviewed_at = datetime.now(UTC)
        t.decision_note = body.note
    return await save(db, ctx, request, c, t)
