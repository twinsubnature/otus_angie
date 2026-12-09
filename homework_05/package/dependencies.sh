#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo'; exit 1; }
version=1.12.6-1~resolute
# The official Angie repository for Ubuntu 26.04 must already be configured.
apt-get update
apt-get install -y "angie=$version" "angie-module-brotli=$version" \
    "angie-module-zstd=$version" "angie-module-image-filter=$version" \
    php-fpm php-mysql php-curl php-mbstring php-xml php-zip mariadb-server \
    apache2-utils wrk python3 python3-pil curl openssl brotli zstd
