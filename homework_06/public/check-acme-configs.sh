#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
image=$(docker compose config --images)
for mode in staging production; do
    printf '%s\n' "$mode (192.0.2.10, network=none)"
    python3 render.py "$mode" --offline | docker run --rm -i --pull=never --network=none \
        --entrypoint /bin/sh "$image" -ec '
            cat > /tmp/angie.conf
            test -s /etc/ssl/certs/ca-certificates.crt
            mkdir -p /var/lib/angie/acme-staging /var/lib/angie/acme-production
            angie -t -e stderr -c /tmp/angie.conf
        '
done
