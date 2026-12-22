"""Add indoor checkpoint verification and scan review."""
import sqlalchemy as sa
from alembic import op

revision = "0055_indoor_patrol_qr"
down_revision = "0054_patrol_pattern_revisions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("guard_checkpoints", sa.Column("verification_method", sa.String(20), nullable=False, server_default="qr_gps"))
    op.add_column("guard_checkpoints", sa.Column("indoor_reference", sa.String(200)))
    op.add_column("patrol_scans", sa.Column("verification_status", sa.String(20), nullable=False, server_default="gps_verified"))
    for table, names in (("guard_checkpoints", ("latitude", "longitude")), ("patrol_scans", ("latitude", "longitude", "gps_accuracy_meters"))):
        for name in names:
            op.alter_column(table, name, nullable=True)


def downgrade():
    for table, names in (("guard_checkpoints", ("latitude", "longitude")), ("patrol_scans", ("latitude", "longitude", "gps_accuracy_meters"))):
        for name in names:
            op.alter_column(table, name, nullable=False)
    op.drop_column("patrol_scans", "verification_status")
    op.drop_column("guard_checkpoints", "indoor_reference")
    op.drop_column("guard_checkpoints", "verification_method")
