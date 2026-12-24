#!/usr/bin/env python3
"""Add single surveyed buildings to tools/source/city/blocks without a full export.

export_blocks.py writes every block again and changes most of them, because today's ground differs from the ground they
were exported on. This gives only the named buildings the same row, by the same rules, and leaves all others alone.
The building's sheet must be indexed first (landsd_index.py <SHEET>).

usage: .venv-city/bin/python tools/city/add_buildings.py 11-SW-2D B328281680801063C0
"""
import json, math, sys
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.strtree import STRtree
from corner_chamfers import chamfer
from export_blocks import cells, footprint, polygons
from ground_facts import GroundFacts
from ground_footprints import ground_footprint

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = ROOT / "tools/source/city/blocks"


def main(sheet, ids):
    data = json.loads((ROOT / "assets/map_data/district.json").read_text())
    index = {r["id"]: r for r in json.loads((ROOT / f"assets/map_data/landsd_{sheet}_index.json").read_text())["buildings"]}
    have = {b["id"]: p.stem for p in BLOCKS.glob("block_*.json") for b in json.loads(p.read_text())["buildings"]}
    lines = [LineString([(e["a"][0], e["a"][2]), (e["b"][0], e["b"][2])]) for e in data["edges"]]
    tree, roads, bounds, gf = STRtree(lines), shape(data["carriageway"]).buffer(.3), Polygon(data["region"]).buffer(0), GroundFacts()
    height = lambda x, z: float(gf.height([x], [z])[0])
    for bid in ids:
        if bid in have:
            sys.exit(f"{bid} is already in {have[bid]}")
        src = index[bid]
        poly, foot = footprint(src), ground_footprint(src)
        safe = chamfer(foot, bid).difference(roads)
        name = f"block_{math.floor(poly.centroid.x / 100)}_{math.floor(poly.centroid.y / 100)}"
        mids = [Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for p in polygons(poly) for a, b in zip(p.exterior.coords, list(p.exterior.coords)[1:])]
        anchor = min(mids, key=lambda p: p.distance(lines[tree.nearest(p)]))
        base = height(anchor.x, anchor.y)
        x0, z0, x1, z1 = poly.bounds
        low = min(height(x, z) for x in range(math.floor(x0), math.ceil(x1) + 1, 2) for z in range(math.floor(z0), math.ceil(z1) + 1, 2)
                  if poly.covers(Point(x, z)))
        row = dict(src, sheet=sheet, ground_geometry=mapping(foot), footprint_geometry=mapping(poly), clipped_geometry=mapping(safe),
                   collision_pieces=cells(safe), clearance_trim_m2=foot.area - safe.area, trim_fraction=1 - safe.area / foot.area,
                   in_bounds=poly.intersects(bounds), ground=base, anchor=[anchor.x, anchor.y], skirt_bottom=min(base - 3.5, low - .5),
                   terrain_min=low, nudge=[0, 0])
        f = BLOCKS / f"{name}.json"
        i, j = map(int, name.split("_")[1:])
        man = json.loads(f.read_text()) if f.exists() else {"version": 2, "name": name, "center": [i * 100 + 50, height(i * 100 + 50, j * 100 + 50), j * 100 + 50], "buildings": []}
        man["buildings"] = sorted(man["buildings"] + [row], key=lambda r: r["id"])
        f.write_text(json.dumps(man, separators=(",", ":")) + "\n")
        print(f"{bid} -> {name}: {poly.area:.0f} m2, {src['height']} m high, {row['clearance_trim_m2']:.1f} m2 trimmed for the road")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
