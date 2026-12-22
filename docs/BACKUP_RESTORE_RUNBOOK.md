# Backup & restore runbook

This runbook covers the operational backup of PostgreSQL and the local evidence
volume. Treat backup files as sensitive: they contain employee and attendance
data. Restrict access, encrypt copies before off-host transfer, and never log
their contents.

## What is backed up

- PostgreSQL database: custom-format `pg_dump` (metadata + operational rows).
- Attendance evidence volume: `tar.gz` of `attendance_evidence_data`.
- State file: `backups/health.json`, written after each cycle and consumed by
  `GET /api/v1/admin/system-health`.

Object-store evidence (when `ATTENDANCE_EVIDENCE_STORAGE_BACKEND=s3`) must have
its own provider-side backup and lifecycle; these scripts do not replace it.

## Run a backup

```bash
bash scripts/backup_all.sh
bash scripts/monitor_backup_age.sh
```

`backup_all.sh` writes both artifacts under `./backups/` with `0600` permissions
and updates `health.json`. `monitor_backup_age.sh` exits non-zero when the last
cycle failed or is older than `BACKUP_MAX_AGE_HOURS` (default 26).

## Scheduling

Example crontab (daily 02:15 UTC, with age check at 03:15 UTC):

```cron
15 2 * * * cd /srv/smart-attendance && bash scripts/backup_all.sh >> /var/log/sa-backup.log 2>&1
15 3 * * * cd /srv/smart-attendance && bash scripts/monitor_backup_age.sh >> /var/log/sa-backup.log 2>&1
```

Set `BACKUP_ENGINE=podman` (default) or `docker` to match the host runtime.
Set `BACKUP_DIR` and `BACKUP_STATE_PATH` to a restricted, persistent location.

## Restore drill (non-destructive)

1. Verify the dump without touching the live database:
   ```bash
   bash scripts/verify_database_backup.sh ./backups/<dump-file>.dump
   ```
2. Restore into a separate database (never the live `attendance` DB):
   ```bash
   podman exec -T attendance-postgres pg_restore \
     -U attendance -d attendance_restore_check_<date> --clean --if-exists \
     < ./backups/<dump-file>.dump
   ```
3. Confirm the migration revision and representative rows in the restore-check
   database, then have the database operator drop it.
4. Restore the evidence volume into a scratch location and confirm referenced
   artifacts exist:
   ```bash
   mkdir -p /tmp/evidence-restore-check
   tar xzf ./backups/attendance-evidence-<timestamp>.tar.gz -C /tmp/evidence-restore-check
   ```
5. Record the date, operator, result, and any follow-up in the deployment log.

A successful dump is not a restore drill. Repeat this at the frequency required
by your RPO/RTO policy and after any storage or migration change.
