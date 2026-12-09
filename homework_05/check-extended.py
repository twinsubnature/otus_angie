#!/usr/bin/env python3
"""HTTP/1.1 integration checks; run locally on ubuntu-angie."""
import argparse
import gzip
import hashlib
import http.client
import io
import json
from pathlib import Path
import subprocess
import urllib.parse
import urllib.request
import http.cookiejar
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument('variant', choices=['package', 'docker'])
parser.add_argument('--host', default='192.168.50.20')
parser.add_argument('--output-dir', type=Path, default=Path(__file__).parent / 'results')
a = parser.parse_args()
a.output_dir.mkdir(parents=True, exist_ok=True)
port = {'package': 8080, 'docker': 8081}[a.variant]
base = f'http://{a.host}:{port}'
report = {'variant': a.variant, 'base_url': base, 'http': '1.1', 'repeats': 1, 'compression': [], 'negotiation': [], 'images': [], 'errors': []}

def req(path, encoding='identity', cookie=None, target=port, extra=None):
    c = http.client.HTTPConnection('127.0.0.1', target, timeout=30)
    headers = {'Host': f'{a.host}:{port}'}
    # skip_accept_encoding allows a genuinely absent header, not http.client's identity.
    c.putrequest('GET', path, skip_host=True, skip_accept_encoding=True)
    if encoding is not None:
        headers['Accept-Encoding'] = encoding
    if cookie:
        headers['Cookie'] = cookie
    headers.update(extra or {})
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse()
    b = r.read()
    h = {k.lower(): v for k, v in r.getheaders()}
    s = r.status
    c.close()
    return s, h, b

for path in ['/performance/', '/assets/style.v2.css', '/wp-includes/css/dashicons.min.css']:
    s, h, raw = req(path)
    assert s == 200 and 'content-encoding' not in h
    row = {'path': path, 'identity': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    for encoding, command in [('gzip', None), ('br', ['brotli', '-d', '-c']), ('zstd', ['zstd', '-d', '-q', '-c'])]:
        s, headers, body = req(path, encoding)
        assert s == 200 and headers.get('content-encoding') == encoding, (path, encoding, headers)
        assert 'accept-encoding' in headers.get('vary', '').lower()
        decoded = gzip.decompress(body) if command is None else subprocess.run(command, input=body, capture_output=True, check=True).stdout
        assert decoded == raw and len(body) < len(raw)
        row[encoding] = len(body)
    report['compression'].append(row)
    print('PASS compression + roundtrip', row)

_, css_headers, _ = req('/assets/style.v2.css')
assert css_headers.get('cache-control') == 'public, max-age=31536000, immutable'
for key, value in [('If-None-Match', css_headers['etag']), ('If-Modified-Since', css_headers['last-modified'])]:
    status, _, b = req('/assets/style.v2.css', extra={key: value})
    assert status == 304 and b == b''
report['css_v2_validators'] = {'cache_control': css_headers['cache-control'], 'etag_304': True, 'modified_since_304': True}
print('PASS CSS v2: immutable, ETag 304 and Last-Modified 304 with empty bodies')

cases = [(None, None), ('', None), ('deflate', None), ('identity', None),
         ('gzip;q=0', None), ('br;q=0', None), ('zstd;q=0', None),
         ('br;q=0, zstd;q=0, gzip', 'gzip'), ('zstd;q=0, br', 'br'),
         ('br;q=0, zstd', 'zstd'), ('gzip;q=0, br;q=0.5, zstd;q=0', 'br'),
         ('br;q=0.000, zstd;q=0.0, gzip;q=0', None),
         ('br, gzip, zstd', 'zstd')]
for header, expected in cases:
    s, h, _ = req('/assets/style.v2.css', header)
    assert s == 200 and h.get('content-encoding') == expected, (header, expected, h)
    assert 'accept-encoding' in h.get('vary', '').lower()
    report['negotiation'].append({'accept_encoding': header, 'content_encoding': h.get('content-encoding')})
print('PASS negotiation: absent, empty, unsupported, q=0, positive q, combined algorithms')

s, _, source = req('/assets/scene.v1.jpg')
assert s == 200
original = Image.open(io.BytesIO(source))
assert original.size == (1600, 1000)
report['source_image'] = {'size': list(original.size), 'bytes': len(source)}
image_dir = a.output_dir / 'images'
image_dir.mkdir(exist_ok=True)
for width in [320, 640, 960, 1280]:
    path = f'/images/{width}/scene.v1.jpg'
    s, h, b = req(path)
    assert s == 200 and h.get('content-type') == 'image/jpeg'
    im = Image.open(io.BytesIO(b))
    im.load()
    assert im.size == (width, width * 5 // 8)
    assert im.width / im.height == 1.6
    assert len(b) < len(source)
    assert h.get('cache-control') == 'public, max-age=3600'
    (image_dir / f'{a.variant}-{width}.jpg').write_bytes(b)
    report['images'].append({'path': path, 'size': list(im.size), 'bytes': len(b)})
print('PASS image_filter: 320x200, 640x400, 960x600, 1280x800, aspect ratio 8:5')
for path, expected in [('/images/0/scene.v1.jpg', 404), ('/images/999999/scene.v1.jpg', 404),
                       ('/images/abc/scene.v1.jpg', 404), ('/images/320/missing.jpg', 404),
                       ('/image-test/not-image', 415), ('/image-test/too-small-buffer', 415)]:
    s, _, _ = req(path)
    assert s == expected, (path, s)
    report['errors'].append({'path': path, 'status': s})
print('PASS images: invalid dimensions, missing file, non-image, buffer limit')

# Prime anonymous response, then log in with the generated local admin password.
_, anon_h, anon = req('/performance/')
_, anon_h, anon = req('/performance/')
assert anon_h.get('x-hw05-cache') == 'HIT' and b'hw05-personal' not in anon
values = dict(line.split('=', 1) for line in (Path(__file__).parent / '.env').read_text().splitlines())
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
opener.open(base + '/wp-login.php', timeout=30).read()
data = urllib.parse.urlencode({'log': 'hw05admin', 'pwd': values['WP_ADMIN_PASSWORD'],
                               'wp-submit': 'Log In', 'redirect_to': base + '/performance/', 'testcookie': '1'}).encode()
opener.open(base + '/wp-login.php', data, timeout=30).read()
assert any(cookie.name.startswith('wordpress_logged_in_') for cookie in jar), 'WordPress login failed'
cookie_header = '; '.join(f'{c.name}={c.value}' for c in jar)
private_origins = set()
for _ in range(2):
    s, h, b = req('/performance/', cookie=cookie_header)
    assert s == 200 and h.get('x-hw05-cache') == 'BYPASS'
    assert b'hw05-personal' in b and b'hw05admin' in b
    private_origins.add(h['x-hw05-origin'])
assert len(private_origins) == 2
_, final_h, final = req('/performance/')
assert final_h.get('x-hw05-cache') == 'HIT'
assert final == anon and final_h['x-hw05-origin'] == anon_h['x-hw05-origin']
assert b'hw05-personal' not in final
report['privacy'] = {'real_wordpress_login': True, 'private_requests_bypass': True,
                     'private_executions': 2, 'anonymous_cache_unchanged': True}
print('PASS real WordPress login: private body BYPASS, repeated PHP execution; anonymous cache unchanged')
(a.output_dir / f'extended-{a.variant}.json').write_text(json.dumps(report, indent=2) + '\n')
print('ALL EXTENDED CHECKS PASSED')
