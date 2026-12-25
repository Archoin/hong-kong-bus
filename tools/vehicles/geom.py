"""Shared Blender 5.2 material, conformal hull, and geometry helpers for HK vehicle mocks.

All builders share:
  - Coordinate system: +Y forward, -X left (HK nearside/curb), +X right (driver), +Z up
  - z_min == 0.000 ground contact on every wheel
  - Transparent RGBA decals configured with surface_render_method='BLENDED',
    use_transparent_shadow=True, Specular IOR Level=0.0, and web_skip=1
  - Reusable open-top seating and tubular perimeter railing helpers
"""
import math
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


def make_cabin_glass_mat(name, hexcol="#13222c", night_strength=1.45, warm_hex="#ffe1a4", low_warm_hex="#a67c46"):
    """Glossy dark tinted glazing by day; warm interior cabin emission gradient by night."""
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
    ramp.color_ramp.elements[0].position = 0.06
    ramp.color_ramp.elements[0].color = srgb_to_lin(low_warm_hex)
    ramp.color_ramp.elements[1].position = 0.86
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
        "brass": make_mat("PolishedBrass", "#d4a846", rough=0.22, metal=0.86),
        "alloy": make_mat("AlloyRim", "#bcc4ca", rough=0.24, metal=0.80),
        "glass": make_cabin_glass_mat("CabinGlass", "#14242f", night_strength=0.62, warm_hex="#f5ca82", low_warm_hex="#b0844a"),
        "glass_dark": make_cabin_glass_mat("WindshieldGlass", "#111f29", night_strength=0.44, warm_hex="#edc278", low_warm_hex="#9c7442"),
        "glass_cab": make_cabin_glass_mat("TaxiGlass", "#14222c", night_strength=0.22, warm_hex="#e0b672", low_warm_hex="#8c683c"),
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
    """Exact piecewise-linear sampler for a lofted vehicle hull station list."""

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
        st = profile.band_stations(y0, y1, z_bot, z_top, x_off=x_off, z_mids=z_mids,
                                   wrap_front=wrap_front, wrap_rear=wrap_rear)
        return self.loft(mat, st, bevel=bevel, name=name)

    def conformal_side_strip(self, mat, profile, side, y0, y1, z_bot, z_top, x_off=0.006,
                             inset=0.014, z_mids=(), bevel=0.0, name="SideStrip"):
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
        p00 = bilerp(bl, br, tr, tl, u0, v0)
        p10 = bilerp(bl, br, tr, tl, u1, v0)
        p11 = bilerp(bl, br, tr, tl, u1, v1)
        p01 = bilerp(bl, br, tr, tl, u0, v1)
        return self.surface_panel(mat, p00, p10, p11, p01, proud=proud, thickness=thickness, bevel=bevel, name=name)

    def surface_decal(self, mat, p00, p10, p11, p01, proud=0.006, flip_u=False, name="SurfaceDecal"):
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

    def wheel(self, mats, side, x_outer, y, r, width, spoke_count=5, rim_mat=None, whitewall=False, dish=False):
        cx = x_outer - side * (width * 0.44)
        tire_outer = cx + side * (width * 0.50)
        self.cyl_x(mats["rubber"], cx, y, r, r, width, segs=24, bevel=min(0.025, r * 0.06), name="Tire")
        if whitewall:
            self.cyl_x(mats["white_roof"], tire_outer - side * 0.004, y, r, r * 0.78, 0.016, segs=22, name="Whitewall")
        rim_face = tire_outer + side * 0.004
        rm = rim_mat or mats["alloy"]
        if dish:
            self.cyl_x(rm, rim_face - side * 0.020, y, r, r * 0.62, 0.048, segs=20, bevel=0.008, name="DishRim")
            self.cyl_x(mats["chrome"], rim_face + side * 0.004, y, r, r * 0.34, 0.026, segs=18, bevel=0.008, name="HubCap")
        else:
            self.cyl_x(rm, rim_face - side * 0.024, y, r, r * 0.64, 0.052, segs=20, bevel=0.007, name="Rim")
            self.cyl_x(mats["trim"], rim_face - side * 0.008, y, r, r * 0.49, 0.026, segs=18, name="RimInner")
            for k in range(spoke_count):
                ang = 2 * math.pi * k / spoke_count
                sy = y + math.cos(ang) * r * 0.27
                sz = r + math.sin(ang) * r * 0.27
                self.box(rm, rim_face + side * 0.002, sy, sz, 0.020, r * 0.44, r * 0.11, rot=(ang, 0, 0), name="Spoke")
            self.cyl_x(mats["chrome"], rim_face + side * 0.006, y, r, r * 0.16, 0.024, segs=14, name="Hub")
        self.cyl_x(mats["wheel_well"], cx - side * 0.05, y, r + r * 0.08, r * 1.06, width * 1.12, segs=18, name="Well")

    def wheel_pair(self, mats, half_w, y, r, width, spoke_count=5, rim_mat=None, whitewall=False, dish=False):
        for s in (-1, 1):
            self.wheel(mats, s, s * (half_w - 0.008), y, r, width,
                       spoke_count=spoke_count, rim_mat=rim_mat, whitewall=whitewall, dish=dish)

    def decal(self, mat, center, normal_axis, u_len, v_len, flip_u=False, name="Decal"):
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
# Reusable Open-Top Bus Helpers (Low-poly 2+2 seating & tubular safety rails)
# ---------------------------------------------------------------------------
def add_open_top_seats(vb, seat_m, back_m, frame_m, y_start, y_end, n_rows, z_floor, hw_inner):
    """Build clean 2+2 rows of forward-facing low-poly tourist seats with a clear center aisle."""
    span = y_end - y_start
    seat_w = max(0.38, min(0.76, hw_inner - 0.30))
    for i in range(n_rows):
        ry = y_start + span * (i + 0.5) / n_rows
        for s in (-1, 1):
            cx = s * (0.24 + seat_w * 0.5)
            # Seat pedestal & cushion
            vb.box(frame_m, cx, ry, z_floor + 0.16, seat_w * 0.72, 0.24, 0.32, name="SeatBase")
            vb.box(seat_m, cx, ry, z_floor + 0.35, seat_w, 0.42, 0.08, name="SeatCushion")
            # Ergonomically reclined backrest leaning BACKWARD toward -Y (+X right-hand rule: y' = -z*sin(theta))
            vb.box(back_m, cx, ry - 0.22, z_floor + 0.63, seat_w, 0.08, 0.54, rot=(math.radians(+11), 0, 0), name="SeatBack")


def add_perimeter_railing(vb, rail_m, hw_rail, y_rear, y_front, z_wall_top, rail_h=0.34,
                          post_step=1.15, wrap_rear=True, wrap_front=False):
    """Build tubular top/mid safety rails and vertical stanchions along an open upper deck."""
    r = 0.032  # rod width (diameter-like box cross section)
    z_top = z_wall_top + rail_h
    z_mid = z_wall_top + rail_h * 0.52
    for s in (-1, 1):
        xr = s * hw_rail
        vb.rod(rail_m, (xr, y_rear, z_top), (xr, y_front, z_top), r, name="RailTop")
        vb.rod(rail_m, (xr, y_rear, z_mid), (xr, y_front, z_mid), r * 0.75, name="RailMid")
        n_posts = max(2, int(round((y_front - y_rear) / post_step)) + 1)
        for k in range(n_posts):
            py = y_rear + (y_front - y_rear) * k / (n_posts - 1)
            vb.rod(rail_m, (xr, py, z_wall_top - 0.02), (xr, py, z_top + 0.01), r * 0.85, name="RailPost")
    if wrap_rear:
        vb.rod(rail_m, (-hw_rail, y_rear, z_top), (hw_rail, y_rear, z_top), r, name="RailRearTop")
        vb.rod(rail_m, (-hw_rail, y_rear, z_mid), (hw_rail, y_rear, z_mid), r * 0.75, name="RailRearMid")
        for px in (-hw_rail * 0.36, hw_rail * 0.36):
            vb.rod(rail_m, (px, y_rear, z_wall_top - 0.02), (px, y_rear, z_top + 0.01), r * 0.85, name="RailRearPost")
    if wrap_front:
        vb.rod(rail_m, (-hw_rail, y_front, z_top), (hw_rail, y_front, z_top), r, name="RailFrontTop")
        vb.rod(rail_m, (-hw_rail, y_front, z_mid), (hw_rail, y_front, z_mid), r * 0.75, name="RailFrontMid")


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
