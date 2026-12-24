"""Checks for the layered windows and the list of shop types. Run after windows.py."""
import json, multiprocessing, sys
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; sys.path[:0] = [str(D), str(D.parent/'neon')]
import make_shader, shop_types, shop_names
from windows import WIN, OUT, PART_OF, count, names, make
from pick import Pick
def one_kind(k):
    """Everything about one kind of shop. The kinds do not depend on each other, so they run side by side."""
    w = WIN[k]
    f, m, b = w['depth']; assert 0 < f < m < b <= .8, (k, 'boards out of order')
    assert PART_OF.get(k, k) in shop_types.TYPES, (k, 'unknown shop type'); assert w['refs'], (k, 'no reference photo')
    for v in range(count(k)):
        for l in ('back','mid','front'):
            im = Image.open(OUT/f'{k}_{v}_{l}.png'); a = im.getchannel('A'); assert im.size == (1600, 896)
            see = sum(a.histogram()[:128])/(1600*896)
            if l == 'back': assert see == 0, (k, v, 'hole in the back wall')
            else: assert .2 < see < .95 or k == 'optician', (k, v, l, 'share you can see through', round(see, 2))
    # the random settings: a number always gives the same window, and no two of the first 40 are alike
    seen = set(); last = None
    for v in range(40):
        three, q = make(k, v); d = ''.join(three); assert d not in seen, (k, v, 'repeats'); seen.add(d); assert q.said, (k, v, 'no English')
        assert 'Joke' not in q.used or last != q.used['Joke'], (k, v, 'same joke as its neighbour'); last = q.used.get('Joke')
    assert ''.join(make(k, 39)[0]) == d, (k, 'not the same twice')
    return k
with multiprocessing.get_context('fork').Pool(6) as pool: assert pool.map(one_kind, WIN, 1) == list(WIN)
import ways, folk
for k, x in ways.WAYS.items():
    if k in ways.HIDDEN: continue
    assert x['name']
    for l, same in zip(('back','mid','front'), x['same']):
        for i in range(max(1, x['turns']) if l == 'mid' else 1): assert (OUT/((same or f'{k}_{i}_{l}')+'.png')).exists(), (k, l, 'not drawn')
# the window people must keep the owner's numbers and the sampled skin tones
assert folk.LOOK == [1.33, .94, 1.05, -.6, .12, 0], folk.LOOK
for who in ('cook_a','herb_a','baker_b','queue_c'): assert folk.skin(who) == folk.skin(who) and len(folk.skin(who)) == 7
assert 'hands=[' not in (D/'windows.py').read_text(), 'the owner chose no hands'
assert 'person(' not in (D/'windows.py').read_text(), 'old window people are back'
for i in range(4): assert Pick('t', i).one('x', 'abcd') == Pick('t', i).one('x', 'abcd')
# round eyes are for living things: not for the toy, the dried fish or the ginseng
import art, random
r = random.Random(1); assert not any('fill="#fff"' in x for x in (art.rubber_duck(), art.salted_fish(), art.ginseng(r), art.char_siu(r), art.gold_pig(), art.official(art.STONE[0]), art.har_gow(0,0), art.siu_mai(0,0), art.bbq_bun(0,0), art.pizza(0,0), art.burger(['patty','egg'])[0], art.sushi_train(), *map(art.nigiri, ('salmon','tuna','egg','prawn'))))
from windows import mannequin, skeleton
assert 'shut' in (D/'windows.py').read_text().split('def mannequin')[1].split('@window')[0]
# version numbers only grow: the extra jokes must not change what the owner has already seen
for k, least in dict(restaurant=5, dimsum=10, italian=6, sushi=6, burger=6, bar=9).items(): assert len({make(k, v)[1].used['Joke'] for v in range(count(k))}) >= least, k
import need
assert set(need.RESTAURANTS) == {'restaurant', *PART_OF} and abs(sum(need.RESTAURANTS.values())-1) < 1e-9
N = names(); real = shop_names.taken()[0]
assert len({n['zh'] for n in N.values()}) == sum(count(k) for k in WIN) == 152
for n in N.values(): assert not any(n['zh'][:2] in r for r in real), (n['zh'], 'real shop')
assert (D/'window_stack.gdshader').read_text() == make_shader.godot(), 'shader is stale: run make_shader.py'
r = shop_types.report(); assert not any(r[x] for x in ('census_left','osm_left','names_left','names_unknown','brands_left')), r
assert json.loads(shop_types.OUT.read_text()) == shop_types.TYPES, 'shop_types.json is stale'
s = (shop_types.ROOT/'project.godot').read_text(); assert '[importer_defaults]' in s and '"compress/mode": 2' in s
bad = [str(p) for p in (shop_types.ROOT/'assets/city').rglob('*.import') if 'compress/mode=0' in p.read_text() and 'importer="texture"' in p.read_text() and p.parent.name != 'ground']   # the ground maps hold codes, one per pixel: compression would change them
assert not bad, ('not compressed', bad)
assert (shop_types.ROOT/'docs/research/.gdignore').exists(), 'photos of real brands would be imported into the game'
print(f'{len(WIN)} windows, {sum(count(k) for k in WIN)} versions, the first 40 settings of each all different, {len(shop_types.TYPES)} shop types and the texture settings passed.')
