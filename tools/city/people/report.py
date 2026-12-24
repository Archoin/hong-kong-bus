"""Builds docs/PEOPLE_STYLES.html. Run people.py and people.gd (sheet, stills, walk) first."""
import base64, json, sys
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; ROOT = D.parents[2]; sys.path[:0] = [str(D), str(D.parent/'neon')]
from people import PEOPLE, OUT
from page import CSS, uri, table
FR = ROOT/'captures/neon_kit/frames'; REF = ROOT/'docs/research/people'
src = {r['id']: r for r in json.loads((REF/'sources.json').read_text())}; data = json.loads((OUT/'people.json').read_text())
STY = [
 ('cone','G','Ball and cone','New. A round head on a cone, with the clothes painted on. It waddles.','The clearest outline of all, even far away. The big face reads from the bus, and the wide base looks steady.','No arms or legs, so it cannot sit or wave. From far away people differ mostly by colour, width and hat.'),
 ('chess','A','Chess piece','Your idea. A turned wooden piece with a round base, a waist ring and a collar. No arms or legs. It hops along the pavement.','Every kind of person gets their own outline, like the pieces in a set. Hopping onto the bus will look funny.','It cannot sit, wave or hold things. The small head makes the face hard to see from the bus.'),
 ('peg','B','Wooden peg doll','One plain shape with the clothes painted on, and a bigger head. It waddles.','Friendly faces that still read from the bus. The simplest shape, and new outfits are only paint.','Everybody has nearly the same outline. Hats, hair and bags do the work.'),
 ('cutout','C','Cardboard cut-out','A flat printed figure on a stand, in the same style as the boards in the shop windows. It swivels as it walks.','Matches the windows. Very cheap.','Almost disappears when seen from the side, which happens a lot on a street.'),
 ('bean','D','Bean','Head and body are one soft shape, with short legs and small arms.','The cutest one. Big faces, and it can really walk, wave and carry.','Looks the most like a mobile game, and the least like Hong Kong.'),
 ('toy','E','Toy figure','Big head, separate arms and legs. The closest to what the game has now.','Does everything: sits, runs, holds a pole.','The most ordinary look, and the most animation work.'),
 ('tile','F','Mahjong tile','A mahjong tile that went for a walk. The back carries the shirt colour, the front shows its suit.','Nobody else has this. Clearly Hong Kong, and very funny in a crowd.','A whole city of tiles may get tiring. Clothes are hard to read from the front.')]
def b64(f, t): return f'data:{t};base64,'+base64.b64encode(f.read_bytes()).decode()
def tri(s): t = [x['t'] for x in data[s].values()]; return f'{min(t):,}–{max(t):,}' if min(t) != max(t) else f'{t[0]:,}'
def cite(k): r = src[k]; return f'<a href="{r["page"]}">{r["date"][:10]}</a>, {r["by"]}, {r["licence"]}'
PH = [('queue','Bus queue, Canton Road. Office shirt, green top with a cross-body bag, handbags, one line along the kerb.'),('builders','Builders, Wan Chai North. Bright T-shirts, dark trousers, tool belts.'),('terminus','Shau Kei Wan bus terminus. Blue tops, big backpacks, caps, pink and red carrier bags.'),('helmets','Road works, Sheung Wan. White helmets.'),('uniform','School uniform, North Point. White shirt, grey trousers, navy.')]
VIEW = [('bus_night','From the bus, night'),('bus_day','From the bus, day'),('pave_night','On the pavement'),('far_night','From far away')]
CSS += '''body{overflow-x:hidden}main{max-width:1380px}.bar2{position:sticky;top:0;z-index:5;background:#101319f2;padding:10px 0;display:flex;flex-wrap:wrap;gap:8px 20px}.bar2 div{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.bar2 span{color:#a9adb5;font-size:14px}.bar2 button{font:inherit;font-size:15px;padding:6px 12px;border:1px solid #59606e;border-radius:6px;background:#1b202a;color:#fff;cursor:pointer}.bar2 button[aria-pressed=true]{background:#f7b45c;color:#1b1206;border-color:#f7b45c}button:focus-visible,canvas:focus-visible{outline:3px solid #fff;outline-offset:2px}
.sty{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:14px 24px;margin:26px 0 44px}.sty h3{grid-column:1/-1;margin:0;font-size:24px}.sty canvas{width:100%;height:auto;display:block;cursor:grab;touch-action:pan-y}.sty video{width:100%;display:block}.sty p{margin:6px 0}.sty .say{grid-column:1/-1;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}
.cmp{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:12px}.cmp img,.refs img{width:100%;display:block}figure{margin:0}.refs{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px}.refs img{height:210px;object-fit:cover}
@media(max-width:820px){.sty,.sty .say,.cmp{grid-template-columns:minmax(0,1fr)}.bar2{position:static}}'''
def btn(k, label, opts, on): return f'<div role="group" aria-label="{label}"><span>{label}</span>'+''.join(f'<button data-s="{k}" data-v="{v}" aria-pressed="{"true" if v == on else "false"}">{t}</button>' for v, t in opts)+'</div>'
VS = '''#version 300 es
precision highp float;
layout(location=0) in vec4 a; layout(location=1) in vec3 nn; layout(location=2) in vec4 cc;
uniform mat4 view; uniform vec4 place; uniform float now, go, gait, flatten; out vec3 col, n, w;
'''+(D/'walk.glsl').read_text()+'''
void main(){ vec3 p=a.xyz/8192.; n=nn; move_person(p,n,floor(cc.a*255.+.5),a.w/8192.,now,go,gait); turn_y(p,n,place.w); p+=place.xyz;
 if(flatten>.5){ p.xz+=p.y*vec2(-.55,-.35); p.y=.002; }
 col=cc.rgb; w=p; gl_Position=view*vec4(p,1.); }'''
FS = '''#version 300 es
precision highp float; in vec3 col,n,w; out vec4 o; uniform vec3 eye; uniform float rough, night, flatten;
void main(){ if(flatten>.5){ o=vec4(0,0,0,mix(.2,.35,night)); return; }
 vec3 c=pow(col,vec3(2.2)), N=normalize(n), V=normalize(eye-w), L=normalize(vec3(.5,.9,.6)), A=normalize(vec3(-.9,.5,.3)), B=normalize(vec3(.9,.35,-.1));
 float s=1.-rough, e=mix(6.,90.,s*s); vec3 d=c*(mix(vec3(.30,.29,.28),vec3(.52,.56,.62),N.y*.5+.5)+vec3(1.,.95,.86)*.72*max(dot(N,L),0.))+s*.5*pow(max(dot(N,normalize(L+V)),0.),e);
 vec3 q=c*(vec3(.08,.09,.14)+vec3(1.,.72,.42)*.85*max(dot(N,normalize(vec3(.2,.3,1.))),0.)+vec3(1.,.12,.34)*.9*max(dot(N,A),0.)+vec3(.1,.7,1.)*.8*max(dot(N,B),0.))+s*.7*(vec3(1.,.2,.45)*pow(max(dot(N,normalize(A+V)),0.),e)+vec3(.2,.8,1.)*pow(max(dot(N,normalize(B+V)),0.),e));
 o=vec4(pow(mix(d,q,night),vec3(1./2.2)),1.); }'''
JS = '''
const $$=s=>[...document.querySelectorAll(s)],S={go:1,night:0,view:'bus_night'},G={now:0,cone:1,chess:0,peg:1,cutout:2,bean:3,toy:4,tile:3},R={now:.8,cone:.42,chess:.28,peg:.38,cutout:.7,bean:.62,toy:.45,tile:.2};
const off=document.createElement('canvas');off.width=1000;off.height=480;const g=off.getContext('webgl2',{antialias:true,preserveDrawingBuffer:true});
if(!g)document.querySelector('#nogl').hidden=false;else{
const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS))console.error(g.getShaderInfoLog(x));return x};
const P=g.createProgram();g.attachShader(P,sh(g.VERTEX_SHADER,VS));g.attachShader(P,sh(g.FRAGMENT_SHADER,FS));g.linkProgram(P);g.useProgram(P);const u={};['view','place','now','go','gait','flatten','eye','rough','night'].forEach(k=>u[k]=g.getUniformLocation(P,k));
const by=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));const M={};
const mesh=k=>{if(M[k])return M[k];const[s,w]=k.split('/'),d=DATA[s][w],a=g.createVertexArray();g.bindVertexArray(a);g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,by(d.v),g.STATIC_DRAW);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ELEMENT_ARRAY_BUFFER,by(d.i),g.STATIC_DRAW);[[4,g.SHORT,false,0],[3,g.BYTE,true,8],[4,g.UNSIGNED_BYTE,true,12]].forEach((q,i)=>{g.enableVertexAttribArray(i);g.vertexAttribPointer(i,q[0],q[1],q[2],16,q[3])});return M[k]={a,n:d.t*3}};
const eye=[0,1.7,6.4],at=[0,.84,0];const nrm=v=>{const l=Math.hypot(...v);return v.map(x=>x/l)},cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dt=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const z=nrm(eye.map((v,i)=>v-at[i])),x=nrm(cr([0,1,0],z)),y=cr(z,x),f=1/Math.tan(.178),as=1000/480,nr=1,fr=20,A=(fr+nr)/(nr-fr),B=2*fr*nr/(nr-fr),ex=-dt(x,eye),ey=-dt(y,eye),ez=-dt(z,eye);
const view=[];[0,1,2].forEach(i=>view.push(x[i]*f/as,y[i]*f,z[i]*A,-z[i]));view.push(ex*f/as,ey*f,ez*A+B,-ez);
const V=$$('.sty canvas').map(c=>({c,s:c.dataset.k,yaw:.4,v:.35,drag:false,vis:false}));const io=new IntersectionObserver(es=>es.forEach(e=>V.find(q=>q.c===e.target).vis=e.isIntersecting));
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;if(still){S.go=0;V.forEach(q=>q.v=0);$$('.bar2 button[data-s=go]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v==='0'))}
V.forEach(q=>{io.observe(q.c);q.c.onpointerdown=e=>{q.drag=true;q.c.setPointerCapture(e.pointerId)};q.c.onpointermove=e=>{if(q.drag){q.yaw+=e.movementX*.012;q.v=0}};q.c.onpointerup=q.c.onpointercancel=()=>q.drag=false;q.c.onkeydown=e=>{const d={ArrowLeft:-.25,ArrowRight:.25}[e.key];if(d){q.yaw+=d;q.v=0;e.preventDefault()}}});
g.enable(g.DEPTH_TEST);g.blendFunc(g.SRC_ALPHA,g.ONE_MINUS_SRC_ALPHA);let last=0;
const draw=t=>{t/=1000;const dts=Math.min(.05,t-last);last=t;for(const q of V){if(!q.vis)continue;q.yaw+=q.v*dts;const b=S.night?[.055,.065,.1]:[.77,.79,.8];g.viewport(0,0,1000,480);g.clearColor(...b,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
 g.uniformMatrix4fv(u.view,false,view);g.uniform3fv(u.eye,eye);g.uniform1f(u.go,S.go);g.uniform1f(u.gait,G[q.s]);g.uniform1f(u.rough,R[q.s]);g.uniform1f(u.night,S.night);
 for(const sd of [0,1]){g.uniform1f(u.flatten,sd);sd?g.enable(g.BLEND):g.disable(g.BLEND);if(sd){g.enable(g.STENCIL_TEST)}WHO.forEach((w,i)=>{const m=mesh(q.s+'/'+w);g.bindVertexArray(m.a);g.uniform4f(u.place,(i-2.5)*.7,0,0,q.yaw);g.uniform1f(u.now,t*(G[q.s]?1.5:2)+i*.37);g.drawElements(g.TRIANGLES,m.n,g.UNSIGNED_SHORT,0)});g.disable(g.STENCIL_TEST)}
 q.c.getContext('2d').drawImage(off,0,0)}requestAnimationFrame(draw)};requestAnimationFrame(draw)}
$$('.bar2 button').forEach(b=>b.onclick=()=>{const k=b.dataset.s,v=b.dataset.v;S[k]=k==='view'?v:+v;$$(`.bar2 button[data-s=${k}]`).forEach(q=>q.setAttribute('aria-pressed',q===b));if(k==='view')$$('.cmp img').forEach(i=>i.src=PIC[v+'_'+i.dataset.k])});
'''
PIC = {f'{v}_{s}': uri(Image.open(FR/f'people_{v}_{s}.jpg'), 800, 82) for v, _ in VIEW for s in data}
names = {s[0]: f'{s[1]}. {s[2]}' for s in STY} | {'now': 'What the game has now'}
sec = ''.join(f'''<article class="sty"><h3>{l}. {n}</h3><canvas width="1000" height="480" data-k="{k}" tabindex="0" aria-label="{n}: six people in 3D. Drag or use the arrow keys to turn them."></canvas><video controls muted loop playsinline preload="metadata" src="{b64(OUT/(k+'.mp4'),'video/mp4')}" aria-label="{n} walking on the test street"></video><div class="say"><p>{d}</p><p><b>For:</b> {a}</p><p><b>Against:</b> {b}</p></div></article>''' for k, l, n, d, a, b in STY)
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Styles for people</title><style>{CSS}</style></head><body><main>
<h1>Styles for people</h1><p>The same six people in seven styles, 24 December 2026: an office worker, an auntie, a student, a builder, a hiker and a passer-by. Drag a line-up to turn it round.</p><p id="nogl" hidden><b>The live models need WebGL 2, which this browser does not offer.</b> The videos show the same models.</p>
<p><b>Chosen: G, the ball and cone.</b> Its final shape is in <a href="BALL_AND_CONE.html">Ball and cone people</a>. It has the wide base I liked in the chess piece and the big face I liked in the peg doll, in a simpler shape than either. I would save the mahjong tile for a rare joke passenger.</p>
<section><div class="bar2">{btn('go','People',[('1','Walking'),('0','Standing')],'1')}{btn('night','Light',[('0','Day'),('1','Neon night')],'0')}</div>{sec}</section>
<h2>Side by side on the street</h2><p>The same people in the same places each time. This is the game engine with the lighting the game has now. I added soft light from the shops at night, because the game’s shop windows do not light the pavement yet.</p>
<section><div class="bar2">{btn('view','View',VIEW,'bus_night')}</div><div class="cmp">{''.join(f'<figure><img data-k="{k}" src="{PIC["bus_night_"+k]}" alt="{names[k]}"><figcaption>{names[k]}</figcaption></figure>' for k in ['cone','chess','peg','cutout','bean','toy','tile','now'])}</div></section>
<h2>What each style can do</h2>{table(('Style','Moves by','Can sit on the bus','Can hold things','Triangles per person, in these mocks'), [('G. Ball and cone','Waddling','No, it stands','Bags hang on the body',tri('cone')),('A. Chess piece','Hopping','No, it stands','Bags hang on the body',tri('chess')),('B. Peg doll','Waddling','No, it stands','Bags hang on the body',tri('peg')),('C. Cut-out','Swivelling on its stand','No, it stands','Printed on',tri('cutout')),('D. Bean','Walking on short legs','Yes','Yes',tri('bean')),('E. Toy figure','Walking','Yes','Yes',tri('toy')),('F. Mahjong tile','Walking on short legs','Yes','Yes',tri('tile')),('Now in the game','Bobbing','No','Fixed to the hand',tri('now'))])}<p>The mocks are smoother than the game needs. For crowds I would make a lighter version of the chosen style for people further away. I have not measured the cost of a crowd yet.</p>
<h2>Where the people come from</h2><div class="refs">{''.join(f'<figure><img src="{uri(Image.open(REF/f"{k}.jpg").convert("RGB"),460,80)}" alt="Reference photo"><figcaption>{t} {cite(k)}</figcaption></figure>' for k, t in PH)}</div><p>Students in white shirts and grey trousers were also photographed in <a href="{src['students']['page']}">Sheung Wan, August 2014</a>. Photos are cropped, and no figure copies a real person.</p>
<ul><li><b>From the photos:</b> clothes, colours, helmets, tool belts, backpacks, carrier bags, and the single line at the kerb.</li><li><b>Invented:</b> the seven body styles, the faces and the way they move.</li><li><b>No photo yet:</b> the auntie’s curly hair, the briefcase and the hair bun. They are common in Hong Kong, but I have not matched them to a photo.</li><li><b>Still missing:</b> tourists, delivery workers with trolleys, domestic workers, older men and small children. I would look up photos for these after you choose a style.</li></ul>
</main><script>const DATA={json.dumps({k: v for k, v in data.items() if k != 'now'})},WHO={json.dumps([p['id'] for p in PEOPLE])},VS={json.dumps(VS)},FS={json.dumps(FS)},PIC={json.dumps(PIC)};{JS}</script></body></html>'''
H = H.replace("if(sd){g.enable(g.STENCIL_TEST)}", "if(sd){g.enable(g.STENCIL_TEST);g.clear(g.STENCIL_BUFFER_BIT);g.stencilFunc(g.EQUAL,0,255);g.stencilOp(g.KEEP,g.KEEP,g.INCR)}").replace("{antialias:true,", "{antialias:true,stencil:true,")
p = ROOT/'docs/PEOPLE_STYLES.html'; p.write_text(H); print(p, f'{len(H)/1e6:.1f} MB', {s: tri(s) for s in data})
