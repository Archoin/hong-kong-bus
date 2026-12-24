#!/usr/bin/env python3
"""Driving heights from the surveyed ground tiles (docs/CITY_GROUND_STAGE1.md, task T7).

The ground the player sees and drives on is assets/city/ground/ (tools/city/build_ground.py). This tool
copies its heights to everything else that needs one, so the drawn road, the collision and the game agree:

  tools/cache/ground_heights.bin        0.5 m grid of the whole map, street level (gitignored, float32);
                                        tools/build_city.gd makes the collision and lays the tram rails from it
  assets/map_data/terrain_heights.bin   2 m grid behind D.road_height()
  assets/map_data/district.json         heights of road nodes, edges, stops and the spawn point
  assets/map_data/underpass.json        the Pedder Street Underpass floor, fitted to the street at both ends
  scripts/district.gd                   heights in the stop and spawn constants

A 2 m grid can't hold a kerb. A post beside a road (within ROAD_REACH_M) therefore takes the height of the
nearest carriageway, and D.road_height() reads the true road surface right up to the kerb; the pavement
within that strip reads up to one kerb (15 cm) low. Posts further away keep the ground's own height.
The route lines come from OpenStreetMap and about a fifth of their length runs beside the surveyed road, on
an island, a pavement or across a wall. Along a line, posts up to LINE_REACH_M from the road take its height
too, and posts off the road are then relaxed toward their neighbours, so nothing driven along a line jolts.
Edges whose line stays ON_ROAD_M inside the real carriageway get "on_road": true (tests/test_gameplay_systems.gd).
The open underpass ramps are filled to street level here: the structure in build_city.gd is cut from that.
Outside the tiles the raw survey grid (tools/source/city/terrain_raw.bin) is used.

Run after build_ground.py and underpass.py:  .venv-city/bin/python tools/city/road_heights.py
It replaced grade_roads.py, which bent a 2 m survey average to the road lines (2026-12-23).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

sys.path.insert(0, str(Path(__file__).resolve().parent))
import underpass  # noqa: E402
from ground_facts import CACHE, CLS, GroundFacts  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "tools/source/city/terrain_raw.bin"
OUT = ROOT / "assets/map_data/terrain_heights.bin"
FINE = ROOT / "tools/cache/ground_heights.bin"
DISTRICT = ROOT / "assets/map_data/district.json"
SCRIPT = ROOT / "scripts/district.gd"
RES = 0.5
ROAD_REACH_M = 3.0      # just over the diagonal of a 2 m cell
LINE_REACH_M = 12.0     # how far from the real road a route line may still take its height
LINE_BAND_M = 6.0       # posts this close to a route line belong to it
ON_ROAD_M = 1.5
RAMP_PAD_M = 2.5        # the surveyed trench walls lean this far outside the structure's own
PORTAL_PAD_M = 4.0      # and the trench runs this far under the headwall (UP_TRIM, UP_TRIM_PORTAL in build_city.gd)


def fine_ground(t):
    """(height, class) on the 0.5 m grid over the map, NaN / 255 where no tile has a surface."""
    k = int(round(t["step"] / RES))
    nx, nz = (t["nx"] - 1) * k + 1, (t["nz"] - 1) * k + 1
    ox, oz = t["origin"]
    H = np.full((nz, nx), np.nan, np.float32)
    C = np.full((nz, nx), CLS["none"], np.uint8)
    for f in sorted(CACHE.glob("block_*.npz")):
        with np.load(f) as z:
            i0, j0 = int(round((float(z["x0"]) - ox) / RES)), int(round((float(z["z0"]) - oz) / RES))
            h, c = z["height"], z["cls"]
        a0, a1 = max(0, -i0), min(h.shape[1], nx - i0)
        b0, b1 = max(0, -j0), min(h.shape[0], nz - j0)
        if a0 >= a1 or b0 >= b1:
            continue
        dst = (slice(j0 + b0, j0 + b1), slice(i0 + a0, i0 + a1))
        src = (slice(b0, b1), slice(a0, a1))
        ok = np.isfinite(h[src])
        H[dst] = np.where(ok, h[src], H[dst])
        C[dst] = np.where(ok, c[src], C[dst])
    return H, C


def fill_ramps(H, C, t):
    """Street level over the open underpass ramps: a smooth sheet hung from the street round them."""
    p, c, s, left = underpass.load_plan()
    ox, oz = t["origin"]
    half = p["half"] + p["wall"] + RAMP_PAD_M
    for s0, s1 in ((p["cut"][0], p["covered"][0]), (p["covered"][1], p["cut"][1])):
        near = (s >= s0 - 8) & (s <= s1 + 8)
        lo, hi = c[near].min(0) - half - 4, c[near].max(0) + half + 4
        i0, j0 = int((lo[0] - ox) / RES), int((lo[1] - oz) / RES)
        i1, j1 = int((hi[0] - ox) / RES) + 1, int((hi[1] - oz) / RES) + 1
        I, J = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
        st, off = underpass.to_section(np.stack([ox + I.ravel() * RES, oz + J.ravel() * RES], 1), c, s, left)
        a, b = (s0, s1 + PORTAL_PAD_M) if s0 == p["cut"][0] else (s0 - PORTAL_PAD_M, s1)
        hole = ((abs(off) <= half) & (st >= a) & (st <= b)).reshape(I.shape)
        sub = H[j0:j1 + 1, i0:i1 + 1].astype(np.float64)
        idx = np.full(hole.shape, -1)
        idx[hole] = np.arange(hole.sum())
        n = int(hole.sum())
        jj, ii = np.where(hole)
        rows, cols, vals, rhs = [], [], [], np.zeros(n)
        for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            m = idx[jj + dj, ii + di]
            inside = m >= 0
            here = idx[jj, ii]
            rows += [here, here[inside]]
            cols += [here, m[inside]]
            vals += [np.ones(n), -np.ones(int(inside.sum()))]
            rhs[here[~inside]] += sub[jj + dj, ii + di][~inside]
        A = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsc()
        sub[hole] = spsolve(A, rhs)
        assert np.isfinite(sub[hole]).all(), "no ground beside the underpass ramp"
        H[j0:j1 + 1, i0:i1 + 1] = sub.astype(np.float32)
        C[j0:j1 + 1, i0:i1 + 1][hole] = CLS["carriageway"]


def route_lines(d, t):
    from PIL import Image, ImageDraw
    img = Image.new("1", (t["nx"], t["nz"]))
    draw = ImageDraw.Draw(img)
    for e in d["edges"]:
        if not e.get("underpass"):
            draw.line([((q[0] - t["origin"][0]) / t["step"], (q[2] - t["origin"][1]) / t["step"]) for q in (e["a"], e["b"])], fill=1)
    return np.array(img, bool)


def main() -> int:
    d = json.loads(DISTRICT.read_text())
    t = d["terrain"]
    nx, nz, step = t["nx"], t["nz"], t["step"]
    ox, oz = t["origin"]
    k = int(round(step / RES))
    raw = np.fromfile(RAW, "<f4").reshape(nz, nx)
    before = np.fromfile(OUT, "<f4").reshape(nz, nx)
    H, C = fine_ground(t)
    empty = ~np.isfinite(H)
    jj, ii = np.where(empty)
    H[empty] = map_coordinates(raw, [jj / k, ii / k], order=1, mode="nearest")
    fill_ramps(H, C, t)
    FINE.parent.mkdir(parents=True, exist_ok=True)
    FINE.write_bytes(H.astype("<f4").tobytes())

    road = C == CLS["carriageway"]
    dist, (nj, ni) = distance_transform_edt(~road, return_indices=True)
    pj, pi = np.arange(nz) * k, np.arange(nx) * k
    off = dist[np.ix_(pj, pi)] * RES
    line = distance_transform_edt(~route_lines(d, t)) * step
    near = (off <= ROAD_REACH_M) | ((off <= LINE_REACH_M) & (line <= LINE_BAND_M))
    grid = np.where(near, H[nj[np.ix_(pj, pi)], ni[np.ix_(pj, pi)]], H[np.ix_(pj, pi)]).astype(np.float64)
    loose = (off > 0) & (line <= LINE_BAND_M - 1)
    for _ in range(20):
        mean = (np.roll(grid, 1, 0) + np.roll(grid, -1, 0) + np.roll(grid, 1, 1) + np.roll(grid, -1, 1)) / 4
        grid[loose] = mean[loose]
    OUT.write_bytes(grid.astype("<f4").tobytes())

    def at(x, z):
        u = min(max((x - ox) / step, 0), nx - 1.00001)
        v = min(max((z - oz) / step, 0), nz - 1.00001)
        i, j = int(u), int(v)
        fu, fv = u - i, v - j
        return round(float((grid[j, i] * (1 - fu) + grid[j, i + 1] * fu) * (1 - fv)
                           + (grid[j + 1, i] * (1 - fu) + grid[j + 1, i + 1] * fu) * fv), 3)

    nodes = d["nodes"]
    for n in nodes:
        n[1] = at(n[0], n[2])
    underpass.finish(grid, d, t)
    inside = distance_transform_edt(road) * RES
    on_road = total = 0.0
    for e in d["edges"]:
        e["a"][1], e["b"][1] = nodes[e["i"]][1], nodes[e["j"]][1]
        a, b = np.array(e["a"])[[0, 2]], np.array(e["b"])[[0, 2]]
        length = float(np.hypot(*(b - a)))
        q = a + (b - a) * np.linspace(0, 1, max(2, int(length) + 1))[:, None]
        u = np.clip(np.rint((q[:, 0] - ox) / RES).astype(int), 0, H.shape[1] - 1)
        v = np.clip(np.rint((q[:, 1] - oz) / RES).astype(int), 0, H.shape[0] - 1)
        e.pop("on_road", None)
        if e.get("underpass"):
            continue
        total += length
        if (inside[v, u] >= ON_ROAD_M).all():
            e["on_road"] = True
            on_road += length
    facts = GroundFacts()
    for stop in d["stops"] + d["roam_stops"]:
        for key in ("position", "curb"):
            stop[key][1] = at(stop[key][0], stop[key][2])
        # the kerb is a pavement: its own surface, not the 2 m grid, which reads the road there or runs across a wall
        y = float(facts.height([stop["curb"][0]], [stop["curb"][2]])[0])
        if np.isfinite(y):
            stop["curb"][1] = round(y, 3)
    d["spawn"][1] = at(d["spawn"][0], d["spawn"][2])
    # tram_route keeps its old heights: the ground tiles are keyed to it, and D.tram_routes() reads the grid.
    DISTRICT.write_text(json.dumps(d, separators=(",", ":")))

    text = SCRIPT.read_text()
    for constant, key in (("RACE_STOP_POS", "position"), ("RACE_STOP_CURBS", "curb")):
        value = "[" + ",".join("Vector3(" + ",".join(map(str, stop[key])) + ")" for stop in d["stops"]) + "]"
        text, n = re.subn(rf"^const {constant} = .*$", f"const {constant} = {value}", text, flags=re.M)
        assert n == 1, constant
    text, n = re.subn(r"^const SPAWN_POSITION = .*$", "const SPAWN_POSITION = Vector3(%s)" % ",".join(map(str, d["spawn"])), text, flags=re.M)
    assert n == 1
    SCRIPT.write_text(text)

    # How true the grid is where it matters: carriageway nodes against bilinear road_height().
    jj, ii = np.where(road)
    pick = np.random.default_rng(1).choice(len(jj), min(400000, len(jj)), replace=False)
    err = np.abs(map_coordinates(grid, [jj[pick] / k, ii[pick] / k], order=1) - H[jj[pick], ii[pick]])
    moved = np.abs(grid - before)[near]
    print("tiles cover %.2f km2; road posts moved: median %.2f p95 %.2f max %.2f m" % (
        (~empty).sum() * RES * RES / 1e6, np.median(moved), np.percentile(moved, 95), moved.max()))
    print("road_height() against the drawn carriageway: median %.3f p95 %.3f p99 %.3f m, %.2f%% over 0.30 m" % (
        np.median(err), np.percentile(err, 95), np.percentile(err, 99), 100 * (err > 0.3).mean()))
    print("route lines: %.1f of %.1f km lie on the surveyed carriageway" % (on_road / 1e3, total / 1e3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
