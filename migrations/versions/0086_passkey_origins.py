"""Keep the original Passkey and isolate additional portal credentials."""
from alembic import op
import sqlalchemy as sa

revision = "0086_passkey_origins"
down_revision = "0085_web_factors"


def upgrade():
    op.add_column("security_profiles", sa.Column("credential_origin", sa.String(300)))
    op.add_column("security_profiles", sa.Column("additional_keys", sa.JSON()))
    op.add_column("security_profiles", sa.Column("enrollment_origin", sa.String(300)))


def downgrade():
    for name in ("enrollment_origin", "additional_keys", "credential_origin"):
        op.drop_column("security_profiles", name)
