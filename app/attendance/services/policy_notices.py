"""Transactional inbox. Run the delivery job periodically, independently of HTTP."""

import asyncio
import logging
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.attendance.services.policy_portal import end_date
from app.attendance.services.policy_versions import candidate_versions
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.timezones import local_zone
from app.models.entities import Employee, Organization, PolicyNotice, Role, User, UserRole


async def queue(db, row, recipients, event, message, email=True):
    if not recipients:
        return
    for user in set(recipients) - {None}:
        await db.execute(
            insert(PolicyNotice)
            .values(
                organization_id=row.organization_id,
                user_id=user,
                event=f"{row.id}:{event}",
                message=f"{row.code} v{row.version} — {message}",
                email_pending=email,
            )
            .on_conflict_do_nothing(constraint="uq_policy_notice")
        )


def admins(org):
    return (
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, UserRole.role_id == Role.id)
        .where(
            User.organization_id == org,
            User.is_active,
            Role.name.in_(["super_admin", "hr_admin"]),
            (UserRole.organization_id == org) | UserRole.organization_id.is_(None),
        )
    )


async def notify(db, row, action, people):
    org = row.organization_id
    owner = UUID(row.workflow["submitted_by"]) if "submitted_by" in row.workflow else None
    if action == "submit":
        recipients = set(await db.scalars(admins(org))) - {owner}
        await queue(db, row, recipients, action, "Menunggu persetujuan Anda.")
    if action in {"approve", "reject"}:
        await queue(
            db,
            row,
            [owner],
            action,
            "Pengajuan disetujui." if action == "approve" else "Pengajuan ditolak.",
        )
    if action in {"approve", "publish"} and people:
        managers = select(Employee.manager_id).where(
            Employee.organization_id == org, Employee.id.in_(people)
        )
        users = await db.scalars(
            select(Employee.user_id).where(
                Employee.organization_id == org,
                Employee.deleted_at.is_(None),
                Employee.status == "active",
                Employee.id.in_(people) | Employee.id.in_(managers),
            )
        )
        await queue(
            db,
            row,
            users,
            "published",
            f"Aturan absensi berlaku mulai {row.effective_from}.",
            False,
        )


async def reminders(db):
    for org in await db.scalars(select(Organization).where(Organization.status == "active")):
        today = datetime.now(local_zone(org.timezone)).date()
        for row in await db.scalars(candidate_versions(org.id)):
            last = end_date(row)
            if row.status == "active" and last and (last - today).days in {30, 14, 7, 1}:
                await queue(
                    db,
                    row,
                    await db.scalars(admins(org.id)),
                    f"expiry:{last}:{today}",
                    f"Masa berlaku berakhir pada {last}.",
                )


def send_email(settings, notice, address):
    msg = EmailMessage()
    msg["From"], msg["To"] = settings.device_smtp_from, address
    msg["Subject"] = "Kebijakan absensi"
    msg.set_content(notice.message)
    with smtplib.SMTP_SSL(
        settings.device_smtp_host,
        settings.device_smtp_port,
        timeout=10,
        context=ssl.create_default_context(),
    ) as smtp:
        if settings.device_smtp_username:
            smtp.login(settings.device_smtp_username, settings.device_smtp_password)
        smtp.send_message(msg)


async def run(*, check_expiry=True, urgent=None):
    from app.jobs.priority_worker import urgent_notice

    ok = True
    settings = get_settings()
    if (
        urgent
        and not getattr(settings, "fcm_project", "")
        and not (settings.policy_push_url.startswith("https://") and settings.policy_push_token)
    ):
        # No configured provider. Never report a pending emergency push as delivered.
        async with AsyncSessionLocal.begin() as db:
            ok = not await db.scalar(
                select(PolicyNotice.id).where(urgent_notice(), PolicyNotice.push_pending).limit(1)
            )
    if check_expiry and not urgent:
        async with AsyncSessionLocal.begin() as db:
            await reminders(db)
            from app.site_clients.lifecycle import queue_renewals
            await queue_renewals(db)
    if getattr(settings, "fcm_project", ""):
        from app.services.mobile_push import dispatch

        ok = await dispatch(settings, urgent=urgent)
    for channel in ("email", "push"):
        if channel == "push" and getattr(settings, "fcm_project", ""):
            continue
        if channel == "email" and not settings.device_notifications_enabled:
            continue
        if channel == "push" and not (
            settings.policy_push_url.startswith("https://") and settings.policy_push_token
        ):
            continue
        field = channel + "_pending"
        query = (
            select(PolicyNotice, User.email)
            .join(User, User.id == PolicyNotice.user_id)
            .where(
                User.is_active,
                User.organization_id == PolicyNotice.organization_id,
                getattr(PolicyNotice, field),
            )
        )
        if urgent is not None:
            query = query.where(urgent_notice() if urgent else ~urgent_notice())
        if channel == "push":
            query = query.where(
                or_(PolicyNotice.push_after.is_(None), PolicyNotice.push_after <= func.now())
            )
        processed = []
        for _ in range(3 if urgent else 100):
            async with AsyncSessionLocal.begin() as db:
                row = (
                    await db.execute(
                        query.where(PolicyNotice.id.notin_(processed))
                        .order_by(PolicyNotice.created_at, PolicyNotice.id)
                        .limit(1)
                        .with_for_update(of=PolicyNotice, skip_locked=True)
                    )
                ).first()
                if row is None:
                    break
                notice, address = row
                processed.append(notice.id)
                try:
                    if channel == "email":
                        await asyncio.to_thread(send_email, settings, notice, address)
                    else:
                        async with httpx.AsyncClient(
                            timeout=5 if urgent else 10, trust_env=False
                        ) as client:
                            response = await client.post(
                                settings.policy_push_url,
                                headers={
                                    "Authorization": "Bearer " + settings.policy_push_token,
                                    "Idempotency-Key": str(notice.id),
                                },
                                json={
                                    "organization_id": str(notice.organization_id),
                                    "user_id": str(notice.user_id),
                                    "message": notice.message,
                                },
                            )
                            response.raise_for_status()
                except (OSError, smtplib.SMTPException, httpx.HTTPError):
                    ok = False
                    if channel == "push" and urgent is not None:
                        notice.push_after = datetime.now(UTC) + timedelta(
                            seconds=15 if urgent else 300
                        )
                    continue
                setattr(notice, field, False)
    return ok


async def run_periodically():
    next_check = 0
    loop = asyncio.get_running_loop()
    while True:
        try:
            due = loop.time() >= next_check
            await run(check_expiry=due)
            if due:
                next_check = loop.time() + 3600
        except Exception:  # noqa: BLE001 - log no provider credentials
            logging.getLogger(__name__).error("Policy notification job deferred")
        await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(run())
