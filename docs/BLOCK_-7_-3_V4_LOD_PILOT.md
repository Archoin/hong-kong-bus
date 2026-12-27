# v4 Stacked-Tier Modular & 3-Tier LOD Pilot: `block_-7_-3`

**Status:** Standalone prototype (does **not** modify the live city pipeline).
**Script:** [`tools/city/prototypes/build_v4_lod_pilot.py`](../tools/city/prototypes/build_v4_lod_pilot.py)
**Scope:** All 20 buildings in `block_-7_-3` (Des Voeux Road West / Wilmer Street / Sutherland Street / Connaught Road West).

---

## Key Design Changes (v1 → v4)

1. **Full-height references inspected before authoring specs:**
   - All **20/20 LandsD Individualised textured 3D models** from sheets `11-SW-7B` and `11-SW-8A` (`© Lands Department, HKSAR Government, via DATA.GOV.HK`; reference-only in git-ignored `tools/map_source/landsd/ref_textured/`).
   - **9 Google Street View panoramas** (4 edge views + 5 pitched-up/skyline views logged below; never shipped as textures).
2. **Vertical tier stacking + 16 distinct middle-floor designs:**
   - Each building stacks `1–5` independent `tiers` with `inset_m` setbacks (watertight terrace caps / cantilever soffits), cardinal `side_overrides` (front ≠ corner ≠ blind party wall), and preserved raw LandsD crowns/spires.
   - Assemblies: `cantilever_bay_windows`, `recessed_balcony_stack`, `veranda_tong_lau`, `terracotta_boxed_hood`, `box_hood_pair`, `paired_eyebrow_sill`, `vertical_rib_tower`, `spandrel_panel_grid`, `slab_balcony_grille`, `tall_pilaster_diamond`, `commercial_wide_ribbon`, `curtain_transom_grid` / `curtain_gold_bay`, `refuge_louver_band`, `mezzanine_commercial_band`, `shophouse_ribbon_10`, `penthouse_colonnade`, plus `recessed_utility_stack`.
3. **Raised close-up triangle budget + purpose-built 3-tier LOD compression:**
   - Synchronized `LOD0` (0–140 m), `LOD1` (120–360 m), and `LOD2` (340–7000 m) GLBs exported from the same building spec.

---

## Metrics & 3-Tier LOD Summary (All 20 Buildings)

| Tier / Version | Triangles | Vertices | Uncompressed GLB | Est. 16-bit Quantized | Build Time | Mean IoU | Reduction vs LOD0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline (`build_shells.py`) | 9,898 | 16,929 | 862 KB | — | — | 1.0000 | — |
| v1 Monolithic Templates | 49,416 | 99,054 | 4,455 KB | — | 1.6 s | 0.9951 | — |
| v2 Modular 4-Layer | 53,486 | 107,772 | 4,845 KB | — | 4.0 s | 0.9951 | — |
| v3 High-Fidelity (pre-LandsD ID fix) | 265,442 | 531,710 | 23,890 KB | ~8 MB | 14.5 s | 0.9951 | — |
| **v4 `LOD0` (0–140 m)** | **117,873** | **236,601** | **10,635 KB** | **~3.5 MB** | **5.8 s** | **0.9951** | — |
| **v4 `LOD1` (120–360 m)** | **11,385** | **23,547** | **1,062 KB** | **~351 KB** | **0.8 s** | **0.9920** | **−90.3%** |
| **v4 `LOD2` (340–7000 m)** | **2,937** | **6,387** | **291 KB** | **~94 KB** | **0.4 s** | **0.9900** | **−97.5%** |

### Visual Parity at Distance (Blender 5.2 Cycles CPU, `960×540`)
- **`180 m` Mid-Distance (`LOD0` vs `LOD1`):** pixel MAD = **`7.97 / 255`** (−90.3% triangles)
- **`450 m` Skyline (`LOD0` vs `LOD2`):** pixel MAD = **`10.53 / 255`** (−97.5% triangles)

### City-Wide 178-Block Runtime Triangle Projection
- **All 178 blocks at `LOD0`:** `20,981,394 tris` (~21.0M)
- **3-LOD distance rings** (`6` blocks `0–140 m` at `LOD0` + `22` blocks `140–360 m` at `LOD1` + `150` blocks `360 m+` at `LOD2`): **`1,398,258 tris` (~1.40M, −93.3%)**

---

## Reference Evidence Log

| View | Capture Date | Location / URL | Supports |
|---|---|---|---|
| North Skyline (`+18°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.288899,114.145335&heading=180&pitch=18 | `B33057` teal curtain + bowed gold bays, dark refuge floor, arched podium; `B32981` lavender box hoods; `B33027` slender tan shaft |
| DVRW & Wilmer (`+30°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.287821,114.144753&heading=60&pitch=30 | `B32984` Lucky Commercial Centre green mezzanine, setback & sea-green ribbon |
| DVRW & Sutherland (`+30°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.287821,114.145918&heading=300&pitch=30 | `B33052` Sze Yap Building terracotta corner, cream recessed bay, mezzanine |
| `116–118 DVRW` (`+28°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.287794,114.145238&heading=180&pitch=28 | `B33001`/`B33006` recessed 1F + cantilevered teal-green mosaic balcony bays |
| `63 Ko Shing St` N-up (`+28°`) | Jul 2023 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.287417,114.145326&heading=0&pitch=28 | South tenements, terrace setbacks, utility pipes, exterior AC racks |
| `63 Ko Shing St` (`0°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.287642,114.145190&heading=0&pitch=0 | Ground retail awnings, `B33028` cream diamond-grille podium, `B33036` terracotta |
| North Edge (`0°`) | Feb 2024 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.288450,114.145190&heading=180&pitch=0 | Active hoarding/gantry + background tower rhythm |
| Wilmer St (`0°`) | Nov 2025 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.288046,114.144753&heading=90&pitch=0 | 2F 10-pane shophouse ribbon, Lucky Commercial Centre ground loading bay |
| East Gantry (`0°`) | Nov 2025 | https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=22.288046,114.145626&heading=270&pitch=0 | Covered pedestrian gantry & blank service wall (no upper windows visible) |
| LandsD Textured 3D (`11-SW-7B`, `11-SW-8A`) | unknown | https://data.gov.hk/en-data/dataset/hk-landsd-openmap-3d-visualisation-map-individualised-models | All 20/20 building heights, `matrix[13]` bases, setbacks, front/side color splits, crowns |

---

## Per-Building Stacked Tiers & LOD Breakdown

| Building ID | Height | Tiers | Stacked Vertical Assemblies (bottom → top) | Ground Component | Raw Tris | **LOD0** | LOD1 | LOD2 |
|---|---:|---:|---|---|---:|---:|---:|---:|
| `B330571659601063C0` | 116.5 m | 5 | `tall_pilaster_diamond` → `curtain_gold_bay` → `refuge_louver_band` → `curtain_gold_bay` → `penthouse_colonnade` | `stone_podium_entry` | 1,861 | **7,376** | 540 | 128 |
| `B330271656401063C0` | 99.0 m | 3 | `mezzanine_commercial_band` → `recessed_balcony_stack` → `penthouse_colonnade` | `commercial_lobby` | 235 | **3,800** | 886 | 213 |
| `B329821653001063C0` | 92.1 m | 2 | `vertical_rib_tower` → `penthouse_colonnade` | `commercial_lobby` | 1,740 | **2,312** | 762 | 210 |
| `B329841657001063C0` | 84.5 m | 3 | `mezzanine_commercial_band` → `commercial_wide_ribbon` → `penthouse_colonnade` | `commercial_lobby` | 674 | **10,862** | 818 | 189 |
| `B329811659501063C0` | 66.7 m | 4 | `box_hood_pair` → `refuge_louver_band` → `box_hood_pair` → `penthouse_colonnade` | `commercial_lobby` | 442 | **15,398** | 1,275 | 243 |
| `B330061656201063C0` | 58.3 m | 3 | `mezzanine_commercial_band` → `slab_balcony_grille` → `penthouse_colonnade` | `retail_fascia_awning` | 437 | **4,328** | 626 | 224 |
| `B330521655701063C0` | 43.5 m | 4 | `veranda_tong_lau` → `cantilever_bay_windows` → `terracotta_boxed_hood` → `penthouse_colonnade` | `retail_fascia_awning` | 531 | **21,637** | 1,651 | 421 |
| `B330361655801063C0` | 43.0 m | 3 | `terracotta_boxed_hood` → `mezzanine_commercial_band` → `penthouse_colonnade` | `retail_fascia_awning` | 313 | **6,511** | 721 | 159 |
| `B329911653201063C0` | 34.9 m | 2 | `slab_balcony_grille` → `paired_eyebrow_sill` | `rolled_shutter_shop` | 112 | **8,373** | 601 | 149 |
| `B329951652901063C0` | 34.9 m | 2 | `slab_balcony_grille` → `recessed_balcony_stack` | `rolled_shutter_shop` | 136 | **4,596** | 482 | 142 |
| `B330091653501063C0` | 26.6 m | 2 | `terracotta_boxed_hood` → `mezzanine_commercial_band` | `retail_fascia_awning` | 56 | **4,665** | 289 | 89 |
| `B329711653601063C0` | 25.6 m | 2 | `veranda_tong_lau` → `slab_balcony_grille` | `retail_fascia_awning` | 70 | **3,015** | 387 | 103 |
| `B330121652401063C0` | 25.0 m | 2 | `cantilever_bay_windows` → `penthouse_colonnade` | `rolled_shutter_shop` | 245 | **9,875** | 653 | 113 |
| `B330011653501063C0` | 22.9 m | 2 | `mezzanine_commercial_band` → `spandrel_panel_grid` | `rolled_shutter_shop` | 102 | **1,412** | 248 | 82 |
| `B330061653201063C0` | 22.9 m | 2 | `mezzanine_commercial_band` → `spandrel_panel_grid` | `rolled_shutter_shop` | 112 | **1,224** | 172 | 72 |
| `B330191651701063C0` | 22.7 m | 2 | `veranda_tong_lau` → `commercial_wide_ribbon` | `retail_fascia_awning` | 336 | **1,820** | 278 | 84 |
| `B330281656902063C0` | 17.1 m | 1 | `tall_pilaster_diamond` | `stone_podium_entry` | 80 | **4,138** | 202 | 60 |
| `B329821652802063C0` | 16.3 m | 2 | `mezzanine_commercial_band` → `veranda_tong_lau` | `retail_fascia_awning` | 101 | **1,394** | 254 | 68 |
| `B330581659002063C0` | 16.3 m | 1 | `tall_pilaster_diamond` | `arcade_setback` | 296 | **3,011** | 270 | 52 |
| `B329811659602063C0` | 8.7 m | 1 | `shophouse_ribbon_10` | `rolled_shutter_shop` | 229 | **2,013** | 171 | 51 |

---

## Live Pipeline Integration Blueprint (Not Yet Applied)

1. **`tools/city/check_shells.py`**: raise `LOD0` block cap to `500,000` tris (`12 MB` quantized) when `_lod1`/`_lod2` exist; assert `LOD1 <= 25%` and `LOD2 <= 6%` of `LOD0`.
2. **`tools/city/assemble_city.gd`**: instance `LOD0` (`0–140 m`), `LOD1` (`120–360 m`), and `LOD2` (`340–7000 m`, `cast_shadow = OFF`) with `VISIBILITY_RANGE_FADE_SELF`, keeping `BuildingCollision` invariant.
3. **`tests/test_city_blocks.gd`**: allow 3-tier LOD `visibility_range_end` (verifying `LOD2` skyline distance `>= 1400 m`), enforce LOD ratios, and match the raised `LOD0` budget.
4. **`docs/CITY_BLOCK_GUIDELINE.md`**: permit footprint-preserving stacked-tier modular templates for regular buildings backed by LandsD textured elevations + pitched-up Street View checks, while keeping raw survey meshes for the 21 landmarks and hillside contoured bases.
