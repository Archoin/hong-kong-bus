#!/usr/bin/env python3
"""Measure an elevated road and write it down as parameters. No survey triangle leaves this file: build_highway.py sees only the JSON.

  plan      Highways Department Pavement Polygons with LVL > 0: the edges of every carriageway
  shape     Lands Department INFRASTRUCTURE models, cut every 0.5 m across the road's axis: deck, crossfall, soffit, parapets, columns
  ground    stage 1 ground facts, for the feet of columns and ramps

Everything is stored along one axis: s = metres along it, t = metres to its right. A curve is a list of [s, value] knots.

usage: .venv-city/bin/python tools/city/highway/fit_highway.py <site> [--approaches]      reads and rewrites tools/source/city/highways/<site>.json
--approaches measures only the roads on banks that lead to a ramp: "approaches" in the site part, each with a rough line and its ramp.
The file's "site" part (name, window, survey models) is written by hand; "edits" by hand too and is laid over the fit by the builder.
"""
import json
import math
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from scipy.interpolate import CubicSpline
from shapely.affinity import affine_transform
from shapely.geometry import LineString, MultiLineString, Point, box, shape
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).parent)]
import landsd_index as L  # noqa: E402
from alignment import Axis, at, bring, curve, lead, site_axis, ties  # noqa: E402
from cutting import street_over  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402
from placements import DATUM  # noqa: E402

STEP, GRID = 0.5, 0.05          # m between cuts, m between samples across a cut
SLAB = {"lip": 0.4, "web": 1.4, "depth": 0.8}      # m, a deck the survey draws as a sheet about 0.3 m thick: the thinnest the builder makes
WALL = 0.25      # thickness of a wall above its sloped foot, m; two back to back make the 0.5 m barrier of the survey cuts
KNOT = 20.0                     # m between the knots of a height curve: a spline, so no kinks in the grade
CRAWL = 2.0                     # m of room under a ramp below which it is closed by walls
SURVEY = ROOT / "tools/map_source/landsd/extracted"
PROJ = json.loads((ROOT / "assets/map_data/district.json").read_text())["projection"]


def model(sheet, name):
    """A survey model's corners in game metres (x, height, z) and its triangles."""
    path = SURVEY / sheet / "INFRASTRUCTURE" / name / (name + ".gltf")
    g = json.loads(path.read_text())
    m = np.array(g["nodes"][0]["matrix"]).reshape(4, 4).T
    blobs = [(path.parent / b["uri"]).read_bytes() for b in g["buffers"]]

    def get(i):
        a = g["accessors"][i]
        v, w = g["bufferViews"][a["bufferView"]], {"SCALAR": 1, "VEC3": 3}[a["type"]]
        kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
        return np.frombuffer(blobs[v["buffer"]], kind, a["count"] * w, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, w)
    V, F, k = [], [], 0
    for q in (q for me in g["meshes"] for q in me["primitives"]):
        v = get(q["attributes"]["POSITION"])
        V.append(v); F.append(get(q["indices"]).reshape(-1, 3).astype(int) + k); k += len(v)
    W = (m[:3, :3] @ np.vstack(V).astype(float).T).T + m[:3, 3]
    e0, n0 = W[:, 0].mean(), -W[:, 2].mean()
    to = lambda e, n: np.array(L.to_game(*L.hk80_to_wgs84(e, n), PROJ))
    c = to(e0, n0)
    xz = c + (W[:, :1] - e0) / 100 * (to(e0 + 100, n0) - c) + (-W[:, 2:] - n0) / 100 * (to(e0, n0 + 100) - c) + DATUM
    return np.c_[xz[:, 0], W[:, 1], xz[:, 1]], np.vstack(F)


def cut(T, o, n):
    """Segments where the plane through o with normal n meets the triangles T."""
    d = (T - o) @ n
    T, d = T[np.ptp(np.sign(d), axis=1) > 0], d[np.ptp(np.sign(d), axis=1) > 0]
    out = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = d[:, i], d[:, j]
        hit = (a < 0) != (b < 0)
        k = np.where(hit, a / np.where(hit, a - b, 1), 0)[:, None]
        out.append(np.where(hit[:, None], T[:, i] + k * (T[:, j] - T[:, i]), np.nan))
    P = np.stack(out, 1)
    keep = np.isfinite(P[..., 0]).sum(1) == 2
    P = P[keep]
    return P[np.isfinite(P[..., 0])].reshape(-1, 2, 3)


def section(S, axis_point, right, grid):
    """Lowest and highest survey surface over each point of the grid, NaN where there is none."""
    lo, hi = np.full(len(grid), np.nan), np.full(len(grid), np.nan)
    if not len(S):
        return lo, hi
    t = (S[..., [0, 2]] - axis_point) @ right
    for (ta, tb), (ya, yb) in zip(t, S[..., 1]):
        if ta > tb:
            ta, tb, ya, yb = tb, ta, yb, ya
        i, j = np.searchsorted(grid, (ta, tb))
        if j > i:
            y = ya + (grid[i:j] - ta) / max(tb - ta, 1e-9) * (yb - ya)
            lo[i:j], hi[i:j] = np.fmin(lo[i:j], y), np.fmax(hi[i:j], y)
    return lo, hi


def runs(mask):
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2], e[1::2]))


def thin(s, v, tol):
    """Fewest [s, v] knots that keep a measured line within tol."""
    if len(s) < 2:
        return [[round(float(a), 2), round(float(b), 3)] for a, b in zip(s, v)]
    keep, todo = {0, len(s) - 1}, [(0, len(s) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a > 1:
            e = np.abs(v[a + 1:b] - np.interp(s[a + 1:b], s[[a, b]], v[[a, b]]))
            if e.max() > tol:
                k = a + 1 + int(e.argmax()); keep.add(k); todo += [(a, k), (k, b)]
    return [[round(float(s[k]), 2), round(float(v[k]), 3)] for k in sorted(keep)]


def grade(s, v):
    """Height curve: least-squares cubic spline with a knot every KNOT metres, outliers dropped twice. Where the first or last metres could not be measured it runs straight on."""
    seen = np.flatnonzero(np.isfinite(v))
    if s[seen[0]] - s[0] > 1 or s[-1] - s[seen[-1]] > 1:
        a, b = seen[0], seen[-1]
        k, off = grade(s[a:b + 1], v[a:b + 1])
        q, slope = np.array(k), lambda x, d: float(curve(k, x + d) - curve(k, x)) / d
        if s[a] - s[0] > 1:
            k = [[round(float(s[0]), 2), round(q[0, 1] - slope(s[a], 3.0) * float(s[a] - s[0]), 3)]] + k
        if s[-1] - s[b] > 1:
            k = k + [[round(float(s[-1]), 2), round(q[-1, 1] + slope(s[b], -3.0) * float(s[-1] - s[b]), 3)]]
        print("no measured road at the end of a deck, straight on: s %.0f-%.0f and %.0f-%.0f" % (s[0], s[a], s[b], s[-1]))
        return k, off
    v = np.where(np.abs(v - steady(v, 15)) > 0.4, np.nan, v)   # a cut that caught a wall or a gantry: metres off, and one of them bends the whole curve near it
    n = max(1, round((s[-1] - s[0]) / KNOT))
    k = np.linspace(s[0], s[-1], n + 1) if n > 1 else np.array([s[0], (s[0] + s[-1]) / 2, s[-1]])
    basis = lambda q: np.stack([CubicSpline(k, e, bc_type="natural")(q) for e in np.eye(len(k))], 1)
    A, good = basis(s), np.isfinite(v)
    for _ in range(3):
        x = np.linalg.lstsq(np.r_[A[good], 1e-3 * np.eye(len(k))], np.r_[v[good], 1e-3 * np.full(len(k), np.nanmedian(v))], rcond=None)[0]
        r = np.abs(A @ x - v)
        good = np.isfinite(v) & (r < max(0.05, 3 * np.nanmedian(r)))
        for a, b in runs(np.isfinite(v) & ~good):              # an outlier is short; a longer stretch is the road's own shape, and without it the end of the curve would hang free
            if s[b - 1] - s[a] > 3:
                good[a:b] = True
    return [[round(float(a), 2), round(float(b), 3)] for a, b in zip(k, x)], np.abs(A @ x - v)[np.isfinite(v)]


def steady(v, n=9):
    """Running median that ignores gaps."""
    p = np.pad(np.asarray(v, float), n // 2, mode="edge")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.nanmedian(np.lib.stride_tricks.sliding_window_view(p, n), axis=1)


def elevated(levels=(1, 2, 3)):
    """The map's carriageways above street level, in game metres. Where roads cross, the map numbers their levels from below."""
    sx, sz = PROJ["x_m_per_deg"], PROJ["z_m_per_deg"]
    a = [sx, 0, 0, -sz, -PROJ["origin"][0] * sx, PROJ["origin"][1] * sz]
    rows = json.loads((ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson").read_text())["features"]
    return [affine_transform(shape(f["geometry"]), a).buffer(0) for f in rows if (f["properties"]["LVL"] or 0) in levels and f["properties"]["FEAT_TYPE"] == 1]


def carriageways(axis, window, levels):
    """Edges of every elevated carriageway across the axis, as strips that begin and end where the map says so."""
    P = elevated(levels)
    U = unary_union([p for p in P if p.intersects(window)]).buffer(0.05, join_style=2).buffer(-0.05, join_style=2)
    tracks, live = [], []
    for s in axis.stations(STEP):
        o, _, r = axis.frame(s)
        hit = U.intersection(LineString([o - 60 * r, o + 60 * r]))
        now = sorted(sorted(((np.array(g.coords) - o) @ r).tolist()) for g in getattr(hit, "geoms", [hit]) if g.length > 1)
        live = follow(tracks, live, s, now)
    return tracks


def approaches(site, axis, decks):
    """Roads on a bank that lead to a ramp, each drawn as a rough line from the street to the ramp. The map files them with the elevated roads, so the ground tiles leave them out, and the survey has no bridge model of them."""
    P, out = elevated(), []
    for q in site.get("approaches", []):
        line = Axis(q["axis"])
        road = max(P, key=lambda p: p.intersection(LineString(q["axis"])).length)
        rows = []
        for s in np.arange(0, line.length + 0.01, 2.0):
            cut_ = road.intersection(LineString([line.point(s, -12), line.point(s, 12)]))
            for g in getattr(cut_, "geoms", [cut_]):
                if not g.is_empty and g.distance(Point(line.point(s, 0))) < 0.5:
                    t = line.locate(np.array(g.coords))[:, 1]
                    rows.append([float(s), round(float(t.min()), 2), round(float(t.max()), 2)])
        s_, t_ = axis.locate([q["axis"][-1]])[0]
        deck, end = min(((d, e) for d in decks for e in ("from", "to") if not d.get("joint_" + e) and at(d["left"], s_) - 1 < t_ < at(d["right"], s_) + 1), key=lambda v: abs(v[0][v[1]] - s_))
        out.append({"deck": deck["id"], "end": end, "walls": q.get("walls", False), "axis": q["axis"], "left": thin(np.array([r[0] for r in rows]), np.array([r[1] for r in rows]), 0.04), "right": thin(np.array([r[0] for r in rows]), np.array([r[2] for r in rows]), 0.04)})
        print("approach to", deck["id"], end, "%.0f m long, %.1f to %.1f m wide" % (rows[-1][0] - rows[0][0], min(r[2] - r[1] for r in rows), max(r[2] - r[1] for r in rows)))
    return out


def cuts(job):
    """The survey's lowest and highest surface over a run of stations."""
    axis, stations, models, grid = job
    out, T = {}, []
    ends = np.array([axis.point(s, t) for s in stations[:: max(1, len(stations) // 8)] + stations[-1:] for t in (grid[0], grid[-1])])
    lo, hi = ends.min(0) - 1, ends.max(0) + 1
    for t, span in models:
        x = t[:, :, [0, 2]]
        T.append((t[(x.max(1) > lo).all(1) & (x.min(1) < hi).all(1)], span))
    for s in stations:
        o, f, r = axis.frame(s)
        S = [cut(t, np.array([o[0], 0, o[1]]), np.array([f[0], 0, f[1]])) for t, span in T if len(t) and (span is None or span[0] <= s <= span[1])]
        out[s] = section(np.concatenate(S) if S else np.zeros((0, 2, 3)), o, r, grid)
    return out


def carry_on(strips, d):
    """The map stops filing a road as elevated some way before the bridge model reaches the street. The carriageway runs on to there, as far in from the deck's edges as where the map left it."""
    S, l, r = np.array(d["s"]), np.array(d["l"]), np.array(d["r"])
    on = np.zeros(len(S), bool)
    for q in strips:
        m = np.interp(S, q["s"], (np.array(q["l"]) + np.array(q["r"])) / 2)
        on |= (S >= q["s"][0]) & (S <= q["s"][-1]) & (m > l) & (m < r)
    if not on.any():
        return
    for part, end in ((np.flatnonzero(on).max() + 1, 1), (np.flatnonzero(on).min(), 0)):
        gone = S[part:] if end else S[:part]
        if len(gone) < 4 / STEP:
            continue
        s = S[part - 1] if end else S[part]
        for q in strips:
            k = -1 if end else 0
            i = part - 1 if end else part
            if abs(q["s"][k] - s) < 1 and l[i] < (q["l"][k] + q["r"][k]) / 2 < r[i]:
                a, b = q["l"][k] - l[i], q["r"][k] - r[i]
                L, R = ((l[part:] + a).tolist(), (r[part:] + b).tolist()) if end else ((l[:part] + a).tolist(), (r[:part] + b).tolist())
                for key, v in (("s", gone.tolist()), ("l", L), ("r", R)):
                    q[key] = list(q[key]) + v if end else v + list(q[key])
                print("carriageway carried on over the bridge model: s %.0f to %.0f" % (gone[0], gone[-1]))


def own_strips(strips, tracks):
    """A road on a deck of its own: one carriageway, as wide as the map draws it. Over streets the map leaves gaps in it, and where another road joins it draws both as one: there it keeps its distance from the deck's edges."""
    out = []
    for d in tracks:
        S, l, r = np.array(d["s"]), np.array(d["l"]), np.array(d["r"])
        a, b = np.full(len(S), np.nan), np.full(len(S), np.nan)
        for q in strips:
            u, v = (np.interp(S, q["s"], q[k], left=np.nan, right=np.nan) for k in ("l", "r"))
            on = (np.minimum(v, r) - np.maximum(u, l) > 2)
            a, b = np.where(on, np.fmin(a, u), a), np.where(on, np.fmax(b, v), b)
        out_ = []
        for off in (a - l, r - b):
            off = np.where((off > -0.3) & (off < 1.6), off, np.nan)
            ok = np.isfinite(off)
            off = np.interp(S, S[ok], steady(off[ok], 41)) if ok.sum() > 8 else np.full(len(S), 0.5)
            out_.append(np.maximum(off, 0.35))
        out.append({"s": S.tolist(), "l": (l + out_[0]).tolist(), "r": (r - out_[1]).tolist()})
    return out


def on_ground(site, s):
    return any(a <= s <= b for a, b in site.get("ground", []))


def intervals(site, axis, raw, strips, grid):
    """Where there is a deck across each station. The survey says so, with three corrections from the site's file:
    "ground": [[from s, to s], ...]: the map has the road and the survey does not, because it lies on the ground there: as wide as on the map.
    "mouths": [[from s, to s, side], ...]: another road runs into this one. The survey has both as one deck; this one's own edge runs straight across. To null: up to the end of the axis, always as far from it. The edges at its two ends can be given.
    "alone": only the deck under the axis counts.  "span": [from s, to s]: only this stretch of the axis is built."""
    now = {}
    lo, hi = site.get("span", [0, axis.length])
    for s in axis.stations(STEP):
        now[s] = [[grid[a], grid[b - 1]] for a, b in runs(np.isfinite(raw[s][1])) if b - a > 3 / GRID] if lo <= s <= hi else []
        if on_ground(site, s) and lo <= s <= hi:
            edge = [q for q in ((float(np.interp(s, q["s"], q["l"])), float(np.interp(s, q["s"], q["r"]))) for q in strips if q["s"][0] <= s <= q["s"][-1]) if q[0] < 20 and q[1] > -20]
            near = [q for q in edge if q[0] < 1.5 and q[1] > -1.5] if site.get("alone") else edge
            now[s] = [[min(q[0] for q in near) - 0.35, max(q[1] for q in near) + 0.35]] if near and site.get("alone") else [[a - 0.35, b + 0.35] for a, b in near]
            raw[s] = np.full(len(grid), np.nan), np.full(len(grid), np.nan)
    S = np.array(sorted(now))
    for a, b, side, *given in site.get("mouths", []):
        t = 0.0
        key = lambda v: float(S[np.abs(S - v).argmin()])
        own = lambda v: next((q for q in now[key(v)] if q[0] < t < q[1]), None)
        A = own(a) if a is not None else None
        B = own(b) if b is not None else A
        A = A or B
        if given:                                              # the edges at both ends, where neither side of the mouth shows this road alone
            A, B = given[0] or A, given[-1] or B
        if A is None or B is None:
            raise SystemExit("no deck beside the mouth %s" % [a, b, side])
        a_, b_ = S[0] if a is None else a, S[-1] if b is None else b
        for s in S[(S > a_) & (S < b_)]:
            if not lo <= s <= hi:
                continue
            w = (s - a_) / (b_ - a_)
            e = [A[k] + (B[k] - A[k]) * w for k in (0, 1)]
            hit = [q for q in now[s] if min(q[1], e[1]) - max(q[0], e[0]) > 1]
            new = [min([q[0] for q in hit] or [e[0]]), max([q[1] for q in hit] or [e[1]])]
            if side in ("left", "both") or not hit:
                new[0] = e[0]
            if side in ("right", "both") or not hit:
                new[1] = e[1]
            now[s] = [q for q in now[s] if q not in hit] + [new]
            now[s].sort()
    if site.get("alone"):
        now = {s: [q for q in v if q[0] < 0 < q[1]] for s, v in now.items()}
    return now


def settle(site, axis, S, z, l, r, ground):
    """Heights of both edges where none could be measured: on the ground where the road lies on it, else straight from one side of the gap to the other. At an open end they stay open.
    The ground is read well inside the edges, for beside the road it can fall away or rise at once."""
    z, S, l, r = np.array(z, float), np.asarray(S), np.asarray(l), np.asarray(r)
    g = np.full(z.shape, np.nan)
    for i, s in enumerate(S):
        if on_ground(site, s):
            t = np.linspace(l[i] + 1.5, r[i] - 1.5, 9)
            h = ground.height(*np.array([axis.point(s, v) for v in t]).T)
            pair = np.array([(h[b] - h[a]) / (t[b] - t[a]) for a in range(9) for b in range(a + 1, 9)])
            k = float(np.clip(np.nanmedian(pair), -0.07, 0.07)) if np.isfinite(pair).any() else 0.0
            mid = np.nanmedian(h - k * t) if np.isfinite(h).any() else np.nan
            mid = max(mid, min(mid + 0.4, np.nanmax(h - k * t)))      # over the ground's own bumps, too
            g[i] = mid + 0.06 + k * np.array([l[i], r[i]])
    for c in (0, 1):
        if np.isfinite(g[:, c]).any():
            top = np.array([np.nanmax(g[max(0, i - 6):i + 7, c]) if np.isfinite(g[i, c]) else np.nan for i in range(len(g))])
            g[:, c] = np.where(np.isfinite(g[:, c]), np.maximum(steady(g[:, c], 21), steady(top, 7) - 0.15), np.nan)
        z[:, c] = np.where(np.isfinite(z[:, c]), z[:, c], g[:, c])
        ok = np.flatnonzero(np.isfinite(z[:, c]))
        if len(ok):
            z[ok[0]:ok[-1], c] = np.interp(S[ok[0]:ok[-1]], S[ok], z[ok, c])
    return z


def follow(tracks, live, s, now):
    """Carry each track on while exactly one interval overlaps it and only it; else end it and start new ones."""
    over = lambda a, b: min(a[1], b[1]) - max(a[0], b[0]) > 1
    out = []
    for iv in now:
        old = [t for t in live if over(t["iv"], iv)]
        if len(old) == 1 and sum(over(old[0]["iv"], o) for o in now) == 1 and abs((iv[1] - iv[0]) - (old[0]["iv"][1] - old[0]["iv"][0])) < 1.5:
            t = old[0]
        else:
            t = {"s": [], "l": [], "r": []}
            tracks.append(t)
        t["iv"] = iv; t["s"].append(s); t["l"].append(iv[0]); t["r"].append(iv[1])
        out.append(t)
    return out


def meet(ends, blend=12.0):
    """Decks fitted apart end centimetres apart. Where two share an edge at a joint, both take the mean there and return to their own fit within `blend`.
    Edges and lips are read 3 m inside: a joint cut at a slant throws the last cuts off by a metre.
    Heights only where one deck runs into one deck: where decks merge or part they keep their own, and the builder eases from one to the other (Deck.take_over)."""
    joined = set()
    single = sum(k == "to" for _, k in ends) == 1 == sum(k == "from" for _, k in ends)
    for a, ka in ends:
        for b, kb in ends:
            if ka != "to" or kb != "from":
                continue
            for side in ("left", "right"):
                s = a["to"]
                step = abs(at(a[side], s - 3) - at(b[side], s + 3))
                first = min if side == "left" else max        # the outermost walls run on through every joint
                outer = all(d is first((d_ for d_, k_ in ends if k_ == k), key=lambda q: at(q[side], s)) for d, k in ((a, "to"), (b, "from")))
                if step > (3.0 if outer else 1.0):
                    continue
                joined.update({(id(a), side), (id(b), side)})
                (va, ka_), (vb, kb_) = lead(a[side], s, -1), lead(b[side], s, 1)
                for d, away in ((a, -1), (b, 1)):
                    d[side] = bring(d[side], s, away, (va + vb) / 2, (ka_ + kb_) / 2, (d["to"] - d["from"]) / 2)
                for key in ("z_" + side, "lip_" + side) if single else ("lip_" + side,):
                    f = curve if key[0] == "z" else at
                    v = round(float(f(a[key], s - 3 * (key[0] != "z")) + f(b[key], s + 3 * (key[0] != "z"))) / 2, 3)
                    for d, away in ((a, -blend), (b, blend)):
                        if key[0] == "z":                      # a spline: moving its end knot is enough
                            d[key][-1 if away < 0 else 0] = [s, v]
                        else:
                            own = [round(float(at(d[key], s + away)), 3)]
                            keep = [k for k in d[key] if (k[0] < s + away if away < 0 else k[0] > s + away)]
                            d[key] = keep + [[s + away] + own, [s, v]] if away < 0 else [[s, v], [s + away] + own] + keep

    for d, k in ends:                                          # a wall that ends or starts here alone: straight on from where the cuts are whole
        for side in ("left", "right"):
            if (id(d), side) not in joined:
                away = -1 if k == "to" else 1
                d[side] = bring(d[side], d[k], away, *lead(d[side], d[k], away), (d["to"] - d["from"]) / 2)


def smooth(at_, v, tol=0.06):
    """The line of a cast wall or a deck's edge: the calmest curve through what was measured. The survey draws it in short straight pieces and with notches at the feet of sign gantries, which read as a bent or broken wall.
    A cubic spline with as few knots as keep 90 % of the line within tol, never closer than 40 m; a short wall is straight. Cuts far off the line are left out. A ramp's slanted mouth is handled in side_walls."""
    at_ = np.asarray(at_, float)
    s, length = at_ - at_[0], at_[-1] - at_[0]                 # not evenly spaced: cuts can be missing
    even = np.arange(0, length + STEP / 2, STEP)
    v = np.interp(s, even, steady(np.interp(even, s, v), 25))
    close = [False, False]                                     # more knots near an end: a road widens within some 20 m before it parts
    for n in list(range(0, max(1, int(length / 40) + 1))) * 2:
        if n == 0 and not any(close):
            A = np.stack([np.ones(len(s)), s], 1)
        else:
            k = np.linspace(0, length, n + 2)
            k = np.array([q for q in k if not (close[0] and 0 < q < 45 or close[1] and length - 45 < q < length)] + ([12.0, 28.0] if close[0] else []) + ([length - 28, length - 12] if close[1] else []))
            k.sort()
            A = np.stack([CubicSpline(k, e, bc_type="natural")(s) for e in np.eye(len(k))], 1)
        good = np.ones(len(s), bool)
        for _ in range(4):
            fit = A @ np.linalg.lstsq(A[good], v[good], rcond=None)[0]
            off = np.abs(fit - v)
            good = off <= max(0.1, 3 * np.median(off))
            for a, b in runs(~good):                           # a notch is short; a stretch at the very end that lies off the line is the road's own shape
                if (a == 0 or b == len(s)) and s[b - 1] - s[a] > 3:
                    good[a:b] = True
        if np.percentile(off, 90) < tol and max(np.median(off[:12]), np.median(off[-12:])) < 0.12:
            break
        if n == int(length / 40) and length > 90:
            close = [close[0] or bool(np.median(off[:12]) > 0.12), close[1] or bool(np.median(off[-12:]) > 0.12)]
    return fit


def soffit(t, lo):
    """The underside as four corners: outer edge, web foot, web foot, outer edge."""
    ok = np.isfinite(lo)
    t, lo = t[ok], lo[ok]
    if len(t) < 40:
        return None
    k = np.arange(0, len(t), 4)
    best, W = (np.inf, 0, 0), t[-1] - t[0]
    ends = (np.median(lo[1:4]), np.median(lo[-4:-1]))
    ia = [i for i in k if 0.1 < t[i] - t[0] < W * 0.4]
    ib = [i for i in k if 0.1 < t[-1] - t[i] < W * 0.4]
    for i in ia:
        for j in ib:
            e = np.abs(np.interp(t[k], [t[0], t[i], t[j], t[-1]], [ends[0], lo[i], lo[j], ends[1]]) - lo[k]).sum()
            if e < best[0]:
                best = (e, i, j)
    _, i, j = best
    return ends[0], t[i] - t[0], lo[i], t[-1] - t[j], lo[j], ends[1]


def columns(T, decks_at, axis, ground, top, edges):
    """Every column in the survey: place, turn, stem, flared head."""
    flat = lambda y: [p for p in polygonize(unary_union(MultiLineString([q for q in cut(T, np.array([0, y, 0]), np.array([0, 1.0, 0]))[..., [0, 2]].round(3) if np.ptp(q, axis=0).any()])))]

    def size(p, s):
        c = np.array(p.minimum_rotated_rectangle.exterior.coords)
        e = c[1:3] - c[:2]
        n = np.hypot(*e.T)
        _, _, r = axis.frame(s)
        k = int(abs(e[1] @ r) / n[1] > abs(e[0] @ r) / n[0])          # the side that runs across the road
        d = e[k] / n[k] * np.sign(e[k] @ r)
        return n[k], n[1 - k], np.degrees(np.arctan2(d[1], d[0]))
    barrel = lambda p: 0.72 < p.area / p.minimum_rotated_rectangle.area <= 0.85 and len(p.exterior.coords) > 8 and p.area > 0.98 * p.convex_hull.area      # a round or oval column
    g = ground.height(*np.array([axis.point(s, 0) for s in np.arange(0, axis.length, 10)]).T)
    low = 3.77 + 0.25 * max(0, math.floor((np.nanmin(g) - 5) / 0.25))      # uphill the lowest column stands far above the sea
    levels = {y: flat(y) for y in np.arange(low, top, 0.25)}
    found = {}
    for y in sorted(levels):
        for p in levels[y]:
            if 1 < p.area < 14 and (p.area > 0.85 * p.minimum_rotated_rectangle.area or barrel(p)):
                c = p.centroid
                if not any(np.hypot(c.x - a, c.y - b) < 2 for a, b in found):
                    found[c.x, c.y] = (y, p)
    out, C = [], T.reshape(-1, 3)
    for (x, z), (y0, p) in found.items():
        s, t = axis.locate(np.array([[x, z]]))[0]
        if not 1 < s < axis.length - 1:
            continue
        deck = decks_at(s, t)
        if deck is None:
            continue
        w, d, turn = size(p, s)
        round_ = bool(barrel(p))
        if d > 3.2 or w > 4.2:
            continue
        r = np.array([np.cos(np.radians(turn)), np.sin(np.radians(turn))])
        q = C[(np.abs(C[:, [0, 2]] - (x, z)) < 6).all(1)]
        u, v = (q[:, [0, 2]] - (x, z)) @ r, (q[:, [0, 2]] - (x, z)) @ np.array([-r[1], r[0]])
        face = np.abs(np.abs(v) - d / 2) < 0.04               # corners of the two faces that look along the road
        flare = sorted({(round(float(y), 2), round(float(2 * abs(k)), 2)) for y, k in zip(q[face, 1], u[face]) if 2 * abs(k) > w - 0.1 and 2 * abs(k) < 9})
        rings = [(y, k) for y, k in flare if y > ground.height([x], [z])[0] + 1.5]
        most = max((k for _, k in rings), default=w)
        head, start, end = w, None, None
        if most > w + 1:                                       # the head opens in a quarter ellipse from the first ring to the widest one
            head = float(np.median([k for _, k in rings if k > 0.9 * most]))
            start, end = min(y for y, _ in rings), min(y for y, k in rings if k > 0.95 * head)
        g = ground.height([x], [z])[0]
        cls = int(ground.cls([x], [z])[0])
        out.append({"s": round(float(s), 2), "t": round(float(t), 2), "turn": round(float(turn), 1), "stem": [round(float(w), 2), round(float(d), 2)],
                    "head": round(float(head), 2) if start else None, "flare": [start, end] if start else None,
                    "ground": round(float(g), 2), "on": {1: "carriageway", 2: "footway"}.get(cls, "ground"), "deck": deck} | ({"round": True, "head": None, "flare": None} if round_ else {}))
    return clear_of_roads(sorted(out, key=lambda c: (c["s"], c["t"])), axis, ground, edges)


def clear_of_roads(cols, axis, ground, edges):
    """No column stands in a street. Where the survey and the game's street map disagree by a few metres, the column moves across to the nearest place beside the road that is still under its deck; where another one stands close by it is a fragment of that one, or not needed. Its head stays under the deck too."""
    kept = []
    for c in cols:
        half = np.arange(-c["stem"][0] / 2, c["stem"][0] / 2 + 0.01, 0.25)
        l, r = edges(c["deck"], c["s"])
        in_road = lambda t: (ground.cls(*np.array([axis.point(c["s"] + a, t + h) for h in half for a in (-1, 0, 1)]).T) == 1).any()
        if not c["head"] and not l < c["t"] + half[0] < c["t"] + half[-1] < r:      # the survey's deck is wider there than this road alone
            if r - l < half[-1] - half[0] + 1 or not l - 1.5 < c["t"] < r + 1.5:
                print("column of another road left out: s %.0f" % c["s"])
                continue
            c["t"] = round(float(np.clip(c["t"], l - half[0] + 0.3, r - half[-1] - 0.3)), 2)
        if c["head"] and not l - 0.1 < c["t"] - c["head"] / 2 < c["t"] + c["head"] / 2 < r + 0.1:
            t = float(np.clip(c["t"], l + c["head"] / 2, r - c["head"] / 2))
            if c["head"] > r - l or in_road(t):                # a lopsided head: a plain stem just under the edge
                t = float(np.clip(c["t"], l - half[0] + 0.3, r - half[-1] - 0.3))
                c["head"] = c["flare"] = None
            print("column under the deck's edge moved in: s %.0f, %.1f m%s" % (c["s"], t - c["t"], "" if c["head"] else ", plain stem"))
            c["t"] = round(t, 2)
        if c["on"] == "carriageway":
            if any(o is not c and o["deck"] == c["deck"] and abs(o["s"] - c["s"]) < 12 and abs(o["t"] - c["t"]) < 4 and o["stem"][0] * o["stem"][1] > c["stem"][0] * c["stem"][1] for o in cols):
                print("column in a street left out, another stands beside it: s %.0f" % c["s"])
                continue
            free = [d for d in np.arange(-6, 6.01, 0.25) if l + 1.5 < c["t"] + d + half[0] and c["t"] + d + half[-1] < r - 1.5
                    and not in_road(c["t"] + d)]
            if not free:
                print("column in a street left out, no room beside the road: s %.0f" % c["s"])
                continue
            d = min(free, key=abs)
            print("column moved out of a street: s %.0f, %.1f m across" % (c["s"], d))
            c["t"], c["on"], c["moved"] = round(c["t"] + float(d), 2), "ground", round(float(d), 2)
            c["ground"] = round(float(ground.height(*np.array(axis.point(c["s"], c["t"])).reshape(2, 1))[0]), 2)
        kept.append(c)
    return kept


def side_walls(E, S, d, R, raw, grid):
    """Where each side wall starts, whether it has a sloped foot, and the deck's edge beside a slanted ramp mouth.
    A wall stands in one straight line with its own continuation: it never turns to follow the mouth."""
    E["wall_from"], E["foot"] = [None, None], [0, 0]
    for k, side in enumerate(("left", "right")):
        edge, sign = np.array(d["l" if k == 0 else "r"]), 1 if k == 0 else -1
        H, foot = [], []
        for s, e, zl, zr, l, r_ in zip(S, edge, R[:, 0], R[:, 1], d["l"], d["r"]):
            m = (np.abs(grid - e - sign * 0.45) < 0.6)
            h = raw[s][1][m] - np.interp(grid[m], [l, r_], [zl, zr])
            h = h[(h > -0.5) & (h < 1.6)]
            H.append(h.max() if len(h) else np.nan); foot.append(((h > 0.15) & (h < 0.6)).sum() * GRID)
        H = steady(H, 9)
        E["foot"][k] = int(np.nanmedian(foot) > 0.12)
        low = np.flatnonzero(~(H[:int(60 / STEP)] > 0.3))      # below that it is a kerb
        w = float(S[low.max() + 1]) if len(low) and low.max() + 1 < len(S) else None
        if w is None or w - S[0] < 6:
            continue
        for _ in range(3):                                     # past the rounded corner, where the edge runs in line with the wall beyond
            far = (S >= w + 2) & (S <= w + 27)
            if far.sum() < 12:                                 # the deck ends before its wall gets anywhere: the edge itself
                break
            line = np.polyval(np.polyfit(S[far], edge[far], 1), S)
            off = np.flatnonzero((np.abs(edge - line) > 0.15) & (S < w + 10))
            w = float(S[off.max() + 1]) if len(off) else w
        if far.sum() < 12:
            continue
        mouth = (S < w) & (sign * (edge - line) > 0.3)
        if mouth.sum() < 6:                                    # no slanted mouth: the wall starts with the deck
            continue
        cut = np.polyval(np.polyfit(S[mouth][:-3], edge[mouth][:-3], 1), S)
        good = S >= w + 3                                      # the last of the rounded corner stays out of the wall's line
        ahead = np.r_[np.zeros((~good).sum()), smooth(S[good], edge[good])]
        i = int(np.argmax(good))
        ahead[:i] = ahead[i] + (S[:i] - S[i]) * (ahead[i + 10] - ahead[i]) / (S[i + 10] - S[i])
        over = np.flatnonzero(sign * (cut - ahead) > 0)       # where its line meets the mouth
        if not len(over) or over.max() + 1 >= len(S) or good.sum() < 24:
            continue
        w = float(S[over.max() + 1])
        E["wall_from"][k] = w
        E[side] = thin(S, np.where(S < w, cut, ahead), 0.004)
        print("side wall starts late: %s side of the deck from s %.0f, at s %.1f" % (side, S[0], w))


def inner_walls(E, decks, raw, grid):
    """Where two decks run into one, the walls between them do not stop: they run on, closing in on each other, until they touch and stand back to back as one barrier, or end in a shared nose.
    Follows the two road-side faces from the ends of the walls before the joint. Lines are the faces above the sloped foot."""
    out = []
    if not E.get("joint_from"):
        return out
    s0 = E["from"]
    before = sorted((p for p in decks if p.get("joint_to") and abs(p["to"] - s0) < 0.1 and at(E["left"], s0) - 1 < (at(p["left"], s0) + at(p["right"], s0)) / 2 < at(E["right"], s0) + 1), key=lambda p: at(p["left"], s0))
    for a, b in zip(before, before[1:]):
        start = np.array([float(at(a["right"], s0)) - WALL, float(at(b["left"], s0)) + WALL])
        last, S, V, top = start.copy(), [], [], []
        for s in sorted(q for q in raw if s0 + 1 < q < E["to"]):
            l, r = at(E["left"], s), at(E["right"], s)
            h = raw[s][1] - np.interp(grid, [l, r], [curve(E["z_left"], s), curve(E["z_right"], s)])
            found = [(grid[i], grid[j - 1], np.median(h[i:j])) for i, j in runs((h > 0.6) & (h < 1.6) & (grid > l + 0.6) & (grid < r - 0.6)) if 0.15 < (j - i) * GRID < 2.5]
            v = [np.nan, np.nan]
            for k in (0, 1):
                near = min(found, key=lambda f: abs(f[k] - last[k]), default=None)
                if near and abs(near[k] - last[k]) < 0.45:
                    v[k] = last[k] = near[k]; top.append(near[2])
            if np.isfinite(v).all():
                S.append(s); V.append(v)
            elif S and s - S[-1] > 6:                         # a gantry leg can hide a wall for a few metres
                break
        if len(S) < 6 / STEP:
            continue
        S, V = np.array(S), np.array(V)
        q = {"from": s0, "to": E["to"] if E["to"] - S[-1] < 4 else float(S[-1]), "height": round(float(np.median(top)), 2)}
        q["height"] = 1.0 if abs(q["height"] - 1.0) <= 0.35 else q["height"]      # the same cast wall as before the joint; the survey reads it low where the road beside it is banked
        full = np.arange(s0, S[-1] + STEP / 2, STEP)
        for k, side in enumerate(("left", "right")):
            v = smooth(full, np.interp(full, S, V[:, k]))
            v = v + (start[k] - v[0]) * np.clip(1 - (full - s0) / 30, 0, 1)      # exactly on from the wall before it
            q[side] = thin(full, v, 0.004)
            q[side][-1][0] = q["to"]
        out.append(q)
    return out


def main():
    file = ROOT / "tools/source/city/highways" / (sys.argv[1] + ".json")
    spec = json.loads(file.read_text())
    site = spec["site"]
    if "--approaches" in sys.argv:
        spec["fit"]["approaches"] = approaches(site, site_axis(sys.argv[1], spec), spec["fit"]["decks"])
        file.write_text(json.dumps(spec, indent=1) + "\n")
        return
    axis = site_axis(sys.argv[1], spec)
    levels = site.get("levels", [1])
    joints = [s for a, s, b, u, _ in ties() for s in ([s] if a == sys.argv[1] else [u] if b == sys.argv[1] else [])]      # where another site takes over
    window = LineString([axis.frame(s)[0] for s in axis.stations(5)]).buffer(60)
    models = []                                                # [sheet, model] or [sheet, model, [from s, to s]]: a model that also carries another road counts only there
    for sheet, name, *span in site["survey"]:
        V, F = model(sheet, name)
        T = V[F]
        if site.get("heights"):                                # [[s, lowest, highest], ...]: a model can hold another road above or below this one
            h = np.array(site["heights"], float)
            s = axis.locate(T.mean(1)[:, [0, 2]])[:, 0]
            T = T[(T[..., 1].max(1) > np.interp(s, h[:, 0], h[:, 1])) & (T[..., 1].max(1) < np.interp(s, h[:, 0], h[:, 2]))]
        models.append((T, span[0] if span else None))
    T = np.concatenate([t for t, _ in models] or [np.zeros((0, 3, 3))])
    ground = GroundFacts()
    strips = carriageways(axis, window, levels)

    grid = np.arange(-45, 45, GRID)
    tracks, live, raw = [], [], {}
    all_ = axis.stations(STEP)
    with ProcessPoolExecutor() as pool:
        for part in pool.map(cuts, [(axis, all_[i:i + 60], models, grid) for i in range(0, len(all_), 60)]):
            raw.update(part)
    decks_at = intervals(site, axis, raw, strips, grid)
    for s in all_:
        live = follow(tracks, live, s, decks_at[s])
    tracks = [d for d in tracks if len(d["s"]) >= 3 / STEP]
    for d in sorted(tracks, key=lambda d: d["s"][0]):          # the same deck again after a cut or two where it touched its neighbour
        for e in tracks:
            if e is not d and e["s"] and 0 < d["s"][0] - e["s"][-1] <= 14 and abs(d["l"][0] - e["l"][-1]) < 0.9 and abs(d["r"][0] - e["r"][-1]) < 0.9:
                for k in "slr":
                    e[k] += d[k]
                d["s"] = []; break
    tracks = [d for d in tracks if d["s"]]
    decks, errors = [], {"height": [], "edge": []}
    if site.get("alone"):
        for d in tracks:                                       # one road, one deck: a few cuts that catch something beside it do not end it
            if d is not tracks[0]:
                for k in "slr":
                    tracks[0][k] += d[k]
        tracks = tracks[:1]
        i = np.argsort(tracks[0]["s"], kind="stable")
        for k in "slr":
            tracks[0][k] = np.array(tracks[0][k])[i].tolist()
        full = np.arange(tracks[0]["s"][0], tracks[0]["s"][-1] + STEP / 2, STEP)
        tracks[0] = {k: np.interp(full, tracks[0]["s"], tracks[0][k]).tolist() if k != "s" else full.tolist() for k in "slr"}
        for s in tracks[0]["s"]:
            raw.setdefault(s, (np.full(len(grid), np.nan), np.full(len(grid), np.nan)))
        strips = own_strips(strips, tracks)
    else:
        for d in tracks:
            carry_on(strips, d)
    for d in tracks:
        if len(d["s"]) < 8 / STEP:
            continue
        S, rows, sheets = np.array(d["s"]), [], []
        for s, l, r_ in zip(d["s"], d["l"], d["r"]):
            lo, hi = raw[s]
            i, j = np.searchsorted(grid, (l - GRID / 2, r_ + GRID / 2))
            t, a, b = grid[i:j], lo[i:j], hi[i:j]
            in_ = np.zeros(len(t), bool)                      # road surface: inside a carriageway of the official map, away from its edges
            for q in strips:
                if q["s"][0] <= s <= q["s"][-1]:
                    in_ |= (t > np.interp(s, q["s"], q["l"]) + 0.8) & (t < np.interp(s, q["s"], q["r"]) - 0.8)
            if in_.sum() < 20 or not np.isfinite(b[in_]).sum() >= 20:
                rows.append([np.nan] * 12); continue
            in_ &= np.isfinite(b)
            k = np.polyfit(t[in_], b[in_], 1)
            for _ in range(2):
                e = np.abs(np.polyval(k, t) - b)
                k = np.polyfit(t[in_ & (e < 0.08)], b[in_ & (e < 0.08)], 1) if (in_ & (e < 0.08)).sum() > 10 else k
            zl, zr = np.polyval(k, [l, r_])
            wall = lambda q: np.nanmedian(q)
            pl, pr = wall(b[1:5]) - zl, wall(b[-5:-1]) - zr
            o, _, r = axis.frame(s)
            g = ground.height(*(o + r * ((l + r_) / 2)).reshape(2, 1))[0]
            u = soffit(t, a)
            solid = float(np.nanmedian(a) < g + 1.2) if np.isfinite(g) else 0.0
            if u is None:
                rows.append([zl, zr, pl, pr] + [np.nan] * 6 + [solid, g]); continue
            if in_.any() and 0.1 < np.nanmedian((b - a)[in_]) < 0.5 and np.nanmedian(a[in_]) > g + 2:
                sheets.append(s)                              # the survey draws this deck as a thin sheet high above the ground: it is a slab
            deep = max(np.polyval(k, l + u[1]) - u[2], np.polyval(k, r_ - u[3]) - u[4])
            if deep > 3.2:                                    # the cut runs through a column or a solid ramp: no soffit here
                rows.append([zl, zr, pl, pr] + [np.nan] * 6 + [solid, g]); continue
            rows.append([zl, zr, pl, pr, zl - u[0], u[1], np.polyval(k, l + u[1]) - u[2], u[3], np.polyval(k, r_ - u[3]) - u[4], zr - u[5], solid, g])
        R = np.array(rows, float)
        R[:, :2] = settle(site, axis, S, R[:, :2], d["l"], d["r"], ground)
        flat = np.array([on_ground(site, s) for s in S])
        R[flat, 10] = 1.0
        if np.isfinite(R[:, 0]).sum() < 8:
            continue
        E = {"from": float(S[0]), "to": float(S[-1])}
        for end, x in (("from", S - S[0]), ("to", S[-1] - S)) if site.get("alone") else ():      # the survey can stop just short of the street: the last metres of the ramp are led down to it
            if end in site.get("onto", {}) or any(abs(E[end] - q) < 6 for q in joints):
                continue
            g = np.median(ground.height(*np.array([axis.point(E[end], t) for t in np.linspace(d["l"][0 if end == "from" else -1], d["r"][0 if end == "from" else -1], 9)]).T))
            near = np.flatnonzero(x < 3)
            over = float(np.nanmedian(R[near, :2]) - g) if np.isfinite(R[near, :2]).any() else 0.0
            if 0.12 < over < 1.6:
                R[:, :2] -= ((over - 0.06) * np.clip(1 - x / max(20, 30 * over), 0, 1))[:, None]
                print("led down to the street: %s, %.2f m" % (end, over))
                R[x < 8, 10] = 1.0
        for key, col in (("z_left", 0), ("z_right", 1)):
            E[key], e = grade(S, R[:, col]); errors["height"] += e.tolist()
        for key, col in (("left", d["l"]), ("right", d["r"])):
            E[key] = thin(S, smooth(S, col), 0.004)
        if site.get("alone"):
            E["wall_from"], E["foot"] = [None, None], [1, 1]
        else:
            side_walls(E, S, d, R, raw, grid)
        E["parapet"] = [round(float(np.nanmedian(R[:, 2])), 2), round(float(np.nanmedian(R[:, 3])), 2)]
        for key, col in (("lip_left", 4), ("web_left", 5), ("depth_left", 6), ("web_right", 7), ("depth_right", 8), ("lip_right", 9)):
            thin_ = ~(np.fmin(R[:, 6], R[:, 8]) > 0.5)         # no deck is thinner than that: the cut met a bank or a joint, not the underside
            v = steady(np.where(thin_, np.nan, R[:, col]), 41)
            if len(sheets) > 6 / STEP:
                v = np.where(np.isin(S, sheets), SLAB[key.split("_")[0]], v)
            ok = np.isfinite(v)
            E[key] = thin(S[ok], v[ok], 0.12) if ok.any() else None
        gap = []                                               # raised median between two carriageways on one deck
        for s, l, r_, zl, zr in zip(d["s"], d["l"], d["r"], R[:, 0], R[:, 1]):
            on = sorted((np.interp(s, q["s"], q["l"]), np.interp(s, q["s"], q["r"])) for q in strips if q["s"][0] <= s <= q["s"][-1] and l < np.interp(s, q["s"], q["l"]) + 1 and np.interp(s, q["s"], q["r"]) - 1 < r_)
            for a, b in zip(on, on[1:]):
                if b[0] - a[1] > 0.3:
                    m = (a[1] + b[0]) / 2
                    gap.append(np.interp(m, grid, raw[s][1]) - np.interp(m, [l, r_], [zl, zr]))
        E["median"] = round(float(np.nanmedian(gap)), 2) if len(gap) > 10 else None
        E["solid"] = [[float(S[a]), float(S[b - 1])] for a, b in runs(steady(R[:, 10], 9) > 0.5) if b - a > 6 / STEP]
        low = R[:, 0] - R[:, 6] - R[:, 11] if np.isfinite(R[:, 6]).any() else np.full(len(S), 9.0)
        for end in (S[0], S[-1]):                              # a ramp stands on walls down to the street until there is room under it: up to 2 m
            near = [q for q in E["solid"] if abs(q[0] - end) < 10 or abs(q[1] - end) < 10]
            if near and len(S) > 60 / STEP:
                far = np.flatnonzero(~(steady(np.where(np.isfinite(low), low, 0), 9) < CRAWL))
                if len(far):
                    E["solid"].append([float(end), float(S[far[0]])] if end == S[0] else [float(S[far[-1]]), float(end)])
        for end, k in (("from", 0), ("to", -1)):               # an end that lies level with the street stands on it, even where the bank falls away at once
            if end not in site.get("onto", {}) and not any(abs(E[end] - q) < 6 for q in joints):
                g = [float(ground.height(*np.array(axis.point(E[end], t)).reshape(2, 1))[0]) for t in np.linspace(d["l"][k], d["r"][k], 5)]
                z = [float(curve(E[key], E[end])) for key in ("z_left", "z_right")]
                if abs(np.nanmedian(np.array(g) - np.linspace(*z, 5))) < 1.0:
                    E["solid"].append([E["from"], E["from"] + 6] if k == 0 else [E["to"] - 6, E["to"]])
        E["solid"] = [list(q.bounds[::2]) for q in getattr(unary_union([box(a, 0, max(b, a + 0.1), 1) for a, b in E["solid"]]), "geoms", [unary_union([box(a, 0, max(b, a + 0.1), 1) for a, b in E["solid"]])]) if not q.is_empty]
        E["solid"] = [[E["from"] if a - E["from"] < 10 else a, E["to"] if E["to"] - b < 10 else b] for a, b in E["solid"]]
        for q in strips:                                       # official map against survey: carriageway edge to deck edge
            for side, edge in (("l", "l"), ("r", "r")):
                for s, v in zip(q["s"], q[side]):
                    if S[0] <= s <= S[-1]:
                        errors["edge"].append(min((abs(np.interp(s, S, d[e]) - v) for e in ("l", "r"))))
        decks.append(E)
    for d in decks:                                             # no cut shows the underside (columns or banks all along): the other side's, or a plain 1.5 m deep deck
        for k, usual in (("lip", 0.6), ("web", 1.5), ("depth", 1.5)):
            l, r = k + "_left", k + "_right"
            if not d[l] and not d[r]:
                d["unseen"] = True
                print("no underside in the survey, usual %s: deck s %.0f to %.0f" % (k, d["from"], d["to"]))
            d[l] = d[l] or d[r] or [[d["from"], usual], [d["to"], usual]]
            d[r] = d[r] or d[l]
    for d in decks:                                             # at a cross-section shared with another site a deck ends or begins exactly there
        for k in ("from", "to"):
            for s in joints:
                if abs(d[k] - s) < 6:
                    d[k], d["joint_" + k] = round(s, 2), True
                    for v in d.values():                       # its lines reach that far
                        if isinstance(v, list) and v and isinstance(v[0], list) and len(v[0]) == 2 and v is not d["solid"] and abs(v[0 if k == "from" else -1][0] - s) < 6:
                            v[0 if k == "from" else -1][0] = round(s, 2)
    for q in site.get("approaches", []):                        # a ramp ends where the road on the bank takes over, even if its model runs on level with the street
        s, t = axis.locate([q["axis"][-1]])[0]
        for d in decks:
            if 0 < d["to"] - s < 30 and at(d["left"], s) < t < at(d["right"], s) and d["to"] - s < s - d["from"]:
                d["to"] = min(d["to"], round(float(s), 1))
                d["solid"] = [[a, min(b, d["to"])] for a, b in d["solid"] if a < d["to"]]
    ends = sorted((d[k], i, k) for i, d in enumerate(decks) for k in ("from", "to"))
    groups = [[ends[0]]]                                        # decks that take over from one another share one joint
    for e in ends[1:]:
        groups[-1].append(e) if e[0] - groups[-1][-1][0] < 4 else groups.append([e])
    for g in groups:
        if {k for _, _, k in g} == {"from", "to"}:
            fixed = [s for s in joints if abs(s - g[0][0]) < 6]
            for _, i, k in g:
                decks[i][k], decks[i]["joint_" + k] = round(fixed[0], 2) if fixed else round((g[0][0] + g[-1][0]) / 2, 1), True
    for d in decks:                                             # the usual 1.0 m parapet (HyD Structures Design Manual table 11.5) where the survey is within its own tolerance
        d["parapet"] = [1.0 if abs(h - 1.0) <= 0.15 or not h > 0.5 else h for h in d["parapet"]]      # or shows none at all: no road stands this high without
    for g in groups:
        if {k for _, _, k in g} == {"from", "to"}:
            meet([(decks[i], k) for _, i, k in g])
    away = [axis.locate([p])[0] for p in site.get("leaves", [])]      # arms that are built along another site's axis, each by one point on it
    decks = [d for d in decks if not any(d["from"] <= s <= d["to"] and at(d["left"], s) < t < at(d["right"], s) for s, t in away)]
    for i, d in enumerate(decks):
        d["id"] = "D%d" % (i + 1)
    for d in decks:
        d["inner"] = inner_walls(d, decks, raw, grid)
        if d["inner"]:
            d["median"] = None
        for q in d["inner"]:
            print("walls run on: %s s %.0f to %.0f, %.2f m high, backs %.2f m apart at first, %.2f m at the end" % (d["id"], q["from"], q["to"], q["height"], q["right"][0][1] - q["left"][0][1] - 2 * WALL, q["right"][-1][1] - q["left"][-1][1] - 2 * WALL))
    inside = lambda s, t: next((d["id"] for d in decks if d["from"] - 1 <= s <= d["to"] + 1 and at(d["left"], s) - 0.5 < t < at(d["right"], s) + 0.5), None)
    kept = []
    for q in strips:
        S = np.array(q["s"])
        on = np.array([inside(s, (a + b) / 2) is not None for s, a, b in zip(q["s"], q["l"], q["r"])])
        for a, b in runs(on):
            if b - a > 4 / STEP:
                kept.append({"from": float(S[a]), "to": float(S[b - 1]), "left": thin(S[a:b], np.array(q["l"][a:b]), 0.04), "right": thin(S[a:b], np.array(q["r"][a:b]), 0.04)})
        if (~on).sum() > 8 / STEP:
            print("map only, no survey deck under it: s %.0f to %.0f, t about %.0f" % (S[~on][0], S[~on][-1], np.median(np.array(q["l"])[~on])))
    for q in kept:                                              # and so do their carriageways
        for k, other in (("from", "to"), ("to", "from")):
            near = [e[k] for e in decks if abs(e[k] - q[k]) < 6] or [e[other] for e in kept if e is not q and abs(e[other] - q[k]) < 4]
            if near:
                q["_" + k] = near[0] if any(e[k] == near[0] for e in decks) else round((near[0] + q[k]) / 2, 1)
    for q in kept:
        for k in ("from", "to"):
            q[k] = q.pop("_" + k, q[k])
    cols = columns(T, inside, axis, ground, max(z for d in decks for k in ("z_left", "z_right") for _, z in d[k]),
                   lambda i, s: next((float(at(d["left"], s)), float(at(d["right"], s))) for d in decks if d["id"] == i))
    for d in decks:                                             # no underside in the survey, but the heads of the columns carry the deck: it is no thicker than from there up to the road, 0.8 m at least
        tops = [float(curve(d["z_left"], c["s"]) + curve(d["z_right"], c["s"])) / 2 - c["flare"][1] for c in cols if c["flare"] and c["deck"] == d["id"]]
        if d.pop("unseen", False) and tops:
            d["depth_left"] = d["depth_right"] = [[v, round(float(np.clip(max(tops), 0.8, 1.5)), 2)] for v in (d["from"], d["to"])]
    spec["fit"] = {"decks": decks, "carriageways": kept, "columns": cols, "approaches": approaches(site, axis, decks)}
    if site.get("covered"):
        spec["fit"]["covered"] = {"street": street_over(site["covered"], elevated)}
    h, e = np.array(errors["height"]), np.array(errors["edge"])
    spec["fit"]["measured"] = {"cuts": len(axis.stations(STEP)), "height_mean_m": round(float(h.mean()), 3), "height_p95_m": round(float(np.percentile(h, 95)), 3)}
    file.write_text(json.dumps(spec, indent=1) + "\n")
    print("%d decks, %d carriageways, %d columns; height curve against survey: mean %.3f m, p95 %.3f m" % (len(decks), len(kept), len(cols), h.mean(), np.percentile(h, 95)))
    for d in decks:
        print(d["id"], "s %.0f-%.0f" % (d["from"], d["to"]), "parapet", d["parapet"], "solid", d["solid"], "knots", sum(len(d[k] or []) for k in d if isinstance(d[k], list)))
    for d in decks:
        for q in np.arange(np.ceil(d["from"] / 40) * 40, d["to"], 40):
            print(d["id"], int(q), "edges %.2f %.2f z %.2f %.2f" % tuple(f(d[k], q) for k, f in (("left", at), ("right", at), ("z_left", curve), ("z_right", curve))),
                  " ".join("%s %.2f" % (k, at(d[k], q)) for k in ("lip_left", "web_left", "depth_left", "web_right", "depth_right", "lip_right") if d[k]))
    for c in cols:
        print(*c.values())


if __name__ == "__main__":
    main()
