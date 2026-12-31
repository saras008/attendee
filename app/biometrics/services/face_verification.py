from dataclasses import dataclass

import numpy as np

from app.core.config import Settings


@dataclass(frozen=True)
class VerificationDecision:
    status: str
    similarity_score: float
    rejection_reason: str | None = None


class FaceVerificationService:
    """Cosine-similarity 1:1 comparator. Scores are not identity probabilities."""

    def __init__(self, settings: Settings):
        self._threshold = settings.biometric_similarity_threshold
        self._calibrated = settings.biometric_threshold_calibrated

    @property
    def threshold(self) -> float:
        return self._threshold

    def compare(self, candidate: np.ndarray, enrolled: np.ndarray) -> VerificationDecision:
        left = np.asarray(candidate, dtype=np.float32).reshape(-1)
        right = np.asarray(enrolled, dtype=np.float32).reshape(-1)
        if left.size == 0 or right.size == 0 or left.size != right.size:
            return VerificationDecision("rejected", 0.0, "embedding_dimension_mismatch")
        if not np.isfinite(left).all() or not np.isfinite(right).all():
            return VerificationDecision("rejected", 0.0, "invalid_embedding")
        left_norm = float(np.linalg.norm(left))
        right_norm = float(np.linalg.norm(right))
        if not (0 < left_norm < np.inf and 0 < right_norm < np.inf):
            return VerificationDecision("rejected", 0.0, "invalid_embedding")
        score = float(np.dot(left / left_norm, right / right_norm))
        if score < self._threshold:
            return VerificationDecision("rejected", round(score, 6), "similarity_below_threshold")
        if not self._calibrated:
            return VerificationDecision(
                "review_required", round(score, 6), "threshold_not_calibrated"
            )
        return VerificationDecision("verified", round(score, 6))
