# City Geometry Rebuild — next step for Codex Astra

**Audience:** Codex Astra. **Owner decision (2026-11-17):** focus **only on building geometry** at this stage. **Lighting, atmosphere, materials, facade detail, signs and props are deferred.** This guide is the current milestone and takes priority over the phase order in [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) (which stays the long-term reference: rules, Blender/Godot specs, Don'ts).

> **Goal:** replace *every* legacy OSM-extruded building with the surveyed Lands Department (LandsD) meshes, placed correctly on the existing roads and terrain, with proof by numbers and clay renders that the massing is right. No look work.

## 1. In scope / out of scope

| In scope | Out of scope (do not touch) |
|---|---|
| All LandsD buildings inside the playable bounds (+ ~150 m margin), built from the downloaded sheets, **meshes unmodified** except road clearance and foundation skirts | `Environment`, sky, fog, sun, shadows, tonemap, SSAO and any other lighting setting; `city_look.gd` look A/B; shaders |
| Scale 0.8× horizontal, terrain snapping, road clearance, collision from footprints | Facade detail, shopfronts, signs, AC units, props, roof clutter, scaffolding, pavements, heroes' hand work |
| Removing the legacy building pass and its 41 MB scene content | Roads, rails, stops, routing, `D.road_height`, trams, buses (unchanged: [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) rule 1) |
| Verification scorecard, clay review renders, performance numbers | Simplification (only if the profiler demands it, [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) §3) |

The Phase 0 detail kit in `tools/city/build_blocks.py` (roof huts, shopfronts, AC, pavers, props) is **kept in the repo but switched off** (`--detail` flag, default off) so the six-sheet build is pure geometry. Bonham will therefore look plainer than the Phase 0 slice. That is expected; the detail layer returns on top of correct geometry later.

## 2. Inputs

Sheets are 1:1000 LandsD glTF sheets (≈750 × 600 m real, ≈600 × 480 m in game coordinates). Ranges below are in **game** coordinates (x east, z south); the playable bounds are x −560…560, z −330…330.

| Sheet | Game x | Game z | Role | Status |
|---|---|---|---|---|
| `11-SW-8A` | −522…78 | −383…99 | NW: Western Market, Bonham, Wing Lok, waterfront | in repo (Phase 0) |
| `11-SW-8B` | 77…677 | −383…99 | NE: Central waterfront | fetched 2026-11-17 |
| `11-SW-8C` | −522…78 | 99…582 | SW: Hollywood Rd, Cat St, Man Mo, PMQ hill | fetched 2026-11-17 |
| `11-SW-8D` | 78…677 | 99…582 | SE: Central, SoHo slopes | fetched 2026-11-17 |
| `11-SW-7B`, `11-SW-7D` | −1122…−522 | −383…582 | **West margin only:** just a ≈38 m strip lies inside the bounds; otherwise backdrop (Sai Ying Pun) | fetched 2026-11-17 |

Together the six zips hold 3,526 building glTFs (8A 762, 8B 168, 8C 710, 8D 776, 7B 809, 7D 301); 8B is mostly harbour, and 7B/7D are mostly outside the bounds, so expect far fewer buildings inside the bounds than in the zips. Zips: `tools/map_source/landsd/raw/<sheet>_GLTF0.zip` (Git LFS). `tools/city/fetch_landsd.sh` fetched them politely (one at a time, resumable). **Do not download anything else.** Provenance and SHA-256 per sheet: `tools/map_source/landsd/SOURCE.md`.

## 3. What Phase 0 built and what must change

Read these first: `tools/city/{landsd_index.py,landsd_to_blender.py,export_blocks.py,build_blocks.py,assemble_city.gd,build.sh}`, `scripts/city_district.gd`, `tests/test_city_blocks.gd`, `docs/CITY_PHASE0.md`. Known limitations to fix (each found in review):

1. **Hard-coded to one block / one sheet.** `build.sh`, `export_blocks.py` (a fixed x/z window around Bonham) and `build_blocks.py` (reads `bonham.json`) must become sheet- and block-generic.
2. **Collision uses the convex hull** of each footprint (`export_blocks.py` writes `footprint = convex_hull`; `assemble_city.gd` builds prisms from it). Concave buildings (L-shapes, courtyards, podium + tower) get invisible walls. Collision must come from the **actual road-clipped footprint**, decomposed into convex pieces (`Geometry2D.decompose_polygon_in_convex` or ear-clipped prisms), with per-piece height.
3. **One height sample per building.** `build_blocks.py` snaps the whole building to the terrain height at its root point with a fixed 3.5 m skirt. On slopes (Hollywood, Cat St, Mid-Levels) that leaves either floating corners or buried storeys. See §4 step 5.
4. **`city_atlas.gdshader` uses `cull_disabled`.** That hides flipped normals and open shells. Geometry review must use back-face culling (§5).
5. **Legacy adapter** `scripts/city_district.gd` loads the 41 MB legacy scene and filters triangles at startup. It was explicitly transitional. This milestone deletes it (§4 step 7).
6. **Everything in one `city_index.json` with inline footprints.** At full scale split it: a small top-level index plus one JSON per block (`assets/city/blocks/<name>.json`).
7. **Failure handling.** `build_blocks.py` raises on the first building whose height changed. With ~4,000 buildings, collect all failures into a report and stop only on *unexplained* ones; known exceptions live in `tools/source/city/exceptions.json` with a one-line reason each.

## 4. Steps (in order; each ends with `./tests/run_checks.sh` green and a commit)

1. **Extract and index all sheets.** Make `landsd_index.py` take a list of sheets (or `--all`); write `assets/map_data/landsd_<sheet>_index.json` for each. Assert **globally unique building ids** across sheets; report duplicates and buildings split at sheet seams (same footprint/overlap > 50 % in two sheets): keep one, record which.
2. **Validate the projection per sheet** before building anything. For each sheet, compute the median centroid offset and polygon-overlap of LandsD footprints against OSM footprints (reuse the method behind `docs/city_height_comparison.json`). The HK80→WGS84 conversion is a constant-shift approximation validated only on 8A (≈0.5–1 m residual). Report per-sheet offsets; if any sheet's median offset exceeds 3 m, stop and report instead of fixing silently.
3. **Select buildings.** Keep a building if its footprint intersects the playable bounds + 150 m. Ignore `INFRASTRUCTURE` and `TERRAIN(TB)` (see §7 for the infrastructure inventory).
4. **Group into blocks.** Connected components of footprints buffered ~2 m, minus the widened road corridors, split on a 100 m grid when wider than ~120 m; name `block_<gx>_<gz>` by centroid, stable across rebuilds. Expect ~60–120 blocks. Persist the grouping in `tools/source/city/blocks/<name>.json`.
5. **Build blocks (geometry only), generic and incremental.** For every block, in Blender background: import each building's glTF, apply the conversion below, merge into **one mesh per block** (one material: vertex colour = a stable per-building tint from the id so building boundaries are readable), export `assets/city/blocks/<name>.glb`. Skip blocks whose inputs are unchanged. Log time per block.
   - **Scale:** x/z × 0.8, y unchanged; place at game (x, z) from the index.
   - **Base height:** use the terrain height (`height_grid.json`, from `D.road_height`) at the **midpoint of the road-facing edge**, so the ground floor meets the pavement. Do not use the single root sample.
   - **Skirt:** extrude the *clipped footprint* down to `min(terrain over the footprint) − 0.5 m` (never less than 3.5 m). Do not edit the walls.
   - **Road clearance:** keep Phase 0's rule: bisect at road-corridor boundaries (open shells make volume booleans unreliable), never move or shrink roads. Nudge a whole building out only if bisecting fails, and record it.
   - **Normals:** recalculate outward; report count of buildings with open shells or flipped faces (report only; do not repair unless the building is visibly broken in the clay render).
   - **Do not decimate.** Report triangles per block and in total.
6. **Assemble.** `assemble_city.gd` (rendering on) instances all blocks into `scenes/city/district_blocks.tscn` and creates `BuildingCollision` from the clipped footprints (limitation 2). No distance culling of buildings in this milestone (skyline must read from far away); add `visibility_range` or occluders only if a measured frame-time failure requires it, and record it.
7. **Remove the legacy building pass.** Change `tools/build_city.gd` so it generates terrain, roads, markings, rails, bridges/flyovers and stop furniture **without buildings** and without anything attached to legacy buildings (facade labels, AC, signs, roof clutter). Regenerate `scenes/district.tscn` (expect it to shrink from 41 MB to a few MB), delete `scripts/city_district.gd`, point `main.gd` at the building-free scene plus `district_blocks.tscn`. Keep non-building street furniture (stops, lamps, road signs) unless it intersects a block, and list what was dropped in `docs/VALIDATION.md`.
8. **Review and scorecard** (§5, §6), then stop.

## 5. Clay review mode (geometry evidence)

Add `--city-clay` to the existing review/capture tooling. It overrides materials with one matte grey (vertex tint kept), **back-face culling on**, and uses a **review-local** neutral `Environment` and light. It must not change the game's own lighting or look A/B. Fixed captures into `captures/city_geometry/` (git-ignored, like `captures/city_v0/`):

- Top-down (orthographic) per sheet, with OSM roads and building footprints drawn as an overlay version, so alignment errors are visible.
- Oblique from the harbour (north) for the whole skyline; the same from the south (hill side).
- Street-level at all 12 stops, along the Des Voeux tram spine, Hollywood Rd uphill, and the Bonham/Wing Lok block (compare with `captures/landsd/westernmkt_oblique.png`, the raw data preview).
- Close-ups of anything the scorecard flags (floating corners, intrusions, seams between sheets).

Compose labelled boards with `tools/city/compose_review.py`.

## 6. Acceptance scorecard (write it into `docs/VALIDATION.md`; report every line honestly)

| # | Check | Pass when |
|---|---|---|
| 1 | Sheets ingested | 6/6 sheets indexed; building counts per sheet listed; ids unique (duplicates/seams reported) |
| 2 | Projection per sheet | median OSM-overlap/offset per sheet reported; all ≤ 3 m, else stop and report |
| 3 | Coverage | 100 % of buildings in bounds + margin are built, or listed in `exceptions.json` with reasons |
| 4 | Heights | built height = surveyed height ± 1.5 m for every building |
| 5 | Ground contact | per building, max floating gap (base above terrain at any footprint sample) = 0 after the skirt; list buildings whose skirt exceeded 5 m (steep sites) |
| 6 | Road clearance | no building geometry or collision intrudes any road corridor (Hollywood regression at (−266, 32)); trimmed area and nudged buildings listed |
| 7 | Stops and spawn | ≥ 2.5 m clearance at all 12 stops and the bus spawn |
| 8 | Collision | built from clipped footprints; no convex-hull walls; a test that drives past a concave building and a courtyard |
| 9 | Landmarks | each landmark in `district.json` (Western Market, The Center, PMQ, Man Mo Temple, Central Market) and each Tier A hero in [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) §6 that lies inside the bounds has a LandsD building within 15 m of its OSM position; heights listed, any gap reported |
| 10 | Mesh health | counts of open shells, flipped faces, duplicate/overlapping buildings (report; overlaps between podium and tower parts are expected) |
| 11 | Legacy removed | no legacy building geometry left; `district.tscn` size before/after; list of dropped legacy objects |
| 12 | Gameplay unchanged | `./tests/run_checks.sh` green; physical driving run (`tools/playtest.gd --policy=express --seed=20261113`) reproduces the baseline in `docs/VALIDATION.md` (48 deliveries, 0 collisions, 0 recoveries) or differences are explained |
| 13 | Performance | triangles, draw calls, median and p95 frame time at the fixed shots, standalone build, Forward+; total GLB size and the largest block. If 60 fps fails, apply the §3 remedies in [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) in order and record the measurement that justified each |
| 14 | Reproducibility | one command (`tools/city/build.sh`) rebuilds everything from the committed zips; running it twice gives identical GLBs |

## 7. Notes and optional inventory

- **Seams and sheet edges:** sheets can cut buildings or contain a building twice. Handle in step 1; do not hide it.
- **`INFRASTRUCTURE` meshes** (11 per sheet; e.g. flyovers, footbridges; up to 13k triangles each): not built in this milestone. Produce a small table (id, bounding box in game coordinates, triangles, matching game flyover if any) in `docs/VALIDATION.md` so the owner can decide later.
- **`TERRAIN(TB)`** is a regional tile (≈176k triangles, 35 MB aerial JPG, coarse spacing). Ignore for now.
- **Size and LFS:** report the total size of committed GLBs and zips. If GLBs total more than ~200 MB or any block exceeds ~10 MB, tell the owner before committing (LFS quota). The extracted sheets stay git-ignored.
- **Do not simplify** meshes pre-emptively. Do not change the 0.8× scale. Do not move roads or stops.
- Missing a building you expect (e.g. a landmark)? Check the clay render and the id lookup first; report the gap instead of hand-modelling it.

## 8. Deliverables and stop gate

Commits (LFS for GLBs/zips): generic pipeline, six-sheet blocks, assembled scene, legacy removal, tests, scorecard in `docs/VALIDATION.md`, clay boards in `captures/city_geometry/`, a short `docs/CITY_GEOMETRY.md` (how to rebuild; what was dropped; what is deferred), README attribution line for the LandsD data. **Then STOP** and show the owner the clay boards and the scorecard. The owner decides the next milestone (facade/detail layer, lighting, heroes). Do not start it.

## 9. Don'ts

Don't touch lighting, fog, sky, tonemap, shaders or the A/B looks. Don't add detail or props. Don't simplify before measuring. Don't edit the LandsD walls. Don't move roads. Don't download more data or re-download what is in the repo. Don't commit giant generated `.tscn` files. Don't claim a check passed without the number.
