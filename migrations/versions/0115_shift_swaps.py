"""Track bilateral agreement and publication for weekly shift swaps."""

from alembic import op

revision = "0115_shift_swaps"
down_revision = "0114_bko_requests"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE shift_swaps (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES organizations(id),
        office_id uuid NOT NULL REFERENCES offices(id),
        week_start date NOT NULL,
        week_version timestamptz NOT NULL,
        manager_id uuid NOT NULL REFERENCES employees(id),
        requester_id uuid NOT NULL REFERENCES employees(id),
        peer_id uuid NOT NULL REFERENCES employees(id),
        requester_date date NOT NULL,
        requester_shift_id uuid NOT NULL,
        requester_shift varchar(200) NOT NULL,
        peer_date date,
        peer_shift_id uuid,
        peer_shift varchar(200),
        reason varchar(300) NOT NULL,
        status varchar(24) NOT NULL,
        decision_note varchar(300),
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ck_swap_different_people CHECK (requester_id <> peer_id),
        CONSTRAINT ck_swap_status CHECK (status IN ('pending_peer','pending_requester','pending_supervisor','rejected','invalidated','published'))
    )""")
    op.create_index("ix_shift_swaps_week", "shift_swaps", ["office_id", "week_start"])


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM shift_swaps)
        THEN RAISE EXCEPTION 'Preserve shift swaps before downgrade'; END IF;
    END $$""")
    op.drop_table("shift_swaps")
