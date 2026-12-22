"""Store scheduling policies and HR decisions for shift exceptions."""

import sqlalchemy as sa
from alembic import op

revision = "0038_team_shift_workflow"
down_revision = "0037_shift_matrix_draft"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("offices", sa.Column("scheduling_policy", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("roster_assignments", sa.Column("previous_employee_id", sa.UUID()))
    op.create_table(
        "shift_exception_requests",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("week_id", sa.UUID(), sa.ForeignKey("shift_schedule_weeks.id"), nullable=False),
        sa.Column("requested_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.UUID(), sa.ForeignKey("users.id")),
        sa.Column("expected_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("employee_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("decision_reason", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_shift_exception_requests_week_id", "shift_exception_requests", ["week_id"])


def downgrade() -> None:
    op.drop_column("roster_assignments", "previous_employee_id")
    op.drop_table("shift_exception_requests")
    op.drop_column("offices", "scheduling_policy")
