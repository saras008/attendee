#!/usr/bin/env bash
set -euo pipefail
umask 077
app=/srv/smart-attendance
etc=/etc/smart-attendance
repo=https://github.com/saras008/attendee.git
action=${1:-help}
fail() { echo "$*" >&2; exit 1; }
[[ $# == 1 || ( $# == 2 && $2 == --manual ) ]] || fail "Gunakan satu aksi dan opsi --manual bila diperlukan"
manual=${2:-}
case "$action" in
  prepare|check|initialize|up|status) ;;
  *) fail "setup.sh prepare | check | initialize | up | status";;
esac
[[ $(id -u) == 10001 ]] || fail "Gunakan akun deployment khusus UID 10001"
cd "$etc"
if [[ -f production.env && ! -e replica.env ]]; then
  role=primary; ipaddr=192.168.20.2
elif [[ -f replica.env && ! -e production.env ]]; then
  [[ -z $manual ]] || fail "Opsi --manual hanya untuk primary"
  role=replica; ipaddr=192.168.20.3
else
  fail "Pasang hanya paket untuk host ini"
fi
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fxq "$ipaddr" || fail "IP host harus $ipaddr"
sha=$(cat revision)
origin=$(cat origin)
[[ $sha =~ ^[0-9a-f]{40}$ ]] || fail "SHA tidak valid"
python3.11 --version
docker --context default info >/dev/null
docker --context default compose version
if [[ $action == prepare && ! -d $app/.git ]]; then
  docker --context default info --format '{{json .SecurityOptions}}' | grep -Eq 'rootless|userns' && fail "Periksa pemetaan UID Docker terlebih dahulu"
  umask 022
  git clone --no-checkout "$repo" "$app"
  git -C "$app" checkout --detach "$sha"
  umask 077
fi
cd "$app"
[[ $(git remote get-url origin) == "$repo" && $(git rev-parse HEAD) == "$sha" ]] || fail "Repository atau SHA tidak sesuai"
[[ ! -e .env && ! -e frontend/.env && ! -e frontend/.env.local ]] || fail "Hapus konfigurasi development dari checkout production"
if [[ $action == prepare ]]; then
  git submodule update --init --recursive
  if [[ $role == primary ]]; then
    for f in .env .env.receipts; do
      git check-ignore -q "storage/database-backup/$f" || fail "File rahasia tidak diabaikan Git"
    done
    mkdir -p storage/database-backup backups/database backups/health
    chmod 700 storage/database-backup backups/database backups/health
    for f in .env .env.receipts; do
      target=storage/database-backup/$f
      if [[ -e $target ]]; then
        cmp -s "$etc/database-backup/$f" "$target" || fail "Konfigurasi backup berbeda"
      else
        install -m 600 "$etc/database-backup/$f" "$target"
      fi
    done
  fi
  action=check
fi
[[ -z $(git status --porcelain --ignore-submodules=none) ]] || fail "Checkout tidak bersih"
compose=(env -i "HOME=$HOME" "PATH=$PATH" docker --context default compose)
if [[ $role == replica ]]; then
  file=$etc/replica.env
  compose+=(--env-file "$file" -f docker-compose.replica.yml)
  if [[ $action == status ]]; then exec "${compose[@]}" ps --all; fi
  python3.11 scripts/check_receipt_stack.py replica --env-file "$file"
  "${compose[@]}" config -q
  case "$action" in
    check) echo "Replica siap untuk tahap up setelah initialize primary";;
    up) "${compose[@]}" up -d --wait --wait-timeout 900;;
    *) fail "Initialize hanya di primary";;
  esac
  exit 0
fi
file=$etc/production.env
grep -Fxq "APP_URL=$origin" "$file" || fail "Origin tidak sesuai"
if [[ $action == status ]]; then
  exec "${compose[@]}" --project-name smart-attendance-prod --env-file "$file" --profile monitoring \
    -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.primary-tls.yml \
    -f docker-compose.alert-relay.yml ps --all
fi
args=(--env-file "$file")
if grep -q -- '--expected-origin' scripts/production_compose.py; then
  args+=(--expected-origin "$origin")
fi
if [[ $action == up ]]; then
  action=release
  [[ -s backups/health/health.json ]] || fail "Backup terverifikasi belum tersedia"
fi
if [[ $manual == --manual ]]; then
  [[ -s $etc/manual-approval.sig ]] || fail "Pasang tanda tangan verifikasi lokal"
  args+=(--approved-revision "$sha" --manual-signature "$etc/manual-approval.sig")
elif [[ $action != check ]]; then
  [[ -s $etc/ci-receipt.json ]] || fail "Pasang artifact CI resmi"
  args+=(--approved-revision "$sha" --ci-receipt "$etc/ci-receipt.json")
fi
exec python3.11 scripts/production_compose.py "$action" "${args[@]}"
