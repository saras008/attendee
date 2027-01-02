"""Deduplicated five-minute emergency and late handover alarms."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.device_sessions import eligible_users
from app.models.entities import (
    CommandNotification,
    PolicyNotice,
    Role,
    SosEvent,
    User,
    UserRole,
)
from app.models.entities import RosterAssignment as Duty
from app.models.entities import RosterHandover as Handover
from app.models.entities import RosterPost as Post
from app.models.security_journal import SecurityEntry as Entry


async def page(db, event, escalated=False):
    # Keep all locations and identities behind authenticated dashboard access.
    roles = (
        ("office_admin", "bujp_admin", "korlap")
        if escalated
        else ("office_admin", "bujp_admin", "korlap", "squad_leader")
    )
    site = (
        (UserRole.office_id == event.office_id) & Role.name.in_(roles) if event.office_id else False
    )
    users = (
        eligible_users()
        .select_from(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            User.organization_id == event.organization_id,
            UserRole.organization_id == event.organization_id,
            or_(site, (Role.name == "hr_admin") & UserRole.office_id.is_(None)),
        )
        .with_only_columns(User.id)
        .distinct()
    )
    ids = list(await db.scalars(users))
    if ids:
        await db.execute(
            insert(PolicyNotice)
            .values(
                [
                    {
                        "organization_id": event.organization_id,
                        "user_id": uid,
                        "event": f"sos:{event.id}" + (":escalated" if escalated else ""),
                        "message": "Darurat aktif. Periksa pusat komando segera.",
                        "email_pending": False,
                        "push_pending": True,
                    }
                    for uid in ids
                ]
            )
            .on_conflict_do_nothing(constraint="uq_policy_notice")
        )


async def alarm(db, source, kind, details, actor_id=None):
    created = await db.scalar(
        insert(Entry)
        .values(
            office_id=source.office_id,
            organization_id=source.organization_id,
            kind=kind,
            subject=source.id,
            version=1,
            details=details,
            actor_id=actor_id,
        )
        .on_conflict_do_nothing(constraint="uq_security_version")
        .returning(Entry.id)
    )
    if not created:
        return False
    if kind == "escalation":
        await page(db, source, True)
    db.add(
        CommandNotification(
            organization_id=source.organization_id,
            office_id=source.office_id,
            notification_type=kind,
            priority="critical",
            title="Eskalasi SOS" if kind == "escalation" else "Serah terima terlambat",
            body="Periksa pusat komando segera.",
            resource_type="sos_event" if kind == "escalation" else "roster_assignment",
            resource_id=source.id,
            payload={},
        )
    )
    return True


async def escalate(db, now=None):
    now = now or datetime.now(UTC)
    emitted = 0
    events = await db.scalars(
        select(SosEvent)
        .where(
            SosEvent.office_id.is_not(None),
            SosEvent.status == "open",
            SosEvent.server_received_at <= now - timedelta(minutes=5),
            ~select(Entry.id)
            .where(Entry.kind == "escalation", Entry.subject == SosEvent.id)
            .exists(),
        )
        .order_by(SosEvent.server_received_at)
        .limit(30)
    )
    for event in events:
        emitted += await alarm(
            db, event, "escalation", {"reason": "Belum ada respons setelah lima menit"}
        )
    gaps = await db.execute(
        select(Duty, Post.name)
        .join(
            Post,
            and_(
                Post.id == Duty.post_id,
                Post.organization_id == Duty.organization_id,
                Post.office_id == Duty.office_id,
            ),
        )
        .where(
            Post.require_handover_for_checkout,
            Duty.service_line == "security",
            Duty.status.in_(("checked_in", "checked_out", "completed")),
            Duty.planned_end <= now,
            Duty.planned_end > now - timedelta(days=1),
            ~select(Handover.id)
            .where(
                Handover.outgoing_assignment_id == Duty.id,
                Handover.status.in_(("completed", "overridden")),
            )
            .exists(),
            ~select(Entry.id).where(Entry.kind == "gap", Entry.subject == Duty.id).exists(),
        )
        .order_by(Duty.planned_end)
        .limit(30)
    )
    for duty, name in gaps:
        emitted += await alarm(
            db, duty, "gap", {"post_name": name, "end": duty.planned_end.isoformat()}
        )
    return emitted
