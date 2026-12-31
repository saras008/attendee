"""Driver vehicle directory, private licenses and organization settings."""
import sqlalchemy as sa
from alembic import op

revision = "0075_driver_registry"
down_revision = "0074_driver_transfers"


def upgrade():
    op.add_column("organizations", sa.Column("driver_settings", sa.JSON()))
    op.create_table(
        "driver_vehicles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("plate", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("office_id", sa.Uuid(), sa.ForeignKey("offices.id")),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client_companies.id")),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("odometer", sa.Integer()),
        sa.Column("photo", sa.LargeBinary()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("organization_id", "plate", name="uq_driver_vehicle_plate"),
        sa.CheckConstraint("status IN ('active','maintenance','inactive','temporary')", name="ck_driver_vehicle_status"),
    )
    op.create_table(
        "driver_licenses",
        sa.Column("employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("license_class", sa.String(24), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=False),
        sa.Column("document", sa.LargeBinary(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_driver_licenses_organization_id", "driver_licenses", ["organization_id"])


def downgrade():
    op.drop_table("driver_licenses")
    op.drop_table("driver_vehicles")
    op.drop_column("organizations", "driver_settings")
