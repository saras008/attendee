from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from typing import TypedDict
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import Date, DateTime, and_, case, func, literal, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.client_portal.aggregates import live_metrics, owned_day
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.release_features import enabled, portal_company_enabled, require
from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceRecord,
    BillingRun,
    CleaningActivity,
    CleaningAreaAssignment,
    ClientCompany,
    ClientCompanyUser,
    ClientServiceContract,
    Employee,
    Office,
    Organization,
    PatrolScan,
    Role,
    RosterAssignment,
    RosterPost,
    User,
    UserRole,
)
from app.permissions.context import (
    AUDITOR,
    BUJP_ADMIN,
    CLIENT_VIEWER,
    HR_ADMIN,
    OFFICE_ADMIN,
    SUPER_ADMIN,
    TenantContext,
)
from app.services.audit_service import log_audit

SERVICE_LABELS = {
    "security": "Security",
    "cleaning": "Cleaning Service",
    "manpower": "Manpower",
}
SERVICE_CODES = set(SERVICE_LABELS)


class _ServiceMetrics(TypedDict):
    service_line: str
    need: int
    filled: int
    shortfall: int
    replacement_bko: int
    estimated: bool
    verified_outputs: int
    scheduled_count: int
    on_duty_count: int
    late_count: int
    bko_replacement_count: int
    patrol_scan_count_today: int
    security_incident_count_today: int
    cleaning_area_assignment_count_today: int
    cleaning_checklist_submission_count_today: int
    cleaning_open_issue_count: int
    cleaning_inspection_count_today: int


def _client_allowed_office_ids(ctx: TenantContext) -> set[UUID]:
    return {
        grant.office_id
        for grant in ctx.grants
        if grant.name == CLIENT_VIEWER and grant.office_id is not None
    }


def _assert_customer_admin(ctx: TenantContext) -> None:
    if not (ctx.is_super_admin or HR_ADMIN in ctx.roles):
        raise ForbiddenError("Client company management permission required")
    ctx.assert_org_manage(ctx.organization_id)
    ctx.assert_read_only()


def _customer_response(
    company: ClientCompany,
    users: Iterable[UUID],
    contracts: Iterable[ClientServiceContract],
) -> dict:
    return {
        "id": company.id,
        "name": company.name,
        "code": company.code,
        "status": company.status,
        "user_ids": sorted(users, key=str),
        "contracts": [
            {
                "id": contract.id,
                "office_id": contract.office_id,
                "service_line": contract.service_line,
                "contract_reference": contract.contract_reference,
                "start_date": contract.start_date,
                "end_date": contract.end_date,
                "status": contract.status,
            }
            for contract in contracts
        ],
    }


async def _validate_customer_configuration(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    user_ids: list[UUID],
    contracts: list,
) -> None:
    if len(set(user_ids)) != len(user_ids):
        raise ValidationError("A client user may only be assigned once")

    if user_ids:
        client_user_ids = set(
            (
                await db.scalars(
                    select(User.id)
                    .join(UserRole, UserRole.user_id == User.id)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(
                        User.id.in_(user_ids),
                        User.organization_id == ctx.organization_id,
                        User.is_active.is_(True),
                        Role.name == CLIENT_VIEWER,
                        or_(
                            UserRole.organization_id.is_(None),
                            UserRole.organization_id == ctx.organization_id,
                        ),
                    )
                    .distinct()
                )
            ).all()
        )
        if client_user_ids != set(user_ids):
            raise ValidationError("Every assigned user must be active and have the client_viewer role")

    office_ids = {contract.office_id for contract in contracts}
    if office_ids:
        existing_office_ids = set(
            (
                await db.scalars(
                    select(Office.id).where(
                        Office.id.in_(office_ids),
                        Office.organization_id == ctx.organization_id,
                        Office.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        if existing_office_ids != office_ids:
            raise ValidationError("Every contracted office must belong to this organization")

    contract_keys = [
        (contract.office_id, contract.service_line, contract.contract_reference)
        for contract in contracts
    ]
    if len(set(contract_keys)) != len(contract_keys):
        raise ValidationError("Duplicate active office and service contracts are not allowed")


async def list_customers(db: AsyncSession, ctx: TenantContext) -> list[dict]:
    _assert_customer_admin(ctx)
    companies = list(
        (
            await db.scalars(
                select(ClientCompany)
                .where(ClientCompany.organization_id == ctx.organization_id)
                .order_by(ClientCompany.name.asc())
            )
        ).all()
    )
    if not companies:
        return []

    company_ids = [company.id for company in companies]
    user_rows = (
        await db.execute(
            select(ClientCompanyUser.client_company_id, ClientCompanyUser.user_id)
            .where(ClientCompanyUser.client_company_id.in_(company_ids))
        )
    ).all()
    contract_rows = list(
        (
            await db.scalars(
                select(ClientServiceContract)
                .where(ClientServiceContract.client_company_id.in_(company_ids))
                .order_by(ClientServiceContract.office_id, ClientServiceContract.service_line)
            )
        ).all()
    )
    users_by_company: dict[UUID, list[UUID]] = defaultdict(list)
    contracts_by_company: dict[UUID, list[ClientServiceContract]] = defaultdict(list)
    for company_id, user_id in user_rows:
        users_by_company[company_id].append(user_id)
    for contract in contract_rows:
        contracts_by_company[contract.client_company_id].append(contract)
    return [
        _customer_response(
            company,
            users_by_company[company.id],
            contracts_by_company[company.id],
        )
        for company in companies
    ]


async def create_customer(
    db: AsyncSession, ctx: TenantContext, payload, *, request: Request | None = None
) -> dict:
    _assert_customer_admin(ctx)
    await _validate_customer_configuration(
        db, ctx, user_ids=payload.user_ids, contracts=payload.contracts
    )
    company = ClientCompany(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        code=payload.code.upper(),
        status="active",
    )
    db.add(company)
    try:
        await db.flush()
        await _replace_customer_configuration(
            db, ctx, company, user_ids=payload.user_ids, contracts=payload.contracts
        )
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Client company or access configuration conflicts with existing data") from exc

    await log_audit(
        db,
        ctx,
        action="client_portal.customer_created",
        resource_type="client_company",
        resource_id=company.id,
        after={
            "code": company.code,
            "contract_count": len(payload.contracts),
            "user_count": len(payload.user_ids),
        },
        request=request,
    )
    contract_rows = list(
        (
            await db.scalars(
                select(ClientServiceContract).where(
                    ClientServiceContract.client_company_id == company.id
                )
            )
        ).all()
    )
    return _customer_response(company, payload.user_ids, contract_rows)


async def update_customer(
    db: AsyncSession,
    ctx: TenantContext,
    customer_id: UUID,
    payload,
    *,
    request: Request | None = None,
) -> dict:
    _assert_customer_admin(ctx)
    company = await db.scalar(
        select(ClientCompany).where(
            ClientCompany.id == customer_id,
            ClientCompany.organization_id == ctx.organization_id,
        )
    )
    if company is None:
        raise NotFoundError("Client company not found")
    before = {"name": company.name, "status": company.status}
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == "name":
            value = value.strip()
        setattr(company, key, value)
    await db.flush()
    user_ids = list(
        (
            await db.scalars(
                select(ClientCompanyUser.user_id).where(
                    ClientCompanyUser.client_company_id == company.id
                )
            )
        ).all()
    )
    contracts = list(
        (
            await db.scalars(
                select(ClientServiceContract).where(
                    ClientServiceContract.client_company_id == company.id
                )
            )
        ).all()
    )
    await log_audit(
        db,
        ctx,
        action="client_portal.customer_updated",
        resource_type="client_company",
        resource_id=company.id,
        before=before,
        after={"name": company.name, "status": company.status},
        request=request,
    )
    return _customer_response(company, user_ids, contracts)


async def _replace_customer_configuration(
    db: AsyncSession,
    ctx: TenantContext,
    company: ClientCompany,
    *,
    user_ids: list[UUID],
    contracts: list,
) -> None:
    retained = set(await db.scalars(select(ClientCompanyUser.user_id).where(
        ClientCompanyUser.organization_id == company.organization_id,
        ClientCompanyUser.client_company_id == company.id).with_for_update()))
    from app.models.pic import PicRequest
    changed = retained.symmetric_difference(user_ids)
    if changed and await db.scalar(select(PicRequest.id).where(PicRequest.user_id.in_(changed))):
        raise ConflictError("Gunakan verifikasi PIC untuk mengubah anggota portal")
    await db.execute(
        ClientCompanyUser.__table__.delete().where(
            ClientCompanyUser.organization_id == company.organization_id,
            ClientCompanyUser.client_company_id == company.id,
            ClientCompanyUser.user_id.not_in(user_ids),
        )
    )
    # A configuration replacement must preserve contract ids and dependent records.
    from app.site_clients.terms import guard_legacy
    existing = await db.scalars(
        select(ClientServiceContract).where(
            ClientServiceContract.organization_id == company.organization_id,
            ClientServiceContract.client_company_id == company.id,
        ).order_by(ClientServiceContract.id).with_for_update()
    )
    incoming = {(c.office_id, c.service_line, c.contract_reference): c for c in contracts}
    placements = {}
    for item in existing:
        key = (item.office_id, item.service_line, item.contract_reference)
        if key in placements:
            raise ConflictError("Identitas kontrak ganda, periksa referensi terlebih dahulu.")
        placements[key] = item
        replacement = incoming.get(key)
        desired = (replacement.start_date, replacement.end_date, replacement.status) if replacement else (
            item.start_date, item.end_date, "inactive"
        )
        if (item.start_date, item.end_date, item.status) != desired:
            await guard_legacy(db, item, replacement=desired)
            item.start_date, item.end_date, item.status = desired
    db.add_all(
        [
            ClientCompanyUser(
                organization_id=ctx.organization_id,
                client_company_id=company.id,
                user_id=user_id,
            )
            for user_id in user_ids if user_id not in retained
        ]
    )
    db.add_all(
        [
            ClientServiceContract(
                organization_id=ctx.organization_id,
                client_company_id=company.id,
                office_id=contract.office_id,
                service_line=contract.service_line,
                contract_reference=contract.contract_reference,
                start_date=contract.start_date,
                end_date=contract.end_date,
                status=contract.status,
            )
            for contract in contracts
            if (contract.office_id, contract.service_line, contract.contract_reference) not in placements
        ]
    )


async def configure_customer(
    db: AsyncSession,
    ctx: TenantContext,
    customer_id: UUID,
    payload,
    *,
    request: Request | None = None,
) -> dict:
    _assert_customer_admin(ctx)
    company = await db.scalar(
        select(ClientCompany).where(
            ClientCompany.id == customer_id,
            ClientCompany.organization_id == ctx.organization_id,
        ).with_for_update()
    )
    if company is None:
        raise NotFoundError("Client company not found")
    await _validate_customer_configuration(
        db, ctx, user_ids=payload.user_ids, contracts=payload.contracts
    )
    await _replace_customer_configuration(
        db, ctx, company, user_ids=payload.user_ids, contracts=payload.contracts
    )
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Client company access configuration conflicts with another customer") from exc
    contracts = list(
        (
            await db.scalars(
                select(ClientServiceContract).where(
                    ClientServiceContract.client_company_id == company.id
                )
            )
        ).all()
    )
    await log_audit(
        db,
        ctx,
        action="client_portal.customer_configuration_updated",
        resource_type="client_company",
        resource_id=company.id,
        after={
            "contract_count": len(payload.contracts),
            "user_count": len(payload.user_ids),
        },
        request=request,
    )
    return _customer_response(company, payload.user_ids, contracts)


def ambiguous_duty(company_id: UUID):
    # Exclude historical dates shared by more than one customer as well.
    other = aliased(ClientServiceContract)
    return select(other.id).where(
        other.organization_id == RosterAssignment.organization_id,
        other.office_id == RosterAssignment.office_id,
        other.service_line == RosterAssignment.service_line,
        other.client_company_id != company_id,
        other.status == "active",
        other.start_date <= RosterAssignment.duty_date,
        or_(other.end_date.is_(None), other.end_date >= RosterAssignment.duty_date),
    ).correlate(RosterAssignment).exists()


async def _client_contract_scope(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    today: date,
    instant: datetime | None = None,
) -> tuple[ClientCompany, dict[UUID, set[str]]]:
    if not any(g.name == CLIENT_VIEWER and g.organization_id == ctx.organization_id for g in ctx.grants):
        raise ForbiddenError("Akun klien di luar organisasi")
    # Check competing owners in the same snapshot as the user's contracts.
    other = aliased(ClientServiceContract)
    instant = instant or datetime.now(UTC)
    c = ClientServiceContract
    query = (
        select(ClientCompany, c.office_id, c.service_line, Office.timezone,
               c.start_date, c.end_date, other.start_date, other.end_date)
        .select_from(ClientCompany)
        .join(ClientCompanyUser, ClientCompanyUser.client_company_id == ClientCompany.id)
        .join(c, c.client_company_id == ClientCompany.id)
        .join(Office, Office.id == c.office_id)
        .outerjoin(other, and_(
            other.organization_id == c.organization_id,
            other.id != c.id if ctx.pic_contract_id else other.client_company_id != ClientCompany.id,
            other.office_id == c.office_id,
            other.service_line == c.service_line,
            other.status == "active",
            other.start_date <= today + timedelta(days=2),
            or_(other.end_date.is_(None), other.end_date >= today - timedelta(days=2)),
        ))
        .where(
            ClientCompanyUser.user_id == ctx.user.id,
            ClientCompanyUser.organization_id == ctx.organization_id,
            ClientCompany.organization_id == ctx.organization_id,
            ClientCompany.status == "active",
            Office.organization_id == ctx.organization_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
            c.organization_id == ctx.organization_id,
            c.status == "active",
            c.start_date <= today + timedelta(days=2),
            or_(c.end_date.is_(None), c.end_date >= today - timedelta(days=2)),
        )
    )
    if ctx.pic_contract_id:
        query = query.where(c.id == ctx.pic_contract_id)
    rows = []
    for company, office, line, zone, start, end, first, last in await db.execute(query):
        day = instant.astimezone(local_zone(zone)).date()
        if start <= day and (end is None or day <= end):
            shared = first is not None and first <= day and (last is None or day <= last)
            rows.append((company, office, line, shared))
    if not rows:
        raise ForbiddenError("Active client company and service contracts are required")

    company = rows[0][0]
    if not portal_company_enabled(company.id):
        raise ForbiddenError("Portal belum diaktifkan untuk klien ini.")
    if any(item.id != company.id for item, _, _, _ in rows):
        raise ForbiddenError("Ambiguous client membership")
    services_by_office: dict[UUID, set[str]] = defaultdict(set)
    for _, office_id, service_line, _ in rows:
        if service_line in SERVICE_CODES:
            services_by_office[office_id].add(service_line)

    explicit_offices = _client_allowed_office_ids(ctx)
    if explicit_offices:
        services_by_office = {
            office_id: services
            for office_id, services in services_by_office.items()
            if office_id in explicit_offices
        }
    if not services_by_office:
        raise ForbiddenError("No contracted office is within the user's access scope")
    # Ordinary roster assignments carry a site and service, but no customer ID.
    # With two simultaneous owners we cannot attribute any such records safely.
    if any(
        shared and line in services_by_office.get(office, ())
        for _, office, line, shared in rows
    ):
        raise ForbiddenError("Ambiguous client contract scope")
    return company, services_by_office


def _assert_internal_portal_scope(ctx: TenantContext) -> set[UUID]:
    allowed_roles = {
        CLIENT_VIEWER,
        HR_ADMIN,
        AUDITOR,
        OFFICE_ADMIN,
        BUJP_ADMIN,
        SUPER_ADMIN,
    }
    if not (ctx.is_super_admin or ctx.roles & allowed_roles):
        raise ForbiddenError("Client portal access required")
    if ctx.is_super_admin or HR_ADMIN in ctx.roles or AUDITOR in ctx.roles:
        return set()
    allowed = set(ctx.office_ids or ctx.employee_office_ids)
    if not allowed:
        raise ForbiddenError("Office scope is required")
    return allowed


def _active_service_scope(
    offices: list[Office],
    services_by_office: dict[UUID, set[str]],
) -> dict[UUID, set[str]]:
    office_ids = {office.id for office in offices}
    return {
        office_id: services
        for office_id, services in services_by_office.items()
        if office_id in office_ids and services
    }


async def _contract_counts(db, roster, attendance, services, metrics, company, today):
    """Count authorized office/service pairs without loading names or capping totals."""
    pairs = [(office, line) for office, lines in services.items() for line in lines]
    assignment_line = func.coalesce(
        func.nullif(RosterAssignment.service_line, ""), RosterPost.service_line
    )
    duty_line = func.coalesce(
        func.nullif(AttendanceRecord.service_line_at_entry, ""),
        func.nullif(RosterAssignment.service_line, ""),
    )
    scheduled = (
        roster.with_only_columns(
            assignment_line.label("service"),
            func.count().label("scheduled"),
            func.count(RosterAssignment.bko_assignment_id).label("bko"),
            literal(0).label("present"),
            literal(0).label("late"),
        )
        .where(
            tuple_(RosterAssignment.office_id, assignment_line).in_(pairs),
            RosterAssignment.status.in_(("assigned", "checked_in")),
        )
        .group_by(assignment_line)
    )
    present = (
        attendance.with_only_columns(
            duty_line,
            literal(0),
            literal(0),
            func.count(),
            func.count().filter(AttendanceRecord.late_minutes > 0),
        )
        .where(
            tuple_(AttendanceRecord.office_id, duty_line).in_(pairs),
            AttendanceRecord.assignment_review_required.is_(False),
            AttendanceRecord.approval_status.not_in(("pending", "rejected")),
            owned_day(company, today, AttendanceRecord.office_id, duty_line, AttendanceRecord.attendance_date),
        )
        .group_by(duty_line)
    )
    for line, scheduled_count, bko, present_count, late in await db.execute(
        scheduled.union_all(present)
    ):
        metrics[line]["scheduled_count"] += scheduled_count
        metrics[line]["on_duty_count"] += present_count
        metrics[line]["late_count"] += late
        if line == "manpower":
            metrics[line]["bko_replacement_count"] += bko


async def overview(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    office_id: UUID | None = None,
    request: Request | None = None,
) -> dict:
    require("client_portal")
    now_utc = datetime.now(UTC)
    organization = await db.get(Organization, ctx.organization_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organization not found")
    if organization.status != "active":
        raise ForbiddenError("Organisasi tidak aktif")
    tenant_timezone = ZoneInfo(organization.timezone)
    today = now_utc.astimezone(tenant_timezone).date()
    today_start = datetime.combine(today, time.min, tzinfo=tenant_timezone)
    next_day_start = today_start + timedelta(days=1)

    client_company = None
    if ctx.is_client_viewer:
        client_company, services_by_office = await _client_contract_scope(db, ctx, today=today, instant=now_utc)
    else:
        allowed = _assert_internal_portal_scope(ctx)
        services_by_office = {}

    office_stmt = select(Office).where(
        Office.organization_id == ctx.organization_id,
        Office.deleted_at.is_(None),
        Office.status == "active",
    )
    if ctx.is_client_viewer:
        office_stmt = office_stmt.where(Office.id.in_(services_by_office))
    elif allowed:
        office_stmt = office_stmt.where(Office.id.in_(allowed))
    if office_id is not None:
        if ctx.is_client_viewer and office_id not in services_by_office:
            raise ForbiddenError("Office is not included in an active client contract")
        if not ctx.is_client_viewer and not ctx.can_access_office(ctx.organization_id, office_id):
            raise ForbiddenError("Office scope required")
        office_stmt = office_stmt.where(Office.id == office_id)
    offices = list((await db.scalars(office_stmt.order_by(Office.name.asc()))).all())
    office_ids = [office.id for office in offices]
    services_by_office = _active_service_scope(offices, services_by_office)
    if not ctx.is_client_viewer:
        services_by_office = {office.id: set(SERVICE_CODES) for office in offices}

    active_service_codes = sorted(
        {service for services in services_by_office.values() for service in services}
    )
    service_metrics_by_code: dict[str, _ServiceMetrics] = {
        code: {
            "service_line": code,
            "need": 0,
            "filled": 0,
            "shortfall": 0,
            "replacement_bko": 0,
            "estimated": False,
            "verified_outputs": 0,
            "scheduled_count": 0,
            "on_duty_count": 0,
            "late_count": 0,
            "bko_replacement_count": 0,
            "patrol_scan_count_today": 0,
            "security_incident_count_today": 0,
            "cleaning_area_assignment_count_today": 0,
            "cleaning_checklist_submission_count_today": 0,
            "cleaning_open_issue_count": 0,
            "cleaning_inspection_count_today": 0,
        }
        for code in active_service_codes
    }
    services = [
        {"code": code, "label": SERVICE_LABELS[code]}
        for code in sorted(active_service_codes, key=lambda value: list(SERVICE_LABELS).index(value))
    ]
    office_by_id = {office.id: office for office in offices}
    sites = [
        {
            "office_id": office.id,
            "office_name": office.name,
            "service_lines": sorted(
                services_by_office[office.id],
                key=lambda value: list(SERVICE_LABELS).index(value),
            ),
        }
        for office in offices
    ]

    # Compare every date against the same instant, including sites across midnight.
    starts = {
        site.id: datetime.combine(now_utc.astimezone(local_zone(site.timezone)).date(),
                                  time.min, tzinfo=local_zone(site.timezone))
        for site in offices
    } if client_company else {}

    def per_site(column, values, fallback, sql_type):
        if not values:
            return fallback
        if len(set(values.values())) == 1:
            return next(iter(values.values()))
        # Bind explicit SQL types for CASE, including timezone-aware datetime subclasses.
        return case(
            {key: literal(value, type_=sql_type) for key, value in values.items()},
            value=column,
        )

    def day_at(column):
        return per_site(column, {key: value.date() for key, value in starts.items()}, today, Date())

    def in_day(timestamp, column):
        start = per_site(column, starts, today_start, DateTime(timezone=True))
        end = per_site(column, {key: value + timedelta(days=1) for key, value in starts.items()}, next_day_start, DateTime(timezone=True))
        return and_(timestamp >= start, timestamp < end)

    roster_rows: list[dict] = []
    if office_ids:
        roster_stmt = (
            select(RosterAssignment, RosterPost, Employee, Office)
            .select_from(RosterAssignment)
            .join(RosterPost, and_(
                RosterPost.id == RosterAssignment.post_id,
                RosterPost.organization_id == RosterAssignment.organization_id,
                RosterPost.office_id == RosterAssignment.office_id,
            ))
            .join(Employee, Employee.id == RosterAssignment.employee_id)
            .join(Office, Office.id == RosterAssignment.office_id)
            .where(
                RosterAssignment.organization_id == ctx.organization_id,
                RosterAssignment.office_id.in_(office_ids),
                RosterAssignment.duty_date == day_at(RosterAssignment.office_id),
                RosterAssignment.status != "cancelled",
                Employee.organization_id == ctx.organization_id,
                Employee.deleted_at.is_(None),
                Office.organization_id == ctx.organization_id,
            )
        )
        attendance_stmt = (
            select(AttendanceRecord, Employee, Office, RosterAssignment.service_line, RosterPost.name)
            .select_from(AttendanceRecord)
            .join(Employee, Employee.id == AttendanceRecord.employee_id)
            .join(Office, Office.id == AttendanceRecord.office_id)
            .outerjoin(RosterAssignment, and_(
                RosterAssignment.attendance_record_id == AttendanceRecord.id,
                RosterAssignment.organization_id == AttendanceRecord.organization_id,
                RosterAssignment.employee_id == AttendanceRecord.employee_id,
                RosterAssignment.office_id == AttendanceRecord.office_id,
                RosterAssignment.status.not_in(("cancelled", "replaced")),
            ))
            .outerjoin(RosterPost, and_(
                RosterPost.id == RosterAssignment.post_id,
                RosterPost.organization_id == RosterAssignment.organization_id,
                RosterPost.office_id == RosterAssignment.office_id,
            ))
            .where(
                AttendanceRecord.organization_id == ctx.organization_id,
                AttendanceRecord.office_id.in_(office_ids),
                AttendanceRecord.actual_check_in.is_not(None),
                AttendanceRecord.actual_check_out.is_(None),
                Employee.organization_id == ctx.organization_id,
                Employee.deleted_at.is_(None),
                Office.organization_id == ctx.organization_id,
            )
        )
    on_duty: list[dict] = []
    if office_ids and ctx.is_client_viewer:
        await _contract_counts(db, roster_stmt, attendance_stmt, services_by_office, service_metrics_by_code, client_company, day_at(AttendanceRecord.office_id))
        await live_metrics(db, client_company, day_at, now_utc, office_by_id, services_by_office, service_metrics_by_code)
    elif office_ids:
        roster_stmt = roster_stmt.order_by(RosterAssignment.planned_start.asc()).limit(500)
        attendance_stmt = attendance_stmt.order_by(AttendanceRecord.actual_check_in.desc()).limit(200)
        for assignment, post, employee, office in (await db.execute(roster_stmt)).all():
            service_line = assignment.service_line or post.service_line
            if service_line not in services_by_office.get(office.id, set()):
                continue
            service_metrics = service_metrics_by_code.get(service_line)
            if service_metrics and assignment.status in {"assigned", "checked_in"}:
                service_metrics["scheduled_count"] += 1
                if service_line == "manpower" and assignment.bko_assignment_id is not None:
                    service_metrics["bko_replacement_count"] += 1
            roster_rows.append(
                {
                    "id": assignment.id,
                    "office_id": office.id,
                    "office_name": office.name,
                    "service_line": service_line,
                    "post_name": post.name,
                    "employee_name": employee.full_name,
                    "employee_code": employee.employee_number,
                    "planned_start": assignment.planned_start,
                    "planned_end": assignment.planned_end,
                    "status": assignment.status,
                }
            )
        for record, employee, office, assignment_service, post_name in (await db.execute(attendance_stmt)).all():
            service_line = record.service_line_at_entry or assignment_service or employee.service_line
            late = bool((record.late_minutes or 0) > 0)
            service_metrics = service_metrics_by_code.get(service_line or "")
            if service_metrics:
                service_metrics["on_duty_count"] += 1
                if late:
                    service_metrics["late_count"] += 1
            on_duty.append(
                {
                    "employee_id": employee.id,
                    "employee_name": employee.full_name,
                    "employee_code": employee.employee_number,
                    "service_line": service_line,
                    "post_name": post_name,
                    "service_line_source": "assignment" if assignment_service else "employee",
                    "office_id": office.id,
                    "office_name": office.name,
                    "shift_label": None,
                    "check_in_at": record.actual_check_in,
                    "status": "Terlambat" if late else "Hadir",
                    "late": late,
                    "evidence_available": False,
                }
            )

    patrol_logs: list[dict] = []
    security_office_ids = [
        current_office_id
        for current_office_id, service_lines in services_by_office.items()
        if "security" in service_lines
    ]
    if security_office_ids:
        scan_counts = (
            await db.execute(
                select(PatrolScan.finding_status, func.count(PatrolScan.id))
                .where(
                    PatrolScan.organization_id == ctx.organization_id,
                    PatrolScan.office_id.in_(security_office_ids),
                    in_day(PatrolScan.scanned_at, PatrolScan.office_id),
                )
                .group_by(PatrolScan.finding_status)
            )
        ).all()
        security_metrics = service_metrics_by_code.get("security")
        if security_metrics:
            for finding_status, count in scan_counts:
                security_metrics["patrol_scan_count_today"] += count
                if finding_status == "incident":
                    security_metrics["security_incident_count_today"] += count

    if security_office_ids and not ctx.is_client_viewer:
        scan_stmt = (
            select(PatrolScan, Employee, Office)
            .join(Employee, Employee.id == PatrolScan.employee_id)
            .join(Office, Office.id == PatrolScan.office_id)
            .where(
                PatrolScan.organization_id == ctx.organization_id,
                PatrolScan.office_id.in_(security_office_ids),
                PatrolScan.scanned_at >= today_start,
                PatrolScan.scanned_at < next_day_start,
                Employee.organization_id == ctx.organization_id,
                Office.organization_id == ctx.organization_id,
            )
            .order_by(PatrolScan.scanned_at.desc())
            .limit(20)
        )
        for scan, employee, office in (await db.execute(scan_stmt)).all():
            status = (
                "normal"
                if scan.finding_status == "normal"
                else "insiden"
                if scan.finding_status == "incident"
                else "temuan"
            )
            patrol_logs.append(
                {
                    "id": scan.id,
                    "time": scan.scanned_at,
                    "office_id": office.id,
                    "office_name": office.name,
                    "service_line": "security",
                    "location": office.name,
                    "status": status,
                    "detail": f"{employee.full_name} patrol scan: {scan.finding_status}",
                    "resolution": "Tercatat" if status == "normal" else "Perlu review",
                }
            )

    cleaning_office_ids = [
        current_office_id
        for current_office_id, service_lines in services_by_office.items()
        if "cleaning" in service_lines
    ]
    cleaning_metrics = service_metrics_by_code.get("cleaning")
    if cleaning_office_ids and cleaning_metrics:
        area_assignment_count = await db.scalar(
            select(func.count(CleaningAreaAssignment.id))
            .join(
                RosterAssignment,
                RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id,
            )
            .where(
                CleaningAreaAssignment.organization_id == ctx.organization_id,
                CleaningAreaAssignment.office_id.in_(cleaning_office_ids),
                CleaningAreaAssignment.status == "active",
                RosterAssignment.organization_id == ctx.organization_id,
                RosterAssignment.duty_date == day_at(RosterAssignment.office_id),
                RosterAssignment.office_id == CleaningAreaAssignment.office_id,
                RosterAssignment.service_line == "cleaning",
                RosterAssignment.status.not_in(("cancelled", "replaced")),
            )
        )
        cleaning_metrics["cleaning_area_assignment_count_today"] = (
            area_assignment_count or 0
        )

        open_issue_count = await db.scalar(
            select(func.count(CleaningActivity.id))
            .join(
                CleaningAreaAssignment,
                CleaningAreaAssignment.id == CleaningActivity.area_assignment_id,
            )
            .where(
                CleaningActivity.organization_id == ctx.organization_id,
                CleaningActivity.activity_type == "issue",
                in_day(CleaningActivity.created_at, CleaningAreaAssignment.office_id),
                CleaningActivity.status.in_(("open", "acknowledged")),
                CleaningAreaAssignment.roster_assignment_id.in_(
                    select(RosterAssignment.id).where(
                        RosterAssignment.organization_id == ctx.organization_id,
                        RosterAssignment.office_id == CleaningAreaAssignment.office_id,
                        RosterAssignment.service_line == "cleaning",
                        RosterAssignment.duty_date == day_at(RosterAssignment.office_id),
                        RosterAssignment.status.not_in(("cancelled", "replaced")),
                    )
                ),
                CleaningAreaAssignment.organization_id == ctx.organization_id,
                CleaningAreaAssignment.office_id.in_(cleaning_office_ids),
            )
        )
        cleaning_metrics["cleaning_open_issue_count"] = open_issue_count or 0

        activity_counts = (
            await db.execute(
                select(
                    CleaningActivity.activity_type,
                    func.count(CleaningActivity.id),
                )
                .join(
                    CleaningAreaAssignment,
                    CleaningAreaAssignment.id == CleaningActivity.area_assignment_id,
                )
                .join(
                    RosterAssignment,
                    RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id,
                )
                .where(
                    CleaningActivity.organization_id == ctx.organization_id,
                    in_day(CleaningActivity.created_at, CleaningAreaAssignment.office_id),
                    CleaningAreaAssignment.organization_id == ctx.organization_id,
                    CleaningAreaAssignment.office_id.in_(cleaning_office_ids),
                    RosterAssignment.organization_id == ctx.organization_id,
                    RosterAssignment.duty_date == day_at(RosterAssignment.office_id),
                    RosterAssignment.office_id == CleaningAreaAssignment.office_id,
                    RosterAssignment.service_line == "cleaning",
                    RosterAssignment.status.not_in(("cancelled", "replaced")),
                )
                .group_by(CleaningActivity.activity_type)
            )
        ).all()
        for activity_type, count in activity_counts:
            if activity_type == "checklist":
                cleaning_metrics["cleaning_checklist_submission_count_today"] += count
            elif activity_type == "inspection":
                cleaning_metrics["cleaning_inspection_count_today"] += count

    billing_reports: list[dict] = []
    # Approval alone does not establish publication or a Finance grant.
    if office_ids and enabled("billing") and not ctx.is_client_viewer:
        billing_stmt = (
            select(BillingRun)
            .where(
                BillingRun.organization_id == ctx.organization_id,
                BillingRun.status == "approved",
                or_(BillingRun.office_id.in_(office_ids), BillingRun.office_id.is_(None)),
            )
            .order_by(BillingRun.period_start.desc())
            .limit(50)
        )
        for run in (await db.scalars(billing_stmt)).all():
            report_rows = []
            for row in run.rows or []:
                try:
                    row_office_id = UUID(str(row.get("office_id")))
                except (TypeError, ValueError):
                    continue
                service_line = row.get("service_line") or run.service_line
                if (
                    row_office_id not in services_by_office
                    or service_line not in services_by_office[row_office_id]
                    or row_office_id not in office_by_id
                ):
                    continue
                report_rows.append(
                    {
                        "office_id": row_office_id,
                        "office_name": office_by_id[row_office_id].name,
                        "service_line": service_line,
                        "scheduled": row.get("scheduled", 0),
                        "present": row.get("present", 0),
                        "bko": row.get("bko", 0),
                        "alpha": row.get("alpha", 0),
                        "sick": row.get("sick", 0),
                        "izin": row.get("izin", 0),
                        "regular_hours": row.get("regular_hours", 0),
                        "overtime_hours": row.get("overtime_hours", 0),
                        "sla_pct": row.get("sla_pct", 0),
                    }
                )
            if report_rows:
                billing_reports.append(
                    {
                        "id": run.id,
                        "period_start": run.period_start,
                        "period_end": run.period_end,
                        "rows": report_rows,
                    }
                )

    for metric in service_metrics_by_code.values():
        if ctx.is_client_viewer:
            metric["coverage_pct"] = (
                round(100 * metric["filled"] / metric["need"], 1) if metric["need"] else None
            )
            continue
        scheduled = metric["scheduled_count"]
        metric["coverage_pct"] = (
            min(100, round(100 * metric["on_duty_count"] / scheduled, 1)) if scheduled else None
        )
    now = datetime.now(UTC)
    pic_access = {}
    if ctx.pic_contract_id:
        from app.models.pic import PicRequest
        grant = await db.scalar(select(PicRequest).where(
            PicRequest.user_id == ctx.user.id, PicRequest.contract_id == ctx.pic_contract_id,
            PicRequest.status == "approved",
        ))
        if grant:
            pic_access = {"pic_profile": grant.profile, "pic_delegate": grant.operation == "delegate"}
    present_count = len(on_duty)
    expected_count = sum(row["status"] in {"assigned", "checked_in"} for row in roster_rows)
    late_count = sum(row["late"] for row in on_duty)
    if ctx.is_client_viewer:
        present_count = sum(metric["on_duty_count"] for metric in service_metrics_by_code.values())
        expected_count = sum(metric["scheduled_count"] for metric in service_metrics_by_code.values())
        late_count = sum(metric["late_count"] for metric in service_metrics_by_code.values())
    payload = {
        "summary": {
            "generated_at": now,
            "site_count": len(offices),
            "on_duty_count": present_count,
            "expected_count": expected_count,
            "late_count": late_count,
            "incident_count": sum(
                metric["security_incident_count_today"]
                for metric in service_metrics_by_code.values()
            ),
        },
        "services": services,
        "service_metrics": [
            service_metrics_by_code[code] for code in active_service_codes
        ],
        "sites": sites,
        "on_duty": [] if ctx.is_client_viewer else on_duty,
        "roster": [] if ctx.is_client_viewer or not enabled("roster") else roster_rows,
        "patrol_logs": [] if ctx.is_client_viewer else patrol_logs,
        "billing_reports": billing_reports,
        "access": {
            **pic_access,
            "scope": "client_contract" if ctx.is_client_viewer else "scoped",
            "office_ids": [str(current_office_id) for current_office_id in office_ids],
            "read_only": True,
        },
        "scope": {
            "organization_id": str(ctx.organization_id),
            "office_ids": [str(current_office_id) for current_office_id in office_ids],
        },
        "organization": (
            {"id": str(client_company.id), "name": client_company.name}
            if client_company
            else {"id": str(organization.id), "name": organization.name}
        ),
    }
    await log_audit(
        db,
        ctx,
        action="client_portal.overview_read",
        resource_type="client_portal",
        resource_id=client_company.id if client_company else None,
        organization_id=ctx.organization_id,
        after={
            "office_count": len(office_ids),
            "service_count": len(active_service_codes),
            "on_duty_count": present_count,
        },
        request=request,
    )
    return payload
