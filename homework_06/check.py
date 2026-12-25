#!/usr/bin/env python3
import argparse
import asyncio
import json
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory

from certificates import ROOT, capture, endpoints, run
from configure import HOST


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def curl(address, root, hostname, port, path, https):
    scheme = "https" if https else "http"
    response = run(
        "curl", "--noproxy", "*", "--silent", "--show-error", "--max-time", "5",
        "--cacert", str(root), "--http2" if https else "--http1.1",
        "--resolve", f"{hostname}:{port}:{address}", "--dump-header", "-",
        f"{scheme}://{hostname}:{port}{path}",
    )
    fields, _, body = response.partition("\n\n")
    first, *header_lines = fields.splitlines()
    protocol, status, *_ = first.split()
    headers = {key.lower(): value.strip()
               for key, value in (line.split(":", 1) for line in header_lines)}
    return protocol, int(status), headers, body


def transport(address, port, hostname, root, version):
    context = ssl.create_default_context(cafile=str(root))
    context.minimum_version = context.maximum_version = version
    with socket.create_connection((address, port), timeout=5) as tcp:
        with context.wrap_socket(tcp, server_hostname=hostname) as tls:
            return {"protocol": tls.version(), "cipher": tls.cipher()[0]}


def session_resumption(address, port, hostname, root, version):
    request = f"GET / HTTP/1.1\r\nHost: {hostname}\r\nConnection: close\r\n\r\n"
    base = [
        "openssl", "s_client", "-connect", f"{address}:{port}", "-servername", hostname,
        "-verify_hostname", hostname, "-verify_return_error", "-CAfile", str(root),
        f"-{version}", "-ign_eof",
    ]
    with TemporaryDirectory() as temp:
        session = str(Path(temp) / "tls-session.pem")
        for flag, expected in (("-sess_out", "New,"), ("-sess_in", "Reused,")):
            attempt = subprocess.run(
                [*base, flag, session], input=request, text=True, capture_output=True,
                timeout=8, check=True,
            )
            require(any(line.startswith(expected) for line in attempt.stdout.splitlines()),
                    f"{hostname}: {version}, ожидалось {expected}")
    return "New → Reused"


async def quic_request(address, port, hostname, root):
    from aioquic.asyncio import QuicConnectionProtocol, connect
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.quic.configuration import QuicConfiguration

    class HttpClient(QuicConnectionProtocol):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.http = H3Connection(self._quic)
            self.response = asyncio.get_running_loop().create_future()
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
                if item.stream_ended and not self.response.done():
                    self.response.set_result((self.headers, bytes(self.body)))

        async def get(self):
            stream = self._quic.get_next_available_stream_id()
            self.http.send_headers(stream, [
                (b":method", b"GET"), (b":scheme", b"https"),
                (b":authority", f"{hostname}:{port}".encode()), (b":path", b"/"),
            ], end_stream=True)
            self.transmit()
            return await self.response

    config = QuicConfiguration(
        is_client=True, alpn_protocols=H3_ALPN, server_name=hostname,
        cafile=str(root), verify_mode=ssl.CERT_REQUIRED,
    )
    async with asyncio.timeout(8):
        async with connect(address, port, configuration=config, create_protocol=HttpClient) as client:
            headers, body = await client.get()
    return int(headers[b":status"]), headers[b"strict-transport-security"].decode(), body.decode().strip()


def verify(address, root, check_http3):
    result = capture(root, address)
    path = "/lab-check?source=https"
    for hostname, label, _, _, http_port, tls_port in endpoints():
        host_port = hostname if tls_port == 443 else f"{hostname}:{tls_port}"
        _, status, headers, _ = curl(address, root, hostname, http_port, path, https=False)
        expected = f"https://{host_port}{path}"
        require(status == 308 and headers["location"] == expected,
                f"{hostname}: HTTP {status}, Location {headers.get('location')}")
        protocol, status, headers, body = curl(address, root, hostname, tls_port, path, https=True)
        require(protocol == "HTTP/2" and status == 200 and body == f"Angie ACME {label}",
                f"{hostname}: {protocol} {status}, тело {body!r}")
        require(headers["strict-transport-security"] == "max-age=86400" and
                headers["alt-svc"] == f'h3=":{tls_port}"; ma=3600',
                f"{hostname}: заголовки HSTS или Alt-Svc")
        record = result["certificates"][hostname]
        record["http_redirect"] = {"status": 308, "location": expected}
        record["https"] = {"status": status, "protocol": protocol,
                           "hsts": headers["strict-transport-security"], "alt_svc": headers["alt-svc"]}
        record["tls"] = [transport(address, tls_port, hostname, root, version)
                         for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3)]
        if hostname in ("http-pkg.angie.test", "http-docker.angie.test"):
            record["resumption"] = {version: session_resumption(address, tls_port, hostname, root, version)
                                    for version in ("tls1_2", "tls1_3")}
            if check_http3:
                status, hsts, body = asyncio.run(quic_request(address, tls_port, hostname, root))
                require(status == 200 and hsts == "max-age=86400" and body == f"Angie ACME {label}",
                        f"{hostname}: HTTP/3 {status}, HSTS {hsts}, тело {body!r}")
                record["http3"] = {"status": status, "protocol": "HTTP/3", "hsts": hsts}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--address", default=HOST)
    parser.add_argument("--http3", action="store_true", help="проверить QUIC c python3-aioquic")
    args = parser.parse_args()
    print(json.dumps(verify(args.address, args.root, args.http3), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
