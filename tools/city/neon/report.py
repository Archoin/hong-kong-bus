"""Builds docs/NEON_SURVEY.html from the rendered signs, the reference photos and the name generator."""
import base64, io, json, math
from PIL import Image
import numpy as np
from shop_names import Names, TRADES, ROOT
from kit import *
import signs as S

REF = ROOT/'docs/research/neon'; FR = S.OUT/'frames'
rows = {r['id']:r for r in json.loads((S.OUT/'signs.json').read_text())}; src = {r['n']:r for r in json.loads((REF/'sources.json').read_text())}
def uri(im, q=82, fmt='JPEG', **k):
    b = io.BytesIO(); im.save(b, fmt, quality=q, **k); return f'data:image/{fmt.lower()};base64,'+base64.b64encode(b.getvalue()).decode()
def photo(n, box=None, size=620):
    im = Image.open(REF/f'{n:02}.jpg'); w, h = im.size
    if box: im = im.crop((int(box[0]*w),int(box[1]*h),int(box[2]*w),int(box[3]*h)))
    im.thumbnail((size,size)); return uri(im)
def tight(s, im):
    """Crop a straight-on frame to the sign. Same camera sums as neon.gd."""
    can = s['mount']=='canopy'; d = max(s['h']*1.55, s['w']*1.12)+(.8 if can else .3); p = im.height/(2*d*math.tan(math.radians(21)))
    if can: return im.crop((0,int(im.height*.22),im.width,int(im.height*.78)))
    hw, hh = (s['w']/2+.55)*p, (s['h']/2+.3)*p; asp = max(hw/hh, .62); hw = max(hw, hh*asp)
    return im.crop((int(max(0,im.width/2-hw)),int(max(0,im.height/2-hh)),int(min(im.width,im.width/2+hw)),int(min(im.height,im.height/2+hh))))
def frame(s, k): return tight(s, Image.open(FR/f"{s['id']}{k}.jpg"))
def small(im, n=640): im.thumbnail((n,n)); return im
def moving(s):
    f = [small(frame(s, f's{i}'), 620) for i in range(s['steps'])]; b = io.BytesIO(); f[0].save(b,'WEBP',save_all=True,append_images=f[1:],duration=220,loop=0,quality=78)
    return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
def cite(n): r = src[n]; return f'<a href="{r["page"]}">{r["year"]} photo</a> by {r["by"].split(" (")[0].replace("User:","")}, {r["licence"]}'

INFO = {
 'pawn':  ('A bat holding a coin. The Kwok and Coppoolse study found pawnshop neon the most widespread of all.', 'Red or white letters inside a green, yellow or white frame. The border is often a Chinese key pattern, with a yellow ring on top.', 16, (.0,.0,1,1), 'Wan Chai, 2008'),
 'column':('A tall narrow box with the name running down. Mahjong parlours, saunas, dried seafood and guest houses used it.', 'Blue or red box, white-blue or green edge tubes, red or orange letters. A crown or picture may sit on top.', 6, (.25,0,.85,.7), 'Temple Street, 2006'),
 'field': ('A wide board with rows of straight tubes behind the letters. All our examples are restaurants.', 'Blue tubes with a green or blue frame, and orange or pink letters. Many names read right to left.', 25, (.05,.05,1,.85), 'Kwun Tong Road area, 2007'),
 'picture':('The outline of what is sold: glasses, a cow, a fish, a bowl of tea.', 'One or two colours for the outline and another for the name inside or beside it.', 30, (.2,.12,.56,.5), 'Queen’s Road West, 2006'),
 'night': ('Bars and clubs. They used English words, slanted or oval boards, and very tall columns with the floor number.', 'Pink, white and yellow, with green or blue edges.', 0, (.6,.0,1,.72), 'Tsim Sha Tsui, 1971'),
 'front': ('Neon over the whole shopfront: canopies, arcade entrances, game centres. Some had running lights.', 'Rainbow stripes, or one pale colour from edge to edge.', 8, (0,.18,1,.72), 'Temple Street, 2006'),
 'open':  ('No box. Metal letters stand on a steel frame or straight on a wall.', 'Mostly one colour, usually red. By day the painted metal does the work.', 11, (.28,.15,.95,.62), 'Sai Yee Street, 2007'),
 'stack': ('Several boards joined into one large sign, or neighbours sharing one frame.', 'Each part keeps its own colours, so the whole looks busy on purpose.', 28, (.03,0,.95,.52), 'Peking Road, 1987')}

def samples():
    """The five ways to lay a tube in one letter."""
    out = []
    for name, note, kw in (('One tube','for small text',dict(mode='solid',style='hair',metal=None)),('Edge only','follows the outline',dict(mode='outline')),('Edge and inner line','two tubes per side',dict(mode='double',fill=YELLOW)),('Edge and filled','rows of tubes inside',dict(mode='hatch',fill=ORANGE)),('Filled on a field','tubes behind as well',dict(mode='hatch',fill=ORANGE))):
        F = Face(1.5,1.5,ppm=240); F.board(rect(1.5,1.5),'15171f')
        if 'field' in name: F.field(rect(1.36,1.36),'5a9cff',.12,r=.0085)
        F.text('福',0,0,1.15,1.15,RED,**kw); F.save(S.OUT/'textures/sample'); out.append((name,note,uri(Image.open(S.OUT/'textures/sample_glow0.png').resize((300,300)),88)))
    return ''.join(f'<figure><img src="{u}" alt="{n}"><figcaption><b>{n}</b><br>{t}</figcaption></figure>' for n,t,u in out)

def cards(cat):
    h = ''
    for s in (r for r in rows.values() if r['cat']==cat):
        n = s['name']; title = ' + '.join(x for x in (n['zh'] or n['en'], (n.get('second') or {}).get('zh')) if x)
        night = moving(s) if s['steps']>1 else uri(small(frame(s,'n0'))); day = uri(small(frame(s,'d0')), 76); side = Image.open(FR/f"{s['id']}n1.jpg"); w,hh = side.size; side = side.crop((int(w*.12),int(hh*.06),int(w*.95),int(hh*.95)))
        ref = ', '.join(cite(r) for r in s['refs'] if isinstance(r,int))
        if 'kwok' in s['refs']: ref = '<a href="https://journals.uc.edu/index.php/vl/article/download/5938/4802/7615">Kwok and Coppoolse study</a>'
        if 'fish' in s['refs']: ref += '; fish sign described by <a href="https://www.neonsigns.hk/neon-in-visual-culture/the-architecture-of-communication/?lang=en">M+</a>'
        h += f'<figure class="sign" id="{s["id"]}"><img class="n" src="{night}" alt="{title}, night"><img class="d" src="{day}" alt="{title}, day" hidden><img class="s" src="{uri(small(side,560),78)}" alt="{title} from the pavement" hidden><figcaption><b>{s["id"]} · {title}</b><br><small>{n["en"]} · {s["w"]:g} × {s["h"]:g} m</small><p>{s["why"]}</p><small>Based on: {ref}</small></figcaption></figure>'
    return h
fam = ''
for i,(k,en,zh) in enumerate(S.CATS):
    a, c, n, box, cap = INFO[k]
    if k == 'field': cap = 'Seafood restaurant, Kwan Yick Building, 2007'
    fam += f'<section id="{k}"><h3>{i+1}. {en} <span lang="zh-HK">{zh}</span></h3><div class="fam"><figure><img src="{photo(n,box)}" alt="{cap}"><figcaption>{cap}. {cite(n)}</figcaption></figure><div><p>{a}</p><p><b>Colours:</b> {c}</p></div></div><div class="grid3">{cards(k)}</div></section>'
pool = {}
N = Names(77)
for t in TRADES: pool[t] = [[r['zh'], r['en']] for r in (N.make(t, i, i) for i in range(14))]
old = ROOT/'captures/atlas_kit/frames/S07n0.jpg'
before = f'<figure><img src="{uri(small(Image.open(old),620))}" alt="Old kit"><figcaption><b>Before:</b> our earlier kit, one thin tube around each letter</figcaption></figure>' if old.exists() else ''
after = f'<figure><img src="{uri(small(frame(rows["N07"],"n0"),620))}" alt="New kit"><figcaption><b>Now:</b> filled strokes, a field of tubes, a worked border</figcaption></figure>'
street = {k: uri(Image.open(FR/f'street_{k}.jpg'), 86) for k in ('upper','low','day')}
CSS = '''*{box-sizing:border-box}body{margin:0;background:#101319;color:#e9e6de;font:17px/1.6 -apple-system,"PingFang HK",Arial,sans-serif}main{max-width:1320px;margin:auto;padding:28px 22px 90px}h1{font-size:clamp(30px,4.4vw,46px);line-height:1.12;margin:0 0 12px}h2{font-size:28px;margin:64px 0 10px;padding-top:20px;border-top:1px solid #3a4150}h3{font-size:22px;margin:46px 0 12px}h3 span{color:#9aa3b2;font-weight:400;margin-left:8px;font-size:18px}p,li{max-width:74ch}a{color:#ffb35c}small{color:#a9b0bd;font-size:14px}figure{margin:0;background:#191d26;border:1px solid #2a303c}figure img{display:block;width:100%}figure img[hidden]{display:none}figcaption{padding:10px 14px 13px;font-size:15px}figcaption p{margin:6px 0}.answers{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:16px;margin:22px 0}.answers div{background:#191d26;border:1px solid #2a303c;padding:16px 18px}.answers b{display:block;font-size:18px;margin-bottom:4px}.bar{position:sticky;top:0;z-index:4;background:#101319ee;padding:10px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center}button,select{font:inherit;font-size:16px;padding:7px 15px;background:#191d26;color:#e9e6de;border:1px solid #56607a;border-radius:6px;cursor:pointer}button[aria-pressed=true]{background:#ffb35c;color:#14161c;border-color:#ffb35c}button:focus-visible,select:focus-visible{outline:3px solid #6fc3ff}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}.sign img{height:340px;object-fit:contain;background:#0d1120}.day .sign img.d{background:#c5cfd2}.fam{display:grid;grid-template-columns:minmax(0,340px) 1fr;gap:22px;margin-bottom:16px;align-items:start}.fam img{max-height:300px;object-fit:contain;background:#000}.fam p{margin-top:0}.five{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:16px}td,th{text-align:left;vertical-align:top;padding:9px 12px;border-bottom:1px solid #2a303c}#names{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;margin-top:14px;min-height:170px}#names div{background:#191d26;border:1px solid #2a303c;padding:9px 13px}#names b{font-size:21px;display:block}code{background:#232936;padding:2px 6px;border-radius:4px;font-size:15px}pre{background:#191d26;padding:14px;overflow-x:auto}@media(max-width:700px){.fam{grid-template-columns:1fr}}'''
BD='https://www.bd.gov.hk/en/building-works/signboards/'; IH='https://industrialhistoryhk.org/?p=52029'; TAM='https://www.neonsigns.hk/neon-in-visual-culture/the-architecture-of-communication/?lang=en'; FEAT='https://www.neonsigns.hk/lost-and-featured-neon/featured-neon/?lang=en'; KW='https://journals.uc.edu/index.php/vl/article/download/5938/4802/7615'
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hong Kong neon survey and mocks</title><style>{CSS}</style></head><body><main>
<h1>Hong Kong neon before 2010</h1><p>What the signs looked like, who used them, and 24 new signs to review: eight families with three signs each. 24 December 2026.</p>
<figure><img id="street" src="{street['upper']}" alt="Test street with the new neon signs"><figcaption><button data-s="upper" aria-pressed="true">From the upper deck</button> <button data-s="low" aria-pressed="false">From the pavement</button> <button data-s="day" aria-pressed="false">By day</button><p>All the signs are from this set. The buildings, windows and shops are plain stand-ins, and the street is not a real one.</p></figcaption></figure>
<h2>Short answers</h2><div class="answers">
<div><b>Was neon banned in 2010? No.</b>The rules are about signs built without approval, whatever lights them. They still removed much of the neon, because so many old signs hung over roads without approval.</div>
<div><b>Did chain stores avoid neon? Only partly true.</b>Local shops made up most of the variety, but banks, big brands and some chains used neon too. By the 2000s most chains in our photos had flat lit panels.</div>
<div><b>What was our old neon missing?</b>Filled letters. Real signs packed each stroke with rows of tubes, and often put more tubes behind. The new kit draws both.</div></div>
<h2>The 2010 rule</h2><ul><li>On 31 December 2010 a <a href="{BD}signboard-control-system/index.html">simpler approval route</a> for small signs came fully into force.</li><li>On 2 September 2013 a <a href="{BD}signboard-validation-scheme/index.html">checking scheme</a> let owners keep some smaller old signs if a professional inspects them every five years.</li><li>Signs outside these rules can be ordered down. None of the Buildings Department pages we read bans neon.</li><li>Cheaper LED signs and redevelopment also reduced neon, according to the <a href="{KW}">Kwok and Coppoolse study</a>.</li></ul><p>For the game this means a pre-2010 look is a choice of period. Nothing about it is unrealistic for that time.</p>
<h2>Local shops and chains</h2><div class="wrap"><table><tr><th>Supports “mostly local shops”</th><th>Goes against it</th></tr>
<tr><td>Keith Tam writes for M+ that neon signs stood for “<a href="{TAM}">diverse independent, locally owned businesses</a>” that chains were replacing.</td><td><a href="{FEAT}">Tsui Wah</a>, a restaurant chain, spread near-identical neon to its branches. {cite(18)}.</td></tr>
<tr><td>In the <a href="{src[17]['page']}">2007 Portland Street photo</a>, almost all the neon belongs to local names. The KFC sign is a flat lit panel.</td><td>A 1987 neon job for <a href="{IH}">KFC’s fifth branch</a> is on record, as are signs for Hang Seng, Wing Lung and other banks.</td></tr>
<tr><td>In 2009 street photos, chains such as <a href="{src[15]['page']}">Chow Tai Fook</a> and <a href="{src[13]['page']}">Café de Coral</a> show panels, not tubes.</td><td>The largest neon of all was for brands: Sony, Panasonic, Citizen and others, <a href="{IH}">1973 to 1990</a>.</td></tr></table></div>
<p>We found no count of chain signs against local ones, so “mostly local” rests on these accounts and photos.</p><p><b>Suggested rule for the game:</b> street neon goes to local shops with generated names. Chains get lit panels. Leave room for a few big brand signs on rooftops, using our own fictional brands.</p>
<h2>How the tubes were laid</h2><p>The <a href="{TAM}">M+ essay</a> lists these ways to build a letter. Under every tube there is a painted metal letter, so the sign still reads when it is off.</p><div class="five">{samples()}</div><div class="two" style="margin-top:18px">{before}{after}</div>
<h2>Eight families, 24 signs</h2><p>We grouped the signs by what you notice first from the road. One trade can appear in more than one family.</p>
<div class="bar"><button data-v="n" aria-pressed="true">Night</button><button data-v="s" aria-pressed="false">From the pavement</button><button data-v="d" aria-pressed="false">Day, switched off</button></div>{fam}
<h2>Local shop names</h2><p>The generator joins a lucky two-character name to the trade word, as in 福昌 + 大押. It covers {len(TRADES)} trades and gives matching English spelling.</p><p>It throws a name away if it matches our chain list, or if its first two characters begin a real shop name in OpenStreetMap’s Hong Kong data (about 19,000 names).</p>
<select id="trade" aria-label="Trade">{''.join(f'<option value="{t}">{TRADES[t][0][0][1].title()} {TRADES[t][0][0][0]}</option>' for t in TRADES)}</select> <button id="more">Show others</button><div id="names" aria-live="polite"></div>
<p><b>Limit:</b> these names follow a very common pattern, and the map does not list every shop. A real shop could still share one. The final list should be checked against the company register before release.</p>
<h2>What is ours, and what is unsure</h2><ul><li><b>Invented:</b> every name, and the exact layouts. N10 uses tubes where the 1987 sign was a lit panel. N21 is our own variation. The photo behind N19 was taken by day, so its tube colours are a guess. The fish in N11 follows a written description, as we found no photo we could use.</li><li><b>Sizes</b> are estimates from photos, not measurements.</li><li><b>Running lights:</b> sources confirm the canopy lights ran, but not the order. N16 and N18 use our own guess. No source shows that the game centre sign moved.</li><li><b>Tube thickness</b> is a little more than real, so it still shows at bus distance.</li><li><b>Lettering</b> uses Mac system fonts for now. A released game needs fonts we have the right to use.</li><li><b>Coloured light on walls</b> in these pictures uses one lamp per sign. That is too heavy for the game and needs a cheaper method.</li></ul>
<h2>Scripts</h2><pre>tools/city/neon/neon.sh            draw, check and render everything
tools/city/neon/neon.sh N07 N08    redo only these signs
tools/city/neon/shop_names.py --trade pawn --count 10</pre><p>The older 16 signs in <code>tools/city/street_review</code> are unchanged. Nothing here is in the game yet.</p>
<h2>Photo sources</h2><p>Used for reference only. All from Wikimedia Commons.</p><ul>{''.join(f'<li><a href="{r["page"]}">{r["file"].rsplit(".",1)[0]}</a>, {r["year"]}, {r["by"].split(" (")[0].replace("User:","")}, {r["licence"]}</li>' for r in src.values())}</ul>
</main><script>const P={json.dumps(pool,ensure_ascii=False)},ST={json.dumps(street)};const q=s=>[...document.querySelectorAll(s)];
q('[data-v]').forEach(b=>b.onclick=()=>{{const v=b.dataset.v;q('[data-v]').forEach(x=>x.setAttribute('aria-pressed',x==b));document.body.classList.toggle('day',v=='d');q('.sign img').forEach(i=>i.hidden=!i.classList.contains(v))}});
q('[data-s]').forEach(b=>b.onclick=()=>{{q('[data-s]').forEach(x=>x.setAttribute('aria-pressed',x==b));document.getElementById('street').src=ST[b.dataset.s]}});
let at=0;const show=()=>{{const l=P[document.getElementById('trade').value];document.getElementById('names').innerHTML=[0,1,2,3,4,5].map(i=>l[(at+i)%l.length]).map(r=>`<div><b>${{r[0]}}</b>${{r[1]}}</div>`).join('')}};document.getElementById('trade').onchange=()=>{{at=0;show()}};document.getElementById('more').onclick=()=>{{at+=6;show()}};show()</script></body></html>'''
out = ROOT/'docs/NEON_SURVEY.html'; out.write_text(H); print(out, f'{len(H)/1e6:.1f} MB')
