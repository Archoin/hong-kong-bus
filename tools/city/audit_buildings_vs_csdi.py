#!/usr/bin/env python3
"""Audit every building in a block against official HK CSDI Carriageway & Footway polygons.

Computes exact polygon intersection area (via Shapely) between each building's surveyed
footprint and official HyD CSDI polygons (FEAT_TYPE=1 Carriageway, 2 Footway, 6 Back Lane):
    site_match_pct = 100 * (1 - overlap_area / footprint_area)

Tiers (used for the second-pass delete & remake queue):
  - keep   : site_match_pct >= 95.0%
  - review : 85.0% <= site_match_pct < 95.0%
  - remake : site_match_pct < 85.0% (or carriage_overlap_pct >= 1.0%)

Outputs:
  - tools/source/city/csdi/<block>/building_site_audit.json
  - captures/facade_review/<block>/csdi_building_audit.html

Usage:
  .venv-city/bin/python tools/city/audit_buildings_vs_csdi.py block_-1_1
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import transform, unary_union

ROOT = Path(__file__).resolve().parents[2]


def _geom_to_xz(geom, lon0: float, lat0: float, mx: float, mz: float):
    def fn(lon, lat, z=None):
        return ((lon - lon0) * mx, -(lat - lat0) * mz)
    return transform(fn, geom)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    args = ap.parse_args()

    blk = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text(encoding="utf-8"))
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    gj_p = ROOT / "tools/source/city/csdi" / args.block / "hyd_pavement_polygons.geojson"
    if not gj_p.exists():
        raise SystemExit(f"Missing {gj_p}")
    gj = json.loads(gj_p.read_text(encoding="utf-8"))

    by_ft: dict[int, list] = {1: [], 2: [], 6: []}
    for f in gj.get("features", []):
        props = f.get("properties") or {}
        if int(props.get("LVL") or 0) != 0:
            continue
        ft = int(props.get("FEAT_TYPE") or 0)
        if ft not in by_ft:
            continue
        g = _geom_to_xz(shape(f["geometry"]), lon0, lat0, mx, mz).buffer(0)
        if not g.is_empty:
            by_ft[ft].append(g)

    u_cw = unary_union(by_ft[1]) if by_ft[1] else None
    u_fw = unary_union(by_ft[2]) if by_ft[2] else None
    u_bl = unary_union(by_ft[6]) if by_ft[6] else None
    u_all_pub = unary_union([g for g in (u_cw, u_fw, u_bl) if g is not None])

    rows = []
    bldg_svgs = []
    cx, _cy, cz = [float(v) for v in blk["center"]]
    half_m = 82.0
    x_min, x_max = cx - half_m, cx + half_m
    z_min, z_max = cz - half_m, cz + half_m
    W, H = 900, 900

    def to_svg(x: float, z: float) -> tuple[float, float]:
        return (x - x_min) / (x_max - x_min) * W, (z - z_min) / (z_max - z_min) * H

    def geom_to_d(g) -> str:
        if g is None or g.is_empty:
            return ""
        polys = [g] if g.geom_type == "Polygon" else (list(g.geoms) if hasattr(g, "geoms") else [])
        parts = []
        for p in polys:
            if p.geom_type != "Polygon":
                continue
            for ring in [p.exterior, *p.interiors]:
                pts = [to_svg(float(c[0]), float(c[1])) for c in ring.coords]
                if pts:
                    parts.append("M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts) + " Z")
        return " ".join(parts)

    tier_counts = {"keep": 0, "review": 0, "remake": 0}
    for b in blk.get("buildings", []):
        bid = str(b["id"])
        raw_g = b.get("footprint_geometry") or b.get("ground_geometry")
        if not raw_g:
            continue
        bg = shape(raw_g).buffer(0)
        area = float(bg.area)
        if area <= 0.1:
            continue

        cw_a = float(bg.intersection(u_cw).area) if u_cw else 0.0
        fw_a = float(bg.intersection(u_fw).area) if u_fw else 0.0
        bl_a = float(bg.intersection(u_bl).area) if u_bl else 0.0
        pub_a = float(bg.intersection(u_all_pub).area) if u_all_pub else 0.0

        cw_pct = 100.0 * cw_a / area
        fw_pct = 100.0 * fw_a / area
        bl_pct = 100.0 * bl_a / area
        match_pct = max(0.0, min(100.0, 100.0 * (1.0 - pub_a / area)))

        if match_pct < 85.0 or cw_pct >= 1.0:
            tier = "remake"
            fill, stroke = "#e53e3e", "#feb2b2"
        elif match_pct < 95.0:
            tier = "review"
            fill, stroke = "#dd6b20", "#fbd38d"
        else:
            tier = "keep"
            fill, stroke = "#38a169", "#9ae6b4"
        tier_counts[tier] += 1

        rows.append({
            "id": bid,
            "area_m2": round(area, 1),
            "height_m": round(float(b.get("height", 0.0)), 1),
            "carriageway_overlap_pct": round(cw_pct, 2),
            "footway_overlap_pct": round(fw_pct, 2),
            "backlane_overlap_pct": round(bl_pct, 2),
            "total_public_overlap_m2": round(pub_a, 1),
            "site_match_pct": round(match_pct, 2),
            "tier": tier,
        })

        d_str = geom_to_d(bg)
        if d_str:
            tip = f"{bid} | match={match_pct:.1f}% ({tier.upper()}) | CW={cw_pct:.1f}% FW={fw_pct:.1f}% BL={bl_pct:.1f}%"
            bldg_svgs.append(
                f'<path d="{d_str}" fill="{fill}" fill-opacity="0.62" stroke="{stroke}" stroke-width="1.6" fill-rule="evenodd">'
                f'<title>{html_lib.escape(tip)}</title></path>'
            )

    rows.sort(key=lambda r: r["site_match_pct"])

    out_json = ROOT / "tools/source/city/csdi" / args.block / "building_site_audit.json"
    out_json.write_text(json.dumps({
        "block": args.block,
        "summary": tier_counts,
        "total_buildings": len(rows),
        "buildings": rows,
    }, indent=2), encoding="utf-8")

    # Background CSDI SVG paths
    cw_svg = f'<path d="{geom_to_d(u_cw)}" fill="#3d4856" fill-opacity="0.85" stroke="#64748b" stroke-width="1" fill-rule="evenodd"/>' if u_cw else ""
    fw_svg = f'<path d="{geom_to_d(u_fw)}" fill="#2f855a" fill-opacity="0.65" stroke="#68d391" stroke-width="1" fill-rule="evenodd"/>' if u_fw else ""
    bl_svg = f'<path d="{geom_to_d(u_bl)}" fill="#b7791f" fill-opacity="0.65" stroke="#f6e05e" stroke-width="1" fill-rule="evenodd"/>' if u_bl else ""

    trows = ""
    for r in rows:
        badge_cls = r["tier"]
        trows += (
            f"<tr><td><code>{r['id']}</code></td><td>{r['area_m2']:.1f} m²</td>"
            f"<td>{r['height_m']:.1f} m</td><td>{r['carriageway_overlap_pct']:.2f}%</td>"
            f"<td>{r['footway_overlap_pct']:.2f}%</td><td>{r['backlane_overlap_pct']:.2f}%</td>"
            f"<td><b>{r['site_match_pct']:.2f}%</b></td>"
            f"<td><span class='b {badge_cls}'>{r['tier'].upper()}</span></td></tr>\n"
        )

    out_html = ROOT / "captures/facade_review" / args.block / "csdi_building_audit.html"
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{args.block} — Building Site Match Audit vs Official CSDI</title>
<style>
  body {{ margin:0; padding:26px 22px 60px; background:#0f1318; color:#e6ecf2; font:14px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }}
  .wrap {{ max-width:1240px; margin:0 auto; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .sub {{ color:#98a6b5; margin:0 0 18px; font-size:13px; }}
  .stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-bottom:20px; }}
  .st {{ background:#161c24; border:1px solid #2a3340; border-radius:8px; padding:12px 14px; }}
  .st strong {{ display:block; font-size:22px; }}
  .st.keep strong {{ color:#48bb78; }}
  .st.review strong {{ color:#ed8936; }}
  .st.remake strong {{ color:#fc8181; }}
  .map {{ background:#0b0e12; border:1px solid #2a3340; border-radius:10px; overflow:hidden; margin-bottom:22px; max-width:820px; }}
  svg {{ display:block; width:100%; height:auto; }}
  table {{ width:100%; border-collapse:collapse; background:#161c24; border:1px solid #2a3340; border-radius:8px; overflow:hidden; font-size:13px; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid #2a3340; text-align:left; }}
  th {{ background:#111720; color:#8eb4dc; }}
  code {{ background:rgba(255,255,255,0.06); padding:1px 4px; border-radius:3px; color:#cde3ff; }}
  .b {{ font-size:11px; font-weight:700; padding:2px 7px; border-radius:4px; }}
  .b.keep {{ background:#163827; color:#68d391; }}
  .b.review {{ background:#3c2712; color:#fbd38d; }}
  .b.remake {{ background:#3b1719; color:#feb2b2; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{args.block} — Building Site Match Audit vs Official CSDI Polygons</h1>
  <p class="sub">Exact Shapely intersection of <code>{args.block}.json</code> footprints against ground-level (<code>LVL=0</code>) HyD CSDI <code>Carriageway</code>, <code>Footway</code>, and <code>Side/Back Lane</code> polygons. Saved to <code>tools/source/city/csdi/{args.block}/building_site_audit.json</code>.</p>
  <div class="stats">
    <div class="st keep"><strong>{tier_counts['keep']}</strong><span>KEEP (&ge; 95% match)</span></div>
    <div class="st review"><strong>{tier_counts['review']}</strong><span>REVIEW (85–95% match)</span></div>
    <div class="st remake"><strong>{tier_counts['remake']}</strong><span>REMAKE (&lt; 85% or on road)</span></div>
  </div>
  <div class="map">
    <svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">
      <rect width="{W}" height="{H}" fill="#0b0e12"/>
      {cw_svg}{fw_svg}{bl_svg}
      {''.join(bldg_svgs)}
    </svg>
  </div>
  <table>
    <thead><tr><th>Building ID</th><th>Area</th><th>Height</th><th>On Carriageway</th><th>On Footway</th><th>On Back Lane</th><th>Site Match %</th><th>Tier</th></tr></thead>
    <tbody>{trows}</tbody>
  </table>
</div>
</body>
</html>
""", encoding="utf-8")

    print(f"[{args.block}] audited={len(rows)} buildings: keep={tier_counts['keep']} review={tier_counts['review']} remake={tier_counts['remake']}")
    for r in rows[:8]:
        print(f"  {r['id']}: match={r['site_match_pct']:6.2f}% ({r['tier']:6s}) CW={r['carriageway_overlap_pct']:5.2f}% FW={r['footway_overlap_pct']:5.2f}% BL={r['backlane_overlap_pct']:5.2f}%")
    print(f"JSON:   {out_json.relative_to(ROOT)}")
    print(f"REPORT: {out_html.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
