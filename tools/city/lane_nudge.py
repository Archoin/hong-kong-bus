#!/usr/bin/env python3
"""How far a driving lane must move sideways to be on the real road (assets/map_data/lane_nudge.bin).

The road network's lines come from OpenStreetMap and many of them run beside the surveyed carriageway, on a pavement
or through a house front. The network stays as it is (names, links, stops, lamps). D.lane_route(), which steers the
rival buses, the PV bus and the driving test, adds this correction to each of its points instead.

For every post of a 2 m grid within BAND_M of a street line: the vector to the nearest place where a bus fits on the
real carriageway (CLEAR_M from the kerb, or the middle of a narrower road), if that is within REACH_M and no more than
STEP_M higher or lower than the nearest street line. The open ramps of the Pedder Street
Underpass count as no road: a street lane may not lead over them. Zero elsewhere, and zero where the post already is such a place.
File: nz rows of nx pairs (east, south), int8, 1/16 m; the grid of district.json's "terrain". The pair (-128, -128)
marks a post off the road with none to move to.

Run after road_heights.py:  .venv-city/bin/python tools/city/lane_nudge.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
import shapely.ops
from scipy.ndimage import minimum_filter
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ground_facts import CLS, GroundFacts  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/map_data/lane_nudge.bin"
RES = 0.5
BAND_M = 8.0
REACH_M = 7.9           # int8 at 1/16 m holds 7.94
CLEAR_M = 1.8           # half a bus (1.15 m) and some air
NARROW_M = 1.2          # the middle of a road narrower than that on each side still counts from here
REGION_M = 4.5          # from the region outline: its wall, half a bus, and room to pass a corner of it
STEP_M = 1.5            # as LEVEL_STEP in district.gd
LOOSE_M = 3.0           # where no road is that level, the nearest still counts up to here (LEVEL_STEP_LOOSE)
LOST = -128             # off the road and no road to move to: D.lane_route() may leave such a point out


def open_ramps():
    u = json.loads((ROOT / "assets/map_data/underpass.json").read_text())
    line = shapely.LineString([(p[0], p[-1]) for p in u["centre"]])
    (a, b), (lo, hi) = u["covered"], u["cut"]
    return shapely.union_all([shapely.ops.substring(line, *part).buffer(u["half"] + u["wall"] + CLEAR_M, cap_style="flat")
                              for part in ((lo, a), (b, hi))])


def main() -> int:
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    t = d["terrain"]
    x0, z0, nx, nz, step = *t["origin"], t["nx"], t["nz"], t["step"]
    H = np.fromfile(ROOT / "assets/map_data/terrain_heights.bin", np.float32).reshape(nz, nx)
    pts, high = [], []
    for e in d["edges"]:
        if e.get("underpass"):
            continue
        a, b = np.array(e["a"])[[0, 2]], np.array(e["b"])[[0, 2]]
        s = np.linspace(0, 1, max(2, int(np.hypot(*(b - a))) + 1))
        pts.append(a + (b - a) * s[:, None])
        high.append(e["a"][1] + (e["b"][1] - e["a"][1]) * s)
    lines = cKDTree(np.vstack(pts))
    high = np.concatenate(high)

    k = int(step / RES)
    X, Z = np.meshgrid(x0 + np.arange(nx * k) * RES, z0 + np.arange(nz * k) * RES)
    kd = np.full(X.shape, 99.0, np.float32)
    g = GroundFacts()
    for r in range(0, nz * k, 256):
        row = slice(r, r + 256)
        shape = X[row].shape
        cls = np.asarray(g.cls(X[row].ravel(), Z[row].ravel())).reshape(shape)
        v = np.asarray(g.kerb_dist(X[row].ravel(), Z[row].ravel()), np.float32).reshape(shape)
        kd[row] = np.where((cls == CLS["carriageway"]) & np.isfinite(v), v, 99)
    middle = (kd <= -NARROW_M) & (kd <= minimum_filter(kd, 5) + 0.05)
    ok = (kd <= -CLEAR_M) | middle
    good = np.column_stack([X[ok], Z[ok]])
    good = good[~shapely.contains_xy(open_ramps(), good)]
    # Nor into the walls that close the playable region (build_city.gd: 2 m thick, on its outline).
    inside = shapely.Polygon(d["region"]).buffer(-REGION_M)
    good = good[shapely.contains_xy(inside, good)]
    del X, Z

    gx, gz = np.meshgrid(x0 + np.arange(nx) * step, z0 + np.arange(nz) * step)
    P = np.column_stack([gx.ravel(), gz.ravel()])
    d_line, line_at = lines.query(P, distance_upper_bound=BAND_M)
    near = np.flatnonzero(d_line < BAND_M)
    level_of = high[line_at[near]]  # the road a post belongs to: the height of the nearest street line
    tree = cKDTree(good)
    road_h = np.asarray(g.height(good[:, 0], good[:, 1]))
    dist, at = tree.query(P[near], distance_upper_bound=REACH_M)
    found = np.isfinite(dist)
    ok_level = found.copy()
    ok_level[found] = np.abs(road_h[at[found]] - level_of[found]) <= STEP_M
    # The nearest road is on another level (a terrace, a slip road): look further for one on this level.
    other = np.flatnonzero(found & ~ok_level)
    for k0 in range(0, len(other), 2000):
        rows = other[k0:k0 + 2000]
        for row, cand in zip(rows, tree.query_ball_point(P[near[rows]], REACH_M)):
            cand = np.asarray(cand)
            cand = cand[np.abs(road_h[cand] - level_of[row]) <= STEP_M]
            if len(cand):
                at[row] = cand[np.argmin(((good[cand] - P[near[row]]) ** 2).sum(1))]
                ok_level[row] = True
            elif abs(road_h[at[row]] - level_of[row]) <= LOOSE_M:
                ok_level[row] = True
    out = np.zeros((nx * nz, 2), np.int8)
    out[near[ok_level]] = np.rint((good[at[ok_level]] - P[near[ok_level]]) * 16)
    on = np.asarray(g.cls(P[near, 0], P[near, 1])) == CLS["carriageway"]
    out[near[~ok_level & ~on]] = LOST
    OUT.write_bytes(out.tobytes())
    far = np.hypot(*out[near[ok_level]].T.astype(float)) / 16
    print(f"{len(near)} posts near a street line reach a road; {np.mean(far > 0.5):.0%} of them move, half of those by "
          f"{np.median(far[far > 0.5]):.1f} m or more; {np.sum(found & ~ok_level)} left alone for a height step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
