"""Run in .venv-city to check hillside, tram road and pier placement."""
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

from PIL import Image
from shapely import LineString, Point, Polygon, STRtree, prepare
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools/city'))
import corridor_streets as streets


class CorridorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT/'assets/map_data/district.json').read_text())
        cls.roads = shape(cls.data['carriageway'])
        prepare(cls.roads)
        cls.blocks = {p.stem: json.loads(p.read_text())
                      for p in (ROOT/'tools/source/city/blocks').glob('block_*.json')}
        cls.walls = STRtree([shape(row['ground_geometry']) for b in cls.blocks.values()
                             for row in b['buildings'] if row.get('ground_geometry')])
        cls.hill = cls.blocks['block_-2_1']['buildings']

    def vacant(self, area):
        return not self.roads.intersects(area) and not len(self.walls.query(area, predicate='intersects'))

    def test_shop_displays(self):
        brands = json.loads((ROOT/'tools/source/city/facades/hk_brands.json').read_text())
        shops = brands['hollywood_displays']
        for lang in ('en', 'zh'):
            self.assertEqual(len({s[lang] for s in shops}), 12)
        with Image.open(ROOT/'assets/city/roads/roam_streets_hill_shops.png') as atlas:
            self.assertEqual(atlas.size, (2048, 1536))
            # The bottom row is reserved for the four upper window strips.
            signs = set()
            for i in range(12):
                x, y = i%4*512, i//4*384
                signs.add(atlas.crop((x,y,x+512,y+120)).tobytes())
            self.assertEqual(len(signs), 12)

    def test_terraces_and_neighbouring_survey(self):
        bases = streets.hillside_bases(self.hill, self.roads)
        self.assertEqual(len(bases), 8)
        for bay in bases:
            foot = Polygon(bay['ring'])
            self.assertTrue(foot.is_valid and foot.area > 4)
            self.assertFalse(foot.intersects(self.roads), bay['id'])
        sites = json.loads((ROOT/'assets/city/facades/block_-2_1_construction.json').read_text())
        for site in sites['sites']:
            self.assertTrue(self.vacant(Polygon([(x-150,150-y) for x,y in site['hoarding_ring']])))

    def test_main_hall_and_street_furniture(self):
        osm = ET.parse(ROOT/'tools/map_source/osm_raw/north_shore.osm').getroot()
        pr = self.data['projection']
        lon,lat = pr['origin']
        refs = {n.get('ref') for n in osm.find("way[@id='1300658311']").findall('nd')}
        nodes = {n.get('id'): ((float(n.get('lon'))-lon)*pr['x_m_per_deg'],
                               (lat-float(n.get('lat')))*pr['z_m_per_deg'])
                 for n in osm.findall('node') if n.get('id') in refs}
        hall = streets.temple(nodes, osm, self.vacant)
        self.assertAlmostEqual(hall['width'], 14, delta=.2)
        self.assertTrue(self.vacant(Polygon(hall['envelope'])))
        site = json.loads((ROOT/'assets/city/facades/block_-1_-2_construction.json').read_text())['sites'][0]
        market = dict(rails=[], posts=[], spans=[], plates=[], tactile=[], crossings=[])
        covers = streets.covered_walk(site, self.blocks['block_-1_-2']['center'], self.vacant, market)
        self.assertEqual(len(covers), 2)
        for wall, outer in covers:
            self.assertTrue(self.vacant(Polygon([*wall,*reversed(outer)])))
        plan = streets.plan(self.roads,self.vacant,market,[],[],[],[],self.data,hall,covers)
        for area in plan.values():
            self.assertTrue(area['sites'] and area['curb'] and area['drains'])
            for a,b in area['sites']:
                self.assertTrue(self.vacant(LineString([a,b]).buffer(.85)))
                self.assertGreater(Polygon(hall['envelope']).distance(Point(a)), 4)
            for run in area['drains']:
                self.assertTrue(self.roads.covers(LineString(run).buffer(.2)))


if __name__ == '__main__':
    unittest.main()
