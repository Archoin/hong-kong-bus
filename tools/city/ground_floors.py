#!/usr/bin/env python3
"""Ground floors set back under overhanging upper floors.

Many Hong Kong houses are wider upstairs than at street level: the upper floors hang over the pavement. The Lands Department models
carry the widest floor straight down to the ground, so in the game the wall stands on the pavement. The Highways Department pavement
polygon says where the ground floor really ends. This tool cuts the street storey back to SET_BACK behind that line and leaves the
upper floors as surveyed.

Only a front answered "overhang" or "open pavement" in tools/source/city/setbacks.json is cut. A photo answers which it is, never a size.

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
from shapely.geometry import LineString, Point, Polygon, shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
FILE = ROOT / "tools/source/city/setbacks.json"
SET_BACK = 0.8       # m behind the inner edge of the mapped pavement (owner, 2026-12-23)
CUT = ("overhang", "open pavement")   # the answers that set a front back
TOLERANCE = 0.3      # a covered strip narrower than this is survey tolerance, m
MIN_COVER = 1.0      # m2 of pavement a front has to cover,
MIN_BUILDING = 3.0   # and all fronts of a building together
OUT = 0.3            # the cut reaches this far outside the wall, to take the unevenness of the survey with it, m
STOREY = 3.2         # on a sloping street the ceiling over the pavement steps down by a storey
HEADROOM = 3.6       # wherever at least this much stays free under it, m
SIDE = 0.15          # and this far past its ends, m
LAP = 0.04           # m the side walls run past the new wall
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
            if not any(st.intersects(Point(*((a + b) / 2 + k * n))) for k in (0.2, 0.5, SET_BACK, 1.2)):        # faces a yard or a light well
                continue
            on = LineString([a, b]).intersection(c.buffer(0.12)).length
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


def cut_of(row, sides, gf):
    """What to take out of the street storey: [(plan, height of the ceiling over it)], and the strip to pave."""
    import build_shells as B
    fr, s = fronts(row, gf)
    fr = [f for f in fr if f["side"] in sides]
    if not fr:
        return None
    T, base = B.load(row, raw=True)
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

    parts = {}
    for a, b, n in segs:
        back, k = inner(a, b, n) + SET_BACK + 0.02, max(1, math.ceil(np.hypot(*(b - a)) / 3))
        for i in range(k):
            c, d = a + (b - a) * i / k, a + (b - a) * (i + 1) / k
            h = np.asarray(gf.height([c[0], d[0]], [c[1], d[1]]), float)
            y = round(ceiling(quad(c + 0.35 * n, d + 0.35 * n, n, 0, 0.6, 0), float(np.nanmax(h)) if np.isfinite(h).any() else g_hi), 1)
            r = quad(c, d, n, back, 0.02, SIDE).intersection(zone).union(quad(c, d, n, 0.05, OUT, SIDE))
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


def apply(row, T):
    """The survey triangles T with the building's street storey cut back: open below the soffit, closed by a new wall and the soffit."""
    import build_shells as B
    b = data()["buildings"].get(row["id"])
    if not b or not b.get("cut"):
        return T
    parts = ceilings(row["id"])
    prisms, tops = [], max(y for _, y in parts)
    for plan, top in parts:
        lapped = plan.buffer(-LAP, join_style="mitre")       # the side walls run on past the new wall, so the corners close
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
    for x0, z0, x1, z1, f0, f1, t in b["wall"]:             # seen from outside, from left to right
        a, c = np.array([x0, f0, z0]), np.array([x1, f1, z1])
        a1, c1 = np.array([x0, t, z0]), np.array([x1, t, z1])
        out += [np.array([a, a1, c1]), np.array([a, c1, c])]
    for plan, top in parts:                                  # the underside of the upper floors, facing down
        out += [np.array([[x, top, z] for x, z in tri]) for tri in B.triangulate(B.slice_at(T, top + 0.01).intersection(plan))]
    return np.array(out)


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
    for r in placements.manifest(block)["buildings"]:
        if not _street(shape(r["footprint_geometry"]).buffer(0), (2,)).area:
            continue
        fr = fronts(r, gf)[0]
        for f in fr if sum(f["m2"] for f in fr) >= MIN_BUILDING else ():
            out.append((r["id"], {"side": f["side"], "length_m": round(f["length"], 1), "covers_m2": round(f["m2"], 1), "depth_m": round(f["depth"], 2), "answer": "", "seen": ""}))
    return block, out


def _build(job):
    """The cut of one building with an answered front."""
    import build_shells as B
    import placements
    from ground_facts import GroundFacts
    block, bid, sides = job
    gf = GroundFacts()
    row = next(r for r in placements.manifest(block)["buildings"] if r["id"] == bid)
    c = cut_of(row, sides, gf)
    if c is None:
        return bid, {"left": "the front covers no mapped pavement any more"}
    if "left" in c:
        return bid, c
    if c["share"] < KEEP:
        return bid, {"left": f"only {c['share']:.0%} of the ground floor would remain"}
    return bid, {"cut": [{"ceiling": y, "plan": _rings(r)} for r, y in c["parts"]], "wall": walls(c["parts"], c["section"], c["T"], c["ground"], gf),
                 "pave": _rings(c["pave"]), "paver": c["paver"], "opened_m2": round(c["core"].area, 1), "ground_floor_left": round(c["share"], 2)}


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
                for bid, f in rows:
                    fs = d["buildings"].setdefault(bid, {"block": block, "fronts": []})["fronts"]
                    old = next((o for o in fs if o["side"] == f["side"]), None)
                    if old:
                        old.update({k: f[k] for k in ("length_m", "covers_m2", "depth_m")})
                    else:
                        fs.append(f)
                print(f"{block}: {len(rows)} fronts of {len({b for b, _ in rows})} buildings cover mapped pavement")
        else:
            jobs = [(b["block"], i, [f["side"] for f in b["fronts"] if f["answer"] in CUT]) for i, b in d["buildings"].items() if not a.blocks or b["block"] in a.blocks]
            for b in (d["buildings"][i] for _, i, _ in jobs):
                for k in ("cut", "soffit", "wall", "pave", "paver", "opened_m2", "ground_floor_left", "left"):
                    b.pop(k, None)
            for bid, r in pool.imap(_build, [j for j in jobs if j[2]]):
                d["buildings"][bid].update(r)
                print(d["buildings"][bid]["block"], bid, {k: r[k] for k in ("opened_m2", "ground_floor_left", "left") if k in r}, "ceilings", [p["ceiling"] for p in r.get("cut", [])])
    d["buildings"] = dict(sorted(d["buildings"].items(), key=lambda kv: (kv[1]["block"], kv[0])))
    FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
