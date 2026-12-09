#!/usr/bin/env python3
"""Compare bodies and count distinct real WordPress executions."""
import http.client
import json
import sys
variant = sys.argv[1]
host = sys.argv[2] if len(sys.argv) > 2 else '192.168.50.20'
optimized, baseline = {'package': (8080, 18084), 'docker': (8081, 18085)}[variant]
report = {'variant': variant, 'requests_per_endpoint': 20}
bodies = []
for label, port in [('before', baseline), ('after', optimized)]:
    origins, statuses = set(), set()
    for _ in range(20):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        c.request('GET', '/performance/', headers={'Host': f'{host}:{optimized}', 'Accept-Encoding': 'identity'})
        r = c.getresponse()
        assert r.status == 200
        bodies.append(r.read())
        origins.add(r.getheader('X-HW05-Origin'))
        statuses.add(r.getheader('X-HW05-Cache'))
        c.close()
    assert None not in origins
    report[label] = {'distinct_origin_ids': len(origins), 'cache_statuses': sorted(statuses)}
assert report['before']['distinct_origin_ids'] == 20
assert report['after']['distinct_origin_ids'] == 1
assert report['after']['cache_statuses'] == ['HIT']
assert len(set(bodies)) == 1, 'Before and after must return identical HTML'
report['html_identical'] = True
report['html_bytes'] = len(bodies[0])
print(json.dumps(report, indent=2))
