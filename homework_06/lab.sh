#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if (( EUID != 0 )); then
    echo "Запускаем через sudo на ubuntu-angie." >&2
    exit 1
fi

state=/var/lib/otus-hw06
unit=otus-hw06-angie.service
ca_host=ca.angie.test
exec 9>/run/lock/otus-hw06.lock
flock -x 9

check_config() {
    angie -t -e stderr -c "$state/package/angie.conf"
    docker compose exec -T angie angie -t -e stderr -c /etc/otus-hw06/angie.conf </dev/null
}

wait_for_ca() {
    local directory address
    for ((attempt=0; attempt<40; attempt++)); do
        if address=$(dig +time=1 +tries=1 +short @172.30.60.53 "$ca_host" A 2>/dev/null) &&
            [[ "$address" == 172.30.60.10 ]] &&
            directory=$(curl --noproxy '*' -fsS --max-time 2 --cacert "$state/trust/root_ca.crt" \
            --resolve "$ca_host:9443:172.30.60.10" "https://$ca_host:9443/acme/http/directory" 2>/dev/null) &&
            python3 -c 'import json,sys; assert "newOrder" in json.load(sys.stdin)' <<<"$directory"; then
            return
        fi
        sleep 1
    done
    echo "DNS или каталог ACME не готов. Проверяем docker compose logs coredns step-ca." >&2
    return 1
}

case "${1:-}" in
    up)
        profile=${2:-normal}
        case "$profile" in short|normal) ;; *) echo "Профили: short, normal" >&2; exit 2 ;; esac
        feature_flags=$(angie -V 2>&1)
        if [[ "$feature_flags" != *--with-http_acme_module* || "$feature_flags" != *--with-http_v3_module* ]]; then
            echo "Пакетный Angie должен содержать модули HTTP ACME и HTTP/3." >&2
            exit 1
        fi
        docker compose config --quiet

        install -d -m 755 "$state" "$state/package" "$state/docker" "$state/trust" /var/log/otus-hw06
        install -d -m 700 "$state/package-acme" "$state/docker-acme" "$state/offline"
        install -d -o 1000 -g 1000 -m 700 "$state/ca" "$state/ca/secrets"
        if [[ ! -s "$state/ca/secrets/password" ]]; then
            if [[ -e "$state/ca/config/ca.json" || -e "$state/ca/secrets/intermediate_ca_key" ]]; then
                echo "Для существующего CA нужен исходный файл пароля." >&2
                exit 1
            fi
            (umask 077; openssl rand -hex 32 > "$state/ca/secrets/password")
            chown 1000:1000 "$state/ca/secrets/password"
        fi
        if [[ ! -s "$state/ca/config/ca.json" ]]; then
            docker compose run --rm -T --no-deps --entrypoint step step-ca ca init \
                --deployment-type standalone --name 'OTUS Angie HW06' --dns "$ca_host" \
                --address ':9443' --provisioner bootstrap --password-file /home/step/secrets/password </dev/null
        fi
        if [[ -f "$state/ca/secrets/root_ca_key" && ! -e "$state/offline/root_ca_key" ]]; then
            mv "$state/ca/secrets/root_ca_key" "$state/offline/root_ca_key"
            chown root:root "$state/offline/root_ca_key"
            chmod 600 "$state/offline/root_ca_key"
        fi
        install -m 644 "$state/ca/certs/root_ca.crt" "$state/trust/root_ca.crt"

        previous_profile=$(cat "$state/profile" 2>/dev/null || true)
        ca_before=$(sha256sum "$state/ca/config/ca.json")
        package_before=$(sha256sum "$state/package/angie.conf" 2>/dev/null || true)
        docker_before=$(sha256sum "$state/docker/angie.conf" 2>/dev/null || true)
        python3 configure.py "$profile"
        docker compose up -d coredns
        if [[ "$previous_profile" != "$profile" ||
            "$ca_before" != "$(sha256sum "$state/ca/config/ca.json")" ]]; then
            docker compose up -d --no-deps --force-recreate step-ca
        else
            docker compose up -d step-ca
        fi
        wait_for_ca
        install -m 644 package/"$unit" /etc/systemd/system/"$unit"
        angie -t -e stderr -c "$state/package/angie.conf"
        systemctl daemon-reload
        if systemctl is-active --quiet "$unit" &&
            [[ "$previous_profile" != "$profile" ||
                "$package_before" != "$(sha256sum "$state/package/angie.conf")" ]]; then
            systemctl reload "$unit"
        fi
        systemctl enable --now "$unit"
        container_before=$(docker compose ps -q angie)
        docker compose up -d angie
        docker compose exec -T angie angie -t -e stderr -c /etc/otus-hw06/angie.conf </dev/null
        if [[ -n "$container_before" && "$container_before" == "$(docker compose ps -q angie)" &&
            ( "$previous_profile" != "$profile" ||
                "$docker_before" != "$(sha256sum "$state/docker/angie.conf")" ) ]]; then
            docker compose exec -T angie angie -s reload -e stderr -c /etc/otus-hw06/angie.conf </dev/null
        fi
        printf '%s\n' "$profile" > "$state/profile"
        ;;
    check-config)
        check_config
        ;;
    restart)
        docker compose up -d --force-recreate coredns step-ca angie
        wait_for_ca
        systemctl restart "$unit"
        check_config
        ;;
    *)
        echo "Использование: sudo $0 up [normal|short] | check-config | restart" >&2
        exit 2
        ;;
esac
