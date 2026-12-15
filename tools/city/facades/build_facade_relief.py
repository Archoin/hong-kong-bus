"""Layer 2: Lightweight Non-Colliding 3D Architectural Facade Relief & HK Neon Generator (Blender).

Adds iconic Hong Kong 3D facade relief strictly onto verified exterior facade wall
islands (never onto party walls, canopies, ducts, or into neighboring buildings):
  - Vivid projecting vertical HK neon & lightbox blade signs (10 designs, above 6.0m clearance)
  - Iconic wide horizontal cantilever HK neon signs with dark steel truss brackets
  - Official-style wall-mounted 3D HK bilingual corner street-name plates
  - Crisp 3D sloped shopfront awnings (self-raycast checked so they never clip existing canopies)
  - Projecting concrete window hoods on specified towers (e.g. Tai Ning House)
  - Tidy clustered split-unit AC boxes on flat residential/commercial walls
  - Clean rooftop silhouettes (water tanks, parapet frames, antennas)
"""
import hashlib
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
NUM_BLADE_SIGNS = 10
NUM_HORIZ_SIGNS = 6
NUM_STREET_PLATES = 8
SIDE_TO_PLATE_IDX = {"S": 0, "N": 1, "E": 2, "W": 3}
BLOCK_STREET_PLATES = {
    "block_-1_-2": {"S": 0, "N": 1, "E": 2, "W": 3},
    "block_-2_-2": {"S": 4, "N": 5, "E": 3, "W": 6},
}


def _make_mat(name: str, rgba, rough=0.8, metal=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return mat


def _make_emissive_sign_mat(name: str, alb_p: Path, emit_p: Path | None, rough=0.22, metal=0.12):
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        return mat, bsdf
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Emission Strength"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_a = nt.nodes.new("ShaderNodeTexImage")
    ia = bpy.data.images.load(str(alb_p))
    ia.colorspace_settings.name = "sRGB"
    ia.pack()
    t_a.image = ia
    nt.links.new(t_a.outputs["Color"], bsdf.inputs["Base Color"])

    if emit_p is not None and emit_p.exists():
        t_e = nt.nodes.new("ShaderNodeTexImage")
        ie = bpy.data.images.load(str(emit_p))
        ie.colorspace_settings.name = "sRGB"
        ie.pack()
        t_e.image = ie
        nt.links.new(t_e.outputs["Color"], bsdf.inputs["Emission Color"])
    return mat, bsdf


def _tower_frame(verts, faces, frame):
    """Build the stepping steel diagonals from surveyed block-local corner stations."""
    xy = frame["corners"]
    levels = frame["levels"]
    up = Vector((0, 0, 1))

    def beam(a, b, normal, width):
        offset = len(verts)
        side = (b - a).normalized().cross(normal) * (width / 2)
        # Inset rear edge into glass. Front edge clears the wall's survey tolerance.
        for p in (a, b):
            for u, v in ((-1, -.28), (1, -.28), (1, .46), (-1, .46)):
                verts.append(tuple(p + side * u + normal * v))
        for face in ((0,1,2,3), (7,6,5,4), (1,0,4,5), (2,1,5,6), (3,2,6,7), (0,3,7,4)):
            faces.append(tuple(offset + i for i in face))

    for i, j, first, last in frame["faces"]:
        a, b = (Vector((*xy[k], 0)) for k in (i, j))
        normal = (b-a).cross(up).normalized()
        for p in (a, b):
            beam(p + up*levels[first], p + up*levels[last], normal, 1.35)
        for k in range(first, last):
            low, high = levels[k:k+2]
            if 4 in (i, j):
                # At a setback two half-spans meet at the central column.
                outer, core = (a,b) if j == 4 else (b,a)
                for z in (low, high):
                    beam(outer + up*z, core + up*((low+high)/2), normal, 1.02)
            else:
                beam(a + up*low, b + up*high, normal, 1.02)
                beam(b + up*low, a + up*high, normal, 1.02)


def _append_box(verts, faces, center: Vector, u_dir: Vector, n_dir: Vector, w_u: float, depth_n: float, h_z: float):
    """Append an oriented 3D box with outward normals (aligned with u_dir, n_dir, +Z)."""
    hu, hn, hz = w_u * 0.5, depth_n * 0.5, h_z * 0.5
    z_dir = Vector((0.0, 0.0, 1.0))
    off = len(verts)
    corners = [
        center - u_dir * hu - n_dir * hn - z_dir * hz,  # 0: -u -n -z
        center + u_dir * hu - n_dir * hn - z_dir * hz,  # 1: +u -n -z
        center + u_dir * hu + n_dir * hn - z_dir * hz,  # 2: +u +n -z
        center - u_dir * hu + n_dir * hn - z_dir * hz,  # 3: -u +n -z
        center - u_dir * hu - n_dir * hn + z_dir * hz,  # 4: -u -n +z
        center + u_dir * hu - n_dir * hn + z_dir * hz,  # 5: +u -n +z
        center + u_dir * hu + n_dir * hn + z_dir * hz,  # 6: +u +n +z
        center - u_dir * hu + n_dir * hn + z_dir * hz,  # 7: -u +n +z
    ]
    verts.extend((c.x, c.y, c.z) for c in corners)
    faces.extend([
        (off + 0, off + 1, off + 2, off + 3),  # bottom (-z)
        (off + 4, off + 7, off + 6, off + 5),  # top (+z)
        (off + 1, off + 0, off + 4, off + 5),  # back (-n)
        (off + 3, off + 2, off + 6, off + 7),  # front (+n)
        (off + 2, off + 1, off + 5, off + 6),  # right (+u)
        (off + 0, off + 3, off + 7, off + 4),  # left (-u)
    ])


def _append_strut(verts, faces, p0: Vector, p1: Vector, radius: float = 0.045):
    """Append a slim 4-sided diagonal steel tie-rod strut connecting p0 to p1."""
    axis = p1 - p0
    if axis.length < 0.05:
        return
    d = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    a = d.cross(ref).normalized() * radius
    b = d.cross(a).normalized() * radius
    off = len(verts)
    pts = [
        p0 - a - b, p0 + a - b, p0 + a + b, p0 - a + b,
        p1 - a - b, p1 + a - b, p1 + a + b, p1 - a + b,
    ]
    verts.extend((c.x, c.y, c.z) for c in pts)
    faces.extend([
        (off + 0, off + 1, off + 5, off + 4),
        (off + 1, off + 2, off + 6, off + 5),
        (off + 2, off + 3, off + 7, off + 6),
        (off + 3, off + 0, off + 4, off + 7),
    ])


def _append_projecting_sign(verts, faces, uvs, center: Vector, u_dir: Vector, n_dir: Vector,
                            sign_idx: int, ncols: int, proj_len: float, h_z: float, thick: float = 0.24):
    """Append a double-sided projecting HK sign (vertical blade or wide horizontal cantilever).
    Both +u and -u faces have true outward normals and unmirrored left-to-right text UVs."""
    hu, hn, hz = thick * 0.5, proj_len * 0.5, h_z * 0.5
    z_dir = Vector((0.0, 0.0, 1.0))
    off = len(verts)
    corners = [
        center - u_dir * hu - n_dir * hn - z_dir * hz,  # 0
        center + u_dir * hu - n_dir * hn - z_dir * hz,  # 1
        center + u_dir * hu + n_dir * hn - z_dir * hz,  # 2
        center - u_dir * hu + n_dir * hn - z_dir * hz,  # 3
        center - u_dir * hu - n_dir * hn + z_dir * hz,  # 4
        center + u_dir * hu - n_dir * hn + z_dir * hz,  # 5
        center + u_dir * hu + n_dir * hn + z_dir * hz,  # 6
        center - u_dir * hu + n_dir * hn + z_dir * hz,  # 7
    ]
    verts.extend((c.x, c.y, c.z) for c in corners)
    u0 = (sign_idx + 0.015) / ncols
    u1 = (sign_idx + 0.985) / ncols
    edge_uv = [(u0, 0.015), (u0 + 0.008, 0.015), (u0 + 0.008, 0.025), (u0, 0.025)]
    # Verified left-to-right on BOTH sides:
    # +u face (2,1,5,6): 2(+n,-z)=left-bot, 1(-n,-z)=right-bot, 5(-n,+z)=right-top, 6(+n,+z)=left-top
    # -u face (0,3,7,4): 0(-n,-z)=left-bot, 3(+n,-z)=right-bot, 7(+n,+z)=right-top, 4(-n,+z)=left-top
    face_uv = [(u0, 0.015), (u1, 0.015), (u1, 0.985), (u0, 0.985)]

    new_faces = [
        ((off + 0, off + 1, off + 2, off + 3), edge_uv),
        ((off + 4, off + 7, off + 6, off + 5), edge_uv),
        ((off + 1, off + 0, off + 4, off + 5), edge_uv),
        ((off + 3, off + 2, off + 6, off + 7), edge_uv),
        ((off + 2, off + 1, off + 5, off + 6), face_uv),  # +u side (outward, unmirrored)
        ((off + 0, off + 3, off + 7, off + 4), face_uv),  # -u side (outward, unmirrored)
    ]
    for f, fuv in new_faces:
        faces.append(f)
        uvs.append(fuv)


def _append_street_plate(verts, faces, uvs, center: Vector, u_dir: Vector, n_dir: Vector,
                         plate_idx: int, w_u: float = 1.56, h_z: float = 0.58, thick: float = 0.07):
    """Append a wall-mounted official-style HK bilingual corner street-name plate (+n front face)."""
    hu, hn, hz = w_u * 0.5, thick * 0.5, h_z * 0.5
    z_dir = Vector((0.0, 0.0, 1.0))
    off = len(verts)
    corners = [
        center - u_dir * hu - n_dir * hn - z_dir * hz,  # 0
        center + u_dir * hu - n_dir * hn - z_dir * hz,  # 1
        center + u_dir * hu + n_dir * hn - z_dir * hz,  # 2
        center - u_dir * hu + n_dir * hn - z_dir * hz,  # 3
        center - u_dir * hu - n_dir * hn + z_dir * hz,  # 4
        center + u_dir * hu - n_dir * hn + z_dir * hz,  # 5
        center + u_dir * hu + n_dir * hn + z_dir * hz,  # 6
        center - u_dir * hu + n_dir * hn + z_dir * hz,  # 7
    ]
    verts.extend((c.x, c.y, c.z) for c in corners)
    u0 = (plate_idx + 0.01) / NUM_STREET_PLATES
    u1 = (plate_idx + 0.99) / NUM_STREET_PLATES
    edge_uv = [(u0, 0.02), (u0 + 0.01, 0.02), (u0 + 0.01, 0.03), (u0, 0.03)]
    front_uv = [(u0, 0.015), (u1, 0.015), (u1, 0.985), (u0, 0.985)]

    new_faces = [
        ((off + 0, off + 1, off + 2, off + 3), edge_uv),
        ((off + 4, off + 7, off + 6, off + 5), edge_uv),
        ((off + 1, off + 0, off + 4, off + 5), edge_uv),
        ((off + 3, off + 2, off + 6, off + 7), front_uv),
        ((off + 2, off + 1, off + 5, off + 6), edge_uv),
        ((off + 0, off + 3, off + 7, off + 4), edge_uv),
    ]
    for f, fuv in new_faces:
        faces.append(f)
        uvs.append(fuv)


def _append_canopy_fascia_sign(verts, faces, uvs, center: Vector, u_dir: Vector, n_dir: Vector,
                               sign_idx: int, w_u: float = 3.6, h_z: float = 0.96, thick: float = 0.14):
    """Append a flat illuminated HK shopfront signboard mounted directly on the front lip of a concrete canopy."""
    hu, hn, hz = w_u * 0.5, thick * 0.5, h_z * 0.5
    z_dir = Vector((0.0, 0.0, 1.0))
    off = len(verts)
    corners = [
        center - u_dir * hu - n_dir * hn - z_dir * hz,
        center + u_dir * hu - n_dir * hn - z_dir * hz,
        center + u_dir * hu + n_dir * hn - z_dir * hz,
        center - u_dir * hu + n_dir * hn - z_dir * hz,
        center - u_dir * hu - n_dir * hn + z_dir * hz,
        center + u_dir * hu - n_dir * hn + z_dir * hz,
        center + u_dir * hu + n_dir * hn + z_dir * hz,
        center - u_dir * hu + n_dir * hn + z_dir * hz,
    ]
    verts.extend((c.x, c.y, c.z) for c in corners)
    u0 = (sign_idx + 0.015) / NUM_HORIZ_SIGNS
    u1 = (sign_idx + 0.985) / NUM_HORIZ_SIGNS
    edge_uv = [(u0, 0.015), (u0 + 0.008, 0.015), (u0 + 0.008, 0.025), (u0, 0.025)]
    front_uv = [(u0, 0.015), (u1, 0.015), (u1, 0.985), (u0, 0.985)]
    for f, fuv in [
        ((off + 0, off + 1, off + 2, off + 3), edge_uv),
        ((off + 4, off + 7, off + 6, off + 5), edge_uv),
        ((off + 1, off + 0, off + 4, off + 5), edge_uv),
        ((off + 3, off + 2, off + 6, off + 7), front_uv),
        ((off + 2, off + 1, off + 5, off + 6), edge_uv),
        ((off + 0, off + 3, off + 7, off + 4), edge_uv),
    ]:
        faces.append(f)
        uvs.append(fuv)


def _append_sloped_awning(verts, faces, wall_center: Vector, u_dir: Vector, n_dir: Vector,
                          w_u: float, depth_n: float = 0.85, drop_z: float = 0.34, valance_h: float = 0.16):
    """Append a crisp 3D sloped shopfront awning with a vertical front valance lip."""
    hu = w_u * 0.5
    z_dir = Vector((0.0, 0.0, 1.0))
    off = len(verts)
    p_bl = wall_center - u_dir * hu
    p_br = wall_center + u_dir * hu
    p_fl = p_bl + n_dir * depth_n - z_dir * drop_z
    p_fr = p_br + n_dir * depth_n - z_dir * drop_z
    p_vl = p_fl - z_dir * valance_h
    p_vr = p_fr - z_dir * valance_h
    p_ul = p_bl - z_dir * (drop_z + valance_h * 0.3)
    p_ur = p_br - z_dir * (drop_z + valance_h * 0.3)

    pts = [p_bl, p_br, p_fr, p_fl, p_vl, p_vr, p_ul, p_ur]
    verts.extend((c.x, c.y, c.z) for c in pts)
    faces.extend([
        (off + 0, off + 3, off + 2, off + 1),  # sloped top surface
        (off + 3, off + 4, off + 5, off + 2),  # front valance
        (off + 6, off + 7, off + 5, off + 4),  # underside
        (off + 0, off + 6, off + 4, off + 3),  # left cheek
        (off + 1, off + 2, off + 5, off + 7),  # right cheek
    ])


def _clear_ray(origin: Vector, direction: Vector, max_dist: float, bvhs_list) -> bool:
    for bvh in bvhs_list:
        loc, _, _, dist = bvh.ray_cast(origin, direction, max_dist)
        if loc is not None and dist <= max_dist:
            return False
    return True


def _snap_to_wall(pt: Vector, n_dir: Vector, self_bvh, back_dist: float = 0.75) -> Vector | None:
    """Verify solid building wall directly behind pt and return the exact hit surface point.
    Prevents floating AC boxes, hoods, or neon signs over building setbacks/notches."""
    hit_loc, hit_n, _, hit_d = self_bvh.ray_cast(pt + n_dir * 0.35, -n_dir, back_dist)
    if hit_loc is not None and hit_n.dot(n_dir) > 0.72:
        return hit_loc
    return None



def _shop_frames(p, zone, ground, self_bvh, others, steel, stone, light):
    """Follow the UV bays across split wall panels. Drop incomplete bays."""
    axis, lo, width = p['shop_axis']
    u = p['normal']
    across = Vector((-u.y,u.x,0)).normalized()
    cosine = axis.dot(across)
    if cosine < .85:
        return
    centre = p['center_xy']
    a,b = zone.get('u0_frac',0),zone.get('u1_frac',1)
    count = max(1,round(width*(b-a)/zone.get('bay_m',4.6)))
    pitch = width*(b-a)/count
    sill = ground+zone.get('plinth_h_m',.32)
    lintel = ground+zone['z1']-zone.get('fascia_h_m',1.35)-zone.get('fascia_top_pad_m',.05)-.18
    if sill<p['z_min']-.1 or lintel>p['z_max'] or lintel-sill<1.9:
        return
    opening = (pitch-zone.get('pier_w_m',.52))/cosine
    for i in range(count):
        distance = (lo+width*a+pitch*(i+.5)-centre.dot(axis))/cosine
        if abs(distance)+opening*.5 > p['u_span']*.5:
            continue
        mid = centre+across*distance
        checks = [mid+across*x+Vector((0,0,z)) for x in (-opening*.48,0,opening*.48)
                  for z in (sill+.13,lintel-.12)]
        if any(not _clear_ray(q+u*.025,u,.38,others+[self_bvh]) for q in checks):
            continue
        hits = [_snap_to_wall(q,u,self_bvh) for q in checks]
        if any(hit is None or (hit-q).length>.08 for hit,q in zip(hits,checks)):
            continue
        def place(bucket, x, z, w, h, d, offset):
            _append_box(*bucket,mid+across*x+u*offset+Vector((0,0,z)),across,u,w,d,h)
        place(stone,0,sill-.06,opening,.12,.27,.074)
        place(steel,0,lintel+.06,opening+.24,.12,.46,.19)
        place(light,0,lintel-.016,opening*.74,.038,.052,.29)
        for s in (-1,1):
            place(steel,s*(opening*.5-.05),(sill+lintel)/2,.095,lintel-sill,.14,.055)
        # Shopfronts may have closed shutters. Keep the centre clear.
        for s in (-1,1):
            place(steel,s*(opening*.5-.20),lintel-.14,.05,.28,.32,.10)


def add_facade_relief_for_block(block_name: str, building_panels: dict, specs: dict, bvhs: dict, out_tex_dir: Path):
    """Build lightweight 3D HK facade relief (vertical & horizontal neon signs, corner street plates,
    shopfront awnings, window hoods, AC units, roof silhouettes).
    Returns (created_objects, emissive_sign_bsdfs)."""
    mat_ac = _make_mat("Relief_ACUnit", (0.80, 0.81, 0.80, 1.0), rough=0.58, metal=0.18)
    mat_hood = _make_mat("Relief_ConcreteHood", (0.68, 0.65, 0.60, 1.0), rough=0.84, metal=0.0)
    mat_steel = _make_mat("Relief_SteelBracket", (0.18, 0.20, 0.23, 1.0), rough=0.38, metal=0.78)
    mat_roof_tank = _make_mat("Relief_RoofTank", (0.72, 0.74, 0.75, 1.0), rough=0.55, metal=0.25)
    mat_awning_a = _make_mat("Relief_AwningBurgundy", (0.42, 0.10, 0.14, 1.0), rough=0.62, metal=0.04)
    mat_awning_b = _make_mat("Relief_AwningEmerald", (0.06, 0.28, 0.20, 1.0), rough=0.62, metal=0.04)
    mat_awning_c = _make_mat("Relief_AwningNavy", (0.10, 0.18, 0.34, 1.0), rough=0.62, metal=0.04)

    mat_blade, blade_bsdf = _make_emissive_sign_mat(
        "HK_BladeSigns", out_tex_dir / "hk_blade_signs_albedo.png", out_tex_dir / "hk_blade_signs_emit.png",
        rough=0.20, metal=0.12,
    )
    mat_horiz, horiz_bsdf = _make_emissive_sign_mat(
        "HK_HorizSigns", out_tex_dir / "hk_horiz_signs_albedo.png", out_tex_dir / "hk_horiz_signs_emit.png",
        rough=0.20, metal=0.12,
    )
    mat_plate, _ = _make_emissive_sign_mat(
        "HK_StreetPlates", out_tex_dir / "hk_street_plates_albedo.png", None,
        rough=0.26, metal=0.18,
    )

    shop_lights = ([], [])
    ac_v, ac_f = [], []
    hood_v, hood_f = [], []
    steel_v, steel_f = [], []
    roof_v, roof_f = [], []
    awn_buckets = [([], []), ([], []), ([], [])]
    blade_v, blade_f, blade_uv = [], [], []
    horiz_v, horiz_f, horiz_uv = [], [], []
    plate_v, plate_f, plate_uv = [], [], []

    # Track best perimeter wall panels per cardinal street for corner HK street-name plates
    street_plate_candidates: dict[str, list[tuple[float, dict, float, list]]] = {s: [] for s in ("N", "S", "E", "W")}
    placed_blade_sides: set[tuple[str, str]] = set()
    placed_horiz_sides: set[tuple[str, str]] = set()
    horiz_counter = 0
    blade_counter = 0
    block_ground_z = min((info["bounds"][4] for info in building_panels.values()), default=0.0)

    truss_v, truss_f = [], []
    fins_v, fins_f, piles_v, piles_f = [], [], [], []
    for bid, info in building_panels.items():
        spec = specs[bid]
        relief_cfg = spec.get("relief", {})
        if "tower_frame" in relief_cfg:
            _tower_frame(truss_v, truss_f, relief_cfg["tower_frame"])
        other_bvhs = [b for obid, b in bvhs.items() if obid != bid]
        self_bvh = bvhs[bid]
        seed = int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        min_z, max_z = info["bounds"][4], info["bounds"][5]
        h_total = max_z - min_z

        for p in info["facade_panels"]:
            side = p["side"]
            n_dir = p["normal"]
            u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
            u_span = p["u_span"]
            p_min_z = p["z_min"]
            p_max_z = p["z_max"]
            center_xy = p["center_xy"]

            if spec.get("marine"):
                # Repeat fins at the surveyed terminal bays. Verify both ends on the
                # same plane, since many panels abut angled ramps and cut-outs.
                low = max(p_min_z + .12, min_z + 3.1)
                high = min(p_max_z - .12, min_z + spec["glazing_top"])
                pile = p_max_z <= min_z + 3.12
                if pile:
                    low, high = p_min_z + .05, p_max_z - .05
                if u_span >= 6 and high-low > 1.2:
                    count = max(2, round(u_span / (3.3 if pile else spec["bay"])))
                    for j in range(count):
                        axis = center_xy + u_dir * (u_span * ((j+.5)/count-.5))
                        ends = [axis + Vector((0,0,z)) for z in (low, (low+high)/2, high)]
                        hits = [_snap_to_wall(pt,n_dir,self_bvh) for pt in ends]
                        if any(h is None or (h-pt).length > .06 for h,pt in zip(hits,ends)):
                            continue
                        if not all(_clear_ray(pt+n_dir*.05,n_dir,.48,other_bvhs+[self_bvh]) for pt in ends):
                            continue
                        if pile:
                            _append_box(piles_v,piles_f,ends[1]+n_dir*.16,u_dir,n_dir,.42,.36,high-low)
                        else:
                            _append_box(fins_v,fins_f,ends[1]+n_dir*.12,u_dir,n_dir,.13,.28,high-low)
                continue
            side_spec = spec.get("sides", {}).get(side, spec.get("default_side", {}))
            if isinstance(side_spec, dict) and "share_with" in side_spec:
                side_spec = spec.get("sides", {}).get(side_spec["share_with"], spec.get("default_side", {}))
            if not isinstance(side_spec, dict):
                continue

            has_shop = any(z.get("style") == "shopfront" for z in side_spec.get("zones", []))
            # Hillside shop entrances can be several floors above the lowest lot.
            at_grade = relief_cfg.get("street_level", abs(min_z - block_ground_z) < 2.5)
            is_ground_wall = at_grade and (p_min_z - min_z) < 2.2

            if is_ground_wall and relief_cfg.get("shop_frames"):
                for zone in side_spec.get("zones", []):
                    if zone["style"] == "shopfront":
                        _shop_frames(p, zone, min_z, self_bvh, other_bvhs,
                                     (steel_v, steel_f), (hood_v, hood_f), shop_lights)

            # Collect candidate panels for corner street-name plates (ground-touching street-facing walls)
            if is_ground_wall and u_span >= 5.0 and (p_max_z - min_z) >= 4.2:
                # Prefer outermost walls along the street normal
                ext_score = center_xy.dot(n_dir)
                street_plate_candidates[side].append((ext_score, p, min_z, other_bvhs))

            # 1) Iconic HK Neon Signage above 6.0m bus-headroom clearance on street-facing podium walls
            # Note: LandsD podiums often have horizontal concrete ledges splitting the wall into 2-3 bands,
            # so allow signs on any street-facing panel whose elevation overlaps the 6.2m..13.0m sign zone!
            used_u_slots: list[float] = []
            in_sign_band = (p_max_z >= min_z + 6.8) and (p_min_z <= min_z + 11.8)
            if has_shop and in_sign_band and u_span >= 7.0:
                side_key = (bid, side)
                # 1A) Wide Horizontal Cantilever HK Neon Sign (perpendicular to street!)
                if relief_cfg.get("horiz_signs", False) and (side_key not in placed_horiz_sides) and u_span >= 10.0 and (p_max_z - p_min_z) >= 2.2:
                    n_horiz = 2 if u_span >= 24.0 else 1
                    placed_h = 0
                    for hi in range(n_horiz):
                        u_off = ((hi + 0.5) / n_horiz - 0.5) * (u_span * 0.56)
                        z_lo = max(min_z + 6.8, p_min_z + 0.8)
                        z_hi = min(min_z + 10.6, p_max_z - 0.8)
                        if z_hi < z_lo:
                            continue
                        z_sign = rng.uniform(z_lo, z_hi)
                        wall_pt = _snap_to_wall(Vector((center_xy.x, center_xy.y, z_sign)) + u_dir * u_off, n_dir, self_bvh)
                        if wall_pt is None:
                            continue
                        if not _clear_ray(wall_pt + n_dir * 0.15, n_dir, 5.2, other_bvhs + [self_bvh]):
                            continue
                        proj_l = rng.uniform(3.2, 4.0)
                        sh = rng.uniform(1.38, 1.58)
                        h_idx = horiz_counter % NUM_HORIZ_SIGNS
                        horiz_counter += 1
                        sign_center = wall_pt + n_dir * (proj_l * 0.5 + 0.35)
                        _append_projecting_sign(
                            horiz_v, horiz_f, horiz_uv, sign_center, u_dir, n_dir,
                            h_idx, NUM_HORIZ_SIGNS, proj_l, sh, thick=0.24,
                        )
                        for bz in (-sh * 0.44, sh * 0.44):
                            _append_box(steel_v, steel_f, wall_pt + n_dir * (proj_l * 0.45 + 0.18) + Vector((0, 0, bz)), u_dir, n_dir, 0.10, proj_l * 0.90 + 0.35, 0.10)
                        outer_top = wall_pt + n_dir * (proj_l * 0.85 + 0.32) + Vector((0, 0, sh * 0.48))
                        wall_anchor = wall_pt + n_dir * 0.05 + Vector((0, 0, sh * 0.48 + 1.55))
                        if wall_anchor.z < min_z + h_total - 1.0:
                            _append_strut(steel_v, steel_f, outer_top + u_dir * 0.12, wall_anchor + u_dir * 0.12, 0.04)
                            _append_strut(steel_v, steel_f, outer_top - u_dir * 0.12, wall_anchor - u_dir * 0.12, 0.04)
                        used_u_slots.append(u_off)
                        placed_h += 1
                    if placed_h > 0:
                        placed_horiz_sides.add(side_key)

                # 1B) Projecting Vertical HK Neon & Lightbox Blade Signs
                if relief_cfg.get("blade_signs", True) and (side_key not in placed_blade_sides):
                    n_signs = max(1, min(3, int(u_span // 9.5)))
                    placed_here = 0
                    for si in range(n_signs):
                        u_off = (si + 0.5) / n_signs * (u_span * 0.78) - u_span * 0.39
                        if any(abs(u_off - uu) < 3.0 for uu in used_u_slots):
                            u_off += 3.2 if u_off <= 0 else -3.2
                        if abs(u_off) > u_span * 0.45:
                            continue
                        z_lo = max(min_z + 7.6, p_min_z + 0.5)
                        z_hi = min(min_z + 12.2, p_max_z + 1.2, min_z + h_total - 2.6)
                        if z_hi < z_lo:
                            continue
                        z_sign = rng.uniform(z_lo, z_hi)
                        wall_pt = _snap_to_wall(Vector((center_xy.x, center_xy.y, z_sign)) + u_dir * u_off, n_dir, self_bvh)
                        if wall_pt is None:
                            continue
                        if not _clear_ray(wall_pt + n_dir * 0.15, n_dir, 4.5, other_bvhs + [self_bvh]):
                            continue
                        proj_l = rng.uniform(1.38, 1.82)
                        sh = rng.uniform(3.7, 4.9)
                        if z_sign - sh * .5 < min_z + 6.05:
                            continue
                        b_idx = blade_counter % NUM_BLADE_SIGNS
                        blade_counter += 1
                        _append_projecting_sign(
                            blade_v, blade_f, blade_uv, wall_pt + n_dir * (proj_l * 0.5 + 0.35),
                            u_dir, n_dir, b_idx, NUM_BLADE_SIGNS, proj_l, sh, thick=0.24,
                        )
                        for bz in (-sh * 0.34, 0.0, sh * 0.34):
                            _append_box(steel_v, steel_f, wall_pt + n_dir * 0.24 + Vector((0, 0, bz)), u_dir, n_dir, 0.10, 0.52, 0.10)
                        used_u_slots.append(u_off)
                        placed_here += 1
                    if placed_here > 0:
                        placed_blade_sides.add(side_key)

            # 1C) Crisp 3D Sloped Shopfront Awnings OR Canopy-Front Illuminated Fascia Signboards!
            if has_shop and relief_cfg.get("shop_awnings", False) and is_ground_wall and u_span >= 6.0 and (p_max_z - min_z) >= 4.2:
                bay_m = 4.6
                nb = max(1, int(round((u_span - 0.8) / bay_m)))
                bw = (u_span - 0.8) / nb
                z_awn = min_z + 3.42
                for bi in range(nb):
                    u_off = -u_span * 0.5 + 0.4 + (bi + 0.5) * bw
                    wpt = Vector((center_xy.x, center_xy.y, z_awn)) + u_dir * u_off
                    # Check if a LandsD concrete canopy protrudes right in front of the upper shopfront (z ~ 3.6..4.4m)
                    hit_canopy = None
                    for cz_try in (4.15, 3.70, 4.55):
                        canopy_probe = Vector((center_xy.x, center_xy.y, min_z + cz_try)) + u_dir * u_off + n_dir * 0.25
                        outer_start = canopy_probe + n_dir * 4.5
                        h_loc, h_n, _, h_d = self_bvh.ray_cast(outer_start, -n_dir, 4.2)
                        if h_loc is not None and h_d < 3.85 and h_n.dot(n_dir) > 0.72:
                            hit_canopy = h_loc
                            break
                    if hit_canopy is not None:
                        # Protruding concrete canopy detected! Mount an authentic HK illuminated canopy-lip signboard!
                        if _clear_ray(hit_canopy + n_dir * 0.08, n_dir, 1.5, other_bvhs):
                            c_idx = (horiz_counter + bi) % NUM_HORIZ_SIGNS
                            _append_canopy_fascia_sign(
                                horiz_v, horiz_f, horiz_uv, hit_canopy + n_dir * 0.09,
                                u_dir, n_dir, c_idx, w_u=min(bw * 0.86, 3.8), h_z=1.02, thick=0.12,
                            )
                        continue
                    # Otherwise add a clean 3D sloped shopfront awning
                    wpt = _snap_to_wall(wpt, n_dir, self_bvh)
                    if wpt is None:
                        continue
                    if not _clear_ray(wpt + n_dir * 0.15, n_dir, 1.8, other_bvhs + [self_bvh]):
                        continue
                    if not _clear_ray(wpt + n_dir * 0.55 + Vector((0, 0, 0.15)), Vector((0, 0, 1)), 1.2, [self_bvh]):
                        continue
                    bucket = awn_buckets[(seed + bi) % len(awn_buckets)]
                    _append_sloped_awning(bucket[0], bucket[1], wpt + n_dir * 0.04, u_dir, n_dir, bw * 0.90)

            # 2) Projecting 3D concrete window hoods / AC units on flat residential/commercial tower walls
            if relief_cfg.get("skip_ac_hoods", False):
                continue
            for zone in side_spec.get("zones", []):
                zstyle = zone.get("style")
                if zstyle not in ("ribbon", "punched", "paired"):
                    continue
                zz0 = max(min_z + float(zone.get("z0", 0.0)), p_min_z + 0.5)
                zz1 = min(min_z + float(zone.get("z1", h_total)), p_max_z - 0.8)
                if zz1 - zz0 < 4.0:
                    continue
                fh = float(zone.get("floor_h_m", 3.1))
                bay_m = float(zone.get("bay_m", 3.0))
                u0f = float(zone.get("u0_frac", 0.0))
                u1f = float(zone.get("u1_frac", 1.0))
                eff_u0 = -u_span * 0.5 + u0f * u_span + 1.0
                eff_u1 = -u_span * 0.5 + u1f * u_span - 1.0
                if eff_u1 - eff_u0 < 2.2:
                    continue

                want_hoods = bool(relief_cfg.get("window_hoods", False))
                ac_density = float(relief_cfg.get("ac_density", 0.32 if zstyle in ("ribbon", "paired") else 0.18))

                z_cur = zz0 + fh * 0.5
                while z_cur < zz1 - 0.5:
                    u_cur = eff_u0 + bay_m * 0.5
                    while u_cur < eff_u1 - 0.3:
                        pt = _snap_to_wall(Vector((center_xy.x, center_xy.y, z_cur)) + u_dir * u_cur, n_dir, self_bvh)
                        if pt is not None and _clear_ray(pt + n_dir * 0.15, n_dir, 2.2, other_bvhs):
                            if want_hoods:
                                _append_box(hood_v, hood_f, pt + n_dir * 0.34 + Vector((0, 0, fh * 0.24)), u_dir, n_dir, bay_m * 0.72, 0.68, 0.24)
                                if rng.random() < 0.55:
                                    _append_box(ac_v, ac_f, pt + n_dir * 0.26 + Vector((0, 0, -fh * 0.18)), u_dir, n_dir, 0.85, 0.48, 0.55)
                            elif rng.random() < ac_density:
                                _append_box(ac_v, ac_f, pt + n_dir * 0.24 + Vector((0, 0, -fh * 0.22)), u_dir, n_dir, 0.88, 0.45, 0.56)
                        u_cur += bay_m
                    z_cur += fh

        # 3) Clean rooftop silhouette detail
        if h_total >= 30.0 and info["roof_center"] is not None and relief_cfg.get("roof_equipment", True):
            rc = info["roof_center"]
            rx, ry, rz = rc.x, rc.y, rc.z
            _append_box(roof_v, roof_f, Vector((rx - 1.8, ry + 1.2, rz + 1.2)), Vector((1, 0, 0)), Vector((0, 1, 0)), 2.8, 2.2, 2.4)
            _append_box(steel_v, steel_f, Vector((rx + 2.0, ry - 1.0, rz + 2.6)), Vector((1, 0, 0)), Vector((0, 1, 0)), 0.16, 0.16, 5.2)

    # 4) Official-style HK Bilingual Corner Street-Name Plates (1–2 per perimeter street)
    # Unmapped blocks must never receive another neighbourhood’s street names.
    plate_map = BLOCK_STREET_PLATES.get(block_name, {})
    for side, cands in street_plate_candidates.items():
        if not cands or side not in plate_map:
            continue
        # Sort by outermost street alignment first, then widest panel
        cands.sort(key=lambda item: (-item[0], -item[1]["u_span"]))
        p_idx = plate_map.get(side, SIDE_TO_PLATE_IDX[side])
        placed_pts: list[Vector] = []
        for _, p, min_z, other_bvhs in cands:
            if len(placed_pts) >= 2:
                break
            n_dir = p["normal"]
            u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
            u_span = p["u_span"]
            center_xy = p["center_xy"]
            # Mount near the corner edge of the building at clear bus-eye street-plate height (~3.25m)
            u_corner = (u_span * 0.5 - 1.25) * (1.0 if len(placed_pts) == 0 else -1.0)
            pt = Vector((center_xy.x, center_xy.y, min_z + 3.25)) + u_dir * u_corner
            if any((pt - prev).length < 22.0 for prev in placed_pts):
                continue
            if _clear_ray(pt + n_dir * 0.10, n_dir, 2.0, other_bvhs):
                # Crisp dark steel bezel behind the enamel street plate
                _append_box(steel_v, steel_f, pt + n_dir * 0.04, u_dir, n_dir, 1.66, 0.06, 0.66)
                _append_street_plate(plate_v, plate_f, plate_uv, pt + n_dir * 0.08, u_dir, n_dir, p_idx)
                placed_pts.append(pt)

    created = []
    if block_name == "block_-2_-2":
        import market_relief
        created.extend(market_relief.build(building_panels, specs, _make_mat, _append_box, _append_strut))
    glow = _make_mat("Market_Lantern", (.92,.67,.35,1), .29,.05)
    if shop_lights[1]:
        shader = glow.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value = (1,.52,.19,1)
        shader.inputs["Emission Strength"].default_value = 1
    silver = _make_mat("Tower_Silver", (.85,.9,.95,1), .22, .34)
    if truss_f:
        shader = silver.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value = (.42, .62, .78, 1)
        shader.inputs["Emission Strength"].default_value = 1
    for name, v, f, mat in [
        (f"Shop_Lights_{block_name}", *shop_lights, glow),
        (f"Tower_Frame_{block_name}", truss_v, truss_f, silver),
        (f"Pier_Fins_{block_name}", fins_v, fins_f, _make_mat("Pier_Aluminium", (.69,.75,.78,1), .27, .58)),
        (f"Pier_Fenders_{block_name}", piles_v, piles_f, _make_mat("Pier_Rubber", (.024,.031,.038,1), .83)),
        (f"Relief_AC_{block_name}", ac_v, ac_f, mat_ac),
        (f"Relief_Hoods_{block_name}", hood_v, hood_f, mat_hood),
        (f"Relief_Steel_{block_name}", steel_v, steel_f, mat_steel),
        (f"Relief_Roof_{block_name}", roof_v, roof_f, mat_roof_tank),
        (f"Relief_AwnA_{block_name}", awn_buckets[0][0], awn_buckets[0][1], mat_awning_a),
        (f"Relief_AwnB_{block_name}", awn_buckets[1][0], awn_buckets[1][1], mat_awning_b),
        (f"Relief_AwnC_{block_name}", awn_buckets[2][0], awn_buckets[2][1], mat_awning_c),
    ]:
        if f:
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(v, [], f)
            mesh.update()
            mesh.materials.append(mat)
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(obj)
            created.append(obj)

    for name, v, f, uvs, mat in [
        (f"Relief_BladeSigns_{block_name}", blade_v, blade_f, blade_uv, mat_blade),
        (f"Relief_HorizSigns_{block_name}", horiz_v, horiz_f, horiz_uv, mat_horiz),
        (f"Relief_StreetPlates_{block_name}", plate_v, plate_f, plate_uv, mat_plate),
    ]:
        if f:
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(v, [], f)
            mesh.update()
            mesh.materials.append(mat)
            uv_layer = mesh.uv_layers.new(name="UVMap")
            for poly, fuv in zip(mesh.polygons, uvs):
                for li, uv in zip(poly.loop_indices, fuv):
                    uv_layer.data[li].uv = uv
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(obj)
            created.append(obj)

    # Tier-1 v3 finite JSON-driven parametric 3D architectural relief presets + crisp high-res signboards + comical shopfronts + ad placeholders
    created.extend(_build_parametric_v3_relief(block_name, building_panels, specs, bvhs))
    sign_objs, v3_sign_bsdf = _build_v3_signboards(block_name, building_panels, bvhs, out_tex_dir)
    created.extend(sign_objs)
    shop_objs, v3_shop_bsdf = _build_v3_shopfronts(block_name, building_panels, specs, bvhs, out_tex_dir)
    created.extend(shop_objs)
    ad_objs, v3_ad_bsdf = _build_v3_ad_panels(block_name, building_panels, specs, bvhs, out_tex_dir)
    created.extend(ad_objs)

    print(
        f"RELIEF_BUILT {block_name}: ac={len(ac_f)}, hoods={len(hood_f)}, "
        f"blades={len(blade_f)//6}, horiz={len(horiz_f)//6}, plates={len(plate_f)//6}, "
        f"awnings={sum(len(b[1]) for b in awn_buckets)//5}, roof={len(roof_f)}",
        flush=True,
    )
    shaders = [blade_bsdf, horiz_bsdf]
    if v3_sign_bsdf is not None:
        shaders.append(v3_sign_bsdf)
    if v3_shop_bsdf is not None:
        shaders.append(v3_shop_bsdf)
    if v3_ad_bsdf is not None:
        shaders.append(v3_ad_bsdf)
    if block_name == "block_-1_-1":
        import bonham_relief
        obj, shader = bonham_relief.build(out_tex_dir, _make_emissive_sign_mat)
        created.append(obj)
        shaders.append(shader)
    return created, shaders


def _hex_rgba(h: str) -> tuple[float, float, float, float]:
    s = h.strip().lstrip("#")
    # Convert sRGB hex to linear-ish Blender Principled base color
    def s2l(v):
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(int(s[0:2], 16)), s2l(int(s[2:4], 16)), s2l(int(s[4:6], 16)), 1.0)


def _solid_u_runs(c_xy: Vector, u_dir: Vector, n_dir: Vector, u_span: float, z_w: float,
                  self_bvh, all_bvhs, clear_dist: float, step: float = 0.50,
                  min_run_len: float = 1.6) -> list[tuple[float, float]]:
    """Sample along u at elevation z_w and return contiguous (u_start, u_end) intervals
    where solid building wall sits directly behind the plane AND clear_dist is unobstructed."""
    half = u_span * 0.5 - 0.15
    if half <= 0.4:
        return []
    n_samples = max(3, int(math.ceil((2.0 * half) / step)) + 1)
    us = [-half + (2.0 * half) * (i / (n_samples - 1)) for i in range(n_samples)]
    valid = []
    for u_off in us:
        pt = Vector((c_xy.x, c_xy.y, z_w)) + u_dir * u_off
        hit = _snap_to_wall(pt, n_dir, self_bvh, back_dist=0.55)
        ok = (
            hit is not None
            and (hit - pt).length < 0.18
            and _clear_ray(hit + n_dir * 0.08, n_dir, clear_dist, all_bvhs)
        )
        valid.append(ok)
    runs: list[tuple[float, float]] = []
    i = 0
    while i < n_samples:
        if not valid[i]:
            i += 1
            continue
        j = i
        while j + 1 < n_samples and valid[j + 1]:
            j += 1
        u_lo, u_hi = us[i] + 0.08, us[j] - 0.08
        if u_hi - u_lo >= min_run_len:
            runs.append((u_lo, u_hi))
        i = j + 1
    return runs


def _solid_z_runs(c_xy: Vector, u_dir: Vector, n_dir: Vector, u_off: float,
                  z0: float, z1: float, self_bvh, all_bvhs, clear_dist: float,
                  step: float = 1.25, min_run_len: float = 2.0) -> list[tuple[float, float]]:
    """Sample along z at horizontal offset u_off and return contiguous (z_lo, z_hi) intervals
    where solid building wall sits directly behind the plane AND clear_dist is unobstructed."""
    if z1 - z0 < min_run_len:
        return []
    n_samples = max(4, int(math.ceil((z1 - z0) / step)) + 1)
    zs = [z0 + (z1 - z0) * (i / (n_samples - 1)) for i in range(n_samples)]
    valid = []
    for zv in zs:
        pt = Vector((c_xy.x, c_xy.y, zv)) + u_dir * u_off
        hit = _snap_to_wall(pt, n_dir, self_bvh, back_dist=0.55)
        ok = (
            hit is not None
            and (hit - pt).length < 0.18
            and _clear_ray(hit + n_dir * 0.08, n_dir, clear_dist, all_bvhs)
        )
        valid.append(ok)
    runs: list[tuple[float, float]] = []
    i = 0
    while i < n_samples:
        if not valid[i]:
            i += 1
            continue
        j = i
        while j + 1 < n_samples and valid[j + 1]:
            j += 1
        za, zb = zs[i] + 0.10, zs[j] - 0.10
        if zb - za >= min_run_len:
            runs.append((za, zb))
        i = j + 1
    return runs


def _build_parametric_v3_relief(block_name: str, building_panels: dict, specs: dict, bvhs: dict):
    """Build non-colliding JSON-driven architectural relief presets:
    vertical_ribs, horizontal_ledges, podium_columns, shopfront_frames.
    Every element is ray-verified against self_bvh (_snap_to_wall) so no ledge, rib,
    or column ever overhangs an L-shaped wall notch or floats into mid-air."""
    buckets: dict[tuple[str, float, float], tuple[list, list]] = {}

    def get_bucket(color_hex: str, rough: float, metal: float):
        key = (color_hex.lower(), round(float(rough), 2), round(float(metal), 2))
        if key not in buckets:
            buckets[key] = ([], [])
        return buckets[key]

    all_bvhs = list(bvhs.values())
    for bid, info in building_panels.items():
        spec = specs.get(bid, {})
        presets = spec.get("relief_presets")
        if not presets:
            continue
        bounds = info["bounds"]
        min_z, max_z = bounds[4], bounds[5]
        self_bvh = bvhs[bid]
        panels = info.get("facade_panels", [])

        for preset in presets:
            ptype = preset.get("type")
            allowed_sides = set(preset.get("sides", ["N", "S", "E", "W"]))

            for p in panels:
                if p["side"] not in allowed_sides:
                    continue
                n_dir = p["normal"]
                u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
                u_span = p["u_span"]
                c_xy = p["center_xy"]
                pz0, pz1 = p["z_min"], p["z_max"]

                if ptype == "vertical_ribs":
                    z0 = max(pz0 + 0.18, min_z + float(preset.get("z0", 5.0)))
                    z1 = min(pz1 - 0.18, min_z + float(preset.get("z1", max_z - min_z)))
                    if z1 - z0 < 2.0 or u_span < 2.8:
                        continue
                    spacing = max(0.8, float(preset.get("spacing_m", 2.4)))
                    depth = float(preset.get("depth_m", 0.28))
                    width = float(preset.get("width_m", 0.16))
                    v, f = get_bucket(preset.get("color", "#6b655c"), preset.get("rough", 0.35), preset.get("metal", 0.7))
                    # Align 1:1 with the atlas's integer-bay pier boundaries (`k_bays`) so 3D ribs
                    # NEVER run across window glass!
                    k_bays = p.get("k_bays")
                    if k_bays is not None and k_bays >= 1:
                        n_ribs = int(k_bays)
                        bay_w = u_span / n_ribs
                        u_positions = [-u_span * 0.5 + bay_w * i for i in range(n_ribs + 1)]
                        # Inset outer corner ribs slightly so they sit cleanly on solid wall
                        u_positions[0] = min(u_positions[0] + max(0.14, width * 0.6), 0.0)
                        u_positions[-1] = max(u_positions[-1] - max(0.14, width * 0.6), 0.0)
                    else:
                        usable_u = max(0.5, u_span - 0.80)
                        n_ribs = max(2, int(round(usable_u / spacing)))
                        u_positions = [-usable_u * 0.5 + usable_u * (i / n_ribs) for i in range(n_ribs + 1)]
                    for u_off in u_positions:
                        for za, zb in _solid_z_runs(c_xy, u_dir, n_dir, u_off, z0, z1, self_bvh, all_bvhs, depth + 0.45):
                            pt_mid = Vector((c_xy.x, c_xy.y, (za + zb) * 0.5)) + u_dir * u_off
                            _append_box(v, f, pt_mid + n_dir * (depth * 0.45), u_dir, n_dir, width, depth, zb - za)

                elif ptype == "horizontal_ledges":
                    depth = float(preset.get("depth_m", 0.34))
                    height = float(preset.get("height_m", 0.24))
                    v, f = get_bucket(preset.get("color", "#a6a096"), preset.get("rough", 0.45), preset.get("metal", 0.2))
                    z_levels = preset.get("z_levels")
                    if z_levels is None:
                        z0_l = float(preset.get("z0", 5.0))
                        z1_l = float(preset.get("z1", max_z - min_z))
                        step = max(2.2, float(preset.get("step_m", 3.6)))
                        z_levels = []
                        cur = z0_l
                        while cur <= z1_l + 0.05:
                            z_levels.append(cur)
                            cur += step
                    for zl in z_levels:
                        z_w = min_z + float(zl)
                        if z_w < pz0 + 0.15 or z_w > pz1 - 0.15 or u_span < 1.8:
                            continue
                        for u_lo, u_hi in _solid_u_runs(c_xy, u_dir, n_dir, u_span, z_w, self_bvh, all_bvhs, depth + 0.45):
                            u_mid = (u_lo + u_hi) * 0.5
                            pt = Vector((c_xy.x, c_xy.y, z_w)) + u_dir * u_mid
                            _append_box(v, f, pt + n_dir * (depth * 0.45), u_dir, n_dir, u_hi - u_lo, depth, height)

                elif ptype == "podium_columns":
                    # Only place columns on ground-anchored panels so no pillar ever floats!
                    if pz0 > min_z + 0.65:
                        continue
                    z0 = max(pz0, min_z + float(preset.get("z0", 0.0)))
                    z1 = min(pz1, min_z + float(preset.get("z1", 5.6)))
                    if z1 - z0 < 2.2 or u_span < 3.0:
                        continue
                    spacing = max(2.5, float(preset.get("spacing_m", 4.6)))
                    col_w = float(preset.get("col_width_m", 0.56))
                    col_d = float(preset.get("col_depth_m", 0.46))
                    sof_d = float(preset.get("soffit_depth_m", 1.15))
                    sof_t = float(preset.get("soffit_thickness_m", 0.36))
                    vc, fc = get_bucket(preset.get("col_color", "#5a4636"), preset.get("col_rough", 0.28), preset.get("col_metal", 0.80))
                    vs, fs = get_bucket(preset.get("soffit_color", "#c4c8cc"), preset.get("soffit_rough", 0.26), preset.get("soffit_metal", 0.78))

                    # Projecting podium canopy / soffit slab at z1 — clipped strictly to solid wall behind it
                    for u_lo, u_hi in _solid_u_runs(c_xy, u_dir, n_dir, u_span, z1 - 0.15, self_bvh, all_bvhs, sof_d + 0.5):
                        u_mid = (u_lo + u_hi) * 0.5
                        pt_sof = Vector((c_xy.x, c_xy.y, z1)) + u_dir * u_mid
                        _append_box(vs, fs, pt_sof + n_dir * (sof_d * 0.46), u_dir, n_dir, u_hi - u_lo, sof_d, sof_t)

                    # Street-level bronze/granite columns along podium frontage — verified against wall
                    n_cols = max(2, int(round(u_span / spacing)))
                    z_mid = (z0 + z1) * 0.5
                    for i in range(n_cols + 1):
                        u_off = -u_span * 0.5 + col_w * 0.6 + (u_span - col_w * 1.2) * (i / n_cols)
                        checks = [Vector((c_xy.x, c_xy.y, zv)) + u_dir * u_off for zv in (z0 + 0.35, z_mid, z1 - 0.35)]
                        if all(
                            (h := _snap_to_wall(q, n_dir, self_bvh, back_dist=0.55)) is not None
                            and (h - q).length < 0.18
                            and _clear_ray(h + n_dir * 0.08, n_dir, col_d + 0.45, all_bvhs)
                            for q in checks
                        ):
                            pt = Vector((c_xy.x, c_xy.y, z_mid)) + u_dir * u_off
                            _append_box(vc, fc, pt + n_dir * (col_d * 0.45), u_dir, n_dir, col_w, col_d, z1 - z0)

                elif ptype == "shopfront_frames":
                    # Only place shopfront frames on ground-anchored panels
                    if pz0 > min_z + 0.65:
                        continue
                    z0 = max(pz0, min_z + float(preset.get("z0", 0.0)))
                    z1 = min(pz1, min_z + float(preset.get("z1", 4.2)))
                    if z1 - z0 < 2.2 or u_span < 2.8:
                        continue
                    depth = float(preset.get("frame_depth_m", 0.22))
                    pw = float(preset.get("pillar_w_m", 0.26))
                    hh = float(preset.get("header_h_m", 0.34))
                    v, f = get_bucket(preset.get("color", "#463d36"), preset.get("rough", 0.32), preset.get("metal", 0.65))
                    for u_lo, u_hi in _solid_u_runs(c_xy, u_dir, n_dir, u_span, z1 - hh * 0.5, self_bvh, all_bvhs, depth + 0.4, min_run_len=2.2):
                        u_mid = (u_lo + u_hi) * 0.5
                        span = u_hi - u_lo
                        pt_top = Vector((c_xy.x, c_xy.y, z1 - hh * 0.5)) + u_dir * u_mid
                        _append_box(v, f, pt_top + n_dir * (depth * 0.45), u_dir, n_dir, span, depth, hh)
                        z_mid = (z0 + z1 - hh) * 0.5
                        for side_s in (-1.0, 1.0):
                            pt_p = Vector((c_xy.x, c_xy.y, z_mid)) + u_dir * (u_mid + side_s * (span * 0.5 - pw * 0.55))
                            h = _snap_to_wall(pt_p, n_dir, self_bvh, back_dist=0.55)
                            if h is not None and (h - pt_p).length < 0.18:
                                _append_box(v, f, pt_p + n_dir * (depth * 0.45), u_dir, n_dir, pw, depth, z1 - hh - z0)

    out_objs = []
    for idx, ((col_hex, rough, metal), (v, f)) in enumerate(buckets.items()):
        if not f:
            continue
        mat_name = f"ReliefV3_{block_name}_{idx}"
        mat = _make_mat(mat_name, _hex_rgba(col_hex), rough=rough, metal=metal)
        mesh = bpy.data.meshes.new(f"ReliefV3_{block_name}_{idx}")
        mesh.from_pydata(v, [], f)
        mesh.update()
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(f"ReliefV3_{block_name}_{idx}", mesh)
        bpy.context.collection.objects.link(obj)
        out_objs.append(obj)
    return out_objs


def _build_v3_signboards(block_name: str, building_panels: dict, bvhs: dict, out_tex_dir: Path):
    """Mount crisp high-resolution 1024x256 signboard quads from `<block>_signs.json`
    onto verified ground-anchored exterior facade panels (zero baked atlas text!)."""
    import json
    meta_p = out_tex_dir / f"{block_name}_signs.json"
    if not meta_p.exists():
        return [], None
    meta = json.loads(meta_p.read_text())
    alb_p = ROOT / meta["albedo"]
    emit_p = ROOT / meta["emit"]
    if not alb_p.exists():
        return [], None

    verts, faces, uvs = [], [], []
    slot_uvs = meta["slot_uvs"]
    for pl in meta.get("placements", []):
        bid = pl["bid"]
        info = building_panels.get(bid)
        if not info:
            continue
        min_z = info["bounds"][4]
        other_bvhs = [bvh for obid, bvh in bvhs.items() if obid != bid]
        allowed_sides = set(pl.get("sides", ["N", "S"]))
        u0, v0, u1, v1 = slot_uvs[pl["slot"]]
        z_bot = min_z + float(pl["z_bottom"])
        h_m = float(pl["height_m"])
        w_m = float(pl["width_m"])
        off_m = float(pl["offset_m"])

        # Pick the best matching wall panel on each allowed side that covers z_bot..z_bot+h_m
        # (prefer outermost facade plane, then widest u_span)
        best_by_side = {}
        z_mid_target = z_bot + h_m * 0.5
        for p in info.get("facade_panels", []):
            if p["side"] not in allowed_sides:
                continue
            if p["u_span"] < 2.8:
                continue
            # Panel must either touch ground or span the requested signboard elevation
            covers_z = (p["z_min"] - 0.8 <= z_mid_target <= p["z_max"] + 0.6)
            if not covers_z and p["z_min"] > min_z + 1.2:
                continue
            score = (1 if covers_z else 0, round(p["center_xy"].dot(p["normal"]), 1), p["u_span"])
            prev = best_by_side.get(p["side"])
            if prev is None or score > prev[0]:
                best_by_side[p["side"]] = (score, p)

        for _, p in best_by_side.values():
            n_dir = p["normal"]
            u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
            sw = min(w_m, p["u_span"] - 0.5)
            if sw < 2.2:
                continue
            self_bvh = bvhs.get(bid)
            z_use = z_bot
            # Snap forward if a protruding canopy/fascia sits right in front of the wall at z_use
            base_pt = Vector((p["center_xy"].x, p["center_xy"].y, z_use + h_m * 0.5))
            if self_bvh is not None:
                # Raycast inward from 4.5m in front to find the true outermost solid surface (canopy lip or wall)
                f_loc, f_n, _, f_d = self_bvh.ray_cast(base_pt + n_dir * 4.5, -n_dir, 4.9)
                if f_loc is not None and f_n.dot(n_dir) > 0.72 and f_d < 4.55:
                    base_pt = f_loc
                else:
                    # Check if an overhanging soffit/canopy sits right above the sign; if so, drop cleanly below it!
                    probe_up = base_pt + n_dir * (off_m + 0.15)
                    loc_u, _, _, dist_u = self_bvh.ray_cast(probe_up, Vector((0.0, 0.0, 1.0)), h_m * 0.75)
                    if loc_u is not None and dist_u < h_m * 0.65:
                        z_use = max(min_z + 2.2, z_use - (h_m * 0.65 - dist_u) - 0.18)
                        base_pt = Vector((p["center_xy"].x, p["center_xy"].y, z_use + h_m * 0.5))
            center = base_pt + n_dir * off_m
            if not _clear_ray(center + n_dir * 0.04, n_dir, 1.2, other_bvhs):
                continue
            # Verify solid wall/canopy sits behind left, center, and right of signboard
            if self_bvh is not None:
                sb_checks = [
                    base_pt + u_dir * (s * sw * 0.38)
                    for s in (-1.0, 0.0, 1.0)
                ]
                if any((h := _snap_to_wall(q, n_dir, self_bvh, back_dist=0.75)) is None or (h - q).length > 0.32 for q in sb_checks):
                    continue
            hw = sw * 0.5
            hh = h_m * 0.5
            up = Vector((0.0, 0.0, 1.0))
            o = len(verts)
            # Counter-clockwise outward-facing quad: BL, BR, TR, TL
            verts.extend([
                tuple(center - u_dir * hw - up * hh),
                tuple(center + u_dir * hw - up * hh),
                tuple(center + u_dir * hw + up * hh),
                tuple(center - u_dir * hw + up * hh),
            ])
            faces.append((o, o + 1, o + 2, o + 3))
            uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    if not faces:
        return [], None

    mat, bsdf = _make_emissive_sign_mat(f"HK_HorizSigns_V3_{block_name}", alb_p, emit_p, rough=0.22, metal=0.10)
    mesh = bpy.data.meshes.new(f"SignboardsV3_{block_name}")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly, fuv in zip(mesh.polygons, uvs):
        for li, uv in zip(poly.loop_indices, fuv):
            uv_layer.data[li].uv = uv
    obj = bpy.data.objects.new(f"SignboardsV3_{block_name}", mesh)
    bpy.context.collection.objects.link(obj)
    return [obj], bsdf


def _build_v3_shopfronts(block_name: str, building_panels: dict, specs: dict, bvhs: dict, out_tex_dir: Path):
    """Mount crisp high-res 1024x512 comical HK shopfront quads (2 tris/bay) strictly
    sized and aligned to each ground-floor window bay's exact opening rectangle
    (bay_m, floor_h_m, win_y0, win_y1, win_x_margin) — zero pier overlap, zero gap."""
    alb_p = out_tex_dir / "hk_comical_shopfronts_albedo.png"
    emit_p = out_tex_dir / "hk_comical_shopfronts_emit.png"
    if not alb_p.exists():
        return [], None

    # 2 cols x 4 rows in 2048x2048 (Blender UV: v=0 bottom, v=1 top)
    SLOT_UV = {
        "cafe":             (0.002, 0.752, 0.498, 0.998),
        "cafe_shadow":      (0.502, 0.752, 0.998, 0.998),
        "bakery":           (0.002, 0.502, 0.498, 0.748),
        "noodle_roast":     (0.502, 0.502, 0.998, 0.748),
        "pharmacy_sticker": (0.002, 0.252, 0.498, 0.498),
        "convenience":      (0.502, 0.252, 0.998, 0.498),
        "shutter_cat":      (0.002, 0.002, 0.498, 0.248),
        "bank_lobby":       (0.502, 0.002, 0.998, 0.248),
    }
    # Strict `shop_kind`-safe variety cycles (enforces "No Twin Neighbors" per hk-comical-shopfronts!)
    KIND_CYCLES = {
        "cafe":             ["cafe", "cafe_shadow", "bakery", "cafe_shadow", "cafe", "shutter_cat"],
        "cafe_shadow":      ["cafe_shadow", "cafe", "bakery", "shutter_cat"],
        "bakery":           ["bakery", "cafe_shadow", "cafe", "shutter_cat"],
        "noodle_roast":     ["noodle_roast", "cafe_shadow", "cafe", "shutter_cat"],
        "pharmacy":         ["pharmacy_sticker", "shutter_cat", "convenience"],
        "pharmacy_sticker": ["pharmacy_sticker", "shutter_cat", "convenience"],
        "convenience":      ["convenience", "pharmacy_sticker", "shutter_cat"],
        "shutter_cat":      ["shutter_cat", "convenience"],
        "bank_lobby":       ["bank_lobby"],
        "lobby":            ["bank_lobby"],
    }

    verts, faces, uvs = [], [], []
    all_bvhs = list(bvhs.values())

    for bid, info in building_panels.items():
        sp = specs.get(bid, {})
        sf_list = sp.get("comical_shopfronts")
        if not sf_list:
            continue
        min_z = info["bounds"][4]
        dims = sp.get("elevation_axes", {}).get("dimensions_m", [20.0, 20.0])

        for sf in sf_list:
            kind = sf.get("kind", "cafe")
            cycle = KIND_CYCLES.get(kind, [kind if kind in SLOT_UV else "cafe", "cafe_shadow"])
            allowed_sides = set(sf.get("sides", ["N", "S", "E", "W"]))
            off_m = float(sf.get("offset_m", 0.06))

            for p in info.get("facade_panels", []):
                sk = p["side"]
                if sk not in allowed_sides:
                    continue
                if p["z_min"] > min_z + 0.85 or p["u_span"] < 3.6:
                    continue

                # Read exact ground-floor shopfront zone geometry from building spec
                side_spec = sp.get("sides", {}).get(sk, {})
                gf_zone = None
                for z in side_spec.get("zones", []):
                    if float(z.get("z0", 0.0)) <= 0.5 and z.get("style") in ("shopfront", "retail", "lobby"):
                        gf_zone = z
                        break
                if gf_zone is None:
                    continue

                z0 = float(gf_zone.get("z0", 0.0))
                z1 = float(gf_zone.get("z1", 5.0))
                fl_h = min(z1 - z0, max(2.2, float(gf_zone.get("floor_h_m", z1 - z0))))
                wy0 = float(gf_zone.get("win_y0", 0.06))
                wy1 = float(gf_zone.get("win_y1", 0.80))
                wx_margin = float(gf_zone.get("win_x_margin", 0.08))
                bay_m = max(1.5, float(gf_zone.get("bay_m", 3.8)))

                # Exact vertical window opening bounds, clamped strictly inside this panel's z_min..z_max
                win_z_bot = max(p["z_min"] + 0.04, min_z + z0 + fl_h * wy0)
                win_z_top = min(p["z_max"] - 0.08, min_z + z0 + fl_h * wy1)
                win_h = win_z_top - win_z_bot
                if win_h < 1.4:
                    continue

                # Match exact integer bay count along this panel's u_span (matching apply_block_facades.py!)
                u_span = p["u_span"]
                n_bays = max(1, int(round(u_span / bay_m)))
                bay_w = u_span / n_bays
                # Fit strictly inside each window opening (inset by win_x_margin on each side)
                open_w = bay_w * (1.0 - 2.0 * max(0.06, wx_margin))
                if open_w < 1.2:
                    continue

                n_dir = p["normal"]
                u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
                self_bvh = bvhs.get(bid)
                other_bvhs = [bvh for obid, bvh in bvhs.items() if obid != bid]
                for bi in range(n_bays):
                    u_center = -u_span * 0.5 + bay_w * (bi + 0.5)
                    z_mid = (win_z_bot + win_z_top) * 0.5
                    wall_pt = Vector((p["center_xy"].x, p["center_xy"].y, z_mid)) + u_dir * u_center
                    hw, hh = open_w * 0.5, win_h * 0.5
                    up = Vector((0.0, 0.0, 1.0))
                    # Verify solid building wall directly behind all 4 corners + center of this bay!
                    if self_bvh is not None:
                        bay_checks = [
                            wall_pt,
                            wall_pt - u_dir * (hw * 0.85) - up * (hh * 0.80),
                            wall_pt + u_dir * (hw * 0.85) - up * (hh * 0.80),
                            wall_pt + u_dir * (hw * 0.85) + up * (hh * 0.80),
                            wall_pt - u_dir * (hw * 0.85) + up * (hh * 0.80),
                        ]
                        if any((h := _snap_to_wall(q, n_dir, self_bvh, back_dist=0.55)) is None or (h - q).length > 0.14 for q in bay_checks):
                            continue
                    center = wall_pt + n_dir * off_m
                    # Require clear street frontage (>= 3.2m from neighboring buildings) and no self overhang right in front
                    if not _clear_ray(center + n_dir * 0.04, n_dir, 0.65, all_bvhs):
                        continue
                    if other_bvhs and not _clear_ray(center + n_dir * 0.08, n_dir, 3.2, other_bvhs):
                        continue
                    if sf.get("mix_shutter_cat", True) and kind not in ("bank_lobby", "lobby") and n_bays >= 3 and bi == n_bays - 1:
                        slot_name = "shutter_cat"
                    else:
                        slot_name = cycle[bi % len(cycle)]
                    use_uv = SLOT_UV[slot_name]
                    o = len(verts)
                    verts.extend([
                        tuple(center - u_dir * hw - up * hh),
                        tuple(center + u_dir * hw - up * hh),
                        tuple(center + u_dir * hw + up * hh),
                        tuple(center - u_dir * hw + up * hh),
                    ])
                    faces.append((o, o + 1, o + 2, o + 3))
                    uvs.append([(use_uv[0], use_uv[1]), (use_uv[2], use_uv[1]), (use_uv[2], use_uv[3]), (use_uv[0], use_uv[3])])

    if not faces:
        return [], None

    mat, bsdf = _make_emissive_sign_mat(f"HK_HorizSigns_Shopfronts_{block_name}", alb_p, emit_p, rough=0.14, metal=0.06)
    mesh = bpy.data.meshes.new(f"ShopfrontsV3_{block_name}")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly, fuv in zip(mesh.polygons, uvs):
        for li, uv in zip(poly.loop_indices, fuv):
            uv_layer.data[li].uv = uv
    obj = bpy.data.objects.new(f"ShopfrontsV3_{block_name}", mesh)
    bpy.context.collection.objects.link(obj)
    return [obj], bsdf


def _build_v3_ad_panels(block_name: str, building_panels: dict, specs: dict, bvhs: dict, out_tex_dir: Path):
    """Mount crisp 'Ads to be added' placeholder quads onto BOTH:
      1) Auto-detected protruding 2F-4F billboard/ad-panel boxes, AND
      2) Explicit spec-declared `ad_panels` (horizontal podium billboards & tall vertical wall ads),
    ray-snapped strictly to verified solid wall so no ad panel ever floats or overlaps."""
    alb_p = out_tex_dir / "hk_ads_placeholder_albedo.png"
    emit_p = out_tex_dir / "hk_ads_placeholder_emit.png"
    if not alb_p.exists():
        return [], None

    # 2048x1024 multi-aspect sheet (Blender UV: v=0 bottom, v=1 top):
    #   landscape (left-top):    0.002..0.498, 0.502..0.998
    #   wide      (left-bottom): 0.002..0.498, 0.002..0.498 (pre-condensed for 4:1 fascia banners!)
    #   portrait  (right):       0.502..0.998, 0.002..0.998
    UV_LANDSCAPE = (0.002, 0.502, 0.498, 0.998)
    UV_WIDE      = (0.002, 0.002, 0.498, 0.498)
    UV_PORTRAIT  = (0.502, 0.002, 0.998, 0.998)

    verts, faces, uvs = [], [], []
    all_bvhs = list(bvhs.values())

    def _try_mount_ad(bid: str, n_dir: Vector, wall_pt: Vector, w_m: float, h_m: float, off_m: float):
        if w_m < 2.2 or h_m < 1.4:
            return False
        u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
        hw, hh = w_m * 0.5, h_m * 0.5
        up = Vector((0.0, 0.0, 1.0))
        self_bvh = bvhs.get(bid)
        other_bvhs = [bvh for obid, bvh in bvhs.items() if obid != bid]
        if self_bvh is not None:
            checks = [
                wall_pt,
                wall_pt - u_dir * (hw * 0.78) - up * (hh * 0.72),
                wall_pt + u_dir * (hw * 0.78) - up * (hh * 0.72),
                wall_pt + u_dir * (hw * 0.78) + up * (hh * 0.72),
                wall_pt - u_dir * (hw * 0.78) + up * (hh * 0.72),
            ]
            if any((h := _snap_to_wall(q, n_dir, self_bvh, back_dist=0.65)) is None or (h - q).length > 0.22 for q in checks):
                return False
        center = wall_pt + n_dir * off_m
        if not _clear_ray(center + n_dir * 0.05, n_dir, 0.80, all_bvhs):
            return False
        if other_bvhs and not _clear_ray(center + n_dir * 0.08, n_dir, 2.5, other_bvhs):
            return False
        aspect = w_m / max(h_m, 0.1)
        if aspect < 0.82:
            au0, av0, au1, av1 = UV_PORTRAIT
        elif aspect >= 2.8:
            au0, av0, au1, av1 = UV_WIDE
        else:
            au0, av0, au1, av1 = UV_LANDSCAPE
        o = len(verts)
        verts.extend([
            tuple(center - u_dir * hw - up * hh),
            tuple(center + u_dir * hw - up * hh),
            tuple(center + u_dir * hw + up * hh),
            tuple(center - u_dir * hw + up * hh),
        ])
        faces.append((o, o + 1, o + 2, o + 3))
        uvs.append([(au0, av0), (au1, av0), (au1, av1), (au0, av1)])
        return True

    for bid, info in building_panels.items():
        min_z = info["bounds"][4]
        sp = specs.get(bid, {})

        # 1) Auto-detected protruding billboard boxes
        for ap in info.get("ad_panels", []):
            w_m = ap["u_span"] - 0.30
            h_m = (ap["z_max"] - ap["z_min"]) - 0.24
            z_mid = (ap["z_min"] + ap["z_max"]) * 0.5
            wall_pt = Vector((ap["center_xy"].x, ap["center_xy"].y, z_mid))
            _try_mount_ad(bid, ap["normal"], wall_pt, w_m, h_m, 0.08)

        # 2) Explicit spec-declared `ad_panels` (verified against real HK street photos / LandsD sheets)
        for sap in sp.get("ad_panels", []):
            target_sides = set(sap.get("sides", [sap["side"]] if "side" in sap else []))
            az0 = min_z + float(sap.get("z0", 6.0))
            az1 = min_z + float(sap.get("z1", 14.0))
            if az1 <= az0 + 1.2:
                continue
            u0f = max(0.02, min(0.95, float(sap.get("u0_frac", 0.04))))
            u1f = max(u0f + 0.05, min(0.98, float(sap.get("u1_frac", 0.96))))
            off_m = float(sap.get("offset_m", 0.10))

            for sk in sorted(target_sides):
                # Pick outermost facade panel on this side that overlaps [az0, az1]
                cands = []
                for p in info.get("facade_panels", []):
                    if p["side"] != sk:
                        continue
                    ov = min(p["z_max"], az1) - max(p["z_min"], az0)
                    if ov < 1.5 or p["u_span"] < 3.0:
                        continue
                    ext = round(p["center_xy"].dot(p["normal"]), 1)
                    cands.append((ext, ov, p["u_span"], p))
                if not cands:
                    continue
                cands.sort(key=lambda item: (-item[0], -item[1], -item[2]))
                p = cands[0][3]
                n_dir = p["normal"]
                u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
                zb = max(p["z_min"] + 0.16, az0)
                zt = min(p["z_max"] - 0.16, az1)
                h_m = zt - zb
                u_lo = -p["u_span"] * 0.5 + p["u_span"] * u0f
                u_hi = -p["u_span"] * 0.5 + p["u_span"] * u1f
                w_m = u_hi - u_lo
                u_mid = (u_lo + u_hi) * 0.5
                wall_pt = Vector((p["center_xy"].x, p["center_xy"].y, (zb + zt) * 0.5)) + u_dir * u_mid
                _try_mount_ad(bid, n_dir, wall_pt, w_m, h_m, off_m)

    if not faces:
        return [], None

    mat, bsdf = _make_emissive_sign_mat(f"HK_HorizSigns_Ads_{block_name}", alb_p, emit_p, rough=0.35, metal=0.05)
    mesh = bpy.data.meshes.new(f"AdPanelsV3_{block_name}")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly, fuv in zip(mesh.polygons, uvs):
        for li, uv in zip(poly.loop_indices, fuv):
            uv_layer.data[li].uv = uv
    obj = bpy.data.objects.new(f"AdPanelsV3_{block_name}", mesh)
    bpy.context.collection.objects.link(obj)
    print(f"AD_PANELS_BUILT {block_name}: {len(faces)} placeholder panels", flush=True)
    return [obj], bsdf
