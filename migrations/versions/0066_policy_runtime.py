"""Bind attendance sessions to effective rules and distinguish explicit zero grace."""
from alembic import op
import sqlalchemy as sa

revision = "0066_policy_runtime"
down_revision = "0065_policy_versions"


def upgrade():
    op.add_column("attendance_sessions", sa.Column("policy_snapshot", sa.JSON()))
    op.add_column("shifts", sa.Column("inherit_grace", sa.Boolean(), nullable=False,
                                     server_default=sa.true()))
    op.execute("UPDATE shifts SET inherit_grace = false WHERE grace_period_minutes > 0")


def downgrade():
    op.drop_column("shifts", "inherit_grace")
    op.drop_column("attendance_sessions", "policy_snapshot")
