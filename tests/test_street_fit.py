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
        # Towers whose podium the survey leaves out: their walls are carried down to the ground, so they are taller than surveyed.
        lowered=json.loads((ROOT/'tools/source/city/missing_podiums.json').read_text())['buildings']
        for block in index['blocks']:
            report=json.loads((ROOT/block['manifest'].removeprefix('res://')).read_text())
            survey={r['id']:r['height'] for r in json.loads((ROOT/f"tools/source/city/blocks/{block['name']}.json").read_text())['buildings']}
            for row in report['buildings']:
                # Stage 2 shells are cut from the survey mesh itself: every building keeps a positive survey triangle count and its top.
                self.assertGreater(row['survey_tris'],0,row['id'])
                # As tall as surveyed, not flattened. Low decks and plinths by the ferry piers really are under 2 m.
                if row['id'] in lowered:
                    self.assertGreater(row['top']-row['base'],survey[row['id']]+lowered[row['id']]['starts_m_up']-1,row['id'])
                else:
                    self.assertAlmostEqual(row['top']-row['base'],survey[row['id']],delta=.06,msg=row['id'])
                total+=1
        # The old models were removed on 2026-12-21; stage 2 restored them. Do not let the city shrink back.
        self.assertGreaterEqual(total,20)
if __name__=='__main__':unittest.main()
