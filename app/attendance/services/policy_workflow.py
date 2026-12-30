"""Serialize decisions with draft creation and recheck the reviewed impact."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.attendance.schemas import PolicyDraft
from app.attendance.services.policy_portal import end_date, impact, state
from app.attendance.services.policy_versions import candidate_versions, lock_organization
from app.core.config import get_settings
from app.core.timezones import local_zone
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import AttendancePolicyVersion as Version
from app.models.entities import AttendancePolicy, Organization
from app.repositories.tenant import require_active_organization
from app.services._utils import snapshot
from app.services.audit_service import log_audit
from app.attendance.services.policy_notices import notify


class Decision(BaseModel, extra="forbid"):
    action: Literal["publish", "submit", "approve", "reject", "cancel", "archive"]
    review_id: str | None = None
    replace: bool = False
    reason: str = Field(default="", max_length=500)


async def load(db, ctx, version_id: UUID, *, write=False):
    org = ctx.organization_id
    ctx.assert_org_manage(org)
    if write:
        ctx.assert_read_only()
        await lock_organization(db, org)
        await require_active_organization(db, org)
    row = await db.scalar(select(Version).where(Version.organization_id == org, Version.id == version_id))
    if not row:
        raise NotFoundError("Versi tidak ditemukan.")
    return row


async def review(db, ctx, row, recipients=None):
    if row.status != "draft" or row.legacy:
        raise ConflictError("Versi ini bukan draf.")
    payload = PolicyDraft.model_validate(row, from_attributes=True)
    result = await impact(db, ctx, row.organization_id, payload, recipients)
    overlaps = [v for v in await db.scalars(candidate_versions(row.organization_id).where(
        Version.status == "active", Version.office_id == row.office_id,
        Version.position_id == row.position_id,
    )) if (not end_date(v) or end_date(v) >= row.effective_from)
        and (not row.effective_until or v.effective_from <= row.effective_until)]
    fingerprint = json.dumps([snapshot(row)["rules"], str(row.id), result,
                              sorted(str(v.id) for v in overlaps)], sort_keys=True, default=str)
    result["review_id"] = hashlib.sha256(fingerprint.encode()).hexdigest()
    return result, overlaps


async def audit(db, ctx, row, action, before, request, impact_data=None):
    entry = await log_audit(db, ctx, action="attendance_policy." + action,
                            resource_type="attendance_policy", resource_id=row.series_id,
                            before=before, after=snapshot(row), request=request)
    entry.metadata_json = dict(roles=sorted(ctx.roles), impact=impact_data)


async def decide(db, ctx, version_id, command, request):
    row = await load(db, ctx, version_id, write=True)
    org = await db.get(Organization, ctx.organization_id)
    today = datetime.now(local_zone(org.timezone)).date()
    actor = str(ctx.user.id)
    before = snapshot(row)
    flow = dict(row.workflow or {})
    action, reason = command.action, command.reason.strip()
    pending = row.approval_status == "pending"
    owner = flow.get("submitted_by") == actor
    if action in {"approve", "reject", "cancel"}:
        if not pending or row.status != "draft":
            raise ConflictError("Pengajuan sudah diproses.")
        if owner != (action == "cancel"):
            raise ForbiddenError("Pengaju hanya dapat membatalkan pengajuannya sendiri.")
    if action in {"cancel", "reject", "archive"} and not reason:
        raise ValidationError("Alasan wajib diisi.")
    summary = None
    people = set()
    if action == "archive":
        if state(row, today) not in {"ended", "inactive"}:
            raise ConflictError("Hanya versi yang berakhir atau nonaktif dapat diarsipkan.")
        # Preserve the original date interval for historical duty lookups.
        flow["archived"] = True
    elif action in {"reject", "cancel"}:
        row.approval_status = "rejected" if action == "reject" else "cancelled"
    else:
        pilot = get_settings().policy_publication_orgs
        if pilot is not None and str(org.id) not in pilot:
            raise ForbiddenError("Penerbitan belum dibuka untuk organisasi ini.")
        if action != "approve" and row.approval_status != "not_submitted":
            raise ConflictError("Buat draf baru untuk mengajukan kembali.")
        newer = await db.scalar(select(Version.id).where(
            Version.organization_id == org.id, Version.series_id == row.series_id,
            Version.version > row.version).limit(1))
        if newer or row.effective_from < today:
            raise ConflictError("Gunakan versi terbaru dengan tanggal mulai hari ini atau setelahnya.")
        result, overlaps = await review(db, ctx, row, people)
        if command.review_id != result["review_id"] or (pending and flow["review_id"] != command.review_id):
            raise ConflictError("Dampak berubah. Tinjau ulang atau batalkan pengajuan lama.")
        if result["missing_base"]:
            raise ConflictError("Kebijakan dasar belum tersedia.")
        if overlaps and (not command.replace or len(overlaps) > 1 or
                         overlaps[0].effective_from >= row.effective_from):
            raise ConflictError("Sesuaikan tanggal atau konfirmasikan penggantian satu versi sebelumnya.")
        if bool(result["risks"]) != (action in {"submit", "approve"}):
            raise ConflictError("Ikuti kebutuhan persetujuan pada tinjauan terbaru.")
        summary = {k: result[k] for k in ("offices", "employees", "shifts", "risks", "conflicts")}
        if not pending:
            flow.update(submitted_by=actor, review_id=command.review_id)
        if action == "submit":
            row.approval_status = "pending"
        else:
            for old in overlaps:
                original = snapshot(old)
                old.effective_until = row.effective_from - timedelta(days=0 if old.legacy else 1)
                if old.legacy:
                    legacy = await db.scalar(select(AttendancePolicy).where(
                        AttendancePolicy.organization_id == org.id, AttendancePolicy.id == old.series_id))
                    if legacy:
                        legacy.effective_until = old.effective_until
                await audit(db, ctx, old, "replaced", original, request,
                            {**summary, "replacement": str(row.id), "reason": row.reason})
            row.status, row.approval_status = "active", "approved"
            flow["approved_by"] = actor
    flow.update(action=action, actor=actor, note=reason or row.reason,
                at=datetime.now(timezone.utc).isoformat())
    row.workflow = flow
    await audit(db, ctx, row, action, before, request, summary)
    await notify(db, row, action, people)
    await db.flush()
    return snapshot(row)
