"""Only the issue response contains printable area credentials."""

from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.cleaning.runs import Actor, Database
from app.cleaning.service import _can_manage_office
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.entities import CleaningActivity, CleaningArea
from app.phase6.service_access import require_service
from app.services.audit_service import log_audit
from app.services.photo_storage import activity_photo_is_expired

router = APIRouter()


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    photos_required: bool = False


@router.put("/areas/{area_id}/qr")
async def issue(
    area_id: UUID, payload: Rule, ctx: Actor, db: Database, request: Request, response: Response
):
    ctx.assert_read_only()
    area = await db.get(CleaningArea, area_id, with_for_update=True)
    if not area or area.status != "active" or area.is_floor:
        raise NotFoundError("Area tidak tersedia.")
    site = await require_service(db, ctx, area.office_id, "cleaning")
    if not _can_manage_office(ctx, site.organization_id, site.id):
        raise ForbiddenError("Hak pengelola area diperlukan.")
    token = "cln1." + token_urlsafe(32) if payload.enabled else None
    area.qr_policy = (
        {"digest": sha256(token.encode()).hexdigest(), "photos_required": payload.photos_required}
        if token
        else None
    )
    await log_audit(
        db,
        ctx,
        action="cleaning.area_qr",
        resource_type="cleaning_area",
        resource_id=area.id,
        organization_id=site.organization_id,
        after=payload.model_dump(),
        request=request,
    )
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"value": token}


async def verify(db, ctx, task, area, payload):
    policy = area.qr_policy
    if not policy:
        if payload.area_qr or payload.damaged_qr:
            raise ValidationError("QR area tidak aktif. Perbarui tugas.")
        return {}
    if bool(payload.area_qr) == bool(payload.damaged_qr):
        raise ValidationError("Pindai QR atau laporkan QR rusak.")
    if payload.area_qr and not compare_digest(
        sha256(payload.area_qr.encode()).hexdigest(), policy["digest"]
    ):
        raise ValidationError("QR berbeda atau telah diganti.")
    if policy["photos_required"] or payload.damaged_qr:
        photos = await db.scalars(
            select(CleaningActivity).where(
                CleaningActivity.organization_id == task.organization_id,
                CleaningActivity.area_assignment_id == task.id,
                CleaningActivity.activity_type == "photo",
                CleaningActivity.actor_user_id == ctx.user.id,
            )
        )
        phases = {
            p.payload.get("photo_phase")
            for p in photos
            if p.payload.get("photo") and not activity_photo_is_expired(p)
        }
        if not {"before", "after"} <= phases:
            raise ValidationError("Kirim foto sebelum dan sesudah untuk pelaksanaan ini.")
    if payload.damaged_qr:
        if len(payload.damaged_qr.strip()) < 5:
            raise ValidationError("Jelaskan kerusakan QR.")
        task.inspection_required = True
        return {"area_verification": "review", "damaged_qr": payload.damaged_qr.strip()}
    return {"area_verification": "scanned"}
