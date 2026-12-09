#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
variant=${1:?package or docker}
host=${2:-192.168.50.20}
case $variant in package) port=8080 ;; docker) port=8081 ;; *) exit 2 ;; esac
mkdir -p runtime results
sudo python3 warm-cache.py "$variant" identity --host "$host" --output "runtime/cache-warm-$variant.json"
# One server, same URI/content and config. A harmless cookie changes only cache eligibility.
curl -fsS -H "Host: $host:$port" -H 'Accept-Encoding: identity' -H 'Cookie: hw05_cache_probe=1' \
    "http://127.0.0.1:$port/performance/" > "runtime/cache-before-$variant.html"
curl -fsS -H "Host: $host:$port" -H 'Accept-Encoding: identity' \
    "http://127.0.0.1:$port/performance/" > "runtime/cache-after-$variant.html"
cmp "runtime/cache-before-$variant.html" "runtime/cache-after-$variant.html"
for round in 1 2 3; do
    if [[ $round == 2 ]]; then phases=(after before); else phases=(before after); fi
    for phase in "${phases[@]}"; do
        if [[ $phase == after ]]; then
            sudo python3 warm-cache.py "$variant" identity --host "$host" \
                --output "results/cache-$variant-$phase-$round.preflight.json"
        fi
        headers=()
        [[ $phase == before ]] && headers=(-H 'Cookie: hw05_cache_probe=1')
        wrk -t2 -c16 -d5s --latency -H "Host: $host:$port" -H 'Accept-Encoding: identity' "${headers[@]}" \
            "http://127.0.0.1:$port/performance/" > "results/cache-$variant-$phase-$round.txt"
        printf '%s cache %s run %s: ' "$variant" "$phase" "$round"
        awk '/Requests\/sec:/ {print}' "results/cache-$variant-$phase-$round.txt"
    done
done
