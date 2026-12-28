#!/usr/bin/env python3
"""Build an elevated road from its parameters: swept decks, parapets, medians, columns, ramps and lane paint. Reads no survey mesh.

usage: .venv-city/bin/python tools/city/highway/build_highway.py <site> [--out DIR] [--no-edits]
Writes <out>/<site>.glb (nodes Near and Far) and <site>_checks.json. Default out: captures/highway/<site>.
Surface names are those of scripts/city_ground.gd, so the game's own road and concrete materials apply.
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).parent)]
import build_road_paint as paint  # noqa: E402
from alignment import Axis, at, curve  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

STEP = {"Near": 4.0, "Far": 12.0}
WALL, WALL_TOP = 0.32, 0.24     # parapet thickness at the road and at the top, m; survey cuts give 0.3 to 0.35
LIFT = 0.02                     # lane paint above the road
FOOT = 0.4                      # columns and ramp walls go this far into the ground
RAIL = {"height": 0.35, "post": 3.1}   # steel rail on the parapet, checked on one photo; to be replaced by the HyD top rail drawings SSD143/144
HEADROOM = 5.1                  # m over a carriageway, TPDM volume 2 table 3.5.1.1
LOOK = {"cw_asphalt": ((0.069, 0.074, 0.08), 0.92, 0), "retaining_concrete": ((0.328, 0.319, 0.292), 0.9, 0), "WhitePaint": ((0.72, 0.72, 0.69), 0.75, 0),
        "rail_galvanised": ((0.266, 0.296, 0.305), 0.45, 0.6), "riser_shadow": ((0.25, 0.24, 0.22), 0.9, 0)}


class Mesh:
    def __init__(self):
        self.tri = {}

    def quad(self, name, a, b, c, d, out):
        """Two triangles whose front faces the direction `out`."""
        q = np.array([a, b, c, d], float)
        n = np.cross(q[2] - q[0], q[3] - q[1])
        if n @ out < 0:
            q = q[::-1]
        self.tri.setdefault(name, []).extend([q[[0, 1, 2]], q[[0, 2, 3]]])

    def fan(self, name, ring, out):
        ring = np.array(ring, float)
        for i in range(1, len(ring) - 1):
            t = ring[[0, i, i + 1]]
            self.tri.setdefault(name, []).append(t if np.cross(t[1] - t[0], t[2] - t[0]) @ out >= 0 else t[::-1])

    def count(self):
        return sum(len(v) for v in self.tri.values())


class Deck:
    """One deck: every value as a function of s."""

    def __init__(self, d, ground, axis):
        self.d, self.g, self.axis = d, ground, axis

    def road(self, s, t):
        d = self.d
        l, r = at(d["left"], s), at(d["right"], s)
        zl, zr = curve(d["z_left"], s), curve(d["z_right"], s)
        return zl + (np.asarray(t, float) - l) / (r - l) * (zr - zl)

    def under(self, s):
        """The underside's four corners as (t, height), left to right."""
        d = self.d
        l, r = float(at(d["left"], s)), float(at(d["right"], s))
        a, b = l + at(d["web_left"], s), r - at(d["web_right"], s)
        return [(l, self.road(s, l) - at(d["lip_left"], s)), (a, self.road(s, a) - at(d["depth_left"], s)),
                (b, self.road(s, b) - at(d["depth_right"], s)), (r, self.road(s, r) - at(d["lip_right"], s))]

    def soffit(self, s, t):
        c = np.array(self.under(s), float)
        return float(np.interp(t, c[:, 0], c[:, 1]))

    def floor(self, s, t):
        x, z = self.axis.point(s, t)
        g = self.g.height([x], [z])[0]
        return float(g) if np.isfinite(g) else 4.0

    def solid(self, s):
        return any(a <= s <= b for a, b in self.d["solid"])


def spans(lo, hi, breaks, step):
    s = np.unique(np.round(np.r_[np.arange(lo, hi, step), hi, [b for b in breaks if lo < b < hi]], 2))
    return s[np.r_[True, np.diff(s) > 0.05]]


def build(spec, level, ground):
    axis, fit, M = Axis(spec["site"]["axis"]), spec["fit"], Mesh()
    at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
    decks = {d["id"]: Deck(d, ground, axis) for d in fit["decks"]}
    for D in decks.values():
        d = D.d
        breaks = [k for key in ("left", "right") for k, _ in d[key]] if level == "Near" else []
        breaks += [k for ab in d["solid"] for k in ab] + [k for q in fit["carriageways"] for k in (q["from"], q["to"])]
        S = spans(d["from"], d["to"], breaks, STEP[level])
        hp = d["parapet"]
        for n, (s0, s1) in enumerate(zip(S, S[1:])):
            mid = (s0 + s1) / 2
            solid = D.solid(mid)
            up, f = np.array([0, 1.0, 0]), axis.frame(mid)
            right = np.array([f[2][0], 0, f[2][1]])

            def ring(s):
                c = D.under(s)
                if solid:                                     # a ramp: plain walls down into the ground
                    c = [(t, min(D.floor(s, t) - FOOT, D.road(s, t) - 0.3)) for t in (c[0][0], c[0][0], c[3][0], c[3][0])]
                l, r = c[0][0], c[3][0]
                zl, zr = D.road(s, l), D.road(s, r)
                return [(l + WALL, D.road(s, l + WALL)), (l + WALL_TOP, zl + hp[0]), (l, zl + hp[0])] + c + [(r, zr + hp[1]), (r - WALL_TOP, zr + hp[1]), (r - WALL, D.road(s, r - WALL))]
            A, B = ring(s0), ring(s1)
            faces = [right, up, -right, None, None, None, right, up, -right]
            for k in range(len(A) - 1):
                o = faces[k]
                if o is None:                                 # lower faces: outward is away from the middle of the box
                    t, y = (A[k][0] + A[k + 1][0]) / 2, (A[k][1] + A[k + 1][1]) / 2
                    m = (A[2][0] + A[7][0]) / 2
                    o = right * (t - m) * (0.2 if k != 4 else 0) - up * 0.5
                if abs(A[k][0] - A[k + 1][0]) + abs(A[k][1] - A[k + 1][1]) > 1e-3 or abs(B[k][0] - B[k + 1][0]) + abs(B[k][1] - B[k + 1][1]) > 1e-3:
                    M.quad("retaining_concrete", at3(s0, *A[k]), at3(s1, *B[k]), at3(s1, *B[k + 1]), at3(s0, *A[k + 1]), o)
            for s, R, sign, edge in ((s0, A, -1, n == 0 or solid != D.solid(s0 - 0.5)), (s1, B, 1, n == len(S) - 2 or solid != D.solid(s1 + 0.5))):
                if edge:                                      # close the end: parapets and box
                    out = sign * np.array([f[1][0], 0, f[1][1]])
                    M.fan("retaining_concrete", [at3(s, *R[k]) for k in (0, 1, 2, 3)], out)
                    M.fan("retaining_concrete", [at3(s, *R[k]) for k in (9, 8, 7, 6)], out)
                    M.fan("retaining_concrete", [at3(s, *R[k]) for k in (3, 4, 5, 6, 9, 0)], out)
            # the road: asphalt inside the mapped carriageways, concrete beside them, a raised median between two of them
            lo, hi = (lambda s: at(d["left"], s) + WALL), (lambda s: at(d["right"], s) - WALL)
            own = sorted((q for q in fit["carriageways"] if q["from"] <= mid <= q["to"] and lo(mid) - 1 < (at(q["left"], mid) + at(q["right"], mid)) / 2 < hi(mid) + 1), key=lambda q: at(q["left"], mid))
            edges = [lo] + [(lambda s, q=q, k=k: float(np.clip(at(q[k], s), lo(s), hi(s)))) for q in own for k in ("left", "right")] + [hi]
            if not own:
                edges = [lo, lo, hi, hi]
            for k in range(len(edges) - 1):
                a, b = edges[k], edges[k + 1]
                if b(s0) - a(s0) < 1e-3 and b(s1) - a(s1) < 1e-3:
                    continue
                name = "cw_asphalt" if k % 2 else "retaining_concrete"
                median = k % 2 == 0 and 0 < k < len(edges) - 2 and d.get("median") and b(mid) - a(mid) > 0.25
                h = d["median"] if median else 0.0
                P = [at3(s, e(s), D.road(s, e(s)) + h) for s, e in ((s0, a), (s1, a), (s1, b), (s0, b))]
                M.quad(name, *P, up)
                if median:
                    for (p, q), o, e in (((P[0], P[1]), -right, a), ((P[3], P[2]), right, b)):
                        M.quad(name, p, q, at3(s1, e(s1), D.road(s1, e(s1))), at3(s0, e(s0), D.road(s0, e(s0))), o)
                    for s, sign, (p, q) in ((s0, -1, (P[0], P[3])), (s1, 1, (P[1], P[2]))):
                        M.quad(name, p, q, at3(s, b(s), D.road(s, b(s))), at3(s, a(s), D.road(s, a(s))), sign * np.array([f[1][0], 0, f[1][1]])) if s in (S[0], S[-1]) or any(abs(s - q_[e_]) < 0.1 for q_ in fit["carriageways"] for e_ in ("from", "to")) else None
        if level == "Near":
            for end in ("from", "to"):                        # movement joint where decks take over from one another
                if d.get("joint_" + end):
                    s = d[end]; s2 = s + (0.18 if end == "from" else -0.18)
                    l, r = at(d["left"], s) + WALL, at(d["right"], s) - WALL
                    M.quad("riser_shadow", *(at3(q, t, D.road(q, t) + 0.012) for q, t in ((s, l), (s2, l), (s2, r), (s, r))), np.array([0, 1.0, 0]))
            for side in d.get("rail", []):
                rail(M, D, side, S, at3, axis)
    for c in fit["columns"]:
        column(M, c, decks[c["deck"]], ground)
    if level == "Near":
        lanes(M, decks, axis, fit)
    return M, decks, axis


def rail(M, D, side, S, at3, axis):
    """One steel rail on short posts along a parapet."""
    d, h = D.d, RAIL["height"]
    k = 0 if side == "left" else 1
    t = lambda s: at(d[side], s) + (WALL_TOP / 2 if k == 0 else -WALL_TOP / 2)
    base = lambda s: D.road(s, at(d[side], s)) + d["parapet"][k]
    up = np.array([0, 1.0, 0])
    for s0, s1 in zip(S, S[1:]):
        r = axis.frame((s0 + s1) / 2)[2]
        r = np.array([r[0], 0, r[1]])
        ring = lambda s: [at3(s, t(s) + a, base(s) + b) for a, b in ((-0.05, h - 0.08), (-0.05, h), (0.05, h), (0.05, h - 0.08))]
        A, B = ring(s0), ring(s1)
        for i, o in enumerate((-r, up, r, -up)):
            M.quad("rail_galvanised", A[i], B[i], B[(i + 1) % 4], A[(i + 1) % 4], o)
    for s in np.arange(d["from"] + 0.5, d["to"] - 0.3, RAIL["post"]):
        box(M, "rail_galvanised", at3(s, t(s), base(s) - 0.02), axis.frame(s)[2], 0.05, 0.03, h - 0.06)


def box(M, name, p, across, half_w, half_d, h):
    p, a = np.array(p, float), np.array([across[0], 0, across[1]])
    b, up = np.array([-a[2], 0, a[0]]), np.array([0, h, 0])
    for u, v, wu, wv in ((a, b, half_w, half_d), (-a, b, half_w, half_d), (b, a, half_d, half_w), (-b, a, half_d, half_w)):
        q = [p + u * wu + v * wv, p + u * wu - v * wv]
        M.quad(name, q[0], q[1], q[1] + up, q[0] + up, u)


def column(M, c, D, ground):
    """A column drawn from the front (across the road) and given its depth. The head, if any, opens in a quarter ellipse and ends in the soffit."""
    w, depth = c["stem"]
    r = np.array([math.cos(math.radians(c["turn"])), math.sin(math.radians(c["turn"]))])
    o, _, right = D.axis.frame(c["s"])
    mid = D.axis.point(c["s"], c["t"])
    top = lambda u: D.soffit(c["s"], c["t"] + u * (r @ right)) + 0.05
    foot = float(np.nanmin(ground.height(*(mid + r * np.array([[-w / 2], [w / 2]])).T))) - FOOT
    side = [(w / 2, foot)]
    if c["head"]:
        H, (y0, y1) = c["head"] / 2, c["flare"]
        lowest = min(top(-H), top(H)) - 0.3
        if y1 > lowest:                                       # the head must open below the deck
            y0, y1 = y0 - (y1 - lowest), lowest
        side += [(w / 2 + (H - w / 2) * (1 - math.sqrt(1 - u * u)), y0 + (y1 - y0) * u) for u in (0, 0.35, 0.6, 0.78, 0.9, 0.97, 1)]
    e = side[-1][0]
    front = [(u, y) for u, y in side] + [(e, top(e)), (-e, top(-e))] + [(-u, y) for u, y in reversed(side)]
    fwd = np.array([-r[1], 0, r[0]])
    at = lambda u, y, k: np.array([mid[0] + r[0] * u, y, mid[1] + r[1] * u]) + fwd * depth / 2 * k
    n = len(side)
    for k in (-1, 1):
        for i in range(n):                                    # front and back in level bands, so the flare stays convex per band
            a, b = front[i], front[i + 1]
            a2, b2 = front[-1 - i], front[-2 - i]
            M.quad("retaining_concrete", at(*a, k), at(*b, k), at(*b2, k), at(*a2, k), fwd * k)
    for i in range(n):
        for sgn, (a, b) in ((1, (front[i], front[i + 1])), (-1, (front[-1 - i], front[-2 - i]))):
            nrm = np.array([r[0] * (b[1] - a[1]), 0, r[1] * (b[1] - a[1])]) * sgn + np.array([0, -abs(b[0] - a[0]), 0])
            M.quad("retaining_concrete", at(*a, -1), at(*b, -1), at(*b, 1), at(*a, 1), nrm)


def lanes(M, decks, axis, fit):
    """White paint of the Transport Department's drawings with a level tag (A01 = first level above ground)."""
    rows = [r for g in ("line", "line_pattern") for r in paint.data()[g] if r["level"] == "A01" and r["code"] in paint.LINES]
    arrows = [r for r in paint.data()["symbol_point"] if r["level"] == "A01" and r["code"] in paint.ARROWS]
    pts = np.array([axis.frame(s)[0] for s in np.arange(0, axis.length, 10)])
    near = lambda p: (((pts - np.asarray(p)) ** 2).sum(1).min() < 45 ** 2)
    quads = []
    for r in rows:
        for g in paint.parts([r]):
            if near(g.interpolate(0.5, normalized=True).coords[0]) or near(g.coords[0]) or near(g.coords[-1]):
                for off, mark, gap, width in paint.LINES[r["code"]]:
                    for piece in (paint.dashes(g, mark, gap, width, off) if gap else [None]):
                        quads += paint.stripes(g, (off,), width, step=4.0) if piece is None else (piece if isinstance(piece, list) else [piece])
    for r in arrows:
        p = r["lines"][0][0]
        if near(p):
            quads += [q for part in paint.ARROWS[r["code"]] for q in paint.fill(Polygon(paint.place(np.array(part), p, r["angle"])).buffer(0), cell=9)]
    if not quads:
        return
    n = 0
    for q in quads:
        q = np.asarray(q, float)
        st = axis.locate(q)
        s, t = st.mean(0)
        D = next((D for D in decks.values() if D.d["from"] <= s <= D.d["to"] and at(D.d["left"], s) + 0.2 < t < at(D.d["right"], s) - 0.2), None)
        if D is None or not 0.5 < s < axis.length - 0.5:
            continue
        P = [(x, float(D.road(a, b)) + LIFT, z) for (x, z), (a, b) in zip(q, st)]
        M.fan("WhitePaint", P, np.array([0, 1.0, 0])); n += 1


def checks(spec, decks, axis, ground):
    """What could look broken or be wrong, measured on the parameters themselves."""
    out = {"columns_on_carriageway": [], "least_headroom": None, "decks_overlap_m": 0.0, "column_head_outside_deck": []}
    for c in spec["fit"]["columns"]:
        x, z = axis.point(c["s"], c["t"])
        if int(ground.cls([x], [z])[0]) == 1:
            out["columns_on_carriageway"].append([c["s"], c["t"]])
        D, h = decks[c["deck"]], (c["head"] or c["stem"][0]) / 2
        if c["t"] - h < at(D.d["left"], c["s"]) or c["t"] + h > at(D.d["right"], c["s"]):
            out["column_head_outside_deck"].append([c["s"], c["t"]])
    low = (99, None)
    for D in decks.values():
        for s in np.arange(D.d["from"], D.d["to"], 2):
            if D.solid(s):
                continue
            for t in np.arange(at(D.d["left"], s) + 0.3, at(D.d["right"], s), 1.0):
                x, z = axis.point(s, t)
                if int(ground.cls([x], [z])[0]) == 1:
                    low = min(low, (round(D.soffit(s, t) - float(ground.height([x], [z])[0]), 2), [round(float(x), 1), round(float(z), 1), D.d["id"]]))
    out["least_headroom"] = {"m": low[0], "at": low[1], "needed": HEADROOM}
    L = list(decks.values())
    for i, a in enumerate(L):
        for b in L[i + 1:]:
            for s in np.arange(max(a.d["from"], b.d["from"]), min(a.d["to"], b.d["to"]), 1):
                out["decks_overlap_m"] = max(out["decks_overlap_m"], round(float(min(at(a.d["right"], s), at(b.d["right"], s)) - max(at(a.d["left"], s), at(b.d["left"], s))), 2))
    return out


def write(path, levels):
    blobs, views, acc, meshes, off = [], [], [], [], 0
    names = sorted({n for M in levels.values() for n in M.tri})
    for level, M in levels.items():
        prims = []
        for name, tri in sorted(M.tri.items()):
            p = np.array(tri, np.float64)
            n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
            size = np.linalg.norm(n, axis=1)
            p, n = p[size > 1e-7], (n / np.maximum(size, 1e-12)[:, None])[size > 1e-7]
            pos, nrm = p.reshape(-1, 3).astype(np.float32), np.repeat(n, 3, 0).astype(np.float32)
            for a in (pos, nrm):
                b = a.tobytes()
                views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)}); blobs.append(b); off += len(b)
                acc.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(a), "type": "VEC3", "min": a.min(0).tolist(), "max": a.max(0).tolist()})
            prims.append({"attributes": {"POSITION": len(acc) - 2, "NORMAL": len(acc) - 1}, "material": names.index(name)})
        meshes.append({"name": level, "primitives": prims})
    doc = {"asset": {"version": "2.0", "generator": "tools/city/highway/build_highway.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(meshes)))}],
           "nodes": [{"name": k, "mesh": i} for i, k in enumerate(levels)], "meshes": meshes, "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": off}],
           "materials": [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [*LOOK[n][0], 1], "roughnessFactor": LOOK[n][1], "metallicFactor": LOOK[n][2]}} for n in names]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + off) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", off, 0x004E4942) + b"".join(blobs))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("site"); ap.add_argument("--out"); ap.add_argument("--no-edits", action="store_true")
    a = ap.parse_args()
    spec = json.loads((ROOT / "tools/source/city/highways" / (a.site + ".json")).read_text())
    if not a.no_edits:
        for e in spec["edits"]:
            for d in spec["fit"]["decks"]:
                if d["id"] in e["decks"]:
                    d.update(e["set"])
    ground, out = GroundFacts(), Path(a.out) if a.out else ROOT / "captures/highway" / a.site
    levels = {}
    for level in STEP:
        levels[level], decks, axis = build(spec, level, ground)
    write(out / (a.site + ".glb"), levels)
    res = checks(spec, decks, axis, ground)
    res["triangles"] = {k: M.count() for k, M in levels.items()} | {"Near by surface": {k: len(v) for k, v in levels["Near"].tri.items()}}
    (out / (a.site + "_checks.json")).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
