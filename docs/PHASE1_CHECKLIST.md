# Phase 1 checklist

- [x] FastAPI application entrypoint
- [x] Docker Compose services: API, PostgreSQL/PostGIS, Redis
- [x] SQLAlchemy async engine and session dependency
- [x] Initial Alembic migration
- [x] Organization, office, employee, user, role, refresh token, attendance, audit models
- [x] Argon2 password hashing
- [x] JWT access token
- [x] Opaque refresh token with hash-at-rest and rotation
- [x] RBAC role dependency
- [x] Bootstrap organization, roles, and initial super admin
- [x] Health and readiness endpoints
- [x] Basic unit tests
- [x] README and production-hardening checklist

## Known next tasks

- Add organization-scoped role grants and office-level scopes.
- Add refresh token family tracking and reuse detection.
- Add login rate limiting and MFA.
- Add PostGIS geography column and GiST index migration.
- Add retention policy enforcement and deletion worker.
- Add full integration tests against disposable PostgreSQL and Redis.
- Add attendance state machine and idempotent transaction service.
