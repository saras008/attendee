import base64
import json
import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Smart Attendance API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    database_url: str
    redis_url: str
    cors_origins: str = "http://localhost:3000"
    bootstrap_admin_email: str = "admin@example.com"
    bootstrap_admin_password: str
    bootstrap_admin_name: str = "System Administrator"
    default_geofence_radius_meters: int = 100
    selfie_retention_policy: str = "not_configured"
    preview_pages_enabled: bool = False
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
    biometric_encryption_keys_json: str = "{}"
    biometric_active_key_version: str = "v1"
    biometric_detector_model_path: str = "models/face_detection_yunet_2023mar.onnx"
    biometric_recognizer_model_path: str = "models/arcfaceresnet100-11-int8.onnx"
    biometric_require_onnx_models: bool = False
    biometric_detection_model_name: str = "YuNet"
    biometric_detection_model_version: str = "2023mar"
    biometric_recognition_model_name: str = "ArcFace-LResNet100E-IR-int8"
    biometric_recognition_model_version: str = "onnx-model-zoo-2023"
    biometric_embedding_dimension: int = 512
    biometric_similarity_threshold: float = 0.30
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
    biometric_min_liveness_score: float = 0.55
    biometric_liveness_method: str = "active_challenge_passive"
    biometric_rate_limit_max: int = 20
    biometric_rate_limit_window_seconds: int = 60
    biometric_inference_concurrency: int = 4
    biometric_expose_similarity_score: bool = False

    # Phase 4 - attendance
    attendance_session_ttl_seconds: int = 600
    attendance_rate_limit_max: int = 30
    attendance_rate_limit_window_seconds: int = 60
    attendance_max_sync_items: int = 50
    attendance_max_gps_accuracy_meters: float = 50.0
    attendance_max_clock_skew_seconds: int = 300
    attendance_offline_window_minutes: int = 1440
    attendance_default_timezone: str = "Asia/Jakarta"

    # Phase 7 - device binding & attendance evidence (additive, feature-flagged)
    device_binding_required: bool = False
    device_binding_enforce_on_refresh: bool = False
    attendance_evidence_enabled: bool = False
    attendance_evidence_storage_backend: Literal["local", "s3"] = "local"
    attendance_evidence_local_dir: str = "./storage/attendance-evidence"
    attendance_evidence_s3_bucket: str | None = None
    attendance_evidence_s3_prefix: str = "attendance-evidence"
    attendance_evidence_s3_region: str | None = None
    attendance_evidence_s3_endpoint_url: str | None = None
    attendance_evidence_s3_access_key_id: str | None = None
    attendance_evidence_s3_secret_access_key: str | None = None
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
    storage_secret_key: str | None = None

    # Retention lifecycle for other data classes (days).
    location_retention_days: int = Field(default=90, gt=0, le=3650)
    audit_retention_days: int = Field(default=90, gt=0, le=3650)
    biometric_template_retention_days: int = Field(default=90, gt=0, le=3650)
    cleanup_state_path: str = "./storage/state/cleanup.json"
    backup_state_path: str = "./backups/health.json"

    @model_validator(mode="after")
    def validate_production_readiness(self) -> "Settings":
        if self.app_env.strip().lower() not in {"prod", "production"}:
            return self

        if len(self.secret_key) < 32 or self._is_placeholder(self.secret_key):
            raise ValueError("Production SECRET_KEY must be a non-placeholder value of at least 32 characters")
        if len(self.bootstrap_admin_password) < 16 or self._is_placeholder(
            self.bootstrap_admin_password
        ):
            raise ValueError(
                "Production BOOTSTRAP_ADMIN_PASSWORD must be a non-placeholder value of at least 16 characters"
            )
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
        if self.attendance_evidence_enabled or self.biometric_enabled:
            if self.selfie_retention_policy.strip().lower() in {"", "not_configured"}:
                raise ValueError("Production requires an explicit SELFIE_RETENTION_POLICY")
        if self.attendance_evidence_enabled and self.attendance_evidence_storage_backend == "s3":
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
            or "replace-with" in normalized
            or "change-this" in normalized
            or "changethis" in compact
            or "localdev-" in normalized
        )

    @property
    def biometric_encryption_keys(self) -> dict[str, bytes]:
        """Base64-encoded AES-256 keys supplied by environment or a secret manager."""
        raw = json.loads(self.biometric_encryption_keys_json or "{}")
        if not isinstance(raw, dict):
            raise ValueError("BIOMETRIC_ENCRYPTION_KEYS_JSON must be an object")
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
    return Settings()
