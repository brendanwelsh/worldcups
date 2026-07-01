#!/usr/bin/env python3
"""
build_cups.py — repeatable pipeline that turns source promo art into one clean,
tightly-cropped image per cup (cups/cup-01-pulisic.png … cup-09-grimace.png).

Single source of truth for the image build is scripts/cups.manifest.json. Each
cup entry says where its pixels come from — either an individual product shot or
a crop box out of a shared group photo — plus how to clean it up. Re-running this
script reproduces every cup image from the originals kept in assets/.

    python scripts/build_cups.py            # build every cup in the manifest
    python scripts/build_cups.py pulisic    # (re)build one cup by id
    python scripts/build_cups.py --no-rembg # skip background removal (faster)

Manifest schema (scripts/cups.manifest.json):
{
  "assets_dir": "assets",
  "out_dir": "cups",
  "cups": [
    {
      "id": "pulisic", "no": 1,
      "source": "assets/cup-pulisic-ebay.jpg",   # local file (download first) OR
      "url": "https://.../shot.jpg",              # remote — downloaded into assets/
      "crop": [x, y, w, h],                       # optional: crop box (group photo path)
      "rembg": true,                              # optional: remove background (default true)
      "pad": 0.04,                                # optional: padding as fraction of max side
      "max_side": 1000                            # optional: longest output edge in px
    },
    ...
  ]
}

Dependencies: Pillow (required), rembg (optional, for transparent cutouts).
    pip install pillow rembg
"""
from __future__ import annotations
import json, sys, io, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "scripts" / "cups.manifest.json"

try:
    from PIL import Image
except ImportError:
    sys.exit("Pillow is required:  pip install pillow")


def load_manifest() -> dict:
    if not MANIFEST.exists():
        sys.exit(f"No manifest at {MANIFEST}. Create it (see docstring/schema).")
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def fetch(url: str, dest: Path) -> Path:
    """Download url into dest (skipped if it already exists)."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  .. downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 mcd-cups-build"})
    with urllib.request.urlopen(req, timeout=60) as r:
        dest.write_bytes(r.read())
    return dest


_SESSION = None


def _session():
    """Cache a rembg session. isnet-general-use keeps the whole white cup;
    the default u2net model mistakes the white cup body for background."""
    global _SESSION
    if _SESSION is None:
        from rembg import new_session
        _SESSION = new_session("isnet-general-use")
    return _SESSION


def remove_bg(img: Image.Image):
    """Return an RGBA image with the background removed, or the original on failure."""
    try:
        from rembg import remove
    except ImportError:
        print("  ! rembg not installed — keeping original background")
        return img.convert("RGBA")
    buf = io.BytesIO()
    img.convert("RGBA").save(buf, format="PNG")
    out = remove(buf.getvalue(), session=_session())
    return Image.open(io.BytesIO(out)).convert("RGBA")


def clean_alpha(img: Image.Image) -> Image.Image:
    """Remove stray rembg specks that would inflate the bounding box, WITHOUT
    eating the cup's translucent (low-alpha) top rim. We build the silhouette at a
    very low alpha threshold and morphologically close it so the faint rim stays
    connected to the body, keep only that largest silhouette, then restore the
    ORIGINAL alpha inside it (preserving the see-through rim and soft edges)."""
    try:
        import numpy as np, cv2
    except ImportError:
        return img
    r, g, b, a = img.convert("RGBA").split()
    arr = np.array(a)
    sil = (arr > 4).astype("uint8")                                   # include faint rim
    sil = cv2.morphologyEx(sil, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))  # bridge gaps
    n, labels, stats, _ = cv2.connectedComponentsWithStats(sil, 8)
    if n > 1:
        biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        arr = np.where(labels == biggest, arr, 0).astype("uint8")     # drop far specks only
    return Image.merge("RGBA", (r, g, b, Image.fromarray(arr)))


def white_back(img: Image.Image) -> Image.Image:
    """Make the cup fully opaque with a WHITE fill behind it, so the clear-plastic
    top rim reads as white on a dark background (the site shows cups with no panel
    behind them). Builds a clean cup silhouette (open to kill stray spikes/haze,
    close to bridge the faint rim to the body, keep-largest, fill holes, smooth),
    fills it white, then composites the cup art on top."""
    try:
        import numpy as np, cv2
    except ImportError:
        return img
    rgba = img.convert("RGBA")
    a = np.array(rgba.split()[-1])
    sil = (a > 6).astype("uint8") * 255
    sil = cv2.morphologyEx(sil, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    sil = cv2.morphologyEx(sil, cv2.MORPH_CLOSE, np.ones((27, 27), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats((sil > 0).astype("uint8"), 8)
    if n > 1:
        big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        sil = np.where(lab == big, 255, 0).astype("uint8")
    h, w = sil.shape
    ff = sil.copy(); m = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, m, (0, 0), 255)
    filled = cv2.bitwise_or(sil, cv2.bitwise_not(ff))     # fill interior holes
    filled = cv2.medianBlur(filled, 7)                    # smooth jagged rim edges
    filled = cv2.erode(filled, np.ones((3, 3), np.uint8), 1)
    filled = cv2.GaussianBlur(filled, (3, 3), 0)          # soft anti-aliased edge
    base = np.zeros((h, w, 4), np.uint8); base[..., :3] = 255; base[..., 3] = filled
    return Image.alpha_composite(Image.fromarray(base, "RGBA"), rgba)


def autocrop(img: Image.Image, pad_frac: float) -> Image.Image:
    """Trim to the non-transparent (or non-white) bounding box, then pad."""
    rgba = img.convert("RGBA")
    alpha = rgba.split()[-1]
    bbox = alpha.getbbox()
    if bbox is None:  # fully opaque image (rembg skipped) — trim near-white border
        gray = rgba.convert("L")
        mask = gray.point(lambda p: 255 if p < 245 else 0)
        bbox = mask.getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    if pad_frac > 0:
        w, h = rgba.size
        pad = int(max(w, h) * pad_frac)
        canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
        canvas.paste(rgba, (pad, pad), rgba)
        rgba = canvas
    return rgba


def resize(img: Image.Image, max_side: int) -> Image.Image:
    w, h = img.size
    if max(w, h) <= max_side:
        return img
    scale = max_side / max(w, h)
    return img.resize((round(w * scale), round(h * scale)), Image.LANCZOS)


def build_cup(cup: dict, cfg: dict, use_rembg: bool):
    slug = cup["id"]
    no = cup["no"]
    assets = ROOT / cfg.get("assets_dir", "assets")
    out_dir = ROOT / cfg.get("out_dir", "cups")
    out_dir.mkdir(parents=True, exist_ok=True)

    # locate / fetch source
    if cup.get("url"):
        ext = cup["url"].split("?")[0].rsplit(".", 1)[-1][:4] or "jpg"
        src = fetch(cup["url"], assets / f"src-{slug}.{ext}")
    elif cup.get("source"):
        src = ROOT / cup["source"]
        if not src.exists():
            print(f"  [skip] {slug}: source not found: {src}")
            return
    else:
        print(f"  [skip] {slug}: manifest entry needs 'url' or 'source'")
        return

    img = Image.open(src)
    if cup.get("crop"):
        x, y, w, h = cup["crop"]
        img = img.crop((x, y, x + w, y + h))

    if use_rembg and cup.get("rembg", True):
        img = remove_bg(img)
        img = clean_alpha(img)
        if cup.get("white_back", True):
            img = white_back(img)

    img = autocrop(img, cup.get("pad", 0.04))
    img = resize(img, cup.get("max_side", 1000))

    out = out_dir / f"cup-{no:02d}-{slug}.png"
    img.save(out)
    print(f"  [ok] {out.relative_to(ROOT)}  ({img.size[0]}x{img.size[1]})")


def main(argv: list[str]):
    use_rembg = "--no-rembg" not in argv
    only = [a for a in argv if not a.startswith("-")]
    cfg = load_manifest()
    cups = cfg["cups"]
    if only:
        cups = [c for c in cups if c["id"] in only]
        if not cups:
            sys.exit(f"No manifest cups matched: {only}")
    print(f"Building {len(cups)} cup image(s)  (rembg={'on' if use_rembg else 'off'})")
    for cup in cups:
        build_cup(cup, cfg, use_rembg)
    print("Done.")


if __name__ == "__main__":
    main(sys.argv[1:])
