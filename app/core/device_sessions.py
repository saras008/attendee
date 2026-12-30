from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, PersonalBinding, RefreshToken, User


def linked_employee(user: User):
    return (
        Employee.organization_id == user.organization_id,
        Employee.user_id == user.id,
        Employee.deleted_at.is_(None),
        Employee.status == "active",
        Employee.employment_status != "terminated",
    )


async def valid_session(db: AsyncSession, user: User, audience: str | None,
                        family_id: UUID | None, binding_id: UUID | None) -> bool:
    if audience is None:
        return (user.binding_migrated_at is None and family_id is None and binding_id is None
                and not await requires_web_mfa(db, user))
    if (audience == "mobile" and user.binding_migrated_at is None) or not family_id or audience not in {"web", "mobile"}:
        return False
    query = select(RefreshToken.id).where(
        RefreshToken.user_id == user.id, RefreshToken.family_id == family_id,
        RefreshToken.audience == audience, RefreshToken.binding_id == binding_id,
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > datetime.now(timezone.utc),
    )
    if audience == "web" and (user.binding_migrated_at is None or await requires_web_mfa(db, user)):
        query = query.where(RefreshToken.mfa_method == "webauthn", RefreshToken.browser_id.is_not(None))
    if audience == "mobile":
        query = query.join(PersonalBinding, PersonalBinding.id == RefreshToken.binding_id).join(
            Employee, Employee.id == PersonalBinding.employee_id
        ).where(PersonalBinding.organization_id == user.organization_id,
                PersonalBinding.user_id == user.id, PersonalBinding.state == "active",
                *linked_employee(user))
    return await db.scalar(query) is not None


async def requires_web_mfa(db, user):
    from app.core.config import get_settings
    from app.models.entities import Role, SecurityProfile, UserRole
    if await db.scalar(select(SecurityProfile.registered_at).where(
        SecurityProfile.organization_id == user.organization_id, SecurityProfile.user_id == user.id,
    )):
        return True
    return get_settings().web_mfa_enabled and bool(await db.scalar(
        select(Role.id).join(UserRole, UserRole.role_id == Role.id).where(
            UserRole.user_id == user.id, Role.name.in_(("hr_admin", "super_admin", "client_viewer")),
        ).limit(1)))
