# Phase 6 — Web Admin Portal

Phase 6 adds a responsive Next.js admin portal on top of the unchanged Phase 1–4 attendance domain. The FastAPI backend remains the only authority for authentication, RBAC, tenant scope, geofencing, biometric verification, and attendance calculations. The portal is a browser client plus a small Next.js backend-for-frontend (BFF); it does not reimplement business rules.

## 1. Architecture

```text
Browser
  │  HttpOnly cookies (access + refresh), readable CSRF cookie
  ▼
Next.js App Router / React
  │  TanStack Query → /api/backend/...
  ▼
Next.js BFF route handlers
  │  Origin + double-submit CSRF checks
  │  injects Authorization: Bearer server-side
  │  refreshes on 401, strips client auth headers
  ▼
FastAPI /api/v1
  │  authoritative RBAC, tenant scope, domain services
  ▼
PostgreSQL + PostGIS / Redis / ONNX Runtime
```

Trust boundaries:

- The browser never receives FastAPI access or refresh tokens.
- Frontend permission checks only hide navigation and controls; FastAPI still rejects unauthorized requests.
- All API traffic goes through the BFF. The browser does not call FastAPI directly.
- Binary responses (CSV, template downloads) are streamed through the same BFF route.

## 2. Stack and pinned versions

| Area | Package | Version |
|---|---|---|
| Framework | `next` | 16.4.6 |
| UI | `react`, `react-dom` | 19.3.1 |
| Styling | `tailwindcss`, `@tailwindcss/postcss` | 4.3.5 |
| Data | `@tanstack/react-query` | 5.108.4 |
| Tables | `@tanstack/react-table` | 9.3.1 |
| Forms | `react-hook-form` | 7.92.0 |
| Validation | `zod` | 4.6.7 |
| Charts | `recharts` | 3.11.1 |
| Icons | `lucide-react` | 1.81.0 |
| Tests | `vitest`, `@playwright/test` | 5.1.2, 1.65.1 |
| Types | `typescript` | 5.9.3 |
| Lint | `eslint` | 9.39.5 |

`eslint` is pinned to 9.39.5 because `eslint-config-next@16.4.6` transitively depends on plugins whose peer range stops at ESLint 9. ESLint 10 installs but produces peer conflicts. npm reports that ESLint 9 is deprecated; this is a warning only, and lint/typecheck/build all pass.

Node 20.9+ is required; the Docker image uses Node 22 Alpine.

## 3. Design system

`frontend/src/app/globals.css` defines HSL design tokens for light and dark themes: background, foreground, card, popover, primary, secondary, muted, accent, destructive, border, input, ring, success, warning, info, and radius. It also defines the operations palette (`ink`, `paper`, `line`, `jade`, `signal-amber`, `brick`, `info-blue`, `ops-muted`) and display/sans font tokens. Tailwind 4 `@theme` maps those tokens to utilities such as `bg-card`, `text-muted-foreground`, `border-input`, and `font-display`. The portal uses Barlow and Barlow Condensed through `next/font/google`.

Reusable shadcn-style primitives live in `frontend/src/components/ui`:

- `button`, `badge`, `card`, `input`, `label`, `select`, `textarea`, `checkbox`, `switch`
- `dialog`, `dropdown-menu`, `tabs`, `table`, `feedback`, `toast`

Shared application components live in `frontend/src/components/shared`:

- `app-shell` — desktop sidebar, mobile drawer, user menu, role badge, sign-out
- `data-table`, `pagination`, `status-badge` — TanStack Table-powered lists
- `resource-manager` — generic list/create/edit/status/delete manager
- `form-field`, `confirm-dialog`, `page-header`, `permission-gate`
- `map-preview` — lazy-loaded OpenStreetMap iframe with attribution, gated by `offices.write`

Responsive behavior: the sidebar collapses to a drawer on small screens, tables scroll horizontally, forms use one-column mobile layouts and multi-column desktop grids, and dashboard cards reflow from four columns to one.

## 4. Sitemap

| Route | Purpose | Primary permission |
|---|---|---|
| `/login` | Sign in with email/password | public |
| `/dashboard` | Role-scoped counts, activity, exceptions | `dashboard.read` |
| `/organizations` | Organization records and status | `organizations.read` |
| `/offices` | Offices, geofence coordinates, map preview | `offices.read` |
| `/structure` | Divisi & Jabatan master (tabs, `?tab=departments|positions`) | `departments.read` / `positions.read` |
| `/employees` | Employee list, search, CSV import/template | `employees.read` |
| `/employees/[id]` | Employee detail, office/account/role/schedule/shift assignment | `employees.read` |
| `/biometrics` | Enrollments, templates, attempts, health, audit | `biometrics.read` |
| `/attendance` | Attendance records and filters | `attendance.read` |
| `/attendance/[id]` | Record evidence, events, approvals | `attendance.read` |
| `/schedules` | Schedules, shifts, rotations, assignments, policies | `schedules.read` |
| `/reports` | Three-mode **Laporan** hub `?mode=monitoring\|rekap\|tata-kelola` (ADR `0003`) | `reports.read` or `client_portal.read` |
| `/audit` | Audit log search | `audit.read` |
| `/users` | User accounts and role catalog | `users.read` |
| `/system-health` | Verified dependency checks and unknown probes | Super Admin |
| `/client-portal` | Contract-scoped customer service overview | `client_portal.read` |

Unauthenticated page requests are redirected to `/login?next=...` by `frontend/src/proxy.ts`. Pages that the current role cannot open show an access-denied state.

## 5. Implemented features

### Overview

- Dashboard cards are rendered from `GET /admin/dashboard` and include employee, office, attendance, exception, enrollment, and approval metrics. The backend decides scope from the tenant context.
- Recent attendance and biometric activity are rendered from the same additive dashboard payload.
- Dashboard responses explicitly separate `snapshot`, `period`, `current`, and `inventory`
  time contexts. Snapshot attendance uses the selected end date, while backlog metrics
  such as approvals, exceptions, missing check-outs, offline synchronization, and SOS
  remain current rather than being silently limited by the chart period.
- The dashboard exposes a risk-sorted `action_queue` with impact, oldest item age,
  time context, count, and a direct action link. Frontend role views for Super Admin,
  HR, office administration, supervisors/command roles, auditors, and employees
  select no more than four primary KPI cards.
- Dashboard metric definitions are returned by the backend and reused as KPI help
  text. Attendance report summaries use the same expected/absent/pending-review
  calculation for the selected workforce scope and period.
- The default dashboard now prioritizes action items and a four-card snapshot before
  trends. Inventory, service portfolio, operational feeds, organization detail, and
  system health are grouped under collapsed advanced details to reduce duplication.
- Client viewers do not receive the internal dashboard; they must use the
  contract-scoped client portal.
- Status labels and operational terminology are translated through shared frontend
  mappings. BKO, roster, geofence, sinkronisasi, and SLA have contextual definitions.
- Dashboard refresh state distinguishes current, stale, refreshing, and failed data.
  Errors preserve the last successful snapshot while clearly reporting that refresh
  failed. Empty states distinguish filtered, unconfigured, forbidden, empty, and
  failed conditions and provide a next action where possible.
- Attendance KPIs include the valid 100% target, the expected denominator, and a
  comparison with the previous snapshot when comparable data is available. Backlog
  KPIs explicitly target zero and display severity in text.
- Technical dependency observability is separated into `/system-health` and is
  restricted to Super Admin. Database, Redis, and biometric readiness are checked by
  the backend. Geofence and background-worker checks remain `unknown` until a real
  health probe exists; an unknown signal is not represented as operational.
- Dashboard mobile views prioritize the action queue and display at most three KPI
  cards at widths below 768 px. Operational roster, patrol, and SOS detail switch to
  stacked cards instead of horizontally scrolling tables.
- Dashboard analytics are role-filtered tabs for today, selected period, location,
  department, and tenant/client portfolio. A local graph control is explicitly
  distinguished from the global organization/location/date filters.
- Organization, location, period, and trend range persist in browser local storage
  and are reflected in the current URL. Dashboard cards and action links carry those
  filters, while attendance, biometric, and report destinations show a breadcrumb
  that returns to the same dashboard context.
- First use shows a per-account onboarding dialog with the top three queued actions
  and a tenant setup checklist. KPI help remains available through the shared metric
  definitions, and the dialog is dismissed persistently only in browser local storage.
- Moderated usability protocol and reporting criteria are documented in
  `frontend/docs/DASHBOARD_USABILITY_TEST.md`, covering HR, office, supervisor,
  auditor, Super Admin, and client-viewer decisions.
- Dashboard visual regression covers office-admin desktop/mobile and Super Admin
  desktop with synthetic fixtures. Tab controls support arrows/Home/End, KPI/action
  accessible names include decision context, freshness is announced through a
  status region, and non-essential animation honors `prefers-reduced-motion`.
- Shared dashboard component rules are documented in
  `frontend/docs/DASHBOARD_DESIGN_SYSTEM.md`, including density, KPI, action, chart,
  status-color, empty-state, and accessibility invariants.
- Dashboard shell uses a deep pine workforce-navigation rail, mineral-paper
  workspace, low-radius flat bordered panels, an integrated KPI band, a dark
  shift-coverage console, and responsive action/analytics grids.
  All operational values remain backend-authoritative; no reference screenshot data,
  employee images, approval handlers, or external template scripts are copied.
- Tailwind source files are explicitly registered in `globals.css`. This prevents the
  Next/Turbopack build from emitting only base CSS without application utilities.

### Organization management

- Searchable, paginated lists for organizations and offices using TanStack Table; departments and positions share the `/structure` page with `?tab=departments|positions` deep links, card grid, search, status filter, and server pagination.
- Create and edit flows for departments and positions use a dialog; status changes are inline.
- Status changes use the dedicated backend `/status` routes with `{ status: "active" | "inactive" }`.
- Office rows include a lazy OpenStreetMap preview for users with `offices.write`. The iframe is attribution-bearing and has no API key.

### Employees

- Paginated employee list with search, status filters, and detail navigation.
- CSV template download, validation, and import through the existing backend import endpoints.
- Employee detail page manages office assignments, account creation, scoped role grants, account status, password reset, and effective-dated schedule/shift assignments.
- Schedule and shift assignment payloads are exactly `{schedule_id | shift_id, effective_from, effective_until}`.

### Biometrics

- Tabs for enrollments, templates, verification attempts, model health/model info, and audit logs.
- Approve/reject enrollment, re-enroll, revoke, delete template, and status actions.
- Raw embeddings, encryption keys, biometric templates, and raw selfie images are never rendered.

### Attendance

- Record list with employee, status, approval status, and date filters.
- Detail/evidence page consumes the additive evidence endpoint; coordinates remain redacted by the backend.
- Exception list and resolve/dismiss actions with a required note field.
- Correction approve/reject and approval approve/reject workflows.
- Pending approvals, global approval history, per-record approval history, and offline sync batches.
- Events, breaks, and audit tabs use existing FastAPI endpoints.
- **Tampilan Kehadiran & Shift** ([ADR 0013](adr/0013-kontrak-tampilan-kehadiran-dan-shift.md), telah diimplementasikan): `/attendance/live` menjadi satu tampilan dengan blok KPI **Shift berjalan** yang hanya bersumber dari `GET /admin/dashboard/summary` dan tabel **Catatan absensi** dari `/attendance/records`; label "Live Attendance" dipensiunkan. **Pemenuhan shift berjalan** memimpin dan terpisah dari *Total hadir / Tingkat kehadiran* serta *Kehadiran terhadap karyawan aktif*. **Belum check-in** mencakup seluruh petugas shift berjalan tanpa catatan masuk, dengan subset **Belum check-in melewati toleransi**; keduanya bukan **Alpa**. Status verifikasi dihitung backend sebagai enum ringkas tanpa data biometrik sensitif; alokasi slot memerhatikan `destination_id`; filter `office_id` membatasi `site_details`, `running`, dan peringatan; label shift berjalan hanya untuk kondisi terkini; tabel hanya baca dengan rujukan ke alur persetujuan terpisah; penyegaran 30 detik menampilkan waktu pembaruan dan zona waktu lokal lokasi. Sinyal SOS, patroli, cleaning, dan klasifikasi BKO berada di luar kontrak ini.

### Workforce

- Work schedules, shifts, effective-dated employee assignments, and current assignment views.
- Shift rotations with rotation items and additive assignment create/list/delete routes.
- Attendance policies, company holidays, and leave/absence data through existing admin endpoints.

### Governance

- `/reports?mode=monitoring|rekap|tata-kelola` is the single **Laporan** hub (ADR `0003`). `GET /auth/permissions` returns `reports_modes` and `reports_monitoring_source` so the backend determines the allowed modes and the authoritative live source; frontend role-preview tabs and client-side-only filters are removed.
- **Monitoring Operasional** (live, no date range): internal `reports.read` roles use `GET /admin/dashboard/summary` for **Pemenuhan shift berjalan** and **Kekurangan personel** per ADR `0002`; `client_viewer` and scoped `bujp_admin` use contract-scoped `GET /client-portal/overview` only. The two sources are never merged into one KPI.
- **Rekap**: `GET /reports/attendance` exposes grouped attendance aggregation with `date_from`/`date_to` (≤92 days), grouping `day`, `month`, `employee`, `department`, `office`, `status`, and server-validated organization/office/department/employee scope; `GET /reports/attendance/export` returns the same scope as CSV. Office-scoped users only see records from permitted offices even for employees assigned to multiple offices. Unknown attendance or approval statuses return HTTP 422. The pending review total sums the filtered groups. Both require `reports.read` and write audit entries (`reports.attendance_viewed`, `reports.attendance_exported`).
- **Tata kelola**: `GET /reports/governance`, Super Admin only, optional `organization_id` filter; aggregate access, retention, evidence-metadata, and biometric-template counts, never storage keys or biometric payloads.
- Audit log search backed by `GET /audit-logs`; user list and role catalog through `GET /admin/users` and `GET /admin/roles`.
- Filters are URL query parameters validated server-side and consistent with `withDashboardContext`; Excel/PDF/print, scheduling, and custom report builders remain unplanned.

## 6. API mapping

All relative paths below are prefixed by the browser with `/api/backend/` and by the BFF with `BACKEND_ORIGIN + BACKEND_BASE_PATH` (default `http://localhost:8000/api/v1`). The authoritative map is `frontend/src/lib/api/endpoints.ts`.

| Portal area | Frontend endpoint keys | FastAPI route family |
|---|---|---|
| Auth | `auth.login`, `auth.logout`, `auth.refresh`, `auth.session` | `/auth/login`, `/auth/logout`, `/auth/refresh`, `/auth/me`, `/auth/permissions` |
| Dashboard | `dashboard.detail`, `dashboard.permissions` | `/admin/dashboard`, `/auth/permissions` |
| Organizations | `organizations.list`, `organizations.status` | `/organizations`, `/organizations/{id}/status` |
| Offices | `offices.list`, `offices.status` | `/offices`, `/offices/{id}/status` |
| Departments/positions | `departments.*`, `positions.*` | `/departments`, `/positions`, `/{resource}/{id}/status` |
| Employees | `employees.list`, `employees.detail`, `employees.status`, `employees.offices`, `employees.office` | `/employees`, `/employees/{id}`, `/employees/{id}/offices` |
| Employee accounts | `employees.account`, `accountRoles`, `accountStatus`, `resetPassword` | `/employees/{id}/account`, `/roles`, `/status`, `/reset-password` |
| CSV import | `employees.import`, `validateImport`, `importTemplate` | `/employees/import`, `/employees/import/validate`, `/employees/import/template` |
| Biometrics | `biometrics.enrollments`, `status`, `template`, `audit`, `health`, `modelInfo`, `verificationAttempts` | `/admin/biometrics/*`, `/biometrics/verification-attempts` |
| Attendance records | `attendance.records`, `record`, `evidence`, `summary`, `events` | `/attendance/records`, `/attendance/records/{id}`, `/evidence`, `/summary`, `/events` |
| Exceptions/corrections | `exceptions`, `resolveException`, `corrections`, `approveCorrection`, `rejectCorrection` | `/attendance/exceptions`, `/resolve`, `/attendance/corrections`, `/approve`, `/reject` |
| Approvals | `pendingApprovals`, `approvalHistory`, `recordApprovalHistory`, `approve`, `reject` | `/attendance/approvals/*` |
| Sync history | `syncBatches`, `syncBatch` | `/attendance/sync/batches`, `/attendance/sync/batches/{id}` |
| Schedules/shifts | `schedules.*`, `shifts.*` | `/admin/schedules`, `/admin/shifts`, `/admin/employees/{id}/schedule`, `/shift` |
| Rotations | `rotations.*` | `/admin/shift-rotations`, `/items`, `/assignments` |
| Policies | `policies.list`, `holidays`, `leave` | `/admin/attendance-policies`, `/admin/company-holidays`, `/admin/leave-absences` |
| Reports | `reports.governance`, `reports.attendance`, `reports.attendanceExport` | `/reports/governance`, `/reports/attendance`, `/reports/attendance/export` |
| Audit/users | `audit.list`, `admin.users`, `admin.roles` | `/audit-logs`, `/admin/users`, `/admin/roles` |

No frontend feature calls an invented endpoint. Missing capabilities were added as minimal FastAPI routes in `app/phase6/` and wired through `app/api/v1/router.py`:

- `GET /auth/permissions` — UI permission/scope payload.
- `GET /admin/dashboard` — aggregate role-scoped dashboard cards and activity.
- `GET /attendance/records/{record_id}/evidence` — evidence view preserving coordinate redaction.
- `GET /attendance/sync/batches` and `GET /attendance/sync/batches/{batch_id}` — sync history.
- `GET /attendance/approvals/history` — global approval history.
- `POST /attendance/exceptions/{exception_id}/resolve` — resolve/dismiss exceptions.
- `GET /reports/governance` — aggregate Super Admin governance payload.
- `GET /reports/attendance` and `GET /reports/attendance/export` — grouped attendance report and audited CSV export.
- `GET /admin/users` and `GET /admin/roles` — governance lists.
- `GET/POST /admin/shift-rotations/{rotation_id}/assignments` and `DELETE /admin/shift-rotations/assignments/{assignment_id}` — rotation assignments.

Runtime OpenAPI inventory after additive routes: **99 paths / 146 schemas** (up from 88 paths / 129 schemas). Artifact: `phase6_openapi_updated.json` in the validation workspace; regenerate with the running app's `/openapi.json`.

## 7. Permission model and matrix

`GET /auth/permissions` is the single source for UI permissions. `frontend/src/lib/auth/permissions.ts` maps those keys to navigation and action gates. The matrix below mirrors `app/phase6/services.py::permissions_payload`.

| Permission | super_admin | hr_admin | office_admin | supervisor | auditor | employee |
|---|---|---|---|---|---|---|
| `dashboard.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `organizations.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `organizations.write` | Yes | — | — | — | — | — |
| `offices.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `offices.write` | Yes | Yes | Yes | — | — | — |
| `departments.read` | Yes | Yes | Yes | Yes | Yes | — |
| `departments.write` | Yes | Yes | — | — | — | — |
| `positions.read` | Yes | Yes | Yes | Yes | Yes | — |
| `positions.metrics.read` | Yes | Yes | — | — | — | — |
| `positions.write` | Yes | Yes | — | — | — | — |
| `employees.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `employees.write` | Yes | Yes | Yes | — | — | — |
| `employees.import` | Yes | Yes | — | — | — | — |
| `accounts.manage` | Yes | Yes | — | — | — | — |
| `biometrics.read` | Yes | Yes | Yes | — | Yes | — |
| `biometrics.write` | Yes | Yes | Yes | — | — | — |
| `biometrics.approve` | Yes | Yes | — | — | — | — |
| `attendance.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `attendance.write` | Yes | Yes | Yes | Yes | Yes | Yes |
| `attendance.approve` | Yes | Yes | Yes | Yes | — | — |
| `attendance.audit` | Yes | Yes | — | — | Yes | — |
| `schedules.read` | Yes | Yes | Yes | Yes | Yes | Yes |
| `schedules.write` | Yes | Yes | Yes | — | — | — |
| `policies.write` | Yes | Yes | — | — | — | — |
| `reports.read` | Yes | Yes | Yes | Yes | Yes | — |
| `audit.read` | Yes | — | — | — | Yes | — |
| `users.read` | Yes | Yes | — | — | — | — |
| `roles.read` | Yes | Yes | Yes | Yes | Yes | Yes |

Read permissions may still be data-scoped by the backend (organization, office, or employee scope). A visible menu item is never a grant.

Per ADR `0003`, the `"Laporan"` nav entry is visible for `reports.read` **or** `client_portal.read`, so `client_viewer` can open contract-scoped **Monitoring Operasional**; the backend still denies **Rekap** and **Tata kelola** for that role.

## 8. Authentication and session security

- Login, refresh, session, and logout are Next.js route handlers under `frontend/src/app/api/auth`.
- FastAPI issues a short-lived HS256 JWT access token (default 15 minutes) and an opaque rotating refresh token (default 7 days). Refresh reuse revokes the token family.
- The BFF stores both tokens in `HttpOnly` cookies with `Path=/`, `SameSite=Lax` (or `Strict`), and `Secure` when `COOKIE_SECURE=true`.
- A separate `sa_csrf` cookie is intentionally readable by JavaScript so the client can echo it in `x-csrf-token`. It is not an auth token.
- Mutations through `/api/backend/[...path]` require Origin allowlisting plus a double-submit CSRF token. Login requires a same-origin `Origin` header; logout and refresh require both checks.
- `callUpstream()` injects `Authorization: Bearer <access_token>` server-side and strips client-supplied `Authorization`, `Cookie`, `Origin`, and other hop-by-hop headers.
- On upstream 401, the BFF rotates the refresh token, retries the request once, and writes new cookies. If refresh fails, the client receives 401 and clears its session.
- `/api/auth/session` decodes token expiry client-side and refreshes proactively when the access token is expired.
- Logout calls FastAPI `/auth/logout` to revoke the refresh token before clearing cookies.
- `frontend/src/proxy.ts` redirects unauthenticated page requests but is not an authorization control.
- A repository-wide search confirms no `localStorage` or `sessionStorage` usage in frontend source or E2E tests.

Production deployment must terminate HTTPS before Next.js, set `NEXT_PUBLIC_APP_URL` to the exact public HTTPS origin, and set `COOKIE_SECURE=true`. Reverse proxies must forward `Host`, `Origin`, `X-Forwarded-Host`, and `X-Forwarded-Proto` correctly for CSRF checks.

## 9. Project structure

```text
app/phase6/                    additive FastAPI schemas, services, routes
app/api/v1/router.py           wires phase6_router
tests/test_phase6_api.py       backend tests for additive routes

frontend/
  Dockerfile                   standalone Next.js runtime image
  .dockerignore
  src/app/(auth)/login/        sign-in page
  src/app/(portal)/            dashboard and all admin pages
  src/app/api/auth/            login, logout, refresh, session BFF routes
  src/app/api/backend/[...path]/  authenticated FastAPI proxy
  src/components/layout/       responsive app shell
  src/components/shared/       tables, forms, dialogs, permission gate, map preview
  src/components/ui/           shadcn-style primitives
  src/hooks/                   session and debounce hooks
  src/lib/api/                 client, endpoint map, types, upstream proxy
  src/lib/auth/                cookies, CSRF, permission mapping, expiry helper
  src/proxy.ts                 unauthenticated page redirect
  e2e/                         Playwright login tests
docker-compose.yml             postgres, redis, api, web, optional model downloader
docs/screenshots/              captured desktop and mobile portal screenshots
```

## 10. Local development

```bash
cd frontend
cp .env.example .env.local       # or set variables in the shell
npm install
npm run dev                      # http://localhost:3000
```

Frontend server-side variables:

| Variable | Default | Purpose |
|---|---|---|
| `BACKEND_ORIGIN` | `http://localhost:8000` | FastAPI origin, server-side only |
| `BACKEND_BASE_PATH` | `/api/v1` | FastAPI API prefix |
| `NEXT_PUBLIC_APP_URL` | `http://localhost:3000` | Public origin for CSRF and redirects |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `COOKIE_SAME_SITE` | `lax` | `lax` or `strict` |

Because `next.config.ts` uses `output: "standalone"`, `npm run start` is not the production command. Use the Docker image, or copy `.next/static` and `public` into `.next/standalone` and run `node .next/standalone/server.js`.

## 11. Docker / deployment

The Compose stack now includes a `web` service:

```bash
cp .env.example .env
# set secrets and BOOTSTRAP_ADMIN_* in .env
docker compose --profile models run --rm model-downloader   # if models are absent
docker compose up --build -d
docker compose ps
```

- Web UI: http://127.0.0.1:3000
- API docs: http://127.0.0.1:8000/docs
- The web container waits for API health and talks to FastAPI over the internal `attendance` network as `http://api:8000`.
- A private `frontend/.env` file is optional; Compose supplies production-safe defaults for BFF variables.
- The image is a non-root Next.js standalone runtime on Node 22 Alpine.
- The web health check fetches `/login`.

## 12. Validation results

Executed on 2026-11-26 after the final code changes.

| Check | Command | Result |
|---|---|---|
| Backend full suite | `pytest -q --tb=short` with `DATABASE_URL=...attendance_test` | **82 passed, 1 warning in 159.47s** |
| Phase 6 backend subset | `pytest -q tests/test_phase6_api.py --tb=short` | 2 passed |
| Backend compile | `python -m compileall -q app` | passed |
| Migrations | `alembic downgrade base && alembic upgrade head` on a disposable DB | passed |
| Compose config | `docker compose config --quiet` | passed |
| Web image build | `docker compose build web` | passed |
| Frontend checks | `npm run check` | lint passed, typecheck passed, **11 tests passed**, production build passed |
| Frontend E2E | `npm run test:e2e` | **2 passed (4.0s)** |
| Full-stack smoke | `docker compose up -d web`; BFF login request | all four services healthy; BFF login `200`, three cookies set |
| Runtime OpenAPI | FastAPI `/openapi.json` | 99 paths, 146 schemas |

Earlier Phase 3/4 benchmarks remain valid: attendance calculation mean `0.013 ms` / p95 `0.025 ms`; PostGIS geofence mean `0.734 ms` / p95 `1.081 ms`.

The single pytest warning is a Starlette deprecation notice about `httpx` with `starlette.testclient`; it does not indicate a failing test.

## 13. Screenshots

Captured from the running production web server with a 1440×900 desktop viewport and a 390×844 mobile viewport.

| File | View |
|---|---|
| `docs/screenshots/01-login.png` | Sign-in page |
| `docs/screenshots/02-dashboard.png` | Desktop dashboard |
| `docs/screenshots/03-employees.png` | Employee list |
| `docs/screenshots/04-attendance.png` | Attendance records |
| `docs/screenshots/05-schedules.png` | Schedules and shifts |
| `docs/screenshots/06-reports.png` | Attendance report (historical screenshot of the earlier UI; current `/reports` shows Operational monitoring) |
| `docs/screenshots/07-audit.png` | Audit log |
| `docs/screenshots/08-mobile-dashboard.png` | Mobile dashboard |

The map preview is intentionally excluded from automated screenshots because it loads a third-party iframe.

## 14. Limitations and caveats

- Frontend permissions are UX only; FastAPI remains authoritative.
- No Flutter/mobile attendance client and no browser-based attendance capture are included. The portal does not perform check-in/out, geofence, or biometric matching.
- No offline PWA behavior; offline sync is administered through existing backend batches only.
- `TenantContext.is_auditor` is false when `auditor` is combined with `super_admin`, `hr_admin`, or `office_admin`.
- Sensitive-field redaction matches exact lowercase keys. New fields must be reviewed before being added to responses.
- Tenant isolation is application-layer, not PostgreSQL row-level security.
- Verification history exposes `similarity_score` even though live verification defaults `BIOMETRIC_EXPOSE_SIMILARITY_SCORE=false`.
- Super-admin attendance reads are generally scoped to `ctx.organization_id`, not all `ctx.organization_ids`; schedule/policy/admin lists differ.
- Additive Phase 6 list endpoints inherit `sort_by`/`sort_dir` query parameters from the shared pagination base but the services do not yet apply them.
- Report grouping is limited to the backend enum: `day`, `month`, `employee`, `department`, `office`, `status`.
- OpenStreetMap preview requires outbound network access from the browser and is gated by `offices.write`.
- MFA, account lockout, production log shipping, and independently calibrated biometric thresholds remain out of scope from earlier phases.
- `.env`, ONNX model weights, and build/test artifacts are excluded from the delivery ZIP and must be supplied/deployed separately.

This Phase 6 portal is functionally complete and validated in the described local/compose environment, but it is not a claim of independent security certification or production readiness.
