"""Ground footprints and old/new roads, including every moved/tight edge."""
import json, math
from PIL import Image,ImageDraw
from shapely.geometry import shape,box,LineString
from shapely.ops import unary_union
from corner_chamfers import chamfer
from export_blocks import ROOT,polygons
from ground_footprints import ground_footprint
old=json.loads((ROOT/'tools/source/city/road_baseline.json').read_text());new=json.loads((ROOT/'assets/map_data/district.json').read_text());fit=json.loads((ROOT/'docs/street_fit_measurements.json').read_text())
rows=[r for f in (ROOT/'tools/source/city/blocks').glob('*.json') for r in json.loads(f.read_text())['buildings']]
footprints=[ground_footprint(r) for r in rows]
old_corridor=unary_union([LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).buffer(e['width']/2) for e in old['edges']])
new_corridor=shape(new['carriageway'])
chamfer_cuts=[p.difference(chamfer(p,r['id'])) for r,p in zip(rows,footprints) if r['id'] in {c['building_id'] for c in json.loads((ROOT/'tools/source/city/collision_chamfers.json').read_text())}]
out=ROOT/'captures/city_geometry';out.mkdir(parents=True,exist_ok=True)
def draw_view(name,bounds):
    image=Image.new('RGB',(1200,900),'#17252a');draw=ImageDraw.Draw(image)
    x0,z0,x1,z1=bounds;scale=min(1160/(x1-x0),820/(z1-z0))
    def xy(p):return (20+(p[0]-x0)*scale,60+(p[1]-z0)*scale)
    region=box(*bounds)
    for p in footprints:
        for part in polygons(p.intersection(region)):
            draw.polygon([xy(v) for v in part.exterior.coords],fill='#a4a8a7')
    for corridor,color in [(old_corridor,'#936c58'),(new_corridor,'#329ca6')]:
        for part in polygons(corridor.intersection(region)):
            for ring in [part.exterior,*part.interiors]:draw.line([xy(v) for v in ring.coords],fill=color,width=1)
    for cut in chamfer_cuts:
        for part in polygons(cut.intersection(region)):draw.polygon([xy(v) for v in part.exterior.coords],fill='#ff5454')
    for data,color,width in [(old,'#ed8b59',1),(new,'#53dfe1',2)]:
        for e in data['edges']:
            a=(e['a'][0],e['a'][2]);b=(e['b'][0],e['b'][2])
            if region.intersects(__import__('shapely').geometry.LineString([a,b])):draw.line([xy(a),xy(b)],fill=color,width=width)
    chamfer_path=ROOT/'tools/source/city/collision_chamfers.json'
    if chamfer_path.exists():
        for c in json.loads(chamfer_path.read_text()):
            if region.covers(__import__('shapely').geometry.Point(c['corner'])):
                x,y=xy(c['corner']);r=c['depth']*scale
                draw.ellipse((x-r,y-r,x+r,y+r),outline='#ff5454',width=3)
    draw.text((20,15),name+' | grey: ground; orange/cyan: old/fitted lines + corridor edges; red: chamfer',fill='white')
    image.save(out/(name+'.png'))
draw_view('street_fit_overview',(-700,-412,700,412))
for k in sorted(set(fit['edges_moved_over_2m']+[r['edge'] for r in fit['tight']])):
    e=new['edges'][k];x=(e['a'][0]+e['b'][0])/2;z=(e['a'][2]+e['b'][2])/2
    draw_view('street_fit_edge_%04d'%k,(x-45,z-32,x+45,z+32))

for i,c in enumerate(json.loads((ROOT/'tools/source/city/collision_chamfers.json').read_text())):
    x,z=c['corner'];draw_view('chamfer_%02d_%s'%(i,c['building_id']),(x-10,z-7,x+10,z+7))
