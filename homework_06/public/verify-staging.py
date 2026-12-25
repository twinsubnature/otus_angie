#!/usr/bin/env python3
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
from ipaddress import IPv4Address
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import time


STATE = Path("/var/lib/otus-hw06-public")


def command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.PIPE).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--environment", choices=("staging", "production"), default="staging")
    parser.add_argument("--route", choices=("lan", "wan"), default="lan")
    args = parser.parse_args()
    environment = args.environment
    staging = environment == "staging"
    address = str(IPv4Address((STATE / "private/wan-ipv4").read_text().strip()))
    root = STATE / "trust/staging-root.pem"
    context = ssl.create_default_context(cafile=str(root) if staging else None)
    target, https_port, http_port = ("192.168.50.20", 18443, 18080) if args.route == "lan" else (address, 443, 80)
    deadline = time.monotonic() + args.timeout
    while True:
        try:
            with socket.create_connection((target, https_port), timeout=5) as tcp:
                with context.wrap_socket(tcp, server_hostname=address) as tls:
                    cert = tls.getpeercert()
                    der = tls.getpeercert(binary_form=True)
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise RuntimeError("Сертификат не получен или цепочка не проверена")
            time.sleep(3)
    assert cert["subjectAltName"] == (("IP Address", address),)
    issuer = dict(field for rdn in cert["issuer"] for field in rdn)
    assert ("(STAGING)" in issuer["commonName"]) == staging
    assert issuer["organizationName"] == "Let's Encrypt"
    start, end = [ssl.cert_time_to_seconds(cert[field]) for field in ("notBefore", "notAfter")]
    assert 160 * 3600 - 1 <= end - start <= 160 * 3600
    fp = hashlib.sha256(der).hexdigest()

    def safe_curl(tls_request, port, path):
        scheme = "https" if tls_request else "http"
        trust = ["--cacert", str(root)] if staging else []
        result = command("curl", "--noproxy", "*", "--silent", "--show-error", "--max-time", "10",
                         *trust, "--http2" if tls_request else "--http1.1",
                         "--connect-to", f"{address}:{port}:{target}:{port}",
                         "--write-out", "\n%{http_code} %{http_version}",
                         f"{scheme}://{address}:{port}{path}")
        return result.rsplit("\n", 1)

    body, protocol = safe_curl(True, https_port, "/")
    assert protocol == "200 2" and "OTUS Angie Homework 06 Public" in body
    body, protocol = safe_curl(False, http_port, "/.well-known/acme-challenge/otus-check")
    assert protocol == "200 1.1" and body == "OTUS-ACME-OK"

    from aioquic.asyncio import QuicConnectionProtocol, connect
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.quic.configuration import QuicConfiguration

    class Client(QuicConnectionProtocol):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.http = H3Connection(self._quic)
            self.done = asyncio.get_running_loop().create_future()
            self.headers = {}
            self.body = bytearray()

        def quic_event_received(self, event):
            for item in self.http.handle_event(event):
                if isinstance(item, HeadersReceived):
                    self.headers.update(item.headers)
                elif isinstance(item, DataReceived):
                    self.body.extend(item.data)
                else:
                    continue
                if item.stream_ended and not self.done.done():
                    self.done.set_result((self.headers, self.body))

    async def h3():
        config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN,
                                   server_name=address,
                                   cafile=str(root) if staging else ssl.get_default_verify_paths().cafile,
                                   verify_mode=ssl.CERT_REQUIRED)
        async with asyncio.timeout(12):
            async with connect(target, https_port, configuration=config, create_protocol=Client) as client:
                stream = client._quic.get_next_available_stream_id()
                client.http.send_headers(stream, [(b":method", b"GET"), (b":scheme", b"https"),
                    (b":authority", address.encode()), (b":path", b"/")], end_stream=True)
                client.transmit()
                headers, body = await client.done
                assert headers[b":status"] == b"200"
                assert b"OTUS Angie Homework 06 Public" in body
    asyncio.run(h3())
    config = (STATE / f"config/{environment}.conf").read_text()
    for setting in ("challenge=http", "profile=shortlived", "renew_before_expiry=2d",
                    f"acme_client_path /var/lib/angie/acme-{environment};",
                    "resolver conf=/etc/resolv.conf ipv6=off;"):
        assert setting in config
    assert "renew_on_load" not in config and "enabled=off" not in config
    log = command("docker", "compose", "-f", "compose.yaml", "-f", f"compose.{environment}.yaml",
                  "logs", "--no-log-prefix", "angie")
    assert ('certificate renewed, next renewal date:' in log or
            'valid certificate, renewal scheduled' in log)
    renewal_dates = re.findall(
        r"(?:next renewal date:|valid certificate, renewal scheduled) ([A-Z][a-z]{2} [A-Z][a-z]{2} +\d+ \d{2}:\d{2}:\d{2} \d{4})",
        log,
    )
    scheduled = [datetime.strptime(date, "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc).timestamp()
                 for date in renewal_dates]
    assert end - 2 * 86400 in scheduled
    summary = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "environment": f"Let's Encrypt {environment}",
        "transport_path": "LAN" if args.route == "lan" else "public IPv4 from ubuntu-angie, NAT loopback possible",
        "independent_external_network": False,
        "ip_san_matches_private_input": True,
        "issuer": issuer, "serial": cert["serialNumber"], "sha256": fp,
        "not_before": datetime.fromtimestamp(start, timezone.utc).isoformat(),
        "not_after": datetime.fromtimestamp(end, timezone.utc).isoformat(),
        "validity_hours": (end - start) / 3600,
        "validity_seconds": end - start,
        "renewal_scheduled_for": datetime.fromtimestamp(end - 2*86400, timezone.utc).isoformat(),
        "renew_before_expiry_seconds": 172800,
        "observed_scheduler_matches_calculation": True,
        "chain_verified_with_separate_test_root": staging,
        "chain_verified_with_system_ca": not staging,
        "https_serves_requested_environment": True, "http2": 200, "http3": 200,
        "scheduled_renewal_observed": False,
        "challenge": "http-01", "control_endpoint": "OTUS-ACME-OK",
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # URL и SAN могут содержать адрес, поэтому подробности остаются на стенде.
        print(f"Проверка ACME завершилась ошибкой типа {type(error).__name__}.", file=sys.stderr)
        sys.exit(1)
