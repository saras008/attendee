"""Organization, office, department, position and employee management.

Revision ID: 0002_organization_employee
Revises: 0001_initial
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_organization_employee"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


UUID = postgresql.UUID(as_uuid=True)


def _add_upload_columns(table: str) -> None:
    op.add_column(table, sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.add_column(
        table,
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.add_column(table, sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def upgrade():
    # ---------------------------------------------------------------- organizations
    op.add_column("organizations", sa.Column("code", sa.String(50), nullable=True))
    op.add_column("organizations", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("organizations", sa.Column("email", sa.String(255), nullable=True))
    op.add_column("organizations", sa.Column("phone", sa.String(50), nullable=True))
    op.add_column("organizations", sa.Column("address", sa.Text(), nullable=True))
    op.add_column(
        "organizations",
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
    )
    op.add_column(
        "organizations",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.add_column("organizations", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE organizations o
        SET code = 'ORG-' || lpad(s.rn::text, 4, '0')
        FROM (
            SELECT id, row_number() OVER (ORDER BY id) AS rn FROM organizations
        ) s
        WHERE o.id = s.id AND o.code IS NULL
        """
    )
    op.alter_column("organizations", "code", nullable=False)
    op.create_unique_constraint("uq_organizations_code", "organizations", ["code"])
    op.create_check_constraint(
        "ck_organizations_status", "organizations", "status IN ('active','inactive')"
    )

    # ---------------------------------------------------------------------- offices
    op.alter_column("offices", "radius_meters", new_column_name="geofence_radius")
    op.add_column("offices", sa.Column("code", sa.String(50), nullable=True))
    op.add_column("offices", sa.Column("address", sa.Text(), nullable=True))
    op.add_column(
        "offices",
        sa.Column("timezone", sa.String(60), nullable=False, server_default="Asia/Jakarta"),
    )
    op.add_column(
        "offices", sa.Column("status", sa.String(20), nullable=False, server_default="active")
    )
    _add_upload_columns("offices")
    op.execute(
        """
        UPDATE offices o
        SET code = 'OFF-' || lpad(s.rn::text, 4, '0')
        FROM (
            SELECT id, row_number() OVER (PARTITION BY organization_id ORDER BY id) AS rn
            FROM offices
        ) s
        WHERE o.id = s.id AND o.code IS NULL
        """
    )
    op.alter_column("offices", "code", nullable=False)
    op.create_unique_constraint("uq_offices_org_code", "offices", ["organization_id", "code"])
    op.create_unique_constraint("uq_offices_org_id", "offices", ["organization_id", "id"])
    op.create_check_constraint("ck_offices_status", "offices", "status IN ('active','inactive')")
    op.execute(
        """
        ALTER TABLE offices
        ADD COLUMN location geography(Point,4326)
        GENERATED ALWAYS AS (
            ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
        ) STORED
        """
    )
    op.execute("CREATE INDEX ix_offices_location_gist ON offices USING GIST (location)")

    # ------------------------------------------------------------------ departments
    op.create_table(
        "departments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "code", name="uq_departments_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_departments_org_id"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_departments_status"),
    )
    op.create_index("ix_departments_organization_id", "departments", ["organization_id"])

    # -------------------------------------------------------------------- positions
    op.create_table(
        "positions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "code", name="uq_positions_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_positions_org_id"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_positions_status"),
    )
    op.create_index("ix_positions_organization_id", "positions", ["organization_id"])

    # ------------------------------------------------------------------------ users
    op.add_column(
        "users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column(
        "users", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now())
    )
    op.create_unique_constraint("uq_users_org_id", "users", ["organization_id", "id"])

    # -------------------------------------------------------------------- employees
    op.add_column("employees", sa.Column("email", sa.String(255), nullable=True))
    op.add_column("employees", sa.Column("phone", sa.String(50), nullable=True))
    op.add_column("employees", sa.Column("gender", sa.String(20), nullable=True))
    op.add_column("employees", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.add_column("employees", sa.Column("hire_date", sa.Date(), nullable=True))
    op.add_column(
        "employees",
        sa.Column("employment_type", sa.String(30), nullable=False, server_default="full_time"),
    )
    op.add_column(
        "employees",
        sa.Column("employment_status", sa.String(30), nullable=False, server_default="active"),
    )
    op.add_column("employees", sa.Column("department_id", UUID, nullable=True))
    op.add_column("employees", sa.Column("position_id", UUID, nullable=True))
    op.add_column("employees", sa.Column("manager_id", UUID, nullable=True))
    op.add_column("employees", sa.Column("user_id", UUID, nullable=True))
    _add_upload_columns("employees")
    op.create_unique_constraint("uq_employees_org_id", "employees", ["organization_id", "id"])
    op.create_unique_constraint("uq_employees_org_email", "employees", ["organization_id", "email"])
    op.create_foreign_key(
        "fk_employees_department", "employees", "departments",
        ["organization_id", "department_id"], ["organization_id", "id"],
    )
    op.create_foreign_key(
        "fk_employees_position", "employees", "positions",
        ["organization_id", "position_id"], ["organization_id", "id"],
    )
    op.create_foreign_key(
        "fk_employees_manager", "employees", "employees",
        ["organization_id", "manager_id"], ["organization_id", "id"],
    )
    op.create_foreign_key(
        "fk_employees_user", "employees", "users",
        ["organization_id", "user_id"], ["organization_id", "id"],
    )
    op.create_check_constraint(
        "ck_employees_employment_status", "employees",
        "employment_status IN ('active','on_leave','terminated')",
    )
    op.create_check_constraint(
        "ck_employees_status", "employees", "status IN ('active','inactive')"
    )

    # ------------------------------------------------------------------ user roles
    op.add_column(
        "user_roles",
        sa.Column("id", UUID, nullable=True, server_default=sa.text("gen_random_uuid()")),
    )
    op.execute("UPDATE user_roles SET id = gen_random_uuid() WHERE id IS NULL")
    op.alter_column("user_roles", "id", nullable=False)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'user_roles'::regclass AND conname = 'pk_user_roles'
            ) THEN
                ALTER TABLE user_roles DROP CONSTRAINT pk_user_roles;
            ELSIF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'user_roles'::regclass AND conname = 'user_roles_pkey'
            ) THEN
                ALTER TABLE user_roles DROP CONSTRAINT user_roles_pkey;
            END IF;
        END $$;
        """
    )
    op.create_primary_key("pk_user_roles", "user_roles", ["id"])
    op.add_column("user_roles", sa.Column("organization_id", UUID, nullable=True))
    op.add_column("user_roles", sa.Column("office_id", UUID, nullable=True))
    op.add_column(
        "user_roles", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now())
    )
    op.create_foreign_key(
        "fk_user_roles_organization", "user_roles", "organizations", ["organization_id"], ["id"]
    )
    op.create_foreign_key("fk_user_roles_office", "user_roles", "offices", ["office_id"], ["id"])
    op.create_unique_constraint(
        "uq_user_role_scope", "user_roles", ["user_id", "role_id", "organization_id", "office_id"]
    )
    op.create_index("ix_user_roles_organization_id", "user_roles", ["organization_id"])
    op.create_index("ix_user_roles_office_id", "user_roles", ["office_id"])

    # ------------------------------------------------------------- employee offices
    op.add_column("employee_offices", sa.Column("organization_id", UUID, nullable=True))
    op.execute(
        """
        UPDATE employee_offices eo
        SET organization_id = e.organization_id
        FROM employees e
        WHERE eo.employee_id = e.id AND eo.organization_id IS NULL
        """
    )
    op.alter_column("employee_offices", "organization_id", nullable=False)
    op.add_column(
        "employee_offices",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_foreign_key(
        "fk_employee_offices_employee", "employee_offices", "employees",
        ["organization_id", "employee_id"], ["organization_id", "id"],
    )
    op.create_foreign_key(
        "fk_employee_offices_office", "employee_offices", "offices",
        ["organization_id", "office_id"], ["organization_id", "id"],
    )
    op.create_index("ix_employee_offices_organization_id", "employee_offices", ["organization_id"])

    # --------------------------------------------------------------- refresh tokens
    op.add_column("refresh_tokens", sa.Column("family_id", UUID, nullable=True))
    op.execute("UPDATE refresh_tokens SET family_id = id WHERE family_id IS NULL")
    op.alter_column("refresh_tokens", "family_id", nullable=False)
    op.add_column(
        "refresh_tokens", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now())
    )
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    # ------------------------------------------------------------------- audit logs
    op.add_column("audit_logs", sa.Column("before_data", sa.JSON(), nullable=True))
    op.add_column("audit_logs", sa.Column("after_data", sa.JSON(), nullable=True))
    op.add_column("audit_logs", sa.Column("ip_address", sa.String(45), nullable=True))

    # -------------------------------------------------------------- attendance index
    op.create_index(
        "ix_attendance_records_org_occurred", "attendance_records", ["organization_id", "occurred_at"]
    )


def downgrade():
    op.drop_index("ix_attendance_records_org_occurred", table_name="attendance_records")
    op.drop_column("audit_logs", "ip_address")
    op.drop_column("audit_logs", "after_data")
    op.drop_column("audit_logs", "before_data")

    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "created_at")
    op.drop_column("refresh_tokens", "family_id")

    op.drop_index("ix_employee_offices_organization_id", table_name="employee_offices")
    op.drop_constraint("fk_employee_offices_office", "employee_offices", type_="foreignkey")
    op.drop_constraint("fk_employee_offices_employee", "employee_offices", type_="foreignkey")
    op.drop_column("employee_offices", "created_at")
    op.drop_column("employee_offices", "organization_id")

    op.drop_index("ix_user_roles_office_id", table_name="user_roles")
    op.drop_index("ix_user_roles_organization_id", table_name="user_roles")
    op.drop_constraint("uq_user_role_scope", "user_roles", type_="unique")
    op.drop_constraint("fk_user_roles_office", "user_roles", type_="foreignkey")
    op.drop_constraint("fk_user_roles_organization", "user_roles", type_="foreignkey")
    op.drop_column("user_roles", "created_at")
    op.drop_column("user_roles", "office_id")
    op.drop_column("user_roles", "organization_id")
    op.drop_constraint("pk_user_roles", "user_roles", type_="primary")
    op.create_primary_key("pk_user_roles", "user_roles", ["user_id", "role_id"])
    op.drop_column("user_roles", "id")

    op.drop_constraint("ck_employees_status", "employees", type_="check")
    op.drop_constraint("ck_employees_employment_status", "employees", type_="check")
    op.drop_constraint("fk_employees_user", "employees", type_="foreignkey")
    op.drop_constraint("fk_employees_manager", "employees", type_="foreignkey")
    op.drop_constraint("fk_employees_position", "employees", type_="foreignkey")
    op.drop_constraint("fk_employees_department", "employees", type_="foreignkey")
    op.drop_constraint("uq_employees_org_email", "employees", type_="unique")
    op.drop_constraint("uq_employees_org_id", "employees", type_="unique")
    for column in (
        "deleted_at", "updated_at", "created_at", "user_id", "manager_id", "position_id",
        "department_id", "employment_status", "employment_type", "hire_date",
        "date_of_birth", "gender", "phone", "email",
    ):
        op.drop_column("employees", column)

    op.drop_constraint("uq_users_org_id", "users", type_="unique")
    op.drop_column("users", "updated_at")
    op.drop_column("users", "token_version")

    op.drop_index("ix_positions_organization_id", table_name="positions")
    op.drop_table("positions")
    op.drop_index("ix_departments_organization_id", table_name="departments")
    op.drop_table("departments")

    op.drop_index("ix_offices_location_gist", table_name="offices")
    op.execute("ALTER TABLE offices DROP COLUMN location")
    op.drop_constraint("ck_offices_status", "offices", type_="check")
    op.drop_constraint("uq_offices_org_id", "offices", type_="unique")
    op.drop_constraint("uq_offices_org_code", "offices", type_="unique")
    for column in ("deleted_at", "updated_at", "created_at", "status", "timezone", "address", "code"):
        op.drop_column("offices", column)
    op.alter_column("offices", "geofence_radius", new_column_name="radius_meters")

    op.drop_constraint("ck_organizations_status", "organizations", type_="check")
    op.drop_constraint("uq_organizations_code", "organizations", type_="unique")
    for column in ("deleted_at", "updated_at", "status", "address", "phone", "email", "description", "code"):
        op.drop_column("organizations", column)
