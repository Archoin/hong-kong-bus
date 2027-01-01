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
| `shops.py` | Rule 22: fills the marked places for shops with shops. Called by `to_game.py`; writes `assets/city/shops/` and `tools/source/city/shops/` |
| `hang.js`, `hang.py` | Rule 24: hangs neon signs and lightboxes over the street, and draws them for the game. Called by `to_game.py` |
| `sign_density.json` | Rule 24: signs on 10 m of shop front, by street, with the photos behind each number. Written by `tools/city/neon/street_density.py`; `other` is a guess for the other streets |
| `sign_stock.json` | Rule 24: the 147 drawn signs that can hang there. Written by `hang.py` from `tools/city/neon/` |
| [`../doors/doors.py`](../doors/doors.py) | Rule 25: makes the street doors, their names, house numbers and flat pictures. Called by `to_game.py`; writes `assets/city/shops/<block>_door*.png` and `tools/source/city/doors/` |
| `steps.json` | How far each building in the game stands back from its neighbours, so that blocks made later fit. Written by `to_game.py` |
| `landings.py` | Rule 21 for the game's own ground files |
| `aprons.py` | Rule 20 for the game's own ground files |
| `settle_ground.py` | Rule 18 for the game's own ground files |
| `check_game.py` | Looks for faults in the finished game files: shops covered by land, walls off the ground, missing collision, signs that touch something |
| `test.mjs` | Builds six blocks, flat and steep, with many settings and looks for faults. Run `make_page.py --test` first |

`make_page.py --block block_-1_3` makes a page for one other block. A page holds a copy of the rules, so make it again after a change to `builder.js`.

## Putting blocks in the game

```
.venv-city/bin/python tools/city/constructor/landings.py block_1_3 block_-1_3         # first; again after build_ground.py --force
.venv-city/bin/python tools/city/constructor/aprons.py block_1_3 block_-1_3           # second. Two runs at once must not share a ground tile
.venv-city/bin/python tools/city/constructor/to_game.py block_1_3 block_-1_3          # any number of blocks; blocks that touch are made together
.venv-city/bin/python tools/city/constructor/settle_ground.py block_1_3 block_-1_3    # again after build_ground.py --force or surface_map.py
godot --headless --path . --import
godot --headless --path . --script tools/city/write_collision.gd -- block_1_3 block_-1_3
.venv-city/bin/python tools/city/constructor/check_game.py block_1_3 block_-1_3 --list
```

Where a block has more than 250,000 triangles, the windows above some height are plain; `to_game.py` prints that height. In `check_game.py`, `covered` and `hanging` are faults;
`open` also counts floors that hang over, so look at those places. A block that holds a landmark is refused for now, because its model cannot be carried over yet.
Shops (rule 22) are in 1_3, 21_8 and -5_-2, signs over the street (rule 24) and street doors (rule 25) in 1_3 and 21_8; the other blocks keep their marks until `to_game.py` runs on them again.
In the game since 2026-12-30: -9_-3, -8_-3, -8_-2, -6_-3, -6_-2, -5_-3, -5_-2, -5_-1, -1_3, 1_3. Since 2026-12-31 also 21_8, as the test block for signs, without `landings.py`, `aprons.py` and `settle_ground.py`: its ground is flat and `check_game.py` finds nothing there. Blocks -7_-2 and -7_-3 wait: their finished shops were fitted to the old walls.

## Rules that keep a building whole

1. The outline is tidied first: small steps go, and neighbours keep a shared edge.
2. A wall is cut into flats and floors. Every opening belongs to one cell, so none can cross a corner or a floor.
3. Every part that stands out asks for its space first. If a wall, a neighbour or another part is there, it is not made.
4. An opening is only made where there is room in front of it. A balcony that has no room becomes a window; a window that has no room becomes wall.
5. An inset that would fold the outline is made smaller until it fits.
6. The builder only marks the places of shops, names, awnings, street windows and doors. `shops.py` fills the first four in the game (rule 22) and `doors.py` the doors (rule 25). `hang.js` hangs the signs over the street (rule 24).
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

19. On a stepped pavement the pavement comes first (owner, 2026-12-30). The rules read the flights as the game draws them (`flights` in `streets.py`) and cut the front at the step edges. A shop or
    door is placed only if it fits: from 0.3 m before it to 0.3 m after it (`CLEAR`), and as far out as its awning reaches, there is no step (`fits`). So the opening, frame, name board and awning all
    lie inside the landing, and nothing is trimmed afterwards. Any step, however short, ends a landing, and so does a
    ledge across the pavement: 0.1 m between two pavements, or 0.3 m down to anything else (`ledges` in `streets.py`, read from the drawn tiles). The floor comes from the landing itself, and a long landing gets more, narrower shops until no
    floor drops more than 0.45 m along its front. The narrowest shop is 1.6 m; a shorter landing takes the stair door or a street window.
    Beside a flight there are only windows: the usual ones above, and at street height a "street window" (`street`), a marked place for comic windows. Its sill is 0.5 m above the highest step beside
    it, and a long flight gets several that climb with it. Plain walls (rule 11) stay plain. `test.mjs` reports anything of a shop or door within 0.25 m of a step as `steps`.
20. Pavements reach the walls (owner, 2026-12-30). The official pavement shapes stop short of many walls, and bumpy survey land showed in between. `aprons.py` paves every gap up to 1.5 m wide between a
    pavement and a wall in the game's own ground tiles: a landing goes on at its own level, a step in its own line and at its own height, and the land under it is cut away. The new paving ends
    before a bank or a drop of more than 0.6 m, does not join two pavements further apart than that, and leaves out slots under 1 m between two walls.
    Run it before `to_game.py` and `settle_ground.py`. Each tile lists the buildings that are done, so a second run changes nothing. The collision keeps the old heights in the gap.
    The paving also goes on 1.3 m under the building, because a shop floor can stand 0.8 m behind the pavement (rule 9) and a wall 0.27 m behind the outline (rule 15). The rules read the floor from the paving as it is
    drawn (`ground` in `make_page.py`), at 0.1, 0.35 and 0.6 m from the wall. `ledges` takes the land under a building from the same heights and not from the drawing, because `settle_ground.py` moves that land after the
    buildings are made: so building again gives the same shops.
21. Landings are level (owner, 2026-12-30). `landings.py` lays every landing between two flights level at the height of its upper end, and the flight below climbs the rest: the same steps a little higher, or more steps where one
    would be higher than 0.18 m. New steps take their room from the landing and leave at least 0.9 m. So a landing is never lower than before, and its edge beside a sloping road grows downhill. A piece of ordinary pavement of up to 8 m between
    two stairs in one line is a landing too; a longer one stays a slope. This covers the pavements with confirmed steps (`tools/source/city/stairs`). Lanes keep their surveyed levels, because there a dip can be real.
    The half landing below the first flight and above the last keeps its slope, so that it meets the ordinary pavement. Railings follow. The collision keeps the old heights: up to 0.6 m lower than what is drawn.
    Known fault, older than this rule: several of these pavements lie below the road beside them (`block_1_3 S01a-b` by 0.6 m), where the photos show them above it.
22. Shops are part of the building (owner, 2026-12-30). `to_game.py` hands every marked place to `shops.py`, which deals out the 24 designs of `tools/city/windows/`. Several fronts or street windows of one shop look
    into one shared room. `store_picks.json` there holds a person's own choices. Building a block again draws only what changed.
    A block that is built again keeps its shops: a place on the same wall that moved by less than half its width keeps its trade, picture and title. Only new and lost places are dealt out again.
    The block itself carries the front, frame, name board, awning edge and a flat picture of each window. Within 45 m of the camera `scripts/shop_rooms.gd` loads the deep room and fades it in, and beyond 65 m it
    drops it again. `check_game.py` counts places left without a shop as `empty`. To see every shop: `godot --path . --script tools/city/windows/block.gd -- <block> each`, and `fit` for shops with something in front.
    `hidden` takes pictures of those shops from the street. On `block_1_3` it finds 8 of 230 panes and boards; from the street only shop 9 on the map in `docs/SHOP_ROOMS.html` (4801063.2) looks wrong: the pavement
    stands above its foot. The land there always fell about 1.2 m towards the shop, but commit 2337c56a paved a level shelf 1.26 m above the foot, up to about 1.7 m from the wall (most likely `aprons.py`, rule 20). From 6.5 m away that
    hides the lowest 0.24 m of the glass; before, nothing was hidden.
23. One shop, one height (owner, 2026-12-31). `to_game.py` first asks `shops.choose()` which places make one shop, then builds the walls. The highest floor of a shop decides where its openings end, and a lower opening is taller.
    One name board runs over all openings of the shop, street windows included, and goes on round an outer corner with the edge mitred. An awning covers all fronts of a shop on one wall. Nothing is laid over an older board.
    Floors more than 1.1 m apart start a second level. Shops side by side on one wall whose heights differ by 0.3 m or less take the same height. A board may pass over a flight of steps if it hangs 2.35 m above it.
    A raised board may not cost the shop the windows above it: it goes down again, by 0.7 m at most, until every opening has as many rows of windows over it as with its own height. A front stays 2.3 m high or more, a street window 1.5 m. If that is not enough, the board stays up.
    An awning needs 2.55 m at every front on its wall, or there is none on that wall.
    `titles.py` draws the title: a picture for the day, one for the night if it shines, and a relief. `test.mjs` tries shops of one to three openings (`level`), `tools/city/windows/check.py` looks at the finished blocks.
24. Signs over the street (owner, 2026-12-31). `hang.js` runs after all buildings of the region stand, because signs of one house meet those of the next and of the other side.
    A sign is fixed only at the pier between two shops or at the end of a front, on arms that end in solid wall; never at a corner that a shop goes round, where it would cut the name board in two. Signs come in clumps, with ends that do not line up: small lightboxes low over the pavement, columns and boards higher up, more neon with height.
    5.8 m stay clear over a road and 2.8 m over a pavement. Every sign and arm asks for its space in all buildings round it and among all signs before.
    A sign is hung to be read (owner, 2026-12-31): seen from over the road, both ways, at 3, 5, 8 and 12 times its size, other signs up to 14 m in front may hide a fifth of its middle at most, and it may not hide more of theirs. Else it goes up or down, in or out, or to another pier. Edges may overlap, but not of signs that hang at one spot. This leaves room for about 5 signs on 10 m of Lockhart Road; a higher number changes nothing.
    The number of signs on 10 m of shop front comes from `sign_density.json`, a value for each street; "Hanging signs: own number" on the page sets one building apart. Signs are always hung in the same order up to 12 or until no place is left, and the density says how many stay, so a higher number only adds signs.
    `to_game.py <block> --signs 6` tries one density for all streets. The drawings are those of `tools/city/neon/`; a block's signs lie on two sheets, `<block>_hang.png` and `<block>_hang_glow.png`. No sign stands for a real one.
    `test.mjs` hangs signs on every building it tries. In `check_game.py`, `loose`, `through`, `low` and `hidden` are faults. Pictures: `godot --path . --script tools/city/windows/signs.gd -- <block> night close`.
    The page hangs one building at a time, so its signs differ from those in the game. It shows plain boxes in the colour of the sign.
25. Street doors (owner, 2026-12-31). The first door of a building is its main entrance, and its width follows the height: 1.05 m below 34 m, up to 1.75 m from there and up to 2.4 m from 62 m. If the wide one finds no room, narrower ones are tried.
    A podium counts the height of the tower on it. All other doors are 1.05 m. These limits are an estimate, not a survey. A house with a front of 4.2 to 5.5 m gets a stair door too.
    The pavement may drop 0.35 m along a door, or 0.5 m on a plain wall (rule 11) if the building would have no door otherwise. `test.mjs` and `check_game.py` report more than about 0.6 m as a fault (`slope` in the second).
    `doors.py` picks one of eight types by height and never the same type twice within 12 m. Names are made up; no two in the finished blocks sound alike, and a building keeps its name when it is built again. House numbers grow along the street, odd and even on opposite sides.
    Gate, lamp, letterboxes, stairs and lobby are real shapes up to about 45 m from the camera; beyond that the door is a flat picture. `python tools/city/doors/doors.py check` looks for faces that would flicker.
    References, with place, date and what each photo shows: `tools/city/doors/references.json` and [the review page](../../../docs/STREET_DOORS.html). Pictures: `godot --path . --script tools/city/doors/doors.gd -- <block> night close views`.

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
| Shops and steps | [Wa In Fong East](https://commons.wikimedia.org/wiki/File:Wa_In_Fong_East_in_June_2023.jpg), in block_-1_3 | 2023-06-01 | Openings at street height only on the level part; beside the flight a plain wall with windows higher up |
| | [Second Street at Sheung Fung Lane](https://commons.wikimedia.org/wiki/File:HK_Sai_Ying_Pun_Second_Street_shop_Moonbear_%E5%B8%B8%E8%B1%90%E9%87%8C_Sheung_Fung_Lane_temple_2010.jpg) | 2010-07-25 | The shop front stands on the level street, none beside the flight |
| | [Pottinger Street](https://commons.wikimedia.org/wiki/File:Pottinger_Street_2017.jpg) | 2017-05-28 | Shops on a stepped slope, each on its own level with a step or two at the door |
| Paving up to the wall | [Wa In Fong East](https://commons.wikimedia.org/wiki/File:Wa_In_Fong_East_in_June_2023.jpg) | 2023-06-01 | Steps and paving run right up to the left wall; a narrow drain at the right wall, left out here |
| | [Ladder Street](https://commons.wikimedia.org/wiki/File:Ladder_Street_part_4_in_September_2021.jpg) | 2021-09 | The steps fill the space between the side walls |
| Level landing in front of a shop on a slope, steps between landings, edge that grows downhill | [70 Peel Street](https://commons.wikimedia.org/wiki/File:HK_Central_中環_卑利街_70_Peel_Street_Brunch_Club_cafe_Nov-2010.jpg), [62 Peel Street](https://commons.wikimedia.org/wiki/File:HK_Central_中環_卑利街_62_Peel_Street_發利樓_clothing_shop_visitors_Nov-2010.jpg) | 2010-11 | The landing is level along the whole shop, the stone edge is low uphill and high downhill |
| | Street View of `block_1_3` S01a and S08, saved sheets of `stair_pavements.py photos` | 2024-02 | The same at the long row itself, with a concrete edge |
| One level top edge over a sloping pavement, base taller downhill | Peel Street at the corner, saved as `captures/facade_review/block_-1_1/street_refs/hk_ref_peel.jpg`; date and address not recorded | - | The canopy and the wall over the shop run level while the pavement climbs |
| Name band level round a corner | Pottinger Street, saved as `hk_ref_pottinger_slope.jpg` in the same folder; date not recorded | - | Red shop front: the band keeps its height round the corner, the steps climb below it |
| Both names on one line of a long band | Portland Street, Mong Kok, September 2006, saved as `docs/research/sign_layout/09.jpg` (source in `sources.json` there) | - | Kwun Kee Tailor: mark, English and Chinese name on one line, about three quarters of the band, level round the corner |
| Windows kept over a level board | Stanley Street at Cochrane Street, July 2022, saved as `docs/research/windows/herbs_b.jpg` | - | One board over two windows, a row of windows close above it |
| Number of signs over the street | Photos in `docs/research/sign_layout/street_photos.json`: Lockhart Road and Jaffe Road between O'Brien Road and Luard Road, Staunton Street, Peel Street. Looked at on Commons, not saved | 2008-04 to 2011-01 | 12 signs in each view of Lockhart Road, 7 on the south side of Jaffe Road, 4 along Staunton Street, 2 along Peel Street |
| Signs do not hide each other's middle | The signs marked in `street_photos.json` and `photo_boxes.json` (Lockhart and Jaffe Road, Portland Street, Nathan Road) | 2006-2011 | 161 signs, 66 pairs overlap in the picture, but in only 8 is more than a fifth of the middle hidden whichever of the two is in front |
| How signs hang | The same photos and those of `docs/SIGN_LAYOUT_AND_LIGHTBOXES.html` (Portland Street, Nathan Road) | 2006-2011 | Clumps, steel arms and stays, small boxes low, big boards above, ends that do not line up |
| Stair street | [Ladder Street](https://commons.wikimedia.org/wiki/File:Ladder_Street_part_4_in_September_2021.jpg) | 2021-09 | Buildings face the stairs with walls, gates and railings. No shop seen there |
| Streets, pavements, stairs, markings | The sources of the game's ground: Highways Department pavement polygons and Lands Department survey ([stage 1](../../../docs/CITY_GROUND_STAGE1.md)), paving ([materials](../../../docs/GROUND_MATERIALS.md)), Transport Department markings ([markings](../../../docs/ROAD_MARKINGS.md)) | see there | Everything on the ground |

Not certain: sizes are read by eye, about 10 cm either way; material sizes follow [WALL_MATERIALS.md](../../../docs/WALL_MATERIALS.md).
Not certain either: the limits in rule 11 (13 m, 180 m2, 2.5 m) are chosen from two streets, one with walls and one with shops. The steps at the shop doors are not built.
Departures: about one plot in eight loses more than 30 % of its area to rules 9 and 13; some walls that are blank in reality get small windows; stronger, cleaner colours than the photos; flowers in the racks (asked for by the owner on 2026-12-28); which style a building gets when only the
map is known (picked by height and size).
The street window beside the steps is our own idea (owner, 2026-12-30), not seen in the photos. Where each flight and landing lies is a rule of the street builder, not a measurement.
Not certain for the signs: the two photos of Lockhart Road, three years apart, give 1.5 and 4.7 signs on 10 m, 2.6 between them, which is rough. The game keeps the 3.1 (Jaffe Road 1.1, now read as 0.8) of the first build, which the owner liked: before signs were kept from hiding each other, more were needed to fill the same picture (`kept` in `sign_density.json`). How much of a sign may be hidden is our own number. Which side street has how many is a guess (0.4) where no photo was found. Which sign hangs where is our own idea.
Lit windows at night are a preview only. Street lamps are not designed here.
