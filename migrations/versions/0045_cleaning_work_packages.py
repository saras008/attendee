"""Add floors and shared Cleaning work packages."""

import sqlalchemy as sa
from alembic import op

revision = "0045_cleaning_work_packages"
down_revision = "0044_user_last_login"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cleaning_areas", sa.Column("parent_area_id", sa.UUID()))
    op.add_column("cleaning_areas", sa.Column("is_floor", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("cleaning_areas", sa.Column("workers_required", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("cleaning_areas", sa.Column("inspection_required", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_foreign_key("fk_cleaning_area_parent", "cleaning_areas", "cleaning_areas",
                         ["organization_id", "office_id", "parent_area_id"], ["organization_id", "office_id", "id"])
    op.create_index("ix_cleaning_areas_parent", "cleaning_areas", ["parent_area_id"])
    op.add_column("cleaning_area_assignments", sa.Column("workers_required", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("cleaning_area_assignments", sa.Column("inspection_required", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "cleaning_package_members",
        sa.Column("assignment_id", sa.UUID(), sa.ForeignKey("cleaning_area_assignments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("roster_id", sa.UUID(), sa.ForeignKey("roster_assignments.id"), primary_key=True),
    )
    op.create_index("ix_cleaning_package_members_roster", "cleaning_package_members", ["roster_id"])


def downgrade():
    op.drop_table("cleaning_package_members")
    for column in ("workers_required", "inspection_required"):
        op.drop_column("cleaning_area_assignments", column)
    op.drop_constraint("fk_cleaning_area_parent", "cleaning_areas", type_="foreignkey")
    op.drop_index("ix_cleaning_areas_parent", table_name="cleaning_areas")
    for column in ("parent_area_id", "is_floor", "workers_required", "inspection_required"):
        op.drop_column("cleaning_areas", column)
