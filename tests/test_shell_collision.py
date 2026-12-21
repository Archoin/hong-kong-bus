"""Stage 2 shells: building collision never blocks the carriageway, files agree, and the build is repeatable."""
import hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from shapely.geometry import Polygon
ROOT = Path(__file__).resolve().parents[1]
PY = ROOT.parent.parent / ".venv-city/bin/python" if (ROOT.parent.parent / ".venv-city/bin/python").exists() else Path(sys.executable)
BLOCK = "block_-7_-3"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ShellTests(unittest.TestCase):
    def test_bus_box_clears_building_collision(self):
        pieces = json.loads((ROOT / f"assets/city/blocks/{BLOCK}_collision.json").read_text())["pieces"]
        path = json.loads((ROOT / "tests/data/dvrw_bus_path.json").read_text())
        w, h, l = path["box"]
        self.assertGreaterEqual(len(path["positions"]), 60)
        polys = [(Polygon(p["ring"]), p["y0"], p["y1"]) for p in pieces]
        for q in path["positions"]:
            dx, dz = q["dir"]
            c = [(q["x"] + dx * a - dz * b, q["z"] + dz * a + dx * b) for a, b in ((-l / 2, -w / 2), (l / 2, -w / 2), (l / 2, w / 2), (-l / 2, w / 2))]
            box = Polygon(c)
            for poly, y0, y1 in polys:
                if y0 < q["ground_y"] + h and y1 > q["ground_y"] and box.intersection(poly).area > 1e-6:
                    self.fail(f"bus box at ({q['x']}, {q['z']}) touches building collision")

    def test_index_matches_files(self):
        idx = json.loads((ROOT / "assets/city/city_index.json").read_text())
        e = [b for b in idx["blocks"] if b["name"] == BLOCK][0]
        self.assertEqual(e["bytes"], (ROOT / f"assets/city/blocks/{BLOCK}.glb").stat().st_size)
        shells = json.loads((ROOT / f"assets/city/frontage/{BLOCK}_shells.json").read_text())
        self.assertEqual(e["buildings"], len(shells["buildings"]))
        self.assertEqual(e["triangles"], sum(shells["triangles"].values()))
        ids = {b["id"] for b in shells["buildings"]}
        col = json.loads((ROOT / f"assets/city/blocks/{BLOCK}_collision.json").read_text())["pieces"]
        self.assertEqual({p["building"] for p in col}, ids)

    def test_build_is_repeatable(self):
        files = [f"assets/city/blocks/{BLOCK}.glb", f"assets/city/blocks/{BLOCK}_collision.json",
                 f"assets/city/frontage/{BLOCK}_shells.json", f"assets/city/frontage/{BLOCK}_sockets.json", "assets/city/city_index.json"]
        before = [sha(ROOT / f) for f in files]
        subprocess.run([str(PY), str(ROOT / "tools/city/build_shells.py"), BLOCK], check=True, capture_output=True)
        self.assertEqual(before, [sha(ROOT / f) for f in files])


if __name__ == "__main__":
    unittest.main()
