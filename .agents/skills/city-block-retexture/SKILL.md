---
name: city-block-retexture
description: >-
  Re-texture Hong Kong city blocks cleanly in Blender using Lands Department
  individualised GLTF models and Google Street View as visual reference,
  generating crisp dirt-free parametric/vector PBR facade atlases, lightweight
  3D HK neon/relief, and bamboo-scaffolding fill for missing sites before porting to Godot.
  Use when polishing a city block's buildings, creating facade specs, or
  verifying block visual fidelity against real Hong Kong architecture.
---

# City Block Re-Texturing Workflow (v2 — PBR Facades + 3D HK Relief + Construction Fill)

This skill governs block-by-block visual polishing of Hong Kong surveyed buildings (`block_X_Z`).

## Core Principles

1. **Block-first packaging, ID-keyed specs:** Author and review one `block_X_Z` at a time, matching `tools/source/city/blocks/block_X_Z.json`. Store facade specs keyed by **LandsD Building ID** (`tools/source/city/facades/<building_id>.json`) so specs survive block re-bucketing and never duplicate work across streets.
2. **Reference only — never ship raw LandsD photo textures or Street View:** Use Lands Department Individualised `GLTF` sheets (`tools/map_source/landsd/ref_textured/`, git-ignored) and temporary Street View captures (`captures/facade_review/`, git-ignored) solely as visual reference to match real daylight colors, materials, podium/tower splits, and window rhythm.
3. **Copyright & trademark safety:** Keep real public geographic street names on official-style HK corner street-name plates, but **always fictionalize private/corporate building titles, commercial chains, transit liveries, and shop names** using the vetted trademark translation table in `docs/BRAND_ALTERNATIVES.md` (`docs/brand_alternatives.csv`) and original Cantonese look-alikes from `tools/source/city/facades/hk_brands.json`.
4. **Clean stylized architectural realism (never "realistically dirty"):** Render crisp architectural surfaces with physical PBR material contrast (`brushed_aluminum`, `anodized_bronze`, `polished_granite`, `ceramic_tile`, `matte_concrete`, reflective glass) and baked tangent-space normal maps—no grime streaks, stains, or baked photo shadows.
5. **Collision & survey geometry invariance:** Keep surveyed `GLTF0` building meshes, `headroom_cut` edits, foundation skirts, and collision hulls untouched. Preserve LandsD podium-mounted tower elevation (`matrix[13]`) whenever `matrix[13] - ground > 1.5 m`. Any Layer 2/3 relief or construction meshes are strictly non-colliding and raycast/footprint-clipped clear of roads and neighbors.
6. **Blender-first visual QA before Godot:** Always render progressive stages (`layer1`, `layer12`, `layer123`, Day + Night) and review `captures/facade_review/<block>/layer_comparison.html` before porting to Godot.
7. **Follow general city rebuild priorities:** Align effort and budget with `docs/CITY_REBUILD_PRIORITIES.md` — prioritize P1 landmark fidelity (95%+), regular building fidelity (75%+), streetview storefronts, signs, and neon lights before P3 urban facade clutter (window AC units, bamboo scaffolding, market stalls).

---

## Directory & Artifact Layout

| Path | Tracked in Git? | Purpose |
|---|---|---|
| `tools/map_source/landsd/ref_textured/` | No (git-ignored) | Selective HTTP-Range textured LandsD `...A0` reference cache |
| `tools/source/city/facades/hk_brands.json` | Yes | Shared copyright-safe HK shop & neon sign brand bible |
| `tools/source/city/facades/<BID>.json` | Yes | Clean parametric/vector facade & material spec for one LandsD building |
| `tools/source/city/facades/progress.json` | Yes | Tracks polished blocks/buildings and review status |
| `assets/city/facades/<block>_{albedo,pbr,emit_color,normal}.png` | Yes | Crisp per-block PBR textures (`pbr`: `R=rough, G=metal, B=emit_mask`) |
| `assets/city/facades/<block>_atlas.json` | Yes | UV rect layout + building side/swatch metadata |
| `assets/city/facades/hk_{blade_signs,horiz_signs,street_plates,bamboo_net,hoarding}_*.png` | Yes | Shared vivid HK neon signage, corner street plates, bamboo netting & hoarding textures |
| `assets/city/facades/<block>_construction.json` | Yes | Pre-clipped missing OSM lot polygons for Layer 3 construction scaffolding |
| `captures/facade_review/<block>/` | No (git-ignored) | Reference sheets, Street View refs, Blender stages, `layer_comparison.html` |

---

## Three-Layer Architecture

- **Layer 1 (2D PBR Facade Atlas + Normal Map):** `build_facade_atlas.py` generates synchronized Albedo, PBR (`R=roughness, G=metallic, B=emit_mask`), Night Emission Color, and Sobel-baked Normal Map at `16 px/m`. Supports `MATERIAL_PRESETS` (`brushed_aluminum`, `anodized_bronze`, `polished_granite`, `ceramic_tile`, `matte_concrete`, `plaster`), glass depth/blinds/retail interiors, metallic 3D building titles, gold-on-granite entrance plaques, and vivid Cantonese shopfront fascias with vertical pillar plaques (`柱牌`).
- **Layer 2 (Lightweight Non-Colliding 3D Relief & HK Neon):** `build_facade_relief.py` places double-sided unmirrored vertical & horizontal cantilever neon signs (above `6.0 m` bus clearance, with dark steel truss frames & tension struts), canopy-lip illuminated shopfront signs, official-style 3D corner street-name plates, self-raycast-guarded 3D sloped awnings, concrete window hoods, split-unit AC boxes, and rooftop silhouettes—strictly on verified exterior facade islands.
- **Layer 3 (Missing Lot HK Construction Fill):** `prepare_block_extras.py` detects OSM buildings (>150 m²) missing from LandsD (<15% overlap), clips them cleanly against neighbors and road carriageways, and `build_construction_site.py` generates iconic Hong Kong bamboo scaffolding with emerald safety netting, warm night work-lights, bilingual safety-banner hoarding, catch-fans, and a rooftop yellow tower crane.

---

## Step-by-Step Procedure

### Step 1 — Selectively Fetch Textured LandsD Reference (HTTP Range)
```sh
.venv-city/bin/python tools/city/facades/extract_block_refs.py <block_name>
```

### Step 2 — Gather Visual References (LandsD Elevations + Street View)
```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
  --python tools/city/facades/render_ref_sheets.py -- <block_name>
.venv-city/bin/python tools/city/facades/compose_ref_sheets.py <block_name>
```
Cross-reference lower storeys and true daylight cladding colors via Street View (using the `browser` subagent to capture 1 shot per perimeter street into `captures/facade_review/<block>/gsv_ref/`).

### Step 3 — Author Per-Building Specs & Build Block Textures
1. Author `tools/source/city/facades/<BID>.json` for every building in the block (using `MATERIAL_PRESETS`, copyright-safe fictional building/shop names, and `relief` flags).
2. Generate shared HK neon/hoarding textures, pre-clipped construction sites, and the block PBR atlas:
```sh
.venv-city/bin/python tools/city/facades/prepare_block_extras.py <block_name>
.venv-city/bin/python tools/city/facades/build_facade_atlas.py <block_name> --ppm 16
```
Note on macOS CJK fonts: Always use `Songti.ttc` **index 2** (`Songti TC Bold`, never index 0 which is Simplified Chinese), `ヒラギノ丸ゴ ProN W4.ttc` index 1, and `STHeiti Medium.ttc` index 0 so zero Traditional HK glyphs drop out.

### Step 4 — Render Progressive Blender Stages & Review HTML Report
```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
  --python tools/city/facades/apply_block_facades.py -- <block_name> --all-stages
.venv-city/bin/python tools/city/facades/build_html_report.py <block_name>
```
Inspect `captures/facade_review/<block>/layer_comparison.html` (Day + Night) against the QA checklist:
- [ ] Connected coplanar island classification keeps windows off 3D ducts/pipes, AC boxes, canopy edges, roofs, soffits, and party walls.
- [ ] Physical PBR material contrast is clear (brushed aluminum reflects sky/horizon, granite/glass are glossy, concrete/plaster are matte).
- [ ] Neon signs are vivid by day, richly saturated & glowing at night, unmirrored on both faces, and clear of neighboring buildings and `>6.0 m` bus headroom.
- [ ] Zero real corporate/shop trademarks appear on buildings or shops (only public street names on street-name plates).
- [ ] Podium-mounted towers sit at their true LandsD `matrix[13]` elevation.

### Step 5 — Port Approved Block to Godot, Bake VoxelGI & Verify
1. Export the polished block GLB via `tools/city/build_blocks.py --block <block_name>` (blocks with `assets/city/facades/<block>_atlas.json` automatically export with metric UVs, glTF-2.0 ORM-packed `Facade_<block>` PBR/normal/emit material, and non-colliding Layer 2/3 meshes while preserving LandsD `matrix[13]` elevation and existing collision hulls; unpolished blocks keep the procedural clay/shader fallback):
```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
  --python tools/city/build_blocks.py -- --block <block_name>
/Applications/Godot.app/Contents/MacOS/Godot --headless --import --path .
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/assemble_city.gd
```
2. Register the block's `BLOCK_VOXEL_GI_SPECS` volume and open-air street-corridor `BLOCK_PROBE_SPECS` in `scripts/render_modes.gd` (ensure all `ReflectionProbe` origins sit in clear street/open air, never inside solid towers), then bake compact Day + Night Prebaked `VoxelGI` `.res` files (`assets/city/gi/<block>_voxelgi_{day,night}.res`):
```sh
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/bake_block_gi.gd -- <block_name>
```
3. Run `./tests/run_checks.sh` to verify zero collision, headroom, street-fit, or manifest triangle-count regressions.

### Step 6 — Record Per-Block 360° Godot Orbit Review Video & Commit
1. Add the block's verified clear street-corridor spline waypoints (`>= 4.0 m` clearance from all surrounding block footprints) to `BLOCK_ORBIT_PRESETS` in `tools/city/facades/record_block_orbit.gd`.
2. Record a 25 s 1280×720 30 fps live Godot Forward+ showcase (9 s Day street-canyon sweep + 9 s Night street-canyon sweep with neon & VoxelGI bounce + 7 s elevated telephoto Direction C Tilt-Shift miniature diorama sweep) and encode to MP4:
```sh
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_block_orbit.gd -- <block_name>
/opt/homebrew/bin/ffmpeg -y -framerate 30 \
  -i captures/render_experiment/<block_name>/orbit_frames/frame_%04d.jpg \
  -c:v libx264 -pix_fmt yuv420p -crf 18 -movflags +faststart \
  captures/render_experiment/<block_name>/<block_name>_orbit_review.mp4
```
3. Visually inspect keyframe stills from all 3 segments (Day street, Night street, Diorama) to confirm zero camera clipping, crisp neon & AgX parity, clean VoxelGI bounce, and sharp material reflections, then present the MP4 + stills to the user.
4. Update `tools/source/city/facades/progress.json` and commit.
