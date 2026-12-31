"""Keep Driver verification separate from payroll approval and preserve original trip evidence."""
import sqlalchemy as sa
from alembic import op

revision = "0078_driver_reviews"
down_revision = "0077_driver_trips"


def upgrade():
    table = "report_overtime_requests"
    op.add_column(table, sa.Column("verified_by", sa.Uuid(), sa.ForeignKey("users.id")))
    op.add_column(table, sa.Column("verified_at", sa.DateTime(timezone=True)))
    op.create_check_constraint("ck_ot_independent_verifier", table,
        "verified_by IS NULL OR (verified_by <> requested_by AND verified_by <> decided_by AND verified_at IS NOT NULL)")
    op.add_column("driver_trips", sa.Column("review", sa.JSON()))
    op.create_table("driver_corrections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("driver_trips.id"), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("proposed", sa.JSON(), nullable=False),
        sa.Column("proof", sa.LargeBinary(), nullable=False),
        sa.Column("decision", sa.JSON()))
    op.create_index("uq_pending_driver_correction", "driver_corrections", ["trip_id"],
                    unique=True, postgresql_where=sa.text("decision IS NULL"))


def downgrade():
    op.drop_table("driver_corrections")
    op.drop_column("driver_trips", "review")
    op.drop_constraint("ck_ot_independent_verifier", "report_overtime_requests", type_="check")
    op.drop_column("report_overtime_requests", "verified_at")
    op.drop_column("report_overtime_requests", "verified_by")
