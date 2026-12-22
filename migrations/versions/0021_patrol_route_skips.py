"""patrol route skip records and route assignment finalization

Revision ID: 0021_patrol_route_skips
Revises: 0020_patrol_routes
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0021_patrol_route_skips"
down_revision = "0020_patrol_routes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patrol_route_assignments", sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("patrol_route_assignments", sa.Column("finalized_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True))

    op.create_table(
        "patrol_route_skips",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("route_id", UUID(as_uuid=True), sa.ForeignKey("patrol_routes.id"), nullable=False),
        sa.Column("route_assignment_id", UUID(as_uuid=True), sa.ForeignKey("patrol_route_assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("checkpoint_id", UUID(as_uuid=True), sa.ForeignKey("guard_checkpoints.id"), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False, server_default="not_scanned"),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("route_assignment_id", "checkpoint_id", name="uq_patrol_route_skips_assignment_checkpoint"),
        sa.CheckConstraint("reason IN ('not_scanned','access_blocked','safety','other')", name="ck_patrol_route_skips_reason"),
    )
    op.create_index("ix_patrol_route_skips_org", "patrol_route_skips", ["organization_id"])
    op.create_index("ix_patrol_route_skips_assignment", "patrol_route_skips", ["route_assignment_id"])


def downgrade() -> None:
    op.drop_index("ix_patrol_route_skips_assignment", table_name="patrol_route_skips")
    op.drop_index("ix_patrol_route_skips_org", table_name="patrol_route_skips")
    op.drop_table("patrol_route_skips")
    op.drop_column("patrol_route_assignments", "finalized_by")
    op.drop_column("patrol_route_assignments", "finalized_at")
