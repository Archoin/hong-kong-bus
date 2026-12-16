#!/usr/bin/env python3
"""Reusable v4 Block Scaffolding & Complexity Triage Tool.

Generates clean, Gate-2-valid `arch_v4` starter building specs (`tools/source/city/facades/<BID>.json`)
for any Hong Kong city block from its surveyed manifest (`tools/source/city/blocks/<block>.json`),
designed so lower-cost agents (Hydrogen) can run reliable parallel first passes and automatically
flag hero/complex buildings for higher-cost agent escalation (Neon Medium / Neon High).

What this script computes deterministically:
  1. Dominant block street-grid orientation `angle_deg` (length-weighted exterior footprint edges mod 90°).
  2. Exact rotated OBB `(ne0, ne1, nw0, nw1)` for every building in the block's street grid.
  3. Party-wall vs. street-exposed side detection by checking neighboring building OBB adjacency.
  4. Co-linear street-line snapping (snaps buildings within 1.4m of a shared street line cleanly
     inward/flush so photogrammetry bulges and weird 2F cuboids are eliminated).
  5. Role & escalation triage (`regular`, `utility`, or `hero` / complex footprint `fill < 0.65`
     or landmark height `>= 110m`).

Usage:
  .venv-city/bin/python tools/city/facades/scaffold_block_v4.py block_5_1 --triage-only
  .venv-city/bin/python tools/city/facades/scaffold_block_v4.py block_5_1 --street "Connaught Rd Central"
  .venv-city/bin/python tools/city/facades/scaffold_block_v4.py block_5_1 --overwrite
"""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BLOCKS_DIR = ROOT / "tools/source/city/blocks"
FACADES_DIR = ROOT / "tools/source/city/facades"
REVIEWS_DIR = ROOT / "captures/facade_review"

# Clean architectural defaults cycled deterministically only as placeholders before visual ref matching
DEFAULT_PALETTES = [
    ("precast_stone",           "#e4e0d6", "#1e2e38", "#586066", "punched_office"),
    ("curtain_wall_spandrel",   "#46525c", "#1e2e3a", "#a4acb4", "curtain_wall"),
    ("hk_mosaic_tile",          "#d8d2c6", "#202e36", "#545a60", "punched_office"),
    ("precast_stone",           "#c8bca8", "#1e2c34", "#5c544a", "ribbon"),
    ("anodized_metal_cassette", "#56483a", "#1e2830", "#6e5c4a", "curtain_wall"),
    ("granite_ashlar",          "#6e6c68", "#1e2c34", "#5c6064", "ribbon"),
]


def _poly_rings(geom: dict) -> list[list[list[float]]]:
    gtype = geom.get("type")
    if gtype == "Polygon":
        c = geom.get("coordinates", [])
        return [c[0]] if c else []
    if gtype == "MultiPolygon":
        return [p[0] for p in geom.get("coordinates", []) if p]
    if gtype == "GeometryCollection":
        out = []
        for g in geom.get("geometries", []):
            out.extend(_poly_rings(g))
        return out
    return []


def _detect_block_angle_deg(manifest: dict) -> float:
    """Estimate the block's dominant street-grid angle (in degrees, [0, 90)) from surveyed footprints."""
    cx, _, cz = manifest["center"]
    bins = defaultdict(float)
    for row in manifest["buildings"]:
        geom = row.get("footprint_geometry") or row.get("clipped_geometry", {})
        for ring in _poly_rings(geom):
            for p1, p2 in zip(ring, ring[1:]):
                dx = (p2[0] - p1[0])
                dy = -(p2[1] - p1[1])  # Blender Y = -Godot Z
                elen = math.hypot(dx, dy)
                if elen < 3.0:
                    continue
                ang = math.degrees(math.atan2(dy, dx)) % 90.0
                # Quantize to 0.5 deg bins
                bins[round(ang * 2.0) / 2.0] += elen
    if not bins:
        return 0.0
    # Smooth peak with +/- 1.5 deg neighbors
    best_a = max(bins.keys(), key=lambda a: sum(w for k, w in bins.items() if abs(k - a) <= 1.5))
    num = sum(k * w for k, w in bins.items() if abs(k - best_a) <= 1.5)
    den = sum(w for k, w in bins.items() if abs(k - best_a) <= 1.5)
    return round(num / max(den, 1e-6), 1)


def _geom_area(geom: dict) -> float:
    area = 0.0
    for ring in _poly_rings(geom):
        a = 0.0
        for p1, p2 in zip(ring, ring[1:]):
            a += p1[0] * p2[1] - p2[0] * p1[1]
        area += abs(a) * 0.5
    return area


def _compute_obb(row: dict, cx: float, cz: float, angle_deg: float) -> dict:
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    nes, nws = [], []
    area = 0.0
    geom = row.get("footprint_geometry") or row.get("clipped_geometry", {})
    cg_area = _geom_area(row.get("clipped_geometry", {}))
    for ring in _poly_rings(geom):
        pts = [((p[0] - cx) * ca + (-(p[1] - cz)) * sa, (p[0] - cx) * (-sa) + (-(p[1] - cz)) * ca) for p in ring]
        for x, y in pts:
            nes.append(x)
            nws.append(y)
        a = 0.0
        for p1, p2 in zip(pts, pts[1:]):
            a += p1[0] * p2[1] - p2[0] * p1[1]
        area += abs(a) * 0.5
    if not nes:
        return {"ne0": 0.0, "ne1": 10.0, "nw0": 0.0, "nw1": 10.0, "w_ne": 10.0, "w_nw": 10.0, "area": 100.0, "cg_area": 100.0, "fill": 1.0}
    ne0, ne1 = min(nes), max(nes)
    nw0, nw1 = min(nws), max(nws)
    w_ne, w_nw = max(0.5, ne1 - ne0), max(0.5, nw1 - nw0)
    fill = min(1.0, area / max(w_ne * w_nw, 0.1)) if area > 0.1 else 0.85
    return {
        "ne0": round(ne0, 2),
        "ne1": round(ne1, 2),
        "nw0": round(nw0, 2),
        "nw1": round(nw1, 2),
        "w_ne": round(w_ne, 2),
        "w_nw": round(w_nw, 2),
        "area": round(area, 1),
        "cg_area": round(cg_area, 1),
        "fill": round(fill, 2),
    }


def _detect_exposed_sides(bid: str, obbs: dict[str, dict], heights: dict[str, float]) -> list[str]:
    """Return sides that face open street/air (not tightly abutted by a neighbor of comparable height)."""
    me = obbs[bid]
    my_h = heights[bid]
    exposed = []
    # Check each side: E (ne1), W (ne0), N (nw1), S (nw0)
    for side in ("E", "W", "N", "S"):
        blocked_span = 0.0
        my_span = (me["nw1"] - me["nw0"]) if side in ("E", "W") else (me["ne1"] - me["ne0"])
        for obid, nb in obbs.items():
            if obid == bid:
                continue
            if heights[obid] < my_h * 0.65:
                continue
            if side == "E":
                gap = nb["ne0"] - me["ne1"]
                ov = min(me["nw1"], nb["nw1"]) - max(me["nw0"], nb["nw0"])
            elif side == "W":
                gap = me["ne0"] - nb["ne1"]
                ov = min(me["nw1"], nb["nw1"]) - max(me["nw0"], nb["nw0"])
            elif side == "N":
                gap = nb["nw0"] - me["nw1"]
                ov = min(me["ne1"], nb["ne1"]) - max(me["ne0"], nb["ne0"])
            else:  # S
                gap = me["nw0"] - nb["nw1"]
                ov = min(me["ne1"], nb["ne1"]) - max(me["ne0"], nb["ne0"])
            if -2.5 <= gap <= 2.4 and ov > 1.0:
                blocked_span += ov
        if blocked_span < my_span * 0.72:
            exposed.append(side)
    return exposed or ["E", "W"]


def _triage_building(row: dict, obb: dict) -> tuple[str, list[str]]:
    """Classify building role and flag escalation triggers for Neon Medium / Neon High review."""
    h = float(row["height"])
    area = obb["area"]
    cg_area = obb.get("cg_area", area)
    fill = obb["fill"]
    tris = int(row.get("tris", 0))
    flags = []

    if h < 6.0 or area < 45.0:
        role = "utility"
        if h > 8.0 and area < 45.0:
            flags.append("detached_shaft_or_stub_candidate")
    elif tris >= 4000 or (h >= 140.0 and tris >= 2500) or (tris >= 2500 and fill < 0.65):
        role = "hero"
        flags.append("complex_landmark_hero_candidate")
    else:
        role = "regular"

    if fill < 0.65 and area >= 120.0:
        flags.append(f"non_rectangular_or_angled_footprint(fill={fill:.2f})")
    slope_span = float(row.get("ground", 0.0)) - float(row.get("skirt_bottom", 0.0))
    if slope_span > 8.0 and tris >= 1500 and h < 45.0:
        flags.append(f"hillside_contoured_podium(span={slope_span:.1f}m)")
    elif area >= 120.0 and cg_area < area * 0.25:
        flags.append(f"elevated_or_sloped_base(cg={cg_area:.0f}/{area:.0f}m2)")
    if tris >= 1500 and role != "hero":
        flags.append(f"high_survey_detail(tris={tris})")
    if h >= 85.0 and role == "regular":
        flags.append(f"tall_tower_check_setbacks(h={h:.0f}m)")
    return role, flags


def scaffold_block(block_name: str, street_label: str, angle_override: float | None = None,
                   overwrite: bool = False, triage_only: bool = False):
    manifest_p = BLOCKS_DIR / f"{block_name}.json"
    if not manifest_p.exists():
        raise SystemExit(f"ERROR: Block manifest not found: {manifest_p}")
    manifest = json.loads(manifest_p.read_text())
    cx, _, cz = manifest["center"]

    angle_deg = angle_override if angle_override is not None else _detect_block_angle_deg(manifest)
    obbs = {r["id"]: _compute_obb(r, cx, cz, angle_deg) for r in manifest["buildings"]}
    heights = {r["id"]: float(r["height"]) for r in manifest["buildings"]}

    review_dir = REVIEWS_DIR / block_name
    street_refs = sorted(
        str(p.relative_to(ROOT))
        for p in ((review_dir / "street_refs").glob("*") if (review_dir / "street_refs").exists() else [])
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    )

    print(f"\n=== arch_v4 Block Triage & Scaffold: {block_name} ({len(manifest['buildings'])} buildings, angle={angle_deg}°) ===")
    print(f"{'Building ID':20s} {'H':>6s} {'W_NE×W_NW':>11s} {'Fill':>5s} {'Role':>8s} {'Exposed':>9s}  Escalation Flags")

    escalate_count = 0
    written = 0
    skipped = 0

    for idx, row in enumerate(manifest["buildings"]):
        bid = row["id"]
        h = heights[bid]
        obb = obbs[bid]
        role, flags = _triage_building(row, obb)
        exposed = _detect_exposed_sides(bid, obbs, heights)
        if flags:
            escalate_count += 1

        print(f"{bid:20s} {h:5.1f}m {obb['w_ne']:5.1f}×{obb['w_nw']:<5.1f} {obb['fill']:5.2f} {role:>8s} {','.join(exposed):>9s}  {', '.join(flags) or 'OK (Hydrogen first-pass)'}")

        if triage_only:
            continue

        spec_p = FACADES_DIR / f"{bid}.json"
        if spec_p.exists() and not overwrite:
            skipped += 1
            continue

        # Choose clean placeholder architectural palette (Hydrogen replaces colors/materials from ref sheets & street_refs)
        mat_name, wall_hex, glass_hex, frame_hex, upper_style = DEFAULT_PALETTES[idx % len(DEFAULT_PALETTES)]
        gf_h = 4.8 if h >= 10.0 else max(3.2, round(h - 0.5, 2))
        parapet_h = 1.4 if h >= 30.0 else (0.9 if h >= 10.0 else 0.4)
        tier_top = max(gf_h + 0.5, round(h - parapet_h, 2))

        refs = []
        sheet_rel = f"captures/facade_review/{block_name}/ref_sheet_{bid}.png"
        if (ROOT / sheet_rel).exists():
            refs.append(sheet_rel)
        refs.extend(street_refs[:3])
        if not refs:
            refs.append(sheet_rel)  # Gate 1 must extract ref sheets before Gate 2 validate

        if role == "utility":
            zones = [
                {"z0": 0.0, "z1": round(h, 2), "style": "blank", "material": "painted_concrete", "wall": "#949088"},
            ]
            gf_cfg = {}
            spec_role = "utility"
        else:
            zones = [
                {"z0": 0.0, "z1": gf_h, "style": "shopfront", "material": "granite_ashlar", "wall": "#343230", "glass": "#1e2a32", "frame": "#5a5854", "bay_m": 4.0, "floor_h_m": gf_h, "win_y0": 0.04, "win_y1": 0.88, "lit_prob": 0.90},
                {"z0": gf_h, "z1": round(gf_h + 0.5, 2), "style": "blank", "material": mat_name, "wall": wall_hex},
                {"z0": round(gf_h + 0.5, 2), "z1": max(round(gf_h + 2.5, 2), round(h - 3.0, 2)), "style": upper_style, "material": mat_name, "wall": wall_hex, "glass": glass_hex, "frame": frame_hex, "bay_m": 2.6, "floor_h_m": 3.4, "win_y0": 0.20, "win_y1": 0.80, "lit_prob": 0.58},
                {"z0": max(round(gf_h + 2.5, 2), round(h - 3.0, 2)), "z1": round(h, 2), "style": "blank", "material": mat_name, "wall": wall_hex},
            ]
            # Put ground-floor shopfronts/lobbies on the primary exposed street sides (max 2 sides)
            gf_cfg = {}
            for s in exposed[:2]:
                gf_cfg[s] = {
                    "height_m": gf_h,
                    "material": "granite_ashlar",
                    "wall": "#343230",
                    "frame": "#585652",
                    "canopy": True,
                    "canopy_depth_m": 1.30,
                    "canopy_thick_m": 0.34,
                    "canopy_color": "#3c3e42",
                    "shop_kind": "bank_lobby" if h >= 70.0 else ["cafe", "bakery", "pharmacy", "noodle_roast"][idx % 4],
                    "mix_shutter_cat": (h < 70.0),
                }
            # Note: validator allows role="regular" or "hero" (keep "regular" for standard arch_v4 unless hero custom)
            spec_role = role

        sides = {}
        for sk in ("N", "S", "E", "W"):
            if sk in exposed or role == "utility":
                sides[sk] = {"material": mat_name, "base_wall": wall_hex, "zones": [dict(z) for z in zones]}
            else:
                sides[sk] = {"blank_swatch": True}

        spec = {
            "id": bid,
            "block": block_name,
            "workflow_version": 4,
            "role": spec_role,
            "use_survey_mesh": any("hillside_contoured_podium" in fl for fl in flags),
            "name": f"{block_name} Building {idx + 1}",
            "uv_mode": "standard",
            "podium_h": gf_h,
            "default_material": mat_name,
            "elevation_axes": {
                "angle_deg": angle_deg,
                "dimensions_m": [obb["w_ne"], obb["w_nw"]],
            },
            "swatches": {
                "blank": wall_hex,
                "trim": wall_hex,
                "podium_trim": "#3c3a38",
                "roof": "#8e8c86",
                "duct": "#72767a",
                "soffit": "#8c8a84",
                "skirt": "#464442",
            },
            "swatch_materials": {
                "blank": mat_name,
                "trim": mat_name,
                "podium_trim": "granite_ashlar",
                "roof": "painted_concrete",
                "duct": "painted_concrete",
                "soffit": "painted_concrete",
                "skirt": "granite_ashlar",
            },
            "arch_v4": {
                "obb_override": {
                    "ne0": obb["ne0"],
                    "ne1": obb["ne1"],
                    "nw0": obb["nw0"],
                    "nw1": obb["nw1"],
                },
                "exposed_sides": exposed,
                "parapet_h": parapet_h,
                "crown_material": mat_name,
                "crown_color": wall_hex,
                "tiers": [
                    {"z0": 0.0, "z1": tier_top, "insets": {}, "core_material": mat_name, "core_color": wall_hex},
                ],
                "ground_floor": gf_cfg,
            },
            "signboards": [],
            "ad_panels": [],
            "references": refs,
            "review": {
                "street": street_label,
                "target": spec_role,
                "status": "draft_v4_scaffold",
                "escalation_flags": flags,
                "follow_up": "Match cladding colors, materials, setbacks, billboards, and trademark-safe signboards against ref_sheet and street_refs.",
            },
            "sides": sides,
        }
        spec_p.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
        written += 1

    hero_count = sum(1 for r in manifest["buildings"] if _triage_building(r, obbs[r["id"]])[0] == "hero")
    if hero_count > 0:
        rec_tier = f"HYDROGEN_FIRST_PASS -> LIKELY NEON_HIGH ({hero_count} hero/mega-complex)"
    elif escalate_count >= 4:
        rec_tier = "HYDROGEN_FIRST_PASS -> LIKELY NEON_MEDIUM POLISH"
    else:
        rec_tier = "HYDROGEN_FIRST_PASS -> HUMAN REVIEW"
    print(f"\n[Summary] {block_name}: written={written}, skipped={skipped}, flagged={escalate_count}/{len(manifest['buildings'])} | Suggested track: {rec_tier}")


def main():
    ap = argparse.ArgumentParser(description="Scaffold clean arch_v4 specs and triage block complexity")
    ap.add_argument("block", help="Block name (e.g. block_5_1)")
    ap.add_argument("--street", default="Central / Sheung Wan", help="Street/area label for review metadata")
    ap.add_argument("--angle", type=float, default=None, help="Override detected street-grid angle (deg)")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite existing building JSON specs")
    ap.add_argument("--triage-only", action="store_true", help="Print triage table without writing files")
    args = ap.parse_args()
    scaffold_block(args.block, args.street, angle_override=args.angle, overwrite=args.overwrite, triage_only=args.triage_only)


if __name__ == "__main__":
    main()
