"""Store weekly draft changes independently of the published shift matrix."""

import sqlalchemy as sa
from alembic import op

revision = "0037_shift_matrix_draft"
down_revision = "0036_leave_supervisor_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "offices",
        sa.Column("weekly_scheduled_minutes_limit", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_offices_weekly_shift_limit", "offices", "weekly_scheduled_minutes_limit BETWEEN 0 AND 10080"
    )
    op.add_column(
        "shift_schedule_weeks",
        sa.Column("draft_cells", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade() -> None:
    op.drop_column("shift_schedule_weeks", "draft_cells")
    op.drop_constraint("ck_offices_weekly_shift_limit", "offices", type_="check")
    op.drop_column("offices", "weekly_scheduled_minutes_limit")
