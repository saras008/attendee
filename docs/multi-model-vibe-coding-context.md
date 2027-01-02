# Smart Attendance — Multi-Model Project Context

> Untuk mode outsourcing, gunakan [spesifikasi Driver](driver-outsourcing.md) dan [ADR 0023](adr/0023-driver-outsourcing.md). Ketentuan kendaraan, perjalanan dan cadangan di bawah berlaku untuk mode lama.


This is the short architecture and workflow map for coding models. Read this
first, then open only the source files and phase documents relevant to the task.
It is a guide, not a substitute for checking current code, API schemas, and
migrations.

## 1. Product in one minute

Smart Attendance is a multi-tenant workforce operations platform:

- **FastAPI** is authoritative for identity, authorization, tenant scope,
  attendance, biometrics, scheduling, patrol, billing, audit, and reports.
- **Next.js** is the web admin/client portal. Browser traffic goes through the
  Next.js backend-for-frontend (BFF), not directly to FastAPI.
- **Flutter** is the employee mobile app. It calls FastAPI using bearer and
  refresh tokens stored in secure device storage.
- **PostgreSQL + PostGIS** hold operational data; **Redis** backs rate limits;
  **ONNX Runtime** performs server-side biometric inference; local filesystem or
  S3-compatible storage holds attendance evidence.

Never move domain decisions into the UI. The backend decides authorization,
service entitlements, geofence outcomes, biometric results, attendance
calculations, approvals, and audit records.

Work locations in Account Management come from employee placements. Role scope
comes from user role grants. Bulk account candidates are active, non-terminated
employees without an account. A batch is revalidated before creation and failed
rows can be retried. Initial passwords are returned only on successful creation.
Role changes in Account Management record the actor, previous and new grants,
and the optional reason in the existing audit log.

## 2. Runtime and startup flow

`docker-compose.yml` starts PostgreSQL/PostGIS and Redis, then the API and web.
The API runs migrations and bootstrap before starting Uvicorn. Web waits for
API health. R2 and other external S3-compatible stores are configured through
the active storage profile or the `ATTENDANCE_EVIDENCE_*` environment variables.
`docker-compose.prod.yml` layers TLS termination (Nginx), internal-only data
ports, forced production config/Secure cookies, read-only app containers, and
resource limits on top of the base stack; `docs/PRODUCTION_DEPLOYMENT.md` is
the step-by-step manual first-deployment runbook.

For local S3 testing, use
`docker compose -f docker-compose.yml -f docker-compose.seaweedfs.yml up -d`.
The optional config job writes SeaweedFS credentials before SeaweedFS starts.
The `models` profile provides an optional model downloader.

Ports bind to loopback by default. Named volumes hold PostgreSQL, Redis,
SeaweedFS, and local attendance evidence. A volume is persistence, **not** a
backup. Use the procedures in `docs/PRODUCTION_HARDENING.md`. Never run
`docker compose down -v` unless intentionally deleting all local data.

## 3. Request and trust boundaries

### Web

```text
Browser → Next.js page/API client → /api/backend/* BFF → FastAPI /api/v1
                                      │
                                      ├─ reads HttpOnly access/refresh cookies
                                      ├─ checks Origin + CSRF
                                      └─ attaches bearer token server-side
```

FastAPI tokens must not be copied to browser storage. Use
`frontend/src/lib/api/client.ts` for API calls; it handles the BFF path, CSRF,
error parsing, and unauthorized-session event. Frontend permission checks only
hide controls; backend authorization remains mandatory.

### Mobile

```text
Flutter screen/controller → repository → ApiClient → FastAPI /api/v1
```

Use the feature's repository/provider/controller pattern. Tokens belong in
secure storage; do not log tokens, passwords, biometric material, or raw
location evidence. Offline attendance queues are local and synchronize through
the backend's batch endpoint; they do not grant offline authority.

### Backend

```text
API router → authenticated User → TenantContext/RBAC → domain service
          → SQLAlchemy repository/database; Redis/object storage/ONNX as needed
```

`TenantContext` is built from the authenticated user and role grants. Do not
trust organization, office, employee, or service scope supplied by a request
without validating it against that context and persisted relationships.
Sensitive writes and important reads should follow the existing audit-service
pattern.

## 4. Core business flows

### Sign-in and scope

FastAPI login issues short-lived access credentials and rotating refresh
credentials. Web keeps them in HttpOnly cookies through the BFF; mobile uses
bearer/refresh APIs. The backend derives roles and organization/office grants
for every request. Common roles include `super_admin`, `hr_admin`,
`office_admin`, `supervisor`, `employee`, `auditor`, command roles, and
`client_viewer`. Read-only and office-scoped semantics are implemented in
`app/permissions/`.

### Attendance and biometrics

1. Employee identity, active account, organization, office assignment, and
   effective schedule/policy are resolved server-side.
2. `POST /api/v1/attendance/sessions` issues a one-time attendance session.
   When the effective policy requires biometrics, it also creates/links a
   biometric verification challenge.
3. Mobile captures the required camera and location evidence. It submits
   verification and check-in/check-out data using the session identifiers and
   secrets; these are not reusable access tokens.
4. FastAPI verifies policy, liveness/identity, geofence, session freshness,
   replay/idempotency, and schedule rules, then calculates attendance and
   persists records/events/exceptions.
5. Approvals and corrections are separate, authorized, audited workflows.
   Network failures can enter the mobile sync queue; the API still validates
   the original session and each batch item.

Relevant source: `app/attendance/`, `app/biometrics/`, and
`mobile/lib/features/{attendance,biometric}/`. See `docs/PHASE3.md` and
`docs/PHASE4.md` for detailed contracts, invariants, and limits.

### Weekly shift scheduling

The shift matrix manages active employees in their primary office. A missing
cell is unscheduled, an explicit null shift is a day off, and approved leave
is read from leave absences. Draft edits live on the office-week record.
Publishing applies the draft cells and updates the week status in one
transaction. Mobile self-service and operational reports continue to consume
the last published cells while a revision is in progress.

Automatic filling previews the current employee filter, selected shift, and
weekly workdays. It fills only missing cells and skips approved leave. The dashboard can also copy selected days from the prior published week.

Scheduling PICs use employee service line, direct manager, role grants, and
office membership together. A Cleaning Supervisor uses the supervisor role,
and a Danru uses the squad_leader role. Publishing as a PIC applies only that
team's draft cells and preserves other teams' drafts. HR can set staffing
targets by service, shift, and optional post or area. The weekly limit comes
from Lokasi operasional. If HR enables its approval rule, affected PIC drafts
wait for a logged HR decision and a stale draft must be submitted again.

### Template shift

Each reusable **Template shift** belongs to exactly one **Lokasi operasional**. The owner is immutable. A **Shift terjadwal** is an assignment. [ADR 0019](adr/0019-template-shift-per-lokasi.md) supersedes the organization-wide catalog. Follow the [migration runbook](shift-site-migration.md) before activating this version. Old records without a site are locked and excluded from the live catalog.

- Under `/api/v1/admin/shifts`, `GET /sites` returns accessible locations, `GET /review` and `POST /review/{shift_id}` handle unused legacy templates, and `POST /copy` previews or applies a same-organization copy. Only active templates can be copied. Existing destination codes are skipped. `POST /assignments/{employee_id}` verifies the employee placement and persists the selected office.
- Published duties and approved rotations or direct assignments retain their original terms. BKO replacements inherit the original template. Additional BKO requires an active destination template.

- Reading list and detail is allowed only for `super_admin`, `hr_admin`, `office_admin`, `supervisor`, `auditor`, `squad_leader`, `bujp_admin`, and `korlap`; `employee` and `client_viewer` are rejected server-side. Creating and updating require `super_admin` or `hr_admin`.
- The list is scoped to accessible sites within one organization (`organization_id`, defaulting to the session organization). Filter by `office_id` or omit it for all authorized sites. Creation requires `office_id`. `status` omitted means `active` + `inactive`; `all` or a comma-separated list is also accepted. `sort_by` supports `code`, `name`, and `start_time`, alongside server-side search and pagination.
- Lifecycle is `active` ↔ `inactive`, with either allowed to move to terminal `archived`; there is no exit from `archived` and no hard delete. New templates must start as `active`.
- `GET /api/v1/admin/shifts/{shift_id}` returns a reference summary across operational data (attendance, schedule/matrix including drafts, direct assignments, rotations, roster, BKO, staffing targets, cleaning patterns, patrol/routes/patterns). Once referenced, only `name` and `status` may change; `code`, times, `crosses_midnight`, break, and grace are locked by the backend.
- Backend validation normalizes `code` to uppercase (`A-Z0-9_-`, max 50, unique per office), requires a name, enforces `crosses_midnight` consistency, treats equal start/end times as a 24-hour shift, requires break shorter than the shift span, and caps explicit grace at the shift span. Sending grace minutes without `inherit_grace` implies `inherit_grace: false`.
- The web `/shift-templates` page mirrors this contract with organization and site selectors, server-side search/status/sort/pagination, a desktop table and mobile cards (without `assigned_employee_count`), create/duplicate dialog, edit side sheet with reference-lock notice, archive/dirty-form confirmations, explicit grace mode (`Ikuti kebijakan absensi` vs `Toleransi khusus`), and Indonesian error messages. Times follow the office timezone and are rendered as time ranges, not with a hard-coded `WIB` label.

Jadwal Tim in mobile reads the published week alongside roster assignments
and attendance. Changes apply to today's eligible roster assignments. A
replacement needs a published shift covering the full assignment window. A
move preserves the employee and work window. Started duties and cleaning
assignments with recorded activities are protected from reassignment.

### Rosters, patrol, and emergency events

Admins create roster posts and assignments by office and service line. The mobile roster selects an authorized destination and can source BKO candidates from another authorized office in the organization. Additional BKO uses `GET /api/v1/roster/bko/shifts` for active destination templates and site-local duty windows. Replacements inherit the original duty, including its template and time range. Both create a roster assignment; posts can require a handover before
checkout. Guard-tour checkpoints are scanned from mobile; scans and SOS
transitions are server validated and audited. Patrol assignments freeze the ordered
checkpoint IDs and display names. Scans captured inside the assigned shift
window count once per checkpoint even when the window crosses midnight.
A published Security shift can have multiple timed rounds. Danru and Korlap
can plan vacant rounds and assign explicit Jaga Pos duties at their scoped site
from **Patroli → Rute → Shift Ini**. The API validates shift windows, approved leave,
and patrol or post-duty overlaps. Reassignment records the reason and actor.
Saved scans retain the original scanner, and the new assignee sees the same
checkpoint progress on mobile. New dashboard routes start as drafts and need
active same-site checkpoints before activation. Checkpoint changes that impact
scans are blocked while a scheduled or ongoing round uses the point. QR labels
are rendered in the browser and reprints require verification of the existing
token. Round patterns use a preview tied to the source and destination and copy
without overwriting existing rounds. Monitoring highlights rounds that start late,
contain skipped checkpoints or reassignments, or end without finalization.
Monitoring scans use the assignment duty date and the scanner's site timezone.
Historical reports count unique scanned checkpoints against planned checkpoints
in ended or finalized rounds. Audit CSV exports use the same office, duty date
and shift scope as the monitoring data.
Closing a route requires an up-to-date progress
preview token. Legacy
assignments are backfilled from the route and shift data available at migration
time. A legacy assignment with no recoverable shift uses its site's local duty
day. See `app/roster/`, `app/guard/`,
and `mobile/lib/features/{roster,patrol,emergency}/`.

### Driver operations

Read [Driver operations](absensi-driver.md) and [ADR 0022](adr/0022-penempatan-driver-per-klien.md). A dated placement links a driver to one client and one or more authorized contracts. Check the placement in `app/driver/placements.py` for attendance, BKO, orders and online or offline journeys. The attendance snapshot preserves the originating contract for reporting and PIC review. Use `app/driver/portal.py` for contract-scoped client actions and `app/phase6/driver_overtime.py` for supervisor and HR decisions. The existing transfer worker activates due placements and queues reminders.

### Cleaning operations

Cleaning is a service-specific operations module on the shared workforce
foundation, not a second employee, shift, or attendance system:

- `RosterAssignment.service_line == "cleaning"` remains the source of worker,
  site, shift, and duty-date assignment.
- `Office` is the Site record. `CleaningArea` defines a tenant/site-scoped area
  and its checklist; `CleaningAreaAssignment` links that area to an existing
  Cleaning roster assignment; `CleaningActivity` persists checklist
  submissions, material notes, issues, and inspections.
- The [Cleaning portal](kebersihan.md) groups the directory, templates and
  standards under **Area**, shift planning and weekly patterns under
  **Penugasan**, and inspections and HR oversight under **Monitoring**.
  Area names are unique within a site and floor. Managers can include
  inactive areas in the directory. Unfinished work blocks deactivation.
- **Penugasan** reads published matrix cells in the scheduling actor's Cleaning
  scope. Assigning an area reuses a compatible roster or creates one for the
  published shift. A repeated request for the same roster, area, and time
  returns the existing assignment. The board derives work progress from the
  employee's latest checklist submission.
- Floors group work packages at a site. A package assignment has one checklist
  snapshot and one lead roster, with participant roster links for shared work.
  Checklist additions are serialized and record the submitting user and newly
  completed items. Member changes preserve the package ID, progress and audit.
  Floor progress counts packages with sufficient staff and all required
  checklist work and inspections complete.
- Published checklist changes apply to new area assignments. Each assignment
  stores its checklist version and items. The migration snapshots existing
  tasks from the area checklist available at migration time. A replacement
  creates a linked assignment and preserves earlier activity under the
  original worker. Copy previews use the same shift template on the selected
  source and target dates and skip areas already assigned in the target shift.
- **Template Area** snapshots floors, packages and checklists from a site for
  reuse within the same organization. A bulk preview reports additions,
  identical records and local differences. Applying the confirmed preview
  adds missing records and preserves existing area configurations.
- **Pola Mingguan** stores weekday, package, team, shift and optional time
  offset/duration rules. Its preview allocates available staff from a published
  roster, accounts for overlapping Cleaning work, and reports uncovered rules.
  Applying a week preserves manual assignments. Replaying a completed
  confirmation returns its saved result without creating duplicate tasks.
- The backend validates organization, site, role, employee, and roster
  relationships; activity writes are idempotent and audited. The employee
  dashboard returns only the authenticated employee's Cleaning assignments.
- `/api/v1/cleaning/areas` and `/area-assignments` manage area configuration
  and assignments. `/dashboard` and `/area-assignments/{id}/activities` power
  the mobile view. `/checklists`, `/material-notes`, `/issues`,
  `/inspections`, and `/reports/summary` persist operations and summaries.
- Mobile continues using shared Attendance history/check-in/out and shared
  identity/synchronization; Cleaning activities do not create or alter
  attendance records.
- Mobile `/cleaning` is the menu; `/cleaning/checklist`,
  `/cleaning/issues/new`, and `/cleaning/daily-report` are its task, issue, and
  report destinations. The daily report loads activity history for the
  authenticated worker's assigned areas and filters it to the selected duty
  date on-device; it does not call the manager-only summary endpoint.
- The present Approval workflow is attendance-specific, not a generic approval
  engine. Cleaning inspection decisions reference a specific checklist submission.
  Rework records checklist item codes and notes. The next complete submission
  returns the task to the inspection queue. HR can require final review for
  priority areas per office. The oversight summary lists uncovered priority areas
  per published shift, overdue work, HR review, and findings repeated in seven days.
  The Cleaning report is a service-specific aggregation, not a claim that the
  existing Reporting core has already been generalized.
- Area QR scanning uses mobile_scanner and server-side validation. Physical device testing remains open. Before/After area-photo
  capture, presigned upload, and offline Cleaning activity synchronization are
  implemented on the mobile client using encrypted device-local queues. Queue
  items, image bytes, coordinates, and decrypt-failure backups expire after a
  bounded retention window. [ADR 0025](adr/0025-watermark-foto-operasional.md)
  records the operational evidence contract following ADR 0001. The encrypted
  personal archive is independent of queue expiry and upload success. See
  [operational photo guidance](bukti-foto.md) for review, deletion and recovery limits.

### Client portal and contracted services

The general client overview is read-only and contract-scoped. The [Driver portal](CLIENT_PORTAL.md) supports scoped orders and overtime confirmation by client PICs.

- `Organization` is the service-provider tenant.
- `ClientCompany` represents a customer company under that provider.
- `ClientCompanyUser` maps an existing provider-tenant `client_viewer` account
  to one customer.
- `ClientServiceContract` grants one service line (`security`, `cleaning`, `driver`, or
  `manpower`) at one office for a date range.
- The overview returns only active contracted locations/services and
  service-specific monitoring counts. Cleaning statistics use persisted
  Cleaning activities, Manpower BKO counts use shared roster assignments, and
  Patrol data is available only for Security contracts. Billing rows are
  limited to approved runs and matching contract scope.

Admin API: `GET/POST /api/v1/client-portal/admin/customers`,
`PATCH /api/v1/client-portal/admin/customers/{id}`, and
`PUT /api/v1/client-portal/admin/customers/{id}/configuration`. Only
`super_admin`/`hr_admin` can manage this mapping. The single **Lokasi
operasional** screen (`/offices`, restricted to `super_admin`/`hr_admin`/
`office_admin`/`auditor`) manages sites, `ClientCompany` and
`ClientServiceContract` through `/api/v1/site-clients`; `/site-client`
redirects to `/offices`.
Attendance that cannot be attributed to a contracted service by a current
roster assignment is omitted for client users. No biometric images or evidence
are exposed in this portal. The page uses live API data but currently shares
the production preview gate with roster and billing; set
`NEXT_PUBLIC_PREVIEW_PAGES_ENABLED=true` to expose these routes in production.
The admin dashboard also returns a tenant/office-scoped aggregate of active
contracted services and their persisted operational metrics; it does not expose
client user mappings. See `docs/CLIENT_PORTAL.md`.

### Department directory and service coverage

Departments remain tenant-owned taxonomy shared by that tenant's workforce;
they are not split into separate employee or attendance systems per service.
The Super Admin-only `GET /api/v1/departments/overview` returns aggregate
department/active-employee counts, each non-deleted organization's configured
`service_type`, and current active customer-contract counts by service line.
The overview contains counts only, not employee identities. The web **Divisi**
tab in `/structure` uses the paginated `/api/v1/departments` directory scoped to
one organization selected by Super Admin or to the authorized organizations of
other roles, with search by name/code, status filter, and activation lifecycle.
It does not display the overview or `service_type`; duplicate codes remain
scoped per organization.

### Position directory

Positions are organization-owned job titles, not authorization roles or roster
posts. `GET /api/v1/positions/overview` is available to Super Admin and HR:
Super Admin sees aggregate summaries across organizations, while HR is restricted
to its authorized organizations. Active headcounts are aggregate only. Internal
office managers, supervisors, squad leaders, and auditors can read the
organization's position catalog but cannot edit it; HR and Super Admin manage
the catalog. Employees and client viewers cannot read the internal department or
position catalogs. They use the contract-scoped Client Portal for service
monitoring. The web **Jabatan** tab in `/structure` uses the paginated
`/api/v1/positions` directory with the same organization scoping and search.
Positions can scope attendance policies together with an office (ADR `0014`),
but the `Position` entity itself has no service-line or office relationship, so
the tab must not infer a position's service or site scope from its title.
The optional `scripts/seed_position_demo_data.py --apply` command only adds
DEMO-prefixed local positions and customer/contract records; it refuses to run
in production, does not create sites or credentials, and does not modify
employee assignments. In the local Compose stack, run it with
`podman compose exec -T -e PYTHONPATH=/app api python /app/scripts/seed_position_demo_data.py --apply`.

### Personnel directory

The employee directory is separate from the client monitoring portal. Super
Admin can see a cross-organization operational roster, but email, phone,
gender, date of birth, account IDs, and manager IDs are redacted; its summary
endpoint returns organization-level workforce counts. HR can manage the full
roster within authorized organizations. Office administrators, supervisors,
and command roles see only employees in their assigned offices or direct-report
scope, with private profile fields redacted. Employees can read their own
profile. Client viewers cannot access employee list/detail endpoints and must
use contract-scoped service monitoring; no employee identities are exposed to
clients. An organization's `service_type` is its primary configured service,
not an individual employee's service assignment.

### User and role administration

[Device binding Phase 1](device-binding.md) adds verified binding storage and
scoped sessions. It leaves existing accounts on the legacy flow below. [Phase 2](device-binding.md#phase-2-implementation)
adds opt-in Android signing, restricted first registration with face verification
and signed mobile login and refresh. Registration is blocked in production. Migrated accounts cannot use the legacy reset or password-only mobile
login. Suspending their mobile binding preserves scoped browser sessions.
[Phase 3](device-binding.md#phase-3-implementation) adds opt-in signed transfer,
face-verified loss reporting, HR recovery and the device management dashboard.
See `app/services/device_replacements.py` and `app/api/v1/endpoints/device_management.py`.
[Phase 4](device-binding.md#phase-4-implementation) adds opt-in WebAuthn, browser
session management, five-minute step-up and an independent notification queue.
See `app/services/web_security.py`, `app/services/device_notices.py` and
`scripts/provision_security.py`. Provision verified contacts before enabling
the flags. [ADR 0024](adr/0024-autentikasi-dua-faktor-web.md) extends enforcement to all
dashboard and portal roles. Enrolled accounts require their second factor even
if enforcement is disabled. See the onboarding procedure in device-binding.md.
Production device registration and replacement remain blocked.
[Phase 5A](apk-security.md) adds opt-in Android APK evidence to signed
device challenges. FastAPI evaluates release pins, attestation and runtime
signals in `app/services/apk_security.py` and `app/services/android_attestation.py`.
The client cannot set a verdict. Observe compatibility before enforcement.

With `DEVICE_BINDING_REQUIRED=true`, the first successful legacy login binds the
account to one mobile installation or web browser profile. The web BFF keeps
its browser identity in a persistent HttpOnly cookie and forwards it during
login and refresh. Use `DEVICE_BINDING_ENFORCE_ON_REFRESH=true` to check the
binding during refresh as well. Existing browser sessions without a device
cookie need to sign in again when refresh enforcement is enabled.

In **Akun & Hak Akses → Manajemen Pengguna**, HR Admins and Super Admins can
open **Kelola perangkat** and submit **Reset perangkat** with a reason.
FastAPI authorizes the reset, revokes all sessions for that account and
records it in the audit log. Have the employee sign in on the replacement
device first. Changing from mobile to web, switching browser profiles or
clearing the device cookie also requires a reset for a bound account.

The web `Pengguna & Peran` page is split into account and role management:

- Account creation is a four-step wizard: select tenant and identity details,
  select backend-provided roles, select any required office scope and optional
  employee link, then review the final access summary.
- Role options come from `GET /api/v1/admin/roles`; do not add a frontend-only
  role list that can diverge from backend validation. Supported role names
  include `super_admin`, `hr_admin`, `office_admin`, `supervisor`, `employee`,
  `auditor`, `squad_leader`, `bujp_admin`, `client_viewer`, and `korlap`.
- An account can have multiple role grants. Each grant may have its own
  organization and office scope.
- `PATCH /api/v1/admin/users/{user_id}/roles` replaces all role grants and
  is backend-authoritative. It requires at least one grant, validates the office
  belongs to the organization, blocks cross-tenant management, and logs the
  change. The UI must not be treated as authorization.
- Super Admin and HR can manage account grants; tenant admins remain restricted
  to their organizations. Super Admin, Auditor, and Client Viewer grants are
  displayed as sensitive and require explicit confirmation before expansion.
- The UI prevents an administrator from changing their own role grants,
  deactivating their own account, or removing their own account. Backend rules
  also prevent removing or deactivating the last active Super Admin.
- Account identity and employee identity remain separate models. Creating an
  account requires `employee_id` on `POST /api/v1/admin/users` unless its sole
  role is Super Admin. Only another Super Admin can create a global account,
  change its login email, or retire it. Retirement hides the account from
  the directory, revokes sessions and preserves the identity for audit history.
  See [Super Admin handover](device-binding.md#super-admin-handover).
  The selected employee must belong to the tenant and must not already be linked.
  Employee detail links use `/employees/{employee_id}` and must only be shown
  when the account has a persisted employee link.
- The account table separates tenant, active roles, office scope, and status.
  Super Admin sees tenant and office filters; HR/Admin scope remains tenant-
  bounded. Use `organization_id` and `office_id` query parameters for server-side
  filtering, not frontend-only filtering.
- Account cards show current-filter counts for total, active/inactive,
  employee-linked, client-viewer, office-scoped, and role-less accounts.
- The role tab consumes server role metadata, including `scope`,
  `grant_count`, and a module/action permission matrix for employees,
  attendance, biometrics, roster, reports, billing, and audit. The matrix is
  explanatory; FastAPI permission dependencies and tenant context remain the
  authoritative enforcement path.
- Preserve Indonesian labels in the UI while keeping API role names and module
  keys in English. Keep personnel profiles private. Only the Driver portal projects assigned driver names within authorized contracts.

### Biometric administration

The admin biometric dashboard uses `GET /api/v1/admin/biometrics/overview` for
real aggregate counts. Super Admin can inspect all organizations or select one;
HR and auditors are restricted to granted organizations; office administrators,
supervisors, and command roles receive only counts for their assigned office or
direct-report scope. The organization `service_type` is labeled as the primary
service and is not treated as an employee-level service assignment.

Enrollment review, individual template lifecycle actions, and detailed
enrollment records are limited to Super Admin and HR. Verification attempts
shown to administrators omit similarity scores, model versions, and rejection
details; employees can still read their own attempt history. The biometric
audit is available to Super Admin, HR within their tenant, and auditors within
their audit scope. Client viewers and ordinary employees do not see this admin
dashboard. Raw templates, embeddings, captures, and biometric images are never
returned by the dashboard.

Service-health status is computed from live backend checks. Model metadata and
encryption configuration are restricted to Super Admin; other roles receive
only a health summary. A threshold marked uncalibrated is not evidence of
validated accuracy. The visible per-service demo examples are fictional UI
illustrations, clearly labeled as simulations, are not persisted, and are not
mixed into operational counts, audit history, or verification results.

### Evidence, reports, and retention

Attendance evidence uses configured local or S3-compatible storage and
authorized, audited access. New attendance photos have a 61-day server cap (see [photo reports](rekap-berfoto.md)), and
[privacy controls](mobile-privacy-validation.md) cover purpose-specific face
consent, revocation, template and score cleanup, attendance GPS columns and
scoped audit retention. Production face recognition remains disabled pending
independent validation and formal release. Backup scripts and restore-verification
procedures are in `scripts/` and `docs/PRODUCTION_HARDENING.md`.

`/reports?mode=monitoring|rekap|tata-kelola` is one **Laporan** hub with one
authoritative backend source per metric (ADR `0003`): internal live monitoring
from `GET /api/v1/admin/dashboard/summary` (ADR `0002`), contract-scoped
`client_viewer` monitoring from `GET /api/v1/client-portal/overview`, period
**Rekap** from `GET /api/v1/reports/attendance` with audited CSV and Excel export at
`/reports/attendance/export`, and **Tata kelola** from
`GET /api/v1/reports/governance` (Super Admin only, optional `organization_id`,
aggregate counts only — never storage keys or biometric payloads). `GET
/api/v1/auth/permissions` returns `reports_modes` and
`reports_monitoring_source`, so the backend determines allowed modes and scope;
frontend role-preview tabs and client-side-only filters are removed, and
`client_viewer` nav access uses `client_portal.read` in addition to
`reports.read`. Backup/restore telemetry, consent/data-subject workflows, and
evidence-object integrity are labeled unmonitored where no application telemetry
exists. Personnel exports at `/reports/files/personnel` support Excel, CSV, and PDF
(ZIP for multiple PDFs). They require both export and personal detail rights.
Periods of 93–366 days use the report worker. See [Laporan](laporan-web.md). Dashboard organization inventories are organization-level counts and
are not narrowed by the selected office filter.

## 5. Source map

| Concern | Start here |
|---|---|
| Application startup, health, API prefix | `app/main.py`, `app/core/config.py` |
| API route registration | `app/api/v1/router.py` |
| SQLAlchemy entities | `app/models/entities.py` |
| Schema changes | `migrations/versions/` (Alembic; add a migration with model changes) |
| Authentication | `app/api/v1/auth.py`, `app/core/security.py` |
| Tenant/RBAC | `app/permissions/context.py`, `app/permissions/dependencies.py` |
| Attendance | `app/attendance/` |
| Cleaning operations | `app/cleaning/`, `mobile/lib/features/cleaning/` |
| Biometrics | `app/biometrics/` |
| Scheduling/shifts | `app/schedules/`, `frontend/src/app/(portal)/shift-templates/` |
| Rosters/BKO/handover | `app/roster/` |
| Guard patrol/SOS | `app/guard/` |
| Client portal | `app/client_portal/`, `docs/CLIENT_PORTAL.md` |
| Department & position taxonomy | `app/services/taxonomy_service.py`, `app/services/department_service.py`, `app/services/position_service.py`, `app/api/v1/endpoints/{departments,positions}.py`, `frontend/src/app/(portal)/structure/` |
| Reports and governance | `app/phase6/api.py`, `app/phase6/services.py`, `frontend/src/app/(portal)/reports/` |
| Billing | `app/billing/` |
| Web BFF and session | `frontend/src/app/api/`, `frontend/src/lib/api/`, `frontend/src/lib/auth/` |
| Web pages and shared UI | `frontend/src/app/(portal)/`, `frontend/src/components/` |
| Mobile routing and dependency setup | `mobile/lib/app/`, `mobile/lib/core/providers/` |
| Mobile feature flow | `mobile/lib/features/<feature>/{presentation,data,domain}/` |

`app/api/v1/router.py` is the backend route index. API paths are normally under
`/api/v1`; check `settings.api_v1_prefix` before assuming a deployment prefix.

## 6. Important invariants and limitations

- Keep tenant/office scope checks in backend services. UI filtering is not an
  authorization boundary.
- Add an Alembic migration for database changes; do not assume `create_all`
  updates deployed databases.
- Never add credentials, tokens, private keys, real user data, biometric
  captures, or generated secrets to source/docs. Use `.env.example` for names
  and safe placeholders only.
- Biometric thresholds require empirical calibration and privacy/legal review.
  A configuration flag is not an accuracy/PAD validation report.
- PostgreSQL RLS includes reporting policies and a read-only office pilot
  (0092). Use a dedicated non-owner login without BYPASSRLS and a trusted
  worker to supply actor and organization per transaction. The web application
  still enforces every query and relationship scope.
- Migrations 0094 and 0095 withdraw unscoped reporting grants and add
  a dedicated security metadata reader. Compare staging with
  [the catalog query](../scripts/rls-inventory.sql). Do not rerun the historical
  apply_rls helper on a migrated database as it grants broad reporting access.
  The web security center uses independent server-side scope checks and an
  allowlist of events. It never requires the reporting or worker credentials.
- Migration 0096 adds critical_approvals outside the legacy reporting role.
  Critical actions in staging, production and MFA-enabled development require
  a different authorized reviewer in the security center. A pending HTTP 409
  requires review and a matching resubmission within 15 minutes. Preserve
  approver availability before rollout. Audit metadata uses the server request
  ID for authenticated requests. Never put secrets in reasons or notes.
- Migration 0093 invalidates existing web sessions. New web families have
  a fixed 12-hour expiry. Only explicit user activity or successful step-up
  renews the 30-minute idle window. Aggregate monitor mode skips idle expiry
  and requires fresh verification to return to administration.
- The 90-day evidence rule does not mean all data classes are automatically
  deleted after 90 days.
- Roster and billing are preview-only, and the live client-portal route is
  hidden in production unless `NEXT_PUBLIC_PREVIEW_PAGES_ENABLED=true`. Never
  treat preview data as backend behavior or replace API errors with plausible
  sample data.
- Backend tests use `tests/conftest.py`, which drops and recreates tables in
  `DATABASE_URL`. Always point it at a disposable dedicated test database, not
  the Compose/dev/production database. If cleanup fails because of leftover
  dependent objects, stop and inspect the test database; do not broaden cleanup
  against another database.

For production caveats and operator steps, read `docs/PRODUCTION_HARDENING.md`.
For stage-specific design and verification, read the matching `docs/PHASE*.md`.

## 7. Safe local commands

```bash
# Runtime status and logs
docker compose ps
docker compose logs --tail=100 api web

# Backend (activate the project Python environment first)
alembic heads
alembic upgrade head
scripts/test-isolated.sh  # provisions and verifies a disposable database

# Web
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build

# Mobile
cd mobile
flutter analyze
flutter test
```

Do not print `.env` values into logs or tool output. Do not restart or migrate a
running production stack unless explicitly asked and the deployment plan is
clear.

## 8. Working protocol for any coding model

1. Read this file, then inspect the target module and its adjacent tests/docs.
2. Confirm current routes, schemas, permissions, and migration state before
   changing behavior.
3. Reuse existing service/repository/UI patterns; make the smallest complete
   change and update directly related documentation.
4. Add focused tests for behavior changed. Verify against the exact supported
   database/runtime, with destructive fixtures isolated to a disposable test
   database.
5. Report what changed, checks run, what could not be verified, and any
   migration or operational action still required.
