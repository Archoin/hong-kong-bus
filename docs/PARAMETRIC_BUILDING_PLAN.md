# Parametric Building Architecture Plan (Hong Kong City)

> Status: Active — written before Round 2 implementation so every decision and metric can be checked against it without drifting.  
> Branch: `parametric_lake_approaches` (base commit `829fa628`)

## 1. Core Mandate & Why Round 1 Was Rejected

Round 1 prototypes (`approach1_archetypes.py`, `approach2_grammar.py`, `approach3_structural.py`) were rejected because:

1. **Wrong metric:** `integrity.py` mixes *survey accuracy* (shape difference, top height difference, legacy `marks/*.json` shop matching) with *brokenness*, and completely ignores `check_parts.py` crossing/doubled-face failures. Optimizing `integrity.py` rewarded overfitting raw survey bumps.
2. **Fix-after-build instead of correct-by-construction:** Round 1 generated boxes from noisy outlines and tried to patch them afterwards (`apart()`, `off_the_corner()`, post-hoc clamps). Result: 9–16/94 broken buildings, 58–122 m² floating pieces, 4–142 m² poking, and 23–41 shop faults.
3. **Raw box primitives instead of semantic architecture:** Geometry must NEVER be constructed from raw squares, rectangles, or boxes. Every piece of geometry must be an instance of a real Hong Kong architectural primitive (matching `part_kit.KINDS`), where construction rules make broken buildings impossible by construction.
4. **Missing primary HK AC unit:** Split-unit air-conditioner outdoor condensers (`ACOutdoorUnit` / `condenser` / 分體式冷氣機室外機) are more common than window AC units (`WindowAC` / `air conditioner`) in Hong Kong and must be the primary AC primitive.
5. **Incomplete visual comparison:** Round 1 omitted both the existing in-game build (`assets/city/near/<block>.glb`) and camera-matched real-world reference photos, showed ugly blue/orange `TODO:` debug stickers, clipped `block_-7_-2_cam1` against neighbouring block `-8_-2`, and had pitch-black walls on `block_-7_-2_cam2`.

---

## 2. Audit of Commit `829fa628` (`build_parts.py`)

### Keep
- `part_kit.Ledger` + 50 named `KINDS` across 9 groups (`body` 11, `roof` 9, `trim` 7, `added by owners` 6, `openings` 5, `street` 4, `signs` 4, `other` 3, `services` 1) — refuses unnamed triangles.
- `part_kit.family()` hierarchy (`building / front / floor / bay / part`) and `pick()` addressing.
- Explicit artwork `slots` export (`<block>_slots.json`) decoupling fictional HK branding from building geometry.
- Recursive split grammar `part_kit.cut()` (`~` flex weights, `repeat`, `between`).
- Unmodified strict checkers: `tools/city/integrity.py` and `tools/city/prototypes/check_parts.py`.

### Replace (Overfitting & Fragility)
- 1,041-line hand-tuned `tools/source/city/parts/block_-7_-2.json` (~350 lines of hard-coded rectangles on Soho 189 alone).
- `read_parts.py` 5 cm bump scraping (produces crossings on unseen blocks).
- `describe_facades.py` `facade_column_mix` (mismatched sills and heights).
- `street_level.py` raw GLB triangle splicing below a cut line.

### Verified Baseline (`build_parts.py`, 94 scored buildings + 1 pergola `B330261645301063C0`)

| Block | Hand CFG Lines | Bldgs | Integrity Mean | Area Wt | Broken | Crossings | Doubled m² | Hole m² | Hang m | Float m² | Poke m² | Pave m² | Shop Faults | Tris | Build s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `block_-7_-2` | 1,041 | 34 | 96.8 | 94.9 | 0 | 0 | 0.01 | 0.0 | 0.0 | 0.0 | 0.3 | 0.2 | 0 | 233,979 | 16.7 |
| `block_-6_-2` | 0 | 26 | 93.6 | 93.0 | 1 | 53 | 0.48 | 0.0 | 0.0 | 0.0 | 0.7 | 2.8 | 1 | 131,007 | 17.6 |
| `block_-1_5` | 0 | 34 | 92.8 | 88.7 | 1 | 31 | 1.37 | 2.5 | 2.5 | 0.0 | 6.9 | 0.0 | 2 | 214,410 | 22.1 |
| **Total** | **1,041** | **94** | **94.5** | — | **2** | **84** | **1.86** | **2.5** | **2.5** | **0.0** | **7.9** | **3.0** | **3** | **579,396** | **56.4** |

---

## 3. Decoupled Metrics (`tools/city/soundness.py`)

`tools/city/integrity.py` and `tools/city/prototypes/check_parts.py` stay **untouched**. New `tools/city/soundness.py` reuses `integrity.py`'s geometry measurements and `check_parts.py`'s `check()`, reporting three independent outputs:

### A. `soundness` (0–100) + hard `broken` boolean (ZERO tolerance for structural/visual defects)
A building or block is marked **`broken = True`** if ANY of these fail:
- `hole_m2 > 0.2`
- `crossing > 0` (`check_parts.py` fitting×fitting or fitting×glass pairs)
- `doubled_m2 > 0.1` (`check_parts.py` coplanar differing-colour faces)
- `flicker_pct > 1.0`
- `floating_m2 > 0.5`
- `on_nothing` (whole building floating over empty space without verified podium support)
- `hanging_m > 1.0`
- `sunk_m > 1.5`
- `poking_m2 > 0.5`
- `pavement_low_m2 > 0.5`
- `windows_crossed_bus > 0`
- `windows_cut_pct > 5.0`
- `window_jump_pct > 5.0`
- `blank_pct > 35.0`
- Self-consistent shopfront soundness failure against generated `<block>_slots.json` (when present): shopfront floats > 0.1 m above lowest pavement, canopy/sign cuts across shopfront opening or fascia, or shopfront wall steps roughly > 0.25 m
- Missing `part_kit.KINDS` coverage (< 100% of triangles mapped to valid semantic kinds, when `parts.json` is present)
- Wall daylight sRGB luminance outside `[0.35, 0.88]` (catches pitch-black or blown-out walls)

### B. `fidelity` (0–100, informational only — NEVER triggers `broken`)
- Survey section difference (`shape_difference_pct`)
- Top height difference (`top_difference_m`)
- Legacy `marks/*.json` shop matching

### C. Legacy `integrity` score
- Included alongside `soundness` and `fidelity` for direct historical comparison.

### D. Direct GLB mode (`--glb PATH`)
- Scores installed in-game `assets/city/near/<block>.glb` even without `parts.json` / `view.npz` (marking `check_parts` fields as `N/A` rather than `0`).

---

## 4. Semantic Architectural Primitives (`tools/city/prototypes/hk_primitives.py`)

**Hard rule:** Squares, rectangles, and raw boxes are **never** construction units for buildings. Every composer builds exclusively by assembling typed Hong Kong architectural primitives from `hk_primitives.py`, each mapped 1:1 to `part_kit.KINDS`.

### Legal Site & Correct-by-Construction Invariants
Every primitive receives a validated `LegalSite` and local wall/roof frame:
1. **Plan clipping:** `omega_ground` clipped against mapped carriageway/footway/lane polygons (`cls in (1, 2, 6)`) and neighbour footprints, with thin fin-strips opened away. `omega_upper` clipped against neighbour footprints (allowing legal overhangs above `min_overhang_y = gmax + 3.5 m`).
2. **Strict podium support:** A building starts above terrain ONLY if a verified neighbour/own podium roof lies within `[base - 1.5, base + 1.0]` m covering `>= 50%` of its footprint (and not in `missing_podiums.json`). Otherwise `foot = min(base, gmin) - 0.85` (never hangs over steep hillsides).
3. **Flush-welded contact (`TOUCH = 0.05 m` rule):** Every attached primitive's back/bottom mounting vertices sit strictly at `d = 0.0` (wall plane) or `y = roof_y` (roof plane) — never embedded `-0.15 m` behind the wall plane, so `integrity.py::loose()` never misclassifies it as floating.
4. **Disjoint-cell ownership:** Facade and street zones allocate non-overlapping `[u0, u1] × [y0, y1]` cells with explicit bracket/projection clearance boxes.
5. **Daylight wall luminance clamp:** Wall sRGB colours clamped to luminance `[0.42, 0.80]` with moderated saturation.
6. **Clean architectural street storeys (NO `TODO:` debug stickers):** `Shopfront`, `StairDoor`, and `VehicleOpening` render real architectural mullions, recessed glazing, roller shutters, kickplates, and fascias while still exporting exact artwork coordinates in `<block>_slots.json`.
7. **Shader-compatible walls:** `ShellWall` uses `uv2 = [finish * B.STEP_ID, 0]` and alpha `0.5` so Godot renders weathered stucco, small ceramic tiles, and stone panels correctly.

### Complete Semantic Primitive Catalog

| Group | Primitive | `part_kit.KINDS` | Notes & HK Reference |
|---|---|---|---|
| **Storeys & Crown** | `StreetStorey` | `street wall`, `overhang`, `soffit`, `ledge top` | Straight flush perimeter down to `foot` |
| | `PodiumStorey` | `wall`, `grooved cladding`, `louvre`, `ledge top` | Commercial/parking podium with transfer slab band |
| | `TypicalStorey` | `wall`, `floor line` | Watertight storey envelope on global height grid |
| | `RefugeStorey` | `wall`, `louvre`, `floor line` | Open/louvred fire refuge floor on towers > 60 m |
| | `RoofCrown` | `roof`, `terrace`, `soffit`, `parapet`, `coping`, `railing`, `roof house`, `roof door`, `water tank`, `satellite dish`, `sheet roof` | Inset parapet, neighbour-trimmed coping/railing, flush tank & stair house |
| **Street Level** | `Shopfront` | `street wall`, `window`, `sign box`, `slot` | Recessed glazed shop bay, fascia, kickplate, optional roller shutter (own `[0, L]` frame; zero `TODO:` sticker) |
| | `StairDoor` | `door surround`, `window`, `slot` | Tenement residential stair lobby door |
| | `VehicleOpening` | `street wall`, `louvre`, `slot` | Car park / loading bay shutter opening |
| | `Arcade` | `column`, `soffit`, `overhang` | Columns ONLY on footway (`cls == 2`), never carriageway, never blocking shop centres |
| | `Niche` | `street wall`, `soffit` | Shallow flush entry recess within structural bay |
| | `ConcreteCanopy` | `canopy` | Flush at `d = 0.0`, strictly above shopfront+fascia and below upper windows |
| | `HangingSign` | `hanging sign`, `slot` | Clear of canopy & adjacent shop openings; steel arms flush to wall |
| **Facade & Openings** | `CasementStrip` | `window`, `sill`, `hood`, `spandrel`, `open casement` | Tong lau / composite continuous window strip (Commons `00/07/08/09.jpg`) |
| | `PunchedWindow` | `window`, `sill`, `hood`, `open casement` | Masonry-framed residential/office punched opening (Commons `01.jpg`) |
| | `GlazedFront` | `curtain wall`, `spandrel`, `floor line` | Commercial curtain wall / ribbon glazing |
| | `Balcony` | `balcony`, `balcony door`, `railing` | Recessed door (`d = -0.72`) + flush railing (`d = -0.02`) + optional tucked `ACOutdoorUnit` |
| | `BayWindow` | `bay window`, `window`, `sill` | Emitted ONLY when exterior clearance >= 1.3 m and corner is non-concave |
| **Owner-Added & Services** | **`ACOutdoorUnit` (Primary AC)** | `condenser` | **Split-unit outdoor condenser (分體式冷氣機室外機):** cream casing, dark circular fan grille + guard bars, flush triangular steel brackets. Placed at **2–3× rate of `WindowAC`** on clear solid piers or beneath sills with full bracket-drop clearance verified (fixes Round 1's 204 crossings). |
| | `WindowAC` (Secondary AC) | `air conditioner` | Older tong lau only, mutually exclusive with `ACOutdoorUnit` in the same bay cell |
| | `RainShelter` | `sheet awning` | Corrugated sloped metal awning on flush triangular brackets (Commons `09.jpg`) |
| | `FlowerRack` | `rack`, `flower pot` | Steel cage under window sill with potted shrubs/flowers |
| | `Washing` | `washing` | Clothes pole & hanging garments clear of AC units and awnings |
| | `DrainPipe` | `drain pipe` | Vertical soil/waste pipe with floor collars on clear solid strip |
| **Landscape** | `TerraceGarden` | `planting` | Shrub trough along safe podium/terrace edges |
| | `PergolaGarden` | `pergola`, `planting` | Dedicated handler for `not_buildings.json` pergolas |

---

## 5. Mandatory Fuzz Gate (`tools/city/prototypes/fuzz_primitives.py`)

Before fitting any real block, `fuzz_primitives.py` generates **100 random valid synthetic scenes** spanning:
- Flat plots and 35° steep hillsides
- Narrow 1.5 m alleys between facing walls
- L-shaped concave corners
- Narrow 5 m tong lau tenements
- 140 m high-rise towers (> 60 m refuge floor triggered)
- Wide commercial podiums supporting setback towers

All 3 composers must pass:
- **`0 / 100` broken** on `soundness.py`
- **`0`** `check_parts.py` crossings
- **`0`** doubled face area > `0.05 m²`
- **`0`** holes, floating pieces, hanging walls, or blocked pavements

If any fuzzed scene fails, fix the **primitive construction rule** in `hk_primitives.py` (never patch the output scene) and re-run the fuzzer.

---

## 6. Three Semantic-Primitive Composer Approaches

All three approaches consume **zero lines of per-block hand-authored `parts/*.json`**, read only coarse building-level priors from the survey + ground facts + Wikimedia Commons palettes, and emit geometry exclusively via `hk_primitives.py`:

1. **Approach 1 — Clean Typology Composer (`tools/city/prototypes/fit_typology.py`)**
   - Classifies every building into 1 of 6 HK typologies (`utilitarian_low`, `commercial_curtain`, `podium_tower_residential`, `stepped_composite`, `tong_lau_strip`, `tong_lau_punched`).
   - Collapses massing to 2–3 clean nested legal tiers with strict footway inset and single building-wide floor height.
   - Composes typologically matched `hk_primitives` with conservative projections.

2. **Approach 2 — Split-Grammar Composer (`tools/city/prototypes/fit_grammar.py`)**
   - Preserves 1–3 sanitized nested legal tiers (podiums, setbacks, overhangs, roof houses) with thin noise bands merged and floating islands stripped.
   - Assigns geometric wall roles (`street_front`, `corner_return`, `lane_side`, `party_wall`).
   - Applies 8 reusable HK `part_kit.cut()` grammars emitting `hk_primitives` (`CasementStrip`, `PunchedWindow`, `Balcony`, `GlazedFront`, `ACOutdoorUnit`, `RainShelter`, `FlowerRack`, `Washing`, `DrainPipe`, `Shopfront`, `ConcreteCanopy`).

3. **Approach 3 — Structural-Bay Assembly Composer (`tools/city/prototypes/fit_bay_assembly.py`)**
   - Aligns outlines onto a shared building structural grid (preserving major chamfers > 15°) and solves an optimal bay pitch (`3.2–4.5 m`).
   - Places transfer slabs above podiums, `RefugeStorey` on towers > 60 m, and `Arcade` columns only on `cls == 2` footways.
   - Fills structural bays with pre-validated full-bay semantic assemblies (`TenementCasementBay`, `PunchedMasonryBay`, `RecessedBalconyBay`, `BayWindowBay`, `CurtainUnitBay`, `ServiceCoreBay`, `SolidInfillBay`, `ShopfrontBay`).

---

## 7. Benchmark Blocks & 6-Way Comparison Protocol

**Benchmark blocks (94 scored buildings + 1 pergola):**
- `block_-7_-2` (34 scored + pergola `B330261645301063C0`, 31.3 m slope; baseline has 1,041-line hand JSON)
- `block_-6_-2` (26 scored, 17.3 m slope; unseen, 0 hand JSON)
- `block_-1_5` (34 scored, 53.7 m slope; unseen steep Mid-Levels hillside, contains `B335961573801063C0` in `missing_podiums.json`)

**5 rendered systems (+ 1 matched reference photo = 6-way local comparison):**
1. Matched Street View photo (local gitignored report ONLY via `block_sv_compare.py`; never committed)
2. Existing in-game (`assets/city/near/<block>.glb`)
3. Commit `829fa628` (`build_parts.py`)
4. Approach 1 (`fit_typology.py`)
5. Approach 2 (`fit_grammar.py`)
6. Approach 3 (`fit_bay_assembly.py`)

**Cameras:** 3 unobstructed carriageway poses per block verified clear of **both** target block AND all 8 neighbouring blocks (`block_i±1_j±1`), matching exact pano poses from `block_sv_compare.py`. Max 2 Godot processes concurrently.

**Outputs:**
- `captures/parametric_compare/fuzz_results.json`
- `captures/parametric_compare/benchmark_v2.json`
- `captures/parametric_compare/report.html` — gitignored 6-way local report including matched Street View photos
- `docs/PARAMETRIC_APPROACHES_REVIEW.html` — committed 5-way report (zero Street View images; Wikimedia Commons refs embedded)
- Artifact `parametric_approaches_review.md` — mobile-native Markdown report with swipeable carousels

---

## 8. Hard Constraints & Scope Boundaries

- Do **NOT** modify `assets/city/`, `scenes/city/`, `tools/city/integrity.py`, `tools/city/prototypes/check_parts.py`, or `tools/source/minibus.blend`.
- Do **NOT** loosen any checker.
- Do **NOT** commit or embed Street View images in tracked files or mobile artifacts.
- Keep fictional HK branding rules (`docs/BRAND_ALTERNATIVES.md`); never copy real brand names.
- Never print `GOOGLE_MAPS_API_KEY`.
- Clean up superseded Round 1 draft scripts once replaced.

---

## 9. Acceptance Checklist & Final Verified Results

- [x] `tools/city/soundness.py` decouples `Soundness` (hard 0-broken gate), `Fidelity` (informational), and legacy `integrity.py`, and supports `--glb PATH`.
- [x] `hk_primitives.py` contains only semantic HK architectural primitives (zero raw-box building construction) and includes `ACOutdoorUnit` (`condenser`) as the primary AC primitive (fuzz `6.92×`, real blocks `7.6×–12.7×` vs `WindowAC`).
- [x] `fuzz_primitives.py` passes **102/102 synthetic scenes** with `0` broken, `0` crossings, `max_dbl = 0.000 m²`, `0` holes/floating/hanging/blocked (`ACOutdoorUnit = 7,759`, `WindowAC = 1,121`).
- [~] Approaches 1, 2, and 3 consume **0 lines** of per-block `parts/*.json`, achieve **`0` crossings** across all 282 building evaluations, **`0/60` broken on `block_-7_-2` & `block_-6_-2` (A2 & A3)** with **99.0–99.6 mean Soundness**, and `5/34` remaining extreme hillside/podium survey outliers on `block_-1_5` (`B335581576101063C0`, `B336441576701063C0`, `B335881578201063C0`, `B336431571501063C0`/`B336611573001063C0`, `B336621575602063C0`).
- [x] Target-block renders contain zero `TODO:` debug stickers, zero pitch-black walls (`wall_lum_bad = 0`), and zero neighbour-clipped cameras (note: adjacent untouched installed blocks in `district_blocks.tscn` still display their existing `TODO:` stickers in background edges).
- [x] Both HTML reports (6-way local gitignored `captures/parametric_compare/report.html` + 5-way committed `docs/PARAMETRIC_APPROACHES_REVIEW.html`) and the mobile artifact (`parametric_approaches_review.md`) are generated and validated.
- [x] `git status` confirms `assets/city/`, `scenes/city/`, `integrity.py`, `check_parts.py`, and `tools/source/minibus.blend` are untouched, and zero Street View images exist in tracked paths.

### Final Aggregate Numbers (94 Scored Buildings)

| System | Sound Mean | Area Wt | Broken | Cross | Dbl m² | Hole m² | Float m² | Hang m | Poke m² | PaveLow | Flick m² | W.XBus | ShopF | LumBad | AC Out/Win | Fidelity | Legacy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `in_game_near` | 39.4 | 38.7 | 94/94 | N/A | N/A | 2.4 | 12.1 | 8.0 | 8.2 | 3.0 | 196,723.8 | 13 | N/A | 1 | N/A | 92.1 | 37.7 |
| `commit_829fa628` | 86.2 | 71.1 | 20/94 | 84 | 1.86 | 2.5 | 0.0 | 2.5 | 8.0 | 0.8 | 6.8 | 0 | 1 | 1 | 10 / 525 | 96.0 | 94.5 |
| `approach1_typology` | 95.5 | 89.3 | 6/94 | **0** | 0.05 | 25.0 | 1.1 | 2.5 | 0.1 | 0.8 | **0.0** | **0** | 2 | **0** | 2,244 / 296 | 82.8 | 70.5 |
| `approach2_grammar` | **96.4** | **91.5** | **5/94** | **0** | 0.05 | 25.1 | 1.2 | 2.5 | **0.0** | 0.8 | **0.0** | **0** | 1 | **0** | **5,324 / 470** | 82.6 | 71.2 |
| `approach3_bay_assembly` | 96.0 | 89.5 | **5/94** | **0** | 0.05 | 24.6 | 1.3 | 2.5 | **0.0** | 0.8 | **0.0** | **0** | 1 | **0** | 3,921 / 309 | 82.6 | 71.3 |

---

## 10. Iteration 2 — Street View Audit & 5 Constructive Upgrades (`block_-7_-2`)

Committed Iteration 1 (including the self-contained 4-way WebGL2 viewer `docs/BLOCK_-7_-2_INTERACTIVE_COMPARE.html`) at `dc8d0fe9`.

### Local Street View Audit Findings (8 exact-pose shots, gitignored reference only)
- **Storefront continuity:** Queen's Rd W, Des Voeux Rd W, Wilmer St, and Soho 189 podium are 100% active ground-floor shopfronts, roller shutters, glazed fronts, or stair doors.
- **騎樓 (`Qilou`) overhangs:** Overhanging tenements along Queen's Rd W, Des Voeux Rd W, and Wilmer St are cantilevered overhangs with recessed shopfronts beneath (no synthetic free-standing columns blocking public `cls==2` footway; the single corner colonnade at `B33041` sits within its own surveyed frontage).
- **Blank/empty walls:** Soho 189 podium carries horizontal glazed bands (not blank); exposed windowless gable/flank walls beside open corners carry large flat ad boards/murals; service flanks carry dense split-unit condensers (`ACOutdoorUnit`).
- **Projecting signs & lightboxes:** Mix of tall vertical neon blades, wide horizontal neon signboards on stays, compact projecting shop lightboxes, and flat upper-wall square lightboxes.

### 5 New Constructive Rules Added
1. **Aggressive storefront coverage (`hk_primitives.py`):** Band-level `clear_front_distance()` testing only the forward extrusion box (ignoring sideways adjacent row houses), `classify_span_pavement()` probing `d in (0.45, 1.35, 2.45)`, `opening_is_clear(..., use_band_only=True)` on ground-floor shops/garages (keeping full neighbour footprints + `pad_top=1.25` parapet check on upper floors), relaxed `L >= 1.9` and `clear_front_distance >= 2.2`.
2. **Hong Kong 騎樓 (`Qilou`) rule (`hk_primitives.py`):** `apply_qilou_setback()` recesses eligible single-tier commercial ground walls under wide footways; `emit_qilou_arcade()` welds crisp cantilevered `qilou_fascia` overhang lips flush at the underside outer rim and restricts synthetic colonnade columns strictly to private (`cls==0`) aprons (never blocking public `cls==2` footway).
3. **Blank-wall & billboard fixes (`hk_primitives.py` + 3 composers):** `detect_wall_role()` no longer falsely classifies unblocked open-air walls as `party_wall`; rooftop stair bulkheads (`idx > 0 and area < 22 m²`) stay plain concrete walls; narrow-wall opening cutoff set to `2.20 m`; `emit_billboard_ad()` scales large placeholder billboards (`ads`) onto genuinely clear exposed flanks and upper-wall square lightboxes.
4. **Multi-profile neon/lightbox placeholders (`hk_primitives.py`):** Expanded `emit_hanging_sign()` to 3 profiles (`vertical_neon`, `wide_neon`, `lightbox`, up to 3 per wide commercial front with `>= 3.0 m` horizontal / `>= 2.2 m` vertical separation and diagonal-stay clearance reserved after window fittings).
5. **Rooftop solar panels (`part_kit.py` + `hk_primitives.py`):** Added `"solar panel"` (`太陽能板`) to `part_kit.KINDS` and `emit_rooftop_solar_panels()` packing 1–3 rows of tilted `~16°` PV panels welded to flat roofs via steel legs.

### Verified Iteration 2 Results (`block_-7_-2`, 34 scored buildings)

| Check / Approach | Soundness (min / area) | Broken | Cross | Dbl m² | SelfShop | PaveLow | LumBad | Shopfronts | Signs | Ads | Solar | Qilou Fascia | Total Slots | Fidelity | Legacy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fuzz_primitives.py` (102 scenes) | 102/102 passed | **0** | **0** | **0.000** | — | — | **0** | — | — | — | — | — | — | — | — |
| `approach1_typology` | **99.0** (`91.1` / `99.6`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | 104 | 92 | 1 | 23 | 17 | **353** (8/8 kinds) | 82.3 | 70.6 |
| `approach2_grammar` | **99.2** (`91.4` / `99.7`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | **110** | 138 | **8** | 23 | 17 | **409** (8/8 kinds) | **83.0** | **70.7** |
| `approach3_bay_assembly` | **98.7** (`89.3` / `99.2`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | **110** | **152** | 6 | 23 | 17 | **421** (8/8 kinds) | 82.9 | 70.3 |

---

## 11. Iteration 3 — Street-Level & 騎樓 (`Qilou`) Upgrade (`block_-7_-2`)

Addressed the 5 street-level and 騎樓 gaps identified against baseline and the 8 local exact-pose Street View audit shots (`sv_audit_review.html`, gitignored reference only):

### 4 Constructive Rules Added
1. **Survey-grounded 騎樓 colonnade & column extractor (`hk_primitives.py::extract_and_emit_survey_columns`):** Slices raw survey mesh `B.load(row)[0]` strictly inside `tier[0]` (plus upper terrace colonnade slices) *before* `clean_poly`/`strip_fins`.
   - Recovers detached round podium columns (`circ > 0.80` -> 16-segment `mb.tube`, restoring **Soho 189 `B32989`'s 3 round columns**) and ground-level 騎樓 kerb/corner piers (`raw_g0.distance(centroid) >= 0.45`, exact-polygon fallback when `mrr.area > 1.35 * area`, max side `<= 2.4 m`, zero vertical overlap with solid tiers — restoring **`B33041`'s 2 surveyed piers** with **0 `pavement_low`**).
   - Attaches vertical column-face `"signs"` placeholders (`sign box` + `TodoMark` `"signs"`) on street-facing ground-level rectangular 騎樓 piers.
   - Registers all surveyed columns in `world_clear` so shopfronts, awnings, canopies, and hanging signs never cross them; keeps zero synthetic columns on public `cls == 2` footways.
2. **Per-wall hillside street-storey datum (`hk_primitives.py::compute_wall_street_datum`):** Evaluates street-storey eligibility per edge against local `(lpmin, lpmax)`.
   - Low uphill `tier[0]` edges (`ty1 - lpmax < 2.25 m`, e.g. `B33034` Queen's Rd W at `+1.56 m`) stay solid masonry plinths instead of aborting storefronts.
   - Overhanging/upper `tier[>=1]` street edges starting at `ty0 <= lpmax + 2.25` (with `ty1 >= lpmax + 3.40`) are promoted to full-height grounded street walls (`[lpmin - 0.20 .. min(ty1, lpmax + 4.35)]`, backing clipped above `ty0` if coplanar) so `B33034` gets 3 grounded shopfronts, 2 awnings, 1 stair door, `building name` above the street storey, and Floor 1 residential windows cleanly above `11.7 m`.
3. **HK shopfront rhythm, stair doors, clamped awnings & sparse titles (`hk_primitives.py`):**
   - Splits ~65% of narrow commercial `street_front` tenements (`4.0–7.0 m`) into 1 shopfront + 1 narrow residential stair-lobby door (`1.05–1.25 m`).
   - Clamps shop awnings across `(0.85, 0.72, 0.60, 0.50 m)` using forward-only `clear_front_distance()`, concave-corner and wide-wall acute-corner (`wf.L >= 10.0` end-margin) guards, `wf.L >= 3.6`, and `allow_tags={"shopfront", "shop pier"}` — lifting `awnings` from **`3–4` to `18–21`** with `0` crossings.
   - Adds cockloft/mezzanine glazed transom (`閣樓`) support when `top_y - fascia_y1 >= 1.55 m` (skipped when a concrete canopy is active).
   - Restricts `building name` plaques to wider fronts (`L >= 8.5 m`) or taller buildings (`H >= 36 m`), cutting block count from **`28` to `14`**.
4. **Modern commercial podium street grammar (`hk_primitives.py::_emit_modern_podium_street`):** Wide multi-storey podiums (`area >= 350 m²`, e.g. Soho 189 `B32989`) get taller street zones (`lpmax + 6.0 m`), continuous tall dark-framed shopfront glazing with slim `0.24 m` piers, horizontal dark acoustic **`louvre`** bands (`3` on Soho 189), **`ribbed cladding`** flanks (`4` on Soho 189), `grooved cladding` (`8` in A3), ribbon glazing, and terrace planting.

### Verified Iteration 3 Results (`fuzz_primitives.py` + `block_-7_-2`, 34 scored buildings)

| Check / Approach | Soundness (`min` / `area`) | Broken | Cross | Dbl m² | SelfShop | PaveLow | LumBad | Shopfronts | Shop Name | Doors | Awnings | Signs | Bldg Name | Garage | Ads | Cols | Solar | Total Slots | AC Out / Win | Fidelity | Legacy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fuzz_primitives.py` (102 scenes, incl. `sloped_qilou_colonnade`) | 102/102 passed | **0** | **0** | **0.000** | — | — | **0** | — | — | — | — | — | — | — | — | — | — | — | 6,869 / 1,123 (`6.12×`) | — | — |
| `approach1_typology` | **99.3** (`91.0` / `99.7`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | 83 | 81 | **24** | **18** | 88 | **14** | 6 | 1 | **8** | 23 | **315** (8/8) | 437 / 201 | 79.2 | 64.1 |
| `approach2_grammar` | **99.3** (`91.4` / `99.7`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | **92** | **90** | 19 | **21** | 134 | **14** | 1 | **8** | **8** | 23 | **379** (8/8) | **1,146 / 356** | **79.3** | **64.4** |
| `approach3_bay_assembly` | **99.0** (`91.1` / `99.6`) | **0/34** | **0** | 0.052 | **0** | **0** | **0** | **92** | **90** | 19 | **21** | **148** | **14** | 1 | 6 | **8** | 23 | **391** (8/8) | 755 / 218 | 79.2 | 64.3 |

### Refreshed Visual & Interactive Outputs
- `captures/parametric_compare/block_-7_-2/sv_audit_review.html` (1.37 MB, 40 embedded images, gitignored local SV audit)
- `captures/parametric_compare/interactive/block_-7_-2_{approach1_typology,approach2_grammar,approach3_bay_assembly,interactive_compare}.html` (2.70–8.49 MB, with embedded surveyed land)
- `docs/BLOCK_-7_-2_INTERACTIVE_COMPARE.html` (8.49 MB, verified zero Street View references, includes embedded surveyed land)

### Iteration 3b — Unclosed-Seam 騎樓 Column Recovery & Land Layer in Interactive Viewer
- **Missing far-right 騎樓 column on `B330411641501063C0` (`sv_audit_qrw_east`):** Raw survey mesh had 32 valid triangles at `x=[-612.57, -611.73], z=[-85.51, -84.71], y=[7.38, 11.52]` with a **5.6 cm unclosed seam** exceeding `build_shells.slice_at()`'s `0.02 m` snap tolerance. Added `hk_primitives._recover_open_pier_polys()` (without touching `build_shells.py`) to cluster dangling steep-triangle slice segments (`>= 3` distinct segments) into convex-hull pier polygons under overhanging tiers, restoring all **3** surveyed piers + vertical column-face `"signs"` placeholders (`+24` tris, `+3` parts, `+1` `signs` slot across A1/A2/A3).
- **Surveyed land in interactive HTML viewers (`interactive_block_report.py`):** Added stdlib+numpy glTF binary reader and `pack_land()` cropping surrounding 3×3 `assets/city/ground/` + `paint/` GLBs once per HTML (`#d_land`, **77,746 tris**, **1.00 MB** gzip+base64 across 9 classes: `cw_asphalt`, `fw_stone_slab`, `fw_clay_brick`, `lane_concrete`, `kerb_granite`, `retaining_concrete`, `survey_ground`, `YellowPaint`, `WhitePaint`), with `Land: ON/OFF` toggle, `polygonOffset`, click-to-inspect info card, and land legend.
- **Verified metrics:** `fuzz_primitives.py` **102/102** (`broken=0`, `cross=0`, `max_dbl=0.000 m²`); `block_-7_-2` **0/34 broken** across A1 (**99.3**), A2 (**99.3**), A3 (**99.1**) with `cross=0`, `dbl=0.052`, `self_shop=0`, `pavement_low=0`, `lum_bad=0`. Visually confirmed in `sv_audit_qrw_east_game.png` across A1/A2/A3 vs baseline.

### Iteration 3c — Open 騎樓 Walkway & Thickened Kerb Columns
- **Removed attached wall-stub extraction** from `hk_primitives.extract_and_emit_survey_columns()`, keeping only true detached surveyed columns. Eliminated the extra `1.20 × 2.32 m` wall stub blocking the pedestrian arcade on `B330411641501063C0` and 3 spurious divider fins on `B33044`, `B33047`, `B33053` — leaving the walkway wide open and unlocking **+3 shopfronts** (`86–95`), **+3 awnings** (`21–24`), and **+0.7–0.8 Fidelity** (`79.9–80.0`).
- **Thickened thin ground-level 騎樓 rectangular columns inward** (`target_d = min(0.58, w_long * 0.85)`, outer street-facing edge fixed clear of carriageway) turning `B33041`'s `0.95 × 0.29 m` and `0.90 × 0.26 m` survey skins into sturdy `~0.95 × 0.58 m` and `~0.90 × 0.58 m` RC pillars.
- **Verified metrics:** `fuzz_primitives.py` **102/102** (`broken=0`, `cross=0`, `max_dbl=0.000 m²`); `block_-7_-2` **0/34 broken** (`A1: 99.3`, `A2: 99.3`, `A3: 99.1`, `cross=0`, `dbl=0.052`, `self_shop=0`, `pavement_low=0`, `lum_bad=0`). `docs/BLOCK_-7_-2_INTERACTIVE_COMPARE.html` refreshed (**8.51 MB** with land); `sv_audit_review.html` refreshed (**1.40 MB**, 40 images).

---

## 12. 2D-Map-to-3D Constructive Building Studio (`build_from_2d_map.py` + `hk_building_studio.py`)

Committed Iteration 2–3c at `0a652d01`, then built a reusable **2D-map-only** constructive tool (zero 3D LandsD building survey meshes required) with tunable style, materials, and unit presets:

- **Python CLI engine (`tools/city/prototypes/build_from_2d_map.py`):**
  - Accepts any 2D building footprint polygon + mapped 2D carriageway/footway/lane polygons (`ground_floors._street`) + `GroundFacts` terrain height/class + `BuildingStyleConfig` JSON.
  - 6 curated HK daylight presets: `tong_lau_classic`, `qilou_arcade`, `stepped_composite`, `modern_podium_tower`, `curtain_commercial`, `stylish_pastel_walkup`.
  - Tunable parameters (auto-clamped to valid geometric & daylight bounds): massing (`floors`, `floor_height`, `podium_floors`, `tower_setback_m`, `qilou_arcade`, `qilou_depth_m`, `qilou_col_thick_m`), materials & palette (`wall_material`, wall/trim/accent/fascia/awning/glass colors), unit style (`casement_strip`, `punched`, `balcony`, `bay_window`, `curtain_wall`, `bay_width_m`, `hoods`, `spandrels`, `drain_pipes`), and street/owner layer (`street_commercial`, `shop_canopy_mode`, `narrow_stair_door`, `hanging_signs`, `ac_mode`, `ac_density`, `rain_shelter_rate`, `flower_rack_rate`, `washing_rate`, `solar_panels`, `terrace_garden`).
- **Interactive HTML Studio (`tools/city/prototypes/hk_building_studio.py` → `docs/HK_2D_BUILDING_STUDIO.html`):**
  - Self-contained **1.11 MB** HTML (zero Street View refs, zero backend, `node --check` passed): embeds all 34 real `block_-7_-2` 2D plots, HyD CSDI 2D polygons (`cw:6`, `fw:15`, `lane:9`), `85×91` (`2.0 m`) terrain height/class raster (12 KB), and `77,395`-tri surveyed 3D land mesh (969 KB).
  - Features interactive 2D plot picker + custom polygon drawing + 4 templates, live `<30 ms` WebGL2 2D→3D constructive rebuild, `Land` & `Context` toggles, 4 display modes, GPU click-to-inspect part/land cards, Always-Correct Invariants HUD, Randomize Stylish, `style.json` download, and Copy Python CLI export.

### Verified Python 2D-to-3D Showcase (`block_-7_-2`, unmodified `check_parts.py`)

| Building | Archetype | Preset | Flrs | Parts | Slots | Cross | Dbl m² | Hang | Lum | AC Out/Win | Status |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---|
| `B329821646801063C0` | Narrow 60 m² Tong Lau | `tong_lau_classic` | 7 | 156 | 12 | **0** | **0.000** | No | 0.699 | 16 / 0 | **PASS** |
| `B330411641501063C0` | Corner 騎樓 Arcade | `qilou_arcade` | 7 | 145 | 6 | **0** | **0.000** | No | 0.723 | 17 / 0 | **PASS** |
| `B330341642101063C0` | Sloped Hillside Walk-up | `stylish_pastel_walkup` | 9 | 97 | 14 | **0** | **0.000** | No | 0.647 | 10 / 0 | **PASS** |
| `B330551650302063C0` | Wide Composite Corner | `stepped_composite` | 6 | 72 | 13 | **0** | **0.000** | No | 0.717 | 0 / 0 | **PASS** |
| `B329891649402063C0` | Soho 189 Modern Podium | `modern_podium_tower` | 10 | 540 | 20 | **0** | **0.000** | No | 0.701 | 52 / 0 | **PASS** |
| `B329921648201063C0` | Tall Curtain Tower | `curtain_commercial` | 32 | 1,035 | 4 | **0** | **0.000** | No | 0.678 | 0 / 0 | **PASS** |

### 12b. Automatic 2D `Building ∩ Footway` Overhang & Smart 騎樓 Rule

On real HyD CSDI 2D map data, **30 of 35** raw footprints in `block_-7_-2` (and **14 of 26** in `block_-6_-2`) overlap mapped pedestrian footways (`cls == 2`). Both `build_from_2d_map.py` and `hk_building_studio.py` now compute exact boolean zones directly from the 2D map:
- `ground_poly = fp - (carriageway ∪ footway ∪ lane)` — ground storey stays recessed 100% clear of public walkways and roads.
- `upper_poly = ground_poly ∪ (fp - (carriageway ∪ lane))` — upper floors automatically overhang `fp ∩ footway` with zero slit.
- `overhang_poly = upper_poly - ground_poly` — classified into 3 geometric regimes (`qilou_mode: "auto" | "cantilever_only" | "force_columns" | "off"`, tunable `qilou_col_threshold_m` default `2.80 m`):
  1. **Flush / survey jitter (`ov_area < 2.0 m²` or `max_reach < 0.70 m`)** — **13** buildings on `block_-7_-2` (e.g. `B33055`, `B32992164820`). No overhang.
  2. **Cantilevered overhang (`0.70 m <= max_reach < 2.80 m`)** — **17** buildings on `block_-7_-2` (e.g. `B33034164210` `23.8 m² / 2.62 m`, `B32989164940` Soho 189 `22.3 m² / 1.30 m`, `B32982` `9.8 m² / 2.14 m`). Automatic overhanging upper tiers + underside `qilou_fascia`, **zero columns** blocking narrow pavements.
  3. **Deep structural pillared 騎樓 (`max_reach >= 2.80 m`)** — **5** buildings on `block_-7_-2` (led by `B33041164150` at `19.4 m² / 3.82 m`). Automatic overhanging upper tiers + `qilou_fascia` + sturdy structural kerb columns (`0.58 m` thick, inset `0.18 m` from kerb/carriageway, keeping `>= 2.9 m` open walkway on `B33041`) + street-facing `"signs"` placeholders.
- Protruding ground-floor canopies/awnings are suppressed on Tier 0 walls sheltered underneath an overhanging Tier 1.
- Updated `build_from_2d_map.py --showcase` passes **6/6** unmodified `check_parts.py` checks (`cross=0`, `dbl=0.000 m²`, `hang=False`, `lum ∈ [0.647, 0.723]`), with `B33041` auto-building **2** kerb columns + **2** `"signs"` slots purely from the 2D map.
- Updated `docs/HK_2D_BUILDING_STUDIO.html` highlights `fp ∩ footway` overhang zones in amber on the 2D map, marks placed 騎樓 columns in green, replaces the binary checkbox with `Overhang / 騎樓` mode selector + live `Col threshold` slider (`1.6..4.2 m`), and mirrors the 3-tier + kerb-column logic in real-time WebGL2.
- **Big-picture full-block 3D, articulated rooftops & zero-gap 騎樓 joint:**
  - `HK_2D_BUILDING_STUDIO.html` now reconstructs and renders **all 34 buildings** in full semantic 3D by default (`Context: Full 3D` → `Context: Massing` → `Context: OFF`), with GPU click-to-inspect + `"Edit this building"` / double-click switching, seeded daylight HK color variation across the block, and **boots into `Block Overview`** (with `Street Walk` + `Active Focus` cameras).
  - Replaced bare rooftop rectangular boxes in both Python (`_emit_2d_roof_crown`) and JS (`buildFrom2D`) with articulated HK primitives: **staircase penthouse** (`roof house` w/ overhanging RC eave slab + ridge curb, framed steel `roof door` w/ vision window, smoke-vent `louvre` slats), **elevated sectional water tank** (4 raised plinth legs + vessel + 3 horizontal stiffening ribs + overhanging lid + inspection hatch + riser pipe + maintenance ladder), **framed tilted solar array** (PV glass + Al frame + cell dividers + 4 steel legs on ballast pads), and **masonry planter curb beds** with layered organic shrubs.
  - Closed the gap between 騎樓 columns and the overhanging arcade with a continuous **structural transfer beam** (`soffit_y - 0.24 .. soffit_y`) and 3-part **column plinth / shaft / capital collar** meeting the beam underside flush. Re-verified `build_from_2d_map.py --showcase`: **6/6 PASS** (`cross=0`, `dbl=0.000 m²`, `hang=False`).

### 12c. Same-Floor Zero-Intersection, Minimum Feasible Thickness & Kerb-Line-Only Columns (`block_-7_-2`)

Added `resolve_block_2d_layout()` and `--verify-block` in `build_from_2d_map.py`, mirrored into `hk_building_studio.py` (`docs/HK_2D_BUILDING_STUDIO.html`):

1. **Same-floor intersection prevention:**
   - **Rule A (vertical podium + tower stacking):** Detects 2D containment (`>= 55%`) + height difference purely from the 2D map, automatically stacking all **5** real podium+tower complexes on `block_-7_-2` (`B32989164290` on `B32988164290`, Soho 189 `B32992164820` on `B32989164940`, `B33027165330` on `B33027165290`, `B33034164930` on `B33035164940`, `B33058165050` on `B33055165030`) with `+0.005 m` vertical clearance and zero child-footprint conflicts on podium roofs/planters.
   - **Rule B (same-floor clipping):** Clips **12** adjacent same-floor overlaps (incl. `B33035` × `B33049` `28.9 m²` + tenement party-wall overlaps) down to **`0.000 m²`**.
2. **Minimum feasible structural thickness (`MIN_TOWER_WIDTH_M = 5.5 m`, `MAX_TOWER_ASPECT = 4.5`):**
   - Clamps or disables setback towers on narrow plots (eliminating the `1.12–1.25 m` wafer-thin blades that previously occurred on `B33038` and `B33034165280`), enforced in both Python (`_safe_setback_tower_fp`) and JS (`safeInsetRing`).
3. **Kerb-line-only smart 騎樓 columns (`qilou_col_threshold_m = 3.0 m`):**
   - In `auto` mode, places columns **only** when the overhanging rim sits at the kerb between pedestrian and carriageway (`d_to_cw <= 0.65 m` and `out_cls_1m == 1`) with `reach >= 3.0 m` and `>= 1.65 m` open walkway behind.
   - On `block_-7_-2`, only **`B330341652801063C0`** and **`B330411641501063C0`** auto-receive columns (**4** kerb columns total, **0** mid-pedestrian columns); the other **20** overhangs stay clean column-free cantilevers.
4. **Full-block 34-building verification (`build_from_2d_map.py --verify-block block_-7_-2`):**
   - All **34** buildings built together in one shared `Ledger` (`206,773` tris, `8,368` parts, `392` slots):
   - **Max same-floor 2D overlap:** **`0.000 m²`** | **`check_parts.py` crossings:** **`0`** (down from `142` before syncing `cfg.floors` & podium-planter guards) | **Doubled faces:** **`0.000 m²`** | **Thin setback towers (`< 5.5 m`):** **`0`** | **Mid-pedestrian columns:** **`0`** | **Single-column overhangs:** **`0`**.
5. **Visual Chrome self-review fixes (`hk_building_studio.py` + `build_from_2d_map.py`):**
   - **Zero floating elevated towers:** Fixed `+8.38 m` gap on `B32989164290` (and `+0.13..+0.74 m` gaps on the other 4 elevated towers) by using exact `GroundFacts` plot `gmin`/`gmax`, deepening skirts to `0.85 m` on steep slopes (`> 2.5 m`), building non-elevated podiums first, welding child tower `foot` live to parent `topY + 0.004 m`, and re-welding children when podium sliders change (`max elevated gap = 0.004 m` verified in Chrome).
   - **Zero vertical lines crossing windows:** Restricted `ribbed cladding` fins to solid blank walls only, guarded `drain pipe` with `alloc.free()`, and moved `hanging sign` onto solid corner piers (`alloc.free()`).
   - **Zero 1-column overhangs:** Added exact carriageway polygon check (`STUDIO.map.cw`) and pre-collected valid column positions requiring `>= 2` columns per pillared edge in both Python and JS (dropping `B33034165280` to a clean `0`-col cantilever while keeping `B33041`'s `2` kerb columns + zero-gap transfer beam).
   - **Clean `As built` view:** Split `slot` quads into separate WebGL buffers (`bMainSlots` / `bCtxSlots`) drawn only in `Artwork slots` mode. Verified visually across 7 headless Chrome screenshots (`JS errors: []`).

### 12d. Stair-Pavement Reuse & 3 Slope-Handling Storefront Methods (2026-12-30)

Directly reuses the repository's existing stair-pavement & ground system with **zero duplicated stair-pavement geometry**:
- `assets/city/ground/<block>.glb` (built by `tools/city/build_csdi_roads.py::StairPavement` — `0.165 m` riser × `0.30 m` going, landings, retaining walls, railings), packed via `interactive_block_report.pack_land()`.
- `GroundFacts` (`tools/city/ground_facts.py`) elevation + surface class rasters (**upgraded to `1.0 m` resolution in JS** so `cls == 7` stair flights vs `cls == 2` flat landings stay crisp).
- Confirmed stair-pavement outlines from `tools/source/city/stairs/<block>.json` rendered in purple on the Studio 2D map.
- Walls facing unblocked `cls == 7` stair flights are automatically promoted to `street_front`.

Implemented 3 always-correct methods (plus `legacy_flat` baseline) in both `tools/city/prototypes/build_from_2d_map.py` and live-switchable block-wide in `tools/city/prototypes/hk_building_studio.py`:
1. **`stepped_plinth` (階梯石基水平地舖):** Adaptive narrower bays (`2.6 m` on `> 10%` grade), horizontal glazing strictly above uphill edge (`y_max + 0.14`), solid granite stallriser plinth + cap ledge + stepped piers; display-window-only behind active `cls == 7` stair flights (`drop > 0.40 m`).
2. **`recessed_vestibule` (內凹梯級門廊):** Unified horizontal fascia datum across spans; on `0.20–1.35 m` sloped commercial bays carves a watertight `0.72 m` inward recessed doorway vestibule (street wall cleanly subdivided, solid backing quad behind recess at `d = -0.726`) containing 1–4 interior granite steps (`0.165 m` riser × `0.28 m` tread matching `StairPavement`, zero sidewalk encroachment).
3. **`split_level_cockloft` (分層低地舖加閣樓 — Default Recommended):** Eliminates giant blank downhill dam walls on steep Mid-Levels/Central plots by snapping lower-ground shopfronts to local pavement height, adding **cockloft mezzanine glazing (`閣樓`)** above fascias, and emitting horizontal intermediate split-level window rows whenever residual headroom `>= 3.05 m`; active `cls == 7` stair flights and embankments get dressed granite ashlar retaining walls + high clerestory vent louvres.

#### Verified Full-Block Metrics (`check_parts.py` + Slope Soundness Gates)

| Block | Slope Method | Tris | Parts | Cross | Dbl m² | Shops | Vestibules | Cocklofts | Split Flrs | Retaining | Buried | Floating | Stair Doors | Sidewalk Intrus. |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `block_-1_3` (32 bldgs, 12 stairs) | `legacy_flat` | 210,463 | 8,693 | 0 | 0.000 | — | — | — | — | — | 0 | 0 | 0 | 0 |
| `block_-1_3` | `stepped_plinth` | 220,697 | 9,106 | 0 | 0.000 | 138 | 0 | 0 | 0 | 56 | 0 | 0 | 0 | 0 |
| `block_-1_3` | `recessed_vestibule` | 222,741 | 9,094 | 0 | 0.000 | 114 | 40 | 0 | 0 | 64 | 0 | 0 | 0 | 0 |
| `block_-1_3` | `split_level_cockloft` | 229,043 | 9,667 | 0 | 0.000 | 109 | 0 | 129 | 95 | 79 | 0 | 0 | 0 | 0 |
| `block_-7_-2` (34 bldgs) | `legacy_flat` | 206,773 | 8,368 | 0 | 0.000 | — | — | — | — | — | 0 | 0 | 0 | 0 |
| `block_-7_-2` | `stepped_plinth` | 210,385 | 8,582 | 0 | 0.000 | 156 | 0 | 0 | 0 | 22 | 0 | 0 | 0 | 0 |
| `block_-7_-2` | `recessed_vestibule` | 212,357 | 8,654 | 0 | 0.000 | 160 | 32 | 0 | 0 | 22 | 0 | 0 | 0 | 0 |
| `block_-7_-2` | `split_level_cockloft` | 216,191 | 9,052 | 0 | 0.000 | 160 | 0 | 108 | 65 | 22 | 0 | 0 | 0 | 0 |

Interactive deliverables (all zero-SV, Chrome-verified `JS errors: []`, `max_gap = 0.004 m`, `single_cols = []`):
- `docs/HK_SLOPE_METHODS_COMPARE.html` (`1.38 MB` — 5 camera-matched 4-method visual comparisons)
- `docs/HK_SLOPE_STUDIO_BLOCK_-1_3.html` (`1.38 MB` — steep hillside live Studio with purple StairPavement overlay)
- `docs/HK_2D_BUILDING_STUDIO.html` (`1.23 MB` — refreshed `block_-7_-2` live Studio with slope-method switcher)

### 12e. Per-Side Storefront Parameters (`N/E/S/W`) & Street View Inference (2026-12-30)

In response to the real Street View takeaway (avoid forcing retail shopfronts on non-commercial sloping walls), added explicit per-side storefront controls to `BuildingStyleConfig`, `build_from_2d_map.py`, and the live WebGL2 Studio (`hk_building_studio.py`), plus a reusable Street View inference CLI (`tools/city/prototypes/infer_side_storefronts.py`):

- **Per-side schema (`side_storefronts[N|E|S|W]`):**
  - `mode`: `"auto" | "shopfront" | "windows" | "plain_wall" | "retaining"`
  - `density`: `0.0 .. 1.0` (fraction of eligible bays filled as active shopfronts)
  - `start_frac` / `end_frac`: `0.0 .. 0.95` / `0.05 .. 1.0` (span along wall edge where shopfronts may appear)
  - `source`: provenance tag (`"rule" | "streetview" | "frontage" | "user"`)
  - Readout: live computed `side_shop_area_m2` and `ground_window_bays`
- **Multi-row `windows` mode fix:** On steep hillside plots where `stTop` spans more than one floor, `windows` mode now repeats horizontal window rows stepped at `max(2.75 m, floor_height)` from `max(foot_y + 0.85, y_max + 0.85)` up to `top_y - 0.35` in both Python and JS (preventing blank plaster upper bands while keeping zero buried glazing).
- **Tracked numeric-only specs (zero Street View bytes):**
  - `tools/source/city/parametric/side_storefronts_block_1_3.json` (5 buildings — SoHo Peel St / Graham St)
  - `tools/source/city/parametric/side_storefronts_block_-10_-1.json` (3 buildings — SYP Centre St / Second St)
  - `tools/source/city/parametric/side_storefronts_block_-1_3.json` (5 buildings — Mid-Levels steep hillside & stair lanes)
  - `tools/source/city/parametric/side_storefronts_block_-7_-2.json` (29 buildings — auto-inferred from `tools/source/city/frontage/block_-7_-2.json`)
- **CLI flags:** `--side-specs PATH` and `--use-sv-sides` on `build_from_2d_map.py`.
- **Interactive Studio controls (`hk_building_studio.py`):** Block-wide **`SV Side Specs: ON / OFF`** toggle (`setUseSvSides`) + right-sidebar **`Per-Side Storefronts (N / E / S / W)`** panel (`setSideStorefront`) with side tabs, mode selector, density / pos start / pos end sliders, live `Shop area m²` readout, and `Reset side to Auto`.

#### Verified Full-Block `--use-sv-sides` Metrics (`split_level_cockloft`, `check_parts.py` + Slope Gates)

| Block | Tris | Parts | Cross | Dbl m² | Shops | Cocklofts | Split Flrs | Ground Wins | Retaining | Buried | Floating | Stair Doors | Sidewalk Intrus. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `block_1_3` (5 sv specs) | 206,357 | 8,884 | **0** | **0.000** | 136 | 149 | 88 | 3 | 59 | **0** | **0** | **0** | **0** |
| `block_-10_-1` (3 sv specs, 4 kerb cols) | 252,027 | 10,901 | **0** | **0.000** | 146 | 163 | 159 | 32 | 89 | **0** | **0** | **0** | **0** |
| `block_-1_3` (5 sv specs) | 226,225 | 9,450 | **0** | **0.000** | 80 | 88 | 48 | 77 | 68 | **0** | **0** | **0** | **0** |
| `block_-7_-2` (29 frontage specs, 4 kerb cols) | 206,401 | 8,289 | **0** | **0.000** | 54 | 33 | 39 | 0 | 22 | **0** | **0** | **0** | **0** |

Updated interactive deliverables (zero SV bytes embedded; Chrome-verified `37 imgs | broken=0 | page_errs=[] | JS errors: []`):
- `docs/HK_SLOPE_METHODS_COMPARE.html` (`1.72 MB` — 5 real commercial sloping shopfront rows + Before/After SV Per-Side Inference section + Studio panel preview)
- `docs/HK_SLOPE_STUDIO_BLOCK_1_3.html` (`1.74 MB`)
- `docs/HK_SLOPE_STUDIO_BLOCK_-10_-1.html` (`1.41 MB`)
- `docs/HK_SLOPE_STUDIO_BLOCK_-1_3.html` (`1.39 MB`)
- `docs/HK_2D_BUILDING_STUDIO.html` (`1.25 MB`)
