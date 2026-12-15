"""Generate high-resolution PIL textures and 3D scene geometry for the 7 comical
zero-interior-geo shopfront ideas + Baseline + Best-Of Mix in captures/shopfront_study/.

Reuses the exact Hong Kong tong lau street, signs, sidewalk, and camera framing
from tools/city/street_review/ so comparisons are 100% apples-to-apples!
"""
import json, math, random, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[4]
STUDY = ROOT / "captures/shopfront_study"
SRC_KIT = ROOT / "captures/atlas_kit"
REVIEW_DIR = ROOT / "tools/city/street_review"
sys.path.insert(0, str(REVIEW_DIR))

for d in ["textures", "frames"]:
    (STUDY / d).mkdir(parents=True, exist_ok=True)

# Copy existing sign textures & base geometry from captures/atlas_kit so we reuse the exact signs + street
if not (SRC_KIT / "geometry.json").exists():
    raise RuntimeError("Expected captures/atlas_kit/geometry.json to exist.")

for tex in (SRC_KIT / "textures").glob("*.png"):
    dst = STUDY / "textures" / tex.name
    shutil.copy2(tex, dst)

(STUDY / "project.godot").write_text(
    "config_version=5\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=820\n"
)

# ---------------------------------------------------------------------------
# Font helpers (macOS Traditional HK CJK fonts per city-block-retexture skill)
# ---------------------------------------------------------------------------
from paint import (get_font, draw_centered, draw_rotated_box, draw_starburst, add_glass_sheen, draw_shop_frame)

# Shop identity metadata matching the 4 street bays in atlas_kit (left -> right)
BAYS = [
    {"id": 0, "zh": "雲鶴古玩", "en": "CLOUD CRANE ANTIQUES", "frame": (118, 34, 42, 255), "hex": "76222a", "accent": "ffe082"},
    {"id": 1, "zh": "翠韻餐廳", "en": "TSUI WAN CAFE", "frame": (19, 98, 62, 255), "hex": "13623e", "accent": "ffdc75"},
    {"id": 2, "zh": "威臣氏", "en": "WEXSONS PHARMACY", "frame": (0, 128, 128, 255), "hex": "008080", "accent": "aefce6"},
    {"id": 3, "zh": "廿五時便利", "en": "HOUR25 MART", "frame": (26, 110, 74, 255), "hex": "1a6e4a", "accent": "ff9b26"},
]

W, H = 1024, 540  # ~5.0m x 2.64m bay aspect ratio (~205 px/m, super crisp!)

# ---------------------------------------------------------------------------
# IDEA 1: STICKER-BOMBED GLASS ("You Literally Can't See Inside!")
# ---------------------------------------------------------------------------
def gen_idea1_textures():
    bay_stickers = [
        # Bay 0: Antiques
        {
            "bg_top": (245, 220, 178), "bg_bot": (132, 92, 62),
            "boxes": [("清朝花樽? 易碎", 180), ("老字號貨倉", 840)],
            "star": ("真古董!", "(應該係)", (255, 232, 42), (185, 18, 18)),
            "cards": [
                (210, 165, 270, 115, -3, (235, 38, 38), (255, 228, 92), [("執笠大清貨!!", "heiti", 36, "#fff5b8"), ("(新張誌慶!)", "heiti", 22, "#ffffff")]),
                (520, 355, 280, 110, 2, (255, 252, 235), (30, 30, 30), [("歡迎議價", "songti", 34, "#b81414"), ("唔好講到太離譜", "heiti", 22, "#222222")]),
                (820, 185, 255, 115, 3, (28, 140, 212), (255, 255, 255), [("冷氣勁凍!!", "heiti", 34, "#ffffff"), ("ARCTIC AC ON", "en", 20, "#d6f5ff")]),
                (225, 325, 245, 96, 2, (175, 255, 74), (20, 20, 20), [("全場七折起", "heiti", 30, "#111111"), ("睇啱就帶走!", "heiti", 22, "#c21010")]),
            ],
        },
        # Bay 1: Cafe (Tsui Wan)
        {
            "bg_top": (255, 234, 172), "bg_bot": (182, 112, 48),
            "boxes": [("淡奶 48罐", 190), ("菠蘿包盒", 830)],
            "star": ("新鮮出爐!", "菠蘿油 $14", (255, 234, 30), (204, 20, 20)),
            "cards": [
                (205, 160, 275, 128, -2, (255, 253, 242), (196, 28, 28), [("今日特餐 $42", "heiti", 34, "#c41c1c"), ("叉燒煎蛋飯+奶茶", "heiti", 22, "#1c1c1c"), ("巴士司機加底免費!", "heiti", 20, "#0b6e4f")]),
                (825, 168, 260, 120, 3, (240, 36, 36), (255, 232, 92), [("凍飲加 $3", "heiti", 36, "#fff7b0"), ("走冰唔減價!", "heiti", 24, "#ffffff")]),
                (520, 355, 265, 108, -2, (255, 230, 56), (25, 25, 25), [("唔收一千元紙!", "heiti", 28, "#b81414"), ("NO $1000 NOTES", "en", 20, "#181818")]),
                (815, 315, 245, 98, -3, (255, 62, 138), (255, 255, 255), [("奶茶滑過絲襪", "heiti", 28, "#ffffff"), ("SILK MILK TEA!", "en", 19, "#ffe96b")]),
            ],
        },
        # Bay 2: Pharmacy (Wexsons)
        {
            "bg_top": (212, 252, 244), "bg_bot": (84, 152, 146),
            "boxes": [("捲紙 12條", 195), ("藥油箱", 835)],
            "star": ("最後3天!", "(貼咗3年)", (255, 236, 20), (210, 18, 18)),
            "cards": [
                (210, 165, 275, 120, -3, (255, 42, 118), (255, 255, 255), [("瘋狂大激減!!", "heiti", 36, "#fff466"), ("買二送一 · 搶呀!", "heiti", 22, "#ffffff")]),
                (820, 175, 265, 120, 2, (166, 255, 66), (18, 18, 18), [("$10 / 3件!!", "heiti", 38, "#111111"), ("買到賺到!", "heiti", 24, "#c91414")]),
                (515, 355, 275, 110, 1, (24, 142, 214), (255, 255, 255), [("冷氣超強勁!", "heiti", 34, "#ffffff"), ("企鵝都著羽絨!", "heiti", 22, "#d8f6ff")]),
                (215, 325, 250, 98, 2, (255, 250, 236), (16, 112, 92), [("會員雙倍積分", "heiti", 28, "#0d6e4f"), ("VIP POINTS x2", "en", 20, "#222222")]),
            ],
        },
        # Bay 3: Hour25 Mart
        {
            "bg_top": (255, 246, 206), "bg_bot": (150, 134, 96),
            "boxes": [("檸檬茶 x24", 185), ("杯麵 x48", 835)],
            "star": ("老闆瘋咗!", "勁減$9.9", (255, 52, 130), (255, 255, 255)),
            "cards": [
                (208, 165, 270, 118, -2, (255, 232, 36), (200, 18, 18), [("25小時唔打烊!", "heiti", 32, "#c21414"), ("OPEN 25 HOURS", "en", 22, "#111111")]),
                (822, 165, 265, 118, 3, (235, 36, 36), (255, 236, 112), [("咖喱魚蛋 $12", "heiti", 34, "#fff6b0"), ("燒賣十粒 $15!", "heiti", 24, "#ffffff")]),
                (515, 355, 268, 108, -2, (255, 253, 240), (20, 20, 20), [("交通卡增值", "heiti", 32, "#0d6e4f"), ("歡迎掃碼 · 唔收大紙", "heiti", 20, "#b81414")]),
                (212, 325, 250, 98, 2, (32, 168, 92), (255, 255, 255), [("雪糕買一送一", "heiti", 28, "#ffffff"), ("ICE CREAM 1+1", "en", 19, "#ffe970")]),
            ],
        },
    ]
    for i, cfg in enumerate(bay_stickers):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        for y in range(H):
            t = y / (H - 1)
            col = tuple(int(cfg["bg_top"][c] * (1 - t) + cfg["bg_bot"][c] * t) for c in range(3)) + (255,)
            d.line([(0, y), (W, y)], fill=col)
        # Pressed cardboard boxes at bottom + sleeping orange cat!
        for txt, bx in cfg["boxes"]:
            d.rectangle([bx - 135, 395, bx + 135, H - 45], fill=(198, 150, 92, 255), outline=(112, 74, 34, 255), width=5)
            d.line([(bx - 135, 422), (bx + 135, 422)], fill=(158, 114, 62, 255), width=6)
            draw_centered(d, bx, 458, txt, "heiti", 26, (82, 48, 18))
        # Cute sleeping orange shop cat on left box
        d.ellipse([125, 358, 230, 404], fill=(242, 152, 54, 255), outline=(102, 54, 12, 255), width=4)
        d.ellipse([108, 360, 154, 398], fill=(242, 152, 54, 255), outline=(102, 54, 12, 255), width=4)
        d.polygon([(114, 362), (120, 344), (132, 360)], fill=(242, 152, 54, 255))
        d.polygon([(134, 360), (144, 344), (149, 364)], fill=(242, 152, 54, 255))
        draw_centered(d, 250, 362, "zZz", "en", 22, (255, 255, 255))

        for cx, cy, cw, ch, ang, bg, ol, lines in cfg["cards"]:
            draw_rotated_box(im, cx, cy, cw, ch, ang, bg, ol, 5, lines)
        st1, st2, sfill, sol = cfg["star"]
        draw_starburst(im, 515, 168, 118, 86, 14, sfill, sol, [
            (st1, "heiti", 34, sol if sfill[1] > 180 else "#fff8b0"),
            (st2, "heiti", 22, "#181818" if sfill[1] > 180 else "#ffffff"),
        ])
        add_glass_sheen(im, 42)
        draw_shop_frame(im, BAYS[i]["frame"])
        im.convert("RGB").save(STUDY / f"textures/idea1_bay{i}.png")

# ---------------------------------------------------------------------------
# IDEA 2: SHADOW-PUPPET FROSTED GLASS ("Silhouette Comedy Theater")
# ---------------------------------------------------------------------------
def gen_idea2_textures():
    for i in range(4):
        # Warm backlit frosted glass base
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        palettes = [
            ((255, 236, 176), (222, 134, 58)),  # Bay 0 warm amber
            ((255, 242, 166), (235, 122, 40)),  # Bay 1 roast-shop golden glow
            ((210, 255, 236), (62, 186, 162)),  # Bay 2 mint pharmacy glow
            ((255, 244, 196), (232, 158, 62)),  # Bay 3 warm convenience glow
        ]
        c0, c1 = palettes[i]
        for y in range(H):
            t = y / (H - 1)
            col = tuple(int(c0[k] * (1 - t) + c1[k] * t) for k in range(3)) + (255,)
            d.line([(0, y), (W, y)], fill=col)

        # Draw silhouette on separate layer, then Gaussian blur to simulate frosted glass!
        sil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sil)
        ink = (36, 20, 14, 228) if i != 2 else (14, 44, 48, 224)

        if i == 0:
            # Antique shop: Master potter balancing a comically tall wobbling vase + cat swatting a jar!
            sd.rectangle([60, 415, 964, H], fill=ink)
            # Giant wobbling vase tower
            sd.ellipse([200, 270, 340, 420], fill=ink)
            sd.rectangle([244, 195, 296, 285], fill=ink)
            sd.ellipse([212, 115, 326, 215], fill=ink)
            sd.ellipse([235, 65, 305, 126], fill=ink)
            # Panicking shopkeeper holding it steady
            sd.ellipse([420, 185, 504, 268], fill=ink)
            sd.polygon([(395, 285), (525, 285), (545, 425), (380, 425)], fill=ink)
            sd.line([(415, 308), (315, 230)], fill=ink, width=28)
            sd.line([(415, 328), (310, 320)], fill=ink, width=26)
            # Cat on right pedestal knocking over a vase!
            sd.rectangle([710, 300, 860, 425], fill=ink)
            sd.ellipse([725, 240, 795, 305], fill=ink)
            sd.ellipse([758, 202, 812, 255], fill=ink)
            sd.polygon([(764, 210), (770, 182), (786, 206)], fill=ink)
            sd.polygon([(788, 206), (806, 182), (808, 214)], fill=ink)
            # Tilted falling vase
            sd.polygon([(835, 235), (892, 218), (924, 308), (855, 324)], fill=ink)
        elif i == 1:
            # Tsui Wan Cafe: Hanging roast ducks + chef chopping cleaver + waiter balancing 8-cup milk tea tower!
            sd.rectangle([40, 88, 984, 102], fill=ink)
            for dx in [135, 245, 355]:
                sd.line([(dx, 96), (dx, 135)], fill=ink, width=8)
                sd.ellipse([dx - 38, 130, dx + 38, 238], fill=ink)
                sd.ellipse([dx - 16, 232, dx + 16, 272], fill=ink)
            # Frantic chef with giant cleaver
            sd.rectangle([60, 420, 450, H], fill=ink)
            sd.ellipse([435, 225, 512, 302], fill=ink)
            sd.polygon([(412, 315), (536, 315), (550, 480), (400, 480)], fill=ink)
            sd.line([(430, 345), (330, 295)], fill=ink, width=26)
            sd.rectangle([265, 230, 348, 308], fill=ink)  # Huge cleaver!
            # Right side: Waiter balancing 7-cup wobbling milk tea tower!
            sd.ellipse([760, 220, 836, 296], fill=ink)
            sd.polygon([(735, 310), (862, 310), (878, 490), (722, 490)], fill=ink)
            sd.line([(745, 342), (655, 328)], fill=ink, width=24)
            sd.rectangle([585, 312, 720, 326], fill=ink)  # Tray
            for k in range(5):
                ox = int(math.sin(k * 0.7) * 14)
                sd.rectangle([622 + ox, 270 - k * 42, 682 + ox, 310 - k * 42], fill=ink)
        elif i == 2:
            # Pharmacy: Herbalist tossing giant herbs into steaming cauldron + giant vitamin pyramid
            sd.ellipse([140, 300, 390, 490], fill=ink)  # Cauldron
            sd.ellipse([465, 190, 545, 270], fill=ink)  # Pharmacist
            sd.polygon([(438, 282), (572, 282), (590, 490), (420, 490)], fill=ink)
            sd.line([(455, 315), (345, 210)], fill=ink, width=26)  # Tossing herbs!
            # Floating herbs/capsules mid-air
            for px, py in [(230, 175), (295, 145), (340, 195), (265, 235)]:
                sd.rounded_rectangle([px - 28, py - 14, px + 28, py + 14], radius=14, fill=ink)
            # Giant toilet-paper/box stack silhouette on right
            for k in range(4):
                sd.rectangle([710 + k * 8, 410 - k * 74, 895 + k * 8, 480 - k * 74], fill=ink)
        else:
            # Convenience store: Cashier scanning infinity queue + waving microwave steam + fishball pot
            sd.rectangle([60, 390, 964, H], fill=ink)
            # Cashier
            sd.ellipse([210, 195, 290, 275], fill=ink)
            sd.polygon([(182, 288), (318, 288), (332, 420), (170, 420)], fill=ink)
            sd.line([(302, 325), (402, 290)], fill=ink, width=24)
            # Giant tower of cup noodles being scanned!
            for k in range(5):
                sd.polygon([(410, 385 - k * 48), (478, 385 - k * 48), (488, 342 - k * 48), (400, 342 - k * 48)], fill=ink)
            # Customer holding 3 giant drink bottles
            sd.ellipse([710, 175, 792, 258], fill=ink)
            sd.polygon([(684, 272), (822, 272), (838, 425), (670, 425)], fill=ink)
            for bx in [595, 632, 668]:
                sd.rounded_rectangle([bx, 235, bx + 28, 365], radius=10, fill=ink)

        sil = sil.filter(ImageFilter.GaussianBlur(radius=6.5))
        im.alpha_composite(sil)

        # Vertical ribbed frosted-glass lines
        rib = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rib)
        for rx in range(0, W, 16):
            rd.rectangle([rx, 0, rx + 7, H], fill=(255, 255, 255, 26))
            rd.rectangle([rx + 8, 0, rx + 11, H], fill=(0, 0, 0, 18))
        im.alpha_composite(rib)
        add_glass_sheen(im, 32)
        draw_shop_frame(im, BAYS[i]["frame"])
        im.convert("RGB").save(STUDY / f"textures/idea2_bay{i}.png")

# ---------------------------------------------------------------------------
# IDEA 3: SIDEWALK SPILLOVER BAS-RELIEF (Flat quiet backdrop + loud 3D sidewalk props!)
# ---------------------------------------------------------------------------
def gen_idea3_textures():
    # Clean flat glazed shopfronts (so the 3D exterior props own the comedy)
    for i in range(4):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        top_c = [(64, 52, 54), (48, 72, 60), (36, 76, 86), (52, 76, 66)][i]
        bot_c = [(28, 22, 26), (22, 34, 28), (18, 38, 44), (24, 36, 30)][i]
        for y in range(H):
            t = y / (H - 1)
            col = tuple(int(top_c[k] * (1 - t) + bot_c[k] * t) for k in range(3)) + (255,)
            d.line([(0, y), (W, y)], fill=col)
        # Warm interior glow strip at top
        d.rectangle([30, 34, W - 30, 120], fill=(255, 222, 152, 130))
        add_glass_sheen(im, 54)
        draw_shop_frame(im, BAYS[i]["frame"])
        im.convert("RGB").save(STUDY / f"textures/idea3_bay{i}.png")

    # Sidewalk prop textures:
    # 1. Toilet paper pack texture
    tp = Image.new("RGB", (512, 256), "#f6f7f2")
    d = ImageDraw.Draw(tp)
    d.rectangle([10, 10, 502, 246], outline="#1b8ad6", width=12)
    draw_centered(d, 256, 98, "特厚捲紙 12卷", "heiti", 58, "#1b8ad6")
    draw_centered(d, 256, 184, "$28 勁抵! 仲高過人!", "heiti", 42, "#d41e24")
    tp.save(STUDY / "textures/prop_tp.png")

    # 2. Arguing A-frame board A ("Cheapest in HK! ->")
    af1 = Image.new("RGB", (384, 512), "#ffe636")
    d = ImageDraw.Draw(af1)
    d.rectangle([12, 12, 372, 500], outline="#181c24", width=12)
    draw_centered(d, 192, 115, "全港最平!", "heiti", 68, "#c91418")
    draw_centered(d, 192, 220, "今日大減價", "heiti", 48, "#141414")
    draw_centered(d, 192, 325, "CHEAPEST", "en", 48, "#141414")
    draw_centered(d, 192, 410, "IN HK!! >>", "en", 52, "#c91418")
    af1.save(STUDY / "textures/prop_aframe_a.png")

    # 3. Arguing A-frame board B ("<< Neighbor is lying! I'M cheapest!")
    af2 = Image.new("RGB", (384, 512), "#df242c")
    d = ImageDraw.Draw(af2)
    d.rectangle([12, 12, 372, 500], outline="#ffe636", width=12)
    draw_centered(d, 192, 112, "<< 隔離講大話", "heiti", 48, "#ffe636")
    draw_centered(d, 192, 220, "我先係最平!", "heiti", 56, "#ffffff")
    draw_centered(d, 192, 330, "LIAR NEXT", "en", 46, "#ffe636")
    draw_centered(d, 192, 412, "DOOR!! <<", "en", 50, "#ffffff")
    af2.save(STUDY / "textures/prop_aframe_b.png")

    # 4. Cardboard price spike ("生猛!! $98" & "真古董?")
    sp1 = Image.new("RGB", (384, 220), "#e8c884")
    d = ImageDraw.Draw(sp1)
    d.rectangle([8, 8, 376, 212], outline="#5c3a14", width=10)
    draw_centered(d, 192, 78, "生猛鮮貨!!", "heiti", 54, "#c21414")
    draw_centered(d, 192, 158, "$38 / 份!", "heiti", 48, "#181818")
    sp1.save(STUDY / "textures/prop_card_fresh.png")

    sp2 = Image.new("RGB", (384, 220), "#ffe97a")
    d = ImageDraw.Draw(sp2)
    d.rectangle([8, 8, 376, 212], outline="#b81c22", width=10)
    draw_centered(d, 192, 78, "秘製古玩箱", "songti", 52, "#8a1414")
    draw_centered(d, 192, 158, "請勿大力搖!", "heiti", 40, "#1c1c1c")
    sp2.save(STUDY / "textures/prop_card_antique.png")

# ---------------------------------------------------------------------------
# IDEA 4: ROLL-UP SHUTTER GAGS & PEEKING SHOP CAT (貓店長)
# ---------------------------------------------------------------------------
def gen_idea4_textures():
    def draw_corrugated(d, y0, y1, base=(128, 138, 150)):
        for y in range(y0, y1, 14):
            d.rectangle([0, y, W, y + 6], fill=base)
            d.rectangle([0, y + 6, W, y + 10], fill=(base[0] - 28, base[1] - 28, base[2] - 26))
            d.rectangle([0, y + 10, W, y + 14], fill=(base[0] + 22, base[1] + 22, base[2] + 20))
        d.rectangle([0, y1 - 14, W, y1], fill=(66, 74, 86))

    configs = [
        # Bay 0: Closed shutter with Mark Six lottery excuse + drain-clear stencil
        ("closed", "老闆中咗六合彩", "今日休息 · 聽日再睇心情", "BOSS WON LOTTERY · CLOSED", "通渠 555-0199", "請勿泊車!"),
        # Bay 1: PEEKING CAT GAP! (shutter down to 72%, golden light + shop cat + glowing yellow eyes!)
        ("peek", "去咗飲茶 15分鐘返", "(已貼足四個鐘)", "WENT FOR DIM SUM · 15 MIN", "名牌冷氣", "貓店長睇舖"),
        # Bay 2: Half-open shutter showing red slippers + legs + stacked tissue boxes!
        ("half", "午市休息 · 勿催", "點貨中 請稍候", "RESTOCKING · WAIT A SEC", "通渠 · 開鎖", "特價紙巾"),
        # Bay 3: Low glowing slit + watching football notice
        ("slit", "睇波唔開門!", "贏波聽日全場九折", "WATCHING FOOTBALL TONIGHT", "25小時?", "請勿泊車 放氣!"),
    ]
    for i, (mode, t1, t2, t3, st_l, st_r) in enumerate(configs):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        # Warm glowing gap behind shutter
        for y in range(H):
            t = y / (H - 1)
            col = (255, int(232 - 65 * t), int(146 - 78 * t), 255)
            d.line([(0, y), (W, y)], fill=col)
        # Floor inside
        d.rectangle([0, H - 72, W, H], fill=(138, 92, 54, 255))

        if mode == "peek":
            # Black Shop Cat (貓店長) peeking under the shutter with glowing yellow eyes!
            d.ellipse([240, H - 140, 390, H - 24], fill=(28, 22, 22, 255))
            d.ellipse([268, H - 188, 362, H - 102], fill=(28, 22, 22, 255))
            d.polygon([(274, H - 172), (282, H - 214), (308, H - 180)], fill=(28, 22, 22, 255))
            d.polygon([(322, H - 180), (348, H - 214), (356, H - 172)], fill=(28, 22, 22, 255))
            # Glowing eyes
            d.ellipse([288, H - 156, 310, H - 138], fill=(255, 240, 72, 255))
            d.ellipse([322, H - 156, 344, H - 138], fill=(255, 240, 72, 255))
            # Cat manager badge next to cat
            draw_rotated_box(im, 535, H - 94, 260, 72, -2, (255, 232, 66, 255), (24, 24, 24, 255), 4, [
                ("貓店長當值中", "heiti", 34, "#b81414")
            ])
            sh_y = int(H * 0.65)
        elif mode == "half":
            # Shopkeeper's legs & iconic HK red plastic slippers + boxes!
            d.rounded_rectangle([620, 260, 668, H - 46], radius=14, fill=(44, 58, 82, 255))
            d.rounded_rectangle([700, 260, 748, H - 46], radius=14, fill=(44, 58, 82, 255))
            d.ellipse([608, H - 62, 682, H - 26], fill=(224, 38, 38, 255))
            d.ellipse([688, H - 62, 762, H - 26], fill=(224, 38, 38, 255))
            # Cardboard box + peeking tabby cat
            d.rectangle([140, 360, 390, H - 30], fill=(198, 152, 92, 255), outline=(105, 68, 28, 255), width=5)
            draw_centered(d, 265, 438, "特價紙巾箱", "heiti", 32, (82, 46, 16))
            sh_y = int(H * 0.52)
        elif mode == "slit":
            # Low bright golden slit with two pairs of glowing cat eyes!
            for cx in [320, 680]:
                d.ellipse([cx - 32, H - 72, cx + 32, H - 18], fill=(24, 20, 22, 255))
                d.ellipse([cx - 18, H - 56, cx - 4, H - 44], fill=(255, 242, 82, 255))
                d.ellipse([cx + 4, H - 56, cx + 18, H - 44], fill=(255, 242, 82, 255))
            sh_y = int(H * 0.84)
        else:
            sh_y = H - 22

        # Draw shutter panel from top to sh_y
        draw_corrugated(d, 0, sh_y, base=[(132, 140, 152), (124, 144, 136), (122, 142, 152), (138, 142, 148)][i])
        # Stencils on shutter
        if sh_y > 140:
            draw_centered(d, 220, 88, st_l, "heiti", 38, (30, 42, 58, 185))
            draw_centered(d, 800, 88, st_r, "heiti", 40, (186, 28, 34, 205))
        # Taped funny A4 notice
        ny = min(sh_y - 110, 255)
        if ny > 115:
            draw_rotated_box(im, 512, ny, 480, 175, -2 if i % 2 == 0 else 2,
                             (255, 253, 238, 255), (28, 28, 28, 255), 5, [
                                 (t1, "heiti", 44, "#c91818"),
                                 (t2, "heiti", 28, "#1c2430"),
                                 (t3, "en", 20, "#5c6878"),
                             ])
            # Masking tape strips on corners
            d.rectangle([258, ny - 92, 314, ny - 74], fill=(248, 204, 112, 220))
            d.rectangle([710, ny - 92, 766, ny - 74], fill=(248, 204, 112, 220))

        # Top shutter housing box
        d.rectangle([0, 0, W, 38], fill=(44, 52, 64, 255))
        draw_shop_frame(im, BAYS[i]["frame"], show_mullions=False)
        im.convert("RGB").save(STUDY / f"textures/idea4_bay{i}.png")

# ---------------------------------------------------------------------------
# IDEA 5: HK COMIC / POP-ART STORYBOOK WINDOW ("Embrace the Flatness!")
# ---------------------------------------------------------------------------
def gen_idea5_textures():
    def halftone_bg(im, bg_col, ray_col):
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, H], fill=bg_col)
        # Bold radial comic burst rays
        cx, cy = W // 2, int(H * 0.56)
        for k in range(16):
            a0 = k * math.pi / 8
            a1 = a0 + math.pi / 16
            pts = [(cx, cy), (cx + math.cos(a0) * 700, cy + math.sin(a0) * 700),
                   (cx + math.cos(a1) * 700, cy + math.sin(a1) * 700)]
            d.polygon(pts, fill=ray_col)
        # Halftone dots along edges
        for x in range(24, W, 28):
            for y in range(24, H, 28):
                if x < 160 or x > W - 160 or y < 90:
                    d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(0, 0, 0, 26))

    def speech_bubble(im, x0, y0, x1, y1, tail_pt, lines):
        d = ImageDraw.Draw(im)
        d.polygon([(int((x0 + x1) * 0.45), y1 - 8), (int((x0 + x1) * 0.58), y1 - 8), tail_pt], fill=(255, 255, 255, 255), outline=(18, 18, 18, 255))
        d.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=(255, 255, 255, 255), outline=(18, 18, 18, 255), width=8)
        n = len(lines)
        for idx, (txt, st, sz, col) in enumerate(lines):
            draw_centered(d, (x0 + x1) / 2, y0 + (y1 - y0) * (idx + 0.5) / n, txt, st, sz, col)

    # Bay 0: Smug Ming Vase wearing sunglasses ("真定假? 唔話你知!")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    halftone_bg(im, (242, 224, 192, 255), (232, 198, 146, 255))
    d = ImageDraw.Draw(im)
    # Bold cartoon blue-and-white vase
    d.ellipse([332, 200, 692, 510], fill=(248, 252, 255, 255), outline=(16, 16, 16, 255), width=10)
    d.rounded_rectangle([422, 118, 602, 232], radius=18, fill=(248, 252, 255, 255), outline=(16, 16, 16, 255), width=10)
    d.ellipse([402, 98, 622, 150], fill=(38, 102, 196, 255), outline=(16, 16, 16, 255), width=9)
    # Cool sunglasses on the vase!
    d.rounded_rectangle([392, 265, 502, 332], radius=12, fill=(18, 20, 28, 255), outline=(255, 214, 54, 255), width=7)
    d.rounded_rectangle([522, 265, 632, 332], radius=12, fill=(18, 20, 28, 255), outline=(255, 214, 54, 255), width=7)
    d.line([(502, 294), (522, 294)], fill=(255, 214, 54, 255), width=10)
    # Smug grin
    d.arc([454, 344, 570, 412], 15, 165, fill=(18, 20, 28, 255), width=9)
    speech_bubble(im, 48, 44, 415, 168, (375, 220), [
        ("真定假? 唔話你知!", "heiti", 34, "#c21414"),
        ("REAL MING? MAYBE!", "en", 22, "#181818"),
    ])
    draw_shop_frame(im, (18, 18, 22, 255), show_mullions=False)
    im.convert("RGB").save(STUDY / "textures/idea5_bay0.png")

    # Bay 1: Giant Radioactive Pineapple Bun with thick butter slab ("新鮮出爐! 燙嘴!")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    halftone_bg(im, (255, 224, 72, 255), (255, 174, 42, 255))
    d = ImageDraw.Draw(im)
    # Bottom bun
    d.ellipse([220, 315, 804, 498], fill=(214, 118, 36, 255), outline=(16, 16, 16, 255), width=11)
    # Thick melting yellow butter tongue!
    d.polygon([(340, 346), (724, 318), (754, 398), (356, 414)], fill=(255, 248, 146, 255), outline=(16, 16, 16, 255))
    d.line([(340, 346), (724, 318), (754, 398), (356, 414), (340, 346)], fill=(16, 16, 16, 255), width=10)
    # Top golden pineapple crust dome
    d.chord([214, 152, 810, 480], 180, 360, fill=(246, 168, 38, 255), outline=(16, 16, 16, 255), width=11)
    for k in range(5):
        d.line([(295 + k * 84, 210), (395 + k * 84, 315)], fill=(138, 66, 12, 255), width=8)
        d.line([(410 + k * 84, 210), (310 + k * 84, 315)], fill=(138, 66, 12, 255), width=8)
    speech_bubble(im, 46, 42, 465, 162, (415, 210), [
        ("新鮮出爐!! 燙嘴!", "heiti", 38, "#d61414"),
        ("HOT PINEAPPLE BUN!", "en", 22, "#181818"),
    ])
    draw_shop_frame(im, (18, 18, 22, 255), show_mullions=False)
    im.convert("RGB").save(STUDY / "textures/idea5_bay1.png")

    # Bay 2: Giant Cartoon Bespectacled Eyes Watching the Bus ("睇唔清條路? 配返副啦!")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    halftone_bg(im, (214, 246, 255, 255), (172, 228, 250, 255))
    d = ImageDraw.Draw(im)
    for ex in [335, 689]:
        d.ellipse([ex - 142, 162, ex + 142, 446], fill=(255, 255, 255, 255), outline=(16, 18, 24, 255), width=14)
        d.ellipse([ex - 30, 252, ex + 74, 356], fill=(16, 18, 24, 255))
        d.ellipse([ex + 22, 268, ex + 52, 298], fill=(255, 255, 255, 255))
    d.arc([474, 244, 550, 314], 190, 350, fill=(16, 18, 24, 255), width=14)
    d.line([(50, 272), (192, 292)], fill=(16, 18, 24, 255), width=16)
    d.line([(832, 292), (974, 272)], fill=(16, 18, 24, 255), width=16)
    d.rounded_rectangle([140, 38, 884, 128], radius=14, fill=(255, 48, 86, 255), outline=(16, 18, 24, 255), width=8)
    draw_centered(d, 512, 83, "睇唔清條路? 買支眼藥水啦!", "heiti", 42, "#ffffff")
    draw_centered(d, 512, 488, "E   山   彐   M   3   W", "heiti", 36, "#1256b8")
    draw_shop_frame(im, (18, 18, 22, 255), show_mullions=False)
    im.convert("RGB").save(STUDY / "textures/idea5_bay2.png")

    # Bay 3: Heroic Cartoon Fishball Skewer & Wide-Awake 25-Hour Clock!
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    halftone_bg(im, (255, 236, 188, 255), (255, 206, 134, 255))
    d = ImageDraw.Draw(im)
    # Bamboo skewer diagonal
    d.line([(160, 470), (620, 130)], fill=(154, 108, 44, 255), width=14)
    for fx, fy in [(290, 372), (382, 304), (474, 236)]:
        d.ellipse([fx - 58, fy - 54, fx + 58, fy + 54], fill=(242, 166, 46, 255), outline=(18, 18, 18, 255), width=9)
        d.ellipse([fx - 26, fy - 24, fx - 4, fy - 6], fill=(255, 238, 160, 255))
    # Wide-awake cartoon 25H clock on right
    d.ellipse([620, 175, 920, 475], fill=(255, 255, 255, 255), outline=(22, 118, 76, 255), width=14)
    d.ellipse([620, 175, 920, 475], outline=(18, 18, 18, 255), width=6)
    draw_centered(d, 770, 275, "25:00", "en", 68, "#d41e24")
    draw_centered(d, 770, 368, "唔瞓覺!!", "heiti", 42, "#16764c")
    speech_bubble(im, 42, 40, 468, 152, (365, 210), [
        ("凌晨三點都有魚蛋!", "heiti", 36, "#c21414"),
        ("CURRY FISHBALLS 25H!", "en", 20, "#181818"),
    ])
    draw_shop_frame(im, (18, 18, 22, 255), show_mullions=False)
    im.convert("RGB").save(STUDY / "textures/idea5_bay3.png")

# ---------------------------------------------------------------------------
# IDEA 6: PAPER-THEATER 2-LAYER PARALLAX SHADOWBOX (Real Godot Shader!)
# Generates 3 separate layers per bay: back wall, mid white-bordered cutouts, front glass decals!
# ---------------------------------------------------------------------------
def gen_idea6_textures():
    for i in range(4):
        # 1. Back wall texture (warm tiled HK interior backdrop)
        back = Image.new("RGB", (W, H), [(188, 134, 86), (218, 148, 76), (86, 178, 166), (222, 168, 92)][i])
        bd = ImageDraw.Draw(back)
        # Retro HK tiles on lower half
        tile_c = [(134, 62, 54), (24, 118, 86), (22, 112, 128), (38, 118, 82)][i]
        bd.rectangle([0, int(H * 0.52), W, H], fill=tile_c)
        for tx in range(0, W, 48):
            bd.line([(tx, int(H * 0.52)), (tx, H)], fill=(255, 255, 255), width=2)
        for ty in range(int(H * 0.52), H, 48):
            bd.line([(0, ty), (W, ty)], fill=(255, 255, 255), width=2)
        # Warm glowing ceiling lights in back
        for lx in [220, 512, 804]:
            bd.rounded_rectangle([lx - 75, 24, lx + 75, 58], radius=12, fill="#fff6cc")
        # Hanging vertical menu plaques on back wall
        plaques = [
            ["名家書畫", "古董雅器", "真假難分"],
            ["金牌叉燒", "絲襪奶茶", "脆皮燒鵝"],
            ["人氣藥妝", "維他命丸", "紙巾勁平"],
            ["咖喱魚蛋", "手打檸茶", "叮叮點心"],
        ][i]
        for idx, pt in enumerate(plaques):
            px = 190 + idx * 110
            bd.rectangle([px - 36, 86, px + 36, 286], fill="#fff7d8", outline="#b81c22", width=5)
            for ci, ch in enumerate(pt):
                draw_centered(bd, px, 116 + ci * 44, ch, "songti", 34, "#b81c22" if idx % 2 == 0 else "#0d6e4f")
        # Retro CRT TV mounted in top right corner showing horse racing!
        bd.rounded_rectangle([720, 88, 910, 212], radius=10, fill="#1a2433", outline="#ffd854", width=6)
        draw_centered(bd, 815, 134, "LIVE 直播", "heiti", 28, "#ffcf4d")
        draw_centered(bd, 815, 178, "賽馬直播中", "heiti", 26, "#7fe3d5")
        back.save(STUDY / f"textures/idea6_back{i}.png")

        # 2. Mid paper-cutout props layer (RGBA with crisp thick white paper-cutout borders!)
        mid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        md = ImageDraw.Draw(mid)
        # Giant Waving Golden Lucky Cat (招財貓) cardboard cutout in center!
        cx = 512 if i != 2 else 360
        md.ellipse([cx - 108, 258, cx + 108, 498], fill=(255, 212, 64, 255), outline=(255, 255, 255, 255), width=12)
        md.ellipse([cx - 82, 132, cx + 82, 286], fill=(255, 212, 64, 255), outline=(255, 255, 255, 255), width=12)
        md.polygon([(cx - 68, 160), (cx - 58, 92), (cx - 16, 140)], fill=(255, 212, 64, 255), outline=(255, 255, 255, 255))
        md.polygon([(cx + 16, 140), (cx + 58, 92), (cx + 68, 160)], fill=(255, 212, 64, 255), outline=(255, 255, 255, 255))
        # Waving paw
        md.rounded_rectangle([cx + 66, 118, cx + 122, 248], radius=26, fill=(255, 212, 64, 255), outline=(255, 255, 255, 255), width=10)
        # Red collar & gold coin
        md.rounded_rectangle([cx - 64, 266, cx + 64, 294], radius=12, fill=(218, 28, 34, 255))
        md.rounded_rectangle([cx - 52, 326, cx + 52, 424], radius=14, fill=(255, 162, 26, 255), outline=(255, 255, 255, 255), width=5)
        draw_centered(md, cx, 375, "千萬", "heiti", 38, "#a81212")
        # Happy eyes
        md.arc([cx - 54, 186, cx - 14, 224], 195, 345, fill=(24, 24, 24, 255), width=7)
        md.arc([cx + 14, 186, cx + 54, 224], 195, 345, fill=(24, 24, 24, 255), width=7)
        md.arc([cx - 18, 226, cx + 18, 252], 15, 165, fill=(24, 24, 24, 255), width=6)

        # Left side trade cutout with white paper border
        if i == 1:
            # Hanging roast goose cutouts!
            for gx in [180, 290]:
                md.line([(gx, 0), (gx, 80)], fill=(255, 255, 255, 255), width=8)
                md.ellipse([gx - 46, 76, gx + 46, 236], fill=(176, 62, 22, 255), outline=(255, 255, 255, 255), width=11)
                md.ellipse([gx - 22, 228, gx + 22, 274], fill=(176, 62, 22, 255), outline=(255, 255, 255, 255), width=9)
        else:
            # Smiling cardboard boss cutout waving on right!
            bx = 790
            md.rounded_rectangle([bx - 72, 290, bx + 72, 510], radius=24, fill=(248, 245, 235, 255), outline=(255, 255, 255, 255), width=12)
            md.ellipse([bx - 56, 178, bx + 56, 292], fill=(248, 202, 158, 255), outline=(255, 255, 255, 255), width=12)
            md.ellipse([bx - 24, 220, bx - 10, 234], fill=(24, 24, 24, 255))
            md.ellipse([bx + 10, 220, bx + 24, 234], fill=(24, 24, 24, 255))
            md.arc([bx - 24, 244, bx + 24, 272], 15, 165, fill=(24, 24, 24, 255), width=6)
            # Holding a tray/item
            md.rounded_rectangle([bx - 128, 344, bx - 38, 412], radius=12, fill=(224, 42, 42, 255), outline=(255, 255, 255, 255), width=8)
            draw_centered(md, bx - 83, 378, "歡迎", "heiti", 28, "#ffe97a")
        mid.save(STUDY / f"textures/idea6_mid{i}.png")

        # 3. Front glass overlay (RGBA transparent center + frame + decals + reflection)
        front = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        add_glass_sheen(front, 52)
        draw_rotated_box(front, 158, 408, 225, 68, -4, (255, 234, 62, 255), (192, 20, 20, 255), 5, [
            (["古董珍藏", "招牌脆皮燒鵝", "會員勁減", "25小時營業"][i], "heiti", 28, "#b81414")
        ])
        draw_rotated_box(front, 868, 410, 158, 56, 0, (16, 24, 38, 225), (127, 227, 213, 255), 4, [
            ("推 PUSH", "heiti", 24, "#ffffff")
        ])
        draw_shop_frame(front, BAYS[i]["frame"])
        front.save(STUDY / f"textures/idea6_front{i}.png")

# ---------------------------------------------------------------------------
# IDEA 7: KINETIC EXTERIOR GIMMICKS (LED Tickers, Giant Mascots, Barber Pole, Tube Man!)
# ---------------------------------------------------------------------------
def gen_idea7_textures():
    # Simple dark clean windows so the 3D exterior mascots & LED tickers steal the show
    for i in range(4):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        for y in range(H):
            t = y / (H - 1)
            col = (int(44 - 16 * t), int(56 - 22 * t), int(72 - 26 * t), 255)
            d.line([(0, y), (W, y)], fill=col)
        d.rectangle([32, 34, W - 32, 92], fill=(255, 218, 138, 95))
        add_glass_sheen(im, 46)
        draw_shop_frame(im, BAYS[i]["frame"])
        im.convert("RGB").save(STUDY / f"textures/idea7_bay{i}.png")

    # Bright Red/Amber LED Ticker Strips (走馬燈) mounted along canopy lips!
    tickers = [
        ("★ 雲鶴古玩 ★ 真品保證(唔退換) ★ 巴士司機八折!! ★", "#ff3b30"),
        ("★ 翠韻冰室 ★ 巴士司機凍飲免費!! ★ BUS DRIVERS FREE ICED TEA!! ★", "#ff9e24"),
        ("★ 威臣氏大減價!! ★ 最後一件(倉仲有500件) ★ 搶呀!! ★", "#ff3058"),
        ("★ 廿五時便利 ★ 凌晨三點新鮮魚蛋 ★ 25H OPEN!! ★", "#38ff98"),
    ]
    for i, (txt, col) in enumerate(tickers):
        led = Image.new("RGB", (1024, 96), "#12080a")
        d = ImageDraw.Draw(led)
        draw_centered(d, 512, 48, txt, "heiti", 38, col)
        # Subtle LED dot-matrix scanlines
        for x in range(0, 1024, 6):
            d.line([(x, 0), (x, 96)], fill="#12080a", width=1)
        for y in range(0, 96, 6):
            d.line([(0, y), (1024, y)], fill="#12080a", width=1)
        led.save(STUDY / f"textures/led_ticker_{i}.png")

    # Striped barber pole texture
    bp = Image.new("RGB", (256, 512), "#ffffff")
    d = ImageDraw.Draw(bp)
    for k in range(-6, 12):
        y = k * 72
        d.line([(0, y), (256, y + 128)], fill="#e62229", width=22)
        d.line([(0, y + 36), (256, y + 164)], fill="#1664d6", width=22)
    bp.save(STUDY / "textures/prop_barber.png")

    # Inflatable tube man goofy face texture
    tm = Image.new("RGB", (256, 256), "#ff5ca8")
    d = ImageDraw.Draw(tm)
    d.ellipse([66, 72, 108, 114], fill="#ffffff", outline="#111111", width=5)
    d.ellipse([148, 72, 190, 114], fill="#ffffff", outline="#111111", width=5)
    d.ellipse([80, 86, 100, 106], fill="#111111")
    d.ellipse([162, 86, 182, 106], fill="#111111")
    d.ellipse([96, 132, 160, 196], fill="#111111")
    d.ellipse([110, 162, 146, 190], fill="#ff2e55")
    tm.save(STUDY / "textures/prop_tubeman_face.png")

    # Giant teacup label
    cup = Image.new("RGB", (512, 256), "#fff8e6")
    d = ImageDraw.Draw(cup)
    d.rectangle([0, 0, 512, 28], fill="#146b45")
    d.rectangle([0, 228, 512, 256], fill="#146b45")
    draw_centered(d, 256, 108, "絲襪奶茶", "songti", 78, "#b81d24")
    draw_centered(d, 256, 184, "GOLD CUP MILK TEA", "en", 32, "#146b45")
    cup.save(STUDY / "textures/prop_giantcup.png")

# ---------------------------------------------------------------------------
# Generate all textures!
# ---------------------------------------------------------------------------
gen_idea1_textures()
gen_idea2_textures()
gen_idea3_textures()
gen_idea4_textures()
gen_idea5_textures()
gen_idea6_textures()
gen_idea7_textures()

# ---------------------------------------------------------------------------
# Build lightweight 3D bay definitions for each idea (reusing atlas_kit street & signs)
# Format matches render.gd: [kind, x, y, z, w, h, t, color_or_tex, emit, rot_y]
# Plus new kind "parallax": ["parallax", x, y, z, w, h, depth, "idea6_back0|idea6_mid0|idea6_front0", emit, 0]
# ---------------------------------------------------------------------------
def awning(bg_hex):
    rows = []
    # Ultra-cheap single sloped awning box + stripe valance (24 tris total instead of 17*24!)
    rows.append(["box", 0, 2.58, 0.50, 4.84, 0.10, 0.96, bg_hex, 0, 0])
    rows.append(["box", 0, 2.47, 0.96, 4.84, 0.18, 0.06, "ffe7b5", 0, 0])
    return rows

def face_row(x, y, z, w, h, tex, emit=0.0, rot=0.0):
    return ["face", x, y, z, w, h, 0.001, tex, emit, rot]

def tube_row(x, y, z, w, h, col, emit=0.0, rot=0.0):
    return ["tube", x, y, z, w, h, w, col, emit, rot]

def flat_bay(tex_name, bg_hex, emit=0.35, with_awning=True):
    # LITERALLY 1 flat 2-triangle quad at z=0.14! ZERO carved interior geometry!
    rows = [
        face_row(0, 1.32, 0.14, 4.86, 2.64, tex_name, emit, 0),
    ]
    if with_awning:
        rows.extend(awning(bg_hex))
    return rows

def spillover_props(i):
    # Strictly inside the 0.15m..0.75m exterior sidewalk strip, 0 cm carved into building!
    rows = []
    if i == 0:
        # Stacked antique wooden crates + cardboard warning spike
        rows.append(["box", -1.45, 0.28, 0.44, 0.95, 0.56, 0.52, "b3814c", 0, 4])
        rows.append(["box", -1.40, 0.80, 0.43, 0.82, 0.48, 0.48, "c6945d", 0, -5])
        rows.append(["box", -1.42, 1.25, 0.45, 0.04, 0.44, 0.04, "d8bc82", 0, 0])
        rows.append(face_row(-1.42, 1.46, 0.48, 0.72, 0.42, "prop_card_antique", 0.05, -6))
        # Wooden stool
        rows.append(["box", 1.55, 0.24, 0.42, 0.44, 0.48, 0.44, "a83428", 0, 14])
    elif i == 1:
        # Plastic HK red stools + folded table + arguing A-Frame A ("Cheapest in HK ->")
        rows.append(["box", -1.62, 0.25, 0.44, 0.44, 0.50, 0.44, "d92828", 0, 12])
        rows.append(["box", -1.12, 0.25, 0.46, 0.44, 0.50, 0.44, "d92828", 0, -8])
        # Arguing A-frame A on right side of Cafe bay
        rows.append(["box", 1.65, 0.58, 0.56, 0.82, 1.16, 0.14, "1d222b", 0, -14])
        rows.append(face_row(1.67, 0.58, 0.64, 0.78, 1.10, "prop_aframe_a", 0.10, -14))
    elif i == 2:
        # Arguing A-frame B right next to Cafe ("<- Neighbor is lying!") + 2.5m Leaning Toilet Paper Tower!
        rows.append(["box", -1.72, 0.58, 0.56, 0.82, 1.16, 0.14, "1d222b", 0, 14])
        rows.append(face_row(-1.70, 0.58, 0.64, 0.78, 1.10, "prop_aframe_b", 0.12, 14))
        # 4-pack Leaning Tower of Toilet Paper!
        for k in range(4):
            ang = [2, -4, 5, -7][k]
            ox = 1.42 + k * 0.04
            rows.append(["box", ox, 0.26 + k * 0.50, 0.46, 0.94, 0.48, 0.44, "f5f6f0", 0, ang])
            rows.append(face_row(ox, 0.26 + k * 0.50, 0.69, 0.90, 0.44, "prop_tp", 0.05, ang))
        # Comical red packing tape strap
        rows.append(["box", 1.48, 1.05, 0.70, 1.02, 0.08, 0.03, "ff2e38", 0, 16])
    else:
        # Foam crates + bright red crab/fresh sign + drink crate tower
        rows.append(["box", -1.35, 0.26, 0.46, 1.05, 0.52, 0.54, "edf2f7", 0, 3])
        rows.append(["box", -1.30, 0.74, 0.45, 0.92, 0.44, 0.48, "f7fafc", 0, -4])
        rows.append(["box", -1.32, 1.22, 0.48, 0.04, 0.52, 0.04, "d8bc82", 0, 0])
        rows.append(face_row(-1.32, 1.44, 0.51, 0.74, 0.42, "prop_card_fresh", 0.08, 7))
        for k in range(3):
            rows.append(["box", 1.55, 0.22 + k * 0.42, 0.44, 0.62, 0.40, 0.48, ["d92828", "1a6e4a", "f2b705"][k], 0, (k - 1) * 6])
    return rows

def kinetic_props(i):
    rows = []
    # Scrolling Red/Amber LED Ticker Strip (走馬燈) mounted right on the awning front valance!
    rows.append(["box", 0, 2.48, 1.00, 4.80, 0.34, 0.08, "141014", 0, 0])
    rows.append(face_row(0, 2.48, 1.05, 4.72, 0.30, f"led_ticker_{i}", 1.85, 0))
    if i == 0:
        # Spinning 3D Barber Pole mounted on pillar!
        rows.append(tube_row(-2.26, 1.62, 0.34, 0.24, 1.12, "ffffff", 0.65, 0))
        rows.append(face_row(-2.26, 1.62, 0.47, 0.24, 1.06, "prop_barber", 0.9, 0))
        rows.append(["box", -2.26, 2.22, 0.34, 0.30, 0.14, 0.30, "cfd8e3", 0, 0])
        rows.append(["box", -2.26, 1.02, 0.34, 0.30, 0.14, 0.30, "cfd8e3", 0, 0])
    elif i == 1:
        # Oversized 3D Milk Tea Cup Mascot perched on the front-right edge of the awning (clear of fascia text!)
        rows.append(tube_row(1.45, 2.98, 0.92, 0.86, 0.72, "fff6e2", 0.35, 0))
        rows.append(face_row(1.45, 2.98, 1.36, 0.80, 0.50, "prop_giantcup", 0.55, 0))
        rows.append(tube_row(1.45, 3.35, 0.92, 0.76, 0.05, "c9772a", 0.15, 0))
        # Cup handle
        rows.append(["box", 1.98, 2.98, 0.92, 0.24, 0.42, 0.12, "fff6e2", 0.25, 0])
        # Glowing neon steam squiggles above cup
        for sx in [1.26, 1.45, 1.64]:
            rows.append(["box", sx, 3.60, 0.92, 0.06, 0.34, 0.06, "ffdf66", 2.4, 0])
    elif i == 2:
        # Oversized Glowing Green Pharmacy Cross Beacon perched on outer corner of awning (clear of fascia!)
        rows.append(["box", 1.72, 3.04, 0.94, 0.26, 0.84, 0.18, "00e5a0", 2.2, 0])
        rows.append(["box", 1.72, 3.04, 0.94, 0.84, 0.26, 0.18, "00e5a0", 2.2, 0])
    else:
        # Wacky Waving Pink Inflatable Tube Man (16-tri tilted cylinders + flailing arms + silly face!)
        rows.append(["box", 1.52, 0.18, 0.62, 0.54, 0.36, 0.54, "242830", 0, 0])  # Blower box
        rows.append(tube_row(1.50, 0.85, 0.62, 0.40, 1.04, "ff5ca8", 0.45, 11))
        rows.append(tube_row(1.36, 1.66, 0.62, 0.36, 0.96, "ff5ca8", 0.45, -15))
        # Flailing noodle arms spread wide
        rows.append(tube_row(0.92, 1.88, 0.62, 0.13, 0.92, "ff5ca8", 0.45, 58))
        rows.append(tube_row(1.78, 1.94, 0.62, 0.13, 0.92, "ff5ca8", 0.45, -52))
        # Goofy face badge angled toward bus camera
        rows.append(face_row(1.26, 1.84, 0.83, 0.38, 0.38, "prop_tubeman_face", 0.55, -24))
    return rows

# Load base atlas_kit geometry so we keep exact street, signs, and baseline shops!
base_geo = json.loads((SRC_KIT / "geometry.json").read_text())

study_scenes = {
    "baseline": {
        "title": "Baseline (Current 3D Recessed Interiors)",
        "bays": [base_geo[f"shop{i}"] for i in range(4)],
    },
    "idea1": {
        "title": "Idea 01 · Sticker-Bombed Glass",
        "bays": [flat_bay(f"idea1_bay{i}", BAYS[i]["hex"], emit=0.38) for i in range(4)],
    },
    "idea2": {
        "title": "Idea 02 · Shadow-Puppet Frosted Glass",
        "bays": [flat_bay(f"idea2_bay{i}", BAYS[i]["hex"], emit=0.92) for i in range(4)],
    },
    "idea3": {
        "title": "Idea 03 · Sidewalk Spillover Bas-Relief",
        "bays": [flat_bay(f"idea3_bay{i}", BAYS[i]["hex"], emit=0.22) + spillover_props(i) for i in range(4)],
    },
    "idea4": {
        "title": "Idea 04 · Roll-Up Shutter Gags & Shop Cat",
        "bays": [flat_bay(f"idea4_bay{i}", BAYS[i]["hex"], emit=0.32, with_awning=(i in (1, 3))) for i in range(4)],
    },
    "idea5": {
        "title": "Idea 05 · HK Comic / Pop-Art Window",
        "bays": [flat_bay(f"idea5_bay{i}", BAYS[i]["hex"], emit=0.52) for i in range(4)],
    },
    "idea6": {
        "title": "Idea 06 · Paper-Theater 2-Layer Parallax",
        "bays": [
            [["parallax", 0, 1.32, 0.14, 4.86, 2.64, 0.22, f"idea6_back{i}|idea6_mid{i}|idea6_front{i}", 0.58, 0]]
            + awning(BAYS[i]["hex"])
            for i in range(4)
        ],
    },
    "idea7": {
        "title": "Idea 07 · Kinetic Exterior Gimmicks",
        "bays": [flat_bay(f"idea7_bay{i}", BAYS[i]["hex"], emit=0.18) + kinetic_props(i) for i in range(4)],
    },
    "mix": {
        "title": "Best-Of Mix · Cohesive Living HK Street",
        "bays": [
            # Bay 0: Peeking Shop-Cat Shutter + Antique Crates
            flat_bay("idea4_bay1", BAYS[0]["hex"], emit=0.36, with_awning=True) + spillover_props(0),
            # Bay 1: Shadow-Puppet Cafe + Giant Milk Tea Cup Mascot + LED Ticker
            flat_bay("idea2_bay1", BAYS[1]["hex"], emit=0.92, with_awning=True) + kinetic_props(1),
            # Bay 2: Paper-Theater Parallax + Leaning Toilet Paper Tower + Arguing A-Frame
            [["parallax", 0, 1.32, 0.14, 4.86, 2.64, 0.22, "idea6_back2|idea6_mid2|idea6_front2", 0.58, 0]]
            + awning(BAYS[2]["hex"]) + spillover_props(2),
            # Bay 3: Sticker-Bombed Convenience Store + Mini Tube Man + LED Ticker
            flat_bay("idea1_bay3", BAYS[3]["hex"], emit=0.42, with_awning=True) + kinetic_props(3),
        ],
    },
}

out_data = {
    "street": base_geo["street"],
    "signs": {k: base_geo[k] for k in ["S03", "S04", "S10", "S12", "S13", "S15", "S16"]},
    "scenes": study_scenes,
}
(STUDY / "study_data.json").write_text(json.dumps(out_data))
print("Generated textures and study_data.json successfully!")
