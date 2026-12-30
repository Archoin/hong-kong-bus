"""Footbridge columns never stand in a rebuilt road. The old street script (prepare_streets.py) put one every 8 m wherever the map
had no street, and knew nothing of the ramps. Every column that stands in a deck, a bank road or a street now slides along its
bridge to the nearest free place, at most 4 m away and never beside another one; where there is none the bridge spans across.
Run after build_highway.py --game: changes only those columns in assets/city/roads/roam_streets.glb."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts  # noqa: E402

FILE = ROOT / "assets/city/roads/roam_streets.glb"
SIZE, ROOM = 0.87, 0.3           # a column's width and the least room beside it, m


def roads():
    """Outlines of every rebuilt deck and bank road."""
    return unary_union([Polygon([(q[0], q[1]) for q in deck]).buffer(0) for f in sorted((ROOT / "assets/city/highways").glob("*.json")) for deck in json.loads(f.read_text())["decks"]])


def main():
    data = bytearray(FILE.read_bytes())
    n = struct.unpack("<I", data[12:16])[0]
    j, start = json.loads(bytes(data[20:20 + n])), 28 + n
    built, ground = roads(), GroundFacts()
    found = []                                                # [view of the 24 corners, node offset, x, z]
    for node in j["nodes"]:
        for p in j["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            a = j["accessors"][p["attributes"]["POSITION"]]
            v = j["bufferViews"][a["bufferView"]]
            V = np.frombuffer(data, "<f4", a["count"] * 3, start + v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3)
            off = np.array(node.get("translation", [0, 0, 0]))
            for i in range(0, len(V) - 23, 4):                # a bar is six faces of four corners
                box = V[i:i + 24]
                w = np.ptp(box, axis=0)
                if w[1] > 3 and abs(w[0] - w[2]) < 0.6 and SIZE - 0.02 < min(w[0], w[2]) < SIZE * 1.45 and len(np.unique(box.round(3), axis=0)) == 8:
                    c = box.mean(0) + off
                    found.append((box, off, float(c[0]), float(c[2])))
    spots = np.array([(x, z) for *_, x, z in found])
    print(len(found), "columns")
    free = lambda x, z: not built.intersects(Point(x, z).buffer(SIZE / 2 + ROOM)) and not (ground.cls(*(np.array([[x], [z]]) + np.array([[0, .6, -.6, 0, 0], [0, 0, 0, .6, -.6]]))) == 1).any()
    moved = gone = 0
    for i, (box, off, x, z) in enumerate(found):
        if not built.intersects(Point(x, z).buffer(SIZE / 2)):
            continue
        d = np.hypot(*(spots - (x, z)).T)
        d[i] = 99
        k = int(d.argmin())
        t = (spots[k] - (x, z)) / d[k] if d[k] < 20 else np.array([1.0, 0.0])
        way = next((q for q in sorted(np.arange(-4, 4.01, 0.25), key=abs) if free(x + t[0] * q, z + t[1] * q) and np.hypot(*(np.delete(spots, i, 0) - (x + t[0] * q, z + t[1] * q)).T).min() > 3), None)
        if way is None:
            box[:] = box[0]                                   # no place: the column shrinks to nothing
            spots[i] = 1e6
            gone += 1
            print("spans across: %.0f %.0f" % (x, z))
            continue
        spots[i] = x + t[0] * way, z + t[1] * way
        low = box[:, 1] < box[:, 1].mean()
        box[:, [0, 2]] += (t * way).astype("<f4")
        box[low, 1] = float(ground.height(*spots[i].reshape(2, 1))[0]) - 0.25 - off[1]
        moved += 1
        print("moved %.2f m: %.0f %.0f" % (way, x, z))
    FILE.write_bytes(data)
    print("footbridge columns: %d moved, %d left out" % (moved, gone))


if __name__ == "__main__":
    main()
