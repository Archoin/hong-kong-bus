#!/usr/bin/env python3
"""Prepare Layer 2 & Layer 3 textures and pre-clipped construction site geometry using .venv-city Python.

Generates:
  assets/city/facades/hk_blade_signs_albedo.png
  assets/city/facades/hk_blade_signs_emit.png
  assets/city/facades/hk_bamboo_net_albedo.png
  assets/city/facades/hk_bamboo_net_normal.png
  assets/city/facades/<block>_construction.json
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[3]

BLADE_SIGNS = [
    ("永盛找換", "EXCHANGE", "#9b2622", "#f9e39b"),
    ("大押", "PAWN", "#1e3a58", "#f7d87c"),
    ("參茸海味", "SEAFOOD", "#8e2c26", "#fff2d6"),
    ("大酒樓", "RESTAURANT", "#a82d26", "#ffe896"),
    ("中醫藥房", "HERBS", "#1d5243", "#f6eccb"),
    ("金行珠寶", "JEWELLERY", "#9a2a2a", "#f8dc7e"),
    ("賓館", "HOTEL", "#234a6b", "#eef6ff"),
    ("牙科診所", "DENTAL", "#2a5d6e", "#ffffff"),
]


def _get_font(size: int):
    for p in ("/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_blade_sign_atlas(out_dir: Path):
    cols = len(BLADE_SIGNS)
    cw, ch = 128, 384
    alb = Image.new("RGB", (cols * cw, ch), (20, 20, 24))
    emt = Image.new("RGB", (cols * cw, ch), (0, 0, 0))
    da = ImageDraw.Draw(alb)
    de = ImageDraw.Draw(emt)

    f_zh = _get_font(56)
    f_en = _get_font(16)
    for i, (zh, en, bg_hex, fg_hex) in enumerate(BLADE_SIGNS):
        bg = tuple(int(bg_hex.lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
        fg = tuple(int(fg_hex.lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
        x0 = i * cw
        da.rectangle([x0 + 4, 4, x0 + cw - 5, ch - 5], fill=bg, outline=fg, width=4)
        de.rectangle([x0 + 6, 6, x0 + cw - 7, ch - 7], fill=tuple(int(c * 0.55) for c in bg))
        y = 26
        step = min(72, (ch - 82) // max(1, len(zh)))
        for ch_char in zh:
            bb = da.textbbox((0, 0), ch_char, font=f_zh)
            tw = bb[2] - bb[0]
            tx = x0 + (cw - tw) // 2
            da.text((tx, y), ch_char, fill=fg, font=f_zh)
            de.text((tx, y), ch_char, fill=fg, font=f_zh)
            y += step
        bb2 = da.textbbox((0, 0), en, font=f_en)
        tw2 = bb2[2] - bb2[0]
        da.text((x0 + (cw - tw2) // 2, ch - 34), en, fill=fg, font=f_en)
        de.text((x0 + (cw - tw2) // 2, ch - 34), en, fill=fg, font=f_en)

    alb.save(out_dir / "hk_blade_signs_albedo.png", optimize=True)
    emt.save(out_dir / "hk_blade_signs_emit.png", optimize=True)


def build_scaffolding_textures(out_dir: Path):
    W = H = 512
    im = Image.new("RGB", (W, H), (36, 122, 100))  # iconic HK emerald-teal safety netting
    hm = Image.new("L", (W, H), 120)
    da = ImageDraw.Draw(im)
    dh = ImageDraw.Draw(hm)

    # Subtle internal concrete floor slabs behind netting (every ~3.0m -> 2 per 6m tile)
    for y in range(0, H, 256):
        da.rectangle([0, y, W - 1, y + 28], fill=(24, 86, 72))
        da.rectangle([0, y + 28, W - 1, y + 36], fill=(48, 138, 114))
        dh.rectangle([0, y, W - 1, y + 28], fill=98)

    # Fine netting weave texture
    for x in range(0, W, 8):
        da.line([(x, 0), (x, H)], fill=(30, 108, 90), width=1)
    for y in range(0, H, 8):
        da.line([(0, y), (W, y)], fill=(32, 112, 94), width=1)

    # Crisp bamboo poles (vertical standards & horizontal ledgers + diagonal bracing)
    bamboo = (164, 142, 98)
    bamboo_dark = (120, 102, 70)
    for x in range(32, W, 102):
        da.rectangle([x - 2, 0, x + 2, H - 1], fill=bamboo)
        da.line([(x + 2, 0), (x + 2, H)], fill=bamboo_dark, width=1)
        dh.rectangle([x - 2, 0, x + 2, H - 1], fill=215)
    for y in range(48, H, 128):
        da.rectangle([0, y - 2, W - 1, y + 2], fill=bamboo)
        da.line([(0, y + 2), (W, y + 2)], fill=bamboo_dark, width=1)
        dh.rectangle([0, y - 2, W - 1, y + 2], fill=225)
    da.line([(0, 0), (W, H)], fill=(138, 122, 88), width=3)
    dh.line([(0, 0), (W, H)], fill=185, width=3)

    im.save(out_dir / "hk_bamboo_net_albedo.png", optimize=True)

    h = np.asarray(hm, dtype=np.float32) / 255.0
    hp = np.pad(h, 1, mode="wrap")
    gx = ((hp[:-2, 2:] + 2 * hp[1:-1, 2:] + hp[2:, 2:]) - (hp[:-2, :-2] + 2 * hp[1:-1, :-2] + hp[2:, :-2])) * 0.75
    gy = ((hp[2:, :-2] + 2 * hp[2:, 1:-1] + hp[2:, 2:]) - (hp[:-2, :-2] + 2 * hp[:-2, 1:-1] + hp[:-2, 2:])) * 0.75
    nx, ny, nz = -gx, gy, np.ones_like(gx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8), mode="RGB").save(out_dir / "hk_bamboo_net_normal.png", optimize=True)


def extract_missing_sites(block_name: str, out_dir: Path):
    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{block_name}.json").read_text())
    district = json.loads((ROOT / "assets/map_data/district.json").read_text())
    cx, cy, cz = manifest["center"]

    existing_polys = [shape(b["footprint_geometry"]).buffer(0) for b in manifest["buildings"]]
    block_union = unary_union(existing_polys)
    minx, miny, maxx, maxy = block_union.bounds
    search_box = box(minx + 4, miny + 4, maxx - 4, maxy - 4)
    roads = shape(district["carriageway"]).buffer(0.45) if "carriageway" in district else None
    avg_ground = sum(float(b["ground"]) for b in manifest["buildings"]) / max(1, len(manifest["buildings"]))
    base_z = avg_ground - cy

    sites = []
    for ob in district.get("buildings", []):
        pts = ob.get("points", [])
        if len(pts) < 3:
            continue
        op = Polygon([(p[0], p[-1]) for p in pts]).buffer(0)
        if op.area < 150.0 or not op.centroid.within(search_box):
            continue
        ov = op.intersection(block_union).area / op.area
        if ov >= 0.15:
            continue

        site = op.difference(block_union.buffer(0.30))
        if roads is not None:
            site = site.difference(roads)
        if site.is_empty:
            continue
        if site.geom_type == "MultiPolygon":
            site = max(site.geoms, key=lambda g: g.area)
        if site.area < 120.0:
            continue
        site = site.simplify(0.25, preserve_topology=True)

        canopy = site.buffer(0.85, join_style=2)
        if roads is not None:
            canopy = canopy.difference(roads)
        if canopy.geom_type == "MultiPolygon":
            canopy = max(canopy.geoms, key=lambda g: g.area)

        tower = site.buffer(-0.25, join_style=2)
        if tower.is_empty:
            tower = site
        if tower.geom_type == "MultiPolygon":
            tower = max(tower.geoms, key=lambda g: g.area)

        rc = tower.representative_point()
        sites.append({
            "osm_id": str(ob.get("osm_id", "site")),
            "name": ob.get("name", ""),
            "area_m2": round(site.area, 1),
            "height_m": round(max(24.0, min(68.0, float(ob.get("height", 44.0)))), 1),
            "base_z": round(base_z, 3),
            "hoarding_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in site.exterior.coords],
            "canopy_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in canopy.exterior.coords],
            "tower_ring": [[round(x - cx, 3), round(-z + cz, 3)] for x, z in tower.exterior.coords],
            "crane_xy": [round(rc.x - cx, 3), round(-rc.y + cz, 3)],
        })

    out_path = out_dir / f"{block_name}_construction.json"
    out_path.write_text(json.dumps({"block": block_name, "sites": sites}, indent=2) + "\n")
    print(f"EXTRAS_READY {block_name}: {len(sites)} construction site(s) -> {out_path.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("block")
    args = parser.parse_args()
    out_dir = ROOT / "assets/city/facades"
    out_dir.mkdir(parents=True, exist_ok=True)
    build_blade_sign_atlas(out_dir)
    build_scaffolding_textures(out_dir)
    extract_missing_sites(args.block, out_dir)


if __name__ == "__main__":
    main()
