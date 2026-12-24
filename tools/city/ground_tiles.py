#!/usr/bin/env python3
"""Write the stage 1 tile plan, tools/source/city/ground_tiles.json (docs/CITY_GROUND_STAGE1.md).

A tile block_<i>_<j> covers x in [100i, 100i+100), z in [100j, 100j+100). It is listed when it
has a building block manifest in tools/source/city/blocks/, holds a point of a non-underpass
district.json road edge (sampled every metre), or holds at least MIN_LAND_M2 of land inside the map
region: hillsides, parks and the harbour front without a road are part of the ground too. The tiles in
SHORE are added by hand.

survey_covered: the tile square lies entirely inside the union of the LandsD sheets in
landsd_index.SHEETS (sheet rectangles from landsd_terrain.sheet_tile, edges projected to game
coordinates). It is a bounding-box test; it does not look inside the sheets.
csdi_polygons: level-0 CSDI features of the city geojson intersecting the tile rect.

Usage: .venv-city/bin/python tools/city/ground_tiles.py
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landsd_index import SHEETS  # noqa: E402
from landsd_terrain import sheet_tile  # noqa: E402
from survey_surface import survey_affine  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TILE = 100
MIN_LAND_M2 = 100
LAND_ABOVE_WATER_M = 1.0  # the survey sea surface sits a little above datum
# The park shore north of the map region, on sheet 11-SW-2D. The sports centre and the swimming pool stand at the region's
# edge, so the land behind them is in view from the water and the opening shot. To look at only: no heights to drive on.
SHORE = [(i, -6) for i in range(-14, -6)]
OUT = ROOT / "tools/source/city/ground_tiles.json"
CITY_GJ = ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson"


def road_tiles():
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    counts = {}
    for e in d["edges"]:
        if e.get("underpass"):
            continue
        a, b = np.array(e["a"])[[0, 2]], np.array(e["b"])[[0, 2]]
        n = max(1, int(np.linalg.norm(b - a)))
        p = a + (b - a) * (np.arange(n + 1)[:, None] / n)
        ij = np.floor(p / TILE).astype(int)
        for key, c in zip(*np.unique(ij, axis=0, return_counts=True)):
            k = (int(key[0]), int(key[1]))
            counts[k] = counts.get(k, 0) + int(c)
    return counts


def land_tiles():
    """Square metres of land inside the map region per tile, from the raw survey grid (2 m posts)."""
    from PIL import Image, ImageDraw
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    t = d["terrain"]; nx, nz, step = t["nx"], t["nz"], t["step"]; ox, oz = t["origin"]
    raw = np.fromfile(ROOT / "tools/source/city/terrain_raw.bin", "<f4").reshape(nz, nx)
    img = Image.new("1", (nx, nz))
    ImageDraw.Draw(img).polygon([((x - ox) / step, (z - oz) / step) for x, z in d["region"]], fill=1)
    jj, ii = np.where(np.array(img, bool) & (raw > t["water_level"] + LAND_ABOVE_WATER_M))
    ij = np.stack([np.floor((ox + ii * step) / TILE), np.floor((oz + jj * step) / TILE)], 1).astype(int)
    keys, counts = np.unique(ij, axis=0, return_counts=True)
    return {(int(k[0]), int(k[1])): int(c * step * step) for k, c in zip(keys, counts)}


def survey_union():
    A = survey_affine()
    polys = []
    for s in SHEETS:
        e0, n0, e1, n1 = sheet_tile(s)
        # densify edges so the projected shape follows the curved grid
        t = np.linspace(0, 1, 26)[:, None]
        corners = [(e0, n0), (e1, n0), (e1, n1), (e0, n1), (e0, n0)]
        pts = []
        for (ea, na), (eb, nb) in zip(corners[:-1], corners[1:]):
            pts.append(np.hstack([ea + (eb - ea) * t, na + (nb - na) * t])[:-1])
        en = np.concatenate(pts)
        xz = np.asarray(A(en[:, 0], en[:, 1]))
        polys.append(Polygon(xz).buffer(0))
    return unary_union(polys)


def main():
    blocks = {}
    for p in (ROOT / "tools/source/city/blocks").glob("block_*.json"):
        m = re.fullmatch(r"block_(-?\d+)_(-?\d+)", p.stem)
        if m:
            blocks[(int(m[1]), int(m[2]))] = p.stem
    roads = road_tiles()
    land = land_tiles()
    keys = sorted(set(blocks) | set(roads) | {k for k, m2 in land.items() if m2 >= MIN_LAND_M2} | set(SHORE))
    union = survey_union().buffer(0.01)

    d = json.loads((ROOT / "assets/map_data/district.json").read_text())["projection"]
    lon0, lat0 = d["origin"]
    mx, mz = d["x_m_per_deg"], d["z_m_per_deg"]
    csdi = []
    if CITY_GJ.exists():
        for f in json.loads(CITY_GJ.read_text()).get("features", []):
            if int((f.get("properties") or {}).get("LVL") or 0) != 0:
                continue
            g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(
                [(c[:, 0] - lon0) * mx, -(c[:, 1] - lat0) * mz]))
            csdi.append(g.buffer(0))
        tree = shapely.STRtree(csdi)
    tiles = []
    for (i, j) in keys:
        rect = [i * TILE, j * TILE, (i + 1) * TILE, (j + 1) * TILE]
        b = box(*rect)
        n_poly = len(tree.query(b, predicate="intersects")) if csdi else 0
        tiles.append({"name": f"block_{i}_{j}", "rect": rect, "has_block": (i, j) in blocks,
                      "road_points": roads.get((i, j), 0), "land_m2": land.get((i, j), 0), "survey_covered": bool(union.contains(b)),
                      "csdi_polygons": int(n_poly)})
    tiles.sort(key=lambda t: t["name"])
    OUT.write_text(json.dumps({"tile_size_m": TILE, "tiles": tiles}, indent=0, separators=(",", ":")) .replace("},{", "},\n{") + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(tiles)} tiles, {sum(t['has_block'] for t in tiles)} with blocks, "
          f"{sum(t['road_points'] > 0 for t in tiles)} with roads, {sum(t['survey_covered'] for t in tiles)} survey-covered")


if __name__ == "__main__":
    main()
