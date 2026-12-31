"""Keep verified Android build separate from display metadata."""

from alembic import op

revision = "0108_verified_build"
down_revision = "0107_clarification"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE installation_keys ADD COLUMN verified_build bigint")


def downgrade():
    op.execute("ALTER TABLE installation_keys DROP COLUMN verified_build")
