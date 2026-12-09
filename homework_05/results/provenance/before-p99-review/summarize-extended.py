#!/usr/bin/env python3
"""Validate complete wrk repetitions, retain raw measurements, compute medians."""
import json
from pathlib import Path
import re
import statistics
root = Path(__file__).parent / 'results'
summary = {}

def read_run(path):
    text = path.read_text()
    assert 'Non-2xx or 3xx responses:' not in text, path
    if 'Socket errors:' in text:
        line = next(line for line in text.splitlines() if 'Socket errors:' in line)
        assert all(int(x) == 0 for x in re.findall(r'\b\d+\b', line)), (path, line)
    rps = float(re.search(r'Requests/sec:\s+([0-9.]+)', text).group(1))
    p99 = re.search(r'99%\s+([0-9.]+)([a-z]+)', text)
    ms = float(p99.group(1)) * {'us': .001, 'ms': 1, 's': 1000}[p99.group(2)]
    count, duration = re.search(r'(\d+) requests in ([0-9.]+)s', text).groups()
    assert 5 <= float(duration) < 7, (path, duration)
    return {'file': path.name, 'rps': rps, 'p99_ms': ms, 'completed': int(count), 'seconds': float(duration)}

for group, phases in [('cache', ['before', 'after']),
                      ('compression', ['identity', 'gzip', 'br', 'zstd']),
                      ('tuning', ['initial', 'current'])]:
    summary[group] = {}
    for variant in ['package', 'docker']:
        summary[group][variant] = {}
        for phase in phases:
            runs = [read_run(root / f'{group}-{variant}-{phase}-{n}.txt') for n in range(1, 4)]
            summary[group][variant][phase] = {'median_rps': statistics.median(x['rps'] for x in runs),
                                             'median_p99_ms': statistics.median(x['p99_ms'] for x in runs), 'runs': runs}
(root / 'extended-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
for group, variants in summary.items():
    for variant, phases in variants.items():
        print(group, variant, ', '.join(f'{phase}={data["median_rps"]:.2f} RPS, p99={data["median_p99_ms"]:.3f} ms' for phase, data in phases.items()))
print('All 48 wrk reports passed request/error/duration validation.')
