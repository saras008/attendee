"""indexes for retention cleanup and monitoring queries

Revision ID: 0026_performance_indexes
Revises: 0025_tenant_rls
Create Date: 2026-12-07
"""

from alembic import op

revision = "0026_performance_indexes"
down_revision = "0025_tenant_rls"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_audit_logs_created_at", "audit_logs", ["created_at"]),
    ("ix_attendance_records_occurred_at", "attendance_records", ["occurred_at"]),
    ("ix_attendance_events_event_timestamp", "attendance_events", ["event_timestamp"]),
    ("ix_command_notifications_created_at", "command_notifications", ["created_at"]),
    ("ix_biometric_templates_created_at", "biometric_templates", ["created_at"]),
    ("ix_biometric_templates_expires_at", "biometric_templates", ["expires_at"]),
    ("ix_patrol_route_assignments_duty_date", "patrol_route_assignments", ["duty_date"]),
]


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, if_not_exists=True)


def downgrade() -> None:
    for name, _table, _columns in reversed(INDEXES):
        op.drop_index(name, if_exists=True)
