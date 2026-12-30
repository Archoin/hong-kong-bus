"""Twenty-four playful shop windows. Each is a stack of three pictures: front, middle and back.

  python tools/city/windows/windows.py                 draw every version into captures/windows/
  python tools/city/windows/windows.py roast bar       only these
  python tools/city/windows/windows.py --versions 40   any number of versions of each

A window is a recipe: a function that takes a Pick and returns the three drawings. The Pick deals out the shop's random settings
(people, clothes, colours, goods, prices, jokes, places) from its number, so version 17 of a shop is always the same shop.
The joke in each window uses the depth: something in the middle or at the back is hidden by the front until you move past.
"""
import json, math, random, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from art import *
from folk import *
from pick import Pick
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/windows'
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
RED, GOLD, TEAL = '#d22b2b', '#f7c948', '#1f7f78'
VERSIONS = 6     # of most types. There is no upper limit
COUNT = {'dimsum': 10, 'bar': 10}   # more for the types with many shops, so that at most about 25 shops in the city share a version (need.py)
PART_OF = {'dimsum':'restaurant','italian':'restaurant','sushi':'restaurant','burger':'restaurant'}   # kinds of restaurant. In the list of shop types they are all one type
def count(k): return COUNT.get(k, VERSIONS)
FIRST = ('dried_seafood','herbs','roast','bakery','laundry','clocks','optician','salon','restaurant','cafe','noodle','bar')   # the first twelve keep the names that the owner has seen
DEEP = 1.8      # how deep the rooms are: every depth below is multiplied by this. The owner chose 'Deeper' on 30 December 2026
WIN = {}
def window(kind, zh, en, joke, side, depth, sway=(0, 0, 0), refs=()):
    """depth: metres behind the glass for front, middle, back. sway: how far each one moves, in cm."""
    def add(fn): WIN[kind] = dict(id=kind, zh=zh, en=en, joke=joke, side=side, depth=depth, sway=sway, refs=list(refs), fn=fn); return fn
    return add
def shelf(y, c='#8a5a34'): return R(0, y, W, 13, c)+R(0, y+13, W, 7, '#00000026')
def sides(q): s = q.one('Side', ('left','right')) == 'right'; return s, (lambda x: W-x if s else x), (-1 if s else 1)
COATS = {'orange':('#ef9a3d','#c96f1e'),'grey':('#5b5a63','#3d3c44'),'white':('#f3efe6','#c9c2b2'),'brown':('#b98a5e','#8a5f38'),'black':('#33323a','#1d1c22'),'cream':('#dcc7a4','#b39a72')}
TOPS = ['#a9c4dc','#5d8a86','#5f8f7c','#7a6ea6','#c98a6a','#d8b25c','#8fa3b8','#b96a6a','#e4e0d4','#6d86a8']
def a_cat(q, pose, look, name='Cat', only=tuple(COATS)): c, st = COATS[q.one(name, only)]; return cat(c, pose, look, st)
def pose(p, **k): return folk(p['who'], p['kind'], p['hair'], p['tint'], **k)

@window('dried_seafood', '海味', 'Dried seafood', 'One live fish is standing behind the dried ones, looking worried. The cat is only looking.', '#c98f4e', (.06,.36,.72), (1.2,0,0), ['seafood_a','seafood_b'])
def seafood(q):
    N = '花膠 瑤柱 鮑魚 冬菇 蠔豉 海參 蝦米 魚肚 髮菜 紅棗 杞子 螺片'.split(); r = q.rng('Goods on the shelves'); r.shuffle(N); fills = ['#d8a04a','#efe3c0','#8d5b34','#e8c27a','#c46a3a','#f0d9a6','#70503a','#e6b45a']; r.shuffle(fills)
    b = R(0,0,W,H,q.one('Wall', ('#f7dda6','#f4cf9d','#e9dcc0','#dfe3cf')))+''.join(shelf(y, q.one('Shelf wood', ('#8a5a34','#6d4527','#a56f3f'))) for y in (176,330,484)); lid = r.randrange(4)
    for k, y in enumerate((176,330,484)):
        for i in range(12): b += jar(22+i*82, y, 64, 96, fills[(i*5+k*3) % 6], [RED,'#b98a2a'][(i+k+lid) % 4 == 0])
        for i in range(4): b += card(150+i*245+(k%2)*60, y-34, [N[(k*4+i)%12]], 27)
    c1, c2 = q.one('Live fish', (('#ff8f3a','#ff7b2e'),('#e2483d','#c5342a'),('#f3efe6','#ff8f3a'),('#f7c948','#eda92a')))
    fish = cut(E(0,-62,84,70,'#cdeefa'),R(-66,-140,132,16,'#cdeefa',8),E(0,-46,72,48,'#8fd4f0'),G(4,-58,1,0,P('M34 0 Q66 -26 62 0 Q66 26 34 0Z',c2),E(0,0,40,27,c1),eyes(-14,-8,12,12,(1,-.6)),P('M-16 13 Q-9 6 -2 13','none',INK,4)),P('M-46 -96 Q-58 -70 -52 -44','none','#ffffff',7))
    # live fish, speech, cat, scale, gap in the row of dried fish
    fx, bx, cx, sx, gap = q.one('Places', ((640,790,253,480,(5,6)),(360,510,741,590,(3,4)),(505,655,235,765,(4,5)),(278,425,800,610,(2,3))))
    zh, en = q.one('Joke', ((('我只係','同事嚟㗎'),'Fish: “I just work here.”'),(('唔好望我','我係觀賞魚'),'Fish: “Don’t look at me, I’m decorative.”'),(('我對海鮮','敏感㗎'),'Fish: “I’m allergic to seafood.”'),(('佢哋係咪','瞓緊覺？'),'Fish: “Are they all asleep?”'),(('我哋一家','好齊人'),'Fish: “How nice, the whole family is here.”'),(('我係嚟','見工㗎'),'Fish: “I’m here for the job interview.”'))); q.say(en)
    m = cut(R(-20,452,1040,140,'#9c5f33'),R(-20,452,1040,16,'#c07a45'))+G(fx,456,1.15,0,fish)+bubble(bx,262,zh,29,(-62,92))
    m += G(cx,468,1.12,0,cut(a_cat(q,'sit',(.6,-.9) if cx < fx else (-.6,-.9))))
    m += G(sx,452,1,0,cut(P('M-70 0 L-58 -30 L58 -30 L70 0Z','#c8ced3')+E(0,-34,66,15,'#e8ecef')+C(0,-14,12,'#fff')+''.join(E(-34+i*17,-44-(i%2)*8,15,10,fills[1]) for i in range(5))))
    r = q.rng('Dried fish'); f = R(-10,14,1020,14,'#4b555c'); tone = r.choice((['#c9b78f','#bfa878'],['#b9b3a0','#a8a28e'],['#c4b48c','#a9a593']))
    f += ''.join(G(70+i*122,146+r.randrange(18),.98,round(r.uniform(-3.5,3.5),1),cut(salted_fish(tone[r.randrange(2)], round(r.uniform(.86,1.12),2), round(r.uniform(.9,1.22),2), r.random() < .22))) for i in range(8) if i not in gap)
    G2 = {'蝦乾':('#e88a5a','#f5a878',68),'冬菇':('#6b4a34','#8d674a',128),'蠔豉':('#8b6a45','#b58e5f',148),'瑤柱':('#d9a950','#efca7c',388),'紅棗':('#8d2b22','#b34638',36),'杞子':('#d2402c','#ee6a4a',42),'螺片':('#e6d3ab','#f6e8c8',298)}
    a = q.one('Sack, left', tuple(G2)); z = q.one('Sack, right', tuple(k for k in G2 if k != a)); r = q.rng('Prices')
    for x, t in ((120,a),(880,z)): f += cut(P(f'M{x-88} 580 L{x-80} 478 Q{x} 452 {x+80} 478 L{x+88} 580Z','#e9e2cf')+E(x,478,80,22,G2[t][0])+''.join(E(x-56+k*19,470+(k%3)*7,12,7,G2[t][1]) for k in range(7)))+card(x,532,[t,f'${G2[t][2]+r.choice((-10,0,0,20))}/斤'],24,'#fff7d6',RED)
    return b, m, f

@window('herbs', '藥材', 'Chinese medicine', 'The shopkeeper weighs the cat like ginseng. A drawer at the back looks out at you.', '#5d3118', (.06,.38,.74), (0,1.0,0), ['herbs_b'])
def herbs(q):
    s, X, k_ = sides(q); r = q.rng('Drawer labels')
    N = '當歸 黃芪 川貝 白芷 陳皮 杜仲 茯苓 紅花 甘草 麥冬 熟地 防風 桂枝 蓮子 百合 天麻 菊花 淮山 黨參 玉竹 沙參 枸杞 薏米 芡實 白朮 柴胡 薄荷 荊芥 連翹 桔梗 細辛 知母 黃連 黃柏 大棗 生薑'.split(); r.shuffle(N)
    dark, w1, w2, w3 = q.one('Drawer wood', (('#6b3a1d','#a2622f','#98592a','#b87338'),('#4a2a18','#7d4a27','#744223','#8f5a30'),('#5b2a1c','#8f4a30','#85432b','#a55c3c'),('#6a4a26','#b07f45','#a6763d','#c4955a')))
    b = R(0,0,W,H,dark); col, row = q.one('Open drawer', ((6,1),(4,3),(7,3),(5,2),(8,1))); col = 8-col if s else col
    for j in range(6):
        for c in range(9): x, y = 8+c*110, 8+j*92; b += R(x,y,104,86,[w1,w2][(j+c)%2],5)+R(x+6,y+6,92,74,w3,4)+T(N[(j*9+c*5)%36],x+52,y+45,29,'#3a1d0c','brush')+C(x+52,y+65,7,GOLD)
    zh, en = q.one('Drawer sign', (('有人','The drawer says “Occupied”.'),('休息中','The drawer says “On a break”.'),('請敲門','The drawer says “Please knock”.'),('滿座','The drawer says “Full”.')))
    x, y = 8+col*110, 8+row*92; b += R(x-4,y-6,112,90,'#1c0d06',4)+eyes(x+52,y+34,22,17,(-.4*k_,.5))+R(x-10,y+56,124,56,w3,6)+T(zh,x+52,y+94,30,'#3a1d0c','brush')
    p, g = someone(q, 'Shopkeeper'); R0 = Body(p['kind']).R
    doc = pose(p, yaw=26*k_, pitch=-4, brow=-.03, wear=dict(top=q.one('Top', TOPS), low='#3a3d46', apron=q.one('Apron', (None,'#e4dccb',None))), on_head=glasses(R0,26*k_,-4) if g else '')
    kitty = a_cat(q, q.one('Cat’s pose', ('sit','loaf')), (-.8,.1))
    pan = P('M154 -6 L154 -240','none','#b3282c',5)+P('M0 0 L330 -12','none','#6d4524',9)+C(0,0,7,GOLD)+P('M60 -2 L60 62','none','#2a2320',3)+R(44,62,32,44,GOLD,6)+P('M300 -10 L220 118 M300 -10 L380 118','none','#2a2320',3)+P('M200 118 Q300 176 400 118Z','#d9a63c')+G(300,124,.92,0,kitty)
    zh, en2 = q.one('Joke', ((('加多','一兩肉？'),'“Add an ounce of meat?”'),(('呢隻','兩斤三！'),'“This one: two catties three!”'),(('隻貓','補唔補㗎？'),'“Is cat good for the blood?”'),(('要唔要','切片？'),'“Shall I slice it?”'),(('佢話佢','冇食過嘢'),'“He says he hasn’t eaten a thing.”')))
    m = G(X(494),208,1,0,cut(pan),flip=s)+G(*stand(X(290),324,1.25,p),cut(doc))+bubble(X(560),128,zh,29,(-130*k_,66))+cut(R(-20,462,1040,130,'#7c3f1c'),R(-20,462,1040,15,'#a65b2c'))
    juice = q.one('Jar liquid', ('#efd99ae6','#f0cf86e6','#f3e3b8e6'))
    def big(x, k): return cut(R(x-78,322,156,246,juice,20),R(x-84,300,168,30,'#b3282c',8),f'<clipPath id="jar{x}"><rect x="{x-74}" y="326" width="148" height="238" rx="17"/></clipPath><g clip-path="url(#jar{x})">'+G(x,452,1.16,round(q.rng(f'root{k}').uniform(-6,6)),ginseng(q.rng(f'Ginseng {k}')))+'</g>',R(x-62,350,12,180,'#ffffff90',6))
    z1, e1 = q.one('Notice', ((('專醫 懶病','星期一特效'),'Card: “Cures laziness. Works best on Mondays.”'),(('良藥苦口','送話梅一粒'),'Card: “Good medicine is bitter. Free plum with every dose.”'),(('早睡早起','唔使幫襯'),'Card: “Sleep early and you won’t need us.”'),(('失戀湯料','煲三個鐘'),'Card: “Soup for broken hearts. Simmer three hours.”'))); q.say(en2, en, e1)
    jar2 = q.one('Second jar', (884,706)); f = big(X(118),0)+big(X(jar2),1)+card(X(640 if jar2 == 884 else 412),506,z1,31,'#fff3cf',RED,-2,'brush')
    c1, c2 = q.one('Trim', (('#7a1c1c',GOLD),('#1f4a3c',GOLD),('#3a2418','#e2483d')))
    return b, m, f+R(-10,0,1020,40,c1)+''.join(G(60+i*126,40,1,0,P('M-46 0 L46 0 L0 34Z',c2)) for i in range(8))

def chop_block(x): return cut(G(x,384,1.15,174,R(-7,-14,14,44,'#5c3a22',5),R(-22,-88,58,76,'#b9c3c9',5),R(-22,-88,9,76,'#e6ecef',4)),E(x,440,60,13,'#d9b07c'),R(x-60,440,120,34,'#b98a55',4))
def roast_cook(yaw, p=None, glass=False, top='#f7f7f2', apron='#a39c8c', hands=False, shade=False, sweat=True):
    """A plain top and an apron, after the photos staff_roast and staff_roast_b. No tall hat: no photo of a street shop shows one."""
    p = p or dict(who='cook_a', kind='man', hair='crew', tint='black'); k = 1 if yaw <= 0 else -1; steel = '#b9c3c9'
    blade = lambda x, y, r=0: G(x,y,1,r,R(-7,-14,14,44,'#5c3a22',5),R(-22,-88,58,76,steel,5),R(-22,-88,9,76,'#e6ecef',4),C(26,-78,5,'#e6f0ec'))
    h = [(-96*k,-262),(100*k,-160)]
    return pose(p, yaw=yaw, pitch=-8, eyes='wide', brow=.05, wear=dict(top=top, low='#3a3d46', apron=apron), hands=h if hands else (), held=blade(h[1][0], h[1][1], 8*k) if hands else '',
        on_head=(glasses(Body(p['kind']).R, yaw, -8) if glass else '')+(drop(44*k,-58) if sweat else ''), shade=shade)
@window('roast', '燒臘', 'Roast meat', 'The cook counts one goose too many. The extra one is a squawking rubber duck.', '#cfe0dc', (.06,.34,.70), (.8,2.2,0), ['rail','char_siu'])
def roast(q):
    s, X, k = sides(q); t1, t2, t3 = q.one('Tiles', (('#e6f0ec','#f8fcfa','#eef6f3'),('#e8e4da','#fbf8f0','#f3eee2'),('#dbe6ef','#f4f9fc','#e8f0f6')))
    b = R(0,0,W,H,t1)+''.join(R(x*62+2,y*42+2,58,38,[t2,t3][(x+y)%2],3) for x in range(17) for y in range(14)); r = q.rng('Prices'); base = r.choice((0,2,4,6))
    menu = [f'{n} ${c+base}' for n, c in (('燒鵝飯',56),('叉燒飯',44),('油雞飯',42),('切雞飯',42),('雙拼飯',52),('燒肉飯',46),('例湯',10))]; r.shuffle(menu); m1, m2 = q.one('Menu colours', ((RED,'#1f7f58'),(RED,RED),('#1f7f58','#1f7f58'),(RED,'#c9822a')))
    for i, t in enumerate(menu[:6]): b += R(26+i*160,18,148,60,[m1,m2][i%2],5)+T(t,100+i*160,58,25,'#fff')
    p, g = someone(q, 'Cook', ('man','woman','older_man'))
    b += G(*stand(X(770),320,1.2,p),roast_cook(-38*k, p, g, q.one('Top', ('#f7f7f2','#e3e8ea','#cdd6dc','#d9d2c4')), q.one('Apron', ('#a39c8c','#4a4f5a','#7f776a'))))
    zh, en = q.one('Joke', ((('七…八…','點解多咗隻？'),'Cook: “Seven… eight… why is there one extra?”'),(('我聽朝先','掛咗七隻…'),'Cook: “I hung seven this morning…”'),(('呢隻做乜','黃晒？'),'Cook: “Why has this one gone yellow?”'),(('邊隻','叫緊？'),'Cook: “Which one is squeaking?”'),(('呢隻燒極','都唔熟'),'Cook: “This one just won’t cook.”')))
    b += bubble(X(622),150,zh,27,(104*k,78),True)
    z2, e2 = q.one('Duck’s card', ((('我都係','燒鵝。'),'Duck’s card: “I am also a roast goose.”'),(('扮緊嘢','勿擾'),'Duck’s card: “In disguise. Do not disturb.”'),(('非賣品','（真）'),'Duck’s card: “Not for sale. Really.”'),(('一㩒就嘈','唔好試'),'Duck’s card: “Squeaks when pressed. Don’t.”'))); q.say(en, e2)
    gx = q.num('Duck’s place', 362, 392); m = G(X(gx),262,1.1,q.num('Duck’s tilt',-4,4),cut(hook(-206,-150)+rubber_duck()))+card(X(gx+166),352,z2,30,'#fff7d6',RED,5,'brush')
    box = q.one('Lunch boxes', ('#e2483d','#1f7f58','#f7c948','#2f6fb0')); miss = 0 if s else 4; n = q.one('Number of boxes', (3,4,2)); meats = q.rng('In the boxes')
    m += cut(R(-20,470,1040,120,'#b9c2c8'),R(-20,470,1040,14,'#e9eef0'))+''.join(cut(R(70+i*180,424,130,50,box,6),P(f'M{78+i*180} 430 Q{135+i*180} 396 {192+i*180} 430Z','#fff'),R(84+i*180,414,44,15,meats.choice(('#a5301b','#b5461d')),4),R(132+i*180,412,44,15,meats.choice(('#d9a03c','#e9b64a')),4),r=3) for i in [j for j in range(5) if j != miss][:n])+chop_block(X(888))
    hang = ['goose','goose','goose','pork','chicken']; r = q.rng('Order on the rail'); r.shuffle(hang); hang.insert(3 if not s else 3, 'char siu'); f = R(-10,16,1020,16,'#aeb7bd')
    for x, k2 in zip((52,150,250,486,893,972), hang):
        d = {'goose':goose,'chicken':lambda: goose('#e9b64a','#fbe08e'),'char siu':lambda: char_siu(q.rng('Char siu'), 3),'pork':lambda: siu_yuk(q.rng('Roast pork'))}[k2]()
        f += G(X(x+r.randint(-5,5)),210+r.randint(-4,8),1.06,round(r.uniform(-2.5,2.5),1),cut(hook(-186,-140 if k2 in ('goose','chicken') else -124)+d))
    q.used['On the rail'] = ', '.join(hang); a, a2 = q.one('Card, left', ((['半價？冇。'],'“Half price? No.”'),(['斬料加餸'],'“Chop some extra for dinner.”'),(['睇唔好篤'],'“Look, don’t poke.”'))); c, c2 = q.one('Card, right', ((['燒肉脆過薯片'],'“Crispier than crisps.”'),(['最後三隻'],'“Last three.”'),(['唔好敲玻璃'],'“Don’t knock on the glass.”'))); q.say(a2, c2)
    return b, m, f+cut(card(150,506,a,31,RED,'#fff3c9',-2),r=3)+cut(card(842,506,c,31,GOLD,INK,2),r=3)

LOAVES = {'golden':('#dc9344','#b56a22'),'dark':('#b9672c','#8a4518'),'pale':('#ecc078','#c98f48')}
def bakery_wall(q):
    c = q.one('Wall', ('#ffe2ac','#ffd6b0','#f4e8cf','#dff0ea')); w = q.one('Shelf wood', ('#b87a42','#8f5b30','#cf9a5f')); b = R(0,0,W,H,c)+R(0,0,W,40,'#c8452c')+shelf(196,w)+shelf(350,w); r = q.rng('Breads on the shelves')
    for y in (196,350):
        for i in range(10):
            x = 54+i*100; b += r.choice((lambda: E(x,y-28,42,28,'#c8742a')+P(f'M{x-28} {y-34} L{x-16} {y-14} M{x-6} {y-42} L{x+6} {y-16} M{x+16} {y-40} L{x+28} {y-20}','none','#f0b765',6),
                lambda: C(x,y-32,32,'#f3cf86')+P(f'M{x} {y-32} m-20 0 a20 20 0 1 1 20 20 a12 12 0 1 1 -8 -20','none','#b5622a',7), lambda: R(x-40,y-46,80,46,'#d58a3a',14)+P(f'M{x-26} {y-34} L{x+26} {y-34}','none','#efb466',7), lambda: E(x,y-24,44,24,'#e0a04a')+E(x,y-34,26,9,'#fff6dc')))()
    return b
@window('bakery', '餅店', 'Bakery', 'One loaf on the tray has ears. The baker fell asleep waiting for the oven.', '#e0a458', (.06,.32,.66), (0,.7,0), ['bakery_a'])
def bakery(q):
    s, X, k = sides(q); b = bakery_wall(q); p, g = someone(q, 'Baker', ('woman','man','older_man','older_woman')); R0 = Body(p['kind']).R
    baker = pose(p, yaw=-14*k, pitch=14, eyes='shut', wear=dict(top=q.one('Top', ('#2f3036','#f4f1ea',*TOPS[:5])), low='#3b4a63', apron=q.one('Apron', ('#c9a878','#b08a5e','#dcc7a4'))), tilt=-12*k, on_head=(glasses(R0,-14*k,14) if g else '')+E(20*k,34,8,11,'#bfe6f7'))
    b += G(*stand(X(800),282,1.22,p,-5*k),baker)+T('Z',X(896),170,54,'#5a6fb0','en')+T('z',X(938),126,40,'#5a6fb0','en')+T('z',X(968),94,28,'#5a6fb0','en')
    m = cut(R(-20,430,1040,150,'#d99a55'),R(-20,430,1040,16,'#f0bb7a')); crust, slash = LOAVES[q.one('Loaf', tuple(LOAVES))]
    def loaf(x): return cut(P(f'M{x-86} 432 L{x-86} 372 Q{x-104} 322 {x-60} 322 L{x+60} 322 Q{x+104} 322 {x+86} 372 L{x+86} 432Z',mix(crust,'#a85a1a',.25)),P(f'M{x-64} 340 Q{x} 328 {x+64} 340','none','#efb466',10))
    cx = q.one('Cat’s place', (545,558,572)); m += loaf(X(130))+(loaf(X(330)) if q.one('Second loaf', (False,True,False)) else '')+G(X(cx),434,1.4,0,cut(cat(crust,'loaf',(0,0),slash,q.one('How sleepy the cat is', (.55,.3,.75)),mix(crust,'#ffffff',.55))))
    zh, en = q.one('Joke', ((['貓包 · 非賣品'],'“Cat loaf: not for sale.”'),(['今日出爐：貓'],'“Fresh today: cat.”'),(['方包（有尾）'],'“White loaf, with tail.”'),(['試食？問貓'],'“Free taste? Ask the cat.”'),(['唔好㩒，會喵'],'“Don’t squeeze. It meows.”'))); m += cut(card(X(cx+14),482,zh,32,'#fff7d6',RED),r=3)
    rows = q.one('Pile of buns', ((4,3,2),(4,3),(4,3,2,1))); x0 = X(118) if not s else 632; f = cut(''.join(bun(x0+j*42+i*84,532-j*44,1.06) for j, cnt in enumerate(rows) for i in range(cnt)))
    n = q.one('Egg tarts', (8,7,4,6)); f += cut(''.join(tart((48 if s else 726)+(i%4)*80,536-(i//4)*36,1.08) for i in range(n)))
    z1, e1 = q.one('Bun card', ((['菠蘿包','（冇菠蘿）'],'“Pineapple bun (no pineapple).”'),(['菠蘿包','問都唔好問'],'“Pineapple bun. Don’t ask.”'),(['雞尾包','冇雞冇尾'],'“Cocktail bun: no chicken, no tail.”'))); price = q.rng('Prices').choice((8,9,10)); z2, e2 = q.one('Tart card', (('熱過個天氣','“Egg tarts, hotter than the weather.”'),('仲辣過你','“Egg tarts, hotter than you.”'),('手快有手慢冇','“Egg tarts. Be quick.”'))); q.say(en, e1, e2)
    f += cut(card(X(276),370,z1,29,'#fff',RED,-3),r=3)+cut(card(X(842),446,[f'蛋撻 ${price}',z2],27,GOLD,INK,2),r=3); c = q.one('Awning', (RED,'#1f7f58','#2f6fb0','#c9822a'))
    return b, m, f+R(-10,0,1020,30,'#fff')+''.join(P(f'M{i*100-10} 26 Q{i*100+40} 78 {i*100+90} 26Z',[c,'#fff'][i%2]) for i in range(11))

@window('laundry', '洗衣店', 'Laundry', 'He is waiting for his only trousers. They hang right in front of him. A duck is in the wash.', '#8fb9cc', (.06,.40,.76), (1.4,0,0), ['laundry_a'])
def laundry(q):
    s, X, k = sides(q); b = R(0,0,W,H,q.one('Wall', ('#cfe8f2','#d6ecdf','#ece6d6','#dcdff0')))+R(0,0,W,70,q.one('Top board', ('#2a6fb5','#1f7f78','#b3282c')))
    duck = E(0,12,30,19,'#ffd32e')+C(14,-10,17,'#ffd32e')+P('M28 -12 L44 -6 L28 -1Z','#ff8a1f')+C(18,-14,4,INK); sock = P('M-10 -30 L10 -30 L10 4 L30 18 Q32 30 16 30 L-8 20Z','#e2483d')+P('M-10 -22 L10 -22','none','#fff',6)
    swirl = lambda c: P('M-28 0 Q-14 -30 14 -20 Q34 -4 14 16 Q-8 30 -24 12','none',c,14); r = q.rng('Washing machines'); d = r.choice([(0,j) for j in range(6) if j not in ((3,) if not s else (2,))]); so = (1, r.choice((0,5)))
    q.used['Duck’s machine'] = d[1]+1
    for j in range(2):
        for c in range(6): b += washer(14+c*165,92+j*216,148,ins=duck if (j,c) == d else sock if (j,c) == so else swirl(r.choice(['#ef6b5a','#fff','#f7c948','#9b7fd0','#6bb36a'])),glow=r.choice(('#7fc6e8','#8fd0ee','#74b8dc')))
    p, g = someone(q, 'Customer', ('man','older_man')); B = Body(p['kind']); t = B.top; sk = skin(p['who']); ink = q.one('Colour of his pants', (RED,'#2a62b5','#1f7f58','#7a4fa0')); spots = ((-46,.41),(-14,.36),(20,.42),(50,.36),(-36,.30),(8,.29),(40,.28))
    heart = lambda x, y: P(f'M{x} {y} q-9 -13 -14 -3 q0 9 14 17 q14 -8 14 -17 q-5 -10 -14 3Z', ink); u = q.one('Pattern of his pants', ('hearts','spots','stripes','fish'))
    pat = {'hearts':lambda: ''.join(heart(x,-t*y) for x,y in spots),'spots':lambda: ''.join(C(x,round(-t*y),7,ink) for x,y in spots),'stripes':lambda: ''.join(P(f'M{x} {-t*.44:.0f} L{x*1.12:.0f} {-t*.27:.0f}','none',ink,5) for x in range(-54,55,18)),'fish':lambda: ''.join(E(x,round(-t*y),10,6,ink)+P(f'M{x+8} {-t*y:.0f} l9 -6 l0 12Z',ink) for x,y in spots)}[u]()
    man = pose(p, yaw=26*k, pitch=-14, brow=.02, wear=dict(top=q.one('Shirt', ('#f0a64a','#8ec07c','#7fb0d8','#e08a8a','#f3e3b8')), low='#ffffff', shoe='#2b2b33', bands=[(.06,.15,'#ffffff'),(.10,.12,RED),(.15,.25,sk)], extra=pat), on_head=glasses(B.R,26*k,-14) if g else '')
    zn, en = q.one('Headline', (('長褲失蹤','Headline: “Trousers missing”.'),('襪子越獄','Headline: “Sock escapes”.'),('鴨仔入水','Headline: “Duck enters water”.'),('皺褶上升','Headline: “Creases rising”.')))
    paper = P('M-104 -118 L0 -108 L104 -118 L104 -16 L0 -6 L-104 -16Z','#f4f1e6')+P('M0 -108 L0 -6','none','#c9c4b2',4)+T('號外',-52,-76,31,INK)+T(zn,50,-78,23,RED)+''.join(P(f'M{x} {y} L{x+72} {y}','none','#b9b4a4',4) for x in (-88,16) for y in (-58,-44,-30))
    zh, e1 = q.one('Joke', ((['等緊條褲'],'“Waiting for my trousers.”'),(['洗埋條褲','先發現…'],'“I only noticed after I washed them…”'),(['我淨係得','一條褲'],'“I own one pair.”'),(['唔好望'],'“Don’t look.”'),(['點解','咁大風？'],'“Is there a draught in here?”')))
    mx = X(372); m = G(mx,548,1.1,0,cut(man+G(0,-92,1,0,paper)))+bubble(mx+236*k,338,zh,30,(-120*k,-74))+G(X(84),560,1,0,cut(a_cat(q,'sit',(.8*k,-.6))))
    tc = q.one('Trousers', ('#3d4f7a','#7a5a3a','#4a4d55','#5f6f4a')); no = q.rng('Ticket').randint(12,98)
    f = R(-10,18,1020,13,'#9aa4ab'); tro = P('M0 -84 Q14 -100 2 -106 Q-12 -106 -10 -94','none','#8c959c',5)+P('M-52 -78 L52 -78 L64 150 L14 150 L0 -14 L-14 150 L-64 150Z',tc)+R(-52,-78,104,15,'#22283c')+R(20,-50,68,40,'#fff7d6',4)+T(f'{no}號',54,-21,25,RED)
    cols = [('#fff','#d5deea'),('#f6a5b5','#e07f95'),('#9fd0f0','#6fa9d0'),('#ffe08a','#e0b84a'),('#b9e0b0','#86bd7a'),('#d8c6ec','#ab93c8')]; r = q.rng('Shirts on the rail'); r.shuffle(cols); seat = 2 if not s else 4
    for i in range(7):
        x = 78+i*142
        if i == 3: f += G(x,128,.95,r.uniform(-2,2),cut(tro))
        elif i != seat: f += G(x,128,.84,round(r.uniform(-2.5,2.5),1),cut(shirt(*cols[(i*2)%6])))
    bag = lambda x,y,c: cut(P(f'M{x-76} {y} Q{x-92} {y-84} {x-20} {y-96} L{x-14} {y-118} L{x+16} {y-118} L{x+20} {y-96} Q{x+92} {y-84} {x+76} {y}Z',c)+P(f'M{x-20} {y-96} L{x+20} {y-96}','none','#fff',7)+R(x-26,y-66,52,30,'#fff',4))
    bc = ['#4a86c8','#d85a5a','#5aa9a0','#c98a3a','#8a6fb0']; q.rng('Laundry bags').shuffle(bc); num = q.rng('Lost socks').randint(31,289)
    z2, e2 = q.one('Card', ((['失襪招領',f'已有 {num} 隻左腳'],f'Card: “Lost socks: {num} left feet so far.”'),(['洗極都唔白？','係天氣問題'],'Card: “Still not white? Blame the weather.”'),(['即日取衫','唔係今日'],'Card: “Same-day service. Not today.”'),(['縮水免費'],'Card: “Shrinking is free.”'))); q.say(e1, en, e2)
    return b, m, f+bag(X(730),580,bc[0])+bag(X(900),580,bc[1])+(bag(X(816),486,bc[2]) if q.one('Third bag', (True,True,False)) else '')+cut(card(X(272),520,z2,27,'#fff',"#2a6fb5",-2),r=3)

@window('clocks', '鐘錶', 'Clocks and watches', 'Every clock tells a different truth. The repairer’s eyepiece follows you.', '#6a4a34', (.06,.36,.70), (1.8,0,0), ['clocks_b'])
def clocks(q):
    s, X, k = sides(q); b = R(0,0,W,H,q.one('Wall', ('#e8d3a8','#cfdcc8','#d9cfe0','#e6c9b4')))+''.join(R(x*50,0,25,H,'#ffffff30') for x in range(20))
    L = [('香港',10,8,'Hong Kong'),('倫敦',2,8,'London'),('老闆',5,59,'the boss'),('老婆',10,10,'the wife'),('「就到」',11,38,'“almost there”'),('巴士',10,13,'the bus'),('東京',11,20,'Tokyo'),('紐約',9,20,'New York'),('放工',5,58,'home time'),('「五分鐘」',10,45,'“five minutes”'),('上堂',8,30,'school'),('宵夜',11,55,'midnight snack'),('打卡',9,1,'clocking in'),('隔籬舖',4,33,'the shop next door')]; r = q.rng('Clock labels'); r.shuffle(L)
    rims = ['#8a5327','#b3282c','#2d6a62','#37548c']; r.shuffle(rims)
    for i, (t,h,mn,_) in enumerate(L[:6]): x, y = 92+i*163, 122 if i%2 == 0 else 176; b += clock(x,y,64,h,mn,rim=rims[i%4])+card(x,y+100,[t],25,'#fff7d6',INK)
    for i in range(4): x = 120+i*250; b += R(x-46,356,92,150,'#7c4524',8)+P(f'M{x-58} 360 L{x} 306 L{x+58} 360Z','#5c3018')+clock(x,398,29,(3+i*2+r.randrange(3))%12,(10+i*13+r.randrange(9))%60)+C(x,476,14,GOLD)+P(f'M{x} 430 L{x} 470','none',GOLD,4)
    bx = 120+(0 if s else 3)*250; b += R(bx-24,318,48,30,'#2a1408',4)+E(bx+6,326,19,16,'#ffd32e')+C(bx+4,320,4,INK)+P(f'M{bx+22} 324 L{bx+44} 330 L{bx+22} 334Z','#ff8a1f')
    p, _ = someone(q, 'Repairer'); fr = Body(p['kind']).R; e_ = 1 if q.one('Eyepiece on', ('left eye','right eye')) == 'right eye' else -1; ex, ey = at(.36*e_,-.03,fr,-10,20)
    fix = pose(p, yaw=-10, pitch=20, brow=.02, wear=dict(top=q.one('Top', TOPS), low='#33363f'), on_head=C(ex,ey,31,'#22252b')+C(ex,ey,24,'#dff2f6')+E(ex,ey+1,13,17,EYE)+C(ex+5,ey-6,4.5,'#fff'))
    zh, en = q.one('Joke', ((['遲到專用錶','快十分鐘'],'Card: “Watch for late people: ten minutes fast.”'),(['修錶','唔修人生'],'Card: “We fix watches, not lives.”'),(['時間就係金錢','本店只收金錢'],'Card: “Time is money. We only take money.”'),(['等一陣','（按本店鐘）'],'Card: “Back in a minute, by our clocks.”'),(['防水錶','唔防遲到'],'Card: “Waterproof. Not lateness-proof.”'))); q.say('Clock labels: '+', '.join(x[3] for x in L[:6])+'.', en)
    m = G(*stand(500,300,1.36,p),cut(fix))+cut(R(-20,472,1040,120,'#7c4524'),R(-20,472,1040,15,'#a56236'))+cut(P('M462 476 L474 450 L526 450 L538 476Z','#b3282c')+R(489,398,22,70,'#5c3018',5)+clock(500,432,23,10,10,'#fff',GOLD))+cut(card(X(250),420,zh,33,RED,'#fff3c9',-4*k),r=3)
    metal = q.one('Metal', ((GOLD,'#c9a03a'),('#c3ccd2','#9aa4ab'),('#d99a6a','#b5764a'))); f = ''
    def pw(x,y,r,h,mn): return cut(P(f'M{x} -20 L{x} {y-r*1.32}','none',metal[1],7)+C(x,y-r*1.28,r*.17,metal[0])+R(x-r*.1,y-r*1.22,r*.2,r*.18,metal[0])+clock(x,y,r,h,mn,'#fffdf4',metal[0]))
    r = q.rng('Pocket watches'); f = pw(X(190),r.randint(212,240),r.randint(92,108),r.randrange(12),r.randrange(60))+pw(X(850),r.randint(160,200),r.randint(68,84),r.randrange(12),r.randrange(60)); r = q.rng('Watch straps')
    for i in range(9): f += cut(R(32+i*114-13,470,26,100,r.choice(['#5c3018','#2b2b33','#9aa4ab','#7a2a2a','#2d4f3c']),6)+clock(32+i*114,508,30,r.randrange(12),r.randrange(60),rim=r.choice(['#c9a03a','#9aa4ab'])),r=3)
    return b, m, f

@window('optician', '眼鏡', 'Optician', 'The big eyes look at you wherever you stand. No moving parts: the pupils simply sit deeper than the face.', '#9fd2d6', (.06,.38,.50), (.8,0,0), ['optician_a'])
def optician(q):
    # one giant street person. The face is a wall with two holes: the big dark eyes are on the picture behind it
    X, Y, RR = 500, 262, 346; EX = 138; s, XX, k_ = sides(q); p, _ = someone(q, 'Face', ('man','woman','older_man','older_woman')); me = p['who']
    b = R(0,0,W,H,'#fff')+''.join(E(X+k*EX,Y,47,64,EYE)+C(X+k*EX+16,Y-24,14,'#fff') for k in (-1,1)); hole = ''.join(E(X+k*EX,Y,82,82,'#000') for k in (-1,1)); wall = q.one('Wall', ('#bfe6e6','#f6d5c8','#d9e4c0','#e2d7f0','#f6e6b0'))
    m = f'<mask id="holes" maskUnits="userSpaceOnUse" x="-20" y="-20" width="1040" height="600"><rect x="-20" y="-20" width="1040" height="600" fill="#fff"/>{hole}</mask><g mask="url(#holes)">'+R(-20,-20,1040,600,wall)+G(X,Y,1,0,head(RR,me,p['hair'],p['tint'],eyes='none'))+''.join(E(X+k*205,Y+136,44,30,mix(skin(me),'#dc5c4d',.4)) for k in (-1,1))+'</g>'+''.join(C(X+k*EX,Y,82,'none',f'stroke="{mix(skin(me),"#7a2f1c",.35)}" stroke-width="8"') for k in (-1,1))
    ch, en = q.one('Eye chart', ((('睇','唔到','就要入','嚟驗眼啦','仲睇得到即係你冇事'),'Eye chart: “If you can’t read this, come in for a test”, then in tiny letters “If you can, you’re fine”.'),(('大','細都','睇得到','叻過我哋','其實我哋都睇唔到呢行'),'Eye chart: “If you can read the small ones too, you beat us”, then “We can’t read this line either”.'),(('你','望住','我哋望','返住你呀','巴士走咗喇仲喺度睇'),'Eye chart: “You look at us, we look at you”, then “Your bus has gone, by the way”.')))
    col = q.one('Frame', ('#1d2a5a','#b3282c','#2b2b33','#1f7f78','#c9822a','#6b4fa0')); f = cut(specs(500,232,126,165,col,q.one('Frame thickness', (30,22,38))),P('M-10 10 L330 116 M1010 10 L670 116','none','#8c959c',5)); x = XX(104); f += cut(R(x-86,150,172,400,'#fffdf6',6)); y = 176
    for t, z in zip(ch, (76,56,42,31,18 if len(ch[4]) < 10 else 16)): y += z*1.16; f += T(t,x,y,z)
    cols = [RED,'#1f7f78','#33333c','#c9822a','#6b4fa0','#2f7fd0']; q.rng('Glasses on stands').shuffle(cols); zh, e2 = q.one('Card', ((['驗眼免費','眨眼另計'],'Card: “Eye test free. Blinking extra.”'),(['買一隻眼','送一隻眼'],'Card: “Buy one eye, get one free.”'),(['望住我','唔好望貓'],'Card: “Look at me, not at the cat next door.”'),(['睇真啲','先好買'],'Card: “Look twice before you buy.”'))); q.say(en, e2)
    for i in range(6): x = XX(262+i*132); f += cut(specs(x,512,q.one(f'Lens {i%2}', (30,26,33)),36,cols[i],9),R(x-5,520,10,60,'#8c959c'),r=3)
    return b, m, f+cut(card(XX(900),424,zh,27,RED,'#fff3c9',3),r=3)

GUESTS = ('lion','sheep','hedgehog','shaggy dog')
def guest_face(g, dye):
    """The customer, seen in the mirror."""
    cape = P('M390 412 Q396 356 500 352 Q604 356 610 412Z','#fff')
    if g == 'lion':
        o = ''.join(C(round(500+math.cos(a/16*6.283)*128),round(248+math.sin(a/16*6.283)*122),50,['#c96f1e','#a85514'][a%2]) for a in range(16))+E(500,250,108,104,'#f5b64c')+C(424,166,24,'#f5b64c')+C(576,166,24,'#f5b64c')+eyes(500,232,40,24,(0,.3))+E(500,304,44,28,'#ffe3a8')+P('M480 268 L520 268 L500 290Z','#5c2a1a')+P('M500 290 L500 304 M470 312 Q486 324 500 306 Q514 324 530 312','none',INK,6)
        return o+''.join(R(500+k*66-28,112+abs(k)*22,56,24,[dye,'#7ec8f0'][k%2],12) for k in (-2,-1,0,1,2))+cape
    if g == 'sheep': return ''.join(C(500+dx,190+dy,56,'#fdfdf8') for dx,dy in ((-88,20),(-60,-44),(0,-70),(62,-44),(90,20),(-94,84),(94,84)))+E(500,256,76,92,'#4a4244')+E(412,250,30,15,'#4a4244')+E(588,250,30,15,'#4a4244')+eyes(500,234,32,22,(0,.2))+P('M484 306 Q500 316 516 306','none','#fff',6)+cape
    if g == 'hedgehog':
        pts = ' '.join(f'{"M" if a == 0 else "L"}{500+math.cos(3.3+a/28*5.8-.1)*(170 if a%2 else 118):.0f} {250+math.sin(3.3+a/28*5.8-.1)*(160 if a%2 else 112):.0f}' for a in range(15))
        spikes = ' '.join(f'{"M" if a == 0 else "L"}{500+math.cos(math.radians(150+a*7.5))*(176 if a%2 else 126):.0f} {256+math.sin(math.radians(150+a*7.5))*(166 if a%2 else 118):.0f}' for a in range(33)); return P(spikes+'Z','#6a4a34')+E(500,268,98,92,'#efd3a6')+C(424,196,20,'#c99a68')+C(576,196,20,'#c99a68')+eyes(500,244,36,20,(0,.2))+E(500,290,17,13,'#33241c')+P('M486 318 Q500 328 514 318','none',INK,5)+cape
    return E(500,250,112,112,'#f4f1ea')+E(392,262,34,66,'#8d8f98')+E(608,262,34,66,'#8d8f98')+E(500,306,52,38,'#fffdf6')+E(500,288,22,16,INK)+P('M500 304 L500 318 M478 326 Q490 336 500 320 Q510 336 522 326','none',INK,5)+''.join(P(f'M{500+x} 138 Q{500+x*1.45:.0f} 200 {500+x*1.25:.0f} {272-abs(x)//5}','none',['#a9abb4','#c3c5cc','#8d8f98'][i%3],20) for i, x in enumerate(range(-90,91,15)))+cape
@window('salon', '理髮', 'Barber', 'Only the mirror shows who is in the chair.', '#7fa59a', (.06,.34,.68), (0,0,0), ['salon_a','salon_b'])
def salon(q):
    s, X, k = sides(q); wall, tile = q.one('Wall', (('#b9ddcf','#5aa58f'),('#f2d3cf','#d98a84'),('#cddcee','#7f9fc4'),('#efe2b8','#cfa94e'))); g = q.one('Customer', GUESTS); dye = q.one('Hair rollers', ('#f58fb0','#f7c948','#8ec07c'))
    b = R(0,0,W,H,wall)+''.join(R(x*84,380,80,180,['#fff',tile][x%2]) for x in range(13))+R(250,40,500,390,q.one('Mirror frame', ('#8a5327','#5c3018','#b3282c','#c9a03a')),18)+R(268,58,464,354,'#dff3f6',10)+P('M290 390 L470 70 L540 70 L360 390Z','#ffffff70')+guest_face(g, dye)
    pr = q.rng('Prices').choice((50,60,70)); px = X(881)
    for i, t in enumerate([f'剪髮　${pr}',f'剪少少 ${pr}','剪太多 免費',f'問老婆 ${pr+20}']): b += R(px-103,60+i*74,206,62,['#fff7d6','#ffe9a8'][i%2],5)+T(t,px,103+i*74,29,INK if i != 2 else RED)
    r = q.rng('Bottles on the shelf'); cx = X(127)
    for i in range(6): h = 90+r.randrange(3)*14; b += R(cx-103+i*36,240-h,27,h,r.choice(['#e2483d','#3f8fd0','#f7c948','#6bb36a','#b08fd0']),7)+R(cx-96+i*36,224-h,13,18,'#fff',3)
    b += R(cx-113,240,226,12,'#8a5327')
    snip = G(92,-322,1,163,G(-152,190,1,0,P('M150 -196 L214 -238 M150 -196 L222 -204','none','#8f9aa1',10)+C(142,-184,11,'none',f'stroke="{RED}" stroke-width="8"')+C(156,-176,11,'none',f'stroke="{RED}" stroke-width="8"')))   # stuck in the customer's hair: nobody has hands
    p, gl = someone(q, 'Barber'); bar = pose(p, yaw=30*k, pitch=-6, eyes='wide', brow=.06, wear=dict(top=q.one('Coat', ('#fbfbf6','#dfeae6','#e9e2ee','#f1e6d2')), low='#3a3d46', collar=q.one('Collar', ('#8fc1b0','#e2a29c','#8fa9cf')), extra=R(14,-172,30,32,'#dfe7ea',4)+R(20,-190,8,34,RED,3)), on_head=(glasses(Body(p['kind']).R,30*k,-6) if gl else '')+drop(-46*k,-40))
    seat = q.one('Chair', ('#8f2430','#2a5f8a','#2d6a4f','#3a3a42')); hc = {'lion':'#b5601a','sheep':'#fdfdf8','hedgehog':'#6a4a34','shaggy dog':'#a9abb4'}[g]
    hair = P(' '.join(f'{"M" if a == 0 else "L"}{math.cos(math.radians(140+a*8.12))*(118 if a%2 else 80):.0f} {-250+math.sin(math.radians(140+a*8.12))*(108 if a%2 else 76):.0f}' for a in range(33))+'Z',hc) if g == 'hedgehog' else ''.join(C(dx,-250+dy,42,hc) for dx,dy in ((-58,30),(-52,-24),(0,-52),(52,-24),(58,30),(0,10),(-26,24),(28,24)))
    back = snip+R(-104,-120,208,200,seat,26)+R(-60,-206,120,80,seat,20)+P('M-96 -104 Q0 -150 96 -104 L118 40 L-118 40Z','#fff')+hair+R(-124,-60,34,22,'#c3ccd2',8)+R(90,-60,34,22,'#c3ccd2',8)+R(-16,78,32,60,'#c3ccd2')
    zh, en = q.one('Joke', ((('客人…','一向咁多毛？'),'Barber: “Have you always had this much hair?”'),(('剪少少','定剪晒？'),'Barber: “A trim, or all of it?”'),(('上次邊個','剪㗎？'),'Barber: “Who cut it last time?”'),(('兩邊','剷青？'),'Barber: “Shaved at the sides?”'),(('放心','我專業㗎'),'Barber: “Relax, I’m a professional.”')))
    m = G(*stand(X(236),340,1.22,p),cut(bar))+G(X(668),590,1.0,0,cut(back),flip=s)+bubble(X(232),150,zh,27,(10,66))
    pole = lambda x: cut(R(x-34,70,68,380,'#fff',30)+f'<clipPath id="p{x}"><rect x="{x-28}" y="104" width="56" height="312"/></clipPath><g clip-path="url(#p{x})">'+''.join(P(f'M{x-60} {150+i*46} L{x+60} {90+i*46}','none',[RED,'#2a62b5'][i%2],16) for i in range(9))+'</g>'+R(x-40,58,80,44,'#c3ccd2',16)+R(x-40,416,80,44,'#c3ccd2',16))
    comb = lambda x,y,c: R(x-90,y,180,22,c,6)+''.join(R(x-86+i*12,y+18,6,34,c,2) for i in range(15)); z2, e2 = q.one('Card', ((['唔准講「隨便」'],'Card: “No saying ‘anything will do’.”'),(['剪壞唔使賠，會長返'],'Card: “If we ruin it, no refund. It grows back.”'),(['同明星一樣？加錢'],'Card: “Like the film star? That costs extra.”'),(['收工前唔剪爆炸頭'],'Card: “No afros after six.”'))); q.say(en, f'Prices: haircut ${pr}, just a trim ${pr}, too much off: free, ask your wife ${pr+20}.', e2)
    bc = ['#6bb36a','#3f8fd0','#e2483d','#c9822a']; q.rng('Bottles in front').shuffle(bc); bx = X(883)
    f = pole(X(70))+cut(comb(X(330),496,q.one('Comb', ('#e2483d','#2f6fb0','#1f7f58','#33333c'))))+cut(card(X(608),520,z2,30,'#fff7d6',RED,-1),r=3)+cut(R(bx-63,470,56,110,bc[0],8)+R(bx-49,440,28,34,'#fff',4)+R(bx+7,490,56,90,bc[1],8)+R(bx+21,462,28,30,'#fff',4))
    for i in range(3): x = (958+i*24) if not s else (20+i*24-28); f += R(x,0,9,560,'#78838a')+P(f'M{x+4} 0 '+' '.join(f'L{x+4+(24 if j%2 else 0)} {j*70}' for j in range(9)),'none','#97a2a8',5)
    return b, m, f

@window('restaurant', '酒樓', 'Seafood restaurant', 'The fish in the tank are choosing a diner.', '#2f6b62', (.06,.30,.72), (0,1.4,0), ['tank_a','tank_b','tank_c'])
def restaurant(q):
    s, X, k = sides(q); wall, trim = q.one('Dining room', (('#e9c9a0','#b3282c'),('#e6d9c0','#1f7f58'),('#d9b0a0','#7a1c1c'),('#f0dcae','#c9822a')))
    b = R(0,0,W,H,wall)+R(0,0,W,46,trim)+''.join(R(x*100+38,60,24,300,'#ffffff28') for x in range(10))+R(0,360,W,200,mix(wall,'#5a2a1a',.35)); r = q.rng('Diners'); q.used['Diners'] = 4
    lamp = q.one('Lamps', ('#e2483d','#f7c948','#fff3cf'))
    for x in (120,373,627,880): b += P(f'M{x} 46 L{x} 78','none','#6d4524',4)+E(x,100,38,27,lamp)+R(x-16,72,32,7,GOLD)+R(x-16,122,32,7,GOLD)
    for i, x in enumerate((150,350,650,850)):
        p, g = someone(q, f'Diner {i+1}'); y = 344+[0,10,6,-4][i]; b += G(*stand(x,y,.92,p),pose(p, yaw=[24,-24,24,-24][i], pitch=-4, eyes='wide', brow=.05, wear=dict(top=TOPS[r.randrange(10)]), on_head=glasses(Body(p['kind']).R,[24,-24,24,-24][i],-4) if g else ''))
    for x in (250,750): b += E(x,452,196,50,'#fffdf6')+R(x-196,452,392,110,'#f3ece0')+E(x-60,440,40,12,'#dfe9ee')+E(x+62,440,40,12,'#dfe9ee')+P(f'M{x-22} 440 Q{x-24} 410 {x} 410 Q{x+24} 410 {x+22} 440Z','#8a5327')+P(f'M{x+20} 420 L{x+34} 412','none','#8a5327',7)
    big = q.one('Big fish', ('spotted grouper','banded grouper','red grouper')); r = q.rng('Fish'); zh, en = q.one('Joke', ((('揀邊個','好呢？'),'Fish: “Which one shall we have?”'),(('左邊嗰個','幾新鮮'),'Fish: “The one on the left looks fresh.”'),(('右邊嗰個','好似好瘦'),'Fish: “The one on the right looks thin.”'),(('佢哋','游得好慢'),'Fish: “They swim so slowly.”'),(('肥嗰個','清蒸？'),'Fish: “The big one, steamed?”')), ((('佢着衫','點食？'),'Fish: “How do you eat one with clothes on?”'),(('細路嗰個','放返佢'),'Fish: “Put the small one back.”'),(('有冇得','揀第二枱？'),'Fish: “Can we choose from another table?”'),(('聽講要','即叫即撈'),'Fish: “I hear they are caught to order.”'),(('佢望住我','我唔食得落'),'Fish: “It’s looking at me. I can’t eat it.”'),(('戴眼鏡','會唔會梗？'),'Fish: “Do the glasses get stuck in your teeth?”'),(('佢哋冇鰓','真係慘'),'Fish: “No gills. Poor things.”'),(('打包','得唔得？'),'Fish: “Can we take one away?”'),(('頭先嗰個','走甩咗'),'Fish: “The last one got away.”'),(('呢批','唔係野生'),'Fish: “These ones aren’t wild.”'),(('邊個幫手','拆骨？'),'Fish: “Who takes the bones out?”')))
    m = f'<rect x="-20" y="-20" width="1040" height="600" fill="#3fa79a" fill-opacity=".20"/>'+G(X(q.num('Big fish’s place',300,372)),q.num('Big fish’s height',166,196),1.3,-4*k,cut(grouper(big,q.rng('Fish pattern'))),flip=not s)+bubble(X(640),112,zh,30,(-104*k,64))
    others = ['spotted grouper','banded grouper','red grouper','pomfret']; r.shuffle(others)
    for i, (x, y) in enumerate(((850,236),(610,268),(96,300))[:q.one('Other fish', (3,2,3))]): m += G(X(x+r.randint(-20,20)),y+r.randint(-14,14),round(r.uniform(.5,.68),2),r.randint(-8,8),cut(grouper(others[i],r),r=3),flip=r.random() < .5)
    f = R(-20,-10,1040,34,'#aeb7bd')+R(-20,20,1040,5,'#7f8a91')+R(-20,498,1040,80,'#8f9aa1')+R(-20,498,1040,10,'#c3ccd2'); r = q.rng('Bubbles'); tube = X(r.choice((60,940)))
    f += R(tube-5,20,10,450,'#e6f3f4')+''.join(C(tube+r.randint(-26,26),y,r.randint(4,12),'#ffffff66','stroke="#ffffffcc" stroke-width="3"') for y in range(60,470,24)); n = q.one('King crabs', (2,1,3)); at_ = [X(x) for x in ((180,820,500) if n != 1 else (800,))]
    for i in range(n): f += G(at_[i],486,round(r.uniform(.7,.86),2),r.randint(-5,5),cut(king_crab(r)))
    pr = q.rng('Prices').choice((328,368,398,428)); z2, e2 = q.one('Card', ((['游水海鮮',f'時價（即係 ${pr}）'],f'Card: “Live seafood, market price (that is ${pr}).”'),(['唔好餵魚','佢哋減緊肥'],'Card: “Do not feed the fish. They are on a diet.”'),(['蟹今日','心情唔好'],'Card: “The crab is in a bad mood today.”'),(['望咗五分鐘','要落單'],'Card: “After five minutes of looking, you must order.”')), ((['魚缸冇 WiFi'],'Card: “No Wi-Fi in the tank.”'),(['龍蝦請假'],'Card: “The lobster is on leave.”'),(['唔好敲玻璃','佢哋會敲返'],'Card: “Don’t knock on the glass. They knock back.”'),(['即撈即蒸','即刻後悔'],'Card: “Caught fresh, steamed fresh, regretted fresh.”'),(['生日優惠','魚唔計'],'Card: “Birthday discount. Not for fish.”'),(['訂枱請早','游水請便'],'Card: “Book early. Swim freely.”'))); q.say(en, e2)
    return b, m, f+cut(card(500,526,[' · '.join(z2)],27,RED,'#fff3c9',0),r=3)

@window('cafe', '茶餐廳', 'Hong Kong café', 'He agreed to share his table. The menu hides who sat down.', '#8fb09a', (.06,.36,.72), (0,0,0), ['cafe_a','cafe_b'])
def cafe(q):
    s, X, k = sides(q); r = q.rng('Menu on the wall'); wall = q.one('Wall', ('#f1ece0','#dfeae0','#f0e2c8','#e2e8ee')); tile = q.one('Wall tiles', ('#5aa58f','#b3564a','#4f7fae','#cfa94e'))
    b = R(0,0,W,H,wall)+''.join(R(x*50,300,48,48,[tile,mix(tile,'#ffffff',.55)][(x+y)%2],2)+R(x*50,350,48,48,[tile,mix(tile,'#ffffff',.55)][(x+y+1)%2],2) for x in range(20) for y in (0,))+R(0,398,W,170,mix(wall,'#5a4a3a',.25))
    base = r.choice((0,2,3)); M = [(n,c+base) for n,c in (('常餐',42),('快餐',48),('公仔麵',32),('奶茶',22),('鴛鴦',24),('西多士',30),('乾炒牛河',56),('菠蘿油',18),('凍檸茶',24),('焗豬扒飯',62),('沙嗲牛麵',38),('紅豆冰',30))]; r.shuffle(M); pc = q.one('Menu paper', (('#fff3b0','#f7b9c0'),('#cdeac0','#fff3b0'),('#fff','#ffd9a0')))
    for i, (n, c) in enumerate(M[:8]): x = 60+i*126; b += R(x-46,96+(i%2)*14,92,176,pc[i%2],3)+''.join(T(ch,x,96+(i%2)*14+34+j*(118/max(3,len(n))),28 if len(n) < 5 else 25,RED) for j, ch in enumerate(n))+T(f'${c}',x,96+(i%2)*14+164,25,INK)
    for x in (250,750): a = r.randint(0,60); b += R(x-4,0,8,34,'#6b7278')+''.join(G(x,44,1,0,E(round(math.cos(math.radians(a+j*120))*70),round(math.sin(math.radians(a+j*120))*9),62,9,'#8f9aa1')) for j in range(3))+E(x,44,20,13,'#5b6268')
    p, g = someone(q, 'Customer'); booth = q.one('Booth', ('#2d6a4f','#8f2430','#6d4524','#2a5f8a')); m = cut(R(X(80)-110,250,220,330,booth,26))+cut(R(X(925)-110,250,220,330,booth,26))
    m += G(*stand(X(262),288,1.12,p),cut(pose(p, yaw=34*k, pitch=2, eyes='wide', brow=.03, wear=dict(top=q.one('Top', TOPS)), on_head=glasses(Body(p['kind']).R,34*k,2) if g else '')))
    who = q.one('Who sat down', ('cat','goose','fish')); sx = X(735)
    m += G(sx,474,1.72,0,cut(a_cat(q,'sit',(-.8*k,-.1),'Stranger’s coat'))) if who == 'cat' else G(sx,470,1.72,0,cut(live_goose()),flip=s) if who == 'goose' else G(sx,470,1.95,0,cut(E(0,-62,84,70,'#cdeefa'),R(-66,-140,132,16,'#cdeefa',8),E(0,-46,72,48,'#8fd4f0'),G(4,-58,1,0,P('M34 0 Q66 -26 62 0 Q66 26 34 0Z','#ff7b2e'),E(0,0,40,27,'#ff8f3a'),eyes(-14,-8,12,12,(-1,-.2)),P('M-16 13 Q-9 6 -2 13','none',INK,4))),flip=s)
    zh, en = q.one('Joke', ((('搭枱可以','唔好搭我個包'),'“Share the table, fine. Not my bun.”'),(('你都','飲凍檸茶？'),'“Iced lemon tea for you too?”'),(('呢個位…','有冇人？'),'“Is this seat… taken?”'),(('你食咗','飯未？'),'“Have you eaten yet?”'),(('埋單','邊個俾？'),'“So who is paying?”')))
    m += bubble(X(420),134,zh,28,(-104*k,70))+cut(R(-20,466,1040,120,'#e9eef0'),R(-20,466,1040,13,'#aeb7bd'))
    # the menu stands on the front board, right in front of the stranger
    mx = X(q.num('Menu’s place',712,752)); mc = q.one('Menu card', (RED,'#1f7f58','#2a5f8a')); f = cut(P(f'M{mx-106} 546 L{mx-101} 238 L{mx} 250 L{mx+101} 238 L{mx+106} 546 L{mx} 558Z',mc),P(f'M{mx} 250 L{mx} 558','none','#00000040',5))+T('餐牌',mx-51,322,40,'#fff3c9')+T('今日',mx+51,304,32,'#fff3c9')+T('推介',mx+51,342,32,'#fff3c9')
    pick = r.sample(M,3); f += ''.join(T(n,mx-52,376+i*50,23,'#fff')+T(f'${c}',mx+51,386+i*50,25,'#fff') for i,(n,c) in enumerate(pick))
    def cup(x,c): return cut(E(x,540,66,13,'#fffdf6')+P(f'M{x-42} 470 Q{x-38} 534 {x-18} 536 L{x+18} 536 Q{x+38} 534 {x+42} 470Z','#fffdf6')+P(f'M{x+40} 484 Q{x+68} 486 {x+34} 516','none','#fffdf6',9)+E(x,471,41,10,c)+P(f'M{x-37} 490 L{x+37} 490','none',RED,4))
    def ice(x): return cut(P(f'M{x-38} 398 L{x+38} 398 L{x+29} 552 L{x-29} 552Z','#e7a24ae6')+R(x-26,414,22,22,'#fff6e0b0',4)+R(x+2,430,22,22,'#fff6e0b0',4)+C(x-6,474,20,'#f7e06a')+C(x-6,474,13,'#fbf0a8')+P(f'M{x+14} 540 L{x+26} 350','none','#e2483d',8))
    A = dict(zip(('milk tea','iced lemon tea','coffee'), (lambda x: cup(x,'#c08a56'), ice, lambda x: cup(x,'#4a2a18')))); d1 = q.one('Drink', tuple(A)); f += A[d1](X(120))
    f += cut(E(X(310),548,84,14,'#fffdf6'))+cut({'pineapple bun':lambda: bun(X(310),522,1.25),'egg tart':lambda: tart(X(278),520,1.0)+tart(X(346),520,1.0),'French toast':lambda: R(X(310)-46,494,92,46,'#d99a3c',8)+R(X(310)-46,494,92,12,'#f0bf66',6)+R(X(310)-15,482,30,16,'#fff3a0',3)}[q.one('Snack', ('pineapple bun','egg tart','French toast'))]())
    z2, e2 = q.one('Card', ((['繁忙時間','請食快啲'],'Card: “Busy hours. Please eat faster.”'),(['走冰慳三蚊','走人慳晒'],'Card: “No ice, save $3. No visit, save it all.”'),(['唔好問 WiFi','傾下偈啦'],'Card: “Don’t ask for Wi-Fi. Talk to each other.”'),(['水杯係','俾你洗筷子㗎'],'Card: “The hot water is for rinsing your chopsticks.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(500),500,z2,26,GOLD,INK,-2),r=3)

@window('noodle', '粥麵', 'Noodle shop', 'One bowl, one noodle. It starts in the pot at the back and has not ended yet.', '#c9d9cf', (.06,.34,.70), (0,.8,0), ['noodle_a','noodle_b','noodle_c'])
def noodle(q):
    s, X, k = sides(q); r = q.rng('Menu on the wall'); band = q.one('Tiles below', ('#f2c84b','#e58f4a','#8ec0a0','#e6a3a0')); NC, ND = q.one('Noodle', (('#f6d66a','#d3a832'),('#f8ecc4','#cdb884'),('#eec04e','#bf8c26')))
    line = lambda d, w=11: P(d,'none',ND,w+5)+P(d,'none',NC,w)
    b = R(0,0,W,H,'#eef2ee')+''.join(R(x*64+2,y*64+2,60,60,'#fbfdfb',2) for x in range(16) for y in range(5))+R(0,322,W,14,mix(band,'#5a2a1a',.3))+''.join(R(x*64+2,338+y*64,60,60,band,2) for x in range(16) for y in range(4))
    fx = X(500); b += C(fx,118,74,'none','stroke="#8f9aa1" stroke-width="6"')+C(fx,118,50,'none','stroke="#b9c3c9" stroke-width="4"')+''.join(G(fx,118,1,a+r.randint(0,40),E(0,-32,17,32,'#5a9fc0')) for a in (0,120,240))+C(fx,118,14,'#5b6268')+R(fx-6,192,12,40,'#8f9aa1')
    base = r.choice((0,2,4)); M = [(n,c+base) for n,c in (('雲吞麵',38),('牛腩麵',48),('魚蛋粉',36),('淨麵',26),('炸醬麵',42),('水餃麵',42),('及第粥',40),('艇仔粥',40),('炸兩',24))]; r.shuffle(M); pc = q.one('Menu paper', ('#f4a8bc','#fff3b0','#bfe3c8','#cfe2f2'))
    for i, (n, c) in enumerate(M[:4]): x = X(96+i*88 if i < 3 else 640); b += R(x-38,44+(i%2)*10,76,212,pc,3)+''.join(T(ch,x,86+(i%2)*10+j*42,32,RED) for j, ch in enumerate(n))+T(f'${c}',x,236+(i%2)*10,24,INK)
    p, g = someone(q, 'Cook'); b += G(*stand(X(815),250,1.12,p),pose(p, yaw=-28*k, pitch=6, brow=.04, eyes='wide', wear=dict(top=q.one('Cook’s top', ('#f4f4ef','#cdd6dc','#e4e0d4')), low='#3a3d46', apron=q.one('Apron', ('#4a4f5a','#a39c8c','#2f5f78'))), on_head=glasses(Body(p['kind']).R,-28*k,6) if g else ''))
    b += R(X(780)-170,452,340,130,'#c3ccd2')+E(X(735),410,96,20,'#7f8a91')+P(f'M{X(735)-96} 410 L{X(735)-88} 492 L{X(735)+88} 492 L{X(735)+96} 410Z','#aeb7bd')+E(X(735),410,84,15,'#f3e6c0')
    # the noodle only lies, droops or hangs (owner, 25 December 2026): over the rim of the pot, along the counter in loose loops, into the bowl. The customer sucks up the end
    b += line(f'M{X(700)} 412 Q{X(642)} 396 {X(638)} 440 L{X(634)} 474')
    c, g2 = someone(q, 'Customer', ('man','woman','older_man','older_woman','child')); m = G(*stand(X(330),300,1.24,c),cut(pose(c, yaw=20*k, pitch=8, eyes=q.one('Customer’s eyes', ('wide','happy')), brow=.05, wear=dict(top=q.one('Customer’s top', TOPS)), on_head=glasses(Body(c['kind']).R,20*k,8) if g2 else '')))
    m += cut(R(-20,466,1040,120,'#d9c9a8'),R(-20,466,1040,14,'#f0e4c8'))+(lambda a: cut(line(f'M{X(330)+a[0]*1.24:.0f} {300+a[1]*1.24:.0f} Q{X(336)+a[0]*1.24:.0f} 420 {X(346)} 500'),r=3))(at(0,-.44,Body(c['kind']).R,20*k,8))
    zh, en = q.one('Joke', ((('仲未','食完？'),'“Not finished yet?”'),(('我由尋日','食到而家'),'“I started yesterday.”'),(('條麵','有冇尾㗎？'),'“Does this noodle have an end?”'),(('咬唔咬得','斷㗎？'),'“Am I allowed to bite it?”'),(('仲有','幾多米？'),'“How many metres to go?”'))); m += bubble(X(560),170,zh,30,(-116*k,76))
    y0 = r.randint(-4,6); m += line(f'M{X(634)} 466 C{X(630)} {500+y0} {X(800)} {486+y0} {X(792)} {512+y0} C{X(780)} {540+y0} {X(560)} {488+y0} {X(556)} {518+y0} C{X(556)} {546+y0} {X(700)} {520+y0} {X(690)} {544+y0} C{X(670)} {566+y0} {X(540)} {548+y0} {X(400)} 530')
    bowl = q.one('Bowl', ('#d22b2b','#1f7f58','#2a62b5','#f3efe6')); bx = X(340); f = cut(E(bx,474,128,24,'#f6e3b0')+''.join(P(f'M{bx-90+i*30} {476+(i%3)*4} q14 -14 28 0','none',[NC,ND][i%2],9) for i in range(6))+E(bx-50,470,26,15,'#f8eedd')+E(bx-12,480,25,14,'#f3e2c8')+P(f'M{bx+40} 468 q18 -10 34 4','none','#4c8a3c',9)+P(f'M{bx-130} 474 Q{bx-120} 566 {bx-50} 572 L{bx+50} 572 Q{bx+120} 566 {bx+130} 474 Q{bx} 512 {bx-130} 474Z',bowl)+P(f'M{bx-112} 510 Q{bx} 546 {bx+112} 510','none','#ffffff' if bowl != '#f3efe6' else RED,6))
    f += cut(''.join(P(f'M{X(110+i*14)} {380+i%2*8} L{X(104+i*17)} 500','none','#8a5327',7) for i in range(5))+R(X(138)-48,468,96,110,'#c9a878',8)+P(f'M{X(138)-48} 498 L{X(138)+48} 498','none','#8a5327',5)); n2 = r.randint(18,96)
    z2, e2 = q.one('Card', ((['一條麵 $38','（真係一條）'],'Card: “One noodle, $38. Really one.”'),(['加麵免費','加長另計'],'Card: “Extra noodles free. Extra length costs.”'),([f'最長紀錄','{} 米'.format(n2)],f'Card: “Longest so far: {n2} metres.”'),(['唔好拉','後面有人'],'Card: “Don’t pull. There is someone at the other end.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(846),508,z2,28,RED,'#fff3c9',-2),r=3)

@window('bar', '酒吧', 'Bar', 'Four regulars at the bar. One of them turns round.', '#3a2030', (.06,.34,.70), (0,0,0), ['bar_a','bar_b'])
def bar(q):
    s, X, k = sides(q); r = q.rng('Bottles'); wood, glow = q.one('Light', (('#4a2320','#ffb25a'),('#2c2440','#ff7fae'),('#20343c','#6fe0d8'),('#3a2a18','#ffd36a')))
    b = R(0,0,W,H,wood)+''.join(R(40,y-104,920,108,mix(wood,glow,.42),6)+R(40,y,920,10,mix(glow,'#ffffff',.3)) for y in (150,280)); shades = ['#2f6b46','#7a3a1c','#c9822a','#e6d9b0','#3f6fa0','#a5302c','#d8e6e6']
    for y in (150,280):
        x = 62
        while x < 930:
            w = r.randint(24,36); h = r.randint(60,92); c = r.choice(shades); b += R(x,y-h*.7,w,h*.7,c,6)+R(x+w/2-6,y-h,12,h*.4,c,3)+R(x+3,y-h*.45,w-6,h*.22,'#fff3cf',2); x += w+r.randint(8,18)
    p, g = someone(q, 'Bartender', ('man','woman')); b += G(*stand(500,232,1.14,p),pose(p, yaw=-16*k, pitch=2, brow=.05, eyes='wide', wear=dict(top=q.one('Bartender’s top', ('#26262c','#f4f4ef','#5a2430')), low='#26262c', apron=q.one('Apron', (None,'#3a3a42','#6d4524'))), on_head=glasses(Body(p['kind']).R,-16*k,2) if g else ''))
    slot = q.one('Who turns round', (1,2,3)); slot = 3-slot if s else slot; m = cut(R(-20,384,1040,200,'#6d3a1f'),R(-20,384,1040,20,'#a86236')); XS = (130,370,630,870); beer = lambda x,y,e=1: R(x-20,y-58,40,58,'#f0a52e',6)+E(x,y-60,24,13 if e else 7,'#fffdf4')+P(f'M{x+20} {y-46} q22 2 0 30','none','#f7e3b8',6)
    zh, en = q.one('Joke', ((('望咩望？','飲緊奶'),'Cat: “What are you looking at? It’s milk.”'),(('我等緊','尾班車'),'Cat: “I’m waiting for the last bus.”'),(('再嚟一杯','走冰'),'Cat: “Another one. No ice.”'),(('我有九條命','驚咩？'),'Cat: “I’ve got nine lives. Why worry?”'),(('老闆','記住數先'),'Cat: “Put it on my tab.”')), ((('我返夜班','朝早先瞓'),'Cat: “I work nights.”'),(('唔好同我','老婆講'),'Cat: “Don’t tell my wife.”'),(('呢張凳','我㗎'),'Cat: “This stool is mine.”'),(('今日唔講','隻狗'),'Cat: “We are not talking about the dog today.”'),(('有冇魚','送酒？'),'Cat: “Any fish to go with this?”')))
    for i, x in enumerate(XS):
        m += cut(R(x-9,500,18,80,'#8f9aa1')+E(x,500,64,16,q.one('Stools', ('#b3282c','#2b2b33','#c9822a'))))
        if i == slot: m += G(x,490,1.2,0,cut(a_cat(q,'sit',(0,.1))))+cut(R(x+68,336,34,50,'#fffdf6',5)+R(x+68,336,34,14,'#e6eef2',5)); bx = {130:252,370:230,630:770,870:748}[x]; say = bubble(bx,196,zh,28,((x-bx)*.62,70))
        else:
            c, _ = someone(q, f'Regular {i+1}'); m += G(x,612,1.08,0,cut(back_view(c, q.one(f'Regular {i+1}, top', TOPS))))
    m += say; lit = q.one('Lights', (('#ffd36a','#ff7fae','#6fe0d8'),('#ffd36a',)*3,('#ff6a5a','#ffd36a','#8ee07a'))); f = R(-20,-10,1040,30,'#1c1418')+P('M-10 26 '+' '.join(f'Q{i*125+62-10} {70} {i*125+125-10} 26' for i in range(9)),'none','#1c1418',5)
    f += ''.join(C(i*125+52+dx,y,24,lit[(i*3+j)%3]+'40')+C(i*125+52+dx,y,11,lit[(i*3+j)%3]) for i in range(8) for j,(dx,y) in enumerate(((-34,44),(0,54),(34,44)))); f += cut(R(-20,516,1040,70,'#2a1a18'),R(-20,516,1040,10,'#6d3a1f'))
    r = q.rng('Glasses in front'); spots = [X(x) for x in (400,480,560,640)]; r.shuffle(spots); f += ''.join(cut(beer(x,520,r.random() < .7)) for x in spots[:r.randint(2,4)]); hr = q.rng('Happy hour').choice((5,6)); cx = X(178)
    z2, e2 = q.one('Card', ((['快樂時光',f'{hr}點至8點','傷心時光','8點後 同價'],f'Board: “Happy hour {hr} to 8. Sad hour after 8, same price.”'),(['今晚特飲','清水 $58','（有檸檬）',''],'Board: “Tonight’s special: water, $58 (with lemon).”'),(['唔好講股票','唔好講前度','講多飲多',''],'Board: “No talk of shares. No talk of your ex. Drink instead.”')), ((['搵朋友？','喺入面','搵前度？','都喺入面'],'Board: “Looking for a friend? Inside. Your ex? Also inside.”'),(['飲啤酒','送花生','飲清水','送白眼'],'Board: “Beer comes with peanuts. Water comes with a look.”'),(['尾班車','已經開咗','再飲一杯',''],'Board: “The last bus has gone. Have another.”'))); q.say(en, e2); z2 = [x for x in z2 if x]
    f += cut(R(cx-120,300,240,234,'#6d3a1f',6)+R(cx-108,312,216,210,'#23302c',3))+''.join(T(t,cx,312+(50 if len(z2) == 4 else 66)*(i+1)-(4 if len(z2) == 4 else 6),30,'#fff6e0' if i%2 else '#ffd36a','hei') for i,t in enumerate(z2))
    return b, m, f

@window('exchange', '找換店', 'Money changer', 'The rate board has one rate that never moves. Today’s customer has not brought money.', '#b9c6cc', (.06,.36,.70), (0,0,0), ['fx_c','fx_d'])
def exchange(q):
    s, X, k = sides(q); r = q.rng('Rates'); wall = q.one('Wall', ('#e3e8ea','#efe6d6','#d8e4e0')); b = R(0,0,W,H,wall)+''.join(R(i*200,0,3,H,'#00000018') for i in range(1,5)); bd, ink = q.one('Rate board', (('#f7d338','#5a3a10'),('#ffe27a','#8a1f1f'),('#26303a','#ff9a3c')))
    M = [('美元',7.8),('日圓',.05),('英鎊',9.9),('歐羅',8.4),('台幣',.24),('澳元',5.1),('泰銖',.22),('韓圜',.0057),('加元',5.7),('坡幣',5.8)]; r.shuffle(M); cx = X(236)
    lz, le = q.one('The rate that never moves', (('媽媽嘅愛','“Mum’s love: no change”'),('阿爸嘅笑話','“Dad’s jokes: no change”'),('巴士座位','“A seat on the bus: priceless”'),('自己嘅時間','“Your own time: priceless”'))); b += R(cx-226,34,452,424,mix(bd,'#000000',.3),8)+R(cx-216,44,432,404,bd,5)+T('外幣找換',cx-88,88,34,ink)+T('買入',cx+42,86,25,ink)+T('賣出',cx+150,86,25,ink)
    for i, (n, v) in enumerate(M[:6]): y = 134+i*45; v *= r.uniform(.98,1.02); d = 4 if v < 1 else 2; b += R(cx-206,y-33,412,2,mix(bd,'#000000',.18))+T(n,cx-122,y,29,ink)+T(f'{v:.{d}f}',cx+42,y,27,ink)+T(f'{v*1.02:.{d}f}',cx+150,y,27,ink)
    b += R(cx-210,372,420,66,RED,5)+T(lz,cx-196,416,33,'#fff','hei','start')+T('不變' if 'no change' in le else '無價',cx+148,416,33,'#ffe27a')
    p, g = someone(q, 'Teller'); b += G(*stand(X(730),262,1.16,p),pose(p, yaw=-22*k, pitch=6, eyes='wide', brow=.05, wear=dict(top=q.one('Top', TOPS)), on_head=glasses(Body(p['kind']).R,-22*k,6) if g else ''))
    who, extra, zh, en = q.one('Joke', (('hen','eggs',('一蚊雞','唔係呢隻'),'Teller: “One ‘chicken’ is slang for one dollar. Not this kind.”'),('cat','fish',('魚乾','唔收㗎'),'Teller: “We don’t take dried fish.”'),('goose','gold egg',('金蛋？','驗下先'),'Teller: “A golden egg? Let me check it first.”'),('hen','eggs',('散紙冇','雞蛋得？'),'Teller: “No small change. Only eggs?”'),('cat','packets',('舊年利是','都要換？'),'Teller: “Last year’s lucky money too?”'),('goose','eggs',('換幾多？','「嘎」？'),'Teller: “How much? ‘Honk’?”'))); q.say(en, 'Board: '+le+'.')
    steel = '#aeb9be'; m = ''.join(R(x,-10,16,480,steel)+R(x,-10,5,480,'#e6ecee') for x in (X(476)-8,X(966)-8))+bubble(X(866),96,zh,28,(-104*k,96)); ax = X(584)
    m += cut(R(-20,460,1040,130,'#c3ccd0'),R(-20,460,1040,14,'#eef2f3')); m += G(ax,464,1.14 if who == 'hen' else 1.1,0,cut(hen(*q.one('Hen', (('#c8743a','#8f4a1e'),('#f3efe6','#d6cfbe'),('#4a3a34','#2c211d')))) if who == 'hen' else live_goose() if who == 'goose' else a_cat(q,'sit',(.7*k,-.5))),flip=(not s) if who != 'cat' else False)
    ex = X(726); m += cut({'eggs':lambda: ''.join(E(ex-30+i*30,446-(i%2)*4,17,21,'#f0d3b0') for i in range(3)),'gold egg':lambda: E(ex,436,24,30,'#f2c84b')+P(f'M{ex-10} 424 q4 -10 12 -10','none','#fff3b8',5),'fish':lambda: G(ex,450,.62,90,salted_fish('#b9b3a0')),'packets':lambda: ''.join(G(ex-16+i*22,440,1,-14+i*12,R(-17,-28,34,54,RED,3)+T('福',0,8,24,GOLD,'brush')) for i in range(3))}[extra]())
    c = '#fff'; f = R(-20,-10,1040,30,steel)+cut(R(-20,508,1040,80,q.one('Counter', (RED,'#1f5a4c','#2a4f7a'))),R(-20,508,1040,12,steel)); notes = ['#8fc0a0','#d8a0a8','#9ab4d8','#e8c078']; r2 = q.rng('Money at the front')
    f += cut(''.join(bill(X(84+i*82),510,r2.choice(notes),r2.randint(2,6)) for i in range(3))+''.join(coins(X(330+i*48),508,r2.randint(2,7)) for i in range(3)))
    z2, e2 = q.one('Card', ((['唔收大富翁','銀紙'],'Card: “No board game money.”'),(['免手續費','免問點解'],'Card: “No fee. No questions.”'),(['數清楚先走','數唔清 坐低數'],'Card: “Count it before you go. Or sit down and count.”'),(['一蚊都換','五毫考慮下'],'Card: “We change one dollar. Fifty cents, we’ll think about it.”'))); q.say(e2)
    return b, m, f+cut(card(X(800),500,z2,28,'#ffe02e',RED,2),r=3)

def mannequin(skin_, wear, hair, tint, yaw, tilt, hat=''):
    """Painted eyes, closed: a mannequin is not alive, so it gets no round eyes."""
    b_ = Body('woman'); return body('woman', **wear)+G(0,-b_.head,1,tilt,head(b_.R,'mannequin',hair,tint,yaw,4,'shut',None,'',hat,skin_col=skin_))
@window('fashion', '服裝', 'Clothes shop', 'The two mannequins in front of the rail are whispering about what you are wearing.', '#e6d3dc', (.06,.34,.70), (0,0,.6), ['cl_b','cl_c'])
def fashion(q):
    s, X, k = sides(q); r = q.rng('Clothes on the rail'); b = R(0,0,W,H,q.one('Wall', ('#f3e4ea','#e6ecf0','#f4ecd8','#e4e8da')))+R(20,92,960,12,'#8f9aa1',6); cols = ['#c8455a','#2f7f8a','#f0b53c','#5a6fb0','#e88a5a','#6a9a5a','#8a5a9a','#33363f','#e9dcc0']; x = 44
    while x < 940:
        c = r.choice(cols); w = r.randint(34,52); h = r.randint(210,330); b += P(f'M{x+w/2} 104 L{x+w/2} 122','none','#8c959c',4)+P(f'M{x} 142 Q{x+w/2} 112 {x+w} 142 L{x+w+4} {122+h} L{x-4} {122+h}Z',c)+P(f'M{x+w*.36:.0f} 142 L{x+w*.32:.0f} {116+h} M{x+w*.7:.0f} 146 L{x+w*.74:.0f} {116+h}','none','#00000022',4); x += w+4
    b += R(0,470,W,100,'#b98d62'); m = ''; tone = q.one('Mannequins', ('#f6e6da','#e9e4de','#d9c0a4','#8a6a56')); hairs = q.rng('Wigs'); wear = q.rng('Dresses'); C2 = cols[:]; wear.shuffle(C2)
    for i, (x, yaw) in enumerate(((318,26),(566,-26))):
        c, d = C2[i*3], C2[i*3+1]; w = dict(top=c, low=c if wear.random() < .6 else d, shoe=tone, waist=.42, collar=d, bands=((.44,.5,d),(.12,.17,d)) if wear.random() < .6 else ((.2,.24,d),(.3,.34,d),(.66,.70,d)))
        R0 = Body('woman').R; hat = {'beret':P(f'M{-R0} {-R0*.52:.0f} Q{-R0*1.1:.0f} {-R0*1.34:.0f} {R0*.2:.0f} {-R0*1.24:.0f} Q{R0*1.2:.0f} {-R0*1.08:.0f} {R0*.96:.0f} {-R0*.48:.0f} Q0 {-R0*.86:.0f} {-R0} {-R0*.52:.0f}Z',d)+C(R0*.1,-R0*1.26,6,d),'none':'','band':P(f'M{-R0*.96:.0f} {-R0*.34:.0f} Q0 {-R0*1.0:.0f} {R0*.96:.0f} {-R0*.34:.0f}','none',d,13)}[wear.choice(('beret','none','band'))]
        m += G(X(x),622,1.32,0,cut(mannequin(tone, w, hairs.choice(('bob','fringed','straight','wavy')), hairs.choice(('black','brown')), yaw*k, 9*k*(1 if i == 0 else -1), hat)+P(f'M{-14*k} -212 L{-22*k} -186','none','#fff',3)+R(-22*k-17,-186,34,44,'#fffdf0',4)+T('$',-22*k,-155,28,RED,'en')))
    zh, en = q.one('Joke', ((('仲着緊','舊年嗰件'),'“Still wearing last year’s.”'),(('望咩？','買啦'),'“What are you looking at? Buy it.”'),(('我企咗','成日喇'),'“I’ve been standing all day.”'),(('細聲啲','佢聽到'),'“Quiet, they can hear us.”'),(('出面嗰個','好襯我條裙'),'“That one outside would go well with my dress.”'),(('今晚閂門','去邊玩？'),'“Where shall we go after closing time?”'))); m += bubble(X(772),196,zh,28,(-92*k,84))
    f = cut(R(-20,490,1040,100,q.one('Display cloth', ('#23406a','#8f2430','#2d6a4f','#6a4a7a'))),R(-20,490,1040,8,'#ffffff40')); it = q.rng('Shoes and bags'); 
    for i, x in enumerate((74,196,650,776,906)):
        c, d = it.sample(cols,2); g = it.choice(('heel','boot','sneaker','bag')); f += G(X(x),500,1.0,0,cut(handbag(c,d) if g == 'bag' else shoe(c,d,g)+G(34,-4,.96,0,shoe(mix(c,'#000000',.12),d,g))))
    z2, e2 = q.one('Card', ((['執笠大減價','（第八年）'],'Card: “Closing-down sale, year eight.”'),(['買一送一','襪（一隻）'],'Card: “Buy one, get one free: sock.”'),(['試身唔買','要讚兩句'],'Card: “If you try it and don’t buy, say something nice.”'),(['最後三日','（由上月起）'],'Card: “Last three days, since last month.”'),(['韓風波鞋','本地製造'],'Card: “Korean style shoes, made round the corner.”'))); q.say(en, e2)
    pr = it.choice((39,49,59,88)); return b, m, f+cut(card(X(430),504,z2,30,'#fff200',RED,-3),r=3)+cut(star(X(930),84,64,['全場',f'${pr}'],30),r=3)

@window('wine', '酒行', 'Wine shop', 'The bottles stand in order of price. Look closely at the dearest one.', '#8a5a3a', (.06,.36,.72), (0,0,0), ['wine_a','wine_b'])
def wine(q):
    s, X, k = sides(q); wood = q.one('Shelf wood', ('#a9774a','#7d4f30','#c79a68')); b = R(0,0,W,H,mix(wood,'#000000',.45)); r = q.rng('Bottles on the wall'); G3 = ['#2f4a34','#1f2a24','#5a2028','#7a6a2c','#3a2a2a']
    for y in range(5):
        b += R(0,y*96+84,W,12,wood)
        for i in range(17): x = 30+i*59+(y%2)*8; b += C(x,y*96+56,23,r.choice(G3))+C(x,y*96+56,11,r.choice(('#7a1c1c','#d9b04a','#23252a','#c9ced0')))
    for x in (250,500,750): b += R(x-6,0,12,490,wood)
    p, g = someone(q, 'Shopkeeper'); sx = X(q.num('Shopkeeper’s place',360,430)); R0 = Body(p['kind']).R
    m = G(*stand(sx,214,1.2,p),cut(pose(p, yaw=30*k, pitch=6, eyes=q.one('Look', ('happy','open')), brow=.02, wear=dict(top=q.one('Top', ('#2f3036','#f4f1ea',*TOPS[:4])), low='#33363f', apron=q.one('Apron', ('#5a2028','#33363f',None))), on_head=glasses(R0,30*k,6) if g else '')))
    zh, en = q.one('Joke', ((('呢支最貴','撈麵一流'),'“This one costs most. Lovely on noodles.”'),(('邊年嘅？','上星期二'),'“Which year? Last Tuesday.”'),(('聞唔聞到','豆味？'),'“Can you smell the hint of soybean?”'),(('送咩餸？','白切雞'),'“What goes with it? Poached chicken.”'),(('珍藏三年','喺我廚房'),'“Aged three years, in my kitchen.”'),(('呢支千祈','唔好乾杯'),'“Whatever you do, don’t down this one in one go.”'))); m += bubble(sx+196*k,88,zh,29,(-112*k,86))+cut(R(-20,456,1040,130,mix(wood,'#000000',.15)),R(-20,456,1040,14,mix(wood,'#ffffff',.25)))
    m += cut(P(f'M{sx-150*k-26} 372 Q{sx-150*k-30} 418 {sx-150*k} 420 Q{sx-150*k+30} 418 {sx-150*k+26} 372Z','#e8f0f0c0')+P(f'M{sx-150*k-26} 392 Q{sx-150*k-24} 418 {sx-150*k} 420 Q{sx-150*k+24} 418 {sx-150*k+26} 392Z','#8f1c30')+P(f'M{sx-150*k} 420 L{sx-150*k} 454 M{sx-150*k-20} 456 L{sx-150*k+20} 456','none','#dfe8e8',5),r=3)
    n = q.one('Number of bottles', (6,5,7)); r = q.rng('Prices'); L = ['山莊','老樹','海風','紅崖','月光','石橋','北坡','雲頂','晚霞']; r.shuffle(L); sauce, sen = q.one('The dearest bottle', (('生抽','light soy sauce'),('老抽','dark soy sauce'),('蠔油','oyster sauce'),('白醋','white vinegar'))); f = cut(R(-20,526,1040,60,mix(wood,'#ffffff',.12)),R(-20,526,1040,8,'#ffffff50')); price = r.choice((68,88,98)); tops = []
    for i in range(n):
        x = X(82+i*(836/(n-1))); last = i == n-1; h = round(188+i*(44/(n-1)))
        f += G(x,528,1.0,0,cut(bottle('#3b1f16' if sauce != '白醋' else '#e9e6d0', sauce, h, 'sauce', RED) if last else bottle(r.choice(G3[:4]), L[i], h, r.choice(('red','white','spirit')), r.choice(('#7a1c1c','#d9b04a','#23252a')))))
        tops.append(f'${price:,}' if not last else f'${r.choice((8888,9999,12888)):,}'); price = round(price*r.uniform(1.5,2.1)); f += cut(card(x,534,[tops[-1]],25 if last else 23,GOLD if last else '#fff',RED if last else INK),r=3)
    z2, e2 = q.one('Card', ((['未滿十八歲','請飲維他命'],'Card: “Under 18? Have some vitamins.”'),(['試飲','每人一滴'],'Card: “Free tasting: one drop each.”'),(['醉咗搭巴士','唔好揸巴士'],'Card: “Drunk? Take the bus. Don’t drive it.”'),(['送禮自用','自用唔好話人'],'Card: “A gift, or for yourself. We won’t tell.”'))); q.say(en, f'The dearest bottle is {sen}, {tops[-1]}.', e2)
    return b, m, f+cut(card(X(860),64,z2,27,RED,'#fff3c9',2),r=3)

def skeleton(yaw, pitch):
    """The clinic's own skeleton: a skull the size of everybody's head, and bones on a dark cone. No eyes, only holes."""
    b_ = Body('man'); R0 = b_.R; t = b_.top; bone, dark = '#f4eeda', '#3b4660'; o = P(b_.band(0,1),dark)+P(f'M0 {-t*.98:.0f} L0 {-t*.36:.0f}','none',bone,11)
    for i in range(5): y = -t*(.88-i*.095); w = b_.w(.88-i*.095)*.74; o += P(f'M0 {y:.0f} Q{-w:.0f} {y-8:.0f} {-w:.0f} {y+t*.06:.0f} M0 {y:.0f} Q{w:.0f} {y-8:.0f} {w:.0f} {y+t*.06:.0f}','none',bone,8)
    o += P(f'M0 {-t*.36:.0f} Q-44 {-t*.44:.0f} -46 {-t*.32:.0f} Q-34 {-t*.24:.0f} 0 {-t*.29:.0f} Q34 {-t*.24:.0f} 46 {-t*.32:.0f} Q44 {-t*.44:.0f} 0 {-t*.36:.0f}Z',bone)+P(f'M-30 {-t*.24:.0f} L-32 -8 M30 {-t*.24:.0f} L32 -8','none',bone,12)
    e = ''.join(E(*(f'{v:.1f}' for v in at(j*.34,.02,R0,yaw,pitch)),R0*.22,R0*.26,dark) for j in (-1,1)); nx, ny = at(0,-.26,R0,yaw,pitch); mx, my = at(0,-.62,R0,yaw,pitch)
    return o+G(0,-b_.head,1,0,C(0,0,R0,bone)+P(f'M{-R0*.5:.0f} {R0*.5:.0f} L{-R0*.44:.0f} {R0*1.08:.0f} L{R0*.44:.0f} {R0*1.08:.0f} L{R0*.5:.0f} {R0*.5:.0f}Z',bone)+e+P(f'M{nx:.0f} {ny-9:.0f} l-7 14 l14 0Z',dark)+P(f'M{mx-28:.0f} {my+8:.0f} L{mx+28:.0f} {my+8:.0f} '+' '.join(f'M{mx-21+i*14:.0f} {my-2:.0f} L{mx-21+i*14:.0f} {my+18:.0f}' for i in range(4)),'none',dark,4))
@window('clinic', '診所', 'Clinic', 'There is one patient ahead of you. He has been waiting for a while.', '#bcd6dc', (.06,.34,.70), (0,0,0), ['cli_b','cli_c'])
def clinic(q):
    s, X, k = sides(q); r = q.rng('Numbers'); wall, tone = q.one('Colours', (('#eaf3f4','#4f9db0'),('#f2f0e8','#6a9a7a'),('#eef0f6','#6a80b8'),('#f6eeea','#c98a7a'))); b = R(0,0,W,H,wall)+R(0,330,W,240,mix(wall,tone,.25))+''.join(R(i*200+70,14,90,16,'#ffffff')+R(i*200+70,30,90,4,'#d5dfe2') for i in range(5))
    sk = q.one('Skeleton’s place', (1,2,1)); hx = X((250,500,750)[sk]); say = hx+(150 if hx < 520 else -150)
    p, g = someone(q, 'Nurse'); b += G(*stand(X(120),190,1.02,p),pose(p, yaw=24*k, pitch=4, eyes=q.one('Nurse’s eyes', ('open','shut')), wear=dict(top=q.one('Uniform', ('#f4f6f6','#bfdce4','#f3c9cc','#c5dcc4')), low='#e9edee'), on_head=glasses(Body(p['kind']).R,24*k,4) if g else ''))
    b += R(X(120)-180,330,360,240,'#fff')+R(X(120)-180,330,360,16,tone); now = r.randint(2,6); you = r.randint(180,680); bx = say+(200 if say < 500 else -200); b += R(bx-96,40,192,140,'#26303a',10)+T('輪候號碼',bx,78,27,'#cfe6ea')+T(f'{now:03}',bx,150,68,'#ff6a4a','en')
    tx = X(840); b += R(tx-96,54,192,176,'#fff',8)+R(tx-96,54,192,34,tone,8)+T('刷牙方法',tx,81,25,'#fff')+P(f'M{tx-44} 128 Q{tx-46} 98 {tx-18} 106 Q{tx} 114 {tx+18} 106 Q{tx+46} 98 {tx+44} 128 Q{tx+42} 160 {tx+30} 208 Q{tx+20} 220 {tx+14} 184 Q{tx} 160 {tx-14} 184 Q{tx-20} 220 {tx-30} 208 Q{tx-42} 160 {tx-44} 128Z','#eef4f6',tone,5)
    seat = q.one('Chairs', ('#3f7fc0','#e08a3a','#4a9a7a')); m = ''.join(R(X(x)-78,300,156,170,seat,22) for x in (250,500,750)); zh, en = q.one('Joke', ((('我由舊年','等到而家'),'Skeleton: “I’ve been waiting since last year.”'),(('醫生話我','要增磅'),'Skeleton: “The doctor says I should put on weight.”'),(('就到我','㗎喇'),'Skeleton: “It’s nearly my turn.”'),(('我淨係嚟','攞病假紙'),'Skeleton: “I only came for the sick note.”'),(('有冇','鈣片？'),'Skeleton: “Any calcium tablets?”'),(('我爭個','專科排期'),'Skeleton: “I’m waiting for a specialist.”')))
    others = q.one('Also waiting', (('person','cat'),('person','person'),('cat','person'))); n = 0
    for i, x in enumerate((250,500,750)):
        if i == sk: m += G(X(x),572,1.0,0,cut(skeleton(-10*k,2))); continue
        w = others[n]; n += 1
        if w == 'cat': m += G(X(x),472,1.25,0,cut(a_cat(q,'sit',(.7*k if i < sk else -.7*k,-.3))+P('M-54 -108 L-84 -196 Q0 -224 84 -196 L54 -108 Q0 -90 -54 -108Z','#dff0f8a0','#ffffff',4)))
        else: c, g2 = someone(q, f'Patient {n}', ('man','woman','older_man','older_woman','child')); yaw = (24 if i < sk else -24)*k; m += G(X(x),600,1.0,0,cut(pose(c, yaw=yaw, pitch=6, eyes='wide', brow=.06, wear=dict(top=q.one(f'Patient {n}, top', TOPS)), on_head=glasses(Body(c['kind']).R,yaw,6) if g2 else '')))
    m += bubble(say,150,zh,28,(-84 if hx < 520 else 84,84))+cut(R(-20,470,1040,120,'#ffffff'),R(-20,470,1040,14,tone))
    z2, e2 = q.one('Card', ((['下一位','（遲啲先）'],'Card: “Next, please. Later.”'),(['多飲水 多休息','診金 $380'],'Card: “Drink water, rest more. That will be $380.”'),(['請保持安靜','有人等到瞓着'],'Card: “Quiet, please. Someone fell asleep waiting.”'),(['醫生食緊飯','飯後服用'],'Card: “The doctor is at lunch. To be taken after meals.”'),(['唔好上網','自己斷症'],'Card: “Do not look it up online.”'))); q.say(en, f'Now serving {now:03}. Your ticket says {you}.', e2)
    f = R(-20,-10,1040,24,'#c3ccd0'); px = X(100); leaf = q.one('Plant', ('#3f8a5a','#5a9a3f','#2f6f5a')); f += cut(''.join(G(px,470,1,a,P('M0 0 Q-26 -70 0 -140 Q26 -70 0 0Z',leaf if a%2 else mix(leaf,'#ffffff',.18))) for a in (-52,-27,0,25,48))+P(f'M{px-48} 462 L{px+48} 462 L{px+36} 556 L{px-36} 556Z','#e9e2d6'))
    return b, m, f+cut(card(X(500),520,z2,30,'#fff',tone if tone != '#c98a7a' else '#a8503c',0),r=3)+cut(G(X(866),500,1,5*k,R(-72,-62,144,118,'#fffdf0',4),T('你嘅籌號',0,-30,25,INK),T(str(you),0,34,54,RED,'en')),r=3)

@window('grocery', '雜貨', 'Grocer', 'A pyramid of tins. The one on special offer is at the bottom.', '#a9744a', (.06,.36,.72), (.6,0,0), ['gro_a','gro_c','gro_d'])
def grocery(q):
    s, X, k = sides(q); wood = q.one('Shelf wood', ('#6d4527','#8a5a34','#4f3424')); b = R(0,0,W,H,q.one('Wall', ('#e9dcc0','#d9e2d4','#efe2d0')))+''.join(shelf(y,wood) for y in (150,300,450)); r = q.rng('Goods on the shelves'); tc = ['#c5281f','#1f7f58','#2a62b5','#f2c84b','#e07a2a']; sweets = ['#f0c84a','#e58aa8','#8cc88a','#f3efe6','#b0603a','#e8a05a']
    for j, y in enumerate((150,300,450)):
        x = 40
        while x < 960:
            g = r.choice(('jar','jar','tins','bottles'))
            if g == 'jar': b += jar(x,y,70,100,r.choice(sweets),'#b9c0c4'); x += 84
            elif g == 'tins': c = r.choice(tc); b += ''.join(R(x+(2-a)*13+i*27,y-24*(3-a) if False else y-24*(3-a),24,22,c,3)+R(x+(2-a)*13+i*27,y-24*(3-a)+7,24,8,'#fff3cf') for a in range(3) for i in range(a+1)); x += 92
            else: c = r.choice(('#3b1f16','#7a3a1c','#c9a23a')); b += ''.join(R(x+i*28,y-66,22,66,c,5)+R(x+i*28+6,y-90,10,26,c)+R(x+i*28+5,y-94,12,10,RED,2)+R(x+i*28+2,y-48,18,26,'#fff3cf',2) for i in range(3)); x += 92
    label, c, en_l = q.one('Tins', (('粟米','#d9a01e','sweetcorn'),('豆豉鯪魚','#c5281f','fried dace'),('午餐肉','#2a62b5','luncheon meat'),('菠蘿','#1f7f58','pineapple'),('焗豆','#e0662a','baked beans'))); lab = label if len(label) < 3 else label[-2:]; px = X(430); rows = 5; tins = ''; low = q.one('Tin on offer', (2,1,3))
    for a in range(rows):
        for i in range(a+1): x = px+(i-a/2)*72; y = 470-(rows-1-a)*56; sp = a == rows-1 and i == low; tins += tin(x,y,'特價' if sp else lab,'#f2c84b' if sp else c,66,54)
    top = q.one('On top of the pyramid', ('cat','nothing','cat')); m = (G(px,470-rows*56+4,.74,0,cut(a_cat(q,'sit',(.7*k,.4)))) if top == 'cat' else '')
    p, g = someone(q, 'Shopkeeper'); m += G(*stand(X(800),276,1.16,p),cut(pose(p, yaw=-30*k, pitch=2, eyes='wide', brow=.06, wear=dict(top=q.one('Top', ('#f4f4ef',*TOPS)), low='#3a3d46', apron=q.one('Apron', (None,'#2f5f78','#7a6a4a'))), on_head=glasses(Body(p['kind']).R,-30*k,2) if g else '')))
    m += cut(R(-20,468,1040,120,mix(wood,'#ffffff',.14)),R(-20,468,1040,14,mix(wood,'#ffffff',.35)))+cut(tins,r=3)
    zh, en = q.one('Joke', ((('特價嗰罐','喺最底'),'“The one on offer is at the bottom.”'),(('你攞呀','我睇住'),'“Go on, take it. I’m watching.”'),(('千祈唔好','打噴嚏'),'“Whatever you do, don’t sneeze.”'),(('砌咗三日','唔好郁'),'“Three days to build. Don’t touch.”'),(('要一罐？','你肯定？'),'“One tin? Are you sure?”'),(('阿媽叫我','砌高啲'),'“Mum told me to stack it higher.”'))); m += bubble(X(840),104,zh,28,(-34*k,68)); m += cut(star(px+(low-2)*72,512,40,['特價'],24),r=3)
    fills = q.rng('Dry goods'); K = [('花生','#d9a86a','#efca92'),('合桃','#a8794a','#cfa06a'),('冬菇','#6b4a34','#95705a'),('紅豆','#8d2b22','#b34638'),('綠豆','#7a9a4a','#a5c070'),('腰果','#e6cf9e','#f6e8c8')]; fills.shuffle(K); f = R(-20,-10,1040,22,wood); price = q.rng('Prices')
    for (x, w), (n, a, z) in zip(((96,84),(716,84),(892,84)), K): f += cut(sack(X(x),506,a,z,w))+cut(card(X(x),470,[n,f'${price.choice((18,22,28,35,45,49))}'],25,'#fff200',RED,price.randint(-4,4)),r=3)
    ball_ = q.one('Hanging at the front', ('red balls','feather duster','both')); 
    if ball_ != 'feather duster': f += G(X(168),96,1,0,cut(P('M0 -100 L0 -48','none','#8c959c',4)+''.join(G(dx,dy,1,0,C(0,0,33,'#e8402a')+P('M-32 0 Q0 -14 32 0 M-24 -22 Q0 -30 24 -22 M-24 22 Q0 14 24 22','none','#fff3cf',6)) for dx,dy in ((-26,-22),(26,-18),(0,20)))))
    if ball_ != 'red balls': f += G(X(610),70,1,0,cut(P('M0 -80 L0 -12','none','#c9a878',8)+P('M-22 78 Q-34 10 0 -16 Q34 10 22 78 Q0 96 -22 78Z','#8a4a24')+P('M-10 20 L-16 70 M10 20 L16 70 M0 10 L0 80','none','#b87340',6)))
    z2, e2 = q.one('Card', ((['賒數免問','問咗都冇'],'Card: “No credit. Asking won’t help.”'),(['新鮮罐頭','今朝先入罐'],'Card: “Fresh tins, canned this morning.”'),(['花生有殼','殼唔收錢'],'Card: “The peanut shells are free.”'),(['跌親貓','要賠'],'Card: “If the cat falls, you pay.”') if top == 'cat' else (['攞錯底罐','後果自負'],'Card: “Take the bottom tin at your own risk.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(244),512,z2,24,RED,'#fff3c9',-1),r=3)

@window('tea', '茶莊', 'Tea merchant', 'He came in for a free taste this morning. The cups have reached the back of the shop.', '#8a4a30', (.06,.36,.72), (0,0,0), ['tea_b','tea_c'])
def tea(q):
    s, X, k = sides(q); wood = q.one('Shelf wood', ('#3a2018','#5a3322','#6d4a2a')); cc = q.one('Canisters', ('#b8322a','#2f6a4f','#8a5a2a','#b8322a')); b = R(0,0,W,H,mix(wood,'#000000',.2)); N = '普洱 龍井 香片 水仙 壽眉 毛尖 烏龍 白茶 紅茶 菊花 碧螺春 鐵觀音 大紅袍 白牡丹 正山小種'.split(); N = [n for n in N if len(n) < 4]; r = q.rng('Labels'); r.shuffle(N)
    for j, y in enumerate((122,240,358)): b += R(0,y,W,12,wood)+''.join(caddy(42+i*70+(4 if j%2 else 0),y,N[(i+j*5)%len(N)],cc) for i in range(14))
    b += R(0,400,W,14,wood); rb = q.rng('Cups at the back'); b += ''.join(tea_cup(30+i*47,400,'#f3efe2',rb.random() < .3) for i in range(21))+R(0,414,W,160,mix(wood,'#000000',.1))
    p, g = someone(q, 'Customer'); R0 = Body(p['kind']).R; m = G(*stand(X(650),232,1.18,p),cut(pose(p, yaw=-18*k, pitch=2, eyes='wide', brow=.05, wear=dict(top=q.one('Customer’s top', TOPS)), on_head=(glasses(R0,-18*k,2) if g else '')+drop(round(R0*.7*k),-58))))
    o, g2 = someone(q, 'Shopkeeper', ('older_man','woman','man','older_woman')); m += G(*stand(X(212),256,1.12,o),cut(pose(o, yaw=28*k, pitch=4, eyes='happy', wear=dict(top=q.one('Shopkeeper’s top', ('#2f4a5a','#5a3322','#2f5f4a','#e4e0d4')), low='#2b2b33'), on_head=glasses(Body(o['kind']).R,28*k,4) if g2 else '')))
    m += cut(R(-20,466,1040,120,'#7d4a2c'),R(-20,466,1040,14,'#b0744a')); cp = q.rng('Cups on the table'); m += G(X(388),468,1.05,0,cut(teapot(0,0,q.one('Teapot', ('#7a3a24','#2f4a44','#a8683a')))),flip=s)
    x = 476
    while x < 960:
        n = cp.choice((1,2,3,4,5)) if x > 740 or x < 560 else 1; m += cut(''.join(tea_cup(X(x),468-i*15,'#fbfaf4',i == n-1 and cp.random() < .5) for i in range(n)),r=3); x += 46
    zh, en = q.one('Joke', ((('我三日','冇瞓過'),'“I haven’t slept for three days.”'),(('再試','多一杯'),'“One more, just to be sure.”'),(('我唔買㗎','我試飲'),'“I’m not buying. I’m tasting.”'),(('同頭先嗰杯','有咩分別？'),'“How is this different from the last one?”'),(('請問','廁所喺邊？'),'“Excuse me, where is the toilet?”'),(('我個心','跳得好快'),'“My heart is racing.”'))); n_ = cp.randint(38,120); m += bubble(X(850),92,zh,29,(-100*k,74))
    T3 = [('普洱','#2c1c14','#5a4030'),('鐵觀音','#3a4a2a','#6a7a4a'),('龍井','#6f8a3a','#a0b86a'),('香片','#4a4a34','#e9e2c8'),('紅茶','#4a2014','#7a3a24'),('壽眉','#6a5a3a','#a08a5a')]; cp.shuffle(T3); f = ''; pr = q.rng('Prices')
    for x, (n, a, z) in zip((110,316,900), T3): f += cut(sack(X(x),500,a,z,102))+cut(G(X(x),0,1,pr.randint(-4,4),R(-27,368,54,132,pr.choice(('#f08a3a','#3fae7a','#f7d338')),2),''.join(T(ch,0,400+i*(36 if len(n) < 3 else 27),29 if len(n) < 3 else 25,INK,'brush') for i, ch in enumerate(n)),T(f'${pr.choice((45,55,80,120))}',0,492,20,RED)),r=3)
    z2, e2 = q.one('Card', ((['試飲免費','坐低要錢'],'Card: “Tasting is free. Sitting is not.”'),(['普洱','老過你老闆'],'Card: “Pu’er tea, older than your boss.”'),(['鐵觀音 冇鐵','龍井 冇龍'],'Card: “Iron Goddess: no iron. Dragon Well: no dragon.”'),(['今日試飲',f'第 {n_} 杯'],f'Card: “Tasting today: cup number {n_}.”'),(['飲茶解膩','飲多解手'],'Card: “Tea settles the stomach. Too much and you need the toilet.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(608),526,z2,30,RED,'#fff3c9',-1),r=3)

@window('jewellery', '金行', 'Jeweller', 'One diamond ring, four guards. All four are asleep.', '#7a1c22', (.06,.34,.70), (0,0,0), ['gold_a','gold_b'])
def jewellery(q):
    s, X, k = sides(q); red = q.one('Velvet', ('#8f1c26','#23324a','#1f4a3c','#5a2448')); b = R(0,0,W,H,red)+''.join(R(i*100,0,50,H,'#ffffff08') for i in range(10)); lat = mix(red,GOLD,.45); b += ''.join(P(f'M{x} 0 L{x+60} 60 L{x} 120 L{x-60} 60Z','none',lat,4) for x in range(60,1000,120))+R(0,122,W,8,lat); dark = q.one('Stands', (('#1d1a20','#3a3540'),('#b3202c','#d8505a'),('#f1ead8','#ffffff')))
    r = q.rng('Gold on the stands'); chain = lambda: P('M-34 -128 Q0 -62 34 -128','none','#f2bf3a',5)
    for i in (0,1,3,4): b += G(100+i*200,412,1.12,0,bust(*dark),chain(),G(0,-62,.72,0,gold_pig()) if r.random() < .6 else C(0,-74,14,'#f2bf3a')+C(-20,-84,9,'#ffe58a')+C(20,-84,9,'#ffe58a')+C(0,-52,8,'#ffe58a'))
    b += R(0,410,W,160,mix(red,'#000000',.25))+R(0,410,W,8,lat); names_ = ('orange','grey','white','brown','black','cream'); coat = list(names_); r = q.rng('Cats'); r.shuffle(coat); q.keep('Guards', ', '.join(coat[:4])); cap = lambda x, y: G(x,y,1,0,P('M-40 0 Q-42 -36 0 -40 Q42 -36 40 0Z','#23324a')+R(-46,-5,92,11,'#14202f',5)+P('M0 -30 l5 9 l10 1 l-7 7 l2 10 l-10 -5 l-10 5 l2 -10 l-7 -7 l10 -1Z',GOLD))
    awake = q.one('One eye open', (None,1,None,2)); 
    def guard(i, pose_, lid): c, st = COATS[coat[i]]; hx, hy = (0,-142) if pose_ == 'sit' else (-62,-78); return cat(c,pose_,(0,0),st,lid)+cap(hx,hy-34)
    m = G(500,474,1.0,0,cut(P('M-92 0 L-72 -76 L72 -76 L92 0Z',dark[0])+E(0,-76,72,18,dark[1])))+G(500,404,1.5,0,cut(gold_ring(),r=3))+P('M392 470 L392 280 Q396 190 500 186 Q604 190 608 280 L608 470','#ffffff18','#ffffffb0',5)+P('M414 300 Q418 226 470 212','none','#ffffffc0',7)+C(500,178,9,'#ffffffd0')
    m += G(X(226),474,1.28,0,cut(guard(0,'sit',1)))+G(X(790),474,1.26,0,cut(guard(1,'sit',.62 if awake == 1 else 1)))+cut(R(-20,470,1040,120,dark[0] if dark[0] != '#f1ead8' else red),R(-20,470,1040,10,GOLD))
    zh, en = q.one('Joke', ((('我隻眼','開緊㗎'),'Cat, asleep: “I’ve got one eye open.”'),(('夠鐘換更','叫醒我'),'Cat, asleep: “Wake me when the shift changes.”'),(('有賊…','聽日先捉'),'Cat, asleep: “A thief… I’ll catch him tomorrow.”'),(('夢見成條','金魚'),'Cat, asleep: “I dreamed of a gold fish.”'),(('瞓覺','都計時薪'),'Cat, asleep: “They pay me by the hour.”'))); m += bubble(X(398),86,zh,28,(-112*k,82),True)
    f = cut(R(-20,528,1040,60,red),R(-20,528,1040,8,GOLD)); f += G(X(150),532,.98,0,cut(guard(2,'loaf',1)),flip=s)+G(X(846),532,.98,0,cut(guard(3,'loaf',.62 if awake == 2 else 1)),flip=not s); n = q.one('Bangles', (3,2)); f += cut(''.join(bangle(X(322+i*72),532,.98) for i in range(n)))
    f += ''.join(T(z,X(x),y,sz,'#ffffff','en') for z,x,y,sz in (('Z',282,430,44),('z',318,396,32))); pr = q.rng('Prices').choice((88888,168000,99999))
    z2, e2 = q.one('Card', ((['保安森嚴','（瞓緊覺）'],'Card: “Tight security (asleep).”'),(['金價跟市','貓價另議'],'Card: “Gold at market price. Cats by arrangement.”'),(['戒指一隻','護衛四隻'],'Card: “One ring. Four guards.”'),(['打劫請排隊'],'Card: “Robbers, please queue.”'),(['求婚失敗','恕不退款'],'Card: “If they say no, no refund.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(604),504,z2,27,GOLD,'#7a1c22',0),r=3)

@window('antiques', '古玩', 'Antique shop', 'Three stone officials. One of them is the owner, standing very still.', '#6a5a48', (.06,.36,.72), (0,0,.5), ['ant_b','ant_c'])
def antiques(q):
    s, X, k = sides(q); r = q.rng('Things in the shop'); wall = q.one('Wall', ('#e9d9b8','#d9cdbb','#c9b18a','#cdd2c0')); wood = q.one('Cabinet', ('#5a3020','#3f2a20','#7a4a2a')); b = R(0,0,W,H,wall)
    cx = X(790); b += R(cx-190,120,380,460,wood,6)+''.join(R(cx-176+i*120,136+j*112,110,102,mix(wood,'#fff2d0',.55),3) for i in range(3) for j in range(3)); vc = (('#f3f4f0','#2f5fa8'),('#7fae9a','#3f6f5f'),('#a8322a','#f2c84b'),('#e2b23a','#8a4a1c'),('#2a3a5a','#c9d2dc'))
    for i in range(3):
        for j in range(3):
            x, y = cx-121+i*120, 236+j*112; g = r.choice(('vase','vase','clock','bowl')); b += G(x,y,1,0,vase(*r.choice(vc),88)) if g == 'vase' else clock(x,y-42,32,r.randint(1,12),r.randrange(0,60,5),rim=mix(wood,'#d9a050',.5)) if g == 'clock' else (lambda c: P(f'M{x-38} {y-42} Q{x-30} {y-4} {x-12} {y-4} L{x+12} {y-4} Q{x+30} {y-4} {x+38} {y-42}Z',c[0])+P(f'M{x-34} {y-32} L{x+34} {y-32}','none',c[1],5)+R(x-13,y-6,26,6,c[1]))(r.choice(vc))
    ax = X(250); b += R(ax-190,70,380,220,'#3a241a',4)+R(ax-176,84,352,192,'#e6dcc0')+P(f'M{ax-176} 250 L{ax-90} 150 L{ax-40} 210 L{ax+30} 120 L{ax+100} 220 L{ax+176} 170 L{ax+176} 276 L{ax-176} 276Z','#8a9a86')+P(f'M{ax-176} 262 Q{ax-60} 220 {ax+176} 256 L{ax+176} 276 L{ax-176} 276Z','#6a7a68')+C(ax+120,122,15,'#c8553a')
    for x in (ax+10,X(520)): c = r.choice(('#e2483d','#f0a52e','#7fae9a')); b += P(f'M{x} 0 L{x} 26','none','#3a241a',5)+P(f'M{x-46} 62 Q{x-40} 24 {x} 24 Q{x+40} 24 {x+46} 62Z',c)+E(x,62,46,7,'#fff3b8')
    slot = q.one('Where the owner stands', (1,0,2)); order = q.one('Seated statue', (0,2,1)); m = ''; R1 = 48; p, g = someone(q, 'Owner', ('man','older_man','woman','older_woman')); XS = (240,500,760); zh, en = q.one('Joke', ((('企定定','佢就走'),'Owner, thinking: “Stand still and they’ll go away.”'),(('我係石頭','我係石頭'),'Owner, thinking: “I am a stone. I am a stone.”'),(('個鼻好痕','唔好郁'),'Owner, thinking: “My nose itches. Don’t move.”'),(('佢哋望緊','邊個？'),'Owner, thinking: “Which one of us are they looking at?”'),(('收咗工','可以郁未？'),'Owner, thinking: “Is it closing time yet?”'),(('隔籬嗰個','望住我'),'Owner, thinking: “The one next to me is staring.”')))
    for i, x in enumerate(XS):
        col = STONE[(r.randrange(3)+i)%3]; tall = round(r.uniform(1.12,1.24),2)
        if i == slot: R0 = Body(p['kind']).R; h = G(0,-268,R1/R0,0,head(R0,p['who'],p['hair'],p['tint'],0,0,'wide',.02,'',glasses(R0) if g else '')); m += G(X(x),486,1.2,0,cut(official(col,h+hat_of(*col,-292,1.06)))); hx = X(x)
        else: m += G(X(x),486,tall,0,cut(official(col, seated=i == order)))
    side_ = 1 if hx < 480 else -1; m += bubble(hx+178*side_,66,zh,27,(-84*side_,74),True)+cut(R(-20,478,1040,110,mix(wood,'#ffffff',.12)),R(-20,478,1040,12,mix(wood,'#ffffff',.35)))
    f = cut(R(-20,532,1040,60,wood)); v = q.rng('Vases in front'); f += ''.join(G(X(x),536,1,0,cut(vase(*v.choice(vc),v.randint(110,165)))) for x in (84,900)); f += G(X(640),536,.9,0,cut(R(-40,-14,80,14,'#3a241a',4)+clock(0,-62,46,v.randint(1,12),v.randrange(0,60,5),rim='#2a1c16')))
    z2, e2 = q.one('Card', ((['明朝花樽','（即係聽朝）'],'Card: “Ming vase.” In Cantonese, “Ming dynasty” and “tomorrow morning” are written the same.'),(['打爛當買','買咗任打'],'Card: “If you break it, you bought it. Once bought, break it as you like.”'),(['價錢牌','先係古董'],'Card: “The price tag is the real antique.”'),(['石像兩個半','真人不賣'],'Card: “Two and a half statues. Living persons not for sale.”'),(['保證係舊','舊過上個月'],'Card: “Guaranteed old. Older than last month.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(370),506,z2,30,'#fff3cf',RED,-2,'brush'),r=3)

@window('dimsum', '點心', 'Dim sum', 'Somebody lifted the wrong lid. The basket is taken.', '#8a3a2a', (.06,.36,.72), (0,0,0), ['dim_a','dim_c','dim_d','dim_e'])
def dimsum(q):
    s, X, k = sides(q); wall, wood = q.one('Wall', (('#e9e0cc','#6d3a22'),('#dfe3d2','#4f3424'),('#f0d9c0','#7a2a22'),('#e4e4e0','#5a3a20'))); b = R(0,0,W,H,wall)+''.join(R(0,i*14,W,2,'#00000010') for i in range(12)); r = q.rng('On the wall')
    b += R(0,150,W,12,wood)+R(0,162,W,120,mix(wall,'#5a4a3a',.32))+R(0,282,W,300,wood)+''.join(R(i*84+4,292+j*34+0,78,28,mix(wood,'#ffffff',.08),2) for i in range(12) for j in range(5)); pr = '蝦餃 燒賣 腸粉 鳳爪 叉燒包 蘿蔔糕 馬拉糕 糯米雞 流沙包 山竹牛肉'.split(); r.shuffle(pr)
    for i, x in enumerate((90,210,330,670,790,910)): b += R(x-26,26,52,112,'#8a5a2a',3)+R(x-20,32,40,100,'#f6ecd0')+''.join(T(ch,x,{2:72,3:62,4:55}[len(pr[i])]+j*{2:36,3:30,4:23}[len(pr[i])],{2:28,3:26,4:21}[len(pr[i])],'#7a1c1c','brush') for j,ch in enumerate(pr[i][:4]))
    for x in (450,550): b += P(f'M{x} 0 L{x} 34','none','#33211c',4)+R(x-18,34,36,60,q.one('Lamps', ('#e2683a','#d8302a','#f0b03a')),6)+R(x-22,30,44,8,'#33211c',3)+R(x-22,92,44,8,'#33211c',3)+R(x-8,40,6,48,'#ffffff50')
    cx = X(q.num('Cat’s basket',690,720)); m = ''
    for i, (x, y) in enumerate(((128,300),(350,290))):
        p, g = someone(q, f'Diner {i+1}', ('older_man','older_woman','man','woman','child') if i else ('older_man','older_woman','man','woman')); yaw = 34*k; m += G(*stand(X(x),y,1.06,p),cut(pose(p, yaw=yaw, pitch=2, eyes='wide', brow=.07, wear=dict(top=q.one(f'Diner {i+1}, top', TOPS)), on_head=glasses(Body(p['kind']).R,yaw,2) if g else '')))
    m += cut(R(-20,468,1040,120,'#fbfaf4'),R(-20,468,1040,12,'#ffffff')); m += cut(teapot(X(240),470,q.one('Teapot', ('#e9e6dc','#7a3a24','#8f9aa1'))))
    f = R(-20,-10,1040,26,wood)+cut(R(-20,536,1040,60,'#b9c2c8'),R(-20,536,1040,10,'#e9eef0')); hs = q.one('Baskets under the cat', (2,3,2)); top = 540-hs*44; coat = q.one('Cat', tuple(COATS)); c, st = COATS[coat]
    f += cut(E(cx,top-2,75,16,'#7a4a20'))+G(cx,top-36,1.18,0,cut(cat(c,'head',(-.5*k,.1),st)))+cut(steamer(cx,540,168,hs,False).replace(E(cx,top+2,84,12,'#7a4a20'),''))+G(cx,top-92,.86,q.num('Tilt of the lid',-9,9),cut(P('M-88 0 Q-72 -26 0 -27 Q72 -26 88 0Z','#d9a45c')+''.join(P(f'M{-64+i*26} -6 L{-44+i*22} -21','none','#a8702f',3) for i in range(5))+R(-16,-36,32,11,'#a8702f',5)))
    for a, dx in ((0,-30),(1,34)): f += P(f'M{cx+dx} {top-128} q-14 -20 0 -38 q14 -18 0 -36','none','#ffffff90',9)
    r2 = q.rng('Other baskets'); f += cut(steamer(X(916),540,140,r2.randint(3,6),True)); foods = {'shrimp dumplings':har_gow,'pork dumplings':siu_mai,'barbecue pork buns':bbq_bun}; n1 = q.one('Open basket', tuple(foods)); n2 = q.one('Second open basket', tuple(x for x in foods if x != n1))
    for x, n in ((104,n1),(306,n2)): f += cut(steamer(X(x),540,176,1,False)+E(X(x),500,78,13,'#fff6e0')+''.join(foods[n](X(x)-48+i*48,498-(i%2)*3,.86) for i in range(3)))
    zh, en = q.one('Joke', ((('蝦餃賣晒','得返我'),'Cat: “Shrimp dumplings are sold out. There’s only me.”'),(('閂返個蓋','好凍'),'Cat: “Put the lid back. It’s cold.”'),(('我蒸緊','桑拿'),'Cat: “I’m having a sauna.”'),(('再蒸多','五分鐘'),'Cat: “Five more minutes, please.”'),(('呢籠','有人'),'Cat: “This basket is taken.”'),(('你叫咗','貓仔包？'),'Cat: “Did you order the kitten bun?”')), ((('一盅兩件','加隻貓'),'Cat: “Tea, two baskets and one cat.”'),(('蒸完','毛都鬆晒'),'Cat: “Steam does wonders for my fur.”'),(('唔好影相','未化妝'),'Cat: “No photos. I’m not ready.”'),(('我係','隱藏點心'),'Cat: “I’m the secret item on the menu.”'))); f += bubble(cx-172*k,top-172,zh,29,(104*k,92))
    z2, e2 = q.one('Card', ((['歡迎搭枱','搶單請出面'],'Card: “Sharing tables is welcome. Fight over the bill outside.”'),(['冇人搶單','唔算飲茶'],'Card: “If nobody fights over the bill, it isn’t yum cha.”'),(['早茶八折','要早過隻雞'],'Card: “20% off early tea. Be earlier than the chicken.”'),(['流沙包','小心噴射'],'Card: “Custard lava buns. They squirt.”'),(['坐足四粒鐘','送埋晚飯單'],'Card: “Stay four hours and we bring the dinner bill.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(512),510,z2,26,'#fff',RED,-2),r=3)

@window('italian', '意大利餐廳', 'Italian restaurant', 'The cook threw the pizza up. Everyone else knows where it came down.', '#6a3a2a', (.06,.36,.72), (0,0,0), ['ita_a','ita_b','ita_c'])
def italian(q):
    s, X, k = sides(q); brick, mortar = q.one('Bricks', (('#a8543a','#8a4430'),('#b98a68','#9a7050'),('#8a4a3c','#6d382c'),('#c9a07a','#ab845f'))); r = q.rng('Brick colours'); b = R(0,0,W,H,mortar)+''.join(R(i*84-(j%2)*42+2,j*30+2,80,26,mix(brick,'#ffffff' if r.random()<.5 else '#000000',r.random()*.12),2) for i in range(13) for j in range(19))
    r = q.rng('Wine on the shelf'); b += R(40,120,560 if not s else 560,10,'#4a2a1c') if False else R(X(300)-250,122,500,10,'#4a2a1c'); b += ''.join(G(X(300)-226+i*41,122,.42,0,bottle(r.choice(('#2f4a34','#1f2a24','#5a2028','#7a6a2c')),['・'],r.randint(196,220),r.choice(('red','white')),r.choice(('#7a1c1c','#d9b04a','#23252a')))) for i in range(12))
    ox = X(800); b += P(f'M{ox-150} 480 L{ox-150} 250 Q{ox-146} 110 {ox} 106 Q{ox+146} 110 {ox+150} 250 L{ox+150} 480Z',mix(brick,'#fff0d8',.5))+P(f'M{ox-92} 390 L{ox-92} 290 Q{ox-88} 206 {ox} 204 Q{ox+88} 206 {ox+92} 290 L{ox+92} 390Z','#2a1410')+''.join(P(f'M{ox+dx-26} 388 Q{ox+dx-30} {388-h*.5:.0f} {ox+dx} {388-h} Q{ox+dx+30} {388-h*.5:.0f} {ox+dx+26} 388Z',c) for dx,h,c in ((-40,84,'#e8602a'),(34,96,'#e8602a'),(-4,110,'#f59a2a'),(-30,48,'#ffd84a'),(26,56,'#ffd84a')))+R(ox-120,388,240,14,'#d9c9b0',3)
    bx = X(104); L = q.one('Chalkboard', (('今日主菜','薄餅','今日甜品','薄餅'),('今日餐湯','紅色','今日沙律','綠色'),('一人份','八片','二人份','八片'))); b += R(bx-86,190,172,196,'#4a2a1c',5)+R(bx-76,200,152,176,'#26302c',3)+''.join(T(t,bx,236+i*42,26,'#ffd36a' if i%2 == 0 else '#fff6e0') for i,t in enumerate(L))
    p, g = someone(q, 'Cook', ('man','woman','older_man','older_woman')); R0 = Body(p['kind']).R; cxk = X(q.num('Cook’s place',470,510)); r = q.rng('Pizza'); up = q.one('Cook looks', ('up','round')); yaw = (0 if up == 'up' else 26)*k; p['hair'] = {'bun':'bob'}.get(p['hair'],p['hair'])
    m = G(*stand(cxk,276,1.24,p),cut(pose(p, yaw=yaw, pitch=-12 if up == 'up' else 0, eyes='wide', brow=.07, wear=dict(top=q.one('Top', ('#f7f7f2','#33363f','#e3e8ea')), low='#33363f', apron=q.one('Apron', ('#8f2430','#2f5f4a','#33363f'))), on_head=(glasses(R0,yaw,-12 if up == 'up' else 0) if g else '')+pizza_hat(R0,r))))
    zh, en = q.one('Joke', ((('個薄餅','去咗邊？'),'Cook: “Where did the pizza go?”'),(('落返嚟','未呀？'),'Cook: “Has it come down yet?”'),(('做乜','咁香？'),'Cook: “What smells so good?”'),(('今日頂帽','幾暖喎'),'Cook: “This hat is nice and warm today.”'),(('有嘢','滴落嚟？'),'Cook: “Is something dripping?”'),(('天花板','有冇見到？'),'Cook: “Did the ceiling catch it?”'))); m += bubble(cxk+206*k,90,zh,29,(-104*k,86))
    c, g2 = someone(q, 'Customer', ('child','woman','man')); m += G(*stand(X(268),352,.92,c),cut(pose(c, yaw=30*k, pitch=-8, eyes='wide', brow=.06, wear=dict(top=q.one('Customer’s top', TOPS)), on_head=glasses(Body(c['kind']).R,30*k,-8) if g2 else ''))); m += cut(R(-20,466,1040,120,'#fffdf6'),R(-20,466,1040,12,'#ffffff'))+''.join(P(f'M{x} 480 Q{x-6} 520 {x+3} 580','none','#e2dccb',4) for x in range(60,1000,110))
    f = cut(R(-20,534,1040,60,'#6d3a22'),R(-20,534,1040,9,'#a8663c')); n = q.num('Boxes in the tower',6,8); lean = q.rng('Lean of the tower').choice((-1,1)); tx = X(872); f += cut(''.join(pizza_box(tx+lean*(i*i*.8),536-i*25,176,lean*i*.7) for i in range(n)))
    kind = q.one('Pizza on the table', ('pepperoni','pineapple','onion','plain')); f += cut(pizza(X(178),508,1.12,kind)); f += cut(spaghetti(X(422),532)) if q.one('Next to it', ('spaghetti','candle','spaghetti')) == 'spaghetti' else cut(G(X(420),536,.62,0,bottle('#2f5a3c',['・'],200,'white','#e9dcc0'))+R(X(420)-7,384,14,34,'#fff6e0',4)+P(f'M{X(420)} 386 q-13 -18 0 -38 q13 20 0 38Z','#ffb03a'))
    z2, e2 = q.one('Card', ((['菠蘿薄餅','請簽同意書'],'Card: “Pineapple pizza: please sign the consent form.”'),(['意粉','唔好用較剪'],'Card: “Please do not cut the spaghetti with scissors.”'),(['斜塔','係特登㗎'],'Card: “The leaning tower is on purpose.”'),(['焗豬扒飯？','隔籬茶記'],'Card: “Baked pork chop rice? Try the café next door.”'),(['餅底好薄','銀包都係'],'Card: “Thin crust. Thin wallet.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(640),508,z2,28,'#fff7d6',RED,2),r=3)

@window('sushi', '壽司', 'Sushi restaurant', 'The little express brings the plates. One passenger did not buy a ticket.', '#7a5a3a', (.06,.34,.70), (0,0,.6), ['jap_a','jap_c','jap_d'])
def sushi(q):
    s, X, k = sides(q); wood = q.one('Wood', ('#c79a62','#a87a48','#8a6240','#d6b07c')); b = R(0,0,W,H,wood)+''.join(R(0,i*15,W,5,mix(wood,'#000000',.13)) for i in range(38)); r = q.rng('Pattern on the wall'); b += ''.join(P(f'M{x-30} {y} L{x} {y-11} L{x+30} {y} L{x} {y+11}Z',mix(wood,'#ffffff',.42)) for j,y in enumerate((150,174,198,222)) for x in range(40+(j%2)*32,1000,64) if r.random() < .5)
    for i, x in enumerate((150,390,630,870)):
        p, g = someone(q, f'Diner {i+1}'); yaw = [20,-16,16,-20][i]; b += G(*stand(x,300,.94,p),pose(p, yaw=yaw, pitch=8, eyes='wide', brow=.05, wear=dict(top=TOPS[q.rng(f'Top {i}').randrange(10)]), on_head=glasses(Body(p['kind']).R,yaw,8) if g else ''))
    b += R(0,398,W,20,mix(wood,'#ffffff',.35))+R(0,418,W,150,mix(wood,'#000000',.35)); col, st_ = q.one('Express', (('#f2c230','#2a4f8f'),('#f4f6f6','#2a62b5'),('#e2483d','#ffffff'),('#3f8a6a','#f2c84b'))); order = ['salmon','tuna','egg','prawn']; r = q.rng('Plates'); r.shuffle(order); pc = ['#d8302a','#2a62b5','#f0b03a','#3f8a5a','#8a5a9a']; r.shuffle(pc)
    m = cut(R(-20,452,1040,26,'#8f9aa1'),R(-20,452,1040,7,'#dfe5e8'),R(-20,478,1040,100,'#5b6268')); c, stc = COATS[q.one('Cat', tuple(COATS))]; slot = q.one('Cat’s seat', (1,0,2)); T_ = sushi_train(col,st_); seats = (-215,20,225)
    def passenger(): return P('M-92 0 Q-98 -34 -76 -36 L82 -36 Q100 -34 94 0Z','#fdfcf6')+''.join(E(-70+i*20,-10-(i%3)*8,7,4,'#e6e2d4') for i in range(8))+G(4,-30,.86,0,cat(c,'loaf',(-.4,-.3),stc))+P('M22 0 L22 -100 L50 -100 L50 0Z','#26352c')
    body = T_+''.join(G(x,-42,1.0,0,passenger()) if i == slot else sushi_plate(x,-40,pc[i],G(0,0,1.08,0,nigiri(order[i]))) for i,x in enumerate(seats)); m += G(X(545),448,1,0,cut(body),flip=s)
    hx = X(545)+(seats[slot]-50)*(-1 if s else 1); by = hx-150*k if 150 < hx-150*k < 850 else hx+150*k; zh, en = q.one('Joke', ((('我兜緊','第三個圈'),'Cat: “This is my third time round.”'),(('唔好攞我','我搭車啫'),'Cat: “Don’t take me. I’m only riding.”'),(('下一站','中環'),'Cat: “Next stop, Central.”'),(('刺身？','我食咗'),'Cat: “The sashimi? I ate it.”'),(('到站','叫醒我'),'Cat: “Wake me at my stop.”'),(('呢碟','非賣品'),'Cat: “This plate is not for sale.”'))); m += bubble(by,186,zh,29,((hx-by)*.62,96))
    ink = q.one('Lanterns', ('#1c1418','#c5281f')); W_ = [['壽','司'],['玉','子'],['刺','身'],['炙','燒'],['手','卷']]; f = R(-20,-10,1040,24,'#4a3020'); lr = q.rng('Words on the lanterns'); lr.shuffle(W_); f += ''.join(cut(lantern(x,88,W_[i],s=.92,ink=ink if i%2 else '#1c1418'),r=3) for i,x in enumerate((70,240,760,930)))
    f += cut(R(-20,532,1040,60,mix(wood,'#ffffff',.25)),R(-20,532,1040,9,mix(wood,'#ffffff',.6))); r2 = q.rng('Empty plates'); n = r2.randint(4,9); f += cut(''.join(P(f'M{X(120)-72} {532-i*13-12} Q{X(120)} {532-i*13+4} {X(120)+72} {532-i*13-12} L{X(120)+34} {532-i*13+2} L{X(120)-34} {532-i*13+2}Z',pc[r2.randrange(5)]) for i in range(n))+E(X(120),532-n*13+1,72,8,'#fbfaf4'))
    sx = X(872); f += cut(R(sx-60,494,120,42,'#23262b',5)+R(sx-60,494,120,8,'#c5281f',4))+cut(R(sx-116,470,38,66,'#3b1f16',8)+R(sx-108,452,22,22,RED,4)+R(sx-112,492,30,28,'#fbf4e0',3))
    z2, e2 = q.one('Card', ((['食完啲碟','唔好收埋'],'Card: “Please do not hide the empty plates.”'),(['芥辣免費','眼淚自理'],'Card: “Wasabi is free. Bring your own tears.”'),(['列車服務','大致正常'],'Card: “Train service is mostly normal.”'),(['請勿餵飼','列車乘客'],'Card: “Please do not feed the passengers.”'),(['壽司轉彎','請扶好豉油'],'Card: “Sushi turning. Please hold your soy sauce.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(480),520,z2,28,'#fff',RED,-1),r=3)

@window('burger', '漢堡', 'Burger shop', 'They ordered two small ones. The two of them have not seen each other since.', '#8a4030', (.06,.36,.72), (0,0,0), ['bur_a','bur_b','bur_c','bur_d'])
def burger_shop(q):
    s, X, k = sides(q); wall = q.one('Wall', ('#b8573c','#d08a3c','#3f6f6a','#7a3a3a')); b = R(0,0,W,H,wall)+R(0,372,W,200,mix(wall,'#000000',.25)); r = q.rng('Pictures on the wall'); gx = X(170)
    for i in range(3):
        for j in range(3): x, y = gx-104+i*104, 44+j*104; b += R(x-46,y-8,92,92,'#fbf1dc',3)+G(x,y+66,.27,0,burger(r.sample(('patty','cheese','lettuce','tomato','egg','onion','bacon'),3)+['patty'])[0])
    mx = X(822); base = r.choice((0,4,8)); M = [('芝士漢堡',58),('雙層漢堡',78),('煎蛋漢堡',68),('煙肉漢堡',72),('細漢堡',888)]; b += R(mx-160,26,320,222,'#1f1c1e',6)+T('餐牌',mx,68,32,'#ffd36a')+''.join(T(n,mx-140,104+i*31,26,'#fff6e0','hei','start')+T(f'${c+base if c != 888 else 48}',mx+140,104+i*31,26,'#ffd36a','hei','end') for i,(n,c) in enumerate(M))
    c, st = COATS[q.one('Cat', tuple(COATS))]; bx = X(q.num('Burger’s place',490,520)); m = ''
    for i, (x, yaw) in enumerate(((236,30),(790,-30))):
        p, g = someone(q, f'Customer {i+1}', ('man','woman','child') if i == 0 else ('woman','man','older_man','older_woman')); yaw *= k; m += G(*stand(X(x),330,1.2,p),cut(pose(p, yaw=yaw, pitch=-14, eyes='wide', brow=.08, wear=dict(top=q.one(f'Customer {i+1}, top', TOPS)), on_head=glasses(Body(p['kind']).R,yaw,-14) if g else '')))
    zh, en = q.one('Joke', ((('由邊度','開始咬？'),'“Where do I start?”'),(('我叫咗','細嗰個㗎'),'“I ordered the small one.”'),(('有冇','梯借？'),'“Could I borrow a ladder?”'),(('對面','有冇人？'),'“Is there anybody on the other side?”'),(('我減緊肥','得一個咋'),'“I’m on a diet. Only one for me.”'),(('上面','凍唔凍？'),'“Is it cold up there?”'))); m += bubble(X(212),150,zh,29,(16*k,84)); m += cut(R(-20,470,1040,120,'#d9a45c'),R(-20,470,1040,13,'#f0c98a'))
    r = q.rng('Filling'); n = q.num('Layers',9,12); parts = []; pool = ['cheese','lettuce','tomato','egg','onion','bacon']
    while len(parts) < n: a = 'patty' if len(parts)%3 == 0 else r.choice([z for z in pool if z != (parts[-1] if parts else '') and z not in parts[-2:]]); parts.append(a)
    o, h = burger(parts); top = q.one('On top', ('flag','cat','flag')); q.used['Filling'] = ', '.join(parts); sc = min(1.12,(420 if top == 'cat' else 462)/h); f = R(-20,534,1040,60,'#6d3a22')+R(-20,534,1040,9,'#a8663c')
    fl = q.one('Flag', (RED,'#2a62b5','#1f7f58','#f0b03a')); f += G(bx,536,sc,q.num('Lean',-2,2),cut((P(f'M0 {-h+6:.0f} L0 {-h-70:.0f}','none','#c9a878',6)+P(f'M3 {-h-68:.0f} L58 {-h-52:.0f} L3 {-h-34:.0f}Z',fl) if top == 'flag' else '')+R(-150,-6,300,10,'#fbf4e0',4)+o)) if top == 'flag' else G(bx,536,sc,0,cut(R(-150,-6,300,10,'#fbf4e0',4)+o))+G(bx,536-h*sc+8,.62,0,cut(cat(c,'sit',(-.5*k,.7),st)))
    f += cut(fries(X(120),538,q.one('Box of fries', (RED,'#2a4f7a','#f0b03a')))); cxg = X(262); f += cut(P(f'M{cxg-34} 430 L{cxg+34} 430 L{cxg+25} 538 L{cxg-25} 538Z','#6a3220d8')+R(cxg-22,444,20,20,'#ffffff50',4)+R(cxg+2,456,20,20,'#ffffff50',4)+P(f'M{cxg+8} 520 L{cxg+22} 392','none',RED,8))
    z2, e2 = q.one('Card', ((['食晒免費','未試過'],'Card: “Finish it and it’s free. Nobody has.”'),(['加高一層 $5','到天花板止'],'Card: “Extra layer $5, up to the ceiling.”'),(['走菜可以','走數唔得'],'Card: “You can skip the lettuce. You can’t skip the bill.”'),(['小心','芝士傾瀉'],'Card: “Beware of falling cheese.”'),(['薯條請分享','漢堡請包車'],'Card: “Share the fries. Hire a van for the burger.”'))); q.say(en, e2)
    return b, m, f+cut(card(X(800),508,z2,28,GOLD,INK,2),r=3)

def shoot(cmd):
    """Chrome now and then hangs while starting. A sheet takes a few seconds, so give up after thirty and try again."""
    for left in (2, 1, 0):
        try: return subprocess.run(cmd, check=True, capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            if not left: raise
def sheet(jobs, size, box):
    """Draw several pictures in one go, one below the other. Starting Chrome is the slow part. jobs: (file name, drawing)."""
    from PIL import Image
    w, h = size; tag = jobs[0][0]; page, prof, png = OUT/f'{tag}_sheet.html', OUT/f'profile_{tag}', OUT/f'{tag}_sheet.png'; OUT.mkdir(parents=True, exist_ok=True)
    own = lambda t, n: re.sub(r'url\(#', f'url(#n{n}_', re.sub(r'id="', f'id="n{n}_', t))    # names inside a drawing must not clash with the next drawing
    page.write_text('<!doctype html><meta charset="utf-8"><style>*{margin:0}body{background:transparent}svg{display:block}</style>'+''.join(own(x if x.startswith('<svg') else svg(defs()+x), n) for n, (_, x) in enumerate(jobs)))
    shoot([CHROME,'--headless=new','--disable-gpu','--hide-scrollbars','--default-background-color=00000000',f'--window-size={w},{h*len(jobs)}',f'--user-data-dir={prof}',f'--screenshot={png}',page.as_uri()])
    im = Image.open(png).convert('RGBA'); assert im.size == (w, h*len(jobs)), im.size
    for n, (name, _) in enumerate(jobs):
        c = im.crop((0, n*h, w, n*h+h))
        if name.endswith('_front') or re.search(r'_mid\d*$', name):
            # colour the see-through part cream too, so that no dark line shows around the cut-outs
            a = c.getchannel('A'); z = Image.new('RGBA', c.size, (255,246,224,255)); z.alpha_composite(c); z.putalpha(a); c = z
        c.save(OUT/f'{name}.png', compress_level=1)
    page.unlink(); png.unlink(); shutil.rmtree(prof, ignore_errors=True)
def make(kind, seed): q = Pick(kind, seed); return WIN[kind]['fn'](q), q
def layers(kind, seed, three): return [(f'{kind}_{seed}_{n}', x) for n, x in zip(('back','mid','front'), three) if x]
def draw_all(jobs, size=(1600,896), n=6):
    with ThreadPoolExecutor(5) as p: list(p.map(lambda i: sheet(jobs[i:i+n], size, None), range(0, len(jobs), n)))
# board and letter colours. Dried goods and medicine: every pair recorded in the street survey. The others: our own, after the photos
BOARDS = {'roast':[('#1b1b1f','#fff6e0'),('#b3282c','#f7c948'),('#f1ead8','#b3282c')],'bakery':[('#c22a2a','#ffffff'),('#f4ead2','#8a4518'),('#1f7f58','#ffffff')],'laundry':[('#2466ad','#ffffff'),('#1c1c1c','#7ac943'),('#e6dc35','#b3282c')],'clocks':[('#3a3f44','#ffffff'),('#e9e6de','#a8262a'),('#24382f','#d8b04a')],
 'optician':[('#f1f1ec','#d33a2c'),('#1d2a5a','#ffffff'),('#1f7f78','#ffffff')],'salon':[('#d9621f','#ffe27a'),('#f1f1ec','#2a5f8a'),('#2d6a62','#ffffff')],'restaurant':[('#8b1f22','#f2c84b'),('#e6e2d8','#a8262a'),('#1f4a3c','#f2c84b')],'cafe':[('#1f5a4c','#f4ead2'),('#d9d2c2','#6d3a1f'),('#f1ead8','#d9621f')],'noodle':[('#b3282c','#f2c84b'),('#f4e2a8','#8a3a1c'),('#3a2a18','#e8c860')],'dimsum':[('#f4f6f0','#1f7f58'),('#8b1f22','#f2c84b'),('#3a2418','#f2dca8')],'italian':[('#2a1614','#ff6a5a'),('#1f4a3c','#f4ead2'),('#f1ead8','#a8262a')],'sushi':[('#5a3a26','#fbf4e0'),('#1c1418','#ffffff'),('#d9b98a','#1c1418')],'burger':[('#c9603c','#fff6e0'),('#f1e4c8','#c5281f'),('#23262b','#f0b03a')],'exchange':[('#c5281f','#f7d338'),('#f2b81e','#a8262a'),('#5a3a1c','#f2c84b')],'fashion':[('#c9b4d6','#2f7f6a'),('#e8506a','#ffffff'),('#26262c','#f4ead2')],'wine':[('#5a2028','#f2dca8'),('#2c343c','#e6dcc0'),('#3a2418','#d9b04a')],'clinic':[('#ffffff','#1f7f58'),('#eef4f6','#2466ad'),('#1f7f78','#ffffff')],
 'grocery':[('#f2c84b','#a8262a'),('#1f7f58','#ffffff'),('#c5281f','#ffffff')],'tea':[('#3a2018','#e8c860'),('#1f4a3c','#f2dca8'),('#8f2430','#f2c84b')],'jewellery':[('#a81c26','#f2c84b'),('#f1ead8','#a8262a'),('#1c1418','#f2c84b')],'antiques':[('#d8301e','#1c1418'),('#f6f6f2','#1c1418'),('#3a2418','#d9b04a')],'bar':[('#1c1418','#ffb25a'),('#4a1c2a','#f2c84b'),('#14242c','#8fe0d8')]}
TRADE = {'dried_seafood':('海味','DRIED SEAFOOD'),'herbs':('藥行','CHINESE MEDICINE'),'roast':('燒臘','ROAST MEAT'),'bakery':('餅店','CAKE SHOP'),'laundry':('洗衣','LAUNDRY'),'clocks':('錶行','WATCH CO.'),'optician':('眼鏡公司','OPTICAL CO.'),'salon':('理髮','BARBER SHOP'),'restaurant':('海鮮酒家','SEAFOOD RESTAURANT'),'cafe':('茶餐廳','CAFE'),'noodle':('粥麵','CONGEE & NOODLES'),'bar':('酒吧','BAR'),'dimsum':('點心','DIM SUM'),'italian':('意大利餐廳','ITALIAN RESTAURANT'),'sushi':('壽司','SUSHI'),'burger':('漢堡','BURGERS'),'exchange':('找換店','MONEY EXCHANGE'),'fashion':('時裝','FASHION'),'wine':('酒行','WINES & SPIRITS'),'clinic':('醫務所','MEDICAL CLINIC'),'grocery':('雜貨','GROCERY'),'tea':('茶莊','TEA MERCHANT'),'jewellery':('金行','JEWELLERY & GOLD'),'antiques':('古玩','ANTIQUES')}
def recorded_boards():
    o = {k: list(v) for k, v in BOARDS.items()}
    for f in sorted((ROOT/'tools/source/city/frontage').glob('*.json')):
        for side_ in json.loads(f.read_text())['sides'].values():
            for b in side_['bays']:
                g = b.get('sign') or {}; c = (g.get('board'), g.get('text'))
                if b.get('trade') in ('dried_seafood','herbs') and all(c) and c not in o.setdefault(b['trade'], []): o[b['trade']].append(c)
    return o
def names(versions=count):
    """A made-up name for each shop. The two lucky characters must not start or sit inside any real shop name we know, and no two shops share them."""
    sys.path.insert(0, str(ROOT/'tools/city/neon')); import shop_names as sn
    n, real, out, bc, had = sn.Names(41), sn.taken()[0], {}, recorded_boards(), set(); jobs = [(v, i, k) for i, k in enumerate(WIN) for v in range(max(versions(k), 22 if k == 'restaurant' else 0))]   # seafood once had 22 versions: their names stay reserved so that no other shop changes its name
    for v, _, k in sorted(jobs, key=lambda j: (2 if j[2] in PART_OF else j[2] not in FIRST or j[0] > 5, j[0], j[1])):
        for i in range(400):
            r = n.make('hardware', 0, f'{k}{v}{i}')
            if r['stem'] not in had and not any(r['stem'] in x for x in real): break
        else: raise RuntimeError('no free name')
        had.add(r['stem']); bg, fg = Pick(k, v).one('Name board', bc[k]); zh, en = TRADE[k]; out[f'{k}_{v}'] = dict(zh=r['stem']+zh, en=r['stem_en']+' '+en, bg=bg, fg=fg)
    return {k: x for k, x in out.items() if int(k.rsplit('_',1)[1]) < versions(k.rsplit('_',1)[0])}
def board(key, n):
    """The name board: realistic, as agreed. No jokes up here."""
    en = n['en'].replace('&','&amp;'); return f'{key}_board', f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 180" width="1600" height="288">{R(0,0,1000,180,n["bg"])}{R(0,0,1000,8,"#ffffff30")}{R(0,170,1000,10,"#00000040")}{T(n["zh"],500,112,98 if len(n["zh"]) < 7 else 88,n["fg"],"wei" if key.rsplit("_",1)[0] in ("dried_seafood","herbs","roast","restaurant","dimsum","noodle","tea","jewellery","antiques") else "hei","middle","letter-spacing=\"20\"")}{T(en,500,156,29,n["fg"],"en","middle","letter-spacing=\"3\"")}</svg>'
def info(): return [{k: x for k, x in w.items() if k != 'fn'} for w in WIN.values()]
def settings(versions=count):
    """What each version of each shop says and which random settings it got."""
    o = {}
    for k in WIN:
        for v in range(versions(k)): q = make(k, v)[1]; o[f'{k}_{v}'] = dict(said=q.said, used={a: b if isinstance(b, (int,str,bool)) else str(b) for a, b in q.used.items()}, ways=q.ways)
    return o
if __name__ == '__main__':
    a = sys.argv[1:]; n = count
    if '--versions' in a: i = a.index('--versions'); n = lambda k, t=int(a[i+1]): t; del a[i:i+2]
    jobs = [x for k in (a or WIN) for v in range(n(k)) for x in layers(k, v, make(k, v)[0])]; draw_all(jobs); N = names(n)
    draw_all([board(k, x) for k, x in N.items() if k.rsplit('_',1)[0] in (a or WIN)], (1600,288), 18)
    (OUT/'windows.json').write_text(json.dumps(dict(deep=DEEP, windows=info(), versions={k: n(k) for k in WIN}, names=N), ensure_ascii=False, indent=1)); print(len(jobs), 'layers')
