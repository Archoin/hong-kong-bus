# Surveyed city geometry v2

The map now uses all six locally committed Lands Department sheets. Buildings intersecting the playable rectangle plus 150m are assigned to 117 stable grid-named blocks. No new data was downloaded. See `VALIDATION.md` for acceptance failures; the rebuilt map is a review candidate, not an assertion that every gate passed.

## Rebuild

Use Python with `tools/city/requirements.txt`, Blender 5.2.2 LTS and Godot 4.6.1:

```sh
CITY_PYTHON=/path/to/venv/bin/python tools/city/build.sh
```

The script extracts/indexes committed ZIPs, checks strong IoU projection matches, measures streets, regenerates map/stop constants, samples terrain, selects blocks, exports GLBs, imports assets, bakes roads, assembles collision, audits geometry and runs tests. Known projection exceptions are explicit in `tools/source/city/exceptions.json`; unexplained projection failures stop the build. Geometry acceptance failures are collected in `docs/city_geometry_audit.json` and `docs/city_mesh_failures.json`.

Block manifests live in `tools/source/city/blocks/`; compact runtime index in `assets/city/city_index.json`; per-block evidence in `assets/city/manifests/`. GLBs contain one mesh and one rough vertex-colour material. Horizontal scale remains 0.8, vertical scale 1. Terrain height comes from the road-facing boundary midpoint. Foundations reach the minimum sampled terrain minus 0.5m or 3.5m below the base, whichever is deeper. Survey walls are only bisected where carriageway clearance demands it. No mesh simplification, automatic Godot LODs or building-distance culling is enabled.

Clearance is the union of carriageway half-width plus 0.3m, with connected round segment ends so junction wedges do not leave invisible wall slivers. Exact convex partitions preserve holes and concave courtyards. Adjacent triangles merge only when their union is convex. The same partitions drive Blender bisects and Godot collision. Fully covered footprints are explicit exceptions, never silently omitted.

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

Clay mode uses a local neutral environment and back-face-culled matte material, retaining building tints. It does not edit game environments, shaders or looks A/B. Shots cover all 12 stops, six sheets, Bonham/Wing Lok, Hollywood, the tram spine and harbour/hill obliques. Top-down overlay boards show survey outlines, OSM footprints and road clearance. The flags pass captures all 424 reported large cuts, height losses and deep foundations; the compositor groups these into labelled boards under `flags/`. Captures are git-ignored.

The macOS export preset includes per-block JSON and binary resources. Standalone capture uses `--city-review --city-clay --city-output=...`.

## Removed and deferred

Removed the legacy OSM building pass, hand-modelled landmark replacements, fake boundary/Kowloon buildings, building-attached facade/roof detail, and startup triangle-filter adapter `city_district.gd`. Terrain, roads, markings, rails, flyovers, boundary collision and nonintersecting street furniture remain. Objects dropped for survey intersection are enumerated in `docs/city_dropped_furniture.json`.

Infrastructure and terrain survey meshes are not imported as buildings. `docs/city_infrastructure_inventory.json` records infrastructure IDs, bounds and triangle counts. Facades, materials/look development, signs, roof clutter and hero modelling remain deferred at the geometry review gate.
