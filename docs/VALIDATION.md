# Real bus stops — 2026-12-03

The 12 stops were moved from hand-picked landmark coordinates to real Transport Department stop points (DATA.GOV.HK routes-and-fares GeoJSON; 71 franchised-bus and 30 green-minibus stops fall inside the map). Game names and zones are unchanged; each stop records its TD ID, bilingual name and routes in `district.json`.

| Game stop | TD stop | Road | Bay to real point |
|---|---|---|---:|
| Western Market | 3024 Western Market | Connaught Road West | 0.1 m |
| Macau Ferry Terminal | 1499 Macao Ferry | Connaught Road Central | 0.8 m |
| Waterfront Park | 12875 Western Fire Services Street | Connaught Road West | 1.3 m |
| Dried Seafood Street | 624 Ko Shing Street | Des Voeux Road West | 0.7 m |
| Bonham Strand | 323 Sheung Wan Civic Centre | Queen's Road Central | 4.0 m |
| Hollywood Road Park | 1507 Hollywood Road Park | Hollywood Road | 2.5 m |
| Cat Street / Lok Ku | 1508 Lok Ku Road | Hollywood Road | 1.1 m |
| Man Mo Temple | 1509 Man Mo Temple | Hollywood Road | 1.6 m |
| PMQ / Aberdeen St | 1511 Peel Street | Hollywood Road | 0.8 m |
| Central Market | 8001 Central Market | Des Voeux Road Central | 1.6 m |
| SoHo / Gage Street | 20003519 (green minibus) Queen's Road Central near Peel Street | Queen's Road Central | 0.4 m |
| Sheung Wan Station | 8010 Sheung Wan Station | Des Voeux Road Central | 0.0 m |

Results on the 1:1 map, same seed (`express/20261113`):

- Bays: 0 bay failures (PMQ failed before); every bay and the spawn ≥2.5 m from ground occupancy (minimum 2.61 m); every bus box inside the carriageway with 0.3 m kerb margin.
- Routes: 0 of 66 stop pairs beyond ±3% between baseline and fitted graphs (5 before). The check now uses the same stop points on both graphs.
- Rendered driving trial: **23 deliveries / 0 collisions / 0 recoveries**, 2,233 m driven (before: 30 / 23 / 10, 1,406 m). Headless fixed-60 run: 31 / 0 / 0. Fewer deliveries reflect longer real stop spacing; the 48 / 0 / 0 baseline was the 0.8× map.
- Tests: rules, gameplay systems, gameplay, city blocks and street-fit pass. Two test changes: the bay connector limit is now max(8 m, half the stop's road width + 0.5 m), since kerb bays on 20–26 m trunk roads are 8–11 m from the centreline; the accelerated full-shift test now steps trams, which previously stayed frozen and held rivals indefinitely. `test_city_collision` still fails with "Missing courtyard/concavity probes" (unchanged, unrelated to stops).
- Landmark audit unchanged at 3 distance failures; only the Dried Seafood stop-curb proxy entry moved with its stop.

## 6.9 m width floor removed — 2026-12-03 (owner decision)

`fit_roads.py` no longer has a `--floor` minimum width; non-tram streets take the measured gap minus two 1.8 m pavements, clamped to wall clearance. Tram streets keep 12 m. Streets below 6.9 m are no longer a failure gate.

- 259 of 2,481 non-tram segments narrowed (median 5.05 m), none widened; 6 centreline offsets changed (one-sided streets no longer shift to make room for the floor). Segments under 5 m: 251 (was 142). Narrowest: Burd Street 2.25 m; three Burd Street segments are now narrower than the 2.5 m bus.
- Full `tools/city/build.sh` rebuild: 43 blocks re-exported, 128 unchanged; all collision scenes reassembled. 0 collision/height/stop failures; 0 bay failures; 0 of 66 routes beyond ±3%.
- Driving trial `express/20261113`: headless 31 / 0 / 0, rendered 31 / 0 / 0 (its route stays on trunk roads, whose widths did not change).
- Tests: all suites pass except the unchanged `test_city_collision` courtyard-probe failure.

---

# City geometry v2 — review gate, 2026-11-19

The map has been rebuilt from six local LandsD sheets, with **2,539 surveyed buildings in 117 blocks**. This is a geometry review candidate. **Acceptance is not green:** road loss, surveyed height retention, several landmark anchors and the full-bus driving baseline still fail. No facade, hero, lighting, shader or atmosphere work was started.

## Acceptance scorecard

| # | Check | Measured result |
|---|---|---|
| 1 | Sheets ingested | **Pass:** 6/6, 3,526 unique IDs. Counts: 7B 809; 7D 301; 8A 762; 8B 168; 8C 710; 8D 776. One cross-sheet duplicate retained in the seam report and excluded from selection. |
| 2 | Projection | **Pass with unvalidated margins:** four main sheets meet n≥10, median distance≤2m and median vector≤1m; 7B/7D agree with their neighbours within 1m. Table below. No shifts applied. |
| 3 | Street widths | **Pass with documented driving trial:** 40/83 road names narrowed, none widened. Two-way minimum raised once from 6.4 to **6.9m** after the failed physical run, as allowed by step 3; tram floor 12m. Full measurements and per-name old/new widths below. |
| 4 | Building loss to roads | **Fail:** 7.686% (27066.7/352153.2m²), versus ≤5%. **176** in-bounds buildings lose >30%, versus ≤60; this includes fully covered exceptions. Every >15% case and intersecting road/cause is listed in `city_geometry_selection.json`. Zero nudges. |
| 5 | Coverage | **Accounted, with exceptions:** 2550 selected in bounds +150m; 2539 exported; 11 wholly inside road corridors listed in `exceptions.json`. 1821 surveyed footprints intersect playable bounds. Exceptions are omissions, not successful geometry retention. |
| 6 | Heights | **Fail:** 13 buildings exceed ±1.5m after clearance removes surveyed extrema. Every original/built height is in per-block manifests; failing IDs and values in `city_mesh_failures.json` and `exceptions.json`. |
| 7 | Ground contact | **Numeric pass:** foundation bottom ≤ minimum sampled terrain−0.5m and depth≥3.5m for every exported building. 18 skirts exceed 5m and are listed. Samples include footprint vertices and interior 2m grid points; margin terrain sampling clamps to the playable grid. This is not exhaustive visual proof for every corner. |
| 8 | Stops and spawn | **Pass numerically:** all 12 bays + spawn ≥2.5m from clipped survey. Bays reserve 1.05m from nominal kerb to a 2.5m-wide bus; 2.8m bay paint fits. Spawn pulled laterally inside the narrowed carriageway, along-road station retained. Stops' maximum along-road rounding drift 0.0080m. |
| 9 | Collision | **Pass for exact footprint coverage:** zero convex-partition mismatches or nonconvex pieces. 35,947 authored convex shapes preserve holes and concavities. Two 1m physical probes sweep through a surveyed concavity and Central Market courtyard without collision. Full-size bus traversability is separately limited by the failed driving result; the probe is not a bus driving test. |
| 10 | Landmarks | **Partial:** all five named `district.json` anchors have a survey footprint within 15m (table below). Tier A local OSM audit has 4 distance failures among 32 POI/outline anchors: Hollywood Road Park and three ferry POIs. Park gate/pavilions, MTR vent identity and seafood corner identity remain unvalidated; no substitutes hand-modelled. |
| 11 | Mesh health | **Reported:** 2525 open-shell source buildings; 34059 faces reoriented by normal recalculation; 938 overlapping footprint pairs >0.1m² (includes legitimate podium/tower stacking, not a 3D intersection test). Back-face-culling clay views reviewed; no blanket shell repair. |
| 12 | Legacy removed | **Pass:** old building pass, landmark replacements, fake boundary/Kowloon buildings and runtime adapter removed. `district.tscn`: 41,654,748 → 258,828 bytes; building instance scene 57,678 bytes. Meshes/collisions are external binary assets, not giant generated text. 220 intersecting furniture boxes/labels dropped with positions/sizes recorded. |
| 13 | Gameplay | **Automated checks pass (55,900 checks, zero failures); physical baseline fails.** 6.4m trial: 13 deliveries / 16 collisions / 8 recoveries. Final 6.9m trial with junction and bay fixes: **34 / 18 / 8**, versus **48 / 0 / 0**. Existing digital driver catches surveyed street corners and approaches. Rival fares: 1110 / 1684 / 931; trams still use the unchanged rail route. No routing/controller changes made to hide the regression. |
| 14 | Performance | **Pass on tested machine:** standalone macOS debug, Godot 4.6.1, Metal Forward+, M5 Pro, 1440×900. 35 fixed views, 30 warmup +60 timed frames each; median 7.799–8.307ms; worst p95 9.621ms. Exported triangles **2,445,835**. GLBs **218,890,648 bytes (208.8MiB)**; largest `block_6_4` **20,956,640 bytes**. Size thresholds exceeded and reported before commit. No simplification, auto LODs or distance culling. |
| 15 | Reproducibility | **Pass for GLBs:** all 117 SHA-256 hashes identical after forced second Blender export. Documented full pipeline also retains those hashes. Hashes include source glTF and buffers; unchanged blocks skip. Full local rebuild command and checks exercised. |

## Evidence and interpretation

The strong-match projection report changes when `import_map.py` regenerates its OSM comparison footprints using narrower roads. On the original widened-road dataset, 7B had only three matches and a 1.14m neighbour-offset difference; this historical discrepancy is recorded. On the regenerated dataset it has four matches and falls within the 1m margin rule. It remains **unvalidated**, not promoted to a validated sheet.

| Sheet | Indexed | Strong pairs | Median dx/dz (m) | Median distance (m) | Status |
|---|---:|---:|---|---:|---|
| 11-SW-7B | 809 | 4 | -0.926, -0.014 | 1.566 | margin sheet, insufficient evidence; unvalidated |
| 11-SW-7D | 301 | 4 | -0.772, 0.399 | 0.931 | margin sheet, insufficient evidence; unvalidated |
| 11-SW-8A | 762 | 206 | -0.294, -0.048 | 1.061 | validated |
| 11-SW-8B | 168 | 57 | -0.475, -0.356 | 1.237 | validated |
| 11-SW-8C | 710 | 81 | -0.661, -0.302 | 1.294 | validated |
| 11-SW-8D | 776 | 116 | -0.882, 0.276 | 1.380 | validated |

Road centrelines, graph nodes, tram route and terrain are byte-equivalent as JSON values to the previous map. Only lateral stop/spawn placement changed. See [network invariance](city_network_invariance.json). Round corridor ends close otherwise-untrimmed junction wedges; this increases reported loss slightly and avoids residual invisible corner walls.

| Road | Before (m) | After (m) | Samples | Median wall gap (m) |
|---|---:|---:|---:|---:|
| Aberdeen Street | 11.500 | 6.900 | 19 | 7.040 |
| Bonham Strand | 13.000 | 6.900 | 33 | 9.185 |
| Bonham Strand West | 11.500 | 6.900 | 13 | 8.054 |
| Bridges Street | 11.500 | 6.900 | 18 | 9.242 |
| Caine Road | 11.500 | 11.245 | 15 | 14.845 |
| Cleverly Street | 11.500 | 6.900 | 13 | 7.467 |
| Des Voeux Road Central | 23.000 | 12.492 | 105 | 16.092 |
| Des Voeux Road West | 23.000 | 12.145 | 38 | 15.745 |
| Gage Street | 11.500 | 6.900 | 10 | 9.312 |
| Harbour View Street | 11.500 | 7.761 | 7 | 11.361 |
| Hillier Street | 11.500 | 6.900 | 16 | 6.495 |
| Hollywood Road | 13.000 | 6.900 | 45 | 9.842 |
| Jervois Street | 13.000 | 6.900 | 21 | 8.493 |
| Jubilee Street | 11.500 | 6.900 | 12 | 9.072 |
| Kau U Fong | 11.500 | 7.318 | 8 | 10.918 |
| Ko Shing Street | 11.500 | 6.900 | 12 | 7.145 |
| Lok Ku Road | 11.500 | 9.986 | 12 | 13.586 |
| Lyndhurst Terrace | 11.500 | 7.262 | 14 | 10.862 |
| Mercer Street | 11.500 | 6.900 | 5 | 6.717 |
| Morrison Street | 11.500 | 10.414 | 12 | 14.014 |
| New Street | 11.500 | 6.900 | 10 | 6.669 |
| Peel Street | 11.500 | 6.900 | 12 | 6.286 |
| Po Yan Street | 11.500 | 6.900 | 7 | 9.060 |
| Possession Street | 11.500 | 8.141 | 5 | 11.741 |
| Pottinger Street | 11.500 | 6.900 | 10 | 8.037 |
| Queen Street | 11.500 | 7.156 | 7 | 10.756 |
| Queen Victoria Street | 11.500 | 6.900 | 10 | 9.596 |
| Queen's Road Central | 16.000 | 8.843 | 61 | 12.443 |
| Queen's Road West | 16.000 | 7.516 | 24 | 11.116 |
| Rumsey Street | 11.500 | 6.900 | 5 | 9.061 |
| Sai Street | 11.500 | 6.900 | 5 | 6.073 |
| Square Street | 11.500 | 6.900 | 9 | 6.043 |
| Stanley Street | 11.500 | 6.900 | 12 | 6.363 |
| Staunton Street | 11.500 | 6.900 | 15 | 10.228 |
| Sutherland Street | 11.500 | 6.900 | 8 | 6.889 |
| Tai Ping Shan Street | 11.500 | 6.900 | 12 | 7.032 |
| Tung Street | 11.500 | 6.900 | 5 | 7.117 |
| Wellington Street | 11.500 | 6.900 | 21 | 6.974 |
| Wilmer Street | 11.500 | 6.900 | 7 | 6.407 |
| Wing Lok Street | 13.000 | 6.900 | 43 | 8.197 |

Unchanged roads and rejected/outlier measurements are retained in [street_widths.json](../assets/map_data/street_widths.json) and [measurements](street_width_measurements.json). Further widening trades driving clearance against additional survey loss; it is not silently applied past the first documented 0.5m trial.

| Landmark | LandsD ID | Distance (m) | Survey height (m) |
|---|---|---:|---:|
| Western Market | B335321647401063C0 | 0.00 | 20.75 |
| The Center | B339821618801063C0 | 0.00 | 346.67 |
| PMQ | B336681604701063C0 | 0.00 | 33.27 |
| Man Mo Temple | B334991609102063C0 | 12.85 | 18.97 |
| Central Market | B340941615601063C0 | 2.39 | 23.54 |

All height failures, skirts over 5m, stop distances, overlapping footprint pairs and mesh counts: [geometry audit](city_geometry_audit.json). Per-shot triangles and draw calls: [performance](city_geometry_performance.json). Driving runs: [trial summary](city_driving_trials.json). Fully removed buildings and known height/size issues: [exceptions](../tools/source/city/exceptions.json). Furniture omissions: [dropped objects](city_dropped_furniture.json).

Raw committed ZIPs total **330,645,380 bytes**. The infrastructure inventory contains **110 local files** (more than the guide's approximate 11-per-sheet count); all are excluded from this building pass. [Full infrastructure table](city_infrastructure_inventory.json) records ID, sheet, game bounds, triangles and unresolved game-flyover matching. `TERRAIN(TB)` and aerial imagery were not used.

Review boards (git-ignored): `captures/city_geometry/overview_board.png`, `street_board.png`, `sheet_board.png`, `overlay_board.png`, `road_width_board.png`, and the complete 424-target `flags/` capture set with labelled boards. The ferry approach faces nearby surveyed structures; the camera record is retained rather than hiding that constrained approach. The fixed Hollywood camera was moved onto the road for a valid uphill view after its old coordinate landed inside the expanded survey.

Stop here for owner geometry/gameplay review. Facades, signs, roof detail, heroes, lighting and atmosphere remain deferred. Rebuild instructions: [CITY_GEOMETRY.md](CITY_GEOMETRY.md).

---

# Historical Phase 0 evidence (not current acceptance)

# Validation — Forward+ / Bonham review candidate

Updated **2026-11-17**, Godot **4.6.1**, Metal Forward+, Apple **M5 Pro**. The project and rebuilt `builds/Hong Kong Bus.app` now use Forward+. Historical Compatibility evidence is retained below and is not a claim about the current renderer.

## Current automated and physical checks

`tests/run_checks.sh` passes: **2 projection regressions**, **9,120 rules/graph checks**, **320 gameplay-system checks**, **23 scene-integration checks**, and **28,306 city checks** — **37,771 total**, zero failures. City checks cover resource existence, block placement within 5cm, surveyed-height tolerance, spawn/all-stop clearance and road-corridor overlap including Hollywood. Polygon intersection areas under 0.01m² are treated as numerical slivers; corridor subtraction reserves a 2m margin. Blender asserts actual per-building height before merging/export, while Godot validates the resulting manifest and instance placement.

The correctly projected block completed the rendered `tools/playtest.gd --policy=express --seed=20261113 --no-capture` run at fixed 60Hz: **48 deliveries, HK$1,432, silver, 2,131.30m, zero collisions, zero recoveries**. Evidence: `captures/city_v0/driving.json`. The resumed edits affect sign UVs/atlas appearance and trim-face filling, not the validated footprint collision or road data. The earlier unconstrained renderer-only run recorded 49 deliveries and one rival-bus collision near Man Mo; it is retained in `captures/city_v0/forward_plus/driving.json` and is not presented as the zero-collision run.

## Geometry and projection

- One block, **11 buildings**, **13,712 triangles**, **1,313,020-byte GLB**, three material slots; 77KB scene containing GLB references and footprint collision.
- No survey decimation. The final block needs no nudges. Roof clutter on 9/11 buildings, foundation skirts, initial shopfront/pavement details, original bilingual atlas signs, day/night material variants.
- Fixed an inherited indexer error: metres-per-degree already contain the 0.8 scale, so applying it again misplaced roots. Roads, stops, terrain and intended 0.8 projection are unchanged.
- Western Market anchor B335321647401063C0 overlaps **97.79%** of its named gameplay-adjusted OSM footprint, with **2.39m** centroid difference. This is alignment evidence, not cadastral precision.
- Polygon-overlap comparison across sheet 11-SW-8A: **427 matches / 762 survey buildings**, **297 distinct OSM footprints**, median absolute height difference **12.33m**, **57.6%** differ by more than 10m. Matches require ≥1m² overlap and ≥20% survey-footprint coverage. Many-to-one matches and road-adjusted OSM footprints limit interpretation; see `city_height_comparison.json`.
- A repeat export of the final GLB produced identical SHA-256: `01c0e5f38ef7576a957959ea0c7dec9b219b1bc9a742720620eca6e83835187a`.

## Standalone fixed-camera measurements

Measured in the release app at a 1440×900 viewport, all samples focused: 30 settling frames then 60 wall-clock frame-interval samples per shot. Both columns use Forward+; the legacy baseline preserves its original environment while the new scene uses its day preset. These numbers compare the complete candidate, not an isolated shader cost. Renderer-only before/after images are separately retained under `captures/city_v0/compatibility/` and `forward_plus/`.

| Shot | Legacy median / p95 ms | Candidate median / p95 ms | Legacy / candidate draw calls |
|---|---:|---:|---:|
| bonham | 12.407 / 24.482 | 8.391 / 18.354 | 360 / 369 |
| block | 8.347 / 8.649 | 8.395 / 8.942 | 301 / 317 |
| bonham_reverse | 8.324 / 8.924 | 8.340 / 8.940 | 349 / 342 |
| western | 8.376 / 8.696 | 8.339 / 9.157 | 381 / 389 |
| seafood | 8.338 / 8.479 | 8.328 / 8.598 | 349 / 362 |
| manmo | 8.323 / 8.659 | 8.341 / 8.991 | 313 / 313 |
| hollywood | 8.317 / 8.808 | 8.333 / 9.030 | 330 / 333 |
| tram | 8.394 / 8.801 | 8.330 / 9.186 | 328 / 328 |
| overview | 8.328 / 8.653 | 8.352 / 8.850 | 96 / 103 |

The steady shots cluster around **8.3–8.4ms** (~119–120fps). Both first Bonham shots show higher p95 intervals (candidate 18.354ms; legacy 24.482ms). These short samples do **not** certify stable 60fps throughout a full play session or prove a performance improvement. Candidate primitive counters range from 1.07M at overview to 5.29M at Bonham (whole rendered district, not GLB triangle count). A/B night/day measurements are in `captures/city_v0/performance.json`; no new expensive screen-space/GI/glow effects were enabled.

## Captures, packaging and remaining review

The release app completed its fixed-camera review without script/resource errors and passed `codesign --verify --deep --strict`. Matching 4.6.1 export templates were used. `git diff --check` and Python compilation also pass. The locally ad-hoc-signed build is not notarized for public distribution.

Review boards: `captures/city_v0/look_comparison.png` and `renderer_comparison.png`. The guide's Bonham photo link returned HTTP 429 on November 16 and remained inaccessible through the web tool on November 17. No fresh photograph-based score is claimed. Original §A research remains, with a separate local implementation checklist appended.

This is a **one-block review candidate, not complete Phase 0 art sign-off**. Blade signs, broader facade arrangements, separate prop-light/visibility control, occluders and further painterly polish remain. No additional blocks or landmark phases were started. See `CITY_PHASE0.md` for rebuild commands and the owner art-direction gate.

---

# Historical v0.2 validation (Compatibility)

Reviewed with Godot 4.6.1 and the OpenGL Compatibility renderer on this Apple M5 Pro Mac. The original v0.1 validation is retained in `tools/archive_v1/docs/VALIDATION.md`.

## Automated checks

`tests/run_checks.sh` passed with **9,120 rules/graph checks**, **320 gameplay-system checks**, and **23 scene-integration checks**. Coverage includes all 12 destinations and 132 directed stop pairs, capacity and fares, shared queues, dispatch quote/acceptance consistency, expiry and tips, settlement, physical acceleration/braking, bay service, pause, upgrades, save/load and replay. Integration rivals earned $1,073 / $1,262 / $624 across the complete shift.

`tools/capture_v2.gd` passed all eight UI checks on the final city: start, direct express selection, actual bay boarding, twelfth-stop selection, navigation/express separation, dispatch acceptance, resume and results-to-garage flow. Its results screen uses fixture scores, not a claimed driving outcome.

## Physical driving

Full 180-second local, express and dispatch runs used digital steering/throttle/brake input, physical motion and normal passenger service. They did not teleport the player or grant fares. Test-controller defects and the Hollywood building-clearance defect were corrected before comparison. Detailed evidence and revision distinctions are in [DRIVING.md](DRIVING.md) and `gameplay_experiments/physical_*.json`.

The rendered express run completed **48 deliveries, HK$1,432, silver**, with **zero collisions or recovery manoeuvres**, covering 2.13 km. Background drawing suspension made its engine FPS readings invalid as a rendering benchmark; no certified FPS claim is made.

Actual screenshots revealed occlusion at Western Market and Hollywood Road. The final generator now applies local scale before rotation, matching rendered boxes to collision shapes. The camera uses a sphere sweep plus a higher fallback. `tools/review_camera.gd` repeated 46 seconds of physical driving and captured both previously obstructed views; the bus and road are now visible in `captures/v2/camera_010_chase.png` and `camera_045_high.png`. These visual fixes leave the tested road/building collision geometry unchanged.

## Interpretation

The tests establish working systems and feasible driving routes, not subjective fun or optimal balance. Six-seed strategy simulations and three physical policies reveal different passenger completion, route choice and earnings tradeoffs. See [GAMEPLAY.md](GAMEPLAY.md) for hypotheses, rejected ideas and findings. Human review remains the next test of enjoyment and clarity.

The city uses real topology/footprints, widened roads, smoothed terrain and original stylized architecture. It is not a surveyed digital twin. Traffic and rivals use simplified yielding. The Jade Express remains a livery/stat variant of the same minibus model.

## Standalone build

Both the debug and final release app launched independently of the editor and rendered the enlarged city with the new gameplay HUD. Release `builds/Hong Kong Bus.app` reports version **0.2.0**, passed `codesign --verify --deep --strict`, and saved `v02_release_smoke.png` without script/resource errors. The release preview is copied to `captures/v2/release_smoke.png`. `git diff --check` also passed. The app is locally ad-hoc signed for review, not notarized for public distribution.

## Geometry v3 — Stage A (2026-11-19)

Restored 2,550 selected buildings (1,821 intersect bounds) in 117 blocks. No visual cuts, omissions, nudges, welding or normal recalculation. Source-coordinate signed volume: zero negative buildings, zero flipped faces. All source triangles retained plus full-footprint skirts; surveyed height tolerance 0.01 m passes. 1,840,555 exported triangles; 207,975,224 GLB bytes. Two full exports produced identical GLB hashes. All five Godot suites and Python projection checks pass. Exact collision partition audit: zero failures.

Fixed Blender back-face shares (v2 → Stage A; allowed maximum): Bonham 9.1% → 3.68% (4.47%); Hollywood 20.9% → 1.92% (2.47%); Central 5.8% → 1.32% (2.26%). All three numerical gates pass. Godot `--city-backface` captured all 12 stops and three aerials. The stop board still shows red base bands, most prominently PMQ (stop 9), Cat Street (7) and SoHo (11); their world-space patch areas are not measured, so the stop-view gate is NOT claimed passed. No large upper-storey red walls like v2 remain in these captures. All 2,550 un-welded source meshes have boundary edges, reported without modifying their topology.

Ground-level overlap: 2,142.994 m² / 24,504.211 m² = 8.7454%; 430 buildings exceed 5%. This FAILS the Stage B target (0.5% total, no building >5%). Full ranked list and top 30 are in `city_road_overlaps.json`. Ground footprints follow the specified triangle-band definition; empty footprints are listed explicitly. Restored visual intersections are expected at this stage. Driving is deferred to the road refit; no gameplay success is claimed.

Review board: `captures/city_geometry/backface_stops.png`; aerial board: `captures/city_geometry/backface_aerials.png`. Captures are git-ignored.

## Geometry v3 — Stage B review, 2026-11-20

**NOT ACCEPTED.** The whole-building restoration is retained, but the road fit fails gameplay, overlap, full-bus ferry-bay containment and the stop-view back-face gate. The guide §4.6 requires owner input after fitting parameters, junction shape and collision-corner chamfers have been tried. No bus/controller policy, graph topology, projection, source building geometry, art look or game lighting was changed. The separate review app is `builds/City Geometry Review.app`; the ordinary playable app was not overwritten.

| # | Gate | Measured result |
|---|---|---|
| 1 | Sheets / projection | Six committed sheets, 3,526 indexed IDs; unchanged projection and strong-match method. Four central sheets validated; 7B and 7D remain explicitly unvalidated margins. Projection uses the immutable pre-fit OSM reference so changing roads cannot change the reference evidence. |
| 2 | Building integrity | PASS: 2,550 selected unique buildings, including 1,821 intersecting bounds, in 117 blocks. Zero cuts, nudges, omitted selected buildings or flipped faces; every height within 0.01 m. Exported triangles equal source triangles plus skirts. |
| 3 | Back-face share | Blender aerials PASS: Bonham 3.70% ≤ 4.47%; Hollywood 1.92% ≤ 2.47%; Central 1.29% ≤ 2.26%. Godot aerial shares: 1.223%, 0.693%, 0.592% respectively (different renderer/scene coverage; not interchangeable with Blender). Stop-view gate remains OPEN/FAIL: PMQ 5.317%, SoHo 1.582%, Cat Street 0.375%, Hollywood Park 0.208% red pixels, mainly base bands. Red patches have not been measured in world-space m²; no claim that the 2 m² patch gate passes. All 12 stop images are retained. |
| 4 | Normals | PASS on preservation: zero negative source-coordinate signed volumes, zero reoriented faces, no welding or normal recalculation. All 2,550 un-welded source meshes report boundary edges; this includes disconnected source seams, not just physical holes. Diagnostics never alter exported geometry. |
| 5 | Road / building overlap | FAIL: 1952.640 / 24504.211 m² = 7.9686% (target ≤0.5%). 391 buildings exceed 5%. The prescribed vertex-height-band rule yields 658 empty ground footprints; these are explicitly listed. Full rankings and top 30 are in `city_road_overlaps.json`. |
| 6 | Road fit | PASS on graph/limits: 2477 nodes / 2558 edges, identities and topology unchanged; max node move 3.9991 m; 29 fitted offsets >2 m listed and captured. No widened edges. All 66 stop-pair route lengths within ±3%; maximum absolute change 0.0966%. Stop order and streets unchanged. Tram maximum consecutive step 7.991 m, continuous. Tight: Burd edge 1114 (gap 4.725 m), Staunton edges 2150/2151 (5.324 m). |
| 7 | Stops / spawn | Point clearance PASS: all 12 stops and spawn ≥2.5 m from ground occupancy, minimum 2.5238 m. Full bus plus 0.3 m kerb margin FAILS at Macau Ferry Terminal; 12/13 locations pass. No feasible lateral bay at its preserved station was found. |
| 8 | Collision | Exact ground-footprint-based convex partition audit: zero failures; two physical concavity/courtyard sweeps pass. Two listed convex junction-corner chamfers, each ≤1.5 m; straight walls are untouched. No collisions are invented where the prescribed ground-footprint rule returns empty occupancy. |
| 9 | Landmarks | Full visual footprints (not collision footprints) tested against 32 OSM anchors. 1 distance failure: Hollywood Road Park. Park subfeatures, station structures and seafood corner identity remain unvalidated; nothing hand-modelled. |
| 10 | Gameplay | Regression suites PASS: 8,980 rules, 320 systems, 23 gameplay, 33,350 city-block checks; two physical sweeps; four Python tests. Required driving FAILS: final rendered express seed 20261113 = **15 deliveries / 22 collisions / 13 recoveries**, versus 48 / 0 / 0. Every trial is below. |
| 11 | Performance / size | 1,840,555 GLB triangles; 207,976,452 bytes total (~208.0 MB vs v2 ~218.9 MB). Largest `block_6_4`: 23,322,968 bytes, 195,159 triangles, 5 survey buildings. Standalone, 31 fixed clay views: median of view medians 8.331 ms; maximum view p95 15.648 ms; 152–500 draw calls; 3,731,547–15,905,683 rendered primitives including scene/shadow passes. All 31/31 views were focused; every measured view p95 was below 16.67 ms. This is fixed-view performance, not a guarantee for every gameplay situation. |
| 12 | Reproducibility | PASS: `CITY_PYTHON=/private/tmp/hkbus-city-venv/bin/python tools/city/build.sh` completes from the six committed ZIPs without downloads. A subsequent forced Blender export yields identical hashes for all 117 GLBs. Small scenes retained: district ~266 KiB, block assembly ~56 KiB. |

### Driving levers, in required order

| Trial | Deliveries | Collisions | Recoveries |
|---|---:|---:|---:|
| initial_fit (headless fixed-fps 60) | 10 | 12 | 6 |
| floor_8 (headless fixed-fps 60) | 16 | 22 | 14 |
| void_fillets (headless fixed-fps 60) | 16 | 26 | 15 |
| two_1.5m_chamfers (headless fixed-fps 60) | 10 | 44 | 25 |
| rendered_before_surface_correction (rendered, documented command, default timing) | 21 | 19 | 13 |
| final_rendered_2m_surfaces (rendered, documented command, default timing) | 15 | 22 | 13 |

The initial fit used a 6.9 m floor. The 8 m trial also corrected chain-sample orientation and lateral bay clearance. The void-fillet trial extended junction fill through available street void within the 8 m limit. The chamfer trial also enforced full-bus bay containment where feasible. These are cumulative implementation trials, not isolated causal comparisons. Headless runs used fixed 60 fps; the final rendered run used the guide's documented command and default timing. Full contact records are in `city_driving_trials.json`. A final independent correctness fix matched terrain collision/render cells and road strips to the 2m height field, corrected junction winding to match existing roads, and subdivided junction triangles before terrain draping. This removed terrain protrusions visible in the initial boards; it did not change fitting constraints or driver policy. The corrected road bake, regression suites, export, focused performance capture and rendered driving run were repeated. GLBs and their reproducibility hashes were unaffected.

`block_6_4` is dominated by survey building **B344751569101063C0** (177,857 source triangles). Its other buildings are B344201571001063C0 (1,742), B344201582001063C0 (4,673), B344281572002063C0 (6,669), and B344861581201063C0 (306). No human-readable building identity is established for the heavy mesh. No simplification was performed.

Review boards (git-ignored): `captures/city_geometry/clay_aerials.png`, `street_board.png`, `backface_aerials.png`, `backface_stops.png`, `raw_vs_export.png`, `street_fit_overview.png`, every `street_fit_edge_*.png` and `chamfer_*.png`, `terrain_surface_comparison.png`, and the three `overlaps/board_*.png` boards. Numerical reports are committed, including standalone per-view performance and Godot back-face shares.

**Owner decision needed:** revise ground-occupancy extraction (the current literal vertex-band rule leaves 658 empty footprints) and/or permit local longitudinal stop-bay adjustments. Buildings remain authoritative. Further road/stop constraint changes require the owner decision specified by §4.6; facade and lighting phases remain deferred.

## Road shards and headroom cut — 2026-12-03

A full-district camera tour (`tools/city_tour.gd`, 8.5 km of streets plus an aerial orbit; record with `--always-on-top` or the window stops drawing) showed three kinds of broken triangles at the road:

- **Road surface shards.** Carriageway, pavement and junction layers were triangulated separately from the 2 m terrain grid, so they disagreed by up to 0.49 m and poked through each other. `tools/build_city.gd` now drapes every overlay polygon onto the terrain cell triangles exactly (`drape()`), with fixed lifts per layer.
- **Skirts standing in the road.** Below-ground skirts used the full footprint, which included overhangs and decks. They now use `clipped_geometry` (ground footprint minus carriageway, the collision shape). 234 buildings were affected.
- **Buildings inside the vehicle envelope.** Each building sits at one base height, so on slopes some of its parts end up inside the road. `tools/city/headroom_cuts.py` removes survey surface only inside *carriageway × below road + 5.1 m* (Hong Kong minimum headroom). It closes the cut with a two-sided soffit and a kerb-line fascia; there is no fascia where a footprint outline crosses the street. The cuts touch 224 buildings: 4,435 of the source triangles are replaced by their remainders plus caps. The record per building is in `docs/city_headroom_cuts.json` and in the block manifests (`headroom_cut`). `test_city_blocks.gd` and `test_street_fit.py` check the triangle accounting.

Building surface between road + 0.3 m and road + 5.1 m, sampled every 0.5 m over the carriageway:

| | buildings | area |
|---|---|---|
| before | 100 | 901.5 m² |
| after | 4 | 1.0 m² (single kerb-edge samples) |

Express playtest (seed 20261113): 0 bumps, 0 recoveries. All other checks pass except the known `test_city_collision` courtyard/concavity probe gate.
