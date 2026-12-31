"""Require a bounded lifetime and explicit activity on web session families."""
from alembic import op
import sqlalchemy as sa

revision = "0093_web_session_limits"
down_revision = "0092_office_reader"
branch_labels = depends_on = None


def upgrade():
    op.add_column("refresh_tokens", sa.Column("web_activity_at", sa.DateTime(timezone=True)))
    op.add_column("refresh_tokens", sa.Column("monitor_only", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Rotated legacy rows do not reliably establish first login or human activity.
    op.execute("UPDATE refresh_tokens SET revoked_at = now() WHERE audience = 'web' AND revoked_at IS NULL")


def downgrade():
    op.drop_column("refresh_tokens", "monitor_only")
    op.drop_column("refresh_tokens", "web_activity_at")
