"""Aggregate-only operational shift checkpoints."""
from alembic import op

revision = "0119_operations_digest"
down_revision = "0118_operations_notify"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE shift_digests (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, office_id uuid NOT NULL,
        duty_date date NOT NULL, service_line varchar(50) NOT NULL,
        shift_key varchar(96) NOT NULL, phase varchar(8) NOT NULL,
        timezone varchar(60) NOT NULL, starts_at timestamptz NOT NULL,
        ends_at timestamptz NOT NULL, due_at timestamptz NOT NULL,
        generated_at timestamptz NOT NULL, metrics json NOT NULL,
        CHECK (phase IN ('start','middle','end') AND starts_at < ends_at
            AND due_at BETWEEN starts_at AND ends_at AND due_at <= generated_at),
        FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
        CONSTRAINT uq_shift_checkpoint UNIQUE (office_id,duty_date,service_line,shift_key,phase)
    )""")
    op.create_index("ix_digest_site_time", "shift_digests", ["office_id", "due_at"])


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM shift_digests) THEN
            RAISE EXCEPTION 'Preserve shift digests before downgrade';
        END IF;
    END $$""")
    op.drop_table("shift_digests")
