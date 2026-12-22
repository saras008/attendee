from datetime import datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, case, func, select, update as sql_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    Department, Employee, EmployeeOffice, Office, Organization, Position, Role, UserRole,
)
from app.permissions.context import (
    EMPLOYEE_METRICS_ROLES, EMPLOYEE_READ_ROLES, EMPLOYEE, HR_ADMIN,
    OFFICE_ADMIN, DIRECT_REPORT_REVIEW_ROLES, TenantContext,
)
from app.repositories import base, employees as employee_repo, tenant
from app.biometrics.services._common import require_self_employee
from app.schemas.employee import (
    EmployeeCreate, EmployeeDetailResponse, EmployeeOfficeAssign, EmployeeOfficeResponse,
    EmployeeResponse, EmployeeUpdate,
)
from app.services._utils import snapshot
from app.services.audit_service import log_audit


async def _validate_relations(
    db: AsyncSession, organization_id: UUID, *, department_id: UUID | None,
    position_id: UUID | None, manager_id: UUID | None, office_ids: list[UUID],
) -> None:
    if department_id:
        department = await tenant.get_department(db, department_id)
        if not department or department.deleted_at or department.organization_id != organization_id:
            raise ValidationError("Invalid department for this organization")
        if department.status != "active":
            raise ValidationError("Department is inactive")
    if position_id:
        position = await tenant.get_position(db, position_id)
        if not position or position.deleted_at or position.organization_id != organization_id:
            raise ValidationError("Invalid position for this organization")
        if position.status != "active":
            raise ValidationError("Position is inactive")
    if manager_id:
        manager = await tenant.get_employee(db, manager_id)
        if not manager or manager.deleted_at or manager.organization_id != organization_id:
            raise ValidationError("Invalid manager for this organization")
    for office_id in office_ids:
        office = await tenant.get_office(db, office_id)
        if not office or office.deleted_at or office.organization_id != organization_id:
            raise ValidationError("Invalid office for this organization")
        if office.status != "active":
            raise ValidationError("Office is inactive")


async def _validate_manager_assignment(
    db: AsyncSession, organization_id: UUID, manager_id: UUID,
) -> None:
    """A manager must be an active employee with a login account holding a direct-report review role."""
    manager = await tenant.get_employee(db, manager_id)
    if manager is None or manager.status != "active":
        raise ValidationError("Manager must be an active employee")
    if manager.user_id is None:
        raise ValidationError("Manager must have a user account with a supervisor or danru role")
    has_supervisor_role = await db.scalar(
        select(UserRole.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserRole.user_id == manager.user_id,
            UserRole.organization_id == organization_id,
            Role.name.in_(list(DIRECT_REPORT_REVIEW_ROLES)),
        )
        .limit(1)
    )
    if has_supervisor_role is None:
        raise ValidationError("Manager must have a supervisor or danru role in this organization")


async def _unique_checks(
    db: AsyncSession, organization_id: UUID, *, employee_number: str,
    email: str | None, exclude_id: UUID | None = None,
) -> None:
    stmt = select(Employee.id).where(
        Employee.organization_id == organization_id,
        Employee.employee_number == employee_number,
        Employee.deleted_at.is_(None),
    )
    if exclude_id:
        stmt = stmt.where(Employee.id != exclude_id)
    if await db.scalar(stmt):
        raise ConflictError("Employee number already exists in this organization")
    if email:
        stmt = select(Employee.id).where(
            Employee.organization_id == organization_id,
            func.lower(Employee.email) == email.lower(),
            Employee.deleted_at.is_(None),
        )
        if exclude_id:
            stmt = stmt.where(Employee.id != exclude_id)
        if await db.scalar(stmt):
            raise ConflictError("Employee email already exists in this organization")


async def _get_employee(db: AsyncSession, employee_id: UUID) -> Employee:
    employee = await tenant.get_employee(db, employee_id)
    if not employee or employee.deleted_at:
        raise NotFoundError("Employee not found")
    return employee


async def _assert_access(db: AsyncSession, ctx: TenantContext, employee: Employee, *, manage: bool) -> None:
    office_ids = await tenant.employee_office_ids(db, employee.id)
    allowed = (
        ctx.can_manage_employee(employee.organization_id, office_ids)
        if manage
        else ctx.can_access_employee(
            employee.organization_id, employee.id, employee.manager_id, office_ids
        )
    )
    if not allowed:
        raise ForbiddenError("Employee access denied")


def _assert_directory_read(ctx: TenantContext) -> None:
    if ctx.is_client_viewer:
        raise ForbiddenError("Client users must use the contract-scoped Client Portal")
    if not ctx.roles.intersection(EMPLOYEE_READ_ROLES):
        raise ForbiddenError("Employee directory access required")


def _can_read_private_profile(ctx: TenantContext, employee_id: UUID) -> bool:
    if ctx.is_super_admin:
        return False
    return HR_ADMIN in ctx.roles or (
        EMPLOYEE in ctx.roles and ctx.employee_id == employee_id
    )


def _redact_private_profile(response: EmployeeResponse, ctx: TenantContext) -> None:
    if _can_read_private_profile(ctx, response.id):
        return
    response.email = None
    response.phone = None
    response.gender = None
    response.date_of_birth = None
    response.user_id = None
    response.manager_id = None


def response_for_user(employee: Employee, ctx: TenantContext) -> EmployeeResponse:
    response = EmployeeResponse.model_validate(employee)
    _redact_private_profile(response, ctx)
    return response


async def _office_responses(db: AsyncSession, employee_id: UUID) -> list[EmployeeOfficeResponse]:
    result = await db.execute(
        select(EmployeeOffice.is_primary, Office.id, Office.name, Office.code)
        .join(Office, Office.id == EmployeeOffice.office_id)
        .where(EmployeeOffice.employee_id == employee_id)
        .order_by(EmployeeOffice.is_primary.desc(), Office.name)
    )
    return [
        EmployeeOfficeResponse(
            office_id=row.id, office_name=row.name, office_code=row.code, is_primary=row.is_primary
        )
        for row in result.all()
    ]


async def create(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID,
    payload: EmployeeCreate, request: Request | None = None,
) -> Employee:
    organization = await tenant.require_active_organization(db, organization_id)
    ctx.assert_org_access(organization_id)
    if not ctx.can_manage_employee(organization_id, set(payload.office_ids)):
        raise ForbiddenError("Employee management permission required")
    ctx.assert_read_only()
    if OFFICE_ADMIN in ctx.roles:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if not payload.office_ids or not set(payload.office_ids) <= allowed:
            raise ForbiddenError("Office admin must assign employees only to allowed offices")

    email = str(payload.email) if payload.email else None
    await _unique_checks(
        db, organization_id, employee_number=payload.employee_number, email=email
    )
    await _validate_relations(
        db, organization_id, department_id=payload.department_id,
        position_id=payload.position_id, manager_id=payload.manager_id,
        office_ids=payload.office_ids,
    )
    if payload.manager_id:
        await _validate_manager_assignment(db, organization_id, payload.manager_id)
    if payload.primary_office_id and payload.primary_office_id not in payload.office_ids:
        raise ValidationError("Primary office must be included in office_ids")

    employee = Employee(
        organization_id=organization_id,
        employee_number=payload.employee_number,
        full_name=payload.full_name,
        email=email,
        phone=payload.phone,
        gender=payload.gender,
        date_of_birth=payload.date_of_birth,
        hire_date=payload.hire_date,
        employment_type=payload.employment_type,
        employment_status=payload.employment_status,
        status="active",
        service_line=payload.service_line or organization.service_type or "security",
        department_id=payload.department_id,
        position_id=payload.position_id,
        manager_id=payload.manager_id,
    )
    db.add(employee)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Employee conflicts with existing data") from exc

    primary = payload.primary_office_id or (payload.office_ids[0] if payload.office_ids else None)
    for office_id in payload.office_ids:
        db.add(EmployeeOffice(
            employee_id=employee.id, organization_id=organization_id,
            office_id=office_id, is_primary=office_id == primary,
        ))
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Duplicate employee office assignment") from exc

    from app.attendance.services.policy import ensure_default_policy
    await ensure_default_policy(db, organization_id)

    after = snapshot(employee)
    after["office_ids"] = [str(value) for value in payload.office_ids]
    await log_audit(
        db, ctx, action="employee.created", resource_type="employee", resource_id=employee.id,
        organization_id=organization_id, after=after, request=request,
    )
    return employee


async def get_detail(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID
) -> EmployeeDetailResponse:
    _assert_directory_read(ctx)
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=False)
    return await _detail_response(db, ctx, employee)


async def get_self_detail(db: AsyncSession, ctx: TenantContext) -> EmployeeDetailResponse:
    employee = await require_self_employee(db, ctx)
    return await _detail_response(db, ctx, employee)


async def _detail_response(
    db: AsyncSession, ctx: TenantContext, employee: Employee
) -> EmployeeDetailResponse:
    data = EmployeeDetailResponse.model_validate(employee)
    _redact_private_profile(data, ctx)
    data.offices = await _office_responses(db, employee.id)
    organization = await db.get(Organization, employee.organization_id)
    if organization:
        data.organization_name = organization.name
        data.organization_code = organization.code
        data.organization_service_type = organization.service_type
    if employee.department_id:
        data.department_name = (
            await db.get(Department, employee.department_id)
        ).name
    if employee.position_id:
        data.position_name = (await db.get(Position, employee.position_id)).name
    return data


async def list_items(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int,
    search: str | None = None, status: str | None = None,
    department_id: UUID | None = None, position_id: UUID | None = None,
    office_id: UUID | None = None, organization_id: UUID | None = None,
    service_line: str | None = None, has_account: bool | None = None,
    bulk_candidate: bool = False,
    sort_by: str = "created_at", sort_dir: str = "desc",
) -> tuple[list[EmployeeResponse], int]:
    _assert_directory_read(ctx)
    if organization_id:
        ctx.assert_org_access(organization_id)
    stmt = employee_repo.build_employee_query(
        ctx, search=search, status=status, department_id=department_id,
        position_id=position_id, office_id=office_id,
        service_line=service_line,
        search_contact=HR_ADMIN in ctx.roles and not ctx.is_super_admin,
        has_account=has_account,
    )
    if organization_id:
        stmt = stmt.where(Employee.organization_id == organization_id)
    if bulk_candidate:
        from app.services.employee_account_service import bulk_candidate_conditions
        stmt = stmt.where(*bulk_candidate_conditions())
    columns = {
        "created_at": Employee.created_at, "full_name": Employee.full_name,
        "employee_number": Employee.employee_number, "status": Employee.status,
    }
    column = columns.get(sort_by, Employee.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    rows, total = await base.paginate(db, stmt, page, page_size)
    dept_ids = {r.department_id for r in rows if r.department_id}
    pos_ids = {r.position_id for r in rows if r.position_id}
    organization_ids = {r.organization_id for r in rows}
    dept_map = {}
    pos_map = {}
    organization_map = {}
    if dept_ids:
        for d in (await db.scalars(select(Department).where(Department.id.in_(dept_ids)))).all():
            dept_map[d.id] = d.name
    if pos_ids:
        for p in (await db.scalars(select(Position).where(Position.id.in_(pos_ids)))).all():
            pos_map[p.id] = p.name
    if organization_ids:
        for organization in (
            await db.scalars(select(Organization).where(Organization.id.in_(organization_ids)))
        ).all():
            organization_map[organization.id] = organization
    primary_offices = {}
    if rows:
        offices = await db.execute(select(
            EmployeeOffice.employee_id, Office.organization_id, Office.id, Office.name,
        ).join(Office, and_(Office.id == EmployeeOffice.office_id, Office.organization_id == EmployeeOffice.organization_id))
          .where(EmployeeOffice.employee_id.in_([row.id for row in rows]), EmployeeOffice.is_primary.is_(True),
                 Office.deleted_at.is_(None))
          .order_by(EmployeeOffice.created_at, Office.id))
        for employee_id, org_id, location_id, name in offices:
            if ctx.can_access_office(org_id, location_id):
                primary_offices.setdefault(employee_id, name)
    items = []
    for row in rows:
        resp = response_for_user(row, ctx)
        resp.department_name = dept_map.get(row.department_id)
        resp.position_name = pos_map.get(row.position_id)
        resp.primary_office_name = primary_offices.get(row.id)
        organization = organization_map.get(row.organization_id)
        if organization:
            resp.organization_name = organization.name
            resp.organization_code = organization.code
            resp.organization_service_type = organization.service_type
        items.append(resp)
    return items, total


async def overview(db: AsyncSession, ctx: TenantContext) -> dict:
    if not ctx.roles.intersection(EMPLOYEE_METRICS_ROLES):
        raise ForbiddenError("Employee metrics access required")

    office_assignment = select(EmployeeOffice.employee_id).where(
        EmployeeOffice.employee_id == Employee.id
    ).exists()
    employee_stats = (
        select(
            Employee.organization_id.label("organization_id"),
            func.count(Employee.id).label("total_employees"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                Employee.status == "active",
                                Employee.employment_status == "active",
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("active_employees"),
            func.coalesce(
                func.sum(case((Employee.employment_status == "onboarding", 1), else_=0)),
                0,
            ).label("onboarding_employees"),
            func.coalesce(
                func.sum(case((Employee.employment_status == "on_leave", 1), else_=0)),
                0,
            ).label("on_leave_employees"),
            func.coalesce(
                func.sum(case((Employee.employment_status == "terminated", 1), else_=0)),
                0,
            ).label("terminated_employees"),
            func.coalesce(
                func.sum(case((~office_assignment, 1), else_=0)), 0
            ).label("employees_without_office"),
        )
        .where(Employee.deleted_at.is_(None))
        .group_by(Employee.organization_id)
        .subquery()
    )
    statement = (
        select(
            Organization.id.label("organization_id"),
            Organization.name.label("organization_name"),
            Organization.code.label("organization_code"),
            Organization.status.label("organization_status"),
            Organization.service_type.label("service_type"),
            func.coalesce(employee_stats.c.total_employees, 0).label("total_employees"),
            func.coalesce(employee_stats.c.active_employees, 0).label("active_employees"),
            func.coalesce(employee_stats.c.onboarding_employees, 0).label("onboarding_employees"),
            func.coalesce(employee_stats.c.on_leave_employees, 0).label("on_leave_employees"),
            func.coalesce(employee_stats.c.terminated_employees, 0).label("terminated_employees"),
            func.coalesce(employee_stats.c.employees_without_office, 0).label(
                "employees_without_office"
            ),
        )
        .outerjoin(employee_stats, employee_stats.c.organization_id == Organization.id)
        .where(Organization.deleted_at.is_(None))
    )
    if not ctx.is_super_admin:
        statement = statement.where(Organization.id.in_(ctx.organization_ids))
    rows = (await db.execute(statement.order_by(Organization.name))).mappings().all()
    organizations = [
        {
            key: row[key]
            for key in (
                "organization_id", "organization_name", "organization_code",
                "organization_status", "service_type", "total_employees",
                "active_employees", "onboarding_employees", "on_leave_employees",
                "terminated_employees", "employees_without_office",
            )
        }
        for row in rows
    ]
    return {
        "organizations_total": len(organizations),
        "organizations_active": sum(
            organization["organization_status"] == "active"
            for organization in organizations
        ),
        "total_employees": sum(
            int(organization["total_employees"]) for organization in organizations
        ),
        "active_employees": sum(
            int(organization["active_employees"]) for organization in organizations
        ),
        "onboarding_employees": sum(
            int(organization["onboarding_employees"]) for organization in organizations
        ),
        "on_leave_employees": sum(
            int(organization["on_leave_employees"]) for organization in organizations
        ),
        "terminated_employees": sum(
            int(organization["terminated_employees"]) for organization in organizations
        ),
        "employees_without_office": sum(
            int(organization["employees_without_office"]) for organization in organizations
        ),
        "organizations": organizations,
    }


async def update(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: EmployeeUpdate, request: Request | None = None,
) -> Employee:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=True)
    ctx.assert_read_only()
    before = snapshot(employee)
    data = payload.model_dump(exclude_unset=True)
    if "email" in data:
        data["email"] = str(data["email"]) if data["email"] else None
    await _unique_checks(
        db, employee.organization_id,
        employee_number=employee.employee_number, email=data.get("email"),
        exclude_id=employee.id,
    )
    await _validate_relations(
        db, employee.organization_id,
        department_id=data.get("department_id", employee.department_id),
        position_id=data.get("position_id", employee.position_id),
        manager_id=data.get("manager_id", employee.manager_id),
        office_ids=[],
    )
    if data.get("manager_id") == employee.id:
        raise ValidationError("Employee cannot be their own manager")
    new_manager_id = data.get("manager_id")
    if new_manager_id and new_manager_id != employee.manager_id:
        await _validate_manager_assignment(db, employee.organization_id, new_manager_id)
    for key, value in data.items():
        setattr(employee, key, value)
    after = snapshot(employee)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Employee update conflicts with existing data") from exc
    await db.refresh(employee)
    await log_audit(
        db, ctx, action="employee.updated", resource_type="employee", resource_id=employee.id,
        organization_id=employee.organization_id, before=before, after=after,
        request=request,
    )
    return employee


async def update_status(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    status: str, employment_status: str | None,
    request: Request | None = None,
) -> Employee:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=True)
    ctx.assert_read_only()
    before = snapshot(employee)
    employee.status = status
    if employment_status:
        employee.employment_status = employment_status
    after = snapshot(employee)
    await db.flush()
    await db.refresh(employee)
    await log_audit(
        db, ctx, action="employee.status_changed", resource_type="employee",
        resource_id=employee.id, organization_id=employee.organization_id,
        before=before, after=after, request=request,
    )
    return employee


async def soft_delete(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID, request: Request | None = None,
) -> Employee:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=True)
    ctx.assert_read_only()
    before = snapshot(employee)
    employee.deleted_at = datetime.now(timezone.utc)
    employee.status = "inactive"
    after = snapshot(employee)
    await db.flush()
    await db.refresh(employee)
    await log_audit(
        db, ctx, action="employee.deleted", resource_type="employee", resource_id=employee.id,
        organization_id=employee.organization_id, before=before, after=after,
        request=request,
    )
    return employee


async def assign_office(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: EmployeeOfficeAssign, request: Request | None = None,
) -> EmployeeOffice:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=True)
    ctx.assert_read_only()
    if OFFICE_ADMIN in ctx.roles and payload.office_id not in (ctx.office_ids or ctx.employee_office_ids):
        raise ForbiddenError("Office admin can assign only allowed offices")
    await _validate_relations(
        db, employee.organization_id, department_id=None, position_id=None,
        manager_id=None, office_ids=[payload.office_id],
    )
    await db.refresh(employee, with_for_update=True)
    if payload.is_primary:
        await db.execute(
            sql_update(EmployeeOffice)
            .where(EmployeeOffice.employee_id == employee_id, EmployeeOffice.office_id != payload.office_id,
                   EmployeeOffice.is_primary.is_(True))
            .values(is_primary=False)
        )
    existing = await db.get(
        EmployeeOffice, (employee_id, payload.office_id)
    )
    if existing:
        if existing.is_primary != payload.is_primary:
            before = {"is_primary": existing.is_primary}
            existing.is_primary = payload.is_primary
            await db.flush()
            await log_audit(
                db, ctx, action="employee_office.updated", resource_type="employee_office",
                resource_id=employee.id, organization_id=employee.organization_id,
                before=before, after={"office_id": str(payload.office_id), "is_primary": payload.is_primary},
                request=request,
            )
        return existing
    assignment = EmployeeOffice(
        employee_id=employee_id, organization_id=employee.organization_id,
        office_id=payload.office_id, is_primary=payload.is_primary,
    )
    db.add(assignment)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Employee already assigned to this office") from exc
    await log_audit(
        db, ctx, action="employee_office.assigned", resource_type="employee_office",
        resource_id=employee.id, organization_id=employee.organization_id,
        after={"office_id": str(payload.office_id), "is_primary": payload.is_primary},
        request=request,
    )
    return assignment


async def list_offices(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID
) -> list[EmployeeOfficeResponse]:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=False)
    return await _office_responses(db, employee.id)


async def remove_office(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    office_id: UUID, request: Request | None = None,
) -> None:
    employee = await _get_employee(db, employee_id)
    await _assert_access(db, ctx, employee, manage=True)
    ctx.assert_read_only()
    if OFFICE_ADMIN in ctx.roles and office_id not in (ctx.office_ids or ctx.employee_office_ids):
        raise ForbiddenError("Office admin can remove only allowed offices")
    await db.refresh(employee, with_for_update=True)
    assignment = await db.get(EmployeeOffice, (employee_id, office_id))
    if not assignment:
        raise NotFoundError("Employee office assignment not found")
    was_primary = assignment.is_primary
    await db.delete(assignment)
    await db.flush()
    if was_primary:
        replacement = await db.scalar(
            select(EmployeeOffice).where(EmployeeOffice.employee_id == employee_id).limit(1)
        )
        if replacement:
            replacement.is_primary = True
            await db.flush()
    await log_audit(
        db, ctx, action="employee_office.removed", resource_type="employee_office",
        resource_id=employee.id, organization_id=employee.organization_id,
        before={"office_id": str(office_id), "is_primary": was_primary}, request=request,
    )
