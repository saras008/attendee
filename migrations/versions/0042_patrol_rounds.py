"""Allow scheduled patrol rounds and preserve changes of assignee."""

import sqlalchemy as sa
from alembic import op

revision = "0042_patrol_rounds"
down_revision = "0041_patrol_assignment_progress"
branch_labels = None
depends_on = None


def upgrade():
    table = "patrol_route_assignments"
    op.drop_constraint("uq_patrol_route_assignments_employee_date", table, type_="unique")
    op.alter_column(table, "employee_id", existing_type=sa.UUID(), nullable=True)
    op.add_column(table, sa.Column("shift_id", sa.UUID(), sa.ForeignKey("shifts.id")))
    op.add_column(table, sa.Column("reassignment_history", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.create_check_constraint("ck_patrol_assignment_window", table, "planned_end > planned_start")
    op.execute("""
        UPDATE patrol_route_assignments item
        SET shift_id = cell.shift_id
        FROM employee_daily_shifts cell
        WHERE cell.employee_id = item.employee_id AND cell.organization_id = item.organization_id
          AND cell.work_date = item.duty_date AND item.planned_start IS NOT NULL
    """)


def downgrade():
    table = "patrol_route_assignments"
    # A database with unassigned or multiple rounds must consolidate them before downgrade.
    op.alter_column(table, "employee_id", existing_type=sa.UUID(), nullable=False)
    op.create_unique_constraint("uq_patrol_route_assignments_employee_date", table, ["employee_id", "duty_date"])
    op.drop_constraint("ck_patrol_assignment_window", table, type_="check")
    op.drop_column(table, "reassignment_history")
    op.drop_column(table, "shift_id")
