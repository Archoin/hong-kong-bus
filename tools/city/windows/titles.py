"""Shop titles: classic boards with a plain lucky name, newer boards with a small joke. tools/city/constructor/shops.py calls dress() for every block it fills.

  python tools/city/windows/titles.py --sheet         one example of each way
  python tools/city/windows/titles.py --pool          every joke title

Rules, each after real shops (docs/SHOP_TITLES.html has the photos):
  1 A shop has one title, on the front it faces. No other face says the name as if it were another shop.
  2 A shop has one board at one height over all its openings, and round a corner the board goes on. The constructor builds it so (rule 23 there); nothing is laid over anything here.
  3 Round a corner the other street gets the name in English.
  4 An awning says what is sold, not the name once more.
  5 The way of making the title fits the trade, and no two shops side by side use the same one.
  6 Nothing is shaded in the picture: no shadow, no thick edge, no shine. The picture is flat colour. A second picture (relief) says what stands out, and the light of the game does the rest.
  7 A shop is classic or new (titles_new.py). Only the new ones joke, and each tells its joke once, in the title.
  8 On a long board the name fills about half of it: the Chinese and the English name stand on one line, as on Kwun Kee Tailor's band on Portland Street (2006), and the letters are set apart.
"""
import hashlib, json, math, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import numpy as np
from PIL import Image, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter
import stores as S
from windows import ROOT, OUT, WIN, draw_all, names, TRADE
import corner as C
from titles_new import JOKES, NEW, ICON, WAYS as NEW_WAYS
S_EN = {k: v[1] for k, v in TRADE.items()}
def mix(a, b, k): return '#'+''.join('%02x' % round(int(a[i:i+2],16)*(1-k)+int(b[i:i+2],16)*k) for i in (1,3,5))
CJK = {'wei':"'Weibei TC'",'kai':"'BiauKaiTC','Kaiti TC'",'li':"'Libian TC'",'xing':"'Xingkai TC'",'song':"'Songti TC'",'bao':"'Baoli TC'",'hei':"'PingFang HK'",'round':"'Yuanti TC'",'lan':"'Lantinghei TC'",'wawa':"'Wawati TC'",'pen':"'HanziPen TC'"}
LATIN = {'block':("'Helvetica Neue'",700,'Helvetica Neue:bold'),'wide':("'Copperplate'",700,'Copperplate:bold'),'serif':("'Baskerville'",700,'Baskerville:bold'),'didot':("'Bodoni 72'",700,'Bodoni 72:bold'),'futura':("'Futura'",500,'Futura:medium'),'cond':("'Avenir Next Condensed'",700,'Avenir Next Condensed:bold'),'round':("'Arial Rounded MT Bold'",400,'Arial Rounded MT Bold'),
 'script':("'Brush Script MT'",400,'Brush Script MT'),'type':("'American Typewriter'",700,'American Typewriter:bold'),'thin':("'Bradley Hand'",700,'Bradley Hand:bold'),'inline':("'Phosphate'",400,'Phosphate:style=Inline'),'hand':("'Marker Felt'",700,'Marker Felt:style=Wide'),'slab':("'Rockwell'",700,'Rockwell:bold')}
# what a shop writes at the ends of a long board, on a stepped band and on its awning
SELLS = {'dried_seafood':(('花膠','海參'),('冬菇','瑤柱')),'herbs':(('配方','執藥'),('參茸','燕窩')),'roast':(('馳名','燒鵝'),('斬料','外賣')),'bakery':(('即日','鮮焗'),('生日','蛋糕')),'laundry':(('乾洗','濕洗'),('改衣','熨衫')),'clocks':(('修理','鐘錶'),('換電','換帶')),'optician':(('驗眼','配鏡'),('隱形','眼鏡')),'salon':(('剪髮','電髮'),('洗頭','修面')),
 'restaurant':(('生猛','海鮮'),('筵席','小菜')),'cafe':(('早餐','常餐'),('奶茶','多士')),'noodle':(('雲吞','水餃'),('生滾','靚粥')),'bar':(('凍飲','生啤'),('歡樂','時光')),'dimsum':(('即叫','即蒸'),('蝦餃','燒賣')),'italian':(('柴火','薄餅'),('手工','意粉')),'sushi':(('刺身','手卷'),('清酒','外賣')),'burger':(('漢堡','薯條'),('奶昔','凍飲')),
 'exchange':(('人仔','日圓'),('美金','歐羅')),'fashion':(('新裝','到店'),('男裝','女裝')),'wine':(('紅酒','白酒'),('威士忌','清酒')),'clinic':(('全科','診症'),('補牙','洗牙')),'grocery':(('糧油','雜貨'),('凍飲','紙巾')),'tea':(('普洱','龍井'),('茶具','禮盒')),'jewellery':(('足金','首飾'),('來圖','訂造')),'antiques':(('玉器','瓷器'),('字畫','收購'))}
SELLS_EN = {'bar':'ALES · STOUTS · WINES','italian':'PIZZA · PASTA · WINE','burger':'BURGERS · FRIES · SHAKES','sushi':'SASHIMI · ROLLS · SAKE','wine':'WINES · WHISKY · SAKE','cafe':'MILK TEA · TOAST · SETS'}
# how a trade makes its title when it is classic, the commonest first
WAYS = {'dried_seafood':('raised','lightbox','gold'),'herbs':('raised','gold'),'roast':('lightbox','raised','neon'),'bakery':('raised','printed','box'),'laundry':('lightbox','box'),'clocks':('gold','box'),'optician':('lightbox','box'),'salon':('lightbox','neon'),'restaurant':('gold','neon','box'),'cafe':('box','neon','lightbox'),'noodle':('lightbox','gold','raised'),
 'bar':('pub','neon'),'dimsum':('lightbox','neon','raised'),'sushi':('gold','lightbox'),'exchange':('printed','box'),'wine':('pub','gold'),'clinic':('box','lightbox'),'grocery':('printed','lightbox'),'tea':('gold','raised'),'jewellery':('gold','box'),'antiques':('gold','raised')}

# ---------------------------------------------------------------- letters. All lengths are centimetres on the wall
def R(x, y, w, h, c, r=0, e=''): return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(0,w):.1f}" height="{max(0,h):.1f}" rx="{r}" fill="{c}" {e}/>'
def zh(t, x, y, size, c, hand, e='', gap=.08):
    """Chinese letters around the point x, with their middle at the height y."""
    n = len(t); step = size*(1+gap); return ''.join(f'<text x="{x+(i-(n-1)/2)*step:.1f}" y="{y+size*.36:.1f}" font-size="{size:.1f}" text-anchor="middle" font-family="{CJK[hand]}" font-weight="{400 if hand == "round" else 700 if hand in ("wei","kai","li","xing","bao","wawa","pen") else 900}" fill="{c}" {e}>{ch}</text>' for i, ch in enumerate(t))
def wide_zh(t, size, gap=.08): return len(t)*size*(1+gap)
def fit_zh(t, w, h, gap=.08): return min(h, w/(len(t)*(1+gap)))
@lru_cache(None)
def font(f): a, b = subprocess.run(['fc-match','-f','%{file}|%{index}',LATIN[f][2]], capture_output=True, text=True).stdout.split('|'); return ImageFont.truetype(a, 200, index=int(b))
@lru_cache(None)
def wide1(t, f): return font(f).getlength(t)/200
def wide_en(t, size, f, sp=0): return wide1(t, f)*size+sp*len(t)
def en(t, x, y, size, c, f='block', e='', sp=0, a='middle'):
    n = wide_en(t, size, f, sp); x0 = x-(n-sp)/2 if a == 'middle' else x-n if a == 'end' else x; return f'<text x="{x0:.1f}" y="{y+size*.35:.1f}" font-size="{size:.1f}" font-family="{LATIN[f][0]}" font-weight="{LATIN[f][1]}" letter-spacing="{sp}" fill="{c}" {e}>{t.replace("&","&amp;")}</text>'
def fit_en(t, w, h, f, sp=0): return min(h, (w-sp*len(t))/max(wide1(t, f), .01))
def lum(c): return sum(k*int(c[i:i+2], 16)/255 for k, i in ((.3,1),(.59,3),(.11,5)))
def two(pair, x, H, size, c, hand='hei'): return ''.join(zh(t, x, H/2+(i-.5)*size*1.2, size, c, hand, gap=.05) for i, t in enumerate(pair))
UP, LOW, CUT = '#ff0000', '#800000', '#0000ff'          # in the relief picture: stands out like a letter, stands out like a frame, is cut in
class Sign:
    """One face of a title: what it says and how large it is. night: the lights are on. relief: what stands out, drawn beside the picture."""
    def __init__(s, w, h, shop, seed, night=False): s.w, s.h, s.t, s.seed, s.night, s.r = w*100, h*100, shop, seed, night, random.Random(seed); s.k = shop['design']; s.bg, s.fg = shop['bg'], shop['fg']; s.defs, s.hi, s.glow = {}, [], False
    def blur(s, d): k = f'b{int(d*10)}'; s.defs[k] = f'<filter id="{k}" x="-30%" y="-60%" width="160%" height="220%"><feGaussianBlur stdDeviation="{d}"/></filter>'; return f'filter="url(#{k})"'
    def up(s, f, c, how=UP): s.hi.append(f(how)); return f(c)          # flat in the picture, raised in the relief
    def lines(s, xs=(), ys=(), c=None, w=.8):      # joins between planks, tiles or sheets
        f = lambda c: ''.join(R(x-w/2,0,w,s.h,c) for x in xs)+''.join(R(0,y-w/2,s.w,w,c) for y in ys); s.hi.append(f(CUT)); return f(c) if c else ''
    def frame(s, c, i=1, w=3, r=0): f = lambda c: f'<rect x="{i+w/2}" y="{i+w/2}" width="{s.w-2*i-w:.1f}" height="{s.h-2*i-w:.1f}" rx="{r}" fill="none" stroke="{c}" stroke-width="{w}"/>'; return s.up(f, c, LOW)
    def lit(s, f, c, hot=None, d=6):
        """Letters that shine at night, with their glow in the air. By day they are plain."""
        s.glow = True; s.hi.append(f(UP)); return f(c) if not s.night else f'<g {s.blur(d)}>{f(c)}{f(c)}</g>'+f(hot or mix(c,'#ffffff',.55))
    def halo(s, f, c, light='#ffd9a0'):
        """Solid letters with the light behind them."""
        s.glow = True; s.hi.append(f(UP)); return f(c) if not s.night else f'<g {s.blur(7)}>{f(light)}{f(light)}</g><g {s.blur(2)}>{f(light)}</g>'+f(c)
    def hand(s, *H): return s.r.choice(H)
    def words(s): t = s.t; i = len(t['en'])-len(S_EN[t['design']]); return t['zh'][:2], t['zh'][2:], t['en'][:i].strip(), S_EN[t['design']]
def cap(t): return ' '.join(w.capitalize() for w in t.split())
def icon(s, name, x, y, size, how=None, line=None, w=4, on='#000000'):
    """A small picture. line: only its outline, as a tube or a pen would draw it. on: the colour behind it; on a pale board the white parts turn dark blue."""
    pale = lum(on) > .7
    g = lambda body: f'<g transform="translate({x:.1f} {y:.1f}) scale({size/100:.3f})">{body}</g>'
    f = lambda c: g(''.join(f'<path d="{d}" fill="{c or ("#3b6ea5" if pale and q == "#ffffff" else q)}" fill-rule="evenodd"/>' for d, q in ICON[name])) if not line else g(''.join(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linejoin="round"/>' for d, q in ICON[name]))
    return f if line else s.up(f, None, how or LOW)

LONG = 6.5          # a board so many times as long as it is high carries its name in both languages on one line
def pair(s, z, hand, t, f, x0, x1, y, size, draw, lead='zh', pic=0, share=.58, k=1.):
    """Rule 8: the Chinese and the English name side by side, the letters set apart until they fill `share` of the room. lead: which one stands left. k: how large the English is beside the Chinese. pic: room for a picture before them. Returns the drawing and the middle of that picture."""
    room = x1-x0; q = 0 if f == 'script' else .34*k; W = lambda a, g: pic+len(z)*a*(1+g)-a*g+a*(.75+g)+wide_en(t, a*k, f, a*g*q)          # joined writing keeps its letters together
    a = size*min(1, room*.92/W(size, .05)); g = max([.05]+[i/100 for i in range(5, 71) if W(a, i/100) <= room*share]); sp = a*g*q; w = W(a, g); l = (x0+x1)/2-w/2+pic; wz, wt = len(z)*a*(1+g)-a*g, wide_en(t, a*k, f, sp)
    xz, xt = (l+wz/2, l+wz+a*(.75+g)) if lead == 'zh' else (l+wt+a*(.75+g)+wz/2, l)
    return draw(lambda c: zh(z, xz, y, a, c, hand, gap=g)+en(t, xt, y, a*k, c, f, sp=sp, a='start')), l-pic+min(pic, s.h*.7)/2
def long(s): return s.w > LONG*s.h
def broad(s, c, f, hand, how='up', lead='en', size=.50, c2=None, pic=None, text=None, on='#000000'):
    """A new title on a long board: picture, both names on one line, the small line below."""
    put = dict(up=lambda g: s.up(g, c), lit=lambda g: s.lit(g, c), halo=lambda g: s.halo(g, c))[how]; m = 0 if pic is False else s.h*.80; o, x = pair(s, s.t['zh'], hand, text or s.t['en'], f, 14, s.w-14, s.h*.41, s.h*size, put, lead, m); l = s.t['line']; b = fit_zh(l, s.w*.6, s.h*.17, .16); c2 = c2 or c; g = lambda c: zh(l, s.w/2, s.h*.84, b, c, 'hei', gap=.16)
    return o+('' if pic is False else pic(x, s.h*.41, s.h*.62) if pic else icon(s, s.t['icon'], x, s.h*.41, s.h*.62, on=on))+(s.up(g, c2, LOW) if how == 'up' else s.lit(g, c2, d=2))
def title_zh(s, x0, x1, hand, y, size, order, draw, f='block', keep=False):
    """The lucky name large and the trade smaller beside it, or all in one size. order -1: read from the right, as old shops do. On a long board that it would leave empty, the English name stands beside it (s.both) instead of below."""
    s.both = False
    stem, trade, _, _ = s.words(); big = s.r.random() < .6 and s.w >= 230; w = x1-x0
    if s.w < 230 and y > s.h*.45:            # a narrow front without an English line: the trade goes below the name
        a = fit_zh(stem, w, size*.80, .14); b = fit_zh(trade, w*.94, size*.40, .1); o = stem[::order], trade[::order]
        return draw(lambda c: zh(o[0],(x0+x1)/2,y-size*.23,a,c,hand,gap=.14)+zh(o[1],(x0+x1)/2,y+size*.44,b,c,hand,gap=.1))
    if s.w > 560: size *= 1.03 if y < s.h*.45 else 1.14; big = False
    k = .66 if big else 1.; n = len(trade); a = min(size, w/(2*1.12+.25+n*k*1.1)); b = a*k; g = max(.1, min(.75, (w*.80/a-(2+.25+n*k))/(2+n*k))) if s.w > 560 else .1; W = 2*a*(1+g)+a*.25+n*b*(1+g); l = (x0+x1)/2-W/2
    if long(s) and W < (x1-x0)*.5: s.both = True; return pair(s, (stem+trade)[::order], hand, s.t['en'], f, x0, x1, y if keep else s.h*.5, size if keep else s.h*.58, draw, 'zh' if order == 1 else 'en', k=.74, share=.66)[0]
    if order == 1: xs, xt = l+a*(1+g), l+W-n*b*(1+g)/2
    else: xs, xt = l+W-a*(1+g), l+n*b*(1+g)/2
    return draw(lambda c: zh(stem[::order],xs,y,a,c,hand,gap=g)+zh(trade[::order],xt,y+(a-b)*.32,b,c,hand,gap=g))
def side_words(s, c, hand):
    """What is sold, in two small pairs at both ends of a wide board. Returns the drawing and the room left between."""
    if s.w < 520: return '', 14, s.w-14
    a = s.h*.27; m = a*2.6; p, q = SELLS[s.k]; n = lambda p: a*min(1, 2/max(map(len, p))); return s.up(lambda c: two(p, m*.62+6, s.h, n(p), c, hand)+two(q, s.w-m*.62-6, s.h, n(q), c, hand), c, LOW), m*1.25+10, s.w-m*1.25-10

# ---------------------------------------------------------------- seven classic ways
def lightbox(s):
    """A plastic face lit from behind, letters of coloured plastic: 生記 on Hillier Street, 藝精 on Shanghai Street."""
    dark = lum(s.bg) < .5; bg, fg = (s.bg, s.fg) if not dark or s.k in ('laundry','salon') else ({'noodle':'#f6efdc','roast':'#fbf3dc','dimsum':'#f3f5ea'}.get(s.k,'#f4f1e6'), s.bg if lum(s.bg) > .08 else '#b3282c'); hand = s.hand('wei','kai','li','hei'); fg2 = s.r.choice(('#1f5d8a','#1f7f58','#2b2b2b')) if lum(bg) > .5 else '#ffffff'
    o = R(0,0,s.w,s.h,bg); e = s.words(); latin = s.r.random() < .7 or s.k in ('optician','laundry','clinic'); sd, a, b = side_words(s, fg2, 'hei' if hand == 'hei' else hand); n = round(s.w/125); o += s.lines([s.w*i/n for i in range(1,n)], c=mix(bg,'#000000',.12))
    y, z = (s.h*.40, s.h*.60) if latin else (s.h*.5, s.h*.74); o += title_zh(s, a, b, hand, y, z, 1, lambda f: s.up(f, fg))+sd
    if latin and not s.both: t = f'{e[2]} {e[3]}'; f = 'block' if hand == 'hei' else s.r.choice(('block','cond','serif')); q = fit_en(t, (b-a)*.86, s.h*.17, f, 1.5); o += s.up(lambda c: en(t, (a+b)/2, s.h*.85, q, c, f, sp=1.5), fg2, LOW)
    return o+s.frame('#8d9196', 0, 3)
def raised(s):
    """Thick cut letters on a coloured board, often read from the right: 公和 on Queen's Road West, 春回堂 on Stanley Street, 合利."""
    bg, fg = s.bg, s.fg; goldy = s.k in ('herbs','roast','dimsum') and lum(bg) < .45; hand = s.hand('wei','wei','li','kai'); order = -1 if s.k in ('dried_seafood','herbs','noodle') or s.r.random() < .3 else 1; e = s.words(); latin = s.k not in ('dried_seafood','herbs') or s.r.random() < .4; fg = '#e9c25a' if goldy else fg
    o = R(0,0,s.w,s.h,bg); sd, a, b = side_words(s, fg, hand); y, z = (s.h*.41, s.h*.58) if latin else (s.h*.5, s.h*.72); o += title_zh(s, a, b, hand, y, z, order, lambda f: s.up(f, fg))+sd
    if latin and not s.both: t = f'{e[2]} {e[3]}'; sp = 4 if s.w > 260 else 1; q = fit_en(t, (b-a)*.88, s.h*.17, 'block', sp); o += s.up(lambda c: en(t, (a+b)/2, s.h*.83, q, c, 'block', sp=sp), fg)
    return o+s.frame(mix(bg,'#ffffff',.55), 2, 2.5)
def gold(s):
    """Gilded letters on dark timber: 廣泰號 on New Street, 潮苑 in Wan Chai."""
    bg = s.bg if lum(s.bg) < .2 else s.r.choice(('#17120e','#2a120e','#12201b')); hand = s.hand('wei','li','xing','kai'); o = R(0,0,s.w,s.h,bg)+s.lines(ys=[s.h*i/5 for i in range(1,5)], c=mix(bg,'#000000',.35)); g = '#e5bb55'; e = s.words(); sd, a, b = side_words(s, g, hand)
    latin = s.r.random() < .55; y, z = (s.h*.41, s.h*.55) if latin else (s.h*.5, s.h*.70); o += title_zh(s, a, b, hand, y, z, s.r.choice((1,1,-1)), lambda f: s.up(f, g), 'serif')+sd
    if latin and not s.both: t = cap(f'{e[2]} {e[3]}'); f = s.r.choice(('serif','didot')); q = fit_en(t, (b-a)*.8, s.h*.15, f, 1); o += s.up(lambda c: en(t, (a+b)/2, s.h*.84, q, c, f, sp=1), g)
    return o+s.frame(g, 4, 1.8)
def pub(s):
    """Painted timber with mouldings and gold letters: McSorley's on Elgin Street."""
    bg = s.bg if .02 < lum(s.bg) < .3 else s.r.choice(('#4a1220','#14322c','#16263c')); g = '#f0cd72'; o = R(0,0,s.w,s.h,bg)+s.up(lambda c: R(0,0,s.w,7,c)+R(0,s.h-7,s.w,7,c), mix(bg,'#ffffff',.14), LOW); e = s.words(); f = s.r.choice(('serif','wide','didot'))
    if long(s): sd, a, b = side_words(s, g, 'kai'); l = SELLS_EN.get(s.k, e[3]); q = fit_en(l, (b-a)*.5, s.h*.12, 'wide', 2.5); return o+sd+pair(s, s.t['zh'], 'kai', cap(s.t['en']) if f != 'wide' else s.t['en'], f, a, b, s.h*.43, s.h*.50, lambda q: s.up(q, g))[0]+s.up(lambda c: en(l, (a+b)/2, s.h*.77, q, c, 'wide', sp=2.5), g, LOW)+s.frame(g, 12, 1.2)
    t = cap(e[2]) if f != 'wide' else e[2]; w = s.w-34; wide = s.w > 330; a = fit_en(t, w*(.62 if wide else .95), s.h*.42, f, 1.5); o += s.up(lambda c: en(t, s.w/2, s.h*.43, a, c, f, sp=1.5), g); line = SELLS_EN.get(s.k, e[3]); b = fit_en(line, w*.8, s.h*.12, 'wide', 1.5); o += s.up(lambda c: en(line, s.w/2, s.h*.73, b, c, 'wide', sp=1.5), g, LOW)
    if wide: z = s.t['zh']; b_ = fit_zh(z[:2], s.w*.12, s.h*.30, .05); o += s.up(lambda c: zh(z[:2], 24+b_, s.h*.45, b_, c, 'kai')+zh(z[2:][:3], s.w-24-b_*len(z[2:][:3])*.54, s.h*.45, fit_zh(z[2:][:3], s.w*.14, b_, .05), c, 'kai'), g)
    return o+s.frame(g, 12, 1.2)
def printed(s):
    """A printed strip with goods at one end: the mini supermarket at New Street. It is print, so nothing on it stands out."""
    bg = s.bg if lum(s.bg) < .75 else s.fg; fg = '#ffffff' if lum(bg) < .6 else '#a8262a'; o = R(0,0,s.w,s.h,bg); m = min(s.w*.24, 120); c2 = '#ffe14a' if lum(bg) < .6 else '#1f7f58'
    o += f'<path d="M0 0 H{m:.1f} L{m*.80:.1f} {s.h} H0Z" fill="{c2}"/><path d="M{m:.1f} 0 h7 L{m*.80+7:.1f} {s.h} h-7Z" fill="#fff"/>'+GOODS_PIC(s.k, m*.42, s.h*.90, s.h/100); a, b = m+14, s.w-12; o += title_zh(s, a, b, 'hei', s.h*.38, s.h*.56, 1, lambda f: f'<g stroke="{mix(bg,"#000000",.55)}" stroke-width="4" stroke-linejoin="round">{f(fg)}</g>'+f(fg), keep=True)
    p, q = SELLS[s.k]; line = '　'.join((*p,*q)); return o+zh(line, (a+b)/2, s.h*.84, fit_zh(line, (b-a)*.86, s.h*.19, .02), c2, 'hei', gap=.02)
def GOODS_PIC(k, x, y, u):
    """A small picture for the end of a printed strip, drawn here so that it is nobody's product."""
    P = lambda d, c: f'<path d="{d}" fill="{c}" stroke="#ffffff" stroke-width="1.4"/>'
    can = lambda dx, c: P(f'M{dx-11} -46 h22 l3 5 v38 l-3 4 h-22 l-3 -4 v-38Z', c)+f'<rect x="{dx-14}" y="-31" width="28" height="13" fill="#fff"/>'
    D = {'grocery': can(-20,'#2a62b5')+can(12,'#d8302a'), 'bakery': P('M-36 -4 Q-40 -44 0 -46 Q40 -44 36 -4Z','#d98f3a')+''.join(f'<path d="M{i} -40 q8 8 4 18" stroke="#f6d79a" stroke-width="4" fill="none"/>' for i in (-20,-2,16)), 'exchange': P('M-38 -44 h66 v32 h-66Z','#3f8a5a')+P('M-28 -32 h66 v32 h-66Z','#5aa878')+'<circle cx="5" cy="-16" r="10" fill="#fff"/>'}
    return f'<g transform="translate({x:.1f} {y:.1f}) scale({u*1.25:.2f})">{D.get(k, D["grocery"])}</g>'
def box(s):
    """Thick coloured box letters that glow, on a plain panel: 759 on Des Voeux Road West, 樂華 on Lower Lascar Row."""
    c = s.fg if lum(s.bg) < .45 else s.bg if lum(s.bg) < .6 else s.fg; pan = s.r.choice(('#eceae4','#2c2f33')) if lum(s.bg) > .45 else s.bg; c = c if abs(lum(c)-lum(pan)) > .25 else ('#c5281f' if lum(pan) > .5 else '#ffd75a'); hand = s.hand('hei','round','wei'); e = s.words(); o = R(0,0,s.w,s.h,pan if not s.night else mix(pan,'#000000',.72)); n = max(1, round(s.w/60)); o += s.lines([s.w*i/n for i in range(1,n)], c=mix(pan,'#000000',.8 if s.night else .15))
    sd, a, b = side_words(s, c, 'hei'); t = f'{e[2]} {e[3]}'; q = fit_en(t, (b-a)*.80, s.h*.15, 'round', 1); return o+title_zh(s, a, b, hand, s.h*.38, s.h*.58, 1, lambda f: s.lit(f, c), 'round')+('' if s.both else s.lit(lambda c: en(t, (a+b)/2, s.h*.87, q, c, 'round', sp=1), c, d=3))+sd
def neon(s):
    """Glass tubes along the letters on a dark box, as before 2010."""
    c, d = random.Random(s.seed).choice((('#ff3b30','#39ff88'),('#ff4fa0','#5ad1ff'),('#ffb02e','#ff3b30'),('#39e6c8','#ff4fa0'))); hand = s.hand('wei','li','round'); o = R(0,0,s.w,s.h,'#15171b' if s.night else mix(s.bg,'#000000',.45) if lum(s.bg) < .5 else '#23303a'); e = s.words(); on = s.night; s.glow = True
    sd, a, b = side_words(s, mix(d,'#ffffff',.5) if on else mix(d,'#ffffff',.75), 'hei'); fill = mix(c,'#000000',.72) if on else mix(c,'#000000',.15); o += title_zh(s, a+8, b-8, hand, s.h*.41, s.h*.56, 1, lambda f: f(fill)+tube(s, f, c), 'round'); t = f'{e[2]} {e[3]}'
    q = fit_en(t, (b-a)*.76, s.h*.17, 'round', 2); return o+('' if s.both else s.lit(lambda c: en(t, (a+b)/2, s.h*.81, q, c, 'round', sp=2), d if on else mix(d,'#ffffff',.6), d=3))+tube(s, lambda _: f'<rect x="6" y="6" width="{s.w-12:.1f}" height="{s.h-12:.1f}" rx="7"/>', d, 2.4)+sd
def tube(s, q, c, w=2.2):
    """A glass tube along the edge of a shape: a pale tube by day, a line of light by night."""
    k = lambda col, sw, x='': f'<g fill="none" stroke="{col}" stroke-width="{sw}" stroke-linejoin="round" {x}>{q("none")}</g>'; s.glow = True; s.hi.append(k(UP, w)); return k(c,w*3.4,s.blur(5))+k(c,w*2,s.blur(2))+k(c,w)+k(mix(c,'#ffffff',.72),w*.45) if s.night else k(mix(c,'#ffffff',.62),w)

# ---------------------------------------------------------------- ten newer ways, after photos of 2021 to 2025. Every one carries its joke in the name and in the small line
STRONG = ('#0f5257','#23395d','#c8452e','#2f5d3a','#e0a526','#7a2f4f','#d9693a','#1d1f22')
def strong(s): return random.Random(f'{s.seed}c').choice(STRONG)          # one colour for a shop, on every face
def ink(bg): return '#fff8ea' if lum(bg) < .55 else '#1d1f22'
def slim(s):
    """One strong flat colour, wide letters with a line inside, a tiny line below: a bistro in Pound Lane, 2021."""
    bg = strong(s); c = ink(bg); t, l = s.t['en'], s.t['line']; o = R(0,0,s.w,s.h,bg)
    if long(s): return o+broad(s, c, 'inline', 'hei', on=bg)
    m = s.h*.62; W = s.w-m-34; a = fit_en(t, W, s.h*.50, 'inline', 2); n = wide_en(t, a, 'inline', 2); x = (s.w-n-m-8)/2
    z = f"{s.t['zh']}　{l}"; b = fit_zh(z, s.w*.8, s.h*.17, .16); return o+icon(s, s.t['icon'], x+m/2, s.h*.42, m)+s.up(lambda c: en(t, x+m+8, s.h*.40, a, c, 'inline', sp=2, a='start'), c)+s.up(lambda c: zh(z, s.w/2, s.h*.84, b, c, 'hei', gap=.16), c, LOW)
def halo(s):
    """Round pale letters with light behind them, set to one side: a café on Shelley Street, 2025."""
    bg = random.Random(f'{s.seed}c').choice(('#22304a','#2b2f33','#3a2a3a','#203a36')); c = '#f7e3bd'; o = R(0,0,s.w,s.h,mix(bg,'#000000',.5) if s.night else bg); t, z, l = s.t['en'], s.t['zh'], s.t['line']; m = s.h*.5; o += icon(s, s.t['icon'], 14+m/2, s.h*.38, m)
    if long(s): return R(0,0,s.w,s.h,mix(bg,'#000000',.5) if s.night else bg)+broad(s, c, 'round', 'round', 'halo')
    if s.w < 300:
        o = R(0,0,s.w,s.h,mix(bg,'#000000',.5) if s.night else bg); m = s.h*.44; a = fit_zh(z, s.w-m-34, s.h*.40, .08); x0 = (s.w-m-10-wide_zh(z,a,.08))/2; b = fit_en(t, s.w*.86, s.h*.23, 'round', 1); q = fit_zh(l, s.w*.8, s.h*.15, .08)
        return o+icon(s, s.t['icon'], x0+m/2, s.h*.29, m)+s.halo(lambda c: zh(z, x0+m+10+wide_zh(z,a,.08)/2, s.h*.29, a, c, 'round')+en(t, s.w/2, s.h*.65, b, c, 'round', sp=1)+zh(l, s.w/2, s.h*.87, q, c, 'round'), c)
    a = fit_en(t, s.w-m-46, s.h*.40, 'round', 2); o += s.halo(lambda c: en(t, s.w-16, s.h*.38, a, c, 'round', sp=2, a='end'), c); q = f'{z}　{l}'; b = fit_zh(q, s.w-32, s.h*.19, .1); return o+s.halo(lambda c: zh(q, s.w-16-wide_zh(q,b,.1)/2, s.h*.80, b, c, 'round', gap=.1), c)
def script(s):
    """A big red signature on black, three small words under it: a pizza shop on Hollywood Road, 2024."""
    bg = '#191617'; c = random.Random(f'{s.seed}c').choice(('#ff4a3d','#ffb02e','#ff7a59')); o = R(0,0,s.w,s.h,bg); t = cap(s.t['en'])
    if long(s): return o+broad(s, c, 'script', 'xing', 'lit', size=.66, c2='#fff4e4', pic=False, text=t)
    a = fit_en(t, s.w*.86, s.h*.58, 'script'); l = f"{s.t['zh']}　|　{s.t['line'].replace(' ','　')}"; b = fit_zh(l, s.w*.86, s.h*.15, .06)
    return o+s.lit(lambda c: f'<g transform="rotate(-1.5 {s.w/2:.1f} {s.h*.4:.1f})">{en(t, s.w/2, s.h*.36, a, c, "script")}</g>', c, mix(c,'#ffffff',.35))+s.lit(lambda c: zh(l, s.w/2, s.h*.875, b, c, 'hei', gap=.06), '#fff4e4', d=2)
def hand(s):
    """White hand-cut letters on small dark tiles: a café on Possession Street, 2024."""
    bg = random.Random(f'{s.seed}c').choice(('#1c2226','#20352f','#2c2030')); o = R(0,0,s.w,s.h,bg)+tiles(s, mix(bg,'#ffffff',.10)); c = '#fffaf0'; t, z = s.t['en'], s.t['zh']; turn = lambda i: ((i*37) % 9-4)*1.1
    if long(s): return o+broad(s, c, 'hand', 'wawa', lead='zh', size=.52, c2='#ffd45e', pic=False)
    if s.w < 300:            # a narrow board: one line under the other
        a = fit_zh(z, s.w*.86, s.h*.44, .06); n = fit_en(t, s.w*.88, s.h*.24, 'hand'); b = fit_zh(s.t['line'], s.w*.8, s.h*.15, .06); x0 = s.w/2-wide_zh(z, a, .06)/2; f = lambda c: ''.join(f'<g transform="rotate({turn(i+1):.1f} {x0+a*(1.06*i+.53):.1f} {s.h*.28:.1f})">{zh(ch, x0+a*(1.06*i+.53), s.h*.28, a, c, "wawa")}</g>' for i, ch in enumerate(z))
        return o+s.up(f, c)+s.up(lambda c: en(t, s.w/2, s.h*.64, n, c, 'hand'), c)+s.up(lambda c: zh(s.t['line'], s.w/2, s.h*.87, b, c, 'wawa', gap=.06), '#ffd45e', LOW)
    a = fit_zh(z, s.w*.44, s.h*.56, .06); w = wide_zh(z, a, .06); n = fit_en(t, s.w*.42, s.h*.36, 'hand'); f = lambda c: ''.join(f'<g transform="rotate({turn(i+1):.1f} {x:.1f} {s.h*.5:.1f})">{zh(ch, x, s.h*.5, a, c, "wawa")}</g>' for i, ch in enumerate(z) for x in (s.w*.05+a*(1.06*i+.53),))
    r = (s.w*.05+w+s.w*.97)/2; k = s.w*.92-w; n = fit_en(t, k*.94, s.h*.36, 'hand'); b = fit_zh(s.t['line'], k*.8, s.h*.18, .06); return o+s.up(f, c)+s.up(lambda c: en(t, r, s.h*.38, n, c, 'hand'), c)+s.up(lambda c: zh(s.t['line'], r, s.h*.74, b, c, 'wawa', gap=.06), '#ffd45e', LOW)
def tiles(s, c): return s.lines([x for x in np.arange(7.5, s.w, 7.5)], [y for y in np.arange(s.h/5, s.h-1, s.h/5)], c, .7)
def sun(s):
    """A half sun behind strong serif letters on white: a café on Shelley Street, 2025."""
    sunny = random.Random(f'{s.seed}c').choice(('#f2c14e','#f08a5d','#8fc1b5','#e58fa3')); o = R(0,0,s.w,s.h,'#f8f5ee'); r = s.h*.66; o += s.up(lambda c: f'<path d="M{s.w/2-r:.1f} {s.h*.78:.1f} A{r:.1f} {r:.1f} 0 0 1 {s.w/2+r:.1f} {s.h*.78:.1f}Z" fill="{c}"/>', sunny, LOW); c = '#1d1b1a'
    if long(s): return o+broad(s, c, 'didot', 'song', pic=False)
    t, z = s.t['en'], f"{s.t['zh']}　{s.t['line']}"; a = fit_en(t, s.w*.90, s.h*.46, 'didot', 1); b = fit_zh(z, s.w*.8, s.h*.16, .12); return o+s.up(lambda c: en(t, s.w/2, s.h*.52, a, c, 'didot', sp=1), c)+s.up(lambda c: zh(z, s.w/2, s.h*.885, b, c, 'song', gap=.12), c, LOW)
def line(s):
    """A pink tube drawing beside plain white letters: a bakery on Ning Po Street, 2024."""
    c = random.Random(f'{s.seed}c').choice(('#ff4fa0','#5ad1ff','#ffd23e','#6dff9e')); bg = '#3a3d42'; o = R(0,0,s.w,s.h,mix(bg,'#000000',.55) if s.night else bg); m = s.h*.80; z, t, l = s.t['zh'], s.t['en'], s.t['line']; W = s.w-m-44; a = fit_zh(z, W, s.h*.46, .1); q = fit_en(t, W, s.h*.17, 'round', 1); b = fit_zh(l, W, s.h*.15, .06); w = '#ffffff'
    if long(s): return o+broad(s, w, 'round', 'hei', 'lit', 'zh', c2=mix(c,'#ffffff',.4), pic=lambda x, y, k: line_icon(s, x, s.h*.45, s.h*.74, c))
    x0 = (s.w-m-18-max(wide_zh(z,a,.1), wide_en(t,q,'round',1), wide_zh(l,b,.06)))/2; x = x0+m+18; o += line_icon(s, x0+m/2, s.h*.5, m, c)
    return o+s.lit(lambda c: zh(z, x+wide_zh(z,a,.1)/2, s.h*.32, a, c, 'hei', gap=.1), w, d=4)+s.lit(lambda c: en(t, x, s.h*.67, q, c, 'round', sp=1, a='start'), w, d=2)+s.lit(lambda c: zh(l, x+wide_zh(l,b,.06)/2, s.h*.87, b, c, 'hei', gap=.06), mix(c,'#ffffff',.4), d=2)
def line_icon(s, x, y, size, c):
    k = lambda col, w, e='': f'<g transform="translate({x:.1f} {y:.1f}) scale({size/100:.3f})" fill="none" stroke="{col}" stroke-width="{w*100/size:.1f}" stroke-linejoin="round" {e}>'+''.join(f'<path d="{d}"/>' for d, _ in ICON[s.t['icon']])+'</g>'; s.glow = True; s.hi.append(k(UP, 2.4)); return k(c,8,s.blur(5))+k(c,2.6)+k(mix(c,'#ffffff',.7),1.1) if s.night else k(mix(c,'#ffffff',.25),2.4)
def cluster(s):
    """Several small light boxes in different shapes and colours instead of one board: a Taiwanese noodle shop on North Street, 2023."""
    o = R(0,0,s.w,s.h,'#3a3d40' if not s.night else '#1d1f21'); s.glow = True; z, t, l = s.t['zh'], s.t['en'], s.t['line']; P = random.Random(f'{s.seed}c').choice((('#fffaf0','#d8302a','#f2c84b','#1f7f58','#ffffff'),('#fff3c4','#23395d','#ff7a59','#fffaf0','#23395d'),('#e94b3c','#ffffff','#2466ad','#ffffff','#ffd84d'))); narrow = s.w < 260
    if s.w > 8.5*s.h:
        e = s.h*1.25; w = (s.w-2*e-40)*.52; x2 = e+16+w+8; W = s.w-x2-e-16; f = lambda x, y, w, h, r: (lambda c: f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{c}"/>'); p, q = SELLS[s.k]
        for g, c in ((f(8,7,e,s.h-14,s.h*.2),P[2]),(f(e+16,7,w,s.h-14,10),P[0]),(f(x2,7,W,s.h*.40,s.h*.2),P[2]),(f(x2,s.h*.56,W,s.h*.35,4),P[3]),(f(s.w-e-8,7,e,s.h-14,4),P[3])): o += (f'<g {s.blur(7)} opacity=".6">{g(c)}</g>' if s.night else '')+s.up(g, c)
        c3 = P[4] if lum(P[3]) < .6 else '#23395d'; a = s.h*.58; m = s.h*.6; gap = max(.04, min(.7, ((w*.80-m)/a-len(z))/len(z))); n = wide_zh(z, a, gap); X = e+16+(w-n-m)/2; sp = max(0, min(s.h*.12, (W*.62-wide_en(t, s.h*.24, 'round'))/len(t))); q_ = fit_en(t, W*.86, s.h*.24, 'round', sp); b = fit_zh(l, W*.8, s.h*.22, .3)
        return o+icon(s, s.t['icon'], X+m*.4, s.h*.5, s.h*.5, on=P[0])+zh(z, X+m+n/2, s.h*.5, a, P[1], 'round', gap=gap)+en(t, x2+W/2, 7+s.h*.20, q_, ink(P[2]), 'round', sp=sp)+zh(l, x2+W/2, s.h*.735, b, c3, 'hei', gap=.3)+two(p, 8+e/2, s.h, s.h*.26, ink(P[2]))+two(q, s.w-e/2-8, s.h, s.h*.26, c3)
    w = s.w*(.60 if narrow else .46); x2 = w+16; W = s.w-x2-8; f = lambda x, y, w, h, r: (lambda c: f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{c}"/>'); B = [(f(8,7,w,s.h-14,10),P[0]),(f(x2,7,W,s.h*.40,s.h*.2),P[2]),(f(x2+(0 if narrow else 6),s.h*.56,W-(0 if narrow else 14),s.h*.35,4),P[3])]
    for g, c in B: o += (f'<g {s.blur(7)} opacity=".6">{g(c)}</g>' if s.night else '')+s.up(g, c)
    a = fit_zh(z, w-(12 if narrow else s.h*.55), s.h*.58, .02); X = 8+(6 if narrow else s.h*.52); o += '' if narrow else icon(s, s.t['icon'], 8+s.h*.30, s.h*.5, s.h*.48, on=P[0]); half = [(ch, X+a*(1.02*i+.5), s.h*(.46 if i % 2 else .54), a*(1.0 if i % 2 else .9)) for i, ch in enumerate(z)]; cz = P[1]; o += ''.join(zh(ch, x, y, q, cz, 'round') for ch, x, y, q in half)
    q = fit_en(t, W*.86, s.h*.24, 'round'); o += en(t, x2+W/2, 7+s.h*.20, q, ink(P[2]), 'round'); b = fit_zh(l, W*.80, s.h*.22, .04); return o+zh(l, x2+W/2-(0 if narrow else 1), s.h*.735, b, P[4] if lum(P[3]) < .6 else '#23395d', 'hei', gap=.04)
def slab(s):
    """One huge word over the whole height, on black: a barbecue shop on Third Street, 2024."""
    bg = random.Random(f'{s.seed}c').choice(('#17181a','#f2c22e','#e8e4da','#d8302a')); c = ink(bg) if bg != '#17181a' else '#f0c76a'; o = R(0,0,s.w,s.h,bg); z, t, l = s.t['zh'], s.t['en'], s.t['line']
    if long(s): return o+broad(s, c, 'slab', 'hei', lead='zh', size=.62, on=bg)
    if s.w < 260: a = fit_zh(z, s.w*.92, s.h*.50, 0); n = fit_en(t, s.w*.88, s.h*.22, 'slab'); b = fit_zh(l, s.w*.8, s.h*.15, .04); return o+s.up(lambda c: zh(z, s.w/2, s.h*.30, a, c, 'hei', gap=0)+en(t, s.w/2, s.h*.67, n, c, 'slab'), c)+s.up(lambda c: zh(l, s.w/2, s.h*.88, b, c, 'hei', gap=.04), c, LOW)
    a = fit_zh(z, s.w*.60, s.h*.92, 0); w = wide_zh(z, a, 0); W = s.w-w-34; m = min(s.h*.44, W*.5); x = w+22+W/2
    n = fit_en(t, W, s.h*.24, 'slab'); b = fit_zh(l, W, s.h*.17, .04); return o+s.up(lambda c: zh(z, 12+w/2, s.h*.49, a, c, 'hei', gap=0), c)+icon(s, s.t['icon'], x, s.h*.27, m, on=bg)+s.up(lambda c: en(t, x, s.h*.63, n, c, 'slab'), c)+s.up(lambda c: zh(l, x, s.h*.86, b, c, 'hei', gap=.04), c, LOW)
def typed(s):
    """Glowing orange characters with small typewriter letters under each: a restaurant on Elgin Street, 2024."""
    c = random.Random(f'{s.seed}c').choice(('#ff9a3d','#ff6b5a','#ffd86b')); o = R(0,0,s.w,s.h,'#2a1c18' if not s.night else '#160e0c')+s.lines(ys=[s.h*i/4 for i in (1,2,3)], c='#1f1411'); z, t = s.t['zh'], s.t['en']; n = len(z); W = min(s.w*.80, n*s.h*(1.35 if long(s) else .95))
    if long(s) and W < s.w*.45: return o+broad(s, c, 'type', 'round', 'lit', 'zh', c2='#fff4e4', pic=False, text=t.lower())
    a = fit_zh(z, W, s.h*.52, .15); st = W/n; x0 = s.w/2-W/2
    o += s.lit(lambda c: ''.join(zh(ch, x0+st*(i+.5), s.h*.33, a, c, 'round') for i, ch in enumerate(z)), c, mix(c,'#ffffff',.45)); q = fit_en(t.lower(), s.w*.9, s.h*.17, 'type', 2); o += s.lit(lambda c: en(t.lower(), s.w/2, s.h*.72, q, c, 'type', sp=2), '#fff4e4', d=2)
    b = fit_zh(s.t['line'], s.w*.7, s.h*.12, .1); return o+s.lit(lambda c: zh(s.t['line'], s.w/2, s.h*.92, b, c, 'hei', gap=.1), c, d=2)
def chart(s):
    """An eye chart: the lines get smaller and smaller. Our own idea, for the optician only."""
    o = R(0,0,s.w,s.h,'#fbfbf7'); c = '#1d1f22'
    if long(s): return o+broad(s, c, 'block', 'hei', lead='zh', size=.46, c2='#c5281f')
    z, t, l = s.t['zh'], s.t['en'], s.t['line']; a = fit_zh(z, s.w*.55, s.h*.46, .3); q = fit_en(t, s.w*.6, s.h*.20, 'block', 8); b = fit_zh(l, s.w*.5, s.h*.11, .4); f = lambda c: zh(z, s.w/2, s.h*.27, a, c, 'hei', gap=.3)+en(t, s.w/2, s.h*.64, q, c, 'block', sp=8)
    return o+s.up(f, c)+s.up(lambda c: zh(l, s.w/2, s.h*.85, b, c, 'hei', gap=.4)+R(s.w*.12,s.h*.77,s.w*.76,1.6,c), '#c5281f', LOW)+icon(s, 'specs', s.w*.10, s.h*.27, s.h*.42)
def sign(s):
    """Loose white handwriting on one bright colour, with a drawing in it: a pet shop on Wellington Street, 2024."""
    bg = random.Random(f'{s.seed}c').choice(('#ee7b30','#e8a21c','#2f9c8f','#d94f70','#3f7fc4')); c = '#ffffff'; t = s.t['en'].lower(); o = R(0,0,s.w,s.h,bg); z = f"{s.t['zh']}　{s.t['line']}"; m = s.h*.60
    if long(s): return o+broad(s, c, 'thin', 'pen', size=.46, text=t)
    W = s.w-m-30; a = fit_en(t, W, s.h*.62, 'thin'); n = wide_en(t, a, 'thin'); x = (s.w-n-m-8)/2; b = fit_zh(z, s.w*.8, s.h*.17, .1)
    return o+icon(s, s.t['icon'], x+m/2, s.h*.38, m)+s.up(lambda c: en(t, x+m+8, s.h*.38, a, c, 'thin', a='start')+f'<path d="M{x+m+8:.1f} {s.h*.66:.1f} q{n*.5:.1f} {-s.h*.05:.1f} {n:.1f} {-s.h*.01:.1f}" fill="none" stroke="{c}" stroke-width="1.6"/>', c)+s.up(lambda c: zh(z, s.w/2, s.h*.85, b, c, 'hei', gap=.1), c, LOW)
def metal(s):
    """Cut metal letters straight on a pale wall, with a spotlight: a wine bar on Lok Ku Road, 2024."""
    bg = random.Random(f'{s.seed}c').choice(('#d9d6cf','#cfd3d2','#e2dccf')); c = '#2f3336'; t, z, l = s.t['en'], s.t['zh'], s.t['line']; o = R(0,0,s.w,s.h,bg)
    if long(s): return o+broad(s, c, 'wide', 'song', c2='#8a3b2a', pic=False)
    a = fit_en(t, s.w*.90, s.h*.42, 'wide', 2); b = fit_zh(z, s.w*.40, s.h*.24, .16); q = fit_zh(l, s.w*.42, s.h*.15, .08); wz, wl = wide_zh(z,b,.16), wide_zh(l,q,.08); g = s.h*.18; x = (s.w-wz-wl-g)/2
    return o+s.up(lambda c: en(t, s.w/2, s.h*.36, a, c, 'wide', sp=2)+zh(z, x+wz/2, s.h*.76, b, c, 'song', gap=.16), c)+s.up(lambda c: zh(l, x+wz+g+wl/2, s.h*.78, q, c, 'hei', gap=.08), '#8a3b2a', LOW)
def timber(s):
    """Thick mint letters on a brown timber front with mouldings: a shop on Shelley Street, 2025."""
    bg, c = random.Random(f'{s.seed}c').choice((('#5a4030','#a8e6c9'),('#4a372b','#ffd9a0'),('#6a4a34','#f7f1e2'),('#3f3a30','#f2a65a'))); t, z, l = s.t['en'], s.t['zh'], s.t['line']; o = R(0,0,s.w,s.h,bg)+s.up(lambda c: R(0,0,s.w,6,c)+R(0,s.h-13,s.w,5,c)+R(0,s.h-6,s.w,6,c), mix(bg,'#ffffff',.12), LOW)
    if long(s): return o+broad(s, c, 'cond', 'round', lead='zh', c2=mix(c,bg,.25), pic=False)
    if s.w > 260: a = fit_zh(z, s.w*.40, s.h*.50, .08); w = wide_zh(z,a,.08); k = s.w-w-44; x = 16+w+12+k/2; n = fit_en(t, k, s.h*.32, 'cond', 2); q = fit_zh(l, k*.9, s.h*.17, .06); return o+s.up(lambda c: zh(z, 16+w/2, s.h*.45, a, c, 'round')+en(t, x, s.h*.35, n, c, 'cond', sp=2), c)+s.up(lambda c: zh(l, x, s.h*.67, q, c, 'hei', gap=.06), mix(c,bg,.25), LOW)
    a = fit_zh(z, s.w*.86, s.h*.38, .08); n = fit_en(t, s.w*.86, s.h*.22, 'cond', 1); q = fit_zh(l, s.w*.8, s.h*.14, .06); return o+s.up(lambda c: zh(z, s.w/2, s.h*.29, a, c, 'round')+en(t, s.w/2, s.h*.58, n, c, 'cond', sp=1), c)+s.up(lambda c: zh(l, s.w/2, s.h*.77, q, c, 'hei', gap=.06), mix(c,bg,.25), LOW)
CLASSIC = dict(lightbox=lightbox, raised=raised, gold=gold, printed=printed, box=box, neon=neon, pub=pub); MODERN = dict(slim=slim, halo=halo, script=script, hand=hand, sun=sun, line=line, cluster=cluster, slab=slab, typed=typed, chart=chart, sign=sign, metal=metal, timber=timber); MAKE = CLASSIC | MODERN
# how each way takes the light: how bright its own light is at night, the lamps that shine on it, and how much its letters are of metal
LOOK = {'lightbox':(.95,0,0),'raised':(0,1,0),'gold':(0,1,1),'printed':(.85,0,0),'box':(1.2,0,0),'neon':(1.5,0,0),'pub':(0,1,1),'slim':(0,1,0),'halo':(1.5,0,0),'script':(1.2,0,0),'hand':(0,1,0),'sun':(0,1,0),'line':(1.35,0,0),'cluster':(1.05,0,0),'slab':(0,1,0),'typed':(1.25,0,0),'chart':(.95,0,0),'sign':(0,1,0),'metal':(0,1,1),'timber':(0,1,0)}

# ---------------------------------------------------------------- the faces that carry no title
def quiet(s, way, what):
    """A side of the band without the title. what: 'en' the name in English, for the other street; 'sells' what is sold; None nothing."""
    p = Sign(s.w/100, s.h/100, s.t, s.seed, s.night); base = MAKE[way](p).split('fill="')[1].split('"')[0]; day = MAKE[way](Sign(s.w/100, s.h/100, s.t, s.seed)).split('fill="')[1].split('"')[0]; o = R(0,0,s.w,s.h,base); long = s.w > 100 and s.h > 50; s.glow = p.glow
    c = {'gold':'#e5bb55','pub':'#f0cd72','halo':'#f7e3bd','typed':'#ff9a3d','metal':'#2f3336','slab':'#f0c76a' if day == '#17181a' else ink(day)}.get(way) or (s.fg if way in CLASSIC and abs(lum(s.fg)-lum(day)) > .3 else ink(day)); f = {'gold':'serif','pub':'serif','halo':'round','sun':'didot','slim':'inline','hand':'hand','slab':'slab','typed':'type','script':'cond','line':'round','cluster':'round','sign':'thin','metal':'wide','timber':'cond'}.get(way,'block')
    if way == 'hand': o += tiles(s, mix(day,'#ffffff',.10))
    if way in ('gold','typed'): o += s.lines(ys=[s.h*i/5 for i in range(1,5)], c=mix(base,'#000000',.35))
    put = lambda g, how=UP: (s.halo if way == 'halo' else s.lit)(g, c) if s.glow else s.up(g, c, how); E = (s.t['en'].lower() if way == 'sign' else s.t['en']) if 'line' in s.t else s.words()[2]; T_ = '' if 'line' in s.t else s.words()[3]
    if what == 'en':
        a = fit_en(E, s.w*.86, s.h*(.42 if not T_ else .36), f, 2); o += put(lambda c: en(E, s.w/2, s.h*(.40 if T_ else .42), a, c, f, sp=2)); l = s.t.get('line'); b = fit_en(T_, s.w*.72, s.h*.17, f, 2) if T_ else fit_zh(s.t['zh'], s.w*.5, s.h*.22, .2); o += put(lambda c: en(T_, s.w/2, s.h*.74, b, c, f, sp=2) if T_ else zh(s.t['zh'], s.w/2, s.h*.78, b, c, 'hei', gap=.2), LOW)
    elif what == 'sells':
        l = (lambda p, q: '　'.join((*p,*q)) if s.w > 260 else ''.join(p) if s.w > 150 else p[0])(*SELLS[s.k])
        if way == 'pub' or way in MODERN and s.k in SELLS_EN and s.w > 240: l = SELLS_EN.get(s.k, s.words()[3]); a = fit_en(l, s.w*.84, s.h*.26, f, 2); o += put(lambda c: en(l, s.w/2, s.h*.5, a, c, f, sp=2))
        else: a = fit_zh(l, s.w*.84, s.h*.40, .06); o += put(lambda c: zh(l, s.w/2, s.h*.5, a, c, 'wawa' if way == 'hand' else 'hei' if way not in ('raised','gold') else 'kai', gap=.06))
    if long and way == 'neon': o += tube(s, lambda _: f'<rect x="6" y="6" width="{s.w-12:.1f}" height="{s.h-12:.1f}" rx="7"/>', random.Random(s.seed).choice((('#ff3b30','#39ff88'),('#ff4fa0','#5ad1ff'),('#ffb02e','#ff3b30'),('#39e6c8','#ff4fa0')))[1], 2.4)
    if long and way in ('pub','gold'): o += s.frame(c, 12 if way == 'pub' else 4, 1.5)
    if long and way in ('raised','lightbox'): o += s.frame(mix(day,'#ffffff',.5) if way == 'raised' else '#8d9196', 1, 2.5)
    return o
def svg(s, body): return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s.w:.1f} {s.h:.1f}" preserveAspectRatio="none" width="2048" height="384"><defs>{"".join(s.defs.values())}</defs>{body}</svg>'
def face(shop, way, w, h, what, seed, name):
    """The pictures of one face: by day, by night if it shines, and the relief."""
    o = []
    for night in (False, True):
        s = Sign(w, h, shop, seed, night); body = MAKE[way](s) if what == 'title' else quiet(s, way, what)
        if not night: o += [(name+'_day', svg(s, body)), (name+'_relief', svg(s, R(0,0,s.w,s.h,'#000000')+''.join(s.hi)))]
        elif s.glow: o.append((name+'_night', svg(s, body)))
    return o, s.glow
def bump(name, w, h):
    """Turns the drawing of what stands out into a normal map: letters 2.2 cm rounded, frames 1 cm, joins cut in. Red and green are the slope, blue is where the letters are."""
    im = np.asarray(Image.open(OUT/f'{name}_relief.png').convert('RGB'), float)/255; H, W = im.shape[:2]; sy, sx = h*100/H, w*100/W
    dome = lambda m, r, top: top*np.sqrt(np.clip(1-(1-np.clip(distance_transform_edt(m, sampling=(sy,sx))/r, 0, 1))**2, 0, 1)) if m.any() else np.zeros((H,W)); up, low, cut = im[...,0] > .75, im[...,0] > .25, im[...,2] > .5
    z = dome(low, .9, .8)+dome(up, 2.6, 2.2)-dome(cut & ~low, .4, .35); z = gaussian_filter(z, (.25/sy, .25/sx)); dy, dx = np.gradient(z, sy, sx); n = np.stack((-dx, dy, np.ones_like(z)), -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray(np.uint8(np.stack((n[...,0]*.5+.5, n[...,1]*.5+.5, gaussian_filter(low.astype(float), .7)), -1)*255+.5)).save(OUT/f'{name}_bump.png', compress_level=1); (OUT/f'{name}_relief.png').unlink()

# ---------------------------------------------------------------- where they go
def apart(a, b):
    """Metres between the boards of two shops that face the same way; far if they do not."""
    E = lambda t: [(end(s['board'], u), s['normal']) for s in t['sections'] if 'board' in s for u in (0, s['board']['w'])]
    return min((math.dist((p[0],p[2]), (q[0],q[2])) for p, n in E(a) for q, m in E(b) if n[0]*m[0]+n[2]*m[2] > .3), default=99)
def pick(T, block):
    """Rules 7 and 5: which shops are new and what they are called, and a way for each, so that no two neighbours are alike."""
    r = random.Random(f'{block} titles'); out, had, seen = [], [], {}; has = [i for i, t in enumerate(T) if any('board' in s for s in t['sections'])]; joke = {}
    for k in NEW:
        L = [i for i in has if T[i]['design'] == k]; r.shuffle(L); n = min(len(JOKES[k]), math.floor(len(L)*NEW[k]+.5)); old = {i: q for i in L if 'keep' in T[i] for q in JOKES[k] if q[0] == T[i]['keep']['joke']}
        for i, q in old.items(): joke[i] = dict(zip(('zh','en','line','icon','why'), q))      # a shop of the last build keeps its title
        L = [i for i in L if 'keep' not in T[i]]; pool_ = [q for q in JOKES[k] if q not in old.values()]; n = min(len(L), len(pool_), max(0, n-len(old)))
        for i, q in zip(sorted(L[:n]), r.sample(pool_, n)): joke[i] = dict(zip(('zh','en','line','icon','why'), q))
    for i, t in enumerate(T):
        if i not in has: out.append((None, None)); continue
        if t.get('keep', {}).get('way'): w = t['keep']['way']; seen[t['design'],w] = seen.get((t['design'],w),0)+1; seen[w] = seen.get(w,0)+1; had.append(w); out.append((w, joke.get(i))); continue
        k = NEW_WAYS[t['design']] if i in joke else WAYS[t['design']] if t['design'] in WAYS else ('gold','lightbox','box'); near = {out[j][0] for j in range(i) if out[j][0] and apart(T[j], t) < 4} | {q['keep']['way'] for q in T[i+1:] if q.get('keep') and q['keep']['way'] and any('board' in s for s in q['sections']) and apart(q, t) < 4}; free = [w for w in k if w not in near and w not in had[-2:]] or [w for w in k if w not in near]; assert free, (i+1, t['design'], near)
        w = min(free, key=lambda w: (seen.get((t['design'],w),0), seen.get(w,0)*.5+k.index(w)*.8+r.random())); seen[t['design'],w] = seen.get((t['design'],w),0)+1; seen[w] = seen.get(w,0)+1; had.append(w); out.append((w, joke.get(i)))
    return out
def end(b, u): return [b['corner'][k]+b['right'][k]*u for k in range(3)]
def dress(T, block):
    """The titles of a block for tools/city/constructor/shops.py. T: the shops of stores.plan(); every board is one long face over the openings of a shop. Writes the title into each shop; returns drawings and reliefs."""
    picks, jobs, bumps = pick(T, block), [], []; N = names()
    for i, (t, (way, joke)) in enumerate(zip(T, picks)):
        n = N[f"{t['design']}_{t['version']}"]; t.update({k: n[k] for k in ('zh','en','bg','fg')}); F = []
        if not way: continue
        t.update({k: v for k, v in (joke or {}).items() if k != 'icon'}); look = LOOK[way]; t['title'] = dict(way=way, new=bool(joke), glow=look[0], lamp=look[1], metal=look[2]); m = next(s for s in t['sections'] if s['name'] == 'name')
        for s in t['sections']:
            for b in s.pop('faces', ()):
                if b not in F: F.append(b)
        here = max((b for b in F if m['place'] in b['over'] and abs(C.turn(m, b)) < 6), key=lambda b: b['w'], default=F[0]); t['title']['faces'] = F
        for k, b in enumerate(F):
            b['what'] = None if b['w'] < .8 else 'title' if b is here else 'en' if abs(C.turn(here, b)) >= 6 else 'sells'; b['pic'] = f'stores/{block}_{i}_b{k}'
            J, b['night'] = face(t | (joke or {}), way, b['w'], b['h'], b['what'], t['seed'], b['pic']); jobs += J; bumps.append((b['pic'], b['w'], b['h']))
        seen = []
        for s in t['sections']:
            if 'awning' in s and s['awning'] not in seen:
                a = s['awning']; seen.append(a); a['pic'] = f'stores/{block}_{i}_a{len(seen)}'; w = a['w']/a['h']*60; p, q = SELLS[t['design']]; x = '　'.join((*p,*q)) if w > 420 else '　'.join(p)
                jobs.append((a['pic']+'_day', f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} 60" preserveAspectRatio="none" width="2048" height="384">{R(0,0,w,60,t["bg"])}{zh(x,w/2,31,fit_zh(x,w*.9,34,.1),t["fg"],"hei",gap=.1)}</svg>'))
        for s in t['sections']:      # one awning over several fronts is one thing
            if 'awning' in s: s['awning'] = next(a for a in seen if a['corner'] == s['awning']['corner'])
    return jobs, bumps
def sheet():
    """One example of each way."""
    N = names(); show = [('lightbox','noodle'),('raised','dried_seafood'),('gold','tea'),('printed','grocery'),('box','cafe'),('neon','restaurant'),('pub','bar'),('slim','burger',0),('halo','sushi',1),('script','italian',1),('hand','salon',0),('sun','wine',0),('line','bakery',0),('cluster','cafe',0),('slab','fashion',0),('typed','bar',0),('chart','optician',0),('sign','salon',2),('metal','bar',5),('timber','cafe',3)]; jobs, o, bumps = [], [], []
    for w, k, *j in show:
        t = dict(design=k, **{x: N[f'{k}_1'][x] for x in ('zh','en','bg','fg')}); t |= dict(zip(('zh','en','line','icon','why'), JOKES[k][j[0]])) if j else {}; f = f'stores/titles/way_{w}'; J, own = face(t, w, 4.2, .89, 'title', f'sheet {w}', f); jobs += J; bumps.append((f, 4.2, .89)); o.append(dict(way=w, design=k, new=bool(j), night=own, pic=f, w=4.2, h=.89, glow=LOOK[w][0], lamp=LOOK[w][1], metal=LOOK[w][2], **{x: t.get(x) for x in ('zh','en','line','why')}))
    return o, jobs, bumps
def pool():
    """Every joke title once, each on a board of its own, for choosing: about the shape of a normal shop front."""
    jobs, o, bumps, n, last = [], [], [], 0, None; N = names()
    for k, L in JOKES.items():
        ways = [w for w in NEW_WAYS[k] if w != 'chart']; random.Random(f'pool {k}').shuffle(ways)
        for i, q in enumerate(L):
            w = ways[i % len(ways)]; w = ways[(i+1) % len(ways)] if w == last else w; last = w; w = 'chart' if q[0] == '睇真啲' else w; n += 1; t = dict(design=k, **{x: N[f'{k}_1'][x] for x in ('bg','fg')}, **dict(zip(('zh','en','line','icon','why'), q))); f = f'stores/titles/pool_{n}'; J, own = face(t, w, 3.6, .89, 'title', f'pool {n}', f); jobs += [j for j in J if not j[0].endswith('_relief') and not j[0].endswith('_night')]; o.append(dict(way=w, design=k, pic=f, **{x: t[x] for x in ('zh','en','line','why')}))
    return o, jobs, bumps
if __name__ == '__main__':
    (OUT/'stores/titles').mkdir(parents=True, exist_ok=True)
    if '--sheet' in sys.argv: o, jobs, bumps = sheet(); (S.OUT/'titles_sheet.json').write_text(json.dumps(o, ensure_ascii=False))
    elif '--pool' in sys.argv: o, jobs, bumps = pool(); (S.OUT/'titles_pool.json').write_text(json.dumps(o, ensure_ascii=False))
    else: sys.exit(__doc__)
    draw_all(jobs, (2048,384), 10)
    with ThreadPoolExecutor(6) as p: list(p.map(lambda b: bump(*b), bumps))
    print(len(jobs), 'pictures')
