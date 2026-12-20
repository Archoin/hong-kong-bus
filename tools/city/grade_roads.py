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
STEP_M = 1.0         # a jump this big between grid posts is a level change, not a slope
WALL_AT = 0.85       # wall line sits this far from the upper post toward the lower one
WALLS = ROOT / 'assets/map_data/walls.json'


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
    # The Pedder Street Underpass is built as its own structure (underpass.py):
    # its surveyed trench is neither sampled for street heights nor kept.
    import underpass
    cut = underpass.plan_mask(t, pad=2.0)
    raw_s = raw.copy(); raw_s[cut] = water

    def sample(x, z, r):
        # Robust local ground: median of survey posts within r (kerbs and walls are outliers).
        i0 = max(0, int((x - r - ox) / step)); i1 = min(nx - 1, int((x + r - ox) / step) + 1)
        j0 = max(0, int((z - r - oz) / step)); j1 = min(nz - 1, int((z + r - oz) / step) + 1)
        gx = ox + np.arange(i0, i1 + 1) * step; gz = oz + np.arange(j0, j1 + 1) * step
        m = (gx[None, :] - x) ** 2 + (gz[:, None] - z) ** 2 <= r * r
        v = raw_s[j0:j1 + 1, i0:i1 + 1][m]
        v = v[abs(v - water) > 1e-3]  # cells outside the survey are filled with exactly the sea level
        return float(np.median(v)) if v.size else None

    # --- graph with virtual nodes every SUB_M --------------------------------
    nodes = d['nodes']; xz = [(n[0], n[2]) for n in nodes]; hw_node = [0.0] * len(nodes)
    segs = []  # (u, v, halfwidth)
    for e in d['edges']:
        if e.get('underpass'): continue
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
    length = np.maximum(np.bincount(U, L / 2, N) + np.bincount(V, L / 2, N), 1e-3)  # unlinked nodes (underpass) stay put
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
    best_e = np.full((nz, nx), np.inf); best_h = np.zeros((nz, nx)); centre = np.full((nz, nx), np.inf)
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
        centre[sl] = np.minimum(centre[sl], dist)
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
    # Across the carriageway: smooth lumps with opposite-neighbour pairs. A pair's
    # mean is the linear estimate, so steep grades (Eastern Street, 25%) are kept
    # exactly; a pair straddling a level change (big curvature) is not used, so
    # split-level carriageways stay apart for walls() below.
    for _ in range(10):
        acc_s = np.zeros_like(graded); cnt = np.zeros_like(graded)
        for dj, di in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = np.roll(np.roll(graded, dj, 0), di, 1); b = np.roll(np.roll(graded, -dj, 0), -di, 1)
            am = np.roll(np.roll(road, dj, 0), di, 1); bm = np.roll(np.roll(road, -dj, 0), -di, 1)
            mid = (a + b) * 0.5
            ok = road & am & bm & (abs(mid - graded) < 0.3)
            acc_s += np.where(ok, mid, 0); cnt += ok
        upd = road & (cnt > 0)
        graded[upd] = (0.5 * graded + 0.5 * acc_s / np.maximum(cnt, 1))[upd]
    # The trench fills to street level: the deck over the covered box and the
    # ground the open ramps are cut from. Street cells keep their graded height.
    fill = cut & ~road
    for _ in range(400):
        avg = (np.roll(graded, 1, 0) + np.roll(graded, -1, 0) + np.roll(graded, 1, 1) + np.roll(graded, -1, 1)) / 4
        graded[fill] = avg[fill]
    moved = abs(graded - raw)[core | fe]
    print('grid cells graded %d; move median %.2f p95 %.2f max %.2f m' % (moved.size, np.median(moved), np.percentile(moved, 95), moved.max()))
    before = graded.copy()
    sharpen(graded, core, ground)
    despike(graded, road, ground)
    # A wall must never cut a drivable centreline (OSM puts some links across a
    # level change): those cells go back to their ramp and are left as ground.
    from shapely.geometry import LineString
    from shapely.strtree import STRtree
    lines = [LineString([(e['a'][0], e['a'][2]), (e['b'][0], e['b'][2])]) for e in d['edges'] if not e.get('underpass')]
    tree = STRtree(lines)
    keep_out = footprints(t, nx, nz) | ~ground | cut
    for _ in range(3):
        cells = walls(graded, core, road, keep_out, t, write=False)
        cut = []
        for c in cells:
            w = c['wall']; seg = LineString([(w[0][0], w[0][2]), (w[2][0], w[2][2])])
            if any(lines[k].intersects(seg) for k in tree.query(seg)): cut.append(c)
        if not cut: break
        for c in cut:
            j, i = c['j'], c['i']
            graded[j:j + 2, i:i + 2] = before[j:j + 2, i:i + 2]
            keep_out[j:j + 2, i:i + 2] = True
    OUT.write_bytes(graded.astype('<f4').tobytes())
    walls(graded, core, road, keep_out, t)

    # Node heights follow the graded surface.
    def at(x, z):
        u = (x - ox) / step; v = (z - oz) / step; i = min(int(u), nx - 2); j = min(int(v), nz - 2); fu = u - i; fv = v - j
        return float((graded[j, i] * (1 - fu) + graded[j, i + 1] * fu) * (1 - fv) + (graded[j + 1, i] * (1 - fu) + graded[j + 1, i + 1] * fu) * fv)
    for n in nodes: n[1] = round(at(n[0], n[2]), 3)
    underpass.finish(graded, d, t)
    for e in d['edges']:
        e['a'][1] = nodes[e['i']][1]; e['b'][1] = nodes[e['j']][1]
    DISTRICT.write_text(json.dumps(d, separators=(',', ':')))


def sharpen(H, core, ground):
    """A level change smeared over two cells (31.6, 28.2, 22.1) would become two
    half walls with a ramp between. A post on a slope steeper than 1:2 between
    two neighbours that differ by a wall's height joins the nearer level."""
    near = core.copy()
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            near |= np.roll(np.roll(core, dj, 0), di, 1)
    snapped = 0
    for _ in range(3):
        best = np.zeros_like(H); target = H.copy()
        for dj, di in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = np.roll(np.roll(H, dj, 0), di, 1); b = np.roll(np.roll(H, -dj, 0), -di, 1)
            span = abs(a - b); lo = np.minimum(a, b); hi = np.maximum(a, b)
            between = (H > lo + 0.5) & (H < hi - 0.5) & (span > 2 * STEP_M)
            pick = np.where(H - lo < hi - H, lo, hi)
            better = between & (span > best)
            best = np.where(better, span, best); target = np.where(better, pick, target)
        m = near & ground & (best > 0)
        snapped += int(m.sum())
        H[m] = target[m]
    print('sharpened %d smeared step posts' % snapped)


def despike(H, road, ground):
    """Remove isolated single-post and 2-3 cell roadside survey mounds (earth piles)
    next to buildings/roads without flattening genuine retaining walls or hillside slopes."""
    removed = 0
    for _ in range(3):
        n0 = np.roll(H, 1, 0); n1 = np.roll(H, -1, 0)
        n2 = np.roll(H, 1, 1); n3 = np.roll(H, -1, 1)
        nbrs = np.stack([n0, n1, n2, n3], axis=0)
        max_nbr = np.max(nbrs, axis=0)
        med_nbr = np.median(nbrs, axis=0)
        spike = (~road) & ground & (H - max_nbr > 0.40)
        spike[0, :] = spike[-1, :] = spike[:, 0] = spike[:, -1] = False
        n_sp = int(spike.sum())
        if n_sp == 0:
            break
        H[spike] = med_nbr[spike]
        removed += n_sp
    # Also flatten small 2-3 cell mounds immediately bordering carriageways (within 3 posts of road)
    near_rd = road.copy()
    for _ in range(3):
        near_rd |= np.roll(near_rd, 1, 0) | np.roll(near_rd, -1, 0) | np.roll(near_rd, 1, 1) | np.roll(near_rd, -1, 1)
    ring = np.stack([
        np.roll(np.roll(H, dj, 0), di, 1)
        for dj in (-2, 0, 2) for di in (-2, 0, 2) if not (dj == 0 and di == 0)
    ], axis=0)
    ring_med = np.median(ring, axis=0)
    mound = near_rd & (~road) & ground & (H - ring_med > 0.50) & (np.max(ring, axis=0) - np.min(ring, axis=0) < 1.8)
    mound[:2, :] = mound[-2:, :] = mound[:, :2] = mound[:, -2:] = False
    n_md = int(mound.sum())
    H[mound] = ring_med[mound]
    print('despiked %d isolated spikes + %d roadside mound posts' % (removed, n_md))


def walls(H, core, road, built, t, write=True):
    """Level changes inside the road corridor become retaining walls.

    A 2 m height grid can only draw a level change as asphalt stretched down a
    steep cell (Hospital Road beside Bonham Road, the Connaught Road Central
    cut). Each such cell is split by marching squares: the upper part is a
    flat cap at the upper posts' heights, the lower part a floor at the lower
    posts' heights, joined by a vertical wall near the lower edge. build_city.gd
    drops the cell's stretched triangles and builds these instead.
    """
    nx, nz, step = t['nx'], t['nz'], t['step']; ox, oz = t['origin']
    corner = ((0, 0), (1, 0), (1, 1), (0, 1))
    cells = []; length = 0.0; styles = {'rubble': 0, 'concrete': 0}
    near = core.copy()
    for dj in (0, 1):
        for di in (0, 1):
            near |= np.roll(np.roll(core, -dj, 0), -di, 1)
    def split(j, i, min_range, min_gap):
        hs = [float(H[j + dj, i + di]) for di, dj in corner]
        if max(hs) - min(hs) < min_range or max(hs) - min(hs) > 25.0: return None  # >25 m: survey hole
        if built[j:j + 2, i:i + 2].any(): return None
        order = sorted(range(4), key=lambda k: hs[k])
        gaps = [hs[order[k + 1]] - hs[order[k]] for k in range(3)]
        g = int(np.argmax(gaps))
        if gaps[g] < min_gap: return None  # a steep but even slope, not a step
        up = [hs[k] > hs[order[g]] + 1e-6 for k in range(4)]
        if up[0] == up[2] and up[1] == up[3] and up[0] != up[1]: return None  # saddle: leave as ground
        P = [(ox + (i + di) * step, oz + (j + dj) * step) for di, dj in corner]
        upper = []; lower = []; seg = []
        for k in range(4):
            a, b = k, (k + 1) % 4
            (upper if up[a] else lower).append([P[a][0], hs[a], P[a][1]])
            if up[a] != up[b]:
                u, l = (a, b) if up[a] else (b, a)
                x = P[u][0] + (P[l][0] - P[u][0]) * WALL_AT; z = P[u][1] + (P[l][1] - P[u][1]) * WALL_AT
                cu = [x, hs[u], z]; cl = [x, hs[l], z]
                upper.append(cu); lower.append(cl); seg.append((cu, cl))
        if len(seg) != 2: return None
        lo_h = min(hs[k] for k in range(4) if not up[k])
        rnd = lambda v: [round(c, 3) for c in v]
        return {'i': int(i), 'j': int(j), 'style': 'concrete' if lo_h < 12.0 else 'rubble',
                'upper': [rnd(v) for v in upper], 'lower': [rnd(v) for v in lower],
                'wall': [rnd(seg[0][0]), rnd(seg[0][1]), rnd(seg[1][0]), rnd(seg[1][1])],
                'upper_road': bool(any(road[j + dj, i + di] for (di, dj), u in zip(corner, up) if u)),
                'upper_walk': bool(any(core[j + dj, i + di] for (di, dj), u in zip(corner, up) if u)),
                'lower_road': bool(any(road[j + dj, i + di] for (di, dj), u in zip(corner, up) if not u))}

    found = {}
    for j, i in zip(*np.where(near[:-1, :-1])):
        c = split(j, i, STEP_M, STEP_M * 0.9)
        if c: found[(j, i)] = c
    # Grow along each wall: a neighbouring cell with a smaller step still belongs
    # to it; otherwise the wall breaks into isolated teeth with ramps between.
    frontier = list(found)
    for _ in range(2):
        nxt = []
        for j, i in frontier:
            for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                q = (j + dj, i + di)
                if q in found or not (0 <= q[0] < nz - 1 and 0 <= q[1] < nx - 1) or not near[q]: continue
                c = split(q[0], q[1], 0.7, 0.5)
                if c: found[q] = c; nxt.append(q)
        frontier = nxt
    for c in found.values():
        cells.append(c); styles[c['style']] += 1
        w = c['wall']; length += math.hypot(w[0][0] - w[2][0], w[0][2] - w[2][2])
    if not write: return cells
    WALLS.write_text(json.dumps({'step_m': STEP_M, 'cells': cells}, separators=(',', ':')))
    print('retaining walls: %d cells, %.0f m (%d rubble, %d concrete)' % (len(cells), length, styles['rubble'], styles['concrete']))


if __name__ == '__main__':
    main()
