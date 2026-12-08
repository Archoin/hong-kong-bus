"""Apply measured fit to the importer without changing graph identities."""
import json, math
from shapely.geometry import Point, LineString, shape, mapping
from shapely.ops import unary_union
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def apply(edges, nodes, terrain):
    path=ROOT/'assets/map_data/street_fit.json'
    if not path.exists():return None
    fit=json.loads(path.read_text())
    assert len(edges)==len(fit['edges']) and len(nodes)==len(fit['nodes']), 'Fit graph does not match importer'
    for k,e in enumerate(edges):
        row=fit['edges'][str(k)]
        assert (e['i'],e['j'],e['name'])==(row['i'],row['j'],row['name']), 'Fit edge identity differs'
        assert row['width']<=row['old_width']+.001
        e['width']=row['width']
    for k,p in enumerate(nodes):
        x,z=fit['nodes'][str(k)];p[:]=[x,round(terrain(x,z),3),z]
    return fit

def relocate(point, old_edges, edges, terrain, preferred=None):
    if callable(preferred):candidates=[i for i,e in enumerate(old_edges) if preferred(e)]
    else:candidates=[i for i,e in enumerate(old_edges) if preferred is None or preferred in e['name']]
    k=min(candidates,key=lambda i:LineString([(old_edges[i]['a'][0],old_edges[i]['a'][2]),(old_edges[i]['b'][0],old_edges[i]['b'][2])]).distance(Point(point[0],point[2])))
    old=old_edges[k];new=edges[k]
    line=LineString([(old['a'][0],old['a'][2]),(old['b'][0],old['b'][2])]);t=line.project(Point(point[0],point[2]),normalized=True)
    x=new['a'][0]+(new['b'][0]-new['a'][0])*t;z=new['a'][2]+(new['b'][2]-new['a'][2])*t
    return [x,terrain(x,z),z],k,t
