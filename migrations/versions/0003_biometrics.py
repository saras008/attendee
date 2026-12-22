"""Face recognition and biometric identity verification.

Revision ID: 0003_biometrics
Revises: 0002_organization_employee
Create Date: 2026-11-26
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_biometrics"
down_revision = "0002_organization_employee"
branch_labels = None
depends_on = None


UUID = postgresql.UUID(as_uuid=True)


def _timestamps():
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    ]


def upgrade() -> None:
    op.create_table(
        "biometric_profiles",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("enrollment_status", sa.String(30), nullable=False, server_default="not_enrolled"),
        sa.Column("active_template_id", UUID),
        *_timestamps(),
        sa.UniqueConstraint("organization_id", "employee_id", name="uq_biometric_profiles_employee"),
        sa.UniqueConstraint("organization_id", "id", name="uq_biometric_profiles_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_biometric_profiles_employee",
        ),
        sa.CheckConstraint("status IN ('active','revoked')", name="ck_biometric_profiles_status"),
        sa.CheckConstraint(
            "enrollment_status IN "
            "('not_enrolled','captured','pending_approval','enrolled','rejected','revoked')",
            name="ck_biometric_profiles_enrollment_status",
        ),
    )
    op.create_index("ix_biometric_profiles_organization_id", "biometric_profiles", ["organization_id"])
    op.create_index("ix_biometric_profiles_employee_id", "biometric_profiles", ["employee_id"])

    op.create_table(
        "biometric_templates",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column(
            "biometric_profile_id",
            UUID,
            sa.ForeignKey("biometric_profiles.id"),
            nullable=False,
        ),
        sa.Column("encrypted_embedding", sa.LargeBinary, nullable=False),
        sa.Column("embedding_nonce", sa.LargeBinary, nullable=False),
        sa.Column("encryption_key_version", sa.String(50), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("embedding_dimension", sa.Integer, nullable=False),
        sa.Column("template_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("quality_score", sa.Float),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "id", name="uq_biometric_templates_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_biometric_templates_employee",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "biometric_profile_id"],
            ["biometric_profiles.organization_id", "biometric_profiles.id"],
            name="fk_biometric_templates_profile",
        ),
        sa.CheckConstraint(
            "template_status IN ('pending','active','revoked','expired')",
            name="ck_biometric_templates_status",
        ),
    )
    op.create_index("ix_biometric_templates_organization_id", "biometric_templates", ["organization_id"])
    op.create_index("ix_biometric_templates_employee_id", "biometric_templates", ["employee_id"])
    op.create_index("ix_biometric_templates_biometric_profile_id", "biometric_templates", ["biometric_profile_id"])
    op.create_index(
        "uq_biometric_templates_active_employee",
        "biometric_templates",
        ["employee_id"],
        unique=True,
        postgresql_where=sa.text("template_status = 'active'"),
    )
    op.create_index(
        "ix_biometric_templates_org_status",
        "biometric_templates",
        ["organization_id", "template_status"],
    )

    op.create_table(
        "face_enrollment_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("initiated_by", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session_token_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("nonce_hash", sa.String(64), nullable=False),
        sa.Column("challenge_hash", sa.String(64)),
        sa.Column("challenge_type", sa.String(50)),
        sa.Column("challenge_expires_at", sa.DateTime(timezone=True)),
        sa.Column("challenge_consumed_at", sa.DateTime(timezone=True)),
        sa.Column("submitted_template_id", UUID),
        sa.Column(
            "status",
            sa.String(30),
            nullable=False,
            server_default="awaiting_capture",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "id", name="uq_face_enrollment_sessions_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_face_enrollment_sessions_employee",
        ),
        sa.CheckConstraint(
            "status IN "
            "('awaiting_capture','captured','submitted','pending_approval',"
            "'approved','rejected','expired','consumed')",
            name="ck_face_enrollment_sessions_status",
        ),
    )
    op.create_index(
        "ix_face_enrollment_sessions_organization_id", "face_enrollment_sessions", ["organization_id"]
    )
    op.create_index("ix_face_enrollment_sessions_employee_id", "face_enrollment_sessions", ["employee_id"])
    op.create_index("ix_face_enrollment_sessions_initiated_by", "face_enrollment_sessions", ["initiated_by"])
    op.create_index(
        "ix_face_enrollment_sessions_org_status",
        "face_enrollment_sessions",
        ["organization_id", "status"],
    )

    op.create_table(
        "face_enrollment_attempts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column(
            "session_id",
            UUID,
            sa.ForeignKey("face_enrollment_sessions.id"),
            nullable=False,
        ),
        sa.Column("template_id", UUID),
        sa.Column("face_detection_status", sa.String(20), nullable=False),
        sa.Column("quality_status", sa.String(20), nullable=False),
        sa.Column("liveness_status", sa.String(20), nullable=False),
        sa.Column("quality_score", sa.Float),
        sa.Column("liveness_score", sa.Float),
        sa.Column("rejection_reason", sa.String(255)),
        sa.Column("model_version", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("organization_id", "id", name="uq_face_enrollment_attempts_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_face_enrollment_attempts_employee",
        ),
        sa.CheckConstraint(
            "face_detection_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_detection",
        ),
        sa.CheckConstraint(
            "quality_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_quality",
        ),
        sa.CheckConstraint(
            "liveness_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_liveness",
        ),
    )
    op.create_index(
        "ix_face_enrollment_attempts_organization_id", "face_enrollment_attempts", ["organization_id"]
    )
    op.create_index("ix_face_enrollment_attempts_employee_id", "face_enrollment_attempts", ["employee_id"])
    op.create_index("ix_face_enrollment_attempts_session_id", "face_enrollment_attempts", ["session_id"])

    op.create_table(
        "biometric_verification_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("session_token_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("nonce_hash", sa.String(64), nullable=False),
        sa.Column("challenge_hash", sa.String(64)),
        sa.Column("challenge_type", sa.String(50)),
        sa.Column("challenge_expires_at", sa.DateTime(timezone=True)),
        sa.Column("challenge_consumed_at", sa.DateTime(timezone=True)),
        sa.Column("template_id", UUID),
        sa.Column("status", sa.String(20), nullable=False, server_default="awaiting_capture"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "id", name="uq_verification_sessions_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_verification_sessions_employee",
        ),
        sa.CheckConstraint(
            "status IN ('awaiting_capture','consumed','expired')",
            name="ck_verification_sessions_status",
        ),
    )
    op.create_index(
        "ix_biometric_verification_sessions_organization_id",
        "biometric_verification_sessions",
        ["organization_id"],
    )
    op.create_index(
        "ix_biometric_verification_sessions_employee_id",
        "biometric_verification_sessions",
        ["employee_id"],
    )

    op.create_table(
        "biometric_verification_attempts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID, sa.ForeignKey("employees.id"), nullable=False),
        sa.Column(
            "verification_session_id",
            UUID,
            sa.ForeignKey("biometric_verification_sessions.id"),
        ),
        sa.Column("verification_status", sa.String(20), nullable=False),
        sa.Column("similarity_score", sa.Float),
        sa.Column("liveness_status", sa.String(20), nullable=False),
        sa.Column("liveness_score", sa.Float),
        sa.Column("model_version", sa.String(100)),
        sa.Column("rejection_reason", sa.String(255)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("organization_id", "id", name="uq_verification_attempts_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_verification_attempts_employee",
        ),
        sa.CheckConstraint(
            "verification_status IN ('verified','rejected','review_required')",
            name="ck_verification_attempts_status",
        ),
    )
    op.create_index(
        "ix_biometric_verification_attempts_organization_id",
        "biometric_verification_attempts",
        ["organization_id"],
    )
    op.create_index(
        "ix_biometric_verification_attempts_employee_id",
        "biometric_verification_attempts",
        ["employee_id"],
    )
    op.create_index(
        "ix_verification_attempts_org_created",
        "biometric_verification_attempts",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "biometric_audit_logs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", UUID),
        sa.Column("actor_user_id", UUID),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_id", UUID),
        sa.Column("result", sa.String(20), nullable=False),
        sa.Column("metadata", sa.JSON, nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("result IN ('success','failure','review')", name="ck_biometric_audit_result"),
    )
    op.create_index(
        "ix_biometric_audit_logs_organization_id", "biometric_audit_logs", ["organization_id"]
    )
    op.create_index(
        "ix_biometric_audit_logs_org_created",
        "biometric_audit_logs",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "biometric_model_catalog",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("version", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("license_name", sa.String(100), nullable=False),
        sa.Column("embedding_dimension", sa.Integer),
        sa.Column("status", sa.String(20), nullable=False, server_default="available"),
        sa.Column(
            "calibration_status",
            sa.String(20),
            nullable=False,
            server_default="not_calibrated",
        ),
        sa.Column("checksum", sa.String(128)),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("name", "version", "kind", name="uq_biometric_model_catalog_identity"),
        sa.CheckConstraint(
            "kind IN ('detector','recognizer','liveness')", name="ck_biometric_model_kind"
        ),
        sa.CheckConstraint(
            "status IN ('available','active','retired')", name="ck_biometric_model_status"
        ),
    )
    op.execute(
        """
        INSERT INTO biometric_model_catalog
            (name, version, kind, license_name, embedding_dimension, status, calibration_status)
        VALUES
            ('YuNet', '2023mar', 'detector', 'Apache-2.0', NULL, 'active', 'not_calibrated'),
            ('ArcFace-LResNet100E-IR-int8', 'onnx-model-zoo-2023', 'recognizer',
             'Apache-2.0', 512, 'active', 'not_calibrated'),
            ('active_challenge_passive', '1', 'liveness', 'project-code',
             NULL, 'active', 'not_calibrated')
        ON CONFLICT (name, version, kind) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_table("biometric_model_catalog")
    op.drop_table("biometric_audit_logs")
    op.drop_table("biometric_verification_attempts")
    op.drop_table("biometric_verification_sessions")
    op.drop_table("face_enrollment_attempts")
    op.drop_table("face_enrollment_sessions")
    op.drop_table("biometric_templates")
    op.drop_table("biometric_profiles")
