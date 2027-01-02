"""Offline tests for the staging-only web probe."""

import asyncio
import json

import httpx
import pytest

from scripts.staging_capacity import MIX, PATHS, sessions, wave

ORIGIN = "https://staging.example.test"


def fixture(path):
    data = {
        "environment": "staging",
        "origin": ORIGIN,
        "synthetic": True,
        "sessions": {
            k: [f"synthetic-only-{k}-{i:04d}" for i in range(MIX.count(k) * 100)] for k in PATHS
        },
    }
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return data


def test_rejects_wrong_origin_permissions_or_reused_session(tmp_path):
    path = tmp_path / "input"
    data = fixture(path)
    assert len(sessions(path, ORIGIN)) == 1000
    for origin in ("http://staging.example.test", "https://other.example.test", ORIGIN + "/bad"):
        with pytest.raises(ValueError):
            sessions(path, origin)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        sessions(path, ORIGIN)
    path.chmod(0o600)
    data["sessions"]["portal"][0] = data["sessions"]["history"][0]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        sessions(path, ORIGIN)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 302, 503])
async def test_reports_per_route_without_cookies(tmp_path, status):
    path = tmp_path / "input"
    fixture(path)
    jobs = sessions(path, ORIGIN)[:10]
    seen = set()

    async def handler(request):
        await asyncio.sleep(0)
        assert request.url.path.startswith("/api/backend/")
        seen.add(request.headers["cookie"])
        if request.url.path.endswith("/me"):
            return httpx.Response(200, json={"items": [{}] * 7, "total": 7})
        return httpx.Response(status, json={"sites": [], "summary": {}, "generated_at": "now"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        report = await wave(client, ORIGIN, jobs)
    assert seen == {"sa_access=" + v for _, v in jobs}
    assert report["client_pass"] == (status == 200)
    assert "synthetic-only" not in json.dumps(report)
