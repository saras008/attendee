"""Prepare a review queue before switching to site-owned shifts."""
from alembic import op

revision = "0070_shift_review"
down_revision = "0069_offline_grants"


def upgrade():
    op.execute("""
        CREATE TABLE shift_site_review (
            kind text NOT NULL, record_id uuid NOT NULL, organization_id uuid NOT NULL,
            office_id uuid REFERENCES offices(id), actor_id uuid REFERENCES users(id),
            PRIMARY KEY(kind, record_id)
        )
    """)
    for table, end in (
        ("employee_daily_shifts", "work_date"),
        ("employee_shift_assignments", "effective_until"),
        ("shift_rotation_assignments", "effective_until"),
    ):
        where = "AND shift_id IS NOT NULL" if table == "employee_daily_shifts" else ""
        op.execute(f"""
            INSERT INTO shift_site_review(kind,record_id,organization_id)
            SELECT '{table}', x.id, x.organization_id FROM {table} x
            JOIN organizations org ON org.id=x.organization_id
            WHERE x.{end} >= (now() AT TIME ZONE org.timezone)::date {where}
        """)

    # Keep unused templates visible to operators without activating them at any site.
    op.execute("""
        INSERT INTO shift_site_review(kind,record_id,organization_id)
        SELECT 'unused',s.id,s.organization_id FROM shifts s
        WHERE NOT EXISTS (SELECT 1 FROM employee_daily_shifts WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM employee_shift_assignments WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM shift_rotation_items WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM attendance_records WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM roster_assignments WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM bko_assignments WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM patrol_route_assignments WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM patrol_weekly_patterns WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM patrol_weekly_pattern_revisions WHERE shift_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM shift_schedule_weeks WHERE strpos(draft_cells::text,s.id::text)>0)
          AND NOT EXISTS (SELECT 1 FROM cleaning_week_patterns WHERE strpos(items::text,s.id::text)>0)
          AND NOT EXISTS (SELECT 1 FROM offices WHERE strpos(scheduling_policy::text,s.id::text)>0)
    """)


def downgrade():
    op.drop_table("shift_site_review")
