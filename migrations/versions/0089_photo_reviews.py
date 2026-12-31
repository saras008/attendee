"""Manual attendance proof requests."""
from alembic import op
import sqlalchemy as sa

revision = "0089_photo_reviews"
down_revision = "0088_photo_policy"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "photo_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), sa.ForeignKey("roster_assignments.id"), nullable=False),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("attendance_sessions.id"), nullable=False, unique=True),
        sa.Column("signature_verified", sa.Boolean(), nullable=False),
        sa.Column("proof_id", sa.String(100), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("record_id", sa.Uuid(), sa.ForeignKey("attendance_records.id")),
        sa.UniqueConstraint("organization_id", "employee_id", "proof_id", name="uq_photo_review_owner"),
    )


def downgrade():
    op.drop_table("photo_reviews")
