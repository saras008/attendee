import hashlib
import json
from datetime import date
import re
from uuid import UUID, uuid4

from fastapi import Request
from sqlalchemy import distinct, func, false, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_date, local_now
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientServiceContract,
    Employee,
    EmployeeOffice,
    Office,
)
from app.permissions.context import AUDITOR, HR_ADMIN, OFFICE_ADMIN, SUPER_ADMIN, TenantContext
from app.schemas.office import OfficeCreate, OfficeUpdate
from app.services import office_service
from app.services.audit_service import log_audit
from app.site_clients.schemas import SiteClientCreate, SiteClientUpdate
from app.site_clients.terms import guard_legacy

SITE_MANAGER_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN}
SITE_READ_ROLES = SITE_MANAGER_ROLES | {AUDITOR}
PRESENT_STATUSES = ("present", "late")
EXPIRY_WINDOW_DAYS = 30


def _require_reader(ctx: TenantContext) -> None:
    if ctx.is_client_viewer or not (ctx.roles & SITE_READ_ROLES):
        raise ForbiddenError("Site & client access required")


def _require_manager(ctx: TenantContext, organization_id: UUID) -> None:
    if not (ctx.roles & SITE_MANAGER_ROLES):
        raise ForbiddenError("Site & client management access required")
    ctx.assert_org_manage(organization_id)
    ctx.assert_read_only()


def _scoped_offices_stmt(ctx: TenantContext):
    stmt = select(Office).where(Office.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(Office.organization_id.in_(ctx.organization_ids))
    if OFFICE_ADMIN in ctx.roles:
        allowed = ctx.office_ids or ctx.employee_office_ids
        stmt = stmt.where(Office.id.in_(allowed)) if allowed else stmt.where(false())
    return stmt


def _local_today(timezone: str) -> date:
    return local_date(local_now(timezone), timezone)


def _generate_code(prefix: str, name: str) -> str:
    slug = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")[:30]
    suffix = uuid4().hex[:6].upper()
    return f"{slug}-{suffix}" if slug else f"{prefix}-{uuid4().hex[:8].upper()}"


def _is_active_contract(start_date: date, end_date: date | None, today: date) -> bool:
    return start_date <= today and (end_date is None or end_date >= today)


async def _build_rows(db: AsyncSession, offices: list[Office]) -> list[dict]:
    if not offices:
        return []
    office_ids = [office.id for office in offices]
    today_by_office = {office.id: _local_today(office.timezone) for office in offices}
    dates = set(today_by_office.values())

    contract_result = await db.execute(
        select(
            ClientServiceContract.office_id,
            ClientServiceContract.client_company_id,
            ClientServiceContract.service_line,
            ClientServiceContract.contract_reference,
            ClientServiceContract.start_date,
            ClientServiceContract.end_date,
            ClientCompany.name,
        )
        .join(ClientCompany, ClientCompany.id == ClientServiceContract.client_company_id)
        .where(
            ClientServiceContract.office_id.in_(office_ids),
            ClientServiceContract.status == "active",
            ClientCompany.status == "active",
        )
        .order_by(ClientServiceContract.start_date)
    )
    contracts_by_office: dict[UUID, list] = {office_id: [] for office_id in office_ids}
    for row in contract_result.all():
        contracts_by_office[row.office_id].append(row)

    personnel_result = await db.execute(
        select(EmployeeOffice.office_id, func.count(distinct(EmployeeOffice.employee_id)))
        .join(Employee, Employee.id == EmployeeOffice.employee_id)
        .where(
            EmployeeOffice.office_id.in_(office_ids),
            Employee.status == "active",
            Employee.deleted_at.is_(None),
        )
        .group_by(EmployeeOffice.office_id)
    )
    personnel_by_office = {office_id: int(count) for office_id, count in personnel_result.all()}

    presence_result = await db.execute(
        select(
            AttendanceRecord.office_id,
            AttendanceRecord.attendance_date,
            func.count(distinct(AttendanceRecord.employee_id)),
        )
        .where(
            AttendanceRecord.office_id.in_(office_ids),
            AttendanceRecord.attendance_date.in_(dates),
            AttendanceRecord.attendance_status.in_(PRESENT_STATUSES),
        )
        .group_by(AttendanceRecord.office_id, AttendanceRecord.attendance_date)
    )
    present_by_key = {(office_id, day): int(count) for office_id, day, count in presence_result.all()}

    pic_ids = {office.pic_employee_id for office in offices if office.pic_employee_id}
    pic_names: dict[UUID, str] = {}
    if pic_ids:
        pic_result = await db.execute(
            select(Employee.id, Employee.full_name).where(Employee.id.in_(pic_ids))
        )
        pic_names = dict(pic_result.all())

    rows = []
    for office in offices:
        today = today_by_office[office.id]
        active = [c for c in contracts_by_office[office.id] if _is_active_contract(c.start_date, c.end_date, today)]
        primary = active[-1] if active else None
        expiring = [
            c for c in active
            if c.end_date is not None and 0 <= (c.end_date - today).days <= EXPIRY_WINDOW_DAYS
        ]
        if not active:
            contract_status = "tanpa_kontrak"
        elif expiring:
            contract_status = "perpanjangan"
        else:
            contract_status = "aktif"

        personnel = personnel_by_office.get(office.id, 0)
        present = present_by_key.get((office.id, today), 0)
        rate = min(100, round(present * 100 / personnel)) if personnel else 0

        rows.append({
            "id": office.id,
            "code": office.code,
            "site_name": office.name,
            "region": office.region,
            "address": office.address,
            "latitude": office.latitude,
            "longitude": office.longitude,
            "geofence_radius": office.geofence_radius,
            "geofence_override_enabled": office.geofence_override_enabled,
            "timezone": office.timezone,
            "weekly_scheduled_minutes_limit": office.weekly_scheduled_minutes_limit,
            "status": office.status,
            "client_company_id": primary.client_company_id if primary else None,
            "client_name": primary.name if primary else None,
            "client_count": len({c.client_company_id for c in active}),
            "service_line": primary.service_line if primary else None,
            "service_lines": sorted({contract.service_line for contract in active}),
            "contract_status": contract_status,
            "contract_reference": primary.contract_reference if primary else None,
            "contract_start_date": primary.start_date if primary else None,
            "contract_end_date": primary.end_date if primary else None,
            "contract_active": primary is not None,
            "pic_employee_id": office.pic_employee_id,
            "pic_name": pic_names.get(office.pic_employee_id) if office.pic_employee_id else None,
            "personnel_count": personnel,
            "present_today": present,
            "attendance_rate": rate,
            "_active_client_ids": {c.client_company_id for c in active},
        })
    return rows


def _public(row: dict) -> dict:
    public = {key: value for key, value in row.items() if not key.startswith("_")}
    stable = {k: v for k, v in public.items() if k not in {"personnel_count", "present_today", "attendance_rate"}}
    public["version"] = hashlib.sha256(json.dumps(stable, sort_keys=True, default=str).encode()).hexdigest()
    return public


async def list_site_clients(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
    region: str | None = None,
    contract_status: str | None = None,
    sort: str = "site_name",
    office_id: UUID | None = None,
) -> dict:
    _require_reader(ctx)
    offices = list((await db.scalars(_scoped_offices_stmt(ctx).order_by(Office.name))).all())
    rows = await _build_rows(db, offices)

    active_client_ids: set[UUID] = set()
    for row in rows:
        active_client_ids |= row.pop("_active_client_ids")
    personnel_total = sum(row["personnel_count"] for row in rows)
    present_total = sum(row["present_today"] for row in rows)
    kpis = {
        "active_client_count": len(active_client_ids),
        "site_count": len(rows),
        "personnel_count": personnel_total,
        "attendance_rate": min(100, round(present_total * 100 / personnel_total)) if personnel_total else 0,
        "expiring_contract_count": sum(1 for row in rows if row["contract_status"] == "perpanjangan"),
    }
    regions = sorted({row["region"] for row in rows if row["region"]})

    filtered = rows
    if search:
        needle = search.strip().lower()
        filtered = [
            row for row in filtered
            if needle in row["site_name"].lower()
            or needle in row["code"].lower()
            or needle in (row["client_name"] or "").lower()
        ]
    if region:
        filtered = [row for row in filtered if row["region"] == region]
    if contract_status:
        filtered = [row for row in filtered if row["contract_status"] == contract_status]

    if office_id:
        filtered = [row for row in filtered if row["id"] == office_id]
    filtered.sort(key=lambda r: (r[sort.lstrip("-")], r["id"]), reverse=sort.startswith("-"))
    total = len(filtered)
    start = (page - 1) * page_size
    items = [_public(row) for row in filtered[start:start + page_size]]
    return {
        "kpis": kpis,
        "regions": regions,
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


async def _find_or_create_client(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID, name: str, request: Request | None,
) -> ClientCompany:
    clean_name = name.strip()
    existing = await db.scalar(
        select(ClientCompany).where(
            ClientCompany.organization_id == organization_id,
            func.lower(ClientCompany.name) == clean_name.lower(),
            ClientCompany.status == "active",
        ).limit(1)
    )
    if existing:
        return existing
    client = ClientCompany(
        organization_id=organization_id,
        name=clean_name,
        code=_generate_code("CLIENT", clean_name),
        status="active",
    )
    db.add(client)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Client company conflicts with existing data") from exc
    await log_audit(
        db, ctx, action="client_company.created", resource_type="client_company", resource_id=client.id,
        organization_id=organization_id, after={"name": client.name, "code": client.code}, request=request,
    )
    return client


async def create_site_client(
    db: AsyncSession, ctx: TenantContext, payload: SiteClientCreate, *, request: Request | None = None,
) -> dict:
    organization_id = ctx.organization_id
    _require_manager(ctx, organization_id)
    office = await office_service.create(
        db,
        ctx,
        organization_id,
        OfficeCreate(
            name=payload.site_name.strip(),
            code=payload.code.upper() if payload.code else _generate_code("SITE", payload.site_name),
            address=payload.address,
            latitude=payload.latitude,
            longitude=payload.longitude,
            geofence_radius=payload.geofence_radius,
            geofence_override_enabled=payload.geofence_override_enabled,
            timezone=payload.timezone,
            weekly_scheduled_minutes_limit=payload.weekly_scheduled_minutes_limit,
            status=payload.status,
            region=payload.region,
            pic_employee_id=payload.pic_employee_id,
        ),
        request,
    )
    lines = list(dict.fromkeys([
        *(payload.service_lines or []),
        *([payload.service_line] if payload.service_line else []),
    ]))
    if payload.client_name and lines:
        client = await _find_or_create_client(db, ctx, organization_id, payload.client_name, request)
        for line in lines:
            contract = ClientServiceContract(
                organization_id=organization_id,
                client_company_id=client.id,
                office_id=office.id,
                service_line=line,
                contract_reference=payload.contract_reference,
                start_date=payload.contract_start_date or _local_today(office.timezone),
                end_date=payload.contract_end_date,
                status="active",
            )
            db.add(contract)
            try:
                await db.flush()
            except IntegrityError as exc:
                raise ConflictError("Contract already exists for this client, site, and service line") from exc
            await log_audit(
                db, ctx, action="site_client.contract_created", resource_type="client_service_contract",
                resource_id=contract.id, organization_id=organization_id,
                after={
                    "office_id": str(office.id),
                    "client_company_id": str(client.id),
                    "service_line": contract.service_line,
                    "start_date": contract.start_date.isoformat(),
                    "end_date": contract.end_date.isoformat() if contract.end_date else None,
                },
                request=request,
            )
    rows = await _build_rows(db, [office])
    return _public(rows[0])


async def _primary_active_contract(db: AsyncSession, office: Office) -> ClientServiceContract | None:
    today = _local_today(office.timezone)
    return await db.scalar(
        select(ClientServiceContract)
        .where(
            ClientServiceContract.office_id == office.id,
            ClientServiceContract.status == "active",
            ClientServiceContract.start_date <= today,
            or_(ClientServiceContract.end_date.is_(None), ClientServiceContract.end_date >= today),
        )
        .order_by(ClientServiceContract.start_date.desc())
        .limit(1)
    )


async def update_site_client(
    db: AsyncSession, ctx: TenantContext, office_id: UUID, payload: SiteClientUpdate,
    *, request: Request | None = None,
) -> dict:
    office = await office_service.get(db, ctx, office_id)
    _require_manager(ctx, office.organization_id)

    if payload.expected_version is not None:
        office = await db.scalar(select(Office).where(Office.id == office_id, Office.deleted_at.is_(None))
                                 .with_for_update().execution_options(populate_existing=True))
        if not office or _public((await _build_rows(db, [office]))[0])["version"] != payload.expected_version:
            raise ConflictError("Lokasi telah berubah. Muat ulang lalu periksa perubahan sebelum menyimpan.")

    field_map = {
        "site_name": "name",
        "code": "code",
        "region": "region",
        "address": "address",
        "latitude": "latitude",
        "longitude": "longitude",
        "geofence_radius": "geofence_radius",
        "geofence_override_enabled": "geofence_override_enabled",
        "timezone": "timezone",
        "weekly_scheduled_minutes_limit": "weekly_scheduled_minutes_limit",
        "pic_employee_id": "pic_employee_id",
    }
    office_data = {
        target: getattr(payload, source)
        for source, target in field_map.items()
        if source in payload.model_fields_set
    }
    if office_data:
        office = await office_service.update(db, ctx, office.id, OfficeUpdate(**office_data), request)
    if "status" in payload.model_fields_set and payload.status is not None:
        office = await office_service.update_status(db, ctx, office.id, payload.status, request)

    # The office form sends both fields. The list is authoritative, including
    # when it is empty. Never rename a second contract via the legacy path.
    if payload.service_lines is not None:
        await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
        desired = set(payload.service_lines) if payload.contract_active is not False else set()
        contracts = list((await db.scalars(
            select(ClientServiceContract).where(
                ClientServiceContract.organization_id == office.organization_id,
                ClientServiceContract.office_id == office.id,
            ).order_by(ClientServiceContract.start_date.desc(), ClientServiceContract.id)
        )).all())
        today = _local_today(office.timezone)
        existing = [
            c for c in contracts
            if c.status == "active" and _is_active_contract(c.start_date, c.end_date, today)
        ]
        if len({c.client_company_id for c in existing}) > 1:
            raise ConflictError("Lokasi memiliki beberapa klien. Pilih kontrak per klien untuk mengubah layanan.")
        by_line = {contract.service_line: contract for contract in existing}
        client_company_id = existing[0].client_company_id if existing else None
        if desired and client_company_id is None:
            if not payload.client_name:
                raise ValidationError("client_name is required to add a service line")
            client = await _find_or_create_client(
                db, ctx, office.organization_id, payload.client_name, request
            )
            client_company_id = client.id
        for contract in existing:
            if contract.service_line not in desired:
                await guard_legacy(db, contract)
                contract.status = "inactive"
                await log_audit(
                    db, ctx, action="site_client.contract_deactivated",
                    resource_type="client_service_contract", resource_id=contract.id,
                    organization_id=office.organization_id,
                    after={"service_line": contract.service_line, "status": "inactive"},
                    request=request,
                )
        for line in desired:
            contract = by_line.get(line)
            if contract is None:
                contract = next((
                    old for old in contracts
                    if old.client_company_id == client_company_id
                    and old.service_line == line
                    and old.contract_reference == payload.contract_reference
                    and old.status == "inactive"
                ), None)
            if contract is None:
                contract = ClientServiceContract(
                    organization_id=office.organization_id,
                    client_company_id=client_company_id,
                    office_id=office.id,
                    service_line=line,
                    contract_reference=payload.contract_reference,
                    start_date=payload.contract_start_date or _local_today(office.timezone),
                    end_date=payload.contract_end_date,
                    status="active",
                )
                db.add(contract)
            else:
                if "contract_reference" in payload.model_fields_set:
                    contract.contract_reference = payload.contract_reference
                if "contract_start_date" in payload.model_fields_set and payload.contract_start_date:
                    contract.start_date = payload.contract_start_date
                if "contract_end_date" in payload.model_fields_set:
                    contract.end_date = payload.contract_end_date
                if contract.end_date is not None and contract.end_date < contract.start_date:
                    raise ValidationError("contract_end_date must not precede contract start date")
                contract.status = "active"
                if db.is_modified(contract):
                    await guard_legacy(db, contract)
            try:
                await db.flush()
            except IntegrityError as exc:
                raise ConflictError("Kontrak layanan sudah ada. Periksa nomor referensi kontrak.") from exc
            await log_audit(
                db, ctx, action="site_client.contract_synced",
                resource_type="client_service_contract",
                resource_id=contract.id if contract.id else None,
                organization_id=office.organization_id,
                after={"service_line": line, "status": "active"}, request=request,
            )
        await db.flush()

    contract_fields = {
        "client_name", "service_line", "contract_reference",
        "contract_start_date", "contract_end_date", "contract_active",
    } & set(payload.model_fields_set)
    if payload.service_lines is None and contract_fields:
        contract = await _primary_active_contract(db, office)
        created_contract = False
        if contract is None and (
            "client_name" in contract_fields
            or "service_line" in contract_fields
            or "contract_start_date" in contract_fields
        ):
            if not payload.client_name:
                raise ValidationError("client_name is required to create a contract")
            client = await _find_or_create_client(
                db, ctx, office.organization_id, payload.client_name, request
            )
            contract = ClientServiceContract(
                organization_id=office.organization_id,
                client_company_id=client.id,
                office_id=office.id,
                service_line=payload.service_line or "security",
                contract_reference=payload.contract_reference,
                start_date=payload.contract_start_date or _local_today(office.timezone),
                end_date=payload.contract_end_date,
                status="active",
            )
            db.add(contract)
            created_contract = True
        if contract is None and "contract_active" in contract_fields and payload.contract_active:
            contract = await db.scalar(
                select(ClientServiceContract)
                .where(ClientServiceContract.office_id == office.id)
                .order_by(ClientServiceContract.start_date.desc())
                .limit(1)
            )
        if contract is None:
            raise ValidationError("Site has no active client contract to update")

        before = {
            "status": contract.status,
            "service_line": contract.service_line,
            "reference": contract.contract_reference,
            "start_date": contract.start_date.isoformat(),
            "end_date": contract.end_date.isoformat() if contract.end_date else None,
        }
        if "service_line" in contract_fields and payload.service_line:
            contract.service_line = payload.service_line
        if "contract_reference" in contract_fields:
            contract.contract_reference = payload.contract_reference
        if "contract_start_date" in contract_fields and payload.contract_start_date:
            contract.start_date = payload.contract_start_date
        if "contract_end_date" in contract_fields:
            contract.end_date = payload.contract_end_date
        if contract.end_date is not None and contract.end_date < contract.start_date:
            raise ValidationError("contract_end_date must not precede contract start date")
        if "contract_active" in contract_fields and payload.contract_active is False:
            contract.status = "inactive"
        else:
            contract.status = "active"
        if not created_contract and db.is_modified(contract):
            await guard_legacy(db, contract)
        try:
            await db.flush()
        except IntegrityError as exc:
            raise ConflictError("Kontrak layanan sudah ada. Periksa nomor referensi kontrak.") from exc
        after = {
            "status": contract.status,
            "service_line": contract.service_line,
            "reference": contract.contract_reference,
            "start_date": contract.start_date.isoformat(),
            "end_date": contract.end_date.isoformat() if contract.end_date else None,
        }
        await log_audit(
            db, ctx,
            action="site_client.contract_created" if created_contract else "site_client.contract_updated",
            resource_type="client_service_contract",
            resource_id=contract.id, organization_id=office.organization_id,
            before=None if created_contract else before, after=after, request=request,
        )

    await db.refresh(office)
    rows = await _build_rows(db, [office])
    return _public(rows[0])
