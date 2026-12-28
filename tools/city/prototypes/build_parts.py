#!/usr/bin/env python3
"""Trial: a block whose buildings are made only of named parts, with every place for a sign or shop written down.

The shapes are those of fit_parametric.py (storey bands and street storey on outlines cut from the survey). New here:
  - every triangle belongs to a part with a kind, a building and a source (part_kit.py); a triangle without a name stops the build;
  - what sticks out of the walls is read from the survey, named and built as that thing (read_parts.py): canopies, rain awnings, balconies,
    bay windows, hanging signs, fins. What cannot be named is listed and not built;
  - windows, and what the owners have put up beside them, at the rates noted for each building in tools/source/city/parts/<block>.json;
  - signboards, shop awnings, shop piers and stair doors from the marks; roofs with coping, railings, sheet roofs, tanks;
  - every shop front, name, sign, ad and awning flap is a slot with its corner, size and direction;
  - every part has an address in a family tree, building / front / floor / bay / part / part of that part (part_kit.family; part_kit.pick finds by address);
  - a front may be written as cuts with fixed and stretching sizes (part_kit.cut; shared ones in tools/source/city/parts/cuts.json).

usage: .venv-city/bin/python tools/city/prototypes/build_parts.py <block> --out DIR
writes <block>.glb and <block>_shells.json (for the capture scripts), <block>_parts.json, <block>_slots.json, <block>_view.npz (for the report)
Nothing in the game is changed."""
import argparse
import json
import math
import multiprocessing
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, shape

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import build_v4_lod_pilot as P  # noqa: E402
import fit_parametric as F  # noqa: E402
import part_kit as K  # noqa: E402
import read_parts as R  # noqa: E402
import street_level as SL  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

B, I, UP, rgb = F.B, F.integrity, P.Y_AXIS, P.hex_to_rgb_lin
HIGH = 12.0          # m above the street: flat boards higher up are not taken for signs


def flat(mb, kind, source, bid, mat, g, y, c, up=True, **more):
    if not g.is_empty:
        with mb.part(kind, source, bid, area=round(float(g.area), 1), **more):
            F.flat(mb, mat, g, y, c, up)


def quad_at(p, w0=0.0):
    """The plan of a thing in front of a wall: from w0 to its depth."""
    return Polygon([(p["o"] + p["right"] * u + p["n"] * d)[[0, 2]] for u, d in ((p["u0"], w0), (p["u1"], w0), (p["u1"], p["d1"]), (p["u0"], p["d1"]))])


# ---------------------------------------------------------------- 1. what sticks out
def build_projection(mb, bid, p, c, ev, adds, ground):
    """One thing of the survey as the part it is. Returns False where it has no name."""
    k, u0, u1, y0, y1, d1 = p["kind"], p["u0"], p["u1"], p["y0"], p["y1"], p["d1"]
    at = lambda u, y, d: p["o"] + p["right"] * u + UP * y + p["n"] * d
    foot = lambda d: [at(u0, 0, 0)[[0, 2]], at(u1, 0, 0)[[0, 2]], at(u1, 0, d)[[0, 2]], at(u0, 0, d)[[0, 2]]]
    size = {"w": round(u1 - u0, 2), "h": round(y1 - y0, 2), "d": round(d1, 2), "at": mb.span(bid, mb.side, at(u0, 0, 0), at(u1, 0, 0))}
    if k == "sheet awning":
        back = max(0.0, d1 + p["tilt"] * (y1 - y0) if p["tilt"] < 0 else 0.0) if p["d0"] < 0.6 else 0.0
        cs = ev["awning_colours"]
        with mb.part("sheet awning", "survey", bid, over="wall", **size):
            K.corrugated(mb, at, u0, u1, y0, y1, min(back, 0.3), d1, rgb(cs[int(y0 * 7) % len(cs)]))
        adds.append((y0 - 0.3, y1, quad_at(p)))
    elif k in ("slab canopy", "slab lip"):
        lip = k == "slab lip"
        with mb.part("hood" if lip else "canopy", "survey", bid, **size):
            K.slab(mb, foot(d1), y0, y1, c["trim"] if lip or y0 > ground + 9 else P.tint(c["trim"], 0.95), max(0.0, min(-p["tilt"], 0.2)) * d1 if not lip else 0.0)
        adds.append((y0, y1, quad_at(p)))
    elif k == "balcony":
        with mb.part("balcony", "survey", bid, **size):
            K.slab(mb, foot(d1), y0, y0 + 0.14, c["trim"])
            K.rail(mb, foot(d1 - 0.04)[3], foot(d1 - 0.04)[2], y0 + 0.14, min(y1, y0 + 1.3), K.WHITE, 0.28, 1.8)
            for a, b in ((0, 3), (1, 2)):
                K.rail(mb, foot(d1 - 0.04)[a], foot(d1 - 0.04)[b], y0 + 0.14, min(y1, y0 + 1.3), K.WHITE, 0.28, 1.8)
        adds.append((y0, y0 + 0.14, quad_at(p)))
    elif k == "fin" and ev.get("fins") == "sign frame":                        # the notes: these uprights are steel, two rails with a zigzag between them
        with mb.part("sign frame", "survey", bid, **size):
            u, back, n_ = (u0 + u1) / 2, max(p["d0"], 0.06), max(2, round((y1 - y0) / 0.6))
            for d in (back, d1):
                mb.bar("V4Frame", at(u, y0, d), at(u, y1, d), 0.07, K.IRON)
            for i in range(n_):
                a, e = (back, d1) if i % 2 else (d1, back)
                mb.bar("V4Frame", at(u, y0 + (y1 - y0) * i / n_, a), at(u, y0 + (y1 - y0) * (i + 1) / n_, e), 0.045, K.IRON)
            for y in (y0 + 0.15, y1 - 0.15):
                mb.bar("V4Frame", at(u, y, 0), at(u, y, d1), 0.05, K.IRON)
        adds.append((y0, y1, quad_at(p)))
    elif k == "fin":
        with mb.part("fin", "survey", bid, **size):
            mb.add_box("V4Trim", p["o"], p["right"], p["n"], UP, u0, u1, y0, y1, p["d0"] if p["d0"] > 0.5 else 0.0, d1, c["trim"], skip_back=False)
            if p["d0"] > 0.5:                                                  # it stands off the wall: on two arms
                for y in (y0 + 0.2, y1 - 0.2):
                    mb.bar("V4Frame", at((u0 + u1) / 2, y, 0), at((u0 + u1) / 2, y, p["d0"]), 0.06, K.STEEL)
        adds.append((y0, y1, quad_at(p)))
    elif k == "bay":
        return "bay"
    else:
        return False
    return True


def hanging_sign(mb, bid, side, p, slots, pavement):
    """A sign out over the street on two steel arms and a stay, with a slot on each face."""
    at = lambda u, y, d: p["o"] + p["right"] * u + UP * y + p["n"] * d
    u, t = (p["u0"] + p["u1"]) / 2, max(0.14, min(0.3, p["u1"] - p["u0"]))
    y0, y1, a, e = p["y0"], p["y1"], max(p["d0"], 0.12), p["d1"]
    with mb.part("hanging sign", "survey", bid, **({"side": side.split(":")[-1][0], "at": mb.span(bid, side.split(":")[-1][0], at(u, 0, 0))} if ":" in side else {}), w=round(e - a, 2), h=round(y1 - y0, 2), d=round(t, 2)) as me:
        mb.add_box("V4Trim", p["o"], p["right"], p["n"], UP, u - t / 2, u + t / 2, y0, y1, a, e, K.IRON, skip_back=False)
        for y in (y0 + 0.2, y1 - 0.2):
            mb.bar("V4Frame", at(u, y, 0), at(u, y, a), 0.07, K.STEEL)
        if e - a > 1.2:
            mb.bar("V4Frame", at(u, y1 + 0.8 * (e - a) * 0.5, 0), at(u, y1, a + 0.7 * (e - a)), 0.03, K.STEEL)
            mb.bar("V4Frame", at(u, y1, a + 0.7 * (e - a)), at(u, y1 - 0.05, a + 0.7 * (e - a)), 0.08, K.STEEL)
    for s in (1, -1):
        r = p["n"] * (1 if np.cross(p["n"], UP) @ (p["right"] * s) > 0 else -1)                    # to the right, as one reads this face
        o = at(u + s * (t / 2 + 0.012), y0, a if r @ p["n"] > 0 else e)
        slots.append({"building": bid, "side": side, "kind": "signs", "corner": o, "right": r, "normal": p["right"] * s, "w": e - a, "h": y1 - y0, "pavement": pavement, "source": "survey", "mount": "hanging", "body": me})


# ---------------------------------------------------------------- 2. walls
def pipes(mb, bid, a, c, n, L, y0, y1, left, storeys, want, adds, taken, floor, c_, fixed=()):
    """Drain pipes down a wall, between the windows. taken: [(u0, u1, y0, y1)] of the openings, measured from the left end of the side."""
    e = K.F.v3((c - a) / L)
    o, N = F.v3(a), F.v3(n)
    at = lambda u, y, d: o + e * u + UP * y + N * d
    mine = sorted((left - q1, left - q0) for q0, q1, p, q in taken if q > y0 and p < y1)
    full = [(left - q1, left - q0) for q0, q1, p, q in fixed if q > y0 and p < y1]
    free = [u for u in np.arange(0.18, L - 0.17, 0.08) if not any(p - 0.14 < u < q + 0.14 for p, q in mine) and not any(p - 0.08 < u < q + 0.08 for p, q in full)
            and not any(p0 < y1 and p1 > y0 and g.distance(Point((o + e * u + N * 0.1)[[0, 2]])) < 0.12 for p0, p1, g in adds)]
    got = 0
    near = lambda u: min((min(abs(u - p), abs(u - q)) for p, q in mine), default=9)
    used = []
    for u in sorted(free, key=lambda u: (round(near(u), 1), u)):
        if got >= want:
            break
        if any(abs(u - v) < 1.1 for v in used):
            continue
        side = min(((abs(u - p), p - u) for q in mine for p in q), default=(9, 0))[1]
        with mb.part("drain pipe", "photo model", bid, h=round(float(y1 - floor), 1)):
            K.drain(mb, at, u, max(floor, y0 - 30), y1, [s[0] for s in storeys] + [y0], 0.055, c_, side * 0.8 if 0 < abs(side) < 0.8 else 0.0)
        used.append(u)
        got += 1
    return got


def paint(tiers, storeys, colours):
    """Storeys painted by their owners: {side: {storey above the shops: colour}} as extra tiers."""
    tiers, storeys = list(tiers), list(storeys)
    for q in sorted({int(k) for v in colours.values() for k in v}):
        if q < len(storeys):
            y0, y1, ti = storeys[q]
            t = {k: dict(v) if isinstance(v, dict) and k in "NESW" else v for k, v in tiers[ti].items()}
            for side, v in colours.items():
                if str(q) in v:
                    t[side]["wall"] = v[str(q)]
            tiers.append(t)
            storeys[q] = (y0, y1, len(tiers) - 1)
    return tiers, storeys


# ---------------------------------------------------------------- 3. the street storey
def street_surfaces(mb, bid, bearing, plans, surfaces, source, upper=None, own_paint=None):
    """Name the triangles of one building's street storey. plans: its outlines [(y0, y1, outline)]; without them (kept as surveyed) by direction only.
    upper: colour of the floors above for a normal (x, z): what overhangs belongs to them and is painted like them."""
    foot = plans[0][2] if plans else None
    known = {}

    def label(t, n):
        c = t.mean(0)
        if abs(n[1]) > 0.5:
            return ("soffit" if n[1] < 0 else "ledge top"), 0
        if not plans:
            return "street wall", 0
        g = next((g for y0, y1, g in plans if y0 <= c[1] <= y1), plans[-1][2])
        q = Point((c - n * 0.05)[[0, 2]])
        for i, piece in enumerate(B.polys(g)):
            if piece.distance(q) < 0.02:
                if piece.area < 2.5 and len(B.polys(g)) > 1:
                    return "column", i
                break
        return ("street wall", 0) if foot.distance(q) < 0.02 else ("overhang", 0)
    out = []
    for name, p, n, uv, uv2, c, idx in surfaces:
        own, i = [], idx.reshape(-1)
        p, n, uv, uv2, c, idx = p[i], n[i], uv[i], uv2[i], np.array(c[i], float), np.arange(len(i))
        for t in idx.reshape(-1, 3):
            key = label(p[t].astype(float), n[t[0]].astype(float))
            key = (*key, F.side_name(n[t[0]][[0, 2]].astype(float), bearing) if key[0] in ("street wall", "overhang") else None)
            if key not in known:
                known[key] = mb.new(key[0], bid, source, **({"side": key[2]} if key[2] else {}))
            own.append(known[key])
            if own_paint and key[0] == "street wall" and own_paint(n[t[0]][[0, 2]]):
                c[t, :3] = rgb(own_paint(n[t[0]][[0, 2]]))
            if upper and key[0] in ("overhang", "soffit"):
                c[t, :3] = upper(n[t[0]][[0, 2]]) if key[0] == "overhang" else P.tint(upper(np.array([0.0, 1.0])), 0.62)
        out.append((name, p, n, uv, uv2, c, idx, np.array(own)))
    return out


def apart(awnings, near):
    """Each awning only as long as the wall behind it, and two that meet at a corner cut back until they are clear of each other."""
    out = []
    for f, u0, u1, y0, y1, z, *more in awnings:
        T = near[np.linalg.norm(near.mean(1) - (f["o"] + f["right"] * (u0 + u1) / 2), axis=1) < (u1 - u0) / 2 + 12]
        us = np.arange(u0, u1 + 1e-6, 0.1)
        back = np.array([any(I.cast(T, f["o"] + f["right"] * u + UP * h + f["n"] * (z + 0.3), -f["n"])[0] < 0.6 for h in (y1 - 0.08, y1 - 0.4)) for u in us])
        if back.any():
            u0, u1 = us[back.argmax()], us[len(us) - 1 - back[::-1].argmax()]
            on = lambda u: any(I.cast(T, f["o"] + f["right"] * u + UP * (y1 - 0.4) + f["n"] * (z + e), -f["n"])[0] < e + 0.4 for e in (0.2, 0.6))
            while u1 - u0 > 1 and not on(u0 - 0.35):                           # it ends a little before the corner of the house
                u0 += 0.05
            while u1 - u0 > 1 and not on(u1 + 0.35):
                u1 -= 0.05
        out.append([f, float(u0), float(u1), y0, y1, z, *more])

    def plan(q):
        f, u0, u1, _, _, z, d = q[:7]
        return Polygon([(f["o"] + f["right"] * u + f["n"] * (z + e))[[0, 2]] for u, e in ((u0, 0), (u1, 0), (u1, d + 0.05), (u0, d + 0.05))])
    for i, a in enumerate(out):
        for b in out[:i]:
            if a[0]["id"] == b[0]["id"] or a[0]["o"][1] + a[3] > b[0]["o"][1] + b[4] or a[0]["o"][1] + a[4] < b[0]["o"][1] + b[3]:
                continue
            k = 0
            while (x := plan(a).buffer(0.05).intersection(plan(b))).area > 1e-4 and k < 40:
                q = (a, b)[k % 2]                                              # both give way, turn about
                u = (np.array([x.centroid.x, 0, x.centroid.y]) - q[0]["o"]) @ q[0]["right"]
                if q[2] - q[1] > 1.0:
                    end = 1 if u < (q[1] + q[2]) / 2 else 2
                    q[end] += 0.1 if end == 1 else -0.1
                k += 1
    return out


def street_kit(mb, block, near, facts, slots):
    """What belongs to the shops and is no artwork: boxes behind the names and signs, awnings, the piers between shops, the frames of the stair doors.
    near: every triangle built so far. facts: {building: (ground colour, trim colour, evidence)}."""
    st, u_, y_ = 0.05, -0.5, -1.0
    awnings, done = [], []
    on = lambda f, u0, u1: {"side": f["id"].split(":")[-1][0], "at": mb.span(f["building"], f["id"].split(":")[-1][0], f["o"] + f["right"] * u0, f["o"] + f["right"] * u1)}
    for f in I.frames(block):
        bid = f["building"]
        if bid not in facts or not f["marks"]:
            continue
        ground, trim, ev, T = facts[bid]
        o, r, n, w = f["o"], f["right"], f["n"], f["w"]
        at = lambda u, y, d: o + r * u + UP * y + n * d
        T0 = near[np.linalg.norm(near.mean(1) - (o + r * w / 2), axis=1) < w / 2 + 25]
        Z = I.depth_map(T0, o, r, n, (u_, w + 0.5), (y_, 14.0), near=6.0)      # what is built
        S = I.depth_map(T, o, r, n, (u_, w + 0.5), (y_, 14.0), near=6.0)       # what the survey has
        cut = lambda D, u0, u1, y0, y1: (lambda q: q[np.isfinite(q) & (q > -3.6)])(D[max(0, int((y0 - y_) / st)):int((y1 - y_) / st), max(0, int((u0 - u_) / st)):int((u1 - u_) / st)])
        wall = lambda *q: float(np.median(d)) if len(d := cut(Z, *q)) else 0.0
        deep = lambda q, z: float(np.quantile(d, 0.9)) - z if len(d := cut(S, *q)) else 0.0
        shops = sorted(m[1:] for m in f["marks"] if m[0] in ("shopfronts", "doors") and m[3] < 1)
        for kind, u0, u1, y0, y1 in f["marks"]:
            q = (u0, u1, y0, y1)
            if kind in ("shop name", "signs", "building name", "ads") and y0 > 1:
                z = wall(*q)
                front = [v for v in cut(Z, *q) if v > z + 0.15]                # a canopy runs through its place: the sign sits on the face of the canopy
                if len(front) > 0.15 * len(cut(Z, *q)):
                    z = float(np.quantile(front, 0.98)) + 0.02
                d = deep(q, z)
                seen = 0.08 < d < 0.6
                d = d if seen else 0.16
                with mb.part("sign box", "survey" if seen else "rule", bid, artwork=kind, **on(f, u0, u1), w=round(u1 - u0, 2), h=round(y1 - y0, 2), d=round(d, 2)):
                    mb.add_box("V4Fascia", o, r, n, UP, u0, u1, y0, y1, z - 0.02, z + d, P.tint(trim, 0.7), skip_back=True)
                done.append((bid, kind, round(d, 2), seen))
            elif kind == "awnings":
                y0 = max(y0, 2.2)                                              # people walk under it: the photos show some hanging lower
                y1 = max(y1, y0 + 0.6)
                z = wall(u0, u1, y1 - 0.3, y1 + 0.1)
                d = deep(q, z)
                measured = 0.35 < d < 2.6
                d = d if measured else 1.0
                row = Z[int((y0 - y_) / st):int((y1 - y_) / st), max(0, int((u0 - u_) / st)):int((u1 - u_) / st)]
                free = [i for i, v in enumerate(~(np.where(np.isfinite(row), row, -9) > z + 0.25).any(0)) if v]      # a wall that comes forward at one end
                if len(free) > 12:
                    u0, u1 = u0 + free[0] * st + (0.05 if free[0] else 0), u0 + (free[-1] + 1) * st - (0.05 if free[-1] < row.shape[1] - 1 else 0)
                h = (y0 + y1) / 2
                hit = lambda u: (t := I.cast(T0, at(u, h, z + 0.05), n)[0]) < d
                while u1 - u0 > 1 and hit(u0):                                 # another wall crosses its end
                    u0 += 0.1
                while u1 - u0 > 1 and hit(u1):
                    u1 -= 0.1
                for q_ in (0.4 * d, 0.9 * d):                                  # or stands in its way further along
                    t = I.cast(T0, at((u0 + u1) / 2, h, z + q_), r)[0]
                    u1 = min(u1, (u0 + u1) / 2 + t - 0.05) if t < (u1 - u0) / 2 else u1
                    t = I.cast(T0, at((u0 + u1) / 2, h, z + q_), -r)[0]
                    u0 = max(u0, (u0 + u1) / 2 - t + 0.05) if t < (u1 - u0) / 2 else u0
                awnings.append((f, u0, u1, y0, y1, z, d, measured, ev))
        doors = {v for m in f["marks"] if m[0] == "doors" and m[3] < 1 and m[2] - m[1] < 2 for v in m[1:3]}
        for (_, b0, _, t0), (c0, _, _, t1) in zip(shops, shops[1:]):            # the strips of wall between two shops
            gap = c0 - b0
            if 0.14 < gap < 1.6:
                p, q = b0 + 0.03 + 0.06 * (b0 in doors), c0 - 0.03 - 0.06 * (c0 in doors)      # beside the frame of a stair door
                if q - p < 0.06:
                    continue
                top = min(t0, t1) + 0.05
                z = wall(p, q, 0.6, top - 0.2)
                with mb.part("shop pier", "rule", bid, side=on(f, p, q)["side"], w=round(q - p, 2), h=round(top, 2)):
                    mb.add_box("V4Trim", o, r, n, UP, p, q, -0.4, top, z - 0.02, z + 0.07, P.tint(ground, 1.12))
                    mb.add_box("V4Trim", o, r, n, UP, p - 0.02, q + 0.02, -0.38, 0.35, z, z + 0.1, P.tint(ground, 0.8))
        for kind, u0, u1, y0, y1 in f["marks"]:
            if kind == "doors" and y0 < 1 and u1 - u0 < 2:
                z = wall(u0, u1, 0.6, y1 - 0.2)
                with mb.part("door surround", "rule", bid, **on(f, u0, u1), w=round(u1 - u0, 2), h=round(y1, 2)):
                    for p, q, a, b in ((u0 - 0.07, u0, -0.3, y1), (u1, u1 + 0.07, -0.3, y1), (u0 - 0.07, u1 + 0.07, y1, y1 + 0.08)):
                        if p > 0 and q < w:
                            mb.add_box("V4Frame", o, r, n, UP, p, q, a, b, z - 0.02, z + 0.06, K.STEEL)
    awnings = apart(awnings, near)
    for f, u0, u1, y0, y1, z, d, measured, ev in awnings:
        o, r, n = f["o"], f["right"], f["n"]
        at = lambda u, y, q: o + r * u + UP * y + n * (z + q)
        flap = min(0.32, 0.45 * (y1 - y0))
        cs = ev.get("cloth", {}).get(f["id"])
        c = rgb(cs) if cs else rgb("#7f8784")
        with mb.part("canvas awning", "photo model", f["building"], artwork="awnings", **on(f, u0, u1), w=round(u1 - u0, 2), d=round(d, 2), depth_from="survey" if measured else "rule", colour_from="photo model" if cs else "unknown") as me:
            mb.sheet("V4Awning", at(u0, y0 + flap, d), at(u1, y0 + flap, d), at(u1, y1, 0.02), at(u0, y1, 0.02), c)
            mb.sheet("V4Awning", at(u0, y0, d + 0.02), at(u1, y0, d + 0.02), at(u1, y0 + flap, d), at(u0, y0 + flap, d), P.tint(c, 0.85))
            for u, e in ((u0, 0.06), (u1, -0.06)):                             # the side cloth closes the ends; the arm runs just inside it
                mb.bar("V4Frame", at(u + e, y1 - 0.12, 0.02), at(u + e, y0 + flap - 0.04, d - 0.03), 0.035, K.STEEL)
                m = np.cross(at(u, y1, 0) - at(u, y0, 0), n)
                q = [at(u, y0 + flap, d), at(u, y0 + flap, 0.02), at(u, y1, 0.02)]
                mb.add_tri("V4Awning", *q, P.tint(c, 0.8), m)
                mb.add_tri("V4Awning", *q, P.tint(c, 0.6), -m)
        slots.append({"building": f["building"], "side": f["id"], "kind": "awnings", "corner": at(u0 + 0.05, y0 + 0.03, d + 0.035), "right": r, "normal": n, "w": u1 - u0 - 0.1, "h": flap - 0.06, "pavement": float(o[1]), "source": "photo model", "mount": "awning flap", "body": me})
    return done, [(f["id"], round(u0, 1), round(u1, 1), round(d, 2), m) for f, u0, u1, _, _, _, d, m, _ in awnings]


# ---------------------------------------------------------------- 4. roofs
def clear_rails(rails, bs, given):
    """Railings read off the photographs, without the stretches that belong to a balcony or would run through a wall."""
    out = []
    for a, c, y0, y1 in rails:
        line = LineString([a, c])
        if any(abs(y - y0) < 1.6 and line.intersection(g.buffer(0.3)).length > 0.5 * line.length for y, g in given):
            continue
        solid = shapely.union_all([p for q0, q1, p in bs if q0 < y1 - 0.2 and q1 > y0 + 0.45] or [Polygon()])
        for q in shapely.get_parts(line.difference(solid.buffer(0.06))):
            if q.length > 0.5:
                out.append((np.array(q.coords[0]), np.array(q.coords[-1]), y0, y1))
    return out


def roofs(mb, bid, bs, b, roof, colours, T, rails, ev, around, taken, lids):
    """Roof faces, parapets with coping or railings, the door of the stair house, and what stands or leans on the roof."""
    wall, trim, top = colours["wall"], colours["trim"], colours["roof"]
    lines = shapely.union_all([LineString([a, c]) for a, c, *_ in rails]) if rails else None
    for i, (y0, y1, p) in enumerate(bs):
        above = bs[i + 1][2] if i + 1 < len(bs) else Polygon()
        up, down = p.difference(above), above.difference(p)
        flat(mb, "roof" if abs(y1 - roof) < 0.1 else "terrace" if y1 < roof else "roof house", "survey", bid, "V4Roof", up, y1, top)
        flat(mb, "soffit", "survey", bid, "V4Wall", down, y1, P.tint(wall, 0.7), up=False)
        deck = F.opened(up, 0.75)
        if deck.area > 6 and y1 - b > 3:
            rim = F.opened(up.intersection(p.boundary.buffer(0.2, join_style=2)).intersection(deck.buffer(0.3, join_style=2)), 0.05)
            rim = shapely.set_precision(rim.difference(above.buffer(0.01)), 0.005)
            for q in B.polys(rim):
                if q.area <= 0.15:
                    continue
                open_ = lines is not None and lines.intersection(q.buffer(0.35)).length > 0.25 * q.area / 0.2
                high = 0.18 if open_ else F.PARAPET                            # a kerb under a railing, or a full parapet
                with mb.part("parapet", "rule", bid, h=high):
                    for a, c, n, *_ in F.sides(q):
                        F.quad_wall(mb, "V4Wall", a, c, y1, y1 + high, n, wall)
                if ev.get("parapet") == "ribs" and y1 < b + 16 and not open_:
                    with mb.part("ribbed cladding", "photo model", bid, h=high):
                        for a, c, n, *_ in F.sides(q):
                            L_, m_ = float(np.hypot(*(c - a))), (a + c) / 2 + n * 0.1
                            if L_ > 0.8 and not p.contains(Point(m_)):         # the outer face only
                                k_ = max(1, round(L_ / 0.32))
                                for i_ in range(k_):
                                    mb.add_box("V4Trim", F.v3(a), F.v3((c - a) / L_), F.v3(n), UP, L_ * i_ / k_, L_ * (i_ + 0.6) / k_, y1, y1 + high, 0.0, 0.07, rgb("#d6d5ce"), skip_back=True)
                with mb.part("coping", "rule", bid):
                    lid = shapely.set_precision(q.buffer(0.04, join_style=2).difference(above), 0.005)
                    for h_, g_ in lids:                                        # the coping of the next house at the same height
                        if abs(h_ - y1 - high) < 0.02 and g_.intersects(lid):
                            lid = lid.difference(g_.buffer(0.005, join_style=2))
                    lids.append((y1 + high, lid))
                    F.flat(mb, "V4Trim", lid, y1 + high + 0.06, trim)
                    F.flat(mb, "V4Trim", lid.difference(q), y1 + high, P.tint(trim, 0.6), up=False)
                    for a, c, n, *_ in F.sides(lid):
                        F.quad_wall(mb, "V4Trim", a, c, y1 + high, y1 + high + 0.06, n, trim)
    for a, c, y0, y1 in rails:
        deck = max((q for _, q, g in bs if abs(q - y0) < 1.3 and g.distance(Point((a + c) / 2)) < 0.3), default=y0)
        with mb.part("railing", "photo model", bid, w=round(float(np.hypot(*(c - a))), 2)):
            K.rail(mb, a, c, min(y0, deck + 0.24), max(y1, deck + 1.05), K.WHITE)
    mine = []
    for g, lean in R.leaning_roofs(T, bs, roof):
        base = max((q for _, q, h in bs if h.contains(Point(g[:, [0, 2]].mean(0))) and q < g[:, 1].min() + 0.4), default=None)
        if base is None or g[:, 1].min() - base > 4:
            continue
        cs = ev["awning_colours"]
        c = rgb(cs[0])
        hi = int(g[:, 1].argmax())
        g = np.roll(g, -hi, 0)
        if abs(g[1, 1] - g[0, 1]) > abs(g[3, 1] - g[0, 1]):
            g = g[[0, 3, 2, 1]]                                                # g[0]-g[1] is the high edge, g[3]-g[2] the low one
        plan = Polygon(g[:, [0, 2]]).convex_hull
        if any(p0 < g[:, 1].max() + 0.3 and p1 > g[:, 1].min() - 0.3 and plan.intersection(q_).area > 0.02 for p0, p1, q_ in taken):
            continue                                                           # a balcony or another sheet is there already
        taken.append((float(g[:, 1].min()) - 0.1, float(g[:, 1].max()) + 0.1, plan))
        mine.append((float(g[:, 1].min()), plan))
        with mb.part("sheet roof", "survey", bid, lean=round(lean, 2)):
            m = max(2, round(np.linalg.norm(g[1] - g[0]) / 0.3))
            for i in range(m):
                q = [g[3] + (g[2] - g[3]) * i / m, g[3] + (g[2] - g[3]) * (i + 1) / m, g[0] + (g[1] - g[0]) * (i + 1) / m, g[0] + (g[1] - g[0]) * i / m]
                mb.sheet("V4Awning", *(v + UP * 0.05 for v in q), P.tint(c, 1.05 if i % 2 else 0.88))
            for q in g:
                if q[1] - base > 0.02:
                    mb.bar("V4Frame", [q[0], base, q[2]], q + UP * 0.04, 0.06, K.STEEL)
    tanks = []
    for kind, c, s, hi in sorted(R.small_on_roof(T, bs), key=lambda t: -t[2][0] * t[2][2]):
        if kind == "satellite dish":
            with mb.part(kind, "survey", bid, w=round(float(max(s)), 1)):
                rad, y = min(1.2, max(s[0], s[2]) / 2), c[1]
                mb.tube("V4Frame", c, c + UP * (rad * 1.02), 0.07, K.STEEL)
                ax = np.array([0.35, 0.75, 0.55]) / np.linalg.norm([0.35, 0.75, 0.55])
                u = np.cross(ax, UP) / np.linalg.norm(np.cross(ax, UP))
                v = np.cross(ax, u)
                q = c + UP * rad
                ring = [q + (u * math.cos(t) + v * math.sin(t)) * rad + ax * rad * 0.35 for t in np.arange(14) * 2 * math.pi / 14]
                for i in range(14):
                    m = np.cross(ring[i] - q, ring[(i + 1) % 14] - q)
                    mb.add_tri("V4Trim", q, ring[i], ring[(i + 1) % 14], K.WHITE, m)
                    mb.add_tri("V4Trim", q, ring[i], ring[(i + 1) % 14], P.tint(K.WHITE, 0.7), -m)
                mb.bar("V4Frame", q, q + ax * rad * 0.8, 0.04, K.STEEL)
        else:
            plan = Point(c[0], c[2]).buffer(1).envelope.centroid.buffer(max(s[0], s[2]) / 2, cap_style=3)
            if any(p0 < hi and p1 > c[1] and q_.intersects(plan) for p0, p1, q_ in tanks):
                continue                                                       # part of a tank that is there already
            tanks.append((c[1], hi, plan))
            with mb.part("water tank", "survey", bid, h=round(float(s[1]), 1)):
                mb.add_box("V4Trim", c, (1, 0, 0), (0, 0, 1), UP, -s[0] / 2, s[0] / 2, 0.2, hi - c[1], -s[2] / 2, s[2] / 2, rgb("#a9aaa5"), skip_back=False)
                for x in (-s[0] / 2 + 0.08, s[0] / 2 - 0.2):
                    mb.add_box("V4Trim", c, (1, 0, 0), (0, 0, 1), UP, x, x + 0.12, 0, 0.2, -s[2] / 2, s[2] / 2, K.IRON, skip_back=False)
                mb.add_box("V4Trim", c, (1, 0, 0), (0, 0, 1), UP, -0.25, 0.25, hi - c[1], hi - c[1] + 0.08, -0.25, 0.25, K.IRON)
    for (_, deck, below), (y0, y1, p) in zip(bs, bs[1:]):                      # a door from the stair house to the roof
        if y0 < roof - 0.1 or y1 - y0 < 2.1:
            continue
        for q in B.polys(p):
            best = max(((float(np.hypot(*(c - a))), a, c, n) for a, c, n, *_ in F.sides(q)
                        if below.buffer(-1.0).contains(Point((a + c) / 2 + n * 0.6)) and not any(h_ < y0 + 2.4 and g_.buffer(0.1).intersects(LineString([a, c])) for h_, g_ in mine) and not around.hidden(bid, (a + c) / 2 + n, y0 + 1)), key=lambda s: s[0], default=None)
            if best and best[0] > 1.4:
                L, a, c, n = best
                e, o, m = F.v3((c - a) / L), F.v3(a), F.v3(n)
                u = min(L / 2, 1.0)
                with mb.part("roof door", "rule", bid):
                    mb.add_box("V4Frame", o, e, m, UP, u - 0.48, u + 0.48, y0, y0 + 2.08, 0, 0.04, K.STEEL)
                    mb.add_box("V4Accent", o, e, m, UP, u - 0.42, u + 0.42, y0 + 0.08, y0 + 2.02, 0, 0.06, rgb("#4f6b5e"))


def round_columns(bs):
    """Takes the small free-standing pieces that go up through two bands or more out of the outlines: [(centre, radius, foot, top)], and the outlines without them."""
    small = [(y0, y1, q) for y0, y1, p in bs for q in B.polys(p) if q.area < 5 and p.area > 60 and q.minimum_rotated_rectangle.area < 1.5 * q.area]
    out = []
    for y0, y1, q in small:
        c = q.centroid
        same = next((o for o in out if o[0].distance(c) < 0.5), None)
        if same:
            same[1].append(q.area)
            same[2], same[3] = min(same[2], y0), max(same[3], y1)
        else:
            out.append([c, [q.area], y0, y1])
    out = [(c, float(np.sqrt(np.median(a) / math.pi)), y0, y1) for c, a, y0, y1 in out if len(a) > 1 and y1 - y0 > 5]
    left = []
    for y0, y1, p in bs:
        for c, r, f, t in out:
            if p.area > 60 and f - 0.01 <= y0 and y1 <= t + 0.01:
                p = shapely.union_all([q for q in B.polys(p) if q.area >= 5 or q.centroid.distance(c) > 0.5])
        left.append((y0, y1, p))
    return out, left


def planted_edges(mb, bid, bs, ev, b, right, zero, bearing, columns=()):
    """Shrubs in a trough along the edge of a terrace: the edge is found on the outline below, looking from outside at every half metre."""
    set_ = []
    for side, u0, u1, h in ev.get("beds", []):
        low = min(bs, key=lambda q: abs(q[1] - b - h))
        r, y = right[side], low[1]
        walls = [(a, c, n) for a, c, n, *_ in F.sides(low[2]) if F.side_name(n, bearing) == side]
        above = shapely.union_all([p for y0, y1, p in bs if y0 < y + 2 and y1 > y + 0.1] or [Polygon()])
        pts = []
        for u in np.arange(u0 + 0.4, u1, 0.4):
            hits = []
            for a, c, n in walls:
                p, q = a @ r - zero[side], c @ r - zero[side]
                if min(p, q) <= u <= max(p, q) and abs(p - q) > 0.3:
                    x = a + (c - a) * (u - p) / (q - p)
                    hits.append((float(x @ n), x, n))
            if hits:
                _, x, n = max(hits, key=lambda k: k[0])                          # the outermost wall at this place
                if not above.buffer(0.75).contains(Point(x - n * 1.05)):
                    pts.append((x - n * 1.05, n))
        pts = [(q, n) for q, n in pts if all(c.distance(Point(q)) > 1.9 for c in columns) and all(np.hypot(*(q - x)) > 1.5 for x in set_)]
        if len(pts) < 2:
            continue
        set_ += [q for q, _ in pts]
        rnd = np.random.default_rng(int(P.seeded_val(f"{bid}:bed:{side}") * 1e9))
        runs = [[pts[0]]]
        for q in pts[1:]:
            if np.linalg.norm(q[0] - runs[-1][-1][0]) > 1.0 or q[1] @ runs[-1][-1][1] < 0.95:
                runs.append([])
            runs[-1].append(q)
        for run in runs:
            if len(run) > 4:
                with mb.part("planting", "photo model", bid, side=side, w=round(float(np.linalg.norm(run[-1][0] - run[0][0])), 2)):
                    K.hedge(mb, [np.array([x[0], y - 0.02, x[1]]) for x, _ in run], F.v3(run[0][1]), 2.0, 0.7, rnd)


def cells_for(ev, side, a, c, n, L, left, y0, y1, b, planes, lines):
    """The pieces of ev["split"] that fall on this wall, in its own measures. Each note says where (u: metres from the left end of the front, y: metres above
    the base or the name of a line; null: as far as the wall goes) and how that rectangle is cut (part_kit.cut).
    planes: {side: how far out its outermost wall is}. lines: {name: height} of this building."""
    front = float(((a + c) / 2) @ n) > planes[side] - 4.0
    out = []
    for f in ev.get("split", {}).get(side, []):
        if f.get("plane", "front") != "any" and (f.get("plane", "front") == "front") != front:
            continue
        x0, x1 = (e if v is None else v for v, e in zip(f["u"], (left - L, left)))
        h0, h1 = (e - b if v is None else lines[v] - b if isinstance(v, str) else v for v, e in zip(f["y"], (y0, y1)))
        out += [(left - r, left - q, b + p, b + t, name) for q, r, p, t, name in K.cut(f["cut"], x0, x1, h0, h1) if min(left - q, L) - max(left - r, 0) > 0.4 and min(b + t, y1) - max(b + p, y0) > 0.35]
    return out


# ---------------------------------------------------------------- 5. the block
def build(block, out):
    K.install()
    spec = json.loads((F.ROOT / f"tools/source/city/parametric/{block}.json").read_text())
    known = F.ROOT / f"tools/source/city/parts/{block}.json"
    known = json.loads(known.read_text())["buildings"] if known.exists() else {}
    shared = json.loads((F.ROOT / "tools/source/city/parts/cuts.json").read_text())
    K.CUTS.update(shared["cuts"])
    K.STOREYS.update(shared["storeys"])
    man = B.placements.manifest(block)
    centre, gf, rows = np.array(man["center"], float), GroundFacts(), man["buildings"]
    with multiprocessing.get_context("fork").Pool(6) as pool:
        done = pool.map(F.fit, [*rows, *F.neighbours(block)], chunksize=1)
    fitted, base, extras = ({d[0]: d[i] for d in done} for i in (1, 2, 3))
    lean = {d[0]: d[4] for d in done if d[4]}
    around = F.Around(fitted, lean)
    level, own, M = F.street_storey(block, rows)
    for bid, ev in known.items():
        if bid in level and "street" in ev:
            level[bid] = base[bid] + ev["street"]
    own, _ = SL.clear_shop_walls(M, own, rows, block)
    own, flat_ = SL.flat_fronts(M, own, rows, block, gf, level)
    keep = set(json.loads((F.ROOT / "tools/source/city/landmarks.json").read_text())["models"]) | set(spec.get("keep", []))
    for bid in keep:
        level.pop(bid, None)
    parts_, plans = F.template_parts, {}
    F.template_parts = lambda g, top, joined: only_joined(parts_, g, top, joined)
    own, tops, _, kept = F.template_storey(M, own, rows, level, gf, {k: F.floor_plan(v, level.get(k, base[k] + 5)) for k, v in fitted.items()}, plans)
    F.template_parts = parts_
    own, _ = SL.clear_bumps(M, own, rows, block, level, kept)
    try:
        from describe_facades import photo_model
    except ImportError:
        photo_model = lambda r: None
    mb, slots, unnamed, facts, notes, finishes = K.Ledger(F.MATS), [], [], {}, {}, {}
    sides_of = {}
    for f in I.frames(block):
        sides_of.setdefault(f["building"], []).append(f)
    loose = []                                                                 # surfaces with the street storey's own material
    taken_, lids = [], []                                                      # balconies and sheet roofs of the whole block, and the copings: neighbours keep clear of each other
    for k, r in enumerate(rows):
        bid, s = r["id"], spec["buildings"][r["id"]]
        bs, b = list(fitted[bid]), base[bid]
        if bid in I.not_buildings():
            fp = [shape(q["footprint_geometry"]).buffer(0) for q in rows if q["id"] != bid]
            with mb.part("pergola", "photo model", bid):
                SL.pergola(mb, r, *B.load(r), fp, gf, rgb)
            level[bid] = -1e9
            continue
        if bid in keep or s["tiers"][-1]["y"][1] < 3:
            level[bid] = 1e9
            notes[bid] = "kept as it is in the game"
            continue
        T = B.load(r)[0].astype(float)
        ev = {"ac": 0.0, "awning": 0.0, "racks": 0.0, "laundry": 0.0, "rack_colour": "#7d807f", "awning_colours": ["#7f8784"]} | known.get(bid, {})
        finishes[bid] = finish(json.dumps(s) + ev.get("see", ""))
        # --- the storeys above the street, as in fit_parametric.build
        ring = np.array(bs[0][2].convex_hull.buffer(0.4).exterior.segmentize(2).coords)
        g = np.asarray(gf.height(ring[:, 0], ring[:, 1]), float)
        g = g[np.isfinite(g)]
        gmin, gmax = (float(g.min()), float(np.median(g))) if len(g) else (b, b)
        raised = not len(g) or b > float(g.max()) + 2.5
        foot = b - 0.2 if raised else min(b, gmin) - 0.3
        bs[0] = (foot, bs[0][1], bs[0][2])
        cut = level.get(bid)
        while cut is not None and len(bs) > 1 and bs[-1][0] < cut + 1 and bs[-1][1] - bs[-1][0] < 2.2 and bs[-1][2].area < 0.4 * bs[-2][2].area:
            bs.pop()
        if cut is not None and bid in tops and not raised and cut > bs[-1][1] - 1.5:
            low = [y1 for (_, y1, p), (*_, q) in zip(bs, bs[1:]) if q.area < 0.8 * p.area and y1 > b + 2.5]
            cut = level[bid] = min([cut, *low, bs[-1][1]]) - 0.1
        elif cut is not None and raised or cut is not None and cut > bs[-1][1] - 1.5:
            cut = level[bid] = None if raised else 1e9
        if cut == 1e9:
            notes[bid] = "hardly more than one storey: kept as it is in the game"
            continue
        bays = [x for x in extras[bid] if x[3] == "bay"]
        if cut is None:
            level.pop(bid, None)
        else:
            for y0, y1, *_ in sorted(extras[bid], key=lambda x: x[0]):
                if y0 - 0.05 < cut < y1 + 0.02:
                    cut = y1 + 0.02
            level[bid] = foot = cut
            bs = [(max(y0, cut), y1, p) for y0, y1, p in bs if y1 > cut + 0.02]
            bays = [x for x in bays if x[0] > cut]
            if len(bs) > 1 and bs[0][1] - bs[0][0] < 0.5:
                bs[:2] = [(bs[0][0], bs[1][1], bs[1][2])]
        alone = F.held([tops[bid], *(p for *_, p in bs)])[1:] if cut is not None and bid in tops else F.held([p for *_, p in bs])
        bs = [(y0, y1, p) for (y0, y1, _), p in zip(bs, alone) if not p.is_empty] or bs
        pillars = []
        if ev.get("columns") == "round":
            pillars, bs = round_columns(bs)
        for x, z in ev.get("clump", []):
            bs = [(y0, y1, shapely.union_all([q for q in B.polys(p) if q.area > 60 or q.distance(Point(x, z)) > 0.5])) for y0, y1, p in bs]
        gr, tiers = s["ground"], F.spec_tiers(s, bs[-1][1] - b, "fitted")
        for t in tiers:                                                        # the pilot's templates have no parts: glass fronts instead
            for side in "NESW":
                if t[side]["use"] and t[side]["use"] not in F.NEW:
                    t[side]["use"] = "curtain"
        gtop = cut if cut is not None else b + (gr.get("y0") or 0.0) + gr["h"] if gr["h"] else foot
        roof = max(y1 for _, y1, g_ in bs if g_.area > 0.3 * max(q.area for *_, q in bs))
        colours = {"ground": rgb(gr["wall"]), "roof": rgb(s.get("roof", "#9a978f")), "wall": rgb(tiers[-1]["wall"]), "trim": rgb(tiers[-1]["trim"])}
        right = {q: np.array([math.cos(math.radians(v)), math.sin(math.radians(v))]) * -1 for q, v in s["bearing"].items()}
        pts = np.vstack([np.array(q.exterior.coords) for *_, g_ in bs[:max(1, len(bs) // 2 + 1)] for q in B.polys(g_)])
        zero = {q: (pts @ v).min() for q, v in right.items()}
        mb.rulers[bid] = right, zero
        off, boards = [], []                                                   # where flat signs and shop awnings will be
        for f in sides_of.get(bid, []):
            for kind, u0, u1, y0, y1 in f["marks"]:
                if kind in ("shop name", "signs", "building name", "ads", "awnings") and y0 > 1:
                    at = lambda u, y, d: f["o"] + f["right"] * u + UP * y + f["n"] * d
                    t = [I.cast(T, at(u0 + (u1 - u0) * k, y0 + (y1 - y0) * h, 9.0), -f["n"])[0] for k in (0.15, 0.5, 0.85) for h in (0.3, 0.7)]
                    t = [9.0 - v for v in t if v < 12.6]           # upper storeys may stand metres in front of the shops
                    z = float(np.median(t)) if t else 0.0
                    q = Polygon([at(u, 0, z + d)[[0, 2]] for u, d in ((u0, -0.6), (u1, -0.6), (u1, 0.9), (u0, 0.9))])
                    off.append((f["o"][1] + y0, f["o"][1] + y1 + (0.15 if kind == "awnings" else 0.0), q))
                    if kind != "awnings":
                        boards.append(off[-1])
        # --- what sticks out
        shop_sign = lambda y0, y1, q: y1 < (b if raised else gmax) + 6.5 and any(min(y1, h1) - max(y0, h0) > 0.3 * (y1 - y0) and g_.intersects(q) for h0, h1, g_ in boards)
        bays = [x for x in bays if not shop_sign(*x[:3])]                      # a box behind a shop's sign is the sign's own box, not a bay window
        balconies, bays = real_balconies(bays, bs, b, s, right, zero)
        shell = [(y0, min(y1, cut), p) for y0, y1, p in plans.get(bid, []) if cut is not None and y0 < cut] + bs
        street = lambda x, z: next((v for v in [float(np.asarray(gf.height(np.array([x]), np.array([z])), float)[0])] if np.isfinite(v)), gmax) if not raised else b
        found = R.projections(T, shell, F.sides, street)
        adds, seen, still = [(y0, y1, q) for y0, y1, q, _ in bays] + [(y0, y0 + 0.14, q) for y0, _, q, _ in balconies], Counter(), []
        for y0, y1, q, text in balconies:
            balcony_box(mb, bid, bs, y0, y1, q, colours["trim"], "metal" in text, s["bearing"])
        once, signs_up, given = [], [], [(q[0], q[2]) for q in balconies]                # given: every balcony of the survey, however it was found
        for p in sorted(found, key=lambda p: p["kind"] == "fin"):
            q = quad_at(p)
            what = p["kind"]
            if what == "fin" and any(p["y0"] < y + 1.6 and p["y1"] > y - 0.3 and g_.buffer(0.05).intersects(q) for y, g_ in given):
                seen["side of a balcony"] += 1
                continue
            if what == "fin":                                                  # it ends above a sign that hangs under it
                low = [t["y1"] for t in signs_up if quad_at(t).buffer(0.1).intersects(q) and t["y0"] < p["y0"] < t["y1"] + 0.05]
                p = p | {"y0": max([p["y0"], *(v + 0.03 for v in low)])}
            if any(y0 < p["y1"] and y1 > p["y0"] and q.intersection(g_).area > 0.4 * q.area for y0, y1, g_ in [x[:3] for x in bays + balconies]):
                continue                                                       # a bay window that is known already
            high = p["y0"] - (b if raised else gmax)
            if what == "hanging sign" and any(g_.intersection(q).area > 0.6 * q.area for _, y1, g_ in shell if y1 < p["y0"] + 0.5):
                still.append({"building": bid, "read as": "something standing on a terrace", "w": round(p["u1"] - p["u0"], 2), "h": round(p["y1"] - p["y0"], 2), "out": round(p["d1"], 2), "above street": round(high, 1)})
                continue                                                       # it hangs over the building's own terrace, not over the street
            if what == "hanging sign" and not raised and high < 22 and p["d1"] < 5 and p["d0"] < 1.2:
                signs_up.append(p)
                continue
            if what == "sign board" and high < HIGH and not raised:
                seen["sign board (its mark has the box)"] += 1
                continue
            if what == "parapet":
                continue
            if any(what != w_ and min(p["y1"], h1) - max(p["y0"], h0) > 0.5 * min(p["y1"] - p["y0"], h1 - h0) and g_.intersection(q).area > 0.5 * min(g_.area, q.area) for w_, h0, h1, g_ in once):
                seen["the same thing found twice"] += 1
                continue
            if what == "sheet awning":
                off_the_corner(p, shell)
                taken_.append((p["y0"], p["y1"], quad_at(p)))
            mb.side = F.side_name(p["n"][[0, 2]], s["bearing"])
            done_ = build_projection(mb, bid, p, colours, ev, adds, b if raised else gmax)
            mb.side = None
            if done_ == "bay":
                box = quad_at(p)
                if shop_sign(p["y0"], p["y1"], box):
                    seen["box of a shop sign"] += 1
                    continue
                if box.area > 0.4 and p["y1"] - p["y0"] > 1.2:
                    bays.append((p["y0"], p["y1"], box, "bay"))
                    adds.append((p["y0"], p["y1"], box))
                    done_ = True
            if done_ is True:
                once.append((what, p["y0"], p["y1"], q))
                if what == "balcony":
                    given.append((p["y0"], quad_at(p)))
                seen[what] += 1
            else:
                still.append({"building": bid, "read as": what, "w": round(p["u1"] - p["u0"], 2), "h": round(p["y1"] - p["y0"], 2), "out": round(p["d1"], 2), "above street": round(high, 1)})
        unnamed += still
        for y, q, text in more_balconies(given, bs, b, s, right, zero, adds):
            balcony_box(mb, bid, bs, y, y + 1.3, q, colours["trim"], "metal" in text, s["bearing"], "photo model")
            given.append((y, q))
        adds += boards
        # --- walls
        st = F.storey_grid(bs, tiers, b, gtop, roof, [x[0] for x in sorted(extras[bid], key=lambda x: -x[2].area) if x[3] == "ledge" and x[2].area > 2 and x[0] > foot])
        tiers, st = paint(tiers, st, ev.get("paint", {}))
        up = [q for q in st if q[0] < roof - 0.1] or st[:1]                    # a low house may have only its shops and what stands on them
        while len(up) > 1 and up[0][1] - up[0][0] < 2.2:                       # a strip at the foot of the wall is no floor to count
            up.pop(0)
        mb.floors[bid] = [(-1e9, up[0][0], "street"), *((p, q, i + 1) for i, (p, q, _) in enumerate(up)), (up[-1][1], 1e9, "roof")]
        lines = {"street": foot, "roof": roof, "terrace": next((y1 for (_, y1, p), (*_, q) in zip(bs, bs[1:]) if q.area < 0.8 * p.area), roof)}
        walls = {}
        for y0, y1, p in bs:
            for a, c, n, o0, o1 in F.sides(p):
                key = (*a.round(2), *c.round(2))
                if key in walls and abs(walls[key][-1][1] - y0) < 1e-6:
                    q = walls[key][-1]
                    walls[key][-1] = (q[0], y1, q[2], q[3] and o0, q[4] and o1)
                else:
                    walls.setdefault(key, []).append((y0, y1, n, o0, o1))
        want, cond = dict(ev.get("pipes", {})), {q: list(v) for q, v in ev.get("condensers", {}).items()}
        fronts = {F.side_name(f["n"][[0, 2]], s["bearing"]) for f in sides_of.get(bid, []) if any(m[0] == "shopfronts" for m in f["marks"])}
        todo = sorted(((np.hypot(q[2] - q[0], q[3] - q[1]), q, w_) for q, ws in walls.items() for w_ in ws), key=lambda x: -x[0])
        frame = known.get(bid, {}).get("frame", "#c4c6c5")
        for c_, r_, f_, t_ in pillars:
            with mb.part("column", "survey", bid, w=round(2 * r_, 2), h=round(float(t_ - f_), 2)):
                mb.tube("V4Trim", (c_.x, f_ - 0.05, c_.y), (c_.x, t_ + 0.02, c_.y), r_, rgb("#cfcfca"), 16)
        planes = {}
        for L, key, (y0, y1, n, *_) in todo:
            q = F.side_name(n, s["bearing"])
            if L > 3 and y0 < b + 9:
                planes[q] = max(planes.get(q, -1e9), float(np.array(key[:2]) @ n))
        planes = {q: planes.get(q, -1e9) for q in "NESW"}
        for L, key, (y0, y1, n, o0, o1) in todo:
            a, c = np.array(key[:2]), np.array(key[2:])
            m = (a + c) / 2 + n * 3
            see = bool(int(gf.cls([m[0]], [m[1]])[0])) or not around.hidden(bid, m, y0 + 1)
            side = mb.side = F.side_name(n, s["bearing"])
            foot3 = np.array([a * (1 - f) + c * f + n for f in (0.05, 0.5, 0.95)])
            h = float(np.max(np.asarray(gf.height(foot3[:, 0], foot3[:, 1]), float)))
            floor = b + 1.5 if raised else h if np.isfinite(h) else y0
            left = float(a @ right[side] - zero[side])
            K.KitWall.NOW = ev | {"openings": [], "front": side in fronts, "one_frame": rgb(frame) if frame != "#c4c6c5" else None, "frame": K.WHITE, "left": left, "L": L,
                                      "ends": [o and not around.hidden(bid, q + n * 0.35 + d * 0.3, (y0 + y1) / 2) for o, q, d in ((o0, a, (a - c) / L), (o1, c, (c - a) / L))]}
            strip = Polygon([a + n * 0.03, c + n * 0.03, c + n * 0.4, a + n * 0.4])
            K.KitWall.NOW["balconies"], K.KitWall.NOW["off"], K.KitWall.NOW["note"] = given, off, ev.get("storeys", {}).get(side)
            K.KitWall.NOW["near"] = [(p0, p1, g_) for p0, p1, g_ in bs if p0 < y1 and p1 > y0 and g_.intersection(strip).area > 0.01]
            K.KitWall.NOW["near"] += [around.items[i][1:] for i in around.tree.query(strip, predicate="intersects") if around.items[i][0] != bid and around.items[i][1] < y1 and around.items[i][2] > y0]
            kind = "roof house" if y0 > roof - 0.1 else "wall"
            cells = cells_for(ev, side, a, c, n, L, left, y0, y1, b, planes, lines)
            with mb.part(kind, "survey", bid, side=side, w=round(float(L), 2), h=round(float(y1 - y0), 2)):
                if cells or ev.get("split_all"):
                    t = dict(tiers[st[min(range(len(st)), key=lambda i: abs((st[i][0] + st[i][1]) / 2 - (y0 + y1) / 2))][2]][side])
                    if ev.get("wall", {}).get(side) and y1 < b + 16:
                        t["wall"] = ev["wall"][side]
                    elif "wall_up" in ev:
                        t["wall"] = ev["wall_up"]
                    K.split_front(K.KitWall(F.Trim(mb, L, y0, y1, o0, o1), a, c, n, y0, y1, 1, t, f"{bid}:split:{((a + c) / 2).round(1)}", see, left), cells)
                else:
                    F.facade(mb, bid, a, c, n, y0, y1, o0, o1, b, tiers, y0, colours["ground"], around, see, st, side, left, floor, s["bearing"], adds)
            openings = K.KitWall.NOW["openings"]
            hid = around.hidden(bid, (a + c) / 2 + n * 0.7, (y0 + y1) / 2)
            if want.get(side) and L > 1.4 and y1 - y0 > 6 and not hid:
                down = y0
                if cut is not None and plans.get(bid) and np.isfinite(h) and side not in fronts and all(g_.boundary.distance(Point((a + c) / 2)) < 0.03 for *_, g_ in plans[bid][:1]):
                    down = h + 0.05                                            # the wall goes on down to the lane, and the pipe with it
                tone = (K.PVC, K.GREY, K.IRON)[int(P.seeded_val(f"{bid}:pipe") * 2.99)]
                want[side] -= pipes(mb, bid, a, c, n, L, y0, y1 - 0.1, left, [q for q in st if y0 <= q[0] < y1], want[side], adds, openings, down, tone, K.KitWall.NOW.get("fixed", ()))
            for q in list(cond.get(side, [])):
                full = [(left - q1, left - q0, p, t) for q0, q1, p, t in [*openings, *K.KitWall.NOW.get("fixed", ())]]
                spots = [(abs(du) + abs(dy), left - q[0] + du, b + q[1] + dy) for du in np.arange(-0.6, 0.61, 0.1) for dy in np.arange(-0.9, 0.91, 0.1)]
                spots = [(k, u, y) for k, u, y in spots if 0.5 < u < L - 0.5 and y0 < y - 0.4 and y + 0.7 < y1 and not any(p < u + 0.45 and t > u - 0.45 and h < y + 0.64 and z > y - 0.36 for p, t, h, z in full)]
                if spots:                                                      # the free place nearest to where the photograph shows it, at most an arm's length away
                    _, u, y = min(spots)
                    e = F.v3((c - a) / L)
                    with mb.part("condenser", "photo model", bid):
                        K.condenser(mb, F.v3(a), e, F.v3(n), u - 0.41, y)
                    K.KitWall.NOW.setdefault("fixed", []).append((left - u - 0.45, left - u + 0.45, y - 0.36, y + 0.62))
                    cond[side].remove(q)
        mb.side = None
        # --- the underside of the lowest storey, and the lid where the street storey is wider
        flat(mb, "soffit", "survey", bid, "V4Roof", bs[0][2], foot, colours["roof"], up=False)
        if cut is not None:
            fp = shape(r["footprint_geometry"]).buffer(0)
            lid = (tops[bid] if bid in tops else F.section(T, cut - 0.03, fp)).difference(bs[0][2])
            if bid not in tops and level.get(bid) is not None:
                lid = lid.difference(shapely.union_all([q["plan"] for q in flat_ if q["side"].startswith(bid)]))
            flat(mb, "ledge top", "survey", bid, "V4Trim", F.opened(F.area(lid), 0.02), cut, colours["ground"])
        rails = clear_rails(R.railings(r, bs, photo_model), bs, given)
        taken_ += [(y - 0.2, y + 1.4, g_) for y, g_ in given]
        roofs(mb, bid, bs, b, roof, colours, T, rails, ev, around, taken_, lids)
        planted_edges(mb, bid, bs, ev, b, right, zero, s["bearing"], [q[0] for q in pillars])
        for w in lean.get(bid, []):
            sloping(mb, bid, w, tiers, st, b, s, right, zero, ev, bs)
        for y0, y1, q, _ in bays:
            bay_box(mb, bid, bs, y0, y1, q, next((t for t in tiers if b + t["y"][0] <= (y0 + y1) / 2 < b + t["y"][1]), tiers[-1]), s["bearing"])
        # --- the street storey
        if level.get(bid) is not None:
            for surf in street_surfaces(mb, bid, s["bearing"], plans.get(bid), F.cut_below(block, M, own, rows, {bid: level[bid]}), "survey",
                                        lambda n: rgb(ev.get("wall", {}).get(F.side_name(n, s["bearing"])) or tiers[st[0][2]][F.side_name(n, s["bearing"])]["wall"]),
                                        lambda n: ev.get("wall", {}).get(F.side_name(n, s["bearing"]))):
                loose.append(surf)
                paint_ = [surf[5][np.repeat(surf[7], 3) == q, :3] for q in set(surf[7].tolist()) if mb.parts[q]["kind"] == "street wall"]
                if paint_:
                    colours["ground"] = tuple(np.median(np.concatenate(paint_), axis=0))
        for side, kind, p, q, h0, h1 in ev.get("places", []):                  # shops and signs seen in the photographs that the marks file does not have
            f = next(f for f in sides_of[bid] if f["id"].endswith(":" + side))
            z0 = float(f["o"][[0, 2]] @ right[side] - zero[side])
            sg = np.sign(f["right"][[0, 2]] @ right[side])
            k = abs(float(f["right"][[0, 2]] @ right[side]))
            u0, u1 = sorted(((p - z0) / (sg * k), (q - z0) / (sg * k)))
            u0, u1 = max(u0, 0.1), min(u1, f["w"] - 0.1)
            line = [f["o"] + f["right"] * u + f["n"] * e for u in np.linspace(u0, u1, 9) for e in (-0.6, 0.1, 0.5)]
            low = float(np.nanmin(np.asarray(gf.height(np.array([x[0] for x in line]), np.array([x[2] for x in line])), float)))
            bottom = low - 0.02 if h0 is None else b + h0
            slots.append({"building": bid, "side": f["id"], "kind": kind, "corner": np.array([*(f["o"] + f["right"] * u0 + f["n"] * 0.04)]) * [1, 0, 1] + UP * bottom, "right": f["right"], "normal": f["n"], "w": u1 - u0, "h": b + h1 - bottom,
                          "pavement": low, "source": "photo model", "mount": "flat on the front"})
        facts[bid] = (colours["ground"], colours["trim"], ev, T)
        notes[bid] = {"found": dict(seen), "signs up the wall": len(signs_up), "railings": len(rails), "pipes not placed": sum(max(0, v) for v in want.values()), "condensers not placed": sum(map(len, cond.values()))}
        facts[bid] += (signs_up,)
    # buildings kept from the game, whole
    for bid, y in level.items():
        if y == 1e9:
            loose += street_surfaces(mb, bid, spec["buildings"][bid]["bearing"], None, F.cut_below(block, M, own, rows, {bid: y}), "survey")
    pave = SL.paving(block, flat_, gf, rgb)
    if pave:
        k = mb.new("paving", rows[0]["id"], "rule")
        loose += [(*s_, np.full(len(s_[-1]) // 3, k)) for s_ in pave]
    # --- signs and shops
    solid = lambda: np.concatenate([np.array(p["pos"], float)[np.array(p["idx"]).reshape(-1, 3)] for p in mb.prims.values() if p["idx"]] + [s_[1][s_[6].reshape(-1, 3)].astype(float) for s_ in loose])
    boxes, awn = street_kit(mb, block, solid(), {k: v[:4] for k, v in facts.items()}, slots)
    print("awnings (side, from, to, depth, depth measured):", *awn, sep="\n  ")
    flaps = list(slots)
    real = SL.frames
    SL.frames = lambda q: [f | {"marks": [m for m in f["marks"] if m[0] != "awnings"]} for f in real(q)]
    panels, count = SL.todo_panels(block, solid(), rgb, gf, tops, slots)
    SL.frames = real
    hung = [q for q in slots[len(flaps):] if abs(q["normal"] @ np.array(next(f["n"] for f in I.frames(block) if f["id"] == q["side"]))) < 0.5]
    for q in hung:
        q["mount"], q["source"] = "hanging", "survey"
    near = solid()
    for q in hung:                                                             # an arm back to the wall for each, from the end nearer to it
        f = next(f for f in I.frames(block) if f["id"] == q["side"])
        ends = [q["corner"] + q["right"] * k for k in (0.02, q["w"] - 0.02)]
        e = min(ends, key=lambda e: e @ f["n"]) - q["normal"] * 0.06 + UP * (q["h"] * 0.8)
        t = I.cast(near, e, -f["n"])[0]
        if np.isfinite(t) and 0.02 < t < 1.5 and I.cast(near, e + f["n"], -f["n"])[0] > 0.99:      # not from inside a name board
            with mb.part("hanging sign", "rule", q["building"], what="arm") as q["arm"]:
                mb.bar("V4Frame", e, e - f["n"] * (t + 0.004), 0.05, K.STEEL)
    for bid, v in facts.items():
        for p in v[4]:
            f = min(sides_of.get(bid, []), key=lambda f: -(f["n"] @ p["n"]), default=None)
            if f and p["y0"] < f["o"][1] + 2.6:                                # low ones are street_level.py's, between the shops
                continue
            at = p["o"] + p["right"] * (p["u0"] + p["u1"]) / 2 + p["n"] * (p["d0"] + p["d1"]) / 2
            mine = [q for q in slots if f and q["side"] == f["id"] and q["kind"] in ("shopfronts", "shop name")]
            for q in mine:                                                     # in the middle of a shop, lower than its name: to the nearer end of the shop, where the gap between two shops is
                k = (at - q["corner"]) @ q["right"]
                over = [t["corner"][1] + t["h"] for t in mine if min((t["corner"] - q["corner"]) @ q["right"] + t["w"], q["w"]) - max((t["corner"] - q["corner"]) @ q["right"], 0) > 0.4 * q["w"]]
                if q["kind"] == "shopfronts" and 0.25 < k < q["w"] - 0.25 and p["y0"] < max(over):
                    move = (-k if k < q["w"] / 2 else q["w"] - k) * (q["right"] @ p["right"])
                    p, at = {**p, "u0": p["u0"] + move, "u1": p["u1"] + move}, at + p["right"] * move
                    break
            if any(q["building"] == bid and np.hypot(*(q["corner"] + q["right"] * q["w"] / 2 - at)[[0, 2]]) < 1.2 and q["corner"][1] < p["y1"] + 0.8 and q["corner"][1] + q["h"] > p["y0"] - 0.8 for q in hung):
                continue
            hanging_sign(mb, bid, f["id"] if f else bid, p, slots, float(f["o"][1]) if f else base[bid])
    order = slots
    for s_ in panels:
        if s_[0] != "TodoMark":                                                # the bodies and arms of the hanging signs: 12 triangles each
            mids = s_[1].reshape(-1, 36, 3).mean(1)
            ids = []
            for m in mids:
                q = min(hung, key=lambda q: np.linalg.norm(q["corner"] + q["right"] * q["w"] / 2 + UP * q["h"] / 2 - m))
                if "body" not in q:
                    twin = min((t for t in hung if t is not q), key=lambda t: np.linalg.norm(t["corner"] + t["right"] * t["w"] / 2 - q["corner"] - q["right"] * q["w"] / 2))
                    f = q["side"].split(":")[-1][0]
                    q["body"] = twin["body"] = mb.new("hanging sign", q["building"], "survey", side=f, at=mb.span(q["building"], f, q["corner"], q["corner"] + q["right"] * q["w"]), w=round(float(q["w"]), 2), h=round(float(q["h"]), 2))
                ids += [q["body"]] * 12
            loose.append((*s_, np.array(ids)))
    todo = slot_surface(order)
    for q in hung:
        if "arm" in q and "body" in q:
            mb.parts[q["arm"]]["of"] = q["body"]
    boards = [(i, p) for i, p in enumerate(mb.parts) if p["kind"] == "sign box"]
    ids = []
    for i, q in enumerate(order):
        f = q["side"].split(":")[-1][0] if ":" in q["side"] else None
        more = {"side": f, "at": mb.span(q["building"], f, q["corner"], q["corner"] + q["right"] * q["w"])} if f and q["building"] in mb.rulers else {}
        if "body" not in q and more:                                           # a name or sign lies on its box
            mid = sum(more["at"]) / 2
            q["body"] = next((k for k, p in boards if p["building"] == q["building"] and p["side"] == f and p["artwork"] == q["kind"] and abs(sum(p["at"]) / 2 - mid) < 0.4 and abs(p["w"] - q["w"]) < 0.8
                              and abs(p["h"] - q["h"]) < 0.6), None)
        q["part"] = mb.new("slot", q["building"], q.get("source", "photo model"), slot=i, artwork=q["kind"], w=round(float(q["w"]), 2), h=round(float(q["h"]), 2), **more, **({"of": q["body"]} if q.get("body") is not None else {}))
        ids.append(q["part"])
    loose.append((*todo, np.repeat(ids, 2)))
    write(block, out, man, mb, loose, order, centre, unnamed, notes, kept, finishes)


def only_joined(real, g, top, joined):
    """template_parts without the long loose pieces that stand out (canopies, boards: read_parts.py names those); a set-back stays."""
    return real(g.intersection(top), top, joined) if joined else real(g, top, joined)


def slot_surface(order):
    q, C = [], []
    for s in order:
        o, r, k = s["corner"], s["right"], B.MARKS[s["kind"]]
        w, h = float(s["w"]), float(s["h"])
        uv = np.array([[0, 0], [w, 0], [w, h], [0, 0], [w, h], [0, h]], float)
        q.append((o + uv[:, :1] * r + uv[:, 1:] * UP, np.tile(s["normal"], (6, 1)), uv, np.tile([B.STEP_ID * k[0] + w, h], (6, 1))))
        C.append(np.tile([*rgb(k[1]), 1.0], (6, 1)))
    p, n, uv, uv2 = (np.concatenate(x) for x in zip(*q))
    return "TodoMark", p, n.astype(np.float32), uv.astype(np.float32), uv2.astype(np.float32), np.concatenate(C), np.arange(len(p))


def sloping(mb, bid, w, tiers, st, b, s, right, zero, ev, bs):
    """A front that leans back, as in fit_parametric.build."""
    y0, y1, a, c, c1, a1 = w
    t = next((t for t in tiers if b + t["y"][0] <= (y0 + y1) / 2 < b + t["y"][1]), tiers[-1])
    n = (a + c) / 2 - (a1 + c1) / 2
    side = F.side_name(n / np.hypot(*n), s["bearing"])
    if (c - a)[0] * n[1] - (c - a)[1] * n[0] > 0:
        a, c, a1, c1 = c, a, c1, a1
    up = F.v3((a1 - a + c1 - c) / 2 / (y1 - y0)) + UP
    nn = np.cross(F.v3(c - a), up)
    nn = nn / np.linalg.norm(nn) * np.sign(nn @ F.v3(n))
    rows = [(p, q, ti) for p, q, ti in st if p > y0 - 0.05 and q < y1 + 0.05]
    t = tiers[rows[0][2]][side] if rows else t
    colour = rgb(t["wall"])
    lo, hi = (rows[0][0], rows[-1][1]) if rows and t["use"] in F.NEW else (y1, y1)
    K.KitWall.NOW = ev | {"openings": [], "front": True, "one_frame": None, "frame": K.WHITE}
    with mb.part("sloping front", "survey", bid, side=side, h=round(float(y1 - y0), 1)):
        for p, q in ((y0, lo), (hi, y1)):
            if q - p > 0.01:
                at = lambda e, y: F.v3(e, y0) + up * (y - y0)
                mb.add_quad("V4Wall", at(a, p), at(c, p), at(c, q), at(a, q), colour, nn)
        if hi > lo:
            L = float(np.hypot(*(c - a)))
            f = K.KitWall(F.Trim(mb, L, lo, hi, False, False), a, c, n / np.hypot(*n), lo, hi, len(rows), t, f"{bid}:slope", True, float(a @ right[side] - zero[side]), 0.5, up)
            f.o, f.n = F.v3(a) + (UP - up) * y0, nn.astype(np.float32)
            F.NEW[t["use"]](f)
        for p, q in ((a, a1), (c, c1)):
            mb.add_tri("V4Wall", F.v3(p, y0), F.v3(q, y0), F.v3(q, y1), colour, F.v3(p - (a + c) / 2))
        F.flat(mb, "V4Wall", Polygon([a, c, c1, a1]), y0, colour, up=False)


def off_the_corner(p, shell, keep=0.35):
    """An awning ends a little before the corner of its wall."""
    y = (p["y0"] + p["y1"]) / 2
    core = next((g for y0, y1, g in shell if y0 <= y <= y1), None)
    if core is None:
        return
    on = lambda u: core.contains(Point((p["o"] + p["right"] * u - p["n"] * 0.15)[[0, 2]]))
    for end, d in (("u0", 1), ("u1", -1)):
        while p["u1"] - p["u0"] > 0.8 and not on(p[end] - d * keep):
            p[end] += d * 0.05


def real_balconies(bays, bs, b, s, right, zero):
    """The survey's boxes on a stretch of wall that the notes on the photographs call a balcony are balconies, not bay windows: (those, the rest)."""
    yes, no = [], []
    for y0, y1, q, k in bays:
        core = next((p for a0, a1, p in bs if a0 <= (y0 + y1) / 2 <= a1), bs[-1][2])
        c = np.array(q.centroid.coords[0])
        n = max(((float((c - (a + e) / 2) @ m), tuple(m)) for a, e, m, *_ in F.sides(core) if LineString([a, e]).distance(q) < 0.1 and LineString([a, e]).buffer(0.1).intersection(q).area > 0.05), default=(0, None))[1]
        text = ""
        if n is not None and y1 - y0 < 2.2 and q.area > 0.8:
            side = F.side_name(np.array(n), s["bearing"])
            u = float(c @ right[side] - zero[side])
            for t in s["tiers"]:
                if t["y"][0] <= (y0 + y1) / 2 - b < t["y"][1]:
                    near_ = [x[2] for x in (t.get("sides", {}).get(side, {}).get("columns") or []) if x[0] - 0.5 <= u <= x[1] + 0.5]      # read by eye: half a metre either way
                    text = next((x for x in near_ if x.startswith("balcony")), "")
        (yes if text.startswith("balcony") else no).append((y0, y1, q, text if text.startswith("balcony") else k))
    return yes, no


def stands_on(core, q, bearing):
    """The side of the building that the box q stands out from: that of its free face with the longest wall behind it."""
    faces = [(float(np.hypot(*(e - a))), n) for a, e, n, *_ in F.sides(q) if core.buffer(0.05).contains(Point((a + e) / 2 + n * 0.08))]
    m = max(faces, key=lambda f: f[0])[1] * -1 if faces else np.subtract(q.centroid.coords[0], core.centroid.coords[0])
    return F.side_name(m, bearing)


def more_balconies(given, bs, b, s, right, zero, adds):
    """The floors the survey left out of a stack of balconies: between two that it has, and on above and below them as far as the wall behind them goes on and
    the notes on the photographs still say balcony: [(height, outline, the note)]."""
    stacks = []
    for y, q in sorted(given, key=lambda g: g[0]):
        k = next((k for k in stacks if k[0][1].intersection(q).area > 0.6 * min(q.area, k[0][1].area)), None)
        k.append((y, q)) if k else stacks.append([(y, q)])
    out = []
    for k in stacks:
        ys = [y for i, (y, _) in enumerate(k) if not i or y - k[i - 1][0] > 1.5]
        if len(ys) < 3:
            continue
        q, step = max((q for _, q in k), key=lambda q: q.area), float(np.median(np.diff(ys)))
        if not 2.4 < step < 3.8:
            continue
        def fits(y):
            core = next((p for y0, y1, p in bs if y0 <= y + 0.7 <= y1 and y + 0.85 * step < y1 + 0.5), None)
            if core is None or core.distance(q) > 0.12 or q.intersection(core).area > 0.3 * q.area or any(p0 < y + 1.2 and p1 > y - 0.1 and g.intersection(q).area > 0.3 * q.area for p0, p1, g in adds):
                return None
            yes, _ = real_balconies([(y, y + 1.3, q, "")], bs, b, s, right, zero)
            return yes[0][3] if yes else None
        want = [ys[i] + (ys[i + 1] - ys[i]) * j / n for i in range(len(ys) - 1) for n in [round((ys[i + 1] - ys[i]) / step)] for j in range(1, n)]
        for y, d in ((ys[-1] + step, step), (ys[0] - step, -step)):
            while (text := fits(y)):
                out.append((y, q, text))
                y += d
        out += [(y, q, text) for y in want if (text := fits(y))]
    return out


def balcony_box(mb, bid, bs, y0, y1, q, colour, metal, bearing, source="survey"):
    """A balcony on the outline the survey gives it: a slab, and a railing on its free sides."""
    core = next((p for a0, a1, p in bs if a0 <= (y0 + y1) / 2 <= a1), bs[-1][2])
    side = stands_on(core, q, bearing)
    q = max(B.polys(q.difference(core.buffer(0.002, join_style=2))) or [q], key=lambda g: g.area)      # it ends at the wall
    with mb.part("balcony", source, bid, side=side, at=mb.span(bid, side, *q.exterior.coords), h=round(float(y1 - y0), 2), area=round(float(q.area), 2)):
        F.flat(mb, "V4Trim", q, y0 + 0.14, colour)
        F.flat(mb, "V4Trim", q, y0, P.tint(colour, 0.7), up=False)
        for a, e, n, *_ in F.sides(q):
            if core.buffer(0.03).contains(Point((a + e) / 2 + n * 0.06)):
                continue
            F.quad_wall(mb, "V4Trim", a, e, y0, y0 + 0.14, n, colour)
            if core.contains(Point((a + e) / 2 + n * 0.25)) or all(core.distance(Point(a + (e - a) * k)) < 0.35 for k in (0.25, 0.5, 0.75)):
                continue                                                       # a wall stands right beside it: nobody can fall there
            line = LineString([a - n * 0.05, e - n * 0.05]).difference(core.buffer(0.04))
            if line.length > 0.3 and line.geom_type == "LineString":
                K.rail(mb, *map(np.array, (line.coords[0], line.coords[-1])), y0 + 0.14, y0 + 1.2, K.WHITE if not metal else K.STEEL, 0.24 if metal else 0.28, 1.8)


def bay_box(mb, bid, bs, y0, y1, q, t, bearing):
    """A bay window on the outline the survey gives it: glass on every free side, a solid foot, top and underside."""
    c = {k: rgb(t[k]) for k in ("wall", "trim", "glass")}
    core = next((p for a0, a1, p in bs if a0 <= (y0 + y1) / 2 <= a1), bs[-1][2])
    K.KitWall.NOW = {"openings": [], "ac": 0, "awning": 0, "racks": 0, "laundry": 0, "front": True, "one_frame": None, "frame": K.WHITE}
    side = stands_on(core, q, bearing)
    with mb.part("bay window", "survey", bid, side=side, at=mb.span(bid, side, *q.exterior.coords), h=round(float(y1 - y0), 2), area=round(float(q.area), 2)) as me:
        for a, e, n, o0, o1 in F.sides(q):
            m = (a + e) / 2 + n * 0.05
            if core.buffer(0.02).contains(Point(m)):
                continue
            L = float(np.hypot(*(e - a)))
            if L > 0.5:
                w = K.KitWall(F.Trim(mb, L, y0, y1, o0, o1), a, e, n, y0, y1, 1, t, bid, True)
                h = 0.3 * (y1 - y0) if y1 - y0 > 1.8 else 0.12 * (y1 - y0)
                k = w.holes([(0.08, w.w - 0.08, y0 + h, y1 - 0.12 * (y1 - y0))], 0.06)
                w.sash(k[0], 0.08, w.w - 0.08, y0 + h, y1 - 0.12 * (y1 - y0), -0.06, K.WHITE, max(1, round(w.w / 0.9)))
            else:
                F.quad_wall(mb, "V4Wall", a, e, y0, y1, n, c["wall"])
        F.flat(mb, "V4Trim", q, y1, c["trim"])
        F.flat(mb, "V4Trim", q, y0, P.tint(c["trim"], 0.7), up=False)


def write(block, out, man, mb, loose, order, centre, unnamed, notes, kept, finishes):
    out.mkdir(parents=True, exist_ok=True)
    w = mb.prims["V4Wall"]                                                     # the plain walls get the game's own wall material, with its weathering, tiles and stone
    i = np.array(w["idx"])
    own = np.array(mb.own["V4Wall"])
    kind = np.array([finishes.get(p["building"], 0) for p in mb.parts])[own]
    colour = np.array(w["col"], float)[i]
    colour[:, 3] = 0.5
    loose.append(("ShellWall", np.array(w["pos"], float)[i], np.array(w["nrm"], np.float32)[i], np.zeros((len(i), 2), np.float32), np.stack([np.repeat(kind, 3) * B.STEP_ID, np.zeros(len(i))], 1).astype(np.float32), colour, np.arange(len(i)), own))
    for q in w.values():
        q.clear()
    mb.own["V4Wall"] = []
    # everything as plain triangles with their part, for the report and the checks
    V, C, O, S = [], [], [], []
    for name, p in mb.prims.items():
        if p["idx"]:
            i = np.array(p["idx"]).reshape(-1, 3)
            assert len(i) == len(mb.own[name]), name
            V.append(np.array(p["pos"], float)[i])
            C.append(np.array(p["col"], float)[i][..., :3])
            O.append(np.array(mb.own[name]))
    for name, p, n, uv, uv2, c, idx, own in loose:
        i = np.asarray(idx).reshape(-1, 3)
        assert len(i) == len(own), name
        V.append(np.asarray(p, float)[i])
        C.append(np.asarray(c, float)[i][..., :3])
        O.append(own)
    V, C, O = np.concatenate(V), np.concatenate(C), np.concatenate(O)
    n = np.bincount(O, minlength=len(mb.parts))
    lo, hi = np.full((len(mb.parts), 3), 1e9), np.full((len(mb.parts), 3), -1e9)
    np.minimum.at(lo, O, V.min(1))
    np.maximum.at(hi, O, V.max(1))
    keep, new = n > 0, np.cumsum(n > 0) - 1
    parts = [p | {"id": int(new[i]), "tris": int(n[i]), "box": [lo[i].round(2).tolist(), hi[i].round(2).tolist()]} for i, p in enumerate(mb.parts) if keep[i]]
    for p in parts:
        assert "of" not in p or keep[p["of"]], f"a {p['kind']} belongs to a part that was never built"
        if "wall" in p and not keep[p["wall"]]:                                # a wall that is all openings has nothing of its own
            del p["wall"]
        for k in ("of", "wall"):
            if k in p:
                p[k] = int(new[p[k]])
    tree = K.family(parts, mb.floors)
    O = new[O]
    assert len(O) == len(V) and O.min() >= 0
    for pr in mb.prims.values():
        pr["pos"] = [np.asarray(q, np.float64) - centre for q in pr["pos"]]
    F.save(mb, out, block, man)
    F.join(out / f"{block}.glb", [s[:7] for s in loose], centre)
    np.savez_compressed(out / f"{block}_view.npz", V=(V - centre).astype(np.float32), C=C.astype(np.float32), O=O.astype(np.int32))
    kinds = Counter(p["kind"] for p in parts)
    (out / f"{block}_parts.json").write_text(json.dumps({"block": block, "center": man["center"], "triangles": len(V), "parts": parts, "tree": tree, "unnamed": unnamed, "buildings": notes, "street storey kept": kept,
                                                         "kinds": {k: dict(zip(("name", "chinese", "group", "why"), v)) | {"count": kinds[k]} for k, v in K.KINDS.items() if kinds[k]}}, indent=1, ensure_ascii=False))
    slots = []
    for i, q in enumerate(order):
        c = np.asarray(q["corner"], float)
        side = q["side"].split(":")[-1][0] if ":" in q["side"] else ""
        me = parts[int(new[q["part"]])]
        slots.append({"id": f"{q['building'][1:11]}_{side}_{q['kind'].replace(' ', '-')}_{i}", "building": q["building"], "side": q["side"], "kind": q["kind"], "mount": q.get("mount", "flat on the front"), "corner": c.round(3).tolist(),
                      "right": np.asarray(q["right"], float).round(4).tolist(), "normal": np.asarray(q["normal"], float).round(4).tolist(), "w": round(float(q["w"]), 2), "h": round(float(q["h"]), 2),
                      "above_pavement": round(float(c[1] - q["pavement"]), 2), "neon": neon(q), "part": me["id"], "floor": me.get("floor"), "bay": me.get("bay"), "belongs to": parts[me["of"]]["kind"] if "of" in me else None, "source": q.get("source", "photo model")})
    (out / f"{block}_slots.json").write_text(json.dumps({"block": block, "about": "corner: lower left corner as one reads it, world metres (x east, y up, z south); right, normal: directions; w, h: metres. neon: whether the place suits neon by size and height, not whether there is any", "slots": slots}, indent=1))
    print(block, len(V), "triangles,", len(parts), "parts, all named;", len(slots), "slots; not named and not built:", len(unnamed))
    print(dict(kinds))
    print("slots:", dict(Counter(q["kind"] + " / " + q["mount"] for q in slots)))
    print("street storey kept as surveyed:", kept)
    print("family tree:", dict(Counter(q["kind"] for q in tree)), "; parts of a part:", sum("of" in p for p in parts), "; third-floor windows:", len(K.pick(parts, "*/3/*/window")))
    for k, v in notes.items():
        print(" ", k, v)


def finish(text):
    """The number of the wall finish that the notes on a building name (assets/city/wall_materials.json); plain weathered paint where they name none."""
    text = text.lower()
    return B.MATERIALS["stone_panel" if "stone" in text else "small_tile" if "tile" in text else "plain"]


def neon(q):
    """Could a neon sign go here? By place and size only: the daytime photos cannot show what is lit."""
    if q["kind"] in ("shopfronts", "doors", "garage", "awnings"):
        return "no"
    return "yes" if q.get("mount") == "hanging" and q["h"] > 0.9 or q["kind"] in ("shop name", "signs") and q["w"] > 1.5 and q["h"] > 0.5 else "small"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    build(a.block, a.out)
