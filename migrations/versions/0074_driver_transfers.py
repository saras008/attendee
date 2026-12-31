"""Dated Manpower to Driver transfers."""
import sqlalchemy as sa
from alembic import op

revision = "0074_driver_transfers"
down_revision = "0073_driver_location"


def upgrade():
    op.create_table(
        "driver_transfers",
        sa.Column("employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("driver_transfers")
