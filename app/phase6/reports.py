import csv
import io
from datetime import date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from app.core.exceptions import ValidationError
from app.phase6 import services

JAKARTA = ZoneInfo("Asia/Jakarta")
MAX_REPORT_RANGE_DAYS = 92
CSV_METRIC_COLUMNS = [
    "total",
    "present",
    "late",
    "pending_review",
    "rejected",
    "approved",
    "early_departures",
    "overtime_entries",
    "work_minutes",
    "overtime_minutes",
    "late_minutes_total",
    "average_late_minutes",
    "total_present",
]


def resolve_date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = datetime.now(JAKARTA).date()
    end = date_to or today
    start = date_from or end.replace(day=1)
    if end > today:
        raise ValidationError("Tanggal akhir laporan tidak boleh melebihi hari ini")
    if start > end:
        raise ValidationError("Tanggal mulai laporan tidak boleh melebihi tanggal akhir")
    if (end - start).days >= MAX_REPORT_RANGE_DAYS:
        raise ValidationError("Rentang laporan maksimal 92 hari")
    return start, end


def safe_label(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def attendance_csv(payload: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    columns = (["total", "total_present", "present", "late", "pending_review"]
               if payload.get("aggregate_only") else CSV_METRIC_COLUMNS)
    writer.writerow(["Pengelompokan", "Kunci", "Label", *columns])
    for row in payload["rows"]:
        metrics = row["metrics"]
        writer.writerow([
            payload["group_by"],
            row["key"],
            safe_label(row["label"]),
            *(metrics.get(column, 0) for column in columns),
        ])
    # BOM keeps Indonesian labels readable when opened directly in spreadsheet apps.
    return "\ufeff" + buffer.getvalue()


async def attendance_report(
    db,
    ctx,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    group_by: str = "day",
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    department_id: UUID | None = None,
    employee_id: UUID | None = None,
    attendance_status: str | None = None,
    approval_status: str | None = None,
    include_detail: bool = False,
) -> dict[str, Any]:
    start, end = resolve_date_range(date_from, date_to)
    return await services.report_payload(
        db,
        ctx,
        date_from=start,
        date_to=end,
        group_by=group_by,
        organization_id=organization_id,
        office_id=office_id,
        department_id=department_id,
        employee_id=employee_id,
        attendance_status=attendance_status,
        approval_status=approval_status,
        include_detail=include_detail,
    )
