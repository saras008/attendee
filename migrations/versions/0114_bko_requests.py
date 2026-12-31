"""Separate authorization history from activated BKO duties."""

from alembic import op

revision = "0114_bko_requests"
down_revision = "0113_mobile_queue"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE bko_requests (
            id uuid PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES organizations(id),
            office_id uuid NOT NULL REFERENCES offices(id),
            origin_id uuid NOT NULL REFERENCES offices(id),
            requested_by uuid NOT NULL REFERENCES users(id),
            idempotency_key varchar(100) NOT NULL,
            payload jsonb NOT NULL,
            assessment jsonb NOT NULL,
            history jsonb NOT NULL DEFAULT '[]'::jsonb,
            status varchar(20) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            bko_id uuid REFERENCES bko_assignments(id),
            UNIQUE (office_id, idempotency_key)
        )
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM bko_requests)
          THEN RAISE EXCEPTION 'Retain BKO authorizations before downgrading'; END IF;
        END $$
    """)
    op.drop_table("bko_requests")
