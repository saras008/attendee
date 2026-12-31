from datetime import datetime
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    Announcement,
    AnnouncementReceipt,
    CommandNotification,
    Employee,
    EmployeeOffice,
    Office,
)
from app.permissions.context import HR_ADMIN, OFFICE_ADMIN, SUPER_ADMIN, TenantContext
from app.services.audit_service import log_audit

ANNOUNCEMENT_MANAGER_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN}


def _require_manager(ctx: TenantContext) -> None:
    if not (ctx.roles & ANNOUNCEMENT_MANAGER_ROLES):
        raise ForbiddenError("Announcement management access required")


async def recipient_counts(
    db: AsyncSession, organization_id: UUID
) -> tuple[int, dict[UUID, int]]:
    total = int(
        await db.scalar(
            select(func.count(Employee.id)).where(
                Employee.organization_id == organization_id,
                Employee.status == "active",
                Employee.employment_status == "active",
                Employee.deleted_at.is_(None),
            )
        )
        or 0
    )
    rows = (
        await db.execute(
            select(EmployeeOffice.office_id, func.count(func.distinct(EmployeeOffice.employee_id)))
            .join(Employee, Employee.id == EmployeeOffice.employee_id)
            .where(
                EmployeeOffice.organization_id == organization_id,
                Employee.status == "active",
                Employee.employment_status == "active",
                Employee.deleted_at.is_(None),
            )
            .group_by(EmployeeOffice.office_id)
        )
    ).all()
    return total, {office_id: int(count) for office_id, count in rows}


async def recipient_count(db: AsyncSession, organization_id: UUID, office_id: UUID | None) -> int:
    stmt = select(func.count(Employee.id)).where(
        Employee.organization_id == organization_id,
        Employee.status == "active",
        Employee.employment_status == "active",
        Employee.deleted_at.is_(None),
    )
    if office_id is not None:
        stmt = stmt.where(
            Employee.id.in_(
                select(EmployeeOffice.employee_id).where(
                    EmployeeOffice.organization_id == organization_id,
                    EmployeeOffice.office_id == office_id,
                )
            )
        )
    return int(await db.scalar(stmt) or 0)


async def _employee_office_ids(db: AsyncSession, employee: Employee) -> list[UUID]:
    rows = await db.scalars(
        select(EmployeeOffice.office_id).where(
            EmployeeOffice.organization_id == employee.organization_id,
            EmployeeOffice.employee_id == employee.id,
        )
    )
    return list(rows)


def _visible_to_employee(organization_id: UUID, office_ids: list[UUID]):
    office_clause = Announcement.office_id.is_(None)
    if office_ids:
        office_clause = or_(office_clause, Announcement.office_id.in_(office_ids))
    return and_(
        Announcement.organization_id == organization_id,
        office_clause,
        or_(Announcement.expires_at.is_(None), Announcement.expires_at > utcnow()),
    )


async def create_announcement(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    title: str,
    body: str,
    office_id: UUID | None,
    requires_acknowledgement: bool,
    expires_at: datetime | None,
    notify_scope: str | None = None,
    request: Request | None = None,
) -> Announcement:
    _require_manager(ctx)
    organization_id = ctx.organization_id
    if office_id is None:
        if not ctx.can_manage_organization(organization_id):
            raise ForbiddenError("Only HR or super admin can announce to the whole organization")
    else:
        office = await db.get(Office, office_id)
        if office is None or office.organization_id != organization_id:
            raise NotFoundError("Office not found")
        if not ctx.can_manage_office(organization_id, office_id):
            raise ForbiddenError("Office scope required")
    if expires_at is not None and expires_at <= utcnow():
        raise ValidationError("Expiry must be in the future")

    if office_id is None:
        if notify_scope == "site":
            raise ValidationError("Pengumuman seluruh organisasi tidak dapat diberi notifikasi per site")
        scope = notify_scope or "organization"
    else:
        if notify_scope == "organization":
            raise ValidationError("Pengumuman per site tidak dapat diberi notifikasi seluruh organisasi")
        scope = notify_scope or "site"

    announcement = Announcement(
        organization_id=organization_id,
        office_id=office_id,
        title=title.strip(),
        body=body.strip(),
        requires_acknowledgement=requires_acknowledgement,
        created_by=ctx.user.id,
        expires_at=expires_at,
    )
    db.add(announcement)
    await db.flush()

    if scope != "none":
        db.add(CommandNotification(
            organization_id=organization_id,
            office_id=announcement.office_id if scope == "site" else None,
            notification_type="announcement",
            priority="high" if requires_acknowledgement else "normal",
            title=announcement.title,
            body=announcement.body,
            resource_type="announcement",
            resource_id=announcement.id,
            payload={
                "announcement_id": str(announcement.id),
                "office_id": str(announcement.office_id) if announcement.office_id else None,
                "notify_scope": scope,
            },
        ))

    await log_audit(
        db, ctx, action="announcement.created", resource_type="announcement",
        resource_id=announcement.id, request=request,
    )
    return announcement


async def list_for_managers(db: AsyncSession, ctx: TenantContext, limit: int, offset: int = 0) -> list[dict]:
    _require_manager(ctx)
    organization_id = ctx.organization_id
    stmt = select(Announcement).where(Announcement.organization_id == organization_id)
    if not ctx.can_manage_organization(organization_id):
        allowed = list(ctx.office_ids)
        if not allowed:
            return []
        stmt = stmt.where(Announcement.office_id.in_(allowed))
    announcements = list(await db.scalars(stmt.order_by(Announcement.created_at.desc(), Announcement.id.desc()).offset(offset).limit(limit)))
    if not announcements:
        return []

    receipt_rows = await db.execute(
        select(
            AnnouncementReceipt.announcement_id,
            func.count(AnnouncementReceipt.employee_id),
            func.count(AnnouncementReceipt.acknowledged_at),
        )
        .where(AnnouncementReceipt.announcement_id.in_([a.id for a in announcements]))
        .group_by(AnnouncementReceipt.announcement_id)
    )
    receipts = {row[0]: (row[1], row[2]) for row in receipt_rows}
    total_recipients, office_recipients = await recipient_counts(db, organization_id)

    result = []
    for announcement in announcements:
        read_count, acknowledged_count = receipts.get(announcement.id, (0, 0))
        recipients = (
            total_recipients
            if announcement.office_id is None
            else office_recipients.get(announcement.office_id, 0)
        )
        result.append({
            "announcement": announcement,
            "recipient_count": recipients,
            "read_count": read_count,
            "acknowledged_count": acknowledged_count,
        })
    return result


async def list_for_employee(db: AsyncSession, ctx: TenantContext, limit: int, offset: int = 0) -> list[dict]:
    employee = await require_self_employee(db, ctx)
    office_ids = await _employee_office_ids(db, employee)
    rows = await db.execute(
        select(Announcement, AnnouncementReceipt)
        .outerjoin(
            AnnouncementReceipt,
            and_(
                AnnouncementReceipt.announcement_id == Announcement.id,
                AnnouncementReceipt.employee_id == employee.id,
            ),
        )
        .where(_visible_to_employee(employee.organization_id, office_ids))
        .order_by(Announcement.created_at.desc(), Announcement.id.desc()).offset(offset)
        .limit(limit)
    )
    return [
        {
            "announcement": announcement,
            "read_at": receipt.read_at if receipt else None,
            "acknowledged_at": receipt.acknowledged_at if receipt else None,
        }
        for announcement, receipt in rows.all()
    ]


async def _visible_announcement_for(db: AsyncSession, ctx: TenantContext, announcement_id: UUID):
    employee = await require_self_employee(db, ctx)
    office_ids = await _employee_office_ids(db, employee)
    announcement = await db.scalar(
        select(Announcement).where(
            Announcement.id == announcement_id,
            _visible_to_employee(employee.organization_id, office_ids),
        )
    )
    if announcement is None:
        raise NotFoundError("Announcement not found")
    return employee, announcement


async def _record_receipt(
    db: AsyncSession, employee: Employee, announcement_id: UUID, *, acknowledge: bool
) -> AnnouncementReceipt:
    now = utcnow()
    await db.execute(
        insert(AnnouncementReceipt)
        .values(
            announcement_id=announcement_id,
            employee_id=employee.id,
            organization_id=employee.organization_id,
            read_at=now,
            acknowledged_at=now if acknowledge else None,
        )
        .on_conflict_do_nothing(index_elements=["announcement_id", "employee_id"])
    )
    receipt = await db.get(AnnouncementReceipt, (announcement_id, employee.id), populate_existing=True)
    if acknowledge and receipt.acknowledged_at is None:
        receipt.acknowledged_at = now
        await db.flush()
    return receipt


async def mark_read(db: AsyncSession, ctx: TenantContext, announcement_id: UUID) -> AnnouncementReceipt:
    employee, _ = await _visible_announcement_for(db, ctx, announcement_id)
    return await _record_receipt(db, employee, announcement_id, acknowledge=False)


async def acknowledge(db: AsyncSession, ctx: TenantContext, announcement_id: UUID) -> AnnouncementReceipt:
    employee, announcement = await _visible_announcement_for(db, ctx, announcement_id)
    if not announcement.requires_acknowledgement:
        raise ValidationError("Pengumuman ini tidak memerlukan konfirmasi")
    return await _record_receipt(db, employee, announcement_id, acknowledge=True)
