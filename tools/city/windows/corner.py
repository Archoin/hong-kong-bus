"""Shops round a corner, as one real room. A trial for review: nothing here is in the game yet.

  python tools/city/windows/corner.py [block_1_3]      draws the rooms and writes captures/windows/stores/corners_<block>.json for corners.gd

rooms.py lays a room out flat along both walls and folds the picture round the corner. That is wrong in space: people face both streets at once.
Here the shop faces one way. The three pictures stand parallel to that front, one behind the other, and a window on the other street looks at the same three from the side.

The front (facing): the direction with the most metres of shop front. Directions within a tenth of each other count as equal; then the one in the middle of the shop wins.
The room (plan): the outer walls as they stand, a back wall parallel to the front, deep enough that every side window still looks into the room.
"""
import json, math, sys
import stores as S
from rooms import *
from rooms import U
BEND = 15      # degrees: walls that differ by less face the same way
SHARP = 60     # a side window turned further than this sees the pictures almost edge-on: no person or words are placed for it
def way(s): return math.degrees(math.atan2(s['normal'][0], s['normal'][2]))
def turn(a, b): return (way(b)-way(a)+180)%360-180
def is_corner(t): return any(abs(turn(a, b)) > BEND for a, b in zip(t['sections'], t['sections'][1:]))
def facing(t):
    secs, sets = t['sections'], []
    for s in secs:
        for g in sets:
            if abs(turn(g[0], s)) <= BEND: g.append(s); break
        else: sets.append([s])
    front = lambda g: sum(s['w'] for s in g if s['kind'] == 'shopfronts'); best = max(map(front, sets)); mid = (len(secs)-1)/2
    g = min((g for g in sets if front(g) >= best*.9), key=lambda g: (abs(sum(secs.index(s) for s in g)/len(g)-mid), -front(g)))
    return max(g, key=lambda s: s['w'])
class Room:
    """x along the front, z into the shop, y up from the lowest floor. All in metres."""
    def __init__(r, t):
        r.t, r.m = t, facing(t); secs = t['sections']; r.low = min(s['corner'][1] for s in secs); r.o = [r.m['corner'][0], r.low, r.m['corner'][2]]; r.R, r.N = r.m['right'], r.m['normal']
        r.ends = [(r.at(s, 0), r.at(s, s['w'])) for s in secs]; r.turns = [turn(r.m, s) for s in secs]; assert all(a <= b+1 for a, b in zip(r.turns, r.turns[1:])), (t['id'], 'the wall turns inwards')
        deep = max(z for e in r.ends for _, z in e); r.D = max(1.296, deep+.35); k = r.D/1.296; r.depth = [round(d*DEEP*k*1.296/(WIN[t['design']]['depth'][2]*DEEP), 3) for d in WIN[t['design']]['depth']]
        # the walls, seen from above, in the order one walks past them: straight on past the first and the last opening, then back to the back wall
        P = [q for e in r.ends for q in e]; P[0], P[-1] = r.on(r.ends[0][1], r.ends[0][0], r.turns[0]), r.on(r.ends[-1][0], r.ends[-1][1], r.turns[-1]); r.P = P
        r.x0, r.x1 = min(x for x, _ in P), max(x for x, _ in P)
    def at(r, s, u): d = [s['corner'][k]+s['right'][k]*u-r.o[k] for k in range(3)]; return sum(a*b for a, b in zip(d, r.R)), -sum(a*b for a, b in zip(d, r.N))
    def on(r, a, b, angle):
        l = math.dist(a, b); e = (b[0]-a[0])/l, (b[1]-a[1])/l
        k = .9 if abs(angle) <= BEND else (r.D-b[1])/max(e[1], .05); return b[0]+e[0]*k, b[1]+e[1]*k
    def walls(r):
        """Every wall from above, inside on the right hand: two ends, and the opening in it (from, to, top, bottom), or none."""
        o = []; H = holes(r.t['sections']); r.H = H
        for i, s in enumerate(r.t['sections']):
            a, b = r.ends[i]; side = (s['w']-H[i].w)/2
            if i == 0: a = r.P[0]
            if i == len(r.ends)-1: b = r.P[-1]
            l0 = math.dist(a, r.ends[i][0]); o.append((a, b, (l0+side, l0+side+H[i].w, H[i].y, H[i].top)))
            if i+1 < len(r.ends): o.append((b, r.ends[i+1][0], None))
        last, first = r.P[-1], r.P[0]
        if last[1] < r.D-.01: o.append((last, (last[0], r.D), None))
        o.append(((o[-1][1][0], r.D), (first[0], r.D), 'back'))
        if first[1] < r.D-.01: o.append(((first[0], r.D), first, None))
        return [w for w in o if math.dist(w[0], w[1]) > .01]
def _span(r, z, gap):
    """Where a picture standing z metres behind the front begins and ends: just inside the outer walls."""
    X = []
    for a, b, _ in r.walls():
        if min(a[1], b[1]) < z < max(a[1], b[1]): k = (z-a[1])/(b[1]-a[1]); X.append((a[0]+(b[0]-a[0])*k, gap if abs(b[0]-a[0]) > .01 else 0))
    X.sort(); return X[0][0]+X[0][1], X[-1][0]-X[-1][1]
Room.span = _span
class Stand(Box):
    """The three pictures, as wide as the whole room. b.h: where people and words may stand, for each opening."""
    def __init__(b, r):
        H = holes(r.t['sections']); y0, y1 = min(h.y for h in H), max(h.top for h in H); b.h, b.main, b.n = [], [], len(H); secs = r.t['sections']; z = r.depth[1]
        on = [i for i, a in enumerate(r.turns) if abs(a) <= BEND]; l, h_ = r.ends[on[0]][0][0], r.ends[on[-1]][1][0]; b.mid, b.front = r.span(z, .12), r.span(r.depth[0]+.03, .05)
        for h, e, a, s in zip(H, r.ends, r.turns, secs):
            if abs(a) <= BEND: side = (s['w']-h.w)/2; b.h.append(Hole(e[0][0]+side, h.y, h.w, h.h)); b.main.append(True)
            elif abs(a) <= SHARP:      # what somebody straight in front of the side window sees of the middle picture, next to what the front shows
                near = e[0] if a > 0 else e[1]; x = near[0]-math.tan(math.radians(a))*(z-near[1]); x0, x1 = (max(x, h_-.1), b.mid[1]-.04) if a > 0 else (b.mid[0]+.04, min(x, l+.1))
                if x1-x0 > .6: b.h.append(Hole(x0, h.y, x1-x0, h.h)); b.main.append(False)
        b.x0, b.w, b.y1 = r.x0, r.x1-r.x0, y1+.03; b.hh = b.y1-y0+.03; b.W, b.H = b.w*U, b.hh*U
class CornerStage(Stage):
    """Goods, cards and lamps close to the glass belong to the front. In a side window they would stick through the wall."""
    open = True
    def __init__(s, q, B):
        super().__init__(q, B); s.face = [z for z, m in zip(s.holes, B.main) if m]
        for z in s.z:
            if not any(f.l <= z.cx <= f.r for f in s.face): z.low.append((z.l-300, -1e4, z.r+300, 1e4))
    def middle(s): Z = [z for z in s.z if any(f.l <= z.cx <= f.r for f in s.face)]; return Z[len(Z)//2]
    def top(s, fn):
        for h in s.face: s.front.insert(0, fn(h))
def furnish_corner(t, name):
    r = Room(t); W_ = r.walls(); B = Stand(r); k = t['design']; q = make(k, t['version'])[1]; q.said = []; st = CornerStage(q, B); ROOMS[k](q, st); w = WIN[k]
    t['corner'] = dict(pic=name, o=r.o, right=r.R, normal=r.N, box=[B.x0, B.y1, B.w, B.hh], ends=[*B.mid, *B.front], depth=r.depth, sway=list(w['sway']), side=w['side'], front=t['sections'].index(r.m), turns=[round(a) for a in r.turns],
        walls=[dict(a=a, b=b, hole=h if isinstance(h, tuple) else None, back=h == 'back') for a, b, h in W_]); t['size'] = size(B); t['said'] = st.said[3]
    return jobs_of(st, B, name)
if __name__ == '__main__':
    b = next((a for a in sys.argv[1:]), 'block_1_3'); P = json.loads((ROOT/f'tools/source/city/shops/{b}.json').read_text()); T = [dict(t, n=i+1) for i, t in enumerate(P['stores']) if is_corner(t)]; (S.OUT/'corner').mkdir(exist_ok=True)
    for t in T: J = furnish_corner(t, f"stores/corner/{b}_{t['n']}"); draw_all(J, tuple(t['size']), 3); c = t['corner']; print(t['n'], t['design'], 'faces opening', c['front']+1, 'of', len(t['sections']), 'turns', c['turns'], 'depth', c['depth'], 'room %.1f m' % c['box'][2], t['said'])
    (S.OUT/f'corners_{b}.json').write_text(json.dumps(dict(block=b, stores=T), ensure_ascii=False))
