#!/usr/bin/env python3
"""v4 Stacked-Tier Modular & 3-Tier LOD Prototype for block_-7_-3 (all 20 buildings).

Features:
  1. Arbitrary vertical tier stacking per building (`tiers` list with `z_frac`, `inset_m`,
     watertight horizontal terrace caps between stepped-back tiers, and `side_overrides`).
  2. 16 distinct Hong Kong middle-floor window/facade assemblies (+ `recessed_utility_stack`
     for occluded/narrow service walls), every single one backed by the 20 LandsD textured
     4-side elevations and 9 host-verified Google Street View captures.
  3. Synchronized 3-tier LOD mesh export (--lod 0|1|2 or --all-lods):
       LOD0 (0-140 m)    : full close-up fidelity (~300k-480k tris, budget cap 500k)
       LOD1 (120-360 m)  : mid-distance structural compression (~50k-85k tris, ~80-85% cut)
       LOD2 (340-7000 m) : far skyline compression (~6k-16k tris, ~96-98% cut)

Strictly non-destructive: writes only into --out-dir (never modifies repo files).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np
from shapely.geometry import Point, Polygon, shape
from shapely.geometry.polygon import orient
from shapely.ops import triangulate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from landsd_to_blender import read_arrays  # noqa: E402

BLOCK = "block_-7_-3"
Y_AXIS = np.array([0.0, 1.0, 0.0], dtype=np.float32)


def hex_to_rgb_lin(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def tint(rgb: tuple[float, float, float], f: float) -> tuple[float, float, float]:
    return tuple(max(0.0, min(1.0, c * f)) for c in rgb)


def seeded_val(key: str) -> float:
    return int(hashlib.md5(key.encode()).hexdigest()[:6], 16) / 0xFFFFFF


def get_matrix13(gltf_rel: str, fallback: float) -> float:
    p = ROOT / gltf_rel
    if not p.exists():
        return fallback
    g = json.loads(p.read_text())
    nodes = g.get("nodes", [])
    if nodes and "matrix" in nodes[0]:
        return float(nodes[0]["matrix"][13])
    return fallback


def cardinal_dir(nx: float, nz: float) -> str:
    """Godot coordinates: -Z = North, +Z = South, +X = East, -X = West."""
    if abs(nx) >= abs(nz):
        return "E" if nx >= 0 else "W"
    return "S" if nz >= 0 else "N"


class MeshBuilder:
    def __init__(self, mat_names: list[str]):
        self.mat_names = mat_names
        self.mat_idx = {n: i for i, n in enumerate(mat_names)}
        self.prims = {n: {"pos": [], "nrm": [], "col": [], "idx": []} for n in mat_names}

    def add_tri(self, mat, p0, p1, p2, rgb, normal=None):
        p0, p1, p2 = (np.asarray(p, dtype=np.float32) for p in (p0, p1, p2))
        cn = np.cross(p1 - p0, p2 - p0)
        if normal is None:
            nl = float(np.linalg.norm(cn))
            if nl < 1e-7:
                return
            n = cn / nl
        else:
            n = np.asarray(normal, dtype=np.float32)
            nl = float(np.linalg.norm(n))
            if nl < 1e-7:
                return
            n = n / nl
            if float(np.dot(cn, n)) < 0.0:
                p1, p2 = p2, p1
        pr = self.prims[mat]
        base = len(pr["pos"])
        c4 = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
        for p in (p0, p1, p2):
            pr["pos"].append(p)
            pr["nrm"].append(n)
            pr["col"].append(c4)
        pr["idx"].extend([base, base + 1, base + 2])

    def add_quad(self, mat, p0, p1, p2, p3, rgb, normal=None):
        p0, p1, p2, p3 = (np.asarray(p, dtype=np.float32) for p in (p0, p1, p2, p3))
        cn = np.cross(p1 - p0, p2 - p0)
        if normal is None:
            nl = float(np.linalg.norm(cn))
            if nl < 1e-7:
                return
            n = cn / nl
        else:
            n = np.asarray(normal, dtype=np.float32)
            nl = float(np.linalg.norm(n))
            if nl < 1e-7:
                return
            n = n / nl
            if float(np.dot(cn, n)) < 0.0:
                p1, p3 = p3, p1
        pr = self.prims[mat]
        base = len(pr["pos"])
        c4 = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
        for p in (p0, p1, p2, p3):
            pr["pos"].append(p)
            pr["nrm"].append(n)
            pr["col"].append(c4)
        pr["idx"].extend([base, base + 1, base + 2, base, base + 2, base + 3])

    def add_box(self, mat, o, u, v, y, u0, u1, y0, y1, d0, d1, rgb, skip_back=True):
        o = np.asarray(o, dtype=np.float32)
        u = np.asarray(u, dtype=np.float32)
        v = np.asarray(v, dtype=np.float32)
        y = np.asarray(y, dtype=np.float32)
        pt = lambda uu, yy, dd: o + u * uu + y * yy + v * dd
        self.add_quad(mat, pt(u0, y0, d1), pt(u1, y0, d1), pt(u1, y1, d1), pt(u0, y1, d1), rgb, v)
        if not skip_back:
            self.add_quad(mat, pt(u1, y0, d0), pt(u0, y0, d0), pt(u0, y1, d0), pt(u1, y1, d0), rgb, -v)
        self.add_quad(mat, pt(u0, y1, d1), pt(u1, y1, d1), pt(u1, y1, d0), pt(u0, y1, d0), rgb, y)
        self.add_quad(mat, pt(u0, y0, d0), pt(u1, y0, d0), pt(u1, y0, d1), pt(u0, y0, d1), rgb, -y)
        self.add_quad(mat, pt(u1, y0, d1), pt(u1, y0, d0), pt(u1, y1, d0), pt(u1, y1, d1), rgb, u)
        self.add_quad(mat, pt(u0, y0, d0), pt(u0, y0, d1), pt(u0, y1, d1), pt(u0, y1, d0), rgb, -u)

    def add_front_strip(self, mat, o, u, v, y, u0, u1, y0, y1, d, rgb):
        """Lightweight single-quad plate facing +v (used in LOD1/LOD2 to slash tris cleanly)."""
        o = np.asarray(o, dtype=np.float32)
        u = np.asarray(u, dtype=np.float32)
        v = np.asarray(v, dtype=np.float32)
        y = np.asarray(y, dtype=np.float32)
        pt = lambda uu, yy: o + u * uu + y * yy + v * d
        self.add_quad(mat, pt(u0, y0), pt(u1, y0), pt(u1, y1), pt(u0, y1), rgb, v)

    def add_diag_bar(self, mat, o, u, v, y, u0, y0, u1, y1, d, half_w, rgb):
        du, dy = u1 - u0, y1 - y0
        ln = math.hypot(du, dy)
        if ln < 1e-4:
            return
        pu, py = -dy / ln * half_w, du / ln * half_w
        p0 = o + u * (u0 + pu) + y * (y0 + py) + v * d
        p1 = o + u * (u0 - pu) + y * (y0 - py) + v * d
        p2 = o + u * (u1 - pu) + y * (y1 - py) + v * d
        p3 = o + u * (u1 + pu) + y * (y1 + py) + v * d
        self.add_quad(mat, p0, p1, p2, p3, rgb, v)

    def add_ac_unit(self, o, u, v, y, u0, y0, d_wall, w=0.60, h=0.40, d=0.34, bracket=True, lod=0):
        if lod >= 2:
            return
        body_rgb = hex_to_rgb_lin("#e2dfd6")
        if lod == 1:
            # Single front-facing quad + top ledge only (4 tris vs 24+ tris)
            self.add_front_strip("V4AC", o, u, v, y, u0, u0 + w, y0, y0 + h, d_wall + d * 0.75, body_rgb)
            return
        grill_rgb = hex_to_rgb_lin("#3a3d42")
        brk_rgb = hex_to_rgb_lin("#4a4d52")
        self.add_box("V4AC", o, u, v, y, u0, u0 + w, y0, y0 + h, d_wall, d_wall + d, body_rgb)
        self.add_front_strip("V4Frame", o, u, v, y, u0 + 0.06, u0 + w * 0.58, y0 + 0.06, y0 + h - 0.06, d_wall + d + 0.008, grill_rgb)
        if bracket:
            for bu in (u0 + 0.08, u0 + w - 0.12):
                self.add_box("V4Frame", o, u, v, y, bu, bu + 0.04, y0 - 0.16, y0, d_wall, d_wall + d * 0.9, brk_rgb)

    def add_polygon_cap(self, mat, coords_2d, y_val: float, rgb, up: bool = True):
        poly = Polygon(coords_2d)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty:
            return
        n = (0.0, 1.0, 0.0) if up else (0.0, -1.0, 0.0)
        for tri in triangulate(poly):
            if not poly.contains(tri.representative_point()):
                continue
            pts = list(tri.exterior.coords)[:3]
            self.add_tri(mat, (pts[0][0], y_val, pts[0][1]), (pts[1][0], y_val, pts[1][1]), (pts[2][0], y_val, pts[2][1]), rgb, n)

    def add_terrace_ring(self, mat, outer_poly: Polygon, inner_poly: Polygon, y_val: float, rgb):
        """Watertight horizontal terrace cap between a wider lower tier and a stepped-back upper tier."""
        diff = outer_poly.difference(inner_poly)
        if diff.is_empty:
            return
        geoms = list(diff.geoms) if hasattr(diff, "geoms") else [diff]
        n = (0.0, 1.0, 0.0)
        for g in geoms:
            if g.geom_type != "Polygon" or g.area < 0.05:
                continue
            for tri in triangulate(g):
                if not g.contains(tri.representative_point()):
                    continue
                pts = list(tri.exterior.coords)[:3]
                self.add_tri(mat, (pts[0][0], y_val, pts[0][1]), (pts[1][0], y_val, pts[1][1]), (pts[2][0], y_val, pts[2][1]), rgb, n)

    def add_cylinder_y(self, mat, cx, cz, y0, y1, radius, segs, rgb):
        rb, rt = [], []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            rb.append((cx + math.cos(a) * radius, y0, cz + math.sin(a) * radius))
            rt.append((cx + math.cos(a) * radius, y1, cz + math.sin(a) * radius))
        tc = (cx, y1, cz)
        for i in range(segs):
            j = (i + 1) % segs
            ang = 2.0 * math.pi * (i + 0.5) / segs
            self.add_quad(mat, rb[i], rb[j], rt[j], rt[i], rgb, (math.cos(ang), 0.0, math.sin(ang)))
            self.add_tri(mat, tc, rt[j], rt[i], rgb, (0.0, 1.0, 0.0))

    def stats(self):
        out = {}
        tv = tt = 0
        for m, pr in self.prims.items():
            nv, nt = len(pr["pos"]), len(pr["idx"]) // 3
            if nt > 0:
                out[m] = {"verts": nv, "tris": nt}
            tv += nv
            tt += nt
        return {"verts": tv, "tris": tt, "by_material": out}

    def export_glb(self, path: Path, name: str):
        buf = bytearray()
        bvs, accs, prims = [], [], []

        def push(arr: np.ndarray, target: int) -> int:
            while len(buf) % 4 != 0:
                buf.append(0)
            off = len(buf)
            raw = arr.tobytes()
            buf.extend(raw)
            bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
            return len(bvs) - 1

        mat_props = {
            "V4Wall": {"roughnessFactor": 0.84, "metallicFactor": 0.02},
            "V4Trim": {"roughnessFactor": 0.68, "metallicFactor": 0.05},
            "V4Accent": {"roughnessFactor": 0.58, "metallicFactor": 0.12},
            "V4Ground": {"roughnessFactor": 0.74, "metallicFactor": 0.05},
            "V4Roof": {"roughnessFactor": 0.88, "metallicFactor": 0.0},
            "V4Glass": {"roughnessFactor": 0.12, "metallicFactor": 0.42},
            "V4GlassGold": {"roughnessFactor": 0.10, "metallicFactor": 0.78},
            "V4Frame": {"roughnessFactor": 0.40, "metallicFactor": 0.55},
            "V4Grille": {"roughnessFactor": 0.46, "metallicFactor": 0.58},
            "V4Awning": {"roughnessFactor": 0.92, "metallicFactor": 0.0},
            "V4Fascia": {"roughnessFactor": 0.50, "metallicFactor": 0.04},
            "V4AC": {"roughnessFactor": 0.56, "metallicFactor": 0.10},
            "V4Pipe": {"roughnessFactor": 0.46, "metallicFactor": 0.40},
        }
        materials = [{"name": m, "pbrMetallicRoughness": mat_props[m]} for m in self.mat_names]
        for m in self.mat_names:
            pr = self.prims[m]
            if not pr["idx"]:
                continue
            pos = np.asarray(pr["pos"], dtype=np.float32)
            nrm = np.asarray(pr["nrm"], dtype=np.float32)
            col = np.asarray(pr["col"], dtype=np.float32)
            idx = np.asarray(pr["idx"], dtype=np.uint32)
            bp, bn, bc, bi = push(pos, 34962), push(nrm, 34962), push(col, 34962), push(idx, 34963)
            ap = len(accs)
            accs.append({"bufferView": bp, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()})
            an = len(accs)
            accs.append({"bufferView": bn, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
            ac = len(accs)
            accs.append({"bufferView": bc, "componentType": 5126, "count": len(col), "type": "VEC4"})
            ai = len(accs)
            accs.append({"bufferView": bi, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
            prims.append({"attributes": {"POSITION": ap, "NORMAL": an, "COLOR_0": ac}, "indices": ai, "material": self.mat_idx[m]})

        gltf = {
            "asset": {"version": "2.0", "generator": "build_v4_lod_pilot.py"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0, "name": name}],
            "meshes": [{"name": name, "primitives": prims}],
            "materials": materials,
            "buffers": [{"byteLength": len(buf)}],
            "bufferViews": bvs,
            "accessors": accs,
        }
        jb = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        while len(jb) % 4 != 0:
            jb += b" "
        while len(buf) % 4 != 0:
            buf.append(0)
        tot = 12 + 8 + len(jb) + 8 + len(buf)
        with path.open("wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, tot))
            f.write(struct.pack("<II", len(jb), 0x4E4F534A))
            f.write(jb)
            f.write(struct.pack("<II", len(buf), 0x004E4942))
            f.write(buf)


# ---------------------------------------------------------------------------
# LAYER 1: GROUND-LEVEL COMPONENTS (6 variants)
# ---------------------------------------------------------------------------
def build_ground_comp(mb: MeshBuilder, comp: str, p0, p1, y0, gf_h, out_n, u_axis, ground_rgb, bid, ei, is_street, lod):
    width = float(np.linalg.norm(p1 - p0))
    dark_glass = hex_to_rgb_lin("#19222a")
    shutter_rgb = hex_to_rgb_lin("#5d6065")
    mb.add_quad("V4Ground", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * (y0 + gf_h), p0 + Y_AXIS * (y0 + gf_h), ground_rgb, out_n)
    if not is_street or width < 2.4 or lod >= 2:
        if is_street and lod == 2 and width >= 3.0:
            # Tiny dark storefront strip for skyline readability
            mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.25, width - 0.25, y0 + 0.2, y0 + gf_h - 0.9, 0.03, dark_glass)
        return

    if comp in ("retail_fascia_awning", "rolled_shutter_shop"):
        awning_palette = ["#1d4d3a", "#245440", "#7a2c27", "#243e54", "#8a5a26"]
        awn_rgb = hex_to_rgb_lin(awning_palette[int(seeded_val(f"{bid}:{ei}:awn") * len(awning_palette)) % len(awning_palette)])
        fascia_rgb = hex_to_rgb_lin("#eee9dc") if seeded_val(f"{bid}:{ei}:fas") < 0.68 else hex_to_rgb_lin("#2c3035")
        n_b = max(1, round(width / 4.2))
        bw = width / n_b
        for bi in range(n_b):
            u0, u1 = bi * bw + 0.16, (bi + 1) * bw - 0.16
            if u1 - u0 < 1.0:
                continue
            is_shut = comp == "rolled_shutter_shop" and seeded_val(f"{bid}:{ei}:{bi}:sh") < 0.55
            mb.add_front_strip("V4Frame" if is_shut else "V4Glass", p0, u_axis, out_n, Y_AXIS, u0, u1, y0 + 0.16, y0 + gf_h - 1.15, 0.025, shutter_rgb if is_shut else dark_glass)
            if lod == 0:
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, u0 - 0.02, u1 + 0.02, y0 + gf_h - 1.24, y0 + gf_h - 1.06, 0.0, 0.10, shutter_rgb)
                mb.add_box("V4Fascia", p0, u_axis, out_n, Y_AXIS, u0 - 0.08, u1 + 0.08, y0 + gf_h - 1.06, y0 + gf_h - 0.20, 0.0, 0.14, fascia_rgb)
                if is_shut:
                    for ry in np.linspace(y0 + 0.45, y0 + gf_h - 1.45, 5):
                        mb.add_front_strip("V4Grille", p0, u_axis, out_n, Y_AXIS, u0 + 0.05, u1 - 0.05, float(ry), float(ry) + 0.03, 0.04, hex_to_rgb_lin("#3a3d42"))
            else:
                mb.add_front_strip("V4Fascia", p0, u_axis, out_n, Y_AXIS, u0 - 0.06, u1 + 0.06, y0 + gf_h - 1.06, y0 + gf_h - 0.20, 0.06, fascia_rgb)
            if seeded_val(f"{bid}:{ei}:{bi}:has_awn") < 0.85:
                ay_top, ay_tip, proj = y0 + gf_h - 1.12, y0 + gf_h - 1.68, 1.30
                a0 = p0 + u_axis * (u0 + 0.02) + Y_AXIS * ay_top + out_n * 0.08
                a1 = p0 + u_axis * (u1 - 0.02) + Y_AXIS * ay_top + out_n * 0.08
                a2 = p0 + u_axis * (u1 - 0.02) + Y_AXIS * ay_tip + out_n * proj
                a3 = p0 + u_axis * (u0 + 0.02) + Y_AXIS * ay_tip + out_n * proj
                ns = np.array([out_n[0] * 0.41, 0.91, out_n[2] * 0.41], dtype=np.float32)
                mb.add_quad("V4Awning", a0, a1, a2, a3, awn_rgb, ns)
                if lod == 0:
                    mb.add_quad("V4Awning", a3, a2, a1, a0, tint(awn_rgb, 0.55), -ns)
                    mb.add_quad("V4Awning", a3 - Y_AXIS * 0.22, a2 - Y_AXIS * 0.22, a2, a3, tint(awn_rgb, 0.90), out_n)
    elif comp in ("commercial_lobby", "stone_podium_entry"):
        stone_rgb = tint(ground_rgb, 1.16)
        n_b = max(1, round(width / 3.8))
        bw = width / n_b
        mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.25, width - 0.25, y0 + 0.12, y0 + gf_h - 0.42, 0.025, dark_glass)
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.28), min(width, pu + 0.28), y0, y0 + gf_h, 0.0, 0.30, stone_rgb)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.26), min(width, pu + 0.26), y0, y0 + gf_h, 0.10, stone_rgb)
        if lod == 0:
            mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, 0.08, width - 0.08, y0 + gf_h - 0.56, y0 + gf_h - 0.32, 0.0, 1.30, hex_to_rgb_lin("#3a3e44"))
    elif comp == "arcade_setback":
        mb.add_front_strip("V4Ground", p0, u_axis, out_n, Y_AXIS, 0.0, width, y0, y0 + gf_h - 0.5, 0.02, tint(ground_rgb, 0.58))
        n_b = max(1, round(width / 3.8))
        bw = width / n_b
        for bi in range(n_b + 1):
            cu = bi * bw
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, cu - 0.26), min(width, cu + 0.26), y0, y0 + gf_h - 0.48, 0.85, 1.38, ground_rgb, skip_back=False)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, cu - 0.24), min(width, cu + 0.24), y0, y0 + gf_h - 0.48, 1.25, ground_rgb)
        mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, y0 + gf_h - 0.48, y0 + gf_h, 0.0, 1.42, tint(ground_rgb, 1.06))


# ---------------------------------------------------------------------------
# LAYER 2: 16 DISTINCT HONG KONG MIDDLE-FLOOR ASSEMBLIES (+ utility fallback)
# ---------------------------------------------------------------------------
def build_tier_wall(
    mb: MeshBuilder, asm: str, p0, p1, y0, y1, out_n, u_axis,
    wall_rgb, trim_rgb, accent_rgb, glass_rgb,
    floor_h, bay_w, ac_prob, grille_prob, bid, tier_i, ei, is_street, lod
):
    width = float(np.linalg.norm(p1 - p0))
    uh = y1 - y0
    if width < 0.30 or uh < 0.50:
        mb.add_quad("V4Wall", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, wall_rgb, out_n)
        return

    dark_frame = hex_to_rgb_lin("#2e3338")
    white_frame = hex_to_rgb_lin("#dcdde2")
    bronze_rgb = hex_to_rgb_lin("#a27d52")
    gold_glass = hex_to_rgb_lin("#b98a3f")
    grille_rgb = hex_to_rgb_lin("#585a5e")
    pipe_rgb = hex_to_rgb_lin("#4a4c50")

    # LOD2: clean ultra-light skyline representation preserving tier colors, setbacks & banded glass rhythm!
    if lod >= 2:
        mb.add_quad("V4Wall", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, wall_rgb, out_n)
        if asm in ("curtain_transom_grid", "curtain_gold_bay"):
            mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.05, width - 0.05, y0 + 0.05, y1 - 0.05, 0.04, glass_rgb)
            if asm == "curtain_gold_bay" and width > 6.5:
                inset_y = max(0.8, uh * 0.10)
                mb.add_front_strip("V4GlassGold", p0, u_axis, out_n, Y_AXIS, width * 0.31, width * 0.69, y0 + inset_y, y1 - inset_y, 0.10, gold_glass)
        elif asm == "refuge_louver_band":
            mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, 0.0, width, y0 + 0.08, y1 - 0.08, 0.04, accent_rgb)
        elif asm == "mezzanine_commercial_band":
            mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, 0.08, width - 0.08, y0 + 0.25, y1 - 0.25, 0.05, accent_rgb)
        elif asm == "penthouse_colonnade":
            mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, y1 - 0.65, y1, 0.06, trim_rgb)
            mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.18, width - 0.18, y0 + 0.35, y1 - 0.68, 0.04, tint(wall_rgb, 0.62))
        elif asm == "vertical_rib_tower":
            mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, width * 0.12, width * 0.88, y0 + 0.2, y1 - 0.2, 0.04, glass_rgb)
            for k in (0.14, 0.50, 0.86):
                mu = width * k
                mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, max(0.0, mu - 0.18), min(width, mu + 0.18), y0, y1, 0.08, accent_rgb)
        elif asm != "recessed_utility_stack":
            # Horizontal banded strips so far skyline reads as authentic floors, never giant black squares!
            nband = max(1, min(7, round(uh / max(floor_h, 3.0) / 1.8)))
            bh = uh / nband
            for bi in range(nband):
                by0 = y0 + bi * bh + bh * 0.30
                by1 = y0 + bi * bh + bh * 0.74
                mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.12, width - 0.12, by0, by1, 0.04, glass_rgb)
        return

    # Occluded/narrow utility fallback (kept crisp)
    if not is_street and width < 3.6 and asm not in ("curtain_transom_grid", "curtain_gold_bay", "shophouse_ribbon_10", "mezzanine_commercial_band", "refuge_louver_band"):
        asm = "recessed_utility_stack"

    # Base backing wall for most assemblies
    def base_wall():
        mb.add_quad("V4Wall", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, wall_rgb, out_n)

    # ---------- 1. cantilever_bay_windows (HK projecting 窗台 bay boxes) ----------
    if asm == "cantilever_bay_windows":
        base_wall()
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            wy0, wy1 = fy + fh * 0.24, fy + fh * 0.82
            for bi in range(n_b):
                wu0, wu1 = bi * bw + bw * 0.14, bi * bw + bw * 0.86
                if wu1 - wu0 < 0.7:
                    continue
                if lod == 0:
                    # True 0.45 m protruding bay box (top cap, sill bottom, angled/side cheeks + front glass!)
                    d_bay = 0.46
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - 0.06, wu1 + 0.06, wy1, wy1 + 0.14, 0.0, d_bay + 0.06, trim_rgb)
                    mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, wu0 - 0.06, wu1 + 0.06, wy0 - 0.22, wy0, 0.0, d_bay, wall_rgb)
                    mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, wu0 - 0.06, wu0 + 0.08, wy0, wy1, 0.0, d_bay, wall_rgb)
                    mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, wu1 - 0.08, wu1 + 0.06, wy0, wy1, 0.0, d_bay, wall_rgb)
                    mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0 + 0.08, wu1 - 0.08, wy0, wy1, d_bay - 0.05, glass_rgb)
                    for k in (0.36, 0.64):
                        mu = wu0 + (wu1 - wu0) * k
                        mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mu - 0.025, mu + 0.025, wy0, wy1, d_bay - 0.06, d_bay + 0.01, white_frame)
                    if is_street and fi < 16 and seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:cbac") < ac_prob:
                        mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, wu1 - 0.56, wy0 - 0.58, 0.02, w=0.52, h=0.36, d=0.30, lod=lod)
                else:
                    # LOD1: compact protruding box front + top trim quad only
                    mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0, wu1, wy0, wy1, 0.24, glass_rgb)
                    mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - 0.04, wu1 + 0.04, wy1, wy1 + 0.14, 0.28, trim_rgb)
        return

    # ---------- 2. recessed_balcony_stack (deep recessed balcony cavity + waist parapet + railing) ----------
    if asm == "recessed_balcony_stack":
        base_wall()
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + 0.18, 0.0, 0.65, trim_rgb)
                for bi in range(n_b):
                    bu0, bu1 = bi * bw + 0.16, (bi + 1) * bw - 0.16
                    if bu1 - bu0 < 0.8:
                        continue
                    # Recessed dark sliding door plane
                    mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, bu0 + 0.06, bu1 - 0.06, fy + 0.18, fy + fh * 0.86, 0.03, glass_rgb)
                    # Waist-high solid parapet box + metal rail bar above
                    mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, bu0, bu1, fy + 0.18, fy + fh * 0.42, 0.46, 0.62, accent_rgb)
                    mb.add_box("V4Grille", p0, u_axis, out_n, Y_AXIS, bu0, bu1, fy + fh * 0.42 + 0.22, fy + fh * 0.42 + 0.26, 0.56, 0.60, grille_rgb)
                    mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, bu0 - 0.16, bu0, fy + 0.18, fy + fh, 0.0, 0.62, wall_rgb)
            else:
                mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.12, width - 0.12, fy + 0.20, fy + fh * 0.86, 0.04, glass_rgb)
                mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, 0.08, width - 0.08, fy + 0.18, fy + fh * 0.42, 0.28, accent_rgb)
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + 0.18, 0.30, trim_rgb)
        return

    # ---------- 3. veranda_tong_lau (colonnaded piers + cornice bands + tall shutters/casements) ----------
    if asm == "veranda_tong_lau":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.28, 0.0, 0.32, wall_rgb)
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.04, width + 0.04, fy + fh * 0.86, fy + fh, 0.0, 0.42, trim_rgb)
                if is_street and fi < 8:
                    for bi in range(n_b):
                        if seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:vtac") < ac_prob:
                            mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, bi * bw + bw * 0.45, fy + fh * 0.29, 0.06, w=0.56, h=0.38, d=0.28, bracket=False, lod=lod)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.28, 0.14, wall_rgb)
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy + fh * 0.86, fy + fh, 0.22, trim_rgb)
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.18), min(width, pu + 0.18), y0, y1, 0.0, 0.38, trim_rgb)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.16), min(width, pu + 0.16), y0, y1, 0.20, trim_rgb)
        return

    # ---------- 4. terracotta_boxed_hood (4-sided projecting surrounds + continuous cream stringcourses) ----------
    if asm == "terracotta_boxed_hood":
        base_wall()
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            wy0, wy1 = fy + fh * 0.28, fy + fh * 0.78
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.02, width + 0.02, fy + 0.02, fy + 0.20, 0.0, 0.26, trim_rgb)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy + 0.02, fy + 0.20, 0.14, trim_rgb)
            for bi in range(n_b):
                wu0, wu1 = bi * bw + bw * 0.18, bi * bw + bw * 0.82
                if wu1 - wu0 < 0.6:
                    continue
                mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0, wu1, wy0, wy1, 0.025, glass_rgb)
                if lod == 0:
                    d_s, ts = 0.28, 0.11
                    mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, wu0 - ts, wu1 + ts, wy1, wy1 + ts, 0.0, d_s, accent_rgb)
                    mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, wu0 - ts, wu1 + ts, wy0 - ts, wy0, 0.0, d_s, tint(accent_rgb, 0.90))
                    mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, wu0 - ts, wu0, wy0, wy1, 0.0, d_s, accent_rgb)
                    mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, wu1, wu1 + ts, wy0, wy1, 0.0, d_s, accent_rgb)
                    mid = 0.5 * (wu0 + wu1)
                    mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mid - 0.025, mid + 0.025, wy0, wy1, 0.02, 0.06, dark_frame)
                    if is_street and fi < 14 and seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:thac") < ac_prob:
                        mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, wu1 - 0.54, wy0 + 0.02, 0.04, w=0.52, h=0.36, d=0.28, bracket=False, lod=lod)
        return

    # ---------- 5. box_hood_pair (4-sided white projecting box hoods + multi-pane white sashes + grilles) ----------
    if asm == "box_hood_pair":
        base_wall()
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            wy0, wy1 = fy + fh * 0.28, fy + fh * 0.80
            for bi in range(n_b):
                wu0, wu1 = bi * bw + bw * 0.16, bi * bw + bw * 0.84
                if wu1 - wu0 < 0.65:
                    continue
                mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0, wu1, wy0, wy1, 0.03, glass_rgb)
                if lod == 0:
                    d_h, th = 0.34, 0.10
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - th, wu1 + th, wy1, wy1 + th, 0.0, d_h, trim_rgb)
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - th, wu1 + th, wy0 - th, wy0, 0.0, d_h * 0.85, trim_rgb)
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - th, wu0, wy0, wy1, 0.0, d_h * 0.90, trim_rgb)
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu1, wu1 + th, wy0, wy1, 0.0, d_h * 0.90, trim_rgb)
                    for k in (0.33, 0.67):
                        mu = wu0 + (wu1 - wu0) * k
                        mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mu - 0.025, mu + 0.025, wy0, wy1, 0.03, 0.07, white_frame)
                    if seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:bhgr") < grille_prob:
                        for gk in (0.30, 0.60):
                            gy = wy0 + (wy1 - wy0) * gk
                            mb.add_box("V4Grille", p0, u_axis, out_n, Y_AXIS, wu0, wu1, gy - 0.015, gy + 0.015, 0.14, 0.17, white_frame)
                    if is_street and fi < 16 and seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:bhac") < ac_prob:
                        mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, wu1 - 0.60, wy0 - 0.46, 0.02, w=0.56, h=0.36, d=0.32, bracket=True, lod=lod)
                else:
                    mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - 0.06, wu1 + 0.06, wy1, wy1 + 0.12, 0.14, trim_rgb)
        if is_street and lod == 0 and width > 4.0:
            mb.add_box("V4Pipe", p0, u_axis, out_n, Y_AXIS, 0.14, 0.24, y0, y1, 0.0, 0.12, pipe_rgb)
        return

    # ---------- 6. paired_eyebrow_sill (symmetrical paired windows + individual eyebrow hoods) ----------
    if asm == "paired_eyebrow_sill":
        base_wall()
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            wy0, wy1 = fy + fh * 0.30, fy + fh * 0.80
            for bi in range(n_b):
                c_u = bi * bw + bw * 0.5
                pw = min(0.95, bw * 0.32)
                for side in (-1, 1):
                    wu0 = c_u + (0.14 if side > 0 else -(0.14 + pw))
                    wu1 = wu0 + pw
                    if wu0 < 0.06 or wu1 > width - 0.06:
                        continue
                    mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0, wu1, wy0, wy1, 0.025, glass_rgb)
                    if lod == 0:
                        mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - 0.07, wu1 + 0.07, wy1, wy1 + 0.12, 0.0, 0.26, trim_rgb)
                        mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, wu0 - 0.05, wu1 + 0.05, wy0 - 0.09, wy0, 0.0, 0.18, trim_rgb)
                        mid = 0.5 * (wu0 + wu1)
                        mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mid - 0.02, mid + 0.02, wy0, wy1, 0.025, 0.06, dark_frame)
                        if is_street and fi < 16 and seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:{side}:peac") < ac_prob:
                            mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, wu0 + 0.06, wy0 - 0.44, 0.02, w=0.52, h=0.34, d=0.28, bracket=True, lod=lod)
        return

    # ---------- 7. vertical_rib_tower (bold projecting vertical colored structural ribs) ----------
    if asm == "vertical_rib_tower":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.34, 0.0, 0.18, wall_rgb)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.34, 0.10, wall_rgb)
        # Bold continuous vertical accent ribs (0.40 m proud!)
        for bi in range(n_b + 1):
            pu = bi * bw
            rw = 0.22 if (0 < bi < n_b) else 0.18
            if lod == 0:
                mb.add_box("V4Accent", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - rw), min(width, pu + rw), y0, y1, 0.0, 0.42, accent_rgb)
            else:
                mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - rw), min(width, pu + rw), y0, y1, 0.24, accent_rgb)
        return

    # ---------- 8. spandrel_panel_grid (116-118 DVRW: concrete piers + faceted dark green mosaic balcony panels!) ----------
    if asm == "spandrel_panel_grid":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            py1 = fy + fh * 0.44
            for bi in range(n_b):
                bu0, bu1 = bi * bw + 0.16, (bi + 1) * bw - 0.16
                if bu1 - bu0 < 0.7:
                    continue
                if lod == 0:
                    # Faceted projecting angled bay parapet (iconic HK composite building shape!)
                    bmid = 0.5 * (bu0 + bu1)
                    d_edge, d_peak = 0.22, 0.52
                    pt = lambda uu, yy, dd: p0 + u_axis * uu + Y_AXIS * yy + out_n * dd
                    mb.add_quad("V4Accent", pt(bu0, fy + 0.06, d_edge), pt(bmid, fy + 0.06, d_peak), pt(bmid, py1, d_peak), pt(bu0, py1, d_edge), accent_rgb)
                    mb.add_quad("V4Accent", pt(bmid, fy + 0.06, d_peak), pt(bu1, fy + 0.06, d_edge), pt(bu1, py1, d_edge), pt(bmid, py1, d_peak), tint(accent_rgb, 0.88))
                    # Top sill coping & slab beam
                    mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, bu0, bu1, fy, fy + 0.08, 0.0, d_peak, trim_rgb)
                    mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, bmid - 0.025, bmid + 0.025, py1, fy + fh, 0.03, 0.08, white_frame)
                    if is_street and seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:spac") < ac_prob:
                        mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, bu1 - 0.56, py1 + 0.02, 0.04, w=0.52, h=0.36, d=0.30, bracket=False, lod=lod)
                else:
                    mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, bu0, bu1, fy + 0.06, py1, 0.28, accent_rgb)
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.16), min(width, pu + 0.16), y0, y1, 0.0, 0.36, wall_rgb)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.16), min(width, pu + 0.16), y0, y1, 0.22, wall_rgb)
        return

    # ---------- 9. slab_balcony_grille (deep 0.58 m cantilevered slabs + steel guardrails + ACs) ----------
    if asm == "slab_balcony_grille":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.36, 0.0, 0.18, wall_rgb)
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.04, width + 0.04, fy - 0.08, fy + 0.14, 0.14, 0.56, trim_rgb)
                for gy in (fy + 0.50, fy + 0.84):
                    mb.add_box("V4Grille", p0, u_axis, out_n, Y_AXIS, 0.04, width - 0.04, gy, gy + 0.035, 0.42, 0.46, grille_rgb)
                if is_street and fi < 14:
                    for bi in range(n_b):
                        if seeded_val(f"{bid}:{tier_i}:{ei}:{fi}:{bi}:slac") < ac_prob:
                            au = bi * bw + bw * 0.44
                            if au + 0.60 < width:
                                mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, au, fy + 0.15, 0.16, w=0.58, h=0.38, d=0.30, bracket=False, lod=lod)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.36, 0.14, wall_rgb)
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy - 0.06, fy + 0.14, 0.30, trim_rgb)
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.15), min(width, pu + 0.15), y0, y1, 0.0, 0.22, wall_rgb)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.14), min(width, pu + 0.14), y0, y1, 0.16, wall_rgb)
        return

    # ---------- 10. tall_pilaster_diamond (3F cream/dark stone podium + 3D diamond X-lattice grilles) ----------
    if asm == "tall_pilaster_diamond":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.28), min(width, pu + 0.28), y0, y1, 0.0, 0.34, trim_rgb)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.28), min(width, pu + 0.28), y0, y1, 0.18, trim_rgb)
        for fi in range(n_fl + 1):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, max(y0, fy - 0.30), min(y1, fy + 0.30), 0.0, 0.28, trim_rgb)
            else:
                mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, max(y0, fy - 0.28), min(y1, fy + 0.28), 0.16, trim_rgb)
        if lod == 0:
            for fi in range(n_fl):
                fy0, fy1 = y0 + fi * fh + 0.30, y0 + (fi + 1) * fh - 0.30
                if fy1 - fy0 < 1.0:
                    continue
                for bi in range(n_b):
                    bu0, bu1 = bi * bw + 0.28, (bi + 1) * bw - 0.28
                    if bu1 - bu0 < 0.8:
                        continue
                    for k in (0.33, 0.67):
                        mu = bu0 + (bu1 - bu0) * k
                        mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mu - 0.03, mu + 0.03, fy0, fy1, 0.04, 0.09, bronze_rgb)
                    for ri in range(3):
                        ry0, ry1 = fy0 + (fy1 - fy0) * ri / 3, fy0 + (fy1 - fy0) * (ri + 1) / 3
                        for ci in range(3):
                            cu0, cu1 = bu0 + (bu1 - bu0) * ci / 3, bu0 + (bu1 - bu0) * (ci + 1) / 3
                            mb.add_diag_bar("V4Grille", p0, u_axis, out_n, Y_AXIS, cu0, ry0, cu1, ry1, 0.075, 0.026, hex_to_rgb_lin("#4f4840"))
                            mb.add_diag_bar("V4Grille", p0, u_axis, out_n, Y_AXIS, cu1, ry0, cu0, ry1, 0.075, 0.026, hex_to_rgb_lin("#4f4840"))
        return

    # ---------- 11. commercial_wide_ribbon (Lucky Commercial Centre: sea-green glass + flush tan spandrels) ----------
    if asm == "commercial_wide_ribbon":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        n_b = max(1, round(width / bay_w))
        bw = width / n_b
        for fi in range(n_fl):
            fy = y0 + fi * fh
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.42, 0.0, 0.16, wall_rgb)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, width, fy, fy + fh * 0.42, 0.08, wall_rgb)
        if lod == 0:
            mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, 0.0, 0.28, y0, y1, 0.0, 0.17, wall_rgb)
            mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, width - 0.28, width, y0, y1, 0.0, 0.17, wall_rgb)
            for bi in range(1, n_b):
                mu = bi * bw
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mu - 0.04, mu + 0.04, y0, y1, 0.0, 0.07, dark_frame)
        return

    # ---------- 12. curtain_transom_grid / curtain_gold_bay (reflective curtain wall + bowed bronze bay!) ----------
    if asm in ("curtain_transom_grid", "curtain_gold_bay"):
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, glass_rgb, out_n)
        n_fl = max(1, round(uh / floor_h))
        fh = uh / n_fl
        step = 1 if lod == 0 else 2
        for fi in range(0, n_fl + 1, step):
            fy = y0 + fi * fh
            sh = 0.22 if fi % 4 != 0 else 0.38
            if lod == 0:
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, 0.0, width, max(y0, fy - sh * 0.5), min(y1, fy + sh * 0.5), 0.0, 0.12, accent_rgb)
            else:
                mb.add_front_strip("V4Frame", p0, u_axis, out_n, Y_AXIS, 0.0, width, max(y0, fy - sh * 0.5), min(y1, fy + sh * 0.5), 0.08, accent_rgb)
        if lod == 0:
            n_b = max(1, round(width / bay_w))
            bw = width / n_b
            for bi in range(n_b + 1):
                bu = bi * bw
                mw = 0.05 if bi % 2 else 0.10
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, max(0.0, bu - mw * 0.5), min(width, bu + mw * 0.5), y0, y1, 0.0, 0.07, accent_rgb)
        # Signature bronze/gold faceted bowed bay (matching B33057 North Skyline Feb 2024 — inset top & bottom!)
        if asm == "curtain_gold_bay" and width >= 7.0:
            gu0, gu1 = width * 0.31, width * 0.69
            gy0 = y0 + max(1.6, uh * 0.10)
            gy1 = y1 - max(1.6, uh * 0.10)
            d_bay = 0.88 if lod == 0 else 0.42
            pt = lambda uu, yy, dd: p0 + u_axis * uu + Y_AXIS * yy + out_n * dd
            g0l = gu0 + (gu1 - gu0) * 0.18
            g1r = gu1 - (gu1 - gu0) * 0.18
            mb.add_quad("V4GlassGold", pt(gu0, gy0, 0.06), pt(g0l, gy0, d_bay), pt(g0l, gy1, d_bay), pt(gu0, gy1, 0.06), tint(gold_glass, 0.86))
            mb.add_quad("V4GlassGold", pt(g0l, gy0, d_bay), pt(g1r, gy0, d_bay), pt(g1r, gy1, d_bay), pt(g0l, gy1, d_bay), gold_glass, out_n)
            mb.add_quad("V4GlassGold", pt(g1r, gy0, d_bay), pt(gu1, gy0, 0.06), pt(gu1, gy1, 0.06), pt(g1r, gy1, d_bay), tint(gold_glass, 0.86))
            if lod == 0:
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, gu0 - 0.16, gu1 + 0.16, gy1, gy1 + 0.38, 0.0, d_bay + 0.08, accent_rgb)
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, gu0 - 0.16, gu1 + 0.16, gy0 - 0.38, gy0, 0.0, d_bay + 0.08, accent_rgb)
                for fi in range(1, n_fl):
                    fy = y0 + fi * fh
                    if gy0 + 0.4 < fy < gy1 - 0.4:
                        mb.add_front_strip("V4Frame", p0, u_axis, out_n, Y_AXIS, g0l, g1r, fy - 0.06, fy + 0.06, d_bay + 0.02, accent_rgb)
        return

    # ---------- 13. refuge_louver_band (隔火層 / mechanical band + transfer columns + horizontal louvers) ----------
    if asm == "refuge_louver_band":
        mb.add_quad("V4Accent", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, tint(accent_rgb, 0.65), out_n)
        n_b = max(2, round(width / 4.2))
        bw = width / n_b
        for bi in range(n_b + 1):
            pu = bi * bw
            if lod == 0:
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.28), min(width, pu + 0.28), y0, y1, 0.0, 0.24, wall_rgb)
            else:
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.26), min(width, pu + 0.26), y0, y1, 0.12, wall_rgb)
        if lod == 0:
            n_lv = max(3, min(14, round(uh / 0.38)))
            for li in range(n_lv):
                ly = y0 + 0.20 + (uh - 0.40) * li / max(1, n_lv - 1)
                mb.add_box("V4Grille", p0, u_axis, out_n, Y_AXIS, 0.0, width, ly, ly + 0.10, 0.06, 0.16, trim_rgb)
        else:
            mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, y0, y0 + 0.22, 0.14, trim_rgb)
            mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, y1 - 0.22, y1, 0.14, trim_rgb)
        return

    # ---------- 14. mezzanine_commercial_band (1F-2F signage/mezzanine/red frieze band) ----------
    if asm == "mezzanine_commercial_band":
        base_wall()
        mb.add_front_strip("V4Accent", p0, u_axis, out_n, Y_AXIS, 0.12, width - 0.12, y0 + 0.32, y1 - 0.32, 0.06, accent_rgb)
        if lod == 0:
            mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.02, width + 0.02, y1 - 0.30, y1, 0.0, 0.28, trim_rgb)
            mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.02, width + 0.02, y0, y0 + 0.28, 0.0, 0.28, trim_rgb)
            # Subtle vertical dividers
            n_b = max(1, round(width / 3.8))
            for bi in range(1, n_b):
                mu = width * bi / n_b
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, mu - 0.08, mu + 0.08, y0 + 0.28, y1 - 0.28, 0.05, 0.14, wall_rgb)
        return

    # ---------- 15. shophouse_ribbon_10 (2F narrow 10-pane vertical ribbon + nested ACs) ----------
    if asm == "shophouse_ribbon_10":
        base_wall()
        wy0, wy1 = y0 + uh * 0.20, y0 + uh * 0.78
        mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, 0.24, width - 0.24, wy0, wy1, 0.03, glass_rgb)
        if lod == 0:
            mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.14, width - 0.14, wy1, wy1 + 0.16, 0.0, 0.18, trim_rgb)
            mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.14, width - 0.14, wy0 - 0.12, wy0, 0.0, 0.18, trim_rgb)
            n_p = max(2, round((width - 0.5) / 0.95))
            pw = (width - 0.5) / n_p
            for pi in range(n_p + 1):
                mu = 0.25 + pi * pw
                mb.add_box("V4Frame", p0, u_axis, out_n, Y_AXIS, mu - 0.035, mu + 0.035, wy0, wy1, 0.03, 0.08, dark_frame)
            if n_p >= 4:
                mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, 0.32, wy0 + 0.04, 0.02, w=0.60, h=0.40, d=0.32, bracket=False, lod=lod)
                mb.add_ac_unit(p0, u_axis, out_n, Y_AXIS, 0.25 + pw * (n_p - 2), wy0 + 0.04, 0.02, w=0.60, h=0.40, d=0.32, bracket=False, lod=lod)
        return

    # ---------- 16. penthouse_colonnade (top-floor setback cornice + shadow loggia) ----------
    if asm == "penthouse_colonnade":
        mb.add_quad("V4Glass", p0 + Y_AXIS * y0, p1 + Y_AXIS * y0, p1 + Y_AXIS * y1, p0 + Y_AXIS * y1, tint(glass_rgb, 0.72), out_n)
        n_b = max(2, round(width / 3.0))
        bw = width / n_b
        if lod == 0:
            mb.add_box("V4Trim", p0, u_axis, out_n, Y_AXIS, -0.06, width + 0.06, y1 - 0.42, y1, 0.0, 0.48, trim_rgb)
            for bi in range(n_b + 1):
                pu = bi * bw
                mb.add_box("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.22), min(width, pu + 0.22), y0, y1 - 0.42, 0.0, 0.32, wall_rgb)
        else:
            mb.add_front_strip("V4Trim", p0, u_axis, out_n, Y_AXIS, 0.0, width, y1 - 0.44, y1, 0.26, trim_rgb)
            for bi in range(n_b + 1):
                pu = bi * bw
                mb.add_front_strip("V4Wall", p0, u_axis, out_n, Y_AXIS, max(0.0, pu - 0.22), min(width, pu + 0.22), y0, y1 - 0.44, 0.16, wall_rgb)
        return

    # ---------- utility fallback: recessed_utility_stack ----------
    base_wall()
    n_fl = max(1, round(uh / max(floor_h, 3.0)))
    fh = uh / n_fl
    n_b = max(1, min(3, round(width / 3.8)))
    bw = width / n_b
    for fi in range(n_fl):
        fy = y0 + fi * fh
        for bi in range(n_b):
            if seeded_val(f"{bid}:{tier_i}:{ei}:{bi}:util") < 0.35:
                continue
            wu0, wu1 = bi * bw + bw * 0.30, bi * bw + bw * 0.70
            if wu1 - wu0 < 0.45:
                continue
            mb.add_front_strip("V4Glass", p0, u_axis, out_n, Y_AXIS, wu0, wu1, fy + fh * 0.36, fy + fh * 0.74, 0.025, glass_rgb)
    if is_street and lod == 0 and width > 2.5:
        mb.add_box("V4Pipe", p0, u_axis, out_n, Y_AXIS, 0.12, 0.22, y0, y1, 0.02, 0.14, pipe_rgb)


# ---------------------------------------------------------------------------
# SURVEY CROWN PRESERVATION (exact alignment using footprint centroid)
# ---------------------------------------------------------------------------
def add_survey_crown(mb: MeshBuilder, b_record: dict, cx, cy, cz, base_world_y, slice_local_z, crown_rgb, frame_rgb, lod: int):
    arr = read_arrays(b_record)
    verts = arr[0]
    if len(verts) < 3 or len(verts) % 3 != 0:
        return 0
    tris = verts.reshape(-1, 3, 3)
    keep = tris[:, :, 2].max(axis=1) > slice_local_z
    if not np.any(keep):
        return 0
    fp = shape(b_record["footprint_geometry"])
    ox = fp.centroid.x - 0.5 * (verts[:, 0].min() + verts[:, 0].max())
    oz = fp.centroid.y + 0.5 * (verts[:, 1].min() + verts[:, 1].max())
    kt = tris[keep]
    added = 0
    for tri in kt:
        # In LOD2 drop tiny micro-triangles (< 0.35 m2) to keep skyline crisp & ultra-light
        if lod >= 2:
            e1, e2 = tri[1] - tri[0], tri[2] - tri[0]
            area = 0.5 * float(np.linalg.norm(np.cross(e1, e2)))
            if area < 0.35:
                continue
        pts = [(ox + float(tri[k, 0]) - cx, base_world_y + float(tri[k, 2]) - cy, oz - float(tri[k, 1]) - cz) for k in range(3)]
        mat = "V4Frame" if max(p[1] for p in pts) > (base_world_y - cy + slice_local_z + 5.5) else "V4Trim"
        mb.add_tri(mat, pts[0], pts[1], pts[2], frame_rgb if mat == "V4Frame" else crown_rgb)
        added += 1
    return added


# ---------------------------------------------------------------------------
# REFERENCE-BACKED STACKED SPECS FOR ALL 20 BUILDINGS IN block_-7_-3
# Verified against 20 LandsD 4-side textured models + 9 Street View captures!
# ---------------------------------------------------------------------------
SPECS = {
    # 1. Tallest NE tower (116.5 m, m13=18.4): teal curtain + gold/bronze inset bays + dark louver refuge + crown/spire
    "B330571659601063C0": {
        "ground": ("stone_podium_entry", 0.0, "#3d4248"),
        "keep_crown_m": 13.5,
        "tiers": [
            {"z": [0.00, 0.11], "asm": "tall_pilaster_diamond", "wall": "#3c434a", "trim": "#565e66", "accent": "#8f7852", "glass": "#18242e", "fh": 4.2, "bw": 3.4},
            {"z": [0.11, 0.39], "asm": "curtain_gold_bay",      "wall": "#25484a", "trim": "#7c6c52", "accent": "#9e7c4e", "glass": "#1f5a5c", "fh": 3.3, "bw": 2.0,
             "sides": {"W": {"asm": "curtain_transom_grid"}, "S": {"asm": "curtain_transom_grid"}}},
            {"z": [0.39, 0.46], "asm": "refuge_louver_band",    "wall": "#343b42", "trim": "#6c7378", "accent": "#1e2429", "glass": "#151a1f", "fh": 3.6, "bw": 4.0},
            {"z": [0.46, 0.90], "asm": "curtain_gold_bay",      "wall": "#244749", "trim": "#7c6c52", "accent": "#a48252", "glass": "#215f61", "fh": 3.3, "bw": 2.0,
             "sides": {"W": {"asm": "curtain_transom_grid"}, "S": {"asm": "curtain_transom_grid"}}},
            {"z": [0.90, 1.00], "asm": "penthouse_colonnade",   "wall": "#3d4348", "trim": "#c9b998", "accent": "#a48252", "glass": "#1a2f34", "fh": 3.8, "bw": 3.0},
        ],
    },
    # 2. Ultra-slender beige-tan tower (99.0 m, m13=18.13): recessed S balcony stack + warm tan plain E/W walls + blue-logo crown
    "B330271656401063C0": {
        "ground": ("commercial_lobby", 0.0, "#756b60"),
        "keep_crown_m": 8.5,
        "tiers": [
            {"z": [0.00, 0.08], "asm": "mezzanine_commercial_band", "wall": "#988d80", "trim": "#cfc4b4", "accent": "#5f5850", "glass": "#1e252b", "fh": 3.8, "bw": 3.2},
            {"z": [0.08, 0.92], "asm": "recessed_balcony_stack",    "wall": "#cbb495", "trim": "#dfd1bc", "accent": "#4d4b4a", "glass": "#1c2630", "fh": 3.1, "bw": 3.2,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#cbb495"}, "W": {"asm": "recessed_utility_stack", "wall": "#bfa788"}, "N": {"asm": "recessed_utility_stack", "wall": "#7f7f82"}}},
            {"z": [0.92, 1.00], "asm": "penthouse_colonnade", "wall": "#cbb495", "trim": "#e2d7c5", "accent": "#8c7258", "glass": "#202830", "fh": 3.5, "bw": 3.0},
        ],
    },
    # 3. Slender dark-slate tower SW (92.1 m, m13=18.39): dark ribs + recessed balconies + light grey party wall E/W + crown
    "B329821653001063C0": {
        "ground": ("commercial_lobby", 0.0, "#5e6166"),
        "keep_crown_m": 9.0,
        "tiers": [
            {"z": [0.00, 0.88], "asm": "vertical_rib_tower", "wall": "#5c6066", "trim": "#9fa4aa", "accent": "#3f4348", "glass": "#1e2832", "fh": 3.0, "bw": 2.6,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#cfd2d6"}, "W": {"asm": "recessed_utility_stack", "wall": "#5d6065"}}},
            {"z": [0.88, 1.00], "asm": "penthouse_colonnade", "wall": "#6b6f75", "trim": "#b5bac0", "accent": "#4a4e54", "glass": "#1d242c", "fh": 3.4, "bw": 2.8},
        ],
    },
    # 4. Lucky Commercial Centre (84.5 m, m13=3.43): dark commercial base + bright green/beige mezzanine + sea-green ribbon shaft!
    "B329841657001063C0": {
        "ground": ("commercial_lobby", 4.4, "#5c4d42"),
        "keep_crown_m": 4.8,
        "tiers": [
            {"z": [0.00, 0.09], "asm": "mezzanine_commercial_band", "wall": "#c4b29c", "trim": "#d8cab6", "accent": "#3b8c52", "glass": "#1d282e", "fh": 3.6, "bw": 3.6},
            {"z": [0.09, 0.89], "inset_m": 0.45, "asm": "commercial_wide_ribbon", "wall": "#c9baa6", "trim": "#dcd0be", "accent": "#5b6466", "glass": "#2c6d68", "fh": 3.35, "bw": 3.2,
             "sides": {"N": {"asm": "paired_eyebrow_sill", "wall": "#c5c3be", "ac": 0.35}}},
            {"z": [0.89, 1.00], "asm": "penthouse_colonnade", "wall": "#c9baa6", "trim": "#dfd5c6", "accent": "#7c6e5c", "glass": "#2a393c", "fh": 3.6, "bw": 3.4},
        ],
    },
    # 5. Pale lavender residential tower NW (66.7 m, m13=9.53): white 4-sided box hoods on N/S, cool grey light-well E/W, red-accent crown
    "B329811659501063C0": {
        "ground": ("commercial_lobby", 0.0, "#8f8b96"),
        "tiers": [
            {"z": [0.00, 0.48], "asm": "box_hood_pair", "wall": "#b5add0", "trim": "#e6e4ee", "accent": "#8c82ad", "glass": "#1d2834", "fh": 2.95, "bw": 2.8, "ac": 0.55, "gr": 0.65,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#d8d6dc"}, "W": {"asm": "recessed_utility_stack", "wall": "#c8c5ce"}}},
            {"z": [0.48, 0.53], "asm": "refuge_louver_band", "wall": "#c2bdd6", "trim": "#e6e4ee", "accent": "#5c5670", "glass": "#20232b", "fh": 3.0, "bw": 3.2},
            {"z": [0.53, 0.91], "asm": "box_hood_pair", "wall": "#bcb4d6", "trim": "#e8e6f0", "accent": "#8e84b0", "glass": "#1d2834", "fh": 2.95, "bw": 2.8, "ac": 0.45, "gr": 0.55,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#dad8de"}, "W": {"asm": "recessed_utility_stack", "wall": "#cac8d0"}}},
            {"z": [0.91, 1.00], "inset_m": 0.40, "asm": "penthouse_colonnade", "wall": "#c4bed6", "trim": "#e8e4ee", "accent": "#9e4842", "glass": "#20252e", "fh": 3.2, "bw": 2.8},
        ],
    },
    # 6. Weathered grey-beige mid-high tower (58.3 m, m13=3.67): dark podium base + deep slab sunshades + stepped penthouse
    "B330061656201063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#7e7a72"),
        "tiers": [
            {"z": [0.00, 0.16], "asm": "mezzanine_commercial_band", "wall": "#8e8980", "trim": "#b8b2a8", "accent": "#5e5a54", "glass": "#1c2329", "fh": 3.6, "bw": 3.4},
            {"z": [0.16, 0.87], "inset_m": 0.55, "asm": "slab_balcony_grille", "wall": "#a8a59e", "trim": "#ccc9c1", "accent": "#76746e", "glass": "#1c2630", "fh": 2.95, "bw": 2.7, "ac": 0.62,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#6f7782"}, "W": {"asm": "recessed_utility_stack", "wall": "#98968f"}}},
            {"z": [0.87, 1.00], "inset_m": 0.50, "asm": "penthouse_colonnade", "wall": "#a2a09a", "trim": "#cbc8c0", "accent": "#66645e", "glass": "#1d242c", "fh": 3.2, "bw": 2.8},
        ],
    },
    # 7. Sze Yap Building SE corner (43.5 m, m13=3.67): terracotta mezzanine + ochre/cream main bays + terracotta E corner!
    "B330521655701063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#e0dad0"),
        "tiers": [
            {"z": [0.00, 0.14], "asm": "veranda_tong_lau", "wall": "#b86850", "trim": "#ede5d2", "accent": "#9e4f3b", "glass": "#1c242c", "fh": 3.4, "bw": 3.2, "ac": 0.25},
            {"z": [0.14, 0.52], "asm": "cantilever_bay_windows", "wall": "#d8c49a", "trim": "#eee4cc", "accent": "#b8654b", "glass": "#1e2730", "fh": 3.0, "bw": 2.6, "ac": 0.52,
             "sides": {"E": {"asm": "terracotta_boxed_hood", "wall": "#c46e54", "accent": "#b85c42"}, "W": {"asm": "recessed_utility_stack", "wall": "#d8d8d6"}}},
            {"z": [0.52, 0.90], "asm": "terracotta_boxed_hood", "wall": "#d4c096", "trim": "#efe5cc", "accent": "#c06e54", "glass": "#1e2730", "fh": 3.0, "bw": 2.5, "ac": 0.44,
             "sides": {"E": {"asm": "terracotta_boxed_hood", "wall": "#c46e54", "accent": "#e8ddc6"}, "W": {"asm": "recessed_utility_stack", "wall": "#d8d8d6"}}},
            {"z": [0.90, 1.00], "asm": "penthouse_colonnade", "wall": "#dfd4ba", "trim": "#f0e8d4", "accent": "#b8654b", "glass": "#20272e", "fh": 3.2, "bw": 2.8},
        ],
    },
    # 8. Chiu Chow Association Bldg (43.0 m, m13=2.8): yellow-stone base + terracotta boxed hoods + DEEP RED top band!
    "B330361655801063C0": {
        "ground": ("retail_fascia_awning", 4.3, "#bba46a"),
        "tiers": [
            {"z": [0.00, 0.80], "asm": "terracotta_boxed_hood", "wall": "#b45e47", "trim": "#ece2cd", "accent": "#c26c52", "glass": "#1d2730", "fh": 3.05, "bw": 2.45, "ac": 0.48,
             "sides": {"N": {"asm": "slab_balcony_grille", "wall": "#b9a888"}, "E": {"asm": "recessed_utility_stack", "wall": "#cfc9bf"}, "W": {"asm": "recessed_utility_stack", "wall": "#c4c0b8"}}},
            {"z": [0.80, 0.91], "asm": "mezzanine_commercial_band", "wall": "#e4dac5", "trim": "#f0e8d6", "accent": "#9e2b27", "glass": "#221818", "fh": 3.8, "bw": 4.0},
            {"z": [0.91, 1.00], "asm": "penthouse_colonnade", "wall": "#dcd0ba", "trim": "#ede5d2", "accent": "#9e2b27", "glass": "#1d232a", "fh": 3.2, "bw": 3.0},
        ],
    },
    # 9. Tall narrow grey composite SW (34.9 m)
    "B329911653201063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#74706a"),
        "tiers": [
            {"z": [0.00, 0.58], "asm": "slab_balcony_grille", "wall": "#96928b", "trim": "#c6c2ba", "accent": "#66625c", "glass": "#1c2630", "fh": 2.95, "bw": 2.6, "ac": 0.58,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#9e9c98"}, "W": {"asm": "recessed_utility_stack", "wall": "#9e9c98"}}},
            {"z": [0.58, 1.00], "asm": "paired_eyebrow_sill", "wall": "#8e8c84", "trim": "#c8c5bc", "accent": "#66635c", "glass": "#1c2630", "fh": 2.95, "bw": 2.8, "ac": 0.45},
        ],
    },
    # 10. Twin narrow grey-teal composite SW (34.9 m)
    "B329951652901063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#726e68"),
        "tiers": [
            {"z": [0.00, 0.62], "asm": "slab_balcony_grille", "wall": "#94918a", "trim": "#c4c1b8", "accent": "#65625b", "glass": "#1c2630", "fh": 2.95, "bw": 2.6, "ac": 0.55,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#9b9b96"}, "W": {"asm": "recessed_utility_stack", "wall": "#9b9b96"}}},
            {"z": [0.62, 1.00], "asm": "recessed_balcony_stack", "wall": "#8c9390", "trim": "#c8d0ce", "accent": "#3f7d76", "glass": "#1c282b", "fh": 3.0, "bw": 2.8, "ac": 0.40},
        ],
    },
    # 11. Vivid GOLDEN-OCHRE corner building (26.6 m) — confirmed in LandsD E ortho!
    "B330091653501063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#8c8276"),
        "tiers": [
            {"z": [0.00, 0.84], "asm": "terracotta_boxed_hood", "wall": "#d1983d", "trim": "#f0eadc", "accent": "#c0822a", "glass": "#1f2730", "fh": 3.0, "bw": 2.5, "ac": 0.45},
            {"z": [0.84, 1.00], "asm": "mezzanine_commercial_band", "wall": "#e0d8c8", "trim": "#f2ece0", "accent": "#c0822a", "glass": "#22272e", "fh": 3.2, "bw": 3.0},
        ],
    },
    # 12. SW corner pale grey tenement (25.6 m): veranda base + slab upper floors
    "B329711653601063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#8a8884"),
        "tiers": [
            {"z": [0.00, 0.35], "asm": "veranda_tong_lau", "wall": "#b0b2ae", "trim": "#d8dad6", "accent": "#767a76", "glass": "#1d262e", "fh": 3.1, "bw": 2.5, "ac": 0.40},
            {"z": [0.35, 1.00], "asm": "slab_balcony_grille", "wall": "#a8aaad", "trim": "#d4d6d9", "accent": "#76787d", "glass": "#1c2630", "fh": 3.0, "bw": 2.6, "ac": 0.50},
        ],
    },
    # 13. Dark grey-brown interior mid-rise (25.0 m): bay windows + penthouse
    "B330121652401063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#6c6862"),
        "tiers": [
            {"z": [0.00, 0.82], "asm": "cantilever_bay_windows", "wall": "#98928a", "trim": "#cbc5bc", "accent": "#66625c", "glass": "#1c252e", "fh": 3.0, "bw": 2.8, "ac": 0.50},
            {"z": [0.82, 1.00], "inset_m": 0.40, "asm": "penthouse_colonnade", "wall": "#a29c94", "trim": "#d0cac0", "accent": "#5f5b55", "glass": "#1c252e", "fh": 3.2, "bw": 2.8},
        ],
    },
    # 14. 116-118 Des Voeux Rd W (22.9 m) — EXACT match to ref_sv_dvrw_center_s_up.png!
    "B330011653501063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#b5b0a6"),
        "tiers": [
            {"z": [0.00, 0.19], "inset_m": 0.42, "asm": "mezzanine_commercial_band", "wall": "#c4c2ba", "trim": "#dcdad2", "accent": "#8f8d86", "glass": "#1d262e", "fh": 3.4, "bw": 3.2},
            {"z": [0.19, 1.00], "asm": "spandrel_panel_grid", "wall": "#b4b2a8", "trim": "#d8d6ce", "accent": "#235c4c", "glass": "#1b282c", "fh": 3.1, "bw": 2.5, "ac": 0.48,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#a8a69e"}, "W": {"asm": "recessed_utility_stack", "wall": "#a8a69e"}}},
        ],
    },
    # 15. Twin half of 116-118 DVRW (22.9 m)
    "B330061653201063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#b5b0a6"),
        "tiers": [
            {"z": [0.00, 0.19], "inset_m": 0.42, "asm": "mezzanine_commercial_band", "wall": "#c4c2ba", "trim": "#dcdad2", "accent": "#8f8d86", "glass": "#1d262e", "fh": 3.4, "bw": 3.2},
            {"z": [0.19, 1.00], "asm": "spandrel_panel_grid", "wall": "#b2b0a6", "trim": "#d6d4cc", "accent": "#235c4c", "glass": "#1b282c", "fh": 3.1, "bw": 2.5, "ac": 0.46,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#a8a69e"}, "W": {"asm": "recessed_utility_stack", "wall": "#a8a69e"}}},
        ],
    },
    # 16. South-east composite block (22.7 m): cream veranda podium + recessed blue-green glass upper!
    "B330191651701063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#8f8a82"),
        "tiers": [
            {"z": [0.00, 0.36], "asm": "veranda_tong_lau", "wall": "#cfc3ab", "trim": "#e6dcc8", "accent": "#8f8470", "glass": "#1d262e", "fh": 3.1, "bw": 2.8, "ac": 0.38},
            {"z": [0.36, 1.00], "inset_m": 0.65, "asm": "commercial_wide_ribbon", "wall": "#9ea8a4", "trim": "#cbd4d0", "accent": "#5f6e6a", "glass": "#28585c", "fh": 3.2, "bw": 3.2},
        ],
    },
    # 17. Cream stone 3F commercial podium w/ 3D diamond grilles under B33027 (17.1 m) — EXACT 63 Ko Shing St match!
    "B330281656902063C0": {
        "ground": ("stone_podium_entry", 4.2, "#b5a894"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "tall_pilaster_diamond", "wall": "#ddd3c1", "trim": "#eae2d2", "accent": "#8a785c", "glass": "#1a222a", "fh": 4.2, "bw": 3.4,
             "sides": {"N": {"asm": "paired_eyebrow_sill", "wall": "#a89d8e", "ac": 0.0}}},
        ],
    },
    # 18. White/grey podium under B32982 (16.3 m)
    "B329821652802063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#928e88"),
        "tiers": [
            {"z": [0.00, 0.35], "asm": "mezzanine_commercial_band", "wall": "#d8d5cf", "trim": "#eceae4", "accent": "#76726c", "glass": "#1e262c", "fh": 3.4, "bw": 3.4},
            {"z": [0.35, 1.00], "asm": "veranda_tong_lau", "wall": "#dad7d1", "trim": "#eeece6", "accent": "#807e78", "glass": "#1c2630", "fh": 3.2, "bw": 2.9, "ac": 0.25},
        ],
    },
    # 19. Dark charcoal-slate podium under B33057 (16.3 m) — arched arcade ground + dark pilaster grille upper!
    "B330581659002063C0": {
        "ground": ("arcade_setback", 4.5, "#3f444a"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "tall_pilaster_diamond", "wall": "#3c4248", "trim": "#565e66", "accent": "#947850", "glass": "#162028", "fh": 4.0, "bw": 3.4,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#4c5258"}, "W": {"asm": "recessed_utility_stack", "wall": "#4c5258"}}},
        ],
    },
    # 20. Low 2F shophouse NW (8.7 m, "新成行海味") — 10-pane narrow ribbon window!
    "B329811659602063C0": {
        "ground": ("rolled_shutter_shop", 4.2, "#c8c4bc"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "shophouse_ribbon_10", "wall": "#d6d3cc", "trim": "#e6e4de", "accent": "#8c3c36", "glass": "#1a232a", "fh": 3.6, "bw": 3.0},
        ],
    },
}


def build_lod(lod: int, out_dir: Path) -> dict:
    t0 = time.time()
    manifest = json.loads((ROOT / f"tools/source/city/blocks/{BLOCK}.json").read_text())
    socks = json.loads((ROOT / f"assets/city/frontage/{BLOCK}_sockets.json").read_text())["sockets"]
    cx, cy, cz = manifest["center"]
    sock_pts = [(s["building"], np.array([s["origin"][0] + s["axis"][0] * s["width"] * 0.5 - cx, s["origin"][2] + s["axis"][2] * s["width"] * 0.5 - cz])) for s in socks]
    raw_polys = {b["id"]: shape(b["footprint_geometry"]) for b in manifest["buildings"]}

    mats = ["V4Wall", "V4Trim", "V4Accent", "V4Ground", "V4Roof", "V4Glass", "V4GlassGold", "V4Frame", "V4Grille", "V4Awning", "V4Fascia", "V4AC", "V4Pipe"]
    mb = MeshBuilder(mats)
    per_bldg = []

    for b in manifest["buildings"]:
        bid = b["id"]
        spec = SPECS[bid]
        base_world_y = get_matrix13(b["file"], b["ground"])
        h = float(b["height"])
        y0, y1 = base_world_y - cy, base_world_y - cy + h
        has_gf = base_world_y < 6.0

        poly_raw = raw_polys[bid]
        simp_tol = 0.40 if lod == 0 else (0.55 if lod == 1 else 0.85)
        poly_base = poly_raw.simplify(simp_tol, preserve_topology=True)
        if poly_base.geom_type == "MultiPolygon":
            poly_base = max(poly_base.geoms, key=lambda g: g.area)
        poly_base = orient(poly_base, sign=1.0)
        iou = poly_base.intersection(poly_raw).area / poly_base.union(poly_raw).area if poly_base.union(poly_raw).area > 0 else 1.0

        keep_crown_m = spec.get("keep_crown_m", 0.0)
        shaft_y1 = y1 - keep_crown_m if (keep_crown_m > 0 and h > keep_crown_m + 10.0) else y1
        crown_tris = 0
        if shaft_y1 < y1:
            crown_tris = add_survey_crown(
                mb, b, cx, cy, cz, base_world_y, shaft_y1 - y0,
                hex_to_rgb_lin("#c8bea8"), hex_to_rgb_lin("#9e8258"), lod=lod
            )

        coords_base = [(x - cx, z - cz) for x, z in list(poly_base.exterior.coords)[:-1]]
        roof_rgb = hex_to_rgb_lin("#8a8882")
        mb.add_polygon_cap("V4Roof", coords_base, y0, roof_rgb, up=False)

        before_t = mb.stats()["tris"]
        g_comp, g_h_spec, g_hex = spec["ground"]
        gf_h = g_h_spec if (has_gf and g_h_spec > 0 and (shaft_y1 - y0) > g_h_spec + 2.0) else 0.0
        g_rgb = hex_to_rgb_lin(g_hex)

        # Ground storey along base polygon
        if gf_h > 0:
            for ei in range(len(coords_base)):
                ax, az = coords_base[ei]
                bx, bz = coords_base[(ei + 1) % len(coords_base)]
                ex, ez = bx - ax, bz - az
                elen = math.hypot(ex, ez)
                if elen < 0.25:
                    continue
                nx, nz = ez / elen, -ex / elen
                mid = np.array([(ax + bx) * 0.5, (az + bz) * 0.5])
                if poly_base.contains(Point(mid[0] + cx + nx * 0.35, mid[1] + cz + nz * 0.35)):
                    nx, nz = -nx, -nz
                occluded = any(oid != bid and op.contains(Point(mid[0] + cx + nx * 2.2, mid[1] + cz + nz * 2.2)) for oid, op in raw_polys.items())
                near_sock = any(sb == bid and np.linalg.norm(mid - sp) < max(4.0, elen * 0.65) for sb, sp in sock_pts)
                is_street = near_sock or (not occluded)
                p0 = np.array([ax, 0.0, az], dtype=np.float32)
                p1 = np.array([bx, 0.0, bz], dtype=np.float32)
                build_ground_comp(mb, g_comp, p0, p1, y0, gf_h, np.array([nx, 0.0, nz], dtype=np.float32), (p1 - p0) / elen, g_rgb, bid, ei, is_street, lod)

        # Stacked vertical tiers!
        uy_start = y0 + gf_h
        uy_span = shaft_y1 - uy_start
        prev_poly_local = Polygon(coords_base)
        top_poly_local = prev_poly_local

        for ti, tier in enumerate(spec["tiers"]):
            tz0 = uy_start + uy_span * tier["z"][0]
            tz1 = uy_start + uy_span * tier["z"][1]
            if tz1 - tz0 < 0.35:
                continue
            inset = float(tier.get("inset_m", 0.0))
            if inset > 0.01:
                buf = Polygon(coords_base).buffer(-inset, join_style=2)
                if buf.geom_type == "MultiPolygon":
                    buf = max(buf.geoms, key=lambda g: g.area)
                if buf.is_empty or buf.area < 8.0:
                    cur_poly_local = Polygon(coords_base)
                else:
                    cur_poly_local = orient(buf, sign=1.0)
            else:
                cur_poly_local = Polygon(coords_base)

            # Watertight horizontal terrace cap whenever tier polygon changes size (step-back OR cantilever!)
            if ti > 0 and cur_poly_local.area < prev_poly_local.area - 0.5:
                mb.add_terrace_ring("V4Roof", prev_poly_local, cur_poly_local, tz0, hex_to_rgb_lin("#94928c"))
            elif ti > 0 and prev_poly_local.area < cur_poly_local.area - 0.5:
                # Underside soffit of cantilever over recessed lower floor!
                diff = cur_poly_local.difference(prev_poly_local)
                geoms = list(diff.geoms) if hasattr(diff, "geoms") else [diff]
                for g in geoms:
                    if g.geom_type == "Polygon" and g.area > 0.05:
                        mb.add_polygon_cap("V4Wall", list(g.exterior.coords)[:-1], tz0, hex_to_rgb_lin("#7a7874"), up=False)
            elif ti == 0 and gf_h > 0 and cur_poly_local.area < prev_poly_local.area - 0.5:
                mb.add_terrace_ring("V4Roof", prev_poly_local, cur_poly_local, tz0, hex_to_rgb_lin("#94928c"))

            t_coords = list(cur_poly_local.exterior.coords)[:-1]
            # Check world-space polygon for containment test
            cur_poly_world = Polygon([(px + cx, pz + cz) for px, pz in t_coords])
            sides_ov = tier.get("sides", {})
            for ei in range(len(t_coords)):
                ax, az = t_coords[ei]
                bx, bz = t_coords[(ei + 1) % len(t_coords)]
                ex, ez = bx - ax, bz - az
                elen = math.hypot(ex, ez)
                if elen < 0.25:
                    continue
                nx, nz = ez / elen, -ex / elen
                mid = np.array([(ax + bx) * 0.5, (az + bz) * 0.5])
                if cur_poly_world.contains(Point(mid[0] + cx + nx * 0.35, mid[1] + cz + nz * 0.35)):
                    nx, nz = -nx, -nz
                occluded = any(oid != bid and op.contains(Point(mid[0] + cx + nx * 2.2, mid[1] + cz + nz * 2.2)) for oid, op in raw_polys.items())
                near_sock = any(sb == bid and np.linalg.norm(mid - sp) < max(4.0, elen * 0.65) for sb, sp in sock_pts)
                is_street = near_sock or (not occluded)
                cdir = cardinal_dir(nx, nz)
                ov = sides_ov.get(cdir, {})
                asm = ov.get("asm", tier["asm"])
                w_rgb = hex_to_rgb_lin(ov.get("wall", tier["wall"]))
                tr_rgb = hex_to_rgb_lin(ov.get("trim", tier["trim"]))
                ac_rgb = hex_to_rgb_lin(ov.get("accent", tier["accent"]))
                gl_rgb = hex_to_rgb_lin(ov.get("glass", tier["glass"]))
                ac_p = float(ov.get("ac", tier.get("ac", 0.45)))
                gr_p = float(ov.get("gr", tier.get("gr", 0.50)))
                p0 = np.array([ax, 0.0, az], dtype=np.float32)
                p1 = np.array([bx, 0.0, bz], dtype=np.float32)
                build_tier_wall(
                    mb, asm, p0, p1, tz0, tz1, np.array([nx, 0.0, nz], dtype=np.float32), (p1 - p0) / elen,
                    w_rgb, tr_rgb, ac_rgb, gl_rgb, float(tier["fh"]), float(tier["bw"]), ac_p, gr_p,
                    bid, ti, ei, is_street, lod
                )

            prev_poly_local = cur_poly_local
            top_poly_local = cur_poly_local

        # Roof cap on top tier
        top_coords = list(top_poly_local.exterior.coords)[:-1]
        mb.add_polygon_cap("V4Roof", top_coords, shaft_y1, roof_rgb, up=True)

        # Parapet coping + rooftop hut/water tank when no survey crown
        if shaft_y1 >= y1 - 0.01:
            ph = 0.85 if h < 40 else 1.05
            tr_top = hex_to_rgb_lin(spec["tiers"][-1]["trim"])
            wl_top = hex_to_rgb_lin(spec["tiers"][-1]["wall"])
            for ei in range(len(top_coords)):
                ax, az = top_coords[ei]
                bx, bz = top_coords[(ei + 1) % len(top_coords)]
                elen = math.hypot(bx - ax, bz - az)
                if elen < 0.25:
                    continue
                nx, nz = (bz - az) / elen, -(bx - ax) / elen
                mid = np.array([(ax + bx) * 0.5, (az + bz) * 0.5])
                if Polygon([(px + cx, pz + cz) for px, pz in top_coords]).contains(Point(mid[0] + cx + nx * 0.3, mid[1] + cz + nz * 0.3)):
                    nx, nz = -nx, -nz
                p0 = np.array([ax, 0.0, az], dtype=np.float32)
                p1 = np.array([bx, 0.0, bz], dtype=np.float32)
                u_ax = (p1 - p0) / elen
                out_n = np.array([nx, 0.0, nz], dtype=np.float32)
                if lod == 0:
                    mb.add_box("V4Wall", p0, u_ax, out_n, Y_AXIS, 0.0, elen, shaft_y1, shaft_y1 + ph, -0.24, 0.18, wl_top)
                    mb.add_box("V4Trim", p0, u_axis := u_ax, out_n, Y_AXIS, -0.02, elen + 0.02, shaft_y1 + ph, shaft_y1 + ph + 0.14, -0.28, 0.24, tr_top)
                else:
                    mb.add_front_strip("V4Wall", p0, u_ax, out_n, Y_AXIS, 0.0, elen, shaft_y1, shaft_y1 + ph, 0.02, wl_top)

            if top_poly_local.area >= 80 and h >= 14.0:
                c = top_poly_local.centroid
                w_b, d_b, h_b = min(4.8, max(2.0, math.sqrt(top_poly_local.area) * 0.22)), min(3.8, max(1.8, math.sqrt(top_poly_local.area) * 0.17)), (2.6 if h < 40 else 3.4)
                bo = np.array([c.x - w_b * 0.5, 0.0, c.y - d_b * 0.5], dtype=np.float32)
                mb.add_box("V4Roof", bo, [1, 0, 0], [0, 0, 1], [0, 1, 0], 0.0, w_b, shaft_y1, shaft_y1 + h_b, 0.0, d_b, hex_to_rgb_lin("#9f9d95"))
                if lod == 0:
                    mb.add_cylinder_y("V4Trim", c.x + w_b * 0.65, c.y, shaft_y1, shaft_y1 + 2.2, 0.85, 10, hex_to_rgb_lin("#7d858c"))
                elif lod == 1:
                    mb.add_cylinder_y("V4Trim", c.x + w_b * 0.65, c.y, shaft_y1, shaft_y1 + 2.2, 0.85, 6, hex_to_rgb_lin("#7d858c"))

        after_t = mb.stats()["tris"]
        per_bldg.append({
            "id": bid, "height_m": round(h, 1), "n_tiers": len(spec["tiers"]),
            "assemblies": [t["asm"] for t in spec["tiers"]],
            "ground_comp": g_comp, "keep_crown": shaft_y1 < y1, "crown_tris": crown_tris,
            "IoU": round(iou, 4), "raw_tris": b["tris"], "tris": after_t - before_t + crown_tris,
        })

    glb_name = f"{BLOCK}_v4_lod{lod}.glb"
    glb_path = out_dir / glb_name
    mb.export_glb(glb_path, f"{BLOCK}_v4_lod{lod}")
    stats = mb.stats()
    stats["lod"] = lod
    stats["glb"] = glb_name
    stats["glb_bytes"] = glb_path.stat().st_size
    stats["est_quantized_bytes"] = int(stats["verts"] * 12 + stats["tris"] * 6)  # 16-bit col/idx/nrm estimate
    stats["build_sec"] = round(time.time() - t0, 2)
    stats["mean_iou"] = round(sum(x["IoU"] for x in per_bldg) / len(per_bldg), 4)
    stats["min_iou"] = round(min(x["IoU"] for x in per_bldg), 4)
    stats["buildings"] = per_bldg
    print(f"LOD{lod}: {glb_path.name} | {stats['glb_bytes']/1024:,.1f} KB | verts={stats['verts']:,} | tris={stats['tris']:,} | {stats['build_sec']}s | IoU={stats['mean_iou']:.4f}")
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--all-lods", action="store_true")
    ap.add_argument("--lod", type=int, default=0)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    lods = [0, 1, 2] if args.all_lods else [args.lod]
    all_stats = {}
    for l in lods:
        all_stats[f"lod{l}"] = build_lod(l, args.out_dir)

    if len(lods) == 3:
        t0 = all_stats["lod0"]["tris"]
        t1 = all_stats["lod1"]["tris"]
        t2 = all_stats["lod2"]["tris"]
        print(f"\nCompression ratios vs LOD0 ({t0:,} tris):")
        print(f"  LOD1: {t1:,} tris ({100*t1/t0:.1f}% of LOD0, -{100*(1-t1/t0):.1f}%)")
        print(f"  LOD2: {t2:,} tris ({100*t2/t0:.1f}% of LOD0, -{100*(1-t2/t0):.1f}%)")
        # City-wide 178-block projection (chase camera: 6 near + 22 mid + 150 far)
        all_lod0 = 178 * t0
        mixed = 6 * t0 + 22 * t1 + 150 * t2
        all_stats["city_projection_178_blocks"] = {
            "all_lod0_tris": all_lod0,
            "ring_lod_mix_tris": mixed,
            "ring_assumption": "6 blocks 0-140m (LOD0) + 22 blocks 140-360m (LOD1) + 150 blocks 360m+ (LOD2)",
            "savings_pct": round(100.0 * (1.0 - mixed / all_lod0), 1),
        }
        print(f"  178-block projection: all LOD0 = {all_lod0/1e6:.1f}M tris | 3-LOD rings = {mixed/1e6:.2f}M tris (-{all_stats['city_projection_178_blocks']['savings_pct']}%)")

    (args.out_dir / "v4_metrics.json").write_text(json.dumps(all_stats, indent=2))


if __name__ == "__main__":
    main()
