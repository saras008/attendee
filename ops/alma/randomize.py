"""One-time secret replacement for a new, uninitialized Smart Attendance primary."""

import argparse
import base64
import fcntl
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

ETC = Path("/etc/smart-attendance")
APP = Path("/srv/smart-attendance")
HEX_KEYS = (
    "POSTGRES_PASSWORD",
    "ATTENDANCE_MIGRATION_PASSWORD",
    "ATTENDANCE_API_PASSWORD",
    "ATTENDANCE_WORKER_PASSWORD",
    "ATTENDANCE_MONITOR_PASSWORD",
    "ATTENDANCE_BACKUP_PASSWORD",
    "ATTENDANCE_REPLICA_PASSWORD",
    "REDIS_PASSWORD",
    "SECRET_KEY",
    "DEVICE_WEB_BFF_KEY",
    "BOOTSTRAP_ADMIN_PASSWORD",
)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def read(path):
    require(path.resolve() == path and path.is_file(), f"Periksa file {path}")
    mode = path.stat()
    require(mode.st_nlink == 1 and not mode.st_mode & 0o077, f"Periksa izin 0600 untuk {path}")
    return path.read_bytes()


def values(data):
    env = {}
    for line in data.decode().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, sep, value = line.partition("=")
        require(
            sep and re.fullmatch("[A-Z][A-Z0-9_]*", name) and name not in env,
            "Format env tidak valid atau nama variabel duplikat",
        )
        env[name] = value
    return env


def replace(data, replacements):
    env = values(data)
    missing = set(replacements) - env.keys()
    require(not missing, "Variabel tidak ditemukan: " + ", ".join(sorted(missing)))
    lines = data.decode().splitlines(keepends=True)
    for i, line in enumerate(lines):
        name = line.partition("=")[0]
        if name in replacements:
            ending = line[len(line.rstrip("\r\n")) :]
            lines[i] = f"{name}={replacements[name]}{ending}"
    return "".join(lines).encode()


def generate(env_data, receipts):
    env = values(env_data)
    require(
        env.get("APP_ENV") == "production"
        and env.get("PRIMARY_BIND_IP") == "192.168.20.2"
        and env.get("REPLICA_BIND_IP") == "192.168.20.3",
        "Konfigurasi host tidak sesuai",
    )
    updates = {key: secrets.token_hex(32) for key in HEX_KEYS}
    updates["STORAGE_SECRET_KEY"] = base64.b64encode(secrets.token_bytes(32)).decode()
    dsn = (
        "postgresql://attendance_backup:"
        + updates["ATTENDANCE_BACKUP_PASSWORD"]
        + "@192.168.20.3:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt"
    )
    return replace(env_data, updates), replace(receipts, {"RECEIPT_STANDBY_DSN": dsn})


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def docker(*args):
    return subprocess.check_output(
        ["docker", "--context", "default", *args], text=True, stderr=subprocess.PIPE, timeout=30
    ).splitlines()


def ensure_empty(env):
    volume = env.get("PRODUCTION_DB_VOLUME", "")
    require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]+", volume), "Periksa PRODUCTION_DB_VOLUME")
    volumes = docker("volume", "ls", "-q")
    require(
        volume not in volumes and not any(v.startswith("smart-attendance-prod_") for v in volumes),
        "Volume produksi ditemukan. Jangan ganti kunci pada sistem yang sudah diinisialisasi.",
    )
    require(
        not docker(
            "ps", "-aq", "--filter", "label=com.docker.compose.project=smart-attendance-prod"
        ),
        "Container produksi ditemukan. Gunakan rotasi terkoordinasi.",
    )
    for name in ("database", "health"):
        path = APP / "backups" / name
        require(not path.exists() or not any(path.iterdir()), "Backup atau status lama ditemukan.")


def validate():
    subprocess.run(
        [
            "python3.11",
            "scripts/production_compose.py",
            "check",
            "--env-file",
            str(ETC / "production.env"),
        ],
        cwd=APP,
        check=True,
        capture_output=True,
    )


def apply():
    prod = ETC / "production.env"
    receipts = APP / "storage/database-backup/.env.receipts"
    old, old_dsn = read(prod), read(receipts)
    ensure_empty(values(old))
    history = ETC / "before-randomize"
    require(
        not history.exists(), "Sudah diproses. Jangan generate ulang. Periksa before-randomize."
    )
    new, new_dsn = generate(old, old_dsn)
    history.mkdir(mode=0o700)
    atomic(history / "production.env", old)
    atomic(history / ".env.receipts", old_dsn)
    require(read(prod) == old and read(receipts) == old_dsn, "File berubah saat proses berjalan")
    try:
        atomic(receipts, new_dsn)
        atomic(prod, new)
        validate()
    except BaseException:
        atomic(prod, old)
        atomic(receipts, old_dsn)
        history.rename(ETC / ("failed-randomize-" + secrets.token_hex(8)))
        print(
            "Validasi gagal. File lama dipulihkan. Periksa konfigurasi sebelum melanjutkan.",
            file=sys.stderr,
        )
        raise
    atomic(history / "complete", b"ok\n")
    print("12 variabel production.env dan DSN backup diperbarui. Validasi offline lulus.")


# The password travels only over SSH stdin, never in command arguments or output.
REMOTE = r"""set -eu
umask 077
cd /etc/smart-attendance
grep -Fxq 'REPLICA_BIND_IP=192.168.20.3' replica.env
test ! -e production.env
test ! -L replica
test -d replica
test ! -L replica/replica.pass
test -f replica/replica.pass
volumes=$(docker --context default volume ls -q)
case "$volumes" in *attendance-production-replica_replica_data*) exit 1;; esac
containers=$(docker --context default ps -aq --filter label=com.docker.compose.project=attendance-production-replica)
test -z "$containers"
test ! -L replica/replica.pass.before-randomize
if [ "$check_only" = 1 ]; then test ! -e replica/replica.pass.before-randomize; exit; fi
tmp=$(mktemp replica/.new-pass.XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
cat > "$tmp"
test "$(wc -c < "$tmp")" -eq 65
grep -Exq '[0-9a-f]{64}' "$tmp"
if cmp -s "$tmp" replica/replica.pass; then exit 0; fi
test ! -e replica/replica.pass.before-randomize
cp -p replica/replica.pass replica/replica.pass.before-randomize
mv "$tmp" replica/replica.pass
"""


def remote(password=None):
    subprocess.run(
        [
            "ssh",
            "-T",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ConnectTimeout=10",
            "root@192.168.20.3",
            ("check_only=1\n" if password is None else "check_only=0\n") + REMOTE,
        ],
        input=b"" if password is None else (password + "\n").encode(),
        check=True,
        stdout=subprocess.DEVNULL,
    )


def sync():
    require((ETC / "before-randomize/complete").is_file(), "Jalankan --new-install dahulu")
    env = values(read(ETC / "production.env"))
    ensure_empty(env)
    require(env.get("REPLICA_BIND_IP") == "192.168.20.3", "IP replica berubah")
    password = env["ATTENDANCE_REPLICA_PASSWORD"]
    require(re.fullmatch("[a-f0-9]{64}", password), "Password replica tidak valid")
    remote(password)
    print("replica.pass Server 2 sudah sesuai.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--new-install",
        action="store_true",
        help="Hanya sebelum initialize dan sebelum ada data terenkripsi",
    )
    parser.add_argument(
        "--sync-replica", action="store_true", help="Sinkronkan replica.pass melalui SSH"
    )
    args = parser.parse_args()
    require(args.new_install or args.sync_replica, "Pilih --new-install atau --sync-replica")
    require(os.geteuid() == 0, "Jalankan sebagai root")
    os.umask(0o077)
    require(
        ETC.resolve() == ETC and ETC.stat().st_uid == 0 and not ETC.stat().st_mode & 0o077,
        "Direktori /etc/smart-attendance harus milik root dengan izin 0700",
    )
    lock = os.open(ETC, os.O_RDONLY | os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if args.new_install:
        if args.sync_replica:
            try:
                remote()
            except (OSError, subprocess.SubprocessError):
                sys.exit("Pemeriksaan SSH atau replica gagal. File primary belum diubah.")
        apply()
    if args.sync_replica:
        try:
            sync()
        except (OSError, subprocess.SubprocessError):
            sys.exit(
                "Sinkronisasi gagal. Periksa akses SSH dan volume replica. Ulangi hanya --sync-replica."
            )
    else:
        print("Sinkronkan dengan --sync-replica sebelum initialize.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(
            f"Proses dihentikan ({type(error).__name__}). Periksa Docker, file dan validasi offline."
        )
