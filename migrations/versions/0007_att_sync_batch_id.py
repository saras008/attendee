"""add sync batch id to attendance events

Revision ID: 0007_att_sync_batch_id
Revises: 0006_onboarding_status
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0007_att_sync_batch_id"
down_revision = "0006_onboarding_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("attendance_events", sa.Column("sync_batch_id", sa.String(100), nullable=True))
    op.create_index(
        "ix_attendance_events_sync_batch",
        "attendance_events",
        ["organization_id", "employee_id", "sync_batch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_attendance_events_sync_batch", table_name="attendance_events")
    op.drop_column("attendance_events", "sync_batch_id")
