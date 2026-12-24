---
name: hk-people
description: >-
  Add, change or remove the ball and cone people of Neon Bus: kinds of people, clothes, uniforms, bags and
  props, hairstyles, skin tones, how often each kind turns up, their shape or hop, and who waits at the bus
  stops as passengers. Use for any request about passengers, pedestrians, the crowd or how a person looks,
  and when people float, stand in walls or look wrong in the game.
---

# Hong Kong people

Every person in the game is a ball on a cone, made by the scripts in `tools/city/people/`. Change the scripts and rebuild. Never edit `assets/people/` by hand.

## What the owner decided

Don't change these without asking.

| Decision | Where |
|---|---|
| Shape: ball 1.33, height 0.94, width 1.05, curve -0.60, tuck 0.12, waist 0. They move by hopping | `CHOSEN` in `cones.py` |
| Skin follows Hong Kong statistics and never depends on the job or the clothes. It is drawn much brighter than measured (+18) | `skin_tones.py`, `LIFT` |
| Every hairstyle has a real fringe or hairline. No bare foreheads, no thinning or bald men | `hair.py` |
| No backpack straps on the front of anybody. Shoulder bags keep their strap | `backpack()` in `kinds.py` |
| The man in a suit carries a black briefcase | `suitman` in `kinds.py` |
| School uniforms follow photos. In summer girls wear dresses, not the boys' shirt and trousers | `kinds.py` |

## Rules

1. **Photos first** (see `AGENTS.md`). Look at several Hong Kong photos before you draw, not one. Check men and women, summer and winter separately: one close-up of a boy once put every teenager in the wrong uniform.
2. Only draw what a photo shows. Write down what you added or left out.
3. No real school badges, logos or brand names on the models.
4. Photos go into `docs/research/people/` with an entry in `sources.json` (title, page, date, author, licence). Crop or blur faces, always for children. If that is impossible, or the licence does not allow a copy, add `link_only` with the reason and keep no picture.
5. No caricature. Nothing about a person's skin or hair may hint at their job.

## Which file

| To change | Edit |
|---|---|
| A kind of person: clothes, bag, props, height | `NEW` in `kinds.py`. `wear` = hats, `carry` = everything laid on or beside the cone, `paint` = colours on the cone |
| How often a kind turns up | `SHARES` in `kinds.py` (adds up to 100). Children stay at 11 and older people at 20, from the 2021 census. 0 keeps a kind ready but unseen |
| Who can be a passenger | `RIDERS` (commuters, sightseers) and `STAY_OUT` (loads too big for a minibus) in `kinds.py` |
| Which hair a kind can have | `HAIR_OF` in `kinds.py`; a new hat also goes into `HATS` |
| A hairstyle, the hair sets, hair colours | `STYLES`, `SETS`, `DYES` in `hair.py` |
| Skin | `skin_tones.py` |
| The hop, or the shape in the shader | `walk.glsl`, `cone.glsl` |
| Where people stand, how they board | `scripts/stop_visual.gd`, `animate_passenger` in `scripts/main.gd`, `_spawn_walker` in `tools/pv/pv_director.gd` |

`scripts/person.gd` picks a person from the rider's id. The same id always gives the same person, in the queue and at the door. Leave it that way.

For clothes, use the helpers in `kinds.py`: `sheet` lays thin cloth on the cone, and `strip`, `ring`, `hemline`, `collar`, `buttons`, `shield`, `suit`, `backpack` and `tote` build on it. `w` is belt height, `top` is the neck, `r(y)` is the cone's radius, and the front is +z. Details smaller than about 2 cm disappear, and anything near the neck is hidden under the head.

## Steps

1. Find and look at the photos. Save them with their sources.
2. Edit the scripts.
3. Rebuild, about 20 seconds:

   ```bash
   tools/city/people/build.sh
   ```

   It needs the test street in `captures/neon_kit`, which is not in git. If it is missing, run `tools/city/neon/neon.sh` first.
4. Open every picture `captures/neon_kit/frames/kinds_sheet_*.jpg`, and compare the people you changed with their photos, side by side. Turn them round too: `crowd.gd` with `school` shows how to draw a close-up from the front and the back.
5. Update `report_kinds.py` when you add a kind: the rows, the number of kinds in the text, and the reference photos. The page is `docs/HONG_KONG_PEOPLE.html`.
6. Test in the game:

   ```bash
   /Applications/Godot.app/Contents/MacOS/Godot --headless --path . --script tests/test_people.gd -- --test-mode
   ```

   ```bash
   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/people/look_in_game.gd -- --test-mode 6
   ```

   The second one checks all 40 stops and must report 0 people in a wall or off the ground. It also takes pictures at one stop (6 is its number). Look at them.
7. Show the owner a picture next to the photos. Say what is your guess. Commit when asked.

## What can go wrong

| You see | Reason |
|---|---|
| Hair vanishes at the edge of the view | The shader lifts the hair, so the mesh needs the `custom_aabb` that `export_game.gd` sets |
| People float or sink | Use `Person.ground()`. `D.road_height()` is the bare terrain, up to several metres off beside a wall |
| A new kind never appears | Its share is 0, it is in `STAY_OUT`, or `export_game.gd` did not run |
| The game shows the old look | `assets/people/people.res` is stale: run `build.sh` |
| `check.py` says the picker does not follow the table | Run `build.sh`; the counts come from an older run |
| Few people at a stop | The pavement is narrow. Places in walls or on the road are left out on purpose |

`people.py` holds six older styles for comparison. Leave its output alone; `check.py` compares it.
