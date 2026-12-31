"""Android push registrations tied to a mobile login family."""

from alembic import op

revision = "0109_mobile_push"
down_revision = "0108_verified_build"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE mobile_push (
        binding_id uuid PRIMARY KEY REFERENCES personal_bindings(id) ON DELETE CASCADE,
        family_id uuid NOT NULL,
        token_digest varchar(64) UNIQUE NOT NULL,
        ciphertext bytea NOT NULL,
        registered_at timestamptz DEFAULT now() NOT NULL)""")
    op.execute("ALTER TABLE policy_notices ADD COLUMN push_after timestamptz")


def downgrade():
    op.execute("ALTER TABLE policy_notices DROP COLUMN push_after")
    op.execute("DROP TABLE mobile_push")
