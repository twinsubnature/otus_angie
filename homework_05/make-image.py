#!/usr/bin/env python3
"""Deterministic calibration asset; resizing is performed only by Angie."""
from PIL import Image, ImageDraw
from pathlib import Path
im = Image.new('RGB', (1600, 1000), '#ebf4f6')
d = ImageDraw.Draw(im)
for x in range(0, 1600, 80):
    d.line((x, 0, x, 1000), fill='#c2d7de', width=2)
for y in range(0, 1000, 80):
    d.line((0, y, 1600, y), fill='#c2d7de', width=2)
d.rectangle((80, 80, 1520, 920), outline='#17364c', width=12)
d.ellipse((160, 240, 680, 760), fill='#f1a34b', outline='#17364c', width=10)
d.rounded_rectangle((840, 240, 1360, 760), radius=60, fill='#078c90', outline='#17364c', width=10)
d.line((80, 80, 1520, 920), fill='#de5476', width=12)
d.line((80, 920, 1520, 80), fill='#de5476', width=12)
# Circles and squares expose stretching; 8:5 aspect ratio is verified by tests.
im.save(Path(__file__).parent / 'assets/scene.v1.jpg', quality=92, optimize=False, progressive=False)
