"""Version-bound, single-use approval for critical operations."""
from alembic import op

revision = "0096_independent_review"
down_revision = "0095_security_reader"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE critical_approvals (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
            requester uuid NOT NULL REFERENCES users(id), reviewer uuid REFERENCES users(id),
            action varchar(64) NOT NULL, target varchar(160) NOT NULL, summary text NOT NULL,
            fingerprint varchar(64) NOT NULL, reviewer_version varchar(64),
            global_only boolean NOT NULL, state varchar(16) NOT NULL, expires_at timestamptz NOT NULL,
            CONSTRAINT ck_independent_reviewer CHECK (requester <> reviewer)
        )
    """)
    op.execute("CREATE INDEX ix_critical_approvals_organization_id ON critical_approvals(organization_id)")
    op.execute("""CREATE UNIQUE INDEX uq_active_approval ON critical_approvals
               (organization_id, requester, action, target) WHERE state IN ('pending','approved')""")


def downgrade():
    op.drop_table("critical_approvals")
