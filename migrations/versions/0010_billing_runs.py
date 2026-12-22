"""billing runs for man-days/sla approval and export

Revision ID: 0010_billing_runs
Revises: 0009_roster_handover_bko
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0010_billing_runs"
down_revision = "0009_roster_handover_bko"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "billing_runs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=True),
        sa.Column("service_line", sa.String(50), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("generated_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("summary", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("rows", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("filters", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_billing_runs_org_idem"),
        sa.CheckConstraint("period_end >= period_start", name="ck_billing_runs_period"),
        sa.CheckConstraint("status IN ('draft','pending_approval','approved','rejected')", name="ck_billing_runs_status"),
        sa.CheckConstraint("service_line IS NULL OR service_line IN ('security','cleaning','manpower','other')", name="ck_billing_runs_service_line"),
    )
    op.create_index("ix_billing_runs_org", "billing_runs", ["organization_id"])
    op.create_index("ix_billing_runs_office", "billing_runs", ["office_id"])
    op.create_index("ix_billing_runs_period", "billing_runs", ["period_start", "period_end"])
    op.create_index("ix_billing_runs_status", "billing_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_billing_runs_status", table_name="billing_runs")
    op.drop_index("ix_billing_runs_period", table_name="billing_runs")
    op.drop_index("ix_billing_runs_office", table_name="billing_runs")
    op.drop_index("ix_billing_runs_org", table_name="billing_runs")
    op.drop_table("billing_runs")
