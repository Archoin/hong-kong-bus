import math
from PIL import Image, ImageDraw, ImageFont

FONT_CACHE = {}


def get_font(style: str, size: int):
    key = (style, size)
    if key not in FONT_CACHE:
        path, idx = {
            "heiti": ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
            "songti": ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),
            "maru": ("/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc", 0),
            "en": ("/System/Library/Fonts/Helvetica.ttc", 1),
        }.get(style, ("/System/Library/Fonts/STHeiti Medium.ttc", 0))
        try:
            FONT_CACHE[key] = ImageFont.truetype(path, max(8, int(size)), index=idx)
        except Exception:
            FONT_CACHE[key] = ImageFont.truetype(
                "/System/Library/Fonts/STHeiti Medium.ttc", max(8, int(size)), index=0
            )
    return FONT_CACHE[key]


def draw_centered(
    draw: ImageDraw.ImageDraw,
    cx,
    cy,
    text,
    style,
    size,
    fill,
    stroke_fill=None,
    stroke_width=0,
):
    f = get_font(style, size)
    l, t, r, b = draw.textbbox((0, 0), text, font=f, stroke_width=stroke_width)
    w, h = r - l, b - t
    draw.text(
        (cx - w / 2 - l, cy - h / 2 - t),
        text,
        fill=fill,
        font=f,
        stroke_fill=stroke_fill,
        stroke_width=stroke_width,
    )


def draw_rotated_box(base: Image.Image, cx, cy, w, h, angle, bg, outline, ow, lines):
    pad = 40
    tmp = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.rounded_rectangle(
        [pad, pad, pad + w, pad + h], radius=8, fill=bg, outline=outline, width=ow
    )
    n = len(lines)
    for idx, (txt, style, sz, col) in enumerate(lines):
        ly = pad + h * (idx + 0.5) / n
        draw_centered(d, pad + w / 2, ly, txt, style, sz, col)
    rot = tmp.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))


def draw_starburst(
    base: Image.Image, cx, cy, r_out, r_in, spikes, fill, outline, lines
):
    sz = int(r_out * 2 + 40)
    tmp = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    pts = []
    for k in range(spikes * 2):
        ang = k * math.pi / spikes
        rad = r_out if k % 2 == 0 else r_in
        pts.append((sz / 2 + math.cos(ang) * rad, sz / 2 + math.sin(ang) * rad))
    d.polygon(pts, fill=fill, outline=outline)
    # Thick outline pass
    for k in range(len(pts)):
        d.line([pts[k], pts[(k + 1) % len(pts)]], fill=outline, width=6)
    n = len(lines)
    for idx, (txt, style, fsz, col) in enumerate(lines):
        ly = sz / 2 + (idx - (n - 1) / 2) * (fsz * 1.15)
        draw_centered(d, sz / 2, ly, txt, style, fsz, col)
    base.alpha_composite(tmp, (int(cx - sz / 2), int(cy - sz / 2)))


def add_glass_sheen(im: Image.Image, alpha=38):
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    W, H = im.size
    d.polygon(
        [(0, 0), (int(W * 0.28), 0), (int(W * 0.08), H), (0, H)],
        fill=(230, 245, 255, alpha),
    )
    d.polygon(
        [
            (int(W * 0.34), 0),
            (int(W * 0.41), 0),
            (int(W * 0.21), H),
            (int(W * 0.14), H),
        ],
        fill=(230, 245, 255, int(alpha * 0.65)),
    )
    im.alpha_composite(ov)


def draw_shop_frame(im: Image.Image, frame_col, door_x=0.5, show_mullions=True):
    d = ImageDraw.Draw(im)
    W, H = im.size
    bw = 26
    d.rectangle([0, 0, W, bw], fill=frame_col)
    d.rectangle([0, H - bw, W, H], fill=frame_col)
    d.rectangle([0, 0, bw, H], fill=frame_col)
    d.rectangle([W - bw, 0, W, H], fill=frame_col)
    if show_mullions:
        for mx in [int(W * 0.33), int(W * 0.67)]:
            d.rectangle([mx - 10, 0, mx + 10, H], fill=frame_col)
        # Kickplate
        d.rectangle([0, int(H * 0.86), W, H], fill=frame_col)
        # Door handle pair in center bay
        cx = int(W * door_x)
        d.rectangle([cx - 3, int(H * 0.06), cx + 3, H], fill=(22, 26, 34, 255))
        d.rounded_rectangle(
            [cx - 26, int(H * 0.44), cx - 12, int(H * 0.64)],
            radius=5,
            fill=(215, 222, 228, 255),
            outline=(40, 46, 54, 255),
            width=2,
        )
        d.rounded_rectangle(
            [cx + 12, int(H * 0.44), cx + 26, int(H * 0.64)],
            radius=5,
            fill=(215, 222, 228, 255),
            outline=(40, 46, 54, 255),
            width=2,
        )
