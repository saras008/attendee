"""key patrol route assignments by employee and duty date

Revision ID: 0022_patrol_route_employee
Revises: 0021_patrol_route_skips
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0022_patrol_route_employee"
down_revision = "0021_patrol_route_skips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "patrol_route_assignments",
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=True),
    )
    op.execute(
        """
        UPDATE patrol_route_assignments AS pra
        SET employee_id = ra.employee_id
        FROM roster_assignments AS ra
        WHERE ra.id = pra.roster_assignment_id
        """
    )
    op.alter_column("patrol_route_assignments", "employee_id", nullable=False)
    op.alter_column("patrol_route_assignments", "roster_assignment_id", nullable=True)
    op.create_index("ix_patrol_route_assignments_employee_id", "patrol_route_assignments", ["employee_id"])
    op.create_unique_constraint(
        "uq_patrol_route_assignments_employee_date",
        "patrol_route_assignments",
        ["employee_id", "duty_date"],
    )
    op.drop_constraint(
        "uq_patrol_route_assignments_roster_date",
        "patrol_route_assignments",
        type_="unique",
    )


def downgrade() -> None:
    op.drop_constraint("uq_patrol_route_assignments_employee_date", "patrol_route_assignments", type_="unique")
    op.drop_index("ix_patrol_route_assignments_employee_id", table_name="patrol_route_assignments")
    op.alter_column("patrol_route_assignments", "roster_assignment_id", nullable=False)
    op.drop_column("patrol_route_assignments", "employee_id")
