"""Individually verified PIC grants."""

from alembic import op

revision = "0126_pic"
down_revision = "0125_contract"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE portal_pic_requests (
        id uuid PRIMARY KEY, contract_id uuid NOT NULL REFERENCES client_service_contracts(id),
        author_id uuid NOT NULL REFERENCES users(id), reviewer_id uuid REFERENCES users(id),
        user_id uuid REFERENCES users(id), source_id uuid REFERENCES portal_pic_requests(id),
        target_id uuid REFERENCES portal_pic_requests(id), operation varchar NOT NULL,
        profile varchar NOT NULL, email varchar NOT NULL, full_name varchar NOT NULL,
        starts date NOT NULL, ends date, reason varchar NOT NULL, decision varchar,
        status varchar NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
        decided_at timestamptz, CHECK(ends IS NULL OR ends >= starts)
    )""")
    op.execute("CREATE INDEX ix_pic_contract ON portal_pic_requests(contract_id, status)")
    op.execute("CREATE INDEX ix_pic_user ON portal_pic_requests(user_id)")
    op.execute(
        "CREATE UNIQUE INDEX uq_pic_current ON portal_pic_requests(user_id) WHERE status='approved'"
    )


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT FROM portal_pic_requests)
        THEN RAISE EXCEPTION 'Preserve PIC history first'; END IF;
    END $$""")
    op.drop_table("portal_pic_requests")
