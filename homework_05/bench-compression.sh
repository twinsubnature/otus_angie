#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
variant=${1:?package or docker}
host=${2:-192.168.50.20}
case $variant in package) port=8084 ;; docker) port=8085 ;; *) exit 2 ;; esac
# One warmed HTML cache entry, same body/concurrency/duration; only encoding varies.
curl -fsS -H "Host: $host:$port" "http://127.0.0.1:$port/performance/" -o /dev/null
for round in 1 2 3; do
    case $round in
        1) encodings=(identity gzip br zstd) ;;
        2) encodings=(zstd br gzip identity) ;;
        3) encodings=(br identity zstd gzip) ;;
    esac
    for encoding in "${encodings[@]}"; do
        # Verify all worker-visible data are stable; never unlink an active cache file.
        sudo python3 warm-cache.py "$variant" "$encoding" --host "$host" \
            --output "results/compression-$variant-$encoding-$round.preflight.json"
        wrk -t2 -c16 -d5s --latency -H "Host: $host:$port" -H "Accept-Encoding: $encoding" \
            "http://127.0.0.1:$port/performance/" > "results/compression-$variant-$encoding-$round.txt"
        printf '%s %s run %s: ' "$variant" "$encoding" "$round"
        awk '/Requests\/sec:/ {print}' "results/compression-$variant-$encoding-$round.txt"
    done
done
