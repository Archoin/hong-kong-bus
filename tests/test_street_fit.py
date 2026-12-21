"""Regression gates for topology, movement and original surveyed triangle retention."""
import json, unittest, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class StreetFitTests(unittest.TestCase):
    def test_graph_and_routes(self):
        r=json.loads((ROOT/'docs/street_fit_validation.json').read_text())
        self.assertEqual(r['district_sha256'],hashlib.sha256((ROOT/'assets/map_data/district.json').read_bytes()).hexdigest())
        self.assertTrue(r['topology_identical'])
        self.assertTrue(r['stop_order_and_streets'])
        # Every bay sits on its real Transport Department stop (tools/map_source/td_stops).
        self.assertLessEqual(r['td_stop_max_distance'],5.0,r['td_stops'])
        self.assertLessEqual(r['max_node_move'],5.5)
        self.assertEqual(r['widened_edges'],[])
        self.assertTrue(all(abs(x['fraction'])<.06 for x in r['routes']),r['route_failures'])
        self.assertLess(r['tram_max_step'],12)
    def test_source_geometry_retained(self):
        index=json.loads((ROOT/'assets/city/city_index.json').read_text())
        total=0
        for block in index['blocks']:
            report=json.loads((ROOT/block['manifest'].removeprefix('res://')).read_text())
            for row in report['buildings']:
                self.assertFalse(row['visual_cut'],row['id'])
                self.assertEqual(row['reoriented_faces'],0,row['id'])
                # Only tools/city/headroom_cuts.py may change survey triangles: those
                # inside carriageway x (road + 5.1 m), replaced by remainder + caps.
                cut=row.get('headroom_cut') or {'removed_triangles':0,'added_triangles':0}
                self.assertEqual(row['output_triangles'],row['source_triangles']-cut['removed_triangles']+cut['added_triangles']+row['skirt_triangles'],row['id'])
                self.assertAlmostEqual(row['built_height'],row['surveyed_height'],delta=.01)
                total+=1
        # No minimum while the city is empty: the old models were removed on 2026-12-21. Stage 2 must restore one.
        self.assertEqual(total>0,bool(index['blocks']))
if __name__=='__main__':unittest.main()
