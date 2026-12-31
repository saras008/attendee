"""Retain additional published shift templates alongside the legacy first slot."""

from alembic import op

revision = "0110_daily_shifts"
down_revision = "0109_mobile_push"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE employee_daily_shifts
          ADD COLUMN additional_shift_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
          ADD CONSTRAINT ck_daily_extra_shifts CHECK (
            jsonb_typeof(additional_shift_ids) = 'array'
            AND (shift_id IS NOT NULL OR additional_shift_ids = '[]'::jsonb)
            AND NOT (additional_shift_ids ? shift_id::text)
          )
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM employee_daily_shifts WHERE additional_shift_ids <> '[]'::jsonb)
          THEN RAISE EXCEPTION 'Retain published duties before downgrading'; END IF;
        END $$
    """)
    op.execute("ALTER TABLE employee_daily_shifts DROP COLUMN additional_shift_ids")
