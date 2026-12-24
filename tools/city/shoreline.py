#!/usr/bin/env python3
"""Where the harbour begins: one z for every 16 m of x ("coast" in assets/map_data/district.json).

The water, the swell and the minimap end on this line. import_map.py finds it from ground height alone, which takes a road dug
below sea level (a tunnel entrance) for sea and floods it. This finds it again with every surveyed road and pavement counted as
land, by the same rule: the northernmost 60 m of unbroken land, median over 80 m. Where that still leaves a road in the water
the line moves north until it is dry.

usage: shoreline.py [--check]     run after build_ground.py; exits 1 if a road or pavement is under the harbour water"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DISTRICT = ROOT / "assets/map_data/district.json"
DRAWN = 4.0          # pbr_water.gdshader draws water this far south of the line, m
SURFACE = 0.25       # and this far below water_level, m
NOISE = 8.0          # a change smaller than this, with no larger one beside it, is left alone, m
STREET = (1, 2, 6, 7, 8)     # ground facts: road, pavement, lane, stairs, site


def streets():
    """x, z and height of every surveyed street point on the 2 m grid."""
    out = []
    for t in json.loads((ROOT / "tools/source/city/ground_tiles.json").read_text())["tiles"]:
        with np.load(ROOT / f"tools/cache/ground_facts/{t['name']}.npz") as f:
            h, c = f["height"][::4, ::4], f["cls"][::4, ::4]
        j, i = np.nonzero(np.isin(c, STREET))
        out.append(np.c_[t["rect"][0] + 2.0 * i, t["rect"][1] + 2.0 * j, h[j, i]])
    return np.concatenate(out)


def flooded(coast, s, level):
    line = np.interp(s[:, 0], coast[:, 0], coast[:, 1])
    return s[(s[:, 1] <= line + DRAWN) & (s[:, 2] < level - SURFACE)]


def shoreline(d, s):
    t = d["terrain"]; (ox, oz), step = t["origin"], t["step"]
    land = np.fromfile(ROOT / "tools/source/city/terrain_raw.bin", "<f4").reshape(t["nz"], t["nx"]) > t["water_level"] + 0.45
    i, j = np.rint((s[:, 0] - ox) / step).astype(int), np.rint((s[:, 1] - oz) / step).astype(int)
    k = (i >= 0) & (i < t["nx"]) & (j >= 0) & (j < t["nz"])
    land[j[k], i[k]] = True
    first = []
    for x in range(d["bounds"][0], d["bounds"][2] + 1, 16):
        run, z = 0, d["bounds"][1]
        for n, dry in enumerate(land[:, max(0, min(t["nx"] - 1, int(round((x - ox) / step))))]):
            run = run + 1 if dry else 0
            if run * step >= 60:
                z = oz + (n - run + 1) * step
                break
        first.append((x, z))
    a = np.array(first, float)
    c = np.array([(x, sorted(a[np.abs(a[:, 0] - x) <= 40, 1])[(np.abs(a[:, 0] - x) <= 40).sum() // 2]) for x in a[:, 0]])
    for x, z, _ in flooded(c, s, t["water_level"]):
        near = np.abs(c[:, 0] - x) <= 16
        c[near, 1] = np.minimum(c[near, 1], z - DRAWN - 2)
    return c


def main():
    d = json.loads(DISTRICT.read_text())
    s, old = streets(), np.array(d["coast"], float)
    if "--check" not in sys.argv:
        new = shoreline(d, s)
        assert len(new) == len(old), "the map's extent changed: run import_map.py first"
        same = np.array([np.abs(new[max(0, i - 2):i + 3, 1] - old[max(0, i - 2):i + 3, 1]).max() <= NOISE for i in range(len(new))])
        new[same] = old[same]
        assert np.array_equal(new[:, 0], old[:, 0]), "the map's extent changed: run import_map.py first"
        moved = np.abs(new[:, 1] - old[:, 1]) > 0.01
        print(f"{moved.sum()} of {len(new)} points moved:", [(int(x), a, b) for x, a, b in zip(new[moved, 0], old[moved, 1], new[moved, 1])])
        d["coast"] = [[int(x), float(z)] for x, z in new]
        DISTRICT.write_text(json.dumps(d, separators=(",", ":")))
        old = new
    wet = flooded(old, s, d["terrain"]["water_level"])
    print(f"streets under the harbour water: {4 * len(wet)} m2")
    return int(len(wet) > 0)


if __name__ == "__main__":
    sys.exit(main())
