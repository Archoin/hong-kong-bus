---
name: hk-streetview-refs
description: Compute exact WGS84 coordinates and capture real Google Street View reference panoramas for any Hong Kong city block before designing, rebuilding, or QA-reviewing its streets, sidewalks, slopes, and facades.
---

# Hong Kong Exact-Coordinate Street View References

Per [AGENTS.md](../../../AGENTS.md), **find and inspect real Hong Kong references before designing or reviewing** any block frontage, sidewalk, kerb, retaining wall, or facade. Do not rely on generic district photos or memory when the exact block coordinates are right inside the repo.

## 1. Automated (preferred): `fetch_block_streetview.py`

With `GOOGLE_MAPS_API_KEY` set in your shell env (never commit it!), one command finds actual named vehicle carriageways around `<block>` in `assets/map_data/district.json`, queries the free Street View Metadata API (`source=outdoor`), downloads clean UI-free 16:9 Street View Static API images matched to Godot's vertical FOV (`65°` vertical → `~98°` horizontal), and writes `captures/facade_review/<block>/streetview_shots.json`:

```bash
python3 tools/city/facades/fetch_block_streetview.py <block> --max-shots 4
# Or re-fetch clean API images for an existing manifest:
python3 tools/city/facades/fetch_block_streetview.py <block> --refresh-manifest
```

Then immediately run the matched Godot capture (Step 3 below) — **100% automatic, zero browser subagent needed**.

## 2. Fallback (no API key): `get_block_streetview_urls.py` + `browser` subagent

If `GOOGLE_MAPS_API_KEY` is unavailable, compute URLs manually:

```bash
python3 tools/city/facades/get_block_streetview_urls.py block_-1_1
# Or structured JSON:
python3 tools/city/facades/get_block_streetview_urls.py block_-1_1 --edge-offset 45 --json
```

Invoke the `browser` subagent (`Model: "flash"`) with the generated Street View URLs:
- Wait for each panorama to finish loading (do **not** bypass any CAPTCHA/anti-bot check — if blocked, stop and report `BLOCKED`).
- Verify it landed on the **official vehicle carriageway** (not a back alley, pedestrian stair, or off-road user photosphere!).
- Record the displayed street label, capture date, and exact snapped `lat, lon` from the URL bar.

## 3. MANDATORY: Capture exact camera-matched in-game renders & compare side-by-side

Every future block review report **MUST** include side-by-side comparisons pairing each Google Street View capture with an in-game Godot screenshot taken at the **exact same `(lat, lon, heading, pitch, fov)`**. Never compare Street View against an arbitrary/unaligned orbit or QA camera.

1. Record the snapped Street View viewpoints in `captures/facade_review/<block>/streetview_shots.json`:
   ```json
   {
     "block": "block_-1_1",
     "origin_latlon": [22.2858, 114.1515],
     "shots": [
       {
         "id": "hollywood_rd_110",
         "label": "110 Hollywood Rd",
         "capture_date": "2024-02",
         "lat": 22.2839271,
         "lon": 114.1510154,
         "heading": 0.0,
         "pitch": 0.0,
         "fov": 65.0,
         "eye_height_m": 2.5,
         "ref_image": "captures/facade_review/<block>/street_refs/gsv_hollywood_rd_110_2024_02.png"
       }
     ]
   }
   ```
   Use `extra_height_m` only when a Street View trekker/panorama sits elevated above road level (e.g. a stepped lane).

2. Run the matched-camera Godot capture script (do **not** pass `--headless`):
   ```bash
   /Applications/Godot.app/Contents/MacOS/Godot --path . \
     --script tools/city/facades/capture_matched_streetview.gd -- <block>
   ```
   This saves `<id>_game.png` and auto-generates `captures/facade_review/<block>/streetview_matched/streetview_comparison.html` with side-by-side **Google Street View vs Matched In-Game Render** cards.

3. Inspect `streetview_comparison.html` and link it from the block's Gate 4 / defect / fix-status report before presenting the block for human Gate 5 sign-off.
   - Keep real commercial marks in **reference material only** — fictionalize all built signage using `docs/BRAND_ALTERNATIVES.md`, and use `hk_ads_placeholder_albedo.png` (`"Ads to be added / 廣告位招租"`) for placeholder ad bays.
   - Copy verified screenshots into `captures/facade_review/<block>/street_refs/` and `chmod 644` them.

## Quick checks when reviewing Street View snaps

- If Google snaps into a back alley (e.g. Kwai Wa Lane behind Queen's Rd Central), note it explicitly and shift the viewpoint slightly onto the main road carriageway.
- Combine daytime Street View captures with at least one verified night photo (e.g. Wikimedia Commons) before claiming accurate night window/signage lighting.
- Check for rooftop clutter separately (aerial / Wikimedia Commons) since Street View does not see roofs.
