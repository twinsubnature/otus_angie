#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
if (( EUID != 0 )); then
    echo "Запускаем через sudo на ubuntu-angie." >&2
    exit 1
fi

state=/var/lib/otus-hw06-public
exec 9>/run/lock/otus-hw06-public.lock
flock -x 9

install -d -m 755 "$state" "$state/config" "$state/trust"
install -d -m 700 "$state/bootstrap" "$state/acme" "$state/acme/staging" "$state/acme/production"

tmp=$(mktemp -d "$state/prepare.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT

cert="$state/bootstrap/tls.crt"
key="$state/bootstrap/tls.key"
change=false
if [[ ! -s "$key" ]] || ! openssl x509 -in "$cert" -noout -checkend 86400 >/dev/null 2>&1 ||
    ! cmp -s <(openssl x509 -in "$cert" -noout -pubkey) <(openssl pkey -in "$key" -pubout); then
    (umask 077; openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -sha256 -days 7 -noenc -subj '/CN=OTUS Angie HW06 Public LAN' \
        -addext 'subjectAltName=IP:192.168.50.20' \
        -addext 'basicConstraints=critical,CA:FALSE' \
        -addext 'keyUsage=critical,digitalSignature' \
        -addext 'extendedKeyUsage=serverAuth' \
        -keyout "$tmp/tls.key" -out "$tmp/tls.crt")
    install -m 600 "$tmp/tls.key" "$key"
    install -m 644 "$tmp/tls.crt" "$cert"
    change=true
fi
install -m 644 "$cert" "$state/trust/bootstrap.crt"

python3 render.py bootstrap > "$tmp/bootstrap.conf"
if ! cmp -s "$tmp/bootstrap.conf" "$state/config/bootstrap.conf"; then
    install -m 644 "$tmp/bootstrap.conf" "$state/config/bootstrap.conf"
    change=true
fi

docker compose config --quiet
before=$(docker compose ps -q angie)
docker compose up -d --wait --wait-timeout 40
docker compose exec -T angie angie -t -e stderr -c /etc/otus-hw06-public/bootstrap.conf </dev/null
if [[ "$change" == true && -n "$before" && "$before" == "$(docker compose ps -q angie)" ]]; then
    docker compose exec -T angie angie -s reload -e stderr -c /etc/otus-hw06-public/bootstrap.conf </dev/null
fi
