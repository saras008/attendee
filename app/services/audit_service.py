from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AuditLog
from app.permissions.context import TenantContext

SENSITIVE_KEYS = {
    "password", "password_hash", "new_password", "access_token", "refresh_token",
    "token", "secret", "secret_key", "face", "face_image", "face_embedding",
    "biometric", "embedding", "photo", "selfie", "session_token", "nonce",
    "challenge", "challenge_hash", "nonce_hash", "session_token_hash",
    "encrypted_embedding", "embedding_nonce", "encryption_key", "key_version",
    "frames", "frame", "image", "image_data", "landmarks", "template",
    "encrypted_template", "raw_embedding", "face_vector",
}


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if str(key).lower() in SENSITIVE_KEYS else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return request.client.host if request.client else None


async def log_audit(
    db: AsyncSession,
    ctx: TenantContext | None,
    *,
    action: str,
    resource_type: str,
    resource_id: UUID | None = None,
    organization_id: UUID | None = None,
    actor_id: UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    resolved_organization_id = organization_id or (
        ctx.organization_id if ctx is not None else None
    )
    if resolved_organization_id is None:
        raise ValueError("organization_id is required when audit context is absent")
    entry = AuditLog(
        organization_id=resolved_organization_id,
        actor_id=actor_id or (ctx.user.id if ctx is not None else None),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        before_data=redact(before) if before else None,
        after_data=redact(after) if after else None,
        ip_address=client_ip(request),
        metadata_json={},
    )
    db.add(entry)
    return entry
