---
name: city-block-retexture
description: >-
  Re-texture Hong Kong city blocks cleanly in Blender using Lands Department
  individualised GLTF models as visual reference, generating crisp dirt-free
  parametric/vector facade atlases and metric UVs before porting to Godot.
  Use when polishing a city block's buildings, creating facade specs, or
  verifying block visual fidelity against real Hong Kong architecture.
---

# City Block Re-Texturing Workflow (v1 — Pure UV & Material Authoring)

This skill governs block-by-block visual polishing of Hong Kong surveyed buildings (`block_X_Z`).

## Core Principles

1. **Block-first packaging, ID-keyed specs:** Author and review one `block_X_Z` at a time, matching `tools/source/city/blocks/block_X_Z.json`. Store facade specs keyed by **LandsD Building ID** (`tools/source/city/facades/<building_id>.json`) so specs survive block re-bucketing and never duplicate work across streets.
2. **Reference only — never ship raw LandsD photo textures:** Use Lands Department Individualised `GLTF` sheets (stored locally in git-ignored `tools/map_source/landsd/ref_textured/`) solely as visual reference to match real wall colors, podium/tower splits, and window shapes/positions/rhythm. Never copy or redistribute raw photogrammetry textures.
3. **Clean stylized realism (not "realistically dirty"):** Render crisp architectural surfaces—clean plaster/tile/stone/curtain-wall colors, sharp window mullions, sills, spandrel bands, and shopfront fascias—without grime streaks, stains, baked shadows, or visual noise.
4. **Geometry & collision invariance (v1):** Keep surveyed `GLTF0` building meshes, `headroom_cut` edits, foundation skirts, and collision hulls 100% untouched. All improvements in v1 come from **semantic face classification, metric UV projection, and crisp per-block PBR atlases**.
5. **Blender-first visual QA:** Always iterate and approve a block in Blender (side-by-side against the LandsD textured reference, day + night) before porting to Godot.

---

## Directory & Artifact Layout

| Path | Tracked in Git? | Purpose |
|---|---|---|
| `tools/map_source/landsd/ref_textured/raw/<SHEET>_GLTF.zip` | No (git-ignored) | Local LandsD Individualised textured ZIP cache |
| `tools/map_source/landsd/ref_textured/extracted/<SHEET>/<BID>/` | No (git-ignored) | Selectively extracted reference buildings for active blocks |
| `tools/source/city/facades/<BID>.json` | Yes | Clean parametric/vector facade spec for one LandsD building |
| `tools/source/city/facades/progress.json` | Yes | Tracks polished blocks/buildings and review status |
| `assets/city/facades/<block>_albedo.png` | Yes | Crisp sRGB base color atlas for the block |
| `assets/city/facades/<block>_pbr.png` | Yes | Linear PBR map: `R = roughness`, `G = metallic`, `B = window_emit_mask` |
| `captures/facade_review/<block>/` | No (git-ignored) | Reference elevation sheets, Blender day/night renders, side-by-side boards |

---

## Step-by-Step Procedure

### Step 1 — Selectively Fetch Textured Reference (HTTP Range)
`extract_block_refs.py` reads the remote LandsD `GLTF` ZIP Central Directory via HTTP `206 Partial Content` (caching it once per sheet in `tools/map_source/landsd/ref_textured/index/<SHEET>_cd.json`) and downloads **only** the exact textured building folders (`...A0`) matching the block's non-textured `GLTF0` IDs (`...C0`) — ~20–30 MB per block instead of 1.5 GB per sheet:

```sh
.venv-city/bin/python tools/city/facades/extract_block_refs.py <block_name>
```

### Step 2 — Gather Dual Visual References (LandsD GLTF + Google Street View)
1. **LandsD 4-side orthographic elevations & street views** (gives 360° geometry, 5 m height rulers, upper floors, and blank party walls):

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
  --python tools/city/facades/render_ref_sheets.py -- <block_name>
.venv-city/bin/python tools/city/facades/compose_ref_sheets.py <block_name>
```

2. **Google Street View cross-reference (recommended for true daylight colors & lower-storey details):** LandsD's oblique aerial textures frequently have strong sunset/shadow color casts (e.g., making silver aluminum look bronze) or blurred lower shopfronts/podiums.
   - **Fastest path (API):** If `GOOGLE_MAPS_API_KEY` (with Street View Static API enabled) is set, pull clean, UI-free outdoor stills for all 4 perimeter streets in ~2 seconds:
     ```sh
     .venv-city/bin/python tools/city/facades/fetch_streetview.py <block_name>
     ```
   - **Fallback (no API key):** Convert `cameras.json` positions from game projection (`assets/map_data/district.json`) to WGS84 lat/lon + heading and use the `browser` subagent to capture 1 Street View shot per perimeter street.
   - Use Street View **strictly as temporary local visual reference** (git-ignored under `captures/facade_review/`) for daylight wall colors, podium cladding, and shopfronts—never commit, cache long-term, train models on, or ship Street View imagery.

Inspect both `captures/facade_review/<block>/ref_sheet_*.png` and the Street View cross-reference shots before authoring specs. Note for each building:
- Overall architectural type (`curtain_wall`, `ribbon`, `punched`, `paired`, `slot`, `louver`, `shopfront`, `blank`)
- Exact clean wall/cladding color(s) (main wall, spandrel, trim/mullion, podium cladding, roof)
- Floor rhythm (ground shopfront height, podium height, typical floor height, bay width)
- Window geometry (horizontal ribbon vs. punched/paired vs. curtain-wall pilasters, horizontal sun-shading ledges, glass tint)
- Per-side differences (street-facing front vs. blank concrete party/core walls; horizontal sub-ranges `u0_frac..u1_frac` for side service cores)
- Podium/tower pairs (LandsD splits podium `...02...` and tower `...01...` into two IDs; check `landsd_m13` vs `manifest_ground` so podium-mounted towers keep their true surveyed elevation above the podium)

### Step 3 — Author Per-Building Specs & Generate Block Atlas + Blender Scene
1. Create or refine `tools/source/city/facades/<BID>.json` for every building in the block.
2. Generate the crisp per-block textures (`albedo`, `pbr`, `emit_color`, and `atlas.json` at 16 px/m):

```sh
.venv-city/bin/python tools/city/facades/build_facade_atlas.py <block_name> --ppm 16
```

3. Apply semantic face classification + metric UV projection in Blender, save an inspectable `.blend`, render Day + Night views from the exact `cameras.json` poses, and build side-by-side comparison boards:

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
  --python tools/city/facades/apply_block_facades.py -- <block_name>
.venv-city/bin/python tools/city/facades/compose_comparison.py <block_name>
```

#### Semantic Face Classification Rules (Mandatory)
Because LandsD meshes are unwelded triangle soups containing 3D-modeled pipes, exhaust ducts, AC boxes, awnings, and canopies, faces **must** be segmented into **connected coplanar vertical islands** (5 cm vertex proximity + normal dot > 0.94) before classification—never bucket disconnected faces by plane offset alone:
- **`roof`** (`normal.z > 0.55`): Clean flat roof tile/membrane color, no windows.
- **`soffit`** (`normal.z < -0.55`): Shaded wall/ceiling tint, no windows.
- **`skirt`** (below surveyed `ground` elevation): Clean dark concrete plinth, no windows.
- **`duct`** (connected island with sparse bounding box `fill_ratio < 0.44` and `effective_thickness = area / max(u_span, z_span) < 1.85 m`, e.g., L-shaped exterior exhaust pipes and chases): Clean metallic/neutral duct swatch, **never stamped with windows**.
- **`podium_trim` / `trim`** (connected island with `z_span < 2.2 m`, `u_span < 1.7 m`, `area < 6.5 m²`, or `effective_thickness < 1.35 m`, excluding ground shopfronts—catches 3D AC boxes, projecting awning/canopy strips, balcony rails, and narrow piers): Clean podium-matched or tower-matched trim swatch, **never stamped with windows**.
- **`party_wall`** (`blank`): Island marked `"blank"` in spec OR whose outward BVH raycast hits another building in the block within `2.0 m` (≥60% hit rate): Clean solid wall color, **never stamped with windows**.
- **`facade`** (`side:N/S/E/W`): Remaining exterior vertical wall islands mapped with exact metric UVs matching the elevation sheet left-to-right orientation (`S`: `+X`, `N`: `-X`, `E`: `+Y`, `W`: `-Y`).

### Step 4 — Blender Side-by-Side Visual QA (Iterate Until Approved)
Inspect every board in `captures/facade_review/<block>/compare_*.png` (and optionally open `captures/facade_review/<block>/<block>_preview.blend` in Blender) against this checklist:
- [ ] Wall colors match the real building's clean dominant hue (no washed-out grey drift, no muddy grime).
- [ ] Window shapes (ribbon vs. punched vs. curtain wall), proportions, and vertical floor count match the reference.
- [ ] Podiums, ground-floor shopfronts, and paired podium/tower IDs align cleanly with the road surface.
- [ ] Zero fake windows on canopy edges, parapets, pillars, soffits, roofs, or occluded party walls.
- [ ] Clear PBR material contrast: matte walls (`roughness ~0.82–0.90`) vs. glossy sky-reflecting glass (`roughness ~0.06–0.12`).
- [ ] Night render shows plausible, warm/cool varied interior window glow with dark structural mullions/walls.

Iterate Steps 3–4 until the user approves the Blender renders.

### Step 5 — Port Approved Block to Godot & Verify (After Blender Sign-Off)
1. Rebuild the block GLB via `tools/city/build_blocks.py` (polished blocks export with their real UVs and clean facade material; unpolished blocks retain procedural fallback).
2. Re-import and assemble (`assemble_city.gd`) and ensure `scripts/render_modes.gd` binds the polished-facade shader (preserving the block atlas while driving `night`, `lit_fraction`, `shop_open`, and `wet` uniforms).
3. Capture Godot street views (day + night) to verify AgX color parity and zero geometry/collision regressions.
4. Mark `<block_name>` complete in `tools/source/city/facades/progress.json`.
