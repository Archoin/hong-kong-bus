#!/usr/bin/env python3
"""Scaffold and validate Street View feature annotations (shopfronts, signs, ad panels, kerbs).

Reads tools/source/city/streetview_db/<block>/manifest.json and creates/validates
tools/source/city/streetview_db/<block>/annotations.json so agents can record:
  - observed shopfront locations, estimated widths/heights, and shop_kind mappings
  - observed horizontal/projecting signboards (mapped to fictional BRAND_ALTERNATIVES names!)
  - observed billboard / ad panel locations (mapped to hk_ads_placeholder_albedo.png)
  - sidewalk width, paving type, kerb/railing/retaining-wall notes

Usage:
  python3 tools/city/facades/streetview_annotations.py scaffold block_-1_1
  python3 tools/city/facades/streetview_annotations.py validate block_-1_1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DB_ROOT = ROOT / "tools/source/city/streetview_db"

VALID_TYPES = {"shopfront", "signboard", "blade_sign", "ad_panel", "lobby", "retaining_wall", "sidewalk", "railing"}


def cmd_scaffold(block_name: str) -> int:
    bdir = DB_ROOT / block_name
    manifest_p = bdir / "manifest.json"
    out_p = bdir / "annotations.json"
    if not manifest_p.exists():
        raise SystemExit(f"Missing {manifest_p}. Run build_block_streetview_db.py first.")
    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    if out_p.exists():
        print(f"EXISTS {out_p.relative_to(ROOT)} (not overwriting)")
        return 0

    tpl = {
        "block": block_name,
        "schema_version": 1,
        "note": "Record observed real HK features ONLY as measurements/locations. Always map commercial brands to docs/BRAND_ALTERNATIVES.md and ad panels to kind='placeholder' (hk_ads_placeholder_albedo.png).",
        "source_manifest": str(manifest_p.relative_to(ROOT)),
        "total_images": len(manifest.get("images", [])),
        "observations": [],
        "example_observation": {
            "image_id": manifest["images"][0]["image_id"] if manifest.get("images") else "<pano>_h000",
            "bid": "B336211614702063C0",
            "side": "N",
            "feature_type": "shopfront",
            "est_width_m": 4.2,
            "est_height_m": 3.4,
            "est_z0_m": 0.2,
            "replacement": {
                "shop_kind": "convenience",
                "brand_ref": "docs/BRAND_ALTERNATIVES.md",
                "ad_kind": "placeholder",
            },
            "street_interface": {
                "sidewalk_width_m": 2.8,
                "paving": "grey_stone_slab",
                "kerb_railing": False,
                "slope_mode": "flush_plinth",
            },
            "notes": "Recessed louvered glazing behind low matte beige mosaic-tile plinth.",
        },
    }
    out_p.write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"SCAFFOLDED {out_p.relative_to(ROOT)}")
    return 0


def cmd_validate(block_name: str) -> int:
    bdir = DB_ROOT / block_name
    ann_p = bdir / "annotations.json"
    if not ann_p.exists():
        raise SystemExit(f"Missing {ann_p}.")
    data = json.loads(ann_p.read_text(encoding="utf-8"))
    obs = data.get("observations", [])
    errors = []
    for i, item in enumerate(obs):
        ft = item.get("feature_type")
        if ft not in VALID_TYPES:
            errors.append(f"observations[{i}]: invalid feature_type={ft!r} (valid: {sorted(VALID_TYPES)})")
        if not item.get("image_id"):
            errors.append(f"observations[{i}]: missing image_id")
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1
    print(f"PASS: {block_name} annotations valid ({len(obs)} observations)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scaffold", "validate"):
        p = sub.add_parser(name)
        p.add_argument("block", help="Block name, e.g. block_-1_1")
    args = ap.parse_args()
    return cmd_scaffold(args.block) if args.cmd == "scaffold" else cmd_validate(args.block)


if __name__ == "__main__":
    raise SystemExit(main())
