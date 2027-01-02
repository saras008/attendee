#!/bin/sh
# Disposable HTTPS balancer + web probes. No host ports, app database, or .env.
set -eu
case "${1:-}" in
    "") burst= ;;
    --burst-1000) burst=$1 ;;
    *) echo "Usage: $0 [--burst-1000]" >&2; exit 2 ;;
esac
umask 077
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
name="lb-drill-$(openssl rand -hex 8)"
cleanup() {
    docker rm -fv "$name-lb" "$name-primary" "$name-secondary" "$name-client" >/dev/null 2>&1 || :
    docker network rm "$name" >/dev/null 2>&1 || :
    rm -rf "$tmp"
}
trap cleanup EXIT
openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj '/CN=dashboard.test' \
    -addext 'subjectAltName=DNS:dashboard.test' -keyout "$tmp/key" -out "$tmp/cert" 2>/dev/null
cat "$tmp/cert" "$tmp/key" > "$tmp/dashboard.pem"
chmod 644 "$tmp/dashboard.pem" "$tmp/cert"
mkdir "$tmp/web"
sed 's|@/lib/config|./config.ts|' frontend/src/app/api/health/lb/route.ts > "$tmp/web/route.ts"
cp frontend/src/lib/config.ts scripts/lb-drill/web.mjs "$tmp/web"
printf '{"type":"module"}\n' > "$tmp/web/package.json"
chmod 755 "$tmp/web"
chmod 644 "$tmp/web/"*
docker network create --internal "$name" >/dev/null
for role in primary secondary; do
    docker run --ulimit nofile=8192:8192 --name "$name-$role" --network "$name" --read-only --tmpfs /tmp \
        --user node --cap-drop ALL -e ROLE="$role" -e BACKEND_ORIGIN=http://127.0.0.1:8000 \
        -v "$tmp/web:/fixture:ro" -d node:22-alpine node --experimental-strip-types /fixture/web.mjs >/dev/null
done
address() {
    docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$name-$1"
}
docker run --ulimit nofile=8192:8192 --name "$name-lb" --network "$name" --network-alias dashboard.test \
    --read-only --cap-drop ALL -v "$tmp/dashboard.pem:/run/secrets/dashboard.pem:ro" \
    -v "$PWD/docker/haproxy/cluster.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" \
    -e PRIMARY_BIND_IP="$(address primary)" -e REPLICA_BIND_IP="$(address secondary)" \
    -e PUBLIC_HOST=dashboard.test -d haproxy:3.2-alpine >/dev/null
docker run --ulimit nofile=8192:8192 --name "$name-client" --network "$name" --read-only --cap-drop ALL --user node \
    -v "$tmp/cert:/cert:ro" -v "$PWD/scripts/lb-drill/client.mjs:/client.mjs:ro" \
    -d node:22-alpine sleep 300 >/dev/null
verdict=0
verify() {
    docker exec "$name-client" node /client.mjs "$1" "${2:-}" "${3:-}" || {
        if [ "$?" -eq 3 ] && [ -n "$burst" ]; then
            verdict=3
            return
        fi
        docker logs "$name-lb"
        docker logs "$name-primary"
        docker logs "$name-secondary"
        exit 1
    }
}
verify primary,secondary "$burst"
docker exec "$name-secondary" touch /tmp/degraded
verify primary "$burst"
docker exec "$name-primary" touch /tmp/degraded
verify 503
docker exec "$name-secondary" rm /tmp/degraded
verify secondary "$burst"
docker exec "$name-primary" rm /tmp/degraded
verify primary,secondary "$burst"
docker stop --time 1 "$name-primary" >/dev/null
verify secondary "$burst" hard-stop
echo "Load balancer routing drill passed"
if [ "$verdict" -ne 0 ]; then
    echo "Latency or uninterrupted failover target missed" >&2
    exit "$verdict"
fi
