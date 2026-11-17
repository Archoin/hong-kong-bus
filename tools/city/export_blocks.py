#!/usr/bin/env python3
"""Phase 0: select the road-bounded Bonham/Wing Lok block; no network access.
Requires shapely (see requirements.txt). Survey geometry is never simplified.
"""
import json, math, struct
from pathlib import Path
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from shapely.affinity import translate
ROOT = Path(__file__).resolve().parents[2]

from landsd_to_blender import read_mesh

def footprint(row):
    v, ids = read_mesh(row)
    points = [(row['x']+x*.8,row['z']-y*.8) for x,y,z in v]
    faces = [Polygon([points[j] for j in ids[i:i+3]]) for i in range(0,len(ids),3)]
    return unary_union([p for p in faces if p.area>1e-6]).buffer(0)

def main():
    data=json.loads((ROOT/'assets/map_data/district.json').read_text())
    rows=json.loads((ROOT/'assets/map_data/landsd_11-SW-8A_index.json').read_text())['buildings']
    roads=unary_union([LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).buffer(e['width']/2+2.0,cap_style=2) for e in data['edges']])
    candidates=[(r,footprint(r)) for r in rows if -220<r['x']<-110 and -120<r['z']<-55]
    groups=unary_union([p.buffer(2) for r,p in candidates]).difference(roads)
    groups=list(groups.geoms) if hasattr(groups,'geoms') else [groups]
    block=min((p for p in groups if p.area>80),key=lambda p:p.distance(Point(-170,-85)))
    selected=[(r,p) for r,p in candidates if p.intersection(block).area>p.area*.2]
    output=[]
    for row,poly in selected:
        original_poly=poly
        row=dict(row)
        row['footprint']=[list(p) for p in poly.convex_hull.exterior.coords[:-1]]
        safe=poly.difference(roads)
        parts=list(safe.geoms) if hasattr(safe,'geoms') else [safe]
        safe=max(parts,key=lambda p:p.area)
        row['safe_footprint']=[list(p) for p in safe.exterior.coords[:-1]]
        row['cut_planes']=[]
        pts=row['safe_footprint']
        for i,a in enumerate(pts):
            b=pts[(i+1)%len(pts)]
            mid=Point((a[0]+b[0])/2,(a[1]+b[1])/2)
            if poly.boundary.distance(mid)>.02:
                dx,dz=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dz)
                nx,nz=dz/length,-dx/length
                if nx*(safe.centroid.x-mid.x)+nz*(safe.centroid.y-mid.y)>0:nx,nz=-nx,-nz
                row['cut_planes'].append([mid.x,mid.y,nx,nz])
        row['clearance_trim_m2']=round(poly.area-safe.area,3)
        matches=[(original_poly.intersection(Polygon(b['points'])).area,b) for b in data['buildings']]
        area,match=max(matches,key=lambda x:x[0])
        row['osm_match']={'id':match['osm_id'],'overlap_m2':round(area,3),'height':match['height']} if area>1 else None
        output.append(row)
    center=block.centroid
    name='block_%d_%d'%(math.floor(center.x/100),math.floor(center.y/100))
    manifest={'version':1,'phase':0,'sheet':'11-SW-8A','name':name,'center':[center.x,center.y],'buildings':output,'roads':[e for e in data['edges'] if LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).distance(block)<25]}
    out=ROOT/'tools/source/city';out.mkdir(parents=True,exist_ok=True)
    (out/'bonham.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(name,len(output),'buildings',[(r['id'],r['height']) for r in output])
if __name__=='__main__':main()
