export type PermissionKey =
  | "driver.portal_only"
  | "driver.reports"
  | "driver.monitor"
  | "dashboard.read"
  | "client_portal.read"
  | "organizations.read"
  | "organizations.write"
  | "offices.read"
  | "offices.write"
  | "departments.read"
  | "departments.write"
  | "positions.read"
  | "positions.write"
  | "positions.metrics.read"
  | "employees.read"
  | "employees.metrics.read"
  | "employees.write"
  | "employees.import"
  | "accounts.manage"
  | "reports.read"
  | "reports.photo_backup"
  | "reports.export"
  | "reports.personal_detail"
  | "reports.payroll"
  | "reports.approve"
  | "reports.lock"
  | "reports.reopen"
  | "reports.governance"
  | "audit.read"
  | "users.read"
  | "roles.read"
  | "system_health.read"
  | "storage_settings.manage";

export interface PermissionsPayload {
  release_features?: Partial<Record<"client_portal" | "roster" | "billing" | "client_complaints" | "client_requests" | "client_documents", boolean>>;
  driver_outsourcing?: boolean;
  driver_admin?: boolean;
  user_id: string;
  email: string;
  full_name: string;
  organization_id: string;
  roles: string[];
  scope?: string;
  organization_ids: string[];
  office_ids: string[];
  employee_id: string | null;
  is_super_admin: boolean;
  is_auditor: boolean;
  can_read_all: boolean;
  permissions: Record<PermissionKey, boolean> & { "dashboard.security"?: boolean; "dashboard.cleaning"?: boolean; "reports.photo_export"?: boolean };
  reports_modes?: ReportMode[];
  reports_monitoring_source?: "summary" | "client_portal" | null;
}

export interface AuditLogItem {
  request_id?: string | null;
  category?: string | null;
  result?: string | null;
  id: string;
  organization_id: string;
  organization_name?: string | null;
  actor_id: string | null;
  actor_name?: string | null;
  actor_email?: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  resource_label?: string | null;
  before_data?: Record<string, unknown> | null;
  after_data?: Record<string, unknown> | null;
  ip_address?: string | null;
  reference_labels?: Record<string, string> | null;
  created_at: string;
}

export interface SessionPayload {
  user: {
    web_session?: boolean;
    monitor_only?: boolean;
    id: string;
    email: string;
    full_name: string;
    is_active: boolean;
  };
  permissions: PermissionsPayload;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface ShiftMatrixShift {
  id: string;
  name: string;
  code: string;
  start_time: string;
  end_time: string;
  crosses_midnight: boolean;
  break_duration_minutes: number;
  paid_minutes: number;
  active: boolean;
}

export interface ShiftMatrixRow {
  employee_id: string;
  employee_number: string;
  full_name: string;
  position_name: string | null;
  cells: Record<string, string | null>;
  shift_ids?: Record<string, string[]>;
  overtime_minutes?: number;
  leave_types?: Record<string, string>;
  leave_dates: string[];
  warnings: Record<string, string[]>;
  total_minutes: number;
}

export interface MatrixCoverage {
  date: string;
  shift_id: string;
  service_line: string;
  destination_id: string | null;
  destination_name: string | null;
  required: number;
  scheduled: number;
  shortage: number;
  critical?: boolean;
}

export interface ShiftMatrixResponse {
  office_id: string;
  office_name: string;
  week_start: string;
  week_end: string;
  status: "draft" | "published" | string;
  published_at: string | null;
  updated_at: string | null;
  today: string;
  affected_employees: number;
  coverage_warnings: string[];
  destinations?: { id: string; name: string; service_line: string }[];
  coverage?: MatrixCoverage[];
  follow_up?: MatrixCoverage[];
  shifts: ShiftMatrixShift[];
  rows: ShiftMatrixRow[];
  kpi: {
    total_employees: number;
    total_minutes: number;
    attendance_rate: number | null;
    scheduled_past: number;
    attended_past: number;
    incomplete_employees: number;
    review_employees: number;
  };
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface BiometricOrganizationOverview {
  organization_id: string;
  organization_name: string;
  service_type: "security" | "cleaning" | "manpower" | null;
  organization_status: string;
  active_employees: number;
  profile_status_counts: Record<string, number>;
  enrollment_session_counts: Record<string, number>;
  template_status_counts: Record<string, number>;
  active_templates_past_expiry: number;
  active_templates_without_expiry: number;
  verification_status_counts_30d: Record<string, number>;
  verification_attempts_30d: number;
  last_verification_at: string | null;
  audit_result_counts_30d: Record<string, number> | null;
  audit_events_30d: number | null;
  last_audit_at: string | null;
}

export interface BiometricOverview {
  as_of: string;
  period_days: number;
  service_health: {
    status: "healthy" | "degraded" | string;
    detector_available: boolean | null;
    recognizer_available: boolean | null;
    encryption_configured: boolean | null;
    threshold_calibrated: boolean | null;
  };
  organizations: BiometricOrganizationOverview[];
}

export interface BiometricEnrollment {
  id: string;
  employee_id: string;
  organization_id: string;
  status: string;
  created_at: string;
  completed_at: string | null;
  employee_name?: string;
}

export interface BiometricEmployeeStatus {
  employee_id: string;
  profile_status: string;
  enrollment_status: string;
  expires_at: string | null;
  revoked_at: string | null;
}

export interface BiometricVerificationAttempt {
  id: string;
  employee_id: string;
  organization_id: string;
  verification_status: string;
  similarity_score: number | null;
  liveness_status: string;
  model_version: string | null;
  rejection_reason: string | null;
  created_at: string;
}

export interface BiometricAuditEntry {
  id: string;
  organization_id: string;
  employee_id: string | null;
  actor_user_id: string | null;
  action: string;
  resource_id: string | null;
  result: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Organization {
  id: string;
  name: string;
  code: string;
  service_type?: "security" | "cleaning" | "manpower" | null;
  description?: string | null;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  timezone?: string | null;
  status: string;
  created_at?: string;
}

export interface Office {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  address?: string | null;
  latitude: number;
  longitude: number;
  geofence_radius: number;
  geofence_override_enabled: boolean;
  timezone?: string | null;
  status: string;
  created_at?: string;
}

export interface Department {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  description?: string | null;
  status: string;
  created_at?: string;
}

export interface DepartmentOrganizationSummary {
  organization_id: string;
  organization_name: string;
  organization_code: string;
  organization_status: string;
  service_type: "security" | "cleaning" | "manpower" | null;
  departments_total: number;
  departments_active: number;
  departments_inactive: number;
  employees_without_department: number;
  contracted_services: Array<{
    service_line: "security" | "cleaning" | "manpower" | "driver";
    active_contracts: number;
  }>;
}

export interface DepartmentEmployeeCount {
  department_id: string;
  organization_id: string;
  employee_count: number;
}

export interface DepartmentOverviewData {
  organizations_total: number;
  organizations_active: number;
  organizations_with_departments: number;
  departments_total: number;
  departments_active: number;
  departments_in_inactive_organizations: number;
  employees_without_department: number;
  organizations: DepartmentOrganizationSummary[];
  department_employee_counts: DepartmentEmployeeCount[];
}

export interface Position {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  description?: string | null;
  status: string;
  created_at?: string;
}

export interface PositionOrganizationSummary {
  organization_id: string;
  organization_name: string;
  organization_code: string;
  organization_status: string;
  service_type: "security" | "cleaning" | "manpower" | null;
  positions_total: number;
  positions_active: number;
  employees_without_position: number;
  contracted_services: Array<{
    service_line: "security" | "cleaning" | "manpower" | "driver";
    active_contracts: number;
    active_clients: number;
  }>;
}

export interface PositionEmployeeCount {
  position_id: string;
  organization_id: string;
  employee_count: number;
}

export interface PositionOverviewData {
  organizations_total: number;
  organizations_active: number;
  positions_total: number;
  positions_active: number;
  employees_without_position: number;
  organizations: PositionOrganizationSummary[];
  position_employee_counts: PositionEmployeeCount[];
}

export interface Employee {
  updated_at?: string;
  account_status?: "active" | "inactive" | "unlinked" | null;
  readiness?: string | null;
  employment_history?: { period: number; employment_status: string; effective_at: string; hire_date?: string | null; source: string }[];
  id: string;
  organization_id: string;
  organization_name?: string | null;
  organization_code?: string | null;
  organization_service_type?: string | null;
  primary_office_name?: string | null;
  employee_number: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  gender?: string | null;
  date_of_birth?: string | null;
  hire_date?: string | null;
  employment_type?: string | null;
  employment_status?: string | null;
  status: string;
  service_line: "security" | "cleaning" | "manpower" | "driver";
  user_id?: string | null;
  department_id?: string | null;
  position_id?: string | null;
  manager_id?: string | null;
  created_at?: string;
  department_name?: string | null;
  position_name?: string | null;
}

export interface EmployeeOrganizationOverview {
  organization_id: string;
  organization_name: string;
  organization_code: string;
  organization_status: string;
  service_type: string | null;
  total_employees: number;
  active_employees: number;
  onboarding_employees: number;
  on_leave_employees: number;
  terminated_employees: number;
  employees_without_office: number;
}

export interface EmployeeOverviewData {
  organizations_total: number;
  organizations_active: number;
  total_employees: number;
  active_employees: number;
  onboarding_employees: number;
  on_leave_employees: number;
  terminated_employees: number;
  employees_without_office: number;
  organizations: EmployeeOrganizationOverview[];
}

export interface EmployeeOffice {
  office_id: string;
  office_name?: string;
  office_code?: string;
  is_primary: boolean;
}

export interface Account {
  id: string;
  employee_id: string;
  email: string;
  full_name?: string | null;
  is_active: boolean;
  roles: Array<{ name: string; organization_id?: string | null; office_id?: string | null }>;
}

export interface BiometricStatus {
  employee_id: string;
  enrollment_status?: string;
  template_status?: string;
  has_template?: boolean;
  [key: string]: unknown;
}

export interface AttendanceRecord {
  service_line?: string | null;
  organization_name?: string | null;
  post_name?: string | null;
  office_timezone?: string | null;
  roster_assignment_id?: string | null;
  id: string;
  organization_id: string;
  employee_id: string;
  employee_name: string | null;
  shift_name?: string | null;
  employee_number: string | null;
  office_id: string;
  attendance_type: string;
  status: string;
  attendance_date: string | null;
  attendance_status: string;
  approval_status: string;
  verification_status?: "terverifikasi" | "perlu_tinjauan" | "ditolak" | "bukti_tidak_lengkap" | null;
  exception_codes?: string[];
  office_name?: string | null;
  location_review?: {
    event_type: string;
    attempted_at: string;
    distance_meters?: number | null;
    allowed_radius_meters?: number | null;
    gps_accuracy_meters?: number | null;
    employee_reason?: string | null;
    decision?: string | null;
    policy_action?: string | null;
  } | null;
  latest_review_decision?: string | null;
  latest_review_comments?: string | null;
  latest_review_at?: string | null;
  check_in_status: string | null;
  check_out_status: string | null;
  scheduled_check_in: string | null;
  scheduled_check_out: string | null;
  actual_check_in: string | null;
  actual_check_out: string | null;
  late_minutes: number;
  early_departure_minutes: number;
  actual_work_minutes: number;
  target_work_minutes?: number | null;
  applied_break_minutes?: number | null;
  applied_grace_minutes?: number | null;
  work_shortfall_minutes?: number | null;
  overtime_minutes: number;
  occurred_at: string;
  received_at: string | null;
}

export interface AttendanceOverviewGroup {
  id: string;
  name: string;
  records: number;
  present: number;
  late: number;
  absent: number;
  pending_review: number;
  rejected: number;
}

export interface AttendanceOverviewTrend {
  date: string;
  label: string;
  present: number;
  late: number;
  absent: number;
  pending_review: number;
}

export interface AttendanceOverview {
  published_scheduled?: number | null;
  shift_not_started?: number | null;
  date_from: string;
  date_to: string;
  generated_at: string;
  records: number;
  present: number;
  late: number;
  absent: number;
  pending_review: number;
  rejected: number;
  corrected: number;
  pending_approvals: number;
  missing_checkouts: number;
  open_exceptions: number;
  sync_batches_attention: number;
  total_work_minutes: number;
  total_overtime_minutes: number;
  trends: AttendanceOverviewTrend[];
  organizations: AttendanceOverviewGroup[];
  offices: AttendanceOverviewGroup[];
}

export interface AttendanceEvidence {
  record_id: string;
  employee_id: string;
  office_id: string;
  attendance_date: string | null;
  attendance_status: string;
  approval_status: string;
  schedule_id: string | null;
  shift_id: string | null;
  scheduled_check_in: string | null;
  scheduled_check_out: string | null;
  actual_check_in: string | null;
  actual_check_out: string | null;
  late_minutes: number;
  early_departure_minutes: number;
  actual_work_minutes: number;
  overtime_minutes: number;
  verification_metadata: Record<string, unknown>;
  policy_snapshot: Record<string, unknown>;
  events: Array<Record<string, unknown>>;
  breaks: Array<Record<string, unknown>>;
  exceptions: Array<Record<string, unknown>>;
  approvals: Array<Record<string, unknown>>;
  audit: Array<Record<string, unknown>>;
}

export interface AttendanceException {
  id: string;
  employee_id: string;
  attendance_record_id: string;
  code: string;
  severity: string;
  status: string;
  details?: Record<string, unknown>;
  created_at?: string;
  resolved_at?: string | null;
}

export interface CorrectionRequest {
  id: string;
  employee_id: string;
  attendance_record_id: string;
  requested_change: Record<string, unknown>;
  before_snapshot?: Record<string, unknown>;
  reason: string;
  approval_status: string;
  rejection_reason?: string | null;
  created_at?: string;
}

export interface SyncBatch {
  id: string;
  batch_id: string;
  employee_id: string;
  received_at: string;
  processing_status: string;
  item_count: number;
}

export interface ApprovalItem {
  id: string;
  attendance_record_id: string;
  approver_user_id: string;
  approval_level: string;
  decision: string;
  comments?: string | null;
  created_at?: string | null;
}

export interface DashboardTrendPoint {
  date: string;
  label: string;
  present: number;
  late: number;
  absent: number;
  on_leave: number;
  pending_review: number;
}

export interface DashboardOfficePerformance {
  office_id: string;
  office_name: string;
  present: number;
  late: number;
  absent: number;
  on_leave: number;
  total_expected: number;
  attendance_rate: number;
}

export interface DashboardRecentActivity {
  id?: string | null;
  event_type: string;
  employee_name?: string | null;
  employee_number?: string | null;
  employee_id?: string | null;
  office_name?: string | null;
  office_id?: string | null;
  status?: string | null;
  occurred_at?: string | null;
}

export interface DashboardOrganizationOverview {
  id: string;
  name: string;
  code?: string | null;
  status?: string | null;
  employees: number;
  offices: number;
  attendance_rate?: number | null;
}

export interface DashboardSystemHealth {
  key: string;
  label: string;
  status: "operational" | "degraded" | "unavailable" | "unknown";
  detail?: string | null;
  checked_at?: string | null;
  source?: "database" | "redis" | "biometrics" | "application" | null;
}

export interface StorageProfileView {
  id: string | null;
  backend: "local" | "s3";
  label: string | null;
  bucket: string | null;
  region: string | null;
  endpoint_url: string | null;
  has_credentials: boolean;
  is_active: boolean;
  created_at: string | null;
}

export interface StorageSettingsData {
  source: "database" | "environment";
  active: StorageProfileView;
  history: StorageProfileView[];
  secret_key_configured: boolean;
}

export interface StorageConnectionResult {
  ok: boolean;
  message: string;
}

export interface SystemHealthData {
  generated_at: string;
  overall: "operational" | "degraded" | "unavailable" | "unknown";
  signals: DashboardSystemHealth[];
}

export interface DashboardCommandMetric {
  key: string;
  label: string;
  value: number;
  tone: string;
  detail?: string | null;
}

export interface DashboardRosterItem {
  id: string;
  post_name: string;
  employee_name?: string | null;
  employee_number?: string | null;
  duty_date?: string | null;
  planned_start?: string | null;
  planned_end?: string | null;
  status: string;
  source?: string | null;
  is_bko: boolean;
}

export interface DashboardPatrolItem {
  id: string;
  scanned_at?: string | null;
  checkpoint_name?: string | null;
  employee_name?: string | null;
  finding_status: string;
  geofence_status?: string | null;
  note?: string | null;
}

export interface DashboardSosItem {
  id: string;
  triggered_at?: string | null;
  employee_name?: string | null;
  office_name?: string | null;
  status: string;
  severity: string;
  note?: string | null;
}

export interface DashboardNotificationItem {
  id: string;
  created_at?: string | null;
  notification_type: string;
  priority: string;
  title: string;
  body: string;
  acknowledged_at?: string | null;
}

export interface DashboardCommandCenter {
  metrics: DashboardCommandMetric[];
  roster_today: DashboardRosterItem[];
  recent_patrols: DashboardPatrolItem[];
  recent_sos: DashboardSosItem[];
  notifications: DashboardNotificationItem[];
}

export interface DashboardClientServiceOverview {
  service_line: "security" | "cleaning" | "manpower" | "driver";
  active_clients: number;
  active_contracts: number;
  active_offices: number;
  roster_assignments: number;
  bko_assignments: number;
  patrol_scans: number;
  patrol_incidents: number;
  cleaning_activities: number;
  open_cleaning_issues: number;
}

export interface DashboardActionItem {
  key: string;
  title: string;
  impact: string;
  count: number;
  severity: "critical" | "high" | "medium" | "low";
  context: "current" | "snapshot" | "period";
  oldest_at?: string | null;
  age_hours?: number | null;
  href: string;
}

export interface DashboardData {
  scope: string;
  view: "super_admin" | "hr_admin" | "office_admin" | "supervisor" | "auditor" | "employee";
  generated_at: string;
  filters: {
    organization_id?: string | null;
    office_id?: string | null;
    date_from: string;
    date_to: string;
  };
  time_contexts: {
    snapshot: { date: string; label: string };
    period: { date_from: string; date_to: string; label: string };
    current: { as_of: string; label: string };
    inventory: { as_of: string; label: string };
  };
  metric_definitions: Record<string, string>;
  action_queue: DashboardActionItem[];
  cards: Array<{ key: string; label: string; value: number; tone: string }>;
  attendance: Record<string, number>;
  attendance_distribution: Array<{ label: string; value: number; key: string }>;
  trends: DashboardTrendPoint[];
  office_performance: DashboardOfficePerformance[];
  department_distribution: Array<{ label: string; value: number }>;
  recent_activity: DashboardRecentActivity[];
  organization_overview: DashboardOrganizationOverview[];
  client_service_overview: DashboardClientServiceOverview[];
  system_health: DashboardSystemHealth[];
  command_center?: DashboardCommandCenter | null;
}

export interface GuardCheckpoint {
  id: string;
  organization_id: string;
  office_id: string;
  post_id: string | null;
  name: string;
  code: string;
  field_draft?: boolean;
  requires_scan_photo?: boolean;
  verification_method?: "qr_gps" | "qr_primary";
  indoor_reference?: string | null;
  latitude: number | null;
  longitude: number | null;
  geofence_radius_meters: number;
  status: string;
  created_at: string;
}

export interface PatrolRoute {
  id: string;
  organization_id: string;
  office_id: string;
  code: string;
  name: string;
  description: string | null;
  status: string;
  checkpoint_count: number;
  created_at: string;
}

export interface PatrolRouteCheckpoint {
  position: number;
  checkpoint: GuardCheckpoint;
}

export interface PatrolRouteAssignment {
  id: string;
  organization_id: string;
  office_id: string;
  route_id: string;
  employee_id: string | null;
  shift_id: string | null;
  reassignment_history: {
    previous_employee_name: string | null;
    employee_name: string;
    reason: string;
    changed_at: string;
    actor_name?: string | null;
  }[];
  route_name: string;
  route_code: string;
  employee_name: string | null;
  employee_number: string | null;
  roster_assignment_id: string | null;
  duty_date: string;
  checkpoint_total: number;
  scanned_count: number;
  skipped_count: number;
  finalized_at: string | null;
  planned_start: string | null;
  planned_end: string | null;
  created_at: string;
}

export interface PatrolAssignmentProgress {
  assignment_id: string;
  checkpoints: {
    id: string;
    name: string;
    code: string;
    position: number;
    status: "scanned" | "skipped" | "missing";
    reason: string | null;
    note: string | null;
  }[];
  preview_token: string;
  finalized_at: string | null;
  finalized_by: string | null;
}

export interface SecurityScheduleOption {
  employee_id: string;
  employee_number: string;
  full_name: string;
  position_name: string;
  shift_id: string;
  shift_name: string;
  start_time: string;
  end_time: string;
  crosses_midnight?: boolean;
}

export interface PatrolRouteSkip {
  id: string;
  route_assignment_id: string;
  checkpoint_id: string;
  checkpoint_name: string;
  reason: "not_scanned" | "access_blocked" | "safety" | "other" | "technical";
  note: string | null;
  created_at: string;
}

export interface MyPatrolRoute {
  route: PatrolRoute;
  duty_date: string;
  checkpoints: PatrolRouteCheckpoint[];
  skipped: PatrolRouteSkip[];
}

export interface CleaningChecklistItem {
  code: string;
  label: string;
  required: boolean;
}

export interface CleaningArea {
  id: string;
  organization_id: string;
  office_id: string;
  code: string;
  name: string;
  parent_area_id?: string | null;
  is_floor?: boolean;
  workers_required?: number;
  inspection_required?: boolean;
  floor_label: string | null;
  instruction: string | null;
  checklist_items: CleaningChecklistItem[];
  checklist_version: number;
  is_priority: boolean;
  status: string;
  created_at: string;
}

export interface CleaningAreaAssignment {
  id: string;
  organization_id: string;
  office_id: string;
  cleaning_area_id: string;
  roster_assignment_id: string;
  planned_start: string;
  planned_end: string;
  sequence: number;
  supervisor_employee_id: string | null;
  instruction_override: string | null;
  status: string;
  created_at: string;
  employee_id?: string | null;
  employee_name?: string | null;
  employee_number?: string | null;
  supervisor_name?: string | null;
}

export interface RosterAssignment {
  id: string;
  organization_id: string;
  office_id: string;
  post_id: string;
  employee_id: string;
  shift_id: string | null;
  service_line: string;
  duty_date: string;
  planned_start: string;
  planned_end: string;
  status: string;
  source: string;
  notes: string | null;
}

export type ReportMode = "monitoring" | "rekap" | "tata-kelola";

export interface SummaryKpis {
  pemenuhan_shift_berjalan: number | null;
  kekurangan_personel: number;
  hadir_tercatat: number;
  belum_check_in: number;
  belum_check_in_melewati_toleransi: number;
  karyawan_aktif: number;
  terjadwal_hari_ini: number;
  terlambat: number;
  izin_sakit_cuti: number;
  hadir_vs_aktif: number | null;
}

export interface SummarySiteAttendance {
  overdue?: number;
  id: string;
  name: string;
  need: number;
  filled: number;
  shortfall: number;
  coverage_pct: number | null;
  basis: "staffing_target" | "scheduled_shift";
  status: string;
  status_label: string;
  present: number;
  late: number;
  pending_review: number;
}

export interface SummaryAlert {
  id: string;
  severity: "kritis" | "tinggi" | "sedang" | "informasi";
  title: string;
  detail: string | null;
  office_id: string | null;
  href: string | null;
}

export interface DashboardSummaryData {
  is_historical: boolean;
  final_day: {scheduled:number; filled:number; shortfall:number; coverage_pct:number|null; pending_review:number; on_leave:number; absent:number} | null;
  attendance: Array<{date:string; scheduled:number; coverage_pct:number|null}>;
  roster_rows: Array<{employee_name:string; office_id:string; starts_at:string; ends_at:string; timezone:string; status:string}>;
  roster_pages: number;
  roster: {present:number; scheduled:number; pending_review:number; not_checked_in:number; not_started:number; absent:number; on_leave:number};

  generated_at: string;
  snapshot_date: string;
  snapshot_timezone: string;
  sites: Array<{ id: string; name: string; organization_id: string }>;
  organizations: Array<{ id: string; name: string }>;
  site_attendance: SummarySiteAttendance[];
  running_shift: {
    timezone: string;
    local_date: string;
    need: number;
    filled: number;
    shortfall: number;
    coverage_pct: number | null;
    basis: "staffing_target" | "scheduled_shift" | "mixed";
    pending_review: number;
    on_leave: number;
    not_checked_in: number;
    not_checked_in_overdue: number;
    target_sites: number;
    fallback_sites: number;
  } | null;
  kpis: SummaryKpis | null;
  alerts: SummaryAlert[];
  unavailable_signals: string[];
  has_unfinished_shifts: boolean;
  sites_with_different_local_date: number;
}

export interface ReportEntry {
  office_id?: string | null;
  service_line?: string | null;
  actual?: number | null;
  planned?: number | null;
  regular?: number | null;
  unapproved?: number | null;
  overlap?: boolean;
  stale_decision?: boolean;
  requested_by_me?: boolean;
  can_request?: boolean;
  can_decide?: boolean;
  record_id?: string;
  assignment_id?: string | null;
  review?: boolean;
  eligible?: boolean;
  extra?: number | null;
  requested?: number | null;
  approved?: number | null;
  payroll?: number | null;
  decision?: "pending" | "approved" | "rejected" | null;
  approver?: string | null;
  person: string; date: string; code: string; office: string | null; zone: string;
  shift: string | null; start: string | null; end: string | null;
  check_in: string | null; check_out: string | null; approval: string | null;
  work: number | null; late: number | null; early: number | null; overtime: number | null;
}

export interface PersonalReport {
  days: string[];
  legend: Record<string, string>;
  entries: ReportEntry[];
  people: Array<{
    id: string; number: string; name: string; organization: string; division: string | null;
    position: string | null; service: string; cells: Record<string, number[]>;
    present: number; late: number; early: number; absent: number; leave: number;
    worked_days?: number; work_minutes?: number;
    expected: number | null; repeated: boolean; rate: number | null;
  }>;
  late_people: number;
  repeated: number;
}

export interface ReportData {
  detail?: PersonalReport | null;
  group_by: string;
  date_from: string;
  date_to: string;
  rows: Array<{ key: string; label: string; metrics: Record<string, number> }>;
  summary: Record<string, number | null>;
  metric_definitions?: Record<string, string>;
  generated_at: string;
}

export interface GovernanceReportData {
  as_of: string;
  organization_id?: string | null;
  access: {
    total_accounts: number;
    active_accounts: number;
    inactive_accounts: number;
    role_grants_by_role: Record<string, number>;
  };
  retention_policies: {
    organizations_total: number;
    organizations_with_custom_policy: number;
    organizations_using_global_default: number;
    global_retention_days: number;
  };
  attendance_evidence: {
    enabled: boolean;
    storage_backend: "local" | "s3";
    total_artifacts: number;
    total_bytes: number;
    expired_pending_prune: number;
    expiring_within_7_days: number;
    missing_expiry: number;
    by_storage_backend: Record<string, number>;
  };
  biometrics: {
    pending_enrollments: number;
    active_templates: number;
    expired_templates: number;
    active_templates_past_expiry: number;
    active_templates_without_expiry: number;
  };
}

export interface SchedulePolicyOverviewCounts {
  schedules_total: number;
  schedules_active: number;
  schedules_expiring_30d: number;
  shifts_total: number;
  shifts_active: number;
  rotations_total: number;
  rotations_active: number;
  rotations_expiring_30d: number;
  policies_total: number;
  policies_active: number;
  policies_expiring_30d: number;
  offices_without_effective_policy: number;
}

export interface SchedulePolicyOverviewOrganization extends SchedulePolicyOverviewCounts {
  organization_id: string;
  organization_name: string;
  organization_code: string;
  organization_status: string;
  service_type?: "security" | "cleaning" | "manpower" | null;
}

export interface SchedulePolicyOverviewFlag {
  key: string;
  severity: "critical" | "warning" | "info";
  organization_id: string;
  organization_name: string;
  resource_type: "schedule" | "shift" | "rotation" | "policy" | "office";
  resource_id?: string | null;
  resource_name: string;
  scope_label: string;
  effective_status: "active" | "upcoming" | "expired" | "archived" | "inactive";
  message: string;
}

export interface SchedulePolicyOverviewData {
  as_of: string;
  effective_on: string;
  organization_id?: string | null;
  summary: SchedulePolicyOverviewCounts;
  organizations: SchedulePolicyOverviewOrganization[];
  flags: SchedulePolicyOverviewFlag[];
}

export interface WorkSchedule {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  schedule_type: string;
  status: string;
  effective_from: string;
  effective_until: string;
  timezone?: string | null;
  required_minutes?: number;
  days?: Array<Record<string, unknown>>;
  assignment_count?: number;
  updated_at?: string;
}

export interface ShiftReferenceSummary {
  type: string;
  count: number;
}

export interface Shift {
  office_id: string;
  id: string;
  organization_id: string;
  name: string;
  code: string;
  start_time: string;
  end_time: string;
  crosses_midnight: boolean;
  break_duration_minutes: number;
  inherit_grace: boolean;
  grace_period_minutes: number;
  status: string;
  assigned_employee_count?: number;
  created_at: string;
  updated_at?: string;
}

export interface ShiftDetail extends Shift {
  references: ShiftReferenceSummary[];
}

export interface ShiftTemplate extends Shift {
  assigned_employee_count?: number;
}

export interface Rotation {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  cycle_length_days: number;
  effective_from: string;
  effective_until: string;
  status: string;
  item_count?: number;
  assignment_count?: number;
  updated_at?: string;
}

export interface RotationItem {
  id: string;
  organization_id: string;
  rotation_id: string;
  shift_id: string;
  position: number;
  shift_name?: string | null;
}

export interface RotationAssignment {
  id: string;
  organization_id: string;
  rotation_id: string;
  employee_id: string;
  employee_name?: string | null;
  employee_number?: string | null;
  office_name?: string | null;
  cycle_start_date: string;
  effective_from: string;
  effective_until: string;
}

export interface AttendancePolicy {
  id: string;
  organization_id: string;
  office_id?: string | null;
  office_name?: string | null;
  name: string;
  code: string;
  status: string;
  effective_from: string;
  effective_until: string;
  geofence_required: boolean;
  biometric_required: boolean;
  liveness_required: boolean;
  geofence_radius_meters?: number | null;
  outside_geofence_action?: "review" | "reject";
  allow_offline_submission: boolean;
  require_hr_approval: boolean;
  require_supervisor_approval: boolean;
  overtime_enabled: boolean;
  updated_at?: string;
}



export interface UserItem {
  id: string;
  organization_id: string;
  work_office_names?: string[];
  organization_name?: string | null;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
  last_login_at?: string | null;
  device_bound?: boolean | null;
  service_line?: string | null;
  employee_id?: string | null;
  employee_number?: string | null;
  employee_name?: string | null;
  roles: Array<{ id?: string; name: string; organization_id?: string | null; organization_name?: string | null; office_id?: string | null; office_name?: string | null }>;
}

export interface SavedView {
  id: string;
  user_id: string;
  organization_id: string;
  page_key: string;
  name: string;
  filters: Record<string, unknown>;
  is_shared: boolean;
  created_at: string;
  updated_at: string;
  can_delete: boolean;
}

export interface SearchResultItem {
  type: "employee" | "office" | "organization" | "department" | "position";
  id: string;
  label: string;
  description?: string;
  href: string;
}

export interface RoleItem {
  id: string;
  name: string;
  description: string | null;
  grant_count: number;
  scope: string;
  permissions: Record<string, string[]>;
}
