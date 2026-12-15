#!/usr/bin/env python3
"""Tier-1/Tier-2 v3 Compact Facade Atlas Builder.

Generates compact (hard-capped <= 4096x4096) per-block facade maps for
`assets/shaders/facade_v3.gdshader`:
  - <block>_albedo.png     (sRGB: clean wall tints, frames, glass tint, shopfront fascias)
  - <block>_pbr.png        (Linear RGB: R=roughness, G=metallic, B=glass_mask)
  - <block>_meta.png       (Linear RGBA, nearest-sampled:
                              R=material_id/7, G=suite_id, B=win_kind, A=lit_threshold)
  - <block>_normal.png     (Linear RGB: macro architectural recess/mullion normals)
  - <block>_emit_color.png (sRGB: fascia/signage lightbox emission only)
  - <block>_atlas.json     (workflow_version=3, UV rect layout for Blender/Godot)

High-resolution architectural material grain/joints and 3D interior room parallax
are rendered live in `facade_v3.gdshader` using the shared Tier-1 PBR Material Kit.
"""
import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
KIT_MANIFEST_PATH = ROOT / "assets/city/materials/facade_kit/materials.json"
MAX_ATLAS_DIM = 4096

# Load Tier-1 shared material library metadata
_KIT_DATA = json.loads(KIT_MANIFEST_PATH.read_text())
MATERIAL_BY_NAME = {m["name"]: m for m in _KIT_DATA["materials"]}
VALID_MATERIALS = tuple(MATERIAL_BY_NAME.keys())

WIN_KIND_CODE = {
    "office": 40,
    "curtain_wall": 40,
    "ribbon": 40,
    "punched_office": 40,
    "residential": 128,
    "punched": 128,
    "tenement": 128,
    "retail": 215,
    "shopfront": 215,
    "lobby": 215,
    "arcade": 215,
}

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(size: int, style: str = "heiti"):
    size = max(8, int(round(size)))
    key = (style, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    pools = {
        "songti": [
            ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ],
        "maru": [
            ("/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc", 1),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ],
        "heiti": [
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ],
        "en": [
            ("/System/Library/Fonts/Avenir Next Condensed.ttc", 2),
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
            ("/System/Library/Fonts/Helvetica.ttc", 0),
        ],
    }
    for p, idx in pools.get(style, pools["heiti"]):
        if Path(p).exists():
            try:
                f = ImageFont.truetype(p, size, index=idx)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    return ImageFont.load_default()


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.strip().lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def mul_rgb(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(round(v * f)))) for v in c)


def f255(v: float) -> int:
    return max(0, min(255, int(round(v * 255.0))))


def mat_id_u8(mat_name: str) -> int:
    m = MATERIAL_BY_NAME.get(mat_name)
    if m is None:
        raise ValueError(f"Unknown Tier-1 material preset: {mat_name!r}")
    return int(round(m["id"] / 7.0 * 255.0))


def mat_defaults(mat_name: str) -> tuple[float, float]:
    m = MATERIAL_BY_NAME[mat_name]
    return float(m["default_rough"]), float(m["default_metal"])


def _seed_rng(key: str) -> random.Random:
    h = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16)
    return random.Random(h)


def _draw_swatch(
    alb: Image.Image,
    pbr: Image.Image,
    meta: Image.Image,
    hgt: Image.Image,
    rect: tuple[int, int, int, int],
    color_hex: str,
    material_name: str,
    rough_override: float | None = None,
    metal_override: float | None = None,
):
    x, y, w, h = rect
    x1, y1 = x + w - 1, y + h - 1
    rgb = hex_rgb(color_hex)
    r_def, m_def = mat_defaults(material_name)
    r = r_def if rough_override is None else rough_override
    m = m_def if metal_override is None else metal_override
    mid = mat_id_u8(material_name)

    ImageDraw.Draw(alb).rectangle([x, y, x1, y1], fill=rgb)
    ImageDraw.Draw(pbr).rectangle([x, y, x1, y1], fill=(f255(r), f255(m), 0))
    ImageDraw.Draw(meta).rectangle([x, y, x1, y1], fill=(mid, 0, 0, 0))
    ImageDraw.Draw(hgt).rectangle([x, y, x1, y1], fill=140)


def _draw_side(
    bid: str,
    side_key: str,
    side_spec: dict,
    alb: Image.Image,
    pbr: Image.Image,
    meta: Image.Image,
    hgt: Image.Image,
    emit: Image.Image,
    rect: tuple[int, int, int, int],
    width_m: float,
    height_m: float,
    ppm: float,
    has_3d_shopfront: bool = False,
    ad_panel_masks: list[dict] | None = None,
):
    x0, y0, rw, rh = rect
    d_alb = ImageDraw.Draw(alb)
    d_pbr = ImageDraw.Draw(pbr)
    d_meta = ImageDraw.Draw(meta)
    d_hgt = ImageDraw.Draw(hgt)
    d_emit = ImageDraw.Draw(emit)

    base_mat = side_spec.get("material", "painted_concrete")
    base_wall = side_spec.get("base_wall", "#9a958d")
    _draw_swatch(alb, pbr, meta, hgt, rect, base_wall, base_mat)

    rng = _seed_rng(f"{bid}:{side_key}")

    def z_to_py(z_m: float) -> int:
        # Image y=y0 is top (z=height_m), y=y0+rh is bottom (z=0)
        frac = max(0.0, min(1.0, z_m / max(height_m, 0.1)))
        return y0 + rh - int(round(frac * rh))

    for zi, zone in enumerate(side_spec.get("zones", [])):
        z0 = float(zone.get("z0", 0.0))
        z1 = float(zone.get("z1", height_m))
        if z1 <= z0 + 0.05:
            continue
        zy_top = max(y0, z_to_py(z1))
        zy_bot = min(y0 + rh, z_to_py(z0))
        if zy_bot <= zy_top + 1:
            continue

        style = zone.get("style", "blank")
        mat_name = zone.get("material", base_mat)
        wall_rgb = hex_rgb(zone.get("wall", base_wall))
        r_def, m_def = mat_defaults(mat_name)
        w_rough = float(zone.get("wall_rough", r_def))
        w_metal = float(zone.get("wall_metal", m_def))
        mid = mat_id_u8(mat_name)

        # Fill zone opaque backdrop
        d_alb.rectangle([x0, zy_top, x0 + rw - 1, zy_bot - 1], fill=wall_rgb)
        d_pbr.rectangle([x0, zy_top, x0 + rw - 1, zy_bot - 1], fill=(f255(w_rough), f255(w_metal), 0))
        d_meta.rectangle([x0, zy_top, x0 + rw - 1, zy_bot - 1], fill=(mid, 0, 0, 0))
        d_hgt.rectangle([x0, zy_top, x0 + rw - 1, zy_bot - 1], fill=150)

        if style == "blank":
            # Optional crisp horizontal parapet/ledge shadow line at top of blank zone
            if zy_bot - zy_top >= 4:
                d_hgt.rectangle([x0, zy_top, x0 + rw - 1, zy_top + 1], fill=165)
            continue

        # When crisp high-res 3D comical shopfront quads are mounted on this side's ground floor,
        # keep the ground-floor atlas wall clean solid granite/bronze so mullions never clash!
        if has_3d_shopfront and style in ("shopfront", "retail") and z0 <= 0.5:
            continue

        if style == "louvre":
            # Clean horizontal architectural mechanical louvre slats
            slat_col = mul_rgb(wall_rgb, 0.62)
            for sy in range(zy_top + 1, zy_bot - 1, 3):
                d_alb.line([(x0, sy), (x0 + rw - 1, sy)], fill=slat_col, width=1)
                d_hgt.line([(x0, sy), (x0 + rw - 1, sy)], fill=105, width=1)
            continue

        # Windowed or shopfront zone
        glass_rgb = hex_rgb(zone.get("glass", "#1e2e3a"))
        frame_rgb = hex_rgb(zone.get("frame", "#3e4246"))
        frame_rough = float(zone.get("frame_rough", 0.30))
        frame_metal = float(zone.get("frame_metal", 0.72))
        glass_rough = min(0.08, max(0.03, float(zone.get("glass_rough", 0.05))))
        glass_metal = float(zone.get("glass_metal", 0.12))

        floor_h = max(2.2, float(zone.get("floor_h_m", 3.4)))
        bay_m = max(1.0, float(zone.get("bay_m", 2.4)))
        win_y0 = float(zone.get("win_y0", 0.18))
        win_y1 = float(zone.get("win_y1", 0.86))
        win_x_margin = float(zone.get("win_x_margin", 0.08 if style in ("curtain_wall", "ribbon", "shopfront", "lobby") else 0.16))
        sub_mullions = int(zone.get("sub_mullions", 0))
        win_kind_code = WIN_KIND_CODE.get(style, 40)

        # Coherent suite grouping: 3-8 contiguous office bays per floor, 2-3 residential, 1-2 retail
        suite_min = int(zone.get("suite_bays_min", 3 if win_kind_code == 40 else (2 if win_kind_code == 128 else 1)))
        suite_max = int(zone.get("suite_bays_max", 7 if win_kind_code == 40 else (3 if win_kind_code == 128 else 2)))
        lit_bias = float(zone.get("lit_prob", 0.58))

        n_floors = max(1, int(round((z1 - z0) / floor_h)))
        n_bays = max(1, int(round(width_m / bay_m)))
        # Horizontal inset margin for side piers if requested
        edge_inset_px = int(round(float(zone.get("edge_inset_m", 0.0)) * ppm))
        inner_x0 = x0 + edge_inset_px
        inner_w = max(4, rw - 2 * edge_inset_px)

        for fl in range(n_floors):
            fz0 = z0 + (z1 - z0) * (fl / n_floors)
            fz1 = z0 + (z1 - z0) * ((fl + 1) / n_floors)
            fy_top = max(zy_top, z_to_py(fz1))
            fy_bot = min(zy_bot, z_to_py(fz0))
            fh_px = fy_bot - fy_top
            if fh_px < 3:
                continue

            # Spandrel / slab band relief in height map
            wy_top = fy_bot - int(round(fh_px * win_y1))
            wy_bot = fy_bot - int(round(fh_px * win_y0))
            wy_top = max(fy_top + 1, min(fy_bot - 2, wy_top))
            wy_bot = max(wy_top + 1, min(fy_bot - 1, wy_bot))

            # Horizontal sill/lintel normal bevel
            if wy_top > fy_top:
                d_hgt.rectangle([inner_x0, wy_top - 1, inner_x0 + inner_w - 1, wy_top], fill=185)
            if wy_bot < fy_bot:
                d_hgt.rectangle([inner_x0, wy_bot, inner_x0 + inner_w - 1, min(fy_bot - 1, wy_bot + 1)], fill=180)

            # Partition bays on this floor into coherent suites
            suite_assignments = []
            b_idx = 0
            while b_idx < n_bays:
                span = rng.randint(suite_min, max(suite_min, suite_max))
                s_id = rng.randint(10, 245)
                # Threshold mapped so lit_prob controls how early the suite turns on
                # Lower threshold -> turns on earlier as lit_fraction rises
                if lit_bias <= 0.01:
                    s_thresh = 0
                else:
                    raw_t = rng.random() / max(0.25, min(1.35, lit_bias * 1.45))
                    s_thresh = max(12, min(250, int(round(raw_t * 240))))
                for _ in range(span):
                    if b_idx < n_bays:
                        suite_assignments.append((s_id, s_thresh))
                        b_idx += 1

            # Draw bays
            for bi in range(n_bays):
                bx0 = inner_x0 + int(round(inner_w * (bi / n_bays)))
                bx1 = inner_x0 + int(round(inner_w * ((bi + 1) / n_bays)))
                bw = bx1 - bx0
                if bw < 2:
                    continue

                if style in ("ribbon", "curtain_wall"):
                    mx = max(1, int(round(bw * 0.05)))
                else:
                    mx = max(1, int(round(bw * win_x_margin)))
                gx0 = bx0 + mx
                gx1 = bx1 - mx
                if gx1 <= gx0:
                    gx0, gx1 = bx0, bx1 - 1

                # Outer aluminum/steel frame (1-2 px border)
                d_alb.rectangle([gx0 - 1, wy_top - 1, gx1, wy_bot], fill=frame_rgb)
                d_pbr.rectangle([gx0 - 1, wy_top - 1, gx1, wy_bot], fill=(f255(frame_rough), f255(frame_metal), 0))
                d_hgt.rectangle([gx0 - 1, wy_top - 1, gx1, wy_bot], fill=165)

                # Recessed glass pane (B=255 -> glass_mask=1.0 for facade_v3.gdshader)
                # Per docs/ART_STYLE_GUIDE.md: NEVER pre-render shopfront text or comical art
                # into the low-res building atlas — crisp high-res signage & shopfronts are
                # mounted as dedicated high-res quads in Layer 2 (build_facade_relief.py).
                s_id, s_thresh = suite_assignments[bi]
                d_alb.rectangle([gx0, wy_top, gx1 - 1, wy_bot - 1], fill=glass_rgb)
                d_pbr.rectangle([gx0, wy_top, gx1 - 1, wy_bot - 1], fill=(f255(glass_rough), f255(glass_metal), 255))
                d_meta.rectangle([gx0, wy_top, gx1 - 1, wy_bot - 1], fill=(mid, s_id, win_kind_code, s_thresh))
                d_hgt.rectangle([gx0, wy_top, gx1 - 1, wy_bot - 1], fill=105)

                # Crisp sub-mullions inside wide bays
                if sub_mullions > 0 and (gx1 - gx0) >= (sub_mullions + 1) * 4:
                    for sm in range(1, sub_mullions + 1):
                        sx = gx0 + int(round((gx1 - gx0) * (sm / (sub_mullions + 1))))
                        d_alb.line([(sx, wy_top), (sx, wy_bot - 1)], fill=frame_rgb, width=1)
                        d_pbr.line([(sx, wy_top), (sx, wy_bot - 1)], fill=(f255(frame_rough), f255(frame_metal), 0), width=1)
                        d_meta.line([(sx, wy_top), (sx, wy_bot - 1)], fill=(mid, 0, 0, 0), width=1)
                        d_hgt.line([(sx, wy_top), (sx, wy_bot - 1)], fill=155, width=1)

            # Clean architectural fascia color band only (NO low-res baked text in atlas!)
            if style in ("shopfront", "retail", "lobby") and fl == 0 and zone.get("fascia"):
                fas = zone["fascia"]
                fas_h_px = max(6, min(fh_px // 3, int(round(float(fas.get("height_m", 1.05)) * ppm))))
                top_drop = int(round(float(fas.get("top_drop_m", 0.50)) * ppm))
                fy_f0 = min(fy_bot - fas_h_px - 2, fy_top + top_drop)
                fy_f1 = fy_f0 + fas_h_px
                f_bg = hex_rgb(fas.get("bg", "#4a3c32"))
                d_alb.rectangle([inner_x0, fy_f0, inner_x0 + inner_w - 1, fy_f1], fill=f_bg)
                d_pbr.rectangle([inner_x0, fy_f0, inner_x0 + inner_w - 1, fy_f1], fill=(f255(0.32), f255(0.15), 0))
                d_meta.rectangle([inner_x0, fy_f0, inner_x0 + inner_w - 1, fy_f1], fill=(mat_id_u8("anodized_metal_cassette"), 0, 0, 0))
                d_hgt.rectangle([inner_x0, fy_f0, inner_x0 + inner_w - 1, fy_f1], fill=165)

    # Mask any spec-declared billboard/ad_panel regions on this side to clean opaque wall
    # so windows NEVER bleed out from behind mounted billboards!
    if ad_panel_masks:
        b_rgb = hex_rgb(base_wall)
        br_def, bm_def = mat_defaults(base_mat)
        b_mid = mat_id_u8(base_mat)
        for ap in ad_panel_masks:
            az0 = float(ap.get("z0", 0.0))
            az1 = float(ap.get("z1", 0.0))
            if az1 <= az0 + 0.5:
                continue
            ay_top = max(y0, z_to_py(az1))
            ay_bot = min(y0 + rh, z_to_py(az0))
            u0f = max(0.0, min(1.0, float(ap.get("u0_frac", 0.0))))
            u1f = max(0.0, min(1.0, float(ap.get("u1_frac", 1.0))))
            ax0 = x0 + int(round(rw * u0f))
            ax1 = x0 + int(round(rw * u1f))
            if ay_bot > ay_top and ax1 > ax0:
                d_alb.rectangle([ax0, ay_top, ax1 - 1, ay_bot - 1], fill=b_rgb)
                d_pbr.rectangle([ax0, ay_top, ax1 - 1, ay_bot - 1], fill=(f255(br_def), f255(bm_def), 0))
                d_meta.rectangle([ax0, ay_top, ax1 - 1, ay_bot - 1], fill=(b_mid, 0, 0, 0))
                d_hgt.rectangle([ax0, ay_top, ax1 - 1, ay_bot - 1], fill=148)


def _paint_comical_shop_bay(
    d_alb: ImageDraw.ImageDraw,
    d_pbr: ImageDraw.ImageDraw,
    d_meta: ImageDraw.ImageDraw,
    d_emit: ImageDraw.ImageDraw,
    x0: int, y0: int, x1: int, y1: int,
    shop_kind: str, bay_idx: int, rng: random.Random,
    mid: int, s_id: int, s_thresh: int,
):
    """Paint clean, colorful comical Hong Kong storefront art into a glass bay (zero extra triangles)."""
    w = x1 - x0
    h = y1 - y0
    if shop_kind == "auto":
        shop_kind = ["cafe", "bakery", "pharmacy", "shutter_cat"][bay_idx % 4]

    if shop_kind == "shutter_cat" and (bay_idx % 3 == 2):
        # Closed corrugated roll-up shutter with a cute orange HK shop cat!
        d_alb.rectangle([x0, y0, x1, y1], fill=(138, 142, 146))
        d_pbr.rectangle([x0, y0, x1, y1], fill=(f255(0.45), f255(0.55), 0))
        d_meta.rectangle([x0, y0, x1, y1], fill=(mid, 0, 0, 0))
        for sy in range(y0 + 2, y1 - 1, 3):
            d_alb.line([(x0, sy), (x1, sy)], fill=(108, 112, 118), width=1)
        # Cute stylized orange tabby cat silhouette at bottom-center
        cx = (x0 + x1) // 2
        cy = y1 - max(4, h // 5)
        r = max(3, min(w // 6, h // 6))
        d_alb.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(232, 148, 56))
        d_alb.polygon([(cx - r, cy - r), (cx - r // 2, cy - r * 2), (cx - 1, cy - r)], fill=(232, 148, 56))
        d_alb.polygon([(cx + 1, cy - r), (cx + r // 2, cy - r * 2), (cx + r, cy - r)], fill=(232, 148, 56))
        return

    # Warm cozy stylized interior backdrop (amber/cream/wood)
    palettes = {
        "cafe":     ((126, 78, 46),  (214, 158, 92), (186, 46, 52),  (250, 214, 108)),
        "bakery":   ((152, 102, 54), (236, 188, 116),(218, 86, 42),  (255, 232, 162)),
        "pharmacy": ((96, 128, 122), (206, 224, 214),(204, 42, 46),  (252, 232, 134)),
        "roast":    ((118, 56, 40),  (212, 136, 74), (196, 36, 38),  (255, 216, 110)),
    }
    bg_dark, bg_warm, accent_a, accent_b = palettes.get(shop_kind, palettes["cafe"])

    # Upper interior warm glow + lower counter silhouette
    counter_y = y0 + int(h * 0.64)
    d_alb.rectangle([x0, y0, x1, counter_y], fill=bg_warm)
    d_alb.rectangle([x0, counter_y, x1, y1], fill=bg_dark)

    # Cozy awning valence strip along top of glass
    aw_h = max(2, h // 8)
    stripe_w = max(3, w // 6)
    for idx_s, sx in enumerate(range(x0, x1, stripe_w)):
        col = accent_a if (idx_s % 2 == 0) else (246, 240, 228)
        d_alb.rectangle([sx, y0, min(x1, sx + stripe_w - 1), y0 + aw_h], fill=col)

    # Comical hanging menu stickers / promo posters on glass (Sticker-Bombed Glass)
    n_stickers = min(3, max(1, w // 12))
    for k in range(n_stickers):
        sw = max(4, min(10, w // 4))
        sh = max(5, min(12, h // 3))
        sx0 = x0 + 2 + int((w - sw - 4) * ((k + 0.5) / n_stickers))
        sy0 = y0 + aw_h + 2 + (k % 2) * 3
        st_col = accent_b if (k % 2 == 0) else accent_a
        d_alb.rectangle([sx0, sy0, sx0 + sw, min(counter_y - 2, sy0 + sh)], fill=st_col)
        d_emit.rectangle([sx0, sy0, sx0 + sw, min(counter_y - 2, sy0 + sh)], fill=mul_rgb(st_col, 0.45))

    # Hanging cozy warm pendant lamps
    lamp_y = y0 + aw_h + max(3, h // 7)
    for k in range(2):
        lx = x0 + int(w * (0.30 + 0.40 * k))
        d_alb.ellipse([lx - 2, lamp_y - 2, lx + 2, lamp_y + 2], fill=(255, 242, 190))
        d_emit.ellipse([lx - 2, lamp_y - 2, lx + 2, lamp_y + 2], fill=(255, 226, 148))


def _height_to_normal_rgb(hgt: Image.Image, strength: float = 1.2) -> Image.Image:
    h = np.asarray(hgt, dtype=np.float32) / 255.0
    p = np.pad(h, 1, mode="edge")
    tl, tc, tr = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    ml, mr = p[1:-1, :-2], p[1:-1, 2:]
    bl, bc, br = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]

    dx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl)
    dy = (bl + 2.0 * bc + br) - (tl + 2.0 * tc + tr)

    nx = -dx * strength
    ny = dy * strength
    nz = np.ones_like(h)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv_l) * 0.5 + 0.5, (ny * inv_l) * 0.5 + 0.5, (nz * inv_l) * 0.5 + 0.5], axis=-1)
    return Image.fromarray(np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8), mode="RGB")


def _pack_shelf(items: list[tuple[str, int, int]], max_w: int, pad: int = 4):
    """Simple deterministic shelf packer sorted by descending height."""
    ordered = sorted(items, key=lambda it: (-it[2], -it[1], it[0]))
    rects = {}
    x = pad
    y = pad
    row_h = 0
    used_w = 0
    for key, w, h in ordered:
        if x + w + pad > max_w:
            x = pad
            y += row_h + pad
            row_h = 0
        rects[key] = (x, y, w, h)
        x += w + pad
        used_w = max(used_w, x)
        row_h = max(row_h, h)
    used_h = y + row_h + pad
    return rects, used_w, used_h


def _next_pow2(v: int) -> int:
    p = 256
    while p < v and p < MAX_ATLAS_DIM:
        p *= 2
    return min(MAX_ATLAS_DIM, p)


def build_block_atlas_v3(block_name: str, target_ppm: float = 10.0) -> Path:
    manifest_path = ROOT / "tools/source/city/blocks" / f"{block_name}.json"
    manifest = json.loads(manifest_path.read_text())
    specs = {}
    for row in manifest["buildings"]:
        sp_path = ROOT / "tools/source/city/facades" / f"{row['id']}.json"
        specs[row["id"]] = json.loads(sp_path.read_text())

    # Try target_ppm and gracefully step down if needed so we NEVER exceed 4096x4096
    chosen_ppm = target_ppm
    chosen_pack = None
    for ppm in [target_ppm, 10.0, 8.0, 6.0, 5.0, 4.0]:
        if ppm > target_ppm:
            continue
        items = []
        side_dims = {}
        for row in manifest["buildings"]:
            bid = row["id"]
            sp = specs[bid]
            dims = sp.get("elevation_axes", {}).get("dimensions_m", [20.0, 20.0])
            w_ns = max(4.0, float(dims[0]))
            w_ew = max(4.0, float(dims[1]))
            h_m = max(3.0, float(row["height"]))

            # Swatches (compact 24x24 each)
            for sw_name in ("blank", "trim", "podium_trim", "roof", "duct", "soffit", "skirt"):
                items.append((f"{bid}:sw:{sw_name}", 24, 24))

            for sk in ("N", "S", "E", "W"):
                sdef = sp.get("sides", {}).get(sk, {"blank_swatch": True})
                if sdef.get("blank_swatch"):
                    continue
                wm = w_ns if sk in ("N", "S") else w_ew
                pw = max(32, min(1024, int(round(wm * ppm))))
                ph = max(32, min(1024, int(round(h_m * ppm))))
                items.append((f"{bid}:side:{sk}", pw, ph))
                side_dims[(bid, sk)] = (wm, h_m)

        # Try 2048 width first for compactness, then 4096
        for try_w in (2048, 4096):
            rects, used_w, used_h = _pack_shelf(items, max_w=try_w, pad=4)
            if used_w <= MAX_ATLAS_DIM and used_h <= MAX_ATLAS_DIM:
                atlas_w = _next_pow2(used_w)
                atlas_h = _next_pow2(used_h)
                if atlas_w <= MAX_ATLAS_DIM and atlas_h <= MAX_ATLAS_DIM:
                    chosen_ppm = ppm
                    chosen_pack = (rects, atlas_w, atlas_h, side_dims)
                    break
        if chosen_pack is not None:
            break

    if chosen_pack is None:
        raise RuntimeError(f"Could not pack {block_name} within hard cap {MAX_ATLAS_DIM}x{MAX_ATLAS_DIM}")

    rects, atlas_w, atlas_h, side_dims = chosen_pack
    alb = Image.new("RGB", (atlas_w, atlas_h), (140, 136, 130))
    pbr = Image.new("RGB", (atlas_w, atlas_h), (215, 0, 0))
    meta = Image.new("RGBA", (atlas_w, atlas_h), (mat_id_u8("painted_concrete"), 0, 0, 0))
    hgt = Image.new("L", (atlas_w, atlas_h), 140)
    emit = Image.new("RGB", (atlas_w, atlas_h), (0, 0, 0))

    b_layout = {}
    for row in manifest["buildings"]:
        bid = row["id"]
        sp = specs[bid]
        sw = sp.get("swatches", {})
        sw_mats = sp.get("swatch_materials", {})
        default_mat = sp.get("default_material", "painted_concrete")

        sw_keys = {}
        sw_defaults = {
            "blank": ("#8f8a82", default_mat),
            "trim": ("#7d7972", default_mat),
            "podium_trim": ("#6d6a64", sw_mats.get("podium_trim", default_mat)),
            "roof": ("#8c887e", "painted_concrete"),
            "duct": ("#707478", "painted_concrete"),
            "soffit": ("#78756e", "painted_concrete"),
            "skirt": ("#524e4a", "painted_concrete"),
        }
        for sw_name, (col_def, mat_def) in sw_defaults.items():
            key = f"{bid}:sw:{sw_name}"
            col_hex = sw.get(sw_name, col_def)
            mat_name = sw_mats.get(sw_name, mat_def)
            _draw_swatch(alb, pbr, meta, hgt, rects[key], col_hex, mat_name)
            sw_keys[sw_name] = key

        sides_map = {}
        side_bays = {}
        for sk in ("N", "S", "E", "W"):
            sdef = sp.get("sides", {}).get(sk, {"blank_swatch": True})
            if sdef.get("blank_swatch"):
                sides_map[sk] = sw_keys["blank"]
            else:
                key = f"{bid}:side:{sk}"
                wm, hm = side_dims[(bid, sk)]
                has_sf = any(sk in sf.get("sides", []) for sf in sp.get("comical_shopfronts", []))
                ap_masks = [ap for ap in sp.get("ad_panels", []) if ap.get("side") == sk or sk in ap.get("sides", [])]
                _draw_side(bid, sk, sdef, alb, pbr, meta, hgt, emit, rects[key], wm, hm, chosen_ppm, has_3d_shopfront=has_sf, ad_panel_masks=ap_masks)
                sides_map[sk] = key
                # Record dominant upper-zone bay count for per-island integer-bay UV alignment
                dom_bay_m = 2.5
                for z in sdef.get("zones", []):
                    if z.get("style") not in ("blank", "louvre", "shopfront", "retail", "lobby") and z.get("bay_m"):
                        dom_bay_m = float(z["bay_m"])
                        break
                side_bays[sk] = [round(wm, 2), max(1, int(round(wm / max(dom_bay_m, 1.0))))]

        elev_axes = sp.get("elevation_axes") or {}
        b_layout[bid] = {
            "uv_mode": sp.get("uv_mode", "standard"),
            "podium_h": float(sp.get("podium_h", 5.0)),
            "angle_deg": float(elev_axes.get("angle_deg", 0.0) or 0.0),
            "elevation_axes": sp.get("elevation_axes"),
            "swatches": sw_keys,
            "sides": sides_map,
            "side_bays": side_bays,
        }

    nrm = _height_to_normal_rgb(hgt, strength=1.15)

    out_dir = ROOT / "assets/city/facades"
    out_dir.mkdir(parents=True, exist_ok=True)
    alb_p = out_dir / f"{block_name}_albedo.png"
    pbr_p = out_dir / f"{block_name}_pbr.png"
    meta_p = out_dir / f"{block_name}_meta.png"
    nrm_p = out_dir / f"{block_name}_normal.png"
    emit_p = out_dir / f"{block_name}_emit_color.png"
    layout_p = out_dir / f"{block_name}_atlas.json"

    alb.save(alb_p)
    pbr.save(pbr_p)
    meta.save(meta_p)
    nrm.save(nrm_p)
    emit.save(emit_p)

    # Convert pixel rects (PIL top-left origin) to normalized Blender UV rects [u0, v0, u1, v1]
    # where v0 is bottom (ground z=0) and v1 is top (roof z=height_m), inset by 0.5 px to prevent bleed
    uv_rects = {}
    for k, (rx, ry, rw, rh) in rects.items():
        u0 = (rx + 0.5) / atlas_w
        u1 = (rx + rw - 0.5) / atlas_w
        v0 = 1.0 - (ry + rh - 0.5) / atlas_h
        v1 = 1.0 - (ry + 0.5) / atlas_h
        uv_rects[k] = [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)]

    layout = {
        "workflow_version": 3,
        "block": block_name,
        "ppm": chosen_ppm,
        "width": atlas_w,
        "height": atlas_h,
        "albedo": str(alb_p.relative_to(ROOT)),
        "pbr": str(pbr_p.relative_to(ROOT)),
        "meta": str(meta_p.relative_to(ROOT)),
        "normal": str(nrm_p.relative_to(ROOT)),
        "emit_color": str(emit_p.relative_to(ROOT)),
        "rects": uv_rects,
        "buildings": b_layout,
    }
    layout_p.write_text(json.dumps(layout, indent=2) + "\n")
    print(f"[v3 atlas] {block_name}: {atlas_w}x{atlas_h} @ {chosen_ppm} px/m ({len(rects)} rects) -> {layout_p.relative_to(ROOT)}")
    return layout_p


def main():
    ap = argparse.ArgumentParser(description="Build compact v3 facade atlas for a block")
    ap.add_argument("block", help="Block name (e.g. block_5_2)")
    ap.add_argument("--ppm", type=float, default=10.0, help="Target pixels per meter (auto-fits <=4096)")
    args = ap.parse_args()
    build_block_atlas_v3(args.block, target_ppm=args.ppm)


if __name__ == "__main__":
    main()
