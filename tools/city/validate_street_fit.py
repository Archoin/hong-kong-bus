"""Report road-fit gates independently of the fitting implementation."""
import json, math, heapq, hashlib
from pathlib import Path
from shapely.geometry import shape, Point, LineString, Polygon
ROOT=Path(__file__).resolve().parents[2]
def distances(data,stop_points=None):
    adj={i:[] for i in range(len(data['nodes']))}
    for e in data['edges']:
        length=math.dist(e['a'],e['b']);adj[e['i']].append((e['j'],length));adj[e['j']].append((e['i'],length))
    # Same stop points on both graphs, so route deltas measure only the road fit.
    stops=[min(adj,key=lambda k:math.dist(data['nodes'][k],p)) for p in (stop_points or [s['position'] for s in data['stops']])];result={}
    for i,start in enumerate(stops):
        dist={start:0};todo=[(0,start)]
        while todo:
            d,n=heapq.heappop(todo)
            if d>dist[n]:continue
            for nxt,cost in adj[n]:
                if d+cost<dist.get(nxt,float('inf')):dist[nxt]=d+cost;heapq.heappush(todo,(d+cost,nxt))
        for j in range(i+1,len(stops)):result[f'{i+1}-{j+1}']=dist[stops[j]]
    return result

def main():
    old=json.loads((ROOT/'tools/source/city/road_baseline.json').read_text());new=json.loads((ROOT/'assets/map_data/district.json').read_text());fit=json.loads((ROOT/'assets/map_data/street_fit.json').read_text())
    # The Pedder Street Underpass (tools/city/underpass.py) replaces the OSM ramp
    # edges by its own carriageways: the street fit is compared without both.
    plan=ROOT/'assets/map_data/underpass.json'
    replaced=set(json.loads(plan.read_text()).get('replaces',[])) if plan.exists() else set()
    old_streets=[e for e in old['edges'] if e['osm_id'] not in replaced];new_streets=[e for e in new['edges'] if not e.get('underpass')]
    street_nodes=sorted({n for e in new_streets for n in (e['i'],e['j'])})
    points=[s['position'] for s in new['stops']];before=distances(old,points);after=distances(new,points)
    routes=[{'stops':key,'before':v,'after':after[key],'fraction':after[key]/v-1} for key,v in before.items()]
    corridor=shape(new['carriageway']);bays=[]
    for s in new['stops']+[{'name':'Spawn','position':new['spawn'],'tangent':[-math.sin(new['spawn_heading']),0,-math.cos(new['spawn_heading'])]}]:
        p=Point(s['position'][0],s['position'][2]);t=s['tangent'];side=(-t[2],t[0]);bus=Polygon([(p.x+t[0]*a+side[0]*b,p.y+t[2]*a+side[1]*b) for a,b in [(-3.1,-1.25),(-3.1,1.25),(3.1,1.25),(3.1,-1.25)]]);bays.append({'name':s['name'],'bus_inside_with_kerb_margin':corridor.buffer(-.3).covers(bus),'center_inside':corridor.covers(p),'distance_to_kerb':p.distance(corridor.boundary)})
    report={'district_sha256':hashlib.sha256((ROOT/'assets/map_data/district.json').read_bytes()).hexdigest(),'topology_identical':[(e['i'],e['j'],e['osm_id']) for e in old_streets]==[(e['i'],e['j'],e['osm_id']) for e in new_streets], 'max_node_move':max(math.hypot(old['nodes'][k][0]-new['nodes'][k][0],old['nodes'][k][2]-new['nodes'][k][2]) for k in street_nodes),'widened_edges':[i for i,(a,b) in enumerate(zip(old_streets,new_streets)) if b['width']>a['width']+.001],'underpass_edges':len(new['edges'])-len(new_streets), 'stop_order_and_streets':[s['name'] for s in old['stops']]==[s['name'] for s in new['stops']],'td_stops':[{'name':s['name'],'td_id':s['td_stop']['id'],'street':s['street'],'bay_distance_m':s['td_stop']['bay_distance_m']} for s in new['stops']],'td_stop_max_distance':max(s['td_stop']['bay_distance_m'] for s in new['stops']),'routes':routes,'route_failures':[r for r in routes if abs(r['fraction'])>.03],'bays':bays,'tram_max_step':max(math.dist(a,b) for a,b in zip(new['tram_route'],new['tram_route'][1:])),'chamfers':json.loads((ROOT/'tools/source/city/collision_chamfers.json').read_text()) if (ROOT/'tools/source/city/collision_chamfers.json').exists() else []}
    (ROOT/'docs/street_fit_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:v for k,v in report.items() if k not in ['routes','bays']})
if __name__=='__main__':main()
