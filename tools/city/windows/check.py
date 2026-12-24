"""Checks for the layered windows and the list of shop types. Run after windows.py."""
import json, sys
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; sys.path[:0] = [str(D), str(D.parent/'neon')]
import make_shader, shop_types, shop_names
from windows import WIN, OUT, names
for k, w in WIN.items():
    f, m, b = w['depth']; assert 0 < f < m < b <= .8, (k, 'boards out of order')
    assert k in shop_types.TYPES, (k, 'unknown shop type'); assert w['refs'], (k, 'no reference photo')
    for v in (0, 1):
        for l in ('back','mid','front'):
            im = Image.open(OUT/f'{k}_{v}_{l}.png'); a = im.getchannel('A'); assert im.size == (1600, 896)
            see = sum(a.histogram()[:128])/(1600*896)
            if l == 'back': assert see == 0, (k, v, 'hole in the back wall')
            else: assert .2 < see < .95 or k == 'optician', (k, v, l, 'share you can see through', round(see, 2))
N = names(); real = shop_names.taken()[0]
assert len({n['zh'] for n in N.values()}) == 16
for n in N.values(): assert not any(n['zh'][:2] in r for r in real), (n['zh'], 'real shop')
assert (D/'window_stack.gdshader').read_text() == make_shader.godot(), 'shader is stale: run make_shader.py'
r = shop_types.report(); assert not any(r[x] for x in ('census_left','osm_left','names_left','names_unknown','brands_left')), r
assert json.loads(shop_types.OUT.read_text()) == shop_types.TYPES, 'shop_types.json is stale'
s = (shop_types.ROOT/'project.godot').read_text(); assert '[importer_defaults]' in s and '"compress/mode": 2' in s
bad = [str(p) for p in (shop_types.ROOT/'assets/city').rglob('*.import') if 'compress/mode=0' in p.read_text() and 'importer="texture"' in p.read_text()]
assert not bad, ('not compressed', bad)
assert (shop_types.ROOT/'docs/research/.gdignore').exists(), 'photos of real brands would be imported into the game'
print(f'{len(WIN)} windows in 2 versions, {len(shop_types.TYPES)} shop types and the texture settings passed.')
