"""Organization operational photo preferences."""
from alembic import op
import sqlalchemy as sa

revision = "0088_photo_policy"
down_revision = "0087_retired_admins"
branch_labels = depends_on = None


def upgrade():
    op.add_column("organizations", sa.Column("photo_policy_since", sa.DateTime(timezone=True),
                                             nullable=False, server_default=sa.func.now()))
    op.add_column("organizations", sa.Column("photo_policy", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("organizations", "photo_policy")
    op.drop_column("organizations", "photo_policy_since")
