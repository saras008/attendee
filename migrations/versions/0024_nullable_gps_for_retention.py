"""allow GPS coordinates to be scrubbed after retention

Revision ID: 0024_nullable_gps_for_retention
Revises: 0023_drop_roster_route_unique
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

revision = "0024_nullable_gps_for_retention"
down_revision = "0023_drop_roster_route_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "attendance_records", "latitude", existing_type=sa.Float(), nullable=True
    )
    op.alter_column(
        "attendance_records", "longitude", existing_type=sa.Float(), nullable=True
    )
    op.alter_column(
        "attendance_records", "gps_accuracy", existing_type=sa.Float(), nullable=True
    )
    op.alter_column(
        "attendance_events", "latitude", existing_type=sa.Float(), nullable=True
    )
    op.alter_column(
        "attendance_events", "longitude", existing_type=sa.Float(), nullable=True
    )
    op.alter_column(
        "attendance_events", "gps_accuracy_meters", existing_type=sa.Float(), nullable=True
    )


def downgrade() -> None:
    # Rows scrubbed to NULL cannot be restored; downgrade only changes the
    # schema and requires manual remediation before reapplying NOT NULL.
    op.execute(
        "UPDATE attendance_records SET latitude = 0 WHERE latitude IS NULL;"
    )
    op.execute(
        "UPDATE attendance_records SET longitude = 0 WHERE longitude IS NULL;"
    )
    op.execute(
        "UPDATE attendance_records SET gps_accuracy = 0 WHERE gps_accuracy IS NULL;"
    )
    op.execute(
        "UPDATE attendance_events SET latitude = 0 WHERE latitude IS NULL;"
    )
    op.execute(
        "UPDATE attendance_events SET longitude = 0 WHERE longitude IS NULL;"
    )
    op.execute(
        "UPDATE attendance_events SET gps_accuracy_meters = 0 WHERE gps_accuracy_meters IS NULL;"
    )
    op.alter_column(
        "attendance_events", "gps_accuracy_meters", existing_type=sa.Float(), nullable=False
    )
    op.alter_column("attendance_events", "longitude", existing_type=sa.Float(), nullable=False)
    op.alter_column("attendance_events", "latitude", existing_type=sa.Float(), nullable=False)
    op.alter_column("attendance_records", "gps_accuracy", existing_type=sa.Float(), nullable=False)
    op.alter_column("attendance_records", "longitude", existing_type=sa.Float(), nullable=False)
    op.alter_column("attendance_records", "latitude", existing_type=sa.Float(), nullable=False)
