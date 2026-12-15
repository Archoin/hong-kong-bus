# Reusable Facade Workflow (v3) — Handoff Plan

**Created:** 15 December 2026  
**Baseline on `main`:** `5b96619` (`codex/central-sheung-wan-pbr-pv`, fast-forwarded into `main`)  
**Archive / comparison branch (unmerged):** `codex/pv-eight-blocks` (`221bb96`)

This document records Steps 2 and 3 of the post-review plan so a fresh session can build a clean, scalable Hong Kong building pipeline without repeating the fragmentation seen on `codex/pv-eight-blocks`.

---

## Context & Why `codex/pv-eight-blocks` Was Held Back

- `main` now includes the full 1:1 scale city, Free Roam + PBR mode, Western Market arcades, Hollywood Road & corridor streets, Fake 2D HDR neon optimization (`4821f29`), the Bonham Strand / Wing Lok Street pilot (`5b96619`), and the Hong Kong reference-first rule ([AGENTS.md](../AGENTS.md)).
- `codex/pv-eight-blocks` (`221bb96`) was kept **unmerged** because it stacked three competing window mechanisms (`build_facade_atlas.py` 16 px/m PIL stripes, `fit_storeys.py` per-island lower-storey splitting that doubled atlas area from 40.2M to 76.8M px, and `shallow_windows.py` on 4 triangles of Wing On House), left `material: None` on 310/310 zones across 80 unapproved buildings, and stamped office windows onto utility boxes/lift shafts via blanket `uv_mode: "projected_heritage"`.
- **Keep `codex/pv-eight-blocks` intact** as a before-comparison baseline and source for selective cherry-picks below.

---

## Step 2 — Cherry-Pick Only Clean Infrastructure From `codex/pv-eight-blocks`

Start a fresh branch off updated `main`:

```sh
git checkout main
git checkout -b feat/facade-workflow-v3
```

Selectively pull **only** the clean, reusable utilities from `codex/pv-eight-blocks` (`221bb96`) — do **not** pull `fit_storeys.py`, `shallow_windows.py`, `window_study.gd`, or the 80 unapproved block atlases/GLBs:

| Source Commit | File(s) | Why Keep |
|---|---|---|
| `8ef22e7` | `tools/city/facades/survey_geometry.py` | Shared survey triangle builder so Python and Blender agree on geometry/indices |
| `2ef2a88`, `55143d5` | `tools/city/facades/bake_block_gi.gd`, `record_block_orbit.gd`, `encode_orbits.sh` | Multi-block batched VoxelGI baking and orbit capture |
| `923e914` | `BLOCK_VOXEL_GI_SPECS` & `BLOCK_PROBE_SPECS` entries in `scripts/render_modes.gd` | Ready-to-use GI/probe coordinates for the 8 Central & Sheung Wan blocks (enable per block as each passes QA) |
| `923e914`, `ec59530` | Wikimedia photo URLs in `docs/PV_EXPANSION_REFERENCES.md` | Curated real HK photo links for the 8 blocks (preserve under `AGENTS.md` reference rules) |

---

## Step 3 — Build the Reusable v3 Facade Workflow

Follow [AGENTS.md](../AGENTS.md) (real Hong Kong references first) and [CITY_REBUILD_PRIORITIES.md](CITY_REBUILD_PRIORITIES.md) throughout. Separate **city-wide look-dev (Tier 1, done once)** from **per-block production (Tier 2, repeatable and gated)**.

### Tier 1 — Shared "HK Building Kit" (Build Once, Reuse Everywhere)

1. **Shared Tiling PBR Material Library (6–8 architectural presets)**
   - Seamless high-res detail maps (albedo micro-variation, roughness, crisp normal) shared across all blocks:
     - `granite_ashlar` / `precast_stone` (Central podiums, Wing On House, Exchange Square)
     - `anodized_metal_cassette` (bronze/silver cladding panels with crisp shadow joints — Chinachem Tower)
     - `hk_mosaic_tile` (Sheung Wan / Mid-Levels residential & mixed towers)
     - `painted_concrete` / `plaster` (tenements, retaining walls, service cores)
     - `curtain_wall_spandrel` (tinted office glass/metal bands)
     - `red_brick` (heritage facades)
   - Building JSONs specify `material` + base tint + scale — never flat untextured solid colors.

2. **Unified Godot PBR Facade & Window Shader (`assets/shaders/facade_v3.gdshader`)**
   - Replaces flat 16 px/m baked PIL window stripes and 5-band night gradients across all polished blocks:
     - **Glass finish:** true low roughness (`0.03–0.08`) + Fresnel reflections driven by district `ReflectionProbe` and sky.
     - **Interior depth:** fragment-shader interior mapping (recessed ceiling light strips, blinds/curtains, back-wall parallax — zero extra geometry; see parallax math pattern in `.agents/skills/hk-comical-shopfronts/references/paper_theater_parallax.gdshader`).
     - **Coherent night lighting:** floor/suite-grouped lighting (3–8 contiguous office bays; per-flat residential warmth) driven live by the game clock in `scripts/render_modes.gd`, not random single-pane checkerboards.

3. **Finite Parametric 3D Relief Presets (`tools/city/facades/build_facade_relief.py`)**
   - Clean, non-colliding, JSON-driven architectural extras instead of per-street one-off forks:
     - Vertical ribs / sunshade fins (e.g., Wing On House, sawtooth offices)
     - Horizontal slab ledges and recessed podium soffits/columns
     - Ground-floor shopfront frames and verified signage

4. **Hard Automated Validator (`tools/city/facades/validate_facade_spec.py`)**
   - Fails fast before build/export if any guardrail is violated:
     - Every non-blank zone must specify a valid `material` preset.
     - Atlas size hard-capped (e.g., max `4096×4096` per block).
     - Utility boxes, lift shafts, and party walls cannot receive blanket `projected_heritage` window projections.
     - Zero real commercial trademarks (checked against `docs/brand_alternatives.csv`).
     - Every building JSON must record real HK reference paths/URLs (per `AGENTS.md`).

### Tier 2 — Strict 5-Gate Per-Block Pipeline (`tools/city/facades/block_pipeline.py`)

Expose one canonical CLI entrypoint so future sessions cannot drift or skip QA:

| Gate | Command | Hard Exit Criteria |
|---|---|---|
| **1. Refs** | `refs <block>` | Extract LandsD 4-side sheets + gather street photos; classify every building as **Hero (P0)**, **Regular (P1/P2)**, or **Plain/Utility**. |
| **2. Spec** | `validate <block>` | All `<BID>.json` files pass schema, material, atlas-cap, reference, and trademark validation with 0 errors. |
| **3. Build** | `build <block>` | Compact block layout/atlas → Blender UV + parametric 3D relief → GLB export → Godot import + VoxelGI bake. |
| **4. QA** | `qa <block>` | Renders the exact same 6 fixed Godot shots (Day street ×2, Night street ×2, close-up window/material crop ×1, oblique ×1) alongside the real HK references. |
| **5. Approve** | Human sign-off | Only after visual approval does `tools/source/city/facades/progress.json` mark the block `approved`. |

---

## Execution Milestones for Next Session

1. **Milestone 1 — Prove v3 on 1 Benchmark Block**
   - Recommended stress-test block: **`block_5_2`** (Chinachem corner — anodized bronze tower, white stepped office, dark glass tower, corner cafe, and a lift shaft) or **`block_5_1`** (Wing On House + Three Exchange Square).
   - Deliver side-by-side Godot Day + Night street views comparing: Real HK Photo vs `codex/pv-eight-blocks` (`221bb96`) vs new v3 output.
   - Stop for user visual sign-off before touching any other block.
2. **Milestone 2 — Lock the Workflow & Retire Legacy Hacks**
   - Update `.agents/skills/city-block-retexture/SKILL.md` to mandate the 5-gate v3 pipeline and `validate_facade_spec.py`.
3. **Milestone 3 — Scale Up Cleanly**
   - Re-author and ship the 8 Central & Sheung Wan blocks (`block_5_1`, `block_5_2`, `block_6_1`, `block_0_-2`, `block_-1_-3`, `block_-2_-3`, `block_-1_1`, `block_-2_2`) through the locked 5-gate pipeline, then expand district by district.
