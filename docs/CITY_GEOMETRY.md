# Surveyed city geometry v3 — review candidate

The map now uses all six locally committed Lands Department sheets. Buildings intersecting the playable rectangle plus 150m are assigned to 117 stable grid-named blocks. No new data was downloaded. See `VALIDATION.md` for acceptance failures; the rebuilt map is a review candidate, not an assertion that every gate passed.

## Rebuild

Use Python with `tools/city/requirements.txt`, Blender 5.2.2 LTS and Godot 4.6.1:

```sh
CITY_PYTHON=/path/to/venv/bin/python tools/city/build.sh
```

The script extracts/indexes committed ZIPs, checks strong IoU projection matches, fits streets against ground-level survey occupancy, regenerates map/stop constants, samples terrain, selects blocks, exports GLBs, imports assets, bakes roads, assembles collision, audits geometry and runs tests. Known projection exceptions are explicit in `tools/source/city/exceptions.json`; unexplained projection failures stop the build. Geometry acceptance failures are collected in `docs/city_geometry_audit.json` and `docs/city_mesh_failures.json`.

Block manifests live in `tools/source/city/blocks/`; compact runtime index in `assets/city/city_index.json`; per-block evidence in `assets/city/manifests/`. GLBs contain one mesh and one rough vertex-colour material. Horizontal and vertical scale are both 1:1 (real metres; owner decision 2026-12-02, previously 0.8× horizontal). Terrain height comes from the road-facing boundary midpoint. Foundations reach the minimum sampled terrain minus 0.5m or 3.5m below the base, whichever is deeper. Survey source triangles and winding are preserved, with no cutting, welding or normal recalculation. No mesh simplification, automatic Godot LODs or building-distance culling is enabled.

Carriageways are flat-ended incident strips with junction fillets clipped to the measured street void. Collision is ground-level survey occupancy minus the carriageway plus 0.3m clearance, with only the enumerated convex junction corners chamfered by at most 1.5m. Exact convex partitions preserve holes and concave courtyards. Adjacent triangles merge only when their union is convex. Partitions affect Godot collision only. Buildings fully covered by a corridor remain visually present with empty collision. Full footprint rings define skirts independently of collision.

Incremental hashes include exporter code, the complete block manifest, source glTF and binary buffers. Unchanged blocks are skipped. Force a fresh geometry build with:

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 --python tools/city/build_blocks.py -- --force
```

The old detail kit remains behind `--detail`, default off. It is retained for Phase 0 reference only; running it intentionally exports the old Bonham detail slice and replaces the runtime index, so rerun the normal pipeline afterwards.

## Review

```sh
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/capture_city_compare.gd -- --city-clay --city-output=/absolute/path/to/captures/city_geometry
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/capture_city_compare.gd -- --city-clay --city-flags --city-output=/absolute/path/to/captures/city_geometry/flags
python tools/city/geometry_boards.py
python tools/city/compose_review.py --city-clay
```

Clay mode uses a local neutral environment and back-face-culled matte material, retaining building tints. It does not edit game environments, shaders or looks A/B. Shots cover all 12 stops, six sheets, Bonham/Wing Lok, Hollywood, the tram spine and harbour/hill obliques. Top-down overlay boards show survey outlines, OSM footprints and road clearance. The flags pass captures reported road overlaps and deep foundations; the compositor groups these into labelled boards under `flags/`. Captures are git-ignored.

The macOS export preset includes per-block JSON and binary resources. Standalone capture uses `--city-review --city-clay --city-output=...`.

## Removed and deferred

Removed the legacy OSM building pass, hand-modelled landmark replacements, fake boundary/Kowloon buildings, building-attached facade/roof detail, and startup triangle-filter adapter `city_district.gd`. Terrain, roads, markings, rails, flyovers, boundary collision and nonintersecting street furniture remain. Objects dropped for survey intersection are enumerated in `docs/city_dropped_furniture.json`.

Infrastructure and terrain survey meshes are not imported as buildings. `docs/city_infrastructure_inventory.json` records infrastructure IDs, bounds and triangle counts. Facades, materials/look development, signs, roof clutter and hero modelling remain deferred at the geometry review gate.

Use `--city-backface` instead of `--city-clay` for an uncensored red back-face debug pass. Compose with `python tools/city/compose_review.py --city-backface`. Blender metric: `Blender --background --python tools/city/backface_audit_blender.py -- glb`. Ground overlap table: `python tools/city/road_overlaps.py`. Stage B remains unaccepted until the gameplay, overlap and bay gates pass.

## Road fitting and explicit limits

`tools/source/city/road_baseline.json` is the immutable pre-fit graph. `fit_roads.py` samples perpendicular 40m rays about every 5m, smooths within same-street degree-two chains without crossing junctions, caps offsets at 4m, and averages incident endpoints into shared nodes. `assets/map_data/street_fit.json` supplies per-edge widths and node positions to the importer. The original per-name widths remain the fallback. Current settings: `--fillet-shape=void`; never wider than the baseline. There is no general minimum width (the 6.9 m two-way floor was removed 2026-12-03, owner decision): every street takes its measured gap minus two 1.8 m pavements, clamped to wall clearance. Only tram streets keep a 12 m minimum. The guide's ground-band triangle rule returns empty occupancy for 658 buildings; these are listed, not silently replaced with upper-storey outlines.

Stops are real Transport Department stops (2026-12-03; IDs in the `sites` table of `tools/import_map.py`, data in `tools/map_source/td_stops/`). Each real stop point snaps to the fitted carriageway of its named road; the travel direction keeps the real stop's kerb on the driver's left, and the bay takes the kerb lane, sliding up to ±10m if clearance requires. `validate_street_fit.py` requires every bay within 5m of its real stop point and measures route deltas with the same stop points on the baseline and fitted graphs. The spawn sits 20m behind stop 1 on the same road and kerb lane. Rails retain their original lateral offset and inherit local road displacement. The terrain field is resampled at 2m with carriageway flattening and a 2.4m shoulder blend; `height_grid.json` is regenerated before building bases. Terrain collision/render meshes, road strips and subdivided junction triangles use 2m sampling; this prevents the old 8m terrain mesh from protruding through fitted roads. Curb markings and road collision are baked from the same fitted data. Survey geometry remains intact. Flyover ramp endpoints inherit the local road displacement, fading back to the source alignment over 50m.

## Ground, driving heights and lanes since 2026-12-23

The paragraph above describes the old ground, which is deleted (tag `city-before-ground-purge`). The land and streets are now the survey tiles in `assets/city/ground/`, loaded by `scripts/city_ground.gd`. Their collision is a 0.5 m height field per tile, written by `tools/build_city.gd`. The project uses **Jolt Physics**: under Godot Physics the bus sank through that field in many places along the route. `tests/test_drive_route.gd` drives the real bus between all twelve race stops and fails if it falls, sticks or leaves the floor.

`tools/city/road_heights.py` copies the tile heights to everything that needs one. `tools/city/lane_nudge.py` writes `assets/map_data/lane_nudge.bin`: many OpenStreetMap road lines run beside the surveyed carriageway, so `D.lane_route()` moves its points onto the real road. The road network itself is unchanged.

## Pedder Street Underpass

Connaught Road Central dips under Pedder Street (OSM `tunnel=yes`, which the importer drops). `tools/city/underpass.py` runs after `import_map.py`: from the OSM centrelines, which match the surveyed trench to about a metre, it lays out a median line, replaces the four OSM ramp edges with two 2-lane carriageways flagged `underpass` (4.6 m either side of the median) through the covered box, and writes `assets/map_data/underpass.json`. `road_heights.py` (it replaced `grade_roads.py` on 2026-12-23) skips those edges, fills the surveyed trench to street level, and then fits the floor profile: street level 4 m inside each ramp end, smooth vertical curves, and a level floor 5 m under the lowest point of the deck (−2.04 m PD). `build_city.gd` builds the structure exactly rather than on the 2 m grid: open ramps between cast concrete walls with parapets, a median barrier from 12 m inside each mouth, portal headwalls, two tiled bores divided by a central wall, and ceiling lights. Ground and draped overlays are clipped to the ramps. The terrain collider has a hole over the whole underpass, closed by the structure's own collider and by a lip of street surface over the covered box. `export_blocks.py` keeps foundation skirts of survey buildings on the deck above the tunnel ceiling. `validate_street_fit.py` compares the street network without the underpass edges and the ramps they replace.

Two applied trial collision chamfers are recorded in `tools/source/city/collision_chamfers.json`, with building id, original convex corner, junction id and depth. The chamfer function rejects straight or concave vertices. No straight wall may be shaved. The explicit three-lever driving results and unresolved gates are in `VALIDATION.md` and `city_driving_trials.json`. This is not an accepted playable upgrade.

`validate_street_fit.py` checks graph identity, widths, node moves, all 66 stop-pair route lengths, tram continuity and whole-bus bay containment. `tests/test_street_fit.py` rejects stale validation evidence by checking the district hash. `street_fit_boards.py` creates an overview and close-ups for every tight segment and offset over 2m. Use `--city-overlaps --city-clay` with the Godot review tool to capture the top 30 overlap buildings.

Final rendered trial: 15 deliveries / 22 collisions / 13 recoveries. Review remains blocked by the guide’s owner decision gate; see the complete 12-line scorecard in `VALIDATION.md`.
