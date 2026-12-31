"""Synthetic dependency and telemetry exercises. No external requests or alert delivery."""

import json
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import service_history as h
from app.core.config import get_settings
from app.jobs import priority_worker as worker
from app.jobs import service_monitor as monitor
from tests.conftest import auth_headers, engine


def normal():
    return {
        **dict.fromkeys((*h.CORE, *h.PARTIAL, "backup"), True),
        "disk": 40,
        "tls": 50,
        "cpu": 10,
        "memory": 50,
    }


def test_cross_process_histogram_thresholds_and_clear(tmp_path):
    alerts = tmp_path / "alerts"
    for minute in range(1, 11):
        with h.history(tmp_path) as db:
            h.store_requests(db, {(minute - 1, 50, 0): 94})
        with h.history(tmp_path) as db:
            h.store_requests(db, {(minute - 1, 2001, 1): 6})
            assert h.requests(db, minute - 1) == {"requests": 100, "latency": 2001, "errors": 6}
        h.record(
            tmp_path,
            alerts,
            minute,
            "pilot",
            {**normal(), "cpu": 86, "memory": 86, "tls": 30, "disk": 91},
        )
    assert sorted(p.name for p in alerts.iterdir()) == [
        "1-disk.json",
        "1-tls.json",
        "10-cpu.json",
        "10-memory.json",
        "5-errors.json",
        "5-latency.json",
    ]
    with h.history(tmp_path) as db:
        h.store_requests(db, {(10, 300, 0): 100})
    h.record(tmp_path, alerts, 11, "pilot", normal())
    assert len(list(alerts.glob("11-*.json"))) == 6
    assert all(
        json.loads(item.read_text())["level"] == "recovered" for item in alerts.glob("11-*.json")
    )
    assert h.signals(tmp_path, 14)[0]["status"] == "unknown"


@pytest.mark.parametrize(("stage", "met"), [("pilot", True), ("initial", False), ("scale", False)])
def test_availability_missing_stage_and_partial(tmp_path, stage, met):
    assert h.classify({**normal(), "storage": None}) == "unknown"
    assert h.classify({**normal(), "reports": False}) == "partial"
    assert h.classify({**normal(), "database": False}) == "down"
    with h.history(tmp_path) as db:
        db.executemany(
            "INSERT INTO samples VALUES (?,?,?,?)",
            (
                (i, stage, "down" if i <= 20 else "partial" if i <= 44 else "up", "{}")
                for i in range(1, h.WINDOW + 1)
            ),
        )
        result = h.availability(db, h.WINDOW, stage)
        assert result["down"] == 20 and result["partial"] == 24 and result["met"] is met
        assert result["percent"] == pytest.approx(100 * (h.WINDOW - 44) / h.WINDOW)
        assert h.availability(db, h.WINDOW + 1, stage)["percent"] is None
        db.execute("UPDATE samples SET stage='other' WHERE minute=1")
        result = h.availability(db, h.WINDOW, stage)
        assert result["met"] is None and result["missing"] == 1


def test_worker_failure_with_live_api_and_independent_alerts(
    tmp_path, client, seed, employee, monkeypatch, capsys
):
    # Probes bypass get_db. Use the fixture's NullPool so the TestClient
    # never reuses a connection bound to a previous test's event loop.
    monkeypatch.setattr(monitor, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    settings = get_settings()
    monkeypatch.setattr(settings, "cleanup_state_path", str(tmp_path / "cleanup.json"))
    backup = tmp_path / "health.json"
    monkeypatch.setattr(settings, "backup_state_path", str(backup))
    now = datetime.now(UTC)
    assert not monitor._backup()
    for status, hours in (("failed", 0), ("incomplete", 0), ("ok", 27), ("ok", -1), ("ok", 0)):
        backup.write_text(
            json.dumps({"status": status, "checked_at": (now - timedelta(hours=hours)).isoformat()})
        )
        assert monitor._backup() == (status == "ok" and hours == 0)
    with monkeypatch.context() as patch:
        patch.setattr(settings, "app_env", "production")
        assert not monitor._backup()
        backup.write_text(
            json.dumps(
                {
                    "status": "ok",
                    "checked_at": now.isoformat(),
                    "verified": ["base", "config", "database", "objects", "wal"],
                }
            )
        )
        assert monitor._backup()
    for lane in worker.INTERVAL:
        worker.heartbeat(lane, True)
    assert client.get("/health/live").status_code == 200
    for key in ("_api", "_redis", "_storage", "_writable"):
        monkeypatch.setattr(monitor, key, AsyncMock(return_value=True))
    monkeypatch.setattr(monitor, "_tls", lambda: 80)
    monkeypatch.setattr(monitor, "_memory", lambda: 10)
    monkeypatch.setattr(monitor, "_load", AsyncMock(return_value=15))
    minute = int(time.time() // 60)
    alerts = tmp_path / "independent"

    def sample(offset):
        data = client.portal.call(monitor.probe, tmp_path)
        assert data["api"] and data["geofence"]
        h.record(tmp_path, alerts, minute + offset, "pilot", data)

    sample(-3)
    worker.state_file("reports").unlink()
    worker.heartbeat("sos", False)
    with monkeypatch.context() as patch:
        patch.setattr(
            monitor, "_database", AsyncMock(side_effect=RuntimeError("private-synthetic-dsn"))
        )
        sample(-2)
        sample(-1)
    assert client.get("/health/live").status_code == 200
    worker.heartbeat("reports", True)
    worker.heartbeat("sos", True)
    sample(0)
    for key in ("reports", "sos", "database"):
        states = [json.loads(p.read_text())["level"] for p in sorted(alerts.glob(f"*-{key}.json"))]
        assert states == ["critical", "recovered"]
    assert "private-synthetic-dsn" not in capsys.readouterr().err
    url = "/api/v1/admin/system-health"
    assert client.get(url, headers=employee["headers"]).status_code == 403
    response = client.get(url, headers=auth_headers(client))
    assert response.status_code == 200, response.text
    signals = {item["key"]: item for item in response.json()["signals"]}
    assert signals["monitor_reports"]["status"] == "operational"
    assert signals["availability"]["status"] == "unknown"
    assert "Data belum cukup" in signals["availability"]["detail"]
    assert "private-synthetic-dsn" not in response.text


@pytest.mark.asyncio
async def test_api_monitor_requires_readiness(monkeypatch):
    from unittest.mock import AsyncMock

    import httpx

    monkeypatch.setenv("MONITOR_API", "http://synthetic")
    request = AsyncMock(side_effect=[
        httpx.Response(503, json={"status": "unavailable"}),
        httpx.Response(200, json={"status": "ready"}),
    ])
    monkeypatch.setattr(httpx.AsyncClient, "get", request)
    assert not await monitor._api()
    assert await monitor._api()
    request.assert_awaited_with("http://synthetic/health/ready")
