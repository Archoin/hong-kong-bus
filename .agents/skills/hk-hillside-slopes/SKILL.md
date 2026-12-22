---
name: hk-hillside-slopes
description: Handle Hong Kong Island steep hillside slopes, dual-elevation podiums, partially-underground doorways, paved entry steps, and granite retaining walls in the v4 Clean Parametric 3D Architectural Pipeline. Use when scaffold_block_v4.py flags hillside_contoured_podium or elevated_or_sloped_base, or when blocks on sloped streets (e.g. Hollywood Rd, Queen's Rd Central, Mid-Levels) show cantilevers, dam walls, floating doorways, or single-sided LandsD retaining walls.
---

# Hong Kong Hillside Slopes & Retaining Podiums (v4 Pipeline)

> **Single Source of Truth for Streets & Slopes:** Always derive carriageway, footway/sidewalk, side/back lane, and kerb boundaries from **official Hong Kong Highways Dept. CSDI `Pavement Polygons`** (`hyd_rcd_1632210918434_60749`) draped onto the LandsD `TERRAIN(TB)` survey at 0.25 m (`tools/city/survey_surface.py`), not the averaged 2 m `terrain_heights.bin`. See [hk-csdi-roads/SKILL.md](../hk-csdi-roads/SKILL.md), and [hk-city-rebuild](../hk-city-rebuild/SKILL.md) for the order of work: the ground pass owns pavements, kerbs and stairs, and buildings stop at the building face. Do **not** rely on buffered `district.json` road widths when aligning sloped sidewalks, kerbs, railings, or doorway steps.

Pavements that are stairs beside a sloping road have their own steps: [hk-stair-pavements](../hk-stair-pavements/SKILL.md).

Hong Kong Island's steep terrain (Central/Sheung Wan above Queen's Road Central into Mid-Levels) creates architectural conditions that break naive flat-base `arch_v4` extrusion:

1. **Continuous sloped driveways** (Hollywood Road, Wyndham Street, Wellington Street): road grade rises 10–18% along a single building frontage.
2. **Stepped pedestrian streets** (Pottinger Street, Ladder Street): granite slab steps climb perpendicular to the main avenue while adjacent shopfronts step down bay-by-bay.
3. **Dual-elevation hillside podiums**: a single LandsD building footprint spans two street levels (e.g., an upper terrace on Hollywood Road / Ladder Street and a lower retaining wall behind Man Mo Temple or Queen's Road Central). Forcing a flat `arch_v4` box at `skirt_bottom` creates a giant concrete dam wall or floating cantilever.
4. **Partially-underground doorways & paved entry plinths**: on moderate slopes, one end of a ground-floor facade meets grade while the downhill end sits 0.2–3.5 m above the sidewalk, bridged in real Hong Kong by granite/concrete entry steps, recessed doorway landings, and extended column plinths.
5. **Granite masonry & concrete retaining walls**: single-sided LandsD photogrammetry shells along hillside terraces disappear from behind under Godot's backface culling unless solidified inward.

---

## Slope Decision Matrix (`slope_span = ground - skirt_bottom`)

`scaffold_block_v4.py` computes `slope_span = ground - skirt_bottom` for every building in a block:

| `slope_span` | Classification | Geometry Strategy | Where Handled |
| :--- | :--- | :--- | :--- |
| `<= 4.0 m` | Flat / gentle grade | Standard flat-base `arch_v4` | `build_clean_arch_v4.py` |
| `4.0 m < span <= 8.0 m` | Moderate hillside (`elevated_or_sloped_base`) | `arch_v4` + `terrain.bin` per-bay heightfield sampling: extends column plinths down to terrain and builds 1–5 paved concrete/granite entry steps (`0.36 m` tread) when `0.14 < z_base_world - ty_bay < 3.5` | `build_clean_arch_v4.py` (`_load_terrain_sampler`, `_build_ground_floor_3d`) |
| `> 8.0 m` (and `tris >= 1500`, `h < 45.0 m`) | Steep hillside contoured podium (`hillside_contoured_podium`) | **Per-building hybrid**: set `"use_survey_mesh": true` on the contoured hillside podium spec so `build_blocks.py` keeps the LandsD contoured shell (with `SOLIDIFY` inward `thickness = 0.22`, `offset = -1.0`) while surrounding towers remain clean `arch_v4` | `scaffold_block_v4.py`, `tools/city/build_blocks.py` |

> **Important:** `use_survey_mesh: true` is intentionally scoped to contoured hillside podiums (`h < 45 m`, `tris >= 1500`, `slope_span > 8 m`). Do **not** set `use_survey_mesh: true` on regular flat-grade towers—keep `arch_v4` parametric boxes for all clean rectilinear buildings.

---

## Pipeline Implementation Reference

### 1. Automatic Slope Triage (`tools/city/facades/scaffold_block_v4.py`)
- Computes `slope_span = ground - skirt_bottom` during `--triage-only` and normal scaffolding.
- Flags `hillside_contoured_podium(span=...)` when `slope_span > 8.0 and tris >= 1500 and h < 45.0`, and automatically writes `"use_survey_mesh": true` into the generated building spec.
- Flags `elevated_or_sloped_base(span=...)` for moderate slopes (`4.0 < slope_span <= 8.0`) so reviewers know to inspect doorway steps and column plinths.

### 2. Per-Bay Terrain Sampling & Entry Steps (`tools/city/facades/build_clean_arch_v4.py`)
- `_load_terrain_sampler(cx, cy, cz)` loads `assets/map_data/district.json` + `terrain.bin` via `struct.unpack` and returns world-space terrain elevation at any `(x, y)` coordinate.
- `_build_ground_floor_3d` queries terrain height `ty_bay` at each ground-floor bay:
  - Extends column plinths down to meet the sloped sidewalk cleanly without floating gaps.
  - When `0.14 < z_base_world - ty_bay < 3.5`, generates 1–5 paved granite/concrete doorway entry steps (`0.36 m` tread) descending to `ty_bay - 0.35 m`.
- `build_clean_arch_block_v4` skips any building spec with `"use_survey_mesh": true` so `build_blocks.py` supplies its contoured shell instead.

### 3. Per-Building Hybrid + Inward Solidify (`tools/city/build_blocks.py`)
- `_build_polished_block` builds `arch_v4` meshes for standard buildings and keeps the LandsD survey mesh for any building whose spec has `"use_survey_mesh": true`.
- Applies Blender's `SOLIDIFY` modifier (`thickness = 0.22`, `offset = -1.0`) to `use_survey_mesh` objects so single-sided LandsD retaining walls, open-air terraces, and hillside parapets become solid two-sided geometry that never vanishes under backface culling.

---

## Verification & QA Checklist for Sloped Blocks

1. **Triage check:**
   ```bash
   .venv-city/bin/python tools/city/facades/scaffold_block_v4.py <block_id> --triage-only
   ```
   Confirm `hillside_contoured_podium` buildings have `"use_survey_mesh": true` in `tools/source/city/facades/<building_id>.json` and pass `validate_facade_spec.py`.
2. **Rebuild & inspect street-level orbit frames:**
   - Check uphill and downhill corners for floating column plinths or buried shopfronts.
   - Verify doorway entry steps meet the sloped pavement cleanly.
   - Verify retaining walls and upper terraces on `use_survey_mesh` podiums have no backface-culling holes from either side.
3. **Collision hygiene & tests:**
   - Ensure `git checkout -- assets/city/collision/` is clean after Godot `assemble_city.gd` runs.
   - Run `./tests/run_checks.sh` and confirm 0 failures.
