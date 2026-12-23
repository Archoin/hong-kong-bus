#!/usr/bin/env python3
"""How far a driving lane must move sideways to be on the real road (assets/map_data/lane_nudge.bin).

The road network's lines come from OpenStreetMap and many of them run beside the surveyed carriageway, on a pavement
or through a house front. The network stays as it is (names, links, stops, lamps). D.lane_route(), which steers the
rival buses, the PV bus and the driving test, adds this correction to each of its points instead.

For every post of a 2 m grid within BAND_M of a street line: the vector to the nearest place where a bus fits on the
real carriageway (CLEAR_M from the kerb, or the middle of a narrower road), if that is within REACH_M and no more than
STEP_M higher or lower. The open ramps of the Pedder Street
Underpass count as no road: a street lane may not lead over them. Zero elsewhere, and zero where the post already is such a place.
File: nz rows of nx pairs (east, south), int8, 1/16 m; the grid of district.json's "terrain".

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
STEP_M = 2.0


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
    pts = []
    for e in d["edges"]:
        if e.get("underpass"):
            continue
        a, b = np.array(e["a"])[[0, 2]], np.array(e["b"])[[0, 2]]
        pts.append(a + (b - a) * np.linspace(0, 1, max(2, int(np.hypot(*(b - a))) + 1))[:, None])
    lines = cKDTree(np.vstack(pts))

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
    del X, Z

    gx, gz = np.meshgrid(x0 + np.arange(nx) * step, z0 + np.arange(nz) * step)
    P = np.column_stack([gx.ravel(), gz.ravel()])
    near = np.flatnonzero(lines.query(P, distance_upper_bound=BAND_M)[0] < BAND_M)
    dist, at = cKDTree(good).query(P[near], distance_upper_bound=REACH_M)
    hit = np.isfinite(dist)
    near, to = near[hit], good[at[hit]]
    ij = np.rint((to - [x0, z0]) / step).astype(int).clip(0, [nx - 1, nz - 1])
    level = np.abs(H[ij[:, 1], ij[:, 0]] - H.ravel()[near]) <= STEP_M
    out = np.zeros((nx * nz, 2), np.int8)
    out[near[level]] = np.rint((to - P[near])[level] * 16)
    OUT.write_bytes(out.tobytes())
    far = np.hypot(*out[near].T.astype(float)) / 16
    print(f"{len(near)} posts near a street line reach a road; {np.mean(far > 0.5):.0%} of them move, half of those by "
          f"{np.median(far[far > 0.5]):.1f} m or more; {np.sum(~level)} left alone for a height step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
