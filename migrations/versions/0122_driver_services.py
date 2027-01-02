"""Contract-bound complaint history. Driver projections do not change stored history."""

from alembic import op

revision = "0122_driver_services"
down_revision = "0121_cleaning_services"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE service_complaints (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, company_id uuid NOT NULL,
        office_id uuid NOT NULL, contract_id uuid NOT NULL REFERENCES client_service_contracts(id),
        service_line varchar(20) NOT NULL, incident varchar(80) NOT NULL, category varchar(30) NOT NULL,
        priority varchar(12) NOT NULL, status varchar(16) NOT NULL, revision int NOT NULL,
        owner_id uuid REFERENCES users(id), history json NOT NULL,
        opened_at timestamptz NOT NULL, responded_at timestamptz, closed_at timestamptz,
        FOREIGN KEY (organization_id,company_id) REFERENCES client_companies(organization_id,id),
        FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
        CHECK (status IN ('open','assigned','verification','closed')),
        CONSTRAINT uq_complaint_incident UNIQUE (contract_id, incident)
    )""")
    op.create_index(
        "ix_complaint_scope", "service_complaints", ["organization_id", "office_id", "opened_at"]
    )


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM service_complaints) THEN
            RAISE EXCEPTION 'Preserve complaint history before downgrade';
        END IF;
    END $$""")
    op.drop_table("service_complaints")
