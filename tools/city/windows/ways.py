"""Ways to put the ball and cone people into a window, for the owner to compare on docs/LAYERED_WINDOWS.html.

  python tools/city/windows/ways.py      draw them into captures/windows/way_*.png
Only the picture that differs is drawn: `same` names the picture that is taken from another window instead.
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
import windows as w
from windows import *
CHOSEN, HIDDEN = 'way_paper', ('way_hands', 'way_shaded')   # the owner chose paper without hands on 25 December 2026. The other two are kept here but not shown or drawn
WAYS = {}
def way(key, name, text, unit='', depth=None, side=None, sway=(0,0,0), same=(None,None,None), turns=0):
    def add(fn): WAYS[key] = dict(name=name, text=text, depth=depth or WIN['roast']['depth'], side=side or WIN['roast']['side'], sway=sway, same=same, turns=turns, fn=fn); return fn
    return add
def counter_scene(cook):
    """The middle board of the roast shop, with the cook on it instead of on the back wall, so all of these compare fairly."""
    m = G(610,600,1.28,0,cut(cook))+cut(R(-20,470,1040,120,'#b9c2c8'),R(-20,470,1040,14,'#e9eef0'))
    return m+''.join(cut(R(70+i*180,424,130,50,'#e2483d',6),P(f'M{78+i*180} 430 Q{135+i*180} 396 {192+i*180} 430Z','#fff'),R(84+i*180,414,44,15,'#b5461d',4),R(132+i*180,412,44,15,'#d9a03c',4),r=3) for i in (0,1))
def tiles():
    menu = ['燒鵝飯 $58','叉燒飯 $46','油雞飯 $44','切雞飯 $44','雙拼飯 $54','例湯 $12']
    return R(0,0,W,H,'#e6f0ec')+''.join(R(x*62+2,y*42+2,58,38,['#f8fcfa','#eef6f3'][(x+y)%2],3) for x in range(17) for y in range(14))+''.join(R(26+i*160,18,148,60,[RED,'#1f7f58'][i%2],5)+T(t,100+i*160,58,25,'#fff') for i,t in enumerate(menu))
def rail(): return R(-10,16,1020,16,'#aeb7bd')+''.join(G(x,214,1.06,r,cut(hook(-186,-140)+goose())) for x,r in ((60,1),(165,-2),(270,2),(940,-1)))
SHARE = ('way_paper_0_back', None, 'way_paper_0_front')
@way('way_paper','Paper, no hands','Exactly the street people, cut out of paper. Things stand, hang or stick in something nearby, like the cleaver in the block.')
def paper(v): return tiles(), counter_scene(roast_cook(-20))+chop_block(755), rail()
@way('way_hands','Paper with ball hands','The same, plus two small balls for hands. They float, like the head. Now people can count, weigh, cut and read the paper.', same=SHARE)
def hands_(v): return None, counter_scene(roast_cook(-20,hands=True)), None
@way('way_shaded','Painted like the models','The same drawing with the light and shadow of the 3D people. Closest to the bus stop, but it stops looking like cut paper next to the cat and the goose.', same=SHARE)
def shaded(v): return None, counter_scene(roast_cook(-20,shade=True)), None
@way('way_follow','The head follows you','Seven heads, turned a little further each time. The window shows the one that faces the bus, so the cook watches you all the way past.', same=SHARE, turns=7)
def follow(v): return None, [counter_scene(roast_cook(-54+18*i,sweat=False)) for i in range(7)], None
@way('way_heads','Only heads','A row of heads at the counter, all staring at the last egg tart. No bodies to dress, so it is the quickest to make in many versions. These are the kinds of people who wait at our stops.', side='#e0a458', depth=(.06,.32,.66), sway=(0,0,0))
def heads(v):
    cast = [('queue_a','man','swept','black',''),('queue_b','older_woman','perm','salt',''),('queue_c','child','bowl','black',''),('queue_d','woman','ponytail','dark_brown',''),('queue_e','older_man','parted','grey','g'),('queue_f','woman','fringed','soft_black','')]
    m = ''
    for i,(who,kind,hr,tint,g) in enumerate(cast):
        x = 85+i*166; yaw = (500-x)*.085; r = Body(kind).R*1.16; y = 330+[0,18,60,8,-6,14][i]
        m += G(x,y,1,0,cut(G(0,r*.98,1,0,P(f'M{-r*.5} 0 L{r*.5} 0 L{r*1.05} 190 L{-r*1.05} 190Z',['#5c7fa8','#c56b7c','#f3efe2','#e0b04c','#8aa078','#39404d'][i])),head(r,who,hr,tint,yaw=yaw,pitch=16,eyes='wide',brow=.03,extra=glasses(r,yaw,16) if g else '')))
    m += cut(R(-20,474,1040,120,'#d99a55'),R(-20,474,1040,16,'#f0bb7a'))
    f = R(-10,0,1020,30,'#fff')+''.join(P(f'M{i*100-10} 26 Q{i*100+40} 78 {i*100+90} 26Z',[RED,'#fff'][i%2]) for i in range(11))
    return bakery_wall(Pick('bakery', 0)), m, f+cut(P('M440 560 L452 520 L548 520 L560 560Z','#e9eef0')+E(500,518,58,12,'#f8fbfc')+tart(500,496,1.25))+cut(card(730,524,['最後一個！'],34,RED,'#fff3c9',-2),r=3)
def info(): return {k: {a: b for a, b in x.items() if a != 'fn'} for k, x in WAYS.items()}
def jobs():
    for k, x in WAYS.items():
        if k in HIDDEN: continue
        b, m, f = x['fn'](0)
        if isinstance(m, list): yield from ((k, i, (None, q, None)) for i, q in enumerate(m))
        else: yield (k, 0, (b, m, f))
if __name__ == '__main__':
    todo = [j for j in jobs() if not sys.argv[1:] or j[0] in sys.argv[1:]]
    w.draw_all([x for j in todo for x in w.layers(*j)])
    print(len(todo), 'ways drawn')
