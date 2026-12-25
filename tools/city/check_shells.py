#!/usr/bin/env python3
"""Check the stage 2 shells of one block against the survey and the stage 1 ground (docs/CITY_BLOCK_GUIDELINE.md, section 4).

usage: .venv-city/bin/python tools/city/check_shells.py <block> [--dir DIR]     exit code 1 if any check fails
--dir checks a trial build made with build_shells.py --out DIR; --debug prints where each fault is.
One line per check, with the numbers. Nothing here is loosened to pass: a failure caused by the survey or
the ground data is reported as it is. Reads the files build_shells.py wrote; needs numpy, scipy, shapely.
"""
from __future__ import annotations

import functools
import json
import math
import struct
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import MultiLineString, shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shells as B  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

ROOT = B.ROOT
HEADROOM = 5.1
DEBUG = "--debug" in sys.argv
_loaded, _load = {}, B.load


def _load_once(row, raw=False, lettered=False):
    """Each building is read and reworked once per run, not once per question; read-only, so no check can change it for the next."""
    key = row["id"], raw, lettered
    if key not in _loaded:
        T, base = _load(row, raw, lettered)
        T.setflags(write=False)
        _loaded[key] = T, base
    return _loaded[key]


B.load = _load_once
WALLS = ("ShellWall", "ShellGround", "ShellGlass")
# Let in 4 to 11 % over the triangle budget by the owner, 2026-12-24. The budget stays as it is for every other block.
OVER_BUDGET = {"block_11_6": 2166, "block_13_7": 6761, "block_9_4": 9243}
STREET_CLS = (1, 2, 6, 7)
OPEN_CLS = (0, 1, 2, 6, 7, 8)


def read_glb(path):
    """{material name: (positions, normals, triangle indices)} of the GLB build_shells.py writes."""
    b = path.read_bytes()
    jl = struct.unpack("<I", b[12:16])[0]
    js, blob = json.loads(b[20:20 + jl]), b[28 + jl:]

    def acc(i):
        a, v = js["accessors"][i], js["bufferViews"][js["accessors"][i]["bufferView"]]
        n = {"VEC3": 3, "VEC2": 2, "VEC4": 4, "SCALAR": 1}[a["type"]]
        return np.frombuffer(blob, {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]], a["count"] * n, v["byteOffset"]).reshape(-1, n)

    return {js["materials"][p["material"]]["name"]: (acc(p["attributes"]["POSITION"]).astype(float), acc(p["attributes"]["NORMAL"]).astype(float),
                                                    acc(p["indices"]).reshape(-1, 3)) for p in js["meshes"][0]["primitives"]}


def cross(a, b):
    """np.cross for vectors in the last axis: the same products in the same order, without its overhead on small arrays."""
    a0, a1, a2, b0, b1, b2 = a[..., 0], a[..., 1], a[..., 2], b[..., 0], b[..., 1], b[..., 2]
    return np.stack([a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0], -1)


@functools.lru_cache(4096)
def tiling(k):
    """The centres of the k x k small triangles of a triangle, as shares of its two sides."""
    i, j = np.meshgrid(np.arange(k), np.arange(k))
    up = i + j <= k - 1
    dn = i + j <= k - 2
    return np.r_[np.c_[(i[up] + 1 / 3) / k, (j[up] + 1 / 3) / k], np.c_[(i[dn] + 2 / 3) / k, (j[dn] + 2 / 3) / k]]


def surface_samples(T, step):
    """Centres of small triangles that tile each triangle: about one point per step x step metres."""
    out = []
    u, v = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    n = cross(u, v)
    many = np.maximum(1, np.ceil(np.sqrt(np.sqrt(n[:, 0] ** 2 + n[:, 1] ** 2 + n[:, 2] ** 2) / 2 / (step * step / 2)))).astype(int)
    for a, e, f, k in zip(T[:, 0], u, v, many.tolist()):
        w = tiling(k)
        out.append(a + w[:, :1] * e + w[:, 1:] * f)
    return np.vstack(out)


def edge_samples(T, step=0.2):
    out = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        L = np.linalg.norm(T[:, b] - T[:, a], axis=1)
        for t, l in zip(T, L):
            n = max(1, int(l / step))
            out.append(t[a] + np.outer(np.linspace(0, 1, n + 1), t[b] - t[a]))
    return np.vstack(out)


def height_grid(T, x0, z0, res, shape_):
    """Highest up-facing surface per cell centre."""
    H = np.full(shape_, -np.inf)
    for t in T:
        a, b, c = t[:, [0, 2]]
        det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        n = np.cross(t[1] - t[0], t[2] - t[0])
        if n[1] < 0.5 * np.linalg.norm(n) or abs(det) < 1e-12:   # roofs and flat tops only (walls are checked by sections); a triangle with no plan area covers no cell
            continue
        i0, i1 = int(np.floor((t[:, 0].min() - x0) / res)), int(np.ceil((t[:, 0].max() - x0) / res))
        j0, j1 = int(np.floor((t[:, 2].min() - z0) / res)), int(np.ceil((t[:, 2].max() - z0) / res))
        X, Z = np.meshgrid(x0 + (np.arange(i0, i1 + 1) + 0.5) * res, z0 + (np.arange(j0, j1 + 1) + 0.5) * res)
        w1 = ((X - a[0]) * (c[1] - a[1]) - (Z - a[1]) * (c[0] - a[0])) / det
        w2 = ((b[0] - a[0]) * (Z - a[1]) - (b[1] - a[1]) * (X - a[0])) / det
        inside = (w1 >= -1e-9) & (w2 >= -1e-9) & (w1 + w2 <= 1 + 1e-9)
        y = (1 - w1 - w2) * t[0, 1] + w1 * t[1, 1] + w2 * t[2, 1]
        sl = (slice(j0, j1 + 1), slice(i0, i1 + 1))
        H[sl] = np.where(inside, np.maximum(H[sl], y), H[sl])
    return H


def sections(T, y):
    """Line segments where the plane at height y cuts the triangles."""
    d = T[:, :, 1] - y
    sel = (d.min(1) < 0) & (d.max(1) >= 0)
    segs = []
    for t, s in zip(T[sel], d[sel]):
        p = [t[i] + (t[j] - t[i]) * s[i] / (s[i] - s[j]) for i, j in ((0, 1), (1, 2), (2, 0)) if (s[i] < 0) != (s[j] < 0)]
        if len(p) == 2 and np.linalg.norm(p[0] - p[1]) > 1e-4:
            segs.append(shapely.linestrings([p[0][[0, 2]], p[1][[0, 2]]]))
    return segs


def directed(a_segs, b_segs, step=0.1):
    """Largest distance from points on the segments a to the segments b."""
    if not a_segs or not b_segs:
        return float("inf") if a_segs else 0.0
    pts = []
    for s in a_segs:
        c = np.array(s.coords)
        n = max(1, int(np.linalg.norm(c[1] - c[0]) / step))
        pts.append(c[0] + np.outer(np.linspace(0, 1, n + 1), c[1] - c[0]))
    pts = shapely.points(np.vstack(pts))
    return float(STRtree(b_segs).query_nearest(pts, return_distance=True, all_matches=False)[1].max())


def far_points(a_segs, b_segs, step=0.25):
    """(point, distance) for the points on segments a that lie more than 0.05 m from the segments b."""
    if not a_segs:
        return []
    pts = []
    for s in a_segs:
        c = np.array(s.coords)
        n = max(1, int(np.linalg.norm(c[1] - c[0]) / step))
        pts.append(c[0] + np.outer(np.linspace(0, 1, n + 1), c[1] - c[0]))
    P = np.vstack(pts)
    if not b_segs:
        return [(p, float("inf")) for p in P]
    d = STRtree(b_segs).query_nearest(shapely.points(P), return_distance=True, all_matches=False)[1]
    return [(P[k], float(d[k])) for k in np.where(d > 0.05)[0]]


def surface_distance(p, T):
    """Exact distance from point p to the nearest of the triangles T (no sampling)."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    n = cross(b - a, c - a)
    L = np.linalg.norm(n, axis=1)
    n = n / np.maximum(L, 1e-12)[:, None]
    h = ((p - a) * n).sum(1)
    q = p - h[:, None] * n
    inside, edge = L > 1e-12, np.full(len(T), np.inf)
    for u, v in ((a, b), (b, c), (c, a)):
        inside &= (cross(v - u, q - u) * n).sum(1) >= 0
        d = v - u
        t = np.clip(((p - u) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        edge = np.minimum(edge, np.linalg.norm(u + t[:, None] * d - p, axis=1))
    return float(np.where(inside, np.abs(h), edge).min()) if len(T) else float("inf")


class Report:
    """FAIL = our fault (exit 1). FINDING = proven against the raw survey or the ground data, listed, exit 0."""

    def __init__(self):
        self.failed = self.findings = 0

    def line(self, ok, name, text):
        self.failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {text}")

    def finding(self, name, text, items=()):
        self.findings += 1
        print(f"FINDING  {name}: {text}")
        for i in items:
            print(f"      {i}")


def main(block, out=None):
    glb_dir, front = (out, out) if out else (B.OUT, B.FRONT)
    rep = Report()
    man = B.placements.manifest(block)
    moved = [r for r in man["buildings"] if any(r["moved"])]
    if moved:
        rep.finding("buildings moved from their surveyed position (tools/source/city/placements.json)", f"{len(moved)} moved; everything below is measured against the moved survey",
                    [f"{r['id']}: {r['moved'][0]:+.2f} m east, {-r['moved'][1]:+.2f} m north" for r in moved])
    facts = {f["id"]: f for f in json.loads((front / f"{block}_shells.json").read_text())["buildings"]}
    socks = json.loads((front / f"{block}_sockets.json").read_text())["sockets"]
    glb_path = glb_dir / f"{block}.glb"
    centre = np.array(man["center"], float)
    glb = read_glb(glb_path)
    G = {k: (v[0] + centre)[v[2]] for k, v in glb.items()}          # world triangles per material
    allT = np.vstack([v for k, v in G.items() if k != "TodoMark"])      # the "TODO: ..." panels lie on the walls and are no part of the shape
    gf, nb = GroundFacts(), B.Neighbours(block)
    fps = {r["id"]: shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]}
    front = {r["id"]: B.ground_floors.data()["buildings"].get(r["id"], {}).get("move", []) for r in man["buildings"]}
    front = {i: m for i, m in front.items() if m}
    if front:
        rep.finding("front walls moved back to the pavement edge, all floors (tools/source/city/setbacks.json)", f"{len(front)} buildings; everything below is measured against the survey with these moves",
                    [f"{i}: {', '.join(m['side'] + ' ' + format(max(k[2] for k in m['knots']), '.2f') + ' m' for m in ms)}" for i, ms in front.items()])
        P = surface_samples(np.vstack([G[k] for k in WALLS if k in G]), 0.25)
        y = P[:, 1] - np.asarray(gf.height(P[:, 0], P[:, 2]), float)
        P = P[(y > 0.3) & (y < 2.5)][:, [0, 2]]
        deep, built_out = {}, {}
        for i, ms in front.items():
            own = P[shapely.contains_xy(fps[i].buffer(0.05).difference(shapely.union_all([f.buffer(0.05) for j, f in fps.items() if j != i and f.distance(fps[i]) < 1 and f.intersection(fps[i]).area < 0.5 * fps[i].area])), P)]      # a tower on this podium is no neighbour
            street = B.ground_floors._street(fps[i].buffer(1), (1, 2, 6)).buffer(-B.ground_floors.TOLERANCE)
            for m in ms:                                     # only the front itself, clear of its ends: 1.5 m, less on a short front
                q = (own - np.array(m["o"])) @ np.linalg.inv(np.c_[m["t"], m["g"]]).T
                k = np.array(m["knots"])
                k = k[k[:, 2] > 0.02]
                end = min(1.5, (k[-1, 0] - k[0, 0]) / 4)
                on = (q[:, 0] > k[0, 0] + end) & (q[:, 0] < k[-1, 0] - end) & (np.abs(e := q[:, 1] - np.interp(q[:, 0], k[:, 0], k[:, 1] + k[:, 2])) < 0.3)
                box = (q[:, 0] > k[0, 0]) & (q[:, 0] < k[-1, 0]) & (e < -0.3) & (e > -2)
                box[box] = shapely.contains_xy(street, own[box])
                built_out.update({f"{i} {m['side']}": f"about {np.ptp(q[box, 0]):.1f} m long, {-e[box].min():.1f} m deep"} if box.sum() > 20 else {})
                if not on.any():                             # the wall at street level stands further back than the front line: judge every wall near the front
                    on = (q[:, 0] > k[0, 0] + end) & (q[:, 0] < k[-1, 0] - end) & (np.abs(e) < 2) if len(k) > 1 else np.abs(q[:, 1]) < 2
                n = int(shapely.contains_xy(street, own[on]).sum())
                deep.update({f"{i} {m['side']}": f"{n} of {int(on.sum())}"} if n > 0.05 * on.sum() or not on.any() else {})
        if built_out:
            rep.finding("built out onto the pavement in front of a moved front, kept as surveyed", f"{len(built_out)} fronts", [f"{k}: {v}" for k, v in built_out.items()])
        rep.line(not deep, "moved fronts stand clear of the pavement", f"wall points more than {B.ground_floors.TOLERANCE} m inside the mapped street, by front: {deep or 'none'}")
    back = [r for r in man["buildings"] if B.ground_floors.ceilings(r["id"])]
    if back:
        rep.finding("ground floors set back under the upper floors (tools/source/city/setbacks.json)", f"{len(back)} buildings; everything below is measured against the survey with these cuts",
                    [f"{r['id']}: {sum(p.area for p, _ in B.ground_floors.ceilings(r['id'])):.0f} m2 opened" for r in back])
        W = np.vstack([G[k] for k in WALLS if k in G])
        P = surface_samples(W, 0.25)
        h, left, above = np.asarray(gf.height(P[:, 0], P[:, 2]), float), {}, {}
        for r in back:
            n = 0
            for plan, y in B.ground_floors.ceilings(r["id"]):       # 0.1 m from the edges: the side walls run 0.04 m past the new wall
                # A neighbour's own wall on the party line belongs to the neighbour.
                n += int((shapely.contains_xy(plan.buffer(-0.1).difference(shapely.union_all([f.buffer(0.05) for i, f in fps.items() if i != r["id"] and f.distance(plan) < 1])), P[:, 0], P[:, 2]) & (P[:, 1] > h + 0.3) & (P[:, 1] < y - 0.1)).sum())
            y = max(y for _, y in B.ground_floors.ceilings(r["id"])) + 0.5
            a, b = (B.slice_at(B.load(r, raw)[0], y).area for raw in ("moved", False))
            left.update({r["id"]: n} if n else {})
            above.update({r["id"]: round(b - a, 2)} if abs(a - b) > 0.5 else {})
        rep.line(not left, "opened strips are clear of the building's walls up to the ceiling", f"wall points left inside, by building: {left or 'none'}")
        rep.line(not above, "upper floors as surveyed", f"section 0.5 m above the ceiling differs by more than 0.5 m2: {above or 'none'}")
    def other(bid, x, z, y):
        """Another surveyed building stands here at height y (a party wall, not a street)."""
        return nb.cover(bid, x, z, y)

    outlines = {}

    def outline(r, y):
        """Points every 0.5 m round the building's section at height y, with outward normals (x, z). Read-only: several checks ask for the same."""
        if (r["id"], y) not in outlines:
            outlines[r["id"], y] = new_outline(r, y)
            for a in outlines[r["id"], y]:
                a.setflags(write=False)
        return outlines[r["id"], y]

    def new_outline(r, y):
        T = B.load(r)[0]
        P, N = [], []
        for part in B.polys(B.slice_at(T, y)):
            ring = part.exterior
            for t in np.arange(0, ring.length, 0.5):
                q0, q1 = ring.interpolate(t - 0.1), ring.interpolate(t + 0.1)
                tg = np.array([q1.x - q0.x, q1.y - q0.y])
                tg /= max(np.linalg.norm(tg), 1e-9)
                P.append(ring.interpolate(t).coords[0])
                N.append(np.array([tg[1], -tg[0]]) * (1 if ring.is_ccw else -1))
        return np.array(P).reshape(-1, 2), np.array(N).reshape(-1, 2)

    def fronts_only(r, y, P, N, lower):
        """The outline points that are a wall (not a cut through a canopy's or roof's sloping face) and do not look over the
        building's own lower storeys (the inner face of a roof parapet). Neither can hold a shop front."""
        T = B.load(r)[0]
        nn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        segs = sections(T[np.abs(nn[:, 1]) < 0.12 * np.linalg.norm(nn, axis=1)], y)      # a face that leans more is no wall to the builder either: a flared pillar
        if not segs or not len(P):
            return P[:0], N[:0]
        keep = STRtree(segs).query_nearest(shapely.points(P), return_distance=True, all_matches=False)[1] < 0.06
        front = shapely.points(P + 0.3 * N)
        for s in lower:
            keep &= ~shapely.contains(s, front)
        return P[keep], N[keep]

    def street_outline(r, up, gm=None, fronts=False):
        """The section a little above the pavement; higher if the survey mesh is open there (arcades, broken meshes)."""
        cand, lower = [], []
        for extra in (0, 0.5, 1, 2, 3, 4, 5, 7, 9):
            y = (facts[r["id"]]["ground_max"] if gm is None else gm) + up + extra
            P, N = outline(r, y)
            if fronts:
                P, N = fronts_only(r, y, P, N, lower)
                lower.append(B.slice_at(B.load(r)[0], y))
            if len(P):
                cand.append((extra, P, N))
        if cand:    # the first section that is not a fragment of a broken mesh (at least 70 % of the longest one)
            most = max(len(c[1]) for c in cand)
            extra, P, N = next(c for c in cand if len(c[1]) >= 0.7 * most)
            if extra > 3:                  # the survey is open up to here: a section this high says nothing about the street storey
                unseen.add(r["id"])
            return P, N
        P, N = outline(r, (facts[r["id"]]["ground_max"] if gm is None else gm) + up)
        unseen.add(r["id"])
        return P, N

    S_T = np.vstack([B.load(r)[0] for r in man["buildings"]])
    survey_walls = []
    for r in man["buildings"]:
        Tw = B.load(r)[0]
        nn = np.cross(Tw[:, 1] - Tw[:, 0], Tw[:, 2] - Tw[:, 0])
        Tw = Tw[np.abs(nn[:, 1]) < 0.5 * np.linalg.norm(nn, axis=1)]
        survey_walls += list(Tw)
    wall_hulls = STRtree([shapely.convex_hull(shapely.multipoints(t[:, [0, 2]])) for t in survey_walls])

    def survey_spans(p, r=0.25):
        """Height intervals of the raw survey walls within r of plan point p. Each triangle is sliced at p along its own
        plan line, so a wall whose bottom edge slopes is not counted below its edge."""
        q, out = np.array(p), []
        for k in wall_hulls.query(shapely.Point(*p).buffer(r)):
            t = survey_walls[k]
            xz = t[:, [0, 2]]
            i, j = max(((i, j) for i in range(3) for j in range(i)), key=lambda ij: np.linalg.norm(xz[ij[0]] - xz[ij[1]]))
            ax = xz[i] - xz[j]
            if np.linalg.norm(ax) < 1e-6 or shapely.distance(wall_hulls.geometries[k], shapely.Point(*p)) > r:
                continue
            ax /= np.linalg.norm(ax)
            S = (xz - xz[0]) @ ax
            s0 = float(np.clip((q - xz[0]) @ ax, S.min(), S.max()))
            ys = [t[a, 1] + (t[b_, 1] - t[a, 1]) * (s0 - S[a]) / (S[b_] - S[a]) for a, b_ in ((0, 1), (1, 2), (2, 0))
                  if abs(S[b_] - S[a]) > 1e-9 and min(S[a], S[b_]) - 1e-9 <= s0 <= max(S[a], S[b_]) + 1e-9]
            if ys:
                out.append((min(ys), max(ys)))
        return out

    def survey_below(p, y0, y1):
        """A raw survey wall within 0.25 m of p spans some height in [y0, y1]: then the shell lost it and we fail."""
        return any(lo < y1 and hi > y0 for lo, hi in survey_spans(p, 0.15))   # clearly there: the shell's own wall samples are 0.2 m apart

    unseen = set()                             # no wall found near the pavement: listed, not passed over silently
    # 1. Seated on the ground: walls reach below the pavement, no gap; towers sit on their podium's roof.
    # Steep survey surfaces that are not flat walls (a sloping shed, a ramp) stay in ShellRoof as surveyed: they seat the building too.
    wall_T = allT[np.cross(allT[:, 1] - allT[:, 0], allT[:, 2] - allT[:, 0])[:, 1] < 0.5 * np.linalg.norm(np.cross(allT[:, 1] - allT[:, 0], allT[:, 2] - allT[:, 0]), axis=1)]
    def low_samples(Tw):
        """Points on the edges (0.2 m) and on the faces of sloped triangles (3-6 cm), so the lowest height near a plan point is
        measured the same way on the shell and on the survey."""
        pts = edge_samples(Tw)
        nn = np.cross(Tw[:, 1] - Tw[:, 0], Tw[:, 2] - Tw[:, 0])
        tilt = Tw[np.abs(nn[:, 1]) > 0.12 * np.linalg.norm(nn, axis=1)]      # a sloped face has its surface inside, not only on its edges
        if not len(tilt):
            return pts
        extra = [edge_samples(tilt, 0.03)]
        for t in tilt:
            k = max(2, int(np.ceil(np.linalg.norm(t[1] - t[0]) / 0.06)), int(np.ceil(np.linalg.norm(t[2] - t[0]) / 0.06)))
            i, j = np.meshgrid(np.arange(1, k), np.arange(1, k), indexing="ij")
            i, j = i[i + j < k], j[i + j < k]
            extra.append(t[0] + (t[1] - t[0]) * i[:, None] / k + (t[2] - t[0]) * j[:, None] / k)
        return np.vstack([pts] + extra)

    wall_pts = low_samples(wall_T)
    cloud = cKDTree(wall_pts[:, [0, 2]])
    sv_pts = low_samples(np.array(survey_walls))
    sv_cloud = cKDTree(sv_pts[:, [0, 2]])
    worst, bad, total, hung, hung_at = -9, 0, 0, -9, ""
    open_under, hang_pts, slope, gap_ids = {}, 0, {}, set()
    podium_fail, podium_lines, podium_findings = False, [], []
    survey_roofs, survey_roof_bid = [], []             # upward survey triangles of this block and its neighbours (a podium may stand in the next block)
    _, bi, bj = block.split("_")
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            f_ = B.BLOCKS / f"block_{int(bi) + di}_{int(bj) + dj}.json"
            if f_.exists():
                for r_ in B.placements.manifest(f_.stem)["buildings"]:
                    T_ = B.load(r_)[0]
                    n_ = np.cross(T_[:, 1] - T_[:, 0], T_[:, 2] - T_[:, 0])
                    T_ = T_[n_[:, 1] > 0.5 * np.linalg.norm(n_, axis=1)]
                    survey_roofs += list(T_)
                    survey_roof_bid += [r_["id"]] * len(T_)
    survey_roof_tree = STRtree([shapely.polygons(t[:, [0, 2]]) for t in survey_roofs])

    def survey_roof_y(k, x, z):
        t = survey_roofs[k]
        n = np.cross(t[1] - t[0], t[2] - t[0])
        return t[0, 1] - (n[0] * (x - t[0, 0]) + n[2] * (z - t[0, 2])) / n[1] if n[1] > 1e-6 else None
    roof_T = G["ShellRoof"]
    roof_tree = STRtree([shapely.polygons(t[:, [0, 2]]) for t in roof_T])
    for r in man["buildings"]:
        f, fp = facts[r["id"]], fps[r["id"]]
        if f["on_podium"]:
            xs, zs = np.meshgrid(np.arange(fp.bounds[0], fp.bounds[2], 1.0), np.arange(fp.bounds[1], fp.bounds[3], 1.0))
            ins = fp.buffer(-0.5)
            pts = [(x, z) for x, z in zip(xs.ravel(), zs.ravel()) if ins.contains(shapely.Point(x, z))]
            d = []
            for x, z in pts:
                best = None
                for k in roof_tree.query(shapely.Point(x, z), predicate="intersects"):
                    t, n = roof_T[k], np.cross(roof_T[k][1] - roof_T[k][0], roof_T[k][2] - roof_T[k][0])
                    if n[1] < 1e-6:
                        continue
                    y = t[0, 1] - (n[0] * (x - t[0, 0]) + n[2] * (z - t[0, 2])) / n[1]
                    if y <= f["base"] + 0.5 and (best is None or y > best):
                        best = y
                if best is not None:
                    d.append(abs(f["base"] - best))
            med = float(np.median(d)) if d else float("nan")
            if not (med <= 0.3):
                # Not seated on our roofs: is there a roof below in the raw survey (this block and its neighbours)? Then we lost it (fail);
                # if not, the survey's tower stands on nothing it contains: a finding about the survey.
                ds, ds_own = [], []
                mine = {q["id"] for q in man["buildings"]}
                for x, z in pts:
                    ys = [(y, survey_roof_bid[k] in mine) for k in survey_roof_tree.query(shapely.Point(x, z), predicate="intersects")
                          for y in [survey_roof_y(k, x, z)] if y is not None and y <= f["base"] + 0.5 and survey_roof_bid[k] != r["id"]]
                    if ys:
                        best = max(ys)
                        ds.append(abs(f["base"] - best[0]))
                        ds_own.append(best[1])
                meds = float(np.median(ds)) if ds else float("nan")
                if meds <= 0.3 and not all(ds_own):
                    # The roof below is in a neighbouring block (its shell is built there): nothing of ours is missing.
                    podium_lines.append(f"{r['id'][1:11]} base {f['base']:.2f}: the roof below belongs to a neighbouring block (survey median {meds:.3f} m over {len(ds)} points)")
                elif meds <= 0.3:
                    podium_lines.append(f"{r['id'][1:11]} base {f['base']:.2f} vs roof below: median {med:.3f} m over {len(d)} points; the survey has a roof there (median {meds:.3f} m over {len(ds)} points): ours is lost")
                    podium_fail = True
                else:
                    podium_findings.append(f"{r['id']} base {f['base']:.2f}: no surveyed roof within 0.3 m below it in this block or its neighbours (median {meds:.3f} m over {len(ds)} points); shell roofs: median {med:.3f} m over {len(d)} points")
                continue
            podium_lines.append(f"{r['id'][1:11]} base {f['base']:.2f} vs roof below: median {med:.3f} m over {len(d)} points")
            continue
        P, out = street_outline(r, 0.513)
        Q = P + 0.5 * out
        g = np.asarray(gf.height(Q[:, 0], Q[:, 1]), float)
        ok = np.isin(gf.cls(Q[:, 0], Q[:, 1]), OPEN_CLS) & ~np.isnan(g) & np.array([not other(r["id"], *q, f["ground_max"] + 2) for q in Q], bool) \
            & ~np.array([fp.contains(shapely.Point(*q)) for q in Q], bool)
        low = np.array([wall_pts[cloud.query_ball_point(p, 0.25), 1].min() if cloud.query_ball_point(p, 0.25) else np.inf for p in P], float)
        # A wall may lean: over a tall drop its foot lies beside P, not under it. Follow the lean of the wall that was found down to the
        # ground and measure there again.
        for k in np.where(ok & np.isfinite(low) & (low > g - 0.05))[0]:
            near = wall_T[(np.abs(wall_T[:, :, 0].mean(1) - P[k][0]) < 40) & (np.abs(wall_T[:, :, 2].mean(1) - P[k][1]) < 40)
                          & (wall_T[:, :, 1].min(1) <= low[k] + 0.2) & (wall_T[:, :, 1].max(1) >= low[k] + 0.2)]
            for t in near:
                n = np.cross(t[1] - t[0], t[2] - t[0])
                n = n / np.linalg.norm(n)
                if abs(n[1]) > 0.05 or surface_distance(np.array([P[k][0], low[k] + 0.2, P[k][1]]), t[None]) > 0.05:
                    continue
                foot = P[k] - n[[0, 2]] * n[1] * (g[k] - low[k] - 0.2) / (n[0] ** 2 + n[2] ** 2)
                hit = cloud.query_ball_point(foot, 0.25)
                if hit:
                    low[k] = min(low[k], wall_pts[hit, 1].min())
        gap = low - (g - 0.05)
        # A wall that hangs above the ground is the survey's own if the raw survey has no wall in the column under it
        # (arcade, open ground floor, deck); if it has one, our generator lost or failed to carry down that wall.
        proven = np.zeros(len(gap), bool)
        for k in np.where(ok & (gap > 0) & ~np.isnan(gap))[0]:
            # The survey's own if no raw survey surface within 0.15 m lies lower than our lowest wall there (by more than 4 cm: sloped shell faces are sampled every 3-6 cm) and above the ground.
            near_sv = sv_cloud.query_ball_point(P[k], 0.25)
            sv_low = sv_pts[near_sv, 1].min() if near_sv else np.inf
            # Lost only if a survey wall lies lower than ours both by slicing the raw triangles (exact for vertical walls) and by the same
            # sampling as ours (exact for sloped faces, which slicing along an edge overstates).
            proven[k] = not (sv_low < low[k] - 0.04 and any(lo < low[k] - 0.04 and hi > g[k] + 0.02 for lo, hi in survey_spans(P[k], 0.05)))
        if proven.any():
            hung_by = gap[proven & np.isfinite(gap)]          # none: a cut corner of the section, with no wall of either mesh within 0.25 m
            open_under[r["id"]] = (int(proven.sum()), float(hung_by.max()) if len(hung_by) else 0.0, float(np.nanmin(g[proven])))
        hang_pts += int(proven.sum())
        gap = np.where(proven, -1.0, gap)
        worst = max(worst, float(gap[ok].max())) if ok.any() else worst
        bad += int((gap[ok] > 0).sum())
        total += int(ok.sum())
        pave = ok & np.isin(gf.cls(Q[:, 0], Q[:, 1]), (2, 6))
        h = f["base"] - float(g[pave].min()) if pave.any() else 0.0
        if h > 0.1:
            slope[r["id"]] = h
        if h > hung:
            hung, hung_at = h, r["id"][1:11]
        if DEBUG:
            for k in np.where(ok & (gap > 0))[0]:
                print(f"        at ({P[k][0]:.2f}, {P[k][1]:.2f}): lowest wall {low[k]:.3f}, ground {g[k]:.3f}, survey spans {[(round(lo, 2), round(hi, 2)) for lo, hi in survey_spans(P[k], 0.15)]}")
        if (gap[ok] > 0).any():
            gap_ids.add(r["id"])
            print(f"      gap under {r['id']}: {int((gap[ok] > 0).sum())} of {int(ok.sum())} boundary points, worst {float(gap[ok].max()):.3f} m")
    rep.line(bad == 0, "walls reach 0.05 m below the stage 1 ground", f"{bad} of {total} exposed boundary points fail, worst gap {worst:.3f} m (<= 0 is good)")
    if open_under:
        rep.finding("survey wall hangs above the ground (nothing in the raw survey below it within 0.15 m: arcade, open ground floor or deck)",
                    f"{hang_pts} boundary points", [f"{k}: {n} points, up to {g:.2f} m above the ground (ground {z:.2f} m)" for k, (n, g, z) in sorted(open_under.items())])
    # On a sloping street the survey base (its lowest level) can lie well above the pavement; the generator carries the wall
    # down, so a base above the pavement only matters where the wall then fails to reach the ground (the check above).
    floating = sorted(set(slope) & gap_ids)
    rep.line(not floating, "survey base above the lowest pavement is carried down to the ground",
             f"{len(slope)} buildings have their base more than 0.1 m above the lowest pavement (worst {hung:.3f} m at {hung_at}); "
             f"{len(floating)} of them have a wall that does not reach the ground{': ' + ', '.join(floating) if floating else ''}")
    rep.line(not podium_fail, "towers on a podium: base within 0.3 m of the roof below", "; ".join(podium_lines) or "none")
    if podium_findings:
        rep.finding("towers on a podium without a roof below in the survey", "the survey tower stands on no surveyed roof (podium missing from the survey or outside it)", podium_findings)

    # 1b. Nothing we add shuts a pavement that the survey leaves open (owner, 2026-12-23): people walk through between the pillars of an
    #     arcade and under an overhanging floor. Walls first, then the collision, which would stop them where nothing is seen.
    street = B.ground_floors._street(shapely.union_all(list(fps.values())).buffer(4), (1, 2, 6))
    street = shapely.set_precision(street.buffer(-B.ground_floors.TOLERANCE), 0.001)
    shapely.prepare(street)

    def upright(T):
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        size = np.linalg.norm(n, axis=1)
        T = T[(np.abs(n[:, 1]) < 0.3 * size) & (size > 1e-6)]
        P = surface_samples(T, 0.2) if len(T) else np.zeros((0, 3))
        return P, P[:, 1] - np.asarray(gf.height(P[:, 0], P[:, 2]), float)

    P, h = upright(np.vstack(list(G.values())))
    P = P[(h > 0.3) & (h < 2.2) & shapely.contains_xy(street, P[:, 0], P[:, 2])]
    theirs, exact = [], []
    for r in man["buildings"]:                         # survey walls that come down to walking height, or that end near the survey's own base (carried down a slope)
        Q, h = upright(B.load(r, "moved")[0])           # before the set-back: its new walls are ours too
        exact.append(Q[h < 3])                         # what hangs there in the survey is not ours: a sign, a canopy
        theirs.append(Q[(h > 0) & ((h < 1.4) | (Q[:, 1] < facts[r["id"]]["base"] + B.RAISED))][:, [0, 2]])
    theirs = cKDTree(np.vstack(theirs))
    if len(P):
        P = P[(theirs.query(P[:, [0, 2]])[0] > 0.35) & (cKDTree(np.vstack(exact)).query(P)[0] > 0.35)]
    shut, near_fp = defaultdict(set), STRtree([fps[r["id"]] for r in man["buildings"]])
    if len(P):
        for w, (x, _, z) in zip(near_fp.query_nearest(shapely.points(P[:, [0, 2]]), all_matches=False)[1], P):
            shut[man["buildings"][w]["id"]].add((round(x * 2), round(z * 2)))
    shut = {k: f"{len(v) / 2:.1f} m near ({np.mean([x for x, _ in v]) / 2:.1f}, {np.mean([z for _, z in v]) / 2:.1f})" for k, v in shut.items() if len(v) > 1}
    rep.line(not shut, "no wall of ours crosses a pavement the survey leaves open", f"{shut or 'none'}")
    unseen_stop, sec = defaultdict(float), {}
    for piece in json.loads((glb_dir / f"{block}_collision.json").read_text())["pieces"]:
        q = shapely.set_precision(shapely.Polygon(piece["ring"]).buffer(0), 0.001).intersection(street)
        if q.area < 0.3:
            continue
        x, z = q.representative_point().coords[0]
        g = float(np.ravel(gf.height([x], [z]))[0])
        if not (piece["y0"] < g + 2 and piece["y1"] > g + 0.4):
            continue
        k = piece["building"], round(g + 1.3, 1)
        if k not in sec:
            T = B.load(next(r for r in man["buildings"] if r["id"] == k[0]))[0]
            sec[k] = shapely.union_all([B.slice_at(T, round(k[1] + v, 1)).buffer(0.1) for v in (-0.7, 0, 0.8)])      # a gap too low to walk through is no walkway
        free = q.difference(sec[k])
        if piece["y1"] < g + 0.8 and free.area > 0.3:      # a step: it may stand where the survey has one of that height
            free = free.difference(B.slice_at(B.load(next(r for r in man["buildings"] if r["id"] == k[0]))[0], round(piece["y1"] - 0.05, 2)).buffer(0.1))
        if free.area > 0.3:
            unseen_stop[k[0]] += free.area
    unseen_stop = {k: f"{v:.1f} m2" for k, v in unseen_stop.items() if v > 1}
    rep.line(not unseen_stop, "collision leaves the walkways under upper floors free", f"{unseen_stop or 'none'}")

    # 2. Nothing below 5.1 m above a level-0 carriageway. Shell parts there that the raw survey has too are FINDINGS (never cut);
    #    parts the survey does not have would be our fault.
    owner = STRtree([fps[r["id"]] for r in man["buildings"]])
    ids = [r["id"] for r in man["buildings"]]

    def too_low(T):
        """(points, area per point, height above the road, reach over the kerb) of surface under 5.1 m above a carriageway cell."""
        P, W, H, R = [], [], [], []
        for t in T:
            a = np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2
            if a < 1e-6:
                continue
            S = surface_samples(t[None], 0.25)
            c = gf.cls(S[:, 0], S[:, 2]) == 1
            if not c.any():
                continue
            S = S[c]
            rh = np.asarray(gf.height(S[:, 0], S[:, 2]), float)
            low = S[:, 1] < rh + HEADROOM
            if low.any():
                P.append(S[low])
                W.append(np.full(int(low.sum()), a / c.size))
                H.append(S[low, 1] - rh[low])
                R.append(-np.asarray(gf.kerb_dist(S[low, 0], S[low, 2]), float))
        if not P:
            return np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros(0)
        return np.vstack(P), np.concatenate(W), np.concatenate(H), np.concatenate(R)

    P_sh, W_sh, H_sh, R_sh = too_low(allT)
    P_sv = too_low(S_T)[0] if len(P_sh) else np.zeros((0, 3))
    d_sv = cKDTree(P_sv).query(P_sh)[0] if len(P_sv) and len(P_sh) else np.full(len(P_sh), np.inf)
    # Not within 0.35 m of survey surface that is itself too low. Under the road surface is not headroom. A skirt (wall carried down
    # from a survey wall standing right above it) within the 0.5 m kerb raster is the survey wall's own position: a finding too.
    ours = (d_sv > 0.35) & (H_sh > -0.05)
    for k in np.where(ours & (R_sh < 0.5))[0]:
        ours[k] = not any(lo >= P_sh[k][1] - 0.02 for lo, _ in survey_spans(P_sh[k][[0, 2]], 0.4))
    # The low survey points above are samples, sparse on long slivers and at the edge of a road cell: a point that lies on the raw survey
    # surface itself (within the 0.05 m outline tolerance, measured exactly) is the survey's too.
    for k in np.where(ours)[0]:
        ours[k] = surface_distance(P_sh[k], S_T) > 0.05
    who = [ids[k] for k in owner.nearest(shapely.points(P_sh[:, [0, 2]]))] if len(P_sh) else []
    hangs = {}
    for k in np.where(ours)[0]:                                # the underside of a part the survey itself lets hang there
        y = round(P_sh[k][1] + 0.3, 1)
        if y not in hangs:
            hangs[y] = shapely.union_all([B.slice_at(B.load(r)[0], y + d) for d in (0, 0.6, 1.2) for r in man["buildings"] if fps[r["id"]].distance(shapely.Point(P_sh[k][[0, 2]])) < 20]).buffer(0.1)
        ours[k] = not hangs[y].contains(shapely.Point(P_sh[k][[0, 2]]))
    area_ours = float(W_sh[ours].sum())
    if DEBUG:
        for k in np.where(ours)[0][::max(1, int(ours.sum()) // 25)]:
            print(f"        ours at ({P_sh[k][0]:.2f}, {P_sh[k][1]:.2f}, {P_sh[k][2]:.2f}) {who[k]}: {H_sh[k]:.2f} m above the road, reach {R_sh[k]:.2f} m, {d_sv[k]:.2f} m from low survey surface")
    per = {}
    for k in np.where(ours)[0]:
        per[who[k]] = per.get(who[k], 0) + W_sh[k]
    rep.line(area_ours < 0.05, "no shell of ours under 5.1 m above a level-0 carriageway",
             f"{area_ours:.2f} m2 not in the survey" + "".join(f"; {k} {v:.2f} m2" for k, v in sorted(per.items())))
    prove = (~ours) & (H_sh > -0.05)
    if prove.any():
        rows = {}
        for k in np.where(prove)[0]:
            near = R_sh[k] < 0.5               # within the 0.5 m ground grid of the kerb line: a wall on the kerb
            r = rows.setdefault(who[k], {True: [0.0, 9e9, 0.0], False: [0.0, 9e9, 0.0]})[near]
            r[0] += W_sh[k]
            r[1] = min(r[1], H_sh[k])
            r[2] = max(r[2], R_sh[k])
        near_a = sum(v[True][0] for v in rows.values())
        far_a = sum(v[False][0] for v in rows.values())
        items = []
        for k, v in sorted(rows.items()):
            for near in (True, False):
                if v[near][0] > 0:
                    items.append(f"{k}: {v[near][0]:.2f} m2 {'within 0.5 m of the kerb' if near else 'beyond 0.5 m of the kerb'}, lowest {v[near][1]:.2f} m above the road, "
                                 f"reaches {v[near][2]:.2f} m over the carriageway")
        rep.finding("survey surface under 5.1 m above a level-0 carriageway (in the raw survey too; geometry is not cut, needs a decision)",
                    f"{near_a:.2f} m2 within 0.5 m of the kerb (a wall on the kerb line at the 0.5 m ground grid), {far_a:.2f} m2 beyond it (a real canopy or bay)", items)

    # 3. Shape kept: outlines and tops against the raw survey mesh.
    dd, at, skirt_len, bad_at = 0.0, 0.0, 0.0, {}
    low_y = min(f["base"] for f in facts.values()) + 1.17
    # A section plane must not lie on a seam of either mesh (a floor line, the street storey's top edge, a parapet): move each
    # height up in steps of 1.13 cm until no vertex of either mesh is within 6 mm of it.
    vy = np.unique(np.round(np.r_[S_T[:, :, 1].ravel(), allT[:, :, 1].ravel()], 4))

    def clear(y):
        while np.abs(vy[np.clip(np.searchsorted(vy, y), 1, len(vy) - 1) - 1:][:2] - y).min() < 0.006:
            y += 0.0113
        return y

    for y in sorted({clear(float(v)) for v in np.arange(low_y, allT[:, :, 1].max(), 5.9)} | {clear(facts[i]["top"] - 0.05) for i in ids}):
        a, b = sections(S_T, y), sections(allT, y)
        e = directed(a, b)                                   # survey wall missing from the shell: always a fault
        if e > 0.05:                                         # unless the shell's own surface is there: a level cut stretches a hairline along a nearly level edge
            lost = [d for p, d in far_points(a, b, 0.1) if surface_distance(np.array([p[0], y, p[1]]), allT) > 0.01]
            e = max(lost) if lost else 0.05
        if DEBUG and e > 0.04:
            print(f"        survey wall {e:.3f} m from the shell at height {y:.3f}, e.g. at {[tuple(np.round(p, 2)) for p, _ in far_points(a, b)[:2]]}")
        if e > dd:
            dd, at = e, y
        # Shell wall the survey does not have: only a wall carried down from a survey wall standing right above it
        # (the generator's skirt to the ground) is accepted; the survey wall's bottom edge must be at or above this height.
        for pt, d in far_points(b, a):
            if any(lo >= y - 0.02 for lo, _ in survey_spans(pt, 0.4)):
                skirt_len += 0.25
            else:
                if DEBUG and d > 0.05:
                    print(f"        shell wall without survey at ({pt[0]:.2f}, {y:.2f}, {pt[1]:.2f}), {d:.2f} m from the survey section")
                if d > dd:
                    dd, at = d, y
    rep.line(dd <= 0.05, "outline kept within 0.05 m (horizontal sections, both ways)", f"worst {dd:.3f} m at height {at:.2f}; "
             f"{skirt_len:.0f} m of wall at the sections is the skirt that carries survey walls down to the ground")
    x0, z0 = allT[:, :, 0].min() - 1, allT[:, :, 2].min() - 1
    res = 0.2
    shape_ = (int((allT[:, :, 2].max() - z0) / res) + 2, int((allT[:, :, 0].max() - x0) / res) + 2)
    h1, h2 = height_grid(S_T, x0, z0, res, shape_), height_grid(allT, x0, z0, res, shape_)
    both = np.isfinite(h1) & np.isfinite(h2)
    # A cell centre exactly on a roof's edge may fall either way (float rounding): accept a height that the other mesh has in a neighbouring cell.
    def neighbours(H):
        pad = np.pad(np.where(np.isfinite(H), H, -999.0), 1, constant_values=-999.0)
        return np.stack([pad[1 + dj:pad.shape[0] - 1 + dj, 1 + di:pad.shape[1] - 1 + di] for dj in (-1, 0, 1) for di in (-1, 0, 1)])
    d1 = np.abs(neighbours(h1) - np.where(both, h2, 0)).min(0)
    d2 = np.abs(neighbours(h2) - np.where(both, h1, 0)).min(0)
    dcell = np.where(both, np.minimum(d1, d2), 0.0)
    # Where a cell centre lies exactly on the edge of a steep roof piece, only one of the two meshes may count it. Accept the cell only if
    # each mesh's own point lies on the other mesh (measured exactly).
    for j, i in zip(*np.where(dcell > 0.01)):
        x, z = x0 + (i + 0.5) * res, z0 + (j + 0.5) * res
        if surface_distance(np.array([x, h1[j, i], z]), allT) <= 0.01 and surface_distance(np.array([x, h2[j, i], z]), S_T) <= 0.01:
            dcell[j, i] = 0.0
    dtop = float(dcell[both].max()) if both.any() else float("nan")
    miss = int((np.isfinite(h1) != np.isfinite(h2)).sum())
    ttop = max(abs(facts[r["id"]]["top"] - float(B.load(r)[0][:, :, 1].max())) for r in man["buildings"])
    rep.line(dtop <= 0.01 and ttop <= 0.01, "top kept within 0.01 m", f"roof surfaces differ by {dtop:.4f} m over {int(both.sum())} cells ({miss} cells covered by one only); highest points differ by {ttop:.4f} m")

    # 4. Winding: normals agree with the triangles and point out of the building.
    badn, flip, n_wall = 0, 0, 0
    sects, survey_fault = {}, {}
    raw = {r["id"]: B.load(r)[0] for r in man["buildings"]}

    def in_survey(c, n):
        """The raw survey has a triangle here with the same normal: the fault is the survey's, not ours."""
        for bid, T in raw.items():
            if len(T) == 0:
                continue
            cn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            cn /= np.linalg.norm(cn, axis=1, keepdims=True)
            d = np.abs(((T[:, 0] - c) * cn).sum(1))
            # the point lies over the triangle's own extent (a tall sliver is far from its centre): within 0.3 m in plan, in its height range
            lo, hi = T.min(1), T.max(1)
            ok = (cn @ n > 0.995) & (d < 0.05) & (c[0] > lo[:, 0] - 0.3) & (c[0] < hi[:, 0] + 0.3) & (c[2] > lo[:, 2] - 0.3) & (c[2] < hi[:, 2] + 0.3) \
                & (c[1] > lo[:, 1] - 0.1) & (c[1] < hi[:, 1] + 0.1)
            if ok.any():
                return bid
        return None

    def solid(y, p):
        """Is the point inside any surveyed building, by the mesh section at height y?"""
        key = round(y, 2)
        for bid, T in raw.items():
            if not len(T) or not (T[:, :, 0].min() <= p[0] <= T[:, :, 0].max() and T[:, :, 2].min() <= p[2] <= T[:, :, 2].max()):
                continue
            if (bid, key) not in sects:
                sects[bid, key] = B.slice_at(T, key)
            if sects[bid, key].intersects(shapely.Point(p[0], p[2])):
                return True
        return False

    foot_tree = STRtree(list(fps.values()))
    rules = ROOT / f"tools/source/city/shells/{block}.json"
    bent = 0.85 if rules.exists() and any(b.get("smooth") for b in json.loads(rules.read_text())["buildings"].values()) else 0.99   # round walls share normals
    for m, (P, N, I) in glb.items():
        T = P[I] + centre
        gn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        L = np.linalg.norm(gn, axis=1)
        keep = L > 1e-9
        gn[keep] /= L[keep, None]
        badn += int(((gn * N[I].mean(1))[keep].sum(1) < bent).sum())
        if m in WALLS or m.startswith("ShellWindow"):
            seen = L > 2e-4                              # not a survey sliver under 1 cm2, whose direction means nothing
            for t, n in zip(T[seen], gn[seen]):
                c = t.mean(0)
                o, i = c + 0.15 * n, c - 0.15 * n
                n_wall += 1
                inside = lambda p: len(foot_tree.query(shapely.Point(p[0], p[2]), predicate="intersects")) > 0
                # The footprint is a generalised outline: confirm any doubtful wall against the mesh section at its height.
                if inside(o) and not inside(i) and not solid(c[1], i) and solid(c[1], o):
                    who = in_survey(c, n)
                    if who:
                        survey_fault[who] = survey_fault.get(who, 0) + 1
                        continue
                    flip += 1
                    if DEBUG:
                        print(f"        {m} triangle at ({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f}) normal ({n[0]:.2f}, {n[1]:.2f}, {n[2]:.2f})")
    rep.line(badn == 0 and flip == 0, "winding: stored normals match triangles; walls face out of the footprint",
             f"{badn} triangles with a normal against their winding; {flip} of {n_wall} wall triangles face into a footprint with open air behind"
             + (f"; also {sum(survey_fault.values())} triangles that are the survey's own faults (a raw survey triangle with the same inward normal exists), by building: {survey_fault}" if survey_fault else ""))

    # 5. Sockets: every street-facing stretch of 1.5 m or more is covered by a socket, no socket lies on no street side.
    #    A street-facing point is one of the building's own section outline (0.5 m apart) with pavement or road within STREET_REACH in
    #    front and no other building there; a socket covers it if it faces within 15 degrees, its line is within SIDE_LINE, and the
    #    point lies along its width (0.5 m to spare).
    expect, found, missing, stray, no_wall = 0, 0, [], [], []
    by = {}
    for s in socks:
        by.setdefault(s["building"], []).append(s)

    def covers(sk, p, nrm):
        sn = np.array([sk["normal"][0], sk["normal"][2]])
        o = np.array([sk["origin"][0], sk["origin"][2]])
        ax = np.array([sk["axis"][0], sk["axis"][2]])
        return sn @ nrm > math.cos(math.radians(15)) and abs((p - o) @ sn) < B.SIDE_LINE and -0.5 <= (p - o) @ ax <= sk["width"] + 0.5

    for r in man["buildings"]:
        if facts[r["id"]]["on_podium"]:
            continue
        have = by.get(r["id"], [])
        wn_ = np.cross(raw[r["id"]][:, 1] - raw[r["id"]][:, 0], raw[r["id"]][:, 2] - raw[r["id"]][:, 0])
        if not (np.abs(wn_[:, 1]) < 0.12 * np.linalg.norm(wn_, axis=1)).any():      # no vertical wall in the survey (a sloped hut): no wall to hold a shop
            no_wall.append(r["id"])
            continue
        pts, seen_pt = [], set()
        g0, g1 = facts[r["id"]]["ground_min"], facts[r["id"]]["ground_max"]
        # On a slope the street storey lies at different heights: take a section every metre of ground height, and count a point
        # of it when the street in front of it is 1.0-2.0 m below the section (the storey the shopfronts stand in).
        for gm in sorted({g1} | set(np.arange(g0, g1, 1.0))):
            P, N = street_outline(r, 1.513, gm, fronts=True)
            for p, nrm in zip(P, N):
                key = (round(p[0] / 0.4), round(p[1] / 0.4), round(nrm[0], 1), round(nrm[1], 1))
                if key in seen_pt:
                    continue
                street = False
                for o in np.arange(0.5, B.STREET_REACH + 0.1, 0.5):
                    q = p + o * nrm
                    if other(r["id"], *q, float(np.ravel(gf.height(*q))[0]) + 2):    # another building first: not a street side
                        break
                    if int(gf.cls(*q)[0]) in STREET_CLS and 1.0 <= gm + 1.513 - float(np.ravel(gf.height(*q))[0]) <= 2.0:
                        street, hq = True, float(np.ravel(gf.height(*q))[0])
                        break
                if street:
                    sp = survey_spans(p, 0.1)       # a wall whose foot hangs more than STAND above that street is an open ground floor, not a shop front
                    if sp and min(lo for lo, _ in sp) - hq > B.STAND:
                        continue
                    pts.append((p, nrm))
                    seen_pt.add(key)
        # Street sides: points facing within 12 degrees of the first of the side and on one line (SIDE_LINE); sides under 1.5 m need no socket.
        sides = []
        for p, nrm in pts:
            for sd in sides:
                if sd["n"] @ nrm > math.cos(math.radians(12)) and abs((p - sd["p"][0]) @ sd["n"]) < B.SIDE_LINE:
                    sd["p"].append(p)
                    sd["q"].append((p, nrm))
                    break
            else:
                sides.append({"n": nrm, "p": [p], "q": [(p, nrm)]})
        runs = []                                        # a side is a continuous stretch: points on one line more than 1 m apart are separate sides
        for sd in sides:
            tg0 = np.array([-sd["n"][1], sd["n"][0]])
            order = sorted(range(len(sd["p"])), key=lambda i: sd["p"][i] @ tg0)
            cur = None
            for i in order:
                if cur is not None and sd["p"][i] @ tg0 - cur["p"][-1] @ tg0 <= 1.0:
                    cur["p"].append(sd["p"][i])
                    cur["q"].append(sd["q"][i])
                else:
                    cur = {"n": sd["n"], "p": [sd["p"][i]], "q": [sd["q"][i]]}
                    runs.append(cur)
        for sd in runs:
            tg = np.array([-sd["n"][1], sd["n"][0]])
            bins = lambda ps: len({int(round((p @ tg) / 0.5)) for p in ps})      # 0.5 m stretches along the side (corner points repeat)
            length = 0.5 * (bins(sd["p"]) - 1)
            if length < 1.5:
                continue
            # Also covered: where another building's side stands in front, on the same line of shops (merge_sockets gives the stretch to that one).
            uncovered = [p for p, nrm in sd["q"] if not any(covers(sk, p, nrm) for sk in have)
                         and not any(covers(sk, p, nrm) and (p - np.array(sk["origin"])[[0, 2]]) @ np.array(sk["normal"])[[0, 2]] < 0.05 for sk in socks if sk["building"] != r["id"])]
            expect += 1
            found += not uncovered
            if DEBUG and uncovered:
                print('          uncovered at', [tuple(np.round(p, 1)) for p in uncovered[:6]], 'normal', np.round(sd['n'], 2))
            if DEBUG:
                print(f"        {r['id'][1:11]} street side facing ({sd['n'][0]:.2f}, {sd['n'][1]:.2f}), {length:.1f} m, from ({sd['p'][0][0]:.2f}, {sd['p'][0][1]:.2f}), {len(uncovered)} points uncovered")
            if r["id"] not in unseen and bins(uncovered) * 0.5 > max(1.0, 0.1 * length):   # over a metre (and over a tenth of the side) of street wall without a socket
                missing.append(f"{r['id'][1:11]} side facing ({sd['n'][0]:.2f},{sd['n'][1]:.2f}) {length:.1f} m: {0.5 * bins(uncovered):.1f} m without a socket")
        near = [(p, nrm) for p, nrm in pts]
        if DEBUG:
            print(f"        {r['id'][1:11]}: {len(pts)} street-facing points, sockets {[k['socket_id'].split(':')[1] for k in have]}")
        for sk in have:
            o = np.array([sk["origin"][0], sk["origin"][2]])
            ax = np.array([sk["axis"][0], sk["axis"][2]])
            sn = np.array([sk["normal"][0], sk["normal"][2]])
            # a socket is on a street side if pavement or road lies in front of it within the reach (plus 1 m: its sides are measured
            # on the facets, the street on the 0.5 m grid)
            on = [t for t in np.arange(0, sk["width"] + 0.5, 0.5)
                  if any(int(gf.cls(*(o + t * ax + k * sn))[0]) in STREET_CLS for k in np.arange(0.5, B.STREET_REACH + 1.01, 0.5))]
            if r["id"] not in unseen and not on and sk["width"] >= 1.5:   # a stub under 1.5 m is not a side; it needs no street
                stray.append(sk["socket_id"])
    found = expect - len(missing)
    rep.line(not missing and not stray, "every street-facing side has a socket and every socket a street side",
             f"{found} of {expect} sides of 1.5 m or more covered; {'; '.join(missing) or 'no side left without a socket'}; sockets on no street side: {stray or 'none'}")
    over = []
    for i, a in enumerate(socks):
        for b in socks[i + 1:]:
            na, nb_ = np.array([a["normal"][0], a["normal"][2]]), np.array([b["normal"][0], b["normal"][2]])
            if na @ nb_ < math.cos(math.radians(12)):
                continue
            ax = np.array([a["axis"][0], a["axis"][2]])
            oa, ob = np.array([a["origin"][0], a["origin"][2]]), np.array([b["origin"][0], b["origin"][2]])
            if abs((ob - oa) @ na) > B.SIDE_LINE:
                continue
            lo, hi = max(0, (ob - oa) @ ax), min(a["width"], (ob - oa) @ ax + b["width"] * (np.array([b["axis"][0], b["axis"][2]]) @ ax))
            if hi - lo > 0.1:
                over.append(f"{a['socket_id']} / {b['socket_id']} ({hi - lo:.2f} m)")
    rep.line(not over, "sockets do not overlap", "; ".join(over) or f"{len(socks)} sockets, none overlap")
    dz = 0.0
    for s in socks:
        o, ax, n = np.array(s["origin"]), np.array(s["axis"]), np.array(s["normal"])
        for k in range(len(s["bays"]) - 1):
            c = o + 0.5 * (s["bays"][k] + s["bays"][k + 1]) * ax + 0.5 * n
            dz = max(dz, abs(float(gf.height(c[0], c[2])[0]) - s["z_base"][k]))
    rep.line(dz <= 0.02, "socket z_base equals the ground facts within 0.02 m", f"worst {dz:.4f} m over {sum(len(s['z_base']) for s in socks)} bays")

    # 6. Collision never lies on a level-0 carriageway below 5.1 m.
    col = json.loads((glb_dir / f"{block}_collision.json").read_text())["pieces"]
    hit = 0.0
    for c in col:
        poly = shapely.Polygon(c["ring"])
        xs, zs = np.meshgrid(np.arange(poly.bounds[0], poly.bounds[2], 0.25), np.arange(poly.bounds[1], poly.bounds[3], 0.25))
        x, z = xs.ravel(), zs.ravel()
        m = shapely.contains_xy(poly, x, z)
        x, z = x[m], z[m]
        if len(x):
            hit += 0.0625 * int(((gf.cls(x, z) == 1) & (c["y0"] < np.asarray(gf.height(x, z), float) + HEADROOM - 1e-6)).sum())
    rep.line(hit == 0, "collision below 5.1 m stays off the carriageway", f"{len(col)} convex pieces; {hit:.2f} m2 on the carriageway")

    upside = sorted({c["building"] for c in col if c["y1"] <= c["y0"]})
    rep.line(not upside and {c["building"] for c in col} == set(ids), "every building has collision, and no piece is upside down", f"upside down: {upside or 'none'}")

    # 7. No empty shells: nobody sees into a building, and every building stands on something.
    import watertight
    seen = watertight.holes(block, allT, gf)
    rep.line(not seen, f"watertight: nowhere more than {watertight.LEAST} m2 of a wall's inside in sight",
             "; ".join(f"{i} {a} m2 (looking to azimuth {v[0]}, elevation {v[1]}, near {p})" for i, (a, v, p) in sorted(seen.items(), key=lambda e: -e[1][0])) or "none")
    loose = {}
    for r in man["buildings"]:
        if facts[r["id"]]["on_podium"] and nb.held(r["id"]) < B.HELD:
            loose[r["id"]] = f"{facts[r['id']]['base'] - facts[r['id']]['ground_max']:.0f} m up"
    rep.line(not loose, "no building floats", f"nothing below (a case for missing_podiums.json?): {loose or 'none'}")

    # 8. Budgets.
    tris = sum(len(v[2]) for v in glb.values())
    size = glb_path.stat().st_size
    surveyed = sum(len(B.load(r, lettered=True)[0]) for r in man["buildings"])
    cap = 1.3 * surveyed + 150 * len(ids)     # windows and plain walls may add this much to the survey's own triangles
    if block in OVER_BUDGET:
        cap = max(cap, OVER_BUDGET[block])
    rep.line(tris <= cap and size <= 170 * cap, f"budget: at most {cap:,.0f} triangles and {170 * cap / 1e6:.1f} MB",
             f"{tris} triangles ({surveyed} in the survey), {size / 1e6:.2f} MB, {len(glb)} surfaces")
    if no_wall:
        print(f"NOTE  no vertical wall in the raw survey (only sloped faces), so no socket is possible or checked: {no_wall}")
    if unseen:
        print(f"NOTE  no closed section of the survey within 3 m above the street storey (open or broken mesh), so sockets are unchecked here (not a pass): {sorted(unseen)}")
    print("RESULT:", "FAILED" if rep.failed else "all checks passed")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[sys.argv.index("--dir") + 1]) if "--dir" in sys.argv else None))
