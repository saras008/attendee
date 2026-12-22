"""allow squad leader and korlap approval levels on attendance approvals

Revision ID: 0029_approval_command_levels
Revises: 0028_employee_service_line
Create Date: 2026-12-11
"""

from alembic import op

revision = "0029_approval_command_levels"
down_revision = "0028_employee_service_line"
branch_labels = None
depends_on = None

OLD_LEVELS = "approval_level IN ('supervisor','office_admin','hr_admin')"
NEW_LEVELS = "approval_level IN ('supervisor','office_admin','hr_admin','squad_leader','korlap')"


def upgrade() -> None:
    op.drop_constraint("ck_attendance_approvals_level", "attendance_approvals", type_="check")
    op.create_check_constraint("ck_attendance_approvals_level", "attendance_approvals", NEW_LEVELS)


def downgrade() -> None:
    op.execute("DELETE FROM attendance_approvals WHERE approval_level IN ('squad_leader','korlap')")
    op.drop_constraint("ck_attendance_approvals_level", "attendance_approvals", type_="check")
    op.create_check_constraint("ck_attendance_approvals_level", "attendance_approvals", OLD_LEVELS)
