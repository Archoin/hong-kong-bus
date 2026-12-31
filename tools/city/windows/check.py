"""Checks for the layered windows and the list of shop types. Run after windows.py."""
import json, math, multiprocessing, sys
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
# the tall panels, and one shop over several places
import stores, panels, rooms
def words(st, who):        # speech bubbles and cards: inside one opening, and not over a face, meat or one another
    assert len(st.placed) >= 2, (who, 'nobody talks')
    for a, z, over in st.placed: assert z.l-1 <= a[0] and a[2] <= z.r+1 and z.t-1 <= a[1] and a[3] <= z.b+8, (who, 'words behind the wall', a, (z.l,z.t,z.r,z.b)); assert over < .06*(a[2]-a[0])*(a[3]-a[1]), (who, 'words over something', round(over), a)
assert set(rooms.ROOMS) == set(WIN), 'a design has no room'
for k in WIN: words(rooms.stage(k, 0, rooms.Box(rooms.TEST)), k)
assert set(panels.PANEL) == set(WIN), 'a design has no shop window panel'
for k in WIN:
    for v in range(count(k)):
        for g in range(3):
            for l in ('back','mid','front'): assert Image.open(OUT/f'{k}_{v}_p{g}_{l}.png').size == (800, 896), (k, v, g, l)
        if v == 0: j = [panels.tall(k, v, g) for g in range(3)]; assert len({x[3] for x in j}) == 3 and panels.tall(k, v, 0) == j[0], (k, 'panels repeat or change')
GAME = shop_types.ROOT/'assets/city/shops'      # blocks that the constructor has filled: tools/city/constructor/shops.py
for f in [*sorted(stores.OUT.glob('block_*.json')), *sorted((shop_types.ROOT/'tools/source/city/shops').glob('block_*.json'))]:
    if f.name.endswith('_views.json'): continue
    T = json.loads(f.read_text())['stores']; n = [s['n'] for t in T for s in t['sections']]; assert sorted(n) == list(range(len(n))), (f.name, 'a place is lost or used twice')
    for t in T:
        assert len({s['building'] for s in t['sections']}) == 1, (t['id'], 'one shop in two buildings')
        assert sum(s['name'] == 'name' for s in t['sections']) == any(s['kind'] == 'shopfronts' for s in t['sections']), (t['id'], 'one name for each shop')
        if not t['picked'] and not t.get('room'):
            q = [p['pic'].split('_p')[-1] if p['kind'] == 'tall' else p['pic'] for s in t['sections'] for p in s['panes']]; assert len(set(q)) == len(q), (t['id'], 'a joke comes twice')
            assert not any(s['sign'] for s in t['sections'][1:] if s['n']-1 in {x['n'] for x in t['sections']}), (t['id'], 'a hanging sign inside the shop')
        if t.get('title'):      # rule 23 of the constructor: one height and one board for each shop
            F = [s for s in t['sections'] if s['kind'] == 'shopfronts']; y = [s['corner'][1] for s in F]; B = t['title']['faces']; assert sum(b['what'] == 'title' for b in B) == 1, (t['id'], 'one title for each shop')
            if max(y)-min(y) <= 1.1: assert max(s['corner'][1]+s['h'] for s in F)-min(s['corner'][1]+s['h'] for s in F) < .02, (t['id'], 'fronts end at different heights'); assert max(b['corner'][1] for b in B)-min(b['corner'][1] for b in B) < .02, (t['id'], 'boards at different heights')
        if t.get('corner'):    # one room that faces the main street: every opening is a hole in its outer wall, and the boards stand inside
            c = t['corner']; w = c['walls']; assert sum(q['hole'] is not None for q in w) == len(t['sections']) and sum(q['back'] for q in w) == 1 and len(w) <= 12, (t['id'], 'walls of the corner room')
            assert all(math.dist(a['b'], b['a']) < .01 for a, b in zip(w, w[1:]+w[:1])), (t['id'], 'a gap in the walls of the corner room')
            area = sum(q['a'][0]*q['b'][1]-q['b'][0]*q['a'][1] for q in w); assert area > 0 and all((q['b'][0]-q['a'][0])*(r['b'][1]-r['a'][1])-(q['b'][1]-q['a'][1])*(r['b'][0]-r['a'][0]) > -.02 for q, r in zip(w, w[1:]+w[:1])), (t['id'], 'the corner room turns inwards')
            for z, l, r_ in ((c['depth'][1], *c['ends'][:2]), (c['depth'][0], *c['ends'][2:])):
                X = sorted(q['a'][0]+(q['b'][0]-q['a'][0])*(z-q['a'][1])/(q['b'][1]-q['a'][1]) for q in w if min(q['a'][1],q['b'][1]) < z < max(q['a'][1],q['b'][1])); assert X[0]-.01 <= l < r_ <= X[-1]+.01, (t['id'], 'a board sticks through the wall')
            assert t['sections'][c['front']]['name'] == 'name' or t['sections'][c['front']]['kind'] != 'shopfronts', (t['id'], 'the name hangs on the wrong side')
        elif t.get('room'):      # one room: every opening looks into the same drawing, at its own place in it
            P = [s['panes'][0] for s in t['sections']]; assert len({(p['pic'], *p['room'], *p['depth']) for p in P}) == 1 and all(len(s['panes']) == 1 for s in t['sections']), (t['id'], 'not one room')
            assert all(p['part'][0] >= 0 and p['part'][1] >= 0 and p['part'][0]+p['part'][2] <= 1 and p['part'][1]+p['part'][3] <= 1 for p in P), (t['id'], 'an opening outside the room')
            words(rooms.stage(t['design'], t['version'], rooms.Box(rooms.holes(t['sections']))), t['id'])
            for a, b, p, q in zip(t['sections'], t['sections'][1:], P, P[1:]):
                w, h = p['room']; assert abs((q['part'][0]-p['part'][0])*w-(a['w']-p['x']+stores.gap(a,b)+q['x'])) < .01 and abs((p['part'][1]+p['part'][3]-q['part'][1]-q['part'][3])*h-(b['corner'][1]+q['y']-a['corner'][1]-p['y'])) < .01, (t['id'], 'the room jumps between two openings')
        for s in t['sections']:
            for p in s['panes']:
                assert p['x'] >= 0 and p['x']+p['w'] <= s['w']+.001 and p['y'] >= 0 and p['y']+p['h'] <= s['h']+.001, (t['id'], 'glass outside its opening'); assert all(((GAME if p['pic'].startswith(('rooms/','windows/')) else OUT)/f"{p['pic']}_{l}.png").exists() for l in ('back','mid','front')), (t['id'], p['pic'], 'picture is missing')
                assert p['part'][2]*500 >= 200 or p['kind'] in ('wide','room'), (t['id'], 'the joke is cut off', p['part'])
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
assert (shop_types.ROOT/'assets/shaders/shop_room.gdshader').read_text() == make_shader.game(), 'the shader of the game is stale: run make_shader.py'
r = shop_types.report(); assert not any(r[x] for x in ('census_left','osm_left','names_left','names_unknown','brands_left')), r
assert json.loads(shop_types.OUT.read_text()) == shop_types.TYPES, 'shop_types.json is stale'
s = (shop_types.ROOT/'project.godot').read_text(); assert '[importer_defaults]' in s and '"compress/mode": 2' in s
bad = [str(p) for p in (shop_types.ROOT/'assets/city').rglob('*.import') if 'compress/mode=0' in p.read_text() and 'importer="texture"' in p.read_text() and p.parent.name != 'ground']   # the ground maps hold codes, one per pixel: compression would change them
assert not bad, ('not compressed', bad)
assert (shop_types.ROOT/'docs/research/.gdignore').exists(), 'photos of real brands would be imported into the game'
print(f'{len(WIN)} windows, {sum(count(k) for k in WIN)} versions, the first 40 settings of each all different, {len(shop_types.TYPES)} shop types and the texture settings passed.')
