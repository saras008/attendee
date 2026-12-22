"""Track expired patrol photo evidence without removing the patrol scan."""

import sqlalchemy as sa
from alembic import op

revision = "0051_patrol_photo_expiry"
down_revision = "0050_attendance_sync_results"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("patrol_scans", sa.Column("photo_expired_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("patrol_scans", "photo_expired_at")
