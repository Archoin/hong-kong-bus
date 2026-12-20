---
name: hk-streetview-refs
description: Compute exact WGS84 coordinates and capture real Google Street View reference panoramas for any Hong Kong city block before designing, rebuilding, or QA-reviewing its streets, sidewalks, slopes, and facades.
---

# Hong Kong Exact-Coordinate Street View References

Per [AGENTS.md](../../../AGENTS.md), **find and inspect real Hong Kong references before designing or reviewing** any block frontage, sidewalk, kerb, retaining wall, or facade. Do not rely on generic district photos or memory when the exact block coordinates are right inside the repo.

## 1. Compute exact Street View URLs from `block_*.json`

Run the helper script (uses `ORIGIN = (114.1515, 22.2858)` from `tools/city/underpass.py` and Godot's `+Z = South` convention):

```bash
python3 tools/city/facades/get_block_streetview_urls.py block_-1_1
# Or structured JSON:
python3 tools/city/facades/get_block_streetview_urls.py block_-1_1 --edge-offset 45 --json
```

This outputs:
- Exact block center `(lat, lon)`
- N / S / E / W street-edge Google Street View panorama URLs looking inward at the block
- Top building `(lat, lon)` viewpoints for tall/hero podiums

## 2. Capture panoramas with the `browser` subagent

Invoke the `browser` subagent (`Model: "flash"`) with the generated Street View URLs:
- Wait for each panorama to finish loading (do **not** bypass any CAPTCHA/anti-bot check — if blocked, stop and report `BLOCKED`).
- Save a screenshot for each frontage into your sandbox, and record:
  - Displayed street name / address label
  - Capture date shown by Google Maps (e.g. `Feb 2024`)
  - Exact snapped coordinates (Street View may snap to an adjacent alley/lane — always verify visually that you are on the main street!)
  - Concrete visual details: sidewalk width & paving material (brick/stone/concrete), kerb height, railing presence & placement, podium cladding material & roughness (matte mosaic tile vs stone vs glass), doorway steps, signage placement, retaining walls, and pipes/awnings.

## 3. Store, document, and compare side-by-side

- Copy verified screenshots into `captures/facade_review/<block>/street_refs/` (or report `defect_report_imgs/streetview/`) and `chmod 644` them.
- Record the source URL/local path, location, capture date, and supported details in the asset/review HTML report (per `AGENTS.md` §3).
- Keep real commercial marks in **reference material only** — fictionalize all built signage using `docs/BRAND_ALTERNATIVES.md`, and use `hk_ads_placeholder_albedo.png` (`"Ads to be added / 廣告位招租"`) for placeholder ad bays.
- After building in Godot, **always inspect rendered street/kerb-seam frames (`SEG1` / `SEG1B`) side-by-side against the Street View captures** before presenting the block for human review.

## Quick checks when reviewing Street View snaps

- If Google snaps into a back alley (e.g. Kwai Wa Lane behind Queen's Rd Central), note it explicitly and shift the viewpoint slightly onto the main road carriageway.
- Combine daytime Street View captures with at least one verified night photo (e.g. Wikimedia Commons) before claiming accurate night window/signage lighting.
- Check for rooftop clutter separately (aerial / Wikimedia Commons) since Street View does not see roofs.
