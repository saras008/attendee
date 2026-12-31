"""Latest anonymous attendance queue observation per device binding."""

from alembic import op

revision = "0113_mobile_queue"
down_revision = "0112_shortages"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE personal_bindings ADD COLUMN queue_report jsonb")


def downgrade():
    op.execute("ALTER TABLE personal_bindings DROP COLUMN queue_report")
