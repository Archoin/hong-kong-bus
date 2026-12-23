#!/usr/bin/env python3
"""Road paint (yellow and white) for the stage 1 ground tiles, from the Transport Department's surveyed markings.

Replaces the street kit's lines, which were offset from OpenStreetMap kerbs and run over the new pavements in pieces.
Input: tools/source/city/csdi/td_road_markings_city.json (fetch_road_markings.py). Output: assets/city/ground/paint/<tile>_paint.glb
with one surface per colour, materials YellowPaint and WhitePaint.

Yellow
  RM1040  double yellow line, no stopping at any time      two stripes
  RM1041  single yellow line, no stopping at the times shown   one stripe
  yellow box, crossing stripes                                 as drawn
Codes read off photos, not the manual: Mapillary, kaartcam, 2017-04-11, north_01 and fwd_03, Des Voeux Road West at Wilmer
Street. Stripe and gap widths are estimates from the same photos; check them against TPDM volume 3 when we have it.

White: only what has a source, see docs/ROAD_MARKINGS.md (which also lists what is left out).
  lane, centre, warning and edge lines, double white lines, stop and give-way lines with their triangle, bus stop bays,
  lane arrows, STOP / SLOW / KEEP CLEAR / BUS STOP lettering. Zebra stripes and parking bays are not drawn.
A symbol point's `angle` is the direction of travel, degrees anticlockwise from east (checked against OSM one-way streets;
for STOP and KEEP CLEAR it is travel minus 90).

Lines are joined end to end, corners rounded where the survey has a bend, then draped on the ground every 0.5 m.
usage: build_road_paint.py <tile> [...] | --all   [--check]"""
import argparse, json, math, struct, sys
from functools import lru_cache
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, polygonize, substring, unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts, tile_rect
OUT = ROOT / "assets/city/ground/paint"
STRIPE, GAP, BOX_LINE, LIFT, STEP = 0.10, 0.10, 0.15, 0.03, 0.5
FLAT = 0.004                                                                    # join_flat; the paint floats LIFT above the ground
YELLOW = [0.88, 0.62, 0.045, 1.0]      # linear; worn thermoplastic, not lamp yellow
WHITE = [0.72, 0.72, 0.69, 1.0]        # linear; the game sets its own colour by material name
# Sizes in metres from Cap. 374G, Schedule 2 (figure number behind each). code: [(sideways offset, mark, gap, width)], gap 0 = solid
LINES = {
    "RM1001": [(-0.125, 1, 0, 0.15), (0.125, 1, 0, 0.15)],       # 501 double white line
    "RM1002": [(-0.125, 1, 0, 0.15), (0.125, 1, 5, 0.15)],       # 502, one side broken; which side is not known
    "RM1003": [(0.125, 1, 0, 0.15), (-0.125, 1, 5, 0.15)],       # 502, the other way round
    "RM1011": [(0, 1, 0, 0.20)],                                 # 506 stop line at signals
    "RM1012": [(-0.25, 1, 0, 0.20), (0.25, 1, 0, 0.20)],         # 507 stop lines at a STOP sign
    "RM1013": [(-0.2, 0.5, 0.3, 0.20), (0.2, 0.5, 0.3, 0.20)],   # 508 give-way lines
    "RM1101": [(0, 1, 5, 0.10)], "RM1102": [(0, 2, 7, 0.10)],    # 601 lane lines
    "RM1103": [(0, 3, 5, 0.10)],                                 # 602 line between opposing traffic
    "RM1104": [(0, 4, 2, 0.10)], "RM1105": [(0, 6, 3, 0.10)],    # 603 warning lines
    "RM1106": [(0, 0.6, 0.3, 0.10)], "RM1107": [(0, 1, 1, 0.10)],  # 605, 606 edge lines at junctions, lay-bys, bus stops
    "RM1108": [(0, 1, 3.5, 0.10)], "RM1109": [(0, 1, 0, 0.10)],  # 607 edge of carriageway
}
BUS_BAY, BUS_BAY_CODES, BUS_REACH = (1.0, 1.0, 0.10), ("RM1007", "RM1048"), 3.5
LETTER = 0.10                          # stroke width of lettering: an estimate, the widest that keeps the characters open
ARROW_CODES = ("1019", "1021", "1023", "1025", "1027")
WORD_CODES = ("1047", "1049", "1138", "1140", "1141")
# A surveyed lettering block per code to stamp at symbol points: degrees from east (x to z) that reads upright.
STAMP = {"1138": 221.04, "1140": 202.18, "1141": -15.31}
TURN = {"1138": 90.0, "1140": 90.0}    # these two symbol cells are drawn a quarter turn from the others (same OSM check)
# Arrow outlines in (metres forward of the tail, metres left), traced from the surveyed symbol_line outlines.
_LEFT = [(4.0, .32), (3.02, .61), (2.25, .31), (2.8, .31), (2.77, .25), (2.74, .2), (2.69, .17), (2.64, .12), (2.57, .09), (2.53, .08), (2.47, .07), (2.4, .06),
         (0, .15), (0, -.15), (2.83, -.04), (2.9, -.03), (2.94, -.02), (2.98, .01), (3.05, .04), (3.1, .09), (3.13, .14), (3.16, .2), (3.19, .25), (3.21, .31)]
_AHEAD = [(0, .15), (0, -.15), (2.51, -.05), (2.51, -.27), (4.0, 0), (2.51, .28), (2.5, .06)]
_AHEAD_RIGHT = [(2.5, .06), (0, .15), (0, -.15), (1.48, -.08), (1.54, -.11), (1.59, -.16), (1.65, -.18), (1.68, -.25), (1.7, -.29), (1.73, -.35), (1.75, -.41),
                (1.75, -.49), (1.3, -.49), (1.84, -.94), (2.64, -.48), (1.93, -.46), (1.91, -.38), (1.9, -.3), (1.87, -.2), (1.82, -.13), (1.74, -.07),
                (2.51, -.05), (2.51, -.27), (4.0, 0), (2.51, .28)]
_mirror = lambda p: [(u, -v) for u, v in p]
# Half of the hollow give-way triangle, figure 608: 3.6 m long, 1.2 m wide, bar 0.6 m, sides 0.15 m; the point is towards the driver.
_GIVE_WAY = [(0.2 + f, w) for f, w in ((0, 0), (3.6, 0.6), (3.6, 0), (3.0, 0), (3.0, 0.348), (0.91, 0))]
ARROWS = {"1017": [_AHEAD], "1019": [_LEFT], "1021": [_mirror(_LEFT)], "1023": [_LEFT, _mirror(_LEFT)], "1025": [_AHEAD_RIGHT],
          "1027": [_mirror(_AHEAD_RIGHT)], "1029": [_AHEAD_RIGHT, _mirror(_AHEAD_RIGHT)],
          "1115": [_GIVE_WAY, _mirror(_GIVE_WAY)]}
GF = GroundFacts()


@lru_cache(None)
def data():
    return json.loads((ROOT / "tools/source/city/csdi/td_road_markings_city.json").read_text())


def smooth(p, closed=False):
    """Round the bends: Chaikin cuts, at most 0.6 m from a corner, only where the line turns 4 to 75 degrees."""
    p = np.asarray(p, float)
    for _ in range(4):
        if len(p) < 3:
            break
        out = [p[0]]
        for a, b, c in zip(p, p[1:], p[2:]):
            u, v = b - a, c - b
            lu, lv = np.hypot(*u), np.hypot(*v)
            t = math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v))) if lu * lv else 0
            if 4 < t < 75:
                r = min(0.6, lu / 4), min(0.6, lv / 4)
                out += [b - u / lu * r[0], b + v / lv * r[1]]
            else:
                out.append(b)
        p = np.array(out + [p[-1]])
    return p


def joined(rows):
    parts = [LineString(l) for r in rows if r["level"] in (None, "") for l in r["lines"] if len(l) > 1 and LineString(l).length > 0.05]
    m = linemerge(MultiLineString([shapely.set_precision(q, 0.02) for q in parts if not shapely.set_precision(q, 0.02).is_empty])) if parts else MultiLineString()
    return [g for g in getattr(m, "geoms", [m]) if g.length > 0.05]


def stripes(line, offs, width, step=STEP, rounded=True):
    """Quads along a line at sideways offsets, mitred at the bends."""
    p = smooth(line.coords) if rounded else np.asarray(line.coords, float)
    g = LineString(p); n = max(1, math.ceil(g.length / step))
    at = np.unique(np.r_[np.linspace(0, g.length, n + 1), [g.project(shapely.Point(q)) for q in p]].round(3))
    at = at[np.r_[True, np.diff(at) > 0.02]]
    q = np.array([g.interpolate(d).coords[0] for d in at])
    if len(q) < 2:
        return []
    d = np.diff(q, axis=0); d /= np.maximum(np.hypot(*d.T)[:, None], 1e-9)
    nrm = np.c_[-d[:, 1], d[:, 0]]
    a, b = np.vstack([nrm[:1], nrm]), np.vstack([nrm, nrm[-1:]])
    m = a + b; m /= np.maximum(np.hypot(*m.T)[:, None], 1e-6)
    m /= np.clip((m * b).sum(1), 0.5, 1)[:, None]
    out = []
    for o in offs:
        L, R = q + m * (o + width / 2), q + m * (o - width / 2)
        out += [np.array([L[k], L[k + 1], R[k + 1], R[k]]) for k in range(len(q) - 1)]
    return out


def quads():
    """Every yellow quad in the city once, [4 x 2 arrays]."""
    D, out = data(), []
    for code, offs in (("RM1040", ((STRIPE + GAP) / 2, -(STRIPE + GAP) / 2)), ("RM1041", (0.0,))):
        for g in joined([r for r in D["restriction"] if r["code"] == code]):
            out += stripes(g, offs if g.length > 1.2 else (0.0,), STRIPE)      # the short ticks that close a line are single
    for r in D["yellow_box"]:
        if r["level"] in (None, ""):
            for l in r["lines"]:
                if len(l) > 1 and LineString(l).length > 0.05:
                    g = LineString(l); p = np.array(g.coords)
                    for a, b in zip(p, p[1:]):
                        n = max(1, math.ceil(np.hypot(*(b - a)) / STEP)); s = np.linspace(a, b, n + 1); u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
                        w = np.array([-u[1], u[0]]) * BOX_LINE / 2
                        out += [np.array([s[k] + w, s[k + 1] + w, s[k + 1] - w, s[k] - w]) for k in range(n)]
    bars = unary_union([LineString(l) for r in D["crossing"] if r["level"] in (None, "") for l in r["lines"] if len(l) > 1])
    for poly in polygonize(shapely.set_precision(bars, 0.02)):
        q = poly.minimum_rotated_rectangle
        if q.geom_type != "Polygon" or not 0.3 < poly.area < 8 or poly.area < 0.85 * q.area:
            continue
        c = np.array(q.exterior.coords[:4])
        if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])):
            c = np.roll(c, -1, 0)
        if np.hypot(*(c[2] - c[1])) > 1.0:                                      # the gap between two bars, or a refuge
            continue
        s = np.array([(1 - u) * ((1 - v) * c[0] + v * c[3]) + u * ((1 - v) * c[1] + v * c[2]) for u in (0.05, 0.35, 0.65, 0.95) for v in (0.1, 0.5, 0.9)])
        if not np.isin(GF.cls(s[:, 0], s[:, 1]), (1, 6)).mean() > 0.75:         # our kerb stands where this bar was painted
            continue
        n = max(1, math.ceil(np.hypot(*(c[1] - c[0])) / STEP)); A, B = np.linspace(c[0], c[1], n + 1), np.linspace(c[3], c[2], n + 1)
        out += [np.array([A[k], A[k + 1], B[k + 1], B[k]]) for k in range(n)]
    return out


def rows(group, *codes):
    return [r for r in data()[group] if r["level"] in (None, "") and str(r["code"]).split(" ")[0] in codes]


def parts(rs):
    return [LineString(l) for r in rs for l in r["lines"] if len(l) > 1 and LineString(l).length > 0.05]


def dashes(line, mark, gap, width, off=0.0):
    out = []
    for s in np.arange(0, line.length, mark + gap):
        d = substring(line, s, min(s + mark, line.length))
        if d.length > min(0.3, mark / 2):
            out += stripes(d, (off,), width)
    return out


def fill(poly, cell=1.0):
    """Triangles over a polygon, cut into cells so that they can follow the ground."""
    x0, z0, x1, z1 = poly.bounds
    out = []
    for x in np.arange(x0, x1, cell):
        for z in np.arange(z0, z1, cell):
            piece = poly.intersection(box(x, z, x + cell, z + cell))
            for g in getattr(piece, "geoms", [piece]):
                if g.geom_type == "Polygon" and g.area > 1e-4:
                    out += [np.array(t.exterior.coords[:3]) for t in shapely.constrained_delaunay_triangles(g).geoms]
    return out


def clusters(lines, tol=0.25):
    if not lines:
        return []
    u = unary_union([g.buffer(tol) for g in lines]); tree = shapely.STRtree(lines)
    return [[lines[i] for i in tree.query(p, predicate="intersects")] for p in getattr(u, "geoms", [u])]


def strokes(lines, width):
    """Lettering as one merged shape, so that crossing strokes neither overlap nor spike at the corners."""
    u = unary_union([g.simplify(0.02).buffer(width / 2, cap_style="flat", join_style="mitre", mitre_limit=1.5) for g in lines])
    return [t for g in getattr(u, "geoms", [u]) for t in fill(g.simplify(0.01))]


def stamp_words(code):
    """The largest surveyed block of this lettering, in (forward, left) about its centre."""
    cc = max(clusters(parts(rows("symbol_line", code))), key=len)
    t = math.radians(STAMP[code]); f = np.array([math.cos(t), math.sin(t)]); left = np.array([f[1], -f[0]])
    local = [np.c_[np.array(g.coords) @ f, np.array(g.coords) @ left] for g in cc]
    every = np.vstack(local); mid = (every.min(0) + every.max(0)) / 2
    return [LineString(p - mid) for p in local]


def place(p, at, angle):
    a = math.radians(angle); f = np.array([math.cos(a), -math.sin(a)]); left = np.array([f[1], -f[0]])
    return np.asarray(at) + np.outer(p[:, 0], f) + np.outer(p[:, 1], left)


def white():
    """Every white mark, [(kind, whole symbol or not, [pieces])]; a piece is a quad or triangle, n x 2."""
    out = []
    for code, stripes_of in LINES.items():
        rs = rows("line", code) + rows("line_pattern", code)
        for off, mark, gap, width in stripes_of:
            if gap:
                out += [("line " + code, False, dashes(g, mark, gap, width, off)) for g in parts(rs)]
            else:
                out += [("line " + code, False, stripes(g, (off,), width)) for g in joined(rs)]
    stops = unary_union(parts(rows("symbol_line", "1047")))                      # the BUS STOP lettering marks the bays
    for g in parts(rows("line_pattern", *BUS_BAY_CODES)):
        if g.distance(stops) < BUS_REACH:
            out.append(("bus bay", False, dashes(g, *BUS_BAY)))
    for code in WORD_CODES:
        out += [("lettering " + code, False, strokes(parts([r]), LETTER)) for r in rows("symbol_line", code)]
    for code in ARROW_CODES:
        for cc in clusters(parts(rows("symbol_line", code))):
            rings = list(polygonize(unary_union([shapely.set_precision(g, 0.05) for g in cc])))
            big = [r for r in rings if r.area > 0.3]
            out.append(("arrow outline " + code, True, [t for r in big for t in fill(r)] if big else strokes(cc, 0.1)))
    for code, shapes in ARROWS.items():
        shape = unary_union([Polygon(s).buffer(0) for s in shapes])
        shape = shapely.transform(shape, lambda p: p - (2.0, 0.0))              # the point is taken as the middle of the arrow
        local = fill(shape)
        out += [("arrow " + code, True, [place(t, r["lines"][0][0], r["angle"]) for t in local]) for r in rows("symbol_point", code)]
    for code in STAMP:
        words = strokes(stamp_words(code), LETTER)
        out += [("word " + code, True, [place(t, r["lines"][0][0], r["angle"] + TURN.get(code, 0)) for t in words])
                for r in rows("symbol_point", code)]
    return [(k, w, q) for k, w, q in out if q]


def drape(v):
    """v: m x k x 2 pieces. Returns (which lie on a road, which are kept, heights of the kept, class of every corner)."""
    x, z = v[..., 0].ravel(), v[..., 1].ravel()
    k = v.shape[1]
    y, c = np.asarray(GF.height(x, z)).reshape(-1, k), np.asarray(GF.cls(x, z)).reshape(-1, k)
    road = np.isin(c, (1, 6)).sum(1) >= 2                                       # paint belongs on a road: never up a kerb or on a lawn
    ok = road & np.isfinite(y).all(1) & (np.ptp(y, axis=1) < 0.25)
    # a corner standing on the kerb would lift the stripe: use the road side's height
    yy = np.where(np.isin(c, (1, 6)), y, np.nan)[ok]
    low = np.nanmin(yy, axis=1, keepdims=True) if len(yy) else yy[:, :1]
    return road, ok, np.where(np.isfinite(yy), yy, low), c


def join_flat(v, yy):
    """Neighbouring pieces of one line become one piece while every corner in between stays within FLAT of it.
    A line is cut every 0.5 m to follow the ground; on an even road most of those cuts say nothing."""
    q = np.dstack([v[..., 0], yy, v[..., 1]]).astype(float)                      # m x 4 x 3: left, left next, right next, right
    link = (np.abs(q[:-1, 1] - q[1:, 0]).max(1) < 1e-3) & (np.abs(q[:-1, 2] - q[1:, 3]).max(1) < 1e-3)
    out, k = [], 0
    while k < len(q):
        e = k
        while e + 1 < len(q) and link[e] and e - k < 60:
            ok = True
            for a, b, m in ((q[k, 0], q[e + 1, 1], q[k:e + 1, 1]), (q[k, 3], q[e + 1, 2], q[k:e + 1, 2])):
                d = b - a; t = np.clip((m - a) @ d / max(d @ d, 1e-12), 0, 1)
                ok = ok and np.abs(m - a - t[:, None] * d).max() < FLAT
            if not ok:
                break
            e += 1
        out.append([q[k, 0], q[e, 1], q[e, 2], q[k, 3]]); k = e + 1
    out = np.array(out)
    return out[..., [0, 2]], out[..., 1]


def mesh(v, yy):
    """Vertices and upward triangles for kept pieces."""
    if v.shape[1] == 4:
        v, yy = join_flat(v, yy)
    k = v.shape[1]; fan = np.array([0, 1, 2, 0, 2, 3] if k == 4 else [0, 1, 2])
    p = np.stack([v[..., 0], yy + LIFT, v[..., 1]], -1).astype(np.float32).reshape(-1, 3)
    i = (np.arange(len(v))[:, None] * k + fan).astype(np.uint32)
    a, b, d = (p[i[:, n]] for n in range(3))
    flip = np.cross(b - a, d - a)[:, 1] < 0
    i[flip] = i[flip][:, [0, 2, 1, 0, 3, 2] if k == 4 else [0, 2, 1]]
    _, first, to = np.unique(np.rint(p.astype(float) * 1000).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return p[first], to.reshape(-1)[i.ravel()].astype(np.uint32)


def tile_of(q):
    i, j = np.floor(np.mean(q, 0) / 100).astype(int)
    return f"block_{i}_{j}"


@lru_cache(None)
def by_tile():
    q = np.array(quads()); m = q.mean(1); t = {}
    for k, (i, j) in enumerate(np.floor(m / 100).astype(int)):
        t.setdefault(f"block_{i}_{j}", []).append(k)
    return q, t


@lru_cache(None)
def white_by_tile():
    """White pieces that lie on a road, {tile: {corners: [pieces]}}, and counts per kind."""
    W = white()
    tiles, stats = {}, {}
    flat = {3: [], 4: []}; owner = {3: [], 4: []}
    for n, (_, _, qs) in enumerate(W):
        for q in qs:
            flat[len(q)].append(q); owner[len(q)].append(n)
    res, share = {}, np.zeros((len(W), 2))
    for k in (3, 4):
        v, own = np.array(flat[k]), np.array(owner[k])
        road, ok, yy, c = drape(v)
        np.add.at(share, own, np.c_[ok, np.ones(len(ok))])
        res[k] = (v, own, road, ok, yy, c)
    whole = np.array([w for _, w, _ in W])
    drop = whole & (share[:, 0] < 0.8 * share[:, 1])                            # half an arrow is worse than none
    kind = np.array([n.split()[0] + (" " + n.split()[-1] if " " in n else "") for n, _, _ in W])
    for k, (v, own, road, ok, yy, c) in res.items():
        for name in np.unique(kind[own]):
            m = kind[own] == name
            s = stats.setdefault(str(name), np.zeros(4, int))                     # pieces, off our roads, off carriageway, drawn
            s += [m.sum(), (~road[m]).sum(), ((c[m] == 1).sum(1) * 2 < k).sum(), (ok[m] & ~drop[own[m]]).sum()]
        keep = ~drop[own[ok]]
        for q, y in zip(v[ok][keep], yy[keep]):
            tiles.setdefault(tile_of(q), {3: [], 4: []})[k].append((q, y))
    return tiles, stats


def build(tile, write=True):
    q, t = by_tile()
    surfaces, info = [], {"tile": tile, "quads": 0, "dropped": 0, "off_road": 0, "white": 0, "triangles": 0}
    if tile in t:
        v = q[t[tile]]
        road, ok, yy, _ = drape(v)
        info.update(quads=int(ok.sum()), dropped=int((~ok).sum()), off_road=int((~road).sum()))
        if ok.any():
            surfaces.append(("YellowPaint", YELLOW, *mesh(v[ok], yy)))
    w = white_by_tile()[0].get(tile)
    if w:
        ps, ix, base = [], [], 0
        for k in (4, 3):
            if w[k]:
                p, i = mesh(np.array([a for a, _ in w[k]]), np.array([b for _, b in w[k]]))
                ps.append(p); ix.append(i + np.uint32(base)); base += len(p); info["white"] += len(w[k])
        surfaces.append(("WhitePaint", WHITE, np.vstack(ps), np.concatenate(ix)))
    if not surfaces:
        return None
    info["triangles"] = sum(len(i) // 3 for *_, i in surfaces)
    if write:
        glb(OUT / f"{tile}_paint.glb", surfaces)
    return info


def glb(path, surfaces):
    blobs, views, acc, prims, mats, off = [], [], [], [], [], 0
    for n, (name, colour, p, idx) in enumerate(surfaces):
        nrm = np.tile(np.float32([0, 1, 0]), (len(p), 1))
        small = len(p) < 65535
        for b in (p.tobytes(), nrm.tobytes(), idx.astype(np.uint16 if small else np.uint32).tobytes()):
            b += b"\0" * (-len(b) % 4)
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)}); blobs.append(b); off += len(b)
        acc += [{"bufferView": 3 * n, "componentType": 5126, "count": len(p), "type": "VEC3", "min": p.min(0).tolist(), "max": p.max(0).tolist()},
                {"bufferView": 3 * n + 1, "componentType": 5126, "count": len(p), "type": "VEC3"},
                {"bufferView": 3 * n + 2, "componentType": 5123 if small else 5125, "count": len(idx), "type": "SCALAR"}]
        prims.append({"attributes": {"POSITION": 3 * n, "NORMAL": 3 * n + 1}, "indices": 3 * n + 2, "material": n})
        mats.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": colour, "metallicFactor": 0, "roughnessFactor": 0.75}})
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_road_paint.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "RoadPaint", "mesh": 0}],
           "meshes": [{"name": "RoadPaint", "primitives": prims}], "materials": mats, "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": off}]}
    js = json.dumps(doc, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + off) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", off, 0x004E4942) + b"".join(blobs))


def all_tiles():
    return sorted(set(by_tile()[1]) | set(white_by_tile()[0]))


def check():
    """The whole city: joined lines bend smoothly, and paint stays on the road."""
    worst, sharp, n = 0, 0, 0
    for code in ("RM1040", "RM1041"):
        for g in joined([r for r in data()["restriction"] if r["code"] == code]):
            p = smooth(g.coords); d = np.diff(p, axis=0); d = d[np.hypot(*d.T) > 1e-6]
            t = np.degrees(np.abs(np.arctan2(d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0], (d[:-1] * d[1:]).sum(1))))
            n += len(t); sharp += int(((t > 20) & (t < 75)).sum()); worst = max(worst, float(t[t < 75].max()) if (t < 75).any() else 0)
    print(f"bends: {n} joints, {sharp} sharper than 20 degrees after rounding (worst {worst:.0f}; square ends are drawn that way in the survey)")
    r = [q for q in (build(t, False) for t in all_tiles() if (GF.tile(*map(int, t.split('_')[1:])) is not None)) if q]
    tot, off = sum(q["quads"] + q["dropped"] for q in r), sum(q["off_road"] for q in r)
    print(f"city: {len(r)} tiles, {tot} pieces, {off} ({off / tot:.1%}) fall off our roads and are left out")
    for q in sorted(r, key=lambda q: -q["off_road"])[:8]:
        print("  ", q)
    print("white, per kind: pieces / off our roads / off carriageway (class 1) / drawn")
    stats = white_by_tile()[1]
    for k, v in sorted(stats.items()) + [("ALL WHITE", sum(stats.values()))]:
        print(f"  {k:24s} {v[0]:7d} {v[1] / v[0]:6.1%} {(v[2]) / v[0]:6.1%} {v[3]:7d}")
    size = sum(f.stat().st_size for f in OUT.glob("*.glb"))
    print(f"triangles: {sum(q['triangles'] for q in r)}; files on disk {size / 1e6:.1f} MB")
    on = np.array([a for t in white_by_tile()[0].values() for k in (3, 4) for q, _ in t[k] for a in [q.mean(0)]])
    far = np.isin(GF.cls(on[:, 0], on[:, 1]), (1, 6)).mean()
    assert far > 0.97, f"white paint off the road: {1 - far:.1%} of drawn piece centres"
    print(f"drawn white piece centres on a road: {far:.1%}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tiles", nargs="*"); ap.add_argument("--all", action="store_true"); ap.add_argument("--check", action="store_true")
    a = ap.parse_args(); made = {}
    for t in (all_tiles() if a.all else a.tiles):
        r = build(t); print(r or f"{t}: no paint"); made[t] = r["quads"] + r["white"] if r else 0
    if made:                                                                   # a tile listed with 0 has no paint
        f = OUT / "index.json"; old = json.loads(f.read_text())["tiles"] if f.exists() else {}
        OUT.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({"tiles": dict(sorted((old | made).items()))}, indent=1) + "\n")
    if a.check:
        check()
