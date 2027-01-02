#!/bin/sh
set -eu
umask 077
dir=/run/redis-tls
marker=/data/.cluster-node
fail() { echo "Redis cluster: $1" >&2; exit 1; }

case "${CLUSTER_CAPACITY_PROFILE-standard}" in
    standard) memory=384mb ;;
    32cpu128gb) memory=6gb ;;
    *) fail 'invalid capacity profile' ;;
esac
case "${DASHBOARD_CACHE_TTL_SECONDS-0}" in
    0) dashboard_acl='' ;;
    [1-5]) dashboard_acl='(~dashboard:daily:v1:* +get +set)' ;;
    *) fail 'invalid dashboard cache TTL' ;;
esac

case "${CLUSTER_NODE:-}" in
    primary|secondary) ;;
    *) fail 'invalid CLUSTER_NODE' ;;
esac
[ "$PRIMARY_BIND_IP" != "$REPLICA_BIND_IP" ] || fail 'nodes must be distinct'
for host in "$PRIMARY_BIND_IP" "$REPLICA_BIND_IP"; do
    printf '%s' "$host" | awk -F. '
    NR != 1 || NF != 4 {exit 1}
    {for(i=1;i<=4;i++) if ($i !~ /^(0|[1-9][0-9]?[0-9]?)$/ || $i>255) exit 1}
    END {if (!($1==10 || ($1==172 && $2>=16 && $2<=31) || ($1==192 && $2==168))) exit 1}
    ' || fail 'private IPv4 required'
done
checkpoint=/data/.redis-checkpoint
check_fields() {
    for field do
        echo "$info" | grep -Fqx "$field" || fail 'unexpected Redis state'
    done
}
value() {
    echo "$info" | awk -F: -v key="$1" '$1 == key {print $2}'
}
lock_volume() {
    exec 9</data
    flock -n 9 || fail 'Redis volume is in use'
}
case "${1:-}" in
    health|checkpoint)
        info=$(REDISCLI_AUTH="$REDIS_REPL_PASSWORD" redis-cli --tls --cacert "$dir/ca" \
            --user sync --raw INFO replication persistence | tr -d '\r')
        check_fields loading:0 aof_enabled:1 aof_last_write_status:ok
        if [ "$CLUSTER_NODE" = primary ]; then
            [ "$1" = health ] || fail 'checkpoint requires secondary'
            check_fields role:master
            exit 0
        fi
        check_fields role:slave master_sync_in_progress:0 "master_host:$PRIMARY_BIND_IP"
        id=$(value master_replid)
        echo "$id" | grep -Eq '^[0-9a-f]{40}$' || fail 'missing replication ID'
        if [ "$1" = health ]; then
            check_fields master_link_status:up
            rm -f "$checkpoint"
            echo "$id" > "$dir/synced"
            exit 0
        fi
        # Only accept a replica observed in sync during this Redis process.
        check_fields master_link_status:down aof_rewrite_in_progress:0 aof_pending_bio_fsync:0 aof_last_bgrewrite_status:ok
        [ "$(cat "$dir/synced")" = "$id" ] || fail 'no prior healthy link for this replication ID'
        offset=$(value slave_repl_offset)
        echo "$offset" | grep -Eq '^[1-9][0-9]*$' || fail 'missing replication offset'
        echo "$PRIMARY_BIND_IP $REPLICA_BIND_IP $id $offset $(date +%s)" > "$checkpoint.tmp"
        mv "$checkpoint.tmp" "$checkpoint"
        printf 'REDIS_FAILOVER_ID=%s\nREDIS_FAILOVER_OFFSET=%s\n' "$id" "$offset"
        exit 0 ;;
    promote)
        [ "$CLUSTER_NODE" = secondary ] && [ "${FENCED_PRIMARY_IP:-}" = "$PRIMARY_BIND_IP" ] ||
            fail 'explicit external fencing confirmation required'
        [ "$(awk 'NR>2 {print $1}' /proc/net/dev)" = lo: ] || fail 'promotion requires --network none'
        lock_volume
        [ "$(cat "$marker")" = secondary ] || fail 'only a secondary volume can be promoted'
        read -r source target id offset timestamp < "$checkpoint" || fail 'missing checkpoint'
        [ "$source" = "$PRIMARY_BIND_IP" ] && [ "$target" = "$REPLICA_BIND_IP" ] &&
            [ "$id" = "${REDIS_FAILOVER_ID:?}" ] && [ "$offset" = "${REDIS_FAILOVER_OFFSET:?}" ] ||
            fail 'checkpoint mismatch'
        echo "$timestamp" | grep -Eq '^[0-9]{10}$' || fail 'invalid checkpoint time'
        age=$(( $(date +%s) - timestamp ))
        [ "$age" -ge 0 ] && [ "$age" -le 900 ] || fail 'expired checkpoint'
        manifest=/data/appendonlydir/appendonly.aof.manifest
        [ -s "$manifest" ] && redis-check-aof "$manifest" >/dev/null 2>&1 ||
            fail 'missing or invalid AOF'
        echo primary > "$marker.tmp"
        mv "$marker.tmp" "$marker"
        mv "$checkpoint" "$checkpoint.promoted"
        echo 'Redis secondary volume prepared for primary startup'
        exit 0 ;;
    start) lock_volume ;;
    *) fail 'expected start, health, checkpoint or promote' ;;
esac

for password in "${REDIS_PASSWORD:-}" "${REDIS_REPL_PASSWORD:-}"; do
    case "$password" in ''|*[!a-zA-Z0-9_-]*) fail 'invalid password format' ;; esac
    [ "${#password}" -ge 32 ] && [ "${#password}" -le 128 ] || fail 'invalid password length'
done
[ "$REDIS_PASSWORD" != "$REDIS_REPL_PASSWORD" ] || fail 'credentials must be distinct'
if [ -e "$marker" ]; then
    [ "$(cat "$marker")" = "$CLUSTER_NODE" ] || fail 'volume belongs to another role'
else
    [ -z "$(ls -A /data)" ] || fail 'unmarked data volume'
    echo "$CLUSTER_NODE" > "$marker"
fi

# Never reuse evidence from a previous startup.
rm -f "$dir/synced" "$checkpoint"
printf '%s' "${DB_TLS_CA_B64:?}" | base64 -d > "$dir/ca"
printf '%s' "${DB_TLS_CERT_B64:?}" | base64 -d > "$dir/cert"
printf '%s' "${DB_TLS_KEY_B64:?}" | base64 -d > "$dir/key"
cat > "$dir/acl" <<ACL
user default reset on >$REDIS_PASSWORD +ping +multi +exec +discard +client|setinfo (~attendance:maintenance:primary +get +set) (~feature_flags +hset +hgetall) (~ratelimit:* ~restore:* +incrby +expire) $dashboard_acl
user sync reset on >$REDIS_REPL_PASSWORD +ping +psync +replconf +info
ACL
cat > "$dir/redis.conf" <<CONFIG
port 0
tls-port 6379
tls-ca-cert-file $dir/ca
tls-cert-file $dir/cert
tls-key-file $dir/key
tls-protocols "TLSv1.2 TLSv1.3"
tls-auth-clients no
tls-replication yes
aclfile $dir/acl
dir /data
appendonly yes
appendfsync everysec
maxmemory $memory
maxmemory-policy noeviction
replica-read-only yes
replica-serve-stale-data no
CONFIG
if [ "$memory" = 6gb ]; then
    cat >> "$dir/redis.conf" <<CONFIG
maxclients 4096
repl-backlog-size 128mb
aof-rewrite-incremental-fsync yes
auto-aof-rewrite-min-size 256mb
CONFIG
fi
if [ "$CLUSTER_NODE" = secondary ]; then
    cat >> "$dir/redis.conf" <<CONFIG
masteruser sync
masterauth $REDIS_REPL_PASSWORD
replicaof $PRIMARY_BIND_IP 6379
CONFIG
fi
chown -R redis:redis "$dir"
unset REDIS_PASSWORD REDIS_REPL_PASSWORD DB_TLS_CA_B64 DB_TLS_CERT_B64 DB_TLS_KEY_B64
exec docker-entrypoint.sh redis-server "$dir/redis.conf"
