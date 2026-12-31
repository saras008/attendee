import base64
import binascii
from io import BytesIO

import numpy as np
from PIL import Image, UnidentifiedImageError

from app.core.exceptions import ValidationError

SUPPORTED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_IMAGE_DIMENSION = 64


def _sniff_format(raw: bytes) -> str:
    if raw.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "WEBP"
    raise ValidationError("Unsupported or corrupt image format")


def decode_base64_image(
    value: str, *, max_bytes: int, max_dimension: int, field_name: str = "frame"
) -> np.ndarray:
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValidationError(f"{field_name} is not valid base64") from None
    if not raw:
        raise ValidationError(f"{field_name} is empty")
    if len(raw) > max_bytes:
        raise ValidationError(f"{field_name} exceeds the maximum upload size")

    detected_format = _sniff_format(raw)
    if detected_format not in SUPPORTED_IMAGE_FORMATS:
        raise ValidationError("Unsupported image format")
    try:
        with Image.open(BytesIO(raw), formats=(detected_format,)) as image:
            if image.format != detected_format:
                raise ValidationError("Image content does not match its detected format")
            if image.width < MIN_IMAGE_DIMENSION or image.height < MIN_IMAGE_DIMENSION:
                raise ValidationError("Image dimensions are too small")
            if image.width > max_dimension or image.height > max_dimension:
                raise ValidationError("Image dimensions exceed the configured limit")
            image.load()
            return np.asarray(image.convert("RGB")).copy()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("Image could not be decoded") from None


def decode_frames(
    frames: list[str], *, max_bytes: int, max_dimension: int, max_frames: int
) -> list[np.ndarray]:
    if not frames:
        raise ValidationError("At least one image frame is required")
    if len(frames) > max_frames:
        raise ValidationError("Too many image frames")
    return [
        decode_base64_image(
            frame,
            max_bytes=max_bytes,
            max_dimension=max_dimension,
            field_name=f"frame[{index}]",
        )
        for index, frame in enumerate(frames)
    ]
