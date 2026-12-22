from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Settings
from app.core.exceptions import AIServiceUnavailableError


@dataclass(frozen=True)
class EmbeddingResult:
    vector: np.ndarray
    model_name: str
    model_version: str
    dimension: int


class FaceEmbeddingService(ABC):
    @abstractmethod
    def embed(self, aligned_face: np.ndarray) -> EmbeddingResult:
        raise RuntimeError("Abstract embedding method called directly")

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise RuntimeError("Abstract embedding method called directly")

    @property
    @abstractmethod
    def model_version(self) -> str:
        raise RuntimeError("Abstract embedding method called directly")

    @property
    @abstractmethod
    def dimension(self) -> int:
        raise RuntimeError("Abstract embedding method called directly")


class ONNXArcFaceEmbeddingService(FaceEmbeddingService):
    """ArcFace LResNet100E-IR inference using a mounted ONNX model file."""

    def __init__(self, settings: Settings):
        path = Path(settings.biometric_recognizer_model_path)
        if not path.exists():
            raise AIServiceUnavailableError(
                "Face recognition model is not installed on this worker"
            )
        try:
            import onnxruntime as ort

            self._session = ort.InferenceSession(
                str(path.resolve()), providers=["CPUExecutionProvider"]
            )
        except Exception:
            raise AIServiceUnavailableError("Face recognition model could not be loaded") from None
        inputs = self._session.get_inputs()
        outputs = self._session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1:
            raise AIServiceUnavailableError("Face recognition model has an unexpected signature")
        self._input_name = inputs[0].name
        self._output_name = outputs[0].name
        self._model_name = settings.biometric_recognition_model_name
        self._model_version = settings.biometric_recognition_model_version
        self._dimension = settings.biometric_embedding_dimension

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, aligned_face: np.ndarray) -> EmbeddingResult:
        if aligned_face.shape[:2] != (112, 112):
            aligned_face = cv2.resize(aligned_face, (112, 112), interpolation=cv2.INTER_AREA)
        normalized = (aligned_face.astype(np.float32) - 127.5) / 127.5
        batch = np.transpose(normalized, (2, 0, 1))[np.newaxis, ...]
        raw = self._session.run([self._output_name], {self._input_name: batch})[0]
        vector = np.asarray(raw, dtype=np.float32).reshape(-1)
        if vector.size != self._dimension:
            raise AIServiceUnavailableError(
                "Face recognition model returned an unexpected embedding dimension"
            )
        norm = float(np.linalg.norm(vector))
        if norm <= 0:
            raise AIServiceUnavailableError("Face recognition model returned an invalid embedding")
        vector = vector / norm
        return EmbeddingResult(
            vector=vector, model_name=self._model_name,
            model_version=self._model_version, dimension=self._dimension,
        )
