"""Lay out the market walking route against the same road union as Free Roam."""
import math

import numpy as np
from shapely import LineString, Point, box
from shapely.ops import substring

# Signalised OSM footways on the approaches to Des Voeux, Morrison and Connaught.
# Uncontrolled and explicitly unmarked crossings are intentionally omitted.
CROSSINGS = (1309053353, 1309053359, 1454136476, 1454136480, 749599972)
PLATES = [('摩利臣街', 'Morrison Street'), ('德輔道中', 'Des Voeux Road Central'),
          ('永樂街', 'Wing Lok Street'), ('干諾道西', 'Connaught Road West')]



def contact_lines(route):
    """Join segments on their angle bisectors, including both tight turns.

    Select by beam centre as in render_modes.gd. At each end the track is
    straight so both original contact lines transition at the same joint.
    """
    points = np.array(route,dtype=float)
    along = np.diff(points[:,::2],axis=0)
    along /= np.linalg.norm(along,axis=1)[:,None]
    sides = np.column_stack((-along[:,1],along[:,0]))
    lines = []
    for sign in (-1,1):
        centres = (points[1:,::2]+points[:-1,::2])*.5+sign*2.075*sides
        idx = np.flatnonzero((-125<centres[:,0])&(centres[:,0]<30)&
                             (-215<centres[:,1])&(centres[:,1]<-80))
        if not len(idx) or not np.all(np.diff(idx)==1):
            raise ValueError('Recheck market tram joins after map change')
        start,end = idx[0],idx[-1]+1
        normals = sides[start-1:end]+sides[start:end+1]
        normals /= np.linalg.norm(normals,axis=1)[:,None]
        normals[0],normals[-1] = sides[start-1],sides[end]
        line = points[start:end+1].copy()
        line[:,::2] += normals*sign*2.075
        line[:,1] += 6.2
        lines.append(line.tolist())
    return lines


def layout(data, osm, nodes, roads, vacant):
    ways = {int(w.get('id')):w for w in osm.findall('way') if int(w.get('id')) in CROSSINGS}
    crossings, tactile, posts, rails, spans, plates = [], [], [], [], [], []
    occupied = []
    tram = LineString([p[::2] for p in data['tram_route']])

    def clear(area):
        return vacant(area) and area.distance(tram) > 3.45 and not any(area.intersects(a) for a in occupied)

    def reserve(p, radius):
        footprint = Point(p).buffer(radius)
        if clear(footprint):
            occupied.append(footprint)
            return True
        return False

    for way_id in CROSSINGS:
        way = ways[way_id]
        tags = {t.get('k'):t.get('v') for t in way.findall('tag')}
        assert tags['crossing'] == 'traffic_signals'
        points = np.array([nodes[n.get('ref')] for n in way.findall('nd')])
        t = points[-1]-points[0]
        t /= np.linalg.norm(t)
        side = np.array([-t[1],t[0]])
        cut = roads.intersection(LineString([points[0]-t*5,points[-1]+t*5]))
        mid = Point(points.mean(axis=0))
        run = min(getattr(cut,'geoms',[cut]),key=lambda g:g.distance(mid))
        if run.length < 4 or run.length > 31:
            raise ValueError(f'Check crossing {way_id} at {run}')
        start, end = np.array(run.coords[0]), np.array(run.coords[-1])
        # Paired rows of short yellow bars. Preserve corner approach clearance.
        for k in range(1,int(run.length/.88)):
            centre = start+t*(k*run.length/int(run.length/.88))
            for s in (-1,1):
                bar = LineString([centre+side*d*s for d in (.34,1.48)])
                if roads.covers(bar.buffer(.12)):
                    crossings.append(list(bar.coords))
        for pos,axis in [(start,-t),(end,t)]:
            for dist in (.48,.72,.96,1.20):
                pad = pos+axis*dist
                strip = LineString([pad-side*.81,pad+side*.81]).buffer(.29)
                if clear(strip):
                    tactile.append([pad.tolist(),side.tolist()])
                    occupied.append(strip)
                    break
            for sign in (-1,1):
                options = [pos+axis*d+side*sign*1.92 for d in (.4,.65,.9,1.2,1.6)]
                p = next((q for q in options if reserve(q,.26)),None)
                if p is not None:
                    posts.append([p.tolist(),(-axis).tolist()])
                    break
        occupied.append(run.buffer(1.75))

    # Match the existing contact wire suspension intervals in build_city.gd.
    distance = 0
    for a,b in zip(data['tram_route'],data['tram_route'][1:]):
        distance += math.dist(a,b)
        if distance <= 35:
            continue
        distance = 0
        x,h,z = a
        if not (-199 < x < 30 and -198 < z < -82):
            continue
        t = np.subtract(b[::2],a[::2])
        t /= np.linalg.norm(t)
        n = np.array([-t[1],t[0]])
        for sign in (-1,1):
            for d in np.arange(4.2,15,.25):
                foot = np.array([x,z])+n*sign*d
                if reserve(foot,.24):
                    spans.append([foot.tolist(),[x,z,h],(n*sign).tolist()])
                    break

    for idx,ref,t in [(0,(-110,-138),(.24,-.97)), (1,(-115,-131.5),(.97,.24)),
                      (1,(-100,-138),(.97,.24)), (0,(-102,-111),(.24,-.97)),
                      (2,(-106,-77),(.97,.24)), (3,(-99,-188),(.97,.24))]:
        p = next(([ref[0]+dx*.5,ref[1]+dz*.5]
                  for dx,dz in sorted(((i,j) for i in range(-6,7) for j in range(-6,7)),
                                      key=lambda q:math.hypot(*q))
                  if reserve((ref[0]+dx*.5,ref[1]+dz*.5),.33)),None)
        if p:
            plates.append([p,t,idx])

    # Leave breaks at shop doors, narrow pavements, pedestrian approaches
    # and shelters. Each section stands entirely outside the drivable union.
    region = box(-199,-190,12,-65)
    boundary = roads.boundary.intersection(region)
    for part in getattr(boundary,'geoms',[boundary]):
        if part.length < 4:
            continue
        for i in range(int(part.length/2.15)):
            a,b = np.array(substring(part,i*2.15,(i+1)*2.15).coords)[[0,-1]]
            if math.dist(a,b)<2.12 or (i%9 in (6,7,8)):
                continue
            for sign in (1,-1):
                rail = LineString([a,b]).offset_curve(.38*sign)
                if clear(rail.buffer(.11)) and vacant(rail.offset_curve(.7*sign).buffer(.22)):
                    rails.append(list(rail.coords))
                    break
    print('Market street kit',len(crossings),'bars',len(tactile),'pads',len(posts),'posts',
          len(rails),'railings',len(spans),'wire supports',len(plates),'plates')
    return dict(wires=contact_lines(data["tram_route"]),crossings=crossings, tactile=tactile, posts=posts, rails=rails, spans=spans, plates=plates)
