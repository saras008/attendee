"""Compare the candidate with the write-locked original before cutover."""

import os
from uuid import uuid4

import asyncpg

from app.backups.vault import Problem

# Complete rows include assignment, tenant, actor, proof references, receipt and
# review state. A count or a set of IDs alone cannot detect altered evidence.
CRITICAL = (
    "privacy_cases", "biometric_templates", "biometric_profiles",
    "biometric_verification_attempts", "face_enrollment_attempts", "biometric_audit_logs",
    "attendance_sync_batches", "attendance_events", "attendance_records",
    "attendance_evidence_artifacts", "attendance_breaks", "attendance_approvals",
    "attendance_correction_requests", "attendance_exceptions", "attendance_audit_logs",
    "roster_assignments", "patrol_route_assignments", "cleaning_area_assignments",
    "photo_reviews", "patrol_scans", "sos_events", "cleaning_activities",
    "driver_permits", "driver_trips", "driver_duties", "driver_alerts",
    "driver_corrections", "driver_orders", "storage_profiles",
    "shifts", "employee_daily_shifts", "shift_schedule_weeks", "shift_exception_requests",
    "shift_responses", "shift_swaps", "roster_handovers", "bko_assignments", "bko_requests",
    "report_overtime_requests", "report_editions", "report_files", "billing_runs",
)


async def verify_receipts(source, candidate):
    """Both connections must be in transactions, with source writes stopped."""
    for conn in (source, candidate):
        await conn.execute("SET LOCAL TIME ZONE 'UTC'")
    for table in CRITICAL:
        primary = {"driver_duties": "attendance_id", "report_overtime_requests": "record_id"}.get(table, "id")
        query = f"""SELECT {primary}, sha256(convert_to(to_jsonb(t)::text, 'UTF8'))
                    FROM public.{table} t ORDER BY {primary}"""
        left = await source.cursor(query)
        right = await candidate.cursor(query)
        while True:
            rows = await left.fetch(512)
            if rows != await right.fetch(512):
                raise Problem(f"Selisih transaksi {table}. Peralihan dibatalkan. Periksa Pre-Restore.")
            if not rows:
                break


async def verify_standby(candidate):
    """Use an independently configured, read-only connection, never a restored DSN."""
    dsn = os.getenv("RECEIPT_STANDBY_DSN")
    slot = os.getenv("RECEIPT_STANDBY", "").strip()
    production = os.getenv("APP_ENV", "").strip().lower() in {"prod", "production"}
    if not production and not slot and not dsn:
        return
    if not slot or not dsn:
        raise Problem("Replika penerimaan belum dikonfigurasi. Peralihan dibatalkan.")
    replica = await asyncpg.connect(dsn, timeout=10, command_timeout=120)
    try:
        async with replica.transaction(isolation="repeatable_read", readonly=True):
            receiving = """
                    SELECT pg_is_in_recovery() AND EXISTS (
                        SELECT 1 FROM pg_stat_wal_receiver
                        WHERE status = 'streaming' AND slot_name = $1
                    )"""
            if await replica.fetchval("SELECT current_user='attendance_backup'"):
                receiving = "SELECT attendance_control.receiving($1)"
            elif production:
                raise Problem("Pembanding harus memakai identitas cadangan.")
            if not await replica.fetchval(receiving, slot):
                raise Problem("Replika penerimaan tidak sesuai atau belum aktif.")
            await verify_receipts(replica, candidate)
    finally:
        await replica.close()


async def reconcile(live, candidate):
    # A database rollback must never roll back authentication or grant access.
    for query in (
        "SELECT version_num FROM alembic_version ORDER BY 1",
        "SELECT id,organization_id,email,password_hash,is_active,deleted_at,binding_migrated_at FROM users ORDER BY id",
        "SELECT user_id,role_id,organization_id,office_id FROM user_roles ORDER BY 1,2,3,4",
        "SELECT id,name FROM roles ORDER BY id",
        "SELECT to_jsonb(p)::text FROM security_profiles p ORDER BY user_id",
        "SELECT id,user_id,organization_id FROM employees WHERE user_id IS NOT NULL ORDER BY id",
    ):
        if await live.fetch(query) != await candidate.fetch(query):
            raise Problem(
                "Skema atau identitas dan hak akses berubah. Perlu rekonsiliasi operator."
            )
    await verify_standby(candidate)
    await verify_receipts(live, candidate)
    versions = await live.fetch("SELECT id,token_version FROM users")
    await candidate.executemany(
        "UPDATE users SET token_version=greatest(token_version,$2::integer)+1 WHERE id=$1",
        [(v["id"], v["token_version"]) for v in versions],
    )
    await candidate.execute("""
        UPDATE refresh_tokens SET revoked_at=now() WHERE revoked_at IS NULL;
        UPDATE web_browsers SET trusted_until=NULL;
        DELETE FROM web_challenges;
        DELETE FROM device_challenges;
        UPDATE device_replacements SET state='cancelled' WHERE state IN ('pending','approved');
    """)
    devices = await live.fetch("SELECT id FROM user_devices WHERE status='active'")
    await candidate.execute(
        """
        UPDATE user_devices SET status='revoked',revoked_at=now(),revoke_reason='Database restore'
        WHERE status='active' AND NOT (id=ANY($1::uuid[]))
    """,
        [d["id"] for d in devices],
    )
    bindings = await live.fetch("SELECT id FROM personal_bindings WHERE state='active'")
    await candidate.execute(
        """
        UPDATE personal_bindings SET state='revoked',ended_at=now(),reason='Database restore'
        WHERE ended_at IS NULL AND NOT (id=ANY($1::uuid[]))
    """,
        [b["id"] for b in bindings],
    )

    # Never accept an already used permit again. Missing permits require human review.
    query = """SELECT g.id,g.consumed_at,g.digest,s.organization_id,s.employee_id
               FROM attendance_offline_grants g JOIN attendance_sessions s ON s.id=g.session_id"""
    current = {r["id"]: r for r in await live.fetch(query)}
    previous = {r["id"]: r for r in await candidate.fetch(query)}
    reviews = []
    for grant in current.keys() | previous.keys():
        if current.get(grant) == previous.get(grant):
            continue
        row = current.get(grant) or previous[grant]
        reviews.append((uuid4(), row["organization_id"], row["employee_id"], grant))
    await candidate.executemany(
        """
        INSERT INTO attendance_exceptions
        (id,organization_id,employee_id,code,severity,status,details)
        VALUES ($1,$2,$3,'restore_offline_review','warning','open',
                json_build_object('grant_id',$4::uuid))
    """,
        reviews,
    )
    await candidate.execute(
        """
        UPDATE attendance_offline_grants SET consumed_at=now()
        WHERE consumed_at IS NULL AND NOT (id=ANY($1::uuid[]))
    """,
        [g for g, r in current.items() if r["consumed_at"] is None],
    )
    return len(reviews)
