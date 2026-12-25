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
umask 077
install -d -m 700 "$state/private"
python3 render.py production --ip-file "$state/private/wan-ipv4" > "$state/private/production.new"
if ! docker compose exec -T angie /bin/sh -ec 'cat > /tmp/production-test.conf; angie -t -e stderr -c /tmp/production-test.conf' \
    < "$state/private/production.new" > "$state/private/production-config-test.log" 2>&1; then
    echo "Проверка конфигурации не прошла. Локальный журнал в private/production-config-test.log." >&2
    exit 1
fi
changed=false
if ! cmp -s "$state/private/production.new" "$state/config/production.conf"; then
    changed=true
    install -m 600 "$state/private/production.new" "$state/config/production.conf"
fi
before=$(docker compose ps -q angie)
docker compose -f compose.yaml -f compose.production.yaml up -d --wait --wait-timeout 45
if [[ "$changed" == true && -n "$before" && "$before" == "$(docker compose ps -q angie)" ]]; then
    docker compose exec -T angie angie -s reload -c /etc/otus-hw06-public/production.conf </dev/null > "$state/private/production-reload.log" 2>&1
fi
echo "Запущена конфигурация Production. Ожидаем сертификат."
