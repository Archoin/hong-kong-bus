#!/usr/bin/env python3
"""Stage 2: build the L1 building shells and frontage sockets of one or more blocks.

The shape is the Lands Department survey mesh itself, at its own surveyed level (glTF matrix[13]):
no box fitting, no moving a building to suit the terrain. Each flat wall is cut into
  windows   whole window cells only, drawn as recessed openings by shell_facade.gdshader
  wall      everything else: edges, parapets, party walls
  ground    the street storey, left flat and plain for the storefront layer
Rules and overrides: tools/source/city/shells/<block>.json (see docs/CITY_BLOCK_GUIDELINE.md, section 2).

usage: .venv-city/bin/python tools/city/build_shells.py block_-7_-3 [more blocks] [--out DIR]
Writes <out>/<block>.glb (block-local, centre = the manifest's centre) and
assets/city/frontage/<block>_sockets.json, <block>_shells.json (facts for check_shells.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import MultiLineString, Point, Polygon, box, shape
from shapely.affinity import translate
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts  # noqa: E402
from landsd_to_blender import read_mesh  # noqa: E402

BLOCKS = ROOT / "tools/source/city/blocks"
RULES = ROOT / "tools/source/city/shells"
OUT = ROOT / "assets/city/blocks"
FRONT = ROOT / "assets/city/frontage"

# Window styles: storey height and bay width in metres. The opening's shape is in the shader's table.
STYLES = {
    "tenement": {"floor": 3.1, "bay": 2.6},     # wide steel windows between slab bands
    "punched": {"floor": 3.0, "bay": 2.7},      # separate windows in a flat wall
    "ribbon": {"floor": 3.5, "bay": 3.0},       # near-continuous strips
    "curtain": {"floor": 3.6, "bay": 1.5},      # all glass
    "podium": {"floor": 4.2, "bay": 3.6},       # large panes
}
PALETTE = {  # neutral defaults; a building with photo evidence gets its colour from the rules file
    "tenement": ["#b9b2a4", "#a9a69c", "#c4bba9", "#b3aca6"],
    "punched": ["#c9c5bb", "#bfc2c1", "#cbbfb0", "#b7b9b4"],
    "ribbon": ["#b8b3a8", "#a7a9a8", "#c0b8aa"],
    "curtain": ["#6f7c80", "#7a8486"],
    "podium": ["#a8a39a", "#9a9c9b"],
}
MIN_WALL_W = 1.9
MIN_STOREY, MAX_STOREY = 2.6, 5.5   # m; no storey outside this range
MIN_BAND = 1.8       # a one-storey wall strip between slabs may be this low, m
STEP = 0.04          # a window cell may bridge a survey step this small, m
EDGE = 0.35          # plain wall kept at each end of a wall, m
STREET_REACH = 4.0   # a wall faces the street if pavement or road lies this close in front, m


def srgb(hexs: str):
    c = np.array([int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def seed_of(bid: str) -> int:
    return int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)


def load(row):
    """World-space triangles (x east, y up, z south), wound outward, plus the surveyed base level."""
    raw, idx = read_mesh(row)
    base = float(json.loads((ROOT / row["file"]).read_text())["nodes"][0]["matrix"][13])
    v = np.array(raw, float)
    V = np.c_[row["x"] + v[:, 0], base + v[:, 2] - v[:, 2].min(), row["z"] - v[:, 1]]
    T = V[np.array(idx).reshape(-1, 3)]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    T = T[np.linalg.norm(n, axis=1) > 1e-7]
    C = T - T.reshape(-1, 3).mean(0)
    if np.einsum("ij,ij->i", C[:, 0], np.cross(C[:, 1], C[:, 2])).sum() < 0:
        T = T[:, ::-1]
    return T, base


def polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for q in getattr(g, "geoms", []) for p in polys(q)]


def main_roof(T, base, top):
    """Level of the main roof: the highest up-facing level holding a third of all roof area above it."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(n, axis=1) / 2
    up = n[:, 1] > 1.6 * a
    lv, ar = T[up][:, :, 1].mean(1), a[up]
    if not len(lv):
        return top
    keep = lv > base + 0.35 * (top - base)
    if not keep.any():
        keep = lv > base - 1
    lv, ar = lv[keep], ar[keep]
    o = np.argsort(-lv)
    c = np.cumsum(ar[o])
    return float(lv[o][np.searchsorted(c, 0.34 * c[-1])])


def facets(T):
    """Walls as flat pieces in their own (along, up) metres, each with its plane (u, m, d, s, n). A piece grows from its largest triangle over touching
    triangles whose corners all lie within 2.5 cm of that triangle's plane, so a wall is never bent, however far it runs."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    wall = np.abs(n[:, 1]) < 0.12
    W, nw, aw = T[wall], n[wall], area[wall]
    vid = np.unique(np.round(W.reshape(-1, 3), 3), axis=0, return_inverse=True)[1].reshape(-1, 3)
    edges, near = defaultdict(list), defaultdict(set)
    for k, tri in enumerate(vid):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            edges[tuple(sorted((tri[a], tri[b])))].append(k)
    for ks in edges.values():
        for i in ks:
            near[i].update(j for j in ks if j != i)
    label = np.full(len(W), -1)
    out = []
    for seed in np.argsort(-aw):
        if label[seed] >= 0:
            continue
        region, todo = [seed], [seed]
        label[seed] = seed
        while todo:
            for j in near[todo.pop()]:
                if label[j] < 0 and nw[j] @ nw[seed] > math.cos(math.radians(0.5)) \
                        and np.abs((W[j] - W[seed][0]) @ nw[seed]).max() < 0.025:
                    label[j] = seed
                    region.append(j)
                    todo.append(j)
        n3 = nw[seed]                                        # true normal: tower walls lean by up to 0.1 degree
        m = n3 * [1, 0, 1]
        m /= np.linalg.norm(m)
        u = np.array([m[2], 0, -m[0]])                       # right-hand side seen from outside
        s_ = -n3[1] / np.hypot(n3[0], n3[2])                 # depth along m = d + s * height
        P = W[region].reshape(-1, 3)
        d = float(np.mean(P[:, [0, 2]] @ m[[0, 2]] - s_ * P[:, 1]))
        g = unary_union([Polygon(np.c_[t @ u, t[:, 1]]).buffer(0.004, join_style="mitre") for t in W[region]]).buffer(-0.004, join_style="mitre")
        # Drop the cm-sized jags of the survey (they make long sliver triangles); the outline moves under 1.2 cm.
        out += [(p, (u, m, d, s_, n3)) for p in polys(shapely.set_precision(g, 0.002).simplify(0.01)) if p.area > 0.02]
    return out, T[~wall]


def chains(walls):
    """Walls that continue each other (touching ends, under 25 degrees apart, overlapping in height) share one window
    grid, so windows run round a curved corner. Returns lists of (wall index, offset): a wall's along-coordinate plus its
    offset is the position along the chain."""
    ends = []
    for poly, (u, m, d, s_, _) in walls:
        u0, v0, u1, v1 = poly.bounds
        ends.append([(d + s_ * (v0 + v1) / 2) * m[[0, 2]] + a * u[[0, 2]] for a in (u0, u1)])
    nxt, prev = {}, {}
    for i, (pi, a) in enumerate(walls):
        best = 0.0
        for j, (pj, b) in enumerate(walls):
            hi = min(pi.bounds[3], pj.bounds[3]) - max(pi.bounds[1], pj.bounds[1])
            if i != j and j not in prev and np.linalg.norm(ends[i][1] - ends[j][0]) < 0.05 and a[1] @ b[1] > math.cos(math.radians(25)) \
                    and hi > max(best, 2.0):
                nxt[i], best = j, hi
        if i in nxt:
            prev[nxt[i]] = i
    out, seen = [], set()
    for i in sorted(range(len(walls)), key=lambda i: i in prev):      # chain starts first, then any closed ring
        if i in seen:
            continue
        chain, off, k = [], 0.0, i
        while k is not None and k not in seen:
            seen.add(k)
            u0, _, u1, _ = walls[k][0].bounds
            chain.append((k, off - u0))
            off += u1 - u0
            k = nxt.get(k)
        out.append(chain)
    return out


class Mesh:
    def __init__(self):
        self.p, self.n, self.uv, self.uv2, self.c = ([] for _ in range(5))

    def add(self, P, N, uv, uv2, rgba):
        k = len(P)
        self.p.append(P); self.n.append(np.broadcast_to(N, (k, 3))); self.uv.append(uv)
        self.uv2.append(np.broadcast_to(uv2, (k, 2))); self.c.append(np.broadcast_to(rgba, (k, 4)))

    def tris(self):
        return sum(len(p) for p in self.p) // 3


def triangulate(poly):
    """Triangles of a polygon with holes, counter-clockwise in (u, v)."""
    out = []
    for p in polys(poly):
        for t in shapely.constrained_delaunay_triangles(p).geoms:
            q = np.array(t.exterior.coords)[:3]
            cr = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])
            if abs(cr) > 1e-7:
                out.append(q if cr > 0 else q[::-1])
    return np.array(out) if out else np.zeros((0, 3, 2))


def runs(cells):
    """Merge kept (column, storey) cells into few rectangles."""
    left, out = set(cells), []
    while left:
        i, j = min(left, key=lambda c: (c[1], c[0]))
        w = 1
        while (i + w, j) in left:
            w += 1
        h = 1
        while all((i + k, j + h) in left for k in range(w)):
            h += 1
        left -= {(i + a, j + b) for a in range(w) for b in range(h)}
        out.append((i, j, w, h))
    return out


class Neighbours:
    """Every surveyed building near the block, to tell party walls from open walls."""

    def __init__(self, block):
        _, i, j = block.split("_")
        self.items = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                f = BLOCKS / f"block_{int(i) + di}_{int(j) + dj}.json"
                if not f.exists():
                    continue
                for r in json.loads(f.read_text())["buildings"]:
                    T, base = load(r)
                    top = T[:, :, 1].max()
                    self.items.append((r["id"], shape(r["footprint_geometry"]).buffer(0), base, main_roof(T, base, top)))
        self.tree = STRtree([g for _, g, _, _ in self.items])

    def cover(self, bid, x, z, y):
        pt = Point(x, z)
        return any(self.items[k][0] != bid and self.items[k][2] - 1 < y < self.items[k][3]
                   for k in self.tree.query(pt, predicate="intersects"))


def style_for(height, podium, on_podium):
    if podium:
        return "podium"
    if on_podium or height > 45:
        return "punched"
    return "tenement"


def cut(a, b, y):
    a, b = (a, b) if tuple(a) < tuple(b) else (b, a)
    p = a + (b - a) * (y - a[1]) / (b[1] - a[1])
    return (round(float(p[0]), 3), round(float(p[2]), 3))


def slice_at(T, y):
    """Cross-section of the closed survey mesh at height y: a polygon (even-odd, so courtyards stay open)."""
    d = T[:, :, 1] - y
    segs = []
    for t, s in zip(T[(d.min(1) < 0) & (d.max(1) >= 0)], d[(d.min(1) < 0) & (d.max(1) >= 0)]):
        # Cut each edge from its lower-sorted end, so two triangles sharing it give the very same point.
        pts = [cut(t[i], t[j], y) for i, j in ((0, 1), (1, 2), (2, 0)) if (s[i] < 0) != (s[j] < 0)]
        if len(pts) == 2:
            segs.append(pts)
    out = Polygon()
    if segs:
        lines = shapely.get_parts(shapely.node(shapely.set_precision(MultiLineString(segs), 0.02)))   # snap the survey's mm gaps shut
        for p in shapely.get_parts(shapely.polygonize(lines)):
            out = out.symmetric_difference(p)
    return out


def convex_pieces(g, min_area=0.05):
    """Split a polygon into few convex pieces: constrained triangles, then merge neighbours while convex."""
    parts = [t for p in polys(g) for t in shapely.constrained_delaunay_triangles(p).geoms]
    done = False
    while not done:
        done = True
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                if parts[i].intersection(parts[j]).length > 1e-6:
                    u = parts[i].union(parts[j])
                    if u.geom_type == "Polygon" and u.convex_hull.area - u.area < 1e-6:
                        parts[i] = u
                        del parts[j]
                        done = False
                        break
            if not done:
                break
    return [orient(p.simplify(0.001)) for p in parts if p.area > min_area]


def collision(gf, bid, T, fp, base, gmin, gmax, on_podium):
    """Convex pieces (ring, y0, y1) in world metres. Below 5.1 m above the pavement only the real cross-section
    between 0.5 and 5 m counts, and never on a level-0 carriageway; above it the full outline, so upper floors
    may overhang the street."""
    top = float(T[:, :, 1].max())
    if on_podium:
        return [(p, base, top) for p in convex_pieces(fp)]
    x0, z0, x1, z1 = fp.bounds
    X, Z = np.meshgrid(np.arange(x0 - 1, x1 + 1, 0.5), np.arange(z0 - 1, z1 + 1, 0.5))
    X, Z = X.ravel(), Z.ravel()
    road = gf.cls(X, Z) == 1
    cw = unary_union(list(shapely.box(X[road] - 0.25, Z[road] - 0.25, X[road] + 0.25, Z[road] + 0.25))) if road.any() else Polygon()
    under = np.asarray(gf.height(X[road], Z[road]), float)[fp.buffer(0).intersects(shapely.points(X[road], Z[road])) if road.any() else []]
    y_full = max(gmax, float(np.nanmax(under)) if len(under) and not np.isnan(under).all() else gmax) + 5.1
    body = unary_union([slice_at(T, y) for y in np.arange(gmin + 0.513, y_full - 0.1, 1.0)]).intersection(fp)
    if body.area < 0.6 * fp.area:                  # the survey mesh is open at street level here: use the outline
        body = fp
    body = body.difference(cw)
    return [(p, gmin - 0.3, y_full - 0.1) for p in convex_pieces(body)] + [(p, y_full, top) for p in convex_pieces(fp)]


def storeys(roof, ground, st, ground_h):
    """(top of the street storey, number of upper storeys); every storey is 2.6-5.5 m high."""
    h = roof - ground
    if h - ground_h < MIN_STOREY:                  # too low for a shop storey plus a floor above
        if h < 2 * MIN_STOREY:
            return roof, 0                         # one storey
        ground_h = h / 2                           # two low storeys
    rest = roof - ground - ground_h
    n = max(1, round(rest / st["floor"]))
    n = max(min(n, int(rest // MIN_STOREY)), math.ceil(rest / MAX_STOREY))
    return ground + ground_h, n


def build(block: str, out_dir: Path):
    man = json.loads((BLOCKS / f"{block}.json").read_text())
    rf = RULES / f"{block}.json"
    rules = json.loads(rf.read_text())["buildings"] if rf.exists() else {}
    centre = np.array(man["center"], float)
    gf, nb = GroundFacts(), Neighbours(block)
    fp = {r["id"]: shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]}
    M = defaultdict(Mesh)
    facts, sockets, solids = [], [], []

    for r in man["buildings"]:
        bid = r["id"]
        T, base = load(r)
        top = float(T[:, :, 1].max())
        ov = rules.get(bid, {})
        ring = fp[bid].buffer(0.5).exterior if fp[bid].geom_type == "Polygon" else fp[bid].convex_hull.buffer(0.5).exterior
        pts = [ring.interpolate(t, normalized=True) for t in np.linspace(0, 1, max(24, int(ring.length)), endpoint=False)]
        gh = np.asarray(gf.height([p.x for p in pts], [p.y for p in pts]), float)
        gmin, gmax = float(np.nanmin(gh)), float(np.nanmax(gh))
        on_podium = base > gmax + 2.5
        carries = [i for i, g, b, _ in nb.items if i != bid and b > base + 5 and g.intersection(fp[bid]).area > 0.5 * g.area]
        roof = float(ov.get("roof", main_roof(T, base, top)))
        style = ov.get("style") or style_for(top - base, bool(carries), on_podium)
        st = STYLES[style]
        sd = seed_of(bid)
        wall = ov.get("wall") or PALETTE[style][sd % len(PALETTE[style])]
        seed = 0.05 + 0.9 * (sd % 997) / 997
        wall_c = np.r_[srgb(wall), seed]
        ground_c = np.r_[srgb(ov.get("ground", "#8f8b84")), seed]
        # The street storey ends one shop height above the highest pavement around the building.
        g_top, floors = storeys(roof, base if on_podium else gmax, st, 0.0 if on_podium else
                                float(ov.get("ground_h", 4.6 if roof - gmax > 9 else 3.6)))
        if "floors" in ov:
            floors = int(ov["floors"])
        fh = (roof - g_top) / floors if floors else roof - g_top
        walls, rest = facets(T)
        nwin = 0

        def emit(mat, tri2, pl, uvf, uv2, rgba):
            if not len(tri2):
                return
            (u, m, d, s_, n3), q = pl, tri2.reshape(-1, 2)
            P = q[:, :1] * u + np.c_[np.zeros(len(q)), q[:, 1], np.zeros(len(q))] + (d + s_ * q[:, 1:]) * m
            # glTF front faces are counter-clockwise; (along, up) already is, seen from outside.
            M[mat].add(P - centre, n3, uvf(q), uv2, rgba)

        # Window cells per chain of walls; each run is then cut into one flat rectangle per wall it crosses.
        grid = defaultdict(list)
        for chain in chains(walls):
            U = unary_union([translate(walls[k][0], off) for k, off in chain])
            u0, v0, u1, v1 = U.bounds
            if not (u1 - u0 >= MIN_WALL_W and v1 - max(v0, g_top) >= MIN_BAND and ov.get("windows", True)):
                continue
            bays = max(1, round((u1 - u0 - 2 * EDGE) / st["bay"]))
            bw = (u1 - u0 - 2 * EDGE) / bays
            fat = U.buffer(STEP)
            shapely.prepare(fat)
            # The building-wide storey grid first; a wall that is itself one storey high (the survey cuts slab-and-band
            # facades into such strips) gets one row fitted to its own bottom and top instead.
            band = MIN_BAND <= v1 - v0 <= MAX_STOREY and v0 >= g_top - 0.3
            for y_ref, h_row, n_rows in ([(g_top, fh, floors)] if floors else []) + ([(v0, v1 - v0, 1)] if band else []):
                cells = []
                for j in range(n_rows):
                    y0 = y_ref + j * h_row
                    if y0 + h_row < v0 or y0 > v1:
                        continue
                    for i in range(bays):
                        a = u0 + EDGE + i * bw
                        if not fat.contains(box(a, y0, a + bw, y0 + h_row)):
                            continue
                        k, off = next(((k, off) for k, off in chain if walls[k][0].bounds[0] + off <= a + bw / 2 <= walls[k][0].bounds[2] + off), (None, 0))
                        if k is None:
                            continue
                        wu, wm, wd, ws, _ = walls[k][1]
                        x, z = (wd + ws * g_top + 0.9) * wm[[0, 2]] + (a + bw / 2 - off) * wu[[0, 2]]
                        if not nb.cover(bid, x, z, y0 + h_row / 2):
                            cells.append((i, j))
                nwin += len(cells)
                for i, j, w, h in runs(cells):
                    a, t = u0 + EDGE + i * bw, y_ref + (j + h) * h_row
                    t = v1 if abs(t - v1) < 0.03 else t   # no sliver of wall between a window and the parapet
                    for k, off in chain:
                        x0, x1 = max(a, walls[k][0].bounds[0] + off), min(a + w * bw, walls[k][0].bounds[2] + off)
                        if x1 - x0 > 1e-3:
                            grid[k].append((x0 - off, y_ref + j * h_row, x1 - off, t, off - u0 - EDGE, bw, y_ref, h_row))
                if cells:
                    break

        for k, (poly, pl) in enumerate(walls):
            u, m, d = pl[:3]
            u0, v0, u1, v1 = poly.bounds
            at = lambda a, o, y=g_top: (d + pl[3] * y + o) * m[[0, 2]] + a * u[[0, 2]]
            low = not on_podium and v0 < g_top - 0.3
            street = box(u0 - 1, v0 - 1, u1 + 1, g_top) if low else Polygon()
            upper = poly.difference(street)
            wins = []
            for x0, y, x1, t, shift, bw, y_ref, h_row in grid[k]:
                wins.append(box(x0, y, x1, t))
                q = np.array([[x0, y], [x1, y], [x1, t], [x0, y], [x1, t], [x0, t]])
                emit(f"ShellWindow_{style}", q[None].reshape(-1, 3, 2), pl,
                     lambda q, c=shift, bw=bw, y_ref=y_ref, h_row=h_row: np.c_[(q[:, 0] + c) / bw, (q[:, 1] - y_ref) / h_row + round(y_ref)],
                     [bw, h_row], wall_c)
            plain = upper.difference(unary_union(wins)) if wins else upper
            metric = lambda q: q.copy()
            emit("ShellWall", triangulate(plain), pl, metric, [0, 0], wall_c)
            if low:
                g = poly.intersection(street)
                emit("ShellGround", triangulate(g), pl, metric, [0, 0], ground_c)
                for q in polys(g):
                    a0, b0, a1, _ = q.bounds
                    # Ground beside this piece, 0.5 m out: where the street storey stands.
                    al = np.linspace(a0, a1, max(2, int((a1 - a0) / 0.5)))
                    gz = np.asarray(gf.height(*np.array([at(a, 0.5) for a in al]).T), float)
                    if np.isnan(gz).all():
                        gz = np.array([base])
                    if b0 < np.nanmax(gz) + 0.4:   # the wall stands on the ground: carry it below the pavement
                        sk = box(a0, min(np.nanmin(gz), base) - 0.5, a1, b0 + 0.02)
                        emit("ShellGround", triangulate(sk), pl, metric, [0, 0], ground_c)
                        if q.area >= 2 and a1 - a0 >= 1.5:
                            sockets.append(socket(gf, nb, bid, pl, a0, a1, b0, g_top))
        for ring, y0, y1 in collision(gf, bid, T, fp[bid], base, gmin, gmax, on_podium):
            solids.append({"building": bid, "y0": round(y0, 2), "y1": round(y1, 2),
                           "ring": [[round(x, 2), round(z, 2)] for x, z in ring.exterior.coords[:-1]]})
        rn = np.cross(rest[:, 1] - rest[:, 0], rest[:, 2] - rest[:, 0])
        rn /= np.linalg.norm(rn, axis=1, keepdims=True)
        roofc = np.r_[srgb(ov.get("roof_colour", "#8a8780")), seed]
        P = rest.reshape(-1, 3)
        M["ShellRoof"].add(P - centre, np.repeat(rn, 3, 0), P[:, [0, 2]].copy(), [0, 0], roofc)
        facts.append({"id": bid, "style": style, "wall": wall, "colour_evidence": ov.get("evidence"), "base": round(base, 3),
                      "top": round(top, 3), "main_roof": round(roof, 3), "ground_min": round(gmin, 3), "ground_max": round(gmax, 3),
                      "on_podium": bool(on_podium), "storeys": floors + (0 if on_podium else 1), "storey_h": round(fh, 2),
                      "windows": nwin, "survey_tris": len(T)})

    socks = merge_sockets([s for s in sockets if s])
    for mesh in M.values():
        assert mesh.tris()
    write_glb(out_dir / f"{block}.glb", M)
    (out_dir / f"{block}_collision.json").write_text(json.dumps({"block": block, "pieces": solids}, separators=(",", ":")) + "\n")
    FRONT.mkdir(parents=True, exist_ok=True)
    (FRONT / f"{block}_sockets.json").write_text(json.dumps({"block": block, "sockets": socks}, indent=1) + "\n")
    (FRONT / f"{block}_shells.json").write_text(json.dumps({"block": block, "center": man["center"], "buildings": facts,
        "triangles": {k: m.tris() for k, m in sorted(M.items())}}, indent=1) + "\n")
    if out_dir == OUT:
        update_index(block, man["center"], (out_dir / f"{block}.glb").stat().st_size, sum(m.tris() for m in M.values()), len(facts))
    print(f"{block}: {len(facts)} buildings, {len(solids)} collision pieces, {sum(m.tris() for m in M.values())} triangles "
          f"({sum(f['survey_tris'] for f in facts)} in the survey), {sum(f['windows'] for f in facts)} windows, {len(socks)} sockets")


def update_index(block, centre, size, tris, buildings):
    """Register the block in assets/city/city_index.json, which scenes/city/district_blocks.tscn is assembled from."""
    f = ROOT / "assets/city/city_index.json"
    idx = json.loads(f.read_text())
    idx["version"] = 3
    idx.pop("note", None)
    entry = {"name": block, "path": f"res://assets/city/blocks/{block}.glb", "center": centre, "bytes": size,
             "triangles": tris, "buildings": buildings,
             "manifest": f"res://assets/city/frontage/{block}_shells.json",
             "sockets": f"res://assets/city/frontage/{block}_sockets.json",
             "collision": f"res://assets/city/blocks/{block}_collision.json"}
    idx["blocks"] = sorted([b for b in idx["blocks"] if b["name"] != block] + [entry], key=lambda b: b["name"])
    f.write_text(json.dumps(idx, indent=1, ensure_ascii=False) + "\n")


def socket(gf, nb, bid, pl, a0, a1, y0, g_top):
    """A street-facing piece of ground-floor wall, or None if it faces a yard or another building."""
    u, m, d, s_, _ = pl
    xy = lambda a, o: (d + s_ * g_top + o) * m[[0, 2]] + a * u[[0, 2]]
    n = max(2, int((a1 - a0) / 0.5))
    al = np.linspace(a0 + 0.2, a1 - 0.2, n)
    seen = np.zeros(n, bool)
    for o in np.arange(0.5, STREET_REACH + 0.1, 0.5):
        q = np.array([xy(a, o) for a in al])
        seen |= np.isin(gf.cls(q[:, 0], q[:, 1]), (1, 2, 6, 7))
    open_ = np.array([not nb.cover(bid, *xy(a, 0.9), y0 + 2) for a in al])
    if (seen & open_).mean() < 0.5:
        return None
    return {"bid": bid, "m": m, "p0": xy(a0, 0), "p1": xy(a1, 0), "g_top": g_top, "gf": gf}


def merge_sockets(raw):
    """One socket per street side: pieces of one building facing the same way (within 12 degrees)
    and lying on one line (within 1.5 m) merge, even if the survey steps the wall."""
    groups = []
    for s in sorted(raw, key=lambda s: -np.linalg.norm(s["p1"] - s["p0"])):
        mid = (s["p0"] + s["p1"]) / 2
        for g in groups:
            h = g[0]
            if h["bid"] == s["bid"] and h["m"] @ s["m"] > math.cos(math.radians(12)) \
                    and abs((mid - h["p0"]) @ h["m"][[0, 2]]) < 1.5:
                g.append(s)
                break
        else:
            groups.append([s])
    out, count = [], defaultdict(int)
    for g in groups:
        h = g[0]
        ax = np.array([h["m"][2], 0, -h["m"][0]])
        t = [(p - h["p0"]) @ ax[[0, 2]] for s in g for p in (s["p0"], s["p1"])]
        a0, a1 = min(t), max(t)
        W = a1 - a0
        if W < 1.5:
            continue
        o = np.array([h["p0"][0], 0, h["p0"][1]]) + a0 * ax
        side = "ESWN"[round(math.degrees(math.atan2(h["m"][2], h["m"][0])) / 90) % 4]
        count[h["bid"], side] += 1
        k = count[h["bid"], side]
        nb = max(1, round(W / 4.5))
        mid = [o + (i + 0.5) * W / nb * ax + 0.5 * h["m"] for i in range(nb)]
        zb = h["gf"].height([p[0] for p in mid], [p[2] for p in mid])
        kd = h["gf"].kerb_dist([p[0] for p in mid], [p[2] for p in mid])
        out.append({"socket_id": f"{h['bid']}:{side}{k if k > 1 else ''}", "building": h["bid"],
                    "origin": [round(float(o[0]), 3), round(float(np.nanmin(zb)), 3), round(float(o[2]), 3)],
                    "axis": [round(float(v), 5) for v in ax], "normal": [round(float(v), 5) for v in h["m"]],
                    "width": round(float(W), 3), "bays": [round(float(i * W / nb), 3) for i in range(nb + 1)],
                    "bays_from": "even split near 4.5 m; replace with the photographed columns in stage 3",
                    "z_base": [round(float(v), 3) for v in zb], "shop_top": round(float(max(s["g_top"] for s in g)), 3),
                    "kerb_dist": [round(float(v) + 0.5, 2) for v in kd]})
    return sorted(out, key=lambda s: s["socket_id"])


def write_glb(path: Path, M):
    chunks, views, accs, mats, prims, size = [], [], [], [], [], 0

    def acc(a, typ, comp=5126, bounds=False):
        nonlocal size
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        views.append({"buffer": 0, "byteOffset": size, "byteLength": len(b), "target": 34963 if typ == "SCALAR" else 34962})
        chunks.append(b)
        size += len(b)
        e = {"bufferView": len(views) - 1, "componentType": comp, "count": len(a), "type": typ}
        if bounds:
            e |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        accs.append(e)
        return len(accs) - 1

    for name in sorted(M):
        m = M[name]
        cols = [np.vstack(c).astype(np.float32) for c in (m.p, m.n, m.uv, m.uv2, m.c)]
        A = np.hstack(cols).round(5)
        A, inv = np.unique(A, axis=0, return_inverse=True)
        p, n, uv, uv2, c = (np.ascontiguousarray(x.astype(np.float32)) for x in np.split(A, [3, 6, 8, 10], 1))
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        mats.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}})
        prims.append({"attributes": {"POSITION": acc(p, "VEC3", bounds=True), "NORMAL": acc(n, "VEC3"), "TEXCOORD_0": acc(uv, "VEC2"),
                                     "TEXCOORD_1": acc(uv2, "VEC2"), "COLOR_0": acc(c, "VEC4")},
                      "indices": acc(inv.reshape(-1).astype(np.uint32), "SCALAR", 5125), "material": len(mats) - 1})
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_shells.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": "Shells", "mesh": 0}], "meshes": [{"name": "Shells", "primitives": prims}], "materials": mats,
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": size}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + size) + struct.pack("<II", len(js), 0x4E4F534A) + js
                     + struct.pack("<II", size, 0x004E4942) + b"".join(chunks))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="+")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    for b in a.blocks:
        build(b, a.out)
