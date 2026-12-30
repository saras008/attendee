# Phase 2 — Organization & Employee Management

Phase 2 adds tenant-aware organization, office, department, position, employee, employee-office
assignment, employee account, CSV import, and audit-log capabilities to the Phase 1 FastAPI
backend. It does **not** add attendance check-in/check-out, geofence enforcement, face
recognition, or biometric storage/processing.

## Change summary

- Added full CRUD/status lifecycle for organizations, offices, departments, and positions.
- Added employee CRUD, soft delete, status/employment-status updates, and office assignments.
- Added employee account creation, activation, password reset, and scoped role grants.
- Added application-level multi-tenant authorization with organization- and office-scoped role grants.
- Added CSV template, validation, dry-run, partial or atomic import, duplicate detection, and audit records.
- Added paginated, filtered, searched, and sortable list endpoints.
- Added audit logging with redaction of password/token/biometric-style keys.
- Added `users.token_version` so access tokens are invalidated when an account is disabled or its password is reset.
- Added PostGIS generated `geography(Point,4326)` column and GiST index for office locations.
- Kept Phase 1 stack and endpoints: FastAPI, Python 3.12, SQLAlchemy 2.x async, Alembic, PostgreSQL 16 + PostGIS, Redis 7, JWT, Argon2, Pytest + HTTPX, Docker Compose.

## New and changed files

### New application files

- `app/permissions/context.py`, `app/permissions/dependencies.py`
- `app/repositories/base.py`, `app/repositories/employees.py`, `app/repositories/tenant.py`
- `app/services/_utils.py`, `app/services/audit_service.py`, `app/services/organization_service.py`,
  `app/services/office_service.py`, `app/services/taxonomy_service.py`,
  `app/services/employee_service.py`, `app/services/employee_account_service.py`,
  `app/services/employee_import_service.py`
- `app/api/v1/endpoints/organizations.py`, `offices.py`, `departments.py`, `positions.py`,
  `employees.py`, `employee_accounts.py`, `employee_imports.py`, `audit.py`
- `app/api/v1/pagination.py`, `app/core/rate_limit.py`
- `app/schemas/` package (organization, office, taxonomy, employee, account, employee_import,
  audit, common, and Phase 1 re-exports)
- `migrations/versions/0002_organization_employee.py`
- `docs/PHASE2.md`
- `tests/test_organizations.py`, `test_offices.py`, `test_taxonomy.py`, `test_employees.py`,
  `test_accounts.py`, `test_imports.py`, `test_audit.py`, `test_tenant_isolation.py`

### Changed files

- `app/models/entities.py`: Phase 2 constraints, columns, and tenant-safe composite foreign keys.
- `app/schemas.py`: converted to a package with backward-compatible re-exports.
- `app/core/config.py`: Phase 2 rate-limit and CSV import settings.
- `app/core/dependencies.py`: token-version validation.
- `app/core/security.py`: access tokens carry `ver`.
- `app/core/exceptions.py`: safe client-facing domain errors.
- `app/api/v1/auth.py`: login/refresh honor `token_version`.
- `app/api/v1/router.py`: Phase 2 router wiring.
- `app/main.py`: safe validation and unhandled error handlers.
- `app/bootstrap.py`: creates `DEFAULT` organization before bootstrap role/user creation.
- `tests/conftest.py`: per-test database reset/seed and request-loop-scoped test sessions.
- `docker-compose.yml`: fixed Redis healthcheck YAML interpolation.
- `.env.example`, `README.md`: Phase 2 configuration and documentation.

## Database schema

`0002_organization_employee.py` upgrades the Phase 1 schema. The model metadata in
`app/models/entities.py` is the single source of truth for SQLAlchemy.

- `organizations`: `id`, unique `code`, `name`, description/contact/address, `timezone`, `status`,
  selfie retention fields, `created_at`, `updated_at`, `deleted_at`. Status is constrained to
  `active`/`inactive`.
- `offices`: `id`, `organization_id`, `name`, org-unique `code`, address, `latitude`, `longitude`,
  `geofence_radius`, `timezone`, `status`, timestamps/soft delete. Generated
  `location geography(Point,4326)` uses `ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)` and
  has a GiST index. Checks enforce valid coordinates, positive radius, and valid status.
- `users`: `id`, `organization_id`, globally unique `email`, `full_name`, `password_hash`,
  `is_active`, `token_version`, timestamps.
- `roles` / `user_roles`: named roles with optional organization and office grant scope;
  `user_roles` has a unique scope constraint on `(user_id, role_id, organization_id, office_id)`.
- `refresh_tokens`: hashed opaque refresh tokens with `family_id`, expiry, revocation, and creation time.
- `departments` / `positions`: org-scoped, code-unique, timestamped, soft-deletable taxonomy with `active`/`inactive` status.
- `employees`: `id`, `organization_id`, org-unique `employee_number` and `email`, profile fields,
  `employment_type`, `employment_status`, `status`, department/position/manager references, unique
  tenant-scoped `user_id`, timestamps, soft delete. Composite tenant foreign keys prevent
  cross-organization references.
- `employees_offices`: composite primary key `(employee_id, office_id)`, `organization_id`,
  `is_primary`, `created_at`, and composite tenant foreign keys to employees/offices.
- `attendance_records`: Phase 1 foundation remains, but no attendance API is enabled in this phase.
- `audit_logs`: `organization_id`, `actor_id`, `action`, `resource_type`, `resource_id`, redacted
  `before_data`/`after_data`, `ip_address`, `metadata`, `created_at`.

Tenant isolation is enforced in application services through `TenantContext`. PostgreSQL row-level
security is deliberately not implemented in this phase because direct-session transaction context
and policy enforcement would need a separate threat-model review.

## Endpoint list

All `/api/v1` endpoints require `Authorization: Bearer <access_token>` unless noted. List
endpoints accept `page`, `page_size`, `sort_by`, and `sort_dir` where implemented; `page_size` is
limited to 1–100.

### Public health

- `GET /health/live`
- `GET /health/ready`

### Authentication and Phase 1 admin

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `GET /api/v1/admin/overview`

### Organizations

- `POST /api/v1/organizations`
- `GET /api/v1/organizations`
- `GET /api/v1/organizations/{organization_id}`
- `PATCH /api/v1/organizations/{organization_id}`
- `PATCH /api/v1/organizations/{organization_id}/status`
- `PATCH /api/v1/organizations/{organization_id}/config`

### Offices

- `POST /api/v1/offices?organization_id=...`
- `GET /api/v1/offices`
- `GET /api/v1/offices/{office_id}`
- `PATCH /api/v1/offices/{office_id}`
- `PATCH /api/v1/offices/{office_id}/status`

### Departments and positions

- `POST /api/v1/departments?organization_id=...`
- `GET /api/v1/departments`
- `GET /api/v1/departments/overview`
- `GET /api/v1/departments/{department_id}`
- `PATCH /api/v1/departments/{department_id}`
- `PATCH /api/v1/departments/{department_id}/status`
- `POST /api/v1/positions?organization_id=...`
- `GET /api/v1/positions`
- `GET /api/v1/positions/overview`
- `GET /api/v1/positions/{position_id}`
- `PATCH /api/v1/positions/{position_id}`
- `PATCH /api/v1/positions/{position_id}/status`

### Employees and assignments

- `POST /api/v1/employees?organization_id=...`
- `GET /api/v1/employees`
- `GET /api/v1/employees/{employee_id}`
- `PATCH /api/v1/employees/{employee_id}`
- `PATCH /api/v1/employees/{employee_id}/status`
- `DELETE /api/v1/employees/{employee_id}`
- `POST /api/v1/employees/{employee_id}/offices`
- `GET /api/v1/employees/{employee_id}/offices`
- `DELETE /api/v1/employees/{employee_id}/offices/{office_id}`

Employee list filters: `search`, `status`, `department_id`, `position_id`, `office_id`,
`organization_id`.

### Employee import

- `GET /api/v1/employees/import/template`
- `POST /api/v1/employees/import/validate?organization_id=...`
- `POST /api/v1/employees/import?organization_id=...&dry_run=...&atomic=...`

CSV header:

```text
employee_number,full_name,email,phone,gender,date_of_birth,hire_date,employment_type,employment_status,department_code,position_code,office_codes,service_line
```

`service_line` accepts `security`, `cleaning`, or `manpower`. Blank values and legacy templates
without that column use `security`. The first code in `office_codes` is the primary office.
`office_codes` accepts `|` or `;` separated existing office codes. Validation reports row-level
errors; `atomic=true` skips all writes if any row is invalid, while `atomic=false` imports valid
rows and skips invalid ones. `dry_run=true` never writes employees. Uploads are UTF-8, limited by
`MAX_UPLOAD_SIZE_MB` and `MAX_IMPORT_ROWS`.

### Employee accounts and audit

- `POST /api/v1/employees/{employee_id}/account`
- `PATCH /api/v1/employees/{employee_id}/account/status`
- `POST /api/v1/employees/{employee_id}/account/reset-password`
- `PATCH /api/v1/employees/{employee_id}/account/roles`
- `GET /api/v1/audit-logs`

Audit log filters: `organization_id`, `action`, `resource_type`. Only `super_admin` and `auditor`
roles can read audit logs.

## RBAC matrix

| Area | `super_admin` | `hr_admin` | `office_admin` | `supervisor` | `employee` | `auditor` |
|---|---|---|---|---|---|---|
| Organizations: create/status | Yes | No | No | No | No | No |
| Organizations: read/update/config | Any org | Accessible org | No | No | No | No |
| Offices: read | Any org | Accessible org | Assigned office only | Own office scope | Own office scope | Accessible org |
| Offices: create/update/status | Any org | Accessible org | Assigned office only | No | No | No |
| Departments/positions: read | Any org | Accessible org | Accessible org | Accessible org | Accessible org | Accessible org |
| Departments/positions: write | Any org | Accessible org | No | No | No | No |
| Employees: list/read | Any org | Accessible org | Assigned-office employees only | Direct reports only | Self only | Accessible org |
| Employees: create/update/status/delete | Any org | Accessible org | Assigned-office employees only | No | No | No |
| Employee-office assignments | Any office | Accessible org offices | Assigned offices only | No | No | No |
| Employee accounts and role grants | Any org; can grant `super_admin` | Accessible org; cannot grant `super_admin` | No | No | No | No |
| CSV import/template | Any org | Accessible org | No | No | No | No |
| Audit logs | Yes | No | No | No | No | Accessible org, read-only |

Notes:

- Authorization data comes from `get_current_user` and `get_tenant_context`, never from request payloads.
- `auditor` is read-only even if the account also has a read/write role combination that would
  otherwise permit writes.
- Organization and office grants in `user_roles` narrow role scope; request-supplied organization IDs
  are checked against that scope.
- Composite tenant foreign keys and service checks prevent cross-organization references and IDOR.
- Office admins can create or assign employees only to offices in their granted/employee office scope.

## Migration commands

Using Docker Compose:

```bash
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose run --rm api alembic downgrade 0001_initial
docker compose run --rm api alembic upgrade head
```

Using a local virtual environment:

```bash
export DATABASE_URL='postgresql+asyncpg://attendance:<password>@localhost:5432/attendance'
alembic upgrade head
alembic downgrade 0001_initial
alembic upgrade head
```

The migration was validated against a live PostgreSQL 16 + PostGIS database by running
`upgrade head`, `downgrade base`, and `upgrade head` again successfully.

## Test commands

```bash
pytest -q
```

Tests require a reachable PostgreSQL/PostGIS database. The test suite resets and seeds its schema
per test. Redis is not required during tests because rate limiting is disabled in the test
configuration; readiness tests require healthy PostgreSQL and Redis services.

Or, after starting the Compose services:

```bash
docker compose run --rm api pytest -q
```

## Actual validation performed in this workspace

- `python -m pytest -q`: **58 passed, 1 warning in 62.50s**. The warning is the Starlette
  `TestClient`/httpx deprecation notice from the installed dependency version.
- Alembic `upgrade head`, `downgrade base`, and `upgrade head`: successful against live
  PostgreSQL 16 + PostGIS.
- `compileall -q app tests migrations`: successful.
- `docker compose config -q`: successful.
- `docker compose up --build -d api`: image built, all three containers healthy/running, and
  `GET /health/ready` returned `{"status":"ready"}`.
- OpenAPI generation: 33 paths.

## Known limitations

- No check-in/check-out, attendance state machine, offline sync, schedule management, or geofence
  enforcement endpoints.
- No face recognition, liveness detection, face embeddings, selfie upload, or biometric encryption.
- `attendance_records` remains a Phase 1 schema foundation only.
- Tenant isolation is application-layer; it does not protect direct database access from bypassing
  the API.
- PostgreSQL row-level security is not enabled.
- Password reset and account disable increment `token_version`, invalidating all access tokens for
  the user; there is no per-device session list.
- Refresh tokens use hash-at-rest, rotation, and family IDs, but do not yet implement full family
  reuse detection or account lockout/MFA.
- Login and import rate limits use Redis and fail open if Redis is temporarily unavailable.
- Audit logs cover domain mutations, not every authentication event; log shipping/retention is not
  configured.
- CSV import accepts UTF-8 only and enforces fixed size/row limits via configuration.
- Production still requires TLS, secret management, strict CORS, backup/restore testing, and privacy
  review before biometric features are enabled.
