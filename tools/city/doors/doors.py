#!/usr/bin/env python3
"""Street doors: the ways into the flats above the shops, built from real shapes (rule 25 of tools/city/constructor/README.md).

  python tools/city/doors/doors.py row                  every type side by side, for a look: captures/doors/row.*, shown by doors.gd
  python tools/city/doors/doors.py check                looks for faces that would flicker

to_game.py calls dress() with the places builder.js keeps for doors. It gives the surfaces for the block's file, writes the sheets assets/city/shops/<block>_door*.png and the record
tools/source/city/doors/<block>.json. Up close a door is real shapes; from SWAP metres on, a flat picture of the same door (street_door.gdshader).

Each type follows photos, listed in references.json. A door is made in its own frame: x along the wall, y up from the pavement, z out into the street, 0 at the wall.
All names of buildings are made up. The numbers are made up too; the streets are real.
"""
import functools, hashlib, json, math, random, re, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]; OUT = ROOT/'captures/doors'; ART, RECORD = ROOT/'assets/city/shops', ROOT/'tools/source/city/doors'
sys.path[:0] = [str(HERE.parent/'neon'), str(HERE.parent/'constructor')]
PAINT, STEEL, BRONZE, GLASS, PRINT, LAMP, FAR = range(7)     # material, for door.gdshader
D = 420                                                  # dots in a metre of the sheet
FONTS = {'li': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/a304e3396d019087ab67af77f5e398977529007d.asset/AssetData/Libian.ttc', 1), 'kai': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/88d6cc32a907955efa1d014207889413890573be.asset/AssetData/Kaiti.ttc', 0),
         'hei': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc', 0), 'en': ('/System/Library/Fonts/HelveticaNeue.ttc', 1), 'serif': ('/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf', 0)}
_fonts = {}
def font(k, px):
    """A traditional Chinese face of the family: the index is found by name, because it differs between systems."""
    if (k, px) not in _fonts:
        f, i = FONTS[k]
        if f.endswith('.ttc') and k != 'en':
            for j in range(40):
                try: n = ' '.join(ImageFont.truetype(f, 10, index=j).getname())
                except OSError: break
                if ('TC' in n or 'HK' in n) and re.search('Black|Bold|Semi|Medium' if k == 'hei' else '.', n): i = j; break
        _fonts[k, px] = ImageFont.truetype(f, px, index=i)
    return _fonts[k, px]
def rgb(c): return tuple(int(c[i:i+2], 16) for i in (1, 3, 5))
def linear(c): c = np.asarray(rgb(c) if isinstance(c, str) else c, float)/255; return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
def mix(a, b, t): a, b = rgb(a), rgb(b); return '#%02x%02x%02x' % tuple(round(x+(y-x)*t) for x, y in zip(a, b))

# ---------------------------------------------------------------- printed parts
class Card:
    """A small picture and what stands out on it: relief red = height, green = metal."""
    def __init__(s, w, h, bg):
        s.w, s.h = w, h; s.im = Image.new('RGB', (max(8, round(w*D)), max(8, round(h*D))), bg); s.up = Image.new('RGB', s.im.size, 0); s.d, s.u = ImageDraw.Draw(s.im), ImageDraw.Draw(s.up)
    def __getstate__(s): return dict(w=s.w, h=s.h, im=s.im, up=s.up)      # the pens cannot go to another process
    def box(s, x, y, w, h, c, r=0, up=None, metal=0):
        q = [round(v*D) for v in (x, y, x+w, y+h)]; s.d.rounded_rectangle(q, round(r*D), fill=c)
        if up is not None: s.u.rounded_rectangle(q, round(r*D), fill=(round(up*255), round(metal*255), 0))
    def text(s, t, x, y, size, c, f='hei', up=None, metal=0, fit=None):
        px = max(6, round(size*D)); F = font(f, px)
        if fit and F.getlength(t) > fit*D: F = font(f, max(6, int(px*fit*D/F.getlength(t))))
        s.d.text((x*D, y*D), t, c, F, 'mm')
        if up is not None: s.u.text((x*D, y*D), t, (round(up*255), round(metal*255), 0), F, 'mm')
def stone(w, h, base, seed, much=9):
    """Polished granite: fine grains, no stains."""
    c = Card(w, h, base); r = np.random.default_rng(seed); a = np.asarray(c.im, float); H, W = a.shape[:2]
    g = r.normal(0, 1, (H, W)); g2 = np.kron(r.normal(0, 1, (H//4+1, W//4+1)), np.ones((4, 4)))[:H, :W]; c.im = Image.fromarray(np.uint8(np.clip(a+(g*.5+g2*.7)[..., None]*much, 0, 255))); c.d = ImageDraw.Draw(c.im); return c
FLOOR = '一二三四五六七八九'
def boxes(cols, rows, w, h, look, flats):
    """Letterboxes: a slot, a lock and the flat on each."""
    body, ink = look; c = Card(w, h, mix(body, '#000000', .55)); a, b = w/cols, h/rows; k = 0
    for j in range(rows):
        for i in range(cols):
            x, y = i*a+.006, j*b+.006; c.box(x, y, a-.012, b-.012, mix(body, '#ffffff', .1 if (i*7+j*3) % 5 == 0 else 0), .004, .5, 1); c.box(x+a*.16, y+b*.16, a*.56, b*.12, '#0e0f10', .002, 0, 0)
            c.text(f'{flats[k % len(flats)]}', x+a*.42, y+b*.52, min(b*.27, a*.3), ink, 'en'); c.box(x+a*.7, y+b*.68, .012, .012, '#d8dadb', .006, .8, 1); k += 1
    return c

# ---------------------------------------------------------------- shapes
class Door:
    def __init__(s, w, h, seed, warm=0.0):
        s.w, s.h, s.r, s.warm = w, h, random.Random(seed), warm; s.v, s.lamps, s.cards, s.glass = [], [], [], []; s.seed = int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16)
    def light(s, p, n):
        """Light from the lamps of this door at a point. The rest of the hall gives some back."""
        o = 0.0
        for (a, b, k) in s.lamps:
            for t in (.15, .5, .85):
                l = np.asarray(a, float)+(np.asarray(b, float)-a)*t-p; d = float(l@l); o += k/3*max(0.0, float(n@l)/math.sqrt(d+1e-9)*.85+.15)/(d+.22)
        return o/(1+.38*o)
    def quad(s, P, c, mat=PAINT, uv=None, cut=None, lit=None, shade=None):
        """Corners in the order bottom left, bottom right, top right, top left, seen from the front."""
        P = np.asarray(P, float); n = np.cross(P[1]-P[0], P[3]-P[0]); L = np.linalg.norm(n)
        if L < 1e-9: return
        n /= L; c = linear(c) if isinstance(c, str) else np.asarray(c, float); a, b = np.linalg.norm(P[1]-P[0]), np.linalg.norm(P[3]-P[0]); nu, nv = cut or (max(1, math.ceil(a/.45)), max(1, math.ceil(b/.45))) if min(a, b) > .12 else (1, 1)
        at = lambda u, v: (P[0]*(1-u)+P[1]*u)*(1-v)+(P[3]*(1-u)+P[2]*u)*v; T = (0, 0, 1, 1) if uv is None else uv[1]
        def corner(u, v):
            p = at(u, v); e = 9.0 if mat == LAMP else (s.light(p+n*.01, n) if lit is None else lit); ao = 1.0 if p[2] > -.02 else max(.16, math.exp(p[2]*.95)) if shade is None else shade
            return [*p, *n, *c, ao, T[0]+(T[2]-T[0])*u, T[3]+(T[1]-T[3])*v, mat+.5*s.warm, e, -1 if uv is None else uv[0]]
        G = [[corner(i/nu, j/nv) for i in range(nu+1)] for j in range(nv+1)]; to = s.glass if mat == GLASS else s.v
        for j in range(nv):
            for i in range(nu): q = (G[j][i], G[j][i+1], G[j+1][i+1], G[j+1][i]); to += [q[k] for k in (0, 1, 2, 0, 2, 3)]
    def box(s, x0, y0, z0, x1, y1, z1, c, mat=PAINT, skip='', cut=None):
        """skip: faces that nobody can see. f front, b back, l left, r right, t top, u under."""
        F = dict(f=[(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)], b=[(x1,y0,z0),(x0,y0,z0),(x0,y1,z0),(x1,y1,z0)], l=[(x0,y0,z0),(x0,y0,z1),(x0,y1,z1),(x0,y1,z0)], r=[(x1,y0,z1),(x1,y0,z0),(x1,y1,z0),(x1,y1,z1)], t=[(x0,y1,z1),(x1,y1,z1),(x1,y1,z0),(x0,y1,z0)], u=[(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)])
        for k, P in F.items():
            if k not in skip: s.quad(P, c, mat, cut=cut)
    def card(s, c, P, mat=PRINT):
        s.cards.append(c); s.quad(P, (1, 1, 1), mat, uv=(len(s.cards)-1, (0, 0, 1, 1)))
    def flat(s, c, x, y, z): s.card(c, [(x,y,z),(x+c.w,y,z),(x+c.w,y+c.h,z),(x,y+c.h,z)])
    def rod(s, p, q, z, wide, deep, c, mat=STEEL):
        """A flat bar between two points of the gate. Nobody sees its back."""
        p, q = np.array(p, float), np.array(q, float); d = q-p; L = math.hypot(*d)
        if L < 1e-4: return
        e = np.array([-d[1], d[0]])/L*wide/2; A, B, C, E = p-e, q-e, q+e, p+e; f, b = z+deep/2, z-deep/2; P = lambda a, z_: (a[0], a[1], z_)
        s.quad([P(A,f),P(B,f),P(C,f),P(E,f)], c, mat, cut=(1,1)); s.quad([P(A,b),P(B,b),P(B,f),P(A,f)], c, mat, cut=(1,1)); s.quad([P(E,f),P(C,f),P(C,b),P(E,b)], c, mat, cut=(1,1))
    def curl(s, pts, z, wide, c, mat=PAINT):
        for a, b in zip(pts, pts[1:]): s.rod(a, b, z, wide, wide, c, mat)
    # ------------------------------------------------------------ parts that several types share
    def bank(s, c, x, sgn, y, z, deep=.07):
        """Letterboxes on a side wall; sgn 1: the left wall. z: the edge towards the street."""
        X, a, b = x+sgn*deep, z, z-c.w; (n, f) = (a, b) if sgn > 0 else (b, a); s.card(c, [(X,y,n),(X,y,f),(X,y+c.h,f),(X,y+c.h,n)]); l, r = min(x, X), max(x, X)
        s.box(l, y, b, r, y+c.h, a, '#8d9397', STEEL, 'b'+('rl' if sgn > 0 else 'rl'))
    def lamp(s, x0, x1, y, z, k=1.0, box=True):
        if box: s.box(x0-.03, y-.012, z-.035, x1+.03, y+.03, z+.035, '#e9ebea', PAINT, 't')
        s.box(x0, y-.035, z-.013, x1, y-.012, z+.013, '#ffffff', LAMP)
    def hall(s, x0, x1, top, z0, wall, dado, floor, steps=8, turn=True):
        """The way in: side walls in two colours, a landing, a flight of stairs, and the wall where it turns."""
        rise, tread, land = .172, .25, z0-.72; end = land-steps*tread; split = 1.15; tail = end-.02
        for x, sgn in ((x0, 1), (x1, -1)):
            for y0, y1, c in ((0, split, dado), (split, top, wall)):
                a, b = (z0, tail) if sgn < 0 else (tail, z0); s.quad([(x,y0,b),(x,y0,a),(x,y1,a),(x,y1,b)], c, cut=(7, 3)) if sgn > 0 else s.quad([(x,y0,b),(x,y0,a),(x,y1,a),(x,y1,b)], c, cut=(7, 3))
        s.quad([(x0,0,0),(x1,0,0),(x1,0,land),(x0,0,land)], floor, cut=(2, 5)); s.quad([(x0,top,tail),(x1,top,tail),(x1,top,z0),(x0,top,z0)], '#f2f1ea', cut=(2, 6)); s.quad([(x0,0,tail),(x1,0,tail),(x1,top,tail),(x0,top,tail)], wall, cut=(2, 4))
        for i in range(steps):
            y, z = i*rise, land-i*tread; s.quad([(x0,y,z),(x1,y,z),(x1,y+rise,z),(x0,y+rise,z)], mix(floor, '#000000', .12), cut=(2, 1)); s.quad([(x0,y+rise,z),(x1,y+rise,z),(x1,y+rise,z-tread),(x0,y+rise,z-tread)], floor, cut=(2, 1)); s.box(x0, y+rise-.012, z-.03, x1, y+rise+.007, z+.012, '#3d4144', PAINT, 'blr')
        a, b = np.array((x1-.07, .92, land+.1)), np.array((x1-.07, .92+steps*rise, end+.1)); k = .018      # handrail
        for u, v in ((np.array((k,0,0)), np.array((0,k,0))), (np.array((0,k,0)), np.array((-k,0,0))), (np.array((-k,0,0)), np.array((0,-k,0)))): s.quad([a+u-v, b+u-v, b+u+v, a+u+v][::-1], '#7b4a2e', cut=(5, 1))
        return land
    def surround(s, look, open_h, jamb, name=None, out=.03, letters='steel', lampover=False, number=None, back=-.36):
        """Stone round the opening, with the name of the building over it in letters that stand out."""
        w, h = s.w, s.h; base, much = look; sd = s.seed % 9999
        if lampover: s.lamps.append(((.2,h-.03,.2),(w-.2,h-.03,.2),.34))
        for x in (0, w-jamb): s.card(stone(jamb, open_h, base, sd+int(x > 0), much), [(x,0,out),(x+jamb,0,out),(x+jamb,open_h,out),(x,open_h,out)])
        inner = mix(base, '#000000', .12)
        for x, k in ((jamb, 1), (w-jamb, -1)): s.quad([(x,0,out),(x,0,back),(x,open_h,back),(x,open_h,out)] if k > 0 else [(x,0,back),(x,0,out),(x,open_h,out),(x,open_h,back)], inner, cut=(2, 4))
        for x, k in ((0, -1), (w, 1)): s.quad([(x,0,-.14),(x,0,out),(x,h,out),(x,h,-.14)] if k < 0 else [(x,0,out),(x,0,-.14),(x,h,-.14),(x,h,out)], inner)
        s.quad([(jamb,open_h,back),(w-jamb,open_h,back),(w-jamb,open_h,out),(jamb,open_h,out)], inner, cut=(2, 1)); s.quad([(0,h,out),(w,h,out),(w,h,-.14),(0,h,-.14)], inner)
        c = stone(w, h-open_h, base, sd+2, much); H = h-open_h
        if name:
            lum = float(linear(base)@[.2126, .7152, .0722])
            if letters == 'steel' and lum > .2 or letters == 'gold' and lum > .3: letters = 'dark'      # letters that one can read
            elif letters == 'dark' and lum < .12: letters = 'steel'
            zh, en = name; ink = {'steel': '#d6dade', 'gold': '#e2b04a', 'dark': '#2b2620'}[letters]; size = min(.24, H*.46, (w-.14)/len(zh)*.92); step = min(.4, (w-.1)/len(zh)) if len(zh) < 5 else size*1.02
            for i, t in enumerate(zh): c.text(t, w/2+(i-(len(zh)-1)/2)*step, H*.4, size, ink, 'li' if s.seed % 3 else 'kai', 1, 1)
            c.text(en.upper(), w/2, H*.4+size*.5+.055, .052, ink, 'serif', .5, 1, fit=w-.1)
        s.flat(c, 0, open_h, out)
        if lampover: s.lamp(.2, w-.2, h-.035, out+.12); s.box(w/2-.02, h-.05, out, w/2+.02, h-.03, out+.1, '#9da1a3')
    def frame(s, x0, x1, y0, y1, z, c, mat, t=.035, deep=.045, mid=()):
        for a, b, p, q in ((x0,x0+t,y0,y1), (x1-t,x1,y0,y1), (x0+t,x1-t,y0,y0+t), (x0+t,x1-t,y1-t,y1)): s.box(a, p, z-deep/2, b, q, z+deep/2, c, mat, cut=(1, 3) if q-p > .5 else (2, 1))
        for y in mid: s.box(x0+t, y, z-deep/2, x1-t, y+t*.8, z+deep/2, c, mat, 'lr', cut=(2, 1))
    def handle(s, x, y, z, c=STEEL): s.box(x-.011, y-.13, z+.04, x+.011, y+.13, z+.062, '#e4e6e8', c); [s.box(x-.008, y+k-.01, z, x+.008, y+k+.01, z+.045, '#c4c7ca', c, 'fb') for k in (-.11, .11)]
    def plate(s, x, y, z, street, number, wide=.36):
        """The plate with street and number, as on Peel Street: Chinese, English, a large number."""
        c = Card(wide, wide*.52, '#b9bdc0'); c.box(0, 0, wide, wide*.52, '#c9cdd0', .015, .4, .7); c.text(street[0], wide/2, wide*.11, wide*.13, '#1c1e20', 'hei', fit=wide*.9); c.text(street[1], wide/2, wide*.235, wide*.095, '#1c1e20', 'en', fit=wide*.9); c.text(str(number), wide/2, wide*.385, wide*.21, '#1c1e20', 'en'); s.box(x, y, z-.012, x+wide, y+c.h, z-.001, '#8d9194', STEEL, 'fb'); s.flat(c, x, y, z)
    def red(s, x, y, z, w=.3, t='出入平安'):
        c = Card(w, w*.36, '#c4231f'); c.d.rectangle([4, 4, c.im.width-5, c.im.height-5], outline='#f2c84b', width=3); c.text(t, w/2, w*.18, w*.21, '#f7d667', 'kai'); s.flat(c, x, y, z)

# ---------------------------------------------------------------- gate patterns, each read from a photo
def bars_lattice(d, x0, x1, y0, y1, z, c, n=10):
    """63 Peel Street, 355 Queen's Road West: upright bars, joined in pairs by short rungs at heights that alternate; between two rungs one bar in three is left out."""
    a = (x1-x0)/n; H = y1-y0
    for i in range(1, n): 
        if i % 3 == 0:
            q = [(0, .36), (.64, 1)] if i % 2 else [(.2, .8)]
            for u, v in q: d.rod((x0+i*a, y0+u*H), (x0+i*a, y0+v*H), z, .014, .02, c)
        else: d.rod((x0+i*a, y0), (x0+i*a, y1), z, .014, .02, c)
    for i in range(3, n, 3):
        for v in ((.36, .64) if i % 2 else (.2, .8)): d.rod((x0+(i-1)*a, y0+v*H), (x0+(i+1)*a, y0+v*H), z, .014, .02, c)
def bars_fan(d, x0, x1, y0, y1, z, c, flip, n=15):
    """5 Water Street: a diagonal splits the panel; level bars on one side, upright bars on the other."""
    W, H = x1-x0, y1-y0; X = (lambda u: x0+u*W) if not flip else (lambda u: x1-u*W)
    for i in range(1, n):
        t = i/n; d.rod((X(0), y0+t*H), (X(t), y0+t*H), z, .013, .02, c)
        if i % 2 == 0: d.rod((X(t), y0), (X(t), y0+t*H), z, .013, .02, c)
    d.rod((X(0), y0), (X(1), y1), z, .016, .022, c)
def bars_chevron(d, x0, x1, y0, y1, z, c, up=True, n=9):
    """16 Upper Station Street, Chiu Kwong Street: slanting bars that meet on an upright in the middle."""
    m, H, W = (x0+x1)/2, y1-y0, (x1-x0)/2; k = W*.8; d.rod((m, y0), (m, y1), z, .02, .022, c)
    for i in range(-3, n+3):
        a = y0+(i+.5)*H/n; b = a+k if up else a-k
        for sg in (-1, 1):
            t0, t1 = 0.0, 1.0
            if b != a:
                u, v = sorted(((y0-a)/(b-a), (y1-a)/(b-a))); t0, t1 = max(t0, u), min(t1, v)
            if t1-t0 > .03: d.rod((m+sg*W*t0, a+(b-a)*t0), (m+sg*W*t1, a+(b-a)*t1), z, .014, .02, c)
def bars_scroll(d, x0, x1, y0, y1, z, c, gold):
    """8 Prince's Terrace: upright bars, on them pairs of curls and a ring in the middle."""
    n = 3; a = (x1-x0)/n; H = y1-y0
    for i in range(1, n): d.rod((x0+i*a, y0), (x0+i*a, y1), z, .014, .014, c, PAINT)
    for i in range(n):
        m = x0+(i+.5)*a; d.rod((m, y0), (m, y1), z-.004, .01, .01, c, PAINT); R = a*.4
        for s_ in (-1, 1):
            for q in (0, 1):
                f = lambda t: (m+s_*R*math.sin(t*math.pi*1.15)*(1-.42*t), (y0+H*(.5-.44*t)) if not q else (y0+H*(.5+.44*t))); L = [f(t/7) for t in range(8)]; e = L[-1]; L += [(m+s_*(R*.42-R*.22*math.cos(t*.9)-R*.1), e[1]+(1 if q else -1)*-(R*.24*math.sin(t*.9))) for t in (1.6, 3.3, 5)]
                d.curl(L, z+.004, .009, gold)
        d.curl([(m+R*.27*math.cos(t*math.pi/4), y0+H/2+R*.27*math.sin(t*math.pi/4)) for t in range(9)], z+.008, .01, gold)

# ---------------------------------------------------------------- the types
STREETS = {'peel': ('卑利街', 'Peel Street'), 'qrw': ('皇后大道西', "Queen's Road West")}
def number(r): return r.randint(7, 188)
def leaf_xy(d, jamb): return jamb, d.w-jamb
def with_plate(d, x0, x1, y0, y1, z, c, mat, fill, plate=(.92, 1.24), sidebar=True):
    """A leaf of the gate: frame, a solid plate at hand height, and the pattern above and below it."""
    xs = x1-.17 if sidebar else x1; d.frame(x0, xs, y0, y1, z, c, mat); p, q = plate; d.box(x0+.035, p, z-.014, xs-.035, q, z+.014, c, mat, 'lr', cut=(3, 1))
    fill(x0+.035, xs-.035, q, y1-.035, z, True); fill(x0+.035, xs-.035, y0+.035, p, z, False)
    if sidebar:
        d.frame(xs, x1, y0, y1, z, c, mat); d.box(xs+.035, p, z-.014, x1-.035, q, z+.014, c, mat, 'lr')
        for a, b in ((q, y1-.035), (y0+.035, p)):
            for i in (1, 2): d.rod((xs+.035+i*(x1-xs-.07)/3, a), (xs+.035+i*(x1-xs-.07)/3, b), z, .013, .02, c, mat)
    d.handle(x0+.09, (p+q)/2, z+.014); return xs
def grille(d, x0, x1, y0, y1, z, c, mat, n=9):
    d.frame(x0, x1, y0, y1, z, c, mat, .03); [d.rod((x0+.03+i*(x1-x0-.06)/n, y0+.03), (x0+.03+i*(x1-x0-.06)/n, y1-.03), z, .013, .02, c, mat) for i in range(1, n)]
WALLS = (('#e9e6da', '#9fb7a6'), ('#efeee8', '#b9c6cc'), ('#e8dfc8', '#c9a987'), ('#efeee8', '#e2e4e2'))
def flats(n, per='AB'): return [f'{f}/F {p}' for f in range(n, 0, -1) for p in per] if per else [f'{f}/F' for f in range(n, 0, -1)]
def setting(d, name, street, no, look, letters='steel', lampover=False, jamb=.1, back=-.36):
    named = d.h > 2.7; top = d.h-.56 if named else d.h-.06; d.surround(look, top, jamb, name if named else None, .03 if named else .02, letters, lampover and named, back=back); return jamb, top, named
def lattice(d, name, street, no):
    d.lamps += [((d.w*.3,d.h-.75,-1.05),(d.w*.7,d.h-.75,-1.05),1.5)]; j, top, named = setting(d, name, street, no, d.r.choice((('#86796c', 13), ('#9a9691', 11), ('#6f6a68', 11))), back=-0.3); x0, x1 = j, d.w-j; z = -.3; c = '#c9ced1'
    wall, dado = d.r.choice(WALLS); d.hall(x0, x1, top, z, wall, dado, '#a9a49a'); t = min(2.02, top-.3); with_plate(d, x0, x1, .02, t, z, c, STEEL, lambda a, b, p, q, z_, u: bars_lattice(d, a, b, p, q, z_, c, max(6, round((b-a)/.082)))); grille(d, x0, x1, t, top, z, c, STEEL); d.lamp(d.w*.3, d.w*.7, top-.01, -1.05)
    d.red(d.w/2-.15, t-.045, z+.03); b = boxes(3, 5, .52, .74, ('#aeb4b8', '#17191b'), flats(5, 'ABC')); d.bank(b, x1, -1, .98, z-.1)
    if not named: d.plate(d.w/2-.17, top-.21, z+.05, street, no, .34)
    else: d.plate(d.w/2-.13, top-.16, z+.05, street, no, .26)
def fan(d, name, street, no):
    d.lamps += [((d.w*.3,d.h-.75,-.62),(d.w*.7,d.h-.75,-.62),1.2), ((d.w*.3,d.h-.75,-1.9),(d.w*.7,d.h-.75,-1.9),.9)]; j, top, named = setting(d, name, street, no, d.r.choice((('#5a2f28', 9), ('#4a3a38', 9), ('#3d4a46', 9))), 'gold', True); x0, x1 = j, d.w-j; z = -.62; c = '#d3d7d9'
    d.hall(x0, x1, top, -.36, '#e9dfcd', '#d9c9b0', '#b7a98f'); t = min(2.02, top-.3); xs = with_plate(d, x0, x1, .02, t, z, c, STEEL, lambda a, b, p, q, z_, u: bars_fan(d, a, b, p, q, z_, c, not u), (.86, 1.16)); grille(d, x0, x1, t, top, z, c, STEEL); d.lamp(d.w*.3, d.w*.7, top-.01, -.45)
    m = Card(x1-x0-.06, .5, '#6f1a1e'); m.d.rectangle([6, 6, m.im.width-7, m.im.height-7], outline='#c9a24a', width=3); d.card(m, [(x0+.03,.012,-.04),(x1-.03,.012,-.04),(x1-.03,.012,-.54),(x0+.03,.012,-.54)])
    n = Card(.34, .15, '#d9b24c'); n.text((name[0] if named else '大廈')+'業主立案法團', .17, .05, .034, '#3a2410', 'hei', fit=.31); n.text('The Incorporated Owners', .17, .1, .026, '#3a2410', 'en', fit=.31); d.flat(n, d.w/2-.17, t+.03, z+.03); d.red(d.w/2-.13, top-.125, -.355, .26, '老少平安')
def chevron(d, name, street, no):
    d.warm = 1.0; d.lamps += [((d.w*.35,d.h-.4 if d.h < 2.7 else d.h-.8,-.85),(d.w*.65,d.h-.4 if d.h < 2.7 else d.h-.8,-.85),1.4)]; j, top, named = setting(d, name, street, no, d.r.choice((('#cfcabd', 5), ('#b9b4a8', 6), ('#c3a99b', 6))), 'dark', back=-0.16); x0, x1 = j, d.w-j; z = -.16; c = '#b7a98a' if d.r.random() < .4 else '#c5cacd'
    wall, dado = d.r.choice(WALLS); d.hall(x0, x1, top, z, wall, dado, '#9c968a'); t = min(2.02, top-.3); d.frame(x0, x1, .02, t, z, c, STEEL); p, q = .82, 1.3; bars_chevron(d, x0+.035, x1-.035, q, t-.035, z, c, True); bars_chevron(d, x0+.035, x1-.035, .055, p, z, c, False); d.box(x0+.035, p, z-.014, x1-.035, q, z+.012, c, STEEL, 'lrf')
    W = x1-x0-.07; b = Card(W, q-p, c); b.box(0, 0, W, q-p, mix(c, '#ffffff', .1), 0, .3, .9); d.warm = 1.0
    for i in range(4):
        x, y = W*(.27 if i % 2 == 0 else .73), .1+.17*(i//2); b.box(x-.1, y, .2, .022, '#111213', .003, 0, 0); b.text(('2/F 二樓', '3/F 三樓', '4/F 四樓', '5/F 五樓')[i], x, y+.055, .036, '#17191b', 'hei')      # the letters go through slots in the gate itself
    b.text(f'{street[0]} {no} 號', W/2, .43, .042, '#17191b', 'hei', fit=W*.7); d.flat(b, x0+.035, p, z+.0125); d.handle(x1-.075, (p+q)/2+.02, z+.012); grille(d, x0, x1, t, top, z, c, STEEL); d.lamp(d.w*.35, d.w*.65, top-.01, -.85)
def scroll(d, name, street, no):
    d.warm = .0; d.lamps += [((d.w*.35,d.h-.35 if d.h < 2.7 else d.h-.8,-1.1),(d.w*.65,d.h-.35 if d.h < 2.7 else d.h-.8,-1.1),1.1)]; j, top, named = setting(d, name, street, no, d.r.choice((('#a9b0a6', 6), ('#c9c4b6', 5), ('#8d8f8e', 7))), 'dark', back=-0.18); x0, x1 = j, d.w-j; z = -.18; c, g = d.r.choice((('#23282c', '#d9cda6'), ('#1f4a3c', '#d8c98f'), ('#5a2b28', '#cfc6b4'), ('#24446a', '#d5d8d6')))
    wall, dado = d.r.choice(WALLS); d.hall(x0, x1, top, z, wall, dado, '#8f8a80'); t = min(2.02, top-.3); d.frame(x0, x1, .02, t, z, c, PAINT, .045); p = .86; bars_scroll(d, x0+.045, x1-.045, p, t-.045, z, c, g); d.box(x0+.045, .06, z-.012, x1-.045, p, z+.012, c, PAINT, 'lr', cut=(2, 2)); d.frame(x0+.09, x1-.09, .13, p-.09, z+.014, mix(c, '#ffffff', .08), PAINT, .018, .016)
    n = Card(.32, .15, '#f3f1ea'); n.text(f'{street[0]}{no}號', .16, .045, .042, '#a3231f', 'hei', fit=.29); n.text(f'{no} {street[1].upper()}', .16, .105, .027, '#a3231f', 'en', fit=.29); d.flat(n, d.w/2-.16, p-.28, z+.026); grille(d, x0, x1, t, top, z, c, PAINT, 6); d.box(x1-.12, 1.0, z+.02, x1-.05, 1.12, z+.035, '#c9b26a', BRONZE); d.lamp(d.w*.35, d.w*.65, top-.01, -1.1)
    e = Card(.075, .3, '#b3221d'); e.d.rectangle([2, 2, e.im.width-3, e.im.height-3], outline='#f2c84b', width=2); [e.text(q, .0375, .045+.07*i, .058, '#f7d667', 'kai') for i, q in enumerate('天官賜福')]; d.flat(e, .013, 1.25, .036 if named else .026)
def open_(d, name, street, no):
    d.lamps += [((d.w*.3,d.h-.75,-.7),(d.w*.7,d.h-.75,-.7),1.5)]; j, top, named = setting(d, name, street, no, d.r.choice((('#bfb7a6', 6), ('#a7b3ae', 6), ('#b58f80', 7))), back=-0.02); x0, x1 = j, d.w-j; wall, dado = d.r.choice(WALLS[:3]); d.hall(x0, x1, top, -.02, wall, dado, '#a29c90', 9); d.lamp(d.w*.3, d.w*.7, top-.01, -.7)
    b = boxes(3, 6, .56, .9, d.r.choice((('#9aa3a6', '#17191b'), ('#4f7f6b', '#f1efe4'), ('#8d9094', '#17191b'))), flats(6, 'ABC')); d.bank(b, x0, 1, .86, -.12)
    n = Card(.2, .28, '#fbfaf3'); n.text('告示', .1, .035, .036, '#1d1f22', 'hei'); [n.box(.03, .075+i*.027, .14-.03*(i % 3), .007, '#8c9094') for i in range(6)]; n.box(.12, .235, .04, .024, '#c4231f', .012); d.card(n, [(x1-.006,1.25,-.6),(x1-.006,1.25,-.4),(x1-.006,1.53,-.4),(x1-.006,1.53,-.6)]); d.plate(d.w/2-.14, top-.17, -.02, street, no, .28)
def glass(d, name, street, no):
    d.warm = 1.0; top_ = d.h-.56 if d.h > 2.7 else d.h-.06; d.lamps += [((d.w*.25,top_-.05,-.6),(d.w*.75,top_-.05,-.6),1.0), ((d.w*.25,top_-.05,-1.7),(d.w*.75,top_-.05,-1.7),1.2)]; j, top, named = setting(d, name, street, no, d.r.choice((('#2c2d30', 7), ('#d8d4ca', 5), ('#5f6468', 7))), 'gold' if d.r.random() < .5 else 'steel', jamb=.09, back=-0.02); x0, x1 = j, d.w-j; z = -.2; zb = -2.5; W = '#e6dccb'
    for x, L in ((x0, [(x0,0,-.02),(x0,0,zb)]), (x1, [(x1,0,zb),(x1,0,-.02)])): (a, b) = L; d.quad([a, b, (b[0],top,b[2]), (a[0],top,a[2])], W, cut=(7, 4))
    d.quad([(x0,0,0),(x1,0,0),(x1,0,zb),(x0,0,zb)], '#c9beab', STEEL, cut=(3, 7)); d.quad([(x0,top,zb),(x1,top,zb),(x1,top,-.02),(x0,top,-.02)], '#f5f1e8', cut=(2, 6)); d.quad([(x0,0,zb),(x1,0,zb),(x1,top,zb),(x0,top,zb)], '#5b4132', cut=(3, 4))
    m = (x0+x1)/2; d.box(m-.3, 0, zb, m+.3, 2.0, zb+.03, '#b9bdc0', STEEL, 'bu', cut=(2, 3)); d.box(m-.004, .02, zb+.03, m+.004, 1.98, zb+.034, '#4a4d50', PAINT, 'b'); d.box(m+.33, 1.02, zb, m+.38, 1.16, zb+.02, '#e2c27a', BRONZE)      # the lift
    b = boxes(4, 7, .72, .84, ('#c2a878', '#2a1d10'), flats(28, '')); a = -.75; d.bank(b, x1, -1, .9, a, .03)
    for y in (.36,): d.box(x0+.02, 0, -1.25, x0+.24, y, -1.03, '#ece7dc', PAINT, 'bu'); 
    for i in range(9): q = i*.7; d.curl([(x0+.13, .36), (x0+.13+.07*math.cos(q), .62+.03*(i % 3)), (x0+.13+.13*math.cos(q), .74+.05*(i % 4))], -1.14+.07*math.sin(q), .022, '#3d7a45')
    t = min(2.12, top-.2); f = d.r.choice(('#b9bdc0', '#a88a55')); k = STEEL if f == '#b9bdc0' else BRONZE; d.frame(x0, x1, 0, top, z, f, k, .03, .05, mid=(t,)); d.quad([(x0+.03,.03,z),(x1-.03,.03,z),(x1-.03,t,z),(x0+.03,t,z)], '#dfe9e6', GLASS, cut=(1, 1)); d.quad([(x0+.03,t+.03,z),(x1-.03,t+.03,z),(x1-.03,top-.03,z),(x0+.03,top-.03,z)], '#dfe9e6', GLASS, cut=(1, 1))
    for y in (.03, t-.07): d.box(x0+.03, y, z-.018, x1-.03, y+.07, z+.018, f, k, 'lr', cut=(2, 1))
    if x1-x0 > 1.5:      # a wide entrance: two doors that swing, and a fixed pane on each side
        g = min(.82, (x1-x0)/2-.05); [d.box(x-.012, .1, z-.02, x+.012, t-.07, z+.02, f, k, 'tu', cut=(1, 3)) for x in (m-g, m, m+g)]; pulls = (m-.075, m+.05)
    else: pulls = (x0+.1,)
    for x in pulls: d.box(x, .75, z+.045, x+.025, 1.45, z+.07, '#e4e6e8', k, cut=(1, 2)); [d.box(x+.005, y, z, x+.02, y+.02, z+.05, f, k, 'fb') for y in (.8, 1.38)]
    c = Card(.09, .2, '#2a2d30'); c.box(.004, .004, .082, .192, '#aeb3b6', .008, .4, 1); c.box(.018, .02, .054, .04, '#26343c', .003); [c.box(.02+.019*(i % 3), .08+.024*(i//3), .013, .015, '#f0f1ef', .003, .8, 0) for i in range(12)]; d.flat(c, d.w-.0905, 1.18, .036 if named else .026)
def bronze(d, name, street, no):
    d.warm = 1.0; top_ = d.h-.56 if d.h > 2.7 else d.h-.06; d.lamps += [((.05,.2,.1),(.05,top_,.1),.16), ((d.w-.05,.2,.1),(d.w-.05,top_,.1),.16)]; j, top, named = setting(d, name, street, no, d.r.choice((('#a79f90', 5), ('#4a4643', 7))), 'gold', jamb=.1, back=-0.25); x0, x1 = j, d.w-j; z = -.15; c = '#a07a4a'
    d.box(x0, 0, z-.1, x1, top, z-.06, '#15171a', PAINT, 'blrtu', cut=(2, 4)); m = (x0+x1)/2; t = top-.02
    for a, b, sg in ((x0, m, 1), (m, x1, -1)):
        d.frame(a, b, .01, t, z, c, BRONZE, .035, .05); n = 22; L = b-a-.07; K = max(4, 2*round(L/.2))
        for i in range(n):      # carved waves, as at 1 Sai Yuen Lane
            y = .06+(t-.12)*(i+.35)/n; q = [(a+.035+L*u/K, y+.03*(1 if u % 2 else -1)*.55) for u in range(K+1)]; d.curl([(x, min(max(v, .06), t-.06)) for x, v in q], z-.02, .034, mix('#6e5236', '#8f6b42', (i%2)*.6), BRONZE)
    for sg in (-1, 1):
        P = [(m+sg*.004, 1.32), (m+sg*.13, 1.3), (m+sg*.105, 1.16), (m+sg*.055, 1.0), (m+sg*.03, .84), (m+sg*.022, .7), (m+sg*.004, .7)]
        for a, b in zip(P[1:-1], P[2:]): q = [(m+sg*.004,a[1],z+.034),(a[0],a[1],z+.034),(b[0],b[1],z+.034),(m+sg*.004,b[1],z+.034)]; d.quad([q[3],q[2],q[1],q[0]] if sg > 0 else [q[2],q[3],q[0],q[1]], '#cda56a', BRONZE, cut=(1, 1))
    for x in (.012, d.w-.022): d.box(x, .1, .03, x+.01, top, .038, '#ffdca0', LAMP, 'b')
def timber(d, name, street, no):
    d.warm = 1.0; j, top, named = setting(d, name, street, no, d.r.choice((('#cfc8b8', 5), ('#b9c0bb', 5))), 'dark', back=-0.25); x0, x1 = j, d.w-j; z = -.2; c = d.r.choice(('#235446', '#5b2a22', '#2c4660')); m = (x0+x1)/2; t = min(2.02, top-.3); d.lamps += [((x0+.1,top-.1,-.5),(x1-.1,top-.1,-.5),.9)]
    d.box(x0, 0, z-.05, x1, .06, z+.05, mix(c, '#000000', .2), PAINT, 'bu')
    for a, b in ((x0, m-.004), (m+.004, x1)):
        d.box(a, .06, z-.05, b, t, z-.022, c, PAINT, 'blrtu', cut=(1, 4)); d.frame(a, b, .06, t, z, c, PAINT, .06, .045, mid=(.62, .98)); w = b-a
        for p, q in ((.14, .58), (1.08, t-.09)): d.box(a+.085, p, z-.03, b-.085, q, z-.006, mix(c, '#ffffff', .07), PAINT, 'b', cut=(1, 2))
        k = Card(.19, .19, '#c4231f'); k.d.rectangle([5, 5, k.im.width-6, k.im.height-6], outline='#f2c84b', width=3); k.text('福', .095, .098, .13, '#f7d667', 'kai'); u, v, R = (a+b)/2, 1.5, .134; d.card(k, [(u,v-R,z+.003),(u+R,v,z+.003),(u,v+R,z+.003),(u-R,v,z+.003)])
        d.curl([((a+b)/2+(.03 if a < m else -.03)+.1*(1 if a < m else -1)+.028*math.cos(i*math.pi/5), 1.02+.028*math.sin(i*math.pi/5)) for i in range(11)], z+.034, .009, '#c9a24a', BRONZE)
    b = Card(.2, .055, '#c9a24a'); b.box(0, 0, .2, .055, '#c9a24a', .004, .5, 1); b.box(.02, .018, .16, .012, '#141210', .002, 0, 0); b.text('信 LETTERS', .1, .042, .017, '#2a1d10', 'hei'); d.flat(b, x0+.06+(m-x0-.12)/2-.1, .78, z+.028)
    grille(d, x0, x1, t, top, z, c, PAINT, 7); d.quad([(x0,t,-.6),(x1,t,-.6),(x1,top,-.6),(x0,top,-.6)], '#e9dcc0'); d.quad([(x0,t,-.25),(x0,t,-.6),(x0,top,-.6),(x0,top,-.25)], '#e9dcc0'); d.quad([(x1,t,-.6),(x1,t,-.25),(x1,top,-.25),(x1,top,-.6)], '#e9dcc0'); d.quad([(x0,top,-.6),(x1,top,-.6),(x1,top,-.25),(x0,top,-.25)], '#e9dcc0')
KINDS = dict(lattice=lattice, fan=fan, chevron=chevron, scroll=scroll, open=open_, glass=glass, bronze=bronze, timber=timber)

# ---------------------------------------------------------------- names
def names(keys, taken=()):
    """A made-up name for each building: two lucky characters that no building on the map of the north shore has. `taken`: characters and English of names in use; no two may sound alike."""
    import shop_names as sn
    n = sn.Names(77); real = '|'.join({q for f in maps() for q in re.findall(r'k="name(?::zh)?" v="([^"]+)"', f)})+'|'.join(sn.taken()[0]); out, had = {}, set(taken)
    for k, tail in keys:
        for i in range(900):
            q = n.make('hardware', 0, f'door{k}{i}'); z, say = q['stem'], q['stem_en'].upper()
            if len(z) == 2 and z not in had and say not in had and len(set(say.split())) == 2 and z not in real: break
        else: raise RuntimeError('no free name')
        had |= {z, say}; out[k] = (z+tail[0], f"{q['stem_en']} {tail[1]}")
    return out
@functools.lru_cache
def maps(): return [(ROOT/'tools/map_source'/f).read_text() for f in ('osm_raw/north_shore.osm', 'sheung_wan.osm')]
TAILS = {'glass': ('軒', 'Residence'), 'bronze': ('居', 'House'), 'fan': ('閣', 'Court')}
def tail(kind, r): return TAILS.get(kind) or r.choice((('樓', 'House'), ('大廈', 'Mansion'), ('樓', 'Building')))

# ---------------------------------------------------------------- out
def pack(cards):
    """All pictures on two sheets, and the place of each. cards: {key: Card}."""
    W, G = 4096, 6; at, x, y, row = {}, G, G, 0
    for k, c in sorted(cards.items(), key=lambda q: (-q[1].im.height, q[0])):
        w, h = c.im.size
        if x+w+G > W: x, y, row = G, y+row+G, 0
        at[k] = (x, y, w, h); x += w+G; row = max(row, h)
    H = -(-(y+row+G)//16)*16; im, up = Image.new('RGB', (W, H), '#808080'), Image.new('RGB', (W, H), 0)
    for k, c in cards.items():
        x, y, w, h = at[k]
        for src, to in ((c.im, im), (c.up, up)): to.paste(src.resize((w+2*G-2, h+2*G-2), Image.NEAREST), (x-G+1, y-G+1)); to.paste(src, (x, y))
    return im, up, {k: (x/W, y/H, w/W, h/H) for k, (x, y, w, h) in at.items()}
def rows(i, d, B, which, at):
    """The corners of a door in its place: point, normal, colour and sky, place on the sheet, material and light. B: right, up, out, corner."""
    a = np.array(getattr(d, which), float).reshape(-1, 15); B = np.asarray(B, float); uv = np.zeros((len(a), 2))
    for j in np.unique(a[:, 14]):
        m = a[:, 14] == j
        if j >= 0: x, y, w, h = at[i, int(j)]; uv[m] = np.c_[x+a[m, 10]*w, y+a[m, 11]*h]
    return np.c_[a[:, :3]@B[:3]+B[3], a[:, 3:6]@B[:3], a[:, 6:10], uv, a[:, 12:14]]
def save(tag, doors, record):
    """The trial row for doors.gd. doors: [(Door, its place)]."""
    OUT.mkdir(parents=True, exist_ok=True); im, up, at = pack({(i, k): c for i, (d, _) in enumerate(doors) for k, c in enumerate(d.cards)})
    im.save(OUT/f'{tag}_paint.png'); up.save(OUT/f'{tag}_relief.png'); parts = [np.concatenate([rows(i, d, B, w, at) for i, (d, B) in enumerate(doors)]).reshape(-1, 3, 14)[:, ::-1].reshape(-1, 14).astype('<f4') for w in ('v', 'glass')]      # Godot wants the corners clockwise
    (OUT/f'{tag}.bin').write_bytes(b''.join(p.tobytes() for p in parts)); (OUT/f'{tag}.json').write_text(json.dumps(dict(solid=len(parts[0]), glass=len(parts[1]), doors=record), ensure_ascii=False, indent=1))
    print(tag, len(doors), 'doors', sum(len(p) for p in parts)//3, 'triangles, most in one door', max(len(d.v)//3 for d, _ in doors), '| sheet', im.size)

# ---------------------------------------------------------------- from afar
FLAT, FINE, BRIGHT = 64, 3, 2.7                          # dots in a metre of the flat picture, finer by this while it is drawn, light that counts as full
def picture(d):
    """The door seen straight on. Paint: its colours without light. Relief: red how much sky gets in, blue the light of its lamps over BRIGHT."""
    k = FLAT*FINE; y0 = -SILL; W, H = round(d.w*FLAT)*FINE, round((d.h-y0)*FLAT)*FINE; deep = np.full((H, W), -1e9); C, L, A = np.zeros((H, W, 3)), np.zeros((H, W)), np.full((H, W), .16); art = [linear(np.asarray(c.im, float)) for c in d.cards]
    for T in np.array(d.v, float).reshape(-1, 3, 15):
        x, y = T[:, 0]*k, (d.h-T[:, 1])*k; det = (x[1]-x[0])*(y[2]-y[0])-(x[2]-x[0])*(y[1]-y[0])
        if det > -1e-6: continue                         # from behind or from the side
        a, b, p, q = max(0, math.floor(x.min())), min(W, math.ceil(x.max())+1), max(0, math.floor(y.min())), min(H, math.ceil(y.max())+1)
        if a >= b or p >= q: continue
        X, Y = np.meshgrid(np.arange(a, b)+.5, np.arange(p, q)+.5); u = ((X-x[0])*(y[2]-y[0])-(x[2]-x[0])*(Y-y[0]))/det; v = ((x[1]-x[0])*(Y-y[0])-(X-x[0])*(y[1]-y[0]))/det; z = T[0, 2]+u*(T[1, 2]-T[0, 2])+v*(T[2, 2]-T[0, 2]); on = (u >= -1e-6) & (v >= -1e-6) & (u+v <= 1+1e-6) & (z > deep[p:q, a:b]+1e-5)
        if not on.any(): continue
        u, v = u[on], v[on]; f = lambda i: T[0, i]+u*(T[1, i]-T[0, i])+v*(T[2, i]-T[0, i]); deep[p:q, a:b][on] = z[on]; L[p:q, a:b][on] = np.minimum(f(13)/BRIGHT, 1); A[p:q, a:b][on] = f(9)
        if T[0, 14] >= 0: s = art[int(T[0, 14])]; C[p:q, a:b][on] = s[np.clip((f(11)*s.shape[0]).astype(int), 0, s.shape[0]-1), np.clip((f(10)*s.shape[1]).astype(int), 0, s.shape[1]-1)]
        else: C[p:q, a:b][on] = T[0, 6:9]
    small = lambda a: a.reshape(H//FINE, FINE, W//FINE, FINE, -1).mean((1, 3)).squeeze(); C, L, A = small(C), small(L), small(A); c = Card(.1, .1, '#000000')
    c.im = Image.fromarray(np.uint8(np.rint(255*np.where(C <= .0031308, C*12.92, 1.055*np.clip(C, 1e-9, 1)**(1/2.4)-.055)))); c.up = Image.fromarray(np.uint8(np.rint(255*np.dstack([A, np.zeros_like(A), L])))); return c

# ---------------------------------------------------------------- into a block
@functools.lru_cache
def lines():
    """The named streets of the district: {name: (lines, a point, the way it runs, where it starts)}. Numbers of houses count along it."""
    from shapely.geometry import MultiLineString
    L = {}
    for e in json.loads((ROOT/'assets/map_data/district.json').read_text())['edges']:
        if e['name'] and not e.get('underpass') and e['a'] != e['b']: L.setdefault(e['name'], []).append([(e['a'][0], e['a'][2]), (e['b'][0], e['b'][2])])
    out = {}
    for k, q in L.items(): P = np.array(q).reshape(-1, 2); m = P.mean(0); way = np.linalg.svd(P-m, full_matrices=False)[2][0]; way = way*(1 if way[np.abs(way).argmax()] > 0 else -1); out[k] = (MultiLineString(q), m, way, float(((P-m)@way).min()))
    return out
def address(p, used):
    """The nearest street and a number for a door: odd on one side, even on the other, growing along the street."""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    o, r, n = (np.array(p[k], float)[[0, 2]] for k in ('corner', 'right', 'normal')); q = o+r*p['w']/2+n*3; name, (L, m, way, start) = min(lines().items(), key=lambda s: s[1][0].distance(Point(q))); near = np.array(nearest_points(L, Point(q))[0].coords[0]); side = way[0]*(q-near)[1]-way[1]*(q-near)[0] > 0
    no = 1+2*int(((q-m)@way-start)/6)+int(side)
    while (name, no) in used: no += 2
    zh = next((g.group(1).strip() for f in maps() if (g := re.search(r'k="name" v="([^"A-Za-z]+) '+re.escape(name)+'"', f))), ''); return (zh, name), no
def choose(P):
    """Which type: old walk-ups have gates and open stairs, buildings with a lift steel gates in marble, towers a lobby or a carved door. Their other stairs have a plain gate. Never the same as a door within 12 m."""
    for i, p in enumerate(P):
        H, r = p['tall'], random.Random('door {} {:.0f} {:.0f}'.format(p['building'], p['corner'][0], p['corner'][2]))
        L = dict(scroll=5, chevron=5 if H < 22 else 0, lattice=2) if p['h'] < 2.7 else dict(lattice=30, chevron=26 if H < 22 else 0, scroll=20, open=16, timber=8) if H < 34 else dict(lattice=3, fan=1) if not p['main'] else dict(fan=40, lattice=35, glass=20) if H < 62 else dict(glass=60, bronze=40)
        for k in L: L[k] /= 1+2*sum(q['kind'] == k for q in P[:i])      # so that every type turns up
        for q in P[:i]:
            if math.dist(q['corner'], p['corner']) < 12 and len([v for v in L.values() if v]) > 1: L.pop(q['kind'], None)
        p['kind'] = r.choices(list(L), list(L.values()))[0]
def dress(block, slots, centre, art=None, record=None):
    """The surfaces of the doors for the levels Near and Mid: StreetDoor and DoorGlass. slots: the places of builder.js in world metres."""
    from check_game import Ground
    art, record = art or ART, record or RECORD; files = [art/f'{block}_door{q}.png' for q in ('', '_relief', '_small', '_relief_small')]; note = record/f'{block}.json'
    P = [dict(building=q['id'], corner=(np.array(q['corner'], float)+np.array(q['normal'], float)*.14).round(3).tolist(), right=q['right'], normal=q['normal'], w=q['w'], h=q['h'], main=q['main'], tall=q['tall']) for q in slots if q['kind'] == 'doors']
    if not P:
        for f in (*files, note): f.unlink(missing_ok=True); f.with_name(f.name+'.import').unlink(missing_ok=True)
        return {}
    choose(P); there = [d for f in sorted(RECORD.glob('block_*.json')) if f.stem != block for d in json.loads(f.read_text())['doors']]; used = {(d['street'][1], d['number']) for d in there}; own = {d['building']: tuple(d['name']) for d in json.loads(note.read_text())['doors']} if note.exists() else {}      # a building keeps its name
    first = {}; [first.setdefault(p['building'], p['kind']) for p in sorted(P, key=lambda p: not p['main'])]; own = {b: n for b, n in own.items() if b in first}
    N = own | names([(b, tail(k, random.Random(b))) for b, k in first.items() if b not in own], {s for n in [d['name'] for d in there]+list(own.values()) for s in (n[0][:2], n[1].rsplit(' ', 1)[0].upper())})
    ground = Ground(*map(int, re.findall(r'-?\d+', block))); D = []
    for p in P:
        o, R, m = (np.array(p[k], float) for k in ('corner', 'right', 'normal')); at = [o+R*u*p['w']+m*z for u in (.05, .5, .95) for z in (.12, .3)]; drop = (o[1]-ground.top(np.array([q[0] for q in at]), np.array([q[2] for q in at])).reshape(3, 2).max(1)).round(2).tolist()
        street, no = address(p, used); used.add((street[1], no)); p.update(name=N[p['building']], street=street, number=no, drop=drop)
        d = make(p['kind'], p['w'], p['h'], '{building} {corner[0]:.0f} {corner[2]:.0f}'.format(**p), p['name'], street, no, drop); p.update(steps=d.steps, triangles=(len(d.v)+len(d.glass))//3); D.append((d, [R, (0, 1, 0), m, o-centre+(0, SILL, 0)]))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(5) as pool: flat = list(pool.map(picture, [d for d, _ in D]))
    im, up, at = pack({(i, k): c for i, (d, _) in enumerate(D) for k, c in enumerate(d.cards)} | {(i, -1): c for i, c in enumerate(flat)}); art.mkdir(parents=True, exist_ok=True); small = lambda a: a.resize((a.width//4, a.height//4), Image.BOX)
    for f, a in zip(files, (im, up, small(im), small(up))):
        a.save(f, optimize=True); g = f.with_name(f.name+'.import')
        if not g.exists(): g.write_text('[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\n\n[deps]\n\n[params]\n\ncompress/mode=2\nmipmaps/generate=true\ndetect_3d/compress_to=0\n')
    afar = []
    for i, (d, B) in enumerate(D):      # one flat picture before the whole door, in front of its stone
        x, y, w, h = at[i, -1]; R, U, m, o = (np.asarray(v, float) for v in B); c = [(0, -SILL, x, y+h), (d.w, -SILL, x+w, y+h), (d.w, d.h, x+w, y), (0, d.h, x, y)]; afar += [[*(o+R*c[j][0]+U*c[j][1]+m*.036), *m, 1, 1, 1, 1, *c[j][2:], FAR + .5*(d.warm > 0), 0] for j in (0, 1, 2, 0, 2, 3)]
    cut = lambda a: (a[:, :3], a[:, 3:6], a[:, 6:10], a[:, 10:12], a[:, 12:14]); afar = np.array(afar, float); solid, panes = (np.concatenate([rows(i, d, B, q, at) for i, (d, B) in enumerate(D)]) for q in ('v', 'glass'))
    record.mkdir(parents=True, exist_ok=True); note.write_text(json.dumps(dict(block=block, names_are='invented, as are the numbers; the streets are real', doors=P), ensure_ascii=False, separators=(',', ':'))+'\n')
    from collections import Counter; print(f"{block}: {len(P)} doors, {len(solid)//3+len(panes)//3:,} triangles, {dict(Counter(p['kind'] for p in P))}, sheet {im.size}", flush=True)
    return {'Near': {'StreetDoor': cut(np.concatenate([solid, afar]))} | ({'DoorGlass': cut(panes)} if len(panes) else {}), 'Mid': {'StreetDoor': cut(afar)}}
SILL, RISE = .045, .18
def make(kind, w, h, seed, name, street, no, drop=(0, 0, 0)):
    """drop: how far the pavement lies under the place, left, middle and right. A stone threshold covers paving that slopes up into the hall; where the way down is more than one step, stone steps go in front."""
    d = Door(w, h-SILL, seed); KINDS[kind](d, name, street, no); low, high = max(drop), min(drop); c = '#a39d92'; d.steps = max(0, math.ceil((high+SILL)/RISE-.35)-1); foot = -low-SILL-.12
    d.box(0, foot, -.14, w, .006, .05, c, PAINT, 'bu', cut=(2, 1)); d.box(.09, -.05, -.4, w-.09, .006, -.14, c, PAINT, 'blrfu', cut=(2, 1))      # 6 mm over the floor of the hall: the engine keeps corners to about 2 mm, and two planes in one place flicker
    for i in range(d.steps): z = .05+.27*i; d.box(0, foot, z, w, -(i+1)*(high+SILL)/(d.steps+1), z+.27, mix(c, '#ffffff', .06*(i % 2)), PAINT, 'bu', cut=(2, 1))
    return d
def flicker():
    """Faces of two looks in one plane, or less than 3.5 mm apart: the engine keeps corners to about 2 mm, so they would flicker."""
    import shapely
    out = []
    for k in KINDS:
        for w, h in ((1.05, 2.97), (1.05, 2.42), (1.75, 2.97), (2.4, 2.97)):
            T = np.array(make(k, w, h, f'{k}{w}', ('合城樓', 'HOP SHING House'), STREETS['peel'], 12, (.1, .1, .1)).v, float).reshape(-1, 3, 15); n = T[:, 0, 3:6]; o = (T[:, 0, :3]*n).sum(1); L = {}
            for i in range(len(T)): L.setdefault(tuple((n[i].round(2)+0.0).tolist()), []).append(i)
            for m, I in L.items():
                u = [a for a in range(3) if a != int(np.argmax(np.abs(m)))]; I.sort(key=lambda i: o[i]); P = [shapely.Polygon(T[i][:, u]).buffer(0) for i in I]
                for a in range(len(I)):
                    for b in range(a+1, len(I)):
                        if o[I[b]]-o[I[a]] > .0035: break
                        if (np.allclose(T[I[a], 0, 6:9], T[I[b], 0, 6:9]) and T[I[a], 0, 14] == T[I[b], 0, 14]) or P[a].intersection(P[b]).area < 1e-3: continue
                        out.append((k, w, h, m, round(float(o[I[a]]), 3), round(float(P[a].intersection(P[b]).area), 4)))
    return out
def row():
    out, rec = [], []; N = names([(k, tail(k, random.Random(k))) for k in KINDS]); st = [STREETS['peel'], STREETS['qrw']]
    for r, h in enumerate((2.97, 2.42)):
        for i, k in enumerate(KINDS):
            d = make(k, 1.05, h, f'{k}{r}', N[k], st[i % 2], number(random.Random(k+'n'))); x = i*2.1; o = (x, 0, -r*30); out.append((d, [(1,0,0),(0,1,0),(0,0,1),(x, SILL, -r*30)])); rec.append(dict(kind=k, corner=o, right=(1,0,0), normal=(0,0,1), w=1.05, h=h, name=N[k], triangles=len(d.v)//3))
    x = 0
    for k, w in (('lattice', 1.7), ('fan', 1.6), ('glass', 2.6), ('bronze', 1.9)):      # as wide as in the photos
        d = make(k, w, 2.97, f'{k}w', N[k], st[0], number(random.Random(k+'n'))); out.append((d, [(1,0,0),(0,1,0),(0,0,1),(x, SILL, -60)])); rec.append(dict(kind=k+'_wide', corner=(x, 0, -60), right=(1,0,0), normal=(0,0,1), w=w, h=2.97, name=N[k], triangles=len(d.v)//3)); x += w+1.6
    save('row', out, rec)
if __name__ == '__main__':
    row() if sys.argv[1:] == ['row'] else print('flicker:', flicker() or 'nothing')
