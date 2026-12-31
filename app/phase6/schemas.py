from app.core.timezones import DEFAULT_TIMEZONE
from app.schemas.account import RoleGrant, validate_strong_password
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.common import ORMModel, ServiceLine


class PermissionResponse(BaseModel):
    user_id: UUID
    email: str
    full_name: str
    organization_id: UUID
    roles: list[str]
    scope: str = "self"
    organization_ids: list[UUID]
    office_ids: list[UUID]
    employee_id: UUID | None
    is_super_admin: bool
    is_auditor: bool
    can_read_all: bool
    driver_admin: bool = False
    driver_outsourcing: bool = False
    tenant_name: str | None = None
    site_name: str | None = None
    service_type: ServiceLine | None = None
    biometric_enabled: bool = False
    permissions: dict[str, bool]
    release_features: dict[str, bool] = Field(default_factory=dict)
    reports_modes: list[Literal["monitoring", "rekap", "tata-kelola"]] = Field(default_factory=list)
    reports_monitoring_source: Literal["summary", "client_portal"] | None = None


class DashboardCard(BaseModel):
    key: str
    label: str
    value: int
    tone: Literal["default", "success", "warning", "danger", "info"] = "default"


class DashboardTrendPoint(BaseModel):
    date: str
    label: str
    present: int = 0
    late: int = 0
    absent: int = 0
    on_leave: int = 0
    pending_review: int = 0


class DashboardOfficePerformance(BaseModel):
    office_id: str
    office_name: str
    present: int = 0
    late: int = 0
    absent: int = 0
    on_leave: int = 0
    total_expected: int = 0
    attendance_rate: float = 0


class DashboardRecentActivity(BaseModel):
    id: str | None = None
    event_type: str
    employee_name: str | None = None
    employee_number: str | None = None
    employee_id: str | None = None
    office_name: str | None = None
    office_id: str | None = None
    status: str | None = None
    occurred_at: str | None = None


class DashboardOrganizationOverview(BaseModel):
    id: str
    name: str
    code: str | None = None
    status: str | None = None
    employees: int = 0
    offices: int = 0
    attendance_rate: float | None = None


class DashboardSystemHealth(BaseModel):
    key: str
    label: str
    status: Literal["operational", "degraded", "unavailable", "unknown"]
    detail: str | None = None
    checked_at: datetime | None = None
    source: Literal["database", "redis", "biometrics", "application"] | None = None


class SystemHealthResponse(BaseModel):
    generated_at: datetime
    overall: Literal["operational", "degraded", "unavailable", "unknown"]
    signals: list[DashboardSystemHealth] = Field(default_factory=list)


class DashboardCommandMetric(BaseModel):
    key: str
    label: str
    value: int | float
    tone: Literal["default", "success", "warning", "danger", "info"] = "default"
    detail: str | None = None


class DashboardRosterItem(BaseModel):
    id: str
    post_name: str
    employee_name: str | None = None
    employee_number: str | None = None
    duty_date: str | None = None
    planned_start: str | None = None
    planned_end: str | None = None
    status: str
    source: str | None = None
    is_bko: bool = False


class DashboardPatrolItem(BaseModel):
    id: str
    scanned_at: str | None = None
    checkpoint_name: str | None = None
    employee_name: str | None = None
    finding_status: str
    geofence_status: str | None = None
    note: str | None = None


class DashboardSosItem(BaseModel):
    id: str
    triggered_at: str | None = None
    employee_name: str | None = None
    office_name: str | None = None
    status: str
    severity: str
    note: str | None = None


class DashboardNotificationItem(BaseModel):
    id: str
    created_at: str | None = None
    notification_type: str
    priority: str
    title: str
    body: str
    acknowledged_at: str | None = None


class DashboardCommandCenter(BaseModel):
    metrics: list[DashboardCommandMetric] = Field(default_factory=list)
    roster_today: list[DashboardRosterItem] = Field(default_factory=list)
    recent_patrols: list[DashboardPatrolItem] = Field(default_factory=list)
    recent_sos: list[DashboardSosItem] = Field(default_factory=list)
    notifications: list[DashboardNotificationItem] = Field(default_factory=list)


class DashboardClientServiceOverview(BaseModel):
    service_line: ServiceLine
    active_clients: int
    active_contracts: int
    active_offices: int
    roster_assignments: int
    bko_assignments: int
    patrol_scans: int = 0
    patrol_incidents: int = 0
    cleaning_activities: int = 0
    open_cleaning_issues: int = 0


class DashboardActionItem(BaseModel):
    key: str
    title: str
    impact: str
    count: int
    severity: Literal["critical", "high", "medium", "low"]
    context: Literal["current", "snapshot", "period"]
    oldest_at: datetime | None = None
    age_hours: int | None = None
    href: str


class SummaryAttendance(BaseModel):
    present: int
    late: int
    pending_review: int


class SummaryAttendanceDay(SummaryAttendance):
    coverage_pct: float | None = None
    date: date
    scheduled: int


class SummarySite(BaseModel):
    id: UUID
    name: str


class SummaryCoverage(BaseModel):
    scheduled: int
    present: int
    on_leave: int
    pending_review: int
    not_checked_in: int
    not_started: int
    absent: int
    rate: float | None = None


class SummaryComparison(BaseModel):
    current: SummaryCoverage
    previous: SummaryCoverage
    delta_points: float | None = None


class SummarySiteAttendance(SummaryAttendance, SummarySite):
    overdue: int = 0
    comparison: SummaryComparison
    scheduled_today: int
    latitude: float | None = None
    longitude: float | None = None
    timezone: str = DEFAULT_TIMEZONE
    local_date: date | None = None
    status: Literal["terpenuhi", "perlu_perhatian", "kekurangan", "tanpa_shift_aktif"] = "tanpa_shift_aktif"
    status_label: str = "Tanpa shift aktif"
    need: int = 0
    filled: int = 0
    shortfall: int = 0
    coverage_pct: float | None = None
    basis: Literal["staffing_target", "scheduled_shift"] = "scheduled_shift"


class SummaryRosterRow(BaseModel):
    employee_name: str
    office_id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    timezone: str = DEFAULT_TIMEZONE


class SummaryLeaveItem(BaseModel):
    id: UUID
    employee_name: str
    leave_type: str
    stage: Literal["supervisor", "hr"]
    start_date: date
    end_date: date
    queued_at: datetime


class SummaryEmployment(BaseModel):
    status: str
    count: int


class SummaryRunningShift(BaseModel):
    timezone: str
    local_date: date
    need: int
    filled: int
    shortfall: int
    coverage_pct: float | None
    basis: Literal["staffing_target", "scheduled_shift", "mixed"]
    target_sites: int
    fallback_sites: int
    on_leave: int
    pending_review: int
    not_checked_in: int
    not_checked_in_overdue: int = 0


class SummaryFinalDay(BaseModel):
    scheduled: int
    filled: int
    shortfall: int
    coverage_pct: float | None
    pending_review: int
    on_leave: int
    absent: int


class SummaryKpis(BaseModel):
    pemenuhan_shift_berjalan: float | None
    kekurangan_personel: int
    hadir_tercatat: int
    belum_check_in: int
    belum_check_in_melewati_toleransi: int = 0
    karyawan_aktif: int
    terjadwal_hari_ini: int
    terlambat: int
    izin_sakit_cuti: int
    hadir_vs_aktif: float | None


class SummaryAlert(BaseModel):
    oldest_at: datetime | None = None
    id: str
    severity: Literal["kritis", "tinggi", "sedang", "informasi"]
    title: str
    detail: str | None = None
    office_id: UUID | None = None
    href: str | None = None
    target: Literal["roster", "shortfall"] | None = None
    roster_status: str | None = None
    shortfall_by_service: dict[str, int] = Field(default_factory=dict)


class DashboardSummaryResponse(BaseModel):
    generated_at: datetime
    snapshot_date: date
    snapshot_timezone: str = DEFAULT_TIMEZONE
    period_start: date | None = None
    previous_start: date | None = None
    active_employees: int = 0
    leave_pending: int | None = None
    leave_queue: list[SummaryLeaveItem] = Field(default_factory=list)
    organizations: list[SummarySite] = Field(default_factory=list)
    roster: SummaryCoverage | None = None
    roster_rows: list[SummaryRosterRow] = Field(default_factory=list)
    roster_pages: int = 0
    roster_details_allowed: bool = False
    comparison: SummaryComparison | None = None
    sites: list[SummarySite] = Field(default_factory=list)
    employment: list[SummaryEmployment] = Field(default_factory=list)
    attendance: list[SummaryAttendanceDay] = Field(default_factory=list)
    site_attendance: list[SummarySiteAttendance] = Field(default_factory=list)
    recent_activity: list[DashboardRecentActivity] = Field(default_factory=list)
    activity_pages: int = 0
    running_shift: SummaryRunningShift | None = None
    kpis: SummaryKpis | None = None
    alerts: list[SummaryAlert] = Field(default_factory=list)
    unavailable_signals: list[str] = Field(default_factory=list)
    has_unfinished_shifts: bool = False
    is_historical: bool = False
    final_day: SummaryFinalDay | None = None
    sites_with_different_local_date: int = 0


class DashboardResponse(BaseModel):
    scope: str
    view: Literal[
        "super_admin",
        "hr_admin",
        "office_admin",
        "supervisor",
        "auditor",
        "employee",
    ]
    generated_at: datetime
    filters: dict[str, Any] = Field(default_factory=dict)
    time_contexts: dict[str, Any] = Field(default_factory=dict)
    metric_definitions: dict[str, str] = Field(default_factory=dict)
    action_queue: list[DashboardActionItem] = Field(default_factory=list)
    cards: list[DashboardCard]
    attendance: dict[str, int | float]
    attendance_distribution: list[dict[str, Any]] = Field(default_factory=list)
    trends: list[DashboardTrendPoint] = Field(default_factory=list)
    office_performance: list[DashboardOfficePerformance] = Field(default_factory=list)
    department_distribution: list[dict[str, Any]]
    recent_activity: list[DashboardRecentActivity] = Field(default_factory=list)
    organization_overview: list[DashboardOrganizationOverview] = Field(default_factory=list)
    client_service_overview: list[DashboardClientServiceOverview] = Field(default_factory=list)
    system_health: list[DashboardSystemHealth] = Field(default_factory=list)
    command_center: DashboardCommandCenter | None = None


class AttendanceEvidenceArtifactItem(BaseModel):
    id: UUID
    attendance_record_id: UUID | None
    attendance_event_id: UUID | None
    artifact_type: str
    content_type: str
    byte_size: int
    captured_at: datetime
    server_received_at: datetime
    latitude: float | None
    longitude: float | None
    gps_accuracy_meters: float | None
    office_name_snapshot: str | None
    post_name_snapshot: str | None
    retention_expires_at: datetime | None
    download_url: str | None = None


class AttendanceEvidenceResponse(BaseModel):
    record_id: UUID
    employee_id: UUID
    office_id: UUID
    attendance_date: date | None
    attendance_status: str
    approval_status: str
    schedule_id: UUID | None
    shift_id: UUID | None
    scheduled_check_in: datetime | None
    scheduled_check_out: datetime | None
    actual_check_in: datetime | None
    actual_check_out: datetime | None
    late_minutes: int
    early_departure_minutes: int
    actual_work_minutes: int
    overtime_minutes: int
    verification_metadata: dict[str, Any]
    policy_snapshot: dict[str, Any]
    events: list[dict[str, Any]]
    breaks: list[dict[str, Any]]
    exceptions: list[dict[str, Any]]
    approvals: list[dict[str, Any]]
    audit: list[dict[str, Any]]
    evidence_artifacts: list[AttendanceEvidenceArtifactItem] = Field(default_factory=list)


class SyncBatchListResponse(ORMModel):
    id: UUID
    batch_id: str
    employee_id: UUID
    received_at: datetime
    processing_status: str
    item_count: int


class ApprovalHistoryItem(ORMModel):
    id: UUID
    attendance_record_id: UUID
    approver_user_id: UUID
    approval_level: str
    decision: str
    comments: str | None
    created_at: datetime | None = None


class ReportRow(BaseModel):
    key: str
    label: str
    metrics: dict[str, int | float]


class ReportResponse(BaseModel):
    detail: dict[str, Any] | None = None
    group_by: str
    date_from: date
    date_to: date
    rows: list[ReportRow]
    summary: dict[str, int | float | None]
    metric_definitions: dict[str, str] = Field(default_factory=dict)
    generated_at: datetime


class RetentionPolicyGovernanceSummary(BaseModel):
    organizations_total: int
    organizations_with_custom_policy: int
    organizations_using_global_default: int
    global_retention_days: int


class EvidenceGovernanceSummary(BaseModel):
    enabled: bool
    storage_backend: Literal["local", "s3"]
    total_artifacts: int
    total_bytes: int
    expired_pending_prune: int
    expiring_within_7_days: int
    missing_expiry: int
    by_storage_backend: dict[str, int]


class BiometricGovernanceSummary(BaseModel):
    pending_enrollments: int
    active_templates: int
    expired_templates: int
    active_templates_past_expiry: int
    active_templates_without_expiry: int


class Access(BaseModel):
    total_accounts: int
    active_accounts: int
    inactive_accounts: int
    role_grants_by_role: dict[str, int]


class GovernanceReportResponse(BaseModel):
    as_of: datetime
    organization_id: UUID | None = None
    access: Access
    retention_policies: RetentionPolicyGovernanceSummary
    attendance_evidence: EvidenceGovernanceSummary
    biometrics: BiometricGovernanceSummary


class SchedulePolicyOverviewCounts(BaseModel):
    schedules_total: int = 0
    schedules_active: int = 0
    schedules_expiring_30d: int = 0
    shifts_total: int = 0
    shifts_active: int = 0
    rotations_total: int = 0
    rotations_active: int = 0
    rotations_expiring_30d: int = 0
    policies_total: int = 0
    policies_active: int = 0
    policies_expiring_30d: int = 0
    offices_without_effective_policy: int = 0


class SchedulePolicyOverviewOrganization(SchedulePolicyOverviewCounts):
    organization_id: UUID
    organization_name: str
    organization_code: str
    organization_status: str
    service_type: Literal["security", "cleaning", "manpower"] | None = None


class SchedulePolicyOverviewFlag(BaseModel):
    key: str
    severity: Literal["critical", "warning", "info"]
    organization_id: UUID
    organization_name: str
    resource_type: Literal["schedule", "shift", "rotation", "policy", "office"]
    resource_id: UUID | None = None
    resource_name: str
    scope_label: str
    effective_status: Literal["active", "upcoming", "expired", "archived", "inactive"]
    message: str


class SchedulePolicyOverviewResponse(BaseModel):
    as_of: datetime
    effective_on: date
    organization_id: UUID | None = None
    summary: SchedulePolicyOverviewCounts
    organizations: list[SchedulePolicyOverviewOrganization] = Field(default_factory=list)
    flags: list[SchedulePolicyOverviewFlag] = Field(default_factory=list)


class UserListItem(ORMModel):
    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    email: str
    full_name: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None
    device_bound: bool | None = None
    work_office_names: list[str] = Field(default_factory=list)
    service_line: str | None = None
    employee_id: UUID | None = None
    employee_number: str | None = None
    employee_name: str | None = None
    roles: list[dict[str, Any]] = Field(default_factory=list)


class AdminUserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=12, max_length=128)
    organization_id: UUID | None = None
    roles: list[RoleGrant] = Field(default_factory=list)
    employee_id: UUID | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def require_employee(self):
        if self.employee_id is None and not (len(self.roles) == 1 and self.roles[0].name == "super_admin"):
            raise ValueError("Karyawan wajib dipilih untuk akun selain Super Admin.")
        return self

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        return validate_strong_password(value)


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


class AdminUserRolesUpdate(BaseModel):
    roles: list[RoleGrant] = Field(min_length=1, max_length=50)
    reason: str | None = Field(default=None, max_length=500)
    expected_grant_ids: list[UUID] | None = Field(default=None, max_length=50)


class AdminUserPasswordReset(BaseModel):
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        return validate_strong_password(value)


class RoleItem(ORMModel):
    id: UUID
    name: str
    description: str | None
    grant_count: int
    scope: str = "organization"
    permissions: dict[str, list[str]] = Field(default_factory=dict)


class RotationAssignmentItem(ORMModel):
    id: UUID
    organization_id: UUID
    rotation_id: UUID
    employee_id: UUID
    employee_name: str | None = None
    employee_number: str | None = None
    office_name: str | None = None
    cycle_start_date: date
    effective_from: date
    effective_until: date


class RotationAssignmentCreate(BaseModel):
    employee_id: UUID
    cycle_start_date: date
    effective_from: date
    effective_until: date


class ExceptionResolveRequest(BaseModel):
    status: Literal["resolved", "dismissed"]
    note: str | None = Field(default=None, max_length=500)
