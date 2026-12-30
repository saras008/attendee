"""Transactional device alerts. No delivery address is accepted from a device."""
import asyncio
import logging
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import DeviceNotice, SecurityProfile
from app.services.audit_service import log_audit

logger = logging.getLogger(__name__)
MESSAGES = {
    "register": "Ada upaya pendaftaran ponsel baru.",
    "transfer": "Ada upaya pemindahan akses ke ponsel lain.",
    "recovery": "Ada upaya pemulihan akses ponsel.",
    "lost": "Ada upaya pelaporan ponsel hilang.",
    "activate": "Ada upaya aktivasi ponsel pengganti.",
    "registered": "Pendaftaran ponsel berhasil.",
    "replaced": "Ponsel pengganti telah diaktifkan. Sesi ponsel lama berakhir.",
    "suspended": "Akses ponsel ditangguhkan.",
    "revoked": "Akses ponsel dicabut.",
}


async def queue_notice(db, org, owner, event, action):
    if not get_settings().device_notifications_enabled:
        return
    profile = await db.scalar(select(SecurityProfile.user_id).where(
        SecurityProfile.user_id == owner, SecurityProfile.organization_id == org))
    if not profile and action not in {"lost", "suspended", "revoked"}:
        raise HTTPException(403, "verified_contact_required")
    await db.execute(insert(DeviceNotice).values(
        organization_id=org, user_id=owner, event_id=event, action=action,
    ).on_conflict_do_nothing(index_elements=["event_id", "user_id", "action"]))
    await log_audit(db, None, actor_id=owner, organization_id=org, action=f"device.notice.{action}",
                    resource_type="device_event", resource_id=event)


def send_notice(address, notice):
    settings = get_settings()
    message = EmailMessage()
    message["Subject"] = "Smart Attendance · Keamanan perangkat"
    message["From"] = settings.device_smtp_from
    message["To"] = address
    message["Message-ID"] = f"<{notice.id}@smart-attendance.invalid>"
    message.set_content(f"{MESSAGES[notice.action]}\n{notice.created_at.isoformat()}\n"
                        "Jika Anda tidak mengenali aktivitas ini, segera hubungi HR melalui saluran resmi.")
    with smtplib.SMTP_SSL(settings.device_smtp_host, settings.device_smtp_port,
                          timeout=10, context=ssl.create_default_context()) as smtp:
        if settings.device_smtp_username:
            smtp.login(settings.device_smtp_username, settings.device_smtp_password)
        smtp.send_message(message)


async def dispatch_one(db, send=send_notice):
    now = datetime.now(timezone.utc)
    notice = await db.scalar(select(DeviceNotice).where(
        DeviceNotice.delivered_at.is_(None), DeviceNotice.due_at <= now,
    ).order_by(DeviceNotice.due_at).limit(1).with_for_update(skip_locked=True))
    if not notice:
        return False
    recipient = await db.scalar(select(SecurityProfile.verified_email).where(
        SecurityProfile.user_id == notice.user_id, SecurityProfile.organization_id == notice.organization_id,
        SecurityProfile.verified_at <= notice.created_at))
    notice.attempts += 1
    try:
        if not recipient:
            raise ValueError("No pre-existing verified channel")
        await asyncio.to_thread(send, recipient, notice)
    except Exception:
        notice.due_at = now + timedelta(seconds=min(3600, 30 * 2 ** min(7, notice.attempts - 1)))
        logger.warning("Device notification deferred", extra={"extra_fields": {"attempt": notice.attempts}})
    else:
        notice.delivered_at = datetime.now(timezone.utc)
    await db.commit()
    return True


async def run():
    while True:
        try:
            async with AsyncSessionLocal() as db:
                if await dispatch_one(db):
                    continue
        except Exception:
            logger.error("Device notification worker temporarily unavailable")
        await asyncio.sleep(10)
