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


def _flood_bg(rgb):
    """Boolean mask of the smooth studio background: flood-fill inward from the
    four corners + the two vertical mid-sides (all guaranteed background, never on
    the cup), following the gentle gradient. Everything the fill DOESN'T reach is
    the cup."""
    import numpy as np, cv2
    h, w = rgb.shape[:2]
    m = np.zeros((h + 2, w + 2), np.uint8)
    tol = (16, 16, 16)
    flags = 4 | (255 << 8) | cv2.FLOODFILL_MASK_ONLY
    for s in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (0, h // 2), (w - 1, h // 2)]:
        cv2.floodFill(rgb.copy(), m, s, 0, tol, tol, flags)
    return m[1:-1, 1:-1] > 0


def cutout(img: Image.Image, isnet: Image.Image, heavy_top: bool = False) -> Image.Image:
    """Build a FULL-cup silhouette and back it with white.

    isnet alone reliably gets the cup body but clips the translucent top rim and
    sometimes the rounded base; a background flood-fill gets the whole outline but
    is ambiguous at the near-white rim. We UNION the two so we keep the entire cup
    (rim + base), keep the largest blob, fill interior holes, smooth, then set that
    as the alpha over a WHITE fill so the clear rim reads white on the dark theme
    with no backdrop panel. heavy_top extra-smooths a white-on-white ragged rim
    (Beckham, whose source is shot on white)."""
    try:
        import numpy as np, cv2
    except ImportError:
        return img.convert("RGBA")
    rgb = np.array(img.convert("RGB"))
    h, w = rgb.shape[:2]
    isnet_a = np.array(isnet.convert("RGBA").split()[-1])
    fg = (~_flood_bg(rgb)).astype("uint8") * 255
    uni = cv2.bitwise_or(fg, (isnet_a > 4).astype("uint8") * 255)      # keep faint rim
    uni = cv2.morphologyEx(uni, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))  # drop tiny specks
    n, lab, st, _ = cv2.connectedComponentsWithStats((uni > 0).astype("uint8"), 8)
    if n > 1:
        big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        uni = np.where(lab == big, 255, 0).astype("uint8")
    ff = uni.copy(); mm = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, mm, (0, 0), 255)
    filled = cv2.bitwise_or(uni, cv2.bitwise_not(ff))                  # fill interior holes
    if heavy_top:
        filled = cv2.morphologyEx(filled, cv2.MORPH_CLOSE, np.ones((7, 31), np.uint8))
        filled = cv2.medianBlur(filled, 11)
    else:
        filled = cv2.medianBlur(filled, 7)                            # smooth jagged edges
    filled = cv2.GaussianBlur(filled, (3, 3), 0)                       # soft anti-aliased edge
    rgba = img.convert("RGBA"); rgba.putalpha(Image.fromarray(filled))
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
        isnet = remove_bg(img)
        img = cutout(img, isnet, heavy_top=cup.get("heavy_top", False))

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
