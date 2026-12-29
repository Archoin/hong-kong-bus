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
