"""Read-only RLS pilot for a trusted office-directory worker."""
from alembic import op

revision = "0092_office_reader"
down_revision = "0091_photo_backups"
branch_labels = depends_on = None


def upgrade():
    # 0025 already enables RLS on offices. Never grant this role to the owner or the web client.
    op.execute("""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='public.offices'::regclass AND relrowsecurity)
          THEN RAISE EXCEPTION 'offices requires row security'; END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='attendance_office_reader') THEN
            CREATE ROLE attendance_office_reader NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
          ELSIF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='attendance_office_reader'
                        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolinherit)) THEN
            RAISE EXCEPTION 'unexpected office reader privileges';
          END IF;
        END $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA public TO attendance_office_reader")
    op.execute("GRANT SELECT (id, organization_id, name, code) ON public.offices TO attendance_office_reader")
    # Avoid exposing account tables to the reader. Check grants on each statement.
    op.execute("""
        CREATE FUNCTION public.office_reader_allowed(org uuid, site uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
          SELECT EXISTS (
            SELECT 1 FROM public.user_roles g
            JOIN public.roles r ON r.id = g.role_id
            JOIN public.users u ON u.id = g.user_id
            JOIN public.organizations o ON o.id = org
            WHERE u.id = NULLIF(current_setting('attendance.reader_actor', true), '')::uuid
              AND u.is_active AND u.deleted_at IS NULL AND o.status = 'active' AND o.deleted_at IS NULL
              AND g.organization_id = org
              AND ((r.name = 'hr_admin' AND g.office_id IS NULL)
                   OR (r.name = 'office_admin' AND g.office_id = site))
          )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.office_reader_allowed(uuid, uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.office_reader_allowed(uuid, uuid) TO attendance_office_reader")
    op.execute("""
        CREATE POLICY office_reader_scope ON public.offices FOR SELECT TO attendance_office_reader
        USING (organization_id = NULLIF(current_setting('attendance.reader_org', true), '')::uuid
               AND status = 'active' AND deleted_at IS NULL AND public.office_reader_allowed(organization_id, id))
    """)


def downgrade():
    op.execute("DROP POLICY office_reader_scope ON public.offices")
    op.execute("DROP FUNCTION public.office_reader_allowed(uuid, uuid)")
    op.execute("REVOKE SELECT (id, organization_id, name, code) ON public.offices FROM attendance_office_reader")
    op.execute("REVOKE USAGE ON SCHEMA public FROM attendance_office_reader")
    # Membership is cluster-wide. Do not remove a role used in a different database.
