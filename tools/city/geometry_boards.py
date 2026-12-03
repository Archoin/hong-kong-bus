#!/usr/bin/env python3
"""Plan evidence with survey footprints, OSM, and measured corridors."""
import json
from PIL import Image,ImageDraw,ImageFont
from shapely.geometry import shape,LineString
from export_blocks import ROOT,polygons
OUT=ROOT/'captures/city_geometry';OUT.mkdir(parents=True,exist_ok=True)
data=json.loads((ROOT/'assets/map_data/district.json').read_text())
rows=[r for p in (ROOT/'tools/source/city/blocks').glob('*.json') for r in json.loads(p.read_text())['buildings']]
font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',22)
def board(name,bounds,old=False):
    im=Image.new('RGB',(1440,980),'#20282d');d=ImageDraw.Draw(im)
    x0,z0,x1,z1=bounds;scale=min(1380/(x1-x0),880/(z1-z0))
    def p(v):return (30+(v[0]-x0)*scale,70+(v[1]-z0)*scale)
    for r in rows:
        for poly in polygons(shape(r['footprint_geometry'])):d.polygon([p(v) for v in poly.exterior.coords],fill='#9da4a6',outline='#333b3e')
    for b in data['buildings']:d.line([p(v) for v in b['points']+[b['points'][0]]],fill='#5acbe5',width=1)
    widths=json.loads((ROOT/'assets/map_data/street_widths.json').read_text())
    for e in data['edges']:
        width=widths[e['name']]['old'] if old else e['width']
        d.line([p((e['a'][0],e['a'][2])),p((e['b'][0],e['b'][2]))],fill='#cf8855',width=max(1,round((width+.6)*scale)))
    d.rectangle((0,0,1440,58),fill='#20282d');d.text((24,15),name+' | survey grey · OSM cyan · carriageway + 0.3m amber',font=font,fill='white');im.save(OUT/(name+'.png'))
board('roads_before',(-880,-592,880,592),True);board('roads_after',(-880,-592,880,592))
for sheet,bounds in [('7B',(-880,-480,-650,124)),('7D',(-880,124,-650,592)),('8A',(-650,-480,98,124)),('8B',(98,-480,848,124)),('8C',(-650,124,98,726)),('8D',(98,124,848,726))]:board('overlay_'+sheet,bounds)
