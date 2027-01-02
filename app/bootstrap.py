import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.core.timezones import DEFAULT_TIMEZONE
from app.models.entities import Organization, Role, User, UserRole
from app.schemas.auth import LoginRequest

DEFAULT_ROLES = {
    "super_admin": "Full system administration",
    "hr_admin": "HR administration",
    "office_admin": "Office-level administration",
    "supervisor": "Team supervision",
    "employee": "Employee self-service",
    "auditor": "Read-only audit access",
    "squad_leader": "Squad leader / Danru command scope",
    "bujp_admin": "BUJP operations administration",
    "client_viewer": "Read-only client portal access",
    "korlap": "Field coordinator / Korlap command scope",
}


async def bootstrap_organization(db):
    org = await db.scalar(
        select(Organization)
        .where(Organization.deleted_at.is_(None), Organization.status == "active")
        .order_by((Organization.code == "GRM").desc(), Organization.created_at, Organization.id)
        .limit(1)
    )
    if org is None and await db.scalar(select(Organization.id).limit(1)) is None:
        org = Organization(name="Griya Resik Mandiri", code="GRM", timezone=DEFAULT_TIMEZONE)
        db.add(org)
        await db.flush()
    return org


async def bootstrap():
    settings = get_settings()
    if not settings.bootstrap_admin_password:
        raise RuntimeError("Bootstrap requires the migration identity")
    async with AsyncSessionLocal() as db:
        org = await bootstrap_organization(db)

        role_map = {}
        for name, description in DEFAULT_ROLES.items():
            result = await db.execute(select(Role).where(Role.name == name))
            role = result.scalar_one_or_none()
            if not role:
                role = Role(name=name, description=description)
                db.add(role)
                await db.flush()
            role_map[name] = role

        # Bootstrap is for a fresh installation. Never recreate a retired login.
        if await db.scalar(select(User.id).limit(1)) is None:
            if org is None:
                raise RuntimeError("Bootstrap admin requires an active organization")
            # The initial account must be accepted by the same schema as login.
            try:
                login = LoginRequest(
                    email=settings.bootstrap_admin_email, password=settings.bootstrap_admin_password
                )
            except ValueError:
                raise RuntimeError("Bootstrap credentials do not satisfy login requirements") from None
            admin = User(
                organization_id=org.id,
                email=login.email.lower(),
                full_name=settings.bootstrap_admin_name,
                password_hash=hash_password(settings.bootstrap_admin_password),
            )
            db.add(admin)
            await db.flush()
            db.add(UserRole(user_id=admin.id, role_id=role_map["super_admin"].id))

        await db.commit()


if __name__ == "__main__":
    asyncio.run(bootstrap())
