"""All kinds of people in the chosen ball and cone shape: five of the first six, and eighteen new ones that follow Hong Kong photos.

  python tools/city/people/kinds.py      write captures/people/kinds.json
Skin has no fixed colour here. Corners are numbered part + 8 x mark: mark 1 = skin, 2 = cheeks, 3 = stands on the ground (does not hop or change shape).
`photo` names the picture in docs/research/people that the clothes follow. `share` is how often the kind turns up in a crowd (my guess, see SHARES).
"""
import json, math
import numpy as np
from people import PEOPLE, OUT, Mesh, cone, mix
from cones import VARIANTS, CHOSEN
GROUND = 24
def dark(c, t=.15): return mix(c, '#000000', t)
def box(m, at, size, col, e=.12): m.blob(at, size, col, e, 16, 10)
def wheel(m, x, y, z, r, col='#26262a'):
    m.tube([(x-.014, y, z), (x+.014, y, z)], r, col, 14)
    for k in (-1, 1): m.blob((x+k*.014, y, z), (.006, r*.96, r*.96), col, seg=12, rings=8)
def carton(m, x, y, z, s=(.2, .15, .15), col='#c99a62', band=None):
    box(m, (x, y, z), s, col, .1); box(m, (x, y+s[1]*.985, z), (s[0]*.16, .004, s[2]*.97), '#e3c598', .1)
    if band: box(m, (x, y-s[1]*.35, z), (s[0]*1.006, s[1]*.34, s[2]*1.006), band, .1)

# --- hats, on the ball. Hair is a model of its own: see hair.py
def helmet(m, c, R, col):
    x, y, z = c; m.lathe([(R*1.12, 0)]+[(R*1.1*math.cos(math.radians(a)), R*.98*math.sin(math.radians(a))) for a in np.linspace(6, 90, 7)], col, (x, y+R*.33, z-R*.06), seg=20); m.lathe([(R*1.05, -.012), (R*1.34, -.012), (R*1.34, .012), (R*1.05, .03)], dark(col, .08), (x, y+R*.33, z-R*.02), seg=20)
def dome(m, c, R, col, brim):
    x, y, z = c; tall = .84 if brim == 'peak' else .98; m.lathe([(R*1.12, 0)]+[(R*1.1*math.cos(math.radians(a)), R*tall*math.sin(math.radians(a))) for a in np.linspace(6, 90, 7)], col, (x, y+R*.33, z-R*.06), seg=20)
    if brim == 'peak': m.blob((x, y+R*.42, z+R*1.12), (R*.74, R*.07, R*.62), dark(col, .18), seg=14, rings=6); m.lathe([(R*1.12, 0), (R*1.15, .004), (R*1.15, .03), (R*1.1, .034)], dark(col, .18), (x, y+R*.33, z-R*.06), seg=20); m.blob((x, y+R*1.18, z-R*.06), (R*.09, R*.05, R*.09), dark(col, .18), seg=8, rings=6)
    else: m.lathe([(R*1.05, -.01), (R*1.42, -.03), (R*1.42, -.015), (R*1.05, .035)], dark(col, .08), (x, y+R*.44, z-R*.04), seg=22)
def visor(m, c, R, col):
    x, y, z = c; m.lathe([(R*1.12, -.022), (R*1.19, -.022), (R*1.19, .03), (R*1.12, .03)], col, (x, y+R*.4, z-R*.12), seg=22); m.blob((x, y+R*.42, z+R*1.02), (R*.8, R*.06, R*.6), dark(col, .06), seg=14, rings=6)
def umbrella(m, c, R, col, r=.42, side=1):
    """Held up by nobody: it leans on the shoulder. Drawn at the size before the ball grows by a third."""
    x, y, z = side*R*1.12, c[1]+R*1.62, .06; m.tube([(x, c[1]-R*1.7, z), (x*.7, y+.1, z)], .009, '#c9ccd2', 6); m.blob((x, c[1]-R*1.75, z), (.018, .04, .018), '#2a2a2e', seg=8, rings=6)
    n = 8; ring = lambda rr, h, dip: [(x*.7+rr*(1-(.05 if j % 2 else 0))*math.sin(math.pi*j/n), y+h-(0 if j % 2 else dip), z+rr*(1-(.05 if j % 2 else 0))*math.cos(math.pi*j/n)) for j in range(2*n+1)]
    P = [ring(1e-4, .1, 0), ring(r*.35, .088, 0), ring(r*.7, .045, .004), ring(r, -.035, .022)]
    def norm(rows, s): return [[tuple(s*q/np.linalg.norm(v)) for q in v] for v in [np.array(v) for v in rows]]
    up = [[(math.sin(math.pi*j/n)*k, 1., math.cos(math.pi*j/n)*k) for j in range(2*n+1)] for k in (0, .16, .32, .5)]
    N = [[tuple(np.array(v)/np.linalg.norm(v)) for v in row] for row in up]; paint = lambda i, j: col if (j//2) % 2 else dark(col, .1)
    m.grid(P, N, paint)
    low = [[(a, b-.014, d) for a, b, d in row] for row in P]; m.grid([row[::-1] for row in low], [[tuple(-q for q in v) for v in row[::-1]] for row in N], dark(col, .35))
    m.blob((x*.7, y+.115, z), (.012, .03, .012), '#2a2a2e', seg=8, rings=6)

# --- things held on the body (they hop along)
def front(r, y): return r(y)[1]
def camera(m, p, r, w, top):
    y = w+(top-w)*.5; z = front(r, y); box(m, (0, y, z+.075), (.085, .055, .035), '#26272c', .25); m.tube([(0, y, z+.1), (0, y, z+.16)], .038, '#3a3c44', 14); m.blob((0, y, z+.158), (.036, .036, .008), '#6f93b8', seg=14, rings=6)
    for k in (-1, 1): m.tube([(k*.075, y+.04, z+.06), (k*.085, y+(top-y)*.5, front(r, y+(top-y)*.5)+.05), (k*.075, top-.02, front(r, top-.02)+.02)], .008, '#26272c', 6)
def backpack(m, p, r, w, top, col, s, trim=None):
    # no straps on the front: the owner's choice, 24 December 2026
    y = (w+top)/2+.01; m.blob((0, y, -r(y)[1]-s[2]*.7), s, col, .45, 18, 12); m.blob((0, y-s[1]*.3, -r(y)[1]-s[2]*1.55), (s[0]*.68, s[1]*.42, s[2]*.4), trim or dark(col, .2), .5, 14, 8)
def tote(m, p, r, w, top, col, k=1, s=(.035, .15, .13)):
    y = w-.06; x = k*(r(y)[0]+s[0]+.012); box(m, (x, y, .02), s, col, .3); m.tube([(x, y+s[1]*.9, .02-s[2]*.6), (k*r(top-.1)[0]*.9, top-.08, .0), (x, y+s[1]*.9, .02+s[2]*.6)], .012, dark(col, .12), 6)
def held_box(m, p, r, w, top): y = w+.1; carton(m, 0, y, front(r, y)+.17, (.21, .14, .15), '#c99a62', '#6b3f94')

# --- suit and tie, laid on the cone as thin sheets of cloth
def sheet(m, r, y0, y1, left, right, col, off, n=16, cols=6, slant=0.):
    """A sheet between two edges. left(t), right(t): sideways position in metres at t = 0 (bottom) to 1 (top). slant tilts the rows, for diagonal stripes."""
    P, N = [], []
    for i in range(n+1):
        t = 1-i/n; a, b = left(t), right(t); P.append([]); N.append([])
        for j in range(cols+1):
            x = a+(b-a)*j/cols; y = min(y1, max(y0, y0+(y1-y0)*t+slant*(x-(a+b)/2))); q = r(y)[0]; w = x/q; P[-1].append(((q+off)*math.sin(w), y, (q+off)*math.cos(w))); N[-1].append((math.sin(w)*.98, .2, math.cos(w)*.98))
    m.grid(P, N, col)
def suit(cloth, tie, stripe, bag):
    def f(m, p, r, w, top):
        v, hem = w+.05, w*.60; lerp = lambda *k: (lambda t: float(np.interp(t, [a for a, _ in k], [b for _, b in k])))
        edge = lerp((0, 0), (1, .105)); side = lerp((0, .006), (.62, .118), (.68, .150), (.70, .118), (1, .128)); lapel = mix(cloth, '#ffffff', .13)
        sheet(m, r, v, top, lambda t: -edge(t), edge, '#fbfbf8', .005)
        for k in (-1, 1): sheet(m, r, v, top, (lambda t: edge(t)) if k > 0 else (lambda t: -side(t)), (lambda t: side(t)) if k > 0 else (lambda t: -edge(t)), lapel, .013, cols=3)
        blade = lerp((0, .004), (.16, .034), (1, .019)); sheet(m, r, v+.012, top-.05, lambda t: -blade(t), blade, (lambda i, j: stripe if i % 5 < 2 else tie) if stripe else tie, .011, 25, 4, .8 if stripe else 0)
        m.lathe([(r(hem)[0]+.001, hem-.004), (r(hem)[0]+.009, hem), (r(hem+.03)[0]+.007, hem+.03), (r(hem+.10)[0]+.001, hem+.10)], cloth, seg=40)
        for y in (v-.03, v-.115): m.blob((0, y, r(y)[1]+.004), (.013, .013, .007), '#15161a', seg=10, rings=6)
        if bag: tote(m, p, r, w, top, '#17181c', 1, (.035, .09, .12))
    return f
# --- school uniforms. The badge is a plain shield, never a real school's
def lerp(*k): return lambda t: float(np.interp(t, [a for a, _ in k], [b for _, b in k]))
def strip(m, r, y0, y1, x0, x1, col, off): sheet(m, r, y0, y1, lerp((0, x0), (1, x0)), lerp((0, x1), (1, x1)), col, off, 6, 3)
def ring(m, r, y, h, col, out=.007): m.lathe([(r(y-h)[0], y-h), (r(y-h)[0]+out, y-h*.8), (r(y+h)[0]+out, y+h*.8), (r(y+h)[0], y+h)], col, seg=40)
def hemline(m, r, y, col): m.lathe([(r(y)[0]+.001, y-.004), (r(y)[0]+.011, y), (r(y+.03)[0]+.008, y+.03), (r(y+.10)[0]+.001, y+.10)], col, seg=40)
def shield(m, r, x, y, col, off, k=1.):
    a = lerp((0, .001), (.35, .021), (1, .024)); sheet(m, r, y-.03*k, y+.026*k, lambda t: x-a(t)*k, lambda t: x+a(t)*k, col, off, 8, 4); b = lambda t: a(t)*.5; sheet(m, r, y-.012*k, y+.014*k, lambda t: x-b(t)*k, lambda t: x+b(t)*k, '#f6e9c8', off+.003, 6, 3)
def collar(m, r, top, col, round=False):
    y0, a, b = (top-.17, lerp((0, .034), (.15, .016), (.4, .006), (1, .006)), lerp((0, .050), (.12, .080), (.35, .108), (1, .112))) if round else (top-.19, lerp((0, .062), (.55, .008), (1, .006)), lerp((0, .066), (.45, .104), (1, .106)))
    for k in (-1, 1): sheet(m, r, y0, top-.005, a if k > 0 else (lambda t: -b(t)), b if k > 0 else (lambda t: -a(t)), col, .012, 12, 5)
def buttons(m, r, ys, col): [m.blob((0, y, r(y)[1]+.005), (.010, .010, .006), col, seg=8, rings=6) for y in ys]
def shirt(m, p, r, w, top):
    strip(m, r, w+.02, top-.03, -.010, .010, '#e3e7ea', .004); buttons(m, r, np.linspace(w+.07, top-.12, 4), '#b9bfc6'); collar(m, r, top, '#dfe4ec')
    y = w+(top-w)*.56; strip(m, r, y-.05, y+.045, .045, .108, '#e6eaee', .005); shield(m, r, .077, y, '#b5363c', .008, 1.25); ring(m, r, w, .02, '#1b1c20'); m.blob((0, w, r(w)[1]+.010), (.024, .018, .006), '#c9ccd2', .3, 12, 8)
    backpack(m, p, r, w, top, '#2a2c32', (.15, .19, .085))
def white_dress(m, p, r, w, top):
    hemline(m, r, w*.42, '#e6eef7'); collar(m, r, top, '#c9dbee', True); buttons(m, r, np.linspace(top-.27, top-.18, 3), '#c2333c'); shield(m, r, .085, w+(top-w)*.52, '#b5363c', .006, 1.25); ring(m, r, w+.01, .016, '#c2333c'); m.blob((0, w+.01, r(w)[1]+.010), (.028, .02, .006), '#a3262f', .3, 12, 8)
    for a in range(0, 360, 24): y = w*.7; m.tube([(math.sin(math.radians(a))*(r(h)[0]+.001), h, math.cos(math.radians(a))*(r(h)[0]+.001)) for h in np.linspace(w-.02, w*.45, 6)], .004, '#ccd8e5', 5)
    backpack(m, p, r, w, top, '#7fb2d8', (.15, .19, .085))
def blue_dress(m, p, r, w, top):
    c = '#5f86c4'; hemline(m, r, w*.42, c); m.lathe([(r(top-.125)[0]+.002, top-.125), (r(top-.12)[0]+.009, top-.12), (r(top-.01)[0]+.009, top-.01), (r(top)[0], top)], dark(c, .1), seg=40); strip(m, r, top-.25, top-.125, -.003, .003, dark(c, .35), .004); buttons(m, r, (top-.10, top-.20), dark(c, .4))
    for k in (-1, 1): strip(m, r, w*.42, w*.62, k*.21-.004, k*.21+.004, dark(c, .35), .012)
    backpack(m, p, r, w, top, '#2a2c32', (.15, .19, .085))
def blazer(m, p, r, w, top):
    suit('#26304f', '#b8303a', None, False)(m, p, r, w, top); shield(m, r, .118, w+(top-w)*.36, '#d8ae4e', .012, 1.25); backpack(m, p, r, w, top, '#2a2c32', (.15, .19, .085))
# --- things with wheels (they stay on the ground)
def suitcase(m, p, r, w, top):
    m.part = GROUND; x, z = .30, -.40; box(m, (x, .36, z), (.17, .27, .115), p['extra'], .22)
    for y in (.2, .36, .52): box(m, (x, y, z-.112), (.13, .012, .012), mix(p['extra'], '#ffffff', .12), .5)
    for i in (-1, 1):
        m.tube([(x+i*.085, .6, z+.05), (x+i*.085, .95, z+.12)], .009, '#b9bdc4', 6)
        for k in (-1, 1): m.blob((x+i*.12, .045, z+k*.07), (.018, .045, .045), '#26262a', seg=10, rings=8)
    m.tube([(x-.095, .95, z+.12), (x+.095, .95, z+.12)], .015, '#26262a', 8)
def handtruck(m, p, r, w, top):
    m.part = GROUND; z = .56; blue = '#2c62a8'
    for k in (-1, 1): m.tube([(k*.17, .08, z), (k*.17, .9, z-.1), (k*.17, 1.0, z-.2)], .016, blue, 8); wheel(m, k*.2, .1, z-.03, .1)
    for y in (.25, .5, .75): m.tube([(-.17, y, z-.022-(y-.08)*.11), (.17, y, z-.022-(y-.08)*.11)], .011, blue, 6)
    box(m, (0, .045, z+.18), (.2, .012, .18), blue, .3)
    for i, (dx, col) in enumerate([(.0, '#c99a62'), (.015, '#d3a970'), (-.012, '#c39159')]): carton(m, dx, .2+i*.285, z+.19, (.22, .138, .17), col)
def bincart(m, p, r, w, top):
    m.part = GROUND; z = .66; m.lathe([(0, .12), (.2, .12), (.265, .56), (.285, .56), (.285, .6), (.24, .6), (.23, .5), (0, .48)], '#4a4f55', (0, 0, z), 1.05, .9, 22)
    for a, b, s, col in ((-.1, .02, .15, '#e9ebee'), (.12, -.04, .14, '#dfe3e8'), (.02, .08, .16, '#2b2c31')): m.blob((a, .62+s*.35, z+b), (s, s*.85, s), col, .9, 12, 8)
    box(m, (0, .085, z), (.25, .018, .23), '#9fb53a', .3)
    for i in (-1, 1): m.tube([(i*.19, .1, z-.2), (i*.19, .92, z-.33)], .013, '#7e858d', 6); [wheel(m, i*.2, .055, z+k*.16, .055) for k in (-1, 1)]
    m.tube([(-.2, .92, z-.33), (.2, .92, z-.33)], .016, '#26262a', 8)
    m.tube([(-.2, .5, z+.08), (-.3, 1.42, z+.1)], .012, '#e0b93b', 6); m.blob((-.31, 1.5, z+.1), (.1, .1, .035), '#7aa53a', .7, 12, 8)
    m.tube([(.2, .5, z+.05), (.27, 1.3, z+.06)], .01, '#8b9097', 6)
def trolley(m, p, r, w, top):
    m.part = GROUND; x, z = -.36, -.30; box(m, (x, .36, z), (.16, .25, .13), p['extra'], .16); box(m, (x, .62, z), (.168, .02, .138), dark(p['extra'], .1), .2)
    for k in range(-3, 4): box(m, (x+k*.045, .36, z+.131), (.006, .2, .004), dark(p['extra'], .1), .5)
    for i in (-1, 1): m.tube([(x+i*.07, .6, z+.1), (x+i*.07, .98, z+.15)], .008, '#c4c8ce', 6); [m.blob((x+i*.12, .045, z+k*.09), (.016, .045, .045), '#26262a', seg=10, rings=8) for k in (-1, 1)]
    m.tube([(x-.08, .98, z+.15), (x+.08, .98, z+.15)], .014, '#e9ebee', 8)

# --- clothes painted on the cone. y height, a angle (0 = front), w belt, top neck
def coat(col):  return lambda y, a, w, top: col if y > w*.42 and y <= top-.09 else None
def jacket(col): return lambda y, a, w, top: '#fbfbf8' if y > top-.09 and abs(a) < 30 else col if y > w*.60 else None
def dress_and_socks(col): return lambda y, a, w, top: col if y > w*.42 else '#f4f4f0' if y > .09 else None
def stripes(a1, b1): return lambda y, a, w, top: ([a1, b1][int((y-w)/((top-w)/10)) % 2] if w < y <= top-.09 else None)
def vest(y, a, w, top):
    if not w < y <= top-.09: return None
    t = (y-w)/(top-w); return '#e6eaee' if .28 < t < .44 else '#2c2f36' if 74 < abs(a) < 106 else '#e6eaee' if 22 < abs(a) < 40 and t > .44 else '#b6d63a'
def dress(col): return lambda y, a, w, top: '#ffffff' if y > top-.09 else dark(col, .22) if abs(y-w) < .03 else col if y > w*.35 else '#f2efe6' if y > .09 else None
def open_coat(col, inner): return lambda y, a, w, top: inner if w*.7 < y and abs(a) < 20 and y <= top-.09 else col if w*.7 < y <= top-.09 else None

def new(id, name, photo, wear, h=1.65, carry=None, **k): return dict(dict(id=id, name=name, photo=photo, h=h, skin='#ffffff', hair='#241f22', cut='own', low='#2b2d33', shoe='#26262a', item='', extra='#000000', wear=wear, carry=carry, B=.27), **k)
def on(*f): return lambda m, p, c, R, r, w, top: [g(m, p, c, R) for g in f]
NEW = [
 new('visitor', 'Visitor', ['visitor'], on(), 1.62, camera, hair='#5b3325', top='#f1d9cb', low='#3f5878', shoe='#e6e2d8', paint=open_coat('#f1d9cb', '#c63b3b')),
 new('traveller', 'Traveller', ['suitcase'], on(), 1.64, suitcase, top='#262a3b', low='#8a7a62', shoe='#17171b', extra='#2b2e36', paint=coat('#262a3b')),
 new('porter', 'Porter', ['handtruck', 'kegs'], on(), 1.69, handtruck, top='#23252b', low='#3a3f4b', B=.285),
 new('loader', 'Drinks delivery', ['loaders'], on(), 1.68, held_box, top='#4f86cf', low='#1f2127', B=.295),
 new('cleaner', 'Street cleaner', ['cleaner'], on(lambda m, p, c, R: dome(m, c, R, '#39414b', 'round')), 1.58, bincart, hair='#8d8a86', top='#b6d63a', low='#2c2f36', shoe='#34363c', paint=vest, B=.285),
 new('marketer', 'Shopper with trolley', ['shopping'], on(), 1.58, trolley, top='#d9473f', low='#1f2025', extra='#a9d9c4', paint=stripes('#d9473f', '#f6f1ea'), B=.285),
 new('grandpa', 'Older man', ['benches'], on(lambda m, p, c, R: dome(m, c, R, '#b8b19c', 'peak')), 1.62, None, hair='#c9c7c2', top='#b9a57f', low='#8a7f66', shoe='#5a5148', item='carrier', extra='#d8372f', B=.285),
 new('visor', 'Woman with sun visor', ['benches', 'shopping'], on(lambda m, p, c, R: visor(m, c, R, '#fbfbf8')), 1.60, lambda m, p, r, w, top: tote(m, p, r, w, top, '#efe6d2'), hair='#33262a', top='#20222a', low='#2f3138', shoe='#f0eee8', B=.265),
 new('rain', 'Person with umbrella', ['rain', 'rainbus'], on(lambda m, p, c, R: umbrella(m, c, R, '#2f6fc4')), 1.66, None, top='#e8703a', low='#202127', shoe='#55504a', item='cross', extra='#17181c'),
 new('kinder', 'Kindergarten child', ['kindergarten'], on(), 1.06, lambda m, p, r, w, top: backpack(m, p, r, w, top, '#f5cf1e', (.15, .17, .085), '#5aa63c'), top='#fbfaf4', low='#2f58b0', shoe='#f4f3ee', B=.2, R=.17),
 new('pupil', 'School pupil', ['uniformshop'], on(), 1.27, lambda m, p, r, w, top: backpack(m, p, r, w, top, '#d9486a', (.145, .17, .08)), top='#8fb9e6', low='#8fb9e6', shoe='#1c1c22', paint=dress('#8fb9e6'), B=.225, R=.185),
 new('schoolboy', 'Schoolboy, summer', ['uniform', 'uniform_pair', 'uniform_blue'], on(), 1.62, shirt, top='#fafaf6', low='#6b7078', shoe='#17171b', B=.255),
 new('schoolgirl', 'Schoolgirl, white dress', ['uniform_pair', 'uniform_white'], on(), 1.56, white_dress, top='#e6eef7', low='#e6eef7', shoe='#17171b', paint=dress_and_socks('#e6eef7'), B=.255),
 new('schoolgirl_blue', 'Schoolgirl, blue dress', ['uniform_blue'], on(), 1.57, blue_dress, top='#5f86c4', low='#5f86c4', shoe='#17171b', paint=dress_and_socks('#5f86c4'), B=.245),
 new('blazerboy', 'Schoolboy, winter', ['uniform_blazer'], on(), 1.62, blazer, top='#26304f', low='#6b7078', shoe='#17171b', paint=jacket('#26304f'), B=.26),
 new('blazergirl', 'Schoolgirl, winter', ['uniform_winter'], on(), 1.56, blazer, top='#26304f', low='#1c2030', shoe='#17171b', paint=lambda y, a, w, top: '#f4f4f0' if .09 < y < w*.36 else jacket('#26304f')(y, a, w, top), B=.255),
 new('suitman', 'Man in suit and tie', ['suits'], on(), 1.70, suit('#232b42', '#c23a50', '#f3c4cc', False), item='brief', extra='#17181c', top='#232b42', low='#1e2539', shoe='#141418', paint=jacket('#232b42'), B=.27),
 new('suitwoman', 'Woman in suit and tie', ['suits'], on(), 1.63, suit('#4a4d55', '#24407c', None, True), top='#4a4d55', low='#42454c', shoe='#141418', paint=jacket('#4a4d55'), B=.262)]
ALL = [dict(p, photo=dict(office=['queue'], aunt=['terminus'], builder=['builders', 'helmets'], hiker=['terminus'], shopper=['queue'])[p['id']]) for p in PEOPLE if p['id'] != 'student']+NEW      # five school uniforms replaced the one student
FIRST_HATS = dict(builder=on(lambda m, p, c, R: helmet(m, c, R, '#f7f5ec')), hiker=on(lambda m, p, c, R: dome(m, c, R, '#c8372d', 'peak')))
ALL = [p if p in NEW else dict(p, cut='own', wear=FIRST_HATS.get(p['id'], on()), h=p['h']-(.05 if p['id'] == 'aunt' else 0)) for p in ALL]
# the hiker's bag has straps in people.py, so it is drawn here without
def big_pack(m, p, r, w, top): backpack(m, p, r, w, top, '#d9d23a', (.19, .27, .12)); m.blob((0, (w+top)/2+.34, -r((w+top)/2+.3)[1]-.07), (.2, .06, .06), '#3f7f4a', .8, 14, 8)
ALL = [dict(p, item='', carry=big_pack) if p['id'] == 'hiker' else p for p in ALL]
HATS = ['builder', 'hiker', 'cleaner', 'grandpa', 'visor']      # these use the flat version of a hairstyle, which fits under a hat
# which hair sets a kind draws from. Everybody else: men and women as in the census (hair.py, MEN_SHARE), whatever the job
HAIR_OF = dict(aunt=['older_woman'], grandpa=['older_man'], cleaner=['older_man', 'older_woman'], visor=['woman'], suitman=['man'], suitwoman=['woman'], schoolboy=['teen_boy'], blazerboy=['teen_boy'], schoolgirl=['teen_girl'], schoolgirl_blue=['teen_girl'], blazergirl=['teen_girl'], kinder=['boy', 'girl'], pupil=['girl'])
# how often each kind turns up, in percent. Two totals follow the 2021 census: 10.9% are under 15 and 19.6% are 65 or older (rounded to 11 and 20: grandpa, aunt and cleaner). The rest is my guess. At 0: umbrellas come out in the rain, blazers in winter.
SHARES = dict(kinder=4.5, pupil=6.5, grandpa=9, aunt=8, cleaner=3, office=6, suitman=5, suitwoman=4, schoolboy=4, schoolgirl=2.5, schoolgirl_blue=1.5, blazerboy=0, blazergirl=0, builder=5, hiker=5, shopper=10, visitor=6, traveller=5, porter=3, loader=3, marketer=4, visor=5, rain=0)
# who waits at a bus stop in the game (race.gd names the rider kinds). Everybody else rides as "regular" and "party", by their share.
RIDERS = dict(commuter=['office', 'suitman', 'suitwoman'], sightseer=['visitor', 'traveller', 'hiker'])
STAY_OUT = ['porter', 'loader', 'cleaner']      # at work with a load that does not fit in a minibus
def rider_shares():
    left = {k: v for k, v in SHARES.items() if v and k not in STAY_OUT}; own = sum(RIDERS.values(), [])
    q = {r: {k: left[k] for k in ks} for r, ks in RIDERS.items()}; q['regular'] = {k: v for k, v in left.items() if k not in own}; q['party'] = left
    return q
def model(p):
    m = cone(p, True); dims = m.dims
    if p.get('carry'):
        B, top, R = dims; r = lambda y: (B+(.085-B)*(max(y, .05)-.05)/(top-.05),)*2; m.body(); p['carry'](m, p, r, top*.46, top)
    m.dims = dims; return m
if __name__ == '__main__':
    o, d = {}, {}
    for p in ALL: m = model(p); o[p['id']] = m.pack(); d[p['id']] = [round(v, 4) for v in m.dims]
    v = next(x for x in VARIANTS if x[0] == CHOSEN)
    (OUT/'kinds.json').write_text(json.dumps(dict(kinds=o, body=d, names={p['id']: p['name'] for p in ALL}, new=[p['id'] for p in NEW], look=v[2]+v[3], shares=SHARES, riders=rider_shares(), hats=HATS, hair={p['id']: HAIR_OF.get(p['id'], ['man', 'woman']) for p in ALL})))
    print({k: x['t'] for k, x in o.items()}); assert abs(sum(SHARES.values())-100) < 1e-6, sum(SHARES.values())
