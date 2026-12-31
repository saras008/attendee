"""Read-only, employee-scoped projection. Never issue a biometric session on a dashboard read."""
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.attendance.repositories import get_open_record, get_record_for_workday, resolve_check_in_assignment
from app.attendance.services.attendance_engine import policy_window
from app.attendance.services.calculator import _sum_breaks
from app.attendance.services.calendar import non_work_reason
from app.attendance.services.policy import decision_policy
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import require_enabled, scoped_settings
from app.driver.trips import options, summarize
from app.models.entities import DriverTrip, AttendanceBreak, DriverLicense, Office


def schedule(office, start, end):
    zone = ZoneInfo(office.timezone)
    return dict(scheduled_start=start.astimezone(zone) if start else None,
                scheduled_end=end.astimezone(zone) if end else None)


async def dashboard(db, ctx, now=None):
    employee = await require_self_employee(db, ctx)
    if (employee.organization_id != ctx.organization_id or employee.user_id != ctx.user.id
            or ctx.is_client_viewer or employee.service_line != "driver"):
        raise ForbiddenError("Dashboard hanya untuk pengemudi aktif.")
    org = await require_enabled(db, ctx.organization_id)
    now = now or utcnow()
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    expiry = await db.scalar(select(DriverLicense.expires_on).where(
        DriverLicense.organization_id == org.id, DriverLicense.employee_id == employee.id,
    ))
    extra = {} if org.driver_outsourcing else await options(db, org, employee, today)
    result = dict(outsourcing=org.driver_outsourcing, as_of=now, workday=today, status="not_started", action=None, break_action=None,
                  office=None, check_in=None, check_out=None, attendance_id=None, break_id=None,
                  break_minutes=0, work_minutes=0, elapsed_minutes=0, location_mode=None,
                  license_days=(expiry - today).days if expiry else None, reason=None,
                  trips_available=not org.driver_outsourcing, **summarize([], now, 0), **extra)
    if org.driver_outsourcing:
        result["renewal_pending"] = bool(await db.scalar(select(DriverLicense.employee_id).where(
            DriverLicense.organization_id == org.id, DriverLicense.employee_id == employee.id,
            DriverLicense.renewal.is_not(None))))
        from datetime import timedelta
        from app.models.entities import RosterAssignment as Duty
        duties = await db.execute(select(Duty, Office).join(Office, Office.id == Duty.office_id).where(
            Duty.organization_id == org.id, Office.organization_id == org.id, Duty.employee_id == employee.id,
            Duty.duty_date.between(today, today + timedelta(days=6)), Duty.service_line == "driver",
            Duty.status == "assigned").order_by(Duty.planned_start))
        result["roster"] = [dict(day=d.duty_date, site=o.name, **schedule(o, d.planned_start, d.planned_end))
                            for d, o in duties]
    record = await get_open_record(db, org.id, employee.id, on_date=today)
    if record:
        office = await db.get(Office, record.office_id)
        if not office or office.organization_id != org.id:
            raise ForbiddenError("Lokasi tidak tersedia.")
        day = record.attendance_date
    else:
        try:
            site, duty = await resolve_check_in_assignment(db, ctx, employee.id, today, now)
            office = await db.get(Office, site)
            day = duty.duty_date if duty else now.astimezone(ZoneInfo(office.timezone)).date()
            record = await get_record_for_workday(db, org.id, employee.id, day, duty.id if duty else None)
            if not record or not record.actual_check_in or record.attendance_status == "rejected":
                policy = await decision_policy(db, employee, office, day, now, duty=duty)
                rules = policy.values
                window = await policy_window(db, employee, office, day, now, duty, None, rules)
                reason = await non_work_reason(db, organization_id=org.id, employee_id=employee.id, workday=day)
                if reason == "approved_leave" or not window.is_working_day:
                    raise ConflictError("Hari ini tidak ada tugas aktif atau Anda sedang cuti.")
                result.update(schedule(office, window.scheduled_start or window.window_start,
                                       window.scheduled_end or window.window_end))
                settings = scoped_settings(org.driver_settings, office.id, employee.position_id)
                result.update(spontaneous=settings.get("spontaneous", True), temporary=settings.get("temporary", False))
                return dict(result, holiday=bool(rules.get("driver_holiday")), action="check_in", office=office.name, workday=day,
                            location_mode=(rules.get("driver_location") or {}).get("mode"),
                            work_mode=rules.get("driver_work_mode"), automatic_assignment=bool(rules.get("driver_auto_assignment")))
        except (ConflictError, ValidationError) as exc:
            return dict(result, status="blocked", reason=exc.detail)

    rules = record.policy_snapshot or {}
    zone = ZoneInfo(office.timezone)
    end = record.actual_check_out or now
    elapsed = max(0, int((end - record.actual_check_in).total_seconds() // 60))
    pauses = list(await db.scalars(select(AttendanceBreak).where(
        AttendanceBreak.organization_id == org.id, AttendanceBreak.employee_id == employee.id,
        AttendanceBreak.attendance_record_id == record.id, AttendanceBreak.status.in_(("open", "closed")),
    )))
    active = next((p for p in pauses if p.status == "open"), None)
    manual = rules.get("driver_break_mode", "manual") == "manual"
    minutes = _sum_breaks([(p.started_at, p.ended_at or end) for p in pauses], rules)
    if record.actual_check_out:
        minutes = record.applied_break_minutes or 0
        result.update(status="completed", check_out=end.astimezone(zone))
    elif record.check_out_status == "pending_review" or record.check_in_status == "pending_review":
        result.update(status="pending_review")
    elif active:
        result.update(status="break", break_id=active.id, break_action="end")
    else:
        result.update(status="standby", action="check_out")
        if manual and (not pauses or rules.get("allow_multiple_breaks")):
            result["break_action"] = "start"
        if not manual:
            minutes = min(elapsed, (rules.get("work_window") or {}).get("break_minutes") or
                          rules.get("driver_break_minutes", 0))
    settings = scoped_settings(org.driver_settings, office.id, employee.position_id)
    result.update(spontaneous=settings.get("spontaneous", True), temporary=settings.get("temporary", False),
                  offline_allowed=bool(settings.get("offline") and rules.get("allow_offline_submission")))
    result.update(schedule(office, record.scheduled_check_in, record.scheduled_check_out))
    result["breaks"] = [
        dict(start=p.started_at.astimezone(zone), end=p.ended_at.astimezone(zone) if p.ended_at else None)
        for p in sorted(pauses, key=lambda item: item.started_at)
    ]
    result.update(attendance_id=record.id, workday=day, office=office.name,
                work_mode=rules.get("driver_work_mode"), location_mode=(rules.get("driver_location") or {}).get("mode"),
                break_mode="manual" if manual else "automatic", automatic_assignment=bool(rules.get("driver_auto_assignment")),
                check_in=record.actual_check_in.astimezone(zone), elapsed_minutes=elapsed,
                break_minutes=minutes, work_minutes=record.actual_work_minutes if record.actual_check_out
                and record.actual_work_minutes is not None else max(0, elapsed - minutes))

    if org.driver_outsourcing:
        from app.driver.outsourcing import running, durations
        data = record.driver_activities or {}
        result.update(activity_version=data.get("version", 0), travel=data.get("travel", False),
                      activity_enabled=bool(rules.get("driver_activity")), spontaneous=False, temporary=False)
        from app.driver.outsourcing import eligible
        license = await db.scalar(select(DriverLicense).where(
            DriverLicense.organization_id == org.id, DriverLicense.employee_id == employee.id))
        result["eligible"] = eligible(license, rules.get("driver_terms"), today)
        if not result["eligible"] and not record.actual_check_out:
            result.update(reason="SIM belum memenuhi syarat. Hubungi HR sebelum bertugas.")
        if rules.get("driver_activity"):
            result.update(durations(record, now, result["work_minutes"]))
            if result["status"] == "standby":
                if running(record):
                    result.update(status="working", activity_action="finish", break_action=None)
                elif result["eligible"]:
                    result.update(activity_action="start")
        return result
    trips = await db.scalars(select(DriverTrip).where(DriverTrip.attendance_id == record.id,
        DriverTrip.employee_id == employee.id, DriverTrip.organization_id == org.id).order_by(DriverTrip.started_at))
    result.update(summarize(list(trips), now, result["work_minutes"]))
    return result
