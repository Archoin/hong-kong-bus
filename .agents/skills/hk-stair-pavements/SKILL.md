---
name: hk-stair-pavements
description: >-
  Find pavements that are stairs in a Hong Kong hillside block and build them
  with flights and landings beside a sloping road. The survey finds the steep
  stretches, Street View answers stairs or no stairs, the ground builder makes
  the steps. Use when a steep pavement in the game is a smooth ramp but the
  photo shows steps, or when a block's census says stair_pavement.
---

# Stair pavements

The official map does not say where a pavement has steps, and the survey blurs steps into a slope. So the place and size come from the survey and the official polygon, and a photo only answers one question: **stairs or no stairs?** Never measure a photo.

Run everything from the repository root with `.venv-city/bin/python`. `<block>` looks like `block_-1_3`.

1. **Find.** `tools/city/stair_pavements.py find <block>` writes `tools/source/city/stairs/<block>.json`: every pavement stretch steeper than 1 in 5, at least 3 m long and 0.6 m high. Long stretches are split into 12 m sections (`S01a`, `S01b`, ...), because one pavement can be part stair, part ramp. Running it again keeps your answers.
2. **Photos.** `stair_pavements.py photos <block>` makes sheets in `captures/block_review/<block>/stairs/`, with the stretch outlined in red. The outline can sit up to a few metres off, because Street View's own position does.
3. **Answer.** Look at every sheet. Write `answer` and a short `seen` for each stretch:
   - `stairs`: steps are visible on this stretch, not only next to it.
   - `no stairs`: the surface is visible and smooth. Many steep pavements in Hong Kong are plain ramps.
   - `unclear`: hidden by cars or hoardings, or single steps on a nearly level pavement. It stays smooth and goes in the report.
   - A steep stretch along a hoarding or wall is often survey noise. If the photo shows level pavement, answer `no stairs`.
   - Steps already built from a lane shape (`FEAT_TYPE` 6) need no answer of `stairs` here.
   - `duplicate`: the same stair is already recorded from the neighbouring block. Only one file may say `stairs`.
   - A landmark stair (for example wide granite steps with lamps) is `unclear` here. It needs its own model.
4. **Add what else the photo shows,** by hand, only for `stairs` and only when you can see it. These are yes/no answers too, never sizes:

   | Field | Write it when the photo shows |
   |---|---|
   | `"rails"` | a railing on the `"left"`, `"right"` (looking uphill) or in the `"centre"`, as a list |
   | `"raised": true` | the stair leads to a walkway held above the road by a wall. Then run `stair_pavements.py walkway <block>`, which reads from the survey how far the walkway stays above the road |
   | `"landing": true` | a landing part-way up a steep stair that the builder made as one flight |
   | `"paving"` (for the whole file: official shape id to `PAVER_TYPE`) | a small shape paved like its neighbours although the map says otherwise |

   `find` fills `"steps"` itself when OpenStreetMap gives the number of steps of a short flight. That stair is built as one flight.
5. **Build.** `tools/city/build_ground.py --tiles <block> <every tile the stairs reach> --jobs 6`, then import the changed files in Godot (`--headless --path . --import`). Without the import the game shows the old ground.
6. **Check.** `tools/city/check_ground.py --tiles <the same tiles>`. `stairs` fails when steps stand where none are recorded, a recorded stair is missing, steps are not walkable, a stair drops between two flights, a mapped flight is split, or a recorded landing is missing. `coverage` fails on any hole of 1 m² or more.
7. **Compare.** `stair_pavements.py pairs <block>` fetches Street View first and writes the same cameras for the game to `shots_stairs.json`. Render them with `capture_matched_streetview.gd ... --survey-streets --no-mute --ground-radius 2` and look at every pair for gaps beside the steps, lips at the ends and missing pavement.

## Many blocks at once

1. Run `find` and `photos` for all blocks first. Give each subagent about 35 sheets, the answer rules of step 3, and no permission to edit the project. It returns JSON.
2. Hide questions with known answers among the real ones (about 1 in 15). If an agent gets a clear one wrong, redo its share. In the first city run the agents got 23 of 25 right; the other two came back as `unclear`.
3. Look at every answer again yourself, on contact sheets. The agents were weakest at `rails`, `raised` and sections where only part is stepped.
4. After building, look at every Street View pair. Take a stair out again (`unclear`, with the reason in `seen`) when the survey has a wall in the stretch: the steps then follow the wall, not the stair. A median offset over 0.3 m from the survey, or a 5 to 95 % spread over about 2 m, is a warning sign.

## What is a rule, not a measurement

| Item | Value |
|---|---|
| Step | about 0.165 m high, 0.30 m deep |
| Flight | about 5 steps, longer (8, 12, 16) where the slope leaves no room for a 1 m landing |
| Landing | climbs 1 in 20 |
| Not enough room | a flight too short for 0.25 m deep steps takes length from the other flights of the same stair |
| Dips in the survey between flights | flattened; a stair never goes down on the way up |
| Two stairs that overlap | the smaller one keeps the ground |
| Material | granite treads; landings keep the pavement's own paving |
| Railing | galvanised, 1.0 m high, posts up to 1.5 m apart, upright bars every 0.15 m |
| Width | the pavement's usual width along the stretch; steps do not spread where the shape opens out at an end |

The total climb and length are from the survey. The number of flights and where each landing falls are not, so do not claim they match the photo.

The survey ground, the pavements and the buildings lie on one grid (`survey_affine` in `tools/city/survey_surface.py`). Read the survey only through `SurveyRaster`: the older conversion in `landsd_index.py` is 0.91 m west and 0.19 m north of the pavements, and a wall that far off is averaged into the steps.

Planters, gates, street walls, and railings along pavements without steps are not built here.

## Escalate

- The official shape covers a stair and a planter together, and only an OpenStreetMap line says where the stair is (example: Eastern Street, `block_-9_1` S05).
- The builder stops with "no footway polygon under this stair".
- The climb in the game differs from the survey by more than the check allows.
