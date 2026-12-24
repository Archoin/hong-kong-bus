"""Hangs signs along a street the way Hong Kong streets grew: crowded, but each sign fights to be seen.

  python tools/city/neon/layout.py portland --seed 4       one street
  python tools/city/neon/layout.py nathan --search 60      try 60 and keep the one closest to the photos

Shops come first. Each has one board over its door, and the boards never touch: between two shops there is
a pillar or the stairs to the flats. Signs that stick out are fixed there, never in front of a shop's own board.
Rules seen in dated photos of Portland Street (2006, 2007, 2008):
  1 Signs grow in clumps. One steel frame carries several boards, then there is a bare stretch.
  2 In a clump the boards almost touch, but their ends never line up.
  3 Wide boards from both sides pass the middle of a narrow road. Nothing keeps to its own half.
  4 Tall columns hang further out than the boards, so they show between and behind them.
  5 Small panels hang low over the pavement, big ones high. Lightboxes win below, neon wins above.
  6 One business hangs the same sign more than once.   7 Some signs are dark, and some frames are empty.
Nathan Road (2007, 2009) differs: fewer and much bigger signs, more tall columns, sky left open in the middle.
Limits we add for the game: 5.8 m clear over the road for the bus, 2.8 m over the pavement, no sign inside another.
Street widths are measured from OpenStreetMap buildings: 16.1 m and 30.5 m, wall to wall.
"""
import argparse, json, random
from concurrent.futures import ProcessPoolExecutor
import density as D
from density import ROOT
from lightbox import depth
OUT = ROOT/'captures/neon_kit'
STREETS = {
 'portland': dict(half=8.05, pave=3.1, length=100, fascia=(.70,.95), pillar=(.95,1.15), stairs=.4, clump=.93, columns=.62, low=(0,0,1,1,2), top=(10,21,15), reach=(.3,5.0,2.0), out=(1.8,5.2), size=(1.0,1.25), big=0, box=(6,40,16), neon=(.45,.65,.8)),
 'nathan':   dict(half=15.25, pave=4.6, length=150, fascia=(1.05,1.5), pillar=(1.0,1.5), stairs=.25, clump=.46, columns=.36, low=(0,0,0,1), top=(9,25,17), reach=(.5,6.5,2.2), out=(1.2,6.5), size=(1.25,1.9), big=.5, box=(15,60,30), neon=(.5,.7,.85))}

def stock(): return [r for f in ('signs','lights','road','more') if (OUT/f'{f}.json').exists() for r in json.loads((OUT/f'{f}.json').read_text())]
def neon(r): return 'side' not in r
def thicken(out, slots, by):
    """Gives each lightbox its real depth without moving the layout. A deep box slides a little between its two
    shops if it would touch a neighbour. If there is no room at all it gets thinner, down to .26 m."""
    hang = [q for q in out if q['mount'] not in ('wall','stand')]; full = 0; boxes = [q for q in out if q['mount'] != 'wall' and not neon(by[q['id']])]
    for q in boxes: q['d'] = .24 if q['mount'] != 'stand' else depth(q['w'], q['h'])
    for q in sorted((q for q in boxes if q['mount'] != 'stand'), key=lambda q: -q['w']*q['h']):
        s = min((s for s in slots if s['side']==q['side']), key=lambda s: abs(s['z']-q['z'])); want = depth(q['w'], q['h']); z0 = q['z']
        near = [o for o in hang if o is not q and abs(o['x']-q['x']) < (o['w']+q['w'])/2 and abs(o['y']-q['y']) < (o['h']+q['h'])/2]
        for d in [want]+[x/100 for x in range(int(want*100), 23, -2)]:
            room = s['w']/2-d/2-.01; spots = [round(z0+i*.02*j,3) for i in range(30) for j in (1,-1)] if room > 0 else []
            z = next((z for z in spots if abs(z-s['z']) <= room and all(abs(o['z']-z) >= (d+o.get('d',.26))/2+.05 for o in near)), None)
            if z is not None: q['d'], q['z'] = d, z; full += d >= want-.03; break
    return full, len(boxes)
def street(name, seed, rows, start=6.0):
    C = STREETS[name]; half, pave, end = C['half'], C['pave'], start-C['length']; rng = random.Random(f'{name}/{seed}'); out, shops, slots, solid, used = [], [], [], [], {}
    hang = [r for r in rows if r['mount'] in ('blade','open')]; low = [r for r in rows if r['mount']=='low']; wall = [r for r in rows if r['mount']=='wall']; road = [r for r in hang if r['id'][0]=='R']; hang = [r for r in hang if r['id'][0]!='R']
    istall = lambda r: r['h'] > 1.6*r['w'] and r['h'] > 3
    def pick(pool, side, z, high):
        near = [r for r in pool if r['mount'] != 'low' and any(s==side and 4 < q-z < 22 for s,q in used.get(r['id'],[]))]
        if near and rng.random() < .16: return rng.choice(near)                                   # rule 6
        ago = lambda r: min((abs(q-z) for k,v in used.items() if k[:3]==r['id'][:3] for _,q in v), default=99)
        far = sorted(pool, key=lambda r: -min(ago(r),45)+rng.random()*6)[:max(4,len(pool)//3)]
        a, b = [r for r in far if neon(r)], [r for r in far if not neon(r)]; return rng.choice(a if a and (not b or rng.random() < high) else b)
    def put(r, side, gap, base, z, k=1.):
        w, h = r['w']*k, r['h']*k; x = side*(half-gap-w/2); y = base+h/2; b = (x-w/2-.08, x+w/2+.08, y-h/2-.03, y+h/2+.03, z-.22, z+.22)
        if any(b[0]<c[1] and c[0]<b[1] and b[2]<c[3] and c[2]<b[3] and b[4]<c[5] and c[4]<b[5] for c in solid): return 0
        if gap+w > min(2*half-.8, 11.5) or base < (5.8 if gap+w > pave else 2.8): return 0
        state = 'empty' if r['mount'] != 'low' and rng.random() < .035 else 'dark' if rng.random() < .075 else 'on'      # rule 7
        solid.append(b); used.setdefault(r['id'],[]).append((side,z)); out.append(dict(id=r['id'],w=round(w,3),h=round(h,3),k=round(k,3),x=round(x,3),y=round(y,3),z=round(z,3),side=side,gap=round(gap,3),mount=r['mount'],state=state)); return h
    for side in (-1, 1):
        z = start+rng.uniform(0,3); mine = []; last = []
        while z > end:                                                                            # shops, pillars and stairs
            g = 1.7 if rng.random() < C['stairs'] else rng.uniform(*C['pillar']); mine.append((z-g/2, g)); z -= g
            r = rng.choice([q for q in wall if q['id'][:3] not in last]); last = (last+[r['id'][:3]])[-4:]; k = rng.uniform(*C['fascia']); w, h = r['w']*k, r['h']*k
            shops.append(dict(side=side,z0=round(z,3),z1=round(z-w,3)))
            out.append(dict(id=r['id'],w=round(w,3),h=round(h,3),k=round(k,3),x=round(side*(half-.12),3),y=round(3.0+h/2+rng.uniform(0,.3),3),z=round(z-w/2,3),side=side,gap=0,mount='wall',state='on' if rng.random() > .1 else 'dark')); z -= w
        slots += [dict(side=side,z=round(a,3),w=round(b,3),stairs=b == 1.7) for a,b in mine]
        for zc, g in mine:
            a = g/2-.17; near, far = zc+a, zc-a; two = 2*a > .45                                  # room for two rows of signs, one behind the other
            y = rng.uniform(2.85,3.3); reach = 0
            for _ in range(rng.choice(C['low'])):                                                 # rule 5
                r = rng.choice([pick(low, side, zc, 0)]); gap = rng.uniform(.1,.5)
                if gap+r['w'] < pave: y += put(r, side, gap, y, near if two else zc)+rng.uniform(.05,.3)
            did = False
            if rng.random() < C['clump']:                                                         # rules 1, 2, 3
                did = True; y = 5.8+abs(rng.gauss(0,.4)); top = rng.triangular(*C['top'])
                while y < top:
                    big = road and rng.random() < C['big']; pool = [r for r in (road if big else hang) if not istall(r)]
                    r = pick(pool, side, zc, C['neon'][0 if y < 7.5 else 1 if y < 11 else 2]); k = 1 if big else rng.uniform(*C['size'])
                    for _ in range(8):
                        h = put(r, side, rng.triangular(*C['reach']), y, near if two else zc+rng.uniform(-a,a), k)
                        if h: y += h+rng.triangular(.05,.55,.1); break
                    else: y += .4
            if rng.random() < C['columns'] and (two or not did):                                  # rule 4
                gap = rng.uniform(*C['out']); y = rng.uniform(6.0,10.0)
                for _ in range(rng.choice((1,2,2))):
                    big = road and rng.random() < C['big']; r = pick([q for q in (road if big else hang) if istall(q)], side, zc, .75); k = 1 if big else rng.uniform(*C['size'])
                    if put(r, side, gap, max(5.8, y+rng.uniform(-.4,1.4)), far if two else zc, k): gap += r['w']*k+rng.uniform(.15,.5)
        z = start-rng.uniform(2,8)
        while z > end:                                                                            # boxes standing at the pavement edge, by the stairs
            r = rng.choice([q for q in low if q['cat']=='price' and q['h'] >= 1.5]); free = [s['z'] for s in slots if s['side']==side and s['stairs'] and s['z'] <= z]
            if not free: break
            zc = max(free)
            out.append(dict(id=r['id'],w=r['w'],h=r['h'],k=1,x=round(side*(half-pave+rng.uniform(.7,1.8)),3),y=round(r['h']/2+.3,3),z=zc,side=side,gap=0,mount='stand',state='on')); z = zc-rng.triangular(*C['box'])
    thicken(out, slots, {r['id']: r for r in rows}); return dict(street=name, seed=seed, half=half, pave=pave, length=C['length'], shops=shops, slots=slots, signs=out)
def hanging(lay): return [q for q in lay['signs'] if q['mount'] not in ('wall','stand')]
def outlines(lay): return [D.corners(s['x'],s['y'],s['z'],s['w'],s['h']) for s in hanging(lay)]
def views(lay):
    """The photo's viewpoint, repeated every 9 m down the street."""
    o = outlines(lay); out = []; V = D.VIEWS[lay['street']]
    for dz in (0,-9,-18,-27,-36):
        v = dict(V); v['eye'] = (*V['eye'][:2],V['eye'][2]+dz); v['target'] = (*V['target'][:2],V['target'][2]+dz); out.append(D.see(o, v))
    return out
KEYS = ('cover','middle','overlap','big','hole','spread','gap')
def score(lay):
    ph = list(D.photos(lay['street']).values()); vs = views(lay); t = 0
    for n, v in enumerate(vs):
        for k in KEYS:
            lo, hi = sorted(p[k] for p in ph); m = (hi-lo)/2+.12*hi+.01; x = v[k] or 0; t += max(0, abs(x-(lo+hi)/2)/m-1)*(2 if n == 0 else 1)
    return t, vs
def job(a): return score(street(*a, stock()))[0], a[1]
if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('street', choices=STREETS); p.add_argument('--seed', type=int, default=1); p.add_argument('--search', type=int, default=0); a = p.parse_args(); seed = a.seed
    if a.search:
        with ProcessPoolExecutor(6) as pool: best = sorted(pool.map(job, [(a.street,i) for i in range(a.search)])); seed = best[0][1]; print('best seeds', [(b, round(float(c),2)) for c,b in best[:5]], 'worst', round(float(best[-1][0]),2))
    lay = street(a.street, seed, stock()); (OUT/f'layout_{a.street}.json').write_text(json.dumps(lay, ensure_ascii=False)); t, vs = score(lay); h = hanging(lay)
    print('photos', *D.photos(a.street).values(), sep='\n  '); print('seed', seed, 'score', round(float(t),2), *vs, sep='\n  ')
    by = {r['id']: r for r in stock()}; print(len(h), 'hanging,', sum(neon(by[q['id']]) for q in h), 'neon,', sum(q['state']=='dark' for q in h), 'dark,', sum(q['state']=='empty' for q in h), 'empty,', len(lay['shops']), 'shops,', sum(s['stairs'] for s in lay['slots']), 'stairs')
