"""Try the shop windows on real streets of the city: which shop goes on which storefront. A trial for review, not part of the game.

  python tools/city/windows/town.py      write captures/windows/town.json, then run town.gd

What a storefront sells, in this order: the shop-by-shop record (two blocks), a place on the map close to the front, or a guess by the city's mix.
"""
import collections, glob, json, math, random, sys, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import need, shop_types
from windows import WIN, PART_OF, count
ROOT = Path(__file__).resolve().parents[3]; OUT = ROOT/'captures/windows/town.json'
LAT, LON = 22.2858, 114.1515; ML = 111320; MX = ML*math.cos(math.radians(LAT)); REACH = 55
xy = lambda la, lo: ((lo-LON)*MX, -(la-LAT)*ML)
# name on the map, where to look (None: the densest stretch), why this street
STREETS = [('ko_shing', 'Ko Shing Street', ('block_-7_-2','block_-7_-3'), None), ('queens_west', 'Queen\'s Road West', ('block_-7_-2',), None), ('hollywood', 'Hollywood Road', ('block_-2_1','block_-3_1'), None),
           ('aberdeen', 'Aberdeen Street', ('block_1_2',), None), ('des_voeux', 'Des Voeux Road Central', ('block_0_-1','block_0_-2','block_-1_-1'), None), ('staunton', 'Staunton Street', ('block_1_4','block_0_3','block_1_3'), None),
           ('lockhart', 'Lockhart Road', None, (2060, 847))]
def street_names():
    """The street in front of each storefront: the nearest named road on the map that runs along the wall."""
    at, grid, out, C = {}, collections.defaultdict(list), {}, 40
    for _, e in ET.iterparse(ROOT/'tools/map_source/sheung_wan.osm'):
        if e.tag == 'node': at[e.get('id')] = xy(float(e.get('lat')), float(e.get('lon')))
        elif e.tag == 'way':
            t = {k.get('k'): k.get('v') for k in e.findall('tag')}; p = [at[n.get('ref')] for n in e.findall('nd') if n.get('ref') in at]
            if 'highway' not in t or 'name' not in t: continue
            for a, b in zip(p, p[1:]):
                m = max(1, int(math.dist(a, b)/20))
                for c in {(int((a[0]+(b[0]-a[0])*i/m)//C), int((a[1]+(b[1]-a[1])*i/m)//C)) for i in range(m+1)}: grid[c].append((t.get('name:en') or t['name'], a, b))
    for f in sorted(glob.glob(str(ROOT/'assets/city/frontage/*_sockets.json'))):
        for s in json.loads(Path(f).read_text())['sockets']:
            k = [x for x in s['kerb_dist'] if x is not None]
            if not k or min(k) > 8 or s['width'] < 2.5: continue
            x, z = (s['origin'][i]+s['axis'][i]*s['width']/2+s['normal'][i]*(min(k)+2) for i in (0, 2)); best = (14, None)
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    for n, a, b in grid.get((int(x//C)+i, int(z//C)+j), ()):
                        d = (b[0]-a[0], b[1]-a[1]); L = d[0]**2+d[1]**2 or 1e-9; t = max(0, min(1, ((x-a[0])*d[0]+(z-a[1])*d[1])/L)); r = math.hypot(x-a[0]-t*d[0], z-a[1]-t*d[1])
                        if r < best[0] and abs(d[0]*s['axis'][0]+d[1]*s['axis'][2])/math.sqrt(L) > .85: best = (r, n)
            if best[1]: out[s['socket_id']] = (Path(f).name[:-13], best[1])
    return out
def osm_places():
    """Ground-floor places drawn as points: shops drawn as outlines have no known front, so they are left out."""
    ix, o = shop_types.index('osm'), []
    for _, e in ET.iterparse(ROOT/'tools/map_source/sheung_wan.osm'):
        if e.tag != 'node': continue
        t = {k.get('k'): k.get('v') for k in e.findall('tag')}; w = [f'{k}={t[k]}' for k in ('shop','amenity','office','tourism','leisure','healthcare') if k in t]; hit = next((ix[x] for x in w if x in ix), None)
        lv = (t.get('level') or t.get('floor') or t.get('addr:floor') or '0').split(';')[0].upper()
        if hit and lv in ('0','G','GF','G/F','UG','LG','0.0'): o.append((hit, t.get('cuisine',''), xy(float(e.get('lat')), float(e.get('lon')))))
    return o
CUISINE = (('dimsum',('dim_sum','cantonese','chinese','dumpling')),('sushi',('japanese','sushi','ramen')),('italian',('italian','pizza')),('burger',('burger',)),('restaurant',('seafood','fish')),('noodle',('noodle','congee')),('roast',('roast','bbq','barbecue')))
def window_of(hit, cuisine, r):
    """The drawn window for a type, or None when we have none for it."""
    if hit in ('restaurant','fast_food'):
        for k, ws in CUISINE:
            if any(w in cuisine for w in ws): return k
        if hit == 'fast_food' or cuisine: return None      # a known kitchen that we have not drawn, for example Thai
        return r.choices(list(need.RESTAURANTS), need.RESTAURANTS.values())[0]
    return hit if hit in WIN else None
def main():
    street = street_names(); S = {}
    for f in sorted(glob.glob(str(ROOT/'assets/city/frontage/*_sockets.json'))):
        for s in json.loads(Path(f).read_text())['sockets']:
            k = [x for x in s['kerb_dist'] if x is not None]
            if k and min(k) <= 8 and s['width'] >= 2.5: s['block'] = Path(f).name[:-13]; s['kerb'] = min(k); S[s['socket_id']] = s
    rec = {}
    for b in need.SURVEYED: rec.update(json.loads((ROOT/f'tools/source/city/frontage/{b}.json').read_text())['sides'])
    places = osm_places(); T = need.table()['rows']; mix = {k: T[k]['windows'] for k in T if k in WIN and k != 'restaurant'}; mix.update({k: T['restaurant']['windows']*x for k, x in need.RESTAURANTS.items()})
    turn, out = collections.Counter(), []; cx = shop_types.index('census')
    for key, name, blocks, at in STREETS:
        mid = lambda s: (s['origin'][0]+s['axis'][0]*s['width']/2, s['origin'][2]+s['axis'][2]*s['width']/2)
        if at: mine = [s for s in S.values() if abs(mid(s)[0]-at[0]) < REACH and abs(mid(s)[1]-at[1]) < 16 and abs(s['axis'][0]) > .9]; a = min(mine, key=lambda s: math.dist(mid(s), at))
        else:
            all_ = [s for i, s in S.items() if street.get(i, (0,0))[1] == name and s['block'] in blocks]; close = lambda s: [q for q in all_ if math.dist(mid(s), mid(q)) < REACH]
            a = max(all_, key=lambda s: sum(q['width'] for q in close(s))); mine = close(a)
        r = random.Random(key); units, last = [], None; mine.sort(key=lambda s: (s['normal'][0]*a['normal'][0]+s['normal'][2]*a['normal'][2] < 0, mid(s)[0]*a['axis'][0]+mid(s)[1]*a['axis'][2]))
        for s in mine:
            known = rec.get(s['socket_id']); bays = known['bays'] if known else [dict({'from': p, 'to': q}, kind='bay') for p, q in zip(s['bays'], s['bays'][1:])]
            for b in bays:
                w = b['to']-b['from']; m = (b['from']+b['to'])/2; i = min(len(s['z_base'])-1, max(0, sum(1 for x in s['bays'][1:-1] if x < m))); u = dict(socket=s['socket_id'], w=round(w, 2), base=s['z_base'][i], base_all=[min(s['z_base']), max(s['z_base'])], top=s['shop_top'], kerb=s['kerb'], n=s['normal'], a=s['axis'], x=s['origin'][0]+s['axis'][0]*m, z=s['origin'][2]+s['axis'][2]*m, first=s['origin'][0:1]+s['origin'][2:], win=None)
                if b['kind'] in ('stair','lobby','wall','garage'): u['why'] = 'not a shop'; units.append(u); continue
                if b['kind'] == 'shop': u['from'] = 'record'; u['type'] = cx.get(b['trade'], b['trade']); k = window_of(u['type'], '', r)
                else:
                    near = min(places, key=lambda p: math.dist(p[2], (u['x']-u['n'][0]*3, u['z']-u['n'][2]*3)))
                    if math.dist(near[2], (u['x']-u['n'][0]*3, u['z']-u['n'][2]*3)) < 6: places.remove(near); u['from'] = 'map'; u['type'] = near[0]; k = window_of(near[0], near[1], r); u['type'] += ' '+near[1] if near[0] in ('restaurant','fast_food') and near[1] else ''
                    else:
                        u['from'] = 'guess'
                        while True:
                            k = r.choices(list(mix), mix.values())[0]
                            if k != last: break
                        u['type'] = k
                if k is None: u['why'] = 'no window drawn for this type'
                elif w < 2.2: u['why'] = 'too narrow'
                else: u['win'] = k; u['v'] = turn[k] % count(k); turn[k] += 1; last = k
                units.append(u)
        out.append(dict(key=key, name=name, blocks=sorted({s['block'] for s in mine}), anchor=dict(x=mid(a)[0], z=mid(a)[1], n=a['normal'], a=a['axis'], base=sum(a['z_base'])/len(a['z_base']), kerb=a['kerb']), units=units))
        c = collections.Counter(u.get('why','window') for u in units); print(f"{name:26} fronts {len(mine):3} units {len(units):3} {dict(c)} from {dict(collections.Counter(u.get('from') for u in units if u['win']))}")
    OUT.write_text(json.dumps(out, indent=1))
if __name__ == '__main__': main()
