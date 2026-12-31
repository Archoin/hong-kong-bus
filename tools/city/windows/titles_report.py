"""Writes docs/SHOP_TITLES.html: how shop titles are made now, what real ones do, and the proposal. Run titles.py --sheet, titles.py block_1_3 and titles.gd first."""
import base64, html, io, json, sys, urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/windows/stores'; REF = ROOT/'docs/research/windows'; sys.path.insert(0, str(ROOT/'tools/city/neon'))
from page import CSS
def uri(im, w, q=76): im = im.convert('RGB'); im = im.resize((w, round(w*im.height/im.width)), Image.LANCZOS) if w < im.width else im; f = io.BytesIO(); im.save(f, 'WEBP', quality=q, method=4); return 'data:image/webp;base64,'+base64.b64encode(f.getvalue()).decode()
C = 'https://commons.wikimedia.org/wiki/File:'
# name of the shot, part of the picture to show, heading, what changed
CASES = [('57',(0,.05,1,.80),'New: a bar on a corner','淨飲雙計, DRINKS ONLY, PAY DOUBLE. One dark band runs round both corners. The side streets get the name in plain letters.'),
 ('2',(.1,.08,1,.82),'New: a bar on a steep street','收唔到, NO SIGNAL. The band steps up with the openings. The title tells the joke once; the second board and the awnings say what is poured.'),
 ('70',(.1,0,1,.86),'New: a burger shop, three windows on a slope','包青天, JUDGE BUN, on small light boxes. Next door stays a classic roast meat shop.'),
 ('46',(.14,.22,.86,.70),'Classic: a noodle shop, three windows in a line','One lit box over all three windows, the name once, two dishes at each end.'),
 ('47',(0,.0,1,.80),'Classic: a seafood restaurant on a corner','One long neon title over both main windows, carried round to the side street.'),
 ('rowA',(0,.1,1,1),'Classic and new, looking uphill','Roast meat and seafood stay classic, the café after them is new.')]
# close-ups of new titles: shop number on Peel Street
NEAR = [2, 57, 11, 28, 23, 43, 30, 73, 56, 55, 14, 33, 27, 67]
FLAT = [('28','day','New: letters with a line inside'),('47','day','Classic: neon tubes'),('30','day','New: rounded letters'),('55','day','New: handwriting')]
OLD = [('47','night','Seafood restaurant'),('12','night','Herbal medicine shop'),('6','night','Restaurant'),('12','day','The herbal medicine shop')]
F = lambda s: C+urllib.parse.quote(s, safe='_-.,')
NEWREF = [('One strong colour across the front, white letters with a line inside, a tiny second line','slim','Bistro, Pound Lane, January 2021','Tuckbias Zsemi, CC BY-SA 4.0',F('HK_SW_上環_Sheung_Wan_磅巷_Pound_Lane_shop_Bouillon_Bistro_Parisien_Restaurant_January_2021_SS2_01.jpg')),
 ('Rounded letters with warm light, set to one side on navy','halo','Café, Shelley Street, January 2025','ZEWIA dumlwp TELEAM, CC0',F('HK_中環_Central_蘇豪_SoHo_些利街_Shelley_Street_shop_Amo-Ago_January_2025_R12S_09.jpg')),
 ('A big red signature on black, small words under it','script','Pizza shop, Hollywood Road, March 2024','SAISOU 853 MKIWMA, CC0',F("HK_中環_Central_蘇豪區_SOHO_荷李活道_Hollywood_Road_Sonny's_Pizza_night_March_2024_R12S_01.jpg")),
 ('White hand-cut letters on small dark tiles','hand','Café, Possession Street, July 2024','PIEEOM MKA 100 HArwm, CC0',F("HK_SW_上環_Sheung_Wan_水坑口街_Possession_Street_皇后大道西_Queen's_Road_Central_shop_DeTour_Cafe_July_2024_R12S_01.jpg")),
 ('Large serif letters on white with a half sun','sun','Café, Shelley Street, January 2025','ZEWIA dumlwp TELEAM, CC0',F('HK_中環_Central_蘇豪_SoHo_些利街_Shelley_Street_shop_Barista_Coffee_Company_January_2025_R12S.jpg')),
 ('A pink line drawing in light beside plain white Chinese letters','line','Bakery, Ning Po Street, June 2024','Lioobd HAOEU minga, CC0',F('HK_佐敦_Jordan_寧波街_Ning_Po_Street_name_sign_n_shop_bakery_June_2024_R12S_01.jpg')),
 ('Several small light boxes in different colours instead of one board','cluster','Restaurant, North Street, July 2023','Luoywo Huandgaum 663, CC BY-SA 4.0',F('HK_堅尼地城_Kennedy_Town_北街_29-31_North_Street_鴻利樓_Hung_Lee_Building_shop_阿元來了_Restaurant_July_2023_Px3.jpg')),
 ('One huge word over the full height, on black','slab','Barbecue shop, Third Street, September 2024','POAM LOMSIEH, CC0',F('HK_SYP_西營盤_Sai_Ying_Pun_第三街_133_Third_Street_Fung_Sing_Mansion_shop_BBQ_Restaurant_September_2024_R12S.jpg')),
 ('Glowing orange Chinese letters with small typewriter letters below','typed','Restaurant, Elgin Street, March 2024','SAISOU 853 MKIWMA, CC0',F('HK_中環_Central_蘇豪區_SOHO_Elgin_Street_shop_night_March_2024_R12S_08.jpg'))]
NEWREF = [('Loose white handwriting on one bright colour, with a drawing in it','sign','Pet shop, Wellington Street, May 2024','DUSOAM 68 HNWUA, CC0',F('HK_中環_Central_威靈頓街_Wellington_Street_shop_May_2024_R12S_08.jpg')),
 ('Cut metal letters on a pale wall, lit by a spotlight','metal','Wine bar, Lok Ku Road, March 2024','SAISOU 853 MKIWMA, CC0',F('HK_SW_上環_Sheung_Wan_樂古道_Lok_Ku_Road_shop_bar_n_visitors_night_March_2024_R12S.jpg')),
 ('Thick light letters on a brown timber front with mouldings','timber','Shop, Shelley Street, January 2025','ZEWIA dumlwp TELEAM, CC0',F('HK_中環_Central_蘇豪_SoHo_些利街_Shelley_Street_shop_Vission_January_2025_R12S.jpg'))]+NEWREF
CLASSIC = [('lightbox','Lit plastic box','noodles, laundry, roast meat, clinic','noodle shop, Hillier Street, 2011',C+'HK_Sheung_Wan_%E7%A6%A7%E5%88%A9%E8%A1%97_Hillier_Street_San_Kee_noodle_shop_August_2011.jpg'),
 ('raised','Thick raised letters','dried seafood, herbs, tea. Often read from right to left','glass shop, Queen’s Road West, 2010',C+'HK_Sheung_Wan_%E5%8D%80%E5%BB%BA%E5%85%AC%E5%AD%97%E9%AB%94_Kung_Wo_Glass_Co_shop_sign_Queen%27s_Road_West.JPG'),
 ('gold','Gold on dark wood','jewellery, clocks, old restaurants','trading company, New Street, 2014',C+'HK_%E4%B8%8A%E7%92%B0%E6%96%B0%E8%A1%97_Sheung_Wan_2-8_New_Street_Sunday_morning_New_Mansion_shop_Kwong_Tai_Company_Sep-2014.jpg'),
 ('printed','Printed strip with goods. It is print, so it stays flat','grocery, money exchange, bakery','mini supermarket, New Street, 2011',C+'HK_Sheung_Wan_%E4%B8%8A%E7%92%B0_%E6%96%B0%E8%A1%97_New_Street_4-6_Po_Yan_Street_shop_Mini_Supermarket_Jan-2011.jpg'),
 ('box','Glowing box letters','café, clocks, laundry','snack shop, Des Voeux Road West, 2012',C+'HK_Sai_Ying_Pun_Des_Voeux_Road_West_evening_Medal_Court_shop_759_Store_VanGo_July-2012.JPG'),
 ('neon','Neon tubes on a dark box','seafood, café, dim sum','our own neon study, pre-2010 look',None),
 ('pub','Painted timber, gold letters','bars, wine','pub, Elgin Street, 2007',C+'HK_Central_Elgin_Street_McSorley_s_Guinness_Beer.JPG')]
REFS = [('herbs_b',(60,185,960,400),'One red board runs over both windows. The name stands once.'),('noodle_a.png',(30,50,900,490),'On Peel Street itself. Brush letters fill the board.'),('noodle_c.png',(0,0,500,255),'Raised gold letters in two sizes.')]
PUNS = [('HK01: 36 restaurants with food puns in their names','https://www.hk01.com/'+urllib.parse.quote('食玩買/635308/全港36間玩食字餐廳-港原味-講完未-何蘭正-料理農務玩味十足')),('A Hong Kong student study of how shop names play with language','https://linguistic-features-2016-cityu.blogspot.com/p/r-esearch-themes-linguistic-features.html')]
src = {r['id']: r for r in json.loads((REF/'sources.json').read_text())}
def ref(f): p = REF/(f if '.' in f else f+'.jpg'); return p
def shot(k):
    n, d, w, box = k; im = Image.open(OUT/f'titles/shots/{n}_{d}_{w}.png'); return uri(im.crop([round(b*s) for b, s in zip(box, (im.width, im.height)*2)]), 1000)
SH = json.loads((OUT/'titles_block_1_3.json').read_text())['titles']; BY = {t['n']: t for t in SH}; SHEET = {w['way']: w for w in json.loads((OUT/'titles_sheet.json').read_text())}
keys = [(c[0], d, w, c[1]) for c in CASES for d in ('day','night') for w in ('old','new')]+[(f'{n}_near', d, 'new', (.06,.16,.94,.86)) for n in NEAR for d in ('day','night')]
with ThreadPoolExecutor(6) as p: P = {'_'.join(k[:3]): u for k, u in zip(keys, p.map(shot, keys))}
bumps = ''.join(f'<article><h3>{x}</h3><div class="pair"><figure><img src="{shot((n+"_near",d,"flat",(.08,.22,.92,.80)))}" alt="Flat"><figcaption>Flat picture only</figcaption></figure><figure><img src="{shot((n+"_near",d,"new",(.08,.22,.92,.80)))}" alt="With relief"><figcaption>With the normal map</figcaption></figure></div></article>' for n, d, x in FLAT)
olds = ''.join(f'<figure><img src="{shot((n+"_near",d,"new",(.06,.16,.94,.86)))}" alt=""><figcaption>{x}, by {d}</figcaption></figure>' for n, d, x in OLD)
near = ''.join(f'<figure><img data-k="{n}_near" data-w="new" alt="{BY[n]["en"]}"><figcaption><b lang="zh-HK">{BY[n]["zh"]}</b> <b>{BY[n]["en"]}</b>. {html.escape(BY[n]["why"])}</figcaption></figure>' for n in NEAR)
def way(k): o = SHEET[k]; im = lambda d: uri(Image.open(OUT/f'titles/way_{k}_{d}.png').resize((840,178), Image.LANCZOS), 840, 82); return {f'{k}_day': im('day'), f'{k}_night': im('night' if o['night'] else 'day')}
W = {}
for x in SHEET: W |= way(x)
def refs():
    o = ''
    for f, box, t in REFS: s = src[f.split('.')[0]]; o += f'<figure><img src="{uri(Image.open(ref(f)).crop(box), 640)}" alt=""><figcaption>{t} <a href="{html.escape(s["page"])}">Photo</a>: {html.escape(s["by"].replace("User:",""))}, {s["date"][:7]}, {s["licence"]}, cropped.</figcaption></figure>'
    return o
link = lambda L: ''.join(f'<li><a href="{html.escape(u)}">{html.escape(t)}</a></li>' for t, u in L)
cases = ''.join(f'<article><h3>{t}</h3><p>{x}</p><div class="pair"><figure><img data-k="{n}" data-w="old" alt="Before"><figcaption>Now</figcaption></figure><figure><img data-k="{n}" data-w="new" alt="After"><figcaption>Proposed</figcaption></figure></div></article>' for n, _, t, x in CASES)
new_ways = ''.join(f'<figure><img data-way="{k}" alt="{t}"><figcaption>{t}. <a href="{html.escape(u)}">See the photo</a>: {r}. {by}.</figcaption></figure>' for t, k, r, by, u in NEWREF)+'<figure><img data-way="chart" alt="Eye chart"><figcaption>An eye chart, for the optician only. This one is our own idea, not from a photo.</figcaption></figure>'
old_ways = ''.join(f'<figure><img data-way="{k}" alt="{t}"><figcaption><b>{t}</b>. For {use}. After: '+(f'<a href="{html.escape(u)}">{r}</a>' if u else r)+'.</figcaption></figure>' for k, t, use, r, u in CLASSIC)
TRADES = {'burger':'Burgers','bar':'Bars','italian':'Italian','sushi':'Sushi','wine':'Wine','fashion':'Clothes','cafe':'Cafés','bakery':'Bakeries','salon':'Hair salons','optician':'Opticians','dimsum':'Dim sum','noodle':'Noodles','laundry':'Laundries','tea':'Tea','grocery':'Groceries','antiques':'Antiques'}
from titles_new import FIRST, NOT
POOL = json.loads((OUT/'titles_pool.json').read_text()); assert not {x['zh'] for x in POOL} & set(NOT); seen = {z for v in FIRST.values() for z in v}; fresh = sum(x['zh'] not in seen for x in POOL)
with ThreadPoolExecutor(6) as p: PIC = list(p.map(lambda x: uri(Image.open(ROOT/'captures/windows'/(x['pic']+'_day.png')).resize((660,163), Image.LANCZOS), 660, 80), POOL))
pool = ''.join(f'<h3>{TRADES[k]}</h3><div class="grid pool">'+''.join(f'<figure><img loading="lazy" src="{u}" alt="{html.escape(x["en"])}"><figcaption><b lang="zh-HK">{x["zh"]}</b>. {html.escape(x["why"])}'+('' if x['zh'] in seen else ' <span class="new">New</span>')+'</figcaption></figure>' for x, u in zip(POOL, PIC) if x['design'] == k)+'</div>' for k in TRADES)
out = ''.join(f'<li><b lang="zh-HK">{z}</b>: {w}.</li>' for z, w in NOT.items())
n_new = sum(t['new'] for t in SH)
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Shop titles</title><style>{CSS}
main{{max-width:1240px;margin:auto;padding:24px 18px 80px}}section{{margin:48px 0}}article{{margin:32px 0}}p{{max-width:75ch}}article p{{margin:4px 0 10px}}figure{{margin:0}}img{{width:100%;display:block;border-radius:6px}}figcaption{{margin-top:6px}}
.pair{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:22px 16px;align-items:start}}.ways{{grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr))}}li{{margin:6px 0;max-width:80ch}}
.pool{{grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));gap:16px 12px}}.pool figcaption{{font-size:.9em}}.new{{border:1px solid currentColor;border-radius:4px;padding:0 5px;font-size:.8em;white-space:nowrap}}h2{{scroll-margin-top:64px}}.bar{{position:sticky;top:0;z-index:2;display:flex;gap:8px;padding:10px 0;background:inherit}}button{{min-height:40px;padding:0 18px}}button[aria-pressed=true]{{outline:2px solid currentColor;font-weight:700}}@media(max-width:700px){{.pair{{grid-template-columns:1fr}}}}</style></head><body><main>
<h1>Shop titles: many more</h1><p>Third version. 點都得 is gone. There are now {len(POOL)} joke titles, {fresh} of them new since the last report, and three more ways to make one. Classic titles are unchanged in style and carry no jokes. The mocks are laid over the real Peel Street block. Nothing in the game has changed.</p>
<div class="bar" role="group" aria-label="Time of day"><button id="day" aria-pressed="true">Day</button><button id="night" aria-pressed="false">Night</button></div>
<section><h2>On Peel Street</h2><p>{n_new} of the {len(SH)} shops with a title on this block are of the new kind, picked at random from the list below. Each tells its joke once.</p><div class="grid ways">{near}</div></section>
<section><h2>All {len(POOL)} joke titles</h2><p>Each is shown on one board, by day. In the street the same name can be made in other ways too.</p>{pool}</section>
<section><h2>Names we do not use</h2><ul>{out}</ul><p>The first check only compared letters, so 點都得 got through. Names are now also compared by sound and for one changed letter, against 7,083 real names from the open map. A web search of the riskiest names found one more clash, 茶煲. Neither check is complete, so a real shop may still have one of these names.</p></section>
<section><h2>Classic titles, no jokes</h2><div class="grid ways">{olds}</div></section>
<section><h2>What the normal map does</h2><p>Both views use the same flat picture. In the second one the game’s own light catches the edges of the letters, so the bright and dark sides move with the sun. Letters stand out about 2 cm, frames about 1 cm.</p>{bumps}</section>
<section><h2>Now and proposed</h2>{cases}</section>
<section><h2>Thirteen new ways to make a title</h2><p>The first three are added now. Twelve follow a photo of a real shop. The photos are linked, not copied, and our names are made up.</p><div class="grid ways">{new_ways}</div></section>
<section><h2>Seven classic ways</h2><div class="grid ways">{old_ways}</div><h3>Real classic titles</h3><div class="grid">{refs()}</div></section>
<section><h2>Who gets which</h2><ul>
<li><b>Always classic:</b> dried seafood, herbs, roast meat, jewellery, clocks, seafood restaurants, money exchange, clinics.</li>
<li><b>Always new:</b> burgers, Italian, clothes, hair salons.</li>
<li><b>Some of each:</b> bars, sushi, wine, cafés, bakeries, opticians, dim sum, noodles, laundries, tea, grocery, antiques.</li>
<li>Two shops side by side never use the same way.</li><li>One shop still has one title, however many windows it has.</li></ul></section>
<section><h2>Where the jokes come from</h2><p>Hong Kong shops do this themselves: a name that sounds like a known phrase, or a Chinese and an English line that say different things. The names here are our own.</p><ul>{link(PUNS)}</ul></section>
<section><h2>Good to know</h2><ul>
<li><b>酒店</b> is the normal word for hotel. That is the joke, but it could be misread from far away.</li>
<li><b>Our own ideas, not from photos:</b> the stepped board on steep streets, the eye chart, and the small drawings.</li>
<li><b>Cost:</b> each title needs a day picture, a normal map, and for glowing ones a night picture. The game now uses one picture. I have not measured what that adds.</li>
<li><b>In these mocks only:</b> the old boards are still underneath, so a thin edge of one shows here and there.</li></ul></section></main>
<script>const P={json.dumps(P)},W={json.dumps(W)};const go=t=>{{document.querySelectorAll('[data-k]').forEach(i=>i.src=P[i.dataset.k+'_'+t+'_'+i.dataset.w]);document.querySelectorAll('[data-way]').forEach(i=>i.src=W[i.dataset.way+'_'+t]);for(const b of ['day','night'])document.getElementById(b).setAttribute('aria-pressed',b===t)}};for(const b of ['day','night'])document.getElementById(b).onclick=()=>go(b);go('day')</script></body></html>"""
(ROOT/'docs/SHOP_TITLES.html').write_text(page); print(round(len(page)/1e6, 1), 'MB')
