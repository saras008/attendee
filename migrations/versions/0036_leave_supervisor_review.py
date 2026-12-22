"""Track the supervisor review before the final HR leave decision."""

import sqlalchemy as sa
from alembic import op

revision = "0036_leave_supervisor_review"
down_revision = "0035_patrol_incident_triage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leave_requests", sa.Column("supervisor_reviewed_by", sa.UUID()))
    op.add_column("leave_requests", sa.Column("supervisor_reviewed_at", sa.DateTime(timezone=True)))
    op.add_column("leave_requests", sa.Column("supervisor_note", sa.String(500)))


def downgrade() -> None:
    for name in ("supervisor_note", "supervisor_reviewed_at", "supervisor_reviewed_by"):
        op.drop_column("leave_requests", name)
