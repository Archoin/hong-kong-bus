---
name: hk-identify-parts
description: >-
  List the big street-level parts of every building in a city block before
  anything is built: glass walls, podiums, columns on the pavement, canopies,
  steps, garage and loading openings, wide entrances and stair pavements. The
  survey gives every size and position; Street View answers yes/no questions
  only. Use before building or fixing glass, podiums, columns, stairs or
  openings in a block, or when asked what a block is missing.
---

# Identify the parts of a block

One run turns a block into a list: each building, each street side, nine yes/no questions, two dated pictures as evidence. The list then says what to build and what to leave out. Building the parts is separate work.

**The worker** (usually a Sonnet subagent) does steps 1 to 4. **The reviewer** does step 5.

## Hard rules

1. Street View answers `yes`, `no` or `unclear`. Never take a size, position, colour, count or shop name from it, and never write one down. The check rejects a note that holds a number.
2. Its pictures stay in the git-ignored folders the tool uses. Don't copy, commit, send or publish them.
3. `unclear` is a good answer. Use it when a lorry, scaffolding, a tree or the edge of the picture hides the part. Never guess.
4. Never print an API key, and never use `set -x` or `zsh -x`. The tool reads the key itself.
5. Workers don't edit the tools, commit, push or switch branches.

## Steps

Set `PY` in every call:

```bash
PY="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python"
```

1. Build trial shells into a scratch folder of your own. They hold the street sides.

```bash
"$PY" tools/city/build_shells.py block_3_-1 --out /your/scratch/folder
```

2. Measure. This writes `tools/source/city/census/<block>.json` with what the survey proves. Running it again keeps your answers.

```bash
"$PY" tools/city/part_census.py measure block_3_-1 --sockets /your/scratch/folder
```

3. Fetch two pictures per street side, one looking up at the wall and one down at the doors and pavement. That is two paid Street View requests per side; pictures already there are reused.

```bash
"$PY" tools/city/part_census.py photos block_3_-1
```

4. Open every sheet in `captures/block_review/<block>/census/`. Each row is one side: up on the left, down on the right. Its yellow number matches `photo.nr` in the census file, and the red tick marks the middle of the side. Fill in all nine answers for each side, then check:

```bash
"$PY" tools/city/part_census.py check block_3_-1
```

A side without a picture gets `unclear` nine times.

## How to answer

First make sure you are looking at the right building: compare its height and width with the tile's title. Answer only for the part of the wall near the red tick that belongs to this building, not for the neighbours.

| Question | `yes` | `no` |
|---|---|---|
| `building_there` | a building stands there. Some rows are only the low base under a tower, or the tower alone: a taller tower above the stated height is still `yes` | an empty lot, a building site, trees, or a building clearly lower than stated |
| `glass` | above the street storey you see more glass than wall: a glass skin, or bands of glass running the whole width | separate windows in a solid wall; a painted or tiled wall; a blank wall |
| `podium` | the lower storeys differ from the tower above: other material, other windows, or they stick out | the same wall runs from the street to the top, or it is a low building with no tower. A ground floor with shops is not a podium by itself |
| `columns` | columns stand free, with walking space behind them | flat pillars that are part of the wall, or pillars between shopfronts |
| `canopy` | a solid slab or upper floor that would keep a person dry on the pavement | a ledge or moulding too narrow to stand under, cloth awnings, sign boards |
| `steps` | two or more steps, or a ramp, between the pavement and a door or shop, outside the door line | level floor, one low threshold, or stairs that start behind the door (steps in an open recess in front of the door do count) |
| `vehicle_opening` | garage door, car park ramp, loading bay, petrol station | a shop shutter, a plant-room or meter-room door |
| `wide_entrance` | the main door of a mall, office tower, hotel or large block of flats, clearly wider than a shop door | a normal shop door or a narrow stair door |
| `stair_pavement` | the pavement itself is a flight of steps from edge to edge | a sloping or level pavement, or a raised step along the shops |

If you can't see above the lower storeys, answer `podium` with `unclear`: the survey measures podiums anyway.

`note` is one short sentence, only where it helps: "scaffolding hides the ground floor". When something hides only part of the side, still answer what you can see and use `unclear` for the rest.

## Step 5. The reviewer

1. Run `check` yourself and open the sheets.
2. Check every `yes` for columns, steps, vehicle openings and stair pavements. They are rare, and each one leads to building work.
3. Look at the disagreements the check prints: "the survey has columns, the photo shows none" is usually a picture of the wrong side.
4. "TO BUILD" means the photo shows a part that the survey lacks. Its size must come from the survey (the edge of the overhang, the wall behind it), a licensed photo or a written building rule. If none of them gives it, leave it out and tell the owner.

## Known traps

- **Most overhangs have no columns.** In Hong Kong upper floors often hang over the pavement without any. Of 107 buildings that are open under their upper floors, the first ten checked had columns in two cases. Never add columns because there is an overhang.
- **The survey already holds most real columns**, and the shell builder keeps them. Look at the trial shell before planning to build any.
- A pillar between two shopfronts is part of the wall, however thick it is.
- A side can face a lane that the camera car never entered, so it has no picture. That is normal.
- A picture can be years old. The date is in the tile's title. If the building looks different from the survey, answer `building_there` with `no` and say why in the note.

## How well it works

Tested on 2026-12-22 on block_3_-1, block_0_6 and block_18_8: a Sonnet agent with only this skill, against the reviewer's own answers written down first. 242 answers could be settled from the pictures.

| Version | Same | `unclear` | Opposite |
|---|---|---|---|
| One picture a side, looking up | 204 | 35 | 3 |
| Two pictures a side, clearer table | 227 | 13 | 2 |

In one of the last two the agent was right. It never invented a column. The weakest answers are `podium` and `canopy`: rely on the survey for those. An agent does three blocks in about a minute and a half.
