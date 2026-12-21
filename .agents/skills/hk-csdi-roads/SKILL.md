---
name: hk-csdi-roads
description: Download, drape onto surveyed 3D terrain altitude (terrain_heights.bin), visualize, and overlay official Hong Kong Highways Department CSDI Pavement Polygons (carriageways, footways, side/back lanes, run-ins) onto matched Google Street View and in-game Godot screenshots.
---

# Hong Kong CSDI Carriageway & Footway Alignment Workflow

> **Single Source of Truth:** Official HyD CSDI `Pavement Polygons` (`hyd_rcd_1632210918434_60749`) are the authoritative outlines for all road, kerb, sidewalk, and lane geometry across `city-block-retexture` and `hk-hillside-slopes`. Buffered `district.json` road widths are legacy approximations only.
>
> **Heights:** for ground geometry, drape the polygons on the LandsD `TERRAIN(TB)` survey at 0.25 m (`tools/city/survey_surface.py`, used by `tools/city/build_csdi_roads.py`), not on `terrain_heights.bin`. That 2 m grid averages the survey and was re-levelled along OSM roads, which turns retaining walls into ramps and moves stair landings by metres. The overlay and visualisation tools below still drape on `terrain_heights.bin`. The order of work is in [hk-city-rebuild](../hk-city-rebuild/SKILL.md).

Use Hong Kong's **official surveyed polygon data** — never pixel-guessed road widths — to verify and drive exact carriageways, footways/sidewalks, side/back lanes, and kerb seams on hillside blocks.

## Official Data Sources

1. **Highways Department `Pavement Polygon` (CSDI ArcGIS REST FeatureServer — free, no API key):**
   - Endpoint: `https://portal.csdi.gov.hk/server/rest/services/common/hyd_rcd_1632210918434_60749/FeatureServer/0/query`
   - Key fields:
     - `FEAT_TYPE`: `1` = Carriageway, `2` = Footway/Sidewalk, `6` = Side/Back Lane, `7` = Run-in, `13/31/32` = Traffic/Refuge Island
     - `SUR_TYPE_1`: `1` = Flexible (asphalt), `2` = Rigid (concrete), `3` = Pavers
     - `PAVER_TYPE`: `C` = Clay (red brick), `A` = Artificial Granite, `G` = Granite, `H` = High Quality Concrete, `R` = Concrete
     - `LVL`: integer structure level (`0` = ground, `1..3` = flyover, `-1..-3` = subway)
   - **Important:** `Pavement Polygon` geometries are **2D only** (`[lon, lat]`).

2. **Altitude / Slope Data (Already Local in Repo — Surveyed 2 m DEM):**
   - File: `assets/map_data/terrain_heights.bin` (`float32`, `2631 × 906`, `step = 2.0 m`, `origin = [-2910.0, -480.0]`)
   - Source: **Lands Department 3D Visualisation Map terrain (surveyed), via DATA.GOV.HK**
   - Always drape 2D CSDI polygons onto this 3D heightfield (subdividing edges to `<= 4.0 m` and adding `+0.12 m` kerb bias on `FEAT_TYPE=2` footways) so hillside slopes like Hollywood Rd align in 3D instead of drifting vertically!

## Reusable Scripts

1. **Top-down interactive SVG map (`visualize_csdi_pavement.py`):**
   ```bash
   python3 tools/city/facades/visualize_csdi_pavement.py <block>
   ```
   Outputs `captures/facade_review/<block>/csdi_pavement_visualization.html` with layer toggles, `20 m` scale bar, building footprints (`<block>.json`), `district.json` centerlines, and hover tooltips.

2. **3D Terrain-Draped Perspective Overlay (`overlay_csdi_on_streetview.py`):**
   ```bash
   python3 tools/city/facades/overlay_csdi_on_streetview.py <block>
   # Calibration flags if a Google Street View pano shows a small GPS/heading offset:
   python3 tools/city/facades/overlay_csdi_on_streetview.py <block> \
     --offset-east-m 0.0 --offset-north-m 0.0 --heading-offset-deg 0.0
   ```
   Projects 3D-draped official CSDI polygons onto **both** `streetview_shots.json` Google Street View photos and matched `capture_matched_streetview.gd` Godot renders, outputting `captures/facade_review/<block>/csdi_streetview_game_overlay.html`.

## Iteration Notes & Known Offsets

- **Google Street View GPS/heading drift:** Individual Street View car panos can carry ~0.5–2.0 m GPS offset or ~1–3° heading drift relative to surveyed HK80/WGS84 polygons. Test with `--offset-east-m` / `--offset-north-m` / `--heading-offset-deg` and note whether the mismatch is in **Street View GPS** vs **in-game road baking** (compare against the in-game overlay too!).
- **Root cause pattern to watch for:** If the green `FEAT_TYPE=2` Footway polygon lands on top of in-game asphalt & yellow kerb lines, `district.json`'s buffered road width is overlapping the real sidewalk — the road/sidewalk baker needs to consume the CSDI polygons directly.
- **Steep hillside checks:** Always inspect sloped shots (e.g. `109–111 Hollywood Rd`) with 3D `terrain_heights.bin` draping enabled (do NOT use `--flat`).
