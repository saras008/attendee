from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_liveness_endpoint():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness_degradation_and_recovery(monkeypatch, caplog):
    import logging
    from unittest.mock import AsyncMock

    from app import main

    db = AsyncMock()
    cache = AsyncMock()
    monkeypatch.setattr(main, "_probe_database", db)
    monkeypatch.setattr(main, "_probe_redis", cache)
    monkeypatch.setattr(app.state, "unavailable_dependencies", (), raising=False)
    caplog.set_level(logging.INFO, logger="smart_attendance")
    for probe in (db, cache):
        probe.side_effect = RuntimeError("synthetic-private-connection")
        for _ in range(2):
            response = client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {"status": "unavailable"}
            assert client.get("/health/live").status_code == 200
        probe.side_effect = None
        assert client.get("/health/ready").status_code == 200
    assert caplog.messages.count("readiness degraded") == 2
    assert caplog.messages.count("readiness recovered") == 2
    assert "synthetic-private-connection" not in caplog.text


def test_required_receipt_standby_controls_readiness(monkeypatch):
    from unittest.mock import AsyncMock

    from app import main

    monkeypatch.setattr(main, "_probe_redis", AsyncMock())
    monkeypatch.setattr(main.settings, "app_env", "production")
    monkeypatch.setattr(main.settings, "receipt_standby", "")
    replay = AsyncMock(side_effect=RuntimeError("synthetic"))
    monkeypatch.setattr(main.receipts, "wait_replay", replay)
    monkeypatch.setattr(app.state, "unavailable_dependencies", (), raising=False)
    with TestClient(app) as session:
        assert session.get("/health/ready").status_code == 503
        replay.assert_not_awaited()
        monkeypatch.setattr(main.settings, "receipt_standby", "synthetic")
        assert session.get("/health/ready").status_code == 503
        assert session.get("/health/live").status_code == 200
        replay.side_effect = None
        assert session.get("/health/ready").status_code == 200
        assert replay.await_count == 2
