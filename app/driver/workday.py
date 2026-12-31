"""Driver shift terms are resolved by the server and frozen at check-in."""
from dataclasses import replace

from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.driver.schedule import shift_bounds
from app.models.entities import AttendanceBreak, DriverPermit, DriverTrip, EmployeeDailyShift, Shift


async def driver_window(db, employee, office, window, rules, duty):
    if not rules.get("driver_location"):
        return window
    if rules.get("driver_outsourcing"):
        from app.models.entities import CompanyHoliday, LeaveAbsence
        if await db.scalar(select(LeaveAbsence.id).where(LeaveAbsence.organization_id == employee.organization_id,
                LeaveAbsence.employee_id == employee.id, LeaveAbsence.status == "approved",
                LeaveAbsence.start_date <= window.workday, LeaveAbsence.end_date >= window.workday).limit(1)):
            raise ConflictError("Cuti atau izin telah disetujui untuk hari ini.")
        if await db.scalar(select(CompanyHoliday.id).where(CompanyHoliday.organization_id == employee.organization_id,
                CompanyHoliday.status == "active", CompanyHoliday.holiday_date == window.workday).limit(1)):
            rules["driver_holiday"] = True
    if not duty:
        cell = await db.scalar(select(EmployeeDailyShift).where(
            EmployeeDailyShift.organization_id == employee.organization_id,
            EmployeeDailyShift.employee_id == employee.id,
            EmployeeDailyShift.work_date == window.workday,
        ))
        if rules.get("driver_outsourcing") and (rules.get("driver_holiday") or
                (cell and not cell.shift_id) or (not cell and window.non_work_reason == "rest_day")):
            rules.update(driver_holiday=True, driver_auto_assignment=True)
            return replace(window, kind="flexible", is_working_day=True, non_work_reason=None,
                           scheduled_start=None, scheduled_end=None, window_start=None, window_end=None,
                           core_start=None, core_end=None, shift_id=None, required_minutes=0)
        if cell:
            if not cell.shift_id:
                raise ConflictError("Hari ini libur sesuai jadwal.")
            shift = await db.get(Shift, cell.shift_id)
            if not shift or shift.office_id != office.id or shift.organization_id != employee.organization_id:
                raise ConflictError("Shift tidak sesuai dengan lokasi operasional.")
            start, end = shift_bounds(window.workday, shift, office.timezone)
            window = replace(window, kind="fixed", shift_id=shift.id, timezone=office.timezone,
                             scheduled_start=start, scheduled_end=end, is_working_day=True,
                             core_start=None, core_end=None, window_start=None, window_end=None,
                             non_work_reason=None, break_minutes=shift.break_duration_minutes or 0,
                             required_minutes=0, grace_minutes=shift.grace_period_minutes)
    if window.non_work_reason in {"no_schedule_assignment", "unassigned_shift"}:
        if not rules.get("driver_unscheduled"):
            raise ConflictError("Belum ada jadwal. Hubungi supervisor untuk penugasan Driver.")
        rules["driver_auto_assignment"] = True
        window = replace(window, kind="flexible", is_working_day=True, timezone=office.timezone,
                         non_work_reason=None, required_minutes=rules["driver_normal_minutes"])
    elif rules.get("driver_work_mode") in {"order", "flexible"}:
        window = replace(window, required_minutes=rules["driver_normal_minutes"])
    return window


async def require_no_trip(db, record):
    if await db.scalar(select(DriverPermit.id).where(DriverPermit.attendance_id == record.id,
            DriverPermit.state.in_(("driving", "waiting")))):
        raise ConflictError("Selesaikan dan sinkronkan perjalanan luring terlebih dahulu.")
    if await db.scalar(select(DriverTrip.id).where(DriverTrip.organization_id == record.organization_id,
            DriverTrip.employee_id == record.employee_id, DriverTrip.ended_at.is_(None))):
        raise ConflictError("Selesaikan perjalanan aktif terlebih dahulu.")


async def require_closed_break(db, record):
    if record and (record.policy_snapshot or {}).get("driver_location"):
        await require_no_trip(db, record)
        active = await db.scalar(select(AttendanceBreak.id).where(
            AttendanceBreak.attendance_record_id == record.id, AttendanceBreak.status == "open",
        ))
        if active:
            raise ConflictError("Akhiri istirahat sebelum absen pulang.")
