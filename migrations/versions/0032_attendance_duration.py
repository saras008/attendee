"""Store effective attendance work target and calculation inputs."""

import sqlalchemy as sa
from alembic import op

revision = "0032_attendance_duration"
down_revision = "0031_patrol_photo_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("target_work_minutes", "applied_break_minutes", "applied_grace_minutes"):
        op.add_column("attendance_records", sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    for name in ("applied_grace_minutes", "applied_break_minutes", "target_work_minutes"):
        op.drop_column("attendance_records", name)
