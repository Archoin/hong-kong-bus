"""Build and render 12 original, trademark-safe Hong Kong 3D vehicle mocks in Blender 5.2 LTS.

Run:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python tools/vehicles/build_vehicle_mocks.py

Outputs under captures/vehicle_design/:
  - renders/current_*.png          As-Is renders of existing minibus.glb and traffic.glb
  - renders/<id>_front.png         Front-left (nearside) 3/4 Hero Day studio render
  - renders/<id>_rear.png          Rear-right (offside) 3/4 Day studio render
  - renders/<id>_night.png         Front-left 3/4 Hong Kong Night lighting pass
  - renders/fleet_lineup.png       Full fleet 3/4 scale lineup + existing minibus + 1.68m Ball-and-Cone person
  - renders/fleet_side.png         True orthographic side-elevation scale comparison
  - models/<id>.glb                Clean GLB export for every mock
  - vehicle_mocks.blend            Master Blender scene with all 12 mocks on neat collections
  - meshes_webgl.json              Packed vertex-coloured meshes for interactive WebGL 2 HTML turntable
  - stats.json                     Measured dimensions, triangle counts, wheelbases, and clearance notes
"""
import base64
import json
import math
import struct
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "captures/vehicle_design"
DECALS = OUT / "decals"
RENDERS = OUT / "renders"
MODELS = OUT / "models"
for d in (OUT, RENDERS, MODELS):
    d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Material & Color Helpers (Blender 5.2 PBR + AgX + Day/Night switching)
# ---------------------------------------------------------------------------
def srgb_to_lin(hexcol):
    h = hexcol.lstrip("#")
    vals = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    def c(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(vals[0]), c(vals[1]), c(vals[2]), 1.0)


def hex_u8(hexcol):
    h = hexcol.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


MAT_CACHE = {}
NIGHT_EMISSIVES = []  # (material, day_strength, night_strength, night_rgba_or_None)


def reset_materials():
    MAT_CACHE.clear()
    NIGHT_EMISSIVES.clear()


def make_mat(name, hexcol, rough=0.28, metal=0.05, coat=0.0, emit_day=0.0, emit_night=0.0, emit_hex=None):
    if name in MAT_CACHE:
        return MAT_CACHE[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    rgba = srgb_to_lin(hexcol)
    bs.inputs["Base Color"].default_value = rgba
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    if coat > 0:
        cw = bs.inputs.get("Coat Weight")
        cr = bs.inputs.get("Coat Roughness")
        if cw:
            cw.default_value = coat
        if cr:
            cr.default_value = 0.06
    ec = srgb_to_lin(emit_hex or hexcol)
    if emit_day > 0 or emit_night > 0:
        bs.inputs["Emission Color"].default_value = ec
        bs.inputs["Emission Strength"].default_value = emit_day
        NIGHT_EMISSIVES.append((m, emit_day, emit_night, ec))
    m["web_hex"] = hexcol
    m["web_emit"] = 1 if emit_night > 0.6 else 0
    MAT_CACHE[name] = m
    return m


def make_cabin_glass_mat(name, hexcol="#13222c", night_strength=1.45, warm_hex="#ffe1a4"):
    """Glossy dark tinted glazing by day; subtle warm top-lit interior gradient by night."""
    if name in MAT_CACHE:
        return MAT_CACHE[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = srgb_to_lin(hexcol)
    bs.inputs["Roughness"].default_value = 0.06
    bs.inputs["Metallic"].default_value = 0.16
    cw = bs.inputs.get("Coat Weight")
    if cw:
        cw.default_value = 1.0
    # Use world/object Z gradient + fresnel so night bus windows glow softly at ceiling like real HK buses!
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.04, 0.05, 0.08, 1.0)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = srgb_to_lin(warm_hex)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value = 0.0
    NIGHT_EMISSIVES.append((m, 0.0, night_strength, None))
    m["web_hex"] = hexcol
    m["web_emit"] = 0
    MAT_CACHE[name] = m
    return m


def make_decal_mat(name, img_path, rough=0.30, emit_day=0.0, emit_night=0.0, fallback_hex="#e6e6e6"):
    if name in MAT_CACHE:
        return MAT_CACHE[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes.get("Principled BSDF")
    uvm = nt.nodes.new("ShaderNodeUVMap")
    uvm.uv_map = "UVMap"
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(img_path), check_existing=True)
    img.pack()
    tex.image = img
    tex.extension = "CLIP"
    nt.links.new(uvm.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = 0.0
    if emit_day > 0 or emit_night > 0:
        nt.links.new(tex.outputs["Color"], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = emit_day
        NIGHT_EMISSIVES.append((m, emit_day, emit_night, None))
    m["web_hex"] = fallback_hex
    m["web_emit"] = 1 if emit_night > 0.6 else 0
    MAT_CACHE[name] = m
    return m


def shared_mats():
    return {
        "rubber": make_mat("Rubber", "#1a1c20", rough=0.82, metal=0.0),
        "trim": make_mat("DarkTrim", "#232830", rough=0.46, metal=0.12),
        "bumper_dark": make_mat("BumperDark", "#252930", rough=0.52, metal=0.06),
        "grille": make_mat("GrilleDark", "#15181d", rough=0.42, metal=0.22),
        "chrome": make_mat("Chrome", "#d6dce0", rough=0.16, metal=0.90),
        "alloy": make_mat("AlloyRim", "#bcc4ca", rough=0.24, metal=0.80),
        "glass": make_cabin_glass_mat("CabinGlass", "#14242f", night_strength=0.58, warm_hex="#efc278"),
        "glass_dark": make_cabin_glass_mat("WindshieldGlass", "#111f29", night_strength=0.14, warm_hex="#e6be7a"),
        "glass_cab": make_cabin_glass_mat("TaxiGlass", "#14222c", night_strength=0.05, warm_hex="#cfa870"),
        "head": make_mat("Headlamp", "#fff8e4", rough=0.08, metal=0.1, emit_day=0.45, emit_night=8.0, emit_hex="#fff2cf"),
        "head_led": make_mat("HeadlampLED", "#eef6ff", rough=0.06, metal=0.1, emit_day=0.55, emit_night=9.0, emit_hex="#e6f3ff"),
        "tail": make_mat("Taillamp", "#cc1b18", rough=0.12, metal=0.05, emit_day=0.30, emit_night=5.0, emit_hex="#ff2818"),
        "amber": make_mat("AmberSignal", "#f08a14", rough=0.14, metal=0.05, emit_day=0.25, emit_night=2.8, emit_hex="#ff9a1c"),
        "white_lamp": make_mat("ReverseLamp", "#eef0ec", rough=0.14, metal=0.05, emit_day=0.15, emit_night=1.2),
        "rail_yellow": make_mat("GrabRail", "#f0ba22", rough=0.30, metal=0.15),
        "pineapple": make_mat("LuckyPineapple", "#f0a224", rough=0.42, metal=0.0),
        "leaf": make_mat("PineappleLeaf", "#2d7c46", rough=0.55, metal=0.0),
        "white_roof": make_mat("WhiteRoof", "#eceee8", rough=0.26, metal=0.05, coat=0.72),
        "silver_roof": make_mat("SilverRoof", "#c7ced4", rough=0.24, metal=0.48, coat=0.78),
        "wheel_well": make_mat("WheelWell", "#0e1013", rough=0.92, metal=0.0),
    }


# ---------------------------------------------------------------------------
# Sculptural Geometry Builder (Bmesh lofts, beveled panels, wheels, UV decals)
# ---------------------------------------------------------------------------
class VehicleBuilder:
    """Coordinate system: +Y forward, -X left (HK nearside/curb), +X right (driver), +Z up."""

    def __init__(self, col):
        self.col = col
        self.objs = []

    def _ensure_uv(self, me):
        if "UVMap" not in me.uv_layers:
            uv = me.uv_layers.new(name="UVMap")
            uv.active = True
            uv.active_render = True
        else:
            me.uv_layers["UVMap"].active = True
            me.uv_layers["UVMap"].active_render = True

    def _link(self, obj, mat, bevel=0.0, segs=2, smooth=False):
        self.col.objects.link(obj)
        obj.data.materials.append(mat)
        self._ensure_uv(obj.data)
        if bevel > 0:
            mod = obj.modifiers.new("Bevel", "BEVEL")
            mod.width = bevel
            mod.segments = segs
            mod.limit_method = "ANGLE"
            mod.angle_limit = math.radians(28.0)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
        if smooth:
            for poly in obj.data.polygons:
                poly.use_smooth = True
        self.objs.append(obj)
        return obj

    def box(self, mat, cx, cy, cz, sx, sy, sz, bevel=0.0, segs=2, rot=(0, 0, 0), name="Box"):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        if any(rot):
            bmesh.ops.rotate(bm, matrix=Euler(rot, "XYZ").to_matrix(), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat, bevel=bevel, segs=segs)

    def loft(self, mat, stations, bevel=0.0, segs=2, name="Hull", smooth=False):
        """Loft a closed multi-station cross-section along Y (rear -> front)."""
        bm = bmesh.new()
        rings = []
        for y, half_pts in stations:
            ring_coords = []
            for x, z in half_pts:
                ring_coords.append((x, y, z))
            for x, z in reversed(half_pts):
                if abs(x) > 1e-5:
                    ring_coords.append((-x, y, z))
            rings.append([bm.verts.new(p) for p in ring_coords])

        n = len(rings[0])
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for j in range(n):
                jn = (j + 1) % n
                bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat, bevel=bevel, segs=segs, smooth=smooth)

    def cyl_x(self, mat, cx, cy, cz, r, width, segs=24, bevel=0.0, name="Cyl"):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=width)
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat, bevel=bevel, segs=2)

    def wheel(self, mats, side, x_outer, y, r, width, spoke_count=5):
        cx = x_outer - side * (width * 0.44)
        self.cyl_x(mats["rubber"], cx, y, r, r, width, segs=24, bevel=min(0.025, r * 0.06), name="Tire")
        rim_x = x_outer + side * 0.012
        self.cyl_x(mats["alloy"], rim_x - side * 0.02, y, r, r * 0.64, 0.055, segs=20, bevel=0.008, name="Rim")
        self.cyl_x(mats["trim"], rim_x + side * 0.004, y, r, r * 0.48, 0.026, segs=18, name="RimInner")
        for k in range(spoke_count):
            ang = 2 * math.pi * k / spoke_count
            sy = y + math.cos(ang) * r * 0.27
            sz = r + math.sin(ang) * r * 0.27
            self.box(mats["alloy"], rim_x + side * 0.012, sy, sz, 0.022, r * 0.44, r * 0.11, rot=(ang, 0, 0), name="Spoke")
        self.cyl_x(mats["chrome"], rim_x + side * 0.018, y, r, r * 0.16, 0.028, segs=14, name="Hub")
        # Dark wheel well housing + subtle dark fender arch lip
        self.cyl_x(mats["wheel_well"], cx - side * 0.05, y, r + 0.02, r * 1.07, width * 1.12, segs=18, name="Well")

    def wheel_pair(self, mats, half_w, y, r, width, spoke_count=5):
        for s in (-1, 1):
            self.wheel(mats, s, s * (half_w - 0.008), y, r, width, spoke_count=spoke_count)

    def decal(self, mat, center, normal_axis, u_len, v_len, flip_u=False, name="Decal"):
        """UV-mapped planar decal quad with explicit UVMap written directly onto Mesh.uv_layers."""
        cx, cy, cz = center
        hu, hv = u_len / 2.0, v_len / 2.0
        if normal_axis == "+Y":
            pts = [(cx + hu, cy, cz - hv), (cx - hu, cy, cz - hv), (cx - hu, cy, cz + hv), (cx + hu, cy, cz + hv)]
        elif normal_axis == "-Y":
            pts = [(cx - hu, cy, cz - hv), (cx + hu, cy, cz - hv), (cx + hu, cy, cz + hv), (cx - hu, cy, cz + hv)]
        elif normal_axis == "-X":
            # Looking at left (nearside) face from -X toward +X: viewer's left is +Y (front), viewer's right is -Y (rear)
            pts = [(cx, cy + hu, cz - hv), (cx, cy - hu, cz - hv), (cx, cy - hu, cz + hv), (cx, cy + hu, cz + hv)]
        elif normal_axis == "+X":
            # Looking at right (offside) face from +X toward -X: viewer's left is -Y (rear), viewer's right is +Y (front)
            pts = [(cx, cy - hu, cz - hv), (cx, cy + hu, cz - hv), (cx, cy + hu, cz + hv), (cx, cy - hu, cz + hv)]
        else:
            pts = [(cx - hu, cy - hv, cz), (cx + hu, cy - hv, cz), (cx + hu, cy + hv, cz), (cx - hu, cy + hv, cz)]

        me = bpy.data.meshes.new(name)
        me.from_pydata(pts, [], [(0, 1, 2, 3)])
        me.update()
        uv_layer = me.uv_layers.new(name="UVMap")
        uv_layer.active = True
        uv_layer.active_render = True
        uvs = [(1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)] if flip_u else [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for i, uv in enumerate(uvs):
            uv_layer.data[i].uv = uv
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat)

    def decal_tilted_front(self, mat, cx, y_bot, z_bot, y_top, z_top, width, name="DecalFront"):
        hu = width / 2.0
        pts = [(cx + hu, y_bot, z_bot), (cx - hu, y_bot, z_bot), (cx - hu, y_top, z_top), (cx + hu, y_top, z_top)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(pts, [], [(0, 1, 2, 3)])
        me.update()
        uv_layer = me.uv_layers.new(name="UVMap")
        uv_layer.active = True
        uv_layer.active_render = True
        for i, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            uv_layer.data[i].uv = uv
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat)

    def rod(self, mat, a, b, thickness, name="Rod"):
        va, vb = Vector(a), Vector(b)
        diff = vb - va
        mid = (va + vb) / 2.0
        rot = diff.to_track_quat("Z", "Y").to_euler()
        return self.box(mat, mid.x, mid.y, mid.z, thickness, thickness, diff.length, rot=rot, name=name)

    def join_all(self, name):
        bpy.ops.object.select_all(action="DESELECT")
        for o in self.objs:
            self._ensure_uv(o.data)
            o.select_set(True)
        bpy.context.view_layer.objects.active = self.objs[0]
        bpy.ops.object.join()
        obj = bpy.context.active_object
        obj.name = obj.data.name = name
        self._ensure_uv(obj.data)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        return obj


# ---------------------------------------------------------------------------
# CATEGORY 1: HONG KONG MINIBUS (公共小巴 · 卡波客車 Kapozen 19)
# ---------------------------------------------------------------------------
def build_minibus(col, variant, mats):
    vb = VehicleBuilder(col)
    if variant == "m1":
        # Authentic Slimline Classic 19-Seat (6.92m x 2.08m x 2.64m roof, 2.98m dest pod)
        L, W, H_belt, H_roof = 6.92, 2.08, 1.44, 2.64
        r_wheel, w_wheel, axles = 0.365, 0.24, [-1.92, 1.98]
        body_m = make_mat("M1_Cream", "#ead69a", rough=0.24, coat=0.84)
        roof_m = make_mat("M1_Red", "#bd1c24", rough=0.22, coat=0.88)
        bumper_m = make_mat("M1_Bumper", "#dfd1a0", rough=0.30, coat=0.55)
        dest_m = make_decal_mat("M1_Dest", DECALS / "dest_m1.png", emit_day=0.60, emit_night=2.8, fallback_hex="#18302c")
        cant_m = make_decal_mat("M1_Cant", DECALS / "cantrail_red.png", fallback_hex="#bd1c24")
        fare_m = make_decal_mat("M1_Fare", DECALS / "fare_m1.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8")
        pf_m = make_decal_mat("M1_PF", DECALS / "plate_m1_f.png", fallback_hex="#f0f0e8")
        pr_m = make_decal_mat("M1_PR", DECALS / "plate_m1_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
        badge_m = make_decal_mat("M1_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830")
    elif variant == "m2":
        # Chunky Tilt-Shift Retro Hero (6.24m x 2.24m x 2.74m roof, chrome bumper, twin round lamps!)
        L, W, H_belt, H_roof = 6.24, 2.24, 1.48, 2.74
        r_wheel, w_wheel, axles = 0.39, 0.27, [-1.68, 1.72]
        body_m = make_mat("M2_Cream", "#f4dc94", rough=0.20, coat=0.92)
        roof_m = make_mat("M2_Red", "#cc222a", rough=0.18, coat=0.92)
        bumper_m = mats["chrome"]
        dest_m = make_decal_mat("M2_Dest", DECALS / "dest_m2.png", emit_day=0.65, emit_night=3.0, fallback_hex="#f4f0e0")
        cant_m = make_decal_mat("M2_Cant", DECALS / "cantrail_red.png", fallback_hex="#cc222a")
        fare_m = make_decal_mat("M2_Fare", DECALS / "fare_m2.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8")
        pf_m = make_decal_mat("M2_PF", DECALS / "plate_m2_f.png", fallback_hex="#f0f0e8")
        pr_m = make_decal_mat("M2_PR", DECALS / "plate_m2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
        badge_m = make_decal_mat("M2_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830")
    else:
        # M3: Next-Gen E-Minibus / Jade Express (Green Roof Low-Floor, 7.12m x 2.12m x 2.70m)
        L, W, H_belt, H_roof = 7.12, 2.12, 1.38, 2.70
        r_wheel, w_wheel, axles = 0.365, 0.24, [-2.02, 2.08]
        body_m = make_mat("M3_Ivory", "#efe7c8", rough=0.22, coat=0.88)
        roof_m = make_mat("M3_Green", "#137e50", rough=0.22, coat=0.88)
        ev_accent = make_mat("M3_Mint", "#54d68c", rough=0.24, coat=0.72)
        bumper_m = mats["bumper_dark"]
        dest_m = make_decal_mat("M3_Dest", DECALS / "dest_m3.png", emit_day=0.80, emit_night=3.4, fallback_hex="#14181a")
        cant_m = make_decal_mat("M3_Cant", DECALS / "cantrail_green.png", fallback_hex="#137e50")
        fare_m = make_decal_mat("M3_Fare", DECALS / "fare_m3.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8")
        pf_m = make_decal_mat("M3_PF", DECALS / "plate_m3_f.png", fallback_hex="#f0f0e8")
        pr_m = make_decal_mat("M3_PR", DECALS / "plate_m3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
        badge_m = make_decal_mat("M3_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830")

    hw = W / 2.0
    hl = L / 2.0
    z0 = 0.36 if variant != "m3" else 0.30
    nose_slope = 0.38 if variant == "m3" else (0.20 if variant == "m2" else 0.16)

    lower_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.94, z0 + 0.06), (hw * 0.99, z0 + 0.26), (hw * 0.98, H_belt), (0.0, H_belt)]),
        (-hl + 0.16, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.26), (hw, H_belt), (0.0, H_belt)]),
        (hl - 0.38, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.26), (hw, H_belt), (0.0, H_belt)]),
        (hl - 0.06, [(0.0, z0 + 0.02), (hw * 0.94, z0 + 0.02), (hw * 0.97, z0 + 0.28), (hw * 0.93, H_belt), (0.0, H_belt)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.85, z0 + 0.08), (hw * 0.89, z0 + 0.32), (hw * 0.85, H_belt - 0.03), (0.0, H_belt - 0.03)]),
    ]
    vb.loft(body_m, lower_stations, bevel=0.085 if variant == "m2" else 0.045, name="LowerHull")

    h_cant = H_roof - (0.32 if variant == "m2" else 0.28)
    roof_front = hl - 0.14 - nose_slope
    cab_stations = [
        (-hl + 0.08, [(0.0, H_belt - 0.02), (hw * 0.94, H_belt - 0.02), (hw * 0.87, h_cant), (0.0, h_cant)]),
        (hl - 0.36, [(0.0, H_belt - 0.02), (hw * 0.96, H_belt - 0.02), (hw * 0.88, h_cant), (0.0, h_cant)]),
        (roof_front + 0.04, [(0.0, H_belt - 0.02), (hw * 0.91, H_belt - 0.02), (hw * 0.84, h_cant), (0.0, h_cant)]),
    ]
    vb.loft(mats["glass"], cab_stations, bevel=0.02, name="CabinGlass")

    roof_stations = [
        (-hl + 0.04, [(0.0, h_cant - 0.04), (hw * 0.90, h_cant - 0.04), (hw * 0.84, H_roof - 0.06), (hw * 0.56, H_roof), (0.0, H_roof)]),
        (-hl + 0.22, [(0.0, h_cant - 0.04), (hw * 0.92, h_cant - 0.04), (hw * 0.86, H_roof - 0.05), (hw * 0.62, H_roof), (0.0, H_roof)]),
        (roof_front - 0.24, [(0.0, h_cant - 0.04), (hw * 0.92, h_cant - 0.04), (hw * 0.86, H_roof - 0.05), (hw * 0.62, H_roof), (0.0, H_roof)]),
        (roof_front + 0.05, [(0.0, h_cant - 0.04), (hw * 0.87, h_cant - 0.04), (hw * 0.78, H_roof - 0.08), (hw * 0.45, H_roof - 0.03), (0.0, H_roof - 0.03)]),
    ]
    vb.loft(roof_m, roof_stations, bevel=0.065 if variant == "m2" else 0.038, name="RoofCap")

    # Matching waist band + retro lower flare on M2 or EV accent on M3
    vb.box(roof_m, 0, -0.02, H_belt - 0.07, W + 0.018, L - 0.16, 0.10, bevel=0.014, name="WaistBand")
    if variant == "m2":
        # Retro two-tone lower red accent trim between wheel arches
        mid_len = (axles[1] - r_wheel - 0.12) - (axles[0] + r_wheel + 0.12)
        mid_y = (axles[0] + axles[1]) * 0.5
        vb.box(roof_m, 0, mid_y, z0 + 0.18, W + 0.016, mid_len, 0.14, bevel=0.012, name="RetroLowerBand")
    if variant == "m3":
        vb.box(ev_accent, 0, -0.04, H_belt - 0.16, W + 0.02, L - 0.24, 0.055, bevel=0.008, name="EVStripe")
        for s in (-1, 1):
            vb.box(mats["glass"], s * (hw - 0.012), -0.35, H_belt - 0.11, 0.04, L * 0.42, 0.26, bevel=0.01, name="LowFloorGlass")

    # Pillars, transom rails, wheelbase-only rocker sills (NEVER crossing tires!) & cantrail text
    n_bays = 5 if variant != "m2" else 4
    y_back = -hl + 0.20
    y_front_p = roof_front - 0.04
    mid_sill_len = (axles[1] - r_wheel - 0.14) - (axles[0] + r_wheel + 0.14)
    mid_sill_y = (axles[0] + axles[1]) * 0.5
    for s in (-1, 1):
        vb.rod(body_m, (s * hw * 0.94, hl - 0.18, H_belt - 0.02), (s * hw * 0.86, roof_front, h_cant), 0.085, name="APillar")
        vb.rod(body_m, (s * hw * 0.95, y_back, H_belt - 0.02), (s * hw * 0.88, y_back + 0.06, h_cant), 0.11, name="DPillar")
        for i in range(1, n_bays):
            yp = y_back + (y_front_p - 0.45 - y_back) * i / n_bays
            vb.rod(mats["trim"], (s * hw * 0.955, yp, H_belt), (s * hw * 0.885, yp, h_cant), 0.052, name="Mullion")
        vb.box(mats["trim"], s * hw * 0.918, -0.15, h_cant - 0.25, 0.026, L - 0.98, 0.028, name="Transom")
        # Wheelbase-only side sill (cleanly clears tires!)
        vb.box(mats["bumper_dark"], s * (hw - 0.02), mid_sill_y, z0 + 0.05, 0.07, mid_sill_len, 0.10, bevel=0.015, name="SideSill")
        # Cantrail legal text cleanly mounted on roof flank
        vb.decal(cant_m, (s * (hw * 0.908), -0.22, h_cant + 0.095), "-X" if s < 0 else "+X", L * 0.58, 0.15, name="CantrailText")

    # Nearside (-X) folding/sliding passenger door (flush integrated!)
    door_y = 0.72 if variant != "m2" else 0.56
    door_w = 0.96
    vb.box(body_m, -hw + 0.012, door_y, 1.38, 0.05, door_w, 1.86, bevel=0.012, name="NearsideDoor")
    vb.box(mats["glass"], -hw - 0.008, door_y, 1.84, 0.025, door_w - 0.14, 0.88, bevel=0.006, name="DoorGlass")
    vb.box(mats["trim"], -hw - 0.018, door_y, 1.38, 0.018, 0.032, 1.82, name="DoorBiFoldSeam")
    vb.box(mats["rail_yellow"], -hw - 0.022, door_y - 0.18, 1.24, 0.024, 0.03, 0.52, name="DoorGrab")
    vb.box(mats["trim"], -hw - 0.015, door_y, z0 + 0.03, 0.12, door_w + 0.02, 0.08, bevel=0.01, name="DoorStep")

    # Flush nearside kerb-view quarter window tucked neatly below the front passenger side glass
    if variant in ("m1", "m2"):
        vb.box(mats["trim"], -hw + 0.004, hl - 0.84, H_belt - 0.18, 0.035, 0.52, 0.30, bevel=0.008, name="KerbViewFrame")
        vb.box(mats["glass_dark"], -hw - 0.008, hl - 0.84, H_belt - 0.18, 0.022, 0.45, 0.23, bevel=0.005, name="KerbViewWindow")

    # Roof Destination Sign Pod (classic overhanging for M1/M2; integrated aero LED visor for M3)
    if variant in ("m1", "m2"):
        pod_w = 1.40 if variant == "m1" else 1.56
        pod_h = 0.36 if variant == "m1" else 0.42
        pod_y = roof_front - 0.30
        vb.box(roof_m, 0, pod_y, H_roof + pod_h * 0.38, pod_w, 0.56, pod_h, bevel=0.07, name="RoutePod")
        vb.box(mats["trim"], 0, pod_y + 0.275, H_roof + pod_h * 0.38, pod_w - 0.12, 0.04, pod_h - 0.08, bevel=0.01, name="RouteBezel")
        vb.decal(dest_m, (0, pod_y + 0.302, H_roof + pod_h * 0.38), "+Y", pod_w - 0.18, pod_h - 0.11, name="RouteSignFront")
        vb.box(mats["white_roof"], 0, -0.85, H_roof + 0.09, W * 0.58, 1.75, 0.18, bevel=0.045, name="RoofAC")
    else:
        vb.box(mats["trim"], 0, roof_front + 0.02, h_cant + 0.08, W * 0.80, 0.22, 0.28, bevel=0.03, name="AeroDestBrow")
        vb.decal(dest_m, (0, roof_front + 0.136, h_cant + 0.08), "+Y", W * 0.70, 0.22, name="RouteSignFront")
        vb.box(mats["white_roof"], 0, -0.35, H_roof + 0.11, W * 0.68, L * 0.56, 0.20, bevel=0.06, name="EVBatteryPod")

    # Front & Rear Bumpers + Distinct Front Face per Variant!
    vb.box(bumper_m, 0, hl + 0.04, z0 + 0.15, W * 0.99, 0.16, 0.24, bevel=0.04, name="FrontBumper")
    vb.box(bumper_m, 0, -hl - 0.03, z0 + 0.16, W * 0.98, 0.14, 0.22, bevel=0.035, name="RearBumper")
    if variant == "m2":
        # Retro chrome bumper overriders + twin circular headlamps in chrome bezels!
        for ox in (-0.48, 0.48):
            vb.box(mats["chrome"], ox, hl + 0.11, z0 + 0.18, 0.09, 0.08, 0.28, bevel=0.02, name="Overrider")
        vb.box(mats["grille"], 0, hl - 0.01, z0 + 0.50, W * 0.44, 0.06, 0.24, bevel=0.02, name="RetroGrille")
        for gx in (-0.28, -0.14, 0.0, 0.14, 0.28):
            vb.box(mats["chrome"], gx, hl + 0.02, z0 + 0.50, 0.025, 0.025, 0.20, name="RetroBar")
        for s in (-1, 1):
            vb.box(mats["chrome"], s * hw * 0.68, hl - 0.005, z0 + 0.51, 0.34, 0.06, 0.26, bevel=0.06, name="RoundBezel")
            vb.box(mats["head"], s * hw * 0.68, hl + 0.025, z0 + 0.51, 0.22, 0.04, 0.20, bevel=0.07, name="RoundHead")
            vb.box(mats["amber"], s * hw * 0.88, hl - 0.01, z0 + 0.50, 0.09, 0.08, 0.16, bevel=0.015, name="TurnLamp")
    elif variant == "m3":
        vb.box(mats["grille"], 0, hl - 0.01, z0 + 0.50, W * 0.88, 0.08, 0.34, bevel=0.025, name="EVFrontMask")
        vb.box(ev_accent, 0, hl + 0.032, z0 + 0.63, W * 0.72, 0.025, 0.035, name="EVFrontBar")
        for s in (-1, 1):
            vb.box(mats["head_led"], s * hw * 0.68, hl + 0.034, z0 + 0.51, 0.36, 0.04, 0.11, bevel=0.015, name="HeadLED")
            vb.box(mats["amber"], s * hw * 0.84, hl + 0.02, z0 + 0.43, 0.10, 0.04, 0.07, bevel=0.01, name="FrontInd")
    else:
        vb.box(mats["grille"], 0, hl - 0.01, z0 + 0.50, W * 0.46, 0.06, 0.24, bevel=0.015, name="FrontGrille")
        for gz in (-0.05, 0.05):
            vb.box(mats["chrome"], 0, hl + 0.022, z0 + 0.50 + gz, W * 0.42, 0.025, 0.024, name="GrilleBar")
        for s in (-1, 1):
            vb.box(mats["trim"], s * hw * 0.68, hl - 0.01, z0 + 0.50, 0.36, 0.06, 0.22, bevel=0.015, name="HeadBezel")
            vb.box(mats["head"], s * hw * 0.68, hl + 0.02, z0 + 0.50, 0.30, 0.04, 0.17, bevel=0.018, name="Headlamp")
            vb.box(mats["amber"], s * hw * 0.86, hl - 0.01, z0 + 0.49, 0.09, 0.08, 0.15, bevel=0.012, name="TurnLamp")

    # Front Kapozen 19 badge + White front / Yellow rear HK plates!
    vb.decal(badge_m, (0, hl + 0.015, z0 + 0.78), "+Y", 0.50, 0.14, name="KapozenBadge")
    vb.decal(pf_m, (0, hl + 0.128, z0 + 0.16), "+Y", 0.52, 0.15, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.108, z0 + 0.17), "-Y", 0.52, 0.15, name="RearPlate")

    # Rear tail lamps & side vent louver
    for s in (-1, 1):
        vb.box(mats["tail"], s * hw * 0.74, -hl - 0.01, z0 + 0.48, 0.24, 0.05, 0.22, bevel=0.015, name="TailLamp")
        vb.box(mats["amber"], s * hw * 0.74, -hl - 0.01, z0 + 0.64, 0.24, 0.05, 0.09, bevel=0.01, name="RearTurn")
        vb.box(mats["tail"], s * hw * 0.78, -hl + 0.04, H_roof - 0.14, 0.10, 0.04, 0.06, name="RearMarker")
    vb.box(mats["grille"], -hw + 0.004, -1.05, z0 + 0.34, 0.025, 0.56, 0.32, bevel=0.006, name="SideVent")

    # Wipers, wing mirrors, fare card & lucky pineapple
    for wx in (-0.34, 0.34):
        vb.rod(mats["trim"], (wx, hl - 0.12, H_belt + 0.02), (wx - 0.26, hl - 0.16 - nose_slope * 0.35, H_belt + 0.44), 0.028, name="Wiper")
    for s in (-1, 1):
        my = hl - 0.26
        vb.rod(mats["trim"], (s * hw * 0.94, my - 0.04, H_belt + 0.28), (s * (hw + 0.18), my + 0.12, H_belt + 0.26), 0.026, name="MirrorArmTop")
        vb.rod(mats["trim"], (s * hw * 0.96, my - 0.04, H_belt + 0.02), (s * (hw + 0.18), my + 0.12, H_belt + 0.06), 0.026, name="MirrorArmBot")
        vb.box(mats["trim"], s * (hw + 0.19), my + 0.12, H_belt + 0.16, 0.07, 0.13, 0.28, bevel=0.02, name="WingMirror")

    vb.decal_tilted_front(fare_m, -hw * 0.46, hl - 0.10, H_belt + 0.08, hl - 0.14 - nose_slope * 0.24, H_belt + 0.34, 0.38, name="FareCard")
    vb.box(mats["pineapple"], 0.0, hl - 0.38, H_belt + 0.10, 0.14, 0.14, 0.18, bevel=0.05, name="LuckyPineapple")
    vb.box(mats["leaf"], 0.0, hl - 0.38, H_belt + 0.22, 0.10, 0.10, 0.10, bevel=0.03, name="PineappleTop")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.80, L - 0.45, 0.14, name="Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=6 if variant != "m3" else 5)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, H_roof + (0.34 if variant != "m3" else 0.22))


# ---------------------------------------------------------------------------
# CATEGORY 2 & 3: HK DOUBLE-DECKER BUSES (MeowBus 貓巴 & BoroughBus 埠巴)
# ---------------------------------------------------------------------------
def build_double_decker(col, variant, mats):
    vb = VehicleBuilder(col)
    specs = {
        "k1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#b61c24", roof="#cfd5dc", skirt="#9a161d", accent="#e4e6e8",
                   visor="#14181e", led="led_k1.png", emblem="emblem_meow_red.png",
                   ad=None, pf="plate_k1_f.png", pr="plate_k1_r.png",
                   style="pulse_chevron", head_style="vertical_twin"),
        "k2": dict(L=12.00, W=2.52, H=4.38, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#c7ad78", roof="#dfd4ba", skirt="#9e2624", accent="#342620",
                   visor="#2b201b", led="led_k2.png", emblem="emblem_meow_gold.png",
                   ad="ad_moonmug.png", pf="plate_k2_f.png", pr="plate_k2_r.png",
                   style="heritage_gold", head_style="classic_rect"),
        "k3": dict(L=11.30, W=2.50, H=4.30, axles=[-3.62, -2.28, 3.24], r=0.49,
                   body="#4bb42a", roof="#1a2024", skirt="#20262b", accent="#eef4ec",
                   visor="#121619", led="led_k3.png", emblem="emblem_meow_ev.png",
                   ad="ad_meow_ev.png", pf="plate_k3_f.png", pr="plate_k3_r.png",
                   style="ev_slash", head_style="led_blade"),
        "b1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#f2be1a", roof="#eef0ea", skirt="#1854a8", accent="#d8362e",
                   visor="#151920", led="led_b1.png", emblem="emblem_borough_yellow.png",
                   ad=None, pf="plate_b1_f.png", pr="plate_b1_r.png",
                   style="harbour_ribbon", head_style="horiz_pod"),
        "b2": dict(L=10.80, W=2.48, H=4.26, axles=[-2.86, 3.08], r=0.50,
                   body="#f4c424", roof="#f2f2ec", skirt="#173a78", accent="#e85832",
                   visor="#151b26", led="led_b2.png", emblem="emblem_borough_navy.png",
                   ad="ad_hour25.png", pf="plate_b2_f.png", pr="plate_b2_r.png",
                   style="split_navy", head_style="round_twin"),
        "b3": dict(L=12.00, W=2.52, H=4.34, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#1b8cc4", roof="#f2f4f0", skirt="#13426e", accent="#f5c626",
                   visor="#111820", led="led_b3.png", emblem="emblem_borough_ev.png",
                   ad=None, pf="plate_b3_f.png", pr="plate_b3_r.png",
                   style="ev_cyan_yellow", head_style="led_blade"),
    }
    sp = specs[variant]
    L, W, H = sp["L"], sp["W"], sp["H"]
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.34

    body_m = make_mat(f"{variant}_Body", sp["body"], rough=0.22, coat=0.88)
    roof_m = make_mat(f"{variant}_Roof", sp["roof"], rough=0.26, coat=0.72)
    skirt_m = make_mat(f"{variant}_Skirt", sp["skirt"], rough=0.26, coat=0.80)
    accent_m = make_mat(f"{variant}_Accent", sp["accent"], rough=0.24, coat=0.80)
    visor_m = make_mat(f"{variant}_Visor", sp["visor"], rough=0.16, coat=0.90)
    led_m = make_decal_mat(f"{variant}_LED", DECALS / sp["led"], emit_day=0.90, emit_night=3.8, fallback_hex="#181818")
    emb_m = make_decal_mat(f"{variant}_Emb", DECALS / sp["emblem"], rough=0.24, fallback_hex=sp["body"])
    pf_m = make_decal_mat(f"{variant}_PF", DECALS / sp["pf"], fallback_hex="#f0f0e8")
    pr_m = make_decal_mat(f"{variant}_PR", DECALS / sp["pr"], emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
    ad_m = make_decal_mat(f"{variant}_Ad", DECALS / sp["ad"], rough=0.28, fallback_hex=sp["accent"]) if sp["ad"] else None

    brow_rake = 0.24 if sp["head_style"] == "led_blade" else 0.12
    hull_stations = [
        (-hl, [(0.0, z0 + 0.08), (hw * 0.96, z0 + 0.08), (hw * 0.99, z0 + 0.35), (hw * 0.99, H - 0.38), (hw * 0.88, H - 0.06), (0.0, H - 0.04)]),
        (-hl + 0.16, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.35), (hw, H - 0.34), (hw * 0.90, H - 0.02), (0.0, H)]),
        (hl - 0.45, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.35), (hw, H - 0.34), (hw * 0.90, H - 0.02), (0.0, H)]),
        (hl - 0.08, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.98, z0 + 0.36), (hw * 0.96, H - 0.42), (hw * 0.84, H - 0.08), (0.0, H - 0.05)]),
        (hl, [(0.0, z0 + 0.10), (hw * 0.88, z0 + 0.10), (hw * 0.93, z0 + 0.40), (hw * 0.90, H - 0.44 - brow_rake * 0.4), (hw * 0.76, H - 0.12), (0.0, H - 0.08)]),
    ]
    vb.loft(body_m, hull_stations, bevel=0.045, name="BusHull")

    # Roof Cap + Rooftop A/C Pod
    vb.box(roof_m, 0, -0.10, H - 0.04, W * 0.86, L - 0.55, 0.13, bevel=0.05, name="RoofCap")
    ac_len = L * 0.44 if sp["style"].startswith("ev") else L * 0.28
    vb.box(roof_m if sp["style"].startswith("ev") else mats["silver_roof"],
           0, -0.75 if sp["style"].startswith("ev") else -1.65, H + 0.09, W * 0.68, ac_len, 0.18, bevel=0.055, name="RoofACPod")
    if variant == "b3":
        vb.box(mats["glass_dark"], 0, 1.45, H + 0.03, W * 0.52, 3.2, 0.06, bevel=0.015, name="Skylight")

    # Livery-Specific Color Blocking
    if sp["style"] == "pulse_chevron":
        vb.box(skirt_m, 0, -0.02, z0 + 0.24, W + 0.016, L - 0.20, 0.46, bevel=0.015, name="LowerSkirt")
        for s in (-1, 1):
            vb.box(accent_m, s * (hw + 0.008), -0.65, 2.58, 0.02, L - 2.2, 0.055, name="BeltStripe1")
            vb.box(accent_m, s * (hw + 0.008), -1.05, 2.48, 0.02, L - 3.0, 0.035, name="BeltStripe2")
    elif sp["style"] == "heritage_gold":
        vb.box(skirt_m, 0, -0.02, z0 + 0.19, W + 0.018, L - 0.18, 0.36, bevel=0.02, name="RedValance")
        for z_band, h_band in ((1.64, 1.14), (3.44, 1.22)):
            vb.box(accent_m, 0, -0.06, z_band, W + 0.014, L - 0.36, h_band, bevel=0.015, name="EspressoWindowBand")
    elif sp["style"] == "ev_slash":
        vb.box(skirt_m, 0, -0.02, z0 + 0.22, W + 0.016, L - 0.22, 0.42, bevel=0.018, name="EVSkirt")
        for s in (-1, 1):
            vb.box(accent_m, s * (hw + 0.008), -0.30, 2.46, 0.02, L - 2.2, 0.075, name="EVWhiteBelt")
            vb.box(visor_m, s * (hw + 0.006), hl - 1.25, 3.44, 0.022, 1.85, 1.18, name="EVFrontDarkCap")
    elif sp["style"] == "harbour_ribbon":
        vb.box(skirt_m, 0, -0.02, z0 + 0.34, W + 0.018, L - 0.16, 0.66, bevel=0.02, name="CobaltSkirt")
        vb.box(accent_m, 0, -0.02, z0 + 0.72, W + 0.022, L - 0.18, 0.12, bevel=0.012, name="CoralRibbon")
        vb.box(skirt_m, 0, -hl + 0.42, 2.18, W + 0.014, 0.76, 3.60, bevel=0.02, name="RearCobaltBlock")
    elif sp["style"] == "split_navy":
        vb.box(skirt_m, 0, -0.02, 1.32, W + 0.018, L - 0.16, 1.92, bevel=0.02, name="NavyLower")
        vb.box(accent_m, 0, -0.02, 2.34, W + 0.024, L - 0.16, 0.14, bevel=0.014, name="CoralWaist")
    elif sp["style"] == "ev_cyan_yellow":
        vb.box(accent_m, 0, hl - 1.95, 2.25, W + 0.016, 3.80, 3.82, bevel=0.025, name="YellowFrontCab")
        vb.box(accent_m, 0, -0.05, H - 0.24, W + 0.016, L - 0.32, 0.36, bevel=0.02, name="YellowUpperCrown")
        vb.box(skirt_m, 0, -0.02, z0 + 0.24, W + 0.02, L - 0.18, 0.46, bevel=0.018, name="NavySkirt")

    # Flush Upper & Lower Glazing Bands (leaving clean solid between-deck belt from z=2.18 to z=2.88!)
    for deck_z, deck_h in ((1.64, 1.04), (3.44, 1.12)):
        vb.box(mats["glass"], 0, -0.04, deck_z, W + 0.024, L - 0.48, deck_h, bevel=0.018, name="SideGlazing")
        n_win = 8 if L > 11.4 else 7
        for s in (-1, 1):
            for i in range(n_win + 1):
                wy = -hl + 0.40 + (L - 0.85) * i / n_win
                vb.box(mats["trim"], s * (hw + 0.015), wy, deck_z, 0.022, 0.08, deck_h + 0.02, name="WinMullion")
            if deck_z > 3.0:
                vb.box(mats["trim"], s * (hw + 0.015), -0.04, deck_z + deck_h * 0.24, 0.02, L - 0.55, 0.026, name="VentBar")

    # Front Mask: Upper Windscreen + Amber LED Matrix + Lower Windscreen!
    vb.box(visor_m, 0, hl - 0.04, 2.68, W * 0.90, 0.12, 2.74, bevel=0.03, name="FrontVisorFrame")
    vb.box(mats["glass_dark"], 0, hl + 0.01, 3.44, W * 0.84, 0.06, 1.10, bevel=0.015, name="UpperWindscreen")
    vb.box(mats["glass_dark"], 0, hl + 0.01, 1.76, W * 0.84, 0.06, 1.12, bevel=0.015, name="LowerWindscreen")
    vb.decal(led_m, (0, hl + 0.036, 2.58), "+Y", W * 0.80, 0.36, name="FrontLED")
    # Nearside side LED cleanly behind front door inside between-deck belt (z=2.56 -> zero overlap!)
    vb.decal(led_m, (-hw - 0.022, hl - 2.35, 2.56), "-X", 1.12, 0.26, name="SideLED")
    vb.decal(led_m, (0, -hl - 0.044, 3.42), "-Y", 0.96, 0.24, name="RearLED")

    # Original Front Headlamp Pods + Bumpers
    vb.box(mats["bumper_dark"], 0, hl + 0.05, z0 + 0.17, W * 0.96, 0.14, 0.26, bevel=0.035, name="FrontBumper")
    vb.box(mats["bumper_dark"], 0, -hl - 0.04, z0 + 0.17, W * 0.96, 0.14, 0.26, bevel=0.035, name="RearBumper")
    for s in (-1, 1):
        hx = s * hw * 0.72
        if sp["head_style"] == "vertical_twin":
            vb.box(visor_m, hx, hl + 0.01, z0 + 0.56, 0.24, 0.06, 0.36, bevel=0.02, name="LampPod")
            vb.box(mats["head_led"], hx, hl + 0.04, z0 + 0.64, 0.17, 0.03, 0.12, bevel=0.012, name="LampTop")
            vb.box(mats["head_led"], hx, hl + 0.04, z0 + 0.48, 0.17, 0.03, 0.10, bevel=0.012, name="LampBot")
            vb.box(mats["amber"], hx + s * 0.14, hl + 0.02, z0 + 0.56, 0.05, 0.04, 0.24, bevel=0.008, name="LampInd")
        elif sp["head_style"] == "led_blade":
            vb.box(visor_m, hx, hl + 0.01, z0 + 0.52, 0.42, 0.06, 0.18, bevel=0.02, name="BladePod")
            vb.box(mats["head_led"], hx, hl + 0.04, z0 + 0.54, 0.36, 0.03, 0.08, bevel=0.012, name="HeadBlade")
            vb.box(mats["amber"], hx, hl + 0.04, z0 + 0.45, 0.26, 0.03, 0.04, bevel=0.006, name="IndBlade")
        elif sp["head_style"] == "round_twin":
            vb.box(visor_m, hx, hl + 0.01, z0 + 0.52, 0.38, 0.06, 0.22, bevel=0.025, name="RoundPod")
            for dx in (-0.09, 0.09):
                vb.box(mats["head"], hx + dx, hl + 0.04, z0 + 0.52, 0.13, 0.03, 0.13, bevel=0.04, name="RoundLamp")
            vb.box(mats["amber"], hx + s * 0.20, hl + 0.02, z0 + 0.52, 0.05, 0.04, 0.16, bevel=0.01, name="RoundInd")
        else:
            vb.box(visor_m, hx, hl + 0.01, z0 + 0.52, 0.40, 0.06, 0.22, bevel=0.02, name="RectPod")
            vb.box(mats["head"], hx - s * 0.04, hl + 0.04, z0 + 0.52, 0.24, 0.03, 0.14, bevel=0.015, name="RectHead")
            vb.box(mats["amber"], hx + s * 0.13, hl + 0.04, z0 + 0.52, 0.09, 0.03, 0.14, bevel=0.012, name="RectInd")

    # Crisp Operator Emblems (front mask + strictly inside between-deck belt z=2.56 -> zero window/door overlap!)
    vb.decal(emb_m, (0, hl + 0.026, z0 + 0.56), "+Y", 1.00, 0.29, name="FrontEmblem")
    vb.decal(emb_m, (-hw - 0.022, hl - 0.92, 2.56), "-X", 1.18, 0.34, name="SideEmblemL")
    vb.decal(emb_m, (hw + 0.022, hl - 1.35, 2.56), "+X", 1.24, 0.36, name="SideEmblemR")

    # Clean Non-Overlapping Fictional Bus Side Ad Banner (strictly inside between-deck belt z=[2.32..2.84]!)
    if ad_m is not None:
        ad_len_l = 4.20 if L > 11.2 else 3.60
        ad_len_r = 5.40 if L > 11.2 else 4.60
        # Nearside: centered behind mid-door / above waist cleanly at z=2.58, height=0.52 (clears z=2.30 door top & z=2.88 upper glass!)
        vb.box(mats["trim"], -hw - 0.014, -1.65, 2.58, 0.022, ad_len_l + 0.06, 0.56, bevel=0.006, name="AdFrameL")
        vb.decal(ad_m, (-hw - 0.028, -1.65, 2.58), "-X", ad_len_l, 0.50, name="SideAdL")
        # Offside: full unobstructed central banner!
        vb.box(mats["trim"], hw + 0.014, -0.75, 2.58, 0.022, ad_len_r + 0.06, 0.58, bevel=0.006, name="AdFrameR")
        vb.decal(ad_m, (hw + 0.028, -0.75, 2.58), "+X", ad_len_r, 0.52, name="SideAdR")

    # White Front / Yellow Rear HK Plates
    vb.decal(pf_m, (0, hl + 0.128, z0 + 0.17), "+Y", 0.54, 0.155, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.118, z0 + 0.18), "-Y", 0.54, 0.155, name="RearPlate")

    # Nearside (-X) Front + Mid Dual-Leaf Doors (top at z=2.28 -> cleanly below z=2.34 waist!)
    front_door_y = hl - 1.02
    mid_door_y = 0.25 if L > 11.4 else 0.10
    for dy in (front_door_y, mid_door_y):
        vb.box(mats["trim"], -hw - 0.016, dy, 1.32, 0.045, 1.24, 1.94, bevel=0.012, name="DoorFrame")
        for leaf in (-0.28, 0.28):
            vb.box(mats["glass"], -hw - 0.032, dy + leaf, 1.36, 0.022, 0.50, 1.76, bevel=0.008, name="DoorGlass")
            vb.box(mats["rail_yellow"], -hw - 0.044, dy + leaf, 1.36, 0.02, 0.44, 0.052, name="DoorRail")

    # Rear Engine Bay Louvers + Rear Tail Lamp Clusters
    vb.box(mats["glass"], 0, -hl - 0.01, 3.44, W * 0.72, 0.05, 0.86, bevel=0.015, name="RearUpperGlass")
    for k in range(7):
        vb.box(mats["grille"], 0, -hl - 0.012, 0.88 + k * 0.13, W * 0.66, 0.04, 0.055, name="RearLouver")
    for s in (-1, 1):
        vb.box(mats["trim"], s * hw * 0.82, -hl - 0.012, 1.18, 0.18, 0.05, 0.68, bevel=0.015, name="TailCluster")
        vb.box(mats["tail"], s * hw * 0.82, -hl - 0.034, 1.34, 0.12, 0.03, 0.20, bevel=0.01, name="TailRed")
        vb.box(mats["amber"], s * hw * 0.82, -hl - 0.034, 1.12, 0.12, 0.03, 0.14, bevel=0.01, name="TailAmber")
        vb.box(mats["white_lamp"], s * hw * 0.82, -hl - 0.034, 0.94, 0.12, 0.03, 0.10, bevel=0.01, name="TailRev")
        vb.box(mats["tail"], s * hw * 0.82, -hl - 0.01, H - 0.34, 0.12, 0.04, 0.08, bevel=0.01, name="HighBrake")

    # Twin Front Wipers + Long HK Bus Wing Mirrors
    for wx in (-0.42, 0.42):
        vb.rod(mats["trim"], (wx, hl + 0.04, 1.24), (wx - 0.22, hl + 0.04, 1.88), 0.03, name="Wiper")
    for s in (-1, 1):
        arm_z = 2.48 if s < 0 else 2.26
        vb.rod(mats["trim"], (s * hw * 0.94, hl - 0.14, arm_z), (s * (hw + 0.24), hl + 0.18, arm_z - 0.04), 0.042, name="BusMirrorArm")
        vb.box(mats["trim"], s * (hw + 0.26), hl + 0.18, arm_z - 0.22, 0.10, 0.20, 0.46, bevel=0.025, name="BusMirror")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.82, L - 0.65, 0.18, name="Chassis")
    for ay in sp["axles"]:
        vb.wheel_pair(mats, hw, ay, sp["r"], 0.30, spoke_count=6)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, H + 0.18)


# ---------------------------------------------------------------------------
# CATEGORY 4: HONG KONG URBAN TAXI (市區的士 · Red Urban Taxi)
# ---------------------------------------------------------------------------
def build_taxi(col, variant, mats):
    vb = VehicleBuilder(col)

    red_m = make_mat(f"{variant}_Red", "#c21b22" if variant != "t3" else "#d0222a", rough=0.20, coat=0.92)
    silver_m = mats["silver_roof"]
    roof_f_m = make_decal_mat("Taxi_RoofF", DECALS / "taxi_roof_front.png", emit_day=0.70, emit_night=3.2, fallback_hex="#f8f6f0")
    roof_s_m = make_decal_mat("Taxi_RoofS", DECALS / "taxi_roof_side.png", emit_day=0.60, emit_night=2.8, fallback_hex="#f8f6f0")
    door_m = make_decal_mat("Taxi_Door", DECALS / "taxi_door.png", rough=0.22, fallback_hex="#c21b22")
    hire_m = make_decal_mat("Taxi_Hire", DECALS / "taxi_for_hire.png", emit_day=0.55, emit_night=3.4, fallback_hex="#d81c20")
    seats_m = make_decal_mat(f"{variant}_Seats", DECALS / ("taxi_seats_5.png" if variant == "t1" else "taxi_seats_4.png"), fallback_hex="#16804c")
    pf_m = make_decal_mat(f"{variant}_PF", DECALS / f"plate_{variant}_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat(f"{variant}_PR", DECALS / f"plate_{variant}_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    if variant in ("t1", "t3"):
        # T1 Classic 3-Box Heritage Sedan (4.68m x 1.72m x 1.53m)
        # T3 Stylized Tilt-Shift Sedan (4.46m x 1.80m x 1.62m)
        stylized = (variant == "t3")
        L = 4.46 if stylized else 4.68
        W = 1.80 if stylized else 1.72
        H_belt = 0.94 if stylized else 0.89
        H_roof = 1.60 if stylized else 1.51
        r_wheel, w_wheel = (0.33, 0.23) if stylized else (0.31, 0.21)
        axles = [-1.32, 1.36] if stylized else [-1.38, 1.40]
        hw, hl = W / 2.0, L / 2.0
        z0 = 0.24
        hood_y = hl - (1.02 if stylized else 1.22)
        boot_y = -hl + (0.74 if stylized else 0.90)

        # Lower red 3-box body
        lower_st = [
            (-hl, [(0.0, z0 + 0.08), (hw * 0.90, z0 + 0.08), (hw * 0.95, z0 + 0.26), (hw * 0.92, H_belt - 0.04), (0.0, H_belt - 0.02)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.28), (hw * 0.98, H_belt), (0.0, H_belt)]),
            (boot_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.98, z0 + 0.26), (hw * 0.94, H_belt - 0.08), (0.0, H_belt - 0.06)]),
            (hl, [(0.0, z0 + 0.08), (hw * 0.88, z0 + 0.08), (hw * 0.92, z0 + 0.26), (hw * 0.88, H_belt - 0.12), (0.0, H_belt - 0.10)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.055 if stylized else 0.038, name="SedanLower")

        # Clean Single Sculpted Greenhouse (glossy dark tinted glass with properly sloped front & rear glass!)
        roof_r0 = boot_y + (0.46 if not stylized else 0.38)
        roof_r1 = hood_y - (0.50 if not stylized else 0.42)
        top_w = hw * (0.79 if not stylized else 0.82)
        bot_w = hw * 0.93
        h_glass_top = H_roof - 0.055
        # True 4-station tapered greenhouse: rear base -> rear roof -> front roof -> front base
        bm = bmesh.new()
        r0 = [bm.verts.new(p) for p in [(-bot_w, boot_y, H_belt - 0.02), (bot_w, boot_y, H_belt - 0.02), (bot_w, hood_y, H_belt - 0.02), (-bot_w, hood_y, H_belt - 0.02)]]
        r1 = [bm.verts.new(p) for p in [(-top_w, roof_r0, h_glass_top), (top_w, roof_r0, h_glass_top), (top_w, roof_r1, h_glass_top), (-top_w, roof_r1, h_glass_top)]]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("SedanGlasshouse")
        bm.to_mesh(me); bm.free()
        vb._link(bpy.data.objects.new("SedanGlasshouse", me), mats["glass_cab"], bevel=0.02)

        # Clean Metallic Silver Roof Cap sitting smoothly ON TOP of the glasshouse!
        roof_len = roof_r1 - roof_r0 + 0.08
        roof_cy = (roof_r0 + roof_r1) * 0.5
        vb.box(silver_m, 0, roof_cy, H_roof - 0.025, top_w * 2.08, roof_len, 0.085, bevel=0.032, name="SilverRoofCap")

        # Flush Silver A / B / C Pillars tucked cleanly into roof cap & beltline (zero horns!)
        mid_rub_len = (axles[1] - r_wheel - 0.14) - (axles[0] + r_wheel + 0.14)
        mid_rub_y = (axles[0] + axles[1]) * 0.5
        for s in (-1, 1):
            vb.rod(silver_m, (s * (bot_w - 0.01), hood_y - 0.03, H_belt), (s * (top_w - 0.01), roof_r1 + 0.01, h_glass_top - 0.01), 0.072, name="APillar")
            vb.rod(silver_m, (s * (bot_w - 0.005), roof_cy, H_belt), (s * (top_w + 0.005), roof_cy, h_glass_top - 0.01), 0.068, name="BPillar")
            vb.rod(silver_m, (s * (bot_w - 0.01), boot_y + 0.05, H_belt), (s * (top_w - 0.01), roof_r0 - 0.01, h_glass_top - 0.01), 0.14, name="CPillar")
            # Crisp silver window belt trim + wheelbase-only black side rub-strip (clears tires!)
            vb.box(silver_m, s * (hw * 0.96), roof_cy, H_belt, 0.03, hood_y - boot_y + 0.04, 0.034, name="SilverBeltSill")
            vb.box(mats["bumper_dark"], s * (hw + 0.006), mid_rub_y, z0 + 0.28, 0.026, mid_rub_len, 0.062, bevel=0.01, name="RubStrip")
            for hy in (-0.48, 0.34):
                vb.box(mats["chrome"], s * (hw + 0.014), hy, H_belt - 0.10, 0.03, 0.14, 0.036, bevel=0.008, name="Handle")
            vb.box(mats["trim"], s * (hw + 0.08), hood_y - 0.12, H_belt + 0.07, 0.15, 0.11, 0.10, bevel=0.022, name="Mirror")
            vb.decal(door_m, (s * (hw + 0.012), -0.44, H_belt - 0.26), "-X" if s < 0 else "+X", 0.36, 0.29, name="DoorTaxiText")

        # Bumpers, original split chrome grille (or twin-round retro lamps on T3!), tail lamps
        vb.box(mats["bumper_dark"], 0, hl + 0.04, z0 + 0.18, W * 0.99, 0.15, 0.19, bevel=0.032, name="FrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.04, z0 + 0.18, W * 0.99, 0.15, 0.19, bevel=0.032, name="RearBumper")
        vb.box(mats["chrome"], 0, hl - 0.01, z0 + 0.44, W * 0.44, 0.06, 0.20, bevel=0.015, name="GrilleFrame")
        vb.box(mats["grille"], 0, hl + 0.008, z0 + 0.44, W * 0.40, 0.04, 0.15, bevel=0.01, name="GrilleCore")
        vb.box(mats["chrome"], 0, hl + 0.024, z0 + 0.44, W * 0.40, 0.02, 0.026, name="GrilleSplitBar")
        for s in (-1, 1):
            if stylized:
                vb.box(mats["chrome"], s * hw * 0.68, hl - 0.008, z0 + 0.44, 0.30, 0.05, 0.22, bevel=0.04, name="LampBezel")
                vb.box(mats["head"], s * hw * 0.68, hl + 0.018, z0 + 0.44, 0.20, 0.04, 0.18, bevel=0.06, name="Headlamp")
            else:
                vb.box(mats["head"], s * hw * 0.66, hl - 0.004, z0 + 0.44, 0.30, 0.06, 0.18, bevel=0.02, name="Headlamp")
            vb.box(mats["amber"], s * hw * 0.87, hl - 0.02, z0 + 0.44, 0.09, 0.09, 0.16, bevel=0.015, name="FrontInd")
            vb.box(mats["tail"], s * hw * 0.72, -hl - 0.004, z0 + 0.46, 0.34, 0.06, 0.19, bevel=0.018, name="TailLamp")
            vb.box(mats["amber"], s * hw * 0.86, -hl - 0.008, z0 + 0.46, 0.09, 0.05, 0.15, bevel=0.012, name="RearInd")

        vb.rod(mats["trim"], (0.0, -hl + 0.34, H_belt - 0.02), (0.0, -hl + 0.22, H_belt + 0.44), 0.012, name="WhipAntenna")
        roof_sign_y = roof_cy + 0.08
        roof_sign_z = H_roof + 0.10
        hire_y = hood_y - 0.06
        hire_z = H_belt + 0.06
        sign_w = 0.64 if stylized else 0.56
        sign_h = 0.21 if stylized else 0.18
    else:
        # T2: Modern Tall-Wagon Hybrid MPV Taxi (4.42m x 1.72m x 1.75m, Comfort Hybrid / JPN Taxi typology)
        L, W, H_belt, H_roof = 4.42, 1.72, 0.98, 1.75
        r_wheel, w_wheel, axles = 0.32, 0.21, [-1.36, 1.38]
        hw, hl = W / 2.0, L / 2.0
        z0 = 0.24
        hood_y = hl - 0.92
        rear_y = -hl + 0.08
        roof_r0 = rear_y + 0.16
        roof_r1 = hood_y - 0.46

        lower_st = [
            (-hl, [(0.0, z0 + 0.06), (hw * 0.93, z0 + 0.06), (hw * 0.98, z0 + 0.30), (hw * 0.96, H_belt), (0.0, H_belt)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.98, z0 + 0.28), (hw * 0.94, H_belt - 0.08), (0.0, H_belt - 0.06)]),
            (hl, [(0.0, z0 + 0.08), (hw * 0.88, z0 + 0.08), (hw * 0.92, z0 + 0.28), (hw * 0.88, H_belt - 0.12), (0.0, H_belt - 0.10)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.04, name="MPVLower")

        # Clean Single Tall Upright Glasshouse (properly exposed glossy front & rear & side glass!)
        bot_w = hw * 0.95
        top_w = hw * 0.85
        h_glass_top = H_roof - 0.065
        bm = bmesh.new()
        r0 = [bm.verts.new(p) for p in [(-bot_w, rear_y, H_belt - 0.02), (bot_w, rear_y, H_belt - 0.02), (bot_w, hood_y, H_belt - 0.02), (-bot_w, hood_y, H_belt - 0.02)]]
        r1 = [bm.verts.new(p) for p in [(-top_w, roof_r0, h_glass_top), (top_w, roof_r0, h_glass_top), (top_w, roof_r1, h_glass_top), (-top_w, roof_r1, h_glass_top)]]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("MPVGlasshouse")
        bm.to_mesh(me); bm.free()
        vb._link(bpy.data.objects.new("MPVGlasshouse", me), mats["glass_cab"], bevel=0.02)

        # Clean Metallic Silver Flat Roof Cap + Wide Flush Silver Pillars!
        roof_len = roof_r1 - roof_r0 + 0.10
        roof_cy = (roof_r0 + roof_r1) * 0.5
        vb.box(silver_m, 0, roof_cy, H_roof - 0.025, top_w * 2.08, roof_len, 0.10, bevel=0.04, name="MPVSilverRoof")

        for s in (-1, 1):
            vb.rod(silver_m, (s * (bot_w - 0.01), hood_y - 0.03, H_belt), (s * (top_w - 0.01), roof_r1 + 0.01, h_glass_top - 0.01), 0.08, name="APillar")
            vb.rod(silver_m, (s * (bot_w - 0.005), 0.24, H_belt), (s * (top_w + 0.005), 0.24, h_glass_top - 0.01), 0.095, name="BPillar")
            vb.rod(silver_m, (s * (bot_w - 0.005), -0.94, H_belt), (s * (top_w + 0.005), -0.94, h_glass_top - 0.01), 0.11, name="CPillar")
            vb.rod(silver_m, (s * (bot_w - 0.01), rear_y + 0.06, H_belt), (s * (top_w - 0.01), roof_r0 - 0.01, h_glass_top - 0.01), 0.16, name="DPillar")
            vb.box(silver_m, s * (hw * 0.96), (rear_y + hood_y) * 0.5, H_belt, 0.03, hood_y - rear_y + 0.04, 0.036, name="SilverBeltSill")
            vb.box(mats["trim"], s * (hw + 0.006), -1.35, H_belt - 0.08, 0.02, 0.88, 0.026, name="SlideTrack")
            for hy in (-0.72, 0.10):
                vb.box(mats["chrome"], s * (hw + 0.014), hy, H_belt - 0.14, 0.03, 0.14, 0.036, bevel=0.008, name="Handle")
            # Iconic HK Hybrid Taxi Forward Fender-Mounted Wing Mirrors!
            vb.rod(mats["trim"], (s * hw * 0.90, hl - 0.54, H_belt - 0.08), (s * (hw + 0.06), hl - 0.46, H_belt + 0.15), 0.03, name="FenderMirrorStalk")
            vb.box(mats["chrome"], s * (hw + 0.07), hl - 0.46, H_belt + 0.19, 0.14, 0.10, 0.12, bevel=0.025, name="FenderMirrorHead")
            vb.decal(door_m, (s * (hw + 0.012), -0.45, H_belt - 0.30), "-X" if s < 0 else "+X", 0.36, 0.29, name="DoorTaxiText")

        vb.box(mats["bumper_dark"], 0, hl + 0.02, z0 + 0.24, W * 0.99, 0.18, 0.36, bevel=0.04, name="MPVFrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.02, z0 + 0.24, W * 0.99, 0.16, 0.34, bevel=0.04, name="MPVRearBumper")
        vb.box(mats["grille"], 0, hl + 0.01, z0 + 0.54, W * 0.48, 0.06, 0.26, bevel=0.02, name="MPVGrille")
        for gz in (-0.06, 0.06):
            vb.box(mats["alloy"], 0, hl + 0.038, z0 + 0.54 + gz, W * 0.42, 0.02, 0.024, name="MPVBar")
        for s in (-1, 1):
            vb.box(mats["head_led"], s * hw * 0.70, hl + 0.01, z0 + 0.56, 0.28, 0.06, 0.22, bevel=0.025, name="MPVHead")
            vb.box(mats["amber"], s * hw * 0.87, hl - 0.01, z0 + 0.56, 0.08, 0.08, 0.18, bevel=0.012, name="MPVInd")
            vb.box(mats["tail"], s * hw * 0.84, -hl - 0.01, z0 + 0.64, 0.15, 0.06, 0.38, bevel=0.018, name="MPVTail")
            vb.box(mats["amber"], s * hw * 0.84, -hl - 0.014, z0 + 0.42, 0.14, 0.05, 0.12, bevel=0.01, name="MPVRearInd")

        roof_sign_y = 0.42
        roof_sign_z = H_roof + 0.10
        hire_y = hood_y - 0.05
        hire_z = H_belt + 0.07
        sign_w, sign_h = 0.58, 0.19

    # Statutory HK Urban Taxi Roof Sign, 4/5 SEATS Plates, White/Yellow Plates, FOR HIRE Flag!
    vb.box(mats["white_roof"], 0, roof_sign_y, roof_sign_z, sign_w, 0.22, sign_h, bevel=0.028, name="TaxiRoofBox")
    vb.decal(roof_f_m, (0, roof_sign_y + 0.114, roof_sign_z), "+Y", sign_w - 0.04, sign_h - 0.03, name="TaxiRoofFront")
    vb.decal(roof_f_m, (0, roof_sign_y - 0.114, roof_sign_z), "-Y", sign_w - 0.04, sign_h - 0.03, name="TaxiRoofRear")
    for s in (-1, 1):
        vb.decal(roof_s_m, (s * (sign_w / 2.0 + 0.004), roof_sign_y, roof_sign_z), "-X" if s < 0 else "+X", 0.18, sign_h - 0.03, name="TaxiRoofSide")

    vb.decal(seats_m, (hw * 0.62, hl + 0.12, z0 + 0.18), "+Y", 0.20, 0.15, name="FrontSeatsBadge")
    vb.decal(seats_m, (hw * 0.62, -hl - 0.118, z0 + 0.18), "-Y", 0.20, 0.15, name="RearSeatsBadge")
    vb.decal(pf_m, (0, hl + 0.12, z0 + 0.18), "+Y", 0.46, 0.14, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.118, z0 + 0.18), "-Y", 0.46, 0.14, name="RearPlate")
    # Glowing red FOR HIRE flag cleanly mounted on lower-left windscreen
    vb.decal_tilted_front(hire_m, -hw * 0.36, hire_y + 0.01, hire_z, hire_y - 0.09, hire_z + 0.14, 0.26, name="ForHireFlag")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.02, W * 0.78, L - 0.46, 0.12, name="Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=5)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, roof_sign_z + sign_h / 2.0)


# ---------------------------------------------------------------------------
# True-Scale Ball-and-Cone Passenger (#11, 1.68m tall) for Scale Lineup
# ---------------------------------------------------------------------------
def build_scale_person(col):
    vb = VehicleBuilder(col)
    shirt_m = make_mat("PersonShirt", "#3c6e8c", rough=0.65, metal=0.0)
    skin_m = make_mat("PersonSkin", "#e6ba94", rough=0.58, metal=0.0)
    hair_m = make_mat("PersonHair", "#1e1a18", rough=0.55, metal=0.0)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.25, radius2=0.14, depth=1.18)
    bmesh.ops.translate(bm, vec=(0, 0, 0.59), verts=bm.verts)
    me = bpy.data.meshes.new("PersonCone"); bm.to_mesh(me); bm.free()
    vb._link(bpy.data.objects.new("PersonCone", me), shirt_m, smooth=True)

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=14, radius=0.24)
    bmesh.ops.translate(bm, vec=(0, 0, 1.44), verts=bm.verts)
    me = bpy.data.meshes.new("PersonHead"); bm.to_mesh(me); bm.free()
    vb._link(bpy.data.objects.new("PersonHead", me), skin_m, smooth=True)

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=0.252)
    bmesh.ops.translate(bm, vec=(0, -0.02, 1.48), verts=bm.verts)
    for v in list(bm.verts):
        if v.co.z < 1.42 and v.co.y > 0.04:
            v.co.y = 0.02
    me = bpy.data.meshes.new("PersonHair"); bm.to_mesh(me); bm.free()
    vb._link(bpy.data.objects.new("PersonHair", me), hair_m, smooth=True)
    return vb.join_all("ScalePerson_168cm")


# ---------------------------------------------------------------------------
# Studio Stage, Lighting & Generous Camera Rig
# ---------------------------------------------------------------------------
def setup_studio(scene, night=False):
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.eevee.taa_render_samples = 32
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
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=80.0)
    me = bpy.data.meshes.new("Studio_Floor"); bm.to_mesh(me); bm.free()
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
    # Bounding sphere radius with generous padding so whole vehicle + shadow always stays inside frame!
    rad = math.sqrt((L * 0.5) ** 2 + (W * 0.5) ** 2 + (H * 0.5) ** 2)
    dist = rad * 2.88
    target = (0.0, 0.0, H * 0.45)

    setup_studio(scene, night=False)
    # 38 deg off-front so BOTH the sculpted front face/emblem/LED AND the whole nearside flank read clearly!
    az_f = math.radians(38.0)
    el = math.radians(15.5)
    eye_front = (-dist * math.sin(az_f) * math.cos(el), dist * math.cos(az_f) * math.cos(el), target[2] + dist * math.sin(el))
    point_camera(cam, eye_front, target, lens=44.0)
    scene.render.filepath = str(RENDERS / f"{prefix}_front.png")
    bpy.ops.render.render(write_still=True)

    az_r = math.radians(38.0)
    eye_rear = (dist * math.sin(az_r) * math.cos(el), -dist * math.cos(az_r) * math.cos(el), target[2] + dist * math.sin(el))
    point_camera(cam, eye_rear, target, lens=44.0)
    scene.render.filepath = str(RENDERS / f"{prefix}_rear.png")
    bpy.ops.render.render(write_still=True)

    if night_pass:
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
    for m in me.materials:
        if m and "web_hex" in m:
            r, g, b = hex_u8(m["web_hex"])
            em = int(m.get("web_emit", 0))
            slot_cols.append((r, g, b, 255 if em else 0))
        elif m and m.use_nodes:
            bs = m.node_tree.nodes.get("Principled BSDF")
            c = bs.inputs["Base Color"].default_value if bs else (0.7, 0.7, 0.7, 1.0)
            slot_cols.append((int(min(1, c[0] ** (1/2.2)) * 255), int(min(1, c[1] ** (1/2.2)) * 255), int(min(1, c[2] ** (1/2.2)) * 255), 0))
        else:
            slot_cols.append((190, 190, 190, 0))

    SCALE = 2048.0
    vmap = {}
    verts_out = bytearray()
    idx_out = bytearray()
    tri_count = 0

    for lt in me.loop_triangles:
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
# Render Existing As-Is Vehicles from Repo
# ---------------------------------------------------------------------------
def render_existing_vehicles():
    stats = {}
    for key, glb_path, target_name in [
        ("current_minibus", ROOT / "assets/models/minibus.glb", None),
        ("current_deck", ROOT / "assets/city/roads/traffic.glb", "Deck"),
        ("current_taxi", ROOT / "assets/city/roads/traffic.glb", "Taxi"),
    ]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        reset_materials()
        scene = bpy.context.scene
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        if target_name:
            for o in list(meshes):
                if o.name != target_name:
                    bpy.data.objects.remove(o, do_unlink=True)
            meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        obj = bpy.context.active_object
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bb = [Vector(c) for c in obj.bound_box]
        obj.location = (-(min(v.x for v in bb)+max(v.x for v in bb))/2.0, -(min(v.y for v in bb)+max(v.y for v in bb))/2.0, -min(v.z for v in bb))
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        st = measure_obj(obj)
        stats[key] = st

        cd = bpy.data.cameras.new("Cam")
        cam = bpy.data.objects.new("Cam", cd)
        scene.collection.objects.link(cam)
        scene.camera = cam
        render_object_views(scene, cam, obj, key, st["length_m"], st["width_m"], st["height_m"], night_pass=False)
        print(f"Rendered As-Is {key}: {st}")
    return stats


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    all_stats = {}
    all_stats.update(render_existing_vehicles())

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
        ("k1", build_double_decker), ("k2", build_double_decker), ("k3", build_double_decker),
        ("b1", build_double_decker), ("b2", build_double_decker), ("b3", build_double_decker),
        ("t1", build_taxi), ("t2", build_taxi), ("t3", build_taxi),
    ]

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
        print(f"Built {vid}: {all_stats[vid]}")

    for vid, (obj, L, W, H) in built.items():
        render_object_views(scene, cam, obj, vid, L, W, H, night_pass=True)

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

    # FLEET SCALE LINEUP (Wide 3/4 + True Orthographic Side Elevation)
    lineup_col = bpy.data.collections.new("Fleet_Lineup")
    scene.collection.children.link(lineup_col)

    bpy.ops.import_scene.gltf(filepath=str(ROOT / "assets/models/minibus.glb"))
    old_meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Mock_") and not o.name.startswith("Studio_")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in old_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = old_meshes[0]
    bpy.ops.object.join()
    old_bus = bpy.context.active_object
    old_bus.name = "AsIs_Minibus_Ref"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bb = [Vector(c) for c in old_bus.bound_box]
    old_bus.location = (-(min(v.x for v in bb)+max(v.x for v in bb))/2, -(min(v.y for v in bb)+max(v.y for v in bb))/2, -min(v.z for v in bb))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    person = build_scale_person(lineup_col)

    # Row arranged along X, all fronts aligned cleanly at y = +L/2 (front bumpers flush at y=+4.5!)
    lineup_items = [
        (person, -10.8, 3.8),
        (built["t1"][0], -8.4, 2.2),
        (built["t2"][0], -5.7, 2.2),
        (built["m1"][0], -2.6, 1.0),
        (old_bus, 1.0, 1.2),
        (built["b1"][0], 5.1, -1.5),
        (built["k1"][0], 9.2, -1.5),
    ]
    for obj, x, y in lineup_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)

    setup_studio(scene, night=False)
    scene.render.resolution_x = 1520
    scene.render.resolution_y = 640
    point_camera(cam, (-14.5, 24.5, 6.2), (-0.4, 0.0, 1.85), lens=38.0)
    scene.render.filepath = str(RENDERS / "fleet_lineup.png")
    bpy.ops.render.render(write_still=True)

    # True Side Elevation Scale Comparison (all completely inside frame!)
    for obj, _, _ in lineup_items:
        obj.hide_viewport = True
        obj.hide_render = True
    side_items = [
        (person, 0.0, 16.5),
        (built["t1"][0], 0.0, 12.6),
        (built["t2"][0], 0.0, 6.6),
        (built["m1"][0], 0.0, -0.8),
        (old_bus, 0.0, -8.8),
        (built["k1"][0], 0.0, -19.2),
    ]
    for obj, x, y in side_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 400
    point_camera(cam, (-28.0, -4.0, 2.3), (0.0, -4.0, 2.3), ortho_scale=46.5)
    scene.render.filepath = str(RENDERS / "fleet_side.png")
    bpy.ops.render.render(write_still=True)

    # 4x3 gallery arrangement inside vehicle_mocks.blend
    old_bus.hide_viewport = True
    person.location = (-8.5, 16.0, 0.0)
    grid_rows = [["m1", "m2", "m3"], ["k1", "k2", "k3"], ["b1", "b2", "b3"], ["t1", "t2", "t3"]]
    for ri, row in enumerate(grid_rows):
        for ci, vid in enumerate(row):
            obj = built[vid][0]
            obj.hide_viewport = False
            obj.hide_render = False
            obj.location = ((ci - 1) * 5.2, (1.5 - ri) * 14.5, 0.0)

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "vehicle_mocks.blend"))
    (OUT / "stats.json").write_text(json.dumps(all_stats, indent=2))
    (OUT / "meshes_webgl.json").write_text(json.dumps(webgl_data))
    print("ALL DONE!", OUT)


if __name__ == "__main__":
    main()
