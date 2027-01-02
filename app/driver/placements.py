"""Tenant-scoped, dated Driver assignments. An office alone never grants a contract."""

from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import LocationRule, require_driver_admin, require_enabled
from app.driver.scope import for_organization
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientCompanyUser,
    DriverLicense,
    DriverOrder,
    DriverTrip,
    Employee,
    EmployeeOffice,
    Office,
    Organization,
    PolicyNotice,
    Role,
    RosterAssignment,
    User,
    UserRole,
)
from app.models.entities import ClientServiceContract as Contract
from app.models.entities import DriverPlacement as Placement
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter(prefix="/organizations/{organization_id}")
context = Depends(get_tenant_context)
database = Depends(get_db)


def contracts(org_id):
    return (
        select(Contract, ClientCompany.name, Office.name)
        .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
        .join(Office, Office.id == Contract.office_id)
        .where(
            Contract.organization_id == org_id,
            ClientCompany.organization_id == org_id,
            Office.organization_id == org_id,
            Office.deleted_at.is_(None),
            Office.status == "active",
            ClientCompany.status == "active",
            Contract.status == "active",
            Contract.service_line == "driver",
        )
    )


def sites(org_id, person):
    return (
        select(EmployeeOffice.office_id)
        .join(Office, Office.id == EmployeeOffice.office_id)
        .where(
            EmployeeOffice.organization_id == org_id,
            EmployeeOffice.employee_id == person,
            Office.organization_id == org_id,
            Office.deleted_at.is_(None),
            Office.status == "active",
        )
    )


async def resolve(db, org_id, person, day, *, planned=False):
    history = select(Placement).where(
        Placement.organization_id == org_id, Placement.employee_id == person
    )
    current = await db.scalar(
        history.where(
            Placement.start_date <= day,
            or_(Placement.end_date.is_(None), Placement.end_date >= day),
            True if planned else Placement.applied_at.is_not(None),
        )
    )
    if not current:
        category = await db.scalar(
            select(DriverLicense.category).where(
                DriverLicense.organization_id == org_id, DriverLicense.employee_id == person
            )
        )
        if await db.scalar(select(Organization.driver_outsourcing).where(Organization.id == org_id)) or (category or "").casefold() == "penempatan klien" or await db.scalar(
            history.with_only_columns(Placement.id)
        ):
            raise ConflictError("Penempatan Driver belum aktif. Hubungi HR.")
        return None, {}
    rows = await db.execute(
        contracts(org_id).where(
            Contract.id.in_([UUID(k) for k in current.contract_ids]),
            Contract.client_company_id == current.client_id,
            Contract.office_id.in_(sites(org_id, person)),
            Contract.start_date <= day,
            or_(Contract.end_date.is_(None), Contract.end_date >= day),
        )
    )
    available = {c.id: (c, f"{client} · {site}") for c, client, site in rows}
    if not available:
        raise ConflictError("Kontrak dan lokasi Driver tidak aktif.")
    return current, available


async def at_site(db, org_id, person, office, day, *, planned=False):
    placement, choices = await resolve(db, org_id, person, day, planned=planned)
    contract = next((c for c, _ in choices.values() if c.office_id == office), None)
    if placement and not contract:
        raise ConflictError("Lokasi di luar penempatan Driver.")
    return placement, contract


async def placements(db, org, employee_id, today):
    placement, choices = await resolve(db, org.id, employee_id, today)
    if placement:
        return [c.office_id for c, _ in choices.values()], choices
    return list(await db.scalars(sites(org.id, employee_id))), {}


async def site_team(db, org, office_ids, day, *, planned=False):
    rows = await db.execute(
        select(Employee, DriverLicense.category, EmployeeOffice.office_id)
        .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
        .outerjoin(
            DriverLicense,
            (DriverLicense.employee_id == Employee.id) & (DriverLicense.organization_id == org),
        )
        .where(
            Employee.organization_id == org,
            EmployeeOffice.organization_id == org,
            EmployeeOffice.office_id.in_(office_ids),
            Employee.service_line == "driver",
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
        .order_by(Employee.full_name)
    )
    active = {
        str(c.id): (c.client_company_id, c.office_id)
        for c in await db.scalars(
            contracts(org).where(
                Contract.office_id.in_(office_ids),
                Contract.start_date <= day,
                or_(Contract.end_date.is_(None), Contract.end_date >= day),
            )
        )
    }
    history = {}
    for p in await db.scalars(select(Placement).where(Placement.organization_id == org)):
        history.setdefault(p.employee_id, None)
        if (
            (planned or p.applied_at)
            and p.start_date <= day
            and (not p.end_date or day <= p.end_date)
        ):
            history[p.employee_id] = p
    outsourced = await db.scalar(select(Organization.driver_outsourcing).where(Organization.id == org))
    team = []
    for employee, category, office_id in rows:
        p = history.get(employee.id)
        contract = (
            next((k for k in p.contract_ids if active.get(k) == (p.client_id, office_id)), None)
            if p
            else None
        )
        if not contract and (
            outsourced or employee.id in history or (category or "").casefold() == "penempatan klien"
        ):
            continue
        team.append(
            dict(
                id=employee.id,
                name=employee.full_name,
                office_id=office_id,
                contract=contract,
                client=p.client_id if p else None,
                reserve=bool(p and p.reserve),
            )
        )
    return team


@router.get("/driver-roster")
async def roster(organization_id: UUID, office_id: UUID, day: date, ctx=context, db=database):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    office = await db.get(Office, office_id)
    if (
        not office
        or office.organization_id != organization_id
        or office.deleted_at
        or office.status != "active"
    ):
        raise ForbiddenError("Lokasi tidak tersedia.")
    team = await site_team(db, organization_id, [office_id], day, planned=True)
    from app.driver.outsourcing import effective
    org = await db.get(Organization, organization_id)
    if org.driver_outsourcing:
        approval = {str(c.id) for c in await db.scalars(contracts(organization_id).where(
            Contract.office_id == office_id)) if (effective(c,day) or {}).get("bko_approval")}
        for member in team:
            member["bko_approval"] = member["contract"] in approval
    duties = await db.scalars(
        select(RosterAssignment).where(
            RosterAssignment.organization_id == organization_id,
            RosterAssignment.office_id == office_id,
            RosterAssignment.service_line == "driver",
            RosterAssignment.duty_date == day,
            RosterAssignment.status == "assigned",
            RosterAssignment.attendance_record_id.is_(None),
        )
    )
    return dict(
        team=team,
        duties=[
            dict(
                id=d.id,
                employee_id=d.employee_id,
                shift_id=d.shift_id,
                post_id=d.post_id,
                planned_start=d.planned_start,
                planned_end=d.planned_end,
            )
            for d in duties
        ],
    )


class Plan(BaseModel):
    employee_id: UUID
    contract_ids: list[UUID] = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date | None = None
    reserve: bool = False
    work_mode: Literal["fixed", "order", "flexible"] = "fixed"
    location: LocationRule = Field(default_factory=LocationRule)


async def apply_placements(db, org, now):
    day = now.astimezone(ZoneInfo(org.timezone)).date()
    due = list(
        await db.scalars(
            select(Placement)
            .where(
                Placement.organization_id == org.id,
                Placement.start_date <= day,
                Placement.applied_at.is_(None),
            )
            .order_by(Placement.start_date)
            .with_for_update(skip_locked=True)
        )
    )
    if not due:
        return
    scope = await for_organization(db, org.id)
    for p in due:
        if not await db.scalar(
            select(Employee.id)
            .where(
                Employee.organization_id == org.id,
                Employee.id == p.employee_id,
                Employee.service_line == "driver",
                Employee.deleted_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        ):
            continue
        if await db.scalar(
            select(AttendanceRecord.id).where(
                AttendanceRecord.organization_id == org.id,
                AttendanceRecord.employee_id == p.employee_id,
                AttendanceRecord.actual_check_in.is_not(None),
                AttendanceRecord.actual_check_out.is_(None),
                AttendanceRecord.status != "rejected",
            )
        ):
            continue
        if await db.scalar(
            select(DriverTrip.id).where(
                DriverTrip.organization_id == org.id,
                DriverTrip.employee_id == p.employee_id,
                DriverTrip.ended_at.is_(None),
            )
        ):
            continue
        p.applied_at = now
        orders = await db.scalars(
            select(DriverOrder)
            .where(
                DriverOrder.organization_id == org.id,
                DriverOrder.employee_id == p.employee_id,
                DriverOrder.status.in_(("pending", "accepted")),
                or_(
                    DriverOrder.contract_id.is_(None),
                    DriverOrder.contract_id.not_in([UUID(k) for k in p.contract_ids]),
                ),
            )
            .with_for_update()
        )
        for order in orders:
            order.status = "reassign"
            order.history = [*order.history, dict(action="mutation", at=now.isoformat())]
            for user in scope.recipients(order.office_id, p.employee_id)[0]:
                db.add(
                    PolicyNotice(
                        organization_id=org.id,
                        user_id=user,
                        email_pending=False,
                        event=f"driver-move:{p.id}:{order.id}",
                        message="Alihkan order Driver setelah mutasi.",
                    )
                )
        await log_audit(
            db,
            None,
            organization_id=org.id,
            actor_id=p.approved_by,
            action="driver.placement_applied",
            resource_type="driver_placement",
            resource_id=p.id,
        )


def viewer_accounts(org_id):
    return select(User.id, User.email).where(
        User.organization_id == org_id,
        User.is_active,
        User.id.in_(
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name == "client_viewer", UserRole.organization_id == org_id)
        ),
    )


@router.get("/placements")
async def directory(organization_id: UUID, ctx=context, db=database):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    choices = await db.execute(contracts(organization_id))
    history = await db.scalars(
        select(Placement)
        .where(Placement.organization_id == organization_id)
        .order_by(Placement.start_date.desc())
    )
    members = await db.execute(
        select(ClientCompanyUser, User.email, ClientCompany.name)
        .join(User, User.id == ClientCompanyUser.user_id)
        .join(ClientCompany, ClientCompany.id == ClientCompanyUser.client_company_id)
        .where(
            ClientCompanyUser.organization_id == organization_id,
            ClientCompany.organization_id == organization_id,
            User.organization_id == organization_id,
            User.is_active,
        )
    )
    unlinked = await db.execute(
        viewer_accounts(organization_id).where(User.id.not_in(select(ClientCompanyUser.user_id)))
    )
    return dict(
        unlinked=unlinked.mappings().all(),
        contracts=[
            dict(
                id=c.id,
                client=c.client_company_id,
                name=f"{name} · {site}",
                start=c.start_date,
                end=c.end_date,
            )
            for c, name, site in choices
        ],
        history=list(history),
        members=[
            dict(
                id=m.user_id, client=m.client_company_id, name=name, email=email, role=m.driver_role, delegation=m.driver_delegation
            )
            for m, email, name in members
        ],
    )


@router.post("/placements", status_code=201)
async def place(organization_id: UUID, plan: Plan, request: Request, ctx=context, db=database):
    require_driver_admin(ctx, organization_id)
    org = await require_enabled(db, organization_id)
    now = datetime.now(UTC)
    await db.refresh(org, with_for_update=True)
    if org.driver_outsourcing and plan.reserve:
        raise ValidationError("Penempatan cadangan tidak tersedia.")
    if (
        plan.start_date < now.astimezone(ZoneInfo(org.timezone)).date()
        or plan.end_date
        and plan.end_date < plan.start_date
    ):
        raise ValidationError("Periksa periode penempatan.")
    person = await db.scalar(
        select(Employee)
        .where(
            Employee.organization_id == org.id,
            Employee.id == plan.employee_id,
            Employee.service_line == "driver",
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
        .with_for_update()
    )
    if not person:
        raise ForbiddenError("Driver tidak tersedia.")
    rows = list(
        await db.scalars(
            contracts(org.id).where(
                Contract.id.in_(plan.contract_ids),
                Contract.office_id.in_(sites(org.id, person.id)),
                Contract.start_date <= plan.start_date,
                or_(Contract.end_date.is_(None), Contract.end_date >= (plan.end_date or date.max)),
            )
        )
    )
    if (
        len(rows) != len(plan.contract_ids)
        or len({c.client_company_id for c in rows}) != 1
        or len({c.office_id for c in rows}) != len(rows)
    ):
        raise ValidationError(
            "Pilih satu kontrak per lokasi karyawan untuk klien yang sama dan seluruh periode."
        )
    if await db.scalar(
        select(Placement.id).where(
            Placement.employee_id == person.id,
            Placement.start_date <= (plan.end_date or date.max),
            or_(Placement.end_date.is_(None), Placement.end_date >= plan.start_date),
        )
    ):
        raise ConflictError("Periode penempatan bertumpang tindih.")
    if org.driver_outsourcing:
        from app.driver.capacity import conflict_day
        for contract in rows:
            day = await conflict_day(db, contract, plan.start_date, (plan.start_date, plan.end_date))
            if day:
                raise ConflictError(f"Kapasitas kontrak tidak tersedia pada {day}.")
    p = Placement(
        organization_id=org.id,
        employee_id=person.id,
        client_id=rows[0].client_company_id,
        contract_ids=[str(c.id) for c in rows],
        start_date=plan.start_date,
        end_date=plan.end_date,
        approved_by=ctx.user.id,
        reserve=plan.reserve,
        terms=plan.model_dump(include={"location", "work_mode"}),
    )
    db.add(p)
    await db.flush()
    await log_audit(
        db,
        ctx,
        organization_id=org.id,
        action="driver.placement_approved",
        resource_type="driver_placement",
        resource_id=p.id,
        request=request,
        after=plan.model_dump(mode="json"),
    )
    await apply_placements(db, org, now)
    result = dict(id=p.id, applied=bool(p.applied_at))
    await db.commit()
    return result


@router.put("/placements/{key}/end")
async def close(
    organization_id: UUID, key: UUID, end_date: date, request: Request, ctx=context, db=database
):
    require_driver_admin(ctx, organization_id)
    org = await require_enabled(db, organization_id)
    p = await db.scalar(
        select(Placement)
        .where(Placement.id == key, Placement.organization_id == org.id)
        .with_for_update()
    )
    if (
        not p
        or end_date < max(p.start_date, datetime.now(ZoneInfo(org.timezone)).date())
        or p.end_date
        and end_date > p.end_date
    ):
        raise ValidationError("Tanggal akhir tidak valid.")
    p.end_date = end_date
    await log_audit(
        db,
        ctx,
        organization_id=org.id,
        action="driver.placement_end",
        resource_type="driver_placement",
        resource_id=key,
        request=request,
        after={"end_date": str(end_date)},
    )
    await db.commit()
    return {"end_date": end_date}


@router.put("/clients/{client}/members/{user}")
async def role(
    organization_id: UUID,
    client: UUID,
    user: UUID,
    role: Literal["viewer", "main", "operations"],
    request: Request,
    delegate_from: date | None = None,
    delegate_until: date | None = None,
    ctx=context,
    db=database,
):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    delegation = None
    if delegate_from or delegate_until:
        org = await require_enabled(db, organization_id)
        if (not org.driver_outsourcing or role == "main" or not delegate_from or not delegate_until
                or delegate_until < delegate_from or delegate_until < datetime.now(ZoneInfo(org.timezone)).date()):
            raise ValidationError("Periksa periode dan peran PIC pengganti.")
        delegation = dict(start=str(delegate_from), end=str(delegate_until))
    account = await db.scalar(
        viewer_accounts(organization_id).where(User.id == user).with_for_update()
    )
    from app.models.pic import PicRequest

    if await db.scalar(select(PicRequest.id).where(PicRequest.user_id == user)):
        raise ForbiddenError("Profil PIC umum tidak memberikan kewenangan Driver.")
    if not account or user == ctx.user.id:
        raise ForbiddenError("Gunakan akun Viewer aktif organisasi ini.")
    member = await db.scalar(
        select(ClientCompanyUser)
        .where(
            ClientCompanyUser.organization_id == organization_id,
            ClientCompanyUser.client_company_id == client,
            ClientCompanyUser.user_id == user,
        )
        .with_for_update()
    )
    if not member:
        if await db.scalar(
            select(ClientCompanyUser.user_id).where(ClientCompanyUser.user_id == user)
        ):
            raise ConflictError("Akun sudah terhubung ke klien lain.")
        if not await db.scalar(
            contracts(organization_id).where(Contract.client_company_id == client)
        ):
            raise ForbiddenError("Klien tidak memiliki kontrak Driver.")
        member = ClientCompanyUser(
            organization_id=organization_id, client_company_id=client, user_id=user
        )
        db.add(member)
    await log_audit(
        db,
        ctx,
        organization_id=organization_id,
        action="driver.pic_role",
        resource_type="client_user",
        resource_id=user,
        request=request,
        before={"role": member.driver_role, "delegation": member.driver_delegation},
        after={"role": role, "delegation": delegation},
    )
    member.driver_delegation = delegation
    member.driver_role = role
    await db.commit()
    return {"role": role}
