"""PostgreSQL row-level security for direct, non-owner reporting access.

The API authorizes its requests before querying with a dedicated service
login. The reporting pilot has a separate, restricted policy. A dedicated NOLOGIN/NOBYPASSRLS role is used
by reporting clients that are given a finite database session: they must set
`app.organization_id` and can then only read rows in that tenant.
"""

import sqlalchemy as sa

REPORTING_ROLE = "smart_attendance_report"
POLICY_NAME = "tenant_isolation"


def ensure_reporting_role(connection, role: str = REPORTING_ROLE) -> None:
    connection.execute(
        sa.text(
            f"""
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                CREATE ROLE {role} NOLOGIN NOBYPASSRLS;
              ELSIF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}'
                            AND (rolcanlogin OR rolbypassrls OR rolsuper OR rolcreaterole)) THEN
                RAISE EXCEPTION 'Unsafe reporting role';
              END IF;
            END $$;
            """
        )
    )
    if connection.scalar(sa.text("SELECT current_user = 'attendance_migration'")):
        # The migration login cannot create roles or grant rights on PostGIS.
        tables = connection.scalars(sa.text(
            "SELECT quote_ident(relname) FROM pg_class WHERE relkind='r' "
            "AND relnamespace='public'::regnamespace AND relowner=current_user::regrole"
        ))
        targets = ", ".join(f"public.{name}" for name in tables)
        connection.execute(sa.text(f"GRANT SELECT ON {targets} TO {role}"))
    else:
        connection.execute(sa.text(f"GRANT USAGE ON SCHEMA public TO {role}"))
        connection.execute(sa.text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}"))
    connection.execute(
        sa.text(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {role}"
        )
    )


def tenant_tables(connection) -> list[str]:
    inspector = sa.inspect(connection)
    return [
        name
        for name in inspector.get_table_names()
        if any(column["name"] == "organization_id" for column in inspector.get_columns(name))
    ]


def apply_rls(connection, role: str = REPORTING_ROLE) -> int:
    ensure_reporting_role(connection, role)
    tables = tenant_tables(connection)
    for table in tables:
        connection.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        connection.execute(
            sa.text(f'DROP POLICY IF EXISTS {POLICY_NAME} ON "{table}"')
        )
        connection.execute(
            sa.text(
                f"""
                CREATE POLICY {POLICY_NAME} ON "{table}"
                FOR ALL TO {role}
                USING (
                  organization_id =
                  NULLIF(current_setting('app.organization_id', true), '')::uuid
                )
                WITH CHECK (
                  organization_id =
                  NULLIF(current_setting('app.organization_id', true), '')::uuid
                )
                """
            )
        )
    return len(tables)


def disable_rls(connection, role: str = REPORTING_ROLE) -> None:
    for table in tenant_tables(connection):
        connection.execute(
            sa.text(f'DROP POLICY IF EXISTS {POLICY_NAME} ON "{table}"')
        )
        connection.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
