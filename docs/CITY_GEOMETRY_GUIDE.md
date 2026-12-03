# City Geometry Rebuild (v3) — for Codex Astra

**Audience:** Codex Astra. **Status:** v3, 2026-11-19. **Replaces v2 entirely** (v1 and v2 live in git history only). **Owner decisions:** (1) geometry only: lighting, atmosphere, materials, facade detail, signs and props stay deferred. (2) **The surveyed buildings are the truth; the roads adapt to them** (2026-11-19). (3) **Scale is 1:1** (2026-12-02; replaces the 0.8× projection referenced in earlier versions). This guide takes priority over [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) wherever they disagree about roads, clearance or buildings.

> **Goal:** every in-bounds surveyed LandsD building appears in the game **whole and unmodified** (no cuts, no omissions, no nudges, no normal "repair"), and the roads, junctions, stop bays and rails are rebuilt to fit between them while the game stays drivable.

## 0. State after v2 and why v3 exists (owner review, 2026-11-19)

**Done and good, keep it:** six sheets indexed (3,526 ids), projection check on strong matches (all sheets pass; 7B/7D unvalidated margins), 117 grid-named blocks, exact convex collision partition, legacy building pass and adapter removed (`district.tscn` 41 MB → 0.26 MB), clay review mode, incremental reproducible Blender build (identical GLB hashes), performance (≈8 ms median, 2.45 M triangles).

**Broken, measured:**

1. **Broken faces everywhere.** The share of a view showing faces from behind (inside-out or open surfaces) is **1.5 %** for the raw survey and **21 %** for the v2 blocks at the same Hollywood Rd camera (Bonham aerial 3.5 % → 9.1 %, Central aerial 1.3 % → 5.8 %; `docs/city_backface_raw.json`, `docs/city_backface_glb.json`, reproduce with `tools/city/backface_audit_blender.py`). Causes, in order of impact:
   - `build_blocks.py` slices each building with `bisect_plane(..., clear_outer=True)` and **never caps the cut**. 908 of 1,810 in-bounds buildings (50 %) are cut; every cut opens the building and you see the insides of its far walls. Each building is also cut separately per convex cell.
   - `recalc_face_normals` **flips faces that were correct.** All 1,810 in-bounds raw buildings have outward winding (signed volume > 0), yet 23,562 faces were flipped; 87 buildings had > 5 % flipped and two small buildings were flipped completely (inside-out).
   - The survey itself is not watertight (≈1.5 % back-face share in raw): normal for this data, not something to fix now.
2. **Buildings lost anyway:** 7.7 % of footprint area is trimmed, 176 buildings lose > 30 %, 13 lose their height extrema, 11 are omitted entirely.
3. **Driving baseline fails:** 34 deliveries / 18 collisions / 8 recoveries (v2) versus 48 / 0 / 0. The bus catches surveyed corners and street edges because the road centrelines and junctions are still the OSM ones, only narrowed.
4. **My gates were too weak.** v2 made mesh health "report only" and froze the road centrelines. v3 reverses both.

## 1. Principle and scope

**Buildings are authoritative.** Never cut, trim, bisect, nudge, shrink, weld, repair or omit a surveyed building mesh. Roads (centreline offset, carriageway width, junction shapes), pavements, stop bays, rails, markings and terrain under roads adapt to the buildings. The only permitted difference between a building's **collision** and its **visual** is stated in §4.5.

| In scope | Out of scope (do not touch) |
|---|---|
| All LandsD buildings inside bounds (+ ~150 m), whole, from the committed zips | `Environment`, sky, fog, sun, shadows, tonemap, SSAO and any lighting; `city_look.gd` looks A/B; shaders |
| Refitting road centrelines, widths, junctions, stop bays, tram rails, markings and the terrain function under them | Facades, shopfronts, signs, AC units, props, roof clutter, scaffolding, decorative pavements, hand-modelled heroes |
| Back-face gate, clay and back-face review modes, scorecard | The 1:1 projection, graph topology and routes, bus/tram/rival behaviour and AI policy |
| Everything in the 1:1 projection, terrain snapping, skirts | Simplification (only if profiling demands it) |

The Phase 0 detail kit stays behind `--detail`, default off.

## 2. Inputs

Unchanged: six sheets in `tools/map_source/landsd/raw/` (Git LFS), indexes in `assets/map_data/landsd_<sheet>_index.json`, provenance in `tools/map_source/landsd/SOURCE.md`. **Download nothing else.** About 1,810 in-bounds buildings (2,550 with the 150 m margin).

## 3. Stage A — stop cutting (do first, commit on its own, then continue to Stage B)

Goal: **0 buildings cut, omitted or flipped**, back-face share back at the raw baseline. Visible overlaps onto roads are temporarily accepted and tabulated.

1. **`build_blocks.py`: remove the cut path.** No `bisect_plane`, no convex-cell copies, no `clear_outer`. Each building contributes its **source triangles as they are**. **Do not weld, do not `recalc_face_normals`, do not repair.** Keep the source winding. Compute the signed volume per building; flip a building's triangles only if it is negative (none are today) and log it. Report open/boundary edges from a throw-away copy, never from the exported mesh.
2. **Skirts:** one quad strip along the **full** footprint ring(s), bottom = `min(terrain over footprint) − 0.5 m` (≥ 3.5 m deep), as now but unclipped.
3. **Build the 11 omitted buildings** and drop the height-extrema failures (they disappear when nothing is cut). `exceptions.json` keeps only real exceptions.
4. **Collision:** per building, `full footprint − carriageway corridor` decomposed into convex pieces, exactly as now but computed in Godot/Python **only for collision**. The visual is never touched.
5. **Block grouping:** unchanged; but group using full footprints and the current road corridors.
6. **Back-face gate:** add `--city-backface` to the review tooling (debug spatial shader, `cull_disabled`, `ALBEDO = FRONT_FACING ? grey * COLOR : vec3(1.0, 0.05, 0.05)`), capture the three aerials plus all 12 stops, and re-run `tools/city/backface_audit_blender.py glb`. **Pass:** each aerial ≤ its raw baseline + 1 percentage point (Bonham 3.47, Hollywood 1.47, Central 1.26 → limits 4.47 / 2.47 / 2.26), and no stop view shows a large red wall (list any red patch > ~2 m²).
7. **Tabulate the overlaps** you have now allowed: per building, ground-level footprint area (see §4.1) inside the current carriageway corridor; top 30 with captures. This is Stage B's work list.
8. Commit Stage A. In your report give before/after back-face numbers and the overlap table, then **continue to Stage B**; do not wait.

## 4. Stage B — fit the roads to the buildings

### 4.1 Street void at ground level
Define each building's **ground-level footprint** as the top-down union of its triangles that have any vertex between `base + 0.5 m` and `base + 4.0 m`. Balconies, arcades, podium overhangs and upper floors above 4.5 m (above the bus) must **not** count; ground-level walls and columns do. The street void is the free space between ground-level footprints. Write `tools/city/fit_roads.py` (Shapely) and keep the measurements in `docs/street_fit_measurements.json`.

### 4.2 Measure per segment, smooth along the street
For every road edge, sample every ≈ 5 m. Cast perpendicular rays ±40 m against the ground-level footprints: `left`, `right`, `gap = left + right`, lateral centre offset `(left − right) / 2`. Discard misses and samples inside a footprint. Smooth along each street chain with a median filter over ≈ ±30 m (never across a junction node). Samples with no hit on either side (waterfront, plazas), or where the median gap is more than 1.3× the old width, keep the old width and offset 0.

### 4.3 Fit
- **Width:** `width = min(old, max(gap − 3.6, min(floor, gap − 0.6)))`. Preferred: gap minus two 1.8 m pavements. If that is below the floor, use the floor, but never more than the gap minus 0.6 m (0.3 m each side). Floors: 6.9 m two-way street (the v2 driving trial raised it from 6.4), 12 m tram streets. Never widen. Streets whose gap − 0.6 is below 5.0 m are listed as "tight" (probably alleys) and reported.
- **Offset:** shift the centreline laterally by the smoothed offset, ramped smoothly along the chain, `|offset| ≤ 4 m`. Report every edge moved more than 2 m.
- **Nodes:** keep node ids, edge ids and topology. A node's new position is the mean of the fitted positions of its incident edge ends, `|move| ≤ 4 m`.
- **Junctions:** carriageway junction polygon = union of the incident strips plus corner fillets, radius 3–8 m chosen from the ground-level building corners so the fillet stays inside the void. Replace the round-end hack used for wedges.

### 4.4 Everything that depends on the centreline moves with it
`tools/import_map.py` consumes `assets/map_data/street_fit.json` (per-edge width/offset, per-node position; replaces `street_widths.json` as the source, which stays as the per-name fallback) and regenerates `district.json`: edges, stops (along-road station unchanged, bay recomputed: bus fully inside the carriageway, kerb side, ≥ 0.3 m from the kerb), spawn, **tram route points and rails**, markings, pavement strips, the terrain-flattening corridor (`roads_union`), road collision and flyover ramps. Regenerate `height_grid.json` **before** rebuilding blocks, because building bases are sampled from it (moving a street by up to 4 m on a slope changes its terrain height); the incremental hashes will rebuild the affected blocks.

### 4.5 Collision may differ from the visual only here
Collision = full ground-level footprint minus the carriageway corridor, as in Stage A. At **junction corners only** the collision may be chamfered by up to **1.5 m** to give a minibus a swept path. Never chamfer or trim a straight wall. Every chamfer is listed (building id, corner, depth). Visuals are never touched.

### 4.6 Gameplay gate (hard)
`./tests/run_checks.sh` stays green and the physical driving run (`tools/playtest.gd --policy=express --seed=20261113`) must reproduce **48 deliveries / 0 collisions / 0 recoveries**. Levers, in this order, each recorded with its result: (1) fitting parameters (floor up to 8.0 m, fillet radii), (2) junction fillet shape, (3) corner collision chamfers (≤ 1.5 m), (4) stop and ask the owner. Do not edit the driver/controller policy to hide a regression, and do not cut a building.

## 5. Verification scorecard (write into `docs/VALIDATION.md`, report every line honestly with the number)

| # | Check | Pass when |
|---|---|---|
| 1 | Sheets, projection | unchanged from v2 (6/6; strong-match method; 7B/7D marked unvalidated) |
| 2 | **Building integrity** | every in-bounds surveyed building is present; output triangles per building = source triangles + skirt faces; **0 buildings cut, nudged, omitted or flipped**; heights equal surveyed ± 0.01 m |
| 3 | **Back-face share** | each fixed aerial ≤ raw baseline + 1 pp (see §3.6); stops 4, 5, 6 and the rest show no large red wall; both the Blender audit and the Godot debug mode reported |
| 4 | Normals | no recalculation anywhere; count of buildings with negative signed volume (expect 0); open-edge counts reported from copies |
| 5 | Road/building overlap | ground-level footprint area inside the carriageway corridors ≤ **0.5 %** of total; no building > 5 % overlapped; list the rest with cause (tight alley, plaza, etc.) |
| 6 | Road fit | graph topology identical (ids, node/edge counts); max centreline move ≤ 4 m (list > 2 m); every route length within ± 3 % of before; stop order and street assignment unchanged; tram route continuous; nothing widened; floors respected; "tight" streets listed |
| 7 | Stops and spawn | bays inside the new carriageways; ≥ 2.5 m from any ground-level footprint at all 12 stops and the spawn |
| 8 | Collision | full-footprint-based; chamfers only at junction corners, ≤ 1.5 m, all listed; physical probes pass |
| 9 | Landmarks | as v2; any gap reported, nothing hand-modelled |
| 10 | Gameplay | tests green; **48 / 0 / 0** driving baseline (or the lever used and the number) |
| 11 | Performance and size | triangles, draw calls, median/p95 at the fixed views; total GLB bytes and the largest block (v2: 218.9 MB, `block_6_4` 20.96 MB); report the change; identify what is in `block_6_4` (195 k triangles, 5 buildings) |
| 12 | Reproducibility | `tools/city/build.sh` rebuilds all from the committed zips; two runs give identical GLBs |

## 6. Review captures

Extend the clay mode and add the back-face mode (`--city-backface`). Into `captures/city_geometry/` (git-ignored): the three aerials plus 12 stops in clay and back-face modes; top-down overlays showing ground-level footprints, old versus new centrelines and corridors; Bonham/Wing Lok, Hollywood uphill, tram spine; close-ups of every chamfer, "tight" street and edge moved > 2 m. Compose labelled boards with `tools/city/compose_review.py`.

## 7. Deliverables and stop gate

Two reviewable commits (Stage A, Stage B) plus tests, scorecard, `docs/CITY_GEOMETRY.md` updated (how to rebuild, what changed, what is deferred) and the boards. **Then STOP** and show the owner the boards, the back-face numbers and the scorecard. Do not start facades, lighting or heroes.

## 8. Don'ts

Don't cut, trim, bisect, weld, recalculate normals on, nudge, shrink or omit a surveyed building. Don't hide a problem by switching the review material to culled or double-sided; the back-face share is the measure. Don't widen any road, change graph topology or the 1:1 scale, or edit the bus/driver policy to pass the driving run. Don't touch lighting, shaders or looks. Don't download more data. Don't simplify before measuring. Don't commit giant generated `.tscn` files. If a check fails, report it with the number next to the baseline and keep working on steps that do not depend on it.
