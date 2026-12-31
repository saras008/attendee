"""Opt-in Driver service and preserve the service at attendance entry."""
import sqlalchemy as sa
from alembic import op

revision = "0072_driver_service"
down_revision = "0071_site_shifts"


def employee_services(values):
    op.drop_constraint("ck_employees_service_line", "employees", type_="check")
    op.create_check_constraint("ck_employees_service_line", "employees", f"service_line IN ({values})")


def upgrade():
    op.add_column("organizations", sa.Column("driver_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("attendance_records", sa.Column("service_line_at_entry", sa.String(20)))
    employee_services("'security','cleaning','manpower','driver'")
    # Only a matching assignment is evidence of the service for a past record.
    op.execute("""
        UPDATE attendance_records a SET service_line_at_entry = r.service_line
        FROM roster_assignments r WHERE r.id = a.roster_assignment_id
        AND r.organization_id = a.organization_id AND r.employee_id = a.employee_id
        AND r.office_id = a.office_id AND r.service_line IN ('security','cleaning','manpower')
    """)


def downgrade():
    employee_services("'security','cleaning','manpower'")
    op.drop_column("attendance_records", "service_line_at_entry")
    op.drop_column("organizations", "driver_enabled")
