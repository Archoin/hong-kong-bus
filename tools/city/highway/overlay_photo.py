#!/usr/bin/env python3
"""Lay the parameter model's lines over a saved Street View photo, to check it. The photo changes nothing in the model.

usage: overlay_photo.py <site> <shots.json> <shot id> <out.jpg> [--no-edits] [--photo-root DIR] [--seat]
--seat finds the camera again from columns marked in the shot ("marks": [[across 0 to 1, column number], ...], "lip_marks": [[across, down, deck, side], ...]) when the photo's own position is off."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).parent))
from build_highway import ROOT, Deck  # noqa: E402
from alignment import Axis, at  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
root = Path(sys.argv[sys.argv.index("--photo-root") + 1]) if "--photo-root" in sys.argv else ROOT
args = [a for a in args if a != str(root)]
site, shots, sid, out = args
spec = json.loads((ROOT / "tools/source/city/highways" / (site + ".json")).read_text())
if "--no-edits" not in sys.argv:
    for e in spec["edits"]:
        for d in spec["fit"]["decks"]:
            if d["id"] in e["decks"]:
                d.update(e["set"])
axis, ground = Axis(spec["site"]["axis"]), GroundFacts()
decks = {d["id"]: Deck(d, ground, axis) for d in spec["fit"]["decks"]}
shot = next(s for s in json.loads(Path(shots).read_text())["shots"] if s["id"] == sid)
img = Image.open(root / shot["ref_image"]).convert("RGB")
W, H = img.size
eye = np.array([(shot["lon"] - 114.1515) * 103004.81, shot["ground_y"] + shot["eye_height_m"], -(shot["lat"] - 22.2858) * 111320])
f = H / 2 / np.tan(np.radians(shot["fov"] / 2))


def project(P, eye=eye, heading=shot["heading"], pitch=shot["pitch"]):
    h, p = np.radians([heading, pitch])
    fwd = np.array([np.sin(h) * np.cos(p), np.sin(p), -np.cos(h) * np.cos(p)])
    right = np.array([np.cos(h), 0, np.sin(h)])
    up = np.cross(right, fwd)
    d = np.asarray(P, float) - eye
    z = d @ fwd
    return np.stack([W / 2 + f * (d @ right) / z, H / 2 - f * (d @ up) / z], -1), z


cols = spec["fit"]["columns"]
at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
if "--seat" in sys.argv:
    def miss(v):
        e = []
        for px, i in shot["marks"]:
            x, z = axis.point(cols[i]["s"], cols[i]["t"])
            uv, _ = project([[x, eye[1], z]], eye + [v[0], 0, v[1]], shot["heading"] + v[2])
            e.append((uv[0][0] / W - px) * 100)
        for px, py, name, k in shot.get("lip_marks", []):      # a point on the lower edge of a deck's side, k 0 left or -1 right
            D = decks[name]
            S = np.arange(D.d["from"], D.d["to"], 2.0)
            uv, z = project([at3(s, *D.under(s)[k]) for s in S], eye + [v[0], 0, v[1]], shot["heading"] + v[2])
            uv = uv[z > 2]
            o = np.argsort(uv[:, 0])
            e.append((np.interp(px * W, uv[o, 0], uv[o, 1]) / H - py) * 100)
        for px, py, x, z in shot.get("ground_marks", []):      # a painted corner on the road
            uv, _ = project([[x, shot["ground_y"], z]], eye + [v[0], 0, v[1]], shot["heading"] + v[2])
            e += [(uv[0][0] / W - px) * 100, (uv[0][1] / H - py) * 100]
        return e + [v[0] * 0.1, v[1] * 0.1, v[2] * 0.1]
    v = least_squares(miss, [0, 0, 0]).x
    print("camera moved %.1f m east, %.1f m south, turned %.1f degrees; marks missed by %s %% of the width" % (*v, np.round(miss(v)[:-3], 1)))
    eye = eye + [v[0], 0, v[1]]
    shot["heading"] += v[2]
    print(json.dumps({"lat": 22.2858 - eye[2] / 111320, "lon": 114.1515 + eye[0] / 103004.81, "heading": shot["heading"]}))
draw = ImageDraw.Draw(img)


def line(P, colour, width=2):
    uv, z = project(P, eye, shot["heading"])
    for a, b, za, zb in zip(uv, uv[1:], z, z[1:]):
        if za > 1 and zb > 1 and abs(a).max() < 9000 and abs(b).max() < 9000:
            draw.line([tuple(a), tuple(b)], fill=colour, width=width)


for D in decks.values():
    S = np.arange(D.d["from"], D.d["to"] + 0.01, 2)
    if "--south" in sys.argv and D.d["id"] not in ("D3", "D5"):
        continue
    for k, side in ((0, "left"), (1, "right")):
        e = lambda s: float(at(D.d[side], s))
        line([at3(s, e(s), D.road(s, e(s)) + D.d["parapet"][k]) for s in S], (255, 220, 0))
        line([at3(s, *D.under(s)[-k]) for s in S], (0, 230, 255))
        line([at3(s, *D.under(s)[2 if k else 1]) for s in S], (255, 80, 200))
for i, c in enumerate(cols):
    D = decks[c["deck"]]
    x, z = axis.point(c["s"], c["t"])
    r = np.array([np.cos(np.radians(c["turn"])), np.sin(np.radians(c["turn"]))])
    for a in (-1, 1):
        for b in (-1, 1):
            q = np.array([x, z]) + r * a * c["stem"][0] / 2 + np.array([-r[1], r[0]]) * b * c["stem"][1] / 2
            line([(q[0], c["ground"], q[1]), (q[0], D.soffit(c["s"], c["t"]), q[1])], (90, 255, 90), 1)
    uv, zz = project([[x, c["ground"] + 2.5, z]], eye, shot["heading"])
    if zz[0] > 1:
        draw.text(tuple(uv[0]), str(i), fill=(255, 0, 0))
img.save(out, quality=92)
