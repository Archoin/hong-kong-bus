"""Checks for the people models. Run after people.py."""
import base64, json, sys
from pathlib import Path
import numpy as np
D = Path(__file__).parent; sys.path.insert(0, str(D))
from people import PEOPLE, STYLES, OUT
d = json.loads((OUT/'people.json').read_text()); T = np.dtype([('p','<i2',3),('g','<i2'),('n','i1',4),('c','u1',4)])
assert set(d) == set(STYLES)
bad = []
for s in d:
    assert set(d[s]) == {p['id'] for p in PEOPLE}
    for p in PEOPLE:
        x = d[s][p['id']]; v = np.frombuffer(base64.b64decode(x['v']), T); i = np.frombuffer(base64.b64decode(x['i']), '<u2').reshape(-1, 3); P = v['p']/8192; N = v['n'][:,:3]/127
        assert len(v) == x['n'] and len(i) == x['t'] and i.max() < len(v)
        assert abs(P[:,1].min()) < .03, (s, p['id'], 'feet not on the ground', P[:,1].min())
        assert s == 'now' or .75 < P[:,1].max()/p['h'] < 1.12, (s, p['id'], 'height', P[:,1].max())
        assert np.abs(np.linalg.norm(N, axis=1)-1).max() < .05, (s, p['id'], 'bad normals')
        a, b, c = (P[i[:,k]] for k in range(3)); f = np.cross(b-a, c-a); area = np.linalg.norm(f, axis=1); ok = area > 1e-6; m = N[i].mean(axis=1)
        wrong = float(((f*m).sum(1)[ok] < 0).mean()); bad.append((s, p['id'], round(wrong, 3))) if wrong > .01 else None
        assert v['c'][:,3].max() <= 5
assert not bad, ('share of faces inside out', bad)
gl = (D/'walk.glsl').read_text(); assert 'void move_person(' in gl
print(f'{len(d)} styles x {len(PEOPLE)} people passed.')
