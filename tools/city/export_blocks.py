#!/usr/bin/env python3
"""Survey footprints, stable city blocks, exact clearance and convex collision pieces."""
import json, math
from pathlib import Path
from shapely.geometry import Polygon, LineString, Point, box, mapping
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles
from shapely.strtree import STRtree
from landsd_to_blender import read_mesh
from landsd_index import SHEETS
from ground_footprints import ground_footprint
from corner_chamfers import chamfer
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[2]

def footprint(row):
    v,ids=read_mesh(row)
    points=[(row['x']+x,row['z']-y) for x,y,z in v]
    faces=[Polygon([points[j] for j in ids[i:i+3]]) for i in range(0,len(ids),3)]
    return unary_union([p for p in faces if p.area>1e-6]).buffer(0)

def polygons(g):
    if g.is_empty:return []
    if g.geom_type=='Polygon':return [g]
    return [p for child in getattr(g,'geoms',[]) for p in polygons(child)]

def cells(poly):
    # Merge adjacent triangles only when their exact union remains convex.
    # This preserves every concavity/hole while avoiding artificial clip seams.
    pieces={i:p for i,p in enumerate(constrained_delaunay_triangles(poly).geoms)}
    while True:
        edges={};merged=False
        for i,p in list(pieces.items()):
            if i not in pieces:continue
            for a,b in zip(p.exterior.coords,list(p.exterior.coords)[1:]):
                key=tuple(sorted((a,b)))
                j=edges.get(key)
                if j is not None and j in pieces and j!=i:
                    combined=p.union(pieces[j])
                    if combined.geom_type=='Polygon' and combined.convex_hull.area-combined.area<1e-7:
                        pieces[i]=combined;del pieces[j];merged=True;break
                edges[key]=i
        if not merged:break
    return [[list(p) for p in t.exterior.coords[:-1]] for t in pieces.values()]

def main():
    import underpass
    roof=underpass.roof()
    from check_projection import audit_seams
    data=json.loads((ROOT/'assets/map_data/district.json').read_text())
    import numpy as np
    t=data['terrain'];h=np.fromfile(ROOT/'assets/map_data/terrain_heights.bin',dtype='<f4').reshape(t['nz'],t['nx'])
    def height(x,z):
        u=(x-t['origin'][0])/t['step'];v=(z-t['origin'][1])/t['step']
        i=max(0,min(t['nx']-2,math.floor(u)));j=max(0,min(t['nz']-2,math.floor(v)));u=max(0,min(1,u-i));v=max(0,min(1,v-j))
        return float((h[j][i]*(1-u)+h[j][i+1]*u)*(1-v)+(h[j+1][i]*(1-u)+h[j+1][i+1]*u)*v)
    rows=[(s,r) for s in SHEETS for r in json.loads((ROOT/f'assets/map_data/landsd_{s}_index.json').read_text())['buildings']]
    polys=[footprint(r) for s,r in rows];kept,seams=audit_seams(rows,polys)
    lines=[LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]) for e in data['edges']]
    roads=unary_union([l.buffer(e['width']/2+.3,cap_style=1) for l,e in zip(lines,data['edges'])]);road_tree=STRtree(lines)
    if 'carriageway' in data:roads=shape(data['carriageway']).buffer(.3)
    # Driveable region from the importer; a 150 m apron of buildings frames its edge.
    bounds=Polygon(data['region']).buffer(0);region=bounds.buffer(150).intersection(box(*data['bounds']).buffer(150))
    selected=[i for i in sorted(kept) if polys[i].intersects(region)]
    # Connected parcels split by carriageways; grid splits only oversized components.
    groups=polygons(unary_union([polys[i].buffer(2) for i in selected]).difference(roads))
    group_tree=STRtree(groups);blocks={};exceptions=[];losses=[]
    for i in selected:
        sheet,source=rows[i];poly=polys[i];ground_poly=ground_footprint(source);safe=chamfer(ground_poly,source['id']).difference(roads)
        candidates=[(groups[j].intersection(poly).area,int(j)) for j in group_tree.query(poly)]
        group=groups[max(candidates)[1]] if candidates else poly
        gx,gz=math.floor(group.centroid.x/100),math.floor(group.centroid.y/100)
        if max(group.bounds[2]-group.bounds[0],group.bounds[3]-group.bounds[1])>120:gx,gz=math.floor(poly.centroid.x/100),math.floor(poly.centroid.y/100)
        name=f'block_{gx}_{gz}'
        row=dict(source);row['sheet']=sheet
        row['ground_geometry']=mapping(ground_poly);row['footprint_geometry']=mapping(poly);row['clipped_geometry']=mapping(safe)
        row['collision_pieces']=cells(safe)
        row['clearance_trim_m2']=ground_poly.area-safe.area;row['trim_fraction']=1-safe.area/ground_poly.area if ground_poly.area else 0
        row['in_bounds']=poly.intersects(bounds)
        # Closest boundary segment midpoint to the road network anchors the ground floor.
        mids=[Point((a[0]+b[0])/2,(a[1]+b[1])/2) for p in polygons(poly) for a,b in zip(p.exterior.coords,list(p.exterior.coords)[1:])]
        anchor=min(mids,key=lambda p:p.distance(lines[road_tree.nearest(p)]))
        base=height(anchor.x,anchor.y)
        samples=[(x,z) for p in polygons(poly) for ring in [p.exterior,*p.interiors] for x,z in ring.coords]
        for x in range(math.floor(poly.bounds[0]),math.ceil(poly.bounds[2])+1,2):
            for z in range(math.floor(poly.bounds[1]),math.ceil(poly.bounds[3])+1,2):
                if poly.covers(Point(x,z)):samples.append((x,z))
        terrain_min=min(height(x,z) for x,z in samples)
        row.update(ground=base,anchor=[anchor.x,anchor.y],skirt_bottom=min(base-3.5,terrain_min-.5),terrain_min=terrain_min,nudge=[0,0])
        if roof and poly.intersects(roof[0]):row['skirt_bottom']=max(row['skirt_bottom'],roof[1]) # on the underpass deck
        if row['trim_fraction']>.15:
            near=[data['edges'][j]['name'] for j in road_tree.query(poly.buffer(15)) if poly.distance(lines[j])<data['edges'][j]['width']/2+.3]
            losses.append({'id':row['id'],'fraction':row['trim_fraction'],'in_bounds':row['in_bounds'],'cause':'Survey footprint overlaps '+(', '.join(sorted(set(near))) or 'carriageway at map edge')})
        blocks.setdefault(name,[]).append(row)
    out=ROOT/'tools/source/city/blocks';out.mkdir(parents=True,exist_ok=True)
    for old in out.glob('block_*.json'):
        if old.stem not in blocks:old.unlink()
    for name,buildings in sorted(blocks.items()):
        gx,gz=map(int,name.split('_')[1:]);cx,cz=gx*100+50,gz*100+50
        manifest={'version':2,'name':name,'center':[cx,height(cx,cz),cz],'buildings':sorted(buildings,key=lambda r:r['id'])}
        (out/(name+'.json')).write_text(json.dumps(manifest,separators=(',',':'))+'\n')
    total=sum(polys[i].intersection(bounds).area for i in selected)
    loss=sum(polys[i].intersection(bounds).intersection(roads).area for i in selected)
    report={'selected':len(selected),'built_candidates':sum(map(len,blocks.values())),'blocks':len(blocks),'in_bounds':sum(polys[i].intersects(bounds) for i in selected),'in_bounds_area':total,'in_bounds_road_loss_area':loss,'in_bounds_road_loss_fraction':loss/total,'over_15_percent':losses,'over_30_percent_in_bounds':sum(r['in_bounds'] and r['fraction']>.3 for r in losses),'seams':seams}
    (ROOT/'docs/city_geometry_selection.json').write_text(json.dumps(report,indent=2)+'\n')
    (ROOT/'tools/source/city/exceptions.json').write_text(json.dumps({'buildings':exceptions,'projection':[{'sheet':sheet,'reason':result['status']} for sheet,result in json.loads((ROOT/'docs/city_projection_validation.json').read_text())['sheets'].items() if result['status']!='validated']},indent=2)+'\n')
    print({k:v for k,v in report.items() if k not in ['over_15_percent','seams']})
if __name__=='__main__':main()
