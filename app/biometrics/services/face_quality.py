from abc import ABC, abstractmethod
from dataclasses import dataclass

import cv2
import numpy as np

from app.biometrics.services.face_detection import FaceDetectionResult
from app.core.config import Settings


@dataclass(frozen=True)
class QualityResult:
    status: str
    score: float
    rejection_reason: str | None = None
    metrics: dict[str, float] | None = None


class FaceQualityService(ABC):
    @abstractmethod
    def assess(self, image: np.ndarray, detection: FaceDetectionResult) -> QualityResult:
        raise RuntimeError("Abstract quality method called directly")


class ImageStatisticsFaceQualityService(FaceQualityService):
    def __init__(self, settings: Settings):
        self._min_face_pixels = settings.biometric_min_face_pixels
        self._min_score = settings.biometric_min_quality_score
        self._min_blur = settings.biometric_min_blur_variance
        self._min_brightness = settings.biometric_min_brightness
        self._max_brightness = settings.biometric_max_brightness
        self._min_contrast = settings.biometric_min_contrast

    def assess(self, image: np.ndarray, detection: FaceDetectionResult) -> QualityResult:
        if detection.status == "rejected" or not detection.faces:
            return QualityResult(
                status="rejected", score=0.0,
                rejection_reason=detection.rejection_reason or "no_face_detected",
            )
        if detection.face_count > 1:
            return QualityResult(
                status="rejected", score=0.0, rejection_reason="multiple_faces_detected"
            )

        face = detection.faces[0]
        x1, y1, x2, y2 = face.bbox
        crop = image[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if crop.size == 0:
            return QualityResult(status="rejected", score=0.0, rejection_reason="invalid_face_region")

        gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
        blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))
        face_side = float(min(x2 - x1, y2 - y1))
        size_score = min(1.0, face_side / max(1, self._min_face_pixels * 2))
        blur_score = min(1.0, blur / max(1.0, self._min_blur * 3))
        brightness_score = 1.0 - min(1.0, abs(brightness - 127.5) / 127.5)
        contrast_score = min(1.0, contrast / max(1.0, self._min_contrast * 3))

        landmarks = face.landmarks
        pose_score = 0.65
        if len(landmarks) >= 2:
            left_eye, right_eye = landmarks[0], landmarks[1]
            eye_distance = abs(right_eye[0] - left_eye[0])
            eye_tilt = abs(right_eye[1] - left_eye[1])
            pose_score = max(0.0, 1.0 - eye_tilt / max(1.0, eye_distance * 0.5))
        if len(landmarks) >= 5:
            nose, mouth_left, mouth_right = landmarks[2], landmarks[3], landmarks[4]
            eye_center = ((landmarks[0][0] + landmarks[1][0]) / 2, (landmarks[0][1] + landmarks[1][1]) / 2)
            mouth_center = ((mouth_left[0] + mouth_right[0]) / 2, (mouth_left[1] + mouth_right[1]) / 2)
            face_center_x = (x1 + x2) / 2
            alignment_error = abs(nose[0] - face_center_x) / max(1.0, (x2 - x1))
            alignment_error += abs(eye_center[1] - mouth_center[1]) / max(1.0, (y2 - y1)) * 0.2
            pose_score = min(pose_score, max(0.0, 1.0 - alignment_error))

        score = round(
            0.30 * size_score + 0.20 * blur_score + 0.15 * brightness_score
            + 0.15 * contrast_score + 0.20 * pose_score,
            4,
        )
        metrics = {
            "blur_variance": round(blur, 2),
            "brightness": round(brightness, 2),
            "contrast": round(contrast, 2),
            "face_side_pixels": round(face_side, 2),
            "pose_score": round(pose_score, 4),
        }

        if face_side < self._min_face_pixels:
            return QualityResult("rejected", score, "face_too_small", metrics)
        if blur < self._min_blur:
            return QualityResult("rejected", score, "blurry_image", metrics)
        if brightness < self._min_brightness:
            return QualityResult("rejected", score, "low_brightness", metrics)
        if brightness > self._max_brightness:
            return QualityResult("rejected", score, "overexposed_image", metrics)
        if contrast < self._min_contrast:
            return QualityResult("rejected", score, "low_contrast", metrics)
        if pose_score < 0.45:
            return QualityResult("rejected", score, "poor_face_angle", metrics)
        if score < self._min_score:
            return QualityResult("rejected", score, "low_quality_score", metrics)
        if score < self._min_score + 0.05:
            return QualityResult("manual_review", score, "borderline_quality", metrics)
        return QualityResult("accepted", score, None, metrics)
