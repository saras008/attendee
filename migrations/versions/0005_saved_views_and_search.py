"""Saved views for admin portal.

Revision ID: 0005_saved_views_and_search
Revises: 0004_attendance
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_saved_views_and_search"
down_revision = "0004_attendance"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "user_saved_views",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("page_key", sa.String(100), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("filters", sa.JSON, nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("is_shared", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("user_id", "page_key", "name", name="uq_user_saved_views_user_page_name"),
    )
    op.create_index("ix_user_saved_views_page_key", "user_saved_views", ["page_key"])
    op.create_index("ix_user_saved_views_org_shared", "user_saved_views", ["organization_id", "is_shared"])


def downgrade() -> None:
    op.drop_index("ix_user_saved_views_org_shared", table_name="user_saved_views")
    op.drop_index("ix_user_saved_views_page_key", table_name="user_saved_views")
    op.drop_table("user_saved_views")
