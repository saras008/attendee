"""Single-use device-bound attendance authorizations and emergency event origin."""
from alembic import op
import sqlalchemy as sa

revision = "0069_offline_grants"
down_revision = "0068_policy_workflow"


def upgrade():
    op.create_table(
        "attendance_offline_grants",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("session_id", sa.UUID(), sa.ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("binding_id", sa.UUID(), sa.ForeignKey("personal_bindings.id"), nullable=False),
        sa.Column("assignment_id", sa.UUID(), sa.ForeignKey("roster_assignments.id")),
        sa.Column("workday", sa.Date(), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("capture_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("digest", sa.String(64)),
    )
    op.drop_constraint("ck_attendance_events_source", "attendance_events")
    op.create_check_constraint("ck_attendance_events_source", "attendance_events",
                               "source IN ('online','offline','emergency')")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM attendance_offline_grants)
        OR EXISTS (SELECT FROM attendance_events WHERE source='emergency')
        THEN RAISE EXCEPTION 'Keep offline grants and emergency evidence';
        END IF;
    END $$""")
    op.drop_constraint("ck_attendance_events_source", "attendance_events")
    op.create_check_constraint("ck_attendance_events_source", "attendance_events", "source IN ('online','offline')")
    op.drop_table("attendance_offline_grants")
