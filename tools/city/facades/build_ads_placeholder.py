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
    # 2048x1024 multi-aspect sheet so landscape, wide-banner, and tall-portrait
    # HK billboards all render razor-sharp with zero text stretching:
    #   - landscape (0..1024, 0..512):      standard 2:1 podium billboard
    #   - wide      (0..1024, 512..1024):   wide 3:1 fascia/podium banner
    #   - portrait  (1024..2048, 0..1024):  tall 1:2 vertical tower-side billboard
    W, H = 2048, 1024
    alb = Image.new("RGB", (W, H), (54, 58, 64))
    emit = Image.new("RGB", (W, H), (0, 0, 0))
    da = ImageDraw.Draw(alb)
    de = ImageDraw.Draw(emit)

    def _paint_board(x0: int, y0: int, bw: int, bh: int, mode: str = "landscape"):
        x1, y1 = x0 + bw - 1, y0 + bh - 1
        pad = 18
        da.rectangle([x0, y0, x1, y1], fill=(54, 58, 64))
        da.rectangle([x0 + pad, y0 + pad, x1 - pad, y1 - pad], fill=(234, 232, 226), outline=(140, 144, 150), width=4)
        da.rectangle([x0 + pad + 14, y0 + pad + 14, x1 - pad - 14, y1 - pad - 14], outline=(188, 186, 180), width=2)

        de.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
        de.rectangle([x0 + pad, y0 + pad, x1 - pad, y1 - pad], fill=(38, 38, 42))

        cx = x0 + bw // 2
        cy = y0 + bh // 2
        if mode == "landscape":
            f_en = _load_font(76, cjk=False)
            f_zh = _load_font(48, cjk=True)
            en_txt = "Ads to be added"
            zh_txt = "廣告位招租"
            for draw, col_en, col_zh in [
                (da, (58, 64, 72), (112, 118, 126)),
                (de, (112, 116, 124), (88, 92, 100)),
            ]:
                bb_en = draw.textbbox((0, 0), en_txt, font=f_en)
                ew, eh = bb_en[2] - bb_en[0], bb_en[3] - bb_en[1]
                draw.text((cx - ew // 2 - bb_en[0], cy - eh - 10 - bb_en[1]), en_txt, fill=col_en, font=f_en)
                bb_zh = draw.textbbox((0, 0), zh_txt, font=f_zh)
                zw, zh = bb_zh[2] - bb_zh[0], bb_zh[3] - bb_zh[1]
                draw.text((cx - zw // 2 - bb_zh[0], cy + 20 - bb_zh[1]), zh_txt, fill=col_zh, font=f_zh)
        elif mode == "wide":
            # Render onto a 2048x512 (4:1) canvas and squeeze horizontally to 1024x512
            # so ultra-wide 4:1..5:1 podium billboard boxes display 1:1 crisp text!
            for target, bg_c, col_en, col_zh in [
                (alb, (234, 232, 226), (58, 64, 72), (112, 118, 126)),
                (emit, (38, 38, 42), (112, 116, 124), (88, 92, 100)),
            ]:
                tmp = Image.new("RGB", (bw * 2, bh), bg_c)
                td = ImageDraw.Draw(tmp)
                f_en = _load_font(96, cjk=False)
                f_zh = _load_font(64, cjk=True)
                en_txt = "Ads to be added"
                zh_txt = "廣告位招租"
                bb_en = td.textbbox((0, 0), en_txt, font=f_en)
                ew, eh = bb_en[2] - bb_en[0], bb_en[3] - bb_en[1]
                td.text((bw - ew // 2 - bb_en[0], bh // 2 - eh - 12 - bb_en[1]), en_txt, fill=col_en, font=f_en)
                bb_zh = td.textbbox((0, 0), zh_txt, font=f_zh)
                zw, zh = bb_zh[2] - bb_zh[0], bb_zh[3] - bb_zh[1]
                td.text((bw - zw // 2 - bb_zh[0], bh // 2 + 22 - bb_zh[1]), zh_txt, fill=col_zh, font=f_zh)
                sq = tmp.resize((bw - 2 * (pad + 18), bh - 2 * (pad + 18)), Image.Resampling.LANCZOS)
                target.paste(sq, (x0 + pad + 18, y0 + pad + 18))
        else:
            f_zh = _load_font(96, cjk=True)
            f_en = _load_font(54, cjk=False)
            chars = list("廣告位招租")
            en_lines = ["Ads to be", "added"]
            for draw, col_en, col_zh in [
                (da, (58, 64, 72), (104, 110, 118)),
                (de, (112, 116, 124), (92, 96, 104)),
            ]:
                y_cur = y0 + 120
                for ch in chars:
                    bb = draw.textbbox((0, 0), ch, font=f_zh)
                    cw, ch_h = bb[2] - bb[0], bb[3] - bb[1]
                    draw.text((cx - cw // 2 - bb[0], y_cur - bb[1]), ch, fill=col_zh, font=f_zh)
                    y_cur += ch_h + 24
                y_cur += 36
                for line in en_lines:
                    bb = draw.textbbox((0, 0), line, font=f_en)
                    lw, lh = bb[2] - bb[0], bb[3] - bb[1]
                    draw.text((cx - lw // 2 - bb[0], y_cur - bb[1]), line, fill=col_en, font=f_en)
                    y_cur += lh + 18

    _paint_board(0, 0, 1024, 512, mode="landscape")
    _paint_board(0, 512, 1024, 512, mode="wide")
    _paint_board(1024, 0, 1024, 1024, mode="portrait")

    alb_p = OUT_DIR / "hk_ads_placeholder_albedo.png"
    emit_p = OUT_DIR / "hk_ads_placeholder_emit.png"
    alb.save(alb_p)
    emit.save(emit_p)
    print(f"[ads placeholder] wrote {alb_p.relative_to(ROOT)} and {emit_p.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
