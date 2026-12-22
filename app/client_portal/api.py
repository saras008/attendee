from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.client_portal.schemas import (
    ClientCompanyConfigurationUpdate,
    ClientCompanyCreate,
    ClientCompanyResponse,
    ClientCompanyUpdate,
    ClientPortalOverviewResponse,
)
from app.client_portal.service import (
    configure_customer,
    create_customer,
    list_customers,
    overview,
    update_customer,
)
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/client-portal", tags=["Client Portal"])


@router.get("/overview", response_model=ClientPortalOverviewResponse)
async def client_portal_overview(
    request: Request,
    office_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    data = await overview(db, ctx, office_id=office_id, request=request)
    await db.commit()  # audit log
    return data


@router.get("/admin/customers", response_model=list[ClientCompanyResponse])
async def client_companies(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await list_customers(db, ctx)


@router.post(
    "/admin/customers",
    response_model=ClientCompanyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_client_company(
    payload: ClientCompanyCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    company = await create_customer(db, ctx, payload, request=request)
    await db.commit()
    return company


@router.patch("/admin/customers/{customer_id}", response_model=ClientCompanyResponse)
async def update_client_company(
    customer_id: UUID,
    payload: ClientCompanyUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    company = await update_customer(db, ctx, customer_id, payload, request=request)
    await db.commit()
    return company


@router.put(
    "/admin/customers/{customer_id}/configuration",
    response_model=ClientCompanyResponse,
)
async def configure_client_company(
    customer_id: UUID,
    payload: ClientCompanyConfigurationUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    company = await configure_customer(db, ctx, customer_id, payload, request=request)
    await db.commit()
    return company
