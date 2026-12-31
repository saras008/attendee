"""Validate small inline assets. Mobile clients never fetch an administrator-supplied URL."""

import base64
import hashlib
import io
import re

from fastapi import HTTPException
from PIL import Image


def review_settings(values):
    if "brand_logo" not in values:
        return values
    return {**values, "brand_logo": hashlib.sha256(values["brand_logo"].encode()).hexdigest()}


def check_branding(scope, key, value):
    if key not in {"brand_color", "brand_logo", "operations_phone", "hr_phone"}:
        return False
    required = "office" if key == "operations_phone" else "organization"
    if scope != required or not isinstance(value, str):
        raise HTTPException(422, "invalid_brand_scope")
    if key == "brand_color":
        if not re.fullmatch("#[a-fA-F0-9]{6}", value):
            raise HTTPException(422, "invalid_brand_color")

        def linear(channel):
            v = channel / 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

        r, g, b = map(linear, bytes.fromhex(value[1:]))
        if 1.05 / (0.05 + 0.2126 * r + 0.7152 * g + 0.0722 * b) < 4.5:
            raise HTTPException(422, "insufficient_contrast")
    elif key == "brand_logo":
        try:
            if len(value) > 32768:
                raise ValueError
            raw = base64.b64decode(value, validate=True)
            if (
                not raw.startswith(b"\x89PNG\r\n\x1a\n")
                or len(raw) < 24
                or max(int.from_bytes(raw[i : i + 4], "big") for i in (16, 20)) > 256
            ):
                raise ValueError
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
                if image.is_animated or max(image.size) > 256:
                    raise ValueError
                image.verify()
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
                image.load()
        except (ValueError, OSError, SyntaxError, OverflowError, Image.DecompressionBombError):
            raise HTTPException(422, "invalid_brand_logo") from None
    elif not re.fullmatch(r"\+?[0-9]{3,15}", value):
        raise HTTPException(422, "invalid_contact")
    return True
