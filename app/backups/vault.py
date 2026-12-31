"""Encrypted database archives and control state outside the restored database."""

import base64
import fcntl
import json
import os
import re
import shutil
import tempfile
import time
from collections import deque
from contextlib import contextmanager
from datetime import timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(os.getenv("DATABASE_BACKUP_DIR", "/app/backups/database"))
WIB = timezone(timedelta(hours=7))
DAY = 86400
CHUNK = 1024 * 1024
MAGIC = b"SA-DB-1"
NAME = re.compile(r"(\d{10})-(Manual|Otomatis|Pre-Restore|Upload)-[0-9a-f]{32}\.dump")
RESERVE = 256 * CHUNK


class Problem(Exception):
    pass


def key():
    raw = base64.b64decode(os.environ["DATABASE_BACKUP_KEY"], validate=True)
    if len(raw) != 32:
        raise Problem("Kunci cadangan harus 32 byte.")
    return raw


def configured():
    try:
        key()
        return ROOT.is_dir() and os.access(ROOT, os.W_OK)
    except (KeyError, ValueError, Problem):
        return False


def check_space(size):
    if shutil.disk_usage(ROOT).free < size + RESERVE:
        raise Problem("Ruang penyimpanan cadangan tidak cukup.")


def archive(name):
    path = ROOT / name
    if not NAME.fullmatch(name) or path.is_symlink() or not path.is_file():
        raise Problem("Cadangan tidak ditemukan.")
    return path


@contextmanager
def exclusive():
    with (ROOT / ".lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem("Proses cadangan lain masih berjalan.") from None
        yield


def write_state(name, data):
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as out:
        out.write(json.dumps(data).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, ROOT / name)


def read_state(name, default=None):
    path = ROOT / name
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def audit(actor, action, name="", result="Berhasil"):
    event = dict(at=int(time.time()), action=action, name=name, result=result, **actor)
    fd = os.open(ROOT / "audit.jsonl", os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "ab") as out:
        out.write(json.dumps(event).encode() + b"\n")
        out.flush()
        os.fsync(out.fileno())


SYSTEM = {"actor": "Sistem", "ip": None}


def history():
    path = ROOT / "audit.jsonl"
    if not path.exists():
        return []
    with path.open() as events:
        return [json.loads(line) for line in reversed(deque(events, 50))]


def inventory():
    files = []
    for item in ROOT.glob("*.dump"):
        match = NAME.fullmatch(item.name)
        if match and not item.is_symlink() and item.is_file():
            files.append(
                {
                    "name": item.name,
                    "at": int(match[1]),
                    "kind": match[2],
                    "size": item.stat().st_size,
                }
            )
    return sorted(files, key=lambda row: row["at"], reverse=True)


def prune(now):
    for partial in ROOT.glob(".upload-*"):
        if partial.is_file() and partial.stat().st_mtime < now - 3600:
            partial.unlink()
    if (
        os.getenv("APP_ENV", "").strip().lower() in {"prod", "production"}
        and os.getenv("DATABASE_BACKUP_RETENTION_14D_APPROVED") != "true"
    ):
        return
    for row in inventory():
        if row["at"] < now - 14 * DAY:
            archive(row["name"]).unlink()
            audit(SYSTEM, "Retensi", row["name"])


def encrypt(source, output, timestamp, db_size):
    nonce = os.urandom(12)
    header = MAGIC + timestamp.to_bytes(8) + db_size.to_bytes(8) + nonce
    cipher = Cipher(algorithms.AES(key()), modes.GCM(nonce)).encryptor()
    cipher.authenticate_additional_data(header)
    output.write(header)
    while block := source.read(CHUNK):
        check_space(len(block))
        output.write(cipher.update(block))
    output.write(cipher.finalize() + cipher.tag)
    output.flush()
    os.fsync(output.fileno())


def decrypt(source, output=None):
    """Only release plaintext to a private temporary file. Verify before pg_restore."""
    length = len(MAGIC) + 28
    source.seek(0)
    header = source.read(length)
    if not header.startswith(MAGIC) or len(header) != length:
        raise Problem("Format cadangan tidak sesuai.")
    remaining = source.seek(-16, 2) - length
    if remaining < 5:
        raise Problem("Cadangan tidak lengkap.")
    cipher = Cipher(algorithms.AES(key()), modes.GCM(header[-12:], source.read(16))).decryptor()
    cipher.authenticate_additional_data(header)
    source.seek(length)
    while remaining:
        block = source.read(min(remaining, CHUNK))
        if not block:
            raise Problem("Cadangan terpotong.")
        remaining -= len(block)
        plain = cipher.update(block)
        if output:
            output.write(plain)
    cipher.finalize()
    return int.from_bytes(header[-28:-20]), int.from_bytes(header[-20:-12])
