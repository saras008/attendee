"""enable tenant RLS for non-owner reporting access

Revision ID: 0025_tenant_rls
Revises: 0024_nullable_gps_for_retention
Create Date: 2026-12-07
"""

from alembic import op

from app.security.rls import apply_rls, disable_rls

revision = "0025_tenant_rls"
down_revision = "0024_nullable_gps_for_retention"
branch_labels = None
depends_on = None


def upgrade() -> None:
    apply_rls(op.get_bind())


def downgrade() -> None:
    disable_rls(op.get_bind())
