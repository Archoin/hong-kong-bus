"""Back-face audit: how much of a view shows faces from behind (inside-out or open surfaces)?

Seed tool from the 2026-11-19 review; extend or replace it, but keep the metric and the cameras.
Run: Blender --background --python tools/city/backface_audit_blender.py -- raw|glb
  raw = the unmodified LandsD meshes placed like build_blocks.py does (no weld, no recalc, no cuts)
  glb = the exported blocks in assets/city/blocks
Writes captures/city_geometry/backface/<mode>_<camera>.png and docs/city_backface_<mode>.json.
Back-face pixels render red (emission) via Cycles' Backfacing input; share = red pixels / image pixels.
Review result (Hollywood aerial): raw 1.5 %, raw + weld + recalc 2.1 %, v2 blocks 20.9 %.
"""
import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/city'))
from landsd_to_blender import read_mesh

mode = sys.argv[-1]
assert mode in ('raw', 'glb')
# name: (eye, target) in GAME coordinates (x, height, z); radius of blocks loaded around the target
CAMERAS = {
    'aerial_bonham': ((-250, 140, -20), (-190, 40, -95)),
    'aerial_hollywood': ((-330, 120, 110), (-250, 30, 40)),
    'aerial_central': ((300, 160, 60), (220, 30, -20)),
}
RADIUS = 170
out_dir = ROOT / 'captures/city_geometry/backface'
out_dir.mkdir(parents=True, exist_ok=True)
blocks = json.loads((ROOT / 'assets/city/city_index.json').read_text())['blocks']
results = {}
for cam_name, (eye, tgt) in CAMERAS.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = bpy.data.materials.new('m'); mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    geo = nt.nodes.new('ShaderNodeNewGeometry'); mix = nt.nodes.new('ShaderNodeMixShader')
    em = nt.nodes.new('ShaderNodeEmission'); df = nt.nodes.new('ShaderNodeBsdfDiffuse'); o = nt.nodes.new('ShaderNodeOutputMaterial')
    em.inputs['Color'].default_value = (1, 0, 0, 1); em.inputs['Strength'].default_value = 3
    df.inputs['Color'].default_value = (.75, .75, .75, 1)
    nt.links.new(geo.outputs['Backfacing'], mix.inputs['Fac']); nt.links.new(df.outputs['BSDF'], mix.inputs[1])
    nt.links.new(em.outputs['Emission'], mix.inputs[2]); nt.links.new(mix.outputs['Shader'], o.inputs['Surface'])
    for b in blocks:
        cx, cy, cz = b['center']
        if math.hypot(cx - tgt[0], cz - tgt[2]) > RADIUS:
            continue
        if mode == 'glb':
            bpy.ops.import_scene.gltf(filepath=str(ROOT / 'assets/city/blocks' / (b['name'] + '.glb')))
            for ob in bpy.context.selected_objects:
                if ob.type == 'MESH':
                    ob.location = (cx, -cz, cy); ob.data.materials.clear(); ob.data.materials.append(mat)
        else:
            src = json.loads((ROOT / 'tools/source/city/blocks' / (b['name'] + '.json')).read_text())
            for row in src['buildings']:
                raw, ids = read_mesh(row); base = row['ground']; low = min(p[2] for p in raw)
                co = [(row['x'] + x * .8, -row['z'] + y * .8, base + z - low) for x, y, z in raw]
                me = bpy.data.meshes.new('s'); me.from_pydata(co, [], [ids[i:i + 3] for i in range(0, len(ids), 3)]); me.update()
                me.materials.append(mat); ob = bpy.data.objects.new('s', me); bpy.context.collection.objects.link(ob)
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 16; sc.cycles.device = 'CPU'
    sc.render.resolution_x = 1200; sc.render.resolution_y = 760
    w = bpy.data.worlds.new('w'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Color'].default_value = (.35, .4, .5, 1); sc.world = w
    sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 3; so = bpy.data.objects.new('s', sun); bpy.context.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), 0, math.radians(30))
    cam = bpy.data.cameras.new('c'); cam.sensor_fit = 'VERTICAL'; cam.angle_y = math.radians(68); cam.clip_end = 3000
    co = bpy.data.objects.new('c', cam); bpy.context.collection.objects.link(co); sc.camera = co
    e = Vector((eye[0], -eye[2], eye[1])); t = Vector((tgt[0], -tgt[2], tgt[1]))   # game (x,h,z) -> Blender (x,-z,h)
    co.location = e; co.rotation_euler = (t - e).to_track_quat('-Z', 'Y').to_euler()
    png = out_dir / f'{mode}_{cam_name}.png'
    sc.render.filepath = str(png); bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(png)); img.colorspace_settings.name = 'Non-Color'; px = np.array(img.pixels[:]).reshape(-1, 4)[:, :3] * 255
    red = (px[:, 0] - px[:, 1] > 45) & (px[:, 0] - px[:, 2] > 45)
    results[cam_name] = round(100 * float(red.mean()), 2)
    print('BACKFACE', mode, cam_name, results[cam_name], '%')
(ROOT / f'docs/city_backface_{mode}.json').write_text(json.dumps({'mode': mode, 'back_face_share_percent': results}, indent=2) + '\n')
