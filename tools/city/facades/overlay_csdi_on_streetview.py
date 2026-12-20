#!/usr/bin/env python3
"""Project official HK CSDI Pavement Polygons onto matched Google Street View & in-game screenshots.

Uses the exact same pinhole camera basis as capture_matched_streetview.gd:
  - WGS84 (lat, lon) -> Godot (x, z) using district.json projection (+X=East, +Z=South)
  - eye_height_m = 2.5 m above the flat reference ground plane
  - compass heading (0°=North/-Z, 90°=East/+X), pitch=0°, vfov=65°
  - Sutherland-Hodgman near-plane clipping (z_cam >= 1.5 m) so polygons spanning past the
    camera render cleanly without wraparound artifacts.

Outputs:
  - captures/facade_review/<block>/csdi_overlay_imgs/<id>_gsv_overlay.png
  - captures/facade_review/<block>/csdi_overlay_imgs/<id>_game_overlay.png
  - captures/facade_review/<block>/csdi_streetview_game_overlay.html

Usage:
  python3 tools/city/facades/overlay_csdi_on_streetview.py block_-1_1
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


class _TerrainDEM:
    """Bilinear sampler over LandsD surveyed 2 m heightfield (assets/map_data/terrain_heights.bin)."""

    def __init__(self, terrain_meta: dict):
        self.ox = float(terrain_meta["origin"][0])
        self.oz = float(terrain_meta["origin"][1])
        self.step = float(terrain_meta["step"])
        self.nx = int(terrain_meta["nx"])
        self.nz = int(terrain_meta["nz"])
        rel = str(terrain_meta["file"]).replace("res://", "")
        self.h = np.fromfile(ROOT / rel, dtype=np.float32).reshape((self.nz, self.nx))

    def sample(self, x: float, z: float) -> float:
        fx = max(0.0, min(self.nx - 1.001, (x - self.ox) / self.step))
        fz = max(0.0, min(self.nz - 1.001, (z - self.oz) / self.step))
        ix, iz = int(fx), int(fz)
        tx, tz = fx - ix, fz - iz
        h00 = float(self.h[iz, ix])
        h10 = float(self.h[iz, ix + 1])
        h01 = float(self.h[iz + 1, ix])
        h11 = float(self.h[iz + 1, ix + 1])
        return (h00 * (1 - tx) + h10 * tx) * (1 - tz) + (h01 * (1 - tx) + h11 * tx) * tz


def _subdivide_ring(ring_xz: list[tuple[float, float]], max_seg_m: float = 4.0) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    n = len(ring_xz)
    for i in range(n):
        ax, az = ring_xz[i]
        bx, bz = ring_xz[(i + 1) % n]
        dist = math.hypot(bx - ax, bz - az)
        steps = max(1, int(math.ceil(dist / max_seg_m)))
        for s in range(steps):
            t = s / steps
            out.append((ax + (bx - ax) * t, az + (bz - az) * t))
    return out

FEAT_STYLE = {
    1: ((45, 130, 255, 52), (105, 185, 255, 215)),   # Carriageway (blue)
    2: ((40, 210, 120, 62), (110, 255, 175, 230)),   # Footway / Sidewalk (green)
    6: ((235, 170, 35, 62), (255, 220, 95, 225)),    # Side/Back Lane (amber)
    7: ((160, 100, 240, 62), (215, 180, 255, 225)),  # Run-in (purple)
}


def _clip_near(pts: list[tuple[float, float, float]], z_near: float = 1.5) -> list[tuple[float, float, float]]:
    if not pts:
        return []
    out: list[tuple[float, float, float]] = []
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        a_in = a[2] >= z_near
        b_in = b[2] >= z_near
        if a_in and b_in:
            out.append(b)
        elif a_in and not b_in:
            t = (z_near - a[2]) / (b[2] - a[2])
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), z_near))
        elif not a_in and b_in:
            t = (z_near - a[2]) / (b[2] - a[2])
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), z_near))
            out.append(b)
    return out


def _project_and_draw(img_p: Path, out_p: Path, polys: list[tuple[int, list]],
                      cam_xz: tuple[float, float], eye_h: float,
                      heading_deg: float, pitch_deg: float, vfov_deg: float,
                      label: str, dem: _TerrainDEM | None = None,
                      offset_x: float = 0.0, offset_z: float = 0.0) -> int:
    im = Image.open(img_p).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    W, H = im.size
    cx, cy = W * 0.5, H * 0.5
    f = (H * 0.5) / math.tan(math.radians(vfov_deg * 0.5))

    h = math.radians(heading_deg)
    p = math.radians(pitch_deg)
    # Forward in Godot (X=East, Y=Up, Z=South)
    fx, fy, fz = math.sin(h) * math.cos(p), math.sin(p), -math.cos(h) * math.cos(p)
    # Right = forward x world_up(0,1,0) = (-fz, 0, fx) normalized
    rl = math.hypot(-fz, fx) or 1.0
    rx, ry, rz = -fz / rl, 0.0, fx / rl
    # Camera Up = right x forward
    ux = ry * fz - rz * fy
    uy = rz * fx - rx * fz
    uz = rx * fy - ry * fx

    cam_x, cam_z = cam_xz
    cam_y = (dem.sample(cam_x, cam_z) if dem else 0.0) + eye_h
    drawn = 0
    for ft, ring_xz in polys:
        fill, stroke = FEAT_STYLE.get(ft, ((140, 155, 175, 45), (200, 210, 225, 180)))
        sub_ring = _subdivide_ring(ring_xz, max_seg_m=4.0) if dem else ring_xz
        # Footway sits ~0.12 m above carriageway
        y_bias = 0.12 if ft == 2 else 0.0
        cam_pts: list[tuple[float, float, float]] = []
        for wx, wz in sub_ring:
            px, pz = wx + offset_x, wz + offset_z
            wy = (dem.sample(px, pz) if dem else 0.0) + y_bias
            dx = px - cam_x
            dy = wy - cam_y
            dz = pz - cam_z
            xc = dx * rx + dy * ry + dz * rz
            yc = dx * ux + dy * uy + dz * uz
            zc = dx * fx + dy * fy + dz * fz
            cam_pts.append((xc, yc, zc))
        clipped = _clip_near(cam_pts, z_near=1.5)
        if len(clipped) < 3:
            continue
        if min(p[2] for p in clipped) > 52.0:
            continue
        pix = []
        any_in_view = False
        for xc, yc, zc in clipped:
            u = cx + (xc * f) / zc
            v = cy - (yc * f) / zc
            if -W * 0.2 <= u <= W * 1.2 and -H * 0.2 <= v <= H * 1.2:
                any_in_view = True
            pix.append((u, v))
        if not any_in_view:
            continue
        draw.polygon(pix, fill=fill)
        lw = 2 if W <= 700 else 3
        draw.line(pix + [pix[0]], fill=stroke, width=lw)
        drawn += 1

    # Subtle horizon line
    draw.line([(0, cy), (W, cy)], fill=(255, 255, 255, 75), width=1)
    # Header bar
    bar_h = 24 if W <= 700 else 36
    draw.rectangle([0, 0, W, bar_h], fill=(10, 14, 20, 200))
    draw.text((10, 6 if W <= 700 else 10), label, fill=(240, 246, 252, 255))

    out = Image.alpha_composite(im, overlay).convert("RGB")
    out.save(out_p)
    return drawn


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--flat", action="store_true", help="Disable 3D terrain_heights.bin draping (use flat ground plane)")
    ap.add_argument("--offset-east-m", type=float, default=0.0, help="Calibration offset (+East meters) applied to CSDI polygons")
    ap.add_argument("--offset-north-m", type=float, default=0.0, help="Calibration offset (+North meters) applied to CSDI polygons")
    ap.add_argument("--heading-offset-deg", type=float, default=0.0, help="Calibration heading delta (degrees)")
    args = ap.parse_args()

    base = ROOT / "captures/facade_review" / args.block
    shots_p = base / "streetview_shots.json"
    gj_p = ROOT / "tools/source/city/csdi" / args.block / "hyd_pavement_polygons.geojson"
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    dem = None if args.flat else _TerrainDEM(dist_data["terrain"])
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    def ll_to_xz(lat: float, lon: float) -> tuple[float, float]:
        return (lon - lon0) * mx, -(lat - lat0) * mz

    gj = json.loads(gj_p.read_text(encoding="utf-8"))
    polys: list[tuple[int, list]] = []
    for f in gj.get("features", []):
        ft = int((f.get("properties") or {}).get("FEAT_TYPE") or 0)
        geom = f.get("geometry") or {}
        if geom.get("type") == "Polygon":
            rings = geom.get("coordinates", [])[:1]
        elif geom.get("type") == "MultiPolygon":
            rings = [p[0] for p in geom.get("coordinates", []) if p]
        else:
            continue
        for ring in rings:
            ring_xz = [ll_to_xz(float(c[1]), float(c[0])) for c in ring]
            if len(ring_xz) >= 3:
                polys.append((ft, ring_xz))

    shots = json.loads(shots_p.read_text(encoding="utf-8"))["shots"]
    out_dir = base / "csdi_overlay_imgs"
    out_dir.mkdir(parents=True, exist_ok=True)

    cards = ""
    for s in shots:
        sid = s["id"]
        label = s.get("label", sid)
        lat, lon = float(s["lat"]), float(s["lon"])
        hdg = float(s.get("heading", 0.0))
        pitch = float(s.get("pitch", 0.0))
        vfov = float(s.get("fov", 65.0))
        eye_h = float(s.get("eye_height_m", 2.5))
        cam_xz = ll_to_xz(lat, lon)

        gsv_src = ROOT / s["ref_image"]
        game_src = base / "streetview_matched" / f"{sid}_game.png"
        if not gsv_src.exists() or not game_src.exists():
            print(f"SKIP {sid}: missing src ({gsv_src.exists()}, {game_src.exists()})")
            continue

        gsv_out = out_dir / f"{sid}_gsv_overlay.png"
        game_out = out_dir / f"{sid}_game_overlay.png"
        n_gsv = _project_and_draw(
            gsv_src, gsv_out, polys, cam_xz, eye_h, hdg + args.heading_offset_deg, pitch, vfov,
            f"GSV + CSDI (3D DEM) | {sid} | h={hdg:.0f}deg",
            dem=dem, offset_x=args.offset_east_m, offset_z=-args.offset_north_m,
        )
        n_game = _project_and_draw(
            game_src, game_out, polys, cam_xz, eye_h, hdg + args.heading_offset_deg, pitch, vfov,
            f"In-Game + CSDI (3D DEM) | {sid} | h={hdg:.0f}deg",
            dem=dem, offset_x=args.offset_east_m, offset_z=-args.offset_north_m,
        )
        print(f"OVERLAY {sid}: gsv={n_gsv} polys, game={n_game} polys")

        cards += f"""
  <section class="card">
    <div class="head">
      <h2>{html_lib.escape(label)}</h2>
      <span class="meta">{lat:.6f}, {lon:.6f} &middot; heading {hdg:.1f}&deg; &middot; pitch {pitch:.0f}&deg; &middot; vfov {vfov:.0f}&deg; &middot; eye_h {eye_h:.1f} m &middot; {html_lib.escape(s.get('capture_date',''))}</span>
    </div>
    <div class="pair">
      <figure class="gsv">
        <img src="csdi_overlay_imgs/{sid}_gsv_overlay.png" alt="GSV CSDI overlay {sid}">
        <figcaption><b>Google Street View + Official CSDI Polygons</b> ({n_gsv} polygons projected)</figcaption>
      </figure>
      <figure class="game">
        <img src="csdi_overlay_imgs/{sid}_game_overlay.png" alt="In-game CSDI overlay {sid}">
        <figcaption><b>Matched In-Game Render + Official CSDI Polygons</b> ({n_game} polygons projected)</figcaption>
      </figure>
    </div>
  </section>
"""

    report_p = base / "csdi_streetview_game_overlay.html"
    report_p.write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{args.block} — CSDI Carriageway &amp; Sidewalk Overlay (Street View vs In-Game)</title>
<style>
  body {{ margin:0; padding:28px 22px 60px; background:#0f1318; color:#e6ecf2; font:14px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }}
  .wrap {{ max-width:1280px; margin:0 auto; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .sub {{ color:#98a6b5; margin:0 0 18px; font-size:13px; }}
  .legend {{ display:flex; gap:18px; flex-wrap:wrap; background:#161c24; border:1px solid #2a3340; border-radius:8px; padding:10px 14px; margin-bottom:20px; font-size:13px; }}
  .dot {{ display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px; }}
  .card {{ background:#161c24; border:1px solid #2a3340; border-radius:10px; padding:16px 18px; margin-bottom:20px; }}
  .head h2 {{ margin:0 0 3px; font-size:18px; }}
  .meta {{ color:#8eb4dc; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; }}
  .pair {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-top:12px; }}
  figure {{ margin:0; background:#0b0e12; border:1px solid #2a3340; border-radius:6px; overflow:hidden; }}
  figure.gsv {{ border-color:rgba(90,176,255,0.55); }}
  figure.game {{ border-color:rgba(62,207,142,0.55); }}
  img {{ display:block; width:100%; height:auto; }}
  figcaption {{ padding:7px 10px; font-size:12px; color:#b8c7d6; border-top:1px solid #2a3340; }}
  code {{ background:rgba(255,255,255,0.06); padding:1px 4px; border-radius:3px; color:#cde3ff; }}
  @media (max-width:900px) {{ .pair {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{args.block} — Official CSDI Carriageway &amp; Sidewalk Overlay</h1>
  <p class="sub">Generated by <code>tools/city/facades/overlay_csdi_on_streetview.py</code>. Official Hong Kong Highways Department polygons (<code>hyd_rcd_1632210918434_60749</code>) projected onto flat ground (<code>eye_height=2.5 m</code>, exact heading/pitch/FOV) over both Google Street View and matched Godot renders. Note: on steep hillside slopes, flat-ground projection drifts slightly vertically — horizontal left/right kerb alignment still reveals exact road/sidewalk mismatch.</p>
  <div class="legend">
    <span><i class="dot" style="background:rgba(45,130,255,0.6);border:1px solid #69b9ff;"></i>Carriageway (FEAT_TYPE=1)</span>
    <span><i class="dot" style="background:rgba(40,210,120,0.65);border:1px solid #6effaf;"></i>Footway / Sidewalk (FEAT_TYPE=2)</span>
    <span><i class="dot" style="background:rgba(235,170,35,0.65);border:1px solid #ffdc5f;"></i>Side / Back Lane (FEAT_TYPE=6)</span>
  </div>
  {cards}
</div>
</body>
</html>
""", encoding="utf-8")
    print(f"WROTE {report_p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
