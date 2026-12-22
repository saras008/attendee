import json
import os
from pathlib import Path


def required_secret(name: str, minimum_length: int) -> str:
    value = os.environ.get(name, "").strip()
    lowered = value.lower()
    if (
        len(value) < minimum_length
        or "replace_with" in lowered
        or "change-me" in lowered
        or "changeme" in lowered
    ):
        raise SystemExit(f"{name} must be set to a non-placeholder value")
    return value


config = {
    "identities": [
        {
            "name": "attendance",
            "credentials": [
                {
                    "accessKey": required_secret("S3_ACCESS_KEY_ID", 16),
                    "secretKey": required_secret("S3_SECRET_ACCESS_KEY", 32),
                }
            ],
            "actions": ["Admin", "Read", "Write", "List", "Tagging"],
        }
    ]
}
if os.environ.get("APP_ENV", "development").strip().lower() in {"prod", "production"}:
    if config["identities"][0]["credentials"][0]["accessKey"].startswith("localdev-") or (
        config["identities"][0]["credentials"][0]["secretKey"].startswith("localdev-")
    ):
        raise SystemExit("Production requires externally provisioned SeaweedFS credentials")

config_path = Path(os.environ.get("S3_CONFIG_OUTPUT", "/config/s3.json"))
config_path.parent.mkdir(parents=True, exist_ok=True)
temporary_path = config_path.with_suffix(".json.tmp")
config_uid = os.environ.get("S3_CONFIG_FILE_UID")
config_gid = os.environ.get("S3_CONFIG_FILE_GID")
if (config_uid is None) != (config_gid is None):
    raise SystemExit("S3_CONFIG_FILE_UID and S3_CONFIG_FILE_GID must be set together")
if config_uid is not None and config_gid is not None:
    try:
        owner_uid = int(config_uid)
        owner_gid = int(config_gid)
    except ValueError as exc:
        raise SystemExit("S3 config file owner UID and GID must be integers") from exc
file_descriptor = os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.fchmod(file_descriptor, 0o600)
with os.fdopen(file_descriptor, "w", encoding="utf-8") as config_file:
    config_file.write(json.dumps(config, separators=(",", ":")) + "\n")
if config_uid is not None and config_gid is not None:
    os.chown(temporary_path, owner_uid, owner_gid)
temporary_path.chmod(0o600)
temporary_path.replace(config_path)
