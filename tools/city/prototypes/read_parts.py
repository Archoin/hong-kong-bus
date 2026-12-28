#!/usr/bin/env python3
"""What sticks out of a building's walls and stands on its roofs, read from the survey model and named.

The calm wall outlines of a building are known (fit_parametric.py). Every wall is looked at straight on and the survey's distance in front of it is
noted every 5 cm. A stretch that stands out is one thing; its size, depth and tilt say what it is:

  sheet awning      leans outwards, 0.3 m or more deep                      slab canopy    level, 0.45 m or more deep, up to 1.1 m high
  slab lip          level, shallower, up to 0.7 m high                      sign board     flat on the wall, 0.7 m or more high, up to 0.5 m deep
  hanging sign      under 0.6 m wide, 0.5 m or more high and deep           bay            0.5 to 2.4 m deep, as high as a storey
  balcony           1.1 to 1.9 m high, three or more above each other       parapet        stands on a roof (built with the roof, listed only)
  fin               narrow and upright, repeated or close to the wall

What fits none of these is returned as "unexplained" and is not built. On the roofs: leaning sheets, tanks, dishes, and the railings, which the
models with photos hold as pieces of their own.

usage: .venv-city/bin/python tools/city/prototypes/read_parts.py <block>     prints what is found
"""
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import build_shells as B  # noqa: E402
import integrity as I  # noqa: E402

ST = 0.05
UP = np.array([0.0, 1.0, 0.0])


def segments(Z, least=0.15):
    """Label of every cell that stands out by least or more: neighbours belong together where the depth goes on (a leaning sheet may rise steeply)."""
    on = Z > least
    idx = -np.ones(Z.shape, int)
    idx[on] = np.arange(on.sum())
    pairs = []
    for a, b, za, zb, lim in ((idx[:, :-1], idx[:, 1:], Z[:, :-1], Z[:, 1:], 0.1), (idx[:-1], idx[1:], Z[:-1], Z[1:], 0.42)):
        k = (a >= 0) & (b >= 0) & (np.abs(za - zb) < lim)
        pairs.append(np.stack([a[k], b[k]], 1))
    e, n = np.concatenate(pairs), int(on.sum())
    if not n:
        return idx, 0
    m, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    out = -np.ones(Z.shape, int)
    out[on] = lab
    return out, m


def walls_of(bs, sides, least=1.2):
    """{(a, c): [y0, y1, normal]} of the outlines, a side that runs on through several bands as one."""
    walls = {}
    for y0, y1, p in bs:
        for a, c, n, *_ in sides(p):
            if np.hypot(*(c - a)) < least:
                continue
            k = (*a.round(2), *c.round(2))
            if k in walls and abs(walls[k][-1][1] - y0) < 1e-6:
                walls[k][-1][1] = y1
            else:
                walls.setdefault(k, []).append([y0, y1, n])
    return walls


def name(w, h, d, d0, tilt, res, deep):
    """The kind of a thing from its width, height, depth, where it starts, tilt (m of depth per m of height) and how flat it is."""
    if tilt < -0.45 and res < 0.3 and deep > 0.28 and w > 0.8:
        return "sheet awning"
    if w <= 0.62 and h >= 0.45 and d >= 0.45:
        return "fin" if h > 8 or d < 0.65 and h > 1.8 else "hanging sign"
    if w >= 1.2 and h <= 0.7 and d < 0.5:
        return "slab lip"
    if w >= 1.2 and h <= 1.1 and d >= 0.45 and res < 0.35 and not (h > 0.85 and d < 0.6):
        return "slab canopy"
    if d < 0.6 and h >= 0.6 and w >= 0.7 and h < 5:
        return "sign board"
    if 0.45 <= d <= 2.4 and 1.4 < h < 4 and w >= 0.9 and res < 0.35:
        return "bay"
    return "unexplained"


def stacks(L):
    """Things of like size that stand above each other storey by storey are balconies."""
    for p in L:
        if p["kind"] in ("bay", "slab canopy") and 1.05 < p["y1"] - p["y0"] < 1.95 and 0.6 < p["d1"] < 2.2 and p["u1"] - p["u0"] > 1.1:
            like = [q for q in L if q["n"] @ p["n"] > 0.99 and abs((q["o"] + q["right"] * q["u0"] - p["o"] - p["right"] * p["u0"]) @ p["right"]) < 0.3 and abs(q["d1"] - p["d1"]) < 0.3
                    and abs(q["y1"] - q["y0"] - p["y1"] + p["y0"]) < 0.4 and 2.2 < abs(q["y0"] - p["y0"]) < 12]
            if len(like) >= 2:
                p["stack"] = True
        if p["kind"] == "hanging sign" and sum(q["kind"] == "hanging sign" and q["n"] @ p["n"] > 0.99 and abs((q["o"] + q["right"] * q["u0"] - p["o"] - p["right"] * p["u0"]) @ p["right"]) < 0.3 for q in L) >= 5:
            p["fin"] = True
        if p["kind"] == "sign board" and sum(q["kind"] in ("sign board", "bay") and q["n"] @ p["n"] > 0.99 and abs((q["o"] + q["right"] * q["u0"] - p["o"] - p["right"] * p["u0"]) @ p["right"]) < 0.3 for q in L) >= 3:
            p["bay"] = True                                                    # one on every storey: a screen or bay windows of the tower, not signs
    for p in L:
        if p.pop("stack", False):
            p["kind"] = "balcony"
        for k in ("fin", "bay"):
            if p.pop(k, False):
                p["kind"] = k
    return L


def projections(T, bs, sides, ground):
    """[{kind, o, right, n, u0, u1, y0, y1, d0, d1, tilt}] in front of the walls of the outlines bs = [(y0, y1, outline)].
    ground(x, z): height of the street there."""
    found = []
    inside = lambda p, y, r: any(b0 - 0.02 <= y <= b1 + 0.02 and g.distance(p) < r for b0, b1, g in bs)
    for (ax, az, cx, cz), spans in walls_of(bs, sides).items():
        a, c = np.array([ax, az]), np.array([cx, cz])
        L = float(np.hypot(*(c - a)))
        e = (c - a) / L
        for y0, y1, n in spans:
            o, r, N = np.array([ax, 0.0, az]), np.array([e[0], 0, e[1]]), np.array([n[0], 0, n[1]])
            D = I.depth_map(T, o, r, N, (0, L), (y0, y1), near=5.2, back=-1)
            Z = np.where(np.isfinite(D), D, 0)
            lab, m = segments(Z)
            for q in range(m):
                k = lab == q
                size = k.sum() * ST * ST
                if size < 0.06:
                    continue
                ys, us = np.where(k)
                v0, v1, u0, u1 = y0 + ys.min() * ST, y0 + (ys.max() + 1) * ST, us.min() * ST, (us.max() + 1) * ST
                w, h, z = u1 - u0, v1 - v0, Z[k]
                if h < 0.09 or w < 0.09 or size < 0.45 * w * h:
                    continue
                d = float(np.quantile(z, 0.97))
                t = np.polyfit(ys * ST, z, 1) if h > 0.12 else np.array([0.0, z.mean()])
                res = float(np.std(z - np.polyval(t, ys * ST)))
                mid = o + r * (u0 + u1) / 2
                P = [shapely.Point((mid + N * d * f)[[0, 2]]) for f in (0.35, 0.65, 0.95)]
                ym = (v0 + v1) / 2
                if any(inside(p, ym, 0.1) for p in P):                       # part of the building's own mass
                    continue
                near = min((g.distance(P[2]) for b0, b1, g in bs if b0 - 0.3 <= ym <= b1 + 0.3), default=9)
                if near < 0.6 * d - 0.1:                                       # it hangs on another wall, which stands nearer
                    continue
                V = T.reshape(-1, 3)
                uu, dd = (V - o) @ r, (V - o) @ N
                own = dd[(uu > u0 - 0.08) & (uu < u1 + 0.08) & (V[:, 1] > v0 - 0.08) & (V[:, 1] < v1 + 0.08) & (dd > 0.1) & (dd < d + 0.1)]
                d0 = float(own.min()) if len(own) else 0.0
                kind = name(w, h, d, d0, float(t[0]), res, float(np.ptp(z)))
                at = (mid + N * d)[[0, 2]]
                if v0 < ground(*at) + 0.7 and kind != "sheet awning":          # it stands on the ground: the street storey's own pillars and walls
                    continue
                if kind != "sheet awning" and h < 1.9 and any(abs(v0 - b1) < 0.4 and g.distance(P[1]) < 0.3 for b0, b1, g in bs):
                    kind = "parapet"
                found.append({"kind": kind, "o": o, "right": r, "n": N, "u0": u0, "u1": u1, "y0": v0, "y1": v1, "d0": d0, "d1": d, "tilt": float(t[0]), "z0": float(np.quantile(z, 0.03)), "wall": L})
    return stacks(merge(found))


def merge(L):
    """The same thing seen from two walls in one line, or from two bands of one wall, once."""
    out = []
    for p in sorted(L, key=lambda p: -(p["u1"] - p["u0"]) * (p["y1"] - p["y0"])):
        a = p["o"] + p["right"] * p["u0"], p["o"] + p["right"] * p["u1"]
        twin = None
        for q in out:
            if q["kind"] != p["kind"] or q["n"] @ p["n"] < 0.99:
                continue
            u = sorted(float((x - q["o"]) @ q["right"]) for x in a)
            shift = float((p["o"] - q["o"]) @ q["n"])
            if abs(shift + p["d1"] - q["d1"]) < 0.25 and u[0] < q["u1"] + 0.12 and u[1] > q["u0"] - 0.12 and p["y0"] < q["y1"] + 0.12 and p["y1"] > q["y0"] - 0.12:
                twin = q, u
                break
        if twin:
            q, u = twin
            q["u0"], q["u1"], q["y0"], q["y1"] = min(q["u0"], u[0]), max(q["u1"], u[1]), min(q["y0"], p["y0"]), max(q["y1"], p["y1"])
        else:
            out.append(p)
    return out


def leaning_roofs(T, bs, roof):
    """[(four corners, how far it leans)] of the sheets that lean over a roof: planes of the survey between 6 and 60 degrees, each as one rectangle."""
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    A = np.linalg.norm(N, axis=1) / 2
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    N = N * np.sign(N[:, 1:2] + 1e-9)
    k = (N[:, 1] > 0.5) & (N[:, 1] < 0.9945) & (T[..., 1].min(1) > roof - 0.6) & (A > 0.15)
    S, M, left = T[k], N[k], list(range(int(k.sum())))
    out = []
    while left:
        i = max(left, key=lambda j: np.linalg.norm(np.cross(S[j, 1] - S[j, 0], S[j, 2] - S[j, 0])))
        g = [j for j in left if M[j] @ M[i] > 0.998 and np.abs((S[j] - S[i, 0]) @ M[i]).max() < 0.12]
        left = [j for j in left if j not in g]
        flat = shapely.unary_union([shapely.Polygon(S[j][:, [0, 2]]).buffer(0.02) for j in g])
        for q in B.polys(flat):
            box = q.minimum_rotated_rectangle
            if q.area < 1.5 or q.area < 0.6 * box.area:
                continue
            c = np.array(box.exterior.coords)[:4]
            y = S[i, 0, 1] - ((c - S[i, 0][[0, 2]]) @ M[i][[0, 2]]) / M[i][1]
            if np.ptp(y) > 0.15 and not any((np.array(o[0])[:, [0, 2]].mean(0) - c.mean(0)) @ (np.array(o[0])[:, [0, 2]].mean(0) - c.mean(0)) < 0.25 for o in out):
                out.append((np.stack([c[:, 0], y, c[:, 1]], 1), float(np.ptp(y))))
    return out


def small_on_roof(T, bs):
    """[(kind, centre, size)] of the loose pieces of the survey that stand on a roof: tanks and dishes."""
    P = np.round(T.reshape(-1, 3), 2)
    _, inv = np.unique(P, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    e = np.concatenate([inv[:, [0, 1]], inv[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(inv.max() + 1,) * 2), directed=False)
    out = []
    for q in np.unique(lab[inv[:, 0]]):
        V = T[lab[inv[:, 0]] == q].reshape(-1, 3)
        lo, hi = V.min(0), V.max(0)
        c, s = (lo + hi) / 2, hi - lo
        roof = max((b1 for _, b1, g in bs if g.contains(shapely.Point(c[[0, 2]])) and b1 < hi[1]), default=None)
        if roof is None or lo[1] < roof - 0.7 or max(s[0], s[2]) > 3.2 or min(s) < 0.4 or lo[1] > roof + 1.5:
            continue
        if any(b1 > roof + 0.5 and b0 < hi[1] and g.distance(shapely.Point(c[[0, 2]])) < max(s[0], s[2]) / 2 for b0, b1, g in bs):     # against a wall that goes on up: part of that
            continue
        out.append(("satellite dish" if len(V) / 3 > 90 else "water tank", c * [1, 0, 1] + UP * roof, s, float(hi[1])))
    return out


def railings(row, bs, photo_model):
    """[(a, c, y0, y1)] of the railings on the roofs: pieces of the model with photos that carry a tiny picture of bars."""
    out = []
    for T, _, im in photo_model(row) or []:
        if im is None or max(im.shape[:2]) > 256 or len(T) > 400:
            continue
        N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        L = np.linalg.norm(N, axis=1)
        for t, n, l in zip(T, N, L):
            if l < 0.05 or abs(n[1]) > 0.2 * l or not 0.5 < np.ptp(t[:, 1]) < 2:
                continue
            u = np.array([-n[2], n[0]]) / max(np.hypot(n[0], n[2]), 1e-9)
            s = t[:, [0, 2]] @ u
            a, c = t[int(s.argmin())][[0, 2]], t[int(s.argmax())][[0, 2]]
            y0, y1 = float(t[:, 1].min()), float(t[:, 1].max())
            m = shapely.Point((a + c) / 2)
            if np.hypot(*(c - a)) < 0.6 or not any(abs(y0 - b1) < 1.3 and g.distance(m) < 0.3 for _, b1, g in bs):
                continue
            if not any(min(np.hypot(*(a - p)) + np.hypot(*(c - q)), np.hypot(*(a - q)) + np.hypot(*(c - p))) < 0.4 and abs(y - y0) < 0.2 for p, q, y, _ in out):
                out.append((a, c, y0, y1))
    return out


if __name__ == "__main__":
    import fit_parametric as F
    for r in B.placements.manifest(sys.argv[1])["buildings"]:
        if r["tris"] > F.HEAVY:
            continue
        bid, bs, base, *_ = F.fit(r)
        T = B.load(r)[0].astype(float)
        print("\n" + bid)
        for p in projections(T, bs, F.sides, lambda x, z: base):
            print(f"  {p['kind']:13s} {p['u1'] - p['u0']:5.2f} wide  {p['y0'] - base:6.2f} to {p['y1'] - base:6.2f}  {p['d0']:4.2f} to {p['d1']:4.2f} out  tilt {p['tilt']:5.2f}  facing {np.degrees(np.arctan2(p['n'][0], -p['n'][2])) % 360:3.0f}")
