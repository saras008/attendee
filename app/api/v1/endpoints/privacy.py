"""Register external case references only. Decisions never erase subject data."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.device_management import require_step_up
from app.api.v1.endpoints.photo_policy import can_manage
from app.biometrics.services.privacy import withdraw
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Employee, utcnow
from app.models.entities import PrivacyCase as Case
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.services.privacy_holds import held, lock_holds

router = APIRouter(prefix="/privacy", tags=["Privacy"])


Context = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]


async def web_access(request: Request, ctx: Context, db: Database):
    if request.state.session_scope[0] != "web":
        raise HTTPException(403, "web_session_required")
    if request.method == "POST":
        await require_step_up(db, ctx, request)


def officer(ctx: Context, _: Annotated[None, Depends(web_access)]):
    ctx.assert_read_only()
    if not can_manage(ctx) or ctx.user.id not in get_settings().privacy_officers:
        raise HTTPException(403)
    return ctx


Officer = Annotated[TenantContext, Depends(officer)]


class Registration(BaseModel, extra="forbid", str_strip_whitespace=True):
    employee_number: str = Field(min_length=1, max_length=50)
    reference: str = Field(pattern=r"^[A-Z][A-Z0-9-]{4,39}$")
    kind: Literal["access", "correction", "deletion", "incident", "consent", "face_consent", "face_refusal", "hold"]
    review_at: AwareDatetime | None = None


class Decision(BaseModel, extra="forbid"):
    action: Literal["confirm", "release", "withdraw", "close", "deny"]
    version: int = Field(ge=1)


def view(row, ctx):
    return {
        "id": row.id,
        "reference": row.reference,
        "kind": row.kind,
        "state": "expired" if (
            row.kind == "face_consent" and row.state == "active"
            and row.review_at and row.review_at <= utcnow()
        ) else row.state,
        "created_at": row.created_at,
        "review_at": row.review_at,
        "version": row.version,
        "independent": row.creator != ctx.user.id,
    }


async def save(db, ctx, row):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="privacy." + row.state,
        resource_type="privacy_case",
        resource_id=row.id,
        after={"kind": row.kind, "version": row.version},
    )
    result = view(row, ctx)
    await db.commit()
    return result


@router.get("/cases")
async def cases(ctx: Officer, db: Database, offset: int = Query(0, ge=0)):
    rows = await db.scalars(
        select(Case)
        .where(Case.organization_id == ctx.organization_id)
        .order_by(Case.created_at.desc(), Case.id)
        .offset(offset)
        .limit(50)
    )
    return [view(row, ctx) for row in rows]


@router.post("/cases")
async def register(body: Registration, ctx: Officer, db: Database):
    org = ctx.organization_id
    if body.kind in {"hold", "face_consent"} and (not body.review_at or body.review_at <= utcnow()):
        raise HTTPException(422, "Jadwal tinjauan wajib di masa depan")
    await lock_holds(db, write=True)
    employee = await db.scalar(
        select(Employee).where(
            Employee.organization_id == org, Employee.employee_number == body.employee_number
        )
    )
    if not employee:
        raise HTTPException(404)
    if await db.scalar(
        select(Case.id).where(Case.organization_id == org, Case.reference == body.reference)
    ):
        raise HTTPException(409)
    state = "open"
    if body.kind == "hold":
        state = "pending"
        await db.execute(
            update(Case)
            .where(
                Case.organization_id == org,
                Case.employee_id == employee.id,
                Case.kind == "deletion",
                Case.state == "open",
            )
            .values(state="review", version=Case.version + 1)
        )
    elif body.kind == "deletion" and await db.scalar(select(held(org, employee.id))):
        state = "review"
    elif body.kind in {"face_consent", "face_refusal"}:
        if body.kind == "face_consent" and (not employee.user_id or employee.user_id == ctx.user.id):
            raise HTTPException(409, "Persetujuan memerlukan akun karyawan lain yang terhubung.")
        previous = await db.scalar(select(Case).where(
            Case.organization_id == org, Case.employee_id == employee.id,
            Case.kind == "face_consent", Case.state == "active",
        ))
        if previous:
            if body.kind == "face_consent" and previous.review_at and previous.review_at > utcnow():
                raise HTTPException(409, "Persetujuan wajah masih aktif.")
            previous.state = "withdrawn" if body.kind == "face_refusal" else "expired"
            previous.reviewer = ctx.user.id
            previous.version += 1
        # New consent never retroactively authorizes a legacy template.
        await withdraw(db, org, employee.id)
        state = "denied" if body.kind == "face_refusal" else "active"
    elif body.kind == "consent":
        state = "active"
    row = Case(
        organization_id=org,
        employee_id=employee.id,
        subject_user=employee.user_id,
        creator=ctx.user.id,
        reference=body.reference,
        kind=body.kind,
        state=state,
        review_at=body.review_at,
    )
    db.add(row)
    return await save(db, ctx, row)


@router.post("/cases/{case_id}")
async def decide(case_id: UUID, body: Decision, ctx: Officer, db: Database):
    await lock_holds(db, write=True)
    row = await db.scalar(
        select(Case)
        .where(Case.organization_id == ctx.organization_id, Case.id == case_id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404)
    if row.version != body.version:
        raise HTTPException(409)
    if row.kind == "hold" and row.creator == ctx.user.id:
        raise HTTPException(403)
    transitions = {
        "pending": {"confirm": "held", "deny": "denied"},
        "held": {"release": "released"},
        "active": {"withdraw": "withdrawn"},
        "open": {"close": "closed", "deny": "denied"},
        "review": {"close": "closed", "deny": "denied"},
    }
    target = transitions.get(row.state, {}).get(body.action)
    if not target or (
        row.kind == "deletion"
        and target == "closed"
        and await db.scalar(select(held(ctx.organization_id, row.employee_id)))
    ):
        raise HTTPException(409)
    if row.kind == "face_consent" and target == "withdrawn":
        await withdraw(db, row.organization_id, row.employee_id)
    row.state, row.reviewer = target, ctx.user.id
    row.version += 1
    return await save(db, ctx, row)
