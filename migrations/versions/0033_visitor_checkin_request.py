"""Persist idempotency keys and optional host names for visitor check-in."""

import sqlalchemy as sa
from alembic import op

revision = "0033_visitor_checkin_request"
down_revision = "0032_attendance_duration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("visitor_logs", sa.Column("request_id", sa.UUID(), nullable=True))
    op.add_column("visitor_logs", sa.Column("host_name", sa.String(150), nullable=True))
    op.create_unique_constraint("uq_visitor_created_by_request", "visitor_logs", ["created_by", "request_id"])


def downgrade() -> None:
    op.drop_constraint("uq_visitor_created_by_request", "visitor_logs", type_="unique")
    op.drop_column("visitor_logs", "host_name")
    op.drop_column("visitor_logs", "request_id")
