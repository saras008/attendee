"""Setup produksi dua host. Jalankan dari checkout rilis yang sudah diverifikasi."""

import argparse
import base64
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import production_compose as prod
    from .check_receipt_stack import endpoint, read_env, validate
else:
    import production_compose as prod
    from check_receipt_stack import endpoint, read_env, validate

ROOT = prod.ROOT
CONFIG = Path("/etc/smart-attendance")
SLOT = "attendance_secondary"


def key():
    return base64.b64encode(secrets.token_bytes(32)).decode()


def save(files):
    for path in files:
        if path.exists() or path.is_symlink():
            raise SystemExit(f"Berkas sudah ada, setup dibatalkan: {path}")
    for path, values in files.items():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            for name, value in values.items():
                stream.write(f"{name}={value}\n")


def prepare(args, root, config):
    primary, replica = endpoint(args.primary_ip), endpoint(args.replica_ip)
    if primary == replica:
        raise SystemExit("IP primary dan replika harus berbeda.")
    common = {
        "APP_ENV": "production",
        "PRIMARY_BIND_IP": str(primary),
        "REPLICA_BIND_IP": str(replica),
        "RECEIPT_STANDBY": SLOT,
    }
    if args.mode == "new-replica":
        folder = config / "replica"
        save({config / "replica.env": dict(common, REPLICA_SECRET_DIR=str(folder))})
        folder.mkdir(mode=0o700, exist_ok=True)
        print(f"Pasang server.crt, server.key, primary-ca.crt dan replica.pass di {folder}")
        return
    values = dict(
        line.split("=", 1)
        for line in (root / "docker/production.env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    for name in values:
        if name.endswith("_PASSWORD") or name in ("SECRET_KEY", "DEVICE_WEB_BFF_KEY"):
            values[name] = secrets.token_urlsafe(36)
    folder = config / "primary"
    values.update(
        common,
        APP_URL="https://" + args.domain,
        MONITOR_TLS_HOST=args.domain,
        ACME_EMAIL=args.acme_email,
        BOOTSTRAP_ADMIN_EMAIL=args.admin_email,
        ALERT_RECEIVER=args.alert_receiver,
        ALERT_TOKEN_FILE=str(config / "alert.token"),
        PRIMARY_SECRET_DIR=str(folder),
        STORAGE_SECRET_KEY=key(),
        PRODUCTION_DB_VOLUME="smart-attendance-prod-postgres",
    )
    if any(re.search(r"""[\s#$'"\\]""", x) for x in values.values()):
        raise SystemExit("Karakter tidak valid pada parameter konfigurasi.")
    prod.credentials(values)
    if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]+)?(/[a-zA-Z0-9._~/-]*)?", args.alert_receiver):
        raise SystemExit("Gunakan URL HTTPS penerima alarm tanpa token.")
    if len(base64.b64decode(args.cutover_public_key, validate=True)) != 32:
        raise SystemExit("Kunci publik cutover harus 32 byte Base64.")
    backup = root / "storage/database-backup"
    dsn = (
        f"postgresql://attendance_backup:{values['ATTENDANCE_BACKUP_PASSWORD']}"
        f"@{replica}:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt"
    )
    save(
        {
            config / "production.env": values,
            backup / ".env": {"DATABASE_BACKUP_KEY": key()},
            backup / ".env.receipts": {
                "CUTOVER_PUBLIC_KEY": args.cutover_public_key,
                "RECEIPT_STANDBY_DSN": dsn,
            },
        }
    )
    folder.mkdir(mode=0o700, exist_ok=True)
    print(f"Pasang server.crt, server.key dan standby-ca.crt di {folder}")
    print(f"Pasang token di {config / 'alert.token'}. Simpan kredensial di pengelola rahasia.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ("new-primary", "new-replica"):
        command = commands.add_parser(mode, help="Buat konfigurasi instalasi baru")
        command.add_argument(
            "--primary-ip", default="192.168.20.2", help="IP privat primary (bawaan %(default)s)"
        )
        command.add_argument(
            "--replica-ip", default="192.168.20.3", help="IP privat replica (bawaan %(default)s)"
        )
        if mode == "new-primary":
            for name in (
                "domain",
                "admin-email",
                "acme-email",
                "alert-receiver",
                "cutover-public-key",
            ):
                command.add_argument("--" + name, required=True)
    for mode in ("check", "check-replica", "start-replica", "initialize", "release"):
        command = commands.add_parser(mode)
        if mode in ("initialize", "release"):
            for name in ("expected-origin", "approved-revision", "ci-receipt"):
                command.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if args.mode.startswith("new-"):
        prepare(args, ROOT, CONFIG)
        return
    if args.mode.endswith("-replica"):
        path = CONFIG / "replica.env"
        env = read_env(path)
        if set(env) != {
            "APP_ENV",
            "PRIMARY_BIND_IP",
            "REPLICA_BIND_IP",
            "RECEIPT_STANDBY",
            "REPLICA_SECRET_DIR",
        }:
            raise SystemExit("Periksa variabel replica.env.")
        validate("replica", env, ROOT)
        cmd = [
            "docker",
            "--context",
            "default",
            "compose",
            "--env-file",
            str(path),
            "-f",
            "docker-compose.replica.yml",
        ]
        prod.run(cmd + ["config", "-q"])
        if args.mode == "start-replica":
            prod.run(cmd + ["up", "-d", "--wait", "--wait-timeout", "900"])
            print("Replika sehat secara lokal. Verifikasi streaming dan replay di primary.")
        else:
            print("Konfigurasi replika valid.")
        return
    cmd = [
        sys.executable,
        str(ROOT / "scripts/production_compose.py"),
        args.mode,
        "--env-file",
        str(CONFIG / "production.env"),
    ]
    if args.mode != "check":
        cmd.extend(
            [
                "--expected-origin",
                args.expected_origin,
                "--ci-receipt",
                args.ci_receipt,
                "--approved-revision",
                args.approved_revision,
            ]
        )
    sys.exit(subprocess.call(cmd))


if __name__ == "__main__":
    try:
        main()
    except (prod.Blocked, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Setup dibatalkan. Periksa konfigurasi dan izin berkas ({type(exc).__name__}).")
