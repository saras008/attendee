"""Link the accepted attendance record to its roster assignment."""

import sqlalchemy as sa
from alembic import op

revision = "0034_roster_attendance_link"
down_revision = "0033_visitor_checkin_request"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("roster_assignments", sa.Column("attendance_record_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_roster_attendance_record", "roster_assignments", "attendance_records",
        ["attendance_record_id"], ["id"],
    )
    op.create_unique_constraint("uq_roster_attendance_record", "roster_assignments", ["attendance_record_id"])


def downgrade() -> None:
    op.drop_constraint("uq_roster_attendance_record", "roster_assignments", type_="unique")
    op.drop_constraint("fk_roster_attendance_record", "roster_assignments", type_="foreignkey")
    op.drop_column("roster_assignments", "attendance_record_id")
