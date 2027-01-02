"""Verified output and dated performance snapshots."""

from alembic import op

revision = "0123_site_performance"
down_revision = "0122_driver_services"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE work_outputs (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, office_id uuid NOT NULL,
        contract_id uuid NOT NULL REFERENCES client_service_contracts(id), duty_date date NOT NULL,
        task varchar NOT NULL, unit varchar NOT NULL, conditions varchar NOT NULL, members json NOT NULL,
        target integer NOT NULL, reported integer, rejected integer, submitted_by uuid,
        issue json, revision integer NOT NULL, history json NOT NULL,
        CHECK (target > 0 AND reported >= 0 AND (rejected IS NULL OR (reported IS NOT NULL AND rejected BETWEEN 0 AND reported))),
        FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id)
    )""")
    op.create_index("ix_work_output_day", "work_outputs", ["office_id", "duty_date", "contract_id"])
    op.execute("""CREATE TABLE site_evaluations (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, office_id uuid NOT NULL,
        service_line varchar NOT NULL, kind varchar NOT NULL CHECK(kind IN ('weights','measurement')),
        effective date NOT NULL, values_json json NOT NULL, source varchar NOT NULL, actor_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
        CONSTRAINT uq_site_evaluation UNIQUE(office_id,service_line,kind,effective)
    )""")


def downgrade():
    op.execute("""DO $$ BEGIN
       IF EXISTS(SELECT FROM work_outputs) OR EXISTS(SELECT FROM site_evaluations)
       THEN RAISE EXCEPTION 'Preserve productivity records first'; END IF;
    END $$""")
    op.drop_table("site_evaluations")
    op.drop_table("work_outputs")
