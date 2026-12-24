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
def ginseng(r):
    """The root only: a knobbly neck, a ringed body and two big branches. No thin roots and no face: the owner's choice. r: a random generator."""
    c, d, hi = r.choice((('#d9b27a','#a87d47','#ecd0a0'),('#cfa468','#94693a','#e6c48e'),('#e2c08c','#b08a55','#f3dcb2'))); f = r.choice((False, True)); a, b, w = r.uniform(-9, 9), r.uniform(-9, 9), r.uniform(-3, 4); la, lb = r.uniform(-10, 14), r.uniform(-12, 10)
    o = P('M-6 -84 Q-12 -92 -5 -97 Q-13 -104 -4 -110 Q-6 -120 4 -119 Q12 -113 7 -107 Q14 -100 7 -95 Q13 -89 8 -84Z', d)
    o += P(f'M-9 -88 Q{-31-w:.0f} -82 {-30-w:.0f} -56 Q{-31-w:.0f} -34 -27 -14 Q-30 12 {-37+a*.6:.0f} 40 Q{-43+a:.0f} 62 {-44+a:.0f} {82+la:.0f} Q{-32+a:.0f} {72+la:.0f} {-22+a*.5:.0f} 46 Q-13 24 -4 14 Q8 28 {15+b*.5:.0f} 46 Q{24+b:.0f} {64+lb*.6:.0f} {38+b:.0f} {82+lb:.0f} Q{39+b:.0f} 58 {32+b*.5:.0f} 34 Q26 10 28 -14 Q{33+w:.0f} -38 {30+w:.0f} -60 Q{29+w:.0f} -82 9 -88 Q0 -92 -9 -88Z', c)
    o += P('M-20 -70 Q-24 -46 -18 -18 Q-20 4 -28 28', 'none', hi, 8)+P(' '.join(f'M{-27+i%3*3} {y} Q{-14+i%2*4} {y+5} {-4+i%2*8} {y+2}' if i % 2 else f'M{27-i%3*3} {y} Q12 {y+5} {i%3*3} {y+3}' for i, y in enumerate(range(-74, 4, 11))), 'none', d, 2.6)
    return G(0, 0, 1, 0, o, flip=f)
def rubber_duck():
    """The squawking rubber toy, hung by the neck like a goose. Body, small wings, red band and dangling feet after the yellow ones sold in Sham Shui Po; the wide flat bill makes it a duck."""
    y, d, hi, o, red = '#ffd21f', '#e0a800', '#fff0a0', '#ff8a1f', '#d8302a'
    legs = ''.join(P(f'M{k*17} 60 Q{k*22} 84 {k*17} 102', 'none', y, 19)+P(f'M{k*17} 98 L{k*33} 124 L{k*20} 119 L{k*13} 128 L{k*7} 118 L{k*4} 121Z', red) for k in (-1, 1))
    b = legs+P('M-15 -124 Q-17 -88 -19 -62 Q-48 -38 -47 14 Q-44 70 0 74 Q44 70 47 14 Q48 -38 19 -62 Q17 -88 15 -124Z', y)+P('M-32 -12 Q-37 22 -20 48', 'none', hi, 10)
    b += P('M-38 -22 Q-62 4 -48 30 Q-34 18 -30 -6Z', d)+P('M38 -22 Q62 4 48 30 Q34 18 30 -6Z', d)+''.join(P(f'M{x} {q} q5 5 10 0', 'none', d, 2.6) for x, q in ((-10,-16),(6,-4),(-16,8),(12,16),(-6,26),(8,38),(-18,40)))
    b += P('M-20 -64 Q0 -52 20 -64', 'none', red, 9)
    b += E(0, -142, 31, 29, y)+P('M-4 -168 Q-10 -182 -2 -186 M3 -169 Q6 -184 14 -183', 'none', d, 5)
    # the bill, wide open: a round dark mouth between two flat lips
    b += P('M-34 -138 Q-44 -146 -30 -149 Q0 -160 30 -149 Q44 -146 34 -138 Q32 -100 0 -97 Q-32 -100 -34 -138Z', o)+E(0, -124, 23, 19, '#5b1414')+E(0, -113, 13, 8, '#ef6a62')
    # painted, screwed-up eyes: round eyes are only for living things (owner, 25 December 2026)
    return b+''.join(P(f'M{k*20} -169 L{k*9} -162 L{k*20} -156', 'none', INK, 4) for k in (-1, 1))
def hook(y0=-190, y1=-128): return P(f'M0 {y0} L0 {y1} Q14 {y1+12} 10 {y1-6}', 'none', '#8c959c', 6)
def salted_fish(c='#b9b3a0', long=1., wide=1., split=False):
    """Hung by the tail with the head down, as on Li Sing Street: red string at the tail, gill, jaw and a dull shut eye. Hanging point at 0,-120."""
    L = lambda y: -64+(y+64)*long; W_ = lambda x: x*wide; d, hi = '#857d68', '#e4dfcc'
    o = P('M0 -120 L0 -66', 'none', '#d22b2b', 5)+P(f'M0 -58 L{W_(-25):.0f} -98 L{W_(-9):.0f} -90 L0 -101 L{W_(9):.0f} -90 L{W_(25):.0f} -98Z', '#9a927b')
    o += P(f'M{W_(20):.0f} {L(0):.0f} Q{W_(43):.0f} {L(18):.0f} {W_(27):.0f} {L(46):.0f}Z', '#9a927b')
    o += P(f'M-6 -64 Q{W_(-15):.0f} {L(-36):.0f} {W_(-25):.0f} {L(4):.0f} Q{W_(-37):.0f} {L(50):.0f} {W_(-28):.0f} {L(88):.0f} Q{W_(-20):.0f} {L(116):.0f} 0 {L(134):.0f} Q{W_(20):.0f} {L(116):.0f} {W_(28):.0f} {L(88):.0f} Q{W_(37):.0f} {L(50):.0f} {W_(25):.0f} {L(4):.0f} Q{W_(15):.0f} {L(-36):.0f} 6 -64Z', c)
    o += P(f'M{W_(-12):.0f} {L(-14):.0f} Q{W_(-26):.0f} {L(40):.0f} {W_(-19):.0f} {L(66):.0f}', 'none', hi, 7)
    if split: o += P(f'M3 {L(-30):.0f} Q{W_(17):.0f} {L(20):.0f} 4 {L(68):.0f} Q{W_(-7):.0f} {L(20):.0f} 3 {L(-30):.0f}Z', '#f0e3c2')+P(f'M4 {L(-18):.0f} L4 {L(56):.0f}', 'none', '#c9a57c', 3)
    else: o += ''.join(P(f'M{W_(x):.0f} {L(y):.0f} q6 6 12 0', 'none', d, 2.6) for x, y in ((-4,-20),(4,-2),(-8,12),(10,16),(-4,32),(12,40),(-6,52),(8,60)))
    # the head: darker than the body, a round gill cover, an open jaw and a dull flat eye. Not a cartoon eye: this fish is not alive
    hd = '#948b73'
    o += P(f'M{W_(-31):.0f} {L(64):.0f} Q0 {L(46):.0f} {W_(31):.0f} {L(64):.0f} Q{W_(31):.0f} {L(84):.0f} {W_(24):.0f} {L(102):.0f} Q{W_(17):.0f} {L(120):.0f} {W_(9):.0f} {L(138):.0f} L{W_(3):.0f} {L(122):.0f} L{W_(-7):.0f} {L(142):.0f} Q{W_(-20):.0f} {L(120):.0f} {W_(-27):.0f} {L(98):.0f} Q{W_(-32):.0f} {L(80):.0f} {W_(-31):.0f} {L(64):.0f}Z', hd)
    o += P(f'M{W_(-31):.0f} {L(64):.0f} Q0 {L(46):.0f} {W_(31):.0f} {L(64):.0f}', 'none', '#5f5844', 4.5)+P(f'M{W_(-20):.0f} {L(72):.0f} Q0 {L(60):.0f} {W_(19):.0f} {L(72):.0f}', 'none', '#b8ae93', 3.5)+P(f'M{W_(3):.0f} {L(122):.0f} Q{W_(8):.0f} {L(108):.0f} {W_(16):.0f} {L(102):.0f}', 'none', '#5f5844', 3.5)
    o += E(round(W_(-11)), round(L(97)), 8.5, 7.5, '#d9d2ba')+E(round(W_(-11)), round(L(97)), 4.5, 4, '#8b8673')
    return o
def char_siu(r, n=3):
    """Strips of roast pork on one hook: uneven, sticky red-brown, burnt at the tips. r: a random generator. Hangs from 0,-124."""
    o = ''
    for i in range(n):
        x = (i-(n-1)/2)*23; l = r.uniform(118, 168); w = r.uniform(12, 15); t = r.uniform(-4, 4); y = -96; j = [r.uniform(-3.5, 3.5) for _ in range(6)]
        o += P(f'M{x-w*.7:.0f} {y} Q{x-w-3+j[0]:.0f} {y+l*.25:.0f} {x-w+j[1]+t*.4:.0f} {y+l*.5:.0f} Q{x-w-4+j[2]+t:.0f} {y+l*.75:.0f} {x-w*.6+t:.0f} {y+l:.0f} Q{x+t:.0f} {y+l+9:.0f} {x+w*.7+t:.0f} {y+l-5:.0f} Q{x+w+4+j[3]+t:.0f} {y+l*.7:.0f} {x+w+j[4]+t*.4:.0f} {y+l*.45:.0f} Q{x+w+3+j[5]:.0f} {y+l*.2:.0f} {x+w*.7:.0f} {y}Z', ['#a5301b','#b43a20','#97291a'][i % 3])
        o += P(f'M{x-w*.6+t:.0f} {y+l:.0f} Q{x+t:.0f} {y+l+9:.0f} {x+w*.7+t:.0f} {y+l-5:.0f} Q{x+w*.5+t:.0f} {y+l-20:.0f} {x+t:.0f} {y+l-13:.0f} Q{x-w*.5+t:.0f} {y+l-22:.0f} {x-w*.6+t:.0f} {y+l:.0f}Z', '#4b150e')
        o += P(f'M{x-w*.35:.0f} {y+14} Q{x-w*.6+j[1]:.0f} {y+l*.4:.0f} {x-w*.3+t*.6:.0f} {y+l*.66:.0f}', 'none', '#e27a4c', 4.5)+P(f'M{x+w*.45:.0f} {y+l*.3:.0f} l-5 {l*.13:.0f} M{x+w*.3+t*.5:.0f} {y+l*.6:.0f} l-4 {l*.1:.0f}', 'none', '#6d1c10', 3.5)
    k = (n-1)/2*23+16; return o+P(f'M{-k} -92 L{k} -92 M0 -128 L0 -92', 'none', '#8c959c', 6)
def siu_yuk(r):
    """A slab of roast pork belly, skin side out: blistered gold skin, with the cut layers showing along the bottom."""
    o = R(-45, -96, 90, 112, '#dd9a3c', 9)+R(-45, 10, 90, 15, '#fbe6cf')+R(-45, 23, 90, 12, '#c98a66')+R(-45, 33, 90, 13, '#fbe6cf', 4)
    return o+''.join(C(round(r.uniform(-37, 37)), round(r.uniform(-88, 2)), round(r.uniform(1.8, 3.8), 1), ['#c47a24','#f2bf66','#b56a1c'][i % 3]) for i in range(46))+P('M-34 -84 L-34 0', 'none', '#f5cd85', 5)+P('M-14 -96 L-14 -112 M14 -96 L14 -112 M-14 -112 L14 -112 M0 -128 L0 -112', 'none', '#8c959c', 5)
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

FISH = {'spotted grouper':('#cfc8b8','#5a4a42'),'banded grouper':('#d9c79a','#3a3230'),'red grouper':('#d8573f','#8a2418'),'pomfret':('#c3ced6','#8b9aa6')}
def grouper(kind, r):
    """A live fish in a restaurant tank, facing left. Groupers after photos from Des Voeux Road West: big jaw, round tail, spots or dark bands."""
    c, d = FISH[kind]
    if kind == 'pomfret': return P('M60 0 L112 -52 L100 0 L112 52Z', d)+P('M-84 4 Q-40 -62 24 -58 L46 -84 L54 -40 Q76 -18 74 0 Q76 18 54 40 L46 84 L24 58 Q-40 62 -84 4Z', c)+P('M-34 -30 Q-22 0 -34 32', 'none', d, 4)+eyes(-52, -8, 0, 11, (-.6, 0))+P('M-82 8 L-70 12', 'none', INK, 4)
    marks = ''.join(E(r.randint(-60, 88), r.randint(-44, 40), r.choice((4,5,6)), r.choice((4,5)), d) for _ in range(46)) if kind != 'banded grouper' else ''.join(P(f'M{x} -60 Q{x+20} -10 {x+r.randint(-8,14)} 56 L{x+28} 50 Q{x+44} 0 {x+26} -56Z', d) for x in (-42, 14, 66))+''.join(E(r.randint(-60, 88), r.randint(-40, 36), 5, 4, '#f2e6c4') for _ in range(20))
    shape = 'M-118 16 Q-112 -6 -84 -26 Q-46 -58 10 -58 Q66 -56 100 -20 L116 -20 L116 22 L100 22 Q60 54 0 54 Q-56 52 -92 40 Q-112 34 -118 16Z'; n = f'f{r.randrange(10**6)}'
    o = P('M112 -26 Q156 -44 160 0 Q156 46 112 28Z', d)+P('M-34 -52 L-22 -80 L-8 -60 L6 -86 L18 -62 L32 -84 L42 -58 L58 -76 L64 -52 L88 -58 L84 -24Z', d)+P('M20 50 Q40 84 64 74 L56 42Z', d)
    o += P(shape, c)+f'<clipPath id="{n}"><path d="{shape}"/></clipPath><g clip-path="url(#{n})">{marks}{P("M-120 44 Q-20 66 100 30 L100 70 L-120 70Z", "#ffffff55")}</g>'
    return o+P('M-28 6 Q14 4 12 34 Q-14 40 -28 22Z', d)+P('M-40 -34 Q-24 2 -42 40', 'none', d, 5)+P('M-117 20 Q-96 24 -84 16', 'none', '#4a2a24', 6)+eyes(-74, -16, 0, 15, (-.7, .1))
def king_crab(r):
    """Red king crab, brown and spiny, as in the tanks on Des Voeux Road West. Alive, so it has eyes."""
    c, d, hi = '#a5685a', '#7a4238', '#d9b09a'; o = ''
    for k in (-1, 1):
        for i, (x, y, x2, y2) in enumerate(((66,-52,150,-10),(70,-34,128,22),(58,-20,96,30))):
            j = r.randint(-8, 8); o += P(f'M{k*30} -36 L{k*x} {y-26+j} L{k*x2} {y2}', 'none', d, 19)+P(f'M{k*30} -36 L{k*x} {y-26+j} L{k*x2} {y2}', 'none', c, 12)+C(k*x, y-26+j, 6, hi)+P(f'M{k*(x+x2)//2} {(y-26+j+y2)//2-8} l{k*7} -9', 'none', hi, 4)
        o += P(f'M{k*30} -26 L{k*52} 8 L{k*26} 26', 'none', d, 19)+P(f'M{k*30} -26 L{k*52} 8 L{k*26} 26', 'none', c, 12)+P(f'M{k*30} 14 L{k*8} 22 L{k*26} 38Z', hi)
    o += P('M-64 -40 Q-60 -92 0 -94 Q60 -92 64 -40 Q40 -6 0 -4 Q-40 -6 -64 -40Z', d)+P('M-56 -44 Q-52 -84 0 -86 Q52 -84 56 -44 Q34 -16 0 -14 Q-34 -16 -56 -44Z', c)
    return o+''.join(P(f'M{x} {y} l-5 8 l10 0Z', hi) for x, y in ((-36,-58),(-16,-76),(8,-78),(30,-66),(-44,-42),(42,-44),(-6,-56),(16,-54)))+P('M-14 -14 L-16 0 M14 -14 L16 0', 'none', d, 6)+eyes(0, -30, 15, 10, (0, -.3))
def live_goose():
    """A live white goose sitting at a table, facing left."""
    return P('M-36 0 Q-66 -40 -30 -66 Q0 -84 -14 -128 Q-18 -164 14 -166 Q40 -162 34 -126 Q26 -92 56 -66 Q90 -34 60 0Z', '#fbfaf4')+P('M66 -52 L98 -68 L84 -26Z', '#fbfaf4')+P('M16 -38 Q46 -56 66 -30 Q44 -4 18 -14Z', '#dfe1dc')+P('M-12 -146 L-52 -134 Q-46 -120 -14 -124Z', '#f0932a')+P('M-10 -156 Q0 -172 10 -158Z', '#f0932a')+eyes(8, -146, 0, 10, (-.7, 0))

# ---- parts for the money changer, clothes shop, wine shop, clinic, grocer, tea merchant, jeweller and antique shop ----
def hen(c='#c8743a', d='#8f4a1e'):
    """A live hen, facing left. Foot at 0,0."""
    return P('M-8 0 L-8 -26 M20 0 L20 -26 M-22 0 L4 0 M6 0 L32 0', 'none', '#e0962e', 6)+P('M66 -96 Q104 -140 96 -80 Q92 -40 58 -30Z', d)+P('M-46 -128 Q-58 -74 -40 -46 Q-20 -16 18 -18 Q66 -22 72 -88 Q40 -66 6 -84 Q-6 -96 -8 -128Z', c)+E(24, -56, 28, 17, d)+C(-28, -134, 26, c)+P('M-44 -152 Q-50 -174 -36 -170 Q-32 -186 -24 -172 Q-10 -178 -14 -156Z', '#d8302a')+P('M-52 -138 L-72 -130 L-50 -124Z', '#f0a52e')+E(-46, -112, 6, 11, '#d8302a')+eyes(-34, -138, 0, 8, (-.6, 0))
def bill(x, y, c, n=1): return ''.join(R(x-34, y-10-i*9, 68, 10, c if i % 2 else '#fff', 2)+R(x-7, y-10-i*9, 14, 10, '#f7e3b8') for i in range(n))
def coins(x, y, n): return ''.join(E(x, y-i*8, 21, 7, '#b98a2a')+E(x, y-i*8-3, 21, 7, '#f2c84b') for i in range(n))
def bottle(c, label, h=220, kind='red', band='#7a1c1c'):
    """Standing bottle, foot at 0,0. kind: red (square shoulders), white (sloping), spirit (short and wide), sauce (glass bottle with a red cap)."""
    w = {'red':31,'white':32,'spirit':38,'sauce':33}[kind]; sh = {'red':.66,'white':.5,'spirit':.68,'sauce':.6}[kind]*h; n = {'red':11,'white':11,'spirit':12,'sauce':11}[kind]
    d = f'M{-w} 0 L{-w} {-sh:.0f} Q{-w} {-sh-h*(.08 if kind != "white" else .2):.0f} {-n} {-h*.8:.0f} L{-n} {-h} L{n} {-h} L{n} {-h*.8:.0f} Q{w} {-sh-h*(.08 if kind != "white" else .2):.0f} {w} {-sh:.0f} L{w} 0Z'
    return P(d, c)+R(-n-2, -h-2, 2*n+4, h*(.17 if kind != 'sauce' else .09), band, 3)+R(-w+6, -sh+6, 6, sh-20, '#ffffff45', 3)+R(-w, round(-sh*.78), 2*w, round(sh*.56), '#fbf4e0')+''.join(T(ch, 0, round(-sh*.78+sh*.56*(i+.78)/len(label)), min(34, round(sh*.5/len(label))), '#4a1c1c' if kind != 'sauce' else '#c5281f', 'brush') for i, ch in enumerate(label))
def tin(x, y, label, c, w=66, h=62, fg='#fff'): return R(x-w/2, y-h, w, h, c, 5)+R(x-w/2, y-h, w, 8, '#d5dadd', 3)+R(x-w/2, y-8, w, 8, '#b9c0c4', 3)+E(x, y-h*.5, w*.41, h*.33, '#fff6e0')+T(label, x, y-h*.5+9, 25, c if c != '#f2c84b' else '#8a4518')
def star(x, y, r, t, size=28, rot=-8):
    import math; q = ' '.join(f'{"L" if i else "M"}{math.sin(i*math.pi/12)*(r if i%2 else r*.8):.1f} {-math.cos(i*math.pi/12)*(r if i%2 else r*.8):.1f}' for i in range(24)); return G(x, y, 1, rot, P(q+'Z', '#ffe02e', '#d22b2b', 4), ''.join(T(s, 0, (i-(len(t)-1)/2)*size*1.05+size*.36, size, '#d22b2b') for i, s in enumerate(t)))
def caddy(x, y, label, c='#b8322a', w=62, h=92): return R(x-w/2, y-h, w, h, c, 6)+R(x-w/2-1, y-h-3, w+2, 15, '#c9ced0', 4)+R(x-15, y-h+22, 30, h-32, '#f3e6c4', 2)+''.join(T(ch, x, y-h+(46 if len(label) < 3 else 39)+i*(26 if len(label) < 3 else 19), 23 if len(label) < 3 else 18, INK, 'brush') for i, ch in enumerate(label))
def tea_cup(x, y, c='#fbfaf4', full=True): return P(f'M{x-19} {y-22} Q{x-16} {y} {x-8} {y} L{x+8} {y} Q{x+16} {y} {x+19} {y-22}Z', c)+E(x, y-22, 19, 6, '#e8e2d2')+(E(x, y-21, 15, 4.5, '#a8571e') if full else '')
def teapot(x, y, c='#7a3a24'): return G(x, y, 1, 0, P('M40 -46 Q82 -60 74 -28 Q66 -8 38 -16', 'none', c, 9)+P('M-40 -30 L-76 -56 L-66 -62 L-36 -48Z', c)+E(0, -36, 48, 35, c)+E(0, -66, 26, 9, '#5f2a18')+C(0, -78, 8, '#5f2a18')+P('M-26 -52 Q-14 -64 4 -64', 'none', '#ffffff50', 5)+R(-22, -6, 44, 7, '#5f2a18', 3))
def bust(c='#1d1a20', hi='#3a3540'): return P('M-15 -190 Q-15 -152 -54 -130 Q-66 -72 -44 0 L44 0 Q66 -72 54 -130 Q15 -152 15 -190Z', c)+E(0, -190, 15, 6, hi)+P('M-46 -118 Q-54 -72 -38 -14', 'none', hi, 6)
def gold_pig():
    """The wedding pendant: a fat pig in beaten gold with small tassels. The eye is only an engraved line."""
    g, d, hi = '#f2bf3a', '#b57f14', '#ffe58a'
    return ''.join(P(f'M{x} 24 L{x} 46', 'none', g, 4)+C(x, 50, 5, hi) for x in (-26, -9, 8, 25))+P('M52 -8 q16 -10 8 6 q-6 8 6 8', 'none', g, 5)+E(6, 0, 52, 32, g)+C(-44, -4, 24, g)+P('M-52 -26 L-44 -42 L-32 -24Z', d)+E(-62, 0, 9, 11, hi)+C(-64, -3, 2, d)+C(-64, 4, 2, d)+P('M-50 -10 q5 -5 10 0', 'none', d, 3.5)+P('M-20 -16 Q10 -30 38 -14 M0 4 a11 11 0 1 1 12 10 M26 6 a8 8 0 1 1 8 8', 'none', d, 3.5)+P('M-52 14 Q-46 20 -38 16', 'none', d, 3)
def bangle(x, y, s=1): return G(x, y, s, 0, E(0, -20, 34, 24, '#c48d1c')+E(0, -24, 34, 22, '#f7cf55')+E(0, -24, 24, 14, '#7a1c22')+''.join(P(f'M{-28+i*9} {-6-abs(i-3)*-2.0:.0f} q4 -6 8 0', 'none', '#a87412', 2.6) for i in range(7)))
def gold_ring(): return C(0, -34, 30, 'none', 'stroke="#c48d1c" stroke-width="15"')+C(0, -36, 30, 'none', 'stroke="#f7cf55" stroke-width="10"')+P('M-18 -68 L0 -46 L18 -68 L10 -80 L-10 -80Z', '#d8f2fa')+P('M-18 -68 L18 -68 M-6 -80 L0 -46 L6 -80', 'none', '#8cc4d8', 2.5)+P('M-22 -50 Q-14 -62 0 -64', 'none', '#fff3b8', 4)
STONE = (('#a39d90','#726c61','#c9c4b6'),('#9b968c','#69645a','#c4bdab'),('#a69a84','#746a58','#cfc3a8'))
def official(col, head='', seated=False):
    """A stone court official like those outside the shops on Upper Lascar Row: tall hat, wide sleeves joined at the front. head: another head to put on it."""
    c, d, hi = col; o = R(-62, -18, 124, 18, d, 4)
    if seated: o += P('M-62 -18 L-64 -112 Q-58 -190 -40 -214 Q-22 -230 0 -230 Q22 -230 40 -214 Q58 -190 64 -112 L62 -18Z', c)+P('M-50 -24 L-46 -104 M50 -24 L46 -104 M-18 -24 L-14 -90 M18 -24 L14 -90', 'none', d, 5)
    else: o += P('M-50 -18 Q-54 -120 -46 -204 Q-30 -230 0 -232 Q30 -230 46 -204 Q54 -120 50 -18Z', c)+P('M-32 -24 L-28 -92 M0 -24 L0 -84 M32 -24 L28 -92', 'none', d, 5)
    o += P('M-46 -206 Q-84 -152 -66 -92 Q-34 -66 0 -112 Q34 -66 66 -92 Q84 -152 46 -206 Q30 -168 0 -160 Q-30 -168 -46 -206Z', hi)+P('M-60 -104 Q-30 -88 0 -128 Q30 -88 60 -104', 'none', d, 5)+P('M-26 -226 L0 -186 L26 -226', 'none', d, 6)
    if head: return o+head
    o += E(0, -266, 41, 46, c)+P('M22 -304 Q48 -268 20 -226 Q36 -262 22 -304Z', d)+P('M-23 -270 q8 6 16 0 M7 -270 q8 6 16 0', 'none', d, 5)+P('M-24 -284 q8 -5 16 0 M8 -284 q8 -5 16 0 M0 -268 L-5 -250 L5 -250 M-9 -239 q9 6 18 0', 'none', d, 3.5)
    return o+hat_of(c, d, hi)
def hat_of(c, d, hi, y=-292, w=1): return G(0, y, w, 0, R(-44, -26, 88, 30, d, 6)+P('M-32 -26 L-28 -66 Q0 -78 28 -66 L32 -26Z', c)+P('M-14 -30 L-12 -68 M14 -30 L12 -68', 'none', d, 4)+R(-40, -20, 80, 7, hi, 3))
def vase(c, d, h=150):
    """A blue and white style vase, foot at 0,0."""
    k = h/150; return G(0, 0, k, 0, P('M-24 0 L-28 -10 Q-58 -52 -44 -92 Q-34 -112 -16 -120 L-18 -146 L18 -146 L16 -120 Q34 -112 44 -92 Q58 -52 28 -10 L24 0Z', c)+P('M-49 -84 Q0 -70 49 -84 M-36 -22 Q0 -12 36 -22 M-17 -132 L17 -132', 'none', d, 6)+P('M-24 -44 q12 -22 24 0 q12 -22 24 0 M0 -44 L0 -30', 'none', d, 5)+C(-14, -58, 4, d)+C(14, -58, 4, d)+P('M-36 -90 Q-46 -60 -34 -36', 'none', '#ffffff90', 5))
def sack(x, y, fill, hi, w=104): return P(f'M{x-w} {y+110} L{x-w*.93:.0f} {y+8} Q{x} {y-16} {x+w*.93:.0f} {y+8} L{x+w} {y+110}Z', '#ece8dc')+P(f'M{x-w*.86:.0f} {y+6} Q{x-w*.3:.0f} {y-78} {x} {y-80} Q{x+w*.3:.0f} {y-78} {x+w*.86:.0f} {y+6} Q{x} {y+26} {x-w*.86:.0f} {y+6}Z', fill)+''.join(P(f'M{x-w*.6+(i*37)%int(w*1.2):.0f} {y-6-((i*23)%34)} q6 -6 12 1', 'none', hi, 3.5) for i in range(16))
def shoe(c, d, kind='heel'):
    if kind == 'heel': return P('M-52 0 Q-50 -16 -22 -20 Q8 -26 26 -58 L46 -58 Q52 -36 46 0 L38 0 L34 -28 Q14 -4 -6 0Z', c)+P('M-20 -20 Q10 -24 28 -56', 'none', d, 4)
    if kind == 'boot': return P('M-54 0 Q-56 -26 -18 -32 L-14 -108 L36 -108 L40 0Z', c)+R(-54, -8, 94, 9, d, 3)+P('M-14 -92 L36 -92', 'none', d, 5)
    return P('M-56 -8 Q-58 -32 -20 -38 L-4 -58 L40 -54 L44 -8Z', c)+R(-58, -13, 104, 14, '#fff', 6)+P('M-20 -34 L-8 -24 M-10 -44 L2 -34', 'none', '#fff', 5)
def handbag(c, d): return P('M-26 -62 Q-24 -108 0 -108 Q24 -108 26 -62', 'none', d, 7)+P('M-50 0 L-42 -66 L42 -66 L50 0Z', c)+R(-44, -68, 88, 20, d, 5)+C(0, -44, 6, GOLD_)
GOLD_ = '#f7c948'

# ---- parts for the dim sum, Italian, sushi and burger restaurants ----
def steamer(x, y, w=150, n=1, lid=True, c='#d9a45c'):
    """A stack of bamboo steamers, bottom at y. Each ring has a darker band and a tie, as in the photos."""
    d, hi = '#a8702f', '#efc98a'; h = 44; o = ''
    for i in range(n): b = y-i*h; o += R(x-w/2, b-h, w, h, c if i % 2 == 0 else '#cf9448', 5)+R(x-w/2, b-13, w, 9, d)+R(x-w/2, b-h, w, 7, hi, 4)+R(x+w*.22, b-h+4, 13, h-9, '#8a5524', 2)
    t = y-n*h
    return o+(P(f'M{x-w/2-2} {t} Q{x-w*.42:.0f} {t-24} {x} {t-25} Q{x+w*.42:.0f} {t-24} {x+w/2+2} {t}Z', c)+' '.join(P(f'M{x-w*.38+i*w*.15:.0f} {t-6} L{x-w*.26+i*w*.13:.0f} {t-20}', 'none', d, 3) for i in range(5))+R(x-15, t-33, 30, 10, d, 5) if lid else E(x, t+2, w/2, 12, '#7a4a20'))
def har_gow(x, y, s=1): return G(x, y, s, 0, P('M-30 4 Q-32 -22 -4 -27 Q26 -26 31 4 Q0 14 -30 4Z', '#fbeee6')+E(3, -5, 18, 9, '#f3b9a2')+P('M-22 -12 Q-18 -22 -12 -24 M-9 -14 Q-6 -24 0 -26 M5 -14 Q7 -23 12 -23 M17 -10 Q19 -17 23 -16', 'none', '#e0c8ba', 3))
def siu_mai(x, y, s=1): return G(x, y, s, 0, P('M-23 6 L-26 -20 Q0 -30 26 -20 L23 6 Q0 14 -23 6Z', '#f2c23c')+E(0, -20, 25, 9, '#e6a08a')+C(0, -23, 7, '#f08a2a')+P('M-16 -12 L-14 6 M-4 -10 L-4 9 M8 -10 L8 8 M18 -13 L16 5', 'none', '#d39d22', 3))
def bbq_bun(x, y, s=1): return G(x, y, s, 0, P('M-32 6 Q-36 -24 -14 -30 L-6 -20 L2 -33 L10 -20 L20 -29 Q36 -20 32 6 Q0 14 -32 6Z', '#fffaf0')+P('M-8 -18 L2 -28 L11 -17 L3 -10Z', '#8f2f1c')+P('M-24 -14 Q-26 -4 -22 2', 'none', '#e6dcc8', 4))
def pizza(x, y, s=1, kind='pepperoni', r=None, rot=0):
    """A whole pizza seen at an angle. Toppings after the ones on Hollywood Road: pepperoni, ham and onion rings, or plain cheese with burnt spots."""
    o = E(0, 7, 134, 48, '#a8662a')+E(0, 0, 134, 46, '#d99a4a')+E(0, -3, 116, 37, '#c8432a')+E(0, -4, 111, 34, '#f4cf6a'); P_ = [(-78,-6),(-40,-20),(4,-26),(48,-18),(82,-3),(46,12),(2,2),(-42,8),(-8,20)]
    for i, (a, b) in enumerate(P_):
        if kind == 'pepperoni': o += E(a, b, 17, 7.5, '#b5301f')+E(a, b-1, 12, 4.5, '#cf4a32')
        elif kind == 'pineapple': o += (P(f'M{a-15} {b+5} L{a-5} {b-8} L{a+13} {b-5} L{a+15} {b+6}Z', '#ffe23a')+P(f'M{a-6} {b-5} L{a-9} {b+4} M{a+4} {b-5} L{a+5} {b+5}', 'none', '#d9a81e', 2.5)) if i % 3 else R(a-12, b-5, 24, 11, '#ef8f8a', 2)
        elif kind == 'onion': o += (E(a, b, 18, 7, 'none', 'stroke="#fdf6e8" stroke-width="4"') if i % 2 else R(a-11, b-6, 22, 12, '#ea8f86', 2))
        else: o += E(a, b, 13, 5, ['#7a4a1c','#fff3d8','#4c8a3c'][i % 3])
    return G(x, y, s, rot, o)
def pizza_hat(R0, r):
    """A pizza that came down on somebody's head: round on top, sagging at both sides, cheese pulling down. The face stays free."""
    a, b = R0*1.42, R0; y = -b*.62
    o = P(f'M{-a:.0f} {y+34:.0f} Q{-a*.96:.0f} {-b*1.02:.0f} {-b*.4:.0f} {-b*1.24:.0f} Q0 {-b*1.36:.0f} {b*.4:.0f} {-b*1.24:.0f} Q{a*.96:.0f} {-b*1.02:.0f} {a:.0f} {y+34:.0f} Q{a*.78:.0f} {y+30:.0f} {b*.84:.0f} {y+8:.0f} Q0 {y-26:.0f} {-b*.84:.0f} {y+8:.0f} Q{-a*.78:.0f} {y+30:.0f} {-a:.0f} {y+34:.0f}Z', '#d99a4a')
    o += P(f'M{-a*.86:.0f} {y+20:.0f} Q{-a*.8:.0f} {-b*.96:.0f} {-b*.36:.0f} {-b*1.14:.0f} Q0 {-b*1.25:.0f} {b*.36:.0f} {-b*1.14:.0f} Q{a*.8:.0f} {-b*.96:.0f} {a*.86:.0f} {y+20:.0f} Q0 {y-46:.0f} {-a*.86:.0f} {y+20:.0f}Z', '#f4cf6a')
    o += ''.join(E(round(t*b), round(-b*(1.04-.22*t*t)), 13, 9, '#b5301f') for t in (-.85, -.38, .1, .55, .95))
    return o+''.join(P(f'M{x:.0f} {y+4:.0f} L{x:.0f} {y+q}', 'none', '#f4cf6a', 9)+C(round(x), round(y+q), 7, '#f4cf6a') for x, q in ((-a*.72, 74), (a*.8, 58), (a*.62, 88)))
def pizza_box(x, y, w=190, rot=0): return G(x, y, 1, rot, R(-w/2, -24, w, 24, '#e6cfa4', 3)+R(-w/2, -24, w, 6, '#f7e8c8', 3)+R(-w/2+16, -16, 44, 9, '#c8432a', 2))
def spaghetti(x, y): return E(x, y, 92, 18, '#fbfaf4')+E(x, y-3, 74, 12, '#e2ddd0')+P(f'M{x-62} {y-4} Q{x-50} {y-48} {x} {y-52} Q{x+50} {y-48} {x+62} {y-4}Z', '#f0cf72')+''.join(P(f'M{x-54+i*16} {y-6} q{8+i%2*8} {-18-i%3*8} 26 -10', 'none', '#cfa43e', 3.5) for i in range(6))+P(f'M{x-34} {y-34} Q{x-20} {y-60} {x+4} {y-58} Q{x+34} {y-58} {x+36} {y-32} Q{x+18} {y-24} {x} {y-30} Q{x-20} {y-22} {x-34} {y-34}Z', '#c8372a')+P(f'M{x-6} {y-58} q-16 -14 4 -18 q18 4 4 18Z', '#4c8a3c')
def nigiri(kind):
    """Rice with a slice on top. Middle of the foot at 0,0."""
    c, d = {'salmon':('#f58a5a','#fbd3bd'),'tuna':('#c8303c','#e8707a'),'egg':('#f7cf4a','#e0ae2a'),'prawn':('#f7b49a','#e2664a')}[kind]
    o = P('M-40 0 Q-46 -26 -30 -28 L30 -28 Q46 -26 40 0Z', '#fdfcf6')+P('M-48 -20 Q-46 -46 -20 -46 L24 -46 Q50 -44 50 -18 Q0 -34 -48 -20Z', c)+P('M-28 -28 L-16 -44 M-8 -31 L4 -45 M14 -30 L24 -44', 'none', d, 4)
    return o+(R(-7, -47, 14, 48, '#26352c', 2) if kind == 'egg' else P('M48 -26 L68 -38 L66 -14Z', d) if kind == 'prawn' else '')
def sushi_plate(x, y, c, body, w=70): return G(x, y, 1, 0, P(f'M{-w} -12 Q0 4 {w} -12 L{w*.42:.0f} 4 L{-w*.42:.0f} 4Z', c)+E(0, -12, w, 9, mixc(c))+E(0, -13, w*.72, 5.5, '#ffffffc0')+G(0, -14, 1, 0, body))
def mixc(c): return '#%02x%02x%02x' % tuple(min(255, int(int(c[i:i+2], 16)*.75+64)) for i in (1, 3, 5))
def sushi_train(c='#f2c230', d='#2a4f8f'):
    """The toy express that brings the plates, facing left. Flat bed from -330 to 210, foot at 0,0. The headlight is a lamp, not an eye."""
    return P('M-470 -4 Q-476 -30 -420 -52 Q-380 -70 -340 -72 L-330 -34 L330 -34 L330 -4 Q0 6 -470 -4Z', c)+P('M-462 -16 L330 -16', 'none', d, 9)+P('M-424 -50 Q-396 -66 -366 -68 L-360 -48Z', '#26303a')+R(-450, -34, 22, 8, '#fffbe0', 4)+R(-330, -40, 660, 9, '#dfe5e8', 3)+''.join(C(x, 0, 13, '#4b555c')+C(x, 0, 5, '#b9c3c9') for x in (-380, -240, -100, 40, 180, 290))
def lantern(x, y, t, c='#fbf4e0', ink='#1c1418', s=1): return G(x, y, s, 0, P('M0 -96 L0 -58', 'none', '#33211c', 4)+R(-24, -60, 48, 11, '#26201e', 3)+E(0, 0, 45, 52, c)+''.join(P(f'M{-44+abs(k)*5} {k*13} Q0 {k*13+8} {44-abs(k)*5} {k*13}', 'none', '#00000014', 2.5) for k in (-3, -2, -1, 0, 1, 2, 3))+R(-24, 49, 48, 11, '#26201e', 3)+''.join(T(ch, 0, 13+(i-(len(t)-1)/2)*36, 34, ink, 'brush') for i, ch in enumerate(t)))
def burger(parts, w=250):
    """A burger with any filling, foot at 0,0. Returns the drawing and its height. Sesame bun, melted cheese and frilly lettuce after the photos."""
    h = w/2; y = -40; o = P(f'M{-h} -40 L{h} -40 Q{h} 0 {h-34} 0 L{-h+34} 0 Q{-h} 0 {-h} -40Z', '#d98f45')+R(-h, -42, w, 8, '#f3cf96', 4)
    for i, p in enumerate(parts):
        if p == 'patty': o += R(-h-5, y-34, w+10, 36, '#5f3420', 16)+P(f'M{-h+14} {y-24} l16 6 M{-h+70} {y-14} l18 -5 M{h-70} {y-22} l20 5', 'none', '#7d4a30', 5); y -= 32
        elif p == 'cheese': o += P(f'M{-h-9} {y-11} L{h+9} {y-11} L{h+3} {y+1} L{h-34} {y+4} L{h-56} {y+25} L{h-82} {y+4} L{-h+92} {y+4} L{-h+62} {y+20} L{-h+36} {y+4} L{-h-4} {y+2}Z', '#f9bd2c'); y -= 10
        elif p == 'lettuce': o += P(f'M{-h-12} {y-6} '+' '.join(f'q{(w+24)/16:.1f} {14 if j%2 else 20} {(w+24)/8:.1f} 0' for j in range(8))+f' L{h+4} {y-17} L{-h-4} {y-17}Z', '#6fae3c'); y -= 15
        elif p == 'tomato': o += R(-h+6, y-15, w*.46, 16, '#d8402f', 7)+R(h-w*.46-6, y-15, w*.46, 16, '#e0523c', 7); y -= 14
        elif p == 'onion': o += R(-h+10, y-9, w-20, 10, '#f3e6f0', 5)+R(-h+24, y-6, w-48, 4, '#b98ab0', 2); y -= 9
        elif p == 'egg': o += P(f'M{-h-8} {y+4} Q{-h-12} {y-14} {-h+30} {y-13} L{h-30} {y-15} Q{h+16} {y-12} {h+6} {y+6} Q{h-30} {y+1} {h-60} {y+8} Q0 {y} {-h+50} {y+8} Q{-h+20} {y+2} {-h-8} {y+4}Z', '#fffdf4')+E(-10, y-14, 34, 11, '#f7a823'); y -= 15
        elif p == 'bacon': o += P(f'M{-h-12} {y-6} '+' '.join(f'q{w/16:.1f} {-12 if j%2 else 12} {w/8+3:.1f} 0' for j in range(8)), 'none', '#b5402e', 12)+P(f'M{-h-10} {y-7} '+' '.join(f'q{w/16:.1f} {-12 if j%2 else 12} {w/8+3:.1f} 0' for j in range(8)), 'none', '#f2b8a0', 4); y -= 12
    o += P(f'M{-h} {y} Q{-h-4} {y-78} 0 {y-82} Q{h+4} {y-78} {h} {y} Q0 {y+8} {-h} {y}Z', '#d98f45')+P(f'M{-h+26} {y-38} Q{-h+48} {y-64} {-14} {y-70}', 'none', '#f0b877', 9)+''.join(E(a, y-b, 6, 4, '#fff0cf') for a, b in ((-64,42),(-30,60),(6,50),(40,62),(72,40),(-4,30),(34,34),(-44,24),(88,20)))
    return o, 82-y
def fries(x, y, c='#d8302a'): return ''.join(G(x-34+i*11, y-66, 1, -14+i*4, R(-5, -44-(i*13)%26, 10, 80, ['#f7cf5a','#eab83c','#f08a3a'][i % 3], 2)) for i in range(7))+P(f'M{x-46} {y-74} Q{x} {y-48} {x+46} {y-74} L{x+34} {y} L{x-34} {y}Z', c)+R(x-24, y-34, 48, 9, '#fff3cf', 4)
