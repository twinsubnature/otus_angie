#!/usr/bin/env python3
"""Validate saved ApacheBench reports and summarize all repetitions."""
from pathlib import Path
import json
import re
import statistics
root = Path(__file__).parent / 'results'
summary = {}
for variant in ['package', 'docker']:
    summary[variant] = {}
    for phase in ['before', 'after']:
        runs = []
        for n in range(1, 4):
            text = (root / f'{variant}-{phase}-{n}.txt').read_text()
            def field(pattern, convert=float):
                return convert(re.search(pattern, text, re.M).group(1))
            assert field(r'^Failed requests:\s+(\d+)', int) == 0
            assert not re.search(r'^Non-2xx responses:\s+[1-9]', text, re.M)
            seconds = field(r'^Time taken for tests:\s+([0-9.]+)')
            assert 10 <= seconds < 12
            assert field(r'^Document Length:\s+(\d+)', int) > 0
            runs.append({'rps': field(r'^Requests per second:\s+([0-9.]+)'),
                         'p95_ms': field(r'^\s*95%\s+(\d+)', int),
                         'completed': field(r'^Complete requests:\s+(\d+)', int), 'seconds': seconds})
        summary[variant][phase] = {'runs': runs, 'median_rps': statistics.median(r['rps'] for r in runs),
                                   'median_p95_ms': statistics.median(r['p95_ms'] for r in runs)}
    summary[variant]['rps_ratio'] = summary[variant]['after']['median_rps'] / summary[variant]['before']['median_rps']
(root / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print(json.dumps(summary, indent=2))
