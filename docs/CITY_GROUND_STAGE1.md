# Stage 1 spec: the ground for the whole city

This spec turns stage 1 of [hk-city-rebuild](../.agents/skills/hk-city-rebuild/SKILL.md) into tasks with pass/fail checks. Work happens on branch `feat/city-ground`, in the worktree `.worktrees/city-ground`.

The checks are `tools/city/check_ground.py`. A task is done when its checks pass. A task never loosens a check or a tolerance to make it pass: that decision goes back to the reviewer.

## Tiles

Tiles follow the block grid. Tile `block_<i>_<j>` covers x ∈ [100 i, 100 i + 100) and z ∈ [100 j, 100 j + 100) in game metres. For example, block_-1_1 covers x −100…0 and z 100…200.

The tile plan, `tools/source/city/ground_tiles.json`, lists every tile that holds a building block (`tools/source/city/blocks/`) or any part of a `district.json` road edge. Each entry gives:
- the tile's name and bounds;
- whether the survey sheets cover it;
- its CSDI polygon count.

There are 690 tiles: 682 in the map, and 8 by hand (`SHORE` in `ground_tiles.py`, 2026-12-24) for the park shore just north of it, which only sheet `11-SW-2D` covers. Those 8 are there to be seen; the bus cannot drive on them. The survey also draws the sea, flat at 1.3 m and just above our water; `pbr_surface.gdshader` pushes it under the water north of the shoreline. Since 2026-12-23 the plan also holds every tile with at least 100 m² of land inside the map (91 tiles more), because the old land under them is gone.

The harbour water ends on the shoreline in `district.json` ("coast"). `import_map.py` finds it from ground height, which mistakes a road below sea level for sea, so `tools/city/shoreline.py` corrects it after `build_ground.py` (in `build.sh`). It leaves changes under 8 m alone.

## Inputs

| Input | Where | Notes |
|---|---|---|
| HyD CSDI Pavement Polygons, whole city | `tools/source/city/csdi/hyd_pavement_polygons_city.geojson` | Fetched from the CSDI FeatureServer (see [hk-csdi-roads](../.agents/skills/hk-csdi-roads/SKILL.md)) over the tile plan's extent plus 200 m. Keep every field and every level; the builder uses level 0 only. Every level-0 type is built, as the surface its code names (the layer's PG_FeatType domain): carriageway for 1 carriageway, 8 public transport interchange (PTI) carriageway and 23 car park carriageway; footway for 2 footway, 3 other, 9 PTI footway, 24 car park footway and the traffic islands 13, 31 and 32; lane for 6 side/back lane; and for 7 run-in, a vehicle crossing that ramps from the carriageway up to the footway. |
| LandsD survey ground | `tools/map_source/landsd/raw/*.zip`, rasterised by `tools/city/survey_surface.py` | Unchanged. |
| Site features | `tools/source/city/csdi/<block>/site_features.json` | A tile uses every site file whose footprint comes within its build margin, not only its own block's. |
| Road network | `assets/map_data/district.json` | Read only, for the tile plan and the data check. |

## Outputs

**Ground meshes,** `assets/city/ground/<tile>.glb` (Git LFS):
- Mesh `Roads` uses the current `build_csdi_roads.py` materials. Mesh `Ground` uses `survey_ground`.
- Positions are world game coordinates in metres, Y up.
- Normals are packed in 16 bits (`KHR_mesh_quantization`, 8 bytes each) and indices in 16 bits where they fit. Positions stay 32-bit floats. This saves about a quarter of the file; `accessor()` in `patch_street_props.py` refuses packed normals.
- Clipped to the tile square: no vertex lies more than 1 cm outside it.
- Everything is computed over the tile plus a margin, then clipped, so neighbouring tiles agree at their shared edge.
- Budget per tile: about 80,000 triangles and 3 MB. A tile over budget is reported, not decimated without review.

**Tile record,** `assets/city/ground/<tile>_meta.json`:
- a hash of each input;
- triangle counts;
- lane and stair warnings;
- site files used;
- `street_kit_kerbs_hidden_xz`, as the current meta.

**Ground facts,** `tools/cache/ground_facts/<tile>.npz` (gitignored and regenerated on demand). This is the contract for the building generator (stage 2) and for driving heights. Grid nodes are at x0 + 0.5 i and z0 + 0.5 j and cover the tile square edges inclusive (201 × 201). Arrays:
- `height` (float32): the top walkable surface (carriageway, footway, lane, stair tread, site feature or survey ground) in metres above Principal Datum.
- `cls` (uint8): `0` ground, `1` carriageway, `2` footway, `6` lane or ramp, `7` stair flight, `8` site feature, `255` no survey.
- `kerb_dist` (float32): the signed distance in metres to the nearest edge of a level-0 carriageway polygon, negative inside the carriageway. Polygons beyond the tile are included, so values near tile edges are right.
- `x0`, `z0`, `res`, and `inputs_sha256`.

`tools/city/ground_facts.py` reads these files with numpy only, so it also runs inside Blender. It answers `height`, `cls` and `kerb_dist` at any world point, across tile edges.

## Checks (`tools/city/check_ground.py`)

| Check | What passes |
|---|---|
| `data` | For each tile, ≥ 95 % of the length of its `district.json` road edges (not underpass, not tram-only) lies within 4 m of a level-0 CSDI carriageway polygon. A tile below that is missing data or is a real mismatch; report it. |
| `clip` | Every vertex lies within the tile square ± 0.01 m. |
| `coverage` | The road mesh's top surface covers ≥ 99 % of the level-0 carriageway, footway and lane polygon area inside the tile, where the survey has data. Pavement without survey is counted separately for T4. No bare patch of 1 m² or more; patches that are only too steep to walk are listed as `largest_steep_patch_m2`. |
| `stairs` | Steps on pavements stand only where `tools/source/city/stairs/` says "stairs", every recorded stair is there and climbs at least 60 % of the surveyed rise, steps are 0.10 to 0.20 m high and at least 0.25 m deep, no stair drops between two flights, and a mapped flight or a landing seen in the photo is built as recorded. |
| `overlap` | The ground mesh covers ≤ 0.5 % of that polygon area: the ground never shows through a road. |
| `survey` | "The survey" here is the survey plus the street levelling below. Where the survey has data: the ground mesh is within 0.10 m of the survey at the 95th percentile. Carriageway and footway tops are within 0.25 m of the survey plus lift and kerb at the 95th percentile, measured only where the survey is not steep (slope ≤ 0.5, 1 m clear of steeper survey): along walls and embankments the survey draws the face slightly inside the pavement outline, so a correct road-level surface reads metres off there. The ground's median offset is within 0.02 m and each road surface's within 0.05 m (smoothing shifts crowned and curving roads by a few cm). A road surface is judged only on at least 25 m² of flat survey. |
| `seams` | Along every edge shared by two built tiles, sampled every 0.5 m on the edge itself: the top surfaces differ by ≤ 0.02 m at the 99th percentile, and neither tile has a hole the other doesn't. A step passes only where a vertical face (riser, wall, kerb) stands on the edge and spans it. |
| `facts` | At 2,000 random facts nodes per tile, ≥ 98 % have `height` within 0.02 m of the meshes' top surface, and ≥ 98 % have a `cls` that matches the polygon under the node (stairs and site features may replace lane or footway, and site features may stand where no polygon was mapped; nodes within 0.5 m of a polygon edge are not judged). |
| `budget` | Triangles ≤ 80,000 and file size ≤ 3 MB per tile. This is a warning, not a failure. |
| `tram` | Along the `district.json` tram line, ≥ 99 % of points on both tracks (centreline ± 1.5 m, every 1 m) have a road surface. The HyD polygons leave out the tramway along 57.5 % of the line, so the builder must fill it (T5c). |

Run it with `.venv-city/bin/python tools/city/check_ground.py --tiles all` (or a list of tiles, or `--changed`). It writes `captures/ground_checks/report.json` and exits non-zero on any failure. `--legacy` checks the old per-block OBJ outputs of block_-1_1, for comparison.

## Known gap: pavements (2026-12-22)

A pavement (`FEAT_TYPE` 2, 3, 9, 24) is built as a stair only where `tools/source/city/stairs/<block>.json` says so; the whole city has been answered (2026-12-23), see [hk-stair-pavements](../.agents/skills/hk-stair-pavements/SKILL.md). Where the official map leaves a pavement open, `tools/source/city/pavement_gaps.json` says what a photo shows there; the builder fills only `pavement` (as `FEAT_TYPE` 2) and `car entrance` (as 7), and `check_ground.py` judges the same shapes ([pavement_gaps.py](../tools/city/pavement_gaps.py)). 26 gaps are answered, 226 are not. Some pavements are still too narrow. See the [TODO list](../TODO.md#pavements).

**Streets are levelled (owner, 2026-12-24).** The survey's height points ripple by 5 to 30 cm over a few metres, so streets looked lumpier than in photos. `tools/city/street_levels.py` runs before `build_ground.py` and fits road and pavement together with the least bent surface that stays within 0.20 m of the survey (0.30 m on gentle open ground). Slopes stay. It does not bend across walls and steps, and stairs, stepped lanes and steep ground keep the survey. `SurveyRaster` adds the result to every height it reads; `level=False` gives the survey itself. After a change to it, rebuild the ground, the road markings, the driving heights and the building shells.

The survey ground, the pavements, the road markings and the buildings lie on one grid since 2026-12-22. The map conversion in `landsd_index.py` is rounded and puts survey data 0.91 m west and 0.19 m north of the exact place; `DATUM` in `tools/city/placements.py` holds the difference, `survey_affine` in `tools/city/survey_surface.py` corrects the ground and `placements.manifest` the buildings. Never read the survey ground another way. The old `--legacy` files of block_-1_1 keep the old grid.

## Tasks

Sonnet subagents take the tasks marked **agent**. The reviewer reads each diff, re-runs the checks, and takes over anything escalated.

| # | Task | Who | Done when |
|---|---|---|---|
| T1 | `tools/city/fetch_csdi_pavement.py` and `tools/city/ground_tiles.py`: fetch the whole-city polygons (paged, retried, deterministic feature order) and write the tile plan. | agent | Both files are committed; `check_ground.py --check data --tiles all` runs; tiles failing `data` are listed in the task report, not fixed. |
| T2 | Turn `build_csdi_roads.py` into `build_tile(tile)` writing the outputs above, with a runner `tools/city/build_ground.py --tiles all --jobs N` that skips tiles whose input hashes are unchanged. Keep `build_csdi_roads.py <block>` working as a thin wrapper until the previews move over. | agent | block_-1_1 passes every check, and inside its square its surfaces match the current OBJ output within 0.02 m. |
| T3 | Build every tile and run all checks. | agent | Every tile is built. Failures are grouped by check and cause in `captures/ground_checks/summary.md`. Nothing in the builder's algorithm is changed to fix them. |
| T4 | Survey gaps and spikes where LandsD sheets meet; tiles without survey cover. | reviewer | `survey` and `seams` pass at sheet edges, or each exception is recorded. |
| T5 | Fix the failures from T3 that are algorithm bugs. | reviewer, may hand clear cases back to an agent | All checks pass, or each remaining exception is recorded in `docs/CITY_GROUND_STAGE1_EXCEPTIONS.md` with a reason. |
| T6 | Point `terrain_override_helper.gd`, `capture_matched_streetview.gd` and `record_focus_orbit.gd` at `assets/city/ground/` (the focus tile and its neighbours). | agent | A matched capture of block_-1_1 is unchanged by eye; its orbit shows the neighbouring tiles. |
| T7 | **Done 2026-12-23** (`road_heights.py`, `lane_nudge.py`, `tests/test_drive_route.gd`). Driving heights from the facts file; the street-fit gates. | reviewer | `validate_street_fit.py` gates hold, and a drive along the route feels right. |
| T8 | Street kit kerbs and furniture sites from the CSDI edges. | reviewer | No kit kerb lies more than 0.3 m from a CSDI carriageway edge. |
| T9 | **Old ground removed 2026-12-23.** Retire the old ground and hacks (see the guide, stage 1 step 6); add the CSDI licence entry after the owner confirms its terms. | agent, after T7 and T8 | `./tests/run_checks.sh` passes. |

## Rules for every task

- Work only in `.worktrees/city-ground`. Use `.venv-city/bin/python`, which is a link to the main checkout's environment.
- Commit to `feat/city-ground` with a clear message. Never commit `tools/source/minibus.blend`: it shows as modified because of an LFS pointer quirk.
- Don't touch `assets/map_data/district.json`, `assets/city/collision/`, the street kit, `assets/city/blocks/`, or any building spec.
- Escalate (stop and report) when a check still fails after two honest attempts, when you would want to loosen a check, or when a choice needs Street View or other judgement.
- Street View images are never committed. Never print `GOOGLE_MAPS_API_KEY`.
