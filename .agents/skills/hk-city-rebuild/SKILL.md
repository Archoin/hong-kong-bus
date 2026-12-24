---
name: hk-city-rebuild
description: >-
  The order of work for rebuilding the Hong Kong city: first the ground for the
  whole city (terrain, carriageways, footways, kerbs, lanes and stairs from the
  LandsD survey and HyD CSDI polygons), then an automatic rebuild of every
  building against that ground, then a block-by-block Street View review that
  models stairs, retaining walls and plazas and fixes building specs. Use when
  planning or running any city-wide or per-block rebuild of terrain, roads,
  pavements or buildings, or when deciding where a ground or building fix belongs.
---

# City rebuild workflow: ground first, then buildings, then block review

> **2026-12-21:** the old building models, specs and approvals were removed (tag `city-before-building-purge`). Follow [the per-block guideline](../../../docs/CITY_BLOCK_GUIDELINE.md) first. Do not restore anything from before that tag.

[AGENTS.md](../../../AGENTS.md) applies first: find and record real Hong Kong references before modelling anything.

The workflow comes from the block_-1_1 pilot (Queen's Road Central / Lok Ku Road, December 2026). That pilot turned up three faults, each with a different cause:

- **The 2 m terrain grid smoothed a retaining wall and a stair into ramps.** Ground heights have to come from the survey itself, not from the averaged grid.
- **Raw survey heights make lumpy streets.** Road and pavement need one shared, least-bent surface close to the survey (`tools/city/street_levels.py`). A wide blur is wrong: it smears tunnel ramps and walls into the street beside them.
- **A building generator laid a pavement slab and kerb across a public stair.** It measured road distance from the old `district.json` road lines. Buildings must take their ground facts from the same ground the game shows.
- **Street-kit kerbstones stood up inside the surveyed footway.** The kit follows the old road outline, and it is laid street by street, not block by block.

The ground does not stop at block boundaries, and buildings depend on the ground but not the other way round. So the ground is built for the whole city first. Special features that the survey and the polygons cannot describe are then found and modelled block by block.

## Sources of truth

| What | Source | Tool |
|---|---|---|
| Ground heights | LandsD 3D Visualisation Map `TERRAIN(TB)` triangles, rasterised at 0.25 m | `tools/city/survey_surface.py` |
| Carriageway, footway, lane and stair outlines | HyD CSDI Pavement Polygons, level 0 (`FEAT_TYPE` 1 carriageway, 2 footway, 6 lane or stair) | [hk-csdi-roads](../hk-csdi-roads/SKILL.md) to fetch, `tools/city/build_csdi_roads.py` to build |
| Building footprints, heights, collision | LandsD building meshes, via the block manifests | `tools/city/build_shells.py` |
| Stairs, retaining walls, plazas the polygons leave out | Street View and the survey, recorded per site | `tools/source/city/csdi/<block>/site_features.json`, built by `tools/city/site_features.py` |
| Road network, bus routes, stops | `assets/map_data/district.json` edges and stops | unchanged by this workflow |

`assets/map_data/terrain_heights.bin` is a 2 m copy of the ground tiles, written by `tools/city/road_heights.py`; beside a road it holds the road's height. Don't use it for ground geometry or for building bases. It feeds the game's driving height (`scripts/district.gd`, `road_height`). After rebuilding tiles run `road_heights.py`, `lane_nudge.py` and `tools/build_city.gd`, in that order.

## Stage 1: ground for the whole city

**Status:** `build_csdi_roads.py` builds one block's rectangle plus a 40 m margin. The city-wide pass below is still to be built.

1. Fetch the CSDI pavement polygons for every block area, following [hk-csdi-roads](../hk-csdi-roads/SKILL.md).
2. Build carriageway, footway, kerb, lane and stair meshes and the survey ground in overlapping tiles. Check that surfaces and kerb heights agree where tiles overlap; a seam over 2 cm is a failure.
3. Write a ground facts file for the building generator. For any point it must answer: ground height, nearest CSDI carriageway edge, and whether the point is footway, carriageway, lane or stair. The building generator reads this instead of `district.json` road lines and `terrain_heights.bin`.
4. Regenerate the driving heights and road collision from the same ground, so the bus drives on the surface you see. Keep the road graph and stops; then re-run `tools/city/validate_street_fit.py` and confirm every gate holds.
5. Rebuild the street kit (`tools/city/build_streets.py`) with its kerbs and furniture sites taken from the CSDI edges, not from `captures/street_build/layout.json`.
6. Retire what the new ground replaces:
   - the hand-flattened mounds in `district.json` (commits `1a203a3`, `4adfc59`);
   - the legacy `Surface_*`, `Detail_*` and `RetainingWalls` meshes in `district.tscn`;
   - the street-kit kerb hiding in `tools/city/facades/terrain_override_helper.gd` (`hide_street_kit_kerbs`), which only exists because the kit follows the old outline.

Until step 6, the new ground appears only in previews: `capture_matched_streetview.gd --survey-streets`, and `record_focus_orbit.gd`, which always uses it.

**Done when:** every block area has ground meshes, there are no seams, the street-fit gates pass, and `./tests/run_checks.sh` passes.

## Stage 2: rebuild every building against the new ground

Every old building was removed on 21 December 2026. New ones are built from the raw survey mesh by `tools/city/build_shells.py` and checked by `tools/city/check_shells.py`. The method, the commands and the known traps are in [hk-block-build](../hk-block-build/SKILL.md), step 1.

No visual review is needed for plain shells. Stage 3 reviews each block.

## Stage 3: review block by block

**Colours, windows, shopfronts and signs:** follow [hk-block-build](../hk-block-build/SKILL.md) steps 2 to 7. The list below is for faults in the ground, stairs and street furniture.

For each block, in route priority order:

1. **References.** Build the block's Street View database and matched shots ([hk-streetview-refs](../hk-streetview-refs/SKILL.md)). For hillside sites, also fetch panoramas taken on the stairs and lanes themselves: they show what the street views hide.
2. **Compare.** Render camera-matched views with `capture_matched_streetview.gd --survey-streets --csdi-roads assets/city/csdi_roads/<block>_csdi_roads.obj`, set beside the photos.
3. **Sort each mismatch by owner:**
   - The ground surface is wrong where polygons exist: fix `build_csdi_roads.py` or the CSDI data, which is a stage 1 bug.
   - A steep pavement that is a stair in the photo: [hk-stair-pavements](../hk-stair-pavements/SKILL.md).
   - A stair, wall or plaza that the polygons don't describe: add a site feature (below).
   - A building is wrong: fix its rules in `tools/source/city/shells/<block>.json`, or the shell builder.
   - Street furniture that isn't there: add the site to `tools/source/city/street_prop_exclusions.json` with its evidence, then run `tools/city/patch_street_props.py`.
4. **Rebuild only this block:** `build_csdi_roads.py <block>`, then `build_shells.py <block>` and `build_frontage.py <block>`, and run both checkers.
5. **Record and review.** Make an orbit video (`record_focus_orbit.gd`), write an HTML report with the photo pairs, and get a human to sign off. Agents never approve a block themselves.

### Site features

A site feature is ground that the survey and the CSDI polygons cannot describe, such as a stepped lane with landings, a retaining wall with a railing, or plaza steps. Each is recorded in `tools/source/city/csdi/<block>/site_features.json` with:

- a local frame (`origin_xz`, `u_xz` uphill, `v` across);
- `references`: each source, its date and location, the files, and which details it supports;
- `uncertainties` and `departures`, listed separately;
- the geometry: wall face, stair segments (alternating `flight` and `landing`, each with its `t` and `v` range and level), railings and handrails.

Levels come from the survey: use the median over each landing. Riser counts are rise ÷ about 0.165 m, checked against the photos.

`site_features.py` currently models one wall, one straight stair of flights and landings, and one set of plaza steps per block. Extend it to a list of features when a second block needs one.

**Hidden parts.** The first block_-1_1 stair model was wrong because a kiosk and a wall corner hid the bottom of the stair in the street photos, and the hidden part was guessed. Before modelling a feature, confirm its whole run from at least one view that sees it unobstructed: head-on, from above, or from a panorama taken on it. If no such view exists, record the gap as an uncertainty and leave the detail out.

### Finding what draws an object

When something on screen can't be explained:

1. Ray-pick it in the capture scene, testing triangles of every visible `MeshInstance3D`. Captures render at 1440 × 900 internally and save at 1152 × 720, so multiply image pixels by 1.25.
2. From the mesh and material name, find its generator (`grep` the material name under `tools/city`).
3. Trace its history with `git log -S '<code>' -- <file>` and `git blame`.

## Branches

- `main` holds the shared tools and the finished pilot block.
- Stages 1 and 2: one branch from `main` (for example `feat/city-ground`), in its own worktree so per-block work can continue. Merge it as soon as the whole city builds and the checks pass.
- Stage 3: short branches of one block or a few, merged quickly. Every block rebuild rewrites `district_blocks.tscn` and its ids, so long-lived block branches conflict with each other.

## Licences and secrets

- Street View images are for temporary local inspection only. They stay in `tools/source/city/streetview_db/`, which is gitignored. Never commit them, ship them as textures or use them for training.
- Never print or commit `GOOGLE_MAPS_API_KEY`.
- Credit the survey data as in `docs/ASSET_LICENSES.md`. The HyD CSDI pavement polygons are not listed there yet: add their source, terms and attribution before the new ground ships.
