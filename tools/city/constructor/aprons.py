#!/usr/bin/env python3
"""Runs the drawn pavements, landings and steps on to the walls of the constructor's buildings (rule 20).

  .venv-city/bin/python tools/city/constructor/aprons.py <block> [more]

The official pavement shapes stop short of many walls, and the gap showed bare survey land: bumpy, sloping, at another level than the landing
beside it. Here every gap up to GAP m wide between a pavement and a wall becomes pavement. Each step goes on in its own line to the wall at its
own height, each landing at its own level, so what stands at the wall stands on the same floor as the pavement in front of it.

Changes assets/city/ground/<tile>.glb: new paving, and the land under it cut away. The paving pictures already reach this far (surface_map.py).
Run it before to_game.py and settle_ground.py. Each tile keeps the list of the buildings that are done, so a second run changes nothing and blocks
can be added later. build_ground.py --force writes the tiles anew, without the list: run this again after that. The collision keeps the old heights in the gap.
"""
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_page as M  # noqa: E402
import streets as S  # noqa: E402
import to_game as G  # noqa: E402
import build_csdi_roads as R  # noqa: E402

GAP = 1.5                                                                       # m between pavement and wall; a wider piece of land is a yard, not a gap
SLOT = 1.0                                                                      # m; a narrower slot between two walls stays as it is
UNDER = 1.3                                                                     # m the paving goes on under the building: a shop floor stands up to 0.8 m behind the pavement (rule 9), and walls up to 0.27 m back (rule 15)
TOUCH = 0.06                                                                    # m; a pavement this close to the outline touches it
BANK = 0.6                                                                      # m; the paving ends before land that lies further than this above or below it, and does not join two pavements further apart
STEP = 0.03                                                                     # m, a change of level that is kept as an edge
WALK = ("fw_clay_brick", "fw_stone_slab", "fw_concrete", "lane_concrete", "stairs_granite")
FACE = ("kerb_granite", "retaining_concrete")
polys = R._polys


def read(path):
    """{surface: [corners (n, 3, 3), normals (n, 3, 3)]}"""
    out = {}
    for name, p, n, x in S.surfaces(path):
        n = n[:, :3] / np.maximum(np.linalg.norm(n[:, :3], axis=1, keepdims=True), 1e-9)
        t = [p[x].reshape(-1, 3, 3).astype(float), n[x].reshape(-1, 3, 3)]
        out[name] = [np.concatenate(q) for q in zip(out[name], t)] if name in out else t
    return out


def extras(path, new=None):
    """What the constructor has done to this tile: {"level": stairs, "paved_to": buildings}. `new` replaces it."""
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + n])
    if new is not None:
        g["asset"]["extras"] = new
        t = json.dumps(g, separators=(",", ":")).encode()
        t += b" " * (-len(t) % 4)
        path.write_bytes(struct.pack("<III", 0x46546C67, 2, 20 + len(t) + len(raw) - 20 - n) + struct.pack("<II", len(t), 0x4E4F534A) + t + raw[20 + n:])
    return g["asset"].get("extras", {})


def upright(t):
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return np.abs(n[:, 1]) < 0.1 * np.linalg.norm(n, axis=1)


def gaps(walk, taken, near, others):
    """The land between a pavement and a wall, and a little under the wall."""
    U = shapely.union_all([q.buffer(.001) for q in near])
    P = shapely.union_all(shapely.buffer(walk, .004, join_style="mitre")).buffer(-.004, join_style="mitre")
    P = P.intersection(U.buffer(GAP + 4))
    shut = shapely.union_all([P, U]).buffer(GAP / 2, join_style="mitre", mitre_limit=2).buffer(-GAP / 2, join_style="mitre", mitre_limit=2)
    block = shapely.union_all([P, taken, *others])
    slot = U.buffer(SLOT / 2, join_style="mitre", mitre_limit=2).buffer(-SLOT / 2, join_style="mitre", mitre_limit=2)
    out = []
    for q in polys(shut.difference(shapely.union_all([U, block, slot]))):
        if q.buffer(-.01).is_empty or q.area < .02:
            continue
        b = q.boundary
        if b.intersection(P.buffer(.01)).length < .3 or b.intersection(U.buffer(.01)).length < .3:
            continue
        out.append(q)
    strip = shapely.union_all(out)
    meets = P.buffer(TOUCH).intersection(U.buffer(TOUCH)).difference(shapely.union_all([U, block]))     # the pavement reaches the outline, but the wall stands back from it
    under = shapely.union_all([strip, P]).buffer(UNDER, join_style="mitre", mitre_limit=2).intersection(U).difference(block)
    whole = shapely.union_all([g.buffer(.002) for g in (strip, meets, under)]).buffer(-.002).difference(block)
    return [q for q in polys(whole) if q.area > .02 and (q.intersects(strip) or q.boundary.intersection(P.buffer(.01)).length > .3)], U, P


class Edge:
    """The pavement's edge along one gap: what level the paving has where the gap begins."""

    def __init__(self, a, b):
        self.a, self.b = a, b                                                   # (n, 3) ends
        d = (b - a)[:, [0, 2]]
        self.d, self.l2 = d, np.maximum((d ** 2).sum(1), 1e-12)

    def __len__(self):
        return len(self.a)

    def y(self, p):
        p = np.atleast_2d(np.asarray(p, float))
        t = np.clip(((p[:, None] - self.a[None][..., [0, 2]]) * self.d).sum(2) / self.l2, 0, 1)
        q = self.a[None][..., [0, 2]] + t[..., None] * self.d
        k = np.hypot(*(p[:, None] - q).transpose(2, 0, 1)).argmin(1)
        i = np.arange(len(p))
        return self.a[k, 1] + t[i, k] * (self.b - self.a)[k, 1]


def cut(q, edge, faces, ftree, wall):
    """Divide a gap where the level of the pavement beside it changes, each cut in the line of the step."""
    ends = np.concatenate([edge.a, edge.b])
    who = np.tile(np.arange(len(edge)), 2)
    lines = {}
    for i, j in cKDTree(ends[:, [0, 2]]).query_pairs(.012):
        if who[i] == who[j] or abs(ends[i, 1] - ends[j, 1]) < STEP:
            continue
        v = ends[i, [0, 2]]
        key = tuple(np.rint(v * 50).astype(int))
        if key in lines:
            continue
        ways = []
        for k in ftree.query(Point(v).buffer(.015)):
            f = faces[k]
            m = max(range(3), key=lambda e: np.hypot(*(f[e] - f[e - 1])))
            d = f[m] - f[m - 1]
            l = np.hypot(*d)
            if l < .15 or min(np.hypot(*(f[m] - v)), np.hypot(*(f[m - 1] - v))) > .015:
                continue
            d = d / l * (1 if np.hypot(*(f[m] - v)) < .015 else -1)
            if q.contains(Point(v + d * .04)):
                ways.append((l, d))
        if ways:
            d = max(ways, key=lambda w: w[0])[1]
        else:
            to = np.array(shapely.shortest_line(Point(v), wall).coords[-1]) - v
            l = np.hypot(*to)
            if l < .02:
                continue
            d = to / l
        ray = LineString([v - d * .004, v + d * (GAP * 2 + UNDER)]).intersection(q)
        ray = [g for g in getattr(ray, "geoms", [ray]) if g.length > .02 and g.distance(Point(v)) < .02]
        if ray:
            a = np.array(ray[0].coords)
            lines[key] = LineString([v - d * .004, a[-1] + d * .004])
    if not lines:
        return [q]
    net = shapely.unary_union([q.boundary, *lines.values()], grid_size=1e-4)
    got = [g for g in polygonize(net) if g.area > 1e-4 and q.buffer(1e-3).contains(g.representative_point())]
    return got or [q]


def pave(q, edges, kinds, faces, ftree, wall):
    """[(piece, Edge, surface)] for one gap."""
    mid = (edges[0] + edges[1])[:, [0, 2]] / 2
    on = shapely.distance(shapely.points(mid), q.boundary) < .015
    whole = Edge(edges[0][on], edges[1][on])
    if not len(whole):
        return []
    mid, kind = mid[on], kinds[on]
    size = np.sqrt(whole.l2)
    pieces, out, left = cut(q, whole, faces, ftree, wall), [], []
    for p in pieces:
        k = shapely.distance(shapely.points(mid), p.boundary) < .015
        if k.any():
            names = np.unique(kind[k])
            out.append((p, Edge(whole.a[k], whole.b[k]), max(names, key=lambda n: size[k][kind[k] == n].sum())))
        else:
            left.append(p)
    while left:                                                                 # a corner behind a step: level with the piece it shares most of its edge with
        best = max(((p.buffer(.002).intersection(o[0].boundary).length, i, o) for i, p in enumerate(left) for o in out), key=lambda t: t[0], default=None)
        if not best or best[0] < .01:
            break
        out.append((left.pop(best[1]), *best[2][1:]))
    return out


def quad(a, b, ya, yb, za, zb, out):
    """An upright face from ya, yb down to za, zb over a and b, looking towards `out`."""
    c = np.array([[a[0], za, a[1]], [b[0], zb, b[1]], [b[0], yb, b[1]], [a[0], ya, a[1]]], float)
    t = c[[[0, 1, 2], [0, 2, 3]]]
    n = np.array([out[0], 0, out[1]]) / np.hypot(*out)
    if np.dot(np.cross(c[1] - c[0], c[2] - c[0]), n) < 0:
        t = t[:, ::-1]
    return t, np.broadcast_to(n, t.shape).copy()


def segments(g, most=.5):
    for l in shapely.get_parts(shapely.line_merge(g) if g.geom_type == "MultiLineString" else g):
        if l.geom_type == "LineString" and l.length > .02:
            c = np.array(shapely.segmentize(l, most).coords)
            yield from ((a, b) for a, b in zip(c[:-1], c[1:]) if np.hypot(*(b - a)) > .003)


def region(tiles):
    near, far = G.region(tiles)
    ring = lambda b: Polygon(np.array(b["ring"]) + [M.CX, M.CZ]).buffer(0)
    files = [f for i in range(M.X0 // 100, M.X1 // 100) for j in range(M.Z0 // 100, M.Z1 // 100) if (f := S.GROUND / f"block_{i}_{j}.glb").exists()]
    have = {f: extras(f) for f in files}
    ready = set().union(*[x.get("paved_to", []) for x in have.values()])
    ids = [b["id"] for b in near if b["id"] not in ready]
    near, others = [ring(b) for b in near if b["id"] in ids], [ring(b) for b in far + [b for b in near if b["id"] in ready]]
    if not near:
        print(f"{', '.join(M.BLOCKS)}: done before")
        return
    data = {f: read(f) for f in files}
    zone = shapely.union_all(near).buffer(GAP + 5)
    shapely.prepare(zone)

    def collect(names):
        t, k = [np.zeros((0, 3, 3))], []
        for d in data.values():
            for n in names:
                if n in d:
                    q = d[n][0]
                    q = q[shapely.intersects_xy(zone, *q.mean(1)[:, [0, 2]].T)]
                    t.append(q)
                    k += [n] * len(q)
        return np.concatenate(t), np.array(k, object)
    T, kind = collect(WALK)
    top = ~upright(T)
    T, kind = T[top], kind[top]
    rest = sorted({n for d in data.values() for n in d} - set(WALK) - {"survey_ground", "riser_shadow", "rail_galvanised", *FACE})
    O, _ = collect(rest)
    up = upright(O)
    walls = [LineString(q.reshape(-1, 3)[:, [0, 2]]).buffer(.05) for q in O[up]]     # retaining walls of the street stay in front of what is behind them
    taken = shapely.union_all([*shapely.polygons(O[~up][..., [0, 2]]), *walls])
    found, U, P = gaps(shapely.polygons(T[..., [0, 2]]), taken, near, others)
    if not found:
        return
    # open edges of the pavement
    a, b = T.reshape(-1, 3), np.roll(T, -1, 1).reshape(-1, 3)
    kk = np.repeat(kind, 3)
    line = shapely.linestrings(np.stack([a, b], 1)[..., [0, 2]])
    all_ = shapely.union_all([q.boundary for q in found])
    shapely.prepare(all_)
    on = (shapely.length(line) > .004) & (shapely.distance(shapely.points(a[:, [0, 2]]), all_) < .015) & (shapely.distance(shapely.points(b[:, [0, 2]]), all_) < .015)
    a, b, kk = a[on], b[on], kk[on]
    F, _ = collect(("riser_shadow", *FACE))
    F = F[upright(F)][..., [0, 2]]
    ftree = shapely.STRtree([LineString(f) for f in F])
    wall = U.boundary
    pieces = [p for q in found for p in pave(q, (a, b), kk, F, ftree, wall)]
    L, _ = collect(("survey_ground", *rest))
    L = L[~upright(L)]
    ltree = shapely.STRtree(shapely.polygons(L[..., [0, 2]]))

    def level(p):
        at = [L[k] for k in ltree.query(Point(p), predicate="intersects")]
        y = []
        for u, v, w in at:
            s = np.cross(v - u, w - u)
            if abs(s[1]) > 1e-9:
                y.append(u[1] - (s[0] * (p[0] - u[0]) + s[2] * (p[1] - u[2])) / s[1])
        return max(y) if y else None
    inner, old = U.buffer(-.02), P.buffer(.012)
    parts = {id(g): (q := shapely.get_parts(g), shapely.STRtree(q)) for g in (inner, old)}

    def near_(g, p):
        q, t = parts[id(g)]
        return q[t.query(p)]

    def rim(p, tree, pieces):
        """The part of a piece's edge that is neither at the old pavement, nor at another piece, nor under the building."""
        b = p.boundary
        for g in (inner, old):                                                  # only what lies near: the union of everything took most of the time
            b = b.difference(shapely.union_all(near_(g, p)))
        return b.difference(shapely.union_all([pieces[k][0].buffer(.002) for k in tree.query(p) if pieces[k][0] is not p]))

    def across(c):
        """A band over the whole gap at one point, from the old pavement to the wall, so that the paving ends in a straight line."""
        c = Point(c)
        a, b = (np.array(shapely.shortest_line(c, g).coords[-1]) for g in (P, wall))
        d = np.hypot(*(b - a))
        band = LineString([a - (b - a) * .3 / d, b + (b - a) * (.3 + UNDER) / d]).buffer(.3, cap_style="flat") if d > .05 else c.buffer(.3)
        return band.union(c.buffer(.12))
    for _ in range(20):                                                         # draw back from banks and drops, a band at a time
        tree, bank = shapely.STRtree([p for p, _, _ in pieces]), []
        for p, e, _ in pieces:
            for u, v in segments(rim(p, tree, pieces), .25):
                c, d = (u + v) / 2, (v - u) / np.hypot(*(v - u))
                n = np.array([-d[1], d[0]])
                y = level(c + n * (-.06 if p.buffer(1e-3).contains(Point(c + n * .02)) else .06))
                if y is not None and abs(y - e.y(c)[0]) > BANK:
                    bank.append(across(c))
        for i, j in zip(*tree.query([p for p, _, _ in pieces], predicate="intersects")) if pieces else ():
            if i < j:
                (p, e, _), (q, f, _) = pieces[i], pieces[j]
                for u, v in segments(p.boundary.intersection(q.buffer(.0015)), .25):
                    if np.abs(e.y((u + v) / 2) - f.y((u + v) / 2))[0] > BANK:
                        bank.append(across((u + v) / 2))
        if not bank:
            break
        away = shapely.union_all(bank)
        pieces = [(q, e, n) for p, e, n in pieces for q in polys(p.difference(away)) if q.area > .02]
    for g in polys(shapely.union_all([p.buffer(.002) for p, _, _ in pieces])):  # no scraps
        if g.difference(U).area < (.3 if g.intersection(U).area < .1 else 0) or g.boundary.intersection(P.buffer(.02)).length < .3:
            pieces = [q for q in pieces if not g.contains(q[0].representative_point())]
    if not pieces:
        print(f"{', '.join(M.BLOCKS)}: nothing to pave")
        return
    new = {}

    def add(name, t, n):
        new.setdefault(name, []).append((t, n))
    for p, e, name in pieces:
        t = np.array(R._triangles(polys(shapely.segmentize(p, 1.0)), min_piece=1e-5))
        if not len(t):
            continue
        y = e.y(t.reshape(-1, 2)).reshape(-1, 3)
        q = np.stack([t[..., 0], y, t[..., 1]], -1)
        n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        q[n[:, 1] < 0] = q[n[:, 1] < 0][:, ::-1]
        n *= np.where(n[:, 1:2] < 0, -1, 1)
        add(name, q, np.repeat((n / np.linalg.norm(n, axis=1, keepdims=True))[:, None], 3, 1))
    paved, high = shapely.union_all([p for p, _, _ in pieces]), 0.0
    # upright faces between two levels, and round the outside
    tree, steps = shapely.STRtree([p for p, _, _ in pieces]), 0
    for i, j in zip(*tree.query([p for p, _, _ in pieces], predicate="intersects")):
        if i >= j:
            continue
        (p, e, _), (q, f, _) = pieces[i], pieces[j]
        for u, v in segments(p.boundary.intersection(q.buffer(.0015))):
            y, z = e.y([u, v]), f.y([u, v])
            if np.abs(y - z).max() < .01:
                continue
            d = v - u
            n = np.array([-d[1], d[0]]) / np.hypot(*d)
            if p.buffer(1e-3).contains(Point((u + v) / 2 + n * .01)) == (y.sum() > z.sum()):
                n = -n                                                          # towards the lower one
            hi, lo = np.maximum(y, z), np.minimum(y, z)
            add("riser_shadow" if (hi - lo).max() < .26 else "kerb_granite", *quad(u, v, *hi, *lo, n))
            steps += 1
    for p, e, _ in pieces:
        for u, v in segments(rim(p, tree, pieces)):
            d = v - u
            n = np.array([-d[1], d[0]]) / np.hypot(*d)
            if p.buffer(1e-3).contains(Point((u + v) / 2 + n * .01)):
                n = -n                                                          # away from the paving
            y, out = e.y([u, v]), [level(c + n * .06) for c in (u, v)]
            out = np.array([y[k] - .3 if o is None else o for k, o in enumerate(out)])
            add("retaining_concrete" if (y - out).max() > BANK else "kerb_granite", *quad(u, v, *y, *(np.minimum(y, out) - .3), n))
            high = max(high, float((out - y).max()))
            if (out - y).max() > STEP:
                add("retaining_concrete", *quad(u, v, *(np.maximum(out, y) + .03), *y, -n))
    off = [abs(float(e.y(m)[0] - y)) for (p, e, _) in pieces for m, y in zip((e.a + e.b)[:, [0, 2]] / 2, (e.a + e.b)[:, 1] / 2)]
    # write
    hold, gone, lost = paved.buffer(.02), 0, 0
    shapely.prepare(hold)
    shapely.prepare(paved)
    for f, d in data.items():
        i, j = map(int, re.findall(r"-?\d+", f.stem))
        if not paved.intersects(shapely.box(100 * i, 100 * j, 100 * i + 100, 100 * j + 100)):
            continue
        for name in FACE:                                                       # the pavement's old edge, now inside the paving
            if name in d:
                t, n = d[name]
                k = upright(t) & shapely.contains_xy(hold, *t.reshape(-1, 3)[:, [0, 2]].T).reshape(-1, 3).all(1)
                gone += int(k.sum())
                d[name] = [t[~k], n[~k]]
        if "survey_ground" in d:
            t, n = d["survey_ground"]
            flat = shapely.polygons(t[..., [0, 2]])
            k = shapely.intersects(paved, flat) & (shapely.area(flat) > 1e-7)
            k[k] = shapely.area(shapely.intersection(flat[k], paved)) > 1e-5
            keep = [[t[~k], n[~k]]]
            for tri, nor, g in zip(t[k], n[k], shapely.difference(flat[k], paved)):
                new_ = np.array(R._triangles(polys(g), min_piece=1e-3))
                lost += 1
                if not len(new_):
                    continue
                base = np.linalg.inv(np.c_[tri[:, [0, 2]], np.ones(3)])
                w = np.c_[new_.reshape(-1, 2), np.ones(new_.size // 2)] @ base
                q, m = (w @ tri).reshape(-1, 3, 3), (w @ nor).reshape(-1, 3, 3)
                flip = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 1] < 0
                q[flip], m[flip] = q[flip][:, ::-1], m[flip][:, ::-1]
                keep.append([q, m])
            d["survey_ground"] = [np.concatenate(x) for x in zip(*keep)]
        for name, got in new.items():
            t, n = (np.concatenate(x) for x in zip(*got))
            t, n, _ = R.clip_tris(t, n, np.zeros(len(t), int), (100 * i, 100 * j, 100 * i + 100, 100 * j + 100))
            if len(t):
                d[name] = [np.concatenate(x) for x in zip(d[name], [t, n])] if name in d else [t, n]
        ground = {"survey_ground": d.pop("survey_ground")} if "survey_ground" in d else {}
        R.write_glb(f, {"Roads": d, "Ground": ground}, dict(R.MAT_COLORS, survey_ground=R.GROUND_COLOR))
        extras(f, {**have[f], "paved_to": sorted({*have[f].get("paved_to", []), *ids})})
    outside = paved.difference(U)
    print(f"{', '.join(M.BLOCKS)}: {outside.area:.0f} m2 paved in {len(found)} gaps, {len(pieces)} pieces, {steps} edges between levels; {gone} old faces and {lost} triangles of land cut; "
          f"level at the old edge off by at most {max(off):.3f} m; land beside it at most {high:.2f} m higher; {len([p for p in pieces if p[0].area > 0 and p[2] == 'stairs_granite'])} treads", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for tiles in G.regions(sys.argv[1:]):
        region(tiles)
