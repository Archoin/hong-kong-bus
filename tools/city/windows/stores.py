"""Decides which shop goes where: one shop, one design, over one or more shop fronts and street windows.

  python tools/city/windows/stores.py block_1_3        writes captures/windows/stores/block_1_3.json

A place is a shop front (it stands on the pavement) or a street window (it stands beside a flight of steps, too high to walk in).
Rules, all from the shape of the building:
  1 Places belong together when one starts where the last one ends: at most a pier between them. A corner may lie between them.
  2 A door to the flats, a hanging sign on the pier, a floor more than STEP higher or lower, or the next building ends a shop.
  3 A street window belongs to the shop beside it whose floor lies best below the sill. Street windows with no shop beside them make a shop of their own, without a name board.
  4 The size is dealt: one, two or three fronts. A narrow front looks for a partner first.
  5 The design is dealt after the count of real shops (window_need.json): big shops get the trades that need room, neighbours never get the same trade, and every trade comes up.
The constructor calls plan() for every block it puts in the game (tools/city/constructor/shops.py).
A block that is built again keeps its shops: kept() finds the places of each shop of the last build, and it goes on with its trade, pictures and title. Only what is new or gone is dealt again.
store_picks.json has the last word. It holds what a person chose: these places, this design. A pick may join any places of one building, and no other shop changes.
"""
import collections, json, math, random, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; OUT = ROOT/'captures/windows/stores'; PICKS = D/'store_picks.json'
sys.path[:0] = [str(D), str(ROOT/'tools/city/constructor')]
GAP, STEP, NEAR, WIDE = .95, .7, 25., 3.0       # metres: pier or corner between two places; floor step inside a shop; same trade no nearer than this; narrowest front for the wide picture
SEEN = 1.          # metres of height that all openings of one shop must share
ROOM = {'restaurant':3,'dimsum':3,'grocery':2,'fashion':2,'cafe':2,'dried_seafood':2,'herbs':2,'italian':2,'bar':2,'antiques':2,'wine':1.5,'bakery':1.5,'jewellery':1.5,'sushi':1.5,'burger':1.5,'noodle':1.2,'clinic':1.2}

# ---------------------------------------------------------------- what stands in one place
RISER, HEAD, SIDE, BAR = .42, .10, .07, .06
def tall_panes(w, h, x0=0., y0=0., side=SIDE, most=2.15):
    """Panes w x h filled with tall panels. The picture is as high as the pane; a narrow pane shows the middle of it."""
    n = max(1, math.ceil((w-2*side)/most)); p = (w-2*side-(n-1)*BAR)/n; full = h*500/560; o = []
    if p > full: p_, x = full, (w-n*full-(n-1)*BAR)/2
    else: p_, x = p, side
    for i in range(n): f = min(1, p_/full); o.append(dict(kind='tall', x=x0+x+i*(p_+BAR), y=y0, w=p_, h=h, room=[full,h], part=[(1-f)/2,0,f,1]))
    return o
def panes(kind, w, h, role, top=9.):
    """Glass of one place, in metres from its lower left corner. role: 'main' has the wide picture if there is room, 'side' has tall panels. top: the lower edge of an awning; what stands higher is hidden behind it."""
    if kind == 'street windows': return tall_panes(w, h-.12, 0, .06, .04)
    if role == 'main' and w >= WIDE:
        extra = w > 4.62; g = min(w-2*SIDE-BAR-1.0, 4.3) if extra else w-2*SIDE; hh = g*.56; roof = min(h-HEAD, top); y = max(.12, min(RISER+max(0, roof-RISER-hh)*.35, roof-hh))
        o = [dict(kind='wide', x=SIDE, y=y, w=g, h=hh, room=[g,hh], part=[0,0,1,1])]
        return o+(tall_panes(w-2*SIDE-g-BAR, hh, SIDE+g+BAR, y, 0., 9) if extra else [])
    return tall_panes(w, min(h-HEAD, top)-RISER, 0, RISER, most=2.15 if w >= WIDE else 9)      # a front below WIDE has one pane, with a pilaster on each side if it is wider than the picture
def roles(secs):
    """The widest front gets the wide picture. The next front gets tall panels, the third one the wide picture of the next version, so no joke comes twice."""
    f = sorted((s for s in secs if s['kind'] == 'shopfronts'), key=lambda s: (-round(s['w'],1), s['n'])); r = {}
    for i, s in enumerate(f): r[s['n']] = 'main' if i%2 == 0 and s['w'] >= WIDE else 'side'
    return [r.get(s['n'], 'side') for s in secs]
def furnish(store, count):
    """Fills in the pictures: design, version and, for a tall panel, which of the three jokes."""
    k, v = store['design'], store['version']; w = t = 0; store.setdefault('roll', store['sections'][0]['n']); first = (store['roll']+v)%3      # the page counts the same way
    for s, role in zip(store['sections'], roles(store['sections'])):
        s['role'] = role; s['panes'] = panes(s['kind'], s['w'], s['h'], role, s['awning']['corner'][1]-s['corner'][1] if 'awning' in s else 9.)
        for p in s['panes']:
            if p['kind'] == 'wide': p['pic'] = f'{k}_{(v+w)%count(k)}'; w += 1
            else: g = (first+t)%3; p['pic'] = f'{k}_{v if t < 3 else (v+1)%count(k)}_p{g}'; t += 1
        s['name'] = 'name' if s['kind'] == 'shopfronts' and s is main(store) else 'trade' if s['kind'] == 'shopfronts' else None
    return store
def main(store):
    f = [s for s in store['sections'] if s['kind'] == 'shopfronts']; return max(f, key=lambda s: (round(s['w'],1), -s['n'])) if f else None

# ---------------------------------------------------------------- places and which of them touch
def places(block):
    import to_game as G
    tiles = next(t for t in G.regions([block]) if any('block_%d_%d' % tuple(x) == block for x in t)); near, far = G.region(tiles); st = json.loads(G.STEPS.read_text())
    for b in near+far:
        if b['id'] in st: b['step'] = st[b['id']]
    grid, _ = G.M.ground(near+far); OUT.mkdir(parents=True, exist_ok=True); f, o = OUT/f'{block}_region.json', OUT/f'{block}_slots.json'; f.write_text(json.dumps(dict(buildings=near, far=far, ground=grid)))
    subprocess.run(['node', str(D/'slots.mjs'), str(f), str(o)], check=True); L = [q for q in json.loads(o.read_text()) if q['block'] == block]; f.unlink(); o.unlink()
    for q in L: q['corner'] = [round(q['corner'][0]+G.M.CX,3), q['corner'][1], round(q['corner'][2]+G.M.CZ,3)]
    return L
def xz(q, t=0.): return (q['corner'][0]+q['right'][0]*q['w']*t, q['corner'][2]+q['right'][2]*q['w']*t)
def gap(a, b): return math.dist(xz(a,1), xz(b,0))
def sections(L):
    """Shop fronts and street windows in the order you walk past them, with the name board and awning of each front. touch: may a shop go on from the place before?"""
    out = []
    for bid in dict.fromkeys(q['id'] for q in L):
        B = [q for q in L if q['id'] == bid]; P = [q for q in B if q['kind'] in ('shopfronts','street windows')]; signs = [q for q in B if q['kind'] == 'sign pier']
        nxt = {}
        for a in P:
            c = [(gap(a,b), j) for j, b in enumerate(P) if b is not a and gap(a,b) < GAP and abs(b['corner'][1]-a['corner'][1]) < 3]
            if c: nxt[P.index(a)] = min(c)[1]
        starts = [i for i in range(len(P)) if i not in nxt.values()]; order, seen = [], set()
        for i in starts+list(range(len(P))):
            new = True
            while i is not None and i not in seen: seen.add(i); order.append((P[i], new)); new = False; i = nxt.get(i)
        for q, new in order:
            s = dict(id=f"{bid[-9:-2]}.{len([1 for x in out if x['building'] == bid])}", building=bid, n=len(out), kind=q['kind'], corner=q['corner'], right=q['right'], normal=q['normal'], w=q['w'], h=q['h'])
            s['at'] = [round(v,2) for v in xz(q,.5)]
            for kind, key in (('shop name','board'),('awnings','awning')):
                m = [x for x in B if x['kind'] == kind and q['place'] in x['over'] and x['right'][0]*q['right'][0]+x['right'][2]*q['right'][2] > .95] if 'place' in q else [x for x in B if x['kind'] == kind and math.dist(xz(x,.5), xz(q,.5)) < 1.6 and x['right'][0]*q['right'][0]+x['right'][2]*q['right'][2] > .95 and 1.5 < x['corner'][1]-q['corner'][1] < 5] if q['kind'] == 'shopfronts' else []
                if m: x = min(m, key=lambda x: math.dist(xz(x,.5), xz(q,.5))); s[key] = {a: x[a] for a in ('corner','right','normal','w','h','over') if a in x}
            if 'place' in q: s['place'] = q['place']; s['faces'] = [{a: x[a] for a in ('corner','right','normal','w','h','over')} for x in B if x['kind'] == 'shop name' and q['place'] in x['over']]
            if not new:
                p = out[-1]; mid = [(a+b)/2 for a, b in zip(xz(p,1), xz(q,0))]
                sign = any(min(math.dist(mid, xz(g,t/8)) for t in range(9)) < .75 for g in signs); s['sign'] = sign; s['joined'] = True
                s['touch'] = not sign and (q['kind'] == 'street windows' or p['kind'] == 'street windows' or abs(q['corner'][1]-p['corner'][1]) <= STEP)
            else: s['sign'] = s['joined'] = s['touch'] = False
            out.append(s)
    return out
def suits(win, shop): d = win['corner'][1]-shop['corner'][1]; return abs(d-.9) if -.05 <= d <= 2.2 else None      # sill above the floor of the shop

# ---------------------------------------------------------------- shops
def group(S, block):
    """Rules 1 to 5."""
    r = random.Random(f'{block} stores'); shops, of = [], {}
    front = [s for s in S if s['kind'] == 'shopfronts']
    for s in front:
        p = S[s['n']-1] if s['n'] else None; want = of.get('left', 0)
        if want and s['touch'] and p and p['kind'] == 'shopfronts' and p['n'] == shops[-1][-1]['n']: shops[-1].append(s); of['left'] -= 1; continue
        shops.append([s]); k = r.random(); of['left'] = (0 if k < .15 else 1 if k < .65 else 2) if s['w'] < 2.6 else (0 if k < .42 else 1 if k < .84 else 2)
    where = {s['n']: g for g in shops for s in g}; alone = []
    for w in (s for s in S if s['kind'] == 'street windows'):
        c = []
        for d in (-1, 1):
            i = w['n']; steps = 0
            while 0 <= i+d < len(S) and S[max(i,i+d)]['touch'] and S[i+d]['kind'] == 'street windows' : i += d; steps += 1
            if 0 <= i+d < len(S) and S[max(i,i+d)]['touch'] and S[i+d]['n'] in where and (f := suits(w, S[i+d])) is not None: c.append((f+steps, S[i+d]['n']))
        if c: where[min(c)[1]].append(w)
        elif alone and alone[-1][-1]['n'] == w['n']-1 and w['touch'] and len(alone[-1]) < 3: alone[-1].append(w)
        else: alone.append([w])
    # rule 5: one counter has to be seen through every opening of a shop. On a steep street the shop ends where that stops being true
    lo = lambda s: s['corner'][1]+(RISER if s['kind'] == 'shopfronts' else .06); hi = lambda s: s['corner'][1]+s['h']-(HEAD if s['kind'] == 'shopfronts' else .06); out = []
    for g in (sorted(g, key=lambda s: s['n']) for g in shops+alone):
        out.append([])
        for s in g:
            if out[-1] and min(map(hi, out[-1]+[s]))-max(map(lo, out[-1]+[s])) < SEEN: out.append([])
            out[-1].append(s)
    return out
def picks(S, block):
    P = json.loads(PICKS.read_text()).get(block, []) if PICKS.exists() else []; o, had = [], set()
    for p in P:
        g = []
        for x, z in p['places']:
            s = min(S, key=lambda s: math.dist(s['at'], (x,z))); assert math.dist(s['at'], (x,z)) < 1.5, f'{PICKS.name}: {block} has no place at {x}, {z} any more'
            assert s['n'] not in had, f'{PICKS.name}: the place at {x}, {z} is in two picks'; had.add(s['n']); g.append(s)
        assert len({s['building'] for s in g}) == 1, f'{PICKS.name}: one shop cannot be in two buildings'; o.append((sorted(g, key=lambda s: s['n']), p['design'], p.get('version', 0)))
    return o, had
def kept(S, before, had):
    """The shops of the last build that still have a place: [(places, design, version, what to remember)]. A place is the same when it is in the same wall of the same building and has moved by less than half its width."""
    old = [(t, s) for t in before for s in t['sections']]; pairs = sorted((math.dist(s['at'], q['at']), i, q['n']) for i, (t, s) in enumerate(old) for q in S if q['building'] == s['building'] and q['kind'] == s['kind'] and q['n'] not in had and q['normal'][0]*s['normal'][0]+q['normal'][2]*s['normal'][2] > .95 and math.dist(s['at'], q['at']) < max(1.2, s['w']*.5))
    now, taken = {}, set()
    for d, i, n in pairs:
        if i not in now and n not in taken: now[i] = n; taken.add(n)
    out, i = [], 0
    for t in before:
        L = sorted((now[j], s.get('name') == 'name') for j, s in enumerate(t['sections'], i) if j in now); i += len(t['sections']); runs = []
        for n, first in L:
            if runs and runs[-1][-1][0] == n-1 and S[n]['touch']: runs[-1].append((n, first))
            else: runs.append([(n, first)])
        if not runs or t.get('picked'): continue
        g = max(runs, key=lambda r: (any(f for _, f in r), len(r))); g = [S[n] for n, _ in g]; old_t = t.get('title') or {}
        if ('title' in t) != any(s['kind'] == 'shopfronts' for s in g): continue      # a shop that lost its front, or got one
        out.append((g, t['design'], t['version'], dict(seed=t.get('seed') or t['id'].replace('.', ' '), roll=t.get('roll', t['sections'][0]['n']), way=old_t.get('way'), joke=t['zh'] if old_t.get('new') else None)))
    return out
def deal(groups, block, count, stay=()):
    """Rule 5. stay: shops that are there already."""
    need = json.loads((ROOT/'tools/source/city/window_need.json').read_text())['rows']; from windows import WIN, PART_OF
    parts = collections.Counter(PART_OF.get(k,k) for k in WIN); share = {k: max(1, (need.get(PART_OF.get(k,k)) or need.get(k) or {'windows':12})['windows'])/parts[PART_OF.get(k,k)] for k in WIN}
    r = random.Random(f'{block} trades'); size = lambda g: sum(s['w'] for s in g); mid = lambda g: [sum(s['at'][i] for s in g)/len(g) for i in (0,1)]
    total = sum(share.values()); left = {k: 1+(len(groups)+len(stay)-len(WIN))*share[k]/total-sum(q[1] == k for q in stay) for k in WIN}; done, used, out = [(q[1], mid(q[0])) for q in stay], {q[1:3] for q in stay}, []
    for g in sorted(groups, key=lambda g: -size(g)):
        z = size(g)/3.4; m = mid(g); c = {}
        for k in WIN:
            d = min((math.dist(m, q) for t, q in done if t == k), default=999); fit = math.exp(-abs(math.log(max(z,.5)/ROOM.get(k,1)))*.9)
            c[k] = (left[k]*fit+r.random()*.15)*(1 if d > NEAR else .02)-(99 if d < 9 else 0)
        k = max(c, key=c.get); left[k] -= 1; done.append((k, m)); v = next((v for v in r.sample(range(count(k)), count(k)) if (k,v) not in used), 0); used.add((k,v)); out.append((g, k, v))
    return out
def choose(block, S, before=()):
    """Which places make a shop, and its design and version. to_game.py asks this before the walls are built, so that a shop gets one height (rule 23 of the constructor)."""
    from windows import count
    fixed, had = picks(S, block)
    # the picks come last: they take their places out of the shops that were dealt, and every other shop stays as it was
    stay = kept(S, before, had); L = [(g,k,v,True,None) for g,k,v in fixed]+[(g,k,v,False,m) for g,k,v,m in stay]
    if stay:
        had |= {s['n'] for q in stay for s in q[0]}; rest = []
        for g in group(S, block):
            for s in g:
                if s['n'] in had: continue
                if rest and rest[-1][-1]['n'] == s['n']-1 and s['touch'] and s in g and rest[-1][-1] in g: rest[-1].append(s)
                else: rest.append([s])
        L += [(g,k,v,False,None) for g,k,v in deal(rest, block, count, stay)]
    else: L += [(r,k,v,False,None) for g,k,v in deal(group(S, block), block, count) if (r := [s for s in g if s['n'] not in had])]
    return sorted((([s['n'] for s in g], k, v, p, m) for g, k, v, p, m in L), key=lambda q: q[0])
def plan(block, slots=None, chosen=None):
    """slots: the places the constructor kept, in world metres. Without them the block is built here to find them. chosen: what choose() said before the shops had their heights."""
    from windows import count
    S = sections(slots or places(block)); L = [([S[n] for n in g], k, v, p, m) for g, k, v, p, m in chosen or choose(block, S)]
    shops = [furnish(dict(id=f'{block}.{i}', design=k, version=v, picked=p, sections=[dict(s) for s in g], **({'seed': m['seed'], 'roll': m['roll'], 'keep': m} if m else {'seed': f'{block} {i}'})), count) for i, (g,k,v,p,m) in enumerate(L)]
    assert sorted(s['n'] for t in shops for s in t['sections']) == list(range(len(S))), 'a place was lost or used twice'
    return dict(block=block, stores=shops)
if __name__ == '__main__':
    for block in sys.argv[1:] or ['block_1_3']:
        p = plan(block); (OUT/f'{block}.json').write_text(json.dumps(p, ensure_ascii=False)); T = p['stores']
        print(block, len(T), 'shops in', sum(len(t['sections']) for t in T), 'places;', dict(collections.Counter('+'.join(f"{sum(s['kind'] == k for s in t['sections'])}{n}" for k, n in (('shopfronts','F'),('street windows','W'))) for t in T)))
        print(len({t['design'] for t in T}), 'designs', dict(collections.Counter(t['design'] for t in T).most_common()))
        for t in T:
            pics = [q['pic'] for s in t['sections'] for q in s['panes']]
            j = [q.split('_p')[-1] if '_p' in q else q for q in pics]
            if len(set(j)) < len(j): print('a joke comes twice in', t['id'], pics)
