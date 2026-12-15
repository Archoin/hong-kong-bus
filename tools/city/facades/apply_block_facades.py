"""Apply crisp per-block facade atlas & semantic metric UVs to a block in Blender,
save an inspectable preview .blend, and render Day + Night views from the exact
reference cameras for side-by-side QA.

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
    --python tools/city/facades/apply_block_facades.py -- block_-1_-2
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
sys.path.insert(0, str(ROOT / "tools/city/facades"))
from landsd_to_blender import read_mesh
from build_facade_relief import add_facade_relief_for_block
from build_construction_site import add_construction_sites_for_block


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.cameras, bpy.data.lights):
        for item in list(col):
            if item.users == 0:
                col.remove(item)


def polygon_parts(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]] if geom["coordinates"] else []
    if geom["type"] == "MultiPolygon":
        return [c for c in geom["coordinates"] if c]
    if geom["type"] == "GeometryCollection":
        return [p for g in geom["geometries"] for p in polygon_parts(g)]
    return []


def build_building_geometry(row, cx, cy, cz, marine=False, audit=None):
    """Return (coords, faces, face_is_skirt, local_bounds, base_z) in block-local Blender coords."""
    raw, indices = read_mesh(row)
    g0 = json.loads((ROOT / row["file"]).read_text())
    m13 = float(g0["nodes"][0]["matrix"][13])
    ground = float(row["ground"])
    # Preserve surveyed podium-mounted tower elevation when LandsD m[13] sits well above ground
    # A pier starts at the water datum. Snapping its piles to land lifts the passenger deck.
    base = m13 if marine or (m13 - ground) > 1.5 else ground
    low = min(p[2] for p in raw)
    bx, bz = float(row["x"]), float(row["z"])

    coords = [(bx + x - cx, -bz + y + cz, base + z - low - cy) for x, y, z in raw]

    # Signed volume check (same as build_blocks.py)
    volume = 0.0
    for i in range(0, len(indices), 3):
        a, b, c = (raw[j] for j in indices[i:i + 3])
        volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0

    source_faces = [tuple(indices[i:i + 3]) for i in range(0, len(indices), 3)]
    if volume < 0:
        source_faces = [tuple(reversed(f)) for f in source_faces]

    if audit is not None:
        audit.update(signed_volume=volume, reoriented_faces=len(source_faces) if volume < 0 else 0, visual_base=base)

    cut_faces = []
    if "headroom_cut" in row and (ROOT / row["headroom_cut"]["file"]).exists():
        cut = np.load(ROOT / row["headroom_cut"]["file"])
        removed = set(int(k) for k in cut["removed"])
        source_faces = [f for k, f in enumerate(source_faces) if k not in removed]
        for tri in cut["added"]:
            tcoords = [(bx + x - cx, -bz + y + cz, base + z - low - cy) for x, y, z in tri]
            order = tuple(reversed(range(3))) if volume < 0 else (0, 1, 2)
            cut_faces.append((tcoords, order))

    verts = list(coords)
    faces = list(source_faces)
    is_skirt = [False] * len(faces)

    for tri, order in cut_faces:
        off = len(verts)
        verts.extend(tri)
        faces.append(tuple(off + i for i in order))
        is_skirt.append(False)

    # Local bounds of the building proper (excluding foundation skirt)
    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    zs = [p[2] for p in coords]
    bounds = (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

    # Foundation skirt (only for ground-anchored buildings, not podium-mounted towers)
    if (m13 - ground) <= 1.5:
        for part in polygon_parts(row["clipped_geometry"]):
            for ring in part:
                ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) > 0
                for a, b in zip(ring, ring[1:]):
                    off = len(verts)
                    verts.extend([
                        (x - cx, -z + cz, y - cy)
                        for x, z, y in [
                            (a[0], a[1], row["skirt_bottom"]),
                            (b[0], b[1], row["skirt_bottom"]),
                            (b[0], b[1], base),
                            (a[0], a[1], base),
                        ]
                    ])
                    f = (off, off + 3, off + 2, off + 1) if ccw else (off, off + 1, off + 2, off + 3)
                    faces.append(f)
                    is_skirt.append(True)

    return verts, faces, is_skirt, bounds, base - cy


def prune_floating_survey_stubs(obj, min_z: float, max_z: float, is_skirt: list[bool]):
    """Welded-safe removal of genuinely disconnected mid-air photogrammetry sign boxes /
    hanging half-pillars (e.g. 10-tri floating boxes in LandsD GLTF0) WITHOUT ever
    breaking or punching holes in the main building shell or canopies."""
    # Build a temporary welded copy ONLY to find true topological components
    bm_w = bmesh.new()
    bm_w.from_mesh(obj.data)
    bm_w.faces.ensure_lookup_table()
    # Tag original face index on a custom int layer before welding
    orig_idx_layer = bm_w.faces.layers.int.new("orig_fi")
    for f in bm_w.faces:
        f[orig_idx_layer] = f.index
    bmesh.ops.remove_doubles(bm_w, verts=bm_w.verts, dist=0.08)
    bm_w.faces.ensure_lookup_table()

    visited = set()
    delete_orig_fis = set()
    for f in bm_w.faces:
        if f.index in visited:
            continue
        comp = []
        stack = [f]
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        xs = [v.co.x for cf in comp for v in cf.verts]
        ys = [v.co.y for cf in comp for v in cf.verts]
        zs = [v.co.z for cf in comp for v in cf.verts]
        if not zs:
            continue
        cz0, cz1 = min(zs), max(zs)
        c_h = cz1 - cz0
        c_xy = max(max(xs) - min(xs), max(ys) - min(ys))
        # Strict criteria for disconnected photogrammetry debris (welded-safe: zero holes in main shell!):
        #   A) Small mid-air floating boxes / rooftop fin scraps (<= 24 tris)
        #   B) Disconnected protruding vertical photogrammetry sign boards (<= 20 tris, narrow XY)
        #   C) Paper-thin broken canopy slivers (<= 6 tris, height < 0.8m)
        is_small_box = (
            len(comp) <= 24 and cz0 > min_z + 1.5 and cz1 < max_z - 3.0 and c_h < 5.5 and c_xy < 5.5
        )
        is_vert_sign_stub = (
            len(comp) <= 20 and cz0 > min_z + 6.0 and cz1 < max_z - 10.0 and c_xy < 4.5 and 5.5 <= c_h < 22.0
        )
        is_thin_sliver = (
            len(comp) <= 6 and cz0 > min_z + 1.5 and c_h < 0.85
        )
        if is_small_box or is_vert_sign_stub or is_thin_sliver:
            for cf in comp:
                delete_orig_fis.add(cf[orig_idx_layer])
    bm_w.free()

    if not delete_orig_fis:
        return 0, is_skirt

    # Delete ONLY those exact disconnected faces from the unwelded mesh (zero holes in main shell!)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    del_faces = [bm.faces[i] for i in sorted(delete_orig_fis) if i < len(bm.faces)]
    new_is_skirt = [sk for i, sk in enumerate(is_skirt) if i not in delete_orig_fis]
    bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(obj.data)
    obj.data.update()
    bm.free()
    return len(del_faces), new_is_skirt


def classify_and_uv_building(obj, is_skirt, bounds, b_atlas, rects, other_bvhs, self_bvh=None):
    """Classify faces using true connected coplanar islands to keep windows strictly on
    real exterior wall panels (never on 3D pipes/ducts, AC boxes, awnings, canopies, or party walls)."""
    min_x, max_x, min_y, max_y, min_z, max_z = bounds
    span_x = max(0.1, max_x - min_x)
    span_y = max(0.1, max_y - min_y)
    span_z = max(0.1, max_z - min_z)
    podium_h = float(b_atlas.get("podium_h", 16.0))

    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")

    # Project into the surveyed tower's own coordinate system. Keep the mesh
    # and the normals returned to the relief builder in world-aligned axes.
    elev_axes = b_atlas.get("elevation_axes") or {}
    angle_deg = b_atlas.get("angle_deg")
    if angle_deg is None:
        angle_deg = elev_axes.get("angle_deg", 0.0)
    angle = math.radians(float(angle_deg or 0.0))
    ax = Vector((math.cos(angle), math.sin(angle), 0))
    ay = Vector((-ax.y, ax.x, 0))
    if angle:
        coords = [v.co for v in mesh.vertices]
        if b_atlas.get("shaft_only"):
            # Podium and entrance awnings extend beyond the actual office shaft.
            # Measure its cross section halfway up, including long unsplit walls.
            z = (min_z + max_z) * .5
            section = []
            for edge in mesh.edges:
                a, b = (coords[i] for i in edge.vertices)
                if min(a.z, b.z) <= z < max(a.z, b.z):
                    section.append(a.lerp(b, (z-a.z) / (b.z-a.z)))
            if section:
                coords = section
        xs = [co.dot(ax) for co in coords]
        ys = [co.dot(ay) for co in coords]
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        span_x, span_y = max_x - min_x, max_y - min_y

    # Pass 1: Pre-classify non-vertical / skirt faces and build vertex-bucket adjacency
    # (LandsD meshes have unwelded vertices, so 5cm spatial quantization reconnects shared edges!)
    face_meta = {}
    vert_to_faces = defaultdict(list)
    vertical_faces = []
    for fi, poly in enumerate(mesh.polygons):
        n = poly.normal
        c = poly.center
        if fi < len(is_skirt) and is_skirt[fi]:
            face_meta[fi] = "skirt"
        elif n.z > 0.55:
            face_meta[fi] = "roof"
        elif n.z < -0.55:
            face_meta[fi] = "soffit"
        elif c.z < min_z - 0.15:
            face_meta[fi] = "skirt"
        else:
            face_meta[fi] = "vertical"
            vertical_faces.append(fi)
            for vi in poly.vertices:
                co = mesh.vertices[vi].co
                # 5cm grid quantization reconnects unwelded adjacent triangles cleanly
                vkey = (int(round(co.x * 20.0)), int(round(co.y * 20.0)), int(round(co.z * 20.0)))
                vert_to_faces[vkey].append(fi)

    # Pass 2: Connected coplanar vertical islands (shared quantized vertex + dot(n1, n2) > 0.94)
    visited = set()
    face_class = {}
    face_island_u = {}
    stats = defaultdict(int)
    facade_panels = []
    ad_panels = []
    island_records = []

    for start_fi in vertical_faces:
        if start_fi in visited:
            continue
        stack = [start_fi]
        visited.add(start_fi)
        island = []
        while stack:
            cur = stack.pop()
            island.append(cur)
            cn = mesh.polygons[cur].normal
            for vi in mesh.polygons[cur].vertices:
                co = mesh.vertices[vi].co
                vkey = (int(round(co.x * 20.0)), int(round(co.y * 20.0)), int(round(co.z * 20.0)))
                for nb in vert_to_faces[vkey]:
                    if nb in visited:
                        continue
                    if cn.dot(mesh.polygons[nb].normal) > 0.94:
                        visited.add(nb)
                        stack.append(nb)

        # Measure true geometric shape of this connected island
        area_sum = 0.0
        avg_n = Vector((0.0, 0.0, 0.0))
        centers = []
        for fi in island:
            poly = mesh.polygons[fi]
            area_sum += poly.area
            avg_n += poly.normal * poly.area
            centers.append((poly.area, poly.center))
        if area_sum < 1e-5 or avg_n.length < 1e-6:
            for fi in island:
                face_class[fi] = "trim"
            continue
        avg_n.normalize()

        nh = Vector((avg_n.x, avg_n.y, 0.0))
        if nh.length < 1e-5:
            for fi in island:
                face_class[fi] = "trim"
            continue
        nh.normalize()
        tx, ty = -nh.y, nh.x

        pz_min, pz_max = 1e9, -1e9
        pu_min, pu_max = 1e9, -1e9
        plane_d_sum = 0.0
        for fi in island:
            poly = mesh.polygons[fi]
            plane_d_sum += (poly.center.x * nh.x + poly.center.y * nh.y) * poly.area
            for vi in poly.vertices:
                co = mesh.vertices[vi].co
                pz_min = min(pz_min, co.z); pz_max = max(pz_max, co.z)
                u_val = co.x * tx + co.y * ty
                pu_min = min(pu_min, u_val); pu_max = max(pu_max, u_val)

        fx, fy = nh.dot(ax), nh.dot(ay)
        if abs(fx) >= abs(fy):
            side = "E" if fx >= 0 else "W"
        else:
            side = "N" if fy >= 0 else "S"

        island_records.append({
            "island": island,
            "area_sum": area_sum,
            "avg_n": avg_n,
            "nh": nh,
            "tx": tx,
            "ty": ty,
            "fx": fx,
            "fy": fy,
            "side": side,
            "d_plane": plane_d_sum / area_sum,
            "pz_min": pz_min,
            "pz_max": pz_max,
            "pu_min": pu_min,
            "pu_max": pu_max,
            "centers": centers,
        })

    # Find the main facade plane offset per side (largest total vertical area) to detect
    # protruding 2F-4F billboard / ad-panel boxes (never paint windows onto ad panels!)
    side_plane_areas: dict[str, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    for rec in island_records:
        if rec["area_sum"] >= 10.0 and (rec["pz_max"] - rec["pz_min"]) >= 4.0:
            side_plane_areas[rec["side"]][round(rec["d_plane"], 1)] += rec["area_sum"]
    main_plane_by_side = {
        s: max(dm.items(), key=lambda kv: kv[1])[0]
        for s, dm in side_plane_areas.items() if dm
    }

    for rec in island_records:
        island = rec["island"]
        area_sum = rec["area_sum"]
        avg_n = rec["avg_n"]
        nh = rec["nh"]
        tx, ty = rec["tx"], rec["ty"]
        fx, fy = rec["fx"], rec["fy"]
        side = rec["side"]
        d_plane = rec["d_plane"]
        pz_min, pz_max = rec["pz_min"], rec["pz_max"]
        pu_min, pu_max = rec["pu_min"], rec["pu_max"]
        centers = rec["centers"]

        z_span = pz_max - pz_min
        u_span = pu_max - pu_min
        bbox_area = max(u_span * z_span, 1e-5)
        fill_ratio = area_sum / bbox_area
        eff_thick = area_sum / max(u_span, z_span, 1e-5)
        avg_z_local = (pz_min + pz_max) * 0.5 - min_z
        is_ground_shop = (pz_min - min_z) < 0.6 and z_span >= 2.1 and u_span >= 1.8 and area_sum >= 5.0
        main_d = main_plane_by_side.get(side)
        is_protruding_ad_panel = (
            (not is_ground_shop)
            and main_d is not None
            and (d_plane > main_d + 1.0)
            and (pz_min - min_z) >= 2.5
            and (pz_max - min_z) <= 24.0
            and 2.0 <= z_span <= 8.5
            and u_span >= 4.0
            and area_sum >= 12.0
            and max(abs(fx), abs(fy)) >= 0.70
        )

        uv_mode = b_atlas.get("uv_mode", "standard")
        if uv_mode == "market":
            # Keep the survey's recessed glazing on the same elevation as the
            # masonry. Never project windows twice onto the jamb returns.
            cls = f"side:{side}" if max(abs(fx),abs(fy)) > .97 and u_span > .48 else "trim"
        elif uv_mode in ("projected_heritage", "curved_glass"):
            # High-detail sculpted heritage/infrastructure landmarks (e.g. Western Market arches,
            # MTR vent shaft): project all cardinal exterior facade islands 1:1 onto the crisp
            # elevation atlas, sending only narrow moldings/non-cardinal curved ribs to trim.
            card_align = max(abs(fx), abs(fy))
            is_pipe_strip = (u_span < 0.55 and z_span > 1.8) or (z_span < 0.45 and u_span < 0.45)
            if uv_mode == "curved_glass" and z_span > span_z * .45:
                cls = f"side:{side}"
            elif card_align < 0.72 or area_sum < 0.65 or is_pipe_strip:
                cls = "podium_trim" if avg_z_local < podium_h else "trim"
            elif b_atlas["sides"][side] == b_atlas["swatches"]["blank"]:
                cls = "blank"
            else:
                cls = f"side:{side}"
                if area_sum >= 8.0 and u_span >= 4.0 and z_span >= 3.0:
                    u_mid = (pu_min + pu_max) * 0.5
                    c_xy = Vector((nh.x * d_plane + tx * u_mid, nh.y * d_plane + ty * u_mid, 0.0))
                    facade_panels.append({
                        "side": side,
                        "normal": nh.copy(),
                        "center_xy": c_xy,
                        "u_span": u_span,
                        "z_span": z_span,
                        "z_min": pz_min,
                        "z_max": pz_max,
                        "area": area_sum,
                    })
        # 0) Protruding 2F-4F billboard / ad-panel boxes: never paint windows on them!
        elif is_protruding_ad_panel:
            cls = "blank"
            u_mid = (pu_min + pu_max) * 0.5
            c_xy = Vector((nh.x * d_plane + tx * u_mid, nh.y * d_plane + ty * u_mid, 0.0))
            ad_panels.append({
                "side": side,
                "normal": nh.copy(),
                "center_xy": c_xy,
                "u_span": u_span,
                "z_span": z_span,
                "z_min": pz_min,
                "z_max": pz_max,
                "area": area_sum,
            })
        # 1) Pipes, exhaust ducts, narrow L-shaped chases: sparse bounding box & thin effective width
        elif fill_ratio < 0.44 and eff_thick < 1.85 and area_sum < 45.0:
            cls = "duct"
        # 2) Faceted cylindrical/curved structural columns & narrow trim cheeks (never wrap windows on round pillars!)
        #    Note: allow cardinal-aligned tall glass bays between 3D fins (u_span >= 1.25m, z_span >= 6m, align >= 0.92).
        elif (
            (max(abs(fx), abs(fy)) < 0.88 and u_span < 3.2)
            or (u_span < 1.15)
            or (u_span < 1.95 and z_span > u_span * 2.4 and not (max(abs(fx), abs(fy)) >= 0.92 and u_span >= 1.25 and z_span >= 6.0 and area_sum >= 10.0))
        ):
            cls = "podium_trim" if avg_z_local < podium_h else "trim"
        # 3) Small protruding AC boxes, projecting awning/canopy strips, balcony rails, narrow piers/fins
        elif (not is_ground_shop) and (z_span < 2.65 or u_span < 1.25 or area_sum < 6.5 or eff_thick < 1.20):
            cls = "podium_trim" if avg_z_local < podium_h else "trim"
        # 3b) Explicit blank side in building spec
        elif b_atlas["sides"][side] == b_atlas["swatches"]["blank"]:
            cls = "blank"
        else:
            # 4) Automatic party-wall & self-occlusion check (prevents windows overlapping canopies/columns/neighbors)
            centers.sort(key=lambda item: -item[0])
            sample_pts = [pt for _, pt in centers[:5]]
            hits = 0
            all_check_bvhs = list(other_bvhs) + ([self_bvh] if self_bvh is not None else [])
            for pt in sample_pts:
                origin = pt + avg_n * 0.18
                hit_any = False
                for obvh in all_check_bvhs:
                    loc, _, _, dist = obvh.ray_cast(origin, avg_n, 2.0)
                    if loc is not None and dist <= 2.0:
                        hit_any = True
                        break
                if hit_any:
                    hits += 1
            if sample_pts and (hits / len(sample_pts)) >= 0.45:
                cls = "podium_trim" if avg_z_local < podium_h else "blank"
            else:
                cls = f"side:{side}"
                u_mid = (pu_min + pu_max) * 0.5
                c_xy = Vector((nh.x * d_plane + tx * u_mid, nh.y * d_plane + ty * u_mid, 0.0))
                side_bay_info = b_atlas.get("side_bays", {}).get(side)
                k_bays = None
                if side_bay_info is not None:
                    ref_w_m, ref_n_bays = float(side_bay_info[0]), max(1, int(side_bay_info[1]))
                    bay_w_m = ref_w_m / ref_n_bays
                    k_bays = max(1, min(ref_n_bays, int(round(u_span / max(bay_w_m, 0.5)))))
                facade_panels.append({
                    "side": side,
                    "normal": nh.copy(),
                    "center_xy": c_xy,
                    "u_span": u_span,
                    "z_span": z_span,
                    "z_min": pz_min,
                    "z_max": pz_max,
                    "area": area_sum,
                    "k_bays": k_bays,
                })

        for fi in island:
            if cls.startswith("side:") and (other_bvhs or self_bvh is not None):
                # Per-polygon occlusion check: even on a tall partially-exposed island,
                # mask any individual polygon buried directly behind a neighbor building or
                # protruding self-podium/column so windows never bleed into solid overlaps.
                poly = mesh.polygons[fi]
                c_pt = poly.center
                p_n = poly.normal
                pts_chk = [c_pt]
                for vi in poly.vertices[:2]:
                    pts_chk.append(c_pt.lerp(mesh.vertices[vi].co, 0.45))
                occ_hits = 0
                for q in pts_chk:
                    orig = q + p_n * 0.14
                    hit_n = False
                    for obvh in other_bvhs:
                        loc, _, _, dist = obvh.ray_cast(orig, p_n, 1.35)
                        if loc is not None and dist <= 1.35:
                            hit_n = True
                            break
                    if not hit_n and self_bvh is not None:
                        loc, _, _, dist = self_bvh.ray_cast(orig, p_n, 0.75)
                        if loc is not None and dist <= 0.75:
                            hit_n = True
                    if hit_n:
                        occ_hits += 1
                if occ_hits == len(pts_chk):
                    face_class[fi] = "podium_trim" if (c_pt.z - min_z) < podium_h else "blank"
                    continue
            face_class[fi] = cls
            if cls.startswith("side:"):
                face_island_u[fi] = (tx, ty, pu_min, pu_max)

    # Pass through the identical projection used for the texture. Adjacent
    # coplanar islands must share a shopfront grid, even on a rotated street.
    axes = {"N": (-ax,-max_x,span_x), "S": (ax,min_x,span_x),
            "W": (-ay,-max_y,span_y), "E": (ay,min_y,span_y)}
    for panel in facade_panels:
        panel["shop_axis"] = axes[panel["side"]]

    # Find highest large flat roof center for Layer 2 rooftop silhouettes
    roof_pts = []
    for fi, poly in enumerate(mesh.polygons):
        if face_meta[fi] == "roof" and poly.area > 6.0 and poly.center.z > max_z - 8.0:
            roof_pts.append((poly.area, poly.center))
    roof_center = max(roof_pts, key=lambda x: x[0])[1].copy() if roof_pts else None

    # Pass 3: Assign final UVs per polygon loop (keep islands whole; never split quads along diagonals!)
    for fi, poly in enumerate(mesh.polygons):
        kind = face_meta[fi]
        cls = face_class[fi] if kind == "vertical" else kind
        stats[cls] += 1

        if cls.startswith("side:"):
            s = cls.split(":")[1]
            rkey = b_atlas["sides"][s]
            u0, v0, u1, v1 = rects[rkey]
            isl_u = face_island_u.get(fi)
            side_bay_info = b_atlas.get("side_bays", {}).get(s)
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                if isl_u is not None and side_bay_info is not None:
                    itx, ity, ipu0, ipu1 = isl_u
                    u_span_m = max(ipu1 - ipu0, 0.01)
                    ref_w_m, ref_n_bays = float(side_bay_info[0]), max(1, int(side_bay_info[1]))
                    bay_w_m = ref_w_m / ref_n_bays
                    k_bays = max(1, min(ref_n_bays, int(round(u_span_m / max(bay_w_m, 0.5)))))
                    local_u = max(0.0, min(1.0, (co.x * itx + co.y * ity - ipu0) / u_span_m))
                    un = local_u * (float(k_bays) / float(ref_n_bays))
                elif s == "S":
                    un = (co.dot(ax) - min_x) / span_x
                elif s == "N":
                    un = (max_x - co.dot(ax)) / span_x
                elif s == "E":
                    un = (co.dot(ay) - min_y) / span_y
                else:  # W
                    un = (max_y - co.dot(ay)) / span_y
                vn = (co.z - min_z) / span_z
                un = max(0.0, min(1.0, un))
                vn = max(0.0, min(1.0, vn))
                uv_layer.data[li].uv = (u0 + un * (u1 - u0), v0 + vn * (v1 - v0))
        else:
            sw_name = cls if cls in b_atlas["swatches"] else "blank"
            rkey = b_atlas["swatches"][sw_name]
            u0, v0, u1, v1 = rects[rkey]
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                if sw_name == "roof":
                    un = max(0.0, min(1.0, (co.dot(ax) - min_x) / span_x))
                    vn = max(0.0, min(1.0, (co.dot(ay) - min_y) / span_y))
                else:
                    un = 0.5
                    vn = 0.5
                uv_layer.data[li].uv = (u0 + un * (u1 - u0), v0 + vn * (v1 - v0))

    return dict(stats), facade_panels, roof_center, ad_panels


def build_pbr_material(block_name: str, layout: dict):
    mat = bpy.data.materials.new(f"Facade_{block_name}")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    out.location = (500, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo (sRGB)
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-400, 260)
    img_alb = bpy.data.images.load(str(ROOT / layout["albedo"]))
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # PBR packed map (Non-Color: R=Roughness, G=Metallic, B=EmitMask)
    tex_pbr = nt.nodes.new("ShaderNodeTexImage")
    tex_pbr.location = (-400, -40)
    img_pbr = bpy.data.images.load(str(ROOT / layout["pbr"]))
    img_pbr.colorspace_settings.name = "Non-Color"
    img_pbr.pack()
    tex_pbr.image = img_pbr

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-100, -40)
    nt.links.new(tex_pbr.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Red"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Metallic"])

    # Night emission color map (sRGB)
    tex_emit = nt.nodes.new("ShaderNodeTexImage")
    tex_emit.location = (-400, -340)
    img_emit = bpy.data.images.load(str(ROOT / layout["emit_color"]))
    img_emit.colorspace_settings.name = "sRGB"
    img_emit.pack()
    tex_emit.image = img_emit
    nt.links.new(tex_emit.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.0

    # Tangent-space Normal Map (Non-Color) for crisp architectural recess/ledge/seam lighting
    if layout.get("normal") and (ROOT / layout["normal"]).exists():
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.location = (-400, -640)
        img_nrm = bpy.data.images.load(str(ROOT / layout["normal"]))
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-100, -640)
        nmap.inputs["Strength"].default_value = 0.65
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat, bsdf


def add_sun(name, energy, rot_deg, color=(1.0, 0.96, 0.90)):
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


def build_day_world():
    """Balanced 0..1 daylight sky + bright horizon + contrasting urban street reflection so
    brushed aluminum (metallic=0.88) and reflective glass show a crisp metallic sheen without clipping white."""
    world = bpy.data.worlds.new("DayWorld")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.92
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # High-contrast urban reflection horizon (dark street -> urban shadow band -> crisp bright horizon -> blue HK sky)
    # Metallic brushed aluminum reflects this gradient directly, making silver metal read unmistakably!
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.60
    mr.inputs["From Max"].default_value = 0.75
    mr.clamp = True
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.12, 0.13, 0.15, 1.0)    # dark asphalt bounce below
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.20, 0.44, 0.80, 1.0)    # rich blue HK zenith
    e_urb = cr.elements.new(0.36)
    e_urb.color = (0.26, 0.28, 0.33, 1.0)             # opposite urban skyline reflection
    e_hor = cr.elements.new(0.46)
    e_hor.color = (0.92, 0.94, 0.96, 1.0)             # sharp bright horizon band (metallic highlight!)
    e_sky = cr.elements.new(0.58)
    e_sky.color = (0.46, 0.68, 0.92, 1.0)             # clean daylight sky blue
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    return world


def build_night_world():
    """Deep Hong Kong night sky with warm amber/magenta urban horizon glow so metals & glass catch city light."""
    world = bpy.data.worlds.new("NightWorld")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.55
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.45
    mr.inputs["From Max"].default_value = 0.75
    mr.clamp = True
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "B_SPLINE"
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.09, 0.07, 0.09, 1.0)    # dark wet-street bounce
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.015, 0.025, 0.065, 1.0) # deep night zenith
    e_hor = cr.elements.new(0.40)
    e_hor.color = (0.24, 0.16, 0.20, 1.0)             # warm HK neon city-glow horizon!
    e_mid = cr.elements.new(0.60)
    e_mid.color = (0.04, 0.06, 0.14, 1.0)
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    return world


def setup_night_bloom_compositor(scene):
    """Configure a Blender 5.2 Bloom glare node for authentic soft HK neon night aura (toggled via scene.use_nodes)."""
    try:
        ng = bpy.data.node_groups.new("HK_NightBloom", "CompositorNodeTree")
        scene.compositing_node_group = ng
        ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        glare = ng.nodes.new("CompositorNodeGlare")
        glare.inputs["Type"].default_value = "Bloom"
        glare.inputs["Threshold"].default_value = 0.95
        glare.inputs["Strength"].default_value = 0.50
        glare.inputs["Size"].default_value = 0.55
        out = ng.nodes.new("NodeGroupOutput")
        ng.links.new(rl.outputs["Image"], glare.inputs["Image"])
        ng.links.new(glare.outputs["Image"], out.inputs["Image"])
        return glare
    except Exception as ex:
        print("WARN compositor bloom skipped:", ex, flush=True)
        return None


def render_stage_views(scene, cam_obj, cam_data, cameras, out_dir: Path, day_world, night_world, sun_main, sun_fill, bsdf, sign_bsdfs=None, glare_node=None, scaff_bsdf=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    sign_bsdfs = sign_bsdfs or []
    # DAY
    scene.world = day_world
    if glare_node is not None:
        glare_node.inputs["Strength"].default_value = 0.0
    sun_main.data.energy = 2.8
    sun_main.data.color = (1.0, 0.96, 0.90)
    sun_fill.data.energy = 0.55
    bsdf.inputs["Emission Strength"].default_value = 0.03
    if scaff_bsdf is not None:
        scaff_bsdf.inputs["Emission Strength"].default_value = 0.0
    for sb in sign_bsdfs:
        if sb is not None:
            sb.inputs["Emission Strength"].default_value = 0.35
    for cname, spec in cameras.items():
        cam_data.lens = spec["lens"]
        aim_camera(cam_obj, spec["pos"], spec["target"])
        scene.render.filepath = str(out_dir / f"clean_day_{cname}.png")
        bpy.ops.render.render(write_still=True)

    # NIGHT
    scene.world = night_world
    if glare_node is not None:
        glare_node.inputs["Strength"].default_value = 0.52
    sun_main.data.energy = 0.16
    sun_main.data.color = (0.52, 0.66, 0.98)
    sun_fill.data.energy = 0.14
    bsdf.inputs["Emission Strength"].default_value = 2.2
    if scaff_bsdf is not None:
        scaff_bsdf.inputs["Emission Strength"].default_value = 1.4
    for sb in sign_bsdfs:
        if sb is not None:
            # Preserves vivid saturated crimson/emerald/cyan/magenta neon tube hues + triggers Bloom aura!
            sb.inputs["Emission Strength"].default_value = 2.4
    for cname, spec in cameras.items():
        cam_data.lens = spec["lens"]
        aim_camera(cam_obj, spec["pos"], spec["target"])
        scene.render.filepath = str(out_dir / f"clean_night_{cname}.png")
        bpy.ops.render.render(write_still=True)


def set_objs_visible(objs, visible: bool):
    for o in objs:
        o.hide_render = not visible
        o.hide_viewport = not visible


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    parser.add_argument("--all-stages", action="store_true", help="Render layer1, layer12, and layer123 into stages/")
    args = parser.parse_args(argv)

    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text())
    layout = json.loads((ROOT / "assets/city/facades" / f"{args.block}_atlas.json").read_text())
    specs = {
        b["id"]: json.loads((ROOT / "tools/source/city/facades" / f"{b['id']}.json").read_text())
        for b in manifest["buildings"]
    }
    review_dir = ROOT / "captures/facade_review" / args.block
    review_dir.mkdir(exist_ok=True, parents=True)
    camera_path = review_dir / "cameras.json"

    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 24
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = True
    try:
        scene.view_settings.view_transform = "Standard"
    except Exception:
        pass

    cx, cy, cz = manifest["center"]
    mat, bsdf = build_pbr_material(args.block, layout)

    # First pass: create all building meshes & BVHTrees for party-wall raycasting
    b_entries = []
    bvhs = {}
    all_mins = Vector((1e9, 1e9, 1e9))
    all_maxs = Vector((-1e9, -1e9, -1e9))

    for row in manifest["buildings"]:
        bid = row["id"]
        verts, faces, is_skirt, bounds, base_z = build_building_geometry(row, cx, cy, cz, specs[bid].get("marine", False))
        mesh = bpy.data.meshes.new(bid)
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(bid, mesh)
        bpy.context.collection.objects.link(obj)

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        bvhs[bid] = BVHTree.FromBMesh(bm)
        bm.free()

        b_entries.append((bid, obj, is_skirt, bounds))
        all_mins.x = min(all_mins.x, bounds[0]); all_mins.y = min(all_mins.y, bounds[2]); all_mins.z = min(all_mins.z, bounds[4])
        all_maxs.x = max(all_maxs.x, bounds[1]); all_maxs.y = max(all_maxs.y, bounds[3]); all_maxs.z = max(all_maxs.z, bounds[5])

    # Second pass: semantic face classification & UV projection (Layer 1)
    building_panels = {}
    for bid, obj, is_skirt, bounds in b_entries:
        other_bvhs = [bvh for obid, bvh in bvhs.items() if obid != bid]
        stats, facade_panels, roof_center, ad_panels = classify_and_uv_building(
            obj, is_skirt, bounds, layout["buildings"][bid], layout["rects"], other_bvhs, self_bvh=bvhs[bid]
        )
        building_panels[bid] = {"bounds": bounds, "facade_panels": facade_panels, "roof_center": roof_center, "ad_panels": ad_panels}
        print(f"UV_APPLIED {bid}: {stats}", flush=True)

    # Layer 2: Lightweight 3D facade relief (HK neon signs, street plates, awnings, window hoods, AC units, roof tanks)
    relief_objs, sign_bsdfs = add_facade_relief_for_block(
        args.block, building_panels, specs, bvhs, ROOT / "assets/city/facades"
    )

    # Layer 3: Missing / Under-Construction HK bamboo-scaffolding buildings
    const_objs, scaff_bsdf = add_construction_sites_for_block(
        args.block, manifest, ROOT / "assets/city/facades"
    )

    # Clean street ground plane
    bpy.ops.mesh.primitive_plane_add(size=500, location=((all_mins.x + all_maxs.x) * 0.5, (all_mins.y + all_maxs.y) * 0.5, -0.05))
    ground_obj = bpy.context.active_object
    ground_obj.name = "GroundPlane"
    gmat = bpy.data.materials.new("GroundPlane")
    gmat.use_nodes = True
    gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
    gbsdf.inputs["Base Color"].default_value = (0.16, 0.17, 0.18, 1.0)
    gbsdf.inputs["Roughness"].default_value = 0.92
    ground_obj.data.materials.append(gmat)

    day_world = build_day_world()
    night_world = build_night_world()
    scene.world = day_world
    glare_node = setup_night_bloom_compositor(scene)

    sun_main = add_sun("SunMain", 2.8, (52, 0, -130), color=(1.0, 0.96, 0.90))
    sun_fill = add_sun("SunFill", 0.55, (60, 0, 50), color=(0.82, 0.90, 1.0))

    if camera_path.exists():
        cameras = json.loads(camera_path.read_text())
    else:
        # Survey-only previews work offline without reference photography.
        mid = (all_mins + all_maxs) * .5
        span = max(all_maxs - all_mins)
        cameras = {
            name: {"pos": list(mid + Vector(offset)*span), "target": list(mid), "lens": 32.0}
            for name, offset in [("oblique_sw", (-1,-1,.54)), ("oblique_ne", (1,1,.54))]
        }
    if all_maxs.z - all_mins.z > 150:
        mid = (all_mins + all_maxs) * .5
        span = all_maxs.z - all_mins.z
        for name, offset in [("skyline_sw", (-1.2,-1.6,.14)), ("skyline_ne", (1.2,1.6,.14))]:
            cameras[name] = {"pos": list(mid + Vector(offset)*span), "target": list(mid), "lens": 34.0}
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.clip_start = 0.2
    cam_data.clip_end = 2000.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    if args.all_stages:
        # Stage 1: Layer 1 only (Vivid HK shopfronts + PBR materials + normal map)
        set_objs_visible(relief_objs, False)
        set_objs_visible(const_objs, False)
        render_stage_views(scene, cam_obj, cam_data, cameras, review_dir / "stages/layer1", day_world, night_world, sun_main, sun_fill, bsdf, sign_bsdfs, glare_node, scaff_bsdf)
        print("STAGE_DONE layer1", flush=True)

        # Stage 2: Layer 1 + 2 (+ HK 3D neon signs, street plates, awnings, facade relief)
        set_objs_visible(relief_objs, True)
        set_objs_visible(const_objs, False)
        render_stage_views(scene, cam_obj, cam_data, cameras, review_dir / "stages/layer12", day_world, night_world, sun_main, sun_fill, bsdf, sign_bsdfs, glare_node, scaff_bsdf)
        print("STAGE_DONE layer12", flush=True)

        # Stage 3: Layer 1 + 2 + 3 (+ HK under-construction bamboo-scaffolding site)
        set_objs_visible(relief_objs, True)
        set_objs_visible(const_objs, True)
        render_stage_views(scene, cam_obj, cam_data, cameras, review_dir / "stages/layer123", day_world, night_world, sun_main, sun_fill, bsdf, sign_bsdfs, glare_node, scaff_bsdf)
        print("STAGE_DONE layer123", flush=True)
    else:
        set_objs_visible(relief_objs, True)
        set_objs_visible(const_objs, True)
        render_stage_views(scene, cam_obj, cam_data, cameras, review_dir, day_world, night_world, sun_main, sun_fill, bsdf, sign_bsdfs, glare_node, scaff_bsdf)

    # Save full interactive preview .blend (with all layers visible in daytime state)
    set_objs_visible(relief_objs, True)
    set_objs_visible(const_objs, True)
    scene.world = day_world
    if glare_node is not None:
        glare_node.inputs["Strength"].default_value = 0.0
    if scaff_bsdf is not None:
        scaff_bsdf.inputs["Emission Strength"].default_value = 0.0
    bsdf.inputs["Emission Strength"].default_value = 0.03
    for sb in sign_bsdfs:
        if sb is not None:
            sb.inputs["Emission Strength"].default_value = 0.35
    blend_path = review_dir / f"{args.block}_preview.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print("SAVED_BLEND", blend_path.relative_to(ROOT), flush=True)
    print("PREVIEW_COMPLETE", args.block, flush=True)


if __name__ == "__main__":
    main()
