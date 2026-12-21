"""Clean Parametric 3D Architectural Building Generator (v4) for Non-Landmark Hong Kong Blocks.

Replaces lumpy LandsD photogrammetry meshes (and their misaligned 2F cuboids) with
crisp, human-designed 3D architectural buildings strictly inside each building's
exact surveyed footprint, street line, and surveyed height — keeping collision hulls
100% invariant.

Core Architectural Principles:
  1. One unified master bay grid per facade: ground-floor columns, shopfront bays,
     canopies, 3D framed signboards/billboards, upper-floor 3D piers, spandrels,
     recessed windows, and rooftop parapets all align 100% mathematically.
  2. True 3D recessed window reveals (14-26 cm physical depth) using layered
     recessed glass + slim metallic mullions + projecting 3D piers & spandrels
     (~250-450 tris/facade, crisp real sunlight self-shadowing, zero atlas blur!).
  3. Bay-aligned UVs on all wall cladding so stone/granite/metal panel joints align
     directly with window sills, lintels, piers, and building corners.
  4. Dedicated ArchGlassV4 recessed planes with exact per-pane UVs (0..N_bays, 0..N_floors)
     for zero-bleed daytime reflections and coherent warm Hong Kong suite night lighting.
"""
import hashlib
import json
import math
import struct
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]


def _load_terrain_sampler(cx: float, cy: float, cz: float):
    """Return a fast local-space terrain_z(bx, by) sampler from assets/map_data/district.json + terrain.bin."""
    dist_p = ROOT / "assets/map_data/district.json"
    if not dist_p.exists():
        return None
    terr = json.loads(dist_p.read_text()).get("terrain")
    if not terr:
        return None
    bin_rel = terr["file"].removeprefix("res://")
    bin_p = ROOT / bin_rel
    if not bin_p.exists():
        return None
    nx, nz = int(terr["nx"]), int(terr["nz"])
    ox, oz = float(terr["origin"][0]), float(terr["origin"][1])
    step = float(terr["step"])
    raw = bin_p.read_bytes()
    heights = struct.unpack(f"<{nx * nz}f", raw)

    def sample_local_z(bx: float, by: float) -> float:
        wx = cx + bx
        wz = cz - by
        u = max(0.0, min(nx - 1.0001, (wx - ox) / step))
        v = max(0.0, min(nz - 1.0001, (wz - oz) / step))
        ix, iz = int(u), int(v)
        fx, fz = u - ix, v - iz
        i00 = iz * nx + ix
        h00 = heights[i00]
        h10 = heights[i00 + 1]
        h01 = heights[i00 + nx]
        h11 = heights[i00 + nx + 1]
        wy = (h00 * (1.0 - fx) + h10 * fx) * (1.0 - fz) + (h01 * (1.0 - fx) + h11 * fx) * fz
        return wy - cy

    return sample_local_z


def _load_road_clearance_fn(cx: float, cz: float):
    """Return clearance_to_curb(bx, by) -> signed distance (m) from local point to nearest carriageway edge."""
    dist_p = ROOT / "assets/map_data/district.json"
    if not dist_p.exists():
        return None
    edges = json.loads(dist_p.read_text()).get("edges", [])
    segs = []
    for e in edges:
        if e.get("underpass"):
            continue
        ax, _, az = e["a"]
        bx, _, bz = e["b"]
        if (abs(ax - cx) < 170.0 and abs(az - cz) < 170.0) or (abs(bx - cx) < 170.0 and abs(bz - cz) < 170.0):
            hw = float(e.get("width", 8.0)) * 0.5
            segs.append((ax, az, bx, bz, hw))
    if not segs:
        return None

    def clearance_to_curb(bx: float, by: float) -> float:
        wx = cx + bx
        wz = cz - by
        best = 999.0
        for ax, az, ex, ez, hw in segs:
            vx, vz = ex - ax, ez - az
            l2 = vx * vx + vz * vz
            t = max(0.0, min(1.0, ((wx - ax) * vx + (wz - az) * vz) / l2)) if l2 > 1e-9 else 0.0
            d = math.hypot(wx - (ax + t * vx), wz - (az + t * vz)) - hw
            if d < best:
                best = d
        return best

    return clearance_to_curb


def _srgb_hex_to_linear(h: str) -> tuple[float, float, float]:
    s = h.strip().lstrip("#")
    def s2l(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(int(s[0:2], 16)), s2l(int(s[2:4], 16)), s2l(int(s[4:6], 16)))


class _MeshBucket:
    """Collects quads with per-loop UVs and per-face vertex colors for one material."""
    def __init__(self):
        self.verts: list[tuple[float, float, float]] = []
        self.faces: list[tuple[int, int, int, int]] = []
        self.uvs: list[list[tuple[float, float]]] = []
        self.colors: list[tuple[float, float, float, float]] = []

    def add_quad(self, p0: Vector, p1: Vector, p2: Vector, p3: Vector,
                 uvs: list[tuple[float, float]], rgba: tuple[float, float, float, float]):
        o = len(self.verts)
        self.verts.extend([tuple(p0), tuple(p1), tuple(p2), tuple(p3)])
        self.faces.append((o, o + 1, o + 2, o + 3))
        self.uvs.append(uvs)
        self.colors.append(rgba)

    def add_tri(self, p0: Vector, p1: Vector, p2: Vector,
                uvs: list[tuple[float, float]], rgba: tuple[float, float, float, float]):
        o = len(self.verts)
        self.verts.extend([tuple(p0), tuple(p1), tuple(p2)])
        self.faces.append((o, o + 1, o + 2))
        self.uvs.append(uvs)
        self.colors.append(rgba)

    def add_box(self, center: Vector, u_dir: Vector, n_dir: Vector,
                w_u: float, depth_n: float, h_z: float,
                rgba: tuple[float, float, float, float],
                uv_tile_u: float = 2.4, uv_tile_v: float = 2.4,
                u_origin: float = 0.0, z_origin: float = 0.0,
                skip_back: bool = False):
        """Append an oriented 3D box with guaranteed outward normals and bay-aligned metric UVs."""
        hu, hn, hz = w_u * 0.5, depth_n * 0.5, h_z * 0.5
        up = Vector((0.0, 0.0, 1.0))
        # Guarantee right-handed outward winding: (u_dir x up) must point along +n_dir!
        if u_dir.cross(up).dot(n_dir) < 0.0:
            u_dir = -u_dir
        c = center
        p0 = c - u_dir * hu - n_dir * hn - up * hz  # -u -n -z
        p1 = c + u_dir * hu - n_dir * hn - up * hz  # +u -n -z
        p2 = c + u_dir * hu + n_dir * hn - up * hz  # +u +n -z
        p3 = c - u_dir * hu + n_dir * hn - up * hz  # -u +n -z
        p4 = c - u_dir * hu - n_dir * hn + up * hz  # -u -n +z
        p5 = c + u_dir * hu - n_dir * hn + up * hz  # +u -n +z
        p6 = c + u_dir * hu + n_dir * hn + up * hz  # +u +n +z
        p7 = c - u_dir * hu + n_dir * hn + up * hz  # -u +n +z

        tu = max(0.2, uv_tile_u)
        tv = max(0.2, uv_tile_v)
        u0 = u_origin / tu
        u1 = (u_origin + w_u) / tu
        v0 = z_origin / tv
        v1 = (z_origin + h_z) / tv
        d1 = depth_n / tu

        # Front (+n)
        self.add_quad(p3, p2, p6, p7, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], rgba)
        # Back (-n)
        if not skip_back:
            self.add_quad(p1, p0, p4, p5, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], rgba)
        # Right (+u)
        self.add_quad(p2, p1, p5, p6, [(0.0, v0), (d1, v0), (d1, v1), (0.0, v1)], rgba)
        # Left (-u)
        self.add_quad(p0, p3, p7, p4, [(0.0, v0), (d1, v0), (d1, v1), (0.0, v1)], rgba)
        # Top (+z)
        self.add_quad(p4, p7, p6, p5, [(u0, 0.0), (u0, d1), (u1, d1), (u1, 0.0)], rgba)
        # Bottom (-z)
        self.add_quad(p0, p1, p2, p3, [(u0, 0.0), (u1, 0.0), (u1, d1), (u0, d1)], rgba)

    def add_cylinder(self, base_center: Vector, radius: float, height: float,
                     rgba: tuple[float, float, float, float], segments: int = 16,
                     uv_tile: float = 2.4, cap_top: bool = False,
                     uv_panes_u: float | None = None, uv_panes_v: float | None = None):
        """Append a clean smooth architectural cylindrical column or drum."""
        up = Vector((0.0, 0.0, 1.0))
        circ = 2.0 * math.pi * radius
        top_center = base_center + up * height
        for i in range(segments):
            a0 = 2.0 * math.pi * i / segments
            a1 = 2.0 * math.pi * ((i + 1) % segments) / segments
            r0 = Vector((math.cos(a0) * radius, math.sin(a0) * radius, 0.0))
            r1 = Vector((math.cos(a1) * radius, math.sin(a1) * radius, 0.0))
            b0 = base_center + r0
            b1 = base_center + r1
            t0 = b0 + up * height
            t1 = b1 + up * height
            if uv_panes_u is not None and uv_panes_v is not None:
                u0 = (i / segments) * uv_panes_u
                u1 = ((i + 1) / segments) * uv_panes_u
                v1 = uv_panes_v
            else:
                u0 = (i / segments) * (circ / uv_tile)
                u1 = ((i + 1) / segments) * (circ / uv_tile)
                v1 = height / uv_tile
            self.add_quad(b0, b1, t1, t0, [(u0, 0.0), (u1, 0.0), (u1, v1), (u0, v1)], rgba)
            if cap_top:
                self.add_tri(top_center, t0, t1, [(0.5, 0.5), (0.5 + math.cos(a0)*0.5, 0.5 + math.sin(a0)*0.5), (0.5 + math.cos(a1)*0.5, 0.5 + math.sin(a1)*0.5)], rgba)

    def to_object(self, name: str, mat):
        if not self.faces:
            return None
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        mesh.materials.append(mat)
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly, fuv in zip(mesh.polygons, self.uvs):
            for li, uv in zip(poly.loop_indices, fuv):
                uv_layer.data[li].uv = uv
        col_attr = mesh.color_attributes.new(name="Color", type="FLOAT_COLOR", domain="CORNER")
        for poly, rgba in zip(mesh.polygons, self.colors):
            for li in poly.loop_indices:
                col_attr.data[li].color = rgba
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def _make_v4_wall_mat(preset_name: str):
    mat_name = f"ArchWallV4_{preset_name}"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Color"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.82 if preset_name != "anodized_metal_cassette" else 0.30
    bsdf.inputs["Metallic"].default_value = 0.80 if preset_name == "anodized_metal_cassette" else 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_v4_glass_mat():
    mat_name = "ArchGlassV4"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Color"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["Metallic"].default_value = 0.15
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_v4_metal_mat():
    mat_name = "ArchMetalV4"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Color"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Metallic"].default_value = 0.82
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_v4_soffit_glow_mat():
    mat_name = "ArchSoffitGlowV4"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.90, 0.72, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.78, 0.44, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_textured_emissive_mat(name: str, alb_p: Path, emit_p: Path | None, rough: float = 0.22, metal: float = 0.08):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Emission Strength"].default_value = 1.0 if (emit_p and emit_p.exists()) else 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    ta = nt.nodes.new("ShaderNodeTexImage")
    ia = bpy.data.images.load(str(alb_p))
    ia.colorspace_settings.name = "sRGB"
    ia.pack()
    ta.image = ia
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])

    if emit_p and emit_p.exists():
        te = nt.nodes.new("ShaderNodeTexImage")
        ie = bpy.data.images.load(str(emit_p))
        ie.colorspace_settings.name = "sRGB"
        ie.pack()
        te.image = ie
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
    return mat


# 8-bay shopfront sheet UVs (2048x2048, 2x4 grid, Blender UV v=0 bottom, v=1 top)
SHOP_SLOT_UV = {
    "cafe":             (0.002, 0.752, 0.498, 0.998),
    "cafe_shadow":      (0.502, 0.752, 0.998, 0.998),
    "bakery":           (0.002, 0.502, 0.498, 0.748),
    "noodle_roast":     (0.502, 0.502, 0.998, 0.748),
    "pharmacy_sticker": (0.002, 0.252, 0.498, 0.498),
    "convenience":      (0.502, 0.252, 0.998, 0.498),
    "shutter_cat":      (0.002, 0.002, 0.498, 0.248),
    "bank_lobby":       (0.502, 0.002, 0.998, 0.248),
}
SHOP_KIND_CYCLES = {
    "cafe":         ["cafe", "cafe_shadow", "bakery", "cafe_shadow", "cafe", "shutter_cat"],
    "bakery":       ["bakery", "cafe_shadow", "cafe", "shutter_cat"],
    "noodle_roast": ["noodle_roast", "cafe_shadow", "cafe", "shutter_cat"],
    "pharmacy":     ["pharmacy_sticker", "shutter_cat", "convenience"],
    "convenience":  ["convenience", "pharmacy_sticker", "shutter_cat"],
    "bank_lobby":   ["bank_lobby"],
    "lobby":        ["bank_lobby"],
    "shutter_cat":  ["shutter_cat", "convenience"],
}

AD_UV_LANDSCAPE = (0.002, 0.502, 0.498, 0.998)
AD_UV_WIDE      = (0.002, 0.002, 0.498, 0.498)
AD_UV_PORTRAIT  = (0.502, 0.002, 0.998, 0.998)


def _surveyed_obb(row: dict, cx: float, cy: float, cz: float, angle_deg: float):
    """Compute the building's clean rotated OBB (ne0, ne1, nw0, nw1, z0, z1, skirt_z)
    from its surveyed footprint_geometry (fallback clipped_geometry) and surveyed height."""
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)

    def _rings(g):
        if g["type"] == "Polygon":
            return [g["coordinates"][0]]
        if g["type"] == "MultiPolygon":
            return [p[0] for p in g["coordinates"]]
        return []

    nes, nws = [], []
    geom = row.get("footprint_geometry") or row["clipped_geometry"]
    for ring in _rings(geom):
        for px, pz in ring:
            bx = px - cx
            by = -(pz - cz)
            nes.append(bx * ca + by * sa)
            nws.append(bx * (-sa) + by * ca)
    z0 = float(row["ground"]) - cy
    z1 = z0 + float(row["height"])
    skirt_z = float(row["skirt_bottom"]) - cy
    return min(nes), max(nes), min(nws), max(nws), z0, z1, skirt_z


def _side_basis(side: str, ax: Vector, ay: Vector, ne0: float, ne1: float, nw0: float, nw1: float):
    """Return (origin_xy_bottom_left, u_dir_left_to_right, n_dir_outward, width_m)
    such that looking at the facade from outside: +u goes left->right, +Z goes up, +n points at viewer."""
    if side == "E":  # +ax outward (Connaught Rd NE)
        n_dir = ax.copy()
        u_dir = ay.copy()  # (-n.y, n.x) -> left to right when facing facade from outside
        origin = ax * ne1 + ay * nw0
        width = nw1 - nw0
    elif side == "W":  # -ax outward (Des Voeux Rd SW)
        n_dir = -ax
        u_dir = -ay
        origin = ax * ne0 + ay * nw1
        width = nw1 - nw0
    elif side == "N":  # +ay outward (Pottinger St NW)
        n_dir = ay.copy()
        u_dir = -ax
        origin = ax * ne1 + ay * nw1
        width = ne1 - ne0
    else:  # "S", -ay outward (Douglas/Pedder SE)
        n_dir = -ay
        u_dir = ax.copy()
        origin = ax * ne0 + ay * nw0
        width = ne1 - ne0
    return origin, u_dir, n_dir, max(0.5, width)


def _compute_master_bays(width_m: float, target_bay_m: float, prefer_even: bool = True) -> int:
    n = max(1, int(round(width_m / max(1.6, target_bay_m))))
    if prefer_even and n >= 4 and (n % 2 == 1):
        # Prefer even bay count so ground floor shop bays pair cleanly 2:1 with tower bays!
        n_lo, n_hi = n - 1, n + 1
        if abs(width_m / n_lo - target_bay_m) <= abs(width_m / n_hi - target_bay_m):
            n = n_lo
        else:
            n = n_hi
    return max(1, n)


def _build_facade_zone_3d(
    wall_buckets: dict[str, _MeshBucket],
    glass_bucket: _MeshBucket,
    metal_bucket: _MeshBucket,
    origin_xy: Vector,
    u_dir: Vector,
    n_dir: Vector,
    width_m: float,
    z_base_world: float,
    zone: dict,
    n_bays: int,
    seed_f: float,
    ad_masks: list[tuple[float, float, float, float]],
):
    """Generate true 3D architectural facade geometry for one vertical zone on one side:
      - Recessed ArchGlassV4 plane with exact per-pane (0..N_bays, 0..N_floors) UVs
      - Crisp 3D projecting piers (continuous vertical columns) & horizontal spandrel beams
      - Slim 3D metallic window mullions/frames inside the reveals
      - Bay-aligned UVs on all wall cladding so stone/metal panel seams align 1:1 with openings!
    """
    z0 = z_base_world + float(zone["z0"])
    z1 = z_base_world + float(zone["z1"])
    zh = z1 - z0
    if zh < 0.25 or width_m < 0.8:
        return

    style = zone.get("style", "blank")
    mat_name = zone.get("material", "precast_stone")
    wall_rgb = _srgb_hex_to_linear(zone.get("wall", "#d8d4ca"))
    wall_rgba = (*wall_rgb, 1.0)
    wb = wall_buckets.setdefault(mat_name, _MeshBucket())
    bay_w = width_m / n_bays
    up = Vector((0.0, 0.0, 1.0))

    # Solid blank wall or architectural mechanical louvre band
    if style == "blank":
        pt = origin_xy + u_dir * (width_m * 0.5) + up * ((z0 + z1) * 0.5) - n_dir * 0.14
        wb.add_box(pt, u_dir, n_dir, width_m, 0.28, zh, wall_rgba,
                   uv_tile_u=bay_w, uv_tile_v=max(1.2, min(3.4, zh)), skip_back=True)
        return

    if style == "louvre":
        # Recessed dark louvre backing + crisp horizontal 3D architectural louvre blades
        dark_rgba = (*tuple(c * 0.45 for c in wall_rgb), 1.0)
        pt_back = origin_xy + u_dir * (width_m * 0.5) + up * ((z0 + z1) * 0.5) - n_dir * 0.18
        wb.add_box(pt_back, u_dir, n_dir, width_m, 0.12, zh, dark_rgba,
                   uv_tile_u=bay_w, uv_tile_v=2.4, skip_back=True)
        # Corner piers flanking louvres
        pier_w = max(0.32, bay_w * 0.16)
        for u_c in (pier_w * 0.5, width_m - pier_w * 0.5):
            pt_p = origin_xy + u_dir * u_c + up * ((z0 + z1) * 0.5) - n_dir * 0.10
            wb.add_box(pt_p, u_dir, n_dir, pier_w, 0.20, zh, wall_rgba,
                       uv_tile_u=bay_w, uv_tile_v=2.4, skip_back=True)
        # Horizontal louvre slats every 0.42m
        n_slats = max(2, int(zh / 0.42))
        slat_rgba = (*tuple(c * 0.88 for c in wall_rgb), 1.0)
        for si in range(n_slats):
            sz = z0 + (si + 0.5) * (zh / n_slats)
            pt_s = origin_xy + u_dir * (width_m * 0.5) + up * sz - n_dir * 0.08
            metal_bucket.add_box(pt_s, u_dir, n_dir, width_m - 2.0 * pier_w + 0.04, 0.14, 0.07,
                                 slat_rgba, skip_back=True)
        return

    # Windowed upper zone: punched_office / ribbon / curtain_wall / punched
    floor_h_target = max(2.6, float(zone.get("floor_h_m", 3.4)))
    n_floors = max(1, int(round(zh / floor_h_target)))
    fl_h = zh / n_floors

    is_curtain = style in ("curtain_wall",)
    is_ribbon = style in ("ribbon",)
    recess = float(zone.get("recess_m", 0.14 if is_curtain else (0.20 if is_ribbon else 0.24)))
    fin_proj = float(zone.get("fin_proj_m", 0.0))  # extra outward architectural fin depth!

    # Structural proportions (aligned to human architectural ratios)
    win_y0 = float(zone.get("win_y0", 0.14 if is_curtain else 0.24))
    win_y1 = float(zone.get("win_y1", 0.88 if is_curtain else 0.80))
    pier_frac = float(zone.get("win_x_margin", 0.07 if is_curtain else (0.10 if is_ribbon else 0.18)))
    pier_w = max(0.18, min(bay_w * 0.44, bay_w * pier_frac * 2.0))
    corner_pier_w = max(pier_w * 1.15, 0.36 if not is_curtain else 0.24)
    spandrel_h = fl_h * (1.0 - (win_y1 - win_y0))
    sill_h = fl_h * win_y0
    lintel_h = fl_h * (1.0 - win_y1)

    glass_rgb = _srgb_hex_to_linear(zone.get("glass", "#1d2c38"))
    frame_rgb = _srgb_hex_to_linear(zone.get("frame", "#4a5058"))
    frame_rgba = (*frame_rgb, 1.0)
    # Encode win_kind in seed_f? No — keep seed_f clean in alpha (0.05..0.95)
    glass_rgba = (*glass_rgb, seed_f)

    # 1) Recessed continuous glass plane (exact per-pane UVs: 0..N_bays, 0..N_floors!)
    g_n_off = -recess
    g0 = origin_xy + n_dir * g_n_off + up * z0
    g1 = origin_xy + u_dir * width_m + n_dir * g_n_off + up * z0
    g2 = origin_xy + u_dir * width_m + n_dir * g_n_off + up * z1
    g3 = origin_xy + n_dir * g_n_off + up * z1
    glass_bucket.add_quad(
        g0, g1, g2, g3,
        [(0.0, 0.0), (float(n_bays), 0.0), (float(n_bays), float(n_floors)), (0.0, float(n_floors))],
        glass_rgba,
    )

    # 2) Continuous 3D Horizontal Spandrel Beams (one per floor boundary + top lintel + bottom sill)
    # Bottom sill beam (z0 .. z0 + sill_h)
    if sill_h > 0.08:
        pt = origin_xy + u_dir * (width_m * 0.5) + up * (z0 + sill_h * 0.5) - n_dir * (recess * 0.5)
        wb.add_box(pt, u_dir, n_dir, width_m, recess + 0.02, sill_h, wall_rgba,
                   uv_tile_u=bay_w, uv_tile_v=fl_h, skip_back=True)
    # Intermediate floor spandrel beams (between floor j and j+1)
    for fi in range(1, n_floors):
        z_floor = z0 + fi * fl_h
        sb_bot = z_floor - lintel_h
        sb_top = z_floor + sill_h
        sb_h = sb_top - sb_bot
        if sb_h > 0.08:
            pt = origin_xy + u_dir * (width_m * 0.5) + up * ((sb_bot + sb_top) * 0.5) - n_dir * (recess * 0.5)
            wb.add_box(pt, u_dir, n_dir, width_m, recess + 0.02, sb_h, wall_rgba,
                       uv_tile_u=bay_w, uv_tile_v=fl_h, skip_back=True)
            # Subtle crisp projecting window sill drip lip (+0.035m) on punched/stone facades
            if not is_curtain and sill_h > 0.15:
                lip_pt = origin_xy + u_dir * (width_m * 0.5) + up * (sb_top - 0.04) + n_dir * 0.015
                wb.add_box(lip_pt, u_dir, n_dir, width_m + 0.02, 0.07, 0.08, wall_rgba,
                           uv_tile_u=bay_w, uv_tile_v=fl_h, skip_back=True)
    # Top lintel beam (z1 - lintel_h .. z1)
    if lintel_h > 0.08:
        pt = origin_xy + u_dir * (width_m * 0.5) + up * (z1 - lintel_h * 0.5) - n_dir * (recess * 0.5)
        wb.add_box(pt, u_dir, n_dir, width_m, recess + 0.02, lintel_h, wall_rgba,
                   uv_tile_u=bay_w, uv_tile_v=fl_h, skip_back=True)

    # 3) Continuous 3D Vertical Structural Piers (aligned 100% to bay boundaries i = 0..n_bays!)
    pier_depth = recess + fin_proj
    pier_center_n = -recess + pier_depth * 0.5
    fin_mat_bucket = metal_bucket if (is_curtain and fin_proj > 0.05) else wb
    fin_rgba = frame_rgba if (is_curtain and fin_proj > 0.05) else wall_rgba

    for bi in range(n_bays + 1):
        is_edge = (bi == 0 or bi == n_bays)
        if is_ribbon and not is_edge:
            # Ribbon windows: slim dark metallic mullions instead of thick stone piers!
            u_pos = bi * bay_w
            pt_m = origin_xy + u_dir * u_pos + up * ((z0 + z1) * 0.5) - n_dir * (recess - 0.035)
            metal_bucket.add_box(pt_m, u_dir, n_dir, 0.08, 0.07, zh, frame_rgba, skip_back=True)
            continue

        pw = corner_pier_w if is_edge else pier_w
        if bi == 0:
            u_pos = pw * 0.5
        elif bi == n_bays:
            u_pos = width_m - pw * 0.5
        else:
            u_pos = bi * bay_w
        pt_p = origin_xy + u_dir * u_pos + up * ((z0 + z1) * 0.5) + n_dir * pier_center_n
        target_b = wb if is_edge else fin_mat_bucket
        target_c = wall_rgba if is_edge else fin_rgba
        target_b.add_box(pt_p, u_dir, n_dir, pw, pier_depth + 0.02, zh, target_c,
                         uv_tile_u=bay_w, uv_tile_v=fl_h, skip_back=True)

    # 4) Crisp 3D Metallic Window Frame Mullions inside reveals (gives real specular catch-lights!)
    mull_n = -recess + 0.035
    if not is_ribbon:
        # Thin horizontal transom bar at top/bottom of glass reveal for crisp metallic window outline
        for fi in range(n_floors):
            wz0 = z0 + fi * fl_h + sill_h
            wz1 = z0 + fi * fl_h + fl_h * win_y1
            for wz in (wz0 + 0.025, wz1 - 0.025):
                pt_h = origin_xy + u_dir * (width_m * 0.5) + up * wz + n_dir * mull_n
                metal_bucket.add_box(pt_h, u_dir, n_dir, width_m - 0.06, 0.06, 0.05, frame_rgba, skip_back=True)
        # Optional center sub-mullion inside wide bays
        if int(zone.get("sub_mullions", 0)) >= 1:
            for bi in range(n_bays):
                u_mid = (bi + 0.5) * bay_w
                pt_sm = origin_xy + u_dir * u_mid + up * ((z0 + z1) * 0.5) + n_dir * mull_n
                metal_bucket.add_box(pt_sm, u_dir, n_dir, 0.055, 0.055, zh, frame_rgba, skip_back=True)


def _build_ground_floor_3d(
    wall_buckets: dict[str, _MeshBucket],
    metal_bucket: _MeshBucket,
    soffit_glow_bucket: _MeshBucket,
    shop_bucket: _MeshBucket,
    origin_xy: Vector,
    u_dir: Vector,
    n_dir: Vector,
    width_m: float,
    z_base_world: float,
    gf_h: float,
    n_tower_bays: int,
    gf_cfg: dict,
    terrain_fn=None,
    road_clear_fn=None,
):
    """Build a crisp, human-designed 3D architectural ground floor locked 1:1 to the tower bay grid:
      - Structural columns aligned directly under the upper tower piers!
      - Recessed high-res shopfront or sleek bank lobby glazing inside 3D granite/metal frames!
      - Slim, architectural canopy (0.34m thick, never a weird chunky 2F cuboid!) with warm under-canopy LED soffit strip!
    """
    up = Vector((0.0, 0.0, 1.0))
    mat_name = gf_cfg.get("material", "granite_ashlar")
    wall_rgb = _srgb_hex_to_linear(gf_cfg.get("wall", "#343432"))
    wall_rgba = (*wall_rgb, 1.0)
    trim_rgb = _srgb_hex_to_linear(gf_cfg.get("frame", "#44484e"))
    trim_rgba = (*trim_rgb, 1.0)
    canopy_rgb = _srgb_hex_to_linear(gf_cfg.get("canopy_color", "#3a3e44"))
    canopy_rgba = (*canopy_rgb, 1.0)
    wb = wall_buckets.setdefault(mat_name, _MeshBucket())

    # Choose ground-floor shop bay count as an exact harmonic divisor of n_tower_bays
    if n_tower_bays >= 6 and n_tower_bays % 2 == 0 and (width_m / (n_tower_bays // 2)) <= 5.4:
        n_gf_bays = n_tower_bays // 2
    elif width_m >= 7.5 and n_tower_bays >= 3:
        n_gf_bays = max(2, min(6, int(round(width_m / 4.2))))
        # Prefer divisor of n_tower_bays when close
        for cand in (n_tower_bays // 2, n_tower_bays // 3, n_tower_bays):
            if cand >= 1 and 2.6 <= width_m / cand <= 5.4:
                n_gf_bays = cand
                break
    else:
        n_gf_bays = max(1, int(round(width_m / 3.8)))

    bay_w = width_m / n_gf_bays
    col_w = max(0.38, min(0.62, bay_w * 0.13))
    plinth_h = 0.24
    fascia_h = max(0.75, min(1.35, gf_h * 0.24))
    open_z0 = z_base_world + plinth_h
    open_z1 = z_base_world + gf_h - fascia_h
    slope_mode = gf_cfg.get("slope_mode", "flush_plinth")
    # Keep shopfront recess strictly <= 0.26 m so glazing stays in front of the -0.28 m solid core wall.
    # NEVER push columns outward into the sidewalk or street!
    recess = 0.26

    # 1) Solid continuous fascia frieze beam along top of ground floor (aligned across full width)
    pt_f = origin_xy + u_dir * (width_m * 0.5) + up * (open_z1 + fascia_h * 0.5) - n_dir * (recess * 0.5)
    wb.add_box(pt_f, u_dir, n_dir, width_m, recess + 0.08, fascia_h, wall_rgba,
               uv_tile_u=bay_w, uv_tile_v=fascia_h, skip_back=True)

    # 2) Structural columns aligned at every ground-floor bay boundary (ALWAYS extending down to terrain; never float!)
    for bi in range(n_gf_bays + 1):
        cw = col_w * 1.15 if (bi == 0 or bi == n_gf_bays) else col_w
        if bi == 0:
            u_c = cw * 0.5
        elif bi == n_gf_bays:
            u_c = width_m - cw * 0.5
        else:
            u_c = bi * bay_w
        col_bot = z_base_world
        if terrain_fn is not None:
            col_xy = origin_xy + u_dir * u_c + n_dir * 0.15
            ty_col = terrain_fn(col_xy.x, col_xy.y)
            if z_base_world > ty_col + 0.05:
                col_bot = ty_col - 0.45
        col_top = z_base_world + (gf_h - fascia_h)
        pt_c = origin_xy + u_dir * u_c + up * ((col_bot + col_top) * 0.5) - n_dir * (recess * 0.5)
        wb.add_box(pt_c, u_dir, n_dir, cw, recess + 0.06, col_top - col_bot, wall_rgba,
                   uv_tile_u=bay_w, uv_tile_v=gf_h, skip_back=True)

    # 3) Recessed shopfront / bank lobby bays (curb-aware: NEVER intrude into carriageway!)
    shop_kind = gf_cfg.get("shop_kind", "bank_lobby")
    mix_cat = bool(gf_cfg.get("mix_shutter_cat", shop_kind not in ("bank_lobby", "lobby")))
    cycle = SHOP_KIND_CYCLES.get(shop_kind, ["cafe", "cafe_shadow", "bakery", "shutter_cat"])
    kerb_wb = wall_buckets.setdefault("granite_ashlar", _MeshBucket())
    pave_wb = wall_buckets.setdefault("precast_stone", _MeshBucket())
    kerb_rgba = (*_srgb_hex_to_linear("#4a3e36"), 1.0)
    pave_rgba = (*_srgb_hex_to_linear("#8c8880"), 1.0)
    rail_rgba = (*_srgb_hex_to_linear("#b8bec4"), 1.0)
    prev_terrace_z = None

    for bi in range(n_gf_bays):
        u_lo = (col_w * 1.15) if bi == 0 else (bi * bay_w + col_w * 0.5)
        u_hi = (width_m - col_w * 1.15) if bi == n_gf_bays - 1 else ((bi + 1) * bay_w - col_w * 0.5)
        ow = u_hi - u_lo
        if ow < 1.0 or (open_z1 - open_z0) < 1.4:
            continue
        u_mid = (u_lo + u_hi) * 0.5

        # Sample terrain and exact road carriageway clearance at the facade line
        ty_lo = ty_mid = ty_hi = z_base_world
        if terrain_fn is not None:
            p_lo = origin_xy + u_dir * u_lo + n_dir * 0.35
            p_mid = origin_xy + u_dir * u_mid + n_dir * 0.35
            p_hi = origin_xy + u_dir * u_hi + n_dir * 0.35
            ty_lo = terrain_fn(p_lo.x, p_lo.y)
            ty_mid = terrain_fn(p_mid.x, p_mid.y)
            ty_hi = terrain_fn(p_hi.x, p_hi.y)
        ty_uphill = max(ty_lo, ty_hi)
        ty_downhill = min(ty_lo, ty_hi)

        # Curb-aware sidewalk depth: NEVER cross into the road carriageway!
        d_curb = 99.0
        if road_clear_fn is not None:
            f_lo = origin_xy + u_dir * u_lo
            f_mid = origin_xy + u_dir * u_mid
            f_hi = origin_xy + u_dir * u_hi
            d_curb = min(
                road_clear_fn(f_lo.x, f_lo.y),
                road_clear_fn(f_mid.x, f_mid.y),
                road_clear_fn(f_hi.x, f_hi.y),
            )
            # Verify the normal actually faces TOWARD the road (clearance decreases outward along n_dir)
            f_out = origin_xy + u_dir * u_mid + n_dir * 0.5
            faces_road = road_clear_fn(f_out.x, f_out.y) < road_clear_fn(f_mid.x, f_mid.y) - 0.15
        else:
            faces_road = False

        sidewalk_d = max(0.0, min(2.6, d_curb - 0.14)) if (faces_road and d_curb < 6.0) else 0.0
        # "pavement": false marks a face that does not front a road, such as one onto a
        # surveyed public stair (tools/source/city/csdi/<block>/site_features.json). The
        # clearance above comes from district.json road lines, which can pass a few metres
        # from such a face, so without this the face gets a slab and kerb across the stair.
        if not gf_cfg.get("pavement", True):
            sidewalk_d = 0.0
        at_street_level = abs(z_base_world - ty_mid) <= 1.8
        bay_u_lo, bay_u_hi = u_lo, u_hi
        pl_bot = min(z_base_world, ty_downhill - 1.20)

        if slope_mode == "stepped_terrace" and sidewalk_d >= 0.70 and at_street_level and terrain_fn is not None:
            # Option B + B1: curb-aware midpoint-level stepped terrace anchored to actual street height (ty_mid + 0.12)
            # + 14 cm granite kerb + HK Type II railing strictly ON the kerb edge when kerb clearance >= 1.10 m!
            tz = ty_mid + 0.12
            terrace_d = sidewalk_d
            if prev_terrace_z is not None and abs(tz - prev_terrace_z) > 0.16 and ow > 1.65:
                stair_w = min(1.15, ow * 0.36)
                # Solid masonry wall behind stairs (NEVER glass/storefront/ad behind a stair!)
                sw_c = origin_xy + u_dir * (u_lo + stair_w * 0.5) + up * ((pl_bot + open_z1) * 0.5) - n_dir * (recess * 0.45)
                wb.add_box(sw_c, u_dir, n_dir, stair_w + 0.04, recess * 0.9, open_z1 - pl_bot, wall_rgba,
                           uv_tile_u=1.5, uv_tile_v=2.0, skip_back=True)
                n_st = 3
                for si in range(n_st):
                    sz = prev_terrace_z + (tz - prev_terrace_z) * ((si + 1) / n_st)
                    su = u_lo + (si + 0.5) * (stair_w / n_st)
                    st_h = max(0.25, sz - pl_bot)
                    pt_st = origin_xy + u_dir * su + up * (pl_bot + st_h * 0.5) + n_dir * (terrace_d * 0.5)
                    pave_wb.add_box(pt_st, u_dir, n_dir, stair_w / n_st + 0.02, terrace_d, st_h, pave_rgba,
                                    uv_tile_u=1.2, uv_tile_v=1.2)
                bay_u_lo = u_lo + stair_w
            land_w = max(0.5, bay_u_hi - bay_u_lo)
            land_mid = (bay_u_lo + bay_u_hi) * 0.5
            land_h = max(0.25, tz - pl_bot)
            pt_land = origin_xy + u_dir * land_mid + up * (pl_bot + land_h * 0.5) + n_dir * (terrace_d * 0.5)
            pave_wb.add_box(pt_land, u_dir, n_dir, land_w + 0.04, terrace_d, land_h, pave_rgba,
                            uv_tile_u=1.8, uv_tile_v=1.8)
            # Low 14 cm dressed granite kerb strictly at sidewalk_d (never inside carriageway!)
            kerb_z = ty_mid + 0.14
            kerb_h = max(0.24, kerb_z - pl_bot)
            pt_kb = origin_xy + u_dir * u_mid + up * (pl_bot + kerb_h * 0.5) + n_dir * (terrace_d + 0.08)
            kerb_wb.add_box(pt_kb, u_dir, n_dir, ow + col_w, 0.18, kerb_h, kerb_rgba, uv_tile_u=1.0, uv_tile_v=0.5)
            # Authentic HK Type II railing strictly on the kerb edge ONLY when sidewalk >= 1.10 m
            if terrace_d >= 1.10:
                rail_n = terrace_d + 0.08
                rail_h = 0.98
                pt_rt = origin_xy + u_dir * u_mid + up * (kerb_z + rail_h) + n_dir * rail_n
                pt_rb = origin_xy + u_dir * u_mid + up * (kerb_z + 0.15) + n_dir * rail_n
                metal_bucket.add_box(pt_rt, u_dir, n_dir, ow + col_w * 0.8, 0.036, 0.04, rail_rgba)
                metal_bucket.add_box(pt_rb, u_dir, n_dir, ow + col_w * 0.8, 0.032, 0.034, rail_rgba)
                n_pickets = max(4, int(round(ow / 0.36)))
                for pi in range(n_pickets + 1):
                    pu = u_lo + (pi / n_pickets) * ow
                    pt_pk = origin_xy + u_dir * pu + up * (kerb_z + rail_h * 0.5) + n_dir * rail_n
                    metal_bucket.add_box(pt_pk, u_dir, n_dir, 0.022, 0.022, rail_h, rail_rgba)
            prev_terrace_z = tz
            bay_open_z0 = max(open_z0, tz + 0.04)
        else:
            # Option A / C: paved pedestrian sidewalk slab up to the kerb whenever at street level
            if sidewalk_d >= 0.45 and at_street_level and terrain_fn is not None:
                sw_z = ty_mid + 0.14
                sw_h = max(0.30, sw_z - pl_bot)
                pt_sw = origin_xy + u_dir * u_mid + up * (pl_bot + sw_h * 0.5) + n_dir * (sidewalk_d * 0.5)
                pave_wb.add_box(pt_sw, u_dir, n_dir, ow + col_w, sidewalk_d, sw_h, pave_rgba, uv_tile_u=1.8, uv_tile_v=1.8)
                pt_kb = origin_xy + u_dir * u_mid + up * (pl_bot + sw_h * 0.5) + n_dir * (sidewalk_d + 0.08)
                kerb_wb.add_box(pt_kb, u_dir, n_dir, ow + col_w, 0.18, sw_h, kerb_rgba, uv_tile_u=1.0, uv_tile_v=0.5)
            bay_open_z0 = max(open_z0, ty_uphill + 0.10) if (ty_uphill - z_base_world) < 2.2 else open_z0

        eff_w = bay_u_hi - bay_u_lo
        eff_mid = (bay_u_lo + bay_u_hi) * 0.5

        # If uphill slope buries the opening, bay is too narrow for a lobby door,
        # OR bay is perched on a cliff far above street level -> solid matte wall.
        min_open_w = 1.85 if shop_kind in ("bank_lobby", "lobby") else 0.95
        if eff_w < min_open_w or (open_z1 - bay_open_z0) < 1.1 or not at_street_level:
            pt_solid = origin_xy + u_dir * eff_mid + up * ((pl_bot + open_z1) * 0.5) - n_dir * (recess * 0.5)
            wb.add_box(pt_solid, u_dir, n_dir, eff_w + 0.04, recess * 0.95, open_z1 - pl_bot, wall_rgba,
                       uv_tile_u=bay_w, uv_tile_v=1.6, skip_back=True)
            continue

        # Solid honed granite plinth from pl_bot up to bay_open_z0
        pl_top = bay_open_z0
        pt_pl = origin_xy + u_dir * eff_mid + up * ((pl_bot + pl_top) * 0.5) - n_dir * (recess * 0.55)
        wb.add_box(pt_pl, u_dir, n_dir, eff_w + 0.04, recess * 0.9, max(0.15, pl_top - pl_bot), wall_rgba,
                   uv_tile_u=bay_w, uv_tile_v=1.2, skip_back=True)

        # Slim metallic perimeter frame inside the opening
        fr_t = 0.07
        pt_top = origin_xy + u_dir * eff_mid + up * (open_z1 - fr_t * 0.5) - n_dir * (recess - 0.05)
        metal_bucket.add_box(pt_top, u_dir, n_dir, eff_w, 0.10, fr_t, trim_rgba, skip_back=True)
        for side_u in (bay_u_lo + fr_t * 0.5, bay_u_hi - fr_t * 0.5):
            pt_side = origin_xy + u_dir * side_u + up * ((bay_open_z0 + open_z1) * 0.5) - n_dir * (recess - 0.05)
            metal_bucket.add_box(pt_side, u_dir, n_dir, fr_t, 0.10, open_z1 - bay_open_z0, trim_rgba, skip_back=True)

        # Recessed high-res shopfront / lobby quad (sits strictly above bay_open_z0!)
        if mix_cat and n_gf_bays >= 3 and bi == n_gf_bays - 1:
            slot = "shutter_cat"
        else:
            slot = cycle[bi % len(cycle)]
        su0, sv0, su1, sv1 = SHOP_SLOT_UV[slot]
        qz0, qz1 = bay_open_z0 + 0.01, open_z1 - fr_t + 0.01
        qu0, qu1 = bay_u_lo + fr_t - 0.01, bay_u_hi - fr_t + 0.01
        q_off = -recess + 0.02
        p0 = origin_xy + u_dir * qu0 + n_dir * q_off + up * qz0
        p1 = origin_xy + u_dir * qu1 + n_dir * q_off + up * qz0
        p2 = origin_xy + u_dir * qu1 + n_dir * q_off + up * qz1
        p3 = origin_xy + u_dir * qu0 + n_dir * q_off + up * qz1
        shop_bucket.add_quad(p0, p1, p2, p3, [(su0, sv0), (su1, sv0), (su1, sv1), (su0, sv1)], (1, 1, 1, 1))

    # 4) Sleek, Human-Scale Architectural Canopy (clamped behind kerb so it NEVER overhangs carriageway!)
    if gf_cfg.get("canopy", True):
        can_d = float(gf_cfg.get("canopy_depth_m", 1.25))
        if road_clear_fn is not None:
            fm = origin_xy + u_dir * (width_m * 0.5)
            dc_mid = road_clear_fn(fm.x, fm.y)
            fo = fm + n_dir * 0.5
            if dc_mid < 5.5 and road_clear_fn(fo.x, fo.y) < dc_mid - 0.12:
                can_d = min(can_d, max(0.38, dc_mid - 0.35))
        can_t = float(gf_cfg.get("canopy_thick_m", 0.32))
        can_z = z_base_world + float(gf_cfg.get("canopy_z_m", gf_h))
        pt_can = origin_xy + u_dir * (width_m * 0.5) + up * (can_z - can_t * 0.5) + n_dir * (can_d * 0.5 - 0.04)
        metal_bucket.add_box(pt_can, u_dir, n_dir, width_m - 0.04, can_d, can_t, canopy_rgba)
        # Subtle warm recessed under-canopy LED soffit light strip (illuminates storefronts cleanly at night!)
        led_z = can_z - can_t - 0.008
        led_n0, led_n1 = 0.25, 0.42
        l0 = origin_xy + u_dir * 0.45 + n_dir * led_n0 + up * led_z
        l1 = origin_xy + u_dir * (width_m - 0.45) + n_dir * led_n0 + up * led_z
        l2 = origin_xy + u_dir * (width_m - 0.45) + n_dir * led_n1 + up * led_z
        l3 = origin_xy + u_dir * 0.45 + n_dir * led_n1 + up * led_z
        # Downward-facing quad (-Z normal)
        soffit_glow_bucket.add_quad(l0, l3, l2, l1, [(0, 0), (0, 1), (1, 1), (1, 0)], (1, 1, 1, 1))


def _build_framed_box_graphic(
    metal_bucket: _MeshBucket,
    gfx_bucket: _MeshBucket,
    origin_xy: Vector,
    u_dir: Vector,
    n_dir: Vector,
    u_center: float,
    z_center: float,
    w_m: float,
    h_m: float,
    depth_m: float,
    uv_rect: tuple[float, float, float, float],
    bezel_m: float = 0.09,
    frame_hex: str = "#282c32",
    n_start: float = 0.0,
):
    """Mount a real 3D framed lightbox/billboard cabinet (outer dark steel housing + flush graphic face)."""
    up = Vector((0.0, 0.0, 1.0))
    f_rgba = (*_srgb_hex_to_linear(frame_hex), 1.0)
    # 3D metal backing cabinet
    c_pt = origin_xy + u_dir * u_center + up * z_center + n_dir * (n_start + depth_m * 0.5)
    metal_bucket.add_box(c_pt, u_dir, n_dir, w_m, depth_m, h_m, f_rgba)
    # Slim front 3D bezel trim strips (top, bottom, left, right) projecting +0.03m proud of graphic
    bz_n = n_start + depth_m + 0.015
    for sz in (-h_m * 0.5 + bezel_m * 0.5, h_m * 0.5 - bezel_m * 0.5):
        metal_bucket.add_box(origin_xy + u_dir * u_center + up * (z_center + sz) + n_dir * bz_n,
                             u_dir, n_dir, w_m, 0.03, bezel_m, f_rgba, skip_back=True)
    for su in (-w_m * 0.5 + bezel_m * 0.5, w_m * 0.5 - bezel_m * 0.5):
        metal_bucket.add_box(origin_xy + u_dir * (u_center + su) + up * z_center + n_dir * bz_n,
                             u_dir, n_dir, bezel_m, 0.03, h_m - 2.0 * bezel_m, f_rgba, skip_back=True)
    # Graphic front face flush inside bezel
    gw = max(0.2, w_m - 2.0 * bezel_m + 0.02)
    gh = max(0.2, h_m - 2.0 * bezel_m + 0.02)
    fn = n_start + depth_m + 0.008
    g_c = origin_xy + u_dir * u_center + up * z_center + n_dir * fn
    p0 = g_c - u_dir * (gw * 0.5) - up * (gh * 0.5)
    p1 = g_c + u_dir * (gw * 0.5) - up * (gh * 0.5)
    p2 = g_c + u_dir * (gw * 0.5) + up * (gh * 0.5)
    p3 = g_c - u_dir * (gw * 0.5) + up * (gh * 0.5)
    u0, v0, u1, v1 = uv_rect
    gfx_bucket.add_quad(p0, p1, p2, p3, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], (1, 1, 1, 1))


def build_clean_arch_block_v4(block_name: str, manifest: dict, specs: dict, out_tex_dir: Path):
    """Build clean parametric 3D architectural geometry for every building in `block_name`
    that enables `arch_v4`, returning a list of Blender objects ready for GLB export."""
    cx, cy, cz = manifest["center"]

    wall_buckets: dict[str, _MeshBucket] = {}
    glass_bucket = _MeshBucket()
    metal_bucket = _MeshBucket()
    soffit_glow_bucket = _MeshBucket()
    shop_bucket = _MeshBucket()
    sign_bucket = _MeshBucket()
    ad_bucket = _MeshBucket()

    # Load crisp signboard sheet metadata
    signs_meta_p = out_tex_dir / f"{block_name}_signs.json"
    signs_meta = json.loads(signs_meta_p.read_text()) if signs_meta_p.exists() else {}
    slot_uvs = signs_meta.get("slot_uvs", {})
    placements_by_bid: dict[str, list[dict]] = {}
    for pl in signs_meta.get("placements", []):
        placements_by_bid.setdefault(pl["bid"], []).append(pl)

    up = Vector((0.0, 0.0, 1.0))
    terrain_fn = _load_terrain_sampler(cx, cy, cz)
    road_clear_fn = _load_road_clearance_fn(cx, cz)

    for row in manifest["buildings"]:
        bid = row["id"]
        sp = specs[bid]
        if sp.get("omit_in_build", False) or sp.get("use_survey_mesh", False):
            continue

        arch = sp.get("arch_v4", {})
        angle_deg = float((sp.get("elevation_axes") or {}).get("angle_deg", 0.0))
        ang = math.radians(angle_deg)
        ax = Vector((math.cos(ang), math.sin(ang), 0.0))
        ay = Vector((-ax.y, ax.x, 0.0))

        ne0, ne1, nw0, nw1, z_ground, z_top, skirt_z = _surveyed_obb(row, cx, cy, cz, angle_deg)
        # Allow clean street-line alignment snaps strictly inside surveyed bounds (eliminates photogrammetry bulges!)
        box_ov = arch.get("obb_override", {})
        ne0 = float(box_ov.get("ne0", ne0))
        ne1 = float(box_ov.get("ne1", ne1))
        nw0 = float(box_ov.get("nw0", nw0))
        nw1 = float(box_ov.get("nw1", nw1))
        h_total = z_top - z_ground

        seed_int = int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)
        seed_f = 0.08 + 0.84 * ((seed_int % 997) / 997.0)

        def_mat = sp.get("default_material", "precast_stone")
        blank_hex = sp.get("swatches", {}).get("blank", "#c8c4bc")
        roof_hex = sp.get("swatches", {}).get("roof", "#8e8c86")
        skirt_hex = sp.get("swatches", {}).get("skirt", "#444240")
        parapet_h = float(arch.get("parapet_h", 1.15 if h_total > 12.0 else 0.45))

        # 1) Foundation skirt (ground down to skirt_bottom; supports hillside skirt_boxes or omit_skirt)
        if not arch.get("omit_skirt", False):
            skirt_boxes = arch.get("skirt_boxes")
            if skirt_boxes:
                for sb in skirt_boxes:
                    s_ins = sb.get("insets", {})
                    s_ne0 = ne0 + float(s_ins.get("W", 0.0))
                    s_ne1 = ne1 - float(s_ins.get("E", 0.0))
                    s_nw0 = nw0 + float(s_ins.get("S", 0.0))
                    s_nw1 = nw1 - float(s_ins.get("N", 0.0))
                    if s_ne1 - s_ne0 < 0.8 or s_nw1 - s_nw0 < 0.8:
                        continue
                    sz_bot = float(sb.get("z_bottom", skirt_z - z_ground)) + z_ground
                    sz_top = float(sb.get("z_top", 0.0)) + z_ground
                    sh = max(0.4, sz_top - sz_bot)
                    sc = ax * ((s_ne0 + s_ne1) * 0.5) + ay * ((s_nw0 + s_nw1) * 0.5) + up * (sz_bot + sh * 0.5)
                    s_mat = sb.get("material", "granite_ashlar")
                    s_rgba = (*_srgb_hex_to_linear(sb.get("color", skirt_hex)), 1.0)
                    wall_buckets.setdefault(s_mat, _MeshBucket()).add_box(
                        sc, ax, ay, s_ne1 - s_ne0, s_nw1 - s_nw0, sh, s_rgba
                    )
            else:
                sk_h = max(0.5, z_ground - skirt_z)
                sk_center = ax * ((ne0 + ne1) * 0.5) + ay * ((nw0 + nw1) * 0.5) + up * (skirt_z + sk_h * 0.5)
                wall_buckets.setdefault("granite_ashlar", _MeshBucket()).add_box(
                    sk_center, ax, ay, ne1 - ne0, nw1 - nw0, sk_h, (*_srgb_hex_to_linear(skirt_hex), 1.0)
                )

        # 2) Build clean massing tiers (default: 1 clean tier covering 0..h_total-parapet_h)
        tiers = arch.get("tiers") or [
            {"z0": 0.0, "z1": max(1.0, h_total - parapet_h), "insets": {}}
        ]
        exposed_sides = set(arch.get("exposed_sides", ["E", "W", "N", "S"]))

        # Track master bay count & street facade geometry per side for signboards/billboards
        side_master_bays: dict[str, int] = {}

        for ti, tier in enumerate(tiers):
            base_tz0 = float(tier["z0"])
            base_tz1 = float(tier["z1"])
            if base_tz1 <= base_tz0 + 0.2:
                continue

            sub_boxes = tier.get("boxes") or [{"insets": tier.get("insets", {})}]
            for sbx in sub_boxes:
                tz0 = float(sbx.get("z0", base_tz0))
                tz1 = float(sbx.get("z1", base_tz1))
                if tz1 <= tz0 + 0.2:
                    continue
                ins = sbx.get("insets", tier.get("insets", {}))
                t_ne0 = ne0 + float(ins.get("W", 0.0))
                t_ne1 = ne1 - float(ins.get("E", 0.0))
                t_nw0 = nw0 + float(ins.get("S", 0.0))
                t_nw1 = nw1 - float(ins.get("N", 0.0))
                if t_ne1 - t_ne0 < 1.5 or t_nw1 - t_nw0 < 1.5:
                    continue
                box_exposed = set(sbx.get("exposed_sides", exposed_sides))

                # Inner solid core box (inset 0.28m on exposed sides so recessed 3D windows have a watertight dark interior!)
                c_ne0 = t_ne0 + (0.28 if "W" in box_exposed else 0.0)
                c_ne1 = t_ne1 - (0.28 if "E" in box_exposed else 0.0)
                c_nw0 = t_nw0 + (0.28 if "S" in box_exposed else 0.0)
                c_nw1 = t_nw1 - (0.28 if "N" in box_exposed else 0.0)
                core_c = ax * ((c_ne0 + c_ne1) * 0.5) + ay * ((c_nw0 + c_nw1) * 0.5) + up * (z_ground + (tz0 + tz1) * 0.5)
                core_mat = sbx.get("core_material", tier.get("core_material", def_mat))
                core_hex = sbx.get("core_color", tier.get("core_color", blank_hex))
                wall_buckets.setdefault(core_mat, _MeshBucket()).add_box(
                    core_c, ax, ay, max(0.5, c_ne1 - c_ne0), max(0.5, c_nw1 - c_nw0), tz1 - tz0,
                    (*_srgb_hex_to_linear(core_hex), 1.0), uv_tile_u=3.0, uv_tile_v=3.0,
                )

                # Crisp tier roof / terrace slab at top of tier box
                slab_c = ax * ((t_ne0 + t_ne1) * 0.5) + ay * ((t_nw0 + t_nw1) * 0.5) + up * (z_ground + tz1 - 0.14)
                wall_buckets.setdefault("painted_concrete", _MeshBucket()).add_box(
                    slab_c, ax, ay, t_ne1 - t_ne0, t_nw1 - t_nw0, 0.28,
                    (*_srgb_hex_to_linear(roof_hex), 1.0), uv_tile_u=4.0, uv_tile_v=4.0,
                )

                # Optional curved/chamfered architectural corner drums (e.g. Three Exchange Square)
                drums = sbx.get("corner_drums", tier.get("corner_drums"))
                if drums:
                    dr_r = float(drums.get("radius_m", 4.0))
                    dr_segs = int(drums.get("segments", 14))
                    dr_mat = drums.get("material", core_mat)
                    dr_rgba = (*_srgb_hex_to_linear(drums.get("color", core_hex)), 1.0)
                    dr_glass_rgba = (*_srgb_hex_to_linear(drums.get("glass", "#18242c")), seed_f)
                    dr_bands = bool(drums.get("glass_bands", True))
                    dr_fh = float(drums.get("floor_h_m", 3.6))
                    dr_inset = float(drums.get("center_inset_m", dr_r - 0.15))
                    dr_bkt = wall_buckets.setdefault(dr_mat, _MeshBucket())
                    for ck in drums.get("corners", ["NE", "NW", "SE", "SW"]):
                        d_ne = (t_ne1 - dr_inset) if "E" in ck else (t_ne0 + dr_inset)
                        d_nw = (t_nw1 - dr_inset) if "N" in ck else (t_nw0 + dr_inset)
                        d_xy = ax * d_ne + ay * d_nw
                        if not dr_bands:
                            dr_bkt.add_cylinder(d_xy + up * (z_ground + tz0), dr_r, tz1 - tz0, dr_rgba, segments=dr_segs, cap_top=True)
                        else:
                            n_fl = max(1, int(round((tz1 - tz0) / dr_fh)))
                            fh = (tz1 - tz0) / n_fl
                            sp_h = fh * 0.48
                            gl_h = fh - sp_h
                            for fl in range(n_fl):
                                fz = z_ground + tz0 + fl * fh
                                dr_bkt.add_cylinder(d_xy + up * fz, dr_r, sp_h * 0.55, dr_rgba, segments=dr_segs)
                                glass_bucket.add_cylinder(
                                    d_xy + up * (fz + sp_h * 0.55), max(0.4, dr_r - 0.16), gl_h,
                                    dr_glass_rgba, segments=dr_segs, uv_panes_u=10.0, uv_panes_v=1.0,
                                )
                                dr_bkt.add_cylinder(
                                    d_xy + up * (fz + sp_h * 0.55 + gl_h), dr_r, sp_h * 0.45,
                                    dr_rgba, segments=dr_segs, cap_top=(fl == n_fl - 1),
                                )

                # Build crisp 3D architectural facades on all exposed sides of this tier box
                for sk in ("E", "W", "N", "S"):
                    if sk not in box_exposed:
                        continue
                    sdef = sp.get("sides", {}).get(sk, {})
                    if sdef.get("blank_swatch"):
                        orig, u_d, n_d, w_m = _side_basis(sk, ax, ay, t_ne0, t_ne1, t_nw0, t_nw1)
                        pt_b = orig + u_d * (w_m * 0.5) + up * (z_ground + (tz0 + tz1) * 0.5) - n_d * 0.16
                        wall_buckets.setdefault(def_mat, _MeshBucket()).add_box(
                            pt_b, u_d, n_d, w_m, 0.32, tz1 - tz0,
                            (*_srgb_hex_to_linear(blank_hex), 1.0), uv_tile_u=3.0, uv_tile_v=3.2, skip_back=True,
                        )
                        continue

                    orig, u_d, n_d, w_m = _side_basis(sk, ax, ay, t_ne0, t_ne1, t_nw0, t_nw1)

                    dom_bay_m = 2.6
                    for z in sdef.get("zones", []):
                        if z.get("style") not in ("blank", "louvre", "shopfront", "retail", "lobby") and z.get("bay_m"):
                            dom_bay_m = float(z["bay_m"])
                            break
                    n_bays = _compute_master_bays(w_m, dom_bay_m, prefer_even=(w_m >= 9.0))
                    if sk not in side_master_bays:
                        side_master_bays[sk] = n_bays

                    gf_cfg = arch.get("ground_floor", {}).get(sk)
                    gf_h_used = 0.0
                    if tz0 <= 0.1 and gf_cfg and not sbx.get("skip_ground_floor", False):
                        gf_h_used = float(gf_cfg.get("height_m", 4.6))
                        _build_ground_floor_3d(
                            wall_buckets, metal_bucket, soffit_glow_bucket, shop_bucket,
                            orig, u_d, n_d, w_m, z_ground, gf_h_used, n_bays, gf_cfg,
                            terrain_fn=terrain_fn, road_clear_fn=road_clear_fn,
                        )

                    if tz0 <= 0.1 and arch.get("classical_portico", {}).get("side") == sk and not sbx.get("skip_ground_floor", False):
                        port = arch["classical_portico"]
                        col_h = float(port.get("height_m", 15.2))
                        col_r = float(port.get("radius_m", 0.58))
                        col_hex = port.get("color", "#263230")
                        col_rgba = (*_srgb_hex_to_linear(col_hex), 1.0)
                        gb = wall_buckets.setdefault("granite_ashlar", _MeshBucket())
                        for frac in (0.14, 0.86):
                            c_base = orig + u_d * (w_m * frac) + n_dir_off(n_d, col_r * 0.65) + up * z_ground
                            gb.add_box(c_base + up * 0.45, u_d, n_d, col_r * 2.25, col_r * 2.25, 0.90, col_rgba)
                            gb.add_cylinder(c_base + up * 0.90, col_r, col_h - 1.50, col_rgba, segments=16)
                            gb.add_box(c_base + up * (col_h - 0.30), u_d, n_d, col_r * 2.35, col_r * 2.35, 0.60, col_rgba)
                        ent_pt = orig + u_d * (w_m * 0.5) + up * (z_ground + col_h + 0.45) + n_d * (col_r * 0.72)
                        gb.add_box(ent_pt, u_d, n_d, w_m + 0.12, col_r * 2.4, 0.90, col_rgba, uv_tile_u=3.0, uv_tile_v=1.5)

                    for zone in sdef.get("zones", []):
                        if gf_h_used > 0.0 and zone.get("style") in ("shopfront", "retail", "lobby") and float(zone.get("z0", 0.0)) < 0.5:
                            continue
                        zz0 = max(tz0, gf_h_used, float(zone.get("z0", 0.0)))
                        zz1 = min(tz1, float(zone.get("z1", tz1)))
                        if zz1 <= zz0 + 0.25:
                            continue
                        z_copy = dict(zone)
                        z_copy["z0"] = zz0
                        z_copy["z1"] = zz1
                        if sk in set(arch.get("fin_sides", [])) and z_copy.get("style") in ("curtain_wall", "punched_office"):
                            z_copy["fin_proj_m"] = float(arch.get("fin_proj_m", 0.26))
                        _build_facade_zone_3d(
                            wall_buckets, glass_bucket, metal_bucket,
                            orig, u_d, n_d, w_m, z_ground, z_copy, n_bays, seed_f, [],
                        )

                    if not sbx.get("skip_attachments", False):
                        for sap in sp.get("ad_panels", []):
                            sap_sides = set(sap.get("sides", [sap["side"]] if "side" in sap else []))
                            if sk not in sap_sides:
                                continue
                            az0 = float(sap.get("z0", 6.0))
                            az1 = float(sap.get("z1", 15.0))
                            if az0 < tz0 - 0.5 or az1 > tz1 + 0.5:
                                continue
                            u0f = float(sap.get("u0_frac", 0.04))
                            u1f = float(sap.get("u1_frac", 0.96))
                            aw = w_m * (u1f - u0f)
                            ah = az1 - az0
                            au_c = w_m * (u0f + u1f) * 0.5
                            az_c = z_ground + (az0 + az1) * 0.5
                            aspect = aw / max(ah, 0.1)
                            if aspect < 0.82:
                                auv = AD_UV_PORTRAIT
                            elif aspect >= 2.8:
                                auv = AD_UV_WIDE
                            else:
                                auv = AD_UV_LANDSCAPE
                            _build_framed_box_graphic(
                                metal_bucket, ad_bucket, orig, u_d, n_d,
                                au_c, az_c, aw, ah, depth_m=0.22, uv_rect=auv,
                                bezel_m=0.14, frame_hex="#262a30", n_start=0.02,
                            )

                        for pl in placements_by_bid.get(bid, []):
                            if sk not in set(pl.get("sides", [])):
                                continue
                            sz0 = float(pl["z_bottom"])
                            sh = float(pl["height_m"])
                            if sz0 < tz0 - 0.3 or (sz0 + sh) > tz1 + 0.8:
                                continue
                            sw = min(float(pl["width_m"]), w_m - 0.5)
                            if sw < 2.0:
                                continue
                            n_off = 0.02
                            if tz0 <= 0.1 and gf_cfg and gf_cfg.get("canopy", True):
                                can_z = float(gf_cfg.get("canopy_z_m", gf_h_used))
                                if abs((sz0 + sh * 0.5) - can_z) < 0.85:
                                    n_off = float(gf_cfg.get("canopy_depth_m", 1.25)) - 0.02
                            uv_r = tuple(slot_uvs[pl["slot"]])
                            _build_framed_box_graphic(
                                metal_bucket, sign_bucket, orig, u_d, n_d,
                                w_m * 0.5, z_ground + sz0 + sh * 0.5, sw, sh,
                                depth_m=0.16, uv_rect=uv_r, bezel_m=0.06, frame_hex="#22252a", n_start=n_off,
                            )

        # 3) Clean Architectural Parapet Crown & Minimalist Rooftop Penthouse (per top-tier box!)
        top_tier = tiers[-1]
        top_z0 = z_ground + float(top_tier["z1"])
        rem_h = max(0.35, z_top - top_z0)
        p_wall_h = min(parapet_h, rem_h)
        p_t = 0.42
        crown_mat = arch.get("crown_material", def_mat)
        crown_hex = arch.get("crown_color", blank_hex)
        crown_rgba = (*_srgb_hex_to_linear(crown_hex), 1.0)
        cb = wall_buckets.setdefault(crown_mat, _MeshBucket())

        top_boxes_cfg = top_tier.get("boxes")
        if top_boxes_cfg:
            parapet_rects = []
            for bx in top_boxes_cfg:
                bins = bx.get("insets", {})
                bne0 = ne0 + float(bins.get("W", 0.0))
                bne1 = ne1 - float(bins.get("E", 0.0))
                bnw0 = nw0 + float(bins.get("S", 0.0))
                bnw1 = nw1 - float(bins.get("N", 0.0))
                if (bne1 - bne0) > 1.2 and (bnw1 - bnw0) > 1.2:
                    parapet_rects.append((bne0, bne1, bnw0, bnw1))
        else:
            ins = top_tier.get("insets", {})
            parapet_rects = [(
                ne0 + float(ins.get("W", 0.0)),
                ne1 - float(ins.get("E", 0.0)),
                nw0 + float(ins.get("S", 0.0)),
                nw1 - float(ins.get("N", 0.0)),
            )]

        for r_ne0, r_ne1, r_nw0, r_nw1 in parapet_rects:
            # 4 perimeter parapet walls hugging the ACTUAL top-tier box
            cb.add_box(ax * (r_ne1 - p_t * 0.5) + ay * ((r_nw0 + r_nw1) * 0.5) + up * (top_z0 + p_wall_h * 0.5),
                       ay, ax, r_nw1 - r_nw0, p_t, p_wall_h, crown_rgba)
            cb.add_box(ax * (r_ne0 + p_t * 0.5) + ay * ((r_nw0 + r_nw1) * 0.5) + up * (top_z0 + p_wall_h * 0.5),
                       -ay, -ax, r_nw1 - r_nw0, p_t, p_wall_h, crown_rgba)
            cb.add_box(ax * ((r_ne0 + r_ne1) * 0.5) + ay * (r_nw1 - p_t * 0.5) + up * (top_z0 + p_wall_h * 0.5),
                       -ax, ay, max(0.2, r_ne1 - r_ne0 - 2.0 * p_t), p_t, p_wall_h, crown_rgba)
            cb.add_box(ax * ((r_ne0 + r_ne1) * 0.5) + ay * (r_nw0 + p_t * 0.5) + up * (top_z0 + p_wall_h * 0.5),
                       ax, -ay, max(0.2, r_ne1 - r_ne0 - 2.0 * p_t), p_t, p_wall_h, crown_rgba)
            # Clean minimalist rooftop mechanical penthouse only on boxes large enough to carry one
            if rem_h > p_wall_h + 0.45 and (r_ne1 - r_ne0) > 6.5 and (r_nw1 - r_nw0) > 6.5:
                ph_h = rem_h
                ph_w_ne = (r_ne1 - r_ne0) * 0.48
                ph_w_nw = (r_nw1 - r_nw0) * 0.48
                ph_c = ax * ((r_ne0 + r_ne1) * 0.5) + ay * ((r_nw0 + r_nw1) * 0.5) + up * (top_z0 + ph_h * 0.5)
                cb.add_box(ph_c, ax, ay, ph_w_ne, ph_w_nw, ph_h, crown_rgba, uv_tile_u=3.0, uv_tile_v=3.0)

    # Convert buckets to clean batched Blender mesh objects
    objs = []
    for preset_name, bkt in wall_buckets.items():
        obj = bkt.to_object(f"ArchWallV4_{block_name}_{preset_name}", _make_v4_wall_mat(preset_name))
        if obj:
            objs.append(obj)

    for name, bkt, mat in [
        (f"ArchGlassV4_{block_name}", glass_bucket, _make_v4_glass_mat()),
        (f"ArchMetalV4_{block_name}", metal_bucket, _make_v4_metal_mat()),
        (f"ArchSoffitGlowV4_{block_name}", soffit_glow_bucket, _make_v4_soffit_glow_mat()),
    ]:
        obj = bkt.to_object(name, mat)
        if obj:
            objs.append(obj)

    # Textured high-res shopfronts, signboards, and ad panels
    shop_alb = out_tex_dir / "hk_comical_shopfronts_albedo.png"
    shop_emi = out_tex_dir / "hk_comical_shopfronts_emit.png"
    if shop_bucket.faces and shop_alb.exists():
        mat_sh = _make_textured_emissive_mat(f"HK_HorizSigns_Shopfronts_{block_name}", shop_alb, shop_emi, rough=0.14, metal=0.06)
        obj = shop_bucket.to_object(f"ShopfrontsV4_{block_name}", mat_sh)
        if obj:
            objs.append(obj)

    sign_alb = out_tex_dir / f"{block_name}_signs_albedo.png"
    sign_emi = out_tex_dir / f"{block_name}_signs_emit.png"
    if sign_bucket.faces and sign_alb.exists():
        mat_sg = _make_textured_emissive_mat(f"HK_HorizSigns_V3_{block_name}", sign_alb, sign_emi, rough=0.20, metal=0.10)
        obj = sign_bucket.to_object(f"SignboardsV4_{block_name}", mat_sg)
        if obj:
            objs.append(obj)

    ad_alb = out_tex_dir / "hk_ads_placeholder_albedo.png"
    ad_emi = out_tex_dir / "hk_ads_placeholder_emit.png"
    if ad_bucket.faces and ad_alb.exists():
        mat_ad = _make_textured_emissive_mat(f"HK_HorizSigns_Ads_{block_name}", ad_alb, ad_emi, rough=0.35, metal=0.05)
        obj = ad_bucket.to_object(f"AdPanelsV4_{block_name}", mat_ad)
        if obj:
            objs.append(obj)

    total_f = sum(len(o.data.polygons) for o in objs)
    print(f"[arch_v4] {block_name}: built {len(objs)} clean architectural meshes ({total_f} quads, {total_f*2} tris)", flush=True)
    return objs


def n_dir_off(n_dir: Vector, dist: float) -> Vector:
    return n_dir * dist
