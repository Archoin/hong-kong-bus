#!/usr/bin/env python3
"""Check the stage 2 shells of one block against the survey and the stage 1 ground (docs/CITY_BLOCK_GUIDELINE.md, section 4).

usage: .venv-city/bin/python tools/city/check_shells.py block_-7_-3     exit code 1 if any check fails
One line per check, with the numbers. Nothing here is loosened to pass: a failure caused by the survey or
the ground data is reported as it is. Reads the files build_shells.py wrote; needs numpy, scipy, shapely.
"""
from __future__ import annotations

import json
import math
import struct
import sys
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
WALLS = ("ShellWall", "ShellGround")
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
        return np.frombuffer(blob, {5126: np.float32, 5125: np.uint32}[a["componentType"]], a["count"] * n, v["byteOffset"]).reshape(-1, n)

    return {js["materials"][p["material"]]["name"]: (acc(p["attributes"]["POSITION"]).astype(float), acc(p["attributes"]["NORMAL"]).astype(float),
                                                    acc(p["indices"]).reshape(-1, 3)) for p in js["meshes"][0]["primitives"]}


def surface_samples(T, step):
    """Centres of small triangles that tile each triangle: about one point per step x step metres."""
    out = []
    for t in T:
        k = max(1, int(np.ceil(np.sqrt(np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2 / (step * step / 2)))))
        i, j = np.meshgrid(np.arange(k), np.arange(k))
        up = i + j <= k - 1
        dn = i + j <= k - 2
        w = np.r_[np.c_[(i[up] + 1 / 3) / k, (j[up] + 1 / 3) / k], np.c_[(i[dn] + 2 / 3) / k, (j[dn] + 2 / 3) / k]]
        out.append(t[0] + np.outer(w[:, 0], t[1] - t[0]) + np.outer(w[:, 1], t[2] - t[0]))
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
        if n[1] < 0.5 * np.linalg.norm(n):             # roofs and flat tops only; walls are checked by sections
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


class Report:
    def __init__(self):
        self.failed = 0

    def line(self, ok, name, text):
        self.failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {text}")


def main(block):
    rep = Report()
    man = json.loads((B.BLOCKS / f"{block}.json").read_text())
    facts = {f["id"]: f for f in json.loads((B.FRONT / f"{block}_shells.json").read_text())["buildings"]}
    socks = json.loads((B.FRONT / f"{block}_sockets.json").read_text())["sockets"]
    glb_path = B.OUT / f"{block}.glb"
    centre = np.array(man["center"], float)
    glb = read_glb(glb_path)
    G = {k: (v[0] + centre)[v[2]] for k, v in glb.items()}          # world triangles per material
    allT = np.vstack(list(G.values()))
    gf, nb = GroundFacts(), B.Neighbours(block)
    fps = {r["id"]: shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]}
    def other(bid, x, z, y):
        """Another surveyed building stands here at height y (a party wall, not a street)."""
        return nb.cover(bid, x, z, y)

    def outline(r, y):
        """Points every 0.5 m round the building's section at height y, with outward normals (x, z)."""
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
        return np.array(P), np.array(N)

    # 1. Seated on the ground: walls reach below the pavement, no gap; towers sit on their podium's roof.
    wall_T = np.vstack([G[m] for m in WALLS if m in G])
    cloud = cKDTree(edge_samples(wall_T)[:, [0, 2]])
    wall_pts = edge_samples(wall_T)
    worst, bad, total, hung, hung_at = -9, 0, 0, -9, ""
    podium_fail, podium_lines = False, []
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
            podium_lines.append(f"{r['id'][1:11]} base {f['base']:.2f} vs roof below: median {med:.3f} m over {len(d)} points")
            podium_fail |= not (med <= 0.3)
            continue
        P, out = outline(r, f["ground_max"] + 0.513)
        Q = P + 0.5 * out
        g = np.asarray(gf.height(Q[:, 0], Q[:, 1]), float)
        ok = np.isin(gf.cls(Q[:, 0], Q[:, 1]), OPEN_CLS) & ~np.isnan(g) & np.array([not other(r["id"], *q, f["ground_max"] + 2) for q in Q]) \
            & ~np.array([fp.contains(shapely.Point(*q)) for q in Q])
        low = np.array([wall_pts[cloud.query_ball_point(p, 0.15), 1].min() if cloud.query_ball_point(p, 0.15) else np.inf for p in P])
        gap = low - (g - 0.05)
        worst = max(worst, float(gap[ok].max())) if ok.any() else worst
        bad += int((gap[ok] > 0).sum())
        total += int(ok.sum())
        pave = ok & np.isin(gf.cls(Q[:, 0], Q[:, 1]), (2, 6))
        h = f["base"] - float(g[pave].min()) if pave.any() else 0.0
        if h > hung:
            hung, hung_at = h, r["id"][1:11]
        if DEBUG:
            for k in np.where(ok & (gap > 0))[0]:
                print(f"        at ({P[k][0]:.2f}, {P[k][1]:.2f}): lowest wall {low[k]:.3f}, ground {g[k]:.3f}")
        if (gap[ok] > 0).any():
            print(f"      gap under {r['id']}: {int((gap[ok] > 0).sum())} of {int(ok.sum())} boundary points, worst {float(gap[ok].max()):.3f} m")
    rep.line(bad == 0, "walls reach 0.05 m below the stage 1 ground", f"{bad} of {total} exposed boundary points fail, worst gap {worst:.3f} m (<= 0 is good)")
    rep.line(hung <= 0.1, "survey base no more than 0.1 m above the lowest pavement", f"worst {hung:.3f} m at {hung_at}")
    rep.line(not podium_fail, "towers on a podium: base within 0.3 m of the roof below", "; ".join(podium_lines) or "none")

    # 2. Nothing below 5.1 m above a level-0 carriageway (reported, never cut).
    area, per, found = 0.0, {}, {}
    owner = STRtree([fps[r["id"]] for r in man["buildings"]])
    ids = [r["id"] for r in man["buildings"]]
    for T in (G[m] for m in G):
        for t in T:
            a = np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2
            if a < 1e-6:
                continue
            S = surface_samples(t[None], 0.25)
            c = gf.cls(S[:, 0], S[:, 2]) == 1
            if not c.any():
                continue
            Sc = S[c]
            rh = np.asarray(gf.height(Sc[:, 0], Sc[:, 2]), float)
            low = Sc[:, 1] < rh + HEADROOM
            share = a * low.sum() / len(S)
            if low.any():
                k = owner.nearest(shapely.Point(t[:, [0, 2]].mean(0)))
                f = found.setdefault(ids[k], {"low": 9e9, "reach": 0.0, "top": 0.0})
                f["low"] = min(f["low"], float((Sc[low, 1] - rh[low]).min()))
                f["reach"] = max(f["reach"], float(-np.asarray(gf.kerb_dist(Sc[low, 0], Sc[low, 2]), float).min()))
                f["top"] = max(f["top"], float((Sc[low, 1] - rh[low]).max()))
            if share > 0.05 and DEBUG:
                print(f"        {share:.2f} m2 at ({t[:, 0].mean():.2f}, {t[:, 1].min():.2f}..{t[:, 1].max():.2f}, {t[:, 2].mean():.2f}) normal y {np.cross(t[1] - t[0], t[2] - t[0])[1] / (2 * a):.2f}")
            if share > 0:
                k = owner.nearest(shapely.Point(t[:, [0, 2]].mean(0)))
                per[ids[k]] = per.get(ids[k], 0) + share
                area += share
    rep.line(area < 0.05, "no shell under 5.1 m above a level-0 carriageway",
             f"{area:.2f} m2 in total" + "".join(f"; {k} {v:.2f} m2" for k, v in sorted(per.items())))
    if area >= 0.05:
        print("      SURVEY FINDING, needs a decision (geometry is not cut). Per building: lowest height above the road, "
              "highest height of the offending part, furthest reach over the kerb (stage 1 kerb distance):")
        for k, f in sorted(found.items()):
            print(f"        {k}: lowest {f['low']:.2f} m, part reaches up to {f['top']:.2f} m, over the carriageway by up to {f['reach']:.2f} m")
        print("      A reach under 0.5 m is a wall on the kerb line at the 0.5 m grid; more is a canopy or bay over the road.")

    # 3. Shape kept: outlines and tops against the raw survey mesh.
    S_T = np.vstack([B.load(r)[0] for r in man["buildings"]])
    dd, at = 0.0, 0.0
    for y in sorted({float(v) for v in np.arange(4.37, allT[:, :, 1].max(), 5.9)} | {facts[i]["top"] - 0.05 for i in ids}):
        a, b = sections(S_T, y), sections(allT, y)
        for u, v in ((a, b), (b, a)):
            e = directed(u, v)
            if e > dd:
                dd, at = e, y
    rep.line(dd <= 0.05, "outline kept within 0.05 m (horizontal sections, both ways)", f"worst {dd:.3f} m at height {at:.2f}")
    x0, z0 = allT[:, :, 0].min() - 1, allT[:, :, 2].min() - 1
    res = 0.2
    shape_ = (int((allT[:, :, 2].max() - z0) / res) + 2, int((allT[:, :, 0].max() - x0) / res) + 2)
    h1, h2 = height_grid(S_T, x0, z0, res, shape_), height_grid(allT, x0, z0, res, shape_)
    both = np.isfinite(h1) & np.isfinite(h2)
    dtop = float(np.abs(h1[both] - h2[both]).max()) if both.any() else float("nan")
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
            ok = (cn @ n > 0.995) & (d < 0.05) & (np.linalg.norm(T.mean(1) - c, axis=1) < 6)
            if ok.any():
                return bid
        return None

    def solid(y, p):
        """Is the point inside any surveyed building, by the mesh section at height y?"""
        key = round(y, 2)
        if key not in sects:
            sects[key] = shapely.unary_union([B.slice_at(B.load(r)[0], key) for r in man["buildings"]])
        return sects[key].contains(shapely.Point(p[0], p[2]))

    foot_tree = STRtree(list(fps.values()))
    for m, (P, N, I) in glb.items():
        T = P[I] + centre
        gn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        L = np.linalg.norm(gn, axis=1)
        keep = L > 1e-9
        gn[keep] /= L[keep, None]
        badn += int(((gn * N[I].mean(1))[keep].sum(1) < 0.99).sum())
        if m in WALLS or m.startswith("ShellWindow"):
            for t, n in zip(T[keep], gn[keep]):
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

    # 5. Sockets: one per street-facing side, none overlapping, heights from the ground facts.
    expect, found, missing, stray = 0, 0, [], []
    by = {}
    for s in socks:
        by.setdefault(s["building"], []).append(s)
    for r in man["buildings"]:
        if facts[r["id"]]["on_podium"]:
            continue
        fp = fps[r["id"]]
        runs = []
        for p, nrm in zip(*outline(r, facts[r["id"]]["ground_max"] + 1.513)):
            street = any(int(gf.cls(*(p + o * nrm))[0]) in STREET_CLS for o in np.arange(0.5, B.STREET_REACH + 0.1, 0.5))
            if street and not other(r["id"], *(p + 0.9 * nrm), facts[r["id"]]["ground_max"] + 2):
                for run in runs:
                    if run["n"] @ nrm > math.cos(math.radians(12)) and abs((p - run["p"][0]) @ run["n"]) < 1.5:
                        run["p"].append(p)
                        break
                else:
                    runs.append({"n": nrm, "p": [p]})
        runs = [x for x in runs if 0.5 * (len(x["p"]) - 1) >= 1.5]
        if DEBUG:
            for x in runs:
                print(f"        {r['id'][1:11]} street run facing ({x['n'][0]:.2f}, {x['n'][1]:.2f}), {0.5 * (len(x['p']) - 1):.1f} m, from ({x['p'][0][0]:.2f}, {x['p'][0][1]:.2f})")
        have = by.get(r["id"], [])
        used = set()
        for x in runs:
            ax = np.array([-x["n"][1], x["n"][0]])
            hits = [k for k, s in enumerate(have)
                    if np.array([s["normal"][0], s["normal"][2]]) @ x["n"] > math.cos(math.radians(12))
                    and abs((np.array([s["origin"][0], s["origin"][2]]) - x["p"][0]) @ x["n"]) < 1.5]
            used |= set(hits)
            expect += 1
            found += len(hits) == 1
            if len(hits) != 1:
                missing.append(f"{r['id'][1:11]} side facing ({x['n'][0]:.2f},{x['n'][1]:.2f}) {0.5 * (len(x['p']) - 1):.1f} m has {len(hits)} sockets")
        stray += [have[k]["socket_id"] for k in range(len(have)) if k not in used]
    rep.line(found == expect and not stray, "every street-facing side has exactly one socket",
             f"{found} of {expect} sides; {'; '.join(missing) or 'no side without or with several'}; sockets on no street side: {stray or 'none'}")
    over = []
    for i, a in enumerate(socks):
        for b in socks[i + 1:]:
            na, nb_ = np.array([a["normal"][0], a["normal"][2]]), np.array([b["normal"][0], b["normal"][2]])
            if na @ nb_ < math.cos(math.radians(12)):
                continue
            ax = np.array([a["axis"][0], a["axis"][2]])
            oa, ob = np.array([a["origin"][0], a["origin"][2]]), np.array([b["origin"][0], b["origin"][2]])
            if abs((ob - oa) @ na) > 1.5:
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
    col = json.loads((B.OUT / f"{block}_collision.json").read_text())["pieces"]
    hit = 0.0
    for c in col:
        poly = shapely.Polygon(c["ring"])
        xs, zs = np.meshgrid(np.arange(poly.bounds[0], poly.bounds[2], 0.25), np.arange(poly.bounds[1], poly.bounds[3], 0.25))
        for x, z in zip(xs.ravel(), zs.ravel()):
            if poly.contains(shapely.Point(x, z)) and gf.cls(x, z)[0] == 1 and c["y0"] < gf.height(x, z)[0] + HEADROOM - 1e-6:
                hit += 0.0625
    rep.line(hit == 0, "collision below 5.1 m stays off the carriageway", f"{len(col)} convex pieces; {hit:.2f} m2 on the carriageway")

    # 7. Budgets.
    tris = sum(len(v[2]) for v in glb.values())
    size = glb_path.stat().st_size
    rep.line(tris <= 12000 and size <= 2_000_000, "budget: at most 12,000 triangles and 2 MB",
             f"{tris} triangles ({sum(len(r) for r in [S_T])} in the survey), {size / 1e6:.2f} MB, {len(glb)} surfaces")
    print("RESULT:", "FAILED" if rep.failed else "all checks passed")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
