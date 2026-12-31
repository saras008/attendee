"""Encrypted authenticator seeds and single-use recovery codes."""
import sqlalchemy as sa
from alembic import op

revision = "0085_web_factors"
down_revision = "0084_driver_license_review"


def upgrade():
    op.add_column("security_profiles", sa.Column("totp_seed", sa.LargeBinary()))
    op.add_column("security_profiles", sa.Column("totp_counter", sa.BigInteger()))
    op.add_column("security_profiles", sa.Column("recovery_hashes", sa.JSON()))


def downgrade():
    for column in ("recovery_hashes", "totp_counter", "totp_seed"):
        op.drop_column("security_profiles", column)
