"""drop legacy roster-assignment uniqueness from patrol route assignments

Revision ID: 0023_drop_roster_route_unique
Revises: 0022_patrol_route_employee
Create Date: 2026-12-07
"""

from alembic import op

revision = "0023_drop_roster_route_unique"
down_revision = "0022_patrol_route_employee"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0022 now drops this on fresh installs; this handles databases that had
    # already stamped 0022 before the cleanup was added.
    op.execute(
        "ALTER TABLE patrol_route_assignments "
        "DROP CONSTRAINT IF EXISTS uq_patrol_route_assignments_roster_date"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'uq_patrol_route_assignments_roster_date'
            ) THEN
                ALTER TABLE patrol_route_assignments
                ADD CONSTRAINT uq_patrol_route_assignments_roster_date
                UNIQUE (roster_assignment_id, duty_date);
            END IF;
        END $$;
        """
    )
