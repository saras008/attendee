"""Link the patrol planning draft to shift publication."""

import sqlalchemy as sa
from alembic import op

revision = "0053_patrol_publish_draft"
down_revision = "0052_patrol_weekly_patterns"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("shift_schedule_weeks", sa.Column("patrol_draft_published_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("shift_schedule_weeks", "patrol_draft_published_at")
