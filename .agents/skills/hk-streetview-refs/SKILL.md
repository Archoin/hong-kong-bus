---
name: hk-streetview-refs
description: Build a local, quota-aware Google Street View (+ optional Places/Geocoding) database for any Hong Kong city block (100-200 carriageway images cached in SQLite), annotate shopfronts/signs/ads/kerbs for fictional replacement, and run mandatory exact camera-matched in-game vs Street View comparisons.
---

# Hong Kong Street View Local DB & Exact-Match Verification Workflow

Per [AGENTS.md](../../../AGENTS.md), **find and inspect real Hong Kong references before designing, rebuilding, or reviewing** any block. This skill defines the repeatable, quota-aware pipeline for every block.

## End-to-End 5-Step Workflow

### Step 1: Build the local Street View database (100–200 carriageway images/block)

Requires `GOOGLE_MAPS_API_KEY` in your shell env (never commit it). All images and metadata are cached locally in `tools/source/city/streetview_db/` (gitignored) with a shared `cache.sqlite` ledger so neighboring blocks **never re-download the same view** and monthly usage stays under the `10,000` free quota.

```bash
# Always preview first (FREE Metadata API only — prints pano count, cache hits & quota):
python3 tools/city/facades/build_block_streetview_db.py <block> --target-images 120 --dry-run

# Download 120 official outdoor carriageway images + auto-export 6 matched QA shots:
python3 tools/city/facades/build_block_streetview_db.py <block> --target-images 120 --export-shots-json 6

# Optional: enrich with Geocoding street addresses & Places API (New) trade categories (ref only):
python3 tools/city/facades/build_block_streetview_db.py <block> --target-images 120 --with-geocode --with-places --export-shots-json 6
```

Each image is saved with full metadata in `tools/source/city/streetview_db/<block>/manifest.json`:
`pano_id`, `lat`, `lon`, `godot_x`, `godot_z`, `heading`, `pitch`, `vfov`, `hfov`, `size`, `eye_height_m`, `capture_date`, `road_name`, `road_width_m`, and optional `address`.

### Step 2: Annotate shopfronts, signs, ad panels & street interfaces

```bash
python3 tools/city/facades/streetview_annotations.py scaffold <block>
# Fill observations in tools/source/city/streetview_db/<block>/annotations.json
python3 tools/city/facades/streetview_annotations.py validate <block>
```

For each visible frontage feature, record approximate `est_width_m`, `est_height_m`, `est_z0_m`, sidewalk width/paving (`grey_stone_slab` / `red_brick` / `concrete`), kerb railing presence, and slope mode — and map replacements strictly to:
- **Storefronts:** `shop_kind` in `.agents/skills/hk-comical-shopfronts/SKILL.md`
- **Signs:** fictional brands from `docs/BRAND_ALTERNATIVES.md` (never ship real trademarks from Street View or Places API!)
- **Ad panels / billboards:** `kind: "placeholder"` (`hk_ads_placeholder_albedo.png`, `"Ads to be added / 廣告位招租"`)

### Step 3: Rebuild `<block>` using the annotations

Update `tools/source/city/facades/<BID>.json` specs to match the documented frontage layout, materials (e.g. matte mosaic tile vs stone vs brick), signage positions, ad panels, and continuous sidewalk/kerb interfaces, then run `block_pipeline.py build <block>`.

### Step 4 (MANDATORY): Exact camera-matched Street View vs In-Game comparison

Render in-game Godot screenshots using the **exact same `(lat, lon, heading, pitch, fov)`** from `captures/facade_review/<block>/streetview_shots.json` (do **not** pass `--headless`):

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . \
  --script tools/city/facades/capture_matched_streetview.gd -- <block>
```

This outputs `<id>_game.png` and `captures/facade_review/<block>/streetview_matched/streetview_comparison.html`. Embed or link these exact matched pairs inside the block's main defect / fix-status HTML report — **never** compare Street View against arbitrary/unaligned orbit shots.

### Step 5: Human Gate 5 review

Inspect every matched pair side-by-side (plus `SEG1` / `SEG1B` kerb-seam orbit frames). Fix mismatches until the geometry, sidewalks, kerbs, materials, shopfronts, and signs align cleanly with real Hong Kong.

## Utility scripts & fallback

- **Cache-first quick fetch:** `tools/city/facades/fetch_block_streetview.py <block> --refresh-manifest` checks `tools/source/city/streetview_db/cache.sqlite` first before calling the Static API.
- **No API key fallback:** `tools/city/facades/get_block_streetview_urls.py <block>` prints Google Maps URLs to inspect via the `browser` subagent (verify official vehicle carriageway snaps — never alleys/stairs/user photospheres).
- **Non-street context:** Combine Street View with verified night photos (Wikimedia Commons) for night lighting and aerial/rooftop photos for rooftop equipment.
