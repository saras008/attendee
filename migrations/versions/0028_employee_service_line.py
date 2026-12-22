"""add service line to employees for multi-service clients

Revision ID: 0028_employee_service_line
Revises: 0027_visitor_logs
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa

revision = "0028_employee_service_line"
down_revision = "0027_visitor_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "employees",
        sa.Column("service_line", sa.String(20), nullable=False, server_default="security"),
    )
    # Existing employees inherit the service type recorded on their organization,
    # falling back to security when the organization has no explicit service type.
    op.execute(
        """
        UPDATE employees e
        SET service_line = COALESCE(o.service_type, 'security')
        FROM organizations o
        WHERE o.id = e.organization_id
          AND COALESCE(o.service_type, 'security') IN ('security', 'cleaning', 'manpower')
        """
    )
    op.create_index("ix_employees_service_line", "employees", ["service_line"], if_not_exists=True)
    op.create_check_constraint(
        "ck_employees_service_line",
        "employees",
        "service_line IN ('security','cleaning','manpower')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_employees_service_line", "employees", type_="check")
    op.drop_index("ix_employees_service_line", table_name="employees", if_exists=True)
    op.drop_column("employees", "service_line")
