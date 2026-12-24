"""Builds docs/LAYERED_WINDOWS.html: the windows run live in the page, with the same drawing code as the game shader."""
import base64, collections, io, json, sys
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; ROOT = D.parents[2]; sys.path[:0] = [str(D), str(D.parent/'neon')]
import shop_types
from windows import WIN, OUT, names
from page import CSS, uri, table
FR = ROOT/'captures/neon_kit/frames'; REF = ROOT/'docs/research/windows'
src = {r['id']: r for r in json.loads((REF/'sources.json').read_text())}
def webp(f, w=1200, q=80):
    im = Image.open(f); im = im.resize((w, round(w*im.height/im.width)), Image.LANCZOS); b = io.BytesIO(); im.save(b, 'WEBP', quality=q, method=4, exact=True); return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
CROP = {'seafood_a':(0,0,1,1),'seafood_b':(.42,0,1,1),'herbs_b':(.1,.28,.95,.62),'bakery_a':(0,0,1,1),'laundry_a':(0,.02,.47,.8),'clocks_b':(0,0,1,1),'optician_a':(0,0,1,1),'salon_a':(0,0,1,1),'salon_b':(0,.05,.45,1)}
SHOWS = {'seafood_a':'whole salted fish hung in a row at the front, heads wrapped in white paper','seafood_b':'the same, on red string','herbs_b':'red board with gold letters, posters filling the window','bakery_a':'trays stacked at the front, buns in tubs, hand-written yellow notice','laundry_a':'blue board, wrapped bags piled on the counter','clocks_b':'rows of watches on steps, yellow price strips','optician_a':'white board with red letters, shelves of frames behind glass','salon_a':'folding metal grille, one chair, one tube light','salon_b':'red, white and blue poles outside, orange board'}
def cite(k): r = src[k]; return f'<a href="{r["page"]}">{r["date"][:10] or "undated"}</a>, {r["by"]}, {r["licence"]}'
def ref(k):
    im = Image.open(REF/f'{k}.jpg').convert('RGB'); a, b, c, d = CROP[k]; im = im.crop((int(a*im.width), int(b*im.height), int(c*im.width), int(d*im.height)))
    return f'<figure><img src="{uri(im,520,78)}" alt="Real shop"><figcaption>{SHOWS[k][0].upper()+SHOWS[k][1:]}. {cite(k)}</figcaption></figure>'
SAY = {
 'dried_seafood': ['Fish: “I just work here.”','Fish: “Don’t look at me, I’m decorative.”'],
 'herbs': ['Customer: “Add an ounce of meat?” The drawer says “Occupied”. Card: “Cures laziness. Works best on Mondays.”','“This one: two catties three!” The drawer says “On a break”. Card: “Good medicine is bitter. Free plum with every dose.”'],
 'roast': ['Chef: “Seven… eight… why is there one extra?” Goose’s card: “I am also a roast goose.”','Chef: “I hung seven this morning…” Goose’s card: “In disguise. Do not disturb.”'],
 'bakery': ['“Pineapple bun (no pineapple).” “Cat loaf: not for sale.” “Egg tarts, hotter than the weather.”','“Fresh today: cat.” “Egg tarts, hotter than you.”'],
 'laundry': ['“Waiting for my trousers.” Headline: “Trousers missing”. Card: “Lost socks: 143 left feet so far.”','“I only noticed after I washed them…” Headline: “Sock escapes”. Card: “Still not white? Blame the weather.”'],
 'clocks': ['Clock labels: Hong Kong, London, the boss (always one minute to six), the wife, “almost there”, the bus. Card: “Watch for late people: ten minutes fast.”','Labels: Tokyo, New York, home time, “five minutes”, school, midnight snack. Card: “We fix watches, not lives.”'],
 'optician': ['Eye chart: “If you can’t read this, come in for a test”, then in tiny letters “If you can, you’re fine”. Card: “Eye test free. Blinking extra.”','Card: “Buy one eye, get one free.”'],
 'salon': ['Barber: “Sir… have you always had this much hair?” Prices: haircut $60, just a trim $60, too much off: free, ask your wife $80.','Barber: “A trim, or all of it?” Card: “If we ruin it, no refund. It grows back.”']}
nm = names()
def cardhtml(k):
    w = WIN[k]
    return f'''<article class="win" data-k="{k}"><canvas class="bd" width="900" height="162"></canvas><canvas class="gl" width="900" height="504" tabindex="0" aria-label="{w['en']} window. Move the pointer or use the arrow keys to look from the side."></canvas>
<div class="tx"><h3>{w['en']} <span>{w['zh']}</span></h3><p>{w['joke']}</p><p class="say" data-a="{SAY[k][0].replace('"','&quot;')}" data-b="{SAY[k][1].replace('"','&quot;')}">{SAY[k][0]}</p></div></article>'''
TEX = {f'{k}_{v}_{l}': webp(OUT/f'{k}_{v}_{l}.png') for k in WIN for v in (0, 1) for l in ('back','mid','front')}
TEX.update({f'{k}_{v}_board': webp(OUT/f'{k}_{v}_board.png', 900) for k in WIN for v in (0, 1)})
TEX.update({'street_night': uri(Image.open(FR/'mirror_night.jpg'), 1024, 85), 'street_day': uri(Image.open(FR/'mirror_day.jpg'), 1024, 85)})
glsl = (D/'stack.glsl').read_text()
a, b = glsl.index('vec4 cutout('), glsl.index('float level(')
glsl = glsl[:a]+'vec4 cutout(int which, vec2 uv, float blur) {\n\tvec4 t = which == 0 ? textureLod(front_tex, uv, blur) : textureLod(mid_tex, uv, blur);\n\treturn vec4(t.rgb / max(t.a, 0.001), t.a);\n}\n'+glsl[b:]
FS = '''#version 300 es
precision highp float;
uniform sampler2D back_tex, mid_tex, front_tex, street_tex;
uniform vec2 win; uniform vec3 depth, sway, side_col, glass, eye; uniform float now, energy;
in vec2 uv; out vec4 o;
'''+glsl+'''
void main() { vec2 p = uv * win; vec3 dir = normalize(vec3(p - eye.xy, eye.z)); o = vec4(glass_over(window_color(p, dir) * energy, p, dir, vec2(0.0)), 1.0); }'''
JS = '''
const W=4.5,H=2.52,$=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const S={glass:'real',depth:1,v:0,night:1,auto:true};const GL={none:[0,0,1],real:[1,.02,1.3],strong:[1.8,.17,2.2]};
const off=document.createElement('canvas');off.width=900;off.height=504;const g=off.getContext('webgl2',{preserveDrawingBuffer:true,antialias:false});
if(!g)$('#nogl').hidden=false;else{
const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS)){console.error(g.getShaderInfoLog(x));$('#nogl').hidden=false}return x};
const P=g.createProgram();g.attachShader(P,sh(g.VERTEX_SHADER,`#version 300 es
out vec2 uv;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);uv=vec2(q.x*.5+.5,.5-q.y*.5);gl_Position=vec4(q,0,1);}`));
g.attachShader(P,sh(g.FRAGMENT_SHADER,FS));g.linkProgram(P);g.useProgram(P);g.bindVertexArray(g.createVertexArray());
const U=n=>g.getUniformLocation(P,n),u={};['back_tex','mid_tex','front_tex','street_tex','win','depth','sway','side_col','glass','eye','now','energy'].forEach(n=>u[n]=U(n));
['back_tex','mid_tex','front_tex','street_tex'].forEach((n,i)=>g.uniform1i(u[n],i));g.uniform2f(u.win,W,H);
const T={},im={};const load=n=>im[n]||(im[n]=new Promise(r=>{const i=new Image;i.onload=()=>r(i);i.src=TEX[n]}));
const tex=async n=>{if(T[n])return T[n];const i=await load(n);if(T[n])return T[n];const t=g.createTexture();g.bindTexture(g.TEXTURE_2D,t);g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,/_(mid|front)$/.test(n));g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);return T[n]=t};
const hex=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)/255);
const wins=$$('.win').map(el=>({el,k:el.dataset.k,c:el.querySelector('.gl'),b:el.querySelector('.bd'),x:0,y:0,tx:0,ty:0,own:false,vis:false,t:null,key:''}));
const io=new IntersectionObserver(es=>es.forEach(e=>{wins.find(w=>w.c===e.target).vis=e.isIntersecting}),{rootMargin:'120px'});
wins.forEach(w=>{io.observe(w.c);w.c.addEventListener('pointermove',e=>{const r=w.c.getBoundingClientRect();w.own=true;w.tx=((e.clientX-r.left)/r.width-.5)*2;w.ty=((e.clientY-r.top)/r.height-.5)*2});w.c.addEventListener('pointerleave',()=>{w.own=false;w.ty=0});
 w.c.addEventListener('keydown',e=>{const d={ArrowLeft:-.2,ArrowRight:.2}[e.key];if(d){w.own=true;w.tx=Math.max(-1,Math.min(1,w.tx+d));e.preventDefault()}});w.c.addEventListener('blur',()=>w.own=false)});
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;if(still)S.auto=false;
function draw(time){const s=time/1000;
 for(const w of wins){if(!w.vis)continue;const key=w.k+'_'+S.v;
  if(w.key!==key){w.key=key;w.t=null;Promise.all(['back','mid','front'].map(l=>tex(key+'_'+l))).then(t=>{if(w.key===key)w.t=t});load(key+'_board').then(i=>w.b.getContext('2d').drawImage(i,0,0,900,162))}
  const st=T['street_'+(S.night?'night':'day')];if(!w.t||!st)continue;
  if(!w.own)w.tx=S.auto?Math.sin(s*.55+wins.indexOf(w)*.25):0;const e=still?1:.12;w.x+=(w.tx-w.x)*e;w.y+=(w.ty-w.y)*e;
  const I=INFO[w.k];[...w.t,st].forEach((t,i)=>{g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,t)});
  g.uniform3fv(u.depth,I.depth.map(d=>d*Math.max(S.depth,.001)));g.uniform3fv(u.sway,I.sway.map(x=>still?0:x*(S.depth?1:0)));g.uniform3fv(u.side_col,hex(I.side));
  const G=GL[S.glass];g.uniform3f(u.glass,G[0],G[1],G[2]*(S.night?1:.5));g.uniform1f(u.energy,S.night?1:.9);g.uniform3f(u.eye,W/2+w.x*4.2,H*.45+w.y*.9,3.4);g.uniform1f(u.now,s);
  g.viewport(0,0,900,504);g.drawArrays(g.TRIANGLES,0,3);w.c.getContext('2d').drawImage(off,0,0)}
 requestAnimationFrame(draw)}
tex('street_night');tex('street_day');requestAnimationFrame(draw);window.STATE={S,wins};
$$('.bar2 button').forEach(b=>b.onclick=()=>{const[k,v]=[b.dataset.s,b.dataset.v];if(k==='auto')S.auto=v==='1';else S[k]=k==='glass'?v:+v;$$(`.bar2 button[data-s="${k}"]`).forEach(x=>x.setAttribute('aria-pressed',x===b));if(k==='v')$$('.say').forEach(p=>p.textContent=S.v?p.dataset.b:p.dataset.a);if(k==='night')document.body.classList.toggle('day',!S.night)})}
'''
def btn(k, label, opts, on): return f'<div role="group" aria-label="{label}"><span>{label}</span>'+''.join(f'<button data-s="{k}" data-v="{v}" aria-pressed="{"true" if v == on else "false"}">{t}</button>' for v, t in opts)+'</div>'
R = shop_types.report(); T = shop_types.TYPES; census, osm = R['census'], R['osm']
assert not R['census_left'] and not R['osm_left'] and not R['names_left'] and not R['brands_left']
rows = []
groups = collections.OrderedDict()
for k, v in T.items(): groups.setdefault(v['group'], []).append(k)
for gname, ks in groups.items():
    for k in ks: rows.append((f'{T[k]["en"]} {T[k]["zh"]}', gname, census.get(k,0) or '–', osm.get(k,0) or '–', 'Yes' if T[k]['names'] else '–', 'Yes' if k in WIN else '–'))
cover = sum(census.get(k,0) for k in WIN); total = sum(census.values())
info = {k: dict(depth=w['depth'], sway=w['sway'], side=w['side']) for k, w in WIN.items()}
still = lambda f: uri(Image.open(FR/f'{f}.jpg'), 900, 84)
ride = 'data:video/mp4;base64,'+base64.b64encode((OUT/'ride.mp4').read_bytes()).decode()
IDEAS = [
 ('Tricks with depth', [
  ('Find the goose ★','The runaway goose from the roast shop hides in other windows across the city: behind the fish, inside a washing machine, on the barber’s chair. Its “missing” poster hangs in the roast shop. It gives players a reason to look at every shop.'),
  ('The picture that lines up ★','Three boards hold scattered shapes. From one spot on the road they line up into a cat, or the words 歡迎光臨 (“welcome”). Move on and they fall apart again.'),
  ('Only from one side','Going east you see a neat shopkeeper. Going west you see what he hides behind his back.'),
  ('Wrong sizes','A giant egg tart at the front, a tiny baker far behind it with a ladder.')]),
 ('Windows that react', [
  ('The horn ★','Sound the horn near a shop and everyone in its window jumps. The cat falls off the scales. The boards already move separately, so this needs little new work.'),
  ('Bus at the stop','When the bus stops outside, the shopkeeper’s eyes go to it and a card pops up: “Next bus: later.”'),
  ('Weather','Rain brings umbrellas to the front board. A typhoon signal puts tape on the glass and leaves the cat in charge.'),
  ('Closing time','The front board folds down, the lights dim, and only the cat’s eyes are left at the back.')]),
 ('Stories between shops', [
  ('Neighbours at war','Two pharmacies side by side. Each card points at the other: “Cheapest here”, “He is lying”.'),
  ('One cat, five shops','The same cat walks from window to window as you drive past, a little further in each one.'),
  ('A long fish','One eel runs through three windows: head in the seafood shop, tail in the laundry.')]),
 ('Using the glass', [
  ('Steamed glass','Noodle shop windows fog up at night. Someone has drawn a face in the steam.'),
  ('Letters on the glass','Old gold lettering on the glass itself. It gives a fourth layer for almost nothing.'),
  ('A wrong reflection','Now and then the glass shows a bus driven by a cat. Rare enough that players will argue about it.')])]
NEXT = [('Pawn shop','A high counter with only a hand reaching over it. It is pawning the shop’s own sign.'),('Mahjong parlour','Three players and a skeleton still waiting for one tile.'),('Tailor','A mannequin measures the tailor.'),('Goldfish shop','The bags of fish hang at the front. A large cat in a snorkel stands at the back.'),('Money changer','The rate board includes “Mum’s love: no change”.'),('Hong Kong café','A waiter carries a tower of milk tea that leans further on each board.'),('Paper offerings','A paper mansion, a paper car, and a paper bus with our number on it.'),('Property agent','Flat for sale: the picture is the window you are looking at.'),('Toy shop','One toy minibus drives in circles and never lets anyone off.'),('Tea merchant','The tasting never ended. Everyone has fallen asleep on the tea cakes.')]
CSS += '''body{overflow-x:hidden}main{max-width:1380px}.bar2{position:sticky;top:0;z-index:5;background:#101319f2;padding:10px 0;display:flex;flex-wrap:wrap;gap:8px 20px}.bar2 div{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.bar2 span{color:#a9adb5;font-size:14px}.bar2 button{font:inherit;font-size:15px;padding:6px 12px;border:1px solid #59606e;border-radius:6px;background:#1b202a;color:#fff;cursor:pointer}.bar2 button[aria-pressed=true]{background:#f7b45c;color:#1b1206;border-color:#f7b45c}button:focus-visible,canvas:focus-visible{outline:3px solid #fff;outline-offset:2px}
.wins{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:34px 26px;margin-top:14px}.win canvas{display:block;width:100%;height:auto}.gl{border:9px solid #2f3438;cursor:ew-resize;touch-action:pan-y;background:#222}.bd{filter:brightness(1.05)}.day .bd{filter:brightness(.82)}.win h3{margin:12px 0 2px;font-size:21px}.win h3 span{color:#a9adb5;font-weight:400}.win p{margin:4px 0}.say{color:#c3c6cc;font-size:15.5px}
.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.refs{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}.refs img{height:220px;width:100%;object-fit:cover}figure{margin:0}figure img,video{width:100%;display:block}.ideas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 40px}.ideas h3{margin:18px 0 4px}.ideas dt{font-weight:700;margin-top:10px}.ideas dd{margin:0}
@media(max-width:820px){.wins,.three,.ideas{grid-template-columns:minmax(0,1fr)}.bar2{position:static}}'''
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Layered shop windows</title><style>{CSS}</style></head><body><main>
<h1>Layered shop windows</h1><p>Eight playful windows, two versions each, 24 December 2026. Every window is three painted boards standing one behind the other, with space between them. Move your pointer across a window, or drag on a phone, to look at it from the side as the bus passes.</p>
<p id="nogl" hidden><b>The live windows need WebGL 2, which this browser does not offer.</b> The video below shows the same windows.</p>
<section><div class="bar2">{btn('depth','Depth',[('0','Flat'),('1','Normal'),('1.8','Deeper')],'1')}{btn('glass','Glass',[('none','None'),('real','Like real glass'),('strong','Strong')],'real')}{btn('v','Version',[('0','A'),('1','B')],'0')}{btn('night','Light',[('1','Night'),('0','Day')],'1')}{btn('auto','Movement',[('1','On'),('0','Off')],'1')}</div>
<div class="wins">{''.join(cardhtml(k) for k in WIN)}</div></section>
<h2>On the street, from the bus</h2><p>The same windows in the game engine, on our narrow test street, with the lighting the game has now.</p><video controls muted loop playsinline preload="metadata" src="{ride}"></video>
<h2>Does it need glass?</h2><p>Glass is worth keeping, but turned low. The windows are brightly lit, so at night real glass hides almost nothing and shows almost nothing. You mainly notice it from the side. The strong setting looks more like glass, but it washes out the jokes.</p>
<div class="three">{''.join(f'<figure><img src="{still("win_bus_night_"+k)}" alt="{t}"><figcaption><b>{t}.</b> {d}</figcaption></figure>' for k,t,d in (('none','None','Cleanest. Looks like a painted stage.'),('real','Like real glass','My pick. Only the steep angles catch the street.'),('strong','Strong','Clearly glass, but faces and prices fade.')))}</div>
<h2>How it is built</h2><ul><li><b>Still one flat panel per shop.</b> The depth is worked out while drawing, so no hole is cut in the building and no shop interior is modelled.</li><li><b>Cost:</b> COST</li><li><b>More variety from the same art:</b> each board is a separate picture. A new cat, a new card or a new back wall makes a new window without redrawing the rest. Versions A and B already change colours, jokes, goods and often the side things stand on.</li><li><b>Gentle movement:</b> hanging fish, geese and shirts sway a little, each board at its own pace.</li></ul>
<h2>Are all shops sorted by type?</h2><p><b>Every shop we have recorded has a type, but the types did not agree with each other.</b> The {total} shops in the shop record cover only two blocks. The rest of the city has no shop-by-shop record yet. Four lists used four sets of words. For example, “seafood” meant dried seafood in one list and a restaurant in another.</p><p>There is now one list of {len(T)} types, and all four lists map to it. So does every kind of shop on our OpenStreetMap copy of the older map area, {sum(osm.values()):,} places. Another {R['osm_bare']} places there are marked only as “a shop” or as empty. The eight windows here cover {cover} of the {total} recorded shops.</p>
<details><summary>All {len(T)} types</summary>{table(('Type','Group','Shops recorded, two blocks','Places on the map','Makes its own names','Has a window'), rows)}</details>
<h2>More ideas</h2><p>★ marks the three I would try first.</p><div class="ideas">{''.join(f'<div><h3>{t}</h3><dl>'+''.join(f'<dt>{a}</dt><dd>{b}</dd>' for a,b in c)+'</dl></div>' for t,c in IDEAS)}</div>
<h3>Jokes for the next ten shop types</h3>{table(('Shop','Joke'), NEXT)}
<h2>What is ours, and what is unsure</h2><ul><li><b>Invented:</b> all characters, jokes, names and prices, and the idea of painted boards in a window. No photo shows one.</li><li><b>From photos:</b> what each shop sells, how it is hung or stacked, and the board colours.</li><li><b>Medicine drawers:</b> the wall of small drawers is typical of these shops, but the photo below does not show one. I would check it against a photo before this goes further.</li><li><b>Reflections</b> come from one fixed picture of our test street, so passing buses do not show up in the glass.</li><li><b>Narrow shops</b> get a smaller window with the same art. A real set would need art made for narrow fronts.</li><li><b>Fonts</b> are Mac system fonts for now, as on the signs.</li></ul>
<h2>Photo sources</h2><div class="refs">{''.join(ref(k) for k in src)}</div><p>Roast meat shop: <a href="ROASTURL">Wan Chai Road, 1 April 2026</a>, used for the rail, the order of the meats and the steel counter. Real names appear here only as reference.</p>
</main><script>const TEX={json.dumps(TEX)},INFO={json.dumps(info)},FS={json.dumps(FS)};{JS}</script></body></html>'''
import re
roast = re.findall(r'href="(https://commons[^"]+)"', (ROOT/'docs/WINDOW_AND_AD_MOCKS.html').read_text())[0]
cost = json.loads((OUT/'cost.json').read_text())
H = H.replace('ROASTURL', roast).replace('COST</li>', cost['text']+'</li>')
p = ROOT/'docs/LAYERED_WINDOWS.html'; p.write_text(H); print(p, f'{len(H)/1e6:.1f} MB', sum(osm.values()), cover, total)
