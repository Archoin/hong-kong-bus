"""How many kinds of shop window does the city need, and how many versions of each?

  python tools/city/windows/need.py      write tools/source/city/window_need.json and print the table

Two sources. The street survey knows every shop front of two blocks, with its type. OpenStreetMap knows the types from
Sai Ying Pun to Central, but it misses many small shops and lists famous places more often. Neither is complete, so the numbers are estimates:
  fronts  = metres of building front along the streets  x  shop fronts per metre in the surveyed blocks  x  DENSITY
  type    = its share, OpenStreetMap for most streets and the survey for the dried goods streets
"""
import collections, glob, json, math, sys, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from shop_types import TYPES, SKIP, census, index
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'tools/source/city/window_need.json'
SURVEYED = ('block_-7_-2', 'block_-7_-3')
DENSITY = .6        # GUESS: the surveyed blocks are a busy old shopping area. Hills, housing and office streets have far fewer shops
DRIED_STREETS = .08 # GUESS: share of all fronts that stand in the dried goods streets west of Sheung Wan
BOX = (22.2805, 114.1430, 22.2905, 114.1630)      # south, west, north, east: Sai Ying Pun to Central. The map of the whole north shore has no shops in it
# what stands behind the glass. plain: chains and buildings without a shop window to paint. Chains keep a realistic front, as agreed for the signs
PLAIN = {'bank','convenience','supermarket','hotel','mall','fast_food','garage','market_stall'}
CHAIN = {'cafe': .25, 'bakery': .3, 'pharmacy': .4, 'cosmetics': .6, 'fashion': .4, 'optician': .3, 'electronics': .3, 'jewellery': .4, 'property': .5}   # GUESS: share run by chains
RESTAURANTS = {'dimsum': .30, 'sushi': .25, 'italian': .20, 'restaurant': .15, 'burger': .10}   # GUESS: which window a restaurant gets. 'restaurant' is the seafood one. Near the map: of 264 places about 20 are Japanese, 18 Chinese, 15 Italian and 3 sell burgers, but 122 have no cuisine
JOKE_REPEATS = 25   # one joke may turn up this often in the whole city. Random settings make each one look different
def fronts():
    f = {Path(p).name[:-13]: json.loads(Path(p).read_text())['sockets'] for p in glob.glob(str(ROOT/'assets/city/frontage/*_sockets.json'))}
    m = lambda bs: sum(q['width'] for b in bs for q in f[b] if q['width'] >= 2.5 and q['kerb_dist'] and min(q['kerb_dist']) <= 8)
    return m(f), m(SURVEYED), len(f)
def osm():
    """Ground floor places in the mapped area. Anything marked as upstairs or in a basement is left out."""
    c, ix, up, at = collections.Counter(), index('osm'), 0, {}
    for _, e in ET.iterparse(ROOT/'tools/map_source/sheung_wan.osm'):
        if e.tag not in ('node','way','relation'): continue
        if e.tag == 'node': at[e.get('id')] = (float(e.get('lat')), float(e.get('lon')))
        t = {k.get('k'): k.get('v') for k in e.findall('tag')}; nd = [n.get('ref') for n in e.findall('nd')]; p = at.get(e.get('id') if e.tag == 'node' else (nd[0] if nd else None)); e.clear()
        w = [f'{k}={t[k]}' for k in ('shop','amenity','office','tourism','leisure','healthcare') if k in t]; hit = next((ix[x] for x in w if x in ix), None)
        if not hit or not p or not (BOX[0] < p[0] < BOX[2] and BOX[1] < p[1] < BOX[3]): continue
        lv = (t.get('level') or t.get('floor') or t.get('addr:floor') or '0').split(';')[0].upper()
        if lv not in ('0','G','GF','G/F','UG','LG','0.0'): up += 1; continue
        cu = t.get('cuisine','')
        if hit == 'restaurant' and any(x in cu for x in ('noodle','congee')): hit = 'noodle'
        if hit == 'restaurant' and any(x in cu for x in ('roast','bbq','barbecue')): hit = 'roast'
        if hit == 'restaurant' and any(x in cu for x in ('dessert','ice_cream','bubble')): hit = 'dessert'
        c[hit] += 1
    return c, up
def table():
    allm, seen, blocks = fronts(); shops = census()[0]; o, up = osm(); per = sum(shops.values())/seen; n = allm*per*DENSITY; tot, st = sum(o.values()), sum(shops.values()); rows = {}
    for k, v in TYPES.items():
        city = n*((1-DRIED_STREETS)*o[k]/tot+DRIED_STREETS*shops[k]/st); local = 0 if k in PLAIN else city*(1-CHAIN.get(k, 0))
        rows[k] = dict(en=v['en'], zh=v['zh'], group=v['group'], osm=o[k], survey=shops[k], fronts=round(city), windows=round(local), jokes=0 if k in PLAIN else max(1, math.ceil(local/JOKE_REPEATS)))
    return dict(metres=round(allm), surveyed_metres=round(seen), blocks=blocks, per_100m=round(per*100, 1), total=round(n), osm=tot, upstairs=up, rows=rows)
if __name__ == '__main__':
    t = table(); OUT.write_text(json.dumps(t, ensure_ascii=False, indent=1)+'\n'); print({k: v for k, v in t.items() if k != 'rows'})
    for k, r in sorted(t['rows'].items(), key=lambda x: -x[1]['fronts']): print(f"{k:14}{r['osm']:5}{r['survey']:4}{r['fronts']:6}{r['windows']:6}{r['jokes']:4}")
    print('types', sum(1 for r in t['rows'].values() if r['jokes']), 'jokes', sum(r['jokes'] for r in t['rows'].values()))
