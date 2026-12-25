"""Category 5 (Open-Top Sightseeing: o1-o3) and Category 6 (School Bus: s1-s3) 3D mock builders.

Ownership:
  - o1: HK Half-Open Sightseeing Bus (HarbourView)
        Refs: opentop_h1_rickshaw_2018.jpg, opentop_hk1_2026.jpg
  - o2: HK Full Open-Top Roofless Panoramic Tourer (SkyDeck)
        Ref: opentop_citybus_221.jpg
  - o3: Imaginative HK x SF Harbour Pagoda Lantern Trolley-Bus (Pavilion)
        Context ref: opentop_vintage_22.jpg
  - s1: HK 13-Seat Yellow+Purple Nanny Van 保姆車
        Refs: school_nanny_van.jpg, school_minibus_yellow.jpg
  - s2: HK High-Deck 60-Seat School Tour Coach (HarbourSun)
        Ref: school_coach_2024.jpg
  - s3: World Classic American Long-Nose Yellow School Bus
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from geom import (
    DECALS,
    HullProfile,
    VehicleBuilder,
    add_open_top_seats,
    add_perimeter_railing,
    make_decal_mat,
    make_mat,
)
from builders_deckers import _arch_eyebrow, _prism_yz


# ---------------------------------------------------------------------------
# Local Helpers (low-poly custom sculpted surfaces & translucent acrylic)
# ---------------------------------------------------------------------------
def _make_acrylic_mat(name, hexcol="#68a8c0", alpha=0.44, night_emit=0.22):
    """Tinted translucent acrylic deflector glass for Blender EEVEE & solid tint in WebGL."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes.get("Principled BSDF")
    from geom import NIGHT_EMISSIVES, srgb_to_lin
    rgba = srgb_to_lin(hexcol)
    bs.inputs["Base Color"].default_value = rgba
    bs.inputs["Roughness"].default_value = 0.05
    bs.inputs["Metallic"].default_value = 0.14
    bs.inputs["Alpha"].default_value = alpha
    cw = bs.inputs.get("Coat Weight")
    if cw:
        cw.default_value = 1.0
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    if hasattr(m, "use_transparent_shadow"):
        m.use_transparent_shadow = True
    ec = srgb_to_lin("#9ad4e8")
    bs.inputs["Emission Color"].default_value = ec
    bs.inputs["Emission Strength"].default_value = 0.0
    NIGHT_EMISSIVES.append((m, 0.0, night_emit, ec))
    m["web_hex"] = "#3b667a"
    m["web_emit"] = 0
    m["web_skip"] = 0
    return m


def _add_thick_quad_strip(vb, mat, outer_pts, inner_pts, name="ThickStrip"):
    """Create a closed solid ribbon/shell between matched (bottom, top) vertex pairs.

    outer_pts / inner_pts: lists of (Vector_bot, Vector_top) along the strip length.
    """
    bm = bmesh.new()
    rings = []
    for (ob, ot), (ib, it) in zip(outer_pts, inner_pts):
        rings.append([bm.verts.new(ob), bm.verts.new(ot), bm.verts.new(it), bm.verts.new(ib)])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new(name, me), mat)


def _add_solid_wall_shell(vb, outer_m, cap_m, x_outer, x_inner, y_rear, y_front, z_bot, z_top, wrap_rear=True, wrap_front=False, name="ModestyWall"):
    """Build thick hollow upper-deck modesty walls so aerial/3-4 views show real wall depth."""
    thick = x_outer - x_inner
    h = z_top - z_bot
    cz = (z_bot + z_top) * 0.5
    span = y_front - y_rear
    cy = (y_rear + y_front) * 0.5
    for s in (-1, 1):
        cx = s * (x_outer + x_inner) * 0.5
        vb.box(outer_m, cx, cy, cz, thick, span, h, bevel=0.014, name=f"{name}_Side")
        vb.box(cap_m, cx, cy, z_top + 0.014, thick + 0.020, span + 0.01, 0.032, bevel=0.008, name=f"{name}_Cap")
    if wrap_rear:
        vb.box(outer_m, 0.0, y_rear + thick * 0.5, cz, x_outer * 2.0, thick, h, bevel=0.014, name=f"{name}_Rear")
        vb.box(cap_m, 0.0, y_rear + thick * 0.5, z_top + 0.014, x_outer * 2.0 + 0.015, thick + 0.020, 0.032, bevel=0.008, name=f"{name}_RearCap")
    if wrap_front:
        vb.box(outer_m, 0.0, y_front - thick * 0.5, cz, x_outer * 2.0, thick, h, bevel=0.014, name=f"{name}_Front")
        vb.box(cap_m, 0.0, y_front - thick * 0.5, z_top + 0.014, x_outer * 2.0 + 0.015, thick + 0.020, 0.032, bevel=0.008, name=f"{name}_FrontCap")


def _add_pagoda_tier(vb, top_m, rim_m, half_x_inner, half_x_outer, y_inner, y_outer,
                     z_ridge, z_eave, corner_lift=0.14, thick=0.055, ny=8, name="PagodaEave"):
    """Build a sculpted flared pagoda roof tier with upturned corner eaves and hip ridges."""
    def tier_z(x, y):
        tx = min(1.0, abs(x) / max(1e-4, half_x_outer))
        ty = min(1.0, abs(y) / max(1e-4, y_outer))
        # Flat central spine inside inner rectangle, concave slope outward to eaves
        sx = max(0.0, (abs(x) - half_x_inner) / max(1e-4, half_x_outer - half_x_inner))
        sy = max(0.0, (abs(y) - y_inner) / max(1e-4, y_outer - y_inner))
        slope = max(sx, sy)
        # Concave pagoda droop then upturned sweeping corner flare
        z = z_ridge - (z_ridge - z_eave) * (slope ** 0.72)
        corner_fac = (tx ** 2.2) * (ty ** 2.4)
        return z + corner_lift * corner_fac

    bm = bmesh.new()
    # Grid of vertices across roof footprint
    xs = [-half_x_outer, -half_x_inner, 0.0, half_x_inner, half_x_outer]
    ys = [-y_outer + (2.0 * y_outer) * i / ny for i in range(ny + 1)]
    top_grid = []
    bot_grid = []
    for y in ys:
        trow = []
        brow = []
        for x in xs:
            zt = tier_z(x, y)
            trow.append(bm.verts.new((x, y, zt)))
            brow.append(bm.verts.new((x, y, zt - thick)))
        top_grid.append(trow)
        bot_grid.append(brow)

    nx = len(xs) - 1
    for i in range(ny):
        for j in range(nx):
            bm.faces.new((top_grid[i][j], top_grid[i][j + 1], top_grid[i + 1][j + 1], top_grid[i + 1][j]))
            bm.faces.new((bot_grid[i][j], bot_grid[i + 1][j], bot_grid[i + 1][j + 1], bot_grid[i][j + 1]))
    # Skirt fascia faces around perimeter
    for i in range(ny):
        bm.faces.new((bot_grid[i][0], top_grid[i][0], top_grid[i + 1][0], bot_grid[i + 1][0]))
        bm.faces.new((bot_grid[i][nx], bot_grid[i + 1][nx], top_grid[i + 1][nx], top_grid[i][nx]))
    for j in range(nx):
        bm.faces.new((bot_grid[0][j], bot_grid[0][j + 1], top_grid[0][j + 1], top_grid[0][j]))
        bm.faces.new((bot_grid[ny][j], top_grid[ny][j], top_grid[ny][j + 1], bot_grid[ny][j + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new(name, me), top_m, smooth=False)

    # Under-fascia lacquer ribs flanking outer side eaves
    for s in (-1, 1):
        for i in range(ny):
            y0, y1 = ys[i], ys[i + 1]
            p0 = (s * half_x_outer, y0, tier_z(half_x_outer, y0) - thick * 0.6)
            p1 = (s * half_x_outer, y1, tier_z(half_x_outer, y1) - thick * 0.6)
            vb.rod(rim_m, p0, p1, 0.042, name=f"{name}_Trim")
        # Tile ridge ribs running down both side slopes
        for y_rib in ys[1:-1]:
            if abs(y_rib) < y_outer - 0.15:
                vb.rod(
                    rim_m,
                    (s * half_x_inner, y_rib, tier_z(half_x_inner, y_rib) + 0.012),
                    (s * half_x_outer, y_rib, tier_z(half_x_outer, y_rib) + 0.012),
                    0.022,
                    name=f"{name}_Rib",
                )
    # Front/rear swept end fascia
    for sy in (-1, 1):
        yy = sy * y_outer
        for j in range(nx):
            x0, x1 = xs[j], xs[j + 1]
            vb.rod(
                rim_m,
                (x0, yy, tier_z(x0, yy) - thick * 0.6),
                (x1, yy, tier_z(x1, yy) - thick * 0.6),
                0.044,
                name=f"{name}_EndTrim",
            )
    return tier_z(half_x_outer, y_outer)


def _add_lantern(vb, lantern_m, cap_m, brass_m, cx, cy, z_eave, z_globe, r=0.105):
    """Add a low-poly glowing oblate festival lantern suspended under an eave."""
    vb.rod(brass_m, (cx, cy, z_eave), (cx, cy, z_globe + r * 1.15), 0.014, name="LanternWire")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=r)
    bmesh.ops.scale(bm, vec=(0.94, 0.94, 1.12), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(cx, cy, z_globe), verts=bm.verts)
    me = bpy.data.meshes.new("LanternGlobe")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("LanternGlobe", me), lantern_m, smooth=True)
    # Small flat cap discs oriented along Z using thin boxes/cones
    bm2 = bmesh.new()
    bmesh.ops.create_cone(bm2, cap_ends=True, cap_tris=False, segments=6, radius1=r * 0.48, radius2=r * 0.48, depth=0.028)
    bmesh.ops.translate(bm2, vec=(cx, cy, z_globe + r * 1.10), verts=bm2.verts)
    me2 = bpy.data.meshes.new("LanternCapTop")
    bm2.to_mesh(me2)
    bm2.free()
    vb._link(bpy.data.objects.new("LanternCapTop", me2), cap_m)

    bm3 = bmesh.new()
    bmesh.ops.create_cone(bm3, cap_ends=True, cap_tris=False, segments=6, radius1=r * 0.44, radius2=r * 0.44, depth=0.026)
    bmesh.ops.translate(bm3, vec=(cx, cy, z_globe - r * 1.08), verts=bm3.verts)
    me3 = bpy.data.meshes.new("LanternCapBot")
    bm3.to_mesh(me3)
    bm3.free()
    vb._link(bpy.data.objects.new("LanternCapBot", me3), cap_m)

    vb.rod(cap_m, (cx, cy, z_globe - r * 1.10), (cx, cy, z_globe - r * 1.10 - 0.11), 0.018, name="LanternTassel")


def _add_lower_decker_doors(vb, mats, hw, y_list, z_bot, z_top, door_w):
    """Build dual-leaf low-floor glazed nearside bus doors with yellow safety grab bars."""
    door_h = z_top - z_bot
    door_cz = (z_bot + z_top) * 0.5
    leaf_w = (door_w - 0.16) * 0.5
    leaf_off = leaf_w * 0.5 + 0.025
    for dy in y_list:
        vb.box(mats["trim"], -hw - 0.008, dy, door_cz, 0.036, door_w, door_h, bevel=0.010, name="DoorFrame")
        for s_leaf in (-1, 1):
            vb.box(mats["glass"], -hw - 0.022, dy + s_leaf * leaf_off, door_cz + 0.02, 0.018, leaf_w, door_h - 0.14, bevel=0.006, name="DoorGlass")
            vb.box(mats["rail_yellow"], -hw - 0.033, dy + s_leaf * leaf_off, door_cz + 0.04, 0.016, leaf_w - 0.06, 0.046, name="DoorRail")


# ---------------------------------------------------------------------------
# Category 5: Open-Top Sightseeing Buses (o1, o2, o3)
# ---------------------------------------------------------------------------
def _build_o1_harbourview(col, mats):
    """HK Modern Half-Open Sightseeing Bus (HarbourView).

    Refs:
      - docs/research/vehicles/opentop_h1_rickshaw_2018.jpg (3-axle, ~36% enclosed front pavilion,
        chrome railings over solid modesty walls, twin circular front lamps, folded canopy concept)
      - docs/research/vehicles/opentop_hk1_2026.jpg (modern red body, continuous black windscreen
        band with amber LED matrix, warm lit open-deck upper lip at night)
    Departure: folded canvas canopy bellows parked cleanly behind the front pavilion roof edge
    (per fleet brief) instead of above the rear bulkhead.
    """
    vb = VehicleBuilder(col)
    L, W, H = 12.00, 2.52, 4.26
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.34
    z_deck = 2.54
    z_mod_top = 3.22
    axles = [-3.92, -2.52, 3.56]
    r_wheel = 0.50

    body_m = make_mat("O1_Crimson", "#941624", rough=0.22, coat=0.88)
    skirt_m = make_mat("O1_DeepCrimson", "#6c0e19", rough=0.26, coat=0.82)
    gold_m = make_mat("O1_Gold", "#d8ae4a", rough=0.24, metal=0.52, coat=0.76)
    cream_m = make_mat("O1_Cream", "#f2ebd6", rough=0.26, coat=0.72)
    visor_m = make_mat("O1_Visor", "#16181f", rough=0.16, coat=0.90)
    floor_m = make_mat("O1_DeckFloor", "#2f3238", rough=0.78, metal=0.04)
    canopy_m = make_mat("O1_Canvas", "#dfd4b4", rough=0.82, metal=0.0)
    canopy_rib_m = make_mat("O1_CanopyRib", "#6c1422", rough=0.52, metal=0.12)
    lip_glow_m = make_mat("O1_LipGlow", "#ffd072", rough=0.22, emit_day=0.15, emit_night=2.2, emit_hex="#ffba42")
    seat_cush_m = make_mat("O1_SeatCush", "#efe4c6", rough=0.56, metal=0.0)
    seat_back_m = make_mat("O1_SeatBack", "#8a1624", rough=0.46, metal=0.0)
    seat_frame_m = make_mat("O1_SeatFrame", "#c8a044", rough=0.30, metal=0.55)

    led_m = make_decal_mat("O1_LED", DECALS / "led_o1.png", emit_day=0.90, emit_night=3.6, fallback_hex="#181818")
    emb_m = make_decal_mat("O1_Emblem", DECALS / "emblem_o1.png", rough=0.24, fallback_hex="#941624", alpha=True)
    pf_m = make_decal_mat("O1_PF", DECALS / "plate_o1_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("O1_PR", DECALS / "plate_o1_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    hw_front = hw * 0.945
    hw_rear = hw * 0.96
    y_st_r = -hl + 0.22
    y_st_f = hl - 0.16

    # 1. Full Enclosed Lower Deck Hull (z0 -> z_deck)
    lower_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.93, z0 + 0.06), (hw_rear, z0 + 0.34), (hw_rear, z_deck), (0.0, z_deck)]),
        (y_st_r, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_deck), (0.0, z_deck)]),
        (y_st_f, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_deck), (0.0, z_deck)]),
        (hl - 0.05, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.98, z0 + 0.34), (hw * 0.97, z_deck), (0.0, z_deck)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.91, z0 + 0.08), (hw_front, z0 + 0.36), (hw_front, z_deck), (0.0, z_deck)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(body_m, lower_stations, bevel=0.030, name="O1_LowerHull")

    # Skirt & gold/ivory belt stripes
    vb.conformal_wrap(skirt_m, lower_prof, -hl, hl, z0, z0 + 0.40, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="O1_Skirt")
    vb.conformal_wrap(gold_m, lower_prof, -hl, hl, 2.26, 2.38, x_off=0.007, wrap_front=False, wrap_rear=True, bevel=0.003, name="O1_GoldBelt")
    vb.conformal_wrap(cream_m, lower_prof, -hl, hl, 2.39, 2.48, x_off=0.007, wrap_front=False, wrap_rear=True, bevel=0.003, name="O1_CreamBelt")

    # Non-slip open deck floorplate
    vb.box(floor_m, 0.0, -0.05, z_deck + 0.012, W - 0.22, L - 0.42, 0.03, name="O1_Floor")

    # Lower panoramic windows (8 bays)
    n_win = 8
    y_win_r = y_st_r + 0.06
    y_win_f = y_st_f - 0.02
    bay_ys = [y_win_r + (y_win_f - y_win_r) * i / n_win for i in range(n_win + 1)]
    fd_idx, md_idx = n_win - 1, 4
    fd_y0, fd_y1 = bay_ys[fd_idx] + 0.04, bay_ys[fd_idx + 1] - 0.04
    md_y0, md_y1 = bay_ys[md_idx] + 0.04, bay_ys[md_idx + 1] - 0.04
    front_door_y = (fd_y0 + fd_y1) * 0.5
    mid_door_y = (md_y0 + md_y1) * 0.5
    z_lo_bot, z_lo_top = 1.12, 2.18

    for s in (-1, 1):
        if s > 0:
            vb.conformal_side_strip(mats["glass"], lower_prof, s, y_win_r, y_win_f, z_lo_bot, z_lo_top, x_off=0.011, name="O1_LoGlassOS")
            for i in range(n_win + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(mats["trim"], lower_prof, s, wy - 0.034, wy + 0.034, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="O1_LoMulOS")
        else:
            for seg_a, seg_b in ((0, md_idx), (md_idx + 1, fd_idx)):
                vb.conformal_side_strip(mats["glass"], lower_prof, s, bay_ys[seg_a], bay_ys[seg_b], z_lo_bot, z_lo_top, x_off=0.011, name="O1_LoGlassNS")
                for i in range(seg_a, seg_b + 1):
                    wy = bay_ys[i]
                    vb.conformal_side_strip(mats["trim"], lower_prof, s, wy - 0.034, wy + 0.034, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="O1_LoMulNS")
    _add_lower_decker_doors(vb, mats, hw, (front_door_y, mid_door_y), z0 + 0.04, z_lo_top, fd_y1 - fd_y0)

    # 2. Front ~36% Enclosed Glazed Pavilion (y in [hl - 4.4, hl - 0.16] -> [1.60, 5.84])
    y_pav_r = hl - 4.40
    y_pav_f = hl - 0.16
    z_pav_sill = 3.06
    z_pav_top = 3.96
    pav_len = y_pav_f - y_pav_r
    pav_cy = (y_pav_r + y_pav_f) * 0.5

    # Side modesty aprons of pavilion (matching open deck walls seamlessly)
    _add_solid_wall_shell(vb, body_m, gold_m, hw, hw - 0.11, y_pav_r, y_pav_f, z_deck, z_pav_sill, wrap_rear=False, wrap_front=True, name="O1_PavApron")
    for s in (-1, 1):
        # Continuous glazed side band (3 bays) with slim dark mullions
        vb.box(mats["glass"], s * (hw - 0.045), pav_cy, (z_pav_sill + z_pav_top) * 0.5, 0.032, pav_len - 0.14, z_pav_top - z_pav_sill, name="O1_PavGlass")
        for k in range(4):
            py = y_pav_r + 0.08 + (pav_len - 0.16) * k / 3.0
            vb.box(mats["trim"], s * (hw - 0.025), py, (z_pav_sill + z_pav_top) * 0.5, 0.048, 0.068, z_pav_top - z_pav_sill + 0.02, name="O1_PavMul")
        # Slim crimson rear corner pillar & front A-pillar
        vb.box(body_m, s * (hw - 0.055), y_pav_r + 0.06, (z_deck + z_pav_top) * 0.5, 0.11, 0.13, z_pav_top - z_deck, bevel=0.012, name="O1_PavRearPost")
        vb.rod(body_m, (s * hw_front * 0.94, hl - 0.04, z_deck), (s * hw_front * 0.91, y_pav_f - 0.02, z_pav_top), 0.105, name="O1_PavAPillar")
        # Dark horizontal transom bar
        vb.box(mats["trim"], s * (hw - 0.025), pav_cy, z_pav_sill + 0.62, 0.042, pav_len - 0.10, 0.028, name="O1_PavTransom")
        # Cream & gold stripe along pavilion lower apron
        vb.box(gold_m, s * (hw + 0.008), pav_cy, 2.84, 0.016, pav_len, 0.075, name="O1_PavGold")
        vb.box(cream_m, s * (hw + 0.008), pav_cy, 2.95, 0.016, pav_len, 0.095, name="O1_PavCream")

    # Open portal arch framing inside rear edge of pavilion (so rear 3/4 sees roof overhang & interior seats!)
    vb.box(body_m, 0.0, y_pav_r + 0.06, z_pav_top - 0.04, W - 0.08, 0.12, 0.14, bevel=0.014, name="O1_PavRearBeam")
    vb.box(lip_glow_m, 0.0, y_pav_r + 0.14, z_pav_top - 0.08, W - 0.36, 0.05, 0.032, name="O1_PavNightStrip")
    # 2 interior tourist rows inside the open-backed front pavilion (visible from rear 3/4!)
    add_open_top_seats(vb, seat_cush_m, seat_back_m, seat_frame_m, y_pav_r + 0.55, y_pav_f - 0.65, 2, z_deck + 0.02, hw - 0.16)
    # Visible yellow interior grab rails peeking at the portal entrance
    for s in (-1, 1):
        vb.rod(mats["rail_yellow"], (s * 0.48, y_pav_r + 0.22, z_deck + 0.02), (s * 0.48, y_pav_r + 0.22, z_pav_top - 0.10), 0.034, name="O1_PortalRail")

    # Crimson/ivory-cream pavilion roof cap (peaking at exact H = 4.26!)
    vb.box(body_m, 0.0, pav_cy + 0.06, 4.04, W - 0.04, pav_len + 0.20, 0.18, bevel=0.038, name="O1_PavRoofBase")
    vb.box(cream_m, 0.0, pav_cy + 0.04, 4.195, W - 0.28, pav_len + 0.02, 0.13, bevel=0.045, name="O1_PavRoofCap")
    for s in (-1, 1):
        vb.box(gold_m, s * (hw + 0.002), pav_cy + 0.06, 3.96, 0.024, pav_len + 0.16, 0.042, name="O1_PavRoofGold")

    # Front black visor split cleanly into vertical lower frame + raked upper frame so O1_UpperWS is never occluded
    visor_w = hw_front * 1.88
    vb.box(visor_m, 0.0, hl - 0.01, (z_lo_bot + 2.86) * 0.5, visor_w, 0.048, 2.86 - z_lo_bot + 0.04, bevel=0.018, name="O1_LowerVisorFrame")
    vb.box(mats["glass_dark"], 0.0, hl + 0.014, (z_lo_bot + z_lo_top) * 0.5, visor_w - 0.10, 0.026, z_lo_top - z_lo_bot - 0.02, bevel=0.008, name="O1_LowerWS")
    up_bl = Vector((hw_front * 0.93, hl - 0.01, 2.84))
    up_br = Vector((-hw_front * 0.93, hl - 0.01, 2.84))
    up_tr = Vector((-hw_front * 0.90, y_pav_f + 0.01, z_pav_top + 0.02))
    up_tl = Vector((hw_front * 0.90, y_pav_f + 0.01, z_pav_top + 0.02))
    vb.surface_panel(visor_m, up_bl, up_br, up_tr, up_tl, proud=0.004, thickness=0.024, bevel=0.006, name="O1_UpperVisorFrame")
    vb.face_inset_panel(mats["glass"], up_bl, up_br, up_tr, up_tl, 0.03, 0.97, 0.03, 0.96, proud=0.022, thickness=0.020, bevel=0.005, name="O1_UpperWS")
    # Front LED display (aspect 1024/224 = 4.571 -> 1.88 x 0.411)
    vb.decal(led_m, (0.0, hl + 0.028, 2.52), "+Y", 1.88, 0.411, name="O1_FrontLED")
    # Side LED on bay 6 nearside
    side_led_y = (bay_ys[5] + bay_ys[6]) * 0.5
    vb.box(mats["trim"], -hw - 0.008, side_led_y, 2.40, 0.022, 1.18, 0.30, bevel=0.005, name="O1_SideLEDFrame")
    vb.decal(led_m, (-hw - 0.022, side_led_y, 2.40), "-X", 1.12, 0.245, name="O1_SideLED")

    # 3. Open Rear ~64% Deck (y in [-hl + 0.22, hl - 4.4] -> [-5.78, 1.60])
    y_open_r = -hl + 0.22
    _add_solid_wall_shell(vb, body_m, gold_m, hw, hw - 0.11, y_open_r, y_pav_r, z_deck, z_mod_top, wrap_rear=True, wrap_front=False, name="O1_OpenWall")
    # Ivory/gold pinstripe along lower lip of open-deck modesty wall + warm night accent light strips
    open_len = y_pav_r - y_open_r
    open_cy = (y_open_r + y_pav_r) * 0.5
    for s in (-1, 1):
        vb.box(gold_m, s * (hw + 0.008), open_cy, 2.58, 0.016, open_len, 0.055, name="O1_OpenGold")
        vb.box(lip_glow_m, s * (hw + 0.012), open_cy, z_mod_top - 0.02, 0.024, open_len - 0.08, 0.036, name="O1_LipGlow")
        vb.box(lip_glow_m, s * (hw - 0.118), open_cy, z_mod_top - 0.02, 0.020, open_len - 0.14, 0.032, name="O1_LipGlowIn")
    vb.box(gold_m, 0.0, y_open_r - 0.008, 2.58, W - 0.04, 0.016, 0.055, name="O1_RearOpenGold")
    vb.box(lip_glow_m, 0.0, y_open_r - 0.012, z_mod_top - 0.02, W - 0.18, 0.024, 0.036, name="O1_RearLipGlow")

    # Tubular perimeter railings (chrome main bars + subtle gold corner accents)
    add_perimeter_railing(vb, mats["chrome"], hw - 0.055, y_open_r + 0.05, y_pav_r - 0.02, z_mod_top + 0.02,
                          rail_h=0.34, post_step=1.22, wrap_rear=True, wrap_front=False)
    for s in (-1, 1):
        vb.rod(gold_m, (s * (hw - 0.055), y_open_r + 0.05, z_mod_top + 0.36), (s * (hw - 0.055), y_pav_r - 0.02, z_mod_top + 0.36), 0.038, name="O1_GoldTopRail")

    # 7 rows of tourist seats on the open upper deck
    add_open_top_seats(vb, seat_cush_m, seat_back_m, seat_frame_m, y_open_r + 0.36, y_pav_r - 0.38, 7, z_deck + 0.02, hw - 0.16)

    # Folded canvas rain canopy bellows parked neatly at the rear edge of the front pavilion roof
    for k in range(6):
        by = y_pav_r - 0.04 - k * 0.095
        bz = 4.02 + (0.045 if k % 2 == 0 else -0.025)
        vb.box(canopy_m, 0.0, by, bz, W - 0.24, 0.088, 0.28, bevel=0.012, segs=1, name="O1_CanopyPleat")
        vb.box(canopy_rib_m, 0.0, by - 0.044, bz + 0.02, W - 0.20, 0.026, 0.30, name="O1_CanopyRib")
    for s in (-1, 1):
        vb.box(mats["brass"], s * (hw - 0.08), y_pav_r - 0.28, 3.86, 0.05, 0.60, 0.09, name="O1_CanopyBracket")

    # 4. Front & Rear Hardware, Lamps, Emblems & Plates
    fb_w, rb_w = hw_front * 2.02, hw_rear * 2.02
    vb.box(mats["bumper_dark"], 0.0, hl + 0.045, z0 + 0.16, fb_w, 0.12, 0.24, bevel=0.030, name="O1_FrontBumper")
    vb.box(mats["bumper_dark"], 0.0, -hl - 0.040, z0 + 0.16, rb_w, 0.12, 0.24, bevel=0.030, name="O1_RearBumper")
    z_hl = z0 + 0.54
    for s in (-1, 1):
        hx = s * hw_front * 0.74
        vb.box(visor_m, hx, hl + 0.006, z_hl, 0.38, 0.045, 0.20, bevel=0.016, name="O1_LampPod")
        vb.box(mats["head_led"], hx - s * 0.04, hl + 0.030, z_hl, 0.22, 0.022, 0.12, bevel=0.010, name="O1_Head")
        vb.box(mats["amber"], hx + s * 0.125, hl + 0.030, z_hl, 0.085, 0.022, 0.12, bevel=0.008, name="O1_Ind")

    # Emblems (aspect 768/224 = 3.429) & Plates (aspect 512/160 = 3.200)
    vb.decal(emb_m, (0.0, hl + 0.018, z_hl), "+Y", 1.02, 0.297, name="O1_FrontEmblem")
    vb.decal(emb_m, (-hw - 0.016, -2.0, 2.90), "-X", 1.56, 0.455, name="O1_SideEmblemL")
    vb.decal(emb_m, (hw + 0.016, -1.6, 2.90), "+X", 1.56, 0.455, name="O1_SideEmblemR")
    vb.decal(emb_m, (0.0, -hl - 0.016, 2.02), "-Y", 1.32, 0.385, name="O1_RearEmblem")
    vb.decal(pf_m, (0.0, hl + 0.110, z0 + 0.16), "+Y", 0.54, 0.169, name="O1_FrontPlate")
    vb.decal(pr_m, (0.0, -hl - 0.105, z0 + 0.16), "-Y", 0.54, 0.169, name="O1_RearPlate")

    # Rear engine louvers, tail clusters, high brake bar & rear LED
    z_rbot, z_rtop = 0.82, 1.56
    z_rmid = (z_rbot + z_rtop) * 0.5
    for k in range(6):
        lz = z_rbot + 0.04 + (z_rtop - z_rbot - 0.08) * k / 5
        vb.box(mats["grille"], 0.0, -hl - 0.008, lz, hw_rear * 1.24, 0.028, 0.048, name="O1_RearLouver")
    for s in (-1, 1):
        tx = s * hw_rear * 0.80
        vb.box(mats["trim"], tx, -hl - 0.008, z_rmid, 0.18, 0.036, z_rtop - z_rbot, bevel=0.012, name="O1_TailCluster")
        vb.box(mats["tail"], tx, -hl - 0.026, z_rtop - 0.15, 0.12, 0.020, 0.22, bevel=0.008, name="O1_TailRed")
        vb.box(mats["amber"], tx, -hl - 0.026, z_rmid - 0.05, 0.12, 0.020, 0.15, bevel=0.008, name="O1_TailAmber")
        vb.box(mats["white_lamp"], tx, -hl - 0.026, z_rbot + 0.11, 0.12, 0.020, 0.11, bevel=0.008, name="O1_TailRev")
        vb.box(mats["tail"], tx, -hl - 0.014, 2.66, 0.16, 0.026, 0.065, bevel=0.008, name="O1_HighBrake")
    vb.decal(led_m, (0.0, -hl - 0.020, 2.66), "-Y", 1.12, 0.245, name="O1_RearLED")

    # Wipers & cantilevered mirrors
    for wx in (-0.42, 0.42):
        vb.rod(mats["trim"], (wx, hl + 0.034, z_lo_bot + 0.08), (wx - 0.22, hl + 0.034, z_lo_bot + 0.68), 0.026, name="O1_Wiper")
    for s in (-1, 1):
        arm_z = 2.48 if s < 0 else 2.26
        vb.rod(mats["trim"], (s * hw_front * 0.97, hl - 0.06, arm_z), (s * (hw + 0.22), hl + 0.18, arm_z - 0.04), 0.038, name="O1_MirrorArm")
        vb.box(mats["trim"], s * (hw + 0.24), hl + 0.18, arm_z - 0.22, 0.095, 0.18, 0.44, bevel=0.020, name="O1_Mirror")

    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.04, W * 0.82, L - 0.65, 0.18, name="O1_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, 0.30, spoke_count=6, rim_mat=mats["alloy"])

    return vb.join_all("Mock_O1"), (L, W, H)


def _build_o2_skydeck(col, mats):
    """HK Full Open-Top Roofless Panoramic Tourer (SkyDeck).

    Ref: docs/research/vehicles/opentop_citybus_221.jpg (completely roofless open upper deck
    behind front twin-pane wind deflector, enclosed lower panoramic saloon, 3-axle HK footprint).
    Departure: sculpted deep burgundy + champagne-gold tourer with curved tinted acrylic wind
    deflector + swept side wind-wings, twin-bar chrome rails, 10 navy/gold seat rows, and visible
    yellow-railed internal stairwell surround box on right-mid floor.
    """
    vb = VehicleBuilder(col)
    L, W, H = 11.50, 2.52, 4.18
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.34
    z_deck = 2.52
    z_mod_top = 3.16
    axles = [-3.72, -2.36, 3.36]
    r_wheel = 0.50

    body_m = make_mat("O2_Burgundy", "#5c1426", rough=0.22, coat=0.88)
    gold_m = make_mat("O2_Gold", "#d8b468", rough=0.24, metal=0.58, coat=0.78)
    cream_m = make_mat("O2_Cream", "#f2ecde", rough=0.26, coat=0.74)
    visor_m = make_mat("O2_Visor", "#14161c", rough=0.16, coat=0.90)
    floor_m = make_mat("O2_Floor", "#2d3138", rough=0.78, metal=0.04)
    well_m = make_mat("O2_StairVoid", "#111318", rough=0.92, metal=0.0)
    seat_m = make_mat("O2_SeatNavy", "#1f3558", rough=0.52, metal=0.0)
    lip_glow_m = make_mat("O2_LipGlow", "#ffe0a0", rough=0.22, emit_day=0.12, emit_night=1.8, emit_hex="#ffcf70")
    acrylic_m = _make_acrylic_mat("O2_Acrylic", "#6cb0c8", alpha=0.45, night_emit=0.26)

    led_m = make_decal_mat("O2_LED", DECALS / "led_o2.png", emit_day=0.90, emit_night=3.6, fallback_hex="#181818")
    emb_m = make_decal_mat("O2_Emblem", DECALS / "emblem_o2.png", rough=0.24, fallback_hex="#5c1426", alpha=True)
    pf_m = make_decal_mat("O2_PF", DECALS / "plate_o2_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("O2_PR", DECALS / "plate_o2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    hw_front = hw * 0.945
    hw_rear = hw * 0.96
    y_st_r = -hl + 0.22
    y_st_f = hl - 0.16

    # 1. Full Enclosed Lower Deck Hull (z0 -> z_deck) — zero upper roof!
    lower_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.93, z0 + 0.06), (hw_rear, z0 + 0.34), (hw_rear, z_deck), (0.0, z_deck)]),
        (y_st_r, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_deck), (0.0, z_deck)]),
        (y_st_f, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, z_deck), (0.0, z_deck)]),
        (hl - 0.05, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.98, z0 + 0.34), (hw * 0.97, z_deck), (0.0, z_deck)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.91, z0 + 0.08), (hw_front, z0 + 0.36), (hw_front, z_deck), (0.0, z_deck)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(body_m, lower_stations, bevel=0.030, name="O2_LowerHull")

    # Gold skirt + cream lower accent ribbon + thin gold beltline
    vb.conformal_wrap(gold_m, lower_prof, -hl, hl, z0, z0 + 0.38, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="O2_GoldSkirt")
    vb.conformal_wrap(cream_m, lower_prof, -hl, hl, z0 + 0.39, z0 + 0.62, x_off=0.007, wrap_front=True, wrap_rear=True, bevel=0.004, name="O2_CreamAccent")
    vb.conformal_wrap(gold_m, lower_prof, -hl, hl, 2.28, 2.40, x_off=0.007, wrap_front=False, wrap_rear=True, bevel=0.003, name="O2_GoldBelt")

    vb.box(floor_m, 0.0, 0.0, z_deck + 0.012, W - 0.22, L - 0.42, 0.03, name="O2_DeckFloor")

    # Lower panoramic windows (7 bays) + nearside front/mid doors
    n_win = 7
    y_win_r = y_st_r + 0.06
    y_win_f = y_st_f - 0.02
    bay_ys = [y_win_r + (y_win_f - y_win_r) * i / n_win for i in range(n_win + 1)]
    fd_idx, md_idx = n_win - 1, 3
    fd_y0, fd_y1 = bay_ys[fd_idx] + 0.04, bay_ys[fd_idx + 1] - 0.04
    md_y0, md_y1 = bay_ys[md_idx] + 0.04, bay_ys[md_idx + 1] - 0.04
    front_door_y = (fd_y0 + fd_y1) * 0.5
    mid_door_y = (md_y0 + md_y1) * 0.5
    z_lo_bot, z_lo_top = 1.12, 2.18

    for s in (-1, 1):
        if s > 0:
            vb.conformal_side_strip(mats["glass"], lower_prof, s, y_win_r, y_win_f, z_lo_bot, z_lo_top, x_off=0.011, name="O2_LoGlassOS")
            for i in range(n_win + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(mats["trim"], lower_prof, s, wy - 0.034, wy + 0.034, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="O2_LoMulOS")
        else:
            for seg_a, seg_b in ((0, md_idx), (md_idx + 1, fd_idx)):
                vb.conformal_side_strip(mats["glass"], lower_prof, s, bay_ys[seg_a], bay_ys[seg_b], z_lo_bot, z_lo_top, x_off=0.011, name="O2_LoGlassNS")
                for i in range(seg_a, seg_b + 1):
                    wy = bay_ys[i]
                    vb.conformal_side_strip(mats["trim"], lower_prof, s, wy - 0.034, wy + 0.034, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="O2_LoMulNS")
    _add_lower_decker_doors(vb, mats, hw, (front_door_y, mid_door_y), z0 + 0.04, z_lo_top, fd_y1 - fd_y0)

    # 2. Completely Roofless Upper Deck Modesty Walls (z_deck -> z_mod_top)
    _add_solid_wall_shell(vb, body_m, cream_m, hw, hw - 0.11, y_st_r, y_st_f, z_deck, z_mod_top,
                          wrap_rear=True, wrap_front=True, name="O2_OpenWall")
    wall_len = y_st_f - y_st_r
    for s in (-1, 1):
        vb.box(gold_m, s * (hw + 0.008), 0.03, 2.56, 0.016, wall_len - 0.02, 0.055, name="O2_GoldModBand")
        vb.box(lip_glow_m, s * (hw - 0.116), 0.03, z_mod_top - 0.04, 0.018, wall_len - 0.24, 0.028, name="O2_LipGlowIn")
    vb.box(gold_m, 0.0, y_st_r - 0.008, 2.56, W - 0.04, 0.016, 0.055, name="O2_RearGoldMod")

    # 3. Sculpted Curved Tinted Acrylic Front Wind Deflector + Swept Side Wind-Wings (peaking at H = 4.18)
    n_arc = 8
    y_def_base = y_st_f - 0.08
    y_def_top = y_st_f - 0.66
    z_def_base = z_mod_top + 0.01
    z_def_top = H - 0.02
    arc_outer = []
    arc_inner = []
    for i in range(n_arc + 1):
        u = -1.0 + 2.0 * i / n_arc
        # Gentle aerodynamic curve wrapping forward at centerline
        xb = u * (hw - 0.05)
        xt = u * (hw - 0.12)
        yb = y_def_base - 0.18 * (u ** 2)
        yt = y_def_top - 0.22 * (u ** 2)
        zt = z_def_top - 0.07 * (u ** 2)
        pb = Vector((xb, yb, z_def_base))
        pt = Vector((xt, yt, zt))
        arc_outer.append((pb, pt))
        arc_inner.append((pb + Vector((0.0, -0.022, 0.0)), pt + Vector((0.0, -0.022, 0.0))))
    _add_thick_quad_strip(vb, acrylic_m, arc_outer, arc_inner, name="O2_FrontDeflector")

    # Chrome framing arch & 4 slim chrome A-frame posts across curved deflector
    for i in range(n_arc):
        vb.rod(mats["chrome"], arc_outer[i][1], arc_outer[i + 1][1], 0.032, name="O2_DefTopBar")
        vb.rod(mats["chrome"], arc_outer[i][0], arc_outer[i + 1][0], 0.028, name="O2_DefBotBar")
    for post_i in (0, 2, 6, 8):
        vb.rod(mats["chrome"], arc_outer[post_i][0], arc_outer[post_i][1], 0.038, name="O2_DefPost")

    # Swept side wind-wings trailing back from the deflector corners to join chrome rails at y_wing_r
    y_wing_r = 3.35
    for s in (-1, 1):
        w_outer = []
        w_inner = []
        n_ws = 5
        for k in range(n_ws + 1):
            t = k / n_ws
            wy = (y_def_base - 0.18) * (1.0 - t) + y_wing_r * t
            yt = (y_def_top - 0.22) * (1.0 - t) + y_wing_r * t
            zt = (z_def_top - 0.07) * (1.0 - t) + (z_mod_top + 0.36) * t
            xb = s * (hw - 0.05)
            xt = s * (hw - 0.12 + 0.065 * t)
            pb = Vector((xb, wy, z_def_base))
            pt = Vector((xt, yt, zt))
            w_outer.append((pb, pt))
            w_inner.append((pb + Vector((-s * 0.020, 0.0, 0.0)), pt + Vector((-s * 0.020, 0.0, 0.0))))
        _add_thick_quad_strip(vb, acrylic_m, w_outer, w_inner, name="O2_SideWing")
        for k in range(n_ws):
            vb.rod(mats["chrome"], w_outer[k][1], w_outer[k + 1][1], 0.030, name="O2_WingTopBar")
        vb.rod(mats["chrome"], w_outer[n_ws][0], w_outer[n_ws][1], 0.032, name="O2_WingEndPost")

    # 4. Twin-Bar Polished Chrome Perimeter Railings (meeting trailing side wind-wings cleanly)
    add_perimeter_railing(vb, mats["chrome"], hw - 0.055, y_st_r + 0.05, y_wing_r, z_mod_top + 0.02,
                          rail_h=0.34, post_step=1.22, wrap_rear=True, wrap_front=False)

    # 5. Visible Yellow-Railed Internal Stairwell Surround Box (right-mid floor x ~ 0.65, y ~ -0.4)
    st_x0, st_x1 = 0.24, 1.08
    st_y0, st_y1 = -1.00, 0.20
    st_cx = (st_x0 + st_x1) * 0.5
    st_cy = (st_y0 + st_y1) * 0.5
    vb.box(well_m, st_cx, st_cy, z_deck + 0.028, st_x1 - st_x0, st_y1 - st_y0, 0.03, name="O2_StairVoid")
    # 3 visible descending step treads at rear-opening edge
    for k in range(3):
        vb.box(mats["trim"], st_cx, st_y0 + 0.14 + k * 0.22, z_deck + 0.045 - k * 0.015, st_x1 - st_x0 - 0.10, 0.18, 0.026, name="O2_StairStep")
    # Coaming walls around stairwell (open on rear y_st_y0 edge for entry!)
    vb.box(cream_m, st_x0 + 0.03, st_cy, z_deck + 0.24, 0.06, st_y1 - st_y0, 0.44, name="O2_StairWallL")
    vb.box(cream_m, st_x1 - 0.03, st_cy, z_deck + 0.24, 0.06, st_y1 - st_y0, 0.44, name="O2_StairWallR")
    vb.box(cream_m, st_cx, st_y1 - 0.03, z_deck + 0.24, st_x1 - st_x0, 0.06, 0.44, name="O2_StairWallF")
    # Bright yellow tubular stairwell guardrails rising sharply for aerial/3-4 legibility
    rz_top = z_deck + 1.02
    rz_mid = z_deck + 0.72
    for rx, ry in ((st_x0 + 0.03, st_y0), (st_x0 + 0.03, st_y1 - 0.03), (st_x1 - 0.03, st_y1 - 0.03), (st_x1 - 0.03, st_y0)):
        vb.rod(mats["rail_yellow"], (rx, ry, z_deck + 0.42), (rx, ry, rz_top), 0.036, name="O2_StairPost")
    for rz in (rz_mid, rz_top):
        vb.rod(mats["rail_yellow"], (st_x0 + 0.03, st_y0, rz), (st_x0 + 0.03, st_y1 - 0.03, rz), 0.034, name="O2_StairRailL")
        vb.rod(mats["rail_yellow"], (st_x0 + 0.03, st_y1 - 0.03, rz), (st_x1 - 0.03, st_y1 - 0.03, rz), 0.034, name="O2_StairRailF")
        vb.rod(mats["rail_yellow"], (st_x1 - 0.03, st_y1 - 0.03, rz), (st_x1 - 0.03, st_y0, rz), 0.034, name="O2_StairRailR")

    # 6. 10 Rows of Forward-Facing 2+2 Navy & Champagne-Gold Tourist Seats (5 rear + 5 front, clear of stairwell!)
    add_open_top_seats(vb, seat_m, seat_m, gold_m, y_start=-5.24, y_end=-1.14, n_rows=5, z_floor=z_deck + 0.02, hw_inner=1.08)
    add_open_top_seats(vb, seat_m, seat_m, gold_m, y_start=0.38, y_end=4.58, n_rows=5, z_floor=z_deck + 0.02, hw_inner=1.08)

    # 7. Front Visor, LED, Windscreen, Lamps, Emblems & Plates
    visor_w = hw_front * 1.88
    vb.box(visor_m, 0.0, hl - 0.01, (z_lo_bot + 2.86) * 0.5, visor_w, 0.046, 2.86 - z_lo_bot, bevel=0.018, name="O2_VisorFrame")
    vb.box(mats["glass_dark"], 0.0, hl + 0.014, (z_lo_bot + z_lo_top) * 0.5, visor_w - 0.10, 0.026, z_lo_top - z_lo_bot - 0.02, bevel=0.008, name="O2_LowerWS")
    vb.decal(led_m, (0.0, hl + 0.028, 2.54), "+Y", 1.86, 0.407, name="O2_FrontLED")

    side_led_y = (bay_ys[4] + bay_ys[5]) * 0.5
    vb.box(mats["trim"], -hw - 0.008, side_led_y, 2.40, 0.022, 1.18, 0.30, bevel=0.005, name="O2_SideLEDFrame")
    vb.decal(led_m, (-hw - 0.022, side_led_y, 2.40), "-X", 1.12, 0.245, name="O2_SideLED")

    vb.box(mats["bumper_dark"], 0.0, hl + 0.045, z0 + 0.16, hw_front * 2.02, 0.12, 0.24, bevel=0.030, name="O2_FrontBumper")
    vb.box(mats["bumper_dark"], 0.0, -hl - 0.040, z0 + 0.16, hw_rear * 2.02, 0.12, 0.24, bevel=0.030, name="O2_RearBumper")
    z_hl = z0 + 0.54
    for s in (-1, 1):
        hx = s * hw_front * 0.74
        vb.box(visor_m, hx, hl + 0.006, z_hl, 0.38, 0.045, 0.20, bevel=0.016, name="O2_LampPod")
        vb.box(mats["head_led"], hx - s * 0.04, hl + 0.030, z_hl, 0.22, 0.022, 0.12, bevel=0.010, name="O2_Head")
        vb.box(mats["amber"], hx + s * 0.125, hl + 0.030, z_hl, 0.085, 0.022, 0.12, bevel=0.008, name="O2_Ind")

    vb.decal(emb_m, (0.0, hl + 0.018, z_hl), "+Y", 1.02, 0.297, name="O2_FrontEmblem")
    vb.decal(emb_m, (-hw - 0.016, -2.0, 2.88), "-X", 1.56, 0.455, name="O2_SideEmblemL")
    vb.decal(emb_m, (hw + 0.016, -1.5, 2.88), "+X", 1.56, 0.455, name="O2_SideEmblemR")
    vb.decal(emb_m, (0.0, -hl - 0.016, 2.00), "-Y", 1.32, 0.385, name="O2_RearEmblem")
    vb.decal(pf_m, (0.0, hl + 0.110, z0 + 0.16), "+Y", 0.54, 0.169, name="O2_FrontPlate")
    vb.decal(pr_m, (0.0, -hl - 0.105, z0 + 0.16), "-Y", 0.54, 0.169, name="O2_RearPlate")

    # Rear engine louvers, tail clusters, high brake & rear LED
    z_rbot, z_rtop = 0.82, 1.56
    z_rmid = (z_rbot + z_rtop) * 0.5
    for k in range(6):
        lz = z_rbot + 0.04 + (z_rtop - z_rbot - 0.08) * k / 5
        vb.box(mats["grille"], 0.0, -hl - 0.008, lz, hw_rear * 1.24, 0.028, 0.048, name="O2_RearLouver")
    for s in (-1, 1):
        tx = s * hw_rear * 0.80
        vb.box(mats["trim"], tx, -hl - 0.008, z_rmid, 0.18, 0.036, z_rtop - z_rbot, bevel=0.012, name="O2_TailCluster")
        vb.box(mats["tail"], tx, -hl - 0.026, z_rtop - 0.15, 0.12, 0.020, 0.22, bevel=0.008, name="O2_TailRed")
        vb.box(mats["amber"], tx, -hl - 0.026, z_rmid - 0.05, 0.12, 0.020, 0.15, bevel=0.008, name="O2_TailAmber")
        vb.box(mats["white_lamp"], tx, -hl - 0.026, z_rbot + 0.11, 0.12, 0.020, 0.11, bevel=0.008, name="O2_TailRev")
        vb.box(mats["tail"], tx, -hl - 0.014, 2.66, 0.16, 0.026, 0.065, bevel=0.008, name="O2_HighBrake")
    vb.decal(led_m, (0.0, -hl - 0.020, 2.66), "-Y", 1.12, 0.245, name="O2_RearLED")

    for wx in (-0.42, 0.42):
        vb.rod(mats["trim"], (wx, hl + 0.034, z_lo_bot + 0.08), (wx - 0.22, hl + 0.034, z_lo_bot + 0.68), 0.026, name="O2_Wiper")
    for s in (-1, 1):
        arm_z = 2.46 if s < 0 else 2.24
        vb.rod(mats["chrome"], (s * hw_front * 0.97, hl - 0.06, arm_z), (s * (hw + 0.22), hl + 0.18, arm_z - 0.04), 0.036, name="O2_MirrorArm")
        vb.box(mats["trim"], s * (hw + 0.24), hl + 0.18, arm_z - 0.22, 0.095, 0.18, 0.44, bevel=0.020, name="O2_Mirror")

    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.04, W * 0.82, L - 0.65, 0.18, name="O2_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, 0.30, spoke_count=6, rim_mat=gold_m)

    return vb.join_all("Mock_O2"), (L, W, H)


def _build_o3_pagoda_trolley(col, mats):
    """Imaginative HK x SF Harbour Pagoda Lantern Trolley-Bus (Pavilion).

    Context ref: docs/research/vehicles/opentop_vintage_22.jpg (vintage open-top proportions).
    Imaginative creative design: 2-axle teak/jade/crimson heritage trolley lower deck, split
    vintage windscreen, protruding brass headlamp & trolley bell, double-eave upturned pagoda
    canopy on 8 crimson/brass columns, and 10 glowing suspended festival lantern globes.
    """
    vb = VehicleBuilder(col)
    L, W, H = 10.20, 2.48, 4.32
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.36
    z_deck = 2.46
    z_mod_top = 2.84
    axles = [-2.95, 2.35]
    r_wheel = 0.49

    jade_m = make_mat("O3_Jade", "#1c5642", rough=0.26, coat=0.80)
    jade_tile_m = make_mat("O3_JadeTile", "#164836", rough=0.34, coat=0.68)
    teak_m = make_mat("O3_Teak", "#6a3b1e", rough=0.44, coat=0.42)
    crimson_m = make_mat("O3_Crimson", "#a81e24", rough=0.22, coat=0.88)
    lantern_m = make_mat("O3_Lantern", "#ffcb68", rough=0.36, emit_day=0.45, emit_night=4.5, emit_hex="#ffbe52")
    clerestory_m = make_mat("O3_ClerestoryGlow", "#ffda82", rough=0.30, emit_day=0.25, emit_night=2.4, emit_hex="#ffbe52")
    floor_m = make_mat("O3_TeakDeck", "#5c341a", rough=0.58, metal=0.0)

    led_m = make_decal_mat("O3_LED", DECALS / "led_o3.png", emit_day=0.90, emit_night=3.6, fallback_hex="#181818")
    emb_m = make_decal_mat("O3_Emblem", DECALS / "emblem_o3.png", rough=0.24, fallback_hex="#1c5642", alpha=True)
    pf_m = make_decal_mat("O3_PF", DECALS / "plate_o3_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("O3_PR", DECALS / "plate_o3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    y_body_r = -hl + 0.14
    y_body_f = hl - 0.16
    hw_end = hw * 0.96

    # 1. Heritage Tram/Trolley Lower Body (z0 -> z_deck)
    hull_stations = [
        (y_body_r, [(0.0, z0 + 0.05), (hw * 0.92, z0 + 0.05), (hw_end, z0 + 0.24), (hw_end, z_deck), (0.0, z_deck)]),
        (y_body_r + 0.18, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.24), (hw, z_deck), (0.0, z_deck)]),
        (y_body_f - 0.18, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.24), (hw, z_deck), (0.0, z_deck)]),
        (y_body_f, [(0.0, z0 + 0.05), (hw * 0.92, z0 + 0.05), (hw_end, z0 + 0.24), (hw_end, z_deck), (0.0, z_deck)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(jade_m, hull_stations, bevel=0.028, name="O3_LowerHull")

    # Teak lower apron, brass waist rails & vertical heritage pilasters
    vb.conformal_wrap(teak_m, hull_prof, y_body_r, y_body_f, z0, z0 + 0.36, x_off=0.006, z_mids=(z0 + 0.24,), bevel=0.0, name="O3_TeakSkirt")
    vb.conformal_wrap(mats["brass"], hull_prof, y_body_r, y_body_f, 1.12, 1.18, x_off=0.009, bevel=0.0, name="O3_BrassBelt")
    vb.conformal_wrap(crimson_m, hull_prof, y_body_r, y_body_f, 2.28, 2.40, x_off=0.008, bevel=0.0, name="O3_CrimsonBelt")
    vb.conformal_wrap(mats["brass"], hull_prof, y_body_r, y_body_f, 2.40, 2.44, x_off=0.009, bevel=0.0, name="O3_BrassCant")

    vb.box(floor_m, 0.0, -0.01, z_deck + 0.015, W - 0.18, (y_body_f - y_body_r) - 0.14, 0.04, name="O3_TeakFloor")

    # Heritage side windows (6 offside bays; 5 equal nearside bays + front boarding door 46cm ahead of front tire!)
    n_win = 6
    y_win_r = y_body_r + 0.24   # -4.72
    y_win_f = y_body_f - 0.22   # +4.72
    bay_ys = [y_win_r + (y_win_f - y_win_r) * i / n_win for i in range(n_win + 1)]
    door_y0, door_y1 = 3.30, 4.64  # front tire occupies [1.86, 2.84] -> 0.46 m clear body gap!
    ns_win_end = 3.16
    ns_bays = [y_win_r + (ns_win_end - y_win_r) * i / 5 for i in range(6)]
    z_lo_bot, z_lo_top = 1.22, 2.22

    for s in (-1, 1):
        if s > 0:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, y_win_f, z_lo_bot, z_lo_top, x_off=0.010, name="O3_GlassOS")
            for i in range(n_win + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(teak_m, hull_prof, s, wy - 0.045, wy + 0.045, z_lo_bot - 0.02, z_lo_top + 0.02, x_off=0.015, name="O3_PostOS")
                vb.conformal_side_strip(mats["brass"], hull_prof, s, wy - 0.014, wy + 0.014, z0 + 0.36, z_lo_top + 0.02, x_off=0.018, name="O3_BrassTrimOS")
        else:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, ns_win_end, z_lo_bot, z_lo_top, x_off=0.010, name="O3_GlassNS")
            for i in range(len(ns_bays)):
                wy = ns_bays[i]
                vb.conformal_side_strip(teak_m, hull_prof, s, wy - 0.045, wy + 0.045, z_lo_bot - 0.02, z_lo_top + 0.02, x_off=0.015, name="O3_PostNS")
                vb.conformal_side_strip(mats["brass"], hull_prof, s, wy - 0.014, wy + 0.014, z0 + 0.36, z_lo_top + 0.02, x_off=0.018, name="O3_BrassTrimNS")
            # Nearside heritage glazed boarding door cleanly forward of front wheel arch
            dy = (door_y0 + door_y1) * 0.5
            dw = door_y1 - door_y0
            vb.box(teak_m, -hw - 0.008, dy, 1.32, 0.040, dw, 1.84, bevel=0.010, name="O3_DoorFrame")
            vb.box(mats["glass"], -hw - 0.022, dy, 1.66, 0.018, dw - 0.14, 0.98, bevel=0.005, name="O3_DoorGlass")
            vb.rod(mats["brass"], (-hw - 0.046, dy - dw * 0.38, 0.56), (-hw - 0.046, dy - dw * 0.38, 1.68), 0.026, name="O3_DoorGrab")
            vb.box(teak_m, -hw + 0.02, dy, z0 + 0.06, 0.12, dw, 0.07, name="O3_DoorStep")

        # Heritage upper transom sash bar
        vb.conformal_side_strip(teak_m, hull_prof, s, y_win_r, ns_win_end if s < 0 else y_win_f, 1.94, 1.98, x_off=0.016, name="O3_Transom")
        # Framed teak/dark wheel-arch eyebrows framing whitewall wheels cleanly
        for ay in axles:
            x_in = s * (hw - 0.005)
            x_out = s * (hw + 0.022)
            _arch_eyebrow(vb, teak_m, min(x_in, x_out), max(x_in, x_out), ay, r_wheel, r_wheel + 0.018, r_wheel + 0.072, segs=12, name="O3_WheelArch")

    # Split vintage front windscreen with stout brass center divider
    for s in (-1, 1):
        vb.box(teak_m, s * 0.56, y_body_f + 0.008, 1.72, 0.96, 0.036, 1.00, bevel=0.010, name="O3_WSFrame")
        vb.box(mats["glass_dark"], s * 0.56, y_body_f + 0.022, 1.72, 0.84, 0.022, 0.88, bevel=0.005, name="O3_WSGlass")
    vb.box(mats["brass"], 0.0, y_body_f + 0.020, 1.72, 0.085, 0.048, 1.04, bevel=0.008, name="O3_WSBrassDiv")

    # Vintage cowcatcher / slatted brass front fender bar (reaches y = +hl = +5.10!)
    vb.box(mats["brass"], 0.0, hl - 0.03, 0.42, hw_end * 1.94, 0.055, 0.048, bevel=0.008, name="O3_CowBot")
    vb.box(mats["brass"], 0.0, y_body_f + 0.10, 0.56, hw_end * 1.94, 0.055, 0.048, bevel=0.008, name="O3_CowTop")
    for k in range(7):
        sx = -0.84 + 1.68 * k / 6.0
        vb.rod(teak_m, (sx, hl - 0.03, 0.42), (sx, y_body_f + 0.08, 0.56), 0.030, name="O3_CowSlat")

    # Protruding central round brass headlamp + corner markers + brass trolley bell!
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=18, radius1=0.175, radius2=0.155, depth=0.16)
    bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, y_body_f + 0.08, 0.88), verts=bm.verts)
    me = bpy.data.meshes.new("O3_HeadHousing")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("O3_HeadHousing", me), mats["brass"])
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.135, radius2=0.135, depth=0.04)
    bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, y_body_f + 0.155, 0.88), verts=bm.verts)
    me = bpy.data.meshes.new("O3_HeadLens")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("O3_HeadLens", me), mats["head"])
    for s in (-1, 1):
        vb.box(mats["amber"], s * 0.86, y_body_f + 0.025, 0.90, 0.11, 0.048, 0.11, bevel=0.014, name="O3_Marker")
    # Brass trolley bell on front right cowling
    vb.rod(mats["brass"], (0.68, y_body_f + 0.01, 1.06), (0.68, y_body_f + 0.11, 1.15), 0.024, name="O3_BellArm")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.082, radius2=0.036, depth=0.11)
    bmesh.ops.translate(bm, vec=(0.68, y_body_f + 0.11, 1.18), verts=bm.verts)
    me = bpy.data.meshes.new("O3_Bell")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("O3_Bell", me), mats["brass"])

    # Brass-framed LED destination header on front deck lip
    vb.box(mats["brass"], 0.0, y_body_f + 0.02, 2.66, 1.62, 0.06, 0.38, bevel=0.012, name="O3_LEDFrame")
    vb.decal(led_m, (0.0, y_body_f + 0.055, 2.66), "+Y", 1.50, 0.328, name="O3_FrontLED")

    # Side & rear emblems + plates + rear vintage lamps
    emb_bay_y = (bay_ys[2] + bay_ys[3]) * 0.5
    vb.decal(emb_m, (-hw - 0.020, emb_bay_y, 0.92), "-X", 1.32, 0.385, name="O3_SideEmblemL")
    vb.decal(emb_m, (hw + 0.020, emb_bay_y, 0.92), "+X", 1.32, 0.385, name="O3_SideEmblemR")
    vb.decal(emb_m, (0.0, y_body_r - 0.018, 1.02), "-Y", 1.16, 0.338, name="O3_RearEmblem")
    vb.box(mats["brass"], 0.0, hl - 0.016, 0.49, 0.54, 0.026, 0.18, bevel=0.004, name="O3_FrontPlateBack")
    vb.decal(pf_m, (0.0, hl - 0.001, 0.49), "+Y", 0.50, 0.156, name="O3_FrontPlate")
    vb.decal(pr_m, (0.0, -hl - 0.004, 0.50), "-Y", 0.50, 0.156, name="O3_RearPlate")

    vb.box(mats["brass"], 0.0, -hl + 0.04, 0.50, hw_end * 1.94, 0.08, 0.14, bevel=0.016, name="O3_RearBumper")
    for s in (-1, 1):
        vb.box(mats["glass"], s * 0.58, y_body_r - 0.014, 1.72, 0.72, 0.028, 0.86, bevel=0.008, name="O3_RearGlass")
        vb.box(mats["brass"], s * 0.84, y_body_r - 0.020, 0.84, 0.16, 0.045, 0.16, bevel=0.014, name="O3_RearTailRim")
        vb.box(mats["tail"], s * 0.84, y_body_r - 0.045, 0.84, 0.11, 0.024, 0.11, bevel=0.010, name="O3_RearTail")
        vb.box(mats["amber"], s * 0.68, y_body_r - 0.040, 0.84, 0.075, 0.024, 0.09, bevel=0.008, name="O3_RearAmb")

    # 2. Open Upper Viewing Deck (z_deck -> z_mod_top) + Ornate Brass Railings + 6 Teak/Crimson Rows
    _add_solid_wall_shell(vb, teak_m, mats["brass"], hw - 0.02, hw - 0.11, y_body_r + 0.08, y_body_f - 0.08,
                          z_deck, z_mod_top, wrap_rear=True, wrap_front=True, name="O3_UpperWall")
    add_perimeter_railing(vb, mats["brass"], hw - 0.06, y_body_r + 0.14, y_body_f - 0.14, z_mod_top + 0.02,
                          rail_h=0.34, post_step=1.18, wrap_rear=True, wrap_front=False)
    add_open_top_seats(vb, crimson_m, teak_m, mats["brass"], y_start=-4.18, y_end=4.06, n_rows=6, z_floor=z_deck + 0.02, hw_inner=1.06)

    # 3. 8 Slender Crimson/Brass Support Columns holding the Pagoda Roof
    col_ys = [-4.22, -1.40, 1.42, 4.22]
    for cy in col_ys:
        for s in (-1, 1):
            cx = s * 1.04
            vb.rod(crimson_m, (cx, cy, z_deck + 0.02), (cx, cy, 3.74), 0.068, name="O3_Column")
            for cz in (z_mod_top + 0.04, 3.30, 3.68):
                vb.box(mats["brass"], cx, cy, cz, 0.105, 0.105, 0.048, name="O3_ColRing")

    # 4. Signature Upturned Double-Eave Pagoda Canopy Roof (peaking at H = 4.32)
    z_low_corner = _add_pagoda_tier(
        vb, jade_tile_m, crimson_m,
        half_x_inner=0.78, half_x_outer=1.24, y_inner=3.90, y_outer=4.90,
        z_ridge=3.88, z_eave=3.66, corner_lift=0.18, thick=0.055, ny=8, name="O3_PagodaLower",
    )
    # Inset clerestory lantern frieze between eaves (warm amber night glow)
    vb.box(crimson_m, 0.0, 0.0, 3.94, 1.56, 7.60, 0.18, name="O3_ClerestoryCore")
    for s in (-1, 1):
        for k in range(7):
            ly = -3.15 + 6.30 * k / 6.0
            vb.box(clerestory_m, s * 0.785, ly, 3.94, 0.024, 0.76, 0.095, name="O3_ClerestorySlot")
    # Upper narrower upturned crimson-and-jade ridge cap
    z_hi_corner = _add_pagoda_tier(
        vb, crimson_m, jade_m,
        half_x_inner=0.38, half_x_outer=1.00, y_inner=3.05, y_outer=4.12,
        z_ridge=4.22, z_eave=4.02, corner_lift=0.16, thick=0.050, ny=6, name="O3_PagodaUpper",
    )
    # Central lacquer crimson ridge beam + brass finials (top exactly 4.32!)
    vb.box(mats["brass"], 0.0, 0.0, 4.245, 0.14, 6.20, 0.065, bevel=0.012, segs=1, name="O3_RidgeBeam")
    for sy in (-1, 1):
        vb.rod(mats["brass"], (0.0, sy * 3.10, 4.22), (0.0, sy * 3.10, H), 0.052, name="O3_PeakFinial")
        for sx in (-1, 1):
            vb.rod(mats["brass"], (sx * 1.24, sy * 4.90, z_low_corner - 0.02), (sx * 1.24, sy * 4.90, z_low_corner + 0.09), 0.032, name="O3_LowFinial")
            vb.rod(mats["brass"], (sx * 1.00, sy * 4.12, z_hi_corner - 0.02), (sx * 1.00, sy * 4.12, z_hi_corner + 0.09), 0.032, name="O3_HiFinial")

    # 5. 10 Glowing Festival Lantern Globes suspended symmetrically under left & right eaves
    for ly in (-3.60, -1.80, 0.0, 1.80, 3.60):
        for s in (-1, 1):
            _add_lantern(vb, lantern_m, crimson_m, mats["brass"], s * 1.15, ly, 3.66, 3.44, r=0.105)

    # Brass-bracket vintage side mirrors
    for s in (-1, 1):
        vb.rod(mats["brass"], (s * hw_end, y_body_f - 0.10, 2.02), (s * (hw + 0.22), y_body_f + 0.14, 1.98), 0.028, name="O3_MirArm")
        vb.box(mats["brass"], s * (hw + 0.24), y_body_f + 0.14, 1.86, 0.075, 0.16, 0.30, bevel=0.016, name="O3_MirHead")

    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.04, W * 0.80, L - 0.85, 0.18, name="O3_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, 0.28, spoke_count=8, rim_mat=mats["brass"], whitewall=True)

    return vb.join_all("Mock_O3"), (L, W, H)


# ---------------------------------------------------------------------------
# Category 6: School Buses (s1, s2, s3)
# ---------------------------------------------------------------------------
def _build_s1_nanny_van(col, mats):
    """HK Statutory 13-Seat Yellow+Purple Nanny Van (保姆車).

    Refs:
      - docs/research/vehicles/school_nanny_van.jpg (sloped short hood, purple waist band wrapping
        front & sides straight below windscreen, boxy headlamps, chrome grille slats)
      - docs/research/vehicles/school_minibus_yellow.jpg (5.25m profile, straight horizontal purple
        band with white statutory text, nearside sliding door with rear recessed horizontal slide
        track, '13 SEATS' rear quarter decal, tall vertical rear hatch tail lamps)
    """
    vb = VehicleBuilder(col)
    L, W, H = 5.25, 1.88, 2.34
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.28
    z_belt = 1.28
    z_cant = 2.18
    axles = [-1.58, 1.56]
    r_wheel, w_wheel = 0.33, 0.21

    yellow_m = make_mat("S1_Yellow", "#f4be1a", rough=0.22, coat=0.86)
    purple_m = make_mat("S1_Purple", "#7d3c8d", rough=0.28, coat=0.72)
    track_m = make_mat("S1_Track", "#181b20", rough=0.58, metal=0.25)

    band_txt_m = make_decal_mat("S1_BandTxt", DECALS / "school_band_text.png", rough=0.28, fallback_hex="#7d3c8d", alpha=True)
    seats13_m = make_decal_mat("S1_Seats13", DECALS / "school_seats_13.png", rough=0.30, fallback_hex="#f4be1a", alpha=True)
    card_m = make_decal_mat("S1_Card", DECALS / "school_card_s1.png", emit_day=0.10, emit_night=1.25, fallback_hex="#f8f6ec")
    plaque_m = make_decal_mat("S1_Plaque", DECALS / "school_plaque.png", rough=0.28, fallback_hex="#f6c21a")
    pf_m = make_decal_mat("S1_PF", DECALS / "plate_s1_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("S1_PR", DECALS / "plate_s1_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    y_back_st = -hl + 0.14
    y_ws_bot = 2.02
    y_ws_top = 1.06
    y_nose = hl - 0.06
    hw_r = hw * 0.94
    hw_f = hw * 0.92
    hw_cant = hw * 0.90
    hw_cant_f = hw * 0.875
    hw_cant_r = hw * 0.88

    # 1. Lower Sloped-Nose Van Hull (z0 -> z_belt along cabin, tapering down over short sloped hood)
    lower_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.90, z0 + 0.06), (hw_r, z0 + 0.24), (hw_r, z_belt), (0.0, z_belt)]),
        (y_back_st, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.24), (hw, z_belt), (0.0, z_belt)]),
        (y_ws_bot, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.24), (hw, z_belt), (0.0, z_belt)]),
        (y_nose, [(0.0, z0 + 0.04), (hw * 0.90, z0 + 0.04), (hw_f, z0 + 0.24), (hw_f, 1.08), (0.0, 1.12)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.84, z0 + 0.08), (hw_f * 0.95, z0 + 0.24), (hw_f * 0.94, 0.96), (0.0, 0.99)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(yellow_m, lower_stations, bevel=0.028, name="S1_LowerHull")

    # 2. Upper Passenger Cabin Shell (z_belt -> z_cant, exact raked windscreen & slim A-pillars)
    bm = bmesh.new()
    u_bot_pts = [
        (hw_r, -hl, z_belt - 0.005),
        (hw, y_back_st, z_belt - 0.005),
        (hw, y_ws_bot, z_belt - 0.005),
        (hw_f, y_ws_bot + 0.04, z_belt - 0.005),
        (-hw_f, y_ws_bot + 0.04, z_belt - 0.005),
        (-hw, y_ws_bot, z_belt - 0.005),
        (-hw, y_back_st, z_belt - 0.005),
        (-hw_r, -hl, z_belt - 0.005),
    ]
    u_top_pts = [
        (hw_cant_r, -hl + 0.08, z_cant + 0.005),
        (hw_cant, y_back_st, z_cant + 0.005),
        (hw_cant, y_ws_top - 0.04, z_cant + 0.005),
        (hw_cant_f, y_ws_top, z_cant + 0.005),
        (-hw_cant_f, y_ws_top, z_cant + 0.005),
        (-hw_cant, y_ws_top - 0.04, z_cant + 0.005),
        (-hw_cant, y_back_st, z_cant + 0.005),
        (-hw_cant_r, -hl + 0.08, z_cant + 0.005),
    ]
    rb = [bm.verts.new(p) for p in u_bot_pts]
    rt = [bm.verts.new(p) for p in u_top_pts]
    for j in range(8):
        jn = (j + 1) % 8
        bm.faces.new((rb[j], rb[jn], rt[jn], rt[j]))
    bm.faces.new(list(reversed(rb)))
    bm.faces.new(rt)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("S1_UpperCabin")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("S1_UpperCabin", me), yellow_m, bevel=0.022)

    # 3. Smoothly Crowned Yellow Van Roof (peaking exactly at H = 2.34)
    roof_stations = [
        (-hl + 0.08, [(0.0, z_cant), (hw_cant_r, z_cant), (hw_cant_r * 0.88, H - 0.05), (hw_cant_r * 0.56, H - 0.01), (0.0, H - 0.005)]),
        (y_back_st, [(0.0, z_cant), (hw_cant, z_cant), (hw_cant * 0.90, H - 0.045), (hw_cant * 0.58, H), (0.0, H)]),
        (y_ws_top - 0.04, [(0.0, z_cant), (hw_cant, z_cant), (hw_cant * 0.90, H - 0.045), (hw_cant * 0.58, H), (0.0, H)]),
        (y_ws_top, [(0.0, z_cant), (hw_cant_f, z_cant), (hw_cant_f * 0.86, H - 0.055), (hw_cant_f * 0.52, H - 0.015), (0.0, H - 0.010)]),
    ]
    vb.loft(yellow_m, roof_stations, bevel=0.024, name="S1_RoofCap")

    # 4. Statutory Horizontal Purple Waist Band (continuous above wheel arches + wrapping nose & rear!)
    vb.conformal_side_strip(purple_m, lower_prof, -1, -hl, y_ws_bot, 0.98, 1.22, x_off=0.007, name="S1_PurpleBandNS")
    vb.conformal_side_strip(purple_m, lower_prof, +1, -hl, y_ws_bot, 0.98, 1.22, x_off=0.007, name="S1_PurpleBandOS")
    # Sloped purple front hood band wrapping cleanly across exact outer hood plane (y=2.565 z=1.12 -> y=2.02 z=1.28)
    s1_hood_bl = Vector((hw_f * 0.90, y_nose, 1.120))
    s1_hood_br = Vector((-hw_f * 0.90, y_nose, 1.120))
    s1_hood_tr = Vector((-hw_f * 0.94, y_ws_bot, 1.280))
    s1_hood_tl = Vector((hw_f * 0.94, y_ws_bot, 1.280))
    vb.surface_panel(
        purple_m,
        s1_hood_bl, s1_hood_br, s1_hood_tr, s1_hood_tl,
        proud=0.016, thickness=0.018, bevel=0.003, name="S1_PurpleHood",
    )
    # Rear hatch purple waist band
    vb.box(purple_m, 0.0, -hl - 0.005, 1.10, hw_r * 2.0 + 0.012, 0.018, 0.24, bevel=0.004, name="S1_PurpleRear")

    # Statutory transparent white lettering across purple waist band (aspect 1536/128 = 12:1)
    vb.decal(band_txt_m, (-hw - 0.015, -0.35, 1.10), "-X", 2.64, 0.22, name="S1_BandTxtNS")
    vb.decal(band_txt_m, (hw + 0.015, -0.35, 1.10), "+X", 2.64, 0.22, name="S1_BandTxtOS")

    # 5. Conformal Raked Front Windscreen (slim ~9 cm A-pillars!) & Rear Hatch Window
    f_bl = Vector((hw_f, y_ws_bot + 0.04, z_belt))
    f_br = Vector((-hw_f, y_ws_bot + 0.04, z_belt))
    f_tr = Vector((-hw_cant_f, y_ws_top, z_cant))
    f_tl = Vector((hw_cant_f, y_ws_top, z_cant))
    vb.face_inset_panel(mats["glass_dark"], f_bl, f_br, f_tr, f_tl, 0.048, 0.952, 0.03, 0.95, proud=0.006, thickness=0.014, bevel=0.004, name="S1_Windscreen")
    # Route card tucked visibly inside lower nearside corner of windscreen, clear of wipers (aspect 2.333, emit <= 1.40!)
    vb.face_decal(card_m, f_bl, f_br, f_tr, f_tl, 0.69, 0.93, 0.08, 0.29, proud=0.017, name="S1_SchoolCard")

    r_bl = Vector((-hw_r, -hl, z_belt))
    r_br = Vector((hw_r, -hl, z_belt))
    r_tr = Vector((hw_cant_r, -hl + 0.08, z_cant))
    r_tl = Vector((-hw_cant_r, -hl + 0.08, z_cant))
    vb.face_inset_panel(mats["glass"], r_bl, r_br, r_tr, r_tl, 0.07, 0.93, 0.06, 0.90, proud=0.006, thickness=0.014, bevel=0.004, name="S1_RearWindow")

    # 6. Side Windows, Mullions & Nearside Sliding Passenger Door + Recessed Slide Track
    def side_x(z):
        t = max(0.0, min(1.0, (z - z_belt) / (z_cant - z_belt)))
        return hw + (hw_cant - hw) * t

    def side_yf(z):
        t = max(0.0, min(1.0, (z - z_belt) / (z_cant - z_belt)))
        return (y_ws_bot + (y_ws_top - 0.04 - y_ws_bot) * t) - 0.02

    z_gl_b, z_gl_t = z_belt + 0.03, z_cant - 0.06
    for s in (-1, 1):
        def mksq(ya, yb, za, zb, ybt=None):
            yt = yb if ybt is None else ybt
            if s < 0:
                return (Vector((-side_x(za), yb, za)), Vector((-side_x(za), ya, za)),
                        Vector((-side_x(zb), ya, zb)), Vector((-side_x(zb), yt, zb)))
            return (Vector((side_x(za), ya, za)), Vector((side_x(za), yb, za)),
                    Vector((side_x(zb), yt, zb)), Vector((side_x(zb), ya, zb)))

        vb.surface_panel(mats["glass"], *mksq(y_back_st + 0.04, side_yf(z_gl_b), z_gl_b, z_gl_t, ybt=side_yf(z_gl_t)),
                         proud=0.007, thickness=0.014, name="S1_SideGlass")
        for wy in (-1.30, -0.25, 0.92):
            vb.surface_panel(mats["trim"], *mksq(wy - 0.026, wy + 0.026, z_gl_b - 0.01, z_gl_t + 0.01),
                             proud=0.013, thickness=0.012, name="S1_SideMul")
        # Thin vertical sliding window sash bar
        vb.surface_panel(mats["trim"], *mksq(-1.90 - 0.012, -1.90 + 0.012, z_gl_b, z_gl_t),
                         proud=0.012, thickness=0.010, name="S1_Sash")

    # Nearside (-X) sliding door seam outlines + handle + flush recessed rear slide track
    door_y0, door_y1 = -0.25, 0.92
    vb.conformal_side_strip(mats["trim"], lower_prof, -1, door_y0 - 0.014, door_y0 + 0.014, 0.36, z_belt, x_off=0.009, name="S1_DoorSeamR")
    vb.conformal_side_strip(mats["trim"], lower_prof, -1, door_y1 - 0.014, door_y1 + 0.014, 0.36, z_belt, x_off=0.009, name="S1_DoorSeamF")
    vb.box(mats["trim"], -hw - 0.014, 0.78, 0.94, 0.024, 0.14, 0.042, bevel=0.006, name="S1_DoorHandle")
    # Recessed dark horizontal slide track extending rearward behind door (clear above purple band 0.98..1.22!)
    vb.conformal_side_strip(track_m, lower_prof, -1, -1.82, door_y0 + 0.01, 1.225, 1.270, x_off=0.010, name="S1_SlideTrack")

    # 7. Front & Rear Lamps, Utility Bumpers, School Plaques, 13 Seats & Plates
    vb.box(mats["bumper_dark"], 0.0, hl - 0.02, z0 + 0.14, hw_f * 1.96, 0.18, 0.28, bevel=0.032, name="S1_FrontBumper")
    vb.box(mats["bumper_dark"], 0.0, -hl + 0.02, z0 + 0.14, hw_r * 1.96, 0.16, 0.26, bevel=0.028, name="S1_RearBumper")
    vb.box(mats["grille"], 0.0, hl + 0.004, 0.75, 0.86, 0.030, 0.18, bevel=0.008, name="S1_Grille")
    for k in range(2):
        vb.box(mats["chrome"], 0.0, hl + 0.018, 0.71 + k * 0.08, 0.82, 0.016, 0.022, name="S1_GrilleSlat")
    for s in (-1, 1):
        hx = s * 0.64
        vb.box(mats["trim"], hx, hl + 0.002, 0.78, 0.34, 0.038, 0.18, bevel=0.012, name="S1_HeadPod")
        vb.box(mats["head"], hx - s * 0.04, hl + 0.022, 0.78, 0.21, 0.020, 0.13, bevel=0.010, name="S1_Head")
        vb.box(mats["amber"], hx + s * 0.11, hl + 0.022, 0.78, 0.08, 0.020, 0.12, bevel=0.008, name="S1_FrontInd")
        # Tall vertical rear van tail lamps flanking rear hatch seam
        tx = s * (hw_r - 0.10)
        vb.box(mats["trim"], tx, -hl - 0.004, 1.12, 0.14, 0.034, 0.56, bevel=0.010, name="S1_TailHousing")
        vb.box(mats["tail"], tx, -hl - 0.022, 1.24, 0.10, 0.018, 0.26, bevel=0.006, name="S1_TailRed")
        vb.box(mats["amber"], tx, -hl - 0.022, 1.01, 0.10, 0.018, 0.14, bevel=0.006, name="S1_TailAmb")
        vb.box(mats["white_lamp"], tx, -hl - 0.022, 0.89, 0.10, 0.018, 0.09, bevel=0.006, name="S1_TailRev")

    # Statutory decals (exact aspect ratios!) — front plaque sits flush proud on the sloped purple hood band
    vb.face_decal(
        plaque_m,
        s1_hood_bl, s1_hood_br, s1_hood_tr, s1_hood_tl,
        0.32, 0.68, 0.30, 0.66, proud=0.032, name="S1_FrontPlaque",
    )
    vb.decal(plaque_m, (0.0, -hl - 0.022, 0.82), "-Y", 0.52, 0.163, name="S1_RearPlaque")
    vb.decal(seats13_m, (-hw - 0.014, -2.14, 0.74), "-X", 0.56, 0.175, name="S1_Seats13NS")
    vb.decal(seats13_m, (hw + 0.014, -2.14, 0.74), "+X", 0.56, 0.175, name="S1_Seats13OS")
    vb.decal(pf_m, (0.0, hl + 0.078, z0 + 0.16), "+Y", 0.46, 0.144, name="S1_FrontPlate")
    vb.decal(pr_m, (0.0, -hl - 0.068, z0 + 0.16), "-Y", 0.46, 0.144, name="S1_RearPlate")

    # Rear hatch seam (stopped cleanly below rear plaque) & rear wiper + front wipers + side mirrors
    vb.box(mats["trim"], 0.0, -hl - 0.008, 0.56, 0.016, 0.010, 0.30, name="S1_HatchSeam")
    vb.rod(mats["trim"], (0.0, -hl - 0.022, 1.38), (0.34, -hl - 0.014, 1.66), 0.020, name="S1_RearWiper")
    for wx in (-0.30, 0.28):
        vb.rod(mats["trim"], (wx, y_ws_bot + 0.03, z_belt + 0.05), (wx - 0.10, y_ws_bot - 0.28, z_belt + 0.34), 0.022, name="S1_Wiper")
    for s in (-1, 1):
        vb.rod(mats["trim"], (s * hw * 0.96, 1.56, 1.44), (s * (hw + 0.14), 1.64, 1.46), 0.026, name="S1_MirArm")
        vb.box(mats["chrome"], s * (hw + 0.16), 1.64, 1.46, 0.075, 0.14, 0.24, bevel=0.018, name="S1_MirHead")

    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.02, W * 0.78, L - 0.56, 0.14, name="S1_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=5, rim_mat=mats["alloy"])

    return vb.join_all("Mock_S1"), (L, W, H)


def _build_s2_school_coach(col, mats):
    """HK Full Coach — High-Deck 60-Seat School Tour Coach (HarbourSun).

    Ref: docs/research/vehicles/school_coach_2024.jpg (elevated high-deck proportions, huge
    panoramic windscreen, swept-forward cantilevered twin wing mirrors, front pneumatic glass
    door, upward-sweeping side window beltline, statutory route card inside lower nearside WS).
    """
    vb = VehicleBuilder(col)
    L, W, H = 11.40, 2.52, 3.58
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.34
    z_roof_top = 3.42
    axles = [-3.20, 3.10]
    r_wheel = 0.50

    pearl_m = make_mat("S2_Pearl", "#f0f1ec", rough=0.22, coat=0.88)
    navy_m = make_mat("S2_Navy", "#1b355c", rough=0.24, coat=0.84)
    gold_m = make_mat("S2_Gold", "#eba91e", rough=0.24, coat=0.80)

    emb_m = make_decal_mat("S2_Emblem", DECALS / "emblem_school_coach.png", rough=0.24, fallback_hex="#f0f1ec", alpha=True)
    plaque_m = make_decal_mat("S2_Plaque", DECALS / "school_plaque.png", rough=0.28, fallback_hex="#f6c21a")
    card_m = make_decal_mat("S2_Card", DECALS / "school_card_s2.png", emit_day=0.10, emit_night=1.25, fallback_hex="#f2f6fc")
    pf_m = make_decal_mat("S2_PF", DECALS / "plate_s2_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("S2_PR", DECALS / "plate_s2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    y_st_r = -hl + 0.22
    y_st_f = hl - 0.16
    hw_front = hw * 0.945
    hw_rear = hw * 0.96

    # 1. Elevated High-Deck Coach Hull (raked front brow for sleek panoramic silhouette)
    hull_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.93, z0 + 0.06), (hw_rear, z0 + 0.34), (hw_rear, 3.16), (hw * 0.86, z_roof_top - 0.04), (0.0, z_roof_top - 0.02)]),
        (y_st_r, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, 3.18), (hw * 0.90, z_roof_top - 0.02), (0.0, z_roof_top)]),
        (y_st_f - 0.24, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.34), (hw, 3.18), (hw * 0.90, z_roof_top - 0.02), (0.0, z_roof_top)]),
        (hl - 0.12, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.98, z0 + 0.34), (hw * 0.96, 3.16), (hw * 0.86, z_roof_top - 0.04), (0.0, z_roof_top - 0.02)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.90, z0 + 0.08), (hw_front, z0 + 0.36), (hw_front, 1.08), (hw * 0.86, 1.12), (0.0, 1.12)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(pearl_m, hull_stations, bevel=0.032, name="S2_CoachHull")

    # Maritime navy lower skirt + HarbourSun gold pinstripe + navy roof brow
    vb.conformal_wrap(navy_m, hull_prof, -hl, hl, z0, z0 + 0.20, x_off=0.006, z_mids=(), bevel=0.006, name="S2_NavySkirt")
    vb.conformal_wrap(gold_m, hull_prof, -hl, hl, z0 + 0.20, z0 + 0.26, x_off=0.008, wrap_front=True, wrap_rear=True, bevel=0.003, name="S2_GoldSkirtBand")
    vb.conformal_wrap(navy_m, hull_prof, -hl, y_st_f - 0.24, 3.14, 3.28, x_off=0.007, wrap_front=False, wrap_rear=True, bevel=0.003, name="S2_NavyBrow")

    # 2. Full-Length Streamlined White Rooftop A/C Spine (65% length, peaking at H = 3.58!)
    vb.box(mats["white_roof"], 0.0, 0.05, 3.48, 1.38, 7.40, 0.20, bevel=0.075, name="S2_ACSpine")
    for s in (-1, 1):
        vb.box(mats["grille"], s * 0.68, 0.05, 3.49, 0.036, 5.20, 0.08, name="S2_ACVent")

    # 3. 4 Recessed Underfloor Luggage Locker Panels on each side between axles ([-2.42, 2.32])
    loc_y0, loc_y1 = -2.42, 2.32
    loc_n = 4
    loc_span = (loc_y1 - loc_y0) / loc_n
    for s in (-1, 1):
        for k in range(loc_n):
            ly0 = loc_y0 + k * loc_span + 0.04
            ly1 = loc_y0 + (k + 1) * loc_span - 0.04
            lcy = (ly0 + ly1) * 0.5
            lw = ly1 - ly0
            vb.box(mats["trim"], s * (hw + 0.004), lcy, 0.98, 0.018, lw + 0.04, 0.70, name="S2_LockerSeam")
            vb.box(pearl_m, s * (hw + 0.008), lcy, 0.98, 0.016, lw - 0.02, 0.64, bevel=0.006, name="S2_LockerDoor")
            vb.box(mats["trim"], s * (hw + 0.017), lcy, 0.98, 0.008, lw - 0.06, 0.014, name="S2_LockerCrease")
            vb.box(mats["chrome"], s * (hw + 0.019), lcy, 0.76, 0.012, 0.13, 0.042, bevel=0.004, name="S2_LockerLatch")

    # 4. Sleek Upward-Sweeping Side Window Band + Gold Divider + Rear Navy Quarter Swoosh
    y_ws_r = y_st_r + 0.08
    y_door_r = 3.92
    y_door_f = 4.94
    n_sb = 6
    s_ys = [y_ws_r + (y_door_r - 0.08 - y_ws_r) * i / n_sb for i in range(n_sb + 1)]

    def sweep_z_bot(y):
        t = (y - y_ws_r) / max(1e-4, y_door_r - y_ws_r)
        return 2.16 - 0.28 * (t ** 1.15)  # rises smoothly toward rear!

    for s in (-1, 1):
        # Continuous upward-sweeping dark glazing band (quad strip)
        g_out = []
        g_in = []
        gold_out = []
        gold_in = []
        for y in s_ys:
            zb = sweep_z_bot(y)
            zt = 3.16
            g_out.append((Vector((s * (hw + 0.010), y, zb)), Vector((s * (hw + 0.010), y, zt))))
            g_in.append((Vector((s * (hw - 0.012), y, zb)), Vector((s * (hw - 0.012), y, zt))))
            gold_out.append((Vector((s * (hw + 0.013), y, zb - 0.055)), Vector((s * (hw + 0.013), y, zb))))
            gold_in.append((Vector((s * (hw - 0.010), y, zb - 0.055)), Vector((s * (hw - 0.010), y, zb))))
        _add_thick_quad_strip(vb, mats["glass"], g_out, g_in, name="S2_SideGlassBand")
        _add_thick_quad_strip(vb, gold_m, gold_out, gold_in, name="S2_SideGoldSweep")
        # Vertical dark mullions between coach window bays
        for y in s_ys:
            zb = sweep_z_bot(y)
            vb.box(mats["trim"], s * (hw + 0.014), y, (zb + 3.16) * 0.5, 0.018, 0.068, 3.16 - zb + 0.02, name="S2_WinMul")
        # Offside forward cab extension window ahead of door line (ends at y_st_f - 0.26 = 5.28 on flat flank)
        if s > 0:
            cab_y1 = y_st_f - 0.26
            vb.box(mats["glass"], hw + 0.010, (y_door_r + cab_y1) * 0.5, 2.50, 0.020, (cab_y1 - y_door_r), 1.24, name="S2_CabWinOS")
        # Rear corner dark navy accent wedge behind last wheel; intake louver on nearside (-X) only (clear of +X exit door!)
        vb.box(navy_m, s * (hw + 0.004), -4.76, 1.50, 0.014, 1.52, 0.72, name="S2_RearNavyWedge")
        if s < 0:
            vb.box(mats["grille"], s * (hw + 0.012), -4.76, 1.38, 0.014, 0.86, 0.42, name="S2_RearIntake")

    # Nearside front pneumatic single-leaf glazed coach door (ahead of front axle at 3.10!)
    dy_c = (y_door_r + y_door_f) * 0.5
    dw = y_door_f - y_door_r
    vb.box(mats["trim"], -hw - 0.008, dy_c, 1.72, 0.036, dw, 2.66, bevel=0.010, name="S2_DoorFrame")
    vb.box(mats["glass"], -hw - 0.022, dy_c, 1.98, 0.018, dw - 0.16, 1.98, bevel=0.006, name="S2_DoorGlass")
    vb.box(navy_m, -hw - 0.028, dy_c, 1.48, 0.016, dw - 0.14, 0.08, name="S2_DoorBar")
    # Emergency side exit panel rear-right (+X) cleanly proud of navy accent wedge
    vb.box(mats["trim"], hw + 0.012, -4.48, 1.88, 0.022, 0.74, 1.62, name="S2_ExitFrame")
    vb.box(pearl_m, hw + 0.017, -4.48, 1.88, 0.016, 0.68, 1.56, name="S2_ExitPanel")
    vb.box(mats["glass"], hw + 0.022, -4.48, 2.38, 0.014, 0.56, 0.48, name="S2_ExitGlass")
    vb.box(mats["tail"], hw + 0.026, -4.74, 1.58, 0.016, 0.08, 0.14, name="S2_ExitHandle")

    # 5. Huge Sweeping Panoramic Coach Windscreen snapped to y(z) = 5.70 - 0.12 * (z - 1.12) / 2.28
    f_bl = Vector((hw_front * 0.94, 5.700, 1.12))
    f_br = Vector((-hw_front * 0.94, 5.700, 1.12))
    f_tr = Vector((-hw * 0.86, 5.594, 3.14))
    f_tl = Vector((hw * 0.86, 5.594, 3.14))
    vb.face_inset_panel(mats["glass_dark"], f_bl, f_br, f_tr, f_tl, 0.045, 0.955, 0.02, 0.96, proud=0.014, thickness=0.022, bevel=0.006, name="S2_PanoramaWS")
    # Statutory route card tucked cleanly inside lower nearside corner of panoramic WS (emit <= 1.40!)
    vb.face_decal(card_m, f_bl, f_br, f_tr, f_tl, 0.64, 0.90, 0.06, 0.18, proud=0.030, name="S2_SchoolCard")
    for s in (-1, 1):
        vb.rod(navy_m, (s * hw_front * 0.95, 5.69, 1.10), (s * hw * 0.87, 5.585, 3.16), 0.125, name="S2_APillar")
        vb.rod(mats["trim"], (s * 0.36, 5.72, 1.14), (s * 0.06, 5.68, 1.76), 0.028, name="S2_Wiper")

    # Swept-forward cantilevered twin coach wing mirrors ("rabbit ears" from school_coach_2024.jpg!)
    for s in (-1, 1):
        p0 = (s * (hw * 0.89), hl - 0.10, 2.94)
        p1 = (s * (hw + 0.22), hl + 0.34, 2.98)
        p2 = (s * (hw + 0.28), hl + 0.44, 2.74)
        vb.rod(navy_m, p0, p1, 0.046, name="S2_MirrorArmA")
        vb.rod(navy_m, p1, p2, 0.042, name="S2_MirrorArmB")
        vb.box(navy_m, p2[0], p2[1], 2.52, 0.12, 0.22, 0.48, bevel=0.035, name="S2_MirrorHead")

    # 6. Front & Rear Fascias, Sharp V-Pod Coach Lamps, Emblems, Plaques & Plates
    vb.box(navy_m, 0.0, hl + 0.04, 0.56, hw_front * 1.98, 0.12, 0.34, bevel=0.032, name="S2_FrontBumper")
    vb.box(mats["grille"], 0.0, hl + 0.07, 0.56, 0.92, 0.06, 0.18, bevel=0.014, name="S2_FrontIntake")
    for s in (-1, 1):
        hx = s * hw_front * 0.72
        vb.box(navy_m, hx, hl + 0.012, 0.76, 0.40, 0.045, 0.20, bevel=0.014, name="S2_LampPod")
        vb.box(mats["head_led"], hx - s * 0.04, hl + 0.038, 0.75, 0.20, 0.022, 0.11, bevel=0.010, name="S2_Head")
        vb.box(mats["amber"], hx + s * 0.12, hl + 0.038, 0.79, 0.10, 0.022, 0.06, bevel=0.006, name="S2_DRL")

    vb.decal(emb_m, (0.0, hl + 0.020, 0.90), "+Y", 1.02, 0.297, name="S2_FrontEmblem")
    vb.decal(emb_m, (-hw - 0.016, -0.35, 1.64), "-X", 1.80, 0.525, name="S2_SideEmblemL")
    vb.decal(emb_m, (hw + 0.016, -0.25, 1.64), "+X", 1.80, 0.525, name="S2_SideEmblemR")
    vb.face_decal(
        plaque_m,
        Vector((0.30, 5.593, 3.16)),
        Vector((-0.30, 5.593, 3.16)),
        Vector((-0.30, 5.583, 3.34)),
        Vector((0.30, 5.583, 3.34)),
        0.0, 1.0, 0.0, 1.0, proud=0.026, name="S2_FrontPlaque",
    )
    vb.decal(plaque_m, (0.0, -hl - 0.020, 2.02), "-Y", 0.68, 0.213, name="S2_RearPlaque")
    vb.decal(pf_m, (0.0, hl + 0.108, 0.48), "+Y", 0.54, 0.169, name="S2_FrontPlate")
    vb.decal(pr_m, (0.0, -hl - 0.098, 0.54), "-Y", 0.54, 0.169, name="S2_RearPlate")

    # Rear fascia: small high rear window, engine louvers, horizontal LED tail pods
    vb.box(navy_m, 0.0, -hl - 0.035, 0.56, hw_rear * 1.98, 0.12, 0.34, bevel=0.032, name="S2_RearBumper")
    vb.box(mats["glass"], 0.0, -hl - 0.010, 2.66, hw_rear * 1.48, 0.028, 0.64, bevel=0.012, name="S2_RearGlass")
    for k in range(5):
        vb.box(mats["grille"], 0.0, -hl - 0.012, 0.96 + k * 0.11, hw_rear * 1.18, 0.024, 0.044, name="S2_RearLouver")
    for s in (-1, 1):
        tx = s * hw_rear * 0.74
        vb.box(navy_m, tx, -hl - 0.012, 1.04, 0.42, 0.032, 0.18, bevel=0.010, name="S2_TailPod")
        vb.box(mats["tail"], tx + s * 0.05, -hl - 0.028, 1.04, 0.24, 0.018, 0.12, bevel=0.008, name="S2_TailRed")
        vb.box(mats["amber"], tx - s * 0.12, -hl - 0.028, 1.04, 0.09, 0.018, 0.12, bevel=0.006, name="S2_TailAmb")
    vb.box(mats["tail"], 0.0, -hl - 0.016, 3.08, 0.72, 0.024, 0.058, bevel=0.008, name="S2_HighBrake")

    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.04, W * 0.82, L - 0.65, 0.18, name="S2_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, 0.30, spoke_count=6, rim_mat=mats["alloy"])

    return vb.join_all("Mock_S2"), (L, W, H)


def _build_s3_us_schoolbus(col, mats):
    """World Icon: Classic American Long-Nose Yellow School Bus.

    Creative world icon: dramatic 1.95 m projecting conventional truck hood, vertical chrome
    grille, flared round-headlamp fenders, crossing-mirror stalks, heat-reflective white roof,
    3 gloss-black rub-rails, alternating red/amber header warning lamps, folding red octagonal
    STOP arm (double-sided RGBA decal), 8 square-cornered sliding windows, and black steel rims.
    """
    vb = VehicleBuilder(col)
    L, W, H = 10.20, 2.46, 3.16
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.36
    axles = [-2.75, 3.92]
    r_wheel, w_wheel = 0.47, 0.28

    yellow_m = make_mat("S3_Yellow", "#f5b214", rough=0.24, coat=0.80)
    rub_m = make_mat("S3_RubBlack", "#16181c", rough=0.34, metal=0.14)
    steel_m = make_mat("S3_BlackSteel", "#1c1f24", rough=0.52, metal=0.28)
    rim_m = make_mat("S3_SteelRim", "#383e48", rough=0.36, metal=0.50)
    stop_red_m = make_mat("S3_StopRed", "#cc181c", rough=0.35, emit_day=0.0, emit_night=0.35, emit_hex="#cc181c")
    red_warn_m = make_mat("S3_RedWarn", "#d81c18", rough=0.18, emit_day=0.40, emit_night=4.5, emit_hex="#ff2a1e")
    amb_warn_m = make_mat("S3_AmbWarn", "#f29a12", rough=0.18, emit_day=0.35, emit_night=3.8, emit_hex="#ffa61a")

    header_m = make_decal_mat("S3_Header", DECALS / "school_us_header.png", emit_day=0.25, emit_night=1.35, fallback_hex="#f5b214")
    stop_m = make_decal_mat("S3_Stop", DECALS / "school_stop_sign.png", rough=0.32, fallback_hex="#cc181c", alpha=True)
    side_txt_m = make_decal_mat("S3_SideTxt", DECALS / "school_us_side.png", rough=0.28, fallback_hex="#f5b214", alpha=True)
    pf_m = make_decal_mat("S3_PF", DECALS / "plate_s3_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("S3_PR", DECALS / "plate_s3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    y_cab_f = 3.15
    y_body_r = -4.96
    y_hood_f = 4.96  # bumpers extend flush to ±5.10 -> exact L = 10.20!
    z_floor = 0.62

    # 1. Main Boxy Body Cabin (y in [-4.96, 3.15]) with white heat-reflective arched roof (H = 3.16!)
    body_stations = [
        (y_body_r, [(0.0, z_floor), (hw, z_floor), (hw, 2.74), (hw * 0.90, 2.98), (hw * 0.56, H - 0.03), (0.0, H - 0.01)]),
        (y_body_r + 0.14, [(0.0, z_floor), (hw, z_floor), (hw, 2.76), (hw * 0.92, 3.00), (hw * 0.58, H - 0.02), (0.0, H)]),
        (y_cab_f - 0.16, [(0.0, z_floor), (hw, z_floor), (hw, 2.76), (hw * 0.92, 3.00), (hw * 0.58, H - 0.02), (0.0, H)]),
        (y_cab_f, [(0.0, z_floor), (hw, z_floor), (hw, 2.74), (hw * 0.88, 2.98), (hw * 0.56, H - 0.03), (0.0, H - 0.01)]),
    ]
    vb.loft(yellow_m, body_stations, bevel=0.024, name="S3_MainCabin")

    # Heat-reflective white roof crown cap (peaking flush at H = 3.16)
    roof_stations = [
        (y_body_r + 0.24, [(0.0, 2.90), (hw * 0.90, 2.90), (hw * 0.84, 3.04), (hw * 0.52, H - 0.012), (0.0, H)]),
        (y_cab_f - 0.24, [(0.0, 2.90), (hw * 0.90, 2.90), (hw * 0.84, 3.04), (hw * 0.52, H - 0.012), (0.0, H)]),
    ]
    vb.loft(mats["white_roof"], roof_stations, bevel=0.020, name="S3_WhiteRoof")

    # 2. Dramatic 1.95 m Projecting Conventional Truck Hood (y in [3.15, 4.96]) + Sculpted Curved-Arch Fenders
    hood_stations = [
        (y_cab_f - 0.04, [(0.0, 0.72), (0.76, 0.72), (0.76, 1.78), (0.64, 1.92), (0.0, 1.96)]),
        (4.10, [(0.0, 0.72), (0.72, 0.72), (0.72, 1.66), (0.60, 1.80), (0.0, 1.84)]),
        (y_hood_f - 0.14, [(0.0, 0.72), (0.68, 0.72), (0.68, 1.54), (0.56, 1.66), (0.0, 1.70)]),
        (y_hood_f, [(0.0, 0.74), (0.66, 0.74), (0.66, 1.50), (0.52, 1.60), (0.0, 1.63)]),
    ]
    vb.loft(yellow_m, hood_stations, bevel=0.032, name="S3_TruckHood")

    # Vertical slatted chrome/black radiator grille
    vb.box(mats["grille"], 0.0, y_hood_f + 0.012, 1.16, 1.14, 0.038, 0.76, bevel=0.016, name="S3_GrilleFrame")
    for k in range(9):
        gx = -0.48 + 0.96 * k / 8.0
        vb.box(mats["chrome"], gx, y_hood_f + 0.032, 1.16, 0.032, 0.020, 0.68, name="S3_GrilleBar")
    vb.box(mats["chrome"], 0.0, y_hood_f + 0.036, 1.18, 1.08, 0.018, 0.030, name="S3_GrilleCross")

    # Sculpted curved-arch front fenders centered dead-square over front axle (y=3.92, z=0.47, r_arch=0.55)
    fender_yz = [(3.14, 0.48), (3.14, 1.24), (3.88, 1.24), (4.48, 1.20), (4.92, 1.14), (4.94, 0.50), (4.47, 0.48)]
    for k in range(13):
        ang = math.pi * k / 12.0
        fender_yz.append((axles[1] + math.cos(ang) * 0.55, r_wheel + math.sin(ang) * 0.55))

    for s in (-1, 1):
        x0, x1 = (0.62, hw) if s > 0 else (-hw, -0.62)
        _prism_yz(vb, yellow_m, x0, x1, fender_yz, bevel=0.032, segs=2, name="S3_FenderArch", smooth=True)
        # Round chrome-rimmed headlamp on front fender face
        hx = s * 0.94
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.130, radius2=0.130, depth=0.05)
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(hx, 4.94, 0.88), verts=bm.verts)
        me = bpy.data.meshes.new("S3_HeadRim")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("S3_HeadRim", me), mats["chrome"])
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.100, radius2=0.100, depth=0.04)
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(hx, 4.962, 0.88), verts=bm.verts)
        me = bpy.data.meshes.new("S3_HeadLens")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("S3_HeadLens", me), mats["head"])
        # Small amber turn pod
        vb.box(mats["amber"], hx - s * 0.16, 4.945, 1.06, 0.11, 0.036, 0.080, bevel=0.012, name="S3_TurnPod")

        # Black rubber wheel-arch flare eyebrows over both front & rear wheels
        x_in = s * (hw - 0.005)
        x_out = s * (hw + 0.022)
        _arch_eyebrow(vb, rub_m, min(x_in, x_out), max(x_in, x_out), axles[1], r_wheel, 0.515, 0.575, segs=12, a0=0.0, a1=math.pi, name="S3_FrontArchFlare")
        _arch_eyebrow(vb, rub_m, min(x_in, x_out), max(x_in, x_out), axles[0], r_wheel, 0.515, 0.575, segs=12, a0=0.24, a1=math.pi - 0.24, name="S3_RearArchFlare")
        # Dark recessed rear wheelhouse backing disc clipped flush at z_floor (0.60) so skirt shows a real wheel well
        bm_ww = bmesh.new()
        ww_pts = []
        for k in range(13):
            ang = 0.24 + (math.pi - 0.48) * k / 12.0
            ww_pts.append((s * (hw + 0.005), axles[0] + math.cos(ang) * 0.525, r_wheel + math.sin(ang) * 0.525))
        verts_ww = [bm_ww.verts.new(p) for p in ww_pts]
        bm_ww.faces.new(verts_ww if s > 0 else list(reversed(verts_ww)))
        bmesh.ops.recalc_face_normals(bm_ww, faces=bm_ww.faces)
        me_ww = bpy.data.meshes.new("S3_RearWellCut")
        bm_ww.to_mesh(me_ww)
        bm_ww.free()
        vb._link(bpy.data.objects.new("S3_RearWellCut", me_ww), mats["wheel_well"])

        # Twin convex front crossing-mirror stalks leaning forward from front fender tips
        vb.rod(yellow_m, (s * 1.06, 4.82, 1.15), (s * 1.14, 5.04, 1.82), 0.026, name="S3_CrossMirArm")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.095)
        bmesh.ops.scale(bm, vec=(1.0, 0.55, 1.0), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(s * 1.14, 5.04, 1.86), verts=bm.verts)
        me = bpy.data.meshes.new("S3_CrossMirror")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("S3_CrossMirror", me), yellow_m, smooth=True)

    # Heavy black steel front & rear bumpers (outer faces exactly at +5.10 and -5.10!)
    vb.box(steel_m, 0.0, 5.03, 0.54, W - 0.06, 0.14, 0.28, bevel=0.018, name="S3_FrontBumper")
    vb.box(steel_m, 0.0, -5.03, 0.56, W - 0.04, 0.14, 0.28, bevel=0.018, name="S3_RearBumper")

    # 3. Split Twin Upright-Raked Windscreen (slim ~11 cm yellow A-pillars!) & West-Coast Mirrors
    for s in (-1, 1):
        vb.box(mats["trim"], s * 0.56, y_cab_f + 0.008, 2.38, 1.02, 0.032, 0.72, bevel=0.008, name="S3_WSFrame")
        vb.box(mats["glass_dark"], s * 0.56, y_cab_f + 0.022, 2.38, 0.92, 0.020, 0.62, bevel=0.004, name="S3_WSGlass")
        vb.rod(mats["trim"], (s * 0.36, y_cab_f + 0.038, 2.08), (s * 0.62, y_cab_f + 0.038, 2.60), 0.022, name="S3_Wiper")
        # Classic side west-coast rectangular mirrors (mounted at front corner clear of cab window)
        vb.rod(mats["trim"], (s * hw, 3.09, 2.52), (s * (hw + 0.22), 3.12, 2.52), 0.024, name="S3_SideMirTop")
        vb.rod(mats["trim"], (s * hw, 3.09, 2.06), (s * (hw + 0.22), 3.12, 2.06), 0.024, name="S3_SideMirBot")
        vb.box(mats["chrome"], s * (hw + 0.23), 3.12, 2.29, 0.068, 0.13, 0.38, bevel=0.010, name="S3_SideMirHead")
    vb.box(mats["trim"], 0.0, y_cab_f + 0.018, 2.38, 0.09, 0.044, 0.74, name="S3_WSDivider")

    # 4. Front & Rear Header Brow Warning Lights (red outer + amber inner) & SCHOOL BUS Header Sign
    for sy, yn in ((1, y_cab_f + 0.015), (-1, y_body_r - 0.015)):
        vb.decal(header_m, (0.0, yn + sy * 0.012, 2.92), "+Y" if sy > 0 else "-Y", 1.24, 0.232, name=f"S3_Header_{'F' if sy > 0 else 'R'}")
        for x_off, lmat in ((0.98, red_warn_m), (0.76, amb_warn_m)):
            for s in (-1, 1):
                lx = s * x_off
                vb.box(rub_m, lx, yn, 2.92, 0.18, 0.042, 0.18, bevel=0.016, name="S3_WarnBezel")
                bm = bmesh.new()
                bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.072, radius2=0.072, depth=0.036)
                bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
                bmesh.ops.translate(bm, vec=(lx, yn + sy * 0.022, 2.92), verts=bm.verts)
                me = bpy.data.meshes.new("S3_WarnLamp")
                bm.to_mesh(me)
                bm.free()
                vb._link(bpy.data.objects.new("S3_WarnLamp", me), lmat)

    # 5. 3 Gloss-Black Horizontal Rub-Rails (lowest breaks cleanly around rear wheel arch [-3.31, -2.19]!) + Bi-Fold Door (-X)
    door_y0, door_y1 = 1.76, 2.60  # generous clean B-pillar before cab window [2.72, 3.04] & clear of front fender (3.14)!
    arch_r0, arch_r1 = axles[0] - 0.56, axles[0] + 0.56
    for rz in (0.81, 1.27, 1.69):
        if rz < 1.0:
            vb.box(rub_m, hw + 0.014, (y_body_r + arch_r0) * 0.5, rz, 0.036, arch_r0 - y_body_r, 0.068, bevel=0.008, name="S3_RubOSRear")
            vb.box(rub_m, hw + 0.014, (arch_r1 + y_cab_f - 0.02) * 0.5, rz, 0.036, (y_cab_f - 0.02) - arch_r1, 0.068, bevel=0.008, name="S3_RubOSMid")
            vb.box(rub_m, -hw - 0.014, (y_body_r + arch_r0) * 0.5, rz, 0.036, arch_r0 - y_body_r, 0.068, bevel=0.008, name="S3_RubNSRear")
            vb.box(rub_m, -hw - 0.014, (arch_r1 + door_y0) * 0.5, rz, 0.036, door_y0 - arch_r1, 0.068, bevel=0.008, name="S3_RubNSMid")
            vb.box(rub_m, -hw - 0.014, (door_y1 + y_cab_f - 0.02) * 0.5, rz, 0.036, (y_cab_f - 0.02) - door_y1, 0.068, bevel=0.008, name="S3_RubNSFront")
        else:
            vb.box(rub_m, hw + 0.014, (y_body_r + y_cab_f - 0.02) * 0.5, rz, 0.036, (y_cab_f - 0.02) - y_body_r, 0.068, bevel=0.008, name="S3_RubOS")
            vb.box(rub_m, -hw - 0.014, (y_body_r + door_y0) * 0.5, rz, 0.036, door_y0 - y_body_r, 0.068, bevel=0.008, name="S3_RubNSRear")
            vb.box(rub_m, -hw - 0.014, (door_y1 + y_cab_f - 0.02) * 0.5, rz, 0.036, (y_cab_f - 0.02) - door_y1, 0.068, bevel=0.008, name="S3_RubNSFront")
        # Rear rub-rail ties
        vb.box(rub_m, -0.82, y_body_r - 0.012, rz, 0.78, 0.032, 0.068, bevel=0.008, name="S3_RubRearL")
        vb.box(rub_m, 0.82, y_body_r - 0.012, rz, 0.78, 0.032, 0.068, bevel=0.008, name="S3_RubRearR")

    # Side lettering clearly between top rub-rail (1.72) and windows (2.08) (aspect 12:1 -> 3.36 x 0.28)
    vb.decal(side_txt_m, (-hw - 0.016, -1.55, 1.90), "-X", 3.36, 0.28, name="S3_SideTxtNS")
    vb.decal(side_txt_m, (hw + 0.016, -1.20, 1.90), "+X", 3.36, 0.28, name="S3_SideTxtOS")

    # 8 square-cornered sliding school-bus side windows with upper sash rails
    n_sw = 8
    y_sw_r, y_sw_f = -4.64, 1.62
    win_step = (y_sw_f - y_sw_r) / n_sw
    for s in (-1, 1):
        for k in range(n_sw):
            wy = y_sw_r + (k + 0.5) * win_step
            vb.box(mats["trim"], s * (hw + 0.006), wy, 2.41, 0.024, win_step - 0.08, 0.68, bevel=0.006, name="S3_WinFrame")
            vb.box(mats["glass"], s * (hw + 0.016), wy, 2.41, 0.016, win_step - 0.14, 0.60, name="S3_WinGlass")
            vb.box(mats["trim"], s * (hw + 0.024), wy, 2.48, 0.014, win_step - 0.12, 0.026, name="S3_WinSash")
        # Cab side window beside windscreen (clean 12 cm B-pillar from door, 11 cm A-pillar from corner)
        cab_wy = 2.88
        vb.box(mats["trim"], s * (hw + 0.006), cab_wy, 2.41, 0.024, 0.32, 0.68, bevel=0.006, name="S3_CabWinFrame")
        vb.box(mats["glass"], s * (hw + 0.016), cab_wy, 2.41, 0.016, 0.26, 0.60, name="S3_CabWin")
    # Extra offside window where nearside door sits
    vb.box(mats["trim"], hw + 0.006, 2.18, 2.41, 0.024, 0.72, 0.68, bevel=0.006, name="S3_ExtraWinFrameOS")
    vb.box(mats["glass"], hw + 0.016, 2.18, 2.41, 0.016, 0.66, 0.60, name="S3_ExtraWinOS")

    # Nearside bi-fold glazed passenger door (top 2.75 aligns cleanly with all side windows; flush bottom sill)
    dcy = (door_y0 + door_y1) * 0.5
    dw = door_y1 - door_y0
    vb.box(mats["trim"], -hw - 0.008, dcy, 1.685, 0.032, dw, 2.13, bevel=0.008, name="S3_DoorFrame")
    # Clean horizontal center divider matching top rub-rail line (z=1.69) + slim center bi-fold seam
    vb.box(mats["trim"], -hw - 0.026, dcy, 1.69, 0.018, dw - 0.04, 0.068, name="S3_DoorMidBar")
    vb.box(mats["trim"], -hw - 0.026, dcy, 1.685, 0.018, 0.042, 2.08, name="S3_DoorCenterSeam")
    # Lower aluminum anti-slip step threshold lip flush with body bottom (z=0.62)
    vb.box(mats["chrome"], -hw - 0.020, dcy, 0.64, 0.028, dw - 0.04, 0.04, name="S3_DoorThreshold")
    for sl in (-1, 1):
        ly = dcy + sl * (dw * 0.24)
        vb.box(mats["glass"], -hw - 0.020, ly, 2.21, 0.016, dw * 0.38, 0.96, name="S3_DoorGlassTop")
        vb.box(mats["glass"], -hw - 0.020, ly, 1.22, 0.016, dw * 0.38, 0.80, name="S3_DoorGlassBot")

    # 6. Folding Red Octagonal STOP Sign Arm deployed perpendicular on offside (+X) driver/traffic side
    # Moving STOP arm opposite the nearside (-X) boarding door matches HK RHD traffic & clears door clutter!
    stop_m.use_backface_culling = True
    vb.box(mats["trim"], hw + 0.030, 2.86, 1.56, 0.06, 0.14, 0.18, bevel=0.008, name="S3_StopHinge")
    vb.rod(mats["trim"], (hw + 0.04, 2.86, 1.56), (hw + 0.26, 2.86, 1.56), 0.026, name="S3_StopArm")
    bm_oct = bmesh.new()
    bmesh.ops.create_cone(bm_oct, cap_ends=True, cap_tris=False, segments=8, radius1=0.195, radius2=0.195, depth=0.018)
    bmesh.ops.rotate(bm_oct, matrix=Matrix.Rotation(math.pi / 8.0, 3, "Z"), verts=bm_oct.verts)
    bmesh.ops.rotate(bm_oct, matrix=Matrix.Rotation(math.pi / 2.0, 3, "X"), verts=bm_oct.verts)
    bmesh.ops.translate(bm_oct, vec=(hw + 0.26, 2.86, 1.56), verts=bm_oct.verts)
    me_oct = bpy.data.meshes.new("S3_StopCore")
    bm_oct.to_mesh(me_oct)
    bm_oct.free()
    vb._link(bpy.data.objects.new("S3_StopCore", me_oct), stop_red_m)
    vb.decal(stop_m, (hw + 0.26, 2.874, 1.56), "+Y", 0.42, 0.42, name="S3_StopDecalF")
    vb.decal(stop_m, (hw + 0.26, 2.846, 1.56), "-Y", 0.42, 0.42, name="S3_StopDecalR")

    # 7. Rear Emergency Exit Door, Twin Red Brake Lamps & License Plates
    vb.box(mats["trim"], 0.0, y_body_r - 0.006, 1.58, 0.86, 0.018, 1.88, name="S3_EmDoorSeam")
    vb.box(yellow_m, 0.0, y_body_r - 0.010, 1.58, 0.81, 0.016, 1.82, name="S3_EmDoorPanel")
    vb.box(mats["glass"], 0.0, y_body_r - 0.018, 2.18, 0.64, 0.016, 0.52, name="S3_EmWinTop")
    vb.box(mats["glass"], 0.0, y_body_r - 0.018, 1.24, 0.64, 0.016, 0.46, name="S3_EmWinBot")
    vb.box(mats["chrome"], -0.30, y_body_r - 0.024, 1.66, 0.05, 0.022, 0.16, name="S3_EmLatch")

    for s in (-1, 1):
        vb.box(mats["glass"], s * 0.82, y_body_r - 0.014, 2.34, 0.56, 0.020, 0.56, name="S3_RearCornerWin")
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.095, radius2=0.095, depth=0.036)
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(s * 0.86, y_body_r - 0.020, 1.94), verts=bm.verts)
        me = bpy.data.meshes.new("S3_RearBrake")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new("S3_RearBrake", me), mats["tail"])
        vb.box(mats["amber"], s * 0.86, y_body_r - 0.020, 1.50, 0.14, 0.028, 0.12, bevel=0.010, name="S3_RearTurn")
        vb.box(mats["white_lamp"], s * 0.86, y_body_r - 0.020, 1.04, 0.12, 0.028, 0.10, bevel=0.008, name="S3_RearRev")

    vb.decal(pf_m, (0.0, 5.106, 0.54), "+Y", 0.50, 0.156, name="S3_FrontPlate")
    vb.decal(pr_m, (0.0, -5.106, 0.56), "-Y", 0.50, 0.156, name="S3_RearPlate")

    # Underbody chassis rails & matched full-width track gunmetal steel wheels centered inside arches!
    vb.box(mats["wheel_well"], 0.0, -0.35, 0.52, W * 0.72, 8.80, 0.24, name="S3_Chassis")
    vb.wheel_pair(mats, hw, axles[1], r_wheel, w_wheel, spoke_count=6, rim_mat=rim_m)
    vb.wheel_pair(mats, hw, axles[0], r_wheel, w_wheel, spoke_count=6, rim_mat=rim_m)

    return vb.join_all("Mock_S3"), (L, W, H)


# ---------------------------------------------------------------------------
# Public Entrypoints
# ---------------------------------------------------------------------------
def build_sightseeing(col, variant, mats):
    if variant == "o1":
        return _build_o1_harbourview(col, mats)
    if variant == "o2":
        return _build_o2_skydeck(col, mats)
    if variant == "o3":
        return _build_o3_pagoda_trolley(col, mats)
    raise ValueError(f"Unknown Sightseeing variant: {variant}")


def build_schoolbus(col, variant, mats):
    if variant == "s1":
        return _build_s1_nanny_van(col, mats)
    if variant == "s2":
        return _build_s2_school_coach(col, mats)
    if variant == "s3":
        return _build_s3_us_schoolbus(col, mats)
    raise ValueError(f"Unknown School Bus variant: {variant}")
