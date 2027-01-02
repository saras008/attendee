"""Process a bounded outbox separately from the SOS lane. No recipient secrets in logs."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import MobilePush, OperationCase, PersonalBinding, User
from app.models.operations_notify import OperationsChannel as Channel
from app.models.operations_notify import OperationsDelivery as Delivery
from app.phase6.operations_notify import EXTERNAL, candidates, enqueue_operational_notice, lock_rule
from app.services import mobile_push


async def send_push(db, row):
    if os.getenv("OPERATIONS_PUSH_ENABLED") != "1":
        return "blocked"
    settings = get_settings()
    box = mobile_push.cipher(settings)
    if not box or not settings.fcm_access_token_file:
        return "blocked"
    reg = await db.scalar(
        select(MobilePush)
        .join(PersonalBinding, PersonalBinding.id == MobilePush.binding_id)
        .where(
            PersonalBinding.user_id == row.recipient,
            PersonalBinding.organization_id == row.organization_id,
            PersonalBinding.state == "active",
            mobile_push.active_family(MobilePush.binding_id, MobilePush.family_id),
        )
        .order_by(MobilePush.registered_at.desc())
        .limit(1)
        .with_for_update()
    )
    if not reg:
        return "no_device"
    try:
        bearer = Path(settings.fcm_access_token_file).read_text().strip()
        if not bearer or not bearer.isascii() or not bearer.isprintable():
            return "blocked"
        token = box.decrypt(reg.ciphertext).decode()
        async with httpx.AsyncClient(timeout=4, trust_env=False) as client:
            return await mobile_push.deliver(
                client, settings.fcm_project, bearer, token, row.id, operations=True
            )
    except (InvalidToken, ValueError, OSError, httpx.HTTPError, AttributeError, TypeError):
        return "retry"


async def allowed(db, row):
    if row.kind == "case":
        line = await db.scalar(
            select(OperationCase.service_line).where(
                OperationCase.organization_id == row.organization_id,
                OperationCase.office_id == row.office_id,
                OperationCase.id == row.resource_id,
                OperationCase.status != "closed",
            )
        )
    else:
        from app.models.shift_digest import ShiftDigest

        line = await db.scalar(
            select(ShiftDigest.service_line).where(
                ShiftDigest.organization_id == row.organization_id,
                ShiftDigest.office_id == row.office_id,
                ShiftDigest.id == row.resource_id,
            )
        )
    if not line:
        return False
    if row.channel in EXTERNAL or row.rule_version is not None:
        channel = row.channel if row.channel in EXTERNAL else "deputy"
        if channel == "whatsapp" and (not row.urgent or row.kind != "case"):
            return False
        if channel == "email" and row.kind != "digest":
            return False
        await lock_rule(db, row.office_id, channel)
        rule = await db.get(Channel, (row.office_id, channel), populate_existing=True)
        if not (
            rule
            and rule.organization_id == row.organization_id
            and rule.enabled
            and rule.version == row.rule_version
            and str(row.recipient) in rule.recipients
        ):
            return False
    return bool(
        await db.scalar(
            candidates(
                row.organization_id, row.office_id, digest=row.kind == "digest", service=line
            )
            .with_only_columns(User.id)
            .where(User.id == row.recipient)
        )
    )


SOCKET = "/run/operations/dispatch.sock"


async def forward_local(db, row):
    """One bounded, private request. Only the approved relay resolves contact details."""
    if row.channel not in EXTERNAL or os.getenv(f"OPERATIONS_{row.channel.upper()}_ENABLED") != "1":
        return "blocked"
    event = {
        "delivery_id": str(row.id),
        "organization_id": str(row.organization_id),
        "office_id": str(row.office_id),
        "recipient_id": str(row.recipient),
        "channel": row.channel,
        "template": "shift_digest_available" if row.kind == "digest" else "urgent_case",
    }
    reader, writer = await asyncio.open_unix_connection(SOCKET, limit=128)
    try:
        writer.write(json.dumps(event).encode("ascii") + b"\n")
        await writer.drain()
        response = await reader.readline()
        return "sent" if response == f"sent {row.id}\n".encode("ascii") else "retry"
    except ValueError:
        return "retry"
    finally:
        writer.close()


async def process_one(db, *, push=send_push, external=forward_local):
    row = await db.scalar(
        select(Delivery)
        .where(Delivery.state == "queued", Delivery.due <= func.now())
        .order_by(Delivery.urgent.desc(), Delivery.due, Delivery.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if not row:
        return False
    if row.created_at < datetime.now(UTC) - timedelta(days=1) or not await allowed(db, row):
        row.state, row.reason = "cancelled", "expired_or_revoked"
        return True
    # A provider call is never made from an HTTP endpoint.
    adapter = push if row.channel == "push" else external
    try:
        async with asyncio.timeout(6):
            result = await adapter(db, row) if adapter else "blocked"
    except (TimeoutError, OSError, httpx.HTTPError):
        result = "retry"
    row.attempts += 1
    if result == "sent":
        row.state, row.reason = "sent", None
        return True
    if result == "blocked":
        row.state, row.reason = "blocked", "not_configured"
    elif result in ("invalid", "no_device"):
        row.state, row.reason = "failed", "no_device"
    elif row.attempts >= 3:
        row.state, row.reason = "failed", "provider"
    else:
        row.due = datetime.now(UTC) + timedelta(seconds=30 * row.attempts)
        row.reason = "retrying"
        return True
    if row.channel == "push" and row.rule_version is None and row.urgent:
        await lock_rule(db, row.office_id, "deputy")
        deputy = await db.get(Channel, (row.office_id, "deputy"), populate_existing=True)
        if deputy and deputy.enabled and deputy.organization_id == row.organization_id:
            for uid in deputy.recipients:
                if UUID(uid) != row.recipient:
                    await enqueue_operational_notice(
                        db,
                        row.organization_id,
                        row.office_id,
                        "case",
                        row.resource_id,
                        UUID(uid),
                        occurrence=row.occurrence,
                        urgent=True,
                        deputy_version=deputy.version,
                        service=await db.scalar(
                            select(OperationCase.service_line).where(
                                OperationCase.id == row.resource_id
                            )
                        ),
                    )
    return True


async def run_operations():
    from app.phase6.operations_cases import escalate_due
    from app.phase6.shift_digest import generate_shift_digests

    ok = True
    for job, count in ((escalate_due, 1), (generate_shift_digests, 1), (process_one, 30)):
        try:
            async with asyncio.timeout(15):
                for _ in range(count):
                    async with AsyncSessionLocal.begin() as db:
                        if not await job(db):
                            break
        except Exception:  # noqa: BLE001 - isolate each lane, report degraded health without payloads
            ok = False
    return ok
