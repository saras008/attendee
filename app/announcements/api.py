from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.announcements import service
from app.announcements.schemas import (
    AnnouncementAdminResponse,
    AnnouncementCreate,
    AnnouncementReceiptResponse,
    EmployeeAnnouncementResponse,
)
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/announcements", tags=["Announcements"])


@router.get("", response_model=list[AnnouncementAdminResponse])
async def list_announcements(
    offset: int = Query(0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    rows = await service.list_for_managers(db, ctx, limit, offset)
    return [
        {
            **_fields(row["announcement"]),
            "recipient_count": row["recipient_count"],
            "read_count": row["read_count"],
            "acknowledged_count": row["acknowledged_count"],
        }
        for row in rows
    ]


@router.post("", response_model=AnnouncementAdminResponse, status_code=201)
async def create_announcement(
    payload: AnnouncementCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    announcement = await service.create_announcement(
        db, ctx,
        title=payload.title,
        body=payload.body,
        office_id=payload.office_id,
        requires_acknowledgement=payload.requires_acknowledgement,
        expires_at=payload.expires_at,
        notify_scope=payload.notify_scope,
        request=request,
    )
    await db.commit()
    recipients = await service.recipient_count(db, ctx.organization_id, announcement.office_id)
    return {
        **_fields(announcement),
        "recipient_count": recipients,
        "read_count": 0,
        "acknowledged_count": 0,
    }


@router.get("/me", response_model=list[EmployeeAnnouncementResponse])
async def list_my_announcements(
    offset: int = Query(0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    rows = await service.list_for_employee(db, ctx, limit, offset)
    return [
        {
            **_fields(row["announcement"]),
            "read_at": row["read_at"],
            "acknowledged_at": row["acknowledged_at"],
        }
        for row in rows
    ]


@router.post("/{announcement_id}/read", response_model=AnnouncementReceiptResponse)
async def mark_announcement_read(
    announcement_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    receipt = await service.mark_read(db, ctx, announcement_id)
    await db.commit()
    return receipt


@router.post("/{announcement_id}/acknowledge", response_model=AnnouncementReceiptResponse)
async def acknowledge_announcement(
    announcement_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    receipt = await service.acknowledge(db, ctx, announcement_id)
    await db.commit()
    return receipt


def _fields(announcement) -> dict:
    return {
        "id": announcement.id,
        "office_id": announcement.office_id,
        "title": announcement.title,
        "body": announcement.body,
        "requires_acknowledgement": announcement.requires_acknowledgement,
        "expires_at": announcement.expires_at,
        "created_at": announcement.created_at,
    }
