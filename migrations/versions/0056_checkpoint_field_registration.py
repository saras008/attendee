"""Track field drafts and critical checkpoint evidence policy."""
import sqlalchemy as sa
from alembic import op

revision = "0056_checkpoint_field_draft"
down_revision = "0055_indoor_patrol_qr"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("guard_checkpoints", sa.Column("field_draft", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("guard_checkpoints", sa.Column("requires_scan_photo", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("guard_checkpoints", "requires_scan_photo")
    op.drop_column("guard_checkpoints", "field_draft")
