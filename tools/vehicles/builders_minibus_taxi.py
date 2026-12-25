"""Category 1 (Minibus: m1-m3) and Category 4 (Taxi: t1-t3) 3D mock builders.

Ownership:
  - m1: HK Classic 19-Seat Red Minibus (perfected v3 — preserve!)
  - m2: HK Low-Floor Swept-Nose E-Minibus (Optare-inspired, Phase 4)
  - m3: World 1960s Panorama "Samba" Surf Microbus (Phase 4)
  - t1: HK Classic 3-Box Red Urban Taxi (perfected v3 — preserve!)
  - t2: HK Modern Tall-Wagon Hybrid MPV Taxi (perfected v3 — preserve!)
  - t3: World 1950s NYC Checkered Tailfin Cruiser (Phase 4)
"""
import math
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from geom import (
    DECALS,
    HullProfile,
    VehicleBuilder,
    bilerp,
    face_normal,
    make_mat,
    make_decal_mat,
)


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
        return _build_m2(vb, mats)
    elif variant == "m3":
        return _build_m3(vb, mats)
    else:
        raise ValueError(f"Unknown minibus variant: {variant}")

    hw = W / 2.0
    hl = L / 2.0
    z0 = 0.36
    h_cant = H_roof - 0.30
    nose_rake = 0.15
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
    vb.loft(body_m, lower_stations, bevel=0.028, name="LowerHull")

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
    vb._link(bpy.data.objects.new("UpperCabShell", me), body_m, bevel=0.020)

    # 3. Seamless Roof Cap starting at the EXACT top ring of UpperCabShell (h_cant -> H_roof!)
    hw_crown = hw * 0.62
    hw_cant_mid = hw * 0.85
    roof_stations = [
        (roof_rear, [(0.0, h_cant), (hw_cant_r, h_cant), (hw_cant_r * 0.93, H_roof - 0.07), (hw_crown * 0.88, H_roof - 0.01), (0.0, H_roof - 0.005)]),
        (y_back_st, [(0.0, h_cant), (hw_cant, h_cant), (hw_cant_mid, H_roof - 0.06), (hw_crown, H_roof), (0.0, H_roof)]),
        (y_roof_f_in, [(0.0, h_cant), (hw_cant, h_cant), (hw_cant_mid, H_roof - 0.06), (hw_crown, H_roof), (0.0, H_roof)]),
        (roof_front, [(0.0, h_cant), (hw_cant_f, h_cant), (hw_cant_f * 0.92, H_roof - 0.08), (hw_crown * 0.80, H_roof - 0.02), (0.0, H_roof - 0.015)]),
    ]
    vb.loft(roof_m, roof_stations, bevel=0.032, name="RoofCap")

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

    def side_x(z):
        t = max(0.0, min(1.0, (z - H_belt) / (h_cant - H_belt)))
        return hw + (hw_cant - hw) * t

    def side_y_front(z):
        t = max(0.0, min(1.0, (z - H_belt) / (h_cant - H_belt)))
        return (y_front_st + (y_roof_f_in - y_front_st) * t) - 0.015

    door_y = 0.72
    door_w = 0.96
    door_y0 = door_y - door_w * 0.5
    door_y1 = door_y + door_w * 0.5
    y_side_r = y_back_st + 0.03

    for s in (-1, 1):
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
            n_bays = 5
            vb.surface_panel(mats["glass"], *mk_side_quad(y_side_r, yf_bot, z_gl_bot, z_gl_top, yb_top=yf_top),
                             proud=0.006, thickness=0.014, name="OffsideGlass")
            for i in range(1, n_bays):
                yp = y_side_r + (yf_top - y_side_r) * i / n_bays
                vb.surface_panel(mats["trim"], *mk_side_quad(yp - 0.022, yp + 0.022, z_gl_bot - 0.01, z_gl_top + 0.01),
                                 proud=0.011, thickness=0.012, name="OffsideMullion")
            vb.surface_panel(mats["trim"], *mk_side_quad(y_side_r, yf_tr_b, z_trans - 0.014, z_trans + 0.014, yb_top=yf_tr_t),
                             proud=0.010, thickness=0.010, name="OffsideTransom")
        else:
            n_rear = 3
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
            yp_cab = (front_start + yf_top) * 0.5
            vb.surface_panel(mats["trim"], *mk_side_quad(yp_cab - 0.022, yp_cab + 0.022, z_gl_bot - 0.01, z_gl_top + 0.01),
                             proud=0.011, thickness=0.012, name="NearsideCabMullion")
            vb.surface_panel(mats["trim"], *mk_side_quad(front_start, yf_tr_b, z_trans - 0.014, z_trans + 0.014, yb_top=yf_tr_t),
                             proud=0.010, thickness=0.010, name="NearsideTransomFront")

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

    # 6. Unified Continuous Conformal Bi-Fold Nearside Door (ZERO penetrating triangles, NO yellow bar!)
    z_door_bot = z0 + 0.055
    z_door_rock = z0 + 0.26
    z_door_top = h_cant - 0.03
    door_prof_pts = [
        (lower_prof.x_at(door_y, z_door_bot), z_door_bot),
        (hw, z_door_rock),
        (hw, H_belt),
        (side_x(z_door_top), z_door_top),
    ]
    vb.profile_strip(body_m, -1, door_y0, door_y1, door_prof_pts, x_off=0.009, inset=0.016, name="DoorPanel")
    vb.profile_strip(mats["trim"], -1, door_y0 - 0.016, door_y0, door_prof_pts, x_off=0.012, inset=0.012, name="DoorEdgeR")
    vb.profile_strip(mats["trim"], -1, door_y1, door_y1 + 0.016, door_prof_pts, x_off=0.012, inset=0.012, name="DoorEdgeF")
    vb.profile_strip(mats["trim"], -1, door_y0 - 0.016, door_y1 + 0.016,
                     [(side_x(z_door_top - 0.016), z_door_top - 0.016), (side_x(z_door_top), z_door_top)],
                     x_off=0.012, inset=0.012, name="DoorEdgeTop")
    vb.profile_strip(mats["trim"], -1, door_y - 0.013, door_y + 0.013, door_prof_pts, x_off=0.014, inset=0.010, name="DoorSeam")
    door_glass_pts = [(side_x(H_belt + 0.05), H_belt + 0.05), (side_x(z_door_top - 0.05), z_door_top - 0.05)]
    for ly0, ly1 in ((door_y0 + 0.055, door_y - 0.024), (door_y + 0.024, door_y1 - 0.055)):
        vb.profile_strip(mats["glass"], -1, ly0, ly1, door_glass_pts, x_off=0.013, inset=0.010, name="DoorGlassLeaf")
    vb.box(mats["trim"], -hw + 0.02, door_y, z0 + 0.02, 0.09, door_w + 0.04, 0.07, bevel=0.008, name="DoorStep")

    # 7. Conformal Waist Band & Kerb-View Window
    wb_bot, wb_top = H_belt - 0.12, H_belt - 0.02
    vb.conformal_side_strip(roof_m, lower_prof, +1, -hl, hl, wb_bot, wb_top, x_off=0.007, z_mids=(z0 + 0.26,), name="WaistOffside")
    vb.box(roof_m, 0.0, -hl - 0.004, (wb_bot + wb_top) * 0.5, hw_belt_r * 2.0 + 0.014, 0.014, wb_top - wb_bot, name="WaistRear")
    vb.box(roof_m, 0.0, hl + 0.004, (wb_bot + wb_top) * 0.5, hw_belt_f * 2.0 + 0.014, 0.014, wb_top - wb_bot, name="WaistFront")

    kv_y1 = y_front_st - 0.06
    kv_y0 = max(door_y1 + 0.36, kv_y1 - 0.64)
    vb.conformal_side_strip(roof_m, lower_prof, -1, -hl, door_y0 - 0.02, wb_bot, wb_top, x_off=0.007, name="WaistNS_Rear")
    vb.conformal_side_strip(roof_m, lower_prof, -1, door_y1 + 0.02, kv_y0 - 0.03, wb_bot, wb_top, x_off=0.007, name="WaistNS_Mid")
    vb.conformal_side_strip(roof_m, lower_prof, -1, kv_y1 + 0.03, hl, wb_bot, wb_top, x_off=0.007, name="WaistNS_Front")
    vb.conformal_side_strip(mats["trim"], lower_prof, -1, kv_y0, kv_y1, H_belt - 0.30, H_belt - 0.01, x_off=0.008, name="KerbViewFrame")
    vb.conformal_side_strip(mats["glass_dark"], lower_prof, -1, kv_y0 + 0.035, kv_y1 - 0.035, H_belt - 0.265, H_belt - 0.04, x_off=0.012, name="KerbViewGlass")

    mid_sill_y0 = axles[0] + r_wheel + 0.16
    mid_sill_y1 = axles[1] - r_wheel - 0.16
    vb.box(mats["bumper_dark"], hw - 0.015, (mid_sill_y0 + mid_sill_y1) * 0.5, z0 + 0.045, 0.06, mid_sill_y1 - mid_sill_y0, 0.09, bevel=0.012, name="SideSillOff")
    if door_y0 - 0.04 > mid_sill_y0 + 0.10:
        vb.box(mats["bumper_dark"], -hw + 0.015, (mid_sill_y0 + door_y0 - 0.04) * 0.5, z0 + 0.045, 0.06, (door_y0 - 0.04) - mid_sill_y0, 0.09, bevel=0.012, name="SideSillNS_R")
    if mid_sill_y1 > door_y1 + 0.14:
        vb.box(mats["bumper_dark"], -hw + 0.015, (door_y1 + 0.04 + mid_sill_y1) * 0.5, z0 + 0.045, 0.06, mid_sill_y1 - (door_y1 + 0.04), 0.09, bevel=0.012, name="SideSillNS_F")

    # 8. Roof Destination Sign Pod + A/C
    pod_w, pod_h = 1.38, 0.36
    pod_y = roof_front - 0.32
    vb.box(roof_m, 0, pod_y, H_roof + pod_h * 0.36, pod_w, 0.54, pod_h, bevel=0.065, name="RoutePod")
    vb.box(mats["trim"], 0, pod_y + 0.265, H_roof + pod_h * 0.36, pod_w - 0.12, 0.04, pod_h - 0.08, bevel=0.01, name="RouteBezel")
    vb.decal(dest_m, (0, pod_y + 0.292, H_roof + pod_h * 0.36), "+Y", pod_w - 0.18, pod_h - 0.11, name="RouteSignFront")
    vb.box(mats["white_roof"], 0, -0.85, H_roof + 0.08, W * 0.56, 1.72, 0.17, bevel=0.045, name="RoofAC")

    # 9. Flush Bumpers + Front Grille & Lamps
    fb_w, rb_w = hw_belt_f * 2.04, hw_belt_r * 2.02
    vb.box(bumper_m, 0, hl + 0.045, z0 + 0.14, fb_w, 0.14, 0.22, bevel=0.038, name="FrontBumper")
    vb.box(bumper_m, 0, -hl - 0.035, z0 + 0.14, rb_w, 0.13, 0.21, bevel=0.034, name="RearBumper")

    z_lamp = z0 + 0.49
    vb.box(mats["grille"], 0, hl + 0.005, z_lamp, fb_w * 0.46, 0.045, 0.21, bevel=0.014, name="FrontGrille")
    for gz in (-0.048, 0.048):
        vb.box(mats["chrome"], 0, hl + 0.028, z_lamp + gz, fb_w * 0.42, 0.020, 0.022, name="GrilleBar")
    for s in (-1, 1):
        vb.box(mats["trim"], s * hw_belt_f * 0.69, hl + 0.004, z_lamp, 0.32, 0.045, 0.21, bevel=0.014, name="HeadBezel")
        vb.box(mats["head"], s * hw_belt_f * 0.69, hl + 0.028, z_lamp, 0.26, 0.028, 0.16, bevel=0.016, name="Headlamp")
        vb.box(mats["amber"], s * hw_belt_f * 0.88, hl + 0.004, z_lamp, 0.08, 0.045, 0.16, bevel=0.012, name="TurnLamp")

    vb.decal(badge_m, (0, hl + 0.014, z_lamp + 0.28), "+Y", 0.48, 0.135, name="KapozenBadge")
    vb.decal(pf_m, (0, hl + 0.120, z0 + 0.14), "+Y", 0.50, 0.145, name="FrontPlate")
    vb.decal(pr_m, (0, -hl - 0.105, z0 + 0.14), "-Y", 0.50, 0.145, name="RearPlate")

    for s in (-1, 1):
        vb.box(mats["trim"], s * hw_belt_r * 0.74, -hl - 0.005, z0 + 0.54, 0.26, 0.036, 0.32, bevel=0.012, name="TailFrame")
        vb.box(mats["tail"], s * hw_belt_r * 0.74, -hl - 0.022, z0 + 0.48, 0.22, 0.022, 0.18, bevel=0.010, name="TailLamp")
        vb.box(mats["amber"], s * hw_belt_r * 0.74, -hl - 0.022, z0 + 0.62, 0.22, 0.022, 0.09, bevel=0.008, name="RearTurn")
        vb.box(mats["tail"], s * hw_cant_r * 0.78, roof_rear - 0.008, h_cant + 0.10, 0.10, 0.026, 0.055, name="RearMarker")
    vb.conformal_side_strip(mats["grille"], lower_prof, -1, -1.32, -0.78, z0 + 0.18, z0 + 0.48, x_off=0.008, name="SideVent")

    fn_win = face_normal(f_bl, f_br, f_tr, f_tl)
    for u0, u1 in ((0.22, 0.42), (0.50, 0.67)):
        p_w0 = bilerp(f_bl, f_br, f_tr, f_tl, u0, 0.03)
        p_w1 = bilerp(f_bl, f_br, f_tr, f_tl, u1, 0.34)
        vb.rod(mats["trim"], p_w0 + fn_win * 0.015, p_w1 + fn_win * 0.015, 0.022, name="Wiper")
    for s in (-1, 1):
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

    vb.face_decal(fare_m, f_bl, f_br, f_tr, f_tl, 0.69, 0.91, 0.07, 0.31, proud=0.012, name="FareCard")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.04, W * 0.80, L - 0.45, 0.14, name="Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=6)

    return vb.join_all("Mock_M1"), (L, W, H_roof + 0.34)


def build_taxi(col, variant, mats):
    vb = VehicleBuilder(col)

    if variant == "t3":
        return _build_t3(vb, mats)

    red_m = make_mat(f"{variant}_Red", "#c21b22", rough=0.20, coat=0.92)
    silver_m = mats["silver_roof"]
    roof_f_m = make_decal_mat("Taxi_RoofF", DECALS / "taxi_roof_front.png", emit_day=0.35, emit_night=1.55, fallback_hex="#f8f6f0")
    roof_s_m = make_decal_mat("Taxi_RoofS", DECALS / "taxi_roof_side.png", emit_day=0.30, emit_night=1.40, fallback_hex="#f8f6f0")
    door_m = make_decal_mat("Taxi_Door", DECALS / "taxi_door.png", rough=0.22, fallback_hex="#c21b22", alpha=True)
    hire_m = make_decal_mat("Taxi_Hire", DECALS / "taxi_for_hire.png", emit_day=0.40, emit_night=1.90, fallback_hex="#d81c20")
    seats_m = make_decal_mat(f"{variant}_Seats", DECALS / ("taxi_seats_5.png" if variant == "t1" else "taxi_seats_4.png"), fallback_hex="#16804c")
    pf_m = make_decal_mat(f"{variant}_PF", DECALS / f"plate_{variant}_f.png", fallback_hex="#f0f0e8")
    pr_m = make_decal_mat(f"{variant}_PR", DECALS / f"plate_{variant}_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a")

    if variant == "t1":
        # T1 Classic 3-Box Heritage Sedan (4.68m x 1.72m x 1.51m)
        L, W, H_belt, H_roof = 4.68, 1.72, 0.89, 1.51
        r_wheel, w_wheel, axles = 0.31, 0.21, [-1.38, 1.40]
        hw, hl = W / 2.0, L / 2.0
        z0 = 0.24
        hood_y = hl - 1.22
        boot_y = -hl + 0.90
        roof_r0 = boot_y + 0.44
        roof_r1 = hood_y - 0.48
        hw_nose = hw * 0.92
        hw_tail = hw * 0.93

        lower_st = [
            (-hl, [(0.0, z0 + 0.06), (hw * 0.90, z0 + 0.06), (hw_tail, z0 + 0.26), (hw_tail, H_belt - 0.03), (0.0, H_belt - 0.015)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.28), (hw * 0.98, H_belt), (0.0, H_belt)]),
            (boot_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.28), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.97, z0 + 0.26), (hw * 0.95, H_belt - 0.06), (0.0, H_belt - 0.04)]),
            (hl, [(0.0, z0 + 0.06), (hw * 0.89, z0 + 0.06), (hw_nose, z0 + 0.26), (hw_nose, H_belt - 0.10), (0.0, H_belt - 0.08)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.034, name="SedanLower")

        bot_w = hw * 0.95
        top_w = hw * 0.78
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
        vb._link(bpy.data.objects.new("SedanSilverGreenhouse", me), silver_m, bevel=0.030)

        f_bl, f_br = Vector((bot_w, hood_y, H_belt)), Vector((-bot_w, hood_y, H_belt))
        f_tr, f_tl = Vector((-top_w, roof_r1, H_roof)), Vector((top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], f_bl, f_br, f_tr, f_tl, 0.075, 0.925, 0.05, 0.87, proud=0.005, thickness=0.012, bevel=0.003, name="FrontGlass")

        r_bl, r_br = Vector((-bot_w, boot_y, H_belt)), Vector((bot_w, boot_y, H_belt))
        r_tr, r_tl = Vector((top_w, roof_r0, H_roof)), Vector((-top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], r_bl, r_br, r_tr, r_tl, 0.11, 0.89, 0.06, 0.86, proud=0.005, thickness=0.012, bevel=0.003, name="RearGlass")

        ns_bl, ns_br = Vector((-bot_w, hood_y, H_belt)), Vector((-bot_w, boot_y, H_belt))
        ns_tr, ns_tl = Vector((-top_w, roof_r0, H_roof)), Vector((-top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, 0.07, 0.46, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassNS_F")
        vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, 0.52, 0.87, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassNS_R")

        os_bl, os_br = Vector((bot_w, boot_y, H_belt)), Vector((bot_w, hood_y, H_belt))
        os_tr, os_tl = Vector((top_w, roof_r1, H_roof)), Vector((top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, 0.13, 0.48, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassOS_R")
        vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, 0.54, 0.93, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="SideGlassOS_F")

        mid_rub_len = (axles[1] - r_wheel - 0.14) - (axles[0] + r_wheel + 0.14)
        mid_rub_y = (axles[0] + axles[1]) * 0.5
        rub_z = z0 + 0.23
        roof_cy = (roof_r0 + roof_r1) * 0.5
        for s in (-1, 1):
            vb.box(mats["bumper_dark"], s * (hw + 0.004), mid_rub_y, rub_z, 0.022, mid_rub_len, 0.052, bevel=0.008, name="RubStrip")
            for hy in (-0.54, 0.34):
                vb.box(mats["chrome"], s * (hw + 0.012), hy, H_belt - 0.09, 0.026, 0.13, 0.032, bevel=0.006, name="Handle")
            vb.box(mats["trim"], s * (hw + 0.075), hood_y - 0.14, H_belt + 0.05, 0.14, 0.10, 0.09, bevel=0.020, name="Mirror")
            vb.decal(door_m, (s * (hw + 0.009), -0.46, (rub_z + 0.026 + H_belt - 0.106) * 0.5), "-X" if s < 0 else "+X", 0.34, 0.26, name="DoorTaxiText")

        fb_w, rb_w = hw_nose * 2.02, hw_tail * 2.02
        vb.box(mats["bumper_dark"], 0, hl + 0.04, z0 + 0.16, fb_w, 0.13, 0.18, bevel=0.030, name="FrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.04, z0 + 0.16, rb_w, 0.13, 0.18, bevel=0.030, name="RearBumper")

        z_lamp, h_lamp = z0 + 0.43, 0.18
        vb.box(mats["chrome"], 0, hl + 0.006, z_lamp, fb_w * 0.42, 0.040, h_lamp, bevel=0.012, name="GrilleFrame")
        vb.box(mats["grille"], 0, hl + 0.020, z_lamp, fb_w * 0.38, 0.024, h_lamp - 0.036, bevel=0.008, name="GrilleCore")
        vb.box(mats["chrome"], 0, hl + 0.032, z_lamp, fb_w * 0.38, 0.016, 0.022, name="GrilleSplitBar")
        for s in (-1, 1):
            vb.box(mats["head"], s * hw_nose * 0.66, hl + 0.008, z_lamp, 0.28, 0.042, h_lamp, bevel=0.016, name="Headlamp")
            vb.box(mats["amber"], s * hw_nose * 0.89, hl + 0.004, z_lamp, 0.085, 0.046, h_lamp - 0.01, bevel=0.012, name="FrontInd")
            vb.box(mats["tail"], s * hw_tail * 0.70, -hl - 0.006, z_lamp + 0.02, 0.32, 0.044, h_lamp, bevel=0.014, name="TailLamp")
            vb.box(mats["amber"], s * hw_tail * 0.90, -hl - 0.008, z_lamp + 0.02, 0.085, 0.042, h_lamp - 0.02, bevel=0.010, name="RearInd")

        vb.rod(mats["trim"], (0.0, -hl + 0.34, H_belt - 0.02), (0.0, -hl + 0.22, H_belt + 0.44), 0.012, name="WhipAntenna")
        roof_sign_y, roof_sign_z = roof_cy + 0.08, H_roof + 0.095
        sign_w, sign_h = 0.56, 0.18
        fb_face_y, rb_face_y = hl + 0.109, -hl - 0.109
        badge_z, seats_x = z0 + 0.16, hw_nose * 0.65

    elif variant == "t2":
        # T2: Modern Tall-Wagon Hybrid MPV Taxi (4.42m x 1.72m x 1.75m)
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

        lower_st = [
            (-hl, [(0.0, z0 + 0.05), (hw * 0.92, z0 + 0.05), (hw_tail, z0 + 0.30), (hw_tail, H_belt), (0.0, H_belt)]),
            (-hl + 0.14, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hood_y, [(0.0, z0), (hw * 0.97, z0), (hw, z0 + 0.30), (hw, H_belt), (0.0, H_belt)]),
            (hl - 0.14, [(0.0, z0), (hw * 0.95, z0), (hw * 0.97, z0 + 0.28), (hw * 0.95, H_belt - 0.06), (0.0, H_belt - 0.04)]),
            (hl, [(0.0, z0 + 0.06), (hw * 0.89, z0 + 0.06), (hw_nose, z0 + 0.28), (hw_nose, H_belt - 0.10), (0.0, H_belt - 0.08)]),
        ]
        vb.loft(red_m, lower_st, bevel=0.036, name="MPVLower")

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

        f_bl, f_br = Vector((bot_w, hood_y, H_belt)), Vector((-bot_w, hood_y, H_belt))
        f_tr, f_tl = Vector((-top_w, roof_r1, H_roof)), Vector((top_w, roof_r1, H_roof))
        vb.face_inset_panel(mats["glass_cab"], f_bl, f_br, f_tr, f_tl, 0.075, 0.925, 0.05, 0.86, proud=0.005, thickness=0.012, bevel=0.003, name="MPVFrontGlass")

        r_bl, r_br = Vector((-bot_w, rear_y, H_belt)), Vector((bot_w, rear_y, H_belt))
        r_tr, r_tl = Vector((top_w, roof_r0, H_roof)), Vector((-top_w, roof_r0, H_roof))
        vb.face_inset_panel(mats["glass_cab"], r_bl, r_br, r_tr, r_tl, 0.11, 0.89, 0.07, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name="MPVRearGlass")

        ns_bl, ns_br = Vector((-bot_w, hood_y, H_belt)), Vector((-bot_w, rear_y, H_belt))
        ns_tr, ns_tl = Vector((-top_w, roof_r0, H_roof)), Vector((-top_w, roof_r1, H_roof))
        for u0, u1, nm in ((0.06, 0.33, "NS_F"), (0.39, 0.67, "NS_M"), (0.73, 0.92, "NS_R")):
            vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, u0, u1, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name=f"MPVGlass_{nm}")

        os_bl, os_br = Vector((bot_w, rear_y, H_belt)), Vector((bot_w, hood_y, H_belt))
        os_tr, os_tl = Vector((top_w, roof_r1, H_roof)), Vector((top_w, roof_r0, H_roof))
        for u0, u1, nm in ((0.08, 0.27, "OS_R"), (0.33, 0.61, "OS_M"), (0.67, 0.94, "OS_F")):
            vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, u0, u1, 0.05, 0.85, proud=0.005, thickness=0.012, bevel=0.003, name=f"MPVGlass_{nm}")

        for s in (-1, 1):
            vb.box(mats["trim"], s * (hw + 0.004), -1.35, H_belt - 0.08, 0.018, 0.86, 0.022, name="SlideTrack")
            for hy in (-0.72, 0.10):
                vb.box(mats["chrome"], s * (hw + 0.012), hy, H_belt - 0.14, 0.026, 0.13, 0.032, bevel=0.006, name="Handle")
            vb.rod(mats["trim"], (s * hw * 0.86, hl - 0.52, H_belt - 0.06), (s * (hw + 0.04), hl - 0.48, H_belt + 0.10), 0.028, name="FenderMirrorStalk")
            vb.box(mats["chrome"], s * (hw + 0.05), hl - 0.48, H_belt + 0.13, 0.12, 0.085, 0.10, bevel=0.022, name="FenderMirrorHead")
            vb.decal(door_m, (s * (hw + 0.009), -0.45, H_belt - 0.36), "-X" if s < 0 else "+X", 0.34, 0.26, name="DoorTaxiText")

        fb_w, rb_w = hw_nose * 2.02, hw_tail * 2.02
        vb.box(mats["bumper_dark"], 0, hl + 0.03, z0 + 0.21, fb_w, 0.15, 0.32, bevel=0.035, name="MPVFrontBumper")
        vb.box(mats["bumper_dark"], 0, -hl - 0.03, z0 + 0.20, rb_w, 0.14, 0.30, bevel=0.035, name="MPVRearBumper")

        z_lamp, h_lamp = z0 + 0.52, 0.20
        vb.box(mats["grille"], 0, hl + 0.010, z_lamp, fb_w * 0.46, 0.045, h_lamp + 0.02, bevel=0.016, name="MPVGrille")
        for gz in (-0.05, 0.05):
            vb.box(mats["alloy"], 0, hl + 0.034, z_lamp + gz, fb_w * 0.40, 0.018, 0.022, name="MPVBar")
        for s in (-1, 1):
            vb.box(mats["head_led"], s * hw_nose * 0.69, hl + 0.010, z_lamp, 0.26, 0.045, h_lamp, bevel=0.020, name="MPVHead")
            vb.box(mats["amber"], s * hw_nose * 0.89, hl + 0.005, z_lamp, 0.075, 0.048, h_lamp - 0.02, bevel=0.010, name="MPVInd")
            vb.box(mats["tail"], s * hw_tail * 0.84, -hl - 0.006, z0 + 0.58, 0.14, 0.042, 0.26, bevel=0.014, name="MPVTail")
            vb.box(mats["amber"], s * hw_tail * 0.84, -hl - 0.008, z0 + 0.40, 0.13, 0.038, 0.09, bevel=0.010, name="MPVRearInd")

        roof_sign_y, roof_sign_z = 0.36, H_roof + 0.095
        sign_w, sign_h = 0.58, 0.19
        fb_face_y, rb_face_y = hl + 0.109, -hl - 0.104
        badge_z, seats_x = z0 + 0.20, hw_nose * 0.66
    else:
        raise ValueError(f"Unknown taxi variant: {variant}")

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

    fn_win = face_normal(f_bl, f_br, f_tr, f_tl)
    for u0, u1 in ((0.18, 0.42), (0.48, 0.61)):
        p_w0 = bilerp(f_bl, f_br, f_tr, f_tl, u0, 0.04)
        p_w1 = bilerp(f_bl, f_br, f_tr, f_tl, u1, 0.24)
        vb.rod(mats["trim"], p_w0 + fn_win * 0.014, p_w1 + fn_win * 0.014, 0.014, name="TaxiWiper")

    vb.face_decal(hire_m, f_bl, f_br, f_tr, f_tl, 0.64, 0.84, 0.09, 0.30, proud=0.011, name="ForHireFlag")

    vb.box(mats["wheel_well"], 0, 0, z0 - 0.02, W * 0.78, L - 0.46, 0.12, name="Chassis")
    for ay in axles:
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=5)

    return vb.join_all(f"Mock_{variant.upper()}"), (L, W, roof_sign_z + sign_h / 2.0)


# ---------------------------------------------------------------------------
# Phase 4 Helpers (oriented Y cylinders, wheel-arch flares, UV sub-decals)
# ---------------------------------------------------------------------------
def _cyl_y(vb, mat, cx, cy, cz, r1, r2, depth, segs=20, bevel=0.0, name="CylY", smooth=True):
    """Cone/cylinder along +Y (r1 at -Y rear end, r2 at +Y front end)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    bmesh.ops.rotate(bm, matrix=Matrix.Rotation(-math.pi / 2.0, 3, "X"), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return vb._link(bpy.data.objects.new(name, me), mat, bevel=bevel, segs=2, smooth=smooth)


def _add_wheel_arch(vb, mat, side, x_surf, ay, r_center_z, r_in, r_out, thickness=0.030, segs=12, z_floor=0.05, name="WheelArch"):
    """Crisp semicircular wheel-arch flare/trim ring clamped safely above z_floor."""
    bm = bmesh.new()
    rings = []
    a0 = math.radians(-16.0)
    a1 = math.radians(196.0)
    x_in = x_surf - side * (thickness * 0.45)
    x_out = x_surf + side * (thickness * 0.55)
    for i in range(segs + 1):
        ang = a0 + (a1 - a0) * i / segs
        ca, sa = math.cos(ang), math.sin(ang)
        yi, zi = ay + ca * r_in, max(z_floor, r_center_z + sa * r_in)
        yo, zo = ay + ca * r_out, max(z_floor, r_center_z + sa * r_out)
        rings.append((
            bm.verts.new((x_in, yi, zi)),
            bm.verts.new((x_out, yi, zi)),
            bm.verts.new((x_out, yo, zo)),
            bm.verts.new((x_in, yo, zo)),
        ))
    for i in range(segs):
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
    return vb._link(bpy.data.objects.new(name, me), mat, smooth=False)


def _decal_quad_uv(vb, mat, p00, p10, p11, p01, u0=0.0, u1=1.0, v0=0.0, v1=1.0, proud=0.008, name="DecalUV"):
    """Quad decal with explicit UV rectangle (used to keep checkerboard squares exact)."""
    p00, p10, p11, p01 = Vector(p00), Vector(p10), Vector(p11), Vector(p01)
    n = face_normal(p00, p10, p11, p01)
    pts = [tuple(p + n * proud) for p in (p00, p10, p11, p01)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts, [], [(0, 1, 2, 3)])
    me.update()
    uv_layer = me.uv_layers.new(name="UVMap")
    uv_layer.active = True
    uv_layer.active_render = True
    for i, uv in enumerate(((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        uv_layer.data[i].uv = uv
    return vb._link(bpy.data.objects.new(name, me), mat)


def _build_multi_ring_shell(vb, mat, rings_pts, bevel=0.0, smooth=False, name="MultiRingShell"):
    """Closed watertight loft across rings_pts (each ring is a CCW list of 3D coords)."""
    bm = bmesh.new()
    rings = [[bm.verts.new(p) for p in r] for r in rings_pts]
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
    return vb._link(bpy.data.objects.new(name, me), mat, bevel=bevel, segs=2, smooth=smooth)


def _poly_side_ribbon(vb, mat, side, pts_yz, x_at_yz, x_off=0.009, thickness=0.014, name="SideRibbon"):
    """Conformal ribbon along a sequence of (y0, y1, z0, z1) pairs on side -1/+1."""
    bm = bmesh.new()
    bot_out, top_out, bot_in, top_in = [], [], [], []
    for y, zb, zt in pts_yz:
        xb = x_at_yz(y, zb)
        xt = x_at_yz(y, zt)
        bot_out.append(bm.verts.new((side * (xb + x_off), y, zb)))
        top_out.append(bm.verts.new((side * (xt + x_off), y, zt)))
        bot_in.append(bm.verts.new((side * max(0.0, xb + x_off - thickness), y, zb)))
        top_in.append(bm.verts.new((side * max(0.0, xt + x_off - thickness), y, zt)))
    k = len(pts_yz)
    for i in range(k - 1):
        bm.faces.new((bot_out[i], bot_out[i + 1], top_out[i + 1], top_out[i]))
        bm.faces.new((bot_in[i + 1], bot_in[i], top_in[i], top_in[i + 1]))
        bm.faces.new((top_out[i], top_out[i + 1], top_in[i + 1], top_in[i]))
        bm.faces.new((bot_in[i], bot_in[i + 1], bot_out[i + 1], bot_out[i]))
    bm.faces.new((bot_in[0], bot_out[0], top_out[0], top_in[0]))
    bm.faces.new((bot_out[-1], bot_in[-1], top_in[-1], top_out[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return vb._link(bpy.data.objects.new(name, me), mat, smooth=False)


# ---------------------------------------------------------------------------
# M2: HK Low-Floor Swept-Nose E-Minibus (Optare Solo SR-inspired, ref minibus_optare_2020.jpg)
# ---------------------------------------------------------------------------
def _build_m2(vb, mats):
    L, W, H_roof = 7.25, 2.18, 2.76
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.22
    H_belt = 1.02
    h_cant = 2.34
    nose_rake = 0.58
    axles = [-2.48, 2.52]
    r_wheel, w_wheel = 0.35, 0.24

    emerald_m = make_mat("M2_Emerald", "#10784e", rough=0.22, coat=0.88)
    ivory_m = make_mat("M2_Ivory", "#f0ebd8", rough=0.24, coat=0.84)
    mint_m = make_mat("M2_Mint", "#4ed488", rough=0.22, coat=0.84)
    trim_dark_m = make_mat("M2_GlassTrim", "#121d24", rough=0.18, coat=0.86)
    dest_m = make_decal_mat("M2_Dest", DECALS / "dest_m2_ev.png", emit_day=0.80, emit_night=3.2, fallback_hex="#14181c", alpha=False)
    cant_m = make_decal_mat("M2_Cant", DECALS / "cantrail_green.png", fallback_hex="#10784e", alpha=True)
    fare_m = make_decal_mat("M2_Fare", DECALS / "fare_m2.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8", alpha=False)
    badge_m = make_decal_mat("M2_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830", alpha=False)
    pf_m = make_decal_mat("M2_PF", DECALS / "plate_m2_f.png", fallback_hex="#f0f0e8", alpha=False)
    pr_m = make_decal_mat("M2_PR", DECALS / "plate_m2_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a", alpha=False)

    # 1. Ultra-low-floor lower hull (warm ivory, rounded short swept nose)
    lower_stations = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.90, z0 + 0.06), (hw * 0.955, z0 + 0.24), (hw * 0.955, H_belt), (0.0, H_belt)]),
        (-hl + 0.145, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.22), (hw, H_belt), (0.0, H_belt)]),
        (3.34, [(0.0, z0), (hw * 0.96, z0), (hw, z0 + 0.22), (hw, H_belt), (0.0, H_belt)]),
        (3.545, [(0.0, z0 + 0.03), (hw * 0.90, z0 + 0.03), (hw * 0.935, z0 + 0.26), (hw * 0.925, 0.92), (0.0, 0.92)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.85, z0 + 0.08), (hw * 0.905, z0 + 0.28), (hw * 0.895, 0.72), (0.0, 0.72)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(ivory_m, lower_stations, bevel=0.026, name="M2_LowerHull")

    # 2. Multi-ring swept upper cabin shell (flush dark glazing surround, raked nose_rake=0.58)
    # Each ring: (z_rear, z_front, y_r, y_rs, y_fs, y_f, xr, xrs, xfs, xf)
    cab_spec = [
        (H_belt - 0.008, 0.912, -hl, -hl + 0.145, 3.34, 3.545, hw * 0.955, hw, hw, hw * 0.925),
        (1.44, 1.40, -hl + 0.020, -hl + 0.145, 3.20, 3.365, hw * 0.945, hw * 0.985, hw * 0.985, hw * 0.915),
        (1.90, 1.88, -hl + 0.042, -hl + 0.145, 3.05, 3.185, hw * 0.930, hw * 0.965, hw * 0.965, hw * 0.900),
        (h_cant + 0.008, h_cant + 0.008, -hl + 0.065, -hl + 0.145, 2.90, hl - nose_rake, hw * 0.915, hw * 0.945, hw * 0.945, hw * 0.875),
    ]
    cab_rings = []
    for zr, zf, yr, yrs, yfs, yf, xr, xrs, xfs, xf in cab_spec:
        cab_rings.append([
            (xr, yr, zr),
            (xrs, yrs, zr),
            (xfs, yfs, zr),
            (xf, yf, zf),
            (-xf, yf, zf),
            (-xfs, yfs, zr),
            (-xrs, yrs, zr),
            (-xr, yr, zr),
        ])
    _build_multi_ring_shell(vb, trim_dark_m, cab_rings, bevel=0.016, name="M2_UpperCabShell")

    # 3. Seamless arched emerald roof cap with sloped integrated destination brow
    roof_front = hl - nose_rake  # 3.045
    roof_rear = -hl + 0.065      # -3.560
    y_brow_top = 2.74
    z_brow_top = 2.68
    roof_stations = [
        (roof_rear, [(0.0, h_cant), (hw * 0.915, h_cant), (hw * 0.84, 2.66), (hw * 0.56, H_roof - 0.05), (0.0, H_roof - 0.03)]),
        (-hl + 0.145, [(0.0, h_cant), (hw * 0.945, h_cant), (hw * 0.875, 2.66), (hw * 0.58, H_roof), (0.0, H_roof)]),
        (2.46, [(0.0, h_cant), (hw * 0.945, h_cant), (hw * 0.875, 2.66), (hw * 0.58, H_roof), (0.0, H_roof)]),
        (y_brow_top, [(0.0, h_cant), (hw * 0.910, h_cant), (hw * 0.820, z_brow_top), (hw * 0.54, z_brow_top + 0.004), (0.0, z_brow_top + 0.006)]),
        (roof_front, [(0.0, h_cant), (hw * 0.875, h_cant), (hw * 0.855, h_cant + 0.025), (hw * 0.54, h_cant + 0.028), (0.0, h_cant + 0.030)]),
    ]
    vb.loft(emerald_m, roof_stations, bevel=0.022, name="M2_RoofCap")

    # Exact linear brow plane connecting top of curved windscreen (y=3.045, z=2.34) to (y=2.74, z=2.68)
    br_bl = Vector((hw * 0.855, roof_front, h_cant + 0.025))
    br_br = Vector((-hw * 0.855, roof_front, h_cant + 0.025))
    br_tr = Vector((-hw * 0.820, y_brow_top, z_brow_top + 0.004))
    br_tl = Vector((hw * 0.820, y_brow_top, z_brow_top + 0.004))
    vb.face_inset_panel(trim_dark_m, br_bl, br_br, br_tr, br_tl, 0.03, 0.97, 0.02, 0.98, proud=0.012, thickness=0.022, bevel=0.005, name="M2_DestBrow")
    # dest_m2_ev.png aspect 3.429:1 -> width 1.24m, slant height 0.362m
    brow_w = (br_bl - br_br).length
    brow_h = (br_tl - br_bl).length
    du = min(0.42, (1.24 / brow_w) * 0.5)
    dv = min(0.46, (0.362 / brow_h) * 0.5)
    vb.face_decal(dest_m, br_bl, br_br, br_tr, br_tl, 0.5 - du, 0.5 + du, 0.5 - dv, 0.5 + dv, proud=0.026, name="M2_RouteSign")

    # Rounded EV rooftop battery pod (forward-to-mid roof) with mint accent side stripe
    vb.box(mats["white_roof"], 0.0, 0.16, H_roof + 0.08, 1.36, 3.68, 0.17, bevel=0.068, segs=3, name="M2_EVBatteryPod")
    for s in (-1, 1):
        vb.box(mint_m, s * 0.684, 0.16, H_roof + 0.075, 0.016, 2.86, 0.042, bevel=0.006, name="M2_PodMintStripe")

    # 4. Curved 3-segment swept panoramic windscreen + slim curved ivory A-pillar cheeks
    f_pts = [(spec[9], spec[5], spec[1]) for spec in cab_spec]
    f_pts[0] = (hw * 0.925, 3.545, 0.92)
    f_pts[-1] = (hw * 0.875, roof_front, h_cant)
    for k in range(3):
        x0, y0, z_a = f_pts[k]
        x1, y1, z_b = f_pts[k + 1]
        q_bl, q_br = Vector((x0, y0, z_a)), Vector((-x0, y0, z_a))
        q_tr, q_tl = Vector((-x1, y1, z_b)), Vector((x1, y1, z_b))
        vb.face_inset_panel(mats["glass_dark"], q_bl, q_br, q_tr, q_tl, 0.042, 0.958, 0.01, 0.99, proud=0.007, thickness=0.014, name=f"M2_Windscreen_{k}")
        # Slim ivory outer A-pillar cheek rising cleanly along the swept curve (matching ref photo)
        for s in (-1, 1):
            if s > 0:
                p_bl, p_br = Vector((x0, y0, z_a)), Vector((x0 * 0.945, y0, z_a))
                p_tr, p_tl = Vector((x1 * 0.945, y1, z_b)), Vector((x1, y1, z_b))
            else:
                p_bl, p_br = Vector((-x0 * 0.945, y0, z_a)), Vector((-x0, y0, z_a))
                p_tr, p_tl = Vector((-x1, y1, z_b)), Vector((-x1 * 0.945, y1, z_b))
            vb.surface_panel(ivory_m, p_bl, p_br, p_tr, p_tl, proud=0.012, thickness=0.016, name=f"M2_APillarCheek_{k}")

    # Fare card cleanly on lower nearside windscreen segment (aspect 1.714:1)
    f0_bl = Vector((f_pts[0][0], f_pts[0][1], f_pts[0][2]))
    f0_br = Vector((-f_pts[0][0], f_pts[0][1], f_pts[0][2]))
    f0_tr = Vector((-f_pts[1][0], f_pts[1][1], f_pts[1][2]))
    f0_tl = Vector((f_pts[1][0], f_pts[1][1], f_pts[1][2]))
    vb.face_decal(fare_m, f0_bl, f0_br, f0_tr, f0_tl, 0.69, 0.91, 0.14, 0.62, proud=0.014, name="M2_FareCard")

    # Twin opposing/parallel wipers anchored at windscreen base
    fn_w0 = face_normal(f0_bl, f0_br, f0_tr, f0_tl)
    for u0, u1 in ((0.22, 0.44), (0.50, 0.67)):
        p_w0 = bilerp(f0_bl, f0_br, f0_tr, f0_tl, u0, 0.05)
        p_w1 = bilerp(f0_bl, f0_br, f0_tr, f0_tl, u1, 0.72)
        vb.rod(mats["trim"], p_w0 + fn_w0 * 0.018, p_w1 + fn_w0 * 0.018, 0.022, name="M2_Wiper")

    # 5. Flush wrap-around rear glazing & side glazing (3 stacked rings matching UpperCabShell)
    r_pts = [(spec[6], spec[2], spec[0]) for spec in cab_spec]
    r_pts[0] = (hw * 0.955, -hl, H_belt)
    r_pts[-1] = (hw * 0.915, roof_rear, h_cant)
    for k in range(3):
        x0, y0, z_a = r_pts[k]
        x1, y1, z_b = r_pts[k + 1]
        r_bl, r_br = Vector((-x0, y0, z_a)), Vector((x0, y0, z_a))
        r_tr, r_tl = Vector((x1, y1, z_b)), Vector((-x1, y1, z_b))
        vb.face_inset_panel(mats["glass"], r_bl, r_br, r_tr, r_tl, 0.06, 0.94, 0.04, 0.94, proud=0.007, thickness=0.014, name=f"M2_RearGlass_{k}")

    # Side glazing spans using exact ring x & raked front y coordinates
    def _m2_side_quad(s, y_rear, y_front_b, y_front_t, k):
        z_a = H_belt if k == 0 else cab_spec[k][0]
        z_b = h_cant if k == 2 else cab_spec[k + 1][0]
        x_a = cab_spec[k][7]
        x_b = cab_spec[k + 1][7]
        if s < 0:
            return (Vector((-x_a, y_front_b, z_a)), Vector((-x_a, y_rear, z_a)),
                    Vector((-x_b, y_rear, z_b)), Vector((-x_b, y_front_t, z_b)))
        return (Vector((x_a, y_rear, z_a)), Vector((x_a, y_front_b, z_a)),
                Vector((x_b, y_front_t, z_b)), Vector((x_b, y_rear, z_b)))

    door_y0, door_y1 = 0.75, 1.95  # wide 1.20m low-floor wheelchair door cleanly between axles!
    door_ym = (door_y0 + door_y1) * 0.5
    y_side_r = -hl + 0.22
    y_fs_ring = [3.30, 3.16, 3.01, 2.86]
    for s in (-1, 1):
        for k in range(3):
            yfb, yft = y_fs_ring[k], y_fs_ring[k + 1]
            if s > 0:
                vb.surface_panel(mats["glass"], *_m2_side_quad(s, y_side_r, yfb, yft, k), proud=0.007, thickness=0.012, name=f"M2_OSGlass_{k}")
                for my in (-2.25, -1.05, 0.15, 1.35, 2.25):
                    vb.surface_panel(trim_dark_m, *_m2_side_quad(s, my - 0.028, my + 0.028, my + 0.028, k), proud=0.012, thickness=0.012, name="M2_OSMullion")
            else:
                vb.surface_panel(mats["glass"], *_m2_side_quad(s, y_side_r, door_y0 - 0.04, door_y0 - 0.04, k), proud=0.007, thickness=0.012, name=f"M2_NSGlassR_{k}")
                for my in (-2.25, -1.05, 0.05):
                    vb.surface_panel(trim_dark_m, *_m2_side_quad(s, my - 0.028, my + 0.028, my + 0.028, k), proud=0.012, thickness=0.012, name="M2_NSMullion")
                vb.surface_panel(mats["glass"], *_m2_side_quad(s, door_y1 + 0.04, yfb, yft, k), proud=0.007, thickness=0.012, name=f"M2_NSGlassF_{k}")
        # Slim horizontal transom bar at z=1.90
        if s > 0:
            vb.surface_panel(trim_dark_m,
                             Vector((cab_spec[2][7], y_side_r, 1.882)), Vector((cab_spec[2][7], 3.01, 1.882)),
                             Vector((cab_spec[2][7], 3.01, 1.918)), Vector((cab_spec[2][7], y_side_r, 1.918)),
                             proud=0.012, thickness=0.012, name="M2_OSTransom")
        else:
            vb.surface_panel(trim_dark_m,
                             Vector((-cab_spec[2][7], door_y0 - 0.04, 1.882)), Vector((-cab_spec[2][7], y_side_r, 1.882)),
                             Vector((-cab_spec[2][7], y_side_r, 1.918)), Vector((-cab_spec[2][7], door_y0 - 0.04, 1.918)),
                             proud=0.012, thickness=0.012, name="M2_NSTransomR")
            vb.surface_panel(trim_dark_m,
                             Vector((-cab_spec[2][7], 3.01, 1.882)), Vector((-cab_spec[2][7], door_y1 + 0.04, 1.882)),
                             Vector((-cab_spec[2][7], door_y1 + 0.04, 1.918)), Vector((-cab_spec[2][7], 3.01, 1.918)),
                             proud=0.012, thickness=0.012, name="M2_NSTransomF")

        # Cantrail green lettering decal (aspect 12:1 -> 3.60m x 0.295m on flat roof flank)
        ya_c, yb_c = -1.95, 1.65
        zc0, zc1 = 2.37, 2.65
        xc0 = hw * 0.945 + (hw * 0.875 - hw * 0.945) * ((zc0 - h_cant) / (2.66 - h_cant))
        xc1 = hw * 0.945 + (hw * 0.875 - hw * 0.945) * ((zc1 - h_cant) / (2.66 - h_cant))
        if s < 0:
            c_pts = (Vector((-xc0, yb_c, zc0)), Vector((-xc0, ya_c, zc0)),
                     Vector((-xc1, ya_c, zc1)), Vector((-xc1, yb_c, zc1)))
        else:
            c_pts = (Vector((xc0, ya_c, zc0)), Vector((xc0, yb_c, zc0)),
                     Vector((xc1, yb_c, zc1)), Vector((xc1, ya_c, zc1)))
        vb.surface_decal(cant_m, *c_pts, proud=0.008, name="M2_CantrailText")

    # 6. Wide Double-Leaf Glazed Low-Floor Wheelchair Door (y=[0.75, 1.95]) + Yellow Ramp Threshold
    def _m2_door_x(z):
        if z <= z0 + 0.22:
            return hw * 0.96 + (hw - hw * 0.96) * ((z - z0) / 0.22)
        if z <= H_belt:
            return hw
        for k in range(3):
            za = H_belt if k == 0 else cab_spec[k][0]
            zb = h_cant if k == 2 else cab_spec[k + 1][0]
            if za <= z <= zb:
                t = (z - za) / (zb - za)
                return cab_spec[k][7] + (cab_spec[k + 1][7] - cab_spec[k][7]) * t
        return cab_spec[-1][7]

    d_pts = [(_m2_door_x(z), z) for z in (0.28, 0.44, 0.92, 1.44, 1.90, 2.30)]
    vb.profile_strip(trim_dark_m, -1, door_y0 - 0.025, door_y1 + 0.025, d_pts, x_off=0.011, inset=0.012, name="M2_DoorFrame")
    # Emerald lower kick panel & mint accent stripe on both leaves
    for ly0, ly1 in ((door_y0 + 0.025, door_ym - 0.018), (door_ym + 0.018, door_y1 - 0.025)):
        vb.profile_strip(emerald_m, -1, ly0, ly1, [(_m2_door_x(0.28), 0.28), (_m2_door_x(0.45), 0.45)], x_off=0.014, inset=0.010, name="M2_DoorKick")
        vb.profile_strip(mint_m, -1, ly0, ly1, [(hw, 0.45), (hw, 0.52)], x_off=0.015, inset=0.010, name="M2_DoorMintBand")
        vb.profile_strip(ivory_m, -1, ly0, ly1, [(hw, 0.52), (hw, 0.88)], x_off=0.014, inset=0.010, name="M2_DoorMid")
        gl_pts = [(_m2_door_x(z), z) for z in (0.92, 1.44, 1.90, 2.26)]
        vb.profile_strip(mats["glass"], -1, ly0 + 0.015, ly1 - 0.015, gl_pts, x_off=0.016, inset=0.010, name="M2_DoorGlass")
    # Yellow low-floor threshold/ramp strip cleanly protruding slightly at kerb height
    vb.box(mats["rail_yellow"], -hw + 0.01, door_ym, z0 + 0.032, 0.095, 1.24, 0.062, bevel=0.008, name="M2_LowFloorRamp")
    # Subtle yellow interior grab poles visible through tall wheelchair door glass
    vb.rod(mats["rail_yellow"], (-hw + 0.06, door_ym, 0.96), (-hw + 0.06, door_ym, 2.15), 0.026, name="M2_DoorGrabPole")

    # 7. Emerald skirt band & sweeping Mint-Lime EV Slash (cleanly split around wheel arches!)
    mid_y0, mid_y1 = -2.02, 2.06
    for s in (-1, 1):
        vb.conformal_side_strip(emerald_m, lower_prof, s, -hl, -2.92, z0 + 0.04, z0 + 0.22, x_off=0.006, name="M2_SkirtR")
        if s > 0:
            vb.conformal_side_strip(emerald_m, lower_prof, s, mid_y0, mid_y1, z0 + 0.01, z0 + 0.22, x_off=0.006, name="M2_SkirtMid")
        else:
            vb.conformal_side_strip(emerald_m, lower_prof, s, mid_y0, door_y0 - 0.03, z0 + 0.01, z0 + 0.22, x_off=0.006, name="M2_SkirtMidR")
            vb.conformal_side_strip(emerald_m, lower_prof, s, door_y1 + 0.03, mid_y1, z0 + 0.01, z0 + 0.22, x_off=0.006, name="M2_SkirtMidF")
        vb.conformal_side_strip(emerald_m, lower_prof, s, 2.94, 3.48, z0 + 0.02, z0 + 0.20, x_off=0.006, name="M2_SkirtF")

        # Sweeping mint-lime EV diagonal wave slash (clear of wheel arches!)
        if s > 0:
            slash = [(-2.00, 0.72, 0.92), (-0.85, 0.56, 0.74), (0.55, 0.44, 0.57), (2.02, 0.36, 0.46)]
            _poly_side_ribbon(vb, mint_m, s, slash, lower_prof.x_at, x_off=0.009, name="M2_EVSlashOS")
        else:
            slash_r = [(-2.00, 0.72, 0.92), (-0.85, 0.56, 0.74), (0.71, 0.44, 0.57)]
            _poly_side_ribbon(vb, mint_m, s, slash_r, lower_prof.x_at, x_off=0.009, name="M2_EVSlashNS_R")
        # Front cheek emerald swoop + mint accent (ahead of front wheel arch)
        _poly_side_ribbon(vb, mint_m, s, [(2.96, 0.48, 0.57), (3.44, 0.62, 0.72)], lower_prof.x_at, x_off=0.009, name="M2_FrontCheekMint")
        # Rear corner dark charger/engine louver panel (matching real Optare rear corner louver!)
        vb.conformal_side_strip(mats["grille"], lower_prof, s, -3.44, -2.96, z0 + 0.14, z0 + 0.66, x_off=0.009, name="M2_RearLouver")

    # 8. Nose lamps, mint EV brow chevron, Kapozen badge, plates, rear lamps
    # Mint EV accent brow bar sweeping across front nose just beneath windscreen base
    vb.box(mint_m, 0.0, 3.555, 0.885, hw * 1.76, 0.036, 0.045, bevel=0.010, name="M2_FrontMintBrow")
    # Dark lower grille/intake bumper slot + white front license plate
    vb.box(mats["bumper_dark"], 0.0, hl + 0.004, z0 + 0.19, hw * 1.38, 0.055, 0.19, bevel=0.022, name="M2_FrontBumperSlot")
    vb.decal(pf_m, (0.0, hl + 0.037, z0 + 0.19), "+Y", 0.50, 0.155, name="M2_FrontPlate")
    # Kapozen emblem centered above bumper intake
    vb.decal(badge_m, (0.0, hl + 0.010, 0.67), "+Y", 0.46, 0.129, name="M2_KapozenBadge")
    # Triple round LED projector headlamps inside dark sculpted housings (per ref photo!)
    for s in (-1, 1):
        vb.box(trim_dark_m, s * 0.70, hl + 0.005, 0.58, 0.36, 0.055, 0.145, bevel=0.028, name="M2_HeadPod")
        for idx, (dx, dz) in enumerate(((-0.105, -0.010), (0.0, 0.002), (0.105, 0.014))):
            _cyl_y(vb, mats["head_led"], s * (0.70 + dx), hl + 0.033, 0.58 + dz, 0.041, 0.041, 0.024, segs=16, name=f"M2_LEDProj_{idx}")
        vb.box(mats["amber"], s * 0.89, hl - 0.012, 0.61, 0.065, 0.044, 0.095, bevel=0.012, name="M2_FrontTurn")

    # Dark rounded rear bumper + rear plate + vertical LED tail clusters + top corner markers
    vb.box(mats["bumper_dark"], 0.0, -hl - 0.025, z0 + 0.17, hw * 1.94, 0.12, 0.24, bevel=0.036, name="M2_RearBumper")
    vb.decal(pr_m, (0.0, -hl - 0.090, z0 + 0.17), "-Y", 0.50, 0.155, name="M2_RearPlate")
    for s in (-1, 1):
        vb.box(trim_dark_m, s * 0.80, -hl - 0.004, 0.74, 0.16, 0.036, 0.42, bevel=0.014, name="M2_TailFrame")
        vb.box(mats["tail"], s * 0.80, -hl - 0.022, 0.79, 0.115, 0.022, 0.22, bevel=0.010, name="M2_TailLamp")
        vb.box(mats["amber"], s * 0.80, -hl - 0.022, 0.62, 0.115, 0.022, 0.085, bevel=0.008, name="M2_RearTurn")
        vb.box(mats["tail"], s * hw * 0.78, roof_rear - 0.005, h_cant + 0.16, 0.10, 0.024, 0.055, name="M2_RearMarker")
    # Small rear green charging badge vent
    vb.box(mats["grille"], 0.0, -hl - 0.004, 0.58, 0.86, 0.032, 0.20, bevel=0.010, name="M2_RearLouverCenter")

    # 9. Tall vertical wing mirrors on horizontal C-brackets from swept A-pillars (ref photo!)
    for s in (-1, 1):
        zt, zb = 1.92, 1.66
        ax_m = 0.965 * hw
        ay_m = 3.04
        mx = hw + 0.175
        my = 3.24
        vb.rod(mats["trim"], (s * ax_m, ay_m, zt), (s * mx, my, zt), 0.022, name="M2_MirArmTop")
        vb.rod(mats["trim"], (s * ax_m, ay_m, zb), (s * mx, my, zb), 0.020, name="M2_MirArmBot")
        vb.box(mats["trim"], s * (mx + 0.01), my, (zt + zb) * 0.5, 0.068, 0.12, 0.34, bevel=0.020, name="M2_WingMirror")

    # 10. Chassis, dark wheel-arch eyebrows, corner-tucked wheels (z_min == 0.000)
    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.03, W * 0.78, L - 0.52, 0.12, name="M2_Chassis")
    for ay in axles:
        for s in (-1, 1):
            _add_wheel_arch(vb, mats["trim"], s, s * hw, ay, r_wheel, r_wheel + 0.028, r_wheel + 0.072, thickness=0.032, z_floor=z0, name="M2_WheelArch")
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, spoke_count=6)

    return vb.join_all("Mock_M2"), (L, W, H_roof + 0.18)


# ---------------------------------------------------------------------------
# M3: World 1960s Panorama "Samba" Surf Microbus (creative retro icon)
# ---------------------------------------------------------------------------
def _build_surfboard(vb, coral_m, cream_m, teal_m, center_pos, yaw_deg=7.0, pitch_deg=2.5):
    """Lofted teardrop coral-orange surfboard with cream racing stripe & rear skeg fin."""
    length, half_w_max, thick = 3.04, 0.285, 0.056
    # Normalized stations (t in [-0.5, 0.5], width_factor, rocker_z)
    prof = [
        (-0.50, 0.12, 0.028),
        (-0.42, 0.62, 0.012),
        (-0.26, 0.90, 0.002),
        (-0.04, 1.00, 0.000),
        (0.18, 0.94, 0.006),
        (0.34, 0.72, 0.026),
        (0.45, 0.36, 0.052),
        (0.50, 0.04, 0.072),
    ]
    rot = Euler((math.radians(pitch_deg), 0.0, math.radians(yaw_deg)), "XYZ").to_matrix()
    ctr = Vector(center_pos)

    def _xform(pt):
        return ctr + (rot @ Vector(pt))

    # Build closed smooth airfoil loft
    bm = bmesh.new()
    rings = []
    for t, wf, rz in prof:
        y = t * length
        hw = max(0.014, half_w_max * wf)
        ht = thick * 0.5 * (0.45 + 0.55 * wf)
        ring = [
            _xform((0.0, y, rz - ht * 0.6)),
            _xform((hw * 0.72, y, rz - ht * 0.45)),
            _xform((hw, y, rz)),
            _xform((hw * 0.72, y, rz + ht * 0.85)),
            _xform((0.0, y, rz + ht)),
            _xform((-hw * 0.72, y, rz + ht * 0.85)),
            _xform((-hw, y, rz)),
            _xform((-hw * 0.72, y, rz - ht * 0.45)),
        ]
        rings.append([bm.verts.new(p) for p in ring])
    n = 8
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(n):
            jn = (j + 1) % n
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M3_Surfboard")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("M3_Surfboard", me), coral_m, smooth=True)

    # Cream center racing stripe hugging top surface
    bm = bmesh.new()
    s_rings = []
    for t, wf, rz in prof:
        y = t * length
        sw = max(0.010, 0.058 * (0.4 + 0.6 * wf))
        ht = thick * 0.5 * (0.45 + 0.55 * wf)
        s_rings.append([
            bm.verts.new(_xform((-sw, y, rz + ht + 0.002))),
            bm.verts.new(_xform((sw, y, rz + ht + 0.002))),
            bm.verts.new(_xform((sw, y, rz + ht - 0.010))),
            bm.verts.new(_xform((-sw, y, rz + ht - 0.010))),
        ])
    for i in range(len(s_rings) - 1):
        r0, r1 = s_rings[i], s_rings[i + 1]
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    bm.faces.new(list(reversed(s_rings[0])))
    bm.faces.new(s_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M3_SurfStripe")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("M3_SurfStripe", me), cream_m, smooth=False)

    # Subtle teal skeg fin underneath tail
    fin_c = _xform((0.0, -0.40 * length, -0.055))
    vb.box(teal_m, fin_c.x, fin_c.y, fin_c.z, 0.020, 0.22, 0.12, rot=(math.radians(pitch_deg - 14.0), 0.0, math.radians(yaw_deg)), bevel=0.005, name="M3_SurfFin")


def _build_m3(vb, mats):
    L, W, H_roof = 5.85, 2.04, 2.66
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.32
    H_belt = 1.24
    h_cant = 2.12
    axles = [-1.82, 1.88]
    r_wheel, w_wheel = 0.34, 0.22

    teal_m = make_mat("M3_Teal", "#2a918a", rough=0.22, coat=0.88)
    cream_m = make_mat("M3_Cream", "#f5ebd2", rough=0.24, coat=0.84)
    coral_m = make_mat("M3_Coral", "#e0583c", rough=0.22, coat=0.88)
    wood_m = make_mat("M3_TeakWood", "#7c502c", rough=0.58, metal=0.0)
    dest_m = make_decal_mat("M3_Dest", DECALS / "dest_m3_samba.png", emit_day=0.35, emit_night=1.30, fallback_hex="#f5ebd2", alpha=False)
    fare_m = make_decal_mat("M3_Fare", DECALS / "fare_m3.png", emit_day=0.15, emit_night=1.1, fallback_hex="#f4ecc8", alpha=False)
    badge_m = make_decal_mat("M3_Badge", DECALS / "badge_kapozen.png", fallback_hex="#242830", alpha=False)
    pf_m = make_decal_mat("M3_PF", DECALS / "plate_m3_f.png", fallback_hex="#f0f0e8", alpha=False)
    pr_m = make_decal_mat("M3_PR", DECALS / "plate_m3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a", alpha=False)

    # 1. Bulbous rounded 1960s lower hull (retro mint-turquoise)
    y_back_st = -hl + 0.16
    y_front_st = hl - 0.15
    lower_stations = [
        (-hl, [(0.0, z0 + 0.08), (hw * 0.87, z0 + 0.08), (hw * 0.92, z0 + 0.42), (hw * 0.90, H_belt), (0.0, H_belt)]),
        (y_back_st, [(0.0, z0), (hw * 0.94, z0), (hw, z0 + 0.42), (hw * 0.985, H_belt), (0.0, H_belt)]),
        (y_front_st, [(0.0, z0), (hw * 0.94, z0), (hw, z0 + 0.42), (hw * 0.985, H_belt), (0.0, H_belt)]),
        (hl, [(0.0, z0 + 0.08), (hw * 0.87, z0 + 0.08), (hw * 0.92, z0 + 0.42), (hw * 0.90, H_belt), (0.0, H_belt)]),
    ]
    lower_prof = HullProfile(lower_stations)
    vb.loft(teal_m, lower_stations, bevel=0.036, name="M3_LowerHull")

    # 2. Upper cream cabin with subtle V-plan split nose center ridge
    hw_bf, hw_br = hw * 0.90, hw * 0.90
    hw_cant, hw_cant_f, hw_cant_r = hw * 0.90, hw * 0.84, hw * 0.85
    y_vf_bot = hl + 0.035     # subtle proud center ridge for classic split V-windscreen
    y_vf_top = hl - 0.165
    y_cf_bot = hl - 0.025
    y_cf_top = hl - 0.225
    y_cr_top = -hl + 0.10
    cab_rings = [
        [
            (hw_br, -hl, H_belt - 0.008),
            (hw * 0.985, y_back_st, H_belt - 0.008),
            (hw * 0.985, y_front_st, H_belt - 0.008),
            (hw_bf, y_cf_bot, H_belt - 0.008),
            (0.0, y_vf_bot, H_belt - 0.008),
            (-hw_bf, y_cf_bot, H_belt - 0.008),
            (-hw * 0.985, y_front_st, H_belt - 0.008),
            (-hw * 0.985, y_back_st, H_belt - 0.008),
            (-hw_br, -hl, H_belt - 0.008),
        ],
        [
            (hw_cant_r, y_cr_top, h_cant + 0.008),
            (hw_cant, y_back_st, h_cant + 0.008),
            (hw_cant, y_front_st - 0.18, h_cant + 0.008),
            (hw_cant_f, y_cf_top, h_cant + 0.008),
            (0.0, y_vf_top, h_cant + 0.008),
            (-hw_cant_f, y_cf_top, h_cant + 0.008),
            (-hw_cant, y_front_st - 0.18, h_cant + 0.008),
            (-hw_cant, y_back_st, h_cant + 0.008),
            (-hw_cant_r, y_cr_top, h_cant + 0.008),
        ],
    ]
    _build_multi_ring_shell(vb, cream_m, cab_rings, bevel=0.022, name="M3_UpperCabShell")

    # 3. Tall domed Samba cream roof with generous angled clerestory shoulders
    roof_stations = [
        (y_cr_top, [(0.0, h_cant), (hw_cant_r, h_cant), (hw * 0.70, 2.46), (hw * 0.42, H_roof - 0.06), (0.0, H_roof - 0.03)]),
        (y_back_st, [(0.0, h_cant), (hw_cant, h_cant), (hw * 0.73, 2.48), (hw * 0.44, H_roof - 0.03), (0.0, H_roof)]),
        (y_front_st - 0.18, [(0.0, h_cant), (hw_cant, h_cant), (hw * 0.73, 2.48), (hw * 0.44, H_roof - 0.03), (0.0, H_roof)]),
        (y_cf_top + 0.02, [(0.0, h_cant), (hw_cant_f, h_cant), (hw * 0.67, 2.45), (hw * 0.40, H_roof - 0.08), (0.0, H_roof - 0.05)]),
    ]
    vb.loft(cream_m, roof_stations, bevel=0.030, name="M3_RoofCap")

    # 4. Iconic V-chevron cream two-tone nose + coral pinstripe + chrome medallion
    # Cream V descending cleanly across the teal nose face between round headlamps
    v_y = hl + 0.006
    bm = bmesh.new()
    vf = [
        bm.verts.new((-0.82, v_y, H_belt - 0.01)),
        bm.verts.new((0.82, v_y, H_belt - 0.01)),
        bm.verts.new((0.0, v_y + 0.012, 0.50)),
    ]
    vb_v = [
        bm.verts.new((-0.82, v_y - 0.022, H_belt - 0.01)),
        bm.verts.new((0.82, v_y - 0.022, H_belt - 0.01)),
        bm.verts.new((0.0, v_y - 0.012, 0.50)),
    ]
    bm.faces.new((vf[0], vf[2], vf[1]))
    bm.faces.new((vb_v[0], vb_v[1], vb_v[2]))
    for j in range(3):
        jn = (j + 1) % 3
        bm.faces.new((vb_v[j], vb_v[jn], vf[jn], vf[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M3_NoseChevron")
    bm.to_mesh(me)
    bm.free()
    vb._link(bpy.data.objects.new("M3_NoseChevron", me), cream_m, bevel=0.006)
    for s in (-1, 1):
        vb.rod(coral_m, (s * 0.82, v_y + 0.006, H_belt - 0.01), (0.0, v_y + 0.018, 0.50), 0.026, name="M3_ChevronCoral")
        vb.rod(mats["chrome"], (s * 0.84, v_y + 0.014, H_belt - 0.01), (0.0, v_y + 0.024, 0.49), 0.014, name="M3_ChevronChrome")

    # Big round vintage chrome emblem disc centered on upper V-nose
    _cyl_y(vb, mats["chrome"], 0.0, v_y + 0.018, 0.96, 0.145, 0.145, 0.032, segs=24, bevel=0.006, name="M3_NoseEmblemRing")
    _cyl_y(vb, teal_m, 0.0, v_y + 0.026, 0.96, 0.112, 0.112, 0.024, segs=22, name="M3_NoseEmblemCore")
    _cyl_y(vb, coral_m, 0.0, v_y + 0.033, 0.96, 0.056, 0.056, 0.018, segs=18, name="M3_NoseEmblemDot")
    vb.decal(badge_m, (0.0, v_y + 0.019, 0.72), "+Y", 0.36, 0.101, name="M3_KapozenBadge")

    # 5. Split twin-pane safari front windscreen + center bar + wipers + fare card
    # Right/offside pane (+X side)
    rf_bl = Vector((hw_bf, y_cf_bot, H_belt))
    rf_br = Vector((0.025, y_vf_bot, H_belt))
    rf_tr = Vector((0.025, y_vf_top, h_cant))
    rf_tl = Vector((hw_cant_f, y_cf_top, h_cant))
    vb.face_inset_panel(mats["glass_dark"], rf_bl, rf_br, rf_tr, rf_tl, 0.06, 0.96, 0.07, 0.91, proud=0.007, thickness=0.014, bevel=0.003, name="M3_SafariGlassR")
    # Left/nearside pane (-X side)
    lf_bl = Vector((-0.025, y_vf_bot, H_belt))
    lf_br = Vector((-hw_bf, y_cf_bot, H_belt))
    lf_tr = Vector((-hw_cant_f, y_cf_top, h_cant))
    lf_tl = Vector((-0.025, y_vf_top, h_cant))
    vb.face_inset_panel(mats["glass_dark"], lf_bl, lf_br, lf_tr, lf_tl, 0.04, 0.94, 0.07, 0.91, proud=0.007, thickness=0.014, bevel=0.003, name="M3_SafariGlassL")
    # Slim chrome center divider molding
    vb.rod(mats["chrome"], (0.0, y_vf_bot + 0.010, H_belt + 0.02), (0.0, y_vf_top + 0.010, h_cant - 0.02), 0.024, name="M3_SplitWinBar")
    # Vintage chrome windscreen wipers (one per pane!)
    for bl, br, tr, tl, u0, u1 in ((rf_bl, rf_br, rf_tr, rf_tl, 0.30, 0.72), (lf_bl, lf_br, lf_tr, lf_tl, 0.22, 0.62)):
        fn = face_normal(bl, br, tr, tl)
        vb.rod(mats["chrome"], bilerp(bl, br, tr, tl, u0, 0.08) + fn * 0.018, bilerp(bl, br, tr, tl, u1, 0.38) + fn * 0.018, 0.014, name="M3_Wiper")
    # Fare card on lower nearside pane (aspect 1.714:1)
    vb.face_decal(fare_m, lf_bl, lf_br, lf_tr, lf_tl, 0.44, 0.86, 0.11, 0.42, proud=0.014, name="M3_FareCard")

    # Rear window
    rw_bl = Vector((-hw_br, -hl, H_belt))
    rw_br = Vector((hw_br, -hl, H_belt))
    rw_tr = Vector((hw_cant_r, y_cr_top, h_cant))
    rw_tl = Vector((-hw_cant_r, y_cr_top, h_cant))
    vb.face_inset_panel(mats["glass"], rw_bl, rw_br, rw_tr, rw_tl, 0.14, 0.86, 0.10, 0.88, proud=0.007, thickness=0.014, bevel=0.003, name="M3_RearGlass")

    # 6. Side glazing, double-hinged nearside passenger doors, cooling vents, clerestory skylights!
    def _m3_sx(z):
        t = max(0.0, min(1.0, (z - H_belt) / (h_cant - H_belt)))
        return hw * 0.985 + (hw_cant - hw * 0.985) * t

    def _m3_side_quad(s, ya, yb, za, zb):
        if s < 0:
            return (Vector((-_m3_sx(za), yb, za)), Vector((-_m3_sx(za), ya, za)),
                    Vector((-_m3_sx(zb), ya, zb)), Vector((-_m3_sx(zb), yb, zb)))
        return (Vector((_m3_sx(za), ya, za)), Vector((_m3_sx(za), yb, za)),
                Vector((_m3_sx(zb), yb, zb)), Vector((_m3_sx(zb), ya, zb)))

    door_y0, door_y1 = -0.60, 0.60
    for s in (-1, 1):
        # 4 side window bays along [-2.34, 2.48]
        bay_spans = [(-2.32, -1.30), (-1.18, -0.68), (-0.54, -0.04), (0.04, 0.54), (0.68, 1.56), (1.68, 2.48)]
        for idx, (ya, yb) in enumerate(bay_spans):
            vb.surface_panel(mats["trim"], *_m3_side_quad(s, ya - 0.02, yb + 0.02, H_belt + 0.05, h_cant - 0.07), proud=0.006, thickness=0.012, name=f"M3_WinRim_{idx}")
            vb.surface_panel(mats["glass"], *_m3_side_quad(s, ya, yb, H_belt + 0.07, h_cant - 0.09), proud=0.011, thickness=0.012, name=f"M3_WinGlass_{idx}")

        # 4 curved roof clerestory skylight windows per side along sloped roof shoulder!
        xs0, zs0 = hw_cant, h_cant
        xs1, zs1 = hw * 0.73, 2.48
        for k in range(4):
            ky0 = -2.18 + k * 1.12
            ky1 = ky0 + 0.86
            t0, t1 = 0.16, 0.78
            xa = xs0 + (xs1 - xs0) * t0
            za = zs0 + (zs1 - zs0) * t0
            xb = xs0 + (xs1 - xs0) * t1
            zb = zs0 + (zs1 - zs0) * t1
            if s < 0:
                q_sky = (Vector((-xa, ky1, za)), Vector((-xa, ky0, za)), Vector((-xb, ky0, zb)), Vector((-xb, ky1, zb)))
            else:
                q_sky = (Vector((xa, ky0, za)), Vector((xa, ky1, za)), Vector((xb, ky1, zb)), Vector((xb, ky0, zb)))
            vb.surface_panel(mats["trim"], *q_sky, proud=0.007, thickness=0.014, bevel=0.008, name=f"M3_SkyRim_{k}")
            vb.face_inset_panel(mats["glass"], *q_sky, 0.06, 0.94, 0.10, 0.90, proud=0.013, thickness=0.012, bevel=0.004, name=f"M3_SkyPane_{k}")

        # Vintage rear side cooling vent slots (4 slim dark louver slots)
        for vi in range(4):
            vy = -2.72 + vi * 0.09
            vb.conformal_side_strip(mats["grille"], lower_prof, s, vy, vy + 0.042, 0.74, 1.06, x_off=0.008, name="M3_SideVent")

        # Coral belt pinstripe & gleaming chrome drip-belt molding
        if s > 0:
            vb.conformal_side_strip(coral_m, lower_prof, s, -hl, hl, H_belt - 0.10, H_belt - 0.035, x_off=0.007, name="M3_BeltCoral")
            vb.conformal_side_strip(mats["chrome"], lower_prof, s, -hl, hl, H_belt - 0.035, H_belt + 0.010, x_off=0.009, name="M3_BeltChrome")
        else:
            vb.conformal_side_strip(coral_m, lower_prof, s, -hl, hl, H_belt - 0.10, H_belt - 0.035, x_off=0.007, name="M3_BeltCoralNS")
            vb.conformal_side_strip(mats["chrome"], lower_prof, s, -hl, hl, H_belt - 0.035, H_belt + 0.010, x_off=0.009, name="M3_BeltChromeNS")

    # Nearside double-hinged passenger door seams & twin chrome handles
    for dy in (door_y0, 0.0, door_y1):
        vb.conformal_side_strip(mats["trim"], lower_prof, -1, dy - 0.010, dy + 0.010, z0 + 0.06, H_belt, x_off=0.011, name="M3_DoorSeam")
    for hy in (-0.11, 0.11):
        vb.box(mats["chrome"], -(hw + 0.016), hy, 1.02, 0.028, 0.12, 0.030, bevel=0.006, name="M3_DoorHandle")

    # 7. Retro destination headboard (dest_m3_samba.png, light bg emit_night=1.30 <= 1.40)
    hb_w, hb_h = 1.06, 0.309  # exact 3.429:1 aspect
    hb_y, hb_z = 2.68, 2.74
    vb.box(mats["chrome"], 0.0, hb_y, hb_z, hb_w + 0.08, 0.11, hb_h + 0.06, bevel=0.022, name="M3_DestFrame")
    vb.decal(dest_m, (0.0, hb_y + 0.059, hb_z), "+Y", hb_w, hb_h, name="M3_DestSign")
    for sx in (-0.40, 0.40):
        vb.rod(mats["chrome"], (sx, hb_y - 0.05, 2.38), (sx, hb_y, hb_z - hb_h * 0.5), 0.024, name="M3_DestStalk")

    # 8. Chrome & wood-slat rooftop luggage rack + coral-orange surfboard!
    rk_y0, rk_y1 = -2.25, 1.50
    rk_ym = (rk_y0 + rk_y1) * 0.5
    rk_hw = 0.67
    rk_z_base, rk_z_top = 2.67, 2.77
    for s in (-1, 1):
        vb.rod(mats["chrome"], (s * rk_hw, rk_y0, rk_z_top), (s * rk_hw, rk_y1, rk_z_top), 0.026, name="M3_RackRailTop")
        vb.rod(mats["chrome"], (s * rk_hw, rk_y0, rk_z_base), (s * rk_hw, rk_y1, rk_z_base), 0.022, name="M3_RackRailBot")
        for py in (-2.05, -1.20, -0.38, 0.44, 1.32):
            vb.rod(mats["chrome"], (s * (rk_hw + 0.08), py, 2.47), (s * rk_hw, py, rk_z_top), 0.022, name="M3_RackFoot")
    for ry in (rk_y0, rk_y1):
        vb.rod(mats["chrome"], (-rk_hw, ry, rk_z_top), (rk_hw, ry, rk_z_top), 0.026, name="M3_RackEndTop")
    for cy in (-2.02, -0.38, 1.28):
        vb.rod(mats["chrome"], (-rk_hw, cy, rk_z_base - 0.008), (rk_hw, cy, rk_z_base - 0.008), 0.022, name="M3_RackCross")
    # 8 longitudinal warm teak wood slats
    for i in range(8):
        sx = -rk_hw + 0.085 + (2.0 * (rk_hw - 0.085)) * i / 7.0
        vb.box(wood_m, sx, rk_ym, rk_z_base + 0.012, 0.068, rk_y1 - rk_y0 - 0.08, 0.024, bevel=0.004, name="M3_WoodSlat")
    # Coral-orange surfboard angled forward atop rack slats
    _build_surfboard(vb, coral_m, cream_m, teal_m, center_pos=(0.04, -0.32, rk_z_base + 0.056), yaw_deg=7.5, pitch_deg=2.4)

    # 9. Round chrome-bezel headlamps, curved wrap-around chrome bumpers with rubber overriders, mirrors
    for s in (-1, 1):
        _cyl_y(vb, mats["chrome"], s * 0.62, hl + 0.010, 0.74, 0.138, 0.132, 0.052, segs=22, bevel=0.008, name="M3_HeadBezel")
        _cyl_y(vb, mats["head"], s * 0.62, hl + 0.030, 0.74, 0.104, 0.104, 0.024, segs=20, name="M3_HeadLens")
        _cyl_y(vb, mats["amber"], s * 0.84, hl + 0.002, 0.62, 0.044, 0.042, 0.028, segs=14, name="M3_FrontSignal")
        # Cute pill-shaped rear tail lamps
        vb.box(mats["chrome"], s * 0.72, -hl - 0.008, 0.66, 0.11, 0.034, 0.24, bevel=0.028, name="M3_TailBezel")
        vb.box(mats["tail"], s * 0.72, -hl - 0.024, 0.69, 0.072, 0.022, 0.11, bevel=0.014, name="M3_TailLens")
        vb.box(mats["amber"], s * 0.72, -hl - 0.024, 0.59, 0.072, 0.022, 0.068, bevel=0.012, name="M3_RearTurn")
        # Vintage round chrome wing mirrors
        vb.rod(mats["chrome"], (s * (hw * 0.985), 2.52, 1.32), (s * (hw + 0.16), 2.60, 1.44), 0.016, name="M3_MirStalk")
        _cyl_y(vb, mats["chrome"], s * (hw + 0.175), 2.61, 1.46, 0.088, 0.082, 0.032, segs=18, bevel=0.008, name="M3_MirHead")

    # Curved wrap-around chrome front & rear bumpers + overriders
    for end_s, by_off, plate_m, p_nm in ((1, 0.075, pf_m, "M3_FrontPlate"), (-1, -0.075, pr_m, "M3_RearPlate")):
        by = end_s * hl + by_off
        vb.box(mats["chrome"], 0.0, by, z0 + 0.13, hw * 1.94, 0.115, 0.155, bevel=0.032, name=f"M3_Bumper_{end_s}")
        for s in (-1, 1):
            vb.box(mats["chrome"], s * (hw * 0.99), by - end_s * 0.16, z0 + 0.13, 0.085, 0.34, 0.145, bevel=0.026, name=f"M3_BumperWrap_{end_s}")
            vb.box(mats["chrome"], s * 0.42, by + end_s * 0.055, z0 + 0.16, 0.078, 0.085, 0.24, bevel=0.020, name=f"M3_Overrider_{end_s}")
            vb.box(mats["bumper_dark"], s * 0.42, by + end_s * 0.098, z0 + 0.16, 0.062, 0.026, 0.20, bevel=0.008, name=f"M3_OverriderPad_{end_s}")
        vb.decal(plate_m, (0.0, by + end_s * 0.062, z0 + 0.13), "+Y" if end_s > 0 else "-Y", 0.48, 0.15, name=p_nm)

    # 10. Chassis, arch lips, whitewall wheels with teal steelies + chrome dish hubcaps!
    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.03, W * 0.78, L - 0.48, 0.12, name="M3_Chassis")
    for ay in axles:
        for s in (-1, 1):
            _add_wheel_arch(vb, teal_m, s, s * hw, ay, r_wheel, r_wheel + 0.024, r_wheel + 0.062, thickness=0.026, z_floor=z0, name="M3_WheelArch")
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, rim_mat=teal_m, whitewall=True, dish=True)

    return vb.join_all("Mock_M3"), (L, W, 2.94)


# ---------------------------------------------------------------------------
# T3: World 1950s NYC Checkered Tailfin Cruiser (creative retro icon)
# ---------------------------------------------------------------------------
def _build_t3(vb, mats):
    L, W, H_belt, H_roof = 5.10, 1.84, 0.94, 1.66
    hw, hl = W / 2.0, L / 2.0
    z0 = 0.23
    axles = [-1.56, 1.62]
    r_wheel, w_wheel = 0.33, 0.22

    yellow_m = make_mat("T3_NYCYellow", "#f2b818", rough=0.20, coat=0.92)
    black_m = make_mat("T3_GlossBlack", "#16181c", rough=0.22, coat=0.80)
    lantern_m = make_mat("T3_LanternBody", "#f5c226", rough=0.20, emit_day=0.25, emit_night=0.9, emit_hex="#ffc933")
    checker_m = make_decal_mat("T3_CheckerBand", DECALS / "taxi_checker_band.png", rough=0.24, fallback_hex="#181a1e", alpha=True)
    roof_f_m = make_decal_mat("T3_RoofF", DECALS / "taxi_checker_roof_f.png", emit_day=0.35, emit_night=1.35, fallback_hex="#f5c226", alpha=False)
    roof_s_m = make_decal_mat("T3_RoofS", DECALS / "taxi_checker_roof_s.png", emit_day=0.35, emit_night=1.35, fallback_hex="#f5c226", alpha=False)
    door_m = make_decal_mat("T3_Door", DECALS / "taxi_door.png", rough=0.22, fallback_hex="#16181c", alpha=True)
    hire_m = make_decal_mat("T3_Hire", DECALS / "taxi_for_hire.png", emit_day=0.40, emit_night=1.85, fallback_hex="#d81c20", alpha=False)
    pf_m = make_decal_mat("T3_PF", DECALS / "plate_t3_f.png", fallback_hex="#f0f0e8", alpha=False)
    pr_m = make_decal_mat("T3_PR", DECALS / "plate_t3_r.png", emit_day=0.05, emit_night=0.6, fallback_hex="#efc62a", alpha=False)

    # Full-size 4-door 1950s Checker Marathon proportions: 2.56m cabin base, 1.82m roof (fits 2 full rows + rear legroom)
    hood_y = 1.10
    boot_y = -1.46
    roof_r0 = -1.06
    roof_r1 = 0.76
    hw_nose = hw * 0.925
    hw_tail = hw * 0.935

    # 1. Long sculpted 1950s pontoon lower hull
    lower_st = [
        (-hl, [(0.0, z0 + 0.06), (hw * 0.87, z0 + 0.06), (hw_tail, z0 + 0.34), (hw_tail, 0.88), (0.0, 0.87)]),
        (-hl + 0.22, [(0.0, z0), (hw * 0.92, z0), (hw, z0 + 0.33), (hw * 0.96, H_belt), (0.0, H_belt - 0.03)]),
        (boot_y, [(0.0, z0), (hw * 0.92, z0), (hw, z0 + 0.33), (hw * 0.96, H_belt), (0.0, H_belt)]),
        (hood_y, [(0.0, z0), (hw * 0.92, z0), (hw, z0 + 0.33), (hw * 0.96, H_belt), (0.0, H_belt)]),
        (hl - 0.22, [(0.0, z0), (hw * 0.91, z0), (hw * 0.985, z0 + 0.32), (hw * 0.95, H_belt - 0.01), (0.0, H_belt + 0.01)]),
        (hl, [(0.0, z0 + 0.06), (hw * 0.86, z0 + 0.06), (hw_nose, z0 + 0.30), (hw_nose, 0.84), (0.0, 0.86)]),
    ]
    lower_prof = HullProfile(lower_st)
    vb.loft(yellow_m, lower_st, bevel=0.034, name="T3_LowerHull")

    # Subtle sculpted center hood ridge + sleek chrome hood bullet ornament!
    vb.box(yellow_m, 0.0, 1.78, 0.955, 0.56, 1.24, 0.048, bevel=0.022, name="T3_HoodRidge")
    _cyl_y(vb, mats["chrome"], 0.0, 2.34, 0.985, 0.024, 0.008, 0.22, segs=12, name="T3_HoodOrnament")

    # 2. Dramatic twin rear tailfins sweeping upward into chrome top spears & ruby bullet taillights!
    for s in (-1, 1):
        fin_st = [
            # (y, x_inner, x_outer, z_bot, z_top)
            (-1.42, 0.68, 0.85, 0.84, 0.95),
            (-1.80, 0.71, 0.88, 0.76, 1.05),
            (-2.18, 0.73, 0.90, 0.66, 1.16),
            (-2.52, 0.74, 0.91, 0.58, 1.25),
        ]
        bm = bmesh.new()
        rings = []
        for fy, xi, xo, zb, zt in fin_st:
            xm_t = (xi + xo) * 0.5 + 0.012
            if s > 0:
                pts = [(xi, fy, zb), (xo, fy, zb), (xo + 0.01, fy, (zb + zt) * 0.5), (xm_t, fy, zt), (xi + 0.02, fy, zt - 0.012)]
            else:
                pts = [(-xi - 0.02, fy, zt - 0.012), (-xm_t, fy, zt), (-xo - 0.01, fy, (zb + zt) * 0.5), (-xo, fy, zb), (-xi, fy, zb)]
            rings.append([bm.verts.new(p) for p in pts])
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for j in range(5):
                jn = (j + 1) % 5
                bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f"T3_Tailfin_{s}")
        bm.to_mesh(me)
        bm.free()
        vb._link(bpy.data.objects.new(f"T3_Tailfin_{s}", me), yellow_m, bevel=0.016, segs=2)

        # Chrome top spear molding crowning each fin
        vb.rod(mats["chrome"], (s * 0.775, -1.42, 0.955), (s * 0.838, -2.54, 1.262), 0.022, name="T3_FinSpearTop")
        # Vertical bullet ruby taillights inside gleaming chrome trailing bezel!
        vb.box(mats["chrome"], s * 0.825, -2.525, 1.01, 0.145, 0.075, 0.36, bevel=0.032, name="T3_TailFinBezel")
        _cyl_y(vb, mats["chrome"], s * 0.825, -2.555, 1.11, 0.056, 0.068, 0.085, segs=18, name="T3_BulletRingHi")
        _cyl_y(vb, mats["tail"], s * 0.825, -2.592, 1.11, 0.028, 0.052, 0.062, segs=18, name="T3_BulletRubyHi")
        _cyl_y(vb, mats["chrome"], s * 0.825, -2.555, 0.95, 0.056, 0.068, 0.085, segs=18, name="T3_BulletRingLo")
        _cyl_y(vb, mats["tail"], s * 0.825, -2.592, 0.95, 0.028, 0.052, 0.062, segs=18, name="T3_BulletRubyLo")
        _cyl_y(vb, mats["white_lamp"], s * 0.825, -2.555, 0.86, 0.032, 0.032, 0.028, segs=14, name="T3_ReversePip")

    # 3. Unified sculpted yellow cabin greenhouse with slim ~8.5cm chrome-trimmed pillars
    bot_w = hw * 0.94
    top_w = hw * 0.76
    cab_rings = [
        [(-bot_w, boot_y, H_belt - 0.01), (bot_w, boot_y, H_belt - 0.01), (bot_w, hood_y, H_belt - 0.01), (-bot_w, hood_y, H_belt - 0.01)],
        [(-top_w, roof_r0, H_roof), (top_w, roof_r0, H_roof), (top_w, roof_r1, H_roof), (-top_w, roof_r1, H_roof)],
    ]
    _build_multi_ring_shell(vb, yellow_m, cab_rings, bevel=0.028, name="T3_CabinGreenhouse")
    # Chrome roof drip-rail surround
    for s in (-1, 1):
        vb.rod(mats["chrome"], (s * (top_w + 0.008), roof_r0 + 0.02, H_roof - 0.018), (s * (top_w + 0.008), roof_r1 - 0.02, H_roof - 0.018), 0.018, name="T3_DripRail")

    f_bl, f_br = Vector((bot_w, hood_y, H_belt)), Vector((-bot_w, hood_y, H_belt))
    f_tr, f_tl = Vector((-top_w, roof_r1, H_roof)), Vector((top_w, roof_r1, H_roof))
    vb.face_inset_panel(mats["chrome"], f_bl, f_br, f_tr, f_tl, 0.048, 0.952, 0.04, 0.91, proud=0.004, thickness=0.012, bevel=0.003, name="T3_FrontWinChrome")
    vb.face_inset_panel(mats["glass_cab"], f_bl, f_br, f_tr, f_tl, 0.062, 0.938, 0.06, 0.88, proud=0.008, thickness=0.012, bevel=0.003, name="T3_FrontGlass")

    r_bl, r_br = Vector((-bot_w, boot_y, H_belt)), Vector((bot_w, boot_y, H_belt))
    r_tr, r_tl = Vector((top_w, roof_r0, H_roof)), Vector((-top_w, roof_r0, H_roof))
    vb.face_inset_panel(mats["chrome"], r_bl, r_br, r_tr, r_tl, 0.065, 0.935, 0.05, 0.90, proud=0.004, thickness=0.012, bevel=0.003, name="T3_RearWinChrome")
    vb.face_inset_panel(mats["glass_cab"], r_bl, r_br, r_tr, r_tl, 0.082, 0.918, 0.07, 0.87, proud=0.008, thickness=0.012, bevel=0.003, name="T3_RearGlass")

    ns_bl, ns_br = Vector((-bot_w, hood_y, H_belt)), Vector((-bot_w, boot_y, H_belt))
    ns_tr, ns_tl = Vector((-top_w, roof_r0, H_roof)), Vector((-top_w, roof_r1, H_roof))
    os_bl, os_br = Vector((bot_w, boot_y, H_belt)), Vector((bot_w, hood_y, H_belt))
    os_tr, os_tl = Vector((top_w, roof_r1, H_roof)), Vector((top_w, roof_r0, H_roof))
    for u0, u1, nm in ((0.045, 0.455, "F"), (0.495, 0.935, "R")):
        vb.face_inset_panel(mats["chrome"], ns_bl, ns_br, ns_tr, ns_tl, u0 - 0.009, u1 + 0.009, 0.04, 0.90, proud=0.004, thickness=0.012, name=f"T3_WinChrNS_{nm}")
        vb.face_inset_panel(mats["glass_cab"], ns_bl, ns_br, ns_tr, ns_tl, u0, u1, 0.06, 0.87, proud=0.008, thickness=0.012, name=f"T3_SideGlassNS_{nm}")
    # Chrome front vent-window divider bar (per Checker Marathon reference)
    vb.face_inset_panel(mats["chrome"], ns_bl, ns_br, ns_tr, ns_tl, 0.140, 0.151, 0.06, 0.87, proud=0.012, thickness=0.010, name="T3_VentBarNS")
    for u0, u1, nm in ((0.065, 0.505, "R"), (0.545, 0.955, "F")):
        vb.face_inset_panel(mats["chrome"], os_bl, os_br, os_tr, os_tl, u0 - 0.009, u1 + 0.009, 0.04, 0.90, proud=0.004, thickness=0.012, name=f"T3_WinChrOS_{nm}")
        vb.face_inset_panel(mats["glass_cab"], os_bl, os_br, os_tr, os_tl, u0, u1, 0.06, 0.87, proud=0.008, thickness=0.012, name=f"T3_SideGlassOS_{nm}")
    vb.face_inset_panel(mats["chrome"], os_bl, os_br, os_tr, os_tl, 0.849, 0.860, 0.06, 0.87, proud=0.012, thickness=0.010, name="T3_VentBarOS")

    # 4. Crisp 3-panel seamless black-and-white checkered beltline band (exact 20x2 square checkers!)
    # taxi_checker_band.png is 1024x96 (21.333 cols x 2 rows) -> u in [0, 20/21.3333] gives 20 exact squares!
    u_full_sq = 20.0 / (1024.0 / 48.0)
    zc_b, zc_t = 0.73, 0.83  # 0.10m tall x 1.00m per strip = exact 5cm x 5cm squares; clears wheels (0.66)!
    for s in (-1, 1):
        for seg_y0, seg_y1 in ((-1.50, -0.50), (-0.50, 0.50), (0.50, 1.50)):
            xb0 = lower_prof.x_at(seg_y0, zc_b)
            xt0 = lower_prof.x_at(seg_y0, zc_t)
            xb1 = lower_prof.x_at(seg_y1, zc_b)
            xt1 = lower_prof.x_at(seg_y1, zc_t)
            if s < 0:
                p00, p10 = Vector((-xb1, seg_y1, zc_b)), Vector((-xb0, seg_y0, zc_b))
                p11, p01 = Vector((-xt0, seg_y0, zc_t)), Vector((-xt1, seg_y1, zc_t))
            else:
                p00, p10 = Vector((xb0, seg_y0, zc_b)), Vector((xb1, seg_y1, zc_b))
                p11, p01 = Vector((xt1, seg_y1, zc_t)), Vector((xt0, seg_y0, zc_t))
            _decal_quad_uv(vb, checker_m, p00, p10, p11, p01, u0=0.0, u1=u_full_sq, v0=0.0, v1=1.0, proud=0.010, name="T3_CheckerStrip")
        # Slim chrome moldings framing checkered band + sleek lower sill molding
        vb.conformal_side_strip(mats["chrome"], lower_prof, s, -1.62, 1.62, zc_t, zc_t + 0.018, x_off=0.009, name="T3_BandTrimTop")
        vb.conformal_side_strip(mats["chrome"], lower_prof, s, -1.62, 1.62, zc_b - 0.018, zc_b, x_off=0.009, name="T3_BandTrimBot")
        vb.conformal_side_strip(mats["chrome"], lower_prof, s, -1.16, 1.22, z0 + 0.04, z0 + 0.085, x_off=0.009, name="T3_SillChrome")
        # Classic gloss-black door medallion plaque centered on rear passenger door (y=-0.45, clear of rear wheel!)
        x_pl = lower_prof.x_at(-0.45, 0.54)
        vb.box(mats["chrome"], s * (x_pl + 0.004), -0.45, 0.54, 0.016, 0.42, 0.34, bevel=0.008, name="T3_DoorPlaqueTrim")
        vb.box(black_m, s * (x_pl + 0.009), -0.45, 0.54, 0.014, 0.39, 0.31, bevel=0.006, name="T3_DoorPlaque")
        vb.decal(door_m, (s * (x_pl + 0.020), -0.45, 0.54), "-X" if s < 0 else "+X", 0.35, 0.292, name="T3_DoorTaxiText")
        # Chrome door handles at rear edges of rear & front doors + round vintage wing mirrors
        for hy in (-0.98, 0.06):
            vb.box(mats["chrome"], s * (lower_prof.x_at(hy, 0.875) + 0.014), hy, 0.875, 0.026, 0.13, 0.028, bevel=0.006, name="T3_Handle")
        vb.rod(mats["chrome"], (s * (hw * 0.95), 0.94, 0.96), (s * (hw + 0.13), 0.92, 1.08), 0.015, name="T3_MirStalk")
        _cyl_y(vb, mats["chrome"], s * (hw + 0.145), 0.91, 1.09, 0.072, 0.068, 0.028, segs=18, bevel=0.006, name="T3_MirHead")

    # 5. Chrome egg-crate front grille + quad round chrome-bezel headlamps!
    vb.box(mats["chrome"], 0.0, hl + 0.008, 0.50, 0.98, 0.062, 0.25, bevel=0.022, name="T3_GrilleBezel")
    vb.box(mats["grille"], 0.0, hl + 0.022, 0.50, 0.89, 0.040, 0.19, bevel=0.012, name="T3_GrilleCavity")
    for gz in (-0.052, 0.0, 0.052):
        vb.box(mats["chrome"], 0.0, hl + 0.040, 0.50 + gz, 0.89, 0.018, 0.016, name="T3_GrilleHBar")
    for gx in (-0.33, -0.22, -0.11, 0.0, 0.11, 0.22, 0.33):
        vb.box(mats["chrome"], gx, hl + 0.040, 0.50, 0.016, 0.018, 0.19, name="T3_GrilleVBar")

    for s in (-1, 1):
        # Twin side-by-side round headlamps per side (classic quad-headlamp 1950s cruiser!)
        for hx in (0.60, 0.77):
            _cyl_y(vb, mats["chrome"], s * hx, hl - 0.002, 0.69, 0.088, 0.084, 0.056, segs=20, bevel=0.008, name="T3_HeadBezel")
            _cyl_y(vb, mats["head"], s * hx, hl + 0.022, 0.69, 0.068, 0.068, 0.022, segs=18, name="T3_HeadLens")
        # Sculpted eyebrow hood over quad lamps
        vb.box(yellow_m, s * 0.685, hl - 0.01, 0.785, 0.36, 0.14, 0.045, bevel=0.016, name="T3_HeadBrow")
        _cyl_y(vb, mats["amber"], s * 0.63, hl + 0.008, 0.50, 0.042, 0.040, 0.032, segs=14, name="T3_ParkAmber")

    # 6. Thick gleaming chrome wrap-around bumpers + twin Dagmar bullet overriders + plates
    for end_s, plate_m, p_nm in ((1, pf_m, "T3_FrontPlate"), (-1, pr_m, "T3_RearPlate")):
        by = end_s * (hl + 0.068)
        vb.box(mats["chrome"], 0.0, by, z0 + 0.115, hw * 1.98, 0.135, 0.165, bevel=0.034, name=f"T3_Bumper_{end_s}")
        for s in (-1, 1):
            vb.box(mats["chrome"], s * (hw * 0.99), by - end_s * 0.18, z0 + 0.115, 0.088, 0.38, 0.155, bevel=0.026, name=f"T3_BumperWrap_{end_s}")
            # Classic Dagmar bullet overrider guard!
            _cyl_y(vb, mats["chrome"], s * 0.41, by + end_s * 0.072, z0 + 0.14,
                   0.058 if end_s > 0 else 0.026, 0.026 if end_s > 0 else 0.058, 0.115, segs=16, name=f"T3_BulletGuard_{end_s}")
            vb.box(mats["chrome"], s * 0.41, by + end_s * 0.042, z0 + 0.14, 0.095, 0.068, 0.22, bevel=0.022, name=f"T3_GuardBase_{end_s}")
            _cyl_y(vb, mats["bumper_dark"], s * 0.41, by + end_s * 0.130, z0 + 0.14, 0.024, 0.024, 0.024, segs=12, name=f"T3_GuardTip_{end_s}")
        vb.decal(plate_m, (0.0, by + end_s * 0.074, z0 + 0.115), "+Y" if end_s > 0 else "-Y", 0.46, 0.145, name=p_nm)

    # 7. Backlit amber roof lantern (emit_day=0.35, emit_night=1.35 <= 1.40 so TAXI stays crisp!)
    roof_sign_y, roof_sign_z = 0.24, H_roof + 0.095
    sign_w, sign_h = 0.56, 0.19
    vb.box(lantern_m, 0.0, roof_sign_y, roof_sign_z, sign_w, 0.21, sign_h, bevel=0.028, name="T3_RoofLantern")
    vb.decal(roof_f_m, (0.0, roof_sign_y + 0.110, roof_sign_z), "+Y", 0.48, 0.180, name="T3_RoofFront")
    vb.decal(roof_f_m, (0.0, roof_sign_y - 0.110, roof_sign_z), "-Y", 0.48, 0.180, name="T3_RoofRear")
    for s in (-1, 1):
        vb.decal(roof_s_m, (s * (sign_w * 0.5 + 0.005), roof_sign_y, roof_sign_z), "-X" if s < 0 else "+X", 0.18, 0.135, name="T3_RoofSide")

    # Rear whip antenna + flush windscreen wipers + FOR HIRE flag (clear of wipers!)
    vb.rod(mats["chrome"], (0.62, -2.02, 0.90), (0.62, -2.10, 1.56), 0.011, name="T3_WhipAntenna")
    fn_win = face_normal(f_bl, f_br, f_tr, f_tl)
    for u0, u1 in ((0.18, 0.40), (0.46, 0.59)):
        p_w0 = bilerp(f_bl, f_br, f_tr, f_tl, u0, 0.05)
        p_w1 = bilerp(f_bl, f_br, f_tr, f_tl, u1, 0.26)
        vb.rod(mats["chrome"], p_w0 + fn_win * 0.015, p_w1 + fn_win * 0.015, 0.013, name="T3_Wiper")
    vb.face_decal(hire_m, f_bl, f_br, f_tr, f_tl, 0.65, 0.85, 0.09, 0.29, proud=0.013, name="T3_ForHireFlag")

    # 8. Chassis, chrome wheel-arch lip moldings, whitewall wheels + chrome dish hubcaps!
    vb.box(mats["wheel_well"], 0.0, 0.0, z0 - 0.02, W * 0.78, L - 0.48, 0.12, name="T3_Chassis")
    for ay in axles:
        for s in (-1, 1):
            _add_wheel_arch(vb, mats["chrome"], s, s * hw, ay, r_wheel, r_wheel + 0.024, r_wheel + 0.052, thickness=0.026, z_floor=z0, name="T3_WheelArch")
        vb.wheel_pair(mats, hw, ay, r_wheel, w_wheel, rim_mat=mats["chrome"], whitewall=True, dish=True)

    return vb.join_all("Mock_T3"), (L, W, roof_sign_z + sign_h / 2.0)

