from app.services.independent_review import account_review, creation_review, role_review
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, func, literal, or_, select, String, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import can_read_all, get_record
from app.attendance.services import approval_service
from app.driver.report_access import access as driver_report_access
from app.core.config import get_settings
from app.core.timezones import local_now, local_today
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.security import hash_password
from app.models.entities import (
    AttendanceApproval, AttendanceAuditLog, AttendanceBreak, AttendanceEvent,
    AttendanceException, AttendanceEvidenceArtifact, AttendancePolicy, AttendanceRecord,
    AttendanceSyncBatch, AuditLog,
    BkoAssignment, ClientCompany, ClientServiceContract, CleaningActivity,
    CleaningAreaAssignment, CommandNotification, CompanyHoliday, Department,
    BiometricTemplate, Employee, EmployeeOffice, FaceEnrollmentSession, GuardCheckpoint,
    LeaveAbsence, Office, Organization, PatrolScan, RefreshToken, Role,
    RosterAssignment, RosterPost, Shift, ShiftRotation, ShiftRotationAssignment, ShiftRotationItem,
    SosEvent, PersonalBinding, User, UserDevice, UserRole, WorkSchedule,
)
from app.phase6.service_access import actor_line
from app.permissions.context import (
    AUDITOR, BIOMETRIC_AUDIT_ROLES, BIOMETRIC_DETAIL_ROLES, BIOMETRIC_READ_ROLES,
    BUJP_ADMIN, CLIENT_VIEWER, EMPLOYEE, EMPLOYEE_METRICS_ROLES, EMPLOYEE_READ_ROLES,
    HR_ADMIN, KORLAP, OFFICE_ADMIN,
    POSITION_METRICS_ROLES, POSITION_READ_ROLES, SQUAD_LEADER, SUPER_ADMIN,
    SUPERVISOR, TenantContext,
)
from app.phase6.report_modes import allowed_report_modes, monitoring_source, report_permissions
from app.repositories.base import paginate
from app.repositories.tenant import primary_office_id
from app.services import employee_account_service
from app.services.attendance_evidence_service import get_record_evidence_artifacts, resolve_evidence_access
from app.services.audit_service import log_audit
from app.services.role_scope import protect_super_admin, validate_role_scope
from app.services.storage_profile_service import active_storage_backend


MANAGEMENT_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN}
APPROVAL_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR}

DASHBOARD_METRIC_DEFINITIONS = {
    "active_employees": "Personel berstatus aktif dan masih memiliki status pekerjaan aktif.",
    "attended": "Catatan hadir dan terlambat yang telah diterima server pada konteks snapshot.",
    "expected": "Perkiraan hari kerja dari personel aktif setelah hari libur dan cuti disetujui dikeluarkan.",
    "present": "Catatan kehadiran berstatus hadir tepat waktu pada konteks snapshot.",
    "late": "Catatan kehadiran berstatus terlambat pada konteks snapshot.",
    "absent": "Hari kerja yang diperkirakan, tetapi tidak memiliki catatan kehadiran aktif.",
    "pending_review": "Catatan kehadiran yang telah diterima, tetapi masih memerlukan pemeriksaan.",
    "attendance_rate": "Persentase hadir dan terlambat dibanding perkiraan hari kerja pada periode terkait.",
    "pending_approvals": "Seluruh persetujuan kehadiran yang masih pending dalam cakupan akses saat ini.",
    "open_exceptions": "Seluruh pengecualian kehadiran yang masih terbuka dalam cakupan akses saat ini.",
    "missing_checkouts": "Catatan dengan check-in tetapi belum memiliki check-out dalam cakupan akses saat ini.",
    "pending_offline_sync": "Batch sinkronisasi yang masih diproses, parsial, atau gagal.",
}


def _scope(ctx: TenantContext) -> str:
    if ctx.is_super_admin:
        return "all_organizations"
    if HR_ADMIN in ctx.roles:
        return "organization"
    if ctx.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
        return "office"
    if SUPERVISOR in ctx.roles:
        return "team"
    if AUDITOR in ctx.roles:
        return "audit_scope"
    return "self"


def _dashboard_view(ctx: TenantContext) -> str:
    if ctx.is_super_admin:
        return "super_admin"
    if HR_ADMIN in ctx.roles:
        return "hr_admin"
    if AUDITOR in ctx.roles and not ({OFFICE_ADMIN, SUPERVISOR, SQUAD_LEADER, KORLAP, BUJP_ADMIN} & ctx.roles):
        return "auditor"
    if OFFICE_ADMIN in ctx.roles or BUJP_ADMIN in ctx.roles:
        return "office_admin"
    if ctx.roles & {SUPERVISOR, SQUAD_LEADER, KORLAP}:
        return "supervisor"
    return "employee"


def scoped_employee_ids(ctx: TenantContext):
    """Subquery of employee IDs the caller may see, derived only from TenantContext."""
    if ctx.is_super_admin:
        return select(Employee.id).where(Employee.deleted_at.is_(None))
    if ctx.organization_wide_reports:
        return select(Employee.id).where(
            Employee.deleted_at.is_(None),
            Employee.organization_id.in_(ctx.organization_ids),
        )
    if ctx.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP, AUDITOR}:
        allowed = ctx.report_office_ids
        if not allowed:
            return select(Employee.id).where(literal(False))
        return (
            select(Employee.id)
            .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
            .where(
                Employee.deleted_at.is_(None),
                Employee.organization_id.in_(ctx.organization_ids),
                EmployeeOffice.office_id.in_(allowed),
            )
            .distinct()
        )
    if SUPERVISOR in ctx.roles and ctx.employee_id:
        team = select(Employee.id).where(
            Employee.deleted_at.is_(None), Employee.organization_id == ctx.organization_id,
            Employee.manager_id == ctx.employee_id,
        )
        if any(g.name == SUPERVISOR and g.office_id for g in ctx.grants):
            team = team.where(Employee.id.in_(select(EmployeeOffice.employee_id).where(
                EmployeeOffice.office_id.in_(ctx.report_office_ids)
            )))
        return team
    if ctx.employee_id:
        return select(Employee.id).where(Employee.id == ctx.employee_id)
    return select(Employee.id).where(literal(False))


def report_employee_ids(ctx: TenantContext):
    employees = scoped_employee_ids(ctx)
    if SQUAD_LEADER in ctx.roles and not report_permissions(ctx)["reports.personal_detail"]:
        return employees.where(Employee.manager_id == ctx.employee_id if ctx.employee_id else literal(False))
    return employees


def accessible_organization_ids(ctx: TenantContext) -> list[UUID] | None:
    if ctx.is_super_admin:
        return None
    return sorted(ctx.organization_ids)


async def permissions_payload(db: AsyncSession, ctx: TenantContext) -> dict[str, Any]:
    from app.core.release_features import CAPABILITIES, enabled
    features = {name: enabled(name) for name in CAPABILITIES}
    roles = set(ctx.roles)
    read_all = can_read_all(ctx)
    permissions = {
        "dashboard.read": ctx.can_read_dashboard,
        "organizations.read": True,
        "organizations.write": ctx.is_super_admin,
        "offices.read": True,
        "offices.write": bool(roles & MANAGEMENT_ROLES),
        "departments.read": bool(POSITION_READ_ROLES & roles),
        "departments.write": bool({SUPER_ADMIN, HR_ADMIN} & roles),
        "positions.write": bool({SUPER_ADMIN, HR_ADMIN} & roles),
        "positions.read": bool(POSITION_READ_ROLES & roles),
        "positions.metrics.read": bool(POSITION_METRICS_ROLES & roles),
        "employees.read": bool(EMPLOYEE_READ_ROLES & roles),
        "employees.metrics.read": bool(EMPLOYEE_METRICS_ROLES & roles),
        "employees.write": bool(roles & MANAGEMENT_ROLES),
        "employees.import": bool({SUPER_ADMIN, HR_ADMIN} & roles),
        "accounts.manage": bool({SUPER_ADMIN, HR_ADMIN} & roles),
        **report_permissions(ctx),
        "audit.read": bool({SUPER_ADMIN, AUDITOR} & roles),
        "client_portal.read": bool(roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, AUDITOR, BUJP_ADMIN, CLIENT_VIEWER}),
        "users.read": bool({SUPER_ADMIN, HR_ADMIN} & roles),
        "roles.read": True,
        "system_health.read": ctx.is_super_admin,
        "storage_settings.manage": ctx.is_super_admin,
        "patrol.read": bool(roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, SQUAD_LEADER, BUJP_ADMIN, KORLAP, AUDITOR, EMPLOYEE}),
        "sos.write": bool(roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, SQUAD_LEADER, BUJP_ADMIN, KORLAP, EMPLOYEE}),
    }
    if ctx.can_read_dashboard:
        from app.phase6.service_access import active_pairs
        pairs = await active_pairs(db, ctx)
        active = {line for _, line in pairs}
        permissions["dashboard.security"] = "security" in active
        permissions["dashboard.cleaning"] = "cleaning" in active
        permissions["patrol.read"] &= "security" in active
    effective_office_ids = sorted(ctx.report_office_ids)
    organization = await db.get(Organization, ctx.organization_id)
    permissions["driver.reports"], permissions["driver.portal_only"] = await driver_report_access(db, ctx, organization)
    permissions["driver.outsourcing"] = bool(organization and organization.driver_enabled and organization.driver_outsourcing)
    from app.driver.scope import monitor_enabled
    permissions["driver.monitor"] = await monitor_enabled(db, ctx, organization)
    driver_admin = ctx.is_super_admin
    if not driver_admin and HR_ADMIN in roles:
        hr_orgs = [grant.organization_id for grant in ctx.all_grants if grant.name == HR_ADMIN and grant.office_id is None]
        driver_admin = bool(await db.scalar(select(Organization.id).where(
            Organization.id.in_(hr_orgs), Organization.driver_enabled.is_(True),
            Organization.deleted_at.is_(None), Organization.status == "active",
        ).limit(1)))
    if ctx.is_client_viewer and (not organization or organization.deleted_at):
        features["client_portal"] = False
    if ctx.is_client_viewer and features["client_portal"]:
        from app.client_portal.service import _client_contract_scope
        from app.core.timezones import local_zone
        try:
            today = datetime.now(timezone.utc).astimezone(local_zone(organization.timezone)).date()
            await _client_contract_scope(db, ctx, today=today)
        except ForbiddenError:
            features["client_portal"] = False
    permissions["client_portal.read"] &= features["client_portal"]
    modes = allowed_report_modes(ctx)
    source = monitoring_source(ctx)
    if source == "client_portal" and not features["client_portal"]:
        source = None
        modes = [mode for mode in modes if mode != "monitoring"]
        if ctx.is_client_viewer:
            permissions["reports.read"] = permissions["reports.export"] = False
            modes = []
    tenant_name = organization.name if organization and not organization.deleted_at else None
    service_type = organization.service_type if organization and not organization.deleted_at else None
    site_name = None
    placement_id = None
    if ctx.employee_id:
        employee = await db.get(Employee, ctx.employee_id)
        if (
            employee
            and employee.deleted_at is None
            and employee.organization_id == ctx.organization_id
            and employee.user_id == ctx.user.id
        ):
            service_type = employee.service_line
        placement_id = await primary_office_id(db, UUID(str(ctx.employee_id)))
    if placement_id is None and len(effective_office_ids) == 1:
        placement_id = UUID(str(effective_office_ids[0]))
    if placement_id is not None:
        office = await db.get(Office, placement_id)
        if office and not office.deleted_at and office.organization_id == ctx.organization_id:
            site_name = office.name
    return {
        "user_id": ctx.user.id,
        "email": ctx.user.email,
        "full_name": ctx.user.full_name,
        "organization_id": ctx.organization_id,
        "roles": sorted(roles),
        "scope": _scope(ctx),
        "organization_ids": sorted(ctx.organization_ids),
        "office_ids": effective_office_ids,
        "employee_id": ctx.employee_id,
        "is_super_admin": ctx.is_super_admin,
        "is_auditor": ctx.is_auditor,
        "can_read_all": read_all,
        "driver_admin": driver_admin,
        "driver_outsourcing": bool(organization and organization.driver_outsourcing),
        "tenant_name": tenant_name,
        "site_name": site_name,
        "service_type": service_type,
        "biometric_enabled": get_settings().biometric_enabled,
        "permissions": permissions,
        "release_features": features,
        "reports_modes": modes,
        "reports_monitoring_source": source,
    }


def _parse_dashboard_date(value: date | None) -> date:
    return value or datetime.now(timezone.utc).date()


def _dashboard_cache_key(*parts: Any) -> str:
    return "|".join(str(p) for p in parts)


async def _dashboard_expected_counts(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date,
    date_to: date,
    employee_ids: list[UUID] | None = None,
    office_ids: set[UUID] | None = None,
) -> dict[date, dict[str, int]]:
    """Compute expected/leave/absent counts per day, respecting holidays, weekends, approved leave.
    Does not treat missing check-in as absent on non-working/leave days. Only active employees."""
    emp_stmt = select(Employee.id, Employee.organization_id, EmployeeOffice.office_id).outerjoin(
        EmployeeOffice, EmployeeOffice.employee_id == Employee.id
    ).where(
        Employee.status == "active",
        Employee.employment_status == "active",
    )
    if employee_ids is not None:
        if not employee_ids:
            return {}
        emp_stmt = emp_stmt.where(Employee.id.in_(employee_ids))
    else:
        emp_stmt = emp_stmt.where(Employee.id.in_(scoped_employee_ids(ctx)))
    if office_ids is not None:
        emp_stmt = emp_stmt.where(EmployeeOffice.office_id.in_(office_ids))
    emp_rows = (await db.execute(emp_stmt)).all()
    if not emp_rows:
        return {}

    org_ids = sorted({r.organization_id for r in emp_rows})
    emp_ids = sorted({r.id for r in emp_rows})
    offices_by_emp: dict[UUID, set[UUID]] = defaultdict(set)
    org_by_emp: dict[UUID, UUID] = {}
    for r in emp_rows:
        org_by_emp[r.id] = r.organization_id
        if r.office_id:
            offices_by_emp[r.id].add(r.office_id)

    holidays = set(
        (await db.execute(
            select(CompanyHoliday.organization_id, CompanyHoliday.holiday_date).where(
                CompanyHoliday.organization_id.in_(org_ids),
                CompanyHoliday.status == "active",
                CompanyHoliday.holiday_date >= date_from,
                CompanyHoliday.holiday_date <= date_to,
            )
        )).all()
    )
    holiday_by_org: dict[UUID, set[date]] = defaultdict(set)
    for oid, d in holidays:
        holiday_by_org[oid].add(d)

    leave_rows = (await db.execute(
        select(LeaveAbsence.employee_id, LeaveAbsence.start_date, LeaveAbsence.end_date).where(
            LeaveAbsence.organization_id.in_(org_ids),
            LeaveAbsence.employee_id.in_(emp_ids),
            LeaveAbsence.status == "approved",
            LeaveAbsence.start_date <= date_to,
            LeaveAbsence.end_date >= date_from,
        )
    )).all()
    leave_by_employee: dict[UUID, list[tuple[date, date]]] = defaultdict(list)
    for r in leave_rows:
        leave_by_employee[r.employee_id].append((r.start_date, r.end_date))

    record_rows = (await db.execute(
        select(
            AttendanceRecord.employee_id,
            AttendanceRecord.attendance_date,
            AttendanceRecord.attendance_status,
        ).where(
            AttendanceRecord.employee_id.in_(emp_ids),
            AttendanceRecord.office_id.in_(office_ids) if office_ids is not None else literal(True),
            AttendanceRecord.attendance_date >= date_from,
            AttendanceRecord.attendance_date <= date_to,
            AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
        )
    )).all()
    status_by_emp_day: dict[tuple[UUID, date], str] = {}
    for r in record_rows:
        if r.attendance_date:
            status_by_emp_day[(r.employee_id, r.attendance_date)] = r.attendance_status

    by_day: dict[date, dict[str, int]] = {}
    current = date_from
    while current <= date_to:
        expected = on_leave = absent = present = late = pending = 0
        is_weekday = current.weekday() < 5
        for eid in emp_ids:
            org = org_by_emp[eid]
            if not is_weekday or current in holiday_by_org.get(org, set()):
                # not a working day by default calendar; count leave/present only if records exist
                st = status_by_emp_day.get((eid, current))
                if st in ("present", "late", "pending_review"):
                    expected += 1
                    if st == "present": present += 1
                    elif st == "late": late += 1
                    else: pending += 1
                continue
            on_leave_day = any(s <= current <= e for s, e in leave_by_employee.get(eid, []))
            st = status_by_emp_day.get((eid, current))
            if on_leave_day:
                on_leave += 1
                if st in ("present", "late"):
                    # worked on leave day - count as present/late but not absent; don't double count leave as absent
                    present += 1 if st == "present" else 0
                    late += 1 if st == "late" else 0
                continue
            expected += 1
            if st == "present":
                present += 1
            elif st == "late":
                late += 1
            elif st == "pending_review":
                pending += 1
            elif st is None:
                absent += 1
            # other statuses - do not count as absent silently; pending_review already handled
        by_day[current] = {
            "expected": expected, "present": present, "late": late,
            "absent": absent, "on_leave": on_leave, "pending_review": pending,
        }
        current += timedelta(days=1)
    return by_day


async def _dashboard_action_queue(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    employee_scope,
    selected_org_ids: list[UUID] | None,
    office_id: UUID | None,
    date_from: date,
    date_to: date,
    generated_at: datetime,
    pending_biometrics: int,
) -> list[dict[str, Any]]:
    roles = set(ctx.roles)
    items: list[dict[str, Any]] = []

    async def add_item(
        *,
        key: str,
        title: str,
        impact: str,
        statement,
        severity: str,
        context: str,
        href: str,
        fixed_count: int | None = None,
    ) -> None:
        if fixed_count is not None:
            count, oldest_at = fixed_count, None
        else:
            row = (await db.execute(statement)).one()
            count, oldest_at = int(row[0] or 0), row[1]
        if count <= 0:
            return
        age_hours = None
        if oldest_at is not None:
            if oldest_at.tzinfo is None:
                oldest_at = oldest_at.replace(tzinfo=timezone.utc)
            age_hours = max(0, int((generated_at - oldest_at).total_seconds() // 3600))
        items.append(
            {
                "key": key,
                "title": title,
                "impact": impact,
                "count": count,
                "severity": severity,
                "context": context,
                "oldest_at": oldest_at,
                "age_hours": age_hours,
                "href": href,
            }
        )

    if roles & APPROVAL_ROLES:
        await add_item(
            key="pending_approvals",
            title="Persetujuan kehadiran menunggu",
            impact="Kehadiran belum final dan dapat menunda pelaporan atau tagihan.",
            statement=select(
                func.count(AttendanceRecord.id),
                func.min(AttendanceRecord.occurred_at),
            ).where(
                AttendanceRecord.employee_id.in_(employee_scope),
                AttendanceRecord.approval_status == "pending",
            ),
            severity="medium",
            context="current",
            href="/dashboard#action-queue-heading",
        )

    if roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR, BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
        await add_item(
            key="open_exceptions",
            title="Pengecualian kehadiran terbuka",
            impact="Status kehadiran perlu diperiksa sebelum data operasional dianggap final.",
            statement=select(
                func.count(AttendanceException.id),
                func.min(AttendanceException.created_at),
            ).where(
                AttendanceException.employee_id.in_(employee_scope),
                AttendanceException.status == "open",
            ),
            severity="high",
            context="current",
            href="/dashboard#action-queue-heading",
        )
        await add_item(
            key="missing_checkouts",
            title="Personel belum check-out",
            impact="Durasi kerja dan lembur belum dapat dihitung secara pasti.",
            statement=select(
                func.count(AttendanceRecord.id),
                func.min(AttendanceRecord.actual_check_in),
            ).where(
                AttendanceRecord.employee_id.in_(employee_scope),
                AttendanceRecord.actual_check_in.is_not(None),
                AttendanceRecord.actual_check_out.is_(None),
                AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
            ),
            severity="medium",
            context="current",
            href="/dashboard#action-queue-heading",
        )
        await add_item(
            key="pending_offline_sync",
            title="Sinkronisasi offline memerlukan perhatian",
            impact="Kejadian dari perangkat belum sepenuhnya tersinkron ke server.",
            statement=select(
                func.count(AttendanceSyncBatch.id),
                func.min(AttendanceSyncBatch.received_at),
            ).where(
                AttendanceSyncBatch.employee_id.in_(employee_scope),
                AttendanceSyncBatch.processing_status.in_(["processing", "partial", "failed"]),
            ),
            severity="medium",
            context="current",
            href="/dashboard#action-queue-heading",
        )

    if roles & {SUPER_ADMIN, HR_ADMIN} and pending_biometrics > 0:
        await add_item(
            key="pending_biometrics",
            title="Pendaftaran biometrik menunggu persetujuan",
            impact="Personel belum dapat menggunakan identitas biometrik yang baru.",
            statement=select(literal(0)),
            severity="low",
            context="current",
            href="/dashboard#action-queue-heading",
            fixed_count=pending_biometrics,
        )

    if roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR, BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
        sos_stmt = (
            select(func.count(SosEvent.id), func.min(SosEvent.triggered_at))
            .where(
                SosEvent.employee_id.in_(employee_scope),
                SosEvent.status.in_(["open", "acknowledged", "responding", "on_scene"]),
            )
        )
        if selected_org_ids is not None:
            sos_stmt = sos_stmt.where(SosEvent.organization_id.in_(selected_org_ids))
        if office_id:
            sos_stmt = sos_stmt.where(SosEvent.office_id == office_id)
        await add_item(
            key="open_sos",
            title="SOS belum diselesaikan",
            impact="Ada kejadian darurat yang masih membutuhkan respons atau penutupan.",
            statement=sos_stmt,
            severity="critical",
            context="current",
            href="/dashboard?focus=operations#command-center",
        )

        patrol_stmt = select(
            func.count(PatrolScan.id),
            func.min(PatrolScan.scanned_at),
        ).where(
            PatrolScan.employee_id.in_(employee_scope),
            PatrolScan.finding_status.in_(["anomaly", "incident"]),
            func.date(PatrolScan.scanned_at) >= date_from,
            func.date(PatrolScan.scanned_at) <= date_to,
        )
        if office_id:
            patrol_stmt = patrol_stmt.where(PatrolScan.office_id == office_id)
        await add_item(
            key="patrol_incidents",
            title="Temuan patroli perlu ditinjau",
            impact="Anomali atau insiden patroli dapat membutuhkan tindak lanjut operasional.",
            statement=patrol_stmt,
            severity="high",
            context="period",
            href="/dashboard?focus=operations#command-center",
        )

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(
        items,
        key=lambda item: (
            severity_rank[item["severity"]],
            -(item["age_hours"] if item["age_hours"] is not None else 0),
        ),
    )


def _state_signal(
    *, key: str, label: str, path: str, max_age_hours: int, ok_detail: str
) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc)
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        recorded = datetime.fromisoformat(payload["checked_at"])
        age_hours = (checked_at - recorded).total_seconds() / 3600
        healthy = payload.get("status") == "ok" and 0 <= age_hours <= max_age_hours
        if key == "backup_freshness":
            from app.core.service_history import backup_verified

            healthy = healthy and backup_verified(payload, get_settings().app_env)
        return {
            "key": key,
            "label": label,
            "status": "operational" if healthy else "degraded",
            "detail": (
                ok_detail
                if healthy
                else f"Terakhir tercatat {age_hours:.1f} jam lalu. Periksa umur dan kelengkapan hasil."
            ),
            "checked_at": checked_at,
            "source": "application",
        }
    except Exception:
        return {
            "key": key,
            "label": label,
            "status": "unknown",
            "detail": "State file tidak tersedia atau tidak dapat dibaca.",
            "checked_at": checked_at,
            "source": "application",
        }


async def system_health_payload(db: AsyncSession) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc)
    signals: list[dict[str, Any]] = []

    try:
        await db.execute(select(literal(1)))
        signals.append(
            {
                "key": "database",
                "label": "Basis data",
                "status": "operational",
                "detail": "Pemeriksaan koneksi dan query basis data berhasil.",
                "checked_at": checked_at,
                "source": "database",
            }
        )
    except Exception:
        signals.append(
            {
                "key": "database",
                "label": "Basis data",
                "status": "unavailable",
                "detail": "Pemeriksaan koneksi basis data gagal.",
                "checked_at": checked_at,
                "source": "database",
            }
        )

    from app.core.rate_limit import get_rate_limit_pool
    from redis.asyncio import Redis

    redis = Redis(connection_pool=get_rate_limit_pool())
    try:
        await redis.ping()
        signals.append(
            {
                "key": "redis",
                "label": "Pembatas permintaan",
                "status": "operational",
                "detail": "Redis merespons pemeriksaan koneksi.",
                "checked_at": checked_at,
                "source": "redis",
            }
        )
    except Exception:
        signals.append(
            {
                "key": "redis",
                "label": "Pembatas permintaan",
                "status": "unavailable",
                "detail": "Redis tidak merespons; endpoint terlindungi dapat menolak atau kembali dari antrean.",
                "checked_at": checked_at,
                "source": "redis",
            }
        )
    finally:
        await redis.aclose()

    from app.biometrics.services import biometric_administration

    try:
        biometric = await biometric_administration.model_health(db)
        signals.append(
            {
                "key": "biometric_service",
                "label": "Layanan verifikasi wajah",
                "status": (
                    "unavailable"
                    if biometric["status"] == "disabled"
                    else "operational"
                    if biometric["status"] == "healthy"
                    else "degraded"
                ),
                "detail": (
                    "Fitur biometrik dinonaktifkan; absensi menggunakan jalur non-biometrik."
                    if biometric["status"] == "disabled"
                    else "Model terpasang, kunci enkripsi tersedia, dan threshold ditandai terkalibrasi."
                    if biometric["status"] == "healthy"
                    else "Verifikasi wajah tidak siap untuk seluruh beban karena model, kunci, atau kalibrasi belum lengkap."
                ),
                "checked_at": checked_at,
                "source": "biometrics",
            }
        )
    except Exception:
        signals.append(
            {
                "key": "biometric_service",
                "label": "Layanan verifikasi wajah",
                "status": "unknown",
                "detail": "Pemeriksaan layanan verifikasi wajah tidak dapat diselesaikan.",
                "checked_at": checked_at,
                "source": "biometrics",
            }
        )

    ops_settings = get_settings()
    signals.append(
        _state_signal(
            key="cleanup_jobs",
            label="Pembersihan data kedaluwarsa",
            path=ops_settings.cleanup_state_path,
            max_age_hours=26,
            ok_detail="Semua job retensi berhasil dalam 26 jam terakhir.",
        )
    )
    signals.append(
        _state_signal(
            key="backup_freshness",
            label="Kesegaran backup",
            path=ops_settings.backup_state_path,
            max_age_hours=26,
            ok_detail="Backup DB dan evidence berhasil dalam 26 jam terakhir.",
        )
    )

    import asyncio
    from app.core.service_history import signals as monitor_signals

    signals.extend(await asyncio.to_thread(
        monitor_signals, Path(ops_settings.cleanup_state_path).parent, int(checked_at.timestamp() // 60)
    ))
    statuses = [signal["status"] for signal in signals if not signal["key"].startswith("incident_")]
    overall = (
        "unavailable"
        if "unavailable" in statuses
        else "degraded"
        if "degraded" in statuses
        else "unknown"
        if "unknown" in statuses
        else "operational"
    )
    return {"generated_at": checked_at, "overall": overall, "signals": signals}



async def _dashboard_command_center(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    selected_org_ids: list[UUID] | None,
    office_id: UUID | None,
    date_from: date,
    date_to: date,
    kpi_day: date,
) -> dict[str, Any] | None:
    roles = set(ctx.roles)
    command_roles = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, BUJP_ADMIN, SQUAD_LEADER, KORLAP, AUDITOR}
    if not (ctx.is_super_admin or roles & command_roles):
        return None

    # Resolve offices in scope
    off_stmt = select(Office.id, Office.name, Office.organization_id).where(Office.deleted_at.is_(None))
    if selected_org_ids is not None:
        off_stmt = off_stmt.where(Office.organization_id.in_(selected_org_ids))
    if office_id:
        off_stmt = off_stmt.where(Office.id == office_id)
    elif not ctx.organization_wide_reports:
        allowed = ctx.report_office_ids
        off_stmt = off_stmt.where(Office.id.in_(allowed) if allowed else literal(False))
    offices = (await db.execute(off_stmt.order_by(Office.name))).all()
    office_ids = [o.id for o in offices]
    office_name = {o.id: o.name for o in offices}

    # Roster assignments for kpi day (or range end)
    roster_items = []
    roster_metrics = {"roster_assigned": 0, "roster_bko": 0, "roster_handover_pending": 0}
    if office_ids:
        r_stmt = (
            select(RosterAssignment, RosterPost, Employee)
            .join(RosterPost, RosterPost.id == RosterAssignment.post_id)
            .join(Employee, Employee.id == RosterAssignment.employee_id)
            .where(RosterAssignment.office_id.in_(office_ids), RosterAssignment.duty_date == kpi_day)
            .order_by(RosterAssignment.planned_start.asc())
            .limit(30)
        )
        for a, p, e in (await db.execute(r_stmt)).all():
            is_bko = a.source == "bko" or a.bko_assignment_id is not None
            roster_items.append({
                "id": str(a.id),
                "post_name": p.name,
                "employee_name": e.full_name,
                "employee_number": e.employee_number,
                "duty_date": a.duty_date.isoformat() if a.duty_date else None,
                "planned_start": a.planned_start.isoformat() if a.planned_start else None,
                "planned_end": a.planned_end.isoformat() if a.planned_end else None,
                "status": a.status,
                "source": a.source,
                "is_bko": bool(is_bko),
            })
            roster_metrics["roster_assigned"] += 1
            if is_bko:
                roster_metrics["roster_bko"] += 1

        # handover pending: posts requiring handover with assignment active and no completed/overridden handover
        # approximation: count assignments on posts requiring handover in status assigned/checked_in without completed handover
        from app.models.entities import RosterHandover
        hp_stmt = (
            select(func.count(func.distinct(RosterAssignment.id)))
            .select_from(RosterAssignment)
            .join(RosterPost, RosterPost.id == RosterAssignment.post_id)
            .outerjoin(RosterHandover, RosterHandover.outgoing_assignment_id == RosterAssignment.id)
            .where(
                RosterAssignment.office_id.in_(office_ids),
                RosterAssignment.duty_date == kpi_day,
                RosterPost.require_handover_for_checkout.is_(True),
                RosterAssignment.status.in_(["assigned", "checked_in", "checked_out"]),
                or_(RosterHandover.id.is_(None), RosterHandover.status.notin_(["completed", "overridden"])),
            )
        )
        roster_metrics["roster_handover_pending"] = int((await db.scalar(hp_stmt)) or 0)

    # Patrol scans
    patrol_items = []
    patrol_incidents = 0
    if office_ids:
        p_stmt = (
            select(PatrolScan, GuardCheckpoint, Employee)
            .join(GuardCheckpoint, GuardCheckpoint.id == PatrolScan.checkpoint_id)
            .join(Employee, Employee.id == PatrolScan.employee_id)
            .where(PatrolScan.office_id.in_(office_ids), func.date(PatrolScan.scanned_at) >= date_from, func.date(PatrolScan.scanned_at) <= date_to)
            .order_by(PatrolScan.scanned_at.desc())
            .limit(20)
        )
        for scan, cp, emp in (await db.execute(p_stmt)).all():
            if scan.finding_status in {"anomaly", "incident"}:
                patrol_incidents += 1
            patrol_items.append({
                "id": str(scan.id),
                "scanned_at": scan.scanned_at.isoformat() if scan.scanned_at else None,
                "checkpoint_name": cp.name,
                "employee_name": emp.full_name,
                "finding_status": scan.finding_status,
                "geofence_status": scan.geofence_status,
                "note": scan.note,
            })

    # SOS
    sos_items = []
    open_sos = 0
    if office_ids:
        s_stmt = (
            select(SosEvent, Employee, Office)
            .join(Employee, Employee.id == SosEvent.employee_id)
            .outerjoin(Office, Office.id == SosEvent.office_id)
            .where(SosEvent.organization_id.in_(selected_org_ids) if selected_org_ids is not None else SosEvent.organization_id == ctx.organization_id)
            .where(or_(SosEvent.office_id.in_(office_ids), SosEvent.office_id.is_(None)))
            .order_by(SosEvent.triggered_at.desc())
            .limit(20)
        )
        for ev, emp, off in (await db.execute(s_stmt)).all():
            if ev.status == "open":
                open_sos += 1
            sos_items.append({
                "id": str(ev.id),
                "triggered_at": ev.triggered_at.isoformat() if ev.triggered_at else None,
                "employee_name": emp.full_name,
                "office_name": off.name if off else None,
                "status": ev.status,
                "severity": ev.severity,
                "note": ev.note,
            })

    # Command notifications
    notif_items = []
    unacked = 0
    n_stmt = select(CommandNotification).where(CommandNotification.organization_id.in_(selected_org_ids) if selected_org_ids is not None else CommandNotification.organization_id == ctx.organization_id)
    if office_ids:
        n_stmt = n_stmt.where(or_(CommandNotification.office_id.in_(office_ids), CommandNotification.office_id.is_(None)))
    n_stmt = n_stmt.order_by(CommandNotification.created_at.desc()).limit(20)
    for n in (await db.scalars(n_stmt)).all():
        if n.acknowledged_at is None:
            unacked += 1
        notif_items.append({
            "id": str(n.id),
            "created_at": n.created_at.isoformat() if n.created_at else None,
            "notification_type": n.notification_type,
            "priority": n.priority,
            "title": n.title,
            "body": n.body,
            "acknowledged_at": n.acknowledged_at.isoformat() if n.acknowledged_at else None,
        })

    metrics = [
        {"key": "roster_assigned", "label": "Penugasan hari ini", "value": roster_metrics["roster_assigned"], "tone": "default"},
        {"key": "roster_bko", "label": "Penugasan BKO", "value": roster_metrics["roster_bko"], "tone": "warning" if roster_metrics["roster_bko"] else "default"},
        {"key": "handover_pending", "label": "Serah terima tertunda", "value": roster_metrics["roster_handover_pending"], "tone": "warning" if roster_metrics["roster_handover_pending"] else "success"},
        {"key": "patrol_incidents", "label": "Temuan/insiden patroli", "value": patrol_incidents, "tone": "danger" if patrol_incidents else "success"},
        {"key": "open_sos", "label": "SOS terbuka", "value": open_sos, "tone": "danger" if open_sos else "success"},
        {"key": "unacked_notifications", "label": "Notifikasi belum ditinjau", "value": unacked, "tone": "warning" if unacked else "default"},
    ]

    return {
        "metrics": metrics,
        "roster_today": roster_items,
        "recent_patrols": patrol_items,
        "recent_sos": sos_items,
        "notifications": notif_items,
    }


async def _dashboard_client_service_overview(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    selected_org_ids: list[UUID] | None,
    office_id: UUID | None,
    date_from: date,
    date_to: date,
    as_of: date,
) -> list[dict[str, Any]]:
    if not (
        ctx.is_super_admin
        or ctx.roles & {HR_ADMIN, OFFICE_ADMIN, AUDITOR, BUJP_ADMIN}
    ):
        return []

    conditions = [
        ClientServiceContract.status == "active",
        ClientCompany.status == "active",
        ClientServiceContract.start_date <= as_of,
        or_(
            ClientServiceContract.end_date.is_(None),
            ClientServiceContract.end_date >= as_of,
        ),
        Office.deleted_at.is_(None),
    ]
    if selected_org_ids is not None:
        conditions.append(ClientServiceContract.organization_id.in_(selected_org_ids))
    if office_id:
        conditions.append(ClientServiceContract.office_id == office_id)
    elif not ctx.organization_wide_reports:
        allowed_office_ids = ctx.report_office_ids
        conditions.append(
            ClientServiceContract.office_id.in_(allowed_office_ids)
            if allowed_office_ids
            else literal(False)
        )

    line = await actor_line(db, ctx)
    if line:
        conditions.append(ClientServiceContract.service_line == line)
    contract_join = (
        ClientServiceContract.__table__
        .join(
            ClientCompany.__table__,
            and_(
                ClientCompany.organization_id == ClientServiceContract.organization_id,
                ClientCompany.id == ClientServiceContract.client_company_id,
            ),
        )
        .join(
            Office.__table__,
            and_(
                Office.organization_id == ClientServiceContract.organization_id,
                Office.id == ClientServiceContract.office_id,
            ),
        )
    )
    active_sites = (
        select(
            ClientServiceContract.organization_id.label("organization_id"),
            ClientServiceContract.office_id.label("office_id"),
            ClientServiceContract.service_line.label("service_line"),
        )
        .select_from(contract_join)
        .where(*conditions)
        .distinct()
        .subquery()
    )
    contract_rows = (
        await db.execute(
            select(
                ClientServiceContract.service_line,
                func.count(func.distinct(ClientServiceContract.client_company_id)).label(
                    "active_clients"
                ),
                func.count(ClientServiceContract.id).label("active_contracts"),
                func.count(func.distinct(ClientServiceContract.office_id)).label(
                    "active_offices"
                ),
            )
            .select_from(contract_join)
            .where(*conditions)
            .group_by(ClientServiceContract.service_line)
        )
    ).mappings().all()
    overview = {
        row["service_line"]: {
            "service_line": row["service_line"],
            "active_clients": int(row["active_clients"] or 0),
            "active_contracts": int(row["active_contracts"] or 0),
            "active_offices": int(row["active_offices"] or 0),
            "roster_assignments": 0,
            "bko_assignments": 0,
            "patrol_scans": 0,
            "patrol_incidents": 0,
            "cleaning_activities": 0,
            "open_cleaning_issues": 0,
        }
        for row in contract_rows
    }
    if not overview:
        return []

    roster_rows = (
        await db.execute(
            select(
                RosterAssignment.service_line,
                func.count(RosterAssignment.id).label("roster_assignments"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                or_(
                                    RosterAssignment.source == "bko",
                                    RosterAssignment.bko_assignment_id.is_not(None),
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("bko_assignments"),
            )
            .join(
                active_sites,
                and_(
                    active_sites.c.organization_id == RosterAssignment.organization_id,
                    active_sites.c.office_id == RosterAssignment.office_id,
                    active_sites.c.service_line == RosterAssignment.service_line,
                ),
            )
            .where(
                RosterAssignment.duty_date >= date_from,
                RosterAssignment.duty_date <= date_to,
                RosterAssignment.status.notin_(["cancelled", "replaced"]),
            )
            .group_by(RosterAssignment.service_line)
        )
    ).mappings().all()
    for row in roster_rows:
        service = overview.get(row["service_line"])
        if service:
            service["roster_assignments"] = int(row["roster_assignments"] or 0)
            service["bko_assignments"] = int(row["bko_assignments"] or 0)

    patrol_row = (
        await db.execute(
            select(
                func.count(PatrolScan.id).label("patrol_scans"),
                func.coalesce(
                    func.sum(
                        case(
                            (PatrolScan.finding_status.in_(["anomaly", "incident"]), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("patrol_incidents"),
            )
            .join(
                active_sites,
                and_(
                    active_sites.c.organization_id == PatrolScan.organization_id,
                    active_sites.c.office_id == PatrolScan.office_id,
                    active_sites.c.service_line == "security",
                ),
            )
            .where(
                func.date(PatrolScan.scanned_at) >= date_from,
                func.date(PatrolScan.scanned_at) <= date_to,
            )
        )
    ).one()
    if "security" in overview:
        overview["security"]["patrol_scans"] = int(patrol_row.patrol_scans or 0)
        overview["security"]["patrol_incidents"] = int(patrol_row.patrol_incidents or 0)

    cleaning_row = (
        await db.execute(
            select(
                func.count(CleaningActivity.id).label("cleaning_activities"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    CleaningActivity.activity_type == "issue",
                                    CleaningActivity.status == "open",
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("open_cleaning_issues"),
            )
            .join(
                CleaningAreaAssignment,
                and_(
                    CleaningAreaAssignment.organization_id == CleaningActivity.organization_id,
                    CleaningAreaAssignment.id == CleaningActivity.area_assignment_id,
                ),
            )
            .join(
                active_sites,
                and_(
                    active_sites.c.organization_id == CleaningAreaAssignment.organization_id,
                    active_sites.c.office_id == CleaningAreaAssignment.office_id,
                    active_sites.c.service_line == "cleaning",
                ),
            )
            .where(
                func.date(CleaningActivity.created_at) >= date_from,
                func.date(CleaningActivity.created_at) <= date_to,
            )
        )
    ).one()
    if "cleaning" in overview:
        overview["cleaning"]["cleaning_activities"] = int(
            cleaning_row.cleaning_activities or 0
        )

    open_cleaning_issues = int(
        (
            await db.scalar(
                select(func.count(CleaningActivity.id))
                .join(
                    CleaningAreaAssignment,
                    and_(
                        CleaningAreaAssignment.organization_id
                        == CleaningActivity.organization_id,
                        CleaningAreaAssignment.id == CleaningActivity.area_assignment_id,
                    ),
                )
                .join(
                    active_sites,
                    and_(
                        active_sites.c.organization_id
                        == CleaningAreaAssignment.organization_id,
                        active_sites.c.office_id == CleaningAreaAssignment.office_id,
                        active_sites.c.service_line == "cleaning",
                    ),
                )
                .where(
                    CleaningActivity.activity_type == "issue",
                    CleaningActivity.status == "open",
                )
            )
        )
        or 0
    )
    if "cleaning" in overview:
        overview["cleaning"]["open_cleaning_issues"] = open_cleaning_issues

    return [
        overview[service_line]
        for service_line in ("security", "cleaning", "manpower", "driver")
        if service_line in overview
    ]


async def dashboard_payload(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    ctx = ctx.for_report(organization_id)
    if not ctx.can_read_dashboard:
        raise ForbiddenError("Dashboard access required")
    today = datetime.now(timezone.utc).date()
    generated_at = datetime.now(timezone.utc)
    end = date_to or today
    start = date_from or end
    if end < start:
        raise ValidationError("date_to must not precede date_from")
    if (end - start).days > 92:
        raise ValidationError("Dashboard date range must not exceed 92 days")

    org_ids = accessible_organization_ids(ctx)
    selected_org_ids = org_ids
    if organization_id:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Cross-organization access is not allowed")
        selected_org_ids = [organization_id]
    if office_id:
        office = await db.get(Office, office_id)
        if office is None or office.deleted_at:
            raise NotFoundError("Office not found")
        if not ctx.can_read_report_office(office.organization_id, office.id):
            raise ForbiddenError("Office is outside your scope")
        if selected_org_ids is not None and office.organization_id not in selected_org_ids:
            raise ForbiddenError("Office is outside selected organization scope")
        selected_org_ids = [office.organization_id]

    employee_scope = scoped_employee_ids(ctx)
    dashboard_line = await actor_line(db, ctx)
    if dashboard_line:
        employee_scope = employee_scope.where(Employee.service_line == dashboard_line)
    if selected_org_ids is not None:
        employee_scope = select(Employee.id).where(
            Employee.id.in_(employee_scope), Employee.organization_id.in_(selected_org_ids)
        )
    if office_id:
        employee_scope = (
            select(Employee.id)
            .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
            .where(Employee.id.in_(employee_scope), EmployeeOffice.office_id == office_id)
            .distinct()
        )

    employee_counts = (await db.execute(
        select(
            func.count().label("employees"),
            func.coalesce(func.sum(case((and_(Employee.status == "active", Employee.employment_status == "active"), 1), else_=0)), 0).label("active"),
        ).where(Employee.id.in_(employee_scope))
    )).one()

    office_stmt = select(func.count()).select_from(Office).where(Office.deleted_at.is_(None))
    if selected_org_ids is not None:
        office_stmt = office_stmt.where(Office.organization_id.in_(selected_org_ids))
    if office_id:
        office_stmt = office_stmt.where(Office.id == office_id)
    elif not ctx.organization_wide_reports:
        allowed = ctx.report_office_ids
        office_stmt = office_stmt.where(Office.id.in_(allowed) if allowed else literal(False))
    office_count = int((await db.scalar(office_stmt)) or 0)

    org_stmt = select(func.count()).select_from(Organization).where(Organization.deleted_at.is_(None))
    if selected_org_ids is not None:
        org_stmt = org_stmt.where(Organization.id.in_(selected_org_ids))
    organization_count = int((await db.scalar(org_stmt)) or 0)

    # KPI day: use end date (selected period end) for "today"/current snapshot
    kpi_day = end
    day_counts = await _dashboard_expected_counts(db, ctx, date_from=kpi_day, date_to=kpi_day)
    kpi = day_counts.get(kpi_day, {"expected": 0, "present": 0, "late": 0, "absent": 0, "on_leave": 0, "pending_review": 0})
    previous_day = kpi_day - timedelta(days=1)
    previous_counts = await _dashboard_expected_counts(
        db, ctx, date_from=previous_day, date_to=previous_day
    )
    previous_kpi = previous_counts.get(previous_day)

    pending_approvals = int((await db.scalar(
        select(func.count()).select_from(AttendanceRecord).where(
            AttendanceRecord.employee_id.in_(employee_scope),
            or_(
                AttendanceRecord.approval_status == "pending",
                AttendanceRecord.attendance_status == "pending_review",
            ),
        )
    )) or 0)
    exceptions_count = int((await db.scalar(
        select(func.count()).select_from(AttendanceException).where(
            AttendanceException.employee_id.in_(employee_scope),
            AttendanceException.status == "open",
        )
    )) or 0)
    pending_biometrics = int((await db.scalar(
        select(func.count()).select_from(FaceEnrollmentSession).where(
            FaceEnrollmentSession.employee_id.in_(employee_scope),
            FaceEnrollmentSession.status == "pending_approval",
        )
    )) or 0)
    missing_checkouts = int((await db.scalar(
        select(func.count()).select_from(AttendanceRecord).where(
            AttendanceRecord.employee_id.in_(employee_scope),
            AttendanceRecord.actual_check_in.is_not(None),
            AttendanceRecord.actual_check_out.is_(None),
            AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
        )
    )) or 0)
    pending_offline_sync = int((await db.scalar(
        select(func.count()).select_from(AttendanceSyncBatch).where(
            AttendanceSyncBatch.employee_id.in_(employee_scope),
            AttendanceSyncBatch.processing_status.in_(["processing", "partial", "failed"]),
        )
    )) or 0)

    total_expected = kpi["expected"]
    attendance_rate = round((kpi["present"] + kpi["late"]) / total_expected * 100, 1) if total_expected else 0.0
    previous_attendance_rate = (
        round(
            (previous_kpi["present"] + previous_kpi["late"])
            / previous_kpi["expected"]
            * 100,
            1,
        )
        if previous_kpi and previous_kpi["expected"]
        else None
    )

    cards = [
        {"key": "total_employees", "label": "Total personel", "value": int(employee_counts.employees or 0), "tone": "default"},
        {"key": "present_today", "label": "Hadir", "value": int(kpi["present"] + kpi["late"]), "tone": "success"},
        {"key": "late_arrivals", "label": "Terlambat", "value": int(kpi["late"]), "tone": "warning"},
        {"key": "absent_today", "label": "Tidak hadir", "value": int(kpi["absent"]), "tone": "danger"},
        {"key": "pending_approvals", "label": "Persetujuan tertunda", "value": pending_approvals, "tone": "warning"},
        {"key": "open_exceptions", "label": "Pengecualian terbuka", "value": exceptions_count, "tone": "danger"},
        {"key": "pending_biometric_enrollments", "label": "Pendaftaran biometrik tertunda", "value": pending_biometrics, "tone": "info"},
        {"key": "missing_checkouts", "label": "Belum keluar", "value": missing_checkouts, "tone": "warning"},
        {"key": "pending_offline_sync", "label": "Sinkronisasi tertunda", "value": pending_offline_sync, "tone": "info"},
    ]

    attendance = {
        "total_employees": int(employee_counts.employees or 0),
        "active_employees": int(employee_counts.active or 0),
        "present": int(kpi["present"]),
        "late": int(kpi["late"]),
        "absent": int(kpi["absent"]),
        "on_leave": int(kpi["on_leave"]),
        "pending_review": int(kpi["pending_review"]),
        "expected": int(total_expected),
        "attendance_rate": attendance_rate,
        "target_attendance_rate": 100.0,
        "previous_attendance_rate": previous_attendance_rate or 0.0,
        "attendance_rate_delta": (
            round(attendance_rate - previous_attendance_rate, 1)
            if previous_attendance_rate is not None
            else 0.0
        ),
        "attendance_rate_comparable": 1 if previous_attendance_rate is not None else 0,
        "pending_approvals": pending_approvals,
        "open_exceptions": exceptions_count,
        "pending_biometric_enrollments": pending_biometrics,
        "missing_checkouts": missing_checkouts,
        "pending_offline_sync": pending_offline_sync,
    }

    # Trends over selected range (capped for performance)
    trend_end = end
    trend_start = start
    if (trend_end - trend_start).days > 31:
        trend_start = trend_end - timedelta(days=30)
    trend_counts = await _dashboard_expected_counts(db, ctx, date_from=trend_start, date_to=trend_end)
    trends = []
    cur = trend_start
    while cur <= trend_end:
        d = trend_counts.get(cur, {"present": 0, "late": 0, "absent": 0, "on_leave": 0, "pending_review": 0})
        trends.append({
            "date": cur.isoformat(),
            "label": cur.strftime("%b %d"),
            "present": int(d["present"]),
            "late": int(d["late"]),
            "absent": int(d["absent"]),
            "on_leave": int(d["on_leave"]),
            "pending_review": int(d.get("pending_review", 0)),
        })
        cur += timedelta(days=1)

    # Office performance over selected period
    office_perf: list[dict[str, Any]] = []
    offices_stmt = select(Office.id, Office.name).where(Office.deleted_at.is_(None))
    if selected_org_ids is not None:
        offices_stmt = offices_stmt.where(Office.organization_id.in_(selected_org_ids))
    if office_id:
        offices_stmt = offices_stmt.where(Office.id == office_id)
    elif not ctx.organization_wide_reports:
        allowed = ctx.report_office_ids
        offices_stmt = offices_stmt.where(Office.id.in_(allowed) if allowed else literal(False))
    offices = (await db.execute(offices_stmt.order_by(Office.name))).all()
    for o in offices:
        # per-office expected counts
        o_emp_ids = [r[0] for r in (await db.execute(
            select(Employee.id).join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id).where(
                EmployeeOffice.office_id == o.id,
                Employee.id.in_(scoped_employee_ids(ctx)),
            ).distinct()
        )).all()]
        if not o_emp_ids:
            office_perf.append({"office_id": str(o.id), "office_name": o.name, "present": 0, "late": 0, "absent": 0, "on_leave": 0, "total_expected": 0, "attendance_rate": 0.0})
            continue
        oc = await _dashboard_expected_counts(db, ctx, date_from=kpi_day, date_to=kpi_day, employee_ids=o_emp_ids)
        od = oc.get(kpi_day, {"expected": 0, "present": 0, "late": 0, "absent": 0, "on_leave": 0})
        exp = od["expected"]
        rate = round((od["present"] + od["late"]) / exp * 100, 1) if exp else 0.0
        office_perf.append({
            "office_id": str(o.id), "office_name": o.name,
            "present": int(od["present"]), "late": int(od["late"]),
            "absent": int(od["absent"]), "on_leave": int(od["on_leave"]),
            "total_expected": int(exp), "attendance_rate": rate,
        })

    dept_rows = (await db.execute(
        select(func.coalesce(Department.name, "Unassigned").label("label"), func.count().label("value"))
        .select_from(Employee)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(Employee.id.in_(employee_scope))
        .group_by(Department.name)
        .order_by(func.count().desc())
        .limit(20)
    )).mappings().all()

    org_overview_stmt = (
        select(
            Organization.id.label("id"), Organization.name.label("name"), Organization.code.label("code"),
            Organization.status.label("status"),
            func.count(func.distinct(Office.id)).label("offices"),
            func.count(func.distinct(Employee.id)).label("employees"),
        )
        .outerjoin(Office, and_(Office.organization_id == Organization.id, Office.deleted_at.is_(None)))
        .outerjoin(Employee, and_(Employee.organization_id == Organization.id, Employee.deleted_at.is_(None)))
        .where(Organization.deleted_at.is_(None))
        .group_by(Organization.id, Organization.name, Organization.code, Organization.status)
    )
    if selected_org_ids is not None:
        org_overview_stmt = org_overview_stmt.where(Organization.id.in_(selected_org_ids))
    org_overview_rows = (await db.execute(org_overview_stmt.order_by(Organization.name))).mappings().all()
    org_overview = []
    for row in org_overview_rows:
        # simple org attendance rate for kpi day
        o_emp_ids = [r[0] for r in (await db.execute(select(Employee.id).where(Employee.organization_id == row["id"], Employee.deleted_at.is_(None), Employee.id.in_(scoped_employee_ids(ctx))))).all()]
        o_rate = None
        if o_emp_ids:
            oc = await _dashboard_expected_counts(db, ctx, date_from=kpi_day, date_to=kpi_day, employee_ids=o_emp_ids)
            od = oc.get(kpi_day)
            if od and od["expected"]:
                o_rate = round((od["present"] + od["late"]) / od["expected"] * 100, 1)
        org_overview.append({
            "id": str(row["id"]), "name": row["name"], "code": row["code"], "status": row["status"],
            "employees": int(row["employees"] or 0), "offices": int(row["offices"] or 0),
            "attendance_rate": o_rate,
        })

    # Recent attendance activity (operational, not audit log)
    recent_events_stmt = (
        select(
            AttendanceEvent.id, AttendanceEvent.event_type, AttendanceEvent.event_timestamp,
            AttendanceEvent.biometric_status, AttendanceEvent.geofence_status,
            AttendanceRecord.attendance_status,
            Employee.full_name, Employee.employee_number, Employee.id.label("employee_id"),
            Office.name.label("office_name"), Office.id.label("office_id"),
        )
        .join(Employee, Employee.id == AttendanceEvent.employee_id)
        .outerjoin(AttendanceRecord, AttendanceRecord.id == AttendanceEvent.attendance_record_id)
        .outerjoin(Office, Office.id == AttendanceRecord.office_id)
        .where(
            AttendanceEvent.employee_id.in_(employee_scope),
            func.date(AttendanceEvent.event_timestamp) >= start,
            func.date(AttendanceEvent.event_timestamp) <= end,
        )
        .order_by(AttendanceEvent.event_timestamp.desc())
        .limit(12)
    )
    recent_rows = (await db.execute(recent_events_stmt)).all()
    recent_activity = []
    for r in recent_rows:
        recent_activity.append({
            "id": str(r.id),
            "event_type": r.event_type,
            "employee_name": r.full_name,
            "employee_number": r.employee_number,
            "employee_id": str(r.employee_id),
            "office_name": r.office_name,
            "office_id": str(r.office_id) if r.office_id else None,
            "status": r.attendance_status or r.biometric_status or r.geofence_status,
            "occurred_at": r.event_timestamp.isoformat() if r.event_timestamp else None,
        })

    system_health = [
        {
            "key": "offline_sync",
            "label": "Sinkronisasi dari perangkat",
            "status": "degraded" if pending_offline_sync > 0 else "operational",
            "detail": (
                f"{pending_offline_sync} batch masih memerlukan perhatian."
                if pending_offline_sync
                else "Tidak ada batch sinkronisasi yang memerlukan perhatian."
            ),
            "checked_at": generated_at,
            "source": "application",
        }
    ]

    command_center = await _dashboard_command_center(
        db, ctx,
        selected_org_ids=selected_org_ids, office_id=office_id,
        date_from=start, date_to=end, kpi_day=kpi_day,
    )
    client_service_overview = await _dashboard_client_service_overview(
        db, ctx,
        selected_org_ids=selected_org_ids,
        office_id=office_id,
        date_from=start,
        date_to=end,
        as_of=kpi_day,
    )
    action_queue = await _dashboard_action_queue(
        db,
        ctx,
        employee_scope=employee_scope,
        selected_org_ids=selected_org_ids,
        office_id=office_id,
        date_from=start,
        date_to=end,
        generated_at=generated_at,
        pending_biometrics=pending_biometrics,
    )

    return {
        "scope": _scope(ctx),
        "view": _dashboard_view(ctx),
        "generated_at": generated_at,
        "filters": {
            "organization_id": str(organization_id) if organization_id else None,
            "office_id": str(office_id) if office_id else None,
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
        },
        "time_contexts": {
            "snapshot": {
                "date": end.isoformat(),
                "label": "Snapshot kehadiran pada tanggal akhir filter",
            },
            "period": {
                "date_from": start.isoformat(),
                "date_to": end.isoformat(),
                "label": "Agregat sepanjang rentang tanggal terpilih",
            },
            "current": {
                "as_of": generated_at.isoformat(),
                "label": "Backlog dan status yang masih terbuka saat ini",
            },
            "inventory": {
                "as_of": generated_at.isoformat(),
                "label": "Inventaris personel dan struktur organisasi saat ini",
            },
        },
        "metric_definitions": DASHBOARD_METRIC_DEFINITIONS,
        "action_queue": action_queue,
        "cards": cards,
        "attendance": attendance,
        "attendance_distribution": [
            {"label": "Hadir", "value": int(kpi["present"]), "key": "present"},
            {"label": "Terlambat", "value": int(kpi["late"]), "key": "late"},
            {"label": "Tidak hadir", "value": int(kpi["absent"]), "key": "absent"},
            {"label": "Cuti", "value": int(kpi["on_leave"]), "key": "on_leave"},
            {"label": "Perlu review", "value": int(kpi["pending_review"]), "key": "pending"},
        ],
        "trends": trends,
        "office_performance": office_perf,
        "department_distribution": [dict(row) for row in dept_rows],
        "recent_activity": recent_activity,
        "organization_overview": org_overview,
        "client_service_overview": client_service_overview,
        "system_health": system_health,
        "command_center": command_center,
    }


async def attendance_evidence(
    db: AsyncSession, ctx: TenantContext, record_id: UUID
) -> dict[str, Any]:
    record = await get_record(db, ctx, record_id)

    events = (
        await db.execute(
            select(AttendanceEvent).where(
                AttendanceEvent.organization_id == ctx.organization_id,
                AttendanceEvent.attendance_record_id == record.id,
            ).order_by(AttendanceEvent.event_timestamp.asc())
        )
    ).scalars().all()
    breaks = (
        await db.execute(
            select(AttendanceBreak).where(
                AttendanceBreak.organization_id == ctx.organization_id,
                AttendanceBreak.attendance_record_id == record.id,
            ).order_by(AttendanceBreak.started_at.asc())
        )
    ).scalars().all()
    exceptions = (
        await db.execute(
            select(AttendanceException).where(
                AttendanceException.organization_id == ctx.organization_id,
                AttendanceException.attendance_record_id == record.id,
            ).order_by(AttendanceException.created_at.asc())
        )
    ).scalars().all()
    approvals = (
        await db.execute(
            select(AttendanceApproval).where(
                AttendanceApproval.organization_id == record.organization_id,
                AttendanceApproval.attendance_record_id == record.id,
            ).order_by(AttendanceApproval.created_at.desc())
        )
    ).scalars().all()
    audit = (
        await db.execute(
            select(AttendanceAuditLog).where(
                AttendanceAuditLog.organization_id == ctx.organization_id,
                AttendanceAuditLog.attendance_record_id == record.id,
            ).order_by(AttendanceAuditLog.created_at.desc()).limit(100)
        )
    ).scalars().all()

    safe_metadata = {
        key: record.verification_metadata.get(key)
        for key in ("biometric_status", "liveness_status", "geofence_status", "model_version")
        if key in (record.verification_metadata or {})
    }

    artifacts = await get_record_evidence_artifacts(db, record_id=record.id)
    evidence_artifacts = []
    for artifact in artifacts:
        try:
            access = await resolve_evidence_access(db, ctx, artifact)
            evidence_artifacts.append({
                "id": artifact.id,
                "attendance_record_id": artifact.attendance_record_id,
                "attendance_event_id": artifact.attendance_event_id,
                "artifact_type": artifact.artifact_type,
                "content_type": artifact.content_type,
                "byte_size": artifact.byte_size,
                "captured_at": artifact.captured_at,
                "server_received_at": artifact.server_received_at,
                "latitude": artifact.latitude,
                "longitude": artifact.longitude,
                "gps_accuracy_meters": artifact.gps_accuracy_meters,
                "office_name_snapshot": artifact.office_name_snapshot,
                "post_name_snapshot": artifact.post_name_snapshot,
                "retention_expires_at": artifact.retention_expires_at,
                "download_url": access.get("download_url"),
            })
        except Exception:
            # Do not fail the whole record view because one artifact is unavailable.
            continue

    return {
        "record_id": record.id,
        "employee_id": record.employee_id,
        "office_id": record.office_id,
        "attendance_date": record.attendance_date,
        "attendance_status": record.attendance_status,
        "approval_status": record.approval_status,
        "schedule_id": record.schedule_id,
        "shift_id": record.shift_id,
        "scheduled_check_in": record.scheduled_check_in,
        "scheduled_check_out": record.scheduled_check_out,
        "actual_check_in": record.actual_check_in,
        "actual_check_out": record.actual_check_out,
        "late_minutes": record.late_minutes,
        "early_departure_minutes": record.early_departure_minutes,
        "actual_work_minutes": record.actual_work_minutes,
        "overtime_minutes": record.overtime_minutes,
        "verification_metadata": safe_metadata,
        "policy_snapshot": record.policy_snapshot or {},
        "events": [
            {
                "id": str(event.id),
                "event_type": event.event_type,
                "event_timestamp": event.event_timestamp.isoformat(),
                "device_timestamp": event.device_timestamp.isoformat() if event.device_timestamp else None,
                "geofence_status": event.geofence_status,
                "geofence_result": {
                    key: (event.geofence_result or {}).get(key)
                    for key in ("status", "distance_meters", "allowed_radius_meters", "gps_accuracy_meters", "reason")
                },
                "biometric_status": event.biometric_status,
                "source": event.source,
                "sync_status": event.sync_status,
                "rejection_reason": event.rejection_reason,
            }
            for event in events
        ],
        "breaks": [
            {
                "id": str(item.id),
                "started_at": item.started_at.isoformat(),
                "ended_at": item.ended_at.isoformat() if item.ended_at else None,
                "duration_minutes": item.duration_minutes,
                "status": item.status,
            }
            for item in breaks
        ],
        "exceptions": [
            {
                "id": str(item.id),
                "code": item.code,
                "severity": item.severity,
                "status": item.status,
                "details": item.details,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in exceptions
        ],
        "approvals": [
            {
                "id": str(item.id),
                "approval_level": item.approval_level,
                "decision": item.decision,
                "comments": item.comments,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in approvals
        ],
        "audit": [
            {
                "id": str(item.id),
                "action": item.action,
                "decision": item.decision,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in audit
        ],
        "evidence_artifacts": evidence_artifacts,
    }


async def list_sync_batches(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    employee_id: UUID | None = None,
    processing_status: str | None = None,
    received_from: datetime | None = None,
    received_to: datetime | None = None,
) -> tuple[list[AttendanceSyncBatch], int]:
    stmt = select(AttendanceSyncBatch).where(
        AttendanceSyncBatch.employee_id.in_(scoped_employee_ids(ctx))
    )
    if employee_id:
        stmt = stmt.where(AttendanceSyncBatch.employee_id == employee_id)
    if processing_status:
        stmt = stmt.where(AttendanceSyncBatch.processing_status == processing_status)
    if received_from:
        stmt = stmt.where(AttendanceSyncBatch.received_at >= received_from)
    if received_to:
        stmt = stmt.where(AttendanceSyncBatch.received_at <= received_to)
    stmt = stmt.order_by(AttendanceSyncBatch.received_at.desc())
    return await paginate(db, stmt, page, page_size)


async def global_approval_history(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    employee_id: UUID | None = None,
    decision: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[AttendanceApproval], int]:
    stmt = (
        select(AttendanceApproval)
        .join(AttendanceRecord, AttendanceRecord.id == AttendanceApproval.attendance_record_id)
        .where(AttendanceRecord.employee_id.in_(scoped_employee_ids(ctx)))
    )
    if employee_id:
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
    if decision:
        stmt = stmt.where(AttendanceApproval.decision == decision)
    if date_from:
        stmt = stmt.where(AttendanceRecord.attendance_date >= date_from)
    if date_to:
        stmt = stmt.where(AttendanceRecord.attendance_date <= date_to)
    stmt = stmt.order_by(AttendanceApproval.created_at.desc())
    return await paginate(db, stmt, page, page_size)


def _metric_columns():
    from app.phase6.overtime_evidence import overlap_exists

    # Keep conflicting records as evidence, out of totals until reconciliation.
    conflict = overlap_exists()
    effective_work = case((conflict, 0), else_=AttendanceRecord.actual_work_minutes)
    effective_overtime = case((conflict, 0), else_=AttendanceRecord.overtime_minutes)
    return [
        func.count().label("total"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "present", 1), else_=0)), 0).label("present"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "late", 1), else_=0)), 0).label("late"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "pending_review", 1), else_=0)), 0).label("pending_review"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "rejected", 1), else_=0)), 0).label("rejected"),
        func.coalesce(func.sum(case((AttendanceRecord.approval_status == "approved", 1), else_=0)), 0).label("approved"),
        func.coalesce(func.sum(case((AttendanceRecord.early_departure_minutes > 0, 1), else_=0)), 0).label("early_departures"),
        func.coalesce(func.sum(case((effective_overtime > 0, 1), else_=0)), 0).label("overtime_entries"),
        func.coalesce(func.sum(effective_work), 0).label("work_minutes"),
        func.coalesce(func.sum(effective_overtime), 0).label("overtime_minutes"),
        func.coalesce(func.sum(AttendanceRecord.late_minutes), 0).label("late_minutes_total"),
    ]


async def _absence_count(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date,
    date_to: date,
) -> int:
    employees = (
        await db.execute(
            select(Employee.id, Employee.organization_id).where(
                Employee.id.in_(scoped_employee_ids(ctx)),
                Employee.status == "active",
                Employee.employment_status == "active",
            )
        )
    ).all()
    if not employees:
        return 0

    org_ids = sorted({row.organization_id for row in employees})
    holidays = set(
        (
            await db.execute(
                select(CompanyHoliday.holiday_date).where(
                    CompanyHoliday.organization_id.in_(org_ids),
                    CompanyHoliday.status == "active",
                    CompanyHoliday.holiday_date >= date_from,
                    CompanyHoliday.holiday_date <= date_to,
                )
            )
        ).scalars().all()
    )
    leave_rows = (
        await db.execute(
            select(LeaveAbsence.employee_id, LeaveAbsence.start_date, LeaveAbsence.end_date).where(
                LeaveAbsence.organization_id.in_(org_ids),
                LeaveAbsence.status == "approved",
                LeaveAbsence.start_date <= date_to,
                LeaveAbsence.end_date >= date_from,
            )
        )
    ).all()
    leave_by_employee: dict[UUID, list[tuple[date, date]]] = defaultdict(list)
    for row in leave_rows:
        leave_by_employee[row.employee_id].append((row.start_date, row.end_date))

    recorded: dict[UUID, set[date]] = defaultdict(set)
    record_rows = (
        await db.execute(
            select(AttendanceRecord.employee_id, AttendanceRecord.attendance_date).where(
                AttendanceRecord.employee_id.in_(scoped_employee_ids(ctx)),
                AttendanceRecord.attendance_date >= date_from,
                AttendanceRecord.attendance_date <= date_to,
                AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
            )
        )
    ).all()
    for row in record_rows:
        if row.attendance_date:
            recorded[row.employee_id].add(row.attendance_date)

    absent = 0
    current = date_from
    while current <= date_to:
        if current.weekday() < 5 and current not in holidays:
            for employee_id, _ in employees:
                on_leave = any(start <= current <= end for start, end in leave_by_employee.get(employee_id, []))
                if not on_leave and current not in recorded.get(employee_id, set()):
                    absent += 1
        current += timedelta(days=1)
    return absent


async def report_payload(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date,
    date_to: date,
    group_by: str,
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    department_id: UUID | None = None,
    employee_id: UUID | None = None,
    attendance_status: str | None = None,
    approval_status: str | None = None,
    include_detail: bool = False,
    selected_people: set[UUID] | None = None,
    selected_sites: set[UUID] | None = None,
) -> dict[str, Any]:
    if organization_id and not ctx.can_access_organization(organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    if office_id and not ctx.is_client_viewer:
        office = await db.get(Office, office_id)
        if office is None or office.deleted_at is not None or not ctx.can_read_report_office(
            office.organization_id, office_id
        ):
            raise ForbiddenError("Office is outside your scope")
    if department_id:
        department = await db.get(Department, department_id)
        if (
            department is None
            or department.deleted_at is not None
            or not ctx.can_access_organization(department.organization_id)
        ):
            raise ForbiddenError("Department is outside your scope")
    if employee_id:
        scoped = await db.scalars(
            report_employee_ids(ctx).where(Employee.id == employee_id)
        )
        if scoped.first() is None:
            raise ForbiddenError("Employee is outside your scope")

    office_ids = {office_id} if office_id else None
    if not ctx.organization_wide_reports and not ctx.is_client_viewer:
        allowed = ctx.report_office_ids
        office_ids = allowed if office_ids is None else office_ids & allowed

    if selected_sites is not None:
        office_ids = selected_sites if office_ids is None else office_ids & selected_sites
    record_scope = AttendanceRecord.employee_id.in_(report_employee_ids(ctx))
    if selected_people is not None:
        record_scope = and_(record_scope, AttendanceRecord.employee_id.in_(selected_people))
    if ctx.is_client_viewer:
        from app.client_portal.service import _client_contract_scope, ambiguous_duty
        today = local_today()
        company, scope = await _client_contract_scope(db, ctx, today=today)
        if office_id and office_id not in scope:
            raise ForbiddenError("Lokasi di luar kontrak")
        office_ids = {office_id} if office_id else set(scope)
        # Only records linked to an assignment in the contracted service and period.
        record_scope = select(RosterAssignment.id).join(
            ClientServiceContract, and_(
                ClientServiceContract.office_id == RosterAssignment.office_id,
                ClientServiceContract.service_line == RosterAssignment.service_line,
                ClientServiceContract.organization_id == RosterAssignment.organization_id,
            ),
        ).where(
            ~ambiguous_duty(company.id),
            RosterAssignment.attendance_record_id == AttendanceRecord.id,
            RosterAssignment.status.in_(("assigned", "checked_in", "checked_out", "completed")),
            or_(*(and_(RosterAssignment.office_id == office, RosterAssignment.service_line.in_(lines))
                  for office, lines in scope.items())),
            RosterAssignment.employee_id == AttendanceRecord.employee_id,
            RosterAssignment.office_id == AttendanceRecord.office_id,
            RosterAssignment.duty_date == AttendanceRecord.attendance_date,
            AttendanceRecord.organization_id == ctx.organization_id,
            RosterAssignment.organization_id == ctx.organization_id,
            ClientServiceContract.client_company_id == company.id,
            ClientServiceContract.status == "active",
            ClientServiceContract.start_date <= AttendanceRecord.attendance_date,
            or_(ClientServiceContract.end_date.is_(None), ClientServiceContract.end_date >= today),
        ).exists()

    if group_by == "day":
        key_col = func.to_char(AttendanceRecord.attendance_date, "YYYY-MM-DD")
        label_col = key_col
    elif group_by == "month":
        key_col = func.to_char(AttendanceRecord.attendance_date, "YYYY-MM")
        label_col = key_col
    elif group_by == "employee":
        key_col = func.cast(AttendanceRecord.employee_id, String)
        label_col = func.concat(Employee.full_name, " (", Employee.employee_number, ")")
    elif group_by == "department":
        key_col = func.coalesce(func.cast(Department.id, String), "unassigned")
        label_col = func.coalesce(Department.name, "Unassigned")
    elif group_by == "office":
        key_col = func.coalesce(func.cast(Office.id, String), "unassigned")
        label_col = func.coalesce(Office.name, "Unassigned")
    elif group_by == "status":
        key_col = AttendanceRecord.attendance_status
        label_col = AttendanceRecord.attendance_status
    else:
        raise ValidationError("Unsupported group_by value")

    stmt = (
        select(key_col.label("key"), label_col.label("label"), *_metric_columns())
        .join(Employee, Employee.id == AttendanceRecord.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Office, Office.id == AttendanceRecord.office_id)
        .where(
            record_scope,
            AttendanceRecord.attendance_date >= date_from,
            AttendanceRecord.attendance_date <= date_to,
        )
        .group_by(key_col, label_col)
        .order_by(label_col.asc())
    )
    if organization_id:
        stmt = stmt.where(AttendanceRecord.organization_id == organization_id)
    if office_ids is not None:
        stmt = stmt.where(AttendanceRecord.office_id.in_(office_ids))
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    if employee_id:
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
    if attendance_status:
        stmt = stmt.where(AttendanceRecord.attendance_status == attendance_status)
    if approval_status:
        stmt = stmt.where(AttendanceRecord.approval_status == approval_status)

    rows = (await db.execute(stmt)).mappings().all()
    metric_keys = [
        "total", "present", "late", "pending_review", "rejected", "approved",
        "early_departures", "overtime_entries", "work_minutes", "overtime_minutes",
        "late_minutes_total",
    ]
    report_rows = []
    summary: dict[str, int | float | None] = {key: 0 for key in metric_keys}
    for row in rows:
        metrics = {key: int(row[key] or 0) for key in metric_keys}
        if ctx.is_client_viewer:
            metrics = {key: value for key, value in metrics.items()
                       if key in {"total", "present", "late", "pending_review"}}
        for key in metrics:
            summary[key] = (summary[key] or 0) + metrics[key]
        report_rows.append(
            {
                "key": str(row["key"]),
                "label": str(row["label"]),
                "metrics": {
                    **metrics,
                    "average_late_minutes": round(
                        metrics.get("late_minutes_total", 0) / metrics["late"], 1
                    ) if metrics["late"] else 0,
                },
            }
        )
    summary["average_late_minutes"] = round(
        summary["late_minutes_total"] / summary["late"], 1
    ) if summary["late"] else 0

    for row in report_rows:
        values = row["metrics"]
        values["total_present"] = values["present"] + values["late"]
    summary["total_present"] = summary["present"] + summary["late"]
    summary["punctuality_rate"] = (
        round(100 * summary["present"] / summary["total_present"], 1) if summary["total_present"] else None
    )
    if ctx.is_client_viewer:
        keys = {"total", "total_present", "present", "late", "pending_review"}
        for row in report_rows:
            row["metrics"] = {k: v for k, v in row["metrics"].items() if k in keys}
        return {
            "group_by": group_by, "date_from": date_from, "date_to": date_to, "rows": report_rows,
            "summary": {k: v for k, v in summary.items() if k in keys or k == "punctuality_rate"},
            "metric_definitions": {"total": "Catatan tertaut ke penugasan dalam kontrak aktif"},
            "generated_at": datetime.now(timezone.utc), "aggregate_only": True,
        }

    # Authorize the actor today, then scope each duty by its historical site.
    # Filtering by the employee's current primary site erases transfers and exits.
    expected_employee_stmt = report_employee_ids(ctx)
    if selected_people is not None:
        expected_employee_stmt = expected_employee_stmt.where(Employee.id.in_(selected_people))
    if organization_id:
        expected_employee_stmt = expected_employee_stmt.where(Employee.organization_id == organization_id)
    if department_id:
        expected_employee_stmt = expected_employee_stmt.where(
            Employee.department_id == department_id
        )
    if employee_id:
        expected_employee_stmt = expected_employee_stmt.where(Employee.id == employee_id)
    from app.phase6.summary_roster import roster_coverage

    locations = select(Office.id).where(Office.deleted_at.is_(None))
    if organization_id:
        locations = locations.where(Office.organization_id == organization_id)
    if not ctx.is_super_admin:
        locations = locations.where(Office.organization_id.in_(ctx.organization_ids))
    if office_ids is not None:
        locations = locations.where(Office.id.in_(office_ids))
    assignments = [] if include_detail and report_permissions(ctx)["reports.personal_detail"] else None
    coverage, _, _, _ = await roster_coverage(
        db, expected_employee_stmt, locations.correlate(None),
        date_from, date_to, local_now(), None, include_calendar=True, detail_rows=assignments,
    )
    summary["on_leave"] = sum(day["on_leave"] for day in coverage.values())
    summary["expected"] = sum(day["scheduled"] for day in coverage.values()) - summary["on_leave"]
    summary["absent"] = sum(day["absent"] for day in coverage.values())
    attended = sum(day["present"] for day in coverage.values())
    summary["attendance_rate"] = (
        round(100 * attended / summary["expected"], 1)
        if summary["expected"] and not attendance_status and not approval_status else None
    )
    detail = None
    if assignments is not None:
        from app.phase6.report_detail import personal_views
        detail = await personal_views(db, stmt, assignments, date_from, date_to,
                                      bool(attendance_status or approval_status), ctx=ctx)
        if not report_permissions(ctx)["reports.payroll"]:
            for entry in detail["entries"]:
                entry.pop("payroll", None)
    return {
        "detail": detail,
        "group_by": group_by,
        "date_from": date_from,
        "date_to": date_to,
        "rows": report_rows,
        "summary": summary,
        "metric_definitions": {
            "attendance_rate": "Penugasan hadir dibagi kewajiban dari shift atau kalender tetap setelah izin disetujui. Tidak dihitung saat status difilter.",
            "total_present": "Tepat waktu ditambah terlambat.",
            "punctuality_rate": "Tepat waktu dibagi total hadir.",
            "average_late_minutes": "Total menit terlambat dibagi kejadian terlambat.",
        },
        "generated_at": datetime.now(timezone.utc),
    }


def _effective_status(*, status: str, effective_from: date | None, effective_until: date | None, today: date) -> str:
    if status in {"archived", "inactive"}:
        return status
    if effective_from and today < effective_from:
        return "upcoming"
    if effective_until and today > effective_until:
        return "expired"
    return "active" if status == "active" else status


async def schedule_policy_overview_payload(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    organization_id: UUID | None = None,
    status_filter: str | None = None,
    effective_on: date | None = None,
) -> dict[str, Any]:
    roles = set(ctx.roles)
    if not (ctx.is_super_admin or roles & MANAGEMENT_ROLES or AUDITOR in roles):
        raise ForbiddenError("You do not have access to schedule and policy overview")
    if organization_id and not ctx.can_access_organization(organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    today = effective_on or datetime.now(timezone.utc).date()
    soon = today + timedelta(days=30)

    org_stmt = select(Organization).where(Organization.deleted_at.is_(None))
    if not ctx.is_super_admin:
        # Non-super admins only ever see organizations they can access.
        org_stmt = org_stmt.where(Organization.id.in_(ctx.organization_ids))
    if organization_id:
        org_stmt = org_stmt.where(Organization.id == organization_id)
    orgs = (await db.scalars(org_stmt.order_by(Organization.name))).all()
    org_ids = [o.id for o in orgs]
    org_by_id = {o.id: o for o in orgs}

    def _empty_counts() -> dict[str, int]:
        return {
            "schedules_total": 0, "schedules_active": 0, "schedules_expiring_30d": 0,
            "shifts_total": 0, "shifts_active": 0,
            "rotations_total": 0, "rotations_active": 0, "rotations_expiring_30d": 0,
            "policies_total": 0, "policies_active": 0, "policies_expiring_30d": 0,
            "offices_without_effective_policy": 0,
        }

    counts_by_org: dict[UUID, dict[str, int]] = {oid: _empty_counts() for oid in org_ids}
    flags: list[dict[str, Any]] = []

    def _add_flag(*, key: str, severity: str, org_id: UUID, resource_type: str, resource_id: UUID | None, resource_name: str, scope_label: str, eff: str, message: str) -> None:
        org = org_by_id.get(org_id)
        if not org:
            return
        flags.append({
            "key": key, "severity": severity, "organization_id": org_id,
            "organization_name": org.name, "resource_type": resource_type,
            "resource_id": resource_id, "resource_name": resource_name,
            "scope_label": scope_label, "effective_status": eff, "message": message,
        })

    # Schedules
    if org_ids:
        sched_rows = (await db.scalars(select(WorkSchedule).where(WorkSchedule.organization_id.in_(org_ids)))).all()
        for s in sched_rows:
            c = counts_by_org.get(s.organization_id)
            if not c:
                continue
            eff = _effective_status(status=s.status, effective_from=s.effective_from, effective_until=s.effective_until, today=today)
            c["schedules_total"] += 1
            if eff == "active":
                c["schedules_active"] += 1
            if s.status == "active" and s.effective_until and today <= s.effective_until <= soon:
                c["schedules_expiring_30d"] += 1
                _add_flag(key="schedule_expiring", severity="warning", org_id=s.organization_id, resource_type="schedule", resource_id=s.id, resource_name=s.name, scope_label="Organisasi", eff=eff, message=f"Jadwal akan kedaluwarsa pada {s.effective_until.isoformat()}.")

    # Shifts
    if org_ids:
        shift_rows = (await db.scalars(select(Shift).where(Shift.organization_id.in_(org_ids), Shift.office_id.is_not(None)))).all()
        for sh in shift_rows:
            c = counts_by_org.get(sh.organization_id)
            if not c:
                continue
            eff = "active" if sh.status == "active" else sh.status
            c["shifts_total"] += 1
            if sh.status == "active":
                c["shifts_active"] += 1

    # Rotations
    if org_ids:
        rot_rows = (await db.scalars(select(ShiftRotation).where(ShiftRotation.organization_id.in_(org_ids)))).all()
        for r in rot_rows:
            c = counts_by_org.get(r.organization_id)
            if not c:
                continue
            eff = _effective_status(status=r.status, effective_from=r.effective_from, effective_until=r.effective_until, today=today)
            c["rotations_total"] += 1
            if eff == "active":
                c["rotations_active"] += 1
            if r.status == "active" and r.effective_until and today <= r.effective_until <= soon:
                c["rotations_expiring_30d"] += 1
                _add_flag(key="rotation_expiring", severity="warning", org_id=r.organization_id, resource_type="rotation", resource_id=r.id, resource_name=r.name, scope_label="Organisasi", eff=eff, message=f"Rotasi akan kedaluwarsa pada {r.effective_until.isoformat()}.")

    # Policies + office coverage
    policies_by_org: dict[UUID, list[AttendancePolicy]] = {oid: [] for oid in org_ids}
    if org_ids:
        pol_rows = (await db.scalars(select(AttendancePolicy).where(AttendancePolicy.organization_id.in_(org_ids)))).all()
        for p in pol_rows:
            policies_by_org.setdefault(p.organization_id, []).append(p)
            c = counts_by_org.get(p.organization_id)
            if not c:
                continue
            eff = _effective_status(status=p.status, effective_from=p.effective_from, effective_until=p.effective_until, today=today)
            c["policies_total"] += 1
            if eff == "active":
                c["policies_active"] += 1
            if p.status == "active" and p.effective_until and today <= p.effective_until <= soon:
                c["policies_expiring_30d"] += 1
            scope = "Semua kantor" if p.office_id is None else "Kantor tertentu"
            if eff == "active":
                if not p.geofence_required:
                    _add_flag(key="policy_geofence_off", severity="warning", org_id=p.organization_id, resource_type="policy", resource_id=p.id, resource_name=p.name, scope_label=scope, eff=eff, message="Geofence tidak wajib; verifikasi lokasi check-in bisa lemah.")
                if not p.biometric_required:
                    _add_flag(key="policy_biometric_off", severity="warning", org_id=p.organization_id, resource_type="policy", resource_id=p.id, resource_name=p.name, scope_label=scope, eff=eff, message="Biometrik tidak wajib; risiko penyalahgunaan identitas lebih tinggi.")
                if p.allow_offline_submission:
                    _add_flag(key="policy_offline_on", severity="info", org_id=p.organization_id, resource_type="policy", resource_id=p.id, resource_name=p.name, scope_label=scope, eff=eff, message="Pengajuan offline diizinkan; pastikan proses sinkronisasi dan audit dipantau.")
                if not p.require_supervisor_approval and not p.require_hr_approval:
                    _add_flag(key="policy_no_approval", severity="warning", org_id=p.organization_id, resource_type="policy", resource_id=p.id, resource_name=p.name, scope_label=scope, eff=eff, message="Tidak ada approval supervisor/HR; koreksi dan pengecualian perlu kontrol tambahan.")
            if p.status == "active" and p.effective_until and today <= p.effective_until <= soon:
                _add_flag(key="policy_expiring", severity="warning", org_id=p.organization_id, resource_type="policy", resource_id=p.id, resource_name=p.name, scope_label=scope, eff=eff, message=f"Kebijakan akan kedaluwarsa pada {p.effective_until.isoformat()}.")

    # Office coverage: active offices without effective policy (org-wide or office-specific)
    if org_ids:
        office_rows = (await db.scalars(select(Office).where(Office.organization_id.in_(org_ids), Office.deleted_at.is_(None), Office.status == "active"))).all()
        for o in office_rows:
            c = counts_by_org.get(o.organization_id)
            if not c:
                continue
            pols = policies_by_org.get(o.organization_id, [])
            has_effective = any(
                p.status == "active" and p.effective_from <= today <= p.effective_until and (p.office_id is None or p.office_id == o.id)
                for p in pols
            )
            if not has_effective:
                c["offices_without_effective_policy"] += 1
                _add_flag(key="office_no_policy", severity="critical", org_id=o.organization_id, resource_type="office", resource_id=o.id, resource_name=o.name, scope_label=o.name, eff="expired", message="Kantor tidak memiliki kebijakan absensi aktif yang berlaku hari ini.")

    # Status filter for flags/count presentation? Keep counts full, filter flags by effective status when requested.
    if status_filter:
        status_map = {"aktif": "active", "active": "active", "akan_berlaku": "upcoming", "upcoming": "upcoming", "kedaluwarsa": "expired", "expired": "expired", "arsip": "archived", "archived": "archived", "inactive": "inactive"}
        want = status_map.get(status_filter.lower())
        if want:
            flags = [f for f in flags if f["effective_status"] == want]

    # Severity ordering
    sev_rank = {"critical": 0, "warning": 1, "info": 2}
    flags.sort(key=lambda f: (sev_rank.get(f["severity"], 9), f["organization_name"], f["resource_type"], f["resource_name"]))

    organizations = []
    for org in orgs:
        c = counts_by_org.get(org.id, _empty_counts())
        organizations.append({
            "organization_id": org.id,
            "organization_name": org.name,
            "organization_code": org.code,
            "organization_status": org.status,
            "service_type": org.service_type,
            **c,
        })

    summary = _empty_counts()
    for c in counts_by_org.values():
        for k in summary:
            summary[k] += c[k]

    return {
        "as_of": datetime.now(timezone.utc),
        "effective_on": today,
        "organization_id": organization_id,
        "summary": summary,
        "organizations": organizations,
        "flags": flags[:200],
    }


async def governance_report_payload(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    organization_id: UUID | None = None,
) -> dict[str, Any]:
    if not ctx.is_super_admin:
        raise ForbiddenError("Super admin access is required for the governance report")
    if organization_id:
        ctx.assert_org_access(organization_id)

    now = datetime.now(timezone.utc)
    retention_deadline = now + timedelta(days=7)
    settings = get_settings()

    organization_stmt = select(
        func.count(Organization.id).label("total"),
        func.coalesce(
            func.sum(case((Organization.selfie_retention_configured.is_(True), 1), else_=0)),
            0,
        ).label("custom_policy"),
    ).where(Organization.deleted_at.is_(None))
    if organization_id:
        organization_stmt = organization_stmt.where(Organization.id == organization_id)
    organization_stats = (await db.execute(organization_stmt)).mappings().one()
    organizations_total = int(organization_stats["total"] or 0)
    organizations_with_custom_policy = int(organization_stats["custom_policy"] or 0)

    account_stmt = select(
        func.count(User.id).label("total"),
        func.coalesce(func.sum(case((User.is_active.is_(True), 1), else_=0)), 0).label("active"),
    ).where(User.deleted_at.is_(None))
    if organization_id:
        account_stmt = account_stmt.where(User.organization_id == organization_id)
    account_stats = (await db.execute(account_stmt)).mappings().one()

    role_grants_stmt = (
        select(Role.name, func.count(UserRole.id))
        .join(UserRole, UserRole.role_id == Role.id)
        .join(User, User.id == UserRole.user_id)
        .group_by(Role.name)
    )
    if organization_id:
        role_grants_stmt = role_grants_stmt.where(
            or_(
                UserRole.organization_id == organization_id,
                and_(
                    UserRole.organization_id.is_(None),
                    User.organization_id == organization_id,
                ),
            )
        )
    role_grants_by_role = {
        str(role_name): int(grant_count)
        for role_name, grant_count in (await db.execute(role_grants_stmt)).all()
    }

    evidence_stmt = select(
        func.count(AttendanceEvidenceArtifact.id).label("total"),
        func.coalesce(func.sum(AttendanceEvidenceArtifact.byte_size), 0).label("total_bytes"),
        func.coalesce(
            func.sum(case((
                AttendanceEvidenceArtifact.retention_expires_at.is_(None), 1,
            ), else_=0)),
            0,
        ).label("missing_expiry"),
        func.coalesce(
            func.sum(case((
                AttendanceEvidenceArtifact.retention_expires_at <= now, 1,
            ), else_=0)),
            0,
        ).label("expired"),
        func.coalesce(
            func.sum(case((
                and_(
                    AttendanceEvidenceArtifact.retention_expires_at > now,
                    AttendanceEvidenceArtifact.retention_expires_at <= retention_deadline,
                ),
                1,
            ), else_=0)),
            0,
        ).label("expiring_soon"),
    )
    if organization_id:
        evidence_stmt = evidence_stmt.where(
            AttendanceEvidenceArtifact.organization_id == organization_id
        )
    evidence_stats = (await db.execute(evidence_stmt)).mappings().one()

    storage_backend_stmt = select(
        AttendanceEvidenceArtifact.storage_backend,
        func.count(AttendanceEvidenceArtifact.id),
    ).group_by(AttendanceEvidenceArtifact.storage_backend)
    if organization_id:
        storage_backend_stmt = storage_backend_stmt.where(
            AttendanceEvidenceArtifact.organization_id == organization_id
        )
    backend_counts = {
        str(backend): int(count)
        for backend, count in (await db.execute(storage_backend_stmt)).all()
    }

    template_stmt = select(
        func.coalesce(
            func.sum(case((BiometricTemplate.template_status == "active", 1), else_=0)),
            0,
        ).label("active"),
        func.coalesce(
            func.sum(case((BiometricTemplate.template_status == "expired", 1), else_=0)),
            0,
        ).label("expired"),
        func.coalesce(
            func.sum(case((
                and_(
                    BiometricTemplate.template_status == "active",
                    BiometricTemplate.expires_at <= now,
                ),
                1,
            ), else_=0)),
            0,
        ).label("active_past_expiry"),
        func.coalesce(
            func.sum(case((
                and_(
                    BiometricTemplate.template_status == "active",
                    BiometricTemplate.expires_at.is_(None),
                ),
                1,
            ), else_=0)),
            0,
        ).label("active_without_expiry"),
    )
    if organization_id:
        template_stmt = template_stmt.where(
            BiometricTemplate.organization_id == organization_id
        )
    template_stats = (await db.execute(template_stmt)).mappings().one()

    enrollment_stmt = select(func.count(FaceEnrollmentSession.id)).where(
        FaceEnrollmentSession.status == "pending_approval"
    )
    if organization_id:
        enrollment_stmt = enrollment_stmt.where(
            FaceEnrollmentSession.organization_id == organization_id
        )
    pending_enrollments = int((await db.scalar(enrollment_stmt)) or 0)

    return {
        "as_of": now,
        "organization_id": organization_id,
        "access": {
            "total_accounts": int(account_stats["total"] or 0),
            "active_accounts": int(account_stats["active"] or 0),
            "inactive_accounts": max(
                0, int(account_stats["total"] or 0) - int(account_stats["active"] or 0)
            ),
            "role_grants_by_role": role_grants_by_role,
        },
        "retention_policies": {
            "organizations_total": organizations_total,
            "organizations_with_custom_policy": organizations_with_custom_policy,
            "organizations_using_global_default": max(
                0, organizations_total - organizations_with_custom_policy
            ),
            "global_retention_days": settings.attendance_evidence_retention_days,
        },
        "attendance_evidence": {
            "enabled": settings.attendance_evidence_enabled,
            "storage_backend": await active_storage_backend(db),
            "total_artifacts": int(evidence_stats["total"] or 0),
            "total_bytes": int(evidence_stats["total_bytes"] or 0),
            "expired_pending_prune": int(evidence_stats["expired"] or 0),
            "expiring_within_7_days": int(evidence_stats["expiring_soon"] or 0),
            "missing_expiry": int(evidence_stats["missing_expiry"] or 0),
            "by_storage_backend": backend_counts,
        },
        "biometrics": {
            "pending_enrollments": pending_enrollments,
            "active_templates": int(template_stats["active"] or 0),
            "expired_templates": int(template_stats["expired"] or 0),
            "active_templates_past_expiry": int(template_stats["active_past_expiry"] or 0),
            "active_templates_without_expiry": int(template_stats["active_without_expiry"] or 0),
        },
    }


async def resolve_exception(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    exception_id: UUID,
    status: str,
    note: str | None,
) -> AttendanceException:
    ctx.assert_read_only()
    item = await db.scalar(
        select(AttendanceException).where(
            AttendanceException.id == exception_id,
            AttendanceException.organization_id == ctx.organization_id,
        )
    )
    if item is None:
        raise NotFoundError("Attendance exception not found")
    if item.employee_id not in set((await db.execute(scoped_employee_ids(ctx))).scalars().all()):
        raise ForbiddenError("Attendance exception is outside your scope")
    before = {"status": item.status}
    item.status = status
    item.resolved_by = ctx.user.id
    item.resolved_at = datetime.now(timezone.utc)
    await log_audit(
        db, ctx,
        action="attendance.exception_resolved",
        resource_type="attendance_exception",
        resource_id=item.id,
        before=before,
        after={"status": item.status, "note": note},
    )
    await db.flush()
    return item


async def list_users(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    work_office_id: UUID | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    service_line: str | None = None,
    device_bound: bool | None = None,
    access_scope: str | None = None,
    last_login: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    legacy_device = select(UserDevice.id).where(
        UserDevice.user_id == User.id, UserDevice.organization_id == User.organization_id, UserDevice.status == "active",
    ).exists()
    verified_device = select(PersonalBinding.id).where(
        PersonalBinding.user_id == User.id, PersonalBinding.organization_id == User.organization_id,
        PersonalBinding.state == "active",
    ).exists()
    active_device = case((User.binding_migrated_at.is_(None), legacy_device), else_=verified_device)
    employee_match = select(Employee.id).where(
        Employee.user_id == User.id, Employee.organization_id == User.organization_id, Employee.deleted_at.is_(None),
    )
    stmt = select(User, active_device.label("device_bound")).where(User.deleted_at.is_(None)).order_by(User.created_at.desc(), User.id)
    if device_bound is not None:
        stmt = stmt.where(active_device if device_bound else ~active_device)
    for requested_office in {office_id, work_office_id} - {None}:
        office = await db.get(Office, requested_office)
        if not office or office.deleted_at:
            raise NotFoundError("Office not found")
        if not ctx.can_access_office(office.organization_id, office.id):
            raise ForbiddenError("Office is outside your scope")
    placement_match = employee_match
    if service_line:
        placement_match = placement_match.where(Employee.service_line == service_line)
    if work_office_id:
        placement_match = placement_match.join(EmployeeOffice, and_(
            EmployeeOffice.employee_id == Employee.id,
            EmployeeOffice.organization_id == Employee.organization_id,
            EmployeeOffice.office_id == work_office_id,
        ))
    if service_line or work_office_id:
        stmt = stmt.where(placement_match.exists())
    if last_login == "unrecorded":
        stmt = stmt.where(User.last_login_at.is_(None))
    elif last_login:
        stmt = stmt.where(User.last_login_at <= datetime.now(timezone.utc) - timedelta(days=int(last_login)))
    if access_scope:
        organization_role = select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
            UserRole.user_id == User.id, UserRole.office_id.is_(None),
            Role.name.in_((SUPER_ADMIN, HR_ADMIN, AUDITOR)),
        ).exists()
        site_count = select(func.count(func.distinct(UserRole.office_id))).where(
            UserRole.user_id == User.id, UserRole.office_id.is_not(None),
        ).scalar_subquery()
        if access_scope == "organization":
            stmt = stmt.where(organization_role)
        else:
            stmt = stmt.where(~organization_role, site_count == 1 if access_scope == "single_site" else site_count > 1)
    org_ids = accessible_organization_ids(ctx)
    if org_ids is not None:
        stmt = stmt.where(User.organization_id.in_(org_ids))
    if organization_id:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Cross-organization access is not allowed")
        stmt = stmt.where(User.organization_id == organization_id)
    if office_id:
        stmt = stmt.where(
            User.id.in_(
                select(UserRole.user_id).where(UserRole.office_id == office_id)
            )
        )
    if search:
        search = search.strip()
        stmt = stmt.where(or_(
            User.email.icontains(search, autoescape=True), User.full_name.icontains(search, autoescape=True),
            employee_match.where(or_(Employee.employee_number.icontains(search, autoescape=True),
                                     Employee.full_name.icontains(search, autoescape=True))).exists(),
        ))
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if role:
        stmt = stmt.where(
            User.id.in_(
                select(UserRole.user_id)
                .join(Role, Role.id == UserRole.role_id)
                .where(Role.name == role)
            )
        )
    total = int(await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
    results = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()
    rows = [row for row, _ in results]
    user_ids = [row.id for row in rows]
    org_name_map = {r.id: r.name for r in (await db.execute(select(Organization.id, Organization.name).where(Organization.id.in_({u.organization_id for u in rows})))).all()} if rows else {}
    employees = {
        row.user_id: (row.id, row.employee_number, row.full_name, row.service_line)
        for row in (
            await db.execute(
                select(
                    Employee.user_id, Employee.id,
                    Employee.employee_number, Employee.full_name, Employee.service_line,
                ).join(User, and_(User.id == Employee.user_id, User.organization_id == Employee.organization_id))
                .where(Employee.user_id.in_(user_ids), Employee.deleted_at.is_(None))
            )
        ).all()
    } if user_ids else {}
    work_sites = defaultdict(list)
    for user_id, office_name in (await db.execute(
        select(Employee.user_id, Office.name)
        .join(EmployeeOffice, and_(EmployeeOffice.employee_id == Employee.id,
                                    EmployeeOffice.organization_id == Employee.organization_id))
        .join(Office, and_(Office.id == EmployeeOffice.office_id, Office.organization_id == Employee.organization_id))
        .where(Employee.id.in_({employee[0] for employee in employees.values()}), Office.deleted_at.is_(None))
        .order_by(Office.name)
    )).all():
        work_sites[user_id].append(office_name)
    grants: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
    if user_ids:
        grant_rows = (
            await db.execute(
                select(UserRole.id, UserRole.user_id, Role.name, UserRole.organization_id, UserRole.office_id, Organization.name.label('org_name'), Office.name.label('office_name'))
                .join(Role, Role.id == UserRole.role_id)
                .outerjoin(Organization, Organization.id == UserRole.organization_id)
                .outerjoin(Office, Office.id == UserRole.office_id)
                .where(UserRole.user_id.in_(user_ids))
                .order_by(Role.name)
            )
        ).all()
        for row in grant_rows:
            grants[row.user_id].append(
                {
                    "id": str(row.id),
                    "name": row.name,
                    "organization_id": str(row.organization_id) if row.organization_id else None,
                    "organization_name": row.org_name,
                    "office_id": str(row.office_id) if row.office_id else None,
                    "office_name": row.office_name,
                }
            )
    items = []
    for row, bound in results:
        employee_id, employee_number, employee_name, employee_service = employees.get(
            row.id, (None, None, None, None)
        )
        items.append(
            {
                "id": row.id,
                "organization_id": row.organization_id,
                "organization_name": org_name_map.get(row.organization_id),
                "email": row.email,
                "full_name": row.full_name,
                "is_active": row.is_active,
                "created_at": row.created_at,
                "last_login_at": row.last_login_at,
                "device_bound": bound,
                "service_line": employee_service,
                "employee_id": employee_id,
                "employee_number": employee_number,
                "employee_name": employee_name,
                "work_office_names": work_sites[row.id],
                "roles": grants.get(row.id, []),
            }
        )
    return items, total


async def list_roles(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(
                Role.id, Role.name, Role.description,
                func.count(UserRole.id).label("grant_count"),
            )
            .outerjoin(UserRole, UserRole.role_id == Role.id)
            .group_by(Role.id, Role.name, Role.description)
            .order_by(Role.name)
        )
    ).all()
    modules = ("employees", "attendance", "biometrics", "roster", "reports", "billing", "audit")
    role_permissions: dict[str, dict[str, list[str]]] = {
        SUPER_ADMIN: {module: ["lihat", "buat", "ubah", "setujui", "ekspor"] for module in modules},
        HR_ADMIN: {
            "employees": ["lihat", "buat", "ubah", "ekspor"],
            "attendance": ["lihat", "buat", "ubah", "setujui", "ekspor"],
            "biometrics": ["lihat", "buat", "ubah", "setujui", "ekspor"],
            "roster": ["lihat", "buat", "ubah", "setujui", "ekspor"],
            "reports": ["lihat", "ekspor"],
            "billing": ["lihat", "buat", "ubah", "setujui", "ekspor"],
            "audit": ["lihat", "ekspor"],
        },
        OFFICE_ADMIN: {
            "employees": ["lihat", "buat", "ubah"],
            "attendance": ["lihat", "ubah", "setujui"],
            "biometrics": ["lihat"],
            "roster": ["lihat", "buat", "ubah"],
            "reports": ["lihat"],
            "billing": ["lihat"],
            "audit": [],
        },
        SUPERVISOR: {
            "employees": ["lihat"],
            "attendance": ["lihat", "ubah", "setujui"],
            "biometrics": ["lihat"],
            "roster": ["lihat", "ubah"],
            "reports": ["lihat"],
            "billing": [],
            "audit": [],
        },
        EMPLOYEE: {
            "employees": ["lihat"],
            "attendance": ["lihat", "buat"],
            "biometrics": ["lihat"],
            "roster": ["lihat"],
            "reports": [],
            "billing": [],
            "audit": [],
        },
        AUDITOR: {
            "employees": ["lihat"],
            "attendance": ["lihat", "ekspor"],
            "biometrics": ["lihat", "ekspor"],
            "roster": ["lihat"],
            "reports": ["lihat", "ekspor"],
            "billing": ["lihat", "ekspor"],
            "audit": ["lihat", "ekspor"],
        },
        SQUAD_LEADER: {
            "employees": ["lihat"],
            "attendance": ["lihat", "buat", "ubah"],
            "biometrics": ["lihat"],
            "roster": ["lihat", "ubah"],
            "reports": ["lihat"],
            "billing": [],
            "audit": [],
        },
        BUJP_ADMIN: {
            "employees": ["lihat", "buat", "ubah"],
            "attendance": ["lihat", "buat", "ubah", "setujui"],
            "biometrics": ["lihat"],
            "roster": ["lihat", "buat", "ubah"],
            "reports": ["lihat", "ekspor"],
            "billing": ["lihat"],
            "audit": [],
        },
        CLIENT_VIEWER: {
            "employees": [],
            "attendance": ["lihat"],
            "biometrics": [],
            "roster": ["lihat"],
            "reports": ["lihat"],
            "billing": [],
            "audit": [],
        },
        KORLAP: {
            "employees": ["lihat"],
            "attendance": ["lihat", "buat", "ubah"],
            "biometrics": ["lihat"],
            "roster": ["lihat", "ubah"],
            "reports": ["lihat"],
            "billing": [],
            "audit": [],
        },
    }
    scopes = {
        SUPER_ADMIN: "Global",
        HR_ADMIN: "Organisasi",
        OFFICE_ADMIN: "Lokasi",
        SUPERVISOR: "Tim / lokasi",
        EMPLOYEE: "Akun sendiri",
        AUDITOR: "Organisasi / audit",
        SQUAD_LEADER: "Lokasi",
        BUJP_ADMIN: "Lokasi",
        CLIENT_VIEWER: "Kontrak penyewa",
        KORLAP: "Lokasi",
    }
    return [
        {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "grant_count": int(row.grant_count or 0),
            "scope": scopes.get(row.name, "Organisasi"),
            "permissions": role_permissions.get(row.name, {module: [] for module in modules}),
        }
        for row in rows
    ]


async def get_account(db: AsyncSession, ctx: TenantContext, employee_id: UUID):
    employee = await db.get(Employee, employee_id)
    if employee is None or employee.deleted_at:
        raise NotFoundError("Employee not found")
    if not ctx.can_manage_organization(employee.organization_id):
        raise ForbiddenError("HR or super admin permission required")
    if not employee.user_id:
        raise NotFoundError("Employee has no user account")
    user = await db.get(User, employee.user_id)
    if user is None:
        raise NotFoundError("Employee has no user account")
    return await employee_account_service._account_response(db, employee, user)


async def list_rotation_assignments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    rotation_id: UUID,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    rotation = await db.get(ShiftRotation, rotation_id)
    if rotation is None:
        raise NotFoundError("Shift rotation not found")
    ctx.assert_org_access(rotation.organization_id)
    stmt = (
        select(
            ShiftRotationAssignment,
            Employee.full_name.label("employee_name"),
            Employee.employee_number.label("employee_number"),
            func.coalesce(func.min(Office.name), None).label("office_name"),
        )
        .join(Employee, Employee.id == ShiftRotationAssignment.employee_id)
        .outerjoin(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
        .outerjoin(Office, Office.id == EmployeeOffice.office_id)
        .where(ShiftRotationAssignment.rotation_id == rotation_id)
        .group_by(ShiftRotationAssignment.id, Employee.full_name, Employee.employee_number)
        .order_by(ShiftRotationAssignment.effective_from.desc())
    )
    total = await db.scalar(select(func.count()).select_from(
        select(ShiftRotationAssignment.id).where(ShiftRotationAssignment.rotation_id == rotation_id).subquery()
    )) or 0
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()
    items = []
    for assignment, employee_name, employee_number, office_name in rows:
        items.append({
            "id": assignment.id,
            "organization_id": assignment.organization_id,
            "rotation_id": assignment.rotation_id,
            "employee_id": assignment.employee_id,
            "employee_name": employee_name,
            "employee_number": employee_number,
            "office_name": office_name,
            "cycle_start_date": assignment.cycle_start_date,
            "effective_from": assignment.effective_from,
            "effective_until": assignment.effective_until,
        })
    return items, int(total)


async def create_rotation_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    rotation_id: UUID,
    payload: Any,
) -> ShiftRotationAssignment:
    rotation = await db.get(ShiftRotation, rotation_id)
    if rotation is None:
        raise NotFoundError("Shift rotation not found")
    ctx.assert_org_access(rotation.organization_id)
    ctx.assert_org_manage(rotation.organization_id)
    ctx.assert_read_only()
    employee = await db.get(Employee, payload.employee_id)
    if (
        employee is None
        or employee.deleted_at
        or employee.organization_id != rotation.organization_id
    ):
        raise ValidationError("Employee must belong to the rotation organization")
    if not ctx.can_manage_employee(employee.organization_id):
        raise ForbiddenError("Employee is outside your management scope")
    if payload.effective_until < payload.effective_from:
        raise ValidationError("effective_until must not precede effective_from")
    has_item = await db.scalar(
        select(ShiftRotationItem.id).where(ShiftRotationItem.rotation_id == rotation_id).limit(1)
    )
    if not has_item:
        raise ConflictError(
            "Rotation has no shift items yet; add shift items before assigning employees"
        )
    overlap = await db.scalar(
        select(ShiftRotationAssignment.id).where(
            ShiftRotationAssignment.employee_id == payload.employee_id,
            ShiftRotationAssignment.effective_from < payload.effective_until,
            payload.effective_from < ShiftRotationAssignment.effective_until,
        )
    )
    if overlap:
        raise ConflictError("Employee already has an overlapping rotation assignment")
    templates = list(await db.scalars(select(Shift).join(
        ShiftRotationItem, ShiftRotationItem.shift_id == Shift.id
    ).where(ShiftRotationItem.rotation_id == rotation_id).with_for_update(read=True)))
    sites = set(await db.scalars(select(EmployeeOffice.office_id).where(
        EmployeeOffice.employee_id == employee.id, EmployeeOffice.organization_id == employee.organization_id
    )))
    if (len({s.office_id for s in templates}) != 1 or any(
        s.organization_id != employee.organization_id or s.status != "active" or s.office_id not in sites
        or not ctx.can_manage_office(employee.organization_id, s.office_id) for s in templates
    )):
        raise ValidationError("Rotasi harus memakai template aktif dari satu lokasi penempatan")
    item = ShiftRotationAssignment(
        organization_id=rotation.organization_id,
        rotation_id=rotation_id,
        employee_id=payload.employee_id,
        cycle_start_date=payload.cycle_start_date,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
    )
    db.add(item)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Assignment conflicts with an existing rotation assignment") from exc
    await log_audit(
        db, ctx,
        action="rotation_assignment.created",
        resource_type="shift_rotation_assignment",
        resource_id=item.id,
        after={
            "rotation_id": str(rotation_id),
            "employee_id": str(payload.employee_id),
            "effective_from": payload.effective_from.isoformat(),
            "effective_until": payload.effective_until.isoformat(),
        },
    )
    # Enrich like the list endpoint so the frontend never renders raw ids.
    employee_name, employee_number = (
        await db.execute(
            select(Employee.full_name, Employee.employee_number).where(
                Employee.id == item.employee_id
            )
        )
    ).one()
    office_name = (
        await db.scalar(
            select(func.min(Office.name))
            .select_from(EmployeeOffice)
            .join(Office, Office.id == EmployeeOffice.office_id)
            .where(EmployeeOffice.employee_id == item.employee_id)
        )
    )
    return {
        "id": item.id,
        "organization_id": item.organization_id,
        "rotation_id": item.rotation_id,
        "employee_id": item.employee_id,
        "employee_name": employee_name,
        "employee_number": employee_number,
        "office_name": office_name,
        "cycle_start_date": item.cycle_start_date,
        "effective_from": item.effective_from,
        "effective_until": item.effective_until,
    }


async def delete_rotation_assignment(
    db: AsyncSession, ctx: TenantContext, assignment_id: UUID
) -> None:
    item = await db.get(ShiftRotationAssignment, assignment_id)
    if item is None:
        raise NotFoundError("Rotation assignment not found")
    ctx.assert_org_access(item.organization_id)
    ctx.assert_org_manage(item.organization_id)
    ctx.assert_read_only()
    await log_audit(
        db, ctx,
        action="rotation_assignment.deleted",
        resource_type="shift_rotation_assignment",
        resource_id=item.id,
        before={"rotation_id": str(item.rotation_id), "employee_id": str(item.employee_id)},
    )
    await db.delete(item)
    await db.flush()


async def _resolve_admin_org(ctx: TenantContext, organization_id: UUID | None) -> UUID:
    if ctx.is_super_admin:
        if organization_id is None:
            raise ValidationError("organization_id is required for super admin")
        return organization_id
    if organization_id is None:
        return ctx.organization_id
    if not ctx.can_manage_organization(organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    return organization_id


async def _validate_admin_role_grants(
    db: AsyncSession, ctx: TenantContext, target_org: UUID, roles: list[Any]
) -> list[tuple[Role, UUID | None, UUID | None]]:
    validated = []
    seen: set[tuple[str, UUID | None, UUID | None]] = set()
    for grant in roles:
        role = await db.scalar(select(Role).where(Role.name == grant.name))
        if not role:
            raise ValidationError(f"Unknown role: {grant.name}")
        if grant.name == SUPER_ADMIN and not ctx.is_super_admin:
            raise ForbiddenError("Only super_admin can grant super_admin")
        if grant.name == SUPER_ADMIN:
            if grant.office_id or grant.organization_id not in (None, target_org):
                raise ValidationError("Super Admin berlaku global tanpa batasan lokasi.")
            org_id = None
        else:
            org_id = grant.organization_id or target_org
        if not ctx.is_super_admin and not ctx.can_manage_organization(org_id):
            raise ForbiddenError("Organization management permission required for role grant")
        office_id = grant.office_id
        if office_id:
            office = await db.get(Office, office_id)
            if not office or office.deleted_at or office.organization_id != org_id:
                raise ValidationError("Role office scope must belong to the role organization")
        key = (grant.name, org_id, office_id)
        if key in seen:
            raise ValidationError("Duplicate role grant")
        seen.add(key)
        validated.append((role, org_id, office_id))
    return validated


async def create_user_account(
    db: AsyncSession, ctx: TenantContext, payload: Any, request: Any = None
) -> dict[str, Any]:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    ctx.assert_read_only()
    target_org = await _resolve_admin_org(ctx, payload.organization_id)
    if not await db.scalar(select(Organization.id).where(
        Organization.id == target_org, Organization.deleted_at.is_(None), Organization.status == "active"
    )):
        raise ValidationError("Pilih perusahaan aktif.")
    email = str(payload.email).lower().strip()
    if await db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise ConflictError("Email already registered")
    for grant in payload.roles:
        validate_role_scope(grant.name, grant.office_id)
    validated_roles = await _validate_admin_role_grants(db, ctx, target_org, payload.roles)
    employee = None
    if payload.employee_id:
        employee = await db.get(Employee, payload.employee_id, with_for_update=True, populate_existing=True)
        if (
            not employee
            or employee.deleted_at
            or employee.organization_id != target_org
        ):
            raise ValidationError("Employee must belong to the selected organization")
        await employee_account_service.require_eligible_profile(db, employee)
        await employee_account_service.check_creation_grants(db, employee, validated_roles)
        if employee.user_id:
            raise ConflictError("Employee already linked to a user account")
    await creation_review(db, ctx, target_org, payload, validated_roles)
    user = User(
        organization_id=target_org,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=bool(payload.is_active),
        token_version=0,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Email already registered") from exc
    for role, org_id, office_id in validated_roles:
        db.add(UserRole(user_id=user.id, role_id=role.id, organization_id=org_id, office_id=office_id))
    await db.flush()
    if employee:
        employee.user_id = user.id
        await db.flush()
    await log_audit(
        db, ctx, action="admin.user_created", resource_type="user", resource_id=user.id,
        organization_id=target_org,
        after={"roles": [{"name": role.name, "organization_id": str(org_id) if org_id else None,
                          "office_id": str(office_id) if office_id else None}
                         for role, org_id, office_id in validated_roles]},
        request=request,
    )
    rows, _ = await list_users(db, ctx, page=1, page_size=20, search=email)
    for row in rows:
        if str(row["id"]) == str(user.id):
            return row
    org_name = await db.scalar(select(Organization.name).where(Organization.id == target_org))
    return {
        "id": user.id, "organization_id": user.organization_id, "organization_name": org_name,
        "email": user.email, "full_name": user.full_name, "is_active": user.is_active,
        "created_at": user.created_at, "employee_id": None, "employee_number": None,
        "employee_name": None, "roles": [],
    }


async def change_admin_email(db, ctx, user_id, email, request):
    if not ctx.is_super_admin or user_id == ctx.user.id:
        raise ForbiddenError("Perubahan email harus dilakukan oleh Super Admin lain.")
    user = await db.get(User, user_id, with_for_update=True)
    if not user or user.deleted_at or not await protect_super_admin(db, ctx, user):
        raise NotFoundError("Super Admin tidak ditemukan.")
    if user.email == email:
        return
    if await db.scalar(select(User.id).where(func.lower(User.email) == email, User.id != user_id)):
        raise ConflictError("Email sudah digunakan.")
    previous = user.email
    await account_review(db, ctx, user, "Ubah email", [user.email, email])
    user.email = email
    user.token_version += 1
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Email sudah digunakan.") from exc
    await db.execute(update(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).values(revoked_at=datetime.now(timezone.utc)))
    await log_audit(db, ctx, action="account.email_changed", resource_type="user_account",
                    resource_id=user.id, organization_id=user.organization_id,
                    before={"email": previous}, after={"email": email}, request=request)


async def update_user_status(
    db: AsyncSession, ctx: TenantContext, user_id: UUID, is_active: bool, request: Any = None
) -> dict[str, Any]:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    ctx.assert_read_only()
    user = await db.get(User, user_id, with_for_update=True)
    if not user or user.deleted_at:
        raise NotFoundError("User not found")
    if str(user.id) == str(ctx.user.id) and not is_active:
        raise ValidationError("You cannot deactivate your own account")
    if not ctx.is_super_admin and not ctx.can_manage_organization(user.organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    await protect_super_admin(db, ctx, user, removing_access=not is_active)
    if is_active:
        linked = await db.scalars(
            select(Employee).where(Employee.user_id == user.id).execution_options(populate_existing=True)
        )
        for employee in linked:
            await employee_account_service.require_eligible_profile(db, employee)
    before = {"is_active": user.is_active}
    await account_review(db, ctx, user, "Status akun", [user.is_active, is_active])
    user.is_active = is_active
    if not is_active:
        user.token_version += 1
        await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    await db.flush()
    await log_audit(db, ctx, action="admin.user_status_changed", resource_type="user", resource_id=user.id,
                    organization_id=user.organization_id, before=before, after={"is_active": user.is_active}, request=request)
    rows, _ = await list_users(db, ctx, page=1, page_size=1, search=user.email)
    for row in rows:
        if str(row["id"]) == str(user.id):
            return row
    # fallback
    return {"id": user.id, "organization_id": user.organization_id, "email": user.email, "full_name": user.full_name, "is_active": user.is_active, "created_at": user.created_at, "roles": []}


async def replace_user_roles(
    db: AsyncSession,
    ctx: TenantContext,
    user_id: UUID,
    roles: list[Any],
    request: Any = None,
    *, reason: str | None = None, expected_grant_ids: list[UUID] | None = None,
) -> dict[str, Any]:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    ctx.assert_read_only()
    if not roles:
        raise ValidationError("At least one role grant is required")

    user = await db.get(User, user_id, with_for_update=True)
    if not user or user.deleted_at:
        raise NotFoundError("User not found")
    if str(user.id) == str(ctx.user.id):
        raise ValidationError("You cannot change role grants on your own signed-in account")
    if not ctx.is_super_admin and not ctx.can_manage_organization(user.organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")

    existing = (await db.execute(select(UserRole, Role.name).join(Role, Role.id == UserRole.role_id)
                                 .where(UserRole.user_id == user.id))).all()
    if expected_grant_ids is not None and set(expected_grant_ids) != {grant.id for grant, _ in existing}:
        raise ConflictError("Peran telah berubah. Muat ulang daftar akun sebelum menyimpan.")
    if any(grant.organization_id and not ctx.can_manage_organization(grant.organization_id) for grant, _ in existing):
        raise ForbiddenError("Cakupan peran berada di luar organisasi yang Anda kelola.")
    existing_roles = {name for _, name in existing}
    if SUPER_ADMIN in existing_roles and not ctx.is_super_admin:
        raise ForbiddenError("Only super_admin can change a super_admin account")

    validated = await _validate_admin_role_grants(db, ctx, user.organization_id, roles)
    if not validated:
        raise ValidationError("At least one role grant is required")

    existing_scopes = {(name, grant.organization_id or user.organization_id, grant.office_id) for grant, name in existing}
    for role, org_id, office_id in validated:
        if (role.name, org_id, office_id) not in existing_scopes:
            validate_role_scope(role.name, office_id)
            if office_id and (await db.get(Office, office_id)).status != "active":
                raise ValidationError("Pilih lokasi pemberian peran yang aktif.")
    employee = await db.scalar(select(Employee).where(Employee.user_id == user.id, Employee.organization_id == user.organization_id))
    if employee:
        await employee_account_service.check_creation_grants(db, employee, validated)
    new_role_names = {role.name for role, _, _ in validated}
    if SUPER_ADMIN in existing_roles and SUPER_ADMIN not in new_role_names:
        await protect_super_admin(db, ctx, user, removing_access=True)

    before = [
        {"name": name, "organization_id": str(grant.organization_id) if grant.organization_id else None,
         "office_id": str(grant.office_id) if grant.office_id else None}
        for grant, name in existing
    ]
    await role_review(db, ctx, user, validated, reason)
    for grant, _ in existing:
        await db.delete(grant)
    await db.flush()
    for role, organization_id, office_id in validated:
        db.add(UserRole(
            user_id=user.id,
            role_id=role.id,
            organization_id=organization_id,
            office_id=office_id,
        ))
    await db.flush()
    await employee_account_service.invalidate(db, user)
    await log_audit(
        db,
        ctx,
        action="admin.user_roles_changed",
        resource_type="user",
        resource_id=user.id,
        organization_id=user.organization_id,
        before={"roles": before},
        after={"reason": reason, "roles": [
            {"name": role.name, "organization_id": str(organization_id) if organization_id else None,
             "office_id": str(office_id) if office_id else None}
            for role, organization_id, office_id in validated
        ]},
        request=request,
    )

    rows, _ = await list_users(db, ctx, page=1, page_size=20, search=user.email)
    for row in rows:
        if str(row["id"]) == str(user.id):
            return row
    return {
        "id": user.id,
        "organization_id": user.organization_id,
        "organization_name": None,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "employee_id": None,
        "employee_number": None,
        "roles": [],
    }


async def delete_user_account(db: AsyncSession, ctx: TenantContext, user_id: UUID, request: Any = None) -> None:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    ctx.assert_read_only()
    user = await db.get(User, user_id, with_for_update=True)
    if not user or user.deleted_at:
        raise NotFoundError("User not found")
    if str(user.id) == str(ctx.user.id):
        raise ValidationError("You cannot delete your own account")
    if not ctx.is_super_admin and not ctx.can_manage_organization(user.organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    # prevent deleting super_admin unless super_admin
    target_roles = {r for r in (await db.execute(select(Role.name).join(UserRole, UserRole.role_id==Role.id).where(UserRole.user_id==user.id))).scalars().all()}
    retiring_admin = await protect_super_admin(db, ctx, user, removing_access=True)
    await account_review(db, ctx, user, "Hapus akun", user.is_active)
    # detach employees
    await db.execute(update(Employee).where(Employee.user_id == user.id).values(user_id=None))
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    for ur in (await db.scalars(select(UserRole).where(UserRole.user_id == user.id))).all():
        await db.delete(ur)
    await log_audit(db, ctx, action="admin.user_deleted", resource_type="user", resource_id=user.id,
                    organization_id=user.organization_id, before={"email": user.email, "full_name": user.full_name, "roles": sorted(target_roles)}, request=request)
    if retiring_admin:
        # Historic audit records and sessions reference this identity.
        user.deleted_at = datetime.now(timezone.utc)
        user.is_active = False
        user.token_version += 1
        user.email = f"deleted-{user.id}@deleted.invalid"
        user.password_hash = "!"
    else:
        await db.delete(user)
    await db.flush()


async def reset_user_password(db: AsyncSession, ctx: TenantContext, user_id: UUID, new_password: str, request: Any = None) -> dict[str, Any]:
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    ctx.assert_read_only()
    user = await db.get(User, user_id, with_for_update=True)
    if not user or user.deleted_at:
        raise NotFoundError("User not found")
    if not ctx.is_super_admin and not ctx.can_manage_organization(user.organization_id):
        raise ForbiddenError("Cross-organization access is not allowed")
    await protect_super_admin(db, ctx, user)
    await account_review(db, ctx, user, "Reset kata sandi", new_password)
    user.password_hash = hash_password(new_password)
    user.token_version += 1
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    await db.flush()
    await log_audit(db, ctx, action="admin.user_password_reset", resource_type="user", resource_id=user.id,
                    organization_id=user.organization_id, request=request)
    rows, _ = await list_users(db, ctx, page=1, page_size=20, search=user.email)
    for row in rows:
        if str(row["id"]) == str(user.id):
            return row
    return {"id": user.id, "organization_id": user.organization_id, "email": user.email, "full_name": user.full_name, "is_active": user.is_active, "created_at": user.created_at, "roles": []}


async def user_role_history(db, ctx, user_id, *, page, page_size):
    if not {SUPER_ADMIN, HR_ADMIN} & ctx.roles:
        raise ForbiddenError("User management access required")
    user = await db.get(User, user_id)
    if not user or not ctx.can_manage_organization(user.organization_id):
        raise NotFoundError("User not found")
    stmt = select(AuditLog).where(
        AuditLog.resource_id == user_id,
        AuditLog.organization_id == user.organization_id,
        AuditLog.resource_type.in_(("user", "user_account")),
        AuditLog.action.in_(("admin.user_roles_changed", "admin.user_created", "account.created",
                             "account.roles_changed", "account.role_added", "account.role_removed",
                             "employee.site_access_removed", "employee.access_cleared")),
    ).order_by(AuditLog.created_at.desc(), AuditLog.id)
    rows, total = await paginate(db, stmt, page, page_size)
    actors = dict((await db.execute(select(User.id, User.full_name).where(
        User.id.in_({row.actor_id for row in rows if row.actor_id}),
    ))).all())
    offices, organizations, roles = set(), set(), set()

    def snapshot(data):
        data = data or {}
        values = data.get("role_grants") or data.get("roles") or ([data] if "role" in data else [])
        grants = []
        for value in values:
            if isinstance(value, str):
                grants.append({"name": value})
            elif isinstance(value, dict):
                grant = {key: value.get(key) for key in ("organization_id", "office_id", "role_id")}
                grant["name"] = value.get("name") or value.get("role")
                if "organization" in value:
                    grant["organization_id"] = value["organization"]
                    grant["office_id"] = value.get("office")
                for key, target in (("organization_id", organizations), ("office_id", offices), ("role_id", roles)):
                    if grant[key]:
                        target.add(str(grant[key]))
                grants.append(grant)
        return grants

    entries = [dict(id=row.id, action=row.action, created_at=row.created_at,
                    actor=actors.get(row.actor_id), reason=(row.after_data or {}).get("reason"),
                    before=snapshot(row.before_data), after=snapshot(row.after_data)) for row in rows]
    labels = {}
    for entity, ids in ((Office, offices), (Organization, organizations), (Role, roles)):
        labels.update({str(id_): name for id_, name in (await db.execute(
            select(entity.id, entity.name).where(entity.id.cast(String).in_(ids)),
        )).all()})
    for entry in entries:
        for grant in entry["before"] + entry["after"]:
            grant["name"] = grant.get("name") or labels.get(grant.get("role_id")) or "Peran lama"
            grant["office_name"] = labels.get(grant.get("office_id"))
            grant["organization_name"] = labels.get(grant.get("organization_id"))
    return entries, total
