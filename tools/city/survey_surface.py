#!/usr/bin/env python3
"""Exact LandsD survey ground (TERRAIN(TB) TIN) rasterised on a fine grid for one area.

The 2 m `terrain_heights.bin` grid averages the survey and is re-levelled along
OSM roads by grade_roads.py, which turns retaining walls into 2-4 m ramps and
moves stair landings by metres. This module rasterises the original survey
triangles (not a re-triangulation of their vertices) so walls stay as sharp as
the survey draws them.

The heights include the street levelling of street_levels.py unless level=False is asked for.

Data (c) Lands Department, HKSAR Government, via DATA.GOV.HK.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landsd_index import SHEETS  # noqa: E402
from landsd_terrain import affine, projection, read_accessor, sheet_tile, ensure_extracted  # noqa: E402

from placements import DATUM  # noqa: E402

SPIKE_MAX_EDGE_M = 6.0   # longest triangle edge at a vertex that may take the despiked height
ROOT = Path(__file__).resolve().parents[2]
LEVELS = ROOT / 'tools/cache/street_levels.npz'


_LEVELS = None


def street_shift(x, z):
    """How far street_levels.py moves the ground at (x, z), bilinear on its 1 m grid; 0 outside it."""
    global _LEVELS
    if _LEVELS is None:
        with np.load(LEVELS) as f:
            _LEVELS = f["shift"].astype(np.float32) / 1000.0, float(f["x0"]), float(f["z0"])
    g, x0, z0 = _LEVELS
    x, z = np.asarray(x, float), np.asarray(z, float)
    return ndimage.map_coordinates(g, [z.ravel() - z0, x.ravel() - x0], order=1, mode="constant", cval=0.0).reshape(x.shape)


def survey_affine(datum=DATUM):
    """Survey grid (E, N) -> game (x, z) on the same grid as the pavements, road markings and buildings. landsd_index.py uses a
    rounded map conversion that puts the survey DATUM too far west and north; every reader of the survey ground goes through here."""
    A = affine(projection())
    return lambda e, n: np.asarray(A(e, n), float) + np.asarray(datum, float)


def _sheet_triangles(sheet: str, A, rect):
    import glob
    ensure_extracted(sheet)
    paths = glob.glob(str(ROOT / f'tools/map_source/landsd/extracted/{sheet}/TERRAIN(TB)/*/*.gltf'))
    if not paths:
        return None
    path = Path(paths[0])
    g = json.loads(path.read_text())
    binary = (path.parent / g['buffers'][0]['uri']).read_bytes()
    prim = g['meshes'][0]['primitives'][0]
    pos = read_accessor(g, binary, prim['attributes']['POSITION']).astype(np.float64)
    idx = read_accessor(g, binary, prim['indices']).reshape(-1, 3).astype(np.int64)
    M = np.array(g['nodes'][0]['matrix'], dtype=np.float64).reshape(4, 4).T
    world = pos @ M[:3, :3].T + M[:3, 3]
    E, N, H = world[:, 0], -world[:, 2], world[:, 1]
    tile = sheet_tile(sheet)
    good = (H > -10) & (H < 600) & (E >= tile[0] - 5) & (E <= tile[2] + 5) & (N >= tile[1] - 5) & (N <= tile[3] + 5)
    idx = idx[good[idx].all(1)]
    xz = A(E, N)
    tri = xz[idx]                       # (n, 3, 2)
    lo, hi = tri.min(1), tri.max(1)
    x0, z0, x1, z1 = rect
    keep = (hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= z0) & (lo[:, 1] <= z1)
    return tri[keep], H[idx[keep]]


def _sheet_polygon(sheet: str, A) -> np.ndarray:
    """The sheet's nominal rectangle in game xz as a counter-clockwise (x, z) quad. Neighbouring sheets'
    rectangles share their edges exactly (same corner values), so they tile the plane without overlap."""
    t = sheet_tile(sheet)
    q = np.asarray(A(np.array([t[0], t[2], t[2], t[0]], float), np.array([t[1], t[1], t[3], t[3]], float)), float)
    area2 = (q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]).sum()
    return q if area2 > 0 else q[::-1].copy()


def clip_to_convex(tri, th, poly):
    """Cut triangles tri (n, 3, 2) with vertex heights th (n, 3) to a convex counter-clockwise polygon
    (Sutherland-Hodgman per edge, then a fan); heights are interpolated along the cut. Returns (tri, th)."""
    for k in range(len(poly)):
        if not len(tri):
            break
        a, b = poly[k], poly[(k + 1) % len(poly)]
        e = b - a
        d = e[0] * (tri[:, :, 1] - a[1]) - e[1] * (tri[:, :, 0] - a[0])
        ins = d >= 0
        cnt = ins.sum(1)
        keep = cnt == 3
        out_t, out_h = [tri[keep]], [th[keep]]
        new_t, new_h = [], []
        for t in np.nonzero((cnt > 0) & (cnt < 3))[0]:
            pts = []
            for i in range(3):
                j = (i + 1) % 3
                if d[t, i] >= 0:
                    pts.append((tri[t, i], th[t, i]))
                if (d[t, i] >= 0) != (d[t, j] >= 0):
                    s = d[t, i] / (d[t, i] - d[t, j])
                    pts.append((tri[t, i] + (tri[t, j] - tri[t, i]) * s, th[t, i] + (th[t, j] - th[t, i]) * s))
            for q in range(1, len(pts) - 1):
                new_t.append([pts[0][0], pts[q][0], pts[q + 1][0]])
                new_h.append([pts[0][1], pts[q][1], pts[q + 1][1]])
        if new_t:
            out_t.append(np.array(new_t))
            out_h.append(np.array(new_h))
        tri, th = np.concatenate(out_t), np.concatenate(out_h)
    if len(tri):
        v0, v1 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        ok = np.abs(v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]) > 1e-9
        tri, th = tri[ok], th[ok]
    return tri, th


class SurveyRaster:
    """Survey ground heights on nodes x0 + i*res, z0 + j*res covering rect = (x0, z0, x1, z1)."""

    def __init__(self, rect, res: float = 0.25, datum=DATUM, level: bool = True):
        """`datum`: (0, 0) only for the old block_-1_1 files (--legacy), which were built before the correction.
        `level`: add the street levelling (street_levels.py); False gives the heights as surveyed."""
        self.A = survey_affine(datum)
        self.x0, self.z0 = float(rect[0]), float(rect[1])
        self.res = res
        self.nx = int(np.ceil((rect[2] - rect[0]) / res)) + 1
        self.nz = int(np.ceil((rect[3] - rect[1]) / res)) + 1
        self.h = np.full((self.nz, self.nx), np.nan, dtype=np.float64)
        A = self.A
        n_tris = 0
        self._sheets = []               # (sheet, tri, th) as read, for owned_triangles()
        for sheet in SHEETS:
            got = _sheet_triangles(sheet, A, rect)
            if got is None or len(got[0]) == 0:
                continue
            tri, th = got
            n_tris += len(tri)
            self._sheets.append((sheet, tri, th))
            self._raster(tri, th)
        if np.isnan(self.h).all():
            raise SystemExit(f'No survey terrain covers {rect}')
        holes = np.isnan(self.h)
        self.holes = holes.copy()   # nodes the survey did not cover (filled below with the nearest value)
        if holes.any():  # sea / sheet gaps: nearest surveyed value
            _, (ji, ii) = ndimage.distance_transform_edt(holes, return_indices=True)
            self.h = self.h[ji, ii]
        self.triangles = n_tris
        self.despiked = np.zeros(self.h.shape, bool)   # nodes _despike changed
        self.h_surveyed = self.h.copy()                # heights before _despike
        self.spikes_removed = self._despike()
        self.level = level and tuple(datum) == tuple(DATUM)
        if self.level:
            self.shift = street_shift(*self.node_xz())
            self.h = self.h + self.shift

    def _despike(self, size_m: float = 1.25, tol_m: float = 0.4, max_area_m2: float = 2.0) -> int:
        """Flatten isolated survey spikes and pits (single vertices on posts, wall bases next to
        buildings) to the local median. Only small blobs are touched, so retaining walls,
        whose edges a median filter keeps, are left as surveyed."""
        k = max(3, int(round(size_m / self.res)) | 1)
        med = ndimage.median_filter(self.h, size=k, mode='nearest')
        off = np.abs(self.h - med) > tol_m
        lab, n = ndimage.label(off)
        if n == 0:
            return 0
        sizes = ndimage.sum(off, lab, index=np.arange(1, n + 1)) * self.res * self.res
        small = np.zeros(n + 1, bool)
        small[1:] = sizes <= max_area_m2
        fix = small[lab]
        self.despiked = fix
        self.h = np.where(fix, med, self.h)
        return int(small.sum())

    def _raster(self, tri, th, chunk: int = 4_000_000):
        r = self.res
        lo = np.floor((tri.min(1) - [self.x0, self.z0]) / r).astype(np.int64)
        hi = np.ceil((tri.max(1) - [self.x0, self.z0]) / r).astype(np.int64)
        lo = np.maximum(lo, 0)
        hi = np.minimum(hi, [self.nx - 1, self.nz - 1])
        w = np.maximum(hi[:, 0] - lo[:, 0] + 1, 0)
        d = np.maximum(hi[:, 1] - lo[:, 1] + 1, 0)
        counts = w * d
        order = np.arange(len(tri))
        start = 0
        while start < len(order):
            # take triangles until the candidate-node budget is used
            cum = np.cumsum(counts[start:])
            stop = start + max(1, int(np.searchsorted(cum, chunk)))
            sel = order[start:stop]
            start = stop
            c = counts[sel]
            if c.sum() == 0:
                continue
            t_id = np.repeat(sel, c)
            k = np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c)
            ii = lo[t_id, 0] + k % w[t_id]
            jj = lo[t_id, 1] + k // w[t_id]
            px = self.x0 + ii * r
            pz = self.z0 + jj * r
            a, b, cc = tri[t_id, 0], tri[t_id, 1], tri[t_id, 2]
            v0x, v0z = b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]
            v1x, v1z = cc[:, 0] - a[:, 0], cc[:, 1] - a[:, 1]
            v2x, v2z = px - a[:, 0], pz - a[:, 1]
            den = v0x * v1z - v1x * v0z
            ok = np.abs(den) > 1e-12
            den = np.where(ok, den, 1.0)
            l1 = (v2x * v1z - v1x * v2z) / den
            l2 = (v0x * v2z - v2x * v0z) / den
            l0 = 1.0 - l1 - l2
            eps = -1e-7
            inside = ok & (l0 >= eps) & (l1 >= eps) & (l2 >= eps)
            hv = l0 * th[t_id, 0] + l1 * th[t_id, 1] + l2 * th[t_id, 2]
            self.h[jj[inside], ii[inside]] = hv[inside]

    def owned_triangles(self):
        """The survey's own triangles, one sheet per spot: each sheet keeps the part of its triangles inside its
        nominal rectangle (see _sheet_polygon). Adjacent sheets' rectangles share edges exactly, so no spot is
        covered twice; a spot inside a sheet's rectangle that its data does not reach stays a hole.
        Vertex heights are the triangles' own, except at vertices on nodes _despike flattened, which take the
        despiked raster value. As surveyed: the caller adds street_shift(). Returns (tri (n, 3, 2), height (n, 3))."""
        A = self.A
        all_t, all_h = [], []
        for sheet, tri, th in self._sheets:
            t, h = clip_to_convex(tri, th, _sheet_polygon(sheet, A))
            if len(t):
                all_t.append(t)
                all_h.append(h)
        if not all_t:
            return np.zeros((0, 3, 2)), np.zeros((0, 3))
        tri, th = np.concatenate(all_t), np.concatenate(all_h)
        x, z = tri[:, :, 0].ravel(), tri[:, :, 1].ravel()
        i = np.clip(np.rint((x - self.x0) / self.res).astype(np.int64), 0, self.nx - 1)
        j = np.clip(np.rint((z - self.z0) / self.res).astype(np.int64), 0, self.nz - 1)
        inside = (x >= self.x0) & (x <= self.x0 + (self.nx - 1) * self.res) & (z >= self.z0) & (z <= self.z0 + (self.nz - 1) * self.res)
        flat = self.despiked[j, i] & inside
        if flat.any():
            # only where the spike is this vertex's own: its height lies within the surveyed heights of the
            # nodes around it (a huge triangle's corner on a coast must keep its height)
            f = np.nonzero(flat)[0]
            fi = np.clip(np.floor((x[f] - self.x0) / self.res).astype(np.int64), 0, self.nx - 2)
            fj = np.clip(np.floor((z[f] - self.z0) / self.res).astype(np.int64), 0, self.nz - 2)
            c = np.stack([self.h_surveyed[fj, fi], self.h_surveyed[fj, fi + 1],
                          self.h_surveyed[fj + 1, fi], self.h_surveyed[fj + 1, fi + 1]])
            vh = th.ravel()[f]
            own = (vh >= c.min(0) - 0.25) & (vh <= c.max(0) + 0.25)
            # ... and every triangle around the vertex is small: a spike on a post is a small-triangle feature,
            # while despiking would drag the corner of a coastal or other huge triangle with it
            edge = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2).max(1)      # longest edge per triangle
            key = np.round(np.column_stack([x, z]) * 1000).astype(np.int64)
            _, inv = np.unique(key, axis=0, return_inverse=True)
            inv = inv.ravel()
            worst = np.zeros(inv.max() + 1)
            np.maximum.at(worst, inv, np.repeat(edge, 3))
            own &= worst[inv[f]] <= SPIKE_MAX_EDGE_M
            flat = np.zeros_like(flat)
            flat[f[own]] = True
        if flat.any():
            th = th.ravel().copy()
            th[flat] = self.sample(x[flat], z[flat]) - (street_shift(x[flat], z[flat]) if self.level else 0.0)
            th = th.reshape(-1, 3)
        return tri, th

    # -- sampling ---------------------------------------------------------------------------
    def node_xz(self):
        xs = self.x0 + np.arange(self.nx) * self.res
        zs = self.z0 + np.arange(self.nz) * self.res
        return np.meshgrid(xs, zs)

    def bilinear(self, grid: np.ndarray, x, z):
        x = np.asarray(x, dtype=np.float64)
        z = np.asarray(z, dtype=np.float64)
        fx = np.clip((x - self.x0) / self.res, 0, self.nx - 1.000001)
        fz = np.clip((z - self.z0) / self.res, 0, self.nz - 1.000001)
        i = np.floor(fx).astype(np.int64)
        j = np.floor(fz).astype(np.int64)
        tx, tz = fx - i, fz - j
        return ((grid[j, i] * (1 - tx) + grid[j, i + 1] * tx) * (1 - tz)
                + (grid[j + 1, i] * (1 - tx) + grid[j + 1, i + 1] * tx) * tz)

    def sample(self, x, z):
        return self.bilinear(self.h, x, z)

    def hole_at(self, x, z):
        """True where the nearest raster node had no survey data (its height is filled in)."""
        i = np.clip(np.rint((np.asarray(x) - self.x0) / self.res).astype(np.int64), 0, self.nx - 1)
        j = np.clip(np.rint((np.asarray(z) - self.z0) / self.res).astype(np.int64), 0, self.nz - 1)
        return self.holes[j, i]

    def masked_smooth(self, mask: np.ndarray, sigma_m: float, reject_m: float = 0.35, passes: int = 2) -> np.ndarray:
        """Survey smoothed only over `mask` (normalised convolution), with kerbs, wall
        edges and other outliers further than reject_m from the fit dropped and refit."""
        s = sigma_m / self.res
        w = mask.astype(np.float64)
        fit = self.h
        for _ in range(passes + 1):
            num = ndimage.gaussian_filter(self.h * w, s, mode='nearest')
            den = ndimage.gaussian_filter(w, s, mode='nearest')
            fit = np.where(den > 1e-6, num / np.maximum(den, 1e-6), self.h)
            w = mask & (np.abs(self.h - fit) <= reject_m)
            w = w.astype(np.float64)
        # Normalised convolution leaves the far field undefined; grow outward so polygon
        # edges sampled between nodes never read survey outside the mask.
        support = ndimage.gaussian_filter(mask.astype(np.float64), s, mode='nearest') > 1e-3
        if (~support).any():
            _, (ji, ii) = ndimage.distance_transform_edt(~support, return_indices=True)
            fit = fit[ji, ii]
        return fit
