"""Measure current carriageways against the guide's ground-level footprints."""
import json
from shapely.geometry import LineString, box, mapping, shape
from shapely.ops import unary_union
from export_blocks import ROOT
from ground_footprints import ground_footprint

def main():
    district=json.loads((ROOT/'assets/map_data/district.json').read_text())
    roads=unary_union([LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).buffer(e['width']/2) for e in district['edges']])
    if 'carriageway' in district:roads=shape(district['carriageway'])
    from shapely.geometry import Polygon
    bounds=Polygon(district['region']).buffer(0);rows=[];total=overlap=0;empty=[]
    for path in sorted((ROOT/'tools/source/city/blocks').glob('*.json')):
        for row in json.loads(path.read_text())['buildings']:
            p=ground_footprint(row)
            if p.is_empty:empty.append(row['id']);continue
            if not p.intersects(bounds):continue
            p=p.intersection(bounds);area=p.intersection(roads).area
            total+=p.area;overlap+=area
            if area>1e-6:rows.append({'id':row['id'],'area_m2':area,'fraction':area/p.area,'target':[row['x'],row['ground']+row['height']/2,row['z']]})
    rows.sort(key=lambda r:r['area_m2'],reverse=True)
    report={'footprint_area_m2':total,'overlap_area_m2':overlap,'overlap_fraction':overlap/total,'over_5_percent':sum(r['fraction']>.05 for r in rows),'empty_ground_footprints':empty,'top_30':rows[:30],'buildings':rows}
    (ROOT/'docs/city_road_overlaps.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:v for k,v in report.items() if not isinstance(v,list)})
if __name__=='__main__':main()
