"""Preserve attendance sync results including retries and rejected items."""

import sqlalchemy as sa
from alembic import op

revision = "0050_attendance_sync_results"
down_revision = "0049_geofence_action"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("attendance_sync_batches", sa.Column("item_results", sa.JSON(), nullable=True))
    op.drop_constraint("ck_attendance_approvals_level", "attendance_approvals", type_="check")
    op.create_check_constraint("ck_attendance_approvals_level", "attendance_approvals",
                               "approval_level IN ('supervisor','office_admin','hr_admin','squad_leader','korlap')")


def downgrade():
    op.drop_constraint("ck_attendance_approvals_level", "attendance_approvals", type_="check")
    op.execute("UPDATE attendance_approvals SET approval_level = 'supervisor' "
               "WHERE approval_level IN ('squad_leader','korlap')")
    op.create_check_constraint("ck_attendance_approvals_level", "attendance_approvals",
                               "approval_level IN ('supervisor','office_admin','hr_admin')")
    op.drop_column("attendance_sync_batches", "item_results")
