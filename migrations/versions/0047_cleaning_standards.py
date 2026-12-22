"""Version Cleaning standards and schedule site adoption."""

import sqlalchemy as sa
from alembic import op

revision = "0047_cleaning_standards"
down_revision = "0046_cleaning_planning"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cleaning_standard_versions",
        sa.Column("template_id", sa.UUID(), sa.ForeignKey("cleaning_area_templates.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute("""INSERT INTO cleaning_standard_versions (template_id, version, items, created_by, created_at)
                  SELECT id, 1, items, created_by, created_at FROM cleaning_area_templates""")
    op.create_table(
        "cleaning_standard_rollouts",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("office_id", sa.UUID(), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="scheduled"),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("baseline", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["template_id", "version"], ["cleaning_standard_versions.template_id", "cleaning_standard_versions.version"],
                                name="fk_cleaning_rollout_version"),
    )
    op.create_index("ix_cleaning_rollout_office_date", "cleaning_standard_rollouts", ["office_id", "effective_date"])
    op.create_index("uq_cleaning_rollout_scheduled", "cleaning_standard_rollouts", ["office_id", "template_id"], unique=True,
                    postgresql_where=sa.text("status = 'scheduled'"))
    for table in ("cleaning_areas", "cleaning_area_assignments"):
        op.add_column(table, sa.Column("standard_rollout_id", sa.UUID(), sa.ForeignKey("cleaning_standard_rollouts.id")))


def downgrade():
    for table in ("cleaning_area_assignments", "cleaning_areas"):
        op.drop_column(table, "standard_rollout_id")
    op.drop_table("cleaning_standard_rollouts")
    op.drop_table("cleaning_standard_versions")
