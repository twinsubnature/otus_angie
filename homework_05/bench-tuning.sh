#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
variant=${1:?package or docker}
case $variant in package) port=19084; original=8080; baseline=18084 ;; docker) port=19085; original=8085; baseline=18085 ;; *) exit 2 ;; esac
mkdir -p runtime
running=0
cleanup() {
    if [[ $running == 1 ]]; then
        if [[ $variant == package ]]; then
            sudo angie -s quit -c "$PWD/runtime/tuning.conf"
        else
            sudo docker rm -f otus-hw05-tuning > /dev/null
        fi
        running=0
    fi
}
trap cleanup EXIT
for round in 1 2 3; do
    if [[ $round == 2 ]]; then profiles=(current initial); else profiles=(initial current); fi
    for profile in "${profiles[@]}"; do
        python3 render.py "$variant" runtime/tuning.conf --profile "$profile"
        python3 - "$port" "$original" "$baseline" <<'PYCONF'
from pathlib import Path
import sys
port, original, baseline = sys.argv[1:]
p=Path('runtime/tuning.conf')
s=p.read_text().replace(f'listen {original}', f'listen 127.0.0.1:{port}')
s=s.replace(f'listen 127.0.0.1:{baseline}', f'listen 127.0.0.1:{int(port)+10}')
s=s.replace(f'listen {baseline}', f'listen 127.0.0.1:{int(port)+10}')
if original == '8085':
    s=s.replace(f'listen 127.0.0.1:{port}', f'listen {port}')
s=s.replace('/run/otus-hw05-angie.pid', '/run/otus-hw05-tuning.pid')
p.write_text(s)
PYCONF
        if [[ $variant == package ]]; then
            sudo prlimit --nofile=16384:16384 -- angie -t -c "$PWD/runtime/tuning.conf"
            sudo prlimit --nofile=16384:16384 -- angie -c "$PWD/runtime/tuning.conf"
        else
            sudo docker run -d --name otus-hw05-tuning --network otus-angie-homework-05_default \
                --ulimit nofile=16384:16384 -p "127.0.0.1:$port:$port" \
                -v "$PWD/runtime/tuning.conf:/etc/angie/angie.conf:ro" otus-angie-homework-05-angie > /dev/null
        fi
        running=1
        curl -fsS --retry 10 --retry-connrefused --retry-all-errors --retry-delay 1 "http://127.0.0.1:$port/assets/style.v2.css" -o /dev/null
        wrk -t2 -c128 -d5s --latency -H 'Accept-Encoding: identity' \
            "http://127.0.0.1:$port/assets/style.v2.css" > "results/tuning-$variant-$profile-$round.txt"
        printf '%s %s run %s: ' "$variant" "$profile" "$round"
        awk '/Requests\/sec:/ {print}' "results/tuning-$variant-$profile-$round.txt"
        cleanup
    done
done
