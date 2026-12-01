#!/usr/bin/env bash
set -euo pipefail

base=${1:?Укажите URL Angie}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

request() {
    local path=$1 expected_status=$2 expected_source=$3 status
    status=$(curl -sS --max-time 10 -D "$tmp/headers" -o "$tmp/body" \
        -w '%{http_code}' "$base$path")
    [[ $status == "$expected_status" ]]
    tr -d '\r' < "$tmp/headers" | grep -Fxi "X-Served-By: $expected_source"
    printf '%s -> %s\n' "$path" "$status"
}

request /health 200 python-sqlite
grep -qx 'ok' "$tmp/body"
request / 200 python-sqlite
grep -Fq 'href="/posts/angie"' "$tmp/body"
request /posts/angie 200 python-sqlite
grep -Fq 'Эта публикация загружена из SQLite.' "$tmp/body"
request /posts/absent 404 python-sqlite
request /static/style.css 200 angie-static
grep -qi '^Content-Type: text/css' "$tmp/headers"
cmp "$tmp/body" ./static/style.css
request /static/absent.css 404 angie-static
