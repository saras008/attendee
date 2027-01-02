"""Offline checks for production receipt hosts. Never print settings or credentials."""

import argparse
import base64
import ipaddress
import json
import re
import ssl
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def file_check(path, private=True):
    require(path.is_file() and not path.is_symlink(), "missing file")
    require(0 < path.stat().st_size < 131072, "file size")
    if private:
        require(not path.stat().st_mode & 0o077, "private file permissions")


def read_env(path: Path) -> dict[str, str]:
    file_check(path)
    result = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, eq, value = line.partition("=")
        require(eq and re.fullmatch("[A-Z][A-Z0-9_]*", name) and name not in result, "env key")
        require(not any(c in value for c in "$#\0\\") and value.strip() == value, "env value")
        if value.startswith(("'", '"')):
            require(
                len(value) >= 2 and value.endswith(value[0]) and value[0] not in value[1:-1],
                "quoted value",
            )
            value = value[1:-1]
        result[name] = value
    return result


def endpoint(value):
    ip = ipaddress.IPv4Address(value)
    require(any(ip in network for network in PRIVATE), "private address")
    return ip


def certificates(directory, name, address):
    require(
        directory.is_absolute() and directory.is_dir() and not directory.is_symlink(),
        "certificate path",
    )
    require(directory.stat().st_mode & 0o077 == 0, "private directory")
    key = directory / "server.key"
    crt = directory / "server.crt"
    ca = directory / name
    file_check(key)
    file_check(crt, private=False)
    file_check(ca, private=False)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key, password=lambda: "")
    ctx.load_verify_locations(cafile=str(ca))
    proc = subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            str(crt),
            "-noout",
            "-ext",
            "subjectAltName",
            "-checkend",
            "86400",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=8,
    )
    require(
        proc.returncode == 0 and str(address) in re.findall(r"IP Address:([0-9.]+)", proc.stdout),
        "certificate IP or expiry",
    )


def evidence_json(path):
    """Do not allow an earlier failed check to be shadowed by a later key."""

    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON field")
        return obj

    try:
        data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    except RecursionError:
        raise ValueError("nested evidence") from None
    require(isinstance(data, dict), "invalid evidence")
    return data


def validate_backup(path, now):
    file_check(path)
    state = evidence_json(path)
    require(isinstance(state, dict) and state.get("status") == "ok", "backup status")
    require(
        state.get("verified") == ["base", "config", "database", "objects", "wal"], "backup coverage"
    )
    require(re.fullmatch("[a-f0-9]{32}", state["cycle"]), "cycle identity")
    stamp = datetime.fromisoformat(state["checked_at"])
    require(
        stamp.utcoffset() is not None and 0 <= (now - stamp).total_seconds() <= 26 * 3600,
        "backup age",
    )


def validate(mode: str, env: dict[str, str], root: Path):
    require(mode in ("primary", "replica", "release"), "check mode")
    require(env["APP_ENV"] == "production", "environment")
    primary = endpoint(env["PRIMARY_BIND_IP"])
    secondary = endpoint(env["REPLICA_BIND_IP"])
    require(primary != secondary, "different hosts")
    slot = env["RECEIPT_STANDBY"]
    require(re.fullmatch(r"[a-z0-9_]{1,63}", slot) and not slot.startswith("pg_"), "slot name")
    if mode == "replica":
        folder = Path(env["REPLICA_SECRET_DIR"])
        certificates(folder, "primary-ca.crt", secondary)
        pwd = folder / "replica.pass"
        file_check(pwd)
        require(
            re.fullmatch(rb"[a-zA-Z0-9_-]{32,128}\n?", pwd.read_bytes()), "replication credential"
        )
        return
    network = ipaddress.IPv4Network(env.get("ATTENDANCE_DB_CIDR", "172.29.137.0/24"))
    require(
        network.prefixlen == 24 and any(network.subnet_of(n) for n in PRIVATE), "private bridge"
    )
    require(primary not in network and secondary not in network, "bridge overlap")
    certificates(Path(env["PRIMARY_SECRET_DIR"]), "standby-ca.crt", primary)
    worker = root / "storage/database-backup"
    normal = read_env(worker / ".env")
    restore = read_env(worker / ".env.receipts")
    require(
        set(normal) <= {"DATABASE_BACKUP_KEY", "DATABASE_BACKUP_RETENTION_14D_APPROVED"},
        "backup settings",
    )
    require(set(restore) == {"CUTOVER_PUBLIC_KEY", "RECEIPT_STANDBY_DSN"}, "restore settings")
    for key in (normal["DATABASE_BACKUP_KEY"], restore["CUTOVER_PUBLIC_KEY"]):
        raw = base64.b64decode(key, validate=True)
        require(len(raw) == 32 and len(set(raw)) > 1, "invalid backup key")
    require(normal["DATABASE_BACKUP_KEY"] != restore["CUTOVER_PUBLIC_KEY"], "separate keys")
    pwd = env["ATTENDANCE_BACKUP_PASSWORD"]
    require(re.fullmatch("[a-zA-Z0-9_-]{32,128}", pwd), "backup password format")
    expected = f"postgresql://attendance_backup:{pwd}@{secondary}:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt"
    require(restore["RECEIPT_STANDBY_DSN"] == expected, "standby DSN")
    receiver = urlsplit(env["ALERT_RECEIVER"])
    require(
        receiver.scheme == "https"
        and receiver.hostname
        and receiver.username is None
        and receiver.password is None
        and not receiver.query
        and not receiver.fragment
        and not receiver.hostname.rstrip(".").endswith(".localhost")
        and receiver.hostname.rstrip(".")
        not in ("localhost", urlsplit(env["APP_URL"]).hostname, str(primary), str(secondary))
        and receiver.port != 0,
        "independent alert endpoint",
    )
    try:
        receiver_ip = ipaddress.ip_address(receiver.hostname)
    except ValueError:
        require(re.fullmatch("[a-z0-9.-]+", receiver.hostname), "receiver host")
    else:
        require(
            not receiver_ip.is_loopback
            and not receiver_ip.is_unspecified
            and not receiver_ip.is_link_local,
            "receiver host",
        )
    token = Path(env["ALERT_TOKEN_FILE"])
    require(token.is_absolute(), "absolute token path")
    file_check(token)
    value = token.read_bytes().strip()
    require(value.isascii() and len(value) >= 32 and not re.search(rb"\s", value), "receiver token")
    require(
        env["MONITOR_TLS_HOST"] and env["MONITOR_TLS_HOST"] == urlsplit(env["APP_URL"]).hostname,
        "TLS monitor",
    )
    if mode == "release":
        validate_backup(root / "backups/health/health.json", datetime.now(UTC))
    # Compare the rendered graph to this validated snapshot, never a second read.
    return normal, restore


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("primary", "replica", "release"))
    parser.add_argument("--env-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        validate(args.mode, read_env(args.env_file), Path(__file__).resolve().parents[1])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        raise SystemExit(
            "Receipt preflight failed. Check private network, certificates, credentials, monitoring and backup evidence."
        ) from None
    print(
        "Offline receipt checks passed. Live streaming and off-site backup require independent verification."
    )
