"""Render 4-side orthographic reference elevations and street-level views of a block's
LandsD Individualised textured GLTF models in Blender.

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
    --python tools/city/facades/render_ref_sheets.py -- block_-1_-2
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.cameras, bpy.data.lights):
        for item in list(col):
            if item.users == 0:
                col.remove(item)


def configure_render(scene, width: int, height: int, samples: int = 16):
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples
    # Clean neutral view transform (AgX if present, else Standard)
    try:
        scene.view_settings.view_transform = "Standard"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0


def setup_flat_bright_world(scene, bg=(0.86, 0.90, 0.95, 1.0), strength=1.15):
    world = bpy.data.worlds.new("RefWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg_node = nt.nodes.get("Background")
    if bg_node:
        bg_node.inputs["Color"].default_value = bg
        bg_node.inputs["Strength"].default_value = strength


def normalize_ref_materials(objs):
    """LandsD textured GLTFs ship with metallicFactor=0.5 which darkens photo colors.
    Convert to clean diffuse + subtle sun response so real wall colors read accurately."""
    seen = set()
    for obj in objs:
        if obj.type != "MESH" or not obj.data:
            continue
        for mat in obj.data.materials:
            if not mat or mat.name in seen:
                continue
            seen.add(mat.name)
            mat.use_backface_culling = False
            if not mat.use_nodes:
                continue
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Metallic"].default_value = 0.0
                bsdf.inputs["Roughness"].default_value = 0.92
                if "Specular IOR Level" in bsdf.inputs:
                    bsdf.inputs["Specular IOR Level"].default_value = 0.15


def import_ref_gltf_centered(gltf_path: Path):
    """Import textured GLTF, reset HK80 root translation, and return mesh objects + bounds."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(gltf_path))
    imported = [o for o in bpy.data.objects if o not in before]
    # Remove HK80 world translation on root node(s) while preserving rotation (z-up)
    for obj in imported:
        if obj.parent is None:
            obj.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    meshes = [o for o in imported if o.type == "MESH"]
    normalize_ref_materials(meshes)

    # Compute world-space bounding box
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for obj in meshes:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            mins.x = min(mins.x, wc.x); mins.y = min(mins.y, wc.y); mins.z = min(mins.z, wc.z)
            maxs.x = max(maxs.x, wc.x); maxs.y = max(maxs.y, wc.y); maxs.z = max(maxs.z, wc.z)
    # Center XY and rest Z bottom on 0
    shift = Vector((-(mins.x + maxs.x) * 0.5, -(mins.y + maxs.y) * 0.5, -mins.z))
    for obj in imported:
        if obj.parent is None:
            obj.location += shift
    bpy.context.view_layer.update()
    size = maxs - mins
    return imported, meshes, size


def add_sun(name, energy, rot_deg, color=(1.0, 0.98, 0.95)):
    ldata = bpy.data.lights.new(name, type="SUN")
    ldata.energy = energy
    ldata.color = color
    lobj = bpy.data.objects.new(name, ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lobj


def aim_camera(cam_obj, pos, target):
    cam_obj.location = Vector(pos)
    direction = Vector(target) - Vector(pos)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_building_elevations(block_name: str, manifest: dict, refs: dict, out_dir: Path):
    raw_dir = out_dir / "raw_elev"
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta = {}

    for row in manifest["buildings"]:
        bid = row["id"]
        rel_gltf = refs.get(bid)
        if not rel_gltf:
            print(f"SKIP missing ref for {bid}", flush=True)
            continue
        gltf_path = ROOT / rel_gltf
        clear_scene()
        scene = bpy.context.scene
        configure_render(scene, 512, 640, samples=12)
        setup_flat_bright_world(scene, bg=(0.88, 0.91, 0.95, 1.0), strength=0.95)
        # Dual soft opposing suns so every side is evenly illuminated with subtle shading
        add_sun("SunA", 1.2, (55, 0, 35))
        add_sun("SunB", 0.7, (55, 0, 215), color=(0.94, 0.97, 1.0))

        imported, meshes, size = import_ref_gltf_centered(gltf_path)
        w, d, h = float(size.x), float(size.y), float(size.z)

        cam_data = bpy.data.cameras.new("OrthoCam")
        cam_data.type = "ORTHO"
        cam_data.clip_start = 0.5
        cam_data.clip_end = 1000.0
        cam_obj = bpy.data.objects.new("OrthoCam", cam_data)
        bpy.context.collection.objects.link(cam_obj)
        scene.camera = cam_obj

        # Aspect ratio is 512/640 = 0.8 (portrait). ortho_scale sets largest dimension (height here).
        aspect = 512.0 / 640.0
        # 4 cardinal directions: camera sits on that side looking inward at the facade
        # Blender axes: +X = East, +Y = North, +Z = Up
        views = [
            ("S", (0.0, -250.0, h * 0.5), w),  # Looking North at South-facing facade
            ("N", (0.0,  250.0, h * 0.5), w),  # Looking South at North-facing facade
            ("E", ( 250.0, 0.0, h * 0.5), d),  # Looking West at East-facing facade
            ("W", (-250.0, 0.0, h * 0.5), d),  # Looking East at West-facing facade
        ]
        view_meta = {}
        for tag, cpos, span_x in views:
            # Ensure both height and horizontal span fit with margin
            req_h = max(h * 1.14, (span_x * 1.18) / aspect, 10.0)
            cam_data.ortho_scale = req_h
            aim_camera(cam_obj, cpos, (0.0, 0.0, h * 0.5))
            out_png = raw_dir / f"{bid}_{tag}.png"
            scene.render.filepath = str(out_png)
            bpy.ops.render.render(write_still=True)
            view_meta[tag] = {
                "file": str(out_png.relative_to(ROOT)),
                "ortho_h_m": req_h,
                "z_center_m": h * 0.5,
                "span_x_m": span_x,
            }

        # Read surveyed m[13] from source GLTF0 for podium/tower elevation awareness
        g0 = json.loads((ROOT / row["file"]).read_text())
        m13 = float(g0["nodes"][0]["matrix"][13])
        meta[bid] = {
            "id": bid,
            "width_x": round(w, 2),
            "depth_y": round(d, 2),
            "height_z": round(h, 2),
            "manifest_ground": round(float(row["ground"]), 2),
            "landsd_m13": round(m13, 2),
            "tris": row["tris"],
            "views": view_meta,
        }
        print(f"ELEV_DONE {bid} ({w:.1f}x{d:.1f}x{h:.1f}m)", flush=True)

    (out_dir / "elev_meta.json").write_text(json.dumps(meta, indent=2) + "\n")


def render_block_street_views(block_name: str, manifest: dict, refs: dict, out_dir: Path):
    clear_scene()
    scene = bpy.context.scene
    configure_render(scene, 1280, 720, samples=24)
    setup_flat_bright_world(scene, bg=(0.68, 0.78, 0.90, 1.0), strength=0.75)
    # Afternoon Hong Kong sun (west-southwest, matching Godot 16:00-17:00)
    add_sun("SunMain", 3.0, (52, 0, -130), color=(1.0, 0.95, 0.88))
    add_sun("SunFill", 0.5, (60, 0, 50), color=(0.82, 0.90, 1.0))

    cx, cy, cz = manifest["center"]
    b_mins = Vector((1e9, 1e9, 1e9))
    b_maxs = Vector((-1e9, -1e9, -1e9))

    for row in manifest["buildings"]:
        bid = row["id"]
        rel_gltf = refs.get(bid)
        if not rel_gltf:
            continue
        gltf_path = ROOT / rel_gltf
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(gltf_path))
        imported = [o for o in bpy.data.objects if o not in before]

        # Read surveyed m[13] to keep podium-mounted towers at their true elevation!
        g0 = json.loads((ROOT / row["file"]).read_text())
        m13 = float(g0["nodes"][0]["matrix"][13])
        base_z = m13 if (m13 - float(row["ground"])) > 1.5 else float(row["ground"])
        low = float(g0["accessors"][0]["min"][2])

        # Exact block-local placement (same X/Y as build_blocks.py: x - cx, -z + cz)
        target_loc = Vector((float(row["x"]) - cx, -float(row["z"]) + cz, base_z - low - cy))
        for obj in imported:
            if obj.parent is None:
                obj.location = target_loc
        bpy.context.view_layer.update()
        meshes = [o for o in imported if o.type == "MESH"]
        normalize_ref_materials(meshes)
        for obj in meshes:
            for corner in obj.bound_box:
                wc = obj.matrix_world @ Vector(corner)
                b_mins.x = min(b_mins.x, wc.x); b_mins.y = min(b_mins.y, wc.y); b_mins.z = min(b_mins.z, wc.z)
                b_maxs.x = max(b_maxs.x, wc.x); b_maxs.y = max(b_maxs.y, wc.y); b_maxs.z = max(b_maxs.z, wc.z)

    # Clean street ground plane at z=0 (block center ground)
    bpy.ops.mesh.primitive_plane_add(size=500, location=((b_mins.x + b_maxs.x) * 0.5, (b_mins.y + b_maxs.y) * 0.5, -0.05))
    ground_obj = bpy.context.active_object
    gmat = bpy.data.materials.new("GroundPlane")
    gmat.use_nodes = True
    gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
    gbsdf.inputs["Base Color"].default_value = (0.16, 0.17, 0.18, 1.0)
    gbsdf.inputs["Roughness"].default_value = 0.92
    ground_obj.data.materials.append(gmat)

    mid_x = (b_mins.x + b_maxs.x) * 0.5
    mid_y = (b_mins.y + b_maxs.y) * 0.5
    span_x = b_maxs.x - b_mins.x
    span_y = b_maxs.y - b_mins.y
    span_z = b_maxs.z - b_mins.z

    # Street-level cameras around all 4 sides + 2 obliques (saved so preview matches 1:1!)
    cameras = {
        "south_street": {
            "pos": [mid_x - span_x * 0.15, b_mins.y - 34.0, 5.5],
            "target": [mid_x, mid_y, min(28.0, span_z * 0.32)],
            "lens": 26.0,
            "label": "South Street View (Des Voeux Rd Central)",
        },
        "north_street": {
            "pos": [mid_x + span_x * 0.1, b_maxs.y + 38.0, 5.5],
            "target": [mid_x, mid_y, min(28.0, span_z * 0.32)],
            "lens": 26.0,
            "label": "North Street View (Connaught Rd Central)",
        },
        "west_street": {
            "pos": [b_mins.x - 32.0, mid_y - span_y * 0.15, 5.5],
            "target": [mid_x, mid_y, min(26.0, span_z * 0.30)],
            "lens": 26.0,
            "label": "West Street View (Morrison St)",
        },
        "east_street": {
            "pos": [b_maxs.x + 32.0, mid_y + span_y * 0.1, 5.5],
            "target": [mid_x, mid_y, min(26.0, span_z * 0.30)],
            "lens": 26.0,
            "label": "East Street View (Cleverly St)",
        },
        "oblique_sw": {
            "pos": [b_mins.x - 68.0, b_mins.y - 68.0, 52.0],
            "target": [mid_x, mid_y, span_z * 0.35],
            "lens": 32.0,
            "label": "SW Oblique Overview",
        },
        "oblique_ne": {
            "pos": [b_maxs.x + 68.0, b_maxs.y + 68.0, 52.0],
            "target": [mid_x, mid_y, span_z * 0.35],
            "lens": 32.0,
            "label": "NE Oblique Overview",
        },
    }
    (out_dir / "cameras.json").write_text(json.dumps(cameras, indent=2) + "\n")

    cam_data = bpy.data.cameras.new("StreetCam")
    cam_data.clip_start = 0.2
    cam_data.clip_end = 2000.0
    cam_obj = bpy.data.objects.new("StreetCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    for cname, spec in cameras.items():
        cam_data.lens = spec["lens"]
        aim_camera(cam_obj, spec["pos"], spec["target"])
        out_png = out_dir / f"ref_view_{cname}.png"
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        print(f"REF_VIEW_DONE {cname}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    parser.add_argument("--views-only", action="store_true")
    args = parser.parse_args(argv)

    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text())
    refs = json.loads((ROOT / "tools/map_source/landsd/ref_textured/blocks" / f"{args.block}.json").read_text())["refs"]
    out_dir = ROOT / "captures/facade_review" / args.block
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.views_only:
        render_building_elevations(args.block, manifest, refs, out_dir)
    render_block_street_views(args.block, manifest, refs, out_dir)
    print("REF_SHEETS_COMPLETE", args.block, flush=True)


if __name__ == "__main__":
    main()
