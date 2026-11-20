"""Apply only enumerated survey-corner collision chamfers, never visual edits."""
import json,math
from shapely.geometry import Polygon,Point
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def chamfer(geometry,building_id):
    path=ROOT/'tools/source/city/collision_chamfers.json'
    if not path.exists():return geometry
    for record in json.loads(path.read_text()):
        if record['building_id']!=building_id:continue
        depth=record['depth'];assert 0<depth<=1.5
        corner=tuple(record['corner']);found=False
        for part in ([geometry] if geometry.geom_type=='Polygon' else getattr(geometry,'geoms',[])):
            if part.geom_type!='Polygon':continue
            points=list(part.exterior.coords)[:-1]
            for i,p in enumerate(points):
                if math.dist(p,corner)>1e-5:continue
                a,b=points[i-1],points[(i+1)%len(points)]
                u=(a[0]-p[0],a[1]-p[1]);v=(b[0]-p[0],b[1]-p[1]);la=math.hypot(*u);lb=math.hypot(*v)
                if min(la,lb)<1e-6:continue
                # Never chamfer an approximately straight wall or a concave vertex.
                if abs(u[0]*v[1]-u[1]*v[0])/(la*lb)<.2:continue
                cut=Polygon([p,(p[0]+u[0]*min(depth,la)/la,p[1]+u[1]*min(depth,la)/la),(p[0]+v[0]*min(depth,lb)/lb,p[1]+v[1]*min(depth,lb)/lb)])
                if not part.covers(cut.representative_point()):continue
                geometry=geometry.difference(cut);found=True;break
            if found:break
        if not found:raise ValueError('Chamfer is not a convex survey corner: '+building_id)
    return geometry
