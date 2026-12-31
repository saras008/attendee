import base64
from io import BytesIO

from PIL import Image
from sqlalchemy import select
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import get_settings
from app.models.entities import Organization, PersonalBinding, InstallationKey
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter(prefix="/photo-policy", tags=["Operational photos"])


class PhotoPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    organization: bool = True
    accuracy: bool = True
    share: bool = True
    logo: str | None = Field(default=None, max_length=100000)
    attendance_days: int = Field(default=90, ge=1, le=90)
    activity_days: int = Field(default=30, ge=1, le=30)
    server_days: int = Field(default=90, ge=1, le=90)


    @field_validator("logo")
    @classmethod
    def validate_logo(cls, value):
        if value is None:
            return None
        try:
            with Image.open(BytesIO(base64.b64decode(value, validate=True)), formats=["PNG"]) as image:
                if max(image.size) > 256 or image.is_animated:
                    raise ValueError("Gunakan PNG statis maksimal 256 piksel.")
                image.load()
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError("Logo PNG tidak valid") from exc
        return value


def audit_values(policy):
    return {**(policy or {}), "logo": bool((policy or {}).get("logo"))}


def can_manage(ctx: TenantContext) -> bool:
    return ctx.is_super_admin or any(
        g.name == "hr_admin" and g.organization_id == ctx.organization_id
        and g.office_id is None for g in ctx.grants
    )


async def current(db, ctx):
    if ctx.is_client_viewer:
        raise HTTPException(403)
    org = await db.get(Organization, ctx.organization_id)
    if not org or org.deleted_at or org.status != "active":
        raise HTTPException(404)
    return org


def view(org, ctx):
    cap = get_settings().attendance_evidence_retention_days
    if org.selfie_retention_configured and org.selfie_retention_days:
        cap = min(cap, org.selfie_retention_days)
    return dict(policy=PhotoPolicy(**(org.photo_policy or {})), timezone=org.timezone,
                name=org.name, organization_id=org.id, can_manage=can_manage(ctx),
                attendance_limit=min(61, cap))


@router.get("")
async def get_policy(request: Request, ctx: TenantContext = Depends(get_tenant_context),
                     db: AsyncSession = Depends(get_db)):
    result = view(await current(db, ctx), ctx)
    _, _, binding_id = request.state.session_scope
    personal = True
    if binding_id:
        personal = bool(await db.scalar(select(PersonalBinding.id).join(
            InstallationKey, InstallationKey.id == PersonalBinding.key_id).where(
            PersonalBinding.id == binding_id, PersonalBinding.state == "active",
            PersonalBinding.user_id == ctx.user.id, PersonalBinding.organization_id == ctx.organization_id,
            PersonalBinding.purpose == "personal", InstallationKey.purpose == "personal")))
    return dict(**result, personal=personal)


@router.patch("")
async def update_policy(body: PhotoPolicy, request: Request,
                        ctx: TenantContext = Depends(get_tenant_context),
                        db: AsyncSession = Depends(get_db)):
    if not can_manage(ctx):
        raise HTTPException(403)
    org = await current(db, ctx)
    before = org.photo_policy
    from app.services.independent_review import require_review
    await require_review(db, ctx, "Kebijakan foto", org.id, [before, body.model_dump()],
                         "Perubahan aturan foto operasional", org=org.id)
    org.photo_policy = body.model_dump()
    await log_audit(db, ctx, action="photo_policy.updated", resource_type="organization",
                    resource_id=org.id, before=audit_values(before), after=audit_values(org.photo_policy), request=request)
    result = view(org, ctx)
    await db.commit()
    return result
