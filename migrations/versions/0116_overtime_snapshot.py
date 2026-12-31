"""Bind new overtime decisions to the work that was reviewed."""

from alembic import op

revision = "0116_overtime_snapshot"
down_revision = "0115_shift_swaps"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE report_overtime_requests ADD COLUMN work_snapshot json")


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM report_overtime_requests WHERE work_snapshot IS NOT NULL)
          THEN RAISE EXCEPTION 'Preserve overtime decisions before downgrading'; END IF;
        END $$
    """)
    op.execute("ALTER TABLE report_overtime_requests DROP COLUMN work_snapshot")
