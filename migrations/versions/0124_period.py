"""Independent payroll and contract billing period locks."""

from alembic import op

revision = "0124_period"
down_revision = "0123_site_performance"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE report_periods (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
        contract_id uuid REFERENCES client_service_contracts(id), kind varchar NOT NULL,
        start date NOT NULL, "end" date NOT NULL, deadline date NOT NULL,
        state varchar NOT NULL, revision integer NOT NULL, history json NOT NULL, snapshot json NOT NULL,
        CHECK (start <= "end" AND "end" <= deadline AND revision > 0),
        CHECK ((kind='payroll' AND contract_id IS NULL) OR (kind='billing' AND contract_id IS NOT NULL))
    )""")
    op.create_index(
        "ix_period_scope",
        "report_periods",
        ["organization_id", "kind", "contract_id", "state", "start", "end"],
    )


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM report_periods)
        THEN RAISE EXCEPTION 'Preserve closing history first'; END IF; END $$""")
    op.drop_table("report_periods")
