"""The ball and cone people of the street, drawn flat for the shop windows.

The outline of the body comes from the numbers of the street people, and the hair is the outline of the real hair models seen from the front.
So a person in a window has the same proportions, hairstyles, face and skin tones as the passengers. No hands, like the people of the street: the owner's choice, 25 December 2026. `hands` still works, but no window uses it.
Needs captures/people/hair.json (tools/city/people/hair.py).
"""
import base64, functools, json, math, random, sys
from pathlib import Path
import numpy as np
from shapely import Polygon, union_all
from art import *
PEOPLE = Path(__file__).resolve().parents[1]/'people'; sys.path.insert(0, str(PEOPLE))
from cones import VARIANTS, CHOSEN
LOOK = next(v[2]+v[3] for v in VARIANTS if v[0] == CHOSEN)   # ball, height, width, curve, tuck, waist
M = 1000/4.5                                                # window units in one metre
BODY = {'man': (.285, 1.30, .215), 'woman': (.265, 1.21, .215), 'older_man': (.285, 1.22, .215), 'older_woman': (.33, 1.07, .215), 'child': (.225, .92, .185)}
SETS = json.loads((PEOPLE/'hair_sets.json').read_text()); HAIR = SETS['colours']
EYE, CHEEK = '#2a1d1b', (222, 92, 76)
def rgb(h): return [int(h[i:i+2], 16) for i in (1, 3, 5)]
def mix(a, b, t):
    a, b = (rgb(x) if isinstance(x, str) else x for x in (a, b)); return '#%02x%02x%02x' % tuple(round(p+(q-p)*t) for p, q in zip(a, b))
TONES = json.loads((PEOPLE/'skin_tones.json').read_text())
def skin(name):
    """One tone from the same table and with the same brightness step as the passengers. The name of the person picks it, never the job."""
    r = random.Random('skin'+name); t = TONES['tables']['route']; row = r.choices(t, [x['share'] for x in t])[0]
    c = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in (x/255 for x in rgb(r.choice(row['hex'])))]
    y = .2126*c[0]+.7152*c[1]+.0722*c[2]; L = 116*y**(1/3)-16; k = ((L+TONES['lift']+16)/116)**3/y
    return '#%02x%02x%02x' % tuple(round(255*min(1, (v*12.92 if v <= .0031308 else 1.055*v**(1/2.4)-.055))) for v in (x*k for x in c))
def side(u, base):
    """Half the width of the body at height u (0 foot, 1 neck). The same formula as cone_side in people/cone.glsl."""
    k = 2**(LOOK[3]*1.25); a = base*LOOK[2]; return a+(.085*(1+(LOOK[0]-1)*.6)-a)*(1-(1-u)**k)-LOOK[4]*a*math.exp(-u*u/.022)
class Body:
    def __init__(s, kind):
        s.base, t, r = BODY[kind]; s.R = r*LOOK[0]*M; s.top = (LOOK[1]*(t+1.72*r)-1.72*r*LOOK[0])*M; s.head = s.top+.72*s.R
    def w(s, u): return side(min(u, .985), s.base)*M
    def band(s, a, b, n=22):
        """The part of the body between two heights, 0 to 1."""
        U = [a+(b-a)*i/n for i in range(n+1)]; f = lambda u: s.w(u)*(1 if u > .03 else .9+u*3.3); bow = lambda u: 7*(1-u*.7)
        L = ' '.join(f'L{-f(u):.1f} {-u*s.top:.1f}' for u in U); Q = ' '.join(f'L{f(u):.1f} {-u*s.top:.1f}' for u in U[::-1])
        return f'M{L[1:]} Q0 {-b*s.top+bow(b):.1f} {f(b):.1f} {-b*s.top:.1f} {Q} Q0 {-a*s.top+bow(a):.1f} {-f(a):.1f} {-a*s.top:.1f}Z'
@functools.lru_cache(None)
def triangles(style, hat):
    m = json.loads((PEOPLE.parents[2]/'captures/people/hair.json').read_text())[style]['hat' if hat else 'full']
    q = np.frombuffer(base64.b64decode(m['v']), dtype=[('p','<i2',3),('g','<i2'),('n','i1',4),('c','u1',4)]); i = np.frombuffer(base64.b64decode(m['i']), '<u2')
    mark = q['c'][i[::3], 3]//8; return (q['p']/8192)[i].reshape(-1, 3, 3), mark, q['c'][i[::3], :3]
def turn(yaw, pitch):
    a, b = math.radians(yaw), math.radians(pitch); y = np.array([[math.cos(a),0,math.sin(a)],[0,1,0],[-math.sin(a),0,math.cos(a)]]); x = np.array([[1,0,0],[0,math.cos(b),-math.sin(b)],[0,math.sin(b),math.cos(b)]]); return x@y
def at(x, y, R, yaw=0, pitch=0):
    """Where a point of the face ends up in the picture when the head is turned. x, y: -1 to 1, seen from the front."""
    q = turn(yaw, pitch)@np.array([x, y, math.sqrt(1-x*x-y*y)]); return q[0]*R, -q[1]*R
def glasses(R, yaw=0, pitch=0, c='#2a2320'):
    a, b = (at(k*.36, -.03, R, yaw, pitch) for k in (-1, 1)); r = R*.27; f = lambda q: E(f'{q[0]:.1f}', f'{q[1]:.1f}', f'{r*math.sqrt(1-(q[0]/R)**2):.1f}', f'{r:.1f}', '#ffffff30', f'stroke="{c}" stroke-width="5"'); w = lambda q: r*math.sqrt(1-(q[0]/R)**2)
    return f(a)+f(b)+P(f'M{a[0]+w(a):.1f} {a[1]:.1f} Q{(a[0]+b[0])/2:.1f} {a[1]-9:.1f} {b[0]-w(b):.1f} {b[1]:.1f}', 'none', c, 5)
def drop(x, y): return P(f'M{x} {y} q10 14 0 22 q-10 -8 0 -22Z', '#7fd0f0')
def path(shape, R):
    if shape.is_empty: return ''
    shape = shape.simplify(.006); o = ''
    for g in getattr(shape, 'geoms', [shape]):
        if g.geom_type != 'Polygon' or g.area < .002: continue
        for ring in (g.exterior, *g.interiors): o += 'M'+' L'.join(f'{x*R:.1f} {-y*R:.1f}' for x, y in ring.coords[:-1])+'Z'
    return o
@functools.lru_cache(None)
def hair_shapes(style, hat, yaw, pitch, R):
    """Hair behind the head, hair in front of it, and bands in their own colour: the outline of the model, turned like the head."""
    T, mark, col = triangles(style, hat); T = T@turn(yaw, pitch).T
    area = (T[:,1,0]-T[:,0,0])*(T[:,2,1]-T[:,0,1])-(T[:,2,0]-T[:,0,0])*(T[:,1,1]-T[:,0,1])
    join = lambda pick: union_all([Polygon(t[:, :2]) for t in T[pick & (abs(area) > 1e-6)]], grid_size=1e-5).buffer(.012).buffer(-.012)
    z = T[:, :, 2].mean(1); own = mark == 4; clip = mark == 5
    return path(join(own), R), path(join(own & (z > .03) & (np.linalg.norm(T.mean(1)[:, :2], axis=1) < 1.6)), R), path(join(clip & (z > .0)), R) if clip.any() else ''
def head(R, who, hair='swept', tint='black', yaw=0, pitch=0, eyes='open', brow=None, hat='', extra='', shade=False, skin_col=None, face=True):
    """The ball, centred on 0,0. yaw: degrees, positive looks to the right of the picture. pitch: positive looks down. eyes: open, wide, shut, happy."""
    s = skin_col or skin(who); h = HAIR.get(tint, tint); back, front, clip = hair_shapes(hair, bool(hat), yaw, pitch, R) if hair else ('', '', '')
    o = P(back, mix(h, '#000000', .28)) if back else ''
    o += C(0, 0, R, f'url(#{ball(s)})' if shade else s)
    if not shade: o += P(f'M{R*.46:.1f} {-R*.888:.1f} A{R} {R} 0 0 1 {-R*.42:.1f} {R*.907:.1f} A{R*1.12:.1f} {R*1.12:.1f} 0 0 0 {R*.46:.1f} {-R*.888:.1f}Z', mix(s, '#7a2f1c', .10))
    Q = turn(yaw, pitch)
    def spot(x, y, a, b, f, kind='e'):
        z = math.sqrt(max(.01, 1-x*x-y*y)); p = Q@np.array([x, y, z])
        if p[2] < .34: return ''
        sq = max(.3, math.sqrt(max(0, 1-p[0]**2))); X, Y = p[0]*R, -p[1]*R
        if kind == 'e': return E(f'{X:.1f}', f'{Y:.1f}', f'{a*R*sq:.1f}', f'{b*R:.1f}', f)
        if kind == 'shut': return P(f'M{X-a*R*sq:.1f} {Y:.1f} Q{X:.1f} {Y+b*R:.1f} {X+a*R*sq:.1f} {Y:.1f}', 'none', f, R*.065)
        return P(f'M{X-a*R*sq:.1f} {Y+b*R:.1f} L{X+a*R*sq:.1f} {Y-b*R:.1f}', 'none', f, R*.075)
    if face:
        for k in (-1, 1):
            o += spot(k*.56, -.27, .15, .105, mix(s, '#dc5c4d', .40))
            if eyes in ('open', 'wide'):
                a, b = {'open': (.105, .142), 'wide': (.135, .19)}[eyes]; o += spot(k*.36, -.03, a, b, EYE)+spot(k*.36+.035, .03, .03, .036, '#fff')
            elif eyes in ('shut', 'happy'): o += spot(k*.36, -.05, .15, .17 if eyes == 'shut' else -.2, EYE, 'shut')
            if brow is not None: o += spot(k*.36, .23, .13, k*-brow, mix(h, '#000000', .2) if h != HAIR['white'] else '#a5a19c', 'line')
    o += P(front, h) if front else ''
    if front and not hat: o += P(f'M{-R*.52:.1f} {-R*.82:.1f} Q{-R*.12:.1f} {-R*1.06:.1f} {R*.3:.1f} {-R*.93:.1f}', 'none', mix(h, '#ffffff', .22), R*.07)
    if clip: o += P(clip, '#d8412f')
    return o+hat+extra
SHADES = {}
def ball(c): SHADES['b'+c[1:]] = f'<radialGradient id="b{c[1:]}" cx=".36" cy=".28" r=".85"><stop offset="0" stop-color="{mix(c,"#ffffff",.38)}"/><stop offset=".45" stop-color="{c}"/><stop offset="1" stop-color="{mix(c,"#3a1d2a",.42)}"/></radialGradient>'; return 'b'+c[1:]
def tube(c): SHADES['t'+c[1:]] = f'<linearGradient id="t{c[1:]}" x1="0" x2="1"><stop offset="0" stop-color="{mix(c,"#1a1a30",.12)}"/><stop offset=".3" stop-color="{mix(c,"#ffffff",.28)}"/><stop offset=".55" stop-color="{c}"/><stop offset="1" stop-color="{mix(c,"#1a1a30",.42)}"/></linearGradient>'; return 't'+c[1:]
def defs(): return '<defs>'+''.join(SHADES.values())+'</defs>'
def body(kind, top='#f4f4ef', low='#33363f', shoe='#26262a', waist=.46, collar=None, apron=None, bands=(), extra='', shade=False):
    """The cone, foot at 0,0. bands: extra (from, to, colour) rings. apron: colour of a bib apron."""
    b = Body(kind); f = lambda c: f'url(#{tube(c)})' if shade else c
    o = P(b.band(0, 1), f(top))+P(b.band(0, waist), f(low))+P(b.band(0, .06), f(shoe))+''.join(P(b.band(a, z), f(c)) for a, z, c in bands)+P(b.band(.93, 1), f(collar or mix(top, '#ffffff', .5)))
    if apron:
        t = b.top; w = b.w(.42); o += P(f'M{-w*.52:.1f} {-t*.80:.1f} L{w*.52:.1f} {-t*.80:.1f} L{w*.62:.1f} {-t*.58:.1f} L{w*.93:.1f} {-t*.50:.1f} L{w*1.0:.1f} {-t*.12:.1f} Q0 {-t*.075:.1f} {-w*1.0:.1f} {-t*.12:.1f} L{-w*.93:.1f} {-t*.50:.1f} L{-w*.62:.1f} {-t*.58:.1f}Z', f(apron))
        o += P(f'M{-w*.47:.1f} {-t*.80:.1f} L{-b.w(.95)*.62:.1f} {-t*.95:.1f} M{w*.47:.1f} {-t*.80:.1f} L{b.w(.95)*.62:.1f} {-t*.95:.1f}', 'none', apron, 7)+R(-w*.4, -t*.44, w*.8, t*.13, mix(apron, '#000000', .1), 5)
    if not shade: o += P(' '.join(['M']+[f'{"L" if i else ""}{b.w(i/20)*(1 if i else .9):.1f} {-i/20*b.top:.1f}' for i in range(21)]+[f'L{b.w(i/20)*(.72 if i else .66):.1f} {-i/20*b.top:.1f}' for i in range(20, -1, -1)])+'Z', '#1a102014')
    return o+extra
def hand(x, y, s, r=15, shade=False): return C(x, y, r, f'url(#{ball(s)})' if shade else s)+('' if shade else P(f'M{x+r*.5:.1f} {y-r*.86:.1f} A{r} {r} 0 0 1 {x-r*.5:.1f} {y+r*.86:.1f} A{r*1.2:.1f} {r*1.2:.1f} 0 0 0 {x+r*.5:.1f} {y-r*.86:.1f}Z', mix(s, '#7a2f1c', .10)))
def folk(who, kind='man', hair='swept', tint='black', yaw=0, pitch=0, eyes='open', brow=None, hands=(), wear=None, hat='', on_head='', held='', tilt=0, shade=False, parts='all'):
    """A whole person, foot at 0,0. hands: centres of the two balls. held: drawn behind the hands. parts: all, body, head."""
    b = Body(kind); s = skin(who); o = ''
    if parts in ('all', 'body'): o += body(kind, shade=shade, **(wear or {}))
    if parts in ('all', 'head'): o += G(0, -b.head, 1, tilt, head(b.R, who, hair, tint, yaw, pitch, eyes, brow, hat, on_head, shade))
    if parts in ('all', 'body'): o += held+''.join(hand(x, y, s, shade=shade) for x, y in hands)
    return o
def someone(q, name='person', kinds=('man','woman','older_man','older_woman')):
    """A random person, picked like the passengers: hairstyle and hair colour by the shares of the street people. Returns the settings for folk() and whether they wear glasses."""
    kind = q.one(name+' kind', kinds); r = q.rng(name); own = r.choice(('boy','girl')) if kind == 'child' else kind; w = lambda d: r.choices(list(d), list(d.values()))[0]
    return dict(who=f'{q.key}/{name}', kind=kind, hair=q.keep(name+' hair', w(SETS['sets'][own])), tint=q.keep(name+' hair colour', w(SETS['dyes'][SETS['age'][own]]))), q.keep(name+' glasses', r.random() < (.45 if 'older' in kind else .2))
def stand(x, y, s, p, tilt=0):
    """Put a person so that the middle of the head is at x, y, whatever their height."""
    return x, y+Body(p['kind']).head*s, s, tilt
def back_view(p, top, low='#33363f'):
    """Somebody seen from behind: the same body, and all hair. Foot at 0,0."""
    b = Body(p['kind']); a = HAIR[p['tint']]; r = b.R; long = p['hair'] in ('straight','wavy','fringed','layered')
    o = (P(f'M{-r*.98:.0f} {-b.head:.0f} Q{-r*1.08:.0f} {-b.head+r*1.3:.0f} {-r*.6:.0f} {-b.head+r*1.62:.0f} L{r*.6:.0f} {-b.head+r*1.62:.0f} Q{r*1.08:.0f} {-b.head+r*1.3:.0f} {r*.98:.0f} {-b.head:.0f}Z', a) if long and p['kind'] in ('woman','older_woman') else '')
    neck = E(0, -b.head+r*.62, r*.62, r*.36, skin(p['who'])) if not o else ''
    dome = E(0, -b.head, r, r, skin(p['who']))+P(f'M{-r*1.03:.0f} {-b.head+r*.2:.0f} Q{-r*1.1:.0f} {-b.head-r*1.08:.0f} 0 {-b.head-r*1.09:.0f} Q{r*1.1:.0f} {-b.head-r*1.08:.0f} {r*1.03:.0f} {-b.head+r*.2:.0f} Q{r*.8:.0f} {-b.head+r*.66:.0f} 0 {-b.head+r*.62:.0f} Q{-r*.8:.0f} {-b.head+r*.66:.0f} {-r*1.03:.0f} {-b.head+r*.2:.0f}Z', a)
    hi = P(f'M{-r*.5:.0f} {-b.head-r*.78:.0f} Q0 {-b.head-r*1.0:.0f} {r*.5:.0f} {-b.head-r*.78:.0f}', 'none', mix(a, '#ffffff', .16), 7); tail = ''
    if p['hair'].startswith('ponytail'): tail = P(f'M-9 {-b.head-r*.3:.0f} Q-24 {-b.head+r*.6:.0f} 0 {-b.head+r*1.3:.0f} Q24 {-b.head+r*.6:.0f} 9 {-b.head-r*.3:.0f}Z', mix(a, '#ffffff', .08))+R(-11, round(-b.head-r*.36), 22, 9, '#d22b2b', 4)
    if p['hair'] == 'bun': tail = C(0, round(-b.head-r*.75), round(r*.42), mix(a, '#ffffff', .07))
    if p['hair'] == 'perm': dome += ''.join(C(round(math.cos(t*.52)*r*.86), round(-b.head-r*.1+math.sin(t*.52)*r*.8), round(r*.3), a) for t in range(12))
    return body(p['kind'], top, low)+neck+dome+o+hi+tail
