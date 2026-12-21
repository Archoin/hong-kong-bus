---
name: city-block-retexture
description: >-
  Rebuild and polish Hong Kong city blocks using the v4 Clean Parametric 3D
  Architectural Pipeline (build_clean_arch_v4.py + arch_wall_v4/arch_glass_v4
  shaders + block_pipeline.py 5-gate CLI) and scalable tiered multi-agent
  production (parallel Helium first pass -> batch human review -> Neon Medium
  or Neon High escalation). Use when scaffolding, polishing, reviewing, or
  scaling Hong Kong city blocks into Godot.
---

# City Block Architectural Rebuild Workflow (v4 — Parametric 3D + Scalable Tiered Agents)

> **2026-12-21:** the old building models, specs and approvals were removed (tag `city-before-building-purge`). Follow [the per-block guideline](../../../docs/CITY_BLOCK_GUIDELINE.md) first. Do not restore anything from before that tag.

This skill governs scalable, shippable-quality rebuilding of Hong Kong city blocks (`block_X_Z`) from surveyed Lands Department manifests into crisp, dirt-free, bay-aligned 3D architecture for Godot 4.6 Forward+.

## Why v4 Replaced Photogrammetry Mesh Painting

Painting a 10 px/m flat atlas onto raw LandsD photogrammetry meshes produces misaligned 2F cuboids (photogrammetry models awnings/billboards as chunky solid boxes), arbitrary texture seams, and windows crossing setbacks or party walls.

**v4 (`arch_v4`) builds clean, watertight parametric 3D architectural tiers strictly inside each building's surveyed footprint and height:**
- **Single unified bay grid per facade:** True 3D recessed window reveals (`14–24 cm`), continuous vertical piers and horizontal spandrels, slim metallic mullions, harmonious canopies (`<= 0.55 m` thick, banning chunky 2F cuboids) with warm night under-canopy soffit strips, 3D-boxed lightboxes, framed billboards, optional classical portico columns, and raised roof parapets.
- **256+ px/m material sharpness:** `assets/shaders/arch_wall_v4.gdshader` samples seamless 512×512 Tier-1 PBR textures (`assets/city/materials/facade_kit/`) directly on bay-aligned mesh UVs tinted by vertex `COLOR.rgb`.
- **Zero-bleed glass & night lighting:** `assets/shaders/arch_glass_v4.gdshader` renders daytime Fresnel reflections and coherent suite-grouped warm HK office/residential night interiors on dedicated recessed glass planes.
- **100% collision & manifest invariance:** `tools/city/build_blocks.py` computes surveyed manifest records and collision hulls from the raw LandsD geometry while exporting the clean `arch_v4` visual meshes, keeping `./tests/run_checks.sh` (`test_city_blocks`, `test_city_collision`, `test_street_fit`) 100% green.

> **Benchmark:** `block_5_2` (16 active buildings, 1 orphaned footbridge stub omitted, `36,032 tris`, `0.66 s` build) passed Gate 5 human sign-off on this exact pipeline.

---

## Non-Negotiable Rules

1. **Inspect real Hong Kong references first (`AGENTS.md`):** Always run Gate 1 (`refs`) to inspect LandsD 4-side elevation sheets (`ref_sheet_<BID>.png`) AND collect/inspect real HK street photos (`captures/facade_review/<block>/street_refs/`) before authoring colors, setbacks, canopies, or storefronts. Record references in each `<BID>.json`.
2. **Clean stylized architectural realism (`docs/ART_STYLE_GUIDE.md`):** Crisp, dirt-free PBR exteriors (never add artificial grime). On regular (non-landmark) buildings (75%+ target), clean unbroken geometry and human architectural alignment take priority over literal photogrammetry quirks. Choose oversimplification over overcomplication.
3. **Comical ground-floor storefronts, zero carved interiors (`.agents/skills/hk-comical-shopfronts/SKILL.md`):** Use the shared crisp high-res storefront kit (`assets/city/facades/hk_comical_shopfronts_*.png`) and multi-aspect ad placeholder (`assets/city/facades/hk_ads_placeholder_*.png`). Never pre-render text or storefront art into a low-res per-block atlas.
4. **Trademark safety (`docs/BRAND_ALTERNATIVES.md`):** Keep real public street names on official HK corner street-name plates, but fictionalize all commercial brands, banks, towers, and shop signs using `docs/BRAND_ALTERNATIVES.md` and `tools/source/city/facades/hk_brands.json`.
5. **Human Gate 5 only:** Agents NEVER self-approve a block in `tools/source/city/facades/progress.json`. Only run `block_pipeline.py approve` after explicit human visual sign-off on the Gate 4 HTML report and 25 s orbit video.
6. **Keep `assets/city/collision/` untouched:** `assemble_city.gd` re-saves collision `.scn` files with fresh sub-resource IDs even when hulls are unchanged. Always restore with `git checkout -- assets/city/collision/` unless a hull intentionally changed.
7. **Official CSDI + the LandsD survey as single source of truth for roads & sidewalks (`.agents/skills/hk-csdi-roads/SKILL.md`, order of work in `.agents/skills/hk-city-rebuild/SKILL.md`):** Drive carriageway, footway/sidewalk, side/back lane, and kerb boundaries from **official Hong Kong Highways Dept. CSDI `Pavement Polygon` data** (`hyd_rcd_1632210918434_60749`) draped onto the LandsD `TERRAIN(TB)` survey at 0.25 m (`tools/city/survey_surface.py`), not the averaged 2 m `terrain_heights.bin`. Pavements, kerbs and stairs belong to the ground pass; a building's ground floor stops at its face. Do NOT treat buffered `district.json` road widths as authoritative — they overlap real HK sidewalks on curves and slopes.

---

## Tier-1 Shared Assets & Core Scripts

| Asset / Script | Role |
|---|---|
| `tools/city/facades/block_pipeline.py` | Canonical 5-gate CLI (`refs`, `scaffold`, `validate`, `build`, `qa`, `approve`, `integrate`) |
| `tools/city/facades/scaffold_block_v4.py` | Deterministic OBB, street-grid `angle_deg`, party-wall detection, complexity triage & starter `arch_v4` spec generator |
| `tools/city/facades/validate_facade_spec.py` | Hard Gate 2 validator (enforces references, materials, `arch_v4` canopy thickness `<= 0.55 m`, valid tiers/shop kinds/ad panels) |
| `tools/city/facades/build_clean_arch_v4.py` | Parametric 3D architectural builder (recessed windows, tiers, canopies, lightboxes, framed billboards, portico columns, parapets) |
| `tools/city/facades/build_v3_signboards.py` | 16-slot crisp `1024×256` Traditional HK Chinese/English signboards (`Songti.ttc` index 2 for Traditional HK glyphs) |
| `tools/city/facades/build_shopfront_kit.py` | Shared 8-bay comical HK shopfront & travertine `bank_lobby` textures (`hk_comical_shopfronts_*.png`) |
| `tools/city/facades/build_ads_placeholder.py` | Shared multi-aspect `2048×1024` `"Ads to be added / 廣告位招租"` framed billboard atlas |
| `assets/shaders/arch_wall_v4.gdshader` | Bay-aligned Tier-1 PBR facade wall shader (512×512 `facade_kit` + vertex tint) |
| `assets/shaders/arch_glass_v4.gdshader` | Recessed glass shader with daytime Fresnel + suite-grouped warm night lighting |
| `scripts/render_modes.gd` | Runtime material & VoxelGI wiring (`ArchWallV4_*`, `ArchGlassV4`, `ArchSoffitGlowV4`, `BLOCK_VOXEL_GI_SPECS`, `BLOCK_PROBE_SPECS`) |

---

## Canonical 5-Gate Per-Block CLI

```sh
# Gate 1: Extract LandsD 4-side elevation sheets & print building summary
.venv-city/bin/python tools/city/facades/block_pipeline.py refs <block>

# Gate 1b: Triage block complexity (dry run) & scaffold Gate-2-ready arch_v4 starter specs
.venv-city/bin/python tools/city/facades/block_pipeline.py scaffold <block> --triage-only
.venv-city/bin/python tools/city/facades/block_pipeline.py scaffold <block> --street "<Street Name>"

# (Inspect ref sheets + street_refs/, then refine tools/source/city/facades/<BID>.json)

# Gate 2: Hard validation (0 errors required)
.venv-city/bin/python tools/city/facades/block_pipeline.py validate <block>

# Gate 3: Build signboards + compact atlas + Blender arch_v4 GLB + Godot import + VoxelGI
.venv-city/bin/python tools/city/facades/block_pipeline.py build <block>

# Gate 4: Render 6 fixed Godot Forward+ QA shots + 25s orbit MP4 + side-by-side HTML report
.venv-city/bin/python tools/city/facades/block_pipeline.py qa <block>

# Gate 4b (MANDATORY for review reports): Exact camera-matched Google Street View vs in-game comparison
# Uses captures/facade_review/<block>/streetview_shots.json (see hk-streetview-refs skill)
/Applications/Godot.app/Contents/MacOS/Godot --path . \
  --script tools/city/facades/capture_matched_streetview.gd -- <block>

# Gate 5 (ONLY after human visual sign-off):
.venv-city/bin/python tools/city/facades/block_pipeline.py approve <block> --area "<District / Streets>" --notes "<Summary>"
```

---

## Scalable Tiered Multi-Agent Production Workflow

Run city expansion in **waves of 3–6 blocks**, optimizing cost and throughput by delegating routine first passes to **Helium** in parallel, batching human review, and reserving **Neon Medium / Neon High** strictly for escalated defects and hero landmarks.

```
[0. Coordinator Triage]  scaffold_block_v4.py --triage-only on candidate wave
          │
          ▼
[1. Parallel Helium First Pass]  (3–6 isolated worktrees/branches concurrently)
    • Gate 1 refs + real HK street_refs/ + Gate 1b scaffold
    • Match real HK colors, materials, tiers, canopies, shopfronts, signboards, ad panels
    • Gate 2 validate -> Gate 3 build -> Gate 4 QA (6 shots + 25s orbit MP4 + HTML)
    • Self-audit & emit Gate 4 Handoff Card (PASS_READY or ESCALATE)
          │
          ▼
[2. Batch Human Review]  Watch orbit MP4s + qa_v3_report.html across all blocks in wave
    ├── Clean & Shippable ──────────────────────────► [4. Serialized Integration & Gate 5 Approve]
    ├── Moderate architectural / framing issues ────► [3a. Neon Medium Escalation]
    └── Hero landmark / non-rect / new 3D primitive ► [3b. Neon High Escalation]
```

### Phase 0 — Coordinator Triage (Before Dispatching a Wave)

Run `--triage-only` on candidate blocks to inspect building counts, dominant street angles, and automatic escalation flags:
```sh
for b in block_0_-2 block_-2_-3 block_-2_2 block_5_1 block_-1_-3 block_-1_1 block_6_1; do
  .venv-city/bin/python tools/city/facades/block_pipeline.py scaffold "$b" --triage-only
done
```
- **Best Helium wave candidates:** Regular rectangular street blocks (`HELIUM_FIRST_PASS -> HUMAN REVIEW`) and mixed blocks where Helium can finish all regular neighbors cleanly while boxing hero buildings for later upgrade.
- **Pre-flag for likely Neon High:** Blocks with mega-complexes (`tris >= 4000`, e.g. IFC / Exchange Square), iconic P0 heritage landmarks (95%+ target), or heavily non-rectangular curved/angled towers (`fill < 0.65`).

### Phase 1 — Parallel Helium First Pass (3–6 Blocks Concurrently)

Launch one Helium agent per block in an **isolated branch / shared workspace** (`feat/block-<X>-<Z>`). Use the exact prompt template in `references/tiered_agent_prompts.md`.

#### Strict Parallel File-Ownership Rules (Zero Merge Conflicts)
A parallel Helium worker **MAY ONLY create or edit** files belonging exclusively to its assigned `<block>`:
- `tools/source/city/facades/<BID>.json` (only `<BID>`s listed in `tools/source/city/blocks/<block>.json`)
- `assets/city/facades/<block>_*` (atlas, signboards)
- `assets/city/blocks/<block>.glb` and `assets/city/manifests/<block>.json`
- `assets/city/gi/<block>_voxelgi_{day,night}.res` (if GI spec already registered)
- `captures/facade_review/<block>/*` and `captures/render_experiment/<block>/*` (git-ignored QA outputs)

A parallel Helium worker **MUST NEVER commit edits to shared files**:
- `tools/city/facades/*.py` or `*.gd` (pipeline scripts, `qa_block_shots.gd`, `record_block_orbit.gd`)
- `assets/shaders/*.gdshader` or `scripts/render_modes.gd`
- `scenes/city/district_blocks.tscn` or `assets/city/collision/*` (run `git checkout -- scenes/city/district_blocks.tscn assets/city/collision/` after Gate 4 QA and before committing the block branch!)
- `tools/source/city/facades/progress.json` or `assets/city/city_index.json`

#### What Helium Must Do Per Block
1. Run `block_pipeline.py refs <block>` and inspect every `ref_sheet_<BID>.png`. Collect 3–6 real HK street photos into `captures/facade_review/<block>/street_refs/` covering each perimeter street.
2. Run `block_pipeline.py scaffold <block> --street "<Perimeter Streets>"`.
3. Refine every `<BID>.json` against the real HK references:
   - **Omit orphaned survey stubs:** If a tiny detached lift/footbridge stub (`area < 25 m²`, flagged `detached_shaft_or_stub_candidate`) floats detached in mid-air or sits on a walkway without a real building, set `"omit_in_build": true` (same as `B342151611801063C0` in `block_5_2`).
   - **Align street lines:** Check `arch_v4.obb_override` across adjacent buildings on the same street; snap buildings within `1.2 m` of the shared street line so facades form a crisp, human-aligned Hong Kong street wall.
   - **Match real daylight materials & colors:** Pick from the 8 Tier-1 presets (`precast_stone`, `granite_ashlar`, `hk_mosaic_tile`, `curtain_wall_spandrel`, `anodized_metal_cassette`, `painted_concrete`, `terracotta_brick`, `brushed_aluminum`).
   - **Set harmonious ground floors:** Keep `ground_floor.<side>.height_m` consistent (`4.4–5.2 m`) along continuous shopfront rows, `canopy_thick_m` between `0.28–0.42 m` (never `> 0.55 m`), and select `shop_kind` (`bank_lobby`, `cafe`, `bakery`, `pharmacy`, `noodle_roast`, `cha_chaan_teng`, `convenience`, `pawn_jewelry`) matching real street trades.
   - **Add verified signboards & billboards only:** Add trademark-safe `signboards` (`docs/BRAND_ALTERNATIVES.md`) and `ad_panels` (`kind: "placeholder"`) ONLY where real refs show facade signboards/billboards—never invent clutter.
   - **Match setbacks cleanly:** Add 2–3 `arch_v4.tiers` (`insets: {"E": ..., "W": ..., "N": ..., "S": ...}`) where ref sheets clearly show a podium + recessed tower.
4. Run `block_pipeline.py validate <block>`, `block_pipeline.py build <block> --skip-gi` (if `BLOCK_VOXEL_GI_SPECS` doesn't yet list `<block>`), and `block_pipeline.py qa <block>`.
5. Inspect all 6 PNGs (`captures/facade_review/<block>/qa_v3/*.png`) and key frames of the 25 s orbit video (`captures/render_experiment/<block>/<block>_orbit_review.mp4`).
6. Restore shared files (`git checkout -- scenes/city/district_blocks.tscn assets/city/collision/`), commit per-block files on the branch, and output the **Gate 4 Handoff Card** (see `references/tiered_agent_prompts.md`).

### Phase 2 — Batch Human Review & Escalation Routing

Inspect the batch's `captures/facade_review/<block>/qa_v3_report.html` (which embeds the 25 s orbit MP4 + 6 fixed shots + real HK street refs) and each worker's Handoff Card:

| Review Outcome | Route To | Typical Triggers |
|---|---|---|
| Clean alignment, authentic colors, crisp Day+Night, no camera clipping | **Approve & Integrate** | Regular blocks with straight street walls and clean canopies |
| Moderate defects fixable via spec/camera tuning | **Neon Medium** | Misaligned street wall or canopies, wrong setbacks/tiers, floating or overlapping signboards/billboards, bad default orbit/QA camera angles (e.g. blocked by flyover/walkway), blown-out night emissives, sloped/hillside ground-floor mismatch |
| Architectural complexity beyond standard box tiers | **Neon High** | Iconic P0 hero landmarks (95%+ fidelity), mega-complexes (`tris >= 4000`, e.g. IFC / Exchange Square), curved/chamfered/diagrid/octagonal towers (`fill < 0.65`), heritage colonnades/verandas (e.g. Western Market), or adding new reusable 3D primitives to `build_clean_arch_v4.py` |

### Phase 3 — Escalation Passes (Neon Medium & Neon High)

- **Neon Medium Escalation:** Starts directly on the Helium branch (never from scratch). Reads the human review feedback + Handoff Card, adjusts `arch_v4` tiers/OBBs/zones/signboards/billboards, adds verified unobstructed camera presets to `BLOCK_QA_SHOTS` (`qa_block_shots.gd`) and `BLOCK_ORBIT_PRESETS` (`record_block_orbit.gd`) when default cameras clip flyovers/bridges, rebuilds, re-renders Gate 4 QA, and returns for human review.
- **Neon High Escalation:** Owns P0 hero architecture or reusable engine/builder upgrades:
  - May extend `tools/city/facades/build_clean_arch_v4.py` with clean, reusable primitives (e.g. chamfered/cylindrical towers, arched heritage bays, stepped crowns, double-height sky lobbies, hillside stepped podiums) while keeping `block_5_2` regression-free.
  - For true one-off P0 heritage landmarks where parametric boxes cannot hit 95%+ fidelity, may author a clean custom Blender mesh (`arch_v4.custom_mesh` or dedicated hero override) inside the surveyed footprint and collision hull.

### Phase 4 — Serialized Coordinator Integration & Gate 5 Sign-Off

Once a wave's blocks pass human visual review (either directly from Helium or after Neon escalation), run **one** serialized integration pass on the main feature branch:

1. Merge approved block branches (`git merge --no-ff feat/block-...` — zero conflicts because workers touched only per-block files).
2. Add the wave's `BLOCK_VOXEL_GI_SPECS`, open-air `BLOCK_PROBE_SPECS` (`scripts/render_modes.gd`), and any custom `BLOCK_QA_SHOTS` / `BLOCK_ORBIT_PRESETS` once in a single clean commit.
3. Run serialized Godot import, scene assembly, and VoxelGI baking for the whole wave:
   ```sh
   .venv-city/bin/python tools/city/facades/block_pipeline.py integrate block_0_-2 block_-2_-3 block_-2_2
   git checkout -- assets/city/collision/
   ```
4. Run full regression checks:
   ```sh
   ./tests/run_checks.sh
   ```
5. Record Gate 5 human approval for each approved block:
   ```sh
   .venv-city/bin/python tools/city/facades/block_pipeline.py approve <block> --area "<Area>" --notes "<Notes>"
   ```
6. Commit the integrated wave cleanly.

---

## `arch_v4` Spec Quick Reference (`tools/source/city/facades/<BID>.json`)

```json
{
  "id": "B342111606801063C0",
  "block": "block_5_2",
  "workflow_version": 4,
  "role": "regular",
  "omit_in_build": false,
  "elevation_axes": { "angle_deg": 36.3, "dimensions_m": [27.0, 18.3] },
  "arch_v4": {
    "obb_override": { "ne0": 0.0, "ne1": 27.0, "nw0": 0.0, "nw1": 18.3 },
    "exposed_sides": ["E", "W", "N", "S"],
    "parapet_h": 1.6,
    "crown_material": "granite_ashlar",
    "crown_color": "#585652",
    "tiers": [
      { "z0": 0.0, "z1": 14.0, "insets": {}, "core_material": "granite_ashlar", "core_color": "#4e4c48" },
      { "z0": 14.0, "z1": 124.4, "insets": { "E": 1.4, "W": 1.0 }, "core_material": "curtain_wall_spandrel", "core_color": "#3c4c58" }
    ],
    "ground_floor": {
      "E": {
        "height_m": 4.8,
        "material": "granite_ashlar",
        "wall": "#343230",
        "frame": "#5a5854",
        "canopy": true,
        "canopy_depth_m": 1.35,
        "canopy_thick_m": 0.34,
        "canopy_color": "#3a3c40",
        "shop_kind": "bank_lobby",
        "portico_columns": false,
        "mix_shutter_cat": false
      }
    }
  },
  "signboards": [
    { "side": "E", "z0": 4.85, "z1": 6.1, "u0": 0.12, "u1": 0.88, "title_zh": "中環匯豐坊", "title_en": "CENTRAL EXCHANGE", "bg": "#1e3a52", "fg": "#f4efe2" }
  ],
  "ad_panels": [
    { "side": "W", "z0": 5.2, "z1": 10.2, "u0": 0.10, "u1": 0.90, "kind": "placeholder" }
  ],
  "references": [
    "captures/facade_review/block_5_2/ref_sheet_B342111606801063C0.png",
    "captures/facade_review/block_5_2/street_refs/connaught_rd.jpg"
  ],
  "sides": { "E": { "zones": [ ... ] }, "W": { "zones": [ ... ] }, "N": { "blank_swatch": true }, "S": { "blank_swatch": true } }
}
```

### Common Pitfalls & Guardrails
- **Never exceed `canopy_thick_m: 0.55`:** Enforced by `validate_facade_spec.py` to prevent chunky 2F photogrammetry cuboids.
- **No glass slivers above canopies:** Make sure ground-floor `shopfront`/`lobby` zone `z1` matches `ground_floor.<side>.height_m` (e.g. `4.8 m`), followed by a `blank` fascia/spandrel band (`4.8..5.3 m`) before the first upper window zone.
- **Hillside / elevated bases (`hillside_contoured_podium` / `elevated_or_sloped_base` flags):** Follow [hk-hillside-slopes](../hk-hillside-slopes/SKILL.md) whenever `scaffold_block_v4.py --triage-only` flags `hillside_contoured_podium` (`slope_span > 8 m`, `tris >= 1500`, `h < 45 m` → hybrid `"use_survey_mesh": true` + inward Solidify) or `elevated_or_sloped_base` (`4 m < slope_span <= 8 m` → `terrain.bin` per-bay doorway entry steps and extended column plinths).
- **Unobstructed QA cameras:** Default auto-generated cameras in `qa_block_shots.gd` and `record_block_orbit.gd` may sit behind an elevated walkway or flyover parapet; flag this in the Handoff Card so Neon Medium or the Coordinator adds verified street-lane waypoints.

## Prompt Templates & Handoff Format

See `references/tiered_agent_prompts.md` for copy-pasteable prompts for **Helium First-Pass Workers**, **Neon Medium Escalation**, **Neon High Escalation**, and the **Gate 4 Handoff Card**.
