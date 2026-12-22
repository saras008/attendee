"""Add priority areas and site-specific HR inspection policy."""

import sqlalchemy as sa
from alembic import op

revision = "0040_cleaning_review_policy"
down_revision = "0039_cleaning_task_versions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("offices", sa.Column(
        "cleaning_priority_hr_review", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))
    op.add_column("cleaning_areas", sa.Column(
        "is_priority", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))


def downgrade():
    op.drop_column("cleaning_areas", "is_priority")
    op.drop_column("offices", "cleaning_priority_hr_review")
