"""Offline checks for trailer timing. Run in .venv-city."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/pv'))
import render_pv


class CityTests(unittest.TestCase):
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
        # The approved script (docs/PV_SCRIPT.md): ten shots, 01 covers the first two.
        self.assertEqual([s['id'].split('_')[0] for s in shots],
                         ['01','03','04','05','06a','06b','07','08','09','10'])
        self.assertEqual(sorted({n for s in shots for n in s['script_shots']}), list(range(1,11)))
        offsets, total = render_pv.timeline(shots, sb['default_xfade'])
        self.assertAlmostEqual(total, 75.0)
        starts = {s['id'].split('_')[0]: start for s, (start, _) in zip(shots, offsets)}
        # Harbour opening 18 s, landmarks 7 + 23, bus stop 12, neon 15.
        for shot, start in {'03':18, '04':25, '05':37, '06a':43, '07':52, '08':60}.items():
            self.assertAlmostEqual(starts[shot], start)
        self.assertTrue(shots[2]['route']['stops'])
        self.assertTrue(shots[1]['tram_fractions'])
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
