#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import time

from configure import HOST, ORIGINS, STATE


ROOT = STATE / "trust/root_ca.crt"
RUNTIME_ID = ("MainPID", "InvocationID")


def endpoints():
    for variant, origins in ORIGINS.items():
        http_port, tls_port = (80, 443) if variant == "package" else (8086, 8444)
        for label, name, method in origins:
            hostnames = (f"one{name[1:]}", f"two{name[1:]}") if name.startswith("*.") else (name,)
            for hostname in hostnames:
                yield hostname, label, name, method, http_port, tls_port


def capture(root, address):
    context = ssl.create_default_context(cafile=str(root))
    records = {}
    for hostname, label, name, method, _, tls_port in endpoints():
        with socket.create_connection((address, tls_port), timeout=3) as tcp:
            with context.wrap_socket(tcp, server_hostname=hostname) as tls:
                cert = tls.getpeercert()
        san_type = "IP Address" if name == HOST else "DNS"
        if cert["subjectAltName"] != ((san_type, name),):
            raise RuntimeError(f"{hostname}: неожиданный SAN {cert['subjectAltName']}")
        dates = [ssl.cert_time_to_seconds(cert[field]) for field in ("notBefore", "notAfter")]
        records[hostname] = {
            "client": label,
            "challenge": f"{method}-01",
            "tls_port": tls_port,
            "issuer": dict(item for rdn in cert["issuer"] for item in rdn),
            "san": f"{san_type}: {name}",
            "serial": cert["serialNumber"],
            "not_before_utc": datetime.fromtimestamp(dates[0], timezone.utc).isoformat(),
            "not_after_utc": datetime.fromtimestamp(dates[1], timezone.utc).isoformat(),
            "validity_seconds": dates[1] - dates[0],
        }
    if records["one.wildcard.angie.test"] != records["two.wildcard.angie.test"]:
        raise RuntimeError("Имена wildcard обслуживаются разными сертификатами")
    root_der = ssl.PEM_cert_to_DER_cert(root.read_text())
    return {"observed_at": datetime.now(timezone.utc).isoformat(),
            "root_sha256": hashlib.sha256(root_der).hexdigest(),
            "certificates": records}


def run(*command):
    return subprocess.check_output(command, text=True).strip()


def process_identity(pid):
    workers = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    return {p: Path(f"/proc/{p}/stat").read_text().rsplit(")", 1)[1].split()[19]
            for p in (pid, *workers)}


def runtime_identity():
    package_info = run("systemctl", "show", "otus-hw06-angie.service",
                       *(f"--property={name}" for name in RUNTIME_ID))
    package = dict(line.split("=", 1) for line in package_info.splitlines())
    package["processes"] = process_identity(package["MainPID"])
    containers = {}
    for service in ("angie", "step-ca", "coredns"):
        container = run("docker", "compose", "ps", "-q", service)
        details = json.loads(run("docker", "inspect", container))[0]
        state = details["State"]
        containers[service] = {"id": details["Id"], "started_at": state["StartedAt"], "pid": state["Pid"]}
        if service == "angie":
            containers[service]["processes"] = process_identity(str(state["Pid"]))
    return {"package": package, "containers": containers}


def wait_for_snapshot(root, address, deadline, min_validity):
    while True:
        try:
            result = capture(root, address)
            if all(cert["validity_seconds"] >= min_validity for cert in result["certificates"].values()):
                return result
            problem = f"срок действия меньше {min_validity} с"
        except OSError as error:
            problem = str(error)
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Сертификаты не готовы: {problem}")
        time.sleep(2)


def wait_for_renewal(root, address, deadline):
    before = wait_for_snapshot(root, address, deadline, 0)
    if any(not 540 <= item["validity_seconds"] <= 720 for item in before["certificates"].values()):
        raise RuntimeError("Для замера нужен профиль short с выпущенными короткими сертификатами")
    before["services"] = runtime_identity()
    while time.monotonic() < deadline:
        time.sleep(3)
        after = capture(root, address)
        after["services"] = runtime_identity()
        if before["services"] != after["services"]:
            raise RuntimeError("Во время замера изменились процессы стенда")
        previous = before["certificates"]
        if all(cert["serial"] != previous[host]["serial"]
               and cert["not_before_utc"] > previous[host]["not_before_utc"]
               and cert["not_after_utc"] > previous[host]["not_after_utc"]
               for host, cert in after["certificates"].items()):
            return {"before": before, "after": after}
    raise RuntimeError("Автоматическое продление всех сертификатов не успело завершиться")


def check_persistence(root, address, deadline):
    before = wait_for_snapshot(root, address, deadline, min_validity=23 * 3600)
    before["services"] = runtime_identity()
    subprocess.run(["bash", "lab.sh", "restart"], check=True, stdout=sys.stderr)
    after = wait_for_snapshot(root, address, deadline, min_validity=23 * 3600)
    after["services"] = runtime_identity()
    if (before["root_sha256"], before["certificates"]) != (after["root_sha256"], after["certificates"]):
        raise RuntimeError("После перезапуска изменились корень или сертификаты")
    if before["services"]["package"]["InvocationID"] == after["services"]["package"]["InvocationID"]:
        raise RuntimeError("Пакетный Angie не перезапустился")
    for service, old in before["services"]["containers"].items():
        if old["id"] == after["services"]["containers"][service]["id"]:
            raise RuntimeError(f"Контейнер {service} не был пересоздан")
    return {"before": before, "after": after}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("snapshot", "renew", "persistence"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--address", default=HOST)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--min-validity", type=int, default=0)
    parser.add_argument("--services", action="store_true", help="включить идентификаторы процессов")
    args = parser.parse_args()
    deadline = time.monotonic() + args.timeout
    if args.mode == "renew":
        result = wait_for_renewal(args.root, args.address, deadline)
    elif args.mode == "persistence":
        result = check_persistence(args.root, args.address, deadline)
    else:
        result = wait_for_snapshot(args.root, args.address, deadline, args.min_validity)
        if args.services:
            result["services"] = runtime_identity()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
