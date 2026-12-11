"""Layer 3: Pure-Blender Hong Kong Under-Construction Building Generator.

Reads pre-clipped site rings from assets/city/facades/<block>_construction.json
and pre-generated bamboo netting textures from prepare_block_extras.py.
"""
import json
import math
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[3]


def _make_simple_mat(name: str, rgba, rough=0.8, metal=0.0, emit_rgb=None, emit_strength=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit_rgb is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit_rgb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def _make_scaffolding_mat(tex_dir: Path):
    name = "HK_BambooScaffolding"
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        return mat, mat.node_tree.nodes.get("Principled BSDF")
    alb_p = tex_dir / "hk_bamboo_net_albedo.png"
    nrm_p = tex_dir / "hk_bamboo_net_normal.png"
    emt_p = tex_dir / "hk_bamboo_net_emit.png"
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.86
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Strength"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    img_a = bpy.data.images.load(str(alb_p))
    img_a.colorspace_settings.name = "sRGB"
    img_a.pack()
    t_alb.image = img_a
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if emt_p.exists():
        t_em = nt.nodes.new("ShaderNodeTexImage")
        img_e = bpy.data.images.load(str(emt_p))
        img_e.colorspace_settings.name = "sRGB"
        img_e.pack()
        t_em.image = img_e
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    img_n = bpy.data.images.load(str(nrm_p))
    img_n.colorspace_settings.name = "Non-Color"
    img_n.pack()
    t_nrm.image = img_n
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.75
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat, bsdf


def _make_hoarding_mat(tex_dir: Path):
    name = "HK_HoardingBoard"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    alb_p = tex_dir / "hk_hoarding_albedo.png"
    if not alb_p.exists():
        return _make_simple_mat(name, (0.58, 0.22, 0.18, 1.0), rough=0.72, metal=0.08)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.64
    bsdf.inputs["Metallic"].default_value = 0.12
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    img_a = bpy.data.images.load(str(alb_p))
    img_a.colorspace_settings.name = "sRGB"
    img_a.pack()
    t_alb.image = img_a
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _extrude_ring_walls(ring_xy, z0: float, z1: float, uv_tile_m: float = 6.0, fit_v: bool = False):
    verts, faces, uvs = [], [], []
    area2 = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring_xy, ring_xy[1:]))
    pts = list(ring_xy) if area2 > 0 else list(reversed(ring_xy))
    u_acc = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 0.05:
            continue
        off = len(verts)
        verts.extend([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])
        faces.append((off, off + 1, off + 2, off + 3))
        u0, u1 = u_acc / uv_tile_m, (u_acc + seg) / uv_tile_m
        v0, v1 = (0.0, 1.0) if fit_v else (z0 / uv_tile_m, z1 / uv_tile_m)
        uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        u_acc += seg
    return verts, faces, uvs


def _add_mesh_obj(name: str, verts, faces, mat, uvs=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    if uvs is not None:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly, f_uvs in zip(mesh.polygons, uvs):
            for li, uv in zip(poly.loop_indices, f_uvs):
                uv_layer.data[li].uv = uv
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _add_box(name, center, size, mat, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    obj.rotation_euler = (0.0, 0.0, rot_z)
    obj.data.materials.append(mat)
    return obj


def _build_tower_crane(name_prefix: str, cx: float, cy: float, top_z: float, jib_len: float, angle_rad: float):
    mat_yellow = _make_simple_mat("CraneYellow", (0.86, 0.64, 0.10, 1.0), rough=0.42, metal=0.35)
    mat_dark = _make_simple_mat("CraneDark", (0.20, 0.22, 0.25, 1.0), rough=0.55, metal=0.45)
    mat_conc = _make_simple_mat("CraneCounterweight", (0.58, 0.59, 0.58, 1.0), rough=0.88, metal=0.0)
    mat_beacon = _make_simple_mat("CraneBeacon", (0.95, 0.16, 0.12, 1.0), rough=0.2, metal=0.0, emit_rgb=(1.0, 0.15, 0.10), emit_strength=6.0)

    mast_h = 18.0
    objs = []
    for dx in (-0.8, 0.8):
        for dy in (-0.8, 0.8):
            objs.append(_add_box(f"{name_prefix}_chord", (cx + dx, cy + dy, top_z + mast_h * 0.5), (0.22, 0.22, mast_h), mat_yellow))
    for z in range(2, int(mast_h), 3):
        objs.append(_add_box(f"{name_prefix}_ring", (cx, cy, top_z + z), (1.85, 1.85, 0.22), mat_yellow))

    jib_z = top_z + mast_h - 1.2
    dx_a, dy_a = math.cos(angle_rad), math.sin(angle_rad)
    objs.append(_add_box(f"{name_prefix}_cab", (cx + dx_a * 1.4, cy + dy_a * 1.4, jib_z - 1.0), (2.2, 1.8, 2.4), mat_dark, rot_z=angle_rad))

    counter_len = jib_len * 0.35
    total_len = jib_len + counter_len
    mid_off = (jib_len - counter_len) * 0.5
    objs.append(_add_box(f"{name_prefix}_jib", (cx + dx_a * mid_off, cy + dy_a * mid_off, jib_z), (total_len, 1.3, 1.3), mat_yellow, rot_z=angle_rad))
    objs.append(_add_box(f"{name_prefix}_weight", (cx - dx_a * (counter_len - 1.6), cy - dy_a * (counter_len - 1.6), jib_z - 0.3), (3.2, 2.2, 2.0), mat_conc, rot_z=angle_rad))
    objs.append(_add_box(f"{name_prefix}_apex", (cx, cy, top_z + mast_h + 2.5), (0.9, 0.9, 5.0), mat_yellow))
    objs.append(_add_box(f"{name_prefix}_beacon", (cx, cy, top_z + mast_h + 5.3), (0.55, 0.55, 0.55), mat_beacon))
    return objs


def add_construction_sites_for_block(block_name: str, manifest: dict, tex_dir: Path):
    site_json = tex_dir / f"{block_name}_construction.json"
    if not site_json.exists():
        return [], None
    payload = json.loads(site_json.read_text())
    sites = payload.get("sites", [])
    if not sites:
        return [], None

    mat_scaff, scaff_bsdf = _make_scaffolding_mat(tex_dir)
    mat_hoard = _make_hoarding_mat(tex_dir)
    mat_hoard_stripe = _make_simple_mat("HK_HoardingCream", (0.86, 0.84, 0.78, 1.0), rough=0.76, metal=0.0)
    mat_catchfan = _make_simple_mat("HK_CatchFanGreen", (0.14, 0.44, 0.36, 1.0), rough=0.80, metal=0.05)
    mat_concrete = _make_simple_mat("HK_RawConcrete", (0.64, 0.65, 0.63, 1.0), rough=0.90, metal=0.0)

    created = []
    for s in sites:
        oid = s["osm_id"]
        base_z = float(s["base_z"])
        height_m = float(s["height_m"])
        hoard_h = 4.6
        hoard_xy = [tuple(p) for p in s["hoarding_ring"]]
        canopy_xy = [tuple(p) for p in s["canopy_ring"]]
        tower_xy = [tuple(p) for p in s["tower_ring"]]

        # 1) Street-level covered hoarding with HK safety banners & hazard stripes
        v, f, uvs = _extrude_ring_walls(hoard_xy, base_z - 0.2, base_z + hoard_h, uv_tile_m=14.0, fit_v=True)
        created.append(_add_mesh_obj(f"ConstHoarding_{oid}", v, f, mat_hoard, uvs))

        cv_v, cv_f, cv_uv = _extrude_ring_walls(canopy_xy, base_z + hoard_h - 0.45, base_z + hoard_h + 0.15, uv_tile_m=4.0)
        created.append(_add_mesh_obj(f"ConstHoardBand_{oid}", cv_v, cv_f, mat_hoard_stripe, cv_uv))

        # 2) Emerald-green safety netting + bamboo scaffolding shell
        sv, sf, suvs = _extrude_ring_walls(tower_xy, base_z + hoard_h, base_z + height_m, uv_tile_m=6.0)
        created.append(_add_mesh_obj(f"ConstScaffolding_{oid}", sv, sf, mat_scaff, suvs))

        # 3) Concrete roof slab inside scaffolding parapet
        cap_pts = [(x, y, base_z + height_m - 1.2) for x, y in tower_xy[:-1]]
        if len(cap_pts) >= 3:
            created.append(_add_mesh_obj(f"ConstRoofSlab_{oid}", cap_pts, [tuple(range(len(cap_pts)))], mat_concrete))

        # 4) Angled HK catch-fan decks every ~14m
        in_pts = list(tower_xy)
        area2 = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(in_pts, in_pts[1:]))
        if area2 < 0:
            in_pts = list(reversed(in_pts))
        z_fan = 12.0
        while z_fan < height_m - 6.0:
            fv, ff = [], []
            for (x0, y0), (x1, y1) in zip(in_pts, in_pts[1:]):
                dx, dy = x1 - x0, y1 - y0
                seg = math.hypot(dx, dy)
                if seg < 1.5:
                    continue
                nx, ny = dy / seg, -dx / seg
                off = len(fv)
                fv.extend([
                    (x0, y0, base_z + z_fan),
                    (x1, y1, base_z + z_fan),
                    (x1 + nx * 1.35, y1 + ny * 1.35, base_z + z_fan + 0.95),
                    (x0 + nx * 1.35, y0 + ny * 1.35, base_z + z_fan + 0.95),
                ])
                ff.append((off, off + 1, off + 2, off + 3))
            if ff:
                created.append(_add_mesh_obj(f"ConstCatchFan_{oid}_{int(z_fan)}", fv, ff, mat_catchfan))
            z_fan += 14.0

        # 5) Yellow Tower Crane on top
        if float(s["area_m2"]) > 350.0:
            cr_x, cr_y = s["crane_xy"]
            created.extend(_build_tower_crane(f"Crane_{oid}", cr_x, cr_y, base_z + height_m - 1.2, jib_len=24.0, angle_rad=0.65))

        print(f"CONSTRUCTION_SITE_BUILT {oid} ('{s['name']}'): area={s['area_m2']}m2, h={height_m}m", flush=True)

    return created, scaff_bsdf
