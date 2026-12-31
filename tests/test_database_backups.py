import base64
import os
import time
from io import BytesIO
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidTag

from app.backups import vault as v
from tests.test_web_security import AUTH, Authenticator, account, set_role  # noqa: F401

BASE = "/api/v1/admin/database-backups"


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "ROOT", tmp_path)
    monkeypatch.setenv("DATABASE_BACKUP_KEY", base64.b64encode(os.urandom(32)).decode())
    stamp = int(time.time())
    v.write_state("heartbeat", stamp)
    name = f"{stamp}-Manual-{uuid4().hex}.dump"
    with (tmp_path / name).open("wb") as stream:
        v.encrypt(BytesIO(b"PGDMP synthetic sample"), stream, stamp, 123)
    return name


def test_archive_integrity_and_retention(vault):
    path = v.archive(vault)
    data = path.read_bytes()
    assert b"synthetic" not in data
    decoded = BytesIO()
    stamp, size = v.decrypt(BytesIO(data), decoded)
    assert decoded.getvalue() == b"PGDMP synthetic sample" and size == 123
    for pos in (10, 36, len(data) - 1):
        tampered = bytearray(data)
        tampered[pos] ^= 1
        with pytest.raises(InvalidTag):
            v.decrypt(BytesIO(tampered))
    with pytest.raises(v.Problem):
        v.archive("../" + vault)
    with v.exclusive(), pytest.raises(v.Problem), v.exclusive():
        pytest.fail("lock bypass")
    v.prune(stamp + 14 * v.DAY)
    assert path.exists()
    v.prune(stamp + 14 * v.DAY + 1)
    assert not path.exists()
    assert v.history()[0]["action"] == "Retensi"


def test_web_permissions_and_restore(client, account, seed, vault):  # noqa: F811
    login, code, body = account
    key = Authenticator()
    login(onboarding_code=code, proof=key.respond(login(onboarding_code=code).json()))
    tokens = login(proof=key.respond(login().json())).json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}

    def step():
        path = AUTH + "web/step-up"
        prompt = client.post(path, headers=headers, json={"export_request": True}).json()
        assert client.post(
            path, headers=headers, json={"export_request": True, "proof": key.respond(prompt)}
        ).json()["verified"]

    def post(action, **fields):
        return client.post(BASE + "/" + action, headers=headers, json={"name": vault, **fields})

    assert client.get(BASE, headers=headers).json()["files"][0]["name"] == vault
    assert post("download").status_code == 403
    step()
    data = post("download").content
    assert data == v.archive(vault).read_bytes()
    assert post("delete").status_code == 403
    for raw, expected in ((data, 200), (data[:-1], 400)):
        response = client.post(
            BASE + "/upload/" + str(uuid4()) + "?final=true", headers=headers, content=raw
        )
        assert response.status_code == expected
    ticket = post("confirm").json()["ticket"]
    fields = {"ticket": ticket, "phrase": "RESTORE DATABASE", "password": body["password"]}
    assert post("restore", **fields).status_code == 403
    step()
    assert post("restore", **{**fields, "phrase": "wrong"}).status_code == 403
    assert not (v.ROOT / "job").exists()
    step()
    assert post("restore", **fields).status_code == 403
    fields["ticket"] = post("confirm").json()["ticket"]
    assert post("restore", **fields).status_code == 202
    assert v.read_state("job")["name"] == vault
    assert post("manual").status_code == 409
    set_role(seed, "hr_admin")
    assert client.get(BASE, headers=headers).status_code == 403
    for route in ["download", "delete", "confirm", "manual", "restore"]:
        assert post(route, **fields).status_code == 403


def test_space_and_maintenance(client, vault):
    with pytest.raises(v.Problem, match="Ruang"):
        v.check_space(2**63)
    v.write_state("maintenance", {"target": "candidate_test"})
    assert client.get(BASE).status_code == 503
    assert client.post("/api/v1/auth/login", json={}).status_code == 503
    assert client.get("/health/live").status_code == 200


def test_daily_job_runs_once(vault, monkeypatch):
    import asyncio

    from app.backups import database_worker as worker

    jobs = []

    async def collect(job):
        jobs.append(job)

    monkeypatch.setattr(worker, "execute", collect)
    v.write_state("schedule", "00:00")
    asyncio.run(worker.tick())
    asyncio.run(worker.tick())
    assert [job["kind"] for job in jobs] == ["Otomatis"]
    assert not (v.ROOT / "running").exists()
