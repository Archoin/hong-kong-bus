"""The tall panel of every shop window design: for street windows beside steps, for narrow shop fronts and for the further fronts of a big shop.

  python tools/city/windows/panels.py                    draw the three panels of version A of every design
  python tools/city/windows/panels.py bar_3 tea_0        only these shops

A panel belongs to a shop. It uses the wall, the people, the clothes and the colours that windows.py dealt to that shop number, and tells what
happens next: three small jokes for each design, so that no joke comes twice in one shop.
A picture is 500 x 560 units. Openings differ in width, so a panel shows the middle of its picture, and only the middle 200 units are always seen:
people, speech and cards stay there. Goods fill the rest.
"""
import json, sys
from windows import *
from windows import STONE
PW, SAFE = 500, 200; C0 = PW//2
PANEL = {}
def panel(kind):
    def add(fn): PANEL[kind] = fn; return fn
    return add
def part(b, x0): return G(-x0, 0, 1, 0, b)                       # the piece of the wide wall from x0 on
def goes(q, a, z): return z if q.used['Side'] == 'right' else a     # the wide window may be mirrored: which piece of its wall has nobody in it
def person(q, name, kinds, x=C0, y=262, s=1.16, yaw=0, pitch=0, eyes='wide', brow=.04, on='', tilt=0, **wear):
    p, g = someone(q, name, kinds); R0 = Body(p['kind']).R
    return G(*stand(x, y, s, p, tilt), cut(pose(p, yaw=yaw, pitch=pitch, eyes=eyes, brow=brow, wear={'low': '#3a3d46', **wear}, on_head=(glasses(R0, yaw, pitch) if g else '')+on)))
ALL = ('man','woman','older_man','older_woman')
def counter(c, y=462, hi=None): return cut(R(-20,y,540,130,c), R(-20,y,540,13,hi or mix(c,'#ffffff',.3)))
def say(y, zh, tail=(0,64), think=False, size=28, x=C0): return bubble(x, y, zh, size, tail, think)
def note(y, zh, bg='#fff7d6', fg=RED, size=26, rot=-2, x=C0): return cut(card(x, y, zh, size, bg, fg, rot), r=3)
def u(q, name, other): v = q.used.get(name); return v if v is not None else other

@panel('dried_seafood')
def _(q, b, g):
    r = q.rng(f'Panel {g} fish'); tone = ['#c9b78f','#b9b3a0']; b = part(b, (0, 490, 250)[g])
    f = R(-10,14,520,14,'#4b555c')+''.join(G(x,140+r.randrange(16),.92,round(r.uniform(-3,3),1),cut(salted_fish(tone[i%2],1.,1.05,i == 3))) for i, x in enumerate((36,124,376,464)))
    m = counter('#9c5f33')
    if g == 0: m += G(C0,466,1.18,0,cut(a_cat(q,'sit',(-.7,-.6))))+cut(G(C0+92,452,.8,0,P('M-46 0 L34 0 M-30 -13 L-30 13 M-14 -15 L-14 15 M2 -13 L2 13 M18 -9 L18 9','none','#fbf7ea',7)+P('M32 -16 L58 0 L32 16Z','#fbf7ea')+C(42,-2,3,INK)),r=3); z, e = ('少咗條魚？','關我咩事'), 'Cat, beside a fishbone: “A fish is missing? Nothing to do with me.”'
    if g == 1:
        c1, c2 = u(q,'Live fish',('#ff8f3a','#ff7b2e')); m += G(C0,460,1.18,0,cut(E(0,-62,84,70,'#cdeefa'),R(-66,-140,132,16,'#cdeefa',8),E(0,-46,72,48,'#8fd4f0'),G(4,-58,1,0,P('M34 0 Q66 -26 62 0 Q66 26 34 0Z',c2),E(0,0,40,27,c1),eyes(-14,-8,12,12,(0,-.7)),P('M-14 11 Q-8 15 -2 11','none',INK,4)),P('M-46 -96 Q-58 -70 -52 -44','none','#ffffff',7))); z, e = ('我申請咗','調去水族館'), 'Fish: “I have asked for a transfer to the aquarium.”'
    if g == 2: m += G(C0,408,1.2,0,cut(a_cat(q,'head',(0,.2))))+cut(P(f'M{C0-108} 580 L{C0-96} 444 Q{C0} 410 {C0+96} 444 L{C0+108} 580Z','#e9e2cf')+E(C0,446,96,24,'#e88a5a')+''.join(E(C0-72+i*18,440+(i%3)*7,12,7,'#f5a878') for i in range(9))); z, e = ('我係','一隻蝦乾'), 'Cat in a sack of dried shrimp: “I am a dried shrimp.”'; f += note(512,['蝦乾','$88/斤'])
    return b, m+say((98,132,220)[g],z,(0,(60,78,84)[g])), f+(note(520,(['鹹魚 今日醒'],['觀賞魚','不設試食'])[g],rot=2) if g < 2 else ''), e

@panel('herbs')
def _(q, b, g):
    x0 = 0 if q.used['Open drawer'][0] >= 5 and q.used['Side'] == 'left' or q.used['Open drawer'][0] <= 3 and q.used['Side'] == 'right' else 488; b = part(b, x0); juice = q.used['Jar liquid']; c1, c2 = q.used['Trim']
    def jar_(x, k, s=.8): return G(x,566,s,0,cut(R(-78,-244,156,246,juice,20),R(-84,-266,168,30,'#b3282c',8),G(0,-114,1.16,0,ginseng(q.rng(f'Panel jar {g} {k}'))),R(-62,-216,12,180,'#ffffff90',6)))
    top, ap = q.used['Top'], q.used['Apron']; m = ''
    if g == 0: m = person(q,'Shopkeeper',ALL,y=286,pitch=14,eyes='shut',tilt=-7,top=top,apron=ap)+T('Z',C0+96,214,44,'#fff6e0','en')+T('z',C0+124,182,30,'#fff6e0','en'); z, e, c = ('安神茶','真係有效'), 'Shopkeeper, fast asleep: “The calming tea really works.”', ['試飲中','請輕聲']
    if g == 1: m = G(C0,470,1.22,0,cut(a_cat(q,'sit',(.1,.2)))); z, e, c = ('貓草呢？','我朋友要'), 'Cat: “Any catnip? It’s for a friend.”', ['貓草','（賣晒）']
    if g == 2: m = person(q,'Patient',ALL,y=276,pitch=-6,brow=.09,on=drop(44,-52)+drop(-50,-44),top=q.one('Patient, top',TOPS)); z, e, c = ('苦到我','見到阿嫲'), 'Customer: “So bitter that I saw my grandmother.”', ['加糖','加十蚊']
    m += counter('#7c3f1c'); f = jar_(52,0)+jar_(448,1)+R(-10,0,520,34,c1)+''.join(G(4+i*82,34,.62,0,P('M-46 0 L46 0 L0 34Z',c2)) for i in range(7))
    return b, m+say(104,z,(0,70)), f+note(506,c,'#fff3cf',size=28), e

@panel('roast')
def _(q, b, g):
    b = part(b, goes(q,0,500)); r = q.rng(f'Panel {g} rail'); hang = [('goose','char siu'),('chicken','pork'),('goose','chicken')][g]; f = R(-10,16,520,16,'#aeb7bd'); m = counter('#b9c2c8')
    top = lambda k: {'goose':goose,'chicken':lambda: goose('#e9b64a','#fbe08e'),'char siu':lambda: char_siu(q.rng(f'Panel {g} meat'),3),'pork':lambda: siu_yuk(q.rng(f'Panel {g} meat'))}[k]()
    for i, x in enumerate((46,132,368,454)): k = hang[(i+i//2)%2]; f += G(x,204+r.randint(-4,8),1.0,round(r.uniform(-2.5,2.5),1),cut(hook(-186,-140 if k in ('goose','chicken') else -124)+top(k)))
    if g == 0: f += G(C0,204,1.0,0,cut(hook(-186,-120)))+note(196,['去咗飲茶','兩點返'],size=28,rot=3); m = G(C0,470,.98,0,cut(a_cat(q,'sit',(0,-1))))+m; z, e, c = None, 'An empty hook with a card: “Gone for tea. Back at two.” The cat looks up at it.', ['今日 走甩一隻']
    if g == 1: m = person(q,'Cook',('man','woman','older_man'),y=282,yaw=-16,pitch=-8,brow=.07,on=drop(48,-54),top=q.used['Top'],apron=q.used['Apron'])+m; z, e, c = ('又數漏咗','由頭嚟過'), 'Cook: “Lost count. Start again.”', ['點貨中','唔好同我講嘢']
    if g == 2: m = G(C0,356,1.12,3,cut(rubber_duck()))+m; z, e, c = ('我淨係','嚟坐冷氣'), 'Rubber duck: “I only came in for the air-con.”', ['唔係燒鴨']
    return b, m+(say(110,z,(0,(0,66,72)[g])) if z else ''), f+note(516,c,'#fff7d6',size=26,rot=2), e

@panel('bakery')
def _(q, b, g):
    b = part(b, goes(q,0,500)); c = q.used['Awning']; crust, slash = LOAVES[q.used['Loaf']]; m = counter('#d99a55',hi='#f0bb7a')
    if g == 0: m += cut(''.join(bun(C0+dx,450-j*46,1.06) for j, row in enumerate(((-84,0,84),(-42,42))) for dx in row))+G(C0+14,372,.98,0,cut(cat(crust,'loaf',(0,.3),slash,0,mix(crust,'#ffffff',.55)))); z, e, k = ('我係','最頂嗰個'), 'Cat on a pile of buns: “I’m the one on top.”', ['菠蘿包','$9 一個']
    if g == 1: p, _g = someone(q,'Baker',('woman','man','older_man','older_woman')); R0 = Body(p['kind']).R; m = person(q,'Baker',('woman','man','older_man','older_woman'),y=296,brow=.06,on=G(0,-R0*1.0,1.5,0,tart(0,0,1.5)),top=q.used['Top'],apron=q.used['Apron'])+m; z, e, k = ('望咩？','新制服嚟㗎'), 'Baker with an egg tart for a hat: “What? It’s the new uniform.”', ['蛋撻','連帽發售']
    if g == 2: m += cut(R(C0-104,382,208,78,'#fbe3e6',12),R(C0-104,382,208,20,'#fff',10),R(C0-74,316,148,68,'#fbe3e6',12),R(C0-74,316,148,18,'#fff',9),''.join(C(C0-88+i*35,424,8,RED) for i in range(6)))+''.join(R(C0-68+i*13,270+(i%2)*6,6,48,['#e2483d','#2f6fb0','#f7c948'][i%3],2)+P(f'M{C0-65+i*13} {270+(i%2)*6} q-8 -11 0 -22 q8 11 0 22Z','#ffb03a') for i in range(11)); z, e, k = None, 'A birthday cake with a forest of candles. Card: “Birthday cake. Candles charged separately.”', ['生日蛋糕','蠟燭另計']
    f = cut(''.join(tart(x,540,1.0) for x in (36,112,388,464)))+R(-10,0,520,28,'#fff')+''.join(P(f'M{i*84-10} 24 Q{i*84+32} 70 {i*84+74} 24Z',[c,'#fff'][i%2]) for i in range(7))
    return b, m+(say(122,z,(0,66)) if z else ''), f+note(512,k,'#fff7d6',size=28), e

@panel('laundry')
def _(q, b, g):
    b = part(b, (0,496,250)[g]); r = q.rng(f'Panel {g} shirts'); cols = [('#fff','#d5deea'),('#f6a5b5','#e07f95'),('#9fd0f0','#6fa9d0'),('#ffe08a','#e0b84a'),('#b9e0b0','#86bd7a')]; r.shuffle(cols); f = R(-10,18,520,13,'#9aa4ab'); m = ''
    side = lambda s=.82: ''.join(G(x,124,s,round(r.uniform(-2,2),1),cut(shirt(*cols[i]))) for i, x in enumerate((60,440)))
    if g == 0: m = cut(washer(C0-118,262,236,ins='',glow='#7fc6e8'))+G(C0,262+236*.61,.98,0,a_cat(q,'head',(.2,-.2)))+''.join(C(C0+dx,262+236*.61+dy,rr,'#ffffffcc') for dx,dy,rr in ((-58,44,16),(-30,60,18),(4,64,17),(38,56,18),(60,36,14))); f += side(); z, e, k = ('我自己','行入嚟㗎'), 'Cat inside the machine: “I walked in by myself.”', ['溫柔洗','三十度']
    if g == 1: f += side()+G(C0,136,1.36,0,cut(P('M0 -84 L0 -40','none','#8c959c',5)+R(-9,-48,18,24,'#d9a45c',3)+P('M-22 -30 L22 -30 L22 40 L58 62 Q62 88 32 88 L-14 74 Q-26 66 -24 40Z','#e2483d')+P('M-22 -12 L22 -12','none','#fff',8))); m = G(C0,564,.98,0,cut(a_cat(q,'sit',(0,-1)))); z, e, k = None, 'One sock on the line. Card: “Seeking partner. Left foot, single, clean.”', ['徵友：左腳','單身 乾淨']
    if g == 2: f += side(.82)+G(C0,122,.46,0,cut(shirt('#e2483d','#a8262a'),r=6)); m = person(q,'Customer',('man','older_man'),y=340,pitch=-14,brow=.09,top=q.used['Shirt']); z, e, k = ('洗之前','係大碼㗎'), 'Customer, under a very small shirt: “It was a large before you washed it.”', ['縮水免費']
    return b, m+(say((232,0,222)[g],z,(0,58)) if z else ''), f+note(526 if g != 1 else 304,k,'#fff',"#2a6fb5",size=27), e

@panel('clocks')
def _(q, b, g):
    b = R(0,0,PW,H,q.used['Wall'])+''.join(R(x*50,0,25,H,'#ffffff30') for x in range(10)); r = q.rng(f'Panel {g} times'); rims = ['#8a5327','#b3282c','#2a4f7a','#3f6f5f']; b += ''.join(clock(x,y,46,r.randint(1,12),r.randrange(0,60,5),rim=rims[i%4]) for i,(x,y) in enumerate(((52,96),(448,110),(48,250),(452,262),(60,400),(440,410))))
    w = '#6d4527'; m = ''
    if g == 0: m = cut(P(f'M{C0-128} 236 L{C0} 146 L{C0+128} 236Z','#5a3622'),R(C0-104,232,208,232,w,6),R(C0-46,246,92,84,'#2a1610',8))+G(C0,296,.74,0,a_cat(q,'head',(0,.2)))+cut(clock(C0,396,56,10,8,rim='#d9a441'),r=3)+P(f'M{C0-60} 464 L{C0-60} 540 M{C0+60} 464 L{C0+60} 520','none','#c9a03a',5)+E(C0-60,540,13,22,'#8a5a30')+E(C0+60,520,13,22,'#8a5a30'); z, e, k = ('布穀…','係咪咁叫？'), 'Cat in the cuckoo clock: “Cuckoo… is that how it goes?”', None
    if g == 1: m = person(q,'Repairer',ALL,y=276,eyes='shut',pitch=14,tilt=6,top='#e4e0d4',apron='#4a4f5a')+counter('#7a4a2c')+T('Z',C0-104,206,44,'#5a6fb0','en')+T('z',C0-126,172,30,'#5a6fb0','en'); z, e, k = ('五分鐘後','叫醒我'), 'Watchmaker, asleep: “Wake me in five minutes.”', ['五分鐘','由尋日計起']
    if g == 2: m = cut(C(C0,250,122,'#8a5327')+C(C0,250,108,'#fffaf0')+''.join(P(f'M{C0+math.sin(a*math.pi/6)*96:.0f} {250-math.cos(a*math.pi/6)*96:.0f} L{C0+math.sin(a*math.pi/6)*82:.0f} {250-math.cos(a*math.pi/6)*82:.0f}','none',INK,7) for a in range(12))+C(C0,250,9,INK))+counter('#7a4a2c')+G(C0+74,466,.62,0,cut(a_cat(q,'loaf',(-.4,-.6)))); z, e, k = None, 'A clock without hands. Card: “The only one that is never wrong.”', ['唯一一個','從來冇錯']
    f = cut(R(-20,520,540,70,'#5a3622'),R(-20,520,540,8,'#8a5a30')); f += note(496 if g else 516,k,rot=-2) if k else ''
    return b, m+(say(92 if g else 82,z,(0,70 if g else 60)) if z else ''), f, e

@panel('optician')
def _(q, b, g):
    c = u(q,'Wall','#f3e2b0'); c = c if isinstance(c,str) else c[0]; b = R(0,0,PW,H,c)+''.join(R(0,y,PW,9,'#ffffff90') for y in (120,226,332)); r = q.rng(f'Panel {g} frames'); F = ['#1d2a5a','#b3282c','#1f7f58','#c9822a','#33333c','#7a4fa0']
    b += ''.join(specs(x,y-20,22,30,r.choice(F),7) for y in (120,226,332) for x in (54,160,340,446)); m = ''
    if g == 0: m = cut(R(C0-100,50,200,400,'#fffdf4',6))+''.join(T(t,C0,y,s,INK) for t,y,s in (('睇到',140,82),('呢行',222,64),('就唔使',286,46),('買眼鏡',338,38),('（買啦）',384,27),('多謝晒',414,16),('你真係好眼力',432,9)))+counter('#6a5a4a',466); z, e, k = None, 'Eye chart: “If you can read this line you don’t need glasses. (Buy some.) Thank you. You really have good eyes.”', ['免費驗眼','睇完先走']
    if g == 1: m = G(C0,470,1.3,0,cut(a_cat(q,'sit',(0,-.1))+specs(0,-146,36,42,q.one('Panel cat’s frames',F),10,'#ffffff40')))+counter('#6a5a4a',466); z, e, k = ('終於睇清','你有幾大隻'), 'Cat in big glasses: “Now I can see how big you are.”', ['貓都啱戴']
    if g == 2: p, _g = someone(q,'Panel customer',ALL); R0 = Body(p['kind']).R; m = person(q,'Panel customer',ALL,y=278,brow=.08,on=specs(0,-R0*.78,24,30,'#b3282c',7)+specs(0,-R0*1.1,24,30,'#1f7f58',7),top=q.one('Panel customer, top',TOPS))+counter('#6a5a4a',466); z, e, k = ('有冇見到','我副眼鏡？'), 'Customer with two pairs on the forehead: “Have you seen my glasses?”', ['失物認領']
    f = cut(''.join(specs(x,524,25,32,F[i%6],8) for i,x in enumerate((60,440))),r=3)
    return b, m+(say(88,z,(0,66)) if z else ''), f+note(512,k,'#d92b2b','#fff3c9'), e

@panel('salon')
def _(q, b, g):
    wall, tile = q.used['Wall']; b = R(0,0,PW,H,wall)+''.join(R(x*84,380,80,180,['#fff',tile][x%2]) for x in range(7))+R(40,40,420,330,q.used['Mirror frame'],18)+R(56,56,388,298,'#dff3f6',10)+P('M96 354 L250 60 L310 60 L156 354Z','#ffffff70'); m = ''; seat = q.used['Chair']
    if g == 0: m = cut(R(C0-100,330,200,240,seat,26))+person(q,'Panel customer',('older_woman','woman'),y=290,eyes='shut',pitch=6,top='#ffffff',low='#ffffff')+cut(P(f'M{C0-104} 268 Q{C0-108} 148 {C0} 146 Q{C0+108} 148 {C0+104} 268 Q{C0} 232 {C0-104} 268Z','#c9d3d9')+P(f'M{C0-74} 214 Q{C0-60} 176 {C0-22} 170','none','#ffffff',9)+R(C0-12,118,24,34,'#8f9aa1',4)); z, e, k = ('焗咗三日','應該得喇'), 'Under the dryer: “Three days. That should do it.”', ['電髮 $280','包飯盒']
    if g == 1: hc = '#fdfdf8'; m = cut(R(C0-100,330,200,240,seat,26))+G(C0,560,1.5,0,cut(a_cat(q,'sit',(0,.2))+''.join(C(math.cos(a*.5)*50,-168+math.sin(a*.5)*30-14,20,'#f4ead0') for a in range(6,13)))); z, e, k = ('淨係','修一修毛'), 'Cat in a curly wig: “Just a trim, please.”', ['剪毛','九條命 九折']
    if g == 2: m = person(q,'Barber',ALL,y=278,pitch=-4,brow=.08,on=drop(-46,-48),top=q.used['Coat'],extra=R(14,-172,30,32,'#dfe7ea',4)); z, e, k = ('隻耳？','會長返㗎'), 'Barber: “Your ear? It’ll grow back.”', ['耳仔','暫時代管']
    pole = lambda x: cut(R(x-24,90,48,330,'#fff',22)+f'<clipPath id="pp{x}{g}"><rect x="{x-20}" y="116" width="40" height="280"/></clipPath><g clip-path="url(#pp{x}{g})">'+''.join(P(f'M{x-50} {150+i*40} L{x+50} {100+i*40}','none',[RED,'#2a62b5'][i%2],13) for i in range(9))+'</g>'+R(x-28,82,56,34,'#c3ccd2',12)+R(x-28,394,56,34,'#c3ccd2',12))
    f = pole(48)+pole(452)+cut(R(-20,532,540,60,'#8a5327'))
    return b, m+say(92,z,(0,60)), f+note(506,k), e

@panel('restaurant')
def _(q, b, g):
    b = part(b, (0,500,0)[g]); r = q.rng(f'Panel {g} tank'); m = '<rect x="-20" y="-20" width="540" height="600" fill="#3fa79a" fill-opacity=".20"/>'; kinds = ['spotted grouper','banded grouper','red grouper','pomfret']
    if g == 0: m += G(C0,404,1.24,0,cut(king_crab(r))); z, e, k = ('今日','我唔開工'), 'Crab: “I’m off duty today.”', ['蟹 放年假']
    if g == 1: m += G(C0,300,1.02,-3,cut(grouper(u(q,'Big fish','spotted grouper'),r))); z, e, k = ('侍應！','條數計錯'), 'Fish: “Waiter! This bill is wrong.”', ['魚都識計數']
    if g == 2: m += ''.join(C(C0+r.randint(-70,70),y,r.randint(6,15),'#ffffff66','stroke="#ffffffcc" stroke-width="3"') for y in range(120,440,26)); z, e, k = None, 'An empty tank. Card: “Gone swimming.”', ['去咗游水']; m += note(276,['呢缸魚','去咗游水'],'#fff7d6',size=34,rot=-4); k = ['好快返嚟']
    m += ''.join(G(x,y+r.randint(-14,14),.46,r.randint(-8,8),cut(grouper(kinds[(i+g)%4],r),r=3),flip=i%2 == 0) for i,(x,y) in enumerate(((56,190),(446,236),(60,392))) if g != 2)
    f = R(-20,-10,540,34,'#aeb7bd')+R(-20,20,540,5,'#7f8a91')+R(-20,498,540,80,'#8f9aa1')+R(-20,498,540,10,'#c3ccd2')+''.join(C(x+r.randint(-14,14),y,r.randint(4,11),'#ffffff66','stroke="#ffffffcc" stroke-width="3"') for x in (30,470) for y in range(60,470,30))
    return b, m+(say((160,120)[g],z,(0,(92,76)[g])) if z else ''), f+note(526,k,RED,'#fff3c9',size=27,rot=0), e

@panel('cafe')
def _(q, b, g):
    b = part(b, (0,496,240)[g]); booth = q.used['Booth']; m = cut(R(-60,270,200,330,booth,26),R(360,270,200,330,booth,26)); f = ''
    ice = lambda x, s=1: G(x,552,s,0,cut(P('M-38 -154 L38 -154 L29 0 L-29 0Z','#e7a24ae6')+R(-26,-138,22,22,'#fff6e0b0',4)+R(2,-122,22,22,'#fff6e0b0',4)+C(-6,-78,20,'#f7e06a')+C(-6,-78,13,'#fbf0a8')+P('M14 -12 L26 -202','none','#e2483d',8)))
    if g == 0: m += G(C0,472,1.24,0,cut(a_cat(q,'sit',(0,.1))))+counter('#e9eef0',hi='#aeb7bd'); f = ice(58,1.3)+ice(442,1.3); z, e, k = ('走冰 走甜','唔好走貓'), 'Cat: “No ice, no sugar. But keep the cat.”', ['凍檸茶 $24']
    if g == 1: m += person(q,'Customer',ALL,y=280,pitch=6,eyes='wide',brow=.09,on=drop(48,-50),top=q.used['Top'])+counter('#e9eef0',hi='#aeb7bd'); f = ice(58)+cut(E(440,548,70,13,'#fffdf6'))+cut(tart(420,522)+tart(468,522)); z, e, k = ('我個快餐','有幾快？'), 'Customer: “How fast is the fast set?”', ['快餐','慢慢等']
    if g == 2: m += counter('#e9eef0',hi='#aeb7bd')+cut(''.join(bun(C0+(-1)**i*7,446-i*46,1.3) for i in range(5))); z, e, k = None, 'A tower of pineapple buns. Card: “Buy five, one falls down free.”', ['菠蘿油 $18','買五個 跌一個']; m += G(C0,232,.7,0,cut(a_cat(q,'sit',(.2,.9)))); f = ice(50)
    return b, m+(say(108,z,(0,64)) if z else ''), f+note(512,k,GOLD,INK), e

@panel('noodle')
def _(q, b, g):
    b = part(b, goes(q,(0,20,0)[g],480)); NC, ND = q.used['Noodle']; bowl = q.used['Bowl']; line = lambda d, w=11: P(d,'none',ND,w+5)+P(d,'none',NC,w); m = f = ''
    one = lambda y, s=1: G(C0,y,s,0,P('M-96 -52 Q-90 0 -40 4 L40 4 Q90 0 96 -52 Q0 -30 -96 -52Z',bowl)+P('M-86 -30 Q0 -8 86 -30','none','#ffffff' if bowl != '#f3efe6' else RED,5))
    if g == 0: m = person(q,'Customer',(*ALL,'child'),y=276,eyes='happy',top=u(q,'Customer’s top',TOPS[0]))+counter('#d9c9a8'); f = cut(''.join(G((-1)**i*4,0,1,0,one(560-i*30,.92)) for i in range(4))); z, e, k = ('再嚟','半碗啦'), 'Customer behind a stack of bowls: “Just half a bowl more.”', None
    if g == 1: m = person(q,'Cook',ALL,y=300,pitch=-14,brow=.07,top=q.used['Cook’s top'],apron=q.used['Apron'])+counter('#d9c9a8')+''.join(line(f'M{x} -10 Q{x+10} 160 {x-4} 300 Q{x-8} 400 {C0+(x-C0)*.6:.0f} 470',8) for x in (24,60,100,400,440,476)); z, e, k = ('條麵','仲未到尾'), 'Cook, with noodles hanging from the ceiling: “Still no end in sight.”', ['拉麵','拉咗三日']
    if g == 2: m = G(C0,470,1.26,0,cut(a_cat(q,'sit',(.6,.3))))+line(f'M{C0-5} 314 Q{C0-30} 390 {C0-22} 470',7)+line(f'M{C0+5} 314 Q{C0+26} 400 {C0+18} 470',7)+counter('#d9c9a8'); f = cut(one(560,1.1)); z, e, k = ('麵？','乜嘢麵？'), 'Cat with noodles hanging from its mouth: “Noodles? What noodles?”', None
    f += cut(''.join(P(f'M{58+i*12} {392+i%2*8} L{52+i*15} 500','none','#8a5327',6) for i in range(4))+R(32,470,86,110,'#c9a878',8)); 
    return b, m+say(104,z,(0,66)), f+(note(512,k,RED,'#fff3c9',size=28) if k else ''), e

@panel('bar')
def _(q, b, g):
    wood, glow = q.used['Light']; b = R(0,0,PW,H,wood)+''.join(R(0,y-104,PW,108,mix(wood,glow,.42))+R(0,y,PW,10,mix(glow,'#ffffff',.3)) for y in (150,280)); r = q.rng(f'Panel {g} bottles')
    for y in (150,280):
        x = 14
        while x < 480: w = r.randint(24,36); h = r.randint(60,92); c = r.choice(['#2f6b46','#7a3a1c','#c9822a','#e6d9b0','#3f6fa0','#a5302c','#d8e6e6']); b += R(x,y-h*.7,w,h*.7,c,6)+R(x+w/2-6,y-h,12,h*.4,c,3)+R(x+3,y-h*.45,w-6,h*.22,'#fff3cf',2); x += w+r.randint(8,18)
    beer = lambda x,y: cut(R(x-20,y-58,40,58,'#f0a52e',6)+E(x,y-60,24,13,'#fffdf4')+P(f'M{x+20} {y-46} q22 2 0 30','none','#f7e3b8',6)); m = ''
    if g == 0: m = G(C0,470,1.24,0,cut(a_cat(q,'sit',(-.3,.1))))+counter('#6d3a1f')+cut(R(C0+58,398,42,66,'#fffdf6',5)+R(C0+58,398,42,18,'#e6eef2',5)); z, e, k = ('雙份鮮奶','唔好溝'), 'Cat: “A double milk. Straight.”', ['今晚特飲','暖奶 $38']
    if g == 1: m = person(q,'Bartender',('man','woman'),y=272,yaw=0,brow=.03,eyes='happy',top=q.used['Bartender’s top'],apron=q.used['Apron'])+counter('#6d3a1f'); z, e, k = ('Wi-Fi？','飲多杯先'), 'Bartender: “The Wi-Fi password? Have another drink first.”', ['密碼','我要埋單']
    if g == 2: m = G(C0-14,470,1.24,0,cut(live_goose()))+counter('#6d3a1f'); z, e, k = ('唔好提','燒臘舖'), 'Goose: “Don’t mention the roast meat shop.”', ['傷心人','八折']
    lit = q.used['Lights']; f = R(-20,-10,540,30,'#1c1418')+''.join(C(i*62+12,44+(i%2)*9,22,lit[i%3]+'40')+C(i*62+12,44+(i%2)*9,11,lit[i%3]) for i in range(9))+beer(50,540)+beer(118,540)+beer(388,540)+beer(454,540)+cut(R(-20,538,540,50,'#2a1a18'),R(-20,538,540,8,'#6d3a1f'))
    return b, m+say(116,z,(0,62)), f+note(504,k,'#23302c','#ffd36a',size=27), e

@panel('exchange')
def _(q, b, g):
    wall = q.used['Wall']; bd, ink = q.used['Rate board']; r = q.rng(f'Panel {g} rates'); b = R(0,0,PW,H,wall)+R(24,30,452,300,mix(bd,'#000000',.3),8)+R(34,40,432,280,bd,5); M = [('美元',7.8),('日圓',.05),('英鎊',9.9),('歐羅',8.4),('台幣',.24),('澳元',5.1),('泰銖',.22)]; r.shuffle(M); b += ''.join(T(n,96,84+i*46,29,ink)+T(f'{v*r.uniform(.98,1.02):.{4 if v < 1 else 2}f}',404,84+i*46,28,ink) for i,(n,v) in enumerate(M[:5]))
    notes = ['#8fc0a0','#d8a0a8','#9ab4d8','#e8c078']; steel = '#aeb9be'
    if g == 0: m = counter('#c3ccd0')+G(C0+12,392,2.1,0,cut(gold_pig())); z, e, k = ('我淨係收','唔找㗎'), 'Gold pig: “I only take. I don’t give change.”', ['存錢','入多出少']
    if g == 1: m = person(q,'Teller',ALL,y=274,pitch=8,brow=.07,top=q.used['Top'])+counter('#c3ccd0'); z, e, k = ('一萬蚊','全部散紙？'), 'Teller: “Ten thousand, all in small change?”', ['散紙','聽日先有']
    if g == 2: m = counter('#c3ccd0')+cut(bill(C0-66,470,notes[0],6)+bill(C0+6,470,notes[1],6)+bill(C0+72,470,notes[2],6))+G(C0,410,1.16,0,cut(a_cat(q,'loaf',(.4,.1)))); z, e, k = ('坐到佢','升值為止'), 'Cat lying on banknotes: “I’m sitting here until they go up.”', ['貓坐住','唔兌得']
    f = R(-20,-10,540,28,steel)+cut(R(-20,512,540,80,q.used['Counter']),R(-20,512,540,12,steel))+cut(coins(36,512,9)+coins(86,512,5)+coins(414,512,6)+coins(464,512,10))
    return b, m+say((210,112,176)[g],z,(0,(84,62,84)[g])), f+note(498,k,'#ffe02e',size=28), e

@panel('fashion')
def _(q, b, g):
    b = part(b, (20,480,250)[g]); tone = q.used['Mannequins']; cols = ['#c8455a','#2f7f8a','#f0b53c','#5a6fb0','#8a5a9a','#6a9a5a']; r = q.rng(f'Panel {g} clothes'); r.shuffle(cols); c, d = cols[:2]; cloth = q.used['Display cloth']; B = Body('woman')
    if g == 0: m = G(C0,600,1.34,0,cut(body('woman',top=c,low=c,shoe=tone,waist=.42,collar=d,bands=((.44,.5,d),(.12,.17,d)))+E(0,-B.top-4,17,9,tone))); z, e, k = None, 'A mannequin without a head. Card: “Has anyone seen my head?”', ['帽 $49','（冇得戴）']; m += note(196,['有冇人見到','我個頭？'],'#fffdf0',size=30,rot=4)+cut(P(f'M{C0-46} 150 L{C0} 116 L{C0+46} 150Z','none','#8c959c',7)+P(f'M{C0} 116 Q{C0+12} 98 {C0} 92','none','#8c959c',6),r=3)
    if g == 1: m = G(C0,404,1.0,0,cut(a_cat(q,'head',(.3,0))))+G(C0,560,2.3,0,cut(P('M-50 0 L-42 -66 L42 -66 L50 0Z',c)+R(-44,-68,88,20,d,5)+C(0,-44,6,GOLD))); z, e, k = ('限量版','得一隻'), 'Cat in a handbag: “Limited edition. Only one.”', ['手袋 $88','貓另計']
    if g == 2: m = G(C0,618,1.4,0,cut(mannequin(tone,dict(top=c,low=d,shoe=tone,waist=.42,collar=d),q.rng('Panel wig').choice(('bob','wavy')),'black',0,-6))); z, e, k = ('你入嚟','換我出去'), 'Mannequin: “You come in. I’ll go out.”', ['換人','唔設退款']
    f = cut(R(-20,508,540,90,cloth),R(-20,508,540,8,'#ffffff40')); it = q.rng(f'Panel {g} shoes'); f += ''.join(G(x,516,1.0,0,cut(shoe(*it.sample(cols,2),it.choice(('heel','boot','sneaker'))) if it.random() < .6 else handbag(*it.sample(cols,2)))) for x in (52,448))
    return b, m+(say((0,206,112)[g],z,(0,(0,110,64)[g])) if z else ''), f+note(514,k,'#fff200',size=28), e

@panel('wine')
def _(q, b, g):
    b = part(b, (0,490,240)[g]); wood = q.used['Shelf wood']; r = q.rng(f'Panel {g} bottles'); G3 = ['#2f4a34','#1f2a24','#5a2028','#7a6a2c']; m = counter(mix(wood,'#000000',.15))
    if g == 0: m = person(q,'Shopkeeper',ALL,y=272,eyes='happy',top=q.used['Top'],apron=q.used['Apron'])+m; z, e, k = ('呢支','留返俾你'), 'Shopkeeper: “I kept this one for you.” (Says so to everyone.)', ['自己人價','$188']
    if g == 1: m += cut(P(f'M{C0-92} 464 L{C0-92} 300 Q{C0-88} 236 {C0-34} 206 L{C0-34} 150 L{C0+34} 150 L{C0+34} 206 Q{C0+88} 236 {C0+92} 300 L{C0+92} 464Z','#bfe0c8d8')+R(C0-40,128,80,28,'#a8703a',6))+G(C0,458,.94,0,a_cat(q,'sit',(0,.1)))+P(f'M{C0-72} 304 Q{C0-66} 262 {C0-34} 236','none','#ffffffcc',9); z, e, k = None, 'A cat inside a big bottle. Card: “Aged nine lives.”', ['珍藏','九條命']
    if g == 2: m = G(C0,470,1.22,0,cut(a_cat(q,'sit',(0,.7))))+m+cut(P(f'M{C0-30} 392 Q{C0-34} 438 {C0} 440 Q{C0+34} 438 {C0+30} 392Z','#e8f0f0c0')+P(f'M{C0-31} 412 Q{C0-30} 438 {C0} 440 Q{C0+30} 438 {C0+31} 412Z','#8f1c30')+P(f'M{C0} 440 L{C0} 464 M{C0-22} 466 L{C0+22} 466','none','#dfe8e8',6),r=3); z, e, k = ('有魚味','好年份'), 'Cat: “Notes of fish. A good year.”', ['試飲','每貓一滴']
    f = cut(R(-20,538,540,50,mix(wood,'#ffffff',.12)),R(-20,538,540,8,'#ffffff50'))+''.join(G(x,540,1.0,0,cut(bottle(r.choice(G3),n,r.randint(190,226),r.choice(('red','white')),r.choice(('#7a1c1c','#d9b04a','#23252a'))))) for x,n in ((34,'老樹'),(100,'海風'),(400,'月光'),(466,'石橋')))
    return b, m+(say(100,z,(0,66)) if z else ''), f+note(508,k,GOLD if g == 1 else '#fff',RED,size=28), e

@panel('clinic')
def _(q, b, g):
    wall, tone = q.used['Colours']; b = R(0,0,PW,H,wall)+R(0,330,PW,240,mix(wall,tone,.25))+R(60,14,140,16,'#fff')+R(300,14,140,16,'#fff')+R(20,150,104,150,'#fff',6)+R(20,150,104,30,tone,6)+R(376,150,104,150,'#fff',6)+R(376,150,104,30,tone,6)+T('洗手',72,172,22,'#fff')+T('瞓覺',428,172,22,'#fff')+''.join(R(x,200+i*22,72,9,'#d5dfe2',3) for x in (36,392) for i in range(4)); seat = q.used['Chairs']; m = cut(R(C0-92,300,184,280,seat,24))
    if g == 0: m += G(C0,584,1.18,0,cut(skeleton(0,0))); z, e, k = ('我係','一號㗎'), 'Skeleton: “I’m number one in the queue.”', ['你嘅籌號','001']
    if g == 1: m += G(C0,560,1.42,0,cut(a_cat(q,'sit',(0,.1))+P('M12 -120 L52 -132','none','#fff',9)+P('M34 -127 L52 -132','none',RED,6))); z, e, k = ('我冇病','嚟攞冷氣'), 'Cat with a thermometer: “I’m not ill. I’m here for the air-con.”', ['探熱','38.6（正常）']
    if g == 2: m = person(q,'Nurse',ALL,y=280,brow=.05,top=q.used['Uniform'],low='#e9edee'); z, e, k = ('下一位！','有冇人醒？'), 'Nurse: “Next! Is anybody awake?”', ['等候時間','睇彩數']
    leaf = q.used['Plant']; pot = lambda px: cut(''.join(G(px,478,.86,a,P('M0 0 Q-26 -70 0 -140 Q26 -70 0 0Z',leaf if a%2 else mix(leaf,'#ffffff',.18))) for a in (-40,-17,0,19,38))+P(f'M{px-40} 470 L{px+40} 470 L{px+30} 552 L{px-30} 552Z','#e9e2d6')); f = pot(38)+pot(462)+cut(R(-20,548,540,40,'#fff'))
    return b, m+say((112,170,112)[g],z,(0,(66,84,62)[g])), f+note(508,k,'#fffdf0',size=28), e

@panel('grocery')
def _(q, b, g):
    b = part(b, (0,480,240)[g]); wood = q.used['Shelf wood']; label, c, _e = q.used['Tins']; lab = label if len(label) < 3 else label[-2:]; m = counter(mix(wood,'#ffffff',.14))
    if g == 0: m = person(q,'Shopkeeper',ALL,x=C0,y=250,brow=.08,pitch=8,top=q.used['Top'],apron=q.used['Apron'])+m+cut(''.join(tin(C0+(-1)**i*3+dx,468-i*56,lab,c,66,54) for i in range(2) for dx in (-68,0,68)),r=3); z, e, k = ('後面嗰罐','先至平'), 'Shopkeeper: “The cheap one is at the back.”', ['平嗰罐','喺後面']
    if g == 1: m += G(C0-10,470,1.22,0,cut(a_cat(q,'sit',(.5,.9))))+cut(P(f'M{C0-100} 462 L{C0+16} 446','none','#c9a878',9)+''.join(G(C0+x,y,1,a,P('M0 0 Q-13 -20 0 -42 Q13 -20 0 0Z',['#8a4a24','#b87340'][i%2])) for i,(x,y,a) in enumerate(((26,452,60),(62,466,20),(84,440,-30),(-60,440,-50),(-92,436,15),(48,430,80),(96,466,70)))),r=3); z, e, k = ('佢郁先','我自衛'), 'Cat beside what was a feather duster: “It moved first. Self-defence.”', ['雞毛掃','（曾經）']
    if g == 2: m += cut(P(f'M{C0-104} 466 L{C0-88} 410 L{C0+88} 410 L{C0+104} 466Z','#d9a86a')+''.join(E(C0-72+i*29,408,15,19,'#f0d3b0') for i in range(6)))+G(C0-4,398,1.22,0,cut(hen())); z, e, k = ('新鮮到','仲喺度'), 'Hen on the eggs: “So fresh that I’m still here.”', ['雞蛋 $2','有雞 $200']
    fills = [('花生','#d9a86a','#efca92'),('紅豆','#8d2b22','#b34638'),('綠豆','#7a9a4a','#a5c070')]; q.rng(f'Panel {g} sacks').shuffle(fills); f = R(-20,-10,540,22,wood)+''.join(cut(sack(x,506,a,h_,72))+note(476,[n],'#fff200',size=24,x=x) for x,(n,a,h_) in zip((56,444),fills))
    return b, m+say((100,150,92)[g],z,(0,(56,84,80)[g])), f+note(524,k,RED,'#fff3c9',size=27), e

@panel('tea')
def _(q, b, g):
    b = part(b, (0,496,250)[g]); m = counter('#7d4a2c'); pot = q.used['Teapot']
    if g == 0: m += cut(''.join(teapot(C0,466-i*76,mix(pot,'#ffffff',.12*i)) for i in range(4))); z, e, k = None, 'Four teapots on top of each other. Card: “Family size.”', ['家庭裝','可坐四位']; m += G(C0,466-4*76+4,.6,0,cut(a_cat(q,'sit',(.2,.8))))
    if g == 1: m = person(q,'Customer',ALL,y=272,brow=.1,on=drop(48,-54)+drop(-54,-48),top=q.used['Customer’s top'])+m; z, e, k = ('我聽到','啲顏色'), 'Customer after too many cups: “I can hear colours.”', ['第十二杯','起免費']
    if g == 2: m += G(C0,420,1.16,0,cut(a_cat(q,'head',(0,.1))))+cut(P(f'M{C0-112} 400 Q{C0-100} 474 {C0-46} 478 L{C0+46} 478 Q{C0+100} 474 {C0+112} 400 Q{C0} 432 {C0-112} 400Z','#fbfaf4')+P(f'M{C0-100} 432 Q{C0} 462 {C0+100} 432','none','#2f5fa8',6)); z, e, k = ('水溫','啱啱好'), 'Cat in a teacup: “The water is just right.”', ['貓茶','$45']
    f = ''.join(cut(sack(x,506,a,h_,74)) for x,a,h_ in ((54,'#2c1c14','#5a4030'),(446,'#6f8a3a','#a0b86a')))+cut(''.join(tea_cup(x,560-i*15,'#fbfaf4') for x in (140,360) for i in range(2)),r=3)
    return b, m+(say((0,108,224)[g],z,(0,(0,62,84)[g])) if z else ''), f+note(516,k,RED,'#fff3c9',size=29), e

@panel('jewellery')
def _(q, b, g):
    b = part(b, (0,500,0)[g]); red = q.used['Velvet']; dark = q.used['Stands']; coat = q.used['Guards'].split(', '); cap = lambda x, y: G(x,y,1,0,P('M-40 0 Q-42 -36 0 -40 Q42 -36 40 0Z','#23324a')+R(-46,-5,92,11,'#14202f',5)+P('M0 -30 l5 9 l10 1 l-7 7 l2 10 l-10 -5 l-10 5 l2 -10 l-7 -7 l10 -1Z',GOLD))
    def guard(i, ps, lid, look=(0,0)): c, st = COATS[coat[i]]; hx, hy = (0,-142) if ps == 'sit' else (-62,-78); return cat(c,ps,look,st,lid)+cap(hx,hy-34)
    m = cut(R(-20,470,540,120,dark[0] if dark[0] != '#f1ead8' else red),R(-20,470,540,10,GOLD))
    if g == 0: m += cut(P(f'M{C0-86} 474 L{C0-66} 400 L{C0+66} 400 L{C0+86} 474Z',dark[0])+E(C0,400,66,16,dark[1]))+G(C0,346,1.7,0,cut(gold_pig(),r=3)); f = G(C0+38,540,.96,0,cut(guard(0,'loaf',1))); z, e, k = ('呢隻豬','唔使睇更'), 'Guard, asleep: “The pig doesn’t need guarding.”', None
    if g == 1: m += G(C0,474,1.4,0,cut(guard(1,'sit',0,(0,.8)))+P('M-34 -100 Q0 -56 34 -100','none','#f2bf3a',8)+C(0,-66,15,'#f2bf3a')+C(-22,-76,10,'#ffe58a')+C(22,-76,10,'#ffe58a')); f = ''; z, e, k = ('我淨係','試戴咋'), 'Guard with a gold necklace: “I’m only trying it on.”', ['保安','兼模特兒']
    if g == 2: m += cut(P(f'M{C0-86} 474 L{C0-66} 380 L{C0+66} 380 L{C0+86} 474Z',dark[0])+E(C0,380,66,16,dark[1]))+note(318,['戒指','去咗食飯'],size=32,rot=-4); f = G(C0+38,540,.96,0,cut(guard(2,'loaf',.3,(0,.2)))); z, e, k = ('我乜都','冇見到'), 'Guard, in front of an empty stand marked “The ring is at lunch”: “I saw nothing.”', None
    f += cut(R(-20,534,540,60,red),R(-20,534,540,8,GOLD))+cut(bangle(44,538,.98)+bangle(456,538,.98))
    return b, m+say((172,108,150)[g],z,(0,(92,70,72)[g]),g == 0), f+(note(514,k,GOLD,'#7a1c22',size=27) if k else ''), e

@panel('antiques')
def _(q, b, g):
    wall, wood = q.used['Wall'], q.used['Cabinet']; r = q.rng(f'Panel {g} vases'); vc = (('#f3f4f0','#2f5fa8'),('#7fae9a','#3f6f5f'),('#a8322a','#f2c84b'),('#e2b23a','#8a4a1c'),('#2a3a5a','#c9d2dc')); b = R(0,0,PW,H,wall)+R(14,56,472,520,wood,6)
    for i in range(4):
        for j in range(4): x, y = 74+i*117, 166+j*116; b += R(x-52,y-102,104,104,mix(wood,'#fff2d0',.55),3)+(G(x,y,1,0,vase(*r.choice(vc),88)) if r.random() < .7 else clock(x,y-44,34,r.randint(1,12),r.randrange(0,60,5),rim='#d9a050'))
    m = cut(R(-20,478,540,110,mix(wood,'#ffffff',.12)),R(-20,478,540,12,mix(wood,'#ffffff',.35)))
    if g == 0: col = STONE[r.randrange(3)]; m = G(C0,486,1.02,0,cut(official(col)+R(-40,-284,34,22,'#1c1418',7)+R(6,-284,34,22,'#1c1418',7)+P('M-8 -276 L8 -276','none','#1c1418',5)))+m; z, e, k = ('二千年','未放過假'), 'Stone official in sunglasses: “Two thousand years without a holiday.”', ['石像','放緊假']
    if g == 1: c = r.choice(vc); m += G(C0,300,.98,0,cut(a_cat(q,'head',(0,.1))))+G(C0,482,1,0,cut(P('M-54 -160 Q-50 -138 -78 -112 Q-116 -66 -62 0 L62 0 Q116 -66 78 -112 Q50 -138 54 -160 Q0 -146 -54 -160Z',c[0])+P('M-94 -70 Q0 -40 94 -70 M-84 -96 Q0 -68 84 -96','none',c[1],8))); z, e, k = ('呢個','有主㗎'), 'Cat in a vase: “This one is taken.”', ['花樽 連貓','不散賣']
    if g == 2: m = person(q,'Owner',('man','older_man','woman','older_woman'),y=274,brow=.03,top='#5a4a3a')+m; z, e, k = ('唔係舊','係有故事'), 'Owner: “It isn’t old. It has a story.”', ['故事免費','聽完要買']
    f = cut(R(-20,536,540,60,wood))+''.join(G(x,540,1,0,cut(vase(*r.choice(vc),r.randint(120,170)))) for x in (46,454))
    return b, m+say((86,130,90)[g],z,(0,(62,72,66)[g])), f+note(512,k,'#fff3cf',size=28), e

@panel('dimsum')
def _(q, b, g):
    b = part(b, (0,500,0)[g]); wood = q.used['Wall'][1]; m = counter('#fbfaf4',hi='#ffffff')
    K1 = ('older_man','older_woman','man','woman'); steam = ''.join(P(f'M{C0+dx} {150+dy} q-14 -20 0 -38 q14 -18 0 -36','none','#ffffffa0',9) for dx,dy in ((-84,60),(90,70)))
    if g == 0: m = person(q,'Diner 1',K1,y=262,brow=.09,top=u(q,'Diner 1, top',TOPS[0]))+m; f = cut(steamer(38,560,120,9,True)+steamer(462,560,120,8,True)); z, e, k = ('邊個叫','咁多籠？'), 'Diner between two towers of baskets: “Who ordered all this?”', ['唔好計','食咗先']
    if g == 1: m += G(C0,404,1.22,0,cut(a_cat(q,'head',(0,.2))+P('M-70 -30 Q-62 -92 0 -96 Q62 -92 70 -30 Q0 -52 -70 -30Z','#fbeee6')+P('M-44 -56 Q-38 -80 -22 -86 M-14 -62 Q-10 -84 0 -92 M16 -62 Q20 -82 28 -86 M42 -56 Q46 -70 52 -72','none','#e0c8ba',4)))+cut(steamer(C0,478,200,1,False).replace(E(C0,436,100,12,'#7a4a20'),'')); f = cut(steamer(42,560,120,4,True)+steamer(458,560,120,5,True)); z, e, k = ('我係蝦餃','信我啦'), 'Cat with a dumpling skin on its head: “I’m a shrimp dumpling. Trust me.”', ['蝦餃','會郁嗰隻']
    if g == 2: m = person(q,'Diner 2',('older_man','older_woman','man','woman','child'),y=272,eyes='happy',top=u(q,'Diner 2, top',TOPS[1]))+m+cut(teapot(C0,470,u(q,'Teapot','#7a3a24'))); f = cut(''.join(tea_cup(x,556-i*15,'#7fae9a') for x in (30,78,422,470) for i in range(4)),r=3); z, e, k = ('飲埋','呢壺就走'), 'Diner, at four in the afternoon: “We’ll go after this pot.”', ['由朝早','坐到而家']
    f += cut(R(-20,550,540,50,'#b9c2c8'))+R(-20,-10,540,26,wood)
    return b, m+(steam if g == 1 else '')+say((104,176,104)[g],z,(0,(60,76,66)[g])), f+note(514,k,'#fff',size=28), e

@panel('italian')
def _(q, b, g):
    b = part(b, goes(q,130,370) if g else goes(q,500,0)); m = counter('#fffdf6',hi='#ffffff'); L = ('man','woman','older_man','older_woman')
    if g == 0: m = person(q,'Cook',L,y=280,brow=-.06,eyes='open',top=q.used['Top'],apron=q.used['Apron'])+m; z, e, k = ('加菠蘿？','門口喺嗰邊'), 'Cook: “Pineapple on it? The door is over there.”', ['菠蘿','唔准入內']; f = ''
    if g == 1: m += G(C0,470-5*25+2,.92,0,cut(a_cat(q,'sit',(.1,.2))))+cut(''.join(pizza_box(C0+(-1)**i*4,470-i*25,190,(-1)**i*.8) for i in range(5))); z, e, k = ('外賣到！','（涼咗）'), 'Cat on a stack of boxes: “Delivery! It’s cold now.”', ['貓速外送','隨緣送達']; f = ''
    if g == 2: m = G(C0,470,1.22,0,cut(a_cat(q,'sit',(-.8,.6))))+m; f = cut(pizza(C0,522,.94,q.used['Pizza on the table'])+P(f'M{C0} 520 L{C0+96} 548 L{C0+30} 572Z','#fffdf6')); z, e, k = ('本身','得七件'), 'Cat behind a pizza with a slice missing: “It came with seven.”', None
    red_ = lambda x: cut(G(x,552,.74,0,bottle('#2f5a3c',['・'],210,'red','#c8432a'))); f += red_(34)+red_(98)+red_(402)+red_(466)+cut(R(-20,550,540,50,'#6d3a22'))
    return b, m+say((100,88,158)[g],z,(0,(66,54,76)[g])), f+(note(512,k,'#fff7d6',size=28) if k else ''), e

@panel('sushi')
def _(q, b, g):
    wood = q.used['Wood']; b = R(0,0,PW,H,wood)+''.join(R(0,i*15,PW,5,mix(wood,'#000000',.13)) for i in range(38)); r = q.rng(f'Panel {g} plates'); pc = ['#d8302a','#2a62b5','#f0b03a','#3f8a5a','#8a5a9a']; m = cut(R(-20,452,540,140,'#5b6268'),R(-20,452,540,14,'#dfe5e8')); c, st = COATS[q.used['Cat']]
    stack = lambda x, n: cut(''.join(P(f'M{x-60} {540-i*13-12} Q{x} {540-i*13+4} {x+60} {540-i*13-12} L{x+28} {540-i*13+2} L{x-28} {540-i*13+2}Z',pc[(i*3+n)%5]) for i in range(n))+E(x,540-n*13+1,60,7,'#fbfaf4'))
    if g == 0: m = person(q,'Diner 1',ALL,y=276,brow=.1,on=drop(26,14)+drop(-32,14)+drop(40,34),top=TOPS[2])+m; z, e, k = ('呢啲…','唔係牛油果'), 'Diner in tears: “That… was not avocado.”', ['芥辣','睇真先食']; f = stack(44,6)+stack(456,4)
    if g == 1: m += G(C0,456,1.1,0,cut(P('M-108 0 Q-114 -34 -92 -36 L98 -36 Q116 -34 110 0Z','#fdfcf6')+G(4,-30,1,0,cat(c,'loaf',(0,.2),st))+P('M26 0 L26 -112 L58 -112 L58 0Z','#26352c'))); z, e, k = ('我係','貓手卷'), 'Cat tied to a block of rice: “I’m the hand roll.”', ['廚師推介','唔好郁佢']; f = stack(44,3)+stack(456,5)
    if g == 2: m = person(q,'Diner 2',ALL,y=258,eyes='happy',top=TOPS[4])+m; z, e, k = ('呢碟','真係最後'), 'Diner behind towers of plates: “This one really is the last.”', ['第','四十二碟']; f = stack(44,24)+stack(456,21)
    f += cut(R(-20,536,540,60,mix(wood,'#ffffff',.25)),R(-20,536,540,8,mix(wood,'#ffffff',.6)))+R(-20,-10,540,24,'#4a3020')
    if g != 2: f += ''.join(cut(lantern(x,82,W_,s=.8,ink=q.used['Lanterns']),r=3) for x, W_ in ((50,['壽','司']),(450,['刺','身'])))
    return b, m+say((110,190,110)[g],z,(0,(62,84,58)[g])), f+note(514,k,'#fff',size=28), e

@panel('burger')
def _(q, b, g):
    wall = q.used['Wall']; b = R(0,0,PW,H,wall)+R(0,372,PW,200,mix(wall,'#000000',.25)); r = q.rng(f'Panel {g} pictures'); b += ''.join(R(x-46,y-8,92,92,'#fbf1dc',3)+G(x,y+66,.27,0,burger(r.sample(('patty','cheese','lettuce','tomato','egg','onion','bacon'),3)+['patty'])[0]) for x in (58,162,338,442) for y in (44,148,252)); m = cut(R(-20,470,540,120,'#d9a45c'),R(-20,470,540,13,'#f0c98a')); c, st = COATS[q.used['Cat']]
    if g == 0: m = G(C0,392,1.12,0,cut(cat(c,'head',(0,.1),st)+P('M-92 -34 Q-96 -112 0 -116 Q96 -112 92 -34 Q0 -58 -92 -34Z','#d98f45')+''.join(E(a,-84+abs(a)*.22,7,4,'#fff0cf') for a in (-50,-26,0,26,50))))+cut(P(f'M{C0-112} 432 q14 22 28 0 q14 22 28 0 q14 22 28 0 q14 22 28 0 q14 22 28 0 q14 22 28 0 q14 22 28 0 q14 22 28 0 L{C0+100} 420 L{C0-100} 420Z','#6fae3c')+R(C0-108,440,216,34,'#d98f45',14))+m; z, e, k = ('我係','隱藏菜式'), 'Cat in a burger bun: “I’m the secret item on the menu.”', ['貓堡','$88']
    if g == 1: m = person(q,'Customer 1',('man','woman','child'),y=276,pitch=12,brow=.09,top=u(q,'Customer 1, top',TOPS[0]))+m+cut(E(C0,456,104,15,'#fbf4e0'))+G(C0,452,.2,0,cut(burger(['cheese','patty'])[0],r=6)); z, e, k = ('相入面','大好多喎'), 'Customer, over a tiny burger: “It looked much bigger in the picture.”', ['相片','只供參考']
    if g == 2: m = G(C0,470,1.2,0,cut(live_goose()))+m; z, e, k = ('唔該','素嘅'), 'Goose: “The vegetarian one, please.”', ['素漢堡','鵝都食得']
    box = q.used['Box of fries']; f = cut(fries(46,544,box)+fries(454,544,box))+cut(R(-20,540,540,60,'#6d3a22'),R(-20,540,540,9,'#a8663c'))
    return b, m+say((144,108,160)[g],z,(0,(80,64,72)[g])), f+note(514,k,GOLD,INK,size=28), e

def tall(kind, seed, g):
    """The three drawings of panel g (0, 1, 2) of a shop, and what it says in English."""
    three, q = make(kind, seed); assert set(PANEL) == set(WIN); return PANEL[kind](q, three[0], g)
def tall_jobs(shops, gs=(0, 1, 2)): return [(f'{k}_{v}_p{g}_{n}', svg(defs()+x).replace(f'viewBox="0 0 {W} {H}" width="1600"', f'viewBox="0 0 {PW} {H}" width="800"')) for k, v in shops for g in gs for n, x in zip(('back','mid','front'), tall(k, v, g)[:3])]
def draw_tall(shops, gs=(0, 1, 2)): draw_all(tall_jobs(shops, gs), (800, 896), 9)
if __name__ == '__main__':
    a = [x.rsplit('_', 1) for x in sys.argv[1:]]; draw_tall([(k, int(v)) for k, v in a] or [(k, 0) for k in WIN])
