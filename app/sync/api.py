from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ValidationError
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.models.entities import AttendanceSession, GuardCheckpoint, Office
from app.services.media_object_keys import object_key as photo_object_key, site_date
from app.services.audit_service import log_audit
from app.services.storage_profile_service import build_s3_client, get_active_target
from app.sync.schemas import PresignRequest, PresignResponse

router = APIRouter(prefix="/sync", tags=["Direct media sync"])

PRESIGN_TTL_SECONDS = 600
MAX_UPLOAD_BYTES = 2 * 1024 * 1024


@router.post("/presign", response_model=PresignResponse)
async def presign_photo_upload(
    payload: PresignRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    """Issue a short-lived PUT URL for one photo.

    The object key is derived server-side from the caller's tenant, so a client
    can never write into another tenant's prefix. The declared byte size is
    signed into the URL, which makes the object store reject a body of a
    different length and keeps uploads at or below MAX_UPLOAD_BYTES.
    """
    ctx.assert_read_only()
    organization_id = ctx.organization_id
    if organization_id is None:
        raise ValidationError("Organization context is required for direct uploads")

    if payload.event_uuid.version == 5:
        raise ValidationError("Reserved server proof identifier")
    target = await get_active_target(db)
    if target.backend != "s3" or not target.bucket:
        raise ValidationError("Direct uploads require an active S3-compatible storage profile")

    if payload.byte_size > MAX_UPLOAD_BYTES:
        raise ValidationError("Photo exceeds the 2MB upload limit")

    day = payload.captured_date
    office_id = None
    if payload.attendance_session_id and payload.checkpoint_id:
        raise ValidationError("Use one photo capture context")
    if payload.attendance_session_id:
        session = await db.get(AttendanceSession, payload.attendance_session_id)
        if (payload.category != "attendance" or session is None
                or session.organization_id != organization_id or session.employee_id != ctx.employee_id):
            raise ValidationError("Invalid attendance photo context")
        office_id = session.office_id
    if payload.checkpoint_id:
        checkpoint = await db.get(GuardCheckpoint, payload.checkpoint_id)
        if (payload.category != "patrol" or checkpoint is None
                or checkpoint.organization_id != organization_id
                or not ctx.can_access_office(organization_id, checkpoint.office_id)):
            raise ValidationError("Invalid patrol photo context")
        office_id = checkpoint.office_id
    if office_id:
        if payload.captured_at is None or payload.captured_at.utcoffset() is None:
            raise ValidationError("Capture time must include a timezone")
        office = await db.get(Office, office_id)
        if office is None or office.organization_id != organization_id:
            raise ValidationError("Invalid photo site")
        day = site_date(payload.captured_at, office.timezone)
    object_key = photo_object_key(organization_id, payload.category, day, payload.event_uuid)
    client = build_s3_client(target)
    upload_url = client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": target.bucket,
            "Key": object_key,
            "ContentType": payload.content_type,
            "ContentLength": payload.byte_size,
        },
        ExpiresIn=PRESIGN_TTL_SECONDS,
    )
    await log_audit(
        db,
        ctx,
        action="sync.photo_presigned",
        resource_type="object_upload",
        resource_id=payload.event_uuid,
        organization_id=organization_id,
        after={
            "category": payload.category,
            "object_key": object_key,
            "byte_size": payload.byte_size,
            "sha256": payload.sha256,
        },
        request=request,
    )
    return PresignResponse(
        upload_url=upload_url,
        object_key=object_key,
        storage_profile_id=target.profile_id,
        content_type=payload.content_type,
        byte_size=payload.byte_size,
        expires_in=PRESIGN_TTL_SECONDS,
    )
