"""Bind attendance to concrete duty assignments and store overtime decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0057_report_assignments"
down_revision = "0056_checkpoint_field_draft"
branch_labels = None
depends_on = None

ACTIVE = "attendance_status NOT IN ('rejected','cancelled')"


def upgrade():
    op.add_column("attendance_records", sa.Column("roster_assignment_id", sa.Uuid(), nullable=True))
    op.add_column("attendance_records", sa.Column("assignment_review_required", sa.Boolean(),
                                                 nullable=False, server_default=sa.false()))
    op.create_foreign_key("fk_attendance_roster", "attendance_records", "roster_assignments",
                          ["roster_assignment_id"], ["id"])
    # Preserve explicit, consistent links. Only infer a link when unique in both directions.
    op.execute("""
        UPDATE attendance_records a SET roster_assignment_id = r.id
        FROM roster_assignments r
        WHERE r.attendance_record_id = a.id AND r.employee_id = a.employee_id
          AND r.organization_id = a.organization_id AND r.office_id = a.office_id
          AND r.duty_date = a.attendance_date
    """)
    op.execute("""
        WITH matches AS (
          SELECT a.id aid, r.id rid, count(*) over(partition by a.id) na,
                 count(*) over(partition by r.id) nr
          FROM attendance_records a JOIN roster_assignments r
            ON r.organization_id=a.organization_id AND r.employee_id=a.employee_id
           AND r.office_id=a.office_id AND r.duty_date=a.attendance_date
           AND r.status IN ('assigned','checked_in','checked_out','completed')
           AND a.actual_check_in >= r.planned_start AND a.actual_check_in < r.planned_end
           AND (a.shift_id IS NULL OR r.shift_id IS NULL OR a.shift_id=r.shift_id)
          WHERE a.roster_assignment_id IS NULL AND r.attendance_record_id IS NULL
            AND a.attendance_status IN ('present','late')
            AND NOT EXISTS (SELECT 1 FROM roster_assignments old WHERE old.attendance_record_id=a.id)
        )
        UPDATE attendance_records a SET roster_assignment_id=m.rid
        FROM matches m WHERE m.na=1 AND m.nr=1 AND a.id=m.aid
    """)
    op.execute("""
        UPDATE roster_assignments r SET attendance_record_id=a.id
        FROM attendance_records a WHERE a.roster_assignment_id=r.id AND r.attendance_record_id IS NULL
    """)
    op.execute("""
        UPDATE attendance_records a SET assignment_review_required=true
        WHERE a.roster_assignment_id IS NULL AND EXISTS (
           SELECT 1 FROM roster_assignments r WHERE r.employee_id=a.employee_id
           AND r.organization_id=a.organization_id AND r.duty_date=a.attendance_date
           AND r.status NOT IN ('cancelled','replaced'))
    """)
    op.drop_index("uq_attendance_records_active_workday", table_name="attendance_records")
    op.create_index("uq_attendance_records_active_workday", "attendance_records",
                    ["employee_id", "attendance_date"], unique=True,
                    postgresql_where=sa.text(ACTIVE + " AND roster_assignment_id IS NULL"))
    op.create_index("uq_attendance_active_assignment", "attendance_records", ["roster_assignment_id"],
                    unique=True, postgresql_where=sa.text(ACTIVE + " AND roster_assignment_id IS NOT NULL"))
    op.create_table("report_overtime_requests",
        sa.Column("record_id", sa.Uuid(), sa.ForeignKey("attendance_records.id"), primary_key=True),
        sa.Column("requested_minutes", sa.Integer(), nullable=False),
        sa.Column("approved_minutes", sa.Integer()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("requested_minutes > 0 AND (approved_minutes IS NULL OR approved_minutes BETWEEN 0 AND requested_minutes)", name="ck_report_ot_minutes"),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name="ck_report_ot_status"),
    )


def downgrade():
    # Never discard decisions or collapse distinct records silently.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM report_overtime_requests) OR EXISTS (
          SELECT 1 FROM attendance_records WHERE attendance_status NOT IN ('rejected','cancelled')
          AND attendance_date IS NOT NULL GROUP BY employee_id, attendance_date HAVING count(*)>1)
        THEN RAISE EXCEPTION 'Archive overtime decisions and resolve multi-shift records before rollback';
        END IF; END $$""")
    op.drop_table("report_overtime_requests")
    op.drop_index("uq_attendance_active_assignment", table_name="attendance_records")
    op.drop_index("uq_attendance_records_active_workday", table_name="attendance_records")
    op.create_index("uq_attendance_records_active_workday", "attendance_records",
                    ["employee_id","attendance_date"], unique=True, postgresql_where=sa.text(ACTIVE))
    op.drop_column("attendance_records","assignment_review_required")
    op.drop_column("attendance_records","roster_assignment_id")

