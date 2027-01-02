#!/usr/bin/env bash
set -euo pipefail
umask 077
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Jalankan sebagai root"
cd "$(dirname "${BASH_SOURCE[0]}")"
app=/srv/smart-attendance
etc=/etc/smart-attendance
case "${1:-}" in
  primary) ipaddr=192.168.20.2; file=production.env; other=replica.env;;
  replica) ipaddr=192.168.20.3; file=replica.env; other=production.env;;
  *) fail "install.sh primary|replica [--existing]";;
esac
[[ $# == 1 || ( $# == 2 && $2 == --existing ) ]] || fail "Opsi tidak dikenal"
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fx "$ipaddr" >/dev/null || fail "IP host salah"
[[ -f setup.sh && ! -L setup.sh ]] || fail "setup.sh tidak tersedia"
if [[ ${2:-} == --existing ]]; then
  [[ -d $app/.git && -s $etc/$file && ! -e $etc/$other ]] || fail "Periksa checkout dan env untuk $1"
  for path in "$app" "$etc" "$etc/$file"; do
    [[ ! -L $path && -O $path ]] || fail "Periksa kepemilikan root dan symlink: $path"
  done
else
  [[ -f $1/$file && ! -L $1 && ! -e $etc && ! -e $app ]] || fail "Paket tidak lengkap atau instalasi sudah ada. Gunakan --existing untuk konfigurasi yang sudah terpasang."
  [[ -z $(find "$1" ! -type f ! -type d -print -quit) ]] || fail "Tipe file paket tidak valid"
  install -d -m 700 "$app" "$etc"
  cp -R "$1/." "$etc/"
  find "$etc" -type d -exec chmod 700 {} +
  find "$etc" -type f -exec chmod 600 {} +
fi
if [[ $1 == primary && -f randomize.py && ! -L randomize.py ]]; then
  install -m 700 -o root -g root randomize.py /usr/local/bin/attendance-randomize
fi
install -m 755 -o root -g root setup.sh /usr/local/bin/attendance-setup
echo "Jalankan /usr/local/bin/attendance-setup prepare sebagai root"
