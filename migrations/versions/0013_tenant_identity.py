"""tenant identity fields for white-label mobile header

Revision ID: 0013_tenant_identity
Revises: 0012_sos_lifecycle
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_tenant_identity"
down_revision = "0012_sos_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("service_type", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_organizations_service_type",
        "organizations",
        "service_type IS NULL OR service_type IN ('security','cleaning','manpower')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_organizations_service_type", "organizations", type_="check")
    op.drop_column("organizations", "service_type")
