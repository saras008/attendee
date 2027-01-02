"""Service renewal decisions, reassignment planning and reminder thresholds."""

from alembic import op

revision = "0127_renew"
down_revision = "0126_pic"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE contract_renewals (
        contract_id uuid PRIMARY KEY REFERENCES client_service_contracts(id),
        reminders json NOT NULL, settlement_days integer NOT NULL, history json NOT NULL
    )""")


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT FROM contract_renewals)
      THEN RAISE EXCEPTION 'Preserve contract closure decisions before downgrade'; END IF;
    END $$""")
    op.drop_table("contract_renewals")
