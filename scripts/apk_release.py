"""Print candidate pins for a locally approved, signed standalone APK. Never edit live policy."""
import argparse
import hashlib
import re
import subprocess
from pathlib import Path


def pins(apk: Path, tools: Path):
    def run(tool, *args):
        result = subprocess.run([tools / tool, *args, apk.resolve()], text=True, capture_output=True)
        if result.returncode:
            raise SystemExit(f"{tool} rejected the APK or could not run")
        return result.stdout

    verification = run("apksigner", "verify", "--verbose", "--print-certs")
    if not re.search(r"^Verified using v[23].*: true$", verification, re.M):
        raise SystemExit("APK Signature Scheme v2 or v3 required")
    signers = re.findall(r"^(?:V[23](?:\.\d+)? )?Signer(?: #\d+)?:? certificate SHA-256 digest: ([a-fA-F0-9]{64})$", verification, re.M)
    if not signers or "CN=Android Debug" in verification:
        raise SystemExit("Release certificate required")
    metadata = run("aapt2", "dump", "badging")
    if (not metadata.startswith("package: name='com.smartattendance.employee' ")
            or "application-debuggable" in metadata or " split='" in metadata.splitlines()[0]):
        raise SystemExit("Expected a standalone non-debuggable Smart Attendance APK")
    with apk.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return ",".join(sorted(set(signers))).lower(), digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--build-tools", type=Path, required=True)
    args = parser.parse_args()
    signers, artifact = pins(args.apk, args.build_tools)
    print("APK_SIGNER_SHA256=" + signers)
    print("APK_ARTIFACT_SHA256=" + artifact)
