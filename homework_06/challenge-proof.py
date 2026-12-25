#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import re
import shlex

from certificates import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path, help="результат certificates.py snapshot или renew")
    args = parser.parse_args()
    observed = json.loads(args.snapshot.read_text())
    snapshots = [observed["before"], observed["after"]] if "before" in observed else [observed]
    served = {int(cert["serial"], 16): cert
              for snapshot in snapshots for cert in snapshot["certificates"].values()}
    issued = {}
    for line in run("docker", "compose", "logs", "--no-log-prefix", "step-ca").splitlines():
        if " certificate=" not in line:
            continue
        record = dict(field.split("=", 1) for field in shlex.split(line) if "=" in field)
        serial = int(record["serial"])
        if serial not in served:
            continue
        if f"{record['provisioner']}-01" != served[serial]["challenge"] or record["status"] != "200":
            raise RuntimeError(f"step-ca: не совпал способ выдачи для serial {serial}")
        issued[serial] = {"client": served[serial]["client"], "served_san": served[serial]["san"],
                          **{k: record[k] for k in ("time", "provisioner", "issuer", "serial", "status")}}
    if issued.keys() != served.keys():
        raise RuntimeError("В журналах текущего step-ca найдены не все предъявленные сертификаты")

    queries = []
    logs = run("docker", "compose", "logs", "--no-log-prefix", "coredns")
    for line in logs.splitlines():
        match = re.search(r'(172\.30\.60\.10):\d+ .*"TXT IN (\S+) (\S+) .*" (NOERROR) ', line)
        if match:
            client, name, transport, status = match.groups()
            queries.append({"client": client, "name": name, "transport": transport, "status": status})
    print(json.dumps({"step_ca_issuance": list(issued.values()), "dns01_queries": queries}, indent=2))


if __name__ == "__main__":
    main()
