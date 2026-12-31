"""Create one bounded encrypted archive at a time, without staging source images."""

import csv
import hashlib
import io
import secrets
from contextlib import closing

import pyzipper
from PIL import Image

from app.services.photo_formats import PHOTO_FORMATS
from app.phase6.photos import storage

from .api import safe
from .scope import cfg

FOLDERS = {"attendance": "Absensi", "patrol": "Patroli", "cleaning": "Cleaning", "issue": "Temuan"}
HEADER = [
    "evidence_id",
    "client",
    "site",
    "employee",
    "duty_date",
    "captured_at",
    "category",
    "filename",
    "size_bytes",
    "sha256",
    "status",
    "date_source",
]


def fetch(target, row):
    if target.backend != "s3":
        raise ValueError("R2")
    data = bytearray()
    with closing(storage.stream(target, row["key"])) as blocks:
        for block in blocks:
            data.extend(block)
            if len(data) > min(cfg.backup_part_bytes, 16 * 1024 * 1024):
                raise ValueError("size")
    digest = hashlib.sha256(data).hexdigest()
    if (row["sha"] and digest != row["sha"].lower()) or (row["size"] and len(data) != row["size"]):
        raise ValueError("integrity")
    with Image.open(io.BytesIO(data), formats=PHOTO_FORMATS) as img:
        ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(img.format)
        if not ext or img.width * img.height > 24_000_000:
            raise ValueError("format")
        img.load()
    return bytes(data), ext, digest


def csv_line(fields):
    buf = io.StringIO()
    csv.writer(buf).writerow(
        [
            "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
            for v in fields
        ]
    )
    return buf.getvalue().encode()


class Part:
    def __init__(self, path, number, selection):
        self.path = path
        self.password = secrets.token_urlsafe(12)
        self.zip = pyzipper.AESZipFile(
            path, "w", compression=pyzipper.ZIP_STORED, encryption=pyzipper.WZ_AES
        )
        self.zip.setpassword(self.password.encode())
        self.zip.setencryption(pyzipper.WZ_AES, nbits=256)
        self.manifest = bytearray(csv_line(HEADER))
        self.count = 0
        self.failed = 0
        self.reserve = 4096
        self.title = f"Backup internal {selection['start']} – {selection['end']}, bagian {number}"

    def add(self, r, result):
        filename = digest = ""
        data = b""
        if result:
            data, ext, digest = result
            time = r["captured"][11:19].replace(":", "")
            filename = (
                f"{safe(r['client'])}/{safe(r['site'])}/{r['day']}/{FOLDERS[r['category']]}/"
                f"{safe(r['employee'])}_{time}_{safe(r['label'])}_{r['id']}.{ext}"
            )
        line = csv_line(
            [
                r["id"],
                r["client"],
                r["site"],
                r["employee"],
                r["day"],
                r["captured"],
                r["category"],
                filename,
                len(data),
                digest,
                "berhasil" if result else "gagal",
                "pemotretan" if r["fallback"] else "penugasan",
            ]
        )
        cost = len(data) + len(line) + 2 * len(filename.encode()) + 256
        if self.reserve + cost > cfg.backup_part_bytes:
            if not self.count:
                raise ValueError("Bagian terlalu besar")
            return False
        self.reserve += cost
        self.manifest.extend(line)
        if result:
            self.zip.writestr(filename, data)
            self.count += 1
        else:
            self.failed += 1
        return True

    def finish(self):
        self.zip.writestr("manifest.csv", bytes(self.manifest))
        self.zip.writestr(
            "README.txt",
            f"{self.title}\nFoto berhasil {self.count}, gagal {self.failed}.\nData rahasia organisasi. Simpan kata sandi secara terpisah.\nBandingkan SHA-256 tiap foto dengan manifest.csv dan SHA-256 ZIP dengan checksums.sha256.\n".encode(),
        )
        self.zip.close()
        size = self.path.stat().st_size
        if size > cfg.backup_part_bytes:
            raise ValueError("Batas ZIP")
        with self.path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        return {
            "size": size,
            "sha": digest,
            "password": storage.cipher().encrypt(self.password.encode()).decode(),
        }

    def upload(self, target, key):
        with self.path.open("rb") as f:
            storage.write(target, key, f)
