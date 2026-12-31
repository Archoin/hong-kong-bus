# Neon Bus: Hong Kong · TODO

Priorities follow the [city rebuild guide](docs/CITY_REBUILD_PRIORITIES.md). P1 covers core identity and playability, P2 covers supporting details, and P3 covers optional ambience. Within each priority, work from the top down.

Follow the [Hong Kong reference rule](AGENTS.md) before design work. Record dated sources, distinguish observation from interpretation, and show the evidence alongside each review. Keep the approved version available during iterations.

## PV (promotional video)

The PV sets the order of work: what its cameras see comes first (owner, 2026-12-23).

- [x] **P1 — Write a new PV script.** Approved by the owner on 2026-12-23: [PV script](docs/PV_SCRIPT.md), 75 seconds and ten shots. The [shot file](tools/pv/storyboard.json) follows it and replaces the nine-shot version. The script lists what still has to be built for each shot.
- [ ] **P1 — More neon than today, with an adjustable amount.** Requested by the owner on 2026-12-23. Most real neon in Wan Chai is gone, so the true amount is too thin for the title. Add one "neon amount" setting that the PV and the game both read:
  - The lowest value shows only signs with evidence that they stand there today. The highest value packs the street with signs.
  - Raising it only adds signs. The ones already there stay in place, so two levels can be compared from the same camera.
  - Allow a different value per street, so Lockhart Road can be denser than Hollywood Road.
  - Mark the added signs as invented in the data. They use the fictional brands, and must not block or cut into other signs, awnings, windows or the bus.
  - [x] The setting exists (2026-12-31): `tools/city/constructor/sign_density.json`, a value for each street, used when a block is built (rule 24 of the constructor). In the game on `block_21_8` and `block_1_3` only. It is part of the building, not a switch at run time.
  - [ ] The owner picks the level for Lockhart Road from `docs/STREET_SIGNS.html`. Today it is 3.1. About 5 is the most that fits, as no sign may hide the middle of another (owner, 2026-12-31).
  - Test at least three levels on Lockhart Road, day and night, and record the frame rate of each. The owner picks the level. A [2006 photo of Johnston Road](https://commons.wikimedia.org/wiki/File:WC_Johnston_Road_nite2.jpg) is the proposed starting target for mood only; it is too old to show what stands there now.
- [ ] **Design phase first: lamps, bus stop signs and station structures, storefronts, signs and neon.** Owner decision, 2026-12-23. They need one consistent art style. Agree the design with the owner before any more work on these, small fixes included. This also holds back the neon amount setting above and the lamp posts below. Bus stop locations and bays may be reworked now.
- **P1 — Bring the city back into the PV and the game.**
  - [x] **New ground and 53 trial blocks connected (2026-12-23).** 682 ground tiles (91 added for hillsides and the harbour front), 1,357 buildings, collision for both, road heights from the new ground. The old land, streets, paint, kerbs and walls are deleted; tag `city-before-ground-purge` has them.
  - [x] **Buildings for the Central and Wan Chai shots (2026-12-23).** 60 more blocks with 547 buildings are in the game, and three more let in by the owner on 2026-12-24: 118 blocks, 1,911 buildings.
  - [x] **14 more blocks for the bus stop and skyline shots (2026-12-24).** 88 buildings, IFC among them: 132 blocks, 1,999 buildings. The bus stop shot went from 32 to 99 % of the buildings its camera should see, the skyline shot from 34 to 57 %.
  - [x] **The rest of the blocks the PV cameras see (2026-12-24).** 45 blocks with 428 buildings: 177 blocks, 2,427 buildings. Nine of ten clips have every building in view.
  - [ ] **Food market `block_-16_-4`** is 12 % over the triangle limit (8,555 of 7,653) because of its thin fins. It is 0.7 % of the harbour clip. Owner decides.
  - [ ] **The PV clearance check does not report missing blocks:** `priority_blocks` lists only installed ones. Compare with all blocks in `tools/source/city/blocks` when a shot looks empty.
  - [ ] **74 fronts on 52 buildings in the blocks added on 2026-12-24 have no photo check:** 11 fronts in `block_7_4`, `block_6_4` and `block_10_3`, and 63 in 21 of the 45 newest blocks. New Street View photos need the owner's yes.
  - [x] **Streets levelled (2026-12-24).** Road and pavement share one smooth surface within 20 cm of the survey (`tools/city/street_levels.py`): half the ripple. All ground, markings, heights and 177 building blocks rebuilt.
  - [ ] **Bridges and elevated highways, city-wide.** `build_city.gd` draws all 67 flyover lines as a thin plate at 10 m, mostly without columns. The Lands Department data on disk has 219 bridges, flyovers and footbridges (`INFRASTRUCTURE`); none is used. Done on 2026-12-28: 500 m of the Connaught Road West flyover at seconds 3 to 4 of the PV (`I325771665707063C0`), rebuilt from parameters with two ramps, collision and two detail levels (`tools/city/highway/`, `tests/test_highway.gd`). The bus can drive on it; an invisible wall stops it at each open end, because the old plates beyond have no collision. Next: the rest of the same road, then the others the PV shows, then the rest.
  - [ ] **Buildings without an official model.** OpenStreetMap has 113 buildings of 60 m² or more in the drivable area that our Lands Department files lack; some may be out of date. The PV cares most about Man Mo Temple, Lit Shing Kung and Bridges Street Centre beside the bus stop. They need another source for shape and height.
  - [x] **Sun Yat Sen Memorial Park Sports Centre, landmark 21 (2026-12-24).** Built from sheet `11-SW-2D`, with the park shore behind it. Its name sign and logo wait for the sign design phase. The same sheet holds one small building more, `B323961681101063C0` (5.5 m high, just outside the map), not built.
  - [x] **Roads under the harbour water (2026-12-24).** The Western Harbour Crossing entrance and a sunken road near x 2070 were flooded. `tools/city/shoreline.py` finds the shoreline with surveyed roads counted as land; `--check` fails if any street is under the water.
  - [ ] **Invisible blockers off the mapped pavement.** Where no pavement is mapped (parks, private forecourts) the builder fills the space under beams and overhangs. The sports centre is fixed with `open_as_surveyed`; look for other buildings on columns in such places.
  - [ ] **Steps missing in the hill clip:** the pavement between stairs S02 and S03 in `block_1_2` is a slope; the photos show small steps.
  - [ ] **Three PV clips are darker since the streets were levelled:** by the end market 13 %, neon street 19 %, rain up to 48 %. The automatic exposure settles lower; the rain clip repeats exactly. Cause not found.
  - [ ] **Yellow lines that wander off the kerb.** At the Man Mo Temple stop the kerb is straight but the official double yellow line swings 0.4 to 1.2 m away from it. Let lines that run beside a kerb follow it (`build_road_paint.py`).
  - [ ] **Two hairpins the bus cannot take in one go:** Seymour Road (-153, 405) and Aberdeen Street (-43, 398). The lane doubles back more sharply than the bus turns, and buildings now stand where it used to swing out. Free drive sticks on 5 of 40 trips (3 before).
  - [ ] **Lane at Aberdeen Street and Caine Road** jumps between two road levels 3 m apart near (-44, 409); the test bus now sticks there.
  - [ ] **Three blocks left out:** `block_8_2` still has a wall across a pavement. `block_18_10` and `block_19_9` pass with the current builder and can go in; no PV camera sees them.
  - [ ] **Bus stop placement is not repeatable.** Running `road_heights.py` and `place_stops.py --write` again moves Raimondi College from 2 to 17 m from the real stop. After a ground rebuild, keep the committed stop places in `district.json` and `scripts/district.gd`.
  - [ ] **Old faults in two new blocks:** a wall of `B346591590901063C0` (`block_10_4`) does not reach the ground at 3 points, and two shopfront slots overlap by 1.7 m in `block_22_9`.
  - [x] **All 177 blocks use the current shell builder (2026-12-24).** 23 blocks have 25 failed checks (25 blocks and 38 before).
  - [ ] **Tram rails** lie a few metres off the new road, for example on Des Voeux Road West.
  - [x] **White road markings (2026-12-23).** Sizes from Cap. 374G: [ROAD_MARKINGS.md](docs/ROAD_MARKINGS.md).
  - [ ] **Markings still missing:** parking bays, striped areas, white zebra crossings, LOOK LEFT and LOOK RIGHT.
  - [x] **Bus stop locations (2026-12-23).** 38 of 40 stops stand at the surveyed kerb. Waterfront Park and Pacific Place are at their old places.
  - [ ] **Lamp posts, second pass.** All 1,184 were taken out on 2026-12-28 (owner decision): 442 stood on the surveyed carriageway, because the bake placed them beside the old street lines. Place them again in a pass of their own, on the surveyed pavement and clear of flyovers. Positions are in the Highways Department records ([L8](docs/CITY_BLOCK_GUIDELINE.md)); the look waits for the design phase. Until then night streets are nearly black, since the street light came from the lamps.
  - [ ] **Free-roam lanes.** The bus still sticks on 3 of the 40 trips: Upper Albert Road (608, 903), where the route has no surveyed road; Wyndham Street (340, 499), where it picks the wrong level; Staunton Street (37, 326), a tight turn after a drop.
  - [ ] **Survey edge in the harbour opening shot:** a jagged green edge in the foreground of the last seconds.

## Road and land textures

- [x] **P1 — Clean road, pavement and land textures (2026-12-23).** Requested by the owner. The scans are deleted; sources and uncertainties are in [GROUND_MATERIALS.md](docs/GROUND_MATERIALS.md). Still open: the real colour of each pavement, which the map does not give.

## Building materials

- [ ] **Infer and assign materials to buildings.** Requested by the owner on 2026-12-23. First block (`block_-2_-2`, Western Market) built on 2026-12-24; method and references in [WALL_MATERIALS.md](docs/WALL_MATERIALS.md). After the review: a skill, the film's streets and landmarks from photos, then the other blocks by rule. The rebuilt shells have plain test walls. Give each building a wall material, such as tile, painted render, concrete, stone or glass, from the clean shared library, and record what each choice is based on. Sources: dated photos with a free licence and the Lands Department model with photos. Street View may only check the result; no colours or textures are taken from it ([guideline](docs/CITY_BLOCK_GUIDELINE.md)).

- [ ] **P1 — Build the reusable v3 building facade & window workflow and prove it on 1 benchmark block.** Follow the handoff roadmap in [docs/FACADE_WORKFLOW_V3_PLAN.md](docs/FACADE_WORKFLOW_V3_PLAN.md): replace flat 16 px/m PIL rectangles and banded night windows with shared tiling PBR materials, a unified Godot interior-mapping window shader, parametric 3D ribs/ledges, a hard spec validator, and a strict 5-gate per-block runner (`refs → validate → build → qa → approve`).

- [ ] **P1 — Enrich comical ground-floor storefronts beyond the initial 4-bay kit.** Expand `hk_comical_shopfronts` with higher visual variety, stronger depth/parallax (Paper-Theater 2-Layer Parallax, Shadow-Puppet Frosted Glass, Sticker-Bombed Glass, Roll-Up Shutter Gags with Shop Cats), and shop-kind-matched window props so adjacent bays never look repetitive or flat.

- [ ] **P1 — Build a Hong Kong Ads / Billboard Generator.** Replace the `"TODO: ads"` panels (`marks` in `tools/source/city/shells/<block>.json`; so far only `block_-2_-2`) and the older `"Ads to be added"` (`廣告位招租`) panels on surveyed protruding billboard and podium ad-panel faces with a procedural generator of crisp, trademark-safe fictional Hong Kong advertisements (banks, telecom, transit, travel, food & beverage) mounted as dedicated high-res quads (never baked into low-res building atlases).

- [ ] **P1 — Remove low-quality textures across the buildings.** Audit walls, roofs and trim across the PV and Free Roam. Remove generic grids, stretched or repeated patterns and unsupported overlays at their source so rebuilding cannot restore them. Default to a clean, plain material where the texture adds no credible detail. Preserve verified architectural features and approved signs and shopfronts. Compare before and after in identical daylight and night views.

  Start at 00:09 in the harbour reveal of the earlier nine-shot PV (its shot file is in git at `511f18ea`). Check the pale green and tan roofs in block 4, −3 against the Lands Department sheets for B340801657101063C0 and B340971657101063C0. The elevations show foliage and roof profiles. They do not establish a roof grid or precise planting layout. Check the [atlas generator](tools/city/facades/build_facade_atlas.py) and other material paths throughout the city.

## Player minibus

- [ ] **P1 — Remake the player vehicle as a recognisable Hong Kong public light bus.** Compare the older front and rear captures with the current PV under matched camera and lighting conditions. Collect front, side, rear and three-quarter photos of the same vehicle generation. Compare body proportions, wheel placement, roofline, glazing, door, destination box, fare card and livery. Present three alternatives alongside the earlier and current versions. Revise the selected model before replacing the live asset. Verify door and wheel movement, passenger boarding, lighting, collision and chase-camera views.

  Start with the [vehicle research](docs/RESEARCH.md#hong-kong-minibus) and [Shau Kei Wan photo, 25 October 2005](https://commons.wikimedia.org/wiki/File:Rmb_le9372.jpg). Confirm the reference generation against the intended bus. Local comparison captures are `captures/driving_vehicle_front.png` and `captures/driving_vehicle_rear.png`. Check the [model](assets/models/minibus.glb), [runtime styling](scripts/bus.gd) and [PV presentation](tools/pv/pv_director.gd) separately.

## Street items

Survey the **entire street-item inventory** by district and function. For each family, show three reference-backed alternatives at pedestrian and bus height, collect feedback, revise and review again before wider placement. Check scale, spacing, pedestrian access and bus clearance. Leave unsupported items out.

- [ ] **P1 — Redesign minibus stands, stop poles and route information.** Distinguish minibus stands from ordinary bus stops and interchange fixtures. Test legibility and boarding positions in a working street scene.
- [ ] **P2 — Redesign bus shelters, chairs, benches and waiting areas.** Match local construction, seating, queue arrangements and available pavement width.
- [ ] **P2 — Redesign street plants, trees and planters.** Verify species appearance, size, planting method and placement against local photographs. Keep the rejected pocket garden out.
- [ ] **P2 — Redesign the remaining street furniture.** Include railings, bollards, bins, lamps, barriers and any other items found in the inventory. Review the complete set together on a real Hong Kong street before rollout.

## Pavements

- [ ] **P1 — Fix the pavements: too narrow, broken off, stairs missing.** Reported by the owner on 2026-12-22 from the Street View pairs. Order agreed: stairs, then the unmapped gaps, then narrow pavements.

  - **Stairs: the method works on three hillside blocks (2026-12-22).** 13 stairs are built, with railings where the photo shows them, on Aberdeen Street, Chung Wo Lane, Wa In Fong East, Eastern Street, and Po Tuck Street with the road below it. The steps are in [hk-stair-pavements](.agents/skills/hk-stair-pavements/SKILL.md); the builder extends the other agent's staircase slicer (`StairPavement` on `LaneModel` in [build_csdi_roads.py](tools/city/build_csdi_roads.py)).
  - [x] **Run across the city (2026-12-23).** 419 more steep sections answered: 77 stairs, 246 plain slopes, 94 unclear, 2 recorded twice. All sections answered `stairs` are built.
  - [ ] **Unclear sections, left smooth.** Each has its reason under `seen` in `tools/source/city/stairs/`. Look again when better photos exist. Six have no Street View photo nearby: `block_-24_3` S01, `block_-25_4` S01, `block_13_11` S01, `block_2_13` S01b, `block_5_10` S01, `block_8_10` S01.
  - [ ] **Stairs the photo shows but the survey does not support.** `block_-3_1` S01 (wide stone stair, the survey has a 5 m wall there) and the walkway `block_17_10` S02 with `block_17_11` S01. They need a height source other than the survey.
  - [ ] **Granite landmark stair** (`block_5_6` S03): needs its own model, with balustrades.
  - [ ] **Single steps spread along a slope** (`block_-14_-1` S02 and S04): the photo has one step every metre or two; the builder bunches them into a short flight.
  - [ ] **Survey banks and walls under level pavements.** Many "no stairs" answers are level pavements in the photo with a steep bank or wall in the survey below them, for example `block_17_12`, `block_16_11`, `block_5_8`, `block_20_13`, `block_-1_7`.
  - [ ] **Eastern Street, top stair** (`block_-9_1` S05): the official shape covers stair, planter and slope as one, so the place comes from OpenStreetMap. From the same camera the photo shows it further left. Needs a decision on the position.
  - [ ] **Po Tuck Street, south side** (`block_-16_1` S01a to S01g): OpenStreetMap says steps for 100 m, the photos show a raised, nearly level pavement with single steps. Left smooth.
  - **The survey ground is on the pavement grid everywhere (2026-12-22).** All 591 tiles of that time were rebuilt with the 0.91 m east, 0.19 m south correction (`survey_affine` in [survey_surface.py](tools/city/survey_surface.py)).
  - [ ] **Banks and walls under hillside pavements.** At six places the correction puts part of a bank or wall under a pavement: `block_20_12` (2016, 1279), `block_14_12` (1484, 1225), `block_-11_2` (-1093, 298), `block_-23_3` (-2203, 362), `block_-3_0` (-243, 37), and `block_6_9` (608, 921), which was steep before. Look at each in Street View before changing anything.
  - [ ] **Eastern Street, school** (`block_-9_1`, beside S07): the gate, the school wall, and the low wall with railing that goes on uphill past the steps.
  - [ ] **Eastern Street, garden wall** behind the narrow stair (`block_-9_1` S04).
  - [ ] **Upper path beside the flyover** (`block_-16_1` S08): the handrail slopes, but a parapet hides the surface. Left smooth.
  - [ ] **12 places where the survey drops through a pavement like a wall** (1.5 to 6 m² each): `check_ground.py --check coverage` lists them as `largest_steep_patch_m2`.
  - **Too narrow.** One cause is fixed: buildings stood 0.9 m west and 0.2 m north of the pavements because two map conversions were mixed ([placements.py](tools/city/placements.py)). Building outlines still cover about 41,800 of 372,700 m² of mapped pavement. Part of that is real (upper floors over the pavement), part is misplaced models.
  - **Broken off.** Measured along the road edges of the 76 test blocks: 72 gaps of 2 to 15 m between two stretches of pavement. At 26 the other side is mapped as road, at 17 as a car entrance, at 3 a building stands there, and at 26 the official map shows nothing. The last 26 are answered from Street View (2026-12-23, [pavement_gaps.json](tools/source/city/pavement_gaps.json)): 8 are filled, 3 show pavement but stay open for the reason in `note`, and 15 are something else.
  - [ ] **The other 226 unmapped gaps in the city** (252 in all). `tools/city/pavement_gaps.py find | photos`, then answer each one. Expect about a third to need filling.
  - [ ] **Mouths of roads the map leaves out.** At 9 of the 26 gaps the photo shows a side road, a car park ramp or an access yard, and the game has bare ground. They need a shape from another official source; the photo must not be measured.
  - [ ] **Stair at the end of the street, `block_-4_0` (-355, 96):** a wide stair that no official shape covers.
  - [ ] **Garage entrance `block_20_13` (2036, 1338):** brick pavement crosses it in the photo, but the survey has a building wall there.
  - [ ] **Set ground floors back under overhanging upper floors.** 759 buildings in 220 blocks cover 3 m² or more of mapped pavement at street level (2026-12-23; the earlier 647 missed parts of buildings on slopes). The survey carries the widest floor down to the ground. Tool: [ground_floors.py](tools/city/ground_floors.py), answers in [setbacks.json](tools/source/city/setbacks.json), rule in [CITY_BLOCK_GUIDELINE.md](docs/CITY_BLOCK_GUIDELINE.md).
    - [x] Tested on `block_20_11`, `block_-2_1`, `block_-4_0`: 42 fronts answered, 13 buildings set back.
    - [x] Near the bus route (within 120 m, 53 blocks, 313 fronts, 2026-12-23): 228 buildings changed, 133 moved back and 96 set back (one had both).
    - [x] The 30 new blocks for the Central and Wan Chai shots (2026-12-23): 124 fronts on 91 buildings checked with 134 photos. 53 buildings set back and 19 moved (one had both), 1,741 m² opened under upper floors and 238 m² of pavement freed.
    - [ ] 17 fronts there are unclear and left as surveyed, reasons under `seen` in `setbacks.json`: `block_10_4` S; `block_12_6` 3494315612 E, N, W; `block_13_7` 3499715539 on all sides; `block_17_10` 3539515260 N and 3543015250 S; `block_19_8` 3564115496 S; `block_20_9` 3572815328 W; `block_22_9` 3590115362 E; `block_23_10` 3599215219 E, S, W; `block_5_6` 3418115654 S.
    - [ ] Two fronts in `block_9_4` overlap the pavement by only 0.4 m. Left as surveyed, because the block is at its agreed triangle count.
    - [ ] A low 1.4 m stub wall from the survey stands at the pavement edge in `block_20_7` (front 39), and a hairline of light shows along a wall joint in `block_6_6` (front 113).
    - [ ] 5 fronts there are hidden in the photos: `B337451595801063C0` N, `B337521594801063C0` E and S, `B338801602401063C0` W, `B338831602701063C0` W.
    - [ ] The finished blocks `block_-7_-2` and `block_-7_-3`: 9 narrow fronts, not moved so that the approved blocks keep their fronts.
    - [ ] Farther than 120 m from the route: 641 fronts on 497 buildings in 163 blocks. The survey alone picks the right answer only about 7 times in 10, so they need photos. No new Street View downloads without the owner's yes (budget).
    - [x] Straight walls that cover open pavement: 25 whole fronts on 18 buildings moved back 0.3 to 1.4 m, 193 m² of pavement open again (owner decision, 2026-12-23). 2 more fronts left as they are.
    - [x] **Walls across the pavement** (owner, 2026-12-23): the shell builder closed walkways between columns and under overhangs, and the collision did too. Fixed in `build_shells.py`, checked by two new lines in `check_shells.py`, written up in the skill [hk-open-pavements](.agents/skills/hk-open-pavements/SKILL.md). The two finished blocks were rebuilt as well.
    - [x] **Watertight buildings** (owner, 2026-12-25, after a tower in the tour video showed the sky through its foot): `build_shells.py` closes the undersides the survey leaves out, and `check_shells.py` fails a block where one can see into a building or where a building floats.
    - [ ] **33 small see-through spots left in 30 blocks** (`check_shells.py` lists them, 1 to 20 m² seen, most under 5). The two largest, `B336491638702063C0` in `block_0_-1` and `B331531655602063C0` in `block_-6_-3`, are street entrances without a wall in the survey: they need doors or shutters in pass 2, not a wall.
    - [ ] Thin slits of light in the underside of the footbridge over Connaught Road Central. The bridge is not a building, so the new check does not look at it.
    - [ ] **Three towers whose podium the survey leaves out** ([missing_podiums.json](tools/source/city/missing_podiums.json)): `block_1_1`, `block_11_6`, `block_21_5`. Their walls go straight down to the ground, which is a guess. Find a source for the real podiums, first for the convention centre tower in `block_21_5` (47 m of walls guessed).
    - [ ] Four short pieces still cross a pavement: `B335931605701063C0` (outdoor stair, 3.5 m), `B331821651801063C0` (1.5 m), `B337011600401063C0` and `B340021612801063C0` (1 m each). Small collision pieces (1 to 4 m²) remain in 4 blocks (`block_0_-1`, `block_3_3`, `block_5_1`, `block_18_9`); door steps, plinths and strips under low ledges are fixed since 2026-12-25 (`doorsteps` in `build_shells.py`).
    - [ ] `B330731646801063C0` in `block_-6_-2` stands on about 25 m of mapped pavement but is not in the list of fronts. Find out why.
    - [ ] Small faults left near the route: 20 cm wall slivers at the end of opened strips (`block_-2_-2`, `block_-3_-1`, `block_0_-2`, `block_1_4`, `block_5_1`), a low box under the overhang of `B341101621301063C0`, a dark slit beside `B340651629801063C0`, `block_3_-1` over its triangle limit. `check_shells.py` lists the rest.
    - [ ] Small leftovers from the moves: a low step at the forecourt of `B357331515802063C0`, a faint hairline on the south wall of `B333281626801063C0`, about 4 m² of pavement still under `B334891613601063C0`.
  - [ ] **Buildings that touch a road:** 44 answered in [on_road_review.json](tools/source/city/on_road_review.json), none moved. 4 need an opening for a road that runs inside, 3 lift towers need a newer pavement outline, 9 are unclear. `B339051607602063C0` in `block_2_2` overlaps a tower and the road by up to 3.4 m; it may be an older building on the same plot.
  - [ ] **Second copies in the survey:** `B350971567701063C0` and `B335341634102063C0` are left out. Their ids point 60 m and 14 m away, so a real lift and a real house may be missing there.
  - [ ] **Pavement mapped as a 0.2 m strip:** `block_-10_5` (-951, 587) and `block_-14_-1` (-1381, -63). The photos show normal pavement. Part of the narrow pavement work.
  - **Width, same 76 blocks.** 22 % of the pavement along roads is under 1.5 m wide on the official map; 39 % once building outlines are laid over it.
  - The question `stair_pavement` in [hk-identify-parts](.agents/skills/hk-identify-parts/SKILL.md) finds stair pavements block by block.

## Time-dependent shopfronts

- [ ] **P1 — Make retail opening states follow game time.** Start on Bonham Strand and Wing Lok Street. Use [address-specific observations](docs/BONHAM_WING_LOK.md#shop-opening-hours-and-reference-limitations) and verified weekday, weekend and holiday hours. Label estimates. Separate trading premises from gates, lobbies, utility vents and permanently vacant units. Keep each shop's fictional identity fixed.

  The [pilot painter](tools/city/street_review/bonham.py) bakes one appearance per section. The [generic shader](assets/shaders/pbr_building.gdshader) has a shared opening signal but fixed shutters. Connect both paths to the [game clock](scripts/render_modes.gd). Coordinate shutters, visible stock, pavement boxes and interior lights. Allow signs to stay lit independently where appropriate.

  Review matched views at 08:00, 13:00, 18:00 and 21:30. Test midnight, time skips and reloads. Verify that neighbours can differ, no stock floats in front of closed units, and collision, memory and frame time remain within budget.
