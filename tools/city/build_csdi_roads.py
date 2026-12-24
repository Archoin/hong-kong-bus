#!/usr/bin/env python3
"""Build carriageway, footway, lane/stair and ground meshes from the survey: per 100 m tile, or per block.

Stage 1 of the city rebuild (docs/CITY_GROUND_STAGE1.md): `build_tile(tile)` builds tile
block_<i>_<j> (x [100 i, 100 i + 100), z [100 j, 100 j + 100)) over the tile plus a margin, clips every
triangle to the tile square, and writes assets/city/ground/<tile>.glb (meshes Roads and Ground),
<tile>_meta.json (with inputs_sha256) and tools/cache/ground_facts/<tile>.npz. Run many with
tools/city/build_ground.py. Nothing a tile computes depends on where its edge is: polygons come from the
whole-city file with the overlap priority resolved on whole polygons, lane/stair profiles are fitted per
whole polygon (the survey raster is extended to hold them, capped at 400 m), every site file near the
tile is used, and smoothing sees the margin. The legacy CLI below (no --tile) still writes the old
per-block OBJ outputs for the previews.

Inputs
  * HyD CSDI pavement polygons (LVL 0; every FEAT_TYPE: 1, 8, 23 carriageway; 2, 3, 9, 24, 13, 31, 32 footway; 7 run-in; 6 lane / stair)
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
  * Stair pavement: a stretch of footway that tools/source/city/stairs/<block>.json marks "stairs"
    (stair_pavements.py: steep in the survey, seen as steps in Street View) is cut out of the footway
    and built like a lane by StairPavement: flights of standard steps with landings between them,
    square to the pavement, on the surveyed slope. An unanswered or "no stairs" stretch stays smooth.
  * Every pedestrian edge gets a face down to the lowest survey just outside it: a kerb
    next to the road, a retaining wall where the path sits on a wall top.
  * Ground: the same survey on a 1 m grid over the block plus --margin, with the pavement
    polygons cut out so the ground can never poke through a road or footway.

Legacy outputs (assets/city/csdi_roads/)
  <block>_csdi_roads.obj/.mtl, <block>_survey_ground.obj/.mtl, <block>_csdi_roads_meta.json

Usage:
  .venv-city/bin/python tools/city/build_csdi_roads.py block_-1_1          # legacy OBJ outputs
  .venv-city/bin/python tools/city/build_csdi_roads.py block_-1_1 --tile   # stage 1 tile outputs
Data: CSDI HyD pavement polygons; Lands Department 3D Visualisation Map terrain, via DATA.GOV.HK.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy import ndimage
from scipy.optimize import isotonic_regression
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from survey_surface import DATUM, SurveyRaster, street_shift  # noqa: E402
from site_features import MATERIALS as SITE_MATERIALS, SiteFeatures  # noqa: E402
from gap_fills import gap_fills  # noqa: E402
from ground_facts import tile_rect  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

MAT_COLORS = {
    "cw_asphalt":         (0.22, 0.24, 0.27),  # matte charcoal asphalt
    "fw_clay_brick":      (0.58, 0.37, 0.32),  # matte muted terracotta
    "fw_stone_slab":      (0.64, 0.63, 0.60),  # matte light grey stone
    "fw_concrete":        (0.57, 0.56, 0.53),  # matte pale concrete (rigid / concrete islands)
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
        # Ground-facts class of every triangle (parallel to tris); builders set `cur` before emitting.
        self.cls: dict[str, list[int]] = {m: [] for m in materials}
        self.cur = 0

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
        self.cls[mat].append(self.cur)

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
            self.cls[mat].append(self.cur)

    def quad(self, mat: str, p0, p1, p2, p3) -> None:
        """Quad as given: counter-clockwise seen from the side it faces."""
        a, b, c, d = (self.v(mat, *p) for p in (p0, p1, p2, p3))
        self.tris[mat] += [(a, b, c), (a, c, d)]
        self.cls[mat] += [self.cur, self.cur]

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

    def arrays(self):
        """{material: (triangles (n,3,3) xyz, corner normals (n,3,3), class codes (n,))}."""
        mats = [m for m, tl in self.tris.items() if tl]
        if not mats:
            return {}
        faces = np.array([t for m in mats for t in self.tris[m]], dtype=np.int64)
        corner_n = self._normals(faces)
        V = np.asarray(self.verts, float)
        out, k = {}, 0
        for m in mats:
            n = len(self.tris[m])
            out[m] = (V[faces[k:k + n] - 1], corner_n[k:k + n], np.array(self.cls[m], np.uint8))
            k += n
        return out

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


def _triangles(pieces, owners=None, min_piece: float = 1e-4):
    """Constrained Delaunay triangles of each piece (xz), only those inside it. With `owners` (one tag per
    piece) it returns (triangles, tag of each triangle's piece). Pieces smaller than `min_piece` m2 are dropped."""
    out, own = [], []
    keep = [k for k, p in enumerate(pieces) if p is not None and not p.is_empty and p.area > min_piece]
    if not keep:
        return (out, own) if owners is not None else out
    pieces = [pieces[k] for k in keep]
    cdts = shapely.constrained_delaunay_triangles(np.array(pieces, dtype=object))
    for k, piece, cdt in zip(keep, pieces, cdts):
        for t in _polys(cdt):
            if t.area < 1e-6:
                continue
            if not piece.buffer(1e-6).covers(t.representative_point()):
                continue
            out.append([(float(x), float(z)) for x, z in list(t.exterior.coords)[:3]])
            if owners is not None:
                own.append(owners[k])
    return (out, own) if owners is not None else out


def _grid_pieces(poly, cell: float, win=None):
    """Pieces of poly on an absolute `cell` grid. `win` (x0, z0, x1, z1) restricts the cells; the
    window must lie on the grid so a clipped polygon gives the same pieces as an unclipped one."""
    if win is not None:
        poly = poly.intersection(box(*win))
        if poly.is_empty:
            return []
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
    """Extra points along the edges. In a hair-thin spike the rounded points can cross, and the polygon then loses
    most of its area without an error (block_-16_1: 291 m2 of pavement), so such a polygon is snapped to 0.1 mm first."""
    d = shapely.segmentize(poly, step)
    if not d.is_valid or abs(d.area - poly.area) > 1e-3:
        d = shapely.segmentize(shapely.set_precision(poly, 1e-4), step)
        if not d.is_valid or abs(d.area - poly.area) > 0.05:
            raise GroundBuildError(f"polygon at {poly.centroid.x:.1f}, {poly.centroid.y:.1f} breaks when its edges are divided")
    return d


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


def _slice(R, bounds):
    """Index slice (rows, cols) of the raster nodes inside bounds (x0, z0, x1, z1)."""
    i0 = max(int(math.floor((bounds[0] - R.x0) / R.res)) - 1, 0)
    i1 = min(int(math.ceil((bounds[2] - R.x0) / R.res)) + 2, R.nx)
    j0 = max(int(math.floor((bounds[1] - R.z0) / R.res)) - 1, 0)
    j1 = min(int(math.ceil((bounds[3] - R.z0) / R.res)) + 2, R.nz)
    return slice(j0, j1), slice(i0, i1)


# ---------------------------------------------------------------------------------------------
# Lane / stair profile model
# ---------------------------------------------------------------------------------------------
class LaneModel:
    def __init__(self, poly, R: SurveyRaster, X, Z, lift: float, stair_grade: float):
        # The axis runs uphill along the lane, from the ring without its closing duplicate, so the
        # model does not depend on which vertex the ring starts at, and treads are laid from the
        # bottom of each flight as a real stair is.
        P = np.array(poly.exterior.coords)[:-1]
        self.mean = P.mean(0)
        _, _, vt = np.linalg.svd(P - self.mean, full_matrices=False)
        ax = vt[0]
        sl = _slice(R, poly.bounds)
        Xs, Zs = X[sl], Z[sl]
        inside = shapely.contains_xy(poly, Xs, Zs)
        hv = R.h[sl][inside]
        sx = (Xs[inside] - self.mean[0]) * ax[0] + (Zs[inside] - self.mean[1]) * ax[1]
        if len(hv) >= 2 and np.polyfit(sx, hv, 1)[0] < 0:
            ax, sx = -ax, -sx
        self.ax = ax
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


STAIRS_DIR = ROOT / "tools/source/city/stairs"
STEP_GOING = 0.30        # m, tread depth of a standard public stair
STEP_GOING_MIN = 0.27    # a flight drawn shorter than this by the survey is lengthened into its landings
LANDING_SLOPE = 0.05     # landings fall 1 in 20
LANDING_MIN = 1.0        # m, shortest mean landing before flights are made longer instead
FLIGHT_RISERS = (5, 8, 12, 16)   # risers per flight, the first that leaves room for landings
STEP_GOING_SHORT, RISER_MAX = 0.25, 0.18   # steepest steps built, for a raised stair the survey leaves little room
RAIL_H, RAIL_POST, RAIL_BAR = 1.0, 1.5, 0.15   # m, railing height above the steps, spacing of posts and bars
STAIR_RUN_GRADE = 0.12   # inside a confirmed stretch, slope from which the surface is stepped
DIP_MAX, RISER_LOW = 0.05, 0.13   # m, survey dip between two flights that is taken for noise; lowest step worth building
STAIR_END = 1.5          # m of smooth pavement kept in the stretch at each end


class StairPavement(LaneModel):
    """A stretch of footway that is a stair. The survey gives its slope but blurs steps and landings into
    one even climb, so the climb is divided into equal rises, each a flight of standard steps between two
    half landings. How many steps a flight has is a rule (FLIGHT_RISERS), not a measurement.

    The record can say more: `steps`, a flight mapped with its number of steps, is built as that one flight;
    `landing`, the photo shows a landing part-way up;
    `raised`, a stair up to a walkway held by a wall above the road, takes its level from the crest across the
    width, because the survey blurs the wall's face into the outer part of the pavement."""

    def __init__(self, poly, axis, R: SurveyRaster, X, Z, lift: float, rec=None):
        rec = rec or {}
        self.mean = np.array([poly.centroid.x, poly.centroid.y])
        self.ax = np.asarray(axis, float) / np.hypot(*axis)
        sl = _slice(R, poly.bounds)
        Xs, Zs = X[sl], Z[sl]
        inside = shapely.contains_xy(poly, Xs, Zs)
        hv, sx = R.h[sl][inside], self.s_of(Xs[inside], Zs[inside])
        sp = self.s_of(*np.array(poly.exterior.coords).T)
        self.s0, self.s1 = float(sp.min()), float(sp.max())
        bins = np.arange(self.s0, self.s1 + 0.25, 0.25)
        b_id = np.clip(np.round((sx - self.s0) / 0.25).astype(int), 0, len(bins) - 1)
        prof, spread = np.full(len(bins), np.nan), []
        low, high = prof.copy(), prof.copy()
        for k in np.unique(b_id):
            v = hv[b_id == k]
            prof[k] = np.percentile(v, 85) if rec.get("raised") else np.median(v)
            low[k], high[k] = np.percentile(v, 15), np.percentile(v, 85)
            spread.append(np.percentile(v, 90) - np.percentile(v, 10))
        ok = np.isfinite(prof)
        if ok.sum() < 4:
            raise GroundBuildError(f"stair pavement at {self.mean.round(1).tolist()}: too small for a profile")
        prof = ndimage.uniform_filter1d(ndimage.median_filter(np.interp(bins, bins[ok], prof[ok]), 5, mode="nearest"), 3, mode="nearest") + lift
        if rec.get("raised"):                               # level once it is up, until the road reaches it
            prof = np.maximum.accumulate(prof)
        self.cross_spread = float(np.median(spread))
        grade = np.gradient(ndimage.uniform_filter1d(prof, 5, mode="nearest"), 0.25)
        lab, n = ndimage.label(ndimage.binary_closing(np.pad(grade > STAIR_RUN_GRADE, 4), iterations=2)[4:-4])
        p = lambda s: float(np.interp(s, bins, prof))
        spans = [np.nonzero(lab == k)[0] for k in range(1, n + 1)]
        # the survey may dip between two flights (a planter, a doorway); a stair that only climbs has a landing there
        if len(spans) > 1 and any(prof[b[0]] < prof[min(a[-1] + 1, len(prof) - 1)] - DIP_MAX for a, b in zip(spans[:-1], spans[1:])):
            a, b = spans[0][0], min(spans[-1][-1] + 2, len(prof))
            prof[a:b] = isotonic_regression(prof[a:b]).x
            grade = np.gradient(ndimage.uniform_filter1d(prof, 5, mode="nearest"), 0.25)
            lab, n = ndimage.label(ndimage.binary_closing(np.pad(grade > STAIR_RUN_GRADE, 4), iterations=2)[4:-4])
            spans = [np.nonzero(lab == k)[0] for k in range(1, n + 1)]
        runs = []
        for i in spans:
            sa, sb = float(bins[i[0]]), float(bins[min(i[-1] + 1, len(bins) - 1)])
            short = (p(sb) - p(sa)) / (RISER_MAX if rec.get("raised") else RISER_TARGET) * (STEP_GOING_SHORT if rec.get("raised") else STEP_GOING_MIN) - (sb - sa)
            if rec.get("landing"):                          # a landing the photo shows needs its own metre
                short += LANDING_MIN + 0.2
            if short > 0:                                   # too steep to walk as surveyed: use part of the landings
                sa, sb = max(sa - short / 2, self.s0 + 0.1), min(sb + short / 2, self.s1 - 0.1)
            if p(sb) - p(sa) >= 1.5 * RISER_TARGET:
                if runs and sa < runs[-1][1]:
                    sa = runs[-1][1]
                runs.append((sa, sb))
        if rec.get("steps"):
            runs = []
        final = []
        self.flights, knots = [], []                        # knots: the landings' own levels, replacing the profile inside a run
        for sa, sb in runs:
            first = len(self.flights), len(knots)
            self._fill(sa, sb, p, bins, prof, rec, knots)
            tight = min(q["min_going_m"] for q in self.flights[first[0]:])
            if tight < STEP_GOING_SHORT:                    # the survey bunches the climb: more room for the flights that lack it
                need = sum(q["risers"] for q in self.flights[first[0]:]) * STEP_GOING_MIN + (LANDING_MIN if len(self.flights) - first[0] > 1 else 0)
                more = max(0.0, need - (sb - sa)) / 2
                lo, hi = (max([r[1] for r in runs if r[1] <= sa] + [self.s0 + 0.1]), min([r[0] for r in runs if r[0] >= sb] + [self.s1 - 0.1]))
                sa, sb = max(sa - more, lo), min(sb + more, hi)
                sa, sb = max(lo, min(sa, sb - need)), min(hi, max(sb, sa + need))   # room left over at one end only
                del self.flights[first[0]:], knots[first[1]:]
                self._fill(sa, sb, p, bins, prof, rec, knots, fit=True)
            final.append((sa, sb))
        runs = final
        if rec.get("steps"):
            # one mapped flight: from the lower pavement's level to the upper one's, centred on the mapped line
            low, high = (np.interp(bins, bins[ok], v[ok]) + lift for v in (low, high))
            mid = float(np.mean(self.s_of(*np.array(rec["line"], float).T)))
            half = rec["steps"] * STEP_GOING / 2
            ya, yb = (float(np.median(v[(bins >= s - 0.4) & (bins <= s + 0.4)])) for v, s in ((low, mid - half - 0.2), (high, mid + half + 0.2)))
            m = max(rec["steps"], int(math.ceil((yb - ya) / RISER_MAX - 1e-6)))
            half, go = m * STEP_GOING / 2, STEP_GOING
            sa, sb = mid - half, mid + half
            self.flights.append({"s_a": sa, "s_b": sb, "y_a": ya, "y_b": yb, "risers": m, "riser_m": (yb - ya) / m,
                                 "riser_s": [float(sa + (q + 0.5) * go) for q in range(m)], "min_going_m": go, "too_steep": False})
            prof = np.where(bins < mid, np.minimum(low, ya), np.maximum(high, yb) if rec.get("raised") else high)
            runs, knots = [(sa, sb)], [(sa, ya), (sb, yb)]
        s_all, y_all = bins, prof
        for sa, sb in runs:
            keep = (s_all <= sa) | (s_all >= sb)
            s_all, y_all = s_all[keep], y_all[keep]
        if knots:
            ks, ky = np.array(knots).T
            order = np.argsort(np.r_[s_all, ks], kind="stable")
            s_all, y_all = np.r_[s_all, ks][order], np.r_[y_all, ky][order]
        self.ss, self.prof = s_all, y_all
        self.joints = [round(float(s), 4) for s, _ in knots]
        # over the last metre at each end the stair turns into the ordinary footway surface, so no lip is left
        first, last = (self.flights[0]["s_a"], self.flights[-1]["s_b"]) if self.flights else (self.s1, self.s0)
        self.blend = (min(1.0, max(0.05, first - self.s0)), min(1.0, max(0.05, self.s1 - last)))
        self.joints += [self.s0 + self.blend[0], self.s1 - self.blend[1]]

    def _fill(self, sa, sb, p, bins, prof, rec, knots, fit=False):
        """Flights and landings for one run, sa to sb."""
        rise, length = p(sb) - p(sa), sb - sa
        for per in FLIGHT_RISERS:
            K = max(1, int(round(rise / (per * RISER_TARGET))))
            if length / K - rise / K / RISER_TARGET * STEP_GOING >= LANDING_MIN:
                break
        if rec.get("landing") and rise >= 4 * RISER_LOW:   # lower climbs have no room for two flights
            K = max(K, 2)
        s_fine = np.arange(sa, sb, 0.05)
        h_fine = np.maximum.accumulate(np.interp(s_fine, bins, prof)) + np.arange(len(s_fine)) * 1e-7
        at = np.interp(p(sa) + rise * np.arange(1, K) / K, h_fine, s_fine)
        ends = [sa, *at.tolist(), sb]
        if fit:                                             # flights too short for their steps take length from the others
            part = np.diff(ends)
            least = min(rise / K / RISER_TARGET * STEP_GOING_MIN, length / K)
            spare = np.maximum(part - least, 0.0)
            part = np.maximum(part, least) - spare * (np.maximum(least - part, 0.0).sum() / max(spare.sum(), 1e-9))
            ends = [sa, *(sa + np.cumsum(part)[:-1]).tolist(), sb]
        for k, (a, b) in enumerate(zip(ends[:-1], ends[1:])):
            r = rise / K
            # steps higher than the standard only where a raised stair has no room for more of them
            target = RISER_MAX if rec.get("raised") and (b - a) < r / RISER_TARGET * STEP_GOING_MIN else RISER_TARGET
            m = max(2, int(round(r / target)))
            for _ in range(2):                          # the landings climb a little too, which can save a step
                f = min(m * STEP_GOING, b - a)
                if b - a - f < 0.6:                     # no room for a landing worth the name
                    f = b - a
                m = max(2, int(round((r - LANDING_SLOPE * (b - a - f)) / target)))
            f = f if f == b - a else m * STEP_GOING
            half = (b - a - f) / 2
            y0 = p(sa) + k * r
            ya, yb = y0 + LANDING_SLOPE * half, y0 + r - LANDING_SLOPE * half
            m = max(2, int(round((yb - ya) / target)))
            go = f / m
            self.flights.append({"s_a": a + half, "s_b": b - half, "y_a": ya, "y_b": yb, "risers": m, "riser_m": (yb - ya) / m,
                                 "riser_s": [float(a + half + (q + 0.5) * go) for q in range(m)], "min_going_m": float(go), "too_steep": bool(go < 0.22)})
            knots += [(a + 1e-6, y0), (a + half, ya), (b - half, yb), (b - 1e-6, y0 + r)]

    def footway_share(self, s):
        """1 at the very ends, 0 from the blend length inward."""
        return float(np.clip(max(1 - (s - self.s0) / self.blend[0], 1 - (self.s1 - s) / self.blend[1]), 0.0, 1.0))

    def cuts(self):
        """Also cut where one landing ends and the next begins, so each stays flat."""
        return sorted(set(super().cuts()) | {s for s in self.joints if self.s0 < s < self.s1})


def stair_stretches():
    """[(file, record)] of every pavement stretch answered "stairs"."""
    out = []
    for p in sorted(STAIRS_DIR.glob("block_*.json")):
        prev = None
        for r in json.loads(p.read_text(encoding="utf-8"))["stretches"]:
            if r.get("answer") == "stairs":                 # S01a, S01b, ... are pieces of one stretch: neighbours are one stair
                if prev and len(r["id"]) == 4 and prev["id"][:3] == r["id"][:3] and ord(r["id"][3]) - ord(prev["id"][-1]) == 1:
                    whole = unary_union([Polygon(prev["outline"]).buffer(0.1), Polygon(r["outline"]).buffer(0.1)])
                    out.pop()
                    r = dict(r, id=prev["id"] + "-" + r["id"][3], rail_spans=prev.get("rail_spans", []) + _rail_spans(r), outline=[list(c) for c in max(_polys(whole), key=lambda q: q.area).exterior.coords[:-1]])
                r.setdefault("rail_spans", _rail_spans(r))
                out.append((p, r))
                prev = r
            else:
                prev = None
    return out


def _rail_spans(r):
    """[[side, [the section's two ends in xz]]]: a joined stretch has railings only on the sections whose photo shows them."""
    u = np.array(r["uphill"], float) / np.hypot(*r["uphill"])
    c, h = np.array([r["center"][0], r["center"][2]]), r["length_m"] / 2
    return [[side, [(c - u * h).tolist(), (c + u * (h + r.get("walkway_m", 0))).tolist()]] for side in r.get("rails", [])]


def stair_need(r):
    """Length in m that standard steps need for the climb, with the landing the photo shows."""
    return r["rise_m"] / RISER_TARGET * STEP_GOING_MIN + (LANDING_MIN + 0.2 if r.get("landing") else 0.0)


def stair_rect(r):
    """The stretch's oriented rectangle, with room for its ends and the half metre the finder leaves out at each side."""
    u = np.array(r["uphill"], float) / np.hypot(*r["uphill"])
    t = np.array([-u[1], u[0]])
    if r.get("line"):                                       # placed by a mapped step path instead of the steep patch
        q, w = np.array(r["line"], float), r["line_width_m"] / 2
        s, a, e = q @ u, np.array([-w, w]) + (q @ t).mean(), STAIR_END
    else:
        q = np.array(r["outline"], float)
        s, a, e = q @ u, (q @ t) + 0.0, STAIR_END - 0.5
        e = max(e, (stair_need(r) - r["length_m"]) / 2 + 0.3)   # the survey draws a steep stair shorter than its steps need
        side = 3.0 if r.get("raised") else 1.0              # a raised walkway is level over its whole width
        a = np.array([a.min() - side, a.max() + side])
        s = np.r_[s, s.max() + r.get("walkway_m", 0)]
    return Polygon([u * i + t * j for i, j in ((s.min() - e, a.min()), (s.max() + e, a.min()), (s.max() + e, a.max()), (s.min() - e, a.max()))]), u


def own_strip(g, r, u):
    """The band across which the stair itself runs: the pavement's usual width along the middle of the stretch. Where the shape
    opens out at an end (a lane meeting the street's pavement) the steps keep that width."""
    t, q = np.array([-u[1], u[0]]), np.array(r["outline"], float)
    s = q @ u
    lo, hi, mid = [], [], (q @ t).min() / 2 + (q @ t).max() / 2
    for v in np.linspace(s.min() + 0.2 * np.ptp(s), s.max() - 0.2 * np.ptp(s), 9):
        c = u * v
        cut = [k for k in shapely.get_parts(g.intersection(LineString([c + t * (mid - 40), c + t * (mid + 40)]))) if k.length > 0.2]
        if cut:
            k = shapely.get_coordinates(min(cut, key=lambda k: abs(shapely.get_coordinates(k).mean(0) @ t - mid))) @ t
            lo.append(k.min())
            hi.append(k.max())
    if not lo:
        return g
    a, b, s0, s1 = np.median(lo) - 0.3, np.median(hi) + 0.3, s.min() - 20, s.max() + 20
    return Polygon([u * i + t * j for i, j in ((s0, a), (s1, a), (s1, b), (s0, b))])


def paving_fixes():
    """{official shape id: PAVER_TYPE} where the photo shows the shape paved like its neighbour although the map says otherwise."""
    return {k: v for p in sorted(STAIRS_DIR.glob("block_*.json")) for k, v in json.loads(p.read_text(encoding="utf-8")).get("paving", {}).items()}


def stair_regions(near):
    """[{poly, axis, rec, file}] for the stretches that reach `near`. Taken from the whole-city polygons, so every
    tile that shares a stretch builds the same stair. Where two overlap, the smaller one keeps the ground."""
    out, store, reach = [], polystore(), near.buffer(60)
    for p, r in stair_stretches():
        rect, u = stair_rect(r)
        if not rect.intersects(reach):
            continue
        g = unary_union([f["poly"] for f in store.resolve(store.query(rect)) if f["role"] == 2]).buffer(0.01).buffer(-0.01).intersection(rect)
        aim = LineString(r["line"]) if r.get("line") else Polygon(r["outline"])
        if not r.get("line") and not r.get("raised"):
            g = g.intersection(own_strip(g, r, u))
        parts = [q for q in _polys(g) if q.intersects(aim)]
        if not parts:
            raise GroundBuildError(f"{p.name} {r['id']}: no footway polygon under this stair")
        out.append({"poly": max(parts, key=lambda q: q.intersection(aim.buffer(0.1)).area), "axis": u, "rec": r, "file": p})
    whole = [s["poly"] for s in out]
    for s, g in zip(out, whole):
        smaller = [q for q in whole if q is not g and q.area < g.area and q.intersection(g).area > 0.01]
        if smaller:
            s["poly"] = max(_polys(g.difference(unary_union(smaller))) or [g], key=lambda q: q.area)
    return [s for s in out if s["poly"].intersects(near)]


# ---------------------------------------------------------------------------------------------
# Inputs: whole-city polygons, site files, hashes
# ---------------------------------------------------------------------------------------------
CSDI_DIR = ROOT / "tools/source/city/csdi"
CITY_GJ = CSDI_DIR / "hyd_pavement_polygons_city.geojson"
GROUND_DIR = ROOT / "assets/city/ground"
FACTS_DIR = ROOT / "tools/cache/ground_facts"
# Every level-0 type is built, as the surface its code names (PG_FeatType domain; see check_ground.ROLE):
# ROLE 1 carriageway (1, 8 PTI carriageway, 23 car park carriageway), 2 footway (2, 3 other, 5 cycle track,
# 9 PTI footway, 24 car park footway, islands 13, 31, 32), 6 lane / stair, 7 run-in (vehicle crossing
# ramping from the carriageway up to the footway).
ROLE = {1: 1, 8: 1, 23: 1, 2: 2, 3: 2, 5: 2, 9: 2, 24: 2, 13: 2, 31: 2, 32: 2, 7: 7, 6: 6}
ROLE_STAIR = 60    # a stretch of footway built as a stair (StairPavement)
ISLANDS = (13, 31, 32)
RUNIN_RAMP = 1.0   # m from the carriageway edge over which a run-in rises by the kerb height
# overlap priority (lower wins, then earlier in the file): carriageway-like, run-in, footway-like, lane
GROUND_CELL = 4.0  # m: survey triangles with a longer edge are cut on this grid
RANK = {1: 0, 8: 0, 23: 0, 7: 1, 2: 2, 3: 2, 5: 2, 9: 2, 24: 2, 13: 2, 31: 2, 32: 2, 6: 3}
CODE_FILES = ("build_csdi_roads.py", "survey_surface.py", "site_features.py")
FACTS_N, FACTS_RES = 201, 0.5      # nodes per side, metres between nodes
KERB_DIST_CAP = 150.0              # kerb_dist saturates here (polygons farther than this are not read)
NOT_WALKABLE = ("rail_galvanised",)  # site-feature railings never count as the walkable top surface
CLS_GROUND, CLS_CARRIAGEWAY, CLS_FOOTWAY, CLS_LANE, CLS_STAIR, CLS_SITE, CLS_NONE = 0, 1, 2, 6, 7, 8, 255


class GroundBuildError(RuntimeError):
    """A tile cannot be built (no survey, raster too large ...). Reported by build_ground.py."""


def _projection():
    d = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))["projection"]
    return float(d["origin"][0]), float(d["origin"][1]), float(d["x_m_per_deg"]), float(d["z_m_per_deg"])


class PolyStore:
    """Level-0 CSDI polygons (FEAT_TYPE 1, 2, 6) in game xz. Reads the whole-city file when it exists,
    otherwise every per-block file, deduplicated by PG_UID in file order (as check_ground does)."""

    def __init__(self):
        paths = [CITY_GJ] if CITY_GJ.exists() else sorted(CSDI_DIR.glob("*/hyd_pavement_polygons.geojson"))
        lon0, lat0, mx, mz = _projection()
        seen: set = set()
        self.items: list[dict] = []
        for p in paths:
            for f in json.loads(p.read_text(encoding="utf-8")).get("features", []):
                pr = f.get("properties") or {}
                uid = pr.get("PG_UID") or pr.get("OBJECTID")
                if uid in seen or int(pr.get("LVL") or 0) != 0:
                    continue
                seen.add(uid)
                ft = int(pr.get("FEAT_TYPE") or 0)
                if ft not in RANK:
                    continue
                g = shapely.transform(shape(f["geometry"]),
                                      lambda c: np.column_stack([(c[:, 0] - lon0) * mx, -(c[:, 1] - lat0) * mz]))
                g = g.buffer(0)
                self.items.append({"ft": ft, "paver": str(pr.get("PAVER_TYPE") or ""), "sur": int(pr.get("SUR_TYPE_1") or 0),
                                   "uid": pr.get("PG_UID"), "geom": g, "raw": f})
        for g in gap_fills():      # pavement the map leaves out, last in the file so every mapped polygon keeps its ground
            self.items.append({"ft": g["ft"], "paver": g["paver"], "sur": 0, "uid": g["uid"], "geom": g["geom"],
                               "raw": {"properties": {"uid": g["uid"], "ft": g["ft"], "paver": g["paver"]}, "geometry": g["geom"].wkt}})
        self.tree = shapely.STRtree([it["geom"] for it in self.items])

    def query(self, geom) -> list[int]:
        return sorted(int(i) for i in self.tree.query(geom, predicate="intersects"))

    def raw_json(self, i: int) -> bytes:
        f = self.items[i]["raw"]
        return json.dumps({"properties": f.get("properties"), "geometry": f.get("geometry")},
                          sort_keys=True, separators=(",", ":")).encode()

    def resolve(self, idxs: list[int]) -> list[dict]:
        """Whole polygons with the overlap priority applied: every polygon loses the parts covered by a
        polygon of higher rank, or of the same rank earlier in the file. The result depends only on the
        data, never on the area being built."""
        out = []
        for i in idxs:
            it = self.items[i]
            g = it["geom"]
            higher = [self.items[k]["geom"] for k in self.tree.query(g, predicate="intersects")
                      if (RANK[self.items[k]["ft"]], int(k)) < (RANK[it["ft"]], i)]
            if higher:
                g = g.difference(unary_union(higher)).buffer(0)
            for p in _polys(g):
                if p.area >= 0.5:
                    out.append({"ft": it["ft"], "role": ROLE[it["ft"]], "paver": it["paver"], "sur": it["sur"],
                                "uid": it["uid"], "poly": p})
        return out


_STORE: PolyStore | None = None


def polystore() -> PolyStore:
    global _STORE
    if _STORE is None:
        _STORE = PolyStore()
    return _STORE


# ---- tramway fill -----------------------------------------------------------------------------
# The HyD pavement polygons leave out the tramway along much of the tram line (57.5 % of its centreline
# lies in no level-0 polygon). Hong Kong trams run flush with the road, so the part of a corridor around
# the line that no polygon covers is built as carriageway, but only where it really is road: judged per
# TRAM_STATION_M station of line, a gap counts when it is no wider than TRAM_MAX_W, its edge borders
# pavement polygons (not bare ground) and borders carriageway along a good part of it. Gaps measured
# along the line: 25th-75th percentile 4.6-5.4 m wide between pavement polygons, centreline off-centre
# by about 1 m, so the corridor is 4.5 m each side.
TRAM_HALF_W = 4.5
TRAM_STATION_M = 8.0
TRAM_MAX_W = 9.0       # two tracks plus a stop platform not mapped as a polygon
TRAM_NARROW_W = 5.5    # a gap this narrow between pavement polygons, on the tram line, is the track itself
TRAM_MIN_PAVED = 0.6   # share of the gap's edge (not the corridor's own edge) within 0.5 m of any pavement polygon
TRAM_MIN_CW = 0.3      # ... and within 0.5 m of a carriageway polygon
_TRAM_FILL = None


def tram_fill():
    """(pieces, rejected): whole polygons (game xz) to build as carriageway along the tram line, and the
    stretches left out [{"from_xz", "to_xz", "length_m", "gap_m2", "width_m", "paved", "carriageway"}].
    Depends only on the polygon data and district.json, never on the tile asked for."""
    global _TRAM_FILL
    if _TRAM_FILL is not None:
        return _TRAM_FILL
    from shapely.ops import substring
    store = polystore()
    d = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    line = shapely.LineString([(p[0], p[2]) for p in d["tram_route"]])
    allp = unary_union([it["geom"] for it in store.items])
    pav = allp.buffer(0.5)
    cwb = unary_union([it["geom"] for it in store.items if ROLE[it["ft"]] == 1]).buffer(0.5)
    corridor = line.buffer(TRAM_HALF_W, cap_style="flat")
    gap_all = corridor.difference(allp)
    stations = []
    n = int(math.ceil(line.length / TRAM_STATION_M))
    for i in range(n):
        a, b = i * TRAM_STATION_M, min((i + 1) * TRAM_STATION_M, line.length)
        seg = substring(line, a, b).buffer(TRAM_HALF_W, cap_style="flat")
        gap = seg.difference(allp)
        if gap.area < 1.0:   # slivers where polygon edges do not quite meet: harmless, fill them (keeps runs whole)
            stations.append((i, a, b, gap.area, 1.0, 1.0, gap.area / (b - a), True))
            continue
        real = gap.boundary.difference(seg.boundary.buffer(0.02))
        rl = max(real.length, 1e-9)
        paved = real.intersection(pav).length / rl
        cwf = real.intersection(cwb).length / rl
        width = gap.area / (b - a)
        ok = width <= TRAM_MAX_W and paved >= TRAM_MIN_PAVED and (cwf >= TRAM_MIN_CW or width <= TRAM_NARROW_W)
        stations.append((i, a, b, gap.area, paved, cwf, width, ok))
    # runs of consecutive kept stations are buffered as one stretch (round joins, so no wedge opens at a bend)
    runs, k0 = [], None
    for st in stations:
        if st[7]:
            if k0 is not None and st[0] - k0[0] == 1:
                k0[0], k0[2] = st[0], st[2]
            else:
                k0 = [st[0], st[1], st[2]]
                runs.append(k0)
    mask = unary_union([substring(line, r[1], r[2]).buffer(TRAM_HALF_W, cap_style="flat") for r in runs]).buffer(0.05) if runs else Polygon()
    pieces = [p for p in _polys(gap_all.intersection(mask)) if p.area >= 0.02]
    pieces.sort(key=lambda p: (round(p.bounds[0], 3), round(p.bounds[1], 3)))
    rejected, run = [], []
    for st in stations + [None]:
        if st is not None and not st[7] and (not run or st[0] - run[-1][0] <= 1):
            run.append(st)
            continue
        if run:
            p0, p1 = line.interpolate(run[0][1]), line.interpolate(run[-1][2])
            rejected.append({"from_xz": [round(p0.x, 1), round(p0.y, 1)], "to_xz": [round(p1.x, 1), round(p1.y, 1)],
                             "length_m": round(run[-1][2] - run[0][1], 1),
                             "gap_m2": round(sum(r[3] for r in run), 1),
                             "width_m": round(float(np.mean([r[6] for r in run])), 1),
                             "paved": round(float(np.mean([r[4] for r in run])), 2),
                             "carriageway": round(float(np.mean([r[5] for r in run])), 2)})
        run = [st] if st is not None and not st[7] else []
    _TRAM_FILL = (pieces, rejected)
    return _TRAM_FILL


def tram_fill_in(area) -> list:
    """The tram fill pieces that meet `area` (a shapely polygon), cut to it."""
    out = []
    for p in tram_fill()[0]:
        if p.intersects(area):
            out.extend(q for q in _polys(p.intersection(area)) if q.area >= 0.02)
    return out


def _tram_feat(poly):
    return {"ft": 1, "role": 1, "paver": "", "sur": 0, "uid": "tram_fill", "poly": poly}


def site_bounds_xz(path: Path):
    """Generous footprint (shapely polygon, game xz) of a site_features.json, read from its frame and
    its (t, v) coordinates only, so a tile can tell whether a site matters before building it."""
    spec = json.loads(path.read_text(encoding="utf-8"))
    fr = spec["frame"]
    o = np.array(fr["origin_xz"], float)
    u = np.array(fr["u_xz"], float)
    u /= np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    pts = [tuple(p) for p in spec["wall"]["face_tv"]] + [tuple(p) for p in spec["plaza_zone_tv"]]
    pts += [tuple(p) for p in spec["plaza_steps"]["path_tv"]]
    for sg in spec["stair"]["segments"]:
        pts += [(sg["t"][0], sg["v"][0]), (sg["t"][1], sg["v"][1])]
    er = spec["stair"].get("east_railing")
    if er:
        pts += [(er["t"][0], er["v"]), (er["t"][1], er["v"])]
    a = np.array(pts, float)
    pad = float(spec["plaza_steps"]["run_m"]) + 3.0
    t0, v0 = a.min(0) - pad
    t1, v1 = a.max(0) + pad
    corners = [o + u * t + v * w for t, w in ((t0, v0), (t1, v0), (t1, v1), (t0, v1))]
    return Polygon(corners)


def discover_sites(area):
    """[(path, footprint polygon)] of every site_features.json whose footprint meets `area`."""
    out = []
    for p in sorted(CSDI_DIR.glob("*/site_features.json")):
        b = site_bounds_xz(p)
        if b.intersects(area):
            out.append((p, b))
    return out


def tile_inputs(name: str, margin: float):
    """(area, sites, feats) for a tile: the build area, the site files used, and the resolved polygons.
    A site file is used when its footprint meets the build area or any lane polygon that reaches the
    tile (a lane is built whole, and a site cuts it), so two tiles sharing a lane agree on its shape."""
    rect = tile_rect(name)
    area = box(rect[0] - margin, rect[1] - margin, rect[2] + margin, rect[3] + margin)
    tile_buf = box(*rect).buffer(0.5)
    store = polystore()
    feats = store.resolve(store.query(area))
    lanes = [f["poly"] for f in feats if f["ft"] == 6 and f["poly"].intersects(tile_buf)]
    sites = discover_sites(unary_union([area] + lanes))
    if sites:
        feats = store.resolve(store.query(unary_union([area] + [b for _, b in sites])))
    # the tramway the polygons leave out, cut to the area plus a margin beyond the raster's 4 m
    feats = feats + [_tram_feat(q) for q in tram_fill_in(area.buffer(8.0))]
    return area, sites, feats


def _survey_identity(area):
    """The survey sheets that reach the area, with their file sizes: a new sheet elsewhere changes nothing here."""
    from landsd_index import SHEETS
    from survey_surface import _sheet_polygon, survey_affine
    A = survey_affine()
    raw = ROOT / "tools/map_source/landsd/raw"
    out = []
    for s in sorted(SHEETS):
        if not Polygon(_sheet_polygon(s, A)).buffer(20.0).intersects(area):     # 20 m: a sheet's triangles overrun its edge a little
            continue
        z = raw / f"{s}_GLTF0.zip"
        out.append([s, z.stat().st_size if z.exists() else None])
    return out


def inputs_hash(name: str, margin: float = 40.0, kerb_height: float = 0.15, stair_grade: float = 0.20) -> str:
    """sha256 of everything a tile's outputs depend on: the builder code, the level-0 polygons it can
    read (the build area plus the kerb-distance reach), every site file used, the street-kit layout, the
    survey sheet files and the parameters."""
    area, sites, _ = tile_inputs(name, margin)
    store = polystore()
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for fn in CODE_FILES:
        h.update(fn.encode() + (here / fn).read_bytes())
    h.update(json.dumps({"margin": margin, "kerb_height": kerb_height, "stair_grade": stair_grade,
                         "kerb_dist_cap": KERB_DIST_CAP, "survey": _survey_identity(area), "datum": DATUM}, sort_keys=True).encode())
    window = unary_union([area.buffer(KERB_DIST_CAP)] + [b for _, b in sites])
    for i in store.query(window):
        h.update(store.raw_json(i))
    for p, _ in sites:
        h.update(str(p.relative_to(ROOT)).encode() + p.read_bytes())
    here = {store.items[i]["uid"] for i in store.query(area)}
    h.update(json.dumps(sorted((k, v) for k, v in paving_fixes().items() if k in here)).encode())
    for s in stair_regions(box(*tile_rect(name)).buffer(0.5)):
        h.update(json.dumps([s["file"].name, s["rec"]], sort_keys=True).encode() + s["poly"].wkb)
    bx = tile_rect(name)
    gx, gz = np.meshgrid(np.arange(bx[0] - margin, bx[2] + margin + 1), np.arange(bx[1] - margin, bx[3] + margin + 1))
    h.update(np.round(street_shift(gx, gz) * 1000).astype(np.int16).tobytes())        # the street levelling (street_levels.py)
    d = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    h.update(json.dumps(d["tram_route"], sort_keys=True).encode())   # the tram fill follows this line
    if STREET_LAYOUT.exists():
        h.update(STREET_LAYOUT.read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------
# Core: build one area
# ---------------------------------------------------------------------------------------------
_LAYOUT_CACHE: dict = {}


def _kit_kerbs(cw_edge, accept):
    """Street-kit kerb segments [x0, z0, x1, z1] that no CSDI carriageway edge supports."""
    if not STREET_LAYOUT.exists():
        return None
    if "layout" not in _LAYOUT_CACHE:
        _LAYOUT_CACHE["layout"] = json.loads(STREET_LAYOUT.read_text())
    out = []
    for cor in _LAYOUT_CACHE["layout"]["corridors"].values():
        for p, q in cor.get("curb", []):
            seg = LineString([p, q])
            if accept(seg):
                mid = seg.interpolate(0.5, normalized=True)
                d = cw_edge.distance(mid) if not cw_edge.is_empty else math.inf
                if d > KIT_KERB_TOL:
                    out.append([round(float(v), 3) for v in (*p, *q)])
    return out


def _compute(name: str, margin: float, kerb_height: float, stair_grade: float, legacy: bool):
    """Build the road and ground meshes of one area. legacy=True reproduces the original per-block
    behaviour (polygons clipped to the area first, the block's own site file only, whole area meshed);
    legacy=False builds a 100 m tile whose result never depends on where the tile edge is."""
    ns = SimpleNamespace()
    lon0, lat0, mx, mz = _projection()
    if legacy:
        blk = json.loads((ROOT / "tools/source/city/blocks" / f"{name}.json").read_text(encoding="utf-8"))
        cx, cz = float(blk["center"][0]), float(blk["center"][2])
        half = 50.0 + margin
        rect = (cx - half, cz - half, cx + half, cz + half)
        tile_r = (cx - 50.0, cz - 50.0, cx + 50.0, cz + 50.0)
    else:
        tile_r = tuple(float(v) for v in tile_rect(name))
        rect = (tile_r[0] - margin, tile_r[1] - margin, tile_r[2] + margin, tile_r[3] + margin)
    area = box(*rect)
    tile_box = box(*tile_r)
    tile_buf = tile_box.buffer(0.5)
    # Road pieces are meshed a few metres beyond the tile (on the cell grid) so edges, faces and normals
    # at the tile edge see their neighbours; everything is clipped to the tile afterwards.
    win = None if legacy else (tile_r[0] - 4.0, tile_r[1] - 4.0, tile_r[2] + 4.0, tile_r[3] + 4.0)
    win_box = None if win is None else box(*win)
    ns.rect, ns.tile_r = rect, tile_r

    # ---- site files ------------------------------------------------------------------------
    if legacy:
        p = CSDI_DIR / name / "site_features.json"
        site_list = [(p, site_bounds_xz(p))] if p.exists() else []

    # ---- polygons --------------------------------------------------------------------------
    if legacy:
        gj_p = CSDI_DIR / name / "hyd_pavement_polygons.geojson"
        if not gj_p.exists():
            raise SystemExit(f"Missing {gj_p}")
        gj = json.loads(gj_p.read_text(encoding="utf-8"))
        feats = []
        for f in gj.get("features", []):
            pr = f.get("properties") or {}
            if int(pr.get("LVL") or 0) != 0:
                continue
            ft = int(pr.get("FEAT_TYPE") or 0)
            if ft not in ROLE:
                continue
            g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack([(c[:, 0] - lon0) * mx, -(c[:, 1] - lat0) * mz]))
            g = g.buffer(0).intersection(area)
            for p in _polys(g):
                if p.area >= 0.5:
                    feats.append({"ft": ft, "role": ROLE[ft], "paver": str(pr.get("PAVER_TYPE") or ""),
                                  "sur": int(pr.get("SUR_TYPE_1") or 0), "uid": pr.get("PG_UID"), "poly": p})
        # Overlapping polygons: carriageway-like wins over run-in over footway-like over lane, so each spot has one surface.
        taken = None
        for rank in sorted(set(RANK.values())):
            for fe in [f for f in feats if RANK[f["ft"]] == rank]:
                if taken is not None:
                    fe["poly"] = fe["poly"].difference(taken).buffer(0)
                taken = fe["poly"] if taken is None else unary_union([taken, fe["poly"]])
        feats = [dict(f, poly=p) for f in feats for p in _polys(f["poly"]) if p.area >= 0.5]
        feats += [_tram_feat(q) for q in tram_fill_in(area) if q.area >= 0.5]
        cw_raw = None
    else:
        store = polystore()
        _, site_list, feats = tile_inputs(name, margin)
        # lanes (stairs) are built whole, so only those that reach the tile are built at all
        feats = [f for f in feats if f["ft"] != 6 or f["poly"].intersects(tile_buf)]
        cwbuf = tile_box.buffer(KERB_DIST_CAP)
        cw_raw = unary_union([store.items[i]["geom"] for i in store.query(cwbuf)
                              if ROLE[store.items[i]["ft"]] == 1] + tram_fill_in(cwbuf))

    # ---- survey raster: the build area, plus every lane polygon and site in full ------------
    x0r, z0r, x1r, z1r = rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4
    if not legacy:
        ext = [f["poly"].bounds for f in feats if f["ft"] == 6] + [b.bounds for _, b in site_list]
        for b in ext:
            x0r, z0r = min(x0r, b[0] - 4), min(z0r, b[1] - 4)
            x1r, z1r = max(x1r, b[2] + 4), max(z1r, b[3] + 4)
        x0r, z0r = math.floor(x0r / 0.25) * 0.25, math.floor(z0r / 0.25) * 0.25
        x1r, z1r = math.ceil(x1r / 0.25) * 0.25, math.ceil(z1r / 0.25) * 0.25
        stairs = stair_regions(tile_buf)
        for b in [s["poly"].bounds for s in stairs]:
            x0r, z0r = min(x0r, math.floor(b[0] - 4)), min(z0r, math.floor(b[1] - 4))
            x1r, z1r = max(x1r, math.ceil(b[2] + 4)), max(z1r, math.ceil(b[3] + 4))
        if max(x1r - x0r, z1r - z0r) > 400.0:
            raise GroundBuildError(f"{name}: survey raster {x1r - x0r:.0f} x {z1r - z0r:.0f} m needed to hold "
                                   f"every lane polygon and site in full exceeds the 400 m cap")
    ns.raster_rect = (x0r, z0r, x1r, z1r)
    print(f"survey raster for {ns.raster_rect} ...", flush=True)
    try:
        R = SurveyRaster(ns.raster_rect, res=0.25, **({"datum": (0.0, 0.0)} if legacy else {}))
    except SystemExit as e:
        raise GroundBuildError(f"{name}: {e}") from None
    X, Z = R.node_xz()
    ns.R = R

    # ---- site features: cut out of the polygons they replace -------------------------------
    sites, fps = [], []
    for sp, sb in site_list:
        site = SiteFeatures(sp, R, LIFT + kerb_height)
        if legacy:
            fw = unary_union([f["poly"] for f in feats if f["ft"] == 2])
        else:
            fw = unary_union([f["poly"] for f in feats if f["ft"] == 2 and f["poly"].intersects(sb)])
        fp = site.plan(fw)
        sites.append((sp, site))
        fps.append(fp)
        print(f"site features from {sp.relative_to(ROOT)}: footprint {fp.area:.0f} m2, "
              f"plaza plane rms {site.zone_rms:.3f} m", flush=True)
    site_fp = None
    if fps:
        site_fp = fps[0] if len(fps) == 1 else unary_union(fps)
        feats = [dict(f, poly=p) for f in feats for p in _polys(f["poly"].difference(site_fp).buffer(0)) if p.area >= 0.05]
        shapely.prepare(site_fp)

    mask = {r: np.zeros(X.shape, bool) for r in (1, 2, 6, 7)}
    for fe in feats:
        sl = _slice(R, fe["poly"].bounds)
        mask[fe["role"]][sl] |= shapely.contains_xy(fe["poly"], X[sl], Z[sl])
    cw_field = R.masked_smooth(mask[1], 1.5) if mask[1].any() else R.h
    fw_field = R.masked_smooth(mask[2], 0.75) if mask[2].any() else R.h
    ru_field = R.masked_smooth(mask[7], 0.75) if mask[7].any() else R.h
    zones = [(s, s.zone_xz.buffer(0.05)) for _, s in sites]

    def footway_y(xs, zs):
        """Footway surface: smoothed survey plus kerb, or the fitted plane inside a level zone."""
        xs, zs = np.asarray(xs, float), np.asarray(zs, float)
        ys = R.bilinear(fw_field, xs, zs) + LIFT + kerb_height
        for s, zone in zones:
            inz = shapely.contains_xy(zone, xs, zs)
            ys = np.where(inz, s.zone_y(xs, zs) + LIFT + kerb_height, ys)
        return ys

    if not legacy:
        fixes = paving_fixes()
        feats = [dict(f, paver=fixes[f["uid"]]) if f["uid"] in fixes else f for f in feats]
    # ---- stair pavements: cut out of the footway after it was smoothed, so the rest is unchanged ----
    if not legacy and stairs:
        cut = unary_union([s["poly"] for s in stairs])
        kept = [dict(f, poly=p) for f in feats if f["role"] == 2 and f["poly"].intersects(cut) for p in _polys(f["poly"].difference(cut).buffer(0)) if p.area >= 0.05]
        parts, taken = [], []
        for s in sorted(stairs, key=lambda s: s["poly"].area):  # a short mapped flight wins over the longer stretch round it
            if taken:
                rest = _polys(s["poly"].difference(unary_union(taken)))
                if not rest:
                    continue
                s["poly"] = max(rest, key=lambda q: q.area)
            taken.append(s["poly"])
            # paving of the footway it lies in; site features and roads keep their own ground
            under = [f for f in feats if f["role"] == 2 and f["poly"].intersects(s["poly"])]
            own = unary_union([f["poly"] for f in under]).buffer(0.01).buffer(-0.01).intersection(s["poly"]) if under else None
            for p in _polys(own) if own is not None else []:
                if p.area >= 0.05:
                    host = max(under, key=lambda f: f["poly"].intersection(p).area)
                    parts.append(dict(host, poly=p, role=ROLE_STAIR, stair=s))
        feats = [f for f in feats if not (f["role"] == 2 and f["poly"].intersects(cut))] + kept + parts

    mesh = Mesh(MAT_COLORS)
    ns.mesh = mesh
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

    def edge_faces(tris3d, ft: int, skip=None):
        tris_xz = [[(p[0], p[2]) for p in t] for t in tris3d]
        ymap = {}
        for t in tris3d:
            for p in t:
                ymap.setdefault((round(p[0] * 1000), round(p[2] * 1000)), []).append(p[1])
        for a, b, c in _boundary_edges(tris_xz):
            if site_fp is not None and site_fp.boundary.distance(shapely.Point(a)) < 0.02 \
                    and site_fp.boundary.distance(shapely.Point(b)) < 0.02:
                continue  # closed by the site feature's own wall or riser
            if skip is not None and skip.distance(shapely.Point(a)) < 0.03 and skip.distance(shapely.Point(b)) < 0.03:
                continue  # a run-in edge that meets the carriageway or footway it is flush with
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

    def side_walls(tris3d):
        """A stair's treads and landings can lie below the natural ground beside them, which has no edge faces of
        its own: close that gap up to the ground."""
        tris_xz = [[(p[0], p[2]) for p in t] for t in tris3d]
        ykey = lambda *t: frozenset((round(p[0] * 1000), round(p[1] * 1000)) for p in t)
        level = {ykey(*[(p[0], p[2]) for p in t]): {ykey((p[0], p[2])): p[1] for p in t} for t in tris3d}
        for a, b, c in _boundary_edges(tris_xz):
            y = level[ykey(a, b, c)]                          # the triangle's own heights: a tread, not the riser above it
            ya, yb = y[ykey(a)], y[ykey(b)]
            L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            nx, nz = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
            if (c[0] - a[0]) * nx + (c[1] - a[1]) * nz < 0:   # n points into the stair
                nx, nz = -nx, -nz
            if paved_all.contains(shapely.Point((a[0] + b[0]) / 2 - 0.05 * nx, (a[1] + b[1]) / 2 - 0.05 * nz)):
                continue                                      # another pavement: it brings its own edge face
            ga, gb = (float(np.nanmax(R.sample(q[0] - nx * np.array([0, 0.15]), q[1] - nz * np.array([0, 0.15])))) + 0.03 for q in (a, b))
            if max(ga - ya, gb - yb) > 0.03:
                mesh.wall("retaining_concrete", a, b, max(ga, ya), max(gb, yb), ya, yb, nx, nz)

    def stair_rails(lm, stair, part):
        """Galvanised railings with upright bars on the sides the photo shows them: "left" and "right" looking uphill, along
        the stair and the raised walkway it leads to; "centre" on the flights only. Their form is a rule, not a measurement."""
        from site_features import SiteFeatures
        poly, u, t = stair["poly"], lm.ax, np.array([-lm.ax[1], lm.ax[0]])

        def across(s):
            c = lm.mean + u * s
            g = poly.intersection(LineString([c - t * 30, c + t * 30]))
            v = [(np.array(q) - lm.mean) @ t for q in shapely.get_coordinates(g)]
            return (min(v), max(v)) if v else None

        def level(s):                                          # the line through the nosings, not each tread
            f = lm.flight_at(s)
            return f["y_a"] + (f["y_b"] - f["y_a"]) * (s - f["s_a"]) / (f["s_b"] - f["s_a"]) if f else float(lm.ramp_y(s))
        cls, mesh.cur = mesh.cur, CLS_SITE
        for side, ends in stair["rec"].get("rail_spans", []):
            lo, hi = np.clip(sorted(float(lm.s_of(*e)) for e in ends), lm.s0 + 0.1, lm.s1 - 0.1)
            spans = [(max(lo, f["s_a"] - 0.3), min(hi, f["s_b"] + 0.3)) for f in lm.flights] if side == "centre" else [(lo, hi)]
            for a, b in spans:
                if b - a < 0.6:
                    continue
                knots = sorted({a, b} | {float(v) for f in lm.flights for v in (f["s_a"], f["s_b"]) if a + 0.2 < v < b - 0.2})
                pts = [v for k0, k1 in zip(knots[:-1], knots[1:]) for v in np.linspace(k0, k1, max(1, math.ceil((k1 - k0) / RAIL_POST)) + 1)[:-1]] + [b]
                at = {}
                for s in pts:
                    w = across(s)
                    if w:
                        c = lm.mean + u * s + t * (sum(w) / 2 if side == "centre" else w[0] + 0.1 if side == "left" else w[1] - 0.1)
                        at[s] = (float(c[0]), level(s), float(c[1]))
                bar = lambda p, q, w: SiteFeatures._box(mesh, "rail_galvanised", p, q, w)
                up = lambda p, h: (p[0], p[1] + h, p[2])
                for s, p in at.items():
                    if part.buffer(0.3).contains(shapely.Point(p[0], p[2])) and (win_box is None or win_box.contains(shapely.Point(p[0], p[2]))):
                        bar(up(p, -0.18), up(p, RAIL_H), 0.05)
                for (s0, p), (s1, q) in zip(list(at.items())[:-1], list(at.items())[1:]):
                    mid = shapely.Point((p[0] + q[0]) / 2, (p[2] + q[2]) / 2)
                    if s1 - s0 > RAIL_POST + 0.1 or not part.buffer(0.3).contains(mid) or (win_box is not None and not win_box.contains(mid)):
                        continue
                    bar(up(p, RAIL_H), up(q, RAIL_H), 0.05)
                    bar(up(p, 0.12), up(q, 0.12), 0.035)
                    for k in range(1, int((s1 - s0) / RAIL_BAR)):
                        m = [p[i] + (q[i] - p[i]) * k * RAIL_BAR / (s1 - s0) for i in range(3)]
                        bar(up(m, 0.12), up(m, RAIL_H), 0.018)
        mesh.cur = cls

    paved_all = unary_union([f["poly"] for f in feats] + ([site_fp] if site_fp is not None else [])) if not legacy and stairs else None
    cw_all = unary_union([f["poly"] for f in feats if f["role"] == 1]) if any(f["role"] == 1 for f in feats) else None
    fw_all = unary_union([f["poly"] for f in feats if f["role"] == 2]) if any(f["role"] == 2 for f in feats) else None

    tram_polys = [f["poly"] for f in feats if f["uid"] == "tram_fill"]
    cw_tram = unary_union(tram_polys) if tram_polys else None
    plain = [f["poly"] for f in feats if f["role"] == 1 and f["uid"] != "tram_fill"]
    cw_plain = unary_union(plain) if plain else None

    def runin_y(xs, zs, poly):
        """Run-in surface: the survey smoothed over the run-in itself, plus the lift, plus the kerb height
        in proportion to the distance from the carriageway: flush with it at its edge, rising over
        RUNIN_RAMP m (a dropped kerb) to footway level, which it keeps to the footway. A run-in that does
        not touch a carriageway (within 1 m) is at footway level throughout."""
        base = R.bilinear(ru_field, xs, zs) + LIFT
        if cw_all is None or poly.distance(cw_all) >= 1.0:
            return base + kerb_height
        d_cw = shapely.distance(shapely.points(xs, zs), cw_all)
        return base + kerb_height * np.clip(d_cw / RUNIN_RAMP, 0.0, 1.0)

    for fe in feats:
        ft, role, poly = fe["ft"], fe["role"], fe["poly"]
        if win_box is not None and not poly.intersects(win_box):
            continue
        if role in (1, 2, 7):
            carriage = role == 1
            lift = LIFT
            if carriage:
                mat = "cw_asphalt"
            elif ft in ISLANDS and (fe["paver"] in ("H", "R", "S") or (fe["sur"] in (2, 8) and fe["paver"] not in ("A", "C", "G", "M", "N"))):
                mat = "fw_concrete"
            else:
                mat = "fw_clay_brick" if fe["paver"] == "C" else "fw_stone_slab"
            mesh.cur = CLS_CARRIAGEWAY if carriage else CLS_FOOTWAY
            pieces = _grid_pieces(_densify(poly, 1.0), 2.0 if carriage else 1.0, win)
            tris3d = []
            for t in _triangles(pieces):
                xs = np.array([p[0] for p in t])
                zs = np.array([p[1] for p in t])
                if carriage:
                    ys = R.bilinear(cw_field, xs, zs) + lift
                elif role == 7:
                    ys = runin_y(xs, zs, poly)
                else:
                    ys = footway_y(xs, zs)
                tri = [(float(xs[i]), float(ys[i]), float(zs[i])) for i in range(3)]
                mesh.tri(mat, *tri)
                tris3d.append(tri)
            skip = None
            if carriage and (cw_tram is not None or fe["uid"] == "tram_fill"):
                # fill and the carriageway it joins are flush: no face where they meet
                other = cw_tram if fe["uid"] != "tram_fill" else cw_plain
                skip = other.boundary if other is not None else None
            if role == 7:
                near = [g for g in (cw_all, fw_all) if g is not None]
                skip = unary_union(near).boundary if near else None
            edge_faces(tris3d, 1 if carriage else 2, skip)
            stats["carriageway" if carriage else "runin" if role == 7 else "footway"] = \
                stats.get("carriageway" if carriage else "runin" if role == 7 else "footway", 0) + 1
            continue

        # ---- lane / stair / stair pavement ------------------------------------------------
        ramp_mat, ramp_cls = "lane_concrete", CLS_LANE
        if role == ROLE_STAIR:
            lm = StairPavement(fe["stair"]["poly"], fe["stair"]["axis"], R, X, Z, LIFT + kerb_height, fe["stair"]["rec"])
            ramp_mat, ramp_cls = "fw_clay_brick" if fe["paver"] == "C" else "fw_stone_slab", CLS_FOOTWAY
        else:
            lm = LaneModel(poly, R, X, Z, LIFT + kerb_height, stair_grade)
        stats["lane"] += 1
        if lm.flights:
            stats["stair_polys"] += 1
            stats["flights"] += len(lm.flights)
            stats["risers"] += sum(f["risers"] for f in lm.flights)
        lanes_meta.append({"pg_uid": fe["uid"], **({"stair_pavement": f"{fe['stair']['file'].stem} {fe['stair']['rec']['id']}"} if role == ROLE_STAIR else {}), "area_m2": round(poly.area, 1),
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
                if win_box is not None and not piece.intersects(win_box):
                    continue
                sc = float(lm.s_of(*piece.representative_point().coords[0]))
                f = lm.flight_at(sc)
                for t in _triangles([piece]):
                    if f is not None:
                        y = lm.tread_y(f, sc)
                        tri = [(p[0], y, p[1]) for p in t]
                        mesh.cur = CLS_STAIR
                        mesh.tri("stairs_granite", *tri)
                    else:
                        tri = [(p[0], float(lm.ramp_y(lm.s_of(*p))), p[1]) for p in t]
                        if role == ROLE_STAIR:
                            w = [lm.footway_share(float(lm.s_of(*p))) for p in t]
                            if max(w) > 0:
                                fy = footway_y([p[0] for p in t], [p[1] for p in t])
                                tri = [(q[0], q[1] + k * (float(y) - q[1]), q[2]) for q, k, y in zip(tri, w, fy)]
                        mesh.cur = ramp_cls
                        mesh.tri(ramp_mat, *tri)
                    tris3d.append(tri)
        # risers / level changes at each cut, across the polygon's width
        mesh.cur = ramp_cls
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
                if win_box is not None and not part.intersects(win_box):
                    continue
                cs = list(part.coords)
                if len(cs) >= 2:
                    mesh.wall("riser_shadow", cs[0], cs[-1], top, top, bot, bot, ox, oz)
        edge_faces(tris3d, 6)
        if role == ROLE_STAIR:
            side_walls(tris3d)
            stair_rails(lm, fe["stair"], poly)

    site_stats_list = []
    mesh.cur = CLS_SITE
    for sp, site in sites:
        st = site.build(mesh, _triangles, footway_y)
        print(f"  site: {st}", flush=True)
        site_stats_list.append({"spec": str(sp.relative_to(ROOT)), **st})
    mesh.cur = CLS_GROUND

    # ---- ground: the survey's own triangles, pavement cut out; 1 m grid only where the survey has none ----
    ground = Mesh({"survey_ground": GROUND_COLOR})
    ns.ground = ground
    g_rect = rect if legacy else tile_r
    paved_list = [f["poly"] for f in feats] + ([site_fp] if site_fp is not None else [])
    ptree = shapely.STRtree(paved_list) if paved_list else None
    # every survey triangle (one sheet per spot, see SurveyRaster.owned_triangles) that meets the ground area
    stri, sh = R.owned_triangles()
    lo, hi = stri.min(1), stri.max(1)
    meet = (hi[:, 0] >= g_rect[0]) & (lo[:, 0] <= g_rect[2]) & (hi[:, 1] >= g_rect[1]) & (lo[:, 1] <= g_rect[3])
    stri, sh = stri[meet], sh[meet]
    ns.survey_tris = len(stri)
    lifted = (lambda x, z, y: y) if legacy else (lambda x, z, y: y + float(street_shift(x, z)))     # the street levelling
    tpoly = shapely.polygons(stri) if len(stri) else np.zeros(0, object)

    def minus_pavement(geoms):
        """Each geometry minus the pavement polygons that touch it. The difference is taken against that
        local union only: GEOS returns the geometry unchanged for some boxes against the tile's whole
        union (block_3_3 cell 302,372: ground shown on a carriageway), and a fixed 1 micron grid keeps
        the result robust. Returns (list of results, list of 'touched' flags)."""
        out = [g for g in geoms]
        touched = np.zeros(len(geoms), bool)
        if ptree is None or not len(geoms):
            return out, touched
        gi, pi = ptree.query(np.asarray(geoms, dtype=object), predicate="intersects")
        order = np.argsort(gi, kind="stable")
        gi, pi = gi[order], pi[order]
        starts = np.searchsorted(gi, np.arange(len(geoms) + 1))
        for k in range(len(geoms)):
            ids = pi[starts[k]:starts[k + 1]]
            if len(ids):
                touched[k] = True
                local = unary_union([paved_list[i] for i in ids])
                out[k] = shapely.difference(geoms[k], local, grid_size=1e-6)
        return out, touched

    if len(tpoly):
        rest, touched = minus_pavement(list(tpoly))
        # a large triangle moves with the street levelling only at its corners and would part from the pavement
        # in between: it is cut on one grid for the whole city, so neighbours are cut at the same points
        long_ = np.zeros(len(stri), bool) if legacy else np.linalg.norm(stri - np.roll(stri, 1, axis=1), axis=2).max(1) > GROUND_CELL
        for k in np.nonzero(~touched & ~long_)[0]:    # clear of the pavement: whole
            ground.tri("survey_ground", *[(stri[k, i, 0], lifted(stri[k, i, 0], stri[k, i, 1], sh[k, i]), stri[k, i, 1]) for i in range(3)])
        pieces, tag = [], []                 # meeting it: the triangle minus the pavement, on the triangle's plane
        for k in np.nonzero(touched & ~long_)[0]:
            for q in _polys(rest[k]):
                if q.area > 0.02:            # drop hairline slivers along pavement edges
                    pieces.append(q)
                    tag.append(int(k))
        if long_.any():
            c0 = np.floor(np.array(g_rect[:2]) / GROUND_CELL) - 1.5      # half a cell off the tile edges: a cut along an edge leaves pinholes
            nc = np.ceil((np.array(g_rect[2:]) - g_rect[:2]) / GROUND_CELL).astype(int) + 4
            CX, CZ = np.meshgrid((c0[0] + np.arange(nc[0])) * GROUND_CELL, (c0[1] + np.arange(nc[1])) * GROUND_CELL)
            cells = shapely.box(CX.ravel(), CZ.ravel(), CX.ravel() + GROUND_CELL, CZ.ravel() + GROUND_CELL)
            whole = [(int(k), q) for k in np.nonzero(long_)[0] for q in _polys(rest[k])]
            ids, parts = np.array([k for k, _ in whole], int), np.array([q for _, q in whole], object)
            ti, ci = shapely.STRtree(cells).query(parts, predicate="intersects")
            for k, g in zip(ids[ti], shapely.intersection(parts[ti], cells[ci], grid_size=1e-6)):
                for q in _polys(g):
                    if q.area > (0.02 if touched[k] else 1e-5):
                        pieces.append(q)
                        tag.append(int(k))
        tris_xz, tag = _triangles(pieces, tag)
        for t, k in zip(tris_xz, tag):
            a, b, c = stri[k]
            den = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(den) < 1e-12:
                continue
            P3 = []
            for x, z in t:
                l1 = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (z - a[1])) / den
                l2 = ((b[0] - a[0]) * (z - a[1]) - (x - a[0]) * (b[1] - a[1])) / den
                P3.append((x, lifted(x, z, float((1 - l1 - l2) * sh[k, 0] + l1 * sh[k, 1] + l2 * sh[k, 2])), z))
            ground.tri("survey_ground", *P3)

    # where the survey has no triangle (sea, beyond the sheets): the hole-filled raster on a 1 m grid,
    # over the cells' part outside the survey triangles and the pavement
    cell = 1.0
    xs = np.arange(g_rect[0], g_rect[2], cell)
    zs = np.arange(g_rect[1], g_rect[3], cell)
    GX, GZ = np.meshgrid(xs, zs)
    boxes = shapely.box(GX.ravel(), GZ.ravel(), GX.ravel() + cell, GZ.ravel() + cell)
    survey_fp = shapely.union_all(tpoly) if len(tpoly) else None
    cover_list = list(tpoly) + paved_list
    ctree = shapely.STRtree(cover_list) if cover_list else None
    if ctree is not None:
        gi, ci = ctree.query(boxes, predicate="intersects")
        touched = np.zeros(len(boxes), bool)
        touched[gi] = True
        inside = np.zeros(len(boxes), bool)
        if survey_fp is not None:
            shapely.prepare(survey_fp)
            inside = shapely.contains(survey_fp, boxes)        # wholly under survey triangles: nothing to add
    else:
        touched = inside = np.zeros(len(boxes), bool)
    full = np.where(~touched)[0]            # no triangle, no pavement: two grid triangles on the diagonal that best fits the cell centre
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
    part = np.where(touched & ~inside)[0]   # cells partly covered: the uncovered part, survey height per vertex
    if len(part):
        order = np.argsort(gi, kind="stable")
        sgi, sci = gi[order], ci[order]
        starts = np.searchsorted(sgi, np.arange(len(boxes) + 1))
        pieces = []
        for k in part:
            local = unary_union([cover_list[i] for i in sci[starts[k]:starts[k + 1]]])
            pieces.extend(_polys(shapely.difference(boxes[k], local, grid_size=1e-6)))
        for t in _triangles(pieces, min_piece=1e-6):
            ys = R.sample(np.array([p[0] for p in t]), np.array([p[1] for p in t]))
            ground.tri("survey_ground", *[(t[i][0], float(ys[i]), t[i][1]) for i in range(3)])

    # ---- street-kit kerbs that no CSDI carriageway edge supports (hidden by the preview) ----
    if legacy:
        cw_edge = unary_union([f["poly"] for f in feats if f["role"] == 1]).boundary
        rbox = box(*rect)
        kit_kerbs = _kit_kerbs(cw_edge, lambda seg: rbox.contains(seg))
        if kit_kerbs is not None:
            print(f"  street kit: {len(kit_kerbs)} kerbstone segments off every CSDI carriageway edge", flush=True)
    else:
        near = unary_union([store.items[i]["geom"] for i in store.query(tile_box.buffer(5.0))
                            if ROLE[store.items[i]["ft"]] == 1] + tram_fill_in(tile_box.buffer(5.0)))
        cw_edge = near.boundary
        # a kerb segment belongs to the tile that holds its midpoint (half-open), so none is lost or doubled
        def mine(seg):
            m = seg.interpolate(0.5, normalized=True)
            return tile_r[0] <= m.x < tile_r[2] and tile_r[1] <= m.y < tile_r[3]
        kit_kerbs = _kit_kerbs(cw_edge, mine)

    ns.feats, ns.stats, ns.lanes_meta = feats, stats, lanes_meta
    ns.site_stats, ns.sites, ns.kit_kerbs, ns.cw_raw = site_stats_list, sites, kit_kerbs, cw_raw
    ns.site_list = site_list
    return ns


# ---------------------------------------------------------------------------------------------
# Clip, GLB, facts
# ---------------------------------------------------------------------------------------------
def clip_tris(P, N, C, rect):
    """Clip triangles (P positions, N corner normals, C class codes) to the rectangle (x0, z0, x1, z1)
    by splitting them on its edges (Sutherland-Hodgman on each side, then a fan), never dropping or
    keeping a crossing triangle whole. Vertical faces are clipped the same way. A triangle lying wholly
    on the upper edge x = x1 or z = z1 is left to the neighbour, which owns that edge as its lower one."""
    x0, z0, x1, z1 = rect
    for axis, bound, sign in ((0, x0, 1.0), (0, x1, -1.0), (2, z0, 1.0), (2, z1, -1.0)):
        if not len(P):
            break
        d = sign * (P[:, :, axis] - bound)
        ins = d >= 0
        k = ins.sum(1)
        keep = k == 3
        outP, outN, outC = [P[keep]], [N[keep]], [C[keep]]
        newP, newN, newC = [], [], []
        for t in np.nonzero((k > 0) & (k < 3))[0]:
            poly = []
            for a in range(3):
                b = (a + 1) % 3
                if d[t, a] >= 0:
                    poly.append((P[t, a], N[t, a]))
                if (d[t, a] >= 0) != (d[t, b] >= 0):
                    s = d[t, a] / (d[t, a] - d[t, b])
                    pos = P[t, a] + (P[t, b] - P[t, a]) * s
                    pos[axis] = bound
                    poly.append((pos, N[t, a] + (N[t, b] - N[t, a]) * s))
            for q in range(1, len(poly) - 1):
                newP.append([poly[0][0], poly[q][0], poly[q + 1][0]])
                newN.append([poly[0][1], poly[q][1], poly[q + 1][1]])
                newC.append(C[t])
        if newP:
            outP.append(np.array(newP))
            outN.append(np.array(newN))
            outC.append(np.array(newC, dtype=C.dtype))
        P, N, C = np.concatenate(outP), np.concatenate(outN), np.concatenate(outC)
    if not len(P):
        return P, N, C
    area2 = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
    on_hi = (P[:, :, 0] >= x1 - 1e-9).all(1) | (P[:, :, 2] >= z1 - 1e-9).all(1)
    ok = (area2 > 2e-8) & ~on_hi
    n = np.linalg.norm(N, axis=2, keepdims=True)
    N = np.where(n > 1e-9, N / np.maximum(n, 1e-9), np.array([0.0, 1.0, 0.0]))
    return P[ok], N[ok], C[ok]


def _srgb_to_linear(c):
    return tuple(float(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c)


def _indexed(P, N):
    """Deduplicated vertices (position to 1 mm, normal to 0.001) and triangle indices; collapsed triangles dropped."""
    pos = np.round(P.reshape(-1, 3) * 1000).astype(np.int64)
    nrm = np.round(N.reshape(-1, 3) * 1000).astype(np.int64)
    uniq, inv = np.unique(np.concatenate([pos, nrm], axis=1), axis=0, return_inverse=True)
    idx = inv.reshape(-1, 3)
    idx = idx[(idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])]
    vp = (uniq[:, :3] / 1000.0).astype(np.float32)
    vn = (uniq[:, 3:] / 1000.0).astype(np.float32)
    ln = np.linalg.norm(vn, axis=1, keepdims=True)
    vn = np.where(ln > 1e-6, vn / np.maximum(ln, 1e-6), np.float32([0, 1, 0])).astype(np.float32)
    return vp, vn, idx.astype(np.uint32).reshape(-1)


def write_glb(path: Path, meshes: dict, colors: dict) -> int:
    """glTF 2.0 binary: one untransformed node per mesh, one primitive per material, PBR metallic 0 /
    roughness 1, base colour = the sRGB colour converted to the linear value glTF expects.
    meshes = {"Roads": {material: (P, N)}, "Ground": {...}}. Returns the triangle count."""
    chunks: list[bytes] = []
    views, accs, mats, mat_ix, mesh_docs, nodes = [], [], [], {}, [], []
    total = 0

    def add(blob: bytes, target: int, stride: int = 0) -> int:
        off = sum(len(c) for c in chunks)
        chunks.append(blob + b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(blob), "target": target, **({"byteStride": stride} if stride else {})})
        return len(views) - 1

    for mname, by_mat in meshes.items():
        prims = []
        for m, (P, N) in by_mat.items():
            if not len(P):
                continue
            vp, vn, idx = _indexed(P, N)
            if not len(idx):
                continue
            total += len(idx) // 3
            if m not in mat_ix:
                mat_ix[m] = len(mats)
                r, g, b = _srgb_to_linear(colors[m])
                mats.append({"name": m, "pbrMetallicRoughness": {"baseColorFactor": [r, g, b, 1.0],
                                                                 "metallicFactor": 0.0, "roughnessFactor": 1.0}})
            a_pos = len(accs)
            accs.append({"bufferView": add(vp.tobytes(), 34962), "componentType": 5126, "count": len(vp), "type": "VEC3",
                         "min": [float(v) for v in vp.min(0)], "max": [float(v) for v in vp.max(0)]})
            n16 = np.zeros((len(vn), 4), np.int16)          # normals in 16 bits (KHR_mesh_quantization), 0.002 degrees; padded to 8 bytes
            n16[:, :3] = np.rint(vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9) * 32767)
            accs.append({"bufferView": add(n16.tobytes(), 34962, 8), "componentType": 5122, "normalized": True, "count": len(vn), "type": "VEC3"})
            small = len(vp) < 65535
            accs.append({"bufferView": add(idx.astype(np.uint16 if small else np.uint32).tobytes(), 34963),
                         "componentType": 5123 if small else 5125, "count": len(idx), "type": "SCALAR"})
            prims.append({"attributes": {"POSITION": a_pos, "NORMAL": a_pos + 1}, "indices": a_pos + 2,
                          "material": mat_ix[m], "mode": 4})
        if prims:
            mesh_docs.append({"name": mname, "primitives": prims})
            nodes.append({"name": mname, "mesh": len(mesh_docs) - 1})
    blob = b"".join(chunks)
    blob += b"\0" * (-len(blob) % 4)
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_csdi_roads.py"},
           "extensionsUsed": ["KHR_mesh_quantization"], "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": mesh_docs,
           "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out)
    return total


def _top_and_class(P, C, x0, z0, n, res, min_up=0.3):
    """Highest up-facing surface at nodes x0 + i*res, z0 + j*res (same rule as check_ground.raster_top)
    and the class code of the triangle that gives it. NaN / 255 where nothing covers the node."""
    h = np.full((n, n), np.nan)
    c = np.full((n, n), CLS_NONE, np.uint8)
    if not len(P):
        return h, c
    nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    up = np.abs(nrm[:, 1]) > min_up * np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
    P, C = P[up], C[up]
    xz = P[:, :, [0, 2]]
    lo = np.maximum(np.floor((xz.min(1) - [x0, z0]) / res).astype(np.int64), 0)
    hi = np.minimum(np.ceil((xz.max(1) - [x0, z0]) / res).astype(np.int64), n - 1)
    w = np.maximum(hi[:, 0] - lo[:, 0] + 1, 0)
    d = np.maximum(hi[:, 1] - lo[:, 1] + 1, 0)
    counts = w * d
    cells, ys, cs = [], [], []
    start = 0
    while start < len(P):
        stop = start + max(1, int(np.searchsorted(np.cumsum(counts[start:]), 3_000_000)))
        sel = np.arange(start, stop)
        start = stop
        cnt = counts[sel]
        if cnt.sum() == 0:
            continue
        tid = np.repeat(sel, cnt)
        k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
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
        ins = ok & (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
        y = P[tid, 0, 1] * l0 + P[tid, 1, 1] * l1 + P[tid, 2, 1] * l2
        cells.append((jj * n + ii)[ins])
        ys.append(y[ins])
        cs.append(C[tid][ins])
    if not cells:
        return h, c
    cell, y, cl = np.concatenate(cells), np.concatenate(ys), np.concatenate(cs)
    order = np.lexsort((y, cell))
    cell, y, cl = cell[order], y[order], cl[order]
    last = np.r_[cell[1:] != cell[:-1], True]
    h.reshape(-1)[cell[last]] = y[last]
    c.reshape(-1)[cell[last]] = cl[last]
    return h, c


def build_facts(ns, roads, ground, tile_r, digest: str):
    """The ground facts grid (docs/CITY_GROUND_STAGE1.md): 201 x 201 nodes at 0.5 m, edges inclusive."""
    n, res = FACTS_N, FACTS_RES
    x0, z0 = tile_r[0], tile_r[1]
    xs = x0 + np.arange(n) * res
    zs = z0 + np.arange(n) * res
    GX, GZ = np.meshgrid(xs, zs)
    rp = [(P, C) for m, (P, N, C) in roads.items() if m not in NOT_WALKABLE]
    rP = np.concatenate([p for p, _ in rp]) if rp else np.zeros((0, 3, 3))
    rC = np.concatenate([c for _, c in rp]) if rp else np.zeros(0, np.uint8)
    hr, cr = _top_and_class(rP, rC, x0, z0, n, res)
    gP = ground[0] if ground is not None else np.zeros((0, 3, 3))
    hg, cg = _top_and_class(gP, np.zeros(len(gP), np.uint8), x0, z0, n, res)
    use_g = np.isnan(hr) | (~np.isnan(hg) & (hg > hr))
    height = np.where(use_g, hg, hr)
    cls = np.where(use_g, cg, cr)
    miss = np.isnan(height)
    if miss.any():  # steep faces (survey walls steeper than ~72 deg) are no "top": take the highest face there
        hr2, cr2 = _top_and_class(rP, rC, x0, z0, n, res, min_up=-1.0)
        hg2, cg2 = _top_and_class(gP, np.zeros(len(gP), np.uint8), x0, z0, n, res, min_up=-1.0)
        use_g2 = np.isnan(hr2) | (~np.isnan(hg2) & (hg2 > hr2))
        h2, c2 = np.where(use_g2, hg2, hr2), np.where(use_g2, cg2, cr2)
        height[miss], cls[miss] = h2[miss], c2[miss]
    miss = np.isnan(height)
    if miss.any():  # not covered by any mesh (should not happen): fall back to the survey itself
        height[miss] = ns.R.sample(GX[miss], GZ[miss])
        cls[miss] = CLS_NONE
    nosurvey = ns.R.hole_at(GX, GZ) & (cls == CLS_GROUND)
    cls[nosurvey] = CLS_NONE
    # signed distance to the nearest level-0 carriageway edge, negative inside (polygons beyond the tile included)
    cw = ns.cw_raw
    if cw is None or cw.is_empty:
        kd = np.full((n, n), KERB_DIST_CAP)
    else:
        pts = shapely.points(GX.ravel(), GZ.ravel())
        inside = shapely.contains_xy(cw, GX.ravel(), GZ.ravel())
        dist = shapely.distance(pts, cw.boundary)
        kd = np.clip(np.where(inside, -dist, dist), -KERB_DIST_CAP, KERB_DIST_CAP).reshape(n, n)
    return {"height": height.astype(np.float32), "cls": cls.astype(np.uint8), "kerb_dist": kd.astype(np.float32),
            "x0": np.float64(x0), "z0": np.float64(z0), "res": np.float64(res), "inputs_sha256": np.array(digest)}


def build_tile(tile: str, margin: float = 40.0, kerb_height: float = 0.15, stair_grade: float = 0.20) -> dict:
    """Build tile `block_<i>_<j>` and write its three outputs:
      assets/city/ground/<tile>.glb          meshes Roads and Ground, world metres, clipped to the tile
      assets/city/ground/<tile>_meta.json    the tile record (with inputs_sha256)
      tools/cache/ground_facts/<tile>.npz    height / cls / kerb_dist on a 0.5 m grid
    Everything is computed over the tile plus `margin`, then clipped to the tile square. Returns the meta."""
    digest = inputs_hash(tile, margin, kerb_height, stair_grade)
    ns = _compute(tile, margin, kerb_height, stair_grade, legacy=False)
    tile_r = ns.tile_r
    roads, ground = {}, None
    for m, (P, N, C) in ns.mesh.arrays().items():
        P, N, C = clip_tris(P, N, C, tile_r)
        if len(P):
            roads[m] = (P, N, C)
    for m, (P, N, C) in ns.ground.arrays().items():
        P, N, C = clip_tris(P, N, C, tile_r)
        if len(P):
            ground = (P, N, C)
    colors = dict(MAT_COLORS, survey_ground=GROUND_COLOR)
    glb_p = GROUND_DIR / f"{tile}.glb"
    meshes = {"Roads": {m: (P, N) for m, (P, N, _) in roads.items()},
              "Ground": {"survey_ground": (ground[0], ground[1])} if ground is not None else {}}
    n_tris = write_glb(glb_p, meshes, colors)
    facts = build_facts(ns, roads, ground, tile_r, digest)
    FACTS_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(FACTS_DIR / f"{tile}.npz", **facts)
    by_mat = {m: int(len(P)) for m, (P, _, _) in roads.items()}
    n_roads = sum(by_mat.values())
    n_ground = int(len(ground[0])) if ground is not None else 0
    warnings = [{"pg_uid": l["pg_uid"], "warning": "too steep for one straight flight"}
                for l in ns.lanes_meta if any(f["too_steep"] for f in l["flights"])]
    meta = {
        "tile": tile,
        "inputs_sha256": digest,
        "source": "HyD CSDI pavement polygons + Lands Department TERRAIN(TB) survey TIN (rasterised 0.25 m)",
        "tile_rect_xz": list(tile_r),
        "build_rect_xz": [round(v, 3) for v in ns.rect],
        "survey_raster_rect_xz": list(ns.raster_rect),
        "margin_m": margin,
        "survey_triangles": ns.R.triangles,
        "survey_spikes_flattened": ns.R.spikes_removed,
        "survey_no_data_nodes": int(ns.R.holes.sum()),
        "kerb_height_m": kerb_height,
        "stair_grade_threshold": stair_grade,
        "polygons": {k: ns.stats[k] for k in ("carriageway", "footway", "lane")},
        "tram_fill_m2": round(sum(q.area for q in tram_fill_in(box(*tile_r))), 1),
        "tram_fill_source": "tram_route in assets/map_data/district.json, +-%.1f m, gaps between level-0 polygons that are road (build_csdi_roads.tram_fill)" % TRAM_HALF_W,
        "stair_polys": ns.stats["stair_polys"],
        "flights": ns.stats["flights"],
        "risers": ns.stats["risers"],
        "retaining_wall_m": round(ns.stats["retaining_wall_m"], 1),
        "triangles": n_roads,
        "triangles_by_material": by_mat,
        "ground_triangles": n_ground,
        "total_triangles": n_tris,
        "glb_bytes": glb_p.stat().st_size,
        "lanes": ns.lanes_meta,
        "lane_warnings": warnings,
        "site_files_used": [str(p.relative_to(ROOT)) for p, _ in ns.site_list],
        "site_features": ns.site_stats,
        # [x0, z0, x1, z1] street-kit kerb segments (midpoint in this tile) the preview hides (None: layout.json not available)
        "street_kit_kerbs_hidden_xz": ns.kit_kerbs,
    }
    (GROUND_DIR / f"{tile}_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"TILE {tile}: {n_roads} road + {n_ground} ground tris, {meta['glb_bytes'] / 1e6:.2f} MB, "
          f"{ns.stats['stair_polys']} stair lanes", flush=True)
    return meta


# ---------------------------------------------------------------------------------------------
def build_legacy(block: str, margin: float, kerb_height: float, stair_grade: float) -> int:
    """The original per-block outputs (assets/city/csdi_roads/*.obj), kept until the previews move to the tiles."""
    out_dir = ROOT / "assets/city/csdi_roads"
    out_dir.mkdir(parents=True, exist_ok=True)
    ns = _compute(block, margin, kerb_height, stair_grade, legacy=True)
    mesh, ground, rect = ns.mesh, ns.ground, ns.rect
    obj_p = out_dir / f"{block}_csdi_roads.obj"
    n_tris = mesh.write(obj_p, out_dir / f"{block}_csdi_roads.mtl", MAT_COLORS, block)
    g_obj = out_dir / f"{block}_survey_ground.obj"
    n_ground = ground.write(g_obj, out_dir / f"{block}_survey_ground.mtl", {"survey_ground": GROUND_COLOR}, f"{block}_ground")
    site_stats = ns.site_stats[0] if ns.site_stats else None
    meta = {
        "block": block,
        "source": "HyD CSDI pavement polygons + Lands Department TERRAIN(TB) survey TIN (rasterised 0.25 m)",
        "build_rect_xz": [round(v, 3) for v in rect],
        "survey_triangles": ns.R.triangles,
        "survey_spikes_flattened": ns.R.spikes_removed,
        "kerb_height_m": kerb_height,
        "stair_grade_threshold": stair_grade,
        "polygons": {k: ns.stats[k] for k in ("carriageway", "footway", "lane")},
        "stair_polys": ns.stats["stair_polys"],
        "flights": ns.stats["flights"],
        "risers": ns.stats["risers"],
        "retaining_wall_m": round(ns.stats["retaining_wall_m"], 1),
        "triangles": n_tris,
        "triangles_by_material": {k: len(v) for k, v in mesh.tris.items()},
        "ground_obj": g_obj.name,
        "ground_triangles": n_ground,
        "lanes": ns.lanes_meta,
        "site_features": site_stats,
        # [x0, z0, x1, z1] street-kit kerb segments the preview hides (None: layout.json not available)
        "street_kit_kerbs_hidden_xz": ns.kit_kerbs,
    }
    (out_dir / f"{block}_csdi_roads_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"BAKED {obj_p.relative_to(ROOT)}: {len(ns.feats)} polygons, {ns.stats['stair_polys']} stair lanes / "
          f"{ns.stats['flights']} flights / {ns.stats['risers']} risers, {ns.stats['retaining_wall_m']:.0f} m retaining wall, "
          f"{n_tris} tris; ground {n_ground} tris")
    for lane in ns.lanes_meta:
        flag = " TOO STEEP FOR ONE STRAIGHT FLIGHT (check Street View)" if any(f["too_steep"] for f in lane["flights"]) else ""
        print(f"  lane {lane['pg_uid']}: {lane['walk_range_m'][0]}-{lane['walk_range_m'][1]} m, "
              f"{len(lane['flights'])} flights{flag}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block", help="Block / tile name, e.g. block_-1_1")
    ap.add_argument("--tile", action="store_true",
                    help="build the stage 1 tile outputs (assets/city/ground/, ground facts) instead of the legacy OBJ")
    ap.add_argument("--kerb-height", type=float, default=0.15, help="Footway kerb above the carriageway (m, default 0.15)")
    ap.add_argument("--stair-grade", type=float, default=0.20, help="Lane profile grade above which it is a stair flight (default 0.20)")
    ap.add_argument("--margin", type=float, default=40.0, help="Metres beyond the 100 m block square to build (default 40)")
    args = ap.parse_args()
    if args.tile:
        build_tile(args.block, args.margin, args.kerb_height, args.stair_grade)
        return 0
    return build_legacy(args.block, args.margin, args.kerb_height, args.stair_grade)


if __name__ == "__main__":
    raise SystemExit(main())
