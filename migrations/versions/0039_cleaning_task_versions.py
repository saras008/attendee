"""Preserve the checklist and provenance of each cleaning assignment."""

import sqlalchemy as sa
from alembic import op

revision = "0039_cleaning_task_versions"
down_revision = "0038_team_shift_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cleaning_areas", sa.Column("checklist_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("cleaning_area_assignments", sa.Column("checklist_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("cleaning_area_assignments", sa.Column("checklist_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.execute("""
        UPDATE cleaning_area_assignments AS assignment
        SET checklist_snapshot = area.checklist_items
        FROM cleaning_areas AS area
        WHERE assignment.cleaning_area_id = area.id
    """)
    op.add_column("cleaning_area_assignments", sa.Column("replaced_at", sa.DateTime(timezone=True)))
    op.add_column("cleaning_area_assignments", sa.Column(
        "replaces_assignment_id", sa.UUID(), sa.ForeignKey("cleaning_area_assignments.id")
    ))


def downgrade():
    for name in ("replaces_assignment_id", "replaced_at", "checklist_snapshot", "checklist_version"):
        op.drop_column("cleaning_area_assignments", name)
    op.drop_column("cleaning_areas", "checklist_version")
