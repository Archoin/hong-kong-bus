"""Print the surveyed frontage schedule onto a single padded day / light atlas."""

import sys
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageOps
from lettering import mask
from shopfronts.paint import add_glass_sheen, draw_centered, draw_rotated_box

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "facades"))
from frontage_layout import UNITS, BLADES, PALETTE

OUT = ROOT / "assets/city/facades"
GOLD = "#f4cb78"
WHITE = "#fff2dc"
DARK = "#25232b"
OPEN = {"mart", "hardware", "books", "tea", "nest", "tonic", "herbs", "noodles", "cafe"}


def fit(im, text, bounds, ink, font="serif", shadow=False):
    if not text:
        return
    x, y, r, b = bounds
    m = mask(text, font).resize((r - x, b - y), Image.Resampling.LANCZOS)
    if shadow:
        im.paste("#2c1e1b", (x + 3, y + 4, r + 3, b + 4), m)
    im.paste(ink, bounds, m)


def base(col):
    im = Image.new("RGBA", (496, 496), col)
    return im, ImageDraw.Draw(im)


def display(im, d, k, rng):
    # All stock, shelving and ceiling reflections are paint on the surveyed plane.
    d.rectangle((8, 120, 488, 481), "#3c2925")
    for x in range(32, 490, 91):
        d.rounded_rectangle((x, 138, x + 51, 145), 3, WHITE)
    for row, y in enumerate(range(219, 410, 61)):
        d.rectangle((16, y - 56, 480, y), "#744938")
        d.rectangle((16, y - 4, 480, y + 3), "#cda26c")
        d.line((16, y, 480, y), WHITE, 2)
        x = 21
        while x < 452:
            c = rng.choice(
                ["#bb3024", "#ce8135", "#ebc05b", "#e7e0b0", "#286953", "#337283"]
            )
            h = rng.randint(33, 48)
            if k == "tea":
                d.ellipse(
                    (x, y - 53, x + 43, y - 10),
                    rng.choice([WHITE, "#e4c995", "#f3dfac"]),
                    GOLD,
                    3,
                )
                draw_centered(d, x + 21, y - 31, "茶", "songti", 20, "#9a3823")
                x += 51
            elif k in ("herbs", "tonic", "nest"):
                d.rounded_rectangle(
                    (x, y - 46, x + 28, y - 7), 6, "#eba84f", "#f6dfad", 2
                )
                d.rectangle(
                    (x + 2, y - 47, x + 26, y - 41),
                    "#c2261e" if k != "nest" else "#259463",
                )
                d.rectangle((x + 3, y - 29, x + 25, y - 14), WHITE)
                d.line((x + 7, y - 39, x + 7, y - 11), "#ffebad", 3)
                d.line((x + 12, y - 23, x + 23, y - 23), "#ad3726", 3)
                x += 35
            elif k == "cafe" or k == "noodles":
                d.rectangle((x, y - 55, x + 42, y - 6), "#503732")
                d.rounded_rectangle((x + 7, y - 32, x + 31, y - 8), 6, "#c79a6c")
                d.ellipse((x + 5, y - 34, x + 34, y - 26), WHITE)
                x += 45
            else:
                w = rng.randrange(8, 19) if k == "books" else rng.randrange(19, 39)
                if k == "hardware":
                    c = "#b08961"
                d.rectangle((x, y - h, x + w - 2, y - 6), c)
                d.rectangle((x + 2, y - h + 4, x + w - 5, y - h + 10), WHITE)
                d.line((x + 3, y - 12, x + w - 4, y - 12), DARK, 2)
                x += w
    if k in ("cafe", "noodles", "tea"):
        for x in [87, 256, 409]:
            d.line((x, 125, x, 196), DARK, 4)
            d.pieslice((x - 32, 179, x + 32, 237), 180, 360, "#bf7632")
            d.ellipse((x - 29, 201, x + 29, 211), WHITE)
        d.rectangle((16, 360, 480, 460), "#80523a")
        d.rectangle((16, 356, 480, 364), GOLD)
    # A darker perspective corridor between display cases gives the doorway
    # depth without cutting into the survey mesh.
    d.rectangle((173, 127, 330, 445), "#302424")
    d.polygon([(173, 127), (330, 127), (296, 194), (207, 194)], "#b68c60")
    for y in (142, 168, 186):
        d.rounded_rectangle((218, y, 287, y + 5), 2, WHITE)
    d.rectangle((207, 194, 296, 326), "#72533c")
    for y in range(211, 327, 19):
        for x in range(210, 290, 11):
            d.rectangle(
                (x, y - 8, x + 7, y + 2),
                rng.choice([GOLD, "#973529", "#d9bd96", "#657164"]),
            )
        d.line((207, y + 3, 296, y + 3), DARK, 3)
    d.polygon([(207, 326), (296, 326), (330, 443), (173, 443)], "#ac9074")
    for y in (337, 356, 386, 426):
        d.line((175, y, 329, y), "#796451", 2)
    if k in ("cafe", "noodles"):
        for x in (29, 349):
            d.rectangle((x, 203, x + 113, 335), "#223032", GOLD, 3)
            for j, t in enumerate(
                ["雲吞麵", "牛腩麵", "魚蛋粉"]
                if k == "noodles"
                else ["ESPRESSO", "MOCHA", "LATTE"]
            ):
                draw_centered(
                    d,
                    x + 56,
                    229 + j * 38,
                    t,
                    "heiti" if k == "noodles" else "en",
                    21 if k == "noodles" else 16,
                    WHITE,
                )
    if k == "nest":
        for x in (23, 350):
            for y in (270, 311, 352, 393):
                for i in range(3):
                    a = x + 40 * i
                    d.rectangle((a, y, a + 37, y + 39), "#1c7150", GOLD, 2)
                    draw_centered(d, a + 19, y + 18, "燕", "songti", 24, GOLD)
    if k in ("herbs", "tonic"):
        for x in (25, 350):
            for y in (333, 384):
                for j in range(3):
                    a = x + 40 * j
                    d.rectangle((a, y, a + 38, y + 44), "#b2763b", WHITE, 2)
                    for i in range(20):
                        xx, yy = a + rng.randint(4, 31), y + rng.randint(4, 33)
                        d.ellipse(
                            (xx, yy, xx + 4, yy + 6),
                            rng.choice([GOLD, "#633720", "#ec9f32", "#c13224"]),
                        )
    if k in ("mart", "books", "noodles", "nest", "tonic"):
        for x, y, txt in [
            (87, rng.randint(222, 314), "新到"),
            (401, rng.randint(222, 314), "推介"),
        ][: rng.randint(1, 2)]:
            draw_rotated_box(
                im,
                x,
                y,
                94,
                50,
                rng.randint(-7, 7),
                "#fee289",
                "#be3222",
                4,
                [(txt, "heiti", 31, "#ac191e")],
            )
    add_glass_sheen(im, 32)
    for x in [14, 169, 252, 335, 474]:
        d.rectangle((x, 123, x + 7, 461), DARK)
        d.line((x + 1, 125, x + 1, 452), "#bac0b6", 2)
    for x in [234, 276]:
        d.rounded_rectangle((x - 4, 281, x + 4, 349), 3, GOLD, DARK)
    d.rectangle((10, 440, 486, 496), "#897664" if k == "cafe" else "#49484a")
    for y in (443, 457, 471, 485):
        d.rectangle((165, y, 336, y + 11), "#716d66")
        d.line((165, y, 336, y), WHITE, 2)


def paint(u):
    k = u["style"]
    bg, ink = "#" + u["board"], "#" + u["letters"]
    im, d = base("#70655a")
    rng = random.Random(u["id"])
    if k in OPEN:
        display(im, d, k, rng)
    elif k == "silver":
        for x in range(0, 496, 12):
            d.rectangle((x, 0, x + 9, 495), "#b8bec2")
            d.line((x, 0, x, 495), "#e6e7df", 3)
    elif k == "poster":
        d.rectangle((0, 0, 495, 495), "#bb9880")
        d.rectangle((28, 75, 468, 388), "#f0e1c7", "#61382b", 6)
        for x, y, scale in [(298, 223, 113), (406, 300, 53)]:
            d.ellipse(
                (x - scale * 0.52, y - scale, x + scale * 0.52, y + scale),
                WHITE,
                "#9c6953",
                6,
            )
            d.ellipse(
                (x - scale * 0.43, y - scale * 0.8, x + scale * 0.43, y + scale * 0.8),
                "#96502a",
                GOLD,
                5,
            )
            for j in range(4):
                d.arc(
                    (
                        x - scale * 0.31,
                        y - scale * 0.6 + j * scale * 0.21,
                        x + scale * 0.31,
                        y + scale * 0.08 + j * scale * 0.21,
                    ),
                    10,
                    170,
                    WHITE,
                    6,
                )
        fit(im, u["zh"], (49, 135, 185, 201), "#5d3429")
        fit(im, u["en"], (49, 219, 183, 237), "#5d3429", "en")
    elif k in ("lobby", "gate", "slats"):
        d.rectangle((27, 20, 469, 496), "#18222a")
        if k == "gate":
            d.ellipse((98, 38, 398, 123), "#805539", "#d4b786", 5)
            fit(im, u["zh"], (131, 58, 366, 102), WHITE, "en")
            for x in range(55, 465, 35):
                d.rectangle((x, 151, x + 11, 398), "#aaa399")
            for y in range(404, 496, 18):
                d.rectangle((32, y, 464, y + 9), "#928373")
        else:
            d.rectangle((48, 139, 448, 469), "#476271" if k == "lobby" else "#aaaba0")
            add_glass_sheen(im, 48)
            for x in (48, 145, 248, 351, 443):
                d.rectangle((x, 130, x + 7, 478), "#22252b")
            for x in (232, 268):
                d.rectangle((x, 291, x + 5, 346), GOLD)
            if k == "slats":
                for x in range(12, 495, 14):
                    d.rectangle((x, 0, x + 6, 142 if 95 < x < 401 else 496), "#95674b")
            else:
                fit(im, u["zh"], (192, 49, 304, 101), WHITE, "en")
    else:
        d.rectangle((18, 19, 477, 474), "#665048" if k == "wood" else "#7e7972")
        step = 14 if k == "vent" else 8
        for y in range(26, 471, step):
            d.rectangle(
                (19, y, 476, y + step // 3), "#35383a" if k == "vent" else "#524e4e"
            )
            d.line((19, y + step // 2, 476, y + step // 2), "#b2aaa1")
        if k in ("vent", "grille"):
            for x in range(20, 481, 18 if k == "grille" else 90):
                d.rectangle((x, 20, x + 5, 475), "#b1a999")
        if k == "wood":
            for x in range(20, 481, 19):
                d.rectangle((x, 111, x + 15, 471), "#634231")
    emit = Image.new("RGB", im.size)
    if k in OPEN or k == "lobby":
        emit.paste(
            ImageEnhance.Brightness(im.convert("RGB"))
            .enhance(0.63 if k in OPEN else 0.28)
            .crop((20, 129, 476, 435)),
            (20, 129),
        )
    if k in OPEN | {"wood", "shutter", "grille"} and u["zh"]:
        d.rectangle((0, 0, 495, 125), bg, DARK, 4)
        d.rectangle((6, 7, 489, 117), outline=ink, width=2)
        left = 30
        if k == "mart":
            im.alpha_composite(
                Image.open(HERE / "clock.png").convert("RGBA").resize((100, 100)),
                (26, 11),
            )
            left = 149
            for j, c in enumerate(("#167457", "#ea932c", "#167457")):
                d.rectangle((4, 108 + j * 5, 491, 112 + j * 5), c)
        fit(
            im,
            u["zh"],
            (left, 15, 465, 78),
            ink,
            "sans" if k in ("hardware", "mart", "nest") else "serif",
            ink != "#127453",
        )
        fit(im, u["en"], (left + 24, 85, 446, 103), ink, "en")
        if k in OPEN:
            emit.paste(
                ImageEnhance.Brightness(im.convert("RGB"))
                .enhance(0.77)
                .crop((4, 4, 492, 118)),
                (4, 4),
            )
        if u.get("piers"):
            for x in (3, 444):
                d.rectangle((x, 127, x + 48, 445), bg)
                for j, t in enumerate(u["zh"]):
                    fit(im, t, (x + 4, 157 + j * 54, x + 43, 200 + j * 54), ink)
    return im.convert("RGB"), emit


def blade(u):
    bg = u["blade"][2]
    ink = "#86261e" if bg[0] == "f" else WHITE
    im, d = base("#" + bg)
    d.rectangle((9, 9, 486, 486), outline=ink, width=8)
    if u["blade"][0] < 1:
        for j, t in enumerate(u["zh"]):
            fit(im, t, (85, 40 + j * 107, 410, 138 + j * 107), ink, shadow=ink == WHITE)
    else:
        fit(im, u["zh"], (33, 73, 463, 292), ink, shadow=ink == WHITE)
        fit(im, u["en"], (48, 350, 448, 413), ink, "en")
    return im.convert("RGB"), ImageEnhance.Brightness(im.convert("RGB")).enhance(0.70)


def accessory(kind):
    im, d = base("#cabda7")
    if kind == "fan":
        d.rectangle((10, 10, 485, 485), "#e8e3d9", DARK, 9)
        d.ellipse((24, 45, 375, 447), "#2c3539")
        for j in range(10, 171, 15):
            d.ellipse((24 + j, 45 + j, 375 - j, 447 - j), outline="#939995", width=5)
        for y in range(42, 448, 21):
            d.line((397, y, 466, y), DARK, 7)
    elif kind == "diamond":
        for x in range(0, 496, 62):
            for y in range(0, 496, 62):
                d.rectangle((x, y, x + 62, y + 62), "#b8c1c7")
                d.polygon(
                    [(x, y), (x + 62, y), (x, y + 62)],
                    "#818e9b" if (x + y) % 124 else "#e1e2dc",
                )
    elif kind == "crate":
        d.rectangle((0, 0, 495, 495), "#b88b5b", "#704932", 12)
        d.rectangle((214, 0, 278, 495), "#e7be7f")
        d.rectangle((22, 94, 184, 284), WHITE)
        fit(im, "乾貨", (31, 140, 171, 219), DARK)
    else:
        d.rectangle((0, 0, 495, 495), "#" + kind)
    return im.convert("RGB"), Image.new("RGB", im.size)


def build():
    sheets = [Image.new("RGB", (4096, 3072), c) for c in ("white", "black")]
    tiles = [paint(u) for u in UNITS] + [blade(u) for u in BLADES]
    tiles.extend(accessory(k) for k in ("fan", "diamond", "crate"))
    assert len(tiles) <= 48
    for i, tile in enumerate(tiles):
        x, y = i % 8 * 512, i // 8 * 512
        for im, patch in zip(sheets, tile):
            im.paste(ImageOps.fit(patch, (512, 512)), (x, y))
            im.paste(patch, (x + 8, y + 8))
    for i, col in enumerate(PALETTE):
        x, y = 3592 + (i % 4) * 124, 2568 + (i // 4) * 124
        sheets[0].paste("#" + col, (x, y, x + 124, y + 124))
    for im, suffix in zip(sheets, ["albedo", "emit"]):
        im.save(OUT / f"bonham_winglok_{suffix}.png")


if __name__ == "__main__":
    build()
