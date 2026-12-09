#!/usr/bin/env python3
"""Run against ubuntu-angie; use after a cold start or cache expiry."""
import argparse
import gzip
import http.client
import time

parser = argparse.ArgumentParser()
parser.add_argument('variant', choices=['package', 'docker'])
parser.add_argument('--host', default='192.168.50.20')
parser.add_argument('--expiry', action='store_true')
a = parser.parse_args()
port, baseline = (8080, 18084) if a.variant == 'package' else (8081, 18085)

def request(path='/performance/', extra=None, method='GET', target=port):
    c = http.client.HTTPConnection('127.0.0.1', target, timeout=30)
    headers = {'Host': f'{a.host}:{port}', 'Accept-Encoding': 'identity'}
    headers.update(extra or {})
    c.request(method, path, headers=headers)
    r = c.getresponse()
    body = r.read()
    result = r.status, dict((k.lower(), v) for k, v in r.getheaders()), body
    c.close()
    return result

def expect(value, expected, label):
    assert value == expected, f'{label}: {value!r} != {expected!r}'
    print(f'PASS {label}: {value}')

s, h, body = request(target=baseline)
expect(s, 200, 'baseline status')
expect(h['x-hw05-cache'], 'BYPASS', 'baseline cache')
s, first, plain = request()
expect(s, 200, 'optimized status')
assert '<title>Оптимизация производительности веб-сервисов</title>'.encode() in plain
assert b'id="responsive-image"' in plain
print('PASS optimized body: HW05 title and responsive image')
assert first['x-hw05-cache'] in ('MISS', 'EXPIRED'), 'Start with cold or expired cache'
print('PASS cold cache:', first['x-hw05-cache'])
s, second, _ = request()
expect(second['x-hw05-cache'], 'HIT', 'warm cache')
expect(second['x-hw05-origin'], first['x-hw05-origin'], 'HIT reuses origin response')
for headers in [{'Cookie': 'probe=1'}, {'Authorization': 'Basic dGVzdDp0ZXN0'}]:
    _, h, _ = request(extra=headers)
    expect(h['x-hw05-cache'], 'BYPASS', f'personal request {list(headers)[0]}')
    assert h['x-hw05-origin'] != first['x-hw05-origin']
for path, method in [('/performance/?probe=1', 'GET'), ('/performance/', 'POST'), ('/wp-login.php', 'GET')]:
    s, h, _ = request(path, method=method)
    expect(h['x-hw05-cache'], 'BYPASS', f'{method} {path}')
if a.variant == 'package':
    for path, method in [('/', 'GET'), ('/', 'HEAD'), ('/?probe=1', 'GET')]:
        status, headers, _ = request(path, method=method)
        expect(status, 302, f'{method} {path} redirect')
        expect(headers.get('location'), '/performance/', 'root redirect target')
        expect(headers.get('cache-control'), 'no-store', 'root redirect cache policy')
        assert 'x-hw05-cache' not in headers
else:
    _, h, _ = request('/')
    expect(h['x-hw05-cache'], 'BYPASS', 'Docker root remains unchanged')
_, h, _ = request(method='HEAD')
expect(h['x-hw05-cache'], 'HIT', 'HEAD uses GET cache')
for path in ['/performance/', '/assets/style.v1.css']:
    _, identity, b0 = request(path)
    _, packed, b1 = request(path, {'Accept-Encoding': 'gzip'})
    expect(packed.get('content-encoding'), 'gzip', f'gzip {path}')
    assert gzip.decompress(b1) == b0
    assert len(b1) < len(b0)
    assert 'Accept-Encoding' in packed['vary']
    _, no_gzip, _ = request(path, {'Accept-Encoding': 'gzip'}, target=baseline)
    assert 'content-encoding' not in no_gzip
    print(f'PASS bytes {path}: identity={len(b0)} gzip={len(b1)} saving={100*(1-len(b1)/len(b0)):.1f}%')
_, h, _ = request('/assets/style.v1.css')
expect(h['cache-control'], 'public, max-age=31536000, immutable', 'versioned CSS browser cache')
for header, value in [('If-None-Match', h['etag']), ('If-Modified-Since', h['last-modified'])]:
    status, _, b = request('/assets/style.v1.css', {header: value})
    expect(status, 304, header)
    expect(len(b), 0, '304 body size')
s, h, _ = request('/wp-includes/css/dashicons.min.css')
expect(s, 200, 'WordPress static CSS')
assert 'max-age=3600' in h['cache-control']
print('PASS non-versioned static TTL: 3600')
for path in ['/wp-config.php', '/.env', '/wp-content/uploads/probe.php']:
    status, _, _ = request(path)
    expect(status, 403, f'blocked {path}')
if a.expiry:
    print('Waiting 62s for TTL...', flush=True)
    time.sleep(62)
    _, expired, _ = request()
    expect(expired['x-hw05-cache'], 'EXPIRED', '60s TTL')
    assert expired['x-hw05-origin'] != first['x-hw05-origin']
    _, warm, _ = request()
    expect(warm['x-hw05-cache'], 'HIT', 'HIT after refresh')
print('ALL CHECKS PASSED')
