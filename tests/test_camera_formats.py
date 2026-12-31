import base64
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, UnidentifiedImageError

from app.backups import archive
from app.biometrics.services.image_validation import decode_base64_image
from app.core.exceptions import ValidationError
from app.phase6.photos import storage
from app.services.attendance_evidence_service import render_watermarked_selfie
from app.services.photo_storage import decode_photo_base64


def synthetic(fmt):
    buf = BytesIO()
    Image.new("RGB", (80, 80), "blue").save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_operational_photo_decodes_only_the_reported_content(fmt):
    raw = synthetic(fmt)
    encoded = base64.b64encode(raw).decode()
    assert decode_photo_base64(encoded) == (raw, f"image/{fmt.lower()}")
    assert decode_base64_image(encoded, max_bytes=50_000, max_dimension=128).shape == (80, 80, 3)
    assert storage.thumbnail(raw).startswith(b"\xff\xd8")


def test_disallowed_format_rejected_before_tiff_decoder(monkeypatch):
    raw = synthetic("TIFF")
    encoded = base64.b64encode(raw).decode()
    Image.init()

    def unexpected_decoder(*args):
        pytest.fail("TIFF must never reach the parser")

    monkeypatch.setitem(Image.OPEN, "TIFF", (unexpected_decoder, lambda prefix: True))
    with pytest.raises(ValidationError):
        decode_photo_base64("data:image/jpeg;base64," + encoded)
    with pytest.raises(ValidationError):
        decode_base64_image(encoded, max_bytes=50_000, max_dimension=128)
    with pytest.raises(UnidentifiedImageError):
        render_watermarked_selfie(frame_b64=encoded, watermark_lines=[])
    with pytest.raises(UnidentifiedImageError):
        storage.thumbnail(raw)

    def stream(*args):
        yield raw

    monkeypatch.setattr(storage, "stream", stream)
    with pytest.raises(UnidentifiedImageError):
        archive.fetch(
            SimpleNamespace(backend="s3"), {"key": "photo.jpg", "size": len(raw), "sha": None}
        )


def test_truncated_jpeg_is_rejected():
    raw = synthetic("JPEG")
    with pytest.raises(ValidationError):
        decode_photo_base64(base64.b64encode(raw[:-15]).decode())
