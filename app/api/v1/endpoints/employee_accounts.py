from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas import AccountCreate, AccountResponse, AccountStatusUpdate, PasswordReset, RoleGrant
from app.schemas.account import AccountEmailUpdate, BulkAccountRequest, BulkAccountResultItem
from app.services import employee_account_service

router = APIRouter(prefix="/employees/{employee_id}/account", tags=["Employee Accounts"])
bulk_router = APIRouter(prefix="/employees/accounts", tags=["Employee Accounts"])


@bulk_router.post("/bulk", response_model=list[BulkAccountResultItem], response_model_exclude_none=True)
async def create_bulk_accounts(
    payload: BulkAccountRequest, request: Request, response: Response,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.create_bulk_accounts(db, ctx, payload, request)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("", response_model=AccountResponse)
async def create_account(
    employee_id: UUID,
    payload: AccountCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.create_account(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.patch("/email", response_model=AccountResponse)
async def update_account_email(
    employee_id: UUID,
    payload: AccountEmailUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.update_email(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.patch("/status", response_model=AccountResponse)
async def update_account_status(
    employee_id: UUID,
    payload: AccountStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.update_status(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.post("/reset-password", response_model=AccountResponse)
async def reset_password(
    employee_id: UUID,
    payload: PasswordReset,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.reset_password(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.patch("/roles", response_model=AccountResponse)
async def replace_roles(
    employee_id: UUID,
    payload: list[RoleGrant],
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.replace_roles(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.post("/roles", response_model=AccountResponse)
async def add_role(
    employee_id: UUID,
    payload: RoleGrant,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.add_role(db, ctx, employee_id, payload, request)
    await db.commit()
    return result


@router.delete("/roles/{user_role_id}", response_model=AccountResponse)
async def remove_role(
    employee_id: UUID,
    user_role_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await employee_account_service.remove_role(db, ctx, employee_id, user_role_id, request)
    await db.commit()
    return result
