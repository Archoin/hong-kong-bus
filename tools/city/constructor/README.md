# Building constructor

Builds an ordinary Hong Kong building from its map outline and a short list of settings. No survey triangles, no photo textures. The page made by
`make_page.py` lets a person change the settings and compare the result with the photo of the real building.

| File | Holds |
|---|---|
| `builder.js` | The rules. Runs in the browser and in node. `SCHEMA` lists every setting with its limits |
| `page.html` | The page: map, 3D view, control panel |
| `make_page.py` | Fills in the page with outlines, ground and photo sheets; writes `captures/constructor/index.html` (git-ignored: it holds real shop names in photos) |
| `tuned.json` | Settings tuned by hand against the photos |
| `site.js` | Finds neighbours, ground and streets round an outline |
| `streets.py` | Brings in the game's own streets and road markings (`assets/city/ground/`). Nothing is modelled here |
| `layout.py` | Reads each plot from the survey: its real base, its share of the ground, its free-standing columns |
| `to_game.py`, `export.mjs` | Puts whole blocks in the game: the levels Near, Mid and Far, and the collision (`assets/city/near/`) |
| `steps.json` | How far each building in the game stands back from its neighbours, so that blocks made later fit. Written by `to_game.py` |
| `settle_ground.py` | Rule 18 for the game's own ground files |
| `check_game.py` | Looks for faults in the finished game files: shops covered by land, walls off the ground, missing collision |
| `test.mjs` | Builds six blocks, flat and steep, with many settings and looks for faults. Run `make_page.py --test` first |

`make_page.py --block block_-1_3` makes a page for one other block. A page holds a copy of the rules, so make it again after a change to `builder.js`.

## Putting blocks in the game

```
.venv-city/bin/python tools/city/constructor/to_game.py block_1_3 block_-1_3          # any number of blocks; blocks that touch are made together
.venv-city/bin/python tools/city/constructor/settle_ground.py block_1_3 block_-1_3    # again after build_ground.py --force or surface_map.py
godot --headless --path . --import
godot --headless --path . --script tools/city/write_collision.gd -- block_1_3 block_-1_3
.venv-city/bin/python tools/city/constructor/check_game.py block_1_3 block_-1_3 --list
```

Where a block has more than 250,000 triangles, the windows above some height are plain; `to_game.py` prints that height. In `check_game.py`, `covered` and `hanging` are faults;
`open` also counts floors that hang over, so look at those places. A block that holds a landmark is refused for now, because its model cannot be carried over yet.
In the game since 2026-12-30: -9_-3, -8_-3, -8_-2, -6_-3, -6_-2, -5_-3, -5_-2, -5_-1, -1_3, 1_3. Blocks -7_-2 and -7_-3 wait: their finished shops were fitted to the old walls.

## Rules that keep a building whole

1. The outline is tidied first: small steps go, and neighbours keep a shared edge.
2. A wall is cut into flats and floors. Every opening belongs to one cell, so none can cross a corner or a floor.
3. Every part that stands out asks for its space first. If a wall, a neighbour or another part is there, it is not made.
4. An opening is only made where there is room in front of it. A balcony that has no room becomes a window; a window that has no room becomes wall.
5. An inset that would fold the outline is made smaller until it fits.
6. Shops, names, signs and awnings are marked places, never designs (design phase).
7. A tower that stands on another building's podium starts on that roof and has no shops. Heights count from the pavement in front.
8. Two outlines never claim the same space, also across a block border: the larger building keeps it. A tower on its own podium is left alone.
9. No wall stands on a public pavement or road. Where the outline covers 0.7 m of pavement or more, the shop floor moves to 0.8 m behind the pavement and the
   flats hang over it. Below 0.7 m, or over a road, the whole front moves back. A front marked `keep` in `setbacks.json` stays.
   The setting "Where the outline covers a pavement" changes this for one building.
10. A column is built only where the survey model has one, never because a floor hangs over.
11. On a steep street the shops get narrower (down to 2.6 m), each with a level floor at most 1 m above the pavement at its low end. Where even that does not
    fit there is no shop.
    A shop also needs a pavement with a road at its door (at a small plot, a path is enough). Without one, or where a front longer than 13 m of a plot over 180 m2 drops more than
    2.5 m on a steep street with few small plots nearby, the street floor is a plain wall: level courses, a ledge, openings high up, one door.
    The setting "Street floor" changes this for one building.
12. Floors that a slope lays bare get windows, level with the floors above. No opening is made where the ground in front is higher.
13. Not looking broken comes before matching the survey (owner, 2026-12-30). No wall in open air stays blank: a blocked flat keeps the free part of its width, small
    windows go in the side walls, and spikes too thin for a room leave the outline. The upper floors hang over by 1.2 m at most and the shop floor keeps 80 % of their
    area; what is left of the way, the whole front moves back. Only columns in the survey may carry more. The test finds both faults (`blank`, `heavy`).
14. Surfaces are clean: no stains or grime ([art style guide](../../../docs/ART_STYLE_GUIDE.md), section 3).
15. Two buildings never have a wall or roof in the same place. Buildings that touch stand back 3 cm more each (`step` in `site.js`), so whole streets do not flicker. Where two small faces
    still meet, `test.mjs` reports them as `shared`, and the page lets the same building win every time.
16. "Whole street" on the page shows every building, those round the block too, and hides none. The camera stays out of buildings instead.
17. The streets are the game's: carriageways, pavements, kerbs, stairs, street walls, railings and markings, tile by tile, with the game's paving. The lake branch has the same files. The rules read
    heights and surfaces every half metre from the records made with those streets, so doors and walls meet the pavement that is drawn. Run `make_page.py` again after `build_ground.py`.
18. Under a building the survey only guesses the land, and that guess can come out through a wall. There the land runs smoothly between the places beside the building (`ground` in `make_page.py`).
    Behind a front on the pavement it stays level, so that no hill comes through the shops. Pavements, roads and stairs are never moved. No strip of planting narrower than 3 m is drawn beside a wall.

Accuracy that is given up on purpose: small steps of the outline, survey lumps, and the exact place of each air conditioner or rack.

## References

LD = Lands Department 3D Visualisation Map, photo sheets saved in `captures/parametric/refs_-7_-2/` (photo date not recorded). Commons photos are saved in
`captures/parametric/refs_commons/` and `refs_soho189/`, with author and licence in their `sources.json`.

| Style | Reference | Date | Supports |
|---|---|---|---|
| Strip tenement | Commons 07.jpg, 131 Queen's Road West | 2013-03 | Window strips over pink panels, pale floor lines, shop awnings |
| | Commons 01.jpg, Queen's Road West | 2018-08 | Left: crimson panels between grey ribs. Right: green panels |
| Paired tenement | Commons 01.jpg centre and 00.jpg, Queen's Road West | 2018-08 | Pink-brown wall, three-pane windows in pairs, units under and beside windows, pipe between |
| Box-front tenement | Commons 00.jpg right, 01.jpg grey house | 2018-08 | Upper floors stand out over the shops |
| Corner house | s3.jpg, Queen's Road West at Wilmer Street | 2022-04 | White wall, cut-off corner, teal hood over each window, canopy over the shops |
| Rounded corner | [Zolima CityMag, corner buildings](https://zolimacitymag.com/hong-kong-modern-heritage-part-x-corner-buildings/); [Corner house](https://en.wikipedia.org/wiki/Corner_house) (search summaries, read 2026-12-29) | - | Rounded corners on 1950s-60s corner houses. No photo inspected |
| Composite block | LD B330571653001063C0; Commons 01.jpg background | - | Brown wall, red-brown hoods on every floor, 17 storeys |
| Estate slab | Commons 05.jpg, Des Voeux Road West, left | 2026-08 | Long white block, blue-grey band under every row of windows, on a shop podium |
| Bay-window tower | LD B330341649301063C0 | - | Green glass, cream tiled piers, small bathroom windows in columns, tall lift house |
| Balcony tower | LD B329921648201063C0; s1.jpg (Soho 189) | 2014-04 | White piers, beige panels, dark glass, balconies, planted podium |
| Dark tower | s7.jpg, 6 Wilmer Street | 2020-03 | Black metal ribs, dark glass strips, staggered hoods |
| Glass podium | s6.jpg, 189 Queen's Road West | 2020-05 | Shop glass, louvre band, blue glass, ribs, planting |
| Windows, racks, washing, sheet shelters | Commons 09.jpg, 00.jpg, 06.jpg | 2013-2021 | Window units, open sashes, washing on poles, corrugated shelters, bracketed condensers |
| Flats over the pavement, windows over the shop names | Commons 08.jpg, Queen's Road West at Eastern Street | 2018-08-14 | Right building: upper floors stand out, glazed band under them, shop names below |
| Shops on a slope | [62 Peel Street](https://commons.wikimedia.org/wiki/File:HK_Central_%E4%B8%AD%E7%92%B0_%E5%8D%91%E5%88%A9%E8%A1%97_62_Peel_Street_%E7%99%BC%E5%88%A9%E6%A8%93_clothing_shop_Nov-2010.jpg) | 2010-11 | Level shop floor over a sloping pavement, low wall at the low end, street door with steps |
| | [2 Peel Street](https://commons.wikimedia.org/wiki/File:HK_%E4%B8%AD%E7%92%B0_Central_%E5%8D%91%E5%88%A9%E8%A1%97_Peel_Street_shop_June_2020_SS2_04.jpg) | 2020-06-27 | The address plate says LG: a lower ground floor opens on the sloping street |
| Plain walls on a lane | Commons 06.jpg, Second Street at Ui On Lane | 2021-01-21 | Painted wall, door, small windows |
| Plain walls on a steep street | Saved Street View photos b13_b33613 and b13_b33623, block_-1_3 (not in this repository; for checking only) | 2024-02 | Stone and concrete walls, louvres and small windows high up, a doorway, a level ledge. No shops |
| Plain walls along stairs | Saved Street View photos b13_b33639 and b13_b33643, block_-1_3 | 2025-12 | Tiled walls and louvres beside steps and planting. No shops |
| Shops on a steep street | Saved Street View photos, Peel Street and Graham Street, block_1_3 | 2024-02 | A shop at nearly every small plot, each with its own level, steps at the doors |
| Whole blocks | LD photo models of every building of block_-7_-2, block_-1_3 and block_1_3 | - | Which walls have windows, sizes of bases and towers |
| Stair street | [Ladder Street](https://commons.wikimedia.org/wiki/File:Ladder_Street_part_4_in_September_2021.jpg) | 2021-09 | Buildings face the stairs with walls, gates and railings. No shop seen there |
| Streets, pavements, stairs, markings | The sources of the game's ground: Highways Department pavement polygons and Lands Department survey ([stage 1](../../../docs/CITY_GROUND_STAGE1.md)), paving ([materials](../../../docs/GROUND_MATERIALS.md)), Transport Department markings ([markings](../../../docs/ROAD_MARKINGS.md)) | see there | Everything on the ground |

Not certain: sizes are read by eye, about 10 cm either way; material sizes follow [WALL_MATERIALS.md](../../../docs/WALL_MATERIALS.md).
Not certain either: the limits in rule 11 (13 m, 180 m2, 2.5 m) are chosen from two streets, one with walls and one with shops. The steps at the shop doors are not built.
Departures: about one plot in eight loses more than 30 % of its area to rules 9 and 13; some walls that are blank in reality get small windows; stronger, cleaner colours than the photos; flowers in the racks (asked for by the owner on 2026-12-28); which style a building gets when only the
map is known (picked by height and size).
Lit windows at night are a preview only. Street lamps, signs and neon are not designed here.
