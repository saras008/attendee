import asyncio
import base64
import json
from unittest.mock import AsyncMock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.backups import cutover, vault


@pytest.mark.parametrize("mode", ["valid", "expired", "wrong", "replayed", "altered"])
def test_independent_cutover(monkeypatch, tmp_path, mode):
    monkeypatch.setattr(vault, "ROOT", tmp_path)
    monkeypatch.setenv("APP_ENV", "production")
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    monkeypatch.setenv("CUTOVER_PUBLIC_KEY", base64.b64encode(raw).decode())
    previous = []

    async def sign(_):
        document = (tmp_path / "cutover.json").read_bytes()
        challenge = json.loads(document)
        assert challenge["pre_restore"] == "safe"
        signer = Ed25519PrivateKey.generate() if mode == "wrong" else key
        if mode == "altered":
            document = document.replace(b"candidate_one", b"candidate_two")
        previous.append(signer.sign(document))
        (tmp_path / f"cutover-{challenge['nonce']}.sig").write_bytes(previous[0])

    monkeypatch.setattr(cutover.asyncio, "sleep", sign)

    def attempt():
        asyncio.run(
            cutover.approve(
                cutover.authority(),
                actor=vault.SYSTEM,
                archive="saved",
                pre_restore="safe",
                candidate="candidate_one",
                reviews=0,
                lifetime=0 if mode == "expired" else 60,
            )
        )

    if mode in ("valid", "replayed"):
        attempt()
        assert len(list(tmp_path.glob("approved-*.json"))) == 1
    if mode != "valid":
        with pytest.raises(vault.Problem):
            attempt()
    assert not (tmp_path / "cutover.json").exists()
    assert not list(tmp_path.glob("*.sig"))


def test_missing_authority_stops_before_maintenance(monkeypatch, tmp_path):
    from app.backups.database_worker import restore

    monkeypatch.setattr(vault, "ROOT", tmp_path)
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.delenv("CUTOVER_PUBLIC_KEY", raising=False)
    admin = AsyncMock()
    with pytest.raises(vault.Problem, match="Kunci publik"):
        asyncio.run(restore(admin, "saved", vault.SYSTEM, 1, authorization={"expires": 10**11}))
    admin.execute.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_renamed_archive_rejected_before_restore(tmp_path):
    from app.backups.database_worker import check_version

    archive = tmp_path / "backup"
    archive.write_bytes(b"original")
    stat = archive.stat()
    version = [stat.st_ino, stat.st_size, stat.st_mtime_ns]
    with archive.open("rb") as source:
        check_version(source, version)
    replacement = tmp_path / "changed"
    replacement.write_bytes(b"replaced")
    replacement.replace(archive)
    with archive.open("rb") as source, pytest.raises(vault.Problem):
        check_version(source, version)


@pytest.mark.parametrize("denial", ["review", "session"])
def test_worker_never_switches_on_denial(monkeypatch, tmp_path, denial):
    from contextlib import asynccontextmanager
    from unittest.mock import MagicMock

    from app.backups import database_worker as worker

    monkeypatch.setattr(vault, "ROOT", tmp_path)
    archive = tmp_path / ("1234567890-Manual-" + "a" * 32 + ".dump")
    archive.write_bytes(b"fixture")
    stat = archive.stat()
    authorization = {
        "expires": 10**11,
        "archive_version": [stat.st_ino, stat.st_size, stat.st_mtime_ns],
        "version": 1,
        "family": "test",
    }
    admin = AsyncMock()
    live = MagicMock()
    live.fetchval = AsyncMock(side_effect=[True, False])
    live.execute = AsyncMock()

    @asynccontextmanager
    async def connect(_):
        yield live

    monkeypatch.setattr(worker, "connect", connect)
    monkeypatch.setattr(worker, "pg_space", lambda _: None)
    monkeypatch.setattr(worker, "dump", lambda *_: "pre")
    monkeypatch.setattr(worker, "load", lambda *_: None)
    monkeypatch.setattr(vault, "decrypt", lambda _: (1234567890, 10))
    monkeypatch.setattr(cutover, "authority", lambda: object())
    monkeypatch.setattr("app.security.database_roles.grant", AsyncMock())
    reconcile = AsyncMock(return_value=0)
    monkeypatch.setattr(worker, "reconcile", reconcile)
    approve = AsyncMock(side_effect=vault.Problem("denied") if denial == "review" else None)
    monkeypatch.setattr(cutover, "approve", approve)
    with pytest.raises(vault.Problem, match="denied|Sesi pemohon"):
        asyncio.run(
            worker.restore(admin, archive.name, vault.SYSTEM, 10, authorization=authorization)
        )
    reconcile.assert_awaited_once()
    approve.assert_awaited_once()
    for call in admin.execute.await_args_list:
        assert "ALTER DATABASE attendance" not in call.args[0]
        assert "RENAME TO" not in call.args[0]
        assert "pg_terminate_backend" not in call.args[0]
