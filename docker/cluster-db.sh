#!/bin/sh
# Wave 5. Keep decoded material in the private /run/receipt tmpfs.
set -eu
umask 077
reject() { echo "Cluster DB precondition failed: $1" >&2; exit 1; }
root=/var/lib/postgresql/data
case "$1" in
  primary)
    address=$PRIMARY_BIND_IP
    case "$PGDATA" in
      "$root")
        [ ! -e "$root/replica" ] && [ ! -e "$root/replica.creating" ] &&
          [ ! -e "$root/.promoted" ] || reject "do not initialize over a replica"
        ;;
      "$root/replica")
        [ -f "$root/.promoted" ] && [ ! -e "$root/PG_VERSION" ] &&
          [ ! -e "$PGDATA/standby.signal" ] && [ ! -e "$PGDATA/recovery.signal" ] &&
          [ "$(cat "$PGDATA/PG_VERSION")" = 16 ] || reject "expected a promoted volume"
        identity=$(LC_ALL=C gosu postgres pg_controldata "$PGDATA" |
          awk '/^Database system identifier:/ {print $NF}')
        [ -n "$identity" ] && [ "$(cat "$root/.promoted")" = "$address $identity" ] ||
          reject "promoted database identity mismatch"
        ;;
      *) reject "unexpected primary path" ;;
    esac
    ;;
  replica)
    address=$REPLICA_BIND_IP
    [ "$PGDATA" = /var/lib/postgresql/data/replica ] || reject "unexpected standby path"
    [ ! -e "$root/PG_VERSION" ] && [ ! -e "$root/.promoted" ] ||
      reject "volume belongs to primary"
    ;;
  *) reject operation ;;
esac
input=/run/receipt/input
install -d -m 0700 "$input"
decode() {
  printf '%s' "$1" | base64 -d > "$input/$2" || reject "$2"
  [ -s "$input/$2" ] || reject "$2"
}
decode "$DB_TLS_CERT_B64" server.crt
decode "$DB_TLS_KEY_B64" server.key
openssl x509 -in "$input/server.crt" -noout -checkend 0 >/dev/null &&
  openssl x509 -in "$input/server.crt" -noout -checkip "$address" |
  grep -q 'does match certificate' || reject "expired or mismatched certificate"
if [ "$1" = replica ]; then
  decode "$DB_TLS_CA_B64" primary-ca.crt
  printf '%s' "$ATTENDANCE_REPLICA_PASSWORD" > "$input/replica.pass"
fi
unset DB_TLS_CERT_B64 DB_TLS_KEY_B64 DB_TLS_CA_B64 ATTENDANCE_REPLICA_PASSWORD
export CLUSTER_DB=1
exec /bin/sh /opt/receipt.sh "$1"
