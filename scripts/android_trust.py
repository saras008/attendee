"""Stage Google's public Android roots and atomically refresh certificate status data."""
import argparse
import json
import os
import tempfile
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import serialization


def refresh(directory: Path, stage_roots: bool):
    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url="https://android.googleapis.com/attestation/", timeout=20) as client:
        entries = client.get("status").raise_for_status().json()["entries"]
        if not isinstance(entries, dict) or not entries or any(
            key != format(int(key, 16), "x") or entry.get("status") not in ("REVOKED", "SUSPENDED")
            for key, entry in entries.items()
        ):
            raise ValueError("Unexpected certificate status data")
        with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as tmp:
            json.dump({"entries": entries}, tmp)
        os.chmod(tmp.name, 0o644)  # Public list, readable by the unprivileged API container.
        os.replace(tmp.name, directory / "status.json")
        if stage_roots:
            roots = client.get("root").raise_for_status().json()
            if not isinstance(roots, list) or not roots:
                raise ValueError("Missing roots")
            bundle = b"".join(x509.load_pem_x509_certificate(pem.encode()).public_bytes(
                serialization.Encoding.PEM) for pem in roots)
            (directory / "roots.candidate.pem").write_bytes(bundle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--stage-roots", action="store_true")
    args = parser.parse_args()
    refresh(args.directory, args.stage_roots)
