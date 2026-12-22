"""guard tour checkpoints, scans, sos, command notifications

Revision ID: 0011_guard_tour_sos
Revises: 0010_billing_runs
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0011_guard_tour_sos"
down_revision = "0010_billing_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guard_checkpoints",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("post_id", UUID(as_uuid=True), sa.ForeignKey("roster_posts.id"), nullable=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("qr_token_hash", sa.String(128), nullable=False),
        sa.Column("nfc_token_hash", sa.String(128), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("geofence_radius_meters", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("office_id", "code", name="uq_guard_checkpoints_office_code"),
        sa.CheckConstraint("status IN ('active','inactive','archived')", name="ck_guard_checkpoints_status"),
        sa.CheckConstraint("geofence_radius_meters > 0", name="ck_guard_checkpoints_radius"),
    )
    op.create_index("ix_guard_checkpoints_org", "guard_checkpoints", ["organization_id"])
    op.create_index("ix_guard_checkpoints_office", "guard_checkpoints", ["office_id"])

    op.create_table(
        "patrol_scans",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("checkpoint_id", UUID(as_uuid=True), sa.ForeignKey("guard_checkpoints.id"), nullable=False),
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("scan_method", sa.String(20), nullable=False),
        sa.Column("finding_status", sa.String(20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("photo_storage_backend", sa.String(20), nullable=True),
        sa.Column("photo_storage_key", sa.String(500), nullable=True),
        sa.Column("photo_content_type", sa.String(100), nullable=True),
        sa.Column("photo_byte_size", sa.Integer(), nullable=True),
        sa.Column("photo_sha256", sa.String(64), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("gps_accuracy_meters", sa.Float(), nullable=False),
        sa.Column("distance_meters", sa.Float(), nullable=True),
        sa.Column("geofence_status", sa.String(30), nullable=False),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("employee_id", "idempotency_key", name="uq_patrol_scans_employee_idem"),
        sa.CheckConstraint("scan_method IN ('qr','nfc')", name="ck_patrol_scans_method"),
        sa.CheckConstraint("finding_status IN ('normal','anomaly','incident')", name="ck_patrol_scans_finding"),
    )
    op.create_index("ix_patrol_scans_org", "patrol_scans", ["organization_id"])
    op.create_index("ix_patrol_scans_office", "patrol_scans", ["office_id"])
    op.create_index("ix_patrol_scans_checkpoint", "patrol_scans", ["checkpoint_id"])
    op.create_index("ix_patrol_scans_scanned_at", "patrol_scans", ["scanned_at"])

    op.create_table(
        "sos_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=True),
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="open"),
        sa.Column("severity", sa.String(20), nullable=False, server_default="critical"),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("gps_accuracy_meters", sa.Float(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acknowledged_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("employee_id", "idempotency_key", name="uq_sos_events_employee_idem"),
        sa.CheckConstraint("status IN ('open','acknowledged','resolved','cancelled')", name="ck_sos_events_status"),
    )
    op.create_index("ix_sos_events_org", "sos_events", ["organization_id"])
    op.create_index("ix_sos_events_office", "sos_events", ["office_id"])
    op.create_index("ix_sos_events_status", "sos_events", ["status"])

    op.create_table(
        "command_notifications",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=True),
        sa.Column("notification_type", sa.String(50), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.String(50), nullable=True),
        sa.Column("resource_id", UUID(as_uuid=True), nullable=True),
        sa.Column("payload", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acknowledged_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_command_notifications_org", "command_notifications", ["organization_id"])
    op.create_index("ix_command_notifications_office", "command_notifications", ["office_id"])
    op.create_index("ix_command_notifications_created", "command_notifications", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_command_notifications_created", table_name="command_notifications")
    op.drop_index("ix_command_notifications_office", table_name="command_notifications")
    op.drop_index("ix_command_notifications_org", table_name="command_notifications")
    op.drop_table("command_notifications")
    op.drop_index("ix_sos_events_status", table_name="sos_events")
    op.drop_index("ix_sos_events_office", table_name="sos_events")
    op.drop_index("ix_sos_events_org", table_name="sos_events")
    op.drop_table("sos_events")
    op.drop_index("ix_patrol_scans_scanned_at", table_name="patrol_scans")
    op.drop_index("ix_patrol_scans_checkpoint", table_name="patrol_scans")
    op.drop_index("ix_patrol_scans_office", table_name="patrol_scans")
    op.drop_index("ix_patrol_scans_org", table_name="patrol_scans")
    op.drop_table("patrol_scans")
    op.drop_index("ix_guard_checkpoints_office", table_name="guard_checkpoints")
    op.drop_index("ix_guard_checkpoints_org", table_name="guard_checkpoints")
    op.drop_table("guard_checkpoints")
