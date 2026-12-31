"""Decode only camera formats used by the operational photo contracts."""

import base64
import binascii
from io import BytesIO

from PIL import Image

from app.core.exceptions import ValidationError

PHOTO_FORMATS = ("JPEG", "PNG", "WEBP")


def decode_operational_photo(value: str) -> tuple[bytes, str]:
    try:
        raw = base64.b64decode(value.split(",", 1)[-1], validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValidationError("Invalid photo encoding") from exc
    if len(raw) > 2 * 1024 * 1024:
        raise ValidationError("Photo exceeds 2MB limit")
    try:
        # Select decoders before parsing. An image's claimed MIME is untrusted.
        with Image.open(BytesIO(raw), formats=PHOTO_FORMATS) as image:
            if not (64 <= image.width <= 2048 and 64 <= image.height <= 2048):
                raise ValidationError("Photo dimensions must be between 64 and 2048 px")
            image.verify()
        with Image.open(BytesIO(raw), formats=PHOTO_FORMATS) as image:
            image.load()
            return raw, f"image/{image.format.lower()}"
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError("Invalid photo image") from exc
