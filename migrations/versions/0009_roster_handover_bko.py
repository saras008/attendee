"""roster posts, assignments, handovers, bko, checkout overrides

Revision ID: 0009_roster_handover_bko
Revises: 0008_device_binding_and_evidence
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0009_roster_handover_bko"
down_revision = "0008_device_binding_and_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roster_posts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("service_line", sa.String(50), nullable=False, server_default="security"),
        sa.Column("require_handover_for_checkout", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("office_id", "code", name="uq_roster_posts_office_code"),
        sa.CheckConstraint("status IN ('active','inactive','archived')", name="ck_roster_posts_status"),
        sa.CheckConstraint("service_line IN ('security','cleaning','manpower','other')", name="ck_roster_posts_service_line"),
    )
    op.create_index("ix_roster_posts_org", "roster_posts", ["organization_id"])
    op.create_index("ix_roster_posts_office", "roster_posts", ["office_id"])

    op.create_table(
        "roster_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("post_id", UUID(as_uuid=True), sa.ForeignKey("roster_posts.id"), nullable=False),
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("shift_id", UUID(as_uuid=True), sa.ForeignKey("shifts.id"), nullable=True),
        sa.Column("service_line", sa.String(50), nullable=False, server_default="security"),
        sa.Column("duty_date", sa.Date(), nullable=False),
        sa.Column("planned_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="assigned"),
        sa.Column("source", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("bko_assignment_id", UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('assigned','checked_in','checked_out','completed','missed','replaced','cancelled')", name="ck_roster_assignments_status"),
        sa.CheckConstraint("planned_end > planned_start", name="ck_roster_assignments_window"),
    )
    op.create_index("ix_roster_assignments_org", "roster_assignments", ["organization_id"])
    op.create_index("ix_roster_assignments_office", "roster_assignments", ["office_id"])
    op.create_index("ix_roster_assignments_post", "roster_assignments", ["post_id"])
    op.create_index("ix_roster_assignments_employee", "roster_assignments", ["employee_id"])
    op.create_index("ix_roster_assignments_duty_date", "roster_assignments", ["duty_date"])
    op.create_index("ix_roster_assignments_post_date", "roster_assignments", ["post_id", "duty_date"])
    op.create_index("ix_roster_assignments_office_date", "roster_assignments", ["office_id", "duty_date"])

    op.create_table(
        "bko_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("post_id", UUID(as_uuid=True), sa.ForeignKey("roster_posts.id"), nullable=False),
        sa.Column("replaces_employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("replacement_employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("shift_id", UUID(as_uuid=True), sa.ForeignKey("shifts.id"), nullable=True),
        sa.Column("duty_date", sa.Date(), nullable=False),
        sa.Column("planned_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("office_id", "idempotency_key", name="uq_bko_assignments_office_idem"),
        sa.CheckConstraint("status IN ('active','cancelled','completed')", name="ck_bko_assignments_status"),
        sa.CheckConstraint("planned_end > planned_start", name="ck_bko_assignments_window"),
    )
    op.create_index("ix_bko_assignments_org", "bko_assignments", ["organization_id"])
    op.create_index("ix_bko_assignments_office", "bko_assignments", ["office_id"])
    op.create_index("ix_bko_assignments_duty_date", "bko_assignments", ["duty_date"])

    op.create_table(
        "roster_handovers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("post_id", UUID(as_uuid=True), sa.ForeignKey("roster_posts.id"), nullable=False),
        sa.Column("outgoing_assignment_id", UUID(as_uuid=True), sa.ForeignKey("roster_assignments.id"), nullable=False),
        sa.Column("incoming_assignment_id", UUID(as_uuid=True), sa.ForeignKey("roster_assignments.id"), nullable=True),
        sa.Column("incoming_employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("override_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("override_role", sa.String(50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("metadata", JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("status IN ('pending','completed','overridden','cancelled')", name="ck_roster_handovers_status"),
    )
    op.create_index("ix_roster_handovers_org", "roster_handovers", ["organization_id"])
    op.create_index("ix_roster_handovers_office", "roster_handovers", ["office_id"])
    op.create_index("ix_roster_handovers_post", "roster_handovers", ["post_id"])
    op.create_index("ix_roster_handovers_outgoing", "roster_handovers", ["outgoing_assignment_id"])

    op.create_table(
        "checkout_overrides",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID(as_uuid=True), sa.ForeignKey("offices.id"), nullable=False),
        sa.Column("attendance_record_id", UUID(as_uuid=True), sa.ForeignKey("attendance_records.id"), nullable=False),
        sa.Column("employee_id", UUID(as_uuid=True), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("handover_id", UUID(as_uuid=True), sa.ForeignKey("roster_handovers.id"), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("override_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("override_role", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_checkout_overrides_org", "checkout_overrides", ["organization_id"])
    op.create_index("ix_checkout_overrides_record", "checkout_overrides", ["attendance_record_id"])


def downgrade() -> None:
    op.drop_index("ix_checkout_overrides_record", table_name="checkout_overrides")
    op.drop_index("ix_checkout_overrides_org", table_name="checkout_overrides")
    op.drop_table("checkout_overrides")
    op.drop_index("ix_roster_handovers_outgoing", table_name="roster_handovers")
    op.drop_index("ix_roster_handovers_post", table_name="roster_handovers")
    op.drop_index("ix_roster_handovers_office", table_name="roster_handovers")
    op.drop_index("ix_roster_handovers_org", table_name="roster_handovers")
    op.drop_table("roster_handovers")
    op.drop_index("ix_bko_assignments_duty_date", table_name="bko_assignments")
    op.drop_index("ix_bko_assignments_office", table_name="bko_assignments")
    op.drop_index("ix_bko_assignments_org", table_name="bko_assignments")
    op.drop_table("bko_assignments")
    op.drop_index("ix_roster_assignments_office_date", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_post_date", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_duty_date", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_employee", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_post", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_office", table_name="roster_assignments")
    op.drop_index("ix_roster_assignments_org", table_name="roster_assignments")
    op.drop_table("roster_assignments")
    op.drop_index("ix_roster_posts_office", table_name="roster_posts")
    op.drop_index("ix_roster_posts_org", table_name="roster_posts")
    op.drop_table("roster_posts")
