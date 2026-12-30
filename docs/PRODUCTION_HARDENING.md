# Production hardening and validation

This is an operational checklist, not a claim of legal compliance, biometric accuracy, or security
certification. Have privacy/legal, security, and operations owners approve the items that apply to
each deployment jurisdiction and workforce.

The requested deployment context is Indonesia, with a 90-day retention target and no biometric
validation report/dataset supplied. The 90-day cap is applied to attendance selfie/evidence artifacts.
The same period is not yet enforced for biometric templates, GPS on attendance records/events, or
audit history; do not mark `SELFIE_RETENTION_POLICY` approved or enable production biometrics until
those data classes and any legal holds have an implemented, tested lifecycle. No Indonesian legal
interpretation or compliance certification is made here.

## Authorization and tenant boundaries

- Attendance evidence access now resolves the evidence's attendance record (or its linked event),
  verifies organization and employee consistency, and checks the record's office against the caller's
  office grants. An office admin without a matching grant is denied.
- Office-scoped command roles use their explicit office grants in `TenantContext`; employee office
  membership is not substituted for those grants when explicit scope exists.
- PostgreSQL row-level security is still **not implemented**. API authorization remains the primary
  tenant boundary. Before enabling direct database access or untrusted reporting clients, design and
  test RLS with a non-owner runtime database role, including authentication, migrations, bootstrap,
  background jobs, super-admin access, and cross-organization grants. Do not treat application-set
  session variables as protection from a compromised application database credential.
- Preserve regression tests for cross-organization access, office-grant boundaries, and combined-role
  behavior whenever authorization rules change.

## Biometric and privacy go/no-go

`APP_ENV=production` always requires non-placeholder `SECRET_KEY` and `BOOTSTRAP_ADMIN_PASSWORD`.

Biometric-specific gates apply only when `BIOMETRIC_ENABLED=true`. Keeping it `false` lets production
start without ONNX models or a calibration attestation, provided attendance uses the non-biometric
path. When biometrics are enabled, validation requires:

- ONNX models are required, the threshold is explicitly marked calibrated, and the active AES key
  version is configured.
- `SELFIE_RETENTION_POLICY` is explicitly set (also required when attendance evidence is enabled).

These are configuration gates only. `BIOMETRIC_THRESHOLD_CALIBRATED=true` is an operator attestation;
it does not measure accuracy or prove that a threshold is appropriate. Do not set it until an
independent evaluation has been approved and recorded. Use a representative, consented/authorized
validation set and report genuine/impostor distributions, false-accept and false-reject rates with
confidence intervals, relevant demographic/device strata, and the selected operating threshold.
Evaluate presentation attacks separately; the current challenge/texture checks are not certified PAD.
Synthetic fixtures and latency benchmarks are not biometric validation.

Employee self-service biometric enrollment (`BIOMETRIC_SELF_ENROLLMENT_ENABLED`) stays `false` until legal approval. Production config rejects it unless `BIOMETRIC_APPROVAL_REQUIRED=true`.

Before collecting or retaining real employee biometrics, record and approve:

- The specific purposes and lawful basis for enrollment, matching, attendance evidence, audit, and
  any secondary use; provide clear employee notice and an accessible alternative process.
- Retention and deletion periods separately for captured frames, encrypted biometric templates,
  attendance evidence, metadata/GPS, and audit records. Confirm applicable statutory or contractual
  holds and deletion/appeal requirements with local counsel.
- Who can enroll, approve, view, export, and delete each data class; how access is logged and reviewed.
- Encryption/key ownership, rotation, revocation, backup protection, incident response, and any
  cross-border storage or processor arrangements.
- Human review and a non-biometric attendance path for uncertain matches, failed capture, disability,
  or unavailable devices.

The application does not provide legal review, a consent workflow, a DPIA, an alternative biometric
path, or independent accuracy/PAD certification. The configured attendance-evidence retention is
enforced only when the cleanup job below is scheduled and storage deletion succeeds.

## Secrets and evidence storage

- Do not use the placeholders in `.env.example`. Inject production values from the deployment's secret
  manager; do not commit `.env`, print secrets to logs, or reuse keys across environments.
- Compose requires database and Redis credentials and defaults API publishing to loopback. Its
  built-in S3 credentials are local-development-only; the config generator rejects them in
  production. For production, layer `docker-compose.prod.yml` on `docker-compose.yml`: it removes
  all host ports for PostgreSQL, Redis, API, and web, terminates HTTPS at Caddy (`docker/caddy/Caddyfile`),
  forces `APP_ENV=production`, Secure cookies, read-only app containers, and resource limits.
  Follow `docs/PRODUCTION_DEPLOYMENT.md` for the manual first deployment. Set
  `API_BIND_ADDRESS=0.0.0.0` only for an intentional, firewalled deployment.
- The local PostgreSQL and Redis host ports default to `15432` and `16379` to avoid common local
  service conflicts. Override them with `POSTGRES_HOST_PORT` and `REDIS_HOST_PORT` when needed;
  container-to-container connections continue to use ports `5432` and `6379`.
- The SeaweedFS S3 configuration is generated at container startup from the S3 credentials and stored
  in a private named volume, rather than checked in as a plaintext config file. The file remains
  mode `0600` and is owned by SeaweedFS's runtime UID/GID; Compose defaults these to `1000:1000`.
  Override `SEAWEEDFS_UID`/`SEAWEEDFS_GID` if the image's `seaweed` account uses different IDs.
- Local evidence uses a named Docker volume at `/app/storage/attendance-evidence`. This protects
  against container replacement, but it is not a backup or multi-host storage strategy. For
  production, prefer a managed object store with TLS, private buckets, least-privilege credentials,
  encryption, access logging, and a tested retention/lifecycle policy.
- Production evidence S3 requires an explicit bucket, region, and HTTPS endpoint. Apply
  `docker/s3/evidence_lifecycle.json` with `scripts/apply_s3_lifecycle.sh`, then verify the bucket
  policy (private bucket, TLS, lifecycle, encryption, access logging) with the provider's tooling.
  Deploy R2 with the base `docker-compose.yml`. The optional
  `docker-compose.seaweedfs.yml` is for local S3 testing. API and cleanup
  receive the same evidence storage environment settings.
- Evidence storage can be changed at runtime from the superadmin page **Penyimpanan bukti absensi**
  (`/storage-settings`; API `GET/PUT /api/v1/admin/storage-settings`, `POST .../test`). Options are local
  disk or any S3-compatible store (Cloudflare R2, AWS S3, MinIO). Only one profile is active at a time.
  New uploads use the active profile. Each evidence artifact records the profile it was written to, so
  older evidence stays readable after a switch. With no active profile, the `ATTENDANCE_EVIDENCE_*`
  environment settings apply.
- New image keys use `v2/{category}/{organization_id}/{YYYY}/{MM}/{DD}/{object_id}.{ext}`.
  Mobile attendance and patrol uploads with capture context use the site time zone.
  Cleaning uses the assignment duty date. Legacy clients can still commit previously
  issued keys. Existing objects keep their recorded key and storage profile.
  Bucket lifecycle rules that select only `attendance-evidence/` apply to legacy objects.
  Review the rules for `v2/` separately before applying a bucket lifecycle change.
- Attendance selfies use their existing attendance evidence retention policy. For
  operational photos, configure `CLEANING_PHOTO_RETENTION_DAYS`,
  `PATROL_PHOTO_RETENTION_DAYS`, and `ISSUE_PHOTO_RETENTION_DAYS` on the API and
  cleanup worker. Unset values disable automatic expiry for that category.
  When enabled, the rules cover recorded local and S3 photos, including legacy
  keys. Photos past their deadline cannot be opened and the cleanup worker
  keeps an auditable expiry marker on the associated activity or scan.
  Run `python -m app.jobs.prune_operational_photos` to preview one cleanup batch
  per category before enabling deletion in a live worker.
- Orphan cleanup keeps the configured grace period and checks current database
  references and object age again before deleting. Keep R2 private. The API
  issues short-lived read links after checking the caller's scope.
- Saved S3 secret keys are encrypted with AES-256-GCM using `STORAGE_SECRET_KEY` (base64 of 32 random
  bytes). Set it on the API before saving S3 credentials; the settings page refuses S3 saves without it.
  Never commit this key. Losing it makes saved S3 credentials unreadable, so re-enter them after
  rotating it. Store the key in the secret manager, separate from the database backups.
- `python -m app.jobs.run_cleanup` runs all retention jobs (evidence, GPS, audit, and biometric
  templates when enabled) and writes `cleanup.json`. Compose provides a `cleanup` service that runs
  it every 24h; the API surfaces its status and age in system health.
- `GET /api/v1/health/metrics` exposes lightweight in-process request counters and latency. Logs are
  structured JSON with `X-Request-ID` propagation.
- Backup automation and restore drill steps are in `docs/BACKUP_RESTORE_RUNBOOK.md`.
- `python -m app.jobs.prune_attendance_evidence` processes up to 200 expired artifacts per run.
  Configured organization selfie-retention days may shorten, but cannot extend, the 90-day global
  evidence maximum. Schedule the cleanup command frequently enough for the expected evidence volume
  and monitor its output/logs; failed object deletions must be investigated. This worker currently
  expires attendance evidence only; it does not yet expire biometric templates or scrub GPS/audit
  records. Do not claim a complete 90-day policy until those data classes have an approved lifecycle
  and verified cleanup job. Apply a separate object-store lifecycle only if it matches the
  application retention and legal-hold policy.

## Database and evidence backups

The scripts below use the Compose PostgreSQL service. The backup is a custom-format `pg_dump`; it
contains sensitive employee and attendance data. The script creates files with owner-only permissions
under `./backups/`, which is git-ignored.

```bash
bash scripts/backup_database.sh
bash scripts/verify_database_backup.sh ./backups/<backup-file>.dump
```

The restore verification creates a separate `attendance_restore_check_*` database and leaves it for
inspection. It does not overwrite the live `attendance` database. Verify the migration version and
application-level data/constraints, then arrange cleanup through the database operator.

These scripts do **not** back up the local evidence volume or SeaweedFS/object-store contents. Back up
those separately, encrypt backup copies before off-host transfer, restrict access, set a documented
retention period, and test recovery of both database metadata and referenced evidence. For production,
automate backups using the hosting platform's supported mechanism, monitor backup age/failure, and
record RPO/RTO targets. A successful `pg_dump` is not a restore drill.
