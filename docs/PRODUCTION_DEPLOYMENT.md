# Production deployment with a separate standby

For two web/API nodes behind an existing HTTPS load balancer, use [the two-host Compose procedure](CLUSTER_DEPLOYMENT.md). Its node templates select a separate Compose stack. The commands below apply only to the original deployment.

For synthetic dashboard verification use the [separate staging runbook](dashboard-staging.md).
Keep its Compose project, credentials, local evidence and database separate from this deployment.

Use a dedicated Linux primary and a physical standby on another host. The deployment
operator must have the approved revision and either a trusted CI receipt or a [signed local verification](MANUAL_DEPLOYMENT.md). Ordinary
`docker compose up` is a development command. Keep the public route closed
until all checks pass. The CLI below always selects the local default Docker context.

For application security gates, legal/privacy prerequisites, and biometric approval requirements, read [`docs/PRODUCTION_HARDENING.md`](PRODUCTION_HARDENING.md) **before** step 1. For backup/restore drills, read [`docs/BACKUP_RESTORE_RUNBOOK.md`](BACKUP_RESTORE_RUNBOOK.md).

## Architecture

```text
Internet (80/443)
   │
   ▼
nginx (edge network, TLS + security headers)
   │ reverse_proxy
   ▼
web:3000 (Next.js BFF, HttpOnly cookies, CSRF/Origin check)
   │ BACKEND_ORIGIN=http://api:8000
   ▼
api:8000 (FastAPI, runtime login only)
   ├── postgres:5432 (PostGIS, restricted private replication endpoint)
   ├── redis:6379    (rate limits, internal network only)
   └── evidence volume / external S3/R2
cleanup (daily retention job, shares API state/evidence volumes)
```

Files involved:

| File | Role |
|---|---|
| `docker-compose.yml` | Base stack; loopback ports for local development. |
| `docker-compose.prod.yml` | Production override: TLS edge, no host DB/Redis/API/web ports, `APP_ENV=production`, Secure cookies, read-only app containers, resource limits. |
| `docker/nginx/production.template` | Public TLS site, security headers, reverse proxy to `web:3000`. |
| `docker-compose.primary-tls.yml` | Adds the private peer listener and TLS files for the primary. |
| `docker-compose.replica.yml` | Standalone physical standby on the second host. |
| `/etc/smart-attendance/production.env` | Server-local deployment settings, mode 0600. |

**Requirements**: Linux (Ubuntu 24.04 LTS or similar), Docker Engine 25+, **Docker Compose v2.24.4+** (for `!reset` in `docker-compose.prod.yml`), 4 vCPU / 8 GB RAM / 40 GB disk minimum, a public domain with A/AAAA records, and restricted SSH and public ports 80 and 443 (80 and 443 are required for ACME certificate issuance/renewal).

---

## Required receipt replica

Follow [receipt prerequisites](mobile-receipts.md) before routing traffic.
Provision a physical standby on a separate host. Set RECEIPT_STANDBY to the
physical slot name matching its application_name. The single-host Compose
stack does not create this standby. Verify replay privileges on the primary
and read access to the expanded reconciliation tables on the standby.
In production, readiness returns 503 when the slot is absent or cannot
confirm replay within the two-second probe. The monitor checks readiness.
Liveness alone only proves the API process responds.

## Step 1 — Prepare the server

1. Create a dedicated deploy user with root-equivalent Docker access and log in as it:

   ```bash
   sudo adduser --disabled-password --gecos "" deploy
   sudo usermod -aG docker deploy
   sudo -iu deploy
   ```

2. Install Docker Engine and the Compose plugin from Docker's official repository (do not use distro `docker-compose` v1). Verify:

   ```bash
   docker --version
   docker compose version   # must be >= 2.24.4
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

Verify this is a clean production checkout with no local development overrides.

```bash
test ! -e .env && test ! -e frontend/.env
git submodule update --init --recursive
```

Verify `docker-compose.yml`, `docker-compose.prod.yml`, `docker/nginx/production.template`, and `docs/PRODUCTION_HARDENING.md` exist in the checkout.

---

## Step 3 — Provision production secrets and settings

On a new installation copy [the blank template](../docker/production.env.example)
to `/etc/smart-attendance/production.env`. Use mode 0600 and provision credentials
through your secret manager. Use a fresh `openssl rand -hex 32` result for each
password, SECRET_KEY and DEVICE_WEB_BFF_KEY. Use a separate Base64-encoded
32-byte random key for STORAGE_SECRET_KEY. Preserve existing encryption keys,
administrator password and data volumes on upgrades. Never commit these files.
Use Python 3.11 or newer, OpenSSL, and a Compose plugin supporting !override.
Use one assignment per line with no interpolation, shell substitutions or inline comments.

Set APP_URL to a public HTTPS origin, MONITOR_TLS_HOST to its hostname and
ACME_EMAIL to the operations mailbox. PRODUCTION_DB_VOLUME must identify a
dedicated production volume. The local recovery volume is forbidden. The managed
project name is `smart-attendance-prod`. Existing deployments with a different project,
volume mapping or privileged application login require a reviewed migration using
a separate copy first. Reconcile evidence, Redis, Nginx and PostgreSQL volumes.
Never initialize a new cluster as a shortcut to upgrading an existing one.

Set distinct private primary and replica IPv4 addresses and a non-overlapping
Docker /24. Keep PRIMARY_SECRET_DIR outside the checkout, mode 0700, with
server.crt, server.key and standby-ca.crt. The certificate must include the
private IP SAN. Prepare the standby credentials separately. Keep TCP 5432
restricted to the peer IP at the host, Docker forwarding layer and upstream
firewall. Never expose replication publicly. Verify both directions from a
non-peer and from the peer.

Create `storage/database-backup/.env` containing only DATABASE_BACKUP_KEY and
optionally the approved retention flag. Create `.env.receipts` beside it with
CUTOVER_PUBLIC_KEY and RECEIPT_STANDBY_DSN. Both files require mode 0600.
Follow the [backup runbook](BACKUP_RESTORE_RUNBOOK.md) for key custody and
approval. Use a new independent 32-byte Base64 backup key for a new installation.
The standby DSN must match this exact form with provisioned values

```text
postgresql://attendance_backup:<password>@<replica-private-ip>:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt
```

Provision `backups/database` and `backups/health` as private directories accessible to
UID 10001. Publish only the verifier status in `backups/health/health.json`.
See the alert receiver requirements below. The production overlay uses explicit
service environments. Review applicable feature variables before enabling a module.
The API reads the backup key for protected archive verification. Restrict Docker
access and keep off-host credentials and approval signing keys outside the stack.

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
   curl -I http://attendance.example.com   # expected to fail to connect before Nginx starts
   ```

3. Ensure nothing else on the host binds ports 80 or 443.

---

## Step 5 — Preflight validation

Run from the repository root. This only validates inputs, certificate files
and the effective Compose graph. It never starts services. Set the expected
origin independently from the approved release record, including the HTTPS
scheme and without a trailing slash. Keep it unchanged across all three commands.
For a separate deployment, substitute its own reviewed hostname.
Both initialize and release require --expected-origin. Omitting the option
in check mode only validates internal consistency. The selected revision
must reference mobile as a Git submodule commit matching the CI receipt.

Run `bash scripts/mobile-regression.sh deployment` with the project virtual
environment, Docker Compose plugin and OpenSSL for a local rehearsal using
synthetic inputs. Confirm that neither Compose test was skipped.

```bash
ENVFILE=/etc/smart-attendance/production.env
EXPECTED_ORIGIN=https://attendance.griyaresikmandiri.com
python3 scripts/production_compose.py check --env-file "$ENVFILE" --expected-origin "$EXPECTED_ORIGIN"
```

The check compares the passkey origin with Nginx, CORS and the web build and
runtime. It checks the private BFF route, secure cookies, bootstrap identity
and restore-only profile, standby CA mount and backup settings. A successful
check says nothing about public reachability, live replication or restored
evidence. Verify those separately before routing traffic.

### Optional local passkey and restore rehearsal

Run on a development machine with the project Python and frontend dependencies,
Playwright Chromium and the local `postgis/postgis:16-3.5` image. Use the
approved origin from step 5. The browser intercepts page navigation locally.
The rehearsal launches two disposable containers and uses synthetic credentials.

```bash
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --passkey-restore "$EXPECTED_ORIGIN"
```

This exercises migrations, bootstrap, passkey enrollment and authentication,
encrypted logical backup, and fresh authentication on the recovered copy.
The second database starts from template0 to avoid duplicate PostGIS schemas.
Verify public TLS, the deployed BFF and cross-host recovery separately.

## Step 6 — Initialize once and release

For manual deployment, follow [local verification and signing](MANUAL_DEPLOYMENT.md) for both initialize and release. For the CI path, use the protected CI artifact for the reviewed main revision. The CLI checks
job results and Git identities. It does not authenticate the artifact issuer
or prove independent approval. Confirm the approved SHA through the release
record, verify artifact provenance, and require independent review before running.
Do not supply a fabricated receipt. Freeze writes during incompatible upgrades.

```bash
RECEIPT=/private/review/ci-receipt.json
# Set APPROVED_REVISION to the full independently reviewed Git SHA.
python3 scripts/production_compose.py initialize --env-file "$ENVFILE" \
  --expected-origin "$EXPECTED_ORIGIN" --ci-receipt "$RECEIPT" --approved-revision "$APPROVED_REVISION"
```

Initialize only for a new primary. This creates a new external data volume,
starts PostgreSQL, provisions restricted accounts, migrates, bootstraps, grants
privileges and creates a physical slot. It does not expose the web service.
Investigate any partial initialization before retrying. Preserve the volume.
Follow the [replica runbook](production-replica.md) and bring up the [standby](../docker-compose.replica.yml) on its separate host, verify replay,
configure continuous WAL archival and complete a verified backup. Monitor retained
WAL and disk capacity from slot creation. Do not create a slot without a ready peer.

After all gates pass, including a fresh five-component backup and staged recovery

```bash
python3 scripts/production_compose.py release --env-file "$ENVFILE" \
  --expected-origin "$EXPECTED_ORIGIN" --ci-receipt "$RECEIPT" --approved-revision "$APPROVED_REVISION"
```

When migrating from Caddy, stop the old proxy before starting Nginx to free ports 80 and 443. Keep the old certificate volumes for rollback. Certbot requests a new certificate using HTTP-01, so allow public access to port 80 during deployment. Nginx enables HTTPS within 30 seconds of issuance. Schedule downtime for the switch.

The production chain is provision → migrate → grants → API readiness → web → Nginx.
The API never runs migrations. The cluster administrator remains `attendance` for compatibility. Only designated one-shot jobs and the database server receive its credentials. The CLI waits for readiness. The restore image is built separately and never started by the ordinary release profile. A failure can leave
some services or schema changes in place. Keep ingress closed and inspect the
specific failure before retrying. Use the following shell function for operational
checks in a clean shell with the same protected env file

```bash
attendance_compose() {
  env -i HOME="$HOME" PATH="$PATH" docker --context default compose --project-name smart-attendance-prod \
    --env-file "$ENVFILE" --profile monitoring -f docker-compose.yml \
    -f docker-compose.prod.yml -f docker-compose.primary-tls.yml \
    -f docker-compose.alert-relay.yml "$@"
}
attendance_compose ps --all
```

## Step 7 — Verify HTTPS, cookies, and application health

1. HTTPS redirect and certificate:

   ```bash
   curl -sS -I http://attendance.example.com | head -n 10     # 301/308 to https://
   curl -sS -I https://attendance.example.com/login | head -n 10
   ```

   Confirm `HTTP/2 200`, HSTS, `X-Content-Type-Options`, and `X-Frame-Options` headers. Certbot stores certificates in the `letsencrypt` volume and renews them automatically.

2. API liveness from inside the internal network:

   ```bash
   attendance_compose exec -T api curl -fsS http://127.0.0.1:8000/health/live
   attendance_compose exec -T api curl -fsS http://127.0.0.1:8000/health/ready
   ```

3. Check cookie attributes in the browser after MFA. Do not copy tokens,
   passwords or headers into logs. Access and refresh cookies require
   HttpOnly, Secure and SameSite=Lax.

4. Sign in through the browser at `https://attendance.example.com/login` and verify:
   - **Laporan** tab shows the modes allowed by your role (from `GET /api/v1/auth/permissions`: `reports_modes` and `reports_monitoring_source`).
   - `GET /api/backend/admin/system-health` shows database operational and cleanup status.
   - A mutation (e.g. creating an office) succeeds, proving Origin + CSRF checks work through TLS.

5. Confirm cleanup and resource usage:

   ```bash
   attendance_compose logs --tail=30 cleanup
   docker stats --no-stream
   ```

---

## Step 8 — Immediate post-deploy actions

1. Change the bootstrap admin password in the UI (or via the authenticated API) right after first login. `python -m app.bootstrap` creates the account only when the users table is empty. Changing or retiring that login will not recreate it on restart. Keep the bootstrap password private.
2. On a new database, verify the owner organization Griya Resik Mandiri (`GRM`) and configure its timezone, offices and staffing targets. Register outsourcing customers as client companies with site and service contracts under GRM. Bootstrap preserves existing organizations and accounts.
3. Create roles, accounts, and employee links through **Manajemen Pengguna** / **Pengguna & Peran**. Keep `client_viewer` and `super_admin` grants minimal and audited.
4. Review `docs/PRODUCTION_HARDENING.md` before enabling attendance evidence, device binding enforcement for existing users, or biometrics. Do not mark `SELFIE_RETENTION_POLICY` approved or set `BIOMETRIC_THRESHOLD_CALIBRATED=true` without the required approvals.
5. Record the deployment date, release tag, operator, domain, and backup location in your operations log.

---

## Step 9 — Backups and restore drill

1. Configure the [verified backup cycle](BACKUP_RESTORE_RUNBOOK.md) with independent
   off-host storage, continuous WAL archival and evidence replication. The local
   `backup_all.sh` job cannot establish full coverage.
2. Verify the monitor receives complete state and independently test a failed
   cycle and its recovery. Run `APP_ENV=production bash scripts/monitor_backup_age.sh`
   with the same BACKUP_STATE_PATH as the scheduled verifier.
3. Run an isolated restore exercise, document loss and recovery times and verify
   evidence objects against metadata. Keep rollout blocked until review.

---

## Step 10 — Day-2 operations

**Upgrade to a new release** (take a backup first; review Alembic migrations for reversibility):

```bash
cd /srv/smart-attendance
git fetch --tags
git checkout <new-release-tag>
git submodule update --init --recursive
```

Repeat the preflight and release procedure with the new reviewed SHA and
trusted receipt. Skip initialization. Keep a single API replica. Run the isolated rollback drill first. Before routing traffic to a previous
release, confirm its actual revision was exercised against the forward schema.
Prevent its startup command from rerunning migrations against an unknown head.
Keep an independent reviewer and a pre-restore copy. For any incompatible
migration, freeze writes and [restore to a separate candidate](BACKUP_RESTORE_RUNBOOK.md).
Never overwrite the active database or downgrade blindly. Recheck readiness,
mobile sessions, SOS receipts and queue recovery before switching traffic.

**Certificates**: Certbot renews Let's Encrypt certificates automatically using `letsencrypt`. Keep port 80 open and back up the `letsencrypt` volume with the same rigor as application data.

**Logs and monitoring**: Compose rotates container logs (`20m` x `7` files). Monitor `attendance_compose ps`, `docker stats`, `/api/v1/admin/system-health`, `scripts/monitor_backup_age.sh`, and Nginx access logs (`docker compose logs nginx`).

---

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `config --quiet` fails with `can't set distinct values on 'pids_limit'` | Compose older than v2.24 or incompatible override | Upgrade Compose; use `deploy.resources.limits.pids` (already configured). |
| API exits with `Production requires an explicit SELFIE_RETENTION_POLICY` | Evidence or biometrics enabled without approved policy | Set an approved policy or keep both flags `false`. |
| API exits with `Production requires externally provisioned credentials` | Localdev S3 keys or SeaweedFS override applied | Use real S3/R2 credentials; never load `docker-compose.seaweedfs.yml` in prod. |
| Browser login returns 403 `CSRF origin check failed` | `APP_URL` does not match the public origin, or proxy headers missing | Set `APP_URL=https://<exact-domain>` and rebuild `web`; Nginx forwards `X-Forwarded-*`. |
| Login works locally but cookies are rejected in browser | `COOKIE_SECURE=false` over HTTPS | Prod override forces `COOKIE_SECURE=true`; repeat the production preflight. |
| Certificates not issued | Ports 80/443 blocked or DNS not pointing at server | Open 80/443, verify DNS, inspect `attendance_compose logs certbot nginx`. |
| `403 device_id is required` for existing clients | `DEVICE_BINDING_REQUIRED=true` | Expected for bound-account rollout; follow device reset procedure in `docs/multi-model-vibe-coding-context.md`. |
| `read-only file system` in api/cleanup/web | Writing outside mounted volumes/tmpfs | Check `CLEANUP_STATE_PATH` and `ATTENDANCE_EVIDENCE_LOCAL_DIR` point at the declared volumes; inspect container logs. |

---

## Final go/no-go checklist

- [ ] `APP_ENV=production` forced by `docker-compose.prod.yml`; protected inputs verified, configuration mode 0600.
- [ ] HTTPS works with valid certificate; `sa_access`/`sa_refresh` cookies are `HttpOnly; Secure`.
- [ ] Redis, API and web have no host ports. Only Nginx publishes public 80/443. PostgreSQL accepts replication on the private peer path.
- [ ] Public firewall restricted to HTTPS, HTTP and authorized administrative access. NTP enabled.
- [ ] Bootstrap admin password rotated; least-privilege role grants reviewed.
- [ ] Legal/privacy approvals recorded; `BIOMETRIC_ENABLED=false` and `SELFIE_RETENTION_POLICY=not_configured` until approved.
- [ ] Database + evidence backup scheduled, encrypted off-host, and a restore drill passed.
- [ ] `scripts/monitor_backup_age.sh`, system health, and container resource usage monitored.


## Independent service alerts

Run the monitoring profile with the additional [relay overlay](../docker-compose.alert-relay.yml)
only after provisioning the receiver. The overlay uses a separate network and
only the alert queue volume. It receives no application environment file,
database URL, Redis credentials or application signing key. Configure
`ALERT_RECEIVER` as an HTTPS endpoint without query, fragment or credentials
and `ALERT_TOKEN_FILE` as a private absolute path outside the checkout, readable
by UID 10001. Use the production Compose files plus the overlay and
`--profile monitoring` consistently. Verify the rendered model with
`config --no-env-resolution --quiet` before activating.

Use a receiver dedicated to one deployment that routes to an independent
on-call service. It must validate the bearer token, accept only minute, stage,
signal and level, persist the Idempotency-Key and return HTTP 200 with
`{"ack":"<same Idempotency-Key>"}` after durable acceptance. Retries must
acknowledge the same key without paging twice. A failed or mismatched
acknowledgement retains the file and blocks later updates for that signal.
Investigate pending files and ALERT_DELIVERY_PENDING messages. Monitor the
host independently because an on-host relay cannot signal complete host loss.

Before launch, require on-call receipt of both failure and recovery from
authorized staging, including a failed receiver and retry. Keep redacted
timestamps and event IDs. Never place real receiver tokens in CI fixtures.
