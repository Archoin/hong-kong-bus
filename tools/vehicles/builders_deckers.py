"""Category 2 (MeowBus: k1-k3) and Category 3 (BoroughBus: b1-b3) 3D mock builders.

Ownership:
  - k1: HK Classic Red Pulse Double-Decker (perfected v3 — preserve!)
  - k2: HK 1980s "Hot Dog" Non-A/C MeowBus (Phase 4, ref kmb_hotdog_s3bl_2024.jpg)
  - k3: World London-Style Half-Cab Rear-Platform Red Decker (Phase 4)
  - b1: HK Harbour Ribbon Double-Decker (perfected v3 — preserve!)
  - b2: HK 10.4m Twin-Axle Hillside Single-Decker (Phase 4, ref citybus_single_2026.jpg)
  - b3: Imaginative Neo-Tokyo Bullet-Nose Cyber-Liner (Phase 4)
"""
import math

import bpy
import bmesh
from mathutils import Matrix

from geom import (
    DECALS,
    HullProfile,
    VehicleBuilder,
    make_decal_mat,
    make_mat,
)


def _build_hk_decker_v3(col, variant, mats):
    vb = VehicleBuilder(col)
    specs = {
        "k1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#b61c24", roof="#cfd5dc", skirt="#9a161d", accent="#e4e6e8",
                   visor="#14181e", led="led_k1.png", emblem="emblem_meow_red.png", emblem_side="emblem_meow_red.png",
                   ad=None, pf="plate_k1_f.png", pr="plate_k1_r.png",
                   style="pulse_chevron", head_style="vertical_twin"),
        "b1": dict(L=12.00, W=2.52, H=4.36, axles=[-3.92, -2.52, 3.56], r=0.50,
                   body="#f2be1a", roof="#eef0ea", skirt="#1854a8", accent="#d8362e",
                   visor="#151920", led="led_b1.png", emblem="emblem_borough_navy_front.png", emblem_side="emblem_borough_yellow.png",
                   ad=None, pf="plate_b1_f.png", pr="plate_b1_r.png",
                   style="harbour_ribbon", head_style="horiz_pod"),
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

    z_lo_bot, z_lo_top = 1.14, 2.20
    z_hi_bot, z_hi_top = 2.88, H - 0.40
    z_belt_c = (z_lo_top + z_hi_bot) * 0.5
    z_crown_b = H - 0.36
    hw_front = hw * 0.94
    hw_rear = hw * 0.96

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

    vb.box(roof_m, 0, -0.05, H - 0.025, W * 0.84, L - 0.56, 0.09, bevel=0.035, name="RoofCap")
    vb.box(mats["silver_roof"], 0, -1.65, H + 0.08, W * 0.66, L * 0.28, 0.17, bevel=0.05, name="RoofACPod")

    n_win = 8
    y_win_r = y_st_r + 0.06
    y_win_f = y_st_f - 0.02
    bay_ys = [y_win_r + (y_win_f - y_win_r) * i / n_win for i in range(n_win + 1)]
    bay_w = bay_ys[1] - bay_ys[0]

    fd_idx, md_idx = n_win - 1, 4
    fd_y0, fd_y1 = bay_ys[fd_idx] + 0.04, bay_ys[fd_idx + 1] - 0.04
    md_y0, md_y1 = bay_ys[md_idx] + 0.04, bay_ys[md_idx + 1] - 0.04
    front_door_y = (fd_y0 + fd_y1) * 0.5
    mid_door_y = (md_y0 + md_y1) * 0.5
    side_led_idx = fd_idx - 1
    side_led_y = (bay_ys[side_led_idx] + bay_ys[side_led_idx + 1]) * 0.5
    side_led_w = min(1.06, bay_w - 0.16)
    emb_os_y = (bay_ys[-2] + bay_ys[-1]) * 0.5

    if sp["style"] == "pulse_chevron":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.44, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="LowerSkirt")
        ns_stripe_end = bay_ys[side_led_idx] - 0.06
        os_stripe_end = bay_ys[-2] - 0.12
        for z_s, h_s, nm in ((z_belt_c + 0.055, 0.044, "BeltStripe1"), (z_belt_c - 0.035, 0.028, "BeltStripe2")):
            vb.conformal_side_strip(accent_m, hull_prof, -1, y_win_r, ns_stripe_end, z_s - h_s / 2, z_s + h_s / 2, x_off=0.007, name=f"{nm}_NS")
            vb.conformal_side_strip(accent_m, hull_prof, +1, y_win_r, os_stripe_end, z_s - h_s / 2, z_s + h_s / 2, x_off=0.007, name=f"{nm}_OS")
    elif sp["style"] == "harbour_ribbon":
        vb.conformal_wrap(skirt_m, hull_prof, -hl, hl, z0, z0 + 0.64, x_off=0.006, z_mids=(z0 + 0.34,), bevel=0.006, name="CobaltSkirt")
        vb.conformal_wrap(accent_m, hull_prof, -hl, hl, z0 + 0.65, z0 + 0.77, x_off=0.008, wrap_front=True, wrap_rear=False, bevel=0.004, name="CoralRibbon")
        vb.conformal_wrap(skirt_m, hull_prof, -hl, bay_ys[1], z0 + 0.64, z_crown_b, x_off=0.005, wrap_front=False, wrap_rear=True, bevel=0.004, name="RearCobaltBlock")

    for s in (-1, 1):
        vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, y_win_f, z_hi_bot, z_hi_top, x_off=0.011, name="UpperGlazing")
        for i in range(n_win + 1):
            wy = bay_ys[i]
            vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_hi_bot - 0.01, z_hi_top + 0.01, x_off=0.015, name="UpperMullion")
        z_vr = z_hi_bot + (z_hi_top - z_hi_bot) * 0.72
        vb.conformal_side_strip(mats["trim"], hull_prof, s, y_win_r, y_win_f, z_vr - 0.013, z_vr + 0.013, x_off=0.014, name="UpperVentBar")

        if s > 0:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, y_win_r, y_win_f, z_lo_bot, z_lo_top, x_off=0.011, name="LowerGlazingOS")
            for i in range(n_win + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="LowerMullionOS")
        else:
            for seg_a, seg_b in ((0, md_idx), (md_idx + 1, fd_idx)):
                if seg_b > seg_a:
                    vb.conformal_side_strip(mats["glass"], hull_prof, s, bay_ys[seg_a], bay_ys[seg_b], z_lo_bot, z_lo_top, x_off=0.011, name="LowerGlazingNS")
                    for i in range(seg_a, seg_b + 1):
                        wy = bay_ys[i]
                        vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.036, wy + 0.036, z_lo_bot - 0.01, z_lo_top + 0.01, x_off=0.015, name="LowerMullionNS")

    visor_w = hw_front * 1.90
    vb.box(visor_m, 0, hl - 0.01, (z_lo_bot + z_hi_top) * 0.5, visor_w, 0.045, z_hi_top - z_lo_bot + 0.04, bevel=0.018, name="FrontVisorFrame")
    vb.box(mats["glass"], 0, hl + 0.014, (z_hi_bot + z_hi_top) * 0.5, visor_w - 0.10, 0.025, z_hi_top - z_hi_bot - 0.02, bevel=0.008, name="UpperWindscreen")
    vb.box(mats["glass_dark"], 0, hl + 0.014, (z_lo_bot + z_lo_top) * 0.5, visor_w - 0.10, 0.025, z_lo_top - z_lo_bot - 0.02, bevel=0.008, name="LowerWindscreen")
    vb.decal(led_m, (0, hl + 0.028, z_belt_c), "+Y", visor_w - 0.16, 0.36, name="FrontLED")

    vb.box(mats["trim"], -hw - 0.008, side_led_y, z_belt_c, 0.020, side_led_w + 0.05, 0.30, bevel=0.005, name="SideLEDFrame")
    vb.decal(led_m, (-hw - 0.020, side_led_y, z_belt_c), "-X", side_led_w, 0.25, name="SideLED")

    fb_w, rb_w = hw_front * 2.02, hw_rear * 2.02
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
        else:
            vb.box(visor_m, hx, hl + 0.006, z_hl, 0.38, 0.045, 0.20, bevel=0.016, name="RectPod")
            vb.box(mats["head"], hx - s * 0.04, hl + 0.030, z_hl, 0.23, 0.024, 0.13, bevel=0.012, name="RectHead")
            vb.box(mats["amber"], hx + s * 0.125, hl + 0.030, z_hl, 0.085, 0.024, 0.13, bevel=0.010, name="RectInd")

    vb.decal(emb_f_m, (0, hl + 0.018, z_hl), "+Y", 0.96, 0.28, name="FrontEmblem")
    vb.decal(emb_s_m, (-hw - 0.014, front_door_y, z_belt_c), "-X", min(1.14, bay_w - 0.12), 0.33, name="SideEmblemL")
    vb.decal(emb_s_m, (hw + 0.014, emb_os_y, z_belt_c), "+X", min(1.18, bay_w - 0.10), 0.34, name="SideEmblemR")

    vb.decal(pf_m, (0, hl + 0.110, z0 + 0.16), "+Y", 0.54, 0.155, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.105, z0 + 0.16), "-Y", 0.54, 0.155, name="RearPlate")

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

    vb.box(mats["glass"], 0, -hl - 0.008, (z_hi_bot + z_hi_top) * 0.5, hw_rear * 1.54, 0.032, (z_hi_top - z_hi_bot) * 0.88, bevel=0.012, name="RearUpperGlass")
    vb.decal(led_m, (0, -hl - 0.028, (z_hi_bot + z_hi_top) * 0.5), "-Y", 0.96, 0.24, name="RearLED")

    z_rbot, z_rtop = 0.84, 1.56
    z_rmid = (z_rbot + z_rtop) * 0.5
    for k in range(7):
        lz = z_rbot + 0.03 + (z_rtop - z_rbot - 0.06) * k / 6
        vb.box(mats["grille"], 0, -hl - 0.008, lz, hw_rear * 1.24, 0.028, 0.048, name="RearLouver")
    for s in (-1, 1):
        tx = s * hw_rear * 0.80
        vb.box(mats["trim"], tx, -hl - 0.008, z_rmid, 0.18, 0.036, z_rtop - z_rbot, bevel=0.012, name="TailCluster")
        vb.box(mats["tail"], tx, -hl - 0.026, z_rtop - 0.16, 0.12, 0.020, 0.22, bevel=0.008, name="TailRed")
        vb.box(mats["amber"], tx, -hl - 0.026, z_rmid - 0.05, 0.12, 0.020, 0.15, bevel=0.008, name="TailAmber")
        vb.box(mats["white_lamp"], tx, -hl - 0.026, z_rbot + 0.11, 0.12, 0.020, 0.11, bevel=0.008, name="TailRev")
        vb.box(mats["tail"], tx, -hl - 0.008, z_hi_bot - 0.06, 0.14, 0.026, 0.065, bevel=0.008, name="HighBrake")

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
# Local Sculptural Helpers (phase 4 variants k2, k3, b2, b3)
# ---------------------------------------------------------------------------
def _prism_yz(vb, mat, x0, x1, yz_pts, bevel=0.0, segs=1, name="PrismYZ", smooth=False):
    """Extrude a 2D polygon in the (y, z) plane from x0 to x1."""
    bm = bmesh.new()
    v0 = [bm.verts.new((x0, y, z)) for y, z in yz_pts]
    v1 = [bm.verts.new((x1, y, z)) for y, z in yz_pts]
    n = len(yz_pts)
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    return vb._link(obj, mat, bevel=bevel, segs=segs, smooth=smooth)


def _cyl_y(vb, mat, cx, cy, cz, r, depth, segs=18, bevel=0.0, name="CylY"):
    """Create a cylinder oriented along the Y axis (front/rear lamps & bezels)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=depth)
    bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    return vb._link(obj, mat, bevel=bevel, segs=1)


def _arch_eyebrow(vb, mat, x_in, x_out, cy, cz, r_in, r_out, segs=10, a0=0.0, a1=math.pi, name="Arch"):
    """Create a curved wheel-arch eyebrow lip above a tire."""
    bm = bmesh.new()
    inner_a, inner_b, outer_a, outer_b = [], [], [], []
    for k in range(segs + 1):
        ang = a0 + (a1 - a0) * k / segs
        ca, sa = math.cos(ang), math.sin(ang)
        inner_a.append(bm.verts.new((x_in, cy + ca * r_in, cz + sa * r_in)))
        inner_b.append(bm.verts.new((x_out, cy + ca * r_in, cz + sa * r_in)))
        outer_a.append(bm.verts.new((x_in, cy + ca * r_out, cz + sa * r_out)))
        outer_b.append(bm.verts.new((x_out, cy + ca * r_out, cz + sa * r_out)))
    for k in range(segs):
        bm.faces.new((inner_a[k], outer_a[k], outer_a[k + 1], inner_a[k + 1]))
        bm.faces.new((inner_b[k], inner_b[k + 1], outer_b[k + 1], outer_b[k]))
        bm.faces.new((outer_a[k], outer_b[k], outer_b[k + 1], outer_a[k + 1]))
        bm.faces.new((inner_a[k], inner_a[k + 1], inner_b[k + 1], inner_b[k]))
    bm.faces.new((inner_a[0], inner_b[0], outer_b[0], outer_a[0]))
    bm.faces.new((inner_a[-1], outer_a[-1], outer_b[-1], inner_b[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    return vb._link(obj, mat)


def _framed_window_side(vb, frame_m, gasket_m, glass_m, side, x_surf, y0, y1, z0, z1,
                        vent_frac=0.66, frame_t=0.036, name="Win"):
    """Individual framed vintage bus window with rubber gasket, silver frame, and half-drop vent bar."""
    yc = (y0 + y1) * 0.5
    zc = (z0 + z1) * 0.5
    w = y1 - y0
    h = z1 - z0
    if gasket_m is not None:
        vb.box(gasket_m, x_surf + side * 0.005, yc, zc, 0.016, w + 0.034, h + 0.034, name=f"{name}_Gasket")
    vb.box(glass_m, x_surf + side * 0.011, yc, zc, 0.014, max(0.08, w - frame_t * 1.4), max(0.08, h - frame_t * 1.4), name=f"{name}_Glass")
    # Crisp perimeter aluminum bars
    vb.box(frame_m, x_surf + side * 0.017, yc, z1 - frame_t * 0.45, 0.016, w, frame_t, name=f"{name}_Top")
    vb.box(frame_m, x_surf + side * 0.017, yc, z0 + frame_t * 0.45, 0.016, w, frame_t, name=f"{name}_Bot")
    vb.box(frame_m, x_surf + side * 0.017, y0 + frame_t * 0.45, zc, 0.016, frame_t, h, name=f"{name}_Rear")
    vb.box(frame_m, x_surf + side * 0.017, y1 - frame_t * 0.45, zc, 0.016, frame_t, h, name=f"{name}_Front")
    if vent_frac is not None:
        zv = z0 + h * vent_frac
        vb.box(frame_m, x_surf + side * 0.019, yc, zv, 0.018, w - frame_t, frame_t * 0.92, name=f"{name}_Vent")


def _bifold_door(vb, frame_m, body_m, glass_m, skirt_m, x_surf, y0, y1, z0, z1, name="Door"):
    """Authentic 1980s bi-fold bus door (upper glazed panes + painted lower panels)."""
    yc = (y0 + y1) * 0.5
    w = y1 - y0
    zc = (z0 + z1) * 0.5
    h = z1 - z0
    vb.box(frame_m, x_surf - 0.004, yc, zc, 0.028, w, h, name=f"{name}_Frame")
    leaf_w = (w - 0.10) * 0.5
    z_split = z0 + h * 0.42
    for sl in (-1, 1):
        ly = yc + sl * (leaf_w * 0.5 + 0.018)
        vb.box(body_m, x_surf - 0.012, ly, (z0 + z_split) * 0.5 + 0.02, 0.020, leaf_w - 0.02, z_split - z0 - 0.04, name=f"{name}_Low")
        vb.box(skirt_m, x_surf - 0.015, ly, z0 + 0.17, 0.020, leaf_w - 0.02, 0.24, name=f"{name}_Skirt")
        vb.box(glass_m, x_surf - 0.013, ly, (z_split + z1) * 0.5 - 0.02, 0.018, leaf_w - 0.05, z1 - z_split - 0.10, name=f"{name}_Glass")


def _louver_panel(vb, rec_m, slat_m, side, x_surf, y0, y1, z0, z1, n_slats=7, name="Louver"):
    yc = (y0 + y1) * 0.5
    zc = (z0 + z1) * 0.5
    w = y1 - y0
    h = z1 - z0
    vb.box(rec_m, x_surf + side * 0.005, yc, zc, 0.016, w, h, name=f"{name}_Rec")
    for k in range(n_slats):
        lz = z0 + 0.04 + (h - 0.08) * k / max(1, n_slats - 1)
        vb.box(slat_m, x_surf + side * 0.013, yc, lz, 0.018, w - 0.06, 0.026, name=f"{name}_Slat")


# ---------------------------------------------------------------------------
# k2: HK Heritage — 1980s "Hot Dog" Non-A/C MeowBus
# Ref: docs/research/vehicles/kmb_hotdog_s3bl_2024.jpg (S3BL438 / FU6538, 2024-06-10)
# ---------------------------------------------------------------------------
def _build_k2_hotdog(col, mats):
    vb = VehicleBuilder(col)
    L, W, H = 11.00, 2.48, 4.34
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.34
    axles = [-3.52, -2.18, 3.24]
    r = 0.49

    beige_m = make_mat("k2_Beige", "#e4cb7e", rough=0.30, coat=0.62)
    red_m = make_mat("k2_Crimson", "#9e1c22", rough=0.28, coat=0.72)
    cream_m = make_mat("k2_Cream", "#f0e2b2", rough=0.32, coat=0.50)
    alu_m = make_mat("k2_AluFrame", "#cdd3d8", rough=0.28, metal=0.78)
    rubber_m = make_mat("k2_Gasket", "#1e2126", rough=0.78, metal=0.05)
    led_m = make_decal_mat("k2_LED", DECALS / "led_k2.png", emit_day=0.45, emit_night=2.2, fallback_hex="#181818", alpha=False)
    emb_m = make_decal_mat("k2_Emb", DECALS / "emblem_meow_vintage.png", rough=0.30, fallback_hex="#e4cb7e", alpha=True)
    ad_m = make_decal_mat("k2_Ad", DECALS / "ad_moonmug.png", rough=0.28, fallback_hex="#203048", alpha=False)
    pf_m = make_decal_mat("k2_PF", DECALS / "plate_k2_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("k2_PR", DECALS / "plate_k2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    # Boxy 1980s hull with authentic softly domed crown roof (no rooftop A/C pod)
    z_dome_b = 4.14
    y_sr, y_sf = -hl + 0.16, hl - 0.14
    hull_stations = [
        (-hl, [(0.0, z0 + 0.04), (hw * 0.94, z0 + 0.04), (hw * 0.97, z0 + 0.26), (hw * 0.97, z_dome_b - 0.04), (hw * 0.88, H - 0.08), (hw * 0.56, H - 0.04), (0.0, H - 0.02)]),
        (y_sr, [(0.0, z0), (hw * 0.99, z0), (hw, z0 + 0.26), (hw, z_dome_b), (hw * 0.92, H - 0.05), (hw * 0.60, H - 0.015), (0.0, H)]),
        (y_sf, [(0.0, z0), (hw * 0.99, z0), (hw, z0 + 0.26), (hw, z_dome_b), (hw * 0.92, H - 0.05), (hw * 0.60, H - 0.015), (0.0, H)]),
        (hl, [(0.0, z0 + 0.04), (hw * 0.95, z0 + 0.04), (hw * 0.97, z0 + 0.26), (hw * 0.97, z_dome_b - 0.04), (hw * 0.88, H - 0.08), (hw * 0.56, H - 0.04), (0.0, H - 0.02)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(beige_m, hull_stations, bevel=0.024, segs=2, name="k2_Hull")

    # Crimson rounded heritage dome roof cap & subtle cream fillet accent (per S3BL438 photo)
    roof_stations = [
        (-hl - 0.004, [(0.0, z_dome_b - 0.02), (hw * 0.975, z_dome_b - 0.02), (hw * 0.89, H - 0.072), (hw * 0.56, H - 0.032), (0.0, H - 0.012)]),
        (y_sr, [(0.0, z_dome_b + 0.01), (hw * 1.006, z_dome_b + 0.01), (hw * 0.926, H - 0.042), (hw * 0.60, H - 0.007), (0.0, H + 0.008)]),
        (y_sf, [(0.0, z_dome_b + 0.01), (hw * 1.006, z_dome_b + 0.01), (hw * 0.926, H - 0.042), (hw * 0.60, H - 0.007), (0.0, H + 0.008)]),
        (hl + 0.004, [(0.0, z_dome_b - 0.02), (hw * 0.975, z_dome_b - 0.02), (hw * 0.89, H - 0.072), (hw * 0.56, H - 0.032), (0.0, H - 0.012)]),
    ]
    vb.loft(red_m, roof_stations, bevel=0.018, segs=2, name="k2_CrimsonDome")
    vb.conformal_wrap(cream_m, hull_prof, -hl, hl, z_dome_b - 0.055, z_dome_b + 0.002, x_off=0.005, bevel=0.0, name="k2_CreamFillet")
    # Two subtle non-A/C heritage pop-up roof hatch vents (flat, no A/C pod)
    for hy in (-2.4, 2.2):
        vb.box(cream_m, 0.0, hy, H + 0.016, 0.72, 0.62, 0.030, bevel=0.008, segs=1, name="k2_RoofHatch")

    # Crimson lower valance/skirt split cleanly around the 3 axles (zero wheel clipping)
    for s in (-1, 1):
        for ya, yb in ((-hl + 0.02, -4.08), (-2.96, -2.74), (-1.62, 2.68), (3.80, hl - 0.02)):
            vb.conformal_side_strip(red_m, hull_prof, s, ya, yb, z0, z0 + 0.34, x_off=0.005, inset=0.012, name="k2_SkirtSeg")
        for ay in axles:
            x_in = s * (hw - 0.005)
            x_out = s * (hw + 0.016)
            _arch_eyebrow(vb, rubber_m, min(x_in, x_out), max(x_in, x_out), ay, r, r + 0.015, r + 0.072, segs=10, name="k2_Arch")

    # Heritage painted crimson bumpers with black rubbing strip & plates
    vb.box(red_m, 0, hl + 0.048, z0 + 0.11, hw * 1.98, 0.12, 0.22, bevel=0.018, segs=1, name="k2_FrontBumper")
    vb.box(rubber_m, 0, hl + 0.088, z0 + 0.20, hw * 1.99, 0.055, 0.048, name="k2_FBumpTrim")
    vb.box(red_m, 0, -hl - 0.046, z0 + 0.11, hw * 1.98, 0.12, 0.22, bevel=0.018, segs=1, name="k2_RearBumper")
    vb.box(rubber_m, 0, -hl - 0.086, z0 + 0.20, hw * 1.99, 0.055, 0.048, name="k2_RBumpTrim")
    # Aspect 3.200 exact
    vb.decal(pf_m, (0, hl + 0.112, z0 + 0.105), "+Y", 0.54, 0.169, name="k2_FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.110, z0 + 0.105), "-Y", 0.54, 0.169, name="k2_RearPlate")

    # Front Face: split upper/lower windscreens + recessed roller blind + cooling louvers + round lamps
    y_fr = hl
    # Upper split windscreen (z = 2.94 -> 3.90), outer slim beige A-pillars (~0.15m)
    uw_w = hw * 1.94 - 0.30  # ~2.11m
    vb.box(rubber_m, 0, y_fr + 0.008, 3.42, uw_w + 0.07, 0.028, 1.00, name="k2_UpScreenGasket")
    for s in (-1, 1):
        px = s * (uw_w * 0.25 + 0.02)
        pw = uw_w * 0.5 - 0.04
        vb.box(mats["glass"], px, y_fr + 0.016, 3.42, pw, 0.020, 0.92, name="k2_UpPane")
        vb.box(rubber_m, px, y_fr + 0.024, 3.58, pw, 0.016, 0.036, name="k2_UpTransom")
    vb.box(rubber_m, 0, y_fr + 0.022, 3.42, 0.068, 0.028, 0.98, name="k2_UpCenterDiv")

    # Recessed linen destination roller blind box at mid-beltline (aspect 4.571 exact: 1.554 x 0.340)
    vb.box(rubber_m, 0, y_fr + 0.006, 2.55, 1.66, 0.036, 0.45, name="k2_BlindBox")
    vb.box(alu_m, 0, y_fr + 0.018, 2.77, 1.66, 0.018, 0.026, name="k2_BlindTrimT")
    vb.box(alu_m, 0, y_fr + 0.018, 2.33, 1.66, 0.018, 0.026, name="k2_BlindTrimB")
    vb.decal(led_m, (0, y_fr + 0.028, 2.55), "+Y", 1.554, 0.340, name="k2_FrontLED")

    # Lower split windscreen (z = 1.32 -> 2.16)
    lw_w = uw_w
    vb.box(rubber_m, 0, y_fr + 0.008, 1.74, lw_w + 0.07, 0.028, 0.88, name="k2_LoScreenGasket")
    for s in (-1, 1):
        px = s * (lw_w * 0.25 + 0.02)
        pw = lw_w * 0.5 - 0.04
        vb.box(mats["glass_dark"], px, y_fr + 0.016, 1.74, pw, 0.020, 0.80, name="k2_LoPane")
    # Driver (+X) upper hinged vent transom observed on S3BL438 photo
    vb.box(rubber_m, lw_w * 0.25 + 0.02, y_fr + 0.024, 1.88, lw_w * 0.5 - 0.04, 0.022, 0.040, name="k2_DrvVentBar")
    vb.box(rubber_m, 0, y_fr + 0.022, 1.74, 0.068, 0.028, 0.86, name="k2_LoCenterDiv")
    # Twin heritage wipers (left pivots near top, right pivots near bottom per photo)
    vb.rod(rubber_m, (-0.32, y_fr + 0.032, 2.10), (-0.56, y_fr + 0.032, 1.48), 0.022, name="k2_WiperL")
    vb.rod(rubber_m, (0.36, y_fr + 0.032, 1.36), (0.62, y_fr + 0.032, 1.86), 0.022, name="k2_WiperR")

    # 2x4 cooling louver slots above main radiator grille (per S3BL438 photo)
    for cx_l in (-0.18, 0.18):
        for k in range(4):
            lz = 1.02 + k * 0.062
            vb.box(mats["grille"], cx_l, y_fr + 0.008, lz, 0.30, 0.018, 0.026, name="k2_UpperSlot")

    # Front-left cheek vintage emblem (aspect 3.429 exact: 0.583 x 0.170)
    vb.decal(emb_m, (-0.78, y_fr + 0.012, 1.14), "+Y", 0.583, 0.170, name="k2_FrontEmb")

    # Classic black full-width lower radiator grille + twin round chrome-bezel headlamps + amber corner indicators
    vb.box(rubber_m, 0, y_fr + 0.008, 0.81, hw * 1.84, 0.038, 0.32, name="k2_GrilleBand")
    vb.box(mats["grille"], 0, y_fr + 0.022, 0.81, 0.96, 0.022, 0.27, name="k2_GrilleRecess")
    for k in range(5):
        gz = 0.70 + k * 0.055
        vb.box(alu_m if k == 2 else mats["trim"], 0, y_fr + 0.034, gz, 0.92, 0.014, 0.020, name="k2_GrilleSlat")
    for s in (-1, 1):
        hx = s * 0.68
        _cyl_y(vb, mats["chrome"], hx, y_fr + 0.028, 0.81, 0.118, 0.034, segs=18, name="k2_HeadBezel")
        _cyl_y(vb, mats["head"], hx, y_fr + 0.042, 0.81, 0.094, 0.018, segs=18, name="k2_HeadLens")
        ix = s * 0.97
        vb.box(mats["amber"], ix, y_fr + 0.034, 0.86, 0.13, 0.022, 0.11, name="k2_IndAmber")
        vb.box(mats["white_lamp"], ix, y_fr + 0.034, 0.75, 0.13, 0.022, 0.08, name="k2_IndPark")

    # Individual silver-framed half-drop windows along both flanks with custard-beige structural pillars
    y_ur, y_uf = -5.16, 5.14
    n_up = 6
    up_step = (y_uf - y_ur) / n_up
    for s in (-1, 1):
        for i in range(n_up):
            ya = y_ur + i * up_step + 0.09
            yb = y_ur + (i + 1) * up_step - 0.09
            _framed_window_side(vb, alu_m, rubber_m, mats["glass"], s, s * hw, ya, yb, 2.98, 3.90, vent_frac=0.62, name="k2_UpWin")

    # Lower deck nearside (-X): rear louvers, 3 bays, mid bi-fold door, 2 bays, front-arch bay, front bi-fold door
    _louver_panel(vb, mats["grille"], mats["trim"], -1, -hw, -5.22, -4.62, 0.92, 1.88, n_slats=8, name="k2_SideLouverNS")
    for ya, yb in ((-4.38, -3.52), (-3.32, -2.46), (-2.26, -1.42), (0.14, 1.20), (1.40, 2.46), (2.82, 3.60)):
        _framed_window_side(vb, alu_m, rubber_m, mats["glass"], -1, -hw, ya, yb, 1.24, 2.14, vent_frac=0.64, name="k2_LoWinNS")
    _bifold_door(vb, rubber_m, beige_m, mats["glass"], red_m, -hw, -1.18, -0.14, 0.42, 2.18, name="k2_MidDoor")
    _bifold_door(vb, rubber_m, beige_m, mats["glass"], red_m, -hw, 3.92, 4.96, 0.42, 2.18, name="k2_FrontDoor")

    # Lower deck offside (+X): 6 evenly distributed passenger bays aligned with upper deck rhythm + driver cab window
    _louver_panel(vb, mats["grille"], mats["trim"], +1, hw, -5.22, -4.62, 0.92, 1.88, n_slats=8, name="k2_SideLouverOS")
    for ya, yb in ((-4.42, -3.25), (-3.07, -1.90), (-1.72, -0.55), (-0.37, 0.80), (0.98, 2.15), (2.33, 3.50)):
        _framed_window_side(vb, alu_m, rubber_m, mats["glass"], +1, hw, ya, yb, 1.24, 2.14, vent_frac=0.64, name="k2_LoWinOS")
    # Driver cab sliding window (+X)
    _framed_window_side(vb, alu_m, rubber_m, mats["glass"], +1, hw, 3.86, 4.96, 1.24, 2.14, vent_frac=0.68, name="k2_DrvWin")

    # Side beltline banner ads (moonmug 4.800:1 -> 2.784 x 0.580) & vintage MeowBus emblems (3.429:1 -> 1.303 x 0.380)
    for s, ax in ((-1, "-X"), (1, "+X")):
        vb.box(rubber_m, s * (hw + 0.005), -1.10, 2.55, 0.014, 2.84, 0.62, name="k2_AdFrame")
        vb.decal(ad_m, (s * (hw + 0.014), -1.10, 2.55), ax, 2.784, 0.580, name="k2_SideAd")
        vb.decal(emb_m, (s * (hw + 0.013), 3.30, 2.55), ax, 1.303, 0.380, name="k2_SideEmb")

    # Rear fascia: silver-framed wide upper window, rear route blind, vintage radiator grille & round lamps
    y_rr = -hl
    vb.box(rubber_m, 0, y_rr - 0.008, 3.44, 1.78, 0.024, 0.94, name="k2_RearWinGasket")
    vb.box(mats["glass"], 0, y_rr - 0.015, 3.44, 1.66, 0.018, 0.84, name="k2_RearUpGlass")
    vb.box(alu_m, 0, y_rr - 0.021, 3.87, 1.72, 0.014, 0.028, name="k2_RearWinT")
    vb.box(alu_m, 0, y_rr - 0.021, 3.01, 1.72, 0.014, 0.028, name="k2_RearWinB")
    # Rear route blind box (aspect 4.571 exact: 0.914 x 0.200)
    vb.box(rubber_m, 0, y_rr - 0.008, 2.55, 1.02, 0.032, 0.28, name="k2_RearBlindBox")
    vb.decal(led_m, (0, y_rr - 0.026, 2.55), "-Y", 0.914, 0.200, name="k2_RearLED")
    # Slatted rear engine radiator grille
    vb.box(mats["grille"], 0, y_rr - 0.008, 1.12, 1.24, 0.024, 0.72, name="k2_RearGrille")
    for k in range(7):
        rz = 0.82 + k * 0.10
        vb.box(mats["trim"], 0, y_rr - 0.022, rz, 1.16, 0.016, 0.032, name="k2_RearSlat")
    for s in (-1, 1):
        tx = s * 0.92
        vb.box(rubber_m, tx, y_rr - 0.008, 0.90, 0.24, 0.026, 0.36, name="k2_TailPod")
        _cyl_y(vb, mats["tail"], tx, y_rr - 0.024, 0.99, 0.058, 0.020, segs=14, name="k2_TailRed")
        _cyl_y(vb, mats["amber"], tx, y_rr - 0.024, 0.85, 0.048, 0.020, segs=14, name="k2_TailAmb")
        vb.box(mats["white_lamp"], tx, y_rr - 0.024, 0.74, 0.09, 0.018, 0.05, name="k2_TailRev")

    # Classic slim tubular wing mirrors (clear driver sightline)
    for s in (-1, 1):
        vb.rod(rubber_m, (s * hw * 0.97, hl - 0.06, 2.24), (s * (hw + 0.20), hl + 0.16, 2.20), 0.028, name="k2_MirrorArm")
        vb.box(rubber_m, s * (hw + 0.22), hl + 0.17, 1.98, 0.075, 0.14, 0.34, bevel=0.014, segs=1, name="k2_Mirror")

    # Chassis & 3 axles (classic steel dish wheels)
    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.78, L - 0.70, 0.16, name="k2_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r, 0.28, rim_mat=alu_m, dish=True)

    return vb.join_all("Mock_K2"), (L, W, H + 0.03)


# ---------------------------------------------------------------------------
# k3: World Icon — London-Style Half-Cab Rear-Platform Red Decker
# Refs: AEC Routemaster RM dimensions (en.wikipedia.org/wiki/AEC_Routemaster;
#       londonbusmuseum.com RM140) adapted to 9.60m MeowBus Crown heritage tour.
# ---------------------------------------------------------------------------
def _build_k3_routemaster(col, mats):
    vb = VehicleBuilder(col)
    L, W, H = 9.60, 2.44, 4.38
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.36
    axles = [-2.65, 3.28]
    r = 0.48

    red_m = make_mat("k3_Scarlet", "#b81822", rough=0.22, coat=0.88)
    cream_m = make_mat("k3_Cream", "#f2ebd8", rough=0.28, coat=0.58)
    red_rim_m = make_mat("K3_RedRim", "#9e141c", rough=0.26, coat=0.72)
    alu_m = make_mat("k3_AluFrame", "#cfd5da", rough=0.26, metal=0.82)
    charcoal_m = make_mat("k3_Charcoal", "#22252b", rough=0.54, metal=0.18)
    tread_m = make_mat("k3_TreadGrey", "#4a4f58", rough=0.80, metal=0.15)
    plat_lamp_m = make_mat("k3_PlatLamp", "#ffe4a8", rough=0.25, emit_day=0.2, emit_night=2.0, emit_hex="#ffd488")
    led_m = make_decal_mat("k3_LED", DECALS / "led_k3_london.png", emit_day=0.45, emit_night=2.2, fallback_hex="#181818", alpha=False)
    emb_m = make_decal_mat("k3_Emb", DECALS / "emblem_meow_crown.png", rough=0.26, fallback_hex="#b81822", alpha=True)
    pf_m = make_decal_mat("k3_PF", DECALS / "plate_k3_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("k3_PR", DECALS / "plate_k3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    z_up_bot = 2.38
    z_roof_b = 3.74
    y_up_r = -hl + 0.14   # -4.66
    y_up_f = 4.62         # clean classic overhang brow over cab windscreen at 4.38

    # 1. Full-length overhanging upper deck with rounded scarlet dome roof (NO A/C pod)
    up_stations = [
        (y_up_r - 0.10, [(0.0, z_up_bot + 0.04), (hw * 0.90, z_up_bot + 0.04), (hw * 0.93, z_roof_b - 0.04), (hw * 0.85, 4.08), (hw * 0.62, 4.26), (hw * 0.30, H - 0.07), (0.0, H - 0.05)]),
        (y_up_r + 0.24, [(0.0, z_up_bot), (hw, z_up_bot), (hw, z_roof_b), (hw * 0.92, 4.10), (hw * 0.68, 4.29), (hw * 0.34, H - 0.025), (0.0, H)]),
        (y_up_f - 0.28, [(0.0, z_up_bot), (hw, z_up_bot), (hw, z_roof_b), (hw * 0.92, 4.10), (hw * 0.68, 4.29), (hw * 0.34, H - 0.025), (0.0, H)]),
        (y_up_f, [(0.0, z_up_bot + 0.04), (hw * 0.90, z_up_bot + 0.04), (hw * 0.93, z_roof_b - 0.04), (hw * 0.84, 4.06), (hw * 0.60, 4.25), (hw * 0.28, H - 0.08), (0.0, H - 0.06)]),
    ]
    up_prof = HullProfile(up_stations)
    vb.loft(red_m, up_stations, bevel=0.028, segs=2, name="k3_UpperDeck")

    # Classic cream mid-waist band wrapping sides, rear & flanking front blind box
    for s in (-1, 1):
        vb.conformal_side_strip(cream_m, up_prof, s, y_up_r + 0.06, y_up_f - 0.22, 2.54, 2.74, x_off=0.007, inset=0.012, name="k3_CreamBand")
    vb.box(cream_m, 0, y_up_r - 0.088, 2.64, hw * 1.76, 0.045, 0.20, bevel=0.008, segs=1, name="k3_CreamRear")
    for s in (-1, 1):
        vb.box(cream_m, s * 0.98, y_up_f - 0.004, 2.64, 0.30, 0.032, 0.20, bevel=0.006, segs=1, name="k3_CreamFrontFlank")
    # Cream ceiling soffit & warm night lamp beneath open rear boarding platform
    vb.box(cream_m, -0.56, -4.05, z_up_bot + 0.01, 1.24, 1.26, 0.032, name="k3_PlatformCeiling")
    vb.box(plat_lamp_m, -0.60, -3.96, z_up_bot - 0.012, 0.42, 0.14, 0.026, name="k3_PlatformLamp")

    # 2. Lower deck passenger saloon (rear bulkhead -3.45, clear of front wheels past 2.72!)
    y_sal_r, y_sal_arch = -3.45, 2.72
    y_sal_f = 3.36
    lo_stations = [
        (y_sal_r, [(0.0, z0), (hw, z0), (hw, z_up_bot + 0.02), (0.0, z_up_bot + 0.02)]),
        (y_sal_arch, [(0.0, z0), (hw, z0), (hw, z_up_bot + 0.02), (0.0, z_up_bot + 0.02)]),
    ]
    vb.loft(red_m, lo_stations, bevel=0.016, segs=1, name="k3_LowerSaloon")
    # Dark wheelhouse core behind front wheel wells (inner tire face is 0.949 -> 0.88 clears both tires cleanly)
    vb.box(charcoal_m, 0.0, (y_sal_arch + y_sal_f) * 0.5, (z0 + 1.16) * 0.5, 1.76, y_sal_f - y_sal_arch + 0.04, 1.16 - z0, name="k3_WheelhouseCore")
    # Upper front saloon bulkhead spanning full width above front wheel arches (z=1.16..2.40)
    vb.box(red_m, 0.0, (y_sal_arch + y_sal_f) * 0.5, (1.16 + z_up_bot + 0.02) * 0.5, W, y_sal_f - y_sal_arch + 0.02, (z_up_bot + 0.02) - 1.16, bevel=0.016, segs=1, name="k3_FrontSaloonUpper")
    # Rear-right (+X) enclosed staircase bay extending to rear tail
    vb.box(red_m, 0.65, -4.06, (z0 + z_up_bot) * 0.5, 1.14, 1.24, z_up_bot - z0 + 0.02, bevel=0.022, segs=1, name="k3_StairBay")

    # 3. OPEN REAR-LEFT BOARDING PLATFORM (-X, y in [-4.68, -3.45]) with warmly lit glazed interior door
    vb.box(tread_m, -0.54, -4.06, z0 + 0.06, 1.24, 1.22, 0.08, bevel=0.008, segs=1, name="k3_PlatformFloor")
    vb.box(alu_m, -1.16, -4.06, z0 + 0.095, 0.055, 1.18, 0.025, name="k3_StepNosing")
    for k in range(5):
        ty = -4.52 + k * 0.22
        vb.box(charcoal_m, -0.58, ty, z0 + 0.104, 1.06, 0.028, 0.010, name="k3_TreadRib")
    # Inner rear doorway portal with warm glowing saloon glazing
    vb.box(charcoal_m, -0.56, y_sal_r - 0.012, 1.32, 0.88, 0.036, 1.72, name="k3_SaloonDoorPortal")
    vb.box(mats["glass"], -0.56, y_sal_r - 0.024, 1.60, 0.70, 0.020, 0.96, name="k3_SaloonDoorGlass")
    vb.box(cream_m, -0.56, y_sal_r - 0.004, 2.22, 0.96, 0.042, 0.10, name="k3_SaloonDoorHeader")
    vb.rod(mats["chrome"], (-1.06, -4.24, z0 + 0.10), (-1.06, -4.24, z_up_bot + 0.02), 0.044, name="k3_ConductorPole")
    vb.rod(mats["chrome"], (0.04, -4.56, 1.18), (0.04, -3.50, 1.18), 0.030, name="k3_StairRail")
    vb.rod(mats["chrome"], (-0.02, -4.58, 0.44), (-0.02, -4.58, 2.38), 0.036, name="k3_RearStanchion")
    vb.rod(mats["chrome"], (-0.14, -3.48, 0.92), (-0.14, -3.48, 2.08), 0.026, name="k3_BulkheadGrab")

    # 4. REBUILT HALF-CAB FRONT HEAD (grounded in RM8 AEC Routemaster photo)
    # 4a. Broad, smoothly domed engine bonnet sloping gently down to rounded chrome radiator grille
    gx = -0.11
    bonnet_yz = [(3.28, 0.50), (4.72, 0.50), (4.76, 1.24), (4.68, 1.38), (4.20, 1.48), (3.32, 1.56)]
    _prism_yz(vb, red_m, -0.52, 0.30, bonnet_yz, bevel=0.055, segs=3, name="k3_Bonnet", smooth=True)
    # Subtle bonnet side vents above wing line
    _louver_panel(vb, charcoal_m, red_m, -1, -0.52, 3.58, 4.40, 1.22, 1.42, n_slats=4, name="k3_BonnetVent")

    # Wide rounded-corner Routemaster radiator grille + mesh + center divider + crest
    vb.box(mats["chrome"], gx, 4.752, 0.92, 0.78, 0.052, 0.68, bevel=0.040, segs=2, name="k3_RadFrame")
    vb.box(mats["grille"], gx, 4.768, 0.92, 0.68, 0.032, 0.58, bevel=0.022, segs=1, name="k3_RadCore")
    vb.box(mats["chrome"], gx, 4.782, 0.92, 0.024, 0.018, 0.56, name="k3_RadCenterBar")
    for k in range(5):
        rz = 0.72 + k * 0.10
        vb.box(charcoal_m, gx, 4.780, rz, 0.64, 0.014, 0.018, name="k3_RadMeshH")
    vb.box(cream_m, gx, 4.766, 1.33, 0.24, 0.020, 0.055, bevel=0.008, segs=1, name="k3_RadCrest")
    vb.box(mats["chrome"], gx, 4.772, 1.33, 0.16, 0.020, 0.028, name="k3_RadCrestBar")
    # Front plate neatly centered under radiator grille
    vb.box(charcoal_m, gx, 4.756, 0.48, 0.56, 0.042, 0.19, name="k3_PlatePad")
    vb.decal(pf_m, (gx, 4.780, 0.48), "+Y", 0.500, 0.156, name="k3_FrontPlate")

    # 4b. Sculpted swept curved front wings blending seamlessly into bonnet & lower saloon
    def make_wing_yz():
        pts = [(2.58, 0.46), (2.58, 1.10), (2.88, 1.22), (3.68, 1.22), (4.24, 1.18), (4.62, 1.10), (4.68, 0.96), (4.68, 0.50), (3.84, 0.48)]
        for k in range(13):
            ang = math.pi * k / 12.0
            pts.append((3.28 + math.cos(ang) * 0.56, 0.48 + math.sin(ang) * 0.56))
        return pts

    wing_yz = make_wing_yz()
    _prism_yz(vb, red_m, -hw, -0.48, wing_yz, bevel=0.032, segs=2, name="k3_FenderL", smooth=True)
    _prism_yz(vb, red_m, 0.28, hw, wing_yz, bevel=0.032, segs=2, name="k3_FenderR", smooth=True)
    # Flush round chrome headlamps, lower intake vents, amber indicators & split bumperettes
    for s in (-1, 1):
        hx = s * 0.84
        _cyl_y(vb, mats["chrome"], hx, 4.675, 0.90, 0.115, 0.056, segs=20, bevel=0.008, name="k3_HeadBezel")
        _cyl_y(vb, mats["head"], hx, 4.702, 0.90, 0.092, 0.022, segs=18, name="k3_HeadLens")
        vb.box(mats["grille"], hx, 4.686, 0.66, 0.26, 0.026, 0.13, bevel=0.008, segs=1, name="k3_WingVent")
        for vz in (0.63, 0.69):
            vb.box(charcoal_m, hx, 4.699, vz, 0.24, 0.014, 0.014, name="k3_WingVentBar")
        _cyl_y(vb, mats["amber"], s * 1.05, 4.682, 0.70, 0.040, 0.032, segs=14, name="k3_FrontInd")
        vb.box(mats["chrome"], s * 0.85, 4.73, 0.48, 0.56, 0.072, 0.090, bevel=0.018, segs=1, name="k3_Bumperette")

    # 4c. Integrated offside (+X) driver half-cab meeting upper deck flush (no floating gap!)
    vb.box(red_m, 0.70, 3.85, 1.34, 1.04, 1.06, 0.36, bevel=0.020, segs=1, name="k3_CabWaist")
    vb.box(red_m, 0.70, 3.85, 2.34, 1.04, 1.06, 0.12, bevel=0.016, segs=1, name="k3_CabHeader")
    # Dark interior cab dashboard/seat silhouette so glowing night glass reads with depth
    vb.box(charcoal_m, 0.70, 3.80, 1.38, 0.74, 0.62, 0.52, name="k3_CabInterior")
    # Slim 0.08m scarlet corner pillars
    for px, py in ((1.18, 4.34), (0.22, 4.34), (0.22, 3.36), (1.18, 3.36)):
        vb.box(red_m, px, py, 1.91, 0.08, 0.08, 0.84, bevel=0.010, segs=1, name="k3_CabPillar")
    # Split driver windscreen (y=4.38, glows softly at night!)
    vb.box(charcoal_m, 0.70, 4.374, 1.91, 0.94, 0.028, 0.78, name="k3_CabScreenGasket")
    for ox in (0.47, 0.93):
        vb.box(mats["glass_dark"], ox, 4.386, 1.91, 0.41, 0.020, 0.70, name="k3_CabPane")
    vb.box(charcoal_m, 0.70, 4.392, 1.91, 0.044, 0.024, 0.76, name="k3_CabDiv")
    vb.rod(charcoal_m, (0.56, 4.404, 1.56), (0.40, 4.404, 2.08), 0.018, name="k3_CabWiper")
    # Driver cab right side sliding window (+X) & inner left side window overlooking bonnet
    _framed_window_side(vb, alu_m, charcoal_m, mats["glass_dark"], +1, hw, 3.44, 4.26, 1.54, 2.26, vent_frac=None, frame_t=0.030, name="k3_CabSideWin")
    vb.box(charcoal_m, 0.20, 3.85, 1.91, 0.028, 0.84, 0.74, name="k3_CabInnerGasket")
    vb.box(mats["glass_dark"], 0.19, 3.85, 1.91, 0.018, 0.76, 0.66, name="k3_CabInnerPane")
    # Front cab badge (cream/gold on scarlet apron, aspect 3.429 exact: 0.549 x 0.160)
    vb.decal(emb_m, (0.70, 4.395, 1.34), "+Y", 0.549, 0.160, name="k3_CabEmb")

    # 4d. Wide silver-framed nearside (-X) front passenger bulkhead window overlooking left wing
    vb.box(charcoal_m, -0.49, y_sal_f + 0.008, 1.91, 1.20, 0.028, 0.76, name="k3_BulkheadFrame")
    vb.box(mats["glass"], -0.49, y_sal_f + 0.016, 1.91, 1.10, 0.018, 0.68, name="k3_BulkheadGlass")
    vb.box(alu_m, -0.49, y_sal_f + 0.022, 1.91, 0.036, 0.020, 0.70, name="k3_BulkheadDiv")

    # 5. Upper-deck front face (y_up_f=4.62): bright emissive split windscreens, blind box & vent slats
    vb.box(charcoal_m, 0, y_up_f + 0.008, 3.32, 1.98, 0.028, 0.82, name="k3_UpScreenGasket")
    for s in (-1, 1):
        vb.box(mats["glass"], s * 0.485, y_up_f + 0.016, 3.32, 0.89, 0.018, 0.74, name="k3_UpPane")
    vb.box(charcoal_m, 0, y_up_f + 0.022, 3.32, 0.054, 0.026, 0.80, name="k3_UpCenterDiv")
    vb.box(charcoal_m, 0, y_up_f + 0.008, 2.66, 1.48, 0.036, 0.36, name="k3_BlindBox")
    # Aspect 4.571 exact: 1.371 x 0.300
    vb.decal(led_m, (0, y_up_f + 0.028, 2.66), "+Y", 1.371, 0.300, name="k3_FrontLED")
    for vz in (2.43, 2.47):
        vb.box(mats["grille"], 0, y_up_f + 0.012, vz, 0.90, 0.018, 0.016, name="k3_BrowVent")

    # 6. Flank glazing + CLEAR NEARSIDE FRONT BI-FOLD PASSENGER DOOR (y=1.56..2.52, clear of wheel [2.80,3.76]!)
    for s in (-1, 1):
        for i in range(6):
            step = (4.22 - (-4.22)) / 6.0
            ya = -4.22 + i * step + 0.08
            yb = -4.22 + (i + 1) * step - 0.08
            _framed_window_side(vb, alu_m, charcoal_m, mats["glass"], s, s * hw, ya, yb, 2.90, 3.64, vent_frac=0.68, frame_t=0.032, name="k3_UpWin")
        # Rear wheel-arch eyebrow (front arches already carved inside sculpted wings)
        x_in = s * (hw - 0.005)
        x_out = s * (hw + 0.016)
        _arch_eyebrow(vb, charcoal_m, min(x_in, x_out), max(x_in, x_out), -2.65, r, r + 0.015, r + 0.072, segs=10, name="k3_RearArch")

    # Nearside (-X): 3 evenly spaced saloon windows + unmistakable front glazed bi-fold boarding door
    for ya, yb in ((-3.26, -1.86), (-1.68, -0.28), (-0.10, 1.30)):
        _framed_window_side(vb, alu_m, charcoal_m, mats["glass"], -1, -hw, ya, yb, 1.34, 2.18, vent_frac=0.68, frame_t=0.032, name="k3_LoWinNS")
    _bifold_door(vb, charcoal_m, red_m, mats["glass"], cream_m, -hw, 1.56, 2.52, 0.42, 2.24, name="k3_FrontDoor")
    vb.box(tread_m, -hw + 0.02, 2.04, 0.41, 0.12, 0.96, 0.05, name="k3_FrontDoorStep")

    # Offside (+X): 4 evenly spaced saloon windows + rear staircase window
    for ya, yb in ((-3.32, -1.86), (-1.68, -0.22), (-0.04, 1.42), (1.60, 3.06)):
        _framed_window_side(vb, alu_m, charcoal_m, mats["glass"], +1, hw, ya, yb, 1.34, 2.18, vent_frac=0.68, frame_t=0.032, name="k3_LoWinOS")
    _framed_window_side(vb, alu_m, charcoal_m, mats["glass"], +1, hw, -4.42, -3.72, 1.40, 2.18, vent_frac=None, frame_t=0.032, name="k3_StairWin")

    # Side crown roundel emblems directly on SCARLET lower panel
    vb.decal(emb_m, (-hw - 0.013, -0.45, 0.84), "-X", 1.543, 0.450, name="k3_SideEmbNS")
    vb.decal(emb_m, (hw + 0.013, 0.14, 0.84), "+X", 1.543, 0.450, name="k3_SideEmbOS")

    # 7. Rear fascia (upper deck window + blind + lower-right staircase panel lamps/plate)
    y_rr = y_up_r - 0.10
    vb.box(charcoal_m, 0, y_rr - 0.008, 3.30, 1.72, 0.024, 0.80, name="k3_RearWinGasket")
    vb.box(mats["glass"], 0, y_rr - 0.016, 3.30, 1.60, 0.018, 0.70, name="k3_RearUpGlass")
    vb.box(alu_m, 0, y_rr - 0.022, 3.66, 1.66, 0.014, 0.026, name="k3_RearWinT")
    vb.box(charcoal_m, 0, y_rr - 0.008, 2.62, 1.06, 0.028, 0.28, name="k3_RearBlindBox")
    vb.decal(led_m, (0, y_rr - 0.025, 2.62), "-Y", 0.960, 0.210, name="k3_RearLED")
    vb.decal(emb_m, (0.64, -4.692, 1.50), "-Y", 0.754, 0.220, name="k3_RearEmb")
    vb.box(charcoal_m, 0.64, -4.685, 0.64, 0.56, 0.028, 0.19, name="k3_RearPlatePad")
    vb.decal(pr_m, (0.64, -4.702, 0.64), "-Y", 0.500, 0.156, name="k3_RearPlate")
    for tx in (0.28, 0.98):
        _cyl_y(vb, mats["tail"], tx, -4.695, 0.94, 0.056, 0.026, segs=14, name="k3_TailRed")
        _cyl_y(vb, mats["amber"], tx, -4.695, 0.78, 0.044, 0.026, segs=14, name="k3_TailAmb")
    _cyl_y(vb, mats["tail"], -0.96, y_rr - 0.018, 2.62, 0.048, 0.022, segs=12, name="k3_CornerMarker")

    # Classic slim chrome stalk wing mirrors (left uses horizontal upper-corner bracket matching RM8, clear of bonnet)
    vb.rod(mats["chrome"], (-hw * 0.94, 4.44, 2.52), (-hw - 0.24, 4.48, 2.50), 0.022, name="k3_MirArmL")
    vb.box(charcoal_m, -hw - 0.25, 4.48, 2.38, 0.060, 0.11, 0.26, bevel=0.012, segs=1, name="k3_MirL")
    vb.rod(mats["chrome"], (hw, 4.34, 1.98), (hw + 0.20, 4.48, 1.96), 0.022, name="k3_MirArmR")
    vb.box(charcoal_m, hw + 0.22, 4.50, 1.84, 0.060, 0.11, 0.28, bevel=0.012, segs=1, name="k3_MirR")

    # 2-axle chassis & classic painted red steel dish wheels with chrome center hubcap
    vb.box(mats["wheel_well"], 0, -0.10, z0 - 0.04, W * 0.74, L - 2.10, 0.16, name="k3_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r, 0.28, rim_mat=red_rim_m, dish=True)

    return vb.join_all("Mock_K3"), (L, W, H)


# ---------------------------------------------------------------------------
# b2: HK Agile — 10.4 m Twin-Axle Hillside Single-Decker
# Ref: docs/research/vehicles/citybus_single_2026.jpg (Citybus 2503 / VD7383, 2026-12-08)
# ---------------------------------------------------------------------------
def _build_b2_single_decker(col, mats):
    vb = VehicleBuilder(col)
    L, W, H = 10.40, 2.46, 3.22
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.30
    axles = [-2.75, 2.65]
    r = 0.46

    yellow_m = make_mat("b2_Yellow", "#f2be1a", rough=0.22, coat=0.88)
    cobalt_m = make_mat("b2_Cobalt", "#1854a8", rough=0.24, coat=0.82)
    cowl_m = make_mat("b2_CowlNavy", "#163a72", rough=0.34, coat=0.58)
    coral_m = make_mat("b2_Coral", "#d8362e", rough=0.24, coat=0.82)
    roof_m = make_mat("b2_IvoryRoof", "#f0f2ec", rough=0.26, coat=0.72)
    led_m = make_decal_mat("b2_LED", DECALS / "led_b2.png", emit_day=0.90, emit_night=3.6, fallback_hex="#181818", alpha=False)
    emb_f_m = make_decal_mat("b2_EmbF", DECALS / "emblem_borough_navy_front.png", rough=0.24, fallback_hex="#163a72", alpha=True)
    emb_s_m = make_decal_mat("b2_EmbS", DECALS / "emblem_borough_navy.png", rough=0.24, fallback_hex="#f2be1a", alpha=True)
    ad_m = make_decal_mat("b2_Ad", DECALS / "ad_hour25.png", rough=0.26, fallback_hex="#0c5e3a", alpha=False)
    pf_m = make_decal_mat("b2_PF", DECALS / "plate_b2_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("b2_PR", DECALS / "plate_b2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    z_win_b, z_win_t = 1.12, 2.66
    z_roof_b = 2.98
    y_sr, y_sf = -hl + 0.16, 4.86
    # Sleek raked front single-deck hull (drastically lower than k1/b1!)
    hull_stations = [
        (-hl, [(0.0, z0 + 0.04), (hw * 0.94, z0 + 0.04), (hw * 0.97, z0 + 0.24), (hw * 0.97, z_roof_b - 0.06), (hw * 0.86, H - 0.06), (0.0, H - 0.04)]),
        (y_sr, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.24), (hw, z_roof_b), (hw * 0.90, H - 0.02), (0.0, H)]),
        (y_sf, [(0.0, z0), (hw * 0.98, z0), (hw, z0 + 0.24), (hw, z_roof_b), (hw * 0.90, H - 0.02), (0.0, H)]),
        (5.06, [(0.0, z0 + 0.02), (hw * 0.95, z0 + 0.02), (hw * 0.97, z0 + 0.26), (hw * 0.96, z_roof_b - 0.02), (hw * 0.86, H - 0.06), (0.0, H - 0.04)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.90, z0 + 0.08), (hw * 0.94, 0.72), (hw * 0.94, 1.24), (hw * 0.84, 1.26), (0.0, 1.26)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(yellow_m, hull_stations, bevel=0.026, segs=2, name="b2_Hull")

    # Ivory-white roof crown + louvered white A/C pod + compact battery/vent pod
    vb.box(roof_m, 0, -0.35, H + 0.005, W * 0.80, 9.20, 0.06, bevel=0.022, segs=1, name="b2_RoofCap")
    ac_yz = [(-1.70, H), (1.70, H), (1.42, H + 0.22), (-1.42, H + 0.22)]
    _prism_yz(vb, mats["white_roof"], -0.82, 0.82, ac_yz, bevel=0.036, segs=2, name="b2_RoofAC")
    for s in (-1, 1):
        _louver_panel(vb, mats["grille"], mats["white_roof"], s, s * 0.82, -1.28, 1.28, H + 0.05, H + 0.18, n_slats=3, name="b2_ACLouver")
    vb.box(mats["white_roof"], 0, -3.15, H + 0.055, 1.28, 1.06, 0.11, bevel=0.024, segs=1, name="b2_VentPod")

    # Bay grid aligned cleanly to mullions, wheels, coral divider, and nearside doors
    y_wr, y_wf = -4.90, 4.68
    n_win = 7
    bay_ys = [y_wr + (y_wf - y_wr) * i / n_win for i in range(n_win + 1)]

    # Cobalt blue rear engine bay & rear skirt + crisp diagonal coral-red divider snapped to mullion bay_ys[2]
    for s in (-1, 1):
        div_yz = [(y_sr, z0), (-1.94, z0), (bay_ys[2], z_win_b), (bay_ys[2], z_roof_b), (y_sr, z_roof_b)]
        x0, x1 = (s * (hw - 0.01), s * (hw + 0.006))
        _prism_yz(vb, cobalt_m, min(x0, x1), max(x0, x1), div_yz, name="b2_RearCobalt")
        coral_yz = [(-1.94, z0), (-1.78, z0), (bay_ys[2] + 0.14, z_win_b), (bay_ys[2], z_win_b)]
        _prism_yz(vb, coral_m, min(s * (hw - 0.006), s * (hw + 0.010)), max(s * (hw - 0.006), s * (hw + 0.010)), coral_yz, name="b2_CoralDivider")
        # Thin matching coral rooftop dash directly aligned above the mullion (per citybus_single_2026.jpg)
        vb.box(coral_m, s * (hw * 0.90), bay_ys[2], H - 0.04, 0.12, 0.18, 0.08, name="b2_CoralRoofDash")
        # Rear cobalt engine louvers
        _louver_panel(vb, mats["grille"], cobalt_m, s, s * (hw + 0.006), -4.92, -3.76, 0.44, 1.06, n_slats=7, name="b2_EngLouver")
        # Wheel-arch eyebrows keeping tires completely visible with zero skirt clipping
        x_in = s * (hw - 0.005)
        x_out = s * (hw + 0.016)
        for ay in axles:
            _arch_eyebrow(vb, mats["trim"], min(x_in, x_out), max(x_in, x_out), ay, r, r + 0.015, r + 0.068, segs=10, name="b2_Arch")
    vb.box(cobalt_m, 0, -hl + 0.11, 1.56, hw * 1.94, 0.24, 2.52, bevel=0.016, segs=1, name="b2_RearCobaltBack")

    # Tall continuous panoramic tinted side windows with slim dark mullions + sliding upper vent transom
    for s in (-1, 1):
        # Offside continuous (bays 0..7); Nearside skips mid door (bay 2) & front door (bay 6)
        segs = [(0, 7)] if s > 0 else [(0, 2), (3, 6)]
        for a, b in segs:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, bay_ys[a], bay_ys[b], z_win_b, z_win_t, x_off=0.011, name="b2_Glazing")
            vb.conformal_side_strip(mats["trim"], hull_prof, s, bay_ys[a], bay_ys[b], 2.34, 2.37, x_off=0.015, name="b2_VentBar")
            for i in range(a, b + 1):
                wy = bay_ys[i]
                vb.conformal_side_strip(mats["trim"], hull_prof, s, wy - 0.026, wy + 0.026, z_win_b - 0.01, z_win_t + 0.01, x_off=0.016, name="b2_Mullion")
        # Raised angled cobalt rear corner pillar motif matching citybus_single_2026.jpg
        pillar_yz = [(y_sr, z_win_b), (-4.52, z_win_b), (-4.82, z_win_t), (y_sr, z_win_t)]
        x0, x1 = s * (hw - 0.01), s * (hw + 0.015)
        _prism_yz(vb, cobalt_m, min(x0, x1), max(x0, x1), pillar_yz, name="b2_RearSlopePillar")

    # Nearside (-X) front (bay 6) & mid (bay 2) dual-leaf glass doors with subtle yellow inner rail
    for idx in (2, 6):
        dy0, dy1 = bay_ys[idx] + 0.04, bay_ys[idx + 1] - 0.04
        dyc = (dy0 + dy1) * 0.5
        dspan = dy1 - dy0
        door_h = z_win_t - (z0 + 0.06)
        door_cz = (z0 + 0.06 + z_win_t) * 0.5
        vb.box(mats["trim"], -hw - 0.006, dyc, door_cz, 0.032, dspan, door_h, name="b2_DoorFrame")
        lw = (dspan - 0.12) * 0.5
        for sl in (-1, 1):
            ly = dyc + sl * (lw * 0.5 + 0.02)
            vb.box(mats["glass"], -hw - 0.018, ly, door_cz + 0.02, 0.016, lw, door_h - 0.12, name="b2_DoorGlass")
            vb.box(mats["rail_yellow"], -hw - 0.028, ly, 1.38, 0.014, lw - 0.06, 0.042, name="b2_DoorRail")

    # Raked panoramic front windscreen framed by slim ~11cm dark A-pillars snapped to outer nose plane
    # y(z) = 5.20 - 0.14 * (z - 1.26) / 1.92
    bl = (1.04, 5.200, 1.26)
    br = (-1.04, 5.200, 1.26)
    tr = (-1.01, 5.098, 2.66)
    tl = (1.01, 5.098, 2.66)
    vb.surface_panel(mats["glass_dark"], bl, br, tr, tl, proud=0.014, thickness=0.022, name="b2_RakedWindscreen")
    # Slim outer A-pillars (~0.11m) & upper brow frame
    for s in (-1, 1):
        vb.rod(mats["trim"], (s * 1.09, 5.19, 1.24), (s * 1.06, 5.09, 2.68), 0.11, name="b2_APillar")
    vb.rod(mats["trim"], (-1.04, 5.21, 1.26), (1.04, 5.21, 1.26), 0.055, name="b2_ScreenBot")
    # Twin wipers
    for wx in (-0.42, 0.42):
        vb.rod(mats["trim"], (wx, 5.22, 1.29), (wx - 0.18, 5.16, 1.90), 0.022, name="b2_Wiper")

    # Flush integrated front LED brow directly above raked windscreen (aspect 4.571 exact: 1.600 x 0.350)
    lbl = (1.01, 5.098, 2.66)
    lbr = (-1.01, 5.098, 2.66)
    ltr = (-0.96, 5.067, 3.08)
    ltl = (0.96, 5.067, 3.08)
    vb.surface_panel(mats["trim"], lbl, lbr, ltr, ltl, proud=0.016, thickness=0.024, name="b2_LEDBrow")
    vb.surface_decal(led_m, (0.80, 5.095, 2.695), (-0.80, 5.095, 2.695), (-0.80, 5.070, 3.045), (0.80, 5.070, 3.045), proud=0.028, name="b2_FrontLED")

    # Vertical dark cobalt wiper cowl fascia on y=5.20 under windscreen for high-contrast yellow front emblem
    cbl = (1.04, 5.200, 0.96)
    cbr = (-1.04, 5.200, 0.96)
    ctr = (-1.04, 5.200, 1.25)
    ctl = (1.04, 5.200, 1.25)
    vb.surface_panel(cowl_m, cbl, cbr, ctr, ctl, proud=0.012, thickness=0.024, name="b2_WiperCowl")
    # Aspect 3.429 exact: 0.892 x 0.260 centered on cowl
    vb.surface_decal(emb_f_m, (0.446, 5.200, 0.98), (-0.446, 5.200, 0.98), (-0.446, 5.200, 1.24), (0.446, 5.200, 1.24), proud=0.024, name="b2_FrontEmb")

    # Swept V-cheek headlamp pods (3 small angled oval lamps per cheek per citybus_single_2026.jpg!)
    for s in (-1, 1):
        vb.box(mats["trim"], s * 0.84, hl + 0.012, 0.78, 0.42, 0.036, 0.16, rot=(0.0, s * math.radians(16), 0.0), bevel=0.014, name="b2_CheekTrim")
        for k in range(3):
            t = k / 2.0
            lx = s * (0.71 + t * 0.26)
            lz = 0.745 + t * 0.075
            ly = hl + 0.028
            _cyl_y(vb, mats["amber"] if k == 2 else mats["head_led"], lx, ly, lz, 0.044, 0.026, segs=12, name="b2_CheekLamp")

    # Low front center bumper intake & plate (aspect 3.200 exact: 0.520 x 0.163)
    vb.box(mats["bumper_dark"], 0, hl + 0.022, z0 + 0.15, 1.04, 0.06, 0.22, bevel=0.016, segs=1, name="b2_FrontIntake")
    vb.decal(pf_m, (0, hl + 0.056, z0 + 0.15), "+Y", 0.520, 0.163, name="b2_FrontPlate")

    # Side decals (clear of doors and wheel arches!)
    # Nearside (-X): ad_hour25 (4.800:1 -> 1.920 x 0.400) + compact emblem (3.429:1 -> 0.754 x 0.220)
    vb.decal(ad_m, (-hw - 0.010, 0.18, 0.73), "-X", 1.920, 0.400, name="b2_AdNS")
    vb.decal(emb_s_m, (-hw - 0.010, 1.56, 0.73), "-X", 0.754, 0.220, name="b2_EmbNS")
    # Offside (+X): ad_hour25 (4.800:1 -> 2.592 x 0.540) + emblem ahead of front axle (3.429:1 -> 1.029 x 0.300)
    vb.decal(ad_m, (hw + 0.010, 0.10, 0.73), "+X", 2.592, 0.540, name="b2_AdOS")
    vb.decal(emb_s_m, (hw + 0.010, 4.00, 0.73), "+X", 1.029, 0.300, name="b2_EmbOS")
    # Side route LED inside front-side upper header (bay 5 on -X)
    vb.box(mats["trim"], -hw - 0.014, 2.63, 2.50, 0.018, 1.18, 0.27, name="b2_SideLEDFrame")
    vb.decal(led_m, (-hw - 0.024, 2.63, 2.50), "-X", 1.097, 0.240, name="b2_SideLED")

    # Rear fascia: cobalt engine door, louvers, panoramic rear glass, compact LED, tail lamps, plate
    vb.box(mats["glass"], 0, -hl - 0.024, 2.12, hw * 1.56, 0.024, 0.92, name="b2_RearGlass")
    vb.decal(led_m, (0, -hl - 0.040, 2.46), "-Y", 0.960, 0.210, name="b2_RearLED")
    for k in range(6):
        vb.box(mats["grille"], 0, -hl - 0.025, 0.74 + k * 0.088, 1.24, 0.020, 0.032, name="b2_RearLouver")
    vb.box(mats["bumper_dark"], 0, -hl - 0.035, z0 + 0.16, hw * 1.94, 0.09, 0.22, bevel=0.018, segs=1, name="b2_RearBumper")
    vb.decal(pr_m, (0, -hl - 0.084, z0 + 0.16), "-Y", 0.520, 0.163, name="b2_RearPlate")
    for s in (-1, 1):
        tx = s * hw * 0.78
        vb.box(mats["trim"], tx, -hl - 0.024, 1.04, 0.16, 0.024, 0.58, name="b2_TailPod")
        vb.box(mats["tail"], tx, -hl - 0.038, 1.20, 0.11, 0.018, 0.18, name="b2_TailRed")
        vb.box(mats["amber"], tx, -hl - 0.038, 1.01, 0.11, 0.018, 0.13, name="b2_TailAmb")
        vb.box(mats["white_lamp"], tx, -hl - 0.038, 0.85, 0.11, 0.018, 0.09, name="b2_TailRev")

    # Agile modern wing mirrors (slim sightline stalks)
    for s in (-1, 1):
        vb.rod(mats["trim"], (s * hw * 0.94, 4.92, 1.98), (s * (hw + 0.20), 5.14, 1.94), 0.030, name="b2_MirArm")
        vb.box(mats["trim"], s * (hw + 0.22), 5.15, 1.74, 0.082, 0.15, 0.36, bevel=0.018, segs=1, name="b2_Mir")

    vb.box(mats["wheel_well"], 0, -0.05, z0 - 0.03, W * 0.80, L - 0.70, 0.14, name="b2_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r, 0.28, spoke_count=6)

    return vb.join_all("Mock_B2"), (L, W, H + 0.22)


# ---------------------------------------------------------------------------
# b3: Imaginative Neo-Tokyo — Bullet-Nose Cyber-Liner (Shinkansen meets HK)
# ---------------------------------------------------------------------------
def _build_b3_cyber_liner(col, mats):
    vb = VehicleBuilder(col)
    L, W, H = 12.40, 2.54, 4.44
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.28
    axles = [-3.95, -2.55, 3.60]
    r = 0.49

    slate_m = make_mat("b3_Obsidian", "#161e2a", rough=0.18, metal=0.26, coat=0.92)
    teal_m = make_mat("b3_Teal", "#107c8c", rough=0.24, metal=0.58, coat=0.82)
    cyan_m = make_mat("b3_NeonCyan", "#28e8ff", rough=0.12, metal=0.10, emit_day=0.65, emit_night=4.2, emit_hex="#28e8ff")
    amber_m = make_mat("b3_NeonAmber", "#ffae24", rough=0.14, metal=0.10, emit_day=0.65, emit_night=4.2, emit_hex="#ffae24")
    dark_rim_m = make_mat("b3_AeroRim", "#233040", rough=0.28, metal=0.82)
    led_m = make_decal_mat("b3_LED", DECALS / "led_b3_cyber.png", emit_day=0.90, emit_night=3.6, fallback_hex="#101820", alpha=False)
    emb_m = make_decal_mat("b3_Emb", DECALS / "emblem_borough_cyber.png", rough=0.22, fallback_hex="#161e2a", alpha=True)
    pf_m = make_decal_mat("b3_PF", DECALS / "plate_b3_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat("b3_PR", DECALS / "plate_b3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    # Sculpted 28° bullet/wedge swept nose: roof peak y=+4.45 (z=4.44) -> mid y=+5.35 (z=2.75)
    # -> lower prow y=+6.06 (z=1.42) -> bullet nose tip y=+6.20 (z=1.00).
    # Rear core sits at y=-5.96 so swept twin vertical tail fins project flush to -hl=-6.20.
    y_tail = -5.96
    y_brow = 4.45
    y_mid = 5.35
    y_prow = 6.06
    hull_stations = [
        (y_tail, [(0.0, z0 + 0.14), (hw * 0.88, z0 + 0.14), (hw * 0.94, z0 + 0.44), (hw * 0.93, 4.10), (hw * 0.80, H - 0.14), (0.0, H - 0.10)]),
        (-5.55, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.42), (hw, 4.18), (hw * 0.88, H - 0.04), (0.0, H)]),
        (y_brow, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.42), (hw, 4.18), (hw * 0.88, H - 0.04), (0.0, H)]),
        (y_mid, [(0.0, z0 + 0.02), (hw * 0.92, z0 + 0.02), (hw * 0.96, z0 + 0.42), (hw * 0.94, 2.52), (hw * 0.80, 2.74), (0.0, 2.75)]),
        (y_prow, [(0.0, z0 + 0.06), (hw * 0.78, z0 + 0.06), (hw * 0.82, z0 + 0.36), (hw * 0.79, 1.32), (hw * 0.68, 1.41), (0.0, 1.42)]),
        (hl, [(0.0, z0 + 0.16), (hw * 0.56, z0 + 0.16), (hw * 0.62, 0.58), (hw * 0.60, 0.90), (hw * 0.50, 0.98), (0.0, 1.00)]),
    ]
    hull_prof = HullProfile(hull_stations)
    vb.loft(slate_m, hull_stations, bevel=0.026, segs=2, name="b3_Hull")

    # Anodized harbour teal mid-lower aero accent band wrapping body flanks
    for s in (-1, 1):
        vb.conformal_side_strip(teal_m, hull_prof, s, -5.55, 5.15, 0.44, 1.06, x_off=0.005, inset=0.010, name="b3_TealLower")
        # Upper sweeping teal shoulder rib
        vb.conformal_side_strip(teal_m, hull_prof, s, -5.55, y_brow, 4.06, 4.24, x_off=0.006, inset=0.010, name="b3_TealCrown")

    # Semi-skirted aerodynamic wheel fairings covering the UPPER THIRD of the 3 axles (z=0.56..1.05)
    for s in (-1, 1):
        for ay in axles:
            spat_yz = [(ay - 0.58, 0.64), (ay - 0.46, 0.58), (ay + 0.46, 0.58), (ay + 0.58, 0.64), (ay + 0.52, 1.05), (ay - 0.52, 1.05)]
            x0, x1 = s * (hw + 0.006), s * (hw + 0.036)
            _prism_yz(vb, teal_m, min(x0, x1), max(x0, x1), spat_yz, bevel=0.008, segs=1, name="b3_WheelSpat")
            vb.box(cyan_m, s * (hw + 0.039), ay, 1.045, 0.012, 1.02, 0.026, name="b3_SpatGlow")

    # Continuous sweeping neon-cyan LED light-blade contour strips
    for s in (-1, 1):
        # Beltline blade along main flank + sweeping smoothly down along lower nose shoulder
        vb.conformal_side_strip(cyan_m, hull_prof, s, -5.65, y_brow + 0.04, 2.54, 2.60, x_off=0.016, inset=0.010, name="b3_BeltGlow")
        vb.rod(cyan_m, (s * hw * 0.99, y_brow + 0.02, 2.57), (s * hw * 0.94, y_mid, 2.57), 0.048, name="b3_BeltGlowMid")
        vb.rod(cyan_m, (s * hw * 0.94, y_mid, 2.57), (s * hw * 0.80, y_prow, 1.34), 0.046, name="b3_BeltGlowDrop")
        # Lower rocker neon-cyan edge blades clear of wheel spats
        for ya, yb in ((-5.60, -4.58), (-1.94, 2.98), (4.22, 5.88)):
            vb.conformal_side_strip(cyan_m, hull_prof, s, ya, yb, 0.34, 0.40, x_off=0.014, inset=0.010, name="b3_RockerGlow")
        # Warm amber vertical corner accents (front nose cheeks & rear tail shoulder)
        vb.rod(amber_m, (s * hw * 0.80, y_prow - 0.02, 0.56), (s * hw * 0.80, y_prow - 0.02, 1.24), 0.042, name="b3_FrontAmber")
        vb.rod(amber_m, (s * hw * 0.93, y_tail - 0.02, 0.82), (s * hw * 0.93, y_tail - 0.02, 1.72), 0.044, name="b3_RearAmber")

    # Nose brow glowing cyan bar + front laser headlamp blades
    vb.rod(cyan_m, (-hw * 0.84, y_brow + 0.02, 4.24), (hw * 0.84, y_brow + 0.02, 4.24), 0.048, name="b3_BrowGlow")
    vb.rod(cyan_m, (-hw * 0.60, hl + 0.01, 0.96), (hw * 0.60, hl + 0.01, 0.96), 0.044, name="b3_ChinGlow")
    for s in (-1, 1):
        vb.box(mats["head_led"], s * 0.64, y_prow + 0.10, 0.82, 0.34, 0.06, 0.07, name="b3_LaserHead")
        vb.box(cyan_m, s * 0.70, y_prow + 0.08, 0.91, 0.26, 0.04, 0.026, name="b3_DRL")

    # Sloped bullet-nose upper & lower panoramic windscreens + flush LED display + cyber emblem
    def nose_y(z):
        if z >= 2.75:
            t = (z - 2.75) / (4.44 - 2.75)
            return y_mid + (y_brow - y_mid) * t
        if z >= 1.42:
            t = (z - 1.42) / (2.75 - 1.42)
            return y_prow + (y_mid - y_prow) * t
        return y_prow + (hl - y_prow) * ((1.42 - z) / (1.42 - 1.00))

    ubl = (1.02, nose_y(2.96), 2.96)
    ubr = (-1.02, nose_y(2.96), 2.96)
    utr = (-0.98, nose_y(4.06), 4.06)
    utl = (0.98, nose_y(4.06), 4.06)
    vb.surface_panel(mats["glass"], ubl, ubr, utr, utl, proud=0.014, thickness=0.022, name="b3_UpScreen")
    # Mid-belt flush LED destination sign strictly on planar lower slope (aspect 4.571 exact: 1.658 x 0.363)
    lbl = (0.829, nose_y(2.40), 2.40)
    lbr = (-0.829, nose_y(2.40), 2.40)
    ltr = (-0.829, nose_y(2.72), 2.72)
    ltl = (0.829, nose_y(2.72), 2.72)
    vb.surface_panel(slate_m, (1.00, nose_y(2.34), 2.34), (-1.00, nose_y(2.34), 2.34), (-0.98, nose_y(2.75), 2.75), (0.98, nose_y(2.75), 2.75), proud=0.012, thickness=0.024, name="b3_LEDFrame")
    vb.surface_decal(led_m, lbl, lbr, ltr, ltl, proud=0.024, name="b3_FrontLED")
    # Lower panoramic raked windscreen
    dw_bl = (0.96, nose_y(1.48), 1.48)
    dw_br = (-0.96, nose_y(1.48), 1.48)
    dw_tr = (-1.02, nose_y(2.28), 2.28)
    dw_tl = (1.02, nose_y(2.28), 2.28)
    vb.surface_panel(mats["glass_dark"], dw_bl, dw_br, dw_tr, dw_tl, proud=0.014, thickness=0.022, name="b3_LoScreen")
    # Slim dark raked A-pillars framing the bullet nose
    for s in (-1, 1):
        vb.rod(slate_m, (s * 1.00, nose_y(1.42), 1.42), (s * 1.12, nose_y(2.75), 2.75), 0.11, name="b3_APillarLo")
        vb.rod(slate_m, (s * 1.12, nose_y(2.75), 2.75), (s * 1.04, nose_y(4.20), 4.20), 0.11, name="b3_APillarHi")

    # Sloped cyber emblem strictly on planar obsidian lower prow (aspect 3.429 exact: 0.960 x 0.280)
    vb.surface_decal(emb_m, (0.48, nose_y(1.08), 1.08), (-0.48, nose_y(1.08), 1.08), (-0.48, nose_y(1.345), 1.345), (0.48, nose_y(1.345), 1.345), proud=0.026, name="b3_FrontEmb")
    # Front plate on bullet chin (aspect 3.200 exact: 0.500 x 0.156)
    vb.decal(pf_m, (0, hl + 0.012, 0.62), "+Y", 0.500, 0.156, name="b3_FrontPlate")

    # Panoramic dark continuous flank glazing + swept forward quarter glass
    for s in (-1, 1):
        vb.conformal_side_strip(mats["glass"], hull_prof, s, -5.35, y_brow - 0.05, 2.94, 3.98, x_off=0.011, name="b3_UpGlass")
        for i in range(8):
            wy = -5.35 + (y_brow - 0.05 + 5.35) * i / 7.0
            vb.conformal_side_strip(slate_m, hull_prof, s, wy - 0.032, wy + 0.032, 2.92, 4.00, x_off=0.016, name="b3_UpMull")
        segs = [(-5.35, 4.82)] if s > 0 else [(-5.35, -0.76), (0.42, 4.10)]
        for ya, yb in segs:
            vb.conformal_side_strip(mats["glass"], hull_prof, s, ya, yb, 1.16, 2.28, x_off=0.011, name="b3_LoGlass")
        # Side neon-cyan amber upper accent vent dashes
        for ky in (-4.4, -1.8, 0.8, 3.4):
            vb.box(amber_m, s * (hw + 0.010), ky, 4.14, 0.014, 0.36, 0.032, name="b3_TopDash")

    # Nearside (-X) futuristic flush-glass plug doors with thin glowing cyan perimeter
    for dy0, dy1 in ((-0.70, 0.36), (4.16, 5.06)):
        dyc = (dy0 + dy1) * 0.5
        dw = dy1 - dy0
        x_d = -hull_prof.x_at(dyc, 1.30) - 0.008
        vb.box(slate_m, x_d, dyc, 1.32, 0.028, dw, 1.92, name="b3_PlugDoor")
        vb.box(mats["glass"], x_d - 0.010, dyc, 1.48, 0.018, dw - 0.14, 1.50, name="b3_PlugGlass")
        vb.box(cyan_m, x_d - 0.014, dy0 + 0.025, 1.32, 0.016, 0.026, 1.88, name="b3_DoorGlowR")
        vb.box(cyan_m, x_d - 0.014, dy1 - 0.025, 1.32, 0.016, 0.026, 1.88, name="b3_DoorGlowF")

    # Side BoroughBus Cyber emblems on obsidian flanks (aspect 3.429 exact: 1.440 x 0.420)
    vb.decal(emb_m, (-hw - 0.013, 1.76, 0.76), "-X", 1.440, 0.420, name="b3_EmbNS")
    vb.decal(emb_m, (hw + 0.013, 0.50, 0.76), "+X", 1.440, 0.420, name="b3_EmbOS")

    # Full-length glass rooftop observatory strip flanked by slim low-profile teal aero vents
    vb.box(mats["glass"], 0, -0.58, H + 0.012, 1.18, 9.45, 0.036, name="b3_SkyStrip")
    for s in (-1, 1):
        vb.box(teal_m, s * 0.78, -0.58, H + 0.042, 0.24, 9.10, 0.085, bevel=0.018, segs=1, name="b3_AeroRib")
        vb.box(cyan_m, s * 0.78, 3.96, H + 0.06, 0.14, 0.16, 0.026, name="b3_RibGlow")

    # Twin sleek swept rear vertical tail-fins (project flush to y=-hl=-6.20!) + glowing rear light bar
    fin_yz = [(-5.45, 2.15), (-5.88, 2.15), (-hl, 4.18), (-hl, 4.62), (-5.92, 4.56), (-5.45, 3.98)]
    for s in (-1, 1):
        x0, x1 = s * 1.10, s * 1.24
        _prism_yz(vb, slate_m, min(x0, x1), max(x0, x1), fin_yz, bevel=0.014, segs=1, name="b3_TailFin")
        # Glowing cyan vertical edge blade running down rear edge of each fin
        vb.rod(cyan_m, (s * 1.17, -hl + 0.01, 4.58), (s * 1.17, -5.89, 2.18), 0.040, name="b3_FinGlow")
        vb.box(amber_m, s * 1.17, -hl + 0.01, 4.44, 0.048, 0.05, 0.24, name="b3_FinAmber")

    # Recessed rear upper glass deck, full-width horizontal LED light bar, diffuser & plate
    vb.box(mats["glass"], 0, y_tail - 0.012, 3.42, 1.98, 0.026, 0.98, name="b3_RearGlass")
    vb.box(cyan_m, 0, y_tail - 0.024, 2.66, 2.24, 0.036, 0.058, name="b3_RearCyanBar")
    vb.box(mats["tail"], 0, y_tail - 0.024, 2.52, 2.12, 0.032, 0.068, name="b3_RearRedBar")
    vb.decal(led_m, (0, y_tail - 0.028, 3.06), "-Y", 1.097, 0.240, name="b3_RearLED")
    vb.box(slate_m, 0, y_tail - 0.04, 0.60, 1.88, 0.14, 0.42, bevel=0.016, segs=1, name="b3_Diffuser")
    for s in (-1, 1):
        vb.box(teal_m, s * 0.54, y_tail - 0.10, 0.54, 0.05, 0.08, 0.26, name="b3_DiffFin")
    vb.decal(pr_m, (0, y_tail - 0.114, 0.58), "-Y", 0.500, 0.156, name="b3_RearPlate")

    # Futuristic aero camera-mirror pods sweeping forward with cyan marker tips
    for s in (-1, 1):
        vb.rod(slate_m, (s * 1.12, 4.92, 2.48), (s * 1.40, 5.26, 2.42), 0.048, name="b3_CamArm")
        vb.box(slate_m, s * 1.42, 5.28, 2.40, 0.12, 0.24, 0.10, bevel=0.020, segs=1, name="b3_CamPod")
        vb.box(cyan_m, s * 1.46, 5.38, 2.40, 0.04, 0.05, 0.032, name="b3_CamTip")

    vb.box(mats["wheel_well"], 0, -0.10, z0 - 0.02, W * 0.80, L - 0.90, 0.16, name="b3_Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r, 0.28, spoke_count=7, rim_mat=dark_rim_m)

    return vb.join_all("Mock_B3"), (L, W, H + 0.18)


def build_meowbus(col, variant, mats):
    if variant == "k1":
        return _build_hk_decker_v3(col, variant, mats)
    if variant == "k2":
        return _build_k2_hotdog(col, mats)
    if variant == "k3":
        return _build_k3_routemaster(col, mats)
    raise ValueError(f"Unknown MeowBus variant: {variant}")


def build_boroughbus(col, variant, mats):
    if variant == "b1":
        return _build_hk_decker_v3(col, variant, mats)
    if variant == "b2":
        return _build_b2_single_decker(col, mats)
    if variant == "b3":
        return _build_b3_cyber_liner(col, mats)
    raise ValueError(f"Unknown BoroughBus variant: {variant}")

