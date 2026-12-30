# Manual production deployment (first server)

This runbook deploys Smart Attendance **manually** on a single Linux server with Docker Engine and the Compose plugin. There is no CI/CD in this flow. It assumes HTTPS termination at Caddy (automatic Let's Encrypt certificates), a public DNS name, and a dedicated database/evidence stack.

For application security gates, legal/privacy prerequisites, and biometric approval requirements, read [`docs/PRODUCTION_HARDENING.md`](PRODUCTION_HARDENING.md) **before** step 1. For backup/restore drills, read [`docs/BACKUP_RESTORE_RUNBOOK.md`](BACKUP_RESTORE_RUNBOOK.md).

## Architecture

```text
Internet (80/443)
   │
   ▼
caddy (edge network, TLS + security headers)
   │ reverse_proxy
   ▼
web:3000 (Next.js BFF, HttpOnly cookies, CSRF/Origin check)
   │ BACKEND_ORIGIN=http://api:8000
   ▼
api:8000 (FastAPI, Alembic + bootstrap on start)
   ├── postgres:5432 (PostGIS, internal network only)
   ├── redis:6379    (rate limits, internal network only)
   └── evidence volume / external S3/R2
cleanup (daily retention job, shares API state/evidence volumes)
```

Files involved:

| File | Role |
|---|---|
| `docker-compose.yml` | Base stack; loopback ports for local development. |
| `docker-compose.prod.yml` | Production override: TLS edge, no host DB/Redis/API/web ports, `APP_ENV=production`, Secure cookies, read-only app containers, resource limits. |
| `docker/caddy/Caddyfile` | Public TLS site, security headers, reverse proxy to `web:3000`. |
| `.env` | Server-local secrets and production settings (`0600`, never committed). |

**Requirements**: Linux (Ubuntu 24.04 LTS or similar), Docker Engine 25+, **Docker Compose v2.24+** (for `!reset` in `docker-compose.prod.yml`), 4 vCPU / 8 GB RAM / 40 GB disk minimum, a public domain with A/AAAA records, and ports 22, 80, 443 reachable from the internet (80 and 443 are required for ACME certificate issuance/renewal).

---

## Step 1 — Prepare the server

1. Create an unprivileged deploy user and log in as it:

   ```bash
   sudo adduser --disabled-password --gecos "" deploy
   sudo usermod -aG docker deploy
   sudo -iu deploy
   ```

2. Install Docker Engine and the Compose plugin from Docker's official repository (do not use distro `docker-compose` v1). Verify:

   ```bash
   docker --version
   docker compose version   # must be >= 2.24.0
   ```

3. Enable a firewall that exposes only SSH, HTTP, and HTTPS:

   ```bash
   sudo ufw allow OpenSSH
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw enable
   sudo ufw status
   ```

4. Enable time synchronization (JWT expiry, attendance timestamps, and ACME depend on accurate clocks):

   ```bash
   sudo timedatectl set-ntp true
   timedatectl status
   ```

5. Create the deployment directory with restricted permissions:

   ```bash
   sudo mkdir -p /srv/smart-attendance
   sudo chown deploy:deploy /srv/smart-attendance
   chmod 750 /srv/smart-attendance
   cd /srv/smart-attendance
   ```

---

## Step 2 — Place a known release

Use a tagged release (or a reviewed commit), not a moving branch:

```bash
git clone <repository-url> /srv/smart-attendance
cd /srv/smart-attendance
git checkout <release-tag>
git status --short
```

Confirm the tree has no development `.env`:

```bash
rm -f .env frontend/.env
```

Verify `docker-compose.yml`, `docker-compose.prod.yml`, `docker/caddy/Caddyfile`, and `docs/PRODUCTION_HARDENING.md` exist in the checkout.

---

## Step 3 — Provision production secrets and settings

Generate fresh, unique values for this server only. Never reuse values from development or another tenant, never commit `.env`, and store a copy of the generated secrets in your organization's secret manager (keep it separate from database backups).

```bash
umask 077
SECRET_KEY="$(openssl rand -hex 32)"
POSTGRES_PASSWORD="$(openssl rand -hex 24)"
REDIS_PASSWORD="$(openssl rand -hex 24)"
STORAGE_SECRET_KEY="$(openssl rand -base64 32)"
BOOTSTRAP_ADMIN_PASSWORD="$(openssl rand -base64 24)"
```

Write `/srv/smart-attendance/.env` (substitute your real domain and email). Use `chmod 600 .env` and do not print its contents to logs or chat:

```bash
cat > .env <<EOF
APP_ENV=production
APP_NAME=Smart Attendance API
API_V1_PREFIX=/api/v1

# Public HTTPS origin (no trailing slash). Used for CORS, cookies, CSRF, and Caddy TLS.
APP_URL=https://attendance.example.com
ACME_EMAIL=ops@example.com
COOKIE_SAME_SITE=lax
NEXT_PUBLIC_PREVIEW_PAGES_ENABLED=false
PREVIEW_PAGES_ENABLED=false

# Secrets (generated above)
SECRET_KEY=${SECRET_KEY}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
REDIS_PASSWORD=${REDIS_PASSWORD}
BOOTSTRAP_ADMIN_PASSWORD=${BOOTSTRAP_ADMIN_PASSWORD}
BOOTSTRAP_ADMIN_EMAIL=admin@attendance.example.com
BOOTSTRAP_ADMIN_NAME=System Administrator
STORAGE_SECRET_KEY=${STORAGE_SECRET_KEY}

# Explicit retention decision. "not_configured" is valid ONLY while evidence and
# biometrics stay disabled; set to an approved value before enabling either.
SELFIE_RETENTION_POLICY=not_configured
ATTENDANCE_EVIDENCE_ENABLED=false
BIOMETRIC_ENABLED=false

# Production defaults (also enforced by docker-compose.prod.yml)
RATE_LIMIT_ENABLED=true
DEVICE_BINDING_REQUIRED=true
DEVICE_BINDING_ENFORCE_ON_REFRESH=true
ATTENDANCE_DEFAULT_TIMEZONE=Asia/Jakarta

# Backup scripts (host-side)
BACKUP_ENGINE=docker
BACKUP_DIR=/srv/smart-attendance/backups
BACKUP_MAX_AGE_HOURS=26
EOF
unset SECRET_KEY POSTGRES_PASSWORD REDIS_PASSWORD STORAGE_SECRET_KEY BOOTSTRAP_ADMIN_PASSWORD
chmod 600 .env
```

**Decision checklist before going live:**

- `APP_URL` must be `https://` and match the DNS name users open. The production override sets `CORS_ORIGINS=${APP_URL}` and `COOKIE_SECURE=true` automatically.
- Keep `BIOMETRIC_ENABLED=false` until an independent threshold validation and privacy/legal approval are recorded (`docs/PRODUCTION_HARDENING.md`).
- Keep `NEXT_PUBLIC_PREVIEW_PAGES_ENABLED=false` unless roster/billing/client-portal preview routes are explicitly approved. Changing this requires rebuilding the `web` image.
- `SELFIE_RETENTION_POLICY=not_configured` is rejected by `app/core/config.py` as soon as `ATTENDANCE_EVIDENCE_ENABLED=true` or `BIOMETRIC_ENABLED=true`.
- For S3/R2 evidence in production, use an externally provisioned HTTPS bucket and credentials; `docker-compose.seaweedfs.yml` is local testing only. Set `ATTENDANCE_EVIDENCE_STORAGE_BACKEND=s3`, `ATTENDANCE_EVIDENCE_S3_BUCKET`, `ATTENDANCE_EVIDENCE_S3_REGION`, `ATTENDANCE_EVIDENCE_S3_ENDPOINT_URL` (HTTPS), access keys, and apply `scripts/apply_s3_lifecycle.sh`.

---

## Step 4 — DNS and network checks

1. Point `attendance.example.com` (A/AAAA) to the server's public IP.
2. Confirm DNS propagation and ACME reachability from outside the server:

   ```bash
   dig +short attendance.example.com
   curl -I http://attendance.example.com   # expected to fail to connect before Caddy starts
   ```

3. Ensure nothing else on the host binds ports 80 or 443.

---

## Step 5 — Preflight validation

Set `COMPOSE_FILE` so every `docker compose` command (including `scripts/backup_database.sh`) uses both files:

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
docker compose config --quiet && echo "Compose configuration valid"
```

Check that production-critical values are present (do **not** print secrets):

```bash
grep -E '^(APP_ENV|APP_URL|SELFIE_RETENTION_POLICY|BIOMETRIC_ENABLED|ATTENDANCE_EVIDENCE_ENABLED)=' .env
test "$(grep -c 'REPLACE_WITH' .env)" -eq 0 && echo "No placeholders in .env"
```

Confirm no host ports are published for PostgreSQL, Redis, API, or web:

```bash
docker compose config --format json | python3 -c '
import json, sys
cfg = json.load(sys.stdin)
for name in ("postgres", "redis", "api", "web", "caddy"):
    print(name, cfg["services"][name].get("ports", []))
'
```

Expected: `postgres`, `redis`, `api`, and `web` show `[]`; `caddy` shows host ports `80` and `443`.

---

## Step 6 — Build and start the stack

```bash
cd /srv/smart-attendance
docker compose build
docker compose up -d
docker compose ps
```

Startup order is enforced by healthchecks: PostgreSQL and Redis → API (`alembic upgrade head`, `python -m app.bootstrap`, Uvicorn) → web → Caddy. Follow startup logs:

```bash
docker compose logs -f --tail=100 postgres redis api web caddy
```

Wait until all services are healthy:

```bash
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

If the API exits with a `ValidationError` from `app/core/config.py`, fix the offending variable in `.env` and rerun `docker compose up -d api`.

---

## Step 7 — Verify HTTPS, cookies, and application health

1. HTTPS redirect and certificate:

   ```bash
   curl -sS -I http://attendance.example.com | head -n 10     # 301/308 to https://
   curl -sS -I https://attendance.example.com/login | head -n 10
   ```

   Confirm `HTTP/2 200`, HSTS, `X-Content-Type-Options`, and `X-Frame-Options` headers. Caddy stores certificates in the `caddy_data` volume and renews them automatically.

2. API liveness from inside the internal network:

   ```bash
   docker compose exec -T api curl -fsS http://127.0.0.1:8000/health/live
   ```

3. Log in and check cookie flags without printing tokens:

   ```bash
   curl -sS -D /tmp/sa-login-headers.txt -o /dev/null \
     -X POST https://attendance.example.com/api/auth/login \
     -H 'Origin: https://attendance.example.com' \
     -H 'Content-Type: application/json' \
     -d '{"email":"admin@attendance.example.com","password":"<bootstrap-password>"}'
   grep -i '^set-cookie:' /tmp/sa-login-headers.txt | sed 's/=.*/=<redacted>/'
   rm -f /tmp/sa-login-headers.txt
   ```

   `sa_access` and `sa_refresh` must include `HttpOnly; Secure; SameSite=Lax`.

4. Sign in through the browser at `https://attendance.example.com/login` and verify:
   - **Laporan** tab shows the modes allowed by your role (from `GET /api/v1/auth/permissions`: `reports_modes` and `reports_monitoring_source`).
   - `GET /api/backend/admin/system-health` shows database operational and cleanup status.
   - A mutation (e.g. creating an office) succeeds, proving Origin + CSRF checks work through TLS.

5. Confirm cleanup and resource usage:

   ```bash
   docker compose logs --tail=30 cleanup
   docker stats --no-stream
   ```

---

## Step 8 — Immediate post-deploy actions

1. Change the bootstrap admin password in the UI (or via the authenticated API) right after first login. `python -m app.bootstrap` only creates the account when its email is absent, so the new password persists across restarts; still treat the `.env` bootstrap password as a live secret.
2. Rename the default organization (`Default Organization`) and configure its timezone, offices (lokasi operasional), and staffing targets.
3. Create roles, accounts, and employee links through **Manajemen Pengguna** / **Pengguna & Peran**. Keep `client_viewer` and `super_admin` grants minimal and audited.
4. Review `docs/PRODUCTION_HARDENING.md` before enabling attendance evidence, device binding enforcement for existing users, or biometrics. Do not mark `SELFIE_RETENTION_POLICY` approved or set `BIOMETRIC_THRESHOLD_CALIBRATED=true` without the required approvals.
5. Record the deployment date, release tag, operator, domain, and backup location in your operations log.

---

## Step 9 — Backups and restore drill

1. Backups are **not** automatic. Schedule `backup_all.sh` on the host (set `COMPOSE_FILE` and `BACKUP_ENGINE=docker` in the crontab environment):

   ```cron
   COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
   BACKUP_ENGINE=docker
   BACKUP_DIR=/srv/smart-attendance/backups
   15 2 * * * cd /srv/smart-attendance && bash scripts/backup_all.sh >> /var/log/sa-backup.log 2>&1
   15 3 * * * cd /srv/smart-attendance && BACKUP_ENGINE=docker bash scripts/monitor_backup_age.sh >> /var/log/sa-backup.log 2>&1
   ```

2. Encrypt and copy `./backups/` off-host to durable storage with a documented retention period. Backups contain sensitive employee and attendance data (`chmod 600`); never log their contents.
3. Run a non-destructive restore drill before declaring the server production-ready:

   ```bash
   bash scripts/verify_database_backup.sh ./backups/<dump-file>.dump
   bash scripts/monitor_backup_age.sh
   ```

   Full restore verification steps are in `docs/BACKUP_RESTORE_RUNBOOK.md`. If using S3/R2, also configure provider-side versioning/backup and lifecycle rules; the local evidence volume backup does not cover object storage.

---

## Step 10 — Day-2 operations

**Upgrade to a new release** (take a backup first; review Alembic migrations for reversibility):

```bash
cd /srv/smart-attendance
git fetch --tags
git checkout <new-release-tag>
docker compose build
docker compose up -d --no-deps api web cleanup
docker compose ps
```

Keep **one** API replica: migrations and bootstrap run at API startup and are not safe to race across replicas. To roll back, check out the previous tag, rebuild, and `docker compose up -d`; if a migration is not reversible, restore from the backup instead.

**Certificates**: Caddy renews Let's Encrypt certificates automatically using `caddy_data`. Keep port 80 open and back up the `caddy_data` volume with the same rigor as application data.

**Logs and monitoring**: Compose rotates container logs (`20m` x `7` files). Monitor `docker compose ps`, `docker stats`, `/api/v1/admin/system-health`, `scripts/monitor_backup_age.sh`, and Caddy access logs (`docker compose logs caddy`).

---

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `config --quiet` fails with `can't set distinct values on 'pids_limit'` | Compose older than v2.24 or incompatible override | Upgrade Compose; use `deploy.resources.limits.pids` (already configured). |
| API exits with `Production requires an explicit SELFIE_RETENTION_POLICY` | Evidence or biometrics enabled without approved policy | Set an approved policy or keep both flags `false`. |
| API exits with `Production requires externally provisioned credentials` | Localdev S3 keys or SeaweedFS override applied | Use real S3/R2 credentials; never load `docker-compose.seaweedfs.yml` in prod. |
| Browser login returns 403 `CSRF origin check failed` | `APP_URL` does not match the public origin, or proxy headers missing | Set `APP_URL=https://<exact-domain>` and rebuild `web`; Caddy forwards `X-Forwarded-*`. |
| Login works locally but cookies are rejected in browser | `COOKIE_SECURE=false` over HTTPS | Prod override forces `COOKIE_SECURE=true`; verify `docker compose config`. |
| Certificates not issued | Ports 80/443 blocked or DNS not pointing at server | Open 80/443, verify DNS, inspect `docker compose logs caddy`. |
| `403 device_id is required` for existing clients | `DEVICE_BINDING_REQUIRED=true` | Expected for bound-account rollout; follow device reset procedure in `docs/multi-model-vibe-coding-context.md`. |
| `read-only file system` in api/cleanup/web | Writing outside mounted volumes/tmpfs | Check `CLEANUP_STATE_PATH` and `ATTENDANCE_EVIDENCE_LOCAL_DIR` point at the declared volumes; inspect container logs. |

---

## Final go/no-go checklist

- [ ] `APP_ENV=production` forced by `docker-compose.prod.yml`; no `REPLACE_WITH` placeholders in `.env`; `.env` mode `0600`.
- [ ] HTTPS works with valid certificate; `sa_access`/`sa_refresh` cookies are `HttpOnly; Secure`.
- [ ] PostgreSQL, Redis, API, and web have **no** host ports; only Caddy publishes 80/443.
- [ ] Firewall allows only 22/80/443; NTP enabled.
- [ ] Bootstrap admin password rotated; least-privilege role grants reviewed.
- [ ] Legal/privacy approvals recorded; `BIOMETRIC_ENABLED=false` and `SELFIE_RETENTION_POLICY=not_configured` until approved.
- [ ] Database + evidence backup scheduled, encrypted off-host, and a restore drill passed.
- [ ] `scripts/monitor_backup_age.sh`, system health, and container resource usage monitored.
