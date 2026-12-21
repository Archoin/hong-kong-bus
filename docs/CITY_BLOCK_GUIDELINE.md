# Per-block guideline: buildings, storefronts, signs and neon (stages 2 and 3)

**Status:** draft for owner review, 2026-12-21. Items marked **Decision** need the owner before work starts.
**Builds on:** [stage 1 ground](CITY_GROUND_STAGE1.md) and its [exceptions](CITY_GROUND_STAGE1_EXCEPTIONS.md); the workflow in [hk-city-rebuild](../.agents/skills/hk-city-rebuild/SKILL.md).
**Rules it applies:** [AGENTS.md](../AGENTS.md) (references first; evidence decides), [priorities](CITY_REBUILD_PRIORITIES.md), [art style](ART_STYLE_GUIDE.md), [brand alternatives](BRAND_ALTERNATIVES.md), and the skills [city-block-retexture](../.agents/skills/city-block-retexture/SKILL.md), [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md) and [hk-streetview-refs](../.agents/skills/hk-streetview-refs/SKILL.md).

The player sees the city from the street, at bus speed. So the ground floor matters most: storefronts, signs and neon are P1 together with the buildings. We cannot reconstruct them exactly. Real brands are trademarks, interiors cost too much and the photos are not ours to ship, so each has a fixed replacement (section 5). They will be iterated after the buildings, so they live in their own layers, built by their own generators from their own data (section 2).

---

## 1. Targets and how to measure them

The priorities set **95 %+ for landmarks** and **75 %+ for regular buildings**. No document says how that percentage is measured; [BONHAM_WING_LOK.md](BONHAM_WING_LOK.md) notes its review "cannot establish a percentage". Proposed measure (**Decision**: adopt or change):

Each building is scored on a checklist against its evidence: the LandsD survey and 4-side sheets for shape, and matched Street View shots for the rest. Each item passes or fails, and the score is the share of items passed.

| Item | Regular (needs 75 %) | Landmark (needs 95 %) |
|---|---|---|
| Footprint and position | within 1 m of survey | within 0.3 m |
| Height and roofline | within 1 storey | within 0.5 m, roof features present |
| Massing: podium, tower, setbacks, tiers | present | present, with the measured offsets |
| Ground-floor bay rhythm (count and widths) | count right, widths within 25 % | count right, widths within 10 % |
| Openings: window grid, storey lines | storeys right, rhythm right | each opening type right |
| Colour and material family | right family | right family and tone |
| Canopies, balconies, fins and ribs | main ones present | all present |
| Base sits on the stage 1 ground (no float, no sink) | within 0.1 m | within 0.05 m |
| Storefront layer: bay kinds (section 4) | 75 % of observed bays | 95 % |
| Sign layer: sign forms and positions (section 4) | 75 % of observed signs | 95 % |

The storefront and sign rows use what the photo shows: the form (projecting, fascia, vertical), its position and its size, never the brand or text. Bay counts include closed shutters and blank walls.

**Landmarks** (**Decision**: confirm the list). Today's sources name about ten: Western Market, Man Mo Temple, PMQ, Central Market, Sheung Wan Municipal Services Building, Lit Shing Kung, Shun Tak Centre and Macau Ferry Terminal, Hollywood Road Park, and the Dried Seafood Street corner ([city_landmark_audit.json](city_landmark_audit.json)). Five building specs carry `role: hero`. Central towers such as IFC (in game: VicPeak Centre) are in the brand guide but on no landmark list.

---

## 2. Layers

Each block is built as separate layers. A later generator can rebuild one layer without touching the others.

| Layer | What | Source of truth | Built by | Output |
|---|---|---|---|---|
| L0 Ground | Terrain, carriageway, footway, kerbs, stairs | stage 1 | `build_ground.py` | `assets/city/ground/<tile>.glb` |
| L1 Building shell | Massing, facades, windows, podium canopies, a flat and clean ground-floor wall | `tools/source/city/facades/<BID>.json` (arch_v4) | `block_pipeline.py build` | `assets/city/blocks/<block>.glb` plus **frontage sockets** |
| L2 Storefronts | Per-bay treatment (glazing, shutter, lobby, entrance), awnings, sidewalk spillover | `tools/source/city/frontage/<block>.json` | storefront generator | `assets/city/frontage/<block>_shops.glb` (or `.tscn`) |
| L3 Signs | Fascia boards, projecting and vertical blade signs, wall signs, ad panels | same frontage file, `signs` list | sign generator (from the [street_review kit](../tools/city/street_review/README.md) and `build_v3_signboards.py`) | `assets/city/frontage/<block>_signs.glb` |
| L4 Neon and night light | Neon strokes and lit sign faces, as separate emissive nodes driven by the clock | same `signs` entries, `light` field | same generator, separate nodes | inside the L3 scene, own nodes and materials |
| Street furniture | Lamps, railings, bins, shelters | street kit | `build_streets.py` | unchanged |

### Interface between L1 and L2–L4: frontage sockets

The building build writes `assets/city/frontage/<block>_sockets.json`. Every street-facing ground-floor side gets one socket:

- `socket_id`: `<BID>:<side>`, stable across rebuilds. Never use Godot unique ids: they change on every assemble.
- An origin, the facade axis and the outward normal, in world coordinates.
- `z_base` per bay: the footway height in front of that bay, from the stage 1 ground facts. On a slope each bay steps.
- The bay boundaries (the building's own column grid), the shopfront height, the fascia band (z0, z1), the pier zones where projecting signs may mount, and the canopy underside.
- The kerb distance in front, from the ground facts, so that props and signs keep clear of the carriageway and of the 6 m bus headroom.

The storefront and sign generators place everything relative to sockets, so a building rebuild moves them with it. When a building is changed and a socket's bay count changes, the generator reports the orphaned bays; it does not guess.

### What changes from today (**Decision**: approve the migration)

Today `build_clean_arch_v4.py` bakes shopfront quads, `signboards` and `ad_panels` from each building spec into the block GLB (`assets/city/blocks/<block>_block_<block>_signs_*`). Under this guideline:

1. The building build stops emitting storefront, sign and ad geometry. It emits the flat ground-floor wall and the sockets.
2. The `signboards` and `ad_panels` entries move from `<BID>.json` into `frontage/<block>.json`, with their evidence.
3. The three blocks marked `approved` in `progress.json` (block_5_2, block_5_1, block_0_-2) are migrated first and must look the same afterwards, compared in matched shots.

---

## 3. Evidence sources per block

| Source | Gives | Use | Limits |
|---|---|---|---|
| LandsD survey mesh and 4-side elevation sheets | Shape, heights, openings | L1 | No shops or signs |
| Google Street View (Static API, local cache) | Everything visible at street level: bays, shutters, signs, neon, awnings, colours | L1–L4 evidence; matched QA shots | Temporary local inspection only; never committed, shipped or used as textures. The key comes from the environment and is never printed. |
| **Government licence data on CSDI** (new) | Licensed premises at an address, with floor and shop unit, at the building's address point | Which buildings have street-level shops, and of what kind: restaurant, light refreshment, food factory or bakery, liquor, pharmacy, clinic, market, hawker | Coordinates are the building, not the shop; the bay is picked from Street View. Licence types only cover food, drink, drugs and health: general retail, banks, convenience stores and services are absent. Same CSDI licence question as the road polygons. |
| Night photos (Wikimedia Commons and similar, with licence noted) | Which signs are neon or lit at night | L4 | Archive photos do not prove a sign exists today |
| OpenStreetMap | No shop tags in our extract | Could add shop hints via Overpass (ODbL) | Coverage unknown; not fetched |
| Google Places API | Shop types and coordinates | **Do not use for placement** (below) | |

### Why not Google Places (**Decision**)

The Places API (New) is enabled and works: a test search around block_-1_1 returned 20 places with type and coordinates. Google's terms look like they prohibit using it this way:

- Terms of Service 3.2.3(c) forbid creating content based on Google Maps Content.
- 3.2.3(a) forbids storing or bulk-downloading places information.
- Service Specific Terms B.15.2 forbid using Places content with a non-Google map.
- B.15.3 allows caching latitude and longitude only, for 30 days.

Choosing storefront positions from Places results is creating content from them, even if no Google name ships. I deleted the test result. Remaining issues:

- `build_block_streetview_db.py --with-places` writes `places_ref.json` files.
- One exists already: `tools/source/city/streetview_db/block_-1_1/places_ref.json`.
- Recommendation: remove the option and delete that file.
- At most, a person may look a place up live on Google Maps while reviewing, saving nothing.

The licence data plus Street View covers the same need, with no Google data stored.

---

## 4. Per-block procedure

Run one block at a time, or 3–6 in parallel as [city-block-retexture](../.agents/skills/city-block-retexture/SKILL.md) describes (first pass by a cheaper agent, human review, then escalation). A block starts only when its tile passes stage 1 (or has its exceptions recorded).

**Stage 2 (buildings, can run city-wide automatically):**

1. **Shells.** Build or rebuild every building's L1 from survey and sheets, seated on the stage 1 ground. Base heights come from the ground facts, not from the old terrain grid. Write the sockets.
2. **Checks:**
   - base within 0.1 m of the ground facts all round;
   - no building on carriageway (stage 1 polygons);
   - socket count equals the number of street-facing sides;
   - triangle and atlas budgets.

**Stage 3 (street level, per block, human-reviewed):**

3. **Evidence pack.**
   - Fetch the Street View database for the block (`build_block_streetview_db.py`, without `--with-places`).
   - Fetch the CSDI licence records inside the block, keeping G/F and LG/F only.
   - Look for night photos.
   - Record every source with URL or path, location and date, and what it supports. Keep a separate list of uncertainties and creative departures (AGENTS.md rule 3).
4. **Frontage census.** For every bay of every socket, record what Street View shows:
   - **State:** open shop, closed shutter, building entrance or lobby, blank wall, car park entrance, or unknown (occluded). Leave unknown as unknown.
   - **`shop_kind`** (from [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md)): taken from the licence data where it matches, otherwise from the photo.
   - **Brand:** the fictional brand for chains ([BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md)), or a fictional local name from [hk_brands.json](../tools/source/city/facades/hk_brands.json).
   - **Awning, sidewalk spillover and roll-up shutter:** only if the photo shows them.
   - **Evidence:** the pano id and heading.
5. **Sign census.** For every sign the photos show, record:
   - its form: fascia board, projecting blade, vertical blade, wall sign, rooftop sign or billboard;
   - the socket and bay it belongs to;
   - its size and height;
   - its colours;
   - whether it is lit, and whether it is neon or a lit box at night;
   - the text's language mix.

   Billboards and ads become `placeholder` ad panels. Street-name plates stay real.
6. **Build L2–L4** with the generators from the frontage file. Treatments follow section 5.
7. **QA.**
   - Matched Street View shots, each rendered three ways: all layers, without L2–L4, and ground only.
   - Day and night.
   - A bus-eye drive past every frontage in both directions (`record_bus_drive.gd` style).
   - Budgets.
   - The section 1 checklist, scored per building, in the block's HTML report.
8. **Human sign-off.** Only the owner marks a block approved (`progress.json`).

### Frontage file sketch (`tools/source/city/frontage/<block>.json`)

```json
{
  "block": "block_-1_1",
  "evidence": [{"id": "sv1", "kind": "streetview", "pano": "t2xe113BSMX5T5d73fmkdQ", "date": "2024-02", "heading": 100},
               {"id": "lic1", "kind": "csdi_licence", "dataset": "Restaurant Licences", "floor": "LG/F", "street": "Hillier Street", "number": "33"}],
  "bays": [{"socket": "B335541620301063C0:N", "bay": 0, "state": "open", "shop_kind": "pharmacy",
            "brand": "Wexsons", "awning": false, "spillover": null, "evidence": ["sv1"], "notes": ""}],
  "signs": [{"socket": "B335541620301063C0:N", "bays": [0, 2], "form": "fascia", "z0": 4.9, "z1": 6.0,
             "text_zh": "威臣氏藥房", "text_en": "WEXSONS", "bg": "#1a5d62", "fg": "#f4f8f6",
             "light": "lit_box", "evidence": ["sv1"]}],
  "uncertain": ["bay 3 occluded by a truck in every pano"],
  "departures": []
}
```

The licence records are kept as references (dataset, floor, street and number), not copied wholesale; licence holder names are not needed.

---

## 5. What we cannot reconstruct, and the replacement

| Real thing | Why not | Replacement (source) |
|---|---|---|
| Brand names and logos on signs | Trademarks | Fictional brand from the vetted table, keeping the trade, colour family and sign form ([BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md)); local shops use [hk_brands.json](../tools/source/city/facades/hk_brands.json). Traditional Chinese glyphs in game. Rejected names stay rejected. |
| The exact sign text | Trademark and privacy; legibility | Fictional text with the same script mix, length class, colours and placement. Fonts and glyph safety as in [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md). |
| Shop interiors | Cost: 5,684 triangles per bay for little effect at bus speed | Zero carved interiors. The facade stays flat, and one of five flat treatments is applied per bay: sticker-bombed glass, shadow-puppet frosted glass, two-layer paper-theatre parallax, roll-up shutter gags, or sidewalk spillover and kinetic hero props. Gated by `shop_kind`. Average ≤ 150 triangles per bay. |
| Neon tubes | Cost: 86,528 triangles for 16 signs; aliasing | Fake 2D HDR neon: emissive quads on 3D cabinets and brackets, about 185 triangles per sign ([street_review README](../tools/city/street_review/README.md)). If close-ups fall short, use 3D tubes under 25 m and quads beyond, with `visibility_range`. Day emission at 8 %. |
| Billboards and ads | Third-party marks | `placeholder` ad panels (`hk_ads_placeholder_*`, "Ads to be added / 廣告位招租"). |
| Photo textures | Licence (Street View terms) | Clean generated PBR materials from the shared library; no grime ([ART_STYLE_GUIDE.md](ART_STYLE_GUIDE.md)). |
| Sign texture inside the building atlas | Blurry at 16 px/m | Signs and storefront art on their own quads at 64–128 px/m, never in the building atlas. |
| Street-name plates | Allowed | Real names, official style. |

**How the comic treatments and the evidence rule fit together.** AGENTS.md says evidence decides what belongs, and a comedy preset never adds an unsupported feature. The shopfront skill's mix of 25 % of each treatment per 4 bays conflicts with that wherever the street disagrees, for example a row of six closed shutters. Proposed rule (**Decision**):

- The census decides each bay's state, kind, awning, spillover and signs.
- The comic treatment is only the rendering style of what the evidence shows. A real open shop gets glazing or parallax; a real closed shutter gets a shutter gag.
- The variety rules apply only between options the evidence allows.
- Spillover and kinetic props only go where the photo shows goods or signs outside the shop.

---

## 6. Budgets (from the existing skills)

- Storefronts: ≤ 150 triangles per bay on average, hero bays ≤ 220.
- Signs: about 185 triangles each with fake neon.
- Building atlas: ≤ 4096 × 4096 per block, at 16 px/m for walls; signs and shopfront art go elsewhere at ≥ 64 px/m.
- Per block: report triangles, draw calls and texture memory per layer in the block report, so a generator change shows its cost.

---

## 7. Decisions for the owner

1. Adopt the scoring checklist in section 1, or change it.
2. Confirm the landmark list.
3. Approve splitting storefronts, signs and neon out of the building GLB (section 2), and migrating the approved blocks first.
4. Places API: agree not to use it for placement; remove `--with-places` and delete the existing `places_ref.json`.
5. Use the CSDI licence datasets (same licence confirmation as the road polygons, T9).
6. The evidence-first rule for comic treatments (section 5).
7. Order of work:
   - Stage 2 city-wide (shells and sockets) first, then stage 3 block by block in priority order (bus route first).
   - Or pilot both stages on one block before going city-wide. A pilot on block_-1_1 is recommended, since its ground and stair are already reviewed.
