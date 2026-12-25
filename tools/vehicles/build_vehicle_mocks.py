"""Build and render 18 original, trademark-safe Hong Kong & World 3D vehicle mocks in Blender 5.2 LTS.

6 categories x 3 significantly different silhouettes = 18 purchasable vehicles:
  - Category 1 (Minibus):     m1 (HK Classic), m2 (HK Low-Floor EV), m3 (World Samba Surf)
  - Category 2 (MeowBus):     k1 (HK Red Pulse), k2 (HK 1980s Hot Dog), k3 (World London Half-Cab)
  - Category 3 (BoroughBus):  b1 (HK Harbour Ribbon), b2 (HK 10.4m Single-Decker), b3 (Neo-Tokyo Cyber-Liner)
  - Category 4 (Taxi):        t1 (HK Classic Sedan), t2 (HK Hybrid MPV), t3 (World NYC Checker Tailfin)
  - Category 5 (Sightseeing): o1 (HK Half-Open), o2 (HK Full Open-Top), o3 (HKxSF Pagoda Lantern Trolley)
  - Category 6 (School Bus):  s1 (HK Yellow+Purple Nanny Van), s2 (HK High-Deck Coach), s3 (World US Long-Nose)

Run:
  /home/antigravity/.local/bin/blender --background --python tools/vehicles/build_vehicle_mocks.py

Optional environment overrides:
  VEHICLE_ONLY=m2,m3         Build & render only selected variant IDs (skips lineup/blend/stats save)
  SKIP_MOCK_RENDERS=1        Build GLBs, WebGL pack, lineups, blend, stats.json without re-rendering individual views
  RENDER_SAMPLES=12          Override EEVEE TAA sample count (default 12)
  RENDER_RES=960x600         Override WxH render resolution (default 960x600)
  SKIP_NIGHT=1               Skip night pass during quick geometry checks
"""
import base64
import json
import math
import os
import struct
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

THIS_DIR = str(Path(__file__).resolve().parent)
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

from geom import (
    MODELS,
    NIGHT_EMISSIVES,
    OUT,
    RENDERS,
    build_scale_person,
    hex_u8,
    reset_materials,
    shared_mats,
)
from builders_minibus_taxi import build_minibus, build_taxi
from builders_deckers import build_boroughbus, build_meowbus
from builders_sightseeing_school import build_schoolbus, build_sightseeing


# ---------------------------------------------------------------------------
# Studio Stage, Lighting & Generous Camera Rig
# ---------------------------------------------------------------------------
def setup_studio(scene, night=False):
    res_env = os.environ.get("RENDER_RES", "960x600")
    rx, ry = (int(v) for v in res_env.lower().split("x"))
    samples = int(os.environ.get("RENDER_SAMPLES", "12"))
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.resolution_percentage = 100
    scene.eevee.taa_render_samples = samples
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.22 if not night else 0.15

    for o in list(bpy.data.objects):
        if o.name.startswith("Studio_"):
            bpy.data.objects.remove(o, do_unlink=True)

    world = bpy.data.worlds.get("StudioWorld") or bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if night:
        bg.inputs["Color"].default_value = (0.022, 0.032, 0.058, 1.0)
        bg.inputs["Strength"].default_value = 0.65
    else:
        bg.inputs["Color"].default_value = (0.17, 0.20, 0.25, 1.0)
        bg.inputs["Strength"].default_value = 1.0

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=100.0)
    me = bpy.data.meshes.new("Studio_Floor")
    bm.to_mesh(me)
    bm.free()
    floor = bpy.data.objects.new("Studio_Floor", me)
    scene.collection.objects.link(floor)
    fm = bpy.data.materials.new("Studio_FloorMat")
    fm.use_nodes = True
    bs = fm.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.03, 0.036, 0.048, 1.0) if night else (0.15, 0.16, 0.18, 1.0)
    bs.inputs["Roughness"].default_value = 0.32 if night else 0.66
    floor.data.materials.append(fm)

    def add_light(name, ltype, loc, rot_deg, energy, color, size=4.0):
        ld = bpy.data.lights.new(name, type=ltype)
        ld.energy = energy
        ld.color = color
        if ltype == "AREA":
            ld.size = size
        elif ltype == "SUN":
            ld.angle = math.radians(2.5)
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    if not night:
        add_light("Studio_SunKey", "SUN", (0, 0, 14), (46, 10, -28), 3.8, (1.0, 0.96, 0.90))
        add_light("Studio_Fill", "AREA", (14, 12, 8), (58, 0, 130), 750, (0.78, 0.89, 1.0), size=10.0)
        add_light("Studio_FrontFill", "AREA", (-8, 14, 5), (68, 0, -145), 340, (1.0, 0.97, 0.92), size=7.0)
        add_light("Studio_Rim", "AREA", (-10, -12, 7), (62, 0, -40), 520, (1.0, 0.93, 0.84), size=8.0)
    else:
        add_light("Studio_NightOverhead", "AREA", (-4, 5, 10), (24, 0, -24), 290, (1.0, 0.82, 0.56), size=7.0)
        add_light("Studio_NeonCyan", "AREA", (12, 9, 4.5), (72, 0, 125), 340, (0.30, 0.82, 1.0), size=6.0)
        add_light("Studio_NeonCoral", "AREA", (-11, -8, 4.0), (74, 0, -52), 300, (1.0, 0.36, 0.42), size=6.0)

    for mat, day_e, night_e, ec in NIGHT_EMISSIVES:
        bs = mat.node_tree.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Emission Strength"].default_value = night_e if night else day_e
            if ec is not None:
                bs.inputs["Emission Color"].default_value = ec


def point_camera(cam, eye, target, lens=42.0, ortho_scale=None):
    cam.location = Vector(eye)
    direction = Vector(target) - Vector(eye)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    if ortho_scale is not None:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho_scale
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens


def render_object_views(scene, cam, obj, prefix, L, W, H, night_pass=True):
    """Generously framed Front-Left (Nearside) 3/4, Rear-Right (Offside) 3/4, and Night 3/4."""
    obj.hide_render = False
    obj.hide_viewport = False
    rad = math.sqrt((L * 0.5) ** 2 + (W * 0.5) ** 2 + (H * 0.5) ** 2)
    dist = rad * 2.88
    target = (0.0, 0.0, H * 0.45)

    night_only = os.environ.get("NIGHT_ONLY", "0") == "1"
    az_f = math.radians(38.0)
    el = math.radians(15.5)
    eye_front = (-dist * math.sin(az_f) * math.cos(el), dist * math.cos(az_f) * math.cos(el), target[2] + dist * math.sin(el))

    if not night_only:
        setup_studio(scene, night=False)
        point_camera(cam, eye_front, target, lens=44.0)
        scene.render.filepath = str(RENDERS / f"{prefix}_front.png")
        bpy.ops.render.render(write_still=True)

        az_r = math.radians(38.0)
        eye_rear = (dist * math.sin(az_r) * math.cos(el), -dist * math.cos(az_r) * math.cos(el), target[2] + dist * math.sin(el))
        point_camera(cam, eye_rear, target, lens=44.0)
        scene.render.filepath = str(RENDERS / f"{prefix}_rear.png")
        bpy.ops.render.render(write_still=True)

    if night_pass and (night_only or os.environ.get("SKIP_NIGHT", "0") != "1"):
        setup_studio(scene, night=True)
        point_camera(cam, eye_front, target, lens=44.0)
        scene.render.filepath = str(RENDERS / f"{prefix}_night.png")
        bpy.ops.render.render(write_still=True)

    obj.hide_render = True
    obj.hide_viewport = True


# ---------------------------------------------------------------------------
# Interactive WebGL 2 Vertex-Coloured Mesh Packer
# ---------------------------------------------------------------------------
def pack_for_webgl(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(deps)
    me = eval_obj.to_mesh()
    me.calc_loop_triangles()

    slot_cols = []
    slot_skip = []
    for m in me.materials:
        skip = bool(m and m.get("web_skip", 0))
        slot_skip.append(skip)
        if m and "web_hex" in m:
            r, g, b = hex_u8(m["web_hex"])
            em = int(m.get("web_emit", 0))
            slot_cols.append((r, g, b, 255 if em else 0))
        elif m and m.use_nodes:
            bs = m.node_tree.nodes.get("Principled BSDF")
            c = bs.inputs["Base Color"].default_value if bs else (0.7, 0.7, 0.7, 1.0)
            slot_cols.append((int(min(1, c[0] ** (1 / 2.2)) * 255), int(min(1, c[1] ** (1 / 2.2)) * 255), int(min(1, c[2] ** (1 / 2.2)) * 255), 0))
        else:
            slot_cols.append((190, 190, 190, 0))

    SCALE = 2048.0
    vmap = {}
    verts_out = bytearray()
    idx_out = bytearray()
    tri_count = 0

    for lt in me.loop_triangles:
        if lt.material_index < len(slot_skip) and slot_skip[lt.material_index]:
            continue
        col = slot_cols[lt.material_index] if lt.material_index < len(slot_cols) else (180, 180, 180, 0)
        fn = lt.normal
        nx = max(-127, min(127, int(round(fn.x * 127))))
        ny = max(-127, min(127, int(round(fn.z * 127))))
        nz = max(-127, min(127, int(round(fn.y * 127))))
        t_idx = []
        for vi in (lt.vertices[0], lt.vertices[2], lt.vertices[1]):
            co = me.vertices[vi].co
            px = max(-32767, min(32767, int(round(co.x * SCALE))))
            py = max(-32767, min(32767, int(round(co.z * SCALE))))
            pz = max(-32767, min(32767, int(round(co.y * SCALE))))
            key = (px, py, pz, nx, ny, nz, col[0], col[1], col[2], col[3])
            idx = vmap.get(key)
            if idx is None:
                idx = len(vmap)
                vmap[key] = idx
                verts_out += struct.pack("<hhhbbbbBBBB", px, py, pz, nx, ny, nz, 0, col[0], col[1], col[2], col[3])
            t_idx.append(idx)
        idx_out += struct.pack("<III", *t_idx)
        tri_count += 1

    eval_obj.to_mesh_clear()
    return {
        "v": base64.b64encode(bytes(verts_out)).decode("ascii"),
        "i": base64.b64encode(bytes(idx_out)).decode("ascii"),
        "n": len(vmap),
        "t": tri_count,
    }


def measure_obj(obj):
    me = obj.data
    me.calc_loop_triangles()
    bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    sz = mx - mn
    return {
        "tris": len(me.loop_triangles),
        "length_m": round(sz.y, 2),
        "width_m": round(sz.x, 2),
        "height_m": round(sz.z, 2),
        "z_min": round(mn.z, 3),
    }


# ---------------------------------------------------------------------------
# Main Pipeline (18 vehicles = 6 categories x 3 significantly different designs)
# ---------------------------------------------------------------------------
def main():
    only_env = os.environ.get("VEHICLE_ONLY", "").strip()
    only_set = {x.strip().lower() for x in only_env.split(",") if x.strip()} if only_env else None
    skip_mock_renders = os.environ.get("SKIP_MOCK_RENDERS", "0") == "1"

    all_stats = {}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    reset_materials()
    scene = bpy.context.scene
    mats = shared_mats()

    cd = bpy.data.cameras.new("StudioCam")
    cam = bpy.data.objects.new("StudioCam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam

    specs_order = [
        ("m1", build_minibus), ("m2", build_minibus), ("m3", build_minibus),
        ("k1", build_meowbus), ("k2", build_meowbus), ("k3", build_meowbus),
        ("b1", build_boroughbus), ("b2", build_boroughbus), ("b3", build_boroughbus),
        ("t1", build_taxi), ("t2", build_taxi), ("t3", build_taxi),
        ("o1", build_sightseeing), ("o2", build_sightseeing), ("o3", build_sightseeing),
        ("s1", build_schoolbus), ("s2", build_schoolbus), ("s3", build_schoolbus),
    ]
    if only_set:
        specs_order = [(vid, fn) for vid, fn in specs_order if vid in only_set]

    built = {}
    webgl_data = {}

    for vid, fn in specs_order:
        col = bpy.data.collections.new(f"Mock_{vid.upper()}")
        scene.collection.children.link(col)
        obj, (L, W, H) = fn(col, vid, mats)
        obj.hide_render = True
        obj.hide_viewport = True
        built[vid] = (obj, L, W, H)
        all_stats[vid] = measure_obj(obj)
        print(f"Built {vid}: {all_stats[vid]}", flush=True)

    for vid, (obj, L, W, H) in built.items():
        if not skip_mock_renders:
            render_object_views(scene, cam, obj, vid, L, W, H, night_pass=True)

        if only_set and os.environ.get("NIGHT_ONLY", "0") == "1":
            continue

        obj.hide_viewport = False
        obj.hide_render = False
        webgl_data[vid] = pack_for_webgl(obj)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(
            filepath=str(MODELS / f"{vid}.glb"),
            export_format="GLB",
            use_selection=True,
            export_apply=True,
        )
        obj.hide_viewport = True
        obj.hide_render = True
        print(f"Processed {vid}", flush=True)

    if only_set:
        print("BATCH DONE!", sorted(built.keys()), flush=True)
        return

    # 1. FLEET SCALE LINEUP (Wide 3/4 showcasing all 6 categories + 1.68m passenger!)
    lineup_col = bpy.data.collections.new("Fleet_Lineup")
    scene.collection.children.link(lineup_col)
    person = build_scale_person(lineup_col)

    lineup_items = [
        (person, -12.2, 4.2),
        (built["t1"][0], -9.8, 3.0),
        (built["s1"][0], -6.9, 2.4),
        (built["m1"][0], -3.6, 1.4),
        (built["b2"][0], 0.2, -0.4),
        (built["s2"][0], 3.9, -1.0),
        (built["o1"][0], 7.6, -1.6),
        (built["k1"][0], 11.4, -2.0),
    ]
    for obj, x, y in lineup_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)

    setup_studio(scene, night=False)
    scene.render.resolution_x = 1680
    scene.render.resolution_y = 680
    point_camera(cam, (-15.5, 34.0, 6.8), (-0.2, -0.4, 1.9), lens=35.0)
    scene.render.filepath = str(RENDERS / "fleet_lineup.png")
    bpy.ops.render.render(write_still=True)

    for obj, _, _ in lineup_items:
        obj.hide_viewport = True
        obj.hide_render = True

    # 2. TRUE ORTHOGRAPHIC SIDE ELEVATION across 6 categories + 1.68m passenger
    side_items = [
        (person, 0.0, 29.0),
        (built["t1"][0], 0.0, 24.5),
        (built["s1"][0], 0.0, 17.6),
        (built["m1"][0], 0.0, 9.5),
        (built["s3"][0], 0.0, -1.0),
        (built["o1"][0], 0.0, -14.2),
        (built["k1"][0], 0.0, -28.0),
    ]
    for obj, x, y in side_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)
    scene.render.resolution_x = 1800
    scene.render.resolution_y = 400
    point_camera(cam, (-34.0, -2.2, 2.3), (0.0, -2.2, 2.3), ortho_scale=70.0)
    scene.render.filepath = str(RENDERS / "fleet_side.png")
    bpy.ops.render.render(write_still=True)

    # 3. 6x3 gallery arrangement inside vehicle_mocks.blend
    person.location = (-8.5, 36.0, 0.0)
    grid_rows = [
        ["m1", "m2", "m3"],
        ["k1", "k2", "k3"],
        ["b1", "b2", "b3"],
        ["t1", "t2", "t3"],
        ["o1", "o2", "o3"],
        ["s1", "s2", "s3"],
    ]
    for ri, row in enumerate(grid_rows):
        for ci, vid in enumerate(row):
            obj = built[vid][0]
            obj.hide_viewport = False
            obj.hide_render = False
            obj.location = ((ci - 1) * 5.2, (2.5 - ri) * 15.0, 0.0)

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "vehicle_mocks.blend"))
    (OUT / "stats.json").write_text(json.dumps(all_stats, indent=2))
    (OUT / "meshes_webgl.json").write_text(json.dumps(webgl_data))
    print("ALL DONE!", OUT, flush=True)


if __name__ == "__main__":
    main()
