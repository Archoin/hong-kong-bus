#!/usr/bin/env python3
"""Ground floors set back under overhanging upper floors.

Many Hong Kong houses are wider upstairs than at street level: the upper floors hang over the pavement. The Lands Department models
carry the widest floor straight down to the ground, so in the game the wall stands on the pavement. The Highways Department pavement
polygon says where the ground floor really ends. This tool cuts the street storey back to SET_BACK behind that line and leaves the
upper floors as surveyed.

Only a front answered "overhang" or "open pavement" in tools/source/city/setbacks.json is cut. A photo answers which it is, never a size.
A front answered "straight" has no overhang, yet the model covers the pavement: its whole wall, all floors, moves back to the inner edge
of the pavement (owner, 2026-12-23). The front of the model is shifted and the first DEPTH m behind it are pressed together, so ledges,
windows and roof edges move along and nothing has to be patched. "keep" leaves a front as surveyed.

    python tools/city/ground_floors.py find <block> [...]     covered fronts of these blocks, added to the file without an answer
    python tools/city/ground_floors.py build [block ...]      work out the cut of every answered front; then rebuild ground, then shells

build_shells.load applies the cut, so walls, sockets, collision and checks all see the same building; gap_fills paves the strip.
"""
import argparse
import json
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
import shapely.prepared
from shapely.geometry import LineString, Point, Polygon, shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
FILE = ROOT / "tools/source/city/setbacks.json"
SET_BACK = 0.8       # m behind the inner edge of the mapped pavement (owner, 2026-12-23)
CUT = ("overhang", "open pavement")   # the answers that set a front back
MOVE = ("straight",)                  # the answers that move a whole front
DEPTH = 4.0          # m behind a moved front that take up the shift
JOG = 0.2            # m over which a wall that moves only in part steps back
UNDER = 1.0          # m the paving runs on under a moved wall
TOLERANCE = 0.3      # a covered strip narrower than this is survey tolerance, m
MIN_COVER = 1.0      # m2 of pavement a front has to cover,
MIN_BUILDING = 3.0   # and all fronts of a building together
OUT = 0.3            # the cut reaches this far outside the wall, to take the unevenness of the survey with it, m
STOREY = 3.2         # on a sloping street the ceiling over the pavement steps down by a storey
HEADROOM = 3.6       # wherever at least this much stays free under it, m
DOORWAY = 5.0        # the beam over a doorway up to this wide goes with the front beside it, m
RECESS = 1.5         # a shop door stands back this much at most, m
SIDE = 0.15          # and this far past its ends, m
STUB = 1.5           # a piece of old wall this small at the end of a set-back front goes too, m2
LAP = 0.04           # m the side walls run past the new wall
WORKED_OUT = ("cut", "soffit", "wall", "pave", "paver", "opened_m2", "ground_floor_left", "left", "move", "moved_m", "freed_m2")
KEEP = 0.4           # share of the ground floor that has to stay


@lru_cache(1)
def data():
    return json.loads(FILE.read_text()) if FILE.exists() else {"buildings": {}}


def _street(area, roles):
    """Mapped street surfaces near `area`. The strips this tool paves and other filled gaps do not count: they follow from the walls."""
    import build_csdi_roads as R
    S = R.polystore()
    items = [S.items[i] for i in S.query(area)]
    return shapely.union_all([i["geom"] for i in items if R.ROLE[i["ft"]] in roles and not str(i["uid"]).startswith(("gap ", "setback "))] or [Polygon()])


def _paver(core):
    """The paving of the mapped pavement the strip belongs to: the one it covers most of."""
    import build_csdi_roads as R
    S, m2 = R.polystore(), {}
    for i in S.query(core.buffer(0.1)):
        it = S.items[i]
        if R.ROLE[it["ft"]] == 2 and not str(it["uid"]).startswith(("gap ", "setback ")):
            m2[it["paver"]] = m2.get(it["paver"], 0) + it["geom"].intersection(core.buffer(0.1)).area
    return max(m2, key=m2.get) if m2 else ""


def fronts(row, gf):
    """[(side, segments, normal, length, m2 covered, depth)] of the building's walls that stand on mapped pavement, and its section."""
    import build_shells as B
    import placements
    s = shapely.set_precision(placements.solid(row, gf, raw=True), 0)          # off the 2 cm grid of the sections
    fw, st = _street(s.buffer(6), (2,)), _street(s.buffer(6), (1, 2, 6))       # a wall may even stand beyond the pavement, on the road
    c = s.intersection(st).buffer(-TOLERANCE / 2, join_style="mitre").buffer(TOLERANCE / 2, join_style="mitre")
    groups = []
    for p in B.polys(s.simplify(0.1)):
        q = np.array(p.exterior.coords)
        for a, b in zip(q[:-1], q[1:]):
            l = float(np.hypot(*(b - a)))
            if l < 0.3 or LineString([a, b]).distance(st) > SET_BACK:
                continue
            t = (b - a) / l
            n = np.array([t[1], -t[0]])
            n = -n if p.contains(Point(*((a + b) / 2 + 0.05 * n))) else n
            covered = LineString([a, b]).intersection(c.buffer(0.12))
            on = covered.length
            at = [np.array(covered.interpolate(v, normalized=True).coords[0]) for v in (0.2, 0.5, 0.8)] if on > 2 else []     # a long wall may cover pavement at one end only
            if not any(st.intersects(Point(*(x + k * n))) for x in [(a + b) / 2] + at for k in (0.2, 0.5, SET_BACK, 1.2)):        # faces a yard or a light well
                continue
            g = next((g for g in groups if g["n"] @ n > math.cos(math.radians(25))), None)
            if g is None:
                groups.append(g := {"n": n, "seg": [], "on": 0.0, "long": 0.0})
            g["seg"].append((a, b, n))
            g["on"] += on
            if l > g["long"]:
                g["long"], g["n"] = l, n
    out = []
    for g in groups:
        strip = shapely.union_all([Polygon([a, b, b - 6 * n, a - 6 * n]) for a, b, n in g["seg"]])
        near = [p for p in B.polys(c.intersection(strip)) if any(p.distance(LineString([a, b])) < 0.2 for a, b, _ in g["seg"])]
        area = sum(p.intersection(fw).area for p in near)
        deep = sum(p.area for p in near) / max(g["on"], 0.01)
        if area >= MIN_COVER and g["on"] > max(1, deep):        # not the end walls of a covered strip
            out.append({"side": "ESWN"[round(math.degrees(math.atan2(g["n"][1], g["n"][0])) / 90) % 4], "seg": g["seg"], "n": g["n"],
                        "length": g["on"], "m2": area, "depth": deep})
    return out, s


def move_of(row, side, gf):
    """How far the front `side` moves back, all floors: its knots (u, front line d0, shift) in a frame of plan axes t (along the front)
    and g (into the building, along its side walls, so those stay flat). None if it covers no pavement."""
    import build_shells as B
    from scipy.optimize import linprog
    fr, s = fronts(row, gf)
    segs = [q for f in fr if f["side"] == side for q in f["seg"]]
    if not segs:
        return None
    a, b, n = max(segs, key=lambda q: np.hypot(*(q[1] - q[0])))
    o, t = a, (b - a) / np.hypot(*(b - a))
    ends = np.array([p for q in segs for p in q[:2]])
    T = B.load(row, raw=True)[0]
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(N, axis=1)
    m = N[:, [0, 2]] / np.maximum(area, 1e-9)[:, None]
    along = np.c_[-m[:, 1], m[:, 0]]                         # direction of each wall in plan
    c = along @ -n
    ok = (np.abs(c) > math.cos(math.radians(20))) & (np.abs(N[:, 1]) < 0.05 * area)
    g = (along[ok] * (np.sign(c[ok]) * area[ok])[:, None]).sum(0) if area[ok].sum() > 1 else -n
    g = g / np.hypot(*g)
    M = np.linalg.inv(np.c_[t, g])
    q = (ends - o) @ M.T
    q = q[np.lexsort((q[:, 1], q[:, 0]))]
    hull = []                                                # the front line: the outer edge of the front, free of its recesses
    for p in q:
        while len(hull) > 1 and float(np.linalg.det([hull[-1] - hull[-2], p - hull[-2]])) <= 1e-9:
            hull.pop()
        if not hull or p[0] - hull[-1][0] > 0.02:
            hull.append(p)
    slope = lambda a, b: abs(b[1] - a[1]) / (b[0] - a[0])
    while len(hull) > 2 and slope(hull[0], hull[1]) > 0.5:   # a chamfered corner or a wing further back is not this front
        hull.pop(0)
    while len(hull) > 2 and slope(hull[-2], hull[-1]) > 0.5:
        hull.pop()
    if len(hull) < 2:
        return None
    ku, kd = np.array(hull).T
    street = _street(s.buffer(8), (1, 2, 6))
    us = np.linspace(ku[0] + 0.05, ku[-1] - 0.05, max(8, int((ku[-1] - ku[0]) / 0.25)))
    need = []
    for u in us:                                             # how far the street reaches in behind the front line
        x = o + u * t + np.interp(u, ku, kd) * g
        on = LineString([x - 0.3 * g, x + DEPTH * g]).intersection(street)
        need.append(max([0.0] + [max((np.array(c) - x) @ g for c in l.coords) for l in getattr(on, "geoms", [on]) if l.geom_type == "LineString" and not l.is_empty and l.distance(Point(*x)) < 0.5]))
    need = np.array(need)
    # The front line may be a ledge above the street. Where the wall at street level stands further back, only the rest is missing.
    wall = T[np.abs(N[:, 1]) < 0.3 * area]
    v = np.sqrt(np.arange(200) * 0.7549 % 1), np.arange(200) * 0.5698 % 1                                       # even points on a triangle
    w = np.stack([1 - v[0], v[0] * (1 - v[1]), v[0] * v[1]], 1)
    pts = np.concatenate([w[:max(4, min(200, int(np.linalg.norm(np.cross(f[1] - f[0], f[2] - f[0])) * 6)))] @ f for f in wall])
    q = (pts[:, [0, 2]] - o) @ M.T
    h = pts[:, 1] - np.asarray(gf.height(pts[:, 0], pts[:, 2]), float)
    e = q[:, 1] - np.interp(q[:, 0], ku, kd)
    near = (h > 0.3) & (h < 2.5) & (np.abs(e) < 2)
    back = np.array([max(0.0, e[k].min()) if (k := near & (np.abs(q[:, 0] - u) < 0.4)).any() else np.nan for u in us])
    back = np.where(np.isnan(back), 0.0, back)
    need = np.where(need > back, (need - back) / (1 - back / DEPTH), 0.0)
    trim = min(1.5, (us[-1] - us[0]) / 4)                    # the street round the corner counts too at the ends
    ins = (us > us[0] + trim) & (us < us[-1] - trim)
    cap = min(need[ins].max(), np.median(need[ins & (need > 0.05)]) + 0.3) + 0.1 if (ins & (need > 0.05)).any() else 0       # not a side lane or a step in the pavement
    on = np.where((need > 0.05) & (need <= cap))[0]
    if not len(on):
        return None
    lo, hi = us[on[0]], us[on[-1]]
    lo = ku[0] if lo - ku[0] < 1.5 or need[on[0]] < 0.25 else lo - 0.1        # a short rest moves along, a long one stays: the wall steps
    hi = ku[-1] if ku[-1] - hi < 1.5 or need[on[-1]] < 0.25 else hi + 0.1
    k = np.array([lo] + [u for u in ku if lo + 0.5 < u < hi - 0.5] + [hi])
    use = (us >= lo) & (us <= hi) & (need <= cap)
    A = np.array([np.interp(us[use], k, e) for e in np.eye(len(k))]).T         # the least shift, straight between the knots, that clears the street
    r = linprog(A.sum(0) + 1e-6, A_ub=-A, b_ub=-need[use], bounds=[(0, cap + 0.3)] * len(k))
    if r.status:
        return None
    knots = [[u, float(np.interp(u, ku, kd)), v + 0.01] for u, v in zip(k, r.x)]
    if lo > ku[0]:
        knots.insert(0, [lo - JOG, float(np.interp(lo - JOG, ku, kd)), 0.0])
    if hi < ku[-1]:
        knots.append([hi + JOG, float(np.interp(hi + JOG, ku, kd)), 0.0])
    f = lambda v: [round(float(x), 4) for x in v]
    return {"side": side, "o": f(o), "t": f(t), "g": f(g), "knots": [f(v) for v in knots]}


def _shift(moves, P):
    """Plan points P (n, 2) after the moves, all measured where the survey has them."""
    out = P.copy()
    for mv in moves:
        o, t, g, k = np.array(mv["o"]), np.array(mv["t"]), np.array(mv["g"]), np.array(mv["knots"])
        q = (P - o) @ np.linalg.inv(np.c_[t, g]).T
        d = q[:, 1] - np.interp(q[:, 0], k[:, 0], k[:, 1])
        out += (np.interp(q[:, 0], k[:, 0], k[:, 2]) * np.clip(1 - d / DEPTH, 0, 1))[:, None] * g
    return out


def moved(bid, geom):
    """An outline of the building after its fronts moved."""
    mv = data()["buildings"].get(bid, {}).get("move")
    return shapely.transform(shapely.segmentize(geom, 0.25), lambda P: _shift(mv, P)).buffer(0).simplify(0.01) if mv else geom


def _move(moves, T):
    """The triangles T with the fronts moved: split where the shift bends, then shifted."""
    planes = []
    for mv in moves:
        M, o, k = np.linalg.inv(np.c_[mv["t"], mv["g"]]), np.array(mv["o"]), np.array(mv["knots"])
        planes += [(np.array([M[0, 0], 0, M[0, 1]]), u + M[0] @ o) for u in k[:, 0]]
        for (u0, d0, _), (u1, d1, _) in zip(k[:-1], k[1:]):
            if u1 - u0 > JOG + 0.01:
                r = (d1 - d0) / (u1 - u0)
                e = M[1] - r * M[0]
                planes += [(np.array([e[0], 0, e[1]]), e @ o + d0 - r * u0 + x) for x in (0, DEPTH)]
    planes = [(n / np.linalg.norm(n), d / np.linalg.norm(n)) for n, d in planes]
    out = []
    for t in T:
        pieces = [t]
        for n, d in planes:
            v = t @ n - d
            if v.max() > 1e-3 and v.min() < -1e-3:
                pieces = [x for p in pieces for x in _clip(p, n, d) if x is not None and _area(x) > 1e-8]
        out += [np.array([p[0], p[i], p[i + 1]]) for p in pieces for i in range(1, len(p) - 1)] if len(pieces) > 1 else [t]
    out = np.array(out)
    P = out.reshape(-1, 3).copy()
    P[:, [0, 2]] = _shift(moves, P[:, [0, 2]])
    out = P.reshape(-1, 3, 3)
    return out[np.linalg.norm(np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]), axis=1) > 1e-7]


def cut_of(row, sides, gf):
    """What to take out of the street storey: [(plan, height of the ceiling over it)], and the strip to pave."""
    import build_shells as B
    b = data()["buildings"].get(row["id"], {})
    fr, s = fronts(row, gf)                                                    # the walls on the pavement, after the moves
    for f in fr:
        f["seg"] = [(*_shift(b.get("move", []), np.array([p, q])), n) for p, q, n in f["seg"]]
    s = shapely.set_precision(moved(row["id"], s), 0)
    fr = [f for f in fr if f["side"] in sides]
    if not fr:
        return None
    T, base = B.load(row, raw="moved")
    street = _street(s.buffer(6), (1, 2, 6))
    zone = street.buffer(SET_BACK, join_style="mitre").simplify(0.03)
    segs = [q for f in fr for q in f["seg"]]

    def quad(a, b, n, back, out, side):
        t = (b - a) / np.hypot(*(b - a))
        a, b = a - side * t, b + side * t
        return Polygon([a + out * n, a - back * n, b - back * n, b + out * n]).buffer(0)

    def inner(a, b, n):
        """How far behind the wall a-b the street ends, m; not judged at the ends, where the street round the corner counts too."""
        l, deep = np.hypot(*(b - a)), 0.0
        for v in np.arange(min(1.5, l / 2), max(l - 1.5, l / 2) + 0.01, 0.5):
            x = a + (b - a) * v / l
            on = LineString([x, x - 8 * n]).intersection(street)
            deep = max([deep] + [max(np.hypot(*(np.array(c) - x)) for c in g.coords) for g in getattr(on, "geoms", [on]) if g.geom_type == "LineString" and not g.is_empty and g.distance(Point(*x)) < SET_BACK])
        return float(deep)

    ends = np.array([p for a, b, _ in segs for p in (a, (a + b) / 2, b)])
    g_hi = float(np.nanmax(gf.height(ends[:, 0], ends[:, 1])))
    roof = B.main_roof(T, base, float(T[:, :, 1].max()))
    top = g_hi + (4.6 if roof - g_hi > 9 else 3.6)                               # the same street storey as build_shells
    if roof - top < B.MIN_STOREY:
        return {"left": "no upper floor to leave standing"}
    level = {}

    def ceiling(piece, ground):
        """top, or storeys lower on a sloping street, or where the survey itself has upper floors reaching out over the pavement."""
        y = top - STOREY * max(0, int((top - ground - HEADROOM) // STOREY))
        for v in np.arange(ground + 2.5, y, 0.1):
            v = round(float(v), 1)
            if v not in level:
                level[v] = B.slice_at(T, v).buffer(0)
            if level[v].intersection(piece).area > 0.5 * piece.area:
                return v
        return y

    def outer(a, b, n):
        """How far the front stands out beside the wall a-b, m: over a recessed shop door the lintel and the posts have to go too."""
        t, l = (b - a) / np.hypot(*(b - a)), np.hypot(*(b - a))
        near = [(q - a) @ n for c, d, m in segs if m @ n > 0.97 for q in (c, d) if -RECESS < (q - a) @ t < l + RECESS]
        return min(max([0.0] + near), RECESS)

    parts = {}
    for a, b, n in segs:
        far = outer(a, b, n) + OUT
        back, k = inner(a, b, n) + SET_BACK + 0.02, max(1, math.ceil(np.hypot(*(b - a)) / 3))
        for i in range(k):
            c, d = a + (b - a) * i / k, a + (b - a) * (i + 1) / k
            h = np.asarray(gf.height([c[0], d[0]], [c[1], d[1]]), float)
            y = round(ceiling(quad(c + (far + 0.05) * n, d + (far + 0.05) * n, n, 0, 0.6, 0), float(np.nanmax(h)) if np.isfinite(h).any() else g_hi), 1)
            r = quad(c, d, n, back, 0.02, SIDE).intersection(zone).union(quad(c, d, n, 0.05, far, SIDE))
            parts.setdefault(y, []).append(r)
    for y in sorted(parts):                                  # no steps lower than half a storey
        low = next((v for v in sorted(parts) if v < y and y - v < STOREY / 2), None)
        if low is not None:
            parts[low] += parts.pop(y)
    done, out = Polygon(), []
    for y in sorted(parts):                                  # where two parts overlap, the lower ceiling holds
        r = shapely.union_all(parts[y]).buffer(0.3, join_style="mitre").buffer(-0.3, join_style="mitre")          # no pier left at a small notch in the front
        r = r.difference(done).buffer(0)
        r = shapely.union_all([p for p in B.polys(r) if p.area > 0.05] or [Polygon()])
        done = done.union(r)
        if not r.is_empty:
            out.append((r, y))
    for p in B.polys(s.difference(done.buffer(0.01)).intersection(zone).buffer(-0.01).buffer(0.01)):       # a wedge or stub left at the end of a front
        x0, z0, x1, z1 = p.bounds                            # where the side wall runs at a slant: it would stand in the pavement
        if p.area < STUB and max(x1 - x0, z1 - z0) < 2.5 and p.intersection(street).area > 0.3 * p.area and p.distance(done) < 0.05:
            i = min(range(len(out)), key=lambda i: (out[i][0].distance(p) > 0.05, -out[i][0].buffer(0.05).intersection(p).area))
            grown = p.buffer(0.05, join_style="mitre").intersection(s.buffer(OUT, join_style="mitre")).difference(shapely.union_all([q for j, (q, _) in enumerate(out) if j != i] or [Polygon()]))
            out[i] = (shapely.union_all([out[i][0], grown]).buffer(0.02, join_style="mitre").buffer(-0.02, join_style="mitre"), out[i][1])
            done = done.union(out[i][0])
    for i, (q, v) in enumerate(out):                         # a doorway deeper than RECESS has no wall on the pavement, but the beam over it has to go too
        others = shapely.union_all([r for j, (r, _) in enumerate(out) if j != i] or [Polygon()])
        for p in B.polys(B.slice_at(T, v - 0.3).buffer(0).intersection(zone).difference(done.buffer(0.01)).buffer(-0.02, join_style="mitre").buffer(0.02, join_style="mitre")):
            x0, z0, x1, z1 = p.minimum_rotated_rectangle.bounds
            grown = p.buffer(0.05, join_style="mitre")
            if p.area > 0.05 and np.hypot(x1 - x0, z1 - z0) < DOORWAY and len(B.polys(grown.intersection(done))) > 1 and grown.intersects(q):       # held at both ends
                q = q.union(grown.difference(others)).buffer(0.02, join_style="mitre").buffer(-0.02, join_style="mitre")
        out[i] = (q, v)
        done = done.union(q)
    for i in range(len(out) - 1, -1, -1):                    # a lower ceiling all round inside a higher one is no step: it takes the higher one
        whole = shapely.union_all([Polygon(p.exterior) for p in B.polys(out[i][0])] or [Polygon()])
        if whole.area - out[i][0].area > 0.01:
            out[:i] = [(q.difference(whole).buffer(0), v) for q, v in out[:i]]
            out[i] = (whole, out[i][1])
            done = done.union(whole)
    out = [(q, v) for q, v in out if q.area > 0.05]
    core = s.intersection(done)
    return {"section": s, "parts": out, "ground": g_hi, "core": core, "pave": core.difference(street), "paver": _paver(core), "share": 1 - core.area / s.area, "T": T}


def _rings(g):
    import build_shells as B
    return [[[round(x, 3), round(z, 3)] for x, z in p.exterior.coords[:-1]] for p in B.polys(g) if p.area > 0.02]


def pavement():
    """[{"uid", "ft", "paver", "geom"}] the strips behind the mapped pavement that a set-back front opens (read by gap_fills)."""
    return [{"uid": f"setback {i}", "ft": 2, "paver": b.get("paver", ""), "geom": shapely.union_all([Polygon(r).buffer(0) for r in b["pave"]]).buffer(0.03, join_style="mitre")}
            for i, b in data()["buildings"].items() if b.get("pave")]


def _clip(poly, n, d):
    """The convex polygon (k,3) split by the plane n.x = d: (the part with n.x <= d, the rest)."""
    v = poly @ n - d
    lo, hi = [], []
    for i in range(len(poly)):
        a, b, va, vb = poly[i], poly[(i + 1) % len(poly)], v[i], v[(i + 1) % len(poly)]
        if va <= 1e-9:
            lo.append(a)
        if va >= -1e-9:
            hi.append(a)
        if (va < -1e-9 and vb > 1e-9) or (va > 1e-9 and vb < -1e-9):
            p = a + (b - a) * (va / (va - vb))
            lo.append(p)
            hi.append(p)
    f = lambda q: np.array(q) if len(q) > 2 else None
    return f(lo), f(hi)


def ceilings(bid):
    """[(plan, height)] of what is open below the upper floors of a building."""
    return [(shapely.union_all([Polygon(r).buffer(0) for r in p["plan"]]), p["ceiling"]) for p in data()["buildings"].get(bid, {}).get("cut", [])]


def apply(row, T, cut=True):
    """The survey triangles T with the building's straight fronts moved and its street storey cut back: open below the soffit, closed by
    a new wall and the soffit. cut=False: only the moves."""
    import build_shells as B
    b = data()["buildings"].get(row["id"])
    if b and b.get("move"):
        T = _move(b["move"], T)
    if not b or not b.get("cut") or not cut:
        return T
    parts = ceilings(row["id"])
    prisms, tops = [], max(y for _, y in parts)
    for plan, top in parts:
        lapped = plan.buffer(-LAP, join_style="mitre")       # the side walls run on past the new wall, so the corners close
        higher = shapely.union_all([p for p, y in parts if y > top] or [Polygon()])
        if plan.distance(higher) < 0.01:                     # beside a higher ceiling nothing may stay standing between the two
            lapped = lapped.union(shapely.union_all([plan, higher]).buffer(0.002, join_style="mitre").buffer(-0.002 - LAP, join_style="mitre").intersection(plan.buffer(LAP, join_style="mitre")))
        core = lapped.buffer(-5e-4)
        for p in B.convex_pieces(lapped, 1e-4):
            q = np.array(p.exterior.coords)                  # orient(): counter-clockwise in (x, z), so the outside is on the right
            planes = [(np.array([e[1], 0.0, -e[0]]) / np.hypot(*e), a, LineString([a, a + e]).difference(core).length < 0.01) for a, e in zip(q[:-1], np.diff(q, axis=0)) if np.hypot(*e) > 1e-6]
            # Two pieces of one cut overlap by 3 mm at their joint, or a sliver of the old wall stays standing there.
            prisms.append(([(np.array([0.0, 1.0, 0.0]), top)] + [(n, n[0] * a[0] + n[2] * a[1] + 3e-3 * joint) for n, a, joint in planes], p.buffer(3e-3).bounds))
    cut = shapely.union_all([p for p, _ in parts])
    out, todo = [], []
    for t in T:
        (todo if t[:, 1].min() < tops and shapely.box(*t[:, [0, 2]].min(0), *t[:, [0, 2]].max(0)).intersects(cut) else out).append(t)
    for t in todo:
        pieces = [t]
        for planes, (x0, z0, x1, z1) in prisms:
            nxt = []
            for q in pieces:
                if q[:, 0].max() < x0 or q[:, 0].min() > x1 or q[:, 2].max() < z0 or q[:, 2].min() > z1:
                    nxt.append(q)
                    continue
                keep, inside = [], q
                for n, d in planes:
                    if np.abs(inside @ n - d).max() < 2e-3:         # lies in the face of the cut: stays
                        keep, inside = [q], None
                        break
                    inside, rest = _clip(inside, n, d)
                    if rest is not None:
                        keep.append(rest)
                    if inside is None:
                        break
                nxt += [q] if inside is None or _area(inside) < 1e-7 else keep     # untouched triangles stay whole
            pieces = nxt
        nt = np.cross(t[1] - t[0], t[2] - t[0])
        for q in pieces:
            for i in range(1, len(q) - 1):
                f = np.array([q[0], q[i], q[i + 1]])
                if np.cross(f[1] - f[0], f[2] - f[0]) @ nt > 1e-9 * np.linalg.norm(nt):
                    out.append(f)
    out = _drop_loose(out, T, cut, tops)
    for x0, z0, x1, z1, f0, f1, t in b["wall"]:             # seen from outside, from left to right
        a, c = np.array([x0, f0, z0]), np.array([x1, f1, z1])
        a1, c1 = np.array([x0, t, z0]), np.array([x1, t, z1])
        out += [np.array([a, a1, c1]), np.array([a, c1, c])]
    for plan, top in parts:                                  # the underside of the upper floors, facing down
        sec, half = B.slice_at(T, top + 0.01), 0.5 * shape(row["footprint_geometry"]).buffer(0).area
        if sec.area < half:                                  # a survey mesh that is not closed at this height: its next whole section above
            sec = next((c for k in range(1, 13) for c in [B.slice_at(T, top + k / 4).buffer(0)] if c.area > half), sec)
        out += [np.array([[x, top, z] for x, z in tri]) for tri in B.triangulate(sec.intersection(plan))]
    return np.array(out)


def _drop_loose(out, T, cut, top, most=3.0):
    """Without what the cut leaves hanging in the air: ledges in front of the wall that was taken away (up to `most` m2, touching nothing)."""
    near = shapely.prepared.prep(cut.buffer(1.0))
    out = np.array(out)
    P = [np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.03)))[:, None] for a, b in zip(t, np.roll(t, -1, 0))]) for t in out]
    root = list(range(len(out)))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    from scipy.spatial import cKDTree
    who = np.repeat(np.arange(len(out)), [len(p) for p in P])
    P = np.vstack(P)
    for i, j in cKDTree(P).query_pairs(0.02, output_type="ndarray"):
        root[max(find(who[i]), find(who[j]))] = min(find(who[i]), find(who[j]))
    of = np.array([find(i) for i in range(len(out))])
    n = np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0])
    size = np.linalg.norm(n, axis=1)
    inv = [np.linalg.pinv(np.c_[t[1] - t[0], t[2] - t[0]]) for t in out]
    drop = np.zeros(len(out), bool)
    for r in np.unique(of):
        me = of == r
        if size[me].sum() / 2 > most or out[me][..., 1].max() > top + 0.05 or not near.covers(shapely.MultiPoint(out[me].reshape(-1, 3)[:, [0, 2]]).convex_hull):
            continue
        S = P[me[who]]
        held = False
        for k in np.where(~me & (size > 1e-6))[0]:          # does it rest against the face of anything else?
            w = (S - out[k][0]) @ inv[k].T
            if ((np.abs((S - out[k][0]) @ n[k] / size[k]) < 0.03) & (w.min(1) > -0.02) & (w.sum(1) < 1.02)).any():
                held = True
                break
        drop[me] = not held
    return list(out[~drop])


def _area(q):
    return sum(np.linalg.norm(np.cross(q[i] - q[0], q[i + 1] - q[0])) for i in range(1, len(q) - 1)) / 2


def walls(parts, section, T, ground, gf):
    """The new street walls [x0, z0, x1, z1, foot0, foot1, top]: the edge of what is cut inside the building, in bands because both the
    ceiling and the survey's outline change with height. The lowest band stands 0.5 m below the ground."""
    import build_shells as B

    def lines(sec, reach):
        on = reach.boundary.intersection(sec.buffer(0.005)).difference(sec.boundary.buffer(0.03, cap_style="flat"))      # not where it follows an old wall
        on = shapely.line_merge(shapely.union_all([g for g in shapely.get_parts(on) if g.geom_type == "LineString"] or [LineString()]))
        for g in shapely.get_parts(on):
            q = np.array(g.simplify(0.002).coords)
            if g.length < 0.04 or len(q) < 2:
                continue
            if not g.is_closed:                              # past the old wall at both ends (0.03 were left off)
                q[0] -= (0.03 + LAP) * (q[1] - q[0]) / np.hypot(*(q[1] - q[0]))
                q[-1] += (0.03 + LAP) * (q[-1] - q[-2]) / np.hypot(*(q[-1] - q[-2]))
            for c, d in zip(q[:-1], q[1:]):
                t = (d - c) / np.hypot(*(d - c))
                yield (c, d) if reach.contains(Point(*((c + d) / 2 + 0.01 * np.array([t[1], -t[0]])))) else (d, c)       # what is cut lies on the right

    soffits, out = sorted(y for _, y in parts), []
    low = min(ground + 1.0, soffits[0])
    for c, d in lines(section, shapely.union_all([r for r, _ in parts])):
        k = max(1, math.ceil(np.hypot(*(d - c)) / 4))
        pts = [c + (d - c) * i / k for i in range(k + 1)]
        h = np.asarray(gf.height([v[0] for v in pts], [v[1] for v in pts]), float) - 0.5
        out += [[*pts[i], *pts[i + 1], h[i], h[i + 1], low] for i in range(k)]
    levels = sorted({low, *soffits})
    levels = [y0 + (y1 - y0) * i / n for y0, y1 in zip(levels[:-1], levels[1:]) for n in [max(1, math.ceil((y1 - y0) / 0.6))] for i in range(n)] + [levels[-1]]
    for y0, y1 in zip(levels[:-1], levels[1:]):
        sec = shapely.set_precision(B.slice_at(T, (y0 + y1) / 2).buffer(0), 0)
        new = [[*c, *d, y0, y0, y1] for c, d in lines(sec if sec.area > 0.5 * section.area else section, shapely.union_all([r for r, y in parts if y >= y1 - 1e-6]))]
        same = [w for w in out if w[6] == y0 and any(np.abs(np.subtract(w[:4], v[:4])).max() < 0.005 for v in new)]
        out += [v for v in new if not any(np.abs(np.subtract(w[:4], v[:4])).max() < 0.005 for w in same)]
        for w in same:
            w[6] = y1
    return [[round(float(v), 3) for v in w] for w in out]


def _find(block):
    import placements
    from ground_facts import GroundFacts
    gf, out = GroundFacts(), []
    for r in placements.manifest(block, walls="survey")["buildings"]:
        if not _street(shape(r["footprint_geometry"]).buffer(0), (2,)).area:
            continue
        side = {}                                           # a bent front is one answer: its pieces share a side
        for f in fronts(r, gf)[0]:
            side.setdefault(f["side"], []).append(f)
        if sum(f["m2"] for fs in side.values() for f in fs) < MIN_BUILDING:
            continue
        for k, fs in side.items():
            on, m2 = sum(f["length"] for f in fs), sum(f["m2"] for f in fs)
            out.append((r["id"], {"side": k, "length_m": round(on, 1), "covers_m2": round(m2, 1), "depth_m": round(sum(f["depth"] * f["length"] for f in fs) / on, 2), "answer": "", "seen": ""}))
    return block, out


def _build(job):
    """The moves and the cut of one building with answered fronts."""
    import placements
    from ground_facts import GroundFacts
    block, bid, sides, straight = job
    gf, b = GroundFacts(), data()["buildings"][bid]
    for k in WORKED_OUT:
        b.pop(k, None)
    row = next(r for r in placements.manifest(block, walls="survey")["buildings"] if r["id"] == bid)
    out, pave = {}, []
    mv = [m for m in (move_of(row, k, gf) for k in straight) if m]
    if mv:
        before = placements.solid(row, gf, raw=True)
        out["move"] = b["move"] = mv
        after = moved(bid, before)
        street = _street(before.buffer(6), (1, 2, 6))
        core = before.difference(after).buffer(-0.05, join_style="mitre").buffer(0.05, join_style="mitre")      # not the hairlines along walls that stayed
        pave.append(core.difference(street).buffer(-0.02, join_style="mitre").buffer(0.02, join_style="mitre"))
        # The paving runs on under the moved wall: the ground tool lets its edge fall to the ground beneath, which must happen indoors.
        pave.append(core.buffer(UNDER, join_style="mitre").intersection(after).difference(street))
        out["paver"] = _paver(core)
        out["moved_m"] = max(round(k[2], 2) for m in mv for k in m["knots"])
        out["freed_m2"] = round(core.intersection(street).area, 1)
    c = cut_of(row, sides, gf) if sides else None
    if sides and c is None:
        out["left"] = "the front covers no mapped pavement any more"
    elif c and "left" in c:
        out["left"] = c["left"]
    elif c and c["share"] < KEEP:
        out["left"] = f"only {c['share']:.0%} of the ground floor would remain"
    elif c:
        pave.append(c["pave"])
        out.update({"cut": [{"ceiling": y, "plan": _rings(r)} for r, y in c["parts"]], "wall": walls(c["parts"], c["section"], c["T"], c["ground"], gf),
                    "paver": c["paver"], "opened_m2": round(c["core"].area, 1), "ground_floor_left": round(c["share"], 2)})
    if pave:
        out["pave"] = _rings(shapely.union_all(pave))
    return bid, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["find", "build"])
    ap.add_argument("blocks", nargs="*")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    from multiprocessing import Pool
    d = data()
    with Pool(a.jobs) as pool:
        if a.command == "find":
            for block, rows in pool.imap(_find, a.blocks):
                found = {(bid, f["side"]) for bid, f in rows}
                for bid, b in [(i, b) for i, b in d["buildings"].items() if b["block"] == block]:      # fronts that no longer cover mapped pavement
                    for f in [f for f in b["fronts"] if (bid, f["side"]) not in found]:
                        print(f"  dropped {bid} {f['side']}: no longer a front that covers mapped pavement ({f['answer'] or 'no answer'})")
                        b["fronts"].remove(f)
                    if not b["fronts"]:
                        del d["buildings"][bid]
                for bid, f in rows:
                    fs = d["buildings"].setdefault(bid, {"block": block, "fronts": []})["fronts"]
                    old = next((o for o in fs if o["side"] == f["side"]), None)
                    if old:
                        old.update({k: f[k] for k in ("length_m", "covers_m2", "depth_m")})
                    else:
                        fs.append(f)
                print(f"{block}: {len(rows)} fronts of {len({b for b, _ in rows})} buildings cover mapped pavement")
        else:
            jobs = [(b["block"], i, [f["side"] for f in b["fronts"] if f["answer"] in CUT], [f["side"] for f in b["fronts"] if f["answer"] in MOVE]) for i, b in d["buildings"].items() if not a.blocks or b["block"] in a.blocks]
            for b in (d["buildings"][j[1]] for j in jobs):
                for k in WORKED_OUT:
                    b.pop(k, None)
            for bid, r in pool.imap(_build, [j for j in jobs if j[2] or j[3]]):
                d["buildings"][bid].update(r)
                print(d["buildings"][bid]["block"], bid, {k: r[k] for k in ("moved_m", "freed_m2", "opened_m2", "ground_floor_left", "left") if k in r}, "ceilings", [p["ceiling"] for p in r.get("cut", [])])
    d["buildings"] = dict(sorted(d["buildings"].items(), key=lambda kv: (kv[1]["block"], kv[0])))
    FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    import ground_floors                 # one copy of the data for this file and for the modules that import it
    ground_floors.main()
