"""Policy decisions and transactional per-user inbox."""
import sqlalchemy as sa
from alembic import op

revision = "0068_policy_workflow"
down_revision = "0067_policy_description"


def upgrade():
    op.add_column("attendance_policy_versions", sa.Column("workflow", sa.JSON()))
    op.create_table(
        "policy_notices",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("organization_id", sa.UUID(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("event", sa.String(120), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("email_pending", sa.Boolean(), nullable=False),
        sa.Column("push_pending", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", "event", name="uq_policy_notice"),
    )


def downgrade():
    op.drop_table("policy_notices")
    op.drop_column("attendance_policy_versions", "workflow")
