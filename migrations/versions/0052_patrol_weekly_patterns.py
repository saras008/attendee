"""Store patrol round patterns per office and shift."""

import sqlalchemy as sa
from alembic import op

revision = "0052_patrol_weekly_patterns"
down_revision = "0051_patrol_photo_expiry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "patrol_weekly_patterns",
        sa.Column("office_id", sa.Uuid(), sa.ForeignKey("offices.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("shift_id", sa.Uuid(), sa.ForeignKey("shifts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("rounds", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("patrol_weekly_patterns")
