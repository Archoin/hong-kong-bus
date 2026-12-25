---
name: hk-block-build
description: >-
  Build one 100 m city block of the Hong Kong map from start to finish: survey
  shells, wall colours and window styles from licensed photos, the shopfront
  census, shopfront and sign layers, checks, renders and the report. Written so
  a lower-cost subagent can do a whole block and a reviewer can judge it. Use
  when asked to build, rebuild or finish a block (block_X_Z), or to brief a
  subagent to do the next block.
---

# Build one city block

One run of this skill takes one block from bare ground to a block ready for review. The rules behind it are in [the per-block guideline](../../../docs/CITY_BLOCK_GUIDELINE.md); read its sections 2 to 5 once before starting. [AGENTS.md](../../../AGENTS.md) applies: references first, and evidence decides what belongs.

**The worker** (usually a Sonnet subagent) does steps 1 to 7. **The reviewer** briefs the worker, checks the pictures, fixes or sends back, and scores. **The owner** approves. Nobody approves their own block.

The stage 1 ground must exist for the block (`assets/city/ground/`). If it doesn't, stop: see [hk-city-rebuild](../hk-city-rebuild/SKILL.md).

## Hard rules

1. **Shapes and positions come from the survey and the stage 1 ground.** Never move, straighten or simplify a building to make it look better.
2. **Street View is for looking only.** Use it to check a result or answer a yes/no question ("is there still a building here?"). Never take a colour, size, position or texture from it. Its pictures stay in the ignored `tools/source/city/streetview_db/` and are never committed or sent anywhere. No Google Places.
3. **Colours, shop positions and signs come from licensed photos** (Mapillary, CC BY-SA: credit the user name). No usable photo means: leave it neutral and write "no evidence". Never guess and call it evidence.
4. **Real shop and brand names never enter the game**, in Chinese or English. Names come from `hk_brands.json` and [BRAND_ALTERNATIVES.md](../../../docs/BRAND_ALTERNATIVES.md).
5. **Never loosen a check to pass it.** A real fault in the source data is reported as a finding with the building id and the numbers.
6. Never print an API key or token. Test only that it is set: `[ -n "$GOOGLE_MAPS_API_KEY" ]`. Never use `zsh -x` or `set -x`: tracing prints the keys in `~/.zshenv`.
7. Workers do not commit, push, stash or switch branches, don't delete files they didn't create, and stop only programs they started. At most two Godot programs at once. Keep commands under two minutes; run independent ones in parallel.
8. Real shop names seen in photos stay out of every committed file, notes and evidence included. Write "red joss-paper shop", not its name.
9. **Never let a wall cross a pavement**: not between columns, not from a column to the shops, not at the end of an overhang. Columns stay, the space between them stays open, and the player can walk through. See [hk-open-pavements](../hk-open-pavements/SKILL.md).
10. Put scratch files in a folder of your own (`<scratchpad>/<block>/`). Other agents share the scratchpad and will overwrite `one.sh`.

## Setup

Run everything from the repository root (or the worktree root). `PY` is the city Python, found beside the shared `.git` folder:

```bash
PY="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python"
```

`GODOT` is `/Applications/Godot.app/Contents/MacOS/Godot`. Shell variables do not survive between tool calls, so set them in each call.

Block `block_i_j` covers x from 100·i to 100·i+100 and z from 100·j to 100·j+100. World to map: longitude = 114.1515 + x / 103004.81, latitude = 22.2858 − z / 111320. Smaller z is north. A building belongs to the block that holds its centre, so a street side can be split between two blocks: a shop missing here may be in the neighbour's file.

Times to expect: shells 3 s, check 10 to 40 s, frontage 5 s, import 20 s, assembly 1 s, 88 pictures 15 s.

## Step 1. Build the plain shells

```bash
"$PY" tools/city/build_shells.py block_-7_-2 --out /some/scratch/folder
```

```bash
"$PY" tools/city/check_shells.py block_-7_-2 --dir /some/scratch/folder
```

`--out` is a trial: it leaves the game's files alone. Always do a trial first. The builder keeps the survey mesh's exact shape, cuts whole window cells into the flat walls, carries walls down to the pavement (never across a walkway under a building), and writes the shell, its collision, one socket per street side and a facts file.

Read every line of the check:

- `PASS`: fine.
- `FAIL`: our fault. Report it with the building id; the block can't go on. Workers don't edit the shared tools or checkers: the reviewer does.
- `FINDING`: proven to be in the survey or ground data. Copy it into the report.
- `NOTE`: something the check could not look at. Look at it yourself.

To see where a check fails, add `--debug`: it prints the coordinates.

**Which blocks a PV shot needs:** compare the camera with every block in `tools/source/city/blocks`. The PV validator lists only blocks that are already in the game, so it never reports a missing one. After new blocks go in, render every clip that can see them again, not only the ones you had in mind.

### Step 1b. Empty lots and road paint

**Work comes in two passes.** Pass 1 is steps 1, 1b, 2, 3 and 4 plus the checks and Street View pairs. Pass 2 is the shopfront census and everything on it (step 5 on). Do pass 2 only if the brief asks for it.

```bash
"$PY" tools/city/find_empty_lots.py block_-7_-3
```

Every `TO DECIDE` lot needs a decision with evidence in `tools/source/city/sites/<block>.json` (copy `block_-7_-3.json`): `construction` or `leave`. Evidence is an OpenStreetMap construction area or a Mapillary photo; Street View may answer yes or no. Not sure: leave it and report it. Never invent a building. `street` means the road polygons miss a road: report it as a ground fault.

```bash
"$PY" tools/city/build_sites.py block_-7_-3 --check
```

```bash
"$PY" tools/city/build_road_paint.py block_-7_-3 --check
```

The paint comes from the Transport Department's survey, so don't bend it to our kerb. Where it stands more than about 1.5 m off the kerb, report the place: the two official sources disagree there. Build the neighbouring tiles too, because a street runs through several.

### Pass 1 pictures

A block without shops has no shopfront cameras. These commands pick street cameras from the sockets (`--look` puts a building you want to see first), find the matching Street View panos, and render the trial shells without importing or assembling anything:

```bash
"$PY" tools/city/shell_shots.py block_4_3 --sockets /some/scratch/folder --look B340821597601063C0
```

```bash
"$PY" tools/city/facades/block_sv_compare.py block_4_3 --sets shell_day --max-offset 15
```

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/capture_matched_streetview.gd -- block_4_3 --manifest captures/block_review/block_4_3/shots_sv.json --out ../../block_review/block_4_3/sv --survey-streets --no-mute --ground-radius 2 --extra-shells /some/scratch/folder
```

Build the neighbouring blocks into the same scratch folder first, or the street behind stands empty.

## Step 2. Know the block before looking for photos

List each building's id, x and z range and height, and each socket's id, width and street (`assets/city/frontage/<block>_sockets.json`, or the trial folder). Write down which street each side faces and which side the bus drives past. Street names are in `assets/map_data/district.json` (`edges[].name`).

Look for **gaps**: a stretch of street with no building. It may be a building site, a park or a hole in the survey. Settle it with one look at Street View and write down the answer.

### Step 2b. The parts of each building

Run [hk-identify-parts](../hk-identify-parts/SKILL.md) for the block. It lists glass walls, podiums, columns, canopies, steps, vehicle openings, wide entrances and stair pavements with their evidence.

**A building on the road or across the pavement** is usually a survey model in the wrong place:

```bash
"$PY" tools/city/placements.py propose block_3_-1
```

This lists every building on the carriageway and the smallest move that clears it. The worker only reports it. A move goes into `tools/source/city/placements.json` after the reviewer has seen a photo that says yes to "is there open pavement in front of this building?" and the owner has agreed. Every tool must read the block through `placements.manifest(block)`, never the raw file.

**A street with a drop beside it** may have a stone wall that the survey lacks. If a photo says yes, add it to `tools/source/city/walls/<block>.json` (copy `block_0_6.json`) and run `build_street_walls.py <block> --check`.

## Step 3. Find licensed photos

Mapillary has no download without a token, so use the built-in browser. Check the capture date: under 5 years old is good, under 10 is usable, older is out.

1. Set the tab to 1400 × 900 (`resize_window`), open `https://www.mapillary.com/app/?lat=<lat>&lng=<lon>&z=18`, and wait about 15 seconds.
2. Turn on "Color captures by age" in the filter box to see which dots are recent.
3. Hover over a dot first, then click it. Look for a run by `kaartcam`: a car with several cameras. **The side camera faces the shops squarely** and is worth more than anything else. The forward camera shows both sides at an angle.
   How to tell them apart: in a side run the shopfront is flat and the arrows slide you along it; in a forward run the road runs away from you. Note which way the car travels, because it decides whether shops pass left to right or right to left.
4. Enlarge the photo, fold away the small map, and step along the street with the arrows at the top. Take one full-size screenshot per frame, and write down the order: frames can't be reopened by address later. A short run of 10 to 15 frames covers one side of a block.
5. Save the pictures in `captures/block_review/<block>/refs_mapillary/` with a `CREDITS.txt` (user, date, licence, street). They are for reference and are not committed.
6. Reset the tab size with preset `desktop` when done.

**The recorded points can be tens of metres off.** On Des Voeux Road West they were 55 m out. Never trust the dot: find both street junctions at the ends of the block in the photos, count the frames between them, and match buildings by order, width and height.

**Photos are old.** Compare them with the survey. If a shop stands where the survey has no building, or a new tower stands where the photo shows a site, the survey wins and the photo is not evidence for that spot.

## Step 4. Colours and window styles

**Newer method:** wall materials, measured windows and "TODO: ..." marks follow [hk-wall-materials](../hk-wall-materials/SKILL.md). The steps below give a plain first version only.

Write `tools/source/city/shells/<block>.json`; copy the layout of [block_-7_-3](../../../tools/source/city/shells/block_-7_-3.json):

- `wall`, `ground`: the hue from the photo, with brightness lifted to daylight (streets are photographed in shade, so sampled values are far too dark). Sample a clean patch and check it against something white in the same picture.
- `style`: `tenement` (wide windows between slab bands), `tenement_green` (dark green panels under the windows), `punched` (separate windows in a flat wall), `ribbon` and `ribbon_green` (continuous strips), `curtain` (all glass), `podium` (large panes).
- `evidence`: which photo shows it, or `null`.
- Two survey blocks that are clearly one building get the same colour and style.

A look that none of the styles covers goes in the report. Don't invent a new style for one building.

A landmark whose parts differ in colour or glass gets `zones` in its rules instead of one wall colour: boxes in the survey model's own metres (first match wins), each with a `colour`, or a `glass` style with its pane size. Copy [block_-9_-5](../../../tools/source/city/shells/block_-9_-5.json). List the photos behind every zone. The shape stays the survey's.

**Check the roof from above.** Street photos never show it. The aerial photo that comes with the Lands Department sheet does; take roof colours from there (a `flat` zone per part) and note its colour cast. The sports centre had a grey roof until this check showed pale green.

If that landmark's model has open passages at street level (columns, an undercroft), add `"open_as_surveyed": true`. The builder otherwise carries hanging walls down to the ground and blocks the space under beams wherever no pavement is mapped, such as in a park. Draw the collision over a section of the survey at 1.2 m to see that people can walk through.

## Step 5. The shopfront census

Write `tools/source/city/frontage/<block>.json`; copy the layout of [block_-7_-3](../../../tools/source/city/frontage/block_-7_-3.json). **Every socket must appear**, and every bay is `shop`, `lobby`, `stair`, `wall` or `garage`, in metres along the socket's axis. Mind the direction: the axis starts at the socket's origin, so on a north-facing side it runs from east to west.

Measuring from side-facing photos:

1. Pick two edges whose real position the survey knows (building corners, a party wall).
2. In each frame, note where every shop edge falls across the picture. Neighbouring frames share an edge; chain them.
3. Scale the whole chain so that its ends meet the two known edges. Check the scale against a third edge. The raw chain has come out 22 to 25 % too long on both blocks so far and fitted after one scaling. If one scaling can't fit all the known edges within 0.5 m, a frame is missing or a building is misidentified: find it, and don't stretch parts separately.
4. Round to 0.1 m. Edges are then good to about 0.4 m.

Record for each shop the trade (only the kind, never the name), board colour, letter colour, awning, blade sign, goods on the pavement, and whether it was shuttered. The trades the tools can draw are the keys of `TRADES` in `tools/city/frontage_paint.py`. For another trade use the nearest and note it in `departures`: joss paper and books as `stationery`, baskets and household goods as `hardware`, clothes as `laundry`, convenience stores and snacks as `grocery`. Shop names are given out by the builder from a pool where touching blocks never share a name; you don't choose them.

Before giving a side shops, check on the footprints that its street is in front of it. A side facing a gap under 3 m to another building is plain wall, even if the road can be seen through the gap.

Give every side a confidence:

| Confidence | Meaning |
|---|---|
| `photo` | read from a photo facing the shops |
| `photo_angle` | order and number known, edges within about 1.5 m |
| `rule` | no photo, but the street is known to be lined with shops: even bays of 4 to 5 m; a tenement 4 to 5 m wide holds one shop, and a pair shares a stair door |
| `none` | no evidence of shops: plain wall, or one lobby door |

Three fields are easy to forget:

- `origin` on every side: the socket's `[x, z]` on the day you measured. Rebuilt shells can start a socket elsewhere (up to 1 m on the pilot); the builder uses this to keep the shops where you put them.
- `same_as` on a bay that is the same shop as another bay (a corner shop with two fronts, a wide bank): `"<socket id>/<bay number>"`. Without it the two fronts get different names.
- `detail` on a wall bay for a cash machine, stone plaque or poster panel that the photo shows. A plaque takes an invented building name: `"name": ["霓虹大廈", "NEON HOUSE"]`.

Fill in `uncertain` and `departures`. A lobby, stair door or blank wall never becomes a shop.

## Step 6. Build, check, render

```bash
"$PY" tools/city/build_shells.py block_-7_-2
```

```bash
"$PY" tools/city/check_shells.py block_-7_-2
```

Two lines of the report say whether the buildings are whole:

- **`watertight`**: `tools/city/watertight.py` looks at the block from 20 sides, also up from the street, and fails if one can see into a building. It names the building, the size of the spot and where to look from. The survey often has no underside where a tower hangs over the street or past its podium. `undersides()` in `build_shells.py` closes those, so a failed line means a case it does not know. Do not patch it by hand with a plate: find out where the line of sight enters.
- **`no building floats`**: the survey leaves out the podium of some towers. List such a tower in `tools/source/city/missing_podiums.json` with the evidence. Its walls then go down to the ground, on its own outline. That is a guess, so say so in the report.

The game draws both sides of a wall. A parapet with one side only is therefore no hole.

```bash
"$PY" tools/city/build_frontage.py block_-7_-2
```

```bash
"$PY" tools/city/check_frontage.py block_-7_-2
```

```bash
/Applications/Godot.app/Contents/MacOS/Godot --headless --path . --import
```

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/assemble_city.gd
```

```bash
tests/run_checks.sh
```

The layers' limits are in [SHOPFRONT_LAYER_SPEC.md](../../../docs/SHOPFRONT_LAYER_SPEC.md). `assemble_city.gd` needs a window, so don't run it with `--headless`.

Then the shopfront pictures, taken from the lane the bus drives in. This writes the camera lists:

```bash
"$PY" tools/city/frontage_shots.py block_-7_-2
```

Render each set (`front_day`, `front_night`, `close_day`, `close_night`, `goods_day`, `goods_night`), at most two at once:

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/capture_matched_streetview.gd -- block_-7_-2 --manifest captures/block_review/block_-7_-2/shots_front_day.json --out ../../block_review/block_-7_-2/front_day --survey-streets --no-mute --ground-radius 2
```

**Check the file times afterwards.** A render that never started leaves the old pictures behind, and they look fine. The last log line must be `MATCHED_SV_COMPLETE` with the right block and number. Run `check_frontage.py` again once the night close-ups exist, because check 8 measures them.

A block without sacks or trolleys has no goods views; that is normal.

**Street View beside the game, for every block.** Ask Street View for each review camera, read back where its pano really stands, and render the game from that pano:

```bash
"$PY" tools/city/facades/block_sv_compare.py block_-7_-2      # writes shots_sv.json and sv_pairs.json; costs about one request per camera
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/capture_matched_streetview.gd -- block_-7_-2 --manifest captures/block_review/block_-7_-2/shots_sv.json --out ../../block_review/block_-7_-2/sv --survey-streets --no-mute --ground-radius 2
```

Expect pairs to differ by a few metres: Google places its car by GPS. Judge what is there, its order and its size, not exact framing. Street View pictures are for looking only. Never take a colour, size or position from them, and never copy them out of the gitignored folders.

For whole buildings beside Street View, once the block has been built and assembled, use `block_review.py`: `shots` (may fetch up to ten Street View photos, which cost money, and reuses what it has), then `render`, then `sheets`:

```bash
"$PY" tools/city/block_review.py shots block_-7_-2
```

**Look at every picture** and compare it with the reference photo of the same spot: number and height of buildings, setbacks, where the shops start and stop, sign sizes, awnings. Then look for faults that have slipped past the checks:

- a survey box or blade sign hiding a shop name, or an awning covering a board (rules in SHOPFRONT_LAYER_SPEC.md)
- a hole in a street row with nothing in it
- a shop name used for two shops, or two names on one shop
- trade art that doesn't fit: stickers in a bank, food in a money changer
- glass burnt out to white at night, or shops black under a canopy by day
- awnings that look like loose strips, a cash machine as big as a door
- blank walls with no windows, windows cut by an edge, floating or sunken doors, seams

A failed check that your two data files can't fix is the shared tools' fault. Don't work round it with patched copies: finish what you can, and report the check, the ids and the numbers. The block isn't done until the reviewer has fixed the tool and everything passes. In check 7, `column stands in front` and `has no owner` lines are notes; `cells of the fascia face` is a failure.

## Step 7. Report

Under 700 words:

Include the Street View pairs in the review page, next to the game picture from the same pano, with the pano date and how far it stands from the review camera.

1. Counts: buildings, triangles, windows, sockets, shops, stairs, lobbies, walls.
2. Every check with its number, failures first. Findings with building ids.
3. Evidence: photo runs used (user, date), sides per confidence level, buildings with no colour evidence.
4. What looks wrong beside the photos, honestly, with picture paths.
5. What you were unsure of or had to decide.

## For the reviewer

Brief the worker with: the block id, the worktree path, "follow `.agents/skills/hk-block-build/SKILL.md`", files other sessions are editing, and anything known about the block. Then, before telling the owner anything:

1. Re-run both checkers and `tests/run_checks.sh` yourself. A worker's "all passed" is a claim.
2. Look at the sheets yourself, at full size, day and night.
3. Spot-check the census: open two reference photos and count the shops.
4. Search the output for real names seen in the photos.
5. Read the worker's changes to any shared tool. A checker that got easier is a red flag.
6. Score with the 100-point list in the guideline (regular block 75, landmark 95). Send it back with specific faults, or fix small ones yourself.

**When a check fails, three steps.** First a Sonnet worker finds the cause in the survey and fixes the builder, with the checker locked: it hands back what it can't fix, with coordinates and its reason. Then Opus reviews every change and takes the rest. Only what the data can't settle goes to the owner, with a picture and the choices. A checker may be corrected by the reviewer only, and only when the survey itself, measured exactly (point to triangle, not to sample points), proves the shell right. Each such change needs new planted faults that it still catches, and a re-run of the 75 trial and survey blocks.

Escalate to the owner: headroom findings over a road, a building the survey has and the street doesn't (or the reverse), any new kind of asset, anything that changes gameplay.

## Known traps

- Look for covered entrances in the Street View pairs; the checks don't see them. Where an upper floor overhangs, the builder leaves the front open if the building's own wall stands behind it (up to 3 m back, or 6 m where a person can walk under). If a photo shows an opening and the game shows a blank wall, cast rays into the raw survey there before changing anything.
- The reverse also happens: a pillar whose faces are missing from the survey. A solid pillar in the game is right if the survey has the band above it and the photo shows a pillar.
- Courtyards and roofs behind parapets are open space. `slice_at` decides this by which way the walls around them face.
- Physics interpolation is on, so a camera moved by a script is drawn partway between its old and new place until it is reset and a few physics ticks pass. `capture_matched_streetview.gd` now does this; any new capture script must call `reset_physics_interpolation()` and wait for `physics_frame` before saving.

- **Don't use** `build_clean_arch_v4.py`, `block_pipeline.py`, the old specs, or anything from before the tag `city-before-building-purge`. They replaced the survey shape with boxes.
- The manifest's `ground` field is up to 0.9 m off. The builder uses the mesh's own level and the ground facts; so should you.
- Towers on a podium are separate survey rows (`on_podium`). They have no sockets and must not get shops.
- The survey has walls wound inside out (they would be invisible from the street). `outward` in the builder turns them round by the building's own section; the footprint can't tell, because a ground storey set back under an overhang lies inside it on both sides.
- The lowest section of a building is not always its street wall: a cut through a sloping canopy or a roof parapet also looks like a side. A side needs a real wall, open air in front, and more than a plinth.
- Survey walls on slopes start at different heights. A side that seems to have no wall may start higher up.
- `git status` may show `tools/source/minibus.blend` as changed when nobody touched it. Leave it alone and never commit it.
- Rebuilding shells moves sockets. Rebuild the frontage after every shell rebuild.
- On a Mac, `timeout` doesn't exist and `sed -i` needs `''` after it.
- Two sessions assembling at once overwrite each other: check `pgrep -fl assemble_city` first.
