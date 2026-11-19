"""Generic incremental geometry-only survey export. Run in Blender background."""
import bpy,bmesh,json,sys,hashlib,math,time,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'tools/city'))
from landsd_to_blender import read_mesh
parser=argparse.ArgumentParser();parser.add_argument('--detail',action='store_true');parser.add_argument('--force',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
if args.detail:
    # Retain the Phase 0 authored detail kit as an explicit, separate opt-in tool.
    exec(compile((ROOT/'tools/city/detail_kit.py').read_text(),'detail_kit.py','exec'));sys.exit()
out=ROOT/'assets/city/blocks';out.mkdir(parents=True,exist_ok=True)
reports=ROOT/'assets/city/manifests';reports.mkdir(parents=True,exist_ok=True)
index=[];failures=[]
code_hash=hashlib.sha256(Path(__file__).read_bytes()+(ROOT/'tools/city/landsd_to_blender.py').read_bytes()).digest()
for manifest_path in sorted((ROOT/'tools/source/city/blocks').glob('block_*.json')):
    start=time.monotonic();manifest=json.loads(manifest_path.read_text());name=manifest['name'];cx,cy,cz=manifest['center'];path=out/(name+'.glb');report_path=reports/(name+'.json')
    hasher=hashlib.sha256(code_hash+manifest_path.read_bytes())
    for row in manifest['buildings']:
        source_path=ROOT/row['file'];source_bytes=source_path.read_bytes();hasher.update(source_bytes)
        for buffer in json.loads(source_bytes)['buffers']:hasher.update((source_path.parent/buffer['uri']).read_bytes())
    digest=hasher.hexdigest()
    if not args.force and path.exists() and report_path.exists():
        previous=json.loads(report_path.read_text())
        if previous.get('input_hash')==digest and previous.get('glb_sha256')==hashlib.sha256(path.read_bytes()).hexdigest():
            index.append(previous['block']);failures.extend(previous['failures']);print('CITY_SKIP',name,flush=True);continue
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    for mesh in list(bpy.data.meshes):
        if mesh.users==0:bpy.data.meshes.remove(mesh)
    for mat in list(bpy.data.materials):
        if mat.users==0:bpy.data.materials.remove(mat)
    material=bpy.data.materials.new('SurveyClay');material.use_nodes=True;material.use_backface_culling=True
    bs=material.node_tree.nodes.get('Principled BSDF');bs.inputs['Roughness'].default_value=.9
    color=material.node_tree.nodes.new('ShaderNodeVertexColor');color.layer_name='Color';material.node_tree.links.new(color.outputs['Color'],bs.inputs['Base Color'])
    vertices=[];faces=[];colors=[];records=[];block_failures=[]
    def append_mesh(bm,tint):
        bm.verts.ensure_lookup_table();bm.verts.index_update();offset=len(vertices)
        vertices.extend(tuple(v.co) for v in bm.verts)
        faces.extend(tuple(offset+v.index for v in f.verts) for f in bm.faces)
        colors.extend([tint]*len(bm.faces))
    for row in manifest['buildings']:
        raw,indices=read_mesh(row);base=row['ground'];low=min(p[2] for p in raw)
        coords=[(row['x']+x*.8-cx,-row['z']+y*.8+cz,base+z-low-cy) for x,y,z in raw]
        mesh=bpy.data.meshes.new('Source');mesh.from_pydata(coords,[],[indices[i:i+3] for i in range(0,len(indices),3)]);mesh.update()
        original=bmesh.new();original.from_mesh(mesh);bpy.data.meshes.remove(mesh)
        bmesh.ops.remove_doubles(original,verts=list(original.verts),dist=.00001)
        before=[f.normal.copy() for f in original.faces]
        bmesh.ops.recalc_face_normals(original,faces=list(original.faces));original.normal_update()
        open_edges=sum(e.is_boundary for e in original.edges)
        flipped=sum(a.dot(f.normal)<-.5 for a,f in zip(before,original.faces))
        seed=int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16);t=.60+(seed%19)/100
        tint=(t,t,t,1);heights=[];start_faces=len(faces)
        if row['clearance_trim_m2']<1e-5:
            append_mesh(original,tint);heights=[v.co.z for v in original.verts]
        else:
            # Convex partition is essential: applying all concave boundary planes
            # to one mesh would erase valid wings and courtyard walls.
            for cell in row['collision_pieces']:
                bm=original.copy();center=[sum(p[j] for p in cell)/len(cell) for j in range(2)]
                for a,b in zip(cell,cell[1:]+cell[:1]):
                    dx,dz=b[0]-a[0],b[1]-a[1];nx,nz=dz,-dx
                    if nx*(center[0]-a[0])+nz*(center[1]-a[1])>0:nx,nz=-nx,-nz
                    bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.000001,plane_co=(a[0]-cx,-a[1]+cz,0),plane_no=(nx,-nz,0),clear_outer=True)
                if bm.faces:
                    append_mesh(bm,tint);heights.extend(v.co.z for f in bm.faces for v in f.verts)
                bm.free()
        original.free()
        actual=max(heights)-min(heights) if heights else 0
        if abs(actual-row['height'])>1.5:block_failures.append({'id':row['id'],'reason':'Height differs after road clearance','survey':row['height'],'built':actual})
        # One skirt shell for each polygon, including courtyard rings. No internal
        # partition walls, no changes to the surveyed facade above ground.
        geom=row['clipped_geometry'];parts=[geom['coordinates']] if geom['type']=='Polygon' else geom['coordinates']
        for part in parts:
            for ring in part:
                for a,b in zip(ring,ring[1:]):
                    offset=len(vertices)
                    vertices.extend([(x-cx,-z+cz,y-cy) for x,z,y in [(a[0],a[1],row['skirt_bottom']),(b[0],b[1],row['skirt_bottom']),(b[0],b[1],base),(a[0],a[1],base)]])
                    faces.append((offset,offset+1,offset+2,offset+3));colors.append(tint)
        records.append({k:row[k] for k in ['id','sheet','ground','skirt_bottom','terrain_min','collision_pieces','clipped_geometry','in_bounds','trim_fraction','nudge'] }|{'surveyed_height':row['height'],'built_height':actual,'open_boundary_edges':open_edges,'reoriented_faces':flipped,'source_triangles':len(indices)//3,'output_faces':len(faces)-start_faces})
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(vertices,[],faces);mesh.update();mesh.materials.append(material)
    attr=mesh.color_attributes.new(name='Color',type='FLOAT_COLOR',domain='CORNER')
    for face,tint in zip(mesh.polygons,colors):
        for li in face.loop_indices:attr.data[li].color=tint
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj);obj.select_set(True);bpy.context.view_layer.objects.active=obj
    mod=obj.modifiers.new('Triangles','TRIANGULATE');bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,export_apply=True,export_texcoords=False,export_normals=True,export_materials='EXPORT',export_extras=False)
    block={'name':name,'path':'res://assets/city/blocks/'+path.name,'center':manifest['center'],'triangles':len(obj.data.polygons),'bytes':path.stat().st_size,'manifest':'res://assets/city/manifests/'+report_path.name,'building_count':len(records)}
    report_path.write_text(json.dumps({'input_hash':digest,'glb_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'block':block,'buildings':records,'failures':block_failures},separators=(',',':'))+'\n')
    failures.extend(block_failures);index.append(block);print('CITY_BUILT',name,len(records),block['triangles'],round(time.monotonic()-start,2),'seconds',flush=True)
(ROOT/'assets/city/city_index.json').write_text(json.dumps({'version':2,'source':'© Lands Department, HKSAR Government, via DATA.GOV.HK','blocks':index},indent=2)+'\n')
(ROOT/'docs/city_mesh_failures.json').write_text(json.dumps(failures,indent=2)+'\n')
print('CITY_COMPLETE',len(index),'blocks',sum(b['bytes'] for b in index),'bytes',len(failures),'failures',flush=True)
