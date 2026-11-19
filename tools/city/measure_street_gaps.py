#!/usr/bin/env python3
"""Measure the committed survey only; never widen a carriageway."""
import json, math, statistics
from collections import defaultdict
from shapely.geometry import Point, LineString
from shapely.strtree import STRtree
from export_blocks import ROOT, footprint
from landsd_index import SHEETS

def main():
    district=json.loads((ROOT/'assets/map_data/district.json').read_text())
    polygons=[footprint(r) for sheet in SHEETS for r in json.loads((ROOT/f'assets/map_data/landsd_{sheet}_index.json').read_text())['buildings']]
    tree=STRtree(polygons); measurements=defaultdict(list); old={}
    previous=ROOT/'assets/map_data/street_widths.json'
    previous=json.loads(previous.read_text()) if previous.exists() else {}
    for e in district['edges']:
        name=e['name'];old[name]=previous.get(name,{}).get('old',e['width'])
        ax,az=e['a'][0],e['a'][2];bx,bz=e['b'][0],e['b'][2];length=math.hypot(bx-ax,bz-az)
        if length<6:continue
        p=Point((ax+bx)/2,(az+bz)/2)
        if any(polygons[i].covers(p) for i in tree.query(p)):continue
        distances=[]
        for side in [-1,1]:
            ray=LineString([p.coords[0],(p.x-(bz-az)/length*40*side,p.y+(bx-ax)/length*40*side)])
            hits=[p.distance(polygons[i].intersection(ray)) for i in tree.query(ray) if polygons[i].intersects(ray)]
            if hits:distances.append(min(hits))
        if len(distances)==2:measurements[name].append(sum(distances))
    report={};widths={}
    for name in sorted(old):
        values=sorted(measurements[name]);n=len(values);median=statistics.median(values) if n else None
        q=statistics.quantiles(values,n=4,method='inclusive') if n>1 else [median]*3
        row={'n':n,'median':median,'p25':q[0],'p75':q[2]};report[name]=row
        floor=12.0 if name.startswith('Des Voeux') else 6.9 # First +0.5m driving-floor trial, guide step 3
        valid=n>=5 and median>=6 and median/old[name]<=1.3
        width=min(old[name],max(floor,median-3.6)) if valid else old[name]
        widths[name]={'old':old[name],'width':round(width,3),'floor':floor,'measurement':row,'reason':'measured gap minus two 1.8m pavements' if valid else 'insufficient or outlier measurements; retained'}
    (ROOT/'docs/street_width_measurements.json').write_text(json.dumps(report,indent=2)+'\n')
    previous=ROOT/'assets/map_data/street_widths.json';previous.write_text(json.dumps(widths,indent=2)+'\n')
    for name,row in widths.items():print(name,row['old'],'->',row['width'],row['measurement']['n'])
if __name__=='__main__':main()
