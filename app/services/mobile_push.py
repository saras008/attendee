"""Android push is a hint. The authenticated inbox remains authoritative."""

import hashlib
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, func, or_, select

from app.core.database import AsyncSessionLocal
from app.core.device_sessions import eligible_users
from app.models.entities import MobilePush, PersonalBinding, PolicyNotice, RefreshToken, User


def cipher(settings):
    if not re.fullmatch("[a-z][a-z0-9-]{4,28}[a-z0-9]", settings.fcm_project):
        return None
    try:
        return Fernet(settings.fcm_token_key.encode())
    except ValueError:
        return None


def active_family(binding, family):
    return (
        select(RefreshToken.id)
        .where(
            RefreshToken.binding_id == binding,
            RefreshToken.family_id == family,
            RefreshToken.audience == "mobile",
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > func.now(),
        )
        .exists()
    )


async def unregister(db, binding, family):
    await db.execute(
        delete(MobilePush).where(MobilePush.binding_id == binding, MobilePush.family_id == family)
    )


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def deliver(client, project, bearer, token, event_id, *, operations=False):
    message = {
        "token": token,
        "notification": {
            "title": "Pemberitahuan",
            "body": (
                "Buka dashboard untuk meninjau pembaruan operasional."
                if operations else "Buka aplikasi untuk melihat pembaruan."
            ),
        },
        "data": {"event_id": str(event_id)},
        "android": {
            "ttl": "3600s",
            "notification": {"tag": str(event_id), "visibility": "PRIVATE"},
        },
    }
    response = await client.post(
        f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
        headers={"Authorization": "Bearer " + bearer},
        json={"message": message},
    )
    payload = response.json()
    if response.status_code == 200 and payload.get("name"):
        return "sent"
    if response.status_code == 404 and any(
        row.get("errorCode") == "UNREGISTERED"
        for row in payload.get("error", {}).get("details", [])
    ):
        return "invalid"
    return "retry"


async def dispatch(settings, *, urgent=None):
    from app.jobs.priority_worker import urgent_notice

    ok = True
    box = cipher(settings)
    if not box or not settings.fcm_access_token_file:
        return False
    try:
        bearer = Path(settings.fcm_access_token_file).read_text().strip()
    except (OSError, ValueError):
        return False
    if not bearer or not bearer.isascii() or not bearer.isprintable():
        return False
    queue = (
        select(PolicyNotice, MobilePush)
        .join(
            PersonalBinding,
            (PersonalBinding.organization_id == PolicyNotice.organization_id)
            & (PersonalBinding.user_id == PolicyNotice.user_id),
        )
        .join(MobilePush, MobilePush.binding_id == PersonalBinding.id)
        .join(User, User.id == PersonalBinding.user_id)
        .where(
            PolicyNotice.push_pending,
            PersonalBinding.state == "active",
            User.organization_id == PolicyNotice.organization_id,
            User.id.in_(eligible_users().with_only_columns(User.id)),
            active_family(MobilePush.binding_id, MobilePush.family_id),
            or_(PolicyNotice.push_after.is_(None), PolicyNotice.push_after <= func.now()),
            PolicyNotice.created_at >= func.now() - timedelta(days=1),
        )
        .order_by(PolicyNotice.created_at)
        .limit(1)
        .with_for_update(of=[PolicyNotice, MobilePush, PersonalBinding], skip_locked=True)
    )
    if urgent is not None:
        queue = queue.where(urgent_notice() if urgent else ~urgent_notice())
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        for _ in range(5 if urgent else 50):
            async with AsyncSessionLocal.begin() as db:
                row = (await db.execute(queue)).first()
                if row is None:
                    return ok
                notice, registration = row
                try:
                    token = box.decrypt(registration.ciphertext).decode()
                    status = await deliver(client, settings.fcm_project, bearer, token, notice.id)
                except (InvalidToken, ValueError, httpx.HTTPError, AttributeError, TypeError):
                    status = "retry"
                if status == "sent":
                    notice.push_pending = False
                elif status == "invalid":
                    await db.delete(registration)
                else:
                    ok = False
                    notice.push_after = datetime.now(UTC) + timedelta(seconds=15 if urgent else 300)
    return ok
