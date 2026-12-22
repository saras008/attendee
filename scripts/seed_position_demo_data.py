import argparse
import asyncio
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import (
    ClientCompany,
    ClientCompanyUser,
    ClientServiceContract,
    Office,
    Organization,
    Position,
    Role,
    User,
    UserRole,
)

DEMO_ORGANIZATIONS = {
    "GRM": {
        "service_type": "cleaning",
        "client_name": "DEMO - Cleaning Client",
        "positions": [
            ("Cleaning Operator", "CLN-OPS", "DEMO - Cleaning service worker."),
            ("Cleaning Team Leader", "CLN-LEAD", "DEMO - Cleaning team supervisor."),
        ],
    },
    "SLM": {
        "service_type": "security",
        "client_name": "DEMO - Security Client",
        "positions": [],
    },
    "PRIMARY": {
        "service_type": "security",
        "client_name": "DEMO - Security Client",
        "positions": [
            ("Security Guard", "SEC-GUARD", "DEMO - Security service personnel."),
            ("Danru / Squad Leader", "SEC-DANRU", "DEMO - Security squad leader."),
        ],
    },
    "OTHER": {
        "service_type": "manpower",
        "client_name": "DEMO - Pending Site Setup",
        "positions": [
            ("Manpower Staff", "MNP-STAFF", "DEMO - Manpower service personnel."),
            ("Manpower Team Leader", "MNP-LEAD", "DEMO - Manpower team supervisor."),
        ],
    },
}
CLIENT_VIEWER_ORGANIZATIONS = {"GRM", "SLM"}


async def _ensure_position(
    db: AsyncSession,
    organization: Organization,
    *,
    name: str,
    code: str,
    description: str,
) -> bool:
    position = await db.scalar(
        select(Position).where(
            Position.organization_id == organization.id,
            Position.code == code,
            Position.deleted_at.is_(None),
        )
    )
    if position:
        if position.name != name or not (position.description or "").startswith("DEMO -"):
            raise RuntimeError(
                f"Refusing to overwrite existing position {organization.code}/{code}"
            )
        return False
    db.add(
        Position(
            organization_id=organization.id,
            name=name,
            code=code,
            description=description,
            status="active",
        )
    )
    return True


async def _ensure_demo_client(
    db: AsyncSession, organization: Organization, name: str
) -> tuple[ClientCompany, bool]:
    company = await db.scalar(
        select(ClientCompany).where(
            ClientCompany.organization_id == organization.id,
            ClientCompany.code == "DEMO-CLIENT",
        )
    )
    if company:
        if not company.name.startswith("DEMO -"):
            raise RuntimeError(
                f"Refusing to overwrite existing client {organization.code}/DEMO-CLIENT"
            )
        return company, False
    company = ClientCompany(
        organization_id=organization.id,
        name=name,
        code="DEMO-CLIENT",
        status="active",
    )
    db.add(company)
    await db.flush()
    return company, True


async def _ensure_contract(
    db: AsyncSession,
    organization: Organization,
    company: ClientCompany,
    office: Office,
    service_line: str,
) -> bool:
    reference = f"DEMO-{service_line.upper()}-2026"
    contract = await db.scalar(
        select(ClientServiceContract).where(
            ClientServiceContract.client_company_id == company.id,
            ClientServiceContract.office_id == office.id,
            ClientServiceContract.service_line == service_line,
            ClientServiceContract.contract_reference == reference,
        )
    )
    if contract:
        today = datetime.now(timezone.utc).date()
        if (
            contract.status != "active"
            or contract.start_date > today
            or (contract.end_date is not None and contract.end_date < today)
        ):
            raise RuntimeError(
                f"Existing demo contract is not active: {organization.code}/{reference}"
            )
        return False
    db.add(
        ClientServiceContract(
            organization_id=organization.id,
            client_company_id=company.id,
            office_id=office.id,
            service_line=service_line,
            contract_reference=reference,
            start_date=datetime.now(timezone.utc).date(),
            status="active",
        )
    )
    return True


async def _link_existing_client_viewers(
    db: AsyncSession, organization: Organization, company: ClientCompany
) -> int:
    users = (
        await db.execute(
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .join(User, User.id == UserRole.user_id)
            .where(
                UserRole.organization_id == organization.id,
                Role.name == "client_viewer",
                User.is_active.is_(True),
            )
        )
    ).scalars().all()
    linked = 0
    for user_id in users:
        mapping = await db.scalar(
            select(ClientCompanyUser).where(ClientCompanyUser.user_id == user_id)
        )
        if mapping:
            if (
                mapping.organization_id != organization.id
                or mapping.client_company_id != company.id
            ):
                raise RuntimeError(
                    f"Refusing to replace existing client mapping in {organization.code}"
                )
            continue
        db.add(
            ClientCompanyUser(
                organization_id=organization.id,
                client_company_id=company.id,
                user_id=user_id,
            )
        )
        linked += 1
    return linked


async def seed(apply: bool) -> None:
    settings = get_settings()
    if settings.app_env.strip().lower() in {"prod", "production"}:
        raise RuntimeError("Demo position data must never be seeded in production")

    async with AsyncSessionLocal() as db:
        database_name = await db.scalar(select(func.current_database()))
        if database_name != "attendance":
            raise RuntimeError(
                f"Expected the local 'attendance' database; refusing database {database_name!r}"
            )

        organizations = (
            await db.scalars(
                select(Organization).where(
                    Organization.code.in_(DEMO_ORGANIZATIONS),
                    Organization.deleted_at.is_(None),
                )
            )
        ).all()
        by_code = {organization.code: organization for organization in organizations}
        if set(by_code) != set(DEMO_ORGANIZATIONS):
            raise RuntimeError("Expected the four inspected demo organizations")
        for code, spec in DEMO_ORGANIZATIONS.items():
            if by_code[code].service_type != spec["service_type"]:
                raise RuntimeError(f"Unexpected primary service for organization {code}")

        summary = {"positions": 0, "clients": 0, "contracts": 0, "client_viewers": 0}
        for code, spec in DEMO_ORGANIZATIONS.items():
            organization = by_code[code]
            for name, position_code, description in spec["positions"]:
                summary["positions"] += await _ensure_position(
                    db,
                    organization,
                    name=name,
                    code=position_code,
                    description=description,
                )

            company, created = await _ensure_demo_client(
                db, organization, spec["client_name"]
            )
            summary["clients"] += created
            office = await db.scalar(
                select(Office)
                .where(
                    Office.organization_id == organization.id,
                    Office.status == "active",
                    Office.deleted_at.is_(None),
                )
                .order_by(Office.created_at, Office.code)
            )
            if office:
                summary["contracts"] += await _ensure_contract(
                    db, organization, company, office, spec["service_type"]
                )
            if code in CLIENT_VIEWER_ORGANIZATIONS:
                summary["client_viewers"] += await _link_existing_client_viewers(
                    db, organization, company
                )

        if not apply:
            await db.rollback()
            print(f"Dry run: would add demo records: {summary}")
            return
        await db.commit()
        print(f"Applied idempotent demo seed: {summary}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add clearly labeled local demo positions and client contracts."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the demo records. Without this flag, the transaction is rolled back.",
    )
    args = parser.parse_args()
    asyncio.run(seed(args.apply))


if __name__ == "__main__":
    main()
