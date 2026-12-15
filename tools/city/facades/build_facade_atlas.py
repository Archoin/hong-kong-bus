#!/usr/bin/env python3
"""Generate crisp, dirt-free parametric/vector per-block PBR facade atlases from building specs.

Layer 1 capabilities:
  - Albedo (sRGB), PBR packed (R=roughness, G=metallic, B=emit_mask),
    Night Emit Color (sRGB), and baked Tangent-Space Normal Map (Linear RGB)
  - Architectural glass depth: top/left recess reveal shadows, vertical sky-to-interior
    gradient, subtle clean diagonal reflection sheen, varied interior blinds/shelves
  - Clean architectural micro-materiality (never dirty): ceramic mosaic tile shimmer,
    brushed anodized metal sheen, ashlar granite/limestone blockwork
  - Crisp bilingual Traditional Chinese + English HK shopfront fascias & podium building titles
    rasterized locally with macOS STHeiti (font is not redistributed)

Reads:
  tools/source/city/blocks/<block>.json
  tools/source/city/facades/<BID>.json

Writes:
  assets/city/facades/<block>_albedo.png
  assets/city/facades/<block>_pbr.png
  assets/city/facades/<block>_emit_color.png
  assets/city/facades/<block>_normal.png
  assets/city/facades/<block>_atlas.json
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

MATERIAL_PRESETS = {
    "brushed_aluminum": {"wall_rough": 0.25, "wall_metal": 0.86, "material_tex": "metal"},
    "anodized_bronze": {"wall_rough": 0.28, "wall_metal": 0.82, "material_tex": "metal"},
    "polished_granite": {"wall_rough": 0.22, "wall_metal": 0.06, "material_tex": "stone"},
    "ceramic_tile": {"wall_rough": 0.50, "wall_metal": 0.0, "material_tex": "tile"},
    "red_brick": {"wall_rough": 0.78, "wall_metal": 0.0, "material_tex": "brick"},
    "matte_concrete": {"wall_rough": 0.88, "wall_metal": 0.0},
    "plaster": {"wall_rough": 0.86, "wall_metal": 0.0},
}

_BRANDS_CACHE = None


def get_hk_shops() -> list[dict]:
    global _BRANDS_CACHE
    if _BRANDS_CACHE is None:
        _BRANDS_CACHE = json.loads((ROOT / "tools/source/city/facades/hk_brands.json").read_text())
    return _BRANDS_CACHE["shops"]


_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_cjk_font(size: int, style: str = "heiti"):
    size = max(8, int(round(size)))
    key = (style, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    pools = {
        "songti": [
            ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),
            ("/System/Library/Fonts/ヒラギノ明朝 ProN.ttc", 2),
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
                try:
                    f = ImageFont.truetype(p, size)
                    _FONT_CACHE[key] = f
                    return f
                except Exception:
                    pass
    return ImageFont.load_default()


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.strip().lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def clamp_rgb(c) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(round(v)))) for v in c)


def mul_rgb(c, f: float) -> tuple[int, int, int]:
    return clamp_rgb((c[0] * f, c[1] * f, c[2] * f))


def lerp_rgb(a, b, t: float) -> tuple[int, int, int]:
    return clamp_rgb((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))


def f255(v: float) -> int:
    return max(0, min(255, int(round(v * 255.0))))


class SurfaceCanvas:
    """Draws synchronized Albedo, PBR (R=rough, G=metal, B=emit_mask), Emit Color, and Heightmap."""

    def __init__(self, w: int, h: int, bg_rgb, rough=0.86, metal=0.0, height_val=140):
        self.w = max(4, int(w))
        self.h = max(4, int(h))
        self.albedo = Image.new("RGB", (self.w, self.h), bg_rgb)
        self.pbr = Image.new("RGB", (self.w, self.h), (f255(rough), f255(metal), 0))
        self.emit = Image.new("RGB", (self.w, self.h), (0, 0, 0))
        self.height = Image.new("L", (self.w, self.h), int(height_val))
        self.da = ImageDraw.Draw(self.albedo)
        self.dp = ImageDraw.Draw(self.pbr)
        self.de = ImageDraw.Draw(self.emit)
        self.dh = ImageDraw.Draw(self.height)

    def rect(self, x0, y0, x1, y1, rgb, rough=None, metal=None, emit_mask=None, emit_rgb=None, h_val=None):
        ix0, iy0 = int(round(x0)), int(round(y0))
        ix1, iy1 = int(round(x1)), int(round(y1))
        if ix1 <= ix0 or iy1 <= iy0:
            return
        self.da.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=rgb)
        if rough is not None or metal is not None or emit_mask is not None:
            r = f255(0.85 if rough is None else rough)
            m = f255(0.0 if metal is None else metal)
            e = f255(0.0 if emit_mask is None else emit_mask)
            self.dp.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=(r, m, e))
        if emit_rgb is not None:
            self.de.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=emit_rgb)
        if h_val is not None:
            self.dh.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=max(0, min(255, int(h_val))))

    def line_h(self, y, x0, x1, rgb, thickness=1, rough=0.82, metal=0.0, h_val=None):
        self.rect(x0, y, x1, y + thickness, rgb, rough=rough, metal=metal, emit_mask=0.0, emit_rgb=(0, 0, 0), h_val=h_val)

    def line_v(self, x, y0, y1, rgb, thickness=1, rough=0.82, metal=0.0, h_val=None):
        self.rect(x, y0, x + thickness, y1, rgb, rough=rough, metal=metal, emit_mask=0.0, emit_rgb=(0, 0, 0), h_val=h_val)

    def glass_pane(self, x0, y0, x1, y1, glass_rgb, rough, metal, em, emit_rgb, rng: random.Random, is_shop: bool = False, shop_kind: str = "retail"):
        """Draw an architectural glass pane with top reveal shadow, clean sky gradient,
        optional tidy blinds/vivid HK retail interior depth, and recessed height."""
        ix0, iy0 = int(round(x0)), int(round(y0))
        ix1, iy1 = int(round(x1)), int(round(y1))
        pw, ph = ix1 - ix0, iy1 - iy0
        if pw <= 1 or ph <= 1:
            return
        self.dp.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=(f255(rough), f255(metal), f255(em)))
        self.dh.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=55)

        sky_tint = (156, 192, 218) if not is_shop else (138, 152, 162)
        top_col = lerp_rgb(glass_rgb, sky_tint, 0.30 if not is_shop else 0.14)
        bot_col = mul_rgb(glass_rgb, 0.72 if not is_shop else 0.58)

        bands = min(ph, 8)
        for bi in range(bands):
            by0 = iy0 + int(bi * ph / bands)
            by1 = iy0 + int((bi + 1) * ph / bands)
            if by1 <= by0:
                continue
            t = bi / max(1, bands - 1)
            col = lerp_rgb(top_col, bot_col, t)
            self.da.rectangle([ix0, by0, ix1 - 1, by1 - 1], fill=col)

        if is_shop:
            # Bright warm HK interior lighting + vivid trade-specific window detail (clean, not dirty)
            ceil_h = max(2, int(ph * 0.18))
            self.da.rectangle([ix0 + 1, iy0 + 2, ix1 - 2, iy0 + ceil_h], fill=lerp_rgb(top_col, (255, 232, 185), 0.55))
            shelf_y = iy0 + int(ph * 0.60)
            self.da.rectangle([ix0 + 1, shelf_y, ix1 - 2, iy1 - 1], fill=lerp_rgb(bot_col, (118, 92, 68), 0.52))
            if shop_kind == "exchange" and pw >= 12 and ph >= 14:
                # Iconic HK money-changer glowing red/yellow LED rate board inside window!
                bx0 = ix0 + max(2, pw // 6)
                bx1 = ix1 - max(2, pw // 6)
                by0 = iy0 + int(ph * 0.24)
                by1 = iy0 + int(ph * 0.56)
                self.da.rectangle([bx0, by0, bx1, by1], fill=(32, 24, 24), outline=(230, 180, 50))
                for ry in range(by0 + 2, by1 - 1, 3):
                    self.da.line([(bx0 + 2, ry), (bx1 - 2, ry)], fill=(255, 196, 48))
                if em > 0.05:
                    self.de.rectangle([bx0, by0, bx1, by1], fill=(255, 185, 65))
            elif shop_kind in ("seafood", "herbs") and pw >= 10 and ph >= 14:
                # Clean rows of glass display jars / warm red/gold packaging
                jar_y0 = iy0 + int(ph * 0.34)
                jar_y1 = iy0 + int(ph * 0.56)
                for jx in range(ix0 + 3, ix1 - 4, max(4, pw // 5)):
                    self.da.rectangle([jx, jar_y0, jx + 2, jar_y1], fill=(212, 178, 118))
            elif shop_kind == "cafe" and pw >= 12 and ph >= 14:
                # Warm golden HK cha chaan teng interior glow + hanging lamps
                for lx in (ix0 + pw // 3, ix0 + (2 * pw) // 3):
                    self.da.ellipse([lx - 2, iy0 + int(ph * 0.20), lx + 2, iy0 + int(ph * 0.30)], fill=(255, 224, 140))
        else:
            r = rng.random()
            if r < 0.28 and ph >= 8:
                bh = max(2, int(ph * rng.uniform(0.24, 0.44)))
                blind_col = lerp_rgb(top_col, (224, 220, 210), 0.40)
                self.da.rectangle([ix0 + 1, iy0 + 1, ix1 - 2, iy0 + bh], fill=blind_col)
                self.da.line([(ix0 + 1, iy0 + bh), (ix1 - 2, iy0 + bh)], fill=mul_rgb(blind_col, 0.75))
            elif r < 0.52 and pw >= 6 and ph >= 6:
                glint = lerp_rgb(top_col, (224, 238, 250), 0.30)
                self.da.polygon(
                    [(ix0 + 1, iy0 + 1), (ix0 + max(2, pw // 2), iy0 + 1), (ix0 + 1, iy0 + max(2, ph // 2))],
                    fill=glint,
                )

        sh_top = max(1, min(3, int(round(ph * 0.12))))
        sh_left = max(1, min(2, int(round(pw * 0.08))))
        self.da.rectangle([ix0, iy0, ix1 - 1, iy0 + sh_top - 1], fill=mul_rgb(glass_rgb, 0.48))
        self.da.rectangle([ix0, iy0, ix0 + sh_left - 1, iy1 - 1], fill=mul_rgb(glass_rgb, 0.62))

        if em > 0.01 and emit_rgb != (0, 0, 0):
            ebands = min(ph, 5)
            for bi in range(ebands):
                by0 = iy0 + int(bi * ph / ebands)
                by1 = iy0 + int((bi + 1) * ph / ebands)
                if by1 <= by0:
                    continue
                grad = 1.0 - 0.32 * (bi / max(1, ebands - 1))
                self.de.rectangle([ix0, by0, ix1 - 1, by1 - 1], fill=mul_rgb(emit_rgb, grad))
        else:
            self.de.rectangle([ix0, iy0, ix1 - 1, iy1 - 1], fill=(0, 0, 0))


def pick_night_room(rng: random.Random, kind: str, lit_prob: float) -> tuple[float, tuple[int, int, int]]:
    if rng.random() > lit_prob:
        return (0.0, (0, 0, 0))
    intensity = rng.uniform(0.35, 0.95)
    if kind in ("curtain_wall", "ribbon", "office"):
        pal = [(255, 240, 210), (225, 240, 255), (255, 224, 178), (240, 246, 255)]
    elif kind == "shopfront":
        pal = [(255, 214, 148), (255, 230, 185), (220, 236, 250)]
        intensity *= 0.65
    elif kind in ("heritage_arcade", "arched"):
        pal = [(255, 206, 126), (255, 222, 152), (255, 192, 108)]
        intensity *= 0.72
    else:
        pal = [(255, 214, 150), (255, 232, 185), (218, 236, 255), (255, 198, 128)]
    base = rng.choice(pal)
    return (intensity, mul_rgb(base, intensity))


def draw_panel_seams(cv: SurfaceCanvas, x0, y0, x1, y1, base_rgb, dx_px, dy_px, rough=0.85, metal=0.0, strength=0.08):
    seam = mul_rgb(base_rgb, 1.0 - strength)
    hi = mul_rgb(base_rgb, 1.0 + strength * 0.45)
    if dx_px >= 6:
        x = x0 + dx_px
        while x < x1 - 2:
            cv.line_v(x, y0, y1, seam, thickness=1, rough=min(1.0, rough + 0.05), metal=metal * 0.7, h_val=116)
            cv.line_v(x + 1, y0, y1, hi, thickness=1, rough=rough, metal=metal, h_val=146)
            x += dx_px
    if dy_px >= 6:
        y = y0 + dy_px
        while y < y1 - 2:
            cv.line_h(y, x0, x1, seam, thickness=1, rough=min(1.0, rough + 0.05), metal=metal * 0.7, h_val=116)
            cv.line_h(y + 1, x0, x1, hi, thickness=1, rough=rough, metal=metal, h_val=146)
            y += dy_px


def apply_clean_material_texture(cv: SurfaceCanvas, x0, y0, x1, y1, base_rgb, kind: str, ppm: float, rough: float, metal: float, rng: random.Random):
    """Add crisp, clean architectural micro-materiality (never dirt/grime)."""
    ix0, iy0 = max(0, int(round(x0))), max(0, int(round(y0)))
    ix1, iy1 = min(cv.w, int(round(x1))), min(cv.h, int(round(y1)))
    if ix1 - ix0 < 8 or iy1 - iy0 < 8:
        return

    if kind == "tile":
        # Clean HK ceramic tile grid: subtle 2.5% per-tile brightness variation + faint grout
        tw = max(4, int(round(0.45 * ppm)))
        th = max(4, int(round(0.32 * ppm)))
        y = iy0
        while y < iy1:
            x = ix0
            while x < ix1:
                v = rng.uniform(0.972, 1.028)
                cv.da.rectangle([x, y, min(ix1, x + tw) - 1, min(iy1, y + th) - 1], fill=mul_rgb(base_rgb, v))
                x += tw
            cv.dh.line([(ix0, y), (ix1 - 1, y)], fill=130)
            y += th
    elif kind == "stone":
        # Clean ashlar stone/granite courses with crisp staggered joints
        sh = max(6, int(round(0.55 * ppm)))
        sw = max(12, int(round(1.35 * ppm)))
        row = 0
        y = iy0
        while y < iy1:
            x = ix0 - (sw // 2 if row % 2 else 0)
            while x < ix1:
                v = rng.uniform(0.955, 1.04)
                bx0, bx1 = max(ix0, x), min(ix1, x + sw)
                by1 = min(iy1, y + sh)
                if bx1 > bx0 and by1 > y:
                    cv.da.rectangle([bx0, y, bx1 - 1, by1 - 1], fill=mul_rgb(base_rgb, v))
                    cv.dh.line([(bx0, y), (bx1 - 1, y)], fill=120)
                    cv.dh.line([(bx0, y), (bx0, by1 - 1)], fill=122)
                x += sw
            y += sh
            row += 1
    elif kind == "brick":
        # Clean stylized Edwardian Flemish-bond brickwork (crisp, zero dirt)
        bh = max(3, int(round(0.16 * ppm)))
        bw = max(6, int(round(0.38 * ppm)))
        mortar = lerp_rgb(base_rgb, (214, 206, 194), 0.36)
        row = 0
        y = iy0
        while y < iy1:
            x = ix0 - (bw // 2 if row % 2 else 0)
            by1 = min(iy1, y + bh)
            while x < ix1:
                bx0 = max(ix0, x)
                bx1 = min(ix1, x + bw)
                if bx1 > bx0 and by1 > y:
                    v = rng.uniform(0.945, 1.055)
                    cv.da.rectangle([bx0, y, bx1 - 1, by1 - 1], fill=mul_rgb(base_rgb, v))
                    cv.da.line([(bx0, y), (bx0, by1 - 1)], fill=mortar)
                    cv.dh.line([(bx0, y), (bx0, by1 - 1)], fill=124)
                x += bw
            cv.da.line([(ix0, y), (ix1 - 1, y)], fill=mortar)
            cv.dh.line([(ix0, y), (ix1 - 1, y)], fill=120)
            y += bh
            row += 1
    elif kind == "metal":
        # Sleek brushed anodized aluminum panels with unmistakable architectural metallic sheen & recessed joints
        pw = max(14, int(round(2.2 * ppm)))
        ph = max(10, int(round(1.5 * ppm)))
        y = iy0
        while y < iy1:
            x = ix0
            while x < ix1:
                bx1 = min(ix1, x + pw)
                by1 = min(iy1, y + ph)
                v = rng.uniform(0.955, 1.045)
                col_top = mul_rgb(base_rgb, v * 1.07)
                col_bot = mul_rgb(base_rgb, v * 0.92)
                mid_y = (y + by1) // 2
                cv.da.rectangle([x, y, bx1 - 1, max(y, mid_y - 1)], fill=col_top)
                cv.da.rectangle([x, mid_y, bx1 - 1, by1 - 1], fill=col_bot)
                # Subtle brushed roughness variation per cladding cassette (0.20..0.30) catches directional reflections
                r_panel = max(0.16, min(0.38, rough * rng.uniform(0.82, 1.18)))
                cv.dp.rectangle([x, y, bx1 - 1, by1 - 1], fill=(f255(r_panel), f255(metal), 0))
                cv.dh.rectangle([x, y, bx1 - 1, by1 - 1], outline=98)
                cv.da.rectangle([x, y, bx1 - 1, by1 - 1], outline=mul_rgb(base_rgb, 0.72))
                x += pw
            y += ph


def draw_signboard_text(
    cv: SurfaceCanvas, x0, y0, x1, y1, zh_text: str, en_text: str, text_rgb,
    bg_rgb=None, emit_glow: bool = False, font_style: str = "songti",
    border_rgb=None, style: str = "fascia", accent_rgb=None,
):
    """Render vivid Hong Kong architectural signage (shop fascia, metallic 3D building title, or granite gold plaque)."""
    ix0, iy0, ix1, iy1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    w, h = ix1 - ix0, iy1 - iy0
    if w < 18 or h < 10:
        return

    if style == "granite_gold":
        bg = bg_rgb or (34, 30, 32)
        cv.rect(ix0, iy0, ix1, iy1, bg, rough=0.20, metal=0.06, h_val=166)
        cv.da.rectangle([ix0 + 2, iy0 + 2, ix1 - 3, iy1 - 3], outline=text_rgb, width=1)
        text_metal, text_rough, text_h = 0.90, 0.22, 232
    elif style == "metallic_3d":
        if bg_rgb is not None:
            cv.rect(ix0, iy0, ix1, iy1, bg_rgb, rough=0.24, metal=0.86, h_val=152)
        text_metal, text_rough, text_h = 0.94, 0.18, 240
    else:
        if bg_rgb is not None:
            cv.rect(ix0, iy0, ix1, iy1, bg_rgb, rough=0.30, metal=0.14, h_val=168)
        if border_rgb is not None:
            cv.da.rectangle([ix0 + 2, iy0 + 2, ix1 - 3, iy1 - 3], outline=border_rgb, width=1)
        if accent_rgb is not None and emit_glow:
            # Subtle glowing neon trim bar along top & bottom edge of vivid HK fascia
            cv.da.line([(ix0 + 2, iy0 + 1), (ix1 - 3, iy0 + 1)], fill=accent_rgb, width=2)
            cv.de.line([(ix0 + 2, iy0 + 1), (ix1 - 3, iy0 + 1)], fill=accent_rgb, width=2)
            cv.de.line([(ix0 + 2, iy1 - 2), (ix1 - 3, iy1 - 2)], fill=accent_rgb, width=1)
        text_metal, text_rough, text_h = 0.20, 0.28, 200

    # Fit Chinese line on upper ~60% and English subtitle on lower ~35%
    zh_sz = max(9, min(int(h * (0.56 if en_text else 0.72)), int(w / max(2, len(zh_text) * 1.12))))
    f_zh = get_cjk_font(zh_sz, style=font_style)
    bb = cv.da.textbbox((0, 0), zh_text, font=f_zh)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = ix0 + max(2, (w - tw) // 2) - bb[0]
    ty = iy0 + max(1, int((h * (0.58 if en_text else 1.0) - th) * 0.5)) - bb[1]
    # Crisp cast shadow for embossed 3D lettering
    cv.da.text((tx + 1, ty + 1), zh_text, fill=mul_rgb(text_rgb, 0.28), font=f_zh)
    cv.da.text((tx, ty), zh_text, fill=text_rgb, font=f_zh)
    cv.dh.text((tx, ty), zh_text, fill=text_h, font=f_zh)
    # Write metallic/roughness onto the embossed lettering pixels
    cv.dp.text((tx, ty), zh_text, fill=(f255(text_rough), f255(text_metal), f255(0.85 if emit_glow else 0.0)), font=f_zh)
    if emit_glow:
        if style == "metallic_3d":
            halo_col = (255, 235, 190)
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                cv.de.text((tx + ox, ty + oy), zh_text, fill=halo_col, font=f_zh)
            cv.de.text((tx, ty), zh_text, fill=(210, 195, 165), font=f_zh)
        else:
            cv.de.text((tx, ty), zh_text, fill=lerp_rgb(text_rgb, (255, 255, 255), 0.22), font=f_zh)

    if en_text and h >= 18:
        en_sz = max(7, min(int(h * 0.24), int(w / max(6, len(en_text) * 0.58))))
        f_en = get_cjk_font(en_sz, style="en")
        bb2 = cv.da.textbbox((0, 0), en_text, font=f_en)
        tw2, th2 = bb2[2] - bb2[0], bb2[3] - bb2[1]
        if tw2 <= w - 4:
            tx2 = ix0 + (w - tw2) // 2 - bb2[0]
            ty2 = iy0 + int(h * 0.64) + max(0, int((h * 0.32 - th2) * 0.5)) - bb2[1]
            cv.da.text((tx2, ty2), en_text, fill=text_rgb, font=f_en)
            cv.dh.text((tx2, ty2), en_text, fill=text_h - 10, font=f_en)
            if emit_glow:
                em_en = (235, 215, 175) if style == "metallic_3d" else mul_rgb(text_rgb, 0.88)
                cv.de.text((tx2, ty2), en_text, fill=em_en, font=f_en)


def render_zone(cv: SurfaceCanvas, zone: dict, span_m: float, total_h_m: float, ppm: float, rng: random.Random):
    z0 = max(0.0, float(zone.get("z0", 0.0)))
    z1 = min(total_h_m, float(zone.get("z1", total_h_m)))
    if z1 <= z0 + 0.05:
        return

    def z_to_y(z_m: float) -> float:
        return (total_h_m - z_m) * ppm

    W = cv.w
    yt = z_to_y(z1)
    yb = z_to_y(z0)
    kind = zone.get("style", "blank")
    preset = MATERIAL_PRESETS.get(zone.get("material", ""), {})
    wall_rgb = hex_rgb(zone.get("wall", "#c4bfb4"))
    wall_rough = float(zone.get("wall_rough", preset.get("wall_rough", 0.85)))
    wall_metal = float(zone.get("wall_metal", preset.get("wall_metal", 0.0)))
    glass_rgb = hex_rgb(zone.get("glass", "#243642"))
    glass_rough = float(zone.get("glass_rough", 0.06))
    glass_metal = float(zone.get("glass_metal", 0.16))
    frame_rgb = hex_rgb(zone.get("frame", "#50565c"))
    frame_rough = float(zone.get("frame_rough", 0.38))
    frame_metal = float(zone.get("frame_metal", 0.42))
    trim_rgb = hex_rgb(zone.get("trim", zone.get("wall", "#d6d1c7")))
    lit_prob = float(zone.get("lit_prob", 0.45))

    u_start_frac = float(zone.get("u0_frac", 0.0))
    u_end_frac = float(zone.get("u1_frac", 1.0))
    zx0 = W * u_start_frac
    zx1 = W * u_end_frac
    zone_span_m = span_m * (u_end_frac - u_start_frac)

    # Fill base wall
    cv.rect(zx0, yt, zx1, yb, wall_rgb, rough=wall_rough, metal=wall_metal, emit_mask=0.0, emit_rgb=(0, 0, 0), h_val=140)

    # Clean architectural micro-materiality (tile / stone / metal)
    mat_tex = zone.get("material_tex", preset.get("material_tex"))
    if mat_tex:
        apply_clean_material_texture(cv, zx0, yt, zx1, yb, wall_rgb, mat_tex, ppm, wall_rough, wall_metal, rng)

    # Optional horizontal architectural cladding stripes
    if zone.get("stripe_color") and float(zone.get("stripe_h_m", 0.0)) > 0:
        scol = hex_rgb(zone["stripe_color"])
        sh_px = max(2.0, float(zone["stripe_h_m"]) * ppm)
        pitch_px = max(sh_px * 1.5, float(zone.get("stripe_pitch_m", float(zone["stripe_h_m"]) * 2.0)) * ppm)
        sy = yt
        while sy < yb - 1:
            cv.rect(zx0, sy, zx1, min(yb, sy + sh_px), scol, rough=wall_rough, metal=wall_metal, h_val=146)
            sy += pitch_px

    # Optional architectural panel seams
    seam_w = float(zone.get("seam_w_m", 0.0))
    seam_h = float(zone.get("seam_h_m", 0.0))
    if seam_w > 0 or seam_h > 0:
        draw_panel_seams(
            cv, zx0, yt, zx1, yb, wall_rgb,
            seam_w * ppm if seam_w > 0 else 0,
            seam_h * ppm if seam_h > 0 else 0,
            rough=wall_rough, metal=wall_metal,
            strength=float(zone.get("seam_strength", 0.08)),
        )

    # Optional alternating horizontal cream-granite & brick corner quoins (Edwardian heritage)
    if zone.get("quoins"):
        qcol = hex_rgb(zone.get("quoin_color", "#e4ded0"))
        qh_px = max(3.0, float(zone.get("quoin_band_h_m", 0.55)) * ppm)
        qy = yt
        qi = 0
        while qy < yb - 1:
            if qi % 2 == 0:
                cv.rect(zx0, qy, zx1, min(yb, qy + qh_px), qcol, rough=0.58, metal=0.04, h_val=192)
            qy += qh_px
            qi += 1

    if kind == "blank":
        pass

    elif kind == "vent_grille":
        # Sculpted infrastructure ventilation grille (circular or rectangular dark louvers in stone bezel)
        shape_k = zone.get("shape", "circle")
        bezel_rgb = hex_rgb(zone.get("bezel_color", "#d8cfb8"))
        slat_rgb = hex_rgb(zone.get("slat_color", "#262b30"))
        pad_x = (zx1 - zx0) * float(zone.get("pad_x", 0.08))
        pad_y = (yb - yt) * float(zone.get("pad_y", 0.08))
        gx0, gy0, gx1, gy1 = int(round(zx0 + pad_x)), int(round(yt + pad_y)), int(round(zx1 - pad_x)), int(round(yb - pad_y))
        if gx1 > gx0 + 6 and gy1 > gy0 + 6:
            if shape_k == "circle":
                cx_p = (gx0 + gx1) * 0.5
                cy_p = (gy0 + gy1) * 0.5
                rad = min(gx1 - gx0, gy1 - gy0) * 0.5
                bt = max(2.0, rad * 0.14)
                cv.da.ellipse([cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad], fill=bezel_rgb)
                cv.dp.ellipse([cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad], fill=(f255(0.62), f255(0.05), 0))
                cv.dh.ellipse([cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad], fill=215)
                ir = max(2.0, rad - bt)
                cv.da.ellipse([cx_p - ir, cy_p - ir, cx_p + ir, cy_p + ir], fill=slat_rgb)
                cv.dp.ellipse([cx_p - ir, cy_p - ir, cx_p + ir, cy_p + ir], fill=(f255(0.42), f255(0.45), 0))
                cv.dh.ellipse([cx_p - ir, cy_p - ir, cx_p + ir, cy_p + ir], fill=72)
                step = max(3, int(round(0.18 * ppm)))
                ly = int(cy_p - ir) + 2
                while ly < int(cy_p + ir) - 1:
                    dy = ly - cy_p
                    dx = math.sqrt(max(0.0, ir * ir - dy * dy))
                    if dx > 2:
                        cv.da.line([(cx_p - dx + 1, ly), (cx_p + dx - 1, ly)], fill=mul_rgb(slat_rgb, 1.75), width=1)
                        cv.dh.line([(cx_p - dx + 1, ly), (cx_p + dx - 1, ly)], fill=145, width=1)
                    ly += step
            else:
                cv.rect(gx0, gy0, gx1, gy1, bezel_rgb, rough=0.62, metal=0.05, h_val=190)
                bt = max(2, int(round(0.16 * ppm)))
                cv.rect(gx0 + bt, gy0 + bt, gx1 - bt, gy1 - bt, slat_rgb, rough=0.45, metal=0.42, h_val=78)
                step = max(3, int(round(0.18 * ppm)))
                for ly in range(gy0 + bt + 2, gy1 - bt - 1, step):
                    cv.line_h(ly, gx0 + bt + 1, gx1 - bt - 1, mul_rgb(slat_rgb, 1.65), thickness=1, rough=0.45, metal=0.42, h_val=145)

    elif kind == "heritage_arcade":
        # Edwardian red-brick & cream-granite radial voussoir arched arcade (e.g. Western Market)
        bay_m = float(zone.get("bay_m", 4.8))
        nbays = max(1, int(round(zone_span_m / bay_m)))
        bw = (zx1 - zx0) / nbays
        stone_rgb = hex_rgb(zone.get("stone_color", "#e5dfd0"))
        brick_rgb = hex_rgb(zone.get("brick_color", zone.get("wall", "#7f3632")))
        plinth_h = float(zone.get("plinth_h_m", 0.9)) * ppm
        pier_w = max(4.0, float(zone.get("pier_w_m", 0.65)) * ppm)
        arch_top_pad = float(zone.get("arch_top_pad_m", 0.45)) * ppm
        radial_stripes = bool(zone.get("radial_stripes", True))

        # Horizontal cream stone base plinth
        cv.rect(zx0, yb - plinth_h, zx1, yb, stone_rgb, rough=0.56, metal=0.04, h_val=175)

        for i in range(nbays):
            bx0 = zx0 + i * bw
            bx1 = bx0 + bw
            cx_a = (bx0 + bx1) * 0.5
            open_w = max(6.0, bw - pier_w)
            rad = open_w * 0.5
            ox0 = cx_a - rad
            ox1 = cx_a + rad
            arch_cy = min(yb - plinth_h - 4.0, yt + arch_top_pad + rad * 0.85)
            arch_ry = max(4.0, arch_cy - (yt + arch_top_pad))

            # Optional iconic Edwardian alternating radial red-brick / cream-granite voussoirs
            if radial_stripes:
                outer_rx = bw * 0.52
                outer_ry = max(arch_ry * 1.45, (arch_cy - yt) * 1.05)
                n_wedges = 11
                for wi in range(n_wedges):
                    a0 = math.pi + (wi / n_wedges) * math.pi
                    a1 = math.pi + ((wi + 1) / n_wedges) * math.pi
                    wcol = stone_rgb if wi % 2 == 0 else brick_rgb
                    poly = [
                        (cx_a + math.cos(a0) * rad * 0.92, arch_cy + math.sin(a0) * arch_ry * 0.92),
                        (cx_a + math.cos(a0) * outer_rx, max(yt, arch_cy + math.sin(a0) * outer_ry)),
                        (cx_a + math.cos(a1) * outer_rx, max(yt, arch_cy + math.sin(a1) * outer_ry)),
                        (cx_a + math.cos(a1) * rad * 0.92, arch_cy + math.sin(a1) * arch_ry * 0.92),
                    ]
                    cv.da.polygon(poly, fill=wcol)
                    cv.dh.polygon(poly, fill=198 if wi % 2 == 0 else 168)
                # Horizontal banded cream/brick piers below springing line
                py = arch_cy
                pi = 0
                sh_p = max(4.0, 0.48 * ppm)
                while py < yb - plinth_h:
                    pcol = stone_rgb if pi % 2 == 0 else brick_rgb
                    cv.rect(bx0, py, ox0, min(yb - plinth_h, py + sh_p), pcol, rough=0.62, h_val=182)
                    cv.rect(ox1, py, bx1, min(yb - plinth_h, py + sh_p), pcol, rough=0.62, h_val=182)
                    py += sh_p
                    pi += 1

            # Arched shopfront recess (dark bronze/wood surround + warm lit heritage window)
            em, ec = pick_night_room(rng, "heritage_arcade", min(0.95, lit_prob + 0.30))
            shop_glass = lerp_rgb(glass_rgb, (124, 96, 66), 0.30)
            # Rectangular lower opening + semicircular upper arch opening
            cv.rect(ox0, arch_cy, ox1, yb - plinth_h * 0.35, frame_rgb, rough=0.38, metal=0.35, h_val=95)
            ins = max(2.0, 0.14 * ppm)
            cv.glass_pane(ox0 + ins, arch_cy + ins, ox1 - ins, yb - plinth_h * 0.45, shop_glass, 0.06, 0.14, em, ec, rng, is_shop=True, shop_kind="cafe")
            # Arched fanlight glass
            cv.da.pieslice([ox0, arch_cy - arch_ry, ox1, arch_cy + arch_ry], 180, 360, fill=frame_rgb)
            cv.da.pieslice([ox0 + ins, arch_cy - arch_ry + ins, ox1 - ins, arch_cy + arch_ry - ins], 180, 360, fill=lerp_rgb(shop_glass, (220, 178, 118), 0.35))
            cv.dp.pieslice([ox0 + ins, arch_cy - arch_ry + ins, ox1 - ins, arch_cy + arch_ry - ins], 180, 360, fill=(f255(0.08), f255(0.14), f255(em)))
            cv.dh.pieslice([ox0 + ins, arch_cy - arch_ry + ins, ox1 - ins, arch_cy + arch_ry - ins], 180, 360, fill=60)
            if em > 0.05:
                cv.de.pieslice([ox0 + ins, arch_cy - arch_ry + ins, ox1 - ins, arch_cy + arch_ry - ins], 180, 360, fill=mul_rgb(ec, 0.85))
            # Crisp fanlight radial spokes & mullions
            for deg in (210, 240, 270, 300, 330):
                ang = math.radians(deg)
                cv.da.line([(cx_a, arch_cy), (cx_a + math.cos(ang) * rad, arch_cy + math.sin(ang) * arch_ry)], fill=frame_rgb, width=max(1, int(round(0.08 * ppm))))
            cv.line_h(arch_cy, ox0, ox1, frame_rgb, thickness=max(2, int(round(0.14 * ppm))), rough=0.38, metal=0.35, h_val=130)
            for mp in (0.33, 0.67):
                cv.line_v(ox0 + open_w * mp, arch_cy, yb - plinth_h * 0.45, frame_rgb, thickness=max(1, int(round(0.09 * ppm))), rough=0.38, metal=0.35, h_val=122)

    elif kind == "porthole":
        # Pressed aluminium panels, raised gasket, recessed circular pane.
        cols = int(zone["columns"])
        rows = int(zone["floors"])
        dx, dy = (zx1 - zx0) / cols, (yb - yt) / rows
        radius = min(dx * .44, dy * .42, zone["diameter_m"] * ppm * .5)
        for row in range(rows):
            y = yt + (row + .5) * dy
            for col in range(cols):
                x = zx0 + (col + .5) * dx
                intensity, tint = pick_night_room(rng, "office", lit_prob)
                for scale, color, rough, metal, height in (
                    (1.0, frame_rgb, .32, .6, 195),
                    (.91, (26, 34, 41), .53, .14, 118),
                    (.83, mul_rgb(glass_rgb, rng.uniform(.77, 1.18)), glass_rough, glass_metal, 52),
                ):
                    r = radius * scale
                    bounds = (x-r, y-r, x+r, y+r)
                    pane = scale == .83
                    cv.da.ellipse(bounds, fill=color)
                    cv.dp.ellipse(bounds, fill=(f255(rough), f255(metal), f255(intensity) if pane else 0))
                    cv.dh.ellipse(bounds, fill=height)
                    if pane:
                        cv.de.ellipse(bounds, fill=tint)
                        cv.da.arc(bounds, 204, 321, fill=lerp_rgb(color, frame_rgb, .25), width=1)
    elif kind == "arched":
        # Edwardian arched multi-pane heritage windows with cream stone architraves & keystones
        floor_h = float(zone.get("floor_h_m", 4.2))
        nfloors = max(1, int(round((z1 - z0) / floor_h)))
        actual_fh = (z1 - z0) / nfloors
        fh_px = actual_fh * ppm
        bay_m = float(zone.get("bay_m", 4.6))
        margin_m = float(zone.get("side_margin_m", 0.35))
        inner_x0 = zx0 + margin_m * ppm
        inner_x1 = zx1 - margin_m * ppm
        inner_w_m = max(1.0, zone_span_m - 2 * margin_m)
        nbays = max(1, int(round(inner_w_m / bay_m)))
        bw_px = (inner_x1 - inner_x0) / nbays
        stone_rgb = hex_rgb(zone.get("stone_color", "#e4ded0"))
        wx_pad = float(zone.get("win_x_pad", 0.16))
        wy0_f = float(zone.get("win_y0", 0.14))
        wy1_f = float(zone.get("win_y1", 0.84))
        sub_mullions = int(zone.get("sub_mullions", 2))

        for fl in range(nfloors):
            fy_bot = z_to_y(z0 + fl * actual_fh)
            fy_top = z_to_y(z0 + (fl + 1) * actual_fh)
            win_yt = fy_bot - wy1_f * fh_px
            win_yb = fy_bot - wy0_f * fh_px
            win_h = max(6.0, win_yb - win_yt)

            for b in range(nbays):
                bx0 = inner_x0 + b * bw_px
                bx1 = bx0 + bw_px
                wx0 = bx0 + bw_px * wx_pad
                wx1 = bx1 - bw_px * wx_pad
                ww = wx1 - wx0
                if ww <= 4:
                    continue
                cx_w = (wx0 + wx1) * 0.5
                arch_ry = min(ww * 0.42, win_h * 0.42)
                spring_y = win_yt + arch_ry

                # Cream granite arch surround + keystone
                rim = max(2.0, 0.22 * ppm)
                cv.da.pieslice([wx0 - rim, win_yt - rim, wx1 + rim, spring_y + arch_ry + rim], 180, 360, fill=stone_rgb)
                cv.dh.pieslice([wx0 - rim, win_yt - rim, wx1 + rim, spring_y + arch_ry + rim], 180, 360, fill=208)
                kw = max(2.0, 0.24 * ppm)
                cv.rect(cx_w - kw, win_yt - rim * 1.4, cx_w + kw, win_yt + rim * 0.8, mul_rgb(stone_rgb, 1.05), rough=0.55, h_val=232)

                # Dark frame + recessed glass
                em, ec = pick_night_room(rng, "arched", lit_prob)
                gcol = mul_rgb(glass_rgb, rng.uniform(0.90, 1.10))
                ins = max(1.0, 0.10 * ppm)
                cv.rect(wx0, spring_y, wx1, win_yb, frame_rgb, rough=frame_rough, metal=frame_metal, h_val=105)
                cv.glass_pane(wx0 + ins, spring_y, wx1 - ins, win_yb - ins, gcol, glass_rough, glass_metal, em, ec, rng)
                cv.da.pieslice([wx0, win_yt, wx1, spring_y + arch_ry], 180, 360, fill=frame_rgb)
                cv.da.pieslice([wx0 + ins, win_yt + ins, wx1 - ins, spring_y + arch_ry - ins], 180, 360, fill=lerp_rgb(gcol, (148, 178, 204), 0.24))
                cv.dp.pieslice([wx0 + ins, win_yt + ins, wx1 - ins, spring_y + arch_ry - ins], 180, 360, fill=(f255(glass_rough), f255(glass_metal), f255(em)))
                cv.dh.pieslice([wx0 + ins, win_yt + ins, wx1 - ins, spring_y + arch_ry - ins], 180, 360, fill=58)
                if em > 0.05:
                    cv.de.pieslice([wx0 + ins, win_yt + ins, wx1 - ins, spring_y + arch_ry - ins], 180, 360, fill=mul_rgb(ec, 0.85))

                # Crisp Edwardian dark mullions & transom
                cv.line_h(spring_y, wx0, wx1, frame_rgb, thickness=max(1, int(round(0.10 * ppm))), rough=frame_rough, metal=frame_metal, h_val=124)
                for sm in range(1, sub_mullions + 1):
                    mx = wx0 + sm * ww / (sub_mullions + 1)
                    cv.line_v(mx, win_yt + arch_ry * 0.25, win_yb, frame_rgb, thickness=max(1, int(round(0.08 * ppm))), rough=frame_rough, metal=frame_metal, h_val=122)

                # Projecting cream granite sill
                sill_t = max(2, int(round(0.18 * ppm)))
                cv.line_h(win_yb, wx0 - rim, wx1 + rim, stone_rgb, thickness=sill_t, rough=0.60, h_val=210)
                cv.line_h(win_yb + sill_t, wx0 - rim, wx1 + rim, mul_rgb(wall_rgb, 0.65), thickness=1, rough=0.88, h_val=118)

            # Optional horizontal cream stone belt course at floor top
            if zone.get("ledge", False):
                lt = max(2, int(round(0.28 * ppm)))
                cv.line_h(fy_top, zx0, zx1, stone_rgb, thickness=lt, rough=0.60, h_val=222)

    elif kind == "shopfront":
        bay_m = float(zone.get("bay_m", 4.6))
        nbays = max(1, int(round(zone_span_m / bay_m)))
        bw = (zx1 - zx0) / nbays
        fascia_h = float(zone.get("fascia_h_m", 1.35)) * ppm
        fascia_top_pad = float(zone.get("fascia_top_pad_m", 0.05)) * ppm
        fascia_colors = [hex_rgb(c) for c in zone.get("fascia_colors", [zone.get("fascia", "#383c42")])]
        custom_signs = zone.get("shop_signs", [])
        use_signs = bool(zone.get("bilingual_signs", True))
        plinth_h = float(zone.get("plinth_h_m", 0.32)) * ppm
        col_w = max(3.0, float(zone.get("pier_w_m", 0.52)) * ppm)
        awning_rgb = hex_rgb(zone.get("awning", "#d2cfc6"))
        hk_pool = list(get_hk_shops())
        rng.shuffle(hk_pool)
        used_zh = {cs["zh"] for cs in custom_signs if isinstance(cs, dict) and "zh" in cs}
        hk_pool = [sh for sh in hk_pool if sh["zh"] not in used_zh] + [sh for sh in hk_pool if sh["zh"] in used_zh]
        fallback_idx = 0

        for i in range(nbays):
            bx0 = zx0 + i * bw
            bx1 = bx0 + bw
            fy0 = yt + fascia_top_pad
            fy1 = fy0 + fascia_h
            shop_kind = "retail"
            pillar_txt = ""
            fcol = fascia_colors[i % len(fascia_colors)]
            fg_rgb = (255, 240, 185)
            accent_rgb = None
            font_st = "songti"
            sign_style = "fascia"

            if use_signs:
                if i < len(custom_signs):
                    cs = custom_signs[i]
                    if isinstance(cs, dict):
                        zh, en = cs["zh"], cs.get("en", "")
                        fcol, fg_rgb = hex_rgb(cs["bg"]), hex_rgb(cs["fg"])
                        accent_rgb = hex_rgb(cs["accent"]) if cs.get("accent") else None
                        font_st = cs.get("font", "songti")
                        shop_kind = cs.get("kind", "retail")
                        pillar_txt = cs.get("pillar", "")
                        sign_style = cs.get("style", "fascia")
                    else:
                        zh, en, bg_h, fg_h = cs
                        fcol, fg_rgb = hex_rgb(bg_h), hex_rgb(fg_h)
                else:
                    sh = hk_pool[fallback_idx % len(hk_pool)]
                    fallback_idx += 1
                    zh, en = sh["zh"], sh["en"]
                    fcol, fg_rgb = hex_rgb(sh["bg"]), hex_rgb(sh["fg"])
                    accent_rgb = hex_rgb(sh["accent"]) if sh.get("accent") else None
                    font_st = sh.get("font", "songti")
                    shop_kind = sh.get("kind", "retail")
                    pillar_txt = sh.get("pillar", "")

                draw_signboard_text(
                    cv, bx0 + 1, fy0, bx1 - 1, fy1, zh, en, fg_rgb,
                    bg_rgb=fcol, emit_glow=True, font_style=font_st,
                    border_rgb=fg_rgb, style=sign_style, accent_rgb=accent_rgb,
                )
            else:
                cv.rect(bx0 + 1, fy0, bx1 - 1, fy1, fcol, rough=wall_rough, metal=wall_metal, h_val=164)

            # Crisp awning/cornice line below fascia
            aw_t = max(2, int(round(0.18 * ppm)))
            cv.line_h(fy1, bx0, bx1, awning_rgb, thickness=aw_t, rough=0.52, metal=0.12, h_val=212)
            cv.line_h(fy1 + aw_t, bx0, bx1, mul_rgb(wall_rgb, 0.55), thickness=max(1, int(round(0.14 * ppm))), rough=0.88, h_val=120)

            ox0 = bx0 + col_w * 0.5
            ox1 = bx1 - col_w * 0.5
            oy0 = fy1 + aw_t + max(1.0, 0.08 * ppm)
            oy1 = yb - plinth_h

            # Classic HK vertical pillar plaque (柱牌) on left concrete column!
            if use_signs and pillar_txt and col_w >= 6 and (oy1 - oy0) >= 18:
                px0, px1 = bx0 + 1, ox0 - 1
                py0, py1 = oy0 + 3, min(oy1 - 4, oy0 + int((oy1 - oy0) * 0.72))
                if px1 - px0 >= 3 and py1 - py0 >= 12:
                    cv.rect(px0, py0, px1, py1, fcol, rough=0.32, metal=0.12, h_val=172)
                    cv.de.rectangle([int(px0), int(py0), int(px1) - 1, int(py1) - 1], fill=mul_rgb(fcol, 0.45))
                    cv.da.line([(int((px0 + px1) * 0.5), int(py0 + 2)), (int((px0 + px1) * 0.5), int(py1 - 2))], fill=fg_rgb, width=1)

            if ox1 > ox0 + 4 and oy1 > oy0 + 4:
                is_shutter = rng.random() < float(zone.get("shutter_prob", 0.14))
                if is_shutter:
                    sh_col = hex_rgb(zone.get("shutter", "#7c8085"))
                    cv.rect(ox0, oy0, ox1, oy1, sh_col, rough=0.42, metal=0.62, h_val=110)
                    ry = oy0 + 3
                    while ry < oy1 - 1:
                        cv.line_h(ry, ox0, ox1, mul_rgb(sh_col, 0.84), thickness=1, rough=0.45, metal=0.62, h_val=92)
                        ry += max(3, int(round(0.20 * ppm)))
                else:
                    cv.rect(ox0, oy0, ox1, oy1, frame_rgb, rough=frame_rough, metal=frame_metal, h_val=115)
                    ins = max(2.0, 0.12 * ppm)
                    em, ec = pick_night_room(rng, "shopfront", min(0.95, lit_prob + 0.42))
                    shop_glass = lerp_rgb(glass_rgb, (108, 94, 76), 0.24)
                    cv.glass_pane(ox0 + ins, oy0 + ins, ox1 - ins, oy1 - ins, shop_glass, 0.05, 0.14, em, ec, rng, is_shop=True, shop_kind=shop_kind)
                    npanes = max(2, int(round((ox1 - ox0) / (1.45 * ppm))))
                    for p in range(1, npanes):
                        mx = ox0 + p * (ox1 - ox0) / npanes
                        cv.line_v(mx, oy0, oy1, frame_rgb, thickness=max(1, int(round(0.08 * ppm))), rough=frame_rough, metal=frame_metal, h_val=115)
                    cv.line_h(oy0 + (oy1 - oy0) * 0.24, ox0, ox1, frame_rgb, thickness=max(1, int(round(0.08 * ppm))), rough=frame_rough, metal=frame_metal, h_val=115)
            # Clean stone/granite plinth at base
            cv.rect(bx0, yb - plinth_h, bx1, yb, mul_rgb(wall_rgb, 0.65), rough=0.55, metal=0.05, h_val=152)

    elif kind in ("curtain_wall", "ribbon", "punched", "paired", "slot", "louver"):
        floor_h = float(zone.get("floor_h_m", 3.2))
        nfloors = max(1, int(round((z1 - z0) / floor_h)))
        actual_fh = (z1 - z0) / nfloors
        fh_px = actual_fh * ppm
        bay_m = float(zone.get("bay_m", 2.4))
        margin_m = float(zone.get("side_margin_m", 0.35))
        inner_x0 = zx0 + margin_m * ppm
        inner_x1 = zx1 - margin_m * ppm
        inner_w_m = max(1.0, zone_span_m - 2 * margin_m)
        nbays = max(1, int(round(inner_w_m / bay_m)))
        bw_px = (inner_x1 - inner_x0) / nbays

        wy0_f = float(zone.get("win_y0", 0.22 if kind != "curtain_wall" else 0.06))
        wy1_f = float(zone.get("win_y1", 0.78 if kind != "curtain_wall" else 0.86))
        wx_pad = float(zone.get("win_x_pad", 0.14 if kind in ("punched", "paired") else (0.04 if kind == "curtain_wall" else 0.03)))
        sub_mullions = int(zone.get("sub_mullions", 1 if kind in ("ribbon", "curtain_wall") else 0))
        spandrel_rgb = hex_rgb(zone.get("spandrel", zone.get("wall", "#7a8086")))
        spandrel_rough = float(zone.get("spandrel_rough", wall_rough))
        spandrel_metal = float(zone.get("spandrel_metal", wall_metal))
        ledge = bool(zone.get("ledge", False))
        ledge_rgb = hex_rgb(zone.get("ledge_color", zone.get("trim", "#ddd7c8")))
        pilaster_every = int(zone.get("pilaster_every", 0))
        pilaster_w = float(zone.get("pilaster_w_m", 0.7)) * ppm
        pilaster_rgb = hex_rgb(zone.get("pilaster_color", zone.get("trim", "#9c885c")))
        pilaster_rough = float(zone.get("pilaster_rough", 0.42))
        pilaster_metal = float(zone.get("pilaster_metal", 0.25))

        for fl in range(nfloors):
            fy_bot = z_to_y(z0 + fl * actual_fh)
            fy_top = z_to_y(z0 + (fl + 1) * actual_fh)
            win_yt = fy_bot - wy1_f * fh_px
            win_yb = fy_bot - wy0_f * fh_px

            if kind in ("curtain_wall", "ribbon"):
                cv.rect(zx0, win_yb, zx1, fy_bot, spandrel_rgb, rough=spandrel_rough, metal=spandrel_metal, h_val=150)
                cv.rect(zx0, fy_top, zx1, win_yt, spandrel_rgb, rough=spandrel_rough, metal=spandrel_metal, h_val=150)
                # Subtle horizontal floor-band highlight along sill
                cv.line_h(win_yb, inner_x0, inner_x1, mul_rgb(spandrel_rgb, 1.12), thickness=max(1, int(round(0.08 * ppm))), rough=spandrel_rough, metal=spandrel_metal, h_val=166)

            if kind == "ribbon":
                cv.rect(inner_x0, win_yt, inner_x1, win_yb, frame_rgb, rough=frame_rough, metal=frame_metal, h_val=108)
                ins = max(1.0, 0.08 * ppm)
                for b in range(nbays):
                    bx0 = inner_x0 + b * bw_px
                    bx1 = bx0 + bw_px
                    em, ec = pick_night_room(rng, "ribbon", lit_prob)
                    gcol = mul_rgb(glass_rgb, rng.uniform(0.90, 1.10))
                    m_gap = max(1.0, 0.07 * ppm)
                    cv.glass_pane(bx0 + m_gap, win_yt + ins, bx1 - m_gap, win_yb - ins, gcol, glass_rough, glass_metal, em, ec, rng)
                    for sm in range(1, sub_mullions + 1):
                        mx = bx0 + sm * bw_px / (sub_mullions + 1)
                        cv.line_v(mx, win_yt, win_yb, frame_rgb, thickness=max(1, int(round(0.06 * ppm))), rough=frame_rough, metal=frame_metal, h_val=112)
            else:
                for b in range(nbays):
                    bx0 = inner_x0 + b * bw_px
                    bx1 = bx0 + bw_px
                    pad = bw_px * wx_pad
                    wx0 = bx0 + pad
                    wx1 = bx1 - pad
                    if wx1 <= wx0 + 2:
                        continue
                    em, ec = pick_night_room(rng, kind, lit_prob)
                    gcol = mul_rgb(glass_rgb, rng.uniform(0.88, 1.12))

                    if kind == "louver":
                        cv.rect(wx0, win_yt, wx1, win_yb, mul_rgb(frame_rgb, 0.78), rough=0.55, metal=0.25, h_val=95)
                        ly = win_yt + 2
                        while ly < win_yb - 1:
                            cv.line_h(ly, wx0 + 1, wx1 - 1, mul_rgb(frame_rgb, 1.22), thickness=1, rough=0.48, metal=0.28, h_val=145)
                            ly += max(3, int(round(0.20 * ppm)))
                    elif kind == "paired":
                        gap = max(2.0, bw_px * 0.09)
                        mid = (wx0 + wx1) * 0.5
                        for sx0, sx1 in ((wx0, mid - gap * 0.5), (mid + gap * 0.5, wx1)):
                            cv.rect(sx0, win_yt, sx1, win_yb, frame_rgb, rough=frame_rough, metal=frame_metal, h_val=108)
                            ins = max(1.0, 0.08 * ppm)
                            cv.glass_pane(sx0 + ins, win_yt + ins, sx1 - ins, win_yb - ins, gcol, glass_rough, glass_metal, em, ec, rng)
                    else:
                        cv.rect(wx0, win_yt, wx1, win_yb, frame_rgb, rough=frame_rough, metal=frame_metal, h_val=108)
                        ins = max(1.0, 0.08 * ppm)
                        cv.glass_pane(wx0 + ins, win_yt + ins, wx1 - ins, win_yb - ins, gcol, glass_rough, glass_metal, em, ec, rng)
                        if sub_mullions > 0:
                            for sm in range(1, sub_mullions + 1):
                                mx = wx0 + sm * (wx1 - wx0) / (sub_mullions + 1)
                                cv.line_v(mx, win_yt, win_yb, frame_rgb, thickness=max(1, int(round(0.06 * ppm))), rough=frame_rough, metal=frame_metal, h_val=112)
                        if bool(zone.get("transom", kind == "curtain_wall")):
                            ty = win_yt + (win_yb - win_yt) * 0.36
                            cv.line_h(ty, wx0, wx1, frame_rgb, thickness=max(1, int(round(0.06 * ppm))), rough=frame_rough, metal=frame_metal, h_val=112)

                    if kind in ("punched", "paired"):
                        # Crisp projecting sill + subtle under-sill shadow
                        sill_t = max(2, int(round(0.12 * ppm)))
                        cv.line_h(win_yb, wx0 - 1, wx1 + 1, mul_rgb(wall_rgb, 1.14), thickness=sill_t, rough=0.74, h_val=190)
                        cv.line_h(win_yb + sill_t, wx0, wx1, mul_rgb(wall_rgb, 0.80), thickness=1, rough=0.88, h_val=130)

            if ledge:
                lt = max(2, int(round(0.24 * ppm)))
                cv.line_h(fy_top, zx0, zx1, ledge_rgb, thickness=lt, rough=0.76, h_val=225)
                cv.line_h(fy_top + lt, zx0, zx1, mul_rgb(wall_rgb, 0.72), thickness=max(1, int(round(0.16 * ppm))), rough=0.88, h_val=115)

        if pilaster_every > 0:
            for b in range(0, nbays + 1, pilaster_every):
                px = inner_x0 + b * bw_px
                cv.rect(px - pilaster_w * 0.5, yt, px + pilaster_w * 0.5, yb, pilaster_rgb, rough=pilaster_rough, metal=pilaster_metal, h_val=205)
                cv.line_v(px - pilaster_w * 0.5, yt, yb, mul_rgb(pilaster_rgb, 1.12), thickness=1, rough=pilaster_rough, metal=pilaster_metal, h_val=215)
                cv.line_v(px + pilaster_w * 0.5, yt, yb, mul_rgb(pilaster_rgb, 0.82), thickness=1, rough=pilaster_rough, metal=pilaster_metal, h_val=135)

    # Optional architectural building signboard / nameplate on podium
    if zone.get("signboard"):
        sb = zone["signboard"]
        su0 = zx0 + (zx1 - zx0) * float(sb.get("u0", 0.08))
        su1 = zx0 + (zx1 - zx0) * float(sb.get("u1", 0.92))
        sy0 = z_to_y(float(sb.get("z1", z1 - 0.5)))
        sy1 = z_to_y(float(sb.get("z0", z0 + 0.5)))
        bg = hex_rgb(sb["bg"]) if sb.get("bg") else None
        draw_signboard_text(
            cv, su0, sy0, su1, sy1, sb.get("zh", ""), sb.get("en", ""),
            hex_rgb(sb.get("color", "#383c42")), bg_rgb=bg,
            emit_glow=bool(sb.get("glow", False)),
            font_style=sb.get("font", "songti"),
            style=sb.get("style", "metallic_3d"),
        )

    if zone.get("top_cornice"):
        ct = max(2, int(round(float(zone.get("top_cornice_m", 0.45)) * ppm)))
        ccol = hex_rgb(zone["top_cornice"]) if isinstance(zone["top_cornice"], str) else trim_rgb
        cv.line_h(yt, zx0, zx1, ccol, thickness=ct, rough=0.72, metal=0.05, h_val=232)
        cv.line_h(yt + ct, zx0, zx1, mul_rgb(wall_rgb, 0.72), thickness=max(1, int(round(0.16 * ppm))), rough=0.88, h_val=115)


def render_elevation(bid: str, side_key: str, side_spec: dict, span_m: float, height_m: float, ppm: float) -> SurfaceCanvas:
    seed = int(hashlib.sha256(f"{bid}:{side_key}".encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    w_px = max(24, int(round(span_m * ppm)))
    h_px = max(24, int(round(height_m * ppm)))
    bg = hex_rgb(side_spec.get("base_wall", "#c4bfb4"))
    cv = SurfaceCanvas(w_px, h_px, bg, rough=float(side_spec.get("wall_rough", 0.85)), metal=float(side_spec.get("wall_metal", 0.0)))
    if "market_label" in side_spec:
        from paint_market import paint
        paint(cv, side_key, ppm, rng, side_spec["market_label"], draw_signboard_text, get_hk_shops())
    for zone in side_spec.get("zones", []):
        render_zone(cv, zone, span_m, height_m, ppm, rng)
    return cv


def render_swatch(rgb_hex: str, rough=0.88, metal=0.0, seams=False, size=64) -> SurfaceCanvas:
    rgb = hex_rgb(rgb_hex)
    cv = SurfaceCanvas(size, size, rgb, rough=rough, metal=metal)
    if seams:
        draw_panel_seams(cv, 0, 0, size, size, rgb, size // 4, size // 4, rough=rough, metal=metal, strength=0.07)
    return cv


def pack_rects(items: list[tuple[str, SurfaceCanvas]], pad: int = 8) -> tuple[int, int, dict[str, tuple[int, int, int, int]]]:
    ordered = sorted(items, key=lambda kv: (-kv[1].h, -kv[1].w))
    # A single tall tower used to reserve a whole 4096-square texture on
    # every channel. Scan shelf widths and trim both axes to GPU block boundaries.
    candidates = []
    for atlas_w in range(128, 8193, 64):
        x = pad
        y = pad
        row_h = 0
        placed = {}
        ok = True
        for key, cv in ordered:
            if cv.w + 2 * pad > atlas_w:
                ok = False
                break
            if x + cv.w + pad > atlas_w:
                x = pad
                y += row_h + pad
                row_h = 0
            placed[key] = (x, y, cv.w, cv.h)
            x += cv.w + pad
            row_h = max(row_h, cv.h)
        total_h = y + row_h + pad
        if ok and total_h <= 8192:
            width = max(u + w + pad for u, v, w, h in placed.values())
            w, h = ((length + 15) // 16 * 16 for length in (width, total_h))
            candidates.append((w, h, placed))
    if candidates:
        return min(candidates, key=lambda v: (max(v[:2]) > 4096, v[0]*v[1], max(v[:2])))
    raise RuntimeError("Atlas overflowed 8192x8192; lower ppm")


def paste_with_gutter(dst: Image.Image, src: Image.Image, x: int, y: int, gutter: int = 3):
    dst.paste(src, (x, y))
    w, h = src.size
    top = src.crop((0, 0, w, 1))
    bot = src.crop((0, h - 1, w, h))
    left = src.crop((0, 0, 1, h))
    right = src.crop((w - 1, 0, w, h))
    for g in range(1, gutter + 1):
        dst.paste(top, (x, y - g))
        dst.paste(bot, (x, y + h - 1 + g))
        dst.paste(left, (x - g, y))
        dst.paste(right, (x + w - 1 + g, y))


def height_to_normal_map(height_img: Image.Image, strength: float = 2.6) -> Image.Image:
    """Convert scalar heightmap (L) into a crisp OpenGL tangent-space Normal Map (RGB)."""
    h = np.asarray(height_img, dtype=np.float32) / 255.0
    # Sobel derivatives with edge padding
    hp = np.pad(h, 1, mode="edge")
    gx = (
        (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
    ) * (strength * 0.25)
    gy = (
        (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
    ) * (strength * 0.25)
    # OpenGL normal map convention (+Y up, image row increases downward -> invert gy sign)
    nx = -gx
    ny = gy
    nz = np.ones_like(nx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
    return Image.fromarray(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", help="Block name, e.g. block_-1_-2")
    parser.add_argument("--ppm", type=float, default=16.0, help="Pixels per meter (default 16)")
    args = parser.parse_args()

    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text())
    spec_dir = ROOT / "tools/source/city/facades"
    out_dir = ROOT / "assets/city/facades"
    out_dir.mkdir(parents=True, exist_ok=True)

    canvases: list[tuple[str, SurfaceCanvas]] = []
    building_map = {}

    for row in manifest["buildings"]:
        bid = row["id"]
        spec_path = spec_dir / f"{bid}.json"
        if not spec_path.exists():
            sys.exit(f"Missing facade spec: {spec_path}")
        spec = json.loads(spec_path.read_text())
        g0 = json.loads((ROOT / row["file"]).read_text())
        pmin, pmax = g0["accessors"][0]["min"], g0["accessors"][0]["max"]
        span_x = float(pmax[0] - pmin[0])
        span_y = float(pmax[1] - pmin[1])
        height_z = float(pmax[2] - pmin[2])

        b_entry = {
            "span_x": round(span_x, 3),
            "span_y": round(span_y, 3),
            "height_z": round(height_z, 3),
            "sides": {},
            "swatches": {},
            "podium_h": float(spec.get("podium_h", 16.0)),
            "uv_mode": spec.get("uv_mode", "standard"),
        }

        if "elevation_axes" in spec:
            axes = spec["elevation_axes"]
            b_entry["angle_deg"] = axes["angle_deg"]
            span_x, span_y = axes["dimensions_m"]
            b_entry["shaft_only"] = axes.get("shaft_only", False)
        side_specs = spec.get("sides", {})
        for d in ("N", "S", "E", "W"):
            sspec = side_specs.get(d, spec.get("default_side", {"base_wall": "#c4bfb4", "zones": []}))
            if isinstance(sspec, str):
                if sspec in ("N", "S", "E", "W"):
                    sspec = side_specs[sspec]
                elif sspec == "blank":
                    sspec = {"blank_swatch": True}
            if sspec.get("blank_swatch"):
                b_entry["sides"][d] = f"{bid}:swatch:blank"
                continue
            span_m = span_x if d in ("N", "S") else span_y
            if sspec.get("share_with") in b_entry["sides"]:
                b_entry["sides"][d] = b_entry["sides"][sspec["share_with"]]
                continue
            key = f"{bid}:side:{d}"
            cv = render_elevation(bid, d, sspec, span_m, height_z, spec.get("ppm", args.ppm))
            canvases.append((key, cv))
            b_entry["sides"][d] = key

        sw = spec.get("swatches", {})
        swatch_defs = {
            "blank": (sw.get("blank", "#9b9d97"), float(sw.get("blank_rough", 0.88)), float(sw.get("blank_metal", 0.0)), True),
            "trim": (sw.get("trim", "#c8c4ba"), float(sw.get("trim_rough", 0.72)), float(sw.get("trim_metal", 0.08)), False),
            "podium_trim": (sw.get("podium_trim", sw.get("trim", "#8e8a84")), float(sw.get("podium_trim_rough", 0.78)), float(sw.get("podium_trim_metal", 0.06)), False),
            "duct": (sw.get("duct", "#8b9094"), 0.50, 0.35, False),
            "roof": (sw.get("roof", "#8a8d89"), float(sw.get("roof_rough", 0.92)), 0.0, sw.get("roof_seams", args.block != "block_-1_-1")),
            "soffit": (sw.get("soffit", "#6e706d"), 0.90, 0.0, False),
            "skirt": (sw.get("skirt", "#555754"), 0.92, 0.0, False),
        }
        for sname, (col, rgh, met, seams) in swatch_defs.items():
            key = f"{bid}:swatch:{sname}"
            canvases.append((key, render_swatch(col, rough=rgh, metal=met, seams=seams, size=64)))
            b_entry["swatches"][sname] = key

        building_map[bid] = b_entry

    atlas_w, atlas_h, placed = pack_rects(canvases, pad=8)
    atlas_albedo = Image.new("RGB", (atlas_w, atlas_h), (128, 128, 128))
    atlas_pbr = Image.new("RGB", (atlas_w, atlas_h), (220, 0, 0))
    atlas_emit = Image.new("RGB", (atlas_w, atlas_h), (0, 0, 0))
    atlas_height = Image.new("L", (atlas_w, atlas_h), 140)

    canvas_by_key = dict(canvases)
    uv_rects = {}
    for key, (x, y, w, h) in placed.items():
        cv = canvas_by_key[key]
        paste_with_gutter(atlas_albedo, cv.albedo, x, y, gutter=3)
        paste_with_gutter(atlas_pbr, cv.pbr, x, y, gutter=3)
        paste_with_gutter(atlas_emit, cv.emit, x, y, gutter=3)
        paste_with_gutter(atlas_height, cv.height, x, y, gutter=3)
        u0 = (x + 0.5) / atlas_w
        u1 = (x + w - 0.5) / atlas_w
        v_top = 1.0 - (y + 0.5) / atlas_h
        v_bot = 1.0 - (y + h - 0.5) / atlas_h
        uv_rects[key] = [round(u0, 6), round(v_bot, 6), round(u1, 6), round(v_top, 6)]

    atlas_normal = height_to_normal_map(atlas_height, strength=2.6)

    albedo_path = out_dir / f"{args.block}_albedo.png"
    pbr_path = out_dir / f"{args.block}_pbr.png"
    emit_path = out_dir / f"{args.block}_emit_color.png"
    normal_path = out_dir / f"{args.block}_normal.png"
    layout_path = out_dir / f"{args.block}_atlas.json"

    atlas_albedo.save(albedo_path, optimize=True)
    atlas_pbr.save(pbr_path, optimize=True)
    atlas_emit.save(emit_path, optimize=True)
    atlas_normal.save(normal_path, optimize=True)
    layout_path.write_text(json.dumps({
        "block": args.block,
        "width": atlas_w,
        "height": atlas_h,
        "ppm": args.ppm,
        "albedo": str(albedo_path.relative_to(ROOT)),
        "pbr": str(pbr_path.relative_to(ROOT)),
        "emit_color": str(emit_path.relative_to(ROOT)),
        "normal": str(normal_path.relative_to(ROOT)),
        "buildings": building_map,
        "rects": uv_rects,
    }, indent=2) + "\n")

    print(
        f"ATLAS_BUILT {args.block}: {atlas_w}x{atlas_h} ({len(canvases)} rects), "
        f"albedo={albedo_path.stat().st_size // 1024}KB, pbr={pbr_path.stat().st_size // 1024}KB, "
        f"normal={normal_path.stat().st_size // 1024}KB"
    )


if __name__ == "__main__":
    main()
