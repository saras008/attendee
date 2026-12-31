import base64
import uuid

import numpy as np
import pytest

from app.biometrics.services.biometric_encryption import BiometricEncryptionService
from app.biometrics.services.face_detection import DetectedFace, FaceDetectionResult
from app.biometrics.services.face_quality import ImageStatisticsFaceQualityService
from app.biometrics.services.face_verification import FaceVerificationService
from app.biometrics.services.image_validation import decode_base64_image
from app.core.config import get_settings
from app.core.exceptions import ValidationError
from tests.biometric_fixtures import DeterministicFaceEmbeddingService

settings = get_settings()


def _detection() -> FaceDetectionResult:
    face = DetectedFace(
        (50, 50, 220, 220),
        ((80, 90), (180, 90), (130, 130), (100, 180), (160, 180)),
        0.95,
    )
    return FaceDetectionResult(faces=(face,), status="accepted")


def test_image_validation_rejects_bad_inputs():
    with pytest.raises(ValidationError):
        decode_base64_image("not-base64", max_bytes=1000, max_dimension=2048)
    with pytest.raises(ValidationError):
        decode_base64_image(
            base64.b64encode(b"definitely not an image").decode(),
            max_bytes=1000,
            max_dimension=2048,
        )
    oversized = base64.b64encode(b"\xff\xd8\xff" + b"0" * 2000).decode()
    with pytest.raises(ValidationError):
        decode_base64_image(oversized, max_bytes=100, max_dimension=2048)


def test_quality_assessment_rejects_dark_face():
    image = np.zeros((240, 320, 3), dtype=np.uint8)
    result = ImageStatisticsFaceQualityService(settings).assess(image, _detection())
    assert result.status == "rejected"
    assert result.rejection_reason in {"low_brightness", "blurry_image", "low_contrast"}


def test_encryption_roundtrip_and_aad_binding():
    service = BiometricEncryptionService(settings)
    vector = np.linspace(-1, 1, settings.biometric_embedding_dimension, dtype=np.float32)
    organization_id, employee_id, template_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    ciphertext, nonce, version = service.encrypt(
        vector,
        organization_id=organization_id,
        employee_id=employee_id,
        template_id=template_id,
    )
    decrypted = service.decrypt(
        ciphertext, nonce, key_version=version,
        organization_id=organization_id, employee_id=employee_id, template_id=template_id,
    )
    assert np.allclose(decrypted, vector, atol=1e-6)
    assert b"embedding" not in ciphertext
    with pytest.raises(ValidationError):
        service.decrypt(
            ciphertext, nonce, key_version=version,
            organization_id=organization_id, employee_id=employee_id,
            template_id=uuid.uuid4(),
        )
    with pytest.raises(ValidationError):
        service.with_active_version("missing-version").encrypt(
            vector, organization_id=organization_id,
            employee_id=employee_id, template_id=template_id,
        )


def test_embedding_dimension_and_determinism():
    service = DeterministicFaceEmbeddingService()
    image = np.full((112, 112, 3), 120, dtype=np.uint8)
    first = service.embed(image)
    second = service.embed(image.copy())
    assert first.dimension == settings.biometric_embedding_dimension
    assert first.vector.shape == (settings.biometric_embedding_dimension,)
    assert np.isclose(float(np.linalg.norm(first.vector)), 1.0)
    assert np.array_equal(first.vector, second.vector)


def test_verification_threshold_policy():
    calibrated = FaceVerificationService(settings)
    same = calibrated.compare(np.array([1.0, 0.0]), np.array([1.0, 0.0]))
    assert same.status == "verified"
    different = calibrated.compare(np.array([1.0, 0.0]), np.array([0.0, 1.0]))
    assert different.status == "rejected"

    uncalibrated_settings = settings.model_copy(update={"biometric_threshold_calibrated": False})
    uncalibrated = FaceVerificationService(uncalibrated_settings)
    assert uncalibrated.compare(np.array([1.0, 0.0]), np.array([1.0, 0.0])).status == "review_required"


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_nonfinite_embeddings_never_verify(value):
    service = FaceVerificationService(settings)
    bad, good = np.array([value, 1]), np.array([0, 1])
    for pair in [(bad, good), (good, bad)]:
        result = service.compare(*pair)
        assert result.status == "rejected" and result.similarity_score == 0


@pytest.mark.parametrize("challenge", ["blink", "smile", "turn_head_left", "turn_head_right"])
def test_static_and_incomplete_frames_rejected(challenge):
    from app.biometrics.services.face_liveness import ChallengeResponseLivenessService

    service = ChallengeResponseLivenessService(settings)
    frames = [np.random.default_rng(14).integers(0, 256, (128, 128, 3), dtype=np.uint8)] * 3
    for count in (0, 2, 3):
        result = service.evaluate(frames, [_detection()] * count, challenge, challenge)
        assert result.status == "rejected"
