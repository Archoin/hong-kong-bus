#!/usr/bin/env python3
"""Review targets for every large cut, missing footprint, tall skirt and height loss."""
import json
from export_blocks import ROOT
from landsd_index import SHEETS
selection=json.loads((ROOT/'docs/city_geometry_selection.json').read_text());audit=json.loads((ROOT/'docs/city_geometry_audit.json').read_text())
rows={r['id']:r for s in SHEETS for r in json.loads((ROOT/f'assets/map_data/landsd_{s}_index.json').read_text())['buildings']}
built={r['id']:r for p in (ROOT/'assets/city/manifests').glob('*.json') for r in json.loads(p.read_text())['buildings']}
flags={}
for r in selection['over_15_percent']:flags.setdefault(r['id'],[]).append('road loss %.1f%%'%(r['fraction']*100))
for r in audit['height_errors']:flags.setdefault(r['id'],[]).append('height loss')
for r in audit['skirts_over_5m']:flags.setdefault(r['id'],[]).append('skirt %.1fm'%r['depth'])
result=[]
for id,reasons in sorted(flags.items()):
    r=rows[id];b=built.get(id);base=b['ground'] if b else 0
    result.append({'id':id,'target':[r['x'],base+r['height']*.5,r['z']],'height':r['height'],'reasons':reasons})
(ROOT/'assets/city/review_flags.json').write_text(json.dumps(result,indent=2)+'\n');print('Flagged review targets',len(result))
