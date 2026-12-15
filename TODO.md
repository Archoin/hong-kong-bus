# Neon Bus: Hong Kong · TODO

Priorities follow the [city rebuild guide](docs/CITY_REBUILD_PRIORITIES.md). P1 covers core identity and playability, P2 covers supporting details, and P3 covers optional ambience. Within each priority, work from the top down.

Follow the [Hong Kong reference rule](AGENTS.md) before design work. Record dated sources, distinguish observation from interpretation, and show the evidence alongside each review. Keep the approved version available during iterations.

## Building materials

- [ ] **P1 — Build the reusable v3 building facade & window workflow and prove it on 1 benchmark block.** Follow the handoff roadmap in [docs/FACADE_WORKFLOW_V3_PLAN.md](docs/FACADE_WORKFLOW_V3_PLAN.md): replace flat 16 px/m PIL rectangles and banded night windows with shared tiling PBR materials, a unified Godot interior-mapping window shader, parametric 3D ribs/ledges, a hard spec validator, and a strict 5-gate per-block runner (`refs → validate → build → qa → approve`).

- [ ] **P1 — Enrich comical ground-floor storefronts beyond the initial 4-bay kit.** Expand `hk_comical_shopfronts` with higher visual variety, stronger depth/parallax (Paper-Theater 2-Layer Parallax, Shadow-Puppet Frosted Glass, Sticker-Bombed Glass, Roll-Up Shutter Gags with Shop Cats), and shop-kind-matched window props so adjacent bays never look repetitive or flat.

- [ ] **P1 — Build a Hong Kong Ads / Billboard Generator.** Replace the temporary `"Ads to be added"` (`廣告位招租`) placeholder panels on surveyed protruding billboard and podium ad-panel faces with a procedural generator of crisp, trademark-safe fictional Hong Kong advertisements (banks, telecom, transit, travel, food & beverage) mounted as dedicated high-res quads (never baked into low-res building atlases).

- [ ] **P1 — Remove low-quality textures across the buildings.** Audit walls, roofs and trim across the PV and Free Roam. Remove generic grids, stretched or repeated patterns and unsupported overlays at their source so rebuilding cannot restore them. Default to a clean, plain material where the texture adds no credible detail. Preserve verified architectural features and approved signs and shopfronts. Compare before and after in identical daylight and night views.

  Start at 00:09 in the harbour reveal of the [nine-shot PV](tools/pv/storyboard.json). Check the pale green and tan roofs in block 4, −3 against the Lands Department sheets for B340801657101063C0 and B340971657101063C0. The elevations show foliage and roof profiles. They do not establish a roof grid or precise planting layout. Check the [atlas generator](tools/city/facades/build_facade_atlas.py) and other material paths throughout the city.

## Player minibus

- [ ] **P1 — Remake the player vehicle as a recognisable Hong Kong public light bus.** Compare the older front and rear captures with the current PV under matched camera and lighting conditions. Collect front, side, rear and three-quarter photos of the same vehicle generation. Compare body proportions, wheel placement, roofline, glazing, door, destination box, fare card and livery. Present three alternatives alongside the earlier and current versions. Revise the selected model before replacing the live asset. Verify door and wheel movement, passenger boarding, lighting, collision and chase-camera views.

  Start with the [vehicle research](docs/RESEARCH.md#hong-kong-minibus) and [Shau Kei Wan photo, 25 October 2005](https://commons.wikimedia.org/wiki/File:Rmb_le9372.jpg). Confirm the reference generation against the intended bus. Local comparison captures are `captures/driving_vehicle_front.png` and `captures/driving_vehicle_rear.png`. Check the [model](assets/models/minibus.glb), [runtime styling](scripts/bus.gd) and [PV presentation](tools/pv/pv_director.gd) separately.

## Street items

Survey the **entire street-item inventory** by district and function. For each family, show three reference-backed alternatives at pedestrian and bus height, collect feedback, revise and review again before wider placement. Check scale, spacing, pedestrian access and bus clearance. Leave unsupported items out.

- [ ] **P1 — Redesign minibus stands, stop poles and route information.** Distinguish minibus stands from ordinary bus stops and interchange fixtures. Test legibility and boarding positions in a working street scene.
- [ ] **P2 — Redesign bus shelters, chairs, benches and waiting areas.** Match local construction, seating, queue arrangements and available pavement width.
- [ ] **P2 — Redesign street plants, trees and planters.** Verify species appearance, size, planting method and placement against local photographs. Keep the rejected pocket garden out.
- [ ] **P2 — Redesign the remaining street furniture.** Include railings, bollards, bins, lamps, barriers and any other items found in the inventory. Review the complete set together on a real Hong Kong street before rollout.

## Time-dependent shopfronts

- [ ] **P1 — Make retail opening states follow game time.** Start on Bonham Strand and Wing Lok Street. Use [address-specific observations](docs/BONHAM_WING_LOK.md#shop-opening-hours-and-reference-limitations) and verified weekday, weekend and holiday hours. Label estimates. Separate trading premises from gates, lobbies, utility vents and permanently vacant units. Keep each shop's fictional identity fixed.

  The [pilot painter](tools/city/street_review/bonham.py) bakes one appearance per section. The [generic shader](assets/shaders/pbr_building.gdshader) has a shared opening signal but fixed shutters. Connect both paths to the [game clock](scripts/render_modes.gd). Coordinate shutters, visible stock, pavement boxes and interior lights. Allow signs to stay lit independently where appropriate.

  Review matched views at 08:00, 13:00, 18:00 and 21:30. Test midnight, time skips and reloads. Verify that neighbours can differ, no stock floats in front of closed units, and collision, memory and frame time remain within budget.
