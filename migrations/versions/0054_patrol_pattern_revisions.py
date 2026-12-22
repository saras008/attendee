"""Keep effective-dated patrol pattern revisions."""

import sqlalchemy as sa
from alembic import op

revision = "0054_patrol_pattern_revisions"
down_revision = "0053_patrol_publish_draft"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "patrol_weekly_pattern_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("office_id", sa.Uuid(), sa.ForeignKey("offices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("shift_id", sa.Uuid(), sa.ForeignKey("shifts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("rounds", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_patrol_pattern_revision_scope", "patrol_weekly_pattern_revisions",
                    ["office_id", "shift_id", "effective_from"])


def downgrade():
    op.drop_table("patrol_weekly_pattern_revisions")
