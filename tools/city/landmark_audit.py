#!/usr/bin/env python3
"""Tier A anchors from committed OSM, without downloading or inventing geometry."""
import json,xml.etree.ElementTree as ET
from shapely.geometry import Point,Polygon,shape
from shapely.strtree import STRtree
from export_blocks import ROOT
j=json.loads((ROOT/'assets/map_data/district.json').read_text());proj=j['projection'];osm=ET.parse(ROOT/'tools/map_source/sheung_wan.osm').getroot()
def project(n):return ((float(n.attrib['lon'])-proj['origin'][0])*proj['x_m_per_deg'],-(float(n.attrib['lat'])-proj['origin'][1])*proj['z_m_per_deg'])
nodes={n.attrib['id']:project(n) for n in osm.findall('node')}
records=[r for p in (ROOT/'tools/source/city/blocks').glob('*.json') for r in json.loads(p.read_text())['buildings']];polys=[shape(r['footprint_geometry']) for r in records];tree=STRtree(polys)
anchors=[]
for e in osm.findall('way')+osm.findall('node'):
    tags={t.attrib['k']:t.attrib['v'] for t in e.findall('tag')};name=tags.get('name:en',tags.get('name',''))
    if name not in ['Western Market','Man Mo Temple','Central Market','PMQ','Lit Shing Kung','Sheung Wan Municipal Services Building','Hollywood Road Park','Macau Ferry Terminal','Sheung Wan Station','Sheung Wan (Shun Tak Centre)']:continue
    if e.tag=='way':
        points=[nodes[n.attrib['ref']] for n in e.findall('nd') if n.attrib['ref'] in nodes]
        if len(points)<3:continue
        center=Polygon(points).buffer(0).centroid
    else:center=Point(project(e))
    if not (-700<=center.x<=700 and -412<=center.y<=412):continue
    i=int(tree.nearest(center));distance=center.distance(polys[i]);anchors.append({'name':name,'osm_id':e.attrib['id'],'osm_type':e.tag,'anchor':[center.x,center.y],'landsd_id':records[i]['id'],'distance_m':distance,'height':records[i]['height'],'pass':distance<=15,'note':'Nearest geometry only; a park/station POI does not identify a pavilion, gate or vent shaft.'})
for name,index in [('Dried Seafood Street corner block',3)]:
    p=j['stops'][index]['curb'];center=Point(p[0],p[2]);i=int(tree.nearest(center));anchors.append({'name':name,'anchor':[center.x,center.y],'landsd_id':records[i]['id'],'distance_m':center.distance(polys[i]),'height':records[i]['height'],'note':'No named OSM corner-building anchor; stop curb proxy, unvalidated identity.'})
(ROOT/'docs/city_landmark_audit.json').write_text(json.dumps(anchors,indent=2)+'\n')
print(len(anchors),'landmark anchors;',sum(not a.get('pass',True) for a in anchors),'distance failures; park subfeatures and corner identity unvalidated')
