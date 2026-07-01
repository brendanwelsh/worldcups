# scripts/ — how the cup images are made

The tracker shows one clean, tightly-cropped image per cup in `cups/`
(`cup-01-pulisic.png` … `cup-09-grimace.png`). Those are **generated**, not
hand-edited, so the whole set is reproducible from the originals in `assets/`.

## The pipeline

`build_cups.py` reads **`cups.manifest.json`** (the single source of truth for
the image build) and, for each cup:

1. **Sources the pixels** — either a per-cup product shot (`source`/`url`) or a
   crop box (`crop: [x,y,w,h]`) out of a shared group promo photo.
2. **Removes the background** with [`rembg`](https://github.com/danielgatis/rembg)
   → a transparent PNG (so the cups "float" on the site's dark theme).
3. **Auto-crops** to the cup's bounding box and pads it slightly.
4. **Resizes** to a sane max edge and writes `cups/cup-NN-slug.png`.

```bash
pip install pillow rembg              # one-time
python scripts/build_cups.py         # build all nine
python scripts/build_cups.py yamal   # rebuild just one
python scripts/build_cups.py --no-rembg   # keep backgrounds (faster)
```

## Manifest schema

```jsonc
{
  "assets_dir": "assets",
  "out_dir": "cups",
  "cups": [
    {
      "id": "pulisic", "no": 1,
      "url": "https://…/pulisic-cup.jpg",  // remote source → saved into assets/
      // "source": "assets/group-promo.jpg", // …or a local file already in assets/
      // "crop": [120, 40, 600, 900],        // …plus a crop box for group photos
      "rembg": true,       // default true; set false to keep the background
      "pad": 0.04,         // padding as a fraction of the longest side
      "max_side": 1000     // longest output edge, px
    }
  ]
}
```

## Sourcing notes

- **Prefer individual high-res product shots** (retail / resale listings, the
  collector app) — one clean cup per image needs only background removal, no
  guessing at crop boxes.
- **Fall back to the group promo photo**: download the highest-res version into
  `assets/`, then give each cup a `crop` box. Bigger source = sharper crops.
- Always keep the untouched originals in `assets/` so the build stays repeatable.
- The exact source URLs used for this build are recorded in `cups.manifest.json`.
