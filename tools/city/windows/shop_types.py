"""One list of shop types for the whole game. Everything that names a kind of shop maps to it.

  python tools/city/windows/shop_types.py     check every source and write shop_types.json

Before this file four lists used four sets of words: the shop census ('herbs'), the shop name generator
('driedsea'), the shop kinds in hk_brands.json ('seafood') and the brand guide. 'seafood' even meant dried seafood in
one and a restaurant in another.
"""
import collections, json, xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'tools/source/city/shop_types.json'
# id: Chinese, English, group, census words, sign generator words, hk_brands words, OpenStreetMap tags
T = {
 'dried_seafood': ('海味','Dried seafood','food shop','dried_seafood','driedsea','seafood','shop=seafood_dried'),
 'herbs':         ('藥材','Chinese medicine','health','herbs','','herbs','shop=herbalist shop=health_food healthcare=alternative shop=medical_supply'),
 'tea':           ('茶莊','Tea merchant','food shop','tea','','','shop=tea'),
 'grocery':       ('雜貨','Grocer','food shop','grocery','','','shop=grocery shop=general shop=deli shop=food shop=spices shop=rice shop=frozen_food shop=nuts'),
 'supermarket':   ('超市','Supermarket','food shop','','','','shop=supermarket'),
 'convenience':   ('便利店','Convenience store','food shop','','','','shop=convenience shop=kiosk shop=newsagent'),
 'fruit':         ('生果','Fruit','food shop','fruit','','','shop=greengrocer shop=fruit'),
 'market_stall':  ('街市檔','Butcher and fishmonger','food shop','','','','shop=butcher shop=seafood shop=fishmonger'),
 'bakery':        ('麵包西餅','Bakery','food shop','','','','shop=bakery shop=pastry shop=confectionery shop=chocolate'),
 'wine':          ('酒行','Wine and drinks shop','food shop','','','','shop=wine shop=alcohol shop=beverages shop=water'),
 'cafe':          ('冰室茶餐廳','Hong Kong café','eating','','cafe','cafe','amenity=cafe shop=coffee'),
 'roast':         ('燒臘','Roast meat','eating','','','cafe','cuisine=roast'),
 'noodle':        ('粥麵','Congee and noodles','eating','','noodle','','cuisine=noodle cuisine=congee'),
 'restaurant':    ('酒樓','Restaurant','eating','','seafood chiuchow peking','','amenity=restaurant amenity=food_court'),
 'fast_food':     ('快餐','Fast food','eating','','','','amenity=fast_food'),
 'herbal_tea':    ('涼茶','Herbal tea','eating','','herbal','','shop=herbal_tea'),
 'dessert':       ('糖水小食','Dessert and snacks','eating','','','','amenity=ice_cream shop=bubble_tea cuisine=dessert'),
 'bar':           ('酒吧','Bar','night out','','','','amenity=bar amenity=pub'),
 'nightclub':     ('夜總會','Nightclub and karaoke','night out','','nightclub karaoke club','','amenity=nightclub amenity=karaoke_box amenity=stripclub'),
 'mahjong':       ('麻雀館','Mahjong parlour','night out','','mahjong','','leisure=adult_gaming_centre amenity=gambling'),
 'games':         ('遊戲機桌球網吧','Arcade, billiards, net café','night out','','arcade billiard internet','','leisure=amusement_arcade amenity=internet_cafe'),
 'betting':       ('投注站','Betting shop','night out','','','','shop=bookmaker shop=lottery'),
 'pharmacy':      ('藥房','Pharmacy','health','','pharmacy','','amenity=pharmacy shop=chemist healthcare=pharmacy'),
 'cosmetics':     ('化妝品','Cosmetics','health','','','','shop=cosmetics shop=perfumery'),
 'clinic':        ('診所','Clinic and dentist','health','','clinic dental','','amenity=clinic amenity=doctors amenity=dentist healthcare=clinic healthcare=doctor healthcare=dentist'),
 'optician':      ('眼鏡','Optician','health','','optician','retail','shop=optician shop=hearing_aids'),
 'salon':         ('理髮','Barber and salon','service','','','','shop=hairdresser'),
 'beauty':        ('美容','Beauty','service','','beauty','','shop=beauty shop=tattoo'),
 'massage':       ('足浴桑拿','Massage and sauna','service','','massage sauna','','shop=massage shop=wellness leisure=sauna'),
 'laundry':       ('洗衣','Laundry','service','laundry','','','shop=laundry shop=dry_cleaning'),
 'bank':          ('銀行','Bank','money','bank','','','amenity=bank'),
 'exchange':      ('找換店','Money changer','money','exchange','','exchange','amenity=bureau_de_change shop=money_lender amenity=money_transfer'),
 'pawn':          ('押','Pawn shop','money','','pawn','','shop=pawnbroker'),
 'property':      ('地產','Property agent','money','property','property','','office=estate_agent'),
 'jewellery':     ('金行珠寶','Jeweller','goods','','jewellery','retail','shop=jewelry shop=gold_buyer'),
 'clocks':        ('鐘錶','Clocks and watches','goods','clocks','watch','','shop=watches shop=clocks'),
 'tailor':        ('洋服','Tailor and fabric','goods','','tailor','','shop=tailor shop=fabric shop=sewing'),
 'fashion':       ('服裝','Clothes and shoes','goods','','fashion','','shop=clothes shop=shoes shop=bag shop=fashion_accessories shop=boutique shop=leather'),
 'sports':        ('體育用品','Sports goods','goods','','sports','','shop=sports shop=outdoor shop=bicycle'),
 'electronics':   ('電器電腦','Electrical, phones, cameras','goods','','electric','','shop=electronics shop=mobile_phone shop=computer shop=camera shop=hifi shop=appliance shop=electrical shop=telecommunication shop=photo shop=video'),
 'hardware':      ('五金','Hardware and building materials','goods','hardware','hardware','','shop=hardware shop=doityourself shop=paint shop=trade shop=bathroom_furnishing shop=lighting shop=doors'),
 'home':          ('傢俬家品','Furniture and homeware','goods','','','','shop=furniture shop=houseware shop=interior_decoration shop=kitchen shop=bed shop=carpet shop=variety_store'),
 'stationery':    ('文具印刷','Stationery and printing','goods','stationery','','','shop=stationery shop=copyshop shop=printing'),
 'books':         ('書局','Books and music','goods','','school','','shop=books shop=music shop=musical_instrument'),
 'toys':          ('玩具','Toys and models','goods','','','','shop=toys shop=games shop=model shop=collector'),
 'antiques':      ('古玩','Antiques and art','goods','','','','shop=antiques shop=art tourism=gallery shop=frame'),
 'offerings':     ('香燭紙紮','Incense and paper offerings','goods','','','','shop=religion shop=funeral_directors'),
 'florist':       ('花店','Florist','goods','','','','shop=florist shop=garden_centre'),
 'pets':          ('寵物金魚','Pets and goldfish','goods','','','','shop=pet shop=pet_grooming shop=aquatics'),
 'gifts':         ('禮品','Gifts','goods','','','','shop=gift'),
 'travel':        ('旅行社票務','Travel and tickets','service','','','','shop=travel_agency shop=ticket'),
 'garage':        ('車房','Car repair','service','','','','shop=car_repair shop=car shop=car_parts shop=motorcycle shop=tyres'),
 'hotel':         ('賓館酒店','Hotel and guest house','building','','hotel grand','','tourism=hotel tourism=hostel tourism=guest_house'),
 'mall':          ('商場','Shopping centre','building','','centre','','shop=mall shop=department_store'),
}
KEYS = ('zh','en','group','census','names','brands','osm')
TYPES = {k: dict(zip(KEYS, v)) for k, v in T.items()}
for v in TYPES.values():
    for k in KEYS[3:]: v[k] = v[k].split()
def index(key): return {w: i for i, v in TYPES.items() for w in v[key]}
SKIP = {'shop=yes','shop=no','shop=vacant'}

def census():
    c, left = collections.Counter(), collections.Counter(); ix = index('census')
    for f in sorted((ROOT/'tools/source/city/frontage').glob('*.json')):
        for s in json.loads(f.read_text())['sides'].values():
            for b in s['bays']:
                if b.get('kind', b.get('type')) == 'shop': (c if b['trade'] in ix else left)[ix.get(b['trade'], b['trade'])] += 1
    return c, left
def osm():
    c, left, ix = collections.Counter(), collections.Counter(), index('osm'); bare = 0
    for _, e in ET.iterparse(ROOT/'tools/map_source/sheung_wan.osm'):
        if e.tag not in ('node','way','relation'): continue
        t = {k.get('k'): k.get('v') for k in e.findall('tag')}; e.clear()
        w = [f'{k}={t[k]}' for k in ('shop','amenity','office','tourism','leisure','healthcare') if k in t]
        hit = next((ix[x] for x in w if x in ix), None)
        cu = t.get('cuisine','')
        if hit == 'restaurant' and any(x in cu for x in ('noodle','congee')): hit = 'noodle'
        if hit == 'restaurant' and any(x in cu for x in ('roast','bbq','barbecue')): hit = 'roast'
        if hit: c[hit] += 1
        elif 'shop' in t:
            if 'shop='+t['shop'] in SKIP: bare += 1
            else: left['shop='+t['shop']] += 1
    return c, left, bare
def report():
    import sys; sys.path.insert(0, str(ROOT/'tools/city/neon')); from shop_names import TRADES
    kinds = {s['kind'] for s in json.loads((ROOT/'tools/source/city/facades/hk_brands.json').read_text())['shops']}
    c, cl = census(); o, ol, bare = osm()
    return dict(census=c, census_left=cl, osm=o, osm_left=ol, osm_bare=bare, names_left=sorted(set(TRADES)-set(index('names'))), names_unknown=sorted(set(index('names'))-set(TRADES)),
                brands_left=sorted(kinds-set(index('brands'))), no_name=[k for k, v in TYPES.items() if not v['names']])
if __name__ == '__main__':
    r = report(); OUT.write_text(json.dumps(TYPES, ensure_ascii=False, indent=1)+'\n')
    print(len(TYPES), 'types'); [print(k, dict(v) if hasattr(v,'items') else v) for k, v in r.items()]
