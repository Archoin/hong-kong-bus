"""Offline checks for Blender facade exports and trailer timing. Run in .venv-city."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/pv'))
import render_pv


class CityTests(unittest.TestCase):
    def test_polished_artifacts(self):
        index = json.loads((ROOT/'assets/city/city_index.json').read_text())
        reviewed = [b for b in index['blocks'] if b.get('polished')]
        self.assertGreaterEqual(len(reviewed), 20)
        for b in reviewed:
            with self.subTest(block=b['name']):
                atlas_path = ROOT/'assets/city/facades'/(b['name'] + '_atlas.json')
                atlas = json.loads(atlas_path.read_text())
                report = json.loads((ROOT/b['manifest'].removeprefix('res://')).read_text())
                glb = ROOT/b['path'].removeprefix('res://')
                self.assertEqual(report['glb_sha256'],hashlib.sha256(glb.read_bytes()).hexdigest())
                self.assertEqual(set(atlas['buildings']), {r['id'] for r in report['buildings']})
                for key in ['albedo', 'normal', 'pbr', 'emit_color']:
                    with Image.open(ROOT/atlas[key]) as im:
                        self.assertEqual(im.size, (atlas['width'],atlas['height']))
                placed = []
                for u,v,x,y in atlas['rects'].values():
                    self.assertTrue(0 <= u < x <= 1 and 0 <= v < y <= 1)
                    self.assertFalse(any(a < x and c > u and b < y and d > v for a,b,c,d in placed))
                    placed.append((u,v,x,y))

    def test_storyboard_vehicle_types_and_paths(self):
        sb = json.loads((ROOT/'tools/pv/storyboard.json').read_text())
        for shot in sb['shots']:
            for model, path, start, speed, offset in shot.get('traffic', []):
                self.assertIn(model, ('Van','Taxi','Deck'))
                self.assertIn(path, ('central_in','central_out','pier_in','pier_out'))
                self.assertGreater(start,0)
                self.assertGreater(speed,0)


class TrailerTests(unittest.TestCase):
    def test_full_cut_keeps_planned_sequences_and_optics(self):
        sb = json.loads((ROOT/'tools/pv/storyboard.json').read_text())
        self.assertFalse(sb.get('review_only',False))
        self.assertTrue(sb.get('title_cards',True))
        shots = sb['shots']
        self.assertEqual([s['id'].split('_')[0] for s in shots],
                         ['01','02','03a','03b','04','04b','05','06','07'])
        self.assertTrue(shots[1]['route']['stops'])
        self.assertTrue(shots[2]['tram_fractions'])
        for i in [3,7]:
            for key in shots[i]['camera_keyframes']:
                optics = key['optics']
                self.assertGreater(optics['vertical_tilt'],.5)
                self.assertGreater(optics['blur_scale']*optics['max_blur_px'],5)
        review = json.loads((ROOT/'tools/pv/western_market.json').read_text())
        self.assertTrue(review['review_only'])

    def test_audio_and_video_share_transition_offsets(self):
        shots = [{'id': k, 'duration': 3, 'transition_out': {'type': k, 'duration': .7}}
                 for k in ('fadeblack','wipe','fade','end')]
        times, duration = render_pv.timeline(shots,.5)
        for (start,_), expected in zip(times,[0,2.3,4.6,6.9]):
            self.assertAlmostEqual(start,expected)
        self.assertAlmostEqual(duration,9.9)
        shots[1]['transition_out']['duration'] = 3
        with self.assertRaises(ValueError):
            render_pv.timeline(shots,.5)

    def test_missing_or_stale_frames(self):
        with tempfile.TemporaryDirectory() as name, patch.object(render_pv,'run_cmd') as run:
            p = Path(name)
            (p/'meta.json').write_text(json.dumps({'format':'jpg','frames':2,'fps':60}))
            (p/'frame_00000.jpg').write_bytes(b'0')
            with self.assertRaises(ValueError):
                render_pv.encode_shot_clip(p,p/'test.mp4',30,16)
            with self.assertRaises(FileNotFoundError):
                render_pv.encode_shot_clip(p,p/'test.mp4',60,16)
            run.assert_not_called()
            for i in [1,2]:
                (p/f'frame_{i:05d}.jpg').write_bytes(b'0')
            render_pv.encode_shot_clip(p,p/'test.mp4',60,16)
            arguments = run.call_args.args[0]
            self.assertEqual(arguments[arguments.index('-frames:v') + 1],'2')


if __name__ == '__main__':
    unittest.main()
