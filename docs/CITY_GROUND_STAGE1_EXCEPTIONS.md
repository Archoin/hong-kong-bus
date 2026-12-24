# Stage 1 exceptions

Known gaps in the stage 1 ground, each with a reason and the task that owns it. A tile listed here may fail the named check; any other failure is a bug. Spec: [CITY_GROUND_STAGE1.md](CITY_GROUND_STAGE1.md). State as of the full rebuild after T5a (2026-12-21).

## Survey

| Tile | Result | Reason | Owner |
|---|---|---|---|
| block_-8_5 | carriageway p95 0.259 m (limit 0.25) | Two neighbouring patches about 4 m across, near x -735, z 566-571, where the smoothed carriageway is 0.22 m above and 0.20 m below the survey. The survey has a short bump and dip that the smoothed road bridges; roads have no 0.4 m steps, so the smoothed road is the more plausible surface. Check with Street View (owner agreed 2026-12-21; first look in the stage 1 comparison report). | stage 3 |
| block_0_11 | ground p95 0.110 m | The tile is almost all outside the survey: only 1 % of it can be judged, along the cliff at the edge of the data. Appeared when the survey was moved onto the pavement grid (2026-12-22). | T8 |
| block_0_12 | ground p95 0.288 m | Steep hillside at the edge of the survey; only 1.2 % of the tile is flat enough to judge. Added with the 91 land tiles (2026-12-23). | T8 |
| block_0_3 | footway p95 0.277 m (limit 0.25) | Six pavement stairs cover about a fifth of the pavement the check looks at. Flat steps and landings differ from the survey, which blurs steps into a slope. Pavement outside the stairs is at 0.11 m, well inside the limit. Largest differences: Chung Wo Lane (`block_-1_3` S02) and `block_0_3` S03, up to about 0.6 m where a landing falls elsewhere than in the survey. | none, accepted by reason |

## Tram: tramway stretches left as ground

The builder fills the tramway that the HyD polygons leave out (T5c: 24,817 m², corridor 4.5 m each side of the tram line). It leaves four stretches unfilled, because only footway polygons border them. The `tram` check fails there.

| Tile | Stretch (x, z) | Gap | Next step |
|---|---|---|---|
| block_-19_-2 | (-1839, -162) to (-1815, -157), 24 m | 7.1 m wide, no carriageway beside it | Possibly the Whitty Street depot; check Street View in stage 3 |
| block_-3_-3 | (-214, -231) to (-207, -229), 8 m | 6.0 m wide, 23 % carriageway | Stage 3 |
| block_-2_-3 | (-168, -219) to (-153, -215), 16 m | 5.9 m wide, no carriageway | Stage 3 |
| block_8_5 | (848, 574) to (854, 580), 8 m | 5.6 m wide, no carriageway | Stage 3 |

## Data: road lines without a level-0 carriageway

58 tiles fail the `data` check (63 before T5b counted interchange and car park carriageways as road): less than 95 % of their `district.json` road length lies within 4 m of a level-0 CSDI carriageway. T1 (2026-12-21) grouped the stray road points by likely cause, from CSDI levels and distances only, not from photos:

- near a flyover or tunnel carriageway (CSDI level other than 0), such as Garden Road and the Connaught Road West, Rumsey Street and Fenwick Pier Street flyovers: the road line is not at ground level;
- near level-0 footway, lane or island only, such as Expo Drive East: the road line runs along a pedestrian area;
- 4-30 m from the nearest level-0 carriageway, such as Ka Wai Man Road: an alignment mismatch between the two datasets;
- more than 30 m from any carriageway, such as Man Cheung Street: roads CSDI does not map (private or reclamation roads).

These do not block the ground build: the ground follows CSDI. They matter for T7 (driving heights). The bus drives on the OpenStreetMap road graph in `district.json` (its topology, names and lanes), with heights today from the old 2 m terrain grid. T7 rebuilds those heights from the stage 1 ground. Where the road line has no level-0 carriageway under it, the height comes from elsewhere: CSDI also maps 86 elevated carriageway polygons (levels 1 and 2) and 25 tunnel polygons (level -1), which stage 1 does not build yet, and OSM's flyover and underpass ways carry their own heights. T7 must resolve each tile on a route.

| Tile | Fraction of road length near a carriageway |
|---|---|
| block_-27_5 | 0.00 |
| block_13_10 | 0.00 |
| block_23_1 | 0.00 |
| block_6_0 | 0.00 |
| block_7_0 | 0.07 |
| block_9_7 | 0.33 |
| block_-13_1 | 0.34 |
| block_-13_-5 | 0.34 |
| block_15_3 | 0.36 |
| block_14_3 | 0.36 |
| block_14_11 | 0.47 |
| block_10_7 | 0.54 |
| block_-20_4 | 0.56 |
| block_8_10 | 0.57 |
| block_7_1 | 0.57 |
| block_13_7 | 0.66 |
| block_2_8 | 0.67 |
| block_6_-2 | 0.68 |
| block_10_11 | 0.71 |
| block_21_4 | 0.73 |
| block_-10_-4 | 0.76 |
| block_-6_-4 | 0.76 |
| block_13_11 | 0.77 |
| block_-7_-2 | 0.78 |
| block_5_10 | 0.80 |
| block_20_3 | 0.80 |
| block_2_11 | 0.82 |
| block_19_10 | 0.83 |
| block_14_12 | 0.84 |
| block_15_7 | 0.84 |
| block_12_6 | 0.85 |
| block_-12_-5 | 0.85 |
| block_17_10 | 0.86 |
| block_9_2 | 0.86 |
| block_11_11 | 0.86 |
| block_14_10 | 0.86 |
| block_18_10 | 0.86 |
| block_-15_-3 | 0.88 |
| block_8_2 | 0.88 |
| block_22_4 | 0.88 |
| block_9_10 | 0.88 |
| block_5_0 | 0.88 |
| block_16_11 | 0.88 |
| block_2_5 | 0.88 |
| block_6_-1 | 0.89 |
| block_20_4 | 0.89 |
| block_-5_-4 | 0.90 |
| block_9_3 | 0.90 |
| block_-9_-4 | 0.91 |
| block_-17_0 | 0.91 |
| block_23_4 | 0.91 |
| block_9_11 | 0.91 |
| block_16_10 | 0.92 |
| block_11_12 | 0.92 |
| block_10_6 | 0.92 |
| block_-3_1 | 0.92 |
| block_10_5 | 0.94 |
| block_23_2 | 0.94 |
| block_2_6 | 0.94 |
| block_15_8 | 0.94 |
| block_20_11 | 0.94 |
| block_8_3 | 0.94 |
| block_9_6 | 0.95 |

## Tiles the survey covers only partly

59 tiles lie partly outside the LandsD sheets (the sea, and the edges of the map). Where the survey has no data the ground is a 1 m grid on the nearest surveyed height, facts class is 255, and the survey and coverage checks skip those nodes. T4 decides what belongs there (sea level, the backdrop terrain, or nothing).

TODO (owner, 2026-12-21): check Street View at each partly surveyed tile to identify what lies beyond the survey (sea, slope, private land, construction site) before choosing. In the review tours the fill shows as flat grey shelves (block_-1_7).

block_-10_-5, block_-12_-5, block_-13_-5, block_-14_-5, block_-16_-5, block_-1_7, block_-21_7, block_-22_-1, block_-22_0, block_-22_1, block_-23_1, block_-23_7, block_-24_1, block_-24_7, block_-25_1, block_-25_7, block_-2_7, block_-30_4, block_-3_-5, block_-4_-5, block_-5_-5, block_-6_-5, block_-8_-5, block_-9_-5, block_0_-5, block_0_10, block_0_11, block_0_7, block_0_9, block_10_13, block_12_13, block_13_13, block_14_13, block_15_13, block_16_13, block_19_13, block_1_13, block_20_13, block_21_1, block_21_13, block_22_1, block_22_13, block_23_1, block_23_10, block_23_11, block_23_12, block_23_13, block_23_2, block_23_3, block_23_4, block_23_5, block_23_6, block_23_7, block_23_8, block_23_9, block_2_13, block_4_13, block_6_13, block_9_13
