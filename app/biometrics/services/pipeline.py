from dataclasses import dataclass
from functools import lru_cache

from app.biometrics.services.biometric_encryption import BiometricEncryptionService
from app.biometrics.services.face_detection import (
    FaceDetectionService, align_face, build_face_detection_service,
)
from app.biometrics.services.face_embedding import EmbeddingResult, FaceEmbeddingService, ONNXArcFaceEmbeddingService
from app.biometrics.services.face_liveness import FaceLivenessService, LivenessResult, ChallengeResponseLivenessService
from app.biometrics.services.face_quality import FaceQualityService, ImageStatisticsFaceQualityService, QualityResult
from app.biometrics.services.image_validation import decode_frames
from app.biometrics.workers.inference import get_inference_executor
from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class FaceAnalysisResult:
    detections: tuple[object, ...]
    quality: QualityResult
    liveness: LivenessResult
    embedding: EmbeddingResult | None
    rejection_reason: str | None = None

    @property
    def accepted(self) -> bool:
        return self.embedding is not None and self.rejection_reason is None


class FaceProcessingPipeline:
    def __init__(
        self,
        *,
        settings: Settings,
        detector: FaceDetectionService,
        quality: FaceQualityService,
        liveness: FaceLivenessService,
        embedding: FaceEmbeddingService,
    ):
        self.settings = settings
        self.detector = detector
        self.quality = quality
        self.liveness = liveness
        self.embedding_service = embedding
        self.executor = get_inference_executor()

    async def analyze(
        self, frames: list[str], *, challenge_type: str, challenge_response: str
    ) -> FaceAnalysisResult:
        def _decode_detect_quality_liveness():
            images = decode_frames(
                frames,
                max_bytes=self.settings.max_upload_bytes,
                max_dimension=self.settings.biometric_max_image_dimension,
                max_frames=self.settings.biometric_max_frames,
            )
            detections = [self.detector.detect(image) for image in images]
            detections_tuple = tuple(detections)
            first_detection = detections_tuple[0]
            quality = self.quality.assess(images[0], first_detection)
            liveness = self.liveness.evaluate(
                images, detections, challenge_type, challenge_response
            )
            reasons = [
                result.rejection_reason or "face_check_failed"
                for result in (first_detection, quality, liveness)
                if result.status != "accepted"
            ]
            aligned = None
            if not reasons:
                aligned = align_face(images[0], first_detection.faces[0])
            return detections_tuple, quality, liveness, aligned, ";".join(reasons) or None

        detections, quality, liveness, aligned, rejection_reason = await self.executor.run(
            _decode_detect_quality_liveness
        )
        if rejection_reason:
            return FaceAnalysisResult(
                detections=detections, quality=quality, liveness=liveness,
                embedding=None, rejection_reason=rejection_reason,
            )

        assert aligned is not None
        embedding = await self.executor.run(self.embedding_service.embed, aligned)
        return FaceAnalysisResult(
            detections=detections, quality=quality, liveness=liveness, embedding=embedding,
        )


def get_face_pipeline() -> FaceProcessingPipeline | None:
    """Return the face pipeline, or None when biometrics are disabled so no model is loaded."""
    if not get_settings().biometric_enabled:
        return None
    return _build_face_pipeline()


@lru_cache
def _build_face_pipeline() -> FaceProcessingPipeline:
    settings = get_settings()
    return FaceProcessingPipeline(
        settings=settings,
        detector=build_face_detection_service(settings),
        quality=ImageStatisticsFaceQualityService(settings),
        liveness=ChallengeResponseLivenessService(settings),
        embedding=ONNXArcFaceEmbeddingService(settings),
    )


def get_biometric_encryption_service() -> BiometricEncryptionService:
    return BiometricEncryptionService(get_settings())
