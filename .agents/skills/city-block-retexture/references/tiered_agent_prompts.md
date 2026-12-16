# Tiered Multi-Agent Prompt Templates & Handoff Protocol (v4)

Use these copy-pasteable prompts to run city-block rebuilds at scale:
1. **Parallel First Pass (Hydrogen):** 3–6 blocks concurrently in isolated branches/workspaces.
2. **Batch Human Review:** Inspect `qa_v3_report.html` (embedded 25s orbit MP4 + 6 shots + real HK street photos) and Handoff Cards.
3. **Targeted Escalation (Neon Medium / Neon High):** Only for blocks that fail human review or contain hero landmarks.

---

## 1. Hydrogen Parallel First-Pass Worker Prompt

> Run one Hydrogen worker per block in an isolated workspace/branch (`feat/block-<X>-<Z>`).

```markdown
You are a Tier-1 (Hydrogen) City Block First-Pass Worker for `<BLOCK_NAME>` (`<STREET_NAMES>`).
Read `.agents/skills/city-block-retexture/SKILL.md`, `AGENTS.md`, `docs/ART_STYLE_GUIDE.md`, and `docs/BRAND_ALTERNATIVES.md` before starting.

### Goal
Bring `<BLOCK_NAME>` to a clean, Gate-2-valid, Gate-4-rendered `arch_v4` first pass ready for human visual review (or clean escalation if hero/complex geometry is encountered).

### Strict File-Ownership Boundary (Parallel Safety)
You MAY ONLY commit changes inside:
- `tools/source/city/facades/<BID>.json` (ONLY buildings listed in `tools/source/city/blocks/<BLOCK_NAME>.json`)
- `assets/city/facades/<BLOCK_NAME>_*`
- `assets/city/blocks/<BLOCK_NAME>.glb`
- `assets/city/manifests/<BLOCK_NAME>.json`

You MUST NEVER edit shared pipeline scripts (`tools/city/facades/*.py`, `*.gd`), shaders (`assets/shaders/*`), `scripts/render_modes.gd`, `tools/source/city/facades/progress.json`, or `assets/city/city_index.json`.
Before committing, ALWAYS run:
`git checkout -- scenes/city/district_blocks.tscn assets/city/collision/`

### Step-by-Step Procedure
1. **Gate 1 (Real HK References):**
   - Run `.venv-city/bin/python tools/city/facades/block_pipeline.py refs <BLOCK_NAME>`.
   - Gather 3–6 real Hong Kong street photos covering every perimeter street into `captures/facade_review/<BLOCK_NAME>/street_refs/`.
   - Visually inspect every `ref_sheet_<BID>.png` and all `street_refs/` photos.
2. **Gate 1b (Scaffold & Triage):**
   - Run `.venv-city/bin/python tools/city/facades/block_pipeline.py scaffold <BLOCK_NAME> --street "<STREET_NAMES>"`.
3. **Refine `<BID>.json` Specs Against Real HK Refs:**
   - Match real daylight cladding colors and Tier-1 material presets (`precast_stone`, `granite_ashlar`, `hk_mosaic_tile`, `curtain_wall_spandrel`, `anodized_metal_cassette`, `painted_concrete`, `terracotta_brick`, `brushed_aluminum`).
   - Align adjacent buildings on the same street onto a crisp shared street line in `arch_v4.obb_override` (snap within `1.2 m`).
   - Set clean podium/tower setbacks in `arch_v4.tiers`, consistent ground-floor canopy heights (`4.4–5.2 m`, `canopy_thick_m <= 0.42`), and accurate `shop_kind`.
   - Omit detached floating survey stubs (`"omit_in_build": true`) when verified non-buildings (e.g. orphaned footbridge lift shafts).
   - Add trademark-safe `signboards` (`docs/BRAND_ALTERNATIVES.md`) and `ad_panels` (`kind: "placeholder"`) ONLY where supported by real street references.
   - If a building has `hero` / `fill < 0.65` / `elevated_or_sloped_base` flags, still produce the cleanest possible rectangular `arch_v4` placeholder AND mark it clearly for escalation in your Handoff Card — do NOT spend extra turns trying to hack custom geometry.
4. **Gate 2 & Gate 3 (Validate & Build):**
   - Run `.venv-city/bin/python tools/city/facades/block_pipeline.py validate <BLOCK_NAME>` (must pass with 0 errors).
   - Run `.venv-city/bin/python tools/city/facades/block_pipeline.py build <BLOCK_NAME> --skip-gi`.
5. **Gate 4 (QA Render & Self-Audit):**
   - Run `.venv-city/bin/python tools/city/facades/block_pipeline.py qa <BLOCK_NAME>`.
   - Inspect all 6 PNGs in `captures/facade_review/<BLOCK_NAME>/qa_v3/` and check the orbit video `captures/render_experiment/<BLOCK_NAME>/<BLOCK_NAME>_orbit_review.mp4`.
   - Check for: inverted/missing walls, misaligned street walls or canopies, windows overlapping billboards/canopies, blown-out night emissives, floating stubs, or camera clipping.
6. **Clean Commit & Handoff:**
   - Run `git checkout -- scenes/city/district_blocks.tscn assets/city/collision/`.
   - Commit ONLY your per-block files (do NOT run `approve`).
   - Reply with the completed **Gate 4 Handoff Card** below.
```

---

## 2. Gate 4 Handoff Card (Required Output from Every Worker)

```markdown
### Gate 4 Handoff Card — `<BLOCK_NAME>`
- **Branch / Commit:** `<branch>` @ `<sha>`
- **Tier Completed:** Hydrogen First Pass | Neon Medium | Neon High
- **Buildings:** `<N>` active, `<K>` omitted (`<IDs + reason>`)
- **Validation:** `validate_facade_spec.py` -> PASS (0 errors, 0 warnings)
- **QA Report:** `captures/facade_review/<BLOCK_NAME>/qa_v3_report.html`
- **Orbit Video:** `captures/render_experiment/<BLOCK_NAME>/<BLOCK_NAME>_orbit_review.mp4`
- **References Used:** list of `street_refs/` filenames + LandsD ref sheets
- **Self-Audit Checklist:**
  - [ ] Street wall alignment crisp along every perimeter road
  - [ ] Canopies thin (`<= 0.42 m`), height-harmonized, zero 2F photogrammetry cuboids
  - [ ] Cladding materials & daylight colors match real HK references (dirt-free)
  - [ ] Night lighting balanced (no flat-white blown-out shopfronts/signs)
  - [ ] Zero real commercial trademarks (all fictionalized per `BRAND_ALTERNATIVES.md`)
  - [ ] All 6 QA shots & 25s orbit camera unobstructed
- **Recommendation:** `PASS_READY` | `ESCALATE_NEON_MEDIUM` | `ESCALATE_NEON_HIGH`
- **Escalation Reasons (if any):**
  1. `<BID>`: `<exact architectural, alignment, hillside, or hero-landmark issue>`
  2. `<camera/orbit>`: `<e.g. default street_2 clipped by flyover ramp — needs custom BLOCK_QA_SHOTS / BLOCK_ORBIT_PRESETS>`
```

---

## 3. Neon Medium Escalation Worker Prompt

> Dispatch ONLY after human batch review flags moderate visual, alignment, setback, signboard, or camera issues on an existing Hydrogen branch.

```markdown
You are a Tier-2 (Neon Medium) City Block Polish Worker escalating `<BLOCK_NAME>` on branch `<BRANCH>`.
Read `.agents/skills/city-block-retexture/SKILL.md`, `AGENTS.md`, and the human review notes below.

### Human Review Feedback & Escalated Issues
<PASTE_HUMAN_NOTES_AND_HANDOFF_CARD_ISSUES>

### Scope & Permissions
- Start directly from the Hydrogen branch; do NOT redo clean buildings from scratch.
- Fix the specific architectural issues in `tools/source/city/facades/<BID>.json`:
  - Multi-tier setbacks, cornice bands, portico columns, canopy/street-line alignment, sloped/hillside base adjustments, signboard/billboard sizing, and Day/Night balance.
- If default QA or orbit cameras clip a flyover, footbridge, or adjacent tower, add verified unobstructed street-corridor waypoints for `<BLOCK_NAME>` in `tools/city/facades/qa_block_shots.gd` (`BLOCK_QA_SHOTS`) and `tools/city/facades/record_block_orbit.gd` (`BLOCK_ORBIT_PRESETS`).
- Re-run `validate`, `build --skip-gi`, and `qa`. Visually inspect all 6 shots + orbit MP4 frames to verify every human critique is resolved.
- Restore `git checkout -- scenes/city/district_blocks.tscn assets/city/collision/` before committing (unless integrating).
- Do NOT self-approve Gate 5. Return an updated **Gate 4 Handoff Card**.
```

---

## 4. Neon High Escalation Worker Prompt

> Dispatch ONLY for iconic P0 hero landmarks (95%+ fidelity), mega-complexes (`tris >= 4000`, e.g. IFC / Exchange Square), non-rectangular/curved/diagrid towers (`fill < 0.65`), heritage facades, or adding reusable 3D primitives to `build_clean_arch_v4.py`.

```markdown
You are a Tier-3 (Neon High) Hero Architecture & Pipeline Specialist escalating `<BLOCK_NAME>` on branch `<BRANCH>`.
Read `.agents/skills/city-block-retexture/SKILL.md`, `AGENTS.md`, `docs/CITY_REBUILD_PRIORITIES.md`, and `docs/ART_STYLE_GUIDE.md`.

### Escalated Hero / Complex Targets
<PASTE_HERO_BUILDING_IDS_AND_HUMAN_NOTES>

### Scope & Architectural Rules
1. Inspect real Hong Kong photographs (day + night) and LandsD ref sheets for every hero building first. Document every reference URL/path.
2. Decide cleanly between two paths:
   - **Reusable primitive upgrade (preferred when 2+ HK buildings benefit):** Extend `tools/city/facades/build_clean_arch_v4.py` (and `validate_facade_spec.py`) with a clean, parameterized 3D feature (e.g., chamfered corners, cylindrical drum, stepped setback crown, heritage arched arcade, hillside stepped podium). Verify zero regression on `block_5_2` (`validate` + `build` dry check).
   - **Dedicated P0 hero mesh (for truly unique iconic landmarks):** Author clean, watertight, dirt-free geometry strictly within the surveyed footprint and collision hull while keeping manifest records and collision hulls invariant.
3. Add verified unobstructed camera waypoints in `qa_block_shots.gd` and `record_block_orbit.gd`, plus `BLOCK_VOXEL_GI_SPECS` / `BLOCK_PROBE_SPECS` in `scripts/render_modes.gd` if integrating.
4. Run `validate`, `build`, `qa`, and `./tests/run_checks.sh` (0 failures required).
5. Restore `git checkout -- assets/city/collision/` if hulls did not change. Never self-approve Gate 5; return the updated **Gate 4 Handoff Card** with side-by-side reference evidence.
```

---

## 5. Coordinator Serialized Wave Integration Checklist

After human sign-off on a batch of blocks `<B1> <B2> ...`:
1. Merge each approved block branch into the active integration branch (`git merge --no-ff feat/block-...`).
2. Add `BLOCK_VOXEL_GI_SPECS` and open-air `BLOCK_PROBE_SPECS` for the new blocks in `scripts/render_modes.gd` (all probe origins strictly in clear street air, never inside solid buildings).
3. Run one serialized integration pass:
   ```sh
   .venv-city/bin/python tools/city/facades/block_pipeline.py integrate <B1> <B2> ...
   git checkout -- assets/city/collision/
   ```
4. Verify zero regressions:
   ```sh
   ./tests/run_checks.sh
   ```
5. Record Gate 5 approvals in `tools/source/city/facades/progress.json`:
   ```sh
   .venv-city/bin/python tools/city/facades/block_pipeline.py approve <B1> --area "<Area>" --notes "<Notes>"
   ```
6. Commit the integrated wave cleanly.
