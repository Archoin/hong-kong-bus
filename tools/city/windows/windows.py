"""Eight playful shop windows. Each is a stack of three pictures: front, middle and back.

  python tools/city/windows/windows.py           draw every layer into captures/windows/
The joke in each window uses the depth: something in the middle or at the back is hidden by the front until you move past.
"""
import json, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from art import *
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/windows'
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
RED, GOLD, TEAL = '#d22b2b', '#f7c948', '#1f7f78'
WIN = {}
def window(kind, zh, en, joke, side, depth, sway=(0, 0, 0), refs=(), stem=''):
    """depth: metres behind the glass for front, middle, back. sway: how far each one moves, in cm."""
    def add(fn): WIN[kind] = dict(id=kind, zh=zh, en=en, joke=joke, side=side, depth=depth, sway=sway, refs=list(refs), stem=stem, fn=fn); return fn
    return add
def shelf(y, c='#8a5a34'): return R(0, y, W, 13, c)+R(0, y+13, W, 7, '#00000026')

@window('dried_seafood', '海味', 'Dried seafood', 'One live fish is standing behind the dried ones, looking worried. The cat is only looking.', '#c98f4e', (.06,.36,.72), (1.2,0,0), ['seafood_a','seafood_b'], '')
def seafood(v):
    fills = [['#d8a04a','#efe3c0','#8d5b34','#e8c27a','#c46a3a','#f0d9a6'],['#e8c27a','#b0643c','#efe3c0','#70503a','#d8a04a','#e6b45a']][v]
    b = R(0,0,W,H,['#f7dda6','#f4cf9d'][v])+shelf(176)+shelf(330)+shelf(484)
    for r, y in enumerate((176,330,484)):
        for i in range(12): b += jar(22+i*82, y, 64, 96, fills[(i*5+r*3) % 6], [RED,'#b98a2a'][(i+r) % 4 == 0])
        for i in range(4): b += card(150+i*245+(r%2)*60, y-34, [['花膠','瑤柱','鮑魚','冬菇','蠔豉','海參','蝦米','魚肚','髮菜','紅棗','杞子','螺片'][(r*4+i+v*5)%12]], 27)
    fish = cut(E(0,-62,84,70,'#cdeefa'),R(-66,-140,132,16,'#cdeefa',8),E(0,-46,72,48,'#8fd4f0'),G(4,-58,1,0,P('M34 0 Q66 -26 62 0 Q66 26 34 0Z','#ff7b2e'),E(0,0,40,27,'#ff8f3a'),eyes(-14,-8,12,12,(1,-.6)),P('M-16 13 Q-9 6 -2 13','none',INK,4)),P('M-46 -96 Q-58 -70 -52 -44','none','#ffffff',7))
    m = cut(R(-20,452,1040,140,'#9c5f33'),R(-20,452,1040,16,'#c07a45'))
    m += G(640 if v == 0 else 360,456,1.15,0,fish)+bubble(790 if v == 0 else 510,262,[['我只係','同事嚟㗎'],['唔好望我','我係觀賞魚']][v],29,(-62,92))
    m += G(270 if v == 0 else 760,468,1.22,0,cut(cat(['#ef9a3d','#5b5a63'][v],'reach',(.3,-1),['#c96f1e','#3d3c44'][v])),flip=v == 1)
    m += G(480 if v == 0 else 590,452,1,0,cut(P('M-70 0 L-58 -30 L58 -30 L70 0Z','#c8ced3')+E(0,-34,66,15,'#e8ecef')+C(0,-14,12,'#fff')+''.join(E(-34+i*17,-44-(i%2)*8,15,10,'#e8c27a') for i in range(5))))
    f = R(-10,14,1020,14,'#4b555c')+''.join(G(70+i*122,150+(i*37%3)*9,.98,(-3,2,0,3,-2,1,-1,2)[i],cut(salted_fish(1,['#c9b78f','#bfa878'][i%2]))) for i in range(8) if i not in [(5,6),(3,4)][v])
    for i,(x,t) in enumerate([(120,'蝦乾'),(880,'冬菇')]): f += cut(P(f'M{x-88} 580 L{x-80} 478 Q{x} 452 {x+80} 478 L{x+88} 580Z','#e9e2cf')+E(x,478,80,22,['#e88a5a','#6b4a34'][i])+''.join(E(x-56+k*19,470+(k%3)*7,12,7,['#f5a878','#8d674a'][i]) for k in range(7)))+card(x,532,[t,['$68/斤','$128/斤'][i]],24,'#fff7d6',RED)
    return b, m, f

@window('herbs', '藥材', 'Chinese medicine', 'He weighs the cat like ginseng. A drawer at the back looks out at you. The ginseng waves.', '#5d3118', (.06,.38,.74), (0,1.0,0), ['herbs_b'], '')
def herbs(v):
    N = '當歸 黃芪 川貝 白芷 陳皮 杜仲 茯苓 紅花 甘草 麥冬 熟地 防風 桂枝 蓮子 百合 天麻 菊花 淮山 黨參 玉竹 沙參 枸杞 薏米 芡實 白朮 柴胡 薄荷 荊芥 連翹 桔梗 細辛 知母 黃連 黃柏 大棗 生薑'.split()
    b = R(0,0,W,H,'#6b3a1d'); opened = [(6,1),(4,3)][v]
    for r in range(6):
        for c in range(9):
            x, y = 8+c*110, 8+r*92; b += R(x,y,104,86,['#a2622f','#98592a'][(r+c)%2],5)+R(x+6,y+6,92,74,'#b87338',4)+T(N[(r*9+c*5+v*7)%36],x+52,y+45,29,'#3a1d0c','brush')+C(x+52,y+65,7,GOLD)
    x, y = 8+opened[0]*110, 8+opened[1]*92; b += R(x-4,y-6,112,90,'#1c0d06',4)+eyes(x+52,y+34,22,17,(-.4,.5))+R(x-10,y+56,124,56,'#c98548',6)+T('有人' if v == 0 else '休息中',x+52,y+94,30,'#3a1d0c','brush')
    doc = person(['#2f5f8a','#7a2f3a'][v],hair='#eeeae2',style='bald',look=(1,.1),mouth='smile',brow=-2,arms=[('M58 -122 Q120 -150 158 -196',None),('M-58 -120 Q-96 -70 -84 -20',None)],over=''.join(P(f'M-10 {k} L10 {k}','none',GOLD,5) for k in (-118,-88,-58,-28)),head=specs(0,-210,20,23,'#2a2320',5)+P('M-14 -158 Q0 -100 14 -158Z','#eeeae2')+C(160,-200,16,'#f2c48f'))
    pan = P('M0 0 L330 -12','none','#6d4524',9)+C(0,0,7,GOLD)+P('M60 -2 L60 62','none','#2a2320',3)+R(44,62,32,44,GOLD,6)+P('M300 -10 L220 118 M300 -10 L380 118','none','#2a2320',3)+P('M200 118 Q300 176 400 118Z','#d9a63c')+G(300,124,.92,0,cat(['#f3efe6','#ef9a3d'][v],'sit',(-.8,.1),['#c9c2b2','#c96f1e'][v]))
    m = G(290,470,1.28,0,cut(doc))+G(494,208,1,0,cut(pan))+bubble(560,128,[['加多','一両肉？'],['呢隻','兩斤三！']][v],29,(-130,66))+cut(R(-20,462,1040,130,'#7c3f1c'),R(-20,462,1040,15,'#a65b2c'))
    gin = lambda s: P('M0 -96 Q-26 -92 -22 -52 Q-56 -62 -66 -98 M22 -50 Q50 -40 62 -8 M-10 -10 Q-22 40 -42 58 M10 -10 Q20 36 40 62','none','#e8c88e',15)+E(0,-46,27,48,'#e8c88e')+P('M0 -92 L-14 -128 M0 -92 L0 -134 M0 -92 L16 -126','none','#4d8a3c',8)+eyes(0,-62,10,7,(0,0))+P('M-9 -44 Q0 -34 9 -44','none',INK,3.5)
    big = lambda x,s: cut(R(x-78,322,156,246,'#dcefe6cc',20),R(x-84,300,168,30,'#b3282c',8),G(x,476,1.15,s,gin(1)),R(x-62,350,14,180,'#ffffffb0',7))
    f = big(118 if v == 0 else 880,-4)+big(884 if v == 0 else 706,5)+card(640 if v == 0 else 400,506,[['專醫 懶病','星期一特效'],['良藥苦口','送話梅一粒']][v],31,'#fff3cf',RED,-2,'brush')
    f += R(-10,0,1020,40,'#7a1c1c')+''.join(G(60+i*126,40,1,0,P('M-46 0 L46 0 L0 34Z',GOLD)) for i in range(8))
    return b, m, f

@window('roast', '燒臘', 'Roast meat', 'The chef counts one goose too many. The extra one wears sunglasses.', '#cfe0dc', (.06,.34,.70), (.8,2.2,0), ['roast'], '')
def roast(v):
    b = R(0,0,W,H,'#e6f0ec')+''.join(R(x*62+2,y*42+2,58,38,['#f8fcfa','#eef6f3'][(x+y)%2],3) for x in range(17) for y in range(14))
    menu = ['燒鵝飯 $58','叉燒飯 $46','油雞飯 $44','切雞飯 $44','雙拼飯 $54','例湯 $12']
    for i,t in enumerate(menu): b += R(26+i*160,18,148,60,[RED,'#1f7f58'][(i+v)%2],5)+T(t,100+i*160,58,25,'#fff')
    chef = person('#fff',look=(-.7,-.3) if v == 0 else (.7,-.3),mouth='worry',brow=4,arms=[('M58 -120 Q104 -140 66 -214',None),('M-58 -120 Q-104 -80 -118 -34',None)],over=R(-46,-96,92,100,'#dfe7ea',6),head=R(-48,-318,96,60,'#fff',18)+C(-26,-318,28,'#fff')+C(6,-326,32,'#fff')+C(32,-316,24,'#fff')+C(64,-222,15,'#f2c48f')+R(-158,-66,58,78,'#cfd6da',6)+R(-126,8,16,40,'#5c3a22',4))
    b += G(770 if v == 0 else 230,520,1.18,0,chef)+bubble(603 if v == 0 else 397,150,[['七…八…','點解多咗隻？'],['我聽朝先','掛咗七隻…']][v],27,(120 if v == 0 else -120,78),True)
    fake = P('M-6 -150 Q-24 -96 -10 -62 Q-54 -40 -52 20 Q-46 74 0 78 Q48 74 52 20 Q54 -40 12 -62 Q24 -100 22 -146Z','#fdfdf8')+P('M-46 8 Q-64 40 -34 58 M46 8 Q66 34 38 58','none','#e6e6dd',16)+E(4,-158,27,23,'#fdfdf8')+P('M-18 -160 L-58 -150 L-18 -144Z','#ff9b2e')+R(-26,-172,28,17,'#1b1b22',5)+R(6,-172,26,17,'#1b1b22',5)+P('M-28 -168 L34 -168','none','#1b1b22',5)+P('M-18 74 L-20 112 L-40 116 M18 74 L20 112 L0 116','none','#ff9b2e',9)+P('M-32 -30 Q-10 -14 -30 6 M26 -34 Q44 -10 22 10','none','#b5461d',9)
    gx = 372 if v == 0 else 628
    m = G(gx,272,1.04,0,cut(P('M0 -190 L0 -170 M-40 -50 Q-64 -140 -8 -186 M40 -50 Q60 -140 8 -186','none','#fdfdf8',15)+hook(-210,-176)+fake))+card(gx+(166 if v == 0 else -166),352,[['我都係','燒鵝。'],['扮緊嘢','勿擾']][v],30,'#fff7d6',RED,5,'brush')
    m += cut(R(-20,470,1040,120,'#b9c2c8'),R(-20,470,1040,14,'#e9eef0'))+''.join(cut(R(70+i*180,424,130,50,'#e2483d',6),P(f'M{78+i*180} 430 Q{135+i*180} 396 {192+i*180} 430Z','#fff'),R(84+i*180,414,44,15,'#b5461d',4),R(132+i*180,412,44,15,'#d9a03c',4),r=3) for i in range(5))
    f = R(-10,16,1020,16,'#aeb7bd')
    siu = lambda: P('M-26 -96 L26 -96 L32 70 Q0 92 -30 70Z','#b32a22')+P('M-12 -88 L-14 66 M10 -88 L12 70','none','#e8604a',8)+P('M-28 64 Q0 90 30 64','none','#6b1512',10)
    yuk = lambda: R(-46,-96,92,150,'#e3a565',8)+R(-46,-96,92,28,'#c9762c',8)+R(-46,-50,92,16,'#fbe6cf')+R(-46,-16,92,14,'#c98a66')+R(-46,14,92,16,'#fbe6cf')
    for i,(x,k) in enumerate([(52,'g'),(150,'y'),(250,'g'),(470,'s'),(893,'c'),(972,'g')]):
        x = x if v == 0 else W-x
        if k: f += G(x,214,1.06,(1,-2,2,0,-1,1,-2,2)[i],cut(hook(-186,-124 if k != 'g' and k != 'c' else -140)+{'g':goose(),'c':goose('#e9b64a','#fbe08e'),'s':siu(),'y':yuk()}[k]))
    return b, m, f+cut(card(150,506,['半價？冇。'],31,RED,'#fff3c9',-2),r=3)+cut(card(842,506,['斬料加餸'],31,GOLD,INK,2),r=3)

@window('bakery', '餅店', 'Bakery', 'One loaf on the tray has ears. The baker fell asleep waiting for the oven.', '#e0a458', (.06,.32,.66), (0,.7,0), ['bakery_a'], '')
def bakery(v):
    b = R(0,0,W,H,['#ffe2ac','#ffd6b0'][v])+R(0,0,W,40,'#c8452c')+shelf(196,'#b87a42')+shelf(350,'#b87a42')
    for y in (196,350):
        for i in range(10): x = 54+i*100; b += (E(x,y-28,42,28,'#c8742a')+P(f'M{x-28} {y-34} L{x-16} {y-14} M{x-6} {y-42} L{x+6} {y-16} M{x+16} {y-40} L{x+28} {y-20}','none','#f0b765',6)) if (i+y)%3 else (C(x,y-32,32,'#f3cf86')+P(f'M{x} {y-32} m-20 0 a20 20 0 1 1 20 20 a12 12 0 1 1 -8 -20','none','#b5622a',7))
    baker = person('#fff',lid=1,mouth='o',brow=0,arms=[('M58 -112 Q96 -60 44 -30',None),('M-58 -112 Q-96 -60 -44 -30',None)],over=R(-46,-92,92,96,['#d9e8f2','#f2d9d9'][v],6),head=R(-46,-330,92,70,'#fff',10)+E(0,-332,62,36,'#fff')+E(22,-162,9,12,'#bfe6f7'))
    bx = 790 if v == 0 else 230; b += G(bx,560,1.22,-7,baker)+T('Z',bx+100,196,54,'#5a6fb0','en')+T('z',bx+146,150,40,'#5a6fb0','en')+T('z',bx+178,118,28,'#5a6fb0','en')
    m = cut(R(-20,430,1040,150,'#d99a55'),R(-20,430,1040,16,'#f0bb7a'))
    loaf = lambda x: cut(P(f'M{x-86} 432 L{x-86} 372 Q{x-104} 322 {x-60} 322 L{x+60} 322 Q{x+104} 322 {x+86} 372 L{x+86} 432Z','#d58a3a'),P(f'M{x-64} 340 Q{x} 328 {x+64} 340','none','#efb466',10))
    cx = 540 if v == 0 else 480; m += loaf(130 if v == 0 else 880)+G(cx,434,1.4,0,cut(cat('#dc9344','loaf',(0,0),'#b56a22',.55,'#f8dfae')))
    m += cut(card(cx+(18 if v == 0 else -8),482,[['貓包 · 非賣品'],['今日出爐：貓']][v],32,'#fff7d6',RED),r=3)
    f = ''
    n = 0
    for r,cnt in enumerate((4,3,2)): f += ''.join(bun(118+r*42+i*84,532-r*44,1.06) for i in range(cnt)) if v == 0 else ''.join(bun(632+r*42+i*84,532-r*44,1.06) for i in range(cnt))
    f = cut(f)+cut(''.join(tart((712 if v == 0 else 60)+(i%4)*80,536-(i//4)*36,1.08) for i in range(8)))
    f += cut(card(300 if v == 0 else 812,370,['菠蘿包','（冇菠蘿）'],29,'#fff',RED,-3),P('','none'),r=3)+cut(card(800 if v == 0 else 240,430,['蛋撻 $9','熱過個天氣' if v == 0 else '仲辣過你'],27,GOLD,INK,2),r=3)
    f += R(-10,0,1020,30,'#fff')+''.join(P(f'M{i*100-10} 26 Q{i*100+40} 78 {i*100+90} 26Z',[RED,'#fff'][i%2]) for i in range(11))
    return b, m, f

@window('laundry', '洗衣店', 'Laundry', 'He is waiting for his only trousers. They hang right in front of him. A duck is in the wash.', '#8fb9cc', (.06,.40,.76), (1.4,0,0), ['laundry_a'], '')
def laundry(v):
    b = R(0,0,W,H,['#cfe8f2','#d6ecdf'][v])+R(0,0,W,70,'#2a6fb5')
    duck = E(0,12,30,19,'#ffd32e')+C(14,-10,17,'#ffd32e')+P('M28 -12 L44 -6 L28 -1Z','#ff8a1f')+C(18,-14,4,INK)
    sock = P('M-10 -30 L10 -30 L10 4 L30 18 Q32 30 16 30 L-8 20Z','#e2483d')+P('M-10 -22 L10 -22','none','#fff',6)
    swirl = lambda c: P('M-28 0 Q-14 -30 14 -20 Q34 -4 14 16 Q-8 30 -24 12','none',c,14)
    for r in range(2):
        for c in range(6): b += washer(14+c*165,92+r*216,148,ins=duck if (r,c) == [(0,4),(0,1)][v] else sock if (r,c) == (1,(5,2)[v]) else swirl(['#ef6b5a','#fff','#f7c948','#9b7fd0'][(r*6+c)%4]))
    man = P('M-34 0 L-38 128 M34 0 L38 128','none','#f2c48f',30)+P('M-38 100 L-39 128 M38 100 L39 128','none','#fff',30)+P('M-38 106 L-38 108 M38 106 L38 108','none',RED,31)+E(-50,142,32,13,'#2b2b33')+E(50,142,32,13,'#2b2b33')+P('M-72 -10 L-78 52 L-8 52 L0 26 L8 52 L78 52 L72 -10Z','#fff')+''.join(P(f'M{x} {y} q-9 -13 -14 -3 q0 9 14 17 q14 -8 14 -17 q-5 -10 -14 3Z',RED) for x,y in ((-50,14),(-26,36),(28,34),(52,12),(4,8)))
    man += person(['#f5f5f0','#8ec07c'][v],look=(1 if v == 0 else -1,-.8),mouth='flat',brow=3,arms=[('M58 -118 Q96 -60 62 -34',None),('M-58 -118 Q-96 -60 -62 -34',None)])
    paper = P('M-104 -118 L0 -108 L104 -118 L104 -16 L0 -6 L-104 -16Z','#f4f1e6')+P('M0 -108 L0 -6','none','#c9c4b2',4)+T('號外',-52,-76,31,INK)+T(['長褲失蹤','襪子越獄'][v],50,-78,23,RED)+''.join(P(f'M{x} {y} L{x+72} {y}','none','#b9b4a4',4) for x in (-88,16) for y in (-58,-44,-30))+C(-104,-62,14,'#f2c48f')+C(104,-62,14,'#f2c48f')
    mx = 372 if v == 0 else 628; m = G(mx,392,1.13,0,cut(man+paper))+bubble(mx+(236 if v == 0 else -236),338,[['等緊條褲'],['洗埋條褲','先發現…']][v],30,(-120 if v == 0 else 120,-74))
    m += G(84 if v == 0 else 916,560,1,0,cut(cat('#f3efe6','sit',(.8 if v == 0 else -.8,-.6),'#c9c2b2')))
    f = R(-10,18,1020,13,'#9aa4ab'); tro = P('M0 -84 Q14 -100 2 -106 Q-12 -106 -10 -94','none','#8c959c',5)+P('M-52 -78 L52 -78 L64 150 L14 150 L0 -14 L-14 150 L-64 150Z',['#3d4f7a','#7a5a3a'][v])+R(-52,-78,104,15,'#22283c')+R(20,-50,68,40,'#fff7d6',4)+T('87號',54,-21,25,RED)
    cols = [('#fff','#d5deea'),('#f6a5b5','#e07f95'),('#9fd0f0','#6fa9d0'),('#ffe08a','#e0b84a'),('#b9e0b0','#86bd7a')]
    for i in range(7):
        x = 78+i*142
        if i == 3: f += G(x,128,.95,0,cut(tro))
        elif i != [2,4][v]: f += G(x,128,.84,(2,-2,1,0,-1,2,-2)[i],cut(shirt(*cols[(i*2+v)%5])))
    bag = lambda x,y,c: cut(P(f'M{x-76} {y} Q{x-92} {y-84} {x-20} {y-96} L{x-14} {y-118} L{x+16} {y-118} L{x+20} {y-96} Q{x+92} {y-84} {x+76} {y}Z',c)+P(f'M{x-20} {y-96} L{x+20} {y-96}','none','#fff',7)+R(x-26,y-66,52,30,'#fff',4))
    s = -1 if v else 1; q = lambda x: x if v == 0 else W-x
    return b, m, f+bag(q(730),580,'#4a86c8')+bag(q(900),580,'#d85a5a')+bag(q(816),486,'#5aa9a0')+cut(card(q(272),520,[['失襪招領','已有 143 隻左腳'],['洗極都唔白？','係天氣問題']][v],27,'#fff',"#2a6fb5",-2),r=3)

@window('clocks', '鐘錶', 'Clocks and watches', 'Every clock tells a different truth. The repairman’s eyepiece follows you.', '#6a4a34', (.06,.36,.70), (1.8,0,0), ['clocks_b'], '')
def clocks(v):
    b = R(0,0,W,H,['#e8d3a8','#cfdcc8'][v])+''.join(R(x*50,0,25,H,'#ffffff30') for x in range(20))
    L = [[('香港',10,8),('倫敦',2,8),('老闆',5,59),('老婆',10,10),('「就到」',11,38),('巴士',10,13)],[('東京',11,20),('紐約',21,20),('放工',5,58),('「五分鐘」',10,45),('上堂',8,30),('宵夜',11,55)]][v]
    for i,(t,h,mn) in enumerate(L):
        x, y = 92+i*163, 122 if i%2 == 0 else 176; b += clock(x,y,64,h,mn,rim=['#8a5327','#b3282c','#2d6a62','#37548c'][i%4])+card(x,y+100,[t],25,'#fff7d6',INK)
    for i in range(4): x = 120+i*250; b += R(x-46,356,92,150,'#7c4524',8)+P(f'M{x-58} 360 L{x} 306 L{x+58} 360Z','#5c3018')+clock(x,398,29,3+i*2,10+i*13)+C(x,476,14,GOLD)+P(f'M{x} 430 L{x} 470','none',GOLD,4)
    bx = 120+[3,0][v]*250; b += R(bx-24,318,48,30,'#2a1408',4)+E(bx+6,326,19,16,'#ffd32e')+C(bx+4,320,4,INK)+P(f'M{bx+22} 324 L{bx+44} 330 L{bx+22} 334Z','#ff8a1f')
    fix = person(['#4a6a58','#5a5078'][v],hair='#8b8784',look=(-.6,.8),mouth='flat',brow=4,arms=[('M58 -118 Q104 -66 34 -56',None),('M-58 -118 Q-104 -66 -34 -56',None)],over=P('M-30 -150 L-26 0 M30 -150 L26 0','none','#2b2b33',10),head=C(24,-212,37,'#22252b')+C(24,-212,30,'#dff2f6')+C(24,-210,17,'#241a1a')+C(31,-217,6,'#fff')+C(-34,-56,14,'#f2c48f')+C(34,-56,14,'#f2c48f')+C(0,-62,19,GOLD)+C(0,-62,14,'#fff'))
    m = G(500,486,1.42,0,cut(fix))+cut(R(-20,472,1040,120,'#7c4524'),R(-20,472,1040,15,'#a56236'))+cut(card([250,760][v],420,[['遲到專用錶','快十分鐘'],['修錶','唔修人生']][v],33,RED,'#fff3c9',[-4,4][v]),r=3)
    pw = lambda x,y,r,h,mn: cut(P(f'M{x} -20 L{x} {y-r*1.32}','none','#c9a03a',7)+C(x,y-r*1.28,r*.17,GOLD)+R(x-r*.1,y-r*1.22,r*.2,r*.18,GOLD)+clock(x,y,r,h,mn,'#fffdf4',GOLD))
    f = pw([190,820][v],230,104,10,8)+pw([850,170][v],176,78,7,22)
    for i in range(9): f += cut(R(32+i*114-13,470,26,100,['#5c3018','#2b2b33','#9aa4ab'][i%3],6)+clock(32+i*114,508,30,(i*5)%12,(i*17)%60,rim=['#c9a03a','#9aa4ab'][i%2]),r=3)
    return b, m, f

@window('optician', '眼鏡', 'Optician', 'The big eyes look at you wherever you stand. No moving parts: the pupils simply sit deeper than the face.', '#9fd2d6', (.06,.38,.50), (.8,0,0), ['optician_a'], '')
def optician(v):
    b = R(0,0,W,H,'#fff')
    for k in (-1,1): b += C(500+k*165,232,52,['#2b1c16','#17406b'][v])+C(500+k*165,232,25,'#000')+C(500+k*165+20,212,14,'#fff')
    # the face is a wall with two holes: the eyeballs are on the picture behind it
    skin = ['#f2c48f','#e8b27c'][v]
    hole = ''.join(f'M{500+k*165-92} 232 a92 82 0 1 0 184 0 a92 82 0 1 0 -184 0Z' for k in (-1,1))
    m = f'<path fill-rule="evenodd" fill="{["#bfe6e6","#f6d5c8"][v]}" d="M-20 -20H1020V580H-20Z M500 -60 m-400 300 a400 330 0 1 0 800 0 a400 330 0 1 0 -800 0Z"/>'
    m += f'<path fill-rule="evenodd" fill="{skin}" d="M100 240 a400 330 0 1 0 800 0 a400 330 0 1 0 -800 0Z {hole}"/>'+P('M'+hole[1:],'none','#a8683c',9)
    m += P('M236 120 Q330 66 430 116 M570 116 Q670 66 764 120','none','#2b2324',30)+E(500,356,54,44,'#e39a66')+P('M476 372 Q480 380 488 376 M524 372 Q520 380 512 376','none','#8c4a2a',7)+P('M390 452 Q500 520 610 452','none','#7c2a22',14)+C(250,390,44,'#ef9a80')+C(750,390,44,'#ef9a80')
    ch = [('睇',76),('唔到',56),('就要入',42),('嚟驗眼啦',31),('仲睇得到即係你冇事',18)]
    f = cut(specs(500,232,126,165,['#1d2a5a','#b3282c'][v],30),P('M-10 10 L330 116 M1010 10 L670 116','none','#8c959c',5))
    x = 104; f += cut(R(18,150,172,400,'#fffdf6',6)); y = 176
    for t,s in ch: y += s*1.16; f += T(t,x,y,s)
    for i in range(6): x = 262+i*132; f += cut(specs(x,512,30,36,[RED,'#1f7f78','#33333c','#c9822a','#6b4fa0','#2f7fd0'][(i+v*2)%6],9),R(x-5,520,10,60,'#8c959c'),r=3)
    return b, m, f+cut(card(900,424,[['驗眼免費','眨眼另計'],['買一隻眼','送一隻眼']][v],27,RED,'#fff3c9',3),r=3)

@window('salon', '理髮', 'Barber', 'Only the mirror shows who is in the chair.', '#7fa59a', (.06,.34,.68), (0,0,0), ['salon_a','salon_b'], '')
def salon(v):
    b = R(0,0,W,H,['#b9ddcf','#f2d3cf'][v])+''.join(R(x*84,380,80,180,['#fff','#5aa58f' if v == 0 else '#d98a84'][(x)%2]) for x in range(13))
    b += R(250,40,500,390,'#8a5327',18)+R(268,58,464,354,'#dff3f6',10)+P('M290 390 L470 70 L540 70 L360 390Z','#ffffff70')
    if v == 0:
        import math; mane = ''.join(C(500+math.cos(a/16*6.283)*128,248+math.sin(a/16*6.283)*122,50,['#c96f1e','#a85514'][a%2]) for a in range(16))
        face = mane+E(500,250,108,104,'#f5b64c')+C(424,166,24,'#f5b64c')+C(576,166,24,'#f5b64c')+eyes(500,232,40,24,(0,.3))+P('M480 268 L520 268 L500 290Z','#5c2a1a')+E(500,304,44,28,'#ffe3a8')+P('M480 268 L520 268 L500 290Z','#5c2a1a')+P('M500 290 L500 304 M470 312 Q486 324 500 306 Q514 324 530 312','none',INK,6)
        face += ''.join(R(500+k*66-28,112+abs(k)*22,56,24,['#f58fb0','#7ec8f0'][k%2],12) for k in (-2,-1,0,1,2))+P('M390 412 Q396 356 500 352 Q604 356 610 412Z','#fff')
    else:
        face = ''.join(C(500+dx,190+dy,56,'#fdfdf8') for dx,dy in ((-88,20),(-60,-44),(0,-70),(62,-44),(90,20),(-94,84),(94,84)))+E(500,256,76,92,'#4a4244')+E(412,250,30,15,'#4a4244')+E(588,250,30,15,'#4a4244')+eyes(500,234,32,22,(0,.2))+P('M484 306 Q500 316 516 306','none','#fff',6)+P('M390 412 Q396 356 500 352 Q604 356 610 412Z','#fff')
    b += face
    for i,t in enumerate(['剪髮　$60','剪少少 $60','剪太多 免費','問老婆 $80']): b += R(778,60+i*74,206,62,['#fff7d6','#ffe9a8'][i%2],5)+T(t,881,103+i*74,29,INK if i != 2 else RED)
    for i in range(6): b += R(24+i*36,150-(i%3)*14,27,90+(i%3)*14,['#e2483d','#3f8fd0','#f7c948','#6bb36a'][i%4],7)+R(31+i*36,134-(i%3)*14,13,18,'#fff',3)
    b += R(14,240,226,12,'#8a5327')
    bar = person('#fff',hair='#dcd8d0',look=(1,.2) if v == 0 else (.9,.2),mouth='worry',brow=6,arms=[('M58 -120 Q124 -128 152 -190',None),('M-58 -116 Q-92 -60 -60 -20',None)],over=R(20,-90,30,34,'#dfe7ea',4)+R(26,-108,8,34,RED,3),head=P('M150 -196 L214 -238 M150 -196 L222 -204','none','#aab4ba',10)+C(142,-184,11,'none',f'stroke="{RED}" stroke-width="8"')+C(156,-176,11,'none',f'stroke="{RED}" stroke-width="8"')+C(152,-190,15,'#f2c48f')+P('M44 -262 q10 14 0 22 q-10 -8 0 -22Z','#7fd0f0'))
    hairc = ['#b5601a','#fdfdf8'][v]; back = R(-104,-120,208,200,['#8f2430','#2a5f8a'][v],26)+R(-60,-206,120,80,['#8f2430','#2a5f8a'][v],20)+P('M-96 -104 Q0 -150 96 -104 L118 40 L-118 40Z','#fff')+''.join(C(dx,-250+dy,42,hairc) for dx,dy in ((-58,30),(-52,-24),(0,-52),(52,-24),(58,30),(0,10),(-26,24),(28,24)))+R(-124,-60,34,22,'#c3ccd2',8)+R(90,-60,34,22,'#c3ccd2',8)+R(-16,78,32,60,'#c3ccd2')
    m = G(236,560,1.24,0,cut(bar))+G(668,590,1.0,0,cut(back))+bubble(232,150,[['客人…','一向咁多毛？'],['剪少少','定剪晒？']][v],27,(10,66))
    pole = lambda x: cut(R(x-34,70,68,380,'#fff',30)+f'<clipPath id="p{x}"><rect x="{x-28}" y="104" width="56" height="312"/></clipPath><g clip-path="url(#p{x})">'+''.join(P(f'M{x-60} {150+i*46} L{x+60} {90+i*46}','none',[RED,'#2a62b5'][i%2],16) for i in range(9))+'</g>'+R(x-40,58,80,44,'#c3ccd2',16)+R(x-40,416,80,44,'#c3ccd2',16))
    comb = lambda x,y,c: R(x-90,y,180,22,c,6)+''.join(R(x-86+i*12,y+18,6,34,c,2) for i in range(15))
    f = pole(70)+cut(comb(350,496,'#e2483d'))+cut(card(600,520,[['唔准講「隨便」'],['剪壞唔使賠，會長返']][v],33,'#fff7d6',RED,-1),r=3)+cut(R(820,470,56,110,'#6bb36a',8)+R(834,440,28,34,'#fff',4)+R(890,490,56,90,'#3f8fd0',8)+R(904,462,28,30,'#fff',4))
    for i in range(3): x = 958+i*24; f += R(x,0,9,560,'#78838a')+P(f'M{x+4} 0 '+' '.join(f'L{x+4+(24 if k%2 else 0)} {k*70}' for k in range(9)),'none','#97a2a8',5)
    return b, m, f

TRANSPARENT = ('mid','front')
def render(kind, v):
    from PIL import Image, ImageFilter
    layers = dict(zip(('back','mid','front'), WIN[kind]['fn'](v))); OUT.mkdir(parents=True, exist_ok=True)
    for name, body in layers.items():
        base = OUT/f'{kind}_{v}_{name}'; html = base.with_suffix('.html'); png = base.with_suffix('.png')
        html.write_text(f'<!doctype html><meta charset="utf-8"><style>*{{margin:0}}body{{overflow:hidden;background:transparent}}</style>{svg(body)}')
        subprocess.run([CHROME,'--headless=new','--disable-gpu','--hide-scrollbars','--default-background-color=00000000','--window-size=1600,896',f'--user-data-dir={OUT}/profile_{kind}_{v}_{name}',f'--screenshot={png}',html.as_uri()], check=True, capture_output=True, timeout=60)
        im = Image.open(png).convert('RGBA')
        assert im.size == (1600, 896)
        if name != 'back':
            # colour the see-through part cream too, so that no dark line shows around the cut-outs
            a = im.getchannel('A'); base2 = Image.new('RGBA', im.size, (255,246,224,255)); base2.alpha_composite(im); base2.putalpha(a); im = base2
        im.save(png); html.unlink()
        import shutil; shutil.rmtree(f'{OUT}/profile_{kind}_{v}_{name}', ignore_errors=True)
BOARDS = {'dried_seafood':('#f3ede0','#c22a2a'),'herbs':('#7a1c1c','#f2c84b'),'roast':('#1b1b1f','#fff6e0'),'bakery':('#c22a2a','#ffffff'),'laundry':('#2466ad','#ffffff'),'clocks':('#3a3f44','#ffffff'),'optician':('#f1f1ec','#d33a2c'),'salon':('#d9621f','#ffe27a')}
def names():
    """A made-up name for each window. The two lucky characters must not start or sit inside any real shop name we know."""
    sys.path.insert(0, str(ROOT/'tools/city/neon')); import shop_names as sn
    n, real, out = sn.Names(41), sn.taken()[0], {}
    for k in WIN:
        for v in (0, 1):
            for i in range(400):
                r = n.make('hardware', 0, f'{k}{v}{i}')
                if not any(r['stem'] in x for x in real): break
            else: raise RuntimeError('no free name')
            en = {'dried_seafood':'DRIED SEAFOOD','herbs':'CHINESE MEDICINE','roast':'ROAST MEAT','bakery':'CAKE SHOP','laundry':'LAUNDRY','clocks':'WATCH CO.','optician':'OPTICAL CO.','salon':'BARBER SHOP'}[k]
            zh = {'dried_seafood':'海味','herbs':'藥行','roast':'燒臘','bakery':'餅店','laundry':'洗衣','clocks':'錶行','optician':'眼鏡公司','salon':'理髮'}[k]
            out[f'{k}_{v}'] = dict(zh=r['stem']+zh, en=r['stem_en']+' '+en, bg=BOARDS[k][v % 1], fg=BOARDS[k][1])
    return out
def board(key, n):
    """The name board: realistic, as agreed. No jokes up here."""
    base = OUT/f'{key}_board'; html = base.with_suffix('.html')
    html.write_text(f'<!doctype html><meta charset="utf-8"><style>*{{margin:0}}body{{overflow:hidden}}</style><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 180" width="1600" height="288">{R(0,0,1000,180,n["bg"])}{R(0,0,1000,8,"#ffffff30")}{R(0,170,1000,10,"#00000040")}{T(n["zh"],500,112,98,n["fg"],"wei" if key[:4] in ("drie","herb","roas") else "hei","middle","letter-spacing=\"20\"")}{T(n["en"],500,156,29,n["fg"],"en","middle","letter-spacing=\"3\"")}</svg>')
    subprocess.run([CHROME,'--headless=new','--disable-gpu','--hide-scrollbars','--window-size=1600,288',f'--user-data-dir={OUT}/profile_{key}_board',f'--screenshot={base}.png',html.as_uri()], check=True, capture_output=True, timeout=60)
    import shutil; html.unlink(); shutil.rmtree(f'{OUT}/profile_{key}_board', ignore_errors=True)
def info(): return [{k: x for k, x in w.items() if k != 'fn'} for w in WIN.values()]
if __name__ == '__main__':
    todo = [(k, v) for k in (sys.argv[1:] or WIN) for v in (0, 1)]
    with ThreadPoolExecutor(5) as p: list(p.map(lambda a: render(*a), todo))
    N = names()
    with ThreadPoolExecutor(5) as p: list(p.map(lambda a: board(*a), N.items()))
    (OUT/'windows.json').write_text(json.dumps(dict(windows=info(), names=N), ensure_ascii=False, indent=1)); print(len(todo)*3, 'layers')
