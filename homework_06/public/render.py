#!/usr/bin/env python3
import argparse
from ipaddress import IPv4Address
from pathlib import Path


LAN = "192.168.50.20"
ACME = {
    "staging": ("le_staging", "https://acme-staging-v02.api.letsencrypt.org/directory"),
    "production": ("le_production", "https://acme-v02.api.letsencrypt.org/directory"),
}
SITE = """        location = / {
            default_type text/html;
            root /srv/otus-hw06-public;
            try_files /index.html =404;
        }

        location / {
            return 404;
        }"""


def render(mode, address):
    acme = ""
    authorize = ""
    cert = "/etc/otus-hw06-public-tls/tls.crt"
    key = "/etc/otus-hw06-public-tls/tls.key"
    if mode in ACME:
        client, directory = ACME[mode]
        acme = f"""
    resolver conf=/etc/resolv.conf ipv6=off;
    client {{
        location @acme {{
            resolver conf=/etc/resolv.conf ipv6=off;
            proxy_connect_timeout 10s;
            proxy_ssl_trusted_certificate /etc/ssl/certs/ca-certificates.crt;
            proxy_ssl_verify on;
            proxy_ssl_verify_depth 3;
        }}
    }}
    acme_client_path /var/lib/angie/acme-{mode};
    acme_http_port 80;
    acme_client {client} {directory}
        challenge=http profile=shortlived renew_before_expiry=2d;
"""
        authorize = f"\n        acme {client};"
        cert = f"$acme_cert_{client}"
        key = f"$acme_cert_key_{client}"

    return f"""user angie;
worker_processes 2;
pid /run/angie.pid;
error_log stderr notice;
events {{ worker_connections 512; }}

http {{
    server_tokens off;
    log_format public '$request_method $server_protocol $status';
    access_log /dev/stdout public;

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:TLS:10m;
    ssl_session_timeout 10m;
    http2 on;
    http3 on;

    map $http_host $h3_port {{
        "~:18443$" 18443;
        default 443;
    }}
{acme}
    server {{
        listen 80 default_server;
        server_name {address};{authorize}

        location = /.well-known/acme-challenge/otus-check {{
            default_type text/plain;
            return 200 "OTUS-ACME-OK";
        }}

{SITE}
    }}

    server {{
        listen 443 ssl default_server;
        listen 443 quic reuseport default_server;
        server_name {address};

        ssl_certificate {cert};
        ssl_certificate_key {key};
        add_header Alt-Svc 'h3=":$h3_port"; ma=300' always;

{SITE}
    }}
}}
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("bootstrap", *ACME))
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--ip-file", type=Path, help="локальный файл с одним публичным IPv4")
    inputs.add_argument("--offline", action="store_true", help="использовать 192.0.2.10 для проверки синтаксиса")
    args = parser.parse_args()
    if args.mode == "bootstrap":
        if args.ip_file or args.offline:
            parser.error("bootstrap использует LAN-адрес")
        address = LAN
    elif args.offline:
        address = "192.0.2.10"
    elif args.ip_file:
        try:
            address = IPv4Address(args.ip_file.read_text().strip())
            if not address.is_global or address.is_multicast:
                raise ValueError
        except (OSError, ValueError):
            parser.error("нужен читаемый файл с одним публичным IPv4")
    else:
        parser.error("укажите --offline или --ip-file")
    print(render(args.mode, address), end="")


if __name__ == "__main__":
    main()
