"""An employee can request investigation. Only a witnessed emergency can create attendance."""
import base64
from math import ceil
from datetime import timedelta

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import get_event_by_idempotency
from app.attendance.schemas import EmergencyAttendance
from app.attendance.services import approval_service, emergency
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.database import get_db
from app.core.config import get_settings
from app.models.entities import (
    AttendanceRecord, AttendanceSession, Employee, Organization, PersonalBinding, InstallationKey, PhotoReview, RosterAssignment,
)
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.services.attendance_evidence_service import _evidence_retention_days

router = APIRouter(prefix="/photo-reviews", tags=["Operational photos"])


class Investigation(BaseModel, extra="forbid", str_strip_whitespace=True):
    session_id: UUID
    proof_id: str = Field(pattern=r"^att-[0-9]+-[0-9a-f]+$", max_length=100)
    captured_at: AwareDatetime
    digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    signature: str | None = Field(default=None, max_length=256)
    reason: str = Field(min_length=5, max_length=500)


def valid_signature(body, public_key):
    if not body.signature or not public_key or not body.digest:
        return False
    millis = int(body.captured_at.timestamp()) * 1000 + body.captured_at.microsecond // 1000
    message = f"smart-attendance/v1/photo/{body.session_id}/{body.proof_id}/{millis}/{body.digest}"
    try:
        key = serialization.load_der_public_key(public_key)
        if not isinstance(key, ec.EllipticCurvePublicKey):
            return False
        key.verify(base64.b64decode(body.signature, validate=True), message.encode(), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return False
    return True


class Decision(BaseModel, extra="forbid", str_strip_whitespace=True):
    approve: bool = Field(strict=True)
    note: str = Field(min_length=10, max_length=500)
    identity_verified: bool = Field(default=False, strict=True)


def summary(item):
    return dict(days_left=ceil((item.expires_at - utcnow()).total_seconds() / 86400),
                id=item.id, signature_verified=item.signature_verified, proof_id=item.proof_id, status=item.status,
                captured_at=item.captured_at, expires_at=item.expires_at,
                reason=item.reason, rejection=item.note if item.status == "rejected" else None)


async def audit(db, ctx, item):
    await log_audit(db, ctx, action="photo_review." + item.status,
                    resource_type="photo_review", resource_id=item.id,
                    after={"status": item.status, "note": item.note})


async def match_original(db, item, session):
    event = await get_event_by_idempotency(db, item.organization_id, item.employee_id, item.proof_id)
    if not event:
        return False
    record = await db.get(AttendanceRecord, event.attendance_record_id) if event.attendance_record_id else None
    if (not record or record.organization_id != item.organization_id or record.employee_id != item.employee_id
            or record.roster_assignment_id != item.assignment_id or event.event_type != session.event_type):
        raise HTTPException(409, "Data bukti berbeda. Hubungi supervisor.")
    item.record_id = record.id
    item.status = "matched"
    return True


@router.post("")
async def submit(body: Investigation, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    employee = await require_self_employee(db, ctx)
    org = ctx.organization_id
    if employee.organization_id != org or employee.user_id != ctx.user.id:
        raise HTTPException(403)
    session = await db.scalar(select(AttendanceSession).where(
        AttendanceSession.id == body.session_id, AttendanceSession.organization_id == org,
        AttendanceSession.employee_id == employee.id).with_for_update())
    if not session:
        raise HTTPException(404)
    existing = await db.scalar(select(PhotoReview).where(
        PhotoReview.organization_id == org, PhotoReview.employee_id == employee.id,
        PhotoReview.session_id == session.id))
    if existing:
        if existing.proof_id != body.proof_id or existing.captured_at != body.captured_at or existing.reason != body.reason:
            raise HTTPException(409)
        return summary(existing)
    now = utcnow()
    organization = await db.get(Organization, org)
    policy = organization.photo_policy or {}
    days = min(90, policy.get("server_days", 90), policy.get("attendance_days", 90),
               _evidence_retention_days(organization, get_settings().attendance_evidence_retention_days))
    expires = body.captured_at + timedelta(days=days)
    if (expires <= now or body.captured_at > now or
            not session.created_at - timedelta(minutes=2) <= body.captured_at <= session.expires_at):
        raise HTTPException(422, "Waktu foto di luar sesi atau masa simpan.")
    query = select(RosterAssignment).where(
        RosterAssignment.organization_id == org, RosterAssignment.employee_id == employee.id,
        RosterAssignment.office_id == session.office_id,
        RosterAssignment.planned_start <= body.captured_at + timedelta(hours=2),
        RosterAssignment.planned_end >= body.captured_at - timedelta(hours=2))
    assigned = (session.policy_snapshot or {}).get("assignment_id")
    if assigned:
        query = query.where(RosterAssignment.id == UUID(str(assigned)))
    duties = (await db.scalars(query.limit(2))).all()
    if len(duties) != 1:
        raise HTTPException(409, "Penugasan perlu dikonfirmasi supervisor.")
    _, _, binding_id = request.state.session_scope
    key = None
    if binding_id:
        key = await db.scalar(select(InstallationKey.public_key).join(
            PersonalBinding, PersonalBinding.key_id == InstallationKey.id).where(
            PersonalBinding.id == binding_id, PersonalBinding.employee_id == employee.id,
            PersonalBinding.user_id == ctx.user.id, PersonalBinding.organization_id == org,
            PersonalBinding.state == "active", PersonalBinding.purpose == "personal",
            InstallationKey.organization_id == org))
    item = PhotoReview(organization_id=org, employee_id=employee.id, assignment_id=duties[0].id,
                       expires_at=expires, signature_verified=valid_signature(body, key),
                       **body.model_dump(exclude={"signature", "digest"}))
    await match_original(db, item, session)
    db.add(item)
    await db.flush()
    await audit(db, ctx, item)
    result = summary(item)
    await db.commit()
    return result


@router.get("/mine")
async def mine(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    employee = await require_self_employee(db, ctx)
    return [summary(item) for item in await db.scalars(select(PhotoReview).where(
        PhotoReview.organization_id == ctx.organization_id, PhotoReview.employee_id == employee.id,
        PhotoReview.expires_at > utcnow()))]


@router.get("")
async def pending(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    ctx = approval_service.reviewer_context(ctx, emergency_submission=True)
    hr = bool(ctx.roles & {"hr_admin", "super_admin"})
    query = select(PhotoReview, Employee.full_name, AttendanceSession.event_type).join(
        Employee, Employee.id == PhotoReview.employee_id).join(
        AttendanceSession, AttendanceSession.id == PhotoReview.session_id).join(
        RosterAssignment, RosterAssignment.id == PhotoReview.assignment_id).where(
        PhotoReview.organization_id == ctx.organization_id, Employee.organization_id == ctx.organization_id,
        RosterAssignment.organization_id == ctx.organization_id, RosterAssignment.employee_id == Employee.id,
        AttendanceSession.organization_id == ctx.organization_id, AttendanceSession.employee_id == Employee.id,
        Employee.id != ctx.employee_id, Employee.user_id != ctx.user.id,
        PhotoReview.status == ("hr" if hr else "supervisor"))
    if not hr:
        query = query.where(Employee.manager_id == ctx.employee_id,
                            RosterAssignment.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
    return [dict(**summary(item), name=name, event=event, note=item.note)
            for item, name, event in await db.execute(query.order_by(PhotoReview.expires_at).limit(100))]


@router.post("/{review_id}")
async def decide(review_id: UUID, body: Decision, ctx: TenantContext = Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    ctx = approval_service.reviewer_context(ctx, emergency_submission=True)
    item = await db.scalar(select(PhotoReview).where(PhotoReview.id == review_id,
                           PhotoReview.organization_id == ctx.organization_id).with_for_update())
    if not item:
        raise HTTPException(404)
    duty = await db.get(RosterAssignment, item.assignment_id)
    session = await db.get(AttendanceSession, item.session_id)
    if (not duty or not session or duty.organization_id != ctx.organization_id
            or session.organization_id != ctx.organization_id or session.employee_id != item.employee_id
            or duty.employee_id != item.employee_id or duty.office_id != session.office_id):
        raise HTTPException(409)
    await approval_service._assert_reviewer_access(db, ctx, duty)
    hr = bool(ctx.roles & {"hr_admin", "super_admin"})
    if item.status != ("hr" if hr else "supervisor"):
        raise HTTPException(409)
    if hr:
        await approval_service.review_record(db, ctx, record_id=item.record_id,
                                              approve=body.approve, comments=body.note)
        item.status = "approved" if body.approve else "rejected"
    elif not await match_original(db, item, session):
        if body.approve:
            if not body.identity_verified or item.expires_at <= utcnow():
                raise HTTPException(422, "Periksa identitas dan bukti pendukung sebelum kedaluwarsa.")
            payload = EmergencyAttendance(
                employee_id=item.employee_id, assignment_id=item.assignment_id,
                event_type=session.event_type, event_time=item.captured_at,
                identity_check="employee_badge", identity_verified=True, reason=item.reason,
                evidence=body.note, idempotency_key=item.proof_id)
            item.record_id = await emergency.submit(db, ctx, payload)
            item.status = "hr"
        else:
            item.status = "rejected"
    item.note = body.note
    await audit(db, ctx, item)
    result = summary(item)
    await db.commit()
    return result
