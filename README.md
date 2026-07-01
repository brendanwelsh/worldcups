<p align="center">
  <img src="https://img.shields.io/badge/status-live-brightgreen" alt="Live">
  <img src="https://img.shields.io/badge/stats-World%20Cup%2026-FFC72C" alt="World Cup 26 stats">
  <img src="https://img.shields.io/badge/cups-9-DA291C" alt="9 cups">
  <img src="https://img.shields.io/badge/framework-vanilla-yellow" alt="Vanilla HTML">
  <img src="https://img.shields.io/badge/build-zero--config-blue" alt="Zero Config">
</p>

<h1 align="center">🏆 mcd-worldcup-cups</h1>

<p align="center"><strong>The 9 McDonald's 2026 World Cup collectible cups — and how the players on them are <em>actually</em> doing at the World Cup. Side by side.</strong></p>

<p align="center">
  <img src="preview.png" alt="The Golden Arches World Cup Cup Tracker — all nine cups" width="760">
</p>

---

## What it is

For FIFA World Cup 26™, McDonald's ran its **largest-ever World Cup promotion** — the "FIFA World Cup 26 Meal," where every meal came with **1 of 9 collectible cups**: eight footballers plus Grimace. (Six global cups + a local hero cup each for the three host nations — USA, Canada, Mexico.)

This is a single-page tracker that puts each cup — sliced out of the promo art into its own image — **next to that player's live 2026 World Cup performance**, so you can compare them head-to-head:

- **The 5 active players** show real, sourced tournament stats (matches, goals, assists, minutes, status).
- **The 3 retired legends and Grimace** have no real World Cup to play in, so they get deliberately silly placeholder "stats" — clearly styled as the joke.

Pick any cups, and the **side-by-side** view lines their numbers up in aligned columns.

## The 9 cups

| # | Cup | Country | Club (2026) | Status |
|---|-----|---------|-------------|--------|
| 1 | Christian Pulisic | 🇺🇸 USA | AC Milan | Active — real stats |
| 2 | Son Heung-min | 🇰🇷 South Korea | LAFC | Active — real stats |
| 3 | Lamine Yamal | 🇪🇸 Spain | FC Barcelona | Active — real stats |
| 4 | Alphonso Davies | 🇨🇦 Canada | Bayern Munich | Active — real stats |
| 5 | Santiago Giménez | 🇲🇽 Mexico | AC Milan | Active — real stats |
| 6 | David Beckham | 🏴 England | retired | Legend — funny stats |
| 7 | Ronaldinho | 🇧🇷 Brazil | retired | Legend — funny stats |
| 8 | Thierry Henry | 🇫🇷 France | retired | Legend — funny stats |
| 9 | Grimace | 🟣 McDonaldland | milkshake enthusiast | Funny stats |

## Run

Static site — pages `fetch()` `data/players.json`, so it must be served over HTTP (not `file://`).

```pwsh
pwsh ~/Projects/welsh-master/bin/serve.ps1 mcd-worldcup-cups   # -> http://127.0.0.1:8005
```

Deployable as-is to GitHub Pages / Cloudflare Pages (no build step).

## How it's built

- **`data/players.json` is the single source of truth.** The page renders entirely from it — refresh the active players' stats there and the tracker re-renders. Nothing is hardcoded in the HTML.
- **`index.html`** — the whole app: vanilla HTML/CSS/JS, one file, no framework. Gallery of the 9 cups + a toggle-to-compare side-by-side table.
- **`cups/`** — one clean, tightly-cropped, transparent PNG per cup. Generated (not hand-edited) from the source art in `assets/` by the repeatable pipeline in **`scripts/`** — see [`scripts/README.md`](scripts/README.md).

```
python scripts/prep_grimace.py   # de-watermark the Grimace source (one-off)
python scripts/build_cups.py     # -> cups/cup-01..09  (rembg cutout + autocrop)
```

## Tech

| Layer | Technology |
|-------|-----------|
| Frontend | Vanilla HTML/CSS/JS — no build, no dependencies |
| Data | `data/players.json` (single source of truth) |
| Type | Space Grotesk + Inter (Google Fonts) |
| Image pipeline | Python · Pillow · rembg (`isnet-general-use`) · OpenCV |
| Live stats | ESPN · FIFA · Olympics.com (as of 2026-06-30) |

## Notes

Unofficial fan project — **not affiliated with, sponsored by, or endorsed by McDonald's or FIFA.** Cup images are used for identification and commentary. Live stats are best-effort from public reporting; the retired legends' and Grimace's "stats" are jokes.

<p align="center">
  <br>
  <a href="https://brendanw.com"><img src="chum-logo.png" alt="chum" width="44"></a>
  <br>
  <sub>built by <a href="https://brendanw.com">Brendan Welsh</a></sub>
</p>
