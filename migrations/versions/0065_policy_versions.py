"""Preserve legacy policy configuration and exclusive end dates for HR review."""
import sqlalchemy as sa
from alembic import op

revision = "0065_policy_versions"
down_revision = "0064_apk_risk"


def upgrade():
    op.create_table(
        "attendance_policy_versions",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("organization_id", sa.UUID(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", sa.UUID()),
        sa.Column("position_id", sa.UUID()),
        sa.Column("series_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("approval_status", sa.String(20), nullable=False),
        sa.Column("legacy", sa.Boolean(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),

        sa.UniqueConstraint("organization_id", "series_id", "version", name="uq_policy_series_version"),
        sa.ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        sa.ForeignKeyConstraint(["organization_id", "position_id"], ["positions.organization_id", "positions.id"]),
        sa.CheckConstraint("position_id IS NULL OR office_id IS NOT NULL", name="ck_policy_position_scope"),
        sa.CheckConstraint("version > 0", name="ck_policy_version_number"),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_policy_version_dates"),
        sa.CheckConstraint("legacy OR office_id IS NOT NULL OR effective_until IS NULL OR status = 'active'",
                        name="ck_policy_base_end"),
        sa.CheckConstraint("status IN ('draft','active','inactive','archived')", name="ck_policy_version_status"),
        sa.CheckConstraint("approval_status IN ('not_submitted','pending','approved','rejected','cancelled')",
                        name="ck_policy_version_approval"),
    )
    op.create_index("ix_policy_version_scope", "attendance_policy_versions",
                    ["organization_id", "office_id", "position_id"])
    op.execute("""
        INSERT INTO attendance_policy_versions
            (id, organization_id, office_id, series_id, version, code, name,
             effective_from, effective_until, status, approval_status, legacy,
             needs_review, rules, reason, created_at)
        SELECT id, organization_id, office_id, id, 1, code, name,
               effective_from, effective_until, status, 'not_submitted', true,
               true, to_jsonb(p) - ARRAY['id','organization_id','office_id','name',
                   'code','effective_from','effective_until','status','created_at','updated_at'],
               'Legacy migration', created_at
        FROM attendance_policies p
    """)


def downgrade():
    op.drop_table("attendance_policy_versions")
