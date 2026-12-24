"""Nine big signs for wide roads, from dated photos of Nathan Road (January 2007, October 2007, March 2009).
The jewellers are our own chains from the brand guide: on Nathan Road the chains did use neon."""
import math
from kit import *
from lightbox import Box, W as LW, K as LK, B as LB, R as LR, GOLD
RCATS = [('jeweller','Jeweller','金行大招牌'), ('bigname','Big name board','大字招牌'), ('tower','Tower column and billboard','高身招牌')]
ROAD = []
def road(cat, trade, w, h, mount='blade', refs=(), why='', suffix=0, **extra):
    def add(fn):
        ROAD.append(dict(id=f'R{len(ROAD)+1:02}', cat=cat, trade=trade, w=w, h=h, mount=mount, steps=1, refs=list(refs), why=why, suffix=suffix, fn=fn, **extra)); return fn
    return add

@road('jeweller','chu',2.9,8.2,refs=['01','04'],chain=True,why='Tall dark board, double white frame, three red letters as high as a floor.')
def jw_a(F,n):
    p = rect(2.9,8.2); F.board(p,'1c0a0c'); F.loop(p,WHITE,inset=.07,r=.022); F.loop(p,WHITE,inset=.17,r=.022); F.text(n['zh'],0,0,2.1,7.2,RED,vertical=True,fill=ORANGE,metal='7a1410',r=.02,style='li')
@road('jeweller','chau',7.0,2.5,refs=['01'],chain=True,why='Wide maroon board with a white frame and white letters. Bold, plain and easy to read from a bus.')
def jw_b(F,n):
    p = rounded(7.0,2.5,.12); F.board(p,'3a0d16'); F.loop(p,WHITE,inset=.08,r=.02); F.loop(p,WHITE,inset=.17,r=.02); F.text(n['zh'],0,.32,4.9,1.25,WHITE,style='round',mode='double',metal='c9c2b2',r=.018); F.text(n['en'],0,-.78,5.2,.42,WHITE,style='arial',mode='outline',metal='c9c2b2',r=.014)
@road('jeweller','kau',1.15,8.6,refs=['01','04'],chain=True,why='A thin column in two halves: red with Chinese above, blue with English below.')
def jw_c(F,n):
    F.board(rect(1.15,8.6),'14161f'); a, b = rect(1.03,4.5,0,1.98), rect(1.03,3.75,0,-2.2); F.board(a,'5a0c10',solid=False); F.board(b,'0d1f6a',solid=False); F.loop(a,RED,inset=.05,r=.016); F.loop(b,BLUE,inset=.05,r=.016)
    F.text(n['zh'],0,1.98,.72,4.0,WHITE,vertical=True,style='li',mode='double',metal='b9b2a2',r=.014)
    t = n['en'].split()[1]
    for i,c in enumerate(t): F.text(c,0,-.66-i*3.1/(len(t)-1),.3,.27,WHITE,style='arial',mode='solid',metal=None)

@road('bigname','electric',6.2,2.7,'open',refs=['04','10'],why='Two huge yellow letters on an open frame over the road. No board, no small print.')
def bg_a(F,n): F.text(n['stem'],0,0,5.8,2.45,YELLOW,fill=ORANGE,metal='8a5a10',r=.02,solid=True)
@road('bigname','watch',3.7,4.9,refs=['01'],why='Green double frame around two panels. The real one listed watch brands. Ours lists what the shop does.')
def bg_b(F,n):
    p = rect(3.7,4.9); F.board(p,'0c1410'); F.loop(p,GREEN,inset=.06,r=.018); F.loop(p,GREEN,inset=.15,r=.018); F.line([(F.fx(-.75),-2.28),(F.fx(-.75),2.28)],GREEN,r=.016); F.line([(F.fx(-.75),0),(F.fx(1.68),0)],GREEN,r=.016)
    F.text(n['zh'],-1.24,0,.62,4.2,RED,vertical=True,fill=ORANGE,r=.014); c = ell(1.0,1.0,F.fx(.47),1.35); F.loop(c,YELLOW,r=.018); F.line([(F.fx(.47),1.68),(F.fx(.47),1.35),(F.fx(.47)+.22,1.24)],WHITE,r=.016,piece=9)
    F.text('名錶',.47,.42,1.3,.5,YELLOW,style='li',mode='double',metal='4a3a10'); F.text('維修',.47,-.68,1.7,.66,RED,style='li',mode='double',metal='4a1010'); F.text('SINCE 1968',.47,-1.62,1.7,.26,WHITE,style='arial',mode='solid',metal=None)
@road('bigname','club',7.4,2.7,refs=['01'],why='A clubhouse board: two gold columns hold the name, mahjong tiles run around the second half.')
def bg_c(F,n):
    F.board(rect(7.4,2.7),'10121a')
    for x in (-3.4,-.35):
        for k in (-.13,0,.13): F.line([(F.fx(x)+k,-1.0),(F.fx(x)+k,.95)],ORANGE,r=.015)
        for y in (-1.1,1.05): F.loop(rect(.52,.14,F.fx(x),y),YELLOW,r=.014)
    F.line([(F.fx(-3.6),1.2),(F.fx(-.15),1.2)],YELLOW,r=.016); F.text(n['stem'],-1.88,.42,2.2,.98,YELLOW,fill=ORANGE,metal='6a4a10',r=.015); F.text('聯誼會',-1.88,-.62,2.1,.62,ORANGE,metal='6a4a10')
    cols = [WHITE,GREEN,RED,ICE]; i = 0
    for x in [.2+.36*j for j in range(10)]:
        for y in (1.1,-1.1): F.loop(rounded(.25,.32,.05,F.fx(x),y),cols[i%4],r=.011); F.loop(ell(.09,.09,F.fx(x),y,16),cols[(i+2)%4],r=.011); i += 1
    F.text('會員有禮',1.82,.38,2.5,.55,GREEN,style='li',mode='double',metal='0c3a1a'); F.text('24小時服務',1.82,-.38,2.5,.42,YELLOW,style='round',mode='solid',metal=None,whole=True)

@road('tower','seafood',2.5,11.0,refs=['05'],suffix=1,why='Green tubes from top to bottom, key-pattern edge, red letters outlined in yellow. As tall as four floors.')
def tw_a(F,n):
    p = rect(2.5,11.0); F.board(p,'0a3a1c'); F.field(rect(2.0,10.4),GREEN,.13,vertical=True,r=.013); F.fret(p,YELLOW,.17,r=.015,inset=.14); F.text(n['zh'],0,0,1.6,9.4,RED,vertical=True,fill=YELLOW,mode='double',metal='7a1410',r=.02)
@road('tower','grand',1.5,9.0,refs=['05'],why='Hotel column: a pale blue lightbox with English letters one under the other, Chinese at the foot.',cls=Box,side='c9c8c0')
def tw_b(F,n):
    F.panel(rect(1.5,9.0),'49a3bd','2d7f9e'); t = (n['stem_en']+' HOTEL').replace(' ','·'); h = 6.6/len(t)
    F.shape(rect(1.38,.8,0,4.05),LW); F.shape(rect(.46,.6,F.fx(-.3),4.05),LR); F.shape(rect(.46,.6,F.fx(.3),4.05),GOLD)
    for i,c in enumerate(t):
        if c != '·': F.T(c,0,3.3-i*h,.62,h*.72,LW,'arial')
    F.T(n['stem'],0,-3.72,1.1,.5,LW,'hei'); F.T('酒店',0,-4.2,.8,.36,LW,'hei')
@road('tower','watch',8.0,4.2,refs=['04'],why='A printed billboard lit from behind: one drawn watch, a name and a lot of empty blue.',cls=Box,side='8c9296')
def tw_c(F,n):
    F.panel(rect(8.0,4.2),'2f8fa0','cfe6e4',frame='30363a',rim=.06); x = F.fx(-2.55)
    F.shape(Polygon([(x-.42,1.9),(x+.42,1.9),(x+.52,.8),(x-.52,.8)]),'5a3a22'); F.shape(Polygon([(x-.42,-1.9),(x+.42,-1.9),(x+.52,-.8),(x-.52,-.8)]),'5a3a22'); F.shape(ell(2.1,2.1,x,0),'c9a24a'); F.shape(ell(1.8,1.8,x,0),LW)
    for i in range(12): a = i*math.pi/6; F.stroke([(x+.72*math.sin(a),.72*math.cos(a)),(x+.84*math.sin(a),.84*math.cos(a))],LK,.05)
    F.stroke([(x,0),(x-.3,.36)],LK,.08); F.stroke([(x,0),(x+.42,.5)],LK,.05); F.T(n['zh'],1.2,.45,3.9,1.0,'123a4a','song'); F.T('準時到站',1.2,-.55,2.7,.5,LR,'hei'); F.T(n['en'],1.2,-1.3,3.0,.28,'123a4a','arial')
