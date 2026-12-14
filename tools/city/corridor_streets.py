"""Pavement and furniture sites on the three PV corridors, in district XZ."""
import math

from shapely import LineString, Point, Polygon, STRtree, box
from shapely.ops import substring
from shapely.geometry import shape

REGIONS = {
    'Hollywood': box(-208, 120, -99, 206),
    'DesVoeux': box(-141, -150, -12, -90),
    'Piers': box(344, -255, 696, -154),
}


def plan(roads, vacant, market, walks, rails, trees, gantries, data, temple_site, covers):
    # The concourse, street trees, railings and tram hardware have their own
    # placement passes. Reserve them before looking for wide pavement bays.
    keep = [LineString(r).buffer(.22) for r in rails + market['rails']]
    keep += [Point(p).buffer(1.6) for p in trees]
    keep += [Point(g['foot']).buffer(.9) for g in gantries]
    keep += [LineString([w['a'], w['b']]).buffer(w['w']/2) for w in walks]
    for kind in ('spans', 'posts', 'plates', 'tactile'):
        keep += [Point(s[0]).buffer(1.2) for s in market[kind]]
    keep += [LineString(w['points']).buffer(1.8) for w in data['pedestrian']]
    keep += [LineString(c).buffer(2.5) for c in market['crossings']]
    keep += [Point(s['curb'][::2]).buffer(6) for s in data['roam_stops']]
    keep.append(Polygon(temple_site['envelope']).buffer(4))
    keep += [Polygon([*wall,*reversed(outer)]).buffer(.28) for wall,outer in covers]
    fixed = STRtree(keep)
    result = {}
    for name, region in REGIONS.items():
        curb, sites, drains = [], [], []
        boundary = roads.boundary.intersection(region)
        occupied = []
        for part in getattr(boundary, 'geoms', [boundary]):
            if part.length < 3:
                continue
            for i in range(int(part.length / 1.2)):
                line = substring(part, i*1.2, (i+1)*1.2)
                a, b = line.coords[0], line.coords[-1]
                if math.dist(a, b) < 1.19:
                    continue
                for side in (1, -1):
                    edge = LineString([a, b])
                    def offset(d):
                        return edge.offset_curve(side*d)
                    if not vacant(offset(.18).buffer(.14, cap_style='flat')):
                        continue
                    curb.append(list(offset(.18).coords))
                    if i % 10 == 3 and roads.covers(offset(-.48).buffer(.22)):
                        drains.append(list(offset(-.48).coords))
                    if i % 5 != 2:
                        break
                    # Keep an open walking strip on the building side.
                    run = offset(1.03)
                    area = run.buffer(.87)
                    if (vacant(area) and vacant(offset(2.55).buffer(.68))
                            and not len(fixed.query(area, predicate='intersects'))
                            and all(area.distance(p) > 2.7 for p in occupied)):
                        occupied.append(area)
                        sites.append(list(run.coords)[::side])
                    break
        result[name] = dict(curb=curb, sites=sites, drains=drains)
        print(name, len(curb), 'kerbs', len(sites), 'bays', len(drains), 'drains')
    return result


def temple(nodes, osm, vacant):
    # OSM 1300658311, main hall. Derive the axis from the street elevation.
    way = osm.find("way[@id='1300658311']")
    ring = Polygon([nodes[n.get('ref')] for n in way.findall('nd')])
    # The northernmost edge is the street facade.
    coords = list(ring.exterior.coords)
    a, b = sorted(min(zip(coords,coords[1:]), key=lambda edge: edge[0][1]+edge[1][1]))
    w = math.dist(a, b)
    x, z = (b[0]-a[0])/w, (b[1]-a[1])/w
    envelope = Polygon([(a[0]+x*u-z*v, a[1]+z*u+x*v)
                        for u,v in [(-.95,-3.8),(w+.95,-3.8),(w+.95,24),(-.95,24)]])
    if not vacant(envelope):
        raise ValueError('Recheck Man Mo hall and entrance clearance')
    return dict(origin=a, axis=(x,z), width=w, envelope=list(envelope.exterior.coords))


def hillside_bases(rows, roads):
    """Back the open space below uphill shops without extending onto the road."""
    from shapely import orient_polygons
    margin = roads.intersection(REGIONS['Hollywood'].buffer(40)).buffer(.21)
    bases = []
    for row in rows:
        # These two podiums also span a void above the pavement.
        podium = row['id'] in ('B334771618301063C0', 'B335081616302063C0')
        if not podium and ('headroom_cut' not in row or row['ground'] < 25):
            continue
        # On steep lots the ground slice may be just a few points of a
        # cantilever. Recess the new shop bays inside the projected outline.
        outline = shape(row['footprint_geometry']).buffer(-.075)
        foot = outline.difference(margin).simplify(.035)
        for part in getattr(foot, 'geoms', [foot]):
            if part.area < 4:
                continue
            ring = orient_polygons(part, exterior_cw=True).exterior
            if roads.intersects(Polygon(ring)):
                raise ValueError('Overlapping terrace at ' + row['id'])
            bases.append(dict(id=row['id'], ring=list(ring.coords), top=max(row['ground'],25.8)))
    return bases


def covered_walk(site, centre, vacant, market):
    """Use the two long street-facing runs of the Des Voeux hoarding."""
    x, _, z = centre
    ring = [(x+u, z-v) for u,v in site['hoarding_ring']]
    spans = []
    obstacles = [LineString(run).buffer(.15) for run in market['rails']]
    obstacles += [Point(s[0]).buffer(.32) for s in market['spans']]
    for a,b in zip(ring, ring[1:]):
        line = LineString([a,b])
        if line.length < 8 or b[0]-a[0] < .94*line.length or a[1] < -140:
            continue
        wall = substring(line,.74,line.length-.74)
        for depth in (2.32,2.05,1.84,1.63):
            outer = wall.offset_curve(depth)
            swept = Polygon([*wall.coords,*reversed(outer.coords)]).buffer(.17)
            if vacant(swept) and all(swept.disjoint(obj) for obj in obstacles):
                spans.append([list(wall.coords),list(outer.coords)])
                break
    return spans


def display_window(image, index):
    """Paired display cases and a transom door below the bilingual fascia."""
    from PIL import ImageDraw

    paint = ImageDraw.Draw(image)
    brass, timber = '#c2a16c', '#57372b'
    shelves = ('#906340', '#674837', '#35504c', '#36495b')
    ink = shelves[index%4]
    paint.rectangle((26,124,486,343), '#202c32', brass, 4)
    paint.rectangle((196,138,316,341), '#40362f', timber, 8)
    paint.rectangle((207,160,305,301), '#20343a', brass, 3)
    paint.line((295,244,295,269), '#ebc27b', 5)
    for x in (35,325):
        paint.rectangle((x,135,x+152,324),ink,'#a88353',4)
        paint.rectangle((x+6,141,x+146,146),'#ffe1a2')
        if index%3 == 0:
            # Framed landscapes on silk scrolls.
            for j in range(2):
                left = x+12+j*68
                paint.rectangle((left,155,left+60,309),'#a58456','#d6b470',2)
                paint.rectangle((left+5,167,left+55,292),'#f0dfb9')
                paint.ellipse((left+31,181,left+46,196),'#bd5435')
                for y,c in [(229,'#79948a'),(260,'#415955')]:
                    paint.polygon([(left+5,y+12),(left+24+j*8,y-20),(left+55,y+4),
                                   (left+55,y+23),(left+5,y+23)],c)
        else:
            for row in range(2):
                y = 224+row*83
                paint.rectangle((x+3,y,x+149,y+5),brass)
                for j in range(3):
                    mid = x+31+j*45
                    tone = ('#b9cfc0','#f5e7c9','#e3a352')[(index+j+row)%3]
                    if index%3 == 1:
                        paint.polygon([(mid-10,y-56),(mid+10,y-56),(mid+6,y-44),
                                       (mid+15,y-33),(mid+11,y-2),(mid-11,y-2),
                                       (mid-15,y-33),(mid-6,y-44)],tone)
                        paint.line((mid-13,y-27,mid+13,y-27),'#38567c',5)
                        paint.ellipse((mid-6,y-21,mid+6,y-10),'#38567c')
                    else:
                        paint.rounded_rectangle((mid-17,y-48,mid+17,y-2),5,tone)
                        paint.rectangle((mid-14,y-55,mid+14,y-47),'#aa6b37')
                        paint.rectangle((mid-10,y-36,mid+10,y-13),'#9a392a')
    paint.line((29,129,481,129),'#f4d197',4)


def shop_atlas(path, shops):
    """Twelve street-level displays and four upper-storey window strips."""
    from PIL import Image
    from facades.build_facade_atlas import render_elevation

    atlas = Image.new('RGB', (2048, 1536))
    for i, shop in enumerate(shops):
        zone = dict(z0=0, z1=3, style='shopfront', wall='#65594e', glass='#314651',
                    frame='#c2a576', material='polished_granite', shop_signs=[dict(shop, fg="#ffe1a2")],
                    fascia_h_m=.85, shutter_prob=.04, pier_w_m=.26)
        cv = render_elevation('Hollywood', str(i), dict(zones=[zone]), 4, 3, 128)
        display_window(cv.albedo, i)
        atlas.paste(cv.albedo, (512*(i%4),384*(i//4)))
    for i,wall in enumerate(('#d2c5ac','#9cacac','#abc5bc','#d6c8bc')):
        zone = dict(z0=0, z1=3, style='ribbon', wall=wall, frame='#433f3a',
                    glass='#374e5b', material='ceramic_tile', bay_m=2, transom=True,
                    ledge=True, ledge_color=wall, floor_h_m=3)
        cv = render_elevation('HollywoodUpper', str(i), dict(zones=[zone]), 4, 3, 128)
        atlas.paste(cv.albedo, (512*i,1152))
    atlas.save(path)
