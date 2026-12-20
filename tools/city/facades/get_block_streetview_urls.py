#!/usr/bin/env python3
"""Compute exact WGS84 coordinates and Google Street View panorama URLs for a city block.

Reads the project geo origin (from tools/city/underpass.py: ORIGIN = (114.1515, 22.2858))
and a block JSON file (tools/source/city/blocks/<block>.json), then prints:
  - Block center lat/lon
  - N / S / E / W street-edge viewpoints looking inward toward the block
  - Optional per-building viewpoints for the largest/featured buildings

Usage:
  python3 tools/city/facades/get_block_streetview_urls.py block_-1_1
  python3 tools/city/facades/get_block_streetview_urls.py block_-1_1 --edge-offset 45 --json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# Must match tools/city/underpass.py: ORIGIN = (lon0, lat0)
ORIGIN_LON = 114.1515
ORIGIN_LAT = 22.2858
M_PER_DEG_LAT = 111320.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(ORIGIN_LAT))


def xz_to_latlon(x: float, z: float) -> tuple[float, float]:
    """Convert Godot world (x, z) meters to WGS84 (lat, lon). (+z is South)."""
    lat = ORIGIN_LAT - z / M_PER_DEG_LAT
    lon = ORIGIN_LON + x / M_PER_DEG_LON
    return lat, lon


def streetview_url(lat: float, lon: float, heading: float, pitch: float = 0.0) -> str:
    return (
        f"https://www.google.com/maps/@?api=1&map_action=pano"
        f"&viewpoint={lat:.6f},{lon:.6f}&heading={heading:.0f}&pitch={pitch:.0f}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--edge-offset", type=float, default=45.0, help="Meters from block center to street edge (default: 45)")
    ap.add_argument("--top-buildings", type=int, default=4, help="Include N largest buildings by height/footprint proxy")
    ap.add_argument("--json", action="store_true", help="Output structured JSON")
    args = ap.parse_args()

    blk_path = ROOT / "tools" / "source" / "city" / "blocks" / f"{args.block}.json"
    if not blk_path.exists():
        raise SystemExit(f"Block file not found: {blk_path}")

    data = json.loads(blk_path.read_text(encoding="utf-8"))
    cx, _cy, cz = data["center"]
    c_lat, c_lon = xz_to_latlon(cx, cz)
    off = args.edge_offset

    viewpoints = [
        {"label": "north_edge_looking_south", "x": cx, "z": cz - off, "heading": 180},
        {"label": "south_edge_looking_north", "x": cx, "z": cz + off, "heading": 0},
        {"label": "west_edge_looking_east", "x": cx - off, "z": cz, "heading": 90},
        {"label": "east_edge_looking_west", "x": cx + off, "z": cz, "heading": 270},
    ]
    for vp in viewpoints:
        lat, lon = xz_to_latlon(vp["x"], vp["z"])
        vp["lat"] = round(lat, 6)
        vp["lon"] = round(lon, 6)
        vp["url"] = streetview_url(lat, lon, vp["heading"])

    buildings = sorted(
        data.get("buildings", []),
        key=lambda b: float(b.get("height", 0.0)),
        reverse=True,
    )[: max(0, args.top_buildings)]
    b_rows = []
    for b in buildings:
        bx, bz = float(b["x"]), float(b["z"])
        lat, lon = xz_to_latlon(bx, bz)
        heading = (math.degrees(math.atan2(cx - bx, -(cz - bz))) + 360.0) % 360.0
        b_rows.append({
            "id": b["id"],
            "height_m": round(float(b.get("height", 0.0)), 1),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "heading": round(heading, 0),
            "url": streetview_url(lat, lon, heading),
        })

    out = {
        "block": args.block,
        "origin_latlon": [ORIGIN_LAT, ORIGIN_LON],
        "center_xz": [cx, cz],
        "center_latlon": [round(c_lat, 6), round(c_lon, 6)],
        "street_edges": viewpoints,
        "top_buildings": b_rows,
    }

    if args.json:
        print(json.dumps(out, indent=2))
        return 0

    print(f"# {args.block} — center ({cx:.1f}, {cz:.1f}) -> {c_lat:.6f}, {c_lon:.6f}")
    print("\n## Street-edge Street View URLs")
    for vp in viewpoints:
        print(f"- {vp['label']}: {vp['lat']:.6f}, {vp['lon']:.6f} (heading {vp['heading']}°)")
        print(f"  {vp['url']}")
    if b_rows:
        print("\n## Top buildings")
        for b in b_rows:
            print(f"- {b['id']} ({b['height_m']} m): {b['lat']:.6f}, {b['lon']:.6f}")
            print(f"  {b['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
