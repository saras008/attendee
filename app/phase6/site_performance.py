"""Verified Manpower output and versioned site scores."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import ClientCompany, Employee, EmployeeOffice
from app.models.entities import ClientServiceContract as Contract
from app.models.site_performance import SiteEvaluation as Evaluation
from app.models.site_performance import WorkOutput as Output
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.service_access import require_service
from app.phase6.services import report_employee_ids
from app.schemas.common import ServiceLine
from app.services.audit_service import log_audit

router = APIRouter(prefix="/admin/dashboard/performance", tags=["Dashboard"])
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
DB = Annotated[AsyncSession, Depends(get_db)]
Text = Annotated[str, Field(min_length=1, max_length=80)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
Percent = Annotated[int, Field(strict=True, ge=0, le=100)]
DEFAULTS = {
    "security": [30, 15, 25, 15, 10, 5],
    "cleaning": [25, 10, 25, 25, 10, 5],
    "driver": [40, 15, 15, 15, 10, 5],
    "manpower": [30, 15, 25, 15, 10, 5],
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Target(Input):
    contract_id: UUID
    duty_date: date
    task: Text
    conditions: Text
    unit: Annotated[str, Field(min_length=1, max_length=24)]
    target: Quantity = Field(gt=0)
    members: list[UUID] = Field(min_length=1, max_length=100)


class Issue(Input):
    cause: Text
    minutes: int = Field(ge=0, le=1440)
    impact: Text
    action: Text
    reference: Text


class Decision(Input):
    revision: int = Field(ge=1)
    action: Literal["submit", "verify", "correct"]
    amount: Quantity
    reason: Text
    issue: Issue | None = None


class Score(Input):
    effective: date
    kind: Literal["weights", "measurement"]
    values: list[Percent | None] = Field(min_length=6, max_length=6)
    source: Text


def calculate(weights, values):
    if len(weights) != 6 or None in weights or sum(weights) != 100:
        raise ValidationError("Jumlah enam bobot harus 100 persen.")
    if any(w and v is None for w, v in zip(weights, values, strict=True)):
        return None
    return round(sum(w * (v or 0) for w, v in zip(weights, values, strict=True)) / 100, 2)


def managed(ctx, office):
    return not (ctx.is_client_viewer or ctx.is_auditor) and (
        ctx.is_super_admin
        or any(
            g.organization_id == office.organization_id
            and (
                (g.name == "hr_admin" and not g.office_id)
                or (g.name == "office_admin" and g.office_id == office.id)
            )
            for g in ctx.grants
        )
    )


def work_access(ctx, office):
    if not managed(ctx, office) and "supervisor" not in ctx.roles:
        raise ForbiddenError("Akses laporan pekerjaan diperlukan")
    ctx.assert_read_only()


def local_day(office):
    return datetime.now(UTC).astimezone(local_zone(office.timezone)).date()


def contracts(office, day, line="manpower"):
    return (
        select(Contract)
        .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
        .where(
            Contract.organization_id == office.organization_id,
            ClientCompany.organization_id == office.organization_id,
            ClientCompany.status == "active",
            Contract.service_line == line,
            Contract.status == "active",
            Contract.office_id == office.id,
            Contract.start_date <= min(day, local_day(office)),
            or_(Contract.end_date.is_(None), Contract.end_date >= max(day, local_day(office))),
        )
    )


async def staff(db, ctx, office):
    return {
        str(key): name
        for key, name in await db.execute(
            select(Employee.id, Employee.full_name)
            .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
            .where(
                EmployeeOffice.office_id == office.id,
                EmployeeOffice.organization_id == office.organization_id,
                Employee.organization_id == office.organization_id,
                Employee.service_line == "manpower",
                Employee.status == "active",
                Employee.deleted_at.is_(None),
                Employee.employment_status != "terminated",
                Employee.id.in_(report_employee_ids(ctx).correlate(None)),
            )
            .order_by(Employee.full_name)
        )
    }


def public(row):
    accepted = None if row.rejected is None else row.reported - row.rejected
    return {
        "id": row.id,
        "date": row.duty_date,
        "task": row.task,
        "unit": row.unit,
        "members": row.members,
        "conditions": row.conditions,
        "target": row.target,
        "reported": row.reported,
        "rejected": row.rejected,
        "accepted": accepted,
        "percent": round(100 * accepted / row.target, 2) if accepted is not None else None,
        "revision": row.revision,
        "issue": row.issue,
        "history": row.history,
    }


async def save(db, ctx, request, row, action):
    await db.flush()
    await log_audit(
        db,
        ctx,
        request=request,
        organization_id=row.organization_id,
        resource_id=row.id,
        action="performance." + action,
        resource_type=row.__tablename__,
        after={"office_id": str(row.office_id), "revision": getattr(row, "revision", None)},
    )
    await db.commit()


@router.get("/{office_id}/outputs")
async def outputs(office_id: UUID, db: DB, ctx: Actor, response: Response, day: date | None = None):
    office = await require_service(db, ctx, office_id, "manpower")
    work_access(ctx, office)
    day = day or local_day(office)
    people = await staff(db, ctx, office)
    agreements = {
        c.id: c.contract_reference or str(c.id)[:8]
        for c in await db.scalars(contracts(office, day))
    }
    rows = await db.scalars(
        select(Output)
        .where(
            Output.organization_id == office.organization_id,
            Output.office_id == office_id,
            Output.contract_id.in_(agreements),
            Output.duty_date == day,
        )
        .order_by(Output.id)
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "staff": people,
        "contracts": agreements,
        "day": day,
        "items": [
            {**public(row), "can_verify": managed(ctx, office) and ctx.user.id != row.submitted_by}
            for row in rows
            if set(row.members) <= people.keys()
        ],
    }


@router.post("/{office_id}/outputs", status_code=201)
async def create_output(office_id: UUID, body: Target, db: DB, ctx: Actor, request: Request):
    office = await require_service(db, ctx, office_id, "manpower")
    work_access(ctx, office)
    if not await db.scalar(
        contracts(office, body.duty_date).where(Contract.id == body.contract_id)
    ):
        raise ForbiddenError("Kontrak tidak berlaku pada tanggal tugas")
    members = sorted(set(map(str, body.members)))
    if (
        len(members) != len(body.members)
        or not set(members) <= (await staff(db, ctx, office)).keys()
    ):
        raise ForbiddenError("Anggota tim tidak valid")
    row = Output(
        **body.model_dump(exclude={"members"}),
        office_id=office.id,
        organization_id=office.organization_id,
        members=members,
    )
    db.add(row)
    await save(db, ctx, request, row, "target")
    return public(row)


@router.post("/{office_id}/outputs/{output_id}")
async def decide(
    office_id: UUID, output_id: UUID, body: Decision, db: DB, ctx: Actor, request: Request
):
    office = await require_service(db, ctx, office_id, "manpower")
    work_access(ctx, office)
    row = await db.scalar(
        select(Output)
        .where(
            Output.organization_id == office.organization_id,
            Output.office_id == office.id,
            Output.id == output_id,
        )
        .with_for_update()
    )
    if (
        not row
        or not set(row.members) <= (await staff(db, ctx, office)).keys()
        or not await db.scalar(
            contracts(office, row.duty_date).where(Contract.id == row.contract_id)
        )
    ):
        raise ForbiddenError("Pekerjaan di luar cakupan")
    if row.revision != body.revision or row.duty_date > local_day(office):
        raise ConflictError("Periksa tanggal tugas dan muat ulang hasil terbaru")
    if body.action == "verify":
        if not managed(ctx, office) or row.submitted_by == ctx.user.id:
            raise ForbiddenError("Diperlukan pemeriksa berbeda")
        if (
            row.reported is None
            or row.rejected is not None
            or body.amount > row.reported
            or body.issue
        ):
            raise ValidationError("Periksa jumlah ditolak dan status pemeriksaan")
        row.rejected = body.amount
    else:
        if (body.action == "submit") != (row.reported is None):
            raise ConflictError("Gunakan koreksi untuk laporan sebelumnya")
        row.reported = body.amount
        row.rejected = None
        row.submitted_by = ctx.user.id
        row.issue = body.issue.model_dump() if body.issue else None
    row.revision += 1
    row.history = [
        *row.history,
        {**body.model_dump(mode="json"), "at": datetime.now(UTC).isoformat()},
    ]
    await save(db, ctx, request, row, body.action)
    return public(row)


def settings(office, line, kind, day):
    return (
        select(Evaluation)
        .where(
            Evaluation.office_id == office.id,
            Evaluation.organization_id == office.organization_id,
            Evaluation.kind == kind,
            Evaluation.service_line == line,
            Evaluation.effective <= day,
        )
        .order_by(Evaluation.effective.desc())
        .limit(1)
    )


async def check_period(db, office, line, day):
    if not await db.scalar(contracts(office, day, line).limit(1)):
        raise ForbiddenError("Tanggal di luar kontrak layanan aktif")


@router.get("/{office_id}/score")
async def score(
    office_id: UUID,
    service_line: ServiceLine,
    db: DB,
    ctx: Actor,
    response: Response,
    day: date | None = None,
):
    office = await require_service(db, ctx, office_id, service_line)
    day = day or local_day(office)
    await check_period(db, office, service_line, day)
    policy = await db.scalar(settings(office, service_line, "weights", day))
    measurement = await db.scalar(
        settings(office, service_line, "measurement", day).where(Evaluation.effective == day)
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "day": day,
        "weights": policy.values_json["values"] if policy else DEFAULTS[service_line],
        "effective": policy.effective if policy else None,
        "can_manage": managed(ctx, office),
        "measurement": measurement.values_json if measurement else None,
        "source": measurement.source if measurement else None,
    }


@router.post("/{office_id}/score", status_code=201)
async def record(
    office_id: UUID, service_line: ServiceLine, body: Score, db: DB, ctx: Actor, request: Request
):
    office = await require_service(db, ctx, office_id, service_line)
    if not managed(ctx, office):
        raise ForbiddenError("Pengelola lokasi diperlukan")
    await check_period(db, office, service_line, body.effective)
    values = {"values": body.values}
    if body.kind == "weights":
        calculate(body.values, body.values)
        if body.effective < local_day(office):
            raise ValidationError("Bobot tidak boleh berlaku surut")
    else:
        if body.effective > local_day(office):
            raise ValidationError("Tanggal penilaian belum tiba")
        policy = await db.scalar(settings(office, service_line, "weights", body.effective))
        weights = policy.values_json["values"] if policy else DEFAULTS[service_line]
        values.update(
            weights=weights,
            version=str(policy.id) if policy else "default",
            score=calculate(weights, body.values),
        )
    row = Evaluation(
        office_id=office.id,
        organization_id=office.organization_id,
        service_line=service_line,
        kind=body.kind,
        effective=body.effective,
        values_json=values,
        source=body.source,
        actor_id=ctx.user.id,
    )
    db.add(row)
    try:
        await save(db, ctx, request, row, body.kind)
    except IntegrityError as error:
        await db.rollback()
        raise ConflictError("Versi tanggal ini sudah disimpan") from error
    return values
