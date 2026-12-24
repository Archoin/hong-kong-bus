# Wall materials and window looks

How building walls get their material and their windows, and what each choice rests on. Started 2026-12-24 with one block, `block_-2_-2` around Western Market. The style rule is section 3 of the [art style guide](ART_STYLE_GUIDE.md): clean surfaces, tidy joints, no grime.

Everything is drawn by [shell_facade.gdshader](../assets/shaders/shell_facade.gdshader) from flat colours and joints in real metres. No photo or scan is used.

| File | Holds |
|---|---|
| [wall_materials.json](../assets/city/wall_materials.json) | The materials: pattern, unit size, joint, sheen. At most 31 besides `plain`. |
| [shell_looks.json](../assets/city/shell_looks.json) | The window looks: storey and bay, opening, bars, glass, panels, air conditioners. At most 47. |
| `tools/source/city/shells/<block>.json` | Which building, or which part of one, has which material, colour and look, with its evidence |

A building without `material` is `plain` and looks as it did before. All new looks share one draw surface, so a block may use as many as it needs.

## Rules for one building

`wall`, `material`, `style` (a look), `ground`, `ground_material`, `evidence`. For parts of a building add `axis_deg` and `zones`; see the note in `Zones` in [build_shells.py](../tools/city/build_shells.py). `cuts` divides walls at heights, `cuts_x` along the front. `exact` is for a finely modelled landmark: its crumpled survey walls are flattened within 2.5 cm. That also swallows real ledges less than 2.5 cm proud; put those back with `trims`.

A zone with `clip` cuts the walls along its box. A zone with `at` draws its pattern from that point, in the model's metres; `arch` adds a radius and a width. Arches, stripes and round louvres drawn this way cost no triangles beyond the cuts. `trims` are small raised parts the survey lacks: ledges, keystones, rain pipes.

**Colour.** The game's lighting makes colours 1.2 to 1.4 times as strong as the value typed in. Take the colour from a photo, compare it with something white in the same photo, then lower its saturation by about a quarter. Check the result against the photo in the game, not on paper.

## Materials

| Material | Drawn as | Size rests on |
|---|---|---|
| `small_tile`, `strip_tile` | 50 x 50 mm and 100 x 50 mm tiles, joints included | Look of the photos; nominal sizes, not measured |
| `stone_panel` | 900 x 600 mm slabs | Lander Grand Hotel front, photo 2020-03-15, by eye |
| `brick`, `painted_brick`, `striped_brick` | 225 x 75 mm courses; cream courses 392 mm high, one every 785 mm | British brick size with joint, assumed; stripes measured on the Lands Department model with photos |
| `fan_brick`, `arch_brick` | Brick with cream wedges round an arch; brick with a cream stone surround and keystone | East side and top windows of Western Market, measured on the same model, checked on photos of 2022-09-24 and 2022-10-15 |
| `round_louvre`, `lined_base` | Round louvre in a pale rim; pale base with a thin red line | Ventilation structure, same model, photos of 2023-05-13 |
| `skylight`, `corrugated` | Dark glass panes; corrugated sheet | Roof of Western Market, same model; pane and rib sizes by eye |
| `granite_ashlar` | 750 x 360 mm blocks | Western Market base, photo 2022-10-15, by eye |
| `render`, `concrete` | Plain, matt | |
| `metal_panel` | 1.5 x 1.6 m sheets, light sheen | Tower at the square, photo 2019-02-16, by eye |
| `louvre`, `fine_slats` | Slats 140 and 70 mm apart | Ventilation structure and market shutters, by eye |

## Windows: measured where a photo allows

The survey has no windows on ordinary buildings, but the Lands Department models with photos are to scale. `tools/city/elevation.py storey` lays all storeys of a side over each other; the storey height, the sill and the edges of the windows are read off that picture and entered as `measured` in the block's rules. Before 2026-12-24 a standard storey and bay were stretched to fit each wall. Sides measured twice agree within 3 cm on the sill (the office tower on Des Voeux Road Central) and within 0.3 m on the tower at the square. The photos have no date.

## "TODO" marks

Coloured panels stand where the photos show a shop front, shop name, sign, ad, door, garage, awning or building name that is not made yet: `marks` in the block's rules, `MARKS` in `tools/city/build_shells.py`, words in `assets/shaders/shell_todo.gdshader`. Start the game with `-- --no-todo-marks` to hide them.

## Glass walls

Drawn by [shell_glass.gdshader](../assets/shaders/shell_glass.gdshader) from [curtain_walls.json](../assets/city/curtain_walls.json); placed face by face with `curtain` in the block's rules (`Curtain` in `tools/city/build_shells.py`). Works on upright and sloping faces. Metal members such as diagonals are cut into the face, not raised.

| Look | Measured | Reference |
|---|---|---|
| `silver_grid` | Panes 1.333 x 1.3345 m, fitted over the full height of the south and east faces of the Bank of China Tower; bars about 0.17 m | Lands Department model with photos, sheet 11-SW-14A, date unknown |
| `silver_grid` colour and sheen | By eye: the glass mirrors the sky a little darker, bars and diagonals pale grey | Wikimedia Commons, "Bank of China Tower 05-11-2023" (2023-11-05) and "Hong Kong High Court and Hong Kong Bank of China Tower 15-04-2026" (2026-04-15) |
| `black_grille` | Windows 5.34 x 5.3 m, four by four panes, bars about 0.1 m: base of the same tower | Same model; also Wikimedia Commons "Bank of China Entrance 2" (2019-02-10). A second, much finer grille behind the bars is left out |

Invented: the skyline that the glass reflects, the slight tilt of each pane, and which rooms are lit.

## References for block_10_7 (landmark, 1 Garden Road)

| Source | Date | Author, licence | Supports |
|---|---|---|---|
| Lands Department 3D Visualisation Map, individualised model with photos, sheet 11-SW-14A | unknown | Lands Department, free use with credit | All sizes: faces, braces, posts, louvre bands, grilles, base |
| [Bank of China Tower 05-11-2023](https://commons.wikimedia.org/wiki/File:Bank_of_China_Tower_05-11-2023.jpg) | 2023-11-05 | LN9267, CC BY-SA 4.0 | Glass, braces |
| [Hong Kong High Court and Hong Kong Bank of China Tower 15-04-2026](https://commons.wikimedia.org/wiki/File:Hong_Kong_High_Court_and_Hong_Kong_Bank_of_China_Tower_15-04-2026.jpg) | 2026-04-15 | LN9267, CC BY-SA 4.0 | Colour of the braces and the grid, dark louvre bands |
| [HK tram 95 view Queensway Bank of China Tower November 2021 SS2 03](https://commons.wikimedia.org/wiki/File:HK_tram_95_view_Queensway_Bank_of_China_Tower_November_2021_SS2_03.jpg) | 2021-11-27 | Simiaxmhwua 00, CC BY-SA 4.0 | Base: pale panels, grilles, piers, granite |
| [Garden Road footbridge view July 2022 Px3 01](https://commons.wikimedia.org/wiki/File:HK_AM_%E4%B8%AD%E7%92%B0_Central_%E9%87%91%E9%90%98_Admiralty_%E5%8D%8A%E5%B1%B1%E5%8D%80_Mid-levels_%E8%8A%B1%E5%9C%92%E9%81%93_Garden_Road_footbridge_view_BOC_Bank_of_China_Tower_July_2022_Px3_01.jpg) | 2022-07-09 | Darifengm 092 Shtiah, CC BY-SA 4.0 | South and west base |
| [Bank of China Entrance 2](https://commons.wikimedia.org/wiki/File:Bank_of_China_Entrance_2.jpg) | 2019-02-10 | Cypp0847, CC BY-SA 4.0 | Entrance |
| [Central Hong Kong (53042872560)](https://commons.wikimedia.org/wiki/File:Central_Hong_Kong_(53042872560).jpg) | 2023-01-11 | Raita Futo, CC BY 2.0 | Lit edges at night, not built: light design phase |

Left out on purpose: the owner's name and emblem, raised in the survey at four places of the base (31,534 triangles); "TODO: building name" marks stand there. Simplified: the diamonds on the piers are squares, the sloping dark foot of the granite wall is stepped.

## References for block_-2_-2

All from Wikimedia Commons, looked at on 2026-12-24 and not stored in the project. Shapes are the Lands Department 3D Visualisation Map.

| Photo | Date | Credit | Shows |
|---|---|---|---|
| Connaught Road Central tram tour view, N13P 01 | 2025-08-27 | HDISMMSY POON YAU, CC0 | Market, north front: painted maroon, cream bands, pale mauve bars |
| On Tai Street, Western Market, Px3 02 | 2022-10-15 | SAMgum DTING Hoodiea, CC BY-SA 4.0 | Market, south front: brick, granite base, striped corner piers; ventilation structure |
| Morrison Street, Western Market n Hongway Garden, R13P | 2025-10-18 | WickerterEXPERTZ MMYPOOA, CC0 | Market, east side; Hongway Garden; car-park tower |
| Hongway Garden, N13P 01 and 03 | 2025-08-09 | Wandenging Biimou, CC0 | Buildings at Tung Loi Lane; restaurant podium |
| On Tai Street, Tung Loi Lane, New Market Street, IX2 03, 13 and 15 | 2019-02-16 | Grancdzoe LSORUMFAI, CC BY-SA 4.0 | Tower and podium at the square; car-park tower from the south; Tung Loi Lane |
| Wing Lok Street, Morrison Street, SS2 01 | 2021-05-17 | SSUAMWIR Rodt9MT, CC BY-SA 4.0 | The old row on Wing Lok Street |
| Connaught Road West facades, Px3 | 2022-11-06 | HORAMYW BIMZ, CC BY-SA 4.0 | Yardley Commercial Building, Lander Grand Hotel, Ka On Building |
| Des Voeux Road West buildings, SS2 03 and 12 | 2020-03-15 | Yaibote Hopait, CC BY-SA 4.0 | The same three, close up |
| On Tai Street, Western Market, Px3 01, 02 and 03 | 2023-05-13 | DaoUiDai HaKungMi 88, CC BY-SA 4.0 | Ventilation structure from three sides: round and cut-off louvres, tall windows, base |
| Morrison Street, Connaught Road Central morning, Px3 02, 04 and 07 | 2022-09-24 | BONGMINGITC 26928, CC BY-SA 4.0 | Market, east side: striped arches |
| Morrison Street, Shun Tak Centre, Px3 | 2023-01-02 | Mingshwuiu 223, CC BY-SA 4.0 | Striped arches, close |
| Des Voeux Road Central, Morrison Street, N13P | 2025-08-09 | Wandenging Biimou, CC0 | Market, south front, close |
| Morrison Street, Western Market n MTR, SS2 02 | 2021-12-04 | SAMFOULSDEE 22, CC BY-SA 4.0 | Ventilation structure and south front |

**Lands Department 3D Visualisation Map, individualised models** ([data.gov.hk](https://data.gov.hk/en-data/dataset/hk-landsd-openmap-3d-visualisation-map-individualised-models), free commercial use with credit, photo dates unknown): the same buildings with photos on the walls. Local copy in the git-ignored `tools/map_source/landsd/ref_textured/`, four-side pictures in the main checkout's `captures/facade_review/<block>/`. Look here first. About 5 to 8 cm per pixel; blurry on narrow streets; grey where there is no photo; sunny sides too yellow and shaded sides too blue. For looking only, never as a game texture.

## Uncertain

- **The old row on Wing Lok Street.** Three colours are confirmed by shop signs seen both in the photo of 2021-05-17 and on the Lands Department model: 3348016437 dark grey with a paler storey, 3347516438 blue-grey, 3345516435 buff. The dated photo wins where the undated model differs. 3345116438 is grey, seen only at a sharp angle.
- **Backs and light wells** have no photo. They take the building's own material and windows.
- **Windows** are measured to about 10 cm on 11 of the 18 buildings of the block, on the sides whose photo is clear. The other sides, and the four old houses on Wing Lok Street, whose photos are blurred, keep a standard window fitted to the wall: a guess.
- **"TODO" marks** are missing on the north sides of the Wing Lok Street houses, the west side of the office podium and the south side of the restaurant podium: their street photos are blurred or missing.
- **The mauve panels** of the frame-grid building could be tile or paint; drawn as paint.
- **West side of the market**: no clear street photo. Its windows and ledges follow the Lands Department model.

## Creative departures

- Dirt, stains and patched paint in the photos are left out, by the art style guide.
- Air conditioners sit at random windows, about as many as the photos show.
- Drawn flat, without a real box: air conditioners, louvres and window bars.
- Left out until their design phase: shop fronts, signs and names, the restaurant's gold sign band, canopies' lettering, lamps, plants.
- Missing on the market: open window shutters and the small terracotta ornaments between the storeys.
