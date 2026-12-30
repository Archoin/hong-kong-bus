"""Prepare the free-roam Blender street kit. Run with .venv-city/bin/python."""
from collections import defaultdict
import market_streets
import corridor_streets
from pathlib import Path
import json
import math
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely import Point, STRtree, Polygon, LineString, box, affinity, prepare
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'captures/street_build'
OUT.mkdir(parents=True, exist_ok=True)
data = json.loads((ROOT / 'assets/map_data/district.json').read_text())
roads = shape(data['carriageway'])
prepare(roads)
walls = STRtree([shape(b['ground_geometry']) for p in sorted((ROOT / 'tools/source/city/blocks').glob('block_*.json'))
                 for b in json.loads(p.read_text())['buildings'] if b.get('ground_geometry')])
names = {
    'Connaught Road West': '干諾道西', 'Connaught Road Central': '干諾道中',
    'Des Voeux Road West': '德輔道西', 'Des Voeux Road Central': '德輔道中',
    "Queen's Road Central": '皇后大道中', "Queen's Road East": '皇后大道東',
    'Hollywood Road': '荷李活道', 'Queensway': '金鐘道', 'Hennessy Road': '軒尼詩道',
    'Pok Fu Lam Road': '薄扶林道', 'Man Kwong Street': '民光街', "Belcher's Street": '卑路乍街',
    'Praya, Kennedy Town': '堅尼地城海旁', 'Robinson Road': '羅便臣道', 'Park Road': '柏道',
    'Lung Wui Road': '龍匯道', 'Harbour Road': '港灣道', 'Garden Road': '花園道',
    'Lung Wo Road': '龍和道', 'Conduit Road': '干德道', 'Kennedy Road': '堅尼地道',
    'Lower Albert Road': '下亞厘畢道',
}
# Public place labels only. Never copy arbitrary commercial TD stop text.
places = {
    'Central Ferry Pier No.3': ('中環三號碼頭', 'Central Pier 3'),
    'Sheung Wan Station': ('上環站', 'Sheung Wan Station'),
    'Man Mo Temple': ('文武廟', 'Man Mo Temple'),
    'Macau Ferry Terminal': ('港澳碼頭', 'Macau Ferry Terminal'),
    'Western Market': ('上環', 'Sheung Wan'),
    'Pacific Place': ('蔚瀾廣場', 'AzureTide Place'),
    'Bank of China Tower': ('維港銀行', 'VHBK'),
    'Central Market': ('中環街市', 'Central Market'),
    'Hong Kong Park': ('香港公園', 'Hong Kong Park'),
}
atlas = Image.new('RGB', (2048, 4096), '#142837')
draw = ImageDraw.Draw(atlas)
white = '#fff9e7'


def caption(x, y, w, h, value, colour, cn=False):
    size = h
    while True:
        font = ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc' if cn else
                                  '/System/Library/Fonts/Helvetica.ttc', size, index=0 if cn else 1)
        l, t, r, b = font.getbbox(value)
        if r-l <= w and b-t <= h:
            break
        size -= 1
    draw.text((x-(l+r)/2, y-(t+b)/2), value, font=font, fill=colour)


def signs(index, row):
    x, y = index % 2 * 1024, index // 2 * 192
    street = row['street']
    zh, en = places.get(row['name'], (names[street], street))
    mini = row['td_stop']['kind'] == 'green_minibus'
    colour = '#057858' if mini else '#be3037'
    routes = row['td_stop']['routes'][:3]
    draw.rectangle((x, y, x+1023, y+191), '#162f40')
    draw.rectangle((x+8, y+8, x+226, y+94), colour)
    caption(x+117, y+51, 204, 46, '小巴' if mini else '巴士', white, True)
    caption(x+364, y+51, 252, 50, zh, white, True)
    caption(x+747, y+51, 474, 49, en, white)
    draw.rectangle((x+8, y+99, x+1014, y+104), '#ffc656')
    draw.rectangle((x+8, y+111, x+508, y+185), '#f9f8ee')
    caption(x+141, y+147, 248, 42, names[street], '#192f44', True)
    caption(x+385, y+147, 239, 33, street, '#192f44')
    draw.rectangle((x+520, y+111, x+1015, y+185), colour)
    caption(x+768, y+148, 470, 52, '   '.join(routes), white)


def local_frame(p, t):
    x, z = p
    a, b = t
    return lambda u, v: (x+a*u+b*v, z+b*u-a*v)


stops = []
for i, row in enumerate(data['roam_stops']):
    signs(i, row)
    p, t = row['curb'][::2], row['tangent'][::2]
    frame = local_frame(p, t)
    # Find the longest clear length on the actual pavement, including the roof.
    site = None
    for length, depth in [(6, 2.0), (4, 1.4), (2.5, 1.2), (1.4, .32), (.72, .18)]:
        for shift in (0, -1.5, 1.5, -3, 3, -5, 5, -6, 6, -7, 7):
            for off in (.5, .1, .9, 1.3, 1.8, 2.3, -.4, -.8, -1.0, -1.15, -1.27, -1.31):
                footprint = Polygon([frame(shift+u*length, off+v*depth) for u, v in
                                     [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)]]).buffer(.04 if depth < .2 else .09)
                if roads.intersects(footprint) or len(walls.query(footprint, predicate='intersects')):
                    continue
                site = [*frame(shift, off), length, depth]
                break
            if site:
                break
        if site:
            break
    stops.append(dict(id=i, site=site, tangent=t, bay=row['position'][::2],
                      mini=row['td_stop']['kind']=='green_minibus'))
    print(i, row['street'], site)

# Painted keep-clear boxes on broad junctions with distinct intersecting roads.
# Use the road union and exclude bays and junctions already covered by another node.
incident = defaultdict(list)
for e in data['edges']:
    if not e.get('underpass'):
        for k in ('i','j'):
            incident[e[k]].append(e)
markings = []
centres = []
bays = [s['bay'] for s in stops]
for k, edges in sorted(incident.items(), key=lambda pair: -len(pair[1])):
    if len(edges) < 3 or len({e['name'] for e in edges if e['name']}) < 2:
        continue
    e = max(edges, key=lambda e: e['width'])
    if e['width'] < 11 or min(q['width'] for q in edges) < 5:
        continue
    x, z = data['nodes'][k][::2]
    if any(math.dist((x,z), c)<24 for c in centres+bays):
        continue
    axis = np.subtract(e['b'][::2], e['a'][::2])
    axis /= np.linalg.norm(axis)
    # Skip forks with no crossing leg.
    cross = [q for q in edges if abs(np.dot(axis, np.subtract(q['b'][::2],q['a'][::2]))) <
             .65*math.dist(q['b'][::2],q['a'][::2])]
    if not cross:
        continue
    a, b = min(8, max(q['width'] for q in cross)*.46), min(8,e['width']*.43)
    outline = box(-a,-b,a,b)
    def place(poly):
        return affinity.affine_transform(poly,[axis[0],axis[1],axis[1],-axis[0],x,z])
    area = place(outline)
    if not roads.covers(area) or len(walls.query(area, predicate='intersects')):
        continue
    centres.append((x,z))
    markings.append(list(area.exterior.coords))
    for sign in (1,-1):
        for n in range(-5,6):
            offset = n*3.3
            line = LineString([(-a,offset-sign*a),(a,offset+sign*a)]).intersection(outline)
            if line.length > .4:
                markings.append(list(place(line).coords))

# Direction arrows on divided roads, retaining OSM way direction for each side.
arrows = []
for way in (174870800, 248056219, 246516465):
    sections = [e for e in data['edges'] if e['osm_id']==way]
    for e in sections[2::5]:
        a,b = e['a'][::2], e['b'][::2]
        t = (np.subtract(b,a)/math.dist(a,b)).tolist()
        origin = local_frame(np.mean([a,b],axis=0),t)
        for lane in (-2.55,2.55):
            p = origin(0,lane)
            if any(math.dist(p,c)<13 for c in centres+bays):
                continue
            f = local_frame(p,t)
            points = [f(u,v) for u,v in [(-2,0),(2,0),(.45,-.68),(2,0),(.45,.68)]]
            if roads.covers(LineString(points).buffer(.2)):
                arrows.append(points)

# A second stripe at busy approaches, offset towards the carriageway.
# These are visual inferences, not a database of statutory parking controls.
approaches = STRtree([Point(c).buffer(18) for c in centres+bays])
for line in data['curb_lines']:
    for a,b in zip(line,line[1:]):
        run = LineString([a,b])
        if run.length < .3 or not len(approaches.query(run,predicate='intersects')):
            continue
        for offset in (.24,-.24):
            parallel = run.offset_curve(offset)
            if not parallel.is_empty and roads.covers(parallel):
                markings.append(list(parallel.coords))
                break

# Keep the final 256px of the wayfinding atlas for gantries.
assert len(stops) <= 40
for i,(zh,en) in enumerate([('中環碼頭','Central Piers'),('中環','Central'),
                            ('金鐘','Admiralty'),('灣仔','Wan Chai')]):
    x = i*512
    draw.rounded_rectangle((x+4,3844,x+507,4091),14,'#07589a',outline=white,width=6)
    caption(x+260,3898,460,73,zh,white,True)
    caption(x+260,3973,462,58,en,white)
    draw.line([(x+256,4017),(x+256,4070)],white,14)
    draw.line([(x+222,4039),(x+256,4070),(x+290,4039)],white,12)
atlas.save(OUT/'signs.png')
atlas = Image.new('RGB',(1024,1024),'#f0ede0')
draw = ImageDraw.Draw(atlas)
for i,(zh,en) in enumerate(market_streets.PLATES):
    y = i*256
    draw.rounded_rectangle((6,y+6,1017,y+249),30,outline='#19242a',width=10)
    caption(512,y+76,960,90,en,'#18252c')
    caption(512,y+187,940,93,zh,'#18252c',True)
atlas.save(OUT/'market_plates.png')
print('Clear sites:',sum(bool(s['site']) for s in stops),'Boxes:',len(centres),'Arrows:',len(arrows))

# Central ferry concourse and Rumsey Street. Read the cached OSM way vertices
# instead of straightening the shoreline or projecting one pier onto another.

osm = ET.parse(ROOT/'tools/map_source/osm_raw/north_shore.osm').getroot()
projection = data['projection']
lon, lat = projection['origin']
nodes = {n.get('id'): ((float(n.get('lon'))-lon)*projection['x_m_per_deg'],
                       (lat-float(n.get('lat')))*projection['z_m_per_deg']) for n in osm.findall('node')}
paths = {int(w.get('id')):LineString([nodes[n.get('ref')] for n in w.findall('nd')])
         for w in osm.findall('way') if int(w.get('id')) in
         (1047369147,174870805,32511520,907227670,913004386)}
walks = []
shelters = [Point(*s['site'][:2]).buffer(s['site'][2]/2+.6) for s in stops if s['site']]
clearance = STRtree(shelters)
def vacant(footprint):
    return (not roads.intersects(footprint) and not len(walls.query(footprint,predicate='intersects'))
            and not len(clearance.query(footprint,predicate='intersects')))

# Cantilever signs have a single verge footing. Exclude bridge approaches,
# stop roofs and surveyed structures from the full span.
gantries = []
obstacles = STRtree([LineString(f['points']).buffer(6) for f in data['flyovers']]+
                    [line.buffer(4) for line in paths.values()]+shelters)
for ways,target,boards in [
    ((25156733,), (415,-205), [0,1]),
    ((494702729,494492238,494229090,247788933,247207618), (606,212), [2,3]),
    ((248056219,768260109), (568,-195), [0,1]),
    ((26805355,), (874,404), [2,3]),
]:
    edges = [e for e in data['edges'] if e['osm_id'] in ways]
    for edge in sorted(edges,key=lambda e: math.dist(e['a'][::2],target)):
        a,b = edge['a'][::2],edge['b'][::2]
        t = (np.subtract(b,a)/math.dist(a,b)).tolist()
        frame = local_frame(np.mean([a,b],axis=0),t)
        for d in np.arange(5,19,.4):
            foot = frame(0,d)
            if not vacant(Point(foot).buffer(.65)):
                continue
            sweep = LineString([foot,frame(0,d-9)]).buffer(1.1)
            if (len(obstacles.query(sweep,predicate='intersects')) or
                    len(walls.query(sweep,predicate='intersects'))):
                continue
            if not roads.covers(Point(frame(0,d-5)).buffer(2.9)):
                continue
            gantries.append(dict(foot=foot,t=t,boards=boards,way=edge['osm_id']))
            break
        else:
            continue
        break
print('Gantry sites:', gantries)
built = unary_union([Polygon([q[:2] for q in deck]).buffer(0) for f in (ROOT/'assets/city/highways').glob('*.json')
                     for deck in json.loads(f.read_text())['decks']])      # rebuilt ramps and flyovers: no column stands in one (tools/city/highway/clear_footbridges.py does it for the file in the game)
for way, path in paths.items():
    bridge = way not in (1047369147,174870805)
    # Emergency access beneath the concourse is kept clear along its centre.
    width = 6.8 if way==1047369147 else 3.6 if bridge else 2.85
    length = 8 if bridge else 6.0
    for s in np.arange(0,path.length-2,length):
        a,b = [path.interpolate(u).coords[0] for u in (s,s+length)]
        if not bridge and not vacant(LineString([a,b]).buffer(width/2+.15, cap_style='flat')):
            continue
        walks.append(dict(way=way,a=a,b=b,w=width,bridge=bridge,
                          support=vacant(Point(a).buffer(.85)) and not built.intersects(Point(a).buffer(.85))))
# Railing lines follow the surveyed map coastline with breaks for boarding aprons.
rails = []
trees = []
occupied = [LineString([w['a'],w['b']]).buffer(w['w']/2+.3) for w in walks]
for points in data['coastlines']:
    path = LineString(points)
    for s in np.arange(0,path.length-2,2.5):
        a,b = [path.interpolate(u).coords[0] for u in (s,s+2.5)]
        if not (340<a[0]<965 and -300<a[1]<-90):
            continue
        a,b = sorted([a,b])
        segment = LineString([a,b]).offset_curve(1.5)
        if not segment.is_empty and vacant(segment.buffer(.3)):
            rails.append(list(segment.coords))
    for s in np.arange(0,path.length,11.5):
        x,z = path.interpolate(s).coords[0]
        # Plant only outside surveyed building footprints and traffic corridors.
        for offset in (10,15,21,7):
            p = Point(x,z+offset)
            if not (-2830<x<2280 and -410<z<650) or not vacant(p.buffer(3.6)):
                continue
            if any(g.distance(p)<3.2 for g in occupied) or any(math.dist(t,(p.x,p.y))<8 for t in trees):
                continue
            trees.append((p.x,p.y))
            break
for x in range(-443,-385,11):
    for z in range(-4,49,13):
        if vacant(Point(x,z).buffer(3)):
            trees.append((x,z))
print('Concourse bays:',len(walks),'Railing spans:',len(rails),'Tree candidates:',len(trees))
market = market_streets.layout(data, osm, nodes, roads, vacant)
temple = corridor_streets.temple(nodes, osm, vacant)
hills = json.loads((ROOT/'tools/source/city/blocks/block_-2_1.json').read_text())['buildings']
bases = corridor_streets.hillside_bases(hills, roads)
terraces = STRtree([Polygon(site['ring']) for site in bases])


def open_verge(area):
    return vacant(area) and not len(terraces.query(area, predicate='intersects'))


construction = json.loads((ROOT/'assets/city/facades/block_-1_-2_construction.json').read_text())
site = next(s for s in construction['sites'] if s['osm_id']=='1414170823')
centre = json.loads((ROOT/'tools/source/city/blocks/block_-1_-2.json').read_text())['center']
covers = corridor_streets.covered_walk(site, centre, vacant, market)
print('Des Voeux covered walk spans:', len(covers))
corridors = corridor_streets.plan(roads, open_verge, market, walks, rails, trees, gantries, data, temple, covers)
atlas = Image.new('RGB', (1024, 1024), '#133c39')
draw = ImageDraw.Draw(atlas)
for i, (zh, en) in enumerate([('文武廟', ''), ('荷李活道', 'Hollywood Road'),
                              ('德輔道中', 'Des Voeux Road Central'), ('中環碼頭', 'Central Piers')]):
    y = i*256
    ink = '#ffe29b' if not i else white
    draw.rounded_rectangle((6,y+6,1017,y+249), 22, '#72231c' if not i else '#104747', ink, 7)
    caption(512, y+(128 if not i else 73), 960, 178 if not i else 100, zh, ink, True)
    if en:
        caption(512, y+186, 960, 78, en, ink)
atlas.save(OUT/'district_plates.png')
brands = json.loads((ROOT/'tools/source/city/facades/hk_brands.json').read_text())
(OUT/'layout.json').write_text(json.dumps(dict(market=market, corridors=corridors, temple=temple, bases=bases, covers=covers,
                                             stops=stops, markings=markings, arrows=arrows,
                                             walks=walks,rails=rails,trees=trees,gantries=gantries)))
