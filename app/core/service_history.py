"""Shared, bounded operational samples, independent of the application DB and Redis."""

import json
import math
import os
import sqlite3
import sys
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

WINDOW = 30 * 24 * 60
TARGETS = {"pilot": 99.5, "initial": 99.9, "scale": 99.95}
LABELS = {
    "api": "API",
    "writable": "Akses tulis di luar pemeliharaan",
    "database": "PostgreSQL",
    "redis": "Redis",
    "geofence": "PostGIS",
    "storage": "Penyimpanan objek",
    "sos": "Antrean SOS",
    "notifications": "Worker notifikasi",
    "reports": "Worker laporan",
    "backup": "Cadangan",
    "disk": "Disk",
    "cpu": "CPU",
    "memory": "Memori",
    "tls": "Sertifikat HTTPS",
    "errors": "Galat API",
    "latency": "p95 API",
}
CORE = ("api", "database", "redis", "geofence", "storage", "sos")
PARTIAL = ("notifications", "reports", "writable")
THRESHOLDS = {
    "cpu": 85,
    "memory": 85,
    "disk": 80,
    "disk_critical": 90,
    "errors": 1,
    "latency": 2000,
    "tls": 30,
}


def backup_verified(state, environment):
    if environment.strip().lower() not in {"prod", "production"}:
        return True
    return state.get("verified") == ["base", "config", "database", "objects", "wal"]


@contextmanager
def history(directory):
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "service-monitor.sqlite", timeout=1)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS requests(minute INTEGER,ms INTEGER,n INTEGER,errors INTEGER,PRIMARY KEY(minute,ms))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS samples(minute INTEGER PRIMARY KEY,stage TEXT,state TEXT,details TEXT)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS incidents(minute INTEGER,signal TEXT,level TEXT,PRIMARY KEY(minute,signal))"
        )
        with db:
            yield db
    finally:
        db.close()


class RequestBuffer:
    """Only aggregate timing counters in middleware. Never block on files or network."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pending = Counter()
        self.writer = None

    def observe(self, status, ms):
        with self.lock:
            minute = int(time.time() // 60)
            self.pending[minute, min(60000, math.ceil(ms)), int(status >= 500)] += 1
            if self.writer is None or not self.writer.is_alive():
                self.writer = threading.Thread(target=self._write, daemon=True)
                self.writer.start()

    def _write(self):
        from app.core.config import get_settings

        while True:
            time.sleep(5)
            with self.lock:
                batch, self.pending = self.pending, Counter()
            if batch:
                try:
                    with history(Path(get_settings().cleanup_state_path).parent) as db:
                        store_requests(db, batch)
                        db.execute(
                            "DELETE FROM requests WHERE minute<?", (int(time.time() // 60) - 60,)
                        )
                except (OSError, sqlite3.Error):
                    # Losing telemetry must never interrupt attendance or SOS.
                    print("monitor request telemetry unavailable", file=sys.stderr, flush=True)


def store_requests(db, batch):
    db.executemany(
        """INSERT INTO requests VALUES (?,?,?,?)
        ON CONFLICT(minute,ms) DO UPDATE SET n=n+excluded.n, errors=errors+excluded.errors""",
        [(minute, ms, n, n * failed) for (minute, ms, failed), n in batch.items()],
    )


def requests(db, minute):
    rows = db.execute(
        "SELECT ms,n,errors FROM requests WHERE minute=? ORDER BY ms", (minute,)
    ).fetchall()
    count = sum(n for _, n, _ in rows)
    if not count:
        return {"requests": 0, "latency": None, "errors": None}
    rank = math.ceil(0.95 * count)
    for ms, n, _ in rows:
        rank -= n
        if rank <= 0:
            break
    return {"requests": count, "latency": ms, "errors": 100 * sum(e for _, _, e in rows) / count}


def classify(values):
    if any(values.get(k) is False for k in CORE):
        return "down"
    if any(values.get(k) is None for k in (*CORE, *PARTIAL)):
        return "unknown"
    return "partial" if any(not values[k] for k in PARTIAL) else "up"


def availability(db, minute, stage):
    counts = dict(
        db.execute(
            "SELECT state,count(*) FROM samples WHERE minute>? AND minute<=? AND stage=? GROUP BY state",
            (minute - WINDOW, minute, stage),
        )
    )
    observed = sum(counts.get(s, 0) for s in ("up", "partial", "down"))
    missing = WINDOW - observed
    percent = 100 * counts.get("up", 0) / WINDOW if not missing else None
    return {
        "stage": stage,
        "target": TARGETS[stage],
        "percent": percent,
        "missing": missing,
        "partial": counts.get("partial", 0),
        "down": counts.get("down", 0),
        "met": percent >= TARGETS[stage] if percent is not None else None,
    }


def levels(values, previous, limits):
    result = {}
    for key in (*CORE, *PARTIAL, "backup"):
        if values.get(key) is not True:
            result[key] = (
                "warning"
                if key == "writable"
                else "critical"
                if values.get(key) is False or key in ("sos", "backup")
                else "unknown"
            )
    for key, duration in (
        ("cpu", 10),
        ("memory", 10),
        ("errors", 5),
        ("latency", 5),
        ("disk", 1),
        ("tls", 1),
    ):
        window = [values, *previous[: duration - 1]]
        if values.get(key) is None:
            result[key] = "unknown"
        elif key == "tls":
            if values[key] <= limits[key]:
                result[key] = "warning"
        elif len(window) == duration and all(
            row.get(key) is not None and row[key] > limits[key] for row in window
        ):
            result[key] = (
                "critical" if key == "disk" and values[key] > limits["disk_critical"] else "warning"
            )
    return result


def record(directory, alerts, minute, stage, values, limits=None):
    if stage not in TARGETS:
        raise ValueError("Unknown monitor stage")
    limits = {**THRESHOLDS, **(limits or {})}
    with history(directory) as db:
        if db.execute("SELECT 1 FROM samples WHERE minute=?", (minute,)).fetchone():
            return
        recent = dict(
            db.execute(
                "SELECT minute,details FROM samples WHERE minute>=? AND minute<? AND stage=?",
                (minute - 9, minute, stage),
            )
        )
        previous = [
            json.loads(recent.get(minute - i, "{}")).get("values", {}) for i in range(1, 10)
        ]
        values = {**values, **requests(db, minute - 1)}
        current = levels(values, previous, limits)
        last = db.execute(
            "SELECT details FROM samples WHERE minute<? ORDER BY minute DESC LIMIT 1", (minute,)
        ).fetchone()
        before = json.loads(last[0])["levels"] if last else {}
        for key in sorted(set(before) | set(current)):
            if before.get(key) == current.get(key) or key not in LABELS:
                continue
            level = current.get(key, "recovered")
            if (level == "unknown" and key not in before) or (
                level == "recovered" and before.get(key) == "unknown"
            ):
                continue
            event = {"minute": minute, "signal": key, "level": level, "stage": stage}
            print(json.dumps(event), file=sys.stderr, flush=True)
            alerts.mkdir(parents=True, exist_ok=True)
            destination = alerts / f"{minute}-{key}.json"
            temp = destination.with_suffix(".tmp")
            temp.write_text(json.dumps(event))
            temp.replace(destination)
            db.execute("INSERT INTO incidents VALUES (?,?,?)", (minute, key, level))
        db.execute(
            "INSERT INTO samples VALUES (?,?,?,?)",
            (minute, stage, classify(values), json.dumps({"values": values, "levels": current})),
        )
        db.execute("DELETE FROM requests WHERE minute<?", (minute - 60,))
        for table in ("samples", "incidents"):
            db.execute(f"DELETE FROM {table} WHERE minute<=?", (minute - WINDOW,))


def signals(directory, minute):
    """Small, fixed-size projection for the existing Super Admin health endpoint."""
    missing = {
        "key": "background_jobs",
        "label": "Monitor layanan",
        "status": "unknown",
        "detail": "Belum ada sampel monitor yang mutakhir.",
        "source": "application",
        "checked_at": None,
    }
    path = directory / "service-monitor.sqlite"
    if not path.exists():
        return [missing]
    try:
        with history(directory) as db:
            row = db.execute(
                "SELECT minute,stage,details FROM samples ORDER BY minute DESC LIMIT 1"
            ).fetchone()
            if not row or not 0 <= minute - row[0] <= 2:
                return [missing]
            stamp, stage, raw = row
            report = availability(db, stamp, stage)
            recent = db.execute(
                "SELECT minute,signal,level FROM incidents ORDER BY minute DESC,signal LIMIT 8"
            ).fetchall()
        details = json.loads(raw)
        checked = datetime.fromtimestamp(stamp * 60, UTC)
        result = []

        def add(key, label, status, detail):
            result.append(
                {
                    "key": key,
                    "label": label,
                    "status": status,
                    "detail": detail,
                    "checked_at": checked,
                    "source": "application",
                }
            )

        for key, label in LABELS.items():
            value = details["values"].get(key)
            level = details["levels"].get(key)
            status = (
                "unknown"
                if value is None
                else {"critical": "unavailable", "warning": "degraded"}.get(level, "operational")
            )
            detail = (
                "Belum terukur."
                if value is None
                else "Merespons."
                if value is True
                else "Periksa dependensi dan log operasi."
                if value is False
                else f"{value:.2f} " + {"latency": "ms", "tls": "hari"}.get(key, "%")
            )
            if key in ("errors", "latency"):
                detail += f" · {details['values']['requests']} permintaan pada menit sebelumnya."
            add("monitor_" + key, label, status, detail)
        score = "Data belum cukup" if report["missing"] else f"{report['percent']:.4f}%"
        add(
            "availability",
            "Ketersediaan 30 hari",
            "unknown" if report["missing"] else "operational" if report["met"] else "degraded",
            f"{score} · target {report['target']}% ({stage}). Menit tanpa data {report['missing']}, parsial {report['partial']}, terhenti {report['down']}.",
        )
        for when, key, level in recent:
            if key in LABELS:
                detail = {
                    "critical": "Kritis",
                    "warning": "Peringatan",
                    "unknown": "Pengukuran hilang",
                    "recovered": "Pulih",
                }[level]
                add(
                    f"incident_{when}_{key}",
                    f"Riwayat · {LABELS[key]}",
                    {
                        "critical": "unavailable",
                        "warning": "degraded",
                        "unknown": "unknown",
                        "recovered": "operational",
                    }[level],
                    f"{datetime.fromtimestamp(when * 60, UTC):%d/%m %H:%M} UTC · {detail}",
                )
        return result
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
        return [missing]


buffer = RequestBuffer() if os.getenv("MONITOR_REQUESTS") == "1" else None
