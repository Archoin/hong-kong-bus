"""One room behind several shop fronts and street windows. Every opening is a hole in the wall of the same room.

  python tools/city/windows/rooms.py                 the rooms of block_1_3: every shop there with more than one opening
  python tools/city/windows/rooms.py --sheet         all 24 designs over the same three test openings, to look at

A room is one set of three wide pictures (back, middle, front), drawn once for the whole shop. An opening shows the piece of the room that lies
behind it, so shelves, counter and characters run on behind the piers, and nothing repeats. The floor inside is level; on a slope the openings climb
past it, and a lower opening shows more of the front of the counter. Round a corner the room is laid out flat along both walls.

Every design has one long thing that starts in the first opening and ends in the last one, and two that talk to each other across the shop.
A recipe never says where a speech bubble or a card goes: Stage looks for a free place inside the opening, and makes the speaker smaller if there is none.
So no words can end up behind a wall or over a face, whatever the openings are.
"""
import json, math, sys
import stores as S
from windows import *
from windows import STONE
from folk import mix
U = 1000/4.5; PXM = 300; WIDE = 2.7     # drawing units in a metre, as in windows.py; picture dots in a metre; a wider opening counts as two places for people
ROOMS, TALK = {}, {}
def room(kind, *talk):
    """talk: what the first one says, what the last one says, the card, and all that in English."""
    def add(fn): ROOMS[kind] = fn; TALK[kind] = talk; return fn
    return add
ALL = ('man','woman','older_man','older_woman')

class Hole:
    """An opening, in metres: x along the wall, y above the lowest floor."""
    def __init__(s, x, y, w, h): s.x, s.y, s.w, s.h = x, y, w, h; s.mid, s.top = x+w/2, y+h
class Box:
    def __init__(s, holes, pad=.9):       # the room goes on past the last openings, so its side walls are only seen from far to the side
        s.h = holes; s.x0 = min(h.x for h in holes)-pad; s.y1 = max(h.top for h in holes)+.03; s.w = max(h.x+h.w for h in holes)+pad-s.x0; s.hh = s.y1-min(h.y for h in holes)+.03; s.W, s.H = s.w*U, s.hh*U
    def X(s, m): return (m-s.x0)*U
    def Y(s, m): return (s.y1-m)*U
def holes(secs):
    lo = min(s['corner'][1] for s in secs); x, o = 0, []
    for i, s in enumerate(secs):
        if i: x += S.gap(secs[i-1], s)
        side, y0, y1 = (S.SIDE, S.RISER, s['h']-S.HEAD) if s['kind'] == 'shopfronts' else (.04, .06, s['h']-.06)
        if 'awning' in s: y1 = min(y1, s['awning']['corner'][1]-s['corner'][1])
        o.append(Hole(x+side, s['corner'][1]-lo+y0, s['w']-2*side, y1-y0)); x += s['w']
    return o

class Zone:
    """An opening, or half of a wide one, in drawing units."""
    def __init__(s, l, r, t, b): s.l, s.r, s.t, s.b, s.w, s.cx, s.busy, s.low = l, r, t, b, r-l, (l+r)/2, [], []
def meet(a, b): return max(0, min(a[2],b[2])-max(a[0],b[0]))*max(0, min(a[3],b[3])-max(a[1],b[1]))
def wide(lines): return max(sum(1 if ord(c) > 255 else .58 for c in t) for t in lines)

class Stage:
    open = False      # can one see behind the counter? Only round a corner: corner.py
    def __init__(s, q, B):
        s.q, s.B, s.W, s.H, s.used = q, B, B.W, B.H, q.used; s.back = ''; s.people, s.over, s.words, s.front, s.placed = [], [], [], [], []
        low, high = max(h.y for h in B.h), min(h.top for h in B.h); s.c = B.Y(low+max(.17, min(.6, .17+(high-low-1.05)*.45)))      # the top of the counter: seen through every opening
        s.holes = [Zone(B.X(h.x), B.X(h.x+h.w), B.Y(h.top), B.Y(h.y)) for h in B.h]; s.z = []
        for h in s.holes: n = 2 if h.w > WIDE*U else 1; s.z += [Zone(h.l+i*h.w/n, h.l+(i+1)*h.w/n, h.t, h.b) for i in range(n)]
        s.a, s.e, s.mid = s.z[0], s.z[-1], s.z[1:-1]; k = q.seed%len(TALK[q.kind]); s.lit = ''; n = min(getattr(B,'n',len(B.h)),6); s.said = [None if t is None else tuple(v.replace('{n}','一兩三四五六'[n-1]) for v in t) if not isinstance(t,str) else t.replace('{n}','one two three four five six'.split()[n-1]).replace('{s}','s'*(n > 1)) for t in TALK[q.kind][k]]
    # ---- the still parts
    def rows(s, step, fn, y0=0, dy=1e9, x0=0):
        """fn(x, y, i, j) every step units along the wall, and again every dy down"""
        o, j = '', 0
        while y0+j*dy < s.c+140 and (dy < 1e8 or j == 0): o += ''.join(fn(x0+i*step, y0+j*dy, i, j) for i in range(int((s.W-x0)//step)+2)); j += 1
        return o
    def counter(s, c, hi=None, panel=None):
        o = R(-20,s.c,s.W+40,s.H,c)+R(-20,s.c,s.W+40,14,hi or mix(c,'#ffffff',.35)); s.lit += cut(o)+(''.join(R(x,s.c+34,150,s.H,panel,4) for x in range(20,int(s.W),190)) if panel else '')
    # ---- people and cats behind the counter
    def fit(s, z, f, zh, high, half, head):
        """Size and place for somebody of this height (at size 1), so that the words fit beside or above. Returns size, x, and the bubble."""
        room_ = s.c-z.t-10; best = None; far = abs(z.cx-s.W/2); side = 1 if z.cx < s.W/2 else -1       # seen from the middle of the shop, the room slides behind the inner edge of a side window: words keep away from it
        for k in range(12):
            sc = min(1.14, room_/high)*(1-k*.045); x = min(max(z.l+z.w*f, z.l+half*sc+4), z.r-half*sc-4) if z.w > 2*half*sc else z.cx
            hx, hy, hr = x+head[0]*sc, s.c-head[1]*sc, head[2]*sc; face = (hx-hr, hy-hr, hx+hr, hy+hr)
            if not zh:
                spots = [z.l+half*sc+4+(z.w-2*half*sc-8)*i/20 for i in range(21)] if z.w > 2*half*sc+8 else [x]; x = min(spots, key=lambda v: sum(meet((v-hr,face[1],v+hr,face[3]), o) for o in z.busy)*.1+abs(v-x)); face = (x+head[0]*sc-hr, face[1], x+head[0]*sc+hr, face[3]); return sc, x, face, None
            for size in (30, 27, 24, 21):
                w, h = wide(zh)*size+size*1.5, len(zh)*size*1.2+size*.8
                if w > z.w-16: continue
                for i in range(13):
                    for j in range(9):
                        bx = z.l+8+w/2+(z.w-16-w)*i/12; by = z.t+16+h/2+(max(0, s.c-30-z.t-16-h))*j/8; r = (bx-w/2, by-h/2, bx+w/2, by+h/2)
                        over = meet(r, face)+sum(meet(r, o) for o in z.busy)+.4*meet(r, (x-half*.7*sc, hy, x+half*.7*sc, s.c+20))
                        cost = over*4+math.hypot(bx-hx, by-hy)*.6+(30-size)*9+k*22+abs(by-hy)*.05+max(0, min(far*.14, z.w-w-16)-((z.r-bx if side > 0 else bx-z.l)-w/2))*1.6
                        if best is None or cost < best[0]: best = (cost, sc, x, face, (bx, by, size, r, over), (hx, hy, hr))
        if best is None: raise ValueError('an opening is too narrow for words')
        _, sc, x, face, (bx, by, size, r, over), (hx, hy, hr) = best; d = math.hypot(hx-bx, hy-by); t = max(0, 1-(hr*1.02)/d); tx, ty = (hx-bx)*t, (hy-by)*t
        hh = (r[3]-r[1])/2
        if abs(ty) < hh+6: ty = (hh+20)*(1 if hy >= by-hh*.3 else -1); tx = max(-(r[2]-r[0])*.62, min((r[2]-r[0])*.62, tx))
        s.placed.append((r, z, over)); z.busy.append(r); s.words.append(bubble(round(bx), round(by), zh, size, (round(tx), round(ty)))); return sc, x, face, over
    def top_of(s, name): return s.q.rng(name+' top').choice(TOPS)
    def person(s, z, f, name, zh=None, kinds=ALL, own=True, yaw=0, pitch=6, eyes='wide', brow=.05, on='', wrap='', **wear):
        p, g = someone(s.q, name, kinds); g = g and own; sc, x, face, _ = s.fit(z, f, zh, 226, 70, (0,150,70)); z.busy.append(face); wear = {'top':s.top_of(name), **wear}; wear.setdefault('low', wear['top']); r = Body(p['kind']).R
        s.people.append(G(*stand(x, s.c-150*sc, sc, p), cut(pose(p, yaw=yaw, pitch=pitch, eyes=eyes, brow=brow, wear=wear, on_head=(glasses(r, yaw, pitch) if g else '')+on)+wrap))); return x, s.c-150*sc, sc, p
    def cat(s, z, f, zh=None, pose_='sit', look=(0,0), coat=None, lid=0, on='', behind=False, lift=0):
        c, st = COATS[coat or s.q.one(f'Room cat {len(s.over)+len(s.people)}', tuple(COATS))]; high, half, head = {'sit':(206,72,(0,142,58)), 'loaf':(142,114,(-62,78,58))}[pose_]; sc, x, face, _ = s.fit(z, f, zh, high+lift, half, (head[0], head[1]+lift, head[2])); z.busy.append(face)
        (s.people if behind else s.over).append(G(x, s.c+5-lift*sc, sc, 0, cut(cat(c, pose_, look, st, lid)+on))); return x, s.c+5, sc
    def watch(s):
        """Somebody in every place between the first and the last: a guest or a cat, looking at what goes by."""
        for i, z in enumerate(s.mid):
            if i%3 == 2: s.cat(z, .5, look=(.7,.6), behind=True)
            else: s.person(z, .38 if i%2 else .62, f'Looker {i+1}', yaw=(18,-18)[i%2], pitch=15)
    # ---- cards and goods close to the glass
    def goods(s, w, h, *fns):
        """Things on the sill, in both corners of an opening, where the counter is low enough not to be hidden."""
        n = 0
        for z in s.holes:
            m = s.middle(); card_ = z.l <= m.cx <= z.r; under = card_ and z.w < w*2+150 and z.b-s.c > h+150; card_ = card_ and not under; k = min(4, int((z.w-20)/(w+26)))
            if z.b-s.c < h*(.88 if card_ else 1) or k < 1 or card_ and z.w < w*2+150: continue
            for x in (z.l+w/2+10, z.r-w/2-10) if card_ else [z.l+z.w*(i+.5)/k for i in range(k)]:
                r = (x-w/2, z.b-h, x+w/2, z.b)
                if any(meet(r, o) for y in s.z for o in y.low): continue
                s.front.append(fns[n%len(fns)](x, z.b-6)); n += 1
                for y in s.z:
                    if y.l <= x <= y.r: y.low.append(r)
    def sign(s, z, zh, bg='#fff7d6', fg=RED, font='hei'):
        best = None; top = min(s.c+24, z.b-50)
        for lines in ([zh] if len(zh) == 1 else [zh, ['　'.join(zh)]]):
            for size in (33, 30, 27, 24, 21, 18):
                w, h = wide(lines)*size+size*.9, len(lines)*size*1.2+size*.5
                if w > z.w-20: continue
                for i in range(11):
                    x = z.l+10+w/2+(z.w-20-w)*i/10
                    for y in {max(top+h/2, z.b-12-h/2), top+h/2+6, z.b-12-h/2}:
                        r = (x-w/2, y-h/2, x+w/2, y+h/2); cost = sum(meet(r, o) for o in z.low)*3+(33-size)*25+max(0, top-r[1])*40+max(0, r[3]-z.b+4)*200+abs(x-z.cx)*.25
                        if best is None or cost < best[0]: best = (cost, x, y, lines, size, r)
        if best: _, x, y, lines, size, r = best; z.low.append(r); s.placed.append((r, z, sum(meet(r, o) for o in z.low[:-1]))); s.front.append(cut(card(round(x), round(y), lines, size, bg, fg, s.q.rng(f'tilt{x:.0f}').choice((-2,-1,1,2)), font), r=3))
    def middle(s): return s.mid[len(s.mid)//2] if s.mid else max((s.a, s.e), key=lambda z: z.b-s.c)
    def top(s, fn):
        for h in s.holes: s.front.insert(0, fn(h))
    def along(s, x0, x1, step, fn): n = max(1, round((x1-x0)/step)); return ''.join(fn(x0+(x1-x0)*(i+.5)/n, i) for i in range(n))
    def layers(s): return s.back, ''.join(s.people)+s.lit+''.join(s.over)+''.join(s.words), ''.join(s.front)
def shelf_(s, y, c): return R(0,y,s.W,13,c)+R(0,y+13,s.W,7,'#00000026')

# ================================================================ the 24 rooms
@room('dried_seafood', (('淨係試','少少尾'),('條魚','短咗？'),['帶魚','論尺計'],'Cat: “I only tasted a bit of the tail.” Shopkeeper: “Has this fish got shorter?” Card: “Ribbonfish, sold by the foot.”'),
    (('我幫你','睇住條尾'),('得返','半條？'),['鹹魚 特長'],'Cat: “I am looking after the tail for you.” Shopkeeper: “Only half of it left?” Card: “Salted fish, extra long.”'))
def _(q, s):
    r = q.rng('Room goods'); u = s.used; fills = ['#d8a04a','#efe3c0','#8d5b34','#e8c27a','#c46a3a','#f0d9a6']; N = '花膠 瑤柱 鮑魚 冬菇 蠔豉 海參 蝦米 魚肚 髮菜 紅棗 杞子 螺片'.split(); r.shuffle(N); y0 = s.c%154
    s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(82,lambda x,y,i,j: (shelf_(s,y,u['Shelf wood']) if not i else '')+jar(x+8,y,64,96,fills[(i*5+j*3)%6],[RED,'#b98a2a'][(i+j)%4 == 0])+(card(x+42,y-32,[N[(i//3+j*4)%12]],25) if i%3 == 1 else ''),y0,154)
    s.counter('#9c5f33','#c07a45'); y = s.c-14; x0, x1 = s.a.cx+24, s.e.r-26
    s.over.append(cut(P(f'M{x0-70} {y-3} Q{x0+10} {y-32} {x0+160} {y-36} L{x1-70} {y-36} Q{x1} {y-32} {x1+16} {y-4} Q{x1-20} {y+22} {x1-90} {y+22} L{x0+160} {y+18} Q{x0} {y+12} {x0-70} {y-3}Z','#c3c8cc')+P(f'M{x0-20} {y-2} L{x1-80} {y-6}','none','#98a1a8',4)+P(f'M{x0+60} {y-32} L{x1-90} {y-37}','none','#7f8a92',6)+s.along(x0+90,x1-110,34,lambda x,i: P(f'M{x:.0f} {y+4} q9 5 0 12','none','#a9b1b7',3))+P(f'M{x1-76} {y-32} Q{x1-94} {y-6} {x1-72} {y+20}','none','#98a1a8',4)+P(f'M{x1-44} {y-16} l12 10 m0 -10 l-12 10','none',INK,4)+P(f'M{x1-20} {y+4} L{x1+12} {y-2}','none','#98a1a8',4)))
    s.cat(s.a,.3,s.said[0],look=(.8,.6)); s.watch(); s.person(s.e,.42,'Shopkeeper',s.said[1],yaw=-14,pitch=12,brow=.09,top=u.get('Top',TOPS[1]),apron='#6d4527')
    s.top(lambda h: ''); sk = {'蝦乾':('#e88a5a','#f5a878'),'冬菇':('#6b4a34','#8d674a'),'瑤柱':('#d9a950','#efca7c'),'紅棗':('#8d2b22','#b34638')}; s.goods(150,120,*[(lambda n: lambda x,y: cut(P(f'M{x-74} {y+20} L{x-68} {y-86} Q{x} {y-108} {x+68} {y-86} L{x+74} {y+20}Z','#e9e2cf')+E(x,y-86,68,18,sk[n][0])+''.join(E(x-48+k*16,y-92+(k%3)*6,10,6,sk[n][1]) for k in range(7)))+card(x,y-38,[n],24,'#fff7d6',RED))(n) for n in sk]); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('herbs', (('要','半兩'),('邊一半？',),['百年人參','千年條數'],'Customer: “Half an ounce, please.” Shopkeeper: “Which half?” Card: “Hundred-year ginseng. Thousand-year bill.”'),
    (('有冇','細條啲？'),('呢條','係細條'),['人參','未挖完'],'Customer: “Do you have a smaller one?” Shopkeeper: “This is the small one.” Card: “Ginseng. Still digging.”'))
def _(q, s):
    r = q.rng('Room drawers'); u = s.used; dark, w1, w2, w3 = u['Drawer wood']; N = '當歸 黃芪 川貝 白芷 陳皮 杜仲 茯苓 紅花 甘草 麥冬 熟地 防風 桂枝 蓮子 百合 天麻 菊花 淮山 黨參 玉竹 沙參 枸杞 薏米 芡實'.split(); r.shuffle(N)
    s.back = R(0,0,s.W,s.H,dark)+s.rows(110,lambda x,y,i,j: R(x+3,y+3,104,86,[w1,w2][(j+i)%2],5)+R(x+9,y+9,92,74,w3,4)+T(N[(j*7+i*5)%24],x+55,y+48,29,'#3a1d0c','brush')+C(x+55,y+68,7,GOLD),0,92)
    s.counter('#7c3f1c','#a65b2c'); y = s.c-12; x0, x1 = s.a.l+34, s.e.cx+10; sk = '#e6c58c'; dk = '#bd9458'
    s.over.append(cut(''.join(P(f'M{x1-40} {y} Q{x1+50} {y+k*8} {x1+110} {y+k*24}','none',sk,18) for k in (-1,1))+P(f'M{x0} {y-6} Q{x0+30} {y-26} {x0+66} {y-22} L{x1-120} {y-26} Q{x1-30} {y-26} {x1+6} {y} Q{x1-30} {y+22} {x1-120} {y+20} L{x0+66} {y+16} Q{x0+30} {y+18} {x0} {y+6}Z',sk)+C(x0,y,14,dk)+C(x0-8,y-12,8,dk)+s.along(x0+40,x1-40,46,lambda x,i: P(f'M{x:.0f} {y-20+(i%2)*4} q7 {14+(i%3)*4} 0 {28-(i%2)*6}','none',dk,4)))+''.join(R(x-9,y-32,18,60,RED,3) for x in (x0+150,(x0+x1)/2,x1-140)))
    s.person(s.a,.55,'Customer',s.said[0],yaw=14,pitch=12); s.watch(); s.person(s.e,.45,'Shopkeeper',s.said[1],yaw=-14,pitch=8,brow=.02,top=u['Top'],apron=u['Apron'] or '#e4dccb')
    c1, c2 = u['Trim']; s.top(lambda h: R(h.l-30,h.t-12,h.w+60,30,c1)+s.along(h.l-10,h.r+10,60,lambda x,i: G(x,h.t+18,.5,0,P('M-46 0 L46 0 L0 34Z',c2)))); s.goods(120,190,lambda x,y: G(x,y,.62,0,cut(R(-78,-244,156,246,u['Jar liquid'],20),R(-84,-266,168,30,'#b3282c',8),G(0,-114,1.16,0,ginseng(q.rng(f'Room jar {x:.0f}'))),R(-62,-216,12,180,'#ffffff90',6)))); s.sign(s.middle(),s.said[2],'#fff3cf',RED,'brush')

@room('roast', (('數錯','唔關我事'),('九十八…','又漏咗'),['臘腸','論米計'],'Cat: “A wrong count has nothing to do with me.” Cook: “Ninety-eight… missed one again.” Card: “Sausage, sold by the metre.”'),
    (('我淨係','幫手量度'),('點解','有牙印？'),['臘腸','一條咁大把'],'Cat: “I was only measuring it.” Cook: “Why are there teeth marks?” Card: “One sausage. All of it.”'))
def _(q, s):
    t1, t2, t3 = u = s.used['Tiles']; r = q.rng('Room rail'); m1 = s.used['Menu colours'][0]; menu = ['燒鵝飯','叉燒飯','油雞飯','切雞飯','雙拼飯','燒肉飯']
    s.back = R(0,0,s.W,s.H,t1)+s.rows(62,lambda x,y,i,j: R(x+2,y+2,58,38,[t2,t3][(i+j)%2],3),0,42)+''.join(R(x,s.c-306,146,56,m1,5)+T(f'{menu[i%6]} ${42+i%6*2}',x+73,s.c-269,24,'#fff') for i,x in enumerate(range(20,int(s.W),164)))
    s.counter('#b9c2c8','#e9eef0')
    for h in s.holes:       # a rail with goose and pork in every opening, high up, out of the way of faces
        if s.c-h.t < 330: s.front.append(R(h.l-30,h.t+6,h.w+60,13,'#aeb7bd')); continue
        hang = ['goose','pork','chicken']; r.shuffle(hang); k = min(.62,(s.c-h.t)/520); s.front.append(R(h.l-30,h.t+6,h.w+60,13,'#aeb7bd'))
        for i, x in enumerate((h.l+34,h.r-34) if h.w < 420 else (h.l+34,h.l+104,h.r-104,h.r-34)):
            t = hang[i%3]; d = {'goose':goose,'chicken':lambda: goose('#e9b64a','#fbe08e'),'pork':lambda: siu_yuk(r)}[t](); s.front.append(G(x,h.t+12+190*k,k,round(r.uniform(-2,2),1),cut(hook(-190,-140 if t != 'pork' else -124)+d)))
            for z in s.z:
                if z.l <= x <= z.r: z.busy.append((x-34*k,h.t,x+34*k,h.t+262*k))
    x0, x1 = s.a.cx+20, s.e.r-20; y = s.c-6; s.over.append(cut(s.along(x0,x1,74,lambda x,i: P(f'M{x-32:.0f} {y+(i%2)*7} q32 {20-(i%2)*9} 64 {7-(i%2)*14}','none','#a3271c',25)+P(f'M{x-24:.0f} {y-5+(i%2)*7} q24 {14-(i%2)*7} 46 {5-(i%2)*10}','none','#d2604a',5)+C(x+37,y+4,4,'#f0e2c4'))))
    s.cat(s.a,.34,s.said[0],look=(.8,.5)); s.watch(); s.person(s.e,.5,'Cook',s.said[1],kinds=('man','woman','older_man'),yaw=-12,pitch=12,brow=.08,on=drop(44,-54),top=s.used['Top'],apron=s.used['Apron'])
    lunch = lambda x,y: cut(R(x-52,y-44,104,40,'#fffdf6',8)+R(x-52,y-44,104,13,'#e9e2cf',6)+card(x,y-17,['外賣'],20,'#fffdf6',RED)); s.goods(130,110,lambda x,y: G(x,y-66,.5,0,cut(rubber_duck())),lambda x,y: lunch(x,y)+lunch(x+4,y-46)); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

def loaves(r, x, y): return r.choice((lambda: E(x,y-28,42,28,'#c8742a')+P(f'M{x-28} {y-34} L{x-16} {y-14} M{x-6} {y-42} L{x+6} {y-16} M{x+16} {y-40} L{x+28} {y-20}','none','#f0b765',6),
    lambda: C(x,y-32,32,'#f3cf86')+P(f'M{x} {y-32} m-20 0 a20 20 0 1 1 20 20 a12 12 0 1 1 -8 -20','none','#b5622a',7), lambda: R(x-40,y-46,80,46,'#d58a3a',14)+P(f'M{x-26} {y-34} L{x+26} {y-34}','none','#efb466',7), lambda: E(x,y-24,44,24,'#e0a04a')+E(x,y-34,26,9,'#fff6dc')))()
@room('bakery', (None,('呢條包','幾時出爐？'),['長貓包','唔切'],'Card: “The head is that way.” Baker: “When did this loaf come out of the oven?” Card: “Long cat loaf. We do not slice it.” Card: “The tail is that way.”'))
def _(q, s):
    """The long cat loaf: the tail in the first window, the head in the last one."""
    r = q.rng('Breads on the shelves'); u = s.used; s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(100,lambda x,y,i,j: (shelf_(s,y,u['Shelf wood']) if not i else '')+loaves(r,x+4,y),(s.c-34)%154,154)
    s.counter('#a8652f','#f0bb7a'); y = s.c+30
    while y < s.H: s.lit += ''.join(R(x,y,236,112,'#5a3218',8)+R(x+6,y+6,224,100,'#ffe9bd',6)+''.join((bun if (i+int(y))%2 else tart)(x+44+j*50,y+(84 if (i+int(y))%2 else 80),.6) for j in range(4))+P(f'M{x+20} {y+92} L{x+80} {y+14}','none','#ffffff70',7) for i, x in enumerate(range(8,int(s.W),252))); y += 126
    crust, slash = LOAVES[u['Loaf']]; bell = mix(crust,'#ffffff',.55); c = s.c; k = min(1, (min(s.a.b,c)-max(s.a.t,s.e.t)-34)/196); x0, x1 = s.a.cx+14, s.e.cx; Q = lambda d: round(c-d*k)
    body_ = P(f'M{x0} {c+4} Q{x0-46} {Q(104)} {x0+58} {Q(114)} L{x1+16} {Q(114)} Q{x1+92} {Q(108)} {x1+76} {c+4}Z',crust)+s.along(x0+50,x1-60,78,lambda x,i: P(f'M{x-22:.0f} {Q(106)} Q{x+6:.0f} {Q(90)} {x+22:.0f} {Q(58)}','none',slash,10))
    tail = P(f'M{x0+22} {Q(20)} Q{x0-76} {Q(30)} {x0-60} {Q(124)} Q{x0-50} {Q(184)} {x0-4} {Q(196)}','none',crust,30*k)+P(f'M{x0-50} {Q(164)} Q{x0-38} {Q(190)} {x0-4} {Q(196)}','none',slash,30*k)
    s.over.append(cut(tail+body_+E(x1-52,c-4,30,15,bell)+E(x1+22,c-4,30,15,bell))+cut(G(x1-6,Q(104),1.16*k,0,cat(crust,'head',(-.7,.1),slash,.3,bell)))); s.e.busy.append((x1-70,Q(170),x1+60,c)); s.a.busy.append((x0-80,Q(210),x0+20,c))
    z = s.middle() if s.mid else max((s.a,s.e), key=lambda z: z.w*(c-z.t)); o = s.c; s.c = Q(100)
    if s.mid or z.w > 330:
        n = len(s.people); s.person(z,.3 if z is not s.e else .16,'Baker',s.said[1],yaw=18,pitch=10,brow=.08,top=u['Top'],apron=u['Apron'])
    s.c = o; a = u['Awning']; s.top(lambda h: R(h.l-30,h.t-14,h.w+60,24,'#fff')+s.along(h.l-10,h.r+10,92,lambda x,i: P(f'M{x-46:.0f} {h.t+8} Q{x:.0f} {h.t+40} {x+46:.0f} {h.t+8}Z',[a,'#fff'][i%2])))
    s.sign(s.a,['頭喺嗰邊 →']); s.sign(s.e,['← 尾喺嗰邊'])
    if s.mid or z.w > 330: s.sign(z,s.said[2],RED,'#fff3c9')
    s.goods(120,60,lambda x,y: cut(bun(x-29,y-16,.72)+bun(x+29,y-16,.72)))

@room('laundry', (('洗洗下','長咗'),('我隻手','冇咁長'),['縮水免費','加長另計'],'Cat: “It grew in the wash.” Customer: “My arm is not that long.” Card: “Shrinking is free. Stretching costs extra.”'),
    (('第二隻袖','喺邊？'),('喺隔籬','條街'),['加長恤衫','論米計'],'Cat: “Where is the other sleeve?” Customer: “In the next street.” Card: “Extra long shirts, by the metre.”'))
def _(q, s):
    u = s.used; w = 124; glow = ['#8b7cc0','#7fc6e8','#e8c45a','#7fc09a']; s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(w+14,lambda x,y,i,j: washer(x+6,y,w,glow=glow[(i*3+j)%4]),(s.c-150)%150-150,150)
    s.counter('#dfe6ea','#ffffff','#cfd8de'); y = s.c-34; col, dk = u['Shirt'], mix(u['Shirt'],'#1a2a3a',.22); x0, x1 = s.a.l+s.a.w*.62, s.e.l+s.e.w*.42
    # the shirt lies on the counter: its body in the first window, one sleeve as long as the shop
    s.over.append(cut(P(f'M{x0-66} {y-44} L{x0+30} {y-44} L{x0+60} {y-24} L{x1} {y-20} L{x1} {y+20} L{x0+62} {y+22} L{x0+40} {y+12} L{x0+44} {y+84} L{x0-74} {y+84} L{x0-70} {y+12} L{x0-96} {y+30} L{x0-112} {y-4}Z',col)+P(f'M{x0-40} {y-44} L{x0-18} {y-22} L{x0+4} {y-44}Z',dk)+P(f'M{x0-18} {y-18} L{x0-18} {y+80}','none',dk,4)+R(x1-20,y-23,24,46,dk,4)+s.along(x0+110,x1-60,150,lambda x,i: P(f'M{x:.0f} {y-16} q12 16 2 32','none',dk,4))))
    o = s.c; s.c = y-30; s.cat(s.a,.3,s.said[0],look=(.8,.6),behind=True); s.watch(); s.person(s.e,.6,'Customer',s.said[1],yaw=-10,pitch=12,brow=.09,top='#e4e0d4'); s.c = o; s.sign(s.middle(),s.said[2],'#fff','#2a6fb5')
    r = q.rng('Room shirts'); cols = [('#fff','#d5deea'),('#f6a5b5','#e07f95'),('#9fd0f0','#6fa9d0'),('#ffe08a','#e0b84a')]; s.goods(150,120,lambda x,y: cut(P(f'M{x-70} {y+4} Q{x-76} {y-74} {x-22} {y-80} L{x+22} {y-80} Q{x+76} {y-74} {x+70} {y+4}Z',r.choice(('#e2574a','#8a6ab0','#c9822a')))+R(x-20,y-94,40,18,'#fff6e0',5)+R(x-26,y-50,52,30,'#fff',4)))

@room('clocks', (('啱唔啱','戴呀？'),('仲爭','三個窿'),['大碼手錶','細碼賣晒'],'Watchmaker: “Does it fit?” Customer: “Three more holes to go.” Card: “Large watches. Small ones sold out.”'),
    (('而家','幾點？'),('要行','過去睇'),['防水','唔防街坊'],'Watchmaker: “What time is it?” Customer: “You have to walk over and look.” Card: “Waterproof. Not neighbour-proof.”'))
def _(q, s):
    r = q.rng('Room times'); u = s.used; rims = ['#8a5327','#b3282c','#2a4f7a','#3f6f5f','#c9a03a']; s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(50,lambda x,y,i,j: R(x,0,25,s.H,'#ffffff30'))+s.rows(128,lambda x,y,i,j: clock(x+60+(j%2)*50,y+(i%2)*12,46,r.randint(1,12),r.randrange(0,60,5),rim=rims[(i+j)%5]),(s.c-70)%124-124,124)
    s.counter('#7a4a2c'); y = s.c+2; me, dk = u['Metal']; x0, x1 = s.a.l+16, s.e.r-26; d = s.middle() if s.mid else s.a; dx = d.cx if s.mid else d.l+d.w*.74; R0 = min(82,(s.c-d.t)*.2,d.w*.24); st = '#6b3a24'
    s.over.append(cut(P(f'M{x0} {y-20} L{x1-60} {y-20} Q{x1} {y-20} {x1} {y} Q{x1} {y+20} {x1-60} {y+20} L{x0} {y+20}Z',st)+P(f'M{x0+8} {y-12} L{x1-60} {y-12} M{x0+8} {y+12} L{x1-60} {y+12}','none','#c99a6a',3)+s.along(max(dx+R0+40,s.e.l-200),x1-30,48,lambda x,i: E(x,y,8,6,'#2a1610'))+R(x0-12,y-32,30,64,me,6)+R(x0-3,y-20,14,40,st,3)))
    s.over.append(cut(R(dx+R0*1.05,y-R0*.7-8,16,18,dk,4)+clock(round(dx),round(y-R0*.7),round(R0),10,8,rim=dk),r=6)); d.busy.append((dx-R0*1.2,y-R0*2,dx+R0*1.2,y+20))
    s.person(s.a,.3,'Repairer',s.said[0],yaw=12,pitch=10,top=u['Top'],apron='#4a4f5a')
    for z in s.mid:
        if z is not d: s.person(z,.5,f'Looker {z.l:.0f}',pitch=14)
    s.person(s.e,.45,'Customer',s.said[1],yaw=-12,pitch=12,brow=.08); s.sign(s.middle(),s.said[2],RED,'#fff3c9'); s.goods(70,96,lambda x,y: cut(R(x-5,y-34,10,34,'#8f9aa1')+clock(round(x),round(y-60),27,r.randint(1,12),20,rim=me),r=3))

@room('optician', (('唔好','擰轉頭'),('邊個','講嘢？'),['一副眼鏡','兩個人用'],'First: “Don’t turn your head.” Second: “Who said that?” Card: “One pair of glasses for two.”'),
    (('清唔清？',),('見到你','隻耳仔'),['家庭裝眼鏡'],'First: “Is it clear?” Second: “I can see your ear.” Card: “Family-size glasses.”'))
def _(q, s):
    r = q.rng('Room frames'); u = s.used; F = ['#1d2a5a','#b3282c','#1f7f58','#c9822a','#33333c','#7a4fa0']; s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(150,lambda x,y,i,j: (R(0,y,s.W,10,'#ffffffa0') if not i else '')+specs(x+60,y-22,24,32,r.choice(F),7),(s.c-60)%106,106)
    s.counter('#6a5a4a'); fr = u['Frame']; at_ = []
    for z, f, zh, yaw, n in ((s.a,.5,s.said[0],0,'First customer'),(s.e,.5,s.said[1],0,'Second customer')): x, y, k, p = s.person(z,f,n,zh,yaw=yaw,pitch=0,brow=.04,own=False); at_.append((x,y+4*k,k))
    (xa,ya,ka),(xe,ye,ke) = at_; rr = 60; s.over.append(cut(P(f'M{xa+rr*ka:.0f} {ya:.0f} Q{(xa+xe)/2:.0f} {min(ya,ye)-26:.0f} {xe-rr*ke:.0f} {ye:.0f}','none',fr,15)+C(xa,ya,rr*ka,'#ffffff38',f'stroke="{fr}" stroke-width="15"')+C(xe,ye,rr*ke,'#ffffff38',f'stroke="{fr}" stroke-width="15"')+P(f'M{xa-rr*ka:.0f} {ya:.0f} l-34 6 M{xe+rr*ke:.0f} {ye:.0f} l34 6','none',fr,13),r=3))
    for i, z in enumerate(s.mid):       # a cat sleeps on the bridge
        if i%2 == 0: c, st = COATS[('orange','grey','white','brown')[(q.seed+i)%4]]; k = min(.9,(min(ya,ye)-z.t-10)/130); s.over.append(G(z.cx,min(ya,ye)-8,k,0,cut(cat(c,'loaf',(0,.4),st,1)))) if k > .45 else None
    s.goods(140,60,lambda x,y: cut(specs(x,y-30,25,33,r.choice(F),8),r=3)); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('salon', (('修少少','就得'),('邊度','先係尾？'),['剪髮','論米計'],'Customer: “Just a little off the end.” Barber: “Where is the end?” Card: “Haircuts, by the metre.”'),
    (('剪到','邊度喇？'),('仲喺','隔籬舖'),['長髮','加收路費'],'Customer: “How far have you got?” Barber: “Still in the shop next door.” Card: “Long hair: travel charge.”'))
def _(q, s):
    u = s.used; wall, tile = u['Wall']; s.back = R(0,0,s.W,s.H,wall)+s.rows(84,lambda x,y,i,j: R(x,s.c-90,84,s.H,['#fff',tile][i%2]))+s.rows(330,lambda x,y,i,j: R(x+30,s.c-330,250,212,u['Mirror frame'],16)+R(x+44,s.c-316,222,184,'#dff3f6',9)+P(f'M{x+70} {s.c-132} L{x+170} {s.c-316} L{x+206} {s.c-316} L{x+106} {s.c-132}Z','#ffffff80'))
    s.counter(mix(tile,'#ffffff',.35),'#ffffff'); p, _g = someone(q,'Customer',('woman',)); hc = HAIR[p['tint']]; hc = hc if isinstance(hc,str) else hc[0]; hi = mix(hc,'#ffffff',.2); y = s.c+2; x0, x1 = s.a.cx+10, s.e.l+s.e.w*.34
    x, hy, k, p = s.person(s.a,.38,'Customer',s.said[0],kinds=('woman',),pitch=4,eyes='happy',top='#ffffff',low='#ffffff'); w = 46
    hair = cut(P(f'M{x+10*k:.0f} {hy-40*k:.0f} Q{x+104*k:.0f} {hy-36*k:.0f} {x+92*k:.0f} {y-40} Q{x+96*k:.0f} {y-22} {x+150*k:.0f} {y-24} L{x1} {y-22} Q{x1+34} {y-14} {x1+52} {y+10} Q{x1+20} {y+4} {x1} {y+22} L{x+110*k:.0f} {y+22} Q{x+40*k:.0f} {y+20} {x+50*k:.0f} {y-60} Q{x+40*k:.0f} {hy+40*k:.0f} {x+10*k:.0f} {hy-40*k:.0f}Z',hc)+P(f'M{x+140*k:.0f} {y-8} L{x1-10} {y-7} M{x+130*k:.0f} {y+8} L{x1-20} {y+8}','none',hi,4)+s.along(x+190*k,x1-50,190,lambda a,i: P(f'M{a-15:.0f} {y-30} l30 14 l0 -18 l-30 18 l0 -14Z',['#e2483d','#2f6fb0','#f7c948'][i%3])+C(a,y-24,6,'#fff')))
    s.people.insert(0, hair); s.over.append(f'<clipPath id="hair"><rect x="0" y="{s.c-44}" width="{s.W:.0f}" height="200"/></clipPath><g clip-path="url(#hair)">{hair}</g>')
    s.watch(); s.person(s.e,.66,'Barber',s.said[1],yaw=-14,pitch=12,brow=.08,top=u['Coat'],extra=R(14,-172,30,32,'#dfe7ea',4))
    pole = lambda x,y,n=[0]: (n.__setitem__(0,n[0]+1) or '')+cut(R(x-17,y-150,34,140,'#fff',14)+f'<clipPath id="rp{n[0]}"><rect x="{x-14}" y="{y-134}" width="28" height="108"/></clipPath><g clip-path="url(#rp{n[0]})">'+''.join(P(f'M{x-34} {y-110+i*27} L{x+34} {y-144+i*27}','none',[RED,'#2a62b5'][i%2],9) for i in range(6))+'</g>'+R(x-20,y-156,40,24,'#c3ccd2',8)+R(x-20,y-28,40,24,'#c3ccd2',8)); s.goods(44,156,pole); s.sign(s.middle(),s.said[2],'#fff7d6',RED)

@room('restaurant', (('條尾','阻住晒'),('我淨係','路過'),['海鰻','論米計'],'Crab: “Your tail is in the way.” Eel: “I’m only passing through.” Card: “Eel, by the metre.”'),
    (('個頭','喺邊㗎？'),('喺呢度','唔好篤尾'),['生猛長鰻'],'Crab: “Where is the head?” Eel: “Here. Stop poking my tail.” Card: “Live eel, extra long.”'),
    (('排隊','排到尾'),('頭位','係我㗎'),['等位','{n}個水缸'],'Crab: “I queued all the way to the tail.” Eel: “I’m the head of the queue.” Card: “The wait for a table is {n} tank{s} long.”'))
def _(q, s):
    r = q.rng('Room tank'); u = s.used; w1, w2 = u['Dining room']; lamp = u['Lamps']
    s.back = R(0,0,s.W,s.H,w1)+s.rows(44,lambda x,y,i,j: R(x,0,20,s.H,'#ffffff28'))+R(0,s.c-120,s.W,s.H,mix(w1,w2,.3))+s.rows(300,lambda x,y,i,j: P(f'M{x+90} 0 L{x+90} {s.c-330}','none','#8a6a4a',4)+E(x+90,s.c-306,34,26,lamp))
    s.lit = f'<rect x="-20" y="-20" width="{s.W+40:.0f}" height="{s.H+40:.0f}" fill="#3fa79a" fill-opacity=".17"/>'; g1, g2 = ('#5c6b4a','#a9b27a') if q.seed%2 else ('#4a5560','#aab6b8'); y = s.c-54; x0, x1 = s.a.l+s.a.w*.3, s.e.l+s.e.w*.62; n = max(2,round((x1-x0)/260)); w = (x1-x0)/n
    wave = lambda x: y+18+math.sin((x-x0)/(x1-x0)*n*2*math.pi)*13; ey = wave(x1); d = 'M'+' L'.join(f'{x0+(x1-x0)*i/90:.0f} {wave(x0+(x1-x0)*i/90):.1f}' for i in range(91))
    s.over.append(cut(P(f'M{x0+6:.0f} {y+22} q-40 -8 -58 -34 q-2 34 -16 46 q34 14 74 6Z',g1)+P(d,'none',mix(g1,'#1c241c',.25),62)+P(d,'none',g1,50)+f'<g transform="translate(0 13)">{P(d,"none",g2,15)}</g>'+P(f'M{x1-34:.0f} {ey-28:.0f} Q{x1+64:.0f} {ey-38:.0f} {x1+72:.0f} {ey+4:.0f} Q{x1+56:.0f} {ey+30:.0f} {x1-34:.0f} {ey+26:.0f}Z',g1)+P(f'M{x1+30:.0f} {ey+14:.0f} Q{x1+50:.0f} {ey+16:.0f} {x1+66:.0f} {ey+8:.0f}','none',INK,4)+eyes(x1+30,ey-14,0,11,(-.4,.2))+P(f'M{x1-20:.0f} {ey+4:.0f} q-22 10 -30 30 q26 -2 38 -20Z',g2)))
    for z in s.z: z.busy.append((z.l,z.t,z.r,z.t+34))
    s.e.busy.append((x1-40,ey-40,x1+76,ey+34)); o = s.c; s.c = ey+88; s.fit(s.e,.62,s.said[1],150,66,(0,88,40)); s.c = o
    kr = min(.8,s.a.w/330); cx = s.a.cx; cy = s.c+34; s.over.append(G(cx,cy,kr,0,cut(king_crab(r)))); s.a.busy.append((cx-120*kr,cy-70*kr,cx+120*kr,cy+60)); s.a.busy.append((s.a.l,y-24,s.a.r,y+46)); o = s.c; s.c = cy+40; s.fit(s.a,.5,s.said[0],140,60,(0,100,46)); s.c = o
    for i in range(int(s.W//230)+1):
        p, g = someone(q,f'Diner {i+1}',('older_man','woman','man','older_woman','child')); x = 90+i*230
        if any(meet((x-58,s.c-310,x+58,s.c-190),o) for z in s.z for o in z.busy): continue
        s.back += G(*stand(x,s.c-128,.84,p),pose(p, yaw=(-16,14)[i%2], pitch=6, eyes='wide', brow=.04, wear=dict(top=TOPS[(i*3+q.seed)%10]), on_head=glasses(Body(p['kind']).R,(-16,14)[i%2],6) if g else ''))
    if s.open: s.back += s.rows(460,lambda x,y,i,j: P(f'M{x+15} {s.c-26:.0f} L{x+395} {s.c-26:.0f} L{x+376} {s.H:.0f} L{x+34} {s.H:.0f}Z','#e9e2d2')+''.join(R(x+70+n*62,s.c-6,12,s.H,'#0000000d') for n in range(5)))      # round a corner one sees the tables down to the floor
    s.back += s.rows(460,lambda x,y,i,j: E(x+205,s.c-26,190,26,'#fffdf6'))
    kinds = ['spotted grouper','banded grouper','red grouper','pomfret']
    for i, z in enumerate(s.mid): s.over.append(G(z.l+z.w*(.36+.3*(i%2)),z.t+(s.c-z.t)*.34,.62,r.randint(-6,6),cut(grouper(kinds[(i+q.seed)%4],r),r=3),flip=i%2 == 0))
    s.over.append(''.join(C(x+r.randint(-12,12),yy,r.randint(4,11),'#ffffff66','stroke="#ffffffcc" stroke-width="3"') for z in s.holes for x in (z.l+22,z.r-22) for yy in range(int(z.t)+50,int(s.c)-40,40)))
    s.front.append(R(-20,s.c+44,s.W+40,s.H,'#8f9aa1')+R(-20,s.c+44,s.W+40,10,'#c3ccd2')); s.top(lambda h: R(h.l-30,h.t-14,h.w+60,34,'#aeb7bd')+R(h.l-30,h.t+18,h.w+60,5,'#7f8a91'))
    s.c += 44; nm = ['花蟹','海蝦','聖子','象拔蚌']; s.goods(150,100,*[(lambda t: lambda x,y: cut(R(x-70,y-66,140,64,'#f4f8f8',8)+R(x-70,y-66,140,13,'#dfe8ea',6)+''.join(C(x-54+i*18,y-70+(i%2)*5,11,'#dff3f8') for i in range(7)))+card(x,y-28,[t],24,'#fff7d6',RED))(t) for t in nm]); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('cafe', (('使唔使','再斟？'),('未飲到','第一啖'),['凍檸茶 $24','飲管 $88'],'Cat: “Shall I refill it?” Customer: “I haven’t had my first sip.” Card: “Iced lemon tea $24. Straw $88.”'),
    (('佢飲緊','我杯嘢'),('飲到喇！',),['外賣飲管','送到嘴邊'],'Cat: “Somebody is drinking my tea.” Customer: “Here it comes!” Card: “We deliver to your mouth.”'),
    (('慢慢啜','唔使急'),('行咗','一半未？'),['長飲管','唔設堂食'],'Cat: “Take your time.” Customer: “Is it halfway yet?” Card: “Long straw. Not for use indoors.”'))
def _(q, s):
    r = q.rng('Room menu'); u = s.used; pc = u['Menu paper']; M = [('公仔麵',32),('乾炒牛河',56),('西多士',28),('鴛鴦',22),('焗豬扒飯',62),('沙嗲牛麵',42),('紅豆冰',30),('蛋治',20),('菠蘿油',18),('常餐',48)]; r.shuffle(M); t = u['Wall tiles']
    s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(44,lambda x,y,i,j: R(x+1,s.c-96+j*44,42,42,[t,mix(t,'#ffffff',.55),'#fff'][(i*2+j)%3],2) if j < 3 else '',0,44)+s.rows(112,lambda x,y,i,j: (lambda n: R(x+16,s.c-330+(i%2)*10,78,216,pc[i%2],3)+''.join(T(ch,x+55,s.c-292+(i%2)*10+k*38,30,RED) for k,ch in enumerate(n[0]))+T(f'${n[1]}',x+55,s.c-124+(i%2)*10,23,INK))(M[i%10]))
    s.back += s.rows(420,lambda x,y,i,j: R(x+250,s.c-150,150,s.H,u['Booth'],24)); s.counter('#e9eef0','#aeb7bd','#d5dde1'); gx = s.a.l+s.a.w*.7; k = min(1.1,(s.c-s.a.t)/250); y = s.c-20
    x, hy, sc, p = s.person(s.e,.6,'Customer',s.said[1],yaw=-16,pitch=8,brow=.07,top=u['Top']); mx, my = at(0,-.44,Body(p['kind']).R,-16,8); mx, my = x+mx*sc, hy+my*sc; sy = s.c-150*k; e = mx-70
    drink = lambda x_, y_, kk: G(x_,y_,kk,0,cut(P('M-38 -134 L38 -134 L29 0 L-29 0Z','#e7a24ae6')+R(-26,-118,22,22,'#fff6e0b0',4)+R(2,-104,22,22,'#fff6e0b0',4)+C(-6,-62,20,'#f7e06a')+C(-6,-62,13,'#fbf0a8')))
    straw = f'M{gx+6*k:.0f} {s.c-20} L{gx+16*k:.0f} {sy+34:.0f} Q{gx+20*k:.0f} {sy:.0f} {gx+54:.0f} {y-20} Q{gx+80:.0f} {y} {gx+130:.0f} {y} L{e:.0f} {y} Q{mx-20:.0f} {y} {mx-8:.0f} {my+34:.0f} L{mx:.0f} {my:.0f}'
    s.a.busy.append((gx-42*k,s.c-140*k,gx+42*k,s.c)); s.cat(s.a,.2,s.said[0],look=(.7,.3)); s.over += [cut(P(straw,'none','#e2483d',15)+f'<g stroke-dasharray="26 26">{P(straw,"none","#ffffff",9)}</g>',r=3), drink(gx,s.c+8,k)]; s.watch()
    s.goods(110,60,lambda x,y: cut(E(x,y-8,52,12,'#fffdf6')+bun(x,y-26,.95)),lambda x,y: cut(E(x,y-8,56,12,'#fffdf6'))+cut(tart(x-24,y-26,.8)+tart(x+24,y-26,.8))); s.sign(s.middle(),s.said[2],GOLD,INK)

@room('noodle', (('夠唔夠','長呀？'),('條麵喺邊','開始㗎？'),['過路麵','請勿夾走'],'Cook: “Is it long enough?” Customer: “Where does this noodle start?” Card: “Passing noodle. Do not pick up.”'),
    (('仲有','三米'),('食到','聽日先'),['一條麵 $38','（真係一條）'],'Cook: “Three metres to go.” Customer: “This will take until tomorrow.” Card: “One noodle $38. Really just one.”'))
def _(q, s):
    """One noodle. It only lies, droops or hangs: over the rim of the pot, along the counter in loose loops, and up to the customer."""
    u = s.used; r = q.rng('Room'); NC, ND = u['Noodle']; band = u['Tiles below']; line = lambda d, w=12: P(d,'none',ND,w+5)+P(d,'none',NC,w); ty = s.c-60
    s.back = R(0,0,s.W,s.H,'#eef2ee')+s.rows(64,lambda x,y,i,j: R(x+2,y+2,60,60,'#fbfdfb' if y < ty-40 else band,2),ty%64-64,64)+R(0,ty,s.W,14,mix(band,'#5a2a1a',.3))
    M = [('雲吞麵',40),('牛腩麵',50),('魚蛋粉',38),('淨麵',28),('炸醬麵',44),('水餃麵',44),('及第粥',42),('艇仔粥',42),('炸兩',26),('豬紅粥',36),('魚片粥',44),('牛河',48)]; r.shuffle(M)
    s.back += s.rows(104,lambda x,y,i,j: R(x+22,s.c-316+(i%2)*10,76,206,u['Menu paper'],3)+''.join(T(ch,x+60,s.c-274+(i%2)*10+k*42,32,RED) for k,ch in enumerate(M[i%12][0]))+T(f'${M[i%12][1]}',x+60,s.c-126+(i%2)*10,24,INK) if (x+60)//52%4 else '')
    s.counter('#d9c9a8','#f0e4c8','#cbb98f'); c = s.c; k = min(1,s.a.w/420,(c-s.a.t)/330); px = s.a.r-112*k; s.a.busy.append((px-104*k,c-115*k,px+110*k,c)); s.person(s.a,.2,'Cook',s.said[0],yaw=18,pitch=8,top=u['Cook’s top'],apron=u['Apron']); s.watch()
    x, hy, sc, p = s.person(s.e,.66,'Customer',s.said[1],yaw=-18,pitch=8,brow=.06,top=u['Customer’s top']); mx, my = at(0,-.44,Body(p['kind']).R,-18,8); mx, my = x+mx*sc, hy+my*sc
    pot = cut(G(px,c+6,k,0,E(0,-98,104,20,'#7f8a91')+P('M-104 -98 L-94 0 L94 0 L104 -98Z','#aeb7bd')+E(0,-98,91,15,'#f3e6c0')+''.join(P(f'M{-60+i*28} {-96+(i%2)*5} q12 -10 24 0','none',ND,6) for i in range(4))))
    y = c+30; x_ = px+150*k; end = mx-46; d = f'M{px+70*k:.0f} {c-94*k:.0f} Q{px+116*k:.0f} {c-112*k:.0f} {px+118*k:.0f} {c-60*k:.0f} L{px+120*k:.0f} {c+8} Q{px+122*k:.0f} {y} {x_:.0f} {y}'; n = max(1,round((end-x_)/170))
    ws = [r.uniform(.6,1.4) for _ in range(n)]; ws = [v*(end-x_)/sum(ws) for v in ws]
    for w in ws:        # it lies flat for a bit, or lies in one loose loop
        g = r.uniform(.7,1.15); d += f' C{x_+w*.55:.0f} {y} {x_+w*.95:.0f} {y+4} {x_+w*.86:.0f} {y+22*g:.0f} C{x_+w*.78:.0f} {y+40*g:.0f} {x_+w*.34:.0f} {y+36*g:.0f} {x_+w*.36:.0f} {y+52*g:.0f} C{x_+w*.4:.0f} {y+70*g:.0f} {x_+w*.8:.0f} {y+30*g:.0f} {x_+w:.0f} {y}' if w > 120 else f' Q{x_+w/2:.0f} {y+r.choice((-9,12))} {x_+w:.0f} {y}'; x_ += w
    s.over += [pot, cut(line(d),r=3), cut(line(f'M{mx:.0f} {my:.0f} Q{mx-8:.0f} {c-40} {end:.0f} {y}'),r=3)]
    bowl = u['Bowl']; [z.low.append((z.l,c,z.r,c+82)) for z in s.z]; s.goods(170,90,lambda x,y: G(x,y-4,.64,0,cut(E(0,-92,118,22,'#f6e3b0')+''.join(P(f'M{-84+i*28} {-92+(i%3)*4} q13 -13 26 0','none',[NC,ND][i%2],8) for i in range(6))+E(-44,-96,25,14,'#f8eedd')+E(-8,-88,24,13,'#f3e2c8')+P('M36 -98 q17 -9 32 4','none','#4c8a3c',8)+P('M-120 -92 Q-110 -8 -46 0 L46 0 Q110 -8 120 -92 Q0 -56 -120 -92Z',bowl)))); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('bar', (('杯啤酒','去咗邊？'),('唔好','問我'),['長飲 $48'],'Bartender: “Where did that beer go?” Goose: “Don’t ask me.” Card: “Long drinks $48.”'),
    (('條頸係','邊位㗎？'),('借歪','少少'),['長頸鵝','長飲半價'],'Bartender: “Whose neck is this?” Goose: “Excuse me, coming through.” Card: “Long necks: long drinks at half price.”'),
    (('埋單','搵邊個？'),('搵身體','嗰邊'),['頭先飲','身體埋單'],'Bartender: “Who is paying?” Goose: “Ask the other end of me.” Card: “The head drinks, the body pays.”'))
def _(q, s):
    """The goose sits in the first window. Its head is at the bar in the last one."""
    r = q.rng('Room bottles'); u = s.used; wood, glow = u['Light']; s.back = R(0,0,s.W,s.H,wood); y = (s.c-40)%130
    while y < s.c+40:
        s.back += R(0,y-104,s.W,108,mix(wood,glow,.42))+R(0,y,s.W,10,mix(glow,'#ffffff',.3)); x = 14
        while x < s.W: w = r.randint(24,36); h = r.randint(60,92); c = r.choice(['#2f6b46','#7a3a1c','#c9822a','#e6d9b0','#3f6fa0','#a5302c','#d8e6e6']); s.back += R(x,y-h*.7,w,h*.7,c,6)+R(x+w/2-6,y-h,12,h*.4,c,3)+R(x+3,y-h*.45,w-6,h*.22,'#fff3cf',2); x += w+r.randint(8,18)
        y += 130
    beer = lambda x,y,k=1: G(x,y,k,0,cut(R(-20,-58,40,58,'#f0a52e',6)+E(0,-60,24,13,'#fffdf4')+P('M20 -46 q22 2 0 30','none','#f7e3b8',6)))
    c = s.c; hr = min(1,(c-s.e.t)/330,s.e.w/280); hx = s.e.l+s.e.w*.62; top = c-150*hr; bx = s.a.l+s.a.w*.70; bk = min(1,s.a.w/330); ny = c-34; white = '#fbfaf4'
    for z in s.z: z.busy.append((z.l,z.t,z.r,z.t+46))
    s.person(s.a,.24,'Bartender',s.said[0],kinds=('man','woman'),yaw=14,pitch=10,brow=.08,top=u['Bartender’s top'],apron=u['Apron']); s.watch(); s.counter('#6d3a1f',panel='#5d3019')
    neck = P(f'M{bx+44*bk:.0f} {c-60*bk:.0f} Q{bx+96*bk:.0f} {ny} {bx+170*bk:.0f} {ny} L{hx-90*hr:.0f} {ny} Q{hx-6*hr:.0f} {ny} {hx-10*hr:.0f} {top+28*hr:.0f}','none',white,38)
    s.over.append(cut(G(bx,c+6,bk,0,P('M-112 -74 Q-96 -30 -84 -22 Q-60 4 0 4 Q74 4 82 -44 Q84 -92 26 -92 Q-40 -92 -112 -74Z',white)+P('M-70 -62 Q-20 -84 34 -62 Q10 -26 -34 -30 Q-58 -36 -70 -62Z','#e4e0d4'))+neck+G(hx,top,hr,0,C(0,0,36,white)+P('M26 -10 L78 8 L74 20 L24 18Z','#f0902e')+P('M30 9 L74 14','none','#c8661a',4)+eyes(8,-8,0,9,(.5,.6)))+s.along(bx+220*bk,hx-120*hr,250,lambda x,i: P(f'M{x-17:.0f} {ny-17} l34 34 l0 -34 l-34 34Z',['#e2483d','#2f6fb0','#f7c948'][i%3])+C(x,ny,7,INK))))
    s.over.append(beer(hx+84*hr,c+6,hr*1.05)); s.e.busy += [(hx-40*hr,top-40*hr,hx+82*hr,top+40*hr),(hx+50*hr,c-80*hr,hx+116*hr,c)]; o = s.c; s.c = top+96; s.fit(s.e,(hx-s.e.l)/s.e.w,s.said[1],150,40,(0,96,38)); s.c = o
    lit = u['Lights']; s.top(lambda h: R(h.l-30,h.t-14,h.w+60,24,'#1c1418')+s.along(h.l,h.r,56,lambda x,i: C(x,h.t+20+(i%2)*7,17,lit[i%3]+'40')+C(x,h.t+20+(i%2)*7,8,lit[i%3]))); s.goods(116,66,lambda x,y: beer(x-28,y,.92)+beer(x+28,y,.92)); s.sign(s.middle(),s.said[2],'#23302c','#ffd36a')

@room('exchange', (('呢張','唱散佢'),('邊度','印㗎？'),['大鈔','請先預約'],'Customer: “Change this one, please.” Teller: “Where was this printed?” Card: “Large notes by appointment.”'),
    (('細啲','都得'),('要拎','架梯數'),['真係好大張'],'Customer: “Smaller ones are fine.” Teller: “I need a ladder to count it.” Card: “A really big note.”'))
def _(q, s):
    r = q.rng('Room rates'); u = s.used; bd, ink = u['Rate board']; M = [('美元',7.8),('日圓',.05),('英鎊',9.9),('歐羅',8.4),('台幣',.24),('澳元',5.1),('泰銖',.22)]; wall = u['Wall']
    def rate(x): r.shuffle(M); return R(x,s.c-340,330,250,mix(bd,'#000000',.3),8)+R(x+9,s.c-331,312,232,bd,5)+''.join(T(n,x+70,s.c-292+i*46,28,ink)+T(f'{v*r.uniform(.98,1.02):.{4 if v < 1 else 2}f}',x+230,s.c-292+i*46,27,ink) for i,(n,v) in enumerate(M[:5]))
    s.back = R(0,0,s.W,s.H,wall)+s.rows(180,lambda x,y,i,j: R(x,0,3,s.H,'#00000014'))+s.rows(470,lambda x,y,i,j: rate(x+60)); s.counter(u['Counter'],'#aeb9be',mix(u['Counter'],'#ffffff',.08)); y = s.c-20; x0, x1 = s.a.l+24, s.e.r-24; g1, g2 = q.one('Big note',(('#8fc0a0','#2f6b4a'),('#d8a0a8','#8f2f42'),('#9ab4d8','#2f4f8a'),('#e8c078','#8a5a1c')))
    z = ''.join(P(f'M{x:.0f} {y-26} q14 {26} 0 52','none',g2+'70',3) for x in range(int(x0)+190,int(x1)-150,44))
    s.over.append(cut(R(x0,y-38,x1-x0,76,g1,5)+R(x0+8,y-30,x1-x0-16,60,'none',3,f'stroke="{g2}" stroke-width="4"')+z+T('一',x0+42,y+15,42,g2,'wei')+s.along(x0+80,x1-80,330,lambda x,i: E(x,y,62,25,'#fbf6e4')+T(('百萬','好大張','千千萬')[i%3],x,y+10,28,g2,'wei'))+T('蚊',x1-42,y+15,42,g2,'wei')))
    o = s.c; s.c = y-34; s.person(s.a,.45,'Customer',s.said[0],yaw=14,pitch=8,eyes='happy'); s.watch(); s.person(s.e,.5,'Teller',s.said[1],yaw=-10,pitch=14,brow=.08,top=u['Top']); s.c = o+6; s.goods(100,90,lambda x,y: cut(coins(x-26,y-4,r.randint(4,8))+coins(x+24,y-4,r.randint(3,6)))); s.sign(s.middle(),s.said[2],'#ffe02e',RED)

@room('fashion', (('你行','慢啲啦'),('你行','快啲啦'),['頸巾 $99','最後一條'],'First mannequin: “Walk slower.” Second: “Walk faster.” Card: “Scarf $99. Last one.”'),
    (('俾返','少少我'),('我都','凍㗎'),['買一條','送個朋友'],'First mannequin: “Give me some of it back.” Second: “I am cold too.” Card: “Buy one scarf, get a friend free.”'))
def _(q, s):
    r = q.rng('Room rack'); u = s.used; tone = u['Mannequins']; cols = ['#c8455a','#2f7f8a','#f0b53c','#5a6fb0','#8a5a9a','#6a9a5a']; t = s.c-250
    s.back = R(0,0,s.W,s.H,u['Wall'])+R(0,t,s.W,9,'#8f9aa1')+s.rows(34,lambda x,y,i,j: P(f'M{x+4} {t+18} L{x+17} {t+6} L{x+30} {t+18} L{x+34} {t+r.randint(170,230)} L{x} {t+200}Z',r.choice(cols))); s.counter(u['Display cloth'],mix(u['Display cloth'],'#ffffff',.3)); c1, c2 = r.sample(cols,2); at_ = []
    for z, zh, n, yaw, f in ((s.a,s.said[0],'Mannequin 1',14,.45),(s.e,s.said[1],'Mannequin 2',-14,.55)):
        k, x, face, _o = s.fit(z,f,zh,226,70,(0,150,70)); z.busy.append(face); B_ = Body('woman'); s.people.append(G(x,s.c-150*k+B_.head*k,k,0,cut(mannequin(tone,dict(top=r.choice(cols),low='#3a3d46',shoe=tone,waist=.42),q.rng(n).choice(('bob','wavy','swept')),'black',yaw,-4)))); at_.append((x,s.c-150*k+74*k,k))
    s.watch(); (xa,ya,ka),(xe,ye,ke) = at_; y = s.c-8; w = 40
    d = f'M{xa+34*ka:.0f} {ya:.0f} Q{xa+70*ka:.0f} {y-30} {xa+140*ka:.0f} {y} L{xe-140*ke:.0f} {y} Q{xe-70*ke:.0f} {y-30} {xe-42*ke:.0f} {ye+12:.0f}'
    s.over.append(cut(P(d,'none',c1,w)+f'<g stroke-dasharray="26 64">{P(d,"none",c2,w-2).replace("round","butt",1)}</g>'+''.join(P(f'M{x-50*k:.0f} {yy-4:.0f} Q{x:.0f} {yy+26*k:.0f} {x+50*k:.0f} {yy-4:.0f}','none',c1,34*k)+P(f'M{x-14*k:.0f} {yy+13*k:.0f} L{x+14*k:.0f} {yy+13*k:.0f}','none',c2,30*k).replace('round','butt',1) for x,yy,k in at_)))
    s.goods(110,86,lambda x,y: G(x,y-6,.92,0,cut(shoe(*r.sample(cols,2),r.choice(('heel','boot','sneaker'))))),lambda x,y: G(x,y-6,.86,0,cut(handbag(*r.sample(cols,2))))); s.sign(s.middle(),s.said[2],'#fff200',RED)

@room('wine', (('個塞','喺邊？'),('你嗰邊','咪係囉'),['特大枝','請自備雪櫃'],'Customer: “Where is the cork?” Shopkeeper: “On your side.” Card: “Extra large. Bring your own fridge.”'),
    (('飲得晒','㗎咩？'),('今晚','咪知囉'),['一枝起','送貨上門'],'Customer: “Can anybody finish that?” Shopkeeper: “We will find out tonight.” Card: “Free delivery from one bottle.”'))
def _(q, s):
    r = q.rng('Room bottles'); u = s.used; wood = u['Shelf wood']; G3 = ['#5a2028','#2f4a34','#1f2a24','#7a6a2c']; s.back = R(0,0,s.W,s.H,mix(wood,'#000000',.45))+s.rows(64,lambda x,y,i,j: C(x+32,y+32,23,r.choice(G3))+C(x+32,y+32,9,r.choice((GOLD,'#7a1c1c','#23252a')))+(R(x-5,y,10,64,wood) if i%4 == 0 else '')+(R(0,y-5,s.W,9,wood) if not i else ''),0,64)
    s.counter(mix(wood,'#000000',.15),wood); y = s.c-34; x0, x1 = s.a.l+26, s.e.r-30; gl = q.one('Big bottle',('#2f4a34','#5a2028','#1f2a24')); n = x0+max(170,s.a.w*.62)
    s.over.append(cut(R(x0,y-17,48,34,'#c99a62',5)+P(f'M{x0+40} {y-20} L{n:.0f} {y-20} Q{n+44:.0f} {y-22} {n+70:.0f} {y-44} L{x1-14:.0f} {y-44} Q{x1:.0f} {y-44} {x1:.0f} {y-30} L{x1:.0f} {y+30} Q{x1:.0f} {y+44} {x1-14:.0f} {y+44} L{n+70:.0f} {y+44} Q{n+44:.0f} {y+22} {n:.0f} {y+20} L{x0+40} {y+20}Z',gl)+R(x0+40,y-22,72,44,GOLD,4)+P(f'M{n+80:.0f} {y-28} L{x1-40:.0f} {y-28}','none','#ffffff50',8)+s.along(n+120,x1-60,360,lambda x,i: R(x-92,y-34,184,68,'#fbf3da',4)+T(('特長','好年份','長命酒')[i%3],x,y+13,36,RED,'wei'))))
    o = s.c; s.c = y-36; s.person(s.a,.5,'Customer',s.said[0],yaw=10,pitch=12); s.watch(); s.person(s.e,.5,'Shopkeeper',s.said[1],yaw=-10,pitch=8,eyes='happy',top=u['Top'],apron=u['Apron']); s.c = o+10; s.goods(56,150,lambda x,y: G(x,y-2,.64,0,cut(bottle(r.choice(G3),r.choice(('老樹','海風','月光','石橋')),r.randint(190,226),'red',r.choice(('#7a1c1c','#d9b04a')))))); s.sign(s.middle(),s.said[2],GOLD,RED)

@room('clinic', (('整親','隻手指'),('差少少','就包好'),['繃帶','任包唔嬲'],'Patient: “I only hurt my finger.” Nurse: “Almost done.” Card: “All the bandage you can wear.”'),
    (('可以','停喇'),('仲有','兩卷'),['一次過','包晒'],'Patient: “You can stop now.” Nurse: “Two more rolls.” Card: “Wrapped up in one visit.”'))
def _(q, s):
    u = s.used; wall, tone = u['Colours']; words = ['洗手','瞓覺','飲水','刷牙']; s.back = R(0,0,s.W,s.H,wall)+R(0,s.c-100,s.W,s.H,mix(wall,tone,.25))+s.rows(210,lambda x,y,i,j: R(x+30,s.c-330,120,160,'#fff',6)+R(x+30,s.c-330,120,34,tone,6)+T(words[i%4],x+90,s.c-305,24,'#fff')+''.join(R(x+48,s.c-276+k*24,84,10,'#d5dfe2',3) for k in range(4)))
    s.counter(mix(tone,'#ffffff',.55),'#ffffff',mix(tone,'#ffffff',.42)); y = s.c-8; bd, bk = '#fffdf6', '#d9d2c2'
    strips = ''; x, hy, k, p = s.person(s.a,.4,'Patient',s.said[0],yaw=0,pitch=4,brow=.09); s.watch(); xe, hye, ke, pe = s.person(s.e,.62,'Nurse',s.said[1],yaw=-14,pitch=10,brow=.02,top=u['Uniform'],low='#e9edee')
    r0 = 66*k; wrap = ''.join(P(f'M{x-math.sqrt(max(0,1-t*t))*r0:.0f} {hy+t*r0+6*k:.0f} Q{x:.0f} {hy+t*r0+d*k:.0f} {x+math.sqrt(max(0,1-t*t))*r0:.0f} {hy+t*r0-4*k:.0f}','none',c,w_*k) for t, d in ((-.86,6),(-.60,10),(-.36,14),(.62,18)) for c, w_ in ((bk,21),(bd,17)))
    x1 = s.e.l+s.e.w*.26; d = f'M{x+r0*.8:.0f} {hy+r0*.6:.0f} Q{x+r0*1.5:.0f} {y} {x+r0*2.3:.0f} {y} L{x1:.0f} {y}'; s.over.append(cut(wrap+P(d,'none',bd,36)+P(d,'none',bk,3)+s.along(x+r0*2.6,x1-40,90,lambda a,i: P(f'M{a:.0f} {y-16} q8 16 0 32','none',bk,3))+C(x1,y-22,42,bd)+C(x1,y-22,29,'none',f'stroke="{bk}" stroke-width="4"')+C(x1,y-22,14,'none',f'stroke="{bk}" stroke-width="4"'),r=3))
    leaf = u['Plant']; s.goods(100,170,lambda x,y: G(x,y,.72,0,cut(''.join(G(0,-80,.86,a,P('M0 0 Q-26 -70 0 -140 Q26 -70 0 0Z',leaf if a%2 else mix(leaf,'#ffffff',.18))) for a in (-40,-17,0,19,38))+P('M-40 -86 L40 -86 L30 0 L-30 0Z','#e9e2d6')))); s.sign(s.middle(),s.said[2],'#fffdf0',RED)

@room('grocery', (('執呢張','單吖唔該'),('第一樣','係乜？'),['送貨','一車起'],'Customer: “Just the things on this list.” Shopkeeper: “What is the first one?” Card: “We deliver, from one truckload up.”'),
    (('我淨係','買支豉油'),('睇到','下晝喇'),['購物紙','論米計'],'Customer: “I only came for soy sauce.” Shopkeeper: “I will be reading until the afternoon.” Card: “Shopping lists, by the metre.”'))
def _(q, s):
    r = q.rng('Room shelves'); u = s.used; label, tc, _e = u['Tins']; lab = label if len(label) < 3 else label[-2:]; col = ['#8fc09a','#e3b9d0','#a85a3a','#d9e2dc','#e2a04a','#7a9a4a']
    s.back = R(0,0,s.W,s.H,u['Wall'])+s.rows(88,lambda x,y,i,j: (shelf_(s,y,u['Shelf wood']) if not i else '')+(jar(x+10,y,64,86,r.choice(col),'#aeb7bd') if (i//2+j)%2 else tin(x+42,y-2,lab,tc,58,50)+tin(x+42,y-54,lab,tc,58,50)),(s.c-30)%150,150)
    s.counter(mix(u['Shelf wood'],'#ffffff',.14)); y = s.c+4; x0, x1 = s.a.cx, s.e.cx+20; items = '豉油 白米 雞蛋 鹽 糖 麵粉 粟粉 冬菇 紅豆 廁紙 花生 醋 蠔油 粉絲 腐乳 罐頭 茶葉 蝦米 麻油 胡椒 燈膽 掃把'.split(); r.shuffle(items); ink = '#4a5a8a'
    s.over.append(cut(P(f'M{x0-30:.0f} {y-30} L{x1:.0f} {y-30} Q{x1+46:.0f} {y-30} {x1+46:.0f} {y-2} Q{x1+44:.0f} {y+22} {x1:.0f} {y+22} L{x0-30:.0f} {y+22} Z','#fffdf4')+P(f'M{x0-24:.0f} {y+12} L{x1:.0f} {y+12}','none','#c9d2dc',3)+s.along(x0-20,x1-10,86,lambda x,i: T(items[i%22],x,y+7,26,ink,'brush'))+C(x1+26,y-4,17,'#f1ead6')+C(x1+26,y-4,8,'#d9cfb4')))
    o = s.c; s.c = y-30; s.person(s.a,.42,'Customer',s.said[0],yaw=12,pitch=8,eyes='happy'); s.watch(); s.person(s.e,.42,'Shopkeeper',s.said[1],yaw=-10,pitch=16,brow=.09,top=u['Top'],apron=u['Apron']); s.c = o
    fills = [('花生','#d9a86a','#efca92'),('紅豆','#8d2b22','#b34638'),('綠豆','#7a9a4a','#a5c070')]; s.goods(130,150,*[(lambda n,a,h_: lambda x,y: G(x,y,.78,0,cut(sack(0,-54,a,h_,72)))+cut(card(x,y-30,[n],24,'#fff200',RED),r=3))(*f) for f in fills]); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('tea', (('斟緊','喇'),('杯茶','行到邊？'),['長嘴茶壺','慢慢等'],'Shopkeeper: “Pouring now.” Customer: “How far has my tea got?” Card: “Long-spout teapot. Please wait.”'),
    (('趁熱飲','喎'),('去到我度','凍晒'),['熱茶 $20','凍茶 等埋'],'Shopkeeper: “Drink it while it is hot.” Customer: “It is cold by the time it gets here.” Card: “Hot tea $20. For cold tea, wait.”'))
def _(q, s):
    r = q.rng('Room tins'); u = s.used; N = '壽眉 普洱 龍井 水仙 香片 烏龍 白茶 菊花 毛尖 紅茶'.split(); r.shuffle(N); s.back = R(0,0,s.W,s.H,mix(u['Shelf wood'],'#000000',.25))+s.rows(74,lambda x,y,i,j: (shelf_(s,y,u['Shelf wood']) if not i else '')+caddy(x+40,y,N[(i+j*3)%10],u['Canisters']),(s.c-30)%128,128)
    s.counter('#7d4a2c'); pot = u['Teapot']; dk = mix(pot,'#000000',.25); y = s.c-40; k = min(1.2,s.a.w/270,(s.c-s.a.t)/250); px = s.a.l+s.a.w*(.36 if s.a.w > 300 else .42); x1 = s.e.l+s.e.w*.36; ty = min(s.c-96,y-40)
    ty = max(ty,s.e.t+60); d = f'M{px+50*k:.0f} {s.c-44*k:.0f} Q{px+110*k:.0f} {y} {px+170*k:.0f} {y} L{x1-120:.0f} {y} Q{x1-40:.0f} {y} {x1-14:.0f} {ty:.0f}'
    s.over.append(cut(P(d,'none',pot,32)+P(d,'none',mix(pot,'#ffffff',.25),6)+G(px,s.c+6,k,0,E(0,-52,70,54,pot)+E(0,-98,34,9,dk)+C(0,-112,11,dk)+P('M-62 -78 Q-118 -84 -108 -40 Q-98 -8 -56 -22','none',pot,15)+E(0,-3,40,7,dk)+P('M-44 -76 Q-30 -94 -8 -96','none','#ffffff60',8))))
    s.over.append(cut(P(f'M{x1-12:.0f} {ty+4:.0f} Q{x1+12:.0f} {ty+6:.0f} {x1+14:.0f} {s.c-34}','none','#c98a3a',9),r=3)+G(x1+16,s.c+4,1.3,0,cut(tea_cup(0,0,'#fbfaf4'),r=3))); s.a.busy.append((px-110*k,s.c-125*k,px+72*k,s.c)); s.e.busy.append((x1-44,ty-14,x1+44,s.c))
    s.person(s.a,.8,'Shopkeeper',s.said[0],yaw=-8,pitch=8,eyes='happy',top=u['Shopkeeper’s top']); s.watch(); s.person(s.e,.74,'Customer',s.said[1],yaw=-14,pitch=12,brow=.07,top=u['Customer’s top'])
    s.goods(130,150,*[(lambda a,h_: lambda x,y: G(x,y,.8,0,cut(sack(0,-54,a,h_,72))))(*f) for f in (('#2c1c14','#5a4030'),('#6f8a3a','#a0b86a'))]); s.sign(s.middle(),s.said[2],RED,'#fff3c9')

@room('jewellery', (('我淨係','試戴'),('我都係',),['金鏈','論米計'],'Guard cat: “I am only trying it on.” The other guard: “So am I.” Card: “Gold chain, by the metre.”'),
    (('有冇賊？',),('有。','喺你嗰邊'),['保安貓','兼模特兒'],'Guard cat: “Any thieves?” The other guard: “Yes. At your end.” Card: “Our guards are also our models.”'))
def _(q, s):
    u = s.used; red = u['Velvet']; st = u['Stands']; coat = u['Guards'].split(', '); cap = P('M-40 0 Q-42 -36 0 -40 Q42 -36 40 0Z','#23324a')+R(-46,-5,92,11,'#14202f',5)+P('M0 -30 l5 9 l10 1 l-7 7 l2 10 l-10 -5 l-10 5 l2 -10 l-7 -7 l10 -1Z',GOLD)
    s.back = R(0,0,s.W,s.H,red)+s.rows(90,lambda x,y,i,j: P(f'M{x} {y} L{x+45} {y+60} L{x+90} {y} M{x} {y+120} L{x+45} {y+60} L{x+90} {y+120}','none','#d9a84a70',3),0,120)
    for i in range(int(s.W//250)+1): s.back += G(130+i*250,s.c-6,.78,0,bust(st[0],st[1]))
    s.counter(mix(red,'#000000',.3),GOLD); xs = []
    for z, f, zh, i in ((s.a,.42,s.said[0],0),(s.e,.58,s.said[1],1)): x, y, k = s.cat(z,f,zh,look=(.7,.2) if not i else (-.7,.2),coat=coat[i],on=G(0,-176,1,0,cap)); xs.append((x,s.c+5-96*k,k))
    (xa,ya,ka),(xe,ye,ke) = xs; y = s.c-6; ch = '#f2bf3a'; d = f'M{xa+38*ka:.0f} {ya:.0f} Q{xa+80*ka:.0f} {y} {xa+150*ka:.0f} {y} L{xe-150*ke:.0f} {y} Q{xe-80*ke:.0f} {y} {xe-38*ke:.0f} {ye:.0f}'
    necks = ''.join(P(f'M{x-40*k:.0f} {y_:.0f} Q{x:.0f} {y_+40*k:.0f} {x+40*k:.0f} {y_:.0f}','none',ch,13) for x,y_,k in xs); s.over.append(cut(P(d,'none',ch,17)+necks+f'<g stroke-dasharray="3 20">{P(d,"none","#b98a2a",9)}</g>',r=3))
    for i, z in enumerate(s.mid):
        if i%2: s.cat(z,.5,pose_='loaf',coat=coat[2+i//2%2],lid=1,on=G(-62,-112,1,0,cap),behind=True)
        else: s.over.append(G(z.cx,s.c-46,1.15,0,cut(gold_pig(),r=3)))
    s.goods(110,60,lambda x,y: cut(G(0,0,1,0,bangle(x,y-2,.9)))); s.sign(s.middle(),s.said[2],GOLD,'#7a1c22')

@room('antiques', (('仲有','九十米'),('腳印','唔關我事'),['長卷','行過去睇'],'Owner: “Ninety metres to go.” Cat: “The paw prints have nothing to do with me.” Card: “Long scroll. Please walk along it.”'),
    (('邊度有','貓腳印？'),('嗰啲係','梅花'),['古畫','墨未乾'],'Owner: “Where do these paw prints come from?” Cat: “Those are plum blossoms.” Card: “Old painting. Ink still wet.”'))
def _(q, s):
    r = q.rng('Room vases'); u = s.used; wood = u['Cabinet']; vc = (('#f3f4f0','#2f5fa8'),('#7fae9a','#3f6f5f'),('#a8322a','#f2c84b'),('#e2b23a','#8a4a1c'),('#2a3a5a','#c9d2dc'))
    s.back = R(0,0,s.W,s.H,wood)+s.rows(118,lambda x,y,i,j: R(x+6,y-104,106,106,mix(wood,'#fff2d0',.55),3)+(G(x+59,y,1,0,vase(*r.choice(vc),88)) if r.random() < .7 else clock(x+59,y-44,34,r.randint(1,12),r.randrange(0,60,5),rim='#d9a050')),(s.c-60)%116,116)
    s.counter(mix(wood,'#ffffff',.12),mix(wood,'#ffffff',.35)); y = s.c-20; x0, x1 = s.a.l+34, s.e.l+s.e.w*.5; ink = '#4a6a62'
    hills = s.along(x0+60,x1-60,120,lambda x,i: P(f'M{x-70:.0f} {y+26} Q{x-30:.0f} {y-22-(i%3)*5} {x-6:.0f} {y-14} Q{x+20:.0f} {y-34+(i%2)*14} {x+70:.0f} {y+26}Z',[ink+'a0',mix(ink,'#c9b18a',.4)+'c0'][i%2])); paws = s.along(s.a.l+s.a.w*.5,x1-30,64,lambda x,i: G(x,y+(-12 if i%2 else 12),.62,90,E(0,4,9,8,'#1c1418')+''.join(E(a,b_,4,5,'#1c1418') for a,b_ in ((-10,-6),(-4,-12),(4,-12),(10,-6)))))
    s.over.append(cut(R(x0,y-40,x1-x0,80,'#e9dcb8')+R(x0,y-40,x1-x0,8,'#8f3a2a')+R(x0,y+32,x1-x0,8,'#8f3a2a')+hills+C(x0+130,y-20,9,'#c8452c')+paws+''.join(R(x-15,y-52,30,104,'#f1ead6',10)+R(x-6,y-64,12,128,'#5a2a1a',4) for x in (x0,x1))))
    o = s.c; s.c = y-36; s.person(s.a,.46,'Owner',s.said[0],yaw=12,pitch=10,brow=.05,top='#5a4a3a'); s.watch(); s.c = o; s.cat(s.e,.8,s.said[1],look=(-.8,-.2)); s.c = o+8
    s.goods(90,130,lambda x,y: G(x,y-2,.84,0,cut(vase(*r.choice(vc),r.randint(110,140))))); s.sign(s.middle(),s.said[2],'#fff3cf',RED,'brush')

@room('dimsum', (('我由','呢頭食'),('我由','嗰頭食'),['一條腸粉','四位用'],'First diner: “I start at this end.” Second: “I start at that end.” Card: “One rice roll. Serves four.”'),
    (('邊個叫','大腸粉？'),('我叫','細嗰條'),['腸粉','論米計'],'First diner: “Who ordered the large rice roll?” Second: “I ordered the small one.” Card: “Rice rolls, by the metre.”'),
    (('食到','邊喇？'),('見到你','先算'),['一碟兩味','{n}個窗口'],'First diner: “How far have you got?” Second: “I stop when I see you.” Card: “One dish, {n} window{s}.”'))
def _(q, s):
    u = s.used; w1, w2 = u['Wall']; words = ['蝦餃','燒賣','鳳爪','腸粉','馬拉糕','糯米雞','叉燒包','春卷']; s.back = R(0,0,s.W,s.H,w1)+s.rows(24,lambda x,y,i,j: R(0,y,s.W,2,'#00000010') if not i else '',0,24)+R(0,s.c-112,s.W,s.H,w2)+s.rows(130,lambda x,y,i,j: R(x+8,s.c-100,114,80,mix(w2,'#ffffff',.08),3))
    s.back += s.rows(150,lambda x,y,i,j: R(x+44,s.c-332,58,168,'#6d3a22',3)+R(x+50,s.c-326,46,156,'#fbf3da',2)+''.join(T(ch,x+73,s.c-284+k*44,32,'#7a2418','brush') for k,ch in enumerate(words[(i+q.seed)%8])) if i%3 != 2 else P(f'M{x+73} 0 L{x+73} {s.c-330}','none','#33211c',4)+R(x+54,s.c-330,38,66,u['Lamps'],6))
    s.counter('#fbfaf4','#ffffff','#efeadd'); y = s.c-8; x0, x1 = s.a.l+30, s.e.r-30
    s.over.append(cut(P(f'M{x0-16} {y+4} L{x1+16} {y+4} L{x1-10} {y+30} L{x0+10} {y+30}Z','#dfeef0')+P(f'M{x0} {y+17} L{x1} {y+17}','none','#7fb0c0',4))+cut(R(x0+8,y-34,x1-x0-16,42,'#fdf6ec',20)+P(f'M{x0+30} {y-22} L{x1-30} {y-22}','none','#ffffff',7)+s.along(x0+40,x1-40,72,lambda x,i: E(x,y-10,17,9,'#f3b9a2' if i%3 else '#8fb870'))+s.along(x0+20,x1-20,230,lambda x,i: P(f'M{x-80:.0f} {y-30} q24 10 40 2 q20 22 44 0 q20 14 60 0 l-8 8 q-60 14 -136 -2Z','#6b2f1acc')),r=3))
    o = s.c; s.c = y-32; s.person(s.a,.5,'Diner 1',s.said[0],yaw=12,pitch=12,brow=.03,top=u['Diner 1, top']); s.watch(); s.person(s.e,.5,'Diner 2',s.said[1],yaw=-12,pitch=12,brow=.03,top=u['Diner 2, top']); s.c = o+12
    s.goods(110,120,lambda x,y: cut(steamer(round(x),round(y-4),104,2,True)),lambda x,y: G(x,y-4,.74,0,cut(teapot(0,0,u['Teapot'])))); s.sign(s.middle(),s.said[2],'#fff',RED)

@room('italian', (('要細','定大？'),('呢個係','細？'),['薄餅','每米 $88'],'Cook: “Small or large?” Customer: “Is this the small one?” Card: “Pizza, $88 a metre.”'),
    (('切開','幾多份？'),('一份','就夠'),['長薄餅','唔設外賣'],'Cook: “Into how many slices?” Customer: “One will do.” Card: “Long pizza. No takeaway.”'))
def _(q, s):
    r = q.rng('Room pizza'); u = s.used; b1, b2 = u['Bricks']; s.back = R(0,0,s.W,s.H,b1)+s.rows(92,lambda x,y,i,j: R(x+3-(j%2)*46,y+3,86,32,[b2,mix(b1,b2,.5),mix(b2,'#000000',.08)][(i*2+j)%3],3),0,38); t = s.c-262
    s.back += R(0,t,s.W,12,'#5a2f1c')+s.rows(46,lambda x,y,i,j: G(x+24,t,.42,0,bottle(r.choice(('#2f4a34','#5a2028','#1f2a24','#7a6a2c')),['・'],210,'red',r.choice(('#7a1c1c','#d9b04a')))) if i%7 != 6 else '')
    s.counter('#fffdf6','#ffffff','#f1ead8'); y = s.c-8; x0, x1 = s.a.l+24, s.e.r-24; kind = r.choice(('pepperoni','plain','ham'))
    top = lambda x,i: (E(x,y-12+(i%2)*13,17,7,'#c8452c')+E(x-4,y-14+(i%2)*13,6,2.5,'#e8806a') if kind != 'plain' and i%2 == 0 else E(x,y-12+(i%2)*12,12,5,'#f2a0a0') if kind == 'ham' else P(f'M{x-9:.0f} {y-6+(i%3)*5} q9 -10 18 0 q-9 7 -18 0Z','#4c8a3c'))
    s.over.append(cut(R(x0-14,y+14,x1-x0+28,17,'#c9955a',8))+cut(R(x0,y-32,x1-x0,52,'#d98f3a',26)+R(x0+18,y-26,x1-x0-36,36,'#d2502e',18)+R(x0+24,y-24,x1-x0-48,31,'#f6cf66',15)+s.along(x0+50,x1-50,38,top)+s.along(x0+60,x1-60,170,lambda x,i: P(f'M{x-12:.0f} {y+6} L{x-8:.0f} {y+34} Q{x-2:.0f} {y+42} {x+3:.0f} {y+32} L{x+10:.0f} {y+6}Z','#f6cf66')),r=3))
    o = s.c; s.c = y-28; s.person(s.a,.46,'Cook',s.said[0],yaw=12,pitch=6,brow=-.02,top=u['Top'],apron=u['Apron']); s.watch(); s.person(s.e,.52,'Customer',s.said[1],yaw=-10,pitch=12,brow=.09,top=u['Customer’s top']); s.c = o+20
    s.goods(56,130,lambda x,y: G(x,y-2,.6,0,cut(bottle('#2f5a3c',['・'],210,'red','#c8432a')))); s.sign(s.middle(),s.said[2],'#fff7d6',RED)

@room('sushi', (('我碟','三文魚呢？'),('唔好','望我'),['列車服務','大致正常'],'Guest: “Where is my salmon?” Cat: “Don’t look at me.” Card: “Train service is mostly normal.”'),
    (('架車幾時','到站？'),('我坐','過咗站'),['請勿餵飼','乘客'],'Guest: “When does this train get here?” Cat: “I missed my stop.” Card: “Do not feed the passengers.”'),
    (('下一碟','係乜？'),('係我',),['請勿','靠近車門'],'Guest: “What is the next plate?” Cat: “Me.” Card: “Please stand clear of the doors.”'))
def _(q, s):
    """The express runs through all windows. A guest in the first asks; the answer sits in the last."""
    u = s.used; wood = u['Wood']; r = q.rng('Pattern on the wall'); t = s.c-330; s.back = R(0,0,s.W,s.H,wood)+s.rows(15,lambda x,y,i,j: R(0,y,s.W,5,mix(wood,'#000000',.13)) if not i else '',0,15)+''.join(P(f'M{x-30} {y} L{x} {y-11} L{x+30} {y} L{x} {y+11}Z',mix(wood,'#ffffff',.42)) for j,y in enumerate((t,t+24,t+48,t+72)) for x in range(40+(j%2)*32,int(s.W),64) if r.random() < .5)
    dk = mix(wood,'#000000',.38); c = s.c; y = c-6; col, st = u['Express']; n0 = s.a.l+30; ck = min(.95,s.e.w/300,(c-s.e.t)/200); cx = min(s.e.l+s.e.w*.64,s.e.r-100*ck); n1 = s.e.r+60; L = n1-n0; ct = u['Cat']; c1, stc = COATS[ct]; on = lambda x: x-n0
    o = s.c; s.c = c-50; s.a.busy.append((n0+90,c-100,n0+280,c)); s.person(s.a,.7,'Guest 1',s.said[0],yaw=-12,pitch=10,brow=.09); s.watch(); s.c = o
    s.lit = cut(R(-20,c,s.W+40,26,'#8f9aa1'),R(-20,c,s.W+40,7,'#dfe5e8'),R(-20,c+26,s.W+40,s.H,dk),R(-20,c+26,s.W+40,12,mix(wood,'#ffffff',.25)))+''.join(R(x,c+58,118,s.H,mix(dk,'#ffffff',.08),5) for x in range(14,int(s.W),146))
    train = P(f'M0 -4 Q-6 -30 50 -52 Q90 -70 130 -72 L140 -34 L{L:.0f} -34 L{L:.0f} -4 Q{L/2:.0f} 2 0 -4Z',col)+P(f'M8 -16 L{L:.0f} -16','none',st,9)+P('M46 -50 Q74 -66 104 -68 L110 -48Z','#26303a')+R(20,-34,22,8,'#fffbe0',4)+R(140,-40,L-140,9,'#dfe5e8',3)+''.join(R(x,-38,7,32,mix(st,'#000000',.2),2) for x in range(420,int(L)-40,300))+''.join(C(x,0,13,'#4b555c')+C(x,0,5,'#b9c3c9') for x in range(90,int(L)-10,140))
    pc = ['#d8302a','#2a62b5','#f0b03a','#3f8a5a','#8a5a9a']; q.rng('Plates').shuffle(pc); bone = G(0,-8,1.25,0,P('M-34 -8 L22 -8 M-20 -18 L-20 2 M-7 -20 L-7 4 M6 -18 L6 2 M-34 -18 L-34 2','none','#8f8a7c',5)+P('M22 -19 L44 -8 L22 3Z','#8f8a7c')+C(29,-9,2.5,'#fff'))
    ride = P('M-92 0 Q-98 -34 -76 -36 L82 -36 Q100 -34 94 0Z','#fdfcf6')+''.join(E(-70+i*20,-10-(i%3)*8,7,4,'#e6e2d4') for i in range(8))+G(4,-30,.9,0,cat(c1,'loaf',(-.9,-.2),stc))+P('M22 0 L22 -103 L50 -103 L50 0Z','#26352c')
    p0, p1 = n0+222, cx-190*ck; n = max(0,int((p1-p0)//150)); ks = ['egg','tuna','prawn','salmon']; plates = sushi_plate(on(p0),-40,pc[0],bone)+''.join(sushi_plate(on(p0+150*(i+1)),-40,pc[(i+1)%5],G(0,0,1.08,0,nigiri(ks[i%4]))) for i in range(n))
    s.over.append(G(n0,y,1,0,cut(train+plates+G(on(cx),-42,ck,0,ride)))); s.e.busy.append((cx-115*ck,y-42-160*ck,cx+100*ck,c)); s.c = y-42+0; s.fit(s.e,(cx-60*ck-s.e.l)/s.e.w,s.said[1],150/ck if ck else 150,50,(0,104,46)); s.c = o
    ink = u['Lanterns']; W_ = [['壽','司'],['玉','子'],['刺','身'],['手','卷']]; s.top(lambda h: R(h.l-30,h.t-14,h.w+60,24,'#4a3020')); n = 0
    for i, h in enumerate(s.holes):
        for x in (h.l+34,h.r-34):
            r_ = (x-28,h.t,x+28,h.t+92); zs = [z for z in s.z if z.l <= x <= z.r]
            if zs and not any(meet(r_,b) for b in zs[0].busy) and c-h.t > 330: s.front.append(cut(lantern(x,h.t+58,W_[n%4],s=.6,ink=ink),r=3)); n += 1
    s.goods(130,90,lambda x,y: cut(''.join(P(f'M{x-58} {y-i*13-12} Q{x} {y-i*13+4} {x+58} {y-i*13-12} L{x+28} {y-i*13+2} L{x-28} {y-i*13+2}Z',pc[(i+int(x))%5]) for i in range(5))+E(x,y-64,58,7,'#fbfaf4'))); s.c += 30; s.sign(s.middle(),s.said[2],'#fff',RED)

@room('burger', (('你食到','邊度？'),('食到','張檯'),['闊堡','加闊一格 $5'],'First: “How far have you got?” Second: “I’m eating the table.” Card: “Wide burger. $5 for each window more.”'),
    (('俾你','食先'),('我見唔到','你喎'),['一個包','{n}個窗'],'First: “You go first.” Second: “I can’t see you.” Card: “One bun, {n} window{s}.”'),
    (('唔該','加芝士'),('邊截','加？'),['單手食唔到'],'First: “Extra cheese, please.” Second: “On which part?” Card: “Cannot be eaten with one hand.”'))
def _(q, s):
    r = q.rng('Room pictures'); wall = s.used['Wall']; parts = ('patty','cheese','lettuce','tomato','egg','onion','bacon'); s.back = R(0,0,s.W,s.H,wall)+R(0,s.c-90,s.W,s.H,mix(wall,'#000000',.25))+s.rows(112,lambda x,y,i,j: R(x+12,y,92,92,'#fbf1dc',3)+G(x+58,y+74,.27,0,burger(r.sample(parts,3)+['patty'])[0]) if y < s.c-150 else '',(s.c-110)%104-104,104)
    s.counter('#d9a45c','#f0c98a','#cf9850'); c = s.c; x0, x1 = s.a.l+20, s.e.r-20; low = min(c-z.t for z in s.z); k = min(1,low/330); Q = lambda d: round(c+6-d*k)
    wave = lambda y, a, col, n: P(f'M{x0-8} {y} '+' '.join(f'q{(x1-x0+16)/n/2:.1f} {a if j%2 else a*1.5:.0f} {(x1-x0+16)/n:.1f} 0' for j in range(n))+f' L{x1} {y-12} L{x0} {y-12}Z',col); n = max(6,int((x1-x0)/38))
    s.over.append(cut(R(x0,Q(34),x1-x0,34*k,'#d98f45',14*k)+R(x0-6,Q(62),x1-x0+12,30*k,'#5f3420',13*k)+s.along(x0+40,x1-40,76,lambda x,i: P(f'M{x:.0f} {Q(48)} l16 4','none','#7d4a30',5))+P(f'M{x0-6} {Q(70)} L{x1+6} {Q(70)} L{x1+6} {Q(60)} L{x0-6} {Q(60)}Z','#f9bd2c')+s.along(x0+30,x1-30,110,lambda x,i: P(f'M{x-22:.0f} {Q(62)} L{x:.0f} {Q(42)} L{x+22:.0f} {Q(62)}Z','#f9bd2c'))+s.along(x0+40,x1-40,120,lambda x,i: R(x-46,Q(84),92,15*k,'#d8402f',7*k))+wave(Q(82),12*k,'#6fae3c',n)+P(f'M{x0} {Q(90)} Q{x0} {Q(142)} {x0+80} {Q(142)} L{x1-80} {Q(142)} Q{x1} {Q(142)} {x1} {Q(90)}Z','#d98f45')+P(f'M{x0+40} {Q(130)} L{x1-80} {Q(130)}','none','#eab575',7)+s.along(x0+50,x1-50,46,lambda x,i: E(x,Q(122-(i%3)*10),7,4,'#fff0cf'))))
    s.c = Q(136); s.person(s.a,.46,'Customer 1',s.said[0],kinds=('man','woman','child'),yaw=12,pitch=12,top=s.used['Customer 1, top']); s.watch(); s.person(s.e,.54,'Customer 2',s.said[1],kinds=('man','woman','older_man'),yaw=-12,pitch=12,brow=.08,top=s.used['Customer 2, top']); s.c = c
    box = s.used['Box of fries']; s.goods(90,100,lambda x,y: G(0,0,1,0,cut(G(x,y-4,.8,0,fries(0,0,box))))); s.sign(s.middle(),s.said[2],GOLD,INK)

# ================================================================ drawing and using them
def size(B): k = min(PXM, 4096/B.w); return round(B.w*k), round(B.hh*k)
def sheet_of(B, body): return svg(defs()+body).replace(f'viewBox="0 0 {W} {H}" width="1600" height="896"', f'viewBox="0 0 {B.W:.1f} {B.H:.1f}" preserveAspectRatio="none" width="{size(B)[0]}" height="{size(B)[1]}"')
def stage(kind, seed, B): q = make(kind, seed)[1]; q.said = []; s = Stage(q, B); ROOMS[kind](q, s); return s
def jobs_of(s, B, name): return [(f'{name}_{l}', sheet_of(B, x)) for l, x in zip(('back','mid','front'), s.layers())]
def draw(kind, seed, B, name): s = stage(kind, seed, B); draw_all(jobs_of(s, B, name), size(B), 3); return s
def build(shop, name): draw_all(furnish(shop, name), shop['size'], 3); return shop
def furnish(shop, name):
    """Fills in what every opening of a shop shows of its room. Returns the drawings of the room."""
    k = shop['design']; secs = shop['sections']; B = Box(holes(secs)); st = stage(k, shop['version'], B); m = S.main(shop)
    for s, h in zip(secs, B.h):
        f = s['kind'] == 'shopfronts'; s['panes'] = [dict(kind='room', pic=name, x=S.SIDE if f else .04, y=S.RISER if f else .06, w=h.w, h=h.h, room=[B.w,B.hh], part=[(h.x-B.x0)/B.w,(B.y1-h.top)/B.hh,h.w/B.w,h.h/B.hh], depth=[round(d*DEEP,3) for d in WIN[k]['depth']])]
        s['name'] = 'name' if s is m else 'trade' if f else None
    shop.update(said=st.said[3], size=size(B), room=True); return jobs_of(st, B, name)
def several(t): return len(t['sections']) > 1 or len(t['sections'][0]['panes']) > 1
def block(name='block_1_3'):
    from concurrent.futures import ThreadPoolExecutor
    P_ = json.loads((S.OUT/f'{name}.json').read_text()); T_ = P_['stores']; todo = [(t, f"stores/{name}_room{t['sections'][0]['n']}") for t in T_ if several(t)]
    with ThreadPoolExecutor(3) as p: list(p.map(lambda a: build(*a), todo))
    P_['block'] = f'{name}_rooms'; (S.OUT/f'{name}_rooms.json').write_text(json.dumps(P_, ensure_ascii=False)); print(len(todo), 'rooms', sorted({t['design'] for t, _ in todo}))
TEST = [Hole(0,.95,1.2,2.), Hole(1.7,.42,2.2,2.45), Hole(4.4,.2,1.4,2.)]
if __name__ == '__main__':
    if '--sheet' in sys.argv:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(3) as p: list(p.map(lambda k: draw(k, 0, Box(TEST), f'stores/test_{k}'), [a for a in sys.argv[1:] if a in ROOMS] or list(ROOMS)))
    else: block()
