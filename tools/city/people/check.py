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

# all kinds of people, and the skin tones
from kinds import ALL, SHARES
import skin_tones as S
k = json.loads((OUT/'kinds.json').read_text()); assert set(k['kinds']) == {p['id'] for p in ALL} == set(k['body']); bad = []
for p in ALL:
    x = k['kinds'][p['id']]; v = np.frombuffer(base64.b64decode(x['v']), T); i = np.frombuffer(base64.b64decode(x['i']), '<u2').reshape(-1, 3); P = v['p']/8192; N = v['n'][:,:3]/127
    mark, part = v['c'][:,3]//8, v['c'][:,3]%8
    assert part.max() <= 5 and mark.max() <= 3 and (mark == 1).any() and (mark == 2).any(), (p['id'], 'skin or cheeks are not numbered')
    assert set(part[(mark == 1)|(mark == 2)]) == {5} and not part[mark == 3].any()
    assert abs(P[:,1].min()) < .03, (p['id'], 'feet not on the ground', P[:,1].min())
    a, b, c = (P[i[:,n]] for n in range(3)); f = np.cross(b-a, c-a); ok = np.linalg.norm(f, axis=1) > 1e-6; wrong = float(((f*N[i].mean(axis=1)).sum(1)[ok] < 0).mean())
    if wrong > .01: bad.append((p['id'], round(wrong, 3)))
    for photo in p['photo']: assert (D.parents[2]/f'docs/research/people/{photo}.jpg').exists(), photo
assert not bad, ('share of faces inside out', bad)
assert abs(sum(SHARES.values())-100) < 1e-6 and SHARES['kinder']+SHARES['pupil'] == 11 and SHARES['grandpa']+SHARES['aunt']+SHARES['cleaner'] == 20
t = json.loads((D/'skin_tones.json').read_text())['tables']
assert abs(sum(g[1] for g in S.GROUPS)-S.TOTAL) < 1, 'the groups must add up to everybody in the census'
for w, rows in t.items():
    assert abs(sum(r['share'] for r in rows)-1) < 1e-4
    q = S.people(200000, 77, w)[1]; h = S.sample(rows, 200000, 78)[1]; a, b = S.classes(q), S.classes(h)
    assert max(abs(a[c]-b[c]) for c in a) < .006, (w, a, b)          # picking from the table gives the same mix as the full survey model
    assert np.abs(q.mean(0)-h.mean(0)).max() < .15
r = S.classes(S.measured('indonesian', 200000, np.random.default_rng(4)))       # must give back what the study printed
assert abs(r['Intermediate']-.050) < .005 and abs(r['Tan']-.707) < .005 and abs(r['Brown']-.243) < .005, r
picks = json.loads((OUT/'picks.json').read_text()); n = picks['skin']; want = {}
for r in t['route']:
    for h in r['hex']: want[h] = want.get(h, 0)+r['share']/3
assert set(n) <= set(want) and max(abs(n.get(h, 0)/sum(n.values())-s) for h, s in want.items()) < .003, 'the picker in the engine does not follow the table'
print(f'{len(ALL)} kinds of people and {len(t)} skin tone tables passed.')

# hair: every style in both versions, the sets, and the picker in the engine
import hair as Hr
h = json.loads((OUT/'hair.json').read_text()); sets = json.loads((D/'hair_sets.json').read_text()); src = {r['id']: r for r in json.loads((D.parents[2]/'docs/research/people/sources.json').read_text())}
assert set(h) == set(Hr.STYLES) and sets['sets'] == {a: {b: c for b, c in v.items()} for a, v in Hr.SETS.items()}, 'run hair.py again'
for s, (_, _, photos) in Hr.STYLES.items():
    for photo in photos: assert src[photo].get('link_only') or (D.parents[2]/f'docs/research/people/{photo}.jpg').exists(), photo
    for kind in ('full', 'hat'):
        x = h[s][kind]; v = np.frombuffer(base64.b64decode(x['v']), T); i = np.frombuffer(base64.b64decode(x['i']), '<u2').reshape(-1, 3); P = v['p']/8192; N = v['n'][:,:3]/127
        assert set(v['c'][:,3]) <= {Hr.HAIR, Hr.CLIP}
        a, b, c = (P[i[:,n]] for n in range(3)); f = np.cross(b-a, c-a); ok = (np.linalg.norm(f, axis=1) > 1e-6) & (np.linalg.norm(P[i], axis=2).max(1) > 1)      # below 1 is inside the head
        wrong = float(((f*N[i].mean(axis=1)).sum(1)[ok] < 0).mean()); assert wrong < .004, (s, kind, 'share of faces inside out', wrong)
        # the eyes end at 6 degrees above the middle of the ball
        up, side = np.degrees(np.arcsin(P[:,1]/np.linalg.norm(P, axis=1))), np.degrees(np.arctan2(P[:,0], P[:,2])); front = (np.abs(side) < 34) & (np.linalg.norm(P, axis=1) > 1)
        assert up[front].min() > 7, (s, kind, 'hair in the eyes', up[front].min())
        assert up[(np.abs(side) < 50) & (np.linalg.norm(P, axis=1) > 1)].min() < 40, (s, kind, 'bare forehead')
        if kind == 'hat': assert np.linalg.norm(P[(P[:,1] > .45) & (P[:,2] > -.8)], axis=1).max() < 1.1, (s, 'sticks out of a hat')
for v in (*sets['sets'].values(), *sets['dyes'].values()): assert abs(sum(v.values())-100) < 1e-6
back = {c: k for k, c in sets['colours'].items()}
for who, got in picks['hair'].items():
    groups = k['hair'][who]; share = [1] if len(groups) == 1 else [sets['men']/100, 1-sets['men']/100]; want = {}
    for g, q in zip(groups, share):
        for a, b in sets['sets'][g].items(): want[f'{g}/{a}'] = b*q/100
        for a, b in sets['dyes'][sets['age'][g]].items(): want[f"{g}/{sets['colours'][a]}"] = b*q/100
    assert set(got) <= set(want) and max(abs(got.get(a, 0)/40000-b) for a, b in want.items()) < .012, (who, 'the hair picker does not follow the sets')
print(f'{len(h)} hairstyles and {len(sets["sets"])} hair sets passed.')
