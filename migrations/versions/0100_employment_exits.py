"""Scheduled employment ends, independent handover and daily findings."""

from alembic import op

revision = "0100_employment_exits"
down_revision = "0099_placement_changes"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE employment_exits (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL, employee_id uuid NOT NULL,
            actor_id uuid NOT NULL REFERENCES users(id), owner_id uuid REFERENCES users(id),
            effective_at timestamptz NOT NULL, state varchar(16) NOT NULL,
            FOREIGN KEY (organization_id,employee_id) REFERENCES employees(organization_id,id)
        )
    """)
    op.execute(
        "CREATE UNIQUE INDEX uq_scheduled_exit ON employment_exits(employee_id) WHERE state='scheduled'"
    )
    op.execute("CREATE INDEX ix_due_exit ON employment_exits(state,effective_at)")
    op.execute("""
        CREATE TABLE access_reports (
            organization_id uuid REFERENCES organizations(id), day date, findings json NOT NULL,
            PRIMARY KEY (organization_id,day)
        )
    """)


def downgrade():
    op.drop_table("access_reports")
    op.drop_table("employment_exits")
