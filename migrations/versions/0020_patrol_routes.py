"""patrol routes, ordered checkpoints, and roster route assignments

Revision ID: 0020_patrol_routes
Revises: 0019_site_client_profile
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0020_patrol_routes"
down_revision = "0019_site_client_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "patrol_routes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("office_id", "code", name="uq_patrol_routes_office_code"),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_patrol_routes_status"),
    )
    op.create_index("ix_patrol_routes_org", "patrol_routes", ["organization_id"])
    op.create_index("ix_patrol_routes_office", "patrol_routes", ["office_id"])

    op.create_table(
        "patrol_route_checkpoints",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("route_id", UUID(as_uuid=True), sa.ForeignKey("patrol_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("checkpoint_id", UUID(as_uuid=True), sa.ForeignKey("guard_checkpoints.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("route_id", "checkpoint_id", name="uq_patrol_route_checkpoints_route_checkpoint"),
        sa.UniqueConstraint("route_id", "position", name="uq_patrol_route_checkpoints_route_position"),
        sa.CheckConstraint("position >= 0", name="ck_patrol_route_checkpoints_position"),
    )
    op.create_index("ix_patrol_route_checkpoints_route", "patrol_route_checkpoints", ["route_id"])
    op.create_index("ix_patrol_route_checkpoints_checkpoint", "patrol_route_checkpoints", ["checkpoint_id"])

    op.create_table(
        "patrol_route_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("route_id", UUID(as_uuid=True), sa.ForeignKey("patrol_routes.id"), nullable=False),
        sa.Column("roster_assignment_id", UUID(as_uuid=True), sa.ForeignKey("roster_assignments.id"), nullable=False),
        sa.Column("duty_date", sa.Date(), nullable=False),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("roster_assignment_id", "duty_date", name="uq_patrol_route_assignments_roster_date"),
    )
    op.create_index("ix_patrol_route_assignments_org", "patrol_route_assignments", ["organization_id"])
    op.create_index("ix_patrol_route_assignments_office_date", "patrol_route_assignments", ["office_id", "duty_date"])
    op.create_index("ix_patrol_route_assignments_route", "patrol_route_assignments", ["route_id"])


def downgrade() -> None:
    op.drop_index("ix_patrol_route_assignments_route", table_name="patrol_route_assignments")
    op.drop_index("ix_patrol_route_assignments_office_date", table_name="patrol_route_assignments")
    op.drop_index("ix_patrol_route_assignments_org", table_name="patrol_route_assignments")
    op.drop_table("patrol_route_assignments")
    op.drop_index("ix_patrol_route_checkpoints_checkpoint", table_name="patrol_route_checkpoints")
    op.drop_index("ix_patrol_route_checkpoints_route", table_name="patrol_route_checkpoints")
    op.drop_table("patrol_route_checkpoints")
    op.drop_index("ix_patrol_routes_office", table_name="patrol_routes")
    op.drop_index("ix_patrol_routes_org", table_name="patrol_routes")
    op.drop_table("patrol_routes")
