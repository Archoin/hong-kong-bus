"""Build and render 12 original, trademark-safe Hong Kong 3D vehicle mocks in Blender 5.2 LTS.

Run:
  blender --background --python tools/vehicles/build_vehicle_mocks.py

Optional environment overrides for fast iteration:
  VEHICLE_ONLY=m1,k1,b3,t2   Build & render only selected variant IDs (skips lineup/blend save)
  SKIP_EXISTING=1            Skip re-rendering As-Is repo vehicles
  RENDER_SAMPLES=16          Override EEVEE TAA sample count (default 32)
  RENDER_RES=768x480         Override WxH render resolution (default 1024x640)
  SKIP_NIGHT=1               Skip night pass during quick geometry checks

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
import os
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
    m["web_skip"] = 0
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
    m["web_skip"] = 0
    MAT_CACHE[name] = m
    return m


def make_decal_mat(name, img_path, rough=0.28, emit_day=0.0, emit_night=0.0, fallback_hex="#e6e6e6", alpha=False):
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
    if alpha:
        nt.links.new(tex.outputs["Alpha"], bs.inputs["Alpha"])
        spec = bs.inputs.get("Specular IOR Level")
        if spec:
            spec.default_value = 0.0
        bs.inputs["Roughness"].default_value = 0.75
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        if hasattr(m, "use_transparent_shadow"):
            m.use_transparent_shadow = True
    if emit_day > 0 or emit_night > 0:
        nt.links.new(tex.outputs["Color"], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = emit_day
        NIGHT_EMISSIVES.append((m, emit_day, emit_night, None))
    m["web_hex"] = fallback_hex
    m["web_emit"] = 1 if emit_night > 0.6 else 0
    m["web_skip"] = 1 if alpha else 0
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
        "white_roof": make_mat("WhiteRoof", "#eceee8", rough=0.26, metal=0.05, coat=0.72),
        "silver_roof": make_mat("SilverRoof", "#c7ced4", rough=0.24, metal=0.48, coat=0.78),
        "wheel_well": make_mat("WheelWell", "#0e1013", rough=0.92, metal=0.0),
    }


# ---------------------------------------------------------------------------
# Conformal Hull Profile & Bilinear Surface Helpers
# ---------------------------------------------------------------------------
def bilerp(bl, br, tr, tl, u, v):
    """Bilinear interpolation on quad (bl, br, tr, tl) for u in [0,1] (L->R), v in [0,1] (B->T)."""
    bot = bl.lerp(br, u)
    top = tl.lerp(tr, u)
    return bot.lerp(top, v)


def face_normal(bl, br, tr, tl):
    """Outward unit normal for counter-clockwise quad (bl, br, tr, tl)."""
    n = (br - bl).cross(tl - bl)
    if n.length < 1e-8:
        n = (tr - br).cross(tl - tr)
    return n.normalized()


class HullProfile:
    """Exact piecewise-linear sampler for a lofted vehicle hull station list.

    Guarantees that every livery band, lower skirt, waist stripe, door panel, and
    window surround conforms to the hull's exact tapered nose/tail and side tumblehome
    with zero overhanging corners or unaligned steps.
    """

    def __init__(self, stations):
        self.stations = stations
        self.y_min = stations[0][0]
        self.y_max = stations[-1][0]

    def eval_pts(self, y):
        if y <= self.stations[0][0]:
            return list(self.stations[0][1])
        if y >= self.stations[-1][0]:
            return list(self.stations[-1][1])
        for i in range(len(self.stations) - 1):
            y0, p0 = self.stations[i]
            y1, p1 = self.stations[i + 1]
            if y0 <= y <= y1:
                t = 0.0 if abs(y1 - y0) < 1e-8 else (y - y0) / (y1 - y0)
                return [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(p0, p1)]
        return list(self.stations[-1][1])

    def x_at(self, y, z):
        """Return exact outer half-width x >= 0 on the side flank at (y, z)."""
        pts = self.eval_pts(y)
        side = pts[1:-1] if len(pts) > 2 else pts
        if z <= side[0][1]:
            return side[0][0]
        if z >= side[-1][1]:
            return side[-1][0]
        for i in range(len(side) - 1):
            x0, z0 = side[i]
            x1, z1 = side[i + 1]
            if z0 <= z <= z1:
                if abs(z1 - z0) < 1e-8:
                    return max(x0, x1)
                t = (z - z0) / (z1 - z0)
                return x0 + (x1 - x0) * t
        return side[-1][0]

    def y_samples(self, y0, y1):
        ys = [y0]
        for sy, _ in self.stations:
            if y0 + 1e-4 < sy < y1 - 1e-4:
                ys.append(sy)
        ys.append(y1)
        return ys

    def band_stations(self, y0, y1, z_bot, z_top, x_off=0.006, z_mids=(), wrap_front=False, wrap_rear=False):
        """Slice a watertight conformal loft station list from this hull between [y0, y1] and [z_bot, z_top]."""
        zs = [z_bot] + [zm for zm in z_mids if z_bot + 1e-4 < zm < z_top - 1e-4] + [z_top]
        ys = self.y_samples(y0, y1)
        out = []
        for idx, y in enumerate(ys):
            y_emit = y
            if idx == 0 and wrap_rear and y <= self.y_min + 1e-3:
                y_emit = y - x_off
            elif idx == len(ys) - 1 and wrap_front and y >= self.y_max - 1e-3:
                y_emit = y + x_off
            half = [(0.0, zs[0])]
            for z in zs:
                half.append((self.x_at(y, z) + x_off, z))
            half.append((0.0, zs[-1]))
            out.append((y_emit, half))
        return out


# ---------------------------------------------------------------------------
# Sculptural Geometry Builder (Bmesh lofts, conformal bands, panels, decals)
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

    def conformal_wrap(self, mat, profile, y0, y1, z_bot, z_top, x_off=0.006, z_mids=(),
                       wrap_front=True, wrap_rear=True, bevel=0.006, name="ConformalWrap"):
        """Wrap a closed conformal livery/skirt/band seamlessly around a HullProfile."""
        st = profile.band_stations(y0, y1, z_bot, z_top, x_off=x_off, z_mids=z_mids,
                                   wrap_front=wrap_front, wrap_rear=wrap_rear)
        return self.loft(mat, st, bevel=bevel, name=name)

    def conformal_side_strip(self, mat, profile, side, y0, y1, z_bot, z_top, x_off=0.006,
                             inset=0.014, z_mids=(), bevel=0.0, name="SideStrip"):
        """Build a watertight conformal strip hugging one side (side=-1 or +1) of a HullProfile.

        Automatically samples all interior Z breakpoints of the HullProfile inside (z_bot, z_top)
        so strips never cut linearly through lower rocker or shoulder chamfers.
        """
        ys = profile.y_samples(y0, y1)
        auto_z = []
        for _, pts in profile.stations:
            for _, pz in pts[1:-1]:
                if z_bot + 1e-4 < pz < z_top - 1e-4:
                    auto_z.append(pz)
        merged_z = sorted(set([round(z, 5) for z in list(z_mids) + auto_z if z_bot + 1e-4 < z < z_top - 1e-4]))
        zs = [z_bot] + merged_z + [z_top]
        bm = bmesh.new()
        rings = []
        for y in ys:
            ring = []
            # Outer profile bottom -> top, then inner profile top -> bottom
            for z in zs:
                ring.append(bm.verts.new((side * (profile.x_at(y, z) + x_off), y, z)))
            for z in reversed(zs):
                ring.append(bm.verts.new((side * max(0.0, profile.x_at(y, z) - inset), y, z)))
            rings.append(ring)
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
        return self._link(obj, mat, bevel=bevel)

    def profile_strip(self, mat, side, y0, y1, xz_pts, x_off=0.008, inset=0.014, name="ProfileStrip"):
        """Build ONE continuous watertight multi-segment panel from explicit (x, z) side profile points."""
        bm = bmesh.new()
        rings = []
        for y in (y0, y1):
            ring = []
            for x, z in xz_pts:
                ring.append(bm.verts.new((side * (x + x_off), y, z)))
            for x, z in reversed(xz_pts):
                ring.append(bm.verts.new((side * max(0.0, x - inset), y, z)))
            rings.append(ring)
        n = len(rings[0])
        r0, r1 = rings[0], rings[1]
        for j in range(n):
            jn = (j + 1) % n
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat)

    def surface_panel(self, mat, p00, p10, p11, p01, proud=0.005, thickness=0.012, bevel=0.0, name="SurfacePanel"):
        """Place a watertight thin solid panel flush on the plane of quad (p00, p10, p11, p01)."""
        p00, p10, p11, p01 = Vector(p00), Vector(p10), Vector(p11), Vector(p01)
        n = face_normal(p00, p10, p11, p01)
        front = [p + n * proud for p in (p00, p10, p11, p01)]
        back = [p + n * (proud - thickness) for p in (p00, p10, p11, p01)]
        bm = bmesh.new()
        fv = [bm.verts.new(p) for p in front]
        bv = [bm.verts.new(p) for p in back]
        bm.faces.new(fv)
        bm.faces.new(list(reversed(bv)))
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((bv[j], bv[jn], fv[jn], fv[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        return self._link(obj, mat, bevel=bevel)

    def face_inset_panel(self, mat, bl, br, tr, tl, u0, u1, v0, v1, proud=0.005, thickness=0.012, bevel=0.0, name="InsetPanel"):
        """Place a surface panel directly on sub-rectangle [u0,u1]x[v0,v1] of quad (bl, br, tr, tl)."""
        p00 = bilerp(bl, br, tr, tl, u0, v0)
        p10 = bilerp(bl, br, tr, tl, u1, v0)
        p11 = bilerp(bl, br, tr, tl, u1, v1)
        p01 = bilerp(bl, br, tr, tl, u0, v1)
        return self.surface_panel(mat, p00, p10, p11, p01, proud=proud, thickness=thickness, bevel=bevel, name=name)

    def surface_decal(self, mat, p00, p10, p11, p01, proud=0.006, flip_u=False, name="SurfaceDecal"):
        """Place a UV-mapped decal quad parallel to and proud of arbitrary 3D quad (p00, p10, p11, p01)."""
        p00, p10, p11, p01 = Vector(p00), Vector(p10), Vector(p11), Vector(p01)
        n = face_normal(p00, p10, p11, p01)
        pts = [tuple(p + n * proud) for p in (p00, p10, p11, p01)]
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

    def face_decal(self, mat, bl, br, tr, tl, u0, u1, v0, v1, proud=0.008, flip_u=False, name="FaceDecal"):
        """Place a UV-mapped decal on sub-rectangle [u0,u1]x[v0,v1] of quad (bl, br, tr, tl)."""
        p00 = bilerp(bl, br, tr, tl, u0, v0)
        p10 = bilerp(bl, br, tr, tl, u1, v0)
        p11 = bilerp(bl, br, tr, tl, u1, v1)
        p01 = bilerp(bl, br, tr, tl, u0, v1)
        return self.surface_decal(mat, p00, p10, p11, p01, proud=proud, flip_u=flip_u, name=name)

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
        tire_outer = cx + side * (width * 0.50)
        self.cyl_x(mats["rubber"], cx, y, r, r, width, segs=24, bevel=min(0.025, r * 0.06), name="Tire")
        # Alloy rim sits cleanly proud of the tire sidewall regardless of tire width!
        rim_face = tire_outer + side * 0.004
        self.cyl_x(mats["alloy"], rim_face - side * 0.024, y, r, r * 0.64, 0.052, segs=20, bevel=0.007, name="Rim")
        self.cyl_x(mats["trim"], rim_face - side * 0.008, y, r, r * 0.49, 0.026, segs=18, name="RimInner")
        for k in range(spoke_count):
            ang = 2 * math.pi * k / spoke_count
            sy = y + math.cos(ang) * r * 0.27
            sz = r + math.sin(ang) * r * 0.27
            self.box(mats["alloy"], rim_face + side * 0.002, sy, sz, 0.020, r * 0.44, r * 0.11, rot=(ang, 0, 0), name="Spoke")
        self.cyl_x(mats["chrome"], rim_face + side * 0.006, y, r, r * 0.16, 0.024, segs=14, name="Hub")
        # Wheel well bottom stays strictly above z = 0 so z_min == 0.000
        self.cyl_x(mats["wheel_well"], cx - side * 0.05, y, r + r * 0.08, r * 1.06, width * 1.12, segs=18, name="Well")

    def wheel_pair(self, mats, half_w, y, r, width, spoke_count=5):
        for s in (-1, 1):
            self.wheel(mats, s, s * (half_w - 0.008), y, r, width, spoke_count=spoke_count)

    def decal(self, mat, center, normal_axis, u_len, v_len, flip_u=False, name="Decal"):
        """Axis-aligned UV-mapped planar decal quad."""
        cx, cy, cz = center
        hu, hv = u_len / 2.0, v_len / 2.0
        if normal_axis == "+Y":
            pts = [(cx + hu, cy, cz - hv), (cx - hu, cy, cz - hv), (cx - hu, cy, cz + hv), (cx + hu, cy, cz + hv)]
        elif normal_axis == "-Y":
            pts = [(cx - hu, cy, cz - hv), (cx + hu, cy, cz - hv), (cx + hu, cy, cz + hv), (cx - hu, cy, cz + hv)]
        elif normal_axis == "-X":
            pts = [(cx, cy + hu, cz - hv), (cx, cy - hu, cz - hv), (cx, cy - hu, cz + hv), (cx, cy + hu, cz + hv)]
        elif normal_axis == "+X":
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
        cant_m = make_decal_mat("M1_Cant", DECALS / "cantrail_red.png", fallback_hex="#bd1c24", alpha=True)
        fare_m = make_decal_mat("M1_Fare", DECALS / "fare_m1.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8")
        pf_m = make_decal_mat("M1_PF", DECALS / "plate_m1_f.png", fallback_hex="#f0f0e8")
        pr_m = make_decal_mat("M1_PR", DECALS / "plate_m1_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
        badge_m = make_decal_mat("M1_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830")
    elif variant == "m2":
        # Chunky Tilt-Shift Retro Hero (6.24m x 2.24m x 2.74m roof, chrome bumper, twin round lamps)
        L, W, H_belt, H_roof = 6.24, 2.24, 1.48, 2.74
        r_wheel, w_wheel, axles = 0.39, 0.27, [-1.68, 1.72]
        body_m = make_mat("M2_Cream", "#f4dc94", rough=0.20, coat=0.92)
        roof_m = make_mat("M2_Red", "#cc222a", rough=0.18, coat=0.92)
        bumper_m = mats["chrome"]
        dest_m = make_decal_mat("M2_Dest", DECALS / "dest_m2.png", emit_day=0.35, emit_night=1.35, fallback_hex="#f4f0e0")
        cant_m = make_decal_mat("M2_Cant", DECALS / "cantrail_red.png", fallback_hex="#cc222a", alpha=True)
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
        cant_m = make_decal_mat("M3_Cant", DECALS / "cantrail_green.png", fallback_hex="#137e50", alpha=True)
        fare_m = make_decal_mat("M3_Fare", DECALS / "fare_m3.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8")
        pf_m = make_decal_mat("M3_PF", DECALS / "plate_m3_f.png", fallback_hex="#f0f0e8")
        pr_m = make_decal_mat("M3_PR", DECALS / "plate_m3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
        badge_m = make_decal_mat("M3_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830")

    hw = W / 2.0
    hl = L / 2.0
    z0 = 0.36 if variant != "m3" else 0.30
    h_cant = H_roof - (0.34 if variant == "m2" else 0.30)
    nose_rake = 0.28 if variant == "m3" else (0.17 if variant == "m2" else 0.15)
    rear_rake = 0.05

    # Tight automotive corner curves so A-pillars & D-pillars stay slim (~11 cm) with clear driver mirror sightlines!
    y_back_st = -hl + 0.11
    y_front_st = hl - 0.09
    roof_front = hl - nose_rake
    roof_rear = -hl + rear_rake
    y_roof_f_in = roof_front - 0.09
    hw_belt_f = hw * 0.955
    hw_belt_r = hw * 0.96
    hw_cant = hw * 0.91
    hw_cant_f = hw * 0.885
    hw_cant_r = hw * 0.89

    # 1. Lower Hull (z0 -> H_belt)
    lower_stations = [
        (-hl, [(0.0, z0 + 0.05), (hw * 0.93, z0 + 0.05), (hw_belt_r, z0 + 0.26), (hw_belt_r, H_belt), (0.0, H_belt)]),
        (y_back_st, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.26), (hw, H_belt), (0.0, H_belt)]),
        (y_front_st, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.26), (hw, H_belt), (0.0, H_belt)]),
        (hl - 0.04, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.985, z0 + 0.28), (hw * 0.985, H_belt), (0.0, H_belt)]),
        (hl, [(0.0, z0 + 0.06), (hw * 0.91, z0 + 0.06), (hw_belt_f, z0 + 0.30), (hw_belt_f, H_belt), (0.0, H_belt)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(body_m, lower_stations, bevel=0.040 if variant == "m2" else 0.028, name="LowerHull")

    # 2. Unified Upper Cabin Body Shell (H_belt -> h_cant, EXACT shared edge coordinates at H_belt & h_cant!)
    bm = bmesh.new()
    u_bot_pts = [
        (hw_belt_r, -hl, H_belt - 0.005),
        (hw, y_back_st, H_belt - 0.005),
        (hw, y_front_st, H_belt - 0.005),
        (hw_belt_f, hl, H_belt - 0.005),
        (-hw_belt_f, hl, H_belt - 0.005),
        (-hw, y_front_st, H_belt - 0.005),
        (-hw, y_back_st, H_belt - 0.005),
        (-hw_belt_r, -hl, H_belt - 0.005),
    ]
    u_top_pts = [
        (hw_cant_r, roof_rear, h_cant + 0.005),
        (hw_cant, y_back_st, h_cant + 0.005),
        (hw_cant, y_roof_f_in, h_cant + 0.005),
        (hw_cant_f, roof_front, h_cant + 0.005),
        (-hw_cant_f, roof_front, h_cant + 0.005),
        (-hw_cant, y_roof_f_in, h_cant + 0.005),
        (-hw_cant, y_back_st, h_cant + 0.005),
        (-hw_cant_r, roof_rear, h_cant + 0.005),
    ]
    r_bot = [bm.verts.new(p) for p in u_bot_pts]
    r_top = [bm.verts.new(p) for p in u_top_pts]
    for j in range(8):
        jn = (j + 1) % 8
        bm.faces.new((r_bot[j], r_bot[jn], r_top[jn], r_top[j]))
    bm.faces.new(list(reversed(r_bot)))
    bm.faces.new(r_top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("UpperCabShell")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("UpperCabShell", me), body_m, bevel=0.020 if variant != "m2" else 0.028)

    # 3. Seamless Roof Cap starting at the EXACT top ring of UpperCabShell (h_cant -> H_roof!)
    hw_crown = hw * 0.62
    hw_cant_mid = hw * 0.85
    roof_stations = [
        (roof_rear, [(0.0, h_cant), (hw_cant_r, h_cant), (hw_cant_r * 0.93, H_roof - 0.07), (hw_crown * 0.88, H_roof - 0.01), (0.0, H_roof - 0.005)]),
        (y_back_st, [(0.0, h_cant), (hw_cant, h_cant), (hw_cant_mid, H_roof - 0.06), (hw_crown, H_roof), (0.0, H_roof)]),
        (y_roof_f_in, [(0.0, h_cant), (hw_cant, h_cant), (hw_cant_mid, H_roof - 0.06), (hw_crown, H_roof), (0.0, H_roof)]),
        (roof_front, [(0.0, h_cant), (hw_cant_f, h_cant), (hw_cant_f * 0.92, H_roof - 0.08), (hw_crown * 0.80, H_roof - 0.02), (0.0, H_roof - 0.015)]),
    ]
    vb.loft(roof_m, roof_stations, bevel=0.032 if variant != "m2" else 0.044, name="RoofCap")

    # 4. Exact Conformal Windscreen (wide -> slim ~11 cm A-pillars!), Rear Window & Raked-Front Side Glazing!
    f_bl = Vector((hw_belt_f, hl, H_belt))
    f_br = Vector((-hw_belt_f, hl, H_belt))
    f_tr = Vector((-hw_cant_f, roof_front, h_cant))
    f_tl = Vector((hw_cant_f, roof_front, h_cant))
    vb.face_inset_panel(mats["glass_dark"], f_bl, f_br, f_tr, f_tl, 0.028, 0.972, 0.03, 0.95, proud=0.006, thickness=0.014, bevel=0.004, name="FrontWindscreen")

    r_bl = Vector((-hw_belt_r, -hl, H_belt))
    r_br = Vector((hw_belt_r, -hl, H_belt))
    r_tr = Vector((hw_cant_r, roof_rear, h_cant))
    r_tl = Vector((-hw_cant_r, roof_rear, h_cant))
    vb.face_inset_panel(mats["glass"], r_bl, r_br, r_tr, r_tl, 0.055, 0.945, 0.04, 0.93, proud=0.006, thickness=0.014, bevel=0.004, name="RearWindow")

    # Exact side tumblehome X(z) & raked front A-pillar edge Y_front(z) on straight side flank
    def side_x(z):
        t = max(0.0, min(1.0, (z - H_belt) / (h_cant - H_belt)))
        return hw + (hw_cant - hw) * t

    def side_y_front(z):
        t = max(0.0, min(1.0, (z - H_belt) / (h_cant - H_belt)))
        return (y_front_st + (y_roof_f_in - y_front_st) * t) - 0.015

    door_y = 0.72 if variant != "m2" else 0.54
    door_w = 0.96
    door_y0 = door_y - door_w * 0.5
    door_y1 = door_y + door_w * 0.5
    y_side_r = y_back_st + 0.03

    for s in (-1, 1):
        # Supports optional raked front edge (yb_bot, yb_top) so front glass runs parallel to slim A-pillar!
        if s < 0:
            def mk_side_quad(ya, yb_bot, za, zb, yb_top=None):
                ybt = yb_bot if yb_top is None else yb_top
                return (Vector((-side_x(za), yb_bot, za)), Vector((-side_x(za), ya, za)),
                        Vector((-side_x(zb), ya, zb)), Vector((-side_x(zb), ybt, zb)))
        else:
            def mk_side_quad(ya, yb_bot, za, zb, yb_top=None):
                ybt = yb_bot if yb_top is None else yb_top
                return (Vector((side_x(za), ya, za)), Vector((side_x(za), yb_bot, za)),
                        Vector((side_x(zb), ybt, zb)), Vector((side_x(zb), ya, zb)))

        z_gl_bot = H_belt + 0.03
        z_gl_top = h_cant - 0.04
        z_trans = H_belt + (h_cant - H_belt) * 0.68
        yf_bot = side_y_front(z_gl_bot)
        yf_top = side_y_front(z_gl_top)
        yf_tr_b = side_y_front(z_trans - 0.014)
        yf_tr_t = side_y_front(z_trans + 0.014)

        if s > 0:
            # Offside (+X): full length up to slim raked A-pillar so driver has clear mirror sightline!
            n_bays = 5 if variant != "m2" else 4
            vb.surface_panel(mats["glass"], *mk_side_quad(y_side_r, yf_bot, z_gl_bot, z_gl_top, yb_top=yf_top),
                             proud=0.006, thickness=0.014, name="OffsideGlass")
            for i in range(1, n_bays):
                yp = y_side_r + (yf_top - y_side_r) * i / n_bays
                vb.surface_panel(mats["trim"], *mk_side_quad(yp - 0.022, yp + 0.022, z_gl_bot - 0.01, z_gl_top + 0.01),
                                 proud=0.011, thickness=0.012, name="OffsideMullion")
            vb.surface_panel(mats["trim"], *mk_side_quad(y_side_r, yf_tr_b, z_trans - 0.014, z_trans + 0.014, yb_top=yf_tr_t),
                             proud=0.010, thickness=0.010, name="OffsideTransom")
        else:
            # Nearside (-X): rear windows behind door + wide front passenger window up to slim raked A-pillar!
            n_rear = 3 if variant != "m2" else 2
            rear_end = door_y0 - 0.045
            vb.surface_panel(mats["glass"], *mk_side_quad(y_side_r, rear_end, z_gl_bot, z_gl_top),
                             proud=0.006, thickness=0.014, name="NearsideGlassRear")
            for i in range(1, n_rear):
                yp = y_side_r + (rear_end - y_side_r) * i / n_rear
                vb.surface_panel(mats["trim"], *mk_side_quad(yp - 0.022, yp + 0.022, z_gl_bot - 0.01, z_gl_top + 0.01),
                                 proud=0.011, thickness=0.012, name="NearsideMullion")
            vb.surface_panel(mats["trim"], *mk_side_quad(y_side_r, rear_end, z_trans - 0.014, z_trans + 0.014),
                             proud=0.010, thickness=0.010, name="NearsideTransomRear")

            front_start = door_y1 + 0.045
            vb.surface_panel(mats["glass"], *mk_side_quad(front_start, yf_bot, z_gl_bot, z_gl_top, yb_top=yf_top),
                             proud=0.006, thickness=0.014, name="NearsideGlassFront")
            # Vertical cab divider behind front passenger seat + horizontal transom bar
            yp_cab = (front_start + yf_top) * 0.5
            vb.surface_panel(mats["trim"], *mk_side_quad(yp_cab - 0.022, yp_cab + 0.022, z_gl_bot - 0.01, z_gl_top + 0.01),
                             proud=0.011, thickness=0.012, name="NearsideCabMullion")
            vb.surface_panel(mats["trim"], *mk_side_quad(front_start, yf_tr_b, z_trans - 0.014, z_trans + 0.014, yb_top=yf_tr_t),
                             proud=0.010, thickness=0.010, name="NearsideTransomFront")

        # 5. Conformal Sloped Cantrail Text directly on the sloped flank of RoofCap
        cant_ya = y_back_st + 0.25
        cant_yb = y_roof_f_in - 0.20
        z_c0 = h_cant + 0.035
        z_c1 = H_roof - 0.085
        x_c0 = hw_cant + (hw_cant_mid - hw_cant) * ((z_c0 - h_cant) / (H_roof - 0.06 - h_cant))
        x_c1 = hw_cant + (hw_cant_mid - hw_cant) * ((z_c1 - h_cant) / (H_roof - 0.06 - h_cant))
        if s < 0:
            c_pts = (Vector((-x_c0, cant_yb, z_c0)), Vector((-x_c0, cant_ya, z_c0)),
                     Vector((-x_c1, cant_ya, z_c1)), Vector((-x_c1, cant_yb, z_c1)))
        else:
            c_pts = (Vector((x_c0, cant_ya, z_c0)), Vector((x_c0, cant_yb, z_c0)),
                     Vector((x_c1, cant_yb, z_c1)), Vector((x_c1, cant_ya, z_c1)))
        vb.surface_decal(cant_m, *c_pts, proud=0.006, name="CantrailText")

    # 6. Unified Continuous Conformal Bi-Fold Nearside Door (ZERO penetrating triangles, NO external yellow bar!)
    # Follows the EXACT 4-point cross-section: step top -> rocker crease (z0+0.26) -> beltline -> upper tumblehome!
    z_door_bot = z0 + 0.055
    z_door_rock = z0 + 0.26
    z_door_top = h_cant - 0.03
    door_prof_pts = [
        (lower_prof.x_at(door_y, z_door_bot), z_door_bot),
        (hw, z_door_rock),
        (hw, H_belt),
        (side_x(z_door_top), z_door_top),
    ]
    # Single continuous cream/ivory door panel from step to header (zero seam/kink at H_belt!)
    vb.profile_strip(body_m, -1, door_y0, door_y1, door_prof_pts, x_off=0.009, inset=0.016, name="DoorPanel")
    # Continuous full-height dark rubber perimeter edges (rear, front, top) + center bi-fold seam!
    vb.profile_strip(mats["trim"], -1, door_y0 - 0.016, door_y0, door_prof_pts, x_off=0.012, inset=0.012, name="DoorEdgeR")
    vb.profile_strip(mats["trim"], -1, door_y1, door_y1 + 0.016, door_prof_pts, x_off=0.012, inset=0.012, name="DoorEdgeF")
    vb.profile_strip(mats["trim"], -1, door_y0 - 0.016, door_y1 + 0.016,
                     [(side_x(z_door_top - 0.016), z_door_top - 0.016), (side_x(z_door_top), z_door_top)],
                     x_off=0.012, inset=0.012, name="DoorEdgeTop")
    vb.profile_strip(mats["trim"], -1, door_y - 0.013, door_y + 0.013, door_prof_pts, x_off=0.014, inset=0.010, name="DoorSeam")
    # Twin tall upper bi-fold glass panes cleanly proud of DoorPanel and flush with the center seam
    door_glass_pts = [(side_x(H_belt + 0.05), H_belt + 0.05), (side_x(z_door_top - 0.05), z_door_top - 0.05)]
    for ly0, ly1 in ((door_y0 + 0.055, door_y - 0.024), (door_y + 0.024, door_y1 - 0.055)):
        vb.profile_strip(mats["glass"], -1, ly0, ly1, door_glass_pts, x_off=0.013, inset=0.010, name="DoorGlassLeaf")
    # Flush recessed door step meeting DoorPanel cleanly at z_door_bot
    vb.box(mats["trim"], -hw + 0.02, door_y, z0 + 0.02, 0.09, door_w + 0.04, 0.07, bevel=0.008, name="DoorStep")

    # 7. Conformal Waist Band & Livery Stripes (ZERO overhanging corners, cleanly interrupted at door & kerb-view!)
    wb_bot, wb_top = H_belt - 0.12, H_belt - 0.02
    # Offside full continuous wrap + rear wrap + front wrap (strictly conformal to LowerHull!)
    vb.conformal_side_strip(roof_m, lower_prof, +1, -hl, hl, wb_bot, wb_top, x_off=0.007, z_mids=(z0 + 0.26,), name="WaistOffside")
    # Rear face waist bar (exact width at -hl)
    vb.box(roof_m, 0.0, -hl - 0.004, (wb_bot + wb_top) * 0.5, hw_belt_r * 2.0 + 0.014, 0.014, wb_top - wb_bot, name="WaistRear")
    # Front face waist bar (exact width at +hl)
    vb.box(roof_m, 0.0, hl + 0.004, (wb_bot + wb_top) * 0.5, hw_belt_f * 2.0 + 0.014, 0.014, wb_top - wb_bot, name="WaistFront")

    # Nearside kerb-view window (M1/M2) placed cleanly below front half of passenger window!
    kv_y1 = y_front_st - 0.06
    kv_y0 = max(door_y1 + 0.36, kv_y1 - 0.64)
    if variant in ("m1", "m2") and kv_y1 - kv_y0 > 0.36:
        # Nearside waist band cleanly interrupted by door AND kerb-view window!
        vb.conformal_side_strip(roof_m, lower_prof, -1, -hl, door_y0 - 0.02, wb_bot, wb_top, x_off=0.007, name="WaistNS_Rear")
        vb.conformal_side_strip(roof_m, lower_prof, -1, door_y1 + 0.02, kv_y0 - 0.03, wb_bot, wb_top, x_off=0.007, name="WaistNS_Mid")
        vb.conformal_side_strip(roof_m, lower_prof, -1, kv_y1 + 0.03, hl, wb_bot, wb_top, x_off=0.007, name="WaistNS_Front")
        # Flush KerbView Window directly below front passenger glass
        vb.conformal_side_strip(mats["trim"], lower_prof, -1, kv_y0, kv_y1, H_belt - 0.30, H_belt - 0.01, x_off=0.008, name="KerbViewFrame")
        vb.conformal_side_strip(mats["glass_dark"], lower_prof, -1, kv_y0 + 0.035, kv_y1 - 0.035, H_belt - 0.265, H_belt - 0.04, x_off=0.012, name="KerbViewGlass")
    else:
        vb.conformal_side_strip(roof_m, lower_prof, -1, -hl, door_y0 - 0.02, wb_bot, wb_top, x_off=0.007, name="WaistNS_Rear")
        vb.conformal_side_strip(roof_m, lower_prof, -1, door_y1 + 0.02, hl, wb_bot, wb_top, x_off=0.007, name="WaistNS_Front")

    if variant == "m2":
        # Retro lower red stripe cleanly between wheel arches, pausing for the nearside door!
        r_start = axles[0] + r_wheel + 0.14
        r_end = axles[1] - r_wheel - 0.14
        vb.conformal_side_strip(roof_m, lower_prof, +1, r_start, r_end, z0 + 0.12, z0 + 0.25, x_off=0.007, name="RetroBandOff")
        if door_y0 - 0.04 > r_start + 0.20:
            vb.conformal_side_strip(roof_m, lower_prof, -1, r_start, door_y0 - 0.04, z0 + 0.12, z0 + 0.25, x_off=0.007, name="RetroBandNS")
    elif variant == "m3":
        # EV mint accent stripe strictly conformal below waist band, wrapping cleanly around front & rear!
        ev_bot, ev_top = H_belt - 0.19, H_belt - 0.14
        vb.conformal_side_strip(ev_accent, lower_prof, +1, -hl, hl, ev_bot, ev_top, x_off=0.007, name="EVStripeOff")
        vb.conformal_side_strip(ev_accent, lower_prof, -1, -hl, door_y0 - 0.02, ev_bot, ev_top, x_off=0.007, name="EVStripeNS_R")
        vb.conformal_side_strip(ev_accent, lower_prof, -1, door_y1 + 0.02, hl, ev_bot, ev_top, x_off=0.007, name="EVStripeNS_F")
        vb.box(ev_accent, 0.0, -hl - 0.004, (ev_bot + ev_top) * 0.5, hw_belt_r * 2.0 + 0.014, 0.014, ev_top - ev_bot, name="EVStripeRear")
        vb.box(ev_accent, 0.0, hl + 0.004, (ev_bot + ev_top) * 0.5, hw_belt_f * 2.0 + 0.014, 0.014, ev_top - ev_bot, name="EVStripeFront")

    # Wheelbase-only side rocker sills (neatly clearing tires!)
    mid_sill_y0 = axles[0] + r_wheel + 0.16
    mid_sill_y1 = axles[1] - r_wheel - 0.16
    vb.box(mats["bumper_dark"], hw - 0.015, (mid_sill_y0 + mid_sill_y1) * 0.5, z0 + 0.045, 0.06, mid_sill_y1 - mid_sill_y0, 0.09, bevel=0.012, name="SideSillOff")
    if door_y0 - 0.04 > mid_sill_y0 + 0.10:
        vb.box(mats["bumper_dark"], -hw + 0.015, (mid_sill_y0 + door_y0 - 0.04) * 0.5, z0 + 0.045, 0.06, (door_y0 - 0.04) - mid_sill_y0, 0.09, bevel=0.012, name="SideSillNS_R")
    if mid_sill_y1 > door_y1 + 0.14:
        vb.box(mats["bumper_dark"], -hw + 0.015, (door_y1 + 0.04 + mid_sill_y1) * 0.5, z0 + 0.045, 0.06, mid_sill_y1 - (door_y1 + 0.04), 0.09, bevel=0.012, name="SideSillNS_F")

    # 8. Roof Destination Sign Pod (M1/M2) or Flush Integrated LED Brow (M3)
    if variant in ("m1", "m2"):
        pod_w = 1.38 if variant == "m1" else 1.52
        pod_h = 0.36 if variant == "m1" else 0.40
        pod_y = roof_front - 0.32
        vb.box(roof_m, 0, pod_y, H_roof + pod_h * 0.36, pod_w, 0.54, pod_h, bevel=0.065, name="RoutePod")
        vb.box(mats["trim"], 0, pod_y + 0.265, H_roof + pod_h * 0.36, pod_w - 0.12, 0.04, pod_h - 0.08, bevel=0.01, name="RouteBezel")
        vb.decal(dest_m, (0, pod_y + 0.292, H_roof + pod_h * 0.36), "+Y", pod_w - 0.18, pod_h - 0.11, name="RouteSignFront")
        vb.box(mats["white_roof"], 0, -0.85, H_roof + 0.08, W * 0.56, 1.72, 0.17, bevel=0.045, name="RoofAC")
    else:
        # Flush M3 LED brow matching exact front roof width (2 * hw_cant_f * 0.94 -> zero side gaps!)
        brow_w = hw_cant_f * 1.88
        brow_z = (h_cant + H_roof) * 0.5 - 0.01
        vb.box(mats["trim"], 0, roof_front - 0.02, brow_z, brow_w, 0.18, 0.24, bevel=0.025, name="AeroDestBrow")
        vb.decal(dest_m, (0, roof_front + 0.076, brow_z), "+Y", brow_w - 0.12, 0.19, name="RouteSignFront")
        vb.box(mats["white_roof"], 0, -0.35, H_roof + 0.09, W * 0.64, L * 0.54, 0.18, bevel=0.055, name="EVBatteryPod")

    # 9. Flush Conformal Front & Rear Bumpers + Aligned Lamp & Grille Datum!
    fb_w = hw_belt_f * 2.04
    rb_w = hw_belt_r * 2.02
    vb.box(bumper_m, 0, hl + 0.045, z0 + 0.14, fb_w, 0.14, 0.22, bevel=0.038, name="FrontBumper")
    vb.box(bumper_m, 0, -hl - 0.035, z0 + 0.14, rb_w, 0.13, 0.21, bevel=0.034, name="RearBumper")

    z_lamp = z0 + 0.49
    if variant == "m2":
        for ox in (-0.46, 0.46):
            vb.box(mats["chrome"], ox, hl + 0.11, z0 + 0.16, 0.085, 0.07, 0.25, bevel=0.018, name="Overrider")
        vb.box(mats["grille"], 0, hl + 0.005, z_lamp, fb_w * 0.44, 0.045, 0.22, bevel=0.015, name="RetroGrille")
        for gx in (-0.28, -0.14, 0.0, 0.14, 0.28):
            vb.box(mats["chrome"], gx, hl + 0.028, z_lamp, 0.024, 0.020, 0.18, name="RetroBar")
        for s in (-1, 1):
            vb.box(mats["chrome"], s * hw_belt_f * 0.68, hl + 0.004, z_lamp, 0.30, 0.045, 0.22, bevel=0.05, name="RoundBezel")
            vb.box(mats["head"], s * hw_belt_f * 0.68, hl + 0.028, z_lamp, 0.20, 0.03, 0.17, bevel=0.055, name="RoundHead")
            vb.box(mats["amber"], s * hw_belt_f * 0.89, hl + 0.002, z_lamp, 0.085, 0.045, 0.16, bevel=0.014, name="TurnLamp")
    elif variant == "m3":
        vb.box(mats["grille"], 0, hl + 0.006, z_lamp, fb_w * 0.90, 0.055, 0.30, bevel=0.020, name="EVFrontMask")
        vb.box(ev_accent, 0, hl + 0.036, z_lamp + 0.105, fb_w * 0.78, 0.020, 0.032, name="EVFrontBar")
        for s in (-1, 1):
            vb.box(mats["head_led"], s * hw_belt_f * 0.68, hl + 0.036, z_lamp - 0.01, 0.32, 0.028, 0.10, bevel=0.014, name="HeadLED")
            vb.box(mats["amber"], s * hw_belt_f * 0.87, hl + 0.034, z_lamp - 0.085, 0.09, 0.025, 0.06, bevel=0.01, name="FrontInd")
    else:
        vb.box(mats["grille"], 0, hl + 0.005, z_lamp, fb_w * 0.46, 0.045, 0.21, bevel=0.014, name="FrontGrille")
        for gz in (-0.048, 0.048):
            vb.box(mats["chrome"], 0, hl + 0.028, z_lamp + gz, fb_w * 0.42, 0.020, 0.022, name="GrilleBar")
        for s in (-1, 1):
            vb.box(mats["trim"], s * hw_belt_f * 0.69, hl + 0.004, z_lamp, 0.32, 0.045, 0.21, bevel=0.014, name="HeadBezel")
            vb.box(mats["head"], s * hw_belt_f * 0.69, hl + 0.028, z_lamp, 0.26, 0.028, 0.16, bevel=0.016, name="Headlamp")
            vb.box(mats["amber"], s * hw_belt_f * 0.88, hl + 0.004, z_lamp, 0.08, 0.045, 0.16, bevel=0.012, name="TurnLamp")

    # Front Kapozen 19 badge + White front / Yellow rear HK plates (centered flush on nose/bumpers)
    vb.decal(badge_m, (0, hl + 0.014, z_lamp + 0.28), "+Y", 0.48, 0.135, name="KapozenBadge")
    vb.decal(pf_m, (0, hl + 0.120, z0 + 0.14), "+Y", 0.50, 0.145, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.105, z0 + 0.14), "-Y", 0.50, 0.145, name="RearPlate")

    # Rear tail lamps & side engine vent louver (aligned symmetrically on rear face!)
    for s in (-1, 1):
        vb.box(mats["trim"], s * hw_belt_r * 0.74, -hl - 0.005, z0 + 0.54, 0.26, 0.036, 0.32, bevel=0.012, name="TailFrame")
        vb.box(mats["tail"], s * hw_belt_r * 0.74, -hl - 0.022, z0 + 0.48, 0.22, 0.022, 0.18, bevel=0.010, name="TailLamp")
        vb.box(mats["amber"], s * hw_belt_r * 0.74, -hl - 0.022, z0 + 0.62, 0.22, 0.022, 0.09, bevel=0.008, name="RearTurn")
        # High rear markers strictly flush on rear roof vertical band (below chamfer!)
        vb.box(mats["tail"], s * hw_cant_r * 0.78, roof_rear - 0.008, h_cant + 0.10, 0.10, 0.026, 0.055, name="RearMarker")
    vb.conformal_side_strip(mats["grille"], lower_prof, -1, -1.32, -0.78, z0 + 0.18, z0 + 0.48, x_off=0.008, name="SideVent")

    # Wipers & Wing Mirrors & Conformal Windscreen Fare Card (100% clear of wipers!)
    fn_win = face_normal(f_bl, f_br, f_tr, f_tl)
    for u0, u1 in ((0.22, 0.42), (0.50, 0.67)):
        p_w0 = bilerp(f_bl, f_br, f_tr, f_tl, u0, 0.03)
        p_w1 = bilerp(f_bl, f_br, f_tr, f_tl, u1, 0.34)
        vb.rod(mats["trim"], p_w0 + fn_win * 0.015, p_w1 + fn_win * 0.015, 0.022, name="Wiper")
    for s in (-1, 1):
        # Mount wing mirrors with clean horizontal C-brackets anchored squarely on the slim A-pillar
        z_mt = H_belt + 0.28
        z_mb = H_belt + 0.11
        my_top = side_y_front(z_mt) + 0.048
        my_bot = side_y_front(z_mb) + 0.048
        mx_top = side_x(z_mt) - 0.015
        mx_bot = side_x(z_mb) - 0.015
        mir_y = hl + 0.02
        vb.rod(mats["trim"], (s * mx_top, my_top, z_mt), (s * (hw + 0.16), mir_y, z_mt), 0.020, name="MirrorArmTop")
        vb.rod(mats["trim"], (s * mx_bot, my_bot, z_mb), (s * (hw + 0.16), mir_y, z_mb), 0.020, name="MirrorArmBot")
        vb.box(mats["trim"], s * (hw + 0.17), mir_y, (z_mt + z_mb) * 0.5, 0.062, 0.11, 0.26, bevel=0.018, name="WingMirror")

    # Conformal fare card flush on nearside lower windscreen (100% clear of wipers!)
    vb.face_decal(fare_m, f_bl, f_br, f_tr, f_tl, 0.69, 0.91, 0.07, 0.31, proud=0.012, name="FareCard")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.80, L - 0.45, 0.14, name="Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=6 if variant != "m3" else 5)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, H_roof + (0.34 if variant != "m3" else 0.20))


# ---------------------------------------------------------------------------
# CATEGORY 2 & 3: HK DOUBLE-DECKER BUSES (MeowBus 貓巴 & BoroughBus 埠巴)
# ---------------------------------------------------------------------------
def build_double_decker(col, variant, mats):
    vb = VehicleBuilder(col)
    specs = {
        "k1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#b61c24", roof="#cfd5dc", skirt="#9a161d", accent="#e4e6e8",
                   visor="#14181e", led="led_k1.png", emblem="emblem_meow_red.png", emblem_side="emblem_meow_red.png",
                   ad=None, pf="plate_k1_f.png", pr="plate_k1_r.png",
                   style="pulse_chevron", head_style="vertical_twin"),
        "k2": dict(L=12.00, W=2.52, H=4.38, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#c7ad78", roof="#dfd4ba", skirt="#9e2624", accent="#342620",
                   visor="#2b201b", led="led_k2.png", emblem="emblem_meow_gold.png", emblem_side="emblem_meow_gold.png",
                   ad="ad_moonmug.png", pf="plate_k2_f.png", pr="plate_k2_r.png",
                   style="heritage_gold", head_style="classic_rect"),
        "k3": dict(L=11.30, W=2.50, H=4.30, axles=[-3.62, -2.28, 3.24], r=0.49,
                   body="#4bb42a", roof="#1a2024", skirt="#20262b", accent="#eef4ec",
                   visor="#121619", led="led_k3.png", emblem="emblem_meow_ev.png", emblem_side="emblem_meow_ev.png",
                   ad="ad_meow_ev.png", pf="plate_k3_f.png", pr="plate_k3_r.png",
                   style="ev_slash", head_style="led_blade"),
        "b1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#f2be1a", roof="#eef0ea", skirt="#1854a8", accent="#d8362e",
                   visor="#151920", led="led_b1.png", emblem="emblem_borough_navy_front.png", emblem_side="emblem_borough_yellow.png",
                   ad=None, pf="plate_b1_f.png", pr="plate_b1_r.png",
                   style="harbour_ribbon", head_style="horiz_pod"),
        "b2": dict(L=10.80, W=2.48, H=4.26, axles=[-2.86, 3.08], r=0.50,
                   body="#f4c424", roof="#f2f2ec", skirt="#173a78", accent="#e85832",
                   visor="#151b26", led="led_b2.png", emblem="emblem_borough_navy_front.png", emblem_side="emblem_borough_navy.png",
                   ad="ad_hour25.png", pf="plate_b2_f.png", pr="plate_b2_r.png",
                   style="split_navy", head_style="round_twin"),
        "b3": dict(L=12.00, W=2.52, H=4.34, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#1b8cc4", roof="#f2f4f0", skirt="#13426e", accent="#f5c626",
                   visor="#111820", led="led_b3.png", emblem="emblem_borough_ev_side.png", emblem_side="emblem_borough_ev_side.png",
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
    emb_f_m = make_decal_mat(f"{variant}_EmbF", DECALS / sp["emblem"], rough=0.24, fallback_hex=sp["body"], alpha=True)
    emb_s_m = make_decal_mat(f"{variant}_EmbS", DECALS / sp["emblem_side"], rough=0.24, fallback_hex=sp["body"], alpha=True)
    pf_m = make_decal_mat(f"{variant}_PF", DECALS / sp["pf"], fallback_hex="#f0f0e8")
    pr_m = make_decal_mat(f"{variant}_PR", DECALS / sp["pr"], emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")
    ad_m = make_decal_mat(f"{variant}_Ad", DECALS / sp["ad"], rough=0.28, fallback_hex=sp["accent"]) if sp["ad"] else None

    # Shared Vertical Datums (ALL windows, doors, visor, rear glass, and livery stripes snap to these!)
    z_lo_bot, z_lo_top = 1.14, 2.20
    z_hi_bot, z_hi_top = 2.88, H - 0.40  # ~3.96 on 4.36m bus, strictly below roof chamfer!
    z_belt_c = (z_lo_top + z_hi_bot) * 0.5  # 2.54m exact centerline!
    z_crown_b = H - 0.36
    hw_front = hw * 0.94
    hw_rear = hw * 0.96

    # 1. Clean 5-Station Bus Hull with Tight Front Corners (slim ~17 cm A-pillars for clear driver mirror sightline!)
    y_st_r = -hl + 0.22
    y_st_f = hl - 0.16
    hull_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.93, z0 + 0.06), (hw_rear, z0 + 0.34), (hw_rear, z_crown_b), (hw * 0.86, H - 0.05), (0.0, H - 0.03)]),
        (y_st_r, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_crown_b), (hw * 0.90, H - 0.02), (0.0, H)]),
        (y_st_f, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_crown_b), (hw * 0.90, H - 0.02), (0.0, H)]),
        (hl - 0.05, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.98, z0 + 0.34), (hw * 0.97, z_crown_b), (hw * 0.87, H - 0.06), (0.0, H - 0.04)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.91, z0 + 0.08), (hw_front, z0 + 0.36), (hw_front, z_crown_b), (hw * 0.82, H - 0.10), (0.0, H - 0.07)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(body_m, hull_stations, bevel=0.032, name="BusHull")

    # 2. Roof Cap + Rooftop A/C Pod (zero overlap with B3 skylight!)
    vb.box(roof_m, 0, -0.05, H - 0.025, W * 0.84, L - 0.56, 0.09, bevel=0.035, name="RoofCap")
    if variant == "b3":
        vb.box(roof_m, 0, -1.65, H + 0.08, W * 0.66, L * 0.36, 0.17, bevel=0.05, name="RoofACPod")
        vb.box(mats["glass_dark"], 0, 2.55, H + 0.03, W * 0.52, 2.80, 0.055, bevel=0.014, name="Skylight")
    else:
        ac_len = L * 0.42 if sp["style"].startswith("ev") else L * 0.28
        ac_y = -0.80 if sp["style"].startswith("ev") else -1.65
        vb.box(roof_m if sp["style"].startswith("ev") else mats["silver_roof"],
               0, ac_y, H + 0.08, W * 0.66, ac_len, 0.17, bevel=0.05, name="RoofACPod")

    # 3. Unified Window Mullion Bay Grid (ALL doors, mullions, livery splits, LEDs, and ads snap to bay_ys!)
    n_win = 8 if L > 11.1 else 7
    y_win_r = y_st_r + 0.06
    y_win_f = y_st_f - 0.02
    bay_ys = [y_win_r + (y_win_f - y_win_r) * i / n_win for i in range(n_win + 1)]
    bay_w = bay_ys[1] - bay_ys[0]

    # Snap FrontDoor to frontmost bay [bay_ys[-2], bay_ys[-1]] and MidDoor to middle bay!
    fd_idx = n_win - 1
    md_idx = 4 if n_win == 8 else 3
    fd_y0, fd_y1 = bay_ys[fd_idx] + 0.04, bay_ys[fd_idx + 1] - 0.04
    md_y0, md_y1 = bay_ys[md_idx] + 0.04, bay_ys[md_idx + 1] - 0.04
    front_door_y = (fd_y0 + fd_y1) * 0.5
    mid_door_y = (md_y0 + md_y1) * 0.5
    # Side LED sits cleanly in bay right behind FrontDoor
    side_led_idx = fd_idx - 1
    side_led_y = (bay_ys[side_led_idx] + bay_ys[side_led_idx + 1]) * 0.5
    side_led_w = min(1.06, bay_w - 0.16)
    # Side Ad Banner (when present) spans whole bays cleanly behind MidDoor (nearside) & central bays (offside)
    ad_ns_y0, ad_ns_y1 = bay_ys[1] + 0.08, bay_ys[md_idx] - 0.08
    ad_os_y0, ad_os_y1 = bay_ys[1] + 0.08, bay_ys[n_win - 2] - 0.08
    # Offside emblem centered in frontmost bay
    emb_os_y = (bay_ys[-2] + bay_ys[-1]) * 0.5

    # 4. Conformal Livery-Specific Color Blocking (ZERO corner overhangs, ZERO graphic collisions!)
    if sp["style"] == "pulse_chevron":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.44, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="LowerSkirt")
        # Twin crisp silver pinstripes cleanly stopping BEFORE SideLED (nearside) & SideEmblemR (offside)!
        ns_stripe_end = bay_ys[side_led_idx] - 0.06
        os_stripe_end = bay_ys[-2] - 0.12
        for z_s, h_s, nm in ((z_belt_c + 0.055, 0.044, "BeltStripe1"), (z_belt_c - 0.035, 0.028, "BeltStripe2")):
            vb.conformal_side_strip(accent_m, hull_prof, -1, y_win_r, ns_stripe_end, z_s - h_s / 2, z_s + h_s / 2, x_off=0.007, name=f"{nm}_NS")
            vb.conformal_side_strip(accent_m, hull_prof, +1, y_win_r, os_stripe_end, z_s - h_s / 2, z_s + h_s / 2, x_off=0.007, name=f"{nm}_OS")
    elif sp["style"] == "heritage_gold":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.36, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="RedValance")
        for zb, zt, nm in ((z_lo_bot - 0.04, z_lo_top + 0.04, "EspBandLo"), (z_hi_bot - 0.04, z_hi_top + 0.04, "EspBandHi")):
            for s in (-1, 1):
                vb.conformal_side_strip(accent_m, hull_prof, s, y_win_r - 0.04, y_win_f + 0.04, zb, zt, x_off=0.005, name=nm)
    elif sp["style"] == "ev_slash":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.40, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="EVSkirt")
        # Front upper dark cap snapped EXACTLY to upper window Z & front mullion bay_ys[-2]!
        for s in (-1, 1):
            vb.conformal_side_strip(visor_m, hull_prof, s, bay_ys[-2], y_win_f + 0.04, z_hi_bot - 0.02, z_hi_top + 0.02, x_off=0.006, name="EVFrontDarkCap")
        # Clean white EV belt stripe cleanly broken around SideLED & SideAd (ZERO collisions!)
        vb.conformal_side_strip(accent_m, hull_prof, -1, y_win_r, ad_ns_y0 - 0.08, z_belt_c - 0.032, z_belt_c + 0.032, x_off=0.007, name="EVBeltNS_R")
        vb.conformal_side_strip(accent_m, hull_prof, -1, ad_ns_y1 + 0.08, bay_ys[side_led_idx] - 0.06, z_belt_c - 0.032, z_belt_c + 0.032, x_off=0.007, name="EVBeltNS_M")
        vb.conformal_side_strip(accent_m, hull_prof, +1, y_win_r, ad_os_y0 - 0.08, z_belt_c - 0.032, z_belt_c + 0.032, x_off=0.007, name="EVBeltOS_R")
        vb.conformal_side_strip(accent_m, hull_prof, +1, ad_os_y1 + 0.08, bay_ys[-2] - 0.12, z_belt_c - 0.032, z_belt_c + 0.032, x_off=0.007, name="EVBeltOS_F")
    elif sp["style"] == "harbour_ribbon":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.64, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="CobaltSkirt")
        vb.conformal_wrap(accent_m, hull_prof, -hl, hl, z0 + 0.65, z0 + 0.77, x_off=0.008, wrap_front=True, wrap_rear=False, bevel=0.004, name="CoralRibbon")
        # Rear cobalt pillar block snapped EXACTLY to rear mullion bay_ys[1]!
        vb.conformal_wrap(skirt_m, hull_prof, -hl, bay_ys[1], z0 + 0.64, z_crown_b, x_off=0.005, wrap_front=False, wrap_rear=True, bevel=0.004, name="RearCobaltBlock")
    elif sp["style"] == "split_navy":
        # Navy lower deck stops DEAD LEVEL at z_lo_top (2.20m) — zero collision with beltline graphics!
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z_lo_top, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="NavyLower")
        # Coral waist sits cleanly in [2.21, 2.30], leaving [2.32..2.86] 100% clear for Emblem, SideLED, and Hour25 Ad!
        vb.conformal_wrap(accent_m, hull_prof, -hl, hl, z_lo_top + 0.01, z_lo_top + 0.10, x_off=0.008, bevel=0.004, name="CoralWaist")
    elif sp["style"] == "ev_cyan_yellow":
        # Conformal yellow front cab snapped EXACTLY to bay_ys[-3] (zero overhanging wings!)
        vb.conformal_wrap(accent_m, hull_prof, bay_ys[-3], hl, z0 + 0.44, z_crown_b, x_off=0.005, wrap_front=True, wrap_rear=False, bevel=0.004, name="YellowFrontCab")
        # Conformal yellow upper crown hugging roof bevel smoothly right up to RoofCap!
        vb.conformal_wrap(accent_m, hull_prof, -hl, hl, z_hi_top + 0.02, H - 0.025, x_off=0.006, z_mids=(z_crown_b,), wrap_front=True, wrap_rear=True, bevel=0.004, name="YellowUpperCrown")
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.44, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="NavySkirt")

    # 5. Flush Upper & Lower Side Glazing Bands + Grid-Aligned Mullions (skipping door spans on nearside!)
    for s in (-1, 1):
        # Upper deck continuous glazing across all bays
        vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, y_win_f, z_hi_bot, z_hi_top, x_off=0.011, name="UpperGlazing")
        for i in range(n_win + 1):
            wy = bay_ys[i]
            vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_hi_bot - 0.01, z_hi_top + 0.01, x_off=0.015, name="UpperMullion")
        # Upper deck sliding vent rail
        z_vr = z_hi_bot + (z_hi_top - z_hi_bot) * 0.72
        vb.conformal_side_strip(mats["trim"], hull_prof, s, y_win_r, y_win_f, z_vr - 0.013, z_vr + 0.013, x_off=0.014, name="UpperVentBar")

        # Lower deck glazing: offside is continuous; nearside cleanly pauses for FrontDoor & MidDoor!
        if s > 0:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, y_win_f, z_lo_bot, z_lo_top, x_off=0.011, name="LowerGlazingOS")
            for i in range(n_win + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="LowerMullionOS")
        else:
            # Segments between doors on nearside: [0..md_idx], [md_idx+1..fd_idx]
            for seg_a, seg_b in ((0, md_idx), (md_idx + 1, fd_idx)):
                if seg_b > seg_a:
                    vb.conformal_side_strip(mats["glass"], hull_prof, s, bay_ys[seg_a], bay_ys[seg_b], z_lo_bot, z_lo_top, x_off=0.011, name="LowerGlazingNS")
                    for i in range(seg_a, seg_b + 1):
                        wy = bay_ys[i]
                        vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="LowerMullionNS")

    # 6. Flush Front Visor Mask (strictly inside flat nose face & aligned DEAD LEVEL with side deck datums!)
    visor_w = hw_front * 1.90  # strictly inside 2 * hw_front -> clean slim painted A-pillars!
    vb.box(visor_m, 0, hl - 0.01, (z_lo_bot + z_hi_top) * 0.5, visor_w, 0.045, z_hi_top - z_lo_bot + 0.04, bevel=0.018, name="FrontVisorFrame")
    vb.box(mats["glass_dark"], 0, hl + 0.014, (z_hi_bot + z_hi_top) * 0.5, visor_w - 0.10, 0.025, z_hi_top - z_hi_bot - 0.02, bevel=0.008, name="UpperWindscreen")
    vb.box(mats["glass_dark"], 0, hl + 0.014, (z_lo_bot + z_lo_top) * 0.5, visor_w - 0.10, 0.025, z_lo_top - z_lo_bot - 0.02, bevel=0.008, name="LowerWindscreen")
    vb.decal(led_m, (0, hl + 0.028, z_belt_c), "+Y", visor_w - 0.16, 0.36, name="FrontLED")

    # Nearside Side LED aligned to exact beltline center z_belt_c inside side_led_idx bay!
    vb.box(mats["trim"], -hw - 0.008, side_led_y, z_belt_c, 0.020, side_led_w + 0.05, 0.30, bevel=0.005, name="SideLEDFrame")
    vb.decal(led_m, (-hw - 0.020, side_led_y, z_belt_c), "-X", side_led_w, 0.25, name="SideLED")

    # 7. Bumpers + Original Front Headlamp Pods (flush to front nose width!)
    fb_w = hw_front * 2.02
    rb_w = hw_rear * 2.02
    vb.box(mats["bumper_dark"], 0, hl + 0.045, z0 + 0.16, fb_w, 0.12, 0.24, bevel=0.032, name="FrontBumper")
    vb.box(mats["bumper_dark"], 0, -hl - 0.040, z0 + 0.16, rb_w, 0.12, 0.24, bevel=0.032, name="RearBumper")
    z_hl = z0 + 0.54
    for s in (-1, 1):
        hx = s * hw_front * 0.74
        if sp["head_style"] == "vertical_twin":
            vb.box(visor_m, hx, hl + 0.006, z_hl, 0.24, 0.045, 0.34, bevel=0.016, name="LampPod")
            vb.box(mats["head_led"], hx, hl + 0.030, z_hl + 0.075, 0.17, 0.022, 0.11, bevel=0.010, name="LampTop")
            vb.box(mats["head_led"], hx, hl + 0.030, z_hl - 0.075, 0.17, 0.022, 0.10, bevel=0.010, name="LampBot")
            vb.box(mats["amber"], hx + s * 0.135, hl + 0.018, z_hl, 0.045, 0.030, 0.24, bevel=0.008, name="LampInd")
        elif sp["head_style"] == "led_blade":
            vb.box(visor_m, hx, hl + 0.006, z_hl, 0.40, 0.045, 0.18, bevel=0.016, name="BladePod")
            vb.box(mats["head_led"], hx, hl + 0.030, z_hl + 0.025, 0.34, 0.022, 0.075, bevel=0.010, name="HeadBlade")
            vb.box(mats["amber"], hx, hl + 0.030, z_hl - 0.055, 0.26, 0.022, 0.038, bevel=0.006, name="IndBlade")
        elif sp["head_style"] == "round_twin":
            vb.box(visor_m, hx, hl + 0.006, z_hl, 0.36, 0.045, 0.20, bevel=0.020, name="RoundPod")
            for dx in (-0.085, 0.085):
                vb.box(mats["head"], hx + dx, hl + 0.030, z_hl, 0.125, 0.024, 0.125, bevel=0.036, name="RoundLamp")
            vb.box(mats["amber"], hx + s * 0.19, hl + 0.018, z_hl, 0.045, 0.030, 0.15, bevel=0.008, name="RoundInd")
        else:
            vb.box(visor_m, hx, hl + 0.006, z_hl, 0.38, 0.045, 0.20, bevel=0.016, name="RectPod")
            vb.box(mats["head"], hx - s * 0.04, hl + 0.030, z_hl, 0.23, 0.024, 0.13, bevel=0.012, name="RectHead")
            vb.box(mats["amber"], hx + s * 0.125, hl + 0.030, z_hl, 0.085, 0.024, 0.13, bevel=0.010, name="RectInd")

    # 8. Transparent RGBA Operator Emblems (strictly aligned to z_belt_c & bay grid, ZERO sticker patches!)
    vb.decal(emb_f_m, (0, hl + 0.018, z_hl), "+Y", 0.96, 0.28, name="FrontEmblem")
    vb.decal(emb_s_m, (-hw - 0.014, front_door_y, z_belt_c), "-X", min(1.14, bay_w - 0.12), 0.33, name="SideEmblemL")
    vb.decal(emb_s_m, (hw + 0.014, emb_os_y, z_belt_c), "+X", min(1.18, bay_w - 0.10), 0.34, name="SideEmblemR")

    # 9. Grid-Aligned Fictional Bus Side Ad Banner (strictly inside [2.30..2.78], ZERO stripe/door overlap!)
    if ad_m is not None:
        ad_ns_len = ad_ns_y1 - ad_ns_y0
        ad_ns_cy = (ad_ns_y0 + ad_ns_y1) * 0.5
        ad_os_len = ad_os_y1 - ad_os_y0
        ad_os_cy = (ad_os_y0 + ad_os_y1) * 0.5
        vb.box(mats["trim"], -hw - 0.010, ad_ns_cy, z_belt_c, 0.018, ad_ns_len + 0.05, 0.46, bevel=0.005, name="AdFrameL")
        vb.decal(ad_m, (-hw - 0.022, ad_ns_cy, z_belt_c), "-X", ad_ns_len, 0.41, name="SideAdL")
        vb.box(mats["trim"], hw + 0.010, ad_os_cy, z_belt_c, 0.018, ad_os_len + 0.05, 0.46, bevel=0.005, name="AdFrameR")
        vb.decal(ad_m, (hw + 0.022, ad_os_cy, z_belt_c), "+X", ad_os_len, 0.41, name="SideAdR")

    # 10. White Front / Yellow Rear HK Plates (aligned cleanly on bumper faces)
    vb.decal(pf_m, (0, hl + 0.110, z0 + 0.16), "+Y", 0.54, 0.155, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.105, z0 + 0.16), "-Y", 0.54, 0.155, name="RearPlate")

    # 11. Nearside Front & Mid Dual-Leaf Doors — TOP DEAD LEVEL WITH LOWER WINDOWS (z = z_lo_top = 2.20m!)
    door_z0 = z0 + 0.04
    door_h = z_lo_top - door_z0
    door_cz = (door_z0 + z_lo_top) * 0.5
    door_span = fd_y1 - fd_y0
    leaf_w = (door_span - 0.16) * 0.5
    leaf_off = leaf_w * 0.5 + 0.025
    for dy in (front_door_y, mid_door_y):
        vb.box(mats["trim"], -hw - 0.008, dy, door_cz, 0.036, door_span, door_h, bevel=0.010, name="DoorFrame")
        for s_leaf in (-1, 1):
            vb.box(mats["glass"], -hw - 0.022, dy + s_leaf * leaf_off, door_cz + 0.02, 0.018, leaf_w, door_h - 0.14, bevel=0.006, name="DoorGlass")
            vb.box(mats["rail_yellow"], -hw - 0.033, dy + s_leaf * leaf_off, door_cz + 0.04, 0.016, leaf_w - 0.06, 0.048, name="DoorRail")

    # 12. Aligned Rear Elevation (RearUpperGlass aligned with side upper deck; TailCluster aligned with RearLouver!)
    vb.box(mats["glass"], 0, -hl - 0.008, (z_hi_bot + z_hi_top) * 0.5, hw_rear * 1.54, 0.032, (z_hi_top - z_hi_bot) * 0.88, bevel=0.012, name="RearUpperGlass")
    vb.decal(led_m, (0, -hl - 0.028, (z_hi_bot + z_hi_top) * 0.5), "-Y", 0.96, 0.24, name="RearLED")

    # Rear engine louvers and tail clusters share EXACT vertical bounds [0.84, 1.56]!
    z_rbot, z_rtop = 0.84, 1.56
    z_rmid = (z_rbot + z_rtop) * 0.5
    n_louv = 7
    for k in range(n_louv):
        lz = z_rbot + 0.03 + (z_rtop - z_rbot - 0.06) * k / (n_louv - 1)
        vb.box(mats["grille"], 0, -hl - 0.008, lz, hw_rear * 1.24, 0.028, 0.048, name="RearLouver")
    for s in (-1, 1):
        tx = s * hw_rear * 0.80
        vb.box(mats["trim"], tx, -hl - 0.008, z_rmid, 0.18, 0.036, z_rtop - z_rbot, bevel=0.012, name="TailCluster")
        vb.box(mats["tail"], tx, -hl - 0.026, z_rtop - 0.16, 0.12, 0.020, 0.22, bevel=0.008, name="TailRed")
        vb.box(mats["amber"], tx, -hl - 0.026, z_rmid - 0.05, 0.12, 0.020, 0.15, bevel=0.008, name="TailAmber")
        vb.box(mats["white_lamp"], tx, -hl - 0.026, z_rbot + 0.11, 0.12, 0.020, 0.11, bevel=0.008, name="TailRev")
        # High brake / marker lamps cleanly aligned below RearUpperGlass (matching real HK rear layout!)
        vb.box(mats["tail"], tx, -hl - 0.008, z_hi_bot - 0.06, 0.14, 0.026, 0.065, bevel=0.008, name="HighBrake")

    # 13. Twin Front Wipers + Wing Mirrors
    for wx in (-0.40, 0.40):
        vb.rod(mats["trim"], (wx, hl + 0.035, z_lo_bot + 0.08), (wx - 0.22, hl + 0.035, z_lo_bot + 0.68), 0.026, name="Wiper")
    for s in (-1, 1):
        arm_z = 2.48 if s < 0 else 2.26
        vb.rod(mats["trim"], (s * hw_front * 0.97, hl - 0.06, arm_z), (s * (hw + 0.22), hl + 0.18, arm_z - 0.04), 0.038, name="BusMirrorArm")
        vb.box(mats["trim"], s * (hw + 0.24), hl + 0.18, arm_z - 0.22, 0.095, 0.18, 0.44, bevel=0.022, name="BusMirror")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.82, L - 0.65, 0.18, name="Chassis")
    for ay in sp["axles"]:
        vb.wheel_pair(mats, hw, ay, sp["r"], 0.30, spoke_count=6)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, H + 0.17)


# ---------------------------------------------------------------------------
# CATEGORY 4: HONG KONG URBAN TAXI (市區的士 · Red Urban Taxi)
# ---------------------------------------------------------------------------
def build_taxi(col, variant, mats):
    vb = VehicleBuilder(col)

    red_m = make_mat(f"{variant}_Red", "#c21b22" if variant != "t3" else "#d0222a", rough=0.20, coat=0.92)
    silver_m = mats["silver_roof"]
    roof_f_m = make_decal_mat("Taxi_RoofF", DECALS / "taxi_roof_front.png", emit_day=0.35, emit_night=1.55, fallback_hex="#f8f6f0")
    roof_s_m = make_decal_mat("Taxi_RoofS", DECALS / "taxi_roof_side.png", emit_day=0.30, emit_night=1.40, fallback_hex="#f8f6f0")
    door_m = make_decal_mat("Taxi_Door", DECALS / "taxi_door.png", rough=0.22, fallback_hex="#c21b22", alpha=True)
    hire_m = make_decal_mat("Taxi_Hire", DECALS / "taxi_for_hire.png", emit_day=0.40, emit_night=1.90, fallback_hex="#d81c20")
    seats_m = make_decal_mat(f"{variant}_Seats", DECALS / ("taxi_seats_5.png" if variant == "t1" else "taxi_seats_4.png"), fallback_hex="#16804c")
    pf_m = make_decal_mat(f"{variant}_PF", DECALS / f"plate_{variant}_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat(f"{variant}_PR", DECALS / f"plate_{variant}_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    if variant in ("t1", "t3"):
        # T1 Classic 3-Box Heritage Sedan (4.68m x 1.72m x 1.51m)
        # T3 Stylized Tilt-Shift Sedan (4.46m x 1.80m x 1.60m)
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
        roof_r0 = boot_y + (0.38 if stylized else 0.44)
        roof_r1 = hood_y - (0.42 if stylized else 0.48)
        hw_nose = hw * 0.92
        hw_tail = hw * 0.93

        # 1. Lower Red 3-Box Body
        lower_st = [
            (-hl, [(0.0, z0 + 0.06), (hw * 0.90, z0 + 0.06), (hw_tail, z0 + 0.26), (hw_tail, H_belt - 0.03), (0.0, H_belt - 0.015)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.28), (hw * 0.98, H_belt), (0.0, H_belt)]),
            (boot_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.97, z0 + 0.26), (hw * 0.95, H_belt - 0.06), (0.0, H_belt - 0.04)]),
            (hl, [(0.0, z0 + 0.06), (hw * 0.89, z0 + 0.06), (hw_nose, z0 + 0.26), (hw_nose, H_belt - 0.10), (0.0, H_belt - 0.08)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.048 if stylized else 0.034, name="SedanLower")

        # 2. ONE Unified Metallic Silver Greenhouse Shell (Roof + A/B/C Pillars seamlessly sculpted as 1 piece!)
        bot_w = hw * 0.95
        top_w = hw * (0.81 if stylized else 0.78)
        bm = bmesh.new()
        r0 = [bm.verts.new(p) for p in [(-bot_w, boot_y, H_belt - 0.01), (bot_w, boot_y, H_belt - 0.01), (bot_w, hood_y, H_belt - 0.01), (-bot_w, hood_y, H_belt - 0.01)]]
        r1 = [bm.verts.new(p) for p in [(-top_w, roof_r0, H_roof), (top_w, roof_r0, H_roof), (top_w, roof_r1, H_roof), (-top_w, roof_r1, H_roof)]]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("SedanSilverGreenhouse")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("SedanSilverGreenhouse", me), silver_m, bevel=0.042 if stylized else 0.030)

        # 3. Exact Coplanar Flush Window Panes directly on the 4 Faces of SedanSilverGreenhouse!
        # Front windscreen (viewer looking at +Y face: left=+X, right=-X)
        f_bl, f_br = Vector((bot_w, hood_y, H_belt)), Vector((-bot_w, hood_y, H_belt))
        f_tr, f_tl = Vector((-top_w, roof_r1, H_roof)), Vector((top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], f_bl, f_br, f_tr, f_tl, 0.075, 0.925, 0.05, 0.87, proud=0.005, thickness=0.012, bevel=0.003, name="FrontGlass")

        # Rear window (viewer looking at -Y face: left=-X, right=+X)
        r_bl, r_br = Vector((-bot_w, boot_y, H_belt)), Vector((bot_w, boot_y, H_belt))
        r_tr, r_tl = Vector((top_w, roof_r0, H_roof)), Vector((-top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], r_bl, r_br, r_tr, r_tl, 0.11, 0.89, 0.06, 0.86, proud=0.005, thickness=0.012, bevel=0.003, name="RearGlass")

        # Side windows (2 panes per side separated cleanly by the integral silver B-pillar!)
        # Nearside (-X): left=+Y (front), right=-Y (rear)
        ns_bl, ns_br = Vector((-bot_w, hood_y, H_belt)), Vector((-bot_w, boot_y, H_belt))
        ns_tr, ns_tl = Vector((-top_w, roof_r0, H_roof)), Vector((-top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, 0.07, 0.46, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassNS_F")
        vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, 0.52, 0.87, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassNS_R")

        # Offside (+X): left=-Y (rear), right=+Y (front)
        os_bl, os_br = Vector((bot_w, boot_y, H_belt)), Vector((bot_w, hood_y, H_belt))
        os_tr, os_tl = Vector((top_w, roof_r1, H_roof)), Vector((top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, 0.13, 0.48, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassOS_R")
        vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, 0.54, 0.93, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassOS_F")

        # 4. Crisp Side Trim, Handles, Mirrors & Transparent RGBA "的士 TAXI" Door Lettering!
        mid_rub_len = (axles[1] - r_wheel - 0.14) - (axles[0] + r_wheel + 0.14)
        mid_rub_y = (axles[0] + axles[1]) * 0.5
        rub_z = z0 + 0.23
        roof_cy = (roof_r0 + roof_r1) * 0.5
        for s in (-1, 1):
            vb.box(mats["bumper_dark"], s * (hw + 0.004), mid_rub_y, rub_z, 0.022, mid_rub_len, 0.052, bevel=0.008, name="RubStrip")
            for hy in (-0.54, 0.34):
                vb.box(mats["chrome"], s * (hw + 0.012), hy, H_belt - 0.09, 0.026, 0.13, 0.032, bevel=0.006, name="Handle")
            vb.box(mats["trim"], s * (hw + 0.075), hood_y - 0.14, H_belt + 0.05, 0.14, 0.10, 0.09, bevel=0.020, name="Mirror")
            # Transparent RGBA "的士 TAXI" centered cleanly between handle & rub-strip on rear door!
            vb.decal(door_m, (s * (hw + 0.009), -0.46, (rub_z + 0.026 + H_belt - 0.106) * 0.5), "-X" if s < 0 else "+X", 0.34, 0.26, name="DoorTaxiText")

        # 5. Flush Matched Bumpers + Shared Horizontal Lamp & Grille Datum!
        fb_w = hw_nose * 2.02
        rb_w = hw_tail * 2.02
        vb.box(mats["bumper_dark"], 0, hl + 0.04, z0 + 0.16, fb_w, 0.13, 0.18, bevel=0.030, name="FrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.04, z0 + 0.16, rb_w, 0.13, 0.18, bevel=0.030, name="RearBumper")

        z_lamp = z0 + 0.43
        h_lamp = 0.18
        vb.box(mats["chrome"], 0, hl + 0.006, z_lamp, fb_w * 0.42, 0.040, h_lamp, bevel=0.012, name="GrilleFrame")
        vb.box(mats["grille"], 0, hl + 0.020, z_lamp, fb_w * 0.38, 0.024, h_lamp - 0.036, bevel=0.008, name="GrilleCore")
        vb.box(mats["chrome"], 0, hl + 0.032, z_lamp, fb_w * 0.38, 0.016, 0.022, name="GrilleSplitBar")
        for s in (-1, 1):
            if stylized:
                vb.box(mats["chrome"], s * hw_nose * 0.67, hl + 0.006, z_lamp, 0.28, 0.040, h_lamp, bevel=0.032, name="LampBezel")
                vb.box(mats["head"], s * hw_nose * 0.67, hl + 0.026, z_lamp, 0.18, 0.024, h_lamp - 0.03, bevel=0.045, name="Headlamp")
            else:
                vb.box(mats["head"], s * hw_nose * 0.66, hl + 0.008, z_lamp, 0.28, 0.042, h_lamp, bevel=0.016, name="Headlamp")
            vb.box(mats["amber"], s * hw_nose * 0.89, hl + 0.004, z_lamp, 0.085, 0.046, h_lamp - 0.01, bevel=0.012, name="FrontInd")
            vb.box(mats["tail"], s * hw_tail * 0.70, -hl - 0.006, z_lamp + 0.02, 0.32, 0.044, h_lamp, bevel=0.014, name="TailLamp")
            vb.box(mats["amber"], s * hw_tail * 0.90, -hl - 0.008, z_lamp + 0.02, 0.085, 0.042, h_lamp - 0.02, bevel=0.010, name="RearInd")

        vb.rod(mats["trim"], (0.0, -hl + 0.34, H_belt - 0.02), (0.0, -hl + 0.22, H_belt + 0.44), 0.012, name="WhipAntenna")
        roof_sign_y = roof_cy + 0.08
        roof_sign_z = H_roof + 0.095
        sign_w = 0.62 if stylized else 0.56
        sign_h = 0.20 if stylized else 0.18
        fb_face_y = hl + 0.109
        rb_face_y = -hl - 0.109
        badge_z = z0 + 0.16
        seats_x = hw_nose * 0.65
    else:
        # T2: Modern Tall-Wagon Hybrid MPV Taxi (4.42m x 1.72m x 1.75m, Comfort Hybrid / JPN Taxi typology)
        L, W, H_belt, H_roof = 4.42, 1.72, 0.98, 1.75
        r_wheel, w_wheel, axles = 0.32, 0.21, [-1.36, 1.38]
        hw, hl = W / 2.0, L / 2.0
        z0 = 0.24
        hood_y = hl - 0.92
        rear_y = -hl + 0.08
        roof_r0 = rear_y + 0.14
        roof_r1 = hood_y - 0.44
        hw_nose = hw * 0.93
        hw_tail = hw * 0.95

        # 1. Lower Red MPV Body
        lower_st = [
            (-hl, [(0.0, z0 + 0.05), (hw * 0.92, z0 + 0.05), (hw_tail, z0 + 0.30), (hw_tail, H_belt), (0.0, H_belt)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.97, z0 + 0.28), (hw * 0.95, H_belt - 0.06), (0.0, H_belt - 0.04)]),
            (hl, [(0.0, z0 + 0.06), (hw * 0.89, z0 + 0.06), (hw_nose, z0 + 0.28), (hw_nose, H_belt - 0.10), (0.0, H_belt - 0.08)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.036, name="MPVLower")

        # 2. ONE Unified Metallic Silver Tall Greenhouse Shell (ZERO floating D-pillars, ZERO stepped roof cap!)
        bot_w = hw * 0.96
        top_w = hw * 0.86
        bm = bmesh.new()
        r0 = [bm.verts.new(p) for p in [(-bot_w, rear_y, H_belt - 0.01), (bot_w, rear_y, H_belt - 0.01), (bot_w, hood_y, H_belt - 0.01), (-bot_w, hood_y, H_belt - 0.01)]]
        r1 = [bm.verts.new(p) for p in [(-top_w, roof_r0, H_roof), (top_w, roof_r0, H_roof), (top_w, roof_r1, H_roof), (-top_w, roof_r1, H_roof)]]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("MPVSilverGreenhouse")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("MPVSilverGreenhouse", me), silver_m, bevel=0.036)

        # 3. Exact Coplanar Flush Window Panes directly on the 4 Faces of MPVSilverGreenhouse!
        f_bl, f_br = Vector((bot_w, hood_y, H_belt)), Vector((-bot_w, hood_y, H_belt))
        f_tr, f_tl = Vector((-top_w, roof_r1, H_roof)), Vector((top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], f_bl, f_br, f_tr, f_tl, 0.075, 0.925, 0.05, 0.86, proud=0.005, thickness=0.012, bevel=0.003, name="MPVFrontGlass")

        r_bl, r_br = Vector((-bot_w, rear_y, H_belt)), Vector((bot_w, rear_y, H_belt))
        r_tr, r_tl = Vector((top_w, roof_r0, H_roof)), Vector((-top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], r_bl, r_br, r_tr, r_tl, 0.11, 0.89, 0.07, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="MPVRearGlass")

        # 3 clean tall side panes per side (separated by integral silver B- and C-pillars!)
        ns_bl, ns_br = Vector((-bot_w, hood_y, H_belt)), Vector((-bot_w, rear_y, H_belt))
        ns_tr, ns_tl = Vector((-top_w, roof_r0, H_roof)), Vector((-top_w, roof_r1, H_roof))
        for u0, u1, nm in ((0.06, 0.33, "NS_F"), (0.39, 0.67, "NS_M"), (0.73, 0.92, "NS_R")):
            vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, u0, u1, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name=f"MPVGlass_{nm}")

        os_bl, os_br = Vector((bot_w, rear_y, H_belt)), Vector((bot_w, hood_y, H_belt))
        os_tr, os_tl = Vector((top_w, roof_r1, H_roof)), Vector((top_w, roof_r0, H_roof))
        for u0, u1, nm in ((0.08, 0.27, "OS_R"), (0.33, 0.61, "OS_M"), (0.67, 0.94, "OS_F")):
            vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, u0, u1, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name=f"MPVGlass_{nm}")

        # 4. Side Sliding Track, Handles, Fender Mirrors & Transparent RGBA "的士 TAXI" Door Text!
        for s in (-1, 1):
            vb.box(mats["trim"], s * (hw + 0.004), -1.35, H_belt - 0.08, 0.018, 0.86, 0.022, name="SlideTrack")
            for hy in (-0.72, 0.10):
                vb.box(mats["chrome"], s * (hw + 0.012), hy, H_belt - 0.14, 0.026, 0.13, 0.032, bevel=0.006, name="Handle")
            vb.rod(mats["trim"], (s * hw * 0.86, hl - 0.52, H_belt - 0.06), (s * (hw + 0.04), hl - 0.48, H_belt + 0.10), 0.028, name="FenderMirrorStalk")
            vb.box(mats["chrome"], s * (hw + 0.05), hl - 0.48, H_belt + 0.13, 0.12, 0.085, 0.10, bevel=0.022, name="FenderMirrorHead")
            vb.decal(door_m, (s * (hw + 0.009), -0.45, H_belt - 0.36), "-X" if s < 0 else "+X", 0.34, 0.26, name="DoorTaxiText")

        # 5. Flush Utility Bumpers + Aligned Lamps (Rear tail lamps STRICTLY below H_belt!)
        fb_w = hw_nose * 2.02
        rb_w = hw_tail * 2.02
        vb.box(mats["bumper_dark"], 0, hl + 0.03, z0 + 0.21, fb_w, 0.15, 0.32, bevel=0.035, name="MPVFrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.03, z0 + 0.20, rb_w, 0.14, 0.30, bevel=0.035, name="MPVRearBumper")

        z_lamp = z0 + 0.52
        h_lamp = 0.20
        vb.box(mats["grille"], 0, hl + 0.010, z_lamp, fb_w * 0.46, 0.045, h_lamp + 0.02, bevel=0.016, name="MPVGrille")
        for gz in (-0.05, 0.05):
            vb.box(mats["alloy"], 0, hl + 0.034, z_lamp + gz, fb_w * 0.40, 0.018, 0.022, name="MPVBar")
        for s in (-1, 1):
            vb.box(mats["head_led"], s * hw_nose * 0.69, hl + 0.010, z_lamp, 0.26, 0.045, h_lamp, bevel=0.020, name="MPVHead")
            vb.box(mats["amber"], s * hw_nose * 0.89, hl + 0.005, z_lamp, 0.075, 0.048, h_lamp - 0.02, bevel=0.010, name="MPVInd")
            # Rear tail lamps neatly tucked between bumper top (z0+0.35) and H_belt (0.98) — NEVER poking above beltline!
            vb.box(mats["tail"], s * hw_tail * 0.84, -hl - 0.006, z0 + 0.58, 0.14, 0.042, 0.26, bevel=0.014, name="MPVTail")
            vb.box(mats["amber"], s * hw_tail * 0.84, -hl - 0.008, z0 + 0.40, 0.13, 0.038, 0.09, bevel=0.010, name="MPVRearInd")

        roof_sign_y = 0.36
        roof_sign_z = H_roof + 0.095
        sign_w, sign_h = 0.58, 0.19
        fb_face_y = hl + 0.109
        rb_face_y = -hl - 0.104
        badge_z = z0 + 0.20
        seats_x = hw_nose * 0.66

    # Statutory HK Urban Taxi Roof Lantern, 4/5 SEATS Plates, White/Yellow Plates, Conformal FOR HIRE Flag!
    vb.box(mats["white_roof"], 0, roof_sign_y, roof_sign_z, sign_w, 0.21, sign_h, bevel=0.026, name="TaxiRoofBox")
    vb.decal(roof_f_m, (0, roof_sign_y + 0.110, roof_sign_z), "+Y", sign_w - 0.04, sign_h - 0.03, name="TaxiRoofFront")
    vb.decal(roof_f_m, (0, roof_sign_y - 0.110, roof_sign_z), "-Y", sign_w - 0.04, sign_h - 0.03, name="TaxiRoofRear")
    for s in (-1, 1):
        vb.decal(roof_s_m, (s * (sign_w / 2.0 + 0.005), roof_sign_y, roof_sign_z), "-X" if s < 0 else "+X", 0.17, sign_h - 0.03, name="TaxiRoofSide")

    vb.decal(seats_m, (seats_x, fb_face_y, badge_z), "+Y", 0.19, 0.145, name="FrontSeatsBadge")
    vb.decal(seats_m, (seats_x, rb_face_y, badge_z), "-Y", 0.19, 0.145, name="RearSeatsBadge")
    vb.decal(pf_m, (0, fb_face_y, badge_z), "+Y", 0.45, 0.14, name="FrontPlate")
    vb.decal(pr_m, (0, rb_face_y, badge_z), "-Y", 0.45, 0.14, name="RearPlate")

    # Sleek flush twin windscreen wipers (100% clear of FOR HIRE flag at u=[0.64, 0.84])
    fn_win = face_normal(f_bl, f_br, f_tr, f_tl)
    for u0, u1 in ((0.18, 0.42), (0.48, 0.61)):
        p_w0 = bilerp(f_bl, f_br, f_tr, f_tl, u0, 0.04)
        p_w1 = bilerp(f_bl, f_br, f_tr, f_tl, u1, 0.24)
        vb.rod(mats["trim"], p_w0 + fn_win * 0.014, p_w1 + fn_win * 0.014, 0.014, name="TaxiWiper")

    # Conformal FOR HIRE / 空車 flag flush on the sloped front windscreen (ZERO clipping!)
    vb.face_decal(hire_m, f_bl, f_br, f_tr, f_tl, 0.64, 0.84, 0.09, 0.30, proud=0.011, name="ForHireFlag")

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
    res_env = os.environ.get("RENDER_RES", "1024x640")
    rx, ry = (int(v) for v in res_env.lower().split("x"))
    samples = int(os.environ.get("RENDER_SAMPLES", "32"))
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
    rad = math.sqrt((L * 0.5) ** 2 + (W * 0.5) ** 2 + (H * 0.5) ** 2)
    dist = rad * 2.88
    target = (0.0, 0.0, H * 0.45)

    setup_studio(scene, night=False)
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

    if night_pass and os.environ.get("SKIP_NIGHT", "0") != "1":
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
            slot_cols.append((int(min(1, c[0] ** (1/2.2)) * 255), int(min(1, c[1] ** (1/2.2)) * 255), int(min(1, c[2] ** (1/2.2)) * 255), 0))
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
# Render Existing As-Is Vehicles from Repo
# ---------------------------------------------------------------------------
def render_existing_vehicles(measure_only=False):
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
        if not measure_only:
            cd = bpy.data.cameras.new("Cam")
            cam = bpy.data.objects.new("Cam", cd)
            scene.collection.objects.link(cam)
            scene.camera = cam
            render_object_views(scene, cam, obj, key, st["length_m"], st["width_m"], st["height_m"], night_pass=False)
            print(f"Rendered As-Is {key}: {st}", flush=True)
    return stats


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    only_env = os.environ.get("VEHICLE_ONLY", "").strip()
    only_set = {x.strip().lower() for x in only_env.split(",") if x.strip()} if only_env else None
    skip_existing = os.environ.get("SKIP_EXISTING", "0") == "1"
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
        ("k1", build_double_decker), ("k2", build_double_decker), ("k3", build_double_decker),
        ("b1", build_double_decker), ("b2", build_double_decker), ("b3", build_double_decker),
        ("t1", build_taxi), ("t2", build_taxi), ("t3", build_taxi),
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

    # FLEET SCALE LINEUP (Wide 3/4 + True Orthographic Side Elevation — clean v3 mocks only)
    lineup_col = bpy.data.collections.new("Fleet_Lineup")
    scene.collection.children.link(lineup_col)

    person = build_scale_person(lineup_col)

    lineup_items = [
        (person, -9.6, 3.6),
        (built["t1"][0], -7.2, 2.2),
        (built["t2"][0], -4.5, 2.2),
        (built["m1"][0], -1.4, 1.0),
        (built["b1"][0], 2.6, -1.2),
        (built["k1"][0], 6.7, -1.2),
    ]
    for obj, x, y in lineup_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)

    setup_studio(scene, night=False)
    scene.render.resolution_x = 1520
    scene.render.resolution_y = 640
    point_camera(cam, (-13.5, 23.5, 5.8), (-0.6, 0.2, 1.8), lens=38.0)
    scene.render.filepath = str(RENDERS / "fleet_lineup.png")
    bpy.ops.render.render(write_still=True)

    for obj, _, _ in lineup_items:
        obj.hide_viewport = True
        obj.hide_render = True
    side_items = [
        (person, 0.0, 14.5),
        (built["t1"][0], 0.0, 10.6),
        (built["t2"][0], 0.0, 4.8),
        (built["m1"][0], 0.0, -2.4),
        (built["k1"][0], 0.0, -13.4),
    ]
    for obj, x, y in side_items:
        obj.hide_viewport = False
        obj.hide_render = False
        obj.location = (x, y, 0.0)
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 400
    point_camera(cam, (-26.0, -1.0, 2.3), (0.0, -1.0, 2.3), ortho_scale=42.0)
    scene.render.filepath = str(RENDERS / "fleet_side.png")
    bpy.ops.render.render(write_still=True)

    # 4x3 gallery arrangement inside vehicle_mocks.blend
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
    print("ALL DONE!", OUT, flush=True)


if __name__ == "__main__":
    main()
