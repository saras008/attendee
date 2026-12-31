"""Preserve automatic Driver assignments at check-in."""
import sqlalchemy as sa
from alembic import op

revision = "0076_driver_duties"
down_revision = "0075_driver_registry"


def upgrade():
    op.create_table(
        "driver_duties",
        sa.Column("attendance_id", sa.Uuid(), sa.ForeignKey("attendance_records.id"), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("office_id", sa.Uuid(), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("workday", sa.Date(), nullable=False),
        sa.Column("work_mode", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("driver_duties")
