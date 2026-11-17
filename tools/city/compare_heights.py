#!/usr/bin/env python3
"""Polygon-overlap comparison, with match coverage retained for audit."""
import json, statistics
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from export_blocks import ROOT, footprint

data=json.loads((ROOT/'assets/map_data/district.json').read_text())
rows=json.loads((ROOT/'assets/map_data/landsd_11-SW-8A_index.json').read_text())['buildings']
polys=[Polygon(b['points']).buffer(0) for b in data['buildings']]
tree=STRtree(polys);matches=[]
for row in rows:
    poly=footprint(row)
    candidates=[(poly.intersection(polys[i]).area,int(i)) for i in tree.query(poly)]
    if not candidates:continue
    area,i=max(candidates)
    coverage=area/poly.area if poly.area else 0
    if area<1 or coverage<.2:continue
    b=data['buildings'][i]
    matches.append({'landsd_id':row['id'],'osm_id':b['osm_id'],'surveyed_height':row['height'],'legacy_height':b['height'],'coverage':round(coverage,4),'difference':round(row['height']-b['height'],3)})
errors=[abs(m['difference']) for m in matches]
result={'method':'Maximum polygon overlap, at least 1m² and 20% LandsD coverage. Many-to-one matches are retained; this is not a parcel-identity assertion. Road-clipped OSM polygons can have low coverage.','sheet_buildings':len(rows),'matches':len(matches),'unique_osm':len(set(m['osm_id'] for m in matches)),'median_absolute_difference_m':statistics.median(errors),'over_10m_fraction':sum(e>10 for e in errors)/len(errors),'rows':matches}
(ROOT/'docs/city_height_comparison.json').write_text(json.dumps(result,indent=2)+'\n')
print({k:v for k,v in result.items() if k!='rows'})
