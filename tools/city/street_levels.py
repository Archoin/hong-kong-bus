#!/usr/bin/env python3
"""How far the street surface moves from the survey so that it lies as flat as a real street.

The survey's height points ripple by 5 to 30 cm over a few metres, and road and pavement were smoothed one by one, so
streets looked lumpy and kerbs changed height. This step finds, for road and pavement together, the flattest surface (least
bending) that stays within CAP of the survey. Slopes stay, because a tilted plane does not bend. It never bends across a wall
or step, and stairs, stepped lanes, site features and steep ground keep the survey; beside a street they follow its shift,
which fades out over a few metres, so nothing opens up along the edge.

Neighbouring survey sheets disagree by up to about 1 m in a few streets, which puts a ramp there that does not exist. Such a
jump lies exactly on the sheets' edge with street on both sides (sheet_jumps); it is spread over SHEET_REACH either side.

Writes tools/cache/street_levels.npz: shift (int16, millimetres, 1 m grid of the whole map), x0, z0.
survey_surface.SurveyRaster adds it to every height it reads. Run before build_ground.py.

usage: street_levels.py [--jobs 8] [--tiles block_i_j ...]   (--tiles: only these, the rest of the file is kept)"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ground_facts import tile_rect  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tools/cache/street_levels.npz"
MARGIN = 50.0        # m solved round a tile and thrown away, so neighbours agree
SPAN = 12.0          # m: ripples shorter than about 2 pi SPAN go, longer changes of slope stay
CAP = {"street": 0.20, "ground": 0.30}      # m, the most a surface may leave the survey
STEP = 0.25          # m, a bend this sharp between neighbouring metres is a wall or a step: not bent across
SHEET_JUMP = (0.25, 1.3)    # m, a jump on a sheet edge inside a street that is taken for a mismatch
SHEET_REACH, SHEET_CAP, SHEET_STEP = 25.0, 0.65, 0.6      # there: reach (m), CAP and STEP
GENTLE = 0.25        # slope up to which open ground is levelled
RHO, ROUNDS = 30.0, 500     # of the solver; more rounds change the shift by under 1 cm
FADE = 4.0           # m over which the shift dies out on ground that is not levelled


def sheet_edges():
    """The survey sheets' edges as pairs of game (x, z) points."""
    from landsd_index import SHEETS
    from landsd_terrain import sheet_tile
    from survey_surface import _sheet_polygon, survey_affine
    A = survey_affine()
    return [(q[i], q[(i + 1) % 4]) for q in (_sheet_polygon(k, A) for k in SHEETS) for i in range(4)]


def sheet_jumps(s, street, x0, z0):
    """Nodes of the 1 m grid within SHEET_REACH of a height jump between two survey sheets that crosses a street."""
    spots = np.ones(s.shape, bool)
    for a, b in sheet_edges():
        n = max(int(np.hypot(*(b - a))), 1)
        u = (b - a) / np.hypot(*(b - a))
        q = a + np.arange(n)[:, None] * u
        ij = [np.rint(q + o * np.array([-u[1], u[0]]) - [x0, z0]).astype(int) for o in (-8, -4, 0, 4, 8)]
        ok = np.all([(k >= 0).all(1) & (k[:, 0] < s.shape[1]) & (k[:, 1] < s.shape[0]) for k in ij], 0)
        ij = [k[ok] for k in ij]
        if not ok.any():
            continue
        ok = np.all([street[k[:, 1], k[:, 0]] for k in ij], 0)
        h = [s[k[:, 1], k[:, 0]] for k in ij]
        jump = np.abs((h[3] - h[1]) - ((h[4] - h[3]) + (h[1] - h[0])))     # what the slope on either side does not explain
        hit = ij[2][ok & (jump > SHEET_JUMP[0]) & (jump < SHEET_JUMP[1])]
        spots[hit[:, 1], hit[:, 0]] = False
    if spots.all():
        return np.zeros(s.shape, bool)
    return ndimage.distance_transform_edt(spots) < SHEET_REACH


def solve(s, street, ground, jump):
    """s: heights on a 1 m grid; jump: sheet_jumps(). Returns the shift at every node."""
    n = s.size
    idx = np.arange(n).reshape(s.shape)
    lev = street | ground
    step = np.where(jump, SHEET_STEP, STEP).ravel()
    rows, cols, vals, wts = [], [], [], []
    k = 0

    def stencil(nodes, coef, scale):
        nonlocal k
        ok = np.all([lev.ravel()[q] for q in nodes], 0)
        bend = np.abs(sum(c * s.ravel()[q] for q, c in zip(nodes, coef)))
        ok &= bend < step[nodes[0]]
        m = int(ok.sum())
        for q, c in zip(nodes, coef):
            rows.append(np.arange(k, k + m)); cols.append(q[ok]); vals.append(np.full(m, float(c)))
        wts.append(np.full(m, scale))
        k += m
    f = lambda a: a.ravel()
    stencil([f(idx[:, :-2]), f(idx[:, 1:-1]), f(idx[:, 2:])], [1, -2, 1], 1.0)
    stencil([f(idx[:-2]), f(idx[1:-1]), f(idx[2:])], [1, -2, 1], 1.0)
    stencil([f(idx[:-1, :-1]), f(idx[:-1, 1:]), f(idx[1:, :-1]), f(idx[1:, 1:])], [1, -1, -1, 1], 2.0)
    B = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (k, n)).tocsr()
    K = SPAN ** 4 * (B.T @ diags(np.concatenate(wts)) @ B)
    # ground that is not levelled: the shift is a stretched skin that wants to be zero
    rows, cols, vals, k = [], [], [], 0
    for a, b in ((f(idx[:, :-1]), f(idx[:, 1:])), (f(idx[:-1]), f(idx[1:]))):
        ok = ~(lev.ravel()[a] & lev.ravel()[b])
        m = int(ok.sum())
        rows += [np.arange(k, k + m)] * 2; cols += [a[ok], b[ok]]; vals += [np.ones(m), -np.ones(m)]
        k += m
    G = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (k, n)).tocsr()
    A0 = K + 0.05 * FADE ** 2 * (G.T @ G)
    sv, free = s.ravel(), ~lev.ravel()
    rhs0 = -(K @ sv)                                   # unknown is the shift d; bending is that of s + d
    cap = np.where(jump, SHEET_CAP, np.where(street, CAP["street"], CAP["ground"])).ravel()
    w = np.where(free, 0.05, np.where(jump.ravel(), 0.05, 1.0))
    # the cap is a hard limit: alternating projections (ADMM), one factorisation for all rounds
    lu = splu((A0 + diags(w + RHO)).tocsc(), permc_spec="MMD_AT_PLUS_A", options={"SymmetricMode": True}, diag_pivot_thresh=0.0)
    z = y = np.zeros(n)
    for _ in range(ROUNDS):
        d = lu.solve(rhs0 + RHO * z - y)
        z0, z = z, np.clip(d + y / RHO, -cap, cap)
        y = y + RHO * (d - z)
        if np.abs(d - z).max() < 0.003 and np.abs(z - z0).max() < 0.002:
            break
    d = z
    return np.clip(d, -cap, cap).reshape(s.shape)


def level_tile(name):
    import build_csdi_roads as B
    from survey_surface import SurveyRaster
    x0, z0, x1, z1 = tile_rect(name)
    x0, z0, x1, z1 = x0 - MARGIN, z0 - MARGIN, x1 + MARGIN, z1 + MARGIN
    try:
        R = SurveyRaster((x0, z0, x1, z1), res=0.25, level=False)
    except SystemExit:
        return name, None
    X, Z = R.node_xz()
    area = shapely.box(x0, z0, x1, z1)
    _, sites, feats = B.tile_inputs(name, MARGIN)
    mask = {r: np.zeros(X.shape, bool) for r in (1, 2, 6, 7)}
    for fe in feats:
        sl = B._slice(R, fe["poly"].bounds)
        mask[fe["role"]][sl] |= shapely.contains_xy(fe["poly"], X[sl], Z[sl])
    s = np.where(mask[1], R.masked_smooth(mask[1], 1.5), R.h) if mask[1].any() else R.h
    for r in (2, 7):
        if mask[r].any():
            s = np.where(mask[r], R.masked_smooth(mask[r], 0.75), s)
    keep = mask[6].copy()
    for g in [q["poly"] for q in B.stair_regions(area)] + [b for _, b in sites]:
        sl = B._slice(R, g.bounds)
        keep[sl] |= shapely.contains_xy(g.buffer(0.5), X[sl], Z[sl])
    street = (mask[1] | mask[2] | mask[7]) & ~keep
    lo = ndimage.gaussian_filter(R.h, 4)
    gz, gx = np.gradient(lo, 0.25)
    ground = ~street & ~keep & (np.hypot(gx, gz) < GENTLE) & (np.abs(R.h - lo) < 0.15) & ~R.holes
    s, street, ground = s[::4, ::4], street[::4, ::4], ground[::4, ::4]
    d = solve(s, street, ground, sheet_jumps(s, street, x0, z0))
    m = int(MARGIN)
    return name, d[m:m + 101, m:m + 101].astype(np.float32)


def main():
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--tiles", nargs="+")
    a = ap.parse_args()
    T = json.loads((ROOT / "tools/source/city/ground_tiles.json").read_text())["tiles"]
    names = [t["name"] if isinstance(t, dict) else t for t in T]
    r = np.array([tile_rect(n) for n in names])
    x0, z0 = r[:, 0].min(), r[:, 1].min()
    shape = (int(r[:, 3].max() - z0) + 1, int(r[:, 2].max() - x0) + 1)
    if a.tiles and OUT.exists():
        with np.load(OUT) as f:
            total = f["shift"].astype(np.float32) / 1000
            old = (float(f["x0"]), float(f["z0"]))
        if old != (x0, z0) or total.shape != shape:
            sys.exit("the map's extent changed: run without --tiles")
    else:
        total = np.zeros(shape, np.float32)
    # a node on a tile edge belongs to up to four tiles, which agree to a few millimetres: their mean
    acc, cnt = np.zeros(shape), np.zeros(shape)
    with ProcessPoolExecutor(a.jobs) as ex:
        for n, d in ex.map(level_tile, a.tiles or names, chunksize=2 if not a.tiles else 1):
            if d is None:
                continue
            tx, tz, _, _ = tile_rect(n)
            i, j = int(tx - x0), int(tz - z0)
            acc[j:j + 101, i:i + 101] += d
            cnt[j:j + 101, i:i + 101] += 1
    total = np.where(cnt > 0, acc / np.maximum(cnt, 1), total)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, shift=np.round(total * 1000).astype(np.int16), x0=x0, z0=z0)
    print(f"{len(a.tiles or names)} tiles, shift p50 {np.percentile(np.abs(total[cnt > 0]), 50):.3f} m, p95 {np.percentile(np.abs(total[cnt > 0]), 95):.3f} m")


if __name__ == "__main__":
    main()
