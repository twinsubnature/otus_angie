#!/usr/bin/env bash
# Run on ubuntu-angie from homework_05 with sudo available.
set -euo pipefail
cd "$(dirname "$0")"
host=${1:-192.168.50.20}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
for port in 8084 8085; do
    curl -fsS -H "Host: $host:$port" "http://127.0.0.1:$port/performance/" > "$tmp/before-$port"
done
sudo systemctl stop otus-hw05-angie otus-hw05-php
sudo docker compose down
for port in 8084 8085; do
    if curl -fsS --max-time 2 "http://127.0.0.1:$port/performance/" -o /dev/null 2>/dev/null; then
        echo "FAIL: $port still serves requests"; exit 1
    fi
    echo "PASS stopped port $port"
done
for port in 80 8080 8082; do
    curl -fsS -o /dev/null -w "PASS previous lab port $port: %{http_code}\n" "http://127.0.0.1:$port/"
done
sudo systemctl start otus-hw05-php otus-hw05-angie
sudo docker compose up -d --wait
for port in 8084 8085; do
    curl -fsS --retry 10 --retry-connrefused --retry-all-errors --retry-delay 1 \
        -H "Host: $host:$port" "http://127.0.0.1:$port/performance/" > "$tmp/after-$port"
    cmp "$tmp/before-$port" "$tmp/after-$port"
    echo "PASS restarted port $port: 200, identical WordPress HTML without bootstrap"
done
