"""Builds docs/SIGN_LAYOUT_AND_LIGHTBOXES.html from the rendered street, the lightboxes and the photos."""
import base64, io, json, math
from PIL import Image
import density as D, layout as L
from lightbox import LCATS
from density import ROOT
OUT = L.OUT; FR = OUT/'frames'; REF = ROOT/'docs/research/sign_layout'
src = {r['n']: r for r in json.loads((REF/'sources.json').read_text())}; rows = json.loads((OUT/'lights.json').read_text())
def uri(im, n=1100, q=82):
    im = im.convert('RGB'); im.thumbnail((n,n)); b = io.BytesIO(); im.save(b,'JPEG',quality=q); return 'data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()
def fr(name, n=1100): return uri(Image.open(FR/f'{name}.jpg'), n)
def crop(s, im):
    d = max(s['h']*1.55, s['w']*1.12)+.3; p = im.height/(2*d*math.tan(math.radians(21))); hw, hh = (s['w']/2+.45)*p, (s['h']/2+.3)*p; hw = max(hw, hh*.62); cx, cy = im.width/2, im.height/2
    return im.crop((int(max(0,cx-hw)),int(max(0,cy-hh)),int(min(im.width,cx+hw)),int(min(im.height,cy+hh))))
def face(s, k): return crop(s, Image.open(FR/f"{s['id']}{k}.jpg"))
def night(s):
    if s['steps'] == 1: return uri(face(s,'n0'), 620)
    f = [face(s, f's{i}') for i in range(s['steps'])]; [x.thumbnail((620,620)) for x in f]; b = io.BytesIO(); f[0].save(b,'WEBP',save_all=True,append_images=f[1:],duration=230,loop=0,quality=80); return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
def cite(n): r = src[n]; return f'<a href="{r["page"]}">{r["when"]}</a>, {r["by"]}, {r["licence"]}'
NOTE = {'club':'Karaoke bars hung these over the road. Small lamps run around the edge.','menu':'The board does the job of a menu: dishes and a phone number.','price':'For businesses upstairs. The arrow and lift number matter as much as the name.','clinic':'Quiet panels that fill the gaps under the big boards.','shop':'White boards packed with words. They are readable by day too.','tall':'Printed cousins of the neon columns.','shape':'Ovals and circles break up all the rectangles.','fascia':'These lie flat over the shop door. The others stick out into the street.','chain':'Flat and simple. These use our own fictional brands.'}
fam = ''
for i,(k,en,zh) in enumerate(LCATS):
    cards = ''
    for s in (r for r in rows if r['cat']==k):
        t = s['name']['zh']; side = Image.open(FR/f"{s['id']}n1.jpg"); w,h = side.size; side = side.crop((int(w*.1),int(h*.08),int(w*.95),int(h*.95)))
        cards += f'<figure class="sign"><img class="n" src="{night(s)}" alt="{t}, night"><img class="d" src="{uri(face(s,"d0"),560,76)}" alt="{t}, day" hidden><img class="s" src="{uri(side,520,76)}" alt="{t} from the pavement" hidden><figcaption><b>{s["id"]} · {t}</b><br><small>{s["name"]["en"]} · {s["w"]:g} × {s["h"]:g} m</small><p>{s["why"]}</p><small>Based on: {"; ".join(cite(int(r)) for r in s["refs"])}</small></figcaption></figure>'
    fam += f'<section><h3>{i+1}. {en} <span lang="zh-HK">{zh}</span></h3><p>{NOTE[k]}</p><div class="grid3">{cards}</div></section>'
lay = json.loads((OUT/'layout.json').read_text()); st = lay['signs']; hang = [q for q in st if q['mount'] not in ('wall','stand')]
ph = D.photos(); old = D.see(D.first_try()); vs = L.views(st); new = {k: sum(v[k] for v in vs)/len(vs) for k in vs[0]}
pc = lambda v: f'{v*100:.0f}%'; T = ''
for k, name, f in (('signs','Signs you can see',lambda v:f'{v:.0f}'),('cover','View covered by signs',pc),('middle','Middle third covered',pc),('hole','Largest empty patch',pc),('overlap','Signs that overlap another',pc),('big','Signs wider than ⅛ of the view',lambda v:f'{v:.0f}')):
    T += f'<tr><th>{name}</th><td>{f(ph["2007"][k])}</td><td>{f(ph["2008"][k])}</td><td>{f(old[k])}</td><td><b>{f(new[k])}</b></td></tr>'
neon = sum(q['id'][0]=='N' for q in hang)
RULES = [('Clumps, not even spacing','One steel frame carries several boards. Then comes a barer stretch.',9),('Boards almost touch, but their ends never line up','Each owner pushed a different distance into the road.',9),('Nobody keeps to their own half','Wide boards from both sides pass the middle.',2),('Tall columns stand between and behind','They hang further out, often two together, so they show in the gaps.',2),('Small and printed below, large and neon above','Eye-level panels are for people on foot. The big ones are for the whole street.',7),('The same shop appears more than once','One karaoke bar shows up on several boards in this photo.',2),('Some signs are dark','A few are switched off, and some frames are empty.',0)]
R = ''.join(f'<li><b>{a}.</b> {b} <small>Seen in: {cite(n)}</small></li>' for a,b,n in RULES)
vid = 'data:video/mp4;base64,'+base64.b64encode((OUT/'ride.mp4').read_bytes()).decode()
CSS = '''*{box-sizing:border-box}body{margin:0;background:#101319;color:#e9e6de;font:17px/1.6 -apple-system,"PingFang HK",Arial,sans-serif}main{max-width:1320px;margin:auto;padding:28px 22px 90px}h1{font-size:clamp(30px,4.4vw,46px);line-height:1.12;margin:0 0 12px}h2{font-size:28px;margin:60px 0 10px;padding-top:20px;border-top:1px solid #3a4150}h3{font-size:22px;margin:42px 0 6px}h3 span{color:#9aa3b2;font-weight:400;margin-left:8px;font-size:18px}p,li{max-width:74ch}li{margin:7px 0}a{color:#ffb35c}small{color:#a9b0bd;font-size:14px}figure{margin:0;background:#191d26;border:1px solid #2a303c}figure img,video{display:block;width:100%}figure img[hidden]{display:none}figcaption{padding:10px 14px 13px;font-size:15px}figcaption p{margin:6px 0}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,430px),1fr));gap:16px;margin:16px 0}.two img{aspect-ratio:4/3;object-fit:cover;object-position:top}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}.sign img{height:270px;object-fit:contain;background:#0d1120}.day .sign img.d{background:#c5cfd2}.bar{position:sticky;top:0;z-index:4;background:#101319ee;padding:10px 0;display:flex;gap:8px;flex-wrap:wrap}button{font:inherit;font-size:16px;padding:7px 15px;background:#191d26;color:#e9e6de;border:1px solid #56607a;border-radius:6px;cursor:pointer}button[aria-pressed=true]{background:#ffb35c;color:#14161c;border-color:#ffb35c}button:focus-visible{outline:3px solid #6fc3ff}.wrap{overflow-x:auto}table{border-collapse:collapse;font-size:16px;min-width:640px}td,th{text-align:left;padding:8px 16px 8px 0;border-bottom:1px solid #2a303c;font-weight:400}thead th{color:#a9b0bd}td b{color:#ffb35c}pre{background:#191d26;padding:14px;overflow-x:auto;font-size:15px}'''
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign layout and lightboxes</title><style>{CSS}</style></head><body><main>
<h1>Chaotic order: sign layout and lightboxes</h1><p>A new way to hang signs along a street, and 27 lightboxes to mix with the neon. 24 December 2026.</p>
<figure><video controls autoplay muted loop playsinline src="{vid}"></video><figcaption>A ride along the test street, seen from the upper deck. {len(hang)} signs hang over 100 m: {neon} neon and {len(hang)-neon} lightboxes. Buildings and shops are still plain stand-ins.</figcaption></figure>
<h2>Next to the real street</h2><div class="two"><figure><img src="{uri(Image.open(REF/'02.jpg'))}" alt="Portland Street in 2008"><figcaption><b>Portland Street, Mong Kok.</b> {cite(2)}</figcaption></figure><figure><img src="{fr('street_photo')}" alt="New layout"><figcaption><b>New layout,</b> from about the same standing point</figcaption></figure><figure><img src="{fr('before_photo')}" alt="First layout"><figcaption><b>My first layout,</b> same view. One sign per slot, left and right in turn</figcaption></figure><figure><img src="{fr('street_day')}" alt="New layout by day"><figcaption><b>New layout by day</b></figcaption></figure></div>
<h2>What was wrong</h2><p>I marked every sign in two photos of that corner, then measured our street with the same ruler. The first layout showed half as many signs and left the view too open.</p>
<div class="wrap"><table><thead><tr><th></th><th>Photo 2007</th><th>Photo 2008</th><th>First layout</th><th>New layout</th></tr></thead><tbody>{T}</tbody></table></div>
<p><small>Measured above the horizon. The new layout is the average of five points along the street. Signs in the photos were marked by eye, so small distant ones are missed. That is one reason our count is higher.</small></p>
<h2>The rules behind the chaos</h2><p>These come from three dated views of the same corner and other streets nearby. The generator follows them.</p><ol>{R}</ol>
<p><b>Added for the game:</b> signs over the road stay at least 5.8 m up so the bus passes under. Signs over the pavement stay above 2.8 m. No sign runs through another.</p>
<div class="two"><figure><img src="{uri(Image.open(REF/'09.jpg'))}" alt="The corner by day in 2006"><figcaption><b>The same corner by day.</b> {cite(9)}</figcaption></figure><figure><img src="{fr('street_low')}" alt="New layout from the pavement"><figcaption><b>New layout from the pavement</b></figcaption></figure></div>
<h2>27 lightboxes in nine families</h2><p>A lightbox is a printed plastic face with white tubes behind it. The print glows, and black letters stay dark. The white differs a little from box to box, because old plastic turns yellow.</p>
<div class="bar"><button data-v="n" aria-pressed="true">Night</button><button data-v="s" aria-pressed="false">From the pavement</button><button data-v="d" aria-pressed="false">Day, switched off</button></div>{fam}
<h2>Making more</h2><p>The generator can make more of every neon sign and lightbox, except the curved canopy and the chain panels. Each new one gets its own shop name and colours. The test street already uses 94 of them.</p>
<pre>tools/city/neon/signs.py --more 2      two more of each sign, new names and colours
tools/city/neon/layout.py --seed 7     hang them along another street
tools/city/neon/neon.sh street         try 80 streets, keep the closest to the photos, render it
tools/city/neon/neon.sh                draw, check and render everything</pre>
<h2>What is ours, and what is unsure</h2><ul><li><b>Invented:</b> all shop names, prices and exact designs. Phone numbers have seven digits and start with 0, so they look old and reach nobody.</li><li><b>Sizes and distances</b> are estimates from photos.</li><li><b>One kind of street:</b> the rules come mostly from Portland Street, about two lanes wide. Wide roads such as Nathan Road looked different and need their own settings.</li><li><b>Two photos have no date:</b> they support the net café, the beauty board, the red café band, the bookshop column and two chain panels.</li><li><b>Too heavy for the game as it is:</b> each sign has its own lamp here. The real city needs a cheaper method.</li><li><b>Fonts</b> are Mac system fonts for now.</li></ul>
<h2>Photo sources</h2><p>Reference only, from Wikimedia Commons. Most are cropped to the signs.</p><ul>{''.join(f'<li><a href="{r["page"]}">{r["file"].rsplit(".",1)[0]}</a>, {r["when"]}, {r["by"]}, {r["licence"]}</li>' for r in src.values())}</ul>
</main><script>const q=s=>[...document.querySelectorAll(s)];q('[data-v]').forEach(b=>b.onclick=()=>{{const v=b.dataset.v;q('[data-v]').forEach(x=>x.setAttribute('aria-pressed',x==b));document.body.classList.toggle('day',v=='d');q('.sign img').forEach(i=>i.hidden=!i.classList.contains(v))}})</script></body></html>'''
out = ROOT/'docs/SIGN_LAYOUT_AND_LIGHTBOXES.html'; out.write_text(H); print(out, f'{len(H)/1e6:.1f} MB'); print({k: round(v,2) for k,v in new.items()}, old)
