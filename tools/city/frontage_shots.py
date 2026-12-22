#!/usr/bin/env python3
"""Cameras for looking at a block's shopfronts. Writes captures/block_review/<block>/shots_{front,close}_{day,night}.json, which
tools/city/facades/capture_matched_streetview.gd renders:
  python tools/city/frontage_shots.py <block> [hour_day hour_night]
  godot --path . --script tools/city/facades/capture_matched_streetview.gd -- <block> --manifest <json> --out ../../block_review/<block>/<name> \
        --survey-streets --no-mute --ground-radius 2

front  one drive-by per street side, from the carriageway where the bus drives (1.8 m beyond the kerb), looking along the street at 35 degrees
       to the shop side, the shop run starting at the left of the picture so several shops are in frame. A side with a shop run longer than
       about 22 m gets a second shot from the other direction.
goods  street goods (sacks, trolleys) from 4.5 m.
close  straight-on views from the carriageway, one per trade (the first shop of it), both money changers, the banks and two lobbies.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LAT0, LON0, MX, MZ = 22.2858, 114.1515, 103004.81, 111320.0
LANE = 1.8          # m beyond the kerb: the bus lane
ANGLE = 35.0        # view direction to the shop side's axis, degrees
EYE = 2.3
MAX_DIST = 9.0
FOV = 75


def latlon(x, z):
    return LAT0 - z / MZ, LON0 + x / MX


def heading(v):
    return math.degrees(math.atan2(v[0], -v[1])) % 360


def main(block, hours=(14.5, 20.5)):
    fm = json.loads((ROOT / f"assets/city/frontage/{block}_frontage.json").read_text())
    socks = {s["socket_id"]: s for s in json.loads((ROOT / f"assets/city/frontage/{block}_sockets.json").read_text())["sockets"]}
    by_side = {}
    for b in fm["bays"]:
        by_side.setdefault(b["side"], []).append(b)
    drives, close = [], []
    for sid, bays in sorted(by_side.items()):
        s = socks[sid]
        o, a, n = (np.array(s[k])[[0, 2]] for k in ("origin", "axis", "normal"))
        run = [b for b in bays if b["kind"] == "shop"] or bays
        u0, u1 = run[0]["from"], run[-1]["to"]
        kerb = min(b["kerb"] for b in run)
        dist = min(kerb + LANE, MAX_DIST)    # a side facing open ground (kerb 12 to 25 m away) is shot from 9 m, still on the road
        back = dist / math.tan(math.radians(ANGLE)) * 0.5          # camera this far behind the first shop
        for sign, start, end in ((1, u0, u1), (-1, u1, u0)):
            if sign < 0 and abs(u1 - u0) < 22:
                continue
            u = start - sign * back
            p = o + a * u + n * dist
            d = a * sign * math.cos(math.radians(ANGLE)) - n * math.sin(math.radians(ANGLE))
            drives.append({"id": f"{sid[1:11]}_{sid[-1]}_drive{'F' if sign > 0 else 'B'}", "p": p, "h": heading(d), "pitch": 2, "fov": FOV, "eye": EYE,
                           "y": s["z_base"][0] - 0.1})
    picked, seen = [], set()
    for b in fm["bays"]:
        if b["kind"] == "shop" and (b["trade"] not in seen or b["trade"] in ("exchange", "bank")):
            seen.add(b["trade"])
            picked.append(b)
    picked += [b for b in fm["bays"] if b["kind"] == "lobby"][:2]
    for b in picked:
        s = socks[b["side"]]
        o, a, n = (np.array(s[k])[[0, 2]] for k in ("origin", "axis", "normal"))
        u = (b["from"] + b["to"]) / 2
        dist = min(8.0, max(3.5, b["kerb"] + 2.5))
        close.append({"id": f"{b['id']}_{b.get('trade') or b['kind']}", "p": o + a * u + n * dist, "h": heading(-n), "pitch": 2, "fov": 55, "eye": 1.7,
                      "y": s["z_base"][0] - 0.1})
    goods = []     # street goods seen from the pavement side of the carriageway, 4.5 m out and a little above them
    for b in fm["bays"]:
        if b["kind"] == "shop" and ("sacks" in (b.get("goods") or []) or "trolley" in (b.get("goods") or [])):
            s = socks[b["side"]]
            o, a, n = (np.array(s[k])[[0, 2]] for k in ("origin", "axis", "normal"))
            goods.append({"id": f"{b['id']}_goods", "p": o + a * (b["from"] + b["to"]) / 2 + n * min(4.5, b["kerb"] + 1.0), "h": heading(-n), "pitch": -6,
                          "fov": 55, "eye": 1.5, "y": s["z_base"][0] - 0.1})
    d = ROOT / "captures/block_review" / block
    for name, rows in (("front", drives), ("close", close), ("goods", goods)):
        for mode, hr in zip(("day", "night"), hours):
            shots = []
            for r in rows:
                la, lo = latlon(*r["p"])
                shots.append({"id": r["id"], "label": r["id"], "lat": la, "lon": lo, "heading": round(r["h"], 1), "pitch": r["pitch"], "fov": r["fov"],
                              "eye_height_m": r["eye"], "ground_y": round(r["y"], 2), "ref_image": "", "kind": "frontage review", "hour": hr})
            (d / f"shots_{name}_{mode}.json").write_text(json.dumps({"block": block, "origin_latlon": [LAT0, LON0], "shots": shots}, indent=1))
    print(block, len(drives), "drive shots,", len(close), "close-ups,", len(goods), "goods views")


if __name__ == "__main__":
    main(sys.argv[1], tuple(float(v) for v in sys.argv[2:4]) or (14.5, 20.5))
