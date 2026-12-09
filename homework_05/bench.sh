#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
variant=${1:?package or docker}
host=${2:-192.168.50.20}
case $variant in
    package) optimized=8080; baseline=18084 ;;
    docker) optimized=8081; baseline=18085 ;;
    *) exit 2 ;;
esac
mkdir -p results
# Sequential runs, identical n/c/keepalive/encoding/Host; prime both code paths.
for port in "$baseline" "$optimized"; do
    for _ in {1..20}; do curl -fsS -H "Host: $host:$optimized" "http://127.0.0.1:$port/performance/" -o /dev/null; done
done
for round in 1 2 3; do
    # Alternate order to reduce systematic warm-up/order bias.
    if [[ $round == 2 ]]; then ports=("$optimized" "$baseline"); else ports=("$baseline" "$optimized"); fi
    for port in "${ports[@]}"; do
        label=before
        [[ $port == "$optimized" ]] && label=after
        ab -t 10 -n 1000000 -c 10 -k -H "Host: $host:$optimized" -H 'Accept-Encoding: identity' \
            "http://127.0.0.1:$port/performance/" > "results/${variant}-${label}-${round}.txt" 2>&1
        printf '%s %s run %s: ' "$variant" "$label" "$round"
        awk '/Requests per second:|Failed requests:|Non-2xx responses:/ {print}' "results/${variant}-${label}-${round}.txt"
    done
done
