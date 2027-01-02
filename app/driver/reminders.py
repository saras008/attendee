"""Queue private license expiry reminders through the existing transactional inbox."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.driver.scope import for_organization
from app.models.entities import DriverLicense, Employee, PolicyNotice, Role, User, UserRole


async def queue_expiry(db, org, now):
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    deadlines = [today + timedelta(days=days) for days in (30, 14, 7, 0, -1)]
    expiring = (await db.execute(
        select(DriverLicense.employee_id, DriverLicense.expires_on, Employee.user_id)
        .join(Employee, Employee.id == DriverLicense.employee_id)
        .where(DriverLicense.organization_id == org.id, DriverLicense.expires_on.in_(deadlines),
               Employee.organization_id == org.id, Employee.service_line == "driver",
               Employee.deleted_at.is_(None), Employee.status == "active",
               Employee.employment_status == "active")
    )).all()
    if not expiring:
        return
    admins = set(await db.scalars(
        select(User.id).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id)
        .where(User.organization_id == org.id, User.is_active, Role.name == "hr_admin",
               UserRole.organization_id == org.id, UserRole.office_id.is_(None))
    ))
    for employee_id, expires_on, user_id in expiring:
        days = (expires_on - today).days
        for recipient in admins | ({user_id} if user_id else set()):
            message = (f"SIM Anda akan kedaluwarsa dalam {days} hari. Hubungi HR untuk memperbaruinya."
                       if recipient == user_id else
                       f"Ada SIM yang akan kedaluwarsa dalam {days} hari. Periksa Administrasi Driver.")
            if days <= 0:
                message = ("Masa berlaku SIM berakhir hari ini." if days == 0 else "SIM sudah kedaluwarsa.") + " Periksa Administrasi Driver."
            await db.execute(insert(PolicyNotice).values(
                organization_id=org.id, user_id=recipient,
                event=f"driver-license:{employee_id}:{expires_on}:{days}",
                message=message, email_pending=False, push_pending=True,
            ).on_conflict_do_nothing(constraint="uq_policy_notice"))


async def notify_trip(db, trip, event, message, *, to_driver=False, scope=None):
    person = await db.get(Employee, trip.employee_id)
    if not person or person.organization_id != trip.organization_id:
        return
    if to_driver:
        recipients = {person.user_id} if person.user_id else set()
    else:
        scope = scope or await for_organization(db, trip.organization_id)
        recipients, _ = scope.recipients(trip.office_id, trip.employee_id)
    for recipient in recipients:
        await db.execute(insert(PolicyNotice).values(
            organization_id=trip.organization_id, user_id=recipient, event=f"trip:{trip.id}:{event}",
            message=message, email_pending=False, push_pending=True,
        ).on_conflict_do_nothing(constraint="uq_policy_notice"))


async def warn_expired_license(db, trip, org, now, scope=None):
    # Use the same local date as eligibility at departure.
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    expired = await db.scalar(select(DriverLicense.expires_on).where(
        DriverLicense.organization_id == org.id, DriverLicense.employee_id == trip.employee_id,
        DriverLicense.expires_on < today))
    if expired:
        message = "SIM kedaluwarsa saat perjalanan. Selesaikan perjalanan dengan aman dan hubungi HR."
        await notify_trip(db, trip, "license-expired", message, to_driver=True)
        await notify_trip(db, trip, "license-expired", "SIM pengemudi kedaluwarsa saat perjalanan.", scope=scope)


async def queue_trip_alerts(db, org, now):
    from app.models.entities import DriverTrip, Office

    rows = await db.execute(select(DriverTrip, Office.timezone).join(Office, Office.id == DriverTrip.office_id)
        .where(DriverTrip.organization_id == org.id, Office.organization_id == org.id,
               DriverTrip.ended_at.is_(None)).with_for_update(of=DriverTrip, skip_locked=True))
    scope = None
    for trip, timezone in rows:
        await warn_expired_license(db, trip, org, now, scope)
        duration = (now - trip.started_at).total_seconds() / 60
        if trip.route.get("estimate_minutes") and duration > trip.route["estimate_minutes"]:
            await notify_trip(db, trip, "estimate", "Estimasi perjalanan Anda telah terlewati.", to_driver=True)
        zone = ZoneInfo(timezone)
        alerts = []
        if duration > trip.route["trip_minutes"]:
            alerts.append("duration")
        if now.astimezone(zone).date() > trip.started_at.astimezone(zone).date():
            alerts.append("overnight")
        for alert in alerts:
            if alert not in trip.flags:
                trip.flags = [*trip.flags, alert]
                scope = scope or await for_organization(db, org.id)
                await notify_trip(db, trip, alert, "Perjalanan Driver masih aktif dan perlu diperiksa.", scope=scope)
                if alert == "duration":
                    await notify_trip(db, trip, alert, "Perjalanan Anda melewati batas durasi.", to_driver=True)


async def consecutive_duties(db, org, rows):
    """Use work dates so a night shift counts once even after midnight."""
    from collections import defaultdict

    from app.models.entities import AttendanceRecord as Record

    checks = {}
    for row, _ in rows:
        rules = row.policy_snapshot or {}
        days = rules.get("driver_consecutive_days")
        if (rules.get("driver_outsourcing") and row.attendance_date and days
                and row.attendance_status not in {"rejected", "cancelled"}):
            checks[row.id] = (row.employee_id, row.attendance_date, days)
    if not checks:
        return set()
    worked = defaultdict(set)
    history = await db.execute(
        select(Record.employee_id, Record.attendance_date).where(
            Record.organization_id == org.id,
            Record.employee_id.in_({person for person, _, _ in checks.values()}),
            Record.attendance_date.between(
                min(day - timedelta(days=n - 1) for _, day, n in checks.values()),
                max(day for _, day, _ in checks.values()),
            ),
            Record.service_line_at_entry == "driver",
            Record.check_in_status == "accepted",
            Record.actual_check_in.is_not(None),
            Record.attendance_status.not_in(("rejected", "cancelled")),
        )
    )
    for person, day in history:
        worked[person].add(day)
    return {
        key for key, (person, day, n) in checks.items()
        if all(day - timedelta(days=i) in worked[person] for i in range(n))
    }


async def queue_open_duties(db, org, now):
    from app.models.entities import AttendanceRecord as Record, DriverPermit

    rows = await db.execute(select(Record, Employee.user_id).join(Employee, Employee.id == Record.employee_id)
        .where(Record.organization_id == org.id, Employee.organization_id == org.id,
               Record.service_line_at_entry == "driver", Record.actual_check_in.is_not(None),
               Record.actual_check_out.is_(None), Record.check_in_status == "accepted", Employee.user_id.is_not(None)))
    rows = rows.all()
    consecutive = await consecutive_duties(db, org, rows)
    scope = None
    for record, user in rows:
        if record.id in consecutive:
            scope = scope or await for_organization(db, org.id)
            recipients, _ = scope.recipients(record.office_id, record.employee_id)
            for recipient in recipients | {user}:
                await db.execute(insert(PolicyNotice).values(
                    organization_id=org.id, user_id=recipient,
                    event=f"driver-days:{record.employee_id}:{record.attendance_date}",
                    message="Batas peringatan hari kerja beruntun tercapai. Tinjau jadwal istirahat.",
                    email_pending=False, push_pending=True,
                ).on_conflict_do_nothing(constraint="uq_policy_notice"))
        rules = record.policy_snapshot or {}
        if rules.get("driver_outsourcing") and now >= record.actual_check_in + timedelta(minutes=rules["driver_max_minutes"]):
            scope = scope or await for_organization(db, org.id)
            for recipient in scope.recipients(record.office_id, record.employee_id)[0] | {user}:
                await db.execute(insert(PolicyNotice).values(
                    organization_id=org.id, user_id=recipient, event=f"driver-duration:{record.id}",
                    message="Durasi tugas Driver melewati batas peringatan. Periksa kebutuhan istirahat.",
                    email_pending=False, push_pending=True).on_conflict_do_nothing(constraint="uq_policy_notice"))
        limit = record.scheduled_check_out or record.actual_check_in + timedelta(
            minutes=(record.policy_snapshot or {}).get("driver_normal_minutes", 480))
        if now >= limit:
            await db.execute(insert(PolicyNotice).values(
                organization_id=org.id, user_id=user, event=f"driver-checkout:{record.id}",
                message="Periode kerja Driver masih terbuka. Periksa absen pulang setelah tugas selesai.",
                email_pending=False, push_pending=True,
            ).on_conflict_do_nothing(constraint="uq_policy_notice"))
    pending = await db.scalars(select(DriverPermit).where(DriverPermit.organization_id == org.id,
        DriverPermit.state.in_(("driving", "waiting"))))
    scope = None
    from uuid import UUID
    from datetime import datetime
    from types import SimpleNamespace
    for permit in pending:
        started = datetime.fromisoformat(permit.events[0]["at"])
        scope = scope or await for_organization(db, org.id)
        trip = SimpleNamespace(id=permit.id, employee_id=permit.employee_id,
                               organization_id=org.id, office_id=UUID(permit.terms["office"]))
        await warn_expired_license(db, trip, org, now, scope)
        if now-started >= timedelta(minutes=min(permit.terms["minutes"], permit.terms["route"]["trip_minutes"])):
            for owner in (True, False):
                await notify_trip(db, trip, "sync-delay", "Perjalanan luring belum selesai disinkronkan.",
                                  to_driver=owner, scope=scope)


async def contract_expiry(db, org, now):
    from app.site_clients.lifecycle import queue_renewals

    await queue_renewals(db, now, driver_org=org.id)
