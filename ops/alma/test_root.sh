#!/usr/bin/env bash
# Run only in a throwaway Linux container with no network or Docker socket.
set -euo pipefail
[[ -f /.dockerenv && ! -e /var/run/docker.sock && ! -e /etc/smart-attendance && ! -e /srv/smart-attendance ]] || exit 2
cd /tmp/alma
role=$1
export role
app=/srv/smart-attendance
etc=/etc/smart-attendance
umask 077
mkdir -p "$app"/{.git,scripts,storage/database-backup} "$etc/$role"
cp /tmp/check_receipt_stack.py "$app/scripts/"
ln -s "$(command -v python)" /usr/local/bin/python3.11
cat > /usr/local/bin/ip <<'STUB'
#!/bin/bash
if [[ $role == primary ]]; then echo '2: eth0 inet 192.168.20.2/24'; else echo '2: eth0 inet 192.168.20.3/24'; fi
STUB
cat > /usr/local/bin/git <<'STUB'
#!/bin/bash
case "$1" in
remote) echo https://github.com/saras008/attendee.git;;
rev-parse) printf '%040d\n' 1;;
status|check-ignore) ;;
*) exit 2;;
esac
STUB
cat > /usr/local/bin/docker <<'STUB'
#!/bin/bash
echo "$*" >>/tmp/docker-log
case "$*" in
  *' info '*|*' compose version'|*' config -q'|*' ps --all'|*' up -d --wait --wait-timeout 900') ;;
  *) exit 2;;
esac
STUB
chmod +x /usr/local/bin/{docker,ip,git}
# The separate test_offline.py exercises real Compose config with generated inputs.
echo 'import sys; assert sys.argv[1] == "check"' > "$app/scripts/production_compose.py"
cp /tmp/alma/replica.env.example "$etc/replica.env"
umask 077
if [[ $role == primary ]]; then
  mv "$etc/replica.env" "$etc/production.env"
  printf 'PRIMARY_SECRET_DIR=%s/primary\nALERT_TOKEN_FILE=%s/alert.token\n' "$etc" "$etc" >> "$etc/production.env"
  chmod 600 "$etc/production.env"
  for f in "$etc/alert.token" "$etc/primary/standby-ca.crt" "$app/storage/database-backup/"{.env,.env.receipts}; do echo synthetic > "$f"; done
  mkdir -p "$app/backups/health"
  echo synthetic > "$app/backups/health/health.json"
else
  chmod 600 "$etc/replica.env"
  openssl req -x509 -newkey rsa:2048 -nodes -days 5 -subj /CN=synthetic -addext subjectAltName=IP:192.168.20.3 \
    -keyout "$etc/replica/server.key" -out "$etc/replica/server.crt" 2>/dev/null
  cp "$etc/replica/server.crt" "$etc/replica/primary-ca.crt"
  openssl rand -hex 32 > "$etc/replica/replica.pass"
fi
find "$etc" "$app/storage" -type f -exec sha256sum {} + >/tmp/before
for iteration in 1 2; do
  bash install.sh "$role" --existing
  attendance-setup prepare
  attendance-setup check
done
sha256sum --check /tmp/before >/dev/null
! grep -q ' up ' /tmp/docker-log || exit 1
sha=$(printf '%040d' 1)
if attendance-setup up; then exit 1; fi
if attendance-setup initialize --revision "$sha"; then exit 1; fi
if [[ $role == primary ]]; then
  [[ $(stat -c '%u:%a' "$etc/alert.token") == 10001:600 ]]
  [[ $(stat -c '%u:%a' "$etc/production.env") == 0:600 ]]
  [[ $(stat -c '%u:%a' "$app/backups/health/health.json") == 10001:600 ]]
  if attendance-setup up --revision "$sha"; then exit 1; fi
else
  attendance-setup up --revision "$sha"
  grep -q ' up -d ' /tmp/docker-log
fi
echo "$role OK"
