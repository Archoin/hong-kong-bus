"""Layer 2: Lightweight Non-Colliding 3D Architectural Facade Relief Generator (Blender).

Adds iconic Hong Kong 3D facade relief strictly onto verified exterior facade wall
islands (never onto party walls, canopies, ducts, or into neighboring buildings):
  - Projecting bilingual HK blade signs / lightboxes (above 5.5m vehicle clearance)
  - Projecting concrete window hoods on specified towers (e.g. Dawning House)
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
NUM_BLADE_SIGNS = 8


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


def _make_blade_sign_mat(out_dir: Path):
    name = "HK_BladeSigns"
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        return mat, bsdf
    alb_p = out_dir / "hk_blade_signs_albedo.png"
    emit_p = out_dir / "hk_blade_signs_emit.png"
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.30
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Emission Strength"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_a = nt.nodes.new("ShaderNodeTexImage")
    ia = bpy.data.images.load(str(alb_p)); ia.colorspace_settings.name = "sRGB"; ia.pack()
    t_a.image = ia
    nt.links.new(t_a.outputs["Color"], bsdf.inputs["Base Color"])

    t_e = nt.nodes.new("ShaderNodeTexImage")
    ie = bpy.data.images.load(str(emit_p)); ie.colorspace_settings.name = "sRGB"; ie.pack()
    t_e.image = ie
    nt.links.new(t_e.outputs["Color"], bsdf.inputs["Emission Color"])
    return mat, bsdf


def _append_box(verts, faces, center: Vector, u_dir: Vector, n_dir: Vector, w_u: float, depth_n: float, h_z: float):
    """Append an oriented 3D box (aligned with wall tangent u_dir, outward normal n_dir, world +Z)."""
    hu, hn, hz = w_u * 0.5, depth_n * 0.5, h_z * 0.5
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
    faces.extend([
        (off + 0, off + 3, off + 2, off + 1),  # bottom
        (off + 4, off + 5, off + 6, off + 7),  # top
        (off + 0, off + 1, off + 5, off + 4),  # back (-n)
        (off + 2, off + 3, off + 7, off + 6),  # front (+n)
        (off + 1, off + 2, off + 6, off + 5),  # right (+u)
        (off + 3, off + 0, off + 4, off + 7),  # left (-u)
    ])


def _append_blade_sign(verts, faces, uvs, center: Vector, u_dir: Vector, n_dir: Vector, sign_idx: int, proj_len: float, h_z: float, thick: float = 0.24):
    """Append a double-sided projecting vertical HK blade sign with UV-mapped side faces."""
    hu, hn, hz = thick * 0.5, proj_len * 0.5, h_z * 0.5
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
    ncols = NUM_BLADE_SIGNS
    u0 = (sign_idx + 0.02) / ncols
    u1 = (sign_idx + 0.98) / ncols
    edge_uv = [(u0, 0.02), (u0 + 0.01, 0.02), (u0 + 0.01, 0.03), (u0, 0.03)]
    sign_uv_r = [(u0, 0.02), (u1, 0.02), (u1, 0.98), (u0, 0.98)]
    sign_uv_l = [(u1, 0.02), (u0, 0.02), (u0, 0.98), (u1, 0.98)]

    new_faces = [
        ((off + 0, off + 3, off + 2, off + 1), edge_uv),
        ((off + 4, off + 5, off + 6, off + 7), edge_uv),
        ((off + 0, off + 1, off + 5, off + 4), edge_uv),
        ((off + 2, off + 3, off + 7, off + 6), edge_uv),
        ((off + 1, off + 2, off + 6, off + 5), sign_uv_r),  # right visible face
        ((off + 3, off + 0, off + 4, off + 7), sign_uv_l),  # left visible face (unmirrored!)
    ]
    for f, fuv in new_faces:
        faces.append(f)
        uvs.append(fuv)


def _clear_ray(origin: Vector, direction: Vector, max_dist: float, other_bvhs) -> bool:
    for bvh in other_bvhs:
        loc, _, _, dist = bvh.ray_cast(origin, direction, max_dist)
        if loc is not None and dist <= max_dist:
            return False
    return True


def add_facade_relief_for_block(block_name: str, building_panels: dict, specs: dict, bvhs: dict, out_tex_dir: Path):
    """Build lightweight 3D facade relief meshes (AC units, window hoods, blade signs, roof tanks)
    for all buildings in the block. Returns (created_objects, blade_sign_bsdf)."""
    mat_ac = _make_mat("Relief_ACUnit", (0.80, 0.81, 0.80, 1.0), rough=0.58, metal=0.18)
    mat_hood = _make_mat("Relief_ConcreteHood", (0.68, 0.65, 0.60, 1.0), rough=0.84, metal=0.0)
    mat_steel = _make_mat("Relief_SteelBracket", (0.32, 0.34, 0.37, 1.0), rough=0.45, metal=0.65)
    mat_roof_tank = _make_mat("Relief_RoofTank", (0.72, 0.74, 0.75, 1.0), rough=0.55, metal=0.25)
    mat_blade, blade_bsdf = _make_blade_sign_mat(out_tex_dir)

    ac_v, ac_f = [], []
    hood_v, hood_f = [], []
    steel_v, steel_f = [], []
    roof_v, roof_f = [], []
    sign_v, sign_f, sign_uv = [], [], []

    for bid, info in building_panels.items():
        spec = specs[bid]
        relief_cfg = spec.get("relief", {})
        other_bvhs = [b for obid, b in bvhs.items() if obid != bid]
        seed = int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        min_z, max_z = info["bounds"][4], info["bounds"][5]
        h_total = max_z - min_z

        # Per-wall exterior facade panels
        for p in info["facade_panels"]:
            side = p["side"]
            n_dir = p["normal"]
            u_dir = Vector((-n_dir.y, n_dir.x, 0.0)).normalized()
            u_span = p["u_span"]
            z_span = p["z_span"]
            p_min_z = p["z_min"]
            p_max_z = p["z_max"]
            center_xy = p["center_xy"]  # point on the wall plane at mid-u

            side_spec = spec.get("sides", {}).get(side, {})
            if not isinstance(side_spec, dict):
                continue

            # 1) Projecting HK Blade Signs above 5.8m clearance on street-facing shopfront walls
            has_shop = any(z.get("style") == "shopfront" for z in side_spec.get("zones", []))
            if has_shop and relief_cfg.get("blade_signs", True) and u_span >= 8.0 and (p_min_z - min_z) < 6.0:
                n_signs = max(1, min(3, int(u_span // 11.0)))
                for si in range(n_signs):
                    u_off = (si + 0.5) / n_signs * (u_span * 0.72) - u_span * 0.36
                    z_sign = min_z + rng.uniform(7.2, min(11.5, h_total - 2.5))
                    if z_sign > p_max_z - 1.5 or z_sign < min_z + 6.2:
                        continue
                    wall_pt = Vector((center_xy.x, center_xy.y, z_sign)) + u_dir * u_off
                    if not _clear_ray(wall_pt + n_dir * 0.15, n_dir, 4.5, other_bvhs):
                        continue
                    proj_l = rng.uniform(1.3, 1.9)
                    sh = rng.uniform(3.4, 4.8)
                    sign_idx = (seed + si * 3) % NUM_BLADE_SIGNS
                    _append_blade_sign(sign_v, sign_f, sign_uv, wall_pt + n_dir * (proj_l * 0.5 + 0.35), u_dir, n_dir, sign_idx, proj_l, sh)
                    # Steel support brackets
                    for bz in (-sh * 0.32, sh * 0.32):
                        _append_box(steel_v, steel_f, wall_pt + n_dir * 0.25 + Vector((0, 0, bz)), u_dir, n_dir, 0.12, 0.55, 0.12)

            # 2) Projecting 3D concrete window hoods / AC units on flat residential/commercial tower walls
            # Skip glass curtain walls and Champion Building (which already has LandsD-surveyed 3D AC boxes!)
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
                        pt = Vector((center_xy.x, center_xy.y, z_cur)) + u_dir * u_cur
                        if _clear_ray(pt + n_dir * 0.15, n_dir, 2.2, other_bvhs):
                            if want_hoods:
                                # Projecting concrete sun/AC hood (e.g. Dawning House tower!)
                                _append_box(hood_v, hood_f, pt + n_dir * 0.34 + Vector((0, 0, fh * 0.24)), u_dir, n_dir, bay_m * 0.72, 0.68, 0.24)
                                if rng.random() < 0.55:
                                    _append_box(ac_v, ac_f, pt + n_dir * 0.26 + Vector((0, 0, -fh * 0.18)), u_dir, n_dir, 0.85, 0.48, 0.55)
                            elif rng.random() < ac_density:
                                # Tidy split-unit AC box below sill
                                _append_box(ac_v, ac_f, pt + n_dir * 0.24 + Vector((0, 0, -fh * 0.22)), u_dir, n_dir, 0.88, 0.45, 0.56)
                        u_cur += bay_m
                    z_cur += fh

        # 3) Clean rooftop silhouette detail (water tank + parapet frame on tall flat roofs)
        if h_total >= 30.0 and info["roof_center"] is not None:
            rc = info["roof_center"]
            rx, ry, rz = rc.x, rc.y, rc.z
            _append_box(roof_v, roof_f, Vector((rx - 1.8, ry + 1.2, rz + 1.2)), Vector((1, 0, 0)), Vector((0, 1, 0)), 2.8, 2.2, 2.4)
            _append_box(steel_v, steel_f, Vector((rx + 2.0, ry - 1.0, rz + 2.6)), Vector((1, 0, 0)), Vector((0, 1, 0)), 0.16, 0.16, 5.2)

    created = []
    for name, v, f, mat in [
        (f"Relief_AC_{block_name}", ac_v, ac_f, mat_ac),
        (f"Relief_Hoods_{block_name}", hood_v, hood_f, mat_hood),
        (f"Relief_Steel_{block_name}", steel_v, steel_f, mat_steel),
        (f"Relief_Roof_{block_name}", roof_v, roof_f, mat_roof_tank),
    ]:
        if f:
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(v, [], f)
            mesh.update()
            mesh.materials.append(mat)
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(obj)
            created.append(obj)

    if sign_f:
        mesh = bpy.data.meshes.new(f"Relief_BladeSigns_{block_name}")
        mesh.from_pydata(sign_v, [], sign_f)
        mesh.update()
        mesh.materials.append(mat_blade)
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly, fuv in zip(mesh.polygons, sign_uv):
            for li, uv in zip(poly.loop_indices, fuv):
                uv_layer.data[li].uv = uv
        obj = bpy.data.objects.new(f"Relief_BladeSigns_{block_name}", mesh)
        bpy.context.collection.objects.link(obj)
        created.append(obj)

    print(
        f"RELIEF_BUILT {block_name}: ac_faces={len(ac_f)}, hood_faces={len(hood_f)}, "
        f"blade_sign_faces={len(sign_f)}, roof_faces={len(roof_f)}",
        flush=True,
    )
    return created, blade_bsdf
