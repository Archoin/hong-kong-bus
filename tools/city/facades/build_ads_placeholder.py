"""Generate a crisp high-resolution (1024x512) 'Ads to be added' placeholder
texture pair (albedo + subtle night emit) for surveyed HK billboard/ad panels.

Follows docs/ART_STYLE_GUIDE.md: never bake text into the low-res 10 px/m
building atlas; mount crisp dedicated quads onto detected ad_panel faces instead.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "assets/city/facades"


def _load_font(size: int, cjk: bool = False):
    candidates = (
        [
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
        ]
        if cjk
        else [
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
    )
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    w, h = 1024, 512
    alb = Image.new("RGB", (w, h), (226, 224, 218))
    emit = Image.new("RGB", (w, h), (36, 36, 38))
    da = ImageDraw.Draw(alb)
    de = ImageDraw.Draw(emit)

    # Clean architectural billboard steel frame + inner matte board
    da.rectangle([0, 0, w - 1, h - 1], fill=(54, 58, 64))
    da.rectangle([18, 18, w - 19, h - 19], fill=(232, 230, 224), outline=(140, 144, 150), width=4)
    da.rectangle([34, 34, w - 35, h - 35], outline=(186, 184, 178), width=2)

    de.rectangle([0, 0, w - 1, h - 1], fill=(0, 0, 0))
    de.rectangle([18, 18, w - 19, h - 19], fill=(42, 42, 44))

    f_en = _load_font(76, cjk=False)
    f_zh = _load_font(48, cjk=True)
    en_txt = "Ads to be added"
    zh_txt = "廣告位招租"

    for draw, col_en, col_zh in [
        (da, (58, 64, 72), (112, 118, 126)),
        (de, (120, 124, 132), (96, 100, 108)),
    ]:
        bb_en = draw.textbbox((0, 0), en_txt, font=f_en)
        ew, eh = bb_en[2] - bb_en[0], bb_en[3] - bb_en[1]
        draw.text(((w - ew) // 2, h // 2 - eh - 8), en_txt, fill=col_en, font=f_en)

        bb_zh = draw.textbbox((0, 0), zh_txt, font=f_zh)
        zw, zh = bb_zh[2] - bb_zh[0], bb_zh[3] - bb_zh[1]
        draw.text(((w - zw) // 2, h // 2 + 22), zh_txt, fill=col_zh, font=f_zh)

    alb_p = OUT_DIR / "hk_ads_placeholder_albedo.png"
    emit_p = OUT_DIR / "hk_ads_placeholder_emit.png"
    alb.save(alb_p)
    emit.save(emit_p)
    print(f"[ads placeholder] wrote {alb_p.relative_to(ROOT)} and {emit_p.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
