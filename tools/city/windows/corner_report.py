"""Writes docs/SHOP_CORNERS.html: shops round a corner, before and after. Run corner.py and corners.gd -- block_1_3 shots first."""
import base64, html, io, json, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/windows/stores'; sys.path.insert(0, str(ROOT/'tools/city/neon'))
from page import CSS
T = json.loads((OUT/'corners_block_1_3.json').read_text())['stores']; EN = {'italian':'Italian restaurant','grocery':'Grocery','burger':'Burger shop','restaurant':'Seafood restaurant','bar':'Bar','sushi':'Sushi shop'}
V = [('front','Main street'),('corner','At the corner'),('side','Other street, straight on'),('along','Other street, looking back')]
def uri(im, w, q=72): im = im.convert('RGB'); im = im.resize((w, round(w*im.height/im.width)), Image.LANCZOS) if w < im.width else im; f = io.BytesIO(); im.save(f, 'WEBP', quality=q, method=4); return 'data:image/webp;base64,'+base64.b64encode(f.getvalue()).decode()
def plan(c):
    """The shop from above, main street at the bottom."""
    W = c['walls']; X = [w['a'][0] for w in W]; Z = [w['a'][1] for w in W]; x0, x1, z1 = min(X)-.3, max(X)+.3, max(Z)+.3; o = []; pt = lambda x, z: f'{x-x0:.2f} {z1-z:.2f}'
    for (l, r), d, cl, n in (((c['box'][0]+.03, c['box'][0]+c['box'][2]-.03), c['depth'][2]-.05, 'b3', 'back wall'), (c['ends'][:2], c['depth'][1], 'b2', 'people and counter'), (c['ends'][2:], c['depth'][0], 'b1', 'cards and goods')): o.append(f'<path class="{cl}" d="M{pt(l,d)} L{pt(r,d)}"><title>{n}</title></path>')
    for w in W:
        a, b, h = w['a'], w['b'], w['hole']; L = ((b[0]-a[0])**2+(b[1]-a[1])**2)**.5; q = lambda t: pt(a[0]+(b[0]-a[0])*t/L, a[1]+(b[1]-a[1])*t/L)
        o.append(f'<path class="w" d="M{q(0)} L{q(h[0])} M{q(h[1])} L{q(L)}"/><path class="g" d="M{q(h[0])} L{q(h[1])}"/>' if h else f'<path class="w" d="M{q(0)} L{q(L)}"/>')
    return f'<svg viewBox="0 0 {x1-x0:.2f} {z1+.35:.2f}" style="max-width:{(x1-x0)*52:.0f}px" role="img" aria-label="The shop from above">{"".join(o)}</svg>'
keys = [(t['n'],v,d,w) for t in T for v,_ in V for d in ('day','night') for w in ('old','new')]
with ThreadPoolExecutor(6) as p: PIC = dict(zip(['_'.join(map(str,k)) for k in keys], p.map(lambda k: uri(Image.open(OUT/f'corner/shot_{k[0]}_{k[1]}_{k[2]}_{k[3]}.png'), 860), keys)))
ref = lambda f: uri(Image.open(ROOT/'captures/parametric/refs_soho189'/f), 520)
src = {r['file']: r for r in json.loads((ROOT/'captures/parametric/refs_soho189/sources.json').read_text())}
REFS = [('s5.jpg','Queen’s Road West at Wilmer Street. One shop with windows on both streets; its shelves stand in one direction and show from both.'),('s2.jpg','Wilmer Street, same building. Through the side glass one sees the depth of the room, tables, and the far wall.'),('s6.jpg','Queen’s Road West front of the same shop: this side carries the big name, and the goods face it.')]
parts = ''.join(f'''<section><h2>{t['n']}. {EN[t['design']]}</h2><div class="top"><div>{plan(t['corner'])}</div><p>{html.escape(t['said'])}</p></div>
<div class="views" role="group">{''.join(f'<button data-v="{v}" aria-pressed="{str(v == "corner").lower()}">{n}</button>' for v,n in V)}</div>
<div class="pair" data-n="{t['n']}"><figure><img alt="Before"><figcaption>Before</figcaption></figure><figure><img alt="After"><figcaption>After</figcaption></figure></div></section>''' for t in T)
page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Corner shops</title><style>{CSS}
main{{max-width:1180px;margin:auto;padding:24px 18px 80px}}section{{margin:44px 0}}.top{{display:flex;gap:24px;align-items:center;flex-wrap:wrap;margin:8px 0 12px}}.top>div{{flex:0 1 420px}}.top p{{flex:1 1 280px;margin:0}}svg{{width:100%;display:block}}svg path{{fill:none;vector-effect:non-scaling-stroke;stroke-width:3}}.w{{stroke:#6d6a64;stroke-width:6!important}}.g{{stroke:#5cc3e6}}.b1{{stroke:#f0b03a}}.b2{{stroke:#e2574c}}.b3{{stroke:#58a878}}
.pair{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}.pair img,.refs img{{width:100%;display:block;border-radius:6px}}figure{{margin:0}}figcaption{{margin-top:6px}}.views,.bar{{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 10px}}button[aria-pressed=true]{{outline:2px solid #5cc3e6}}.refs{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}.key span{{display:inline-block;width:22px;height:4px;vertical-align:middle;margin:0 6px 0 14px}}@media(max-width:700px){{.pair,.refs{{grid-template-columns:1fr}}}}</style></head><body><main>
<h1>Corner shops</h1><p>Before, the picture was folded round the corner, so people faced both streets at once. Now each shop is one room that faces its main street. The three layers stand parallel to that front, and the other street sees the same layers from the side.</p>
<p>The main street is the direction with the most metres of shop front. When several are about equal, as at the bar, the middle one wins. This is a trial laid over the Peel Street block. It is not in the game yet.</p>
<p class="key">From above, main street at the bottom: <span style="background:#5cc3e6"></span>glass <span style="background:#f0b03a"></span>cards and goods <span style="background:#e2574c"></span>people and counter <span style="background:#58a878"></span>back wall</p>
<div class="bar"><button id="d" aria-pressed="true">Day</button><button id="n" aria-pressed="false">Night</button></div>{parts}
<section><h2>Real corner shops looked at</h2><div class="refs">{''.join(f'<figure><img src="{ref(f)}" alt=""><figcaption>{c} <a href="{html.escape(src[f]["url"])}">Wikimedia Commons</a>, {src[f]["by"]}, {src[f]["date"][:10]}, {src[f]["lic"]}</figcaption></figure>' for f,c in REFS)}</div>
<p>Also viewed: <a href="https://commons.wikimedia.org/wiki/File:HK_SYP_%E8%A5%BF%E7%87%9F%E7%9B%A4_Sai_Ying_Pun_%E7%9A%87%E5%90%8E%E5%A4%A7%E9%81%93%E8%A5%BF_222_Queen%27s_Road_West_Eastern_Street_November_2022_Px3_01.jpg">222 Queen’s Road West at Eastern Street, November 2022</a>, a corner building whose shop has its large boards on the main road. Not found: a night photo straight into a corner shop from its side street.</p>
<p>Our own ideas, not from the photos: paper boards printed on both sides, and rooms up to 2.5 m deep so that the side window has a room behind it.</p></section></main>
<script>const P={json.dumps(PIC)};let t='day';const draw=s=>{{const v=s.querySelector('[aria-pressed=true]').dataset.v,p=s.querySelector('.pair');p.querySelectorAll('img').forEach((m,i)=>m.src=P[[p.dataset.n,v,t,i?'new':'old'].join('_')])}};const S=[...document.querySelectorAll('section')].filter(s=>s.querySelector('.pair'));S.forEach(s=>{{s.querySelectorAll('.views button').forEach(b=>b.onclick=()=>{{s.querySelectorAll('.views button').forEach(x=>x.setAttribute('aria-pressed',x===b));draw(s)}});draw(s)}});for(const[i,k]of[['d','day'],['n','night']])document.getElementById(i).onclick=()=>{{t=k;d.setAttribute('aria-pressed',k==='day');n.setAttribute('aria-pressed',k==='night');S.forEach(draw)}};const d=document.getElementById('d'),n=document.getElementById('n')</script></body></html>'''
(ROOT/'docs/SHOP_CORNERS.html').write_text(page); print(round(len(page)/1e6, 1), 'MB')
