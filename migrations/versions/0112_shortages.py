"""Keep approved vacancy snapshots separate from changing staffing targets."""

from alembic import op

revision = "0112_shortages"
down_revision = "0111_shift_responses"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE shift_exception_requests
          ADD COLUMN follow_up_closed_at timestamptz,
          ADD COLUMN shortages jsonb NOT NULL DEFAULT '[]'::jsonb,
          ADD CONSTRAINT ck_exception_shortages CHECK (jsonb_typeof(shortages) = 'array')
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM shift_exception_requests WHERE shortages <> '[]'::jsonb)
          THEN RAISE EXCEPTION 'Retain shortage decisions before downgrading'; END IF;
        END $$
    """)
    op.execute("ALTER TABLE shift_exception_requests DROP COLUMN shortages, DROP COLUMN follow_up_closed_at")
