"""Recover a sealed cycle into private scratch space. Never connect to a database."""

import argparse
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path
from uuid import UUID

from app.backups import vault
from app.backups.verified_cycle import PARTS


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise vault.Problem("Komponen cadangan hilang atau tidak aman.")
    return path


def recover(folder: Path, destination: Path):
    for root in (folder, destination.parent):
        if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077:
            raise vault.Problem("Direktori harus privat.")
    if destination.exists() or destination.is_symlink() or destination.is_relative_to(folder):
        raise vault.Problem("Tujuan pemulihan harus baru dan terpisah.")
    regular(folder / "verified")
    sealed = regular(folder / "manifest")
    if sealed.stat().st_size > 8192:
        raise vault.Problem("Ukuran manifest tidak sesuai.")
    raw = io.BytesIO()
    with sealed.open("rb") as source:
        stamp, length = vault.decrypt(source, raw)
    manifest = json.loads(raw.getvalue())
    if (
        length != raw.tell()
        or stamp != manifest["stamp"]
        or UUID(folder.name).hex != folder.name
        or manifest["cycle"] != folder.name
        or sorted(manifest["files"]) != PARTS
    ):
        raise vault.Problem("Identitas siklus tidak cocok.")
    # Plaintext stays in a private staging directory until all tags and hashes pass.
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        for name in PARTS:
            path = regular(folder / name)
            with path.open("rb") as src, (Path(tmp) / name).open("x+b") as out:
                os.fchmod(out.fileno(), 0o600)
                timestamp, size = vault.decrypt(src, out)
                if stamp != timestamp or out.tell() != size:
                    raise vault.Problem("Metadata komponen tidak cocok.")
                out.flush()
                os.fsync(out.fileno())
                out.seek(0)
                if hashlib.file_digest(out, "sha256").hexdigest() != manifest["files"][name]:
                    raise vault.Problem("Isi komponen tidak cocok.")
        Path(tmp).rename(destination)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        recover(args.folder, args.destination)
    except Exception:  # noqa: BLE001 - suppress sensitive paths in scheduler output
        raise SystemExit("BACKUP_RECOVERY_FAILED") from None
