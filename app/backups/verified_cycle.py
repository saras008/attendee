"""Seal a frozen operator export on two mounts. Never delete older cycles."""

import argparse
import hashlib
import io
import json
import os
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.backups import vault

PARTS = ["base", "config", "database", "objects", "wal"]


class Digest:
    def __init__(self):
        self.hash = hashlib.sha256()
        self.size = 0

    def write(self, data):
        self.size += len(data)
        self.hash.update(data)


def separate(a, b):
    return a.stat().st_dev != b.stat().st_dev


def verify(folder, manifest):
    recovered = io.BytesIO()
    with (folder / "manifest").open("rb") as source:
        vault.decrypt(source, recovered)
    if json.loads(recovered.getvalue()) != manifest or sorted(manifest["files"]) != PARTS:
        raise vault.Problem("Manifest tidak cocok.")
    for name in PARTS:
        digest = Digest()
        with (folder / name).open("rb") as source:
            header = vault.decrypt(source, digest)
        if (
            header != (manifest["stamp"], digest.size)
            or digest.hash.hexdigest() != manifest["files"][name]
        ):
            raise vault.Problem("Isi arsip tidak cocok.")


def seal(export, primary, remote):
    if not separate(primary, remote):
        raise vault.Problem("Media cadangan harus berbeda.")
    for root in (primary, remote):
        if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077:
            raise vault.Problem("Direktori cadangan harus privat.")
    cycle = uuid4().hex
    stamp = int(
        min((export / name).stat().st_mtime for name in ("base", "database", "objects", "wal"))
    )
    manifest = {"cycle": cycle, "stamp": stamp, "files": {}}
    local = primary / cycle
    copy = remote / cycle
    local.mkdir(mode=0o700)
    copy.mkdir(mode=0o700)
    for name in PARTS:
        path = export / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size < 5:
            raise vault.Problem("Sumber tidak lengkap.")
        age = datetime.now(UTC).timestamp() - path.stat().st_mtime
        if age < 0 or (name != "config" and age > (300 if name == "wal" else 93600)):
            raise vault.Problem("Waktu sumber tidak sesuai.")
        with path.open("rb") as src, (local / name).open("xb") as out:
            manifest["files"][name] = hashlib.file_digest(src, "sha256").hexdigest()
            src.seek(0)
            vault.encrypt(src, out, stamp, path.stat().st_size)
    data = json.dumps(manifest).encode()
    with (local / "manifest").open("xb") as out:
        vault.encrypt(io.BytesIO(data), out, stamp, len(data))
    verify(local, manifest)
    for name in [*PARTS, "manifest"]:
        with (local / name).open("rb") as src, (copy / name).open("xb") as out:
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
    verify(copy, manifest)
    for folder in (local, copy):
        (folder / "verified").touch(exist_ok=False)
    return manifest


def run(export, primary, remote, state):
    payload = {"status": "failed", "verified": []}
    try:
        with vault.exclusive():
            manifest = seal(export, primary, remote)
            payload.update(
                status="ok",
                verified=PARTS,
                cycle=manifest["cycle"],
                checked_at=datetime.fromtimestamp(manifest["stamp"], UTC).isoformat(),
            )
    finally:
        with tempfile.NamedTemporaryFile(dir=state.parent, delete=False) as out:
            out.write(json.dumps(payload).encode())
            out.flush()
            os.fsync(out.fileno())
        os.replace(out.name, state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("export", "primary", "remote"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    try:
        run(args.export, args.primary, args.remote, Path(os.environ["BACKUP_STATE_PATH"]))
    except Exception:  # noqa: BLE001 - never expose source paths in scheduler logs
        raise SystemExit("BACKUP_VERIFICATION_FAILED") from None
