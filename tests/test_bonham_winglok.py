"""Check the actual pilot GLB rather than trusting placement flags."""

import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from shapely.geometry import MultiPoint, shape

ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / "assets/city"
NAME = "block_-1_-1"


def read_json(path):
    return json.loads(path.read_text())


def triangles():
    buf = (CITY / "blocks" / (NAME + ".glb")).read_bytes()
    size = struct.unpack_from("<I", buf, 12)[0]
    doc = json.loads(buf[20 : 20 + size])
    mesh = next(m for m in doc["meshes"] if m["name"] == "BonhamWingLok")
    (primitive,) = mesh["primitives"]

    def attr(index, count):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        offset = 28 + size + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        dtype = {5123: "<u2", 5125: "<u4", 5126: "<f4"}[acc["componentType"]]
        return np.frombuffer(buf, dtype, acc["count"] * count, offset)

    vertices = attr(primitive["attributes"]["POSITION"], 3).reshape(-1, 3)
    indices = attr(primitive["indices"], 1).reshape(-1, 3)
    return (
        vertices[indices]
        + read_json(ROOT / "tools/source/city/blocks" / (NAME + ".json"))["center"]
    )


class StreetFronts(unittest.TestCase):
    def test_schedule_and_lights(self):
        walls = read_json(ROOT / "tools/source/city/bonham_winglok.json")
        units = [u for wall in walls for u in wall["units"]]
        self.assertEqual(len({u["id"] for u in units}), len(units))
        self.assertTrue(all(w["reference"] for w in walls))
        self.assertEqual(len({w["building"] for w in walls}), 15)
        self.assertEqual(
            len(
                {u["en"] for u in units if u["style"] in ("poster", "cafe") and u["en"]}
            ),
            1,
        )
        self.assertEqual(
            next(u["en"] for u in units if u["style"] == "mart"), "HOUR25 MART"
        )
        for w in walls:
            spec = read_json(
                ROOT / "tools/source/city/facades" / (w["building"] + ".json")
            )
            self.assertFalse(
                spec["relief"]["blade_signs"] or spec["relief"]["horiz_signs"]
            )
        with Image.open(CITY / "facades/bonham_winglok_emit.png") as lights:
            for i, u in enumerate(units):
                x, y = i % 8 * 512, i // 8 * 512
                lit = (
                    lights.crop((x + 8, y + 8, x + 504, y + 504)).getbbox() is not None
                )
                self.assertEqual(
                    lit,
                    u["style"]
                    not in {
                        "poster",
                        "gate",
                        "shutter",
                        "grille",
                        "wood",
                        "vent",
                        "silver",
                        "slats",
                    },
                    u["id"],
                )

    def test_carriageway(self):
        district = read_json(ROOT / "assets/map_data/district.json")
        roads = shape(district["carriageway"])
        edges = [
            e
            for e in district["edges"]
            if e["name"] in {"Wing Lok Street", "Bonham Strand"}
        ]
        faces = triangles()
        self.assertLessEqual(len(faces), 37 * 150)
        for tri in faces:
            xz = tri[:, [0, 2]]
            foot = MultiPoint(xz).convex_hull
            if not roads.intersects(foot):
                continue
            # Upper projecting boards must clear the road even at its high end.
            x = xz[:, 0].mean()
            street = "Wing Lok Street" if xz[:, 1].mean() < -52 else "Bonham Strand"
            heights = [
                p[1]
                for e in edges
                if e["name"] == street
                and min(e["a"][0], e["b"][0]) - 1 <= x <= max(e["a"][0], e["b"][0]) + 1
                for p in [e["a"], e["b"]]
            ]
            self.assertGreaterEqual(tri[:, 1].min() - max(heights), 6.0, tri.tolist())


if __name__ == "__main__":
    unittest.main()
