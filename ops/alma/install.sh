#!/usr/bin/env bash
# Run once as administrator on a fresh host.
set -euo pipefail
umask 077
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Gunakan sudo"
case "${1:-}" in
  primary) ipaddr=192.168.20.2; file=production.env;;
  replica) ipaddr=192.168.20.3; file=replica.env;;
  *) fail "install.sh primary|replica";;
esac
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fxq "$ipaddr" || fail "IP host salah"
[[ -f $1/$file && -f setup.sh && ! -e /etc/smart-attendance && ! -e /srv/smart-attendance ]] || fail "Paket tidak lengkap atau instalasi sudah ada"
[[ -z $(find "$1" ! -type f ! -type d -print -quit) ]] || fail "Tipe file paket tidak valid"
getent group docker >/dev/null || fail "Grup docker belum ada"
if ! id attendance-deploy >/dev/null 2>&1; then
  if getent passwd 10001 >/dev/null; then fail "UID 10001 sudah terpakai. Jangan ubah UID akun lama."; fi
  useradd -m -u 10001 -U -G docker -s /bin/bash attendance-deploy
fi
[[ $(id -u attendance-deploy) == 10001 ]] && id -nG attendance-deploy | grep -qw docker || fail "Periksa UID dan grup attendance-deploy"
owner=attendance-deploy
group=$(id -gn "$owner")
install -d -m 700 -o "$owner" -g "$group" /srv/smart-attendance /etc/smart-attendance
cp -R "$1/." /etc/smart-attendance/
chown -R "$owner:$group" /etc/smart-attendance
find /etc/smart-attendance -type d -exec chmod 700 {} +
find /etc/smart-attendance -type f -exec chmod 600 {} +
install -m 755 setup.sh /usr/local/bin/attendance-setup
echo "Jalankan sudo -iu attendance-deploy /usr/local/bin/attendance-setup prepare"
