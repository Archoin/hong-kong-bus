#!/usr/bin/env python3
"""Pass/fail checks for the stage 1 city ground (docs/CITY_GROUND_STAGE1.md).

Checks: data, clip, coverage, overlap, survey, seams, facts, budget, tram, stairs. Tolerances are part of
the spec: do not change them to make a tile pass; report the tile instead.

Usage:
  .venv-city/bin/python tools/city/check_ground.py --tiles all
  .venv-city/bin/python tools/city/check_ground.py --tiles block_-1_1 block_0_1 --check seams
  .venv-city/bin/python tools/city/check_ground.py --tiles block_-1_1 --legacy   # old per-block OBJ
Writes captures/ground_checks/report.json (or --report) and exits 1 if any check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gap_fills import gap_fills  # noqa: E402
from ground_facts import CLS, TILE, tile_rect  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GROUND_DIR = ROOT / "assets/city/ground"
LEGACY_DIR = ROOT / "assets/city/csdi_roads"
FACTS_DIR = ROOT / "tools/cache/ground_facts"
CITY_GJ = ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson"
TILES_JSON = ROOT / "tools/source/city/ground_tiles.json"
CHECKS = ("data", "clip", "coverage", "overlap", "survey", "seams", "facts", "budget", "tram", "stairs")

# ---- tolerances (spec) --------------------------------------------------------------------------
DATA_NEAR_M, DATA_MIN_FRAC = 4.0, 0.95
CLIP_TOL = 0.01
STAIR_REACH = 1.3              # m a stair may reach past the recorded steep patch (its ends and sides)
STEP_RISER, STEP_GOING = (0.10, 0.20), 0.25   # m, steps a person can walk
HOLE_MAX = 1.0                 # m2, largest patch of pavement without a surface
COVERAGE_MIN, OVERLAP_MAX, EDGE_ERODE = 0.99, 0.005, 0.3
# Ground is meshed on a 1 m grid, so it departs from the 0.25 m survey on slopes and walls
# (block_-1_1 baseline: p95 0.066 m); the median catches a systematic offset.
SURVEY_GROUND_P95, SURVEY_ROAD_P95, SURVEY_MEDIAN = 0.10, 0.25, 0.02
# Road tops are the survey smoothed over the carriageway or footway (sigma 1.5 / 0.75 m), which shifts
# crowned and curving roads by a few cm (city-wide 2-4 cm); 5 cm is a third of the 15 cm kerb.
# A surface class is judged only on at least 25 m2 of flat survey (block_3_12 had 11 nodes).
SURVEY_ROAD_MEDIAN, SURVEY_MIN_NODES = 0.05, 400
SEAM_P99, SEAM_STEP = 0.02, 0.5
SEAM_FACE_REACH = 0.01      # a vertical face within this of a seam sample may explain a step there
FACTS_N, FACTS_TOL, FACTS_MIN_FRAC = 2000, 0.02, 0.98
BUDGET_TRIS, BUDGET_BYTES = 80_000, 3_000_000
LIFT, KERB = 0.03, 0.15       # build_csdi_roads.py: surfaces above the survey; footway kerb
RES = 0.25                    # raster step for coverage / overlap / survey
# Pavement tops are compared with the survey only where the survey is not steep: along walls and
# embankments the survey draws the face a little inside the footway or carriageway outline, so a
# correct road-level surface reads metres off there (block_17_12).
FLAT_SLOPE, FLAT_CLEAR_M = 0.5, 1.0
MIN_UP = 0.3                  # |normal.y| above which a triangle is a walkable top, not a face


# ---- geometry helpers ---------------------------------------------------------------------------
def _projection():
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    p = d["projection"]
    return float(p["origin"][0]), float(p["origin"][1]), float(p["x_m_per_deg"]), float(p["z_m_per_deg"])


_POLYS = None


# Every level-0 HyD pavement type, by the surface it is built as (codes from the layer's PG_FeatType
# domain): carriageway 1, public transport interchange carriageway 8, car park carriageway 23;
# footway 2, other 3, run-in 7, PTI footway 9, car park footway 24, traffic islands 13, 31, 32;
# side/back lane 6. Cycle track 5 is not in the city extract.
ROLE = {1: 1, 8: 1, 23: 1, 2: 2, 3: 2, 7: 2, 9: 2, 24: 2, 13: 2, 31: 2, 32: 2, 5: 2, 6: 6}


def pavement_polys():
    """Level-0 CSDI polygons in game XZ: list of (role, polygon), deduplicated by PG_UID. The role is
    the surface the type is built as (ROLE): 1 carriageway, 2 footway, 6 lane."""
    global _POLYS
    if _POLYS is not None:
        return _POLYS
    paths = [CITY_GJ] if CITY_GJ.exists() else sorted((ROOT / "tools/source/city/csdi").glob("*/hyd_pavement_polygons.geojson"))
    lon0, lat0, mx, mz = _projection()
    seen, out = set(), []
    for p in paths:
        for f in json.loads(p.read_text()).get("features", []):
            pr = f.get("properties") or {}
            uid = pr.get("PG_UID") or pr.get("OBJECTID")
            if uid in seen or int(pr.get("LVL") or 0) != 0:
                continue
            seen.add(uid)
            g = shapely.transform(shape(f["geometry"]),
                                  lambda c: np.column_stack([(c[:, 0] - lon0) * mx, -(c[:, 1] - lat0) * mz]))
            ft = int(pr.get("FEAT_TYPE") or 0)
            if ft not in ROLE:
                raise SystemExit(f"unknown FEAT_TYPE {ft} in {pr.get('PG_UID')}: add it to ROLE")
            out.append((ROLE[ft], g.buffer(0)))
    out += [(ROLE[g["ft"]], g["geom"]) for g in gap_fills()]
    _POLYS = out
    return out


def polys_in(rect, types):
    area = box(*rect)
    parts = [g.intersection(area) for ft, g in pavement_polys() if ft in types and g.intersects(area)]
    return unary_union([p for p in parts if not p.is_empty]) if parts else shapely.Polygon()


def tri_up(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1)
    return np.abs(n[:, 1]) > MIN_UP * np.maximum(ln, 1e-12)


def raster_top(tris, x0, z0, nx, nz, res, steep=False):
    """Highest walkable (up-facing) triangle surface at nodes x0 + i*res, z0 + j*res; NaN where none.
    `steep` also counts surfaces too steep to walk on."""
    h = np.full(nz * nx, -np.inf)
    t = tris[tri_up(tris)] if len(tris) and not steep else tris
    if len(t):
        xz = t[:, :, [0, 2]]
        lo = np.maximum(np.floor((xz.min(1) - [x0, z0]) / res).astype(np.int64), 0)
        hi = np.minimum(np.ceil((xz.max(1) - [x0, z0]) / res).astype(np.int64), [nx - 1, nz - 1])
        w = np.maximum(hi[:, 0] - lo[:, 0] + 1, 0)
        d = np.maximum(hi[:, 1] - lo[:, 1] + 1, 0)
        counts = w * d
        start, n = 0, len(t)
        while start < n:
            cum = np.cumsum(counts[start:])
            stop = start + max(1, int(np.searchsorted(cum, 3_000_000)))
            sel = np.arange(start, stop)
            start = stop
            c = counts[sel]
            if c.sum() == 0:
                continue
            tid = np.repeat(sel, c)
            k = np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c)
            ii = lo[tid, 0] + k % w[tid]
            jj = lo[tid, 1] + k // w[tid]
            px, pz = x0 + ii * res, z0 + jj * res
            a, b, cc = xz[tid, 0], xz[tid, 1], xz[tid, 2]
            v0x, v0z = b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]
            v1x, v1z = cc[:, 0] - a[:, 0], cc[:, 1] - a[:, 1]
            v2x, v2z = px - a[:, 0], pz - a[:, 1]
            den = v0x * v1z - v1x * v0z
            ok = np.abs(den) > 1e-12
            den = np.where(ok, den, 1.0)
            l1 = (v2x * v1z - v1x * v2z) / den
            l2 = (v0x * v2z - v2x * v0z) / den
            l0 = 1.0 - l1 - l2
            inside = ok & (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
            y = t[tid, 0, 1] * l0 + t[tid, 1, 1] * l1 + t[tid, 2, 1] * l2
            np.maximum.at(h, (jj * nx + ii)[inside], y[inside])
    h[np.isinf(h)] = np.nan
    return h.reshape(nz, nx)


def sample_top(tris, pts):
    """Highest walkable surface at each (x, z) point; NaN where none."""
    out = np.full(len(pts), np.nan)
    t = tris[tri_up(tris)] if len(tris) else tris
    if not len(t):
        return out
    xz = t[:, :, [0, 2]]
    mn, mx = xz.min(1) - 1e-6, xz.max(1) + 1e-6
    for k, (px, pz) in enumerate(pts):
        cand = np.nonzero((mn[:, 0] <= px) & (mx[:, 0] >= px) & (mn[:, 1] <= pz) & (mx[:, 1] >= pz))[0]
        if not len(cand):
            continue
        a, b, c = xz[cand, 0], xz[cand, 1], xz[cand, 2]
        v0, v1, v2 = b - a, c - a, np.array([px, pz]) - a
        den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
        ok = np.abs(den) > 1e-12
        den = np.where(ok, den, 1.0)
        l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        l0 = 1 - l1 - l2
        ins = ok & (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
        if ins.any():
            y = t[cand, 0, 1] * l0 + t[cand, 1, 1] * l1 + t[cand, 2, 1] * l2
            out[k] = y[ins].max()
    return out


# ---- mesh loading -------------------------------------------------------------------------------
def _read_glb(path: Path):
    from patch_street_props import accessor, read_glb
    data, doc, base = read_glb(path)
    meshes: dict[str, list] = {}
    for node in doc.get("nodes", []):
        if "mesh" not in node:
            continue
        if any(k in node for k in ("rotation", "scale", "matrix")):
            raise SystemExit(f"{path.name}: node {node.get('name')} is transformed; spec wants world coordinates")
        off = np.array(node.get("translation", [0, 0, 0]), float)
        m = doc["meshes"][node["mesh"]]
        name = m.get("name") or node.get("name") or ""
        for prim in m["primitives"]:
            P, _ = accessor(data, doc, base, prim["attributes"]["POSITION"])
            I, _ = accessor(data, doc, base, prim["indices"])
            meshes.setdefault(name, []).append(P.astype(np.float64)[I.reshape(-1, 3).astype(np.int64)] + off)
    return {k: np.concatenate(v) for k, v in meshes.items()}


def _read_obj(path: Path):
    verts, faces = [], []
    for line in path.open():
        if line.startswith("v "):
            verts.append([float(v) for v in line.split()[1:4]])
        elif line.startswith("f "):
            faces.append([int(p.split("/")[0]) - 1 for p in line.split()[1:4]])
    V = np.array(verts, float)
    return V[np.array(faces, np.int64)] if faces else np.zeros((0, 3, 3))


def load_tile(tile: str, legacy: bool):
    """{'Roads': tris, 'Ground': tris}, plus file paths, or None if the tile is not built."""
    if legacy:
        r, g = LEGACY_DIR / f"{tile}_csdi_roads.obj", LEGACY_DIR / f"{tile}_survey_ground.obj"
        if not r.exists():
            return None
        return {"Roads": _read_obj(r), "Ground": _read_obj(g) if g.exists() else np.zeros((0, 3, 3)), "_files": [r, g]}
    p = GROUND_DIR / f"{tile}.glb"
    if not p.exists():
        return None
    m = _read_glb(p)
    return {"Roads": m.get("Roads", np.zeros((0, 3, 3))), "Ground": m.get("Ground", np.zeros((0, 3, 3))), "_files": [p]}


# ---- checks -------------------------------------------------------------------------------------
def _grid(rect):
    nx = int(round((rect[2] - rect[0]) / RES)) + 1
    nz = int(round((rect[3] - rect[1]) / RES)) + 1
    xs = rect[0] + np.arange(nx) * RES
    zs = rect[1] + np.arange(nz) * RES
    return nx, nz, *np.meshgrid(xs, zs)


_ROAD_PTS = None


def road_points():
    """district.json road edges (not underpasses) sampled every metre, as an (n, 2) XZ array."""
    global _ROAD_PTS
    if _ROAD_PTS is None:
        d = json.loads((ROOT / "assets/map_data/district.json").read_text())
        pts = []
        for e in d["edges"]:
            if e.get("underpass"):
                continue
            a, b = np.array(e["a"])[[0, 2]], np.array(e["b"])[[0, 2]]
            n = max(1, int(np.linalg.norm(b - a)))
            pts.append(a + (b - a) * (np.arange(n + 1)[:, None] / n))
        _ROAD_PTS = np.concatenate(pts)
    return _ROAD_PTS


def check_data(tile, rect):
    s = road_points()
    pts = s[(s[:, 0] >= rect[0]) & (s[:, 0] < rect[2]) & (s[:, 1] >= rect[1]) & (s[:, 1] < rect[3])]
    if not len(pts):
        return {"status": "skip", "reason": "no road edges in tile"}
    cw = polys_in((rect[0] - 10, rect[1] - 10, rect[2] + 10, rect[3] + 10), (1,))
    if cw.is_empty:
        return {"status": "fail", "road_points": len(pts), "near_fraction": 0.0, "reason": "no CSDI carriageway"}
    p = pts
    near = shapely.dwithin(shapely.points(p[:, 0], p[:, 1]), cw, DATA_NEAR_M)
    frac = float(near.mean())
    return {"status": "pass" if frac >= DATA_MIN_FRAC else "fail", "road_points": len(pts), "near_fraction": round(frac, 4)}


# The HyD pavement polygons leave out the tramway along much of the tram line (57.5 % of its
# centreline lies in no level-0 polygon, e.g. Des Voeux Road West), so terrain showed down the middle
# of the street. Both tracks (centreline +-TRAM_TRACK_M) must have a road surface.
TRAM_TRACK_M, TRAM_STEP_M, TRAM_MIN = 1.5, 1.0, 0.99
_TRAM = None


TRAM_FILL_M = 4.6  # build_csdi_roads.tram_fill corridor half-width 4.5 m, plus rounding


def near_tram(x, z):
    from shapely.geometry import LineString
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    line = LineString([(p[0], p[2]) for p in d["tram_route"]])
    return shapely.dwithin(shapely.points(x, z), line, TRAM_FILL_M)


def tram_points():
    global _TRAM
    if _TRAM is None:
        from shapely.geometry import LineString
        d = json.loads((ROOT / "assets/map_data/district.json").read_text())
        line = LineString([(p[0], p[2]) for p in d["tram_route"]])
        pts = []
        for off in (-TRAM_TRACK_M, 0.0, TRAM_TRACK_M):
            side = line.offset_curve(off) if off else line
            for g in getattr(side, "geoms", [side]):
                for s_ in np.arange(0.0, g.length, TRAM_STEP_M):
                    q = g.interpolate(s_)
                    pts.append((q.x, q.y))
        _TRAM = np.array(pts)
    return _TRAM


def check_tram(rect, mesh):
    t = tram_points()
    m = (t[:, 0] >= rect[0]) & (t[:, 0] < rect[2]) & (t[:, 1] >= rect[1]) & (t[:, 1] < rect[3])
    if not m.any():
        return {"status": "skip", "reason": "no tram line in tile"}
    top = sample_top(mesh["Roads"], t[m])
    frac = float((~np.isnan(top)).mean())
    return {"status": "pass" if frac >= TRAM_MIN else "fail", "track_points": int(m.sum()), "on_road_fraction": round(frac, 4)}


def check_clip(tile, rect, mesh):
    allv = np.concatenate([mesh["Roads"].reshape(-1, 3), mesh["Ground"].reshape(-1, 3)])
    if not len(allv):
        return {"status": "fail", "reason": "empty"}
    lo, hi = allv[:, [0, 2]].min(0), allv[:, [0, 2]].max(0)
    over = max(rect[0] - lo[0], rect[1] - lo[1], hi[0] - rect[2], hi[1] - rect[3], 0.0)
    return {"status": "pass" if over <= CLIP_TOL else "fail", "max_outside_m": round(float(over), 3)}


def _masks(rect, X, Z):
    pav = polys_in(rect, (1, 2, 6))
    inner = pav.buffer(-EDGE_ERODE)
    m_inner = shapely.contains_xy(inner, X, Z) if not inner.is_empty else np.zeros(X.shape, bool)
    cwf = {}
    for ft in (1, 2):
        g = polys_in(rect, (ft,)).buffer(-EDGE_ERODE)
        cwf[ft] = shapely.contains_xy(g, X, Z) if not g.is_empty else np.zeros(X.shape, bool)
    return m_inner, cwf


def check_cov_overlap(rect, road_top, ground_top, m_inner, holes, roads):
    no_survey = int((m_inner & holes).sum())
    m_inner = m_inner & ~holes  # where the survey has no data, see T4 (sheet and sea edges)
    n = int(m_inner.sum())
    if n == 0:
        skip = {"status": "skip", "reason": "no pavement polygons in tile"}
        return skip, skip
    cov = float((~np.isnan(road_top[m_inner])).mean())
    ovl = float((~np.isnan(ground_top[m_inner])).mean())
    # a share of the tile hides a single hole, so the largest bare patch counts on its own
    # (`steep`: pavement is there, but the survey drops through it like a wall)
    from scipy import ndimage

    def largest(m):
        lab, k = ndimage.label(m)
        return float(np.bincount(lab.ravel())[1:].max() * RES * RES) if k else 0.0
    bare = m_inner & np.isnan(road_top)
    big = steep = largest(bare)
    if big >= HOLE_MAX:
        big = largest(bare & np.isnan(raster_top(roads, rect[0], rect[1], road_top.shape[1], road_top.shape[0], RES, steep=True)))
    return ({"status": "pass" if cov >= COVERAGE_MIN and big < HOLE_MAX else "fail", "covered_fraction": round(cov, 4), "largest_hole_m2": round(big, 2), "largest_steep_patch_m2": round(steep, 2) if steep > big else 0.0, "nodes": n,
             "pavement_nodes_without_survey": no_survey},
            {"status": "pass" if ovl <= OVERLAP_MAX else "fail", "ground_on_pavement_fraction": round(ovl, 4)})


def check_survey(S, holes, road_top, ground_top, cwf):
    if S is None:
        return {"status": "fail", "reason": "no survey covers the tile"}
    from scipy import ndimage
    gz, gx = np.gradient(S, RES)
    steep = np.hypot(gx, gz) > FLAT_SLOPE
    k = int(round(FLAT_CLEAR_M / RES)) * 2 + 1
    flat = ~ndimage.maximum_filter(steep, size=k) & ~holes
    out = {"status": "pass", "flat_fraction": round(float(flat.mean()), 3)}
    g = ~np.isnan(ground_top) & np.isnan(road_top) & ~holes
    if g.any():
        dg = ground_top[g] - S[g]
        p95, med = float(np.percentile(np.abs(dg), 95)), float(np.median(dg))
        out["ground_p95_m"], out["ground_median_m"] = round(p95, 3), round(med, 3)
        if p95 > SURVEY_GROUND_P95 or abs(med) > SURVEY_MEDIAN:
            out["status"] = "fail"
    for ft, name, add in ((1, "carriageway", LIFT), (2, "footway", LIFT + KERB)):
        m = cwf[ft] & ~np.isnan(road_top) & flat
        if m.sum() >= SURVEY_MIN_NODES:
            dr = road_top[m] - (S[m] + add)
            p95, med = float(np.percentile(np.abs(dr), 95)), float(np.median(dr))
            out[f"{name}_p95_m"], out[f"{name}_median_m"] = round(p95, 3), round(med, 3)
            if p95 > SURVEY_ROAD_P95 or abs(med) > SURVEY_ROAD_MEDIAN:
                out["status"] = "fail"
    return out


def check_facts(tile, rect, road_top, ground_top, holes):
    p = FACTS_DIR / f"{tile}.npz"
    if not p.exists():
        return {"status": "fail", "reason": f"missing {p.relative_to(ROOT)}"}
    f = np.load(p)
    res = float(f["res"])
    H, C = f["height"], f["cls"]
    if abs(float(f["x0"]) - rect[0]) > 1e-6 or abs(float(f["z0"]) - rect[1]) > 1e-6 or H.shape != (201, 201):
        return {"status": "fail", "reason": "facts grid does not match the spec (x0, z0, 201 x 201)"}
    rng = np.random.default_rng(int(hashlib.sha256(tile.encode()).hexdigest()[:8], 16))
    jj, ii = rng.integers(0, H.shape[0], FACTS_N), rng.integers(0, H.shape[1], FACTS_N)
    step = int(round(res / RES))
    top = np.fmax(road_top, ground_top)[jj * step, ii * step]
    ok_h = ~np.isnan(top)
    dh = np.abs(H[jj, ii][ok_h] - top[ok_h])
    frac_h = float((dh <= FACTS_TOL).mean()) if ok_h.any() else 0.0
    # Class: what the polygons say, allowing stairs (7) and site features (8) where they
    # replace lane or footway polygons, and site features (8) where no polygon was mapped.
    pts_x, pts_z = rect[0] + ii * res, rect[1] + jj * res
    expect = np.zeros(FACTS_N, np.uint8)
    for ft in (6, 2, 1):  # later wins: carriageway over footway over lane
        g = polys_in(rect, (ft,))
        if not g.is_empty:
            expect[shapely.contains_xy(g, pts_x, pts_z)] = ft
    got = C[jj, ii]
    edge = np.zeros(FACTS_N, bool)
    bnd = polys_in(rect, (1, 2, 6)).boundary
    if not bnd.is_empty:
        edge = shapely.dwithin(shapely.points(pts_x, pts_z), bnd, res)
    hole = holes[jj * step, ii * step]
    on_stair = shapely.contains_xy(stair_area(rect)[0], pts_x, pts_z)  # footway recorded as a stair
    agree = ((got == expect) | ((expect == 2) & (got == 7) & on_stair) | ((expect == 6) & np.isin(got, (7, 8))) | (np.isin(expect, (0, 2)) & (got == 8))
             | ((expect == 0) & (got == 255) & hole) | edge
             # tramway fill (T5c): carriageway where no polygon was mapped, only along the tram line
             | ((expect == 0) & (got == 1) & near_tram(pts_x, pts_z)))
    frac_c = float(agree.mean())
    ok = frac_h >= FACTS_MIN_FRAC and frac_c >= FACTS_MIN_FRAC
    return {"status": "pass" if ok else "fail", "height_within_tol": round(frac_h, 4), "cls_agree": round(frac_c, 4)}


def stair_area(rect):
    """(area where a pavement may be a stair, [(block, record)] of the answered stretches that reach the tile)."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    tile_box, ok, recs = shapely.box(*rect), [], []
    for p in sorted((ROOT / "tools/source/city/stairs").glob("block_*.json")):
        for r in json.loads(p.read_text(encoding="utf-8"))["stretches"]:
            g = LineString(r["line"]).buffer(r["line_width_m"] / 2) if r.get("line") else Polygon(r["outline"])
            if g.distance(tile_box) > 5:
                continue
            recs.append((p.stem, r, g))
            if r.get("answer") == "stairs":                  # a stair is straight: its rectangle square to the climb
                u = np.array(r["uphill"], float) / np.hypot(*r["uphill"])
                t, q = np.array([-u[1], u[0]]), np.array(g.exterior.coords)
                s, a = q @ u, q @ t
                # room for its steps where the survey draws it too short, and for the recorded walkway above a raised stair
                e = max(STAIR_REACH, (r["rise_m"] / 0.15 * 0.30 + 1.2 - r["length_m"]) / 2 + 1.0)
                w, on = (3.5 if r.get("raised") else STAIR_REACH), r.get("walkway_m", 0)
                ok.append(Polygon([u * i + t * j for i, j in ((s.min() - e, a.min() - w), (s.max() + e + on, a.min() - w), (s.max() + e + on, a.max() + w), (s.min() - e, a.max() + w))]))
    return unary_union(ok) if ok else Polygon(), recs


def check_stairs(tile, rect):
    """Pavement stairs stand where the record says "stairs" and nowhere else, climb what the survey climbs, and
    have steps a person can walk."""
    allowed, recs = stair_area(rect)
    p, m = FACTS_DIR / f"{tile}.npz", GROUND_DIR / f"{tile}_meta.json"
    if not p.exists() or not m.exists():
        return {"status": "fail", "reason": "tile not built"}
    f = np.load(p)
    H, C = f["height"], f["cls"]
    X, Z = np.meshgrid(rect[0] + np.arange(H.shape[1]) * float(f["res"]), rect[1] + np.arange(H.shape[0]) * float(f["res"]))
    st, bad, seen = C == 7, [], 0
    foot = polys_in(rect, (2,)).buffer(-0.3).difference(polys_in(rect, (6,)).buffer(0.3))
    stray = st & shapely.contains_xy(foot, X, Z) & ~shapely.contains_xy(allowed, X, Z)
    if stray.sum() * float(f["res"]) ** 2 > 1.0:
        bad.append(f"{stray.sum() * float(f['res']) ** 2:.1f} m2 of steps on pavement that is not recorded as a stair")
    tile_box = shapely.box(*rect)
    for block, r, g in recs:
        inside = shapely.contains_xy(g.buffer(0.25), X, Z)
        if r.get("answer") != "stairs" or g.intersection(tile_box).area < 0.6 * g.area or inside.sum() < 4:
            continue
        seen += 1
        if not (st & inside).any():
            bad.append(f"{block} {r['id']}: recorded as a stair, but no steps are built")
            continue
        h = H[inside]
        climb = float(np.nanpercentile(h, 98) - np.nanpercentile(h, 2))
        if climb < 0.6 * r["rise_m"]:
            bad.append(f"{block} {r['id']}: climbs {climb:.1f} m, the survey {r['rise_m']:.1f} m")
    by_id = {f"{b} {r['id']}": r for b, r, _ in recs}
    for lane in json.loads(m.read_text(encoding="utf-8")).get("lanes", []):
        if "stair_pavement" in lane:
            name, fl = lane["stair_pavement"], lane["flights"]
            r = by_id.get(name, {})
            for q0, q1 in zip(fl[:-1], fl[1:]):
                if q1["y_a"] < q0["y_b"] - 0.05:
                    bad.append(f"{name}: drops {q0['y_b'] - q1['y_a']:.2f} m between two flights")
            if r.get("steps") and not (len(fl) == 1 and r["steps"] <= fl[0]["risers"] <= r["steps"] + 2):
                bad.append(f"{name}: mapped as one flight of {r['steps']} steps, built as {[q['risers'] for q in fl]}")
            if r.get("landing") and len(fl) < 2:
                bad.append(f"{name}: the photo shows a landing, none is built")
            for q in lane["flights"]:
                if not (STEP_RISER[0] <= q["riser_m"] <= STEP_RISER[1] and q["min_going_m"] >= STEP_GOING):
                    bad.append(f"{lane['stair_pavement']}: steps of {q['riser_m']:.2f} x {q['min_going_m']:.2f} m")
    if not seen and not bad and not any("stair_pavement" in q for q in json.loads(m.read_text(encoding="utf-8")).get("lanes", [])):
        return {"status": "skip", "reason": "no pavement stairs recorded here"}
    return {"status": "fail" if bad else "pass", "stairs": seen, **({"reason": "; ".join(bad)} if bad else {})}


def check_budget(mesh):
    tris = len(mesh["Roads"]) + len(mesh["Ground"])
    size = sum(p.stat().st_size for p in mesh["_files"] if p.exists())
    return {"status": "pass" if tris <= BUDGET_TRIS and size <= BUDGET_BYTES else "warn",
            "triangles": tris, "bytes": size}


def check_tile(tile, checks, legacy):
    rect = tile_rect(tile)
    res = {}
    if "data" in checks:
        res["data"] = check_data(tile, rect)
    need_mesh = [c for c in checks if c not in ("data", "seams")]
    if not need_mesh:
        return tile, res
    mesh = load_tile(tile, legacy)
    if mesh is None:
        for c in need_mesh:
            res[c] = {"status": "fail", "reason": "tile not built"}
        return tile, res
    if "clip" in checks and not legacy:
        res["clip"] = check_clip(tile, rect, mesh)
    if "budget" in checks and not legacy:
        res["budget"] = check_budget(mesh)
    if "stairs" in checks and not legacy:
        res["stairs"] = check_stairs(tile, rect)
    if "tram" in checks:
        res["tram"] = check_tram(rect, mesh)
    if any(c in checks for c in ("coverage", "overlap", "survey", "facts")):
        nx, nz, X, Z = _grid(rect)
        road_top = raster_top(mesh["Roads"], rect[0], rect[1], nx, nz, RES)
        ground_top = raster_top(mesh["Ground"], rect[0], rect[1], nx, nz, RES)
        m_inner, cwf = _masks(rect, X, Z)
        from survey_surface import SurveyRaster
        try:
            R = SurveyRaster(rect, res=RES, **({"datum": (0.0, 0.0)} if legacy else {}))
            S, holes = R.h[:nz, :nx], R.holes[:nz, :nx]
        except SystemExit:
            S, holes = None, np.ones((nz, nx), bool)
        cov, ovl = check_cov_overlap(rect, road_top, ground_top, m_inner, holes, mesh["Roads"])
        if "coverage" in checks:
            res["coverage"] = cov
        if "overlap" in checks:
            res["overlap"] = ovl
        if "survey" in checks:
            res["survey"] = check_survey(S, holes, road_top, ground_top, cwf)
        if "facts" in checks and not legacy:
            res["facts"] = check_facts(tile, rect, road_top, ground_top, holes)
    return tile, res


def face_spans(tris, pts, lo, hi):
    """True where a non-walkable (vertical) triangle passes within SEAM_FACE_REACH of the point in plan
    and spans heights lo..hi: a riser or wall standing on the seam, which explains a step there."""
    out = np.zeros(len(pts), bool)
    t = tris[~tri_up(tris)] if len(tris) else tris
    if not len(t):
        return out
    xz = t[:, :, [0, 2]]
    mn, mx = xz.min(1) - SEAM_FACE_REACH, xz.max(1) + SEAM_FACE_REACH
    ylo, yhi = t[:, :, 1].min(1) - 0.01, t[:, :, 1].max(1) + 0.01
    for k, (px, pz) in enumerate(pts):
        c = (mn[:, 0] <= px) & (mx[:, 0] >= px) & (mn[:, 1] <= pz) & (mx[:, 1] >= pz)
        if not c.any():
            continue
        a, b = xz[c, 0], xz[c, 1]
        # distance from the point to the triangle's plan footprint, taken as its longest edge
        # (a vertical triangle projects to a segment)
        e = [(xz[c, 0], xz[c, 1]), (xz[c, 1], xz[c, 2]), (xz[c, 2], xz[c, 0])]
        best = np.full(c.sum(), np.inf)
        for p0, p1 in e:
            v = p1 - p0
            l2 = np.maximum((v * v).sum(1), 1e-12)
            u = np.clip((((np.array([px, pz]) - p0) * v).sum(1)) / l2, 0, 1)
            best = np.minimum(best, np.linalg.norm(p0 + v * u[:, None] - [px, pz], axis=1))
        lo_k, hi_k = lo[k], hi[k]
        span = (ylo[c] <= lo_k) & (yhi[c] >= hi_k) if np.isfinite(lo_k) else (yhi[c] >= hi_k)
        out[k] = bool(((best <= SEAM_FACE_REACH) & span).any())
    return out


def check_seam(a, b, legacy):
    """a is west or south of b. Both tiles are sampled on the shared edge itself, where their clipped
    meshes must meet. A step between them passes only if a vertical face (riser, wall, kerb) stands
    on the edge and spans it."""
    ra, rb = tile_rect(a), tile_rect(b)
    ma, mb = load_tile(a, legacy), load_tile(b, legacy)
    if ma is None or mb is None:
        return None
    if math.isclose(ra[2], rb[0]):  # shared vertical edge x = const
        s = np.arange(ra[1] + SEAM_STEP / 2, ra[3], SEAM_STEP)
        pa = pb = np.column_stack([np.full_like(s, ra[2]), s])
    else:                            # shared horizontal edge z = const
        s = np.arange(ra[0] + SEAM_STEP / 2, ra[2], SEAM_STEP)
        pa = pb = np.column_stack([s, np.full_like(s, ra[3])])
    ta = np.fmax(sample_top(ma["Roads"], pa), sample_top(ma["Ground"], pa))
    tb = np.fmax(sample_top(mb["Roads"], pb), sample_top(mb["Ground"], pb))
    lo, hi = np.fmin(ta, tb), np.fmax(ta, tb)
    lo = np.where(np.isnan(ta) | np.isnan(tb), -np.inf, lo)
    differ = (np.isnan(ta) != np.isnan(tb)) | (np.abs(np.nan_to_num(ta) - np.nan_to_num(tb)) > SEAM_P99)
    explained = np.zeros(len(s), bool)
    if differ.any():
        idx = np.nonzero(differ)[0]
        allA = np.concatenate([ma["Roads"], ma["Ground"]])
        allB = np.concatenate([mb["Roads"], mb["Ground"]])
        explained[idx] = face_spans(allA, pa[idx], lo[idx], hi[idx]) | face_spans(allB, pb[idx], lo[idx], hi[idx])
    holes = int(((np.isnan(ta) != np.isnan(tb)) & ~explained).sum())
    both = ~np.isnan(ta) & ~np.isnan(tb) & ~explained
    d = np.abs(ta[both] - tb[both])
    p99 = float(np.percentile(d, 99)) if len(d) else 0.0
    return {"status": "pass" if p99 <= SEAM_P99 and holes == 0 else "fail",
            "p99_m": round(p99, 3), "max_m": round(float(d.max()), 3) if len(d) else 0.0,
            "one_sided_holes": holes, "steps_on_faces": int(explained.sum()), "samples": len(s)}


def all_tiles():
    if TILES_JSON.exists():
        return [t["name"] for t in json.loads(TILES_JSON.read_text())["tiles"]]
    return sorted(p.stem for p in GROUND_DIR.glob("block_*.glb"))


def _check_tile_job(args):
    return check_tile(*args)


def _check_seam_job(args):
    return args[0], args[1], check_seam(*args)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tiles", nargs="+", default=["all"], help="'all' or tile names")
    ap.add_argument("--check", nargs="+", choices=CHECKS, default=list(CHECKS))
    ap.add_argument("--legacy", action="store_true", help="check the old per-block OBJ outputs (assets/city/csdi_roads)")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--report", default=str(ROOT / "captures/ground_checks/report.json"))
    args = ap.parse_args()

    tiles = all_tiles() if args.tiles == ["all"] else args.tiles
    checks = set(args.check)
    report: dict = {"tiles": {}, "seams": {}}
    if checks - {"seams"}:
        jobs = [(t, checks - {"seams"}, args.legacy) for t in tiles]
        if args.jobs > 1 and len(jobs) > 1:
            with ProcessPoolExecutor(args.jobs) as ex:
                results = list(ex.map(_check_tile_job, jobs))
        else:
            results = [_check_tile_job(j) for j in jobs]
        report["tiles"] = dict(results)
    if "seams" in checks:
        tset = set(tiles)
        pairs = []
        for t in tiles:
            _, i, j = t.split("_")
            for nb in (f"block_{int(i) + 1}_{j}", f"block_{i}_{int(j) + 1}"):
                if nb in tset:
                    pairs.append((t, nb, args.legacy))
        if args.jobs > 1 and len(pairs) > 1:
            with ProcessPoolExecutor(args.jobs) as ex:
                seam_res = list(ex.map(_check_seam_job, pairs))
        else:
            seam_res = [_check_seam_job(p) for p in pairs]
        report["seams"] = {f"{a}|{b}": r for a, b, r in seam_res if r is not None}

    fails: dict[str, list[str]] = {}
    warns: dict[str, list[str]] = {}
    for t, rs in report["tiles"].items():
        for c, r in rs.items():
            if r["status"] == "fail":
                fails.setdefault(c, []).append(t)
            elif r["status"] == "warn":
                warns.setdefault(c, []).append(t)
    for k, r in report["seams"].items():
        if r["status"] == "fail":
            fails.setdefault("seams", []).append(k)
    report["summary"] = {"tiles": len(tiles), "failures": {c: len(v) for c, v in fails.items()},
                         "warnings": {c: len(v) for c, v in warns.items()}}
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1))
    for c in CHECKS:
        if c in checks:
            f, w = fails.get(c, []), warns.get(c, [])
            print(f"{c:9s} fail {len(f):4d}  warn {len(w):4d}  {' '.join(f[:6])}{' ...' if len(f) > 6 else ''}")
    print(f"report: {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
