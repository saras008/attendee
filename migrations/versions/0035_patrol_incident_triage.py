"""Add explicit triage state to incident reports."""

import sqlalchemy as sa
from alembic import op

revision = "0035_patrol_incident_triage"
down_revision = "0034_roster_attendance_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patrol_scans", sa.Column("incident_priority", sa.String(20)))
    op.add_column("patrol_scans", sa.Column("incident_status", sa.String(20)))
    op.create_check_constraint("ck_patrol_incident_priority", "patrol_scans", "incident_priority IN ('normal','urgent')")
    op.create_check_constraint("ck_patrol_incident_status", "patrol_scans", "incident_status IN ('open','in_progress','resolved')")


def downgrade() -> None:
    op.drop_constraint("ck_patrol_incident_status", "patrol_scans", type_="check")
    op.drop_constraint("ck_patrol_incident_priority", "patrol_scans", type_="check")
    op.drop_column("patrol_scans", "incident_status")
    op.drop_column("patrol_scans", "incident_priority")
