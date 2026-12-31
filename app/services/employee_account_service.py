from app.services.independent_review import account_review, creation_review, role_review
from datetime import datetime, timezone
from secrets import token_urlsafe
from uuid import UUID

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from pydantic import EmailStr, TypeAdapter, ValidationError as PydanticValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.security import hash_password
from app.models.entities import Employee, EmployeeOffice, Office, Organization, RefreshToken, Role, User, UserRole
from app.permissions.context import HR_ADMIN, SUPER_ADMIN, TenantContext
from app.schemas.account import (
    AccountCreate, AccountEmailUpdate, AccountResponse, AccountStatusUpdate, BulkAccountRequest,
    BulkAccountResultItem, PasswordReset, RoleGrant,
)
from app.services._utils import snapshot
from app.services.employment_access import invalidate, scheduled
from app.services.audit_service import log_audit
from app.services.role_scope import SITE_REQUIRED, protect_super_admin, validate_role_scope


async def _employee(db: AsyncSession, employee_id: UUID) -> Employee:
    employee = await db.get(Employee, employee_id)
    if not employee or employee.deleted_at:
        raise NotFoundError("Employee not found")
    return employee

def bulk_candidate_conditions():
    return (Employee.user_id.is_(None), Employee.deleted_at.is_(None),
            Employee.status == "active", Employee.employment_status != "terminated")


def _assert_admin(ctx: TenantContext, organization_id: UUID) -> None:
    if not ctx.can_manage_organization(organization_id):
        raise ForbiddenError("HR or super admin permission required")
    ctx.assert_read_only()


async def _validate_roles(
    db: AsyncSession, ctx: TenantContext, employee: Employee, roles: list[RoleGrant]
) -> list[tuple[Role, UUID | None, UUID | None]]:
    validated = []
    seen: set[tuple[str, UUID | None, UUID | None]] = set()
    for grant in roles:
        role = await db.scalar(select(Role).where(Role.name == grant.name))
        if not role:
            raise ValidationError(f"Unknown role: {grant.name}")
        if grant.name == SUPER_ADMIN and SUPER_ADMIN not in ctx.roles:
            raise ForbiddenError("Only super_admin can grant super_admin")
        org_id = grant.organization_id or employee.organization_id
        if org_id != employee.organization_id and not ctx.can_manage_organization(org_id):
            raise ForbiddenError("Organization management permission required for cross-organization grants")
        office_id = grant.office_id
        if office_id:
            office = await db.get(Office, office_id)
            if not office or office.organization_id != org_id:
                raise ValidationError("Role office scope must belong to the role organization")
        key = (grant.name, org_id, office_id)
        if key in seen:
            raise ValidationError("Duplicate role grant")
        seen.add(key)
        validated.append((role, org_id, office_id))
    return validated


async def _account_response(db: AsyncSession, employee: Employee, user: User) -> AccountResponse:
    result = await db.execute(
        select(Role.name, UserRole.organization_id, UserRole.office_id, UserRole.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id == user.id)
    )
    from app.schemas.account import RoleGrantResponse
    grants = [
        RoleGrantResponse(id=row.id, name=row.name, organization_id=row.organization_id, office_id=row.office_id)
        for row in result.all()
    ]
    return AccountResponse(
        user_id=user.id, employee_id=employee.id, email=user.email,
        full_name=user.full_name, is_active=user.is_active,
        token_version=user.token_version, created_at=user.created_at, roles=grants,
    )


def require_eligible_employee(employee: Employee) -> None:
    if employee.deleted_at or employee.status != "active" or employee.employment_status == "terminated":
        raise ValidationError("Aktifkan kembali karyawan sebelum mengaktifkan akun.")


async def require_eligible_profile(db, employee):
    require_eligible_employee(employee)
    org = await db.scalar(select(Organization.id).where(
        Organization.id == employee.organization_id, Organization.deleted_at.is_(None),
        Organization.status == "active",
    ).with_for_update(read=True))
    if not org:
        raise ValidationError("Organisasi karyawan tidak aktif.")
    primary = await db.scalar(select(EmployeeOffice.office_id).where(
        EmployeeOffice.employee_id == employee.id, EmployeeOffice.organization_id == employee.organization_id,
        EmployeeOffice.is_primary.is_(True),
    ))
    if primary:
        await _active_site(db, employee, employee.organization_id, primary, assigned=True)


async def _active_site(db, employee, org, office_id, *, assigned):
    stmt = select(Office.id).where(
        Office.id == office_id, Office.organization_id == org,
        Office.deleted_at.is_(None), Office.status == "active",
    )
    if assigned:
        stmt = stmt.join(EmployeeOffice, EmployeeOffice.office_id == Office.id).where(
            EmployeeOffice.employee_id == employee.id, EmployeeOffice.organization_id == org,
        )
    if not await db.scalar(stmt.with_for_update(read=True)):
        raise ValidationError("Periksa lokasi aktif dan penempatan karyawan.")


async def _creation_roles(db, ctx, employee, roles):
    grants = await _validate_roles(db, ctx, employee, roles)
    return await check_creation_grants(db, employee, grants)


async def check_creation_grants(db, employee, grants):
    for role, org, site in grants:
        if role.name == SUPER_ADMIN and await db.scalar(scheduled(employee)):
            raise ConflictError("Batalkan jadwal penghentian sebelum menetapkan Super Admin")
        validate_role_scope(role.name, site)
        if role.name == SUPER_ADMIN and (site or org not in (None, employee.organization_id)):
            raise ValidationError("Super Admin berlaku global tanpa batasan lokasi.")
        if site:
            await _active_site(db, employee, org, site, assigned=role.name in SITE_REQUIRED)
    return grants


async def create_account(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: AccountCreate, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    employee = await db.scalar(
        select(Employee).where(Employee.id == employee_id, Employee.deleted_at.is_(None))
        .with_for_update().execution_options(populate_existing=True)
    )
    if not employee:
        raise NotFoundError("Employee not found")
    await require_eligible_profile(db, employee)
    if employee.user_id:
        raise ConflictError("Employee already has a user account")
    email = str(payload.email).lower()
    if await db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise ConflictError("Email already registered")
    validated_roles = await _creation_roles(db, ctx, employee, payload.roles)
    await creation_review(db, ctx, employee.organization_id, payload, validated_roles)
    user = User(
        organization_id=employee.organization_id,
        email=email,
        full_name=payload.full_name or employee.full_name,
        password_hash=await run_in_threadpool(hash_password, payload.password),
        is_active=True,
        token_version=0,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Email already registered") from exc
    employee.user_id = user.id
    for role, org_id, office_id in validated_roles:
        db.add(UserRole(
            user_id=user.id, role_id=role.id, organization_id=org_id, office_id=office_id
        ))
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Duplicate role assignment") from exc
    await log_audit(
        db, ctx, action="account.created", resource_type="user_account", resource_id=user.id,
        organization_id=employee.organization_id,
        after={"employee_id": str(employee.id), "email": user.email,
               "roles": [grant.name for grant, _, _ in validated_roles],
               "role_grants": [{"role": role.name, "organization_id": str(org_id),
                                "office_id": str(office_id) if office_id else None}
                               for role, org_id, office_id in validated_roles]},
        request=request,
    )
    return await _account_response(db, employee, user)


async def create_bulk_accounts(
    db: AsyncSession, ctx: TenantContext, payload: BulkAccountRequest, request: Request,
) -> list[BulkAccountResultItem]:
    _assert_admin(ctx, payload.organization_id)
    if not any(
        grant.name == HR_ADMIN and (grant.organization_id or ctx.organization_id) == payload.organization_id
        for grant in ctx.grants
    ):
        raise ForbiddenError("Bulk account provisioning requires HR permission")

    email_adapter = TypeAdapter(EmailStr)
    seen_ids = set()
    seen_emails = set()
    results = []
    # Deterministic lock order for batches that contain the same employees.
    for item in sorted(payload.employees, key=lambda item: item.employee_id):
        result = BulkAccountResultItem(employee_id=item.employee_id, status="failed")
        results.append(result)
        if item.employee_id in seen_ids:
            result.reason = "Profil tercantum lebih dari sekali."
            continue
        seen_ids.add(item.employee_id)
        statement = select(Employee).where(
            Employee.id == item.employee_id, Employee.organization_id == payload.organization_id,
            Employee.deleted_at.is_(None),
        )
        if not payload.dry_run:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        employee = await db.scalar(statement)
        if not employee:
            result.reason = "Profil karyawan tidak ditemukan dalam organisasi tujuan."
            continue
        if employee.user_id:
            result.status = "skipped"
            result.reason = "Profil sudah memiliki akun."
            continue
        try:
            await require_eligible_profile(db, employee)
        except ValidationError as exc:
            result.reason = exc.detail
            continue
        try:
            email = str(email_adapter.validate_python(item.email or employee.email or "")).lower()
        except PydanticValidationError:
            result.reason = "Isi email login yang valid."
            continue
        if len(email) > 255:
            result.reason = "Email login maksimal 255 karakter."
            continue
        result.email = email
        if email in seen_emails or await db.scalar(select(User.id).where(func.lower(User.email) == email)):
            result.reason = "Email login sudah dipakai."
            continue
        roles = [RoleGrant(name="employee")]
        if item.role not in SITE_REQUIRED and item.office_id is not None:
            result.reason = "Peran ini tidak menerima cakupan lokasi."
            continue
        if item.role != "employee":
            roles.append(RoleGrant(name=item.role, office_id=item.office_id))
        try:
            if payload.dry_run:
                await _creation_roles(db, ctx, employee, roles)
                result.status = "ready"
            else:
                password = f"Aa1!{token_urlsafe(18)}"
                async with db.begin_nested():
                    await create_account(db, ctx, employee.id, AccountCreate(
                        email=email, password=password, roles=roles,
                    ), request)
                result.status = "created"
                result.initial_password = password
            seen_emails.add(email)
        except ConflictError:
            result.reason = "Akun atau email baru saja digunakan. Periksa kembali."
        except ValidationError as exc:
            result.reason = exc.detail
    return results


async def update_email(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: AccountEmailUpdate, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await db.scalar(select(User).where(User.id == employee.user_id).with_for_update())
    if not user or user.organization_id != employee.organization_id:
        raise NotFoundError("User account not found")

    account = await _account_response(db, employee, user)
    if not ctx.is_super_admin and any(
        grant.name == SUPER_ADMIN
        or not ctx.can_manage_organization(grant.organization_id or user.organization_id)
        for grant in account.roles
    ):
        raise ForbiddenError("Account grants exceed your organization scope")

    email = str(payload.email).lower()
    previous_email = user.email
    if email == previous_email:
        return account
    if await db.scalar(select(User.id).where(func.lower(User.email) == email, User.id != user.id)):
        raise ConflictError("Email already registered")
    await account_review(db, ctx, user, "Ubah email", [user.email, email])
    user.email = email
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Email already registered") from exc
    await log_audit(
        db, ctx, action="account.email_changed", resource_type="user_account", resource_id=user.id,
        organization_id=employee.organization_id,
        before={"email": previous_email}, after={"email": email}, request=request,
    )
    return account.model_copy(update={"email": email})


async def update_status(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: AccountStatusUpdate, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await db.get(User, employee.user_id, with_for_update=True)
    if not user or user.deleted_at or user.organization_id != employee.organization_id:
        raise NotFoundError("User account not found")
    if payload.is_active:
        await db.refresh(employee)
        await require_eligible_profile(db, employee)
    elif user.id == ctx.user.id:
        raise ForbiddenError("Anda tidak dapat menonaktifkan akun sendiri.")
    await protect_super_admin(db, ctx, user, removing_access=not payload.is_active)
    before = snapshot(user)
    await account_review(db, ctx, user, "Status akun", [user.is_active, payload.is_active])
    user.is_active = payload.is_active
    if not payload.is_active:
        user.token_version += 1
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
    await db.flush()
    await log_audit(
        db, ctx, action="account.status_changed", resource_type="user_account",
        resource_id=user.id, organization_id=employee.organization_id,
        before={"is_active": before["is_active"]}, after={"is_active": user.is_active},
        request=request,
    )
    return await _account_response(db, employee, user)


async def reset_password(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    payload: PasswordReset, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await db.get(User, employee.user_id, with_for_update=True)
    if not user or user.deleted_at:
        raise NotFoundError("User account not found")
    await protect_super_admin(db, ctx, user)
    await account_review(db, ctx, user, "Reset kata sandi", payload.new_password)
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await db.flush()
    await log_audit(
        db, ctx, action="account.password_reset", resource_type="user_account",
        resource_id=user.id, organization_id=employee.organization_id,
        after={"password_reset": True}, request=request,
    )
    return await _account_response(db, employee, user)


def _role_snapshot(name, organization_id, office_id):
    return {"name": name, "organization_id": str(organization_id) if organization_id else None,
            "office_id": str(office_id) if office_id else None}


async def _lock_role_target(db, ctx, user_id):
    user = await db.get(User, user_id, with_for_update=True)
    if not user:
        raise NotFoundError("User not found")
    if user.id == ctx.user.id:
        raise ForbiddenError("Anda tidak dapat mengubah peran akun sendiri.")
    return user


def _assert_existing_grant(ctx, grant, name):
    if name == SUPER_ADMIN and not ctx.is_super_admin:
        raise ForbiddenError("Only super_admin can change super_admin")
    if grant.organization_id and not ctx.can_manage_organization(grant.organization_id):
        raise ForbiddenError("Cakupan peran berada di luar organisasi yang Anda kelola.")


async def replace_roles(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID,
    roles: list[RoleGrant], request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await _lock_role_target(db, ctx, employee.user_id)
    validated = await _creation_roles(db, ctx, employee, roles)
    existing = (await db.execute(select(UserRole, Role.name).join(Role, Role.id == UserRole.role_id)
                                 .where(UserRole.user_id == employee.user_id))).all()
    for grant, name in existing:
        _assert_existing_grant(ctx, grant, name)
    if any(name == SUPER_ADMIN for _, name in existing) and not any(role.name == SUPER_ADMIN for role, *_ in validated):
        raise ForbiddenError("Gunakan Akun & Hak Akses untuk mengubah peran Super Admin.")
    scopes = {(name, grant.organization_id or employee.organization_id, grant.office_id) for grant, name in existing}
    for role, org_id, office_id in validated:
        if (role.name, org_id, office_id) not in scopes:
            validate_role_scope(role.name, office_id)
            if office_id and (await db.get(Office, office_id)).status != "active":
                raise ValidationError("Pilih lokasi pemberian peran yang aktif.")
    before = [_role_snapshot(name, grant.organization_id, grant.office_id) for grant, name in existing]
    await role_review(db, ctx, user, validated)
    for grant, _ in existing:
        await db.delete(grant)
    await db.flush()
    for role, org_id, office_id in validated:
        db.add(UserRole(
            user_id=employee.user_id, role_id=role.id,
            organization_id=org_id, office_id=office_id,
        ))
    await db.flush()
    await invalidate(db, user)
    await log_audit(
        db, ctx, action="account.roles_changed", resource_type="user_account",
        resource_id=employee.user_id, organization_id=employee.organization_id,
        before={"roles": before}, after={"roles": [_role_snapshot(role.name, org_id, office_id) for role, org_id, office_id in validated]},
        request=request,
    )
    return await _account_response(db, employee, user)


async def add_role(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID, payload: RoleGrant, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await _lock_role_target(db, ctx, employee.user_id)
    validate_role_scope(payload.name, payload.office_id)
    validated = await _creation_roles(db, ctx, employee, [payload])
    role, org_id, office_id = validated[0]
    if office_id and (await db.get(Office, office_id)).status != "active":
        raise ValidationError("Pilih lokasi pemberian peran yang aktif.")
    existing = await db.scalar(select(UserRole).where(
        UserRole.user_id == employee.user_id, UserRole.role_id == role.id,
        UserRole.organization_id == org_id, UserRole.office_id == office_id,
    ))
    if existing:
        raise ConflictError("Role already assigned")
    await account_review(db, ctx, user, "Tambah peran", [role.name, org_id, office_id], proposed=[role.name])
    db.add(UserRole(user_id=employee.user_id, role_id=role.id, organization_id=org_id, office_id=office_id))
    await db.flush()
    await log_audit(db, ctx, action="account.role_added", resource_type="user_account", resource_id=employee.user_id,
                    organization_id=employee.organization_id, after={"role": role.name, "organization_id": str(org_id) if org_id else None, "office_id": str(office_id) if office_id else None}, request=request)
    return await _account_response(db, employee, user)

async def remove_role(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID, user_role_id: UUID, request: Request | None = None,
) -> AccountResponse:
    employee = await _employee(db, employee_id)
    _assert_admin(ctx, employee.organization_id)
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await _lock_role_target(db, ctx, employee.user_id)
    grant = await db.get(UserRole, user_role_id)
    if not grant or grant.user_id != employee.user_id:
        raise NotFoundError("Role assignment not found")
    role = await db.get(Role, grant.role_id)
    role_name = role.name if role else "unknown"
    _assert_existing_grant(ctx, grant, role_name)
    if role_name == SUPER_ADMIN:
        raise ForbiddenError("Gunakan Akun & Hak Akses untuk mengubah peran Super Admin.")
    before = {"role": role_name, "organization_id": str(grant.organization_id) if grant.organization_id else None, "office_id": str(grant.office_id) if grant.office_id else None}
    await account_review(db, ctx, user, "Cabut peran", grant.id)
    await db.delete(grant)
    await db.flush()
    await invalidate(db, user)
    await log_audit(db, ctx, action="account.role_removed", resource_type="user_account", resource_id=employee.user_id,
                    organization_id=employee.organization_id, before=before, request=request)
    return await _account_response(db, employee, user)
