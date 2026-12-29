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
