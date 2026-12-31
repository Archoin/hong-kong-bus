#!/usr/bin/env python3
"""How many signs hang on 10 m of shop front, read from street photos.

  .venv-city/bin/python tools/city/neon/street_density.py [--write]        --write puts the numbers into tools/city/constructor/sign_density.json

docs/research/sign_layout/street_photos.json holds the signs marked on each photo. For a photo that shows the street as a tunnel of signs, the constructor hangs signs on that very block,
a camera looks at them from where the photographer stood, and the density is the one whose picture has as many signs, and as much of the picture under signs, as the photo (density.py is the ruler).
SEEDS rolls of the dice give the spread. A photo with a handful of signs is counted: signs over metres of front.
"""
import json, math, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; sys.path[:0] = [str(D), str(ROOT/'tools/city/constructor')]
import density as R
PHOTOS, SEEDS, STEPS = ROOT/'docs/research/sign_layout/street_photos.json', 6, [round(.1*1.12**i, 3) for i in range(43)]

def camera(p, ground):
    """The picture of a box of points: shares of the picture. The camera looks along the street and the picture is shifted to where the photo has its vanishing point."""
    e, t = np.array(p['eye'], float), np.array(p['to'], float); f = (t-e)/np.linalg.norm(t-e); r = np.array([-f[1], f[0]]); y0 = ground+p['high']; tall = p['wide']*p['size'][1]/p['size'][0]
    def see(pts):
        out = []
        for x, y, z in pts:
            q = np.array([x, z])-e; d = q@f
            if d < 4: return None
            out.append((p['vanish']+q@r/d/p['wide'], p['horizon']-(y-y0)/d/tall))
        a = np.array(out); return [*a.min(0), *a.max(0)]
    return see
def ruler(boxes, p):
    side = lambda b: p['sides'] == 'both' or ((b[0]+b[2])/2 < p['vanish']) == (p['sides'] == 'left')
    B = [[max(0,b[0]), max(0,b[1]), min(1,b[2]), min(1,b[3])] for b in boxes if side(b)]; B = [[b[0]*1200, b[1]*900, b[2]*1200, b[3]*900] for b in B if b[2]-b[0] > .02 and b[3]-b[1] > .005]
    m = R.measure(R.visible(B, (1200, 900)), (1200, 900), 900) if B else dict(signs=0, cover=0.); return m['signs'], m['cover']
def match(p, every, ground):
    """The density at which signs and cover come closest to the photo, both on a scale of ratios."""
    want = ruler(p['boxes'], p); see = camera(p, ground); mine = [s for s in every if s['street'] == p['street']]; best = []
    f = lambda a, b: math.log((a+1)/(b+1)) if a > 1 or b > 1 else 0
    near = sorted((s for s in mine), key=lambda s: math.dist(s['at'][0], p['eye'])); V = [(s['from'], see([(x, y, z) for x, z in s['at'] for y in s['y']])) for s in near]
    for d in STEPS:
        got = ruler([b for a, b in V if b and a < d], p); best.append((f(got[0], want[0])**2+math.log((got[1]+.01)/(want[1]+.01))**2, d, got))
    c, d, got = min(best); return d, got, want
def main():
    import to_game as G
    J = json.loads(PHOTOS.read_text()); P = [p for p in J['photos'] if 'boxes' in p]; found = {}
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(6) as pool:
        for block in dict.fromkeys(p['block'] for p in P):
            f, _ = G.prepare(G.regions([block])[0], Path(t), signs=1.); mid = G.M.CX, G.M.CZ
            list(pool.map(lambda s: subprocess.run(['node', str(ROOT/'tools/city/constructor/export.mjs'), str(f), t, str(s)], check=True), range(1, SEEDS+1)))
            E = [json.loads((Path(t)/f'hung{s}.json').read_text())['every'] for s in range(1, SEEDS+1)]
            for q in E:
                for s in q: s['at'] = [[x+mid[0], z+mid[1]] for x, z in s['at']]
            from ground_facts import GroundFacts
            for p in (p for p in P if p['block'] == block):
                y = float(GroundFacts().height([p['eye'][0]], [p['eye'][1]])[0]); r = [match(p, q, y) for q in E]; d = sorted(x[0] for x in r); m = math.exp(sum(map(math.log, d))/len(d))
                found.setdefault(p['street'], []).append((m, dict(photo=p['title'], url=p['url'], date=p['date'], signs=round(m, 2), low=d[0], high=d[-1], seen=dict(signs=r[0][2][0], cover=round(r[0][2][1], 3)), built=[dict(signs=x[1][0], cover=round(x[1][1], 3)) for x in r], how='picture matched')))
    for p in (p for p in J['photos'] if 'count' in p): m = p['count']/p['front']*10; found.setdefault(p['street'], []).append((m, dict(photo=p['title'], url=p['url'], date=p['date'], signs=round(m, 2), how=f"{p['count']} signs counted on {p['front']} m")))
    out = {}
    for s, L in found.items():
        m = math.exp(sum(math.log(a) for a, _ in L)/len(L)); out[s] = dict(signs=round(m, 1), photos=[b for _, b in L]); print(f'{s}: {m:.2f} signs on 10 m'); [print('   ', b) for _, b in L]
    if '--write' in sys.argv:
        import hang; old = json.loads(hang.DENSITY.read_text()) if hang.DENSITY.exists() else {}
        for street, v in out.items():                                           # a value the owner has seen and liked stays; the photos' own reading is written beside it
            if was := old.get('streets', {}).get(street, {}).get('kept'): v['read'], v['signs'], v['kept'] = v['signs'], old['streets'][street]['signs'], was
        hang.DENSITY.write_text(json.dumps({**old, 'streets': {**old.get('streets', {}), **out}}, ensure_ascii=False, indent=1)+'\n')
if __name__ == '__main__': main()
