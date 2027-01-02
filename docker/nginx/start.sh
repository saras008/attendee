#!/bin/sh
set -eu
. /etc/attendance/hosts.envsh
cert=/etc/letsencrypt/live/$APP_HOST/fullchain.pem
conf=/etc/nginx/conf.d/default.conf
envsubst '$APP_HOST' < /etc/attendance/production.template > /tmp/site.conf
# Serve only HTTP challenges until the first certificate has been issued.
if [ ! -s "$cert" ]; then
    sed '/^# TLS$/,$d' /tmp/site.conf > "$conf"
else
    cp /tmp/site.conf "$conf"
fi
(
    previous=""
    while sleep 30; do
        [ -s "$cert" ] || continue
        current=$(readlink -f "$cert")
        [ "$current" != "$previous" ] || continue
        cp /tmp/site.conf "$conf"
        if nginx -t && nginx -s reload; then previous=$current; fi
    done
) &
exec nginx -g 'daemon off;'
