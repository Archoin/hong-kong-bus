#!/usr/bin/env python3
"""What each road and pavement is made of, and which way its paving runs, for assets/shaders/pbr_surface.gdshader.

Source: Highways Department pavement polygons (tools/source/city/csdi/hyd_pavement_polygons_city.geojson, level 0).
The meaning of the codes is from the department's GIS Specifications for Engineering Surveys, version 3.0, section 3.6.5.
See docs/GROUND_MATERIALS.md for sizes, colours and what is uncertain.

  assets/city/ground/surface_code.png    0.5 m a pixel, one byte: road code + 16 x pavement code
      road      1 asphalt   2 concrete
      pavement  1 cast concrete   2 clay brick   3 concrete blocks   4 granite slabs   5 artificial granite   6 asphalt
  assets/city/ground/paving_angle.png    1 m a pixel, one byte: direction of the street, 0 to 180 degrees = 0 to 255
  assets/city/ground/ground_mix.png      1 m a pixel, soft edged: red = planted slope (see planted()), green = concrete road
All start at the corner of district.json's terrain grid; x runs east, rows run south. Each kind is filled outward from
its polygons, so every bit of road or pavement finds the code of the nearest one (0 where none is within FILL_M).

Run after road_heights.py (it needs tools/cache/ground_heights.bin).
usage: .venv-city/bin/python tools/city/surface_map.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_closing, binary_opening, distance_transform_edt, gaussian_filter
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/city/ground"
RES, ANGLE_RES, FILL_M = 0.5, 1.0, 15.0
LON0, LAT0, KX, KZ = 114.1515, 22.2858, 103004.81, 111320.0
ROAD = {1: 1, 2: 2, 7: 1, 8: 2}                      # SUR_TYPE_1: flexible, rigid, the same with colour dressing
PAVER = {"C": 2, "R": 3, "S": 3, "H": 3, "E": 3, "G": 4, "A": 5, "M": 4, "N": 4}
SAME_STREET = math.radians(4)                        # stretches of a street within this share one paving direction


def pavement(p):
    if p["SUR_TYPE_1"] == 3:
        return PAVER.get(p["PAVER_TYPE"], 3)
    return 6 if p["SUR_TYPE_1"] in (1, 7) else 1


def filled(code):
    dist, at = distance_transform_edt(code == 0, sampling=RES, return_indices=True)
    out = code[at[0], at[1]]
    out[dist > FILL_M] = 0
    return out


def codes(t, w, h):
    roads, paths = (Image.new("L", (w, h)) for _ in range(2))
    draw = {1: ImageDraw.Draw(roads), 0: ImageDraw.Draw(paths)}
    area = defaultdict(float)
    for f in json.loads((ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson").read_text())["features"]:
        p, g = f["properties"], f["geometry"]
        if p["LVL"] != 0:
            continue
        road = p["FEAT_TYPE"] in (1, 8)
        value = ROAD.get(p["SUR_TYPE_1"], 1) if road else pavement(p)
        area[("road" if road else "pavement", value)] += p["Shape__Area"]
        for rings in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
            xy = [((lon - LON0) * KX, -(lat - LAT0) * KZ) for lon, lat, *_ in rings[0]]
            draw[int(road)].polygon([((x - t["origin"][0]) / RES, (z - t["origin"][1]) / RES) for x, z in xy], fill=value)
    # Holes are not cut: what lies in them belongs to the other kind, which has its own picture.
    return np.asarray(roads), np.asarray(paths), area


def directions(d):
    """[(points, angle)] of the street lines, one shared angle per nearly straight stretch."""
    e = [x for x in d["edges"] if not x.get("underpass")]
    a, b = (np.array([x[k] for x in e])[:, [0, 2]] for k in "ab")
    v = b - a
    ang = np.arctan2(v[:, 1], v[:, 0]) % math.pi
    length = np.hypot(*v.T)
    at = defaultdict(list)
    for n, x in enumerate(e):
        at[x["i"]].append(n)
        at[x["j"]].append(n)
    off = lambda p, q: abs((p - q + math.pi / 2) % math.pi - math.pi / 2)
    group = np.full(len(e), -1)
    out = np.zeros(len(e))
    for n in np.argsort(-length):
        if group[n] >= 0:
            continue
        todo, members = [n], []
        group[n] = n
        while todo:
            m = todo.pop()
            members.append(m)
            for q in at[e[m]["i"]] + at[e[m]["j"]]:
                if group[q] < 0 and e[q]["name"] == e[n]["name"] and off(ang[q], ang[n]) < SAME_STREET:
                    group[q] = n
                    todo.append(q)
        z = np.sum(length[members] * np.exp(2j * ang[members]))
        out[members] = (np.angle(z) / 2) % math.pi
    pts = [a[n] + v[n] * np.linspace(0, 1, max(2, int(length[n]) + 1))[:, None] for n in range(len(e))]
    return np.vstack(pts), np.repeat(out, [len(p) for p in pts]), len(set(group))


def planted(t, w, h):
    """Slopes of 8 to 50 degrees, at least 3 m wide, count as planted. A rule, not a survey: steeper faces are walls or
    rock, flatter land is built. Narrow strips (the top edge of every wall) are dropped, small gaps closed."""
    nx, nz = w * 2 + 1, h * 2 + 1  # corner to corner, both ends included
    H = np.fromfile(ROOT / "tools/cache/ground_heights.bin", np.float32).reshape(nz, nx)
    H = np.where(np.isfinite(H), H, 0)
    gz, gx = np.gradient(gaussian_filter(H, 1.5), RES)
    deg = np.degrees(np.arctan(np.hypot(gx, gz)))
    disc = np.hypot(*np.mgrid[-3:4, -3:4]) <= 3.2
    ok = binary_opening(binary_closing((deg > 8) & (deg < 50), disc), disc)
    soft = gaussian_filter(ok.astype(np.float32), 1.0)
    return np.rint(soft[: h * 2, : w * 2].reshape(h, 2, w, 2).mean((1, 3)) * 255).astype(np.uint8)


def main() -> int:
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    t = d["terrain"]
    size = [(t["nx"] - 1) * t["step"], (t["nz"] - 1) * t["step"]]
    roads, paths, area = codes(t, int(size[0] / RES), int(size[1] / RES))
    roads, paths = filled(roads), filled(paths)
    Image.fromarray(roads + 16 * paths).save(OUT / "surface_code.png", optimize=True)
    pts, ang, n = directions(d)
    w, h = int(size[0] / ANGLE_RES), int(size[1] / ANGLE_RES)
    X, Z = np.meshgrid(t["origin"][0] + (np.arange(w) + .5) * ANGLE_RES, t["origin"][1] + (np.arange(h) + .5) * ANGLE_RES)
    dist, near = cKDTree(pts).query(np.column_stack([X.ravel(), Z.ravel()]), distance_upper_bound=60, workers=4)
    val = np.append(ang, 0)[near] / math.pi * 255
    Image.fromarray(np.rint(val).astype(np.uint8).reshape(h, w)).save(OUT / "paving_angle.png", optimize=True)
    green = planted(t, w, h)
    rigid = gaussian_filter((roads == 2).astype(np.float32), 1.5)[: h * 2, : w * 2].reshape(h, 2, w, 2).mean((1, 3))
    mix = np.dstack([green, np.rint(rigid * 255).astype(np.uint8), np.zeros_like(green)])
    Image.fromarray(mix).save(OUT / "ground_mix.png", optimize=True)
    print(f"{np.mean(green > 127):.0%} of the map is planted slope")
    for k in sorted(area, key=lambda k: (k[0], -area[k])):
        print(f"{k[0]:9} {k[1]}  {area[k]:10,.0f} m2")
    print(f"{n} paving directions; " + ", ".join(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in (OUT / "surface_code.png", OUT / "paving_angle.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
