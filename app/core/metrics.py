import threading
from collections import Counter

from app.core.service_history import buffer


class Metrics:
    """Lightweight in-process request metrics (reset on restart)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._total = 0
        self._by_status: Counter[str] = Counter()
        self._by_route: Counter[str] = Counter()
        self._latency_sum_ms = 0.0
        self._latency_max_ms = 0.0
        self._latency_count = 0

    def record_request(
        self, *, method: str, route: str, status: int, duration_seconds: float
    ) -> None:
        duration_ms = max(0.0, duration_seconds * 1000)
        if buffer and not route.startswith("/health/"):
            try:
                buffer.observe(status, duration_ms)
            except RuntimeError:
                pass  # A failed telemetry thread must never block the response.
        with self._lock:
            self._total += 1
            self._by_status[str(status)] += 1
            self._by_route[f"{method} {route}"] += 1
            self._latency_sum_ms += duration_ms
            self._latency_max_ms = max(self._latency_max_ms, duration_ms)
            self._latency_count += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            avg = self._latency_sum_ms / self._latency_count if self._latency_count else 0.0
            return {
                "requests_total": self._total,
                "by_status": dict(self._by_status),
                "by_route": dict(self._by_route.most_common(20)),
                "latency_ms": {
                    "count": self._latency_count,
                    "avg": round(avg, 2),
                    "max": round(self._latency_max_ms, 2),
                },
            }


metrics = Metrics()
