"""One-use installation proofs."""
import sqlalchemy as sa
from alembic import op

revision = "0061_device_challenges"
down_revision = "0060_device_sessions"


def upgrade():
    op.create_table(
        "device_challenges",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("verification_id", sa.UUID()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
    )


def downgrade():
    op.drop_table("device_challenges")
