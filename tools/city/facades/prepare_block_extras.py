#!/usr/bin/env python3
"""Prepare vivid Hong Kong neon/lightbox signage atlases, street-name plates, bamboo
scaffolding textures, and pre-clipped construction site geometry using .venv-city Python.

Generates:
  assets/city/facades/hk_blade_signs_albedo.png
  assets/city/facades/hk_blade_signs_emit.png
  assets/city/facades/hk_horiz_signs_albedo.png
  assets/city/facades/hk_horiz_signs_emit.png
  assets/city/facades/hk_street_plates_albedo.png
  assets/city/facades/hk_bamboo_net_albedo.png
  assets/city/facades/hk_bamboo_net_normal.png
  assets/city/facades/<block>_construction.json
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[3]


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.strip().lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def lerp_rgb(a, b, t: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(round(a[i] + (b[i] - a[i]) * t)))) for i in range(3))


def get_hk_font(style: str, size: int):
    size = max(10, int(round(size)))
    pools = {
        "songti": [
            ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),   # Songti TC Bold (full Traditional HK glyphs!)
            ("/System/Library/Fonts/ヒラギノ明朝 ProN.ttc", 2),       # Hiragino Mincho ProN W6
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ],
        "maru": [
            ("/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc", 1),    # Hiragino Maru Gothic ProN W4 (neon tube!)
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ],
        "heiti": [
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),         # Heiti TC Medium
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
                return ImageFont.truetype(p, size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()


def draw_neon_glow_layer(size: tuple[int, int], draw_fn, color_rgb: tuple[int, int, int], blur_r: float = 8.0):
    """Render a neon-tube graphic with soft outer halo + saturated tube + white-hot core."""
    W, H = size
    # Mask of the tube stroke
    mask = Image.new("L", (W, H), 0)
    dm = ImageDraw.Draw(mask)
    draw_fn(dm, 255)

    halo = mask.filter(ImageFilter.GaussianBlur(radius=blur_r))
    mid = mask.filter(ImageFilter.GaussianBlur(radius=max(1.5, blur_r * 0.3)))

    h_arr = np.asarray(halo, dtype=np.float32) / 255.0
    m_arr = np.asarray(mid, dtype=np.float32) / 255.0
    c_arr = np.asarray(mask, dtype=np.float32) / 255.0

    col = np.array(color_rgb, dtype=np.float32)
    core = np.array(lerp_rgb(color_rgb, (255, 255, 255), 0.72), dtype=np.float32)

    out = np.zeros((H, W, 3), dtype=np.float32)
    for ch in range(3):
        out[:, :, ch] = np.clip(h_arr * col[ch] * 0.95 + m_arr * col[ch] * 0.85 + c_arr * core[ch], 0, 255)
    return out


def composite_additive(base_img: Image.Image, glow_arr: np.ndarray, scale: float = 1.0) -> Image.Image:
    b = np.asarray(base_img, dtype=np.float32)
    res = np.clip(b + glow_arr * scale, 0, 255).astype(np.uint8)
    return Image.fromarray(res, mode="RGB")


def draw_fretwork_corners(draw: ImageDraw.ImageDraw, x0, y0, x1, y1, color, w=3, sz=18):
    """Draw classic Hong Kong Chinese corner fretwork motifs (回紋)."""
    for cx, cy, sx, sy in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
        pts = [
            (cx + sx * sz, cy), (cx, cy), (cx, cy + sy * sz),
            (cx + sx * (sz * 0.55), cy + sy * sz),
            (cx + sx * (sz * 0.55), cy + sy * (sz * 0.55)),
            (cx + sx * sz, cy + sy * (sz * 0.55)),
        ]
        draw.line(pts, fill=color, width=w)


def render_vertical_sign_tile(spec: dict, cw=256, ch=768) -> tuple[Image.Image, Image.Image]:
    bg = hex_rgb(spec["bg"])
    alb = Image.new("RGB", (cw, ch), bg)
    emt = Image.new("RGB", (cw, ch), (0, 0, 0))
    style = spec.get("style", "lightbox")
    zh = spec["zh"]
    en = spec.get("en", "")
    f_zh = get_hk_font(spec.get("font", "songti"), 118 if len(zh) <= 4 else 96)
    f_en = get_hk_font("en", 32)

    if style in ("neon_frame", "pawn"):
        n1 = hex_rgb(spec["neon"])
        n2 = hex_rgb(spec.get("neon2", spec["neon"]))

        # Dark steel backing + subtle horizontal truss slats (vivid even in daytime)
        da = ImageDraw.Draw(alb)
        for y in range(24, ch - 24, 36):
            da.line([(16, y), (cw - 16, y)], fill=lerp_rgb(bg, (60, 68, 82), 0.35), width=2)

        # Outer double neon border tube (color 2)
        def draw_border(d, val):
            d.rounded_rectangle([14, 14, cw - 15, ch - 15], radius=16, outline=val, width=7)
            d.rounded_rectangle([28, 28, cw - 29, ch - 29], radius=10, outline=val, width=4)
            if style == "pawn":
                # Iconic HK bat-and-coin motif at top!
                d.ellipse([cw // 2 - 48, 46, cw // 2 + 48, 142], outline=val, width=7)
                d.rectangle([cw // 2 - 14, 80, cw // 2 + 14, 108], outline=val, width=5)
                # Stylized bat wings curving up from coin
                d.polygon([(cw // 2 - 96, 62), (cw // 2 - 42, 74), (cw // 2 - 64, 118)], outline=val, width=5)
                d.polygon([(cw // 2 + 96, 62), (cw // 2 + 42, 74), (cw // 2 + 64, 118)], outline=val, width=5)

        glow_b = draw_neon_glow_layer((cw, ch), draw_border, n2, blur_r=10.0)

        # Vertical neon Chinese characters (color 1)
        def draw_chars(d, val):
            y_start = 172 if style == "pawn" else 68
            y_avail = ch - y_start - 96
            step = min(142, y_avail // max(1, len(zh)))
            y = y_start + (y_avail - step * len(zh)) // 2
            for ch_c in zh:
                bb = d.textbbox((0, 0), ch_c, font=f_zh)
                tw = bb[2] - bb[0]
                tx = (cw - tw) // 2 - bb[0]
                d.text((tx, y - bb[1]), ch_c, fill=val, font=f_zh)
                y += step

        glow_t = draw_neon_glow_layer((cw, ch), draw_chars, n1, blur_r=11.0)

        def draw_en(d, val):
            bb = d.textbbox((0, 0), en, font=f_en)
            tw = bb[2] - bb[0]
            d.text(((cw - tw) // 2, ch - 78), en, fill=val, font=f_en)

        glow_e = draw_neon_glow_layer((cw, ch), draw_en, n2, blur_r=6.0)

        # Daytime albedo shows vivid bright painted neon tubes + dark steel backing
        alb = composite_additive(alb, glow_b, 0.92)
        alb = composite_additive(alb, glow_t, 1.05)
        alb = composite_additive(alb, glow_e, 0.90)
        # Night emission glows intensely on tubes & halos only!
        emt = composite_additive(emt, glow_b, 1.0)
        emt = composite_additive(emt, glow_t, 1.25)
        emt = composite_additive(emt, glow_e, 0.95)
    else:
        # Vivid backlit acrylic HK lightbox with fretwork corners & bold typography
        fg = hex_rgb(spec["fg"])
        bd = hex_rgb(spec.get("border", spec["fg"]))
        da = ImageDraw.Draw(alb)
        de = ImageDraw.Draw(emt)

        da.rectangle([8, 8, cw - 9, ch - 9], fill=bg, outline=bd, width=6)
        da.rectangle([20, 20, cw - 21, ch - 21], outline=bd, width=3)
        draw_fretwork_corners(da, 22, 22, cw - 23, ch - 23, bd, w=3, sz=22)

        # Backlit acrylic glows warmly across the entire lightbox face at night!
        de.rectangle([10, 10, cw - 11, ch - 11], fill=lerp_rgb(bg, (255, 255, 255), 0.14), outline=bd, width=5)

        y_start = 60
        y_avail = ch - 150
        step = min(148, y_avail // max(1, len(zh)))
        y = y_start + (y_avail - step * len(zh)) // 2
        for ch_c in zh:
            bb = da.textbbox((0, 0), ch_c, font=f_zh)
            tw = bb[2] - bb[0]
            tx = (cw - tw) // 2 - bb[0]
            da.text((tx + 3, y - bb[1] + 3), ch_c, fill=lerp_rgb(bg, (0, 0, 0), 0.55), font=f_zh)
            da.text((tx, y - bb[1]), ch_c, fill=fg, font=f_zh)
            de.text((tx, y - bb[1]), ch_c, fill=fg, font=f_zh)
            y += step

        # English footer strip
        da.rectangle([24, ch - 82, cw - 25, ch - 30], fill=lerp_rgb(bg, (0, 0, 0), 0.25))
        de.rectangle([24, ch - 82, cw - 25, ch - 30], fill=lerp_rgb(bg, (0, 0, 0), 0.15))
        bb2 = da.textbbox((0, 0), en, font=f_en)
        tw2 = bb2[2] - bb2[0]
        da.text(((cw - tw2) // 2, ch - 72), en, fill=fg, font=f_en)
        de.text(((cw - tw2) // 2, ch - 72), en, fill=fg, font=f_en)

    return alb, emt


def render_horizontal_sign_tile(spec: dict, cw=512, ch=224) -> tuple[Image.Image, Image.Image]:
    bg = hex_rgb(spec["bg"])
    alb = Image.new("RGB", (cw, ch), bg)
    emt = Image.new("RGB", (cw, ch), (0, 0, 0))
    style = spec.get("style", "neon_frame")
    zh = spec["zh"]
    en = spec.get("en", "")
    f_zh = get_hk_font(spec.get("font", "songti"), 74 if len(zh) <= 6 else 64)
    f_en = get_hk_font("en", 24)

    if style == "neon_frame":
        n1 = hex_rgb(spec["neon"])
        n2 = hex_rgb(spec.get("neon2", spec["neon"]))
        da = ImageDraw.Draw(alb)
        for x in range(28, cw - 28, 42):
            da.line([(x, 14), (x, ch - 14)], fill=lerp_rgb(bg, (64, 72, 86), 0.35), width=2)

        def draw_border(d, val):
            d.rounded_rectangle([10, 10, cw - 11, ch - 11], radius=14, outline=val, width=6)
            d.rounded_rectangle([22, 22, cw - 23, ch - 23], radius=8, outline=val, width=3)

        def draw_text(d, val):
            bb = d.textbbox((0, 0), zh, font=f_zh)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            tx = (cw - tw) // 2 - bb[0]
            ty = int(ch * 0.38 - th * 0.5) - bb[1]
            d.text((tx, ty), zh, fill=val, font=f_zh)

        def draw_en(d, val):
            bb = d.textbbox((0, 0), en, font=f_en)
            tw = bb[2] - bb[0]
            d.text(((cw - tw) // 2, ch - 62), en, fill=val, font=f_en)

        gb = draw_neon_glow_layer((cw, ch), draw_border, n2, blur_r=9.0)
        gt = draw_neon_glow_layer((cw, ch), draw_text, n1, blur_r=10.0)
        ge = draw_neon_glow_layer((cw, ch), draw_en, n2, blur_r=5.5)

        alb = composite_additive(alb, gb, 0.90)
        alb = composite_additive(alb, gt, 1.08)
        alb = composite_additive(alb, ge, 0.90)
        emt = composite_additive(emt, gb, 1.0)
        emt = composite_additive(emt, gt, 1.25)
        emt = composite_additive(emt, ge, 0.95)
    else:
        fg = hex_rgb(spec["fg"])
        bd = hex_rgb(spec.get("border", spec["fg"]))
        da = ImageDraw.Draw(alb)
        de = ImageDraw.Draw(emt)
        da.rectangle([8, 8, cw - 9, ch - 9], fill=bg, outline=bd, width=6)
        da.rectangle([18, 18, cw - 19, ch - 19], outline=bd, width=3)
        draw_fretwork_corners(da, 20, 20, cw - 21, ch - 21, bd, w=3, sz=18)
        de.rectangle([10, 10, cw - 11, ch - 11], fill=lerp_rgb(bg, (255, 255, 255), 0.14), outline=bd, width=5)

        bb = da.textbbox((0, 0), zh, font=f_zh)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (cw - tw) // 2 - bb[0]
        ty = int(ch * 0.40 - th * 0.5) - bb[1]
        da.text((tx + 3, ty + 3), zh, fill=lerp_rgb(bg, (0, 0, 0), 0.5), font=f_zh)
        da.text((tx, ty), zh, fill=fg, font=f_zh)
        de.text((tx, ty), zh, fill=fg, font=f_zh)

        bb2 = da.textbbox((0, 0), en, font=f_en)
        tw2 = bb2[2] - bb2[0]
        da.text(((cw - tw2) // 2, ch - 60), en, fill=fg, font=f_en)
        de.text(((cw - tw2) // 2, ch - 60), en, fill=fg, font=f_en)

    return alb, emt


def build_sign_atlases(out_dir: Path):
    brands = json.loads((ROOT / "tools/source/city/facades/hk_brands.json").read_text())

    # 1) Vertical neon & lightbox blade signs
    vspecs = brands["vertical_neon_signs"]
    vcw, vch = 256, 768
    valb = Image.new("RGB", (len(vspecs) * vcw, vch), (20, 20, 24))
    vemt = Image.new("RGB", (len(vspecs) * vcw, vch), (0, 0, 0))
    for i, sp in enumerate(vspecs):
        a, e = render_vertical_sign_tile(sp, vcw, vch)
        valb.paste(a, (i * vcw, 0))
        vemt.paste(e, (i * vcw, 0))
    valb.save(out_dir / "hk_blade_signs_albedo.png", optimize=True)
    vemt.save(out_dir / "hk_blade_signs_emit.png", optimize=True)

    # 2) Wide horizontal cantilever neon & lightbox signs
    hspecs = brands["horizontal_neon_signs"]
    hcw, hch = 512, 224
    halb = Image.new("RGB", (len(hspecs) * hcw, hch), (20, 20, 24))
    hemt = Image.new("RGB", (len(hspecs) * hcw, hch), (0, 0, 0))
    for i, sp in enumerate(hspecs):
        a, e = render_horizontal_sign_tile(sp, hcw, hch)
        halb.paste(a, (i * hcw, 0))
        hemt.paste(e, (i * hcw, 0))
    halb.save(out_dir / "hk_horiz_signs_albedo.png", optimize=True)
    hemt.save(out_dir / "hk_horiz_signs_emit.png", optimize=True)

    # 3) Official-style HK white-and-black corner street-name plates (public street names)
    plates = [
        ("德輔道中", "DES VOEUX ROAD CENTRAL", "287 – 319"),
        ("干諾道中", "CONNAUGHT ROAD CENTRAL", "144 – 161"),
        ("急庇利街", "CLEVERLY STREET", "1 – 19"),
        ("摩利臣街", "MORRISON STREET", "2 – 12"),
        ("永樂街", "WING LOK STREET", "148 – 218"),
        ("干諾道西", "CONNAUGHT ROAD WEST", "1 – 38"),
        ("新街市街", "NEW MARKET STREET", "1 – 25"),
        ("德輔道西", "DES VOEUX ROAD WEST", "1 – 28"),
    ]
    pcw, pch = 512, 192
    palb = Image.new("RGB", (len(plates) * pcw, pch), (242, 242, 238))
    dp = ImageDraw.Draw(palb)
    f_pzh = get_hk_font("heiti", 56)
    f_pen = get_hk_font("en", 30)
    f_pno = get_hk_font("en", 24)
    for i, (zh, en, nums) in enumerate(plates):
        x0 = i * pcw
        dp.rectangle([x0 + 6, 6, x0 + pcw - 7, pch - 7], fill=(246, 246, 242), outline=(22, 24, 28), width=6)
        dp.rectangle([x0 + 16, 16, x0 + pcw - 17, pch - 17], outline=(22, 24, 28), width=2)
        bb = dp.textbbox((0, 0), zh, font=f_pzh)
        dp.text((x0 + (pcw - (bb[2] - bb[0])) // 2, 24), zh, fill=(18, 20, 24), font=f_pzh)
        bb2 = dp.textbbox((0, 0), en, font=f_pen)
        dp.text((x0 + (pcw - (bb2[2] - bb2[0])) // 2, 96), en, fill=(18, 20, 24), font=f_pen)
        bb3 = dp.textbbox((0, 0), nums, font=f_pno)
        dp.text((x0 + (pcw - (bb3[2] - bb3[0])) // 2, 140), nums, fill=(40, 44, 50), font=f_pno)
    palb.save(out_dir / "hk_street_plates_albedo.png", optimize=True)


def build_scaffolding_textures(out_dir: Path):
    W = H = 512
    im = Image.new("RGB", (W, H), (36, 122, 100))
    hm = Image.new("L", (W, H), 120)
    da = ImageDraw.Draw(im)
    dh = ImageDraw.Draw(hm)

    for y in range(0, H, 256):
        da.rectangle([0, y, W - 1, y + 28], fill=(24, 86, 72))
        da.rectangle([0, y + 28, W - 1, y + 36], fill=(48, 138, 114))
        dh.rectangle([0, y, W - 1, y + 28], fill=98)

    for x in range(0, W, 8):
        da.line([(x, 0), (x, H)], fill=(30, 108, 90), width=1)
    for y in range(0, H, 8):
        da.line([(0, y), (W, y)], fill=(32, 112, 94), width=1)

    bamboo = (164, 142, 98)
    bamboo_dark = (120, 102, 70)
    for x in range(32, W, 102):
        da.rectangle([x - 2, 0, x + 2, H - 1], fill=bamboo)
        da.line([(x + 2, 0), (x + 2, H)], fill=bamboo_dark, width=1)
        dh.rectangle([x - 2, 0, x + 2, H - 1], fill=215)
    for y in range(48, H, 128):
        da.rectangle([0, y - 2, W - 1, y + 2], fill=bamboo)
        da.line([(0, y + 2), (W, y + 2)], fill=bamboo_dark, width=1)
        dh.rectangle([0, y - 2, W - 1, y + 2], fill=225)
    da.line([(0, 0), (W, H)], fill=(138, 122, 88), width=3)
    dh.line([(0, 0), (W, H)], fill=185, width=3)

    im.save(out_dir / "hk_bamboo_net_albedo.png", optimize=True)

    # Subtle warm interior work-light strips on 2 work floors (horizontal tube glow, not polka dots)
    em = Image.new("RGB", (W, H), (0, 0, 0))
    de = ImageDraw.Draw(em)
    de.rectangle([48, 22, 240, 40], fill=(165, 130, 75))
    de.rectangle([280, 278, 460, 296], fill=(140, 112, 68))
    em = em.filter(ImageFilter.GaussianBlur(radius=18))
    em_arr = np.asarray(em, dtype=np.float32)
    hm_arr = np.asarray(hm, dtype=np.float32)
    pole_mask = np.where(hm_arr > 180, 0.20, 1.0)[:, :, None]
    Image.fromarray(np.clip(em_arr * pole_mask, 0, 255).astype(np.uint8), mode="RGB").save(
        out_dir / "hk_bamboo_net_emit.png", optimize=True
    )

    h = np.asarray(hm, dtype=np.float32) / 255.0
    hp = np.pad(h, 1, mode="wrap")
    gx = ((hp[:-2, 2:] + 2 * hp[1:-1, 2:] + hp[2:, 2:]) - (hp[:-2, :-2] + 2 * hp[1:-1, :-2] + hp[2:, :-2])) * 0.75
    gy = ((hp[2:, :-2] + 2 * hp[2:, 1:-1] + hp[2:, 2:]) - (hp[:-2, :-2] + 2 * hp[:-2, 1:-1] + hp[:-2, 2:])) * 0.75
    nx, ny, nz = -gx, gy, np.ones_like(gx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8), mode="RGB").save(out_dir / "hk_bamboo_net_normal.png", optimize=True)

    # Authentic Hong Kong covered street hoarding texture (terracotta panels + hazard stripes + safety notice)
    HW, HH = 1024, 256
    hoard = Image.new("RGB", (HW, HH), (154, 64, 52))
    dh2 = ImageDraw.Draw(hoard)
    # Corrugated metal panel seams
    for x in range(0, HW, 64):
        dh2.line([(x, 26), (x, HH - 34)], fill=(122, 48, 38), width=2)
        dh2.line([(x + 2, 26), (x + 2, HH - 34)], fill=(176, 80, 66), width=1)
    # Crisp yellow & dark-charcoal diagonal HK hazard stripe along bottom kerb band
    dh2.rectangle([0, HH - 34, HW, HH], fill=(232, 184, 24))
    for x in range(-HH, HW + HH, 48):
        dh2.polygon([(x, HH), (x + 24, HH), (x + 52, HH - 34), (x + 28, HH - 34)], fill=(30, 32, 36))
    # Clean cream upper fascia trim
    dh2.rectangle([0, 0, HW, 24], fill=(228, 224, 214))
    dh2.line([(0, 24), (HW, 24)], fill=(96, 40, 34), width=3)
    # Two clean bilingual HK site safety notice boards per 12m tile
    f_hz = get_hk_font("heiti", 34)
    f_hz_sm = get_hk_font("heiti", 20)
    f_he = get_hk_font("en", 20)
    for bx in (110, 620):
        dh2.rounded_rectangle([bx, 50, bx + 320, 190], radius=8, fill=(244, 242, 236), outline=(28, 32, 38), width=4)
        dh2.rectangle([bx + 8, 58, bx + 312, 92], fill=(200, 36, 32))
        bb = dh2.textbbox((0, 0), "地盤工程 請勿內進", font=f_hz)
        dh2.text((bx + (320 - (bb[2] - bb[0])) // 2, 102), "地盤工程 請勿內進", fill=(26, 30, 36), font=f_hz)
        bb2 = dh2.textbbox((0, 0), "CONSTRUCTION IN PROGRESS", font=f_he)
        dh2.text((bx + (320 - (bb2[2] - bb2[0])) // 2, 150), "CONSTRUCTION IN PROGRESS", fill=(60, 64, 72), font=f_he)
        bb3 = dh2.textbbox((0, 0), "安全第一  SAFETY FIRST", font=f_hz_sm)
        dh2.text((bx + (320 - (bb3[2] - bb3[0])) // 2, 65), "安全第一  SAFETY FIRST", fill=(255, 246, 220), font=f_hz_sm)
    hoard.save(out_dir / "hk_hoarding_albedo.png", optimize=True)


def extract_missing_sites(block_name: str, out_dir: Path):
    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{block_name}.json").read_text())
    district = json.loads((ROOT / "assets/map_data/district.json").read_text())
    cx, cy, cz = manifest["center"]

    existing_polys = [shape(b["footprint_geometry"]).buffer(0) for b in manifest["buildings"]]
    block_union = unary_union(existing_polys)
    minx, miny, maxx, maxy = block_union.bounds
    search_box = box(minx + 4, miny + 4, maxx - 4, maxy - 4)
    # The search rectangle can cover whole rows of the next block on a
    # diagonal street. Include their survey footprints in the vacancy test.
    neighbours = []
    for path in (ROOT / "tools/source/city/blocks").glob("block_*.json"):
        if path.stem == block_name:
            continue
        for row in json.loads(path.read_text())["buildings"]:
            if row.get("footprint_geometry") and abs(row["x"]-cx) < 250 and abs(row["z"]-cz) < 250:
                neighbours.append(shape(row["footprint_geometry"]).buffer(0))
    block_union = unary_union([block_union, *neighbours])
    roads = shape(district["carriageway"]).buffer(0.45) if "carriageway" in district else None
    avg_ground = sum(float(b["ground"]) for b in manifest["buildings"]) / max(1, len(manifest["buildings"]))
    base_z = avg_ground - cy

    sites = []
    for ob in district.get("buildings", []):
        pts = ob.get("points", [])
        if len(pts) < 3:
            continue
        op = Polygon([(p[0], p[-1]) for p in pts]).buffer(0)
        if op.area < 150.0 or not op.centroid.within(search_box):
            continue
        ov = op.intersection(block_union).area / op.area
        if ov >= 0.15:
            continue

        site = op.difference(block_union.buffer(0.30))
        if roads is not None:
            site = site.difference(roads)
        if site.is_empty:
            continue
        if site.geom_type == "MultiPolygon":
            site = max(site.geoms, key=lambda g: g.area)
        if site.area < 120.0:
            continue
        site = site.simplify(0.25, preserve_topology=True)

        canopy = site.buffer(0.85, join_style=2)
        if roads is not None:
            canopy = canopy.difference(roads)
        if canopy.geom_type == "MultiPolygon":
            canopy = max(canopy.geoms, key=lambda g: g.area)

        tower = site.buffer(-0.25, join_style=2)
        if tower.is_empty:
            tower = site
        if tower.geom_type == "MultiPolygon":
            tower = max(tower.geoms, key=lambda g: g.area)

        rc = tower.representative_point()
        sites.append({
            "osm_id": str(ob.get("osm_id", "site")),
            "name": ob.get("name", ""),
            "area_m2": round(site.area, 1),
            "height_m": round(max(24.0, min(68.0, float(ob.get("height", 44.0)))), 1),
            "base_z": round(base_z, 3),
            "hoarding_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in site.exterior.coords],
            "canopy_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in canopy.exterior.coords],
            "tower_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in tower.exterior.coords],
            "crane_xy": [round(rc.x - cx, 3), round(-rc.y + cz, 3)],
        })

    out_path = out_dir / f"{block_name}_construction.json"
    out_path.write_text(json.dumps({"block": block_name, "sites": sites}, indent=2) + "\n")
    print(f"EXTRAS_READY {block_name}: {len(sites)} construction site(s) -> {out_path.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    args = parser.parse_args()
    out_dir = ROOT / "assets/city/facades"
    out_dir.mkdir(parents=True, exist_ok=True)
    build_sign_atlases(out_dir)
    build_scaffolding_textures(out_dir)
    extract_missing_sites(args.block, out_dir)


if __name__ == "__main__":
    main()
