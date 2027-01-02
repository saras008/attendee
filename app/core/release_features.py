"""Deployment switches are a ceiling. They never grant a role or expand a contract."""
from typing import Literal

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError

Capability = Literal["client_portal", "roster", "billing", "client_complaints", "client_requests", "client_documents"]
CAPABILITIES: tuple[Capability, ...] = (
    "client_portal", "roster", "billing", "client_complaints", "client_requests", "client_documents",
)


def enabled(name: Capability) -> bool:
    settings = get_settings()
    value = getattr(settings, f"{name}_enabled")
    if value is not None:
        return value
    return settings.app_env.strip().lower() in {"development", "test"}


def require(name: Capability) -> None:
    if not enabled(name):
        raise ForbiddenError("Fitur belum diaktifkan.")


def gate(name: Capability):
    async def check() -> None:
        require(name)

    return check


def portal_pilot_scope():
    """Return None for unrestricted local development and an empty set when closed."""
    if not enabled("client_portal"):
        return frozenset()
    settings = get_settings()
    pilots = settings.client_portal_pilot_ids
    if not pilots and settings.app_env.strip().lower() in {"development", "test"}:
        return None
    return frozenset(pilots)


def portal_company_enabled(company_id) -> bool:
    pilots = portal_pilot_scope()
    return pilots is None or company_id in pilots
