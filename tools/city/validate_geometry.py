#!/usr/bin/env python3
"""Durable numeric evidence. Failed acceptance targets remain explicit."""
import json,math
from pathlib import Path
from shapely.geometry import shape,Point,Polygon,LineString
from shapely.ops import unary_union
from shapely.strtree import STRtree
from export_blocks import ROOT

def main():
    index=json.loads((ROOT/'assets/city/city_index.json').read_text());district=json.loads((ROOT/'assets/map_data/district.json').read_text())
    reports=[json.loads((ROOT/b['manifest'].removeprefix('res://')).read_text()) for b in index['blocks']]
    buildings=[r for report in reports for r in report['buildings']];polys=[shape(r['clipped_geometry']) for r in buildings];tree=STRtree(polys)
    failures=[];height_errors=[];skirts=[];stops=[];overlaps=[]
    for i,(r,p) in enumerate(zip(buildings,polys)):
        pieces=[Polygon(v) for v in r['collision_pieces']];union=unary_union(pieces)
        if union.symmetric_difference(p).area>1e-4:failures.append({'id':r['id'],'reason':'Collision union differs from clipped footprint'})
        if any(v.convex_hull.area-v.area>1e-5 for v in pieces):failures.append({'id':r['id'],'reason':'Nonconvex collision piece'})
        if abs(r['built_height']-r['surveyed_height'])>.01:height_errors.append({'id':r['id'],'survey':r['surveyed_height'],'built':r['built_height'],'reason':'Source height differs'})
        if r['ground']-r['skirt_bottom']>5:skirts.append({'id':r['id'],'depth':r['ground']-r['skirt_bottom']})
        for j in tree.query(p):
            if j>i:
                area=p.intersection(polys[j]).area
                if area>.1:overlaps.append({'a':r['id'],'b':buildings[j]['id'],'area':area})
    for s in district['stops']+[{'name':'Spawn','position':district['spawn']}]:
        point=Point(s['position'][0],s['position'][2]);ground_polys=[shape(r['ground_geometry']) for r in buildings];ground_tree=STRtree(ground_polys);i=int(ground_tree.nearest(point));gap=point.distance(ground_polys[i]);stops.append({'name':s['name'],'building_gap':gap,'nearest':buildings[i]['id'],'pass':gap>=2.5})
    visual_by_id={r['id']:shape(r['footprint_geometry']) for path in (ROOT/'tools/source/city/blocks').glob('*.json') for r in json.loads(path.read_text())['buildings']}
    visual_polys=[visual_by_id[r['id']] for r in buildings];visual_tree=STRtree(visual_polys)
    landmarks=[]
    for name,landmark in district['landmarks'].items():
        p=Point(landmark['center']);i=int(visual_tree.nearest(p));gap=p.distance(visual_polys[i]);landmarks.append({'name':name,'id':buildings[i]['id'],'distance':gap,'height':buildings[i]['surveyed_height'],'pass':gap<=15})
    selection=json.loads((ROOT/'docs/city_geometry_selection.json').read_text())
    result={'buildings':len(buildings),'blocks':len(index['blocks']),'triangles':sum(b['triangles'] for b in index['blocks']),'glb_bytes':sum(b['bytes'] for b in index['blocks']),'largest_block':max(index['blocks'],key=lambda b:b['bytes']),'collision_failures':failures,'height_errors':height_errors,'skirts_over_5m':skirts,'stops':stops,'landmarks':landmarks,'open_shell_buildings':sum(r['open_boundary_edges']>0 for r in buildings),'reoriented_faces':sum(r['reoriented_faces'] for r in buildings),'overlapping_footprints':overlaps,'raw_zip_bytes':sum(p.stat().st_size for p in (ROOT/'tools/map_source/landsd/raw').glob('*.zip')),'selection':{k:v for k,v in selection.items() if k not in ['over_15_percent','seams']}}
    exceptions_path=ROOT/'tools/source/city/exceptions.json'
    exceptions=json.loads(exceptions_path.read_text())
    exceptions['height_losses']=height_errors
    exceptions['large_blocks']=[{'name':b['name'],'bytes':b['bytes'],'reason':'Survey retained without simplification; reported before commit'} for b in index['blocks'] if b['bytes']>10*1024*1024]
    exceptions_path.write_text(json.dumps(exceptions,indent=2)+'\n')
    (ROOT/'docs/city_geometry_audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print({k:v for k,v in result.items() if not isinstance(v,(dict,list))});print('Collision failures',len(failures),'height errors',len(height_errors),'stop failures',sum(not s['pass'] for s in stops))
    if failures:raise SystemExit('Unexplained collision failures')
if __name__=='__main__':main()
