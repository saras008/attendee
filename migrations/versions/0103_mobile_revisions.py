"""Append-only mobile configuration snapshots."""
from alembic import op

revision = "0103_mobile_revisions"
down_revision = "0102_acting_manager"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE mobile_revisions (
            version bigserial PRIMARY KEY, scope varchar(120) NOT NULL,
            settings json NOT NULL, reason varchar(500) NOT NULL,
            actor uuid NOT NULL, restored_from bigint,
            activated_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.create_index("ix_mobile_revisions_scope", "mobile_revisions", ["scope"])


def downgrade():
    op.drop_table("mobile_revisions")
