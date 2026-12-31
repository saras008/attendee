"""Retire automatic and unscoped reporting access from 0025/0027."""
from alembic import op

revision = "0094_report_grants"
down_revision = "0093_web_session_limits"
branch_labels = depends_on = None

# Freeze the exact baseline so downgrade cannot grant access to later tables.
TABLES = (
    "apk_risk_events",
    "attendance_offline_grants",
    "attendance_policy_versions",
    "audit_logs",
    "biometric_model_catalog",
    "cleaning_area_templates",
    "cleaning_package_members",
    "cleaning_standard_rollouts",
    "cleaning_standard_versions",
    "cleaning_week_pattern_runs",
    "cleaning_week_patterns",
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
    "installation_keys",
    "organizations",
    "patrol_weekly_pattern_revisions",
    "patrol_weekly_patterns",
    "personal_bindings",
    "photo_backups",
    "photo_exports",
    "photo_reviews",
    "policy_notices",
    "refresh_tokens",
    "report_editions",
    "report_files",
    "report_overtime_requests",
    "roles",
    "security_profiles",
    "shift_exception_requests",
    "shift_site_review",
    "storage_profiles",
    "web_browsers",
    "web_challenges",
)
TARGETS = ", ".join("public." + name for name in TABLES)


def upgrade():
    # Refuse drift instead of granting extra rights on rollback.
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (
            SELECT 1 FROM unnest(ARRAY[%s]) AS t(name)
            WHERE NOT EXISTS (
              SELECT 1 FROM pg_class c, LATERAL aclexplode(c.relacl) a
              WHERE c.oid = ('public.' || t.name)::regclass
                AND a.grantee = 'smart_attendance_report'::regrole AND a.privilege_type = 'SELECT'
            )
          ) THEN RAISE EXCEPTION 'Review nonstandard reporting ACLs before migration'; END IF;
          IF NOT EXISTS (
            SELECT 1 FROM pg_default_acl d, LATERAL aclexplode(d.defaclacl) a
            WHERE d.defaclrole = current_user::regrole AND d.defaclnamespace='public'::regnamespace
              AND d.defaclobjtype='r' AND a.grantee='smart_attendance_report'::regrole
              AND a.privilege_type='SELECT'
          ) THEN RAISE EXCEPTION 'Review default reporting ACL before migration'; END IF;
        END $$;
    """ % ", ".join(repr(name) for name in TABLES))
    op.execute(f"REVOKE SELECT ON {TARGETS} FROM smart_attendance_report")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT ON TABLES FROM smart_attendance_report")


def downgrade():
    op.execute(f"GRANT SELECT ON {TARGETS} TO smart_attendance_report")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO smart_attendance_report")
