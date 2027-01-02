"""Site-scoped operational notification outbox and external channel allowlists."""

from alembic import op

revision = "0118_operations_notify"
down_revision = "0117_operations_cases"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE operations_channels (
        office_id uuid NOT NULL, organization_id uuid NOT NULL,
        channel varchar(10) NOT NULL CHECK(channel in ('email','whatsapp','deputy')),
        enabled boolean NOT NULL, recipients json NOT NULL, version integer NOT NULL,
        PRIMARY KEY(office_id,channel),
        FOREIGN KEY(organization_id,office_id) REFERENCES offices(organization_id,id)
    )""")
    op.execute("""CREATE TABLE operations_deliveries (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL, office_id uuid NOT NULL,
        recipient uuid NOT NULL, kind varchar(10) NOT NULL CHECK(kind in ('case','digest')),
        resource_id uuid NOT NULL, occurrence varchar(128) NOT NULL, urgent boolean NOT NULL,
        channel varchar(10) NOT NULL CHECK(channel in ('email','whatsapp','push','dashboard')),
        state varchar(10) NOT NULL CHECK(state in ('queued','sent','failed','cancelled','blocked')),
        attempts integer NOT NULL, reason varchar(30), due timestamptz NOT NULL DEFAULT now(),
        created_at timestamptz NOT NULL DEFAULT now(), rule_version integer,
        FOREIGN KEY(organization_id,office_id) REFERENCES offices(organization_id,id),
        FOREIGN KEY(organization_id,recipient) REFERENCES users(organization_id,id),
        UNIQUE(office_id,kind,resource_id,occurrence,recipient,channel)
    )""")
    op.create_index("ix_operations_queue", "operations_deliveries", ["state", "due"])
    op.create_index(
        "ix_operations_feed", "operations_deliveries", ["office_id", "recipient", "created_at"]
    )


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT FROM operations_deliveries) OR EXISTS(SELECT FROM operations_channels)
      THEN RAISE EXCEPTION 'Preserve notification records before downgrading'; END IF;
    END $$""")
    op.drop_table("operations_deliveries")
    op.drop_table("operations_channels")
