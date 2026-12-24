"""Checks on the neon kit. Exits with an error on the first broken rule."""
import json, re
from collections import Counter
from PIL import Image
import numpy as np
from shop_names import Names, TRADES, clash, norm, taken
import signs as S

rows = json.loads((S.OUT/'signs.json').read_text())
assert [r['id'] for r in rows] == [s['id'] for s in S.SIGNS], 'signs.json is out of date: run signs.py'
assert set(Counter(r['cat'] for r in rows).values()) == {3} and {r['cat'] for r in rows} == {c[0] for c in S.CATS}, 'three signs per family'
want = S.names()
for r in rows:
    assert r['name'] == want[r['id']], (r['id'], 'name changed: redraw')
    assert r['refs'], (r['id'], 'no reference')
    for n in filter(None, (r['name'], r['name'].get('second'))):
        if n['zh']: assert clash(n['stem'], n['zh'], n['trade']) is None, n
    for side in ('f','b') if r['two'] else ('f',):
        for i in range(r['steps']):
            g = np.asarray(Image.open(S.OUT/f"textures/{r['id']}_{side}_glow{i}.png").convert('RGB'))
            assert g.max() > 200, (r['id'], side, 'dark')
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
print(f'{len(rows)} signs in {len(S.CATS)} families and {total} generated names passed.')
