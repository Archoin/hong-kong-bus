#!/usr/bin/env python3
"""Estimate road (carriageway) and pedestrian sidewalk widths from cached Street View images.

Uses Inverse Perspective Mapping (IPM) on the ground plane with known Street View car
camera parameters (eye_height_m=2.5, pitch=0°, vfov=65°):
    Z = h * f / (v - cy)
    X = (u - cx) * Z / f

Only analyzes **along-road** images (camera heading aligned <= 28° with the local road
edge direction from assets/map_data/district.json), detects left/right kerb transitions
using color distance + warmth (red-brick HK paving) + luminance jump + edge strength
relative to the center asphalt lane, compares against district.json road_width_m, saves
annotated overlay images + bird's-eye IPM strips, and generates an HTML verification report.

Outputs:
  - tools/source/city/streetview_db/<block>/width_estimates.json
  - captures/facade_review/<block>/width_estimates/*.png
  - captures/facade_review/<block>/streetview_width_report.html

Usage:
  python3 tools/city/facades/estimate_road_sidewalk_width.py block_-1_1
  python3 tools/city/facades/estimate_road_sidewalk_width.py block_-1_1 --max-images 12
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
DB_ROOT = ROOT / "tools/source/city/streetview_db"


def _angle_diff_deg(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def _edge_alignment_deg(x: float, z: float, heading: float, edges: list[dict]) -> tuple[float, dict | None]:
    best_d = 1e9
    best_e = None
    best_ang = 180.0
    for e in edges:
        ax, az = float(e["a"][0]), float(e["a"][2])
        bx, bz = float(e["b"][0]), float(e["b"][2])
        mx, mz = (ax + bx) * 0.5, (az + bz) * 0.5
        d = math.hypot(mx - x, mz - z)
        if d < best_d:
            best_d = d
            best_e = e
            hdg = (math.degrees(math.atan2(bx - ax, -(bz - az))) + 360.0) % 360.0
            best_ang = min(_angle_diff_deg(heading, hdg), _angle_diff_deg(heading, hdg + 180.0))
    return best_ang, best_e


def _build_ipm(arr: np.ndarray, eye_h: float, vfov_deg: float, x_max: float = 12.0,
               z_min: float = 6.0, z_max: float = 16.0, res_m: float = 0.1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warp ground-plane region into top-down metric strip [Z_rows, X_cols, 3]."""
    H, W = arr.shape[:2]
    cx, cy = W * 0.5, H * 0.5
    f = (H * 0.5) / math.tan(math.radians(vfov_deg * 0.5))

    xs = np.arange(-x_max, x_max + res_m * 0.5, res_m)
    zs = np.arange(z_max, z_min - res_m * 0.5, -res_m)  # far at top, near at bottom
    Xg, Zg = np.meshgrid(xs, zs)

    u = np.round(cx + (Xg * f) / Zg).astype(np.int32)
    v = np.round(cy + (eye_h * f) / Zg).astype(np.int32)
    valid = (u >= 0) & (u < W) & (v >= 0) & (v < H)
    ipm = np.zeros((len(zs), len(xs), 3), dtype=np.float32)
    ipm[valid] = arr[v[valid], u[valid]]
    return ipm, xs, zs


def _estimate_widths_from_ipm(ipm: np.ndarray, xs: np.ndarray) -> dict:
    """Detect carriageway left/right kerb edges and approximate sidewalk outer edges."""
    # Per-column statistics averaged robustly across Z depth (median resists small noise/cars)
    col_rgb = np.median(ipm, axis=0)  # [N_x, 3]
    # Center carriageway reference: X in [-1.4 m, +1.4 m]
    center_mask = np.abs(xs) <= 1.4
    ref_rgb = np.median(col_rgb[center_mask], axis=0)
    ref_lum = float(0.299 * ref_rgb[0] + 0.587 * ref_rgb[1] + 0.114 * ref_rgb[2])
    ref_warm = float(ref_rgb[0] - ref_rgb[2])

    lum = 0.299 * col_rgb[:, 0] + 0.587 * col_rgb[:, 1] + 0.114 * col_rgb[:, 2]
    warm = col_rgb[:, 0] - col_rgb[:, 2]
    rgb_dist = np.linalg.norm(col_rgb - ref_rgb[None, :], axis=1)

    # Horizontal gradient magnitude (captures sharp kerb lines and wall plinth edges)
    grad_x = np.abs(np.gradient(lum))
    # Smooth slightly over 3 columns (0.3 m)
    k = np.array([0.25, 0.5, 0.25], dtype=np.float32)
    dist_s = np.convolve(rgb_dist, k, mode="same")
    warm_s = np.convolve(warm - ref_warm, k, mode="same")
    lum_s = np.convolve(lum - ref_lum, k, mode="same")
    grad_s = np.convolve(grad_x, k, mode="same")

    # Combined "non-asphalt sidewalk/kerb" score
    # HK sidewalks are typically either warmer (red brick: R-B > +12) OR brighter concrete (+18 lum)
    non_road = np.maximum.reduce([
        np.clip((dist_s - 22.0) / 28.0, 0.0, 2.0),
        np.clip((warm_s - 10.0) / 18.0, 0.0, 2.0),
        np.clip((lum_s - 18.0) / 30.0, 0.0, 2.0),
    ]) + 0.35 * np.clip(grad_s / 12.0, 0.0, 1.5)

    idx_c = int(np.argmin(np.abs(xs)))
    res = float(xs[1] - xs[0])

    def _find_kerb_and_wall(direction: int) -> tuple[float | None, float | None, float]:
        """Step outward from center to find kerb (first sustained non-road) and wall (next strong drop/edge)."""
        min_off = int(round(2.0 / res))   # carriageway extends >= 2.0m each side of car center
        max_off = int(round(8.5 / res))
        kerb_i = None
        for step in range(min_off, max_off):
            i = idx_c + direction * step
            if i < 2 or i >= len(xs) - 2:
                break
            # Sustained over 4 consecutive cols (0.4 m) so lane markings don't trigger!
            window = non_road[i:i + 4] if direction > 0 else non_road[i - 3:i + 1]
            if len(window) == 4 and float(np.mean(window)) >= 0.62:
                kerb_i = i
                break
        if kerb_i is None:
            return None, None, 0.0

        kerb_x = float(xs[kerb_i])
        # Find outer sidewalk / building wall edge between 1.0 m and 5.0 m beyond kerb
        sw_min = int(round(1.0 / res))
        sw_max = int(round(5.0 / res))
        wall_i = None
        best_score = 0.0
        for step in range(sw_min, sw_max):
            i = kerb_i + direction * step
            if i < 2 or i >= len(xs) - 2:
                break
            # Wall base typically shows strong gradient or darker shadow band / sharp RGB jump
            sc = float(grad_s[i]) + 0.45 * float(np.abs(lum_s[i] - lum_s[kerb_i]))
            if sc > best_score:
                best_score = sc
                wall_i = i
        if wall_i is not None and best_score >= 10.0:
            sw_w = abs(float(xs[wall_i]) - kerb_x)
        else:
            sw_w = 2.4 if kerb_i is not None else None
        conf_side = min(1.0, float(np.mean(non_road[kerb_i:kerb_i + 5] if direction > 0 else non_road[kerb_i - 4:kerb_i + 1])))
        return kerb_x, sw_w, conf_side

    lk, l_sw, l_conf = _find_kerb_and_wall(-1)
    rk, r_sw, r_conf = _find_kerb_and_wall(+1)

    road_w = (rk - lk) if (lk is not None and rk is not None) else None
    conf = 0.0
    if road_w is not None:
        conf = round(min(1.0, 0.5 * (l_conf + r_conf)), 2)
        if road_w < 4.5 or road_w > 18.0:
            conf = round(conf * 0.4, 2)

    return {
        "left_kerb_m": round(lk, 2) if lk is not None else None,
        "right_kerb_m": round(rk, 2) if rk is not None else None,
        "est_road_width_m": round(road_w, 2) if road_w is not None else None,
        "est_left_sidewalk_m": round(l_sw, 2) if l_sw is not None else None,
        "est_right_sidewalk_m": round(r_sw, 2) if r_sw is not None else None,
        "confidence": conf,
        "ref_asphalt_rgb": [int(round(v)) for v in ref_rgb.tolist()],
    }


def _draw_overlay(img_p: Path, eye_h: float, vfov_deg: float, est: dict, dst_p: Path) -> None:
    im = Image.open(img_p).convert("RGB")
    draw = ImageDraw.Draw(im, "RGBA")
    W, H = im.size
    cx, cy = W * 0.5, H * 0.5
    f = (H * 0.5) / math.tan(math.radians(vfov_deg * 0.5))

    def proj(x_m: float, z_m: float) -> tuple[float, float]:
        return cx + (x_m * f) / z_m, cy + (eye_h * f) / z_m

    # Horizon line
    draw.line([(0, cy), (W, cy)], fill=(255, 255, 255, 110), width=1)

    lk = est["left_kerb_m"]
    rk = est["right_kerb_m"]
    l_sw = est["est_left_sidewalk_m"]
    r_sw = est["est_right_sidewalk_m"]

    # Draw carriageway polygon (blue) across Z = 6..16 m
    if lk is not None and rk is not None:
        poly = [proj(lk, 6.0), proj(rk, 6.0), proj(rk, 16.0), proj(lk, 16.0)]
        draw.polygon(poly, fill=(40, 140, 255, 65), outline=(80, 180, 255, 220))
        draw.line([proj(lk, 6.0), proj(lk, 16.0)], fill=(255, 210, 40, 240), width=3)
        draw.line([proj(rk, 6.0), proj(rk, 16.0)], fill=(255, 210, 40, 240), width=3)

    # Left sidewalk polygon (green)
    if lk is not None and l_sw is not None:
        l_out = lk - l_sw
        poly_l = [proj(l_out, 6.0), proj(lk, 6.0), proj(lk, 16.0), proj(l_out, 16.0)]
        draw.polygon(poly_l, fill=(40, 210, 120, 70), outline=(80, 240, 150, 220))

    # Right sidewalk polygon (green)
    if rk is not None and r_sw is not None:
        r_out = rk + r_sw
        poly_r = [proj(rk, 6.0), proj(r_out, 6.0), proj(r_out, 16.0), proj(rk, 16.0)]
        draw.polygon(poly_r, fill=(40, 210, 120, 70), outline=(80, 240, 150, 220))

    # Top banner label
    rw_txt = f"{est['est_road_width_m']:.1f}m" if est["est_road_width_m"] is not None else "n/a"
    ls_txt = f"{l_sw:.1f}m" if l_sw is not None else "n/a"
    rs_txt = f"{r_sw:.1f}m" if r_sw is not None else "n/a"
    draw.rectangle([0, 0, W, 24], fill=(10, 14, 20, 200))
    draw.text((8, 6), f"Road: {rw_txt}  |  L-walk: {ls_txt}  |  R-walk: {rs_txt}  |  conf={est['confidence']:.2f}", fill=(240, 246, 252, 255))
    im.save(dst_p)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--max-images", type=int, default=16, help="Max along-road images to analyze & overlay (default: 16)")
    ap.add_argument("--align-deg", type=float, default=28.0, help="Max angle difference from road tangent (default: 28°)")
    args = ap.parse_args()

    bdir = DB_ROOT / args.block
    manifest_p = bdir / "manifest.json"
    if not manifest_p.exists():
        raise SystemExit(f"Missing {manifest_p}. Run build_block_streetview_db.py first.")

    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    edges = [e for e in dist_data.get("edges", []) if (e.get("name") or "").strip() and float(e.get("width", 0.0)) >= 7.0]

    out_dir = ROOT / "captures/facade_review" / args.block / "width_estimates"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Filter to along-road images with lowest alignment error per road
    candidates = []
    for rec in manifest["images"]:
        ang, edge = _edge_alignment_deg(float(rec["godot_x"]), float(rec["godot_z"]), float(rec["heading"]), edges)
        if ang <= args.align_deg and edge is not None:
            candidates.append((ang, rec, edge))
    candidates.sort(key=lambda t: (t[1]["road_name"], t[0]))

    # Round-robin across ALL bordering roads so every street gets balanced samples
    by_road_cands: dict[str, list[tuple]] = {}
    for ang, rec, edge in candidates:
        by_road_cands.setdefault(rec["road_name"], []).append((ang, rec, edge))
    for items in by_road_cands.values():
        items.sort(key=lambda t: t[0])

    seen_panos = set()
    picked = []
    idx = 0
    while len(picked) < args.max_images:
        added_any = False
        for road_name in sorted(by_road_cands.keys()):
            items = by_road_cands[road_name]
            while idx < len(items) and items[idx][1]["pano_id"] in seen_panos:
                items.pop(idx)
            if idx < len(items):
                ang, rec, edge = items[idx]
                seen_panos.add(rec["pano_id"])
                picked.append((ang, rec, edge))
                added_any = True
                if len(picked) >= args.max_images:
                    break
        if not added_any:
            break
        idx += 1

    results = []
    by_road: dict[str, list[dict]] = {}
    for ang, rec, edge in picked:
        img_p = ROOT / rec["image_path"]
        if not img_p.exists():
            continue
        arr = np.asarray(Image.open(img_p).convert("RGB"), dtype=np.float32)
        eye_h = float(rec.get("eye_height_m", 2.5))
        vfov = float(rec.get("vfov", 65.0))
        ipm, xs, _zs = _build_ipm(arr, eye_h=eye_h, vfov_deg=vfov)
        est = _estimate_widths_from_ipm(ipm, xs)
        osm_w = float(edge.get("width", 0.0))
        delta = round(est["est_road_width_m"] - osm_w, 2) if est["est_road_width_m"] is not None else None

        ov_name = f"{rec['image_id']}_overlay.png"
        ov_p = out_dir / ov_name
        _draw_overlay(img_p, eye_h, vfov, est, ov_p)

        row = {
            "image_id": rec["image_id"],
            "road_name": rec["road_name"],
            "address": rec.get("address", ""),
            "capture_date": rec.get("capture_date", ""),
            "lat": rec["lat"],
            "lon": rec["lon"],
            "heading": rec["heading"],
            "align_deg": round(ang, 1),
            "district_json_road_width_m": round(osm_w, 2),
            "delta_vs_district_m": delta,
            "overlay_image": str(ov_p.relative_to(ROOT)),
            **est,
        }
        results.append(row)
        by_road.setdefault(rec["road_name"], []).append(row)

    # Per-road median summary
    summary = []
    for road, items in sorted(by_road.items()):
        rws = [x["est_road_width_m"] for x in items if x["est_road_width_m"] is not None]
        lws = [x["est_left_sidewalk_m"] for x in items if x["est_left_sidewalk_m"] is not None]
        rsws = [x["est_right_sidewalk_m"] for x in items if x["est_right_sidewalk_m"] is not None]
        dws = [x["district_json_road_width_m"] for x in items]
        med_rw = round(float(np.median(rws)), 2) if rws else None
        med_dw = round(float(np.median(dws)), 2) if dws else None
        summary.append({
            "road_name": road,
            "n_samples": len(items),
            "median_est_road_width_m": med_rw,
            "median_district_road_width_m": med_dw,
            "median_delta_m": round(med_rw - med_dw, 2) if (med_rw is not None and med_dw is not None) else None,
            "median_left_sidewalk_m": round(float(np.median(lws)), 2) if lws else None,
            "median_right_sidewalk_m": round(float(np.median(rsws)), 2) if rsws else None,
        })

    out_json = bdir / "width_estimates.json"
    out_json.write_text(json.dumps({"block": args.block, "summary": summary, "samples": results}, indent=2), encoding="utf-8")

    # Build HTML verification report
    sum_rows = ""
    for s in summary:
        sum_rows += (
            f"<tr><td><b>{html_lib.escape(s['road_name'])}</b></td>"
            f"<td>{s['n_samples']}</td>"
            f"<td>{s['median_est_road_width_m']} m</td>"
            f"<td>{s['median_district_road_width_m']} m</td>"
            f"<td>{s['median_delta_m']:+.2f} m</td>"
            f"<td>{s['median_left_sidewalk_m']} m</td>"
            f"<td>{s['median_right_sidewalk_m']} m</td></tr>\n"
            if s["median_delta_m"] is not None else
            f"<tr><td><b>{html_lib.escape(s['road_name'])}</b></td><td>{s['n_samples']}</td>"
            f"<td>n/a</td><td>{s['median_district_road_width_m']} m</td><td>n/a</td>"
            f"<td>{s['median_left_sidewalk_m']} m</td><td>{s['median_right_sidewalk_m']} m</td></tr>\n"
        )

    cards = ""
    for r in results:
        ov_rel = f"width_estimates/{Path(r['overlay_image']).name}"
        rw_s = f"{r['est_road_width_m']:.2f} m" if r["est_road_width_m"] is not None else "n/a"
        dl_s = f"{r['delta_vs_district_m']:+.2f} m" if r["delta_vs_district_m"] is not None else "n/a"
        cards += f"""
  <figure class="card">
    <img src="{ov_rel}" alt="{html_lib.escape(r['image_id'])}">
    <figcaption>
      <b>{html_lib.escape(r['road_name'])}</b> ({html_lib.escape(r['address'] or r['image_id'])}, {r['capture_date']})<br>
      Est road: <b>{rw_s}</b> vs <code>district.json</code> {r['district_json_road_width_m']:.2f} m (delta {dl_s}) &middot;
      L-walk: <b>{r['est_left_sidewalk_m']} m</b> &middot; R-walk: <b>{r['est_right_sidewalk_m']} m</b> &middot;
      align={r['align_deg']}&deg; &middot; conf={r['confidence']:.2f}
    </figcaption>
  </figure>
"""

    report_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{args.block} — Street View Road &amp; Sidewalk Width Estimates</title>
<style>
  body {{ margin:0; padding:28px 22px 60px; background:#0f1318; color:#e6ecf2; font:14px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }}
  .wrap {{ max-width:1240px; margin:0 auto; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .sub {{ color:#98a6b5; margin:0 0 20px; font-size:13px; }}
  table {{ width:100%; border-collapse:collapse; margin-bottom:24px; background:#161c24; border:1px solid #2a3340; border-radius:8px; overflow:hidden; }}
  th, td {{ padding:10px 12px; border-bottom:1px solid #2a3340; text-align:left; font-size:13px; }}
  th {{ background:#111720; color:#8eb4dc; font-weight:600; }}
  .legend {{ color:#cbd6e2; font-size:12.5px; margin-bottom:14px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(380px, 1fr)); gap:14px; }}
  figure {{ margin:0; background:#161c24; border:1px solid #2a3340; border-radius:8px; overflow:hidden; }}
  img {{ display:block; width:100%; height:auto; }}
  figcaption {{ padding:9px 11px; font-size:12px; color:#b8c7d6; border-top:1px solid #2a3340; }}
  code {{ background:rgba(255,255,255,0.06); padding:1px 4px; border-radius:3px; color:#cde3ff; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{args.block} — Road &amp; Sidewalk Width Estimates from Street View</h1>
  <p class="sub">Generated by <code>tools/city/facades/estimate_road_sidewalk_width.py</code> using flat-ground Inverse Perspective Mapping (<code>eye_height=2.5 m</code>, <code>pitch=0&deg;</code>, <code>vfov=65&deg;</code>, <code>Z=6..16 m</code>). Treat as <b>visual-verified estimates</b> — parked cars, shadows, steep slopes, and buses can skew single frames.</p>
  <table>
    <thead>
      <tr><th>Road</th><th>Samples</th><th>Median Est. Road Width</th><th><code>district.json</code> Width</th><th>Delta</th><th>Median L Sidewalk</th><th>Median R Sidewalk</th></tr>
    </thead>
    <tbody>
      {sum_rows}
    </tbody>
  </table>
  <p class="legend">Overlay legend: <b style="color:#5ab0ff;">Blue</b> = detected asphalt carriageway &middot; <b style="color:#ffd228;">Yellow</b> = detected kerb edges &middot; <b style="color:#50f096;">Green</b> = estimated pedestrian sidewalks (L/R).</p>
  <div class="grid">
    {cards}
  </div>
</div>
</body>
</html>
"""
    report_p = ROOT / "captures/facade_review" / args.block / "streetview_width_report.html"
    report_p.write_text(report_html, encoding="utf-8")

    print(f"[{args.block}] analyzed={len(results)} roads={len(summary)} -> {out_json.relative_to(ROOT)}")
    for s in summary:
        print(f"  {s['road_name']}: est_road={s['median_est_road_width_m']}m vs district={s['median_district_road_width_m']}m "
              f"(delta={s['median_delta_m']}m) | L_walk={s['median_left_sidewalk_m']}m R_walk={s['median_right_sidewalk_m']}m (n={s['n_samples']})")
    print(f"REPORT: {report_p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
