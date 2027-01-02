#!/usr/bin/env bash
set -euo pipefail
umask 077
app=/srv/smart-attendance
etc=/etc/smart-attendance
repo=https://github.com/saras008/attendee.git
action=${1:-help}
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Jalankan sebagai root"
if [[ $action == randomize ]]; then
  [[ -f /usr/local/bin/attendance-randomize ]] || fail "Pasang randomize.py di primary dahulu"
  shift
  exec python3.11 -I /usr/local/bin/attendance-randomize "$@"
fi
case "$action" in
  prepare|check|initialize|up|status) ;;
  *) fail "attendance-setup prepare|check|initialize|up|status [--revision SHA]";;
esac
[[ $# == 1 || ( $# == 3 && $2 == --revision ) ]] || fail "Gunakan --revision diikuti SHA lengkap"
cd "$etc"
if [[ -f production.env && ! -e replica.env ]]; then
  role=primary; ipaddr=192.168.20.2; file=$etc/production.env
elif [[ -f replica.env && ! -e production.env ]]; then
  role=replica; ipaddr=192.168.20.3; file=$etc/replica.env
  [[ $action != initialize ]] || fail "Initialize hanya di primary"
else
  fail "Pasang hanya konfigurasi untuk host ini"
fi
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fx "$ipaddr" >/dev/null || fail "IP host harus $ipaddr"
for path in "$app" "$etc" "$file"; do
  [[ -O $path && ! -L $path ]] || fail "Periksa kepemilikan root dan symlink: $path"
done
sha=${3:-}
if [[ $# == 1 && -f revision ]]; then sha=$(cat revision); fi
if [[ $# == 3 || -n $sha || $action == initialize || $action == up || ! -d $app/.git ]]; then
  [[ $sha =~ ^[0-9a-f]{40}$ ]] || fail "Berikan --revision SHA 40 karakter dari catatan rilis"
fi
origin=https://attendance.griyaresikmandiri.com
if [[ -f origin ]]; then origin=$(cat origin); fi
python3.11 --version
security=$(docker --context default info --format '{{json .SecurityOptions}}')
[[ $security != *rootless* && $security != *userns* ]] || fail "Pemetaan UID Docker tidak didukung"
docker --context default compose version
fresh=0
if [[ $action == prepare && ! -d $app/.git ]]; then
  fresh=1
  umask 022
  git clone --no-checkout "$repo" "$app"
  git -C "$app" checkout --detach "$sha"
  git -C "$app" submodule update --init --recursive
  umask 077
fi
cd "$app"
[[ -d .git && $(git remote get-url origin) == "$repo" ]] || fail "Periksa repository di $app"
head=$(git rev-parse HEAD)
[[ -z $sha || $sha == "$head" ]] || fail "SHA checkout berbeda dari revisi yang disetujui"
[[ ! -e .env && ! -e frontend/.env && ! -e frontend/.env.local ]] || fail "Konfigurasi development ditemukan"
changes=$(git status --porcelain --ignore-submodules=none)
[[ -z $changes ]] || fail "Checkout tidak bersih. Periksa git status --short"
echo "Host $role ($ipaddr), HEAD $head"
compose=(env -i "HOME=$HOME" "PATH=$PATH" docker --context default compose)
if [[ $role == replica ]]; then
  compose+=(--env-file "$file" -f docker-compose.replica.yml)
  if [[ $action == status ]]; then exec "${compose[@]}" ps --all; fi
  grep -Fxq "REPLICA_BIND_IP=$ipaddr" "$file" && grep -Fxq 'PRIMARY_BIND_IP=192.168.20.2' "$file" || fail "IP replica.env tidak sesuai"
  python3.11 scripts/check_receipt_stack.py replica --env-file "$file"
  "${compose[@]}" config -q
  if [[ $action == up ]]; then
    "${compose[@]}" up -d --wait --wait-timeout 900
  else
    echo "Replica siap untuk tahap up setelah initialize primary"
  fi
  exit 0
fi
if [[ $action == status ]]; then
  exec "${compose[@]}" --project-name smart-attendance-prod --env-file "$file" --profile monitoring \
    -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.primary-tls.yml \
    -f docker-compose.alert-relay.yml ps --all
fi
grep -Fxq "PRIMARY_BIND_IP=$ipaddr" "$file" && grep -Fxq 'REPLICA_BIND_IP=192.168.20.3' "$file" || fail "IP production.env tidak sesuai"
args=(--env-file "$file" --expected-origin "$origin")
if [[ $action == prepare ]]; then
  for path in storage storage/database-backup backups backups/database backups/health; do
    [[ ! -L $path ]] || fail "Symlink tidak didukung: $path"
  done
  for f in .env .env.receipts; do
    target=storage/database-backup/$f
    git check-ignore -q "$target" || fail "File rahasia tidak diabaikan Git"
    [[ ! -L $target ]] || fail "Symlink tidak didukung: $target"
    if [[ ! -e $target ]]; then
      [[ $fresh == 1 ]] || fail "Konfigurasi lama tidak lengkap: $target. Pulihkan dari vault."
      [[ -s $etc/database-backup/$f && ! -L $etc/database-backup/$f ]] || fail "File backup belum tersedia: $target"
      mkdir -p storage/database-backup
      install -m 600 "$etc/database-backup/$f" "$target"
    fi
  done
  python3.11 scripts/production_compose.py check "${args[@]}"
  # Root reads private env files. Only container bind mounts need UID 10001.
  python3.11 - <<'PY'
from pathlib import Path
from scripts.check_receipt_stack import read_env
import os

etc = Path("/etc/smart-attendance")
env = read_env(etc / "production.env")
token = etc / "alert.token"
ca = etc / "primary/standby-ca.crt"
health = Path("backups/health/health.json")
if env["ALERT_TOKEN_FILE"] != str(token) or env["PRIMARY_SECRET_DIR"] != str(ca.parent):
    raise SystemExit("Periksa lokasi token dan sertifikat sebelum mengatur izin")
files = [token, ca]
if health.exists() or health.is_symlink():
    files.append(health)
for path in files:
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise SystemExit(f"File mount tidak aman: {path}")
for path in [Path("backups/database"), health.parent]:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(path, 10001, 10001)
    path.chmod(0o700)
for path in files:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if path != ca:
            os.fchown(fd, 10001, 10001)
        os.fchmod(fd, 0o644 if path == ca else 0o600)
    finally:
        os.close(fd)
PY
  echo "Primary siap. Tidak ada layanan yang dimulai."
  exit 0
fi
if [[ $action == up ]]; then
  action=release
  [[ -s backups/health/health.json ]] || fail "Backup terverifikasi belum tersedia"
fi
if [[ $action != check ]]; then
  [[ -s $etc/ci-receipt.json ]] || fail "Pasang artifact CI resmi untuk revisi yang disetujui"
  args+=(--approved-revision "$sha" --ci-receipt "$etc/ci-receipt.json")
fi
exec python3.11 scripts/production_compose.py "$action" "${args[@]}"
