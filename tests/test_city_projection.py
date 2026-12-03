"""Regression for survey roots being horizontally scaled twice."""
import json
import math
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/city'))
from landsd_index import to_game

class ProjectionTests(unittest.TestCase):
    def test_one_scale_matches_road_importer(self):
        proj=json.loads((ROOT/'assets/map_data/district.json').read_text())['projection']
        lon,lat=proj['origin']
        x,z=to_game(lat+.001,lon+.001,proj)
        self.assertAlmostEqual(x,111320*math.cos(math.radians(lat))*.001,places=6)
        self.assertAlmostEqual(z,-111320*.001,places=6)

    def test_western_market_anchor(self):
        rows=json.loads((ROOT/'assets/map_data/landsd_11-SW-8A_index.json').read_text())['buildings']
        market=next(b for b in rows if b['id']=='B335321647401063C0')
        # Exact 1:1 Western Market root lies near (-118.8, -165).
        self.assertLess(math.hypot(market['x']+118.8,market['z']+165),5)

if __name__=='__main__':unittest.main()
