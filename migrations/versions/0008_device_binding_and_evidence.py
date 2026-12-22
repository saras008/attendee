"""add device binding and attendance evidence artifacts

Revision ID: 0008_device_binding_and_evidence
Revises: 0007_att_sync_batch_id
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0008_device_binding_and_evidence"
down_revision = "0007_att_sync_batch_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_devices",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("device_id_hash", sa.String(128), nullable=False),
        sa.Column("device_platform", sa.String(50), nullable=True),
        sa.Column("device_label", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("bound_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('active','revoked','lost','replaced')", name="ck_user_devices_status"),
    )
    op.create_index("ix_user_devices_user_status", "user_devices", ["user_id", "status"])
    op.create_index("ix_user_devices_hash", "user_devices", ["user_id", "device_id_hash"])
    op.create_index("ix_user_devices_org", "user_devices", ["organization_id"])

    op.add_column("refresh_tokens", sa.Column("user_device_id", UUID(as_uuid=True), sa.ForeignKey("user_devices.id"), nullable=True))
    op.create_index("ix_refresh_tokens_user_device_id", "refresh_tokens", ["user_device_id"])

    op.create_table(
        "attendance_evidence_artifacts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
        sa.Column("employee_id", UUID(as_uuid=True), nullable=False),
        sa.Column("attendance_record_id", UUID(as_uuid=True), sa.ForeignKey("attendance_records.id"), nullable=True),
        sa.Column("attendance_event_id", UUID(as_uuid=True), sa.ForeignKey("attendance_events.id"), nullable=True),
        sa.Column("artifact_type", sa.String(50), nullable=False),
        sa.Column("storage_backend", sa.String(20), nullable=False, server_default="local"),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False, server_default="image/jpeg"),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("gps_accuracy_meters", sa.Float(), nullable=True),
        sa.Column("office_name_snapshot", sa.String(255), nullable=True),
        sa.Column("post_name_snapshot", sa.String(255), nullable=True),
        sa.Column("watermark", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("retention_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("artifact_type IN ('clock_in_selfie','clock_out_selfie')", name="ck_attendance_evidence_type"),
        sa.CheckConstraint("storage_backend IN ('local','s3')", name="ck_attendance_evidence_storage"),
    )
    op.create_index("ix_attendance_evidence_org_created", "attendance_evidence_artifacts", ["organization_id", "created_at"])
    op.create_index("ix_attendance_evidence_employee", "attendance_evidence_artifacts", ["employee_id"])
    op.create_index("ix_attendance_evidence_record", "attendance_evidence_artifacts", ["attendance_record_id"])
    op.create_index("ix_attendance_evidence_event", "attendance_evidence_artifacts", ["attendance_event_id"])


def downgrade() -> None:
    op.drop_index("ix_attendance_evidence_event", table_name="attendance_evidence_artifacts")
    op.drop_index("ix_attendance_evidence_record", table_name="attendance_evidence_artifacts")
    op.drop_index("ix_attendance_evidence_employee", table_name="attendance_evidence_artifacts")
    op.drop_index("ix_attendance_evidence_org_created", table_name="attendance_evidence_artifacts")
    op.drop_table("attendance_evidence_artifacts")
    op.drop_index("ix_refresh_tokens_user_device_id", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "user_device_id")
    op.drop_index("ix_user_devices_org", table_name="user_devices")
    op.drop_index("ix_user_devices_hash", table_name="user_devices")
    op.drop_index("ix_user_devices_user_status", table_name="user_devices")
    op.drop_table("user_devices")
