"""Store the latest successful interactive login."""

import sqlalchemy as sa
from alembic import op

revision = "0044_user_last_login"
down_revision = "0043_patrol_route_draft"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_last_login_at", "users", ["last_login_at"])


def downgrade():
    op.drop_index("ix_users_last_login_at", table_name="users")
    op.drop_column("users", "last_login_at")
