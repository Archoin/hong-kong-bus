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
