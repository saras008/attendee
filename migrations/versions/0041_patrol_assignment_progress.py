"""Freeze patrol checkpoints and associate scans with the shift assignment."""

import sqlalchemy as sa
from alembic import op

revision = "0041_patrol_assignment_progress"
down_revision = "0040_cleaning_review_policy"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("patrol_route_assignments", sa.Column(
        "checkpoint_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'[]'"),
    ))
    op.add_column("patrol_route_assignments", sa.Column("planned_start", sa.DateTime(timezone=True)))
    op.add_column("patrol_route_assignments", sa.Column("planned_end", sa.DateTime(timezone=True)))
    op.add_column("patrol_scans", sa.Column("route_assignment_id", sa.UUID()))
    op.create_foreign_key("fk_patrol_scans_route_assignment", "patrol_scans", "patrol_route_assignments",
                          ["route_assignment_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_patrol_scans_route_assignment_id", "patrol_scans", ["route_assignment_id"])
    op.execute("""
        UPDATE patrol_route_assignments AS assignment
        SET checkpoint_snapshot = COALESCE((
            SELECT json_agg(json_build_object(
                'id', checkpoint.id, 'name', checkpoint.name, 'code', checkpoint.code, 'position', item.position
            ) ORDER BY item.position)
            FROM patrol_route_checkpoints item
            JOIN guard_checkpoints checkpoint ON checkpoint.id = item.checkpoint_id
            WHERE item.route_id = assignment.route_id
        ), '[]'::json)
    """)
    op.execute("""
        UPDATE patrol_route_assignments AS assignment
        SET planned_start = (assignment.duty_date + shift.start_time) AT TIME ZONE tz.name,
            planned_end = (assignment.duty_date + shift.end_time
                + CASE WHEN shift.crosses_midnight OR shift.end_time <= shift.start_time
                       THEN interval '1 day' ELSE interval '0 day' END) AT TIME ZONE tz.name
        FROM employee_daily_shifts cell JOIN shifts shift ON shift.id = cell.shift_id,
             offices office JOIN pg_timezone_names tz ON tz.name = office.timezone
        WHERE cell.employee_id = assignment.employee_id AND cell.work_date = assignment.duty_date
          AND shift.organization_id = assignment.organization_id AND office.id = assignment.office_id
    """)
    op.execute("""
        UPDATE patrol_scans AS scan SET route_assignment_id = match.id
        FROM (
            SELECT DISTINCT ON (scan.id) scan.id AS scan_id, assignment.id
            FROM patrol_scans scan
            JOIN patrol_route_assignments assignment ON assignment.employee_id = scan.employee_id
              AND assignment.office_id = scan.office_id AND assignment.organization_id = scan.organization_id
              AND scan.scanned_at >= assignment.planned_start AND scan.scanned_at < assignment.planned_end
            WHERE EXISTS (
                SELECT 1 FROM json_array_elements(assignment.checkpoint_snapshot) AS item
                WHERE item->>'id' = scan.checkpoint_id::text
            )
            ORDER BY scan.id, assignment.planned_start DESC, assignment.id
        ) match WHERE match.scan_id = scan.id
    """)


def downgrade():
    op.drop_index("ix_patrol_scans_route_assignment_id", table_name="patrol_scans")
    op.drop_constraint("fk_patrol_scans_route_assignment", "patrol_scans", type_="foreignkey")
    op.drop_column("patrol_scans", "route_assignment_id")
    for name in ("planned_end", "planned_start", "checkpoint_snapshot"):
        op.drop_column("patrol_route_assignments", name)
