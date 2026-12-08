"""Grade the surveyed ground under the road network.

The LandsD terrain grid is a bare-earth survey: under carriageways it carries
kerbs, walls and survey noise, so roads draped straight onto it rolled like a
washboard. Real Hong Kong roads climb steeply but smoothly.

This step fits a smooth height profile along the road graph (keeping linear
grades, removing curvature shorter than about SMOOTH_M), then writes that
profile back into the 2 m grid: level across each carriageway and its
footways, feathered back to the survey over FEATHER_M beyond.

Reads tools/source/city/terrain_raw.bin (the ungraded survey grid written by
import_map.py) and rewrites assets/map_data/terrain_heights.bin plus node
heights in district.json, so road meshes, collision and gameplay agree.
"""
import json, math
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'tools/source/city/terrain_raw.bin'
OUT = ROOT / 'assets/map_data/terrain_heights.bin'
DISTRICT = ROOT / 'assets/map_data/district.json'
SUB_M = 4.0          # virtual node spacing along edges
SMOOTH_M = 14.0      # bumps shorter than this are removed; longer slopes kept
CORE_M = 2.2         # level beyond the carriageway edge (footway)
FEATHER_M = 5.0      # then blend back to the survey over this distance


def footprints(t, nx, nz):
    from PIL import Image, ImageDraw
    ox, oz = t['origin']; step = t['step']
    img = Image.new('1', (nx, nz)); draw = ImageDraw.Draw(img)
    for f in sorted((ROOT / 'assets/city/manifests').glob('block_*.json')):
        for b in json.loads(f.read_text()).get('buildings', []):
            g = b.get('ground_geometry')
            if not isinstance(g, dict): continue
            polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
            for poly in polys:
                if not poly or len(poly[0]) < 3: continue
                draw.polygon([((x - ox) / step, (z - oz) / step) for x, z in poly[0]], fill=1)
    return np.array(img, bool)


def main():
    d = json.loads(DISTRICT.read_text())
    t = d['terrain']; nx, nz, step = t['nx'], t['nz'], t['step']; ox, oz = t['origin']
    water = float(t.get('water_level', 0.0))
    if not RAW.exists():
        RAW.parent.mkdir(parents=True, exist_ok=True); RAW.write_bytes(OUT.read_bytes())
    raw = np.fromfile(RAW, dtype='<f4').reshape(nz, nx).astype(np.float64)

    def sample(x, z, r):
        # Robust local ground: median of survey posts within r (kerbs and walls are outliers).
        i0 = max(0, int((x - r - ox) / step)); i1 = min(nx - 1, int((x + r - ox) / step) + 1)
        j0 = max(0, int((z - r - oz) / step)); j1 = min(nz - 1, int((z + r - oz) / step) + 1)
        gx = ox + np.arange(i0, i1 + 1) * step; gz = oz + np.arange(j0, j1 + 1) * step
        m = (gx[None, :] - x) ** 2 + (gz[:, None] - z) ** 2 <= r * r
        v = raw[j0:j1 + 1, i0:i1 + 1][m]
        v = v[abs(v - water) > 1e-3]  # cells outside the survey are filled with exactly the sea level
        return float(np.median(v)) if v.size else None

    # --- graph with virtual nodes every SUB_M --------------------------------
    nodes = d['nodes']; xz = [(n[0], n[2]) for n in nodes]; hw_node = [0.0] * len(nodes)
    segs = []  # (u, v, halfwidth)
    for e in d['edges']:
        a, b = e['i'], e['j']; hw = float(e['width']) * 0.5
        hw_node[a] = max(hw_node[a], hw); hw_node[b] = max(hw_node[b], hw)
        ax, az = xz[a]; bx, bz = xz[b]; L = math.hypot(bx - ax, bz - az)
        n = max(1, math.ceil(L / SUB_M)); chain = [a]
        for k in range(1, n):
            xz.append((ax + (bx - ax) * k / n, az + (bz - az) * k / n)); hw_node.append(hw); chain.append(len(xz) - 1)
        chain.append(b)
        for u, v in zip(chain, chain[1:]): segs.append((u, v, hw))
    N = len(xz); P = np.array(xz)
    r0 = [sample(x, z, min(max(hw_node[k], 1.0), 4.0)) for k, (x, z) in enumerate(xz)]
    known = np.array([r is not None for r in r0]); r0 = np.array([water if r is None else r for r in r0])

    # --- smoothing: minimise sum c (h - r)^2 + lam * sum len (curvature)^2 -----
    U = np.array([s[0] for s in segs]); V = np.array([s[1] for s in segs])
    L = np.maximum(np.hypot(*(P[U] - P[V]).T), 0.3)
    length = np.bincount(U, L / 2, N) + np.bincount(V, L / 2, N)
    deg = np.bincount(U, minlength=N) + np.bincount(V, minlength=N)
    w = 1.0 / L
    wsum = np.bincount(U, w, N) + np.bincount(V, w, N)
    dbar = (np.bincount(U, L, N) + np.bincount(V, L, N)) / np.maximum(deg, 1)
    # Row i of C: (h_i - sum_j w_ij h_j / sum w) * 2 / dbar^2 = second derivative (1/m).
    rows = np.concatenate([np.arange(N), U, V]); cols = np.concatenate([np.arange(N), V, U])
    vals = np.concatenate([np.ones(N), -w / wsum[U], -w / wsum[V]])
    scale = np.where(deg >= 2, 2.0 / np.maximum(dbar, 1.0) ** 2, 0.0)  # dead ends keep their slope
    C = diags(scale) @ coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
    lam = SMOOTH_M ** 4 / 4.0
    Q = (C.T @ diags(length) @ C) * lam
    robust = np.ones(N); h = r0.copy()
    for _ in range(4):  # IRLS: survey spikes (walls, kerbs) lose their pull
        c = length * robust * np.where(known, 1.0, 1e-6)
        h = spsolve((diags(c) + Q).tocsc(), c * r0)
        robust = 1.0 / (1.0 + ((h - r0) / 0.6) ** 2)
    mv = abs(h - r0)[known]
    print('graph nodes %d (%d unsurveyed), segments %d; node move median %.2f p95 %.2f max %.2f m' % (
        N, (~known).sum(), len(segs), np.median(mv), np.percentile(mv, 95), mv.max()))

    # --- write the corridor into the grid -----------------------------------
    # Carriageway cells take only the carriageways they lie on; footway cells blend
    # the footways around them. Parallel roads at different levels stay apart.
    acc = np.zeros((2, nz, nx)); wacc = np.zeros((2, nz, nx))
    best_e = np.full((nz, nx), np.inf); best_h = np.zeros((nz, nx))
    for (u, v, hw) in segs:
        a = P[u]; b = P[v]; ha, hb = h[u], h[v]; R = hw + CORE_M + FEATHER_M
        i0 = max(0, int((min(a[0], b[0]) - R - ox) / step)); i1 = min(nx - 1, int((max(a[0], b[0]) + R - ox) / step) + 1)
        j0 = max(0, int((min(a[1], b[1]) - R - oz) / step)); j1 = min(nz - 1, int((max(a[1], b[1]) + R - oz) / step) + 1)
        gx = ox + np.arange(i0, i1 + 1) * step; gz = oz + np.arange(j0, j1 + 1) * step
        X, Z = np.meshgrid(gx, gz)
        ab = b - a; L2 = max(ab @ ab, 1e-9)
        s = np.clip(((X - a[0]) * ab[0] + (Z - a[1]) * ab[1]) / L2, 0, 1)
        dist = np.hypot(X - (a[0] + s * ab[0]), Z - (a[1] + s * ab[1]))
        hh = ha + (hb - ha) * s; ex = dist - hw
        wt = 1.0 / (0.25 + dist ** 2)
        sl = (slice(j0, j1 + 1), slice(i0, i1 + 1))
        for k, inside in enumerate((ex <= 0, ex <= CORE_M)):
            acc[k][sl] += np.where(inside, wt * hh, 0); wacc[k][sl] += np.where(inside, wt, 0)
        better = ex < best_e[sl]
        best_e[sl] = np.where(better, ex, best_e[sl]); best_h[sl] = np.where(better, hh, best_h[sl])
    graded = raw.copy()
    ground = abs(raw - water) > 1e-3
    road = (wacc[0] > 0) & ground
    core = (wacc[1] > 0) & ground
    graded[core] = acc[1][core] / wacc[1][core]
    graded[road] = acc[0][road] / wacc[0][road]
    # Surveyed buildings keep their own ground outside the carriageway, so the
    # feather never opens a gap under a facade.
    fe = (~core) & ground & (best_e < CORE_M + FEATHER_M) & ~footprints(t, nx, nz)
    tt = np.clip((best_e[fe] - CORE_M) / FEATHER_M, 0, 1); tt = tt * tt * (3 - 2 * tt)
    graded[fe] = best_h[fe] * (1 - tt) + raw[fe] * tt
    # Never sink surveyed land into the sea surface (the ground mesh drops cells below water + 1).
    land = raw >= water + 1.0
    graded[land] = np.maximum(graded[land], water + 1.02)
    moved = abs(graded - raw)[core | fe]
    print('grid cells graded %d; move median %.2f p95 %.2f max %.2f m' % (moved.size, np.median(moved), np.percentile(moved, 95), moved.max()))
    OUT.write_bytes(graded.astype('<f4').tobytes())

    # Node heights follow the graded surface.
    def at(x, z):
        u = (x - ox) / step; v = (z - oz) / step; i = min(int(u), nx - 2); j = min(int(v), nz - 2); fu = u - i; fv = v - j
        return float((graded[j, i] * (1 - fu) + graded[j, i + 1] * fu) * (1 - fv) + (graded[j + 1, i] * (1 - fu) + graded[j + 1, i + 1] * fu) * fv)
    for n in nodes: n[1] = round(at(n[0], n[2]), 3)
    for e in d['edges']:
        e['a'][1] = nodes[e['i']][1]; e['b'][1] = nodes[e['j']][1]
    DISTRICT.write_text(json.dumps(d, separators=(',', ':')))


if __name__ == '__main__':
    main()
