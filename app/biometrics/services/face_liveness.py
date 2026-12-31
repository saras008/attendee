import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np

from app.biometrics.services.face_detection import FaceDetectionResult
from app.core.config import Settings

CHALLENGES = {
    "turn_head_left": "Turn your head slowly to your left",
    "turn_head_right": "Turn your head slowly to your right",
    "blink": "Blink twice while facing the camera",
    "smile": "Smile slightly while facing the camera",
}


@dataclass(frozen=True)
class Challenge:
    challenge_type: str
    nonce: str
    expires_at: datetime
    instruction: str


@dataclass(frozen=True)
class LivenessResult:
    status: str
    score: float
    method: str
    model_version: str
    evaluated_at: datetime
    rejection_reason: str | None = None


class FaceLivenessService(ABC):
    @abstractmethod
    def create_challenge(self, ttl_seconds: int) -> Challenge:
        raise RuntimeError("Abstract liveness method called directly")

    @abstractmethod
    def evaluate(
        self,
        images: list[np.ndarray],
        detections: list[FaceDetectionResult],
        expected_type: str,
        response_text: str,
    ) -> LivenessResult:
        raise RuntimeError("Abstract liveness method called directly")


class ChallengeResponseLivenessService(FaceLivenessService):
    """Server-issued motion challenge with passive texture checks.

    This is a baseline presentation-attack layer, not a certified PAD model.
    """

    def __init__(self, settings: Settings):
        self._min_score = settings.biometric_min_liveness_score
        self._method = settings.biometric_liveness_method
        self._model_version = "challenge-response-1"

    def create_challenge(self, ttl_seconds: int) -> Challenge:
        challenge_type = secrets.choice(list(CHALLENGES))
        return Challenge(
            challenge_type=challenge_type,
            nonce=secrets.token_urlsafe(24),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            instruction=CHALLENGES[challenge_type],
        )

    def evaluate(
        self,
        images: list[np.ndarray],
        detections: list[FaceDetectionResult],
        expected_type: str,
        response_text: str,
    ) -> LivenessResult:
        now = datetime.now(timezone.utc)
        result = lambda status, score, reason=None: LivenessResult(  # noqa: E731
            status=status, score=round(float(score), 4), method=self._method,
            model_version=self._model_version, evaluated_at=now, rejection_reason=reason,
        )
        if expected_type not in CHALLENGES or response_text != expected_type:
            return result("rejected", 0.0, "challenge_response_mismatch")
        required_frames = 3 if expected_type == "blink" else 2
        if len(images) < required_frames:
            return result("rejected", 0.0, "insufficient_liveness_frames")
        if len(images) != len(detections):
            return result("rejected", 0.0, "incomplete_detections")
        if any(item.status != "accepted" or item.face_count != 1 for item in detections):
            return result("rejected", 0.0, "face_not_visible_in_all_frames")

        if all(np.array_equal(images[0], image) for image in images[1:]):
            return result("rejected", 0.0, "static_challenge")
        landmarks = [item.faces[0].landmarks for item in detections]
        if any(len(points) < 5 or not np.isfinite(points).all() for points in landmarks):
            return result("rejected", 0.0, "invalid_landmarks")
        movement_score = 0.0
        if expected_type.startswith("turn_head"):
            first, last = landmarks[0], landmarks[-1]
            width = abs(first[1][0] - first[0][0]) or 1.0
            shift = abs(
                (last[0][0] + last[1][0]) / 2 - (first[0][0] + first[1][0]) / 2
            )
            movement_score = min(1.0, shift / (width * 0.20))
        elif expected_type == "blink":
            ratios = []
            for points in landmarks:
                eye_height = abs(points[0][1] - points[1][1]) or 1.0
                eye_width = abs(points[1][0] - points[0][0]) or 1.0
                ratios.append(eye_height / eye_width)
            movement_score = min(1.0, max(0.0, 1.0 - min(ratios) / max(ratios)) * 2.5)
        else:
            widths = [abs(points[3][0] - points[4][0]) for points in landmarks]
            movement_score = min(1.0, (max(widths) - min(widths)) / max(1.0, max(widths)) * 3)

        gray = cv2.cvtColor(images[0], cv2.COLOR_RGB2GRAY)
        texture = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        passive_score = min(1.0, texture / 120.0)
        score = 0.75 * movement_score + 0.25 * passive_score
        if score < self._min_score:
            return result("rejected", score, "liveness_check_failed")
        return result("accepted", score)
