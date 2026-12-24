"""Hangs signs along a street the way Hong Kong streets grew: crowded, but each sign fights to be seen.

  python tools/city/neon/layout.py --seed 4            one street
  python tools/city/neon/layout.py --search 60         try 60 and keep the one closest to the photos

The rules come from three dated views of one corner of Portland Street (2006, 2007, 2008):
  1 Signs grow in clumps. One steel frame carries three to seven boards, then there is a bare stretch.
  2 In a clump the boards almost touch, but their ends never line up: each owner pushed as far out as they dared.
  3 Wide boards from both sides pass the middle of the road. Nothing keeps to its own half.
  4 Tall columns hang further out than the boards, often two together, so they show between and behind them.
  5 Small panels hang low over the pavement, big ones high. Lightboxes win below, neon wins above.
  6 One business hangs the same sign two or three times along the street.
  7 Some signs are dark, and some frames are empty.
Limits we add for the game: 5.8 m clear over the road for the bus, 2.8 m over the pavement, no sign inside another.
"""
import argparse, json, random
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import density as D
from density import ROOT
OUT = ROOT/'captures/neon_kit'

def stock(): return [r for f in ('signs','lights','more') if (OUT/f'{f}.json').exists() for r in json.loads((OUT/f'{f}.json').read_text())]
def street(seed, rows, half=6.6, pave=2.6, start=5.0, length=100.0):
    rng = random.Random(seed); out = []; solid = []
    hang = [r for r in rows if r['mount'] in ('blade','open')]; low = [r for r in rows if r['mount']=='low']; wall = [r for r in rows if r['mount']=='wall']
    tall = [r for r in hang if r['h'] > 1.6*r['w'] and r['h'] > 3]; wide = [r for r in hang if r not in tall and r['cat'] != 'pawn'] + [r for r in hang if r['cat']=='pawn']
    used = {}
    def pick(pool, side, z, high, maxw=9, maxh=9):
        near = [r for r in pool if r['mount'] != 'low' and any(s==side and 4 < q-z < 22 for s,q in used.get(r['id'],[]))]
        ago = lambda r: min((abs(q-z) for k,v in used.items() if k[:3]==r['id'][:3] for _,q in v), default=99)      # distance to the last sign of the same design
        fits = lambda L: [r for r in L if r['w'] <= maxw and r['h'] <= maxh]
        if fits(near) and rng.random() < .16: return rng.choice(fits(near))                       # rule 6
        fresh = fits(pool)
        if not fresh: return None
        far = sorted(fresh, key=lambda r: -min(ago(r),45)+rng.random()*6); fresh = far[:max(4,len(far)//3)]
        neon = [r for r in fresh if r['id'][0]=='N']; lit = [r for r in fresh if r['id'][0]=='L']
        return rng.choice(neon if neon and (not lit or rng.random() < high) else lit)
    def put(r, side, gap, y, z, kind='sign'):
        x = side*(half-gap-r['w']/2); b = (x-r['w']/2-.08, x+r['w']/2+.08, y-r['h']/2-.03, y+r['h']/2+.03, z-.24, z+.24)
        if any(b[0]<c[1] and c[0]<b[1] and b[2]<c[3] and c[2]<b[3] and b[4]<c[5] and c[4]<b[5] for c in solid): return False
        if abs(x-side*r['w']/2) > half-.7 : return False                                          # keep off the opposite wall
        over_road = half-gap-r['w'] < half-pave; 
        if y-r['h']/2 < (5.8 if over_road else 2.8)-.001: return False
        state = 'empty' if kind=='sign' and rng.random() < .035 else 'dark' if rng.random() < .075 else 'on'      # rule 7
        solid.append(b); used.setdefault(r['id'],[]).append((side,z)); out.append(dict(id=r['id'],w=r['w'],h=r['h'],x=round(x,3),y=round(y,3),z=round(z,3),side=side,gap=round(gap,3),mount=r['mount'],state=state)); return True
    for side in (-1, 1):
        z = start-rng.uniform(0,3)
        while z > start-length:
            kind = rng.choices(('clump','columns','bare'),(.66,.24,.10))[0]
            # small panels over the pavement
            y = rng.uniform(2.85,3.3)
            for _ in range(rng.choice((0,0,1,1,2))):
                r = pick(low, side, z, 0, maxw=pave-.25)
                if r and put(r, side, rng.uniform(.1, max(.12,pave-.1-r['w'])), y+r['h']/2, z+rng.uniform(-.5,.5)): y += r['h']+rng.uniform(.05,.3)
            if kind == 'clump':                                                                   # rules 1, 2, 3
                y = 5.8+abs(rng.gauss(0,.35)); top = rng.triangular(9,20,14)
                while y < top:
                    r = pick(wide, side, z, .45 if y < 7.5 else .65 if y < 11 else .8)
                    for _ in range(8):
                        gap = rng.triangular(.25,3.4,1.0)
                        if put(r, side, gap, y+r['h']/2, z+rng.uniform(-.35,.35)): y += r['h']+rng.triangular(.05,.55,.1); break
                    else: y += .4
            elif kind == 'columns':                                                               # rule 4
                gap = rng.uniform(1.2,3.6); y = rng.uniform(6.2,9.5)
                for _ in range(rng.choice((1,2,2))):
                    r = pick(tall, side, z, .7)
                    if gap+r['w'] < half*1.35 and put(r, side, gap, y+r['h']/2+rng.uniform(-.4,1.2), z+rng.uniform(-.2,.2)): gap += r['w']+rng.uniform(.15,.5)
            z -= rng.triangular(1.7,5.2,2.6) if kind != 'bare' else rng.uniform(3,6)
        z = start
        while z > start-length:                                                                   # shop fascias, flat on the wall
            r = rng.choice(wall); L = max(r['w']+rng.uniform(.1,1.2), 3.4)
            out.append(dict(id=r['id'],w=r['w'],h=r['h'],x=side*(half-.12),y=round(3.0+r['h']/2+rng.uniform(0,.35),3),z=round(z-L/2,3),side=side,gap=0,mount='wall',state='on' if rng.random() > .1 else 'dark')); z -= L
        z = start-rng.uniform(2,8)
        while z > start-length:                                                                   # boxes standing on the pavement edge
            r = rng.choice([q for q in low if q['cat']=='price' and q['h'] >= 1.5]); out.append(dict(id=r['id'],w=r['w'],h=r['h'],x=round(side*(half-pave+rng.uniform(.6,1.7)),3),y=round(r['h']/2+.3,3),z=round(z,3),side=side,gap=0,mount='stand',state='on')); z -= rng.triangular(6,40,16)
    return out
def outlines(signs): return [D.corners(s['x'],s['y'],s['z'],s['w'],s['h']) for s in signs if s['mount'] not in ('wall','stand')]
def views(signs, half=6.6):
    """The photo's viewpoint, repeated every 9 m down the street."""
    o = outlines(signs); out = []
    for dz in (0,-9,-18,-27,-36):
        v = dict(D.VIEW); v['eye'] = (v['eye'][0],v['eye'][1],v['eye'][2]+dz); v['target'] = (v['target'][0],v['target'][1],v['target'][2]+dz); out.append(D.see(o, v))
    return out
KEYS = ('cover','middle','overlap','big','hole','spread','gap')
def score(signs):
    ph = list(D.photos().values()); vs = views(signs); t = 0
    for n, v in enumerate(vs):
        for k in KEYS:
            lo, hi = sorted(p[k] for p in ph); m = (hi-lo)/2+.12*hi+.01; x = v[k] or 0; t += max(0, abs(x-(lo+hi)/2)/m-1)*(2 if n == 0 else 1)
    return t, vs
def job(a): s = street(a, stock()); return score(s)[0], a
if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--seed', type=int); p.add_argument('--search', type=int, default=0); a = p.parse_args(); seed = a.seed if a.seed is not None else 1
    if a.search:
        with ProcessPoolExecutor(8) as pool: best = sorted(pool.map(job, range(a.search))); seed = best[0][1]; print('best seeds', [(b, round(c,2)) for c,b in best[:5]], 'worst', round(best[-1][0],2))
    s = street(seed, stock()); (OUT/'layout.json').write_text(json.dumps(dict(seed=seed,signs=s), ensure_ascii=False)); t, vs = score(s)
    print('photo', *D.photos().values(), sep='\n  '); print('first try\n ', D.see(D.first_try())); print('seed', seed, 'score', round(t,2), *vs, sep='\n  ')
    n = [q for q in s if q['mount'] not in ('wall','stand')]; print(len(n), 'hanging,', sum(q['id'][0]=='N' for q in n), 'neon,', sum(q['state']=='dark' for q in n), 'dark,', sum(q['state']=='empty' for q in n), 'empty,', len({q['id'] for q in n}), 'different;', len(s)-len(n), 'on walls and pavement')
