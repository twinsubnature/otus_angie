#!/usr/bin/env python3
"""Repeat compression conditions with bounded /proc telemetry and access-log summaries.
Run on ubuntu-angie as root. No service/configuration changes, only lab cache refresh.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--label', default='original-conditions')
parser.add_argument('--variants', nargs='+', choices=['package', 'docker'], default=['package', 'docker'])
parser.add_argument('--modes', nargs='+', choices=['identity', 'gzip', 'br', 'zstd'], default=['identity', 'gzip', 'br', 'zstd'])
parser.add_argument('--repeats', type=int, default=3)
parser.add_argument('--duration', type=int, default=5)
parser.add_argument('--warm-probes', type=int, default=1)
parser.add_argument('--settle-ms', type=int, default=0)
parser.add_argument('--stable-warmup', action='store_true')
a = parser.parse_args()
assert os.geteuid() == 0, 'Use sudo python3 diagnose-p99.py'
out = ROOT / 'results/p99-review' / a.label
out.mkdir(parents=True, exist_ok=False)
HZ = os.sysconf('SC_CLK_TCK')

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def stamp():
    return datetime.now(timezone.utc).isoformat()

def proc_ticks(pid):
    try:
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        return int(fields[11]) + int(fields[12])
    except (OSError, IndexError):
        return 0

def cpu():
    return [int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]

def pressure():
    result = {}
    for kind in ['cpu', 'io', 'memory']:
        for line in Path(f'/proc/pressure/{kind}').read_text().splitlines():
            parts = line.split()
            result[kind + '_' + parts[0]] = int(next(x.split('=')[1] for x in parts if x.startswith('total=')))
    return result

def sample_raw(groups):
    realtime = time.time_ns()
    mono = time.monotonic_ns()
    vm = dict(line.split()[:2] for line in Path('/proc/vmstat').read_text().splitlines())
    return {'realtime_ns': realtime, 'monotonic_ns': mono,
            'clock_offset_ns': realtime - mono, 'cpu': cpu(), 'pressure': pressure(),
            'dirty_pages': int(vm['nr_dirty']), 'writeback_pages': int(vm['nr_writeback']),
            'process_ticks': {name: sum(proc_ticks(pid) for pid in pids) for name, pids in groups.items()}}

def request(port, encoding):
    begin = time.monotonic()
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
    c.request('GET', '/performance/', headers={'Host': f'192.168.50.20:{port}', 'Accept-Encoding': encoding})
    r = c.getresponse()
    r.read()
    info = {'status': r.status, 'cache': r.getheader('X-HW05-Cache'),
            'encoding': r.getheader('Content-Encoding'), 'origin': r.getheader('X-HW05-Origin')}
    c.close()
    info['elapsed_ms'] = (time.monotonic()-begin)*1000
    assert info['status'] == 200 and info['encoding'] == (None if encoding == 'identity' else encoding), info
    return info

def prepare(variant, port, encoding):
    if a.stable_warmup:
        import importlib.util
        spec=importlib.util.spec_from_file_location('warm_cache',ROOT/'warm-cache.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module.warm(variant,encoding)
    if variant == 'package':
        subprocess.run(['find', '/var/cache/otus-hw05', '-type', 'f', '-delete'], check=True)
    else:
        subprocess.run(['docker', 'compose', 'exec', '-T', 'angie', 'find', '/var/cache/otus-hw05', '-type', 'f', '-delete'], cwd=ROOT, check=True)
    probes = [request(port, encoding) for _ in range(a.warm_probes)]
    time.sleep(a.settle_ms/1000)
    return {'probes': probes, 'settle_ms': a.settle_ms}

def process_groups(variant, wrk_pid):
    master = int(cmd('systemctl', 'show', '-p', 'MainPID', '--value', 'otus-hw05-angie')) if variant == 'package' else int(cmd('docker', 'inspect', '--format', '{{.State.Pid}}', 'otus-angie-homework-05-angie-1'))
    rows = [line.split() for line in cmd('ps', '-eo', 'pid=,ppid=,comm=').splitlines()]
    return {'wrk': [wrk_pid], 'angie': [master] + [int(pid) for pid, ppid, name in rows if int(ppid) == master],
            'dockerd': [int(pid) for pid, ppid, name in rows if name == 'dockerd']}

def monitor(groups, stop, rows):
    previous = sample_raw(groups)
    while not stop.wait(.05):
        now = sample_raw(groups)
        seconds = (now['monotonic_ns'] - previous['monotonic_ns']) / 1e9
        d = [v - u for u, v in zip(previous['cpu'], now['cpu'])]
        total = sum(d) or 1
        row = {'utc': datetime.fromtimestamp(now['realtime_ns']/1e9, timezone.utc).isoformat(),
               'monotonic_ns': now['monotonic_ns'], 'sample_ms': seconds * 1000,
               'clock_offset_step_ms': (now['clock_offset_ns'] - previous['clock_offset_ns']) / 1e6,
               'cpu_busy_pct': 100 * (total-d[3]-d[4])/total, 'cpu_iowait_pct': 100*d[4]/total,
               'cpu_steal_pct': 100*d[7]/total, 'dirty_pages': now['dirty_pages'],
               'writeback_pages': now['writeback_pages'],
               'process_cpu_pct_one_core': {k: 100*(now['process_ticks'][k]-previous['process_ticks'][k])/HZ/seconds for k in groups},
               'pressure_delta_us': {k: now['pressure'][k]-previous['pressure'][k] for k in now['pressure']}}
        rows.append(row)
        previous = now

def quantile(hist, q):
    size = sum(hist.values())
    rank = max(1, math.ceil(size*q))
    seen = 0
    for value, count in sorted(hist.items()):
        seen += count
        if seen >= rank:
            return value
    return None

pattern = re.compile(r'port=(\d+) "GET /performance/ HTTP/1\.1" status=(\d+).*? rt=([\d.]+) cache=(\S+) urt=(\S+)')

def logs(path, offset, end, port, docker):
    histogram, caches, statuses, by_second = Counter(), Counter(), Counter(), {}
    examples, digest, parse_errors = [], hashlib.sha256(), 0
    with path.open('rb') as f:
        f.seek(offset)
        while f.tell() < end:
            raw = f.readline()
            if not raw:
                break
            digest.update(raw)
            if docker:
                try:
                    line = json.loads(raw)['log']
                except json.JSONDecodeError:
                    parse_errors += 1
                    continue
            else:
                line = raw.decode()
            match = pattern.search(line)
            if not match or int(match[1]) != port:
                continue
            milliseconds = round(float(match[3])*1000)
            histogram[milliseconds] += 1
            caches[match[4]] += 1
            statuses[match[2]] += 1
            sec = line.split()[0]
            bucket = by_second.setdefault(sec, {'requests': 0, 'max_rt_ms': 0, 'rt_over_100ms': 0})
            bucket['requests'] += 1
            bucket['max_rt_ms'] = max(bucket['max_rt_ms'], milliseconds)
            bucket['rt_over_100ms'] += milliseconds >= 100
            if milliseconds >= 100 and len(examples) < 40:
                examples.append(line.strip())
    return {'path': str(path), 'inode': path.stat().st_ino, 'offset_start': offset, 'offset_end': end,
            'slice_sha256': digest.hexdigest(), 'json_partial_lines': parse_errors,
            'requests': sum(histogram.values()), 'status_counts': dict(statuses), 'cache_counts': dict(caches),
            'rt_histogram_ms': dict(sorted(histogram.items())), 'rt_p99_ms': quantile(histogram, .99),
            'rt_max_ms': max(histogram) if histogram else None, 'rt_over_100ms': sum(n for t,n in histogram.items() if t >= 100),
            'per_second': by_second, 'slow_examples': examples}

manifest = {'started_utc': stamp(), 'parameters': {'threads': 2, 'connections': 16, 'duration_s': a.duration,
              'repeats': a.repeats, 'modes': a.modes, 'variants': a.variants,
              'cache': ('no deletion; file age<40s and 20 consecutive stable HIT' if a.stable_warmup else 'file deletion and one preflight; observed state retained'), 'legacy_warm_probes': a.warm_probes, 'settle_ms': a.settle_ms, 'stable_warmup':a.stable_warmup, 'telemetry_interval_s': .05},
            'wrk_version': cmd('dpkg-query', '-W', '-f=${Version}', 'wrk'), 'runs': []}
for variant in a.variants:
    port = {'package': 8080, 'docker': 8081}[variant]
    # Access logs contain the container listener, not its published host port.
    server_port = port if variant == 'package' else 8085
    access = Path('/var/log/otus-hw05/access.log') if variant == 'package' else Path(cmd('docker', 'inspect', '--format', '{{.LogPath}}', 'otus-angie-homework-05-angie-1'))
    error_path = Path('/var/log/otus-hw05/error.log') if variant == 'package' else access
    for repeat in range(1, a.repeats+1):
        order = {1:['identity','gzip','br','zstd'],2:['zstd','br','gzip','identity'],0:['br','identity','zstd','gzip']}[repeat%3]
        for mode in [x for x in order if x in a.modes]:
            name = f'{variant}-{mode}-{repeat}'
            warm = prepare(variant, port, mode)
            offset, error_offset = access.stat().st_size, error_path.stat().st_size
            args = ['wrk','-t2','-c16',f'-d{a.duration}s','--latency','-H',f'Host: 192.168.50.20:{port}',
                    '-H',f'Accept-Encoding: {mode}',f'http://127.0.0.1:{port}/performance/']
            rows, stop = [], threading.Event()
            start = stamp()
            start_mono = time.monotonic()
            with (out/f'{name}.wrk.txt').open('w') as f:
                proc = subprocess.Popen(args, stdout=f, stderr=subprocess.STDOUT)
                groups = process_groups(variant, proc.pid)
                thread = threading.Thread(target=monitor, args=(groups, stop, rows))
                thread.start()
                returncode = proc.wait()
                stop.set()
                thread.join()
            end = stamp()
            elapsed = time.monotonic()-start_mono
            time.sleep(.2)
            log_summary = logs(access, offset, access.stat().st_size, server_port, variant == 'docker')
            with error_path.open('rb') as f:
                f.seek(error_offset)
                error_lines=[]
                for raw in f:
                    if variant == 'docker':
                        try:
                            data=json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if data.get('stream') == 'stderr': error_lines.append(data['log'].rstrip())
                    else: error_lines.append(raw.decode().rstrip())
            after = request(port, mode)
            assert returncode == 0, returncode
            assert log_summary['requests'] > 0, log_summary
            assert set(log_summary['status_counts']) == {'200'}, log_summary
            (out/f'{name}.telemetry.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
            (out/f'{name}.access.json').write_text(json.dumps(log_summary, indent=2)+'\n')
            (out/f'{name}.errors.txt').write_text('\n'.join(error_lines)+ ('\n' if error_lines else ''))
            text = (out/f'{name}.wrk.txt').read_text()
            m = re.search(r'99%\s+([\d.]+)(us|ms|s)', text)
            p99 = float(m[1])*{'us':.001,'ms':1,'s':1000}[m[2]]
            run = {'name': name, 'variant': variant, 'mode': mode, 'repeat': repeat,
                   'public_port': port, 'server_port': server_port,
                   'command': args, 'start_utc': start, 'end_utc': end, 'elapsed_monotonic_s': elapsed,
                   'preflight': warm, 'after': after, 'process_groups': groups,
                   'origin_unchanged': after['origin'] == warm['probes'][-1]['origin'],
                   'wrk_p99_ms': p99, 'wrk_rps': float(re.search(r'Requests/sec:\s+([\d.]+)',text)[1]),
                   'server_p99_ms': log_summary['rt_p99_ms'], 'server_max_ms': log_summary['rt_max_ms'],
                   'server_rt_over_100ms': log_summary['rt_over_100ms'], 'error_log_lines': len(error_lines),
                   'cpu_busy_mean_pct': sum(x['cpu_busy_pct'] for x in rows)/len(rows),
                   'cpu_steal_max_pct': max(x['cpu_steal_pct'] for x in rows),
                   'cpu_iowait_max_pct': max(x['cpu_iowait_pct'] for x in rows),
                   'process_cpu_mean_pct_one_core': {k: sum(x['process_cpu_pct_one_core'][k] for x in rows)/len(rows) for k in groups},
                   'clock_step_max_abs_ms': max(abs(x['clock_offset_step_ms']) for x in rows),
                   'sample_gap_max_ms': max(x['sample_ms'] for x in rows)}
            manifest['runs'].append(run)
            (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
            print(name, f'wrk p99={p99:.3f}ms server p99={run["server_p99_ms"]}ms max={run["server_max_ms"]}ms CPU={run["cpu_busy_mean_pct"]:.1f}%', flush=True)
manifest['finished_utc'] = stamp()
(out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
