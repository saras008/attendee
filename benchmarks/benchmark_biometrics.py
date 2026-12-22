"""Measure local CPU inference cost for the Phase 3 biometric components.

This benchmark measures throughput/latency only. It does not measure recognition
accuracy and does not use real face images.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

# Use inert local values so this script does not depend on a deployment .env file.
os.environ["SECRET_KEY"] = "benchmark-only-secret-key-not-for-deployment"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://benchmark:benchmark@localhost:5432/benchmark"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "Benchmark-Only-Password-123!"
os.environ["BIOMETRIC_ENCRYPTION_KEYS_JSON"] = json.dumps(
    {"bench": base64.b64encode(bytes(range(32))).decode("ascii")}
)
os.environ["BIOMETRIC_ACTIVE_KEY_VERSION"] = "bench"
os.environ["BIOMETRIC_REQUIRE_ONNX_MODELS"] = "true"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import onnxruntime as ort  # noqa: E402

from app.biometrics.services.biometric_encryption import BiometricEncryptionService  # noqa: E402
from app.biometrics.services.face_detection import build_face_detection_service  # noqa: E402
from app.biometrics.services.face_embedding import ONNXArcFaceEmbeddingService  # noqa: E402
from app.core.config import get_settings  # noqa: E402


def _cpu_model() -> str:
    if sys.platform == "darwin":
        try:
            return subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    return platform.processor() or "unknown"


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * percentile))))
    return round(ordered[index], 3)


def _summarize(samples_ms: list[float]) -> dict:
    mean = statistics.fmean(samples_ms)
    return {
        "iterations": len(samples_ms),
        "mean_ms": round(mean, 3),
        "median_ms": round(statistics.median(samples_ms), 3),
        "p95_ms": _percentile(samples_ms, 0.95),
        "min_ms": round(min(samples_ms), 3),
        "max_ms": round(max(samples_ms), 3),
        "ops_per_second": round(1000.0 / mean, 2) if mean else None,
    }


def _benchmark(function, *, iterations: int, warmup: int) -> dict:
    for _ in range(warmup):
        function()
    samples: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        function()
        samples.append((time.perf_counter() - started) * 1000.0)
    return _summarize(samples)


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    settings = get_settings()
    detector = build_face_detection_service(settings)
    embedder = ONNXArcFaceEmbeddingService(settings)
    encryption = BiometricEncryptionService(settings)

    rng = np.random.default_rng(20261126)
    detection_image = rng.integers(20, 235, size=(240, 320, 3), dtype=np.uint8)
    aligned_face = rng.integers(0, 255, size=(112, 112, 3), dtype=np.uint8)
    vector = rng.standard_normal(settings.biometric_embedding_dimension).astype(np.float32)
    vector /= np.linalg.norm(vector)
    template_ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())

    def detect() -> None:
        detector.detect(detection_image)

    def embed() -> None:
        embedder.embed(aligned_face)

    def encrypt_decrypt() -> None:
        ciphertext, nonce, key_version = encryption.encrypt(
            vector,
            organization_id=template_ids[0],
            employee_id=template_ids[1],
            template_id=template_ids[2],
        )
        encryption.decrypt(
            ciphertext,
            nonce,
            key_version=key_version,
            organization_id=template_ids[0],
            employee_id=template_ids[1],
            template_id=template_ids[2],
        )

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "platform": platform.platform(),
            "cpu_model": _cpu_model(),
            "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
            "onnxruntime": ort.__version__,
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "onnx_execution_provider": "CPUExecutionProvider",
            "model_inference_threading": "single-threaded component benchmark",
        },
        "models": {
            "detector": {
                "name": detector.model_name,
                "version": detector.model_version,
                "path": settings.biometric_detector_model_path,
                "sha256": _sha256(settings.biometric_detector_model_path),
            },
            "recognizer": {
                "name": embedder.model_name,
                "version": embedder.model_version,
                "path": settings.biometric_recognizer_model_path,
                "sha256": _sha256(settings.biometric_recognizer_model_path),
                "embedding_dimension": embedder.dimension,
            },
        },
        "inputs": {
            "detection_image": "320x240 RGB random noise",
            "aligned_face": "112x112 RGB random noise",
            "template": f"{settings.biometric_embedding_dimension}-float32 vector",
        },
        "results": {
            "face_detection_yunet": _benchmark(detect, iterations=30, warmup=5),
            "face_embedding_arcface_int8": _benchmark(embed, iterations=30, warmup=5),
            "aes_gcm_encrypt_decrypt": _benchmark(encrypt_decrypt, iterations=500, warmup=50),
        },
        "caveats": [
            "Latency only; no accuracy, FAR, FRR, or PAD evaluation is performed.",
            "Random images are used; real camera/input preprocessing may differ.",
            "Results are specific to the reported CPU and process conditions.",
        ],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
