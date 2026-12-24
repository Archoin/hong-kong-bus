#!/usr/bin/env python3
"""Put every bus stop on the surveyed kerb, as close as possible to the real Transport Department stop point.

tools/import_map.py chooses the stops and which way the bus travels, and fits them to OpenStreetMap street lines. This
moves each one to the kerb of the Highways Department carriageway (level 0). A stop needs
  - a straight 14 m bay that lies on the carriageway, kerb on the left of the direction of travel;
  - pavement along the bay, and room to stand behind the kerb;
  - a game street line close by (half its width and 3 m), because routes follow those lines.
Where there is none, a gentle bend or a planted strip beside the kerb is allowed. Stops with no such place within REACH of the stop point keep their old position and are listed.

usage: .venv-city/bin/python tools/city/place_stops.py [--write]
Run after import_map.py and road_heights.py. --write changes assets/map_data/district.json and scripts/district.gd.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
DISTRICT, SCRIPT = ROOT / "assets/map_data/district.json", ROOT / "scripts/district.gd"
LON0, LAT0, KX, KZ = 114.1515, 22.2858, 103004.81, 111320.0
REACH = 45.0
HALF_LENGTH, BAY_WIDTH = 7.0, 2.8          # the painted bay in tools/build_city.gd stop_furniture()
CENTRE = BAY_WIDTH / 2 + 0.15              # middle of the bay to the kerb line
STAND = (2.3, 1.9, 1.5, 1.2, 0.9)          # how far behind the kerb people wait: the most the pavement allows


def surfaces():
    road, walk = [], []
    for f in json.loads((ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson").read_text())["features"]:
        p = f["properties"]
        if p["LVL"] != 0 or p["FEAT_TYPE"] not in (1, 2, 8, 9, 31):
            continue
        g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack([(c[:, 0] - LON0) * KX, -(c[:, 1] - LAT0) * KZ]))
        g = g if g.is_valid else g.buffer(0)
        if p["FEAT_TYPE"] in (1, 8):
            road.append(g)
        elif p["FEAT_TYPE"] == 2:
            walk.append(g)
    return road, walk


def near(tree, items, at, r):
    return unary_union([items[i] for i in tree.query(at.buffer(r))])


# least chord of the 14 m bay, least share of it on the road, how far behind the kerb its pavement may begin
STRICT, LOOSE = (13.7, 0.985, (0.4,)), (13.2, 0.93, (0.4, 1.2, 2.0))


def place(stop, road, walk, trees, lines_near, rule):
    chord, share, strips = rule
    td = Point(stop["td_stop"]["point"])
    old = np.array([stop["tangent"][0], stop["tangent"][2]])
    r = near(trees[0], road, td, REACH + 15).buffer(0.05)
    w = near(trees[1], walk, td, REACH + 15).buffer(0.05)
    best = None
    lines = r.boundary
    for line in getattr(lines, "geoms", [lines]):
        n = int(line.length)
        for k in range(n):
            s = k * line.length / n
            k0 = line.interpolate(s)
            if k0.distance(td) > REACH:
                continue
            a, b = (line.interpolate((s + d) % line.length) for d in (-HALF_LENGTH, HALF_LENGTH))
            t = np.array([b.x - a.x, b.y - a.y])
            if np.hypot(*t) < chord:
                continue                                  # a corner or a bend
            t /= np.hypot(*t)
            if t @ old < 0:
                t = -t
            if t @ old < 0.8:
                continue                                  # another street
            left = np.array([t[1], -t[0]])
            mid = np.array([(a.x + b.x) / 2, (a.y + b.y) / 2])
            at = lambda along, out: mid + t * along + left * out
            bay = Polygon([at(-7, -0.15), at(7, -0.15), at(7, -0.15 - BAY_WIDTH), at(-7, -0.15 - BAY_WIDTH)])
            on_road = bay.intersection(r).area / bay.area
            if on_road < share:
                continue                                  # also throws out kerbs on the right-hand side
            paved = max(LineString([at(-7, o), at(7, o)]).intersection(w).length / 14 for o in strips)
            if paved < 0.9:
                continue
            for out in STAND:
                if Point(at(0, out)).buffer(0.45).difference(w).area < 0.05:
                    break
            else:
                continue
            if not lines_near(Point(at(0, -CENTRE))):
                continue
            score = Point(at(0, 0)).distance(td) + (STAND[0] - out) * 3 + (1 - paved) * 20
            if best is None or score < best["score"]:
                best = {"score": score, "bay": at(0, -CENTRE), "curb": at(0, out), "t": t, "out": out, "td": Point(at(0, 0)).distance(td)}
    return best


def main() -> int:
    d = json.loads(DISTRICT.read_text())
    t = d["terrain"]
    nx, nz = int((t["nx"] - 1) * t["step"] * 2) + 1, int((t["nz"] - 1) * t["step"] * 2) + 1
    H = np.fromfile(ROOT / "tools/cache/ground_heights.bin", np.float32).reshape(nz, nx)
    height = lambda p: round(float(H[int(round((p[1] - t["origin"][1]) * 2)), int(round((p[0] - t["origin"][0]) * 2))]), 3)
    road, walk = surfaces()
    trees = shapely.STRtree(road), shapely.STRtree(walk)
    edges = [e for e in d["edges"] if not e.get("underpass")]
    lines = shapely.STRtree([LineString([e["a"][::2], e["b"][::2]]) for e in edges])

    def lines_near(p):
        n = lines.nearest(p)
        return lines.geometries[n].distance(p) < edges[n]["width"] / 2 + 2.98

    done, kept = {}, []
    for n, s in enumerate(d["roam_stops"]):
        b = place(s, road, walk, trees, lines_near, STRICT) or place(s, road, walk, trees, lines_near, LOOSE)
        old = np.array(s["position"])[[0, 2]]
        if b is None:
            kept.append(s["name"])
            print(f"{n:3} {s['name'][:34]:34} KEPT  no straight kerb with pavement within {REACH:.0f} m")
            continue
        print(f"{n:3} {s['name'][:34]:34} moved {np.hypot(*(b['bay'] - old)):5.1f} m, {b['td']:5.1f} m from the real stop point, people stand {b['out']} m behind the kerb")
        done[s["name"]] = {
            "position": [round(b["bay"][0], 2), height(b["bay"]), round(b["bay"][1], 2)],
            "curb": [round(b["curb"][0], 2), height(b["curb"]), round(b["curb"][1], 2)],
            "tangent": [round(b["t"][0], 5), 0, round(b["t"][1], 5)]}
    print(f"{len(done)} placed, {len(kept)} kept")
    if "--write" not in sys.argv:
        return 0
    for s in d["stops"] + d["roam_stops"]:
        if s["name"] in done:
            s.update(done[s["name"]])
            s["td_stop"]["bay_distance_m"] = round(math.dist(s["position"][::2], s["td_stop"]["point"]), 2)
    DISTRICT.write_text(json.dumps(d, separators=(",", ":")))
    code = SCRIPT.read_text()
    for const, key in (("RACE_STOP_POS", "position"), ("RACE_STOP_CURBS", "curb"), ("RACE_STOP_TANGENTS", "tangent")):
        value = "[" + ",".join("Vector3(" + ",".join(map(str, s[key])) + ")" for s in d["stops"]) + "]"
        code, hits = re.subn(rf"(?m)^const {const} = .*$", f"const {const} = {value}", code)
        assert hits == 1, const
    SCRIPT.write_text(code)
    return 0


if __name__ == "__main__":
    sys.exit(main())
