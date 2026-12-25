"""Generate crisp, trademark-safe Hong Kong vehicle decal textures for Blender mocks.

All commercial transit marks follow docs/BRAND_ALTERNATIVES.md:
  - KMB       -> 貓巴 / MeowBus  (never MWB)
  - Citybus   -> 埠巴 / BoroughBus
  - Coaster   -> 卡波客車 / Kapozen 19
  - Taxi      -> Statutory HKSAR Urban Red markings (TAXI / 的士, 4/5 SEATS, FOR HIRE)
"""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "captures/vehicle_design/decals"
OUT.mkdir(parents=True, exist_ok=True)

CJK_FONT_CANDIDATES = [
    ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 4),     # Noto Sans CJK HK Bold
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 4),  # Noto Sans CJK HK Regular
]
SONGTI_FONT_CANDIDATES = [
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 4),    # Noto Serif CJK HK Bold
]
BOLD_FONT_CANDIDATES = [
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
]
NARROW_FONT_CANDIDATES = [
    ("/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
]


def _load_first_font(candidates, size):
    for path, index in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size, index=index)
            except Exception:
                continue
    return ImageFont.load_default()


def font_cjk(size, songti=False):
    return _load_first_font(SONGTI_FONT_CANDIDATES if songti else CJK_FONT_CANDIDATES, size)


def font_latin(size, narrow=False):
    return _load_first_font(NARROW_FONT_CANDIDATES if narrow else BOLD_FONT_CANDIDATES, size)


def draw_centered(draw, xy, text, fnt, fill):
    bbox = draw.textbbox((0, 0), text, font=fnt)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((xy[0] - tw / 2 - bbox[0], xy[1] - th / 2 - bbox[1]), text, font=fnt, fill=fill)


def make_plate(name, line1, line2=None, yellow=False):
    """Hong Kong statutory vehicle registration plate (white front / yellow rear)."""
    w, h = 512, 160
    bg = (242, 198, 42) if yellow else (246, 246, 240)
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, w - 7, h - 7], outline=(28, 30, 34), width=6)
    if line2:
        draw_centered(d, (w / 2, h * 0.30), line1, font_latin(62), (18, 20, 24))
        draw_centered(d, (w / 2, h * 0.72), line2, font_latin(62), (18, 20, 24))
    else:
        draw_centered(d, (w / 2, h / 2), line1, font_latin(92), (18, 20, 24))
    p = OUT / f"plate_{name}.png"
    img.save(p)
    return p


def make_minibus_dest(name, cn, en, bg=(20, 34, 32), cn_col=(246, 232, 162), en_col=(236, 236, 224), badge=None, badge_col=(204, 36, 36)):
    """Illuminated roof destination indicator for HK minibus."""
    w, h = 768, 224
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([8, 8, w - 9, h - 9], outline=(82, 92, 96), width=5)
    if badge:
        d.rounded_rectangle([24, 24, 206, h - 24], radius=16, fill=badge_col)
        draw_centered(d, (115, h / 2), badge, font_latin(76, narrow=True), (255, 252, 240))
        cx = 480
        draw_centered(d, (cx, h * 0.36), cn, font_cjk(74), cn_col)
        draw_centered(d, (cx, h * 0.76), en, font_latin(36, narrow=True), en_col)
    else:
        draw_centered(d, (w / 2, h * 0.37), cn, font_cjk(84, songti=True), cn_col)
        draw_centered(d, (w / 2, h * 0.78), en, font_latin(38), en_col)
    p = OUT / f"dest_{name}.png"
    img.save(p)
    return p


def make_bus_led(name, route, cn, en, led_col=(255, 178, 38), route_col=None):
    """Amber/warm-white matrix LED destination display for HK double-decker buses."""
    w, h = 1024, 224
    img = Image.new("RGB", (w, h), (12, 14, 18))
    d = ImageDraw.Draw(img)
    # Subtle LED dot grid texture
    for gx in range(8, w, 16):
        d.line([(gx, 0), (gx, h)], fill=(18, 20, 25), width=1)
    for gy in range(8, h, 16):
        d.line([(0, gy), (w, gy)], fill=(18, 20, 25), width=1)
    rcol = route_col or led_col
    draw_centered(d, (175, h * 0.50), route, font_latin(138, narrow=True), rcol)
    draw_centered(d, (645, h * 0.36), cn, font_cjk(82), led_col)
    draw_centered(d, (645, h * 0.78), en, font_latin(42), led_col)
    p = OUT / f"led_{name}.png"
    img.save(p)
    return p


def make_cantrail(name, bg=None, text="PUBLIC LIGHT BUS  19 SEATS   公共小型巴士十九座位"):
    """Transparent RGBA statutory cantrail lettering so it sits seamlessly on any roof curve."""
    w, h = 1536, 128
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_centered(d, (w / 2, h / 2), text, font_cjk(52), (252, 248, 236, 255))
    p = OUT / f"cantrail_{name}.png"
    img.save(p)
    return p


def make_fare_card(name, fare="$14", route="中環"):
    w, h = 384, 224
    img = Image.new("RGB", (w, h), (248, 242, 222))
    d = ImageDraw.Draw(img)
    d.rectangle([8, 8, w - 9, h - 9], outline=(188, 36, 36), width=8)
    draw_centered(d, (w * 0.33, h * 0.50), route, font_cjk(64, songti=True), (28, 72, 112))
    draw_centered(d, (w * 0.72, h * 0.50), fare, font_latin(84, narrow=True), (196, 30, 32))
    p = OUT / f"fare_{name}.png"
    img.save(p)
    return p


def make_kapozen_badge():
    """Original Kapozen 19 (卡波客車) geometric badge — zero Toyota overlap."""
    w, h = 512, 144
    img = Image.new("RGB", (w, h), (34, 38, 44))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, w - 9, h - 9], radius=22, outline=(215, 220, 226), width=5)
    # Geometric twin-chevron K icon
    pts = [(48, 34), (82, 34), (62, 72), (88, 110), (54, 110), (34, 72)]
    d.polygon(pts, fill=(235, 198, 92))
    draw_centered(d, (290, 52), "KAPOZEN 19", font_latin(46), (242, 244, 246))
    draw_centered(d, (290, 102), "卡波客車", font_cjk(34), (218, 212, 188))
    p = OUT / "badge_kapozen.png"
    img.save(p)
    return p


def draw_cat_icon(d, cx, cy, r, fill, inner):
    """Original geometric MeowBus cat-ears emblem (clean, bold, trademark-safe)."""
    # Rounded shield/head
    d.ellipse([cx - r, cy - r * 0.78, cx + r, cy + r * 0.92], fill=fill)
    # Left & right pointed ears
    d.polygon([(cx - r * 0.88, cy - r * 0.15), (cx - r * 0.65, cy - r * 1.12), (cx - r * 0.10, cy - r * 0.65)], fill=fill)
    d.polygon([(cx + r * 0.88, cy - r * 0.15), (cx + r * 0.65, cy - r * 1.12), (cx + r * 0.10, cy - r * 0.65)], fill=fill)
    # Inner ear notches
    d.polygon([(cx - r * 0.68, cy - r * 0.35), (cx - r * 0.56, cy - r * 0.86), (cx - r * 0.25, cy - r * 0.58)], fill=inner)
    d.polygon([(cx + r * 0.68, cy - r * 0.35), (cx + r * 0.56, cy - r * 0.86), (cx + r * 0.25, cy - r * 0.58)], fill=inner)
    # Minimal friendly eyes & geometric nose
    d.ellipse([cx - r * 0.44, cy - r * 0.14, cx - r * 0.20, cy + r * 0.12], fill=inner)
    d.ellipse([cx + r * 0.20, cy - r * 0.14, cx + r * 0.44, cy + r * 0.12], fill=inner)
    d.polygon([(cx - r * 0.14, cy + r * 0.20), (cx + r * 0.14, cy + r * 0.20), (cx, cy + r * 0.38)], fill=inner)


def make_meowbus_emblem(name, bg, fg, accent):
    """Original MeowBus (貓巴) transparent RGBA brand graphic (never MWB, never KMB oval)."""
    w, h = 768, 224
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fg_a = (*fg, 255)
    bg_a = (*bg, 255)
    acc_a = (*accent, 255)
    draw_cat_icon(d, 118, 118, 66, fg_a, bg_a)
    draw_centered(d, (462, 82), "貓巴  MeowBus", font_cjk(74), fg_a)
    d.line([(230, 146), (700, 146)], fill=acc_a, width=6)
    draw_centered(d, (462, 180), "HONG KONG CROSS-HARBOUR FLEET", font_latin(26), acc_a)
    p = OUT / f"emblem_meow_{name}.png"
    img.save(p)
    return p


def draw_borough_icon(d, cx, cy, r, fill, inner):
    """Original geometric BoroughBus hexagonal harbour-arch icon (zero Citybus C-arrow overlap)."""
    pts = [(cx + r * math.cos(math.radians(60 * i - 30)), cy + r * math.sin(math.radians(60 * i - 30))) for i in range(6)]
    d.polygon(pts, fill=fill)
    # Clean harbour arch + twin deck bars inside
    d.rounded_rectangle([cx - r * 0.52, cy - r * 0.48, cx + r * 0.52, cy - r * 0.14], radius=6, fill=inner)
    d.rounded_rectangle([cx - r * 0.52, cy + r * 0.02, cx + r * 0.52, cy + r * 0.36], radius=6, fill=inner)
    d.rectangle([cx - r * 0.12, cy - r * 0.48, cx + r * 0.12, cy + r * 0.52], fill=fill)


def make_boroughbus_emblem(name, bg, fg, accent):
    """Original BoroughBus (埠巴) transparent RGBA brand graphic."""
    w, h = 768, 224
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fg_a = (*fg, 255)
    bg_a = (*bg, 255)
    acc_a = (*accent, 255)
    draw_borough_icon(d, 112, 112, 68, fg_a, bg_a)
    draw_centered(d, (468, 82), "埠巴  BoroughBus", font_cjk(70), fg_a)
    d.line([(224, 146), (710, 146)], fill=acc_a, width=6)
    draw_centered(d, (468, 180), "ISLAND CORRIDOR SERVICE", font_latin(28), acc_a)
    p = OUT / f"emblem_borough_{name}.png"
    img.save(p)
    return p


def make_bus_ad(name, bg, accent, title_cn, title_en, sub):
    """Fictional HK brand bus side ad banner (strictly from docs/BRAND_ALTERNATIVES.md)."""
    w, h = 1536, 320
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 26], fill=accent)
    d.rectangle([0, h - 26, w, h], fill=accent)
    d.rounded_rectangle([42, 54, 440, h - 54], radius=24, fill=accent)
    draw_centered(d, (241, h * 0.46), title_cn, font_cjk(74), bg)
    draw_centered(d, (241, h * 0.77), title_en, font_latin(32), bg)
    draw_centered(d, (985, h * 0.42), sub, font_cjk(78), (252, 248, 236))
    draw_centered(d, (985, h * 0.75), "HONG KONG ISLAND  •  NEON BUS WORLD", font_latin(32), accent)
    p = OUT / f"ad_{name}.png"
    img.save(p)
    return p


def make_taxi_roof():
    """Statutory illuminated Hong Kong TAXI / 的士 roof sign."""
    w, h = 512, 192
    img = Image.new("RGB", (w, h), (252, 250, 244))
    d = ImageDraw.Draw(img)
    d.rectangle([8, 8, w - 9, h - 9], outline=(212, 32, 38), width=10)
    draw_centered(d, (w / 2, h / 2), "TAXI", font_latin(122), (206, 24, 30))
    p = OUT / "taxi_roof_front.png"
    img.save(p)

    w2, h2 = 256, 192
    img2 = Image.new("RGB", (w2, h2), (252, 250, 244))
    d2 = ImageDraw.Draw(img2)
    d2.rectangle([8, 8, w2 - 9, h2 - 9], outline=(212, 32, 38), width=8)
    draw_centered(d2, (w2 / 2, h2 / 2), "的士", font_cjk(86), (206, 24, 30))
    p2 = OUT / "taxi_roof_side.png"
    img2.save(p2)
    return p, p2


def make_taxi_door(body_rgb=(196, 28, 36)):
    """Statutory white '的士 / TAXI' side door lettering on transparent RGBA ground."""
    w, h = 384, 320
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_centered(d, (w / 2, h * 0.34), "的士", font_cjk(108), (252, 252, 248, 255))
    draw_centered(d, (w / 2, h * 0.73), "TAXI", font_latin(80, narrow=True), (252, 252, 248, 255))
    p = OUT / "taxi_door.png"
    img.save(p)
    return p


def make_taxi_seats(seats=5):
    """Statutory green semicircular HK taxi capacity plate (4 SEATS / 5 SEATS)."""
    w, h = 256, 192
    img = Image.new("RGB", (w, h), (22, 128, 76))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, w - 9, h - 9], radius=36, fill=(22, 128, 76), outline=(244, 248, 244), width=8)
    draw_centered(d, (w / 2, h * 0.38), str(seats), font_latin(92), (252, 252, 248))
    draw_centered(d, (w / 2, h * 0.76), "SEATS", font_latin(42), (252, 252, 248))
    p = OUT / f"taxi_seats_{seats}.png"
    img.save(p)
    return p


def make_for_hire():
    w, h = 256, 128
    img = Image.new("RGB", (w, h), (218, 28, 32))
    d = ImageDraw.Draw(img)
    d.rectangle([4, 4, w - 5, h - 5], outline=(255, 232, 210), width=4)
    draw_centered(d, (w / 2, h * 0.36), "FOR HIRE", font_latin(36, narrow=True), (255, 250, 240))
    draw_centered(d, (w / 2, h * 0.74), "空車", font_cjk(38), (255, 250, 240))
    p = OUT / "taxi_for_hire.png"
    img.save(p)
    return p


def build_all():
    make_minibus_dest("m1", "中環 — 西營盤", "CENTRAL • SAI YING PUN", bg=(18, 42, 38), cn_col=(252, 242, 186), en_col=(224, 238, 232))
    make_minibus_dest("m2", "上環 — 灣仔", "SHEUNG WAN • WAN CHAI", bg=(248, 244, 232), cn_col=(188, 28, 32), en_col=(22, 92, 74))
    make_minibus_dest("m3", "堅尼地城", "KENNEDY TOWN", bg=(16, 20, 22), cn_col=(255, 186, 48), en_col=(255, 186, 48), badge="22S", badge_col=(24, 138, 86))

    make_cantrail("red")
    make_cantrail("green")
    make_fare_card("m1", "$14", "中環")
    make_fare_card("m2", "$12", "灣仔")
    make_fare_card("m3", "$8.5", "22S")
    make_kapozen_badge()

    make_bus_led("k1", "101", "堅尼地城", "KENNEDY TOWN", led_col=(255, 178, 38))
    make_bus_led("k2", "104", "白田", "PAK TIN", led_col=(255, 186, 52))
    make_bus_led("k3", "960", "灣仔北", "WAN CHAI NORTH", led_col=(255, 206, 86))
    make_bus_led("b1", "5B", "銅鑼灣", "CAUSEWAY BAY", led_col=(255, 182, 42))
    make_bus_led("b2", "12A", "金鐘站", "ADMIRALTY STN", led_col=(255, 186, 52))
    make_bus_led("b3", "1", "堅尼地城", "KENNEDY TOWN", led_col=(255, 224, 120))

    make_meowbus_emblem("red", (182, 28, 36), (250, 246, 238), (232, 234, 238))
    make_meowbus_emblem("gold", (199, 173, 120), (44, 30, 22), (168, 30, 32))
    make_meowbus_emblem("ev", (75, 180, 42), (18, 26, 22), (246, 248, 242))

    make_boroughbus_emblem("yellow", (242, 190, 26), (20, 68, 148), (216, 52, 44))
    make_boroughbus_emblem("navy", (244, 196, 36), (20, 56, 124), (224, 68, 46))
    make_boroughbus_emblem("navy_front", (23, 58, 120), (248, 206, 52), (242, 244, 246))
    make_boroughbus_emblem("ev", (27, 140, 196), (24, 56, 108), (250, 250, 244))
    make_boroughbus_emblem("ev_side", (245, 198, 38), (20, 64, 134), (20, 64, 134))

    make_bus_ad("moonmug", (26, 46, 74), (244, 198, 76), "月光杯", "MOONMUG", "深夜手沖 · 維港風味")
    make_bus_ad("hour25", (22, 112, 74), (246, 152, 38), "廿五時", "HOUR25 MART", "日夜亮燈 · 街角總有一間")
    make_bus_ad("meow_ev", (24, 34, 30), (118, 214, 68), "貓巴電動", "MEOWBUS EV", "零排放穿梭維港兩岸")

    make_taxi_roof()
    make_taxi_door()
    make_taxi_seats(5)
    make_taxi_seats(4)
    make_for_hire()

    for code, txt in [
        ("m1", "HK 1988"), ("m2", "KZ 1901"), ("m3", "JD 2319"),
        ("k1", "MB 1018"), ("k2", "MB 4022"), ("k3", "ME 9601"),
        ("b1", "BB 5082"), ("b2", "BB 1210"), ("b3", "BE 8801"),
        ("t1", "TX 2486"), ("t2", "TX 8848"), ("t3", "TX 5201"),
    ]:
        make_plate(f"{code}_f", txt, yellow=False)
        make_plate(f"{code}_r", txt, yellow=True)

    print(f"Generated {len(list(OUT.glob('*.png')))} decals in {OUT}")


if __name__ == "__main__":
    build_all()
