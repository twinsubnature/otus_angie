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
python3 render.py staging --ip-file "$state/private/wan-ipv4" > "$state/private/staging.new"
if ! docker compose exec -T angie /bin/sh -ec 'cat > /tmp/staging-test.conf; angie -t -e stderr -c /tmp/staging-test.conf' \
    < "$state/private/staging.new" > "$state/private/staging-config-test.log" 2>&1; then
    echo "Проверка конфигурации не прошла. Локальный журнал в private/staging-config-test.log." >&2
    exit 1
fi
changed=false
if ! cmp -s "$state/private/staging.new" "$state/config/staging.conf"; then
    changed=true
    install -m 600 "$state/private/staging.new" "$state/config/staging.conf"
fi
before=$(docker compose ps -q angie)
docker compose -f compose.yaml -f compose.staging.yaml up -d --wait --wait-timeout 45
if [[ "$changed" == true && -n "$before" && "$before" == "$(docker compose ps -q angie)" ]]; then
    docker compose exec -T angie angie -s reload -c /etc/otus-hw06-public/staging.conf </dev/null > "$state/private/staging-reload.log" 2>&1
fi
echo "Запущена конфигурация Staging. Ожидаем сертификат."
