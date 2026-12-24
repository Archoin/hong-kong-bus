"""Checks on the neon kit. Exits with an error on the first broken rule."""
import json, re
from collections import Counter
from PIL import Image
import numpy as np
from shop_names import Names, TRADES, clash, norm, taken
import signs as S, layout as L, density as D
from lightbox import LIGHTS, LCATS
from roadsigns import ROAD, RCATS

def load(f): return json.loads((S.OUT/f).read_text())
rows, lights, road, more = (load(f+'.json') for f in ('signs','lights','road','more'))
assert [r['id'] for r in rows] == [s['id'] for s in S.SIGNS] and [r['id'] for r in lights] == [s['id'] for s in LIGHTS] and [r['id'] for r in road] == [s['id'] for s in ROAD], 'out of date: run signs.py'
for R, C in ((rows, S.CATS), (lights, LCATS), (road, RCATS)): assert set(Counter(r['cat'] for r in R).values()) == {3} and {r['cat'] for r in R} == {c[0] for c in C}, 'three signs per family'
want = S.names(max(int(r['id'].split('_')[1]) for r in more)); every = [r['name'].get('stem') for r in rows+lights+road+more if r['name'].get('trade') != 'chain']
assert len(every) == len(set(every)), 'two shops share a name'
for r in rows+lights+road+more:
    assert r['name'] == want[r['id']], (r['id'], 'name changed: redraw')
    assert r['refs'], (r['id'], 'no reference')
    for n in filter(None, (r['name'], r['name'].get('second'))):
        if n['zh'] and n['trade'] != 'chain': assert clash(n['stem'], n['zh'], n['trade']) is None, n
    for side in ('f','b') if r['two'] else ('f',):
        for i in range(r['steps']):
            g = np.asarray(Image.open(S.OUT/f"textures/{r['id']}_{side}_glow{i}.png").convert('RGB'))
            assert g.max() > (110 if 'side' in r else 200), (r['id'], side, 'dark')
            edge = np.concatenate([g[0], g[-1], g[:,0], g[:,-1]]); assert edge.max() < 90, (r['id'], side, 'tubes cut off at the edge', int(edge.max()))
for r in lights+road+more:
    if 'side' in r and r['mount'] != 'wall': assert .15 <= r['depth'] <= (.3 if r['w']*r['h'] <= 1 else .6), (r['id'], 'thickness', r['depth'])
for r in lights+more: assert ('side_light' in r) == (r['id'][:3] in ('L07','L08')), (r['id'], 'glowing sides')
# names: repeatable, unique, and never a real or chain name
total = 0
for seed in range(20):
    a, b = Names(seed), Names(seed); seen = set()
    for t in TRADES:
        for k in range(8):
            n = a.make(t, k, k); assert n == b.make(t, k, k); assert n['stem'] not in seen; seen.add(n['stem'])
            assert re.fullmatch(r'[A-Z &]+', n['en']) and norm(n['zh']) not in taken()[1]; total += 1
assert clash('福昌','福昌大押','pawn') and clash('順豐','順豐眼鏡','optician')
# the streets: repeatable, safe to drive under, nothing inside anything else, as crowded as the photos,
# and every sign that sticks out is fixed between two shops, never in front of a shop's own board
for street in L.STREETS:
    lay = load(f'layout_{street}.json'); assert lay == json.loads(json.dumps(L.street(street, lay['seed'], L.stock()))), f'{street} is out of date: run layout.py'
    hang = L.hanging(lay); half = lay['half']; road_edge = half-lay['pave']
    for i, a in enumerate(hang):
        inner = max(0, abs(a['x'])-a['w']/2) if a['x']*a['side'] > 0 else 0; low = a['y']-a['h']/2; t = a.get('d',.26)/2; z0, z1 = a['z']-t, a['z']+t
        assert low >= (5.8 if inner < road_edge else 2.8)-.002, ('too low', a); assert abs(a['x'])+a['w']/2 <= half, ('through a wall', a)
        assert any(s['side']==a['side'] and s['z']-s['w']/2 <= z0 and z1 <= s['z']+s['w']/2 for s in lay['slots']), ('not between two shops', a)
        assert not any(s['side']==a['side'] and s['z1'] < z1 and z0 < s['z0'] for s in lay['shops']), ('in front of a shop board', a)
        for b in hang[:i]: assert abs(a['x']-b['x']) >= (a['w']+b['w'])/2 or abs(a['y']-b['y']) >= (a['h']+b['h'])/2 or abs(a['z']-b['z']) >= (a.get('d',.26)+b.get('d',.26))/2+.04, ('signs collide', a, b)
    for side in (-1,1): f = [q['id'][:3] for q in lay['signs'] if q['mount']=='wall' and q['side']==side]; assert all(f[i] not in f[max(0,i-4):i] for i in range(len(f))), 'same shop board twice in a row'
    stands = [q for q in lay['signs'] if q['mount']=='stand']; assert len({(q['side'],q['z']) for q in stands}) == len(stands), 'two price boxes in one place'
    ph, vs = list(D.photos(street).values()), L.views(lay); mean = {k: sum(v[k] for v in vs)/len(vs) for k in ('cover','middle','overlap','hole')}
    for k, room in (('cover',.09),('middle',.08),('overlap',.2)): assert min(p[k] for p in ph)-room <= mean[k] <= max(p[k] for p in ph)+room, (street, k, mean[k], [p[k] for p in ph])
    assert mean['hole'] <= max(p['hole'] for p in ph)+.03, (street, 'hole', mean)
    print(f'{street}: {len(hang)} hanging signs, all between shops, clear of the bus and each other. Crowding:', {k: round(v,2) for k,v in mean.items()})
print(f'{len(rows)} neon signs, {len(lights)} lightboxes, {len(road)} big signs, {len(more)} extra signs and {total} generated names passed.')
