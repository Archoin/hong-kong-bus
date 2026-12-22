"""Artwork for the shopfront and sign layers (tools/city/build_frontage.py).

Everything here is invented: names, goods, notices. Nothing is copied from the Mapillary reference photos.
A tile is an RGBA picture: RGB is the colour, A is the night glow (0 = dark, 255 = full).
Shop fronts are painted at PPM_F pixels per metre, sign faces at PPM_S.
"""
from __future__ import annotations

import hashlib
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city/street_review/shopfronts"))
from paint import get_font  # noqa: E402

PPM_F = 110   # front pixels per metre (spec: 100 to 130); 4096 px sheets need no more
PPM_S = 200   # sign pixels per metre (spec: at least 160)
SHELL_PAD = 4

STYLES = ("sticker", "shadow", "parallax", "display")

# Trades, with the window styles each may take (skill: shop_kind matrix) in order of preference,
# the opening hours (open, close) and the small goods a front shows.
# Shop words, in four sets: blocks that touch (also at a corner) always fall in different sets, so a name never meets itself across a road.
WORDS = (
    "恒昌 HANG CHEUNG,廣興 KWONG HING,祥發 CHEUNG FAT,萬利 MAN LEE,德興 TAK HING,永盛 WING SHING,富源 FU YUEN,金福 KAM FUK,和興 WO HING,泰來 TAI LOI,玉龍 YUK LUNG,廣源 KWONG YUEN,昌隆 CHEUNG LUNG,瑞興 SUI HING,美珍 MEI CHUN,聯發 LUEN FAT",
    "合成 HOP SHING,隆昌 LUNG CHEUNG,誠興 SHING HING,恆豐 HANG FUNG,萬豐 MAN FUNG,鴻福 HUNG FUK,永發 WING FAT,福興 FUK HING,寶興 PO HING,東成 TUNG SHING,廣泰 KWONG TAI,義興 YEE HING,麗珍 LAI CHUN,祥泰 CHEUNG TAI,順利 SHUN LEE,協成 HIP SHING",
    "大豐 TAI FUNG,金城 KAM SHING,華昌 WAH CHEUNG,百福 PAK FUK,長興 CHEUNG HING,高陞 KO SHING,雙龍 SHEUNG LUNG,海珍 HOI CHUN,永順 WING SHUN,天祥 TIN CHEUNG,同發 TUNG FAT,新豐 SAN FUNG,德昌 TAK CHEUNG,萬成 MAN SHING,生利 SANG LEE,富昌 FU CHEUNG",
    "興隆 HING LUNG,添福 TIM FUK,金滿 KAM MUN,永福 WING FUK,龍興 LUNG HING,鴻泰 HUNG TAI,福盛 FUK SHING,昌盛 CHEUNG SHING,明珠 MING CHU,金山 KAM SHAN,勝利 SING LEE,旺興 WONG HING,廣盛 KWONG SHING,海晴 HOI CHING,彩虹 CHOI HUNG,春風 CHUN FUNG",
)
ENDINGS = {
    "dried_seafood": [("海味", "SEAFOOD"), ("海味行", "DRIED SEAFOOD"), ("參茸海味", "GINSENG & SEAFOOD")],
    "herbs": [("堂藥行", "TONG HERBS"), ("國藥", "HERBS"), ("參茸行", "GINSENG")],
    "exchange": [("找換", "EXCHANGE"), ("外幣找換", "MONEY CHANGER")],
    "clocks": [("鐘錶", "CLOCKS"), ("錶行", "WATCHES")],
    "hardware": [("五金", "HARDWARE"), ("五金工具", "TOOLS")],
    "laundry": [("洗衣", "LAUNDRY"), ("乾洗", "DRY CLEANING")],
    "stationery": [("文具", "STATIONERY"), ("文儀", "OFFICE SUPPLIES")],
    "tea": [("茶莊", "TEAS"), ("茗茶", "FINE TEAS")],
    "grocery": [("雜貨", "GROCERY"), ("士多", "STORE")],
    "fruit": [("鮮果", "FRUIT"), ("生果", "FRESH FRUIT")],
    "property": [("地產", "PROPERTY"), ("物業", "REALTY")],
}


def names_for(block):
    """{trade: names in the order they are given out} for one block. Banks are chains: their few names repeat."""
    _, i, j = block.split("_")
    k = 2 * (int(i) % 2) + int(j) % 2
    words = [w.split(" ", 1) for w in WORDS[k].split(",")]
    out = {"bank": NAMES["bank"] * 20}
    for t, ends in ENDINGS.items():
        r = (sorted(ENDINGS).index(t) * 5 + int(i) + 3 * int(j)) % len(words)      # another first word for each trade and block
        turn = words[r:] + words[:r]
        out[t] = (list(NAMES[t]) if k == 3 else []) + [(zh + a, f"{en} {b}") for a, b in ends for zh, en in turn]
    return out


TRADES = {
    "dried_seafood": {"styles": ("display", "parallax", "sticker"), "hours": (9.5, 21.0), "tag": "蝦米 • 瑤柱 • 花膠"},
    "herbs": {"styles": ("shadow", "parallax", "sticker", "display"), "hours": (9.5, 21.0), "tag": "地道藥材 • 參茸燕窩"},
    "exchange": {"styles": ("shadow", "sticker"), "hours": (9.0, 22.0), "tag": "外幣找換 • 匯款"},
    "clocks": {"styles": ("parallax", "sticker", "shadow"), "hours": (10.0, 19.5), "tag": "名錶 • 維修 • 電池"},
    "hardware": {"styles": ("sticker", "display", "parallax"), "hours": (9.0, 18.5), "tag": "工具 • 水喉 • 電器"},
    "laundry": {"styles": ("sticker", "shadow", "parallax"), "hours": (8.0, 21.5), "tag": "洗熨 • 乾洗"},
    "stationery": {"styles": ("sticker", "parallax", "shadow"), "hours": (10.0, 20.0), "tag": "文具 • 影印"},
    "tea": {"styles": ("parallax", "shadow", "display"), "hours": (10.0, 21.5), "tag": "名茶 • 茶具"},
    "grocery": {"styles": ("sticker", "display", "shadow", "parallax"), "hours": (8.0, 23.0), "tag": "雜貨 • 飲品"},
    "fruit": {"styles": ("display", "sticker"), "hours": (8.5, 22.0), "tag": "鮮果 • 時菜"},
    "property": {"styles": ("sticker", "shadow"), "hours": (10.0, 21.0), "tag": "租售 • 估價"},
    "bank": {"styles": ("shadow", "sticker", "parallax"), "hours": (9.0, 17.0), "tag": ""},
}

# Invented names per trade: (Chinese, English). Real names in the reference photos never appear here.
NAMES = {
    "dried_seafood": [("永泰海味行", "WING TAI DRIED SEAFOOD"), ("南海珍味", "NAM HOI SEAFOOD"), ("瑞豐海味", "SUI FUNG SEAFOOD"),
                      ("福祥參茸海味", "FUK CHEUNG SEAFOOD"), ("順昌海味", "SHUN CHEUNG SEAFOOD"), ("寶華海味莊", "PO WAH SEAFOOD"),
                      ("鴻運海味", "HUNG WAN SEAFOOD"), ("裕隆海味", "YU LUNG SEAFOOD"), ("德成參茸行", "TAK SHING GINSENG"),
                      ("同福海味", "TUNG FUK SEAFOOD"), ("啟泰海味雜貨", "KAI TAI SEAFOOD"), ("源昌海產", "YUEN CHEUNG MARINE"),
                      ("彩雲海味", "CHOI WAN SEAFOOD"), ("金鷺海味", "KAM LOU SEAFOOD"), ("海皇參茸海味", "HOI WONG DRIED SEAFOOD"),
                      ("福源燕窩莊", "FUK YUEN BIRD'S NEST")],
    "herbs": [("仁安堂國藥", "YAN ON TONG HERBS"), ("順濟堂", "SHUN TSAI TONG"), ("長春堂藥行", "CHEUNG CHUN TONG"),
              ("回春堂參茸", "WUI CHUN TONG"), ("杏林堂", "HANG LAM TONG"), ("和安藥行", "WO ON HERBS"),
              ("壽康堂", "SAU HONG TONG"), ("和春國藥", "WO CHUN HERBS"), ("百草堂國藥行", "PAK CHO TONG HERBS")],
    "exchange": [("金通找換行", "KAM TUNG EXCHANGE"), ("萬順外幣找換", "MAN SHUN MONEY CHANGER")],
    "clocks": [("時光鐘行", "SI KWONG CLOCKS")],
    "hardware": [("大有五金工具", "TAI YAU HARDWARE")],
    "laundry": [("白雪洗衣店", "PAK SYUT LAUNDRY")],
    "stationery": [("文華文儀", "MAN WAH STATIONERY")],
    "tea": [("松泉茶莊", "PINE SPRING TEAS"), ("山月茗茶", "MOON HILL TEAS")],
    "grocery": [("新發雜貨", "SAN FAT GROCERY"), ("利源士多", "LEI YUEN STORE")],
    "fruit": [("鮮果園", "SIN GWO YUEN"), ("豐收生果", "FUNG SAU FRUIT")],
    "property": [("啟業地產", "KAI YIP PROPERTY")],
    "bank": [("標達銀行", "PRIME LEDGER BANK"), ("長升銀行", "CHEUNG SING BANK"), ("維港銀行", "VHBK"), ("西亞銀行", "BWAH")],
}
# Names read off the reference photos (and brand-guide originals): never allowed on a sign.
REAL_NAMES = ["合成海味", "榮豐魚翅", "恆興", "德利", "正德行", "泰五金", "HOP SHING", "CHONG HING", "TUNG HONG",
              "創興銀行", "渣打", "滙豐", "匯豐", "恒生", "東亞", "中銀"]

JOKES = [("老闆去咗飲茶", "15分鐘返"), ("今日休息", "明日照常營業"), ("貓店長當值中", ""), ("請勿泊車", "放氣!")]

STICKER_TEXT = ["減價", "新貨到", "特價", "$10/3件", "批發", "歡迎光臨", "現金優惠", "每斤$68", "試食", "買二送一"]
SIGN_FONTS = {"seafood": "songti", "dark": "songti", "red": "heiti", "bank": "heiti", "yellow": "heiti"}
FONT_FOR = {"dried_seafood": "songti", "herbs": "songti", "tea": "songti", "exchange": "heiti", "clocks": "heiti", "hardware": "heiti",
            "laundry": "maru", "stationery": "heiti", "grocery": "maru", "fruit": "maru", "property": "heiti", "bank": "heiti"}

_NOTDEF: dict = {}


def seed_of(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def rgb(h: str, a=255):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) + (a,)


def lum(c) -> float:
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255


def mix(a, b, t):
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3)) + (255,)


def _sig(font, ch):
    m = font.getmask(ch)
    return (m.size, bytes(m))


def has_glyph(style: str, ch: str) -> bool:
    """True if the font draws a real shape for ch (not its blank or box fallback)."""
    if ch in " \n":
        return True
    f = get_font(style, 48)
    if style not in _NOTDEF:
        _NOTDEF[style] = {_sig(f, c) for c in ("\uffff", "\u0378", "\U0010fffd", "\ue0ff")}
    s = _sig(f, ch)
    return s not in _NOTDEF[style] and s[0][0] > 0


def missing_glyphs(text: str, style: str) -> list:
    return [c for c in dict.fromkeys(text) if not has_glyph(style, c)]


# ----------------------------------------------------------------------------------------------------------
def _norm(b):
    x0, y0, x1, y1 = [int(v) for v in b]
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


class Cv:
    """A picture and its night-glow map drawn together."""

    def __init__(self, w, h, bg=(0, 0, 0, 255), glow=0):
        self.w, self.h = int(w), int(h)
        self.im = Image.new("RGBA", (self.w, self.h), bg)
        self.g = Image.new("L", (self.w, self.h), glow)
        self.d = ImageDraw.Draw(self.im)
        self.gd = ImageDraw.Draw(self.g)

    def rect(self, b, fill=None, glow=None, outline=None, width=1, r=0):
        b = _norm(b)
        if r:
            self.d.rounded_rectangle(b, radius=int(r), fill=fill, outline=outline, width=width)
            if glow is not None:
                self.gd.rounded_rectangle(b, radius=int(r), fill=glow)
        else:
            self.d.rectangle(b, fill=fill, outline=outline, width=width)
            if glow is not None:
                self.gd.rectangle(b, fill=glow)

    def ellipse(self, b, fill=None, glow=None, outline=None, width=1):
        b = _norm(b)
        self.d.ellipse(b, fill=fill, outline=outline, width=width)
        if glow is not None:
            self.gd.ellipse(b, fill=glow)

    def poly(self, pts, fill=None, glow=None, outline=None):
        self.d.polygon(pts, fill=fill, outline=outline)
        if glow is not None:
            self.gd.polygon(pts, fill=glow)

    def line(self, pts, fill, width=1, glow=None):
        self.d.line(pts, fill=fill, width=int(width))
        if glow is not None:
            self.gd.line(pts, fill=glow, width=int(width))

    def text(self, cx, cy, txt, style, size, fill, glow=None, stroke=None, sw=0):
        f = get_font(style, size)
        l, t, r, b = self.d.textbbox((0, 0), txt, font=f, stroke_width=sw)
        xy = (cx - (r - l) / 2 - l, cy - (b - t) / 2 - t)
        self.d.text(xy, txt, fill=fill, font=f, stroke_fill=stroke, stroke_width=sw)
        if glow is not None:
            self.gd.text(xy, txt, fill=glow, font=f, stroke_width=sw, stroke_fill=glow if sw else None)

    def gradient(self, b, top, bottom, glow_top=None, glow_bottom=None):
        x0, y0, x1, y1 = [int(v) for v in b]
        t = np.linspace(0, 1, max(1, y1 - y0))[:, None, None]
        a = np.array(top[:3], float)[None, None]
        c = np.array(bottom[:3], float)[None, None]
        arr = np.repeat((a * (1 - t) + c * t), max(1, x1 - x0), 1).astype(np.uint8)
        self.im.paste(Image.fromarray(arr, "RGB").convert("RGBA"), (x0, y0))
        if glow_top is not None:
            gt = np.linspace(glow_top, glow_bottom if glow_bottom is not None else glow_top, max(1, y1 - y0))[:, None]
            self.g.paste(Image.fromarray(np.repeat(gt, max(1, x1 - x0), 1).astype(np.uint8), "L"), (x0, y0))

    def sticker(self, cx, cy, w, h, angle, bg, fg, lines, size, style="heiti", glow=120):
        pad = 6
        tmp = Image.new("RGBA", (int(w) + pad * 2, int(h) + pad * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.rounded_rectangle([pad, pad, pad + w, pad + h], radius=3, fill=bg, outline=(60, 50, 40, 255), width=1)
        n = len(lines)
        for k, t in enumerate(lines):
            f = get_font(style, size)
            l, tt, r, b = td.textbbox((0, 0), t, font=f)
            td.text((pad + w / 2 - (r - l) / 2 - l, pad + h * (k + .5) / n - (b - tt) / 2 - tt), t, fill=fg, font=f)
        rot = tmp.rotate(angle, resample=Image.BICUBIC, expand=True)
        pos = (int(cx - rot.width / 2), int(cy - rot.height / 2))
        self.im.alpha_composite(rot, pos) if pos[0] >= 0 and pos[1] >= 0 else self.im.paste(rot, pos, rot)
        gl = Image.new("L", rot.size, glow)
        self.g.paste(gl, pos, rot.getchannel("A"))
        self.d = ImageDraw.Draw(self.im)
        self.gd = ImageDraw.Draw(self.g)

    def tile(self):
        """RGBA: colour, and the night glow. Pale areas glow less, so lit white paper does not blow out to a white sheet."""
        im = self.im.copy()
        c = np.asarray(im.convert("RGB")).astype(np.float32) / 255
        lum = c @ np.array([.2126, .7152, .0722], np.float32)
        f = np.clip(1.3 - .85 * lum, .3, 1.0)
        im.putalpha(Image.fromarray((np.asarray(self.g).astype(np.float32) * f).astype(np.uint8), "L"))
        return im


M = PPM_F  # px per metre


def jar(cv, x, yb, w, h, content, lid=(190, 40, 40, 255), glass=(206, 226, 226, 255)):
    cv.rect((x, yb - h, x + w, yb), fill=glass, outline=(80, 96, 96, 255), width=2, r=max(2, w * .12))
    cv.rect((x + 3, yb - h * .74, x + w - 3, yb - 3), fill=content, r=3)
    cv.rect((x - 1, yb - h - h * .13, x + w + 1, yb - h + 1), fill=lid)
    cv.rect((x + w * .2, yb - h * .9, x + w * .32, yb - h * .2), fill=(255, 255, 255, 120))


def carton(cv, x, yb, w, h, col=(176, 132, 84, 255)):
    cv.rect((x, yb - h, x + w, yb), fill=col, outline=(110, 80, 46, 255), width=2)
    cv.rect((x + w * .45, yb - h, x + w * .55, yb - h * .55), fill=(220, 200, 150, 255))
    cv.line([(x, yb - h * .55), (x + w, yb - h * .55)], (140, 100, 60, 255), 1)


def sack(cv, x, yb, w, h, col=(236, 234, 226, 255)):
    cv.poly([(x, yb), (x + w, yb), (x + w * .96, yb - h * .7), (x + w * .72, yb - h), (x + w * .28, yb - h), (x + w * .04, yb - h * .7)],
            fill=col, outline=(176, 172, 160, 255))
    cv.line([(x + w * .3, yb - h * .93), (x + w * .5, yb - h * .55), (x + w * .72, yb - h * .93)], (196, 192, 180, 255), 1)


def price_card(cv, x, y, w, h, txt, bg=(210, 34, 38, 255), fg=(255, 255, 255, 255), size=None):
    cv.rect((x, y, x + w, y + h), fill=bg, outline=(250, 240, 220, 255), width=1)
    cv.text(x + w / 2, y + h / 2, txt, "heiti", size or int(h * .62), fg)


def hanging_fish(cv, x, y, length, col=(222, 196, 150, 255)):
    cv.line([(x, y - 6), (x, y)], (90, 80, 70, 255), 1)
    cv.ellipse((x - length * .13, y, x + length * .13, y + length), fill=col, outline=(150, 120, 80, 255))
    cv.line([(x, y + 4), (x, y + length - 4)], (170, 140, 100, 255), 1)


def shelf_board(cv, x0, x1, y, th=5, col=(120, 84, 52, 255)):
    cv.rect((x0, y, x1, y + th), fill=col, glow=70)
    cv.rect((x0, y + th, x1, y + th + 3), fill=(60, 40, 26, 255), glow=30)


def ceiling_light(cv, x0, x1, y, th=5):
    cv.rect((x0, y, x1, y + th), fill=(255, 246, 214, 255), glow=210)


# --- interiors, by trade --------------------------------------------------------------------------------
def _row(cv, rng, x0, x1, yb, rh, kinds):
    x = x0 + 6
    while x < x1 - 20:
        k = rng.choice(kinds)
        w = k(cv, rng, x, yb, rh)
        x += w + rng.randint(3, 10)


def _k_jar(cols):
    def f(cv, rng, x, yb, rh):
        w = int(rng.uniform(.18, .3) * M)
        h = min(rh * .92, int(rng.uniform(.26, .42) * M))
        jar(cv, x, yb, w, h, rng.choice(cols), lid=rng.choice([(190, 40, 40, 255), (232, 200, 80, 255), (60, 60, 60, 255)]))
        return w
    return f


def _k_carton(cv, rng, x, yb, rh):
    w, h = int(rng.uniform(.22, .4) * M), int(rng.uniform(.18, .32) * M)
    carton(cv, x, yb, w, min(h, rh * .9))
    return w


def _k_sack(cv, rng, x, yb, rh):
    w, h = int(rng.uniform(.26, .36) * M), min(int(rng.uniform(.3, .46) * M), rh * .92)
    sack(cv, x, yb, w, h)
    return w


def _k_card(txt):
    def f(cv, rng, x, yb, rh):
        w, h = int(.15 * M), int(.1 * M)
        price_card(cv, x, yb - h - 2, w, h, rng.choice(txt))
        return w
    return f


def _k_drawers(cv, rng, x, yb, rh):
    w = int(rng.uniform(.5, .8) * M)
    h = int(min(rh * .95, .9 * M))
    cv.rect((x, yb - h, x + w, yb), fill=(112, 70, 40, 255), outline=(60, 36, 20, 255), width=2)
    cols, rows = max(2, int(w / (.12 * M))), max(3, int(h / (.1 * M)))
    for i in range(cols):
        for j in range(rows):
            bx, by = x + 3 + i * (w - 6) / cols, yb - h + 3 + j * (h - 6) / rows
            cv.rect((bx + 1, by + 1, bx + (w - 6) / cols - 1, by + (h - 6) / rows - 1), fill=(146, 98, 58, 255), outline=(70, 44, 24, 255))
            cv.rect((bx + (w - 6) / cols / 2 - 2, by + 3, bx + (w - 6) / cols / 2 + 2, by + 6), fill=(226, 196, 110, 255))
    return w


def _k_book(cv, rng, x, yb, rh):
    w = int(rng.uniform(.04, .09) * M)
    h = int(rng.uniform(.18, .3) * M)
    cv.rect((x, yb - h, x + w, yb), fill=rng.choice([(210, 60, 50, 255), (50, 110, 190, 255), (240, 200, 60, 255), (60, 160, 100, 255), (240, 240, 235, 255)]),
            outline=(60, 50, 50, 255))
    return w


def _k_tin(cv, rng, x, yb, rh):
    w, h = int(rng.uniform(.12, .17) * M), int(rng.uniform(.16, .24) * M)
    c = rng.choice([(176, 30, 36, 255), (206, 164, 70, 255), (40, 100, 70, 255)])
    cv.rect((x, yb - h, x + w, yb), fill=c, outline=(60, 30, 20, 255), r=3)
    cv.rect((x + 3, yb - h * .62, x + w - 3, yb - h * .3), fill=(244, 230, 190, 255))
    return w


def _k_pack(cv, rng, x, yb, rh):
    w, h = int(rng.uniform(.1, .16) * M), int(rng.uniform(.14, .22) * M)
    cv.rect((x, yb - h, x + w, yb), fill=rng.choice([(220, 50, 40, 255), (240, 190, 40, 255), (60, 120, 200, 255), (70, 170, 90, 255), (250, 250, 245, 255)]),
            outline=(50, 40, 40, 255))
    cv.rect((x + 3, yb - h * .65, x + w - 3, yb - h * .35), fill=(255, 255, 255, 200))
    return w


def _k_bottle(cv, rng, x, yb, rh):
    w, h = int(.07 * M), int(rng.uniform(.2, .3) * M)
    c = rng.choice([(60, 150, 70, 255), (220, 140, 40, 255), (60, 110, 190, 255), (200, 50, 50, 255)])
    cv.rect((x, yb - h * .7, x + w, yb), fill=c, r=3)
    cv.rect((x + w * .3, yb - h, x + w * .7, yb - h * .7), fill=c)
    return w + 2


def _k_bucket(cv, rng, x, yb, rh):
    w, h = int(.26 * M), int(.26 * M)
    c = rng.choice([(40, 110, 190, 255), (210, 60, 50, 255), (230, 190, 50, 255)])
    cv.poly([(x, yb - h), (x + w, yb - h), (x + w * .88, yb), (x + w * .12, yb)], fill=c, outline=(40, 40, 40, 255))
    return w


def _k_fruit(cv, rng, x, yb, rh):
    w = int(rng.uniform(.34, .5) * M)
    h = int(.16 * M)
    cv.rect((x, yb - h, x + w, yb), fill=(190, 150, 96, 255), outline=(100, 70, 40, 255), width=2)
    r = int(.045 * M)
    c = rng.choice([(220, 60, 40, 255), (250, 160, 40, 255), (150, 200, 60, 255), (250, 214, 60, 255), (200, 50, 100, 255)])
    for i in range(int(w / (r * 1.6))):
        for j in range(2):
            cx, cy = x + r + i * r * 1.6, yb - h - j * r * 1.2 + r * .3
            cv.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c, outline=(80, 40, 30, 255))
    return w


def _k_clock(cv, rng, x, yb, rh):
    r = int(rng.uniform(.1, .17) * M)
    cy = yb - r
    cv.ellipse((x, cy - r, x + 2 * r, cy + r), fill=(246, 244, 236, 255), outline=rng.choice([(30, 30, 30, 255), (150, 110, 40, 255), (170, 30, 30, 255)]), width=3)
    a = rng.uniform(0, 6.28)
    cx = x + r
    cv.line([(cx, cy), (cx + r * .6 * math.cos(a), cy + r * .6 * math.sin(a))], (20, 20, 20, 255), 2)
    cv.line([(cx, cy), (cx + r * .8 * math.cos(a * 3), cy + r * .8 * math.sin(a * 3))], (20, 20, 20, 255), 2)
    return 2 * r


def _k_washer(cv, rng, x, yb, rh):
    w = int(.52 * M)
    h = min(int(.62 * M), rh * .96)
    cv.rect((x, yb - h, x + w, yb), fill=(236, 238, 240, 255), outline=(150, 156, 160, 255), width=2, r=4)
    cv.rect((x + 4, yb - h + 4, x + w - 4, yb - h + 16), fill=(130, 140, 150, 255))
    cv.ellipse((x + w * .2, yb - h * .72, x + w * .8, yb - h * .12), fill=(160, 200, 230, 255), outline=(90, 100, 110, 255), width=4)
    return w


def _k_tool(cv, rng, x, yb, rh):
    h = int(rng.uniform(.25, .45) * M)
    c = rng.choice([(120, 126, 130, 255), (190, 50, 40, 255), (60, 60, 64, 255)])
    cv.line([(x, yb - h), (x, yb)], c, 4)
    cv.rect((x - 6, yb - h, x + 6, yb - h + 8), fill=(100, 106, 110, 255))
    return 12


def _figures(cv, fn, box, rng, colour, floor, groups=None):
    """Paint silhouette groups (the same drawings as the shadow-puppet windows) in a flat colour on an interior."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, floor - y0
    dw, dh, sc = _design(w, h)
    s = Sil(dw, dh)
    n = groups or max(1, int(round(dw / (2.6 * M))))
    gw = min(dw / n - .15 * M, 3.0 * M)
    for i in range(n):
        fn(s, (i + .5) * dw / n, dh - .02 * M, rng, gw)
    sil = s.result(1.0)
    if sc < 1:
        sil = sil.resize((w, h), Image.LANCZOS)
    cv.im.paste(Image.new("RGBA", sil.size, colour), (x0, y0), sil)
    cv.d = ImageDraw.Draw(cv.im)


def _plant_art(cv, x, yb, h):
    cv.rect((x - .1 * M, yb - .24 * M, x + .1 * M, yb), fill=(150, 112, 80, 255), outline=(90, 64, 44, 255), r=3)
    for ang, ln, col in ((-52, .5, (62, 130, 72)), (-26, .66, (76, 150, 84)), (0, .74, (58, 136, 76)), (26, .64, (84, 156, 88)), (52, .46, (64, 134, 72))):
        a = math.radians(ang)
        tx, ty = x + math.sin(a) * ln * M * h, yb - .24 * M - math.cos(a) * ln * M * h
        cv.line([(x, yb - .24 * M), (tx, ty)], (46, 100, 56, 255), 3)
        cv.ellipse((tx - .08 * M, ty - .12 * M, tx + .08 * M, ty + .1 * M), fill=col + (255,), outline=(40, 90, 52, 255))


def _info_screen(cv, x, y, w, h, rng):
    cv.rect((x, y, x + w, y + h), fill=(36, 40, 46, 255), outline=(110, 114, 120, 255), width=2, r=3)
    cv.rect((x + 5, y + 5, x + w - 5, y + h - 5), fill=(44, 92, 150, 255), glow=150)
    for i in range(max(2, int((h - 14) / 12))):
        ww = (w - 20) * rng.uniform(.4, .9)
        cv.rect((x + 10, y + 10 + i * 12, x + 10 + ww, y + 15 + i * 12), fill=(176, 206, 240, 255), glow=170)


def _notices(cv, rng, n, trade):
    """Small plain notices for a bank, money changer or property agency: a coloured header and grey lines, no prices or sale words."""
    w, h = cv.w, cv.h
    heads = {"bank": ["服務時間", "網上理財"], "exchange": ["外幣兌換", "營業時間"], "property": ["租售服務", "歡迎查詢"]}[trade]
    for i in range(n):
        nw, nh = int(.42 * M), int(.5 * M)
        x = int((i + .5) * w / n - nw / 2 + rng.randint(-8, 8))
        y = int(rng.uniform(.2, .45) * h)
        cv.rect((x, y, x + nw, y + nh), fill=(248, 248, 244, 255), outline=(150, 154, 158, 255), width=1, glow=140)
        cv.rect((x, y, x + nw, y + int(.12 * M)), fill=(40, 84, 138, 255), glow=120)
        cv.text(x + nw / 2, y + int(.06 * M), heads[i % 2], "heiti", int(.085 * M), (240, 244, 250, 255), 150)
        for j in range(4):
            cv.rect((x + 6, y + int(.19 * M) + j * int(.06 * M), x + nw - 6 - rng.randint(0, 14), y + int(.19 * M) + j * int(.06 * M) + 3), fill=(150, 154, 160, 255))


def _calm_interior(cv, trade, rng, box, floor_y):
    """Bank, money changer and property agency: a calm lit room. No cartons, price stickers or sale tags."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    top = y0 + int(.07 * h)
    if trade == "exchange":
        wall = (186, 196, 194)
    elif trade == "bank":
        wall = (222, 224, 224)
    else:
        wall = (236, 234, 226)
    cv.gradient((x0, top, x1, floor_y), tuple(int(c * .9) for c in wall), wall, 150, 130)
    cv.rect((x0, floor_y, x1, y1), fill=(122, 118, 112, 255), glow=70)
    for k in range(max(2, int(w / (1.6 * M)))):
        lx = x0 + (k + .5) * w / max(2, int(w / (1.6 * M)))
        ceiling_light(cv, lx - .5 * M, lx + .5 * M, y0 + int(.1 * h))
    figs = {"exchange": _sil_exchange, "bank": _sil_bank, "property": _sil_property}[trade]
    if trade == "exchange":
        # the board and the teller counter come from the same drawing as the shadow window; the rate board is lit and coloured
        bx0, by0 = x0 + int(.5 * w - .55 * M), y0 + int(.17 * h)
        cv.rect((bx0, by0, bx0 + 1.1 * M, by0 + .75 * M), fill=(10, 12, 14, 255), outline=(150, 150, 150, 255), width=3, glow=200)
        codes = ["USD", "EUR", "JPY", "GBP", "AUD", "CNY"]
        for i in range(6):
            ry = by0 + .06 * M + i * .105 * M
            cv.text(bx0 + .16 * M, ry + .04 * M, codes[i], "en", int(.07 * M), (232, 232, 232, 255), 200)
            cv.text(bx0 + .6 * M, ry + .04 * M, "%.3f" % rng.uniform(.5, 12), "en", int(.07 * M), (80, 226, 110, 255), 230)
            cv.text(bx0 + .95 * M, ry + .04 * M, "%.3f" % (rng.uniform(.5, 12) + .1), "en", int(.07 * M), (255, 186, 60, 255), 230)
        _figures(cv, _sil_exchange_low, box, rng, (54, 58, 70, 255), floor_y)
    elif trade == "bank":
        _figures(cv, _sil_bank, box, rng, (60, 64, 76, 255), floor_y)
        for sx in (x0 + int(.18 * w), x0 + int(.82 * w)):
            _info_screen(cv, sx - .27 * M, y0 + .22 * h, .54 * M, .44 * M, rng)
    else:
        _figures(cv, _sil_property, box, rng, (66, 66, 76, 255), floor_y)
        # a wall map and listing cards without prices
        for i in range(max(2, int(w / (.8 * M)))):
            cx = x0 + (i + .5) * w / max(2, int(w / (.8 * M)))
            cv.rect((cx - .28 * M, y0 + .2 * h, cx + .28 * M, y0 + .2 * h + .68 * M), fill=(250, 250, 246, 255), outline=(160, 164, 168, 255), glow=140)
            cv.rect((cx - .24 * M, y0 + .2 * h + .04 * M, cx + .24 * M, y0 + .2 * h + .34 * M), fill=(118, 152, 190, 255), glow=140)
            for j in range(3):
                cv.rect((cx - .24 * M, y0 + .2 * h + .42 * M + j * .075 * M, cx + .24 * M - rng.randint(0, 20), y0 + .2 * h + .45 * M + j * .075 * M), fill=(156, 160, 166, 255))
    if trade == "bank":
        _plant_art(cv, x0 + int(.08 * w), floor_y, 1.0)


def _sil_exchange_low(s, cx, base, rng, gw):
    _sil_exchange(s, cx, base, rng, gw, board=False)


def interior(cv: Cv, trade: str, rng: random.Random, box, dim=1.0):
    """The look behind the glass: a lit room painted flat."""
    x0, y0, x1, y1 = [int(v) for v in box]
    h = y1 - y0
    wall = {"dried_seafood": (238, 220, 176), "herbs": (214, 176, 118), "exchange": (40, 44, 52), "clocks": (226, 214, 190),
            "hardware": (196, 200, 200), "laundry": (244, 226, 92), "stationery": (240, 236, 224), "tea": (160, 52, 40),
            "grocery": (246, 238, 206), "fruit": (246, 240, 200), "property": (244, 244, 240), "bank": (232, 232, 228)}.get(trade, (232, 222, 190))
    cv.gradient((x0, y0, x1, y1), tuple(int(c * .86) for c in wall), wall, 190, 170)
    cv.rect((x0, y0, x1, y0 + int(.07 * h)), fill=(70, 62, 56, 255), glow=60)
    ceiling_light(cv, x0 + 8, x1 - 8, y0 + int(.10 * h))
    floor_y = y1 - int(.06 * h)
    cv.rect((x0, floor_y, x1, y1), fill=(120, 106, 92, 255), glow=90)

    if trade in CALM:
        _calm_interior(cv, trade, rng, (x0, y0, x1, y1), floor_y)
        return

    rows = {"dried_seafood": 3, "herbs": 3, "clocks": 3, "hardware": 3, "laundry": 2, "stationery": 4, "tea": 3, "grocery": 4, "fruit": 2}.get(trade, 3)
    top = y0 + int(.17 * h)
    bot = y0 + int(.76 * h)
    rh = (bot - top) / rows
    kinds = {
        "dried_seafood": [_k_jar([(176, 112, 70, 255), (214, 176, 120, 255), (236, 150, 90, 255), (120, 80, 56, 255)])] * 3 + [_k_carton, _k_sack, _k_card(["$68", "$120", "$88", "每斤$55"])],
        "herbs": [_k_drawers, _k_jar([(110, 70, 40, 255), (150, 110, 60, 255), (90, 100, 50, 255)]), _k_jar([(176, 130, 80, 255)])],
        "clocks": [_k_clock] * 5 + [_k_carton],
        "hardware": [_k_tool, _k_bucket, _k_carton, _k_tool],
        "laundry": [_k_washer],
        "stationery": [_k_book] * 6 + [_k_carton],
        "tea": [_k_tin] * 4 + [_k_jar([(110, 80, 40, 255), (90, 120, 60, 255)])],
        "grocery": [_k_pack] * 4 + [_k_bottle] * 3 + [_k_carton],
        "fruit": [_k_fruit],
    }[trade]
    for r_i in range(rows):
        yb = top + rh * (r_i + 1) - 6
        if trade == "laundry" and r_i == 0:
            for k in range(3):   # shirts on hangers
                sx = x0 + (k + .5) * (x1 - x0) / 3
                cv.poly([(sx - 20, yb - rh * .7), (sx + 20, yb - rh * .7), (sx + 14, yb - 6), (sx - 14, yb - 6)], fill=rng.choice([(250, 250, 250, 255), (120, 170, 230, 255), (240, 190, 200, 255)]), outline=(120, 120, 120, 255))
            continue
        _row(cv, rng, x0, x1, yb, rh, kinds)
        if trade not in ("laundry", "fruit"):
            shelf_board(cv, x0, x1, yb)
    if trade == "dried_seafood":
        for k in range(int((x1 - x0) / (.34 * M))):
            hanging_fish(cv, x0 + 30 + k * .34 * M + rng.randint(-8, 8), y0 + .13 * h, rng.randint(26, 46))
    if trade == "herbs":   # a scale on the counter
        cx = x0 + (x1 - x0) * rng.uniform(.3, .7)
        cv.line([(cx, bot - .26 * M), (cx, bot)], (80, 70, 60, 255), 3)
        cv.line([(cx - .18 * M, bot - .22 * M), (cx + .18 * M, bot - .22 * M)], (80, 70, 60, 255), 3)
    cv.rect((x0, bot, x1, y1), fill=(150, 104, 66, 255), glow=110)   # the counter
    cv.rect((x0, bot, x1, bot + 4), fill=(210, 170, 110, 255), glow=150)


def table_goods(cv, rng, trade, x0, x1, ytop, y1):
    """Open-front trades: a low display of goods along the bottom edge."""
    cv.rect((x0, ytop, x1, y1), fill=(150, 108, 70, 255), glow=90)
    cv.rect((x0, ytop, x1, ytop + 5), fill=(222, 186, 130, 255), glow=140)
    yb = ytop
    kinds = {
        "dried_seafood": [_k_carton, _k_sack, _k_jar([(176, 112, 70, 255), (236, 150, 90, 255)]), _k_card(["$68", "$88", "$128"])],
        "herbs": [_k_jar([(110, 70, 40, 255), (150, 110, 60, 255)]), _k_carton, _k_sack],
        "hardware": [_k_bucket, _k_tool, _k_carton],
        "tea": [_k_tin, _k_jar([(110, 80, 40, 255)])],
        "grocery": [_k_pack, _k_bottle, _k_carton],
        "fruit": [_k_fruit],
    }.get(trade, [_k_carton, _k_jar([(176, 130, 80, 255)])])
    _row(cv, rng, x0, x1, yb, int(.34 * M), kinds)


def frame_door(cv, x, y0, y1, w, handle_side=1):
    """A glass door: thin frame, push bars, kick plate."""
    cv.rect((x, y0, x + w, y1), outline=(60, 64, 68, 255), width=5, glow=None)
    cv.rect((x, y1 - int(.16 * M), x + w, y1), fill=(92, 96, 100, 255), glow=0)
    hx = x + w - 14 if handle_side > 0 else x + 14
    cv.rect((hx - 3, y0 + (y1 - y0) * .42, hx + 3, y0 + (y1 - y0) * .66), fill=(210, 214, 220, 255), glow=0, outline=(40, 44, 50, 255))


def sheen(cv, alpha=34):
    w, h = cv.w, cv.h
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.polygon([(0, 0), (int(w * .25), 0), (int(w * .06), h), (0, h)], fill=(235, 245, 255, alpha))
    d.polygon([(int(w * .32), 0), (int(w * .38), 0), (int(w * .19), h), (int(w * .13), h)], fill=(235, 245, 255, int(alpha * .65)))
    cv.im.alpha_composite(ov)
    cv.d = ImageDraw.Draw(cv.im)


# --- window styles --------------------------------------------------------------------------------------
def _stickers(cv, rng, n, trade):
    w, h = cv.w, cv.h
    for i in range(n):
        kind = rng.random()
        cx = rng.uniform(.1, .9) * w
        cy = rng.uniform(.18, .72) * h
        ang = rng.uniform(-14, 14)
        txt = rng.choice(STICKER_TEXT)
        if kind < .32:
            cv.sticker(cx, cy, .3 * M, .17 * M, ang, (250, 250, 244, 255), (30, 30, 34, 255), [txt], int(.09 * M))
        elif kind < .64:
            cv.sticker(cx, cy, .26 * M, .22 * M, ang, (252, 226, 40, 255), (200, 26, 30, 255), [txt, "$" + str(rng.choice([8, 10, 18, 38]))], int(.085 * M))
        else:
            cv.sticker(cx, cy, .22 * M, .3 * M, ang, (210, 34, 38, 255), (255, 244, 200, 255), [txt[:2], txt[2:] or "貨"], int(.1 * M))


# --- shadow puppets ----------------------------------------------------------------------------------------
CALM = ("bank", "exchange", "property")   # no price stickers, cartons or sale tags


def _lighter(a, b):
    from PIL import ImageChops
    return ImageChops.lighter(a, b)


class Sil:
    """A silhouette mask drawn at 2x, in metres from a floor line. 255 = shadow, 0 cuts a hole back to the lit glass."""
    S = 2

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("L", (w * self.S, h * self.S), 0)
        self.d = ImageDraw.Draw(self.im)

    def m(self, v):
        return v * M * self.S

    def rect(self, x0, y0, x1, y1, v=255, r=0):
        b = _norm((x0 * self.S, y0 * self.S, x1 * self.S, y1 * self.S))
        if r:
            self.d.rounded_rectangle(b, radius=int(r * self.S), fill=v)
        else:
            self.d.rectangle(b, fill=v)

    def ell(self, x0, y0, x1, y1, v=255):
        self.d.ellipse(_norm((x0 * self.S, y0 * self.S, x1 * self.S, y1 * self.S)), fill=v)

    def poly(self, pts, v=255):
        self.d.polygon([(x * self.S, y * self.S) for x, y in pts], fill=v)

    def line(self, pts, w, v=255):
        self.d.line([(x * self.S, y * self.S) for x, y in pts], fill=v, width=max(1, int(w * self.S)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = w * self.S / 2
            self.d.ellipse([x * self.S - r, y * self.S - r, x * self.S + r, y * self.S + r], fill=v)

    def stamp(self, fn, cx, cy, angle=0.0, flip=False, size=(1.2, 1.2)):
        """Draw fn(Sil) on a scratch mask centred on (cx, cy), then rotate and merge."""
        sw, sh = int(size[0] * M), int(size[1] * M)
        tmp = Sil(sw, sh)
        fn(tmp, sw / 2, sh / 2)
        im = tmp.im
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if angle:
            im = im.rotate(angle, resample=Image.BICUBIC, expand=False)
        full = Image.new("L", self.im.size, 0)
        full.paste(im, (int(cx * self.S - im.width / 2), int(cy * self.S - im.height / 2)))
        self.im = _lighter(self.im, full)
        self.d = ImageDraw.Draw(self.im)

    def result(self, blur=1.2):
        im = self.im.resize((self.w, self.h), Image.LANCZOS)
        return im.filter(ImageFilter.GaussianBlur(blur))


def _p_person(s, cx, base, face=1, h=1.6, arms="rest", hands=None):
    """A person h metres tall with head, neck, shoulders, torso and two arms. Returns the two hand points."""
    k = M
    top = base - h * k
    r = .098 * k
    s.ell(cx - r * .9, top, cx + r * .9, top + 2 * r * 1.08)
    ny = top + 2 * r * 1.02
    s.rect(cx - .036 * k, ny, cx + .036 * k, ny + .1 * k)
    sy = ny + .075 * k
    s.poly([(cx - .07 * k, sy - .03 * k), (cx + .07 * k, sy - .03 * k), (cx + .235 * k, sy + .035 * k), (cx + .215 * k, sy + .14 * k),
            (cx + .18 * k, base), (cx - .18 * k, base), (cx - .215 * k, sy + .14 * k), (cx - .235 * k, sy + .035 * k)])
    sh = [(cx - .2 * k, sy + .07 * k), (cx + .2 * k, sy + .07 * k)]
    out = []
    for i, (sx, sy_) in enumerate(sh):
        side = -1 if i == 0 else 1
        hp = (hands[i] if hands else (sx + side * .06 * k, sy_ + .5 * k))
        el = ((sx + hp[0]) / 2 + side * .06 * k, (sy_ + hp[1]) / 2 + .1 * k)
        s.line([(sx, sy_), el, hp], .068 * k)
        s.ell(hp[0] - .036 * k, hp[1] - .036 * k, hp[0] + .036 * k, hp[1] + .04 * k)
        out.append(hp)
    return out, sy


def _p_cat(s, x, base, face=1):
    k = M
    f = face
    s.ell(x - .13 * k, base - .2 * k, x + .13 * k, base)                       # body
    s.ell(x + f * .09 * k - .075 * k, base - .33 * k, x + f * .09 * k + .075 * k, base - .19 * k)   # head
    s.poly([(x + f * .05 * k, base - .3 * k), (x + f * .06 * k, base - .4 * k), (x + f * .1 * k, base - .32 * k)])  # ears
    s.poly([(x + f * .12 * k, base - .32 * k), (x + f * .15 * k, base - .4 * k), (x + f * .17 * k, base - .3 * k)])
    s.line([(x - f * .12 * k, base - .06 * k), (x - f * .24 * k, base - .12 * k), (x - f * .27 * k, base - .26 * k)], .035 * k)   # tail


def _p_teapot(s, cx, cy, a=.11, tilt=0.0, face=1):
    k = M

    def draw(t, x, y):
        t.ell(x - a * k, y - .85 * a * k, x + a * k, y + .85 * a * k)
        t.ell(x - .55 * a * k, y - 1.08 * a * k, x + .55 * a * k, y - .7 * a * k)
        t.ell(x - .14 * a * k, y - 1.4 * a * k, x + .14 * a * k, y - 1.0 * a * k)
        t.poly([(x + .75 * a * k, y + .1 * a * k), (x + 2.0 * a * k, y - .9 * a * k), (x + 2.25 * a * k, y - .72 * a * k), (x + .95 * a * k, y + .5 * a * k)])
        t.ell(x - 1.95 * a * k, y - .75 * a * k, x - .6 * a * k, y + .35 * a * k)
        t.ell(x - 1.6 * a * k, y - .52 * a * k, x - .95 * a * k, y + .14 * a * k, 0)
    s.stamp(draw, cx, cy, angle=tilt, flip=face < 0, size=(1.2, 1.2))


def _p_cup(s, x, yb, r=.05):
    k = M
    s.d.pieslice(_norm(((x - r * k) * s.S, (yb - r * k * 1.6) * s.S, (x + r * k) * s.S, (yb + r * k * .4) * s.S)), 0, 180, fill=255)
    s.rect(x - r * k * .5, yb - r * k * .1, x + r * k * .5, yb + r * k * .08)


def _p_jar(s, x, yb, w, h):
    k = M
    s.rect(x, yb - h, x + w, yb, r=w * .22)
    s.rect(x + w * .12, yb - h - h * .12, x + w * .88, yb - h + 2)
    s.rect(x + w * .3, yb - h - h * .2, x + w * .7, yb - h - h * .1)


def _p_fish(s, x, y, ln):
    k = M
    s.line([(x, y - .14 * k), (x, y)], .014 * k)
    s.ell(x - ln * .1, y, x + ln * .1, y + ln)
    s.poly([(x, y + ln * .9), (x - ln * .12, y + ln * 1.15), (x + ln * .12, y + ln * 1.15)])
    s.ell(x - ln * .03, y + ln * .1, x + ln * .03, y + ln * .16, 0)
    s.line([(x, y + ln * .2), (x, y + ln * .8)], .008 * k, 0)


def _p_scale(s, cx, y, face=1):
    """A steelyard hung from a cord: beam, pan and weight."""
    k = M
    s.line([(cx, y - .2 * k), (cx, y)], .016 * k)
    s.line([(cx - .3 * k, y + .02 * k), (cx + .3 * k, y - .02 * k)], .024 * k)
    for ex, ey in ((cx - .3 * k, y + .02 * k), (cx + .26 * k, y - .02 * k)):
        s.line([(ex, ey), (ex - .03 * k, ey + .2 * k)], .01 * k)
        s.line([(ex, ey), (ex + .03 * k, ey + .2 * k)], .01 * k)
    s.d.pieslice(_norm(((cx - .4 * k) * s.S, (y + .08 * k) * s.S, (cx - .16 * k) * s.S, (y + .32 * k) * s.S)), 0, 180, fill=255)
    s.ell(cx + .2 * k, y + .2 * k, cx + .3 * k, y + .3 * k)


def _p_ratebd(s, x, y, w, h, rows=5):
    k = M
    s.rect(x, y, x + w, y + h)
    rh = h / (rows + .6)
    for i in range(rows):
        yy = y + rh * (i + .5)
        s.rect(x + w * .06, yy, x + w * .24, yy + rh * .55, 0)
        s.rect(x + w * .34, yy, x + w * .54, yy + rh * .55, 0)
        s.rect(x + w * .64, yy, x + w * .92, yy + rh * .55, 0)


def _p_notes(s, x, y, ang=0):
    k = M

    for i, da in enumerate((-18, -4, 10)):
        a = math.radians(da)
        w_, h_ = .16 * k, .07 * k
        pts = [(-w_ / 2, -h_ / 2), (w_ / 2, -h_ / 2), (w_ / 2, h_ / 2), (-w_ / 2, h_ / 2)]
        s.poly([(x + px * math.cos(a) - py * math.sin(a) + i * .03 * k, y + px * math.sin(a) + py * math.cos(a) - i * .01 * k) for px, py in pts])


def _p_drawers(s, x, y, cols, rows, cw=.13, ch=.095):
    k = M
    s.rect(x, y, x + cols * cw * k, y + rows * ch * k)
    for i in range(cols):
        for j in range(rows):
            bx, by = x + i * cw * k, y + j * ch * k
            s.rect(bx + .012 * k, by + .012 * k, bx + cw * k - .012 * k, by + ch * k - .012 * k, 0)
            s.rect(bx + cw * k * .5 - .012 * k, by + ch * k * .35, bx + cw * k * .5 + .012 * k, by + ch * k * .6)


def _p_plant(s, x, yb, hh=.6):
    k = M
    s.rect(x - .09 * k, yb - .22 * k, x + .09 * k, yb, r=.02 * k)
    for ang, ln in ((-50, .45), (-25, .6), (0, .66), (25, .58), (50, .42), (-70, .28), (70, .26)):
        a = math.radians(ang)
        tx, ty = x + math.sin(a) * ln * k * hh / .6, yb - .22 * k - math.cos(a) * ln * k * hh / .6
        s.line([(x, yb - .22 * k), (tx, ty)], .02 * k)
        s.ell(tx - .07 * k, ty - .1 * k, tx + .07 * k, ty + .08 * k)


def _sil_exchange(s, cx, base, rng, gw, board=True):
    k = M
    ctop = base - .92 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)                          # counter
    s.rect(cx - gw / 2 - .02 * k, ctop - .05 * k, cx + gw / 2 + .02 * k, ctop)
    gtop = base - 2.05 * k
    s.rect(cx - gw / 2, gtop, cx + gw / 2, gtop + .06 * k)               # teller window: top rail and bars
    for x in np.arange(cx - gw / 2 + .06 * k, cx + gw / 2, .075 * k):
        s.rect(x, gtop, x + .02 * k, ctop - .05 * k)
    px = cx - gw * .16
    hands, sy = _p_person(s, px, base - .0, h=1.62, hands=[(px - .15 * k, ctop - .14 * k), (px + .18 * k, ctop - .22 * k)])
    _p_notes(s, hands[1][0] + .05 * k, hands[1][1] - .08 * k)
    mx = cx + gw * .18                                                    # note-counting machine
    s.rect(mx - .18 * k, ctop - .2 * k, mx + .18 * k, ctop - .05 * k, r=.02 * k)
    s.rect(mx - .12 * k, ctop - .15 * k, mx + .12 * k, ctop - .13 * k, 0)
    s.rect(mx - .16 * k, ctop - .3 * k, mx + .16 * k, ctop - .2 * k, r=.02 * k)
    _p_notes(s, mx + .24 * k, ctop - .22 * k)
    if board:
        bw = min(gw * .36, 1.0 * k)                                       # the rate board above
        _p_ratebd(s, cx - bw / 2, max(.12 * k, base - 2.9 * k), bw, .55 * k, rows=5)


def _sil_bank(s, cx, base, rng, gw):
    k = M
    ctop = base - .95 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)
    for j in range(int(gw / (1.2 * k))):
        wx = cx - gw / 2 + (j + .5) * gw / max(1, int(gw / (1.2 * k)))
        s.rect(wx - .27 * k, ctop - .55 * k, wx + .27 * k, ctop - .52 * k)
        s.rect(wx - .27 * k, ctop - .55 * k, wx - .25 * k, ctop)
        s.rect(wx + .25 * k, ctop - .55 * k, wx + .27 * k, ctop)
        _p_person(s, wx, base, h=1.62, hands=[(wx - .15 * k, ctop - .12 * k), (wx + .15 * k, ctop - .12 * k)])
    _p_plant(s, cx + gw / 2 - .25 * k, base, .9)
    for x in np.arange(cx - gw / 2 + .2 * k, cx + gw / 2 - .5 * k, .8 * k):   # queue rail posts
        s.rect(x - .01 * k, base - .9 * k, x + .01 * k, base)
        s.ell(x - .05 * k, base - .02 * k, x + .05 * k, base + .01 * k)
        s.line([(x, base - .86 * k), (x + .4 * k, base - .78 * k), (x + .8 * k, base - .86 * k)], .012 * k)
    for sx in (cx - gw * .3, cx + gw * .3):                                # information screens
        s.rect(sx - .3 * k, base - 2.6 * k, sx + .3 * k, base - 2.05 * k, r=.02 * k)
        s.rect(sx - .26 * k, base - 2.56 * k, sx + .26 * k, base - 2.09 * k, 0)
        for i in range(3):
            s.rect(sx - .22 * k, base - 2.5 * k + i * .13 * k, sx + .05 * k, base - 2.45 * k + i * .13 * k)


def _sil_property(s, cx, base, rng, gw):
    k = M
    ttop = base - .75 * k
    tx0, tx1 = cx - .55 * k, cx + .55 * k
    s.rect(tx0, ttop, tx1, ttop + .05 * k)                                  # desk
    s.rect(tx0 + .04 * k, ttop, tx0 + .08 * k, base)
    s.rect(tx1 - .08 * k, ttop, tx1 - .04 * k, base)
    for sx, face in ((cx - .72 * k, 1), (cx + .72 * k, -1)):
        _p_person(s, sx, base, h=1.55 if face > 0 else 1.62, hands=[(sx + face * .3 * k, ttop - .08 * k), (sx + face * .42 * k, ttop - .06 * k)])
    s.rect(cx - .17 * k, ttop - .22 * k, cx + .17 * k, ttop, r=.01 * k)    # a laptop
    for i in range(3):                                                      # listings on the wall: pictures and grey lines, no prices
        bx = cx - 1.0 * k + i * .72 * k
        s.rect(bx, base - 2.4 * k, bx + .55 * k, base - 1.75 * k)
        s.rect(bx + .04 * k, base - 2.36 * k, bx + .51 * k, base - 2.08 * k, 0)
        s.rect(bx + .04 * k, base - 2.0 * k, bx + .35 * k, base - 1.97 * k, 0)
        s.rect(bx + .04 * k, base - 1.92 * k, bx + .45 * k, base - 1.89 * k, 0)


def _sil_herbs(s, cx, base, rng, gw):
    k = M
    ctop = base - .95 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)                           # counter
    dx = cx - gw / 2 + .1 * k
    _p_drawers(s, dx, base - 2.5 * k, 5, 8)                                # the drawer cabinet
    if gw > 3.4 * k:
        _p_drawers(s, dx + .78 * k, base - 2.5 * k, 5, 8)
    px = cx + gw * .08
    hands, sy = _p_person(s, px, base, h=1.62, hands=[(px - .5 * k, base - 1.72 * k), (px + .22 * k, ctop - .2 * k)])   # reaching to the cabinet
    _p_scale(s, px + .66 * k, ctop - .78 * k)
    for i in range(5):                                                      # jar row on the counter
        _p_jar(s, cx + gw * .26 + i * .16 * k, ctop, .13 * k, .26 * k if i % 2 else .32 * k)
    s.line([(cx - gw / 2, base - 1.75 * k), (cx - gw / 2 + 1.0 * k, base - 1.75 * k)], .02 * k)
    for i in range(6):
        _p_jar(s, cx - gw / 2 + .08 * k + i * .17 * k, base - 1.75 * k, .13 * k, .28 * k)


def _sil_seafood(s, cx, base, rng, gw):
    k = M
    ctop = base - .9 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)
    n = max(4, int(gw / (.3 * k)))
    for i in range(n):                                                      # fish hung from a rail
        x = cx - gw / 2 + (i + .5) * gw / n
        _p_fish(s, x, max(.2 * k, base - 3.0 * k) + rng.randint(0, 10), rng.uniform(.28, .46) * k)
    s.rect(cx - gw / 2, max(.2 * k, base - 3.0 * k) - .1 * k, cx + gw / 2, max(.2 * k, base - 3.0 * k) - .08 * k)
    px = cx - gw * .12
    hands, sy = _p_person(s, px, base, h=1.62, hands=[(px - .22 * k, ctop - .25 * k), (px + .42 * k, ctop - .98 * k)])
    _p_scale(s, px + .5 * k, ctop - 1.0 * k)
    for i in range(4):
        _p_jar(s, cx + gw * .22 + i * .2 * k, ctop, .16 * k, .34 * k)
    for i in range(3):
        _p_jar(s, cx - gw / 2 + .1 * k + i * .2 * k, base - 1.9 * k, .16 * k, .3 * k)


def _sil_tea(s, cx, base, rng, gw):
    k = M
    ctop = base - .9 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)
    px = cx - gw * .1
    hands, sy = _p_person(s, px, base, h=1.62, hands=[(px - .2 * k, ctop - .15 * k), (px + .5 * k, ctop - .86 * k)])
    _p_teapot(s, px + .64 * k, ctop - .9 * k, .14, tilt=-24)
    s.line([(px + .98 * k, ctop - .86 * k), (px + 1.0 * k, ctop - .5 * k), (px + 1.0 * k, ctop - .16 * k)], .02 * k)   # the stream
    for i in range(4):
        _p_cup(s, px + .98 * k + i * .17 * k, ctop, .065)
    tx0 = cx - gw / 2 + .1 * k
    for i in range(5):                                                      # tea tins on a shelf, top left
        s.rect(tx0 + i * .15 * k, base - 2.45 * k - .26 * k, tx0 + i * .15 * k + .11 * k, base - 2.45 * k, r=.01 * k)
    s.rect(tx0 - .02 * k, base - 2.45 * k, tx0 + .8 * k, base - 2.43 * k)


def _sil_generic(s, cx, base, rng, gw):
    k = M
    ctop = base - .9 * k
    s.rect(cx - gw / 2, ctop, cx + gw / 2, base)
    px = cx - gw * .12
    _p_person(s, px, base, h=1.6, hands=[(px - .2 * k, ctop - .15 * k), (px + .3 * k, ctop - .3 * k)])
    _p_scale(s, cx + gw * .2, ctop - .95 * k)
    for i in range(4):
        _p_jar(s, cx + gw * .3 + i * .17 * k, ctop, .13 * k, .3 * k)


SIL_FOR = {"exchange": _sil_exchange, "bank": _sil_bank, "property": _sil_property, "herbs": _sil_herbs, "dried_seafood": _sil_seafood, "tea": _sil_tea}


def _design(w, h):
    """Silhouettes are drawn for a 3 m tall window and scaled down evenly when the window is shorter. Returns (design w, design h, scale)."""
    sc = min(1.0, h / (3.0 * M))
    return int(w / sc), int(h / sc), sc


def _silhouettes(cv, rng, trade, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    dw, dh, sc = _design(w, h)
    s = Sil(dw, dh)
    fn = SIL_FOR.get(trade, _sil_generic)
    base = dh - .02 * M
    n = max(1, int(round(dw / (2.5 * M))))
    gw = min(dw / n - .15 * M, 2.9 * M)
    for i in range(n):
        fn(s, (i + .5) * dw / n, base, rng, gw)
    if trade in ("herbs", "dried_seafood", "tea", "exchange", "property") and rng.random() < .55:   # the odd shop cat
        cx = rng.choice([.1 * dw + .2 * M, .9 * dw - .2 * M])
        _p_cat(s, cx, base - .9 * M if trade != "property" else base - .75 * M, face=1 if cx < dw / 2 else -1)
    sil = s.result(1.2)
    if sc < 1:
        sil = sil.resize((w, h), Image.LANCZOS)
    dark = Image.new("RGBA", sil.size, (58, 28, 16, 255))
    cv.im.paste(dark, (x0, y0), sil)
    cv.d = ImageDraw.Draw(cv.im)


def paint_open(trade, style, W, H, seed, door_at=None):
    """Return (open_tile RGBA, back RGBA or None, mid RGBA or None) for one shop front."""
    rng = random.Random(seed)
    w, h = int(round(W * M)), int(round(H * M))
    cv = Cv(w, h, glow=230)
    full = (0, 0, w, h)
    kick = int(.16 * M)
    glass = (int(.02 * M), int(.03 * M), w - int(.02 * M), h)
    back = mid = None
    if style == "display":
        interior(cv, trade, rng, (0, 0, w, h - int(.0 * M)))
        table_goods(cv, rng, trade, 0, w, h - int(.46 * M), h)
        for k in range(0 if trade in CALM else max(1, int(W / 2.0))):   # a few price cards on strings
            price_card(cv, (k + .5) * w / max(1, int(W / 2.0)), int(.1 * h), int(.16 * M), int(.1 * M), rng.choice(["$68", "$98", "特價", "新貨"]))
    elif style == "sticker":
        interior(cv, trade, rng, (0, 0, w, h))
        # a haze: the lit room seen through glass
        veil = Image.new("RGBA", (w, h), (255, 236, 196, 70))
        cv.im.alpha_composite(veil)
        cv.d = ImageDraw.Draw(cv.im)
        if trade in CALM:   # notices only: no cartons, price stickers or sale tags
            _notices(cv, rng, max(2, int(W / 1.2)), trade)
        else:
            for k in range(int(W / .7) + 1):   # cartons pressed against the glass
                carton(cv, int(k * .7 * M + rng.randint(0, 20)), h - kick, int(rng.uniform(.3, .5) * M), int(rng.uniform(.2, .4) * M), (186, 142, 92, 255))
        cv.rect((0, h - kick, w, h), fill=(86, 92, 96, 255), glow=0)
        if trade not in CALM:
            _stickers(cv, rng, max(4, int(W * 2.4)), trade)
        sheen(cv, 30)
        if W > 2.2:
            frame_door(cv, int(w * (.62 if rng.random() < .5 else .06)), int(.04 * h), h - kick, int(min(.9 * M, w * .3)))
    elif style == "shadow":
        cv.gradient(full, (255, 214, 130), (255, 190, 100), 215, 195)
        door_x = int(w * .64) if W > 2.2 else None
        _silhouettes(cv, rng, trade, (int(.03 * w), int(.1 * h), (door_x - int(.03 * w)) if door_x else int(.97 * w), h - kick))
        ribs = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ribs)
        for x in range(0, w, 8):
            rd.rectangle([x, 0, x + 1, h], fill=(255, 255, 240, 46))
            rd.rectangle([x + 4, 0, x + 5, h], fill=(120, 80, 40, 20))
        cv.im.alpha_composite(ribs)
        cv.d = ImageDraw.Draw(cv.im)
        cv.rect((0, h - kick, w, h), fill=(86, 92, 96, 255), glow=0)
        if trade not in CALM:
            cv.sticker(w * .2, h * .24, .34 * M, .2 * M, -5, (252, 226, 40, 255), (200, 26, 30, 255), ["新貨到", "歡迎參觀"], int(.08 * M))
        if door_x:
            frame_door(cv, door_x, int(.04 * h), h - kick, int(min(.9 * M, w * .3)))
    else:   # parallax: back wall, cutouts, glass frame with decals
        pad = 32
        bk = Cv(w + 2 * pad, h + 2 * pad, glow=230)
        interior(bk, trade, random.Random(seed ^ 0x5a), (0, 0, bk.w, bk.h))
        # replicate the edge so the layer can slide behind the frame without a gap
        mid = Cv(w + 2 * pad, h + 2 * pad, bg=(0, 0, 0, 0), glow=0)
        for k in range(max(1, int(W / .9))):
            cx = pad + (k + .5) * w / max(1, int(W / .9))
            is_cat = k == 0 and seed % 3 == 0 and trade not in CALM and trade in ("dried_seafood", "tea", "grocery", "clocks", "stationery", "laundry")
            if is_cat:   # a waving cat cutout
                cx_ = cx
                cut = Cv(int(.5 * M), int(.64 * M), bg=(0, 0, 0, 0), glow=0)
                cut.ellipse((.08 * M, .02 * M, .42 * M, .34 * M), fill=(250, 214, 80, 255), outline=(150, 90, 20, 255), width=3)
                cut.poly([(.12 * M, .08 * M), (.17 * M, 0), (.22 * M, .1 * M)], fill=(250, 214, 80, 255))
                cut.poly([(.28 * M, .1 * M), (.33 * M, 0), (.38 * M, .08 * M)], fill=(250, 214, 80, 255))
                cut.rect((.1 * M, .32 * M, .4 * M, .6 * M), fill=(250, 214, 80, 255), r=10, outline=(150, 90, 20, 255), width=3)
                cut.ellipse((.2 * M, .2 * M, .23 * M, .23 * M), fill=(30, 20, 10, 255))
                cut.ellipse((.28 * M, .2 * M, .31 * M, .23 * M), fill=(30, 20, 10, 255))
                cut.rect((.19 * M, .38 * M, .31 * M, .5 * M), fill=(210, 40, 40, 255), r=3)
                cut.text(.25 * M, .445 * M, "財", "heiti", int(.1 * M), (255, 240, 200, 255))
                item = cut.im
            elif trade in CALM:   # a plant, an information stand or a queue post pair
                cut = Cv(int(.5 * M), int(.9 * M), bg=(0, 0, 0, 0), glow=0)
                kk = (seed + k) % 3
                if kk == 0:
                    _plant_art(cut, cut.w / 2, cut.h - 2, .8)
                elif kk == 1:
                    cut.rect((cut.w * .5 - 3, cut.h * .45, cut.w * .5 + 3, cut.h - 4), fill=(110, 114, 120, 255))
                    _info_screen(cut, cut.w * .5 - .2 * M, cut.h * .08, .4 * M, .34 * M, rng)
                else:
                    for px in (cut.w * .15, cut.w * .85):
                        cut.rect((px - 2, cut.h * .25, px + 2, cut.h - 4), fill=(190, 160, 70, 255))
                        cut.ellipse((px - 7, cut.h - 8, px + 7, cut.h - 2), fill=(190, 160, 70, 255))
                    cut.line([(cut.w * .15, cut.h * .3), (cut.w * .5, cut.h * .4), (cut.w * .85, cut.h * .3)], (150, 30, 40, 255), 3)
                item = cut.im
                cx_ = cx
            else:
                cut = Cv(int(.5 * M), int(.5 * M), bg=(0, 0, 0, 0), glow=0)
                interior(cut, trade if trade in ("dried_seafood", "herbs", "tea", "grocery", "fruit", "hardware") else "grocery", random.Random(seed + k), (0, 0, cut.w, cut.h))
                item = cut.im
                cx_ = cx
            # a thick white die-cut border round the cutout
            a = item.getchannel("A") if (is_cat or trade in CALM) else Image.new("L", item.size, 255)
            border = a.filter(ImageFilter.MaxFilter(9))
            sheet = Image.new("RGBA", item.size, (255, 255, 250, 0))
            sheet.putalpha(border)
            sheet.alpha_composite(item)
            mid.im.alpha_composite(sheet, (int(cx_ - sheet.width / 2), int(pad + h - kick - sheet.height - rng.randint(0, 6))))
        mid.d = ImageDraw.Draw(mid.im)
        # the front layer: frame, mullions, door, decals, sheen
        cv.im.paste(bk.im.crop((pad, pad, pad + w, pad + h)), (0, 0))
        cv.g.paste(bk.g.crop((pad, pad, pad + w, pad + h)), (0, 0))
        m_crop = mid.im.crop((pad, pad, pad + w, pad + h))
        cv.im.alpha_composite(m_crop)
        for mx in (int(w * .33), int(w * .67)) if W > 3.0 else (int(w * .5),):
            cv.rect((mx - 4, 0, mx + 4, h), fill=(70, 74, 80, 255), glow=0)
        cv.rect((0, h - kick, w, h), fill=(86, 92, 96, 255), glow=0)
        cv.sticker(w * .16, h * .3, .34 * M, .2 * M, 6, (255, 255, 255, 255), (200, 30, 30, 255), ["推 PUSH", "歡迎"], int(.075 * M))
        sheen(cv, 28)
        holes = Image.new("L", (w, h), 255)
        hd = ImageDraw.Draw(holes)
        for mx in (int(w * .33), int(w * .67)) if W > 3.0 else (int(w * .5),):
            hd.rectangle([mx - 4, 0, mx + 4, h], fill=0)
        hd.rectangle([0, h - kick, w, h], fill=0)
        # back layer carries the hole mask in its alpha, padded for sliding
        back_im = bk.im.copy()
        back_im.putalpha(Image.new("L", back_im.size, 0))
        hp = Image.new("L", back_im.size, 0)
        hp.paste(holes, (pad, pad))
        back_im.putalpha(hp)
        back = back_im
        mid = mid.im
    # edge: a dark line so the panel reads against the wall
    return cv.tile(), back, mid


def paint_closed(trade, W, H, seed, gag=None, grille=False):
    """The roller shutter. gag is an index into JOKES or None."""
    rng = random.Random(seed ^ 0xc105ed)
    w, h = int(round(W * M)), int(round(H * M))
    cv = Cv(w, h, glow=0)
    base = rng.choice([(150, 154, 152), (142, 146, 148), (160, 160, 154), (128, 134, 138)])
    if grille:
        cv.rect((0, 0, w, h), fill=(32, 36, 42, 255))
        for x in range(-h, w, 14):
            cv.line([(x, 0), (x + h, h)], (150, 156, 160, 255), 2)
            cv.line([(x + h, 0), (x, h)], (150, 156, 160, 255), 2)
        cv.rect((0, 0, w, h), outline=(100, 104, 110, 255), width=6)
    else:
        for y in range(0, h):
            k = (y % 6)
            sh = (-26, -8, 8, 14, 4, -14)[k]
            cv.d.line([(0, y), (w, y)], fill=tuple(int(max(0, min(255, c + sh))) for c in base) + (255,))
        for x in (int(w * .2), int(w * .8)):   # guide rails
            cv.rect((x - 3, 0, x + 3, h), fill=(110, 114, 116, 255))
        cv.rect((0, 0, w, int(.2 * M)), fill=(98, 104, 108, 255))   # roll housing
        cv.line([(0, int(.2 * M)), (w, int(.2 * M))], (60, 64, 68, 255), 3)
        cv.rect((int(w * .4), h - 12, int(w * .6), h - 4), fill=(70, 74, 78, 255))   # handle plate
    if gag is not None and not grille:
        a, b = JOKES[gag % len(JOKES)]
        if gag % len(JOKES) == 2:
            cv.ellipse((w * .4, h * .55, w * .6, h * .95), fill=(24, 22, 22, 255))
            cv.poly([(w * .42, h * .6), (w * .44, h * .5), (w * .47, h * .58)], fill=(24, 22, 22, 255))
            cv.poly([(w * .53, h * .58), (w * .56, h * .5), (w * .58, h * .6)], fill=(24, 22, 22, 255))
            cv.ellipse((w * .44, h * .66, w * .47, h * .69), fill=(255, 220, 60, 255))
            cv.ellipse((w * .53, h * .66, w * .56, h * .69), fill=(255, 220, 60, 255))
        cv.sticker(w * (.35 + .3 * rng.random()), h * .4, min(w * .6, .9 * M), .46 * M, rng.uniform(-4, 4), (252, 250, 240, 255), (30, 30, 34, 255),
                   [t for t in (a, b) if t], int(.1 * M), glow=0)
    return cv.tile()


def paint_gate(kind, W, H, seed):
    """Doors: 'stair', 'lobby', 'garage' as one tile. Alpha is the glow (lobbies stay lit at night)."""
    rng = random.Random(seed)
    w, h = int(round(W * M)), int(round(H * M))
    cv = Cv(w, h, glow=0)
    if kind == "stair":
        cv.rect((0, 0, w, h), fill=(26, 24, 24, 255))
        cv.gradient((int(w * .12), int(h * .1), int(w * .88), h), (40, 38, 36), (14, 12, 12))
        cv.rect((int(w * .12), int(h * .1), int(w * .88), h), outline=(150, 154, 156, 255), width=3)
        gx0, gx1 = int(w * .16), int(w * .84)
        for x in range(gx0, gx1, 12):   # collapsible gate, standing open at the right
            cv.line([(x, int(h * .16)), (x, h - 4)], (120, 126, 130, 255), 2)
        for y in range(int(h * .2), h, int(h * .16)):
            cv.line([(gx0, y), (gx1, y)], (110, 116, 120, 255), 2)
        # letter boxes on the left wall
        for i in range(4):
            for j in range(3):
                bx = gx0 + 2 + i * (.1 * M)
                by = h * .44 + j * .12 * M
                cv.rect((bx, by, bx + .08 * M, by + .1 * M), fill=(120, 124, 128, 255), outline=(60, 64, 68, 255))
        cv.rect((0, 0, w, int(h * .1)), fill=(70, 66, 62, 255))
        return cv.tile()
    if kind == "garage":
        cv.rect((0, 0, w, h), fill=(18, 18, 20, 255))
        cv.gradient((0, int(h * .08), w, h), (36, 36, 40), (10, 10, 12))
        for x in range(0, w, int(.5 * M)):
            cv.rect((x, 0, x + int(.25 * M), int(h * .08)), fill=(240, 200, 40, 255))
        cv.text(w * .88, h * .3, "P", "heiti", int(.3 * M), (70, 140, 230, 255), 160)
        cv.rect((w * .8, h * .2, w * .96, h * .42), outline=(70, 140, 230, 255), width=3, glow=160)
        return cv.tile()
    # lobby: a stone surround and glass doors; behind the glass a dark hall with ceiling lights, a reception desk and lift doors
    cv.rect((0, 0, w, h), fill=(150, 144, 134, 255))
    for x in range(0, w, int(.6 * M)):
        cv.rect((x, 0, x + int(.6 * M) - 2, h), fill=mix((156, 150, 140), (136, 130, 122), rng.random()), outline=(118, 112, 104, 255))
    n = max(1, int(W / 1.8))
    dw = min(1.0 * M, (w - .5 * M) / (2 * n))
    gx0, gx1 = int(w / 2 - n * dw), int(w / 2 + n * dw)
    y0, y1 = int(.08 * h), h - 2
    gh = y1 - y0
    cv.gradient((gx0, y0, gx1, y1), (26, 32, 36), (46, 52, 54), 90, 110)                       # the hall, dark
    cv.rect((gx0, y0, gx1, y0 + int(.09 * gh)), fill=(60, 64, 66, 255), glow=40)                # ceiling
    nl = max(2, int((gx1 - gx0) / (.75 * M)))
    for i in range(nl):                                                                          # ceiling lights, warm and small
        lx = gx0 + (i + .5) * (gx1 - gx0) / nl
        cv.rect((lx - .15 * M, y0 + int(.11 * gh), lx + .15 * M, y0 + int(.11 * gh) + 5), fill=(255, 226, 168, 255), glow=185)
        cv.poly([(lx - .15 * M, y0 + int(.11 * gh) + 5), (lx + .15 * M, y0 + int(.11 * gh) + 5), (lx + .3 * M, y0 + int(.3 * gh)), (lx - .3 * M, y0 + int(.3 * gh))],
                fill=(52, 54, 54, 255))
    fl = y1 - int(.12 * gh)
    cv.rect((gx0, fl, gx1, y1), fill=(86, 88, 88, 255), glow=60)                                 # stone floor
    cv.rect((gx0, fl, gx1, fl + 3), fill=(120, 122, 122, 255), glow=40)
    # lift doors on the far wall
    lw = int(min(.55 * M * 2, (gx1 - gx0) * .36))
    lx0 = gx1 - int(.12 * (gx1 - gx0)) - lw if n > 1 else gx0 + int((gx1 - gx0) * .55)
    ly0, ly1 = y0 + int(.33 * gh), fl
    cv.rect((lx0 - 5, ly0 - 5, lx0 + lw + 5, ly1), fill=(96, 98, 100, 255))
    cv.rect((lx0, ly0, lx0 + lw // 2 - 1, ly1), fill=(160, 166, 170, 255), outline=(110, 114, 118, 255))
    cv.rect((lx0 + lw // 2 + 1, ly0, lx0 + lw, ly1), fill=(154, 160, 164, 255), outline=(110, 114, 118, 255))
    cv.rect((lx0 + lw // 2 - 6, ly0 - 20, lx0 + lw // 2 + 6, ly0 - 8), fill=(40, 20, 12, 255), glow=0)
    cv.poly([(lx0 + lw // 2, ly0 - 19), (lx0 + lw // 2 - 4, ly0 - 10), (lx0 + lw // 2 + 4, ly0 - 10)], fill=(255, 170, 60, 255), glow=200)
    cv.rect((lx0 + lw + 10, ly0 + int(.2 * (ly1 - ly0)), lx0 + lw + 16, ly0 + int(.3 * (ly1 - ly0))), fill=(220, 190, 110, 255), glow=150)
    # a reception desk at the left
    dx0, dx1 = gx0 + int(.06 * (gx1 - gx0)), gx0 + int(.06 * (gx1 - gx0)) + int(min(1.4 * M, (gx1 - gx0) * .4))
    dt = fl - int(.35 * gh)
    cv.rect((dx0, dt, dx1, fl), fill=(104, 74, 50, 255), outline=(60, 40, 26, 255), width=2)
    cv.rect((dx0 - 4, dt - 6, dx1 + 4, dt), fill=(176, 140, 100, 255), glow=70)
    cv.rect((dx0 + int(.1 * M), dt - int(.14 * M), dx0 + int(.2 * M), dt - 6), fill=(240, 200, 120, 255), glow=190)      # a desk lamp
    cv.rect((dx0 + int(.1 * M), fl - int(.3 * gh) + 6, dx1 - int(.1 * M), fl - int(.3 * gh) + 14), fill=(40, 30, 22, 255))
    for k in range(n):
        cx = (k + .5) * w / n
        x0, x1 = cx - dw, cx + dw
        cv.rect((x0, y0, x1, y1), outline=(176, 180, 184, 255), width=6)
        cv.line([(cx, y0), (cx, y1)], (176, 180, 184, 255), 5)
        for hx in (cx - 12, cx + 12):
            cv.rect((hx - 3, h * .45, hx + 3, h * .62), fill=(220, 224, 230, 255), glow=0)
    return cv.tile()


def paint_detail(detail, W, H, seed, board=None, name=None):
    rng = random.Random(seed)
    w, h = int(round(W * M)), int(round(H * M))
    cv = Cv(w, h, glow=0)
    if detail == "cash_machine":
        cv.rect((0, 0, w, h), fill=(176, 172, 164, 255))
        cv.rect((w * .15, h * .06, w * .85, h * .94), fill=(210, 212, 214, 255), outline=(110, 114, 118, 255), width=3)
        cv.rect((w * .24, h * .12, w * .76, h * .3), fill=(255, 176, 60, 255), glow=255)
        cv.rect((w * .26, h * .4, w * .74, h * .56), fill=(46, 52, 60, 255), outline=(150, 154, 158, 255), width=2, glow=40)
        for i in range(3):
            for j in range(3):
                cv.rect((w * (.3 + i * .15), h * (.6 + j * .08), w * (.3 + i * .15 + .1), h * (.6 + j * .08 + .05)), fill=(90, 94, 100, 255))
        cv.rect((w * .3, h * .88, w * .7, h * .91), fill=(20, 20, 20, 255), glow=140)
        return cv.tile()
    if detail == "stone_plaque":
        cv.rect((0, 0, w, h), fill=(200, 196, 188, 255))
        cv.rect((w * .06, h * .1, w * .94, h * .9), fill=(58, 60, 62, 255), outline=(210, 190, 120, 255), width=4)
        if name:                 # the census gives [Chinese, English], always fictional; without it the stone stays blank
            cv.text(w / 2, h * .38, name[0], "songti", int(h * .26), (226, 200, 130, 255))
            cv.text(w / 2, h * .68, name[1], "en", int(h * .12), (226, 200, 130, 255))
        return cv.tile()
    # poster panel: the project's placeholder art
    bg = rgb(board) if board else (36, 64, 126, 255)
    cv.rect((0, 0, w, h), fill=bg)
    cv.rect((int(.04 * M), int(.04 * M), w - int(.04 * M), h - int(.04 * M)), outline=(240, 240, 236, 255), width=3)
    fg = (240, 240, 236, 255) if lum(bg) < .6 else (30, 30, 34, 255)
    cv.text(w / 2, h * .42, "Ads to be added", "en", int(min(h * .22, w / 9)), fg, 160)
    cv.text(w / 2, h * .7, "廣告招租", "heiti", int(min(h * .18, w / 10)), fg, 160)
    return cv.tile()


# --- signs ----------------------------------------------------------------------------------------------
def paint_fascia(zh, en, board, text, W, H, font, tag="", free=None):
    """A fascia board face. A (glow): lit boxes glow broadly, dark wooden boards glow in the lettering only."""
    ppm = PPM_S
    w, h = int(round(W * ppm)), int(round(H * ppm))
    bg, fg = rgb(board), rgb(text)
    light_board = lum(bg) > .45
    cv = Cv(w, h, bg=bg, glow=150 if light_board else 36)
    cv.rect((0, 0, w - 1, h - 1), outline=mix(bg, fg, .55), width=max(2, int(.02 * ppm)))
    if light_board:
        cv.rect((int(.06 * ppm), int(.06 * ppm), w - int(.06 * ppm), h - int(.06 * ppm)), outline=fg, width=max(2, int(.015 * ppm)))
    n = len(zh)
    inner_h = h - 2 * int(.08 * ppm)
    two = bool(en) and H >= .75
    zh_h = inner_h * (.62 if two else .84)
    if tag and H >= 1.05:
        zh_h = inner_h * .5
    f0, f1 = (free[0] * ppm, free[1] * ppm) if free else (0, w)     # the lettering stays in the part no blade sign covers
    mid = (f0 + f1) / 2
    avail = f1 - f0 - 2 * int(.22 * ppm)
    fs = int(min(zh_h, avail / (n * 1.02)))
    spacing = min(fs * .45, max(0, (avail - n * fs) / max(1, n - 1)))
    total = n * fs + (n - 1) * spacing
    y_zh = h * .5 - (inner_h * .12 if two else 0) - (inner_h * .1 if tag and H >= 1.05 else 0)
    x = mid - total / 2 + fs / 2
    for ch in zh:
        cv.text(x, y_zh, ch, font, fs, fg, 255)
        x += fs + spacing
    if two:
        efs = int(min(inner_h * .17, avail / (len(en) * .62)))
        cv.text(mid, h * .5 + inner_h * (.37 if not (tag and H >= 1.05) else .25), en, "en", max(10, efs), fg, 255)
    if tag and H >= 1.05:
        tfs = int(min(inner_h * .12, avail / (len(tag) * .95)))
        cv.text(mid, h * .5 + inner_h * .39, tag, "heiti", max(10, tfs), fg, 230)
    return cv.tile()


def paint_blade(zh, board, text, W, H, font):
    """A blade sign face of W x H metres. Tall and narrow: characters stacked; wide and short: one line."""
    ppm = PPM_S
    w, h = max(8, int(round(W * ppm))), max(8, int(round(H * ppm)))
    bg, fg = rgb(board), rgb(text)
    cv = Cv(w, h, bg=bg, glow=150 if lum(bg) > .45 else 40)
    cv.rect((0, 0, w - 1, h - 1), outline=fg, width=max(2, int(.02 * ppm)))
    if h >= 1.1 * w:
        chars = zh[:4]
        n = len(chars)
        fs = int(min(w * .74, (h - .2 * ppm) / n * .9))
        for k, ch in enumerate(chars):
            cv.text(w / 2, h * .5 + (k - (n - 1) / 2) * fs * 1.08, ch, font, fs, fg, 255)
    else:
        n = max(1, min(len(zh), int((w - .1 * ppm) / max(1, h * .62))))
        chars = zh[:n]
        fs = int(min(h * .7, (w - .12 * ppm) / n / 1.05))
        for k, ch in enumerate(chars):
            cv.text(w / 2 + (k - (n - 1) / 2) * fs * 1.05, h * .5, ch, font, fs, fg, 255)
    return cv.tile()


def paint_ac(W, H):
    """Front of a window air conditioner: pale grey casing, a round fan grille, a louvre strip. Not lit at night."""
    ppm = PPM_S
    w, h = max(16, int(round(W * ppm))), max(16, int(round(H * ppm)))
    cv = Cv(w, h, bg=(214, 216, 214, 255), glow=0)
    cv.rect((0, 0, w - 1, h - 1), outline=(150, 154, 154, 255), width=3)
    cv.rect((int(.04 * w), int(.06 * h), int(.96 * w), int(.2 * h)), fill=(196, 200, 200, 255), outline=(150, 154, 154, 255))
    for x in range(int(.06 * w), int(.94 * w), 7):
        cv.line([(x, int(.09 * h)), (x, int(.17 * h))], (160, 164, 164, 255), 1)
    r = int(min(w * .38, h * .36))
    cx, cy = int(w * .5), int(h * .6)
    cv.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(190, 194, 194, 255), outline=(120, 124, 126, 255), width=3)
    for k in range(1, 5):
        rr = int(r * k / 5)
        cv.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(112, 116, 118, 255), width=2)
    for k in range(12):
        a = k * math.pi / 6
        cv.line([(cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a))], (112, 116, 118, 255), 2)
    cv.ellipse((cx - int(r * .14), cy - int(r * .14), cx + int(r * .14), cy + int(r * .14)), fill=(96, 100, 102, 255))
    return cv.tile()


def solid_tile(colour, size=8):
    return Image.new("RGBA", (size, size), colour)
