"""Tenant-bound internal support history."""

from alembic import op

revision = "0105_support"
down_revision = "0104_dashboard"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE support_tickets (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations,
        reporter uuid NOT NULL REFERENCES users, owner uuid REFERENCES users,
        category varchar(32) NOT NULL, app_version varchar(40), priority varchar(12) NOT NULL,
        status varchar(16) NOT NULL CHECK(status IN ('new','assigned','processing','waiting','resolved','reopened')),
        revision integer NOT NULL, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL,
        resolved_at timestamptz, UNIQUE (organization_id,id))""")
    op.create_index("ix_support_queue", "support_tickets", ["organization_id", "updated_at"])
    op.execute("""CREATE TABLE support_events (
        organization_id uuid NOT NULL, ticket_id uuid NOT NULL, revision integer NOT NULL,
        actor uuid NOT NULL REFERENCES users, request_id uuid NOT NULL, fingerprint varchar(64) NOT NULL,
        message text NOT NULL, status varchar(16) NOT NULL, priority varchar(12) NOT NULL,
        created_at timestamptz NOT NULL, PRIMARY KEY(ticket_id,revision),
        FOREIGN KEY(organization_id,ticket_id) REFERENCES support_tickets(organization_id,id),
        UNIQUE(organization_id,actor,request_id))""")


def downgrade():
    op.drop_table("support_events")
    op.drop_table("support_tickets")
