#!/usr/bin/env python3
"""Compose side-by-side comparison boards: LandsD Photo Reference | Clean Day | Clean Night."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]


def load_font(size: int):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    args = parser.parse_args()

    review_dir = ROOT / "captures/facade_review" / args.block
    cameras = json.loads((review_dir / "cameras.json").read_text())
    font_lg = load_font(22)
    font_md = load_font(18)

    tw, th = 640, 360
    header = 34
    for cname, spec in cameras.items():
        ref_im = Image.open(review_dir / f"ref_view_{cname}.png").convert("RGB").resize((tw, th), Image.LANCZOS)
        day_im = Image.open(review_dir / f"clean_day_{cname}.png").convert("RGB").resize((tw, th), Image.LANCZOS)
        ngt_im = Image.open(review_dir / f"clean_night_{cname}.png").convert("RGB").resize((tw, th), Image.LANCZOS)

        board = Image.new("RGB", (tw * 3 + 16, th + header + 38), (18, 20, 26))
        draw = ImageDraw.Draw(board)
        draw.text((12, 8), f"{args.block} — {spec['label']}", fill=(248, 250, 255), font=font_lg)

        labels = [
            (4, "LandsD Photo Reference (raw GLTF)"),
            (tw + 8, "Clean Re-Textured (Day)"),
            (tw * 2 + 12, "Clean Re-Textured (Night)"),
        ]
        for x, lbl in labels:
            draw.rectangle([x, 38, x + tw, 38 + header], fill=(30, 34, 44))
            draw.text((x + 10, 46), lbl, fill=(220, 232, 248), font=font_md)
        board.paste(ref_im, (4, 38 + header))
        board.paste(day_im, (tw + 8, 38 + header))
        board.paste(ngt_im, (tw * 2 + 12, 38 + header))

        out_path = review_dir / f"compare_{cname}.png"
        board.save(out_path)
        print("WROTE", out_path.relative_to(ROOT))


if __name__ == "__main__":
    main()
