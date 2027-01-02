"""Contract dates constrain contracted services only. Internal sites stay independent."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.exceptions import ConflictError
from app.core.timezones import local_zone
from app.models.contract_renewal import ContractRenewal
from app.models.entities import (
    ClientCompany,
    Office,
    Organization,
    PolicyNotice,
    Role,
    User,
    UserRole,
)
from app.models.entities import ClientServiceContract as Contract

DEFAULT_DAYS = [120, 90, 60, 30, 14, 7]
STAGES = [
    "persiapan evaluasi",
    "evaluasi performa",
    "negosiasi",
    "konfirmasi",
    "kesiapan",
    "eskalasi",
]


async def duty_allowed(db, office, line, day):
    contracts = list(
        await db.execute(
            select(Contract, ClientCompany.status)
            .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
            .where(
                Contract.organization_id == office.organization_id,
                ClientCompany.organization_id == office.organization_id,
                Contract.office_id == office.id,
                Contract.service_line == line,
            )
            .order_by(Contract.id)
            .with_for_update(read=True, of=Contract)
        )
    )
    if not contracts:
        return
    if not any(
        company == "active"
        and c.status == "active"
        and c.start_date <= day
        and (not c.end_date or c.end_date >= day)
        for c, company in contracts
    ):
        raise ConflictError("Tanggal penugasan di luar masa kontrak layanan.")


def live():
    return (
        select(Contract, Office, ContractRenewal)
        .join(Office, Office.id == Contract.office_id)
        .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
        .join(Organization, Organization.id == Contract.organization_id)
        .outerjoin(ContractRenewal, ContractRenewal.contract_id == Contract.id)
        .where(
            Office.organization_id == Contract.organization_id,
            ClientCompany.organization_id == Contract.organization_id,
            Office.deleted_at.is_(None),
            Office.status == "active",
            Organization.deleted_at.is_(None),
            Organization.status == "active",
            ClientCompany.status == "active",
            Contract.status == "active",
            Contract.end_date.is_not(None),
        )
    )


async def queue_renewals(db, now=None, *, driver_org=None):
    now = now or datetime.now(UTC)
    query = live().where(
        Contract.end_date.between(now.date() - timedelta(days=1), now.date() + timedelta(days=367))
    )
    if driver_org:
        query = query.where(
            Contract.organization_id == driver_org, Contract.service_line == "driver"
        )
    recipients = {}
    for contract, site, policy in await db.execute(query):
        days = (contract.end_date - now.astimezone(local_zone(site.timezone)).date()).days
        thresholds = policy.reminders if policy else DEFAULT_DAYS
        if days != 0 and days not in thresholds:
            continue
        org = contract.organization_id
        if org not in recipients:
            recipients[org] = list(
                await db.scalars(
                    select(User.id)
                    .join(UserRole, UserRole.user_id == User.id)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(
                        User.organization_id == org,
                        User.is_active,
                        User.deleted_at.is_(None),
                        UserRole.organization_id == org,
                        UserRole.office_id.is_(None),
                        Role.name == "hr_admin",
                    )
                    .distinct()
                )
            )
        stage = STAGES[thresholds.index(days)] if days else "penyelesaian akhir"
        prefix = "driver-contract" if contract.service_line == "driver" else "contract-renew"
        if recipients[org]:
            await db.execute(
                insert(PolicyNotice)
                .values(
                    [
                        {
                            "organization_id": org,
                            "user_id": user,
                            "event": f"{prefix}:{contract.id}:{contract.end_date}:{days}",
                            "message": f"Kontrak H-{days} · {stage}. Periksa Lokasi operasional.",
                            "email_pending": False,
                            "push_pending": True,
                        }
                        for user in recipients[org]
                    ]
                )
                .on_conflict_do_nothing(constraint="uq_policy_notice")
            )
