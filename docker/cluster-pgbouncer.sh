#!/bin/sh
# Mounted only on the opt-in host-local pool. The client CA is the cluster CA.
set -eu
umask 077
dir=/run/pool
reject() { echo "PgBouncer cluster configuration rejected" >&2; exit 1; }
[ "${CLUSTER_CAPACITY_PROFILE:-}" = 32cpu128gb ] || reject
case "$1" in
  health)
    export PGPASSWORD="$ATTENDANCE_API_PASSWORD" PGCONNECT_TIMEOUT=4
    export PGSSLMODE=verify-full PGSSLROOTCERT="$dir/ca.crt"
    [ "$(psql -XAtw -h pgbouncer -p 6432 -U attendance_api -d attendance \
      -c "SELECT current_user = 'attendance_api' AND NOT pg_is_in_recovery()")" = t ]
    exit ;;
  start) ;;
  *) reject ;;
esac
case "$CLUSTER_NODE" in
  primary) host=postgres ;;
  secondary)
    case "$PRIMARY_BIND_IP" in *[!0-9.]*) reject ;; esac
    host=$PRIMARY_BIND_IP ;;
  *) reject ;;
esac
case "$ATTENDANCE_API_PASSWORD" in *[!A-Za-z0-9_-]*) reject ;; esac
[ "${#ATTENDANCE_API_PASSWORD}" -ge 32 ] && [ "${#ATTENDANCE_API_PASSWORD}" -le 128 ] || reject
printf %s "$DB_TLS_CA_B64" | base64 -d > "$dir/ca.crt"
printf %s "$PGBOUNCER_TLS_CERT_B64" | base64 -d > "$dir/client.crt"
printf %s "$PGBOUNCER_TLS_KEY_B64" | base64 -d > "$dir/client.key"
printf '"attendance_api" "%s"\n' "$ATTENDANCE_API_PASSWORD" > "$dir/users"
unset ATTENDANCE_API_PASSWORD PGBOUNCER_TLS_KEY_B64
cat >"$dir/pool.ini" <<CFG
[databases]
attendance = host=$host port=5432 dbname=attendance
[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 6432
unix_socket_dir =
auth_type = scram-sha-256
auth_file = $dir/users
client_tls_sslmode = require
client_tls_cert_file = $dir/client.crt
client_tls_key_file = $dir/client.key
client_tls_protocols = secure
server_tls_sslmode = verify-full
server_tls_ca_file = $dir/ca.crt
server_tls_protocols = secure
pool_mode = transaction
default_pool_size = 32
max_db_connections = 32
max_client_conn = 80
max_prepared_statements = 256
query_wait_timeout = 30
server_connect_timeout = 5
server_reset_query_always = 1
server_reset_query = RESET ROLE; RESET ALL; CLOSE ALL; UNLISTEN *; SELECT pg_advisory_unlock_all(); DISCARD TEMP
log_connections = 0
log_disconnections = 0
CFG
exec /usr/bin/pgbouncer "$dir/pool.ini"
