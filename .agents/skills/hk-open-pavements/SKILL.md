---
name: hk-open-pavements
description: >-
  Keep Hong Kong pavements open where buildings stand on them or over them:
  arcades on pillars, upper floors hanging over the pavement, and walls the
  survey puts too far out. Covers set-back ground floors, moved fronts, columns
  and walkways. Use when a pavement in a block is too narrow, a building or a
  brick wall blocks it, people cannot walk between the columns, or before
  approving the shells of a block.
---

# Keep the pavements open

In Hong Kong the upper floors often reach over the pavement, some of them on columns at the kerb. People walk underneath. The game has to show that, and the player has to be able to do it.

Rules and owner decisions: [the guideline](../../../docs/CITY_BLOCK_GUIDELINE.md), "Position, columns and street walls".

## Hard rules

1. **Never put a wall across a pavement** (owner, 2026-12-23). Not between two columns, not from a column to the shops, and not at the end of an overhang. Columns stay. The space between and behind them stays empty.
2. **Open means open for the player too.** The invisible collision has to leave the walkway free, not only the picture.
3. **"Left as it is" is not a pass.** For every `keep` front on columns, look along the pavement in the finished model and make sure you can see through to the other end.
4. **Look at the neighbours too.** The wall that blocks a pavement often belongs to the next building, which has no question of its own.
5. The survey and the official pavement give every position and size. Street View only answers which case it is. Never measure a photo.
6. **Photos cost money.** Use the ones already in `tools/source/city/streetview_db/`. For more, tell the owner how many and wait for a yes.
7. Never print an API key, and never use `set -x` or `zsh -x`. Workers don't edit the tools, commit, push or switch branches.

## Steps

Run from the repository root. Set `PY` in every call:

```bash
PY="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python"
```

1. **Find** the fronts that cover mapped pavement. They go into `tools/source/city/setbacks.json`; answers already there are kept.

   ```bash
   "$PY" tools/city/ground_floors.py find block_1_1
   ```

2. **Answer** each front from its photo. Write `answer` and a short `seen`, without shop names.

   | The photo shows | `answer` | What the tool does |
   |---|---|---|
   | Upper floors, a terrace or a canopy over an open pavement, no columns | `overhang` | sets the ground floor back 0.8 m behind the pavement's inner edge |
   | Columns at the kerb with people walking behind them, and the survey has the columns | `keep` | leaves the columns and the open space between them |
   | The wall goes straight up beside an open pavement | `straight` | moves the whole front back to the pavement's inner edge |
   | A low podium recorded apart from its tower | `straight` | moves the podium; the tower stays over the pavement |
   | Something that really stands there (lift tower, bridge pier, kiosk), or no real overlap | `keep` | nothing |
   | Hidden by a lorry, stalls or scaffolding | `unclear` | nothing; goes to the owner |

   Columns in the photo but not in the survey: answer `unclear` and say so. Don't answer `overhang`, which would leave the columns out.

3. **Work out** the changes, then rebuild in this order. Shells built on old ground fail.

   ```bash
   "$PY" tools/city/ground_floors.py build block_1_1
   ```

   Then `build_ground.py --tiles <block and the tiles its fronts reach>`, the Godot import, and:

   ```bash
   "$PY" tools/city/build_shells.py block_1_1 --out /your/scratch/folder
   ```

4. **Check.**

   ```bash
   "$PY" tools/city/check_shells.py block_1_1 --dir /your/scratch/folder
   ```

   These lines are about the pavement:

   | Line | A failure means |
   |---|---|
   | `no wall of ours crosses a pavement the survey leaves open` | the builder closed a walkway. Never approve this |
   | `collision leaves the walkways under upper floors free` | the player would bump into nothing |
   | `opened strips are clear of the building's walls` | old wall still stands in a set-back front |
   | `moved fronts stand clear of the pavement` | a moved front did not move far enough |

5. **Look.** Render each front from the camera of its saved photo, before and after, with `capture_matched_streetview.gd`. In every picture ask: *could I walk along this pavement from one side to the other?* If a wall, a slab or a panel is in the way and the photo has none, the front is not finished, whatever the checks say.

   Faults to look for, all seen in the 30 blocks of 2026-12-23:
   - a beam or panel left hanging over a set-back doorway. The cut takes beams over doorways up to 5 m wide (`DOORWAY` in `ground_floors.py`)
   - a thin strip of wall where two ceilings of different height meet
   - a slanted panel in a doorway of a moved front
   - before and after look the same: check that the render really loaded the new model. `--extra-shells` replaces an installed block of the same name

6. **Install.** Only after the pictures are right: build in place, then assemble, bake, import, and run `tests/run_checks.sh`. After a ground rebuild also run `build_road_paint.py`, `road_heights.py` and `surface_map.py`, put the committed stop places back in `district.json` and `scripts/district.gd`, and run `validate_street_fit.py`. When the answers change again, rebuild the ground before the shells.

If the triangle count of a block jumps, look at the sealing strips: `facets` in `build_shells.py` puts them only along joints that the cut or the move touched.

## Why the builder used to close walkways

`build_shells.py` carries a wall down to the ground, so that a building on a slope does not float. The side of an arcade or an overhang also ends above the ground, and it was carried down too, right across the pavement. The function `walkway` now tells the two apart:

- The wall ends near the lowest level the survey has for the building: the survey stops there. It is carried down.
- The wall ends more than 1 m above both the ground and that level, with more than 2.2 m of headroom somewhere over the mapped street: the survey shows an opening. It stays open, and no shopfront is placed across it.
- Lower things that hang free over the pavement, with nothing solid beside them at walking height (a sign, a canopy, the side of an outdoor stair), also stay as the survey has them.

`passages` does the same for the collision. `doorsteps` takes what is left: low steps at a door stop people only as high as the steps are, not up to the canopy above them, and a strip under a low ledge stays open.

## Report

Give the number of fronts per answer, every `unclear` with its photo, every failed line with the building id, and the before and after pictures. Keep Street View pictures in the git-ignored folders.
