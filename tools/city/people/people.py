"""Simple 3D people for the streets: the same six people in six styles, to pick one.

  python tools/city/people/people.py      build every model into captures/people/people.json
Units are metres, y is up, and everyone faces +z. Colours sit on the vertices, so one material draws everybody.
"""
import base64, json, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/people'
def rgb(h): h = h.lstrip('#'); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
def mix(a, b, t): return '#%02x%02x%02x' % tuple(round(x+(y-x)*t) for x, y in zip(rgb(a), rgb(b)))

class Mesh:
    """part: 0 body, 1 and 2 legs, 3 and 4 arms, 5 the ball of a ball and cone. Legs and arms swing around their top end (pivot)."""
    def __init__(self): self.v, self.part, self.pivot = [], 0, 0.
    def tri(self, a, b, c, na, nb, nc, col):
        q = rgb(col)
        for p, n in ((a, na), (b, nb), (c, nc)): self.v.append((*p, *n, *q, self.part, self.pivot))
    def grid(self, P, N, col):
        """P, N: rows x columns x 3. col: a colour, or a function of (row, column)."""
        for i in range(len(P)-1):
            for j in range(len(P[0])-1):
                c = col(i, j) if callable(col) else col
                a, b, d, e = P[i][j], P[i][j+1], P[i+1][j+1], P[i+1][j]; na, nb, nd, ne = N[i][j], N[i][j+1], N[i+1][j+1], N[i+1][j]
                if np.linalg.norm(np.subtract(a, b)) > 1e-6: self.tri(a, d, b, na, nd, nb, c)
                if np.linalg.norm(np.subtract(e, d)) > 1e-6: self.tri(a, e, d, na, ne, nd, c)
    def lathe(self, pts, col, at=(0, 0, 0), sx=1, sz=1, seg=24):
        """Turned on a lathe, like a chess piece. pts: (radius, height) from the bottom up. col may be a function of (height, angle in degrees, 0 = front)."""
        pts = [np.array(p, float) for p in pts]; seg_n = []
        for a, b in zip(pts, pts[1:]): d = b-a; n = np.array([d[1], -d[0]]); seg_n.append(n/(np.linalg.norm(n)+1e-9))
        th = [2*math.pi*j/seg for j in range(seg+1)]
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            near = lambda n, o: (n+o)/np.linalg.norm(n+o) if n @ o > .72 else n
            na = near(seg_n[i], seg_n[i-1]) if i else seg_n[i]; nb = near(seg_n[i], seg_n[i+1]) if i < len(seg_n)-1 else seg_n[i]
            P = [[(at[0]+p[0]*math.sin(t)*sx, at[1]+p[1], at[2]+p[0]*math.cos(t)*sz) for t in th] for p in (b, a)]
            def nn(n, t): v = np.array([n[0]*math.sin(t)/sx, n[1], n[0]*math.cos(t)/sz]); return tuple(v/np.linalg.norm(v))
            N = [[nn(n, t) for t in th] for n in (nb, na)]
            y = (a[1]+b[1])/2
            self.grid(P, N, (lambda _, j: col(y, ((j+.5)*360/seg+180) % 360-180)) if callable(col) else col)
    def blob(self, at, size, col, e=1., seg=16, rings=10, rot=0, tilt=0):
        """A ball that can be stretched (size = half widths). e below 1 makes it boxier, down to a rounded box."""
        f = lambda w: math.copysign(abs(w)**e, w); g = lambda w: math.copysign(abs(w)**(2-e), w)
        cr, sr, ct, st = math.cos(rot), math.sin(rot), math.cos(tilt), math.sin(tilt)
        def turn(p): x, y, z = p; y, z = y*ct-z*st, y*st+z*ct; return (x*cr+z*sr, y, -x*sr+z*cr)
        P, N = [], []
        for i in range(rings+1):
            u = math.pi/2-math.pi*i/rings; P.append([]); N.append([])
            for j in range(seg+1):
                w = 2*math.pi*(j+.5)/seg; c, s, k, l = math.cos(u), math.sin(u), math.sin(w), math.cos(w)
                p = (size[0]*f(c)*f(k), size[1]*f(s), size[2]*f(c)*f(l)); n = np.array([g(c)*g(k)/size[0], g(s)/size[1], g(c)*g(l)/size[2]]); n = n/(np.linalg.norm(n)+1e-9)
                p, n = turn(p), turn(n); P[-1].append(tuple(a+b for a, b in zip(p, at))); N[-1].append(n)
        self.grid(P, N, col)
    def tube(self, path, r, col, seg=8, closed=False, r2=None):
        path = [np.array(p, float) for p in path]; n = len(path); P, N, u = [], [], None
        for i, p in enumerate(path):
            a = path[(i-1) % n] if closed or i else p; b = path[(i+1) % n] if closed or i < n-1 else p
            t = (b-a)/np.linalg.norm(b-a); h = np.array([0, 0, 1.]) if abs(t[2]) < .8 else np.array([1., 0, 0]); u = np.cross(t, h) if u is None else u-t*(u @ t)   # carried along the tube, so that it never twists
            u = u/np.linalg.norm(u); w = np.cross(t, u)
            k = r+(r2-r)*i/(n-1) if r2 is not None else r
            dirs = [math.cos(2*math.pi*j/seg)*u-math.sin(2*math.pi*j/seg)*w for j in range(seg+1)]; P.append([tuple(p+d*k) for d in dirs]); N.append([tuple(d) for d in dirs])
        if closed: P.append(P[0]); N.append(N[0])
        self.grid(P, N, col)
    def limb(self, a, b, r, col, r2=None, seg=10):
        r2 = r if r2 is None else r2; self.tube([a, b], r, col, seg, r2=r2); self.blob(a, (r,)*3, col, seg=seg, rings=6); self.blob(b, (r2,)*3, col, seg=seg, rings=6)
    def plate(self, pts, z0, z1, col, side=None):
        """A flat card. pts: outline (x, y), convex, anticlockwise from the front."""
        c = np.mean(pts, axis=0); n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i+1) % n]; s = np.array([b[1]-a[1], a[0]-b[0], 0.]); s = tuple(s/(np.linalg.norm(s)+1e-9))
            self.tri((*c, z1), (*a, z1), (*b, z1), *[(0, 0, 1)]*3, col); self.tri((*c, z0), (*b, z0), (*a, z0), *[(0, 0, -1)]*3, col)
            A, B, C, D = (*a, z0), (*b, z0), (*b, z1), (*a, z1); k = side or col; self.tri(A, B, C, s, s, s, k); self.tri(A, C, D, s, s, s, k)
    def leg(self, k, pivot): self.part, self.pivot = 1+(k > 0), pivot; return self
    def arm(self, k, pivot): self.part, self.pivot = 3+(k > 0), pivot; return self
    def body(self): self.part, self.pivot = 0, 0.; return self
    def pack(self):
        v = np.array(self.v); q = np.zeros(len(v), dtype=[('p','<i2',3),('g','<i2'),('n','i1',4),('c','u1',4)])
        q['p'] = np.round(v[:,:3]*8192); q['g'] = np.round(v[:,10]*8192); q['n'][:,:3] = np.round(v[:,3:6]*127); q['c'][:,:3] = v[:,6:9]; q['c'][:,3] = v[:,9]
        u, ix = np.unique(q, return_inverse=True); assert len(u) < 65536
        return dict(v=base64.b64encode(u.tobytes()).decode(), i=base64.b64encode(ix.astype('<u2').tobytes()).decode(), n=len(u), t=len(v)//3, h=round(float(v[:,1].max()), 3), low=round(float(v[:,1].min()), 3))

def curve(pts, n=5):
    """A smooth line through the points (radius, height)."""
    p = [np.array(q, float) for q in pts]; p = [2*p[0]-p[1]]+p+[2*p[-1]-p[-2]]; o = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]): o += [tuple(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3)) for t in np.arange(n)/n]
    return [(max(r, 0), y) for r, y in o+[tuple(p[-2])]]
def radius(prof, k=1):
    """How wide a body is at a height: (sideways, front to back)."""
    return lambda y: (lambda q: (q, q*k))(float(np.interp(y, [b for _, b in prof], [a for a, _ in prof])))
def ball(r, y, n=9, a0=-90, a1=90): return [(r*math.cos(math.radians(a)), y+r*math.sin(math.radians(a))) for a in np.linspace(a0, a1, n)]

# the six people. Shirts, trousers and bags follow the photos listed in report.py
PEOPLE = [
 dict(id='office', name='Office worker', h=1.70, skin='#e9b98c', hair='#2a2426', cut='short', top='#dfeaf3', low='#2c3547', shoe='#1c1c22', item='brief', extra='#1d1d24'),
 dict(id='aunt', name='Auntie', h=1.52, skin='#eebf94', hair='#5a3a34', cut='perm', top='#c23a4e', low='#4b3f5c', shoe='#33303a', item='carrier', extra='#f27aa0'),
 dict(id='student', name='Student', h=1.58, skin='#f0c69c', hair='#1f1c20', cut='bob', top='#f7f4ea', low='#7d858f', shoe='#1c1c22', item='pack', extra='#20305a'),
 dict(id='builder', name='Builder', h=1.70, skin='#c98f62', hair='#241f1f', cut='helmet', top='#f2c21f', low='#2b2d33', shoe='#6b4a2c', item='tools', extra='#e8622a'),
 dict(id='hiker', name='Hiker', h=1.63, skin='#dba679', hair='#a9a6a0', cut='cap', top='#2476c9', low='#6d6a58', shoe='#8a3b2c', item='bigpack', extra='#d9d23a'),
 dict(id='shopper', name='Passer-by', h=1.65, skin='#efc297', hair='#33241f', cut='bun', top='#1f8a5b', low='#23262e', shoe='#d8d4c8', item='cross', extra='#141418')]

def head_top(m, p, c, R, k=1.):
    """Hair or hat for a round head at c with radius R."""
    x, y, z = c; H = p['hair']; s = 18
    if p['cut'] in ('short','cap','helmet','bun','bob'):
        m.blob((x, y+R*.13, z-R*.2), (R*1.03, R*.98, R*.98), H, seg=s)
    if p['cut'] == 'bob': m.blob((x, y-R*.18, z-R*.36), (R*1.08, R*.86, R*.76), H, seg=s)
    if p['cut'] == 'bun': m.blob((x, y+R*.95, z-R*.62), (R*.4,)*3, H, seg=12, rings=8)
    if p['cut'] == 'perm':
        for a, e, q in [(i*45, 8, .46) for i in range(1, 8)]+[(i*60+30, 50, .5) for i in range(6)]+[(0, 90, .5)]:
            a, e = math.radians(a), math.radians(e); m.blob((x+R*.86*math.sin(a)*math.cos(e), y+R*.16+R*.86*math.sin(e), z-R*.08+R*.86*math.cos(a)*math.cos(e)), (R*q,)*3, H, seg=10, rings=7)
    if p['cut'] in ('cap','helmet'):
        col = '#c8372d' if p['cut'] == 'cap' else '#f7f5ec'
        m.lathe([(R*1.12, 0)]+[(R*1.1*math.cos(math.radians(a)), R*.98*math.sin(math.radians(a))) for a in np.linspace(6, 90, 7)], col, (x, y+R*.33, z-R*.06), seg=s)
        if p['cut'] == 'cap': m.blob((x, y+R*.36, z+R*1.0), (R*.72, R*.07, R*.62), mix(col, '#000000', .15), seg=14, rings=6)
        else: m.lathe([(R*1.05, -.012), (R*1.34, -.012), (R*1.34, .012), (R*1.05, .03)], mix(col, '#000000', .08), (x, y+R*.33, z-R*.02), seg=s)
def face(m, c, R, d=.92, gap=.36, y=-.04, size=.105):
    for k in (-1, 1): m.blob((c[0]+k*R*gap, c[1]+R*y, c[2]+R*d), (R*size, R*size*1.35, R*.07), '#2a1d1b', seg=10, rings=6)
def things(m, p, r, ys, hand=None, boxy=False):
    """What the person carries. r(y): body radius (side, front) at a height. ys: shoulder, waist and hand heights."""
    sh, wa, ha = ys; X = p['extra']; it = p['item']; hand = hand or (r(ha-.17)[0]+.05, ha, .02)
    front = lambda x, y: r(y)[1]*(1 if boxy else math.sqrt(max(.05, 1-(x/r(y)[0])**2)))+.013   # where the chest is, at a sideways position x
    if it == 'brief': m.blob((hand[0], hand[1]-.17, hand[2]), (.045, .12, .17), X, .3, 16, 10); m.tube([(hand[0], hand[1]-.06, -.05+hand[2]), (hand[0], hand[1], -.03+hand[2]), (hand[0], hand[1], .03+hand[2]), (hand[0], hand[1]-.06, .05+hand[2])], .011, X, 6)
    if it == 'carrier': m.lathe([(0, 0), (.09, .005), (.125, .06), (.12, .17), (.05, .27), (.03, .3)], X, (hand[0], hand[1]-.3, hand[2]), .72, 1.1, 14); m.tube([(hand[0], hand[1]-.02, hand[2]-.02), (hand[0], hand[1]+.04, hand[2]), (hand[0], hand[1]-.02, hand[2]+.02)], .012, X, 6)
    if it in ('pack','bigpack'):
        y, big = (sh+wa)/2+.02, it == 'bigpack'; s = (.15, .19, .085) if not big else (.19, .27, .12); m.blob((0, y+(.05 if big else 0), -r(y)[1]-s[2]*.72), s, X, .45, 18, 12); m.blob((0, y-.06, -r(y)[1]-s[2]*1.6), (s[0]*.66, s[1]*.4, .035), mix(X, '#000000', .22), .5, 14, 8)
        if big: m.blob((0, y+.38, -r(y)[1]-.07), (.2, .06, .06), '#3f7f4a', .8, 14, 8)
        for k in (-1, 1):
            x = k*r(sh)[0]*.5; m.tube([(x, sh-.02, -front(x, sh)), (x, sh+.02, -front(x, sh)*.5), (x, sh+.02, front(x, sh)*.5)]+[(x, h, front(x, h)) for h in np.linspace(sh, wa+.04, 8)], .017, mix(X, '#000000', .2), 6)
    if it == 'tools':
        if not boxy: m.lathe([(r(wa)[0]+.004, -.035), (r(wa)[0]+.022, -.035), (r(wa)[0]+.022, .035), (r(wa)[0]+.004, .035)], '#6b4326', (0, wa, 0), 1, (r(wa)[1]+.02)/(r(wa)[0]+.02), 22)
        for k in (-1, 1): m.blob((k*(r(wa)[0]+.03), wa-.08, .02), (.035, .085, .07), '#8a5a32', .4, 12, 8)
        m.tube([(-(r(wa)[0]+.04), wa-.02, .05), (-(r(wa)[0]+.05), wa+.09, .05)], .013, X, 6)
    if it == 'cross':
        N = 26; path = []
        for j in range(N): a = 2*math.pi*j/N; y = (sh+wa)/2-.03+(sh-wa)*.56*math.sin(a+.0); q = r(y); e = .3 if boxy else 1; f = lambda v: math.copysign(abs(v)**e, v); path.append((-(q[0]+.012)*f(math.sin(a)), y, (q[1]+.012)*f(math.cos(a))))
        m.tube(path, .014, X, 6, True); m.blob((r(wa)[0]+.03, wa-.05, .02), (.05, .1, .12), X, .4, 14, 8)

def chess(p):
    """A turned wooden piece. Each kind of person has its own outline, as pieces in a set do."""
    m = Mesh(); H = p['h']; R = .165; cy = H-R-.05
    if p['id'] == 'aunt': cy -= .06
    shape = {'office':(.23,.095,.135),'aunt':(.29,.17,.2),'student':(.23,.11,.14),'builder':(.27,.165,.2),'hiker':(.26,.14,.17),'shopper':(.24,.105,.145)}[p['id']]
    B, wst, sho = shape; neck = cy-R*.86; w = neck*.56
    foot = [(0, 0), (B, 0), (B, .035), (B-.012, .055), (B-.03, .06), (B-.02, .085), (B-.045, .115)]
    low = curve([(B-.05, .115), ((B+wst)/2-.02, .3), (wst+.012, w-.12), (wst, w)], 6); up = curve([(wst+.012, w+.03), (wst+.018, w+.12), (sho, neck-.16), (sho*.62, neck-.05)], 6)
    m.lathe(foot, mix(p['low'], '#000000', .25)); m.lathe(low, p['low']); m.lathe([(wst+.002, w-.005), (wst+.028, w+.002), (wst+.028, w+.028), (wst+.01, w+.036)], mix(p['top'], '#ffffff', .35))
    m.lathe(up, p['top']); m.lathe([(sho*.6, neck-.055), (sho+.012, neck-.04), (sho+.016, neck-.018), (sho*.55, neck+.012), (.06, neck+.05)], mix(p['top'], '#ffffff', .35))
    c = (0, cy, 0); m.blob(c, (R,)*3, p['skin'], seg=24, rings=16); head_top(m, p, c, R); face(m, c, R)
    r = radius(low+up)
    things(m, p, r, (neck-.12, w+.03, w-.05)); return m
def peg(p):
    """A wooden peg doll: one plain shape, with the clothes painted on."""
    m = Mesh(); H = p['h']; R = .215; cy = H-R-.03-(.05 if p['cut'] == 'perm' else 0); top = cy-R*.8; w = top*.5; rb = {'aunt':.235,'builder':.23,'hiker':.225}.get(p['id'], .205)
    ys = [0, .05, .11, w-.03, w, w+.05, top*.62, top*.68, top-.12, top-.05]; prof = [(0, 0), (rb*.9, 0)]+[(rb*(.96+.04*min(1, y/.2))*(1 if y < top*.7 else 1-.35*((y-top*.7)/(top*.3))**2), y) for y in ys[1:]]+[(rb*.46, top+.03)]
    D = lambda c, t: mix(c, '#000000', t)
    def paint(y, a):
        s = abs(a)
        if y < .08: return p['shoe'] if s < 150 else D(p['low'], .1)
        if 74 < s < 106 and y > w-.03: return p['skin'] if y < w+.05 else D(p['top'], .16)
        if y < w: return D(p['low'], .22) if s < 6 and y < w-.03 else p['low']
        if y < w+.05: return '#6b4326' if p['item'] == 'tools' else D(p['low'], .3)
        if y > top-.12: return p['skin'] if s < 18 else mix(p['top'], '#ffffff', .4)
        if s < 6: return D(p['top'], .18)
        return p['top']
    m.lathe(prof, paint, seg=60); c = (0, cy, 0); m.blob(c, (R, R*.96, R), p['skin'], seg=24, rings=16); head_top(m, p, c, R); face(m, c, R, size=.1)
    for k in (-1, 1): m.blob((k*R*.58, cy-R*.24, R*.8), (R*.14, R*.1, R*.05), '#e88a78', seg=10, rings=6, rot=k*.6)
    things(m, p, radius(prof), (top-.1, w+.03, w-.02)); return m
def cutout(p):
    """A flat printed figure on a stand, like the boards in the shop windows."""
    m = Mesh(); H = p['h']; cream = '#fff3da'; lay = [0]; R = .185; cy = H-R-.03-(.05 if p['cut'] == 'perm' else 0); sh = cy-R-.0; hip = sh*.5; wide = {'aunt':.2,'builder':.2}.get(p['id'], .17)
    def oval(x, y, a, b, n=22, rot=0): return [(x+a*math.cos(t)*math.cos(rot)-b*math.sin(t)*math.sin(rot), y+a*math.cos(t)*math.sin(rot)+b*math.sin(t)*math.cos(rot)) for t in np.linspace(0, 2*math.pi, n, False)]
    def bar(x0, y0, x1, y1, w): d = np.array([x1-x0, y1-y0]); a = math.atan2(d[1], d[0]); return [(x0+w*math.cos(a+t), y0+w*math.sin(a+t)) for t in np.linspace(math.pi/2, 3*math.pi/2, 7)]+[(x1+w*math.cos(a+t), y1+w*math.sin(a+t)) for t in np.linspace(-math.pi/2, math.pi/2, 7)]
    def grow(q, g): c = np.mean(q, axis=0); n = len(q); o = []
    def out(q, g):
        o, n = [], len(q)
        for i in range(n):
            a, b, c = np.array(q[i-1]), np.array(q[i]), np.array(q[(i+1) % n]); e, f = b-a, c-b; u = np.array([e[1], -e[0]])/(np.linalg.norm(e)+1e-9); v = np.array([f[1], -f[0]])/(np.linalg.norm(f)+1e-9); s = u+v; s /= np.linalg.norm(s)+1e-9; o.append(tuple(b+s*g/max(.6, s @ u)))
        return o
    def put(q, col, sides=3, edge=True):
        lay[0] += 1; z = .013+lay[0]*.0011
        if edge: m.plate(out(q, .026), -.013, .013, cream, '#c9a877')
        if sides & 1: m.plate(q, 0, z, col)
        if sides & 2: m.plate(q, -z, 0, col)
    it, X = p['item'], p['extra']
    if it in ('pack','bigpack'): put(oval(0, sh-.2, .2 if it == 'pack' else .25, .2 if it == 'pack' else .29), X, 1)
    if p['cut'] == 'bob': put(oval(0, cy-.03, R*1.12, R*1.1), p['hair'], 3)
    for k in (-1, 1): put(bar(k*.075, hip, k*.085, .1, .062), p['low']); put(oval(k*.1, .075, .085, .04), p['shoe'])
    put([(wide*.98, hip-.05), (wide*.92, sh-.09), (wide*.55, sh-.005), (-wide*.55, sh-.005), (-wide*.92, sh-.09), (-wide*.98, hip-.05)], p['top'])
    for k in (-1, 1): put(bar(k*wide*.95, sh-.1, k*(wide+.075), hip+.05, .045), mix(p['top'], '#000000', .1)); put(oval(k*(wide+.08), hip+.005, .045, .045), p['skin'])
    if it == 'tools': put([(wide, hip-.05), (wide, hip+.02), (-wide, hip+.02), (-wide, hip-.05)], '#6b4326', 3, False); [put(bar(k*wide*.8, hip-.03, k*wide*.8, hip-.12, .045), '#8a5a32') for k in (-1, 1)]
    if it == 'cross': put(bar(-wide*.62, sh-.05, wide*.8, hip+.03, .014), X, 3, False); put(oval(wide*.98, hip-.02, .1, .08), X)
    if it == 'brief': put([(wide+.24, hip-.27), (wide+.24, hip-.06), (wide-.06, hip-.06), (wide-.06, hip-.27)], X)
    if it == 'carrier': put([(wide+.21, hip-.3), (wide+.11, hip-.01), (wide+.05, hip-.01), (wide-.05, hip-.3)], X)
    if it == 'pack': put(oval(0, sh-.24, .16, .19), X, 2, False); [put(bar(k*.1, sh-.03, k*.115, sh-.26, .016), X, 1, False) for k in (-1, 1)]
    if it == 'bigpack': put(oval(0, sh-.2, .24, .28), X, 2, False); [put(bar(k*.1, sh-.03, k*.115, sh-.26, .018), mix(X, '#000000', .2), 1, False) for k in (-1, 1)]
    if p['cut'] == 'perm':
        for a in range(0, 360, 40): put(oval(R*.92*math.sin(math.radians(a)), cy+.05+R*.86*math.cos(math.radians(a)), .075, .075, 14), p['hair'])
    if p['cut'] == 'bun': put(oval(0, cy+R*1.02, .07, .07), p['hair'])
    put(oval(0, cy, R, R), p['skin']); put(oval(0, cy, R, R), p['hair'], 2, False)
    if p['cut'] != 'helmet' or 1: put([(R*math.cos(t), cy+R*math.sin(t)) for t in np.linspace(math.radians(24), math.radians(156), 16)], p['hair'], 1, False)
    if p['cut'] in ('cap','helmet'):
        c = '#c8372d' if p['cut'] == 'cap' else '#f7f5ec'; put([(R*1.06*math.cos(t), cy+.05+R*1.0*math.sin(t)) for t in np.linspace(0, math.pi, 18)], c); put(bar(-R*1.0, cy+.05, R*1.0, cy+.05, .02) if p['cut'] == 'helmet' else bar(-R*.3, cy+.055, R*1.1, cy+.055, .024), mix(c, '#000000', .16))
    for k in (-1, 1): put(oval(k*.065, cy-.02, .019, .026, 12), '#2a1d1b', 1, False); put(oval(k*.105, cy-.07, .026, .018, 12), '#e88a78', 1, False)
    m.lathe([(0, 0), (.2, 0), (.2, .02), (.17, .045), (0, .05)], '#c9a877', seg=28, sz=.7); return m
def bean(p):
    """One soft shape with short legs. The head is part of the body."""
    m = Mesh(); H = p['h']*.86; b = {'aunt':.29,'builder':.285,'hiker':.28}.get(p['id'], .255); y0 = .2; top = H-(.06 if p['cut'] in ('perm','bun') else .02); w = y0+(top-y0)*.3
    def yy(t): return y0+(top-y0)*t
    prof = curve([(0, y0), (b*.75, y0+.015), (b*.98, yy(.16)), (b, yy(.3)), (b*.96, yy(.5)), (b*.9, yy(.68)), (b*.74, yy(.86)), (b*.4, yy(.97)), (0, top)], 5)
    m.lathe(prof, lambda y, a: p['low'] if y < w else p['top'] if y < yy(.6) else (p['hair'] if y > yy(.86) or abs(a) > 82 and p['cut'] != 'perm' else p['skin']), seg=36)
    r = radius(prof[4:])
    c = (0, yy(.72), 0); R = b*.9
    for k in (-1, 1): m.blob((k*.085, c[1]+.01, r(c[1])[1]*.965), (.024, .034, .014), '#2a1d1b', seg=10, rings=6); m.blob((k*.15, c[1]-.05, r(c[1])[1]*.83), (.03, .02, .02), '#e88a78', seg=10, rings=6, rot=k*.6)
    if p['cut'] == 'perm':
        for a, e in [(i*45, 5) for i in range(1, 8)]+[(i*60, 48) for i in range(6)]+[(0, 90)]: a, e = math.radians(a), math.radians(e); m.blob((.2*math.sin(a)*math.cos(e), yy(.86)+.17*math.sin(e), .2*math.cos(a)*math.cos(e)-.02), (.105,)*3, p['hair'], seg=10, rings=7)
    if p['cut'] == 'bun': m.blob((0, top+.02, -.05), (.075,)*3, p['hair'], seg=12, rings=8)
    if p['cut'] in ('cap','helmet'): head_top(m, dict(p, hair=p['hair']), (0, yy(.8), 0), R*.9)
    for k in (-1, 1):
        m.leg(k, y0+.06); m.limb((k*.11, y0+.06, 0), (k*.11, .09, 0), .072, p['low']); m.blob((k*.11, .05, .035), (.075, .05, .115), p['shoe'], .8)
        m.arm(k, yy(.5)); m.limb((k*(b*.93), yy(.5), 0), (k*(b+.075), yy(.33), .03), .052, mix(p['top'], '#000000', .08)); m.blob((k*(b+.085), yy(.29), .035), (.05,)*3, p['skin'], seg=10, rings=7)
    m.body(); things(m, p, r, (yy(.585), w+.02, w), hand=(b+.1, yy(.27), .04)); return m
def toy(p):
    """A small toy figure with a big head and separate arms and legs. Closest to the people in the game now."""
    m = Mesh(); H = p['h']; R = .2; cy = H-R-.03-(.05 if p['cut'] == 'perm' else 0); sh = cy-R*.92; hip = sh*.47; w = {'aunt':.2,'builder':.205}.get(p['id'], .175); D = w*.66
    chest = curve([(.6*w, hip-.06), (w*.98, hip-.02), (w*.94, hip+.12), (w*1.05, sh-.12), (w*.72, sh-.03), (.05, sh+.01)], 5); m.lathe(chest, lambda y, a: p['low'] if y < hip+.02 else p['top'], sz=D/w, seg=28)
    m.lathe([(.055, sh-.03), (.055, cy-R*.7)], p['skin'], seg=12); c = (0, cy, 0); m.blob(c, (R, R*.98, R*.96), p['skin'], seg=24, rings=16); head_top(m, p, c, R); face(m, c, R, .9)
    m.blob((0, cy-R*.2, R*.95), (R*.1, R*.09, R*.12), mix(p['skin'], '#c4553a', .22), seg=10, rings=6)
    for k in (-1, 1): m.blob((k*R*.98, cy-R*.05, 0), (R*.13, R*.2, R*.16), p['skin'], seg=10, rings=6)
    for k in (-1, 1):
        m.leg(k, hip); m.limb((k*w*.48, hip, 0), (k*w*.5, .1, 0), .068, p['low'], .058); m.blob((k*w*.52, .05, .035), (.066, .05, .12), p['shoe'], .8)
        m.arm(k, sh-.07); m.limb((k*w*1.02, sh-.08, 0), (k*(w+.085), hip+.12, .02), .05, mix(p['top'], '#000000', .06), .043); m.limb((k*(w+.085), hip+.12, .02), (k*(w+.09), hip+.02, .045), .034, p['skin'], .042)
    m.body(); things(m, p, radius(chest, D/w), (sh-.08, hip+.03, hip), hand=(w+.13, hip, .045)); return m
def tile(p):
    """A mahjong tile that went out for a walk."""
    m = Mesh(); H = p['h']*.86; y0 = .24; top = H-(.09 if p['cut'] in ('perm','bun') else .05); hh = (top-y0)/2; w = {'aunt':.31,'builder':.31}.get(p['id'], .28); d = .15; cy = y0+hh
    m.blob((0, cy, .035), (w, hh, d*.78), '#fbf5e4', .24, 28, 20); m.blob((0, cy, -.075), (w*.995, hh*.995, d*.62), p['top'], .24, 28, 20)
    f = .035+d*.78; ey = y0+hh*1.42
    for k in (-1, 1): m.blob((k*.1, ey, f-.002), (.027, .04, .014), '#2a1d1b', seg=10, rings=6); m.blob((k*.17, ey-.07, f-.002), (.034, .022, .008), '#e88a78', seg=10, rings=6)
    n = [q['id'] for q in PEOPLE].index(p['id'])+1; spots = {1:[(0,0)],2:[(0,.12),(0,-.12)],3:[(-.11,.11),(0,0),(.11,-.11)],4:[(-.09,.1),(.09,.1),(-.09,-.1),(.09,-.1)],5:[(-.11,.11),(.11,.11),(0,0),(-.11,-.11),(.11,-.11)],6:[(-.09,.13),(.09,.13),(-.09,0),(.09,0),(-.09,-.13),(.09,-.13)]}[n]; q = {1:.15,2:.095}.get(n, .062)
    for i, (x, y) in enumerate(spots):
        for s, col, z in ((1, ['#1f6fb5','#c8372d','#1f8a5b'][i % 3], 0), (.62, '#fbf5e4', .004), (.34, ['#c8372d','#1f8a5b','#1f6fb5'][i % 3], .008)): m.blob((x, y0+hh*.62+y, f-.003+z), (q*s, q*s, .008), col, seg=14, rings=8)
    c = (0, top-.13, -.01); hat = dict(p)
    if p['cut'] in ('short','bob','bun'): m.blob((0, top-.02, -.03), (w*1.03, .085, d*1.2), p['hair'], .5, 24, 12)
    if p['cut'] == 'bob': [m.blob((k*w*.98, top-.16, -.03), (.045, .2, d*1.05), p['hair'], .5, 14, 10) for k in (-1, 1)]
    if p['cut'] == 'bun': m.blob((0, top+.09, -.04), (.085,)*3, p['hair'], seg=12, rings=8)
    if p['cut'] == 'perm': [m.blob((x, top+(.02 if i % 2 else .045), z), (.1, .09, .1), p['hair'], seg=10, rings=7) for z in (-.09, .05) for i, x in enumerate(np.linspace(-w*.86, w*.86, 5))]
    if p['cut'] in ('cap','helmet'):
        col = '#c8372d' if p['cut'] == 'cap' else '#f7f5ec'; m.lathe([(.23, 0)]+[(.225*math.cos(math.radians(a)), .17*math.sin(math.radians(a))) for a in np.linspace(6, 90, 7)], col, (0, top-.03, 0), 1.2, .85, 22)
        if p['cut'] == 'cap': m.blob((0, top-.01, .25), (.17, .016, .12), mix(col, '#000000', .15), seg=14, rings=6)
        else: m.lathe([(.2, -.012), (.275, -.012), (.275, .012), (.2, .03)], mix(col, '#000000', .1), (0, top-.03, 0), 1.2, .9, 22)
    for k in (-1, 1):
        m.leg(k, y0+.03); m.limb((k*.13, y0+.03, 0), (k*.13, .1, 0), .055, p['low']); m.blob((k*.13, .05, .035), (.07, .05, .115), p['shoe'], .8)
        m.arm(k, y0+hh*.95); m.limb((k*w*.97, y0+hh*.95, 0), (k*(w+.09), y0+hh*.55, .03), .042, p['skin'])
    m.body(); things(m, dict(p), lambda y: (w, .155), (y0+hh*1.1, y0+hh*.3, y0+hh*.4), hand=(w+.12, y0+hh*.46, .04), boxy=True); return m
CONE_BASE = {'aunt':.33,'builder':.31,'hiker':.3,'student':.255,'shopper':.275}
def cone(p, marks=False):
    """A ball on a cone. Straight sides, a soft bottom edge, clothes painted on, and nothing else but what the person carries.
    marks: number the skin and cheek corners (part + 8, part + 16), so that the skin can get its colour while drawing. See kinds.py"""
    m = Mesh(); H = p['h']; R = p.get('R', .215); cy = H-R-.03-(.05 if p['cut'] == 'perm' else 0); top = cy-R*.72; w = top*.46
    B = p.get('B') or CONE_BASE.get(p['id'], .27); T = .085
    side = lambda y: B+(T-B)*(y-.05)/(top-.05)
    rows = [.05, .09, *np.linspace(.09, w, 11)[1:], *np.linspace(w, top-.09, 11)[1:], top]
    prof = [(0, 0), (B-.05, 0), (B-.022, .008), (B-.006, .025)]+[(side(y), y) for y in rows]
    def paint(y, a):
        if 'paint' in p and (c := p['paint'](y, a, w, top)): return c
        if y < .09: return p['shoe']
        if y < w: return p['low']
        return mix(p['top'], '#ffffff', .4) if y > top-.09 else p['top']
    m.lathe(prof, paint, seg=40); c = (0, cy, 0); m.part, m.pivot = 5+8*marks, cy; m.blob(c, (R,)*3, p['skin'], seg=26, rings=18); m.part = 5; head_top(m, p, c, R); face(m, c, R, size=.105); m.part = 5+16*marks
    for k in (-1, 1): m.blob((k*R*.58, cy-R*.28, R*.78), (R*.14, R*.1, R*.05), '#e88a78', seg=10, rings=6, rot=k*.6)
    if 'wear' in p: m.part = 5; p['wear'](m, p, c, R, radius(prof), w, top)
    m.body(); m.dims = [B, top, R]; things(m, p, radius(prof), (top-.13, w+.02, w-.02)); return m
def now(p):
    """What the game has today (person() in scripts/stop_visual.gd), for comparison."""
    m = Mesh(); i = PEOPLE.index(p); top = ['#dc7955','#5c9fa0','#e3bc56','#647596','#b57ea6','#869c5e'][i]
    def bx(x, y, z, a, b, c, col): m.plate([(x+a/2, y-b/2), (x+a/2, y+b/2), (x-a/2, y+b/2), (x-a/2, y-b/2)], z-c/2, z+c/2, col)
    m.lathe(ball(.22, .745, 3, -90, 0)+ball(.22, 1.155, 3, 0, 90), top, seg=6); m.blob((0, 1.53, 0), (.19,)*3, '#e7b487', seg=8, rings=5)
    bx(0, .28, 0, .27, .52, .23, '#344854'); bx(0, 1.69, -.02, .34, .13, .32, '#332b2b')
    for k in (-1, 1): bx(k*.26, .96, 0, .11, .56, .14, top); bx(k*.29, .65, 0, .12, .12, .14, '#e7b487'); bx(k*.11, .08, .04, .14, .12, .31, '#242e35')
    return m
STYLES = dict(now=now, cone=cone, chess=chess, peg=peg, cutout=cutout, bean=bean, toy=toy, tile=tile)
if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True); o = {s: {p['id']: f(p).pack() for p in PEOPLE} for s, f in STYLES.items()}
    (OUT/'people.json').write_text(json.dumps(o))
    for s, d in o.items(): print(s, 'triangles', [x['t'] for x in d.values()], 'height', [x['h'] for x in d.values()], 'lowest', min(x['low'] for x in d.values()))
    print(round((OUT/'people.json').stat().st_size/1e6, 1), 'MB')
