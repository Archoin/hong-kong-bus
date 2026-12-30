"""What the survey and the map say about each plot before any rule builds on it: its real base, its own share of the ground, its real columns.

  base     the lowest point of the survey model. The manifest's "ground" can be 30 m off for a tower that stands on a podium.
  trim     two outlines may not claim the same space. The larger building keeps it. A tower inside its own podium is left alone.
  posts    columns that the survey model shows standing free under the floors above. An overhang alone is no evidence for a column
           (docs/CITY_BLOCK_GUIDELINE.md, "Position, columns and street walls").
"""
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Polygon, shape

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
import build_shells as B  # noqa: E402

ON_PODIUM = 0.55     # share of an outline inside another one from which it counts as a tower on that podium
SLIT = 0.02          # m left between two outlines after a trim


def largest(g):
    g = g.buffer(0)
    return max(g.geoms, key=lambda q: q.area) if hasattr(g, "geoms") and len(g.geoms) else g


@lru_cache(None)
def _mesh(key):
    return np.asarray(B.load(_mesh.rows[key])[0], float).reshape(-1, 3, 3)


_mesh.rows = {}


def mesh(row):
    _mesh.rows[row["id"]] = row
    return _mesh(row["id"])


def base(row):
    T = mesh(row)
    return float(T[..., 1].min()), float(T[..., 1].max())


def trim(items):
    """items: [{"id", "poly", "base", "top"}]. Every outline is cut against the untouched outlines of larger neighbours, so the result
    is the same whichever block it is worked out for."""
    tree, out = shapely.STRtree([q["poly"] for q in items]), {}
    for i, q in enumerate(items):
        p, cut = q["poly"], []
        for j in tree.query(p):
            o = items[int(j)]
            if int(j) == i or (o["poly"].area, o["id"]) < (p.area, q["id"]) or min(o["top"], q["top"]) - max(o["base"], q["base"]) < 0.5:
                continue
            a = p.intersection(o["poly"]).area
            if 0.02 < a < ON_PODIUM * p.area:
                cut.append(o["poly"])
        if cut:
            r = largest(p.difference(shapely.union_all(cut).buffer(SLIT, join_style="mitre")).buffer(-0.15, join_style="mitre").buffer(0.15, join_style="mitre"))
            if r.area > 0.4 * p.area:
                p = r
        out[q["id"]] = p
    return out


def _open_piers(T, y, solid):
    """Piers whose walls do not quite close in the survey, so slice_at drops them."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    T = T[(T[..., 1].min(1) < y) & (T[..., 1].max(1) >= y) & (np.abs(n[:, 1]) < 0.35 * np.linalg.norm(n, axis=1))]
    lines = []
    for t in T:
        p = [t[i] + (t[j] - t[i]) * (y - t[i, 1]) / (t[j, 1] - t[i, 1]) for i, j in ((0, 1), (1, 2), (2, 0)) if (t[i, 1] < y) != (t[j, 1] < y)]
        if len(p) == 2 and np.hypot(*(p[0] - p[1])[[0, 2]]) > 0.02:
            s = LineString([q[[0, 2]] for q in p])
            if not solid.buffer(0.15).contains(s.interpolate(0.5, normalized=True)):
                lines.append(s)
    if len(lines) < 3:
        return []
    out = []
    for c in B.polys(shapely.union_all([s.buffer(0.08, join_style="mitre") for s in lines])):
        own = [s for s in lines if c.contains(s.interpolate(0.5, normalized=True))]
        h = MultiLineString(own).convex_hull if len(own) >= 3 else None
        if isinstance(h, Polygon):
            out.append(h)
    return out


def posts(row, outline, pavement):
    """[{"ring", "round"}] free-standing columns at 1.5 m above the pavement, inside the outline of the floors above."""
    T, y = mesh(row), pavement + 1.5
    s = B.slice_at(T, float(y))
    pieces = [] if s is None or s.is_empty else sorted(B.polys(s), key=lambda q: -q.area)
    if not pieces:
        return []
    wall, out = pieces[0], []
    for q in pieces[1:] + _open_piers(T, y, s):
        if not 0.12 <= q.area <= 4 or q.distance(wall) < 0.5 or not outline.buffer(0.3).contains(q.centroid) or any(q.intersects(o) for o, _ in out):
            continue
        r = shapely.minimum_rotated_rectangle(q)
        a, b = sorted(LineString(e).length for e in zip(r.exterior.coords[:2], r.exterior.coords[1:3]))
        if b > 3 or a < 0.2 or T[(np.abs(T[..., 0] - q.centroid.x).max(1) < b) & (np.abs(T[..., 2] - q.centroid.y).max(1) < b)][..., 1].max(initial=-1e9) < y + 0.8:
            continue                                                            # a wall, a sliver, or something that ends at head height
        out.append((r, 4 * np.pi * q.area / q.length ** 2 > 0.85))
    return [{"ring": [[float(x), float(z)] for x, z in r.exterior.coords[:-1]], "round": bool(k)} for r, k in out]


@lru_cache(1)
def answers():
    f = ROOT / "tools/source/city/setbacks.json"
    return json.loads(f.read_text())["buildings"] if f.exists() else {}


def kept(bid):
    """Sides where a person looked at a photo and said that the wall stays as the survey has it."""
    return [f["side"] for f in answers().get(bid, {}).get("fronts", []) if f.get("answer") == "keep"]


def outline(row):
    p, k = largest(shape(row["footprint_geometry"])), {"join_style": "mitre", "mitre_limit": 2}
    q = largest(p.buffer(0.06, **k).buffer(-0.21, **k).buffer(0.15, **k))                  # some maps have a slit without width, or a fin under 0.3 m wide
    return q if abs(q.area - p.area) < 0.05 * p.area else p
