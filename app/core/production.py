"""Validate production service identities without opening sockets or logging credentials."""

import base64
import re
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlsplit

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

if TYPE_CHECKING:
    from app.core.config import Settings


def validate_origin(origin: str) -> None:
    try:
        url = urlsplit(origin)
        host = url.hostname or ""
        port = url.port
    except ValueError:
        raise ValueError("Production requires an explicit HTTPS origin") from None
    labels = host.split(".")
    if (
        origin != f"https://{host}" + (f":{port}" if port else "")
        or len(labels) < 2
        or len(host) > 253
        or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        or labels[-1].isdigit()
        or labels[-1] == "localhost"
        or host in {"example.com", "example.net", "example.org"}
        or host.endswith((".example.com", ".example.net", ".example.org"))
    ):
        raise ValueError("Production requires an explicit HTTPS origin")


def credentials(settings: "Settings") -> list[str]:
    stage = settings.app_process == "dashboard_staging"
    try:
        db = make_url(settings.database_url)
        cache = urlsplit(settings.redis_url)
        cache_port = cache.port
    except (ArgumentError, TypeError, ValueError):
        raise ValueError("Invalid production service URL") from None

    if (
        db.drivername != "postgresql+asyncpg"
        or not db.host
        or db.port == 0
        or db.database != ("attendance_staging" if stage else "attendance")
        or db.username != ("stage" if stage else f"attendance_{settings.app_process}")
        or db.query
        or (stage and db.host != "stage-db")
    ):
        raise ValueError("DATABASE_URL does not match APP_PROCESS")
    passwords = [db.password or ""]
    if settings.redis_url or settings.app_process in {"api", "dashboard_staging", "monitor"}:
        if (
            cache.scheme not in {"redis", "rediss"}
            or not cache.hostname
            or cache_port == 0
            or not re.fullmatch(r"/[0-9]+", cache.path)
            or cache.query
            or cache.fragment
            or (stage and cache.hostname != "stage-cache")
        ):
            raise ValueError("Invalid production REDIS_URL")
        if settings.cluster_node:
            from app.core.cluster import redis_connect_args

            host = "redis" if settings.cluster_node == "primary" else db.host
            if (
                cache.scheme != "rediss"
                or cache.hostname != host
                or cache_port != 6379
                or cache.username
                or cache.path != "/0"
                or not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", cache.password or "")
            ):
                raise ValueError("Cluster REDIS_URL must use the primary over TLS")
            redis_connect_args(settings)
        passwords.append(unquote(cache.password or ""))
    if any(
        len(password) < 16
        or settings._is_placeholder(password)
        or any(c.isspace() for c in password)
        for password in passwords
    ):
        raise ValueError("Database and Redis require provisioned credentials")
    return passwords


def validate_process(settings: "Settings") -> None:
    process = settings.app_process
    stage = process == "dashboard_staging"
    secrets = credentials(settings)
    if process in {"api", "worker", "monitor"}:
        storage_key = settings.storage_secret_key or ""
        try:
            key_bytes = base64.b64decode(storage_key, validate=True)
        except ValueError:
            raise ValueError("Invalid STORAGE_SECRET_KEY") from None
        if len(key_bytes) != 32:
            raise ValueError("STORAGE_SECRET_KEY must decode to 32 bytes")
        secrets.append(storage_key)
    if process in {"api", "dashboard_staging"}:
        if not settings.web_mfa_enabled or not settings.device_web_bff_key:
            raise ValueError("Production API requires web MFA and BFF authentication")
        if settings._is_placeholder(settings.device_web_bff_key) or not re.fullmatch(
            r"[!-~]{32,}", settings.device_web_bff_key
        ):
            raise ValueError("Invalid BFF credential")
        if not re.fullmatch(r"[a-z0-9_]{1,63}", settings.receipt_standby):
            raise ValueError("Invalid RECEIPT_STANDBY")
        if not stage and not (
            settings.device_binding_required and settings.device_binding_enforce_on_refresh
        ):
            raise ValueError("Production API requires device binding at login and refresh")
        if stage and (
            settings.web_mfa_origin != "https://staging.attendance.test"
            or settings.receipt_standby != "stage_receipts"
            or settings.web_mfa_extra_origin
        ):
            raise ValueError("Invalid dashboard staging identity")
        origins = {settings.web_mfa_origin}
        if settings.web_mfa_extra_origin:
            origins.add(settings.web_mfa_extra_origin)
        allowed = set(settings.cors_origin_list)
        if settings.web_mfa_origin not in allowed or not allowed.issubset(origins):
            raise ValueError("CORS must be restricted to the configured MFA origins")
        secrets.extend([settings.secret_key, settings.device_web_bff_key])
    elif settings.secret_key or settings.device_web_bff_key or settings.web_mfa_enabled:
        raise ValueError("Non-API processes must not receive authentication secrets")

    if process in {"migration", "dashboard_staging"}:
        if (
            "bootstrap_admin_email" not in settings.model_fields_set
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", settings.bootstrap_admin_email)
            or settings.bootstrap_admin_email.lower().endswith("@example.com")
        ):
            raise ValueError("Provide an explicit BOOTSTRAP_ADMIN_EMAIL")
        secrets.append(settings.bootstrap_admin_password)
    elif settings.bootstrap_admin_password:
        raise ValueError("Only the migration process may receive the bootstrap password")
    if len(secrets) != len(set(secrets)):
        raise ValueError("Production service credentials must be independent")
