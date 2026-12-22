"""Configure review or rejection for check-ins outside the geofence."""

import sqlalchemy as sa
from alembic import op

revision = "0049_geofence_action"
down_revision = "0048_cleaning_photo_activity"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("attendance_policies", sa.Column(
        "outside_geofence_action", sa.String(10), server_default="review", nullable=False,
    ))
    op.create_check_constraint("ck_attendance_policies_geofence_action", "attendance_policies",
                               "outside_geofence_action IN ('review','reject')")


def downgrade():
    op.drop_constraint("ck_attendance_policies_geofence_action", "attendance_policies", type_="check")
    op.drop_column("attendance_policies", "outside_geofence_action")
