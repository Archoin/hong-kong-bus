"""Checks on the neon kit. Exits with an error on the first broken rule."""
import json, re
from collections import Counter
from PIL import Image
import numpy as np
from shop_names import Names, TRADES, clash, norm, taken
import signs as S, layout as L, density as D
from lightbox import LIGHTS, LCATS

def load(f): return json.loads((S.OUT/f).read_text())
rows, lights, more = load('signs.json'), load('lights.json'), load('more.json')
assert [r['id'] for r in rows] == [s['id'] for s in S.SIGNS] and [r['id'] for r in lights] == [s['id'] for s in LIGHTS], 'out of date: run signs.py'
for R, C in ((rows, S.CATS), (lights, LCATS)): assert set(Counter(r['cat'] for r in R).values()) == {3} and {r['cat'] for r in R} == {c[0] for c in C}, 'three signs per family'
want = S.names(max(int(r['id'].split('_')[1]) for r in more)); every = [r['name'].get('stem') for r in rows+lights+more if r['cat'] != 'chain']
assert len(every) == len(set(every)), 'two shops share a name'
for r in rows+lights+more:
    assert r['name'] == want[r['id']], (r['id'], 'name changed: redraw')
    assert r['refs'], (r['id'], 'no reference')
    for n in filter(None, (r['name'], r['name'].get('second'))):
        if n['zh'] and n['trade'] != 'chain': assert clash(n['stem'], n['zh'], n['trade']) is None, n
    for side in ('f','b') if r['two'] else ('f',):
        for i in range(r['steps']):
            g = np.asarray(Image.open(S.OUT/f"textures/{r['id']}_{side}_glow{i}.png").convert('RGB'))
            assert g.max() > (110 if r['id'][0]=='L' else 200), (r['id'], side, 'dark')
            edge = np.concatenate([g[0], g[-1], g[:,0], g[:,-1]]); assert edge.max() < 90, (r['id'], side, 'tubes cut off at the edge', int(edge.max()))
# names: repeatable, unique, and never a real or chain name
total = 0
for seed in range(20):
    a, b = Names(seed), Names(seed); seen = set()
    for t in TRADES:
        for k in range(8):
            n = a.make(t, k, k); assert n == b.make(t, k, k); assert n['stem'] not in seen; seen.add(n['stem'])
            assert re.fullmatch(r'[A-Z &]+', n['en']) and norm(n['zh']) not in taken()[1]; total += 1
assert clash('福昌','福昌大押','pawn') and clash('順豐','順豐眼鏡','optician')
# the street: repeatable, safe to drive under, nothing inside anything else, and as crowded as the photos
lay = load('layout.json'); st = lay['signs']; assert st == L.street(lay['seed'], L.stock()), 'layout.json is out of date: run layout.py'
hang = [q for q in st if q['mount'] not in ('wall','stand')]
for i, a in enumerate(hang):
    inner = abs(a['x'])-a['w']/2 if abs(a['x']) > a['w']/2 else 0; low = a['y']-a['h']/2
    assert low >= (5.8 if inner < 6.6-2.6 else 2.8)-.002, ('too low', a); assert abs(a['x'])+a['w']/2 <= 6.6, ('through a wall', a)
    for b in hang[:i]: assert abs(a['x']-b['x']) >= (a['w']+b['w'])/2 or abs(a['y']-b['y']) >= (a['h']+b['h'])/2 or abs(a['z']-b['z']) >= .3, ('signs collide', a, b)
ph, vs = list(D.photos().values()), L.views(st); mean = {k: sum(v[k] for v in vs)/len(vs) for k in ('cover','middle','overlap','hole')}
for k in ('cover','middle','overlap'): assert min(p[k] for p in ph)-.06 <= mean[k] <= max(p[k] for p in ph)+.06, (k, mean[k], [p[k] for p in ph])
assert mean['hole'] <= max(p['hole'] for p in ph)
print(f'{len(hang)} hanging signs clear the bus and each other; crowding matches the photos:', {k: round(v,2) for k,v in mean.items()})
print(f'{len(rows)} neon signs, {len(lights)} lightboxes, {len(more)} extra signs and {total} generated names passed.')
