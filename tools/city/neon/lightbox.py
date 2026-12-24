"""The 27 review lightboxes: nine families, three each. Drawn with the same tools as the neon.

A lightbox is a metal box with a printed plastic face and white tubes behind it. The print is what
glows, black lettering stays dark, and the light is a little weaker at the rim.
Bars from the tubes are switched off for now: see the note at Box.bars.
  python tools/city/neon/signs.py --lights          draw them all
"""
import math
import numpy as np
from scipy import ndimage as nd
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from kit import *
import kit

# Print colours. Variants trade red, green and blue with each other, so letters stay readable.
R,G,B,Y,W,K,GOLD,CREAM,SKY,PLUM = 'd4141c','0b7a35','1746b0','f8cf1c','f4f2ea','15161a','e2b04a','f3e3b4','4aa6de','8d1657'
LCATS = [
 ('club','Bulb-edged board','跑馬燈箱'), ('menu','Café board','茶餐廳燈箱'), ('price','Upright price board','價目燈箱'),
 ('clinic','Small white panel','診所小燈箱'), ('shop','Pharmacy and agency board','藥房地產燈箱'), ('tall','Tall column','直身燈箱'),
 ('shape','Shaped box','異形燈箱'), ('fascia','Shop fascia','門頭燈箱'), ('chain','Chain panel','連鎖店燈箱')]
TINT = np.array([[1,.93,.78],[.90,.97,1],[1,.98,.92],[.93,1,.95],[1,.90,.72]], np.float32)      # plastic yellows and tubes differ, so no two whites match
LIGHTS = []
def light(cat, trade, w, h, mount='blade', steps=1, refs=(), why='', suffix=0, **extra):
    def add(fn):
        LIGHTS.append(dict(id=f'L{len(LIGHTS)+1:02}', cat=cat, trade=trade, w=w, h=h, mount=mount, steps=steps, refs=list(refs), why=why, suffix=suffix, fn=fn, cls=Box, side='c9c8c0', **extra)); return fn
    return add

def depth(w, h):
    """How thick a box is, in metres. Bigger boxes are deeper.
    Two price boards in a 2006 photo measure 12% and 14% of their height: about .25 m for a 2 m board.
    A net cafe board in an undated photo reads as roughly .5 m for 2.9 m wide. Hong Kong's rules for minor
    works allow .3 m up to 1 square metre and .6 m above that, so .6 is the most we use."""
    return round(min(.11+.115*math.sqrt(w*h), .3 if w*h <= 1 else .6), 3)
class Box(Face):
    """A Face whose light comes from behind the print."""
    # NOTE, 24 December 2026: we decided not to show the tube bars for now, but might change this later.
    # The code stays. Set bars to .05 to bring them back, then run neon.sh. 0 gives an even face.
    # bars.py draws both versions side by side for docs/NATHAN_ROAD_AND_LIGHTING.html.
    bars = 0
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.back = np.zeros((self.H,self.W), np.float32); self.weak = None; self.tint = 0; self.level = .8
    def panel(self, p, c, c2=None, frame='6b6c6a', solid=True, rim=.03):
        m = self.region(p); col = rgb(c)
        if c2:
            t = np.linspace(0,1,self.H)[:,None,None]; col = rgb(c)*(1-t)+rgb(c2)*t; col = np.broadcast_to(col,(self.H,self.W,3))[m]
        self.paint[m] = col; self.alpha[m] = 1; self.back[m] = 1
        if rim:
            e = m & (nd.distance_transform_edt(m) < rim*self.k); self.paint[e] = rgb(frame); self.back[e] = 0
        if solid: self.solids += list(getattr(p,'geoms',[p]))
    def shape(self, p, c):
        if p.is_empty: return
        m = self.region(p); self.paint[m] = rgb(c)
    def stroke(self, pts, c, t=.03): self.shape(LineString(pts).buffer(t/2), c)
    def glyph(self, m, c, metal, mode, rim=None, rw=.02, drop=None, **_):
        if not m.any(): return
        if drop: self.paint[np.roll(m, (int(.022*self.k),int(.022*self.k*self.flip)), (0,1))] = rgb(drop)
        if rim: self.paint[nd.distance_transform_edt(~m) < rw*self.k] = rgb(rim)
        self.paint[m] = rgb(c)
    def T(self, s, x, y, w, h, c, style='hei', **k):
        mixed = any(ch.isascii() for ch in s) and not s.isascii() and not k.get('vertical')          # numbers inside Chinese text keep their own width
        k.setdefault('fat', {'wei':.017,'li':.017,'hei':.016,'song':.012,'kai':.018,'round':.010}.get(style, 0)); self.text(s, x, y, w, h, c, style=style, mode='print', metal=None, whole=mixed, **k)
    def arrow(self, s, x, y, w, h, c, tc, point=-1, style='round'):
        """An arrow to the door with the lift button on it."""
        k = point*self.flip; q = [(-.5,-.5),(.32,-.5),(.32,-.72),(.5,0),(.32,.72),(.32,.5),(-.5,.5)]
        self.shape(Polygon([(self.fx(x)+a*w*k, y+b*h*.7) for a,b in q]), c); self.T(s, x-point*w*.06, y, w*.72, h*.5, tc, style)
    def bulbs(self, p, colors=('ffcf6a',), inset=.05, pitch=.085, r=.016):
        """A row of small lamps around the edge. They run when the sign has steps."""
        ls = LineString(ring(p.buffer(-inset, join_style=2))); n = round(ls.length/pitch); n -= n%3; yy, xx = np.mgrid[0:self.H,0:self.W]; self.lamps = getattr(self,'lamps',np.zeros_like(self.glow))
        for i in range(n):
            q = ls.interpolate(i*ls.length/n); (px,py), R = self.px([(q.x,q.y)])[0], r*self.k; x0,x1,y0,y1 = int(px-R-2),int(px+R+3),int(py-R-2),int(py+R+3)
            sl = np.s_[max(0,y0):y1, max(0,x0):x1]; d = np.hypot(xx[sl]-px, yy[sl]-py); on = d < R; c = rgb(colors[i%len(colors)])
            self.paint[sl][on] = c*.5+.3; self.back[sl][on] = 0
            for s in range(self.steps): self.lamps[s][sl][on] = (c*.6+.4)*(1 if self.steps == 1 or i%self.steps != s else .1)
    def save(self, path):
        def down(a): return a.reshape(self.H//SS, SS, self.W//SS, SS, *a.shape[2:]).mean((1,3))
        paint, al, back = down(self.paint), down(self.alpha), down(self.back); h, w = al.shape; yy = np.arange(h)/self.ppm; xx = np.arange(w)/self.ppm; rng = self.rng
        upright = self.h > self.w*1.5; t = xx[None,:] if upright else yy[:,None]            # white tubes lie along the long side
        tube = .95+self.bars*np.cos(2*math.pi*t/.27)
        edge = nd.distance_transform_edt(back > .5)/self.ppm; lit = tube*(.72+.28*np.clip(edge/.13,0,1))
        grime = nd.zoom(rng.random((max(2,h//90)+1, max(2,w//90)+1)), (h/(max(2,h//90)+1), w/(max(2,w//90)+1)), order=1); lit = lit*(.93+.07*grime[:h,:w])
        if self.weak:                                                                       # one tired tube
            c, s = self.weak; L = (xx[None,:]/w*self.ppm if upright else yy[:,None]/h*self.ppm); lit = lit*(1-.55*np.exp(-((L-c)/s)**2))
        day = paint*(.94-.10*grime[:h,:w,None]); im = np.dstack([day, al]); Image.fromarray((im.clip(0,1)*255).astype(np.uint8)).save(f'{path}_paint.png')
        for s in range(self.steps):
            g = paint*(lit*back*self.level)[...,None]*TINT[self.tint%len(TINT)]
            if hasattr(self,'lamps'):
                b = down(self.lamps[s]); g = np.maximum(g, b); g += .5*np.dstack([nd.gaussian_filter(b[...,i], .03*self.ppm) for i in range(3)])
            Image.fromarray(((g*al[...,None]).clip(0,1)*255).astype(np.uint8)).save(f'{path}_glow{s}.png')

def mir(F, p): return affinity.scale(p, F.flip, 1, origin=(0,0))
def at(p, x, y, s=1, F=None): return affinity.translate(affinity.scale(p, s*(F.flip if F else 1), s, origin=(0,0)), (F.fx(x) if F else x), y)
def tel(n): h = sum(map(ord, n['stem'])); return f'0{h%90+10} {h*37%9000+1000}'     # seven digits starting with 0: never a real line
def num(n, a, b, step=10): return str(a+(sum(map(ord,n['stem']))*7%((b-a)//step+1))*step)
def floor(n): return str(2+sum(map(ord,n['stem']))%7)

# drawings
def bowl(F, x, y, s, c=R, food=Y):
    F.shape(at(ell(1.5,.42),x,y+.1*s,s,F),W); F.shape(at(ell(1.36,.32),x,y+.1*s,s,F),food)
    for i in range(5): F.stroke([(F.fx(x)+(-.5+i*.2+.06*math.sin(j*1.3+i))*s, y+(.04+.12*math.sin(j*.8+i*1.7))*s) for j in range(7)],'e08a1a',.035*s)
    for a in (-.3,.05,.36): F.shape(at(ell(.24,.2),x+a*s*F.flip*F.flip,y+.17*s,s,F),'f7ead2')
    F.shape(at(Polygon([(-.75,.1),(-.66,-.18),(-.42,-.46),(-.3,-.54),(.3,-.54),(.42,-.46),(.66,-.18),(.75,.1),(.4,-.06),(0,-.1),(-.4,-.06)]),x,y,s,F),c); F.stroke([(F.fx(x)+a*s,y-.3*s+.03*s*math.sin(a*9)) for a in np.linspace(-.5,.5,20)],W,.03*s)
def cup(F, x, y, s, c=W):
    F.shape(at(Polygon([(-.4,.3),(.4,.3),(.33,-.35),(-.33,-.35)]),x,y,s,F),c); F.shape(at(ell(.4,.4,.42,.0).difference(ell(.24,.24,.42,0)),x,y,s,F),c); F.shape(at(rect(1.2,.07,0,-.43),x,y,s,F),c)
    for i in (-.18,0,.18): F.stroke([(F.fx(x)+(i+.04*math.sin(j))*s, y+(.4+j*.07)*s) for j in range(7)],c,.035*s)
def tooth(F, x, y, s, c=B):
    p = Polygon(smooth([(-.42,.3),(-.2,.46),(0,.38),(.2,.46),(.42,.3),(.38,-.05),(.26,-.5),(.12,-.45),(0,-.1),(-.12,-.45),(-.26,-.5),(-.38,-.05)],8,True)); F.shape(at(p.buffer(.05),x,y,s,F),c); F.shape(at(p.buffer(-.02),x,y,s,F),W)
def foot(F, x, y, s, c=W):
    F.shape(at(Polygon(smooth([(-.2,.25),(.12,.3),(.26,.1),(.16,-.2),(.14,-.5),(-.05,-.62),(-.2,-.45),(-.14,-.15),(-.25,.05)],8,True)),x,y,s,F),c)
    for a,b,r in ((-.24,.42,.09),(-.1,.5,.1),(.05,.52,.11),(.19,.48,.12),(.34,.36,.17)): F.shape(at(ell(r*1.2,r*1.5,a,b,20),x,y,s,F),c)
def mic(F, x, y, s, c=W, head=Y):
    F.shape(at(affinity.rotate(Polygon([(-.13,.1),(.13,.1),(.07,-.75),(-.07,-.75)]),-35,origin=(0,0)),x,y,s,F),c); F.shape(at(ell(.46,.46,.12,.22),x,y,s,F),head)
    for i in (-.1,0,.1): F.stroke([(F.fx(x)+F.flip*(i+.0)*s+.12*s*F.flip,y+.03*s),(F.fx(x)+F.flip*(i+.0)*s+.12*s*F.flip,y+.4*s)],K,.018*s)
def star(x, y, r): return Polygon([(x+(r if i%2==0 else r*.42)*math.sin(i*math.pi/5), y+(r if i%2==0 else r*.42)*math.cos(i*math.pi/5)) for i in range(10)])
def cross(x, y, s): return rect(s,s/3,x,y).union(rect(s/3,s,x,y))

# ---- bulb-edged club boards
@light('club','karaoke',4.6,1.15,steps=3,refs=['02'],why='Yellow board, big red brush name, small words and the lift button on the right. Lamps run round the edge.')
def club_a(F,n):
    p = rect(4.6,1.15); F.panel(p,Y,frame='7a2a14',rim=.075); F.bulbs(p,inset=.037); F.T(n['stem'],-.95,0,2.2,.98,R,'wei'); F.T('卡拉OK',1.15,.28,1.7,.36,R,'hei'); F.T(n.get('sub','房租平宜'),1.15,-.03,1.4,.24,R,'round'); F.arrow(f'電梯按{floor(n)}字',1.2,-.34,1.8,.34,R,Y,1)
@light('club','karaoke',3.6,1.0,steps=3,refs=['07'],why='The same board the other way round: red ground and yellow letters that seem to glow.')
def club_b(F,n):
    p = rect(3.6,1.0); F.panel(p,R,'b80f12',frame='7a2a14',rim=.075); F.bulbs(p,inset=.037,colors=('ffd46a','ff7a3a')); F.T(n['stem'],-.72,0,1.75,.82,Y,'li',drop='6a0508'); F.T('卡拉OK',.95,.2,1.35,.34,W); F.T('廳房任揀',.95,-.2,1.3,.27,Y,'round')
@light('club','karaoke',3.9,1.0,refs=['02'],why='A printed board: blue fading to white, a drawing at one end, a heavy red name. This is the newer look, from 2008.')
def club_c(F,n):
    p = rect(3.9,1.0); F.panel(p,'2b7fd0','bfe4f7',frame='23262c'); F.shape(star(F.fx(-1.42),.02,.44),W); mic(F,-1.5,.06,.55,R,K); F.T(n['stem'],-.1,0,1.75,.8,R,'song',rim=W,rw=.03); F.T('卡拉OK',1.36,.2,.98,.26,Y,rim=B,rw=.022); F.T(f'電梯按{floor(n)}字',1.36,-.17,.98,.2,B,'round')

# ---- cafe boards
@light('menu','cafe',2.5,2.05,refs=['07'],why='Green board, white name in two rows, then the menu in two lines and the phone number.',suffix=0)
def menu_a(F,n):
    F.panel(rect(2.5,2.05),'0c8a3e','07662c'); F.T(n['stem'],0,.68,1.5,.46,W,'kai'); F.T('茶餐廳',0,.17,1.8,.44,W,'kai'); F.T('香濃奶茶西多士公仔麵',0,-.25,2.2,.2,W,'round'); F.T('出爐麵包粥粉麵飯',0,-.51,1.9,.2,W,'round'); F.T(tel(n),0,-.8,1.5,.19,W,'arial')
@light('menu','noodle',3.2,1.25,refs=['02'],why='White board with a bowl at each end and the dishes in between. The 2008 one used food photos, ours are drawings.')
def menu_b(F,n):
    F.panel(rect(3.2,1.25),W,'e9f0d8'); bowl(F,-1.12,-.02,.5,G); bowl(F,1.12,-.02,.5,R,'e9a03a'); F.T(n['zh'],0,.3,1.35,.42,G,'wei'); F.T('雲吞牛腩魚蛋',0,-.12,1.3,.23,R); F.T('粉麵飯',0,-.4,.8,.24,G)
@light('menu','cafe',2.6,1.3,refs=['18'],why='Dark green with cream letters and one simple picture. Calm among the loud ones, like the 2005 tea house sign.')
def menu_c(F,n):
    F.panel(rect(2.6,1.3),'2f3d1e',frame='1b2411'); cup(F,-.9,.02,.72,CREAM); F.T(n['stem'],.42,.2,1.45,.62,CREAM,'li'); F.T(n['stem_en']+' CAFE',.42,-.35,1.55,.2,CREAM,'arial'); F.level = .75

# ---- upright price boards
# lit_sides: in the 2006 photo the sides of these boards are white plastic too, and they glow
@light('price','hotel',1.35,2.0,'low',refs=['08'],lit_sides=True,why='White board read from top to bottom: name, what it is, prices, then the arrow to the lift.')
def price_a(F,n):
    F.panel(rect(1.35,2.0),W,frame='5b4630'); F.T(n['stem'],-.17,.68,.86,.42,R,'wei'); F.T('賓館',.5,.68,.22,.46,R,'round',vertical=True); F.T('冷氣套房特平',0,.29,1.15,.19,B,'round'); F.T('日租'+num(n,180,380),0,-.03,1.18,.3,R,'round'); F.T('歡迎長租',0,-.38,.95,.21,G,'round'); F.arrow(f'電梯按{floor(n)}字',0,-.74,1.2,.34,R,W,-1)
@light('price','hotel',1.1,1.7,'low',refs=['08'],lit_sides=True,why='Its neighbour in green, with a blue arrow. Rivals copy the layout and change the colour.')
def price_b(F,n):
    F.panel(rect(1.1,1.7),W,frame='5b4630'); F.T(n['stem'],-.13,.55,.72,.35,G,'hei'); F.T('賓館',.42,.55,.18,.38,G,'round',vertical=True); F.T('清靜套房',0,.23,.88,.18,R,'round'); F.T('日租'+num(n,160,340),0,-.03,.96,.24,G,'round'); F.T('月租'+num(n,3800,6200,200),0,-.31,.98,.22,G,'round'); F.arrow(f'電梯按{floor(n)}字',0,-.63,.98,.29,B,W,-1)
@light('price','karaoke',1.9,1.15,'low',steps=3,refs=['02'],why='Yellow drinks board beside a club door, with running lamps and big prices.')
def price_c(F,n):
    p = rect(1.9,1.15); F.panel(p,Y,'f6a81c',frame='7a2a14',rim=.07); F.bulbs(p,inset=.035); F.T(n['stem']+'酒廊',0,.27,1.6,.36,R,'wei'); F.T('歡樂時光',0,-.03,1.1,.2,G,'round'); F.T('啤酒'+num(n,18,48),-.42,-.33,.8,.22,R,'round'); F.T('汽水12',.45,-.33,.7,.22,B,'round')

# ---- clinic panels
@light('clinic','clinic',1.7,.8,'low',refs=['02'],why='Small, white, plain letters. It hangs under the big boards and says which floor.')
def clinic_a(F,n):
    F.panel(rect(1.7,.8),W); F.T(n['zh'],0,.16,1.5,.3,K,'kai'); F.T(f'{floor(n)}字樓A座',0,-.19,.9,.2,R,'round')
@light('clinic','dental',1.0,1.5,'low',refs=['02'],why='Upright white panel with a tooth. The picture is ours: the photos show the panel type, not this sign.')
def clinic_b(F,n):
    F.panel(rect(1.0,1.5),W); tooth(F,0,.4,.56); F.T(n['stem'],0,-.1,.66,.3,B,'hei'); F.T('牙科',0,-.4,.56,.24,B,'hei'); F.T(f'{floor(n)}樓',0,-.63,.3,.14,R,'round')
@light('clinic','beauty',2.6,1.05,refs=['10'],why='Yellow-green beauty board with thin letters and an English line.')
def clinic_c(F,n):
    F.panel(rect(2.6,1.05),'d9cf3a','c4bb24'); F.T(n['zh'],0,.14,2.2,.42,'3b3208','song'); F.T(n['en'],0,-.28,2.0,.18,'3b3208','arial')

# ---- pharmacy and agency
def checks(F, x, y, w, h, c, q=.11):
    a = [rect(q,q,x-w/2+q*(i+.5),y-h/2+q*(j+.5)) for i in range(int(w/q)) for j in range(int(h/q)) if (i+j)%2==0]; F.shape(unary_union(a),c)
@light('shop','pharmacy',3.0,1.7,refs=['18'],why='White board, red checks down both ends, black name read right to left, herbs and medicines below.')
def shop_a(F,n):
    F.panel(rect(3.0,1.7),W)
    for x in (-1.27,1.27): checks(F,x,0,.33,1.54,R)
    F.T(n['zh'],0,.4,2.0,.52,K,'li',rtl=True); F.T('中西成藥 參茸海味'.replace(' ',''),0,-.1,2.0,.22,R); F.T('奶粉尿片',-.2,-.48,1.1,.26,G); F.shape(cross(F.fx(.78),-.48,.36),R)
@light('shop','property',3.4,1.5,refs=['18'],why='Off-white agency board: big red name, one line asking for flats, a phone number.')
def shop_b(F,n):
    F.panel(rect(3.4,1.5),'efe9e0'); F.T(n['zh'],-.25,.35,2.4,.52,R,'wei',rtl=True); F.shape(Polygon([(F.fx(1.33)+a*.24,.33+b*.24) for a,b in ((-1,0),(0,1),(1,0),(.7,0),(.7,-.8),(-.7,-.8),(-.7,0))]),B); F.T('歡迎業主委托租售',0,-.12,2.7,.26,R); F.T('熱線 '.strip(),-.95,-.5,.5,.24,R); F.T(tel(n),.35,-.5,1.7,.27,R,'arial')
@light('shop','internet',2.9,1.35,refs=['10'],why='Net café board: English line on top, red and green letters on white, small slanted tag at the end.')
def shop_c(F,n):
    F.panel(rect(2.9,1.35),W); F.T('PC ONLINE GAME',.2,.45,2.1,.22,R,'arial'); F.T(n['zh'],.2,-.12,2.1,.52,R,'hei',rim='bfe3b0',rw=.04); F.shape(rect(.34,1.15,F.fx(-1.2),0),G); F.T('上網任玩',-1.2,0,.26,1.02,W,'hei',vertical=True)

# ---- tall columns
@light('tall','centre',1.3,5.4,refs=['22'],why='Arcade column: yellow fading to blue, white letters with a red edge, English at the foot.')
def tall_a(F,n):
    F.panel(rect(1.3,5.4),'d8cf4a','1d86c4'); F.T(n['zh'],0,.55,.82,3.9,W,'hei',vertical=True,rim=R,rw=.035); F.T(n['stem_en'],0,-2.05,1.1,.22,W,'arial'); F.T('CENTRE',0,-2.36,1.0,.2,W,'arial')
@light('tall','school',.95,3.5,refs=['10'],why='Blue column for an upstairs bookshop or class. White letters, floor number in a yellow foot.')
def tall_b(F,n):
    F.panel(rect(.95,3.5),B,'1a55c8'); F.T(n['zh'],0,.3,.68,2.6,W,'hei',vertical=True); F.shape(rect(.87,.5,0,-1.44),Y); F.T(f'{floor(n)}樓',0,-1.44,.62,.3,R,'hei')
@light('tall','billiard',1.15,4.2,refs=['18','22'],why='Yellow column with a red name, coloured balls below. A plain box for a loud trade.')
def tall_c(F,n):
    F.panel(rect(1.15,4.2),Y); F.T(n['zh'],0,.5,.8,2.8,R,'li',vertical=True)
    for i,c in enumerate((R,G,B,K,PLUM,'e06a12')): F.shape(ell(.27,.27,F.fx((-.3,0,.3)[i%3]),-1.35-.34*(i//3)),c); F.shape(ell(.07,.07,F.fx((-.3,0,.3)[i%3])-.04,-1.3-.34*(i//3)),W)

# ---- shaped boxes
@light('shape','karaoke',1.3,1.75,'low',steps=3,refs=['09','00'],why='A red oval with lamps round it and one huge price, hung at the end of a longer board.')
def shape_a(F,n):
    p = ell(1.3,1.75); F.panel(p,R,frame='7a1408',rim=.07); F.bulbs(p,inset=.035); F.T(n['stem'],0,.45,.68,.32,Y,'wei'); F.T(num(n,68,188),0,.0,.95,.46,W,'arial',rim=K,rw=.015); F.T('唱足四小時',0,-.4,.82,.17,Y,'round')
@light('shape','massage',1.5,1.5,'low',refs=['01'],why='Round box with a big foot. The 2007 foot was a neon outline, so this printed version is ours.')
def shape_b(F,n):
    F.panel(ell(1.5,1.5),G,frame='d9d6c8'); foot(F,-.02,.18,.74,Y); F.T(n['stem']+'足浴',0,-.44,.84,.2,W,'round')
@light('shape','billiard',4.0,1.5,refs=['22'],why='A long board with a green table, a rack of balls and a round badge sticking out at the street end.')
def shape_c(F,n):
    b = rect(3.6,1.2,-.15,-.1); c = ell(1.05,1.05,1.42,.2); F.panel(mir(F,b.union(c)),Y); F.shape(mir(F,rect(3.52,.42,-.15,-.46).difference(c)),G); F.shape(mir(F,c.buffer(-.05)),K); F.T('8',1.42,.2,.5,.62,W,'arial'); F.T(n['zh'],-.62,.1,2.3,.52,R,'song',rim=W,rw=.02)
    for i,q in enumerate((R,Y,B,PLUM,'e06a12',W)): F.shape(ell(.25,.25,F.fx(-1.6+i*.36),-.46),q)

# ---- shop fascias, fixed flat over the door
@light('fascia','tailor',5.6,1.0,'wall',refs=['09'],why='White band with a red square badge and black letters in English and Chinese. Small lamps shine up from below.')
def fas_a(F,n):
    F.panel(rect(5.6,1.0),W); F.shape(rounded(.6,.6,.06,F.fx(-2.3),0),R); F.T(n['stem_en'][0],-2.3,0,.36,.4,W,'arial'); F.T(n['stem_en'].title()+' Tailor',-.55,0,2.5,.36,K,'arial'); F.T(n['zh'],1.85,0,1.7,.4,K,'song')
@light('fascia','cafe',4.8,.95,'wall',refs=['10'],why='Red band, gold letters, the trade in small type at both ends. The photo shows a red café board over the street; putting it over the door is ours.')
def fas_b(F,n):
    F.panel(rect(4.8,.95),R,'a80e14'); F.T(n['zh'],0,0,2.6,.62,GOLD,'wei',drop='4a0406'); F.T('粥粉麵飯',-1.93,0,.7,.17,W,'round'); F.T('奶茶咖啡',1.93,0,.7,.17,W,'round')
@light('fascia','hardware',4.2,.85,'wall',refs=['18'],why='The cheapest kind: white ground, blue and red letters, everything the shop sells in one line.')
def fas_c(F,n):
    F.panel(rect(4.2,.85),W); F.T(n['zh'],-.9,.0,1.95,.5,B,'hei'); F.T('水喉電器油漆',1.15,.17,1.5,.22,R); F.T(tel(n),1.15,-.18,1.3,.2,B,'arial'); F.weak = (.8,.2)

# ---- chains: ours, from the brand guide
CHAIN = {'chu':('朱大祿','CHU TAI LUK'),'chau':('鄒興興','CHAU HING HING'),'kau':('九喜珠寶','KAUHEI JEWELLERY'),'roost':('金脆雞','CRUNCHY ROOST'),'glad':('大快意','GLADWOOD'),'hour':('廿五時便利','HOUR25 MART')}
@light('chain','roost',2.6,1.7,refs=['09'],why='A flat bright panel with a symbol and no local detail, as chains used. Brand: our Crunchy Roost.')
def chain_a(F,n):
    F.panel(rect(2.6,1.7),R,frame='e8e4da'); F.shape(ell(1.12,1.12,F.fx(-.66),0),W)
    for a,b,q in ((-.17,.33,.2),(.0,.38,.23),(.17,.32,.18)): F.shape(at(ell(q,q*1.2,a,b),-.7,0,1,F),R)
    F.shape(at(Polygon(smooth([(-.3,-.36),(-.27,.05),(-.18,.27),(.04,.33),(.22,.2),(.24,.02),(.18,-.12),(.26,-.36)],8,True)),-.7,0,1,F),GOLD); F.shape(at(Polygon([(.2,.16),(.46,.05),(.2,-.02)]),-.7,0,1,F),'f08a1c'); F.shape(at(ell(.13,.2,.2,-.13),-.7,0,1,F),R); F.shape(ell(.08,.08,F.fx(-.62),.13),K)
    F.T(n['zh'],.52,.22,1.25,.46,W,'hei'); F.T(n['en'],.52,-.25,1.25,.2,W,'arial')
@light('chain','glad',2.8,1.35,refs=['10'],why='Orange with one white shape and a round-cornered name. Brand: our Gladwood.')
def chain_b(F,n):
    F.panel(rect(2.8,1.35),'ee7a14',frame='e8e4da'); F.shape(ell(.7,.7,F.fx(-.9),.0),W); F.stroke([(F.fx(-.9)+a*.24,-.03-.14*math.sqrt(max(0,1-a*a))) for a in np.linspace(-1,1,24)],'ee7a14',.06)
    for a in (-.13,.13): F.shape(ell(.09,.13,F.fx(-.9)+a,.13),'ee7a14')
    F.T(n['zh'],.42,.16,1.6,.5,W,'round'); F.T(n['en'],.42,-.36,1.3,.2,W,'arial')
@light('chain','hour',1.5,1.5,'low',refs=['19'],why='Square shop sign at pavement height with three colour bands. Brand: our Hour25 Mart.')
def chain_c(F,n):
    F.panel(rect(1.5,1.5),W)
    for c,y in ((B,.48),('17a08a',.3),('f08a1c',.12)): F.shape(rect(1.44,.15,0,y),c)
    F.shape(ell(.86,.86,0,.24),W); F.T('25',0,.24,.62,.5,B,'arial'); F.T(n['zh'],0,-.34,1.25,.24,B,'hei'); F.T(n['en'],0,-.58,1.0,.13,'17a08a','arial')
