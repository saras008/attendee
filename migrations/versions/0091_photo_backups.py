"""Independent internal photo backup queue."""

import sqlalchemy as sa
from alembic import op

revision = "0091_photo_backups"
down_revision = "0090_photo_exports"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "photo_backups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("requester", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("cursor_index", sa.Integer(), nullable=False),
        sa.Column("pending", sa.JSON()),
        sa.Column("progress", sa.Integer(), nullable=False),
        *(sa.Column(k, sa.JSON(), nullable=False) for k in ("options", "parts", "failures")),
        *(
            sa.Column(k, sa.DateTime(timezone=True), nullable=k != "created")
            for k in ("created", "heartbeat", "expires")
        ),
    )
    op.create_index("ix_photo_backups_state", "photo_backups", ["state"])


def downgrade():
    op.drop_table("photo_backups")
