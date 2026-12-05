#!/bin/sh
set -eu

if ! printf '%s\n' "$DEMO_GATEWAY_TOKEN" | grep -Eq '^[0-9a-f]{64}$'; then
    echo "DEMO_GATEWAY_TOKEN must be 32 random bytes encoded as lowercase hex" >&2
    exit 1
fi
case "$DEMO_HOST" in
    ""|*[!a-z0-9.:-]*|*:443)
        echo "DEMO_HOST must be an exact lowercase host and optional non-default port" >&2
        exit 1
        ;;
esac
for file in /run/demo/tls.crt /run/demo/tls.key /run/demo/htpasswd; do
    if [ ! -s "$file" ]; then
        echo "Missing required demo gateway file: $file" >&2
        exit 1
    fi
done
