"""Offline two-host checks using synthetic settings, no application database."""

import asyncio
import base64
import secrets
import ssl
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core import cluster_maintenance as mirror
from app.core.cluster import database_connect_args
from app.core.exceptions import ValidationError
from app.services import storage_profile_service as storage


def test_secondary_verifies_database_server_identity():
    config = SimpleNamespace(
        cluster_node="secondary",
        database_url="postgresql+asyncpg://10.1.2.3:5432/attendance",
        db_tls_ca_b64="invalid",
    )
    with pytest.raises(ValueError, match="DB_TLS_CA_B64"):
        database_connect_args(config)
    root = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
    config.db_tls_ca_b64 = base64.b64encode(ssl.DER_cert_to_PEM_cert(root).encode()).decode()
    context = database_connect_args(config)["ssl"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert context.get_ca_certs(binary_form=True) == [root]
    config.cluster_node = "primary"
    assert database_connect_args(config) == {}


async def test_secondary_only_serves_matching_healthy_cluster(monkeypatch):
    cache = AsyncMock()
    cache.__aenter__.return_value = cache
    monkeypatch.setattr(mirror, "get_maintenance_pool", lambda: None)
    monkeypatch.setattr(mirror, "Redis", lambda **kwargs: cache)
    monkeypatch.setattr(mirror.maintenance, "status", lambda settings: {"state": "normal"})
    cfg = main.settings.model_copy(
        update={
            "cluster_node": "primary",
            "cluster_release": "a" * 40,
            "secret_key": secrets.token_hex(32),
        }
    )
    published = asyncio.Event()
    cache.set.side_effect = lambda *args, **kwargs: published.set()
    publisher = asyncio.create_task(mirror.publish(cfg))
    try:
        await asyncio.wait_for(published.wait(), 1)
    finally:
        publisher.cancel()
        with pytest.raises(asyncio.CancelledError):
            await publisher
    key, payload = cache.set.await_args.args
    assert key == mirror.KEY and cache.set.await_args.kwargs == {"ex": 10}
    assert cfg.secret_key.encode() not in payload
    cfg.cluster_node = "secondary"
    cache.get.return_value = payload
    assert await mirror.current(cfg) == {"state": "normal"}
    for field in (
        "cluster_release",
        "storage_secret_key",
        "device_web_bff_key",
        "secret_key",
        "attendance_evidence_s3_bucket",
        "web_mfa_origin",
    ):
        changed = cfg.model_copy(update={field: secrets.token_hex(20)})
        assert await mirror.current(changed) == mirror.UNAVAILABLE
    stale = b'[0, {"state": "normal"}]'
    for invalid in (None, payload[:-1], b"invalid", mirror.signature(cfg, stale) + stale):
        cache.get.return_value = invalid
        assert await mirror.current(cfg) == mirror.UNAVAILABLE
    cache.get.side_effect = OSError()
    assert await mirror.current(cfg) == mirror.UNAVAILABLE


def test_secondary_does_not_launch_jobs_or_serve_when_unavailable(monkeypatch):
    monkeypatch.setattr(main.settings, "cluster_node", "secondary")
    monkeypatch.setattr(main, "run_periodically", lambda: pytest.fail("unexpected job"))
    monkeypatch.setattr(main, "_probe_database", AsyncMock())
    monkeypatch.setattr(main, "_probe_redis", AsyncMock())
    monkeypatch.setattr(mirror, "current", AsyncMock(return_value=mirror.UNAVAILABLE))
    with TestClient(main.app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/lb").status_code == 503
        assert client.post("/api/v1/auth/login").status_code == 503
        assert client.get("/api/v1/auth/permissions").status_code == 503
        mirror.current.return_value = {"state": "normal"}
        target = AsyncMock()
        monkeypatch.setattr(storage, "get_active_target", target)
        assert client.get("/health/lb").status_code == 200
        target.side_effect = ValueError("private")
        response = client.get("/health/lb")
        assert response.status_code == 503 and response.json() == {"status": "unavailable"}


@pytest.mark.parametrize("backend,endpoint", [("local", None), ("s3", "http://storage")])
def test_cluster_rejects_local_or_insecure_profiles(monkeypatch, backend, endpoint):
    monkeypatch.setattr(main.settings, "cluster_node", "primary")
    with pytest.raises(ValidationError, match="S3"):
        storage._target_from_profile(SimpleNamespace(backend=backend, endpoint_url=endpoint))


@pytest.mark.parametrize(
    "route",
    [
        "admin/database-backups",
        "admin/database-backups/download",
        "admin/system-health",
        "reports/governance?period=today",
    ],
)
def test_secondary_rejects_operations_with_primary_local_state(monkeypatch, route):
    monkeypatch.setattr(main.settings, "cluster_node", "secondary")
    monkeypatch.setattr(mirror, "current", AsyncMock(return_value={"state": "normal"}))
    with TestClient(main.app) as client:
        response = client.get(f"/api/v1/{route}")
        assert response.status_code == 503
        assert response.json()["code"] == "primary_required"
        assert response.headers["Cache-Control"] == "no-store"


def test_load_balancer_drops_failed_dependency_and_rejoins(monkeypatch):
    monkeypatch.setattr(main.settings, "cluster_node", "secondary")
    monkeypatch.setattr(mirror, "current", AsyncMock(return_value={"state": "normal"}))
    monkeypatch.setattr(storage, "get_active_target", AsyncMock())
    db, cache = AsyncMock(), AsyncMock()
    monkeypatch.setattr(main, "_probe_database", db)
    monkeypatch.setattr(main, "_probe_redis", cache)
    with TestClient(main.app) as client:
        for dependency in (db, cache):
            dependency.side_effect = RuntimeError("synthetic")
            assert client.get("/health/lb").status_code == 503
            dependency.side_effect = None
            assert client.get("/health/lb").status_code == 200
