"""An employee renewal cannot replace an HR verified license."""

import sqlalchemy as sa
from alembic import op

revision = "0084_driver_license_review"
down_revision = "0083_driver_delegation"


def upgrade():
    op.add_column("driver_licenses", sa.Column("renewal", sa.LargeBinary()))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT FROM driver_licenses WHERE renewal IS NOT NULL)")
    ):
        raise RuntimeError("Resolve pending renewals before downgrade")
    op.drop_column("driver_licenses", "renewal")
