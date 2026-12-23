# Central and Sheung Wan in Free Roam

## Review locally

The earlier Central and Sheung Wan snapshot is `captures/pv_island/Central_Sheung_Wan.blend`. For the new street geometry, open `captures/street_build/street_review.blend` or check the full master below. In the earlier snapshot, the camera faces Central from the harbour. The other cameras in collection 05 frame the pier concourse, the steel diagonals, the porthole tower and Des Voeux Road. The 173-block assembly contains 2,254 surveyed buildings. Collection 01 contains the detailed blocks, collection 04 shows neighbouring survey geometry in grey, and the surface collection uses Godot’s road and terrain triangles. Materials and lighting in the review differ from Godot’s runtime shaders. Water is a plane at the district datum. Objects at the outer edge of the review area are cropped.

For the in-game look open the project in Godot, choose Free Roam and enable PBR. The new artwork lives in the shared survey GLBs, so their geometry also loads in other modes. Only PBR activates the additional streetscape, night lighting and generic facade treatment. The supporting road traffic is choreographed for the PV only. The standalone app in `builds/` has not been repackaged.

The full nine-shot master is `captures/pv_streets/neon_bus_hk_pv_master_1080p60.mp4`. It shows the earlier PV, before the old buildings were removed. The current script is [PV_SCRIPT.md](PV_SCRIPT.md), and `tools/pv/storyboard.json` now follows it; the nine-shot file is in git at `511f18ea`. The director holds the lamp pool at the route midpoint for each shot and uses reflection probes in wet takes to avoid unstable screen-space reflections. Look for the pier stop at 00:14, the tram corridor at 00:23, the Hollywood Road shops at 00:33, Man Mo Temple at 00:39, the Central skyline at 00:41 and the neon street at 00:54.

The review movie, shot metadata, clearance report, reference sheets and Blender work files live in ignored `captures/` directories. The rebuild inputs, imported game assets, lighting bakes and generation scripts live in the project.

## Hollywood Road and street details

The camera follows the minibus uphill and turns towards the temple forecourt as the road bends. The route starts 168 m along the original path. The recording in `captures/pv_streets/Hollywood_Road.mp4` is a separate daylight, night and overhead inspection. The earlier trailer remains in `captures/pv_restored/`.

The hillside facades use 28 Lands Department building IDs in `block_-2_1`. The projected frontage axes follow the survey outlines. Individual street-level flags let the renderer place shop frames above the lowest lot on the slope. Eight inset lower fronts fill gaps under the overhanging shops in PBR. The 12 bilingual signs in the `hollywood_displays` list in `hk_brands.json` share a texture sheet with the framed prints, ceramics, tea and incense displays. Construction placement checks nearby block footprints before treating a lot as vacant.

The Man Mo Temple model follows the entrance axis of OpenStreetMap way 1300658311. The two roofs, timber screens, ceramic grilles and entrance are an interpretation of the main hall. The model omits the neighbouring halls where the mapped parcels intersect the game road. The new scenery has no gameplay colliders. The [Hollywood Road photo guide](https://www.aarrtt.hk/hollywood-road-city-art-guide) informed the colour and roof treatment. No photographs are included in the game.

`tools/city/corridor_streets.py` fits kerbs, drainage grates, street furniture and plates along the three corridors. The two illuminated pedestrian canopies follow the Des Voeux Road hoarding in the adjoining block. The new pier details follow the existing concourse structure. Furniture spacing and sign positions are estimates.

## Western Market close-up

Open `captures/western_market/Western_Market.blend` for the smaller review scene. Collection 05 has cameras on Des Voeux Road Central, Morrison Street and above the tram turn. The scene includes the market, station ventilation pavilion and surrounding blocks. The three updated building exports are `block_-2_-2`, `block_-1_-2` and `block_-1_-1`. Neighbouring clay buildings provide scale. The short Western Market study uses inspection cameras. Its `review_only` flag exports `district_review_master_1080p60.mp4` separately from the full trailer.

The market uses LandsD building `B335321647401063C0`. The street-facing name is the existing fictional 西港市集 / West Harbour Market. Both the 48-pixel-per-metre atlas and the Blender trim use the same 72 openings from `tools/city/facades/market_bays.py`. Positions and reveals were estimated from the local survey mesh and reference elevations in its rotated axes. Edit the bay schedule before changing window placement. The storefront lettering comes from the project's fictional shop list. No reference photographs ship with the facade.

The road layout and gameplay colliders stay unchanged. The five marked footways follow OpenStreetMap ways 1309053353, 1309053359, 1454136476, 1454136480 and 749599972. The street layout script fits the crossing paint to the road union and tests furniture against surveyed walls, road edges and stop footprints. Paint dimensions, railings, plate sites, lanterns, window displays and tram supports are art direction. The pedestrian signals are static scenery. PBR substitutes continuous contact lines on the two tight bends, keeping Classic's original wire mesh. If the tram route changes, check the joins and update the region in both `market_streets.py` and `render_modes.gd`.

## Geometry and coverage

The district contains 21 detailed blocks out of 513. The table covers the 19 blocks added since the original Western Market pair. The 5.2 × 1.8 km district is one section of Hong Kong Island. The scale is one metre per world unit. Source X points east and source Z points south in Godot. Blender uses north-positive Y and up-positive Z.

| Area | Blocks | Buildings | Atlas pixels per metre |
| --- | --- | ---: | ---: |
| Hollywood Road | `-2_1` | 28 | 16, selected frontages 23 |
| Piers, waterfront and services | `3_-2`, `3_-3`, `4_-4`, `4_-3`, `5_-3`, `6_-3`, `6_-2`, `7_-3`, `8_-3` | 26 | 18 |
| Sheung Wan street frontages | `-1_-1`, `-2_-1` | 55 | 13, 14 respectively |
| Central waterfront towers and podiums | `5_0`, `6_2`, `7_2`, `7_3` | 13 | 15 |
| Tall towers | `8_0`, `10_7`, `9_6` | 4 | 9, 10, 13 respectively |

Prefix each identifier with `block_`. The tower elevations use the survey meshes and measured wall orientations. The central steel frame uses block-local corner positions and six vertical stations. The round-window facade uses a mid-height shaft section to avoid stretches from projecting entrance canopies. Its 46 rows and broad/narrow bay split approximate the [published total of 1,748 circular windows](https://www.jardines.com/newsroom/latest-news/other-business-updates/2023/jardine-matheson-and-hongkong-land-celebrate-50-years-jardine-house-hong-kongs-first). The pier models keep their surveyed water-level bases. Atlas dimensions are trimmed to multiples of 16 to avoid allocating large empty regions. glTF metallic and roughness maps use non-colour data.

The map follows the existing Lands Department survey and OpenStreetMap road graph. No new island-wide road network, vehicle physics or collision rebuild is included. Reference imagery guided the artwork. Projected windows, facade colours, shop placement, yellow box locations, extra curb paint, gantry positions, bridge heights and vegetation are approximations. The street kit has 37 shelters and three smaller placards at the 40 Free Roam stops, four gantries, 132 yellow boxes, 16 arrow markings, covered walks and rails. The map’s original ground details and cut-throughs can still differ from the city. The clearance tests check colliders, vehicles and selected sightlines. They cannot detect all visual clipping in non-colliding scenery.

Use the [brand substitution list](brand_alternatives.csv) for visible commercial names. Survey and map identifiers are retained for routing and correspondence. Original signs, facade maps and traffic models replace commercial imagery. Do a final trademark and attribution review before publishing the trailer. The data sources and credits are in [the project README](../README.md) and [asset licenses](ASSET_LICENSES.md).

## Reproduce

Run from the project root. The examples use the project's macOS paths. Use the city Python environment with `tools/city/requirements.txt`. Blender includes its own Python and NumPy. Source survey files must be present for block regeneration. Existing imported GLBs are sufficient for rendering and review.

```sh
PY=.venv-city/bin/python
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
GODOT=/Applications/Godot.app/Contents/MacOS/Godot

# Example for one edited facade block
block=block_-2_1
"$PY" tools/city/facades/build_facade_atlas.py "$block" --ppm 16
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/facades/apply_block_facades.py -- "$block"
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_blocks.py -- --block "$block"

# Street furniture and supporting vehicles
"$PY" tools/city/prepare_streets.py
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_streets.py
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_traffic.py
"$GODOT" --headless --path . --import

# Optional light bakes after edits, one GPU job at a time
for block in block_-2_1 block_-1_-2; do
  "$GODOT" --path . --script tools/city/facades/bake_block_gi.gd -- "$block"
done

# Street-level review with the Hollywood Road camera preset
mkdir -p captures/pv_streets
"$GODOT" --path . --script tools/city/facades/record_block_orbit.gd -- block_-2_1
ffmpeg -y -framerate 30 -i captures/render_experiment/block_-2_1/orbit_frames/frame_%04d.jpg \
  -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart captures/pv_streets/Hollywood_Road.mp4

# Combined Blender review
"$GODOT" --headless --path . --script tools/city/export_review_surfaces.gd
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_review.py

# Verification and rendering
"$PY" tests/test_pbr_city.py
"$PY" tests/test_corridor_streets.py
"$GODOT" --headless --path . --script tests/test_pbr_streets.gd
PATH="$PWD/.venv-city/bin:$PATH" bash tests/run_checks.sh
"$PY" tools/pv/render_pv.py --out-dir captures/pv_streets --validate
"$PY" tools/pv/render_pv.py --out-dir captures/pv_streets --stills
"$PY" tools/pv/render_pv.py --out-dir captures/pv_streets --master
```

Run block exports sequentially because each updates the same city index. The combined review is a snapshot, so regenerate it after changes. Use a separate output directory for 720p drafts. To recapture one master shot, append `--shot 03_western_market` to the master command. Once all master frame sets exist, use `--master --assemble-only` to refresh audio, credits and transitions. A changed camera or asset requires recapturing the affected shots.

The earlier nine shots use 4,650 captured frames, with transitions reducing the final running time to 72.2 seconds at 60 fps. Validation samples at 60 Hz including both endpoints. The eight driving shots use a bus sightline. The establishing shot checks a point on the harbour side of the tower. The traffic tuples specify a vehicle model, OSM corridor, start distance in metres, speed in metres per second and lateral offset in metres. Traffic is local to each shot.

### Regenerate the Western Market scene and film

Use the same environment variables as above. Keep the three atlas defaults below. The selected facades override those defaults with higher detail.

```sh
for block in block_-2_-2 block_-1_-2 block_-1_-1; do
  ppm=16
  if [ "$block" = block_-1_-1 ]; then ppm=13; fi
  "$PY" tools/city/facades/build_facade_atlas.py "$block" --ppm "$ppm"
  "$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_blocks.py -- --block "$block"
done
"$PY" tools/city/prepare_streets.py
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_streets.py
"$GODOT" --headless --path . --import
"$GODOT" --path . --script tools/city/facades/bake_block_gi.gd
"$GODOT" --headless --path . --script tools/city/export_review_surfaces.gd
"$BLENDER" --background --factory-startup --python-exit-code 1 --python tools/city/build_review.py -- --western-market
"$PY" tests/test_western_market.py
"$GODOT" --path . --script tests/test_pbr_streets.gd
"$PY" tools/pv/render_pv.py --storyboard tools/pv/western_market.json --out-dir captures/western_market/final --validate
"$PY" tools/pv/render_pv.py --storyboard tools/pv/western_market.json --out-dir captures/western_market/final --master
```

The GPU street test verifies the actual wire transforms. Headless Godot discards those transforms, so its test covers the selection bounds and mode switch. The district storyboard sets `title_cards` to false to leave the architecture visible. The full trailer retains its opening and closing titles.
