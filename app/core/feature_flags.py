from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.core.rate_limit import get_rate_limit_pool
from redis.asyncio import Redis

FLAG_KEY = "feature_flags"


def _bools() -> dict[str, bool]:
    settings = get_settings()
    return {
        "biometric_enabled": settings.biometric_enabled,
        "attendance_evidence_enabled": settings.attendance_evidence_enabled,
        "preview_pages_enabled": settings.preview_pages_enabled,
        "image_compression_enabled": settings.image_compression_enabled,
    }


def _parse(value: object) -> bool:
    text = value.decode() if isinstance(value, bytes) else str(value)
    return text.strip().lower() in {"1", "true", "yes", "on"}


async def get_feature_flags() -> dict[str, bool]:
    flags = _bools()
    try:
        redis = Redis(connection_pool=get_rate_limit_pool())
        try:
            overrides = await redis.hgetall(FLAG_KEY)
        finally:
            await redis.aclose()
    except Exception:
        return flags
    for raw_key, raw_value in overrides.items():
        key = raw_key.decode() if isinstance(raw_key, bytes) else str(raw_key)
        value = raw_value.decode() if isinstance(raw_value, bytes) else raw_value
        if key in flags:
            flags[key] = _parse(value)
    return flags


async def set_feature_flag(name: str, value: bool) -> dict[str, bool]:
    if name not in _bools():
        raise ValidationError(f"Unknown feature flag: {name}")
    redis = Redis(connection_pool=get_rate_limit_pool())
    try:
        await redis.hset(FLAG_KEY, name, "true" if value else "false")
    finally:
        await redis.aclose()
    return await get_feature_flags()
