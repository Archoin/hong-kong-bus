"""Builds docs/LAYERED_WINDOWS.html: the windows run live in the page, with the same drawing code as the game shader."""
import base64, collections, io, json, sys
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; ROOT = D.parents[2]; sys.path[:0] = [str(D), str(D.parent/'neon')]
import shop_types
from windows import WIN, OUT, VERSIONS, count, names, settings
import need
from ways import WAYS as ALL_WAYS, HIDDEN, CHOSEN
WAYS = {k: x for k, x in ALL_WAYS.items() if k not in HIDDEN and k != CHOSEN}
from page import CSS, uri, table
FR = ROOT/'captures/neon_kit/frames'; REF = ROOT/'docs/research/windows'
src = {r['id']: r for r in json.loads((REF/'sources.json').read_text())}
def webp(f, w=1200, q=80):
    im = Image.open(f); im = im.resize((w, round(w*im.height/im.width)), Image.LANCZOS); b = io.BytesIO(); im.save(b, 'WEBP', quality=q, method=4, exact=True); return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
CROP = {'seafood_a':(0,0,1,1),'seafood_b':(.42,0,1,1),'herbs_b':(.1,.28,.95,.62),'bakery_a':(0,0,1,1),'laundry_a':(0,.02,.47,.8),'clocks_b':(0,0,1,1),'optician_a':(0,0,1,1),'salon_a':(0,0,1,1),'salon_b':(0,.05,.45,1)}
STAFF = {'staff_roast':'roast meat cook, seen through the glass: pale top, grey-brown bib apron, no tall hat','staff_roast_b':'roast meat shop: checked top, long dark apron, blue gloves','staff_bakery':'bakery: tan apron over ordinary clothes','staff_herbs':'medicine shop: ordinary clothes. The wall of small drawers is behind the counter on the left','staff_dried':'dried goods shop: short-sleeved shirt and trousers'}
THINGS = {'ginseng_root':'fresh ginseng: knobbly neck, rings, forked body, many thin roots','ginseng_jar':'Korea: whole roots in tall jars of liquid','ginseng_tray':'Kowloon City: dried American ginseng and notoginseng in glass trays with hand-written cards','squawk_toy':'Sham Shui Po: squawking yellow rubber toys hung in nets outside a shop'}
NEW = {'dim_a':'Dim sum restaurant, 2017: dark wood, framed menu words high on the wall, small orange lanterns','dim_c':'Cheung Chau: bamboo steamers stacked high on a steel trolley','dim_d':'Kowloon Bay: open steamers with shrimp and pork dumplings on a white tablecloth','dim_e':'Sham Shui Po: white board with green letters, people waiting outside','ita_a':'Hollywood Road: pizza with pepperoni, ham and onion rings, seen from above','ita_b':'Lion Rock Road: plain cheese pizza with burnt spots on the crust','ita_c':'Staunton Street at night: a row of wine bottles, white tablecloths, chalkboard outside','jap_a':'Kennedy Town: a toy express train brings the plates along the counter','jap_c':'Central: ribbed pale wood with a pattern of diamonds','jap_d':'Lockhart Road: white paper lanterns with black and red brush writing','bur_a':'Sheung Wan at night: red-brown wall, a grid of small burger pictures, black menu board','bur_b':'Sesame bun, melted cheese and lettuce','bur_c':'Two patties with a fried egg between them','bur_d':'Burger and mixed fries on a wooden board','fx_c':'Cleverly Street: rates in red and yellow on the glass, and a yellow list of currencies','fx_d':'Yee Wo Street: steel counter, glass panes and white cards with red numbers','cl_b':'Nathan Road at night: mannequins in hats and scarves, bags at their feet','cl_c':'Hung Hom: rail of clothes, shoes at the front and yellow hand-written cards','wine_a':'King Kwong Street: three bottles in the window, square and sloping shoulders','wine_b':'Stanley Street: walls of bottles lying on their sides','cli_b':'Bonham Road at night: dental chair behind the glass. Names blurred by us','cli_c':'Queen’s Road East: white reception desk and tooth pictures','gro_a':'Old grocery, as a display: glass jars of sweets and tins stacked in pyramids','gro_c':'Shau Kei Wan: bags of nuts and mushrooms with yellow price cards','gro_d':'The same kind of display, 1960s style: red plastic balls hung from the ceiling','tea_b':'Kowloon: rows of red canisters with cream labels, and a tasting table','tea_c':'Kwun Tong: open sacks of tea with tall green and orange cards','gold_a':'Gold pig pendants for weddings, on black stands','gold_b':'Causeway Bay: gold necklaces and wide bangles on red stands','ant_b':'Upper Lascar Row: three stone officials outside an antique shop','ant_c':'Hollywood Road at night: clocks, lamps, a framed picture and glass cabinets','tank_a':'Des Voeux Road West: live groupers with dark bands in a street-front tank','tank_b':'Des Voeux Road West: a spotted grouper, big jaw and round spots','tank_c':'Des Voeux Road West: brown, spiny king crabs in the tank','noodle_a':'Peel Street: wonton noodle shop with a red board and a price over the door','noodle_b':'Spring Garden Lane: white tiles, a wall fan and hand-written menus on coloured paper','noodle_c':'Spring Garden Lane at night: lit gold board, fans and paper notices inside','cafe_a':'Upper Lascar Row: booths, tiled walls and shelves behind the glass','cafe_b':'Shau Kei Wan: ceiling fan, wall fans, framed calligraphy and menu posters','bar_a':'Lan Kwai Fong at night: open front, stools, chalkboard, lit bottles','bar_b':'Wo On Lane: open front, dark inside, small warm lights','rail':'Triangle Street: roast geese and a slab of pork, hung skin side out','char_siu':'Wan Chai Road: strips of char siu, sticky red-brown and uneven'}
CROP.update({k: (0,0,1,1) for k in (*STAFF, *THINGS, *NEW)})
SHOWS = {**NEW, 'seafood_a':'whole salted fish hung in a row at the front, heads wrapped in white paper','seafood_b':'the same, on red string','herbs_b':'red board with gold letters, posters filling the window','bakery_a':'trays stacked at the front, buns in tubs, hand-written yellow notice','laundry_a':'blue board, wrapped bags piled on the counter','clocks_b':'rows of watches on steps, yellow price strips','optician_a':'white board with red letters, shelves of frames behind glass','salon_a':'folding metal grille, one chair, one tube light','salon_b':'red, white and blue poles outside, orange board', **STAFF, **THINGS}
def cite(k): r = src[k]; return f'<a href="{r["page"]}">{r["date"][:10] or "undated"}</a>, {r["by"]}, {r["licence"]}'
def ref(k):
    im = Image.open(next(p for p in (REF/f'{k}.png', REF/f'{k}.jpg') if p.exists())).convert('RGB'); a, b, c, d = CROP[k]; im = im.crop((int(a*im.width), int(b*im.height), int(c*im.width), int(d*im.height)))
    return f'<figure><img src="{uri(im,520,78)}" alt="Real shop"><figcaption>{SHOWS[k][0].upper()+SHOWS[k][1:]}. {cite(k)}</figcaption></figure>'
SET = settings()
nm = names()
def note(k, name): return f'<div class="fb"><label for="fb_{k}">Your feedback</label><textarea id="fb_{k}" data-n="{name}" rows="3" placeholder="What should change?"></textarea></div>'
LET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
def cardhtml(k):
    w = WIN[k]; th = ''.join(f'<button data-v="{v}" aria-pressed="{"true" if v == 0 else "false"}" aria-label="{w["en"]}, version {LET[v]}"><img src="{thumb(k, v)}" alt="" loading="lazy"><span>{LET[v]}</span></button>' for v in range(count(k)))
    return f'''<article class="win" data-k="{k}"><canvas class="bd" width="900" height="162"></canvas><canvas class="gl" width="900" height="504" tabindex="0" aria-label="{w['en']} window. Move the pointer or use the arrow keys to look from the side."></canvas>
<div class="th" role="group" aria-label="Versions">{th}</div><div class="tx"><h3>{w['en']} <span>{w['zh']}</span>{' <b class="pick">New</b>' if k in NEWK else ''}</h3><p>{w['joke']}</p><p class="say">{SAY[k][0]}</p>{note(k, w['en'])}</div></article>'''
NEWK = ('dimsum','italian','sushi','burger'); SAY = {k: [' '.join(SET[f'{k}_{v}']['said']) for v in range(count(k))] for k in WIN}
def flat_(k, v):
    b = Image.open(OUT/f'{k}_{v}_back.png').convert('RGBA'); [b.alpha_composite(Image.open(OUT/f'{k}_{v}_{l}.png')) for l in ('mid','front')]; return b.convert('RGB')
def thumb(k, v): return uri(flat_(k, v), 190, 68)
# encode the pictures on several cores
from concurrent.futures import ThreadPoolExecutor
_jobs = [(f'{k}_{v}_{l}', 720 if l == 'board' else 900) for k in WIN for v in range(count(k)) for l in ('back','mid','front','board')]
with ThreadPoolExecutor(6) as _p: TEX = dict(zip([n for n, _ in _jobs], _p.map(lambda x: webp(OUT/f'{x[0]}.png', x[1], 66), _jobs)))
for k, x in WAYS.items():
    for l, same in zip(('back','mid','front'), x['same']):
        if l == 'mid' and x['turns']:
            for i in range(x['turns']): TEX[f'{k}_0_mid{i}'] = webp(OUT/f'{k}_{i}_mid.png', 1000, 72)
        else: TEX[f'{k}_0_{l}'] = webp(OUT/((same or f'{k}_0_{l}')+'.png'), 1000, 72)
TEX.update({'street_night': uri(Image.open(OUT/'mirror_night.png'), 1024, 85), 'street_day': uri(Image.open(OUT/'mirror_day.png'), 1024, 85)})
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
(()=>{const q=s=>document.querySelector(s),boxes=[...document.querySelectorAll('.fb textarea')],KEY='windows-feedback-4';let N={},kept=true;
try{N=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){kept=false}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(N))}catch(e){kept=false}},key=b=>b.id+(b.dataset.v?'_'+b.dataset.v:'');
const all=()=>boxes.flatMap(b=>(b.dataset.v?[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']:['']).map(v=>[b.dataset.n+(v?', version '+v:''),N[b.id+(v?'_'+v:'')]])).filter(x=>x[1]&&x[1].trim()).map(x=>'['+x[0]+']\\n'+x[1].trim());
const mark=()=>document.querySelectorAll('.th button').forEach(t=>t.classList.toggle('has',!!N['fb_'+t.closest('.win').dataset.k+'_'+'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[t.dataset.v]]));
const show=()=>{const n=all().length;q('#fbcopy').disabled=!n;q('#fbcopy').textContent='Copy all feedback'+(n?' ('+n+')':'');q('#fbmsg').textContent=n&&!kept?'This viewer cannot keep notes. Copy them before you close the page.':'';q('#fbout').hidden=true;mark()};
window.noteFor=(b,v)=>{b.dataset.v=v;b.previousElementSibling.textContent='Your feedback on version '+v;b.value=N[key(b)]||''};
boxes.forEach(b=>{if(b.closest('.win:not(.way)'))noteFor(b,'A');else b.value=N[key(b)]||'';b.addEventListener('input',()=>{if(b.value.trim())N[key(b)]=b.value;else delete N[key(b)];save();show()})});
q('#fbcopy').onclick=async()=>{const t='Feedback on the shop windows\\n\\n'+all().join('\\n\\n'),o=q('#fbout');let ok=false;try{await navigator.clipboard.writeText(t);ok=true}catch(e){}
if(!ok){o.hidden=false;o.value=t;o.focus();o.select();try{ok=document.execCommand('copy')}catch(e){}if(ok)o.hidden=true}
q('#fbmsg').textContent=ok?'Copied. Paste it into our chat.':'Could not copy by itself. The text is selected: press Cmd+C.'};show()})();
const W=4.5,H=2.52,$=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const S={glass:'real',depth:1.8,night:1,auto:true};const GL={none:[0,0,1],real:[1,.02,1.3],strong:[1.8,.17,2.2]};
const off=document.createElement('canvas');off.width=900;off.height=504;const g=off.getContext('webgl2',{preserveDrawingBuffer:true,antialias:false});
if(!g)$('#nogl').hidden=false;else{
const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS)){console.error(g.getShaderInfoLog(x));$('#nogl').hidden=false}return x};
const P=g.createProgram();g.attachShader(P,sh(g.VERTEX_SHADER,`#version 300 es
out vec2 uv;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);uv=vec2(q.x*.5+.5,.5-q.y*.5);gl_Position=vec4(q,0,1);}`));
g.attachShader(P,sh(g.FRAGMENT_SHADER,FS));g.linkProgram(P);g.useProgram(P);g.bindVertexArray(g.createVertexArray());
const U=n=>g.getUniformLocation(P,n),u={};['back_tex','mid_tex','front_tex','street_tex','win','depth','sway','side_col','glass','eye','now','energy'].forEach(n=>u[n]=U(n));
['back_tex','mid_tex','front_tex','street_tex'].forEach((n,i)=>g.uniform1i(u[n],i));g.uniform2f(u.win,W,H);
const T={},im={};const load=n=>im[n]||(im[n]=new Promise(r=>{const i=new Image;i.onload=()=>r(i);i.src=TEX[n][0]==='@'?TEX[TEX[n].slice(1)]:TEX[n]}));
const tex=async n=>{if(T[n])return T[n];const i=await load(n);if(T[n])return T[n];const t=g.createTexture();g.bindTexture(g.TEXTURE_2D,t);g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,/_(mid\\d?|front)$/.test(n));g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);return T[n]=t};
const hex=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)/255);
const wins=$$('.win').map(el=>({el,k:el.dataset.k,c:el.querySelector('.gl'),b:el.querySelector('.bd'),v:0,x:0,y:0,tx:0,ty:0,own:false,vis:false,t:null,key:''}));
const io=new IntersectionObserver(es=>es.forEach(e=>{wins.find(w=>w.c===e.target).vis=e.isIntersecting}),{rootMargin:'120px'});
wins.forEach(w=>{io.observe(w.c);w.c.addEventListener('pointermove',e=>{const r=w.c.getBoundingClientRect();w.own=true;w.tx=((e.clientX-r.left)/r.width-.5)*2;w.ty=((e.clientY-r.top)/r.height-.5)*2});w.c.addEventListener('pointerleave',()=>{w.own=false;w.ty=0});
 w.c.addEventListener('keydown',e=>{const d={ArrowLeft:-.2,ArrowRight:.2}[e.key];if(d){w.own=true;w.tx=Math.max(-1,Math.min(1,w.tx+d));e.preventDefault()}});w.c.addEventListener('blur',()=>w.own=false)});
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;if(still)S.auto=false;
function draw(time){const s=time/1000;
 for(const w of wins){if(!w.vis)continue;const key=w.k+'_'+w.v;
  if(w.key!==key){w.key=key;w.t=null;const n=INFO[w.k].turns||0;Promise.all([tex(key+'_back'),n?null:tex(key+'_mid'),tex(key+'_front'),...[...Array(n).keys()].map(i=>tex(key+'_mid'+i))]).then(t=>{if(w.key===key)w.t=t});if(w.b)load(key+'_board').then(i=>w.b.getContext('2d').drawImage(i,0,0,900,162))}
  const st=T['street_'+(S.night?'night':'day')];if(!w.t||!st)continue;
  if(!w.own)w.tx=S.auto?Math.sin(s*.55+wins.indexOf(w)*.25):0;const e=still?1:.12;w.x+=(w.tx-w.x)*e;w.y+=(w.ty-w.y)*e;
  const I=INFO[w.k];const mid=I.turns?w.t[3+Math.max(0,Math.min(I.turns-1,Math.round((w.x*.92+1)/2*(I.turns-1))))]:w.t[1];[w.t[0],mid,w.t[2],st].forEach((t,i)=>{g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,t)});
  g.uniform3fv(u.depth,I.depth.map(d=>d*Math.max(S.depth,.001)));g.uniform3fv(u.sway,I.sway.map(x=>still?0:x*(S.depth?1:0)));g.uniform3fv(u.side_col,hex(I.side));
  const G=GL[S.glass];g.uniform3f(u.glass,G[0],G[1],G[2]*(S.night?1:.5));g.uniform1f(u.energy,S.night?1:.9);g.uniform3f(u.eye,W/2+w.x*4.2,H*.45+w.y*.9,3.4);g.uniform1f(u.now,s);
  g.viewport(0,0,900,504);g.drawArrays(g.TRIANGLES,0,3);w.c.getContext('2d').drawImage(off,0,0)}
 requestAnimationFrame(draw)}
const pickv=(w,v)=>{if(!w.b)return;w.v=v;w.el.querySelectorAll('.th button').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.v===v));w.el.querySelector('.say').textContent=SAYS[w.k][v];noteFor(w.el.querySelector('textarea'),'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[v])};
wins.forEach(w=>w.el.querySelectorAll('.th button').forEach(b=>b.onclick=()=>pickv(w,+b.dataset.v)));
tex('street_night');tex('street_day');requestAnimationFrame(draw);window.STATE={S,wins};
$$('.bar2 button').forEach(b=>b.onclick=()=>{const[k,v]=[b.dataset.s,b.dataset.v];if(k==='v'){wins.forEach(w=>pickv(w,+v))}else if(k==='auto')S.auto=v==='1';else S[k]=k==='glass'?v:+v;$$(`.bar2 button[data-s="${k}"]`).forEach(x=>x.setAttribute('aria-pressed',x===b));if(k==='night')document.body.classList.toggle('day',!S.night)})}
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
info.update({k: dict(depth=x['depth'], sway=x['sway'], side=x['side'], turns=x['turns']) for k, x in WAYS.items()})
def wayhtml(k):
    x = WAYS[k]; return f'''<article class="win way" data-k="{k}"><canvas class="gl" width="900" height="504" tabindex="0" aria-label="{x['name']}. Move the pointer or use the arrow keys to look from the side."></canvas><div class="tx"><h3>{x['name']}{' <b class="pick">Chosen</b>' if k == CHOSEN else ''}</h3><p>{x['text']}</p>{note(k, 'Extra: '+x['name'])}</div></article>'''
FOLK = [
 ('How they are drawn', [
  ('Regulars ★','The people in the windows are the same kinds who wait at our stops. You drop off the auntie with the perm, and later she is in the barber’s chair.'),
  ('Three sizes on three boards','Grandfather, father and son: the same person in three sizes, one on each board, like nesting dolls.'),
  ('Only the back of the head','A customer stands on the front board with their back to you. You see what they see.'),
  ('Hair as the joke','At the barber the heads are all the same, and the wall shows fifteen haircuts to choose from. They are the fifteen we already have.')]),
 ('How they move', [
  ('They hop too ★','Window people hop on the spot, like the ones on the street. Everyone lands together when the bus goes over a bump.'),
  ('A head that rolls','The horn makes a head fall off its body and roll along the counter. A moment later it hops back on.'),
  ('Peeking','Only the hair shows above the counter. As the bus passes, the head comes up to look.')]),
 ('What the depth can do', [
  ('A board with a hole for your face','A painted body with a hole at the front. The cat has its head through it.')])]
still = lambda f: uri(Image.open(FR/f'{f}.jpg'), 900, 84)
ride = 'data:video/mp4;base64,'+base64.b64encode((OUT/'ride.mp4').read_bytes()).decode()
IDEAS = [
 ('Tricks with depth', [
  ('Find the duck ★','The squawking rubber duck from the roast shop hides in other windows across the city: behind the fish, inside a washing machine, on the barber’s chair. Its “missing” poster hangs in the roast shop. It gives players a reason to look at every shop.'),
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
ORDER = ['restaurant','bar','cafe','dried_seafood','noodle','herbs','exchange','fashion','wine','clinic','bakery','grocery','tea','jewellery','antiques','laundry','salon','clocks','roast','optician']
Q = need.table(); assert json.loads(need.OUT.read_text()) == json.loads(json.dumps(Q)), 'window_need.json is stale: run need.py'
QT = sum(x['windows'] for x in Q['rows'].values()); share = lambda ks: round(100*sum(Q['rows'][k]['windows'] for k in ks)/QT); OLD = [k for k in WIN if k not in NEWK]
versions_for = lambda k: sum(count(x) for x in MIX) if k == 'restaurant' else count(k)
MIX = need.RESTAURANTS; wins_of = lambda k: Q['rows']['restaurant']['windows']*MIX[k] if k in MIX else Q['rows'][k]['windows']
for k in WIN: assert wins_of(k)/count(k) <= need.JOKE_REPEATS+1, (k, 'too few versions')
top = max(Q['rows'][k]['windows'] for k in ORDER)
NEED = '<div class="need" role="table" aria-label="Window types needed">'+'<div role="row" class="hd"><span role="columnheader">Shop type</span><span role="columnheader">Windows in the city, estimated</span><span role="columnheader">Versions</span><span role="columnheader">Drawn</span></div>'+''.join(f'<div role="row"><span role="cell">{shop_types.TYPES[k]["en"] if k != "restaurant" else "Restaurant"}</span><span role="cell" class="br"><i style="width:{max(.6,100*Q["rows"][k]["windows"]/top):.1f}%" class="{"d" if k in WIN else "t"}"></i><b>{Q["rows"][k]["windows"]}</b></span><span role="cell">{versions_for(k)}</span><span role="cell">{"Yes"}</span></div>'+(''.join(f'<div role="row" class="sub"><span role="cell">{WIN[x]["en"]}</span><span role="cell" class="br"><i style="width:{100*wins_of(x)/top:.1f}%" class="d"></i><b>{wins_of(x):.0f}</b></span><span role="cell">{count(x)}</span><span role="cell">{"New" if x in NEWK else "Yes"}</span></div>' for x in MIX) if k == 'restaurant' else '') for k in ORDER)+'</div>'
VTOTAL = sum(versions_for(k) for k in ORDER)
CSS += '''.th{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin-top:8px}.th button{position:relative;padding:0;border:2px solid #3a404c;border-radius:6px;overflow:hidden;background:none;cursor:pointer}.th button[aria-pressed=true]{border-color:#f7b45c}.th button:focus-visible{outline:3px solid #fff}.th img{display:block;width:100%}.th span{position:absolute;left:0;bottom:0;background:#101319;color:#fff;font-size:14px;font-weight:700;padding:1px 7px;border-radius:0 5px 0 0}.th .has span{background:#f7b45c;color:#1b1206}.need{display:grid;gap:3px;max-width:900px;margin:14px 0}.need>div{display:grid;grid-template-columns:190px minmax(0,1fr) 76px 90px;gap:14px;align-items:center;font-size:16px}.need .hd{color:#a9adb5;font-size:14px}.need .sub{color:#c3c6cc}.need .sub>span:first-child{padding-left:18px}.need .sub i.d{opacity:.6}.br{display:flex;align-items:center;gap:8px}.br i{display:block;height:16px;border-radius:0 4px 4px 0;flex:none;max-width:calc(100% - 48px)}.br i.d{background:#f7b45c}.br i.t{background:#6b7280}.br b{font-weight:600}@media(max-width:820px){.need>div{grid-template-columns:104px minmax(0,1fr) 52px 58px;gap:8px;font-size:14px}.need .hd{font-size:12px}}
.fb{margin-top:10px}.fb label{display:block;font-size:14px;color:#a9adb5;margin-bottom:4px}.fb textarea,#fbout{box-sizing:border-box;width:100%;font:inherit;font-size:16px;color:#fff;background:#1b202a;border:1px solid #59606e;border-radius:6px;padding:8px 10px;resize:vertical}main{padding-bottom:110px}#fbbar{position:fixed;right:16px;bottom:16px;z-index:9;max-width:min(420px,calc(100vw - 32px));text-align:right}#fbbar p{margin:0 0 6px;background:#101319;font-size:15px}#fbcopy{font:inherit;font-size:16px;font-weight:700;padding:10px 16px;border:0;border-radius:8px;background:#f7b45c;color:#1b1206;cursor:pointer;box-shadow:0 2px 12px #000a}#fbcopy:disabled{background:#3a404c;color:#c3c6cc;cursor:default}textarea:focus-visible{outline:3px solid #fff;outline-offset:1px}
body{overflow-x:hidden}main{max-width:1380px}.bar2{position:sticky;top:0;z-index:5;background:#101319f2;padding:10px 0;display:flex;flex-wrap:wrap;gap:8px 20px}.bar2 div{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.bar2 span{color:#a9adb5;font-size:14px}.bar2 button{font:inherit;font-size:15px;padding:6px 12px;border:1px solid #59606e;border-radius:6px;background:#1b202a;color:#fff;cursor:pointer}.bar2 button[aria-pressed=true]{background:#f7b45c;color:#1b1206;border-color:#f7b45c}button:focus-visible,canvas:focus-visible{outline:3px solid #fff;outline-offset:2px}
.wins{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:34px 26px;margin-top:14px}.win canvas{display:block;width:100%;height:auto}.gl{border:9px solid #2f3438;cursor:ew-resize;touch-action:pan-y;background:#222}.bd{filter:brightness(1.05)}.day .bd{filter:brightness(.82)}.win h3{margin:12px 0 2px;font-size:21px}.win h3 span{color:#a9adb5;font-weight:400}.win p{margin:4px 0}.say{color:#c3c6cc;font-size:15.5px}
.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.refs{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}.refs img{height:220px;width:100%;object-fit:cover}figure{margin:0}figure img,video{width:100%;display:block}.ideas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 40px}.ideas h3{margin:18px 0 4px}.ideas dt{font-weight:700;margin-top:10px}.ideas dd{margin:0}
.ba{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 26px}.pick{font-size:14px;background:#f7b45c;color:#1b1206;border-radius:5px;padding:3px 8px;margin-left:6px;white-space:nowrap}.ideas h4{margin:18px 0 4px;font-size:18px}
@media(max-width:820px){.wins,.three,.ideas,.ba{grid-template-columns:minmax(0,1fr)}.bar2{position:static}}'''
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Layered shop windows</title><style>{CSS}</style></head><body><main>
<h1>Layered shop windows</h1><p>Twenty-four windows, {VTOTAL} versions in all, updated 25 December 2026. Every version comes from the same drawing with different random settings. Pick one from the small pictures under each window. Move your pointer across a window, or drag on a phone, to look at it from the side.</p><p>Each version has its own feedback box. Your notes are kept in this browser. When you are done, press “Copy all feedback” at the bottom right and paste it into our chat.</p>
<h2>Four new restaurants</h2><p>Dim sum, Italian, sushi and burger windows now stand next to the seafood one. They come first below. Seafood goes from 22 versions to 6, and the six are the ones you saw first.</p><p>The split between the five is my proposal. On the map between Sai Ying Pun and Central, about 20 of 264 restaurants are marked as Japanese, 18 as Chinese, 15 as Italian and 3 as burger places. For 122 the map does not say.</p>
<h2>How many windows of each type</h2><p>The {len(ORDER)} shop types below cover about {share(ORDER)}% of the shop windows in the city. These are estimates.</p>
{NEED}
<p>The other shops are rare, with at most about 18 of each type in the whole city. They can share one general window, or get their own later. Banks, supermarkets, convenience stores, fast food chains and hotels keep a realistic front.</p>
<p><b>How many versions:</b> six for most types and more for restaurants and bars, {VTOTAL} in all. At most about 25 shops in the whole city share the same version. Every shop could have its own, but each one takes about 5.7 MB of graphics memory.</p>
<details><summary>How I counted</summary><p>We have a shop-by-shop record for only two blocks, so these are estimates. The city has about {Q["metres"]/1000:.0f} km of building fronts along its streets. The two recorded blocks have {Q["per_100m"]:.0f} shops per 100 m. Quieter streets have fewer, so I took {need.DENSITY:.0%} of that, which is a guess. It gives about {Q["total"]:,} shops. The mix of types comes from {Q["osm"]} ground-floor places on OpenStreetMap between Sai Ying Pun and Central, plus the two recorded blocks for the dried goods streets. The map lists restaurants and bars more carefully than small shops, so those two are probably a little too high. Antiques got a place in the list because Hollywood Road is in the video.</p></details>
<p id="nogl" hidden><b>The live windows need WebGL 2, which this browser does not offer.</b> The video below shows the same windows.</p>
<section><div class="bar2">{btn('depth','Depth',[('0','Flat'),('1','Normal'),('1.8','Deeper')],'1.8')}{btn('glass','Glass',[('none','None'),('real','Like real glass'),('strong','Strong')],'real')}{btn('v','All shops',[(str(v),LET[v]) for v in range(VERSIONS)],'0')}{btn('night','Light',[('1','Night'),('0','Day')],'1')}{btn('auto','Movement',[('1','On'),('0','Off')],'1')}</div>
<div class="wins">{''.join(cardhtml(k) for k in sorted(WIN, key=lambda k: k not in NEWK))}</div></section>
<h2>What changes from version to version</h2><p>Each shop gets a number, and the number decides everything below. The same number always gives the same window. Neighbouring numbers never share a joke. People are picked like the passengers: the same hairstyles, hair colours and skin tones, in the same shares.</p>
<details><summary>All settings, shop by shop</summary>{table(('Shop','Random settings','What they are'), [(WIN[k]['en'], len(set(SET[k+'_0']['used'])), ', '.join(SET[k+'_0']['used'])) for k in WIN])}</details>
<h2>Two extras for single shops</h2><p>You have not decided on these yet. The buttons above work here too.</p><div class="wins">{''.join(wayhtml(k) for k in WAYS)}</div>
<h3>More ideas for the people</h3><p>★ marks the two I would try first.</p><div class="ideas">{''.join(f'<div><h4>{t}</h4><dl>'+''.join(f'<dt>{a}</dt><dd>{b}</dd>' for a,b in c)+'</dl></div>' for t,c in FOLK)}</div>
<h3>Anything else?</h3>{note('general', 'General')}
<h2>On the street, from the bus</h2><p>The same windows in the game engine, on our narrow test street, with the lighting the game has now. The bus now passes the side with the eight shops from last time and the four new restaurants.</p><video controls muted loop playsinline preload="metadata" src="{ride}"></video>
<h2>Does it need glass?</h2><p>Glass is worth keeping, but turned low. The windows are brightly lit, so at night real glass hides almost nothing and shows almost nothing. You mainly notice it from the side. The strong setting looks more like glass, but it washes out the jokes.</p>
<div class="three">{''.join(f'<figure><img src="{still("win_bus_night_"+k)}" alt="{t}"><figcaption><b>{t}.</b> {d}</figcaption></figure>' for k,t,d in (('none','None','Cleanest. Looks like a painted stage.'),('real','Like real glass','My pick. Only the steep angles catch the street.'),('strong','Strong','Clearly glass, but faces and prices fade.')))}</div>
<h2>How it is built</h2><ul><li><b>Still one flat panel per shop.</b> The depth is worked out while drawing, so no hole is cut in the building and no shop interior is modelled.</li><li><b>Cost:</b> COST</li><li><b>More variety from the same art:</b> each board is a separate picture. A new cat, a new card or a new back wall makes a new window without redrawing the rest. The drawing script does this by itself now, for any number of versions.</li><li><b>Gentle movement:</b> hanging fish, geese and shirts sway a little, each board at its own pace.</li></ul>
<h2>Are all shops sorted by type?</h2><p><b>Every shop we have recorded has a type, but the types did not agree with each other.</b> The {total} shops in the shop record cover only two blocks. The rest of the city has no shop-by-shop record yet. Four lists used four sets of words. For example, “seafood” meant dried seafood in one list and a restaurant in another.</p><p>There is now one list of {len(T)} types, and all four lists map to it. So does every kind of shop on our OpenStreetMap copy of the older map area, {sum(osm.values()):,} places. Another {R['osm_bare']} places there are marked only as “a shop” or as empty. The windows here cover {cover} of the {total} recorded shops.</p>
<details><summary>All {len(T)} types</summary>{table(('Type','Group','Shops recorded, two blocks','Places on the map','Makes its own names','Has a window'), rows)}</details>
<h2>More ideas</h2><p>★ marks the three I would try first.</p><div class="ideas">{''.join(f'<div><h3>{t}</h3><dl>'+''.join(f'<dt>{a}</dt><dd>{b}</dd>' for a,b in c)+'</dl></div>' for t,c in IDEAS)}</div>
<h2>What is ours, and what is unsure</h2><ul><li><b>Invented:</b> all characters, jokes, names and prices, and the idea of painted boards in a window. No photo shows one.</li><li><b>From photos:</b> what each shop sells, how it is hung or stacked, and the board colours.</li><li><b>Medicine drawers:</b> now confirmed. A photo from Stanley Street, Central, shows a wall of small dark wooden drawers. Ours are lighter and carry large names, which is our choice.</li><li><b>Staff clothes:</b> photos cover the roast meat, bakery, medicine and dried goods shops. I found none that clearly shows staff at a barber’s, a watch repairer’s, a laundry or behind a bar. One barber shop photo has somebody by the chair in an ordinary shirt, perhaps the barber. The white top and the magnifier are guesses.</li><li><b>Ginseng:</b> the root follows photos of fresh ones. Whole roots in tall jars of liquid are from a photo taken in Korea. The two Hong Kong photos show dried pieces in flat trays, so the big jar is our choice.</li><li><b>Restaurant:</b> the two kinds of grouper and the king crabs follow tanks on Des Voeux Road West. The red fish and the silver fish are not from a photo. A tank as wide as the whole window is our choice.</li><li><b>Restaurants:</b> hot pot, Thai, Indian, Western and other kinds have no window of their own yet.</li><li><b>Dim sum:</b> the stacked steamers, menu words on the wall and lanterns follow photos. The cat in the basket is ours, of course.</li><li><b>Italian:</b> the bricks, bottles, tablecloth and pizza toppings follow photos. I found no Hong Kong photo of a brick pizza oven, so the oven is a guess.</li><li><b>Sushi:</b> the toy express follows a photo of one in Kennedy Town. Ours has other colours and a cat on board.</li><li><b>Burger:</b> the wall, the picture grid and the black menu follow a shop in Sheung Wan. The height of the burger does not.</li><li><b>Antique shop:</b> an earlier list said clay warriors. The photos from Upper Lascar Row show stone officials with tall hats, so I drew those.</li><li><b>Grocer:</b> two of the photos show a shop display that looks like a museum room, so the jars and stacked tins are from an older time. I did not find a clear photo of a present-day one. The bags with yellow price cards are from Shau Kei Wan in 2024.</li><li><b>Clinic:</b> the photos show dental clinics. The queue number, the row of chairs and the nurse’s uniform are our own.</li><li><b>Jeweller:</b> the gold pigs, stands and bangles follow photos. The guards’ caps are invented.</li><li><b>Exchange rates</b> are made up. They are only close to real ones.</li><li><b>Bar and café:</b> real Hong Kong bars and many cafés are open to the street, with no big window. Ours have glass so that the joke works.</li><li><b>Rubber duck:</b> the yellow body, red band and red feet follow the squawking toys sold in Sham Shui Po. Those are chickens. The wide bill is ours.</li><li><b>Reflections</b> come from one fixed picture of our test street, so passing buses do not show up in the glass.</li><li><b>Narrow shops</b> get a smaller window with the same art. A real set would need art made for narrow fronts.</li><li><b>Fonts</b> are Mac system fonts for now, as on the signs.</li></ul>
<h2>Photo sources</h2><div class="refs">{''.join(ref(k) for k in src)}</div><p>Roast meat shop: <a href="ROASTURL">Wan Chai Road, 1 April 2026</a>, used for the rail, the order of the meats and the steel counter. Real names appear here only as reference. Faces are blurred by us.</p>
</main><div id="fbbar"><textarea id="fbout" readonly hidden rows="8" aria-label="All feedback"></textarea><p id="fbmsg" role="status"></p><button id="fbcopy" disabled>Copy all feedback</button></div><script>const TEX={json.dumps(TEX)},SAYS={json.dumps(SAY, ensure_ascii=False)},INFO={json.dumps(info)},FS={json.dumps(FS)};{JS}</script></body></html>'''
import re
roast = re.findall(r'href="(https://commons[^"]+)"', (ROOT/'docs/WINDOW_AND_AD_MOCKS.html').read_text())[0]
cost = json.loads((OUT/'cost.json').read_text())
H = H.replace('ROASTURL', roast).replace('COST</li>', cost['text']+'</li>')
p = ROOT/'docs/LAYERED_WINDOWS.html'; p.write_text(H); print(p, f'{len(H)/1e6:.1f} MB', sum(osm.values()), cover, total)
