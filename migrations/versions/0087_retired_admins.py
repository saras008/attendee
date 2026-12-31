"""Retain the identity referenced by historic audit events after admin removal."""
from alembic import op
import sqlalchemy as sa

revision = "0087_retired_admins"
down_revision = "0086_passkey_origins"


def upgrade():
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("users", "deleted_at")
