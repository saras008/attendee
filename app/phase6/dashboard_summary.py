import logging
from collections import Counter
from datetime import date, datetime, time, timedelta
from math import ceil
from urllib.parse import urlencode
from uuid import UUID

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import and_, case, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import record_service_filter
from app.core.exceptions import ForbiddenError, ValidationError
from app.core.timezones import local_date, local_zone, zone_name
from app.core.timezones import local_now as now_in_default_zone
from app.models.entities import (
    AttendanceEvent,
    AttendanceRecord,
    Employee,
    EmployeeOffice,
    LeaveRequest,
    Office,
    Organization,
)
from app.permissions.context import DIRECT_REPORT_REVIEW_ROLES, EMPLOYEE_READ_ROLES, TenantContext
from app.phase6.services import accessible_organization_ids, report_employee_ids
from app.phase6.summary_roster import (
    RosterSelection,
    counts,
    overdue,
    roster_coverage,
    roster_details,
)
from app.schedules.matrix_schemas import SchedulingPolicy

log = logging.getLogger(__name__)
BASE_KEYS = {"generated_at", "snapshot_date", "snapshot_timezone", "organizations", "sites",
             "sites_with_different_local_date", "is_historical"}
LIVE_KEYS = {"active_employees", "employment", "roster", "roster_rows", "roster_pages", "roster_details_allowed",
             "site_attendance", "running_shift", "kpis", "alerts", "unavailable_signals",
             "has_unfinished_shifts", "final_day"}
QUEUE_KEYS = {"leave_pending", "leave_queue", "recent_activity", "activity_pages", "alerts"}
TRENDS_KEYS = {"period_start", "previous_start", "attendance", "comparison"}
STATUS_KEYS = {1: "present", 2: "late", 3: "pending_review"}
SEVERITY_ORDER = {"kritis": 0, "tinggi": 1, "sedang": 2, "informasi": 3}
SITE_STATUS_LABELS = {
    "terpenuhi": "Terpenuhi",
    "perlu_perhatian": "Perlu perhatian",
    "kekurangan": "Kekurangan personel",
    "tanpa_shift_aktif": "Tanpa shift aktif",
}


def parse_sections(sections: str | None, section: str) -> set[str] | None:
    if sections is None:
        if section == "all":
            return None
        return {section}
    parts = {part.strip() for part in sections.split(",") if part.strip()}
    if not parts or "all" in parts:
        if parts - {"all"}:
            raise ValidationError("Bagian ringkasan tidak dikenali")
        return None
    if not parts <= {"live", "queue", "trends"}:
        raise ValidationError("Bagian ringkasan tidak dikenali")
    return parts


def attendance_counts() -> dict:
    return {**counts(), "late": 0}


def with_rate(coverage: dict) -> dict:
    return {
        **coverage,
        "rate": round(100 * coverage["present"] / coverage["scheduled"], 1) if coverage["scheduled"] else None,
    }


def comparison_for(rows, start) -> dict:
    current, previous = counts(), counts()
    for day, values in rows:
        target = current if day >= start else previous
        for key, value in values.items():
            target[key] += value
    current_rate = round(100 * current["present"] / current["scheduled"], 1) if current["scheduled"] else None
    previous_rate = round(100 * previous["present"] / previous["scheduled"], 1) if previous["scheduled"] else None
    delta = round(current_rate - previous_rate, 1) if current_rate is not None and previous_rate is not None else None
    return {
        "current": with_rate(current), "previous": with_rate(previous), "delta_points": delta,
    }


def site_run_stats(rows: list[dict], policy: dict, now: datetime) -> dict:
    """Hitung kebutuhan, terisi, dan kekurangan untuk shift berjalan di satu lokasi."""
    try:
        targets = SchedulingPolicy.model_validate(policy or {}).staffing_targets
    except PydanticValidationError as error:
        # Keep the scheduled-shift fallback for legacy/malformed policy rows,
        # but make the configuration defect visible to operators.
        log.warning("Ignoring invalid scheduling policy: %s", error)
        targets = []
    applicable = [
        target for target in targets
        if any(row["service_line"] == target.service_line and row["shift_id"] == target.shift_id for row in rows)
    ]
    if applicable:
        slots: list[tuple[str, UUID | None, UUID | None]] = []
        for target in applicable:
            slots.extend(
                (target.service_line, target.shift_id, target.destination_id)
                for _ in range(target.minimum_people)
            )
        # Replacement duties inherit a slot. Additional duties create one,
        # already included in len(rows) when there is no configured target.
        slots.extend(
            (row["service_line"], row["shift_id"], row["destination_id"])
            for row in rows if row.get("additional_bko")
        )
        used_employees: set[UUID] = set()
        used_slots: set[int] = set()
        present_rows = sorted(
            [row for row in rows if row["status"] == "present"],
            key=lambda item: (item["starts_at"], item["employee_id"]),
        )
        # Pass 1: isi slot tujuan-spesifik hanya dengan baris yang tujuannya cocok persis.
        for row in present_rows:
            if row["employee_id"] in used_employees:
                continue
            for index, (line, shift_id, destination) in enumerate(slots):
                if index in used_slots:
                    continue
                if (
                    line == row["service_line"]
                    and shift_id == row["shift_id"]
                    and destination is not None
                    and destination == row["destination_id"]
                ):
                    used_slots.add(index)
                    used_employees.add(row["employee_id"])
                    break
        # Pass 2: baris tersisa hanya boleh mengisi slot generik.
        for row in present_rows:
            if row["employee_id"] in used_employees:
                continue
            for index, (line, shift_id, destination) in enumerate(slots):
                if index in used_slots:
                    continue
                if line == row["service_line"] and shift_id == row["shift_id"] and destination is None:
                    used_slots.add(index)
                    used_employees.add(row["employee_id"])
                    break
        unfilled = {(line, shift) for index, (line, shift, _) in enumerate(slots) if index not in used_slots}
        oldest_shortfall = min((row["starts_at"] for row in rows
                                if (row["service_line"], row["shift_id"]) in unfilled), default=None)
        missing = Counter(line for index, (line, _, _) in enumerate(slots) if index not in used_slots)
        filled = len(used_slots)
        need = len(slots)
        basis = "staffing_target"
    else:
        vacant = [row for row in rows if row["status"] != "present"]
        oldest_shortfall = min((row["starts_at"] for row in vacant), default=None)
        missing = Counter(row["service_line"] for row in vacant)
        need = len(rows)
        filled = sum(1 for row in rows if row["status"] == "present")
        basis = "scheduled_shift"
    shortfall = max(0, need - filled)
    return {
        "need": need,
        "filled": filled,
        "shortfall": shortfall,
        "shortfall_by_service": dict(missing),
        "oldest_shortfall": oldest_shortfall,
        "oldest_overdue": min((r["starts_at"] + timedelta(minutes=r["grace_minutes"])
                               for r in rows if overdue(r, now)), default=None),
        "coverage_pct": round(100 * filled / need, 1) if need else None,
        "basis": basis,
        "on_leave": sum(1 for row in rows if row["status"] == "on_leave"),
        "pending_review": sum(1 for row in rows if row["status"] == "pending_review"),
        "not_checked_in": sum(1 for row in rows if row["status"] == "not_checked_in"),
        "not_checked_in_overdue": sum(
            1 for row in rows
            if overdue(row, now)
        ),
    }


def _queue_alerts(leave_pending, rejected_activity, snapshot, start, office_id, organization_id,
                  service_line, oldest_leave, oldest_rejection) -> list[dict]:
    alerts = []
    if leave_pending:
        alerts.append({
            "id": "leave-queue", "oldest_at": oldest_leave,
            "severity": "sedang",
            "title": f"{leave_pending} pengajuan cuti, izin, atau sakit menunggu persetujuan",
            "detail": None,
            "office_id": None,
            "href": "/leave",
            "target": None,
            "roster_status": None,
        })
    if rejected_activity > 0:
        alerts.append({
            "id": "rejected-activity", "oldest_at": oldest_rejection,
            "severity": "sedang",
            "title": f"{rejected_activity} aktivitas ditolak",
            "detail": "Periksa catatan absensi yang ditolak pada periode ini",
            "office_id": None,
            "href": "/attendance/live?" + urlencode({
                "date": snapshot.isoformat(), "date_from": start.isoformat(), "rejected_activity": "true",
                **({"office_id": str(office_id)} if office_id else {}),
                **({"organization_id": str(organization_id)} if organization_id else {}),
                **({"all_organizations": "true"} if not office_id and not organization_id else {}),
                **({"service_line": service_line} if service_line else {}),
            }),
            "target": None,
            "roster_status": None,
        })
    return alerts


def build_alerts(site_details: dict, running: dict, today: dict, roster: dict, queue_alerts: list,
                 snapshot: date, office_id: UUID | None,
                 organization_id: UUID | None, service_line: str | None) -> list[dict]:
    alerts: list[dict] = []
    for site_id, detail in site_details.items():
        if detail["shortfall"] > 0:
            shortfall_detail = f"{detail['filled']} dari {detail['need']} kebutuhan shift berjalan terisi"
            if detail["pending_review"] > 0:
                shortfall_detail += f" · {detail['pending_review']} menunggu tinjauan (belum terisi, bukan alpa)"
            alerts.append({
                "id": f"shortfall-{site_id}", "oldest_at": detail["oldest_shortfall"],
                "severity": "kritis",
                "title": f"{detail['shortfall']} kekurangan personel di {detail['name']}",
                "detail": shortfall_detail,
                "office_id": site_id,
                "href": None,
                "target": "shortfall",
                "shortfall_by_service": detail["shortfall_by_service"],
                "roster_status": None,
            })
    if running["not_checked_in_overdue"] > 0:
        alerts.append({
            "id": "not-checked-in",
            "oldest_at": min(d["oldest_overdue"] for d in site_details.values() if d["oldest_overdue"]),
            "severity": "tinggi",
            "title": f"{running['not_checked_in_overdue']} shift berjalan belum check-in melewati toleransi",
            "detail": "Lihat petugas, lokasi, dan jam mulai",
            "office_id": None,
            "href": None,
            "target": "roster",
            "roster_status": "not_checked_in_overdue",
        })
    if today["pending_review"] > 0:
        alerts.append({
            "id": "pending-review", "oldest_at": today.get("oldest_pending"),
            "severity": "sedang",
            "title": f"{today['pending_review']} absensi menunggu tinjauan",
            "detail": "Perlu keputusan petugas berwenang sebelum dianggap final",
            "office_id": None,
            "href": "/attendance/live?" + urlencode({
                "date": snapshot.isoformat(), "status": "pending_review",
                **({"office_id": str(office_id)} if office_id else {}),
                **({"organization_id": str(organization_id)} if organization_id else {}),
                **({"all_organizations": "true"} if not office_id and not organization_id else {}),
                **({"service_line": service_line} if service_line else {}),
            }),
            "target": None,
            "roster_status": None,
        })
    alerts.extend(queue_alerts)
    if roster["not_started"] > 0:
        alerts.append({
            "id": "upcoming-shifts",
            "severity": "informasi",
            "title": f"{roster['not_started']} shift mendatang belum mulai",
            "detail": None,
            "office_id": None,
            "href": None,
            "target": "roster",
            "roster_status": "not_started",
        })
    return sorted(alerts, key=lambda item: (
        SEVERITY_ORDER[item["severity"]], item["oldest_at"].timestamp() if item.get("oldest_at") else float("inf"),
    ))[:20]


async def _load_office_scope(db, ctx, office_id, organization_id):
    offices_stmt = select(
        Office.id, Office.name, Office.organization_id, Office.timezone,
        Office.latitude, Office.longitude, Office.scheduling_policy,
    ).where(Office.deleted_at.is_(None))
    organizations = accessible_organization_ids(ctx)
    if organizations is not None:
        offices_stmt = offices_stmt.where(Office.organization_id.in_(organizations))
    if not ctx.organization_wide_reports:
        offices_stmt = offices_stmt.where(Office.id.in_(ctx.report_office_ids))
    offices = await db.execute(offices_stmt.order_by(Office.name, Office.id))
    office_meta = {
        row.id: {
            "id": row.id, "name": row.name, "organization_id": row.organization_id,
            "timezone": row.timezone, "latitude": row.latitude, "longitude": row.longitude,
            "scheduling_policy": row.scheduling_policy,
        }
        for row in offices
    }
    permitted_sites = [{"id": row["id"], "name": row["name"], "organization_id": row["organization_id"]} for row in office_meta.values()]
    org_query = select(Organization.id, Organization.name).where(Organization.deleted_at.is_(None))
    if organizations is not None:
        org_query = org_query.where(Organization.id.in_(organizations))
    if not ctx.organization_wide_reports:
        org_query = org_query.where(Organization.id.in_({site["organization_id"] for site in permitted_sites}))
    organization_options = [{"id": row.id, "name": row.name} for row in
                            await db.execute(org_query.order_by(Organization.name, Organization.id))]
    if organization_id and organization_id not in {row["id"] for row in organization_options}:
        raise ForbiddenError("Organization is outside your scope")
    all_sites = [site for site in permitted_sites if not organization_id or site["organization_id"] == organization_id]
    allowed_ids = {site["id"] for site in all_sites}
    if office_id is not None and office_id not in allowed_ids:
        raise ForbiddenError("Office is outside your scope")
    return office_meta, all_sites, allowed_ids, organization_options


def _employee_scopes(ctx, organization_id, service_line, office_id):
    employee_conditions = [Employee.id.in_(report_employee_ids(ctx))]
    if organization_id:
        employee_conditions.append(Employee.organization_id == organization_id)

    workforce_scope = select(Employee.id).where(*employee_conditions)
    employee_scope = workforce_scope
    if office_id is not None:
        employee_scope = select(EmployeeOffice.employee_id).where(
            EmployeeOffice.office_id == office_id, EmployeeOffice.employee_id.in_(employee_scope),
        )
    current = select(Employee.id).where(Employee.id.in_(employee_scope), Employee.service_line == service_line) if service_line else employee_scope
    return current, workforce_scope, employee_scope


async def _load_employment(db, employee_scope, need_live):
    if not need_live:
        return [], 0
    # Keep headcount and active status in the same scoped database snapshot.
    rows = await db.execute(
        select(
            Employee.employment_status,
            func.count(),
            func.count().filter(Employee.status == "active"),
        )
        .where(Employee.id.in_(employee_scope))
        .group_by(Employee.employment_status)
        .order_by(Employee.employment_status)
    )
    employment = []
    active_employees = 0
    for status, count, active in rows:
        employment.append((status, count))
        if status == "active":
            active_employees = active
    return employment, active_employees


async def _load_daily_attendance(db, employee_scope, site_ids, start, snapshot, daily, need_trends, need_live, service_line):
    if not (need_trends or need_live):
        return daily
    attendance_start = start if need_trends else snapshot
    valid_records = (
        record_service_filter(service_line),
        AttendanceRecord.employee_id.in_(employee_scope),
        AttendanceRecord.office_id.in_(site_ids),
        AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
        AttendanceRecord.actual_check_in.is_not(None),
    )
    rank = case(
        (AttendanceRecord.approval_status == "pending", 3),
        (AttendanceRecord.attendance_status == "present", 1),
        (AttendanceRecord.attendance_status == "late", 2),
        else_=3,
    )
    daily_status = select(
        AttendanceRecord.attendance_date.label("day"), func.min(rank).label("rank"),
        func.min(AttendanceRecord.actual_check_in).label("oldest"),
    ).where(
        *valid_records, AttendanceRecord.attendance_date.between(attendance_start, snapshot),
    ).group_by(AttendanceRecord.attendance_date, AttendanceRecord.employee_id, AttendanceRecord.roster_assignment_id).subquery()
    rows = (await db.execute(
        select(daily_status.c.day, daily_status.c.rank, func.count(), func.min(daily_status.c.oldest))
        .group_by(daily_status.c.day, daily_status.c.rank)
    )).all()
    for day, status_rank, count, oldest in rows:
        if day in daily:
            daily[day][STATUS_KEYS[status_rank]] = count
            if status_rank == 3:
                daily[day]["oldest_pending"] = oldest
    return daily


async def _load_leave_queue(db, ctx, employee_scope):
    leave_conditions = []
    if not ctx.is_auditor:
        if ctx.can_manage_organization(ctx.organization_id):
            leave_conditions.append(and_(
                LeaveRequest.supervisor_reviewed_at.is_not(None),
                LeaveRequest.supervisor_reviewed_by.is_distinct_from(ctx.user.id),
            ))
        if ctx.employee_id and ctx.roles & DIRECT_REPORT_REVIEW_ROLES:
            leave_conditions.append(and_(
                LeaveRequest.supervisor_reviewed_at.is_(None), Employee.manager_id == ctx.employee_id,
            ))
    if not leave_conditions:
        return None, []
    stage = case((LeaveRequest.supervisor_reviewed_at.is_(None), "supervisor"), else_="hr")
    queued_at = func.coalesce(LeaveRequest.supervisor_reviewed_at, LeaveRequest.created_at)
    queue = (await db.execute(
        select(LeaveRequest.id, Employee.full_name, LeaveRequest.leave_type,
               LeaveRequest.start_date, LeaveRequest.end_date,
               stage.label("stage"), queued_at.label("queued_at"),
               func.count().over().label("total"))
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .where(
            LeaveRequest.organization_id == ctx.organization_id,
            LeaveRequest.employee_id.in_(employee_scope),
            LeaveRequest.employee_id.is_distinct_from(ctx.employee_id),
            LeaveRequest.status == "pending", or_(*leave_conditions),
        ).order_by(queued_at, LeaveRequest.id).limit(6)
    )).all()
    leave_queue = [{"id": item.id, "employee_name": item.full_name, "leave_type": item.leave_type,
                    "stage": item.stage, "queued_at": item.queued_at,
                    "start_date": item.start_date, "end_date": item.end_date} for item in queue]
    return queue[0].total if queue else 0, leave_queue


async def _load_recent_activity(db, employee_scope, site_ids, office_meta, start, end_exclusive, generated_at, activity_page, service_line):
    # Sites in a time zone share a single range even at DST transitions.
    sites_by_zone = {}
    for site_id in site_ids:
        if site_id in office_meta:
            zone = local_zone(office_meta[site_id]["timezone"])
            sites_by_zone.setdefault(zone, []).append(site_id)
    local_day_conditions = []
    for zone, zone_sites in sites_by_zone.items():
        window = and_(
            AttendanceRecord.office_id.in_(zone_sites),
            AttendanceEvent.event_timestamp >= datetime.combine(start, time.min, zone),
        )
        if end_exclusive is not None:
            window = and_(window, AttendanceEvent.event_timestamp < datetime.combine(end_exclusive, time.min, zone))
        local_day_conditions.append(window)
    events_stmt = (
        select(
            AttendanceEvent.id, AttendanceEvent.event_type, AttendanceEvent.event_timestamp,
            Employee.full_name, Office.name.label("office_name"), AttendanceRecord.attendance_status,
            AttendanceEvent.rejection_reason, AttendanceRecord.approval_status,
        )
        .join(AttendanceRecord, AttendanceRecord.id == AttendanceEvent.attendance_record_id)
        .join(Employee, Employee.id == AttendanceRecord.employee_id)
        .join(Office, Office.id == AttendanceRecord.office_id)
        .where(
            AttendanceEvent.organization_id == AttendanceRecord.organization_id,
            AttendanceEvent.employee_id == AttendanceRecord.employee_id,
            record_service_filter(service_line),
            AttendanceRecord.employee_id.in_(employee_scope),
            AttendanceRecord.office_id.in_(site_ids),
            or_(*local_day_conditions) if local_day_conditions else False,
            AttendanceEvent.event_timestamp <= generated_at,
        )
    )
    activity = events_stmt.subquery()
    rejected = activity.c.rejection_reason.is_not(None)
    counters = select(
        func.count().filter(rejected),
        func.min(activity.c.event_timestamp).filter(rejected),
        func.count(),
    ).select_from(activity)
    if activity_page is None:
        # Preserve the selective rejection predicate on the default first view.
        counters = counters.where(rejected)
    # Keep the aggregate row even for empty or out-of-range pages. Limit the
    # page before joining so the rejection count never expands the result.
    limit = 5 if activity_page is None else 20
    if activity_page is not None:
        events_stmt = events_stmt.offset((activity_page - 1) * limit)
    page = events_stmt.order_by(
        AttendanceEvent.event_timestamp.desc(), AttendanceEvent.id.desc(),
    ).limit(limit).subquery()
    totals = counters.subquery()
    rows = (await db.execute(
        select(totals, page).select_from(totals.outerjoin(page, true()))
        .order_by(page.c.event_timestamp.desc(), page.c.id.desc())
    )).all()
    rejected_activity, oldest_rejection, total_events = rows[0][:3]
    activity_pages = ceil(total_events / limit) if activity_page is not None else 0
    events = (row for row in rows if row.id is not None)
    recent_activity = [{
        "id": str(row.id), "event_type": row.event_type, "employee_name": row.full_name,
        "office_name": row.office_name,
        "status": ("rejected" if row.rejection_reason else
                   "pending_review" if row.approval_status == "pending" and row.attendance_status in ("present", "late")
                   else row.attendance_status),
        "occurred_at": row.event_timestamp.isoformat(),
    } for row in events]
    return recent_activity, activity_pages, rejected_activity, oldest_rejection


async def _load_snapshot_grouped(db, employee_scope, site_ids, snapshot, grouped, service_line):
    valid_records = (
        record_service_filter(service_line),
        AttendanceRecord.employee_id.in_(employee_scope),
        AttendanceRecord.office_id.in_(site_ids),
        AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
        AttendanceRecord.actual_check_in.is_not(None),
    )
    rank = case(
        (AttendanceRecord.approval_status == "pending", 3),
        (AttendanceRecord.attendance_status == "present", 1),
        (AttendanceRecord.attendance_status == "late", 2),
        else_=3,
    )
    site_status = select(
        AttendanceRecord.office_id.label("office"), func.min(rank).label("rank"),
    ).where(*valid_records, AttendanceRecord.attendance_date == snapshot).group_by(
        AttendanceRecord.office_id, AttendanceRecord.employee_id, AttendanceRecord.roster_assignment_id,
    ).subquery()
    site_rows = (await db.execute(
        select(site_status.c.office, site_status.c.rank, func.count())
        .group_by(site_status.c.office, site_status.c.rank)
    )).all()
    for site, status_rank, count in site_rows:
        if site in grouped:
            grouped[site][STATUS_KEYS[status_rank]] = count
    return grouped


def _site_status(stats, grouped_site, *, has_running_rows=False):
    if stats["need"] == 0 and not has_running_rows:
        return "tanpa_shift_aktif", SITE_STATUS_LABELS["tanpa_shift_aktif"]
    if stats["shortfall"] > 0:
        return "kekurangan", SITE_STATUS_LABELS["kekurangan"]
    if stats.get("pending_review") or stats.get("not_checked_in_overdue") or grouped_site["late"] > 0:
        return "perlu_perhatian", SITE_STATUS_LABELS["perlu_perhatian"]
    return "terpenuhi", SITE_STATUS_LABELS["terpenuhi"]


def _live_site_details(selected_sites, office_meta, running_by_site, grouped, generated_at):
    site_details = {}
    for site in selected_sites:
        site_id = site["id"]
        meta = office_meta[site_id]
        rows_here = running_by_site.get(site_id, [])
        stats = site_run_stats(rows_here, meta["scheduling_policy"], generated_at)
        status, status_label = _site_status(
            stats, grouped[site_id], has_running_rows=bool(rows_here),
        )
        site_details[site_id] = {
            **stats, "name": site["name"], "status": status, "status_label": status_label,
            "timezone": zone_name(meta["timezone"]),
            "local_date": local_date(generated_at, meta["timezone"]),
        }
    return site_details


def _historical_site_details(selected_sites, office_meta, site_coverage, grouped, snapshot, generated_at):
    site_details = {}
    for site in selected_sites:
        site_id = site["id"]
        meta = office_meta[site_id]
        scheduled_today = site_coverage[(site_id, snapshot)]["scheduled"]
        filled = grouped[site_id]["present"] + grouped[site_id]["late"]
        shortfall = max(0, scheduled_today - filled)
        stats = {
            "need": scheduled_today, "filled": filled, "shortfall": shortfall,
            "pending_review": grouped[site_id]["pending_review"],
            "not_checked_in_overdue": 0,
        }
        status, status_label = _site_status(stats, grouped[site_id])
        site_details[site_id] = {
            "need": scheduled_today, "filled": filled, "shortfall": shortfall,
            "coverage_pct": min(100, round(100 * filled / scheduled_today, 1)) if scheduled_today else None,
            "basis": "scheduled_shift", "on_leave": 0, "pending_review": grouped[site_id]["pending_review"],
            "not_checked_in": 0, "not_checked_in_overdue": 0,
            "name": site["name"], "status": status, "status_label": status_label,
            "timezone": zone_name(meta["timezone"]),
            "local_date": local_date(generated_at, meta["timezone"]),
        }
    return site_details


def _running_totals(site_details, tz_name, local_date_value):
    running = {
        "timezone": tz_name,
        "local_date": local_date_value,
        "need": sum(detail["need"] for detail in site_details.values()),
        "filled": sum(detail["filled"] for detail in site_details.values()),
        "shortfall": sum(detail["shortfall"] for detail in site_details.values()),
        "basis": "scheduled_shift",
        "target_sites": sum(1 for detail in site_details.values() if detail["basis"] == "staffing_target"),
        "fallback_sites": sum(1 for detail in site_details.values()
                              if detail["basis"] == "scheduled_shift" and detail["need"] > 0),
        "on_leave": sum(detail["on_leave"] for detail in site_details.values()),
        "pending_review": sum(detail["pending_review"] for detail in site_details.values()),
        "not_checked_in": sum(detail["not_checked_in"] for detail in site_details.values()),
        "not_checked_in_overdue": sum(detail["not_checked_in_overdue"] for detail in site_details.values()),
    }
    running["coverage_pct"] = min(100, round(100 * running["filled"] / running["need"], 1)) if running["need"] else None
    if running["target_sites"] and running["fallback_sites"]:
        running["basis"] = "mixed"
    elif running["target_sites"]:
        running["basis"] = "staffing_target"
    return running


def _live_kpis(today, running, roster, active_employees):
    attended = today["present"] + today["late"]
    return {
        "pemenuhan_shift_berjalan": running["coverage_pct"],
        "kekurangan_personel": running["shortfall"],
        "hadir_tercatat": attended,
        "belum_check_in": running["not_checked_in"],
        "belum_check_in_melewati_toleransi": running["not_checked_in_overdue"],
        "karyawan_aktif": active_employees or 0,
        "terjadwal_hari_ini": roster["scheduled"],
        "terlambat": today["late"],
        "izin_sakit_cuti": roster["on_leave"],
        "hadir_vs_aktif": round(100 * attended / active_employees, 1) if active_employees else None,
    }


def _final_day(today, roster):
    filled = today["present"] + today["late"]
    return {
        "scheduled": roster["scheduled"], "filled": filled,
        "shortfall": max(0, roster["scheduled"] - filled),
        "coverage_pct": min(100, round(100 * filled / roster["scheduled"], 1)) if roster["scheduled"] else None,
        "pending_review": today["pending_review"], "on_leave": roster["on_leave"], "absent": roster["absent"],
    }


def _section_payload(payload, requested, need_live, need_queue, need_trends):
    if requested is None:
        return payload
    allowed_keys = set(BASE_KEYS)
    if need_live:
        allowed_keys |= LIVE_KEYS
    if need_queue:
        allowed_keys |= QUEUE_KEYS
    if need_trends:
        allowed_keys |= TRENDS_KEYS
    return {key: value for key, value in payload.items() if key in allowed_keys}


async def summary(
    db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, days: int,
    organization_id: UUID | None = None, service_line: str | None = None,
    activity_page: int | None = None, target_date: date | None = None,
    section: str = "all", sections: str | None = None, roster_page: int | None = None,
    roster_status: RosterSelection = "scheduled",
) -> dict:
    ctx = ctx.for_report(organization_id)
    if not ctx.can_read_dashboard:
        raise ForbiddenError("Dashboard access required")

    requested = parse_sections(sections, section)
    need_live = requested is None or "live" in requested
    need_queue = requested is None or "queue" in requested
    need_trends = requested is None or "trends" in requested
    can_read_employee_names = bool(ctx.roles & EMPLOYEE_READ_ROLES)
    generated_at = now_in_default_zone()

    office_meta, all_sites, allowed_ids, organization_options = await _load_office_scope(
        db, ctx, office_id, organization_id,
    )
    tz_name = zone_name(office_meta[office_id]["timezone"] if office_id is not None else None)
    zone = local_zone(tz_name)
    local_now = generated_at.astimezone(zone)
    snapshot = target_date or local_now.date()
    if snapshot > local_now.date() or snapshot < local_now.date() - timedelta(days=92):
        raise ValidationError("Tanggal ringkasan harus dalam 92 hari terakhir dan tidak melebihi hari ini")
    is_historical = snapshot < local_now.date()
    start = snapshot - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    site_ids = {office_id} if office_id is not None else allowed_ids
    employee_scope, workforce_scope, history = _employee_scopes(ctx, organization_id, service_line, office_id)
    employment, active_employees = await _load_employment(db, employee_scope, need_live)

    daily = {start + timedelta(days=index): attendance_counts() for index in range(days)}
    daily = await _load_daily_attendance(
        db, history, site_ids, start, snapshot, daily, need_trends, need_live, service_line,
    )
    grouped = {key: attendance_counts() for key in site_ids}
    if need_live or need_trends:
        roster_start = previous_start if need_trends else snapshot - timedelta(days=1)
        coverage, site_coverage, roster_rows, running_rows = await roster_coverage(
            db, workforce_scope, site_ids, roster_start, snapshot, generated_at, service_line,
        )
    else:
        coverage = {day: counts() for day in (previous_start + timedelta(days=i) for i in range(2 * days))}
        site_coverage = {(site_id, day): counts() for site_id in site_ids
                         for day in (previous_start + timedelta(days=i) for i in range(2 * days))}
        roster_rows, running_rows = [], []

    leave_pending, leave_queue = await _load_leave_queue(db, ctx, employee_scope) if need_queue else (None, [])
    recent_activity, activity_pages, rejected_activity, oldest_rejection = await _load_recent_activity(
        db, history, site_ids, office_meta, start,
        snapshot + timedelta(days=1) if is_historical else None, generated_at, activity_page, service_line,
    ) if need_queue else ([], 0, 0, None)
    if need_live:
        grouped = await _load_snapshot_grouped(db, history, site_ids, snapshot, grouped, service_line)

    running_by_site: dict[UUID, list[dict]] = {}
    for row in running_rows:
        running_by_site.setdefault(row["office_id"], []).append(row)
    selected_sites = [site for site in all_sites if site["id"] in site_ids]
    if need_live and not is_historical:
        site_details = _live_site_details(selected_sites, office_meta, running_by_site, grouped, generated_at)
    elif need_live:
        site_details = _historical_site_details(
            selected_sites, office_meta, site_coverage, grouped, snapshot, generated_at,
        )
    else:
        site_details = {}
    sites_with_different_local_date = sum(
        1 for detail in site_details.values() if detail["local_date"] != snapshot
    )
    running = _running_totals(site_details, tz_name, local_now.date())
    today = daily.get(snapshot, counts())
    roster = with_rate(coverage.get(snapshot, counts()))
    kpis = None
    final_day = None
    alerts = [] if is_historical else _queue_alerts(
        leave_pending, rejected_activity, snapshot, start, office_id, organization_id, service_line,
        leave_queue[0]["queued_at"] if leave_queue else None, oldest_rejection,
    )
    if need_live and not is_historical:
        kpis = _live_kpis(today, running, roster, active_employees)
        alerts = build_alerts(
            site_details, running, today, roster, alerts, snapshot,
            office_id, organization_id, service_line,
        )
    elif need_live:
        final_day = _final_day(today, roster)
    for day in daily.values():
        day.pop("oldest_pending", None)

    site_attendance = [{
        **site, **grouped[site["id"]],
        "overdue": site_details.get(site["id"], {}).get("not_checked_in_overdue", 0),
        "scheduled_today": site_coverage[(site["id"], snapshot)]["scheduled"],
        "comparison": comparison_for(
            (
                (day, site_coverage[(site["id"], day)])
                for day in (previous_start + timedelta(days=i) for i in range(2 * days))
            ),
            start,
        ) if need_trends else comparison_for(iter(()), start),
        "latitude": office_meta[site["id"]]["latitude"],
        "longitude": office_meta[site["id"]]["longitude"],
        **({**site_details[site["id"]]} if need_live else {}),
    } for site in all_sites if site["id"] in site_ids]
    has_unfinished_shifts = bool(need_live and not is_historical and any(
        row["status"] != "on_leave" and row["ends_at"] > generated_at
        for row in roster_rows
    ))
    details = roster_details(
        ctx, roster_rows, [] if is_historical else running_rows,
        roster_status, roster_page or 1, generated_at,
    ) if need_live else {}
    if not can_read_employee_names:
        leave_queue = [{**item, "employee_name": "Petugas"} for item in leave_queue]
        recent_activity = [{**item, "employee_name": "Petugas"} for item in recent_activity]

    payload = {
        "generated_at": generated_at,
        "snapshot_date": snapshot,
        "snapshot_timezone": tz_name,
        "period_start": start,
        "previous_start": previous_start,
        "active_employees": active_employees or 0,
        "leave_pending": leave_pending,
        "leave_queue": leave_queue,
        "organizations": organization_options,
        "roster": roster,
        **details,
        "comparison": comparison_for(coverage.items(), start) if need_trends else comparison_for(iter(()), start),
        "sites": all_sites,
        "employment": [{"status": key, "count": count} for key, count in employment],
        "attendance": [{
            "date": day, **daily[day], "scheduled": coverage[day]["scheduled"],
            "coverage_pct": min(100, round(100 * (daily[day]["present"] + daily[day]["late"])
                                         / coverage[day]["scheduled"], 1)) if coverage[day]["scheduled"] else None,
        } for day in daily] if need_trends else [],
        "site_attendance": site_attendance,
        "recent_activity": recent_activity,
        "activity_pages": activity_pages,
        "running_shift": running if need_live and not is_historical else None,
        "kpis": kpis,
        "alerts": alerts,
        "unavailable_signals": [],
        "has_unfinished_shifts": has_unfinished_shifts,
        "is_historical": is_historical,
        "final_day": final_day,
        "sites_with_different_local_date": sites_with_different_local_date,
    }
    return _section_payload(payload, requested, need_live, need_queue, need_trends)
