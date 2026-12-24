"""Hairstyles for the ball and cone people, and the sets they are picked from.

  python tools/city/people/hair.py      write captures/people/hair.json (models) and hair_sets.json next to this file (what to pick, how often)
Hair is a model of its own, so every person can get any style of their set. It is built around a ball of radius 1 at the origin; the shader puts it on the head.
Corner marks (see kinds.py): 4 = hair, painted with the person's hair colour times the corner's grey value. 5 = band or clip with its own colour.
The styles follow photos in docs/research/people. HOW OFTEN: see COUNT and the notes in SETS.
"""
import json, math
from pathlib import Path
import numpy as np
from people import OUT, Mesh
D = Path(__file__).parent; HAIR, CLIP = 5+32, 5+40
def line(*pts):
    """A hairline: height angle on the head for every direction. pts: (direction, height angle), 0 = front, positive = the person's left, in degrees. Mirrored when only one side is given."""
    if min(p[0] for p in pts) >= 0: pts = [(-a, e) for a, e in pts[::-1] if a > 0]+list(pts)
    x, y = zip(*pts); return lambda a: float(np.interp(a, x, y))
def shell(edge, thick=.1, top=.05, hang=None, tip=.02, saw=0, part=None, wave=0, flat=False, groove=.012, cols=84, flick=0, bump=0, rows=11):
    """edge: hairline. hang(a): how far hair falls below it (1 = ball radius). tip: thickness at the hairline. saw: pointed strands. part: side position of a parting. bump: curls."""
    m = Mesh(); m.part = HAIR; A = [360*j/cols-180 for j in range(cols+1)]; up, down = rows, 8 if hang else 1; O, I, shade = [], [], []
    if flat: thick, top, part = min(thick, .055), 0, None
    for j, a in enumerate(A):
        r = math.radians(a); e = edge(a); L = hang(a) if hang else 0; e += saw*(abs((j % 6)-3)/3-.5)*(1 if L < .05 else 0); col, inn = [], []
        rib = groove*math.cos(j*math.pi/3) if not flat else 0
        for i in range(up+1):
            t = i/up; el = math.radians(90+(e-90)*t); x, y, z = math.cos(el)*math.sin(r), math.sin(el), math.cos(el)*math.cos(r)
            k = thick+top*max(0, y)**2+rib*min(1, 4*(1-y))
            if L < .05: k = tip+(k-tip)*min(1, ((1-t)*(90-e)/16))**.5
            if bump and not (flat and y > .15): k += bump*math.cos(math.radians(a*12)+(math.pi/2 if int((math.degrees(el)+90)//24) % 2 else -math.pi/2))*abs(math.sin(math.radians((math.degrees(el)+90)*7.5)))**.7*min(1, 2.4*(1-abs(y)))
            if part is not None and z > -.35: k -= (thick*.8)*math.exp(-((x-part)/.075)**2)*min(1, (z+.35)/.3)
            if flat and y > .2: k = min(k, .05)
            col.append(((1+k)*x, (1+k)*y, (1+k)*z)); inn.append((.985*x, .985*y, .985*z))
        x, y, z = col[-1]; h = math.hypot(x, z)
        for i in range(1, down+1):
            t = i/down; w = wave*math.sin(t*8+j*math.pi/7)*t**.5*min(1, L/.9)**2; s = 1+w+flick*t*t-(0 if t < .8 else .10*(t-.8)/.2); y2 = y-L*t; col.append((x*s, y2, z*s)); k = max(.0, (1-max(.12, .16*(1-t))/max(h, .2))); inn.append((x*s*k, y2, z*s*k))
        O.append(col); I.append(inn); shade.append(.90+.10*(.5+.5*math.cos(j*math.pi/3)))
    O = np.array(O).transpose(1, 0, 2); I = np.array(I).transpose(1, 0, 2)
    def normals(P):
        du = np.roll(P[:, :-1], -1, 1)-np.roll(P[:, :-1], 1, 1); du = np.concatenate([du, du[:, :1]], 1); dv = np.gradient(P, axis=0); n = np.cross(dv, du); s = np.linalg.norm(n, axis=2, keepdims=True); n = np.where(s > 1e-7, n/np.maximum(s, 1e-9), P/np.linalg.norm(P, axis=2, keepdims=True)); n[0] = [0, 1, 0]; return n
    paint = lambda i, j: '#%02x%02x%02x' % ((int(255*(shade[j]+shade[(j+1) % cols])/2),)*3)
    n = normals(O); m.grid(O, n, paint)
    low = I[up-3:][::-1]; ni = -normals(I)[up-3:][::-1]; m.grid(low, ni, '#8c8c8c')
    rim = np.stack([O[-1], I[-1]]); d = np.tile(np.array([0, -1., 0]), (2, cols+1, 1)); m.grid(rim, d, '#a0a0a0')
    return m
def tail(m, at, length, r, drop=1., back=.35, wave=0, tie='#d8412f', side=0):
    """A tied bunch of hair that falls from a point."""
    x, y, z = at; P = [(x+side*(.12+.1*t)+(wave*math.sin(t*9)), y+.10*math.sin(t*3)-drop*length*t, z-back*math.sin(min(1, t*1.3)*math.pi/2)) for t in np.linspace(0, 1, 9)]
    P = [np.array(q) for q in P]; R = [r*q for q in (.5, .9, 1.08, 1.12, 1.06, .95, .78, .52, .04)]; seg = 14; m.part = HAIR; ring, nor = [], []
    for i, (p, q) in enumerate(zip(P, R)):
        d = P[min(i+1, 8)]-P[max(i-1, 0)]; d = d/np.linalg.norm(d); u = np.cross(d, [0, 0, 1.]); u = u/np.linalg.norm(u); w = np.cross(d, u); g = (R[min(i+1, 8)]-R[max(i-1, 0)])/max(1e-6, np.linalg.norm(P[min(i+1, 8)]-P[max(i-1, 0)]))
        dirs = [math.cos(2*math.pi*j/seg)*u-math.sin(2*math.pi*j/seg)*w for j in range(seg+1)]; ring.append([p+v*q for v in dirs]); nor.append([(v-d*g)/np.linalg.norm(v-d*g) for v in dirs])
    m.grid(ring, nor, lambda i, j: '#ffffff' if j % 4 < 2 else '#dedede')
    m.part = CLIP; m.blob((x, y, z-.02), (r*.72, r*.5, r*.5), tie, seg=12, rings=8); m.part = HAIR
def curls(flat=False):
    """A short perm."""
    return shell(line((0, 30), (40, 24), (58, 6), (76, -14), (110, -26), (180, -38)), .055 if flat else .2, .04, tip=.09, bump=.03 if flat else .07, groove=0, flat=flat, cols=120, rows=22)
# hairlines. The eyes sit at about 0 degrees, so a fringe that ends at 16 stays clear of them
MEN = lambda front: line(*front, (62, 26), (70, -8), (80, -10), (92, 2), (108, -14), (140, -36), (180, -40))
def one_sided(*pts): return line(*pts)
def long_edge(a): return float(np.interp(abs(a), (0, 52, 60, 180), (44, 20, -6, -12)))
FALL = lambda n: (lambda a: float(np.interp(abs(a), (56, 66, 100, 180), (0, n*.86, n, n))))
SWEEP = one_sided((-180, -40), (-140, -36), (-108, -14), (-92, 2), (-80, -10), (-70, -8), (-60, 14), (-42, 15), (-15, 18), (12, 25), (32, 36), (50, 34), (62, 24), (70, -8), (80, -10), (92, 2), (108, -14), (140, -36), (180, -40))
def crew(f): return shell(MEN([(0, 38), (40, 37), (54, 34)]), .045, .03, tip=.03, flat=f, groove=.004)
def swept(f): return shell(SWEEP, .11, .07, tip=.05, saw=5, flat=f)
def layered(f): return shell(line((0, 17), (20, 14), (42, 16), (58, 4), (72, -20), (90, -16), (110, -26), (180, -50)), .14, .06, tip=.06, saw=13, flat=f, groove=.025)
def parted(f): return shell(one_sided((-180, -40), (-140, -36), (-108, -14), (-92, 2), (-80, -10), (-70, -8), (-60, 24), (-40, 29), (0, 34), (24, 42), (40, 38), (60, 26), (70, -8), (80, -10), (92, 2), (108, -14), (140, -36), (180, -40)), .1, .09, tip=.04, part=.36, flat=f)
def straight(f): return shell(lambda a: float(np.interp(a, (-180, -60, -50, 0, 16, 30, 56, 64, 180), (-12, -6, 14, 34, 47, 40, 14, -6, -12))), .09, .05, FALL(1.02), part=.24, flat=f)
def fringed(f): return shell(lambda a: float(np.interp(abs(a), (0, 44, 54, 62, 180), (16, 15, 10, -6, -12))), .1, .05, FALL(.98), tip=.05, saw=4, flat=f)
def wavy(f): return shell(lambda a: float(np.interp(a, (-180, -62, -52, -20, 0, 20, 52, 62, 180), (-10, -4, 16, 34, 46, 38, 16, -4, -10))), .13, .07, FALL(.95), part=.03, wave=.055, flat=f, groove=.02)
def bob(f): return shell(lambda a: float(np.interp(abs(a), (0, 42, 52, 60, 180), (16, 15, 8, -6, -12))), .11, .05, FALL(.52), tip=.05, saw=3, flat=f, flick=-.10)
def pixie(f): return shell(line((0, 20), (22, 15), (46, 11), (60, -4), (72, -26), (92, -24), (120, -34), (180, -48)), .11, .08, tip=.05, saw=9, flat=f, groove=.02)
TIED = line((0, 40), (30, 36), (50, 24), (60, 2), (68, -14), (80, -4), (100, -14), (140, -32), (180, -36))
def ponytail(f): m = shell(TIED, .06, .03, tip=.02, flat=f, groove=.008); tail(m, (0, .28 if not f else .05, -1.05), 1.35, .3, wave=.02); return m
def ponytail_fringe(f): m = shell(line((0, 17), (38, 16), (52, 12), (60, -4), (68, -14), (80, -4), (100, -14), (140, -32), (180, -36)), .07, .03, tip=.05, saw=4, flat=f, groove=.008); tail(m, (0, .36 if not f else .05, -1.03), 1.2, .3, tie='#f27aa0'); return m
def bun(f): m = shell(TIED, .06, .03, tip=.02, flat=f, groove=.008); m.part = HAIR; m.blob((0, -.12, -1.12), (.3, .27, .24), '#ececec', seg=16, rings=10); m.part = CLIP; m.blob((0, -.1, -1.0), (.24, .2, .1), '#2a2a2e', seg=12, rings=8); return m
def bowl(f): return shell(line((0, 17), (40, 16), (58, 6), (70, -6), (180, -22)), .1, .05, tip=.06, saw=3, flat=f)
def twin(f):
    m = shell(line((0, 17), (38, 16), (54, 10), (62, -6), (80, -6), (110, -18), (180, -32)), .07, .03, tip=.05, saw=4, part=None, flat=f, groove=.008)
    for k in (-1, 1): tail(m, (k*.98, .05, -.38), .85, .26, back=.05, side=k)
    return m
def flat_perm(f): return curls(f)
STYLES = dict(
 crew=('Crew cut', crew, ['hair_men']), swept=('Swept fringe', swept, ['hair_men', 'hair_agents']), layered=('Long layered fringe', layered, ['hair_men', 'hair_agents']), parted=('Side parting', parted, ['hair_street']),
 straight=('Long, parted', straight, ['hair_crossing', 'hair_street']), fringed=('Long with fringe', fringed, ['hair_agents']), wavy=('Long and wavy', wavy, ['hair_crossing']), ponytail=('Ponytail', ponytail, ['hair_crossing', 'hair_agents']), bun=('Low bun', bun, ['hair_crossing']), bob=('Bob with fringe', bob, ['hair_street']), pixie=('Short with fringe', pixie, ['hair_street']), perm=('Short perm', flat_perm, []),
 bowl=('Straight-cut fringe', bowl, ['kindergarten']), ponytail_fringe=('Ponytail with fringe', ponytail_fringe, []), twin=('Two tails', twin, []))
# My rough count of about 85 people on the crossing in Des Voeux Road Central, February 2023 (docs/research/people/hair_crossing.jpg). By haircut only; nobody's sex is guessed
COUNT = dict(short=24, thin_or_bald=5, long_loose=27, tied=13, bob_or_shoulder=8, hat=8)
SETS = dict(                          # percent within the set
 man=dict(crew=25, swept=32, parted=28, layered=15),                                                   # no thinning or bald men: the owner's choice, 24 December 2026
 woman=dict(straight=29, fringed=17, wavy=10, ponytail=20, bun=7, bob=10, pixie=7),                    # loose 56, tied 27, short 17, as in COUNT
 older_man=dict(crew=35, parted=65),
 older_woman=dict(perm=40, pixie=25, bob=17, bun=18), teen_boy=dict(crew=45, swept=35, layered=20), teen_girl=dict(ponytail=35, ponytail_fringe=25, bob=25, fringed=15), boy=dict(crew=55, bowl=45), girl=dict(bob=35, ponytail_fringe=35, twin=30))   # guesses
SET_NAMES = dict(man='Men', woman='Women', older_man='Older men', older_woman='Older women', teen_boy='Teenage boys', teen_girl='Teenage girls', boy='Boys', girl='Girls')
COLOURS = dict(black='#1d1a1c', soft_black='#2b2423', dark_brown='#3d2b24', brown='#6b4631', red_brown='#7d3c28', blond='#c8a468', pink='#d98a9a', salt='#6f6b69', grey='#a5a19c', white='#dcd9d3')
DYES = dict(                          # adults: 9 of about 85 on the crossing had clearly brown, red or blond hair. Older people: my guess
 adult=dict(black=38, soft_black=28, dark_brown=14, brown=5, red_brown=3.5, blond=1, pink=.5, salt=8, grey=2), child=dict(black=60, soft_black=40), older=dict(black=12, dark_brown=8, brown=5, salt=25, grey=32, white=18))
AGE = dict(man='adult', woman='adult', older_man='older', older_woman='older', teen_boy='child', teen_girl='child', boy='child', girl='child')
MEN_SHARE = 45.6                      # percent of adults: 839 men for 1,000 women, 2021 census
if __name__ == '__main__':
    o = {k: dict(name=n, full=f(False).pack(), hat=f(True).pack()) for k, (n, f, _) in STYLES.items()}
    (OUT/'hair.json').write_text(json.dumps(o)); (D/'hair_sets.json').write_text(json.dumps(dict(note='Made by hair.py', sets=SETS, colours=COLOURS, dyes=DYES, age=AGE, men=MEN_SHARE), indent=1))
    for s in (SETS, DYES): assert all(abs(sum(v.values())-100) < 1e-6 for v in s.values()), {k: sum(v.values()) for k, v in s.items()}
    print({k: (x['full']['t'], x['hat']['t']) for k, x in o.items()})
