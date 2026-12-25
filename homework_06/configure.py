#!/usr/bin/env python3
import argparse
import json
import os
from pathlib import Path
from textwrap import indent


STATE = Path("/var/lib/otus-hw06")
HOST = "192.168.50.20"
DNS = "172.30.60.53"
CA = "https://ca.angie.test:9443"
ORIGINS = {
    "package": (
        ("pkg_ip", HOST, "http"),
        ("pkg_http", "http-pkg.angie.test", "http"),
        ("pkg_dns", "dns-pkg.angie.test", "dns"),
        ("pkg_wildcard", "*.wildcard.angie.test", "dns"),
    ),
    "docker": (
        ("docker_http", "http-docker.angie.test", "http"),
        ("docker_dns", "dns-docker.angie.test", "dns"),
    ),
}


def write_config(path, content):
    if path.exists() and path.read_text() == content:
        return
    temp = path.with_suffix(".new")
    temp.write_text(content)
    if path.exists():
        stat = path.stat()
        os.chown(temp, stat.st_uid, stat.st_gid)
        temp.chmod(stat.st_mode & 0o777)
    temp.replace(path)


def configure_ca(duration):
    path = STATE / "ca/config/ca.json"
    config = json.loads(path.read_text())
    authority = config["authority"]
    authority["provisioners"] = [
        {
            "type": "ACME",
            "name": method,
            "challenges": [f"{method}-01"],
            "claims": {
                "minTLSCertDuration": "5m",
                "defaultTLSCertDuration": duration,
                "maxTLSCertDuration": duration,
            },
        }
        for method in ("http", "dns")
    ]
    authority["policy"] = {"x509": {
        "allow": {
            "dns": [name for origins in ORIGINS.values() for _, name, _ in origins if name != HOST],
            "ip": [HOST],
        },
        "allowWildcardNames": True,
    }}
    write_config(path, json.dumps(config, indent=2) + "\n")


def configure_angie(variant, renew_before):
    package = variant == "package"
    bind = f"{HOST}:" if package else ""
    dns_bind = "172.30.60.1:5353" if package else "5353"
    pid = "/run/otus-hw06-angie.pid" if package else "/run/angie.pid"
    storage = f"{STATE}/package-acme" if package else "/var/lib/angie/acme"
    root = f"{STATE}/trust/root_ca.crt" if package else "/etc/otus-hw06-trust/root_ca.crt"
    access_log = "/var/log/otus-hw06/access.log" if package else "/dev/stdout"
    tls_port = 443 if package else 8444
    redirect_port = "" if tls_port == 443 else f":{tls_port}"
    origins = ORIGINS[variant]
    names = " ".join(name for _, name, _ in origins)
    http = f"""
    resolver {DNS} ipv6=off;
    client {{
        location @acme {{
            proxy_ssl_trusted_certificate {root};
            proxy_ssl_verify on;
            proxy_ssl_verify_depth 2;
        }}
    }}

    acme_client_path {storage};
    acme_http_port {bind}80;
    acme_dns_port {dns_bind};

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-ECDSA-CHACHA20-POLY1305;
    ssl_session_cache shared:TLS:10m;
    ssl_session_timeout 10m;
    ssl_session_tickets on;
    http2 on;
    http3 on;

    server {{
        listen {bind}80 default_server;
        server_name _;
        return 404;
    }}

    server {{
        listen {bind}80;
        server_name {names};
        location / {{
            return 308 https://$host{redirect_port}$request_uri;
        }}
    }}
"""
    for index, (name, server_name, method) in enumerate(origins):
        default = " default_server" if index == 0 else ""
        reuseport = " reuseport" if index == 0 else ""
        http += f"""
    acme_client {name} {CA}/acme/{method}/directory
        challenge={method} renew_before_expiry={renew_before} retry_after_error=20s;

    server {{
        listen {bind}443 ssl{default};
        listen {bind}443 quic{reuseport}{default};
        server_name {server_name};

        acme {name};
        ssl_certificate $acme_cert_{name};
        ssl_certificate_key $acme_cert_key_{name};
        add_header Strict-Transport-Security "max-age=86400" always;
        add_header Alt-Svc 'h3=":{tls_port}"; ma=3600' always;

        location / {{
            default_type text/plain;
            return 200 "Angie ACME {name}\n";
        }}
    }}
"""
    access_format = "'$host $request_method $lab_path $status $server_protocol $ssl_protocol'"
    config = f"""user angie;
worker_processes 2;
error_log stderr info;
pid {pid};
events {{ worker_connections 512; }}
http {{
    map $uri $lab_path {{
        ~^/[.]well-known/acme-challenge/ /.well-known/acme-challenge/[token];
        default $uri;
    }}
    log_format lab {access_format};
    access_log {access_log} lab;

    client_body_temp_path {storage}/../client_body;
    proxy_temp_path {storage}/../proxy;
    fastcgi_temp_path {storage}/../fastcgi;
    uwsgi_temp_path {storage}/../uwsgi;
    scgi_temp_path {storage}/../scgi;
{http.rstrip()}
}}
"""
    write_config(STATE / variant / "angie.conf", config)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=("short", "normal"))
    args = parser.parse_args()
    duration, renew_before = ("10m", "7m") if args.profile == "short" else ("24h", "8h")
    configure_ca(duration)
    for variant in ORIGINS:
        configure_angie(variant, renew_before)


if __name__ == "__main__":
    main()
