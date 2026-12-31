from uuid import UUID
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash
from app.core.config import get_settings

settings = get_settings()
password_hash = PasswordHash.recommended()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(subject: str, token_version: int = 0, *,
                        audience: str | None = None, family_id: UUID | None = None,
                        binding_id: UUID | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "type": "access",
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": secrets.token_urlsafe(16),
    }
    if audience is None and family_id:
        payload["sid"] = str(family_id)
    if audience is not None:
        if audience not in {"web", "mobile"} or not family_id or (audience == "mobile") != bool(binding_id):
            raise ValueError("Invalid session scope")
        payload.update(aud=audience, sid=str(family_id))
        if binding_id:
            payload["binding"] = str(binding_id)
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM],
                         options={"verify_aud": False})  # Legacy tokens lack aud.
    if "aud" in payload and payload["aud"] not in ("mobile", "web"):
        raise jwt.InvalidTokenError("Invalid session audience")
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
