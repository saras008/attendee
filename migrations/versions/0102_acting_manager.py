"""Allow one dated reporting-line replacement without issuing any role."""
from alembic import op

revision = "0102_acting_manager"
down_revision = "0101_qualifications"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE employees ADD COLUMN acting_manager_id uuid,
          ADD COLUMN acting_from timestamptz, ADD COLUMN acting_until timestamptz,
          ADD CONSTRAINT fk_acting_manager FOREIGN KEY (organization_id, acting_manager_id)
            REFERENCES employees(organization_id,id),
          ADD CONSTRAINT ck_acting_period CHECK (
            (acting_manager_id IS NULL AND acting_from IS NULL AND acting_until IS NULL)
            OR (acting_manager_id IS NOT NULL AND acting_manager_id <> id
                AND acting_from IS NOT NULL AND acting_until IS NOT NULL AND acting_from < acting_until))
    """)


def downgrade():
    op.execute("ALTER TABLE employees DROP COLUMN acting_manager_id, DROP COLUMN acting_from, DROP COLUMN acting_until")
