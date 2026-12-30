"""Keep the policy description separate from the reason for each revision."""
from alembic import op
import sqlalchemy as sa

revision = "0067_policy_description"
down_revision = "0066_policy_runtime"


def upgrade():
    op.add_column("attendance_policy_versions", sa.Column("description", sa.Text()))


def downgrade():
    op.drop_column("attendance_policy_versions", "description")
