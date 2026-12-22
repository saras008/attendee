# Phase 4 — Architecture Design (pre-implementation)

This document records the design produced after auditing Phases 1–3. It is the blueprint for the
implementation; final validated results are documented in `docs/PHASE4.md`.

## 1. Architecture

```mermaid
flowchart TB
    Client[Mobile / HR client] -->|JWT| API[FastAPI /api/v1]
    API --> Ctx[TenantContext + RBAC]
    Ctx --> Sched[Schedule engine]
    Ctx --> Policy[Attendance policy engine]
    Ctx --> Engine[Attendance engine]
    Engine --> Session[One-time attendance session]
    Session --> Bio[Phase 3 biometric verification service]
    Bio --> Pipeline[Existing face pipeline]
    Engine --> Geo[PostGIS geofence service]
    Geo --> PG[(PostgreSQL 16 + PostGIS)]
    Engine --> Calc[Deterministic calculation engine]
    Calc --> PG
    Engine --> Audit[Attendance audit + exceptions]
    Audit --> PG
    Sync[Offline batch sync] --> Engine
    Approvals[HR / supervisor workflow] --> PG
    Reports[Reporting APIs] --> PG
    API --> Redis[(Redis 7 rate limits)]
```

The backend is authoritative. Clients submit evidence only; the server computes identity, workday,
schedule, policy, geofence, liveness, verification, status, late/early/overtime values, and approvals.

## 2. Attendance state machine

```mermaid
stateDiagram-v2
    [*] --> issued: attendance session issued
    issued --> consumed: token/nonce accepted once
    consumed --> verified: gates passed
    consumed --> review_required: threshold uncalibrated / offline / outside geofence
    consumed --> rejected: failed biometric / invalid evidence / expired session
    verified --> open: check-in persisted
    review_required --> pending_approval
    open --> completed: check-out persisted
    pending_approval --> approved: authorized approver
    pending_approval --> rejected: authorized rejection
    completed --> corrected: correction approved
    corrected --> completed: adjustment applied with audit trail
```

`attendance_records.attendance_status` is the operational state; `approval_status` is a separate
workflow dimension. Rejected evidence is never silently converted to approved attendance.

## 3. Database relationships

```mermaid
erDiagram
    ORGANIZATION ||--o{ WORK_SCHEDULE : owns
    ORGANIZATION ||--o{ SHIFT : owns
    ORGANIZATION ||--o{ ATTENDANCE_POLICY : owns
    ORGANIZATION ||--o{ ATTENDANCE_RECORD : owns
    EMPLOYEE ||--o{ EMPLOYEE_SCHEDULE_ASSIGNMENT : has
    EMPLOYEE ||--o{ EMPLOYEE_SHIFT_ASSIGNMENT : has
    WORK_SCHEDULE ||--o{ WORK_SCHEDULE_DAY : defines
    SHIFT_ROTATION ||--o{ SHIFT_ROTATION_ITEM : orders
    ATTENDANCE_RECORD ||--o{ ATTENDANCE_EVENT : records
    ATTENDANCE_RECORD ||--o{ ATTENDANCE_BREAK : contains
    ATTENDANCE_RECORD ||--o{ ATTENDANCE_CORRECTION_REQUEST : adjusted_by
    ATTENDANCE_RECORD ||--o{ ATTENDANCE_APPROVAL : reviewed_by
    ATTENDANCE_RECORD ||--o{ ATTENDANCE_EXCEPTION : raises
    ATTENDANCE_SYNC_BATCH ||--o{ ATTENDANCE_EVENT : imports
    BIOMETRIC_VERIFICATION_ATTEMPT ||--o{ ATTENDANCE_EVENT : supports
```

Effective-dated assignments use non-overlapping `daterange` exclusion constraints. Historical
schedule and policy definitions are never mutated by assignment changes; attendance records store a
`policy_snapshot`.

## 4. Schedule engine

- **Fixed**: `WorkScheduleDay` rows provide working-day flag, start/end, break, and grace for each
  weekday. Overnight is represented by `end_time <= start_time`.
- **Rotating**: `ShiftRotationItem` defines the cycle order; `ShiftRotationAssignment.cycle_start_date`
  anchors the rotation. Explicit `EmployeeShiftAssignment` takes precedence.
- **Flexible**: `WorkSchedule.required_minutes`, `core_start/core_end`, and attendance window fields
  define the permitted range. The server calculates duration and core-presence compliance.
- All local times are resolved with `ZoneInfo` using organization/schedule timezone. Persisted
  timestamps are UTC-aware.

## 5. Policy and geofence

`AttendancePolicy` is effective-dated and may be office-specific. On each decision the server stores
the exact applicable values in `attendance_records.policy_snapshot`. Geofence validation uses
`ST_DWithin`/`ST_Distance` on the PostGIS `offices.location` geography column and GiST index. GPS
accuracy, coordinate validity, and clock skew are server-controlled. Outside-geofence and poor
accuracy never produce approved attendance.

## 6. Biometric integration

Phase 4 calls `biometric_verification.create_session()` and `biometric_verification.verify()`
directly. The attendance session binds the Phase 3 verification session to an employee, office,
event type, and expiry. Check-in evidence carries the Phase 3 token/nonce/challenge/frames — not a
client boolean. Both attendance and biometric sessions are one-time and expire.

## 7. Offline synchronization

A batch carries signed-in employee identity from JWT, client event IDs, idempotency keys, original
device timestamps, and evidence sessions issued while online. The server records `server_received_at`,
detects stale/future timestamps and replay, processes each item in a savepoint, returns per-item
results, and leaves outside-geofence/unverified items pending or rejected. Device time is evidence,
never authority.

## 8. Approval and exceptions

Explicit exception codes cover every rejection reason. Supervisors, office admins, and HR admins are
scoped by existing `TenantContext` rules. Self-approval is denied. Corrections are applied as audited
adjustments to calculation fields; original event evidence is immutable.
