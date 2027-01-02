"""Generate a new installation in a private directory outside the checkout."""

import base64
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ETC = Path("/etc/smart-attendance")


def read(path):
    result = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        k, sep, v = line.partition("=")
        if not sep or k in result or re.search(r'[\s$#\\"\x00]', v):
            raise ValueError("Format env tidak valid")
        result[k] = v
    return result


def write(path, data):
    with path.open("x") as f:
        f.write(data + "\n")


def save(path, values):
    write(path, "\n".join(f"{k}={v}" for k, v in values.items()))


def openssl(*args):
    subprocess.run(
        ["openssl", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def certificates(first, second, network):
    with tempfile.TemporaryDirectory(dir=first) as tmp:
        ca, key = Path(tmp) / "ca.crt", Path(tmp) / "ca.key"
        openssl(
            "req",
            "-new",
            "-x509",
            "-nodes",
            "-newkey",
            "rsa:3072",
            "-days",
            "730",
            "-subj",
            "/CN=Attendance private CA",
            "-addext",
            "basicConstraints=critical,CA:TRUE",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout",
            key,
            "-out",
            ca,
        )
        for folder, role, peer in [(first, "PRIMARY", "standby"), (second, "REPLICA", "primary")]:
            ip = network[role + "_BIND_IP"]
            csr, ext = Path(tmp) / "server.csr", Path(tmp) / "ext"
            ext.write_text(
                f"subjectAltName=IP:{ip}\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n"
            )
            openssl(
                "req",
                "-new",
                "-nodes",
                "-newkey",
                "rsa:3072",
                "-subj",
                f"/CN={ip}",
                "-keyout",
                folder / "server.key",
                "-out",
                csr,
            )
            openssl(
                "x509",
                "-req",
                "-in",
                csr,
                "-CA",
                ca,
                "-CAkey",
                key,
                "-set_serial",
                str(secrets.randbits(120) + 1),
                "-days",
                "365",
                "-extfile",
                ext,
                "-out",
                folder / "server.crt",
            )
            openssl(
                "verify",
                "-CAfile",
                ca,
                "-verify_ip",
                ip,
                "-purpose",
                "sslserver",
                folder / "server.crt",
            )
            (folder / f"{peer}-ca.crt").write_bytes(ca.read_bytes())


def generate(config, out):
    os.umask(0o077)
    cfg = read(config)
    if cfg.keys() != read(HERE / "setup.env.example").keys() or not all(cfg.values()):
        sys.exit("Lengkapi semua kolom setup.env")
    sha = cfg.pop("APPROVED_REVISION")
    public = cfg.pop("CUTOVER_PUBLIC_KEY")
    origin = cfg["APP_URL"]
    host = urlsplit(origin).hostname
    receiver = urlsplit(cfg["ALERT_RECEIVER"])
    if not re.fullmatch("[0-9a-f]{40}", sha) or len(base64.b64decode(public, validate=True)) != 32:
        sys.exit("Periksa SHA dan public key Ed25519")
    if (
        not host
        or origin != f"https://{host}"
        or receiver.scheme != "https"
        or not receiver.hostname
        or receiver.hostname == host
        or receiver.username
        or receiver.query
        or receiver.fragment
    ):
        sys.exit("Periksa origin dan endpoint HTTPS independen")
    out.mkdir(mode=0o700)
    p, r = out / "primary", out / "replica"
    for folder in [p, r, p / "primary", r / "replica", p / "database-backup"]:
        folder.mkdir()
    net = read(HERE / "replica.env.example")
    save(r / "replica.env", net)
    del net["REPLICA_SECRET_DIR"]
    env = read(HERE / "production.env.example")
    env.update(
        net,
        **cfg,
        MONITOR_TLS_HOST=host,
        PRIMARY_SECRET_DIR=str(ETC / "primary"),
        ALERT_TOKEN_FILE=str(ETC / "alert.token"),
        PRODUCTION_DB_VOLUME="smart_attendance_prod_db",
        STORAGE_SECRET_KEY=base64.b64encode(os.urandom(32)).decode(),
    )
    for k in env:
        if k.endswith("_PASSWORD") or k in ("SECRET_KEY", "DEVICE_WEB_BFF_KEY"):
            env[k] = secrets.token_hex(32)
    if not all(env.values()):
        sys.exit("Template belum lengkap")
    save(p / "production.env", env)
    write(p / "alert.token", secrets.token_hex(32))
    write(r / "replica/replica.pass", env["ATTENDANCE_REPLICA_PASSWORD"])
    save(
        p / "database-backup/.env",
        {"DATABASE_BACKUP_KEY": base64.b64encode(os.urandom(32)).decode()},
    )
    dsn = (
        "postgresql://attendance_backup:"
        + env["ATTENDANCE_BACKUP_PASSWORD"]
        + "@"
        + net["REPLICA_BIND_IP"]
        + ":5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt"
    )
    save(
        p / "database-backup/.env.receipts",
        {"CUTOVER_PUBLIC_KEY": public, "RECEIPT_STANDBY_DSN": dsn},
    )
    certificates(p / "primary", r / "replica", net)
    for folder in (p, r):
        write(folder / "revision", sha)
        write(folder / "origin", origin)
    print("Paket primary dan replica siap. Simpan terpisah dan aman.")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
