import base64
import json
import os
import time

import pytest
from cryptography.exceptions import InvalidTag

from app.backups import verified_cycle as cycle


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle.vault, "ROOT", tmp_path)
    monkeypatch.setenv("DATABASE_BACKUP_KEY", base64.b64encode(os.urandom(32)).decode())
    dirs = [tmp_path / name for name in ("export", "local", "remote")]
    for directory in dirs:
        directory.mkdir(mode=0o700)
    for part in cycle.PARTS:
        (dirs[0] / part).write_bytes(b"private " + part.encode())
    return (*dirs, tmp_path / "health.json")


def test_verified_copies(paths, monkeypatch):
    export, local, remote, state = paths
    monkeypatch.setattr(cycle, "separate", lambda *_: True)
    cycle.run(*paths)
    health = json.loads(state.read_text())
    assert health["verified"] == cycle.PARTS and health["status"] == "ok"
    for root in (local, remote):
        folder = root / health["cycle"]
        assert (folder / "verified").exists()
        assert b"private" not in (folder / "database").read_bytes()
    (export / "objects").unlink()
    with pytest.raises(FileNotFoundError):
        cycle.run(*paths)
    assert json.loads(state.read_text())["status"] == "failed"
    assert (folder / "verified").exists()


@pytest.mark.parametrize("fault", ["same", "stale", "link", "truncated", "corrupt"])
def test_reject_invalid_cycle(paths, monkeypatch, fault):
    export, _local, remote, state = paths
    if fault != "same":
        monkeypatch.setattr(cycle, "separate", lambda *_: True)
    if fault == "stale":
        os.utime(export / "wal", (time.time(), time.time() - 400))
    if fault == "link":
        (export / "config").unlink()
        (export / "config").symlink_to(export / "base")
    if fault == "truncated":
        (export / "objects").write_bytes(b"")
    if fault == "corrupt":
        original = cycle.shutil.copyfileobj

        def damage(src, out):
            original(src, out)
            out.write(b"x")

        monkeypatch.setattr(cycle.shutil, "copyfileobj", damage)
    with pytest.raises((cycle.vault.Problem, InvalidTag)):
        cycle.run(*paths)
    assert json.loads(state.read_text()) == {"status": "failed", "verified": []}
    assert not list(remote.glob("*/verified"))


@pytest.mark.parametrize("fault", ["none", "missing", "key", "link", "swap", "existing", "marker"])
def test_remote_only_recovery(paths, monkeypatch, fault):
    from app.backups.recover_cycle import recover

    export, local, remote, state = paths
    monkeypatch.setattr(cycle, "separate", lambda *_: True)
    manifest = cycle.seal(export, local, remote)
    folder = remote / manifest["cycle"]
    dest = state.parent / "candidate"
    if fault == "missing":
        (folder / "wal").unlink()
    elif fault == "key":
        monkeypatch.setenv("DATABASE_BACKUP_KEY", base64.b64encode(os.urandom(32)).decode())
    elif fault == "link":
        (folder / "wal").unlink()
        (folder / "wal").symlink_to(folder / "objects")
    elif fault == "swap":
        (folder / "objects").replace(folder / "wal")
    elif fault == "existing":
        dest.write_bytes(b"keep")
    elif fault == "marker":
        (folder / "verified").unlink()
    if fault == "none":
        assert recover(folder, dest) == manifest
        for name in cycle.PARTS:
            assert (dest / name).read_bytes() == (export / name).read_bytes()
            assert (dest / name).stat().st_mode & 0o077 == 0
        return
    before = set(dest.parent.iterdir())
    with pytest.raises((cycle.vault.Problem, InvalidTag)):
        recover(folder, dest)
    assert set(dest.parent.iterdir()) == before
    if fault == "existing":
        assert dest.read_bytes() == b"keep"


def test_no_automatic_production_pruning_without_retention_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle.vault, "ROOT", tmp_path)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_BACKUP_RETENTION_14D_APPROVED", raising=False)
    old = tmp_path / ("1234567890-Manual-" + "b" * 32 + ".dump")
    old.write_bytes(b"synthetic")
    cycle.vault.prune(time.time())
    assert old.exists()
    monkeypatch.setenv("DATABASE_BACKUP_RETENTION_14D_APPROVED", "true")
    cycle.vault.prune(time.time())
    assert not old.exists()
    assert cycle.vault.history()[0]["action"] == "Retensi"


def test_backup_alert_and_recovery(paths, monkeypatch):
    from app.core import service_history as h

    export, _, _, state = paths
    alerts = state.parent / "alerts"
    monkeypatch.setattr(cycle, "separate", lambda *_: True)
    healthy = dict.fromkeys((*h.CORE, *h.PARTIAL), True)
    healthy.update(disk=30, tls=65, cpu=20, memory=40)

    def sample(minute):
        payload = json.loads(state.read_text())
        ok = payload["status"] == "ok" and h.backup_verified(payload, "production")
        h.record(state.parent, alerts, minute, "pilot", dict(healthy, backup=ok))

    (export / "wal").unlink()
    with pytest.raises(FileNotFoundError):
        cycle.run(*paths)
    sample(100)
    sample(101)
    (export / "wal").write_bytes(b"synthetic WAL")
    cycle.run(*paths)
    sample(102)
    events = [json.loads(p.read_bytes()) for p in sorted(alerts.glob("*-backup.json"))]
    assert [e["level"] for e in events] == ["critical", "recovered"]
