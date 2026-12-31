"""Shops round a corner, as one real room (owner, 2026-12-30). Called by tools/city/constructor/shops.py; shown by assets/shaders/shop_corner.gdshader.

rooms.py lays a room out flat along both walls and folds the picture round the corner. That is wrong in space: people face both streets at once.
So the shop faces one way. The three pictures stand parallel to that front, one behind the other, and a window on the other street looks at the same three from the side.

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
def is_corner(t):
    """A corner that sticks out into the street. A wall that turns inwards, or right round, keeps the flat room of rooms.py."""
    A = [turn(a, b) for a, b in zip(t['sections'], t['sections'][1:])]; return max(map(abs, A), default=0) > BEND and min(A) > -BEND and max(abs(turn(facing(t), s)) for s in t['sections']) < 135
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
        deep = max(z for e in r.ends for _, z in e); r.D = max(1.296, deep+.35); k = r.D/1.296; w = WIN[t['design']]['depth']; r.depth = [round(min(d/w[2]*1.296*k, most), 3) for d, most in zip(w, (.25, 1.5, r.D))]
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
        on = [i for i, a in enumerate(r.turns) if abs(a) <= BEND]; l, h_ = r.ends[on[0]][0][0], r.ends[on[-1]][1][0]; b.mid, b.front = r.span(z, .12), r.span(r.depth[0], .05)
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
    for i, s in enumerate(t['sections']):
        f = s['kind'] == 'shopfronts'; h = r.H[i]; s['panes'] = [dict(kind='room', pic=name, x=S.SIDE if f else .04, y=S.RISER if f else .06, w=h.w, h=h.h, room=[B.w,B.hh], part=[0,0,h.w,h.h], depth=r.depth)]
        s['name'] = 'name' if s is r.m else 'trade' if f else None      # the name hangs over the side the shop faces
    t['room'] = True; return jobs_of(st, B, name)
def from_afar(c, s, size, art):
    """What somebody straight in front of an opening sees, as a flat picture for far away. The same room as in shop_corner.gdshader, without glass, shadows and the edges of the boards."""
    import numpy as np
    from PIL import Image
    n = 3; W_, H_ = size[0]*n, size[1]*n; p = s['panes'][0]; X, Y, w, h = *c['box'][:2], *c['box'][2:]; dot = lambda a, b: sum(x*y for x, y in zip(a, b))
    at = [s['corner'][k]+s['right'][k]*p['x']-c['o'][k] for k in range(3)]; u, v = np.meshgrid((np.arange(W_)+.5)/W_*p['w'], (np.arange(H_)+.5)/H_*p['h'])
    ox, oz, oy = dot(at, c['right'])+dot(s['right'], c['right'])*u, -dot(at, c['normal'])-dot(s['right'], c['normal'])*u, Y-(at[1]+p['y']+p['h'])+v; far = 6.
    a, b = (u-p['w']/2)/far, (v-p['h']/2)/far; dx, dz, dy = dot(s['right'], c['right'])*a-dot(s['normal'], c['right']), -dot(s['right'], c['normal'])*a+dot(s['normal'], c['normal']), b
    t = np.full(u.shape, 1e4); hit = np.full(u.shape, -1); along = np.zeros(u.shape)
    for i, q in enumerate(c['walls']):
        (ax, az), e = q['a'], np.subtract(q['b'], q['a']); e = e/math.hypot(*e); f = dx*-e[1]+dz*e[0]; k = ((ax-ox)*-e[1]+(az-oz)*e[0])/np.where(f < -1e-5, f, -1e-5); ok = (f < -1e-5) & (k > 1e-6) & (k < t); t = np.where(ok, k, t); hit = np.where(ok, i, hit); along = np.where(ok, (ox+dx*k-ax)*e[0]+(oz+dz*k-az)*e[1], along)
    up = (np.where(dy > 0, h, 0)-oy)/np.where(abs(dy) < 1e-5, 1e-5, dy); flat = up < t; t = np.minimum(t, up); qx, qy, qz = ox+dx*t, oy+dy*t, oz+dz*t
    side = np.array([int(c['side'][i:i+2], 16) for i in (1,3,5)]); rgb = side*(np.where(flat, np.where(dy < 0, 1.15, .55), .82)*(1-.3*np.clip(qz/c['depth'][2], 0, 1)))[..., None]
    def look(l, x, y):
        im = Image.open(art/f"{c['pic']}_{l}.png").convert('RGBA'); im = np.asarray(im.resize((round(w*size[0]/p['w']*n), round(h*size[1]/p['h']*n)), Image.LANCZOS), float); return im[np.clip((y/h*im.shape[0]).astype(int), 0, im.shape[0]-1), np.clip(((x-X)/w*im.shape[1]).astype(int), 0, im.shape[1]-1)]
    back, blind = (np.isin(hit, [i for i, q in enumerate(c['walls']) if f(q)]) & ~flat for f in (lambda q: q['back'], lambda q: not q['back'] and not q['hole']))
    over = np.where(qx > X+w/2, X+c['depth'][2]-qz, X+w-(c['depth'][2]-qz)); rgb = np.where(back[..., None], look('back', qx, qy)[..., :3], np.where(blind[..., None], look('back', over, qy)[..., :3]*.8, rgb))
    for i, q in enumerate(c['walls']):
        if q['hole']: l, r_, lo, hi = q['hole']; rgb[(hit == i) & ~flat & (along > l) & (along < r_) & (Y-qy > lo) & (Y-qy < hi)] = 52, 60, 68
    for l, d, (x0, x1) in (('mid', c['depth'][1], c['ends'][:2]), ('front', c['depth'][0], c['ends'][2:])):
        for sign in (1, -1):
            k = (d-oz)/np.where(dz*sign > .004, dz, .004*sign); on = (dz*sign > .004) & (k > 0) & (k < t); x, y = ox+dx*k, oy+dy*k; on &= (x > x0) & (x < x1) & (y > 0) & (y < h); g = look(l, np.where(on, x, 0), np.where(on, y, 0)); al = (g[..., 3]/255*on)[..., None]; rgb = rgb*(1-al)+g[..., :3]*(1 if sign > 0 else .8)*al
    return Image.fromarray(np.clip(rgb, 0, 255).astype('uint8')).resize(size, Image.BOX)
