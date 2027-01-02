"""One-shot PostgreSQL role provisioning. Run as the isolated cluster administrator.

No app configuration import: this task only receives the admin DSN and the six
role credentials. The post-migration and restore steps need no role passwords.
"""

import argparse
import asyncio
import os
import re

import asyncpg
from sqlalchemy.engine import make_url

MIGRATION = "attendance_migration"
API = "attendance_api"
WORKER = "attendance_worker"
MONITOR = "attendance_monitor"
BACKUP = "attendance_backup"
REPLICA = "attendance_replica"
LOGINS = (MIGRATION, API, WORKER, MONITOR, BACKUP, REPLICA)
READERS = ("attendance_office_reader", "attendance_security_reader", "smart_attendance_report")
MARKER = "smart-attendance managed login v1"

# Frozen application inventory. A new table requires an explicit access review.
TABLES = frozenset(
    [
        "access_reports",
        "announcement_receipts",
        "announcements",
        "apk_risk_events",
        "attendance_approvals",
        "attendance_audit_logs",
        "attendance_breaks",
        "attendance_clarifications",
        "attendance_correction_requests",
        "attendance_emergency_policies",
        "attendance_events",
        "attendance_evidence_artifacts",
        "attendance_exceptions",
        "attendance_offline_grants",
        "attendance_policies",
        "attendance_policy_versions",
        "attendance_records",
        "attendance_sessions",
        "attendance_sync_batches",
        "audit_logs",
        "billing_runs",
        "biometric_audit_logs",
        "biometric_model_catalog",
        "biometric_profiles",
        "biometric_templates",
        "biometric_verification_attempts",
        "biometric_verification_sessions",
        "bko_assignments",
        "bko_requests",
        "checkout_overrides",
        "cleaning_activities",
        "cleaning_area_assignments",
        "cleaning_area_templates",
        "cleaning_areas",
        "cleaning_package_members",
        "cleaning_standard_rollouts",
        "cleaning_standard_versions",
        "cleaning_week_pattern_runs",
        "cleaning_week_patterns",
        "client_companies",
        "client_company_users",
        "client_service_contracts",
        "command_notifications",
        "company_holidays",
        "critical_approvals",
        "dashboard_settings",
        "departments",
        "device_challenges",
        "device_notices",
        "device_replacements",
        "driver_alerts",
        "driver_corrections",
        "driver_document_archive",
        "driver_duties",
        "driver_files",
        "driver_licenses",
        "driver_orders",
        "driver_permits",
        "driver_placements",
        "driver_transfers",
        "driver_trips",
        "driver_vehicles",
        "employee_daily_shifts",
        "employee_offices",
        "employee_qualifications",
        "employee_schedule_assignments",
        "employee_shift_assignments",
        "employees",
        "employment_exits",
        "employment_history",
        "face_enrollment_attempts",
        "face_enrollment_sessions",
        "guard_checkpoints",
        "installation_keys",
        "leave_absences",
        "leave_requests",
        "mobile_push",
        "mobile_revisions",
        "offices",
        "operations_case_policies",
        "operations_cases",
        "operations_channels",
        "operations_deliveries",
        "organizations",
        "patrol_route_assignments",
        "patrol_route_checkpoints",
        "patrol_route_skips",
        "patrol_routes",
        "patrol_scans",
        "patrol_weekly_pattern_revisions",
        "patrol_weekly_patterns",
        "personal_bindings",
        "photo_backups",
        "photo_exports",
        "photo_reviews",
        "placement_changes",
        "policy_notices",
        "positions",
        "privacy_cases",
        "qualification_rules",
        "refresh_tokens",
        "report_editions",
        "report_files",
        "report_overtime_requests",
        "roles",
        "roster_assignments",
        "roster_handovers",
        "roster_posts",
        "security_profiles",
        "shift_digests",
        "shift_exception_requests",
        "shift_responses",
        "shift_rotation_assignments",
        "shift_rotation_items",
        "shift_rotations",
        "shift_schedule_weeks",
        "shift_site_review",
        "shift_swaps",
        "shifts",
        "site_delegations",
        "sos_events",
        "storage_profiles",
        "support_events",
        "support_tickets",
        "user_devices",
        "user_roles",
        "user_saved_views",
        "users",
        "visitor_logs",
        "web_browsers",
        "web_challenges",
        "work_schedule_days",
        "work_schedules",
        "security_journal",
        "service_complaints",
        "cleaning_supplies",
        "cleaning_supply_events",
        "contract_renewals",
        "portal_pic_requests",
        "contract_terms",
        "report_periods",
        "site_evaluations",
        "work_outputs",
    ]
)
APPEND = {"audit_logs", "attendance_audit_logs", "biometric_audit_logs"}
# The existing worker pool includes media expiry, personnel reports, notifications,
# driver placements and cleanup. No change of credentials, grants or MFA factors.
WORKER_INSERT = {
    "driver_files",
    "security_journal", "command_notifications",
    "audit_logs", "policy_notices", "driver_alerts", "operations_deliveries", "shift_digests",
}
WORKER_UPDATE = frozenset(
    [
        "operations_cases",
        "operations_deliveries",
        "policy_notices",
        "device_notices",
        "personal_bindings",
        "mobile_push",
        "report_files",
        "photo_backups",
        "photo_exports",
        "attendance_records",
        "attendance_events",
        "attendance_evidence_artifacts",
        "biometric_profiles",
        "biometric_verification_attempts",
        "face_enrollment_attempts",
        "patrol_scans",
        "cleaning_activities",
        "driver_files",
        "driver_document_archive",
        "driver_orders",
        "driver_trips",
        "driver_corrections",
        "driver_placements",
        "driver_transfers",
        "employees",
        "driver_permits",
        "driver_alerts",
    ]
)
WORKER_DELETE = APPEND | {
    "mobile_push",
    "photo_backups",
    "photo_exports",
    "attendance_evidence_artifacts",
    "biometric_templates",
}
WORKER_EXCLUDE = frozenset(
    [
        "portal_pic_requests", "contract_terms", "report_periods",
        "work_outputs", "site_evaluations", "cleaning_supplies", "cleaning_supply_events", "service_complaints",
        "critical_approvals",
        "web_challenges",
        "web_browsers",
        "device_challenges",
        "device_replacements",
        "installation_keys",
        "user_saved_views",
        "attendance_sessions",
        "attendance_offline_grants",
        "biometric_verification_sessions",
        "face_enrollment_sessions",
        "attendance_clarifications",
    ]
)


def passwords():
    result = {role: os.environ[f"{role.upper()}_PASSWORD"] for role in LOGINS}
    if len(set(result.values())) != len(result) or not all(
        re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", value) for value in result.values()
    ):
        raise ValueError("Each database role requires a unique URL-safe secret")
    return result


async def provision_login(db, role, password):
    existing = await db.fetchrow(
        """SELECT shobj_description(oid,'pg_authid') AS marker,
        EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid) AS linked
        FROM pg_roles r WHERE rolname=$1""",
        role,
    )
    if existing and (existing["marker"] != MARKER or existing["linked"]):
        raise ValueError("Unmanaged login or unexpected role inheritance")
    if not existing:
        await db.execute(f"CREATE ROLE {role} NOLOGIN")
        await db.execute(f"COMMENT ON ROLE {role} IS '{MARKER}'")
    replication = "REPLICATION" if role == REPLICA else "NOREPLICATION"
    await db.execute(f"""ALTER ROLE {role} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB
        NOCREATEROLE NOBYPASSRLS {replication}""")
    # Keep cleartext secrets out of SQL text and exceptions.
    await db.execute("SELECT set_config('attendance.new_secret', $1, true)", password)
    await db.execute(f"""DO $$ BEGIN
        EXECUTE format('ALTER ROLE {role} PASSWORD %L',
            current_setting('attendance.new_secret'));
    END $$""")


async def ensure_logins(db):
    valid = await db.fetchval(
        """SELECT count(*) FROM pg_roles r
        WHERE rolname=ANY($1::text[]) AND rolcanlogin AND NOT rolsuper AND NOT rolinherit
        AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolbypassrls
        AND rolreplication = (rolname='attendance_replica')
        AND shobj_description(oid,'pg_authid')=$2
        AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
        AND NOT EXISTS (SELECT 1 FROM pg_database WHERE datdba=r.oid)""",
        LOGINS,
        MARKER,
    )
    if valid != len(LOGINS):
        raise ValueError("Role prerequisites failed")


async def own_tables(db):
    # Do not use REASSIGN OWNED: the administrator also owns PostGIS and cluster objects.
    rows = await db.fetch("""SELECT relname, relrowsecurity, pg_get_userbyid(relowner) AS owner
        FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','p')
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
             AND d.objid=pg_class.oid AND d.deptype='e')""")
    current = await db.fetchval("SELECT current_user")
    for row in rows:
        name = row["relname"]
        if name not in TABLES and name != "alembic_version":
            raise ValueError("Unexpected public table requires manual grant review")
        if row["owner"] != MIGRATION:
            if row["owner"] != current:
                raise ValueError("Unexpected table owner")
            await db.execute(f"ALTER TABLE public.{name} OWNER TO {MIGRATION}")
    for function in (
        "office_reader_allowed(uuid,uuid)",
        "security_reader_allowed(uuid,uuid)",
        "lock_shift_owner()",
    ):
        if await db.fetchval("SELECT to_regprocedure($1) IS NOT NULL", "public." + function):
            await db.execute(f"ALTER FUNCTION public.{function} OWNER TO {MIGRATION}")
    return {row["relname"]: row["relrowsecurity"] for row in rows}


async def base_permissions(db):
    name = await db.fetchval("SELECT quote_ident(current_database())")
    await db.execute(f"""REVOKE CREATE,TEMPORARY ON DATABASE {name} FROM PUBLIC;
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        GRANT CREATE,USAGE ON SCHEMA public TO {MIGRATION};
        GRANT TEMPORARY ON DATABASE {name} TO {MIGRATION};
        GRANT CONNECT ON DATABASE {name} TO {MIGRATION},{API},{WORKER},{MONITOR},{BACKUP};
        GRANT USAGE ON SCHEMA public TO {API},{WORKER},{MONITOR},{BACKUP}""")
    for role in READERS:
        exists = await db.fetchval("SELECT EXISTS(SELECT FROM pg_roles WHERE rolname=$1)", role)
        if not exists:
            await db.execute(f"CREATE ROLE {role} NOLOGIN NOINHERIT NOBYPASSRLS")
        if await db.fetchval(
            """SELECT rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole
                                FROM pg_roles WHERE rolname=$1""",
            role,
        ):
            raise ValueError("Unsafe reader role")
        await db.execute(f"GRANT USAGE ON SCHEMA public TO {role}")


async def prepare(db):
    secrets = passwords()
    if make_url(os.environ["DATABASE_URL"]).password in secrets.values():
        raise ValueError("Administrator credentials cannot be shared")
    await db.execute("""SET LOCAL password_encryption='scram-sha-256';
        SET LOCAL log_parameter_max_length=0; SET LOCAL log_parameter_max_length_on_error=0""")
    for role, password in secrets.items():
        await provision_login(db, role, password)
    await ensure_logins(db)
    await db.execute(
        "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS btree_gist"
    )
    await base_permissions(db)
    await own_tables(db)


async def replication_checks(db):
    # A boolean instead of pg_read_all_stats, which discloses other sessions.
    await db.execute("""
        CREATE SCHEMA IF NOT EXISTS attendance_control;
        REVOKE ALL ON SCHEMA attendance_control FROM PUBLIC;
        GRANT USAGE ON SCHEMA attendance_control TO attendance_api, attendance_backup;
        CREATE OR REPLACE FUNCTION attendance_control.replayed(slot text, target pg_lsn)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
          SELECT count(*)=1 AND bool_and(r.state='streaming' AND r.flush_lsn>=target
             AND r.replay_lsn>=target AND r.usename='attendance_replica' AND tls.ssl
             AND EXISTS(SELECT 1 FROM pg_replication_slots s WHERE s.active_pid=r.pid
                     AND s.slot_type='physical' AND s.slot_name=slot))
          FROM pg_stat_replication r JOIN pg_stat_ssl tls ON tls.pid=r.pid
          WHERE r.application_name=slot
        $$;
        CREATE OR REPLACE FUNCTION attendance_control.receiving(slot text)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
          SELECT pg_is_in_recovery() AND EXISTS (
              SELECT 1 FROM pg_stat_wal_receiver WHERE status='streaming' AND slot_name=slot)
        $$;
        REVOKE ALL ON FUNCTION attendance_control.replayed(text,pg_lsn) FROM PUBLIC;
        REVOKE ALL ON FUNCTION attendance_control.receiving(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION attendance_control.replayed(text,pg_lsn) TO attendance_api;
        GRANT EXECUTE ON FUNCTION attendance_control.receiving(text) TO attendance_backup;
    """)


def permissions(name):
    api = ["SELECT"]
    if name not in {"roles", "shift_digests"}:
        api.append("INSERT")
        if name not in APPEND | {"site_evaluations", "security_journal", "cleaning_supply_events"}:
            api.append("UPDATE")
            if name not in {
                "operations_case_policies", "operations_cases", "operations_channels", "operations_deliveries",
                "cleaning_supplies", "service_complaints", "work_outputs",
                "contract_renewals", "portal_pic_requests", "contract_terms", "report_periods",
            }:
                api.append("DELETE")
    yield API, api
    if name not in WORKER_EXCLUDE:
        worker = ["SELECT"]
        for privilege, allowed in (
            ("INSERT", WORKER_INSERT),
            ("UPDATE", WORKER_UPDATE),
            ("DELETE", WORKER_DELETE),
        ):
            if name in allowed:
                worker.append(privilege)
        yield WORKER, worker
    if name in ("policy_notices", "storage_profiles"):
        yield MONITOR, ["SELECT"]
    yield BACKUP, ["SELECT"]


async def grant(db):
    await ensure_logins(db)
    await base_permissions(db)
    tables = await own_tables(db)
    if set(tables) != TABLES | {"alembic_version"}:
        raise ValueError("Schema incomplete, apply migrations first")
    await db.execute(f"""REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {API},{WORKER},{BACKUP},{MONITOR};
        GRANT SELECT ON public.alembic_version, public.spatial_ref_sys TO {BACKUP};
        GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {BACKUP}""")
    # pg_dump includes extension configuration rows even with --no-owner/--no-acl.
    # Only grant the configuration relations registered by the PostGIS packages.
    for row in await db.fetch("""
        SELECT quote_ident(n.nspname) AS schema_name,
               format('%I.%I', n.nspname, c.relname) AS relation
        FROM pg_extension e
        JOIN pg_class c ON c.oid = ANY(e.extconfig)
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE e.extname IN ('postgis', 'postgis_tiger_geocoder', 'postgis_topology')
    """):
        await db.execute(f"GRANT USAGE ON SCHEMA {row['schema_name']} TO attendance_backup")
        await db.execute(f"GRANT SELECT ON {row['relation']} TO attendance_backup")
    for name in sorted(TABLES):
        statements = []
        for role, rights in permissions(name):
            statements.append(f"GRANT {','.join(rights)} ON public.{name} TO {role}")
            if not tables[name] or (name == "attendance_clarifications" and role == API):
                continue
            # Legacy RLS covers read-only reporting clients, not application tenant authorization.
            # Policies are per service login, never PUBLIC or inherited by the reporting roles.
            mode = "SELECT" if len(rights) == 1 else "ALL"
            policy = "service_" + role
            statements.extend(
                (
                    f"DROP POLICY IF EXISTS {policy} ON public.{name}",
                    (
                        f"CREATE POLICY {policy} ON public.{name} FOR {mode} TO {role} "
                        f"USING (session_user = '{role}')"
                    ),
                )
            )
        await db.execute(";".join(statements))
    # Rebuild restricted reader ACLs lost by pg_restore --no-acl.
    await db.execute("""
        REVOKE ALL ON FUNCTION public.office_reader_allowed(uuid,uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION public.security_reader_allowed(uuid,uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION public.office_reader_allowed(uuid,uuid) TO attendance_office_reader;
        GRANT EXECUTE ON FUNCTION public.security_reader_allowed(uuid,uuid) TO attendance_security_reader;
        GRANT SELECT(id, organization_id, name, code) ON public.offices TO attendance_office_reader;
        GRANT SELECT(id, organization_id, last_login, trusted_until) ON public.web_browsers TO attendance_security_reader;
        GRANT SELECT(id, organization_id, created_at, delivered_at) ON public.device_notices TO attendance_security_reader;
        GRANT SELECT(id, organization_id, action, created_at) ON public.audit_logs TO attendance_security_reader;
    """)
    await replication_checks(db)


async def ensure_replica_slot(db, slot):
    if not re.fullmatch(r"(?!pg_)[a-z0-9_]{1,63}", slot):
        raise ValueError("Invalid cluster replica slot")
    await db.execute(
        """SELECT pg_create_physical_replication_slot($1::name, true)
           WHERE NOT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name=$1::name)""",
        slot,
    )
    if not await db.fetchval(
        """SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name=$1::name
           AND slot_type='physical' AND NOT temporary AND wal_status IN ('reserved','extended'))""",
        slot,
    ):
        raise ValueError("Cluster replica slot unavailable, inspect WAL retention")


async def main(action):
    url = make_url(os.environ["DATABASE_URL"])
    db = await asyncpg.connect(
        host=url.host,
        port=url.port,
        database=url.database,
        user=url.username,
        password=url.password,
    )
    try:
        async with db.transaction():
            await db.execute("SET LOCAL lock_timeout='15s'")
            await (prepare if action == "prepare" else grant)(db)
        # Slot creation is not transactional. Only reserve WAL after grants commit.
        if action == "grant" and "CLUSTER_REPLICA_SLOT" in os.environ:
            await ensure_replica_slot(db, os.environ["CLUSTER_REPLICA_SLOT"])
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "grant"])
    try:
        asyncio.run(main(parser.parse_args().action))
    except Exception as exc:  # noqa: BLE001 - database errors may include privileged parameters
        raise SystemExit(f"Database role setup failed ({type(exc).__name__})") from None
