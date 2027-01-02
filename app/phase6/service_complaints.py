"""Operational complaint history with a separate, allowlisted customer projection."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.client_portal.service import _client_contract_scope
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.release_features import gate
from app.core.timezones import local_zone
from app.models.entities import ClientCompany, ClientServiceContract, Office, Organization
from app.models.service_complaints import ServiceComplaint as Case
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.service_access import active_pairs
from app.schemas.common import ServiceLine
from app.services.audit_service import log_audit

router = APIRouter(
    prefix="/service-complaints",
    tags=["Service complaints"],
    dependencies=[Depends(gate("client_complaints"))],
)
Database = Annotated[AsyncSession, Depends(get_db)]
Context = Annotated[TenantContext, Depends(get_tenant_context)]
C = ClientServiceContract


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contract_id: UUID
    incident: str = Field(min_length=3, max_length=80)
    category: Literal["quality", "staffing", "safety", "conduct", "other"]
    priority: Literal["normal", "high", "critical"]
    note: str = Field(min_length=3, max_length=500)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=1)
    action: Literal["accept", "submit", "verify", "return", "reopen"]
    note: str = Field(min_length=3, max_length=500)
    evidence: str = Field(default="", max_length=100)
    response: str = Field(default="", max_length=400)


def internal(ctx):
    if not ctx.roles & {"super_admin", "hr_admin", "office_admin"} or ctx.roles & {
        "client_viewer",
        "auditor",
    }:
        raise ForbiddenError("Pengelola pengaduan diperlukan.")


async def catalog(db, ctx, *, organization=None, site=None, line=None, selected=None):
    viewer = ctx.roles == {"client_viewer"}
    now = datetime.now(UTC)
    query = (
        select(C, Office.name, Office.timezone, ClientCompany.name)
        .join(Office, and_(Office.id == C.office_id, Office.organization_id == C.organization_id))
        .join(
            ClientCompany,
            and_(
                ClientCompany.id == C.client_company_id,
                ClientCompany.organization_id == C.organization_id,
            ),
        )
        .join(Organization, Organization.id == C.organization_id)
        .where(
            C.status == "active",
            ClientCompany.status == "active",
            Office.status == "active",
            Office.deleted_at.is_(None),
            Organization.status == "active",
            Organization.deleted_at.is_(None),
        )
    )
    if viewer:
        org = await db.get(Organization, ctx.organization_id)
        company, allowed = await _client_contract_scope(
            db, ctx, today=now.astimezone(local_zone(org.timezone)).date(), instant=now
        )
        query = query.where(
            C.organization_id == ctx.organization_id, C.client_company_id == company.id
        )
        if ctx.pic_contract_id:
            query = query.where(C.id == ctx.pic_contract_id)
        pairs = {(office, service) for office, services in allowed.items() for service in services}
    else:
        internal(ctx)
        pairs = await active_pairs(db, ctx, site, line, organization)
        if not ctx.is_super_admin:
            query = query.where(C.organization_id == ctx.organization_id)
    for column, value in (
        (C.organization_id, organization),
        (C.office_id, site),
        (C.service_line, line),
        (C.id, selected),
    ):
        if value:
            query = query.where(column == value)
    if selected and not viewer:
        # Serialize intake and transitions with suspension and configuration replacement.
        query = query.with_for_update(of=C)
    choices = {}
    for contract, name, timezone, company_name in await db.execute(
        query.order_by(Office.name, C.id)
    ):
        day = now.astimezone(local_zone(timezone)).date()
        if (
            (contract.office_id, contract.service_line) not in pairs
            or day < contract.start_date
            or (contract.end_date and day > contract.end_date)
        ):
            continue
        choices[contract.id] = (
            contract,
            f"{company_name} · {name} · {contract.service_line} · {contract.contract_reference or str(contract.id)[:8]}",
        )
    if selected and selected not in choices:
        raise ForbiddenError("Kontrak pengaduan tidak tersedia.")
    return choices


def actions(row, user):
    if row.status == "open":
        return ["accept"]
    if row.status == "assigned" and row.owner_id == user:
        return ["submit"]
    if row.status == "verification" and row.owner_id != user:
        return ["verify", "return"]
    if row.status == "closed":
        return ["reopen"]
    return []


def display(row, ctx):
    item = {
        "id": row.id,
        "contract_id": row.contract_id,
        "category": row.category,
        "priority": row.priority,
        "status": row.status,
        "opened_at": row.opened_at,
        "responded_at": row.responded_at,
        "closed_at": row.closed_at,
    }
    if ctx.is_client_viewer:
        item["history"] = [
            {k: event[k] for k in ("at", "action", "response") if k in event}
            for event in row.history
        ]
    else:
        item.update(
            revision=row.revision,
            history=row.history,
            owner_id=row.owner_id,
            incident=row.incident,
            actions=actions(row, ctx.user.id),
        )
    return item


@router.get("")
async def inbox(
    db: Database,
    ctx: Context,
    response: Response,
    office_id: UUID | None = None,
    organization_id: UUID | None = None,
    service_line: ServiceLine | None = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
):
    choices = await catalog(
        db, ctx, organization=organization_id, site=office_id, line=service_line
    )
    scoped = (
        select(Case)
        .join(
            C,
            and_(
                C.id == Case.contract_id,
                C.organization_id == Case.organization_id,
                C.client_company_id == Case.company_id,
                C.office_id == Case.office_id,
                C.service_line == Case.service_line,
            ),
        )
        .where(Case.contract_id.in_(list(choices)))
        .order_by(Case.opened_at.desc(), Case.id)
        .offset((page - 1) * 20)
        .limit(21)
    )
    rows = list(await db.scalars(scoped))
    response.headers["Cache-Control"] = "no-store"
    return {
        "contracts": {key: label for key, (_, label) in choices.items()},
        "items": [display(row, ctx) for row in rows[:20]],
        "more": len(rows) > 20,
    }


async def event(db, ctx, request, row, action, note, now, *, evidence="", response=""):
    row.revision += 1
    entry = {"at": now.isoformat(), "actor": str(ctx.user.id), "action": action, "note": note}
    if evidence:
        entry["evidence"] = evidence
    if response:
        entry["response"] = response
    row.history = [*row.history, entry]
    await log_audit(
        db,
        ctx,
        action="service_complaint." + action,
        resource_type="service_complaint",
        resource_id=row.id,
        organization_id=row.organization_id,
        request=request,
        after={"revision": row.revision, "status": row.status},
    )
    result = {"id": row.id, "revision": row.revision}
    await db.commit()
    return result


@router.post("", status_code=201)
async def create(payload: Intake, db: Database, ctx: Context, request: Request):
    internal(ctx)
    c, _ = (await catalog(db, ctx, selected=payload.contract_id))[payload.contract_id]
    now = datetime.now(UTC)
    row = await db.scalar(
        insert(Case)
        .values(
            id=uuid4(),
            organization_id=c.organization_id,
            company_id=c.client_company_id,
            office_id=c.office_id,
            contract_id=c.id,
            service_line=c.service_line,
            incident=payload.incident,
            category=payload.category,
            priority=payload.priority,
            status="open",
            revision=0,
            history=[],
            opened_at=now,
        )
        .on_conflict_do_nothing(constraint="uq_complaint_incident")
        .returning(Case)
    )
    if not row:
        raise ConflictError("Kejadian sudah tercatat untuk kontrak ini.")
    return await event(db, ctx, request, row, "open", payload.note, now)


@router.post("/{key}")
async def transition(key: UUID, payload: Step, db: Database, ctx: Context, request: Request):
    internal(ctx)
    scope = select(Case.contract_id).where(Case.id == key)
    if not ctx.is_super_admin:
        scope = scope.where(Case.organization_id == ctx.organization_id)
    contract_id = await db.scalar(scope)
    if not contract_id:
        raise ForbiddenError("Pengaduan tidak tersedia.")
    choices = await catalog(db, ctx, selected=contract_id)
    row = await db.scalar(
        select(Case).where(Case.id == key, Case.contract_id == contract_id).with_for_update()
    )
    if not row:
        raise ForbiddenError("Pengaduan tidak tersedia.")
    c, _ = choices[row.contract_id]
    if (row.organization_id, row.company_id, row.office_id, row.service_line) != (
        c.organization_id,
        c.client_company_id,
        c.office_id,
        c.service_line,
    ):
        raise ForbiddenError("Kontrak berubah.")
    if row.revision != payload.revision:
        raise ConflictError("Muat ulang pengaduan yang sudah berubah.")
    action = payload.action
    if action not in actions(row, ctx.user.id):
        raise ForbiddenError("Tindakan tidak diizinkan.")
    now = datetime.now(UTC)
    if action == "accept":
        row.owner_id = ctx.user.id
        row.responded_at = row.responded_at or now
        row.status = "assigned"
    elif action == "submit":
        if len(payload.evidence) < 3:
            raise ValidationError("Masukkan referensi bukti tindakan.")
        row.status = "verification"
    elif action == "verify":
        if len(payload.response) < 3:
            raise ValidationError("Masukkan tanggapan publik yang terverifikasi.")
        row.status = "closed"
        row.closed_at = now
    elif action == "return":
        row.status = "assigned"
    else:
        row.status = "open"
        row.closed_at = None
        row.owner_id = None
    return await event(
        db,
        ctx,
        request,
        row,
        action,
        payload.note,
        now,
        evidence=payload.evidence if action == "submit" else "",
        response=payload.response if action == "verify" else "",
    )
