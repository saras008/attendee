import json
import os
from uuid import UUID

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings
from app.core.exceptions import ValidationError


class BiometricEncryptionService:
    """AES-256-GCM encryption for embeddings, with key versioning and AAD binding."""

    def __init__(self, settings: Settings, active_version: str | None = None):
        self._keys = settings.biometric_encryption_keys
        self._active_version = active_version or settings.biometric_active_key_version
        self._aad_scope = (
            settings.biometric_recognition_model_name,
            settings.biometric_recognition_model_version,
        )

    @property
    def active_key_version(self) -> str:
        return self._active_version

    @property
    def available_key_versions(self) -> tuple[str, ...]:
        return tuple(sorted(self._keys))

    def with_active_version(self, version: str) -> "BiometricEncryptionService":
        rotated = object.__new__(type(self))
        rotated._keys = self._keys
        rotated._active_version = version
        rotated._aad_scope = self._aad_scope
        return rotated

    def _aad(
        self,
        *,
        organization_id: UUID,
        employee_id: UUID,
        template_id: UUID,
        key_version: str,
    ) -> bytes:
        payload = {
            "org": str(organization_id),
            "employee": str(employee_id),
            "template": str(template_id),
            "key": key_version,
            "model": self._aad_scope[0],
            "model_version": self._aad_scope[1],
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def encrypt(
        self,
        vector: np.ndarray,
        *,
        organization_id: UUID,
        employee_id: UUID,
        template_id: UUID,
    ) -> tuple[bytes, bytes, str]:
        if not self._keys:
            raise ValidationError("No biometric encryption key is configured")
        key = self._keys.get(self._active_version)
        if key is None:
            raise ValidationError("Active biometric encryption key is not configured")
        nonce = os.urandom(12)
        plaintext = np.asarray(vector, dtype=np.float32).tobytes()
        ciphertext = AESGCM(key).encrypt(
            nonce,
            plaintext,
            self._aad(
                organization_id=organization_id,
                employee_id=employee_id,
                template_id=template_id,
                key_version=self._active_version,
            ),
        )
        return ciphertext, nonce, self._active_version

    def decrypt(
        self,
        ciphertext: bytes,
        nonce: bytes,
        *,
        key_version: str,
        organization_id: UUID,
        employee_id: UUID,
        template_id: UUID,
    ) -> np.ndarray:
        key = self._keys.get(key_version)
        if key is None:
            raise ValidationError("Biometric encryption key version is unavailable")
        try:
            plaintext = AESGCM(key).decrypt(
                nonce,
                ciphertext,
                self._aad(
                    organization_id=organization_id,
                    employee_id=employee_id,
                    template_id=template_id,
                    key_version=key_version,
                ),
            )
        except InvalidTag:
            raise ValidationError("Biometric template could not be authenticated") from None
        return np.frombuffer(plaintext, dtype=np.float32).copy()

    @staticmethod
    def embedding_dimension(vector: np.ndarray) -> int:
        return int(np.asarray(vector).size)
