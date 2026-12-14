#!/usr/bin/env python3
"""Vygeneruje PNG a ICO ikonu (binární soubory se do gitu neukládají)."""
import os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle([40, 40, S - 40, S - 40], 180, fill=(24, 28, 40, 255))
for r, col in ((380, (42, 130, 218)), (300, (70, 160, 235)), (220, (120, 190, 245)), (140, (190, 220, 250))):
    d.ellipse([S / 2 - r * 0.82, S / 2 - r, S / 2 + r * 0.82, S / 2 + r], outline=col + (255,), width=34)
d.line([S / 2, S / 2 - 380, S / 2, S / 2 + 380], fill=(42, 130, 218, 255), width=26)
big = im.resize((256, 256), Image.LANCZOS)
png = os.path.join(ROOT, "mrviewer", "resources", "icon.png")
ico = os.path.join(ROOT, "packaging", "windows", "icon.ico")
os.makedirs(os.path.dirname(png), exist_ok=True)
os.makedirs(os.path.dirname(ico), exist_ok=True)
big.save(png)
big.save(ico, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("Ikony vytvořeny:", png, ico)
