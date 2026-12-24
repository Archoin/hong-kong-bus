---
name: hk-wall-materials
description: >-
  Give the buildings of a city block their real wall materials, colours, and
  windows of the measured size and spacing, and put "TODO: ..." marks where shop
  fronts, shop names, signs, ads, doors, garages and awnings are still to be made. Works from the Lands Department models with photos and dated,
  freely licensed photographs. Use after a block's plain shells exist, when
  asked for wall materials, window sizes or spacing, facades or ads on a block,
  or to brief a subagent to do so.
---

# Wall materials and windows of a block

Input: a block with plain shells (see [hk-block-build](../hk-block-build/SKILL.md)). Output: `tools/source/city/shells/<block>.json` and pictures for review. Background and references: [WALL_MATERIALS.md](../../../docs/WALL_MATERIALS.md). Worked example: [block_-2_-2.json](../../../tools/source/city/shells/block_-2_-2.json).

**The worker** does steps 1 to 6 and reports. **The reviewer** does step 7. **The owner** approves.

## Hard rules

1. The hard rules of [hk-block-build](../hk-block-build/SKILL.md) hold here too: shapes from the survey, no real names in committed files, no commits or pushes, never print keys, scratch files in a folder of your own.
2. No new Google Street View requests, and never a colour, size or position from Street View.
3. The Lands Department models with photos are for looking and measuring only. Never copy one into the game or into a commit. If a building has none on disk, don't download it: report it.
4. Evidence first. Every building gets an `evidence` text: source and date. No evidence: leave the plain default and write `"evidence": null`. Never call a guess evidence.
5. Don't edit the shared tools, the shader or the checkers. A material or look that is missing goes in the report with a picture and its measured sizes; the reviewer adds it.
6. Don't build shop fronts, signs, ads or doors: mark their places (step 4). Lamps, bus stops and plants are not part of this work.

## Setup

Run from the worktree root. `PY` is the shared city Python; set it in every call:

```bash
PY="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python"
```

## 1. See what exists

Look first in the main checkout's `captures/facade_review/<block>/ref_sheet_*.png` (29 blocks have ready four-side pictures). Then draw each side that can be seen from a street:

```bash
"$PY" -I tools/city/elevation.py view B335111652001063C0 n /your/folder/n.png --axis -15.25
```

`--axis` turns the building square to the picture: the angle of its walls to the map grid. Get it from `pieces` (step 3): a north side that "faces 15 deg" needs `--axis -15`, one that faces 345 needs `--axis 15`. Run `pieces` again with the axis: the side must now face 0, 90, 180 or 270. The numbers along the bottom are the metres used in the rules: x for the n and s sides, y for e and w.

Traps: grey means no photo. Sunny sides are too yellow, shaded sides too blue. Narrow streets are blurred. The photos have no date.

Then find one or more dated photographs of the same buildings on Wikimedia Commons: under 5 years old is good, under 10 is usable. Note file name, date, author and licence. View them, don't download them. Match a building by a shop sign seen in both pictures, not only by its place in the row. Where the dated photo and the undated model differ, the photo wins.

## 2. Material and colour

Choose from `assets/city/wall_materials.json`. Take the hue from the dated photo, compared with something white in the same picture. For a starting value from the model:

```bash
"$PY" -I tools/city/elevation.py colour B335111652001063C0 n 2,3,30,40 --axis -15.25 --white 5,6,30,31
```

The game shows colours 1.2 to 1.4 times as strong as typed, so the tool lowers the saturation. Judge the result in the game, not on paper.

## 3. Windows: measure, never guess

The default window grid stretches a standard storey and bay to fit the wall. It is almost never right. The survey mesh has no windows on regular buildings, but the photos on the model are to scale. For each side with a usable photo:

```bash
"$PY" -I tools/city/elevation.py storey B335111652001063C0 n -14,14,17,85 /your/folder/s.png --axis -15.25
```

The box holds only the regular upper floors: leave out the shops, the podium and the roof plant. The tool finds the storey height and lays all storeys over each other; what stays is the window pattern.

- **match above 0.5**: use it. Below: look at the picture. If the pattern is not clear, don't use it.
- **Check a second side.** Storey height and sill must agree within about 5 cm. If they don't, one box is wrong.
- Make the box as wide as the wall. A box that is too narrow hides the outer columns.
- The number may be twice the real storey; the list of next candidates shows it.
- Where the pattern changes with height, measure each part.

Read the window edges (10 cm is good enough), sill and head off the picture and enter:

```json
"axis_deg": -15.25, "storey": 3.047,
"measured": [
  {"face": "n", "look": "office_bay", "storey": 3.047, "sill": 52.37, "cols": [[-13.5, -4.6], [-3.35, 2.5], [3.8, 12.65]], "up": [21, 85.8]}
]
```

`sill` is the height of any one sill, best a middle one. `cols` are the windows from edge to edge. `up` limits an entry to part of the height. A side with `"cols": []` is a blank wall: use it where the photo shows one. A side without an entry gets the default grid with the right `storey`; say so in the report.

The look sets how tall the window is, as a share of the storey: `opening` in `assets/city/shell_looks.json`. Choose one within 10 % of the measured (head − sill) / storey. If none fits, report the measured sizes.

To learn where the wall pieces are:

```bash
"$PY" tools/city/elevation.py pieces block_-2_-2 B335111652001063C0 n --axis -15.25
```

A wall cut at 45 degrees counts as the side its larger part faces; one entry covers it.

## 4. "TODO" marks

A blank wall looks finished. So wherever the photos show something that a later pass has to make, put a coloured panel that names it:

| `kind` | What it stands for |
|---|---|
| `shopfronts` | A shop at street level, open, shut or empty: glass, door, shutter |
| `shop name` | The board over a shop, also a large one on a podium |
| `signs` | A sign that sticks out, stands upright, or stands on a roof; later often neon |
| `ads` | Letting banners, posters, billboards |
| `doors` | Lobby, stairs, hotel, service and back doors |
| `garage` | Loading bays, car park entrances, tall metal doors |
| `awnings` | Cloth awnings and flat canopies |
| `building name` | The name of the building over its entrance |

First draw the street level of every side at 24 px per metre or more:

```bash
"$PY" -I tools/city/elevation.py view B335111652001063C0 n /your/folder/street_n.png --axis -15.25 --box -15,15,0,8 --ppm 24
```

Then list what you see, in metres along the wall and up:

```json
"marks": [
  {"kind": "shopfronts", "face": "n", "box": [3.5, 8.0, 0, 3.4], "note": "shut shop to let"},
  {"kind": "signs", "face": "e", "at": [-13, 9.8], "note": "projecting sign"}
]
```

- `box` is [from, to, bottom, top]. `at` marks a whole wall piece from one point on it: for a board that is a piece of the survey. A board that sticks out needs one entry for each readable side.
- One panel per shop, not one per street front.
- **Only what a photo shows.** Blank walls stay blank. A side whose photo is blurred or missing gets no marks: name it in the report.
- The note says what it is, never the real name.
- The build narrows a panel to the part of the wall that can be seen, so that it never shuts a walkway, and prints `is only 2.1 of 5.8 m wide`. Read each of these: a recessed door is fine; if `axis_deg` is missing, every panel is wrong. On a rounded corner, use two panels.
- Whoever builds the real thing removes the mark. `-- --no-todo-marks` on the command line hides all marks for a clean picture.
- Bus stops, lamps, trees and street furniture stand on the pavement and belong to the street pass, not here.

## 5. Landmarks and parts

**Real lettering first.** The survey of a landmark can hold the owner's name and emblem as raised letters, sometimes in tens of thousands of triangles. They must not reach the game. Look for them on every side near the street and at the top, then take them out with `"drop": [{"face": "n", "box": [11, 18.2, 2.9, 6]}]` and put a "building name" mark in their place. Check in a picture that the wall behind is whole.


A building with parts in different materials gets `zones`: boxes in the same metres, first match wins. `exact`, `clip`, `at`, `arch` and `trims` are explained in `Zones` in [build_shells.py](../../../tools/city/build_shells.py). After `exact`, look for ledges the survey has only 2 or 3 cm deep: the flattening swallows them, and `trims` puts them back. Look at every side and at the roof; on the first landmark the missing parts were all on sides nobody had looked at.

A round tower or a barrel comes from the survey as flat strips and shows an edge at each. `"smooth": 40` on the building lights it as round where strips meet at less than 40 degrees.

### Glass walls

A wall that is all glass (a grid of bars with reflective panes, upright or sloping) is not a window grid. Give the building a `curtain`: one entry for each face.

```json
"curtain": [
  {"look": "silver_grid", "axis_deg": -12, "face": "e", "box": [-15, 15, 6.0, 90.1], "at": [-13.2, 7.4],
   "bars": [{"from": [-14, 6], "to": [-14, 90], "width": 1.2}, {"from": [-14, 6], "to": [14, 34], "width": 0.9}],
   "patches": [{"box": [-5, 5, 48.0, 49.2], "colour": "#2a2d2f", "material": "louvre"}]}
]
```

1. **Find the faces.** `pieces` lists walls with their bearing. Each face has its own `axis_deg`: a wall cut at 45 degrees needs an axis 45 degrees from that of its neighbours. Draw every face with `view` at its own axis. A face seen at an angle gives wrong numbers.
2. **`box`** is the part of the picture that this face covers. Walls and sloping faces that look within 23 degrees of that side and whose middle is in the box become glass. Two faces that look the same way at different depths need `depth`.
3. **The grid.** Draw a part of 30 x 40 m with `--ppm 24` and count the bars over a long stretch: pane = length / count. `at` is one crossing. The look in [curtain_walls.json](../../../assets/city/curtain_walls.json) must fit within 5 %; if none does, report the measured pane, bar width and tint.
4. **`bars`** are the broad metal members: corner posts, diagonals, edges of a sloping face. Give their middle line and width. They are cut to the face, so they may run past its edge. Look for the rhythm first: diagonals usually start and end at regular heights.
5. **`patches`** are other parts in the glass, such as louvre bands.
6. Never take the glass colour from the model's photos: they show what the glass reflected that day. Compare with a dated photo.
7. The rows of a sloping face follow the height, so they meet the rows of the upright faces; the panes get longer along the slope by themselves. Give `at` as read off the drawing.
8. Windows of this kind in a plain wall: `"panes": [[from, to, bottom, top], ...]`. Only these are glass, all the rest of the box is frame. Far cheaper than painting bars with zones.
9. Add `cuts` at the bottom and top of the glass, or the wall below becomes glass too. A building that is all curtain and zones needs `"windows": false`.
10. **Lay your numbers over the drawing** before you build: draw bars, patches and grid lines onto the `view` picture of each face. This finds mistakes that a look by eye does not. The grid must still fit at the top of the tower: 1 % too small is 2 m off after 200 m.
11. The builder prints `no wall takes the glass` for an entry that found nothing.

What the reflection shows of the city opposite is invented. Lights along the edges of a tower belong to the light design phase.

## 6. Build and look

Trial first. It leaves the game's files alone:

```bash
"$PY" tools/city/build_shells.py block_-2_-2 --out /your/folder/trial
```

```bash
"$PY" tools/city/check_shells.py block_-2_-2 --dir /your/folder/trial
```

Read the messages: `no wall takes the measured window` means a wrong side, a wrong place or a wall at 45 degrees. The triangle limit stays (`budget` line). Then take pictures from places where a person or the bus would stand, by day and by night. `shots.py` puts cameras round a building (name, bearing from the building, distance, then eye height, pitch, lens and hour if you want):

```bash
"$PY" tools/city/shots.py block_-2_-2 B335111652001063C0 /your/folder/shots.json north,345,90 south,165,60,1.7,35,75 night,345,90,1.7,25,70,20.5
```

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/capture_matched_streetview.gd -- block_-2_-2 --manifest /your/folder/shots.json --out ../../block_review/trial/block_-2_-2 --no-mute --extra-shells /your/folder/trial </dev/null >/your/folder/capture.log 2>&1
```

The pictures land in `captures/block_review/trial/<block>/<name>_game.png`. Look at every one yourself, beside the drawing of the same side and a dated photo. A camera inside a building or a tree shows nothing: move it. Correct and repeat until you find nothing more to correct.

Report, under 500 words: a table with one row per building (material, colour, look, storey height and match, sides measured, sides left on the default), marks per kind and sides without a usable street photo, materials or looks that are missing, what looks wrong beside the photos, and doubts.

## 7. For the reviewer

1. Run the build and `check_shells.py` yourself, and `tests/run_checks.sh`.
2. Measure two sides again with `storey` and compare them with the file.
3. Count windows on one side of three buildings: photo against game.
4. Compare at least one side of each building with a photo the worker did not use.
5. After a change to a shared tool, run `"$PY" tools/city/rebuild_blocks.py /your/folder/all`. It builds every block as a trial, several at once, and lists the ones that differ from the game. Blocks you did not mean to change must not be on the list.
6. Search the changed files for real names. Compare the marks on two street sides with the photo: count, kind, width.
7. Glass towers and other landmarks: add the missing looks yourself before handing them out, and lay the worker's numbers over the drawing yourself.
