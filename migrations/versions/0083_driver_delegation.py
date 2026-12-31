"""Time-bound delegation of Driver sign-off rights to a client member."""

import sqlalchemy as sa
from alembic import op

revision = "0083_driver_delegation"
down_revision = "0082_driver_outsourcing"


def upgrade():
    op.add_column("client_company_users", sa.Column("driver_delegation", sa.JSON()))


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS(SELECT FROM client_company_users WHERE driver_delegation IS NOT NULL)"
        )
    ):
        raise RuntimeError("Archive delegation data before downgrade")
    op.drop_column("client_company_users", "driver_delegation")
