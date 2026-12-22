import asyncio
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.entities import (
    Department,
    Employee,
    EmployeeOffice,
    Office,
    Organization,
    Position,
    Role,
    User,
    UserRole,
)

STAGING_PASSWORD = "Staging-Password-123!"


@dataclass
class CompanySeed:
    name: str
    code: str
    domain: str
    lat: float
    lon: float
    city: str
    service_type: str


COMPANIES = [
    CompanySeed(
        name="Sopo Lentera Mandiri",
        code="SLM",
        domain="sopolenteramandiri.com",
        lat=-6.1389121,
        lon=106.9034794,
        city="Jakarta",
        service_type="security",
    ),
    CompanySeed(
        name="Griya Resik Mandiri",
        code="GRM",
        domain="griyaresikmandiri.com",
        lat=-7.2963756,
        lon=112.7604964,
        city="Surabaya",
        service_type="cleaning",
    ),
]

REQUIRED_ROLES = {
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


async def ensure_roles(db: AsyncSession) -> dict[str, Role]:
    roles: dict[str, Role] = {}
    for name, desc in REQUIRED_ROLES.items():
        role = await db.scalar(select(Role).where(Role.name == name))
        if not role:
            role = Role(name=name, description=desc)
            db.add(role)
            await db.flush()
        roles[name] = role
    return roles


async def get_or_create(db: AsyncSession, model, where, defaults):
    obj = await db.scalar(select(model).where(*where))
    if obj:
        return obj, False
    obj = model(**defaults)
    db.add(obj)
    await db.flush()
    return obj, True


async def ensure_user_with_roles(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    email: str,
    full_name: str,
    password: str,
    roles: list[Role],
    office_id: uuid.UUID | None = None,
) -> User:
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if not user:
        user = User(
            organization_id=organization_id,
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
            is_active=True,
        )
        db.add(user)
        await db.flush()
    for role in roles:
        existing = await db.scalar(
            select(UserRole).where(
                UserRole.user_id == user.id,
                UserRole.role_id == role.id,
                UserRole.organization_id == organization_id,
                UserRole.office_id == office_id,
            )
        )
        if not existing:
            db.add(UserRole(user_id=user.id, role_id=role.id, organization_id=organization_id, office_id=office_id))
    await db.flush()
    return user


async def seed_company(db: AsyncSession, roles: dict[str, Role], spec: CompanySeed) -> dict:
    org, org_created = await get_or_create(
        db, Organization,
        [Organization.code == spec.code],
        {
            "name": spec.name,
            "code": spec.code,
            "description": f"Staging company. Domain: {spec.domain}",
            "email": f"admin@{spec.domain}",
            "phone": None,
            "address": spec.city,
            "timezone": "Asia/Jakarta",
            "status": "active",
            "service_type": spec.service_type,
        },
    )
    if not org_created:
        if not org.service_type:
            org.service_type = spec.service_type
        # keep domain visible for staging
        if spec.domain not in (org.description or ""):
            org.description = (org.description or "") + f" | Domain: {spec.domain}"

    office, _ = await get_or_create(
        db, Office,
        [Office.organization_id == org.id, Office.code == f"{spec.code}-HQ"],
        {
            "organization_id": org.id,
            "name": f"{spec.name} HQ",
            "code": f"{spec.code}-HQ",
            "address": f"{spec.city} - {spec.domain}",
            "latitude": spec.lat,
            "longitude": spec.lon,
            "geofence_radius": 150,
            "timezone": "Asia/Jakarta",
            "status": "active",
        },
    )

    dept, _ = await get_or_create(
        db, Department,
        [Department.organization_id == org.id, Department.code == "SEC"],
        {
            "organization_id": org.id,
            "name": "Security Operations",
            "code": "SEC",
            "description": "Staging security department",
            "status": "active",
        },
    )
    pos_guard, _ = await get_or_create(
        db, Position,
        [Position.organization_id == org.id, Position.code == "SEC-GUARD"],
        {
            "organization_id": org.id,
            "name": "Security Guard",
            "code": "SEC-GUARD",
            "description": "Staging security personnel",
            "status": "active",
        },
    )
    pos_danru, _ = await get_or_create(
        db, Position,
        [Position.organization_id == org.id, Position.code == "SEC-DANRU"],
        {
            "organization_id": org.id,
            "name": "Danru / Squad Leader",
            "code": "SEC-DANRU",
            "description": "Staging squad leader",
            "status": "active",
        },
    )

    created_accounts = []

    async def ensure_employee(num: str, full_name: str, email: str, position: Position, role_names: list[str], is_danru=False):
        emp, _ = await get_or_create(
            db, Employee,
            [Employee.organization_id == org.id, Employee.employee_number == num],
            {
                "organization_id": org.id,
                "employee_number": num,
                "full_name": full_name,
                "email": email.lower(),
                "phone": None,
                "employment_type": "full_time",
                "employment_status": "active",
                "status": "active",
                "department_id": dept.id,
                "position_id": position.id,
            },
        )
        # ensure updates for reruns
        emp.full_name = full_name
        emp.email = email.lower()
        emp.department_id = dept.id
        emp.position_id = position.id
        emp.status = "active"
        emp.employment_status = "active"

        eo = await db.scalar(
            select(EmployeeOffice).where(EmployeeOffice.employee_id == emp.id, EmployeeOffice.office_id == office.id)
        )
        if not eo:
            db.add(EmployeeOffice(employee_id=emp.id, office_id=office.id, organization_id=org.id, is_primary=True))
            await db.flush()

        user = await ensure_user_with_roles(
            db,
            organization_id=org.id,
            email=email,
            full_name=full_name,
            password=STAGING_PASSWORD,
            roles=[roles[r] for r in role_names],
            office_id=office.id if "office_admin" in role_names or "squad_leader" in role_names else None,
        )
        emp.user_id = user.id
        await db.flush()
        created_accounts.append({"email": email.lower(), "name": full_name, "roles": role_names, "employee_number": num, "danru": is_danru})

    # 1 Danru
    await ensure_employee(
        f"{spec.code}-DANRU-001",
        f"{spec.name} Danru 1",
        f"danru1@{spec.domain}",
        pos_danru,
        ["squad_leader", "employee"],
        is_danru=True,
    )
    # 5 Security personnel
    for i in range(1, 6):
        await ensure_employee(
            f"{spec.code}-SEC-{i:03d}",
            f"{spec.name} Security {i}",
            f"security{i}@{spec.domain}",
            pos_guard,
            ["employee"],
        )

    # Additional staging accounts
    await ensure_user_with_roles(
        db,
        organization_id=org.id,
        email=f"hr@{spec.domain}",
        full_name=f"{spec.name} HR Admin",
        password=STAGING_PASSWORD,
        roles=[roles["hr_admin"]],
    )
    created_accounts.append({"email": f"hr@{spec.domain}", "name": f"{spec.name} HR Admin", "roles": ["hr_admin"], "employee_number": None, "danru": False})

    await ensure_user_with_roles(
        db,
        organization_id=org.id,
        email=f"client@{spec.domain}",
        full_name=f"{spec.name} Client Viewer",
        password=STAGING_PASSWORD,
        roles=[roles["client_viewer"]],
        office_id=office.id,
    )
    created_accounts.append({"email": f"client@{spec.domain}", "name": f"{spec.name} Client Viewer", "roles": ["client_viewer"], "employee_number": None, "danru": False})

    await db.commit()
    return {
        "organization": {"id": str(org.id), "name": org.name, "code": org.code, "domain": spec.domain},
        "office": {"id": str(office.id), "name": office.name, "lat": office.latitude, "lon": office.longitude},
        "accounts": created_accounts,
        "password": STAGING_PASSWORD,
    }


async def main() -> None:
    async with AsyncSessionLocal() as db:
        roles = await ensure_roles(db)
        await db.commit()
    results = []
    for spec in COMPANIES:
        async with AsyncSessionLocal() as db:
            roles = await ensure_roles(db)
            result = await seed_company(db, roles, spec)
            results.append(result)
    for r in results:
        print("\n===", r["organization"]["name"], f"({r['organization']['domain']})", "===")
        print("Org ID:", r["organization"]["id"])
        print("Office:", r["office"]["name"], r["office"]["id"], r["office"]["lat"], r["office"]["lon"])
        print("Default staging password:", r["password"])
        for a in r["accounts"]:
            print(f" - {a['email']:<35} {','.join(a['roles']):<20} {a.get('employee_number') or ''}")


if __name__ == "__main__":
    asyncio.run(main())
