"""visitor log

Revision ID: 0027_visitor_logs
Revises: 0026_performance_indexes
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from app.security.rls import apply_rls

revision = "0027_visitor_logs"
down_revision = "0026_performance_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visitor_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("visitor_name", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(50)),
        sa.Column("company", sa.String(150)),
        sa.Column("purpose", sa.String(500), nullable=False),
        sa.Column("host_employee_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employees.id")),
        sa.Column("note", sa.Text()),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("checked_out_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
    )
    op.create_index("ix_visitor_logs_organization_id", "visitor_logs", ["organization_id"])
    op.create_index("ix_visitor_logs_office_id", "visitor_logs", ["office_id"])
    op.create_index("ix_visitor_logs_host_employee_id", "visitor_logs", ["host_employee_id"])
    op.create_index("ix_visitor_logs_checked_in_at", "visitor_logs", ["checked_in_at"])
    apply_rls(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_visitor_logs_checked_in_at", table_name="visitor_logs")
    op.drop_index("ix_visitor_logs_host_employee_id", table_name="visitor_logs")
    op.drop_index("ix_visitor_logs_office_id", table_name="visitor_logs")
    op.drop_index("ix_visitor_logs_organization_id", table_name="visitor_logs")
    op.drop_table("visitor_logs")
