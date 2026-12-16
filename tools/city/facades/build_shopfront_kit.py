#!/usr/bin/env python3
"""Generate the shared Tier-1 High-Resolution Comical Hong Kong Shopfront Kit (v3.2).

Produces `assets/city/facades/hk_comical_shopfronts_{albedo,emit}.png` (2048x2048,
8 crisp 1024x512 bays = ~256 px/m, zero extra interior geometry!) following
`.agents/skills/hk-comical-shopfronts/SKILL.md` and `docs/ART_STYLE_GUIDE.md`:
  (0,0) cafe             - Sticker-Bombed HK cafe / cha chaan teng with milk-tea mug
  (1,0) cafe_shadow      - Shadow-Puppet Frosted Glass cafe with juggling waiter silhouette
  (0,1) bakery           - Golden HK bakery with pineapple bun / egg tart display trays
  (1,1) noodle_roast     - HK noodle & roast diner with glowing red lanterns & hanging roast
  (0,2) pharmacy_sticker - HK pharmacy / dispensary with starburst promos & stacked boxes
  (1,2) convenience      - 25-hour HK convenience mart with backlit fridges & fishball promos
  (0,3) shutter_cat      - Corrugated roll-up shutter with sleeping orange HK shop cat
  (1,3) bank_lobby       - Sleek Central granite/marble office & bank glass lobby entrance
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city/street_review/shopfronts"))
from paint import draw_centered, draw_rotated_box, draw_starburst

OUT_DIR = ROOT / "assets/city/facades"
W, H = 2048, 2048
CW, CH = 1024, 512


def _draw_awning(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int, col_a, col_b):
    sw = 48
    for idx, sx in enumerate(range(x0, x0 + w, sw)):
        c = col_a if (idx % 2 == 0) else col_b
        d.rectangle([sx, y0, min(x0 + w, sx + sw), y0 + h], fill=c)
        d.pieslice([sx, y0 + h - 14, min(x0 + w, sx + sw), y0 + h + 14], 0, 180, fill=c)


def _paint_cafe(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(238, 198, 134))
    da.rectangle([ox, oy + 320, ox + CW, oy + CH], fill=(116, 68, 42))
    da.rectangle([ox, oy + 308, ox + CW, oy + 324], fill=(176, 122, 68))
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 312], fill=(155, 108, 52))

    for lx in (ox + 220, ox + 512, ox + 804):
        da.line([(lx, oy + 60), (lx, oy + 128)], fill=(64, 48, 38), width=5)
        da.chord([lx - 34, oy + 114, lx + 34, oy + 162], 180, 360, fill=(58, 44, 36))
        da.ellipse([lx - 20, oy + 132, lx + 20, oy + 156], fill=(255, 244, 198))
        de.ellipse([lx - 26, oy + 126, lx + 26, oy + 162], fill=(255, 218, 128))

    cx, cy = ox + 512, oy + 264
    da.rounded_rectangle([cx - 46, cy - 38, cx + 46, cy + 44], radius=12, fill=(248, 242, 228), outline=(92, 56, 36), width=5)
    da.arc([cx + 34, cy - 22, cx + 74, cy + 24], 270, 90, fill=(248, 242, 228), width=8)
    da.rectangle([cx - 38, cy - 28, cx + 38, cy - 8], fill=(196, 124, 58))
    for sx in (-18, 0, 18):
        da.line([(cx + sx, cy - 50), (cx + sx + 6, cy - 78)], fill=(255, 250, 238), width=5)

    _draw_awning(da, ox, oy, CW, 62, (176, 36, 44), (250, 244, 232))
    draw_starburst(alb, ox + 215, oy + 235, 86, 66, 12, (255, 214, 48), (186, 32, 36), [("奶茶套餐", "heiti", 28, (150, 20, 24)), ("$38", "en", 34, (150, 20, 24))])
    draw_rotated_box(alb, ox + 810, oy + 230, 210, 124, -7, (255, 248, 232), (176, 36, 44), 5, [("凍檸茶少甜", "heiti", 28, (164, 28, 34)), ("常餐全日供應", "heiti", 22, (62, 46, 38))])
    draw_rotated_box(emit, ox + 810, oy + 230, 210, 124, -7, (105, 80, 52), (130, 28, 32), 4, [("凍檸茶少甜", "heiti", 28, (215, 170, 110)), ("常餐全日供應", "heiti", 22, (180, 150, 100))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(48, 42, 38), width=12)


def _paint_cafe_shadow(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    """Shadow-Puppet Frosted Glass Cafe: warm backlit ribbed glass with slapstick waiter silhouette."""
    tile = Image.new("RGBA", (CW, CH), (242, 190, 102, 255))
    td = ImageDraw.Draw(tile)
    # Warm vertical backlit gradient
    for y in range(CH):
        t = y / float(CH)
        r = int(252 - 58 * t)
        g = int(214 - 88 * t)
        b = int(122 - 74 * t)
        td.line([(0, y), (CW, y)], fill=(r, g, b, 255))

    # Draw slapstick dark silhouettes onto a layer and blur for frosted-glass softness
    sil = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sil)
    dark = (58, 32, 18, 215)
    # Booth seated diner on left
    sd.ellipse([175, 225, 245, 295], fill=dark)
    sd.rounded_rectangle([140, 292, 275, 430], radius=28, fill=dark)
    sd.rectangle([260, 355, 430, 380], fill=dark)
    sd.rectangle([332, 375, 360, 500], fill=dark)
    # Waiter on right balancing a wobbling 4-high milk-tea cup tower on a tray!
    sd.ellipse([600, 195, 672, 265], fill=dark)
    sd.polygon([(580, 270), (695, 270), (710, 495), (565, 495)], fill=dark)
    # Raised arm + tray
    sd.line([(675, 305), (768, 250)], fill=dark, width=24)
    sd.rectangle([710, 236, 868, 254], fill=dark)
    # Wobbling cup stack on tray
    for idx, (dx, w_c) in enumerate([(0, 44), (8, 42), (-6, 40), (10, 38)]):
        by = 236 - idx * 36
        sd.rounded_rectangle([768 + dx - w_c // 2, by - 32, 768 + dx + w_c // 2, by], radius=6, fill=dark)
    sil = sil.filter(ImageFilter.GaussianBlur(radius=6))
    tile = Image.alpha_composite(tile, sil)

    # Vertical frosted-glass ribbing
    td = ImageDraw.Draw(tile)
    for rx in range(16, CW - 16, 20):
        td.line([(rx, 64), (rx, CH - 12)], fill=(255, 238, 196, 48), width=3)
        td.line([(rx + 5, 64), (rx + 5, CH - 12)], fill=(120, 74, 34, 36), width=2)

    # Emit map matches warm backlit glass
    em_tile = tile.copy().convert("RGB")
    em_px = em_tile.load()
    for y in range(0, CH, 2):
        for x in range(0, CW, 2):
            r, g, b = em_px[x, y]
            val = (int(r * 0.78), int(g * 0.62), int(b * 0.38))
            em_px[x, y] = val
            if x + 1 < CW: em_px[x + 1, y] = val
            if y + 1 < CH: em_px[x, y + 1] = val
            if x + 1 < CW and y + 1 < CH: em_px[x + 1, y + 1] = val

    # Crisp glass header strip + bus-driver Easter egg sticker (unblurred on outer glass!)
    td.rectangle([0, 0, CW, 62], fill=(42, 48, 56, 255))
    draw_centered(td, CW // 2, 31, "茶餐廳  CHA CHAAN TENG", "heiti", 34, (255, 224, 132))
    draw_rotated_box(tile, 260, 148, 300, 96, -4, (255, 232, 72), (176, 32, 34), 5, [("巴士司機凍飲免費!!", "heiti", 26, (164, 24, 28)), ("BUS DRIVER SPECIAL", "en", 18, (64, 42, 28))])
    td.rectangle([0, 0, CW - 1, CH - 1], outline=(48, 42, 38, 255), width=12)

    alb.paste(tile, (ox, oy))
    emit.paste(em_tile, (ox, oy))


def _paint_bakery(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(246, 214, 152))
    da.rectangle([ox, oy + 318, ox + CW, oy + CH], fill=(146, 94, 48))
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 316], fill=(168, 122, 62))

    for shelf_y in (oy + 220, oy + 310):
        da.rectangle([ox + 44, shelf_y, ox + CW - 44, shelf_y + 12], fill=(112, 68, 36))
        for bx in range(ox + 95, ox + CW - 95, 110):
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
    de.rectangle([ox + 12, oy + 76, ox + CW - 12, oy + 320], fill=(162, 100, 48))

    da.line([(ox + 36, oy + 114), (ox + CW - 36, oy + 114)], fill=(72, 42, 32), width=6)
    for lx in (ox + 180, ox + 512, ox + 844):
        da.ellipse([lx - 42, oy + 102, lx + 42, oy + 196], fill=(214, 38, 34), outline=(250, 206, 86), width=5)
        de.ellipse([lx - 38, oy + 106, lx + 38, oy + 192], fill=(214, 56, 32))
        draw_centered(da, lx, oy + 149, "味", "songti", 42, (255, 224, 110))

    cx, cy = ox + 512, oy + 306
    da.chord([cx - 64, cy - 42, cx + 64, cy + 44], 0, 180, fill=(246, 242, 232), outline=(176, 34, 34), width=5)
    da.line([(cx + 12, cy - 30), (cx + 76, cy - 72)], fill=(86, 52, 32), width=6)
    da.line([(cx + 22, cy - 26), (cx + 84, cy - 58)], fill=(86, 52, 32), width=6)

    _draw_awning(da, ox, oy, CW, 60, (28, 102, 62), (250, 244, 228))
    draw_starburst(alb, ox + 220, oy + 280, 82, 62, 10, (255, 214, 52), (186, 30, 30), [("招牌米線", "heiti", 28, (150, 22, 22)), ("微辣走青", "heiti", 22, (150, 22, 22))])
    draw_rotated_box(alb, ox + 800, oy + 275, 210, 118, -5, (255, 246, 224), (28, 102, 62), 5, [("燒鵝雙拼", "heiti", 30, (176, 32, 32)), ("外賣九折", "heiti", 24, (28, 92, 56))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(52, 40, 36), width=12)


def _paint_pharmacy_sticker(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    """Sticker-Bombed HK Pharmacy with contradictory HK promos & stacked merchandise cartons."""
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(214, 236, 228))
    da.rectangle([ox, oy + 340, ox + CW, oy + CH], fill=(168, 128, 86))
    # Emit map: keep pharmacy night glow tasteful so stickers remain crisp and colorful (never blown-out white!)
    de.rectangle([ox + 16, oy + 72, ox + CW - 16, oy + 335], fill=(66, 94, 84))
    de.rectangle([ox, oy, ox + CW, oy + 64], fill=(16, 78, 52))

    # Bright pharmacy shelves in background
    for sy in (oy + 140, oy + 210, oy + 280):
        da.rectangle([ox + 36, sy, ox + CW - 36, sy + 10], fill=(138, 164, 156))
        for bx in range(ox + 56, ox + CW - 76, 56):
            col = [(236, 92, 82), (82, 176, 134), (244, 206, 78), (94, 156, 214)][(bx // 56) % 4]
            da.rectangle([bx, sy - 44, bx + 40, sy - 2], fill=col)

    # Stacked cardboard cartons pressed against bottom glass
    for cx0, cw_b, ch_b in [(ox + 40, 210, 150), (ox + 265, 195, 132), (ox + 540, 225, 148), (ox + 780, 195, 138)]:
        da.rectangle([cx0, oy + CH - ch_b, cx0 + cw_b, oy + CH - 12], fill=(198, 152, 98), outline=(124, 86, 48), width=5)
        da.line([(cx0 + 12, oy + CH - ch_b + 30), (cx0 + cw_b - 12, oy + CH - ch_b + 30)], fill=(208, 48, 42), width=8)

    # Top mint/green pharmacy valance + Green Cross emblem
    da.rectangle([ox, oy, ox + CW, oy + 64], fill=(24, 122, 84))
    draw_centered(da, ox + CW // 2, oy + 32, "大藥房  DISPENSARY", "heiti", 36, (255, 250, 232))
    # Contradictory HK comedy stickers!
    draw_starburst(alb, ox + 235, oy + 210, 96, 72, 12, (255, 232, 48), (206, 28, 34), [("執笠大清貨!!", "heiti", 24, (176, 18, 24)), ("$10 / 3件", "heiti", 28, (176, 18, 24))])
    draw_rotated_box(alb, ox + 530, oy + 195, 216, 112, 5, (255, 248, 232), (24, 122, 84), 5, [("新張誌慶!", "heiti", 32, (206, 36, 36)), ("最後3天(貼咗3年)", "heiti", 18, (46, 56, 52))])
    draw_rotated_box(alb, ox + 815, oy + 215, 200, 118, -6, (255, 246, 196), (206, 36, 36), 5, [("唔收一千元紙!", "heiti", 24, (176, 22, 26)), ("會員雙倍積分", "heiti", 22, (24, 108, 74))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(42, 58, 52), width=12)


def _paint_convenience(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    """25-Hour HK Convenience Mart with glowing beverage fridges & street snack promos."""
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(238, 244, 248))
    # Emit map: keep convenience mart fridges warmly glowing without clipping to flat white at night!
    de.rectangle([ox + 16, oy + 76, ox + CW - 16, oy + CH - 16], fill=(58, 72, 82))
    for fx0 in (ox + 48, ox + 290, ox + 532, ox + 774):
        de.rectangle([fx0 + 8, oy + 96, fx0 + 198, oy + 460], fill=(82, 102, 114))
    de.rectangle([ox, oy, ox + CW, oy + 66], fill=(76, 48, 34))

    # Glowing refrigerated drink cabinets
    for fx0 in (ox + 48, ox + 290, ox + 532, ox + 774):
        da.rectangle([fx0, oy + 88, fx0 + 206, oy + 468], fill=(214, 234, 244), outline=(72, 92, 108), width=6)
        for sy in range(oy + 150, oy + 440, 68):
            da.rectangle([fx0 + 10, sy, fx0 + 196, sy + 8], fill=(116, 134, 146))
            for bx in range(fx0 + 18, fx0 + 180, 32):
                c = [(220, 56, 48), (44, 148, 86), (242, 178, 38), (52, 128, 212), (242, 242, 238)][(bx // 32) % 5]
                da.rectangle([bx, sy - 42, bx + 22, sy - 2], fill=c)

    # Classic HK striped convenience banner along top
    da.rectangle([ox, oy, ox + CW, oy + 22], fill=(218, 86, 28))
    da.rectangle([ox, oy + 22, ox + CW, oy + 44], fill=(24, 126, 74))
    da.rectangle([ox, oy + 44, ox + CW, oy + 66], fill=(208, 34, 42))
    draw_centered(da, ox + CW // 2, oy + 33, "25小時唔打烊  OPEN 25 HRS", "heiti", 28, (255, 255, 255))

    draw_starburst(alb, ox + 215, oy + 265, 84, 62, 10, (255, 224, 54), (208, 34, 42), [("咖喱魚蛋", "heiti", 28, (168, 22, 26)), ("燒賣 $12", "heiti", 24, (168, 22, 26))])
    draw_rotated_box(alb, ox + 805, oy + 260, 212, 114, -5, (255, 250, 236), (24, 126, 74), 5, [("八達通增值", "heiti", 28, (24, 108, 64)), ("OCTOPUS TOP-UP", "en", 19, (64, 68, 72))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(46, 52, 58), width=12)


def _paint_shutter_cat(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(164, 168, 174))
    for sy in range(oy + 72, oy + CH - 10, 22):
        da.line([(ox + 12, sy), (ox + CW - 12, sy)], fill=(128, 132, 138), width=4)
        da.line([(ox + 12, sy + 4), (ox + CW - 12, sy + 4)], fill=(186, 190, 196), width=2)

    da.rectangle([ox + 12, oy + 12, ox + CW - 12, oy + 68], fill=(248, 224, 162))
    de.rectangle([ox + 16, oy + 16, ox + CW - 16, oy + 64], fill=(195, 148, 72))

    bx0, by0, bx1, by1 = ox + 360, oy + 365, ox + 664, oy + 498
    da.rectangle([bx0, by0, bx1, by1], fill=(192, 146, 94), outline=(112, 78, 44), width=6)
    draw_centered(da, (bx0 + bx1) // 2, (by0 + by1) // 2, "HK 雜貨", "heiti", 34, (112, 74, 40))

    cx, cy = ox + 512, oy + 332
    da.ellipse([cx - 88, cy - 42, cx + 88, cy + 44], fill=(238, 152, 58), outline=(138, 76, 26), width=5)
    da.ellipse([cx - 108, cy - 68, cx - 22, cy + 16], fill=(244, 164, 68), outline=(138, 76, 26), width=5)
    da.polygon([(cx - 98, cy - 54), (cx - 108, cy - 94), (cx - 72, cy - 68)], fill=(244, 164, 68), outline=(138, 76, 26))
    da.polygon([(cx - 56, cy - 68), (cx - 32, cy - 94), (cx - 28, cy - 52)], fill=(244, 164, 68), outline=(138, 76, 26))
    da.arc([cx - 92, cy - 36, cx - 68, cy - 18], 0, 180, fill=(76, 42, 18), width=4)
    da.arc([cx - 58, cy - 36, cx - 34, cy - 18], 0, 180, fill=(76, 42, 18), width=4)
    da.arc([cx + 42, cy - 16, cx + 114, cy + 40], 270, 90, fill=(232, 138, 46), width=14)

    draw_rotated_box(alb, ox + 210, oy + 225, 220, 120, -6, (255, 248, 228), (176, 36, 44), 5, [("貓店長當值中", "heiti", 28, (176, 36, 44)), ("SHOP CAT ON DUTY", "en", 18, (64, 52, 44))])
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(52, 54, 58), width=12)


def _paint_bank_lobby(alb: Image.Image, emit: Image.Image, ox: int, oy: int):
    """Sleek Central commercial office & bank glass lobby with realistic 1-point interior depth."""
    da, de = ImageDraw.Draw(alb), ImageDraw.Draw(emit)
    # 1) Recessed architectural lobby interior backdrop (warm travertine stone & dark marble floor)
    da.rectangle([ox, oy, ox + CW, oy + CH], fill=(46, 44, 42))
    de.rectangle([ox, oy, ox + CW, oy + CH], fill=(12, 11, 10))

    # Recessed coffered ceiling perspective trapezoid (dark soffit -> warm lit back lobby)
    da.polygon([(ox, oy), (ox + CW, oy), (ox + 840, oy + 128), (ox + 184, oy + 128)], fill=(66, 62, 56))
    # Warm travertine marble feature back wall with vertical architectural stone panel joints
    bw0, by0, bw1, by1 = ox + 184, oy + 128, ox + 840, oy + 372
    for y in range(by0, by1):
        t = (y - by0) / max(1.0, float(by1 - by0))
        # Subtle warm top cove-light wash fading gently down
        r = int(204 - 56 * t)
        g = int(178 - 54 * t)
        b = int(136 - 46 * t)
        da.line([(bw0, y), (bw1, y)], fill=(r, g, b))
        de.line([(bw0 + 8, y), (bw1 - 8, y)], fill=(int(r * 0.52), int(g * 0.42), int(b * 0.24)))
    for px in range(bw0 + 82, bw1, 82):
        da.line([(px, by0), (px, by1)], fill=(138, 120, 96), width=2)
    # Recessed warm linear cove light along top of back wall
    da.rectangle([bw0 + 8, by0, bw1 - 8, by0 + 16], fill=(255, 240, 200))
    de.rectangle([bw0 + 8, by0, bw1 - 8, by0 + 16], fill=(245, 198, 118))

    # Left & right angled side lobby walls (1-point perspective depth!)
    da.polygon([(ox, oy), (bw0, by0), (bw0, by1), (ox, oy + CH)], fill=(96, 86, 74))
    da.polygon([(ox + CW, oy), (bw1, by0), (bw1, by1), (ox + CW, oy + CH)], fill=(96, 86, 74))
    de.polygon([(ox + 16, oy + 40), (bw0, by0), (bw0, by1), (ox + 16, oy + CH - 20)], fill=(38, 30, 20))
    de.polygon([(ox + CW - 16, oy + 40), (bw1, by0), (bw1, by1), (ox + CW - 16, oy + CH - 20)], fill=(38, 30, 20))

    # Polished dark granite lobby floor with warm reflection strip
    da.polygon([(ox, oy + CH), (bw0, by1), (bw1, by1), (ox + CW, oy + CH)], fill=(44, 42, 40))
    da.polygon([(ox + 220, oy + CH), (bw0 + 110, by1), (bw1 - 110, by1), (ox + CW - 220, oy + CH)], fill=(64, 58, 50))
    de.polygon([(ox + 260, oy + CH), (bw0 + 140, by1), (bw1 - 140, by1), (ox + CW - 260, oy + CH)], fill=(36, 28, 18))

    # Sleek modern dark-stone & bronze concierge desk centered in back lobby
    da.rectangle([ox + 372, oy + 312, ox + 652, oy + 382], fill=(56, 52, 48), outline=(146, 126, 98), width=3)
    da.rectangle([ox + 380, oy + 322, ox + 644, oy + 332], fill=(168, 146, 112))

    # Recessed architectural ceiling downlights (soft perspective ellipses, not crude dots)
    for row_y, rx, ry, xs in [
        (oy + 54, 24, 9, [ox + 240, ox + 512, ox + 784]),
        (oy + 98, 18, 6, [ox + 300, ox + 512, ox + 724]),
    ]:
        for lx in xs:
            da.ellipse([lx - rx, row_y - ry, lx + rx, row_y + ry], fill=(255, 244, 212))
            de.ellipse([lx - rx - 4, row_y - ry - 2, lx + rx + 4, row_y + ry + 2], fill=(235, 188, 108))

    # Crisp exterior brushed-steel frameless double glass doors + transom + subtle glass sheen
    da.rectangle([ox, oy + 96, ox + CW, oy + 108], fill=(176, 182, 188))
    for mx in (ox + 256, ox + 512, ox + 768):
        da.rectangle([mx - 3, oy + 108, mx + 3, oy + CH], fill=(162, 168, 174))
    # Brushed steel vertical pull handles
    for hx in (ox + 480, ox + 544):
        da.rounded_rectangle([hx - 5, oy + 265, hx + 5, oy + 408], radius=4, fill=(214, 218, 224), outline=(74, 78, 84), width=2)
    # Subtle glass safety strip + PUSH mark
    da.rectangle([ox + 12, oy + 328, ox + CW - 12, oy + 338], fill=(192, 198, 204))
    draw_centered(da, ox + 440, oy + 333, "推 PUSH", "heiti", 16, (44, 48, 54))
    da.rectangle([ox, oy, ox + CW - 1, oy + CH - 1], outline=(38, 40, 44), width=14)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alb = Image.new("RGBA", (W, H), (36, 36, 40, 255))
    emit = Image.new("RGBA", (W, H), (0, 0, 0, 255))

    _paint_cafe(alb, emit, 0, 0)
    _paint_cafe_shadow(alb, emit, CW, 0)
    _paint_bakery(alb, emit, 0, CH)
    _paint_noodle_roast(alb, emit, CW, CH)
    _paint_pharmacy_sticker(alb, emit, 0, CH * 2)
    _paint_convenience(alb, emit, CW, CH * 2)
    _paint_shutter_cat(alb, emit, 0, CH * 3)
    _paint_bank_lobby(alb, emit, CW, CH * 3)

    alb_p = OUT_DIR / "hk_comical_shopfronts_albedo.png"
    emit_p = OUT_DIR / "hk_comical_shopfronts_emit.png"
    alb.convert("RGB").save(alb_p)
    emit.convert("RGB").save(emit_p)
    print(f"[shopfront kit] Wrote crisp 2048x2048 (8x 1024x512) HK shopfronts -> {alb_p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
