"""Persist Cleaning area templates and weekly area patterns."""

import sqlalchemy as sa
from alembic import op

revision = "0046_cleaning_planning"
down_revision = "0045_cleaning_work_packages"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("cleaning_area_templates", "cleaning_week_patterns"):
        columns = [
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column("organization_id", sa.UUID(), sa.ForeignKey("organizations.id"), nullable=False),
            sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("items", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        ]
        if table == "cleaning_week_patterns":
            columns.extend([
                sa.Column("office_id", sa.UUID(), nullable=False),
                sa.Column("last_run", sa.JSON()),
                sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
                sa.ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"],
                                        name="fk_cleaning_week_patterns_office"),
            ])
        else:
            columns.append(sa.Column("category", sa.String(80)))
        op.create_table(table, *columns)
        op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
    op.create_index("ix_cleaning_week_patterns_office_id", "cleaning_week_patterns", ["office_id"])
    op.create_table(
        "cleaning_week_pattern_runs",
        sa.Column("pattern_id", sa.UUID(), sa.ForeignKey("cleaning_week_patterns.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("week_start", sa.Date(), primary_key=True),
        sa.Column("result", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("cleaning_week_pattern_runs")
    op.drop_table("cleaning_week_patterns")
    op.drop_table("cleaning_area_templates")
