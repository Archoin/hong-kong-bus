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
        if 'headroom_cut' in row:hasher.update((ROOT/row['headroom_cut']['file']).read_bytes())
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
    vertices=[];faces=[];colors=[];metas=[];records=[];block_failures=[]
    for row in manifest['buildings']:
        raw,indices=read_mesh(row);base=row['ground'];low=min(p[2] for p in raw)
        coords=[(row['x']+x-cx,-row['z']+y+cz,base+z-low-cy) for x,y,z in raw]
        mesh=bpy.data.meshes.new('Source');mesh.from_pydata(coords,[],[indices[i:i+3] for i in range(0,len(indices),3)]);mesh.update()
        original=bmesh.new();original.from_mesh(mesh);bpy.data.meshes.remove(mesh)
        # Inspect a throw-away BMesh; never weld, repair or reorient source faces.
        original.normal_update()
        open_edges=sum(e.is_boundary for e in original.edges)
        # Open survey shells have origin-dependent signed volume. Evaluate
        # in source coordinates, before terrain/block translations.
        volume=0.0
        for i in range(0,len(indices),3):
            a,b,c=(raw[j] for j in indices[i:i+3])
            volume+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6.0
        original.free()
        source_faces=[tuple(indices[i:i+3]) for i in range(0,len(indices),3)]
        flipped=0
        if volume<0:
            source_faces=[tuple(reversed(f)) for f in source_faces]
            flipped=len(source_faces)
            print('CITY_NEGATIVE_VOLUME',row['id'],volume,flush=True)
        cut_faces=[]
        if 'headroom_cut' in row:
            # tools/city/headroom_cuts.py: survey triangles inside carriageway x
            # (road + 5.1 m) replaced by their remainder plus kerb fascia/soffit.
            import numpy as np
            cut=np.load(ROOT/row['headroom_cut']['file']);removed=set(int(k) for k in cut['removed'])
            source_faces=[f for k,f in enumerate(source_faces) if k not in removed]
            for tri in cut['added']:
                cut_faces.append(([(row['x']+x-cx,-row['z']+y+cz,base+z-low-cy) for x,y,z in tri],tuple(reversed(range(3))) if volume<0 else (0,1,2)))
        seed=int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16);t=.60+(seed%19)/100
        tint=(t,t,t,1);start_faces=len(faces);offset=len(vertices)
        # Per-building facade metadata for the PBR look (classic look ignores UVs):
        # UV0 = (seed 0..1, world ground height), UV1 = (surveyed height, footprint size).
        meta=((seed%100003)/100003.0,base,row['height'],0.0)
        vertices.extend(coords)
        faces.extend(tuple(offset+i for i in f) for f in source_faces)
        colors.extend([tint]*len(source_faces));metas.extend([meta]*len(source_faces))
        for tri,order in cut_faces:
            base_index=len(vertices);vertices.extend(tri);faces.append(tuple(base_index+i for i in order));colors.append(tint);metas.append(meta)
        actual=max(p[2] for p in coords)-min(p[2] for p in coords)
        if abs(actual-row['height'])>.01:block_failures.append({'id':row['id'],'reason':'Source height differs','survey':row['height'],'built':actual})
        # Skirts follow the ground footprint minus the carriageway (the collision
        # shape, courtyard rings included). The full top-down footprint includes
        # overhangs and decks over roads, whose skirts stood up out of the road.
        def polygon_parts(geom):
            if geom['type']=='Polygon':return [geom['coordinates']] if geom['coordinates'] else []
            if geom['type']=='MultiPolygon':return [c for c in geom['coordinates'] if c]
            if geom['type']=='GeometryCollection':return [p for g in geom['geometries'] for p in polygon_parts(g)]
            return []
        parts=polygon_parts(row['clipped_geometry'])
        skirt_faces=0
        for part in parts:
            for ring in part:
                # Positive signed area in (x,z) is CCW in 2D, which maps to CW in Blender (x,-z)
                # so outward normal requires reversing the horizontal edge order.
                ccw=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))>0
                for a,b in zip(ring,ring[1:]):
                    offset=len(vertices)
                    vertices.extend([(x-cx,-z+cz,y-cy) for x,z,y in [(a[0],a[1],row['skirt_bottom']),(b[0],b[1],row['skirt_bottom']),(b[0],b[1],base),(a[0],a[1],base)]])
                    faces.append((offset,offset+3,offset+2,offset+1) if ccw else (offset,offset+1,offset+2,offset+3));colors.append(tint);metas.append(meta);skirt_faces+=2
        records.append({k:row[k] for k in ['id','sheet','ground','skirt_bottom','terrain_min','collision_pieces','ground_geometry','clipped_geometry','in_bounds','trim_fraction','nudge'] }|{'surveyed_height':row['height'],'built_height':actual,'open_boundary_edges':open_edges,'reoriented_faces':flipped,'signed_volume':volume,'visual_cut':False,'skirt_triangles':skirt_faces,'headroom_cut':row.get('headroom_cut'),'output_triangles':len(source_faces)+len(cut_faces)+skirt_faces,'source_triangles':len(indices)//3,'output_faces':len(faces)-start_faces})
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(vertices,[],faces);mesh.update();mesh.materials.append(material)
    attr=mesh.color_attributes.new(name='Color',type='FLOAT_COLOR',domain='CORNER')
    for face,tint in zip(mesh.polygons,colors):
        for li in face.loop_indices:attr.data[li].color=tint
    # glTF export stores v as 1-v; pre-flip so Godot reads the raw values.
    uv0=mesh.uv_layers.new(name='Meta');uv1=mesh.uv_layers.new(name='Meta2')
    for face,meta in zip(mesh.polygons,metas):
        for li in face.loop_indices:uv0.data[li].uv=(meta[0],1.0-meta[1]);uv1.data[li].uv=(meta[2],1.0-meta[3])
    obj=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(obj);obj.select_set(True);bpy.context.view_layer.objects.active=obj
    mod=obj.modifiers.new('Triangles','TRIANGULATE');bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,export_apply=True,export_texcoords=True,export_normals=True,export_materials='EXPORT',export_extras=False)
    block={'name':name,'path':'res://assets/city/blocks/'+path.name,'center':manifest['center'],'triangles':len(obj.data.polygons),'bytes':path.stat().st_size,'manifest':'res://assets/city/manifests/'+report_path.name,'building_count':len(records)}
    report_path.write_text(json.dumps({'input_hash':digest,'glb_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'block':block,'buildings':records,'failures':block_failures},separators=(',',':'))+'\n')
    failures.extend(block_failures);index.append(block);print('CITY_BUILT',name,len(records),block['triangles'],round(time.monotonic()-start,2),'seconds',flush=True)
(ROOT/'assets/city/city_index.json').write_text(json.dumps({'version':2,'source':'© Lands Department, HKSAR Government, via DATA.GOV.HK','blocks':index},indent=2)+'\n')
(ROOT/'docs/city_mesh_failures.json').write_text(json.dumps(failures,indent=2)+'\n')
print('CITY_COMPLETE',len(index),'blocks',sum(b['bytes'] for b in index),'bytes',len(failures),'failures',flush=True)
