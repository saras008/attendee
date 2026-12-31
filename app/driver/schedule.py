"""Daily shift cells are only authoritative in published weeks."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select

from app.core.exceptions import ConflictError
from app.models.entities import EmployeeDailyShift as Daily, Office, Shift, ShiftScheduleWeek as Week


def published(org, start, end):
    return (select(Daily, Shift, Office.timezone)
        .join(Shift, Daily.includes_shift(Shift.id))
        .join(Office, Office.id==Shift.office_id)
        .join(Week, (Week.organization_id==org) & (Week.office_id==Shift.office_id)
            & (Week.week_start==cast(func.date_trunc("week", Daily.work_date), Date)))
        .where(Daily.organization_id==org,Shift.organization_id==org,
            Office.organization_id==org, Week.status=="published", Daily.work_date.between(start,end)))


def shift_bounds(day, shift, timezone_name):
    zone = ZoneInfo(timezone_name)
    start = datetime.combine(day, shift.start_time, zone)
    end = datetime.combine(day, shift.end_time, zone)
    if shift.crosses_midnight or end <= start:
        end += timedelta(days=1)
    return start, end


async def require_daily_availability(db, org_id, employee_id, start, end):
    # Check adjacent local dates as well, including overnight shifts at other sites.
    rows = await db.execute(
        select(Daily.work_date, Shift, Office.timezone)
        .join(Shift, Daily.includes_shift(Shift.id))
        .join(Office, Office.id == Shift.office_id)
        .where(
            Daily.organization_id == org_id,
            Daily.employee_id == employee_id,
            Shift.organization_id == org_id,
            Office.organization_id == org_id,
            Daily.work_date.between(start.date() - timedelta(days=2), end.date() + timedelta(days=1)),
        )
    )
    for day, shift, zone in rows:
        other_start, other_end = shift_bounds(day, shift, zone)
        if other_start < end and other_end > start:
            raise ConflictError("Jadwal harian atau jeda antarshift pengganti bertentangan dengan BKO.")
