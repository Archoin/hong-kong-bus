#!/usr/bin/env python3
"""Trial: parameterized buildings whose storeys follow the survey (compare with build_v4_lod_pilot.py, which pulls one outline straight up).

  1. cut the Lands Department survey model every half metre and group the cuts into storey bands with one clean outline each,
     so overhangs, terraces, podiums, stair houses and roof huts stay where they are;
  2. close every band with its own floor and roof (watertight by construction) and put parapets on open roof edges;
  3. hang facade templates on the walls: whole storeys only, one storey grid per building, nothing where a neighbour stands,
     details trimmed at inner corners and closed at outer ones.

Templates, colours and storey heights come from tools/source/city/parametric/<block>.json (read from the Lands Department textured
models, never from Street View). Without --street the ground floors are plain. Nothing in the game is changed.

usage: .venv-city/bin/python tools/city/prototypes/fit_parametric.py <block> --out DIR [--spec FILE] [--mode fitted|old-templates|pilot] [--street]
  --street       build the street storey from templates too (template_storey): straight walls, pillars, overhangs and canopies on the outlines of
                 the game's finished street storey (assets/city/blocks), without the walls that hide its shops and without the survey's lumps, and put "TODO: ..." panels where shops, name boards, signs, ads, doors and awnings are marked (street_level.py)
  fitted         storeys follow the survey, with the added templates
  old-templates  the same shape, but only the pilot's own templates
  pilot          the pilot's generator as it is, fed with the same descriptions
"""
import argparse
import hashlib
import inspect
import json
import math
import multiprocessing
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]
import build_shells as B  # noqa: E402
import build_v4_lod_pilot as P  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402
import integrity  # noqa: E402
import street_level  # noqa: E402

UP = P.Y_AXIS
STEP = 0.5        # m between two cuts
SAME = 0.16       # m: outlines closer than twice this are one wall, not two
LEAST = 1.5       # m2 by which two storeys must differ to count as different shapes
HEAVY = 60000                # a survey model with more triangles than this (HSBC, 178,000) is a landmark that keeps its shape: its footprint is enough here
PARAPET = 0.95    # m
MATS = ["V4Wall", "V4Trim", "V4Accent", "V4Ground", "V4Roof", "V4Glass", "V4GlassGold", "V4Frame", "V4Grille", "V4Awning", "V4Fascia", "V4AC", "V4Pipe"]


# ---------------------------------------------------------------- 1. the shape, storey by storey
def opened(g, r=SAME):
    """The parts of g wider than 2 r."""
    g = area(g)
    if g.is_empty:
        return g
    inner = g.buffer(-r, join_style=2).buffer(r, join_style=2)
    try:
        return area(shapely.intersection(inner, g, grid_size=0.001))
    except shapely.errors.GEOSException:                 # an outline that touches itself: on the 1 mm grid first
        return area(shapely.intersection(shapely.set_precision(shapely.make_valid(inner), 0.001), shapely.set_precision(shapely.make_valid(g), 0.001)))


def area(g):
    """Only the surfaces of g, without the lines and points an overlay can leave."""
    if g.is_empty:
        return Polygon()
    try:
        return shapely.unary_union(B.polys(g))
    except shapely.errors.GEOSException:
        return shapely.unary_union([q for p in B.polys(g) for q in B.polys(shapely.set_precision(shapely.make_valid(p), 0.001))])


def held(plans):
    """The outlines of storeys on top of each other without the pieces that hang in the air: what neither stands on the first one nor is joined to it
    through the storeys between."""
    parts = [B.polys(p) for p in plans]
    ok = [[i == 0 for _ in q] for i, q in enumerate(parts)]
    changed = True
    while changed:
        changed = False
        for i, j in [(i, i + d) for i in range(len(parts)) for d in (-1, 1) if 0 <= i + d < len(parts)]:
            for k, q in enumerate(parts[i]):
                if not ok[i][k] and any(o and q.intersection(r).area > 0.05 for r, o in zip(parts[j], ok[j])):
                    ok[i][k] = changed = True
    return [shapely.unary_union([q for q, o in zip(a, b) if o]) if not all(b) else p for p, a, b in zip(plans, parts, ok)]


def section(T, y, plan):
    """slice_at, or where the survey has a gap in a wall: the same cut with the gap bridged."""
    s = shapely.unary_union(B.polys(B.slice_at(T, y).buffer(0)))
    if s.area > 0.35 * plan.area:
        return s
    d = T[:, :, 1] - y
    segs = []
    for t, h in zip(T[(d.min(1) < 0) & (d.max(1) >= 0)], d[(d.min(1) < 0) & (d.max(1) >= 0)]):
        q = [t[i] + (t[j] - t[i]) * h[i] / (h[i] - h[j]) for i, j in ((0, 1), (1, 2), (2, 0)) if (h[i] < 0) != (h[j] < 0)]
        if len(q) == 2:
            segs.append(LineString([q[0][[0, 2]], q[1][[0, 2]]]))
    if not segs:
        return s
    lines = shapely.unary_union(segs)
    for r in (0.05, 0.25, 0.6, 1.2):
        ring = lines.buffer(r, join_style=2)
        solid = shapely.unary_union([Polygon(p.exterior) for p in B.polys(ring)]).buffer(-r, join_style=2)
        if solid.area > max(2 * s.area, 0.12 * plan.area):
            return solid
    return s


def clean(g, tol=0.12):
    g = shapely.set_precision(g.buffer(0), 0.01)
    out = []
    for p in B.polys(g):
        p = Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 3]).simplify(tol).buffer(0)
        out += [q for q in B.polys(p) if q.area > 1.2]
    return shapely.unary_union(out) if out else Polygon()


def bands(row):
    """[(y0, y1, outline)] from the foot to the top, the survey triangles and the base level."""
    T, base = B.load(row)
    top, plan = float(T[..., 1].max()), shape(row["footprint_geometry"]).buffer(0)
    ys = np.arange(base + 0.23, top - 0.05, STEP)
    if len(ys) == 0:
        ys = np.array([(base + top) / 2])
    cuts = [opened(section(T, y, plan), 0.3) for y in ys]
    good = [k for k, c in enumerate(cuts) if c.area > 1.2]
    if not good:
        return [(base, top, clean(plan))], T, base
    # A cut that is empty or collapses for a few steps between two like ones is a hole in the survey, not a gap in the building.
    for k in range(len(cuts)):
        lo, hi = [g for g in good if g <= k], [g for g in good if g >= k]
        if cuts[k].area < 1.2:
            cuts[k] = cuts[hi[0]] if hi and (not lo or hi[0] - k <= k - lo[-1]) else cuts[lo[-1]] if not hi and k - lo[-1] <= 2 else cuts[k] if not hi else cuts[lo[-1]]
    n = max(i for i, c in enumerate(cuts) if c.area >= 1.2) + 1
    cuts, ys = cuts[:n], ys[:n]
    differ = lambda a, b: opened(a.symmetric_difference(b)).area
    groups = [[0]]
    for k in range(1, n):
        ref = cuts[groups[-1][len(groups[-1]) // 2]]
        lim = max(LEAST, 0.012 * ref.area)
        if differ(cuts[k], ref) > lim and (k == n - 1 or differ(cuts[k + 1], ref) > lim or differ(cuts[k + 1], cuts[k]) > lim):
            groups.append([k])
        else:
            groups[-1].append(k)
    reps = []
    for g in groups:                                     # the cut most like all others of its band
        pick = g[:: max(1, len(g) // 9)]
        reps.append(min((cuts[i] for i in pick), key=lambda c: sum(c.symmetric_difference(cuts[j]).area for j in pick)))
    edge = [base]
    for a, b, ra, rb in zip(groups, groups[1:], reps, reps[1:]):          # the exact level where the outline changes
        lo, hi = ys[a[-1]], ys[b[0]]
        for _ in range(6):
            m = (lo + hi) / 2
            s = opened(section(T, m, plan), 0.3)
            lo, hi = (m, hi) if s.symmetric_difference(ra).area < s.symmetric_difference(rb).area else (lo, m)
        edge.append(round((lo + hi) / 2, 2))
    edge.append(round(max(ys[-1] + 0.1, edge[-1] + 0.3), 2))
    # One wall line for all storeys: outlines within 2 x SAME of the main storey's take its line exactly.
    main = max(range(len(reps)), key=lambda i: reps[i].area * (edge[i + 1] - edge[i]))
    ref = clean(reps[main])
    out = []
    for i, r in enumerate(reps):
        if i != main:
            r = clean(r)
            r = ref.union(opened(r.difference(ref))).difference(opened(ref.difference(r)))
            r = shapely.unary_union([Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 3]) for p in B.polys(shapely.set_precision(opened(r, 0.25), 0.01)) if p.area > 1.2])
        else:
            r = ref
        if r.is_empty:
            continue
        if out and out[-1][2].symmetric_difference(r).area < 0.4:
            out[-1] = (out[-1][0], edge[i + 1], out[-1][2])
        else:
            out.append((edge[i], edge[i + 1], r))
    # a parapet's rim is left open by the cuts: the building ends at its roof, the parapet is built anew
    while len(out) > 1 and out[-1][2].area < 0.02 * ref.area and out[-1][1] - out[-1][0] < 1.6:
        out.pop()
    return out, T, base


def add_ons(bs, thin=2.35):
    """Take thin bands out of the shape, so that walls run on behind them: what sticks out of the storeys above and below for less than
    a storey is a projecting bay window (0.9 m and taller) or a ledge or canopy. Returns the calmer bands and [(y0, y1, outline, kind)]."""
    bs, extra = list(bs), []
    while True:
        best = None
        for i in range(1, len(bs) - 1):
            (y0, y1, p), a, c = bs[i], bs[i - 1][2], bs[i + 1][2]
            if y1 - y0 < thin and min(a.area, c.area) > 0.8 * p.area:
                out = opened(p.difference(a.union(c)), 0.12).area > 0.5              # what sticks out first, then what steps back
                best = min(best, (not out, y1 - y0, i)) if best else (not out, y1 - y0, i)
        if not best:
            return bs, extra
        i = best[2]
        y0, y1, p = bs[i]
        a, c = bs[i - 1], bs[i + 1]
        core = a if a[2].symmetric_difference(p).area <= c[2].symmetric_difference(p).area else c
        for q in B.polys(opened(p.difference(a[2].union(c[2])), 0.12)):
            if q.area > 0.5:
                extra.append((y0, y1, q, "bay" if y1 - y0 >= 0.9 else "ledge"))
        bs[i] = (y0, y1, core[2])
        k = 1
        while k < len(bs):                               # like bands join up again
            if bs[k][2].symmetric_difference(bs[k - 1][2]).area < 0.4 + 0.004 * bs[k][2].area:
                big = max(bs[k - 1], bs[k], key=lambda b: b[1] - b[0])
                bs[k - 1:k + 1] = [(bs[k - 1][0], bs[k][1], big[2])]
            else:
                k += 1


def slopes(bs):
    """A front that leans back storey by storey (the old street-shadow rule) comes out of the cuts as a stair of thin terraces. Two or more
    in a row on the same side become one sloping face. Returns the bands without the stair and [(y0, y1, outer a, outer b, inner b, inner a)]."""
    bs, out, i = list(bs), [], 0
    while i < len(bs) - 2:
        j, last = i, None
        while j + 1 < len(bs):
            d = opened(bs[j][2].difference(bs[j + 1][2]), 0.12)
            part = max(B.polys(d), key=lambda g: g.area, default=None)
            if part is None or bs[j + 1][2].difference(bs[j][2]).area > 1.5 or part.area > 0.2 * bs[j][2].area or (j > i and bs[j][1] - bs[j][0] > 11):
                break
            box = np.array(part.minimum_rotated_rectangle.exterior.coords)[:4]
            e, f = box[1] - box[0], box[2] - box[1]
            along = e if np.hypot(*e) > np.hypot(*f) else f
            along, deep = along / np.hypot(*along), min(np.hypot(*e), np.hypot(*f))
            if deep > 1.4 or part.area < 0.75 * d.area or (last is not None and (abs(along @ last[0]) < 0.99 or part.distance(last[1]) > 0.5)):
                break
            last = (along, part)
            j += 1
        if j - i >= 2:
            y0, y1 = max(bs[i][0], bs[i][1] - (bs[i + 1][1] - bs[i + 1][0]) / 2), bs[j][0] if j == len(bs) - 1 else (bs[j][0] + bs[j][1]) / 2
            whole = max(B.polys(opened(bs[i][2].difference(bs[j][2]), 0.12)), key=lambda g: g.area)
            box = np.array(whole.minimum_rotated_rectangle.exterior.coords)[:4]
            if np.hypot(*(box[1] - box[0])) < np.hypot(*(box[2] - box[1])):
                box = np.roll(box, -1, 0)                       # box[0]-box[1] is a long side
            inside = bs[j][2]
            if inside.distance(Point((box[0] + box[1]) / 2)) < inside.distance(Point((box[2] + box[3]) / 2)):
                box = np.roll(box, -2, 0)                       # and the outer one
            if whole.area > 0.8 * Polygon(box).area and y1 - y0 > 4:
                rest = shapely.unary_union([bs[j][2], opened(bs[i][2].difference(Polygon(box).buffer(0.05, join_style=2)).difference(bs[j][2]), 0.2)])
                rest = shapely.set_precision(area(rest), 0.01)
                out.append((y0, y1, *box))
                bs[i:j + 1] = [(bs[i][0], y0, bs[i][2]), (y0, bs[j][1], area(rest))]
        i += 1
    return bs, out


def fit(row):
    """Bands, base level, add-ons and sloping fronts of one building. The bands, which take the time, are kept in captures/parametric/fits
    (not in git) until the survey row or the code that makes them changes."""
    code = "".join(inspect.getsource(f) for f in (opened, area, section, clean, bands)) + repr((STEP, SAME, LEAST))
    keep = ROOT / "captures/parametric/fits" / f"{row['id']}_{hashlib.md5((code + json.dumps(row, sort_keys=True)).encode()).hexdigest()[:10]}.json"
    if keep.exists():
        d = json.loads(keep.read_text())
        bs, base = [(a, b, shapely.from_wkt(g)) for a, b, g in d["bands"]], d["base"]
    else:
        if row["tris"] > HEAVY:
            T, base = B.load(row)
            bs = [(base, float(T[..., 1].max()), clean(shape(row["footprint_geometry"])))]
        else:
            bs, _, base = bands(row)
        bs = [(float(a), float(b), g) for a, b, g in bs]
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_text(json.dumps({"base": base, "bands": [(a, b, shapely.to_wkt(g, rounding_precision=6)) for a, b, g in bs]}))
    bs, extra = add_ons(bs)
    bs, lean = slopes(bs)
    return row["id"], bs, base, extra, lean


# ---------------------------------------------------------------- 2. closed solids
def flat(mb, mat, g, y, rgb, up=True):
    for t in B.triangulate(shapely.set_precision(g, 0.001) if not g.is_empty else g):
        mb.add_tri(mat, *[(x, y, z) for x, z in t], rgb, UP if up else -UP)


def rings(g):
    """(ring as points, is_outer), so that walking along a side keeps the solid on the same hand."""
    for p in B.polys(g):
        p = orient(p, 1.0)
        for r in (p.exterior, *p.interiors):
            q = np.array(r.coords)[:-1]
            yield q


def sides(g):
    """Every wall of an outline: start, end, outward normal, and whether each end is an outer corner. Corners less than 2 cm apart become one, so that
    the walls on both sides of them meet and leave no slit."""
    for q in rings(g):
        kept = [q[0]]
        for c in q[1:]:
            if np.hypot(*(c - kept[-1])) >= 0.02:
                kept.append(c)
        while len(kept) > 3 and np.hypot(*(kept[-1] - kept[0])) < 0.02:
            kept.pop()
        q = kept if len(kept) > 2 else q
        n = len(q)
        for k in range(n):
            a, b = q[k], q[(k + 1) % n]
            e = b - a
            L = float(np.hypot(*e))
            if L < 0.02:
                continue
            e = e / L
            nrm = np.array([e[1], -e[0]])            # solid on the left of a counter-clockwise ring (x, z)
            turn = lambda p, c, f: (c - p)[0] * (f - c)[1] - (c - p)[1] * (f - c)[0]
            yield a, b, nrm, turn(q[k - 1], a, b) > 0, turn(a, b, q[(k + 2) % n]) > 0


def v3(p, y=0.0):
    return np.array([p[0], y, p[1]], dtype=np.float32)


def quad_wall(mb, mat, a, b, y0, y1, n, rgb):
    if y1 - y0 > 1e-3:
        mb.add_quad(mat, v3(a, y0), v3(b, y0), v3(b, y1), v3(a, y1), rgb, v3(n))


# ---------------------------------------------------------------- 3. facades
class Trim:
    """Passes a template's parts on to the mesh and keeps them on their own wall: at an inner corner (or a neighbour) a part stops as far
    from the end as it is deep, at an outer corner a part that runs to the end closes the corner. Parts give way to what the survey shows
    in front of the wall (adds: canopies, bays, ledges)."""

    def __init__(self, mb, width, y0, y1, out0, out1, adds=(), ground=-1e9):
        self.adds, self.ground = adds, ground
        self.mb, self.w, self.y0, self.y1, self.out = mb, width, y0, y1, (out0, out1)

    def __getattr__(self, name):
        return getattr(self.mb, name)

    def span(self, u0, u1, d):
        lo = (-d if u0 <= 0.001 else 0.0) if self.out[0] else d + 0.01
        hi = (self.w + d if u1 >= self.w - 0.001 else self.w) if self.out[1] else self.w - d - 0.01
        return (lo if u0 <= 0.001 else max(u0, lo)), (hi if u1 >= self.w - 0.001 else min(u1, hi))

    def taken(self, o, u, v, y, a, b, y0, y1, d1):
        for p0, p1, g in self.adds:
            if y0 < p1 and y1 > p0:
                q = [(o + u * c + y * (y0 + y1) / 2 + v * d)[[0, 2]] for c, d in ((a, 0.02), (b, 0.02), (b, max(d1, 0.03)), (a, max(d1, 0.03)))]
                if Polygon(q).buffer(0).intersects(g):
                    return True
        return False

    def add_box(self, mat, o, u, v, y, u0, u1, y0, y1, d0, d1, rgb, skip_back=True):
        a, b = self.span(u0, u1, max(d1, 0.0))
        if d1 > 0.02 and self.adds and self.taken(o, u, v, y, a, b, y0, y1, d1):
            return
        y0, y1 = max(y0, self.y0), min(y1, self.y1)
        if b - a > 0.02 and y1 - y0 > 0.01:
            self.mb.add_box(mat, o, u, v, y, a, b, y0, y1, d0, d1, rgb, skip_back)

    def add_ac_unit(self, o, u, v, y, u0, y0, d_wall, w=0.60, h=0.40, d=0.34, bracket=True, lod=0):
        a, b = self.span(u0, u0 + w, d + d_wall)
        if y0 > self.ground + 2.2 and not self.taken(o, u, v, y, u0, u0 + w, y0 - 0.12, y0 + h, d + d_wall) and b - a > w - 0.02 and y0 - 0.12 > self.y0 and y0 + h < self.y1:
            self.mb.add_ac_unit(o, u, v, y, u0, y0, d_wall, w=w, h=h, d=d, bracket=bracket, lod=lod)


NEW = {}


def template(f):
    NEW[f.__name__] = f
    return f


class Wall:
    """What a template needs: the wall's frame, the storeys it covers, colours and sizes."""

    def __init__(self, mb, a, b, n, y0, y1, storeys, t, key, street, left=0.0, deep=0.9, up=UP):
        self.mb, self.n, self.y0, self.y1, self.k, self.key, self.street, self.t = mb, v3(n), y0, y1, storeys, key, street, t
        self.up = np.asarray(up, np.float32)
        self.o, self.w = v3(a) + (UP - self.up) * y0, float(np.hypot(*(b - a)))
        self.u = v3((b - a) / self.w)
        self.fh = (y1 - y0) / storeys
        self.c = {k: P.hex_to_rgb_lin(t[k]) for k in ("wall", "trim", "accent", "glass")}
        self.win = t.get("win") or {}
        self.left, self.deep = left, deep

    def part(self, u0, u1, t):
        """The stretch u0..u1 of this wall as a wall of its own; what it carries stays between its ends."""
        a, b = (self.o + self.u * u0)[[0, 2]], (self.o + self.u * u1)[[0, 2]]
        m = self.mb
        ends = m.out[0] and u0 < 0.01, m.out[1] and u1 > self.w - 0.01
        room = min(u0 if u0 > 0.01 else 0.0, self.w - u1 if u1 < self.w - 0.01 else 0.0)
        z = Wall(Trim(m.mb, u1 - u0, m.y0, m.y1, *ends, m.adds, m.ground), a, b, self.n[[0, 2]], self.y0, self.y1, self.k, t, f"{self.key}:{u0:.1f}", self.street, self.left - u0, max(0.14, min(self.deep, room - 0.1)))
        z.o, z.n, z.up = self.o + self.u * u0, self.n, self.up       # also right on a leaning wall
        return z

    def at(self, u, y, d=0.0):
        return self.o + self.u * u + self.up * y + self.n * d

    def clear(self, rows):
        """Window rows without what the survey puts in front of them: where a ledge, canopy or bay runs across, the whole row of that storey
        ends below it or starts above it, whichever leaves more; what stays under 0.5 m is wall."""
        out = {}
        for r in rows:
            out.setdefault((round(r[2], 3), round(r[3], 3)), []).append(r)
        done = []
        for (a, b), rs in out.items():
            lo, hi = max(a, self.mb.y0 + 0.12) if self.mb.y0 > self.y0 + 0.01 else a, min(b, self.mb.y1 - 0.12) if self.mb.y1 < self.y1 - 0.01 else b
            for p0, p1, g in self.mb.adds:
                if p0 < hi and p1 > lo and any(LineString([(self.o + self.u * u + self.n * 0.25)[[0, 2]] for u in r[:2]]).intersects(g) for r in rs):
                    lo, hi = (lo, p0 - 0.14) if p0 - lo >= hi - p1 else (p1 + 0.1, hi)
            if hi - lo >= 0.5:
                done += [(*r[:2], lo, hi, *r[4:]) if (lo, hi) != (a, b) else r for r in rs]
        return done

    def rect(self, mat, u0, u1, y0, y1, d, rgb):
        if u1 - u0 > 0.005 and y1 - y0 > 0.005:
            self.mb.add_quad(mat, self.at(u0, y0, d), self.at(u1, y0, d), self.at(u1, y1, d), self.at(u0, y1, d), rgb, self.n)

    def box(self, mat, u0, u1, y0, y1, d1, rgb, d0=0.0):
        self.mb.add_box(mat, self.o, self.u, self.n, self.up, u0, u1, y0, y1, d0, d1, rgb)

    def bays(self, bw, end=0.35):
        """(centre, width) of equal bays between two wall ends."""
        room = self.w - 2 * end
        n = max(1, round(room / bw)) if room > 0.7 * bw or room > 1.1 else 0
        return [(end + room * (i + 0.5) / n, room / n) for i in range(n)]

    def chance(self, *k):
        return P.seeded_val(":".join(map(str, (self.key, *k))))

    def holes(self, wins, depth=0.14, reveal=None):
        """The wall with true openings: wins = [(u0, u1, y0, y1)] on a grid; glass set back by depth."""
        rows = {}
        for w in wins:
            rows.setdefault((round(w[2], 3), round(w[3], 3)), []).append(w)
        y, end, wall = max(self.y0, self.mb.y0), min(self.y1, self.mb.y1), self.c["wall"]      # the wall may start inside its first storey
        for (a, b), ws in sorted(rows.items()):
            self.rect("V4Wall", 0, self.w, y, a, 0, wall)
            u = 0.0
            for u0, u1, *_ in sorted(ws):
                self.rect("V4Wall", u, u0, a, b, 0, wall)
                u = u1
                rv = reveal or P.tint(wall, 0.86)
                for p, q, r, s, nn in ((self.at(u0, a), self.at(u0, a, -depth), self.at(u0, b, -depth), self.at(u0, b), self.u),
                                       (self.at(u1, a), self.at(u1, a, -depth), self.at(u1, b, -depth), self.at(u1, b), -self.u),
                                       (self.at(u0, a), self.at(u1, a), self.at(u1, a, -depth), self.at(u0, a, -depth), UP),
                                       (self.at(u0, b), self.at(u1, b), self.at(u1, b, -depth), self.at(u0, b, -depth), -UP)):
                    self.mb.add_quad("V4Wall", p, q, r, s, rv, nn)
                self.rect("V4Glass", u0, u1, a, b, -depth, self.c["glass"])
            self.rect("V4Wall", u, self.w, a, b, 0, wall)
            y = b
        self.rect("V4Wall", 0, self.w, y, end, 0, wall)

    def frame(self, u0, u1, y0, y1, d, rgb, bars=(0.5,), transom=None, t=0.045):
        for f in bars:
            m = u0 + (u1 - u0) * f
            self.box("V4Frame", m - t / 2, m + t / 2, y0, y1, d + 0.035, rgb, d)
        if transom:
            m = y0 + (y1 - y0) * transom
            self.box("V4Frame", u0, u1, m - t / 2, m + t / 2, d + 0.034, rgb, d)


def window_rows(w, bw, ww, wh, sill, end=0.35):
    out = []
    for f in range(w.k):
        y = w.y0 + f * w.fh
        for c, b in w.bays(bw, end):
            half = min(ww, b - 0.25) / 2
            top = min(sill + wh, w.fh - 0.2)
            if half > 0.18 and top - sill > 0.3:
                out.append((c - half, c + half, y + sill, y + top, f, c))
    return w.clear(out)


WHITE, DARK, STEEL = (P.hex_to_rgb_lin(c) for c in ("#c4c6c5", "#34383c", "#8d9092"))


@template
def plain_punched_wall(w):
    """Plain wall with separate windows set into it: rear and side walls, stairs, many tenement fronts."""
    if not w.win.get("w"):
        w.holes([])
        return
    rows = window_rows(w, w.t.get("bw") or 2.8, w.win["w"], w.win["h"], w.win["sill"])
    w.holes([r[:4] for r in rows])
    for u0, u1, a, b, f, c in rows:
        n = max(1, round((u1 - u0) / 0.75))
        w.frame(u0, u1, a, b, -0.14, WHITE, bars=[i / n for i in range(1, n)])
        w.box("V4Trim", u0 - 0.05, u1 + 0.05, a - 0.06, a, 0.06, w.c["trim"])
        if u1 - u0 > 0.9 and w.chance(f, round(c, 1)) < 0.25:
            w.mb.add_ac_unit(w.o, w.u, w.n, w.up, c - 0.3, a - 0.55, 0.0, w=0.6, h=0.38, d=0.32, bracket=True, lod=0)
    cs = sorted({round(q[5], 3) for q in rows})
    if len(cs) > 1:                                    # a drain pipe between two window columns
        u = (cs[0] + cs[1]) / 2
        w.box("V4Pipe", u - 0.055, u + 0.055, w.y0, w.y1, 0.13, P.tint(w.c["wall"], 0.8), 0.02)


@template
def tenement_strip_window(w):
    """One wide strip of casements per flat and storey between solid parapets, under a thin slab hood: the usual tenement street front."""
    ww, wh, sill = w.win.get("w") or 3.0, w.win.get("h") or 1.2, w.win.get("sill") or 1.0
    n = max(1, round((w.w - 0.2) / (ww + 0.5)))
    rows = window_rows(w, (w.w - 0.5) / n, max(ww, (w.w - 0.5) / n - 0.7), wh, sill, 0.25) if w.w > 1.7 else []
    w.holes([r[:4] for r in rows], 0.1)
    pane = min(1.0, max(0.55, w.t.get("bw") or 0.75))
    for u0, u1, a, b, f, c in rows:
        k = max(1, round((u1 - u0) / pane))
        w.frame(u0, u1, a, b, -0.1, WHITE, bars=[i / k for i in range(1, k)], transom=0.7)
        w.box("V4Trim", u0 - 0.06, u1 + 0.06, a - 0.07, a, 0.08, w.c["trim"])
        w.box("V4Accent", u0 - 0.12, u1 + 0.12, b + 0.02, b + 0.13, 0.32, w.c["accent"])
        for q in range(k):                             # air conditioners stand in the strip, one pane wide
            if k > 2 and w.chance(f, round(c, 1), q) < 0.14:
                w.mb.add_ac_unit(w.o, w.u, w.n, w.up, u0 + (q + 0.5) * (u1 - u0) / k - 0.28, a + 0.02, -0.06, w=0.56, h=0.4, d=0.36, bracket=False, lod=0)


@template
def balcony_band_rail(w, metal=False):
    """Balconies set into the tower between piers: a slab band, an open rail and glazed doors behind."""
    slab = min(0.5, 0.2 * w.fh)
    room = [(c - b / 2 + 0.2, c + b / 2 - 0.2) for c, b in w.bays(min(w.w - 0.3, max(2.4, w.t.get("bw") or 3.0)), 0.12)]
    back = min(0.9, w.deep)
    rows = [(u0, u1, w.y0 + f * w.fh + slab / 2, w.y0 + (f + 1) * w.fh - slab / 2) for f in range(w.k) for u0, u1 in room if u1 - u0 > 0.7]
    rows = w.clear(rows)
    w.holes(rows, back, P.tint(w.c["wall"], 0.8))
    for u0, u1, a, b in rows:
        w.box("V4Trim", u0 - 0.06, u1 + 0.06, a - slab + 0.02, a + 0.02, 0.05, w.c["trim"])
        w.frame(u0, u1, a, b, -back, WHITE, bars=(0.5,))
        w.box("V4Frame", u0, u1, a + 1.02, a + 1.08, 0.03, WHITE, -0.03)
        if metal:
            k = round((u1 - u0) / 0.2)
            for i in range(1, k):
                m = u0 + (u1 - u0) * i / k
                w.rect("V4Frame", m - 0.02, m + 0.02, a + 0.02, a + 1.02, 0.0, STEEL)
        else:
            w.rect("V4Glass", u0, u1, a + 0.1, a + 1.02, 0.0, P.tint(w.c["glass"], 1.7))


@template
def bay_window(w):
    """A projecting bay window per storey: glass on three sides over a solid panel."""
    w.holes([])
    d = min(0.5, w.w * 0.4)
    wh = w.win.get("h") or 1.5
    sill = w.win.get("sill") or 0.8
    for f in range(w.k):
        y = w.y0 + f * w.fh
        for c, b in w.bays(min(w.w, 3.6), 0.05):
            u0, u1 = c - b / 2 + 0.1, c + b / 2 - 0.1
            lo, a, z = y + 0.12, y + sill, y + min(sill + wh, w.fh - 0.25)
            if u1 - u0 < 0.6 or lo < w.mb.y0 - 0.01 or z + 0.12 > w.mb.y1 + 0.01:
                continue
            w.box("V4Trim", u0, u1, lo, a, d, w.c["trim"])
            w.box("V4Glass", u0 + 0.03, u1 - 0.03, a, z, d - 0.03, w.c["glass"])
            w.box("V4Trim", u0, u1, z, z + 0.12, d, w.c["trim"])
            k = max(2, round((u1 - u0) / 0.95))
            w.frame(u0 + 0.03, u1 - 0.03, a, z, d - 0.03, WHITE, bars=[i / k for i in range(k + 1)][1:-1])


def joints(tm, o, u, n, u0, u1, base, j):
    k = math.ceil((tm.y0 - base) / j["pitch"])
    while base + k * j["pitch"] < tm.y1:
        y = base + k * j["pitch"]
        if k > 0 and y - j["h"] > tm.y0:
            tm.add_box("V4Trim", o, u, n, UP, u0, u1, y - j["h"], y, 0.0, 0.03, P.hex_to_rgb_lin(j["color"]))
        k += 1


ZONES = (("ribbon", "curtain"), ("curtain", "curtain"), ("glass", "curtain"), ("strip", "tenement_strip_window"), ("bay window", "bay_window"), ("balcon", "balcony_band_rail"),
         ("recess", "recess"), ("window", "plain_punched_wall"), ("punched", "plain_punched_wall"), ("slot", "plain_punched_wall"))


@template
def facade_column_mix(w):
    """A wall divided into upright zones, each with a template of its own (t["columns"]: metres from the left end of the side, seen from outside)."""
    zones = w.t.get("columns") or []
    at = 0.0
    cuts = sorted(((max(0.0, w.left - z1), min(w.w, w.left - z0), kind, *more) for z0, z1, kind, *more in zones), key=lambda z: z[:2])       # u runs from right to left
    for u0, u1, kind, *more in cuts:
        if u1 - max(u0, at) < 0.25:
            continue
        u0 = max(u0, at) if u0 - at > 0.25 else at
        if u0 > at:
            w.part(at, u0, w.t).holes([])
        use = next((t for word, t in ZONES if word in kind.lower() and not kind.lower().startswith(("blank with", "tan wall with"))), None)
        t = dict(w.t)
        size = re.search(r"([\d.]+) x ([\d.]+)", kind)
        if size and use in (None, "plain_punched_wall"):
            ww, wh = float(size[1]), float(size[2])
            use, cols = "plain_punched_wall", 2 if "two " in kind else 1
            t |= {"win": {"w": ww, "h": wh, "sill": 0.95}, "bw": (u1 - u0) / cols}
        if more:                                            # its window in numbers (describe_facades.py): size, sill and how many side by side in the whole zone
            t |= {"win": more[0], "bw": (more[0].get("full") or u1 - u0) / max(1, more[0].get("n", 1)) if use == "plain_punched_wall" else t.get("bw")}
        if u1 > w.w - 0.25:
            u1 = w.w
        z = w.part(u0, u1, t)
        if use is None or use == "recess" or u1 - u0 < 0.7:
            if "dark" in kind:                              # its own dark finish, where the description has one
                z.c["wall"] = z.c["accent"] if sum(z.c["accent"]) < 0.6 * sum(z.c["wall"]) else P.tint(z.c["wall"], 0.55)
            elif use == "recess":
                z.c["wall"] = P.tint(z.c["wall"], 0.7)
            z.holes([])
            if use is None and "blank" in kind and w.t.get("joint"):
                joints(z.mb, z.o, z.u, z.n, 0.0, z.w, w.t["base"], w.t["joint"])
        elif use == "curtain":
            curtain(z)
        elif use == "balcony_band_rail":
            z.c["trim"] = z.c["accent"] if "orange" in kind else z.c["trim"]
            balcony_band_rail(z, metal="metal" in kind)
        else:
            NEW[use](z)
        at = u1
    if w.w - at > 0.005:
        w.part(at, w.w, w.t).holes([])


def curtain(w):
    """Glass wall with floor bands and mullions."""
    rows = [(0.06, w.w - 0.06, w.y0 + f * w.fh + 0.35, w.y0 + (f + 1) * w.fh - 0.05) for f in range(w.k)]
    rows = w.clear(rows)
    w.holes(rows, 0.08)
    k = max(1, round(w.w / 1.3))
    for u0, u1, a, b in rows:
        w.frame(u0, u1, a, b, -0.08, DARK, bars=[i / k for i in range(1, k)])


def spec_tiers(s, h, mode):
    """The description's tiers with the template to use in this mode, sides spelled out."""
    out = []
    for t in s["tiers"]:
        for side in "NESW":
            o = t.get("sides", {}).get(side, {})
            q = {k: v for k, v in t.items() if k != "sides"} | o
            if "asm" in o and "want" not in o:
                q["want"] = None
            line = next((v["joint"] for v in t.get("sides", {}).values() if v.get("joint")), None)      # a floor line runs round the building
            if line and mode == "fitted":
                q |= {"joint": line, "base": s.get("base_hkpd", 0.0)}
            if "columns" in o and mode == "fitted":
                q["want"] = "facade_column_mix"
            elif q.get("want") == "facade_column_mix":
                q["want"] = "bay_window" if q["asm"] == "cantilever_bay_windows" else "plain_punched_wall"
            q["use"] = q["want"] if mode == "fitted" and q.get("want") in NEW else q["asm"]
            if q.get("blank") or not q.get("win") and q.get("fit") == 3 and q["asm"] == "recessed_utility_stack":
                q["use"] = None
            t = t | {side: q}
        out.append(t)
    return out


class Around:
    """What stands beside a wall at a height: other buildings of this block and the next ones, by their storey bands."""

    def __init__(self, fitted, lean):
        self.items = [(bid, y0, y1, g) for bid, bs in fitted.items() for y0, y1, g in bs]
        self.items += [("slope", w[0], w[1], Polygon(w[2:])) for ws in lean.values() for w in ws]      # nothing hangs on the wall behind a sloping front
        self.tree = shapely.STRtree([g for *_, g in self.items])

    def hidden(self, bid, p, y):
        return any(self.items[k][0] != bid and self.items[k][1] - 0.3 <= y <= self.items[k][2] for k in self.tree.query(Point(p), predicate="intersects"))


def neighbours(block):
    _, i, j = block.split("_")
    mine = shapely.unary_union([shape(r["footprint_geometry"]).buffer(4) for r in B.placements.manifest(block)["buildings"]])
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            f = B.BLOCKS / f"block_{int(i) + a}_{int(j) + b}.json"
            if (a or b) and f.exists():
                yield from (r for r in B.placements.manifest(f.stem)["buildings"] if shape(r["footprint_geometry"]).intersects(mine))


def side_name(n, bearing):
    """The side a wall belongs to: the one whose real compass bearing is nearest."""
    b = math.degrees(math.atan2(n[0], -n[1]))
    return min(bearing, key=lambda k: abs((b - bearing[k] + 180) % 360 - 180))


def facade(mb, bid, a, b, n, y0, y1, c0, c1, base, tiers, gtop, ground_rgb, around, street, storeys, side, left, floor, bearing, adds):
    """One flat wall from y0 to y1: its ground storey, whole storeys of templates, and plain wall for what is left."""
    L = float(np.hypot(*(b - a)))
    mid = (a + b) / 2
    mb0 = mb
    lo = y0
    if gtop > y0:                                   # street storey: plain, the shopfront layer goes in front of it
        quad_wall(mb, "V4Ground", a, b, y0, min(gtop, y1), n, ground_rgb)
        lo = min(gtop, y1)
    e = (b - a) / L
    at, k = lo, 0
    look = [tiers[ti][side] for *_, ti in storeys]
    # A wall that starts or ends inside a storey still has that storey's windows if they fit; the pilot's templates need whole storeys.
    whole = [sa > lo - 0.12 and sb < y1 + 0.12 for sa, sb, _ in storeys]
    fits = [(w or t["use"] in NEW and min(sb, y1) - max(sa, lo) > 1.3) and sa > floor - 0.15 for w, t, (sa, sb, _) in zip(whole, look, storeys)]
    free = [ok and t["use"] is not None and L >= 1.2
            and not any(around.hidden(bid, a + e * (L * f) + n * 0.7, (sa + sb) / 2) for f in (0.15, 0.5, 0.85))
            for ok, t, (sa, sb, _) in zip(fits, look, storeys)]

    def fill(p0, p1):                               # plain wall, in the colour of the storey it belongs to
        for q, (sa, sb, _) in enumerate(storeys):
            c, d = max(p0, sa if q else -1e9), min(p1, sb if q < len(storeys) - 1 else 1e9)
            if d - c > 1e-3:
                quad_wall(mb, "V4Wall", a, b, c, d, n, P.hex_to_rgb_lin(look[q]["wall"]))

    while k < len(storeys):
        if not free[k]:
            k += 1
            continue
        t, ti, m = look[k], storeys[k][2], k
        while m < len(storeys) and free[m] and storeys[m][2] == ti and abs(storeys[m][1] - storeys[m][0] - storeys[k][1] + storeys[k][0]) < 0.02:
            m += 1
        ya, yb = max(lo, storeys[k][0]), min(y1, storeys[m - 1][1])
        fill(at, ya)
        ym = (ya + yb) / 2
        ends = [c and not around.hidden(bid, q + n * 0.25 + d * 0.25, ym) for c, q, d in ((c0, a, -e), (c1, b, e))]
        # A band goes round the corner only where the wall round the corner carries it on.
        ends = [c and tiers[ti][side_name(d, bearing)]["use"] == t["use"] for c, d in zip(ends, (-e, e))]
        tm = Trim(mb, L, ya, yb, *ends, adds, floor)
        if t["use"] in NEW:
            s0, s1 = (ya if whole[k] else storeys[k][0]), (yb if whole[m - 1] else storeys[m - 1][1])
            NEW[t["use"]](Wall(tm, a, b, n, s0, s1, m - k, t, f"{bid}:{ti}:{mid.round(1)}", street, left, min(0.9, L * 0.4)))
        else:
            P.build_tier_wall(tm, t["use"], v3(a), v3(b), ya, yb, v3(n), v3(e), *(P.hex_to_rgb_lin(t[c]) for c in ("wall", "trim", "accent", "glass")),
                              (yb - ya) / (m - k), t.get("bw") or 3.0, t.get("ac", 0.3), t.get("gr", 0.3), bid, ti, int(mid[0] * 10 + mid[1] * 7), street, 0)
        at, k = yb, m
    fill(at, y1)
    if L > 1:                                       # thin coloured lines across a plain wall, every pitch metres above the base
        for q, (sa, sb, ti) in enumerate(storeys):
            j = look[q].get("joint")
            if j and look[q]["use"] is None:
                joints(Trim(mb, L, max(sa, lo), min(sb, y1), c0, c1, adds), v3(a), v3(e), v3(n), 0, L, base, j)


def storey_grid(bs, tiers, b, gtop, roof, ledges=()):
    """[(y0, y1, tier)] for the whole building: storeys start anew at the ground floor's top, at every surveyed canopy (it marks a floor), at every
    overhang or terrace and at every tier, so that rows of windows line up round the building and none is cut by a change of shape."""
    big = max(p.area for *_, p in bs)
    breaks = [gtop, roof]
    foot = max(b, bs[0][0])
    if gtop > foot + 2.2:
        breaks.append(foot)
    steps = [(-p.symmetric_difference(q).area, y1) for (y0, y1, p), (_, _, q) in zip(bs, bs[1:]) if p.symmetric_difference(q).area > 0.05 * big]
    for y in list(ledges) + [y for _, y in sorted(steps)] + [b + t["y"][0] for t in tiers[1:]]:
        if y < roof - 1 and y > min(breaks) + 1 and all(abs(y - z) > 2.4 for z in breaks):
            breaks.append(y)
    breaks.sort()
    tier = lambda y: max((i for i, t in enumerate(tiers) if b + t["y"][0] <= y), default=0)
    out = []
    for c, d in zip(breaks, breaks[1:]):
        if d - c < 0.5:
            continue
        fh = tiers[tier((c + d) / 2)].get("fh") or 3.2
        n = max(1, round((d - c) / fh))
        if n == 1 and d - c > 5.4:                      # one storey as high as two
            n = 2
        out += [(c + (d - c) * i / n, c + (d - c) * (i + 1) / n, tier(c + (d - c) * (i + 0.5) / n)) for i in range(n)]
    y, fh = roof, tiers[-1].get("fh") or 3.2                     # stair houses and tank rooms
    while y + 2.2 < bs[-1][1]:
        out.append((y, y + min(fh, bs[-1][1] - y), len(tiers) - 1))
        y = out[-1][1]
    return out or [(gtop, max(gtop + 0.5, bs[-1][1]), 0)]


def read_glb(path, centre):
    """[(material, positions, triangles, colours, uv, uv2, normals)] in world space, all of them always there."""
    import struct
    b = path.read_bytes()
    k = struct.unpack("<I", b[12:16])[0]
    js, blob = json.loads(b[20:20 + k]), b[28 + k:]

    def get(i):
        a = js["accessors"][i]
        v, w = js["bufferViews"][a["bufferView"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        t = np.dtype({5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]])
        assert v.get("byteStride", w * t.itemsize) == w * t.itemsize
        x = np.frombuffer(blob, t, a["count"] * w, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, w)
        return x / np.iinfo(t).max if a.get("normalized") else x
    out = []
    for m in js["meshes"]:
        for q in m["primitives"]:
            a = q["attributes"]
            out.append((js["materials"][q["material"]]["name"], get(a["POSITION"]) + centre, get(q["indices"]).reshape(-1, 3).astype(int), get(a["COLOR_0"]), get(a["TEXCOORD_0"]), get(a["TEXCOORD_1"]), get(a["NORMAL"])))
    return out


def street_storey(block, rows):
    """The street storey as the game has it: the finished shells, cut level where each building's shop storey ends. That storey carries all the
    street work (set-back fronts, arcades, freed pavements, door steps), and the shops and signs are measured to it.
    Returns {id: cut height} and the surfaces below the cuts, every attribute kept."""
    import integrity
    centre = np.array(B.placements.manifest(block)["center"], float)
    raw = [q for q in read_glb(B.OUT / f"{block}.glb", centre) if len(q[2]) and "todo" not in q[0].lower()]
    M = integrity.Mesh([q[:6] for q in raw])
    # The same triangles once more with every attribute: position, normal, uv, uv2, colour of each corner.
    A = np.concatenate([np.concatenate([q[1], q[6], q[4], q[5], q[3]], 1)[q[2]] for q in raw])
    A = A[np.linalg.norm(np.cross(A[:, 1, :3] - A[:, 0, :3], A[:, 2, :3] - A[:, 0, :3]), axis=1) > 1e-8]
    assert len(A) == len(M.T)
    M.corners = A
    own = integrity.owners(M, [{"id": r["id"], "fp": shape(r["footprint_geometry"]).buffer(0)} for r in rows], [B.load(r)[0] for r in rows])
    ground = np.array(["Ground" in n for n in M.names])[M.mat] & (np.abs(M.n[:, 1]) < 0.3)
    top = {r["id"]: float(np.quantile(M.T[ground & (own == k)][..., 1].max(1), 0.9)) for k, r in enumerate(rows) if M.area[ground & (own == k)].sum() > 4}
    return top, own, M


LONG, THIN = 2.6, 0.06                                                         # m, see template_storey


def template_parts(g, top, joined):
    """What of g, a difference between two outlines, is a part of its own: where the house above goes on in the same way (joined: it is there; else: it is
    missing there too), and of the rest only pieces that are long enough. Judged apart, so that nothing small comes along on the edge of an overhang."""
    out = []
    for h, like_above in ((g.intersection(top), joined), (g.difference(top), not joined)):
        for q in B.polys(opened(h, 0.1)):
            e = np.diff(np.array(q.minimum_rotated_rectangle.exterior.coords)[:3], axis=0)
            if like_above or float(np.hypot(*e.T).max()) >= LONG:
                out.append(q)
    return shapely.unary_union(out) if out else Polygon()


def floor_plan(bs, cut):
    """The lowest outline of a building that is a floor of it, not a sliver of a ledge or step at its foot."""
    low = [g for y0, _, g in bs if y0 < cut + 1] or [bs[0][2]]
    return next(g for g in low if g.area >= 0.5 * max(q.area for q in low))


def template_outlines(a):
    """The outlines of one street storey, [(from, to, outline)], from the ground to well over the cut; None where the survey gives none."""
    T, fp, cut, g, upper = a
    ys = np.arange((float(g.min()) if len(g) else T[..., 1].min()) + 0.4, cut + 1.6, 0.1) + 0.013
    cuts = [opened(section(T, y, fp), 0.08) for y in ys]
    sound = [i for i, c in enumerate(cuts) if c.area > 0.35 * fp.area]
    if cut - (g.max() if len(g) else T[..., 1].min()) < 2.3 or not sound or ys[sound[0]] > cut - 2:
        if upper is None or cut - (g.max() if len(g) else T[..., 1].min()) < 2.3:
            return None
        cuts, sound = [upper] * len(ys), list(range(len(ys)))                  # the survey is too broken here to give an outline: the line of the floors above
    i0 = sound[0]                                                          # lower down the hill is before it
    low = [i for i in range(i0, len(ys)) if ys[i] < ys[i0] + 1.8 and cuts[i].area > 0.35 * fp.area][::2] or [i0]
    foot = min((cuts[i] for i in low), key=lambda c: sum(c.symmetric_difference(cuts[j]).area for j in low))
    top = min((c for y, c in zip(ys, cuts) if y > cut + 0.3 and c.area > 0.35 * fp.area), key=lambda c: abs(c.area - cuts[-1].area), default=foot).simplify(0.06).buffer(0)
    bs = []
    for y, c in zip(ys[i0:], cuts[i0:]):
        c = c if c.area > 0.35 * fp.area else bs[-1][2] if bs else foot
        p = foot.union(template_parts(c.difference(foot), top, True)).difference(template_parts(foot.difference(c), top, False))
        if bs and opened(p.symmetric_difference(bs[-1][3]), THIN).area < 0.25:
            bs[-1][1] = y + 0.05
        else:
            bs.append([y - 0.05, y + 0.05, p, p])
    bs = [q for q in bs if q[1] - q[0] > 0.15] or bs[:1]                   # a single cut between two shapes
    for a, b in zip(bs, bs[1:]):
        a[1] = b[0] = (a[1] + b[0]) / 2
    bs[0][0] = min(ys[i0], float(g.min()) if len(g) else ys[i0]) - 0.6
    bs[-1][1] = cut + 3.0                                                  # cut_below ends it
    # one clean outline each; the lines of the wall are the same in all of them
    base = shapely.set_precision(area(foot.simplify(0.06)), 0.005)
    plans = [area(shapely.set_precision(area(base.union(template_parts(p.difference(base), top, True)).difference(template_parts(base.difference(p), top, False))), 0.005)) for *_, p, _ in bs]
    plans = [opened(shapely.unary_union([Polygon(q.exterior, [h for h in q.interiors if Polygon(h).area > 1]) for q in B.polys(p)]), 0.05) for p in plans]
    return [(q[0], q[1], p) for q, p in zip(bs, held(plans)) if not p.is_empty]


def template_storey(M, own, rows, level, gf, upper, plans_out=None):
    """The street storey built from templates: straight walls on clean outlines, never the survey's own triangles, so its lumps cannot come along.
    There are four parts, each an upright extrusion with a flat top and underside:
      wall and pillars   what stands on the ground (the outline most cuts between 0.4 and 2.2 m agree on)
      overhang, recess   what belongs to the house above as well, however small
      canopy, set-back   anything else only if it runs for LONG metres or more
    A box, bracket, pillar head or bit of a board is none of these and is not built; signs and ads are models of their own.
    level: {building: top of its street storey}. upper: {building: outline of the floors above}, taken where the cuts give none. A storey too low
    for a template keeps the survey (returned as "kept").
    Returns the owner list, {building: outline at the top of the storey}, {building: what was built} and the kept ones."""
    A, mat, new, new_o, tops, made, kept = M.corners, M.mat, [], [], {}, {}, []
    drop, ground = np.zeros(len(A), bool), M.names.index(street_level.GROUND)
    jobs = []
    for k, r in enumerate(rows):
        bid, mine = r["id"], own == k
        if bid not in level or bid in integrity.not_buildings():
            continue
        T, fp, cut = A[mine][..., :3].astype(float), shape(r["footprint_geometry"]).buffer(0), level[bid]
        ring = np.array(fp.buffer(0.4).exterior.segmentize(2).coords) if fp.geom_type == "Polygon" else np.array(fp.convex_hull.buffer(0.4).exterior.segmentize(2).coords)
        g = np.asarray(gf.height(ring[:, 0], ring[:, 1]), float)
        g = g[np.isfinite(g)]
        jobs.append((k, mine, (T, fp, cut, g, upper.get(bid))))
    with multiprocessing.get_context("fork").Pool(6) as pool:
        done = pool.map(template_outlines, [j[2] for j in jobs], chunksize=1)
    for (k, mine, (_, _, cut, *_)), found in zip(jobs, done):
        bid = rows[k]["id"]
        if found is None:
            kept.append(bid)
            continue
        bs, plans = [q[:2] for q in found], [q[2] for q in found]
        like = A[mine & (mat == ground)]
        like = like[np.linalg.norm(np.cross(like[:, 1, :3] - like[:, 0, :3], like[:, 2, :3] - like[:, 0, :3]), axis=1).argmax()]
        walls = {}
        for (y0, y1), p in zip(bs, plans):
            for a, c, n, *_ in sides(p):
                walls.setdefault((*a.round(3), *c.round(3)), []).append([y0, y1, n]) if not (q := walls.get((*a.round(3), *c.round(3)))) or abs(q[-1][1] - y0) > 1e-6 else q[-1].__setitem__(1, y1)
        for key, L in walls.items():
            a, c = np.array(key[:2]), np.array(key[2:])
            w = float(np.hypot(*(c - a)))
            for y0, y1, n in L:
                new.append(street_level.square(like, [(v3(a, y0), (0, y0)), (v3(c, y0), (w, y0)), (v3(c, y1), (w, y1)), (v3(a, y1), (0, y1))], v3(n)))
                new_o += [k, k]
        for (_, y), p, q in [((0, bs[0][0]), Polygon(), plans[0]), *zip(bs, plans, plans[1:])]:              # the first: its floor, under the pavement
            for g_, up in ((p.difference(q), 1.0), (q.difference(p), -1.0)):
                for t in B.triangulate(shapely.set_precision(opened(g_, 0.01), 0.001)):
                    x = np.array([like[0]] * 3)
                    x[:, :3], x[:, 3:6], x[:, 6:8] = [(a, y, b) for a, b in t], (0, up, 0), t
                    new.append((x if np.cross(x[1, :3] - x[0, :3], x[2, :3] - x[0, :3])[1] * up > 0 else x[::-1])[None])
                    new_o.append(k)
        drop |= mine
        if plans_out is not None:
            plans_out[bid] = [(y0, y1, p) for (y0, y1), p in zip(bs, plans)]
        tops[bid] = next(p for (y0, y1, *_), p in zip(bs, plans) if y0 < cut <= y1)
        made[bid] = [(round(y0 - bs[0][0] - 0.6, 1), round(p.area, 1), len(B.polys(p))) for (y0, *_), p in zip(bs, plans) if y0 < cut]
    if new:
        X = np.concatenate(new)
        A, mat, own = np.concatenate([A[~drop], X]), np.r_[mat[~drop], np.full(len(X), ground)], np.r_[own[~drop], new_o]
    M.corners, M.T, M.mat = A, A[..., :3], mat
    return own, tops, made, kept


def cut_below(block, M, own, rows, level):
    """[(material, positions, normals, uv, uv2, colour, index)] of the shells below level[id]; buildings without a level are left out."""
    lim = np.array([level.get(r["id"], -1e9) for r in rows])[own]
    out = []
    for m, name in enumerate(M.names):
        t = np.where((M.mat == m) & (M.T[..., 1].min(1) < lim - 1e-4))[0]
        done = []
        for tri, y in zip(M.corners[t], lim[t]):
            poly = []
            for p, q in zip(tri, np.roll(tri, -1, 0)):
                if p[1] <= y:
                    poly.append(p)
                if (p[1] <= y) != (q[1] <= y):
                    poly.append(p + (q - p) * (y - p[1]) / (q[1] - p[1]))
            done += [np.array([poly[0], poly[i], poly[i + 1]]) for i in range(1, len(poly) - 1)]
        if done:
            V, inv = np.unique(np.round(np.concatenate(done), 5), axis=0, return_inverse=True)
            f = lambda a, b: V[:, a:b].astype(np.float32)
            out.append((name, V[:, :3], f(3, 6), f(6, 8), f(8, 10), np.clip(V[:, 10:14], 0, 1), inv.reshape(-1)))
    return out


def join(path, surfaces, centre):
    """Adds the street storey's surfaces to a finished GLB."""
    import struct
    b = path.read_bytes()
    k = struct.unpack("<I", b[12:16])[0]
    js, blob = json.loads(b[20:20 + k]), bytearray(b[28 + k:28 + k + struct.unpack("<I", b[20 + k:24 + k])[0]])

    def acc(a, typ, comp, **more):
        blob.extend(b"\0" * (-len(blob) % 4))
        js["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": 34963 if typ == "SCALAR" else 34962})
        blob.extend(a.tobytes())
        js["accessors"].append({"bufferView": len(js["bufferViews"]) - 1, "componentType": comp, "count": len(a), "type": typ, **more})
        return len(js["accessors"]) - 1
    for name, p, n, uv, uv2, c, idx in surfaces:
        p = (p - centre).astype(np.float32)
        js["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}})
        js["meshes"][0]["primitives"].append({"attributes": {"POSITION": acc(p, "VEC3", 5126, min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": acc(n, "VEC3", 5126),
            "TEXCOORD_0": acc(uv, "VEC2", 5126), "TEXCOORD_1": acc(uv2, "VEC2", 5126), "COLOR_0": acc(np.rint(c * 65535).astype(np.uint16), "VEC4", 5123, normalized=True)},
            "indices": acc(idx.astype(np.uint32), "SCALAR", 5125), "material": len(js["materials"]) - 1})
    blob.extend(b"\0" * (-len(blob) % 4))
    js["buffers"][0]["byteLength"] = len(blob)
    t = json.dumps(js, separators=(",", ":")).encode()
    t += b" " * (-len(t) % 4)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(blob)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def build(block, spec, out, mode, street=False):
    man = B.placements.manifest(block)
    centre = np.array(man["center"], float)
    gf = GroundFacts()
    if gf.tile(*map(int, block.split("_")[1:])) is None:
        raise SystemExit(f"no ground facts for {block} in {gf.cache_dir}: run tools/city/build_ground.py first")
    with multiprocessing.get_context("fork").Pool(6) as pool:
        done = pool.map(fit, [*man["buildings"], *neighbours(block)], chunksize=1)
    fitted, base, extras = {d[0]: d[1] for d in done}, {d[0]: d[2] for d in done}, {d[0]: d[3] for d in done}
    lean = {d[0]: d[4] for d in done if d[4]}
    print("sloping fronts:", {k: [(round(w[0], 1), round(w[1], 1)) for w in v] for k, v in lean.items()})
    around = Around(fitted, lean)
    level = {}
    keep = set(json.loads((ROOT / "tools/source/city/landmarks.json").read_text())["models"]) | set(spec.get("keep", []))
    if street:
        level, own, M = street_storey(block, man["buildings"])
        own, cleared = street_level.clear_shop_walls(M, own, man["buildings"], block)
        print("walls in front of shops removed:", *cleared, sep="\n  ")
        own, flat_ = street_level.flat_fronts(M, own, man["buildings"], block, gf, level)
        for bid in keep:                                # its street storey stays as well
            level.pop(bid, None)
        own, tops, made, kept = template_storey(M, own, man["buildings"], level, gf, {k: floor_plan(v, level.get(k, base[k] + 5)) for k, v in fitted.items()})
        print("street storey from templates [(from, m2, pieces)]:", *made.items(), sep="\n  ")
        print("street storey as surveyed, too low for a template:", *kept)
        own, bumps = street_level.clear_bumps(M, own, man["buildings"], block, level, kept)
        print("small things taken off the walls:", *bumps, sep="\n  ")
        print("fronts made flat:", *({k: v for k, v in q.items() if k != "plan"} for q in flat_), sep="\n  ")
    mb = P.MeshBuilder(MATS)
    facts = []
    for r in man["buildings"]:
        bid, s = r["id"], spec["buildings"][r["id"]]
        bs, b = list(fitted[bid]), base[bid]
        if street and bid in integrity.not_buildings():
            fp = [shape(q["footprint_geometry"]).buffer(0) for q in man["buildings"] if q["id"] != bid]
            street_level.pergola(mb, r, *B.load(r), fp, gf, P.hex_to_rgb_lin)
            level[bid] = -1e9                           # nothing of the game's solid slab stays
            continue
        if bid in keep:                                 # a landmark, or a building that no template suits
            level[bid] = 1e9
            continue
        if s["tiers"][-1]["y"][1] < 3:                  # a pergola, a shelter: as surveyed
            c = P.hex_to_rgb_lin(s["tiers"][0]["wall"])
            if street:
                level[bid] = 1e9                        # the game's own, whole
                continue
            for t in B.load(r)[0]:
                mb.add_tri("V4Trim", *t, c)
            continue
        mixed = any("bay" in z[2] for t in spec_tiers(s, 0, mode) for k in "NESW" if t[k]["use"] == "facade_column_mix" for z in t[k].get("columns") or [])
        plan = bs[0][2]
        ring = np.array(plan.convex_hull.buffer(0.4).exterior.segmentize(2).coords)
        g = np.asarray(gf.height(ring[:, 0], ring[:, 1]), float)
        g = g[np.isfinite(g)]
        gmin, gmax = (float(g.min()), float(np.median(g))) if len(g) else (b, b)
        raised = not len(g) or b > float(g.max()) + 2.5         # no ground beside it: it stands on a podium
        foot = b - 0.2 if raised else min(b, gmin) - 0.3
        bs[0] = (foot, bs[0][1], bs[0][2])
        cut = level.get(bid)
        while cut is not None and len(bs) > 1 and bs[-1][0] < cut + 1 and bs[-1][1] - bs[-1][0] < 2.2 and bs[-1][2].area < 0.4 * bs[-2][2].area:
            bs.pop()                                    # a hatch or a rim on a building of one storey: it ends at its roof
        if cut is not None and bid in tops and not raised and cut > bs[-1][1] - 1.5:             # hardly more than one storey: the template ends just under its roof
            low = [y1 for (_, y1, p), (*_, q) in zip(bs, bs[1:]) if q.area < 0.8 * p.area and y1 > b + 2.5]
            cut = level[bid] = min([cut, *low, bs[-1][1]]) - 0.1
        elif cut is not None and raised or cut is not None and cut > bs[-1][1] - 1.5:
            cut = level[bid] = None if raised else 1e9  # it stands on a podium: no street storey; or it is hardly more than one: the game's own
        if cut == 1e9:
            continue
        if cut is None:
            level.pop(bid, None)
        else:                                           # above the cut only; a canopy the cut would split stays whole, below it
            for y0, y1, *_ in sorted(extras[bid], key=lambda x: x[0]):
                if y0 - 0.05 < cut < y1 + 0.02:
                    cut = y1 + 0.02
            level[bid] = cut
            foot = cut
            bs = [(max(y0, cut), y1, p) for y0, y1, p in bs if y1 > cut + 0.02]
            extras[bid] = [x for x in extras[bid] if x[0] > cut]
            if len(bs) > 1 and bs[0][1] - bs[0][0] < 0.5:                      # a sliver of the storey below: the upper floors start here
                bs[:2] = [(bs[0][0], bs[1][1], bs[1][2])]
        if cut is not None and bid in tops:             # nothing hangs in the air
            alone = held([tops[bid], *(p for *_, p in bs)])[1:]
            bs = [(y0, y1, p) for (y0, y1, _), p in zip(bs, alone) if not p.is_empty] or bs
        else:
            bs = [(y0, y1, p) for (y0, y1, _), p in zip(bs, held([p for *_, p in bs])) if not p.is_empty]
        extras[bid] = [x for x in extras[bid] if x[2].buffer(0.05).intersection(shapely.unary_union([p for y0, y1, p in bs if y0 < x[1] and y1 > x[0]])).area > 0.04]
        T, fp = B.load(r)[0], shape(r["footprint_geometry"]).buffer(0)
        low = next((y for y in np.arange(b + 0.3, bs[0][1], 0.25) if section(T, y, fp).area > 1.2), b)
        if cut is None and low > b + 2 and not raised:                  # the survey is open below: what was filled in from above may not stand on the pavement
            walk = B.ground_floors._street(bs[0][2].buffer(4), (1, 2, 6)).buffer(-0.2)
            inner = clean(opened(bs[0][2].difference(walk), 0.25))
            if bs[0][2].difference(inner).area > 2 and inner.area > 0.4 * bs[0][2].area:
                bs[0:1] = [(foot, low - 0.1, inner), (low - 0.1, bs[0][1], bs[0][2])]
                print(bid, "stands back from the pavement below", round(float(low - b), 1), "m")
        gr = s["ground"]
        gtop = cut if cut is not None else b + (gr.get("y0") or 0.0) + gr["h"] if gr["h"] else foot
        tiers = spec_tiers(s, bs[-1][1] - b, mode)
        roof = max(y1 for _, y1, g_ in bs if g_.area > 0.3 * max(q.area for *_, q in bs))
        st = storey_grid(bs, tiers, b, gtop, roof, [x[0] for x in sorted(extras[bid], key=lambda x: -x[2].area) if x[3] == "ledge" and x[2].area > 2])
        rgb = {k: P.hex_to_rgb_lin(v) for k, v in (("ground", s["ground"]["wall"]), ("roof", s.get("roof", "#9a978f")))}
        before = mb.stats()["tris"]
        # walls: a side that runs on through several bands is one wall
        walls = {}
        for y0, y1, p in bs:
            for a, c, n, o0, o1 in sides(p):
                key = (*a.round(2), *c.round(2))
                if key in walls and abs(walls[key][-1][1] - y0) < 1e-6:
                    q = walls[key][-1]
                    walls[key][-1] = (q[0], y1, q[2], q[3] and o0, q[4] and o1)
                else:
                    walls.setdefault(key, []).append((y0, y1, n, o0, o1))
        right = {k: np.array([math.cos(math.radians(v)), math.sin(math.radians(v))]) * -1 for k, v in s["bearing"].items()} if "bearing" in s else {}
        plan_pts = np.vstack([np.array(q.exterior.coords) for *_, g_ in bs[:max(1, len(bs) // 2 + 1)] for q in B.polys(g_)])
        zero = {k: (plan_pts @ v).min() for k, v in right.items()}
        for key, parts in walls.items():
            a, c = np.array(key[:2]), np.array(key[2:])
            for y0, y1, n, o0, o1 in parts:
                m = (a + c) / 2 + n * 3
                seen = bool(int(gf.cls([m[0]], [m[1]])[0])) or not around.hidden(bid, m, y0 + 1)
                side = side_name(n, s["bearing"])
                shop = side in (gr.get("sides") or []) and gr["h"]
                foot3 = np.array([a * (1 - f) + c * f + n for f in (0.05, 0.5, 0.95)])
                h = float(np.max(np.asarray(gf.height(foot3[:, 0], foot3[:, 1]), float)))
                facade(mb, bid, a, c, n, y0, y1, o0, o1, b, tiers, gtop if shop and cut is None else y0, rgb["ground"], around, seen, st, side,
                       float(a @ right[side] - zero[side]), b + 1.5 if raised else h if np.isfinite(h) else y0, s["bearing"], [x[:3] for x in extras[bid] if not (mixed and x[3] == "bay")])
        # floors, ledges and roofs
        flat(mb, "V4Roof", bs[0][2], foot, rgb["roof"], up=False)
        if cut is not None:                             # where the street storey stands out a little beyond the wall above, it gets a top
            lid = (tops[bid] if bid in tops else section(T, cut - 0.03, fp)).difference(bs[0][2])
            if bid not in tops and level.get(bid) is not None:              # not over a front that street_level.flat_fronts has made flat
                lid = lid.difference(shapely.union_all([q["plan"] for q in flat_ if q["side"].startswith(bid)]))
            flat(mb, "V4Trim", opened(area(lid), 0.02), cut, rgb["ground"])
        trim = P.hex_to_rgb_lin(tiers[-1]["trim"])
        wall = P.hex_to_rgb_lin(tiers[-1]["wall"])
        for i, (y0, y1, p) in enumerate(bs):
            above = bs[i + 1][2] if i + 1 < len(bs) else Polygon()
            up, down = p.difference(above), above.difference(p)
            flat(mb, "V4Roof", up, y1, rgb["roof"])
            flat(mb, "V4Wall", down, y1, P.tint(wall, 0.8), up=False)
            deck = opened(up, 0.75)
            if deck.area > 6 and y1 - b > 3:
                rim = opened(up.intersection(p.boundary.buffer(0.2, join_style=2)).intersection(deck.buffer(0.3, join_style=2)), 0.05)
                rim = shapely.set_precision(rim.difference(above.buffer(0.01)), 0.005)
                for q in B.polys(rim):
                    if q.area > 0.15:
                        for a, c, n, *_ in sides(q):
                            quad_wall(mb, "V4Wall", a, c, y1, y1 + PARAPET, n, wall)
                        flat(mb, "V4Trim", q, y1 + PARAPET, trim)
        for y0, y1, a, c, c1, a1 in lean.get(bid, []):              # the sloping front: one face, two ends
            t = next((t for t in tiers if b + t["y"][0] <= (y0 + y1) / 2 < b + t["y"][1]), tiers[-1])
            w = P.hex_to_rgb_lin(t["wall"])
            n = (a + c) / 2 - (a1 + c1) / 2
            side = side_name(n / np.hypot(*n), s["bearing"])
            if (c - a)[0] * n[1] - (c - a)[1] * n[0] > 0:                              # seen from outside, u runs from right to left like on every wall
                a, c, a1, c1 = c, a, c1, a1
            up = v3((a1 - a + c1 - c) / 2 / (y1 - y0)) + UP
            nn = np.cross(v3(c - a), up)
            nn = nn / np.linalg.norm(nn) * np.sign(nn @ v3(n))
            rows = [(p, q, ti) for p, q, ti in st if p > y0 - 0.05 and q < y1 + 0.05]
            t = tiers[rows[0][2]][side] if rows else t
            w = P.hex_to_rgb_lin(t["wall"])
            lo, hi = (rows[0][0], rows[-1][1]) if rows and t["use"] in NEW else (y1, y1)
            for p, q in ((y0, lo), (hi, y1)):
                if q - p > 0.01:
                    at = lambda e, y: v3(e, y0) + up * (y - y0)
                    mb.add_quad("V4Wall", at(a, p), at(c, p), at(c, q), at(a, q), w, nn)
            if hi > lo:
                L = float(np.hypot(*(c - a)))
                f = Wall(Trim(mb, L, lo, hi, False, False), a, c, n / np.hypot(*n), lo, hi, len(rows), t, f"{bid}:slope", True, float(a @ right[side] - zero[side]), 0.5, up)
                f.o, f.n = v3(a) + (UP - up) * y0, nn.astype(np.float32)
                NEW[t["use"]](f)
            for p, q in ((a, a1), (c, c1)):
                o = p - (a + c) / 2
                mb.add_tri("V4Wall", v3(p, y0), v3(q, y0), v3(q, y1), w, v3(o))
            flat(mb, "V4Wall", Polygon([a, c, c1, a1]), y0, w, up=False)
        for y0, y1, q, kind in extras[bid]:
            if mixed and kind == "bay":                 # its zones carry bay windows already
                continue
            t = next((t for t in tiers if b + t["y"][0] <= (y0 + y1) / 2 < b + t["y"][1]), tiers[-1])
            c = {k: P.hex_to_rgb_lin(t[k]) for k in ("wall", "trim", "glass")}
            core = next(p for a0, a1, p in bs if a0 <= (y0 + y1) / 2 <= a1)
            for a, e, n, o0, o1 in sides(q):
                m = (a + e) / 2 + n * 0.05
                if core.buffer(0.02).contains(Point(m)):
                    continue                                 # the side against the building
                if kind == "bay" and np.hypot(*(e - a)) > 0.5:
                    w = Wall(Trim(mb, float(np.hypot(*(e - a))), y0, y1, o0, o1), a, e, n, y0, y1, 1, t, bid, True)
                    h = 0.12 * (y1 - y0)
                    w.holes([(0.08, w.w - 0.08, y0 + h, y1 - h)], 0.06)
                    w.frame(0.08, w.w - 0.08, y0 + h, y1 - h, -0.06, WHITE, [i / max(1, round(w.w / 0.9)) for i in range(1, max(1, round(w.w / 0.9)))])
                else:
                    quad_wall(mb, "V4Trim" if kind == "ledge" else "V4Wall", a, e, y0, y1, n, c["trim" if kind == "ledge" else "wall"])
            flat(mb, "V4Trim", q, y1, c["trim"])
            flat(mb, "V4Trim", q, y0, P.tint(c["trim"], 0.8), up=False)
        facts.append({"id": bid, "add_ons": [[round(y0, 2), round(y1, 2), round(q.area, 1), k] for y0, y1, q, k in extras[bid]], "bands": [[round(y0, 2), round(y1, 2), round(p.area, 1)] for y0, y1, p in bs], "templates": sorted({t[k]["use"] or "plain" for t in tiers for k in "NESW"}),
                      "raised": raised, "tris": mb.stats()["tris"] - before})
    for pr in mb.prims.values():
        pr["pos"] = [np.asarray(q, np.float64) - centre for q in pr["pos"]]
    save(mb, out, block, man)
    if street:
        parts = cut_below(block, M, own, man["buildings"], level)
        join(out / f"{block}.glb", parts + street_level.paving(block, flat_, gf, P.hex_to_rgb_lin), centre)
        T = integrity.read(out / f"{block}.glb", centre).T
        panels, count = street_level.todo_panels(block, T, P.hex_to_rgb_lin, gf, tops)
        join(out / f"{block}.glb", panels, centre)
        print("TODO panels:", count)
        print("street storey:", len(level), "buildings,", sum(len(q[-1]) // 3 for q in parts), "triangles")
    (out / f"{block}_facts.json").write_text(json.dumps({"block": block, "mode": mode, "buildings": facts}, indent=1))
    print(block, mode, mb.stats()["tris"], "triangles,", sum(len(f["bands"]) for f in facts), "storey bands")


def save(mb, out, block, man):
    out.mkdir(parents=True, exist_ok=True)
    mb.export_glb(out / f"{block}.glb", block)
    (out / f"{block}_shells.json").write_text(json.dumps({"block": block, "center": man["center"], "buildings": []}))


def pilot(block, spec, out):
    """The pilot's own generator. Two things tied to its first block are lifted: the 0.93 m grid offset and "a ground floor only below 6 m"."""
    src = Path(P.__file__).read_text()
    old = 'has_gf = (base_world_y < 6.0) or (block_key == "entertainment_hero")'
    assert old in src
    mod = {"__name__": "pilot_as_is", "__file__": P.__file__}
    exec(compile(src.replace(old, "has_gf = spec['ground'][1] > 0"), P.__file__, "exec"), mod)
    man = B.placements.manifest(block)
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(man))
    S = {}
    for r in man["buildings"]:
        s, h = spec["buildings"][r["id"]], spec["buildings"][r["id"]]["tiers"][-1]["y"][1]
        tiers = []
        for t in s["tiers"]:
            q = {k: t[k] for k in ("asm", "wall", "trim", "accent", "glass", "fh", "bw") if t.get(k) is not None}
            q = {"fh": 3.2, "bw": 3.0} | q | {"z": [t["y"][0] / h, t["y"][1] / h], "asm": t["asm"] or "recessed_utility_stack"}
            q["sides"] = {k: ({"asm": "recessed_utility_stack"} if v.get("blank") else {}) | {c: v[c] for c in ("asm", "wall", "trim", "accent", "glass") if v.get(c)} for k, v in t.get("sides", {}).items()}
            tiers.append(q)
        S[r["id"]] = {"ground": (s["ground"]["comp"] or "commercial_lobby", s["ground"]["h"] or 0.0, s["ground"]["wall"]), "tiers": tiers}
    mod["BLOCK_CONFIGS"][block] = {"manifest": str(out / "manifest.json"), "specs": S, "only_bids": None}
    st = mod["build_lod"](0, out, block)
    (out / f"{block}_v4_lod0.glb").rename(out / f"{block}.glb")
    (out / f"{block}_shells.json").write_text(json.dumps({"block": block, "center": man["center"], "buildings": []}))
    (out / "pilot_stats.json").write_text(json.dumps(st))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--street", action="store_true", help="a street storey from templates on the outlines of the game's finished one, with TODO panels")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--mode", choices=("fitted", "old-templates", "pilot"), default="fitted")
    a = ap.parse_args()
    sp = json.loads((a.spec or ROOT / f"tools/source/city/parametric/{a.block}.json").read_text())
    pilot(a.block, sp, a.out) if a.mode == "pilot" else build(a.block, sp, a.out, a.mode, a.street)
