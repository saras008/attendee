"""Keep replaced Driver documents and allow reviewed evidence to expire."""
from alembic import op
import sqlalchemy as sa

revision = "0080_driver_retention"
down_revision = "0079_driver_offline"


def upgrade():
    op.create_table(
        "driver_document_archive",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("organization_id", sa.UUID(), sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("document", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("organization_id", "kind", "subject_id", "version", name="uq_driver_archived_version"),
    )
    op.alter_column("driver_trips", "start_photo", nullable=True)
    op.alter_column("driver_corrections", "proof", nullable=True)


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM driver_document_archive)")):
        raise RuntimeError("Restore a backup to preserve archived Driver documents.")
    op.alter_column("driver_corrections", "proof", nullable=False)
    op.alter_column("driver_trips", "start_photo", nullable=False)
    op.drop_table("driver_document_archive")
