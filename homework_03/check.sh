#!/usr/bin/env bash
set -euo pipefail

base=${1:-http://127.0.0.1:8080}
root=${2:-/var/www/otus-static}
redirect_base=${3-$base}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

request() {
    local path=$1 expected=$2 status
    if ! status=$(curl -sS --max-time 10 -D "$tmp/headers" -o "$tmp/body" \
        -w '%{http_code}' "${@:3}" "$base$path"); then
        return 1
    fi
    printf '%s -> %s (ожидалось %s)\n' "$path" "$status" "$expected"
    [[ $status == "$expected" ]]
}

header() {
    local value
    value=$(awk -v name="$1:" 'tolower($1) == tolower(name) {
        sub(/^[^:]+:[[:space:]]*/, ""); sub(/\r$/, ""); print
    }' "$tmp/headers")
    printf '  %s: %s\n' "$1" "$value"
    [[ $value == "$2" ]]
}

file_matches() {
    cmp "$tmp/body" "$root/$1"
    printf '  Тело совпадает с %s\n' "$1"
}

resource() {
    request "/$1" 200
    header Content-Type "$2"
    file_matches "$1"
}

request / 200
file_matches index.html
resource assets/css/main.css text/css
header Cache-Control max-age=3600
resource assets/js/main.js application/javascript
resource assets/fonts/fontawesome-webfont.woff2 font/woff2
header Cache-Control max-age=86400
resource images/pic01.jpg image/jpeg
header Cache-Control 'public, max-age=300'
resource images/overlay.png image/png
request '/images/pic01.jpg?preview=1' 200
header Cache-Control no-store
file_matches images/pic01.jpg

for redirect in 'old-home 301' 'temporary-home 302'; do
    read -r route code <<< "$redirect"
    request "/$route?from=check&n=1" "$code"
    header Location "$redirect_base/?from=check&n=1"
    request "/$route?from=check&n=1" 200 -L --max-redirs 1
    file_matches index.html
done

request '/internal-home?from=check' 200
if grep -qi '^Location:' "$tmp/headers"; then
    echo 'Неожиданный Location у внутреннего перенаправления' >&2
    exit 1
fi
echo '  Location отсутствует'
file_matches index.html

request /error/ 200
header Cache-Control no-store
file_matches error/index.html
request /assets/ 404
request /assets/sass/main.scss 404
request /images/does-not-exist.JPG 404
request /does-not-exist.html 404
file_matches error/index.html
