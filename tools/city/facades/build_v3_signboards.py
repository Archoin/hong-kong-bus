#!/usr/bin/env python3
"""High-resolution (128 px/m) dedicated signboard & comical fascia texture builder (v3).

Per docs/ART_STYLE_GUIDE.md:
  NEVER pre-render signage text into the low-res (10 px/m) per-block building atlas.
  Instead, rasterize all verified building signboards & ground-floor fascias into a
  dedicated high-resolution 2048x1024 RGBA texture sheet (`<block>_signs_{albedo,emit}.png`)
  and metadata manifest (`<block>_signs.json`), which `build_facade_relief.py` mounts
  as crisp, non-colliding 2-triangle signboard quads on verified exterior ground-floor panels.
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
SHEET_W, SHEET_H = 2048, 2048
COLS, ROWS = 2, 8  # 16 crisp slots of 1024x256 px each!

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(size: int, style: str = "heiti"):
    key = (style, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    pools = {
        "songti": [("/System/Library/Fonts/Supplemental/Songti.ttc", 2), ("/System/Library/Fonts/STHeiti Medium.ttc", 0)],
        "maru": [("/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc", 1), ("/System/Library/Fonts/STHeiti Medium.ttc", 0)],
        "heiti": [("/System/Library/Fonts/STHeiti Medium.ttc", 0)],
        "en": [("/System/Library/Fonts/Avenir Next Condensed.ttc", 2), ("/System/Library/Fonts/HelveticaNeue.ttc", 1)],
    }
    for p, idx in pools.get(style, pools["heiti"]):
        if Path(p).exists():
            try:
                f = ImageFont.truetype(p, size, index=idx)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    return ImageFont.load_default()


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.strip().lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def build_signboards_for_block(block_name: str) -> Path | None:
    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{block_name}.json").read_text())
    entries = []
    for row in manifest["buildings"]:
        bid = row["id"]
        sp_p = ROOT / "tools/source/city/facades" / f"{bid}.json"
        if not sp_p.exists():
            continue
        sp = json.loads(sp_p.read_text())
        for sb in sp.get("signboards", []):
            entries.append((bid, sb))

    out_dir = ROOT / "assets/city/facades"
    meta_p = out_dir / f"{block_name}_signs.json"
    if not entries:
        if meta_p.exists():
            meta_p.unlink()
        return None

    def _sb_zh(sb: dict) -> str:
        return str(sb.get("zh") or sb.get("title_zh") or "")

    def _sb_en(sb: dict) -> str:
        return str(sb.get("en") or sb.get("title_en") or "")

    # Deduplicate by (zh, en, bg, fg, style)
    unique_designs: list[dict] = []
    design_key_to_slot: dict[tuple, int] = {}
    for _, sb in entries:
        key = (_sb_zh(sb), _sb_en(sb), sb.get("bg", "#8a1e2a"), sb.get("fg", "#ffe596"), sb.get("style", "fascia"))
        if key not in design_key_to_slot and len(unique_designs) < COLS * ROWS:
            design_key_to_slot[key] = len(unique_designs)
            unique_designs.append({
                "zh": key[0], "en": key[1], "bg": key[2], "fg": key[3], "style": key[4],
                "accent": sb.get("accent", "#ffffff"),
            })

    alb = Image.new("RGB", (SHEET_W, SHEET_H), (30, 30, 34))
    emit = Image.new("RGB", (SHEET_W, SHEET_H), (0, 0, 0))
    d_alb = ImageDraw.Draw(alb)
    d_emit = ImageDraw.Draw(emit)

    cell_w = SHEET_W // COLS
    cell_h = SHEET_H // ROWS
    slot_uvs = {}

    for slot, des in enumerate(unique_designs):
        cx = (slot % COLS) * cell_w
        cy = (slot // COLS) * cell_h
        x0, y0, x1, y1 = cx + 6, cy + 6, cx + cell_w - 6, cy + cell_h - 6
        bg = hex_rgb(des["bg"])
        fg = hex_rgb(des["fg"])
        border = tuple(min(255, int(c * 1.25)) for c in fg)

        # Clean architectural signboard backdrop + crisp inner trim frame
        if des["style"] == "pill":
            d_alb.rectangle([cx, cy, cx + cell_w, cy + cell_h], fill=(42, 34, 28))
            d_alb.rounded_rectangle([x0 + 18, y0 + 12, x1 - 18, y1 - 12], radius=84, fill=bg, outline=fg, width=10)
            d_emit.rounded_rectangle([x0 + 18, y0 + 12, x1 - 18, y1 - 12], radius=84, fill=tuple(int(c * 0.65) for c in bg), outline=fg, width=8)
        else:
            d_alb.rectangle([x0, y0, x1, y1], fill=bg)
            d_alb.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], outline=border, width=5)
            d_emit.rectangle([x0 + 4, y0 + 4, x1 - 4, y1 - 4], fill=tuple(int(c * 0.55) for c in bg))

        zh = des["zh"]
        en = des["en"]
        f_zh = get_font(112 if not en else 96, "maru" if des["style"] == "pill" else "heiti")
        f_en = get_font(54, "en")

        if zh and en:
            bz = d_alb.textbbox((0, 0), zh, font=f_zh)
            be = d_alb.textbbox((0, 0), en, font=f_en)
            zw, zh_h = bz[2] - bz[0], bz[3] - bz[1]
            ew, eh_h = be[2] - be[0], be[3] - be[1]
            tot_h = zh_h + eh_h + 18
            y_top = (y0 + y1 - tot_h) // 2
            tx_z = (x0 + x1 - zw) // 2 - bz[0]
            ty_z = y_top - bz[1]
            tx_e = (x0 + x1 - ew) // 2 - be[0]
            ty_e = y_top + zh_h + 18 - be[1]
            d_alb.text((tx_z, ty_z), zh, fill=fg, font=f_zh)
            d_alb.text((tx_e, ty_e), en, fill=fg, font=f_en)
            d_emit.text((tx_z, ty_z), zh, fill=fg, font=f_zh)
            d_emit.text((tx_e, ty_e), en, fill=fg, font=f_en)
        elif zh or en:
            txt = zh or en
            ft = f_zh if zh else f_en
            b = d_alb.textbbox((0, 0), txt, font=ft)
            tw, th = b[2] - b[0], b[3] - b[1]
            tx = (x0 + x1 - tw) // 2 - b[0]
            ty = (y0 + y1 - th) // 2 - b[1]
            d_alb.text((tx, ty), txt, fill=fg, font=ft)
            d_emit.text((tx, ty), txt, fill=fg, font=ft)

        # Normalized Blender UV rect [u0, v0, u1, v1] (v0 = bottom, v1 = top)
        u0 = (x0 + 2) / SHEET_W
        u1 = (x1 - 2) / SHEET_W
        v0 = 1.0 - (y1 - 2) / SHEET_H
        v1 = 1.0 - (y0 + 2) / SHEET_H
        slot_uvs[str(slot)] = [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)]

    alb_p = out_dir / f"{block_name}_signs_albedo.png"
    emit_p = out_dir / f"{block_name}_signs_emit.png"
    alb.save(alb_p)
    emit.save(emit_p)

    placements = []
    for bid, sb in entries:
        key = (_sb_zh(sb), _sb_en(sb), sb.get("bg", "#8a1e2a"), sb.get("fg", "#ffe596"), sb.get("style", "fascia"))
        if key not in design_key_to_slot:
            continue
        sides = sb.get("sides") or ([sb["side"]] if sb.get("side") else ["N", "S"])
        z_bot = float(sb.get("z_bottom", sb.get("z0", 3.3)))
        h_m = float(sb.get("height_m", (float(sb["z1"]) - float(sb["z0"])) if ("z0" in sb and "z1" in sb) else 1.15))
        placements.append({
            "bid": bid,
            "slot": str(design_key_to_slot[key]),
            "sides": sides,
            "z_bottom": z_bot,
            "height_m": h_m,
            "width_m": float(sb.get("width_m", 5.2)),
            "offset_m": float(sb.get("offset_m", 0.22)),
        })

    meta = {
        "albedo": str(alb_p.relative_to(ROOT)),
        "emit": str(emit_p.relative_to(ROOT)),
        "slot_uvs": slot_uvs,
        "placements": placements,
    }
    meta_p.write_text(json.dumps(meta, indent=2) + "\n")
    print(f"[v3 signs] {block_name}: {len(unique_designs)} crisp 1024x256 signs, {len(placements)} placements -> {meta_p.relative_to(ROOT)}")
    return meta_p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("block")
    args = ap.parse_args()
    build_signboards_for_block(args.block)


if __name__ == "__main__":
    main()
