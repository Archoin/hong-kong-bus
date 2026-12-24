# White road markings

Built by `tools/city/build_road_paint.py` into the `WhitePaint` surface of `assets/city/ground/paint/<tile>_paint.glb`.
Input: the Transport Department (TD) surveyed markings, `tools/source/city/csdi/td_road_markings_city.json` (fetched 2026-12-22).
References looked up 2026-12-23.

Zebra stripes and parking bays are not drawn yet; see "Not drawn".

## Sources

| Key | Source | What it supports |
|---|---|---|
| S1 | Highways Department, [road marking contractor guideline](https://www.hyd.gov.hk/tc/service_enquiries/public_forms/pdf/RM_questionnaire_guideline.pdf), 1 Jan 2021, Annex A 1.4 | Meaning of RM1019-1022, 1025-1030, 1033, 1047, 1050, 1104, 1137-1139, 1141-1142; white |
| S2 | TD, [TPDM Volume 2](https://www.td.gov.hk/filemanager/en/content_5055/V2_08_2026.pdf), Aug 2026, Diagram 5.4.3.2 | RM1109 white edge line, 100 mm; RM1105 warning line, 100 mm, 6 m mark, 3 m gap |
| S3 | TD, [TPDM Volume 9](https://www.td.gov.hk/filemanager/en/content_5055/V9_08_2026.pdf), Aug 2026, Diagram 2.4.4.1 | Bus stop: broken line 1 m mark, 1 m gap, 100 mm; BUS STOP letters 1.6 m, 巴士站 2.7 m |
| S4 | TD, [TPDM Volume 5](https://www.td.gov.hk/filemanager/en/content_5055/V5_08_2026.pdf), site survey checklist | RM1012/1013 stop or give-way line; 1101/1102 lane; 1104/1105 hazard; 1109 edge; 1115 hollow triangle |
| S5 | TD, [TPDM Volume 7](https://www.td.gov.hk/filemanager/en/content_5055/V7_08_2026.pdf), 5.3.6 | RM1043 is a **yellow** hatched marking |
| S6 | TD Road Users' Code, [markings giving orders](https://www.td.gov.hk/en/road_safety/road_users_code/index/chapter_8_the_language_of_the_road/road_markings_giving_orders_/index.html) and [warning and information](https://www.td.gov.hk/en/road_safety/road_users_code/index/chapter_8_the_language_of_the_road/road_markings_giving_warning_and_information_/index.html) pages, pictures 114b3, 114b11, 115b1, 116b2, 116b3, 116b6, 116b7, 117a1, 117a4 | Colour white and general shape of arrows, SLOW, KEEP CLEAR, BUS STOP bay, zebra. Not to scale |
| S8 | [Cap. 374G Road Traffic (Traffic Control) Regulations](https://www.elegislation.gov.hk/hk/cap374G), Schedule 2, read in the browser 2026-12-23 | Mark, gap and width of figures 501, 502, 506, 507, 508, 601, 602, 603, 605, 606, 607 and the triangle of figure 608 |
| S7 | The surveyed geometry itself (`symbol_line` group) | Arrow outlines and sizes, lettering strokes. Measured, not an official dimension |

## How the data is laid out

- `line_pattern` rows are **whole lines**, not single dashes (median length 29 m for RM1104, 45 m for RM1101). Dashes must be added.
- `line` rows are lines as painted (hatching strokes, edge lines, stop lines).
- `symbol_line` rows are drawn shapes: arrow outlines, and lettering as stroke centre lines.
- `symbol_point` is a point and `angle`. `angle` is degrees anticlockwise from east (map north up). Compared with
  OpenStreetMap one-way streets within 5 m (`tools/map_source`): 1,685 of 1,820 arrows (1017/1019/1021/1025/1027) point
  along the traffic direction. STOP (1138, 21 of 24) and KEEP CLEAR (1140, 38 of 43) cells are a quarter turn off:
  travel = angle + 90. SLOW (1141) is travel = angle.
- Rows with a non-ground `level` are skipped. Pieces off the ground road are left out; a whole arrow or word is left out if
  less than 80% of it is on the road.

## Drawn

Counts are ground-level rows (lines) or points (symbols) in the data.

| Code | Count | Meaning | Size used | Source |
|---|---|---|---|---|
| RM1001 | 518 | double white line | two solid lines 150 mm, 100 mm apart | S8 figure 501, by order |
| RM1002, RM1003 | 88, 79 | double white line, one side broken | 150 mm, 100 mm apart; broken side 1 m / 5 m | S8 figure 502, by order. **Which side is broken is a guess** |
| RM1011 | 421 | stop line at signals | solid 200 mm | S8 figure 506, by order |
| RM1012 | 40 | stop lines at a STOP sign | two solid 200 mm, 300 mm apart | S4, S8 figure 507 |
| RM1013 | 302 | give-way lines | two rows, 500 mm marks, 300 mm gaps, 200 mm wide, 200 mm apart | S4, S8 figure 508 |
| RM1101, RM1102 | 632, 4 | lane line | 1 m / 5 m and 2 m / 7 m, 100 mm | S4, S8 figure 601 |
| RM1103 | 47 | line between opposing traffic | 3 m / 5 m, 100 mm | S8 figure 602, by order |
| RM1104, RM1105 | 1151, 7 | warning line | 4 m / 2 m and 6 m / 3 m, 100 mm | S1, S2, S4, S8 figure 603 |
| RM1106 | 109 | edge line at a junction | 0.6 m / 0.3 m, 100 mm | S8 figure 605, by order |
| RM1107 | 551 | edge line at a junction, lay-by or bus stop | 1 m / 1 m, 100 mm | S8 figure 606, by order |
| RM1108, RM1109 | 1, 576 | edge of carriageway | 1 m / 3.5 m and solid, 100 mm | S2, S8 figure 607 |
| 1115 | 256 | give-way triangle, point towards the driver | 3.6 m x 1.2 m | S4, S8 figure 608 |
| RM1048, RM1007 | 61, 371 | bus stop bay, broken line; only lines within 3.5 m of surveyed BUS STOP lettering | 1 m / 1 m, 100 mm | S3, S7. The code numbers are not named by any source read; the lettering next to them identifies them |
| 1017 | 1087 | arrow, ahead | 4.0 m: the straight part of the surveyed 1025 outline | **Inferred, not sourced**: the Road Users' Code has seven lane arrows, S1 and the survey account for six, this is the seventh and the most common. S7 size |
| 1019 | 391 | turn left | 4.0 m | S1; S7 outline |
| 1021 | 375 | turn right | 4.0 m, mirror of 1019 | S1; S7 |
| 1023 | 3 points, 26 outlines | turn left or right | 4.0 m | S7 outline, S6 picture 116b6 |
| 1025 | 172 | ahead or right | 4.0 m | S1; S7 |
| 1027 | 248 | ahead or left | 4.0 m, mirror of 1025 | S1; S7 |
| 1029 | 12 | ahead, left or right | 1025 and its mirror joined; no surveyed outline | S1 |
| 1047, 1049 lettering | 256, 43 strokes | BUS STOP 巴士站 | as surveyed, stroke 100 mm | S3, S6, S7 |
| 1138 | 29 points, 23 rows | STOP 停 | as surveyed (4.6 m long), stroke 100 mm | S1, S7 |
| 1140 | 80 points, 36 rows | KEEP CLEAR 請勿停車 | as surveyed (9.5 m long), stroke 100 mm | S6, S7 |
| 1141 | 426 points | SLOW 慢駛 | as surveyed (4.5 m long), stroke 100 mm | S1, S6, S7 |

Estimates and uncertainties:

- **"By order"**: no source names the code itself. The codes run in the same order as the figures of the law: 1001 to 1003
  are figures 501 and 502, 1011 to 1013 are 506 to 508, 1101 to 1109 are 601 to 607. RM1105 and RM1109, sourced separately
  (S2), fall in the right places. The shapes agree: 1001 to 1003 run along the traffic arrows, 1011 runs across them, 1106
  is short and lies at junction mouths. 101 of the 113 triangles near a give-way line have it ahead of them.
- Where the first dash of a line starts is not known: it starts at the end of the surveyed line.

- Stroke width of lettering (100 mm) is an estimate: 150 mm, read roughly off the S3 diagram, closed up the narrow characters.
- Where a symbol point sits within its arrow or word is not known: the centre is assumed.
- Surveyed arrow outlines labelled 1019, 1021 and 1027 (five in all) turn the opposite way from the meaning of the code. The
  point symbols themselves agree with S1 (1019 lies left of the other arrows in its row). The point shapes therefore follow
  the code's meaning; the outlines are drawn as surveyed.
- Arrow sizes may differ by road speed. All stamped arrows are the 4.0 m one found in the survey.

## Not drawn (open)

| Code | Count | Why |
|---|---|---|
| RM1054 | 634 | meaning not sourced (looks like parking bays) |
| RM1007 away from bus stops, RM1049 lines, other line codes (1055, 1058, 1108, 1127 etc.) | | meaning or size not sourced |
| RM1037, 1035, 1036, 1038, 1051-1053, 1075, 1077, BWStrip | 807 and fewer | hatching and similar: meaning or colour not sourced |
| RM1043 | 296 | yellow (S5); not part of the white work |
| ZIGZAG* | 34 | zebra controlled area: no dimensions |
| zebra stripes | | no dimensions, and none identified in the data as white (see note) |
| 1117, 1119, 1135, 1136, 1180A/B | 186, 70, 317, 312, 89 | meaning not sourced. 1135/1136 may be LOOK RIGHT / LOOK LEFT |
| 1031, 1033, 1034, 1145, 1146, 1148, 1153, 1175, 1176 and other rare symbols | under 60 each | not sourced, or colour not checked |
| 1047 points | 36 | what the single symbol contains is not known |

Note: the yellow builder draws every closed bar of the `crossing` group yellow. Light-signal crossings are yellow (S6
116a5), but a zebra crossing is white (S6 117a1). Nobody has checked whether any of those bars are zebra stripes. Two saved Street View photos of February 2024 show yellow bars where the game has them: Queen's Road Central (22.28184, 114.157493) and Des Voeux Road West (22.287881, 114.144672). The first also shows the ahead arrow (1017).

## Not read

- TPDM Volume 3 (the manual's markings chapter) and the Road Users' Code PDF are over the 10 MB fetch limit.
- A third-party summary of TPDM Volume 3 (a GitHub pull request) gives lane line sizes. It is not used.

To switch a line on once its size is known, add the code to `LINES` in the builder and run `--all --check`.
