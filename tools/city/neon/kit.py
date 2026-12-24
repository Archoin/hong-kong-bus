"""Hong Kong neon, built the way the signs were made.

A sign is a painted metal box, raised metal letters, and glass tubes on top. Letters are not one
thin outline: a tube follows the edge of every stroke, and rows of parallel tubes fill it.
Behind them there is often a whole field of straight tubes. This module draws those layers in metres.

Each face writes two pictures: `_paint` (metal and unlit glass, seen by day) and `_glow` (light only).
Signs with running lights write one glow picture per step.
"""
import functools, glob, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
from shapely.geometry import LineString, Polygon, Point, box as sbox
from shapely.ops import unary_union

RED,RUBY,ORANGE,YELLOW,GREEN,TEAL,BLUE,ICE,VIOLET,PINK,WHITE = ('ff3a16','ff1838','ff7a14','ffc928','1eff62','14f0a8','2b55ff','a8d4ff','9a46ff','ff3d92','fff0d8')
TUBE = .0125            # tube radius in metres, a little thick so it survives at bus distance
SS = 2                  # drawing scale over the saved picture

FONTS = {               # family, style, fallback file, fallback index
 'wei':  ('Weibei TC','Bold'), 'li': ('Libian TC','Regular'), 'xing': ('Xingkai TC','Bold'),
 'round':('Yuanti TC','Bold'), 'thin': ('Yuanti TC','Regular'), 'hair': ('Yuanti TC','Light'),
 'hei': ('Heiti TC','Medium'), 'song': ('Songti TC','Bold'), 'kai': ('Kaiti TC','Bold'), 'arial': ('Arial','Bold'),
 'latin':('Futura','Medium'), 'block':('Arial Rounded MT Bold','Regular'), 'script':('Brush Script MT','Italic')}

@functools.lru_cache(None)
def font_file(style):
    fam, sty = FONTS[style]
    dirs = ['/System/Library/AssetsV2/com_apple_MobileAsset_Font8/*/AssetData/*','/System/Library/Fonts/Supplemental/*','/System/Library/Fonts/*']
    for d in dirs:
        for f in sorted(glob.glob(d)):
            if not f.lower().endswith(('.ttc','.otf','.ttf')): continue
            for i in range(12):
                try: name = ImageFont.truetype(f, 12, index=i).getname()
                except OSError: break
                if name == (fam, sty): return f, i
    raise FileNotFoundError(f'{fam} {sty} is not installed. Download it in Font Book.')

@functools.lru_cache(None)
def font(style, size):
    f, i = font_file(style); return ImageFont.truetype(f, size, index=i)

@functools.lru_cache(None)
def has_glyph(style, ch):
    if ch == ' ': return True
    a, b = font(style, 64).getmask(ch), font(style, 64).getmask('\U000F1234')
    return a.getbbox() is not None and not (a.size == b.size and bytes(a) == bytes(b))

SWAP = {}                # colour changes for a variant of a sign, see signs.py
def rgb(c):
    c = SWAP.get(c, c); return np.array([int(c[i:i+2],16)/255 for i in (0,2,4)], np.float32)
def rect(w, h, x=0, y=0): return sbox(x-w/2, y-h/2, x+w/2, y+h/2)
def rounded(w, h, r, x=0, y=0): return rect(w-2*r, h-2*r, x, y).buffer(r, quad_segs=8)
def ell(w, h, x=0, y=0, n=72): return Polygon([(x+w/2*math.cos(2*math.pi*i/n), y+h/2*math.sin(2*math.pi*i/n)) for i in range(n)])
def stepped(w, h, s, x=0, y=0): return rect(w, h-2*s, x, y).union(rect(w-2*s, h, x, y))
def ring(p): return list(p.exterior.coords)
def smooth(pts, n=10, closed=False):
    """Catmull-Rom curve through the points."""
    p = [np.array(q, float) for q in pts]; p = [p[-1]]+p+p[:2] if closed else [p[0]]+p+[p[-1]]
    out = []
    for i in range(1, len(p)-2):
        a,b,c,d = p[i-1:i+3]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(tuple(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3)))
    return out+[tuple(p[-2])]

class Face:
    """One side of a sign. x runs right and y runs up as the viewer sees it, 0,0 is the middle."""
    def __init__(self, w, h, flip=1, ppm=250, cap=2048, steps=1):
        self.w, self.h, self.flip = w+.24, h+.24, flip
        self.ppm = min(ppm, cap/max(self.w, self.h)); self.k = self.ppm*SS
        W, H = int(self.w*self.k), int(self.h*self.k); self.W, self.H = W-W%SS, H-H%SS
        self.paint = np.zeros((self.H,self.W,3), np.float32); self.alpha = np.zeros((self.H,self.W), np.float32)
        self.glow = np.zeros((steps,self.H,self.W,3), np.float32); self.steps = steps
        self.solids = []            # outlines that get sides in 3D
        self.rng = np.random.default_rng(5)
    # -- geometry to pixels
    def px(self, pts): return [((x*1.0+self.w/2)*self.k, (self.h/2-y)*self.k) for x, y in pts]
    def fx(self, x): return x*self.flip         # layout positions mirror on the back, letters never do
    def region(self, p):
        im = Image.new('L', (self.W,self.H)); d = ImageDraw.Draw(im)
        for g in getattr(p, 'geoms', [p]):
            d.polygon(self.px(g.exterior.coords), 255)
            for i in g.interiors: d.polygon(self.px(i.coords), 0)
        return np.asarray(im) > 127
    # -- layers
    def _over(self, a, col, keep=0.):
        self.paint[:] = self.paint*(1-a[...,None]) + a[...,None]*col
        self.glow *= (1-a*(1-keep))[None,...,None]; self.alpha[:] = np.maximum(self.alpha, a)
    def board(self, p, c='16181f', solid=True, edge='4a5157'):
        m = self.region(p).astype(np.float32); self._over(m, rgb(c))
        rim = m*(nd.distance_transform_edt(m) < .018*self.k); self._over(rim, rgb(edge))
        if solid: self.solids += [g for g in getattr(p,'geoms',[p])]
    def tubes(self, d, r, c, a=1., step=None):
        """Lay glass where d (pixels from the tube centre) is below its radius."""
        R = max(r*self.k, 1.6); hit = d < R+1; ys, xs = np.flatnonzero(hit.any(1)), np.flatnonzero(hit.any(0))
        if not len(ys): return
        w = np.s_[ys[0]:ys[-1]+1, xs[0]:xs[-1]+1]; d = np.minimum(d[w], 1e3)      # work only where the glass is
        cov = (np.clip(R-d+.5, 0, 1)*a)[...,None]; prof = np.sqrt(np.clip(1-(d/R)**2, 0, 1))[...,None]
        col = rgb(c); hot = col*.72+.28*np.maximum(col, .62); light = col*.55+(hot-col*.55)*prof
        self.paint[w] = self.paint[w]*(1-cov*.8) + cov*.8*(rgb('d9dcd8')*.75+col*.25)
        self.alpha[w] = np.maximum(self.alpha[w], cov[...,0])
        for s in range(self.steps):
            on = .07 if step is not None and self.steps > 1 and step%self.steps == s else 1.    # running lights: one colour goes dark at a time
            self.glow[s][w] = self.glow[s][w]*(1-cov) + cov*light*on
    def line(self, pts, c, r=TUBE, piece=1.35, gap=.035, step=None):
        """A bent tube. Long runs are several pieces of glass, so leave the dark joints visible."""
        ls = LineString(pts); n = max(1, math.ceil(ls.length/piece)); im = Image.new('L',(self.W,self.H),255); d = ImageDraw.Draw(im)
        for i in range(n):
            a, b = i*ls.length/n, (i+1)*ls.length/n
            if n > 1: a, b = a+gap/2, b-gap/2
            seg = [ls.interpolate(a).coords[0]] + [q for q in ls.coords[1:-1] if a < ls.project(Point(q)) < b] + [ls.interpolate(b).coords[0]]
            d.line(self.px(seg), 0, 1, joint='curve')
        a = np.asarray(im); ys, xs = np.nonzero(a == 0)
        if not len(ys): return
        m = int(r*self.k+4); sl = np.s_[max(0,ys.min()-m):ys.max()+m, max(0,xs.min()-m):xs.max()+m]
        dist = np.full(a.shape, 1e6, np.float32); dist[sl] = nd.distance_transform_edt(a[sl]); self.tubes(dist, r, c, step=step)
    def loop(self, p, c, r=TUBE, inset=0, **k):
        q = p.buffer(-inset, join_style=2) if inset else p
        for g in getattr(q,'geoms',[q]): self.line(ring(g), c, r, **k)
    def field(self, p, c, pitch=.085, vertical=False, r=.0095, colors=None, step=False):
        """Rows of straight tubes behind the letters. Call it before the letters."""
        m = self.region(p); yy, xx = np.mgrid[0:self.H,0:self.W]
        t = (xx if vertical else yy)/self.k; i = np.floor(t/pitch).astype(int); d = np.abs((t%pitch)-pitch/2)*self.k
        d = np.where(m, d, 1e6)
        if colors is None: self.tubes(d, r, c)
        else:
            for j, col in enumerate(colors): self.tubes(np.where(i%len(colors)==j, d, 1e6), r, col, step=j if step else None)
    def glyph(self, m, c, metal, mode, fill=None, angle=0, r=TUBE, pitch=None, step=None):
        """Raised metal letter m, then its tubes. mode: hatch, double, outline, solid."""
        ys, xs = np.nonzero(m)
        if not len(ys): return
        g = 6; sl = np.s_[max(0,ys.min()-g):ys.max()+g, max(0,xs.min()-g):xs.max()+g]
        if metal:
            rim = .024*self.k; g2 = int(rim)+8; big = np.s_[max(0,ys.min()-g2):ys.max()+g2, max(0,xs.min()-g2):xs.max()+g2]
            a = np.zeros(m.shape, np.float32); a[big] = nd.distance_transform_edt(~m[big]) < rim    # the metal letter is wider than its tube, which keeps it clear of the field behind
            sh = np.roll(a, (int(.014*self.k), int(.008*self.k)), (0,1)); self._over(np.clip(sh-a,0,1)*.6*self.alpha, rgb('050608')); self._over(a, rgb(metal))
        inn = np.zeros(m.shape, np.float32); inn[sl] = nd.distance_transform_edt(m[sl])
        far = np.where(m, inn, 1e6)
        if mode == 'solid': self.tubes(np.where(m, 0, 1e6), r, c, step=step); return
        edge = r*self.k*1.15
        if mode == 'hatch':
            p = pitch or r*3.6; yy, xx = np.mgrid[0:m.shape[0],0:m.shape[1]]; th = math.radians(angle)
            t = (yy*math.cos(th)+xx*math.sin(th))/self.k
            d = np.abs(t%p-p/2)*self.k; self.tubes(np.where(m & (inn > edge+r*self.k*1.5), d, 1e6), r*.8, fill or c, step=step)
        if mode == 'double': self.tubes(np.abs(far-edge-r*self.k*2.7), r*.8, fill or c, step=step)
        self.tubes(np.abs(far-edge), r, c, step=step)
    def text(self, s, x, y, w, h, c, style='wei', mode='hatch', metal='3a1512', vertical=False, rtl=False, gap=.06, solid=False, fat=None, whole=False, **k):
        """Text in a w by h area. Old signs often read right to left (rtl)."""
        missing = [ch for ch in s if not has_glyph(style, ch)]
        assert not missing, f'{style} has no glyph for {missing}'
        cjk = any(ord(ch) > 0x2e80 for ch in s) and not whole; parts = list(s) if cjk else [s]
        if rtl: parts = parts[::-1]
        n = len(parts); f = font(style, 400); im = Image.new('L', (self.W,self.H)); x = self.fx(x)
        if cjk:
            cell = min((w if vertical else h), (h if vertical else w)/(n+gap*(n-1)))
            stepn = (h-cell)/(n-1) if vertical and n > 1 else (w-cell)/(n-1) if n > 1 else 0
            stepn = min(stepn, cell*1.45)
            boxes = [(x, y+stepn*((n-1)/2-i), cell, cell) if vertical else (x+stepn*(i-(n-1)/2), y, cell, cell) for i in range(n)]
        else: boxes = [(x, y, w, h)]
        for ch, (cx, cy, cw, chh) in zip(parts, boxes):
            l,t,rr,b = f.getbbox(ch)
            sc = (cw/400*1.02 if cjk else min(w/(rr-l), h/(b-t)))*self.k
            g = Image.new('L', (rr-l+8, b-t+8)); ImageDraw.Draw(g).text((4-l,4-t), ch, 255, f)
            g = g.resize((max(1,int(g.width*sc)), max(1,int(g.height*sc))), Image.LANCZOS)
            px, py = self.px([(cx,cy)])[0]; im.paste(255, (int(px-g.width/2), int(py-g.height/2)), g)
        m = np.asarray(im) > 120
        if fat is None: fat = {'wei':.017,'li':.017,'xing':.016}.get(style, 0) if mode != 'solid' else 0
        if fat and (cjk or whole): m = nd.distance_transform_edt(~m) < fat*(boxes[0][2] if cjk else h)*self.k   # sign writers' strokes were heavier than the font
        self.glyph(m, c, metal, mode, **k)
        if solid: self.letter_solid = getattr(self,'letter_solid',np.zeros_like(m)) | m
    # -- borders
    def fret(self, p, c, size=.1, r=.0105, inset=.07):
        """Chinese key pattern: a chain of small open squares, each its own bent tube."""
        pts = ring(p.buffer(-inset, join_style=2)); ls = LineString(pts); corners = [0.]; acc = 0
        for i in range(1, len(pts)-1):
            a, b, q = map(np.array, (pts[i-1], pts[i], pts[i+1])); acc += np.linalg.norm(b-a)
            u, v = (b-a)/np.linalg.norm(b-a), (q-b)/np.linalg.norm(q-b)
            if u@v < .8: corners.append(acc)
        corners.append(ls.length); s = size/2
        im = Image.new('L',(self.W,self.H),255); d = ImageDraw.Draw(im)
        for a, b in zip(corners, corners[1:]):
            n = max(1, round((b-a)/(size*1.45))); u = (b-a)/n
            for i in range(n):
                for unit in ([(.04,-1),(.04,1),(.70,1),(.70,-.1),(.36,-.1)], [(.2,-1),(.94,-1),(.94,.1)]):
                    q = []
                    for (t0,o0),(t1,o1) in zip(unit, unit[1:]):
                        for f in np.linspace(0,1,4):
                            t = a+(i+t0+(t1-t0)*f)*u; o = o0+(o1-o0)*f
                            e = ls.interpolate(min(t,ls.length)); e1 = ls.interpolate(max(a,min(b,t+.01))); e0 = ls.interpolate(max(a,min(b,t-.01)))
                            T = np.array([e1.x-e0.x, e1.y-e0.y]); T = T/(np.linalg.norm(T)+1e-9); q.append((e.x-T[1]*o*s, e.y+T[0]*o*s))
                    d.line(self.px(q), 0, 1)
        self.tubes(nd.distance_transform_edt(np.asarray(im)).astype(np.float32), r, c)
    def scroll_corners(self, w, h, c, s=.42, x=0, y=0, r=.0105):
        """Curls and a small fan in each corner."""
        for sx in (-1,1):
            for sy in (-1,1):
                q = lambda u, v: (self.fx(x)+sx*(w/2-u*s), y+sy*(h/2-v*s))
                for a, b in (((.62,.2),0),((.2,.62),1)):
                    pts = []
                    for t in np.linspace(0, 2.2*math.pi, 40):
                        rr = .19*(1-t/8); u, v = a[0]+rr*math.cos(t+(math.pi if not b else -math.pi/2)), a[1]+rr*math.sin(t+(math.pi if not b else -math.pi/2)); pts.append(q(u,v))
                    self.line(pts, c, r, piece=9)
                for i in range(5):
                    t = math.radians(9+i*18); self.line([q(.34+.18*math.cos(t),.34+.18*math.sin(t)), q(.34+.52*math.cos(t),.34+.52*math.sin(t))], c, r*.85, piece=9)
    def vine(self, p, c, dot, inset=.08, wave=.3, amp=.032):
        ls = LineString(ring(p.buffer(-inset, join_style=2))); n = round(ls.length/wave); pts = []
        for i in range(n*8):
            t = i*ls.length/(n*8); a, b = ls.interpolate(t), ls.interpolate((t+.01)%ls.length); T = np.array([b.x-a.x,b.y-a.y]); T /= np.linalg.norm(T)+1e-9
            o = amp*math.sin(2*math.pi*i/8); pts.append((a.x-T[1]*o, a.y+T[0]*o))
        self.line(pts+pts[:1], c, .009, piece=.9)
        for i in range(0, n, 2):
            a = ls.interpolate((i+.5)*ls.length/n); self.line(ring(ell(.075,.075,a.x,a.y,20)), dot, .011, piece=9)
    def chevrons(self, p, c, inset=.075, gap=.2, s=.05):
        ls = LineString(ring(p.buffer(-inset, join_style=2))); n = round(ls.length/gap)
        for i in range(n):
            t = i*ls.length/n; a, b = ls.interpolate(t), ls.interpolate((t+.01)%ls.length); T = np.array([b.x-a.x,b.y-a.y]); T /= np.linalg.norm(T)+1e-9; N = np.array([-T[1],T[0]]); q = np.array([a.x,a.y])
            self.line([tuple(q-T*s+N*s), tuple(q+T*s*.6), tuple(q-T*s-N*s)], c, .0105, piece=9)
    # -- output
    def save(self, path):
        """Add the light that falls back on the metal, then write the pictures."""
        def down(a): return a.reshape(self.H//SS, SS, self.W//SS, SS, *a.shape[2:]).mean((1,3))
        paint, al = down(self.paint), down(self.alpha)
        im = np.dstack([paint, al]); Image.fromarray((im.clip(0,1)*255).astype(np.uint8)).save(f'{path}_paint.png')
        for s in range(self.steps):
            g = down(self.glow[s]); spill = np.zeros_like(g)
            for sig, k in ((.022,.55),(.075,.5),(.2,.35)):
                spill += k*np.dstack([nd.gaussian_filter(g[...,i], sig*self.ppm) for i in range(3)])
            lit = g + spill*(.26+1.5*paint)*(1-np.clip(g.max(2,keepdims=True)*1.4,0,1))
            Image.fromarray(((lit*al[...,None]).clip(0,1)*255).astype(np.uint8)).save(f'{path}_glow{s}.png')
