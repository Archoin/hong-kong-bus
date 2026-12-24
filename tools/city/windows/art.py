"""Drawing parts for the shop windows: simple cut-paper shapes as SVG. A window is 1000 x 560 units (4.5 x 2.52 m)."""
W, H = 1000, 560
CREAM = '#fff6e0'
INK = '#33211c'
FONT = {'hei': "'PingFang HK','Heiti TC'", 'brush': "'Kaiti TC','STKaiti'", 'wei': "'Weibei TC','Libian TC','Kaiti TC'", 'round': "'Hiragino Maru Gothic ProN','PingFang HK'", 'en': "'Arial Rounded MT Bold','Arial'"}
def C(x, y, r, f, e=''): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {e}/>'
def E(x, y, a, b, f, e=''): return f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="{f}" {e}/>'
def R(x, y, w, h, f, r=0, e=''): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" {e}/>'
def P(d, f='none', s='', w=0, e=''): return f'<path d="{d}" fill="{f}"' + (f' stroke="{s}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"' if s else '') + f' {e}/>'
def T(t, x, y, size, f=INK, font='hei', a='middle', e=''): return f'<text x="{x}" y="{y}" font-size="{size}" fill="{f}" font-family="{FONT[font]}" font-weight="800" text-anchor="{a}" {e}>{t}</text>'
def G(x, y, s=1, rot=0, *c, flip=False): return f'<g transform="translate({x} {y}) rotate({rot}) scale({-s if flip else s} {s})">' + ''.join(c) + '</g>'
def cut(*c, r=6): return f'<g filter="url(#cut{r})">' + ''.join(c) + '</g>'
def svg(body): return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="1600" height="896"><defs>' + ''.join(
    f'<filter id="cut{r}" x="-10%" y="-10%" width="120%" height="120%"><feMorphology in="SourceAlpha" operator="dilate" radius="{r}" result="d"/><feFlood flood-color="{CREAM}"/><feComposite in2="d" operator="in" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' for r in (3, 6)) + f'</defs>{body}</svg>')

def card(x, y, lines, size=26, bg='#d92b2b', fg='#fff3c9', rot=0, font='hei'):
    """A hand-written price card. Width follows the longest line."""
    n = lambda t: sum(1 if ord(c) > 255 else .58 for c in t)
    w = max(n(t) for t in lines)*size+size*.9; h = len(lines)*size*1.2+size*.5
    return G(x, y, 1, rot, R(-w/2, -h/2, w, h, bg, 5), ''.join(T(t, 0, -h/2+size*1.12+i*size*1.2, size, fg, font) for i, t in enumerate(lines)))
def bubble(x, y, lines, size=26, tail=(0, 60), think=False):
    n = lambda t: sum(1 if ord(c) > 255 else .58 for c in t)
    w = max(n(t) for t in lines)*size+size*1.5; h = len(lines)*size*1.2+size*.8; tx, ty = tail
    t = C(tx*.55, h/2+(ty-h/2)*.4, 9, '#fff')+C(tx*.85, h/2+(ty-h/2)*.85, 5, '#fff') if think else P(f'M-14 {(h/2-4)*(1 if ty > 0 else -1)} L{tx} {ty} L16 {(h/2-4)*(1 if ty > 0 else -1)}Z', '#fff')
    return G(x, y, 1, 0, t, R(-w/2, -h/2, w, h, '#fff', h*.38), ''.join(T(t, 0, -h/2+size*1.22+i*size*1.2, size, INK, 'round') for i, t in enumerate(lines)))

def eyes(x, y, gap, r, look=(0, 0), lid=0, skin='#f2c48f'):
    o = ''
    for k in (-1, 1):
        cx = x+k*gap
        if lid == 1: o += P(f'M{cx-r} {y} Q{cx} {y+r} {cx+r} {y}', 'none', INK, 5); continue
        o += C(cx, y, r, '#fff')+C(cx+look[0]*r*.4, y+look[1]*r*.4, r*.52, '#241a1a')+C(cx+look[0]*r*.4+r*.16, y+look[1]*r*.4-r*.18, r*.15, '#fff')
        if lid: o += P(f'M{cx-r-1} {y-r*(1-2*lid)} A{r+1} {r+1} 0 0 1 {cx+r+1} {y-r*(1-2*lid)}Z', skin)
    return o
def person(shirt='#fff', skin='#f2c48f', hair='#2b2324', style='short', look=(0, 0), lid=0, mouth='smile', arms=(), over='', head='', brow=0):
    """Waist-up figure, standing on y = 0, 260 tall."""
    b = ''.join(P(d, 'none', c or shirt, 30) for d, c, *_ in arms if len(_) == 0)
    b += R(-19, -170, 38, 40, skin)+P('M-74 0 L-66 -108 Q-60 -148 -22 -152 Q0 -138 22 -152 Q60 -148 66 -108 L74 0Z', shirt)+over
    b += C(-51, -207, 11, skin)+C(51, -207, 11, skin)+R(-50, -262, 100, 108, skin, 46)
    b += {'short': P('M-52 -212 Q-58 -276 0 -278 Q58 -276 52 -212 Q44 -238 22 -240 Q-12 -238 -30 -246 Q-46 -236 -52 -212Z', hair), 'bald': P('M-53 -196 Q-60 -214 -51 -232 L-44 -214Z', hair)+P('M53 -196 Q60 -214 51 -232 L44 -214Z', hair),
          'bun': P('M-54 -196 Q-62 -278 0 -280 Q62 -278 54 -196 Q46 -240 0 -244 Q-46 -240 -54 -196Z', hair)+C(0, -288, 22, hair), 'none': ''}[style]
    b += eyes(0, -212, 20, 14, look, lid, skin)+P(f'M-32 {-236+brow} L-12 {-236-brow} M12 {-236-brow} L32 {-236+brow}', 'none', hair, 5)+E(0, -193, 8, 7, '#e09a68')
    b += {'smile': P('M-18 -179 Q0 -163 18 -179', 'none', INK, 5), 'o': E(0, -174, 8, 10, '#7c2a22'), 'flat': P('M-14 -174 L14 -174', 'none', INK, 5), 'worry': P('M-18 -170 Q-9 -180 0 -172 Q9 -164 18 -174', 'none', INK, 5), 'grin': P('M-22 -181 Q0 -154 22 -181Z', '#fff', INK, 4)}[mouth]
    return b+head
def cat(c='#ef9a3d', pose='sit', look=(0, 0), stripe='#c96f1e', lid=0, belly='#fff0d6'):
    def head(x, y, s=1): return G(x, y, s, 0, P('M-46 -14 L-42 -58 L-14 -38Z', c)+P('M46 -14 L42 -58 L14 -38Z', c)+P('M-38 -28 L-36 -46 L-24 -36Z', '#f4b8a8')+P('M38 -28 L36 -46 L24 -36Z', '#f4b8a8'), E(0, 0, 50, 42, c), P('M-8 -40 L-6 -26 M0 -42 L0 -26 M8 -40 L6 -26', 'none', stripe, 5), E(0, 16, 24, 16, belly), eyes(0, -4, 21, 13, look, lid, c), P('M-5 9 L5 9 L0 15Z', '#d8605a'), P('M0 15 Q-6 24 -13 19 M0 15 Q6 24 13 19', 'none', INK, 3), P('M-30 14 L-58 8 M-30 20 L-58 24 M30 14 L58 8 M30 20 L58 24', 'none', INK, 2))
    if pose == 'sit': return P('M46 -20 Q104 -10 92 -66 Q88 -84 78 -76', 'none', c, 17)+P('M-52 0 Q-62 -112 0 -118 Q62 -112 52 0Z', c)+E(0, -36, 27, 34, belly)+E(-24, -5, 20, 9, belly)+E(24, -5, 20, 9, belly)+head(0, -142)
    if pose == 'loaf': return P('M-104 0 Q-112 -78 -40 -80 L50 -80 Q112 -78 104 0Z', c)+P('M-10 -78 L-10 -52 M16 -78 L16 -52 M42 -76 L42 -52', 'none', stripe, 7)+head(-62, -78)
    if pose == 'reach': return P('M36 -10 Q100 0 98 -70', 'none', c, 17)+P('M-42 0 Q-50 -170 0 -180 Q50 -170 42 0Z', c)+E(0, -74, 23, 56, belly)+P('M-28 -150 Q-52 -220 -36 -286 M28 -150 Q48 -210 28 -266', 'none', c, 24)+C(-36, -288, 14, belly)+C(28, -268, 14, belly)+E(-22, -5, 21, 10, belly)+E(22, -5, 21, 10, belly)+head(0, -198)
    if pose == 'head': return head(0, 0)

def jar(x, y, w=62, h=86, fill='#d8a04a', lid='#c62f2f', lumps=True):
    import random; r = random.Random(int(x*7+y*3)); o = R(x, y-h, w, h, '#dff0ea', 9)+R(x+4, y-h*.74, w-8, h*.74-4, fill, 6)
    if lumps: o += ''.join(E(x+10+r.random()*(w-20), y-10-r.random()*(h*.62), 8, 6, '#00000022' if i % 2 else '#ffffff44') for i in range(9))
    return o+R(x-2, y-h-11, w+4, 15, lid, 4)+R(x+7, y-h+8, 6, h-22, '#ffffff99', 3)
def goose(c1='#b5461d', c2='#e07a35'): return P('M0 -128 Q-15 -92 -8 -62 Q-46 -38 -44 18 Q-40 62 0 68 Q40 62 44 18 Q46 -38 8 -62 Q14 -92 8 -124Z', c1)+P('M-28 -10 Q-32 32 -8 52', 'none', c2, 12)+E(-8, -132, 14, 11, c1)+P('M-18 -134 L-42 -126 L-18 -124Z', '#e0a13a')+P('M34 0 Q58 28 36 50', 'none', c1, 15)+P('M-16 64 L-20 96 M16 64 L20 96', 'none', '#d88a3a', 8)
def hook(y0=-190, y1=-128): return P(f'M0 {y0} L0 {y1} Q14 {y1+12} 10 {y1-6}', 'none', '#8c959c', 6)
def salted_fish(l=1, c='#c9b78f'): return P('M0 -120 L0 -64', 'none', '#d22b2b', 6)+P('M-26 40 Q-36 -34 0 -66 Q36 -34 26 40 Q14 96 0 118 Q-14 96 -26 40Z', c)+P('M0 108 L-24 146 L0 136 L24 146Z', '#a89468')+P('M-12 -20 Q0 -10 12 -20 M-15 6 Q0 16 15 6 M-14 32 Q0 42 14 32 M-10 58 Q0 66 10 58', 'none', '#9c8759', 4)+P('M-32 -8 L-24 -72 L24 -72 L32 -8 L16 -16 L0 -6 L-16 -16Z', '#fffdf4')
def bun(x, y, s=1): return G(x, y, s, 0, E(0, 0, 40, 27, '#d9812b'), P('M-38 -4 Q-32 -30 0 -30 Q32 -30 38 -4 Q18 6 0 4 Q-18 6 -38 -4Z', '#f6c64b'), P('M-26 -18 L-8 2 M-8 -28 L14 2 M12 -28 L30 -6 M26 -20 L6 2 M8 -29 L-16 2 M-12 -27 L-30 -8', 'none', '#cf8f24', 3))
def tart(x, y, s=1): return G(x, y, s, 0, P('M-34 -6 L-25 20 L25 20 L34 -6Z', '#d98d38'), P('M-26 0 L-20 18 M-12 2 L-9 20 M0 2 L0 20 M12 2 L9 20 M26 0 L20 18', 'none', '#b56b22', 3), E(0, -7, 34, 12, '#eab052'), E(0, -8, 27, 9, '#ffe04d'))
def washer(x, y, w, body='#e9edf0', ins='', glow='#7fc6e8'): return R(x, y, w, w*1.04, body, 10)+R(x+8, y+8, w-16, 18, '#c3ccd2', 5)+C(x+w-22, y+17, 6, '#e24a3b')+C(x+w/2, y+w*.61, w*.35, '#9aa6ae')+C(x+w/2, y+w*.61, w*.28, glow)+G(x+w/2, y+w*.61, w/130, 0, ins)
def clock(x, y, r, h, m, face='#fffaf0', rim='#8a5327', nums=True):
    import math; o = C(x, y, r*1.14, rim)+C(x, y, r, face)
    for i in range(12):
        a = math.radians(i*30); o += P(f'M{x+math.sin(a)*r*.8:.1f} {y-math.cos(a)*r*.8:.1f} L{x+math.sin(a)*r*.92:.1f} {y-math.cos(a)*r*.92:.1f}', 'none', INK, r*(.08 if i % 3 == 0 else .035))
    for a, l, w in ((math.radians((h%12+m/60)*30), .5, .1), (math.radians(m*6), .74, .06)): o += P(f'M{x} {y} L{x+math.sin(a)*r*l:.1f} {y-math.cos(a)*r*l:.1f}', 'none', INK, r*w)
    return o+C(x, y, r*.07, '#d22b2b')
def specs(x, y, r, gap, c='#1d2a5a', w=16, lens='none'):
    return C(x-gap, y, r, lens, f'stroke="{c}" stroke-width="{w}"')+C(x+gap, y, r, lens, f'stroke="{c}" stroke-width="{w}"')+P(f'M{x-gap+r} {y-6} Q{x} {y-r*.45} {x+gap-r} {y-6}', 'none', c, w)
def shirt(c='#fff', col='#dfe6ef'): return P('M0 -84 Q14 -100 2 -106 Q-12 -106 -10 -94', 'none', '#8c959c', 5)+P('M-84 -30 L-34 -80 L34 -80 L84 -30 L60 -4 L46 -22 L46 100 L-46 100 L-46 -22 L-60 -4Z', c)+P('M-20 -80 L0 -56 L20 -80Z', col)+P('M0 -54 L0 98', 'none', col, 5)+''.join(C(0, y, 4, '#8894a2') for y in (-34, 0, 34, 68))
