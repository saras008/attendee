"""HR receipt of delayed sickness evidence, without storing medical documents."""

from alembic import op

revision = "0128_sick_receipt"
down_revision = "0127_renew"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE leave_requests ADD COLUMN sick_received_at timestamptz")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM leave_requests WHERE sick_received_at IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve receipt history first'; END IF;
    END $$""")
    op.drop_column("leave_requests", "sick_received_at")
