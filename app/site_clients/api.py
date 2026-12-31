from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.site_clients import service
from app.site_clients.schemas import (
    ContractStatus,
    SiteClientCreate,
    SiteClientListResponse,
    SiteClientRow,
    SiteClientUpdate,
)

router = APIRouter(prefix="/site-clients", tags=["Lokasi operasional & Klien"])


@router.get("", response_model=SiteClientListResponse)
async def list_site_clients(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    region: str | None = Query(default=None, max_length=50),
    sort: Literal["site_name", "-site_name", "-personnel_count"] = "site_name",
    office_id: UUID | None = None,
    contract_status: ContractStatus | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_site_clients(
        db, ctx, page=page, page_size=page_size,
        sort=sort, office_id=office_id, search=search, region=region, contract_status=contract_status,
    )


@router.post("", response_model=SiteClientRow, status_code=201)
async def create_site_client(
    payload: SiteClientCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    row = await service.create_site_client(db, ctx, payload, request=request)
    await db.commit()
    return row


@router.patch("/{office_id}", response_model=SiteClientRow)
async def update_site_client(
    office_id: UUID,
    payload: SiteClientUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    row = await service.update_site_client(db, ctx, office_id, payload, request=request)
    await db.commit()
    return row
