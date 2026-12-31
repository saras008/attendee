# Smart Attendance — Backend + Web Portals

FastAPI backend with organization/employee management, server-side biometric identity verification, and
an authoritative attendance engine for a multi-office platform targeting approximately 1,000 employees,
plus responsive Next.js admin and contract-scoped client portals.

- [Multi-model project context](docs/multi-model-vibe-coding-context.md) — architecture, request flows,
  source map, safety constraints, and local validation commands; start here when picking up a task
- [Client portal](docs/CLIENT_PORTAL.md) — customer provisioning and contract-scoped service access
- [Phase 1 checklist](docs/PHASE1_CHECKLIST.md)
- [Phase 2 details](docs/PHASE2.md)
- [Phase 3 details](docs/PHASE3.md) — biometric architecture, models/licenses, schema, endpoints,
  flows, security, validation results, benchmark, limitations, and production checklist
- [Phase 4 details](docs/PHASE4.md) — schedules, shifts, policies, geofencing, check-in/out,
  calculations, breaks, offline sync, approvals, corrections, reporting, validation, and limitations
- [Phase 6 details](docs/PHASE6.md) — responsive web portal architecture, design system, sitemap,
  API/permission mapping, BFF security, screenshots, test/build results, Docker, and limitations
- [Production hardening](docs/PRODUCTION_HARDENING.md) — biometric/privacy gates, evidence retention,
  tenant-isolation limits, and database/evidence backup procedures

## Stack and decisions

- Python 3.12, FastAPI, Pydantic Settings
- PostgreSQL 16 + PostGIS, SQLAlchemy 2.x async, Alembic
- Redis 7 for rate limiting
- JWT access tokens + rotating opaque refresh tokens, Argon2 password hashing
- Multi-tenant authorization with organization- and office-scoped role grants
- Audit logs with sensitive-field redaction
- OpenCV Zoo YuNet detection + ONNX Model Zoo ArcFace int8 embedding via ONNX Runtime CPU
- AES-256-GCM encrypted biometric templates with key versioning and AAD binding
- Pytest + HTTPX integration tests, Docker Compose
- Next.js 16 App Router, React 19, TypeScript, Tailwind 4, shadcn-style primitives
- TanStack Query/Table, React Hook Form, Zod, Recharts, Lucide, Vitest, Playwright

## Quick start

1. Copy the environment template and set real secrets:

   ```bash
   cp .env.example .env
   openssl rand -hex 32      # use distinct values for passwords and SECRET_KEY
   openssl rand -base64 32   # use for BIOMETRIC_ENCRYPTION_KEYS_JSON["v1"]
   ```

   Set distinct random values for `SECRET_KEY`, `BOOTSTRAP_ADMIN_PASSWORD`, `POSTGRES_PASSWORD`,
   `REDIS_PASSWORD`, `ATTENDANCE_EVIDENCE_S3_ACCESS_KEY_ID`, and
   `ATTENDANCE_EVIDENCE_S3_SECRET_ACCESS_KEY`. The example file contains placeholders; the local
   Compose fallback S3 credentials are development-only and are rejected in production. Use
   URL-safe hex values for database and Redis passwords. Keep the populated `.env` out of source
   control.

2. Download the ONNX model weights (not bundled in the ZIP or Docker image):

   ```bash
   docker compose --profile models run --rm model-downloader
   ```

   See [`models/README.md`](models/README.md) for manual URLs and SHA-256 checksums.

3. Start the stack:

   ```bash
   docker compose up --build -d
   ```

   The API container runs `alembic upgrade head`, `python -m app.bootstrap`, then Uvicorn. The web
   container builds a standalone Next.js runtime and waits for API health.
   The API binds to `127.0.0.1` by default. Set `API_BIND_ADDRESS=0.0.0.0` only when intentionally
   exposing it to a trusted LAN behind suitable firewall/TLS controls.

4. Check services, web UI, and docs:

   ```bash
   docker compose ps
   docker compose logs -f api
   ```

   - Web admin portal: http://127.0.0.1:3000
   - API docs: http://127.0.0.1:8000/docs
   - Liveness: http://127.0.0.1:8000/health/live
   - Readiness: http://127.0.0.1:8000/health/ready
   - Biometric model health: `GET /api/v1/admin/biometrics/health` (admin/auditor)

Bootstrap credentials come from `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` in `.env`.
Change them before starting the stack. The browser talks only to the Next.js BFF; FastAPI tokens are
held in HttpOnly cookies and never stored in browser localStorage.

For a local-only security demo, first run `scripts/seed_staging_companies.py`, then:

```bash
docker compose exec -T -e PYTHONPATH=/app api python /app/scripts/seed_mobile_report_demo.py
docker compose exec -T -e PYTHONPATH=/app api python /app/scripts/seed_mobile_report_demo.py --apply
```

The first command is a dry run. The second creates clearly labeled demo mobile attendance,
roster, patrol, and approved billing records for the existing `SLM` staging organization.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL='postgresql+asyncpg://attendance:<password>@localhost:5432/attendance'
export REDIS_URL='redis://:<password>@localhost:6379/0'

alembic upgrade head
python -m app.bootstrap
uvicorn app.main:app --reload
```

Model paths default to `models/face_detection_yunet_2023mar.onnx` and
`models/arcfaceresnet100-11-int8.onnx`. Set `BIOMETRIC_REQUIRE_ONNX_MODELS=true` in any
non-development environment.

Frontend development (with the API already running on port 8000):

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

The portal is served at http://localhost:3000. See [`docs/PHASE6.md`](docs/PHASE6.md) for environment
variables, production cookie settings, and standalone/Docker runtime notes.

## Tests, benchmarks, and migrations

```bash
scripts/test-isolated.sh
python benchmarks/benchmark_biometrics.py
python benchmarks/benchmark_attendance.py
alembic upgrade head
alembic downgrade base
alembic upgrade head

cd frontend
npm run check          # lint + typecheck + Vitest + production build
npm run test:e2e       # Playwright
```

Use `scripts/test-isolated.sh tests/test_dashboard_isolation.py` for a focused run.
It requires Docker, the local `postgis/postgis:16-3.5` image and a Python environment
at `.venv/bin/python` or the absolute path specified by `PYTHON`. Destructive fixtures
require a fresh database identity marker. Never run them through a live Compose service.
See [dashboard staging and fixture safety](docs/dashboard-staging.md). Point the attendance benchmark at a
disposable migrated database; its seed rows are rolled back.

For production rollout gates, evidence retention, and backup/restore drills, follow
[`docs/PRODUCTION_HARDENING.md`](docs/PRODUCTION_HARDENING.md).

Validated results: backend **82 passed** (including Phase 6 additive routes), frontend **11 unit
tests passed**, **2 Playwright tests passed**, production build and Docker Compose smoke test passed.
See [`docs/PHASE3.md`](docs/PHASE3.md), [`docs/PHASE4.md`](docs/PHASE4.md),
[`docs/PHASE6.md`](docs/PHASE6.md), [`docs/PHASE3_BENCHMARK.json`](docs/PHASE3_BENCHMARK.json), and
[`docs/PHASE4_BENCHMARK.json`](docs/PHASE4_BENCHMARK.json) for exact commands, evidence, and caveats.

## Scope

Implemented: authentication, organization/office/department/position/employee management, employee
office assignments, employee accounts and scoped role grants, CSV import, audit logs, pagination,
filtering, searching, sorting, tenant-scoped authorization, HR-assisted biometric enrollment,
server-side face detection/quality/liveness/embedding, encrypted template storage, 1:1 verification,
approval/re-enrollment/revocation/deletion, biometric audit logs, model-version management, effective-
dated schedules/shifts/policies, PostGIS geofencing, one-time biometric attendance sessions,
check-in/check-out, deterministic late/early/work/overtime calculations, breaks, offline batch
synchronization with replay protection, approvals/corrections, exception handling, and attendance
reporting.

The Phase 6 web portal adds role dashboards, organization/office/department/position/employee
management, CSV import, biometric administration, attendance monitoring/detail/exceptions/corrections/
approvals/sync history, schedules/shifts/rotations/policies, reports, audit logs, users/roles, and a
responsive desktop/tablet/mobile UI. It consumes real FastAPI APIs through a secure Next.js BFF.

Not implemented: split shifts, PostgreSQL row-level security, MFA, account lockout, ISO-certified
presentation attack detection, accuracy-calibrated biometric threshold, production log shipping,
mobile client, browser-based attendance capture, or offline PWA behavior.

This code is **not claimed to be production ready** until the caveats in `docs/PHASE3.md`,
`docs/PHASE4.md`, and `docs/PHASE6.md` are resolved and independently reviewed.
