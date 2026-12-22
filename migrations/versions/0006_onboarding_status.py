"""add onboarding employment status

Revision ID: 0006_onboarding_status
Revises: 0005_saved_views_and_search
Create Date: 2026-11-29
"""
from alembic import op

revision = "0006_onboarding_status"
down_revision = "0005_saved_views_and_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_employees_employment_status", "employees", type_="check")
    op.create_check_constraint(
        "ck_employees_employment_status",
        "employees",
        "employment_status IN ('active','onboarding','on_leave','terminated')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_employees_employment_status", "employees", type_="check")
    op.create_check_constraint(
        "ck_employees_employment_status",
        "employees",
        "employment_status IN ('active','on_leave','terminated')",
    )
