#!/bin/sh
# Entrypoint and explicit administrative actions for the two production DB hosts.
set -eu
umask 077
reject() { echo "Receipt database precondition failed: $1" >&2; exit 1; }
private_ip() {
  printf '%s\n' "$1" | awk -F. '
    NR!=1 || NF!=4 {exit 1}
    {for(i=1;i<=4;i++) if ($i !~ /^(0|[1-9][0-9]?[0-9]?)$/ || $i>255) exit 1
     if (!($1==10 || ($1==172 && $2>=16 && $2<=31) || ($1==192 && $2==168))) exit 1}'
}
private_ip "$PRIMARY_BIND_IP" && private_ip "$REPLICA_BIND_IP" || reject "private endpoints"
[ "$PRIMARY_BIND_IP" != "$REPLICA_BIND_IP" ] || reject "different hosts"
case "$RECEIPT_STANDBY" in
  ''|*[!a-z0-9_]*|pg_*) reject slot ;;
esac
[ "${#RECEIPT_STANDBY}" -le 63 ] || reject slot

case "$1" in
  promotion-status|promote)
    [ "$PGDATA" = /var/lib/postgresql/data/replica ] &&
      [ -f "$PGDATA/standby.signal" ] &&
      [ ! -e "$PGDATA/../.promoted" ] || reject "expected cluster standby"
    # The operator must fence the former writer independently. A failed network
    # probe alone can never distinguish a partition from a stopped primary.
    status=$(gosu postgres psql -X -w -At -U attendance -d attendance -v ON_ERROR_STOP=1 <<'SQL'
SELECT system_identifier || ' ' || timeline_id || ' ' || pg_last_wal_replay_lsn()
FROM pg_control_system(), pg_control_checkpoint()
WHERE pg_is_in_recovery() AND pg_get_wal_replay_pause_state() = 'not paused'
AND pg_last_wal_receive_lsn() <= pg_last_wal_replay_lsn();
SQL
    )
    [ -n "$status" ] || reject "standby must replay all received WAL"
    if [ "$1" = promotion-status ]; then
      printf '%s\n' "$status"
      exit
    fi
    [ "$#" = 5 ] && [ "$2" = "FENCED-$PRIMARY_BIND_IP" ] &&
      [ "$3 $4 $5" = "$status" ] || reject "fencing acknowledgement or snapshot mismatch"
    result=0
    pg_isready -q -h "$PRIMARY_BIND_IP" -p 5432 -t 3 -U attendance_replica -d attendance || result=$?
    [ "$result" = 2 ] || reject "old primary still responds"
    promoted=$(gosu postgres psql -X -w -At -U attendance -d attendance -v ON_ERROR_STOP=1 \
      -v expected="$5" <<'SQL'
SELECT CASE WHEN pg_is_in_recovery() AND pg_get_wal_replay_pause_state() = 'not paused'
  AND pg_last_wal_receive_lsn() <= pg_last_wal_replay_lsn()
  AND pg_last_wal_replay_lsn() = :'expected'::pg_lsn
  AND NOT EXISTS (SELECT FROM pg_stat_wal_receiver)
  THEN pg_promote(true, 60) ELSE false END;
SQL
    )
    [ "$promoted" = t ] && [ ! -e "$PGDATA/standby.signal" ] ||
      reject "promotion not confirmed, inspect the standby before retrying"
    # Outside PGDATA, so next generation base backups do not inherit this proof.
    printf '%s %s\n' "$REPLICA_BIND_IP" "$3" > "$PGDATA/../.promoted.tmp"
    mv "$PGDATA/../.promoted.tmp" "$PGDATA/../.promoted"
    echo promoted
    exit
    ;;
  slot)
    [ "$(id -un)" = postgres ] || reject "run slot command as postgres"
    exec psql -X -w -U attendance -d attendance -v ON_ERROR_STOP=1 -v slot="$RECEIPT_STANDBY" <<'SQL'
SELECT pg_create_physical_replication_slot(:'slot', true)
WHERE NOT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = :'slot');
SELECT 1 / count(*) FROM pg_replication_slots
WHERE slot_name = :'slot' AND slot_type='physical' AND NOT temporary AND wal_status IS DISTINCT FROM 'lost';
SQL
    ;;
  healthy)
    value=$(gosu postgres psql -X -w -At -U attendance -d attendance -v ON_ERROR_STOP=1 -v slot="$RECEIPT_STANDBY" <<'SQL'
SELECT pg_is_in_recovery() AND NOT pg_is_wal_replay_paused()
AND EXISTS (SELECT FROM pg_stat_wal_receiver WHERE status='streaming'
            AND slot_name=:'slot' AND latest_end_lsn IS NOT NULL);
SQL
    )
    [ "$value" = t ]
    exit
    ;;
  primary|replica) ;;
  *) reject operation ;;
esac

dir=/run/receipt
input=/run/input
if [ "${CLUSTER_DB:-}" = 1 ]; then input=$dir/input; fi
install -d -m 0700 -o postgres -g postgres "$dir"
for name in server.key server.crt; do
  install -m 0600 -o postgres -g postgres "$input/$name" "$dir/$name"
done
echo 'receipt_local postgres attendance' > "$dir/ident"
echo 'local all attendance peer map=receipt_local' > "$dir/hba"
if [ "$1" = primary ]; then
  subnet=${ATTENDANCE_DB_CIDR%/24}
  private_ip "$subnet" && [ "$ATTENDANCE_DB_CIDR" = "$subnet/24" ] &&
    [ "${subnet##*.}" = 0 ] || reject "private Docker /24 required"
  [ "${PRIMARY_BIND_IP%.*}" != "${subnet%.*}" ] &&
    [ "${REPLICA_BIND_IP%.*}" != "${subnet%.*}" ] || reject "overlapping network"
  cat >> "$dir/hba" <<RULES
hostssl replication attendance_replica $REPLICA_BIND_IP/32 scram-sha-256
host all attendance_replica all reject
host all all $ATTENDANCE_DB_CIDR scram-sha-256
RULES
  if [ "${CLUSTER_DB:-}" = 1 ]; then
    echo "hostssl attendance attendance_api $REPLICA_BIND_IP/32 scram-sha-256" >> "$dir/hba"
  fi
else
  echo "hostssl attendance attendance_backup $PRIMARY_BIND_IP/32 scram-sha-256" >> "$dir/hba"
fi
chown postgres:postgres "$dir/hba" "$dir/ident"
mode=$1
set -- postgres -c "hba_file=$dir/hba" -c "ident_file=$dir/ident" -c ssl=on \
  -c "ssl_cert_file=$dir/server.crt" -c "ssl_key_file=$dir/server.key" \
  -c ssl_min_protocol_version=TLSv1.2 -c password_encryption=scram-sha-256 \
  -c 'listen_addresses=*' -c port=5432
if [ "${CLUSTER_DB:-}" = 1 ]; then
  # Match the writer and standby, including the standby's in-place promotion.
  # work_mem is per operation, not a per-connection memory ceiling.
  case "${CLUSTER_CAPACITY_PROFILE-standard}" in
    standard) ;;
    32cpu128gb)
      set -- "$@" -c max_connections=160 -c shared_buffers=16GB \
        -c effective_cache_size=28GB -c work_mem=4MB -c hash_mem_multiplier=1.5 \
        -c maintenance_work_mem=256MB -c autovacuum_work_mem=128MB \
        -c max_parallel_workers=4 -c max_parallel_workers_per_gather=1 \
        -c max_parallel_maintenance_workers=2 -c effective_io_concurrency=128 \
        -c random_page_cost=1.25 -c min_wal_size=2GB -c max_wal_size=8GB
      ;;
    *) reject "unknown cluster capacity profile" ;;
  esac
fi
if [ "$mode" = primary ]; then
  [ ! -e "$PGDATA/standby.signal" ] || reject "primary volume is standby"
  exec docker-entrypoint.sh "$@" -c wal_level=replica -c max_slot_wal_keep_size=4GB
fi
install -d -m 0755 -o postgres -g postgres /run/postgresql
install -m 0600 -o postgres -g postgres "$input/primary-ca.crt" "$dir/primary-ca.crt"
awk 'NR!=1 || length($0)<32 || $0 !~ /^[A-Za-z0-9_-]+$/ {exit 1}
     END {if (NR!=1) exit 1}' "$input/replica.pass" || reject "invalid credential file"
printf '%s:5432:replication:attendance_replica:' "$PRIMARY_BIND_IP" > "$dir/pgpass"
cat "$input/replica.pass" >> "$dir/pgpass"
printf '\n' >> "$dir/pgpass"
chown postgres:postgres "$dir/pgpass"
conn="host=$PRIMARY_BIND_IP port=5432 user=attendance_replica application_name=$RECEIPT_STANDBY"
conn="$conn passfile=$dir/pgpass sslmode=verify-full sslrootcert=$dir/primary-ca.crt connect_timeout=8"
if [ ! -d "$PGDATA" ]; then
  [ ! -e "$PGDATA.creating" ] || reject "inspect interrupted replica copy"
  # Both hosts can start together. Do not create partial state before slot provisioning.
  if [ "${CLUSTER_DB:-}" = 1 ]; then
    until gosu postgres psql -X -w -At "$conn dbname=replication replication=true" \
        -c "READ_REPLICATION_SLOT \"$RECEIPT_STANDBY\"" | grep -q '^physical|'; do
      echo "Waiting for primary TLS and physical slot" >&2
      sleep 5
    done
  fi
  install -d -m 0700 -o postgres -g postgres "$PGDATA.creating"
  checkpoint=spread
  # Disposable drills should not wait for the normal production checkpoint interval.
  if [ "${CLUSTER_TEST_FAST_CHECKPOINT:-}" = 1 ]; then checkpoint=fast; fi
  gosu postgres pg_basebackup -w -D "$PGDATA.creating" -d "$conn" -c "$checkpoint" \
    -X stream -S "$RECEIPT_STANDBY" --no-clean
  gosu postgres touch "$PGDATA.creating/standby.signal"
  mv "$PGDATA.creating" "$PGDATA"
fi
[ -f "$PGDATA/standby.signal" ] && [ "$(cat "$PGDATA/PG_VERSION")" = 16 ] || reject "unsafe standby volume"
exec gosu postgres "$@" -D "$PGDATA" -c hot_standby=on -c "primary_conninfo=$conn" \
  -c "primary_slot_name=$RECEIPT_STANDBY" -c archive_mode=off
