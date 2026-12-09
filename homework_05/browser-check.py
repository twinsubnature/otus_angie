#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
parser = argparse.ArgumentParser()
parser.add_argument('--output-dir', type=Path, default=Path(__file__).parent / 'results')
a = parser.parse_args()
a.output_dir.mkdir(parents=True, exist_ok=True)
results = []
with sync_playwright() as p:
    browser = p.chromium.launch(args=['--no-sandbox'])
    for variant, port in [('package', 8080), ('docker', 8081)]:
        for viewport, dpr, expected in [(352, 1, 320), (352, 2, 640), (512, 2, 960), (992, 1, 640), (992, 2, 1280)]:
            context = browser.new_context(viewport={'width': viewport, 'height': 1000}, device_scale_factor=dpr)
            page = context.new_page()
            response = page.goto(f'http://192.168.50.20:{port}/performance/', wait_until='networkidle')
            assert response.status == 200
            page.locator('#responsive-image').evaluate('(img) => img.decode()')
            data = page.locator('#responsive-image').evaluate('''img => ({
                currentSrc: img.currentSrc, width: img.getBoundingClientRect().width,
                height: img.getBoundingClientRect().height, naturalWidth: img.naturalWidth,
                naturalHeight: img.naturalHeight, complete: img.complete,
                scrollWidth: document.documentElement.scrollWidth, viewport: innerWidth
            })''')
            assert data['complete'] and data['naturalWidth'] > 0
            assert f'/images/{expected}/' in data['currentSrc'], data
            assert abs(data['width'] / data['height'] - 1.6) < .005, data
            assert data['scrollWidth'] <= viewport, data
            data.update(variant=variant, dpr=dpr, expected_source_width=expected,
                        acceptEncoding=response.request.all_headers().get('accept-encoding'))
            results.append(data)
            if (viewport, dpr) in [(352, 1), (992, 1)]:
                page.screenshot(path=str(a.output_dir / f'browser-{variant}-{viewport}.png'), full_page=True)
            print('PASS', variant, viewport, dpr, data['currentSrc'], flush=True)
            context.close()
    browser.close()
(a.output_dir / 'browser.json').write_text(json.dumps(results, indent=2) + '\n')
print('ALL BROWSER CHECKS PASSED')
