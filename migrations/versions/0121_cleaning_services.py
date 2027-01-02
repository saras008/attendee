"""Separate cleaning runs while retaining the shared roster and package."""

from alembic import op

revision = "0121_cleaning_services"
down_revision = "0120_security_services"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE cleaning_areas ADD COLUMN qr_policy json")
    op.execute("""CREATE TABLE cleaning_supplies(
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, office_id uuid NOT NULL,
        name varchar(120) NOT NULL, unit varchar(24) NOT NULL, equipment boolean NOT NULL,
        stock integer NOT NULL, minimum integer NOT NULL, condition varchar(20) NOT NULL,
        CHECK(stock>=0 AND minimum>=0), UNIQUE(office_id,name), UNIQUE(organization_id,office_id,id),
        FOREIGN KEY(organization_id,office_id) REFERENCES offices(organization_id,id)
    )""")
    op.execute("""CREATE TABLE cleaning_supply_events(
        organization_id uuid NOT NULL, office_id uuid NOT NULL, key uuid NOT NULL,
        supply_id uuid NOT NULL, actor_id uuid NOT NULL REFERENCES users(id),
        action varchar(20) NOT NULL, quantity integer NOT NULL, balance integer NOT NULL,
        note varchar(400), created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(office_id,key),
        FOREIGN KEY(organization_id,office_id,supply_id) REFERENCES cleaning_supplies(organization_id,office_id,id)
    )""")
    op.execute("""ALTER TABLE cleaning_area_assignments
        ADD COLUMN occurrence integer NOT NULL DEFAULT 0,
        ADD COLUMN run_group uuid, ADD COLUMN rubric json,
        DROP CONSTRAINT uq_cleaning_area_assignments_roster_area,
        ADD CONSTRAINT uq_cleaning_run UNIQUE(roster_assignment_id,cleaning_area_id,occurrence)""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT FROM cleaning_areas WHERE qr_policy IS NOT NULL) OR EXISTS(SELECT FROM cleaning_supplies) OR EXISTS (SELECT FROM cleaning_area_assignments WHERE run_group IS NOT NULL OR rubric IS NOT NULL)
        THEN RAISE EXCEPTION 'Preserve cleaning runs before downgrade'; END IF;
    END $$""")
    op.execute("""ALTER TABLE cleaning_area_assignments
        DROP CONSTRAINT uq_cleaning_run,
        DROP COLUMN occurrence, DROP COLUMN run_group, DROP COLUMN rubric,
        ADD CONSTRAINT uq_cleaning_area_assignments_roster_area UNIQUE(roster_assignment_id,cleaning_area_id)""")
    op.execute("ALTER TABLE cleaning_areas DROP COLUMN qr_policy")
    op.drop_table("cleaning_supply_events")
    op.drop_table("cleaning_supplies")
