#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source versions.env
mkdir -p runtime
if [[ ! -f runtime/wordpress.tar.gz ]]; then
    curl -fL --retry 3 "https://wordpress.org/wordpress-${WP_VERSION}.tar.gz" -o runtime/wordpress.tar.gz
fi
printf '%s  %s\n' "$WP_SHA256" runtime/wordpress.tar.gz | sha256sum -c -
if [[ ! -d runtime/wordpress ]]; then tar -xzf runtime/wordpress.tar.gz -C runtime; fi
mkdir -p runtime/wordpress/wp-content/{themes/hw05,mu-plugins} runtime/wordpress/assets
cp theme/* runtime/wordpress/wp-content/themes/hw05/
cp mu-plugins/* runtime/wordpress/wp-content/mu-plugins/
cp assets/* runtime/wordpress/assets/
cp wp-config.php runtime/wordpress/wp-config.php
if [[ ! -f .env ]]; then
    umask 077
    {
        echo 'WP_DB_NAME=hw05'
        echo 'WP_DB_USER=hw05'
        echo "WP_DB_PASSWORD=$(openssl rand -hex 24)"
        echo "WP_SALT=$(openssl rand -hex 48)"
        echo "WP_ADMIN_PASSWORD=$(openssl rand -hex 24)"
        echo "MARIADB_ROOT_PASSWORD=$(openssl rand -hex 24)"
        echo 'LAB_HOST=192.168.50.20'
    } > .env
fi
