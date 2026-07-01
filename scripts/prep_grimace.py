#!/usr/bin/env python3
"""
prep_grimace.py — one-off prep for the Grimace cup source image.

Every player cup on the collector app is a clean studio render, but the Grimace
render carries a third-party "@markie_devo" watermark baked into the lower art.
This script downloads it and paints the watermark out (OpenCV Telea inpaint over
the bright text pixels), writing a clean source that build_cups.py then treats
like any other cup.

    pip install pillow opencv-python-headless
    python scripts/prep_grimace.py

Output: assets/src-grimace-clean.png  (referenced by cups.manifest.json)
Run this BEFORE build_cups.py. Re-running is idempotent.
"""
from __future__ import annotations
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC_URL = "https://thecollectorapp.co.uk/images/products/6a206ca12c3b0.png"
RAW = ROOT / "assets" / "src-grimace.png"
OUT = ROOT / "assets" / "src-grimace-clean.png"
# watermark bounding box in the 1024x1536 render: x0, y0, x1, y1
WM_BOX = (230, 995, 725, 1068)


def main():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    if not RAW.exists():
        req = urllib.request.Request(SRC_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            RAW.write_bytes(r.read())
        print(f"downloaded {RAW.name}")

    img = cv2.imread(str(RAW), cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    x0, y0, x1, y1 = WM_BOX
    mask = np.zeros((h, w), np.uint8)
    gray = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    _, th = cv2.threshold(gray, 185, 255, cv2.THRESH_BINARY)  # bright white text
    mask[y0:y1, x0:x1] = th
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)  # cover glow
    fixed = cv2.inpaint(img, mask, 6, cv2.INPAINT_TELEA)
    cv2.imwrite(str(OUT), fixed)
    print(f"wrote {OUT.relative_to(ROOT)} (watermark removed)")


if __name__ == "__main__":
    main()
