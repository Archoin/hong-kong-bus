#!/usr/bin/env python3
"""Compose labeled 4-side elevation contact sheets with 5m height rulers from Blender renders."""
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]


def load_font(size: int):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNSMono.ttf", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_ruler(img: Image.Image, vmeta: dict, building_h: float, label: str, font_sm, font_md):
    draw = ImageDraw.Draw(img)
    W, H = img.size
    ortho_h = vmeta["ortho_h_m"]
    z_center = vmeta["z_center_m"]
    z_bottom = z_center - ortho_h * 0.5
    px_per_m = H / ortho_h

    # Header bar
    draw.rectangle([0, 0, W, 28], fill=(24, 28, 36))
    draw.text((10, 6), f"Facing {label}  (width {vmeta['span_x_m']:.1f}m)", fill=(240, 244, 250), font=font_md)

    # Metric height ticks every 5m from 0 to building_h
    step = 5 if building_h <= 80 else 10
    z = 0
    while z <= building_h + 0.5:
        y = int(round(H - (z - z_bottom) * px_per_m))
        if 30 <= y < H - 4:
            draw.line([(0, y), (18, y)], fill=(220, 40, 40), width=2)
            draw.line([(W - 14, y), (W, y)], fill=(220, 40, 40), width=1)
            draw.rectangle([20, y - 8, 56, y + 6], fill=(24, 28, 36))
            draw.text((22, y - 7), f"{z}m", fill=(255, 220, 120), font=font_sm)
        z += step
    return img


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    args = parser.parse_args()

    out_dir = ROOT / "captures/facade_review" / args.block
    meta = json.loads((out_dir / "elev_meta.json").read_text())
    font_sm = load_font(12)
    font_md = load_font(16)
    font_lg = load_font(20)

    # Also build a single overview grid of all buildings (South + North frontages)
    sheets = []
    for bid, info in sorted(meta.items()):
        panels = []
        for tag, title in [("S", "SOUTH (Des Voeux side)"), ("N", "NORTH (Connaught side)"), ("W", "WEST (Morrison side)"), ("E", "EAST (Cleverly side)")]:
            v = info["views"][tag]
            im = Image.open(ROOT / v["file"]).convert("RGB")
            draw_ruler(im, v, info["height_z"], title, font_sm, font_md)
            panels.append(im)
        pw, ph = panels[0].size
        banner = 40
        canvas = Image.new("RGB", (pw * 2 + 12, ph * 2 + banner + 12), (20, 22, 28))
        draw = ImageDraw.Draw(canvas)
        title_txt = (
            f"{bid}  |  {info['width_x']}m x {info['depth_y']}m x {info['height_z']}m  |  "
            f"ground={info['manifest_ground']}m, m13={info['landsd_m13']}m  |  {info['tris']} tris"
        )
        draw.text((12, 10), title_txt, fill=(250, 250, 255), font=font_lg)
        canvas.paste(panels[0], (4, banner + 4))
        canvas.paste(panels[1], (pw + 8, banner + 4))
        canvas.paste(panels[2], (4, banner + ph + 8))
        canvas.paste(panels[3], (pw + 8, banner + ph + 8))
        out_path = out_dir / f"ref_sheet_{bid}.png"
        canvas.save(out_path)
        sheets.append(out_path)
        print("WROTE", out_path.relative_to(ROOT))


if __name__ == "__main__":
    main()
