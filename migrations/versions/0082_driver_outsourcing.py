"""Opt-in outsourcing. Existing tenants keep their legacy workflow."""

import sqlalchemy as sa
from alembic import op

revision = "0082_driver_outsourcing"
down_revision = "0081_driver_placements"


def upgrade():
    op.add_column(
        "organizations",
        sa.Column("driver_outsourcing", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("client_service_contracts", sa.Column("driver_policies", sa.JSON()))
    op.add_column("attendance_records", sa.Column("driver_activities", sa.JSON()))
    op.create_table(
        "driver_files",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("organization_id", sa.UUID(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column(
            "contract_id", sa.UUID(), sa.ForeignKey("client_service_contracts.id"), nullable=False
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_driver_files_contract_id", "driver_files", ["contract_id"])


def downgrade():
    if op.get_bind().scalar(
        sa.text("""SELECT EXISTS(SELECT FROM organizations WHERE driver_outsourcing)
        OR EXISTS(SELECT FROM client_service_contracts WHERE driver_policies IS NOT NULL)
        OR EXISTS(SELECT FROM attendance_records WHERE driver_activities IS NOT NULL)
        OR EXISTS(SELECT FROM driver_files)""")
    ):
        raise RuntimeError("Archive outsourcing records before downgrade")
    op.drop_table("driver_files")
    op.drop_column("attendance_records", "driver_activities")
    op.drop_column("client_service_contracts", "driver_policies")
    op.drop_column("organizations", "driver_outsourcing")
