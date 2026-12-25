#!/usr/bin/env bash
set -euo pipefail

if (( $# != 1 )); then
    echo 'Укажите путь к открытому сертификату bootstrap.crt.' >&2
    exit 2
fi
root=$1
lan=192.168.50.20
http="http://$lan:18080"
https="https://$lan:18443"
marker=/.well-known/acme-challenge/otus-check
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

fetch() {
    curl --noproxy '*' -sS --max-time 5 --cacert "$root" \
        -o "$tmp/body" -D "$tmp/headers" -w '%{http_code} %{http_version}' "$@"
}

for url in "$http/" "$https/"; do
    if [[ "$url" == "$https/" ]]; then
        result=$(fetch --http2 "$url")
        expected='200 2'
        grep -qi '^alt-svc: h3=":18443";' "$tmp/headers"
    else
        result=$(fetch --http1.1 "$url")
        expected='200 1.1'
    fi
    [[ "$result" == "$expected" ]]
    grep -Fq 'OTUS Angie Homework 06 Public' "$tmp/body"
    printf 'GET %s %s, страница совпала\n' "$url" "$result"
done

result=$(fetch --http2 --header "Host: $lan" "$https/")
[[ "$result" == '200 2' ]]
grep -qi '^alt-svc: h3=":443";' "$tmp/headers"
printf 'HTTPS без порта в Host объявляет внешний QUIC-порт 443\n'

result=$(fetch --http1.1 "$http$marker")
[[ "$result" == '200 1.1' ]]
cmp -s "$tmp/body" <(printf '%s' 'OTUS-ACME-OK')
grep -qi '^content-type: text/plain' "$tmp/headers"
if grep -qi '^location:' "$tmp/headers"; then
    echo 'Контрольный endpoint вернул Location.' >&2
    exit 1
fi
printf 'GET %s HTTP 200, text/plain, тело OTUS-ACME-OK, без Location\n' "$http$marker"

for path in /api/ /status/ /stub_status /metrics /health /acme/http/directory /root_ca.crt /.well-known/acme-challenge/unknown; do
    for base in "$http" "$https"; do
        result=$(fetch "$base$path")
        [[ "$result" == '404 '* ]]
    done
    printf '%s HTTP 404 и HTTPS 404\n' "$path"
done

openssl x509 -in "$root" -noout -subject -issuer -dates -ext subjectAltName -sha256 -fingerprint
quic=$(timeout 7 openssl s_client -quic -alpn h3 -no-interactive -brief \
    -connect "$lan:18443" -verify_ip "$lan" -verify_return_error -CAfile "$root" </dev/null 2>&1)
grep -q 'Protocol version: QUICv1' <<< "$quic"
grep -q 'Verification: OK' <<< "$quic"
printf 'UDP %s:18443, ' "$lan"
grep -E 'Protocol version:|Verification:' <<< "$quic" | paste -sd ','
