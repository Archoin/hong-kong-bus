"""Blender review assembly of Central and Sheung Wan, east X / north Y / up Z.

First run Godot with --headless --script tools/city/export_review_surfaces.gd.
Nothing in this scene is re-exported to the game. Edit facade JSON and rebuild
individual blocks to keep the survey manifests and collision audits in sync.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
market = '--western-market' in sys.argv
OUT = ROOT / ('captures/western_market' if market else 'captures/pv_island')
OUT.mkdir(exist_ok=True, parents=True)
surfaces = ROOT / 'captures/street_build/surfaces'
if not (surfaces / 'Surface_475659.bin').is_file():
    raise FileNotFoundError('Run export_review_surfaces.gd before building the review')
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.world = bpy.data.worlds.new('Harbour light')
scene.world.use_nodes = True
bs = scene.world.node_tree.nodes.get('Background')
bs.inputs['Color'].default_value = (.62, .79, 1, 1)
bs.inputs['Strength'].default_value = .52


def collection(name, parent=scene.collection):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


def move(obj, target):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target.objects.link(obj)


def material(name, rgb, rough=.72):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.)
    m.roughness = rough
    m.use_nodes = True
    shader = m.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*rgb, 1.)
    shader.inputs['Roughness'].default_value = rough
    return m


def imported(path, target, xyz):
    existing = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path),import_pack_images=True)
    objects = set(bpy.data.objects) - existing
    if not objects:
        raise RuntimeError(f'No geometry for {path}')
    for obj in objects:
        move(obj, target)
        if obj.parent is None:
            obj.location += Vector(xyz)
    # Godot scales the glTF emission down during daylight. Match that
    # treatment in the review, retaining the emissive textures for editing.
    for obj in objects:
        if obj.type != 'MESH':
            continue
        for m in obj.data.materials:
            if m and m.node_tree:
                shader = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if shader:
                    shader.inputs['Emission Strength'].default_value = .05
    return objects


hero = collection('01  |  Facades and relief')
street = collection('02  |  Transit and road markings')
surface = collection('03  |  Godot surfaces')
context = collection('04  |  Survey context (clay)')
lighting = collection('05  |  Lookouts and sun')
clay = material('Survey context',(.30,.34,.37))
# Use the existing Godot centres. Do not offset the streets, which are in world space.
index = json.loads((ROOT/'assets/city/city_index.json').read_text())
review_blocks = []
for block in index['blocks']:
    x,h,z = block['center']
    if not (-350 <= x <= 1250 and -450 <= z <= 850):
        continue
    if market and not (-350 <= x <= 150 and -350 <= z <= 150):
        continue
    polished = block.get('polished',False)
    target = collection(block['name'],hero) if polished else context
    objects = imported(ROOT/block['path'].removeprefix('res://'),target,(x,-z,h))
    for obj in objects:
        obj['city_block'] = block['name']
        if not polished and obj.type == 'MESH':
            obj.data.materials.clear()
            obj.data.materials.append(clay)
    review_blocks.append(block)

for obj in imported(ROOT/'assets/city/roads/roam_streets.glb',street,(0,0,0)):
    if obj.type == 'MESH':
        x0,y0,_ = obj.location
        if market and not (-500 < x0 < 250 and -320 < y0 < 490):
            bpy.data.objects.remove(obj,do_unlink=True)
        elif not (-560 < x0 < 1500 and -1100 < y0 < 660):
            bpy.data.objects.remove(obj,do_unlink=True)

# Keep the road mesh at its exact exported grade. Godot faces wind clockwise.
# Weld shared points while processing each surface in bounded batches.
palette = {'terrain':(.24,.29,.24),'475659':(.068,.078,.088),'4d6260':(.07,.08,.095),
           'd5b261':(.92,.56,.045),'d8b768':(.92,.62,.12),'dbd5b8':(.87,.86,.75),
           'bdb7a5':(.36,.33,.30),'b4ab95':(.42,.38,.35)}
for path in sorted(surfaces.glob('Surface_*.bin')):
    if not path.stat().st_size:
        continue
    data = np.memmap(path,mode='r',dtype='<f4').reshape(-1,3,3)
    key = path.stem.split('_')[1]
    m = material(path.stem,palette.get(key,(.39,.40,.38)))
    for start in range(0,len(data),250000):
        pts = data[start:start+250000]
        x,z = pts[:,0,0],pts[:,0,2]
        if market:
            pts = pts[(x>=-410)&(x<210)&(z>=-410)&(z<210)]
        else:
            pts = pts[(x>=-420)&(x<1320)&(z>=-480)&(z<920)]
        if not len(pts):
            continue
        verts = np.ascontiguousarray(pts[:,::-1,[0,2,1]].reshape(-1,3))
        verts[:,1] *= -1
        packed = verts.view('V12').ravel()
        distinct,faces = np.unique(packed,return_inverse=True)
        mesh = bpy.data.meshes.new(path.stem)
        mesh.vertices.add(len(distinct))
        mesh.vertices.foreach_set('co',distinct.view('<f4'))
        mesh.loops.add(len(faces))
        mesh.loops.foreach_set('vertex_index',faces.astype(np.int32))
        mesh.polygons.add(len(pts))
        mesh.polygons.foreach_set('loop_start',np.arange(0,len(faces),3,dtype=np.int32))
        mesh.update(calc_edges=True)
        mesh.materials.append(m)
        surface.objects.link(bpy.data.objects.new(path.stem,mesh))
    del data

bpy.ops.mesh.primitive_plane_add(size=1,location=(450,250,1.3))
water = bpy.context.object
water.name = 'Harbour  |  water datum'
water.dimensions = (1850,2400,0)
water.data.materials.append(material('Water',(.047,.16,.23),.22))
move(water,surface)
bpy.ops.object.light_add(type='SUN', location=(-150,250,450))
sun = bpy.context.object
sun.data.energy = 2.85
sun.data.angle = .055
sun.data.color = (1.,.88,.69)
sun.rotation_euler = Vector((.56,-.71,-1)).to_track_quat('-Z','Y').to_euler()
move(sun,lighting)


def lookout(name,at,focus,lens):
    data = bpy.data.cameras.new(name)
    data.clip_end = 8000
    data.lens = lens
    camera = bpy.data.objects.new(name,data)
    lighting.objects.link(camera)
    camera.location = at
    camera.rotation_euler = (Vector(focus)-camera.location).to_track_quat('-Z','Y').to_euler()
    return camera


if market:
    scene.camera = lookout('Market  |  Des Voeux Road',(-94,120,9),(-120,145,12),20)
    lookout('Market  |  Morrison Street',(-99,150,6),(-105,166,9),17)
    lookout('Market  |  Tram turn',(-86,111,64),(-116,150,5),29)
    sun.rotation_euler = Vector((-.31,.32,-1)).to_track_quat('-Z','Y').to_euler()
else:
    scene.camera = lookout('Central  |  harbour', (120,795,236),(710,-117,132),32)
    lookout('Sheung Wan  |  Des Voeux',(-130,169,119),(-74,110,27),34)
    lookout('Central  |  concourse',(405,78,67),(608,232,6),45)
    lookout('Central  |  steel frame',(803,-844,172),(1036,-726,188),14)
    lookout('Central  |  portholes',(700,-357,92),(788,-308,115),26)
bpy.ops.object.select_all(action='DESELECT')
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active
            view.clip_start = .15
            view.clip_end = 10000
            view.shading.color_type = 'MATERIAL'
            view.overlay.show_overlays = False
            view.region_3d.view_distance = 58 if market else 680
            view.region_3d.view_location = (-118,168,11) if market else (580,-100,70)
            view.region_3d.view_perspective = 'CAMERA'
scene['credits'] = 'Lands Department, HKSAR Government via DATA.GOV.HK / OpenStreetMap contributors / Transport Department'
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('Western_Market.blend' if market else 'Central_Sheung_Wan.blend')),compress=True)
print('REVIEW_READY',len(review_blocks),'blocks',sum(b['building_count'] for b in review_blocks),'buildings')
