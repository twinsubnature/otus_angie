#!/usr/bin/env python3
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import resource
import subprocess
import sys

def command(*args):
    return subprocess.check_output(args, text=True).strip()

def workers(master):
    lines = command('ps', '--ppid', str(master), '-o', 'pid=,args=').splitlines()
    ids = [int(line.split()[0]) for line in lines if 'worker process' in line]
    limits = {}
    for pid in ids:
        text = command('sudo', '-n', 'cat', f'/proc/{pid}/limits')
        line = next(line for line in text.splitlines() if line.startswith('Max open files'))
        soft, hard = [int(value) for value in line.split()[3:5]]
        assert soft == 16384 and hard >= soft, line
        limits[str(pid)] = {'soft': soft, 'hard': hard}
    assert len(ids) == len(os.sched_getaffinity(0)), ids
    return limits

variant = sys.argv[1]
port = {'package': 8084, 'docker': 8085}[variant]
if variant == 'package':
    master = int(command('systemctl', 'show', '-p', 'MainPID', '--value', 'otus-hw05-angie'))
    assert command('systemctl', 'show', '-p', 'LimitNOFILE', '--value', 'otus-hw05-angie') == '16384'
else:
    info = json.loads(command('sudo', '-n', 'docker', 'inspect', 'otus-angie-homework-05-angie-1'))[0]
    master = info['State']['Pid']
    nofile = next(item for item in info['HostConfig']['Ulimits'] if item['Name'] == 'nofile')
    assert nofile['Soft'] == nofile['Hard'] == 16384
report = {'variant': variant, 'workers': workers(master),
          'fs_file_max': int(Path('/proc/sys/fs/file-max').read_text()),
          'fs_nr_open': int(Path('/proc/sys/fs/nr_open').read_text()),
          'somaxconn': int(Path('/proc/sys/net/core/somaxconn').read_text())}
assert report['fs_nr_open'] >= 16384 and report['somaxconn'] >= 1024
soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
resource.setrlimit(resource.RLIMIT_NOFILE, (min(4096, hard), hard))
connections = []

def open_connection(_):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
    c.request('GET', '/assets/style.v2.css', headers={'Accept-Encoding': 'identity', 'Connection': 'keep-alive'})
    r = c.getresponse()
    assert r.status == 200 and not r.will_close
    assert len(r.read()) == 1417
    return c, c.sock.getsockname()

try:
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        connections = list(pool.map(open_connection, range(1200)))
    for c, address in connections:
        c.request('GET', '/assets/style.v2.css', headers={'Accept-Encoding': 'identity'})
        r = c.getresponse()
        assert r.status == 200 and not r.will_close and len(r.read()) == 1417
        assert c.sock.getsockname() == address
    report['simultaneous_keepalive_connections'] = len(connections)
    report['same_connection_reused'] = True
finally:
    for c, _ in connections:
        c.close()
Path(f'results/resources-{variant}.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
print('ALL RESOURCE CHECKS PASSED')
