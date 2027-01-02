"""Service contract amendments and review history."""

from alembic import op

revision = "0125_contract"
down_revision = "0124_period"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE contract_terms (
        id uuid PRIMARY KEY, contract_id uuid NOT NULL REFERENCES client_service_contracts(id),
        version integer NOT NULL, effective date NOT NULL, operation varchar NOT NULL,
        status varchar NOT NULL, details json NOT NULL, author_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), reviewer_id uuid, reviewed_at timestamptz,
        decision_note varchar, CONSTRAINT uq_contract_term_version UNIQUE(contract_id,version)
    )""")


def downgrade():
    op.execute("""DO $$ BEGIN
       IF EXISTS(SELECT FROM contract_terms)
       THEN RAISE EXCEPTION 'Preserve contract history first'; END IF;
    END $$""")
    op.drop_table("contract_terms")
