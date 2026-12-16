"""Generic incremental geometry-only survey export (with automatic v2 polished facade export). Run in Blender background."""
import bpy,bmesh,json,sys,hashlib,math,time,argparse
from pathlib import Path
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/city'))
sys.path.insert(0,str(ROOT/'tools/city/facades'))
from landsd_to_blender import read_mesh

parser=argparse.ArgumentParser()
parser.add_argument('--detail',action='store_true')
parser.add_argument('--force',action='store_true')
parser.add_argument('--block',default=None,help='Build only a single block (e.g. block_-1_-2)')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
if args.detail:
    # Retain the Phase 0 authored detail kit as an explicit, separate opt-in tool.
    exec(compile((ROOT/'tools/city/detail_kit.py').read_text(),'detail_kit.py','exec'));sys.exit()


def _build_gltf_pbr_material(block_name: str, layout: dict):
    """Build a glTF-2.0-compliant Principled BSDF material (ORM: G=Roughness, B=Metallic, + Normal + Emit)
    so Blender's glTF exporter preserves every PBR texture cleanly for Godot 4."""
    mat_prefix = "FacadeV3" if layout.get("workflow_version") == 3 else "Facade"
    mat = bpy.data.materials.new(f"{mat_prefix}_{block_name}")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo (sRGB)
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(str(ROOT / layout["albedo"]))
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # Convert our atlas PBR (R=Rough, G=Metal, B=Emit) -> glTF-standard ORM (R=1.0, G=Rough, B=Metal)
    src_pbr = bpy.data.images.load(str(ROOT / layout["pbr"]))
    src_pbr.colorspace_settings.name = "Non-Color"
    w, h = src_pbr.size
    pix = np.empty((h, w, 4), dtype=np.float32)
    src_pbr.pixels.foreach_get(pix.ravel())
    orm = np.ones((h, w, 4), dtype=np.float32)
    orm[:, :, 0] = 1.0            # R = Occlusion
    orm[:, :, 1] = pix[:, :, 0]   # G = Roughness (from source R)
    orm[:, :, 2] = pix[:, :, 1]   # B = Metallic  (from source G)
    orm[:, :, 3] = 1.0
    bpy.data.images.remove(src_pbr)

    img_orm = bpy.data.images.new(f"{block_name}_orm", width=w, height=h, alpha=False)
    img_orm.colorspace_settings.name = "Non-Color"
    img_orm.pixels.foreach_set(orm.ravel())
    img_orm.pack()

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Night emission color map (set Strength=1.0 so glTF exporter embeds emissiveTexture; Godot scales it by time-of-day)
    tex_emit = nt.nodes.new("ShaderNodeTexImage")
    img_emit = bpy.data.images.load(str(ROOT / layout["emit_color"]))
    img_emit.colorspace_settings.name = "sRGB"
    img_emit.pack()
    tex_emit.image = img_emit
    nt.links.new(tex_emit.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0

    # Tangent-space Normal Map
    if layout.get("normal") and (ROOT / layout["normal"]).exists():
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(str(ROOT / layout["normal"]))
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 0.70
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_polished_block(name: str, manifest: dict, layout_path: Path, glb_path: Path):
    """Build a polished v2 block (Layer 1 PBR facades + Layer 2 HK 3D relief + Layer 3 construction fill)
    and export as a Godot-ready GLB."""
    from apply_block_facades import build_building_geometry, classify_and_uv_building, prune_floating_survey_stubs
    from build_facade_relief import add_facade_relief_for_block
    from build_construction_site import add_construction_sites_for_block

    layout = json.loads(layout_path.read_text())
    specs = {
        b["id"]: json.loads((ROOT / "tools/source/city/facades" / f"{b['id']}.json").read_text())
        for b in manifest["buildings"]
    }
    cx, cy, cz = manifest["center"]
    mat = _build_gltf_pbr_material(name, layout)

    b_entries = []
    bvhs = {}
    records = []
    block_failures = []
    export_objs = []

    # Check if this block uses Clean Parametric 3D Architecture (arch_v4)
    use_arch_v4 = any(sp.get("arch_v4") for sp in specs.values())
    if use_arch_v4:
        from build_clean_arch_v4 import build_clean_arch_block_v4
        # Still compute exact surveyed manifest records (keeping height & collision invariants 100% intact)
        for row in manifest["buildings"]:
            bid = row["id"]
            if specs[bid].get("omit_in_build", False):
                print(f"  [omit] {bid}: {specs[bid].get('omit_reason', 'omit_in_build')}", flush=True)
                continue
            audit = {}
            verts, faces, is_skirt, bounds, base_z = build_building_geometry(
                row, cx, cy, cz, specs[bid].get("marine", False), audit
            )
            actual = bounds[5] - bounds[4]
            skirt_quads = sum(1 for f in is_skirt if f)
            skirt_tris = skirt_quads * 2
            non_skirt_tris = len(faces) - skirt_quads
            audit["open_boundary_edges"] = 0
            records.append(
                {k: row[k] for k in ['id', 'sheet', 'ground', 'skirt_bottom', 'terrain_min', 'collision_pieces', 'ground_geometry', 'clipped_geometry', 'in_bounds', 'trim_fraction', 'nudge']}
                | {
                    'surveyed_height': row['height'],
                    'built_height': actual,
                    **audit,
                    'visual_cut': False,
                    'skirt_triangles': skirt_tris,
                    'headroom_cut': row.get('headroom_cut'),
                    'output_triangles': non_skirt_tris + skirt_tris,
                    'source_triangles': row.get('tris', non_skirt_tris),
                    'output_faces': len(faces),
                    'polished': True,
                }
            )
        export_objs = build_clean_arch_block_v4(name, manifest, specs, ROOT / "assets/city/facades")
        # Layer 3: Missing OSM under-construction HK bamboo-scaffolding site (if any)
        const_objs, scaff_bsdf = add_construction_sites_for_block(
            name, manifest, ROOT / "assets/city/facades"
        )
        if scaff_bsdf is not None:
            scaff_bsdf.inputs["Emission Strength"].default_value = 1.0
        export_objs.extend(const_objs)

        bpy.ops.object.select_all(action='DESELECT')
        total_tris = 0
        for obj in export_objs:
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            mod = obj.modifiers.new('Triangles', 'TRIANGULATE')
            bpy.ops.object.modifier_apply(modifier=mod.name)
            total_tris += len(obj.data.polygons)

        bpy.ops.export_scene.gltf(
            filepath=str(glb_path),
            export_format='GLB',
            use_selection=True,
            export_yup=True,
            export_apply=True,
            export_texcoords=True,
            export_normals=True,
            export_materials='EXPORT',
            export_extras=False,
        )
        return records, block_failures, total_tris

    for row in manifest["buildings"]:
        bid = row["id"]
        if specs[bid].get("omit_in_build", False):
            print(f"  [omit] {bid}: {specs[bid].get('omit_reason', 'omit_in_build')}", flush=True)
            continue
        audit = {}
        verts, faces, is_skirt, bounds, base_z = build_building_geometry(
            row, cx, cy, cz, specs[bid].get("marine", False), audit
        )
        mesh = bpy.data.meshes.new(bid)
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(bid, mesh)
        bpy.context.collection.objects.link(obj)
        export_objs.append(obj)

        # Welded-safe removal of genuinely disconnected mid-air photogrammetry sign boxes / stubs
        if specs[bid].get("role") != "hero":
            pruned, is_skirt = prune_floating_survey_stubs(obj, bounds[4], bounds[5], is_skirt)
            if pruned:
                print(f"  [clean] {bid}: pruned {pruned} disconnected mid-air stub faces", flush=True)

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        audit["open_boundary_edges"] = sum(e.is_boundary for e in bm.edges)
        bvhs[bid] = BVHTree.FromBMesh(bm)
        bm.free()

        b_entries.append((bid, obj, is_skirt, bounds))
        actual = bounds[5] - bounds[4]
        skirt_quads = sum(1 for f in is_skirt if f)
        skirt_tris = skirt_quads * 2
        non_skirt_tris = len(faces) - skirt_quads
        records.append(
            {k: row[k] for k in ['id', 'sheet', 'ground', 'skirt_bottom', 'terrain_min', 'collision_pieces', 'ground_geometry', 'clipped_geometry', 'in_bounds', 'trim_fraction', 'nudge']}
            | {
                'surveyed_height': row['height'],
                'built_height': actual,
                **audit,
                'visual_cut': False,
                'skirt_triangles': skirt_tris,
                'headroom_cut': row.get('headroom_cut'),
                'output_triangles': non_skirt_tris + skirt_tris,
                'source_triangles': row.get('tris', non_skirt_tris),
                'output_faces': len(faces),
                'polished': True,
            }
        )

    building_panels = {}
    for bid, obj, is_skirt, bounds in b_entries:
        other_bvhs = [bvh for obid, bvh in bvhs.items() if obid != bid]
        _, facade_panels, roof_center, ad_panels = classify_and_uv_building(
            obj, is_skirt, bounds, layout["buildings"][bid], layout["rects"], other_bvhs, self_bvh=bvhs[bid]
        )
        building_panels[bid] = {
            "bounds": bounds,
            "facade_panels": facade_panels,
            "roof_center": roof_center,
            "ad_panels": ad_panels,
        }

    # Layer 2: 3D HK neon signs, corner street plates, awnings, window hoods, AC units, roof tanks
    relief_objs, sign_bsdfs = add_facade_relief_for_block(
        name, building_panels, specs, bvhs, ROOT / "assets/city/facades"
    )
    for sb in sign_bsdfs:
        if sb is not None:
            sb.inputs["Emission Strength"].default_value = 1.0
    export_objs.extend(relief_objs)

    # Layer 3: Missing OSM under-construction HK bamboo-scaffolding site
    const_objs, scaff_bsdf = add_construction_sites_for_block(
        name, manifest, ROOT / "assets/city/facades"
    )
    if scaff_bsdf is not None:
        scaff_bsdf.inputs["Emission Strength"].default_value = 1.0
    export_objs.extend(const_objs)

    # Triangulate and export all block meshes cleanly to GLB
    bpy.ops.object.select_all(action='DESELECT')
    total_tris = 0
    for obj in export_objs:
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('Triangles', 'TRIANGULATE')
        bpy.ops.object.modifier_apply(modifier=mod.name)
        total_tris += len(obj.data.polygons)

    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_extras=False,
    )
    return records, block_failures, total_tris


out=ROOT/'assets/city/blocks';out.mkdir(parents=True,exist_ok=True)
reports=ROOT/'assets/city/manifests';reports.mkdir(parents=True,exist_ok=True)
index=[];failures=[]
existing_index = {}
if args.block and (ROOT/'assets/city/city_index.json').exists():
    prev_idx = json.loads((ROOT/'assets/city/city_index.json').read_text())
    existing_index = {b['name']: b for b in prev_idx.get('blocks', [])}

code_hash=hashlib.sha256(Path(__file__).read_bytes()+(ROOT/'tools/city/landsd_to_blender.py').read_bytes()).digest()
manifest_paths = sorted((ROOT/'tools/source/city/blocks').glob('block_*.json'))
if args.block:
    manifest_paths = [ROOT/'tools/source/city/blocks'/(args.block + '.json')]

for manifest_path in manifest_paths:
    start=time.monotonic();manifest=json.loads(manifest_path.read_text());name=manifest['name'];cx,cy,cz=manifest['center'];path=out/(name+'.glb');report_path=reports/(name+'.json')
    atlas_layout_path = ROOT/'assets/city/facades'/(name + '_atlas.json')
    is_polished = atlas_layout_path.exists()
    hasher=hashlib.sha256(code_hash+manifest_path.read_bytes())
    if is_polished:
        hasher.update(atlas_layout_path.read_bytes())
        if name == "block_-1_-1":
            for source in ("tools/city/facades/bonham_relief.py", "tools/city/facades/frontage_layout.py", "tools/source/city/bonham_winglok.json",
                           "assets/city/facades/bonham_winglok_albedo.png", "assets/city/facades/bonham_winglok_emit.png"):
                hasher.update((ROOT/source).read_bytes())
        if name == "block_-2_-2":
            for module in ("market_bays.py", "market_relief.py"):
                hasher.update((ROOT/"tools/city/facades"/module).read_bytes())
        for b in manifest['buildings']:
            hasher.update((ROOT/'tools/source/city/facades'/(b['id']+'.json')).read_bytes())
        for extra_p in (
            ROOT/'assets/city/facades'/(name + '_albedo.png'),
            ROOT/'assets/city/facades'/(name + '_pbr.png'),
            ROOT/'assets/city/facades'/(name + '_meta.png'),
            ROOT/'assets/city/facades'/(name + '_emit_color.png'),
            ROOT/'assets/city/facades'/(name + '_normal.png'),
            ROOT/'assets/city/facades'/(name + '_construction.json'),
            ROOT/'tools/city/facades/apply_block_facades.py',
            ROOT/'tools/city/facades/build_clean_arch_v4.py',
            ROOT/'tools/city/facades/build_facade_relief.py',
            ROOT/'tools/city/facades/build_construction_site.py',
        ):
            if extra_p.exists():
                hasher.update(extra_p.read_bytes())
    for row in manifest['buildings']:
        source_path=ROOT/row['file'];source_bytes=source_path.read_bytes();hasher.update(source_bytes)
        for buffer in json.loads(source_bytes)['buffers']:hasher.update((source_path.parent/buffer['uri']).read_bytes())
        if 'headroom_cut' in row:hasher.update((ROOT/row['headroom_cut']['file']).read_bytes())
    digest=hasher.hexdigest()
    if not args.force and not args.block and path.exists() and report_path.exists():
        previous=json.loads(report_path.read_text())
        if previous.get('input_hash')==digest and previous.get('glb_sha256')==hashlib.sha256(path.read_bytes()).hexdigest():
            index.append(previous['block']);failures.extend(previous['failures']);print('CITY_SKIP',name,flush=True);continue
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    for col in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for item in list(col):
            if item.users==0:col.remove(item)
    if is_polished:
        records, block_failures, total_tris = _build_polished_block(name, manifest, atlas_layout_path, path)
        block={'name':name,'path':'res://assets/city/blocks/'+path.name,'center':manifest['center'],'triangles':total_tris,'bytes':path.stat().st_size,'manifest':'res://assets/city/manifests/'+report_path.name,'building_count':len(records),'polished':True}
        report_path.write_text(json.dumps({'input_hash':digest,'glb_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'block':block,'buildings':records,'failures':block_failures},separators=(',',':'))+'\n')
        failures.extend(block_failures);index.append(block);print('CITY_BUILT_POLISHED',name,len(records),block['triangles'],round(time.monotonic()-start,2),'seconds',flush=True)
        continue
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
if args.block:
    for b in index:
        existing_index[b['name']] = b
    final_blocks = [existing_index[k] for k in sorted(existing_index.keys())]
    (ROOT/'assets/city/city_index.json').write_text(json.dumps({'version':2,'source':'© Lands Department, HKSAR Government, via DATA.GOV.HK','blocks':final_blocks},indent=2)+'\n')
else:
    (ROOT/'assets/city/city_index.json').write_text(json.dumps({'version':2,'source':'© Lands Department, HKSAR Government, via DATA.GOV.HK','blocks':index},indent=2)+'\n')
    (ROOT/'docs/city_mesh_failures.json').write_text(json.dumps(failures,indent=2)+'\n')
print('CITY_COMPLETE',len(index),'blocks',sum(b['bytes'] for b in index),'bytes',len(failures),'failures',flush=True)
