"""Blender background build of the Phase 0 surveyed block and reusable detail kit.
No simplification. Road-boundary bisects only where widened roads intrude.
"""
import bpy, bmesh, json, sys, math, random, hashlib
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/city'))
from landsd_to_blender import read_mesh
manifest=json.loads((ROOT/'tools/source/city/bonham.json').read_text())
grid=json.loads((ROOT/'assets/map_data/height_grid.json').read_text())
def height(x,z):
    u=(x-grid['origin'][0])/2;v=(z-grid['origin'][1])/2
    i=max(0,min(len(grid['heights'][0])-2,int(u)));j=max(0,min(len(grid['heights'])-2,int(v)))
    u=max(0,min(1,u-i));v=max(0,min(1,v-j));h=grid['heights']
    return (h[j][i]*(1-u)+h[j][i+1]*u)*(1-v)+(h[j+1][i]*(1-u)+h[j+1][i+1]*u)*v
cx,cz=manifest['center'];cy=height(cx,cz)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
materials=[]
for name in ['Facade','Detail','Signs']:
    m=bpy.data.materials.new(name);m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Roughness'].default_value=.88
    color=m.node_tree.nodes.new('ShaderNodeVertexColor');color.layer_name='Color'
    m.node_tree.links.new(color.outputs['Color'],bs.inputs['Base Color'])
    materials.append(m)

def paint(obj,color,slot=1):
    obj.data.materials.clear();obj.data.materials.append(materials[slot])
    rgb=tuple(int(color[i:i+2],16)/255 for i in (0,2,4))+(1,)
    attr=obj.data.color_attributes.new(name='Color',type='FLOAT_COLOR',domain='CORNER')
    for c in attr.data:c.color_srgb=rgb
    if not obj.data.uv_layers:obj.data.uv_layers.new(name='UVMap')
    return obj

def box(name,p,size,color,angle=0,slot=1):
    bpy.ops.mesh.primitive_cube_add(size=1,location=p)
    obj=bpy.context.object;obj.name=name;obj.dimensions=size;obj.rotation_euler.z=angle
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    paint(obj,color,slot)
    return obj

def prism(name,points,base,top):
    n=len(points); verts=[(x-cx,-z+cz,y-cy) for y in [base,top] for x,z in points]
    faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(verts,[],faces);mesh.update()
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj)
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
    return obj

palette=['c58b50','83a28a','ae705a','d3c7ac','929c9c','83aeb0','d2b776','b89d8b']
report=[]
for bi,row in enumerate(manifest['buildings']):
    seed=int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16);rng=random.Random(seed)
    verts,indices=read_mesh(row);base=height(row['x'],row['z']); low=min(p[2] for p in verts)
    coords=[(row['x']+x*.8-cx,-row['z']+y*.8+cz,base+z-low-cy) for x,y,z in verts]
    mesh=bpy.data.meshes.new(row['id']);mesh.from_pydata(coords,[],[indices[i:i+3] for i in range(0,len(indices),3)]);mesh.update()
    obj=bpy.data.objects.new(row['id'],mesh);bpy.context.collection.objects.link(obj)
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
    # Survey surfaces can be open. Bisect only at road-corridor boundaries;
    # volume booleans on open shells can incorrectly retain the cutter's walls.
    bm=bmesh.new();bm.from_mesh(obj.data)
    for px,pz,nx,nz in row['cut_planes']:
        cut=bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.00001,plane_co=(px-cx,-pz+cz,0),plane_no=(nx,-nz,0),clear_outer=True,clear_inner=False)
        edges=[e for e in cut['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
        if edges:bmesh.ops.holes_fill(bm,edges=edges,sides=0)
    bm.to_mesh(obj.data);bm.free()
    if not obj.data.vertices:raise RuntimeError('Empty clearance mesh '+row['id'])
    actual=max(v.co.z for v in obj.data.vertices)-min(v.co.z for v in obj.data.vertices)
    if abs(actual-row['height'])>1.5:raise RuntimeError('Height lost '+row['id']+' actual='+str(actual)+' survey='+str(row['height']))
    paint(obj,palette[bi%8],0)
    uv=obj.data.uv_layers.active
    for p in obj.data.polygons:
        for li in p.loop_indices:
            v=obj.data.vertices[obj.data.loops[li].vertex_index].co
            uv.data[li].uv=((v.x if abs(p.normal.y)>.5 else v.y)/3.0,v.z/3.0)
    skirt=prism('Foundation',row['safe_footprint'],base-3.5,base+.03);paint(skirt,'777b72')
    # Roof hut, tank, service box, aerial: separate detail, real building unmodified.
    x=row['x']-cx;y=-row['z']+cz;top=base+row['height']-cy
    if bi%4!=3:
        box('RoofHut',(x,y,top+1),(2.8,2.4,2),'aaa793')
        box('Tank',(x+1,y,top+2.65),(1.4,1.4,1.2),'b9bcb3')
        box('Aerial',(x-1,y,top+3),(.06,.06,3),'545a57')
        box('AerialCrossbar',(x-1,y,top+4),(1.8,.06,.06),'545a57')
    points=row['safe_footprint'];facades=0
    for i,a in enumerate(points):
        b=points[(i+1)%len(points)];dx=b[0]-a[0];dz=b[1]-a[1];length=math.hypot(dx,dz)
        if length<4:continue
        mx=(a[0]+b[0])/2;mz=(a[1]+b[1])/2
        # Find road-facing outward wall and available pavement depth.
        nearest=None
        for edge in manifest['roads']:
            ax,az=edge['a'][0],edge['a'][2];ex,ez=edge['b'][0]-ax,edge['b'][2]-az
            t=max(0,min(1,((mx-ax)*ex+(mz-az)*ez)/(ex*ex+ez*ez)))
            q=(ax+ex*t,az+ez*t);dist=math.hypot(q[0]-mx,q[1]-mz)
            if nearest is None or dist<nearest[0]:nearest=(dist,q,edge['width']/2)
        dist,q,half=nearest
        if dist>half+12 or dist<.1:continue
        nx,nz=(q[0]-mx)/dist,(q[1]-mz)/dist
        if abs(nx*dx/length+nz*dz/length)>.3:continue
        tx,tz=dx/length,dz/length;angle=math.atan2(-tz,tx)
        def part(name,along,out,z,w,depth,h,col,slot=1):
            return box(name,(mx+tx*along+nx*out-cx,-mz-tz*along-nz*out+cz,base+z-cy),(w,depth,h),col,angle,slot)
        # Authored pavement modules follow the exported Godot height grid.
        pavement=min(2.4,max(0,dist-half-.05))
        if pavement>=1.8:
            count=max(1,math.ceil(length/2))
            for j in range(count):
                along=(j+.5)*length/count-length/2
                px=mx+tx*along+nx*pavement/2;pz=mz+tz*along+nz*pavement/2
                ph=height(px,pz)
                box('Paver',(px-cx,-pz+cz,ph-cy+.06),(length/count,pavement,.12),['927965','a18a70'][j%2],angle)
                px=mx+tx*along+nx*(pavement-.10);pz=mz+tz*along+nz*(pavement-.10)
                box('Kerb',(px-cx,-pz+cz,height(px,pz)-cy+.075),(length/count,.20,.15),'bbb6a2',angle)
            part('Manhole',0,pavement/2,.15,.5,.5,.025,'60655e')
            if length>9:
                part('LampPost',length*.4,.12,3.2,.12,.12,6.4,'53645c')
                part('LampHead',length*.4,.5,6.4,.4,.9,.14,'d8cf9d')
            if pavement>=2.2:
                part('Hydrant',-length*.4,.15,.35,.3,.3,.7,'a44433')
                part('HydrantCrossbar',-length*.4,.15,.52,.55,.15,.15,'a44433')
        lots=max(1,int(length/5));w=length/lots
        for lot in range(lots):
            along=(lot+.5)*w-length/2;kind=(bi+lot)%6
            part('ShopGlazing',along,.04,1.7,w-.3,.10,3.3,'354d50')
            if kind in [1,4]:
                for j in range(12):part('Shutter',along,.12,.3+j*.23,w-.4,.06,.06,'9d9b8b')
            else:
                for offset in [-w/2+.2,0,w/2-.2]:part('DoorFrame',along+offset,.14,1.6,.07,.10,3.1,'c5bca3')
            sign=part('BilingualFascia',along,.18,3.65,w-.16,.18,1.0,'ffffff',2)
            # All six signs occupy atlas's upper half, no Label3D nodes.
            col=kind%3;rr=kind//3
            for face in sign.data.polygons:
                for j,li in enumerate(face.loop_indices):
                    vertex=sign.data.vertices[sign.data.loops[li].vertex_index].co
                    u=vertex.x/(w-.16)+.5;v=vertex.z/1.0+.5
                    if face.normal.y>0:u=1-u
                    sign.data.uv_layers.active.data[li].uv=((col+(u*.94+.03))/3,.5+(1-rr+(v*.90+.05))*.25)
            if kind==0:
                part('TeaCounter',along,.12,.9,w-.5,.20,.15,'a98157')
            elif kind==2:
                for k in range(3):part('SeafoodBasket',along+(k-1)*.7,.2,.5,.6,.35,1.0,'ac9164')
            elif kind==3:
                for k in range(3):part('GroceryShelf',along,.12,.6+k*.6,w-.5,.25,.1,'b19a70')
            elif kind==5:
                part('BakeryDisplay',along,.12,1.0,w-.5,.3,1.6,'a48b66')
            part('Canopy',along,.45,2.95,w-.1,.9,.13,['8f5040','527960','b99859'][kind%3])
            for floor in range(2,min(18,int(row['height']/3))):
                if rng.random()<.57:
                    unit=along+rng.uniform(-w*.23,w*.23)
                    part('AC',unit,.40,floor*3-.45,.85,.65,.55,'b5b8ae')
                    part('ACGrille',unit,.75,floor*3-.45,.57,.04,.35,'59615c')
                if row['height']<30 and floor%2==0:
                    part('Balcony',along,.6,floor*3,w-.3,1.2,.14,'bdbaab')
                    part('BalconyRail',along,1.15,floor*3+.8,w-.3,.07,.07,'58665c')
                    for j in range(5):part('Baluster',along+(j-2)*(w-.4)/5,1.15,floor*3+.4,.05,.05,.8,'58665c')
            if dist-half>=3.2:
                part('GoodsCrate',along,.4,.35,.8,.65,.7,'ad8753')
                part('Goods',along,.4,.76,.65,.55,.13,'b4a16d')
        # Roof parapet and vertical service pipe add silhouette without changing survey walls.
        part('Pipe',length*.44,.16,row['height']/2,.09,.09,row['height'],'75796f')
        # Pavement props stay in the outer 0.3m strip; >=1.8m clear route.
        if dist-half>2.3:
            for along in [-length*.35,length*.35]:
                part('Bollard',along,dist-half-.2,.45,.13,.13,.9,'64736c')
            part('Bin',0,.25,.55,.45,.4,1.1,'527563')
        facades+=1
    report.append({'id':row['id'],'surveyed_height':row['height'],'built_height':round(actual,4),'ground':base,'trim_m2':row['clearance_trim_m2'],'footprint':row['safe_footprint'],'osm_match':row['osm_match'],'nudge':row.get('nudge',[0,0]),'facades':facades})
# Merge by material, retaining authored details but limiting draw calls to three.
for mat in materials:
    bpy.ops.object.select_all(action='DESELECT')
    objects=[o for o in bpy.context.scene.objects if o.type=='MESH' and o.data.materials and o.data.materials[0]==mat]
    for o in objects:o.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active=objects[0];bpy.ops.object.join()
        obj=bpy.context.object;obj.name=mat.name
        mod=obj.modifiers.new('ExportTriangles','TRIANGULATE');bpy.ops.object.modifier_apply(modifier=mod.name)
bpy.ops.object.select_all(action='SELECT')
source=ROOT/'tools/source/city';out=ROOT/'assets/city/blocks';out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(source/'kit.blend'))
path=out/(manifest['name']+'.glb')
bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,export_apply=True,export_texcoords=True,export_normals=True,export_materials='EXPORT',export_extras=False)
triangles=sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type=='MESH')
index={'version':1,'phase':0,'source':'3D building data: © Lands Department, HKSAR Government, via DATA.GOV.HK','blocks':[{'name':manifest['name'],'path':'res://assets/city/blocks/'+path.name,'center':[cx,cy,cz],'triangles':triangles,'bytes':path.stat().st_size,'buildings':report}]}
(ROOT/'assets/city/city_index.json').write_text(json.dumps(index,indent=2)+'\n')
print('CITY_BLOCK_COMPLETE',triangles,path.stat().st_size)
