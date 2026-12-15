#!/usr/bin/env python3
"""Generate the shared Tier-1 High-Resolution Comical Hong Kong Shopfront Kit.

Produces `assets/city/facades/hk_comical_shopfronts_{albedo,emit}.png` (2048x1024,
4 crisp 1024x512 bays = ~256 px/m, zero extra interior geometry!) following
`.agents/skills/hk-comical-shopfronts/SKILL.md` and `docs/ART_STYLE_GUIDE.md`:
  0: cafe         - Warm HK cafe / cha chaan teng with starburst promos & milk-tea mug
  1: bakery       - Golden HK bakery with pineapple bun / egg tart silhouettes & promo stickers
  2: noodle_roast - Warm HK noodle & roast diner with lanterns, hanging roast silhouettes & menu tags
  3: shutter_cat  - Clean corrugated roll-up shutter with a sleeping orange HK shop cat & closed card
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city/street_review/shopfronts"))
from paint import draw_centered, draw_rotated_box, draw_starburst

OUT_DIR = ROOT / "assets/city/facades"
W, H = 2048, 1024
CW, CH = 1024, 512


def _draw_awning(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int, col_a, col_b):
    sw = 48
    for idx, sx in enumerate(range(x0, x0 + w, sw)):
        c = col_a if (idx % 2 == 0) else col_b
        d.rectangle([sx, y0, min(x0 + w, sx + sw), y0 + h], fill=c)
        # Scalloped bottom valence
        d.pieslice([sx, y0 + h - 14, min(x0 + w, sx + sw), y0 + h + 14], 0, 180, fill=c)


def _paint_cafe(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    # Warm sunlit cafe wall + lower wood counter
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(238, 198, 134))
    da.rectangle([ox, oy + 320, ox + CW, oy + CH], fill=(116, 68, 42))
    da.rectangle([ox, oy + 308, ox + CW, oy + 324], fill=(176, 122, 68))
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 312], fill=(165, 118, 62))

    # Pendant warm lamps
    for lx in (ox + 220, ox + 512, ox + 804):
        da.line([(lx, oy + 60), (lx, oy + 128)], fill=(64, 48, 38), width=5)
        da.chord([lx - 34, oy + 114, lx + 34, oy + 162], 180, 360, fill=(58, 44, 36))
        da.ellipse([lx - 20, oy + 132, lx + 20, oy + 156], fill=(255, 244, 198))
        de.ellipse([lx - 26, oy + 126, lx + 26, oy + 162], fill=(255, 224, 140))

    # Comical steaming milk-tea cup silhouette on counter
    cx, cy = ox + 512, oy + 264
    da.rounded_rectangle([cx - 46, cy - 38, cx + 46, cy + 44], radius=12, fill=(248, 242, 228), outline=(92, 56, 36), width=5)
    da.arc([cx + 34, cy - 22, cx + 74, cy + 24], 270, 90, fill=(248, 242, 228), width=8)
    da.rectangle([cx - 38, cy - 28, cx + 38, cy - 8], fill=(196, 124, 58))
    for sx in (-18, 0, 18):
        da.line([(cx + sx, cy - 50), (cx + sx + 6, cy - 78)], fill=(255, 250, 238), width=5)

    # Cozy awning valence
    _draw_awning(da, ox, oy, CW, 62, (176, 36, 44), (250, 244, 232))

    # Crisp comical HK promo stickers (Sticker-Bombed Glass)
    draw_starburst(alb, ox + 215, oy + 235, 86, 66, 12, (255, 214, 48), (186, 32, 36), [("奶茶套餐", "heiti", 28, (150, 20, 24)), ("$38", "en", 34, (150, 20, 24))])
    draw_rotated_box(alb, ox + 810, oy + 230, 210, 124, -7, (255, 248, 232), (176, 36, 44), 5, [("凍檸茶少甜", "heiti", 28, (164, 28, 34)), ("常餐全日供應", "heiti", 22, (62, 46, 38))])
    draw_rotated_box(emit, ox + 810, oy + 230, 210, 124, -7, (110, 88, 60), (140, 32, 36), 4, [("凍檸茶少甜", "heiti", 28, (220, 180, 120)), ("常餐全日供應", "heiti", 22, (190, 160, 110))])

    # Clean glass frame border & diagonal subtle specular highlight
    da.polygon([(ox + 40, oy + 76), (ox + 130, oy + 76), (ox + 60, oy + CH), (ox, oy + CH)], fill=(255, 250, 240))
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(48, 42, 38), width=12)


def _paint_bakery(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(246, 214, 152))
    da.rectangle([ox, oy + 318, ox + CW, oy + CH], fill=(146, 94, 48))
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 316], fill=(178, 134, 72))

    # Golden bakery display trays with pineapple buns & egg tarts
    for shelf_y in (oy + 220, oy + 310):
        da.rectangle([ox + 44, shelf_y, ox + CW - 44, shelf_y + 12], fill=(112, 68, 36))
        for bx in range(ox + 95, ox + CW - 95, 110):
            # Pineapple bun dome + golden crust
            da.chord([bx - 36, shelf_y - 42, bx + 36, shelf_y + 16], 180, 360, fill=(224, 152, 54), outline=(146, 84, 28), width=4)
            da.chord([bx - 26, shelf_y - 36, bx + 26, shelf_y - 6], 180, 360, fill=(248, 206, 98))

    _draw_awning(da, ox, oy, CW, 62, (206, 78, 34), (252, 245, 228))
    draw_starburst(alb, ox + 220, oy + 165, 84, 64, 12, (255, 224, 72), (194, 52, 28), [("新鮮出爐", "heiti", 28, (164, 34, 22)), ("菠蘿油 $12", "heiti", 24, (164, 34, 22))])
    draw_rotated_box(alb, ox + 790, oy + 168, 216, 118, 6, (255, 249, 235), (196, 72, 32), 5, [("酥皮蛋撻", "heiti", 30, (176, 48, 24)), ("HOT EGG TART", "en", 20, (92, 56, 36))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(58, 44, 34), width=12)


def _paint_noodle_roast(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(232, 178, 108))
    da.rectangle([ox, oy + 324, ox + CW, oy + CH], fill=(122, 48, 36))
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 320], fill=(172, 108, 52))

    # Warm glowing red lanterns + hanging bar
    da.line([(ox + 36, oy + 114), (ox + CW - 36, oy + 114)], fill=(72, 42, 32), width=6)
    for lx in (ox + 180, ox + 512, ox + 844):
        da.ellipse([lx - 42, oy + 102, lx + 42, oy + 196], fill=(214, 38, 34), outline=(250, 206, 86), width=5)
        de.ellipse([lx - 38, oy + 106, lx + 38, oy + 192], fill=(224, 62, 36))
        draw_centered(da, lx, oy + 149, "味", "songti", 42, (255, 224, 110))

    # Stylized bowl of noodles silhouette in center
    cx, cy = ox + 512, oy + 306
    da.chord([cx - 64, cy - 42, cx + 64, cy + 44], 0, 180, fill=(246, 242, 232), outline=(176, 34, 34), width=5)
    da.line([(cx + 12, cy - 30), (cx + 76, cy - 72)], fill=(86, 52, 32), width=6)
    da.line([(cx + 22, cy - 26), (cx + 84, cy - 58)], fill=(86, 52, 32), width=6)

    _draw_awning(da, ox, oy, CW, 60, (28, 102, 62), (250, 244, 228))
    draw_starburst(alb, ox + 220, oy + 280, 82, 62, 10, (255, 214, 52), (186, 30, 30), [("招牌米線", "heiti", 28, (150, 22, 22)), ("微辣走青", "heiti", 22, (150, 22, 22))])
    draw_rotated_box(alb, ox + 800, oy + 275, 210, 118, -5, (255, 246, 224), (28, 102, 62), 5, [("燒鵝雙拼", "heiti", 30, (176, 32, 32)), ("外賣九折", "heiti", 24, (28, 92, 56))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(52, 40, 36), width=12)


def _paint_shutter_cat(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    # Clean corrugated metal roll-up shutter
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(164, 168, 174))
    for sy in range(oy + 72, oy + CH - 10, 22):
        da.line([(ox + 12, sy), (ox + CW - 12, sy)], fill=(128, 132, 138), width=4)
        da.line([(ox + 12, sy + 4), (ox + CW - 12, sy + 4)], fill=(186, 190, 196), width=2)

    # Warm glowing transom strip above shutter
    da.rectangle([ox + 12, oy + 12, ox + CW - 12, oy + 68], fill=(248, 224, 162))
    de.rectangle([ox + 16, oy + 16, ox + CW - 16, oy + 64], fill=(210, 164, 86))

    # Cardboard box + cute sleeping orange HK shop cat!
    bx0, by0, bx1, by1 = ox + 360, oy + 365, ox + 664, oy + 498
    da.rectangle([bx0, by0, bx1, by1], fill=(192, 146, 94), outline=(112, 78, 44), width=6)
    draw_centered(da, (bx0 + bx1) // 2, (by0 + by1) // 2, "HK 雜貨", "heiti", 34, (112, 74, 40))

    # Orange tabby cat loafing on top of the box
    cx, cy = ox + 512, oy + 332
    da.ellipse([cx - 88, cy - 42, cx + 88, cy + 44], fill=(238, 152, 58), outline=(138, 76, 26), width=5)
    da.ellipse([cx - 108, cy - 68, cx - 22, cy + 16], fill=(244, 164, 68), outline=(138, 76, 26), width=5)
    # Ears
    da.polygon([(cx - 98, cy - 54), (cx - 108, cy - 94), (cx - 72, cy - 68)], fill=(244, 164, 68), outline=(138, 76, 26))
    da.polygon([(cx - 56, cy - 68), (cx - 32, cy - 94), (cx - 28, cy - 52)], fill=(244, 164, 68), outline=(138, 76, 26))
    # Cute closed sleeping eyes + whiskers
    da.arc([cx - 92, cy - 36, cx - 68, cy - 18], 0, 180, fill=(76, 42, 18), width=4)
    da.arc([cx - 58, cy - 36, cx - 34, cy - 18], 0, 180, fill=(76, 42, 18), width=4)
    # Curled tail
    da.arc([cx + 42, cy - 16, cx + 114, cy + 40], 270, 90, fill=(232, 138, 46), width=14)

    draw_rotated_box(alb, ox + 210, oy + 225, 220, 120, -6, (255, 248, 228), (176, 36, 44), 5, [("休息中", "heiti", 36, (176, 36, 44)), ("SHOP CAT ON DUTY", "en", 18, (64, 52, 44))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(52, 54, 58), width=12)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alb = Image.new("RGBA", (W, H), (36, 36, 40, 255))
    emit = Image.new("RGBA", (W, H), (0, 0, 0, 255))

    _paint_cafe(alb, emit, 0, 0)
    _paint_bakery(alb, emit, CW, 0)
    _paint_noodle_roast(alb, emit, 0, CH)
    _paint_shutter_cat(alb, emit, CW, CH)

    alb_p = OUT_DIR / "hk_comical_shopfronts_albedo.png"
    emit_p = OUT_DIR / "hk_comical_shopfronts_emit.png"
    alb.convert("RGB").save(alb_p)
    emit.convert("RGB").save(emit_p)
    print(f"[shopfront kit] Wrote crisp 2048x1024 (4x 1024x512) comical shopfronts -> {alb_p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
