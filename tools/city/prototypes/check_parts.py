#!/usr/bin/env python3
"""Do the named parts of a built block run through each other? integrity.py looks at walls, windows and outlines; this looks at what is fixed to them.

  crossing   an edge of one part goes through a face of another by more than DEEP. Listed for pairs that must stay clear of each other: two fittings of any
             kind, and a fitting in front of the glass of a window that is not its own. Fixings that enter a wall are as they should be.
  doubled    two faces of different colour that look the same way, less than 3 mm apart, one over the other: they flicker.
A drain pipe through a hood is no fault: the slab is cast round it.

usage: .venv-city/bin/python tools/city/prototypes/check_parts.py <block> --dir DIR [--list 40]"""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely

DEEP = 0.02
FITTINGS = {"hood", "canopy", "sheet awning", "canvas awning", "air conditioner", "condenser", "rack", "flower pot", "washing", "open casement", "drain pipe", "balcony", "bay window", "hanging sign", "sign box", "fin", "sign frame", "railing",
            "sheet roof", "water tank", "satellite dish", "column", "shop pier", "door surround", "roof door", "planting", "spandrel", "sill", "slot"}
# pairs that are joined on purpose
JOINED = [{"sign box", "slot"}, {"hanging sign", "slot"}, {"canvas awning", "slot"}, {"sill", "bay window"}, {"rack", "flower pot"}, {"sign frame"}, {"sign frame", "hanging sign"}, {"hood", "drain pipe"}, {"spandrel", "sill"}, {"hanging sign"}, {"door surround", "slot"}, {"slot"}, {"railing"}, {"shop pier", "door surround"},
          {"railing", "sheet roof"}, {"balcony"}, {"shop pier", "slot"}, {"shop pier", "sign box"}]


def pierce(A, B):
    """Points where edges of the triangles A go through the triangles B, more than DEEP from both ends of the edge."""
    s, e = A[:, [0, 1, 2]].reshape(-1, 3), A[:, [1, 2, 0]].reshape(-1, 3)
    d = e - s
    L = np.linalg.norm(d, axis=1)
    ok = L > 2 * DEEP
    s, d, L = s[ok], d[ok], L[ok]
    a, u, v = B[:, 0], B[:, 1] - B[:, 0], B[:, 2] - B[:, 0]
    n = np.cross(u, v)
    out = []
    for i in range(0, len(s), 400):
        S, D, M = s[i:i + 400, None], d[i:i + 400, None], L[i:i + 400, None]
        den = (D * n).sum(-1)
        with np.errstate(all="ignore"):
            t = ((a - S) * n).sum(-1) / den
            x = S + D * t[..., None] - a
            uu, uv, vv, xu, xv = (u * u).sum(-1), (u * v).sum(-1), (v * v).sum(-1), (x * u).sum(-1), (x * v).sum(-1)
            q = uv * uv - uu * vv
            b, c = (uv * xv - vv * xu) / q, (uv * xu - uu * xv) / q
            hit = (np.abs(den) > 1e-9) & (t * M > DEEP) & ((1 - t) * M > DEEP) & (b > 0.01) & (c > 0.01) & (b + c < 0.99)
        k, j = np.nonzero(hit)
        out.append((S[k, 0] + D[k, 0] * t[k, j][:, None]))
    return np.concatenate(out) if out else np.zeros((0, 3))


def check(block, folder):
    d = json.loads((folder / f"{block}_parts.json").read_text())
    v = np.load(folder / f"{block}_view.npz")
    V, O, P, C = v["V"].astype(float), v["O"], d["parts"], v["C"].astype(float).mean(1)
    order = np.argsort(O, kind="stable")
    cut = np.searchsorted(O[order], np.arange(len(P) + 1))
    tris = lambda i: V[order[cut[i]:cut[i + 1]]]
    lo, hi = (np.array([[f(tris(i)[..., k]) for k in range(3)] for i in range(len(P))]) for f in (np.min, np.max))
    top = lambda i: top(P[i]["of"]) if "of" in P[i] else i
    fit = [i for i, p in enumerate(P) if p["kind"] in FITTINGS]
    glass = [i for i, p in enumerate(P) if p["kind"] in ("window", "curtain wall", "balcony door")]
    every = np.array(fit + glass)
    tree = shapely.STRtree(shapely.box(lo[every, 0], lo[every, 2], hi[every, 0], hi[every, 2]))
    crossing = []
    for i in fit:
        for j in every[tree.query(shapely.box(lo[i, 0] - 0.02, lo[i, 2] - 0.02, hi[i, 0] + 0.02, hi[i, 2] + 0.02))]:
            j = int(j)
            if j == i:
                continue
            if (lo[i] > hi[j] - 0.005).any() or (lo[j] > hi[i] - 0.005).any():
                continue
            a, b = P[i], P[j]
            if j < i and b["kind"] in FITTINGS or {a["kind"], b["kind"]} in JOINED:
                continue
            if b["kind"] not in FITTINGS and top(i) == top(j) or a.get("of") == j or b.get("of") == i:
                continue
            x = np.concatenate([pierce(tris(i), tris(j)), pierce(tris(j), tris(i))])
            if len(x) and not ({a["kind"], b["kind"]} <= {"hood", "canopy"} and abs(hi[i, 1] - hi[j, 1]) < 0.1):      # one slab that goes round a corner
                crossing.append((i, j, x.mean(0)))
    # --- doubled faces: the same plane, looking the same way, one over the other
    n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    A = np.linalg.norm(n, axis=1)
    big = np.nonzero(A > 0.01)[0]
    n = n[big] / A[big, None]
    c = V[big].mean(1)
    off = (n * c).sum(1)
    key = np.round(n * 100).astype(int)
    groups = {}
    for i, k in enumerate(map(tuple, key)):
        groups.setdefault(k, []).append(i)
    doubled = Counter()
    for k, g in groups.items():
        g = np.array(g)
        g = g[np.argsort(off[g])]
        m = n[g[0]]
        e = np.cross(m, [0.0, 1.0, 0.0] if abs(m[1]) < 0.9 else [1.0, 0.0, 0.0])
        e /= np.linalg.norm(e)
        f = np.cross(m, e)
        breaks = np.nonzero(np.diff(off[g]) > 0.03)[0] + 1                     # coarse: a small triangle far from the origin has an unsure plane
        for h in np.split(g, breaks):
            if len(h) < 2:
                continue
            T = V[big[h]]
            poly = shapely.polygons(np.stack([T @ e, T @ f], -1)[:, [0, 1, 2, 0]])
            t = shapely.STRtree(poly)
            x, y = t.query(poly, predicate="intersects")
            q = x < y
            x, y = x[q], y[q]
            large = A[big[h[x]]] > A[big[h[y]]]
            i, j = np.where(large, h[x], h[y]), np.where(large, h[y], h[x])
            q = np.abs(((c[j] - c[i]) * n[i]).sum(1)) < 0.003                  # how far the smaller one is from the plane of the larger
            x, y = x[q], y[q]
            area = shapely.area(shapely.intersection(poly[x], poly[y]))
            for a, b, s in zip(x, y, area):
                if s > 0.004 and np.abs(C[big[h[a]]] - C[big[h[b]]]).max() > 0.02:
                    kinds = tuple(sorted((P[O[big[h[a]]]]["kind"], P[O[big[h[b]]]]["kind"])))
                    doubled[kinds] += float(s)
                    where.setdefault(kinds, []).append((round(float(s), 3), int(O[big[h[a]]]), int(O[big[h[b]]])))
    return P, crossing, doubled


where = {}
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--list", type=int, default=25)
    a = ap.parse_args()
    P, crossing, doubled = check(a.block, a.dir)
    pairs = Counter(tuple(sorted((P[i]["kind"], P[j]["kind"]))) for i, j, _ in crossing)
    print(f"{a.block}: {len(crossing)} pairs of parts cross; {sum(doubled.values()):.2f} m2 of doubled faces")
    for k, n in pairs.most_common(a.list):
        i, j, x = next(q for q in crossing if tuple(sorted((P[q[0]]["kind"], P[q[1]]["kind"]))) == k)
        print(f"  cross  {n:5d}  {k[0]} x {k[1]}   e.g. {P[i]['path']} ({i}) and {j} at {x.round(2).tolist()}")
    for k, s in doubled.most_common(a.list):
        print(f"  double {s:7.2f} m2  {k[0]} on {k[1]}   e.g. {max(where[k])}")
