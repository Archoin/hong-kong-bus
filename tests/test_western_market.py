"""Survey and road placement checks for the Western Market Free Roam pass."""
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

from shapely import LineString, Point, STRtree
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools/city'))
from facades.market_bays import openings
import market_streets


class MarketTests(unittest.TestCase):
    def test_bays_and_atlas(self):
        atlas = json.loads((ROOT/'assets/city/facades/block_-2_-2_atlas.json').read_text())
        market = atlas['buildings']['B335321647401063C0']
        self.assertEqual(market['uv_mode'], 'market')
        self.assertEqual(market['angle_deg'], -15)
        for side,count in [('S',24),('N',24),('E',14),('W',10)]:
            bays = list(openings(side))
            self.assertEqual(len(bays), count)
            a,b,c,d = atlas['rects'][market['sides'][side]]
            width = (c-a)*atlas['width']/48
            height = (d-b)*atlas['height']/48
            for bay in bays:
                self.assertLess(abs(bay.x)+bay.radius,width/2)
                self.assertLess(bay.spring+bay.rise,height)
                self.assertLess(bay.bottom,bay.spring)
            if side in 'EW':
                self.assertEqual(sum(bay.kind == 'shop' for bay in bays),5)

    def test_road_clearance(self):
        data = json.loads((ROOT/'assets/map_data/district.json').read_text())
        osm = ET.parse(ROOT/'tools/map_source/osm_raw/north_shore.osm')
        ways = [w for w in osm.findall('way') if int(w.get('id')) in market_streets.CROSSINGS]
        refs = {n.get('ref') for w in ways for n in w.findall('nd')}
        projection = data['projection']
        lon,lat = projection['origin']
        nodes = {n.get('id'): ((float(n.get('lon'))-lon)*projection['x_m_per_deg'],
                               (lat-float(n.get('lat')))*projection['z_m_per_deg'])
                 for n in osm.findall('node') if n.get('id') in refs}
        roads = shape(data['carriageway'])
        walls = STRtree([shape(row['ground_geometry']) for i in range(-3,1) for j in (-2,-1)
                         for row in json.loads((ROOT/f'tools/source/city/blocks/block_{i}_{j}.json').read_text())['buildings']
                         if row.get('ground_geometry')])

        def vacant(area):
            return not roads.intersects(area) and not len(walls.query(area,predicate='intersects'))

        plan = market_streets.layout(data,osm,nodes,roads,vacant)
        self.assertEqual(len(plan['wires']),2)
        for wire in plan['wires']:
            self.assertGreater(len(wire),50)
            self.assertTrue(all(8 < h < 12 for _,h,_ in wire))
            self.assertTrue(all(0 < LineString([a[::2],b[::2]]).length < 10
                                for a,b in zip(wire,wire[1:])))
        bars = [LineString(line) for line in plan['crossings']]
        self.assertTrue(all(roads.covers(bar) for bar in bars))
        for way in ways:
            path = LineString([nodes[n.get('ref')] for n in way.findall('nd')])
            self.assertTrue(any(path.distance(bar) < 1 for bar in bars),way.get('id'))
        for key in ('posts','plates','spans','tactile'):
            self.assertTrue(plan[key])
            for p,*_ in plan[key]:
                self.assertTrue(vacant(Point(p).buffer(.10)),(key,p))
        self.assertTrue(plan['rails'])
        self.assertTrue(all(vacant(LineString(run).buffer(.05)) for run in plan['rails']))


if __name__ == '__main__':
    unittest.main()
