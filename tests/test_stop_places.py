"""Every stop stands on pavement at the surveyed kerb, its bay lies on the carriageway, and it is near the real stop."""
import json
import math
import sys
import unittest
from pathlib import Path

import shapely
from shapely.geometry import Point, Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/city"))
import place_stops as P  # noqa: E402

# Still at the old place. Waterfront Park: its road is not in the Highways Department map. Pacific Place: the real kerb is
# too far from the game's street line for the route test (test_gameplay_systems: "sits on its street").
OLD_PLACE = {"Waterfront Park", "Pacific Place"}


class StopPlaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stops = json.loads(P.DISTRICT.read_text())["roam_stops"]
        cls.road, cls.walk = P.surfaces()
        cls.trees = shapely.STRtree(cls.road), shapely.STRtree(cls.walk)

    def test_places(self):
        for s in self.stops:
            if s["name"] in OLD_PLACE:
                continue
            with self.subTest(s["name"]):
                p, q, t = ([s[k][0], s[k][2]] for k in ("position", "curb", "tangent"))
                left = (t[1], -t[0])
                at = lambda a, o: (p[0] + t[0] * a + left[0] * o, p[1] + t[1] * a + left[1] * o)
                bay = Polygon([at(-7, 1.4), at(7, 1.4), at(7, -1.4), at(-7, -1.4)])
                road = P.near(self.trees[0], self.road, Point(p), 30).buffer(0.05)
                walk = P.near(self.trees[1], self.walk, Point(p), 30).buffer(0.05)
                self.assertGreater(bay.intersection(road).area / bay.area, 0.92, "bay off the road")
                self.assertTrue(walk.contains(Point(q)), "people do not stand on pavement")
                self.assertGreater((q[0] - p[0]) * left[0] + (q[1] - p[1]) * left[1], 1.5, "kerb is not on the left")
                self.assertLess(math.dist(p, s["td_stop"]["point"]), 18, "far from the real stop")


if __name__ == "__main__":
    unittest.main()
