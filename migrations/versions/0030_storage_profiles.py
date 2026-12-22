"""add superadmin-managed evidence storage profiles

Revision ID: 0030_storage_profiles
Revises: 0029_approval_command_levels
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0030_storage_profiles"
down_revision = "0029_approval_command_levels"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "storage_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("backend", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("bucket", sa.String(length=255), nullable=True),
        sa.Column("region", sa.String(length=100), nullable=True),
        sa.Column("endpoint_url", sa.String(length=500), nullable=True),
        sa.Column("credentials_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("credentials_nonce", sa.LargeBinary(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("backend IN ('local','s3')", name="ck_storage_profiles_backend"),
    )
    op.create_index(
        "uq_storage_profiles_single_active",
        "storage_profiles",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.add_column(
        "attendance_evidence_artifacts",
        sa.Column(
            "storage_profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("storage_profiles.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_attendance_evidence_artifacts_storage_profile_id",
        "attendance_evidence_artifacts",
        ["storage_profile_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_attendance_evidence_artifacts_storage_profile_id", table_name="attendance_evidence_artifacts")
    op.drop_column("attendance_evidence_artifacts", "storage_profile_id")
    op.drop_index("uq_storage_profiles_single_active", table_name="storage_profiles")
    op.drop_table("storage_profiles")
