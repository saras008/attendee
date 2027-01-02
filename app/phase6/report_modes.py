from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.permissions.context import (
    AUDITOR,
    BUJP_ADMIN, KORLAP, SQUAD_LEADER,
    CLIENT_VIEWER,
    HR_ADMIN,
    OFFICE_ADMIN,
    SUPER_ADMIN,
    SUPERVISOR,
    TenantContext,
)

REPORTS_READ_ROLES = frozenset({SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR})
CLIENT_MONITORING_ROLES = frozenset({CLIENT_VIEWER, BUJP_ADMIN})
REPORT_MODES = ("monitoring", "rekap", "tata-kelola")

EDITION_HR_ROLES = frozenset({HR_ADMIN, SUPER_ADMIN})
EDITION_SITE_ROLES = EDITION_HR_ROLES | frozenset({OFFICE_ADMIN})
EDITION_FIELD_ROLES = EDITION_SITE_ROLES | frozenset({SUPERVISOR, KORLAP})
EDITION_STEPS = {
    "draft": {"validate": ("validated", EDITION_SITE_ROLES), "cancel": ("cancelled", EDITION_SITE_ROLES)},
    "validated": {"submit": ("submitted", EDITION_SITE_ROLES), "return": ("draft", EDITION_SITE_ROLES)},
    "submitted": {"review": ("reviewed", EDITION_FIELD_ROLES), "return": ("draft", EDITION_FIELD_ROLES)},
    "reviewed": {"approve": ("approved", EDITION_HR_ROLES), "return": ("draft", EDITION_HR_ROLES)},
    "approved": {"lock": ("locked", EDITION_HR_ROLES), "return": ("draft", EDITION_HR_ROLES)},
    "locked": {"publish": ("published", EDITION_HR_ROLES), "reopen": ("archived", frozenset({SUPER_ADMIN}))},
    "published": {"reopen": ("archived", frozenset({SUPER_ADMIN}))},
}


def can_read_rekap(ctx: TenantContext) -> bool:
    if ctx.is_client_viewer:
        return ctx.pic_contract_id is None
    return bool(ctx.roles & REPORTS_READ_ROLES or (
        ctx.roles & {BUJP_ADMIN, KORLAP, SQUAD_LEADER} and (ctx.office_ids or ctx.employee_office_ids)
    ))


def report_permissions(ctx: TenantContext) -> dict[str, bool]:
    internal = can_read_rekap(ctx) and not ctx.is_client_viewer
    hr = internal and bool(ctx.roles & {SUPER_ADMIN, HR_ADMIN})
    return {
        "reports.read": internal,
        "reports.photo_backup": hr and getattr(ctx.user, "id", None) in get_settings().backup_users,
        "reports.photo_export": internal and not ctx.is_auditor and bool(
            ctx.roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SUPERVISOR}
        ),
        "reports.export": can_read_rekap(ctx) and bool(ctx.is_client_viewer or ctx.roles & (REPORTS_READ_ROLES | {BUJP_ADMIN})),
        "reports.personal_detail": internal and bool(ctx.roles & (REPORTS_READ_ROLES | {BUJP_ADMIN, KORLAP})),
        "reports.payroll": hr,
        "reports.approve": hr,
        "reports.lock": hr,
        "reports.reopen": ctx.is_super_admin,
        "reports.governance": ctx.is_super_admin,
    }


def can_monitor(ctx: TenantContext) -> bool:
    if can_read_rekap(ctx):
        return True
    if CLIENT_VIEWER in ctx.roles:
        return True
    if BUJP_ADMIN in ctx.roles:
        return bool(ctx.office_ids or ctx.employee_office_ids)
    return False


def allowed_report_modes(ctx: TenantContext) -> list[str]:
    modes: list[str] = []
    if can_monitor(ctx):
        modes.append("monitoring")
    if can_read_rekap(ctx):
        modes.append("rekap")
    if ctx.is_super_admin:
        modes.append("tata-kelola")
    return modes


def monitoring_source(ctx: TenantContext) -> str | None:
    """Authoritative backend source for the live Monitoring Operasional mode."""
    if ctx.is_client_viewer or BUJP_ADMIN in ctx.roles and not ctx.roles & REPORTS_READ_ROLES:
        return "client_portal" if can_monitor(ctx) else None
    if can_read_rekap(ctx):
        return "summary"
    if can_monitor(ctx):
        return "client_portal"
    return None


def assert_report_read(ctx: TenantContext) -> None:
    if not can_read_rekap(ctx):
        raise ForbiddenError("Reports read permission required")
