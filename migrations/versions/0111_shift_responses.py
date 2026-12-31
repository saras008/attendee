"""Record mobile acknowledgements independently of attendance."""

from alembic import op

revision = "0111_shift_responses"
down_revision = "0110_daily_shifts"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE shift_responses (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES organizations(id),
        employee_id uuid NOT NULL REFERENCES employees(id),
        cell_id uuid NOT NULL,
        cell_version timestamptz NOT NULL,
        shift_id uuid NOT NULL,
        status varchar(10) NOT NULL,
        note varchar(300),
        responded_at timestamptz NOT NULL,
        CONSTRAINT uq_shift_response_slot UNIQUE(cell_id,cell_version,shift_id),
        CONSTRAINT ck_shift_response_status CHECK (status IN ('read','ready','issue','swap'))
    )""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM shift_responses)
        THEN RAISE EXCEPTION 'Preserve shift responses before downgrade'; END IF;
    END $$""")
    op.drop_table("shift_responses")
