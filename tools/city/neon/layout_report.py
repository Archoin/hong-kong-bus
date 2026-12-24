"""Builds docs/SIGN_LAYOUT_AND_LIGHTBOXES.html from the rendered street, the lightboxes and the photos."""
import base64, io, json
from PIL import Image
import density as D, layout as L
from page import CSS, crop, uri
from lightbox import LCATS
from density import ROOT
OUT = L.OUT; FR = OUT/'frames'; REF = ROOT/'docs/research/sign_layout'
src = {r['n']: r for r in json.loads((REF/'sources.json').read_text())}; rows = json.loads((OUT/'lights.json').read_text())
def fr(name, n=1100): return uri(Image.open(FR/f'{name}.jpg'), n)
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
lay = json.loads((OUT/'layout_portland.json').read_text()); hang = L.hanging(lay); more = json.loads((OUT/'more.json').read_text())
ph = D.photos(); old = D.see(D.first_try()); vs = L.views(lay); new = {k: sum(v[k] for v in vs)/len(vs) for k in vs[0]}
pc = lambda v: f'{v*100:.0f}%'; T = ''
for k, name, f in (('signs','Signs you can see',lambda v:f'{v:.0f}'),('cover','View covered by signs',pc),('middle','Middle third covered',pc),('hole','Largest empty patch',pc),('overlap','Signs that overlap another',pc),('big','Signs wider than ⅛ of the view',lambda v:f'{v:.0f}')):
    T += f'<tr><th>{name}</th><td>{f(ph["2007"][k])}</td><td>{f(ph["2008"][k])}</td><td>{f(old[k])}</td><td><b>{f(new[k])}</b></td></tr>'
neon = sum(q['id'][0]=='N' for q in hang)
RULES = [('Clumps, not even spacing','One steel frame carries several boards. Then comes a barer stretch.',9),('Boards almost touch, but their ends never line up','Each owner pushed a different distance into the road.',9),('Nobody keeps to their own half','Wide boards from both sides pass the middle.',2),('Tall columns stand between and behind','They hang further out, often two together, so they show in the gaps.',2),('Small and printed below, large and neon above','Eye-level panels are for people on foot. The big ones are for the whole street.',7),('The same shop appears more than once','One karaoke bar shows up on several boards in this photo.',2),('Some signs are dark','A few are switched off, and some frames are empty.',0)]
R = ''.join(f'<li><b>{a}.</b> {b} <small>Seen in: {cite(n)}</small></li>' for a,b,n in RULES)
vid = 'data:video/mp4;base64,'+base64.b64encode((OUT/'ride_portland.mp4').read_bytes()).decode()
lr = {**{r['id']: r for r in rows}, **{r['id']: r for r in json.loads((OUT/'road.json').read_text())}}
def deep(k):
    side = lambda f: uri(Image.open(f).crop((130,40,1240,860)), 900, 88)
    return ''.join(f'<figure><img src="{side(f)}" alt="{k}, {t}"><figcaption><b>{t}</b> · {k} {lr[k]["name"]["zh"]}, {cm:.0f} cm deep</figcaption></figure>' for f, t, cm in ((FR/f'thin/{k}n1.jpg','Before',26),(FR/f'{k}n1.jpg','Now',lr[k]['depth']*100)))
THICK = f'''<h2>How thick the boxes are</h2><p>Every lightbox used to be 26 cm deep, even an 8 m billboard. Now bigger boxes are deeper: about 25 cm for a small panel, 30 to 40 cm for most boards, and 60 cm at most. Flat boards over shop doors did not change.</p>
<div class="two pairs">{deep('R09')}{deep('L01')}</div>
<ul><li><b>Two hotel price boards</b> ({cite(8)}): worked out from their corners, they are about 12% and 14% as deep as they are tall. That is 24 to 27 cm for a 2 m board.</li><li><b>A net café board</b> ({cite(10)}): roughly 50 cm deep for a board 2.9 m wide. This is a rough reading from a small photo, so ours is thinner at 34 cm.</li><li><b>Hong Kong rules</b> for signs built as minor works allow up to 30 cm for <a href="https://www.bd.gov.hk/en/building-works/minor-works/minor-works-items/index_mwcs_item3_16.html">signs up to 1 m²</a> and 60 cm for <a href="https://www.bd.gov.hk/en/building-works/minor-works/minor-works-items/index_mwcs_item2_18.html">larger ones</a>. These are limits, not typical sizes, and older signs did not always follow them.</li></ul>'''
CSS += '.pairs img{aspect-ratio:auto;object-fit:contain}'
hotel = Image.open(REF/'08.jpg').convert('RGB').crop((140,40,960,768)); pave = lambda f: uri(Image.open(f).crop((260,40,1100,830)), 900, 88)
SIDES = f'''<h2>Glowing sides</h2><p>On the real price boards the sides are white plastic too, so they light up with the front. Ours do the same now, on both hotel price boards. Other lightboxes keep metal sides, because our photos do not show enough of theirs.</p>
<div class="grid3 pairs"><figure><img src="{uri(hotel)}" alt="Real price boards"><figcaption><b>Real boards.</b> {cite(8)}</figcaption></figure><figure><img src="{pave(FR/'metal/L07n1.jpg')}" alt="L07 with metal sides"><figcaption><b>Before</b> · L07, metal sides</figcaption></figure><figure><img src="{pave(FR/'L07n1.jpg')}" alt="L07 with glowing sides"><figcaption><b>Now</b> · L07, glowing sides</figcaption></figure></div>'''
H = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign layout and lightboxes</title><style>{CSS}</style></head><body><main>
<h1>Chaotic order: sign layout and lightboxes</h1><p>A new way to hang signs along a street, and 27 lightboxes to mix with the neon. 24 December 2026.</p>
<figure><video controls autoplay muted loop playsinline src="{vid}"></video><figcaption>A ride along the test street, seen from the upper deck. {len(hang)} signs hang over 100 m: {neon} neon and {len(hang)-neon} lightboxes. Buildings and shops are still plain stand-ins.</figcaption></figure>
<h2>Next to the real street</h2><div class="two"><figure><img src="{uri(Image.open(REF/'02.jpg'))}" alt="Portland Street in 2008"><figcaption><b>Portland Street, Mong Kok.</b> {cite(2)}</figcaption></figure><figure><img src="{fr('portland_photo')}" alt="New layout"><figcaption><b>New layout,</b> from about the same standing point</figcaption></figure><figure><img src="{fr('before_photo')}" alt="First layout"><figcaption><b>My first layout,</b> same view. One sign per slot, left and right in turn</figcaption></figure><figure><img src="{fr('portland_day')}" alt="New layout by day"><figcaption><b>New layout by day</b></figcaption></figure></div>
<h2>What was wrong</h2><p>I marked every sign in two photos of that corner, then measured our street with the same ruler. The first layout showed half as many signs and left the view too open.</p>
<div class="wrap"><table><thead><tr><th></th><th>Photo 2007</th><th>Photo 2008</th><th>First layout</th><th>New layout</th></tr></thead><tbody>{T}</tbody></table></div>
<p><small>Measured above the horizon. The new layout is the average of five points along the street. Signs in the photos were marked by eye, so small distant ones are missed. That is one reason our count is higher.</small></p>
<h2>The rules behind the chaos</h2><p>These come from three dated views of the same corner and other streets nearby. The generator follows them.</p><ol><li><b>Signs stick out only between two shops.</b> They are never fixed in front of a shop’s own board. <small>Owner’s rule, 24 December 2026</small></li>{R}</ol>
<p><b>Added for the game:</b> signs over the road stay at least 5.8 m up so the bus passes under. Signs over the pavement stay above 2.8 m. No sign runs through another.</p>
<div class="two"><figure><img src="{uri(Image.open(REF/'09.jpg'))}" alt="The corner by day in 2006"><figcaption><b>The same corner by day.</b> {cite(9)}</figcaption></figure><figure><img src="{fr('portland_low')}" alt="New layout from the pavement"><figcaption><b>New layout from the pavement</b></figcaption></figure></div>
<section><h2>27 lightboxes in nine families</h2><p>A lightbox is a printed plastic face with white tubes behind it. The print glows, and black letters stay dark. The white differs a little from box to box, because old plastic turns yellow.</p>
<div class="bar"><button data-v="n" aria-pressed="true">Night</button><button data-v="s" aria-pressed="false">From the pavement</button><button data-v="d" aria-pressed="false">Day, switched off</button></div>{fam}</section>
{THICK}
{SIDES}
<h2>Making more</h2><p>The generator can make more of every neon sign and lightbox, except the curved canopy and the chain panels. Each new one gets its own shop name and colours. The test street already uses some of the {len(more)} extra ones.</p>
<pre>tools/city/neon/signs.py --more 2      two more of each sign, new names and colours
tools/city/neon/layout.py portland --seed 7     hang them along another street
tools/city/neon/neon.sh street         try 80 streets, keep the closest to the photos, render it
tools/city/neon/neon.sh                draw, check and render everything</pre>
<h2>What is ours, and what is unsure</h2><ul><li><b>Invented:</b> all shop names, prices and exact designs. Phone numbers have seven digits and start with 0, so they look old and reach nobody.</li><li><b>Sizes and distances</b> are estimates from photos.</li><li><b>One kind of street:</b> the rules come mostly from Portland Street, about two lanes wide. Wide roads follow <a href="NATHAN_ROAD_AND_LIGHTING.html">their own settings</a>.</li><li><b>Two photos have no date:</b> they support the net café, the beauty board, the red café band, the bookshop column and two chain panels.</li><li><b>Lighting:</b> the street is lit with the effects the game has now. <a href="NATHAN_ROAD_AND_LIGHTING.html">See the comparison</a>.</li><li><b>Fonts</b> are Mac system fonts for now.</li></ul>
<h2>Photo sources</h2><p>Reference only, from Wikimedia Commons. Most are cropped to the signs.</p><ul>{''.join(f'<li><a href="{r["page"]}">{r["file"].rsplit(".",1)[0]}</a>, {r["when"]}, {r["by"]}, {r["licence"]}</li>' for r in src.values())}</ul>
</main><script>const q=s=>[...document.querySelectorAll(s)];q('[data-v]').forEach(b=>b.onclick=()=>{{const v=b.dataset.v;q('[data-v]').forEach(x=>x.setAttribute('aria-pressed',x==b));document.body.classList.toggle('day',v=='d');q('.sign img').forEach(i=>i.hidden=!i.classList.contains(v))}})</script></body></html>'''
out = ROOT/'docs/SIGN_LAYOUT_AND_LIGHTBOXES.html'; out.write_text(H); print(out, f'{len(H)/1e6:.1f} MB'); print({k: round(v,2) for k,v in new.items()}, old)
