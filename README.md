# Neon Bus: Hong Kong (香港小巴飞车)

**Small bus. Big hustle.** A playable Godot 4.6.1 Forward+ Hong Kong minibus simulator set across a surveyed 5.2 × 1.8 km stretch from Kennedy Town to Wan Chai, featuring a physically based PBR + Direction C Tilt-Shift look and real-time Hong Kong day/night cycle.

> **Mode Status:** **Free Roam (PBR + Tilt-Shift)** is the active primary experience. The legacy three-minute **Race Mode** (and Classic Toon default) is **deprecated** and retained temporarily for regression checks only.

See the [Central and Sheung Wan Blender review and PV guide](docs/FREE_ROAM_PV.md) for the new facades, street kit, camera checks and render commands.

## Play

Open **`builds/Hong Kong Bus.app`** for the standalone macOS review build. Or import `project.godot` in Godot 4.6.1 and press **F5** to run the main scene. No Blender installation or network connection is needed to play.

The first shift starts with the red-roof minibus and 19 seats. Drive forward into the Western Market bay, brake, and wait while passengers board. Deliver them to the numbered destinations on the map. **Money is earned when they get off.** The richest driver wins; gold/silver/bronze bonuses are HK$200/120/60. Completed fares plus the medal bonus go into your garage wallet.

| Control | Action |
| --- | --- |
| W / Up | Accelerate |
| S / Down | Brake, then reverse |
| A / D or Left / Right | Steer |
| Space | Strong brake; stop in a bay to board/alight automatically |
| 1–9 / comma / period | Pin stops 1–9 / cycle through all 12 stops |
| E | Toggle local/express boarding; the express destination stays separate from the navigation pin |
| F / G | Accept a displayed group booking; while booked, return navigation to its target |
| M / Tab | Expand or close the live map |
| Mouse | Select a map stop or use menus |
| H | Horn and unsolicited driver wisdom |
| C | Toggle normal/high chase camera |
| R | Recover to the nearest street; costs three seconds |
| Esc | Pause/resume; from garage, return to menu |
| Enter | Start/replay a shift or resume from pause |
| F8 | Toggle all audio |

The expanded map stays live and shows the remaining time. **Esc closes the map; press it again to pause.** Default camera is third-person chase. Keep left and brake before turns. The gold road arrows suggest a route to your chosen stop; you can drive any connected street.

On approach, click a destination group in the queue panel to run an express trip. Local service fills from mixed destinations; express takes only matching public riders. Alighting and your reserved dispatch party always take priority. Group bookings pay an extra bonus only when the whole group arrives before its deadline; ordinary fares survive a missed booking deadline. Commuter and comfort tips reward timely, clean trips. Neat docking adds a small per-delivered-rider tip. In the last seconds, focus on passengers already aboard.

### Free roam: tour Hong Kong

Choose **FREE ROAM • TOUR HONG KONG** on the title screen. There are no rivals, no clock and no goal: drive anywhere from **Kennedy Town to Wan Chai** (about 5.2 × 1.8 km, 108 km of streets, 5,738 surveyed buildings) with Kowloon, the harbour and the Peak as a backdrop. Forty tour stops sit on real Transport Department stops; pick up and drop off riders whenever you like, and the takings go into your garage wallet (saved every few seconds and when you leave).

Free roam starts in the **physically based look**: survey terrain with orthophoto woodland, procedural facades with lit windows, harbour water, and a sun and moon that follow the real Hong Kong sky. Race mode keeps the classic toon look by default; each mode remembers your choice.

| Control | Action |
| --- | --- |
| F2 (or the pause-menu LOOK button) | Toggle physically based / classic look |
| T / Shift+T | Time of day forward / back one hour |
| Y | Let time run (one game hour per real minute) |

## Included

- One 1,400 × 824 m Sheung Wan–western Central district at real 1:1 scale with **12 stops**, using actual OpenStreetMap street topology and building footprints. Its bounding area is about **20×** the original map. Hills, waterfront, Western Market, Man Mo Temple, PMQ/Central destinations, shopfronts, signs, AC units, scaffolding and tram wires give routes distinct landmarks.
- Original Blender-built cream/red minibus, custom three-band toon shader, opening side door, brake lights, moving wheels, chassis lean, collision and rescue.
- Clustered random passenger queues, persistent destinations, 19-seat default capacity, faster service, local/express boarding, timed group dispatch, comfort/commuter tips, and precise-stop rewards.
- Moving original double-deck trams on the actual Des Voeux corridor; they stop for the player, while rivals yield to trams.
- Three competing AI minibuses: Auntie Turbo, Uncle Siu and Dim Sum Dave. They use the **same queues and fare rules**, select routes based on demand, drive on the left and yield to buses ahead.
- Live ranking, money counter, onboard destination manifest, world stop markers, minimap and selectable route planning map.
- Three-minute clock, countdown, pause, medals, results, replay and persistent garage.
- Three upgrade lines (capacity, acceleration/top speed, boarding speed) and a purchasable/equippable Jade Express variant with 23 base seats and a quicker engine. Upgrades transfer between both buses.
- Original synthesized engine, horn, bells, boarding and fare sounds, plus an original instrumental loop.

Street alignment and footprint shapes come from geographic data, but roads are widened, horizontal distances compressed, and terrain smoothed for arcade driving. Architecture uses surveyed Lands Department building meshes; traffic directions are adapted for free routing. The 12 stops sit on real Transport Department bus and green-minibus stop points (`tools/map_source/td_stops/`), on the side of the road the real stop serves. The Jade Express shares the base body mesh with a different livery and specifications. This slice is local single-player with AI; it does not implement multiplayer, a campaign, scheduled traffic simulation, or a full vehicle collection.

## City build review

The city uses fifteen Lands Department survey sheets, with 5,738 buildings in 513 blocks. Twenty blocks have individual facade specifications. Building integrity has been restored; the driving and road-overlap acceptance gates remain unresolved. See [city rebuild priorities](docs/CITY_REBUILD_PRIORITIES.md), [geometry rebuild instructions](docs/CITY_GEOMETRY.md), and the [acceptance scorecard](docs/VALIDATION.md). Geometry review is separate from facade and lighting work; outstanding acceptance failures are recorded explicitly.

## Saves

Garage progress is stored by Godot at `user://garage.cfg`. On this Mac that is normally:

`~/Library/Application Support/Godot/app_userdata/Hong Kong Bus/garage.cfg`

Only completed races are banked. Abandoning a shift does not pay out. Tied earnings share the relevant medal; zero-fare races receive no medal bonus. Test runners use separate save files and remove them afterward.

## Project structure

- `scripts/race.gd`: passenger, capacity, fare, clock and ranking rules.
- `scripts/district.gd`: stop data and road-graph routing.
- `scripts/main.gd`: match flow, services, camera, garage and save state.
- `scripts/bus.gd`: arcade vehicle handling and bus presentation.
- `scripts/rival.gd`: demand-driven AI, left-side lanes and yielding.
- `scripts/stop_visual.gd`: queues and stop indicators.
- `scripts/person.gd`: one passenger, picked from the models in `assets/people` (made by `tools/city/people`, see the skill `hk-people`).
- `scripts/hud.gd`: responsive drawn UI and input hit regions.
- `scripts/route_guide.gd`, `scripts/ambient_trams.gd`: road guidance and moving tram scenery.
- `assets/map_data/district.json`: source-derived street/footprint/elevation dataset.
- `docs/CITY_REBUILD_PRIORITIES.md` (`docs/city_rebuild_priorities.csv`): general P1/P2/P3 city rebuild priority guideline.
- `docs/BRAND_ALTERNATIVES.md` (`docs/brand_alternatives.csv`): vetted trademark-to-fictional brand translation guideline for Hong Kong transit, shops, banks, dining, and malls.
- `docs/GAMEPLAY.md`: design hypotheses, experiments, rejected ideas and iteration reviews.
- `docs/MAP_DESIGN.md`, `docs/map/reference_atlas.html`: region selection, references and reconstruction limits.
- `scenes/district.tscn`: baked, editable city scene; static geometry is batched into MultiMeshes.
- `assets/models/minibus.glb`: ready-to-play model.
- `tools/source/minibus.blend`: original Blender source.
- `tools/build_bus.py`, `tools/build_city.gd`, `tools/build_audio.py`: reproducible asset generators.
- `tests/`: rules and end-to-end gameplay checks.
- `tools/playtest.gd`: physical-control automated race and viewport captures.
- `tools/capture_v2.gd`: current UI interaction and screen layout checks.

## Validation and rebuilding

```sh
./tests/run_checks.sh

# A complete rendered race using injected driving controls, not teleportation:
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/playtest.gd -- --policy=express --seed=20261113

# The same driving simulation, accelerated without rendering:
/Applications/Godot.app/Contents/MacOS/Godot --headless --fixed-fps 60 --path . --script tools/playtest.gd -- --policy=express --seed=20261113

# Screen captures and menu clicks:
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/capture_v2.gd

# Regenerate the city. IMPORTANT: keep rendering enabled; headless Godot
# cannot serialize the MultiMesh transform buffers used by this generator.
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/build_city.gd

# Regenerate the original bus and audio:
/Applications/Blender.app/Contents/MacOS/Blender --background --python tools/build_bus.py
python3 tools/build_audio.py

# Export the local macOS app (matching Godot 4.6.1 templates required):
/Applications/Godot.app/Contents/MacOS/Godot --headless --path . --export-release macOS 'builds/Hong Kong Bus.app'
```

Review captures are under `captures/`. Current physical-run reports are named `playtest_<policy>_<seed>_report.json`; archived v0.1 reports are not evidence for the expanded city. `captures/v2/08_results_fixture.png` uses artificial scores only for layout review. Physical driving uses injected digital controls without teleporting or granting fares; strategy simulations abstract travel time and cannot establish human fun. Captures, build products and Godot caches are excluded from source control.

The macOS build is locally ad-hoc signed for review, not notarized for public distribution. See [research and asset notes](docs/RESEARCH.md) and [validation notes](docs/VALIDATION.md).

## Geographic attribution

Map data and backdrop buildings © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Driveable terrain and aerial imagery: Lands Department survey (below). Backdrop hills: Copernicus DEM via [Open-Meteo Elevation API](https://open-meteo.com/en/docs/elevation-api). Original source data and the importer are retained under `tools/map_source/` and `tools/import_map.py`. Reference street photographs are linked in the atlas; they are not shipped as game textures.

Bus stop data: © Transport Department, HKSAR Government, via DATA.GOV.HK; source and terms in `tools/map_source/td_stops/SOURCE.md`.

3D building data: © Lands Department, HKSAR Government, via DATA.GOV.HK. Fifteen sheets from 11-SW-6D (Kennedy Town) to 11-SW-14B (Wan Chai) are retained in Git LFS, including their terrain meshes and orthophotos; source and terms are recorded in `tools/map_source/landsd/SOURCE.md` and `docs/ASSET_LICENSES.md`.
