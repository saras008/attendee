import base64
import json
import re
from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.production import validate_origin, validate_process
from app.core.timezones import DEFAULT_TIMEZONE

# Only reviewed release references belong here. Ticket 14 has no signed report yet.
APPROVED_BIOMETRIC_RELEASES: frozenset[str] = frozenset()


class Settings(BaseSettings):
    backup_users: set[UUID] = Field(default_factory=set, repr=False)
    support_handlers: dict[UUID, set[UUID]] = Field(default_factory=dict, repr=False)
    support_writes_enabled: bool = True
    privacy_officers: set[UUID] = Field(default_factory=set, repr=False)
    backup_workers: int = Field(2, ge=1, le=32)
    backup_org_workers: int = Field(1, ge=1)
    backup_queue: int = Field(5, ge=1)
    backup_parallel: int = Field(5, ge=1, le=32)
    backup_retries: int = Field(3, ge=0, le=8)
    backup_part_bytes: int = Field(250_000_000, ge=1_000_000, le=250_000_000)
    backup_total_bytes: int = Field(5_000_000_000, ge=1_000_000, le=5_000_000_000)
    backup_days: int = Field(7, ge=1, le=7)
    photo_workers: int = Field(default=2, ge=1)
    photo_org_workers: int = Field(default=1, ge=1)
    photo_queue: int = Field(default=5, ge=1)
    photo_parallel: int = Field(default=5, ge=1)
    photo_retries: int = Field(default=3, ge=0, le=8)
    photo_pdf_people: int = Field(default=25, ge=1, le=50)
    photo_export_key: str = Field(default="", repr=False)
    photo_verify_url: str = ""

    @property
    def photo_verify_configured(self) -> bool:
        return self.photo_verify_url.startswith("https://") or (
            self.app_env == "development"
            and self.photo_verify_url == "http://localhost:3000/api/backend/reports/photos/verify"
        )

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    cluster_node: Literal["primary", "secondary"] | None = None
    cluster_release: str = ""
    db_tls_ca_b64: str = Field(default="", repr=False)
    app_name: str = "Smart Attendance API"
    receipt_standby: str = ""
    app_env: str = "development"
    app_process: Literal["api", "migration", "worker", "monitor", "dashboard_staging"] | None = None
    api_v1_prefix: str = "/api/v1"
    secret_key: str | None = Field(default=None, repr=False)
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    database_url: str = Field(repr=False)
    redis_url: str = Field(default="", repr=False)
    dashboard_cache_ttl_seconds: int = Field(default=0, ge=0, le=5)
    cors_origins: str = "http://localhost:3000"
    bootstrap_admin_email: str = "admin@example.com"
    bootstrap_admin_password: str | None = Field(default=None, repr=False)
    bootstrap_admin_name: str = "System Administrator"
    default_geofence_radius_meters: int = 100
    selfie_retention_policy: str = "not_configured"
    preview_pages_enabled: bool = False
    client_portal_enabled: bool | None = None
    client_portal_pilot_ids: set[UUID] = Field(default_factory=set, repr=False)
    driver_outsourcing_pilot_ids: set[UUID] = Field(default_factory=set, repr=False)
    roster_enabled: bool | None = None
    billing_enabled: bool | None = None
    client_complaints_enabled: bool | None = None
    client_requests_enabled: bool | None = None
    client_documents_enabled: bool | None = None
    image_compression_enabled: bool = True

    # Phase 2
    rate_limit_enabled: bool = True
    login_rate_limit_max: int = 10
    login_rate_limit_window_seconds: int = 60
    import_rate_limit_max: int = 5
    import_rate_limit_window_seconds: int = 60
    max_upload_size_mb: int = 2
    max_import_rows: int = 1000

    # Phase 3 - biometrics
    biometric_enabled: bool = False
    biometric_release_ref: str = ""
    biometric_encryption_keys_json: str = Field(default="{}", repr=False)
    biometric_active_key_version: str = "v1"
    biometric_detector_model_path: str = "models/face_detection_yunet_2023mar.onnx"
    biometric_recognizer_model_path: str = "models/arcfaceresnet100-11-int8.onnx"
    biometric_require_onnx_models: bool = False
    biometric_detection_model_name: str = "YuNet"
    biometric_detection_model_version: str = "2023mar"
    biometric_recognition_model_name: str = "ArcFace-LResNet100E-IR-int8"
    biometric_recognition_model_version: str = "onnx-model-zoo-2023"
    biometric_embedding_dimension: int = 512
    biometric_similarity_threshold: float = Field(0.30, gt=0, le=1)
    biometric_threshold_calibrated: bool = False
    biometric_session_ttl_seconds: int = 300
    biometric_challenge_ttl_seconds: int = 90
    biometric_approval_required: bool = True
    biometric_self_enrollment_enabled: bool = False
    biometric_max_frames: int = 5
    biometric_min_face_pixels: int = 80
    biometric_detection_confidence_threshold: float = 0.60
    biometric_min_quality_score: float = 0.55
    biometric_max_image_dimension: int = 2048
    biometric_min_blur_variance: float = 50.0
    biometric_min_brightness: float = 45.0
    biometric_max_brightness: float = 220.0
    biometric_min_contrast: float = 25.0
    biometric_min_liveness_score: float = Field(0.55, gt=0, le=1)
    biometric_liveness_method: str = "active_challenge_passive"
    biometric_rate_limit_max: int = 20
    biometric_rate_limit_window_seconds: int = 60
    biometric_inference_concurrency: int = 4
    biometric_isolated_threads: bool = False
    biometric_expose_similarity_score: bool = False

    # Phase 4 - attendance
    attendance_session_ttl_seconds: int = 600
    attendance_rate_limit_max: int = 30
    attendance_rate_limit_window_seconds: int = 60
    attendance_max_sync_items: int = 50
    attendance_max_gps_accuracy_meters: float = 50.0
    attendance_max_clock_skew_seconds: int = 300
    attendance_offline_window_minutes: int = 1440
    attendance_default_timezone: str = DEFAULT_TIMEZONE

    # Phase 7 - device binding & attendance evidence (additive, feature-flagged)
    device_web_bff_key: str | None = Field(default=None, min_length=32, repr=False)
    web_mfa_enabled: bool = False
    web_mfa_extra_origin: str | None = None
    web_mfa_origin: str = "http://localhost:3000"
    policy_publication_orgs: list[str] | None = None
    fcm_project: str = ""
    fcm_token_key: str = Field(default="", repr=False)
    fcm_access_token_file: str = ""
    policy_push_url: str = ""
    policy_push_token: str = Field(default="", repr=False)
    device_notifications_enabled: bool = False
    device_smtp_host: str = ""
    device_smtp_port: int = 465
    device_smtp_from: str = ""
    device_smtp_username: str = ""
    device_smtp_password: str = Field(default="", repr=False)
    play_integrity_access_token_file: str = ""
    apk_security_mode: Literal["off", "observe", "enforce"] = "off"
    apk_signer_sha256: str = ""
    apk_artifact_sha256: str = ""
    mobile_recovery_verified_build: int = Field(default=0, ge=0)
    apk_min_version_code: int = Field(default=1, ge=1)
    apk_attestation_roots_file: str = ""
    apk_revocations_file: str = ""
    apk_revocations_max_age_seconds: int = Field(default=86400, ge=60, le=86400)
    device_migration_cohorts: dict[UUID, dict[UUID, AwareDatetime]] = Field(default_factory=dict, repr=False)
    device_proofs_enabled: bool = False
    device_registration_enabled: bool = False
    device_replacement_enabled: bool = False
    device_binding_required: bool = False
    device_binding_enforce_on_refresh: bool = False
    attendance_clarification_days: int = Field(default=30, ge=1, le=365)
    attendance_evidence_enabled: bool = False
    attendance_evidence_storage_backend: Literal["local", "s3"] = "local"
    attendance_evidence_local_dir: str = "./storage/attendance-evidence"
    attendance_evidence_s3_bucket: str | None = None
    attendance_evidence_s3_prefix: str = "attendance-evidence"
    attendance_evidence_s3_region: str | None = None
    attendance_evidence_s3_endpoint_url: str | None = None
    attendance_evidence_s3_access_key_id: str | None = Field(default=None, repr=False)
    attendance_evidence_s3_secret_access_key: str | None = Field(default=None, repr=False)
    attendance_evidence_signed_url_ttl_seconds: int = 300
    attendance_evidence_retention_days: int = Field(default=90, gt=0, le=90)
    attendance_evidence_access_roles: str = "super_admin,hr_admin,office_admin,auditor"
    cleaning_photo_retention_days: int | None = Field(default=None, gt=0, le=3650)
    patrol_photo_retention_days: int | None = Field(default=None, gt=0, le=3650)
    issue_photo_retention_days: int | None = Field(default=None, gt=0, le=3650)
    direct_upload_orphan_grace_hours: int = Field(default=720, ge=1, le=720)

    @field_validator("cleaning_photo_retention_days", "patrol_photo_retention_days", "issue_photo_retention_days",
                     mode="before")
    @classmethod
    def optional_photo_retention(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    # Base64-encoded 32-byte AES key that encrypts S3 credentials saved from the superadmin dashboard.
    driver_document_key: str | None = Field(default=None, repr=False)
    storage_secret_key: str | None = Field(default=None, repr=False)

    # Retention lifecycle for other data classes (days).
    location_retention_days: int = Field(default=90, gt=0, le=3650)
    audit_retention_days: int = Field(default=90, gt=0, le=3650)
    biometric_template_retention_days: int = Field(default=90, gt=0, le=3650)
    cleanup_state_path: str = "./storage/state/cleanup.json"
    backup_state_path: str = "./backups/health.json"

    @model_validator(mode="after")
    def validate_production_readiness(self) -> "Settings":
        if self.device_migration_cohorts and (
            self.app_env.strip().lower() not in {"stg", "staging"} or not self.device_proofs_enabled
        ):
            raise ValueError("Device migration schedules require staging with signed login enabled")
        for digests in (self.apk_signer_sha256, self.apk_artifact_sha256):
            if digests and not all(re.fullmatch(r"[0-9a-f]{64}", d.strip()) for d in digests.split(",")):
                raise ValueError("APK digests must be comma-separated lowercase SHA-256 hex")
        if self.apk_security_mode != "off" and not self.device_proofs_enabled:
            raise ValueError("APK evaluation requires DEVICE_PROOFS_ENABLED")
        if self.apk_security_mode == "enforce" and not all((
            self.apk_signer_sha256, self.apk_artifact_sha256,
            self.apk_attestation_roots_file, self.apk_revocations_file,
        )):
            raise ValueError("APK enforcement requires signer and artifact pins, roots and revocation data")
        if self.device_notifications_enabled and not (self.device_smtp_host and self.device_smtp_from):
            raise ValueError("Device notifications require an SMTP host and sender")
        if self.web_mfa_enabled and not self.device_web_bff_key:
            raise ValueError("Web MFA requires the private BFF credential")
        if self.cluster_node and not self.app_process:
            raise ValueError("CLUSTER_NODE requires APP_PROCESS")
        if self.app_env.strip().lower() not in {"prod", "production"}:
            if self.app_process:
                raise ValueError("APP_PROCESS requires APP_ENV=production")
            if not (self.redis_url and self.secret_key and self.bootstrap_admin_password):
                raise ValueError("REDIS_URL, SECRET_KEY and BOOTSTRAP_ADMIN_PASSWORD required")
            return self

        if not self.rate_limit_enabled:
            raise ValueError("Production requires rate limiting")
        # Workers may omit CORS. Never inherit the development allowlist.
        if "cors_origins" not in self.model_fields_set:
            self.cors_origins = ""
        for origin in self.cors_origin_list:
            validate_origin(origin)
        if self.web_mfa_enabled:
            validate_origin(self.web_mfa_origin)
            if self.web_mfa_extra_origin:
                validate_origin(self.web_mfa_extra_origin)
        if self.app_process in {None, "api", "dashboard_staging"}:
            if len((self.secret_key or "").strip()) < 32 or self._is_placeholder(self.secret_key or ""):
                raise ValueError("Production SECRET_KEY must be a non-placeholder value of at least 32 characters")
            if self.access_token_expire_minutes <= 0 or self.refresh_token_expire_days <= 0:
                raise ValueError("Invalid token lifetimes")
            if not all(
                value > 0 for name, value in vars(self).items()
                if name.endswith(("_rate_limit_max", "_rate_limit_window_seconds"))
            ):
                raise ValueError("Invalid rate limiting configuration")
        if self.app_process in {None, "migration", "dashboard_staging"}:
            password = self.bootstrap_admin_password or ""
            if len(password.strip()) < 16 or self._is_placeholder(password):
                raise ValueError(
                    "Production BOOTSTRAP_ADMIN_PASSWORD must be a non-placeholder value of at least 16 characters"
                )
        if self.app_process:
            validate_process(self)
        if self.biometric_enabled:
            if not self.biometric_require_onnx_models:
                raise ValueError("Production biometrics require BIOMETRIC_REQUIRE_ONNX_MODELS=true")
            if not self.biometric_threshold_calibrated:
                raise ValueError(
                    "Production biometrics require a validated threshold before enabling verification"
                )
            if self.biometric_self_enrollment_enabled and not self.biometric_approval_required:
                raise ValueError(
                    "Production self-service biometric enrollment requires BIOMETRIC_APPROVAL_REQUIRED=true"
                )
            keys = self.biometric_encryption_keys
            if self.biometric_active_key_version not in keys:
                raise ValueError(
                    "Production BIOMETRIC_ACTIVE_KEY_VERSION must identify a configured encryption key"
                )
            if not self.biometric_release_ref or self.biometric_release_ref not in APPROVED_BIOMETRIC_RELEASES:
                raise ValueError("Production biometrics require a reviewed written release approval")
        if (
            (self.attendance_evidence_enabled or self.biometric_enabled)
            and self.selfie_retention_policy.strip().lower() in {"", "not_configured"}
        ):
            raise ValueError("Production requires an explicit SELFIE_RETENTION_POLICY")
        if self.cluster_node and self.app_process == "api" and not re.fullmatch(
            r"[a-f0-9]{40}|[a-f0-9]{64}", self.cluster_release
        ):
            raise ValueError("CLUSTER_RELEASE must identify the full Git commit")
        if self.cluster_node == "secondary":
            from app.core.cluster import database_connect_args

            if self.app_process != "api":
                raise ValueError("Secondary only runs the API")
            database_connect_args(self)
        shared_storage = self.cluster_node and self.app_process in {"api", "worker"}
        if shared_storage and self.attendance_evidence_storage_backend != "s3":
            raise ValueError("Cluster requires shared S3 storage")
        if (self.attendance_evidence_enabled or shared_storage) and self.attendance_evidence_storage_backend == "s3":
            if not self.attendance_evidence_s3_bucket:
                raise ValueError("Production S3 evidence storage requires an explicit bucket")
            if not self.attendance_evidence_s3_region:
                raise ValueError("Production S3 evidence storage requires an explicit region")
            endpoint = (self.attendance_evidence_s3_endpoint_url or "").strip()
            if not endpoint.startswith("https://"):
                raise ValueError("Production S3 evidence endpoint must use HTTPS")
            access_key = self.attendance_evidence_s3_access_key_id or ""
            secret_key = self.attendance_evidence_s3_secret_access_key or ""
            if (
                self._is_placeholder(access_key)
                or self._is_placeholder(secret_key)
                or access_key.startswith("localdev-")
                or secret_key.startswith("localdev-")
            ):
                raise ValueError(
                    "Production S3 evidence storage requires externally provisioned credentials"
                )

        return self

    @staticmethod
    def _is_placeholder(value: str) -> bool:
        normalized = value.strip().lower()
        # Cocokkan juga bentuk tanpa tanda baca ("ChangeThis-…" -> "changethis…")
        compact = re.sub(r"[^a-z0-9]+", "", normalized)
        return (
            normalized in {"", "change-me", "changeme", "password", "secret"}
            or "replacewith" in compact
            or "changeme" in compact
            or "localdev" in compact
            or "change-this" in normalized
            or "changethis" in compact
            or "localdev-" in normalized
        )

    @property
    def biometric_encryption_keys(self) -> dict[str, bytes]:
        """Base64-encoded AES-256 keys supplied by environment or a secret manager."""
        raw = json.loads(self.biometric_encryption_keys_json or "{}")
        if not isinstance(raw, dict):
            raise ValueError("BIOMETRIC_ENCRYPTION_KEYS_JSON must be an object")  # noqa: TRY004 - Pydantic validation
        keys: dict[str, bytes] = {}
        for version, value in raw.items():
            decoded = base64.b64decode(str(value), validate=True)
            if len(decoded) != 32:
                raise ValueError(f"Biometric key {version} must decode to 32 bytes")
            keys[str(version)] = decoded
        return keys

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.app_env.strip().lower() in {"prod", "production"} and not settings.app_process:
        raise ValueError("Production requires APP_PROCESS")
    return settings
