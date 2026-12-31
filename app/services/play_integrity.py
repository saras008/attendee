"""Optional observation only. No request material or raw verdict is logged."""
import asyncio
import base64
import hashlib
import time
from pathlib import Path

import httpx

from app.services.android_attestation import expected_package


def classify(payload, package, message, now_ms):
    details = payload["requestDetails"]
    digest = base64.urlsafe_b64encode(hashlib.sha256(message).digest()).decode().rstrip("=")
    if (details.get("requestPackageName") != package or details.get("requestHash") != digest
            or not -10000 <= now_ms - int(details["timestampMillis"]) <= 120000):
        return "mismatch"
    app = payload.get("appIntegrity", {})
    if app.get("appRecognitionVerdict") != "PLAY_RECOGNIZED":
        return "unrecognized" if app.get("appRecognitionVerdict") == "UNRECOGNIZED_VERSION" else "unknown"
    if app.get("packageName") != package:
        return "mismatch"
    labels = payload.get("deviceIntegrity", {}).get("deviceRecognitionVerdict", [])
    return "recognized" if "MEETS_DEVICE_INTEGRITY" in labels else "review"


async def observe(settings, token, message):
    if not token:
        return "missing"
    package = expected_package(settings.app_env)
    try:
        async with asyncio.timeout(3):
            bearer = (await asyncio.to_thread(Path(settings.play_integrity_access_token_file).read_text)).strip()
            if not bearer:
                return "unavailable"
            async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
                response = await client.post(
                    f"https://playintegrity.googleapis.com/v1/{package}:decodeIntegrityToken",
                    headers={"Authorization": f"Bearer {bearer}"},
                    json={"integrity_token": token},
                )
                response.raise_for_status()
                return classify(response.json()["tokenPayloadExternal"], package, message, int(time.time()*1000))
    except (TimeoutError, httpx.HTTPError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return "unavailable"
