"""Production cutover approval from an independent offline release custodian."""

import asyncio
import base64
import hashlib
import json
import os
import time
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.backups import vault


def authority():
    if os.getenv("APP_ENV", "").strip().lower() not in {"prod", "production"}:
        return None
    try:
        raw = base64.b64decode(os.environ["CUTOVER_PUBLIC_KEY"], validate=True)
        return Ed25519PublicKey.from_public_bytes(raw)
    except (KeyError, ValueError) as exc:
        raise vault.Problem("Kunci publik persetujuan peralihan belum valid.") from exc


async def approve(key, *, actor, archive, pre_restore, candidate, reviews, lifetime=300):
    if key is None:
        return
    nonce = uuid4().hex
    request = {
        "action": "approve-attendance-cutover-v1",
        "candidate": candidate,
        "archive": archive,
        "pre_restore": pre_restore,
        "offline_reviews": reviews,
        "requester": actor["actor"],
        "expires": int(time.time()) + lifetime,
        "nonce": nonce,
    }
    document = json.dumps(request).encode()
    response = vault.ROOT / f"cutover-{nonce}.sig"
    deadline = time.monotonic() + lifetime
    vault.write_state("cutover.json", request)
    try:
        vault.audit(actor, "Menunggu persetujuan peralihan", archive, nonce)
        while time.monotonic() < deadline and time.time() < request["expires"]:
            if response.is_symlink():
                raise vault.Problem("Berkas persetujuan tidak sah.")
            if response.exists():
                if not response.is_file() or response.stat().st_size != 64:
                    raise vault.Problem("Berkas persetujuan tidak sah.")
                signature = response.read_bytes()
                try:
                    key.verify(signature, document)
                except InvalidSignature as exc:
                    raise vault.Problem("Tanda tangan peralihan tidak sah.") from exc
                if time.time() >= request["expires"] or time.monotonic() >= deadline:
                    break
                # Persist the signed decision independently of the restored database.
                vault.write_state(
                    f"approved-{nonce}.json",
                    {
                        "request": request,
                        "signature": base64.b64encode(signature).decode(),
                    },
                )
                vault.audit(
                    actor, "Peralihan disetujui", archive, hashlib.sha256(document).hexdigest()
                )
                return
            await asyncio.sleep(1)
        raise vault.Problem("Persetujuan peralihan kedaluwarsa.")
    finally:
        (vault.ROOT / "cutover.json").unlink(missing_ok=True)
        response.unlink(missing_ok=True)
