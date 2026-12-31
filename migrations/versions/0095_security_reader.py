"""Separate scoped security metadata from general reporting."""
from alembic import op

revision = "0095_security_reader"
down_revision = "0094_report_grants"
branch_labels = depends_on = None

COLUMNS = {
    "web_browsers": "id, organization_id, last_login, trusted_until",
    "device_notices": "id, organization_id, created_at, delivered_at",
    "audit_logs": "id, organization_id, action, created_at",
}


def upgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_class WHERE oid IN ('public.web_browsers'::regclass,
                     'public.device_notices'::regclass) AND relrowsecurity)
             OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.audit_logs'::regclass)
          THEN RAISE EXCEPTION 'Unexpected security table policies'; END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='attendance_security_reader') THEN
            CREATE ROLE attendance_security_reader NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
          ELSIF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='attendance_security_reader'
                        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit)) THEN
            RAISE EXCEPTION 'Unexpected security reader privileges';
          END IF;
        END $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA public TO attendance_security_reader")
    op.execute("""
        CREATE FUNCTION public.security_reader_allowed(org uuid, subject uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
          SELECT EXISTS (
            SELECT 1 FROM public.users u
            JOIN public.user_roles g ON g.user_id=u.id AND g.organization_id=u.organization_id
            JOIN public.roles r ON r.id=g.role_id
            JOIN public.organizations o ON o.id=u.organization_id
            WHERE u.id=NULLIF(current_setting('attendance.reader_actor', true), '')::uuid
              AND o.id=org AND o.status='active' AND o.deleted_at IS NULL
              AND u.is_active AND u.deleted_at IS NULL
              AND ((r.name='hr_admin' AND g.office_id IS NULL)
                OR (u.id=subject AND r.name IN ('supervisor','office_admin','hr_admin')))
          )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.security_reader_allowed(uuid, uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.security_reader_allowed(uuid, uuid) TO attendance_security_reader")
    for table, columns in COLUMNS.items():
        if table != "audit_logs":
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        subject = "actor_id" if table == "audit_logs" else "user_id"
        actions = ("AND action IN ('web.proof_rejected','device.invalid_signature','web.logout_all',"
                   "'security.mfa_reset','web.recovery')" if table == "audit_logs" else "")
        op.execute(f"GRANT SELECT ({columns}) ON public.{table} TO attendance_security_reader")
        op.execute(f"""
            CREATE POLICY security_metadata ON public.{table} FOR SELECT TO attendance_security_reader
            USING (organization_id=NULLIF(current_setting('attendance.reader_org', true), '')::uuid
                   AND public.security_reader_allowed(organization_id, {subject}) {actions})
        """)


def downgrade():
    for table, columns in COLUMNS.items():
        op.execute(f"DROP POLICY security_metadata ON public.{table}")
        op.execute(f"REVOKE SELECT ({columns}) ON public.{table} FROM attendance_security_reader")
        if table != "audit_logs":
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION public.security_reader_allowed(uuid, uuid)")
    op.execute("REVOKE USAGE ON SCHEMA public FROM attendance_security_reader")
