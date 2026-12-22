import base64
import hashlib
from io import BytesIO

import numpy as np
from PIL import Image

from app.biometrics.services.face_detection import DetectedFace, FaceDetectionResult, FaceDetectionService
from app.biometrics.services.face_embedding import EmbeddingResult, FaceEmbeddingService
from app.biometrics.services.face_quality import FaceQualityService, QualityResult

DIMENSION = 512


class SyntheticFaceDetectionService(FaceDetectionService):
    """Deterministic detector used only by automated tests."""

    @property
    def model_name(self) -> str:
        return "Synthetic-Detector"

    @property
    def model_version(self) -> str:
        return "test-1"

    def detect(self, image: np.ndarray) -> FaceDetectionResult:
        green = int(image[0, 0, 1])
        if green == 1:
            return FaceDetectionResult(faces=(), status="rejected", rejection_reason="no_face_detected")
        if green == 2:
            face = DetectedFace((50, 50, 220, 220), ((100, 100),), 0.95)
            return FaceDetectionResult(
                faces=(face, face), status="rejected", rejection_reason="multiple_faces_detected"
            )
        red = float(image[0, 0, 0])
        shift = red * 1.5
        eye_y = 100 + red * 0.25
        landmarks = (
            (100 + shift, eye_y),
            (160 + shift, 100),
            (130 + shift, 130),
            (110 + shift, 170),
            (150 + red * 0.4, 170),
        )
        face = DetectedFace((50, 50, 220, 220), landmarks, 0.95)
        return FaceDetectionResult(faces=(face,), status="accepted")


class SyntheticFaceQualityService(FaceQualityService):
    def assess(self, image: np.ndarray, detection: FaceDetectionResult) -> QualityResult:
        if detection.status != "accepted":
            return QualityResult("rejected", 0.0, detection.rejection_reason)
        if int(image[0, 0, 2]) == 1:
            return QualityResult("rejected", 0.1, "low_quality_score", {"quality": 0.1})
        return QualityResult("accepted", 0.92, None, {"quality": 0.92})


class DeterministicFaceEmbeddingService(FaceEmbeddingService):
    """Stable embeddings derived from pixel content; never used in production."""

    @property
    def model_name(self) -> str:
        return "Synthetic-Embedding"

    @property
    def model_version(self) -> str:
        return "test-1"

    @property
    def dimension(self) -> int:
        return DIMENSION

    def embed(self, aligned_face: np.ndarray) -> EmbeddingResult:
        digest = hashlib.sha256(aligned_face.tobytes()).digest()
        generator = np.random.default_rng(int.from_bytes(digest[:8], "big"))
        vector = generator.standard_normal(DIMENSION).astype(np.float32)
        vector /= np.linalg.norm(vector)
        return EmbeddingResult(vector, self.model_name, self.model_version, DIMENSION)


def make_frame(red: int = 40, green: int = 100, blue: int = 100) -> str:
    array = np.zeros((240, 320, 3), dtype=np.uint8)
    array[:, :, 0] = red
    array[:, :, 1] = green
    array[:, :, 2] = blue
    buffer = BytesIO()
    Image.fromarray(array).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def frames_for(challenge_type: str, *, identity: int = 40) -> list[str]:
    if challenge_type == "blink":
        return [make_frame(identity), make_frame(220), make_frame(identity)]
    return [make_frame(identity), make_frame(220)]
