"""add region and PIC to offices for site and client management

Revision ID: 0019_site_client_profile
Revises: 0018_announcements
Create Date: 2026-12-05
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019_site_client_profile"
down_revision = "0018_announcements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("offices", sa.Column("region", sa.String(length=50), nullable=True))
    op.add_column("offices", sa.Column("pic_employee_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_offices_pic_employee",
        "offices",
        "employees",
        ["organization_id", "pic_employee_id"],
        ["organization_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_offices_pic_employee", "offices", type_="foreignkey")
    op.drop_column("offices", "pic_employee_id")
    op.drop_column("offices", "region")
