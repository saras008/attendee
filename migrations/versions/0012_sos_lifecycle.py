"""SOS lifecycle fields

Revision ID: 0012_sos_lifecycle
Revises: 0011_guard_tour_sos
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_sos_lifecycle"
down_revision = "0011_guard_tour_sos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sos_events", sa.Column("event_type", sa.String(length=30), nullable=False, server_default="panic"))
    op.add_column("sos_events", sa.Column("resolution_note", sa.Text(), nullable=True))
    op.drop_constraint("ck_sos_events_status", "sos_events", type_="check")
    op.create_check_constraint("ck_sos_events_status", "sos_events", "status IN ('open','acknowledged','responding','on_scene','resolved','cancelled','false_alarm')")
    op.alter_column("sos_events", "event_type", server_default=None)


def downgrade() -> None:
    op.drop_constraint("ck_sos_events_status", "sos_events", type_="check")
    op.create_check_constraint("ck_sos_events_status", "sos_events", "status IN ('open','acknowledged','resolved','cancelled')")
    op.drop_column("sos_events", "resolution_note")
    op.drop_column("sos_events", "event_type")
