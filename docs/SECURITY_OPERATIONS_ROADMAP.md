# Security Operations Roadmap (T8)

This document captures the architecture needed for BUJP/security operations features. It is intentionally **not** a fake implementation; it defines domain boundaries, data model, RBAC/audit constraints, and rollout checks.

## Scope

- Shift assignment and backup replacement by Danru (command post leader)
- Patrol checkpoints/scans
- Client SLA/man-days reporting

## Principles

- **Backend authoritative**: schedules, assignments, geofence/patrol validity, SLA calculations.
- **Append-only evidence**: patrol scans, assignment overrides, approvals, and escalations are immutable audit events; corrections create new records.
- **No PII/secret logging**: no tokens, raw biometrics, raw coordinates in logs; store coordinates only where required, with retention and access controls.
- **RBAC + office scope**: every endpoint validates permission and `office_ids`/site scope; 403 outside scope.
- **Idempotency**: mobile scan/checkpoint submissions use `client_event_id` and idempotency keys; duplicates return safe replay.

## Domain Model

### 1) Shift & Backup Assignment

Tables (proposed):
- `security_posts` - site/post metadata, organization_id, office/site_id, geofence/checkpoint config.
- `shift_templates` - shift times, grace, required headcount, role.
- `shift_assignments` - employee_id, post_id, shift_template_id, date/window, status (`assigned|checked_in|completed|missed|replaced|cancelled`).
- `shift_assignment_overrides` - append-only replacement record: assignment_id, replaced_employee_id, replacement_employee_id, requested_by, approved_by_danru, reason, effective_at, status.
- `command_roles` / `employee_command_scopes` - Danru/supervisor scope by office/site/post.

Rules:
- Danru can assign backup only within their command scope.
- Replacement creates override event; original assignment remains auditable.
- Attendance check-in can validate against active assignment/post (optional policy flag).
- Notifications/escalations emitted on missed check-in or unfilled backup.

### 2) Patrol Checkpoints

Tables (proposed):
- `patrol_routes` - office/site, schedule, optional time window. Checkpoint order is a display/planning hint only; it is never enforced.
- `patrol_checkpoints` - route_id, name/code, lat/lng/radius, NFC/QR token hash, order, tolerance.
- `patrol_runs` - assigned guard/Danru, route, planned window, status.
- `patrol_scan_events` - append-only: run_id, checkpoint_id, scanned_at/device_at, GPS accuracy, geofence result, scan method, client_event_id, idempotency_key, sync_status, rejection_reason.

Rules:
- Scan validity computed server-side: checkpoint token validity, geofence, time window. Scan order is not enforced; every checkpoint in the assigned route must be scanned, and unscanned checkpoints are recorded as skips at finalize.
- Offline scans go through sync batches and default to `pending_review` or policy-defined review state.
- Missed checkpoint generates exception/escalation event; do not mutate historical scan.

### 3) SLA / Man-days

Read models (materialized views or batch facts):
- `man_day_facts` - per employee/site/date/shift: planned_minutes, actual_minutes, attendance_status, approved_status, source.
- `client_sla_contracts` - site/client, required coverage, shift/headcount, response/patrol SLA.
- `sla_evaluations` - period, contract_id, metric, target, actual, breach_count, evidence refs.

Rules:
- Compute from approved/finalized attendance + patrol facts; pending_review excluded or flagged.
- Reports are scoped by client/site permission; export/audit logged.
- Heavy aggregates run async (job/queue), not in request-time raw scans.

## API / RBAC Matrix (high level)

| Capability | employee | supervisor | office_admin | hr_admin | auditor | super_admin | danru |
|---|---:|---:|---:|---:|---:|---:|---:|
| View own assignments | Y | Y | Y | Y | Y | Y | Y |
| View scoped assignments | N | direct reports/scope | office scope | org | org read | all | command scope |
| Create/override backup | N | limited | office scope | org | N | all | command scope |
| Scan patrol checkpoint | Y (assigned) | Y | Y | Y | N | Y | Y |
| View patrol exceptions | N | scope | office scope | org | org read | all | command scope |
| View SLA/man-days | N | scope summary | office scope | org | org read | all | scope summary |

## Observability / Verification

- Metrics: queue depth, sync batch outcomes, scan validity rates, missed checkpoint count, backup fill time, SLA breach counts.
- Audit actions: `shift.override_created`, `patrol.scan_recorded`, `patrol.scan_rejected`, `sla.report_exported`.
- Tests: RBAC matrix integration tests, idempotent scan replay, offline batch pending_review, geofence/time window rejection, SLA aggregation fixtures.

## Rollout

1. Schema/migrations for assignments, overrides, patrol, SLA facts.
2. Read-only APIs + admin UI for templates/routes.
3. Mobile scan/assignment flows with durable offline queue.
4. SLA materialization jobs and exports.
5. Load/perf test patrol scan ingestion and report generation.
