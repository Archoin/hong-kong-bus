"""Builds docs/BALL_AND_CONE.html. Run people.py, cones.py and cones.gd (stills) first. Importing report also rebuilds docs/PEOPLE_STYLES.html."""
import base64, json
from PIL import Image
from report import OUT, CSS, D, FR, REF, ROOT, PH, VIEW, VS, FS, PEOPLE, data, uri, btn, cite, src
from cones import VARIANTS, CHOSEN, dims
GL = (D/'cone.glsl').read_text()
VS = VS.replace('uniform mat4 view;', 'uniform mat4 view; uniform vec3 body; uniform vec4 look; uniform vec2 look2;').replace('void main(){', GL+'void main(){').replace('n=nn; move_person', 'n=nn; reshape(p,n,floor(cc.a*255.+.5),a.w/8192.,body,look,look2); move_person')
assert 'reshape(p,n,floor' in VS
SL = [('Ball size',.7,1.7,.01),('Height',.65,1.2,.01),('Width',.7,1.6,.01),('Curve',-1.2,1.2,.05),('Tuck at the foot',0,.5,.01),('Waist',0,1.4,.05)]
def nums(v): l = v[2]+v[3]; return f'Ball {l[0]:g}, height {l[1]:g}, width {l[2]:g}, curve {l[3]:g}'+(f', tuck {l[4]:g}' if l[4] else '')+(f', waist {l[5]:g}' if l[5] else '')
def card(v): return f'<article class="v"><h3>{v[0]}. {v[1]}</h3><canvas width="1000" height="480" data-l="{json.dumps(v[2]+v[3])}" tabindex="0" aria-label="{v[1]}: six people in 3D. Drag or use the arrow keys to turn them."></canvas><p>{v[4]}</p><p class="n">{nums(v)}</p><button data-from="{v[0]}">Start the sliders from this one</button></article>'
JS = '''
const $$=s=>[...document.querySelectorAll(s)],S={go:1,gait:0,night:0,view:'bus_night'};
const off=document.createElement('canvas');off.width=1000;off.height=480;const g=off.getContext('webgl2',{antialias:true,stencil:true,preserveDrawingBuffer:true});
const main=document.querySelector('#mix');const sl=$$('.sl input');
const setMix=l=>{main.L=[...l];sl.forEach((s,i)=>{s.value=l[i];s.nextElementSibling.textContent=(+l[i]).toFixed(2)});document.querySelector('#say').textContent='Ball '+(+l[0]).toFixed(2)+', height '+(+l[1]).toFixed(2)+', width '+(+l[2]).toFixed(2)+', curve '+(+l[3]).toFixed(2)+', tuck '+(+l[4]).toFixed(2)+', waist '+(+l[5]).toFixed(2)+', '+(S.gait?'waddle':'hop')};
sl.forEach((s,i)=>s.oninput=()=>{const l=[...main.L];l[i]=+s.value;setMix(l)});
$$('canvas').forEach(c=>c.L=JSON.parse(c.dataset.l));setMix(main.L);
document.querySelector('#copy').onclick=async()=>{const t=document.querySelector('#say').textContent,d=document.querySelector('#done');let ok=true;
 try{await navigator.clipboard.writeText(t)}catch(e){const a=document.createElement('textarea');a.value=t;a.style.position='fixed';a.style.opacity=0;document.body.append(a);a.select();ok=document.execCommand('copy');a.remove();document.querySelector('#copy').focus()}
 d.textContent=ok?'Copied':'Could not copy. Please select the line above.';clearTimeout(d.t);d.t=setTimeout(()=>d.textContent='',2500)};
$$('[data-from]').forEach(b=>b.onclick=()=>{setMix(LOOK[b.dataset.from]);main.scrollIntoView({block:'center'})});
if(!g)document.querySelector('#nogl').hidden=false;else{
const sh=(t,s)=>{const x=g.createShader(t);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS))console.error(g.getShaderInfoLog(x));return x};
const P=g.createProgram();g.attachShader(P,sh(g.VERTEX_SHADER,VS));g.attachShader(P,sh(g.FRAGMENT_SHADER,FS));g.linkProgram(P);g.useProgram(P);const u={};['view','place','now','go','gait','flatten','eye','rough','night','body','look','look2'].forEach(k=>u[k]=g.getUniformLocation(P,k));
const by=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));const M=WHO.map(w=>{const d=DATA[w],a=g.createVertexArray();g.bindVertexArray(a);g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,by(d.v),g.STATIC_DRAW);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ELEMENT_ARRAY_BUFFER,by(d.i),g.STATIC_DRAW);[[4,g.SHORT,false,0],[3,g.BYTE,true,8],[4,g.UNSIGNED_BYTE,true,12]].forEach((q,i)=>{g.enableVertexAttribArray(i);g.vertexAttribPointer(i,q[0],q[1],q[2],16,q[3])});return{a,n:d.t*3}});
const eye=[0,1.75,6.9],at=[0,.88,0];const nrm=v=>{const l=Math.hypot(...v);return v.map(x=>x/l)},cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dt=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const z=nrm(eye.map((v,i)=>v-at[i])),x=nrm(cr([0,1,0],z)),y=cr(z,x),f=1/Math.tan(.178),as=1000/480,A=21/-19,B=40/-19,view=[];[0,1,2].forEach(i=>view.push(x[i]*f/as,y[i]*f,z[i]*A,-z[i]));view.push(-dt(x,eye)*f/as,-dt(y,eye)*f,-dt(z,eye)*A+B,dt(z,eye));
const V=$$('canvas').map(c=>({c,yaw:.45,v:.35,drag:false,vis:false}));const io=new IntersectionObserver(es=>es.forEach(e=>V.find(q=>q.c===e.target).vis=e.isIntersecting));
if(matchMedia('(prefers-reduced-motion: reduce)').matches){S.go=0;V.forEach(q=>q.v=0);$$('.bar2 button[data-s=go]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v==='0'))}
V.forEach(q=>{io.observe(q.c);q.c.onpointerdown=e=>{q.drag=true;q.c.setPointerCapture(e.pointerId)};q.c.onpointermove=e=>{if(q.drag){q.yaw+=e.movementX*.012;q.v=0}};q.c.onpointerup=q.c.onpointercancel=()=>q.drag=false;q.c.onkeydown=e=>{const d={ArrowLeft:-.25,ArrowRight:.25}[e.key];if(d){q.yaw+=d;q.v=0;e.preventDefault()}}});
g.enable(g.DEPTH_TEST);g.blendFunc(g.SRC_ALPHA,g.ONE_MINUS_SRC_ALPHA);g.stencilOp(g.KEEP,g.KEEP,g.INCR);let last=0;window.V=V;
const draw=t=>{t/=1000;const d=Math.min(.05,t-last);last=t;for(const q of V){if(!q.vis)continue;q.yaw+=q.v*d;const L=q.c.L,b=S.night?[.055,.065,.1]:[.77,.79,.8];g.viewport(0,0,1000,480);g.clearColor(...b,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT|g.STENCIL_BUFFER_BIT);
 g.uniformMatrix4fv(u.view,false,view);g.uniform3fv(u.eye,eye);g.uniform1f(u.go,S.go);g.uniform1f(u.gait,S.gait);g.uniform1f(u.rough,.42);g.uniform1f(u.night,S.night);g.uniform4f(u.look,L[0],L[1],L[2],L[3]);g.uniform2f(u.look2,L[4],L[5]);
 for(const s of [0,1]){g.uniform1f(u.flatten,s);if(s){g.enable(g.BLEND);g.enable(g.STENCIL_TEST);g.stencilFunc(g.EQUAL,0,255)}M.forEach((m,i)=>{g.bindVertexArray(m.a);g.uniform3fv(u.body,BODY[WHO[i]]);g.uniform4f(u.place,(i-2.5)*.78,0,0,q.yaw);g.uniform1f(u.now,t*(S.gait?1.5:2)+i*.37);g.drawElements(g.TRIANGLES,m.n,g.UNSIGNED_SHORT,0)});g.disable(g.BLEND);g.disable(g.STENCIL_TEST)}
 q.c.getContext('2d').drawImage(off,0,0)}requestAnimationFrame(draw)};requestAnimationFrame(draw)}
$$('.bar2 button').forEach(b=>b.onclick=()=>{const k=b.dataset.s,v=b.dataset.v;S[k]=k==='view'?v:+v;$$(`.bar2 button[data-s=${k}]`).forEach(q=>q.setAttribute('aria-pressed',q===b));if(k==='gait')setMix(main.L);if(k==='view')$$('.cmp img').forEach(i=>i.src=PIC[v+'_'+i.dataset.k])});
'''
PIC = {f'{v}_{n[0]}': uri(Image.open(FR/f'people_{v}_v{n[0]}.jpg'), 760, 82) for v, _ in VIEW for n in VARIANTS}
CSS += '''.vs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:34px 26px}.v h3{margin:0 0 8px;font-size:21px}.v p{margin:8px 0 0}.v .n{color:#a9adb5;font-size:14.5px}#done{margin-left:12px;color:#f7b45c}canvas{width:100%;height:auto;display:block;cursor:grab;touch-action:pan-y}.v button,#copy{font:inherit;font-size:15px;margin-top:10px;padding:6px 12px;border:1px solid #59606e;border-radius:6px;background:#1b202a;color:#fff;cursor:pointer}
.mix{display:grid;grid-template-columns:minmax(0,2fr) minmax(260px,1fr);gap:26px;align-items:center;margin:14px 0 8px}.sl label{display:grid;grid-template-columns:130px minmax(0,1fr) 48px;gap:10px;align-items:center;padding:7px 0}.sl input{width:100%;accent-color:#f7b45c}.sl output{font-variant-numeric:tabular-nums;text-align:right}
@media(max-width:820px){.vs,.mix{grid-template-columns:minmax(0,1fr)}}'''
pick = next(v for v in VARIANTS if v[0] == CHOSEN)
clip = 'data:video/mp4;base64,'+base64.b64encode((OUT/'chosen.mp4').read_bytes()).decode()
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ball and cone people</title><style>{CSS}</style></head><body><main>
<h1>Ball and cone people</h1><p>Eleven variations, 24 December 2026. Numbers 1 to 5 change the ball, height and width. Numbers 6 to 9 make the cone curvy. Number 10 mixes the two, and number 11 is the one we chose. Drag a line-up to turn it round.</p><p id="nogl" hidden><b>The live models need WebGL 2, which this browser does not offer.</b> The street pictures below show the same models.</p>
<p><b>Chosen: number 11, with the hop.</b> {nums(pick)}. All people in the city will use this shape.</p><video controls muted loop playsinline preload="metadata" style="width:100%;max-width:960px;display:block" src="{clip}" aria-label="The chosen people hopping on the test street"></video>
<section><div class="bar2">{btn('go','People',[('1','Walking'),('0','Standing')],'1')}{btn('gait','Movement',[('1','Waddle'),('0','Hop')],'0')}{btn('night','Light',[('0','Day'),('1','Neon night')],'0')}</div>
<h2>Mix your own</h2><p>The sliders start at the chosen shape. To change it later, copy the new numbers and send them to me.</p>
<div class="mix"><canvas id="mix" width="1000" height="480" data-l="{json.dumps(pick[2]+pick[3])}" tabindex="0" aria-label="Your own mix: six people in 3D"></canvas><div class="sl">{''.join(f'<label><span>{n}</span><input type="range" min="{a}" max="{b}" step="{c}"><output></output></label>' for n, a, b, c in SL)}<p id="say"></p><button id="copy">Copy these numbers</button><span id="done" role="status"></span></div></div>
<p>1 means the same as the first version. A curve above 0 makes a bell, and below 0 a dome.</p>
<h2>All variations</h2><div class="vs">{''.join(card(v) for v in VARIANTS)}</div></section>
<h2>On the street</h2><p>The same people in the same places, in the game engine. These are still pictures. Number 11 hops, the others waddle. The soft light from the shops at night is my addition, because the game’s shop windows do not light the pavement yet.</p>
<section><div class="bar2">{btn('view','View',VIEW,'bus_night')}</div><div class="cmp">{''.join(f'<figure><img data-k="{v[0]}" src="{PIC["bus_night_"+v[0]]}" alt="{v[1]}"><figcaption>{v[0]}. {v[1]}</figcaption></figure>' for v in VARIANTS)}</div></section>
<h2>Good to know</h2><ul><li><b>One model, six numbers.</b> Every version is the same model, reshaped while drawing. Different kinds of people can later get their own numbers, for example a bigger ball and less height for children.</li><li><b>Bags follow the curve,</b> so they stay on the body in every version. They get a little shorter or longer with the height.</li><li><b>Short people hide less of the shop windows</b> behind them. That is a point for number 4.</li><li><b>Not measured yet:</b> the cost of a full crowd.</li></ul>
<h2>Where the clothes come from</h2><div class="refs">{''.join(f'<figure><img src="{uri(Image.open(REF/f"{k}.jpg").convert("RGB"),460,80)}" alt="Reference photo"><figcaption>{t} {cite(k)}</figcaption></figure>' for k, t in PH)}</div><p>Students in <a href="{src['students']['page']}">Sheung Wan, August 2014</a> wear the same white and grey. The ball and cone, the faces and the movements are invented. The curly hair, briefcase and hair bun are not matched to a photo yet.</p>
</main><script>const DATA={json.dumps(data['cone'])},WHO={json.dumps([p['id'] for p in PEOPLE])},BODY={json.dumps(dims())},LOOK={json.dumps({v[0]: v[2]+v[3] for v in VARIANTS})},VS={json.dumps(VS)},FS={json.dumps(FS)},PIC={json.dumps(PIC)};{JS}</script></body></html>'''
p = ROOT/'docs/BALL_AND_CONE.html'; p.write_text(H); print(p, f'{len(H)/1e6:.1f} MB')
