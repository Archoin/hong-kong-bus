# City Geometry Rebuild (v2) — for Codex Astra

**Audience:** Codex Astra. **Status:** v2, 2026-11-18. **Replaces v1 (2026-11-17) entirely**; v1 stays in git history only. **Owner decisions:** (1) focus **only on building geometry**; lighting, atmosphere, materials, facade detail, signs and props are deferred. (2) **Narrow the roads to the measured width of the real streets** (approved 2026-11-18). This guide takes priority over the phase order in [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md), which stays the long-term reference for rules, specs and Don'ts.

> **Goal:** every in-bounds building in the game is the **surveyed Lands Department (LandsD) mesh**, placed correctly on the terrain and road network, essentially intact (not carved), proven by numbers and clay renders. No look work.

## 0. What changed from v1, and why (owner review, 2026-11-18)

Phase 0 used LandsD geometry for 11 buildings; v1's first run then stopped. The review found why:

1. **v1's "never shrink roads" rule was the real problem.** The game's road widths are wider than the real streets: the measured wall-to-wall gap between LandsD buildings is 10.1 m on Bonham Strand (game road 13 m), 8.4 m on Wing Lok (13), 16.1 m on Des Voeux Road Central (23), 9.9 m on Hollywood Rd (13), 7.0 m on Wellington/Aberdeen (11.5). With Phase 0's extra 2 m margin, road clearance deleted **38 % of the footprint area of the 11 Bonham buildings** (up to 61 % of one); city-wide **22.6 % of all footprint area and 553 of 1,821 in-bounds buildings (>50 % each)** would be cut. The thin tall shafts in the Phase 0 captures are what survives. Reducing carriageway widths to 0.6× cuts the loss to 3.4 %.
2. **v1's projection gate was a bad metric.** Centroid distance to the largest-overlap OSM polygon includes outline differences: sheet 8A, validated at ≈1 m, scored 2.87 m, and 7D/8C "failed" at 3.87/3.04 m. On strong matches (overlap-over-union ≥ 0.6) every sheet is 1.0–1.5 m with systematic offsets ≤ 0.8 m (§4 step 2). The alignment is fine; do not stop on it again.
3. **82 % of the Phase 0 block's triangles were added props, and only 55 % of the surveyed triangles survived trimming.** Props are now switched off, and trimming should be rare.

## 1. Scope

| In scope | Out of scope (do not touch) |
|---|---|
| All LandsD buildings inside the playable bounds (+ ~150 m margin), **meshes unmodified** except small road clearance and foundation skirts | `Environment`, sky, fog, sun, shadows, tonemap, SSAO and any lighting setting; `city_look.gd` looks A/B; shaders |
| **Narrowing road carriageway widths** to the measured street widths (§4 step 3) | Facade detail, shopfronts, signs, AC units, props, roof clutter, scaffolding, decorative pavements, hand-modelled heroes |
| 0.8× horizontal projection (unchanged), terrain snapping, collision from footprints | Road centrelines, projection, routing, `D.road_height`, trams, buses, stops' along-road positions (unchanged) |
| Removing the legacy building pass and its 41 MB scene content | Simplification (only if the profiler demands it, [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) §3) |
| Scorecard, clay review renders, performance numbers | Anything after the stop gate (§8) |

The Phase 0 detail kit in `tools/city/build_blocks.py` stays in the repo behind a `--detail` flag, **default off**. Bonham will look plainer than the Phase 0 slice; the detail layer returns later on top of correct geometry.

## 2. Inputs

LandsD 1:1000 sheets, zips in `tools/map_source/landsd/raw/<sheet>_GLTF0.zip` (Git LFS), provenance in `tools/map_source/landsd/SOURCE.md`. **Download nothing else.** Game coordinates (x east, z south); playable bounds x −560…560, z −330…330.

| Sheet | Game x | Game z | Role | Buildings in zip |
|---|---|---|---|---|
| `11-SW-8A` | −522…78 | −383…99 | NW: Western Market, Bonham, Wing Lok, waterfront | 762 |
| `11-SW-8B` | 77…677 | −383…99 | NE: Central waterfront (mostly harbour) | 168 |
| `11-SW-8C` | −522…78 | 99…582 | SW: Hollywood Rd, Cat St, Man Mo, PMQ hill | 710 |
| `11-SW-8D` | 78…677 | 99…582 | SE: Central, SoHo slopes | 776 |
| `11-SW-7B`, `7D` | −1122…−522 | −383…582 | West margin: only a ≈38 m strip is in bounds; otherwise backdrop | 809 / 301 |

About 1,800 LandsD buildings fall inside the bounds. All six sheets are already indexed (`assets/map_data/landsd_<sheet>_index.json`, 3,526 unique ids, one seam duplicate recorded in `docs/city_projection_validation.json`).

## 3. What Phase 0 built, and what must change

Read first: `tools/city/{landsd_index.py,landsd_to_blender.py,check_projection.py,export_blocks.py,build_blocks.py,assemble_city.gd,build.sh}`, `tools/import_map.py` (road widths, line ~64), `tools/build_city.gd`, `scripts/city_district.gd`, `tests/test_city_blocks.gd`, `docs/CITY_PHASE0.md`.

1. **Hard-coded to one block / one sheet:** `build.sh`, `export_blocks.py` (a fixed window around Bonham), `build_blocks.py` (reads `bonham.json`). Make them generic.
2. **Road clearance trims far too much** (§0): widths, plus a hard-coded `+2.0 m` margin in `export_blocks.py`. Fix the widths (step 3) and use only the carriageway plus 0.3 m.
3. **Collision uses each footprint's convex hull** (`export_blocks.py` writes `convex_hull`; `assemble_city.gd` builds prisms from it) and so creates invisible walls at concave buildings. Use the actual clipped footprint decomposed into convex pieces.
4. **One terrain sample and a fixed 3.5 m skirt** per building leaves floating corners or buried storeys on slopes.
5. **`city_atlas.gdshader` uses `cull_disabled`,** hiding flipped faces and open shells. Geometry review needs back-face culling.
6. **Legacy adapter** `scripts/city_district.gd` loads the 41 MB legacy scene and filters triangles at startup; it was transitional and is deleted in step 8.
7. **One `city_index.json` with inline footprints.** Split into a small index plus one JSON per block.
8. **Raises on the first failure.** Collect all failures into a report; stop only on unexplained ones; known exceptions go in `tools/source/city/exceptions.json` with a reason each.

## 4. Steps (in order; each ends with `./tests/run_checks.sh` green and a commit)

1. **Index all sheets.** Done (`landsd_index.py --all`). Keep it reproducible.
2. **Replace the projection gate** in `tools/city/check_projection.py`:
   - For each LandsD footprint (after 0.8× scaling) find the OSM polygon with the highest overlap-over-union; keep pairs with **IoU ≥ 0.6**.
   - Per sheet report pair count, median (dx, dz), median |d|.
   - **Pass** when n ≥ 10, median |d| ≤ 2.0 m and |median (dx, dz)| ≤ 1.0 m. A sheet with n < 10 (7B, 7D) is "margin sheet, insufficient evidence": accept it if its offset agrees with the adjacent sheet within 1 m, and mark it unvalidated.
   - Reference values from review: 8A n=99 |d| 1.31; 8B 42 / 1.36; 8C 67 / 1.52; 8D 64 / 1.24; 7B 3 / 1.51; 7D 4 / 0.99; offsets ≤ 0.8 m. Expect a pass. Apply no shift correction unless a systematic offset exceeds 1.0 m, and then report before applying.
3. **Narrow the roads to measured widths** (owner-approved gameplay change):
   - New `tools/city/measure_street_gaps.py`: for each road edge ≥ 6 m, cast rays ±40 m perpendicular from the midpoint against the LandsD footprints (all six sheets, 0.8× scaled); gap = nearest hit left + right; ignore edges where a side misses or the midpoint is inside a footprint. Aggregate by road name (n, median, p25, p75) into `docs/street_width_measurements.json`.
   - **Width rule per road name:** `new = clamp(median_gap − 3.6, floor, old)`, where 3.6 m = two 1.8 m pavements. **Never widen.** Floors: **6.4 m** two-way street (two 3.2 m lanes; the bus is ≈2.5 m wide); **12.0 m** on tram streets (Des Voeux). If a name has < 5 valid edges, or gap/old width > 1.3, or gap < 6 m (plaza, reclamation, ray artefact), keep `old`.
   - Expected results as a sanity check: Bonham Strand 13 → ≈6.5; Wing Lok 13 → 6.4; Des Voeux Road Central 23 → ≈12.5; Queen's Road Central 16 → ≈8.8; Hollywood Rd 13 → 6.4; Wellington/Aberdeen 11.5 → 6.4; Connaught Rd and outliers unchanged.
   - Store the result in `assets/map_data/street_widths.json` (by road name, with the measurement that justified it). `tools/import_map.py` reads it instead of its hard-coded table and regenerates `district.json`. **Centrelines, nodes, routes and the stops' position along the road do not change.** Stop bays are recomputed from the new width: bus fully inside the carriageway, kerb side, ≥ 0.3 m from the kerb (the current `width/2 − 3.1` offset would put a stop on the centreline of a 6.4 m street). Check what else derives from `width`: pavement strip (`width + 3.8`), markings, road collision, terrain flattening (`roads_union`), tram rails, AI/rival lanes.
   - Rebuild roads (`tools/build_city.gd`). Verify with the physical driving run (`tools/playtest.gd --policy=express --seed=20261113`) and the rival/tram behaviour. If it fails at the floors, raise them in 0.5 m steps and report to the owner. Commit `street_widths.json`, the measurements and before/after top-down captures.
4. **Select buildings.** Keep a footprint that intersects the bounds + 150 m. Ignore `INFRASTRUCTURE` and `TERRAIN(TB)` (inventory in §7).
5. **Group into blocks.** Connected components of footprints buffered ~2 m, minus the **new** carriageway corridors, split on a 100 m grid when wider than ~120 m; name `block_<gx>_<gz>` by centroid (stable). Expect ~60–120 blocks. Persist in `tools/source/city/blocks/<name>.json`.
6. **Build blocks (geometry only), generic and incremental.** In Blender background, per block: import each building's glTF, apply the conversion below, merge into **one mesh per block** (one material, vertex colour = stable per-building tint from the id so boundaries read), export `assets/city/blocks/<name>.glb`. Skip unchanged blocks; log time per block.
   - **Scale:** x/z × 0.8, y unchanged; place at the index's game (x, z).
   - **Base height:** terrain height (`height_grid.json`) at the midpoint of the road-facing edge, so the ground floor meets the pavement.
   - **Skirt:** extrude the clipped footprint down to `min(terrain over the footprint) − 0.5 m` (never less than 3.5 m). Do not edit the walls.
   - **Road clearance:** corridor = **new carriageway half-width + 0.3 m** only (no pavement, no extra margin). Bisect at the corridor boundary (open shells make volume booleans unreliable). Never nudge a building unless bisecting fails; record it. Every building that still loses > 15 % of its footprint is listed with its cause (junction fan, plaza, etc.).
   - **Normals:** recalculate outward; report buildings with open shells or flipped faces (report only; repair only if visibly broken in the clay render).
   - **Do not decimate.** Report triangles per block and in total.
7. **Assemble.** `assemble_city.gd` (rendering on) instances all blocks into `scenes/city/district_blocks.tscn` and creates `BuildingCollision` from the clipped footprints (§3.3). No distance culling of buildings (the skyline must read from far away); add visibility ranges/occluders only after a measured frame-time failure, and record it.
8. **Remove the legacy building pass.** `tools/build_city.gd` generates terrain, roads, markings, rails, flyovers and stop furniture **without buildings** and without anything attached to them (facade labels, AC, signs, roof clutter). Regenerate `scenes/district.tscn` (expect a few MB, down from 41 MB), delete `scripts/city_district.gd`, point `main.gd` at the building-free scene plus `district_blocks.tscn`. Keep non-building street furniture (stops, lamps, road signs) unless it intersects a block; list what was dropped in `docs/VALIDATION.md`.
9. **Review and scorecard** (§5, §6), then stop.

## 5. Clay review mode (geometry evidence)

Add `--city-clay` to the review/capture tooling: one matte grey material (vertex tint kept), **back-face culling on**, a **review-local** neutral `Environment` and light. It must not change the game's own lighting or looks A/B. Captures into `captures/city_geometry/` (git-ignored):

- Orthographic top-down per sheet, plus an overlay version with OSM footprints and the new road corridors, so alignment and trimming are visible.
- Oblique from the harbour (north) and from the hill side (south).
- Street level at all 12 stops, the Des Voeux tram spine, Hollywood Rd uphill, the Bonham/Wing Lok block (compare with `captures/landsd/westernmkt_oblique.png`).
- Close-ups of anything flagged by the scorecard.

Compose labelled boards with `tools/city/compose_review.py`.

## 6. Acceptance scorecard (write into `docs/VALIDATION.md`; report every line honestly)

| # | Check | Pass when |
|---|---|---|
| 1 | Sheets ingested | 6/6 indexed; counts per sheet; ids unique; seam duplicates listed |
| 2 | Projection | strong-match method (§4 step 2) per sheet, all within limits or marked margin/unvalidated |
| 3 | Street widths | `street_width_measurements.json` and `street_widths.json` committed; before/after widths per road name; nothing widened; floors respected |
| 4 | Building loss to roads | footprint area inside the new carriageway corridors **≤ 5 %** of total in-bounds footprint area; **≤ 60** buildings lose > 30 %, each listed with its cause; no building nudged without a record |
| 5 | Coverage | 100 % of in-bounds buildings built, or listed in `exceptions.json` with reasons |
| 6 | Heights | built height = surveyed height ± 1.5 m for every building |
| 7 | Ground contact | no floating gap (base above terrain at any footprint sample) after the skirt; buildings with skirt > 5 m listed |
| 8 | Stops and spawn | bus bays inside the new carriageways; ≥ 2.5 m clearance from any building at all 12 stops and the spawn |
| 9 | Collision | from clipped footprints, no convex-hull walls; test drives past a concave building and a courtyard |
| 10 | Landmarks | each landmark in `district.json` and each Tier A hero ([CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) §6) inside the bounds has a LandsD building within 15 m of its OSM position; heights listed, gaps reported |
| 11 | Mesh health | open shells, flipped faces, overlapping buildings counted (report) |
| 12 | Legacy removed | no legacy building geometry; `district.tscn` size before/after; dropped objects listed |
| 13 | Gameplay | `./tests/run_checks.sh` green; physical driving run reproduces the baseline in `docs/VALIDATION.md` (48 deliveries, 0 collisions, 0 recoveries) or differences are explained (route lengths do not change; narrower roads may) |
| 14 | Performance | triangles, draw calls, median and p95 frame time at the fixed shots, standalone build, Forward+; total GLB size, largest block. If 60 fps fails, apply the [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) §3 remedies in order and record each measurement |
| 15 | Reproducibility | `tools/city/build.sh` rebuilds everything from the committed zips; running it twice gives identical GLBs |

## 7. Notes

- **Seams and sheet edges:** handle in step 1 (done) and watch for them in the clay renders.
- **`INFRASTRUCTURE` meshes** (11 per sheet; flyovers, footbridges, up to 13k triangles each) are not built now. Put a table (id, bounding box in game coordinates, triangles, matching game flyover if any) in `docs/VALIDATION.md` for the owner.
- **`TERRAIN(TB)`** is a coarse regional tile with a 35 MB aerial JPG. Ignore.
- **Size and LFS:** report total committed GLB and zip sizes. If GLBs exceed ~200 MB or any block ~10 MB, tell the owner before committing. Extracted sheets stay git-ignored.
- A missing expected building (e.g. a landmark): check the clay render and the id lookup, report it, do not hand-model it.

## 8. Deliverables and stop gate

Commits (LFS for GLBs/zips): generic pipeline, new projection check, street-width measurement and widths, six-sheet blocks, assembled scene, legacy removal, tests, scorecard, `docs/CITY_GEOMETRY.md` (how to rebuild; what was dropped; what is deferred), README attribution for the LandsD data. Clay boards in `captures/city_geometry/`. **Then STOP** and show the owner the boards and the scorecard. Do not start facade, lighting or hero work.

## 9. Don'ts

Don't touch lighting, fog, sky, tonemap, shaders or the A/B looks. Don't add detail or props. Don't pre-emptively simplify. Don't edit LandsD walls. Don't widen any road, move any centreline, change the 0.8× scale or the stops' along-road positions. Don't download more data. Don't commit giant generated `.tscn` files. If a check fails, report it with the numbers next to the reference values and keep working on steps that do not depend on it. Don't claim a check passed without the number.
