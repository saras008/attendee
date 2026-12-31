"""Contract opt-in, thumbnail state and independent photo queue."""

import sqlalchemy as sa
from alembic import op

revision = "0090_photo_exports"
down_revision = "0089_photo_reviews"
branch_labels = depends_on = None


def upgrade():
    for table, name in (
        ("client_service_contracts", "photo_export"),
        ("attendance_evidence_artifacts", "thumbnail_ready"),
    ):
        op.add_column(
            table, sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.create_table(
        "photo_exports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("requester", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("office_id", sa.Uuid(), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("edition_id", sa.Uuid(), sa.ForeignKey("report_editions.id")),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        *(
            sa.Column(k, sa.JSON(), nullable=False)
            for k in ("options", "parts", "failures", "downloads")
        ),
        *(
            sa.Column(k, sa.DateTime(timezone=True), nullable=k != "created")
            for k in ("created", "heartbeat", "expires")
        ),
    )
    op.create_index("ix_photo_exports_state", "photo_exports", ["state"])


def downgrade():
    op.drop_table("photo_exports")
    op.drop_column("attendance_evidence_artifacts", "thumbnail_ready")
    op.drop_column("client_service_contracts", "photo_export")
