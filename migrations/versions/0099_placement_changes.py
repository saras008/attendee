"""Version live employee placements and queue effective transfers."""

from alembic import op

revision = "0099_placement_changes"
down_revision = "0098_employee_history"
branch_labels = depends_on = None


def upgrade():
    # Fail rather than guessing which primary to keep on inconsistent legacy data.
    op.execute(
        "CREATE UNIQUE INDEX uq_employee_primary_site ON employee_offices(employee_id) WHERE is_primary"
    )
    op.execute("""
        CREATE TABLE placement_changes (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL, employee_id uuid NOT NULL,
            actor_id uuid REFERENCES users(id), target_id uuid,
            effective_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL,
            state varchar(16) NOT NULL, kind varchar(16) NOT NULL, locations json NOT NULL, impact json NOT NULL,
            FOREIGN KEY (organization_id,employee_id) REFERENCES employees(organization_id,id),
            FOREIGN KEY (organization_id,target_id) REFERENCES offices(organization_id,id)
        )
    """)
    op.execute(
        "CREATE INDEX ix_placement_history ON placement_changes(organization_id,employee_id,effective_at)"
    )
    op.execute("CREATE INDEX ix_placement_due ON placement_changes(state,effective_at)")
    op.execute(
        "CREATE UNIQUE INDEX uq_pending_placement ON placement_changes(employee_id) WHERE state='scheduled'"
    )
    op.execute("""
        INSERT INTO placement_changes
        SELECT gen_random_uuid(), eo.organization_id, eo.employee_id, NULL, NULL,
               statement_timestamp(), statement_timestamp(), 'applied', 'baseline',
               json_agg(json_build_object('id', o.id, 'name', o.name, 'primary', eo.is_primary)
                        ORDER BY o.id), '{}'::json
        FROM employee_offices eo JOIN offices o ON o.id=eo.office_id AND o.organization_id=eo.organization_id
        GROUP BY eo.organization_id, eo.employee_id
    """)


def downgrade():
    op.drop_table("placement_changes")
    op.drop_index("uq_employee_primary_site", table_name="employee_offices")
