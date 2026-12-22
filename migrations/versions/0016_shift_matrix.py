"""add weekly shift matrix cells and office week publish state

Revision ID: 0016_shift_matrix
Revises: 0015_cleaning_service
Create Date: 2026-12-02
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_shift_matrix"
down_revision = "0015_cleaning_service"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_daily_shifts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("shift_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_daily_shifts_employee",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_employee_daily_shifts_shift",
        ),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id", name="pk_employee_daily_shifts"),
        sa.UniqueConstraint("employee_id", "work_date", name="uq_employee_daily_shifts_employee_date"),
    )
    op.create_index(
        "ix_employee_daily_shifts_org_work_date",
        "employee_daily_shifts",
        ["organization_id", "work_date"],
    )

    op.create_table(
        "shift_schedule_weeks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("office_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.CheckConstraint("status IN ('draft','published')", name="ck_shift_schedule_weeks_status"),
        sa.CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="ck_shift_schedule_weeks_monday"),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_shift_schedule_weeks_office",
        ),
        sa.ForeignKeyConstraint(["published_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id", name="pk_shift_schedule_weeks"),
        sa.UniqueConstraint(
            "organization_id", "office_id", "week_start", name="uq_shift_schedule_weeks_scope"
        ),
    )


def downgrade() -> None:
    op.drop_table("shift_schedule_weeks")
    op.drop_index("ix_employee_daily_shifts_org_work_date", table_name="employee_daily_shifts")
    op.drop_table("employee_daily_shifts")
