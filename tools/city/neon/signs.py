"""The 24 review signs: eight families of pre-2010 neon, three signs each.

  python tools/city/neon/signs.py            draw every sign
  python tools/city/neon/signs.py N07 L03    draw some of them, neon or lightboxes
  python tools/city/neon/signs.py --lights   draw the lightboxes and the big signs for wide roads
  python tools/city/neon/signs.py --more 2   make 2 more of each hanging sign, with new names and colours
Output goes to captures/neon_kit. Run neon.sh to also render them in Godot.
Every drawing function works in metres and is called once per side of the sign.
"""
import argparse, json, math, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'street_review'))
from kit import *
import kit
from shop_names import Names, ROOT

OUT = ROOT/'captures/neon_kit'
RAINBOW = [RED, YELLOW, GREEN, BLUE, PINK]
CATS = [
 ('pawn','Pawnshop emblem','當舖蝠鼠吊金錢'), ('column','Tall column','直身招牌'), ('field','Banner on a field of tubes','燈管底橫牌'),
 ('picture','Picture sign','圖案招牌'), ('night','Nightlife','夜總會與酒吧'), ('front','Lit shopfront','門面燈海'),
 ('open','Loose letters on a frame','鐵架散字'), ('stack','Stacked sign','組合招牌')]
SIGNS = []
def sign(cat, trade, w, h, mount='blade', steps=1, refs=(), why='', suffix=0, **extra):
    def add(fn):
        SIGNS.append(dict(id=f'N{len(SIGNS)+1:02}', cat=cat, trade=trade, w=w, h=h, mount=mount, steps=steps, refs=list(refs), why=why, suffix=suffix, fn=fn, **extra)); return fn
    return add
def mir(F, p): return affinity.scale(p, F.flip, 1, origin=(0,0))

# ---- pawnshops
def bat(s=1, x=0, y=0):
    half = [(0,1.30),(.17,1.27),(.31,1.14),(.37,.96),(.55,.90),(.70,.98),(.84,1.17),(.86,.86),(.80,.55),(.66,.22),(.46,-.02),(.24,-.14)]
    return affinity.translate(affinity.scale(Polygon(half+[(-a,b) for a,b in half[::-1]]), s, s, origin=(0,0)), x, y)
def coin(s=1, x=0, y=0): return ell(1.36*s, 1.36*s, x, y-.66*s)
def emblem(F, n, c, x=0, y=0, s=1, fret=True, letters=RED, metal='8c1712', board='210a0c', mode='hatch'):
    b, o = mir(F, bat(s,x,y)), mir(F, coin(s,x,y)); X = F.fx(x)
    F.line([(X-.035*s,y+1.28*s),(X-.035*s,y+1.45*s)], YELLOW, piece=9); F.line([(X+.035*s,y+1.28*s),(X+.035*s,y+1.45*s)], YELLOW, piece=9)
    F.board(unary_union([b,o]), board); F.loop(ell(.2*s,.2*s,X,y+1.54*s), YELLOW, piece=9)
    if fret: F.fret(b.difference(o.buffer(-.02)), c, .1*s); F.fret(o, c, .1*s)
    else:
        for i in (.05,.11): F.loop(b.difference(o), c, inset=i*s); F.loop(o, c, inset=i*s)
    F.text(n['stem'], x, y+.50*s, 1.06*s, .52*s, letters, metal=metal, mode=mode, fill=ORANGE if letters==RED else None); F.text('押', x, y-.66*s, .92*s, .92*s, letters, metal=metal, mode=mode, fill=ORANGE if letters==RED else None)
@sign('pawn','pawn',1.75,3.1,refs=[16],why='The basic emblem: a bat holding a coin, key-pattern border, yellow hanging ring.')
def pawn_a(F,n): emblem(F,n,TEAL,y=-.1)
@sign('pawn','pawn',4.3,2.6,refs=[17],why='The emblem with a side banner. The name is written right to left, as on the 2007 sign.')
def pawn_b(F,n):
    r = rect(2.85,.98,.66,-.62); F.board(mir(F,r),'240a0c'); F.fret(mir(F,r),GREEN,.095)
    F.text(n['zh'], .74,-.62,2.25,.52, RED, metal='8c1712', fill=ORANGE, rtl=True); emblem(F,n,GREEN,x=-1.36,y=-.08,s=.84)
@sign('pawn','pawn',1.75,3.1,refs=['kwok'],why='The plainer version: yellow single-line frame and white letters. The study lists green, yellow or white frames with white or red letters.')
def pawn_c(F,n): emblem(F,n,YELLOW,y=-.1,fret=False,letters=WHITE,metal='b9b2a2',board='6e1212',mode='double')

# ---- columns
@sign('column','mahjong',1.2,4.9,refs=[6,27],why='Blue box with stepped corners and a double white line. Four red letters, four small white ones.')
def col_a(F,n):
    p = stepped(1.2,4.9,.13); F.board(p,'17439a'); F.loop(p,ICE,inset=.045); F.loop(p,ICE,inset=.1); F.loop(p,BLUE,inset=.15)
    F.text(n['zh'],0,.55,.76,3.3,RED,vertical=True,fill=ORANGE,metal='b98a2c')
    F.text('娛公',.18,-1.75,.27,.68,WHITE,vertical=True,style='wei',mode='outline',metal='c9b06a',r=.009); F.text('樂司',-.18,-1.75,.27,.68,WHITE,vertical=True,mode='outline',metal='c9b06a',r=.009)
@sign('column','driedsea',1.05,4.5,refs=[26],why='Red box, green rails down both sides, orange letters filled with slanted tubes.')
def col_b(F,n):
    p = rect(1.05,4.5); F.board(p,'7a100c')
    for x in (-.47,-.415,.415,.47): F.line([(x,-2.18),(x,2.18)],GREEN)
    F.text(n['zh'],0,0,.72,4.0,ORANGE,vertical=True,fill=YELLOW,metal='a02a12',angle=32)
@sign('column','sauna',1.1,5.0,refs=[17],why='Crown on top, green frame, and a violet field of tubes behind the letters.')
def col_c(F,n):
    p = rect(1.1,4.2,0,-.4); F.board(p,'1b1440'); F.loop(p,GREEN,inset=.045); F.loop(p,GREEN,inset=.1)
    F.field(rect(.84,3.0,0,.1),VIOLET,.085); F.text(n['zh'],0,.1,.7,2.8,PINK,vertical=True,style='li',fill=WHITE,mode='double',metal='4a1030')
    F.text('芬蘭浴',0,-1.95,.84,.27,YELLOW,style='round',mode='solid',metal=None,fat=0)
    c = [(-.46,1.76),(-.52,2.25),(-.25,2.02),(0,2.42),(.25,2.02),(.52,2.25),(.46,1.76),(-.46,1.76)]
    F.line(c,YELLOW,piece=9); F.line([(-.42,1.84),(.42,1.84)],YELLOW,piece=9)
    for x,y in ((-.52,2.31),(0,2.48),(.52,2.31)): F.loop(ell(.085,.085,x,y,20),RED,piece=9)

# ---- banners on a field
@sign('field','seafood',4.4,2.7,refs=[25],why='Blue-white tubes across the whole board, green frame with curls, orange letters.')
def fld_a(F,n):
    p = rect(4.4,2.7); F.board(p,'142a5e'); F.loop(p,GREEN,inset=.05); F.loop(p,GREEN,inset=.11); F.scroll_corners(4.06,2.36,GREEN,.44)
    F.field(rect(3.2,2.2),'5a9cff',.125,r=.0085); F.text(n['stem'],0,.52,2.3,1.02,RED,fill=ORANGE,metal='7d1c10'); F.text(n['suffix'],0,-.42,3.1,.66,RED,fill=ORANGE,metal='7d1c10')
    F.text('營業至深夜二時',0,-1.08,1.9,.2,YELLOW,style='thin',mode='solid',metal=None)
@sign('field','cafe',3.7,2.0,refs=[17],suffix=1,why='Upright blue tubes, rounded frame, pink name read right to left, white line below.')
def fld_b(F,n):
    p = rounded(3.7,2.0,.16); F.board(p,'101d52'); F.loop(p,ICE,inset=.05); F.loop(p,BLUE,inset=.11)
    F.field(rounded(3.36,1.66,.05),BLUE,.085,vertical=True,r=.0085); F.text(n['zh'],0,.27,3.0,.78,PINK,rtl=True,fill=RUBY,metal='3a0a1e')
    F.text(n['sub'],0,-.52,1.9,.36,WHITE,rtl=True,style='li',mode='outline',metal='33406e',r=.01)
@sign('field','seafood',3.8,2.1,refs=[17],suffix=1,why='The same frame without the field: dark board, green double frame, pink name, yellow trade line.')
def fld_c(F,n):
    p = rounded(3.8,2.1,.17); F.board(p,'0b2a1d'); F.loop(p,GREEN,inset=.05); F.loop(p,GREEN,inset=.115)
    F.text(n['stem'],0,.31,2.2,1.0,PINK,rtl=True,fill=RED,metal='5a0f24'); F.text(n['suffix'],0,-.6,1.9,.46,YELLOW,rtl=True,style='li',mode='outline',metal='4a3a10',r=.011)

# ---- pictures
@sign('picture','optician',3.5,1.75,refs=[2],why='A pair of glasses with one letter in each lens. The 1987 sign was a lit panel with painted glasses, so the tube version is ours.')
def pic_a(F,n):
    for i,x in enumerate((-.85,.85)):
        o = affinity.translate(rounded(1.42,1.08,.34),x,.18); F.board(o,'101a3a'); F.loop(o,BLUE,inset=.045); F.loop(o,ICE,inset=.1); F.text(n['stem'][i],x*F.flip,.18,.72,.72,RED,fill=ORANGE)
    F.line(smooth([(-.17,.3),(0,.42),(.17,.3)]),ICE,piece=9)
    for s in (-1,1): F.line([(s*1.56,.42),(s*1.72,.52)],ICE,piece=9)
    p = rect(2.1,.42,0,-.63); F.board(p,'0b2a1d'); F.loop(p,GREEN,inset=.045); F.text(n['suffix'],0,-.63,.75,.29,YELLOW,style='round',mode='solid',metal=None)
@sign('picture','noodle',3.7,1.9,refs=[30,'fish'],why='An animal in outline with the name inside it, like the 2006 cow sign. Here it is a fish, for a fish congee shop.')
def pic_b(F,n):
    q = lambda pts: [(F.fx(x),y) for x,y in pts]
    body = [(-1.62,.05),(-1.35,.42),(-.8,.68),(-.1,.74),(.55,.56),(1.0,.24),(1.3,.42),(1.7,.72),(1.58,.1),(1.72,-.56),(1.3,-.3),(1.0,-.14),(.5,-.48),(-.15,-.68),(-.85,-.62),(-1.38,-.32)]
    c = smooth(q(body),8,True); p = Polygon(c).buffer(0); F.board(p,'0c2440',edge='28405c'); F.loop(p,ICE,inset=.05); F.loop(p,BLUE,inset=.11)
    F.line(smooth(q([(-.92,.5),(-.72,.05),(-.92,-.44)])),ICE,piece=9); F.loop(ell(.17,.17,F.fx(-1.18),.2,24),YELLOW,piece=9)
    F.line(smooth(q([(-.35,.76),(.0,.93),(.4,.62)])),ICE,piece=9); F.line(smooth(q([(-.2,-.72),(.1,-.9),(.32,-.6)])),ICE,piece=9)
    F.text(n['zh'],.12,.03,1.46,.36,RED,fill=ORANGE,mode='outline',r=.0115)
@sign('picture','herbal',4.3,1.5,refs=[7],why='A steaming bowl on its own panel beside the name. Pink-red board, green frame, white list of drinks.')
def pic_c(F,n):
    a, b = rect(1.15,1.5,-1.575,0), rect(3.1,1.22,.6,0); F.board(mir(F,b),'9c1f3a'); F.loop(mir(F,b),GREEN,inset=.045); F.loop(mir(F,b),GREEN,inset=.1); F.board(mir(F,a),'2b4a9c')
    X = F.fx(-1.575); F.line(smooth([(X-.4,.02),(X-.32,-.3),(X-.14,-.46),(X+.14,-.46),(X+.32,-.3),(X+.4,.02)]),WHITE,piece=9); F.loop(ell(.8,.17,X,.03),WHITE,piece=9); F.line([(X-.36,-.58),(X+.36,-.58)],WHITE,piece=9)
    for d in (-.2,0,.2): F.line(smooth([(X+d,.2),(X+d+.06,.34),(X+d-.05,.48),(X+d+.02,.62)]),GREEN,piece=9)
    F.text(n['zh'],.6,.14,2.55,.62,WHITE,fill=RED,metal='6d0f18'); F.text('廿四味 五花茶 夏枯草',.6,-.38,2.0,.19,WHITE,style='round',mode='solid',metal=None,gap=.0)

# ---- nightlife
@sign('night','bar',3.6,1.75,refs=[1],why='An oval board with a flowing English name, as on Peking Road in the 1980s.')
def ngt_a(F,n):
    p = ell(3.6,1.75); F.board(p,'0b1c36'); F.loop(p,TEAL,inset=.05); F.loop(p,BLUE,inset=.12)
    F.text(n['stem'],0,.06,2.6,.62,PINK,style='script',mode='double',fill=WHITE,metal='4a0f2c'); F.text(n['suffix'].upper(),0,-.5,.75,.19,YELLOW,style='block',mode='solid',metal=None)
    X = F.fx(0); F.line(smooth([(X+.05,.76),(X-.13,.68),(X-.15,.54),(X+.05,.46)]),YELLOW,piece=9); F.line(smooth([(X+.05,.76),(X-.03,.66),(X-.03,.55),(X+.05,.46)]),YELLOW,piece=9)
@sign('night','nightclub',3.4,2.3,refs=[0],why='Slanted shapes stacked over the street: pink stripes, a yellow tab, Chinese below. From the 1971 photo.')
def ngt_b(F,n):
    a = Polygon([(-1.7,1.15),(1.7,1.15),(1.28,.08),(-1.28,.08)]); F.board(a,'3a0c26'); F.field(a.buffer(-.13,join_style=2),PINK,.105); F.loop(a,PINK,inset=.05); F.text(n['stem_en'],0,.6,2.3,.42,WHITE,style='block',mode='double',fill=PINK,metal='2a0a1c')
    b = Polygon([(-1.32,.03),(1.12,.03),(1.32,-.43),(-1.12,-.43)]); F.board(mir(F,b),'2a2108'); F.loop(mir(F,b),YELLOW,inset=.045); F.text('NIGHT CLUB & BAR',0,-.2,1.75,.21,YELLOW,style='block',mode='solid',metal=None)
    c = rect(2.3,.62,0,-.79); F.board(c,'2c0a12'); F.loop(c,RED,inset=.045); F.text(n['zh'],0,-.79,1.9,.38,RED,mode='outline',r=.011,metal='5a1010')
@sign('night','nightclub',1.25,5.6,refs=[12],why='A tall column for an upstairs club. Vine border with red dots, rounded pink letters, and a flower that gives the floor.')
def ngt_c(F,n):
    p = rect(1.25,5.6); F.board(p,'0f5f6b'); F.vine(p,GREEN,RED,inset=.1); F.text(n['zh'],0,.62,.72,3.9,PINK,style='round',vertical=True,mode='double',fill=WHITE,metal='7a1238')
    for sgn in (1,-1):
        for i in range(5):
            t = math.radians(30+i*30); u = np.array([math.cos(t),math.sin(t)*sgn]); v = np.array([-u[1],u[0]]); o = np.array([0,-2.02])
            F.line(smooth([tuple(o+u*.2),tuple(o+u*.33+v*.07),tuple(o+u*.44),tuple(o+u*.33-v*.07),tuple(o+u*.2)]),WHITE,.0105,piece=9)
    F.text('6/F',0,-2.02,.42,.17,YELLOW,style='block',mode='solid',metal=None)

# ---- lit shopfronts
@sign('front','mahjong',8.0,1.9,'canopy',steps=5,refs=[8,9],why='Rainbow tubes run over a curved canopy, with an arch for the name. The colours chase along it.')
def fr_a(F,n):
    p = rect(8.0,1.9); F.board(p,'1a1216'); F.field(rect(7.96,1.62,0,.12),RED,.062,vertical=True,r=.013,colors=RAINBOW,step=True); F.line([(-3.95,-.8),(3.95,-.8)],YELLOW,.016); F.line([(-3.95,-.87),(3.95,-.87)],YELLOW,.016)
def arch(F,n):
    p = ell(2.5,2.5,0,-.6).intersection(rect(2.6,1.3,0,.05)); F.board(p,'0d2a18')
    for i in range(23):
        t = math.radians(8+i*164/22); F.line([(.62*math.cos(t),-.6+.62*math.sin(t)),(1.02*math.cos(t),-.6+1.02*math.sin(t))],GREEN,piece=9)
    for r,c in ((1.08,ICE),(1.14,BLUE),(1.2,ICE)): F.line([(r*math.cos(t),-.58+r*math.sin(t)) for t in np.linspace(.03,math.pi-.03,60)],c)
    b = rect(2.1,.5,0,-.33); F.board(b,'5a0c0c',solid=False); F.loop(b,YELLOW,inset=.04); F.text(n['zh'],0,-.33,1.75,.38,RED,fill=ORANGE,mode='outline',r=.0115)
@sign('front','fashion',5.4,1.05,'wall',refs=[21],why='An arcade entrance: pale green tubes edge to edge, blue letters standing on them.')
def fr_b(F,n):
    p = rect(5.4,1.05); F.board(p,'4b6a55'); F.field(rect(5.34,.99),'7dff8a',.075,r=.010); F.text(n['zh'],0,0,4.3,.78,BLUE,style='round',mode='double',fill=BLUE,metal='0a1548',gap=.35)
@sign('front','arcade',4.4,2.85,'wall',steps=3,refs=[19],why='A castle and a rainbow for a game centre. The bands light one after another.')
def fr_c(F,n):
    dome = ell(3.5,3.3,.4,-.75).intersection(rect(3.5,2.0,.4,.25)); cas = unary_union([rect(1.05,1.55,-1.6,.02),rect(.3,.6,-1.6,1.0),rect(.24,.5,-2.0,.9),rect(.24,.5,-1.2,.9)]); bar = rounded(4.4,.5,.24,0,-1.0)
    F.board(unary_union([dome,cas,bar]),'1a1430')
    for i,c in enumerate((RED,YELLOW,GREEN,BLUE,PINK)):
        r = 1.0-i*.055; F.line([(.4+1.72*r*math.cos(t),-.75+1.6*r*math.sin(t)) for t in np.linspace(.0,math.pi*(.79-.012*i),70)],c,.0135,step=i)
    for x,y,w in ((-1.6,1.3,.15),(-2.0,1.15,.12),(-1.2,1.15,.12)): F.line([(x-w,y-.1),(x,y+.14),(x+w,y-.1)],PINK,piece=9); F.loop(rect(w*1.7,.38,x,y-.33),ICE,piece=9)
    F.loop(rect(.95,1.0,-1.6,.12),ICE); F.line([(-1.78,-.4),(-1.78,-.05)]+[(-1.6+.18*math.cos(t),-.05+.18*math.sin(t)) for t in np.linspace(math.pi,0,12)]+[(-1.42,-.4)],YELLOW,piece=9)
    F.text(n['zh'],.42,-.18,2.3,.6,YELLOW,style='round',mode='hatch',fill=ORANGE,metal='6a3a08'); F.loop(bar,RED,inset=.05); F.text(n['en'],0,-1.0,3.5,.2,WHITE,style='block',mode='solid',metal=None)

# ---- loose letters
@sign('open','sports',5.3,3.5,'open',refs=[11],why='No board at all. Red metal letters stand on a steel frame, two huge ones at the street end.')
def opn_a(F,n):
    F.text(n['stem'],1.8,.1,1.5,3.1,RED,vertical=True,fill=ORANGE,metal='b0281c',solid=True); F.text(n['suffix'],-.9,-1.12,3.3,.72,RED,rtl=True,fill=ORANGE,metal='b0281c',solid=True)
@sign('open','tailor',4.8,1.7,'wall',refs=[20],why='Single letters fixed to a rough blue-green wall, Chinese over English.')
def opn_b(F,n):
    F.board(rect(4.8,1.7),'5f9d9b',edge='5f9d9b'); F.text(n['zh'],0,.32,2.7,.62,RUBY,style='round',fill=PINK,mode='double',metal='8a2230',gap=.25,solid=True); F.text(n['en'],0,-.42,3.3,.32,WHITE,style='block',mode='double',metal='c8c8c0',r=.011,solid=True)
@sign('open','hardware',1.3,4.4,'open',refs=[11],why='Our variation: the same loose letters as one upright line, with a small arrow to the door.')
def opn_c(F,n):
    F.text(n['zh'],0,.28,.95,3.7,ORANGE,vertical=True,fill=YELLOW,metal='a83a16',solid=True); q=lambda x:F.fx(x); F.line([(q(.5),-1.72),(q(.5),-1.95),(q(-.35),-1.95)],GREEN,piece=9); F.line([(q(-.18),-1.8),(q(-.42),-1.95),(q(-.18),-2.1)],GREEN,piece=9)

# ---- stacks
def duck(F,x,y,s,c):
    """A whole roast duck: plump body, neck curved up, bill, wing and tail."""
    q = lambda pts: [(F.fx(x)+a*s,y+b*s) for a,b in pts]
    F.line(smooth(q([(-.72,.22),(-.42,.12),(-.05,.16),(.16,.3),(.2,.58),(.34,.74),(.5,.68),(.52,.56),(.44,.44),(.46,.2),(.42,-.12),(.16,-.36),(-.2,-.38),(-.5,-.2),(-.72,.22)]),8),c,piece=9)
    F.line(q([(.52,.66),(.74,.58),(.52,.54)]),YELLOW,piece=9); F.line(smooth(q([(-.36,.0),(-.1,.04),(.14,-.04),(.0,-.2),(-.2,-.18)])),c,piece=9); F.loop(ell(.05*s,.05*s,F.fx(x)+.38*s,y+.62*s,12),YELLOW,piece=9)
@sign('stack','peking',4.2,3.4,refs=[28],why='One L-shaped box: the dish runs down the side, the name along the bottom, a small panel sits in the corner.')
def stk_a(F,n):
    p = mir(F,unary_union([rect(1.05,3.4,-1.575,0),rect(4.2,1.15,0,-1.125)])); F.board(p,'1a0f12'); F.loop(p,RED,inset=.05); F.loop(p,ORANGE,inset=.11)
    F.text('京菜',-1.575,.72,.74,1.55,GREEN,vertical=True,style='li',fill=TEAL,metal='0f3a22'); duck(F,-1.6,-.62,.52,RED)
    F.text(n['zh'],.42,-.98,2.9,.55,ORANGE,style='li',fill=YELLOW,metal='6a2a0c'); F.text(n['en'],.42,-1.42,2.5,.17,YELLOW,style='block',mode='solid',metal=None)
    b = mir(F,rect(2.6,1.35,.66,.32)); F.board(b,'0a1424'); F.loop(b,ICE,inset=.05); F.loop(b,ICE,inset=.1); F.text(n['sub'],.66,.55,1.9,.38,YELLOW,style='li',mode='outline',r=.011,metal='3a3010'); F.text('PEKING DUCK',.66,.05,1.5,.2,WHITE,style='block',mode='solid',metal=None)
@sign('stack','chiuchow',3.7,3.5,refs=[2],why='One big board with four sizes of text. Key-pattern border, and the white name breaks through the top edge.')
def stk_b(F,n):
    p = rect(3.7,3.0,0,-.2); F.board(p,'08110f'); F.fret(p,TEAL,.115)
    F.board(rect(2.7,.4,0,1.28),'08110f',solid=False,edge='08110f'); F.text(n['stem'],0,1.12,2.3,1.05,WHITE,fill=WHITE,metal='8d8878'); F.text(n['suffix'],0,.12,2.9,.68,ORANGE,style='li',fill=YELLOW,metal='7a3208')
    F.text(n['en'],0,-.5,2.9,.17,YELLOW,style='block',mode='solid',metal=None); F.text('滷水鵝片  馳名凍蟹',0,-.86,2.3,.23,WHITE,style='round',mode='solid',metal=None,gap=0); F.text('COLD CRAB & SOY GOOSE',0,-1.17,2.1,.13,GREEN,style='block',mode='solid',metal=None); F.text('通宵營業',0,-1.42,.95,.2,RED,style='round',mode='solid',metal=None)
@sign('stack','seafood',4.5,2.9,refs=[22],why='Two neighbours share one steel frame: gold tubes with a vine border, green tubes with pink arrows.',second='jewellery')
def stk_c(F,n):
    a, b = rect(4.5,1.35,0,.775), rect(4.5,1.35,0,-.775)
    F.board(a,'5a3208'); F.field(rect(4.1,.97,0,.775),'ff9a1a',.07,vertical=True); F.vine(a,GREEN,RED,inset=.095); F.text(n['zh'],0,.775,3.6,.68,YELLOW,rtl=True,style='wei',fill=YELLOW,metal='3a2004')
    F.board(b,'0a3a1c'); F.field(rect(4.1,.95,0,-.775),GREEN,.075,vertical=True); F.loop(b,PINK,inset=.035); F.chevrons(b,PINK,inset=.115); F.text(n['second']['zh'],0,-.775,3.3,.74,YELLOW,rtl=True,fill=YELLOW,metal='3a2606')

# ---- build
# Colour changes for the extra signs. Pawnshops only change the frame: red letters are part of the trade.
SWAPS = [{}, {RED:GREEN,ORANGE:TEAL,GREEN:PINK,TEAL:VIOLET,PINK:YELLOW,YELLOW:RED}, {RED:PINK,ORANGE:WHITE,PINK:RED,GREEN:ICE,TEAL:BLUE,BLUE:VIOLET,YELLOW:GREEN},
         {RED:YELLOW,YELLOW:TEAL,GREEN:RED,BLUE:GREEN,PINK:ORANGE,VIOLET:RUBY}]
PAWN = [{}, {TEAL:YELLOW,GREEN:TEAL,YELLOW:GREEN}, {TEAL:WHITE,GREEN:YELLOW,YELLOW:TEAL}, {TEAL:GREEN,GREEN:ICE,YELLOW:RED}]
def swaps(s, v):
    from lightbox import R, G, B, Y, W, SKY, PLUM
    if s['cat'] == 'chain' or s.get('chain'): return {}
    if 'cls' in s: return [{}, {R:B,B:G,G:R}, {R:G,G:B,B:R}, {R:PLUM,B:R,G:B}][v%4]
    return (PAWN if s['cat']=='pawn' else SWAPS)[v%4]
def every():
    from lightbox import LIGHTS
    from roadsigns import ROAD
    return SIGNS + LIGHTS + ROAD
def names(more=0):
    """Names for the review signs, the lightboxes, then the extra ones. Nothing repeats."""
    from lightbox import CHAIN
    N = Names(2010); out = {}
    for v in range(more+1):
        for s in every():
            if v and (s['cat']=='chain' or s.get('chain') or s['mount']=='canopy'): continue
            key = s['id']+(f'_{v}' if v else '')
            if s['cat']=='chain' or s.get('chain'): zh, en = CHAIN[s['trade']]; out[key] = dict(trade='chain',zh=zh,en=en,stem=zh,stem_en=en); continue
            n = N.bar(key) if s['trade']=='bar' else N.make(s['trade'], s['suffix'], key)
            if s.get('second'): n['second'] = N.make(s['second'], 0, key)
            out[key] = n
    return out
def loops_of(F):
    from atlas_kit import outlines
    m = F.letter_solid[::SS,::SS]; k = F.k/SS
    return [[[u/k-F.w/2, F.h/2-v/k] for u,v in c] for c in outlines(Image.fromarray((m*255).astype(np.uint8)))]
def build(key, n, v=0):
    s = next(s for s in every() if s['id']==key.split('_')[0]); two = s['mount'] in ('blade','open','low'); info = {k:x for k,x in s.items() if k not in ('fn','cls')}; info.update(id=key, name=n, two=two)
    if 'cls' in s:
        from lightbox import depth
        info['depth'] = .26 if s['mount'] == 'wall' else depth(s['w'], s['h'])
    kit.SWAP.clear(); kit.SWAP.update(swaps(s, v))
    for side, flip in (('f',1),('b',-1)) if two else (('f',1),):
        F = s.get('cls', Face)(s['w'], s['h'], flip, steps=s['steps'], cap=1024 if v else 2048); F.tint = sum(map(ord, key+n['zh'])); s['fn'](F, n); F.save(OUT/f"textures/{key}_{side}")
        if flip == 1 and s.get('lit_sides'):
            from lightbox import TINT, W
            info['side_light'] = [round(float(x),3) for x in rgb(W)*TINT[F.tint%len(TINT)]*F.level*.85]      # the same white as the face, a little dimmer
        if flip == 1:
            info.update(fw=F.w, fh=F.h, sides=[[list(map(float,q)) for q in ring(g)] for g in F.solids], letters=loops_of(F) if hasattr(F,'letter_solid') else [])
            g = np.asarray(Image.open(OUT/f"textures/{key}_{side}_glow0.png").convert('RGB')).reshape(-1,3)/255 if 'cls' in s else F.glow[0].reshape(-1,3); lit = g[g.max(1)>.2]; info['light'] = [float(x) for x in lit.mean(0)]; info['lit_share'] = float(len(lit)/len(g))
    if s['mount']=='canopy':
        F = Face(2.6,1.45); arch(F, n); F.save(OUT/f"textures/{key}_arch"); info['arch'] = [F.w, F.h, [[list(map(float,q)) for q in ring(g)] for g in F.solids]]
    return info
def draw(jobs, path, keep):
    rows = {r['id']:r for r in json.loads(path.read_text())} if keep and path.exists() else {}
    with ProcessPoolExecutor(8) as pool:
        for r in pool.map(build, *zip(*jobs)): rows[r['id']] = r
    path.write_text(json.dumps([rows[k] for k in sorted(rows)], ensure_ascii=False, indent=1)); print(path.name, len(rows), 'signs')
def main():
    p = argparse.ArgumentParser(); p.add_argument('ids', nargs='*'); p.add_argument('--lights', action='store_true'); p.add_argument('--more', type=int, default=0); a = p.parse_args()
    for d in ('textures','frames','pieces'): (OUT/d).mkdir(parents=True, exist_ok=True)
    N = names(a.more)
    if a.more: return draw([(k, n, int(k.split('_')[1])) for k, n in N.items() if '_' in k], OUT/'more.json', False)
    for letter, file in (('N','signs.json'),('L','lights.json'),('R','road.json')):
        ids = [k for k in N if k[0]==letter and (k in a.ids if a.ids else (letter!='N')==a.lights)]
        if ids: draw([(k, N[k], 0) for k in ids], OUT/file, bool(a.ids))
if __name__ == '__main__': main()
