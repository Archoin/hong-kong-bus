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
| `test.mjs` | Builds every outline with many settings and looks for faults |

## Rules that keep a building whole

1. The outline is tidied first: small steps go, and neighbours keep a shared edge.
2. A wall is cut into flats and floors. Every opening belongs to one cell, so none can cross a corner or a floor.
3. Every part that stands out asks for its space first. If a wall, a neighbour or another part is there, it is not made.
4. An opening is only made where there is room in front of it. A balcony that has no room becomes a window; a window that has no room becomes wall.
5. An inset that would fold the outline is made smaller until it fits.
6. Shops, names, signs and awnings are marked places, never designs (design phase).
7. A tower that stands on another building's podium starts on that roof and has no shops. Heights count from the pavement in front.
8. Surfaces are clean: no stains or grime ([art style guide](../../../docs/ART_STYLE_GUIDE.md), section 3).

Accuracy that is given up on purpose: small steps of the outline, slopes, survey lumps, and the exact place of each air conditioner or rack.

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

Not certain: sizes are read by eye, about 10 cm either way; material sizes follow [WALL_MATERIALS.md](../../../docs/WALL_MATERIALS.md).
Departures: stronger, cleaner colours than the photos; flowers in the racks (asked for by the owner on 2026-12-28); which style a building gets when only the
map is known (picked by height and size).
Lit windows at night are a preview only. Street lamps, signs and neon are not designed here.
