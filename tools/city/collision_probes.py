#!/usr/bin/env python3
"""Find clear paths inside real concavities and courtyards for physics regression."""
import json
from shapely.geometry import shape,Polygon,LineString
from shapely.ops import unary_union
from export_blocks import ROOT,polygons
records=[r for p in (ROOT/'assets/city/manifests').glob('*.json') for r in json.loads(p.read_text())['buildings']]
all_polys=unary_union([shape(r['clipped_geometry']) for r in records]);probes={}
for r in records:
    if not r['in_bounds']:continue
    poly=shape(r['clipped_geometry'])
    for part in polygons(poly):
        regions=[('courtyard',Polygon(ring)) for ring in part.interiors]+[('concavity',part.convex_hull.difference(part))]
        for kind,region in regions:
            if kind in probes:continue
            safe=region.difference(all_polys).buffer(-1.5)
            if safe.is_empty:continue
            p=safe.representative_point()
            for dx,dz in [(2,0),(0,2)]:
                line=LineString([(p.x-dx,p.y-dz),(p.x+dx,p.y+dz)])
                if safe.covers(line):
                    probes[kind]={'id':r['id'],'kind':kind,'from':[p.x-dx,r['ground']+1,p.y-dz],'to':[p.x+dx,r['ground']+1,p.y+dz]};break
    if len(probes)==2:break
(ROOT/'assets/city/collision_probes.json').write_text(json.dumps(list(probes.values()),indent=2)+'\n');print(probes)
