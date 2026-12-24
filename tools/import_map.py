"""Build a compact ODbL-derived street/building dataset from an OSM XML extract.
Rebuild dependency: shapely (pip install --target /tmp/hkbus-map-deps shapely pillow).
Original XML is retained under tools/map_source and is not shipped in the game.
"""
import sys, json, math, random, collections, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,'/tmp/hkbus-map-deps')
from shapely.geometry import Point, LineString, Polygon, box, shape
from shapely.ops import unary_union, split, linemerge
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
ORIGIN=(114.1515,22.2858); SCALE=1.0
XMET=111320*math.cos(math.radians(ORIGIN[1]))*SCALE; ZMET=111320*SCALE
# Kennedy Town -> Wan Chai: the union of the 15 surveyed Lands Department sheets.
BOUNDS=(-2906,-475,2344,1325)
sys.path.insert(0,str(ROOT/'tools/city'))
import numpy as np
from landsd_index import SHEETS as SURVEY_SHEETS
from landsd_terrain import sheet_tile, Projector
_projector=Projector({'origin':ORIGIN,'scale':SCALE,'x_m_per_deg':XMET,'z_m_per_deg':ZMET})
def _tile_polygon(sheet):
 e0,n0,e1,n1=sheet_tile(sheet)
 return Polygon([tuple(_projector(e,n)) for e,n in [(e0,n0),(e1,n0),(e1,n1),(e0,n1)]])
REGION=unary_union([_tile_polygon(sh) for sh in SURVEY_SHEETS]).buffer(-1.0).intersection(box(*BOUNDS))
def project(lon,lat):return ((lon-ORIGIN[0])*XMET,(ORIGIN[1]-lat)*ZMET)
def unproject(x,z):return ORIGIN[0]+x/XMET,ORIGIN[1]-z/ZMET
root=ET.parse(ROOT/'tools/map_source/osm_raw/north_shore.osm').getroot()
nodes={int(n.attrib['id']):project(float(n.attrib['lon']),float(n.attrib['lat'])) for n in root.findall('node')}
ways=[]
for way in root.findall('way'):
 tags={t.attrib['k']:t.attrib['v'] for t in way.findall('tag')}
 points=[nodes[int(n.attrib['ref'])] for n in way.findall('nd') if int(n.attrib['ref']) in nodes]
 if len(points)>1:ways.append((int(way.attrib['id']),tags,points))
# Surveyed bare-earth terrain (Lands Department TERRAIN meshes, tools/city/landsd_terrain.py),
# 2 m grid in metres above Principal Datum. Sea and gaps read as the harbour level.
WATER_LEVEL=1.3
_tg=np.load(ROOT/'tools/source/city/terrain_grid.npz')
_TH=np.nan_to_num(_tg['heights'].astype(np.float64),nan=WATER_LEVEL);_TX0,_TZ0=[float(v) for v in _tg['origin']];_TS=float(_tg['step'])
_TNZ,_TNX=_TH.shape
def terrain(x,z):
 fx=max(0,min(_TNX-1.000001,(x-_TX0)/_TS));fz=max(0,min(_TNZ-1.000001,(z-_TZ0)/_TS))
 c=int(fx);r=int(fz);u=fx-c;v=fz-r
 return float((_TH[r,c]*(1-u)+_TH[r,c+1]*u)*(1-v)+(_TH[r+1,c]*(1-u)+_TH[r+1,c+1]*u)*v)

def line_parts(g):
 if g.is_empty:return []
 if g.geom_type=='LineString':return [g]
 if hasattr(g,'geoms'):return [v for v in g.geoms if v.geom_type=='LineString']
 return []
ROAD_TYPES={'primary','primary_link','secondary','secondary_link','tertiary','tertiary_link','residential','unclassified','trunk','trunk_link'}
CLASS_WIDTH={'trunk':20,'trunk_link':9,'primary':16,'primary_link':9,'secondary':13,'secondary_link':8,'tertiary':11,'tertiary_link':8,'residential':8,'unclassified':8}
raw=[];flyovers=[];pedestrian=[]
street_widths=json.loads((ROOT/'assets/map_data/street_widths.json').read_text())
for oid,t,ps in ways:
 line=LineString(ps); clipped=line.intersection(REGION)
 if clipped.is_empty:continue
 name=t.get('name:en',t.get('name',''))
 if t.get('highway') in ['steps','pedestrian']:
  for part in line_parts(clipped):pedestrian.append({'points':[list(p) for p in part.coords],'name':name,'steps':t.get('highway')=='steps'})
 if t.get('highway') not in ROAD_TYPES and not (t.get('highway')=='service' and name.startswith('Des Voeux')):continue
 if t.get('tunnel') in ['yes','building_passage'] or int(t.get('layer','0'))<0:continue
 if t.get('bridge') or int(t.get('layer','0'))>0:
  if 'Connaught' in name or 'Rumsey' in name:
   for part in line_parts(clipped):flyovers.append({'points':[list(p) for p in part.coords],'name':name})
  continue
 if 'Bypass' in name:continue
 width=26 if name.startswith('Connaught') else 23 if name.startswith('Des Voeux') else 16 if "Queen's Road Central" in name else 13 if name in ['Hollywood Road','Bonham Strand','Wing Lok Street','Jervois Street'] else 11.5
 if name in street_widths:width=street_widths[name].get('old',width)
 else:
  # Outside the original district: OSM lane count when mapped, else the road class.
  try:width=min(26,max(7,float(t.get('lanes','').split(';')[0])*3.3+1.5))
  except ValueError:width=CLASS_WIDTH.get(t.get('highway'),9)
 for part in line_parts(clipped):
  # Keep source junction vertices; densify long edges for hillside conformity.
  ps=list(part.coords)
  for a,b in zip(ps,ps[1:]):
   length=math.dist(a,b)
   if length<.3:continue
   count=max(1,math.ceil(length/14))
   for k in range(count):
    aa=(a[0]+(b[0]-a[0])*k/count,a[1]+(b[1]-a[1])*k/count);bb=(a[0]+(b[0]-a[0])*(k+1)/count,a[1]+(b[1]-a[1])*(k+1)/count)
    raw.append({'a':aa,'b':bb,'width':width,'name':name,'osm_id':oid,'tram':name.startswith('Des Voeux')})
# Rebuild a shared coordinate graph and keep the largest connected street component.
lookup={}; verts=[];edges=[]
def node(p):
 key=(round(p[0],2),round(p[1],2))
 if key not in lookup:lookup[key]=len(verts);verts.append(key)
 return lookup[key]
for e in raw:e['i']=node(e['a']);e['j']=node(e['b']);edges.append(e)
adj=collections.defaultdict(set)
for e in edges:adj[e['i']].add(e['j']);adj[e['j']].add(e['i'])
components=[];seen=set()
for i in range(len(verts)):
 if i in seen:continue
 comp=set([i]);seen.add(i);todo=[i]
 while todo:
  n=todo.pop()
  for j in adj[n]:
   if j not in seen:seen.add(j);comp.add(j);todo.append(j)
 components.append(comp)
main=max(components,key=len); remap={old:new for new,old in enumerate(sorted(main))}
verts3=[[verts[i][0],round(terrain(*verts[i]),3),verts[i][1]] for i in sorted(main)]
edges=[e for e in edges if e['i'] in main and e['j'] in main]
for e in edges:e['i']=remap[e['i']];e['j']=remap[e['j']];e['a']=verts3[e['i']];e['b']=verts3[e['j']]
# Fit by stable graph ids; all downstream road geometry uses these vertices.
sys.path.insert(0,str(ROOT/'tools/city'))
from apply_street_fit import apply as apply_street_fit, relocate
street_fit=apply_street_fit(edges,verts3,terrain)
baseline=json.loads((ROOT/'tools/source/city/road_baseline.json').read_text()) if street_fit else None
if street_fit:
 # Ramp endpoints inherit road displacement, fading over the first/last 50m.
 for way in flyovers:
  points=way['points'];stations=[0.0]
  for a,b in zip(points,points[1:]):stations.append(stations[-1]+math.dist(a,b))
  displacements=[]
  for x,z in (points[0],points[-1]):
   anchor,k,t=relocate([x,0,z],baseline['edges'],edges,terrain)
   e=baseline['edges'][k];old_x=e['a'][0]*(1-t)+e['b'][0]*t;old_z=e['a'][2]*(1-t)+e['b'][2]*t
   displacements.append((anchor[0]-old_x,anchor[2]-old_z))
  shifted=[]
  for (x,z),station in zip(points,stations):
   weights=[max(0,1-station/50),max(0,1-(stations[-1]-station)/50)]
   norm=max(1,sum(weights))
   shifted.append([x+sum(w*d[0] for w,d in zip(weights,displacements))/norm,z+sum(w*d[1] for w,d in zip(weights,displacements))/norm])
  way['points']=shifted
# Tram movement follows actual railway=tram geometry, independent of car-junction topology.
import heapq
rail_lookup={};rail_nodes=[];rail_adj=collections.defaultdict(list)
def rail_node(p):
 key=(round(p[0],3),round(p[1],3))
 if key not in rail_lookup:rail_lookup[key]=len(rail_nodes);rail_nodes.append(key)
 return rail_lookup[key]
for oid,t,ps in ways:
 if t.get('railway')!='tram' or t.get('service')=='siding':continue
 for part in line_parts(LineString(ps).intersection(REGION)):
  coords=list(part.coords)
  for a,b in zip(coords,coords[1:]):
   i=rail_node(a);j=rail_node(b);length=math.dist(a,b)
   rail_adj[i].append((j,length));rail_adj[j].append((i,length))
rail_components=[];seen=set()
for i in range(len(rail_nodes)):
 if i in seen:continue
 comp={i};todo=[i];seen.add(i)
 while todo:
  for j,_ in rail_adj[todo.pop()]:
   if j not in seen:seen.add(j);comp.add(j);todo.append(j)
 rail_components.append(comp)
rail_main=max(rail_components,key=lambda c:max(rail_nodes[i][0] for i in c)-min(rail_nodes[i][0] for i in c))
start=min(rail_main,key=lambda i:rail_nodes[i][0]);end=max(rail_main,key=lambda i:rail_nodes[i][0])
queue=[(0,start)];dist={start:0};previous={}
while queue:
 cost,n=heapq.heappop(queue)
 if n==end:break
 if cost>dist[n]:continue
 for j,c in rail_adj[n]:
  if cost+c<dist.get(j,float('inf')):dist[j]=cost+c;previous[j]=n;heapq.heappush(queue,(cost+c,j))
rail_path=[];n=end
while n!=start:rail_path.append(rail_nodes[n]);n=previous[n]
rail_path.append(rail_nodes[start]);rail_path.reverse()
tram_path=[]
for a,b in zip(rail_path,rail_path[1:]):
 count=max(1,math.ceil(math.dist(a,b)/8))
 for j in range(count):
  x=a[0]+(b[0]-a[0])*j/count;z=a[1]+(b[1]-a[1])*j/count
  tram_path.append([round(x,3),round(terrain(x,z),3),round(z,3)])
x,z=rail_path[-1];tram_path.append([x,terrain(x,z),z])
if street_fit:
 moved_rails=[]
 for p in tram_path:
  anchor,k,t=relocate(p,baseline['edges'],edges,terrain,lambda e:e.get('tram'))
  e=baseline['edges'][k]
  old_x=e['a'][0]*(1-t)+e['b'][0]*t;old_z=e['a'][2]*(1-t)+e['b'][2]*t
  x=p[0]+anchor[0]-old_x;z=p[2]+anchor[2]-old_z
  moved_rails.append([x,terrain(x,z),z])
 tram_path=moved_rails
 rail_path=[(p[0],p[2]) for p in tram_path]
rail_line=LineString(rail_path)
for e in edges:
 e['tram']=rail_line.distance(Point((e['a'][0]+e['b'][0])/2,(e['a'][2]+e['b'][2])/2))<9

# Roads already lie on the surveyed ground; no flattening is applied.
for p in tram_path:p[1]=round(terrain(p[0],p[2]),3)
# Continuous visible curb boundaries avoid stacked lane stripes at intersections.
paint_union=unary_union([LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).buffer(e['width']/2-.35,cap_style=1,join_style=1) for e in edges])
if street_fit:paint_union=shape(street_fit['carriageway']).buffer(-.35)
paint_parts=[paint_union] if paint_union.geom_type=='Polygon' else list(paint_union.geoms)
curb_lines=[]
for poly in paint_parts:
 for ring in [poly.exterior]+list(poly.interiors):
  curb_lines.append([[round(x,2),round(z,2)] for x,z in ring.simplify(.25).coords])

# Road setbacks are deliberate; real narrow streets widened by 0–4m for a 6m minibus.
roads_union=unary_union([LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])]).buffer(e['width']/2+2.4,cap_style=1,join_style=1) for e in edges])
if street_fit:roads_union=shape(street_fit['carriageway']).buffer(2.4)
landmark_names=['Western Market','Man Mo Temple','Central Market','The Center','PMQ']
landmarks={};buildings=[];rng=random.Random(8311)
for oid,t,ps in ways:
 name=t.get('name:en',t.get('name',''))
 if len(ps)<4 or ps[0]!=ps[-1]:continue
 poly=Polygon(ps)
 if not poly.is_valid:poly=poly.buffer(0)
 if poly.is_empty or not poly.intersects(REGION):continue
 if name in landmark_names and (t.get('building') or name not in landmarks):
  landmarks[name]={'center':list(poly.centroid.coords)[0],'polygon':list(poly.exterior.coords) if poly.geom_type=='Polygon' else [],'tags':{k:v for k,v in t.items() if k in ['height','building:levels','building','name:zh']}}
 if 'building' not in t or t.get('building') in ['roof','construction','no']:continue
 if poly.area<25 or poly.area>22000:continue
 poly=poly.intersection(REGION).difference(roads_union)
 if poly.is_empty:continue
 parts=[poly] if poly.geom_type=='Polygon' else [p for p in poly.geoms if p.geom_type=='Polygon']
 for part in parts:
  if part.area<32:continue
  part=part.simplify(.55,preserve_topology=True)
  if part.area<32:continue
  x,z=part.centroid.coords[0]
  try:h=float(t.get('height','').split(' ')[0])*.72
  except ValueError:
   try:h=float(t.get('building:levels',''))*2.9
   except ValueError:h=rng.choice([14,18,23,29,36,44,55,68])*(1.15 if x>140 else 1)
  if name=='Western Market':h=17
  elif name=='Man Mo Temple':h=8
  elif name=='The Center':h=220
  h=max(9,min(230,h))
  buildings.append({'osm_id':oid,'name':name,'points':[[round(v,2) for v in p] for p in list(part.exterior.coords)[:-1]],'height':round(h,2),'base':round(min(terrain(*p) for p in part.exterior.coords),3),'style':('glass' if h>80 or t.get('building')=='office' else 'tenement'),'seed':rng.randrange(100000)})
# OSM sometimes contains an outline and an almost identical building part.
# Retain the larger footprint once, avoiding flickering coplanar facades.
from shapely.strtree import STRtree
accepted=[];polys=[]
for b in sorted(buildings,key=lambda b:Polygon(b['points']).area,reverse=True):
 poly=Polygon(b['points'])
 if not poly.is_valid:poly=poly.buffer(0)
 duplicate=False
 for existing in polys:
  if existing.intersects(poly) and existing.intersection(poly).area>poly.area*.88:
   duplicate=True;break
 if not duplicate:accepted.append(b);polys.append(poly)
buildings=accepted

# Native coastline reference, joined into mainland boundary. Ferry piers remain separate features.
coastlines=[]
for oid,t,ps in ways:
 if t.get('natural')=='coastline':
  for p in line_parts(LineString(ps).intersection(REGION)):
   coastlines.append([list(c) for c in p.coords])
# Shoreline from the surveyed terrain: for each x, the northernmost z where at
# least 60 m of continuous ground (above harbour level) starts. Piers shorter than
# that are excluded; the result is median-filtered across 80 m.
# Roads dug below sea level look like sea here; tools/city/shoreline.py corrects them once the ground is built.
_first=[]
for x in range(BOUNDS[0],BOUNDS[2]+1,16):
 i=int(round((x-_TX0)/_TS));col=_TH[:,max(0,min(_TNX-1,i))]>WATER_LEVEL+0.45;found=BOUNDS[1]
 run=0
 for j in range(_TNZ):
  run=run+1 if col[j] else 0
  if run*_TS>=60:found=_TZ0+(j-run+1)*_TS;break
 _first.append((x,found))
clean=[(x,sorted(z for xx,z in _first if abs(xx-x)<=40)[len([1 for xx,_ in _first if abs(xx-x)<=40])//2]) for x,_ in _first]
def shore_z(x):
 for a,b in zip(clean,clean[1:]):
  if a[0]<=x<=b[0]:return a[1]+(b[1]-a[1])*(x-a[0])/max(.01,b[0]-a[0])
 return clean[0][1] if x<clean[0][0] else clean[-1][1]
shore=[[round(x,2),round(shore_z(x),2)] for x in range(BOUNDS[0],BOUNDS[2]+1,16)]
# Stop sites are real places; service bays are projected to the nearest connected drivable street.
# Each game stop is a real Transport Department stop (tools/map_source/td_stops).
# (game name, short label, TD stop id, zone, road the stop point sits on)
sites=[
 ('Western Market','WESTERN','3024','market','Connaught Road West'),
 ('Macau Ferry Terminal','FERRY','1499','harbour','Connaught Road Central'),
 ('Waterfront Park','WATERFRONT','12875','harbour','Connaught Road West'),
 ('Dried Seafood Street','SEAFOOD','624','market','Des Voeux Road West'),
 ('Bonham Strand','BONHAM','323',"market","Queen's Road Central"),
 ('Hollywood Road Park','HOLLYWOOD','1507','heritage','Hollywood Road'),
 ('Cat Street / Lok Ku','CAT ST','1508','heritage','Hollywood Road'),
 ('Man Mo Temple','MAN MO','1509','heritage','Hollywood Road'),
 ('PMQ / Aberdeen St','PMQ','1511','creative','Hollywood Road'),
 ('Central Market','CENTRAL','8001','business','Des Voeux Road Central'),
 ('SoHo / Gage Street','SOHO','20003519','nightlife',"Queen's Road Central"),
 ('Sheung Wan Station','MTR','8010','business','Des Voeux Road Central')]
td_stops={str(r['stop_id']):r for r in json.loads((ROOT/'tools/map_source/td_stops/stops_in_bounds.json').read_text())['stops']}
colors=['efb64b','5cd9dd','80c6ad','ea926d','e2b789','badd72','ed8fbd','d6da78','aa9fe3','ff9175','d98bcc','87b9e8']
# Choose lateral bay position at the unchanged along-road station.
bay_failures=[]
if street_fit:
 from ground_footprints import ground_footprint
 from landsd_index import SHEETS
 from check_projection import audit_seams
 from export_blocks import footprint
 indexed=[(s,r) for s in SHEETS for r in json.loads((ROOT/f'assets/map_data/landsd_{s}_index.json').read_text())['buildings']]
 kept,_=audit_seams(indexed,[footprint(r) for _,r in indexed])
 survey_rows=[indexed[i][1] for i in sorted(kept)]
 bay_polys=[ground_footprint(r) for r in survey_rows];bay_tree=STRtree(bay_polys)
 bay_carriageway=shape(street_fit['carriageway']).buffer(-.3)
def bay_offset(x,z,left,width,desired,label,edge=None):
 if not street_fit:return desired,x,z
 def valid_at(px,pz):
  limit=max(0,width/2-1.55)
  offsets=[limit*k/max(1,math.ceil(limit/.05)) for k in range(math.ceil(limit/.05)+1)]
  valid=[]
  for offset in offsets:
   p=Point(px+left[0]*offset,pz+left[1]*offset)
   tangent=(-left[1],left[0])
   bus=Polygon([(p.x+tangent[0]*along+left[0]*across,p.y+tangent[1]*along+left[1]*across) for along,across in [(-3.1,-1.25),(-3.1,1.25),(3.1,1.25),(3.1,-1.25)]])
   if p.distance(bay_polys[int(bay_tree.nearest(p))])>=2.5 and bay_carriageway.covers(bus):valid.append(offset)
  return valid
 valid=valid_at(x,z)
 if valid:return min(valid,key=lambda v:abs(v-desired)),x,z
 if edge is not None:
  ex,ez=edge['b'][0]-edge['a'][0],edge['b'][2]-edge['a'][2];elen=math.hypot(ex,ez)
  if elen>1e-3:
   tx,tz=ex/elen,ez/elen
   for delta in sorted([d for d in range(-10,11,2) if d!=0],key=abs):
    nx,nz=x+tx*delta,z+tz*delta
    if Point(nx,nz).distance(LineString([(edge['a'][0],edge['a'][2]),(edge['b'][0],edge['b'][2])]))<0.5:
     v2=valid_at(nx,nz)
     if v2:return min(v2,key=lambda v:abs(v-desired)),nx,nz
 bay_failures.append({'name':label,'reason':'No lateral bay with 2.5m building clearance and full bus/kerb clearance'})
 return min(max(0,width/2-1.55),max(0,desired)),x,z
def edge_line(e):return LineString([(e['a'][0],e['a'][2]),(e['b'][0],e['b'][2])])
stops=[]
for idx,(name,short,stop_id,zone,road) in enumerate(sites):
 real=td_stops[stop_id];rx,rz=project(real['lon'],real['lat']);pt=Point(rx,rz)
 candidates=[e for e in edges if e['name']==road]
 assert candidates,f'{name}: road {road} is not in the game network'
 edge=min(candidates,key=lambda e:edge_line(e).distance(pt))
 a=edge['a'];b=edge['b'];line=edge_line(edge);q=line.interpolate(line.project(pt));x,z=q.coords[0]
 dx=b[0]-a[0];dz=b[2]-a[2];length=math.hypot(dx,dz);dx/=length;dz/=length
 # Hong Kong drives on the left: travel so the real stop's kerb is on the left.
 if (rx-x)*dz-(rz-z)*dx<0:dx=-dx;dz=-dz
 left=(dz,-dx)
 offset,x,z=bay_offset(x,z,left,edge['width'],edge['width']/2-2.3,name,edge)
 pos=(x+left[0]*offset,z+left[1]*offset); curb=(x+left[0]*(edge['width']/2+1.5),z+left[1]*(edge['width']/2+1.5))
 stops.append({'name':name,'short':short,'position':[round(pos[0],2),round(terrain(*pos),3),round(pos[1],2)],'curb':[round(curb[0],2),round(terrain(*curb),3),round(curb[1],2)],'tangent':[round(dx,5),0,round(dz,5)],'color':colors[idx],'zone':zone,'street':edge['name'],'width':edge['width'],
  'td_stop':{'id':stop_id,'kind':real['kind'],'name_en':real['name_en'],'name_zh':real['name_zh'],'routes':real['routes'],'point':[round(rx,2),round(rz,2)],'bay_distance_m':round(math.hypot(pos[0]-rx,pos[1]-rz),2)}})
# Free roam: the race stops plus real TD stops spread across the expanded map.
import colorsys
from shapely.strtree import STRtree as _Tree
def district_of(x,z):
 if x<-2150:return 'Kennedy Town'
 if x<-1250:return 'Shek Tong Tsui'
 if x<-650:return 'Sai Ying Pun'
 if x<300:return 'Sheung Wan'
 if x<1150:return 'Central'
 if x<1750:return 'Admiralty'
 return 'Wan Chai'
def pretty(name):
 name=name.split(',')[0].strip()
 if name.isupper() or name.islower():name=' '.join(w.capitalize() if len(w)>2 or i==0 else w.lower() for i,w in enumerate(name.split()))
 return name.replace(' Of ',' of ').replace(' And ',' and ')
roam_stops=[dict(s,race_index=i,district=district_of(s['position'][0],s['position'][2])) for i,s in enumerate(stops)]
chosen=[(s['position'][0],s['position'][2]) for s in stops]
_lines=[edge_line(e) for e in edges];_tree=_Tree(_lines)
inner=REGION.buffer(-40)
cands=[]
for r in td_stops.values():
 rx,rz=project(r['lon'],r['lat'])
 if not inner.contains(Point(rx,rz)):continue
 cands.append((len(r['routes'])+(3 if r['kind']=='franchised_bus' else 0),str(r['stop_id']),r,rx,rz))
cands.sort(key=lambda c:(-c[0],c[1]))
names=set(s['name'] for s in roam_stops)
for score,sid,real,rx,rz in cands:
 if len(roam_stops)>=60:break
 if any(math.hypot(rx-x,rz-z)<320 for x,z in chosen):continue
 pt=Point(rx,rz);edge=edges[int(_tree.nearest(pt))];line=edge_line(edge)
 if line.distance(pt)>edge['width']/2+12 or edge['width']<6.5:continue
 a=edge['a'];b=edge['b'];q=line.interpolate(line.project(pt));x,z=q.coords[0]
 dx=b[0]-a[0];dz=b[2]-a[2];length=math.hypot(dx,dz)
 if length<1:continue
 dx/=length;dz/=length
 if (rx-x)*dz-(rz-z)*dx<0:dx=-dx;dz=-dz
 left=(dz,-dx)
 before=len(bay_failures)
 offset,x,z=bay_offset(x,z,left,edge['width'],edge['width']/2-2.3,sid,edge)
 if len(bay_failures)>before:
  bay_failures.pop();continue
 name=pretty(real['name_en'])
 if not name or name in names:name=(name+' / '+edge['name']) if name else edge['name']
 if name in names:continue
 names.add(name)
 pos=(x+left[0]*offset,z+left[1]*offset);curb=(x+left[0]*(edge['width']/2+1.5),z+left[1]*(edge['width']/2+1.5))
 hue=(len(roam_stops)*0.618034)%1.0;rgb=colorsys.hsv_to_rgb(hue,.45,.92)
 short=name.upper().replace('STREET','ST').replace('ROAD','RD')
 short=' '.join(short.split()[:2])[:12]
 roam_stops.append({'name':name,'short':short,'position':[round(pos[0],2),round(terrain(*pos),3),round(pos[1],2)],'curb':[round(curb[0],2),round(terrain(*curb),3),round(curb[1],2)],'tangent':[round(dx,5),0,round(dz,5)],'color':'%02x%02x%02x'%tuple(int(c*255) for c in rgb),'zone':district_of(pos[0],pos[1]).lower(),'district':district_of(pos[0],pos[1]),'street':edge['name'],'width':edge['width'],'race_index':-1,
  'td_stop':{'id':sid,'kind':real['kind'],'name_en':real['name_en'],'name_zh':real['name_zh'],'routes':real['routes'],'point':[round(rx,2),round(rz,2)],'bay_distance_m':round(math.hypot(pos[0]-rx,pos[1]-rz),2)}})
 chosen.append(pos)
print('Free-roam stops:',len(roam_stops))
# Spawn 20m behind the first stop on the same road, in the same kerb lane, facing the bay.
t=stops[0]['tangent'];back=Point(stops[0]['position'][0]-t[0]*20,stops[0]['position'][2]-t[2]*20)
spawn_edge=min([e for e in edges if e['name']==stops[0]['street']],key=lambda e:edge_line(e).distance(back))
spawn_line=edge_line(spawn_edge);spawn_anchor=spawn_line.interpolate(spawn_line.project(back))
ex=spawn_edge['b'][0]-spawn_edge['a'][0];ez=spawn_edge['b'][2]-spawn_edge['a'][2];length=math.hypot(ex,ez);ex/=length;ez/=length
if ex*t[0]+ez*t[2]<0:ex=-ex;ez=-ez
spawn_tangent=[ex,0,ez];left=(ez,-ex)
offset,ax,az=bay_offset(spawn_anchor.x,spawn_anchor.y,left,spawn_edge['width'],spawn_edge['width']/2-2.3,'Spawn',spawn_edge)
spawn=[ax+left[0]*offset,0,az+left[1]*offset]
spawn[1]=terrain(spawn[0],spawn[2])
output={'curb_lines':curb_lines,'tram_route':tram_path,'source':'OpenStreetMap contributors, ODbL 1.0; downloaded 2026-11-14','projection':{'origin':ORIGIN,'scale':SCALE,'x_m_per_deg':XMET,'z_m_per_deg':ZMET},'bounds':list(BOUNDS),'nodes':verts3,'edges':edges,'buildings':buildings,'landmarks':landmarks,'coast':shore,'coastlines':coastlines,'flyovers':flyovers,'pedestrian':pedestrian,'stops':stops,'spawn':spawn,'spawn_heading':math.atan2(-spawn_tangent[0],-spawn_tangent[2]),'terrain':{'origin':[_TX0,_TZ0],'step':_TS,'nx':_TNX,'nz':_TNZ,'file':'res://assets/map_data/terrain_heights.bin','water_level':WATER_LEVEL,'attribution':'Lands Department 3D Visualisation Map terrain (surveyed), via DATA.GOV.HK'},'region':[list(c) for c in REGION.exterior.coords],'roam_stops':roam_stops}
(ROOT/'docs/city_bay_failures.json').write_text(json.dumps(bay_failures,indent=2)+'\n')
if street_fit:output['carriageway']=street_fit['carriageway'] # the junction shapes stay in street_fit.json: 56 MB that nothing reads from here
(ROOT/'assets/map_data/district.json').write_text(json.dumps(output,separators=(',',':')))
(ROOT/'assets/map_data/terrain_heights.bin').write_bytes(_TH.astype('<f4').tobytes())
# Ungraded survey; tools/city/road_heights.py puts the surveyed roads in.
(ROOT/'tools/source/city/terrain_raw.bin').write_bytes(_TH.astype('<f4').tobytes())
# Build-time grid for tools/city (export_blocks, headroom_cuts): same surveyed heights.
(ROOT/'assets/map_data/height_grid.json').write_text(json.dumps({'origin':[_TX0,_TZ0],'step':_TS,'heights':[[round(float(v),3) for v in row] for row in _TH]},separators=(',',':')))
# Runtime constants are generated from the same source as the district.
import re
script=ROOT/'scripts/district.gd'
text=script.read_text()
for constant,key in [('RACE_STOP_POS','position'),('RACE_STOP_CURBS','curb'),('RACE_STOP_TANGENTS','tangent')]:
 value='['+','.join('Vector3('+','.join(map(str,stop[key]))+')' for stop in stops)+']'
 text=re.sub(r'^const '+constant+r' = .*$',lambda m:'const '+constant+' = '+value,text,flags=re.M)
text=re.sub(r'^const SPAWN_POSITION = .*$',lambda m:'const SPAWN_POSITION = Vector3('+','.join(map(str,spawn))+')',text,flags=re.M)
text=re.sub(r'^const SPAWN_HEADING = .*$',lambda m:'const SPAWN_HEADING = '+repr(output['spawn_heading']),text,flags=re.M)
script.write_text(text)

print('Map:',len(verts3),'nodes,',len(edges),'edges,',len(buildings),'building footprints,',len(flyovers),'flyover pieces')
print('Disconnected components:',sorted([len(c) for c in components],reverse=True)[:10])
print('Road length:',round(sum(math.dist(e['a'],e['b']) for e in edges)), 'm')
print('Stops:')
for i,s in enumerate(stops):print(i,s['name'],s['street'],s['position'])
# A source-derived geographic atlas: real footprint locations and drivable network.
W,H=2400,1000;im=Image.new('RGB',(W,H),'#142d3c');d=ImageDraw.Draw(im)
fontpath='/System/Library/Fonts/Supplemental/Arial.ttf'
try:font=ImageFont.truetype(fontpath,20);small=ImageFont.truetype(fontpath,16);title=ImageFont.truetype(fontpath,36)
except:font=small=title=ImageFont.load_default()
def pix(p):return (int(50+(p[0]-BOUNDS[0])/(BOUNDS[2]-BOUNDS[0])*(W-100)),int(125+(p[1]-BOUNDS[1])/(BOUNDS[3]-BOUNDS[1])*(H-200)))
d.text((50,30),'HONG KONG BUS / GEOGRAPHIC REFERENCE ATLAS',fill='#ffe4a5',font=title)
d.text((50,78),'Kennedy Town → Wan Chai   |   OSM streets, surveyed Lands Department terrain   |   5,250 × 1,800 game metres',fill='#b5d7da',font=font)
for b in buildings:d.polygon([pix(p) for p in b['points']],fill='#687777' if b['style']=='tenement' else '#6a919e')
for e in edges:d.line([pix((e['a'][0],e['a'][2])),pix((e['b'][0],e['b'][2]))],fill='#e2ad62' if e['tram'] else '#9bb0ac',width=max(2,int(e['width']*.45)))
d.line([pix(p) for p in shore],fill='#55c9d4',width=4)
for i,s in enumerate(stops):
 x,y=pix((s['position'][0],s['position'][2]));d.ellipse((x-13,y-13,x+13,y+13),fill='#'+s['color']);d.text((x-6,y-10),str(i+1),fill='#102d36',font=small)
 d.text((x+17,y-11),s['short'],fill='#fff0ca',font=small,stroke_width=2,stroke_fill='#142d3c')
d.text((50,H-45),'© OpenStreetMap contributors • ODbL 1.0. Terrain: Copernicus DEM via Open-Meteo. Game streets widened and simplified; not navigation data.',fill='#b5d7da',font=small)
(ROOT/'docs/map').mkdir(parents=True,exist_ok=True);im.save(ROOT/'docs/map/geographic_atlas.png')
