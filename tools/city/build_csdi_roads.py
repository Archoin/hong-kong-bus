#!/usr/bin/env python3
"""Build one block's carriageway, footway, lane/stair and ground meshes from the survey.

Inputs
  * HyD CSDI pavement polygons (LVL 0; FEAT_TYPE 1 carriageway, 2 footway, 6 lane / stair)
    tools/source/city/csdi/<block>/hyd_pavement_polygons.geojson
  * The Lands Department survey ground (TERRAIN(TB) TIN), rasterised exactly at 0.25 m by
    survey_surface.py. Not terrain_heights.bin: that 2 m grid averages the survey and is
    re-levelled along OSM roads, which turned retaining walls into ramps and moved stair
    landings by metres.

Surfaces
  * Carriageway: survey smoothed over the carriageway only (sigma 1.5 m, outliers such as
    wall edges rejected), so it keeps real grades without kerb or survey noise.
  * Footway: survey smoothed over the footway (sigma 0.75 m) plus the kerb height. The
    survey does not resolve kerbs (footway and carriageway agree within 1 cm), so the kerb
    is added here.
  * Lane / stair (FEAT_TYPE 6): the walkway profile along the polygon's long axis (60th
    percentile of the survey across its width, so a lane on a wall top ignores the wall
    foot). Where the profile is steeper than --stair-grade over a real rise it becomes a
    flight of equal risers; elsewhere it stays a ramp or landing that follows the survey.
  * Every pedestrian edge gets a face down to the lowest survey just outside it: a kerb
    next to the road, a retaining wall where the path sits on a wall top.
  * Ground: the same survey on a 1 m grid over the block plus --margin, with the pavement
    polygons cut out so the ground can never poke through a road or footway.

Outputs (assets/city/csdi_roads/)
  <block>_csdi_roads.obj/.mtl, <block>_survey_ground.obj/.mtl, <block>_csdi_roads_meta.json

Usage:
  .venv-city/bin/python tools/city/build_csdi_roads.py block_-1_1
Data: CSDI HyD pavement polygons; Lands Department 3D Visualisation Map terrain, via DATA.GOV.HK.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from survey_surface import SurveyRaster  # noqa: E402
from site_features import MATERIALS as SITE_MATERIALS, SiteFeatures  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

MAT_COLORS = {
    "cw_asphalt":         (0.22, 0.24, 0.27),  # matte charcoal asphalt
    "fw_clay_brick":      (0.58, 0.37, 0.32),  # matte muted terracotta
    "fw_stone_slab":      (0.64, 0.63, 0.60),  # matte light grey stone
    "lane_concrete":      (0.48, 0.47, 0.45),  # matte mid grey concrete
    "kerb_granite":       (0.38, 0.37, 0.35),  # matte dark granite kerb
    "stairs_granite":     (0.60, 0.58, 0.55),  # matte warm concrete stair treads
    "riser_shadow":       (0.32, 0.31, 0.30),  # matte darker stair riser
    "retaining_concrete": (0.50, 0.49, 0.47),  # matte concrete retaining wall (edge drop > 0.6 m)
    **SITE_MATERIALS,
}
GROUND_COLOR = (0.47, 0.46, 0.43)

LIFT = 0.03          # surfaces sit this far above the survey they follow
RISER_TARGET = 0.165  # m, typical Hong Kong public stair riser
WALL_AT = 0.6         # edge drop (m) from which an edge face is a retaining wall, not a kerb
CREASE_DEG = 40.0     # faces meeting at more than this angle get a hard edge (walls, steps, kerbs)
# The PBR street kit (assets/city/roads/roam_streets.glb, tools/city/build_streets.py) lays granite
# kerbstones along the old road outline in captures/street_build/layout.json. A kit kerb farther
# than this from every CSDI carriageway edge stands inside a surveyed footway, so the preview hides it.
KIT_KERB_TOL = 0.6
STREET_LAYOUT = ROOT / "captures/street_build/layout.json"


# ---------------------------------------------------------------------------------------------
# Mesh accumulation
# ---------------------------------------------------------------------------------------------
class Mesh:
    def __init__(self, materials):
        self.verts: list[tuple[float, float, float]] = []
        self.index: dict[tuple[str, int, int, int], int] = {}
        self.tris: dict[str, list[tuple[int, int, int]]] = {m: [] for m in materials}

    def v(self, mat: str, x: float, y: float, z: float) -> int:
        key = (mat, round(x * 1000), round(y * 1000), round(z * 1000))
        i = self.index.get(key)
        if i is None:
            self.verts.append((x, y, z))
            i = len(self.verts)
            self.index[key] = i
        return i

    def tri(self, mat: str, p0, p1, p2, up: bool = True) -> None:
        """Triangle wound so its right-hand normal points up (or down if up=False)."""
        ax, az = p1[0] - p0[0], p1[2] - p0[2]
        bx, bz = p2[0] - p0[0], p2[2] - p0[2]
        ny = az * bx - ax * bz
        if abs(ny) < 1e-10:
            return
        if (ny < 0) == up:
            p1, p2 = p2, p1
        self.tris[mat].append((self.v(mat, *p0), self.v(mat, *p1), self.v(mat, *p2)))

    def wall(self, mat: str, a, b, ya_top, yb_top, ya_bot, yb_bot, out_x: float, out_z: float) -> None:
        """Vertical quad on segment a-b (xz), facing the horizontal direction (out_x, out_z)."""
        if ya_top - ya_bot < 0.005 and yb_top - yb_bot < 0.005:
            return
        p0 = (a[0], ya_bot, a[1])
        p1 = (b[0], yb_bot, b[1])
        p2 = (b[0], yb_top, b[1])
        p3 = (a[0], ya_top, a[1])
        # normal of (p1-p0) x (p2-p0) for a vertical quad is horizontal: (-dz, 0, dx) * dy
        dx, dz = b[0] - a[0], b[1] - a[1]
        nx, nz = -dz, dx
        if nx * out_x + nz * out_z < 0:
            p0, p1, p2, p3 = p1, p0, p3, p2
        for q0, q1, q2 in ((p0, p1, p2), (p0, p2, p3)):
            self.tris[mat].append((self.v(mat, *q0), self.v(mat, *q1), self.v(mat, *q2)))

    def quad(self, mat: str, p0, p1, p2, p3) -> None:
        """Quad as given: counter-clockwise seen from the side it faces."""
        a, b, c, d = (self.v(mat, *p) for p in (p0, p1, p2, p3))
        self.tris[mat] += [(a, b, c), (a, c, d)]

    def _normals(self, faces: np.ndarray) -> np.ndarray:
        """Per-corner normals: area-weighted average of the faces around each vertex that lie
        within CREASE_DEG of the corner's own face. Without them Godot smooths every shared
        vertex, so a wall and the path on top of it shade like one rounded hump."""
        V = np.asarray(self.verts, float)
        F = faces - 1
        cr = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        area = np.linalg.norm(cr, axis=1)
        fn = np.where(area[:, None] > 1e-12, cr / np.maximum(area, 1e-12)[:, None], [0.0, 1.0, 0.0])
        cv = F.ravel()
        cf = np.repeat(np.arange(len(F)), 3)
        order = np.argsort(cv, kind="stable")
        sv, sf = cv[order], cf[order]
        _, starts, counts = np.unique(sv, return_index=True, return_counts=True)
        grp = np.repeat(np.arange(len(starts)), counts)
        k = counts[grp]
        P = np.repeat(np.arange(len(sv)), k)
        Q = np.repeat(starts[grp], k) + (np.arange(len(P)) - np.repeat(np.cumsum(k) - k, k))
        f1, f2 = sf[P], sf[Q]
        ok = np.einsum("ij,ij->i", fn[f1], fn[f2]) > math.cos(math.radians(CREASE_DEG))
        acc = np.zeros((len(sv), 3))
        np.add.at(acc, P[ok], fn[f2[ok]] * area[f2[ok], None])
        ln = np.linalg.norm(acc, axis=1)
        acc = np.where(ln[:, None] > 1e-12, acc / np.maximum(ln, 1e-12)[:, None], fn[sf])
        out = np.empty_like(acc)
        out[order] = acc
        return out.reshape(-1, 3, 3)

    def write(self, obj_p: Path, mtl_p: Path, colors: dict, name: str) -> int:
        lines = [f"newmtl {m}\nKd {r:.3f} {g:.3f} {b:.3f}\nKs 0.02 0.02 0.02\nNs 6.0\nd 1.0\n\n"
                 for m, (r, g, b) in colors.items()]
        mtl_p.write_text("".join(lines), encoding="utf-8")
        mats = [m for m, tl in self.tris.items() if tl]
        if not mats:
            obj_p.write_text(f"mtllib {mtl_p.name}\n", encoding="utf-8")
            return 0
        faces = np.array([t for m in mats for t in self.tris[m]], dtype=np.int64)
        corner_n = np.round(self._normals(faces), 3).reshape(-1, 3)
        uniq, inv = np.unique(corner_n, axis=0, return_inverse=True)
        inv = inv.reshape(-1, 3) + 1
        total = 0
        with obj_p.open("w", encoding="utf-8") as fh:
            fh.write(f"mtllib {mtl_p.name}\n")
            fh.write("".join(f"v {x:.3f} {y:.3f} {z:.3f}\n" for x, y, z in self.verts))
            fh.write("".join(f"vn {x:.3f} {y:.3f} {z:.3f}\n" for x, y, z in uniq))
            for m in mats:
                n = len(self.tris[m])
                fh.write(f"o {name}_{m}\nusemtl {m}\n")
                fh.write("".join(f"f {a}//{na} {b}//{nb} {c}//{nc}\n"
                                 for (a, b, c), (na, nb, nc) in zip(faces[total:total + n], inv[total:total + n])))
                total += n
        return total


# ---------------------------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------------------------
def _polys(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for s in g.geoms:
            out.extend(_polys(s))
        return out
    return []


def _triangles(pieces) -> list[list[tuple[float, float]]]:
    """Constrained Delaunay triangles of each piece (xz), only those inside it."""
    out = []
    pieces = [p for p in pieces if p is not None and not p.is_empty and p.area > 1e-4]
    if not pieces:
        return out
    cdts = shapely.constrained_delaunay_triangles(np.array(pieces, dtype=object))
    for piece, cdt in zip(pieces, cdts):
        for t in _polys(cdt):
            if t.area < 1e-6:
                continue
            if not piece.buffer(1e-6).covers(t.representative_point()):
                continue
            out.append([(float(x), float(z)) for x, z in list(t.exterior.coords)[:3]])
    return out


def _grid_pieces(poly, cell: float):
    minx, minz, maxx, maxz = poly.bounds
    xs = np.arange(math.floor(minx / cell) * cell, maxx, cell)
    zs = np.arange(math.floor(minz / cell) * cell, maxz, cell)
    X, Z = np.meshgrid(xs, zs)
    boxes = shapely.box(X.ravel(), Z.ravel(), X.ravel() + cell, Z.ravel() + cell)
    pieces = shapely.intersection(boxes, poly)
    out = []
    for p in pieces:
        out.extend(_polys(p))
    return out


def _densify(poly, step: float):
    return shapely.segmentize(poly, step)


def _boundary_edges(tris_xz) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]]:
    """Edges used once (by xz) in a triangle set, with the third vertex (to know the inside)."""
    count: dict = {}
    for t in tris_xz:
        for i in range(3):
            a, b, c = t[i], t[(i + 1) % 3], t[(i + 2) % 3]
            ka = (round(a[0] * 1000), round(a[1] * 1000))
            kb = (round(b[0] * 1000), round(b[1] * 1000))
            key = (ka, kb) if ka <= kb else (kb, ka)
            if key in count:
                count[key] = None
            else:
                count[key] = (a, b, c)
    return [v for v in count.values() if v is not None]


# ---------------------------------------------------------------------------------------------
# Lane / stair profile model
# ---------------------------------------------------------------------------------------------
class LaneModel:
    def __init__(self, poly, R: SurveyRaster, X, Z, lift: float, stair_grade: float):
        P = np.array(poly.exterior.coords)
        self.mean = P.mean(0)
        _, _, vt = np.linalg.svd(P - self.mean, full_matrices=False)
        self.ax = vt[0]
        inside = shapely.contains_xy(poly, X, Z)
        sx = (X[inside] - self.mean[0]) * self.ax[0] + (Z[inside] - self.mean[1]) * self.ax[1]
        hv = R.h[inside]
        s_proj = (P - self.mean) @ self.ax
        self.s0, self.s1 = float(s_proj.min()), float(s_proj.max())
        bins = np.arange(self.s0, self.s1 + 0.25, 0.25)
        self.ss = bins
        prof = np.full(len(bins), np.nan)
        b_id = np.clip(np.round((sx - self.s0) / 0.25).astype(int), 0, len(bins) - 1)
        spread = np.zeros(len(bins))
        for k in np.unique(b_id):
            vals = hv[b_id == k]
            prof[k] = np.percentile(vals, 60)
            spread[k] = np.percentile(vals, 90) - np.percentile(vals, 10)
        ok = np.isfinite(prof)
        if ok.sum() < 2:
            prof = np.full(len(bins), float(np.nanmedian(hv)) if len(hv) else float(R.sample(*self.mean)))
        else:
            prof = np.interp(bins, bins[ok], prof[ok])
        prof = ndimage.median_filter(prof, 5, mode="nearest")
        self.prof = prof + lift
        self.cross_spread = float(np.median(spread[ok])) if ok.any() else 0.0

        # flights: runs steeper than stair_grade (profile smoothed over 1 m) with a real rise
        sm = ndimage.uniform_filter1d(prof, 5, mode="nearest")
        grade = np.gradient(sm, 0.25)
        steep = np.abs(grade) > stair_grade
        runs, i = [], 0
        while i < len(steep):
            if steep[i]:
                j = i
                while j + 1 < len(steep) and steep[j + 1]:
                    j += 1
                runs.append([i, j])
                i = j + 1
            else:
                i += 1
        merged: list[list[int]] = []
        for r in runs:  # join flights separated by less than 0.75 m going the same way
            if merged and (r[0] - merged[-1][1]) * 0.25 < 0.75 and np.sign(grade[r[0]]) == np.sign(grade[merged[-1][1]]):
                merged[-1][1] = r[1]
            else:
                merged.append(list(r))
        self.flights = []
        for a, b in merged:
            sa, sb = float(bins[a]), float(bins[min(b + 1, len(bins) - 1)])
            ya, yb = float(np.interp(sa, bins, self.prof)), float(np.interp(sb, bins, self.prof))
            rise = yb - ya
            if abs(rise) < 0.25 or sb - sa < 0.3:
                continue
            n = max(2, int(round(abs(rise) / RISER_TARGET)))
            # Equal risers, each placed where the (monotone) surveyed profile crosses its
            # mid-height, so the flight follows a profile that steepens or eases.
            seg = (bins >= sa) & (bins <= sb)
            s_seg = bins[seg]
            p_seg = self.prof[seg] * np.sign(rise)
            p_seg = np.maximum.accumulate(p_seg) + np.arange(len(p_seg)) * 1e-6
            levels = (ya + (np.arange(n) + 0.5) * rise / n) * np.sign(rise)
            r_s = np.interp(levels, p_seg, s_seg)
            # Survey noise can bunch risers together; keep a walkable going where the
            # flight has room for it (forward then backward pass inside [sa, sb]).
            min_go = min(0.25, (sb - sa) / n)
            for k in range(1, n):
                r_s[k] = max(r_s[k], r_s[k - 1] + min_go)
            r_s[-1] = min(r_s[-1], sb - min_go / 2)
            for k in range(n - 2, -1, -1):
                r_s[k] = min(r_s[k], r_s[k + 1] - min_go)
            goings = np.diff(r_s)
            self.flights.append({"s_a": sa, "s_b": sb, "y_a": ya, "y_b": yb, "risers": n,
                                 "riser_m": abs(rise) / n, "riser_s": [float(v) for v in r_s],
                                 "min_going_m": float(goings.min()) if len(goings) else 0.0,
                                 "too_steep": bool((sb - sa) / n < 0.22)})

    def s_of(self, x, z):
        return (np.asarray(x) - self.mean[0]) * self.ax[0] + (np.asarray(z) - self.mean[1]) * self.ax[1]

    def ramp_y(self, s):
        return np.interp(s, self.ss, self.prof)

    def flight_at(self, s: float):
        for f in self.flights:
            if f["s_a"] <= s < f["s_b"]:
                return f
        return None

    def tread_y(self, f, s: float) -> float:
        k = int(np.searchsorted(f["riser_s"], s, side="right"))
        return f["y_a"] + k * (f["y_b"] - f["y_a"]) / f["risers"]

    def y_at(self, s: float) -> float:
        f = self.flight_at(s)
        return self.tread_y(f, s) if f else float(self.ramp_y(s))

    def cuts(self):
        """Cross-section positions: every riser, plus every 1 m along ramps."""
        cs = set()
        for f in self.flights:
            for r in f["riser_s"]:
                cs.add(round(r, 4))
            cs.add(round(f["s_a"], 4))
            cs.add(round(f["s_b"], 4))
        for s in np.arange(self.s0, self.s1, 1.0):
            if self.flight_at(float(s)) is None:
                cs.add(round(float(s), 4))
        return sorted(c for c in cs if self.s0 < c < self.s1)


# ---------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--kerb-height", type=float, default=0.15, help="Footway kerb above the carriageway (m, default 0.15)")
    ap.add_argument("--stair-grade", type=float, default=0.20, help="Lane profile grade above which it is a stair flight (default 0.20)")
    ap.add_argument("--margin", type=float, default=40.0, help="Metres beyond the 100 m block square to build (default 40)")
    args = ap.parse_args()

    out_dir = ROOT / "assets/city/csdi_roads"
    out_dir.mkdir(parents=True, exist_ok=True)
    gj_p = ROOT / "tools/source/city/csdi" / args.block / "hyd_pavement_polygons.geojson"
    if not gj_p.exists():
        raise SystemExit(f"Missing {gj_p}")
    gj = json.loads(gj_p.read_text(encoding="utf-8"))
    dist = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    proj = dist["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])
    index = json.loads((ROOT / "assets/city/city_index.json").read_text(encoding="utf-8"))
    blk = next(b for b in index["blocks"] if b["name"] == args.block)
    cx, cz = float(blk["center"][0]), float(blk["center"][2])
    half = 50.0 + args.margin
    rect = (cx - half, cz - half, cx + half, cz + half)
    area = box(*rect)

    print(f"survey raster for {rect} ...", flush=True)
    R = SurveyRaster((rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4), res=0.25)
    X, Z = R.node_xz()

    # ---- polygons, clipped to the build area -------------------------------------------------
    feats = []
    for f in gj.get("features", []):
        pr = f.get("properties") or {}
        if int(pr.get("LVL") or 0) != 0:
            continue
        ft = int(pr.get("FEAT_TYPE") or 0)
        if ft not in (1, 2, 6):
            continue
        g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack([(c[:, 0] - lon0) * mx, -(c[:, 1] - lat0) * mz]))
        g = g.buffer(0).intersection(area)
        for p in _polys(g):
            if p.area >= 0.5:
                feats.append({"ft": ft, "paver": str(pr.get("PAVER_TYPE") or ""), "uid": pr.get("PG_UID"), "poly": p})
    # Overlapping polygons: carriageway wins over footway wins over lane, so each spot has one surface.
    taken = None
    for rank in (1, 2, 6):
        for fe in [f for f in feats if f["ft"] == rank]:
            if taken is not None:
                fe["poly"] = fe["poly"].difference(taken).buffer(0)
            taken = fe["poly"] if taken is None else unary_union([taken, fe["poly"]])
    feats = [dict(f, poly=p) for f in feats for p in _polys(f["poly"]) if p.area >= 0.5]

    # Hand-measured walls, flights and plaza steps (site_features.json), cut out of the
    # polygons they replace so each spot still has exactly one surface.
    site = None
    site_fp = None
    site_p = ROOT / "tools/source/city/csdi" / args.block / "site_features.json"
    if site_p.exists():
        site = SiteFeatures(site_p, R, LIFT + args.kerb_height)
        site_fp = site.plan(unary_union([f["poly"] for f in feats if f["ft"] == 2]))
        feats = [dict(f, poly=p) for f in feats for p in _polys(f["poly"].difference(site_fp).buffer(0)) if p.area >= 0.05]
        shapely.prepare(site_fp)
        print(f"site features from {site_p.relative_to(ROOT)}: footprint {site_fp.area:.0f} m2, "
              f"plaza plane rms {site.zone_rms:.3f} m", flush=True)

    mask = {ft: np.zeros(X.shape, bool) for ft in (1, 2, 6)}
    for fe in feats:
        mask[fe["ft"]] |= shapely.contains_xy(fe["poly"], X, Z)
    cw_field = R.masked_smooth(mask[1], 1.5) if mask[1].any() else R.h
    fw_field = R.masked_smooth(mask[2], 0.75) if mask[2].any() else R.h
    zone_xz = site.zone_xz.buffer(0.05) if site is not None else None

    def footway_y(xs, zs):
        """Footway surface: smoothed survey plus kerb, or the fitted plane inside a level zone."""
        xs, zs = np.asarray(xs, float), np.asarray(zs, float)
        ys = R.bilinear(fw_field, xs, zs) + LIFT + args.kerb_height
        if zone_xz is not None:
            inz = shapely.contains_xy(zone_xz, xs, zs)
            ys = np.where(inz, site.zone_y(xs, zs) + LIFT + args.kerb_height, ys)
        return ys

    mesh = Mesh(MAT_COLORS)
    stats = {"carriageway": 0, "footway": 0, "lane": 0, "stair_polys": 0, "flights": 0, "risers": 0,
             "edge_faces": 0, "retaining_wall_m": 0.0}
    lanes_meta = []

    def outside_floor(a, b, inside_pt, top_y):
        """Lowest survey just outside edge a-b (0.3-1.5 m out), for the edge face's bottom."""
        mxp, mzp = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ex, ez = b[0] - a[0], b[1] - a[1]
        L = math.hypot(ex, ez) or 1.0
        nx, nz = -ez / L, ex / L
        if (inside_pt[0] - mxp) * nx + (inside_pt[1] - mzp) * nz > 0:
            nx, nz = -nx, -nz
        ds = np.array([0.3, 0.6, 1.0, 1.5])
        ys = R.sample(mxp + nx * ds, mzp + nz * ds)
        return (nx, nz), min(top_y - 0.25, float(ys.min()) - 0.10)

    def edge_faces(tris3d, ft: int):
        tris_xz = [[(p[0], p[2]) for p in t] for t in tris3d]
        ymap = {}
        for t in tris3d:
            for p in t:
                ymap.setdefault((round(p[0] * 1000), round(p[2] * 1000)), []).append(p[1])
        for a, b, c in _boundary_edges(tris_xz):
            if site_fp is not None and site_fp.boundary.distance(shapely.Point(a)) < 0.02 \
                    and site_fp.boundary.distance(shapely.Point(b)) < 0.02:
                continue  # closed by the site feature's own wall or riser
            ya = max(ymap[(round(a[0] * 1000), round(a[1] * 1000))])
            yb = max(ymap[(round(b[0] * 1000), round(b[1] * 1000))])
            (nx, nz), floor_y = outside_floor(a, b, c, min(ya, yb))
            drop = min(ya, yb) - floor_y
            mat = "retaining_concrete" if drop > WALL_AT else "kerb_granite"
            if ft == 1:  # carriageway: short apron only, closes the gap to the cut-out ground
                floor_y = min(ya, yb) - 0.35
                mat = "kerb_granite"
            mesh.wall(mat, a, b, ya, yb, floor_y, floor_y, nx, nz)
            stats["edge_faces"] += 1
            if mat == "retaining_concrete":
                stats["retaining_wall_m"] += math.hypot(b[0] - a[0], b[1] - a[1])

    for fe in feats:
        ft, poly = fe["ft"], fe["poly"]
        if ft in (1, 2):
            field = cw_field if ft == 1 else fw_field
            lift = LIFT + (args.kerb_height if ft == 2 else 0.0)
            mat = "cw_asphalt" if ft == 1 else ("fw_clay_brick" if fe["paver"] == "C" else "fw_stone_slab")
            pieces = _grid_pieces(_densify(poly, 1.0), 2.0 if ft == 1 else 1.0)
            tris3d = []
            for t in _triangles(pieces):
                xs = np.array([p[0] for p in t])
                zs = np.array([p[1] for p in t])
                ys = footway_y(xs, zs) if ft == 2 else R.bilinear(field, xs, zs) + lift
                tri = [(float(xs[i]), float(ys[i]), float(zs[i])) for i in range(3)]
                mesh.tri(mat, *tri)
                tris3d.append(tri)
            edge_faces(tris3d, ft)
            stats["carriageway" if ft == 1 else "footway"] += 1
            continue

        # ---- lane / stair -----------------------------------------------------------------
        lm = LaneModel(poly, R, X, Z, LIFT + args.kerb_height, args.stair_grade)
        stats["lane"] += 1
        if lm.flights:
            stats["stair_polys"] += 1
            stats["flights"] += len(lm.flights)
            stats["risers"] += sum(f["risers"] for f in lm.flights)
        lanes_meta.append({"pg_uid": fe["uid"], "area_m2": round(poly.area, 1),
                           "walk_range_m": [round(float(lm.prof.min()), 2), round(float(lm.prof.max()), 2)],
                           "cross_spread_m": round(lm.cross_spread, 2),
                           "flights": [{k: (round(v, 3) if isinstance(v, float) else [round(r, 3) for r in v] if isinstance(v, list) else v)
                                       for k, v in f.items()} for f in lm.flights]})
        cuts = lm.cuts()
        edges = [lm.s0 - 1.0] + cuts + [lm.s1 + 1.0]
        tx, tz = -lm.ax[1], lm.ax[0]
        far = 200.0
        dpoly = _densify(poly, 1.0)
        tris3d = []
        for s_lo, s_hi in zip(edges[:-1], edges[1:]):
            strip = Polygon([tuple(lm.mean + lm.ax * s_lo + np.array([tx, tz]) * -far),
                             tuple(lm.mean + lm.ax * s_hi + np.array([tx, tz]) * -far),
                             tuple(lm.mean + lm.ax * s_hi + np.array([tx, tz]) * far),
                             tuple(lm.mean + lm.ax * s_lo + np.array([tx, tz]) * far)])
            pieces = _polys(dpoly.intersection(strip))
            for piece in pieces:
                sc = float(lm.s_of(*piece.representative_point().coords[0]))
                f = lm.flight_at(sc)
                for t in _triangles([piece]):
                    if f is not None:
                        y = lm.tread_y(f, sc)
                        tri = [(p[0], y, p[1]) for p in t]
                        mesh.tri("stairs_granite", *tri)
                    else:
                        tri = [(p[0], float(lm.ramp_y(lm.s_of(*p))), p[1]) for p in t]
                        mesh.tri("lane_concrete", *tri)
                    tris3d.append(tri)
        # risers / level changes at each cut, across the polygon's width
        for s in cuts:
            y_lo, y_hi = lm.y_at(s - 1e-3), lm.y_at(s + 1e-3)
            if abs(y_hi - y_lo) < 0.01:
                continue
            line = shapely.LineString([tuple(lm.mean + lm.ax * s + np.array([tx, tz]) * -far),
                                       tuple(lm.mean + lm.ax * s + np.array([tx, tz]) * far)])
            seg = poly.intersection(line)
            parts = [seg] if seg.geom_type == "LineString" else [g for g in getattr(seg, "geoms", []) if g.geom_type == "LineString"]
            # face toward the lower side
            ox, oz = (-lm.ax[0], -lm.ax[1]) if y_hi > y_lo else (lm.ax[0], lm.ax[1])
            top, bot = max(y_lo, y_hi), min(y_lo, y_hi)
            for part in parts:
                cs = list(part.coords)
                if len(cs) >= 2:
                    mesh.wall("riser_shadow", cs[0], cs[-1], top, top, bot, bot, ox, oz)
        edge_faces(tris3d, 6)

    site_stats = None
    if site is not None:
        site_stats = site.build(mesh, _triangles, footway_y)
        print(f"  site: {site_stats}", flush=True)

    # ---- ground: survey on a 1 m grid, pavement cut out ------------------------------------
    ground = Mesh({"survey_ground": GROUND_COLOR})
    paved = unary_union([f["poly"] for f in feats] + ([site_fp] if site_fp is not None else [])) if feats else None
    cell = 1.0
    xs = np.arange(rect[0], rect[2], cell)
    zs = np.arange(rect[1], rect[3], cell)
    GX, GZ = np.meshgrid(xs, zs)
    boxes = shapely.box(GX.ravel(), GZ.ravel(), GX.ravel() + cell, GZ.ravel() + cell)
    if paved is not None:
        shapely.prepare(paved)
        hit = shapely.intersects(paved, boxes)
    else:
        hit = np.zeros(len(boxes), bool)
    # full cells: two triangles on the diagonal that best fits the survey at the cell centre
    full = np.where(~hit)[0]
    x0, z0 = GX.ravel()[full], GZ.ravel()[full]
    h00, h10 = R.sample(x0, z0), R.sample(x0 + cell, z0)
    h11, h01 = R.sample(x0 + cell, z0 + cell), R.sample(x0, z0 + cell)
    hc = R.sample(x0 + cell / 2, z0 + cell / 2)
    diag_a = np.abs((h00 + h11) / 2 - hc) <= np.abs((h10 + h01) / 2 - hc)
    for k in range(len(full)):
        a = (float(x0[k]), float(h00[k]), float(z0[k]))
        b = (float(x0[k] + cell), float(h10[k]), float(z0[k]))
        c = (float(x0[k] + cell), float(h11[k]), float(z0[k] + cell))
        d = (float(x0[k]), float(h01[k]), float(z0[k] + cell))
        if diag_a[k]:
            ground.tri("survey_ground", a, b, c)
            ground.tri("survey_ground", a, c, d)
        else:
            ground.tri("survey_ground", a, b, d)
            ground.tri("survey_ground", b, c, d)
    # partial cells: cell minus pavement, triangulated, survey height per vertex
    part_boxes = boxes[hit]
    rest = shapely.difference(part_boxes, paved) if paved is not None else part_boxes
    pieces = []
    for p in rest:
        pieces.extend(q for q in _polys(p) if q.area > 0.02)  # drop hairline slivers along pavement edges
    for t in _triangles(pieces):
        ys = R.sample(np.array([p[0] for p in t]), np.array([p[1] for p in t]))
        ground.tri("survey_ground", *[(t[i][0], float(ys[i]), t[i][1]) for i in range(3)])

    # ---- street-kit kerbs that no CSDI carriageway edge supports (hidden by the preview) ----
    kit_kerbs = None
    if STREET_LAYOUT.exists():
        cw_edge = unary_union([f["poly"] for f in feats if f["ft"] == 1]).boundary
        rbox = box(*rect)
        kit_kerbs = []
        for cor in json.loads(STREET_LAYOUT.read_text())["corridors"].values():
            for p, q in cor.get("curb", []):
                seg = LineString([p, q])
                if rbox.contains(seg) and cw_edge.distance(seg.interpolate(0.5, normalized=True)) > KIT_KERB_TOL:
                    kit_kerbs.append([round(float(v), 3) for v in (*p, *q)])
        print(f"  street kit: {len(kit_kerbs)} kerbstone segments off every CSDI carriageway edge", flush=True)

    # ---- write ------------------------------------------------------------------------------
    obj_p = out_dir / f"{args.block}_csdi_roads.obj"
    n_tris = mesh.write(obj_p, out_dir / f"{args.block}_csdi_roads.mtl", MAT_COLORS, args.block)
    g_obj = out_dir / f"{args.block}_survey_ground.obj"
    n_ground = ground.write(g_obj, out_dir / f"{args.block}_survey_ground.mtl", {"survey_ground": GROUND_COLOR}, f"{args.block}_ground")
    meta = {
        "block": args.block,
        "source": "HyD CSDI pavement polygons + Lands Department TERRAIN(TB) survey TIN (rasterised 0.25 m)",
        "build_rect_xz": [round(v, 3) for v in rect],
        "survey_triangles": R.triangles,
        "survey_spikes_flattened": R.spikes_removed,
        "kerb_height_m": args.kerb_height,
        "stair_grade_threshold": args.stair_grade,
        "polygons": {k: stats[k] for k in ("carriageway", "footway", "lane")},
        "stair_polys": stats["stair_polys"],
        "flights": stats["flights"],
        "risers": stats["risers"],
        "retaining_wall_m": round(stats["retaining_wall_m"], 1),
        "triangles": n_tris,
        "triangles_by_material": {k: len(v) for k, v in mesh.tris.items()},
        "ground_obj": g_obj.name,
        "ground_triangles": n_ground,
        "lanes": lanes_meta,
        "site_features": ({"spec": str(site_p.relative_to(ROOT)), **site_stats} if site_stats else None),
        # [x0, z0, x1, z1] street-kit kerb segments the preview hides (None: layout.json not available)
        "street_kit_kerbs_hidden_xz": kit_kerbs,
    }
    (out_dir / f"{args.block}_csdi_roads_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"BAKED {obj_p.relative_to(ROOT)}: {len(feats)} polygons, {stats['stair_polys']} stair lanes / "
          f"{stats['flights']} flights / {stats['risers']} risers, {stats['retaining_wall_m']:.0f} m retaining wall, "
          f"{n_tris} tris; ground {n_ground} tris")
    for lane in lanes_meta:
        flag = " TOO STEEP FOR ONE STRAIGHT FLIGHT (check Street View)" if any(f["too_steep"] for f in lane["flights"]) else ""
        print(f"  lane {lane['pg_uid']}: {lane['walk_range_m'][0]}-{lane['walk_range_m'][1]} m, "
              f"{len(lane['flights'])} flights{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
