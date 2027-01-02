#!/bin/sh
# Disposable synthetic pair on an internal network. No host ports, project or .env.
set -eu
umask 077
case "${1:-}" in
    '') CLUSTER_CAPACITY_PROFILE=standard; DASHBOARD_CACHE_TTL_SECONDS=0; expected=402653184 ;;
    --32cpu128gb) CLUSTER_CAPACITY_PROFILE=32cpu128gb; DASHBOARD_CACHE_TTL_SECONDS=2; expected=6442450944 ;;
    *) exit 2 ;;
esac
export CLUSTER_CAPACITY_PROFILE DASHBOARD_CACHE_TTL_SECONDS
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
name="redis-drill-$(openssl rand -hex 6)"
cleanup() {
    docker rm -fv "$name-rebuilt" "$name-promoted" >/dev/null 2>&1 || :
    docker rm -fv "$name-primary" "$name-secondary" >/dev/null 2>&1 || :
    docker network rm "$name" >/dev/null 2>&1 || :
    rm -rf "$tmp"
}
trap cleanup EXIT
docker network create --internal "$name" >/dev/null
openssl req -x509 -nodes -newkey rsa:2048 -keyout "$tmp/key" -out "$tmp/cert" \
    -days 1 -subj '/CN=redis' -addext 'subjectAltName=DNS:redis' 2>/dev/null
DB_TLS_KEY_B64=$(openssl base64 -A -in "$tmp/key")
DB_TLS_CERT_B64=$(openssl base64 -A -in "$tmp/cert")
DB_TLS_CA_B64=$DB_TLS_CERT_B64
REDIS_PASSWORD=$(openssl rand -hex 24)
REDIS_REPL_PASSWORD=$(openssl rand -hex 24)
export DB_TLS_KEY_B64 DB_TLS_CERT_B64 DB_TLS_CA_B64 REDIS_PASSWORD REDIS_REPL_PASSWORD
for node in primary secondary; do
    container="$name-$node"
    docker run -d --read-only --tmpfs /run/redis-tls:mode=0700 --network "$name" \
        --name "$container" -e CLUSTER_NODE="$node" -e PRIMARY_BIND_IP="${primary:-10.22.33.44}" \
        -e REPLICA_BIND_IP=10.22.33.45 -e REDIS_PASSWORD -e REDIS_REPL_PASSWORD \
        -e CLUSTER_CAPACITY_PROFILE -e DASHBOARD_CACHE_TTL_SECONDS -e DB_TLS_CA_B64 -e DB_TLS_CERT_B64 -e DB_TLS_KEY_B64 \
        -v "$PWD/docker/cluster-redis.sh:/opt/cluster-redis.sh:ro" --entrypoint sh \
        redis:7.4-alpine /opt/cluster-redis.sh start >/dev/null
    i=0
    until docker exec "$container" sh /opt/cluster-redis.sh health 2>/dev/null; do
        i=$((i+1))
        [ "$i" -lt 20 ] || { docker logs "$container"; exit 1; }
        sleep 1
    done
    primary=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$name-primary")
done
client() {
    target=$1
    shift
    docker exec "$name-$target" sh -c 'REDISCLI_AUTH=$REDIS_PASSWORD redis-cli --tls --cacert /run/redis-tls/ca --raw "$@"' sh "$@"
}
capacity() {
    docker exec "$name-$1" sh -c 'REDISCLI_AUTH=$REDIS_REPL_PASSWORD redis-cli --user sync --tls --cacert /run/redis-tls/ca --raw INFO memory' |
        tr -d '\r' | grep -qx "maxmemory:$expected"
}
capacity primary
capacity secondary
client primary SET dashboard:daily:v2:invalid forbidden | grep -q NOPERM
client primary DEL dashboard:daily:v1:sample | grep -q NOPERM
if [ "$DASHBOARD_CACHE_TTL_SECONDS" -gt 0 ]; then
    client primary SET dashboard:daily:v1:sample aggregate NX PX 5000 | grep -qx OK
    client primary GET dashboard:daily:v1:sample | grep -qx aggregate
else
    client primary SET dashboard:daily:v1:sample forbidden | grep -q NOPERM
fi
client primary SET attendance:maintenance:primary replicated | grep -qx OK
client primary SET arbitrary blocked | grep -q NOPERM
client primary HSET feature_flags test true | grep -qx 1
client primary HGETALL feature_flags | grep -qx true
result=$(printf 'MULTI\nINCRBY ratelimit:test 1\nEXPIRE ratelimit:test 30 NX\nEXEC\n' | docker exec -i "$name-primary" sh -c 'REDISCLI_AUTH=$REDIS_PASSWORD redis-cli --tls --cacert /run/redis-tls/ca --raw')
[ "$result" = "$(printf 'OK\nQUEUED\nQUEUED\n1\n1')" ]
client primary CONFIG GET maxmemory | grep -q NOPERM
client secondary SET attendance:maintenance:primary blocked | grep -q READONLY
client secondary GET attendance:maintenance:primary | grep -qx replicated
docker exec "$name-primary" redis-cli --tls --cacert /run/redis-tls/ca PING | grep -q NOAUTH
checkpoint() {
    docker exec "$name-secondary" sh /opt/cluster-redis.sh checkpoint
}
if checkpoint 2>/dev/null; then exit 1; fi
docker stop "$name-primary" >/dev/null
if docker exec "$name-secondary" sh /opt/cluster-redis.sh health 2>/dev/null; then exit 1; fi
i=0
until checkpoint > "$tmp/proof"; do
    i=$((i+1))
    [ "$i" -lt 10 ] || exit 1
    sleep 1
done
REDIS_FAILOVER_ID=$(sed -n 's/^REDIS_FAILOVER_ID=//p' "$tmp/proof")
REDIS_FAILOVER_OFFSET=$(sed -n 's/^REDIS_FAILOVER_OFFSET=//p' "$tmp/proof")
[ "${#REDIS_FAILOVER_ID}" = 40 ] && [ "$REDIS_FAILOVER_OFFSET" -gt 0 ] || exit 1
export REDIS_FAILOVER_ID REDIS_FAILOVER_OFFSET
prepare() {
    docker run --rm --network "$1" --read-only --volumes-from "$name-secondary" \
        -e CLUSTER_NODE=secondary -e PRIMARY_BIND_IP="$primary" -e REPLICA_BIND_IP=10.22.33.45 \
        -e FENCED_PRIMARY_IP="$2" -e REDIS_FAILOVER_ID -e REDIS_FAILOVER_OFFSET="$3" \
        --entrypoint sh redis:7.4-alpine /opt/cluster-redis.sh promote
}
reject() {
    if prepare "$2" "$3" "$4" > "$tmp/error" 2>&1; then exit 1; fi
    grep -q "$1" "$tmp/error" || { cat "$tmp/error"; exit 1; }
}
reject 'volume is in use' none "$primary" "$REDIS_FAILOVER_OFFSET"
# Fence both old processes. Promote only the stopped replica volume.
docker stop "$name-secondary" >/dev/null
promote() {
    docker run "$@" --read-only --tmpfs /run/redis-tls:mode=0700 --network "$name" \
        --volumes-from "$name-secondary" -e CLUSTER_NODE=primary -e PRIMARY_BIND_IP=10.22.33.45 \
        -e REPLICA_BIND_IP=10.22.33.44 -e REDIS_PASSWORD -e REDIS_REPL_PASSWORD \
        -e CLUSTER_CAPACITY_PROFILE -e DASHBOARD_CACHE_TTL_SECONDS -e DB_TLS_CA_B64 -e DB_TLS_CERT_B64 -e DB_TLS_KEY_B64 --entrypoint sh \
        redis:7.4-alpine /opt/cluster-redis.sh start
}
if promote --rm > "$tmp/rejected" 2>&1; then exit 1; fi
grep -q 'volume belongs to another role' "$tmp/rejected"
reject 'confirmation required' none '' "$REDIS_FAILOVER_OFFSET"
reject 'network none' "$name" "$primary" "$REDIS_FAILOVER_OFFSET"
reject 'checkpoint mismatch' none "$primary" 0
# Perturb only this drill's disposable, stopped volume.
offline() {
    docker run --rm --network none --read-only --volumes-from "$name-secondary" \
        --entrypoint sh redis:7.4-alpine -ec "$1"
}
offline 'cp .redis-checkpoint previous && sed -i "s/ [0-9]*$/ 1000000000/" .redis-checkpoint'
reject 'expired checkpoint' none "$primary" "$REDIS_FAILOVER_OFFSET"
offline 'mv previous .redis-checkpoint && mv appendonlydir detached'
reject 'missing or invalid AOF' none "$primary" "$REDIS_FAILOVER_OFFSET"
offline 'mv detached appendonlydir'
prepare none "$primary" "$REDIS_FAILOVER_OFFSET"
reject 'only a secondary' none "$primary" "$REDIS_FAILOVER_OFFSET"
promote -d --name "$name-promoted" >/dev/null
i=0
until docker exec "$name-promoted" sh /opt/cluster-redis.sh health 2>/dev/null; do
    i=$((i+1))
    [ "$i" -lt 10 ] || exit 1
    sleep 1
done
capacity promoted
client promoted GET attendance:maintenance:primary | grep -qx replicated
client promoted SET attendance:maintenance:primary promoted | grep -qx OK
# Rebuild on a fresh anonymous volume. Retain the old primary offline until cleanup.
new_primary=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$name-promoted")
docker run -d --read-only --tmpfs /run/redis-tls:mode=0700 --network "$name" \
    --name "$name-rebuilt" -e CLUSTER_NODE=secondary -e PRIMARY_BIND_IP="$new_primary" \
    -e REPLICA_BIND_IP=10.22.33.44 -e REDIS_PASSWORD -e REDIS_REPL_PASSWORD \
    -e CLUSTER_CAPACITY_PROFILE -e DASHBOARD_CACHE_TTL_SECONDS -e DB_TLS_CA_B64 -e DB_TLS_CERT_B64 -e DB_TLS_KEY_B64 \
    -v "$PWD/docker/cluster-redis.sh:/opt/cluster-redis.sh:ro" --entrypoint sh \
    redis:7.4-alpine /opt/cluster-redis.sh start >/dev/null
i=0
until docker exec "$name-rebuilt" sh /opt/cluster-redis.sh health 2>/dev/null; do
    i=$((i+1))
    [ "$i" -lt 20 ] || exit 1
    sleep 1
done
capacity rebuilt
client rebuilt HGETALL feature_flags | grep -qx true
client rebuilt GET attendance:maintenance:primary | grep -qx promoted
client rebuilt SET attendance:maintenance:primary blocked | grep -q READONLY
echo 'Redis pair, offline promotion and rebuild checks passed'
