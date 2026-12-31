from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AuditLog
from app.core.logging_config import request_id_ctx
from app.permissions.context import TenantContext

SENSITIVE_KEYS = {
    "play_integrity_token", "password", "password_hash", "new_password", "access_token", "refresh_token",
    "token", "secret", "secret_key", "face", "face_image", "face_embedding",
    "biometric", "embedding", "photo", "selfie", "session_token", "nonce",
    "challenge", "challenge_hash", "nonce_hash", "session_token_hash",
    "encrypted_embedding", "embedding_nonce", "encryption_key", "key_version",
    "secret_access_key", "access_key_id", "cookie_header", "raw_biometric", "file_bytes",
    "authorization", "cookie", "set_cookie", "api_key", "otp", "totp_seed", "recovery_code",
    "recovery_codes", "ticket", "proof", "onboarding_code", "credential", "document_content",
    "file_content", "document_bytes", "private_key", "raw_document", "selfie_base64", "file_base64",
    "frames", "frame", "image", "image_data", "landmarks", "template",
    "encrypted_template", "raw_embedding", "face_vector",
}


def sensitive_key(key: str) -> bool:
    import re
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(key)).lower().replace("-", "_")
    return name in SENSITIVE_KEYS or name.endswith(("_token", "_secret", "_password", "_base64", "_embedding"))


def redact(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if sensitive_key(key) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


def audit_payload(resource_type: str, data: dict | None) -> dict | None:
    if resource_type == "employee" and data:
        private = {"email", "phone", "date_of_birth", "gender"}
        data = {key: value for key, value in data.items() if key not in private}
    return redact(data)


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
        before_data=audit_payload(resource_type, before) if before else None,
        after_data=audit_payload(resource_type, after) if after else None,
        ip_address=client_ip(request),
        metadata_json={
            "category": "security" if action.startswith(("web.", "security.", "admin.user", "device.", "account.", "config.")) else "business",
            "request_id": request_id_ctx.get() or None,
        },
    )
    db.add(entry)
    return entry


async def record_sensitive_request(request: Request, route: str, status: int, duration: float):
    """Record the outcome outside the business transaction, including rollbacks."""
    import logging

    identity = getattr(request.state, "audit_identity", None)
    if not identity:
        return
    actor, organization, bind = identity
    write = request.method in {"POST", "PUT", "PATCH", "DELETE"}
    security = any(part in route for part in (
        "/auth/web/", "/users", "/roles", "/devices", "/device-", "/account", "/config/",
        "/database-backups", "/approvals", "/mfa", "/storage-settings", "/photo-policy", "/policies",
    ))
    export = any(part in route for part in ("/export", "/download", "/parts/", "photo-exports", "/reports/files"))
    evidence = any(part in route for part in ("/documents", "/evidence", "/proof", "/attachments", "/photos"))
    if not (export or evidence or (write and any(part in route for part in (
        "/employees", "/positions", "/assignments", "/approv", "/editions", "/billing", "/bulk",
        "/transfers", "/placements", "/policies", "/retire", "/terminate",
    ))) or (security and (write or status >= 400))):
        return
    result = "denied" if status in (401, 403, 404) else "failed" if status >= 400 else "success"
    kind = "export" if export else "evidence" if evidence else "access" if security else "change"
    category = "security" if security or result == "denied" else "business"
    metadata = dict(category=category, result=result, request_id=request_id_ctx.get(), status=status,
                    route=route, method=request.method, duration_ms=round(duration * 1000, 2))
    try:
        async with AsyncSession(bind) as audit_db:
            audit_db.add(AuditLog(organization_id=organization, actor_id=actor,
                                  action=f"{category}.{kind}_{result}", resource_type="request",
                                  metadata_json=metadata))
            await audit_db.commit()
    except Exception:
        # A completed write must not be retried because a secondary audit sink is unavailable.
        logging.getLogger("security.audit").error("audit persistence failed", extra={"extra_fields": metadata})
