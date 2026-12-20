#!/usr/bin/env python3
"""Visualize official Hong Kong Highways Department CSDI Pavement Polygons in an interactive HTML report.

Layers:
  - Official HyD Pavement Polygons (hyd_rcd_1632210918434_60749) colored by FEAT_TYPE
  - Surveyed building footprints from tools/source/city/blocks/<block>.json
  - Road centerlines from assets/map_data/district.json

Usage:
  python3 tools/city/facades/visualize_csdi_pavement.py block_-1_1
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

FEAT_NAMES = {
    1: "Carriageway",
    2: "Footway",
    3: "Other",
    5: "Cycle Track",
    6: "Side/Back Lane",
    7: "Run-in",
    8: "PTI Carriageway",
    9: "PTI Footway",
    13: "Traffic Island",
    23: "Carpark Carriageway",
    24: "Carpark Footway",
    31: "Refuge Island",
    32: "Traffic Island - Other",
}
FEAT_COLORS = {
    1: ("#3d4856", "#64748b"),   # Carriageway (slate asphalt)
    2: ("#2f855a", "#68d391"),   # Footway (emerald)
    6: ("#b7791f", "#f6e05e"),   # Side/Back Lane (amber)
    7: ("#805ad5", "#d6bcfa"),   # Run-in (purple)
    13: ("#3182ce", "#90cdf4"),
    31: ("#3182ce", "#90cdf4"),
    32: ("#3182ce", "#90cdf4"),
}
SUR_NAMES = {
    1: "Flexible (Asphalt)",
    2: "Rigid (Concrete)",
    3: "Pavers",
    7: "Flexible (Coloured/Anti-skid)",
    8: "Rigid (Coloured/Anti-skid)",
    10: "Works in Progress",
}
PAVER_NAMES = {
    "A": "Artificial Granite",
    "C": "Clay (Red Brick)",
    "E": "Recycle",
    "G": "Granite",
    "H": "High Quality Concrete",
    "M": "Mixed Granite & Clay",
    "N": "Mixed Granite & Concrete",
    "R": "Concrete",
    "S": "Concrete w/ Recycled Glass",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    args = ap.parse_args()

    gj_p = ROOT / "tools/source/city/csdi" / args.block / "hyd_pavement_polygons.geojson"
    if not gj_p.exists():
        raise SystemExit(f"Missing {gj_p}")
    gj = json.loads(gj_p.read_text(encoding="utf-8"))
    feats = gj.get("features", [])

    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    def ll_to_xz(lon: float, lat: float) -> tuple[float, float]:
        return (lon - lon0) * mx, -(lat - lat0) * mz

    blk = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text(encoding="utf-8"))
    cx, _cy, cz = [float(v) for v in blk["center"]]
    half_m = 92.0
    x_min, x_max = cx - half_m, cx + half_m
    z_min, z_max = cz - half_m, cz + half_m

    W, H = 960, 960
    def to_svg(x: float, z: float) -> tuple[float, float]:
        sx = (x - x_min) / (x_max - x_min) * W
        sy = (z - z_min) / (z_max - z_min) * H
        return sx, sy

    def ring_to_d(ring: list) -> str:
        pts = [to_svg(*ll_to_xz(float(c[0]), float(c[1]))) for c in ring]
        if not pts:
            return ""
        return "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts) + " Z"

    # Build pavement polygon SVG paths
    poly_svgs = []
    feat_counts: Counter = Counter()
    feat_areas: Counter = Counter()
    sur_counts: Counter = Counter()
    sample_rows = []

    for f in feats:
        props = f.get("properties", {})
        ft = int(props.get("FEAT_TYPE") or 0)
        st = int(props.get("SUR_TYPE_1") or 0)
        pt = props.get("PAVER_TYPE")
        uid = str(props.get("PG_UID", ""))
        area = float(props.get("Shape__Area") or 0.0)
        lvl = int(props.get("LVL") or 0)

        ft_name = FEAT_NAMES.get(ft, f"Type {ft}")
        st_name = SUR_NAMES.get(st, f"Code {st}")
        pt_name = PAVER_NAMES.get(str(pt), str(pt)) if pt and str(pt) != "#" else "—"
        fill, stroke = FEAT_COLORS.get(ft, ("#4a5568", "#a0aec0"))

        feat_counts[ft_name] += 1
        feat_areas[ft_name] += area
        sur_counts[f"{st_name}" + (f" · {pt_name}" if pt_name != "—" else "")] += 1

        geom = f.get("geometry") or {}
        gtype = geom.get("type")
        d_parts = []
        if gtype == "Polygon":
            for ring in geom.get("coordinates", []):
                d_parts.append(ring_to_d(ring))
        elif gtype == "MultiPolygon":
            for poly in geom.get("coordinates", []):
                for ring in poly:
                    d_parts.append(ring_to_d(ring))
        d_str = " ".join(p for p in d_parts if p)
        if d_str:
            tip = f"{uid} | {ft_name} | {st_name} | Paver: {pt_name} | Lvl {lvl} | {area:.1f} m²"
            cls = f"ft-{ft}"
            poly_svgs.append(
                f'<path class="pg {cls}" d="{d_str}" fill="{fill}" fill-opacity="0.72" '
                f'stroke="{stroke}" stroke-width="1.2" fill-rule="evenodd"><title>{html_lib.escape(tip)}</title></path>'
            )

        if len(sample_rows) < 16:
            sample_rows.append((uid, ft_name, st_name, pt_name, lvl, area))

    # Building footprints from block JSON
    bldg_svgs = []
    for b in blk.get("buildings", []):
        gg = b.get("footprint_geometry") or b.get("ground_geometry") or {}
        rings = []
        if gg.get("type") == "Polygon":
            rings = gg.get("coordinates", [])
        elif gg.get("type") == "MultiPolygon":
            for poly in gg.get("coordinates", []):
                rings.extend(poly)
        d_parts = []
        for ring in rings:
            pts = [to_svg(float(c[0]), float(c[-1])) for c in ring]
            if pts:
                d_parts.append("M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in pts) + " Z")
        if d_parts:
            bid = str(b["id"])
            h = float(b.get("height", 0.0))
            bldg_svgs.append(
                f'<path class="bldg" d="{" ".join(d_parts)}" fill="#cbd5e0" fill-opacity="0.32" '
                f'stroke="#f7fafc" stroke-width="1.4" fill-rule="evenodd"><title>{bid} (height {h:.1f} m)</title></path>'
            )

    # Road centerlines from district.json
    road_svgs = []
    for e in dist_data.get("edges", []):
        name = (e.get("name") or "").strip()
        if not name:
            continue
        ax, az = float(e["a"][0]), float(e["a"][2])
        bx, bz = float(e["b"][0]), float(e["b"][2])
        if (max(ax, bx) < x_min - 10 or min(ax, bx) > x_max + 10 or
                max(az, bz) < z_min - 10 or min(az, bz) > z_max + 10):
            continue
        x1, y1 = to_svg(ax, az)
        x2, y2 = to_svg(bx, bz)
        w = float(e.get("width", 0.0))
        road_svgs.append(
            f'<line class="cl" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#63b3ed" stroke-width="2" stroke-dasharray="6,5" opacity="0.85">'
            f'<title>{html_lib.escape(name)} (district.json width={w:.1f} m)</title></line>'
        )

    # Scale bar (20 m)
    sb_px = 20.0 / (x_max - x_min) * W

    sum_rows = "\n".join(
        f"<tr><td><b>{html_lib.escape(k)}</b></td><td>{v}</td><td>{feat_areas[k]:.1f} m²</td></tr>"
        for k, v in feat_counts.most_common()
    )
    sur_rows = "\n".join(
        f"<tr><td>{html_lib.escape(k)}</td><td>{v}</td></tr>"
        for k, v in sur_counts.most_common()
    )
    samp_rows = "\n".join(
        f"<tr><td><code>{html_lib.escape(u)}</code></td><td>{html_lib.escape(ft)}</td>"
        f"<td>{html_lib.escape(st)}</td><td>{html_lib.escape(pt)}</td><td>{lv}</td><td>{ar:.1f} m²</td></tr>"
        for u, ft, st, pt, lv, ar in sample_rows
    )

    out_p = ROOT / "captures/facade_review" / args.block / "csdi_pavement_visualization.html"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{args.block} — Official Hong Kong CSDI Pavement Polygons</title>
<style>
  body {{ margin:0; padding:26px 22px 60px; background:#0f1318; color:#e6ecf2; font:14px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }}
  .wrap {{ max-width:1280px; margin:0 auto; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .sub {{ color:#98a6b5; margin:0 0 18px; font-size:13px; }}
  .layout {{ display:grid; grid-template-columns:1fr 340px; gap:18px; align-items:start; }}
  .map-box {{ background:#0b0e12; border:1px solid #2a3340; border-radius:10px; overflow:hidden; position:relative; }}
  svg {{ display:block; width:100%; height:auto; }}
  .panel {{ background:#161c24; border:1px solid #2a3340; border-radius:10px; padding:14px 16px; margin-bottom:14px; }}
  .panel h2 {{ margin:0 0 8px; font-size:14px; color:#8eb4dc; text-transform:uppercase; letter-spacing:0.05em; }}
  .leg {{ display:flex; align-items:center; gap:8px; margin:5px 0; font-size:13px; }}
  .sw {{ width:14px; height:14px; border-radius:3px; flex-shrink:0; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:8px; }}
  th, td {{ padding:6px 8px; border-bottom:1px solid #2a3340; text-align:left; }}
  th {{ color:#8eb4dc; background:#111720; }}
  code {{ background:rgba(255,255,255,0.06); padding:1px 4px; border-radius:3px; color:#cde3ff; }}
  .controls label {{ display:flex; align-items:center; gap:6px; font-size:13px; margin:4px 0; cursor:pointer; }}
  path.pg:hover {{ fill-opacity:0.95; stroke-width:2.5; }}
  @media (max-width:980px) {{ .layout {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{args.block} — Official HK Highways Dept. Pavement Polygons (CSDI)</h1>
  <p class="sub">
    Source: <code>hyd_rcd_1632210918434_60749/FeatureServer/0</code> (<code>INV_PG</code>, {len(feats)} surveyed polygons in bbox)
    overlaid with <code>{args.block}.json</code> building footprints &amp; <code>district.json</code> road centerlines.
    Hover any polygon to inspect its exact ID, feature type, surface material, paver type, level, and area.
  </p>
  <div class="layout">
    <div class="map-box">
      <svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">
        <rect width="{W}" height="{H}" fill="#0b0e12"/>
        <g id="layer-pavement">{''.join(poly_svgs)}</g>
        <g id="layer-bldg">{''.join(bldg_svgs)}</g>
        <g id="layer-cl">{''.join(road_svgs)}</g>
        <!-- Scale bar (20m) & North arrow -->
        <g transform="translate(24,{H - 36})">
          <rect x="-8" y="-22" width="{sb_px + 20:.0f}" height="32" rx="4" fill="rgba(11,14,18,0.82)" stroke="#2a3340"/>
          <line x1="0" y1="0" x2="{sb_px:.1f}" y2="0" stroke="#e6ecf2" stroke-width="3"/>
          <text x="0" y="-7" fill="#e6ecf2" font-size="11" font-family="ui-monospace,monospace">20 m</text>
        </g>
        <g transform="translate({W - 38},44)">
          <circle r="18" fill="rgba(11,14,18,0.82)" stroke="#2a3340"/>
          <polygon points="0,-11 5,5 0,2 -5,5" fill="#5ab0ff"/>
          <text x="0" y="14" text-anchor="middle" fill="#e6ecf2" font-size="9" font-family="ui-monospace,monospace">N</text>
        </g>
      </svg>
    </div>
    <div>
      <div class="panel controls">
        <h2>Layers</h2>
        <label><input type="checkbox" checked onchange="tog('.ft-1',this.checked)"><span class="sw" style="background:#3d4856;border:1px solid #64748b"></span>Carriageway (FEAT_TYPE=1)</label>
        <label><input type="checkbox" checked onchange="tog('.ft-2',this.checked)"><span class="sw" style="background:#2f855a;border:1px solid #68d391"></span>Footway / Sidewalk (FEAT_TYPE=2)</label>
        <label><input type="checkbox" checked onchange="tog('.ft-6',this.checked)"><span class="sw" style="background:#b7791f;border:1px solid #f6e05e"></span>Side/Back Lane (FEAT_TYPE=6)</label>
        <label><input type="checkbox" checked onchange="tog('.ft-7',this.checked)"><span class="sw" style="background:#805ad5;border:1px solid #d6bcfa"></span>Run-in (FEAT_TYPE=7)</label>
        <label><input type="checkbox" checked onchange="tog('#layer-bldg',this.checked)"><span class="sw" style="background:rgba(203,213,224,0.4);border:1px solid #f7fafc"></span>Buildings ({args.block})</label>
        <label><input type="checkbox" checked onchange="tog('#layer-cl',this.checked)"><span class="sw" style="background:transparent;border-top:2px dashed #63b3ed;height:2px"></span>district.json centerlines</label>
      </div>
      <div class="panel">
        <h2>By Feature Type</h2>
        <table><thead><tr><th>Type</th><th>Count</th><th>Area</th></tr></thead><tbody>{sum_rows}</tbody></table>
      </div>
      <div class="panel">
        <h2>By Surface / Paver Material</h2>
        <table><thead><tr><th>Material</th><th>Count</th></tr></thead><tbody>{sur_rows}</tbody></table>
      </div>
    </div>
  </div>

  <div class="panel" style="margin-top:18px;">
    <h2>Sample Official Features (first 16 of {len(feats)})</h2>
    <table>
      <thead><tr><th>PG_UID</th><th>Feature Type</th><th>Surface</th><th>Paver Type</th><th>Level</th><th>Area</th></tr></thead>
      <tbody>{samp_rows}</tbody>
    </table>
  </div>
</div>
<script>
function tog(sel, on) {{
  document.querySelectorAll(sel).forEach(el => el.style.display = on ? '' : 'none');
}}
</script>
</body>
</html>
"""
    out_p.write_text(html_doc, encoding="utf-8")
    print(f"WROTE {out_p.relative_to(ROOT)} ({len(feats)} polygons, {len(bldg_svgs)} buildings, {len(road_svgs)} centerline segments)")
    for k, v in feat_counts.most_common():
        print(f"  {k}: {v} polygons ({feat_areas[k]:.1f} m²)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
