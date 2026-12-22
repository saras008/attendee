# Phase 4 — Attendance Engine, Schedules, Geofencing, Offline Sync, and Workflows

Phase 4 builds directly on the applied Phase 1–3 backend. It adds an authoritative attendance engine,
effective-dated schedules and policies, PostGIS geofencing, one-time biometric-attendance sessions,
deterministic calculations, breaks, offline batch synchronization, approvals/corrections, reporting,
and Phase 4-specific security instrumentation. No Phase 1–3 endpoint contract was removed or changed.

The pre-implementation blueprint is in [`PHASE4_DESIGN.md`](PHASE4_DESIGN.md). This document records the
implemented system and the validation actually run.

## Scope and architecture

```mermaid
flowchart TB
    Client[Mobile / HR client] -->|JWT + evidence| API[FastAPI /api/v1]
    API --> Ctx[TenantContext + RBAC]
    API --> Rate[Redis rate limits]
    Ctx --> Schedule[Effective-dated schedule resolver]
    Ctx --> Policy[Effective-dated policy resolver]
    Schedule --> Engine[Attendance engine]
    Policy --> Engine
    Engine --> Session[One-time attendance session]
    Session --> Bio[Phase 3 biometric verification service]
    Bio --> Pipe[Existing bounded face pipeline]
    Engine --> Geo[PostGIS ST_DWithin / ST_Distance]
    Geo --> PG[(PostgreSQL 16 + PostGIS)]
    Engine --> Calc[Deterministic calculation engine]
    Calc --> PG
    Engine --> Audit[Attendance audit + exception codes]
    Sync[Offline batch sync] --> Engine
    Approvals[HR / office admin / supervisor] --> PG
    Reports[Reporting queries] --> PG
```

The backend is authoritative:

- Employee, organization, office scope, and user identity come from the JWT/`TenantContext`.
- Clients submit evidence only: coordinates, device timestamp, Phase 3 token/nonce/challenge/frames,
  idempotency key, and client event ID.
- The server computes workday, schedule, policy, geofence result, biometric result, attendance status,
  late/early/overtime minutes, approval state, and exception codes.
- Client-provided `employee_id`, `organization_id`, `attendance_status`, `late_minutes`,
  `overtime_minutes`, `face_verified`, `liveness_passed`, and `geofence_passed` are not accepted by
  the attendance schemas.
- Phase 4 calls Phase 3 `biometric_verification.create_session()` and
  `biometric_verification.verify()` directly; no face logic is duplicated.
- Holiday and leave lookups are read-only. Phase 4 does not create leave or auto-approve absence.

## Database changes

Alembic revision `0004_attendance` depends on `0003_biometrics`. It adds 19 tables and extends
`attendance_records` and `offices`. SQLAlchemy metadata in `app/models/entities.py` remains the source
of truth.

| Area | Tables / changes |
| --- | --- |
| Schedules | `work_schedules`, `work_schedule_days`, `shifts`, `shift_rotations`, `shift_rotation_items`, `shift_rotation_assignments`, `employee_schedule_assignments`, `employee_shift_assignments` |
| Policy and calendar | `attendance_policies`, `company_holidays`, `leave_absences` |
| Attendance evidence | `attendance_sessions`, `attendance_events`, `attendance_breaks`, `attendance_exceptions`, `attendance_sync_batches` |
| Workflow | `attendance_approvals`, `attendance_correction_requests`, `attendance_audit_logs` |
| Extended `attendance_records` | `schedule_id`, `shift_id`, `attendance_date`, scheduled/actual times, check-in/out statuses, `attendance_status`, late/early/work/overtime minutes, `policy_snapshot`, `approval_status`, and supporting indexes/constraints |
| Extended `offices` | additive `geofence_override_enabled`; existing generated PostGIS `location` column and GiST index are used for all distance decisions |

Important schema properties:

- Effective-dated schedule/shift assignments and policies use non-overlapping PostgreSQL `daterange`
  exclusion constraints backed by `btree_gist`; historical assignments and policy definitions are not
  silently rewritten.
- Office-specific policies take precedence over organization-wide policies for the resolved workday.
- Applicable policy values are stored in `attendance_records.policy_snapshot`, so later policy edits
  do not change historical calculations.
- One unique constraint still scopes idempotency keys to `(employee_id, idempotency_key)`, and a partial
  unique index permits at most one non-rejected/non-cancelled record per employee/workday.
- `attendance_records.received_at` remains nullable because the Phase 1 migration created it that way.
  APIs expose the field as optional rather than changing the legacy applied migration.
- Only redacted audit metadata is written. Avoid putting images, embeddings, tokens, nonces, raw
  coordinates, or session secrets in audit fields.

## Functional behavior

### Schedules and shifts

- **Fixed:** `WorkScheduleDay` rows define each weekday's start/end, break, grace, and working flag.
  `end_time <= start_time` represents an overnight shift.
- **Rotating:** `ShiftRotationItem` order is anchored by `ShiftRotationAssignment.cycle_start_date`.
  An explicit `EmployeeShiftAssignment` overrides the rotation.
- **Flexible:** required minutes, core start/end, and an attendance window are resolved from the
  schedule; the server evaluates duration and core-presence compliance.
- Local times are interpreted with `ZoneInfo`; persisted timestamps are UTC-aware.

### Policy and geofence

- Default geofence radius is 100 m. An office may opt into its own radius via
  `geofence_override_enabled`.
- Default maximum GPS accuracy is 50 m and default clock skew tolerance is 300 s.
- Distances are computed only by PostgreSQL/PostGIS `ST_DWithin` and `ST_Distance` against
  `offices.location`; no Python haversine result or client distance is trusted.
- Poor GPS accuracy, invalid coordinates, device clock inconsistency, outside-geofence evidence, and
  unverified biometrics result in an explicit status/exception rather than approved attendance.

### Check-in / check-out and biometrics

- `POST /api/v1/attendance/sessions` creates a one-time attendance session wrapping a Phase 3
  verification session. The client receives both tokens/nonces/challenges once.
- `POST /api/v1/attendance/check-in` and `/check-out` consume the session atomically, verify the Phase 3
  evidence, run geofence and schedule/policy gates, and persist an immutable `attendance_event` plus an
  `attendance_record`.
- Session replay is rejected. Idempotent evidence replay returns HTTP 200 with `duplicate: true` and the
  original attendance/event IDs.
- Breaks are started and ended through explicit endpoints; open breaks are not counted toward work
  minutes. The policy can cap total break minutes.

### Calculations

`app/attendance/services/calculator.py` is pure and deterministic: no database access, no wall-clock
reads, whole-minute floor arithmetic, and identical inputs always produce identical outputs. It handles:

- late minutes using core start for flexible schedules and scheduled start otherwise;
- early departure from scheduled end or flexible required minutes;
- actual work minutes after counted breaks;
- optional overtime with minimum and daily caps;
- holiday, approved-leave, rest-day, unassigned-shift, and schedule-mismatch exception codes;
- non-working-day work that is neither marked late nor overtime.

### Offline synchronization

- Batches contain at most 50 items by default; identity comes from the JWT.
- Client event IDs and idempotency keys detect replay. A replayed event with altered device time is
  explicitly rejected as `altered_event`.
- Server receipt time is authoritative. Future, stale (default 1,440 minutes), and pre-session device
  timestamps are rejected.
- Each item is processed in its own savepoint so partial batches are possible.
- Offline submissions are forced to `pending_review`; device clock skew does not invalidate an otherwise
  valid in-window offline geofence check because staleness is checked separately.
- Batch replay returns the original stored result rather than reprocessing evidence.

### Approvals, corrections, and reporting

- Supervisors, office admins, and HR/super admins approve or reject within their existing tenant,
  office, and direct-report scopes. Self-approval is denied.
- Corrections are limited to `actual_check_in`, `actual_check_out`, `late_minutes`,
  `early_departure_minutes`, `actual_work_minutes`, `overtime_minutes`, and `attendance_status`.
  Status corrections are limited to `present`, `late`, and `pending_review`. Original events remain
  immutable and every decision is audited.
- Reporting endpoints expose paginated records, events, exceptions, approval history, attendance audit,
  and summary aggregates with tenant isolation.

## Endpoint inventory

Total OpenAPI paths after Phase 4: **88** (51 from Phases 1–3 plus 37 new paths). All application paths
are under `/api/v1`; health paths are at the root.

### Administration: schedules, shifts, assignments, policies, calendar

| Method | Path |
| --- | --- |
| GET, POST | `/api/v1/admin/schedules` |
| GET, PATCH | `/api/v1/admin/schedules/{schedule_id}` |
| GET, POST | `/api/v1/admin/shifts` |
| GET, PATCH | `/api/v1/admin/shifts/{shift_id}` |
| GET, POST | `/api/v1/admin/shift-rotations` |
| GET, PATCH | `/api/v1/admin/shift-rotations/{rotation_id}` |
| POST | `/api/v1/admin/shift-rotations/{rotation_id}/items` |
| GET, POST | `/api/v1/admin/employees/{employee_id}/schedule` |
| GET | `/api/v1/admin/employees/{employee_id}/schedule/current` |
| GET, POST | `/api/v1/admin/employees/{employee_id}/shift` |
| GET | `/api/v1/admin/employees/{employee_id}/shift/current` |
| GET, POST | `/api/v1/admin/attendance-policies` |
| GET, PATCH | `/api/v1/admin/attendance-policies/{policy_id}` |
| GET, POST | `/api/v1/admin/company-holidays` |
| GET, POST | `/api/v1/admin/leave-absences` |

Writes require organization-admin roles (`super_admin` or `hr_admin`); reads remain tenant-scoped.

### Employee attendance and workflow

| Method | Path |
| --- | --- |
| POST | `/api/v1/attendance/sessions` |
| DELETE | `/api/v1/attendance/sessions/{session_id}` |
| POST | `/api/v1/attendance/check-in` |
| POST | `/api/v1/attendance/check-out` |
| POST | `/api/v1/attendance/breaks/start` |
| POST | `/api/v1/attendance/breaks/end` |
| GET | `/api/v1/attendance/breaks` |
| POST | `/api/v1/attendance/sync/batches` |
| GET | `/api/v1/attendance/sync/batches/{batch_id}` |
| GET | `/api/v1/attendance/records` |
| GET | `/api/v1/attendance/records/{record_id}` |
| GET | `/api/v1/attendance/summary` |
| GET | `/api/v1/attendance/events` |
| GET | `/api/v1/attendance/exceptions` |
| GET | `/api/v1/attendance/audit` |
| GET, POST | `/api/v1/attendance/corrections` |
| POST | `/api/v1/attendance/corrections/{correction_id}/approve` |
| POST | `/api/v1/attendance/corrections/{correction_id}/reject` |
| GET | `/api/v1/attendance/approvals/pending` |
| POST | `/api/v1/attendance/approvals/{record_id}/approve` |
| POST | `/api/v1/attendance/approvals/{record_id}/reject` |
| GET | `/api/v1/attendance/approvals/{record_id}/history` |

The session, check-in, check-out, and batch-sync routes apply Redis-backed per-user rate limits using
`attendance_rate_limit_max` and `attendance_rate_limit_window_seconds` (defaults: 30 / 60 s). This
inherits the existing fail-open behavior if Redis is temporarily unavailable.

## Configuration defaults

Added to `app/core/config.py` and `.env.example`:

| Setting | Default |
| --- | --- |
| `default_geofence_radius_meters` | 100 |
| `attendance_session_ttl_seconds` | 600 |
| `attendance_rate_limit_max` | 30 |
| `attendance_rate_limit_window_seconds` | 60 |
| `attendance_max_sync_items` | 50 |
| `attendance_max_gps_accuracy_meters` | 50.0 |
| `attendance_max_clock_skew_seconds` | 300 |
| `attendance_offline_window_minutes` | 1440 |
| `attendance_default_timezone` | Asia/Jakarta |

## Validation evidence

Commands were run against local PostgreSQL 16.4 + PostGIS 3.4.3 through SQLAlchemy/asyncpg,
Python 3.12.9, on macOS arm64.

### Tests

```bash
DATABASE_URL="postgresql+asyncpg://attendance:local-dev-password@localhost:5432/attendance_test" \
  pytest -q
```

Result: **80 passed, 1 warning in 129.39s**.

The warning is the pre-existing Starlette/HTTPX `TestClient` deprecation notice, not a test failure.
The nine Phase 4 tests are in `tests/test_attendance_units.py` and `tests/test_attendance_api.py` and
cover deterministic calculations, overnight/fixed/flexible schedule resolution, PostGIS geofence
distance and GPS accuracy, check-in/check-out with biometric verification and replay, outside-geofence
review with approval and audited correction, offline partial-batch synchronization and replay, and
schedule/policy admin RBAC with overlap rejection. The other 71 tests are the unchanged Phase 1–3
regression suite.

Phase 4 subset before the full run: **9 passed, 1 warning in 18.00s**.

### Migrations

```bash
DATABASE_URL="postgresql+asyncpg://attendance:local-dev-password@localhost:5432/attendance_migtest" \
  alembic downgrade base
DATABASE_URL="postgresql+asyncpg://attendance:local-dev-password@localhost:5432/attendance_migtest" \
  alembic upgrade head
```

The complete down/up round trip through `0001_initial` → `0004_attendance` completed with no errors.
`0004_attendance` downgrade drops its FKs, constraints, indexes, tables, and added columns in the
correct order and restores the legacy `(employee_id, idempotency_key)` unique constraint.

### Alembic drift

`alembic check` still fails on **pre-existing Phase 1/2 metadata drift** carried forward from Phase 3,
including `employee_offices` vs `employees_offices`, timestamp nullability, legacy users/employees
constraint differences, and PostGIS-managed objects such as `spatial_ref_sys` and `offices.location`.
No Phase 4 table, column, index, or constraint appears in the diff after the schema alignment made in
this phase. Applied `0001`–`0003` migrations were intentionally not edited, and no autogenerated
migration was applied. This remains a cleanup item before relying on Alembic autogeneration.

### OpenAPI and import checks

- `app.openapi()` loads successfully with **88 paths**.
- `python -m compileall -q app migrations tests benchmarks` passed.
- Static Phase 4 routes are registered before dynamic catch-all routes.

### Docker Compose

```bash
docker compose config -q
docker compose up --build -d api
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS http://127.0.0.1:8000/health/ready
```

Results:

- `docker compose config -q`: passed with no output.
- `/health/live`: `{"status":"alive"}`
- `/health/ready`: `{"status":"ready"}`
- API logs confirm `Running upgrade 0003_biometrics -> 0004_attendance` followed by successful
  application startup.
- Container limits remain 2 vCPU / 2 GiB; model weights are mounted read-only and are not copied into
  the image.

### Benchmark

`benchmarks/benchmark_attendance.py` was run against the migrated local database with all seed rows
rolled back. Full raw output is in [`PHASE4_BENCHMARK.json`](PHASE4_BENCHMARK.json).

| Measurement | Result |
| --- | --- |
| 1,000 deterministic employee-day calculations (50 warmups) | mean 0.013 ms, p95 0.025 ms, ~78,401 ops/s |
| 1,000 sequential PostGIS geofence validations (50 warmups) | mean 0.734 ms, p95 1.081 ms, ~1,363 ops/s |
| Calculation outcomes | 648 present, 352 late |
| Geofence outcomes | 169 inside, 881 outside |

The benchmark measures component latency only. It does **not** measure HTTP latency, JWT overhead,
biometric inference, Redis, concurrent users, or production capacity.

## Limitations and production caveats

- **No split-shift support.** Rotating schedules support regular cycles only.
- Tenant isolation is application-layer; **PostgreSQL row-level security is not implemented**.
- The existing `TenantContext.is_auditor` caveat remains when `auditor` is combined with
  `super_admin`, `hr_admin`, or `office_admin`. The attendance audit route uses explicit
  administrative read access.
- Existing redaction matches exact lowercase key names; Phase 4 audit code strips evidence fields,
  but callers must still avoid placing images, embeddings, keys, tokens, nonces, or raw coordinates in
  metadata.
- Offline sessions must be issued while online. There is no offline token minting, device attestation,
  or hardware-backed clock verification.
- Holiday/leave data is read-only in this phase; no external HRIS synchronization is implemented.
- Phase 3 biometric caveats remain: threshold is uncalibrated unless explicitly configured, the
  challenge-based liveness check is not ISO-certified presentation attack detection, Haar fallback is
  only an availability fallback, and the model catalog is marked `not_calibrated`.
- No accuracy, FAR, FRR, PAD certification, concurrent load-test result, or production-readiness claim
  is made.
- MFA, account lockout, production log shipping, Flutter/mobile client work, and web admin frontend
  work are out of scope.

## Delivery contents

The final archive `smart-attendance-phase4.zip` contains the complete Phase 1–4 backend source, tests,
migrations, benchmarks, documentation, Dockerfile, Compose file, dependency manifests, and
`.env.example`. It excludes `.env`, caches, bytecode, `.DS_Store`, ONNX model weights, and all ZIP
files. The verified archive has **186 entries**, passes `unzip -t`, and contains no excluded artifacts.
Model download URLs and checksums are documented in [`models/README.md`](../models/README.md).

This implementation is **not claimed to be production ready**. The limitations above and the production
checklist in [`PHASE3.md`](PHASE3.md) require independent review and environment-specific validation.
