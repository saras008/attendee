from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Settings

ALIGNED_FACE_SIZE = (112, 112)
ARC_FACE_REFERENCE = np.float32([
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
])


@dataclass(frozen=True)
class DetectedFace:
    bbox: tuple[int, int, int, int]
    landmarks: tuple[tuple[float, float], ...]
    confidence: float


@dataclass(frozen=True)
class FaceDetectionResult:
    faces: tuple[DetectedFace, ...]
    status: str
    rejection_reason: str | None = None

    @property
    def face_count(self) -> int:
        return len(self.faces)

    @property
    def confidence(self) -> float:
        return max((face.confidence for face in self.faces), default=0.0)


class FaceDetectionService(ABC):
    @abstractmethod
    def detect(self, image: np.ndarray) -> FaceDetectionResult:
        raise RuntimeError("Abstract face detection method called directly")

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise RuntimeError("Abstract face detection method called directly")

    @property
    @abstractmethod
    def model_version(self) -> str:
        raise RuntimeError("Abstract face detection method called directly")


def align_face(image: np.ndarray, face: DetectedFace) -> np.ndarray:
    if len(face.landmarks) >= 3:
        source = np.float32(face.landmarks[:5])
        matrix, _ = cv2.estimateAffinePartial2D(source, ARC_FACE_REFERENCE[: len(source)])
        if matrix is not None:
            return cv2.warpAffine(
                image, matrix, ALIGNED_FACE_SIZE, flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT,
            )
    x1, y1, x2, y2 = face.bbox
    crop = image[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    if crop.size == 0:
        crop = image
    return cv2.resize(crop, ALIGNED_FACE_SIZE, interpolation=cv2.INTER_AREA)


def _detection_result(faces: list[DetectedFace], threshold: float) -> FaceDetectionResult:
    if not faces:
        return FaceDetectionResult(faces=(), status="rejected", rejection_reason="no_face_detected")
    if len(faces) > 1:
        return FaceDetectionResult(
            faces=tuple(faces), status="rejected", rejection_reason="multiple_faces_detected"
        )
    if faces[0].confidence < threshold:
        return FaceDetectionResult(
            faces=tuple(faces), status="manual_review", rejection_reason="low_detection_confidence"
        )
    return FaceDetectionResult(faces=tuple(faces), status="accepted")


class YuNetFaceDetectionService(FaceDetectionService):
    def __init__(
        self,
        model_path: str,
        *,
        model_name: str,
        model_version: str,
        confidence_threshold: float = 0.60,
    ):
        detector = cv2.FaceDetectorYN_create(
            str(Path(model_path).resolve()), "", (320, 320), confidence_threshold, 0.3, 5000
        )
        if detector is None:
            raise RuntimeError("YuNet model could not be loaded")
        self._detector = detector
        self._model_name = model_name
        self._model_version = model_version
        self._threshold = confidence_threshold

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    def detect(self, image: np.ndarray) -> FaceDetectionResult:
        height, width = image.shape[:2]
        self._detector.setInputSize((width, height))
        _, raw = self._detector.detect(cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
        if raw is None:
            return _detection_result([], self._threshold)
        faces: list[DetectedFace] = []
        for row in raw:
            values = [float(value) for value in row[:15]]
            x, y, w, h = (int(round(value)) for value in values[:4])
            landmarks = tuple((values[4 + i * 2], values[5 + i * 2]) for i in range(5))
            faces.append(
                DetectedFace(
                    bbox=(x, y, x + w, y + h),
                    landmarks=landmarks,
                    confidence=values[14],
                )
            )
        return _detection_result(faces, self._threshold)


class HaarCascadeFaceDetectionService(FaceDetectionService):
    """CPU-only fallback used when the ONNX detector is not installed."""

    def __init__(self, min_face_pixels: int = 80, confidence_threshold: float = 0.60):
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        self._cascade = cv2.CascadeClassifier(str(cascade_path))
        if self._cascade.empty():
            raise RuntimeError("OpenCV Haar cascade could not be loaded")
        self._min_face_pixels = min_face_pixels
        self._threshold = confidence_threshold

    @property
    def model_name(self) -> str:
        return "OpenCV-Haar-Cascade"

    @property
    def model_version(self) -> str:
        return "opencv-4"

    def detect(self, image: np.ndarray) -> FaceDetectionResult:
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        boxes = self._cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5,
            minSize=(self._min_face_pixels, self._min_face_pixels),
        )
        faces: list[DetectedFace] = []
        for x, y, w, h in boxes[:10]:
            landmarks = (
                (x + w * 0.32, y + h * 0.35),
                (x + w * 0.68, y + h * 0.35),
                (x + w * 0.50, y + h * 0.52),
                (x + w * 0.36, y + h * 0.74),
                (x + w * 0.64, y + h * 0.74),
            )
            faces.append(
                DetectedFace(
                    bbox=(int(x), int(y), int(x + w), int(y + h)),
                    landmarks=landmarks,
                    confidence=0.72,
                )
            )
        return _detection_result(faces, self._threshold)


def build_face_detection_service(settings: Settings) -> FaceDetectionService:
    model_path = Path(settings.biometric_detector_model_path)
    if model_path.exists():
        return YuNetFaceDetectionService(
            str(model_path),
            model_name=settings.biometric_detection_model_name,
            model_version=settings.biometric_detection_model_version,
            confidence_threshold=settings.biometric_detection_confidence_threshold,
        )
    if settings.biometric_require_onnx_models:
        raise RuntimeError("Configured YuNet detector model is missing")
    return HaarCascadeFaceDetectionService(
        min_face_pixels=settings.biometric_min_face_pixels,
        confidence_threshold=settings.biometric_detection_confidence_threshold,
    )
