#!/usr/bin/env python3
"""Deterministic street-void fit. Source graph and survey geometry are immutable."""
import json, math, statistics, argparse
from collections import defaultdict
from shapely.geometry import Point, LineString, mapping
from shapely.strtree import STRtree
from shapely.ops import unary_union
from export_blocks import ROOT
from ground_footprints import ground_footprint

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--floor',type=float,default=6.9);parser.add_argument('--fillet-radius',type=float,default=8);parser.add_argument('--fillet-shape',choices=['circle','void'],default='circle')
    args=parser.parse_args()
    if not 6.9<=args.floor<=8 or not 3<=args.fillet_radius<=8:parser.error('Guide limits: floor 6.9–8, fillets 3–8')
    source_path=ROOT/'tools/source/city/road_baseline.json'
    data=json.loads(source_path.read_text())
    rows=[r for path in sorted((ROOT/'tools/source/city/blocks').glob('*.json')) for r in json.loads(path.read_text())['buildings']]
    footprints=[ground_footprint(r) for r in rows];tree=STRtree(footprints)
    edges=data['edges'];adj=defaultdict(list);samples=[];by_edge=defaultdict(list)
    for k,e in enumerate(edges):
        adj[e['i']].append(k);adj[e['j']].append(k)
        a=(e['a'][0],e['a'][2]);b=(e['b'][0],e['b'][2]);length=math.dist(a,b)
        normal=(-(b[1]-a[1])/length,(b[0]-a[0])/length)
        n=max(1,math.ceil(length/5))
        for j in range(n):
            t=(j+.5)/n;p=Point(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t)
            distances=[]
            inside=any(footprints[i].covers(p) for i in tree.query(p))
            for side in (1,-1):
                ray=LineString([p.coords[0],(p.x+normal[0]*40*side,p.y+normal[1]*40*side)])
                hits=[p.distance(footprints[i].intersection(ray)) for i in tree.query(ray) if footprints[i].intersects(ray)]
                distances.append(min(hits) if hits else None)
            row={'edge':k,'station':t*length,'point':list(p.coords[0]),'left':distances[0],'right':distances[1],'inside':inside,'normal':normal}
            by_edge[k].append(len(samples));samples.append(row)
    fits={};moved=[];tight=[]
    for k,e in enumerate(edges):
        # Walk only degree-two same-street chains, never through a junction.
        nearby=set(by_edge[k]);queue=[(e['i'],k,0),(e['j'],k,0)];visited={k}
        while queue:
            node,previous,distance=queue.pop()
            if distance>30 or len(adj[node])!=2:continue
            for other in adj[node]:
                if other in visited or edges[other]['name']!=e['name']:continue
                visited.add(other);oe=edges[other];length=math.dist(oe['a'],oe['b'])
                nearby.update(i for i in by_edge[other] if (samples[i]['station'] if oe['i']==node else length-samples[i]['station'])+distance<=30)
                queue.append((oe['j'] if oe['i']==node else oe['i'],other,distance+length))
        valid=[samples[i] for i in nearby if not samples[i]['inside'] and samples[i]['left'] is not None and samples[i]['right'] is not None]
        a,b=e['a'],e['b'];length=math.hypot(b[0]-a[0],b[2]-a[2]);normal=(-(b[2]-a[2])/length,(b[0]-a[0])/length)
        gap=statistics.median(r['left']+r['right'] for r in valid) if valid else None
        old=e['width'];floor=12 if e['tram'] else args.floor;offset=0;width=old
        if gap is not None and gap<=old*1.3:
            width=min(old,max(gap-3.6,min(floor,gap-.6)))
            # Orient neighboring sample offsets into this edge's normal.
            offset=max(-4,min(4,statistics.median((r['left']-r['right'])/2*(r['normal'][0]*normal[0]+r['normal'][1]*normal[1]) for r in valid)))
            if gap-.6<5:tight.append({'edge':k,'street':e['name'],'gap':gap})
        fits[str(k)]={'i':e['i'],'j':e['j'],'name':e['name'],'width':round(max(.1,width),3),'old_width':old,'offset':offset,'normal':normal,'gap':gap,'floor':floor}
        if abs(offset)>2:moved.append(k)
    nodes={}
    for node,incident in adj.items():
        dx=statistics.mean(fits[str(k)]['normal'][0]*fits[str(k)]['offset'] for k in incident)
        dz=statistics.mean(fits[str(k)]['normal'][1]*fits[str(k)]['offset'] for k in incident)
        p=data['nodes'][node];nodes[str(node)]=[round(p[0]+dx,4),round(p[2]+dz,4)]
    # Flat-ended strips plus corner fillets constrained to surveyed street void.
    # Spatial queries keep junction work local.
    strips=[]
    for k,e in enumerate(edges):
        strips.append(LineString([nodes[str(e['i'])],nodes[str(e['j'])]]).buffer(fits[str(k)]['width']/2,cap_style=2))
    junctions=[]
    for node,incident in adj.items():
        if len(incident)<2:continue
        p=Point(nodes[str(node)])
        void_obstacles=unary_union([footprints[i] for i in tree.query(p.buffer(40))])
        radius=max(3,min(args.fillet_radius,p.distance(void_obstacles)-.3)) if not void_obstacles.is_empty else args.fillet_radius
        if args.fillet_shape=='void':radius=args.fillet_radius
        # Junction corner fill cannot intrude on ground-level buildings.
        neighborhood=unary_union([strips[k].intersection(p.buffer(8)) for k in incident])
        fill=neighborhood.convex_hull.intersection(p.buffer(radius)).difference(void_obstacles.buffer(.3))
        junctions.append({'node':node,'radius':radius,'geometry':mapping(fill),'triangles':[[list(v) for v in t.exterior.coords[:3]] for t in __import__('shapely').constrained_delaunay_triangles(fill).geoms]})
    corridor=unary_union(strips+[__import__('shapely').geometry.shape(j['geometry']) for j in junctions])
    result={'carriageway':mapping(corridor),'junctions':junctions,'parameters':{'floor':args.floor,'fillet_radius':args.fillet_radius,'fillet_shape':args.fillet_shape},'version':3,'edges':fits,'nodes':nodes,'baseline':'tools/source/city/road_baseline.json'}
    (ROOT/'assets/map_data/street_fit.json').write_text(json.dumps(result,indent=2)+'\n')
    report={'samples':samples,'tight':tight,'edges_moved_over_2m':moved,'max_node_move':max(math.dist((data['nodes'][int(n)][0],data['nodes'][int(n)][2]),p) for n,p in nodes.items()),'edge_count':len(edges),'node_count':len(nodes)}
    (ROOT/'docs/street_fit_measurements.json').write_text(json.dumps(report,indent=2)+'\n')
    print('STREET_FIT',len(edges),'edges;',len(tight),'tight;',len(moved),'offsets >2m; max node move',report['max_node_move'])
if __name__=='__main__':main()
