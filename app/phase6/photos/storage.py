import shutil
from functools import lru_cache
from io import BytesIO

from cryptography.fernet import Fernet
from PIL import Image, ImageOps

from app.services.photo_formats import PHOTO_FORMATS
from app.core.config import get_settings
from app.services.attendance_evidence_service import _local_path
from app.services.storage_profile_service import build_s3_client


def cipher():
    return Fernet(get_settings().photo_export_key.encode())


@lru_cache(maxsize=8)
def client(t):
    return build_s3_client(t)


def read(t, key):
    if t.backend == "local":
        return _local_path(key).read_bytes()
    body = client(t).get_object(Bucket=t.bucket, Key=key)["Body"]
    try:
        return body.read()
    finally:
        body.close()


def write(t, key, data):
    if t.backend == "local":
        path = _local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            shutil.copyfileobj(data, f)
    else:
        client(t).put_object(Bucket=t.bucket, Key=key, Body=data)


def remove(t, key):
    if t.backend == "local":
        _local_path(key).unlink(missing_ok=True)
    else:
        client(t).delete_object(Bucket=t.bucket, Key=key)


def thumbnail(data):
    with Image.open(BytesIO(data), formats=PHOTO_FORMATS) as src:
        im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((800, 800), Image.Resampling.LANCZOS)
        for quality in (85, 75, 65, 55):
            buf = BytesIO()
            im.save(buf, "JPEG", quality=quality, optimize=True)
            if buf.tell() <= 50000:
                return buf.getvalue()
        # Noisy photos can remain large even at low quality. Preserve contrast
        # for the watermark by reducing dimensions instead of quality again.
        while buf.tell() > 50_000:
            factor = min(0.9, (45_000 / buf.tell()) ** 0.5)
            size = tuple(max(1, int(side * factor)) for side in im.size)
            im = im.resize(size, Image.Resampling.LANCZOS)
            buf = BytesIO()
            im.save(buf, "JPEG", quality=65, optimize=True)
        return buf.getvalue()


def make_thumbnail(target, key):
    data = thumbnail(read(target, key))
    write(target, key + ".preview.jpg", BytesIO(data))
    return data


def stream(target, key):
    source = (
        _local_path(key).open("rb")
        if target.backend == "local"
        else client(target).get_object(Bucket=target.bucket, Key=key)["Body"]
    )
    try:
        while block := source.read(256 * 1024):
            yield block
    finally:
        source.close()
