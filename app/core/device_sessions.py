from datetime import UTC, datetime, timedelta
from functools import cache
from uuid import UUID

from fastapi import Request
from sqlalchemy import bindparam, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import (
    Employee,
    EmployeeOffice,
    EmploymentExit,
    Office,
    Organization,
    PersonalBinding,
    RefreshToken,
    Role,
    SecurityProfile,
    User,
    UserRole,
)

MULTI_BROWSER_ROLES = ("super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader")


def eligible_users():
    """Also reject stale accounts linked to staff who left before revocation was enforced."""
    ineligible = select(Employee.id).where(
        Employee.user_id == User.id,
        (Employee.organization_id != User.organization_id)
        | Employee.deleted_at.is_not(None)
        | (Employee.status != "active")
        | (Employee.employment_status == "terminated"),
    ).exists()
    due = select(Employee.id).join(EmploymentExit, EmploymentExit.employee_id == Employee.id).where(
        Employee.user_id == User.id, EmploymentExit.state == "scheduled",
        EmploymentExit.effective_at <= func.now(),
    ).exists()
    return select(User).where(~due, User.is_active.is_(True), User.deleted_at.is_(None), ~ineligible)


@cache
def access_user_query():
    """Share only the SQL structure. Eligibility and due exits are checked on every request."""
    return eligible_users().where(User.id == bindparam("auth_user_id"))


def valid_web_grant(organization_id):
    return (UserRole.organization_id == organization_id) | (
        (Role.name == "super_admin") & UserRole.organization_id.is_(None)
    )


async def allows_multiple_browsers(db: AsyncSession, user: User) -> bool:
    return bool(await db.scalar(
        select(Role.id).join(UserRole, UserRole.role_id == Role.id).where(
            UserRole.user_id == user.id, Role.name.in_(MULTI_BROWSER_ROLES),
            valid_web_grant(user.organization_id),
        ).limit(1)
    ))


def linked_employee(user: User):
    return _linked_employee(user.id, user.organization_id)


def _linked_employee(user_id, organization_id):
    return (
        Employee.organization_id == organization_id,
        Employee.user_id == user_id,
        Employee.deleted_at.is_(None),
        Employee.status == "active",
        Employee.employment_status != "terminated",
    )


def _mobile_family(user_id, organization_id):
    return (
        select(RefreshToken.id)
        .join(PersonalBinding, PersonalBinding.id == RefreshToken.binding_id)
        .join(Employee, Employee.id == PersonalBinding.employee_id)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.audience == "mobile",
            RefreshToken.family_id == bindparam("auth_family_id"),
            RefreshToken.binding_id == bindparam("auth_binding_id"),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > bindparam("auth_checked_at"),
            PersonalBinding.organization_id == organization_id,
            PersonalBinding.user_id == user_id,
            PersonalBinding.state == "active",
            *_linked_employee(user_id, organization_id),
        )
    )


@cache
def _mobile_access_query():
    # Keep the first check in one snapshot. Sensitive writes still take the
    # user lock and issue a fresh family check after acquiring it.
    family = _mobile_family(User.id, User.organization_id).correlate(User)
    return access_user_query().where(User.binding_migrated_at.is_not(None), family.exists())


@cache
def _mobile_recheck_query():
    return _mobile_family(bindparam("auth_user_id"), bindparam("auth_org_id"))


def _mobile_params(user_id: UUID, family_id: UUID, binding_id: UUID):
    return {
        "auth_user_id": user_id,
        "auth_family_id": family_id,
        "auth_binding_id": binding_id,
        "auth_checked_at": datetime.now(UTC),
    }


async def mobile_access_user(
    db: AsyncSession, user_id: UUID, family_id: UUID | None, binding_id: UUID | None,
) -> User | None:
    if not family_id or not binding_id:
        return None
    return await db.scalar(_mobile_access_query(), _mobile_params(user_id, family_id, binding_id))


async def migration_start(db: AsyncSession, user: User, *, enrolling: bool = False) -> datetime | None:
    settings = get_settings()
    if settings.app_env.strip().lower() not in {"stg", "staging"}:
        return None
    offices = settings.device_migration_cohorts.get(user.organization_id)
    if not offices:
        return None
    primary = (await db.scalars(select(EmployeeOffice.office_id).join(
        Employee, Employee.id == EmployeeOffice.employee_id
    ).where(*linked_employee(user), EmployeeOffice.organization_id == user.organization_id,
            EmployeeOffice.is_primary.is_(True)).limit(2))).all()
    if len(primary) != 1 or primary[0] not in offices:
        return None
    # A closed site must not admit a new key or extend the legacy grace period.
    if enrolling:
        active = await db.scalar(
            select(Office.id).join(Organization, Organization.id == Office.organization_id).where(
                Office.id == primary[0], Office.organization_id == user.organization_id,
                Office.status == "active", Office.deleted_at.is_(None),
                Organization.status == "active", Organization.deleted_at.is_(None),
            ).with_for_update(read=True)
        )
        if not active:
            return None
    return offices[primary[0]]


async def enrollment_open(db: AsyncSession, user: User) -> bool:
    env = get_settings().app_env.strip().lower()
    if env in {"dev", "development", "test", "testing", "local"}:
        return True
    start = await migration_start(db, user, enrolling=True)
    return start is not None and datetime.now(UTC) >= start


async def legacy_expired(db: AsyncSession, user: User) -> bool:
    start = await migration_start(db, user)
    return start is not None and datetime.now(UTC) >= start + timedelta(days=14)


def web_activity_valid(now: datetime):
    return (RefreshToken.web_activity_at <= now) & (
        RefreshToken.monitor_only | (RefreshToken.web_activity_at > now - timedelta(minutes=30))
    )


async def valid_session(db: AsyncSession, user: User, audience: str | None,
                        family_id: UUID | None, binding_id: UUID | None, *, request: Request | None = None) -> bool:
    if audience is None and await legacy_expired(db, user):
        return False
    if audience is None and family_id and not binding_id and not user.binding_migrated_at:
        return bool(await db.scalar(select(RefreshToken.id).where(
            RefreshToken.user_id == user.id, RefreshToken.family_id == family_id,
            RefreshToken.audience.is_(None), RefreshToken.mfa_method == "legacy_mobile",
            RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > datetime.now(UTC),
        ).limit(1)))
    if audience is None:
        return (user.binding_migrated_at is None and family_id is None and binding_id is None
                and not await requires_web_mfa(db, user))
    if not family_id or audience not in {"web", "mobile"}:
        return False
    if audience == "mobile":
        if user.binding_migrated_at is None or not binding_id:
            return False
        params = _mobile_params(user.id, family_id, binding_id)
        params["auth_org_id"] = user.organization_id
        return await db.scalar(_mobile_recheck_query(), params) is not None
    query = select(RefreshToken.id).where(
        RefreshToken.user_id == user.id, RefreshToken.family_id == family_id,
        RefreshToken.audience == audience, RefreshToken.binding_id == binding_id,
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > datetime.now(UTC),
    )
    roles = await web_roles(db, user)
    enabled = get_settings().web_mfa_enabled
    protected = enabled or await requires_web_mfa(db, user)
    if protected and not roles:
        return False
    now = datetime.now(UTC)
    if protected or (
        user.binding_migrated_at is None and not roles.intersection(MULTI_BROWSER_ROLES)
    ):
        methods = ("webauthn",) if "super_admin" in roles else ("webauthn", "totp")
        query = query.where(
            RefreshToken.mfa_method.in_(methods),
            RefreshToken.browser_id.is_not(None),
            # Monitor mode explicitly clears step-up until a fresh proof
            # brings the session back to normal administration.
            (RefreshToken.mfa_at <= now)
            | (RefreshToken.monitor_only & RefreshToken.mfa_at.is_(None)),
        )
    monitor = await db.scalar(query.with_only_columns(RefreshToken.monitor_only).where(
        web_activity_valid(now)
    ))
    if monitor is None:
        return False
    if request is not None:
        request.state.monitor_only = monitor
    return True


WEB_ROLES = (*MULTI_BROWSER_ROLES, "supervisor", "auditor", "korlap", "client_viewer")


@cache
def _web_roles_query():
    return select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(
        UserRole.user_id == bindparam("auth_user_id"), Role.name.in_(WEB_ROLES),
        valid_web_grant(bindparam("auth_org_id")),
    )


@cache
def _registration_query():
    return select(SecurityProfile.registered_at).where(
        SecurityProfile.organization_id == bindparam("auth_org_id"),
        SecurityProfile.user_id == bindparam("auth_user_id"),
    )


def _identity(user: User):
    return {"auth_user_id": user.id, "auth_org_id": user.organization_id}


async def web_roles(db, user):
    return set(await db.scalars(_web_roles_query(), _identity(user)))


async def requires_web_mfa(db, user):
    if get_settings().web_mfa_enabled and await web_roles(db, user):
        return True
    return bool(await db.scalar(_registration_query(), _identity(user)))
