"""track the storage profile used for patrol checkpoint photos

Revision ID: 0031_patrol_photo_storage
Revises: 0030_storage_profiles
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "0031_patrol_photo_storage"
down_revision = "0030_storage_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "patrol_scans",
        sa.Column("photo_storage_profile_id", sa.UUID(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("patrol_scans", "photo_storage_profile_id")
