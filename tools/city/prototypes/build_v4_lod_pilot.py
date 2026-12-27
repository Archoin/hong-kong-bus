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
import io
import json
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Point, Polygon, shape
from shapely.geometry.polygon import orient
from shapely.ops import triangulate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from landsd_to_blender import read_arrays  # noqa: E402

BLOCK = "block_-7_-3"
Y_AXIS = np.array([0.0, 1.0, 0.0], dtype=np.float32)

# Multi-aspect 2x2 atlas UV rects (in glTF top-down coords, 4 px bleed guard per 1024 tile on 2048 sheet)
_P = 4.0 / 2048.0
TODO_UV_RECTS = {
    "square":    (0.0 + _P, 0.0 + _P, 0.5 - _P, 0.5 - _P),
    "landscape": (0.5 + _P, 0.0 + _P, 1.0 - _P, 0.5 - _P),
    "wide":      (0.0 + _P, 0.5 + _P, 0.5 - _P, 1.0 - _P),
    "portrait":  (0.5 + _P, 0.5 + _P, 1.0 - _P, 1.0 - _P),
}


def pick_todo_tile(aspect: float) -> tuple[str, tuple[float, float, float, float]]:
    if aspect < 0.72:
        return "portrait", TODO_UV_RECTS["portrait"]
    if aspect <= 1.45:
        return "square", TODO_UV_RECTS["square"]
    if aspect <= 2.85:
        return "landscape", TODO_UV_RECTS["landscape"]
    return "wide", TODO_UV_RECTS["wide"]


def _load_bold_font(size: int):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_centered_lines(draw: ImageDraw.ImageDraw, w: int, h: int, lines: list[str], color, max_h_frac=0.68, max_w_frac=0.84):
    # Binary-pick crisp font size that comfortably fills tile without clipping
    size = max(24, int(min(h * 0.42, w * 0.24)))
    while size > 18:
        f = _load_bold_font(size)
        boxes = [draw.textbbox((0, 0), ln, font=f) for ln in lines]
        max_lw = max(b[2] - b[0] for b in boxes)
        line_hs = [b[3] - b[1] for b in boxes]
        gap = int(size * 0.22)
        tot_h = sum(line_hs) + gap * (len(lines) - 1)
        if max_lw <= w * max_w_frac and tot_h <= h * max_h_frac:
            break
        size = int(size * 0.90)
    f = _load_bold_font(size)
    boxes = [draw.textbbox((0, 0), ln, font=f) for ln in lines]
    line_hs = [b[3] - b[1] for b in boxes]
    gap = int(size * 0.22)
    tot_h = sum(line_hs) + gap * (len(lines) - 1)
    y = (h - tot_h) // 2
    for ln, b, lh in zip(lines, boxes, line_hs):
        lw = b[2] - b[0]
        x = (w - lw) // 2 - b[0]
        draw.text((x, y - b[1]), ln, fill=color, font=f)
        y += lh + gap


def _make_atlas_png(kind: str, emissive_only: bool = False) -> bytes:
    """Build a 2048x2048 multi-aspect placeholder atlas with crisp non-stretched text."""
    sheet = Image.new("RGB", (2048, 2048), (12, 16, 24) if kind == "led" else (242, 231, 203))
    configs = [
        ("square",    (0, 0),       (1024, 1024), ["to do", "LED screen"] if kind == "led" else ["to do", "static ads"]),
        ("landscape", (1024, 0),    (2048, 1024), ["to do", "LED screen"] if kind == "led" else ["to do", "static ads"]),
        ("wide",      (0, 1024),    (4096, 1024), ["to do LED screen"] if kind == "led" else ["to do static ads"]),
        ("portrait",  (1024, 1024), (1024, 2048), ["to do", "LED", "screen"] if kind == "led" else ["to do", "static", "ads"]),
    ]
    for mode, (ox, oy), (cw, ch), lines in configs:
        if kind == "led":
            bg = (6, 10, 16) if emissive_only else (16, 22, 32)
            tile = Image.new("RGB", (cw, ch), bg)
            dr = ImageDraw.Draw(tile)
            if not emissive_only:
                # Subtle modular LED cabinet grid pattern (distinguishes LED matrix from printed vinyl)
                step_x = max(64, cw // 16)
                step_y = max(64, ch // 10)
                for gx in range(0, cw, step_x):
                    dr.line([(gx, 0), (gx, ch)], fill=(28, 39, 56), width=3)
                for gy in range(0, ch, step_y):
                    dr.line([(0, gy), (cw, gy)], fill=(28, 39, 56), width=3)
            pad = max(24, min(cw, ch) // 26)
            bw = max(10, min(cw, ch) // 70)
            dr.rectangle([pad, pad, cw - pad, ch - pad], outline=(56, 217, 245), width=bw)
            _draw_centered_lines(dr, cw, ch, lines, (238, 252, 255) if not emissive_only else (165, 244, 255),
                                 max_h_frac=0.66, max_w_frac=0.86 if mode == "wide" else 0.80)
        else:
            tile = Image.new("RGB", (cw, ch), (242, 231, 203))
            dr = ImageDraw.Draw(tile)
            pad = max(24, min(cw, ch) // 26)
            bw = max(14, min(cw, ch) // 55)
            dr.rectangle([0, 0, cw - 1, ch - 1], outline=(165, 130, 56), width=max(8, bw // 2))
            dr.rectangle([pad, pad, cw - pad, ch - pad], outline=(212, 154, 36), width=bw)
            # Subtle corner crosshairs evoking a print billboard layout proof
            dr.rectangle([pad + bw + 12, pad + bw + 12, cw - pad - bw - 12, ch - pad - bw - 12],
                         outline=(198, 178, 134), width=max(3, bw // 4))
            _draw_centered_lines(dr, cw, ch, lines, (24, 28, 34),
                                 max_h_frac=0.66, max_w_frac=0.86 if mode == "wide" else 0.80)
        if tile.size != (1024, 1024):
            tile = tile.resize((1024, 1024), Image.Resampling.LANCZOS)
        sheet.paste(tile, (ox, oy))
    buf = io.BytesIO()
    sheet.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


_TODO_ATLAS_CACHE: dict[str, dict] | None = None


def generate_todo_atlases() -> dict[str, dict]:
    global _TODO_ATLAS_CACHE
    if _TODO_ATLAS_CACHE is None:
        _TODO_ATLAS_CACHE = {
            "V4TodoLED": {
                "png": _make_atlas_png("led", emissive_only=False),
                "emissive_png": _make_atlas_png("led", emissive_only=True),
                "emissive_factor": [0.90, 0.96, 1.0],
                "roughness": 0.28,
                "metallic": 0.15,
            },
            "V4TodoStaticAd": {
                "png": _make_atlas_png("static", emissive_only=False),
                "emissive_png": None,
                "emissive_factor": None,
                "roughness": 0.72,
                "metallic": 0.02,
            },
        }
    return _TODO_ATLAS_CACHE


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
    def __init__(self, mat_names: list[str], tex_mats: dict[str, dict] | None = None):
        self.mat_names = list(mat_names)
        self.tex_mats = tex_mats or {}
        for tm in self.tex_mats:
            if tm not in self.mat_names:
                self.mat_names.append(tm)
        self.mat_idx = {n: i for i, n in enumerate(self.mat_names)}
        self.prims = {
            n: {"pos": [], "nrm": [], "col": [], "uv": [], "idx": []}
            for n in self.mat_names
        }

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

    def add_textured_quad(self, mat: str, bl, br, tr, tl, uv_rect: tuple[float, float, float, float], normal):
        """Add an upright, outward-facing textured quad (NEVER mirrors text!).

        uv_rect = (u_min, v_min, u_max, v_max) in glTF top-down image coords.
        Maps bl->(u_min, v_max), br->(u_max, v_max), tr->(u_max, v_min), tl->(u_min, v_min).
        """
        bl, br, tr, tl = (np.asarray(p, dtype=np.float32) for p in (bl, br, tr, tl))
        n = np.asarray(normal, dtype=np.float32)
        nl = float(np.linalg.norm(n))
        if nl < 1e-7:
            return
        n = n / nl
        cn = np.cross(br - bl, tr - bl)
        assert float(np.dot(cn, n)) > 0.0, f"Textured quad winding flipped (dot={np.dot(cn, n):.4f}) — check right_vec = cross(Y_AXIS, out_n)"
        u_min, v_min, u_max, v_max = uv_rect
        pr = self.prims[mat]
        base = len(pr["pos"])
        uvs = [(u_min, v_max), (u_max, v_max), (u_max, v_min), (u_min, v_min)]
        for p, uv in zip((bl, br, tr, tl), uvs):
            pr["pos"].append(p)
            pr["nrm"].append(n)
            pr["uv"].append(uv)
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
        bvs, accs, prims, images, textures = [], [], [], [], []

        def push(arr: np.ndarray, target: int) -> int:
            while len(buf) % 4 != 0:
                buf.append(0)
            off = len(buf)
            raw = arr.tobytes()
            buf.extend(raw)
            bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
            return len(bvs) - 1

        def push_png(png_bytes: bytes) -> int:
            while len(buf) % 4 != 0:
                buf.append(0)
            off = len(buf)
            buf.extend(png_bytes)
            bv_idx = len(bvs)
            bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(png_bytes)})
            img_idx = len(images)
            images.append({"bufferView": bv_idx, "mimeType": "image/png"})
            tex_idx = len(textures)
            textures.append({"sampler": 0, "source": img_idx})
            return tex_idx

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
        materials = []
        for m in self.mat_names:
            if m in self.tex_mats:
                tm = self.tex_mats[m]
                if not self.prims[m]["idx"]:
                    materials.append({"name": m, "pbrMetallicRoughness": {"roughnessFactor": tm["roughness"], "metallicFactor": tm["metallic"]}})
                    continue
                base_tex = push_png(tm["png"])
                mat_d = {
                    "name": m,
                    "pbrMetallicRoughness": {
                        "baseColorTexture": {"index": base_tex},
                        "roughnessFactor": tm["roughness"],
                        "metallicFactor": tm["metallic"],
                    },
                }
                if tm.get("emissive_png"):
                    em_tex = push_png(tm["emissive_png"])
                    mat_d["emissiveTexture"] = {"index": em_tex}
                    mat_d["emissiveFactor"] = tm.get("emissive_factor", [1.0, 1.0, 1.0])
                materials.append(mat_d)
            else:
                materials.append({"name": m, "pbrMetallicRoughness": mat_props[m]})

        for m in self.mat_names:
            pr = self.prims[m]
            if not pr["idx"]:
                continue
            pos = np.asarray(pr["pos"], dtype=np.float32)
            nrm = np.asarray(pr["nrm"], dtype=np.float32)
            idx = np.asarray(pr["idx"], dtype=np.uint32)
            bp, bn, bi = push(pos, 34962), push(nrm, 34962), push(idx, 34963)
            ap = len(accs)
            accs.append({"bufferView": bp, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()})
            an = len(accs)
            accs.append({"bufferView": bn, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
            attrs = {"POSITION": ap, "NORMAL": an}
            if m in self.tex_mats:
                uv = np.asarray(pr["uv"], dtype=np.float32)
                bu = push(uv, 34962)
                au = len(accs)
                accs.append({"bufferView": bu, "componentType": 5126, "count": len(uv), "type": "VEC2"})
                attrs["TEXCOORD_0"] = au
            else:
                col = np.asarray(pr["col"], dtype=np.float32)
                bc = push(col, 34962)
                ac = len(accs)
                accs.append({"bufferView": bc, "componentType": 5126, "count": len(col), "type": "VEC4"})
                attrs["COLOR_0"] = ac
            ai = len(accs)
            accs.append({"bufferView": bi, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
            prims.append({"attributes": attrs, "indices": ai, "material": self.mat_idx[m]})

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
        if images:
            gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
            gltf["images"] = images
            gltf["textures"] = textures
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
    zmin = tris[:, :, 2].min(axis=1)
    zmax = tris[:, :, 2].max(axis=1)
    keep = (zmax > slice_local_z) & (zmin > slice_local_z - 12.0) & ((zmax - zmin) < 25.0)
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
# PARAMETERIZED LED SCREENS & STATIC AD PANELS (S-PANELS)
# Backed by HK Street View (SV-1/4/5/7/8/9, block_-7_-3) & LandsD textured 3D.
# Renders crisp upright 'to do LED screen' and 'to do static ads' textures!
# ---------------------------------------------------------------------------
class _MaskingMeshProxy:
    """Clips/skips projecting wall relief (hoods, AC units, balconies, ribs) behind mounted panels."""
    def __init__(self, mb: MeshBuilder, mask_rects: list[tuple[float, float, float, float]], margin: float = 0.14):
        self._mb = mb
        self._rects = [(u0 - margin, u1 + margin, y0 - margin, y1 + margin) for u0, u1, y0, y1 in mask_rects]

    def __getattr__(self, name):
        return getattr(self._mb, name)

    def _free_u_spans(self, u0: float, u1: float, y0: float, y1: float) -> list[tuple[float, float]]:
        spans = [(u0, u1)]
        for mu0, mu1, my0, my1 in self._rects:
            if y1 <= my0 or y0 >= my1:
                continue
            nxt = []
            for a, b in spans:
                if b <= mu0 or a >= mu1:
                    nxt.append((a, b))
                else:
                    if a < mu0:
                        nxt.append((a, mu0))
                    if b > mu1:
                        nxt.append((mu1, b))
            spans = nxt
            if not spans:
                break
        return [(a, b) for a, b in spans if b - a > 0.08]

    def add_box(self, mat, o, u, v, y, u0, u1, y0, y1, d0, d1, rgb, skip_back=True):
        if mat == "V4Wall" and d1 <= 0.05:
            return self._mb.add_box(mat, o, u, v, y, u0, u1, y0, y1, d0, d1, rgb, skip_back)
        for a, b in self._free_u_spans(u0, u1, y0, y1):
            self._mb.add_box(mat, o, u, v, y, a, b, y0, y1, d0, d1, rgb, skip_back)

    def add_front_strip(self, mat, o, u, v, y, u0, u1, y0, y1, d, rgb):
        for a, b in self._free_u_spans(u0, u1, y0, y1):
            self._mb.add_front_strip(mat, o, u, v, y, a, b, y0, y1, d, rgb)

    def add_ac_unit(self, o, u, v, y, u0, y0, d_wall, w=0.60, h=0.40, d=0.34, bracket=True, lod=0):
        if not self._free_u_spans(u0, u0 + w, y0 - 0.16, y0 + h):
            return
        self._mb.add_ac_unit(o, u, v, y, u0, y0, d_wall, w=w, h=h, d=d, bracket=bracket, lod=lod)

    def add_diag_bar(self, mat, o, u, v, y, u0, y0, u1, y1, d, half_w, rgb):
        if not self._free_u_spans(min(u0, u1), max(u0, u1), min(y0, y1), max(y0, y1)):
            return
        self._mb.add_diag_bar(mat, o, u, v, y, u0, y0, u1, y1, d, half_w, rgb)


def _out_right_vec(out_n) -> np.ndarray:
    """Viewer's right-hand axis when standing outside facing the wall along -out_n."""
    n = np.asarray(out_n, dtype=np.float32)
    n = n / float(np.linalg.norm(n))
    r = np.cross(Y_AXIS, n)
    return r / float(np.linalg.norm(r))


def _add_panel_face_quad(mb: MeshBuilder, mat: str, center, out_n, w: float, h: float):
    """Mount upright, non-mirrored textured face quad with auto-split for ultra-wide banners."""
    n = np.asarray(out_n, dtype=np.float32)
    n = n / float(np.linalg.norm(n))
    right = _out_right_vec(n)
    aspect = w / max(h, 1e-3)
    if aspect > 5.6:
        n_rep = max(2, int(round(aspect / 3.4)))
        sub_w = w / n_rep
        _, uvr = pick_todo_tile(sub_w / max(h, 1e-3))
        for si in range(n_rep):
            off_u = -0.5 * w + (si + 0.5) * sub_w
            sc = center + right * off_u
            hw = sub_w * 0.496
            bl = sc - right * hw - Y_AXIS * (h * 0.5)
            br = sc + right * hw - Y_AXIS * (h * 0.5)
            tr = sc + right * hw + Y_AXIS * (h * 0.5)
            tl = sc - right * hw + Y_AXIS * (h * 0.5)
            mb.add_textured_quad(mat, bl, br, tr, tl, uvr, n)
        return
    _, uvr = pick_todo_tile(aspect)
    bl = center - right * (w * 0.5) - Y_AXIS * (h * 0.5)
    br = center + right * (w * 0.5) - Y_AXIS * (h * 0.5)
    tr = center + right * (w * 0.5) + Y_AXIS * (h * 0.5)
    tl = center - right * (w * 0.5) + Y_AXIS * (h * 0.5)
    mb.add_textured_quad(mat, bl, br, tr, tl, uvr, n)


def _add_rooftop_truss(mb: MeshBuilder, o, u_axis, out_n, u0, u1, y_roof, y_panel0, y_panel1, depth_m, frame_rgb, lod):
    if lod >= 2:
        return
    n_cols = max(2, int(round((u1 - u0) / 3.6)) + 1)
    d_back = -max(0.85, depth_m * 1.4)
    for ci in range(n_cols):
        cu = u0 + (u1 - u0) * ci / (n_cols - 1)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, cu - 0.10, cu + 0.10, y_roof, y_panel1, 0.0, 0.22, frame_rgb, skip_back=False)
        if lod == 0:
            # Rear angled support leg anchored back on the roof slab
            p0 = o + u_axis * cu + Y_AXIS * y_panel1 - out_n * 0.05
            p1 = o + u_axis * cu + Y_AXIS * y_roof + out_n * d_back
            side_n = u_axis
            mid_v = p1 - p0
            if np.linalg.norm(mid_v) > 0.2:
                mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, cu - 0.07, cu + 0.07, y_roof, y_roof + 0.18, d_back - 0.08, 0.22, frame_rgb, skip_back=False)
                # Diagonal strut quad pair
                t = 0.06
                mb.add_quad("V4Frame", p0 + side_n * t, p0 - side_n * t, p1 - side_n * t, p1 + side_n * t, frame_rgb)
                mb.add_quad("V4Frame", p0 - side_n * t, p0 + side_n * t, p1 + side_n * t, p1 - side_n * t, frame_rgb)
    if lod == 0:
        for ry in (y_panel0, 0.5 * (y_panel0 + y_panel1), y_panel1 - 0.18):
            mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, ry, ry + 0.14, -0.18, 0.02, frame_rgb, skip_back=False)


def build_led_screen_face(
    mb: MeshBuilder, spec: dict, o, u_axis, out_n, u0: float, u1: float, y0: float, y1: float,
    lod: int, y_roof: float | None = None,
):
    """Build a flat/ribbon/column/rooftop exterior LED screen displaying 'to do LED screen'."""
    depth_m = float(spec.get("depth_m", 0.56))
    bezel_m = float(spec.get("bezel_m", 0.12))
    frame_rgb = hex_to_rgb_lin(spec.get("frame_color", "#141820"))
    louver_rgb = hex_to_rgb_lin("#262d38")
    housing = spec.get("housing", "vented_cabinet")
    mount = spec.get("mount", "wall_flat")
    w = u1 - u0
    h = y1 - y0
    if w < 0.8 or h < 0.6:
        return
    u_mid = 0.5 * (u0 + u1)
    y_mid = 0.5 * (y0 + y1)
    face_center = o + u_axis * u_mid + Y_AXIS * y_mid + out_n * (depth_m + 0.012 if lod < 2 else max(0.18, depth_m * 0.55))

    if lod >= 2:
        _add_panel_face_quad(mb, "V4TodoLED", face_center, out_n, w, h)
        return

    # Optional rooftop steel truss behind the cabinet
    if mount == "rooftop_frame" and y_roof is not None:
        _add_rooftop_truss(mb, o, u_axis, out_n, u0 + 0.2, u1 - 0.2, y_roof, y0, y1, depth_m, frame_rgb, lod)

    # Solid dark matte LED cabinet backing box
    mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y0, y1, 0.0, depth_m, frame_rgb, skip_back=(mount != "rooftop_frame"))

    if lod == 0:
        # Slim projecting 3D perimeter bezel strips proud by +0.04 m
        bz_d0, bz_d1 = depth_m, depth_m + 0.045
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y1 - bezel_m, y1, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y0, y0 + bezel_m, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u0 + bezel_m, y0 + bezel_m, y1 - bezel_m, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u1 - bezel_m, u1, y0 + bezel_m, y1 - bezel_m, bz_d0, bz_d1, frame_rgb)
        # Cooling louver fins on left/right cabinet cheeks (iconic real HK LED cue!)
        if housing == "vented_cabinet" and depth_m >= 0.34:
            n_lv = max(3, min(14, int(round(h / 0.65))))
            for li in range(n_lv):
                ly = y0 + bezel_m + (h - 2 * bezel_m) * (li + 0.5) / n_lv
                mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, u0 - 0.025, u0 + 0.01, ly - 0.03, ly + 0.03, 0.08, depth_m - 0.08, louver_rgb)
                mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, u1 - 0.01, u1 + 0.025, ly - 0.03, ly + 0.03, 0.08, depth_m - 0.08, louver_rgb)
        elif housing == "open_truss":
            n_br = max(2, int(round(w / 2.6)))
            for bi in range(n_br + 1):
                bu = u0 + w * bi / n_br
                mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, bu - 0.05, bu + 0.05, y0, y1, -0.06, 0.02, louver_rgb, skip_back=False)

    gw = max(0.3, w - (2.0 * bezel_m if lod == 0 else 0.08))
    gh = max(0.3, h - (2.0 * bezel_m if lod == 0 else 0.08))
    _add_panel_face_quad(mb, "V4TodoLED", face_center, out_n, gw, gh)


def build_curved_corner_led(
    mb: MeshBuilder, spec: dict, corner_pt: np.ndarray,
    dir_a: np.ndarray, n_a: np.ndarray, len_a: float,
    dir_b: np.ndarray, n_b: np.ndarray, len_b: float,
    y0: float, y1: float, lod: int,
):
    """Build a seamless curved wrap-around 3D corner LED display (e.g. Entertainment Bldg / Hing Wai Bldg).

    dir_a / dir_b point AWAY from corner_pt along the two adjacent facade edges.
    """
    radius = float(spec.get("curve_radius_m", 4.2))
    depth_m = float(spec.get("depth_m", 0.65))
    bezel_m = float(spec.get("bezel_m", 0.08))
    frame_rgb = hex_to_rgb_lin(spec.get("frame_color", "#141820"))
    louver_rgb = hex_to_rgb_lin("#262d38")
    segs = max(6, int(spec.get("curve_segs", 10))) if lod == 0 else (5 if lod == 1 else 4)
    h = y1 - y0

    # Offset corner inward so the convex circular arc bridges cleanly across the facade corner
    p_a_tan = corner_pt + dir_a * radius
    p_b_tan = corner_pt + dir_b * radius
    # Approximate circle center via bisector intersection of inward normals
    in_a = -n_a
    in_b = -n_b
    A = np.array([[in_a[0], -in_b[0]], [in_a[2], -in_b[2]]], dtype=np.float64)
    rhs = np.array([p_b_tan[0] - p_a_tan[0], p_b_tan[2] - p_a_tan[2]], dtype=np.float64)
    det = float(np.linalg.det(A))
    if abs(det) > 1e-3:
        ta, tb = np.linalg.solve(A, rhs)
        arc_c = p_a_tan + in_a * float(ta)
    else:
        arc_c = corner_pt + (in_a + in_b) * (radius * 0.5)

    # Outer front radius (from arc_c to tangent points) + depth_m projection
    v_a = p_a_tan - arc_c; v_a[1] = 0.0
    v_b = p_b_tan - arc_c; v_b[1] = 0.0
    r_base = max(radius, 0.5 * (float(np.linalg.norm(v_a)) + float(np.linalg.norm(v_b))))
    dist_corner = float(np.linalg.norm(np.array([corner_pt[0] - arc_c[0], 0.0, corner_pt[2] - arc_c[2]])))
    overshoot = max(0.0, dist_corner - r_base)
    eff_depth = max(depth_m, overshoot + 0.18) if lod < 2 else max(0.28, depth_m * 0.55, overshoot + 0.16)
    ang_a = math.atan2(float(v_a[2]), float(v_a[0]))
    ang_b = math.atan2(float(v_b[2]), float(v_b[0]))
    # Take the shortest angular sweep around the convex corner
    diff = (ang_b - ang_a + math.pi) % (2.0 * math.pi) - math.pi

    # Build polyline: straight wing A -> curved arc -> straight wing B
    pts_back = []
    nrms = []
    if len_a > radius + 0.3:
        pts_back.append(corner_pt + dir_a * len_a)
        nrms.append(n_a)
    for si in range(segs + 1):
        t = si / segs
        ang = ang_a + diff * t
        nrm = np.array([math.cos(ang), 0.0, math.sin(ang)], dtype=np.float32)
        p_arc = arc_c + nrm * r_base
        pts_back.append(p_arc)
        nrms.append(nrm)
    if len_b > radius + 0.3:
        pts_back.append(corner_pt + dir_b * len_b)
        nrms.append(n_b)

    # Ensure path runs LEFT-TO-RIGHT as seen from outside (anti-mirroring!)
    mid_idx = len(pts_back) // 2
    mid_right = _out_right_vec(nrms[mid_idx])
    if float(np.dot(pts_back[-1] - pts_back[0], mid_right)) < 0.0:
        pts_back.reverse()
        nrms.reverse()

    # Compute cumulative arc length along front face
    front_pts = [p + n * eff_depth for p, n in zip(pts_back, nrms)]
    cum = [0.0]
    for i in range(1, len(front_pts)):
        cum.append(cum[-1] + float(np.linalg.norm(front_pts[i] - front_pts[i - 1])))
    total_len = cum[-1]
    if total_len < 1.0:
        return

    # Choose optimal tile (landscape/wide) matching wrapped aspect ratio
    _, (u_min, v_min, u_max, v_max) = pick_todo_tile(total_len / max(h, 1e-3))
    gy0 = y0 + (bezel_m if lod == 0 else 0.04)
    gy1 = y1 - (bezel_m if lod == 0 else 0.04)

    for i in range(len(front_pts) - 1):
        pb0, pb1 = pts_back[i], pts_back[i + 1]
        pf0, pf1 = front_pts[i], front_pts[i + 1]
        seg_v = pf1 - pf0
        seg_len = float(np.linalg.norm(seg_v))
        if seg_len < 0.05:
            continue
        seg_n = np.cross(Y_AXIS, -seg_v)  # Wait: compute outward from average vertex normal
        sn_avg = nrms[i] + nrms[i + 1]
        sn_avg = sn_avg / max(float(np.linalg.norm(sn_avg)), 1e-5)
        if np.dot(seg_n, sn_avg) < 0:
            seg_n = -seg_n
        seg_n = seg_n / max(float(np.linalg.norm(seg_n)), 1e-5)

        if lod < 2:
            # Dark LED cabinet top/bottom/back shell
            mb.add_quad("V4Frame", pf0 + Y_AXIS * y1, pf1 + Y_AXIS * y1, pb1 + Y_AXIS * y1, pb0 + Y_AXIS * y1, frame_rgb, Y_AXIS)
            mb.add_quad("V4Frame", pb0 + Y_AXIS * y0, pb1 + Y_AXIS * y0, pf1 + Y_AXIS * y0, pf0 + Y_AXIS * y0, frame_rgb, -Y_AXIS)
            mb.add_quad("V4Frame", pb1 + Y_AXIS * y0, pb0 + Y_AXIS * y0, pb0 + Y_AXIS * y1, pb1 + Y_AXIS * y1, frame_rgb, -seg_n)
            if lod == 0:
                # Top & bottom projecting slim bezel lip
                bz0 = pf0 + sn_avg * 0.035; bz1 = pf1 + sn_avg * 0.035
                mb.add_quad("V4Frame", bz0 + Y_AXIS * gy1, bz1 + Y_AXIS * gy1, bz1 + Y_AXIS * y1, bz0 + Y_AXIS * y1, frame_rgb, seg_n)
                mb.add_quad("V4Frame", bz0 + Y_AXIS * y0, bz1 + Y_AXIS * y0, bz1 + Y_AXIS * gy0, bz0 + Y_AXIS * gy0, frame_rgb, seg_n)
                if i == 0:
                    mb.add_quad("V4Frame", pb0 + Y_AXIS * y0, pf0 + Y_AXIS * y0, pf0 + Y_AXIS * y1, pb0 + Y_AXIS * y1, louver_rgb)
                if i == len(front_pts) - 2:
                    mb.add_quad("V4Frame", pf1 + Y_AXIS * y0, pb1 + Y_AXIS * y0, pb1 + Y_AXIS * y1, pf1 + Y_AXIS * y1, louver_rgb)

        # Continuous U wrap across the curved corner!
        su0 = u_min + (u_max - u_min) * (cum[i] / total_len)
        su1 = u_min + (u_max - u_min) * (cum[i + 1] / total_len)
        bl = pf0 + sn_avg * 0.015 + Y_AXIS * gy0
        br = pf1 + sn_avg * 0.015 + Y_AXIS * gy0
        tr = pf1 + sn_avg * 0.015 + Y_AXIS * gy1
        tl = pf0 + sn_avg * 0.015 + Y_AXIS * gy1
        mb.add_textured_quad("V4TodoLED", bl, br, tr, tl, (su0, v_min, su1, v_max), seg_n)


def build_static_ad_panel_face(
    mb: MeshBuilder, spec: dict, o, u_axis, out_n, u0: float, u1: float, y0: float, y1: float,
    lod: int, y_roof: float | None = None,
):
    """Build a parameterized static ad panel (S-panel) displaying 'to do static ads'."""
    depth_m = float(spec.get("depth_m", 0.28))
    bezel_m = float(spec.get("bezel_m", 0.10))
    frame_rgb = hex_to_rgb_lin(spec.get("frame_color", "#2c3036"))
    arm_rgb = hex_to_rgb_lin("#3b3f46")
    lamp_rgb = hex_to_rgb_lin("#eae8dc")
    lighting = spec.get("lighting", "unlit_wrap")
    spacing = float(spec.get("floodlight_spacing_m", 2.8))
    has_catwalk = bool(spec.get("has_catwalk", False))
    mount = spec.get("mount", "wall_flat")
    w = u1 - u0
    h = y1 - y0
    if w < 0.8 or h < 0.6:
        return
    u_mid = 0.5 * (u0 + u1)
    y_mid = 0.5 * (y0 + y1)
    face_center = o + u_axis * u_mid + Y_AXIS * y_mid + out_n * (depth_m + 0.012 if lod < 2 else max(0.14, depth_m * 0.60))

    if lod >= 2:
        _add_panel_face_quad(mb, "V4TodoStaticAd", face_center, out_n, w, h)
        return

    if mount == "rooftop_frame" and y_roof is not None:
        _add_rooftop_truss(mb, o, u_axis, out_n, u0 + 0.2, u1 - 0.2, y_roof, y0, y1, depth_m, frame_rgb, lod)

    # Outer steel billboard/lightbox cabinet
    mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y0, y1, 0.0, depth_m, frame_rgb, skip_back=(mount != "rooftop_frame"))

    if lod == 0:
        # Slim steel bezel trim projecting +0.03 m around the vinyl/flex face
        bz_d0, bz_d1 = depth_m, depth_m + 0.035
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y1 - bezel_m, y1, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u1, y0, y0 + bezel_m, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u0, u0 + bezel_m, y0 + bezel_m, y1 - bezel_m, bz_d0, bz_d1, frame_rgb)
        mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, u1 - bezel_m, u1, y0 + bezel_m, y1 - bezel_m, bz_d0, bz_d1, frame_rgb)

        # Projecting frontlit floodlight arms (distinguishes HK static vinyl billboards from LEDs!)
        if lighting in ("frontlit_top", "frontlit_top_bottom"):
            n_arms = max(2, int(round(w / spacing)))
            edges_y = [y1 - 0.05] if lighting == "frontlit_top" else [y1 - 0.05, y0 + 0.05]
            arm_proj = depth_m + 0.78
            for ay in edges_y:
                is_top = ay > y_mid
                for ai in range(n_arms):
                    au = u0 + w * (ai + 0.5) / n_arms
                    mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, au - 0.025, au + 0.025, ay - 0.025, ay + 0.025, depth_m, arm_proj, arm_rgb)
                    # Angled rectangular floodlight lamp head
                    hy0 = ay - 0.14 if is_top else ay + 0.02
                    hy1 = ay - 0.02 if is_top else ay + 0.14
                    mb.add_box("V4Frame", o, u_axis, out_n, Y_AXIS, au - 0.18, au + 0.18, hy0, hy1, arm_proj - 0.14, arm_proj + 0.06, frame_rgb)
                    mb.add_front_strip("V4Fascia", o, u_axis, out_n, Y_AXIS, au - 0.14, au + 0.14, hy0 + 0.02, hy1 - 0.02, arm_proj - 0.15, lamp_rgb)

        # Optional maintenance catwalk + slim guardrail below giant elevated billboards
        if has_catwalk:
            cw_d = depth_m + 0.58
            mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, u0 - 0.06, u1 + 0.06, y0 - 0.14, y0 - 0.04, 0.0, cw_d, arm_rgb)
            mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, u0 - 0.06, u1 + 0.06, y0 + 0.62, y0 + 0.67, cw_d - 0.04, cw_d, arm_rgb)
            n_posts = max(2, int(round(w / 2.6)) + 1)
            for pi in range(n_posts):
                pu = u0 + w * pi / (n_posts - 1)
                mb.add_box("V4Grille", o, u_axis, out_n, Y_AXIS, pu - 0.025, pu + 0.025, y0 - 0.04, y0 + 0.65, cw_d - 0.04, cw_d, arm_rgb)

    gw = max(0.3, w - (2.0 * bezel_m if lod == 0 else 0.06))
    gh = max(0.3, h - (2.0 * bezel_m if lod == 0 else 0.06))
    _add_panel_face_quad(mb, "V4TodoStaticAd", face_center, out_n, gw, gh)


def _find_edge_info(edges_info: list[dict], side_or_idx) -> dict | None:
    if isinstance(side_or_idx, (list, tuple)) and len(side_or_idx) == 2:
        tx, tz = float(side_or_idx[0]), float(side_or_idx[1])
        return min(
            edges_info,
            key=lambda e: (0.5 * (float(e["p0"][0]) + float(e["p1"][0])) - tx) ** 2
            + (0.5 * (float(e["p0"][2]) + float(e["p1"][2])) - tz) ** 2,
            default=None,
        )
    if isinstance(side_or_idx, int):
        for e in edges_info:
            if e["ei"] == side_or_idx:
                return e
        return None
    cands = [e for e in edges_info if e["cdir"] == side_or_idx and e["is_street"]]
    if not cands:
        cands = [e for e in edges_info if e["cdir"] == side_or_idx]
    if not cands:
        return None
    return max(cands, key=lambda e: e["elen"])


def _panel_y_range(pspec: dict, y0_bldg: float, h_total: float, y_roof: float) -> tuple[float, float]:
    if "y_abs" in pspec:
        return y0_bldg + float(pspec["y_abs"][0]), y0_bldg + float(pspec["y_abs"][1])
    if pspec.get("mount") == "rooftop_frame":
        rh = float(pspec.get("rooftop_h_m", 6.0))
        gap = float(pspec.get("rooftop_gap_m", 1.2))
        return y_roof + gap, y_roof + gap + rh
    f0, f1 = pspec.get("z_frac", [0.10, 0.30])
    return y0_bldg + h_total * float(f0), y0_bldg + h_total * float(f1)


def _panel_u_range(pspec: dict, elen: float) -> tuple[float, float]:
    if "u_frac" in pspec:
        u0 = elen * float(pspec["u_frac"][0])
        u1 = elen * float(pspec["u_frac"][1])
        return max(0.0, u0), min(elen, u1)
    uc = elen * float(pspec.get("u_center_frac", 0.5))
    hw = float(pspec.get("width_m", min(elen * 0.85, 10.0))) * 0.5
    return max(0.05, uc - hw), min(elen - 0.05, uc + hw)


def collect_edge_masks(spec: dict, edges_info: list[dict], y0_bldg: float, h_total: float, y_roof: float) -> dict[int, list[tuple]]:
    masks: dict[int, list[tuple]] = {}
    for key in ("led_screens", "static_ad_panels"):
        for ps in spec.get(key, []):
            if not ps.get("mask_behind_windows", True) or ps.get("mount") == "rooftop_frame":
                continue
            py0, py1 = _panel_y_range(ps, y0_bldg, h_total, y_roof)
            if ps.get("mount") in ("corner_L_wrap", "corner_curved"):
                slist = ps.get("edge_indices") or ps.get("sides", [])
                if len(slist) == 2:
                    ea = _find_edge_info(edges_info, slist[0])
                    eb = _find_edge_info(edges_info, slist[1])
                    if ea and eb:
                        wa = float(ps.get("wing_a_m", min(ea["elen"], 8.0)))
                        wb = float(ps.get("wing_b_m", min(eb["elen"], 8.0)))
                        # Determine which end of ea/eb is the shared corner vertex
                        if np.linalg.norm(ea["p1"] - eb["p0"]) < 1.5:
                            masks.setdefault(ea["ei"], []).append((ea["elen"] - wa, ea["elen"], py0, py1))
                            masks.setdefault(eb["ei"], []).append((0.0, wb, py0, py1))
                        elif np.linalg.norm(eb["p1"] - ea["p0"]) < 1.5:
                            masks.setdefault(eb["ei"], []).append((eb["elen"] - wb, eb["elen"], py0, py1))
                            masks.setdefault(ea["ei"], []).append((0.0, wa, py0, py1))
                        else:
                            masks.setdefault(ea["ei"], []).append((0.0, min(ea["elen"], wa), py0, py1))
                            masks.setdefault(eb["ei"], []).append((0.0, min(eb["elen"], wb), py0, py1))
            else:
                e = _find_edge_info(edges_info, ps.get("edge_idx", ps.get("side", "S")))
                if e:
                    u0, u1 = _panel_u_range(ps, e["elen"])
                    masks.setdefault(e["ei"], []).append((u0, u1, py0, py1))
    return masks


def place_building_panels(mb: MeshBuilder, spec: dict, edges_info: list[dict], y0_bldg: float, h_total: float, y_roof: float, lod: int):
    for key, is_led in (("led_screens", True), ("static_ad_panels", False)):
        for ps in spec.get(key, []):
            py0, py1 = _panel_y_range(ps, y0_bldg, h_total, y_roof)
            mount = ps.get("mount", "wall_flat")
            if mount in ("corner_L_wrap", "corner_curved"):
                slist = ps.get("edge_indices") or ps.get("sides", [])
                if len(slist) != 2:
                    continue
                ea = _find_edge_info(edges_info, slist[0])
                eb = _find_edge_info(edges_info, slist[1])
                if not ea or not eb:
                    continue
                if np.linalg.norm(ea["p1"] - eb["p0"]) < 1.5:
                    corner = 0.5 * (ea["p1"] + eb["p0"])
                    dir_a, dir_b = -ea["u_axis"], eb["u_axis"]
                    ea_u0, ea_u1 = max(0.0, ea["elen"] - float(ps.get("wing_a_m", ea["elen"]))), ea["elen"]
                    eb_u0, eb_u1 = 0.0, min(eb["elen"], float(ps.get("wing_b_m", eb["elen"])))
                elif np.linalg.norm(eb["p1"] - ea["p0"]) < 1.5:
                    corner = 0.5 * (eb["p1"] + ea["p0"])
                    dir_a, dir_b = ea["u_axis"], -eb["u_axis"]
                    ea_u0, ea_u1 = 0.0, min(ea["elen"], float(ps.get("wing_a_m", ea["elen"])))
                    eb_u0, eb_u1 = max(0.0, eb["elen"] - float(ps.get("wing_b_m", eb["elen"]))), eb["elen"]
                else:
                    corner = ea["p1"]
                    dir_a, dir_b = -ea["u_axis"], eb["u_axis"]
                    ea_u0, ea_u1 = max(0.0, ea["elen"] - float(ps.get("wing_a_m", ea["elen"]))), ea["elen"]
                    eb_u0, eb_u1 = 0.0, min(eb["elen"], float(ps.get("wing_b_m", eb["elen"])))

                wa = float(ps.get("wing_a_m", ea_u1 - ea_u0))
                wb = float(ps.get("wing_b_m", eb_u1 - eb_u0))
                if mount == "corner_curved" and is_led:
                    build_curved_corner_led(mb, ps, corner, dir_a, ea["out_n"], min(wa, ea["elen"]), dir_b, eb["out_n"], min(wb, eb["elen"]), py0, py1, lod)
                else:
                    # Mitered L-corner wrap: extend each leg by depth_m at the corner vertex to close the seam cleanly
                    dm = float(ps.get("depth_m", 0.52 if is_led else 0.22))
                    if is_led:
                        build_led_screen_face(mb, ps, ea["p0"], ea["u_axis"], ea["out_n"], ea_u0, ea_u1, py0, py1, lod, y_roof=y_roof)
                        build_led_screen_face(mb, ps, eb["p0"], eb["u_axis"], eb["out_n"], eb_u0, eb_u1, py0, py1, lod, y_roof=y_roof)
                    else:
                        build_static_ad_panel_face(mb, ps, ea["p0"], ea["u_axis"], ea["out_n"], ea_u0, ea_u1, py0, py1, lod, y_roof=y_roof)
                        build_static_ad_panel_face(mb, ps, eb["p0"], eb["u_axis"], eb["out_n"], eb_u0, eb_u1, py0, py1, lod, y_roof=y_roof)
                    if lod < 2:
                        c_rgb = hex_to_rgb_lin(ps.get("frame_color", "#141820" if is_led else "#2c3036"))
                        cp = corner + ea["out_n"] * (dm * 0.5) + eb["out_n"] * (dm * 0.5)
                        mb.add_box("V4Frame", cp, ea["out_n"], eb["out_n"], Y_AXIS, -dm * 0.52, dm * 0.52, py0, py1, -dm * 0.52, dm * 0.52, c_rgb, skip_back=False)
            else:
                e = _find_edge_info(edges_info, ps.get("edge_idx", ps.get("side", "S")))
                if not e:
                    continue
                u0, u1 = _panel_u_range(ps, e["elen"])
                if is_led:
                    build_led_screen_face(mb, ps, e["p0"], e["u_axis"], e["out_n"], u0, u1, py0, py1, lod, y_roof=y_roof)
                else:
                    build_static_ad_panel_face(mb, ps, e["p0"], e["u_axis"], e["out_n"], u0, u1, py0, py1, lod, y_roof=y_roof)


# ---------------------------------------------------------------------------
# REFERENCE-BACKED STACKED SPECS FOR block_-7_-3, block_22_7, entertainment_hero
# Verified against LandsD 4-side textured models + host-verified Street View!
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
    #    Verified static L-corner wrap banner ("ORDER PICKUP / FRESH LANE 1F") in ref_sv_wilmer_ne_up.png (Feb 2024) & ref_sv_west_wilmer.png (Nov 2025).
    "B329841657001063C0": {
        "ground": ("commercial_lobby", 4.4, "#5c4d42"),
        "keep_crown_m": 4.8,
        "tiers": [
            {"z": [0.00, 0.09], "asm": "mezzanine_commercial_band", "wall": "#c4b29c", "trim": "#d8cab6", "accent": "#766a5c", "glass": "#1d282e", "fh": 3.6, "bw": 3.6},
            {"z": [0.09, 0.89], "inset_m": 0.45, "asm": "commercial_wide_ribbon", "wall": "#c9baa6", "trim": "#dcd0be", "accent": "#5b6466", "glass": "#2c6d68", "fh": 3.35, "bw": 3.2,
             "sides": {"N": {"asm": "paired_eyebrow_sill", "wall": "#c5c3be", "ac": 0.35}}},
            {"z": [0.89, 1.00], "asm": "penthouse_colonnade", "wall": "#c9baa6", "trim": "#dfd5c6", "accent": "#7c6e5c", "glass": "#2a393c", "fh": 3.6, "bw": 3.4},
        ],
        "static_ad_panels": [
            {
                "id": "lucky_comm_1f_lwrap",
                "subtype": "podium_wrap_banner",
                "mount": "corner_L_wrap",
                "sides": ["S", "W"],
                "wing_a_m": 19.6,
                "wing_b_m": 18.8,
                "y_abs": [5.0, 10.6],
                "depth_m": 0.14,
                "bezel_m": 0.08,
                "frame_color": "#2f4a3c",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "ref_sv_wilmer_ne_up.png (Feb 2024), ref_sv_west_wilmer.png (Nov 2025)",
            }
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

# ---------------------------------------------------------------------------
# block_22_7 (Wan Chai Gloucester Rd — 10 buildings, sheet 11-SW-14B)
# Verified against ref_landsd_block_22_7.png + SV-7, SV-8, SV-9 (Jan 2024).
# STRICT EVIDENCE RULE: 0 confirmed exterior LED screens on block_22_7
# (SV-8 proved Everbright Centre's sunlit red/gold panel is static vinyl with
# fabric ripples, NOT an LED wall!). 5 confirmed static ad panels mounted.
# ---------------------------------------------------------------------------
SPECS_BLOCK_22_7 = {
    # West corner dark-blue glass tower (68.7 m, m13=18.18)
    "B358581557101063C0": {
        "ground": ("commercial_lobby", 0.0, "#243038"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "curtain_transom_grid", "wall": "#1d2c36", "trim": "#3d4e5a", "accent": "#283945", "glass": "#1a3b48", "fh": 3.4, "bw": 2.2,
             "sides": {"W": {"asm": "recessed_utility_stack", "wall": "#8e9194"}}},
        ],
    },
    # M&S Food 3F podium (17.2 m, m13=3.16) — N: FAMITEL LIVING billboard (SV-9 Jan 2024); E: LandsD framed billboard
    "B358651556102063C0": {
        "ground": ("commercial_lobby", 4.6, "#22252a"),
        "tiers": [
            {"z": [0.00, 0.25], "asm": "mezzanine_commercial_band", "wall": "#2c3238", "trim": "#9ea4aa", "accent": "#1e2228", "glass": "#18242a", "fh": 3.2, "bw": 3.4},
            {"z": [0.25, 1.00], "asm": "curtain_transom_grid", "wall": "#3c4a4e", "trim": "#a8b2b6", "accent": "#2c363a", "glass": "#284c52", "fh": 3.2, "bw": 2.6,
             "sides": {"W": {"asm": "recessed_utility_stack", "wall": "#b8b4aa"}, "S": {"asm": "recessed_utility_stack", "wall": "#242a30"}}},
        ],
        "static_ad_panels": [
            {
                "id": "ms_food_n_billboard",
                "subtype": "podium_wrap_banner",
                "mount": "wall_flat",
                "side": "N",
                "u_frac": [0.06, 0.94],
                "y_abs": [7.8, 16.0],
                "depth_m": 0.24,
                "bezel_m": 0.10,
                "frame_color": "#6b7078",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "SV-9 (Gloucester Rd, Jan 2024) + LandsD 11-SW-14B N",
            },
            {
                "id": "ms_food_e_billboard",
                "subtype": "podium_wrap_banner",
                "mount": "wall_flat",
                "side": "E",
                "u_frac": [0.08, 0.92],
                "y_abs": [7.8, 16.0],
                "depth_m": 0.24,
                "bezel_m": 0.10,
                "frame_color": "#525860",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "LandsD 11-SW-14B E (elev_sheet_a.png)",
            },
        ],
    },
    # South rear grey-green composite mid-rise (51.1 m, m13=3.16)
    "B358601554001063C0": {
        "ground": ("retail_fascia_awning", 4.2, "#76726a"),
        "tiers": [
            {"z": [0.00, 0.10], "asm": "mezzanine_commercial_band", "wall": "#8e8c86", "trim": "#c2c0ba", "accent": "#585652", "glass": "#1c242a", "fh": 3.4, "bw": 3.2},
            {"z": [0.10, 0.90], "asm": "slab_balcony_grille", "wall": "#8d9298", "trim": "#b8bdc2", "accent": "#5a6066", "glass": "#1d262e", "fh": 3.0, "bw": 2.6, "ac": 0.50,
             "sides": {"W": {"asm": "recessed_utility_stack", "wall": "#7f868e"}}},
            {"z": [0.90, 1.00], "inset_m": 0.45, "asm": "penthouse_colonnade", "wall": "#8c9196", "trim": "#bfc4c8", "accent": "#52585e", "glass": "#1c242a", "fh": 3.2, "bw": 2.8},
        ],
    },
    # Narrow blue-green curtain tower (68.8 m, m13=18.27) above 88 Gloucester / Sheng Tang
    "B358981557601063C0": {
        "ground": ("commercial_lobby", 0.0, "#464d52"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "curtain_transom_grid", "wall": "#3c4a4e", "trim": "#727e82", "accent": "#4d5a5e", "glass": "#285058", "fh": 3.3, "bw": 2.1,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#5c6062"}}},
        ],
    },
    # 88 Gloucester Rd / 盛堂 SHENG TANG podium (19.2 m, m13=3.58)
    # SV-7 (Jan 2024): frontlit static vinyl billboard ("UME") w/ projecting top floodlights + smaller side poster
    "B359031554802063C0": {
        "ground": ("commercial_lobby", 4.6, "#282b30"),
        "tiers": [
            {"z": [0.00, 0.25], "asm": "mezzanine_commercial_band", "wall": "#363b40", "trim": "#9ea2a6", "accent": "#282c30", "glass": "#1b242a", "fh": 3.2, "bw": 3.2},
            {"z": [0.25, 1.00], "asm": "curtain_transom_grid", "wall": "#7e8488", "trim": "#a8aeb2", "accent": "#52585c", "glass": "#304850", "fh": 3.4, "bw": 2.8,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#7e8286"}}},
        ],
        "static_ad_panels": [
            {
                "id": "sheng_tang_n_frontlit",
                "subtype": "frontlit_billboard",
                "mount": "wall_flat",
                "side": "N",
                "u_frac": [0.08, 0.72],
                "y_abs": [7.6, 17.6],
                "depth_m": 0.30,
                "bezel_m": 0.12,
                "frame_color": "#2a2e34",
                "lighting": "frontlit_top",
                "floodlight_spacing_m": 2.8,
                "has_catwalk": False,
                "mask_behind_windows": True,
                "evidence": "SV-7 (Gloucester Rd, Jan 2024) — 'UME' billboard w/ top floodlight arms",
            },
            {
                "id": "sheng_tang_n_poster",
                "subtype": "window_mesh_banner",
                "mount": "wall_flat",
                "side": "N",
                "u_frac": [0.76, 0.96],
                "y_abs": [8.0, 14.8],
                "depth_m": 0.10,
                "bezel_m": 0.06,
                "frame_color": "#383c42",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "SV-7 (Gloucester Rd, Jan 2024) — adjacent smaller window poster",
            },
        ],
    },
    # Everbright Centre 光大中心 granite podium (27.1 m, m13=2.85)
    # SV-8 (Jan 2024): TWO static vinyl celebratory banners flanking central portico (NO LED wall!)
    "B359181557002063C0": {
        "ground": ("stone_podium_entry", 5.8, "#46484b"),
        "tiers": [
            {"z": [0.00, 0.38], "asm": "mezzanine_commercial_band", "wall": "#484a4e", "trim": "#6c6e72", "accent": "#34363a", "glass": "#182228", "fh": 3.8, "bw": 4.2},
            {"z": [0.38, 1.00], "asm": "tall_pilaster_diamond", "wall": "#3d4045", "trim": "#5c6066", "accent": "#282b30", "glass": "#182228", "fh": 4.2, "bw": 4.2,
             "sides": {"S": {"asm": "recessed_utility_stack", "wall": "#7a7c80"}}},
        ],
        "static_ad_panels": [
            {
                "id": "everbright_w_vinyl_banner",
                "subtype": "podium_wrap_banner",
                "mount": "wall_flat",
                "side": "N",
                "u_frac": [0.03, 0.31],
                "y_abs": [14.2, 26.2],
                "depth_m": 0.18,
                "bezel_m": 0.08,
                "frame_color": "#2d3035",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "SV-8 (Jan 2024) — sunlit red/orange vinyl banner w/ fabric ripples (NOT LED!)",
            },
            {
                "id": "everbright_e_vinyl_banner",
                "subtype": "podium_wrap_banner",
                "mount": "wall_flat",
                "side": "N",
                "u_frac": [0.69, 0.97],
                "y_abs": [14.2, 26.2],
                "depth_m": 0.18,
                "bezel_m": 0.08,
                "frame_color": "#2d3035",
                "lighting": "unlit_wrap",
                "mask_behind_windows": True,
                "evidence": "SV-8 (Jan 2024) — purple/yellow vinyl celebratory banner",
            },
        ],
    },
    # Everbright Centre south annex (22.4 m, m13=2.85)
    "B359421555702063C0": {
        "ground": ("stone_podium_entry", 4.8, "#b8b4aa"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "commercial_wide_ribbon", "wall": "#aca89e", "trim": "#cbc7be", "accent": "#464a4e", "glass": "#1e343c", "fh": 3.4, "bw": 3.2,
             "sides": {"N": {"asm": "recessed_utility_stack", "wall": "#989690"}, "E": {"asm": "recessed_utility_stack", "wall": "#989690"}}},
        ],
    },
    # Everbright Centre main teal glass tower (136.3 m, m13=18.88)
    "B359491558101063C0": {
        "ground": ("stone_podium_entry", 0.0, "#3d4248"),
        "tiers": [
            {"z": [0.00, 0.085], "inset_m": 0.65, "asm": "refuge_louver_band", "wall": "#2c3438", "trim": "#525e64", "accent": "#1e2428", "glass": "#16242a", "fh": 3.6, "bw": 4.0},
            {"z": [0.085, 0.94], "asm": "curtain_transom_grid", "wall": "#265258", "trim": "#729498", "accent": "#345e64", "glass": "#347278", "fh": 3.4, "bw": 2.1,
             "sides": {"S": {"asm": "recessed_utility_stack", "wall": "#929492"}}},
            {"z": [0.94, 1.00], "asm": "penthouse_colonnade", "wall": "#2c464a", "trim": "#6c868a", "accent": "#344e52", "glass": "#1a3034", "fh": 3.6, "bw": 3.2},
        ],
    },
    # East cream-beige narrow commercial tower (67.7 m, m13=12.99)
    "B359791555301063C0": {
        "ground": ("commercial_lobby", 0.0, "#b8b09e"),
        "tiers": [
            {"z": [0.00, 0.88], "asm": "box_hood_pair", "wall": "#c4bba6", "trim": "#dfd8c8", "accent": "#8c8472", "glass": "#1d262e", "fh": 3.05, "bw": 2.6, "ac": 0.42, "gr": 0.35,
             "sides": {"N": {"asm": "recessed_utility_stack", "wall": "#484c52"}, "W": {"asm": "recessed_utility_stack", "wall": "#6c7278"}}},
            {"z": [0.88, 1.00], "inset_m": 0.40, "asm": "penthouse_colonnade", "wall": "#c8bfa8", "trim": "#e2dac8", "accent": "#8c8472", "glass": "#202830", "fh": 3.2, "bw": 2.8},
        ],
    },
    # Low east retail podium (10.1 m, m13=3.58)
    "B359881555902063C0": {
        "ground": ("retail_fascia_awning", 4.4, "#8a8680"),
        "tiers": [
            {"z": [0.00, 1.00], "asm": "mezzanine_commercial_band", "wall": "#383e46", "trim": "#9ea2a6", "accent": "#283038", "glass": "#1d2830", "fh": 3.6, "bw": 3.6,
             "sides": {"E": {"asm": "recessed_utility_stack", "wall": "#8e8c86"}}},
        ],
    },
}

# ---------------------------------------------------------------------------
# entertainment_hero (30 Queen's Rd Central — B341641584701063C0, block_4_4)
# Verified against SV-5 (Nov 2021) & LandsD 11-SW-8D ent_nw_corner.png / ortho_N.png!
#   - Curved wrap-around 3D corner LED screen ("Neo QLED 8K" in SV-5, dark drum in LandsD)
#   - Flat rectangular backlit static lightbox ("Avanti / 防腐劑" in SV-5, "LOBSTER" in LandsD)
# ---------------------------------------------------------------------------
SPECS_ENTERTAINMENT_HERO = {
    "B341641584701063C0": {
        "ground": ("stone_podium_entry", 6.8, "#c2b8a8"),
        "keep_crown_m": 31.0,
        "tiers": [
            # Granite podium housing the corner LED drum & flanking backlit static lightbox
            {"z": [0.00, 0.21], "asm": "tall_pilaster_diamond", "wall": "#5b584d", "trim": "#c6bca8", "accent": "#3e3c34", "glass": "#1a2024", "fh": 4.4, "bw": 3.4,
             "sides": {"W": {"asm": "recessed_utility_stack", "wall": "#9e8e6e"}}},
            # Iconic warm limestone Neo-Gothic shaft with deep dark window slots
            {"z": [0.21, 1.00], "inset_m": 0.90, "asm": "vertical_rib_tower", "wall": "#a89872", "trim": "#c4b692", "accent": "#8c7c58", "glass": "#1f2224", "fh": 3.8, "bw": 3.0,
             "sides": {"W": {"asm": "recessed_utility_stack", "wall": "#9e8e6e"}}},
        ],
        "led_screens": [
            {
                "id": "ent_bldg_corner_3d_led",
                "subtype": "corner_3d_led",
                "mount": "corner_curved",
                "edge_indices": [[42.3, 20.5], [52.9, 15.2]],
                "wing_a_m": 5.2,
                "wing_b_m": 12.2,
                "curve_radius_m": 4.2,
                "curve_segs": 10,
                "y_abs": [8.2, 24.4],
                "depth_m": 0.85,
                "bezel_m": 0.08,
                "frame_color": "#141820",
                "housing": "vented_cabinet",
                "mask_behind_windows": True,
                "evidence": "SV-5 (30 Queen's Rd C, Nov 2021) + LandsD 11-SW-8D ent_nw_corner.png",
            }
        ],
        "static_ad_panels": [
            {
                "id": "ent_bldg_fancl_lightbox",
                "subtype": "backlit_lightbox",
                "mount": "wall_flat",
                "edge_idx": [42.3, 20.5],
                "u_frac": [0.05, 0.70],
                "y_abs": [8.0, 14.8],
                "depth_m": 0.34,
                "bezel_m": 0.10,
                "frame_color": "#383c42",
                "lighting": "backlit_lightbox",
                "mask_behind_windows": True,
                "evidence": "SV-5 (Nov 2021, Avanti/FANCL) + LandsD 11-SW-8D ent_nw_corner.png",
            }
        ],
    }
}

BLOCK_CONFIGS = {
    "block_-7_-3": {"manifest": "tools/source/city/blocks/block_-7_-3.json", "specs": SPECS, "only_bids": None},
    "block_22_7":  {"manifest": "tools/source/city/blocks/block_22_7.json",  "specs": SPECS_BLOCK_22_7, "only_bids": None},
    "entertainment_hero": {"manifest": "tools/source/city/blocks/block_4_4.json", "specs": SPECS_ENTERTAINMENT_HERO, "only_bids": {"B341641584701063C0"}},
}


def build_lod(lod: int, out_dir: Path, block_key: str = "block_-7_-3") -> dict:
    t0 = time.time()
    cfg = BLOCK_CONFIGS[block_key]
    manifest = json.loads((ROOT / cfg["manifest"]).read_text())
    specs = cfg["specs"]
    only_bids = cfg["only_bids"]
    sock_path = ROOT / f"assets/city/frontage/{block_key}_sockets.json"
    socks = json.loads(sock_path.read_text())["sockets"] if sock_path.exists() else []
    cx, cy, cz = manifest["center"]
    sock_pts = [(s["building"], np.array([s["origin"][0] + s["axis"][0] * s["width"] * 0.5 - cx, s["origin"][2] + s["axis"][2] * s["width"] * 0.5 - cz])) for s in socks]
    raw_polys = {b["id"]: shape(b["footprint_geometry"]) for b in manifest["buildings"]}

    mats = ["V4Wall", "V4Trim", "V4Accent", "V4Ground", "V4Roof", "V4Glass", "V4GlassGold", "V4Frame", "V4Grille", "V4Awning", "V4Fascia", "V4AC", "V4Pipe"]
    mb = MeshBuilder(mats, tex_mats=generate_todo_atlases())
    per_bldg = []

    target_rows = [b for b in manifest["buildings"] if (only_bids is None or b["id"] in only_bids)]
    for b in target_rows:
        bid = b["id"]
        spec = specs[bid]
        base_world_y = get_matrix13(b["file"], b["ground"])
        h = float(b["height"])
        y0, y1 = base_world_y - cy, base_world_y - cy + h
        has_gf = (base_world_y < 6.0) or (block_key == "entertainment_hero")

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
                hex_to_rgb_lin("#8c9aa8") if block_key == "entertainment_hero" else hex_to_rgb_lin("#c8bea8"),
                hex_to_rgb_lin("#6c7c8e") if block_key == "entertainment_hero" else hex_to_rgb_lin("#9e8258"),
                lod=lod,
            )

        coords_base = [(x - cx, z - cz) for x, z in list(poly_base.exterior.coords)[:-1]]
        roof_rgb = hex_to_rgb_lin("#8a8882")
        mb.add_polygon_cap("V4Roof", coords_base, y0, roof_rgb, up=False)

        before_t = mb.stats()["tris"]
        g_comp, g_h_spec, g_hex = spec["ground"]
        gf_h = g_h_spec if (has_gf and g_h_spec > 0 and (shaft_y1 - y0) > g_h_spec + 2.0) else 0.0
        g_rgb = hex_to_rgb_lin(g_hex)

        # Collect base edge descriptors for both ground floor and panel placement
        base_edges_info = []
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
            base_edges_info.append({
                "ei": ei, "p0": p0, "p1": p1, "elen": elen,
                "u_axis": (p1 - p0) / elen, "out_n": np.array([nx, 0.0, nz], dtype=np.float32),
                "cdir": cardinal_dir(nx, nz), "is_street": is_street,
            })

        edge_masks = collect_edge_masks(spec, base_edges_info, y0, h, shaft_y1)

        # Ground storey along base polygon
        if gf_h > 0:
            for e in base_edges_info:
                build_ground_comp(mb, g_comp, e["p0"], e["p1"], y0, gf_h, e["out_n"], e["u_axis"], g_rgb, bid, e["ei"], e["is_street"], lod)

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

            if ti > 0 and cur_poly_local.area < prev_poly_local.area - 0.5:
                mb.add_terrace_ring("V4Roof", prev_poly_local, cur_poly_local, tz0, hex_to_rgb_lin("#94928c"))
            elif ti > 0 and prev_poly_local.area < cur_poly_local.area - 0.5:
                diff = cur_poly_local.difference(prev_poly_local)
                geoms = list(diff.geoms) if hasattr(diff, "geoms") else [diff]
                for g in geoms:
                    if g.geom_type == "Polygon" and g.area > 0.05:
                        mb.add_polygon_cap("V4Wall", list(g.exterior.coords)[:-1], tz0, hex_to_rgb_lin("#7a7874"), up=False)
            elif ti == 0 and gf_h > 0 and cur_poly_local.area < prev_poly_local.area - 0.5:
                mb.add_terrace_ring("V4Roof", prev_poly_local, cur_poly_local, tz0, hex_to_rgb_lin("#94928c"))

            t_coords = list(cur_poly_local.exterior.coords)[:-1]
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
                # Mask projecting hoods/ACs/balconies behind mounted panels (only on non-inset facade tiers)
                target_mb = mb
                if inset <= 0.01 and ei in edge_masks:
                    target_mb = _MaskingMeshProxy(mb, edge_masks[ei])
                build_tier_wall(
                    target_mb, asm, p0, p1, tz0, tz1, np.array([nx, 0.0, nz], dtype=np.float32), (p1 - p0) / elen,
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
                    mb.add_box("V4Trim", p0, u_ax, out_n, Y_AXIS, -0.02, elen + 0.02, shaft_y1 + ph, shaft_y1 + ph + 0.14, -0.28, 0.24, tr_top)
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

        # Mount parameterized LED screens & static ad panels!
        place_building_panels(mb, spec, base_edges_info, y0, h, shaft_y1, lod)

        after_t = mb.stats()["tris"]
        per_bldg.append({
            "id": bid, "height_m": round(h, 1), "n_tiers": len(spec["tiers"]),
            "assemblies": [t["asm"] for t in spec["tiers"]],
            "ground_comp": g_comp, "keep_crown": shaft_y1 < y1, "crown_tris": crown_tris,
            "n_led_screens": len(spec.get("led_screens", [])),
            "n_static_ads": len(spec.get("static_ad_panels", [])),
            "IoU": round(iou, 4), "raw_tris": b["tris"], "tris": after_t - before_t + crown_tris,
        })

    glb_name = f"{block_key}_v4_lod{lod}.glb"
    glb_path = out_dir / glb_name
    mb.export_glb(glb_path, f"{block_key}_v4_lod{lod}")
    stats = mb.stats()
    stats["block"] = block_key
    stats["lod"] = lod
    stats["glb"] = glb_name
    stats["glb_bytes"] = glb_path.stat().st_size
    stats["est_quantized_bytes"] = int(stats["verts"] * 12 + stats["tris"] * 6)
    stats["build_sec"] = round(time.time() - t0, 2)
    stats["mean_iou"] = round(sum(x["IoU"] for x in per_bldg) / len(per_bldg), 4)
    stats["min_iou"] = round(min(x["IoU"] for x in per_bldg), 4)
    stats["total_led_screens"] = sum(x["n_led_screens"] for x in per_bldg)
    stats["total_static_ads"] = sum(x["n_static_ads"] for x in per_bldg)
    stats["buildings"] = per_bldg
    print(f"[{block_key}] LOD{lod}: {glb_path.name} | {stats['glb_bytes']/1024:,.1f} KB | verts={stats['verts']:,} | tris={stats['tris']:,} | led={stats['total_led_screens']} static={stats['total_static_ads']} | {stats['build_sec']}s | IoU={stats['mean_iou']:.4f}")
    return stats


def build_showcase(out_dir: Path) -> dict:
    """Build a standalone 10-archetype gallery displaying all 5 LED screen + 5 static ad panel subtypes."""
    mats = ["V4Wall", "V4Trim", "V4Accent", "V4Ground", "V4Roof", "V4Glass", "V4GlassGold", "V4Frame", "V4Grille", "V4Awning", "V4Fascia", "V4AC", "V4Pipe"]
    mb = MeshBuilder(mats, tex_mats=generate_todo_atlases())
    wall_rgb = hex_to_rgb_lin("#cfc9be")
    plinth_rgb = hex_to_rgb_lin("#4a4e54")
    roof_rgb = hex_to_rgb_lin("#8a8882")
    n_s = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    u_x = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    # Row 1 (back, x=0..68, facing +Z): 5 LED screen archetypes mounted on clean stone bays
    # 1. flat facade_video_wall (landscape, vented cabinet)
    # 2. curved corner_3d_led (convex 90-deg corner wrap)
    # 3. podium_ribbon_led (ultra-wide ribbon > 5.6:1 auto-split!)
    # 4. vertical_column_led (portrait column)
    # 5. rooftop_led (open truss steel frame on roof)
    led_specs = [
        ("1. facade_video_wall",  0.0, 14.0, 2.5, 9.5,  {"depth_m": 0.58, "bezel_m": 0.14, "housing": "vented_cabinet"}),
        ("2. podium_ribbon_led", 16.0, 34.0, 4.0, 7.0,  {"depth_m": 0.44, "bezel_m": 0.10, "housing": "vented_cabinet"}),
        ("3. vertical_col_led",  36.0, 41.0, 1.6, 13.6, {"depth_m": 0.52, "bezel_m": 0.10, "housing": "vented_cabinet"}),
        ("4. rooftop_led",       44.0, 58.0, 11.2, 16.8,{"depth_m": 0.58, "bezel_m": 0.12, "housing": "open_truss", "mount": "rooftop_frame"}),
    ]
    for _, x0, x1, y0, y1, ps in led_specs:
        o = np.array([x0, 0.0, 0.0], dtype=np.float32)
        w = x1 - x0
        wall_h = 10.0 if ps.get("mount") == "rooftop_frame" else 15.0
        mb.add_box("V4Wall", o, u_x, n_s, Y_AXIS, -0.4, w + 0.4, 0.0, wall_h, -3.5, 0.0, wall_rgb, skip_back=False)
        mb.add_box("V4Roof", o, u_x, n_s, Y_AXIS, -0.45, w + 0.45, wall_h, wall_h + 0.25, -3.55, 0.08, roof_rgb, skip_back=False)
        build_led_screen_face(mb, ps, o, u_x, n_s, 0.8, w - 0.8, y0, y1, lod=0, y_roof=wall_h + 0.25 if ps.get("mount") == "rooftop_frame" else None)

    # 5. curved corner_3d_led (corner bay at x=62..72)
    co_corner = np.array([66.0, 0.0, 3.0], dtype=np.float32)
    dir_w = np.array([-1.0, 0.0, 0.0], dtype=np.float32)
    dir_n = np.array([0.0, 0.0, -1.0], dtype=np.float32)
    n_s_out = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    n_e_out = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    mb.add_box("V4Wall", np.array([60.0, 0.0, 3.0], dtype=np.float32), u_x, n_s, Y_AXIS, 0.0, 6.0, 0.0, 14.0, -6.0, 0.0, wall_rgb, skip_back=False)
    build_curved_corner_led(mb, {"curve_radius_m": 1.8, "depth_m": 0.65, "bezel_m": 0.08, "curve_segs": 10},
                            co_corner, dir_w, n_s_out, 5.2, dir_n, n_e_out, 5.2, 3.2, 11.4, lod=0)

    # Row 2 (front-offset z=+12, facing +Z, shifted -Y? No, side-by-side in X below? Wait: place in front-right or lower X=0..72, Z=15? Put in ONE clean line or 2 staggered rows!)
    # Put 5 static ad archetypes in a clean SECOND ROW directly below/behind at z=-16? Wait — top-front camera sees BOTH clearly when row 2 is elevated behind at z=-16, y_base=0 OR side-by-side right beside at z=+10! Putting Row 2 at z=+16 would hide Row 1 from ground eye. Putting Row 2 at z=0, x=0..74 BELOW Row 1? Better: offset Row 2 slightly to the right OR place Row 1 at y=+18 on a shared showcase frame? No, real-world height! Place Row 2 (Static Ads) at X=0..72, Z=0 and Row 1 (LED Screens) at X=0..72, Z=-16 elevated? Even better: place ALL 5 LEDs at Z=0 (left x=-40..+32) and ALL 5 Static Ads right beside? Actually TWO parallel rows facing +Z at x=0..72: LEDs on TOP terrace z=-4, y_base=16 (or elevated upper facade bay y=18..34) & Static Ads on lower facade bay y=0..16 — wait, no, side-by-side!
    # Row 2 static ads directly at X=0..72, Z=14? Camera at (-15, 22, 58) looks down cleanly at Z=-4 (LED row) AND Z=12 (static row)? Actually let's place LED row on X=0..72, Z=-14, y=0 AND Static Ad row slightly forward? No, a tall front row blocks the back row unless the camera is elevated OR the two rows sit side-by-side in X!
    # Putting Static Ad row at y=0, Z=0 (x=0..72) AND LED row RIGHT ABOVE IT at y=19, Z=0 (two-tier showcase gallery wall, zero occlusion from straight-on!) makes a magazine-cover shot!
    # Wait: let's simply keep LEDs at x=0..72, z=-18, y=0 -> NO, let's put Static Ad row at x=0..72, z=0, y=0 AND LED row at x=0..72, z=0, y=20! Wait, we already placed LEDs at y=0 above; shifting `row2_y = 0` vs `row1_z`? Let's place Static Ads at **z=0, x=0..72, y=0** with **ground plinth** and LEDs at **z=0, x=0..72, y=18**? Wait: let's just put Static Ads right beside LEDs along X? That's 144 m wide, or 2 separate cameras (`showcase_led.png` and `showcase_static.png`) stacked into one crisp 2-row composite sheet (`panel_archetypes_showcase.png`)! YES!!
    # Separate X coordinates: LEDs at x=0..72, Static Ads at x=120..192 -> ZERO visual interference, crisp dedicated camera framing for each row!
    static_specs = [
        ("1. frontlit_billboard", 120.0, 134.0, 2.8, 10.2, {"depth_m": 0.30, "bezel_m": 0.12, "lighting": "frontlit_top", "floodlight_spacing_m": 2.8, "has_catwalk": True}),
        ("2. backlit_lightbox",   136.0, 148.0, 3.0, 9.6,  {"depth_m": 0.36, "bezel_m": 0.10, "lighting": "backlit_lightbox"}),
        ("3. vertical_tower_brd", 150.0, 155.4, 1.4, 13.8, {"depth_m": 0.28, "bezel_m": 0.10, "lighting": "frontlit_top_bottom", "floodlight_spacing_m": 2.6}),
        ("4. rooftop_billboard",  158.0, 172.0, 11.2, 16.8,{"depth_m": 0.32, "bezel_m": 0.12, "lighting": "frontlit_top", "mount": "rooftop_frame", "has_catwalk": True}),
    ]
    for _, x0, x1, y0, y1, ps in static_specs:
        o = np.array([x0, 0.0, 0.0], dtype=np.float32)
        w = x1 - x0
        wall_h = 10.0 if ps.get("mount") == "rooftop_frame" else 15.0
        mb.add_box("V4Wall", o, u_x, n_s, Y_AXIS, -0.4, w + 0.4, 0.0, wall_h, -3.5, 0.0, wall_rgb, skip_back=False)
        mb.add_box("V4Roof", o, u_x, n_s, Y_AXIS, -0.45, w + 0.45, wall_h, wall_h + 0.25, -3.55, 0.08, roof_rgb, skip_back=False)
        build_static_ad_panel_face(mb, ps, o, u_x, n_s, 0.8, w - 0.8, y0, y1, lod=0, y_roof=wall_h + 0.25 if ps.get("mount") == "rooftop_frame" else None)

    # 5. corner_L_wrap static podium_wrap_banner (bay at x=176..184)
    wo_l = np.array([175.0, 0.0, 3.0], dtype=np.float32)
    mb.add_box("V4Wall", wo_l, u_x, n_s, Y_AXIS, 0.0, 7.0, 0.0, 13.0, -7.0, 0.0, wall_rgb, skip_back=False)
    ps_lw = {"depth_m": 0.16, "bezel_m": 0.08, "lighting": "unlit_wrap", "frame_color": "#2f4a3c"}
    build_static_ad_panel_face(mb, ps_lw, wo_l, u_x, n_s, 0.0, 7.0, 3.2, 8.6, lod=0)
    o_e = np.array([182.0, 0.0, 3.0], dtype=np.float32)
    u_e = np.array([0.0, 0.0, -1.0], dtype=np.float32)
    build_static_ad_panel_face(mb, ps_lw, o_e, u_e, n_e_out, 0.0, 7.0, 3.2, 8.6, lod=0)
    mb.add_box("V4Frame", np.array([182.08, 0.0, 3.08], dtype=np.float32), n_e_out, n_s, Y_AXIS, -0.09, 0.09, 3.2, 8.6, -0.09, 0.09, hex_to_rgb_lin("#2f4a3c"), skip_back=False)

    # Clean display floor strips
    mb.add_box("V4Ground", np.array([-4.0, 0.0, 6.0], dtype=np.float32), u_x, n_s, Y_AXIS, 0.0, 76.0, -0.3, 0.0, -14.0, 4.0, plinth_rgb, skip_back=False)
    mb.add_box("V4Ground", np.array([116.0, 0.0, 6.0], dtype=np.float32), u_x, n_s, Y_AXIS, 0.0, 76.0, -0.3, 0.0, -14.0, 4.0, plinth_rgb, skip_back=False)

    out_dir.mkdir(parents=True, exist_ok=True)
    glb_path = out_dir / "panel_showcase_lod0.glb"
    mb.export_glb(glb_path, "panel_showcase_lod0")
    st = mb.stats()
    st["glb"] = glb_path.name
    st["glb_bytes"] = glb_path.stat().st_size
    print(f"[showcase] {glb_path.name} | {st['glb_bytes']/1024:,.1f} KB | verts={st['verts']:,} | tris={st['tris']:,}")
    (out_dir / "showcase_metrics.json").write_text(json.dumps(st, indent=2))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--block", default="block_-7_-3", choices=sorted(BLOCK_CONFIGS.keys()))
    ap.add_argument("--showcase", action="store_true")
    ap.add_argument("--all-lods", action="store_true")
    ap.add_argument("--lod", type=int, default=0)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.showcase:
        build_showcase(args.out_dir)
        return

    lods = [0, 1, 2] if args.all_lods else [args.lod]
    all_stats = {}
    for l in lods:
        all_stats[f"lod{l}"] = build_lod(l, args.out_dir, block_key=args.block)

    if len(lods) == 3:
        t0 = all_stats["lod0"]["tris"]
        t1 = all_stats["lod1"]["tris"]
        t2 = all_stats["lod2"]["tris"]
        print(f"\n[{args.block}] Compression ratios vs LOD0 ({t0:,} tris):")
        print(f"  LOD1: {t1:,} tris ({100*t1/t0:.1f}% of LOD0, -{100*(1-t1/t0):.1f}%)")
        print(f"  LOD2: {t2:,} tris ({100*t2/t0:.1f}% of LOD0, -{100*(1-t2/t0):.1f}%)")
        all_lod0 = 178 * t0
        mixed = 6 * t0 + 22 * t1 + 150 * t2
        all_stats["city_projection_178_blocks"] = {
            "all_lod0_tris": all_lod0,
            "ring_lod_mix_tris": mixed,
            "ring_assumption": "6 blocks 0-140m (LOD0) + 22 blocks 140-360m (LOD1) + 150 blocks 360m+ (LOD2)",
            "savings_pct": round(100.0 * (1.0 - mixed / all_lod0), 1),
        }

    (args.out_dir / "v4_metrics.json").write_text(json.dumps(all_stats, indent=2))


if __name__ == "__main__":
    main()
