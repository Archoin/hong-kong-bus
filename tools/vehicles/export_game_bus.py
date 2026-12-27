"""Export the approved M1 minibus as the game's bus, with moving parts kept apart.

The review mock is one joined mesh. The game needs Body, Door (slides open),
Doorway (dark opening behind the door) and four wheels with their origin on the axle.

Run:
  python3 tools/vehicles/decals.py
  blender --background --python tools/vehicles/export_game_bus.py
"""
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geom import ROOT, VehicleBuilder, make_mat, reset_materials, shared_mats
from builders_minibus_taxi import build_minibus

OUTPUT = ROOT / "assets/models/minibus_m1.glb"
WHEEL_PARTS = ("Tire", "Rim", "Spoke", "Hub")
DOOR_PARTS = ("DoorPanel", "DoorEdge", "DoorSeam", "DoorGlassLeaf")


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    obj = bpy.context.active_object
    obj.name = obj.data.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def split_join(vb, name):
    groups = {}
    doorway = None
    for o in vb.objs:
        vb._ensure_uv(o.data)
        if o.name.startswith(WHEEL_PARTS):
            c = sum((o.matrix_world @ Vector(p) for p in o.bound_box), Vector()) / 8
            key = f"Wheel_{'F' if c.y > 0 else 'R'}{'L' if c.x < 0 else 'R'}"
        elif o.name.startswith(DOOR_PARTS):
            key = "Door"
            if o.name.startswith("DoorPanel"):
                doorway = o.copy()
                doorway.data = o.data.copy()
        else:
            key = "Body"
        groups.setdefault(key, []).append(o)

    # The panel stands 9 mm proud of the hull; the dark opening sits between the two.
    for v in doorway.data.vertices:
        v.co.x += 0.005
    vb.col.objects.link(doorway)
    doorway.data.materials.clear()
    doorway.data.materials.append(make_mat("M1_Doorway", "#173840", rough=0.8))
    groups["Doorway"] = [doorway]

    for key, objs in groups.items():
        obj = join(objs, key)
        if key.startswith("Wheel_"):
            # Origin on the axle, so the game can spin and steer it.
            tire = obj.bound_box
            centre = sum((Vector(p) for p in tire), Vector()) / 8
            bpy.context.scene.cursor.location = (centre.x, centre.y, centre.z)
            bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    return None


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    reset_materials()
    col = bpy.data.collections.new("GameBus")
    bpy.context.scene.collection.children.link(col)
    VehicleBuilder.join_all = split_join
    build_minibus(col, "m1", shared_mats())
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=str(OUTPUT), export_format="GLB",
                              use_selection=True, export_apply=True)
    print("GAME BUS:", sorted(o.name for o in col.objects), OUTPUT, flush=True)


main()
