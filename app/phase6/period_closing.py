"""Close dated attendance inputs. Monetary calculations remain separate."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import AttendanceRecord as A
from app.models.entities import ClientCompany, Office, Organization
from app.models.entities import ClientServiceContract as C
from app.models.entities import ReportOvertimeRequest as OT
from app.models.entities import RosterAssignment as R
from app.models.period_closing import ReportPeriod as Period
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.editions import event, location
from app.phase6.reconciliation import differences
from app.phase6.reports import resolve_date_range
from app.services.audit_service import log_audit
from app.services.independent_review import require_review, reviewer_version

router = APIRouter(prefix="/reports/periods", tags=["Reports"])
DB = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
STEPS = {
    "open": {"reconcile": "reconciling", "cancel": "cancelled"},
    "reconciling": {"reconcile": "reconciling", "submit": "submitted", "cancel": "cancelled"},
    "submitted": {"approve": "approved", "return": "reconciling"},
    "approved": {"lock": "locked", "return": "reconciling"},
    "locked": {"revise": "revision_requested"},
    "revision_requested": {"reopen": "archived", "reject": "locked"},
}


class New(BaseModel):
    model_config = ConfigDict(extra="forbid")
    office_id: UUID
    kind: Literal["billing", "payroll"]
    contract_id: UUID | None = None
    start: date
    end: date
    deadline: date


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal[
        "reconcile", "submit", "approve", "lock", "return", "revise", "reopen", "reject", "cancel"
    ]
    version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=300)
    impact: str = Field(min_length=1, max_length=300)


def actions(row, ctx):
    available = list(STEPS.get(row.state, {}))
    me = str(ctx.user.id)
    if row.state == "submitted" and me in (row.history[0]["user"], row.history[-1]["user"]):
        available.remove("approve")
    if row.state == "revision_requested" and row.history[-1]["user"] == me:
        return []
    if row.revision > 1 and "cancel" in available:
        available.remove("cancel")
    return available


def view(row, ctx, snapshot=None):
    if snapshot is None:
        snapshot = row.snapshot
    return {
        "id": row.id,
        "kind": row.kind,
        "contract_id": row.contract_id,
        "start": row.start,
        "end": row.end,
        "deadline": row.deadline,
        "revision": row.revision,
        "state": row.state,
        "version": len(row.history),
        "history": row.history,
        "actions": actions(row, ctx),
        "summary": snapshot.get("summary"),
        "blockers": snapshot.get("blockers") or [],
    }


def authorize(ctx, org):
    ctx.assert_read_only()
    if not ctx.is_super_admin and not any(
        g.name == "hr_admin" and not g.office_id and g.organization_id == org for g in ctx.grants
    ):
        raise ForbiddenError("Perlu HR organisasi")


def customers(org, office):
    return (
        select(C, ClientCompany.name)
        .join(ClientCompany, ClientCompany.id == C.client_company_id)
        .where(
            C.organization_id == org,
            C.office_id == office if office is not None else C.office_id.is_not(None),
            ClientCompany.organization_id == org,
            ClientCompany.status == "active",
            C.status == "active",
        )
    )


@router.get("")
async def periods(office_id: UUID, db: DB, ctx: Actor, response: Response):
    office = await location(db, ctx, office_id, payroll=True)
    org = office.organization_id
    authorize(ctx, org)
    response.headers["Cache-Control"] = "private, no-store"
    contracts = [
        {"id": c.id, "label": f"{name} · {c.service_line} · {c.start_date}"}
        for c, name in await db.execute(customers(org, office.id))
    ]
    # Keep large per-employee snapshots on the database when browsing history.
    rows = await db.execute(
        select(Period, Period.snapshot["summary"], Period.snapshot["blockers"])
        .where(
            Period.organization_id == org,
            or_(
                Period.kind == "payroll",
                Period.contract_id.in_(
                    select(C.id).where(C.office_id == office.id, C.organization_id == org)
                ),
            ),
        )
        .order_by(Period.end.desc(), Period.revision.desc(), Period.id)
    )
    return {
        "contracts": contracts,
        "items": [
            view(r, ctx, {"summary": summary, "blockers": blockers})
            for r, summary, blockers in rows
        ],
    }


async def contract(db, row, site=None):
    if row.kind == "payroll":
        if row.contract_id:
            raise ValidationError("Payroll berlaku untuk organisasi")
        return None
    query = customers(row.organization_id, site).where(
        C.id == row.contract_id,
        C.start_date <= row.start,
        or_(C.end_date.is_(None), C.end_date >= row.end),
    )
    c = await db.scalar(query.with_for_update())
    if not c:
        raise ForbiddenError("Periode di luar kontrak aktif")
    return c


async def capture(db, row, c):
    org = row.organization_id
    sites = select(Office).where(Office.organization_id == org)
    if c:
        sites = sites.where(Office.id == c.office_id)
    offices = list(await db.scalars(sites.order_by(Office.id).with_for_update()))
    blockers = set()
    query = (
        select(
            A.id,
            A.office_id,
            A.employee_id,
            A.attendance_date,
            A.attendance_status,
            A.approval_status,
            A.actual_check_in,
            A.actual_check_out,
            A.actual_work_minutes,
            A.late_minutes,
            A.overtime_minutes,
            A.roster_assignment_id,
            OT.status.label("decision"),
            OT.approved_minutes,
        )
        .outerjoin(OT, OT.record_id == A.id)
        .where(
            A.organization_id == org,
            A.attendance_date.between(row.start, row.end),
            A.attendance_status.notin_(("rejected", "cancelled")),
        )
    )
    if c:
        query = query.where(A.office_id == c.office_id)
        if c.service_line == "driver":
            query = query.where(
                A.policy_snapshot["driver_contract"].as_string() == str(c.id),
                A.service_line_at_entry == "driver",
            )
        else:
            # Non-Driver rosters identify a service, not the customer. Never infer a shared scope.
            if await db.scalar(
                select(C.id).where(
                    C.organization_id == org,
                    C.id != c.id,
                    C.office_id == c.office_id,
                    C.service_line == c.service_line,
                    C.start_date <= row.end,
                    or_(C.end_date.is_(None), C.end_date >= row.start),
                )
            ):
                blockers.add("Atribusi kontrak layanan tidak tunggal")
            query = query.where(
                select(R.id)
                .where(
                    R.organization_id == org,
                    R.office_id == c.office_id,
                    R.employee_id == A.employee_id,
                    R.duty_date == A.attendance_date,
                    R.service_line == c.service_line,
                    R.status != "cancelled",
                    or_(R.id == A.roster_assignment_id, R.attendance_record_id == A.id),
                )
                .exists()
            )
    records = (await db.execute(query.order_by(A.id))).mappings().all()
    if not records:
        blockers.add("Belum ada dasar kehadiran")
    ids = {str(r.id) for r in records}
    for office in offices:
        for issue in await differences(db, office, row.start, row.end):
            if row.kind in issue["targets"] and (
                not c or not issue["record_id"] or issue["record_id"] in ids
            ):
                blockers.add(f"{office.code} · {issue['day']} · {issue['message']}")
    return {
        "blockers": sorted(blockers),
        "records": jsonable_encoder([dict(r) for r in records]),
        "summary": {
            "people": len({r.employee_id for r in records}),
            "days": len({(r.employee_id, r.attendance_date) for r in records}),
            "assignments": len(records),
            "minutes": sum(r.actual_work_minutes for r in records),
            "approved_overtime": sum(
                r.approved_minutes or 0 for r in records if r.decision == "approved"
            ),
        },
    }


async def save(db, ctx, row, action, request):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="reports.period_" + action,
        organization_id=row.organization_id,
        request=request,
        resource_type="report_period",
        resource_id=row.id,
        after={
            "kind": row.kind,
            "revision": row.revision,
            "state": row.state,
            "version": len(row.history),
        },
    )
    result = view(row, ctx)
    await db.commit()
    return result


def initial(org, body, history, revision=1):
    return Period(
        organization_id=org,
        contract_id=body.contract_id,
        kind=body.kind,
        start=body.start,
        end=body.end,
        deadline=body.deadline,
        state="open",
        revision=revision,
        history=history,
        snapshot={},
    )


@router.post("", status_code=201)
async def create(body: New, db: DB, ctx: Actor, request: Request):
    site = await location(db, ctx, body.office_id, payroll=True)
    org = site.organization_id
    authorize(ctx, org)
    resolve_date_range(body.start, body.end)
    if body.deadline < body.end:
        raise ValidationError("Tenggat sebelum akhir periode")
    await db.execute(select(Organization.id).where(Organization.id == org).with_for_update())
    row = initial(org, body, [event(ctx, "create", "")])
    await contract(db, row, site.id)
    if await db.scalar(
        select(Period.id).where(
            Period.organization_id == org,
            Period.kind == row.kind,
            Period.contract_id == row.contract_id,
            Period.start <= row.end,
            Period.end >= row.start,
            Period.state.notin_(("archived", "cancelled")),
        )
    ):
        raise ConflictError("Periode bertumpang tindih")
    db.add(row)
    return await save(db, ctx, row, "create", request)


@router.post("/{period_id}")
async def transition(period_id: UUID, body: Action, db: DB, ctx: Actor, request: Request):
    org = await db.scalar(select(Period.organization_id).where(Period.id == period_id))
    if not org:
        raise ForbiddenError("Periode tidak tersedia")
    authorize(ctx, org)
    await db.execute(select(Organization.id).where(Organization.id == org).with_for_update())
    row = await db.scalar(
        select(Period)
        .where(Period.id == period_id, Period.organization_id == org)
        .options(undefer(Period.snapshot))
        .with_for_update()
    )
    action = body.action
    if body.version != len(row.history):
        raise ConflictError("Versi berubah. Muat ulang.")
    if action not in actions(row, ctx):
        raise ForbiddenError("Tahap tidak sesuai atau perlu pemeriksa independen")
    c = await contract(db, row)
    if action in ("reconcile", "submit", "approve", "lock"):
        current = await capture(db, row, c)
        if action != "reconcile" and current["blockers"]:
            raise ConflictError(" · ".join(current["blockers"][:5]))
        if action in ("approve", "lock") and current != row.snapshot:
            raise ConflictError("Sumber berubah. Kembalikan untuk rekonsiliasi.")
        row.snapshot = current
    if action == "lock" and not await reviewer_version(
        db, UUID(row.history[-1]["user"]), org, False
    ):
        raise ConflictError("Kewenangan penyetuju berubah")
    if action in ("lock", "reopen"):
        await require_review(
            db,
            ctx,
            "Periode " + action,
            row.id,
            [row.history, row.snapshot, body.model_dump()],
            f"{row.kind} · {row.start} – {row.end} · R{row.revision}",
            org=org,
        )
    row.state = STEPS[row.state][action]
    step = {**event(ctx, action, body.reason), "impact": body.impact}
    row.history = [*row.history, step]
    if action == "reopen":
        await save_archive(db, ctx, row, request)
        row = initial(org, row, [{**step, "previous": str(row.id)}], row.revision + 1)
        db.add(row)
    return await save(db, ctx, row, action, request)


async def save_archive(db, ctx, row, request):
    await log_audit(
        db,
        ctx,
        action="reports.period_archived",
        organization_id=row.organization_id,
        request=request,
        resource_type="report_period",
        resource_id=row.id,
        after={"revision": row.revision},
    )
