"""Per-account options and temporary site attendance summaries."""

from alembic import op

revision = "0104_dashboard"
down_revision = "0103_mobile_revisions"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE dashboard_settings (
        user_id uuid REFERENCES users NOT NULL, organization_id uuid REFERENCES organizations NOT NULL,
        version integer NOT NULL, options json NOT NULL, PRIMARY KEY(user_id, organization_id))""")
    op.execute("""CREATE TABLE site_delegations (
        id uuid PRIMARY KEY, organization_id uuid REFERENCES organizations NOT NULL,
        office_id uuid REFERENCES offices NOT NULL, sender uuid REFERENCES users NOT NULL,
        recipient uuid REFERENCES users NOT NULL, reviewer uuid REFERENCES users,
        starts timestamptz NOT NULL, ends timestamptz NOT NULL, reason varchar(300) NOT NULL,
        revoked boolean NOT NULL, CHECK (starts < ends AND sender <> recipient),
        CHECK (reviewer NOT IN (sender,recipient)))""")
    op.create_index("ix_site_delegations_organization_id", "site_delegations", ["organization_id"])


def downgrade():
    op.drop_table("site_delegations")
    op.drop_table("dashboard_settings")
