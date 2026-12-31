"""Independent ops relay. Only send validated service events to a trusted HTTPS receiver."""

import json
import os
import sys
import time
from pathlib import Path

import httpx

from app.core.service_history import LABELS, TARGETS


def deliver(client, folder, endpoint, token):
    """Deliver in order per signal. Receiver acknowledges duplicate IDs on retries."""
    failed = set()
    for path in sorted(folder.glob("*.json")):
        signal = path.stem.partition("-")[2]
        if signal in failed:
            continue
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
                raise ValueError
            event = json.loads(path.read_bytes())
            if (
                not isinstance(event, dict)
                or set(event) != {"minute", "signal", "stage", "level"}
                or type(event["minute"]) is not int
                or event["minute"] <= 0
                or path.stem != f"{event['minute']}-{event['signal']}"
                or event["signal"] not in LABELS
                or event["stage"] not in TARGETS
                or event["level"] not in ("critical", "warning", "unknown", "recovered")
            ):
                raise ValueError
            key = f"{event['stage']}-{path.stem}-{event['level']}"
            response = client.post(
                endpoint,
                headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key},
                json=event,
            )
            if response.status_code != 200 or response.json() != {"ack": key}:
                raise ValueError
            path.unlink()
        except (ValueError, OSError, TypeError, httpx.HTTPError):
            failed.add(signal)
    return not failed


def main():
    folder = Path(os.environ["MONITOR_ALERT_DIR"])
    url = httpx.URL(os.environ["ALERT_RECEIVER"])
    token = Path("/run/secrets/alert-token").read_text().strip()
    if (
        url.scheme != "https"
        or not url.host
        or url.userinfo
        or url.query
        or url.fragment
        or not token
        or not token.isascii()
        or any(char.isspace() for char in token)
        or not folder.is_dir()
    ):
        raise SystemExit("Invalid relay configuration")
    with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
        while True:
            if not deliver(client, folder, url, token):
                print("ALERT_DELIVERY_PENDING", file=sys.stderr, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
