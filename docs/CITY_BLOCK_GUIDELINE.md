# Per-block guideline: buildings, street-level layers and special items (stages 2 and 3)

**Status:** draft for owner review, 2026-12-21. Items marked **Decision** need the owner before work starts.
**Builds on:** [stage 1 ground](CITY_GROUND_STAGE1.md) and its [exceptions](CITY_GROUND_STAGE1_EXCEPTIONS.md); the workflow in [hk-city-rebuild](../.agents/skills/hk-city-rebuild/SKILL.md).
**Rules it applies:** [AGENTS.md](../AGENTS.md) (references first; evidence decides), [priorities](CITY_REBUILD_PRIORITIES.md), [art style](ART_STYLE_GUIDE.md), [brand alternatives](BRAND_ALTERNATIVES.md), and the skills [hk-block-build](../.agents/skills/hk-block-build/SKILL.md), [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md) and [hk-streetview-refs](../.agents/skills/hk-streetview-refs/SKILL.md).

The player sees the city from the street, at bus speed. So the ground floor matters most: storefronts, signs and neon are P1 together with the buildings. We cannot reconstruct them exactly. Real brands are trademarks, interiors cost too much and the photos are not ours to ship, so each has a fixed replacement (section 5). They will be iterated after the buildings, so they live in their own layers, built by their own generators from their own data (section 2).

---

## 1. Targets and how to measure them

The priorities set **95 %+ for landmarks** and **75 %+ for regular buildings**. The owner agreed on 2026-12-21 to measure them with a score out of 100. A regular building needs 75, a landmark 95.

**First of all it must not look broken** (owner, 2026-12-27). A building that looks slightly different from the real one is fine; one that looks broken is not. So the score has two parts:

| Part | Weight | Measured by |
|---|---|---|
| Not broken | **60 %** | [`tools/city/integrity.py`](../tools/city/integrity.py): holes, parts in the air, parts running through each other, flicker, cut or missing windows, crumpled surfaces, blocked pavement, wrong shape at any height; shop fronts that hang above the ground, have a wall or sign in front, or are missing |
| Accurate | 40 % | the table below |

**Nothing hangs in the air** (owner, 2026-12-28). A building is also checked against what the game really holds, neighbouring blocks included, not only against the survey: a tower and its podium can be two models in two blocks, and the tower alone matches the survey perfectly. Run `integrity.py --support --jobs 7` (whole game, under a minute) after adding or removing any block; it must report that 0 buildings float. If the survey has the missing part, put its block in the game: `build_shells.py <block>`, `write_collision.gd`, `install_near.py --shell <block>`, import. If the survey has nothing there, list the tower in `tools/source/city/missing_podiums.json`.

A building with a serious fault of the first kind counts as **broken** and cannot score more than 50, so it always fails. The tool measures only the finished model, never how it was made, so every method is judged alike.

For the accuracy part, each building is compared with its evidence: the LandsD survey and 4-side sheets for shape, and matched Street View shots for the rest.

| Item | Points | Regular building | Landmark |
|---|---|---|---|
| Ground-floor bays: the building's own columns and openings | 15 | right count, widths within 25 % | right count, widths within 10 % |
| Storefronts: position | 8 | each shop unit within 0.5 m along the wall | within 0.25 m |
| Storefronts: size | 7 | width and height within 25 % | within 10 % |
| Canopies, balconies, fins | 10 | main ones | all |
| Signs: position | 4 | within 1 m along the wall and in height | within 0.5 m |
| Signs: size | 4 | width and height within 25 % | within 10 % |
| Signs: form (fascia, projecting, vertical, wall) | 2 | right form | right form |
| Footprint and position | 10 | within 1 m of the survey | within 0.3 m |
| Height and roofline | 10 | within 1 storey | within 0.5 m, with roof features |
| Overall shape: podium, tower, setbacks | 10 | present | present, at measured offsets |
| Windows and storey lines | 10 | right storeys and rhythm | every opening type right |
| Colour and material | 10 | right family | right family and tone |

- **Partial credit.** Countable items earn points by share: 8 of 10 signs in the right place earns 80 % of those points. A missing shop scores zero for its position and size, and a missing sign for its position, size and form. So does an invented one, which counts as an extra entry.
- **Sitting on the ground is pass or fail.** The base must be within 0.1 m of the stage 1 ground (0.05 m for a landmark). A floating or sunken building fails whatever its score.
- **Not visible means not scored.** Items that no evidence shows are left out and the score is scaled to the rest. The report says what was left out.
- **Stage 2** scores only the 75 points that need no storefronts or signs, scaled to 100.
- **Shops are not walls.** A shop unit can span several bays. Lobbies, car park entrances and blank walls are not shops: putting a shop there is a position error.
- **Open or shuttered is not scored.** It depends on the time of day (section 5).
- **Shop type is not scored** (owner, 2026-12-21). Shopfronts are scripted replacements, so the trade does not have to match the real shop. `shop_kind` still picks a consistent set of props and signs for each scripted shop.
- Brand names and sign text are never scored.

**Landmarks (agreed 2026-12-21).** A building is a landmark if a Hong Kong player would recognise it from the bus and notice if it were wrong. These 21 need 95 points; every other building needs 75.

| Group | Buildings |
|---|---|
| Sheung Wan and western Central | Western Market; Shun Tak Centre with the Macau Ferry Terminal; Sheung Wan Municipal Services Building; Man Mo Temple; Lit Shing Kung; PMQ; Central Market; Sun Yat Sen Memorial Park Sports Centre (added by the owner on 2026-12-24) |
| Historic, seen up close | Tai Kwun; Court of Final Appeal; Blue House |
| Skyline | The Center; IFC (in game: VicPeak Centre); Exchange Square; Jardine House; HSBC; Bank of China Tower; Lippo Centre; Convention Centre; Central Plaza; Hopewell Centre |

- Take their heights from the LandsD survey, not from `buildings[].height` in `district.json`: that says 33 m for Bank of China Tower and 230 m for Two IFC. Models built straight from the survey came out right for both (358 m and 413 m).
- The main Convention Centre hall falls in block_21_3, which never had a building model. In all, 19 ground tiles contain mapped buildings but never had a model, even before the old ones were removed. block_10_6 (The Henderson) is one of them. Stage 2 must build them.
- A landmark whose parts differ in colour or glass gets `zones` in its rules file: boxes in the survey model's own metres, each with a colour or a window style. The shape stays the survey's. Example: `tools/source/city/shells/block_-9_-5.json`.
- A building in a sheet we did not have before: index the sheet with `landsd_index.py`, then add the building alone with `tools/city/add_buildings.py`. Do not run `export_blocks.py` again; it changes most blocks.
- Hollywood Road Park (a park) and the Dried Seafood Street corner (a row of shops) are no longer on the list.

---

## 2. Layers

Each block is built as separate layers. A later generator can rebuild one layer without touching the others.

| Layer | What | Source of truth | Built by | Output |
|---|---|---|---|---|
| L0 Ground | Terrain, carriageway, footway, kerbs, stairs | stage 1 | `build_ground.py` | `assets/city/ground/<tile>.glb` |
| L0b Road paint | Yellow lines, boxes and crossings; white lines and lettering later | Transport Department Traffic Aids Drawings on CSDI (`fetch_road_markings.py`) | `tools/city/build_road_paint.py` | `assets/city/ground/paint/<tile>_paint.glb` |
| L1 Building shell | Massing, facades, windows, podium canopies, a flat and clean ground-floor wall | the raw survey mesh; optional `tools/source/city/shells/<block>.json` (colour, window style, storeys, with evidence) | `tools/city/build_shells.py`, then `check_shells.py` | `assets/city/blocks/<block>.glb` plus **frontage sockets** |
| L1b Building sites | Hoarding, covered walkway and gates, no tower crane; a netted frame if the building is going up | `tools/source/city/sites/<block>.json`, one decision per empty lot | `find_empty_lots.py`, then `build_sites.py` | `assets/city/sites/<block>.glb` |
| L2 Storefronts | Per-shop open and closed looks, lobbies and entrances, awnings, sidewalk spillover | `tools/source/city/frontage/<block>.json` | storefront generator | `assets/city/frontage/<block>_shops.glb` (or `.tscn`) |
| L3 Signs | Fascia boards, projecting and vertical blade signs, wall signs, ad panels | same frontage file, `signs` list | sign generator (from the [street_review kit](../tools/city/street_review/README.md) and `build_v3_signboards.py`) | `assets/city/frontage/<block>_signs.glb` |
| L4 Neon and night light | Neon strokes and lit sign faces, as separate emissive nodes driven by the clock | same `signs` entries, `light` field | same generator, separate nodes | inside the L3 scene, own nodes and materials |
| L5 Bus stops (**high priority**) | Shelter or pole, route plate, timetable, queue area, stopping bay and its markings | `tools/source/city/special/bus_stops.json` | bus stop generator | `assets/city/special/bus_stops/<stop_id>.tscn` |
| L6 Bus stations (**high priority**) | Interchange roofs, islands, bays, entrances and exits; the player's base | `tools/source/city/special/bus_stations.json` | one scene per station, partly hand-made | `assets/city/special/bus_stations/<station_id>.tscn` |
| L7 Trees (low priority) | Street trees, park trees, wall trees | `tools/source/city/special/trees/<block>.json` | tree scatter from a small set of shared models | `assets/city/special/<block>_trees.tscn` |
| L8 Street decor (low priority) | Litter bins, railings, bollards, lamp posts, benches, post boxes, road signs | `tools/source/city/special/decor/<block>.json` | decor scatter from shared models | `assets/city/special/<block>_decor.tscn` |

L5–L8 stand on the L0 ground, not on building sockets. Each item stores its position and direction and takes its height from the stage 1 ground facts. None of these files exist yet; the paths are proposals.

### Interface between L1 and L2–L4: frontage sockets

The building build writes `assets/city/frontage/<block>_sockets.json`. Every street-facing ground-floor side gets one socket:

- `socket_id`: `<BID>:<side>`, stable across rebuilds. Never use Godot unique ids: they change on every assemble.
- An origin, the facade axis and the outward normal, in world coordinates.
- `z_base` per bay: the footway height in front of that bay, from the stage 1 ground facts. On a slope each bay steps.
- The bay boundaries (the building's own column grid), the shopfront height, the fascia band (z0, z1), the pier zones where projecting signs may mount, and the canopy underside.
- The kerb distance in front, from the ground facts, so that props and signs keep clear of the carriageway and of the 6 m bus headroom.

The storefront and sign generators place everything relative to sockets, so a building rebuild moves them with it. When a building is changed and a socket's bay count changes, the generator reports the orphaned bays; it does not guess.

### Clean start: the old buildings are gone (agreed 2026-12-21)

The owner approved the layer split and removing every old building first, because they were made without checking Street View. Commit tagged `city-before-building-purge` is the last one with them.

**Removed:**

- All 518 building models with their collision, textures and baked lighting.
- All 215 building specs and the three old approvals.
- Man Mo Temple and the Hollywood Road shop bases, which were inside the street kit.
- The shader's random shop and sign pattern. Ground floors are plain until a block has real L2 and L3 layers.

**Kept:**

- The raw survey archives and the survey inventory (`tools/source/city/blocks`: outlines, heights and positions). The ground tools use it. Stage 2 regenerates it.
- The headroom cuts in `tools/source/city/cuts`. They were made for the old road heights, so do not reuse them.
- The fictional brands, sign and shopfront designs, and the shared facade materials.
- 32 outside links from the old specs, in [BUILDING_REFERENCE_LEADS.json](BUILDING_REFERENCE_LEADS.json). They are leads to re-check, not evidence.
- The low-detail backdrop outside the drivable area.

**Rules for stage 2:**

1. Build only from the raw survey, the stage 1 ground and the CSDI records; use Street View only to check the result (section 3). Never restore a spec, texture or approval from before the tag.
2. The building build emits a flat ground-floor wall and the sockets, never shops, signs or ads. Where the photos show one, it puts a "TODO: ..." panel (owner, 2026-12-24): shopfronts, shop name, signs, ads, doors, garage, awnings, building name. The pass that builds the real thing removes the panel. See [hk-wall-materials](../.agents/skills/hk-wall-materials/SKILL.md).
3. Restore a minimum building count in `tests/test_city_blocks.gd` and `tests/test_street_fit.py`, and write a new collision sweep test. The old one tested two removed buildings.

### Special items (L5–L8)

Owner request, 2026-12-21: these get their own layers and will be fine-tuned later. Today shelters, trees and railings are all built by `tools/city/build_streets.py` into one file, `assets/city/roads/roam_streets.glb`, so none can be changed alone. Each must move out of it, and the old copy must be removed in the same change so nothing is drawn twice.

**L5 Bus stops (high priority, gameplay).**

- The game has 40 stops (`roam_stops` in `district.json`): 37 franchised bus and 3 green minibus. The Transport Department lists 291 bus stops inside the map area. The other stops are not in the game; adding any is a gameplay decision.
- Gameplay refers to a stop by its place in that list. Keep the order, or give stops stable ids first. The Transport Department stop id (`td_stop.id`) is the natural key.
- Each stop scene has named anchors that gameplay reads: `bay` (where the bus stops), `curb`, `queue` (where passengers wait), `door`, `sign`, `prompt`. The art can then change without touching gameplay code.
- The bay must lie on carriageway and the queue on footway in the ground facts, with the curb point at the kerb line. Add this as an automatic check.
- Shelter or bare pole, and shelter size, are checked against Street View per stop. The source to build them from is still open (section 3). Operator logos and shelter adverts are replaced as in section 5.

**L6 Large bus stations (high priority, the player's base).**

- The road polygons mark public transport interchanges (types 8 and 9). Merging those within 6 m of each other gives 52 areas; most are small. The largest, with names read from coordinates and still to be confirmed:

| Area | Game (x, z) | Interchange carriageway |
|---|---|---|
| Wan Chai North | (2455, 470) | 7,284 m² |
| Central, Exchange Square | (646, 185) | 4,772 m² |
| Admiralty, Drake Street | (1383, 777) | 3,708 m² |
| Central Ferry Piers, Man Kwong Street | (809, -128) | 3,626 m² |
| Sheung Wan, Shun Tak Centre side | (-147, -293) | 3,568 m² |
| Kennedy Town, Victoria Road | (-2880, 363) | 2,502 m² |

- Each station is one scene of its own with named anchors: `entrance`, `exit`, `bay_01`…, `player_bay`, `spawn`, `camera_menu`, `interact_*`. Gameplay features attach to anchors, so the station can be rebuilt without breaking them.
- Clearance matters more than detail: roof height, column positions and turning room must let the bus through. Check them with a driven recording in and out.
- Many interchanges sit under a building. The station scene owns the space under the soffit; the building shell (L1) stops at the soffit and leaves the opening.
- Which station is the base, and what the player does there, is a gameplay design still to be written (**Decision**).

**L7 Trees (low priority).** Public records give position, species and, for roadside trees, height and spread: 4,202 Highways Department trees, 4,879 in leisure venues and 884 in major parks inside the map area. Totals may overlap. Use a few shared models by crown shape, instanced. Keep branches clear of the 6 m bus headroom and off shop signs.

**L8 Street decor (low priority).** Lamp posts are recorded (5,341 inside the map area). We have found no official dataset for litter bins; the Transport Department's Traffic Aids Drawings on CSDI hold 5,780 surveyed railing lines (found 2026-12-22, in `td_road_markings_city.json`), dated 2018 in the samples we checked. Bollards are only sparsely mapped in OpenStreetMap. Street View may only check them, so they are left out until a permitted source shows them (section 3). Railings matter most, because they decide where the bus can mount the pavement.

---

## 3. Evidence sources per block

| Source | Gives | Use | Limits |
|---|---|---|---|
| LandsD survey mesh and 4-side elevation sheets | Shape, heights, openings | L1 | No shops or signs |
| Google Street View (Static API, local cache) | Everything visible at street level: bays, shutters, signs, neon, awnings, colours | **Validation only:** matched QA shots and scoring | Never a source to build from (below). Temporary local inspection only; never committed, shipped or used as textures. The key comes from the environment and is never printed. |
| **Government licence data on CSDI** (new) | Licensed premises at an address, with floor and shop unit, at the building's address point | Which buildings have street-level shops, and of what kind: restaurant, light refreshment, food factory or bakery, liquor, pharmacy, clinic, market, hawker | Coordinates are the building, not the shop; the bay is not recorded (see the gap below). Licence types only cover food, drink, drugs and health: general retail, banks, convenience stores and services are absent. Same CSDI licence question as the road polygons. |
| Night photos (Wikimedia Commons and similar, with licence noted) | Which signs are neon or lit at night | L4 | Archive photos do not prove a sign exists today |
| **Transport Department stop locations on CSDI** (new) | 291 bus stops, 56 tram stops and 231 green minibus stop points inside the map area, by stop id | L5, L6 | Position only; the shelter type is not recorded. Same CSDI licence question. |
| **Tree and lamp post records on CSDI** (new) | Position; species for all trees, height and spread for roadside trees | L7, L8 | Same CSDI licence question |
| OpenStreetMap | No shop tags in our extract | Could add shop hints via Overpass (ODbL) | Coverage unknown; not fetched |
| **Mapillary** (street photos by volunteers and survey cars) | Shop edges, doors, sign boards, awnings, railings, bins | L2–L4, L8: position and size | CC BY-SA, attribution needed; many photos are from 2016–2017; coverage varies by street. Bulk use needs an access token. |
| Google Places API | Shop types and coordinates | **Not used** (below) | |

### Google data: what it may be used for

**Owner decision, 2026-12-21:** rebuild from CSDI data. Street View is for validation only. Google Places is not used at all, and the option is gone from `build_block_streetview_db.py`.

How we apply it (working rules, open to the owner's changes):

- **Build from:** the LandsD survey, the stage 1 ground, and the CSDI licence, stop, tree and lamp records.
- **Validate with Street View:** compare the finished block with the photos and score it (section 1). Do not trace, measure or list shops, signs or trees from the photos to create the layers.
- **Photo age (owner, 2026-12-23), for every photo source:** under 5 years old is good, under 10 years is usable, 10 years or older is out. Count from the capture date to today. Where a good and a usable photo disagree, the newer one wins.
- **Photo budget (owner, 2026-12-23):** Street View calls cost money and the budget is running out. Reuse saved photos first. Before any new download, state how many photos and wait for a yes. No bulk downloads.
- **When a check fails:** record the mismatch and go back to a permitted source for the fix. If no permitted source shows the answer, record it as unknown.

**Shopfront positions and sizes (owner decision, 2026-12-21): the survey plus Mapillary.** CSDI licence records give the building, floor and unit, but not where the shop sits along the frontage, how wide it is, or its signs. For each street, in this order:

1. **Survey edges.** Building and lot edges from the LandsD survey fix the frontage. A narrow tenement lot is usually one shop.
2. **Mapillary.** Photos lined up to those edges place the shops, doors and signs.
3. **Rules** where no clear photo exists: shop units fitted to the building's own columns, with sizes typical of the street. Mark these as rule-based in the frontage file.

Street View only checks the result. Its photos are not used to estimate shopfront sizes.

Mapillary's terms (effective 2024-02-15) allow developing commercial products; photos are CC BY-SA and need attribution. Results below.

#### Mapillary test: Des Voeux Road West, Centre Street to Eastern Street

Viewed on mapillary.com on 2026-12-21; nothing was added to the repo. Source: user `kaartcam` for Kaart, 11 April 2017, forward and side-facing cameras. Location about 22.2879, 114.1427 to 114.1437. A night drive by `avikdor`, 28 September 2016, covers the same road.

- **North side, seen side-on:** 26 shops found along about 137 m. Both side edges can be seen for about 24; parked trucks hide part of the other two. Stair doors, sign boards, awnings, railings and a litter bin are visible too.
- **South side:** only seen at an angle from the forward camera, partly behind the tram stop. No side-on run was found in the tracks opened.
- **The survey predicts the layout.** Old tenements are surveyed as lots 3.5 to 5 m wide, and most hold one shop. A pair of equal lots is usually two shops with a shared stair door between them. One stretch had one more shop than lots.
- **Accuracy, from edges read by eye on one stretch of four lots (27 m):**
  - With photos pinned to the surveyed lot edges, two ways of placing a shop edge inside one lot differed by up to 0.25 m. This is agreement between methods, not a check against a true shop width.
  - Without nearby surveyed edges the position drifts: held-out edges were wrong by 0.5 to 1.6 m. Wide modern podiums, with few surveyed edges, are therefore the weak spot.
  - The camera's focal length could not be recovered reliably by hand. Mapillary's published camera data should help; it needs an access token.
- **Not tested:** sign heights, other streets, and how common side-facing runs are.
- **Age:** the photos are from 2016 and 2017. By the photo age rule, the April 2017 photos stay usable until April 2027 and the September 2016 night drive is out. Shops and signs may have changed; use them for size and position, not for what is there today.

**Google's terms still limit validation** (our reading, not legal advice; terms modified 2026-08-25, service-specific terms 2026-12-15):

- 3.2.3(a) and (b) forbid storing, bulk-downloading or caching content, Street View images included, unless the service-specific terms allow it. We found permission to cache panorama ids, not images. Our tool caches images on disk.
- 3.2.3(c) forbids creating content based on Google Maps content.
- 3.2.3(e) forbids showing Street View and a non-Google map on the same screen. Side-by-side reports are a possible problem.

---

## 4. Per-block procedure

**Two passes (proposed by the owner 2026-12-22).** Pass 1 is the ground, road paint, building shells and building sites, for the whole city. Pass 2 is the shopfronts, signs, awnings, goods and neon, and starts on a block only when its pass 1 is approved. While pass 1 runs, don't change `build_frontage.py` or the frontage files; write sign and shop faults down for pass 2. The two finished blocks keep their shops as the test bed.

Pass 1 for one block: shells, empty lots, road paint, checks, Street View pairs, review. In the 100-point score it is judged on the building rows only.

**Empty lots ("under construction" protocol).** A hole in a street row is never left bare and never filled with an invented building.

1. `find_empty_lots.py <block>` lists land inside a street block with no road, pavement or surveyed building.
2. Decide each lot and record the evidence in `tools/source/city/sites/<block>.json`: `construction`, or `leave` for a yard, slope, garden or park. OpenStreetMap construction areas and Mapillary photos count as evidence; Street View answers yes or no only.
3. No evidence either way: leave it open and list it for the owner. Most unknown lots are podium gardens, yards and slopes.
4. `build_sites.py <block> --check` builds the site to the Buildings Department's covered-walkway sizes (PNAP APP-23) and checks it.

All empty land in the map area, with what stands there and room for game ideas, is listed in [EMPTY_LAND.md](EMPTY_LAND.md) (`tools/city/list_empty_land.py`).

This replaces `facades/prepare_block_extras.py`, which only filled lots where OpenStreetMap still had a building.

Run one block at a time, or 3–6 in parallel as [hk-block-build](../.agents/skills/hk-block-build/SKILL.md) describes (first pass by a cheaper agent, human review, then escalation). A block starts only when its tile passes stage 1 (or has its exceptions recorded).

**Stage 2 (buildings, can run city-wide automatically):**

1. **Shells.** `tools/city/build_shells.py <block>` keeps the survey mesh's shape and its own surveyed level, which matches the stage 1 ground within centimetres (pilot, 2026-12-21). It cuts window areas into the walls, leaves the street storey plain and writes the sockets and collision. Then import in Godot and run `assemble_city.gd`. The old `block_pipeline.py` and `build_clean_arch_v4.py` fit boxes and lose the survey's shape; do not use them.
2. **Checks:**
   - base within 0.1 m of the ground facts all round;
   - no building on carriageway (stage 1 polygons);
   - socket count equals the number of street-facing sides;
   - triangle and atlas budgets (next section for the detailed levels).

   All of these are in `tools/city/check_shells.py`. It reports survey geometry under 5.1 m above a carriageway and never cuts it; collision always stays off the carriageway.

   **Pilot findings (block_-7_-3):**
   - Open: survey walls on the Wilmer Street kerb line, 35.7 m2 below 5.1 m. Two buildings reach at most 0.15 m over the road, which is within the 0.5 m ground grid. B329841657001063C0 reaches 0.64 m, from 2.4 m above the road, so it may be a real canopy.
   - Wall colours are neutral defaults until photo evidence sets them. Window styles and storey heights are rules, not evidence.
   - The buildings behind the game stop "Dried Seafood Street" belong to block_-7_-2.
   - Yellow lines, boxes and crossings are now their own layer (L0b, 2026-12-22). White lines, lettering and tram tracks are still missing.

**Stage 3 (street level, per block, human-reviewed):**

3. **Evidence pack.**
   - Fetch the CSDI licence records inside the block, keeping G/F and LG/F only.
   - Look for night photos.
   - Record every source with URL or path, location and date, and what it supports. Keep a separate list of uncertainties and creative departures (AGENTS.md rule 3).
4. **Frontage census.** For every bay of every socket, record what the permitted sources show (section 3), never what Street View shows:
   - **Use:** shop, building entrance or lobby, car park entrance, blank wall, or unknown (not recorded). Leave unknown as unknown. A closed shutter in a photo is still a shop: the photo only shows the hour it was taken.
   - **Position and size** of each shop unit: which bays it spans, its left and right edges, and its height. These matter most.
   - **`shop_kind`** (from [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md)): any trade that suits the street, using the licence data as a guide. It does not have to match the real shop and is not scored.
   - **Brand:** the fictional brand for chains ([BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md)), or a fictional local name from [hk_brands.json](../tools/source/city/facades/hk_brands.json).
   - **Awning, sidewalk spillover and roll-up shutter:** only if a permitted source shows them.
   - **Evidence:** the dataset record or photo it came from.
5. **Sign census.** For every sign a permitted source shows, record:
   - its form: fascia board, projecting blade, vertical blade, wall sign, rooftop sign or billboard;
   - the socket and bay it belongs to;
   - its size and height;
   - its colours;
   - whether it is lit, and whether it is neon or a lit box at night;
   - the text's language mix.

   Billboards and ads become "TODO: ads" panels until their own art exists. Street-name plates stay real.
6. **Build the layers.**
   - L2–L4 with the generators from the frontage file. Treatments follow section 5.
   - L5 for every game stop in the block, and L6 if the block holds a chosen station. These come first: the block is not approved without them.
   - L7 and L8 can be a simple first pass or left empty. They do not hold up approval.
7. **QA.**
   - Validate against Street View: fetch the block's views (`build_block_streetview_db.py`), match the game camera to them and score the result.
   - Matched shots, each rendered three ways: all layers, without L2–L8, and ground only.
   - Day and night.
   - A bus-eye drive past every frontage in both directions (`record_bus_drive.gd` style).
   - Budgets.
   - The section 1 checklist, scored per building, in the block's HTML report.
8. **Human sign-off.** Only the owner marks a block approved (`progress.json`).

### Frontage file sketch (`tools/source/city/frontage/<block>.json`)

```json
{
  "block": "block_-1_1",
  "evidence": [{"id": "ph1", "kind": "own_photo", "path": "<local path>", "date": "<date>", "location": "<street and number>"},
               {"id": "lic1", "kind": "csdi_licence", "dataset": "Restaurant Licences", "floor": "LG/F", "street": "Hillier Street", "number": "33"}],
  "bays": [{"socket": "B335541620301063C0:N", "bay": 0, "use": "shop", "x0": 0.2, "x1": 5.6, "height": 3.4,
            "shop_kind": "pharmacy", "hours": [9, 22],
            "brand": "Wexsons", "awning": false, "spillover": null, "evidence": ["ph1"], "notes": ""}],
  "signs": [{"socket": "B335541620301063C0:N", "bays": [0, 2], "form": "fascia", "x0": 0.2, "x1": 11.0, "z0": 4.9, "z1": 6.0,
             "text_zh": "威臣氏藥房", "text_en": "WEXSONS", "bg": "#1a5d62", "fg": "#f4f8f6",
             "light": "lit_box", "evidence": ["ph1"]}],
  "uncertain": ["bay 3 occluded by a truck in every photo"],
  "departures": []
}
```

The licence records are kept as references (dataset, floor, street and number), not copied wholesale; licence holder names are not needed.

---

### Position, columns and street walls (2026-12-22)

- **One grid.** The Lands Department buildings and the Highways and Transport Department shapes had been converted in two ways, 0.93 m apart. `placements.manifest(block)` puts the buildings on the pavements' grid. All tools read buildings through it.
- **Misplaced models.** `tools/source/city/placements.json` holds the agreed moves with their evidence. `check_shells.py` lists them as findings.
- **Columns** are kept from the survey, which holds most real ones. A column the survey lacks is built only where a photo shows it and the survey gives its place. An overhang alone is no evidence.
- **Set-back ground floors** (owner decision, 2026-12-23). The survey carries the widest floor straight down to the ground, so it often covers a pavement that is open in reality. Where a photo shows upper floors, a terrace or a canopy over the pavement, the ground floor stands 0.8 m behind the inner edge of the official pavement and the upper floors stay as surveyed. The ceiling is at the survey's own overhang, or else 4.6 m above the pavement (3.6 m for low buildings); that height is a rule, not a measurement. Where the wall goes straight up in the photo, nothing is cut: that would invent an overhang.
- **Straight walls on the pavement: the whole front moves** (owner decision, 2026-12-23). Where the photo shows a wall going straight up beside an open pavement and the model covers that pavement (`straight`), the whole front, all floors, moves back to the inner edge of the official pavement. The shift fades out over 4 m of depth, so the rear of the building stays as surveyed. It is measured from the wall at street level, not from ledges above it. Answer `keep` where the pavement is not really covered: a ramp in front of the wall, or a ground floor that already stands clear. Small shop boxes that the survey shows built out onto the pavement stay, and move with the wall; `check_shells.py` lists them.
  Two cases found near the bus route on 2026-12-23. A low podium recorded apart from its tower has no upper floor to leave standing: answer `straight`, which moves the podium and leaves the tower over the pavement. A building that really stands on pillars at the kerb, with the survey showing the archways, is `keep`: cutting it fills the archways in.
  Steps: `ground_floors.py find <block>` lists the fronts; answer each in `setbacks.json` from Street View (`overhang`, `straight`, `unclear`, or `keep`); `ground_floors.py build <block>`; rebuild the ground tiles and import; `build_shells.py`; `check_shells.py`, which also looks for old wall left in the opened strips.
- **Never a wall across a pavement** (owner decision, 2026-12-23). People walk under buildings, between the columns and under overhanging floors. The builder may carry a wall down to the ground only where the survey itself stops, never into an opening the survey shows over the mapped street. The collision leaves the same space free, and no shopfront is placed across it. `check_shells.py` fails a block that breaks this. The whole pavement workflow is the skill [hk-open-pavements](../.agents/skills/hk-open-pavements/SKILL.md).
- **Street walls** (layer L1c, `build_street_walls.py`): rough stone walls that hold up a street, where a photo shows one.
- **Parts list.** `part_census.py` and the skill `hk-identify-parts` list each building's big parts before anyone builds them.

## Levels of detail

Owner, 2026-12-27: raise the triangle budget and use LOD meshes. A block with detailed buildings has three levels, made by
[`tools/city/build_near.py`](../tools/city/build_near.py) and switched by [`scripts/city_lod.gd`](../scripts/city_lod.gd).

| Level | Distance from the middle of the block | Triangles per block, at most | What it is |
|---|---|---|---|
| Near | 0–180 m | 250,000 | everything `fit_parametric.py --street` builds |
| Mid | 180–420 m | 90,000 | without window bars, pipes and parts too small to see; also casts the shadow of Near |
| Far | from 420 m, no end | the old limit (1.3 × survey + 150 per building) | the surveyed shell in the wall colours of the detailed building |

Blocks made by the [constructor](../tools/city/constructor/README.md) (ten since 2026-12-30) have the same three levels and limits, written by `to_game.py`; their Far level is the constructor's own simple shape.

Finished shops and signs stay at every level. A "TODO: ..." panel shows only where the game has no shop or door yet.

**Shop storey from templates** (owner decision, 2026-12-28). The survey has sign boxes, brackets and bits of canopy baked into its walls as lumps, so its triangles are never copied. `template_storey` in `fit_parametric.py` reads only the outlines and draws upright extrusions of four kinds: walls and pillars that stand on the ground, overhangs and recesses that the house above shares, and canopies or set-backs at least 2.6 m long. Anything else is not built.

**Free space** (owner request, 2026-12-28). Shop fronts, name boards, hanging signs, awnings, goods and TODO panels must not cut through anything or be hidden by anything. The generators place them that way from the start: `settle` in `build_frontage.py` and `todo_panels` in `street_level.py`, both on `free_space.py`. A piece that fits nowhere is left out and noted in the frontage record. `overlaps.py <block> --list` tests the finished files (exit code 1 if anything is found) and lists what small things still stand out. A block without a near model still has the survey's sign boxes in its walls; the sign art around those cuts into them until the block is built.

**Description of the facades** (2026-12-28). `describe_facades.py <block>` drafts what the templates need from the Lands Department models with photos: tiers, storey height, windows and colours per side, and where shops, name boards and hanging signs are. It writes `tools/source/city/parametric/<block>.json` and `marks/<block>.json`, and never overwrites a file made by hand. It works only where those models are on disk; the others would have to be downloaded first. A row of shops goes on through stretches the reader is less sure of (over 0.2) as long as part of it is clearly a shop (over 0.5): tried on marked blocks it was not taught on, that finds 86 to 96 % of the shops (61 to 80 % before), and up to 7 points more of the panels stand where there is no shop.

**Changes by a person** go into `tools/source/city/parametric/edits/<block>.json`: `{"why": {"<building>": "what and which reference"}, "parametric": {"keep": [...], "buildings": {...}}, "marks": {"sides": {...}}}`. They are laid over the draft every time, so a new draft keeps them. A building under `keep`, and every landmark in `tools/source/city/landmarks.json`, stays as the game's own shell.

To put a block in the game:
1. `describe_facades.py <block>`, unless it is described by hand
2. `build_near.py <block>`
3. `install_near.py <block>`, which adds it to the scene and changes nothing else there
4. let Godot import it, then run `write_collision.gd -- <block>`

`assemble_city.gd` does steps 3 and 4 for the whole city, but gives every node a new id.

## 5. What we cannot reconstruct, and the replacement

| Real thing | Why not | Replacement (source) |
|---|---|---|
| Brand names and logos on signs | Trademarks | Fictional brand from the vetted table, keeping the trade, colour family and sign form ([BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md)); local shops use [hk_brands.json](../tools/source/city/facades/hk_brands.json). Traditional Chinese glyphs in game. Rejected names stay rejected. |
| The exact sign text | Trademark and privacy; legibility | Fictional text with the same script mix, length class, colours and placement. Fonts and glyph safety as in [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md). |
| Shop interiors | Cost: 5,684 triangles per bay for little effect at bus speed | Zero carved interiors. The facade stays flat, and one of five flat treatments is applied per bay: sticker-bombed glass, shadow-puppet frosted glass, two-layer paper-theatre parallax, roll-up shutter gags, or sidewalk spillover and kinetic hero props. Gated by `shop_kind`. Average ≤ 150 triangles per bay. |
| Neon tubes | Cost: 86,528 triangles for 16 signs; aliasing | Fake 2D HDR neon: emissive quads on 3D cabinets and brackets, about 185 triangles per sign ([street_review README](../tools/city/street_review/README.md)). If close-ups fall short, use 3D tubes under 25 m and quads beyond, with `visibility_range`. Day emission at 8 %. |
| Billboards and ads | Third-party marks | "TODO: ads" panels (`marks` in the block's shell rules) until their own art exists. |
| Photo textures | Licence (Street View terms) | Clean generated PBR materials from the shared library; no grime ([ART_STYLE_GUIDE.md](ART_STYLE_GUIDE.md)). |
| Sign texture inside the building atlas | Blurry at 16 px/m | Signs and storefront art on their own quads at 64–128 px/m, never in the building atlas. |
| Street-name plates | Allowed | Real names, official style. |

**How the comic treatments and the evidence rule fit together (owner decision, 2026-12-21).** AGENTS.md says evidence decides what belongs. This replaces the shopfront skill's fixed mix per four bays.

| Decided by evidence (section 3) | Free for the script |
|---|---|
| Where each shop is, and how wide | The trade, as long as it suits the street |
| Lobbies, stair doors and blank walls, which never become shops | Which window style it gets |
| Sign position, size and form | Fictional name, artwork and colours |
| Whether there is an awning | Shutter gags, shown when the shop is closed |

- **Variety:** mix the window styles evenly across the real shops of a street. Neighbouring shops never share one.
- **Open and closed looks:** every shop has an open look (glazing, silhouettes or parallax) and a closed look (a shutter, where the shutter gags go). **The game clock switches between them**, using opening hours by trade with a small random offset per shop. A 24-hour convenience store never closes. Opening hours per shop are not built yet.
- **Pavement props and moving extras** go only where photos show goods or signs outside that shop. A shop with no clear photo may have them if photos show them elsewhere on the same street; list them under `departures` as invented.
- **Real street props come first:** stacked cartons, white sacks, hand trolleys and goods displays, as the Des Voeux Road West photos show. None of these are modelled yet.
- **Jokes are occasional accents:** the arguing sign boards, the toilet paper tower, and the moving extras (LED strip, giant cup, green cross, tube man). At most one or two moving extras per block, and never over a shop name.
- **Needs proper models:** the red stools and crates in the shopfront study are plain boxes.
- Props and jokes still match the trade (`shop_kind`).

---

## 6. Budgets (from the existing skills)

- Storefronts: ≤ 150 triangles per bay on average, hero bays ≤ 220.
- Signs: about 185 triangles each with fake neon.
- Building atlas: ≤ 4096 × 4096 per block, at 16 px/m for walls; signs and shopfront art go elsewhere at ≥ 64 px/m.
- Trees and street decor: shared instanced models only; no unique mesh per item.
- Per block: report triangles, draw calls and texture memory per layer in the block report, so a generator change shows its cost.

---

## 7. Decisions for the owner

1. ~~Adopt the scoring checklist~~ **Agreed 2026-12-21:** the 100-point score in section 1. For storefronts and signs, position and size count most. Shop type was removed from the score later the same day.
2. ~~Confirm the landmark list~~ **Agreed 2026-12-21:** the landmarks in section 1 (20, and 21 since 2026-12-24).
3. ~~Approve the layer split~~ **Agreed 2026-12-21:** separate layers, starting from an empty city (section 2). Nothing is migrated.
4. ~~Google data~~ **Agreed 2026-12-21:** CSDI for rebuilding, Street View for validation only, no Google Places (section 3). Shopfront positions and sizes come from the survey plus Mapillary, with rules where photos fall short (section 3).
5. ~~CSDI licence datasets~~ **Agreed 2026-12-21** as part of 4: CSDI is the source for rebuilding. The licence terms still need confirming before anything ships (T9).
6. ~~Comic treatments~~ **Agreed 2026-12-21:** evidence sets the shops, signs and awnings; the look is scripted; real street props first, jokes as accents (section 5).
7. ~~Order of work~~ **Agreed 2026-12-21:** pilot block_-7_-3 (Des Voeux Road West by Ko Shing Street; 20 buildings, game stop "Dried Seafood Street") from start to finish. Then fix the method, test Western Market against the landmark standard, build plain shells city-wide, and add shopfronts and signs block by block from the bus route.
8. Bus stations: which one is the player's base, and which others get built in detail. The gameplay design for the base is a separate document.
9. **Two passes, proposed by the owner 2026-12-22:** ground and buildings first, shopfronts, signs and neon second (section 4). Sign rules for pass 2 are in [the shopfront spec](SHOPFRONT_LAYER_SPEC.md).
10. **More neon than today, decided by the owner 2026-12-23:** neon may go beyond the evidence, as a deliberate creative departure. The amount must be adjustable, and added signs are marked as invented. Details are in [TODO](../TODO.md).
