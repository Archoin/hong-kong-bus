"""Writes docs/SHOP_ROOMS.html: one room behind several openings, to walk past and look into. Run rooms.py, rooms.py --sheet and block.gd (block_1_3_rooms, rooms day and rooms night) first."""
import base64, html, io, json, math, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import rooms as M, stores as S
from windows import OUT, ROOT, WIN, DEEP
D = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT/'tools/city/neon'))
from page import CSS
B = 'block_1_3'; SHOT = S.OUT/'shots'; ALL = json.loads((S.OUT/f'{B}_rooms.json').read_text())['stores']; new = [t for t in ALL if t.get('room')]
def uri(im, w, q=74):
    im = im if im.mode == 'RGBA' else im.convert('RGB'); im = im.resize((w, round(w*im.height/im.width)), Image.LANCZOS) if w < im.width else im; f = io.BytesIO(); im.save(f, 'WEBP', quality=q, method=4, exact=True); return 'data:image/webp;base64,'+base64.b64encode(f.getvalue()).decode()
SHOPS, need = [], {}
# the same three openings for every design: a street window, a shop front, and a front one step lower
PLACES = [(False,-.04,.89,1.28,2.12),(True,1.63,0,2.34,2.97),(True,4.33,-.22,1.54,2.52)]; box = M.Box(M.TEST)
for k in WIN:
    w = WIN[k]; t = next(t for t in ALL if t['design'] == k); st = M.stage(k, 0, box); trade = t['zh']
    d = dict(k=k, en=w['en'], bg=t['bg'], fg=t['fg'], side=w['side'], sway=w['sway'], room=[box.w,box.hh], x0=box.x0, y1=box.y1, depth=[round(v*DEEP,3) for v in w['depth']], pic=k, said=st.said[3], places=[])
    for l in ('back','mid','front'): need[f'{k}_{l}'] = (f'stores/test_{k}_{l}', 1500)
    for (f,x,y,pw,h), g in zip(PLACES, M.TEST): d['places'].append(dict(front=f, x=x, y=y, w=pw, h=h, glass=[g.x,g.y,g.w,g.h]))
    SHOPS.append(d)
with ThreadPoolExecutor(6) as p:
    TEX = dict(zip(need, p.map(lambda v: uri(Image.open(OUT/f'{v[0]}.png'), v[1], 72), need.values())))
    n = [f"{t['id']}_{w}" for t in new for w in ('day','night')]; PIC = dict(zip(n, p.map(lambda x: uri(Image.open(SHOT/f'{x}.png'), 900, 70), n)))
TEX.update({f'street_{t}': uri(Image.open(OUT/f'mirror_{t}.png').convert('RGB'), 1024, 80) for t in ('night','day')})
glsl = (D/'stack.glsl').read_text(); a, b = glsl.index('vec4 cutout('), glsl.index('float level(')
glsl = glsl[:a]+'vec4 cutout(int which, vec2 uv, float blur) {\n\tvec4 t = which == 0 ? textureLod(front_tex, uv, blur) : textureLod(mid_tex, uv, blur);\n\treturn vec4(t.rgb / max(t.a, 0.001), t.a);\n}\n'+glsl[b:]
FS = '#version 300 es\nprecision highp float;\nuniform sampler2D back_tex, mid_tex, front_tex, street_tex;\nuniform vec2 win; uniform vec4 part; uniform vec3 depth, sway, side_col, glass, eye; uniform float now, energy;\nin vec2 uv; out vec4 o;\n'+glsl+'\nvoid main() { vec2 p = (part.xy + uv * part.zw) * win; vec3 dir = normalize(vec3(p - eye.xy, eye.z)); o = vec4(glass_over(window_color(p, dir) * energy, p, dir, vec2(0.0)), 1.0); }'
CC = 'https://commons.wikimedia.org/wiki/File:'; own = {r['id']: r for r in json.loads((ROOT/'docs/research/windows/sources.json').read_text())}
s5 = next(x for x in json.loads((ROOT/'captures/parametric/refs_soho189/sources.json').read_text()) if x['file'] == 's5.jpg')
REFS = [('72 Peel Street, Central', CC+'HK_Central_%E4%B8%AD%E7%92%B0_%E5%8D%91%E5%88%A9%E8%A1%97_72_Peel_Street_Green_Lantern_shop_Nov-2010.jpg','11 Nov 2010, Eplsoim, CC BY-SA 3.0','One shop behind a front on the landing and a higher window above the steps.'),
 ('189 Queen’s Road West, Sai Ying Pun', s5['url'], f"{s5['date'][:10]}, {html.escape(s5['by'])}, {s5['lic']}",'One supermarket behind several bays. The shelves show through one bay; a poster covers another.')]
for k, n, x in (('noodle_a','Noodle shop, Peel Street','The look of a noodle shop on this street.'),('bakery_a','Bakery, Connaught Road West','Trays and buns stacked in the window.'),('jap_a','Sushi restaurant, Kennedy Town','A toy express brings the plates along the counter.')): r = own[k]; REFS.append((n, r['page'], f"{r['date'][:10] or 'undated'}, {html.escape(r['by'])}, {r['licence']}", x))
OPEN = '<li>From a sharp angle, the edge of an opening can hide part of a speech bubble, as a real window would.</li><li>The shops still have no entrance.</li><li>Eight openings are partly hidden by street objects.</li><li>The {n} rooms on this one block need about {mb} MB of graphics memory. That has to come down before every block can have them.</li><li>These rooms are only in the trial, not in the game.</li>'
def btn(k, label, opts, on): return f'<div role="group" aria-label="{label}"><span>{label}</span>'+''.join(f'<button data-s="{k}" data-v="{v}" aria-pressed="{"true" if v == on else "false"}">{t}</button>' for v, t in opts)+'</div>'
CSS += '''main{max-width:1320px}.bar2{position:sticky;top:0;z-index:4;background:#0f1218;padding:10px 0;display:flex;flex-wrap:wrap;gap:10px 24px}.bar2>div{display:flex;flex-wrap:wrap;gap:6px;align-items:center}.bar2 span{margin-right:4px}
.shop{margin:26px 0 44px}.shop h3{margin:0 0 4px}.shop p{margin:0 0 10px}.wall{position:relative;border-radius:10px;overflow:hidden;touch-action:pan-y;background:#33302d}.wall:focus-visible{outline:3px solid #f7b45c}.wall canvas,.wall svg{display:block;width:100%}.wall svg{position:absolute;inset:0;height:100%;transition:opacity .25s}.wall.thin svg .solid{opacity:.34}.solid{transition:opacity .25s}
.pick{display:flex;flex-wrap:wrap;gap:6px}.pics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px;margin-top:12px}.pics figure{margin:0;padding:0;border:0;background:none}.pics img{width:100%;display:block;border-radius:8px}.pics figcaption{padding:6px 2px;font-size:15px}table{min-width:0;width:100%}td{vertical-align:top}.say{color:#c3c8d2}'''
JS = r'''
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)],S={mode:'rooms',wall:'solid',when:'night',pick:'laundry'};
const load=n=>new Promise(r=>{const i=new Image;i.onload=()=>r(i);i.src=TEX[n]}),still=matchMedia('(prefers-reduced-motion: reduce)').matches;
const pics=()=>$$('.pics img').forEach(i=>i.src=PIC[`${i.dataset.v}_${S.when}`]);
$$('.bar2 button').forEach(b=>b.onclick=()=>{S[b.dataset.s]=b.dataset.v;$$(`.bar2 button[data-s="${b.dataset.s}"]`).forEach(x=>x.setAttribute('aria-pressed',x===b));pics();$$('.wall').forEach(w=>w.classList.toggle('thin',S.wall==='thin'))});pics();
/* the facade: everything in metres, y up from the lowest floor */
const el0=$('.shop'),cards=SHOPS.map((d,i)=>{const el=el0,P=d.places,x0=Math.min(...P.map(p=>p.x))-.8,x1=Math.max(...P.map(p=>p.x+p.w))+.8,y0=Math.min(...P.map(p=>p.y))-.3,y1=Math.max(...P.map(p=>p.y+p.h))+.35,W=x1-x0,H=y1-y0,Y=v=>y1-v,X=v=>v-x0;
 const r=(x,y,w,h,f,e='')=>`<rect x="${X(x)}" y="${Y(y+h)}" width="${w}" height="${h}" fill="${f}" ${e}/>`,hole=g=>`M${X(g[0])} ${Y(g[1]+g[3])}h${g[2]}v${g[3]}h${-g[2]}z`;
 const face=gl=>`<path fill-rule="evenodd" fill="#8d8880" d="M0 0H${W}V${H}H0z ${gl.map(hole).join(' ')}"/>`+P.map((p,k)=>{const mine=gl.filter(g=>g[0]>=p.x-.01&&g[0]<p.x+p.w);return p.front?`<path fill-rule="evenodd" fill="${d.bg}" d="${hole([p.x,p.y,p.w,p.h])} ${mine.map(hole).join(' ')}"/><path fill-rule="evenodd" fill="#0004" d="${hole([p.x,p.y,p.w,p.h])} ${mine.map(hole).join(' ')}"/>`:r(p.x-.08,p.y-.1,p.w+.16,.1,'#c9c4ba')}).join('')
  +P.filter(p=>p.front).map((p,k,a)=>{const n=a[k+1],b=k?a[k-1].x+a[k-1].w+.14:x0,e=n?p.x+p.w+.14:x1;return r(b,y0,e-b,p.y-y0,'#6f6b66')}).join('');
 const mk=gl=>`<g class="solid">${face(gl)}</g>`+gl.map(g=>`<path d="${hole(g)}" fill="none" stroke="#262b2f" stroke-width=".07"/>`).join('');
 const wall=el.querySelector('.wall'),c=wall.querySelector('canvas'),svg=wall.querySelector('svg');c.width=1320;c.height=Math.round(1320*H/W);svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
 const now=[{pic:d.pic,x:d.x0,y:d.y1-d.room[1],w:d.room[0],h:d.room[1],room:d.room,part:[0,0,1,1],depth:d.depth}],G={rooms:P.map(p=>p.glass)},svgs={rooms:mk(G.rooms)};
 const o={el,d,c,svg,svgs,W,H,x0,y1,x:0,tx:0,own:false,vis:false,sets:{rooms:now},i};
 if(!i){const now=()=>cards[SHOPS.findIndex(s=>s.k===S.pick)];wall.onpointermove=e=>{const o=now(),q=wall.getBoundingClientRect();o.own=true;o.tx=((e.clientX-q.left)/q.width-.5)*2};wall.onpointerleave=wall.onblur=()=>now().own=false;wall.onkeydown=e=>{const o=now(),v={ArrowLeft:-.2,ArrowRight:.2}[e.key];if(v){o.own=true;o.tx=Math.max(-1.2,Math.min(1.2,o.tx+v));e.preventDefault()}}}return o});window.CARDS=cards;
const choose=k=>{S.pick=k;$$('.pick button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.k===k));const d=SHOPS.find(s=>s.k===k);$('.shop h3').textContent=d.en;$('.say').textContent=d.said;cards.forEach(c=>c.mode=null)};$$('.pick button').forEach(b=>b.onclick=()=>choose(b.dataset.k));choose(S.pick);
const off=document.createElement('canvas'),g=off.getContext('webgl2',{preserveDrawingBuffer:true,antialias:false});
if(!g)$('#nogl').hidden=false;else{
const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS)){console.error(g.getShaderInfoLog(x));$('#nogl').hidden=false}return x},P=g.createProgram();
g.attachShader(P,sh(g.VERTEX_SHADER,`#version 300 es
out vec2 uv;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);uv=vec2(q.x*.5+.5,.5-q.y*.5);gl_Position=vec4(q,0,1);}`));
g.attachShader(P,sh(g.FRAGMENT_SHADER,FS));g.linkProgram(P);g.useProgram(P);g.bindVertexArray(g.createVertexArray());const u={};['back_tex','mid_tex','front_tex','street_tex','win','part','depth','sway','side_col','glass','eye','now','energy'].forEach(n=>u[n]=g.getUniformLocation(P,n));
['back_tex','mid_tex','front_tex','street_tex'].forEach((n,i)=>g.uniform1i(u[n],i));g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);const T={};
const tex=n=>T[n]||(T[n]=load(n).then(i=>{const t=g.createTexture();g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,t);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,i);g.generateMipmap(g.TEXTURE_2D);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR_MIPMAP_LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);return X[n]=t})),X={};
const hex=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16)/255),io=new IntersectionObserver(es=>es.forEach(e=>{cards.forEach(c=>c.vis=e.isIntersecting)}),{rootMargin:'150px'});io.observe(el0);off.width=1320;off.height=1320;
const draw=t=>{for(const c of cards){if(!c.vis||c.d.k!==S.pick)continue;if(!c.own)c.tx=still?0:Math.sin(t/2600+c.i)*.8;c.x+=(c.tx-c.x)*(still?1:.1);if(c.mode!==S.mode){c.mode=S.mode;c.svg.innerHTML=c.svgs[S.mode]}
 const st=X['street_'+S.when],cx=c.c.getContext('2d'),k=c.c.width/c.W,eyex=c.x0+c.W/2+c.x*c.W*.5;let first=true;
 for(const p of c.sets[S.mode]){const L=['back','mid','front'].map(l=>p.pic+'_'+l);L.forEach(tex);if(!st||L.some(n=>!X[n]))continue;[...L.map(n=>X[n]),st].forEach((x,i)=>{g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,x)});
  const w=Math.round(p.w*k),h=Math.round(p.h*k),rx=p.x-p.part[0]*p.room[0],ry=p.y+p.h+p.part[1]*p.room[1];if(first){first=false;cx.clearRect(0,0,c.c.width,c.c.height)}
  g.uniform2f(u.win,...p.room);g.uniform4f(u.part,...p.part);g.uniform3fv(u.depth,p.depth);g.uniform3fv(u.sway,c.d.sway.map(x=>still?0:x));g.uniform3fv(u.side_col,hex(c.d.side));g.uniform3f(u.glass,1,.02,S.when==='night'?1.3:.7);g.uniform1f(u.energy,S.when==='night'?1:.92);g.uniform3f(u.eye,eyex-rx,ry-1.7,Math.min(5,c.W*.75));g.uniform1f(u.now,t/1000);
  g.viewport(0,off.height-h,w,h);g.drawArrays(g.TRIANGLES,0,3);cx.drawImage(off,0,0,w,h,Math.round((p.x-c.x0)*k),Math.round((c.y1-p.y-p.h)*k),w,h)}}
 requestAnimationFrame(draw)};tex('street_night');tex('street_day');requestAnimationFrame(draw)}
'''
def card(t):
    n = len(t['sections']); f = sum(s['kind'] == 'shopfronts' for s in t['sections']); w = n-f; say = ' and '.join(x for x in (f"{f} shop front{'s'*(f>1)}" if f else '', f"{w} street window{'s'*(w>1)}" if w else '') if x); near = sum(math.dist(a['normal'], b['normal']) > .3 for a, b in zip(t['sections'], t['sections'][1:]))
    return f'<figure><img loading="lazy" data-v="{t["id"]}" alt="{html.escape(WIN[t["design"]]["en"])}, {say}"><figcaption><b>{html.escape(WIN[t["design"]]["en"])}</b><br>{say}{", round a corner" if near else ""}</figcaption></figure>'
several = [t for t in new if len(t['sections']) > 1]; mem = sum(math.prod(t['size']) for t in new)*3*4/3/1e6
page = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>One room behind the windows</title><style>{CSS}</style><main>
<h1>One room behind the windows</h1><p>All 24 shop designs now have a room that several openings can look into. {len(several)} shops on the Peel Street block use one across two or three openings.</p><p id="nogl" hidden>This browser cannot draw the moving windows. The pictures from the game still work.</p>
<div class="bar2">{btn('wall','Wall',(('solid','Solid'),('thin','See-through')),'solid')}{btn('when','Light',(('night','Night'),('day','Day')),'night')}</div>
<h2>The 24 rooms</h2><p>Pick a shop, then move the pointer along it to walk past. Each room has one long thing that starts in the first opening and ends in the last.</p>
<div class="pick" role="group" aria-label="Shop">{''.join(f'<button data-k="{d["k"]}" aria-pressed="false">{html.escape(d["en"])}</button>' for d in SHOPS)}</div>
<section class="shop"><h3></h3><div class="wall" tabindex="0" aria-label="The shop. Move the pointer or use the arrow keys to walk past."><canvas></canvas><svg aria-hidden="true"></svg></div><p class="say" aria-live="polite"></p></section>
<h2>On the Peel Street block</h2><p>These pictures are from the game engine, in a trial copy of the block. {len(new)-len(several)} of the {len(new)} shops have a single wide front.</p><div class="pics">{''.join(card(t) for t in new)}</div>
<h2>How it works</h2><ul><li>A shop has one wide drawing in three layers. Each opening shows the piece that lies behind the glass from where you stand.</li><li>The script places the people, speech bubbles and cards inside the openings, so the wall does not cut off words when you stand in front of the opening.</li><li>The counter is level. Openings that cannot all show the same counter are not joined into one shop. This matters on the steps.</li><li>Round a corner, the room follows both walls.</li><li>All shops use the “Deeper” setting.</li></ul>
<h2>Still open</h2><ul>{OPEN.format(n=len(new), mb=round(mem))}</ul>
<h2>Real shops we looked at</h2><table><tr><th>Photo</th><th>What it shows</th></tr>{''.join(f'<tr><td><a href="{l}">{html.escape(t)}</a><br><small>{c}</small></td><td>{x}</td></tr>' for t, l, c, x in REFS)}</table><p>The goods, shelves and wall colours come from the window designs you already approved, which have their own photo list.</p><p><b>Not certain:</b> the photos do not show what stands there today, or how deep the shops are.</p><p><b>Our own idea:</b> the long things, the words, and the level floor behind sloping fronts.</p></main>
<script>const TEX={json.dumps(TEX)},PIC={json.dumps(PIC)},SHOPS={json.dumps(SHOPS, ensure_ascii=False)},FS={json.dumps(FS)};{JS}</script></html>'''
(ROOT/'docs/SHOP_ROOMS.html').write_text(page); print(round(len(page)/1e6,1), 'MB;', len(new), 'rooms,', len(several), 'with several openings; graphics memory', round(mem), 'MB')
