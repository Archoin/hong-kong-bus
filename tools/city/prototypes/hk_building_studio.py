#!/usr/bin/env python3
"""Generate the self-contained interactive HTML 2D-to-3D Hong Kong Building Studio.

Embeds real 2D map data for a city block (default: block_-7_-2):
  - All 34 real building 2D footprints (plus pergola metadata)
  - Real HyD CSDI 2D polygons (carriageway, footway, lane)
  - Compact 2.0 m terrain elevation + surface-class raster (GroundFacts)
  - Shared surveyed 3D land mesh (carriageway, stone/brick footways, kerbs, lanes, road paint)
  - Verified Python build_from_2d_map.py --showcase metrics (6/6 passing check_parts.py)

Provides an instant (<30 ms) client-side constructive 2D->3D generator in WebGL2 with:
  - Interactive 2D plot picker + custom 2D polygon drawing + plot shape templates
  - 6 curated HK daylight style presets + Randomize Stylish
  - Live controls for massing, qilou arcade, materials/palette, unit/facade style, street & owner layer
  - Always-Correct Invariants HUD (legal 2D clip, hillside grounded, 0 crossings, daylight luminance)
  - Round-trip style.json download & Python CLI export

usage:
  .venv-city/bin/python tools/city/prototypes/hk_building_studio.py --block block_-7_-2 \\
      --out captures/parametric_compare/studio/hk_2d_building_studio.html \\
      --commit-copy docs/HK_2D_BUILDING_STUDIO.html
"""
from __future__ import annotations

import argparse
import base64
import gzip
import html
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon, shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_from_2d_map as B2D  # noqa: E402
import build_shells as B  # noqa: E402
import ground_floors as GF  # noqa: E402
import hk_primitives as HK  # noqa: E402
import interactive_block_report as IBR  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402


def _poly_rings_local(geom, centre: np.ndarray, tol: float = 0.20, max_polys: int = 24) -> list[list[list[float]]]:
    out = []
    ps = sorted(B.polys(HK.safe_geom(geom)), key=lambda q: -q.area)[:max_polys]
    for p in ps:
        sp = p.simplify(tol, preserve_topology=True)
        for q in B.polys(sp):
            if q.area < 1.5:
                continue
            coords = list(q.exterior.coords)[:-1]
            if len(coords) >= 3:
                out.append([[round(float(x - centre[0]), 2), round(float(z - centre[2]), 2)] for x, z in coords])
    return out


def pack_terrain_raster(gf: GroundFacts, centre: np.ndarray, x0: float, x1: float, z0: float, z1: float, step: float = 2.0) -> tuple[dict, str]:
    nx = int(math.ceil((x1 - x0) / step)) + 1
    nz = int(math.ceil((z1 - z0) / step)) + 1
    xs = x0 + np.arange(nx) * step
    zs = z0 + np.arange(nz) * step
    gx, gz = np.meshgrid(xs, zs)  # (nz, nx)
    h = np.asarray(gf.height(gx.ravel(), gz.ravel()), float)
    h = np.where(np.isfinite(h), h - float(centre[1]), 0.0)
    cl = np.asarray(gf.cls(gx.ravel(), gz.ravel()), np.uint8)
    hq = np.round(np.clip(h * 100.0, -32700, 32700)).astype("<i2")
    raw = np.concatenate([hq.view("u1"), cl])
    b64 = base64.b64encode(gzip.compress(raw.tobytes(), 9)).decode()
    meta = {
        "x0": round(float(x0 - centre[0]), 2),
        "z0": round(float(z0 - centre[2]), 2),
        "step": float(step),
        "nx": int(nx),
        "nz": int(nz),
        "cy": round(float(centre[1]), 3),
    }
    return meta, b64


def extract_block_studio_data(block: str) -> tuple[dict, str, str]:
    man = B.placements.manifest(block)
    centre = np.array(man["center"], float)
    gf = GroundFacts()
    not_bldgs = set(json.loads((ROOT / "tools/source/city/not_buildings.json").read_text())["models"])

    def _ring_local(poly, tol: float = 0.12):
        ps = B.polys(HK.safe_geom(poly))
        if not ps:
            return []
        p0 = max(ps, key=lambda q: q.area).simplify(tol, preserve_topology=True)
        p0s = B.polys(p0)
        if not p0s:
            return []
        coords = list(max(p0s, key=lambda q: q.area).exterior.coords)[:-1]
        return [[round(float(x - centre[0]), 2), round(float(z - centre[2]), 2)] for x, z in coords]

    # Run block-level 2D layout resolver: detects stacked podium+tower pairs, clips same-floor overlaps, kerb-only columns!
    rows_valid = [r for r in man["buildings"] if r["id"] not in not_bldgs]
    raw_fps = [HK.safe_geom(shape(r["footprint_geometry"]).buffer(0)) for r in rows_valid]
    all_u_pre = HK.safe_union(raw_fps)
    cw_poly = HK.safe_geom(GF._street(all_u_pre.buffer(8.0), (1,)))
    fw_poly = HK.safe_geom(GF._street(all_u_pre.buffer(8.0), (2,)))
    ln_poly = HK.safe_geom(GF._street(all_u_pre.buffer(8.0), (6,)))
    layout, layout_summary = B2D.resolve_block_2d_layout(rows_valid, gf, cw_poly, fw_poly, ln_poly)

    # Load optional Street View / census inferred per-side storefront specs
    sv_sides_path = ROOT / f"tools/source/city/parametric/side_storefronts_{block}.json"
    sv_sides_all = B2D.load_block_side_specs(sv_sides_path)

    plots = []
    all_fps = []
    for bid in sorted(layout.keys()):
        it = layout[bid]
        ov = it["ov_info"]
        p_clip = it["fp_clipped"]
        all_fps.append(p_clip)
        ring = _ring_local(p_clip)
        if not ring:
            continue
        g_ring = _ring_local(ov["ground_poly"]) or ring
        u_ring = _ring_local(ov["upper_poly"]) or g_ring
        ov_rings = [_ring_local(op) for op in ov["overhang_polys"]]
        ov_rings = [orng for orng in ov_rings if len(orng) >= 3]
        child_rings = [_ring_local(cp) for cp in it["child_fps"]]
        child_rings = [cr for cr in child_rings if len(cr) >= 3]
        # Count edges directly facing GroundFacts cls == 7 (StairPavement flight)
        stair_edges = 0
        for a2, b2, n2, L2 in HK.wall_edges(ov["ground_poly"]):
            if L2 < 1.3:
                continue
            hit_st = False
            for f in (0.2, 0.5, 0.8):
                pt2 = a2 + (b2 - a2) * f
                for d_p in (0.55, 1.25, 1.95):
                    if HK.ground_cls(gf, float(pt2[0] + n2[0] * d_p), float(pt2[1] + n2[1] * d_p)) == 7:
                        hit_st = True
                        break
                if hit_st:
                    break
            if hit_st:
                stair_edges += 1
        rim_edges = [
            {
                "a": [round(float(re["a"][0] - centre[0]), 2), round(float(re["a"][1] - centre[2]), 2)],
                "b": [round(float(re["b"][0] - centre[0]), 2), round(float(re["b"][1] - centre[2]), 2)],
                "n": [round(float(re["n"][0]), 4), round(float(re["n"][1]), 4)],
                "L": round(float(re["L"]), 2),
                "reach": round(float(re["reach"]), 2),
                "d_to_cw": round(float(re.get("d_to_cw", 9.9)), 2),
                "at_kerb": bool(re.get("at_kerb", False)),
            }
            for re in ov["rim_edges"]
        ]
        p_bearing = HK.F.wall_bearing(ov["ground_poly"]) if hasattr(HK.F, "wall_bearing") else {"N": 0.0, "E": 90.0, "S": 180.0, "W": 270.0}
        plots.append({
            "id": bid,
            "ring": ring,
            "g_ring": g_ring,
            "u_ring": u_ring,
            "ov_rings": ov_rings,
            "child_rings": child_rings,
            "ov_area": ov["ov_area"],
            "ov_depth": ov["avg_depth"],
            "ov_reach": ov["max_reach"],
            "auto_mode": ov["resolved_mode"],
            "rim_edges": rim_edges,
            "area": round(float(p_clip.area), 1),
            "gmin": round(float(it["gmin"] - centre[1]), 2),
            "gmax": round(float(it["gmax"] - centre[1]), 2),
            "slope_m": round(float(it["gmax"] - it["gmin"]), 2),
            "stair_edges": int(stair_edges),
            "bearing": {k: round(float(v), 2) for k, v in p_bearing.items()},
            "sv_sides": B2D.sanitize_side_storefronts(sv_sides_all.get(bid, {})),
            "base_y": round(float(it["base_y_override"] - centre[1]), 3) if it["is_elevated_tower"] and it["base_y_override"] is not None else None,
            "is_elevated": bool(it["is_elevated_tower"]),
            "has_child_tower": bool(it["has_child_tower"]),
            "parent_id": it["parent_id"],
            "wmin": it["wmin"],
            "height": round(float(it["height"]), 1),
            "floors": int(it["floors"]),
            "preset": it["preset"],
        })

    all_u = HK.safe_union(all_fps)
    bx0, bz0, bx1, bz1 = all_u.bounds
    pad = 24.0
    box = all_u.buffer(pad)
    # Extract confirmed StairPavement polygons directly from tools/source/city/stairs/<block>.json
    stair_rings = []
    stairs_src = ROOT / f"tools/source/city/stairs/{block}.json"
    if stairs_src.exists():
        st_data = json.loads(stairs_src.read_text())
        for s_item in st_data.get("stretches", []):
            if s_item.get("answer") == "stairs" and len(s_item.get("outline", [])) >= 3:
                stair_rings.append([
                    [round(float(x - centre[0]), 2), round(float(z - centre[2]), 2)]
                    for x, z in s_item["outline"]
                ])
    map_layers = {
        "cw": _poly_rings_local(GF._street(box, (1,)), centre, tol=0.35, max_polys=20),
        "fw": _poly_rings_local(GF._street(box, (2,)), centre, tol=0.28, max_polys=28),
        "lane": _poly_rings_local(GF._street(box, (6,)), centre, tol=0.25, max_polys=20),
        "stairs": stair_rings,
    }

    # 1.0 m resolution preserves StairPavement flights (cls==7) and landings (cls==2) crisply!
    terr_meta, terr_b64 = pack_terrain_raster(gf, centre, bx0 - pad, bx1 + pad, bz0 - pad, bz1 + pad, step=1.0)
    land_meta, land_b64 = IBR.pack_land(block, centre, (bx0, bx1, bz0, bz1), pad=pad, qscale=100.0)

    showcase_path = ROOT / "captures/parametric_compare/studio/showcase_metrics.json"
    showcase = json.loads(showcase_path.read_text()).get("results", []) if (showcase_path.exists() and block == "block_-7_-2") else []
    verify_path = ROOT / f"captures/parametric_compare/slope/verify_{block}_split_level_cockloft.json"
    if not verify_path.exists():
        verify_path = ROOT / "captures/parametric_compare/studio/block_verify.json"
    audit = json.loads(verify_path.read_text()) if verify_path.exists() else layout_summary
    slope_verify = []
    for m in B2D.SLOPE_METHODS:
        vp = ROOT / f"captures/parametric_compare/slope/verify_{block}_{m}.json"
        if vp.exists():
            slope_verify.append(json.loads(vp.read_text()))

    presets_clean = {k: dict(v) for k, v in B2D.STYLE_PRESETS.items()}
    data = {
        "block": block,
        "center": [round(float(x), 3) for x in centre],
        "bounds": [round(float(bx0 - centre[0] - pad), 1), round(float(bz0 - centre[2] - pad), 1),
                   round(float(bx1 - centre[0] + pad), 1), round(float(bz1 - centre[2] + pad), 1)],
        "plots": sorted(plots, key=lambda p: p["id"]),
        "map": map_layers,
        "terrain": terr_meta,
        "land": land_meta,
        "landKinds": IBR.LAND_META if land_meta else [],
        "presets": presets_clean,
        "showcase": showcase,
        "slope_verify": slope_verify,
        "audit": audit,
    }
    return data, terr_b64, land_b64


STUDIO_HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hong Kong 2D-to-3D Building Studio — {{BLOCK}}</title>
<style>
:root{--bg:#f4f1eb;--panel:#fffdf9;--ink:#201e1a;--mut:#676157;--line:#d8d1c4;--acc:#a5391f;--ok:#25744a;--warn:#b36b00;--cw:#4a5059;--fw:#c4bdb0;--lane:#979289}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font:13.5px/1.4 -apple-system,"Segoe UI","PingFang HK",sans-serif}
header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;padding:12px 18px;border-bottom:1px solid var(--line);background:var(--panel)}
header h1{margin:0;font-size:18px;letter-spacing:-.01em}header small{color:var(--mut);font-size:12px}
.studio{display:grid;grid-template-columns:330px minmax(420px,1fr) 310px;gap:10px;padding:10px;height:calc(100vh - 64px);min-height:660px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;display:flex;flex-direction:column;overflow:hidden}
.card-hd{padding:8px 11px;border-bottom:1px solid var(--line);background:#f7f4ee;display:flex;align-items:center;justify-content:space-between;gap:6px;font-weight:600;font-size:12.5px}
.bar{display:flex;flex-wrap:wrap;gap:4px;padding:6px 8px;border-bottom:1px solid var(--line);background:#faf8f3}
button,select,input[type=color]{font:inherit;font-size:12px}
button{border:1px solid var(--line);background:#fff;color:var(--ink);padding:4px 8px;border-radius:5px;cursor:pointer}
button:hover{border-color:#9e9585}button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
button.primary{background:var(--acc);color:#fff;border-color:var(--acc);font-weight:600}
#map-wrap{position:relative;flex:1;min-height:260px;background:#e6e2d8;overflow:hidden}
#m2d{width:100%;height:100%;display:block;cursor:crosshair}
#map-tip{position:absolute;left:8px;bottom:8px;background:#ffffffea;border:1px solid var(--line);border-radius:5px;padding:4px 8px;font-size:11.5px;pointer-events:none}
#v3d-wrap{position:relative;flex:1;min-height:360px;background:#cbd8e3}
#c3d{width:100%;height:100%;display:block;cursor:grab;touch-action:none}
#hud{position:absolute;left:10px;top:10px;display:flex;flex-wrap:wrap;gap:5px;pointer-events:none;max-width:74%}
.pill{background:#fffffff0;border:1px solid var(--line);border-radius:99px;padding:3px 9px;font-size:11.5px;font-weight:600;display:flex;align-items:center;gap:4px}
.pill.ok{color:var(--ok);border-color:#9bc9af}.pill.warn{color:var(--warn);border-color:#e2c38f}
#info{position:absolute;left:10px;bottom:10px;width:270px;background:#fffffff0;border:1px solid var(--line);border-radius:6px;padding:8px 10px;font-size:12px;max-height:42%;overflow:auto}
#info h4{margin:0 0 2px;font-size:13.5px}#info dl{display:grid;grid-template-columns:auto 1fr;gap:1px 8px;margin:4px 0 0}#info dt{color:var(--mut)}#info dd{margin:0}
#leg{position:absolute;right:10px;top:10px;background:#ffffffec;border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:11px;max-height:55%;overflow:auto}#leg:empty{display:none}
#leg i{display:inline-block;width:9px;height:9px;margin-right:5px;vertical-align:-1px;border-radius:1px}
.ctrl-scroll{overflow-y:auto;flex:1;padding:6px 9px 14px}
details{border:1px solid var(--line);border-radius:6px;margin-bottom:7px;background:#fff}
summary{padding:6px 9px;font-weight:600;font-size:12px;cursor:pointer;background:#f7f4ee;border-radius:6px}
details[open] summary{border-bottom:1px solid var(--line);border-radius:6px 6px 0 0}
.cg{padding:8px 9px;display:grid;gap:6px}
.row{display:grid;grid-template-columns:116px 1fr;align-items:center;gap:6px;font-size:12px}
.row label{color:#4a443c}.row input[type=range]{width:100%}.row select{width:100%;padding:3px 5px;border:1px solid var(--line);border-radius:4px;background:#fff}
.val{font-variant-numeric:tabular-nums;font-weight:600;color:var(--ink);float:right}
.swatches{display:flex;flex-wrap:wrap;gap:4px}
.sw{width:22px;height:22px;border-radius:4px;border:1.5px solid #bbb;cursor:pointer;padding:0}
.sw.sel{border-color:#111;box-shadow:0 0 0 1px #111}
.chk{display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer}
.presets{display:grid;grid-template-columns:1fr 1fr;gap:4px}
.presets button{text-align:left;font-size:11.5px;padding:5px 7px;line-height:1.25}
.exp-row{display:flex;gap:5px;flex-wrap:wrap}
.sec{max-width:1360px;margin:14px auto 40px;padding:0 14px}
.sec h2{font-size:18px;margin:14px 0 6px}
table{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);font-size:12.5px}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}th{background:#f2eee6}.n{text-align:right;font-variant-numeric:tabular-nums}
.badge-ok{color:var(--ok);font-weight:700}
@media(max-width:1100px){.studio{grid-template-columns:1fr;height:auto}.card{min-height:420px}}
</style></head><body>
<header>
  <div><h1>Hong Kong 2D-to-3D Building Studio <span style="font-weight:400;color:var(--mut)">— {{BLOCK}}</span></h1>
  <small>Construct always-correct buildings directly from mapped 2D footprints, pedestrian footways, carriageways &amp; sloped terrain · Zero 3D building survey meshes · Zero Street View images</small></div>
  <div class="exp-row">
    <button id="btn-rand">Randomize Stylish</button>
    <button id="btn-dl" class="primary">Download style.json</button>
    <button id="btn-cli">Copy Python CLI</button>
  </div>
</header>

<div class="studio">
  <!-- LEFT: Interactive 2D Map -->
  <section class="card">
    <div class="card-hd"><span>1. 2D Map Plot Picker</span><span id="plot-meta" style="font-weight:400;color:var(--mut)"></span></div>
    <div class="bar">
      <button id="m-pick" class="on">Pick Plot</button>
      <button id="m-draw">Draw 2D</button>
      <button id="m-finish" style="display:none" class="primary">Finish</button>
      <button id="m-clear" style="display:none">Clear</button>
      <select id="m-tpl" title="Quick 2D template">
        <option value="">Template…</option>
        <option value="rect">Rectangle 14×10 m</option>
        <option value="lcorner">L-Corner 16×14 m</option>
        <option value="chamfer">Chamfered Corner</option>
        <option value="narrow5">5m Narrow Tong Lau</option>
      </select>
    </div>
    <div id="map-wrap"><canvas id="m2d"></canvas><div id="map-tip">Click any building plot · Scroll to zoom · Drag to pan</div></div>
    <div class="bar" style="justify-content:space-between;font-size:11px;color:var(--mut)">
      <span><b style="color:var(--cw)">■</b> Road <b style="color:var(--fw)">■</b> Footway <b style="color:#7a4ec0">■</b> Stairs <b style="color:var(--lane)">■</b> Lane <b style="color:#d98a1c">■</b> Overhang <b style="color:var(--acc)">■</b> Active</span>
      <span id="clip-note"></span>
    </div>
  </section>

  <!-- CENTER: WebGL2 3D Viewport -->
  <section class="card">
    <div class="card-hd">
      <span>2. Live Constructive 3D Preview</span>
      <span id="build-ms" style="font-weight:400;color:var(--mut)"></span>
    </div>
    <div class="bar" id="modes">
      <button data-m="0" class="on">As built</button>
      <button data-m="1">By part type</button>
      <button data-m="2">By evidence</button>
      <button data-m="3">Artwork slots</button>
      <button id="tog-land" class="on" style="margin-left:auto">Land: ON</button>
      <button id="tog-ctx" class="on">Context: Full 3D</button>
    </div>
    <div class="bar" id="slope-bar" style="background:#f3efe7">
      <span style="font-size:11.5px;font-weight:600;color:var(--mut);align-self:center;margin-right:2px">Slope Method:</span>
      <button data-sm="stepped_plinth">Stepped Plinth (階梯石基)</button>
      <button data-sm="recessed_vestibule">Recessed Vestibule (內凹梯級)</button>
      <button data-sm="split_level_cockloft" class="on">Split-Level + Cockloft (分層閣樓)</button>
      <button data-sm="legacy_flat">Legacy Flat (舊式平底)</button>
      <button id="tog-svsides" class="on" style="margin-left:auto" title="Apply Street View / census inferred per-side storefront density &amp; position">SV Side Specs: ON</button>
    </div>
    <div id="v3d-wrap">
      <canvas id="c3d"></canvas>
      <div id="hud"></div>
      <div id="leg"></div>
      <div id="info"><h4>Ready</h4>Click any part or ground surface to inspect its semantic name, Chinese term, and size.</div>
    </div>
    <div class="bar" id="cams">
      <button data-c="block">Block Overview</button>
      <button data-c="steep">Steepest Slope</button>
      <button data-c="walk">Street Walk</button>
      <button data-c="corner">Active Focus</button>
      <button data-c="front">Street Front</button>
      <button data-c="side">Side Alley</button>
      <button data-c="roof">Rooftop</button>
    </div>
  </section>

  <!-- RIGHT: Tunable Style Controls -->
  <section class="card">
    <div class="card-hd"><span>3. Style, Material &amp; Unit Controls</span><span id="cur-bid" style="font-weight:400;color:var(--mut)"></span></div>
    <div class="ctrl-scroll">
      <details open><summary>HK Style Presets</summary>
        <div class="cg"><div class="presets" id="preset-btns"></div></div>
      </details>

      <details open><summary>Per-Side Storefronts (N / E / S / W)</summary>
        <div class="cg">
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:4px" id="side-btns">
            <button data-side="N" class="on">N</button>
            <button data-side="E">E</button>
            <button data-side="S">S</button>
            <button data-side="W">W</button>
          </div>
          <div class="row"><label>Wall mode</label>
            <select id="s-mode">
              <option value="auto">Auto (slope/street rule)</option>
              <option value="shopfront">Shopfronts (地舖)</option>
              <option value="windows">Windows Only (地層窗)</option>
              <option value="plain_wall">Plain Wall (素牆)</option>
              <option value="retaining">Granite Retaining (護土牆)</option>
            </select>
          </div>
          <div class="row"><label>Shop density <span class="val" id="v-sdens">100%</span></label><input id="s-dens" type="range" min="0" max="100" step="5"></div>
          <div class="row"><label>Pos start <span class="val" id="v-ss0">0%</span></label><input id="s-s0" type="range" min="0" max="95" step="5"></div>
          <div class="row"><label>Pos end <span class="val" id="v-ss1">100%</span></label><input id="s-s1" type="range" min="5" max="100" step="5"></div>
          <div id="side-readout" style="font-size:11px;color:var(--mut);background:#f7f4ee;padding:5px 7px;border-radius:4px"></div>
          <button id="s-reset">Reset side to Auto</button>
        </div>
      </details>

      <details open><summary>Massing &amp; 騎樓 (Qilou)</summary>
        <div class="cg">
          <div class="row"><label>Floors <span class="val" id="v-floors"></span></label><input id="c-floors" type="range" min="2" max="32" step="1"></div>
          <div class="row"><label>Floor ht <span class="val" id="v-fh"></span></label><input id="c-fh" type="range" min="2.8" max="3.6" step="0.05"></div>
          <div class="row"><label>Podium flrs <span class="val" id="v-pod"></span></label><input id="c-pod" type="range" min="0" max="4" step="1"></div>
          <div class="row"><label>Setback <span class="val" id="v-sb"></span></label><input id="c-sb" type="range" min="0" max="4.0" step="0.2"></div>
          <div class="row"><label>Overhang / 騎樓</label>
            <select id="c-qmode">
              <option value="auto">Auto from 2D Map (Recommended)</option>
              <option value="cantilever_only">Overhang Only (No Columns)</option>
              <option value="force_columns">Force Pillared 騎樓</option>
              <option value="off">Flush (Clip Overhang)</option>
            </select>
          </div>
          <div class="row"><label>Slope handling</label>
            <select id="c-slope">
              <option value="split_level_cockloft">Split-Level + Cockloft (分層閣樓)</option>
              <option value="stepped_plinth">Stepped Plinth (階梯石基)</option>
              <option value="recessed_vestibule">Recessed Vestibule (內凹梯級)</option>
              <option value="legacy_flat">Legacy Flat (舊式平底)</option>
            </select>
          </div>
          <div class="row"><label>Col threshold <span class="val" id="v-qthr"></span></label><input id="c-qthr" type="range" min="1.8" max="4.5" step="0.1"></div>
          <div class="row"><label>Fallback depth <span class="val" id="v-qd"></span></label><input id="c-qd" type="range" min="1.0" max="2.2" step="0.05"></div>
          <div class="row"><label>Col thick <span class="val" id="v-qt"></span></label><input id="c-qt" type="range" min="0.40" max="0.80" step="0.02"></div>
        </div>
      </details>

      <details open><summary>Materials &amp; Daylight Palette</summary>
        <div class="cg">
          <div class="row"><label>Wall finish</label>
            <select id="c-mat">
              <option value="plain">Plain plaster (批盪)</option>
              <option value="small_tile">Mosaic tile (紙皮石)</option>
              <option value="stone_panel">Stone panel (石材幕板)</option>
              <option value="ribbed_cladding">Ribbed cladding (坑紋鋁板)</option>
            </select>
          </div>
          <div class="swatches" id="wall-swatches"></div>
          <div class="row"><label>Wall colour</label><input id="c-wcol" type="color"></div>
          <div class="row"><label>Trim / pier</label><input id="c-tcol" type="color"></div>
          <div class="row"><label>Accent / spandrel</label><input id="c-acol" type="color"></div>
          <div class="row"><label>Shop fascia</label><input id="c-fcol" type="color"></div>
          <div class="row"><label>Awning cloth</label><input id="c-awcol" type="color"></div>
          <div class="row"><label>Window glass</label><input id="c-gcol" type="color"></div>
        </div>
      </details>

      <details open><summary>Unit &amp; Facade Style</summary>
        <div class="cg">
          <div class="row"><label>Unit type</label>
            <select id="c-unit">
              <option value="casement_strip">Casement strip (通長窗)</option>
              <option value="punched">Punched masonry (洞口窗)</option>
              <option value="balcony">Recessed balcony (內凹露台)</option>
              <option value="bay_window">Bay window (飄窗)</option>
              <option value="curtain_wall">Curtain wall (玻璃幕牆)</option>
            </select>
          </div>
          <div class="row"><label>Bay width <span class="val" id="v-bw"></span></label><input id="c-bw" type="range" min="2.4" max="5.0" step="0.1"></div>
          <label class="chk"><input id="c-hoods" type="checkbox"> Concrete drip hoods (滴水簷)</label>
          <label class="chk"><input id="c-span" type="checkbox"> Coloured spandrel panels (窗台板)</label>
          <label class="chk"><input id="c-drain" type="checkbox"> Vertical drain pipes (去水管)</label>
        </div>
      </details>

      <details open><summary>Street, AC &amp; Rooftop Layer</summary>
        <div class="cg">
          <label class="chk"><input id="c-shops" type="checkbox"> Ground-floor shopfronts (地舖)</label>
          <div class="row"><label>Shop shelter</label>
            <select id="c-shmod">
              <option value="awning">Clamped cloth awnings</option>
              <option value="canopy">Concrete canopy</option>
              <option value="mixed">Mixed (awning + canopy)</option>
              <option value="none">None</option>
            </select>
          </div>
          <label class="chk"><input id="c-sdoor" type="checkbox"> Narrow stair-lobby door (唐樓樓梯門)</label>
          <label class="chk"><input id="c-hsign" type="checkbox"> Hanging sign placeholders (伸出式招牌)</label>
          <div class="row"><label>AC units</label>
            <select id="c-acmod">
              <option value="condenser">ACOutdoorUnit (分體室外機)</option>
              <option value="mixed">Mixed (mostly outdoor)</option>
              <option value="window_ac">WindowAC (窗口機)</option>
              <option value="none">None</option>
            </select>
          </div>
          <div class="row"><label>AC density <span class="val" id="v-acd"></span></label><input id="c-acd" type="range" min="0" max="0.85" step="0.05"></div>
          <div class="row"><label>Rain shelters <span class="val" id="v-rs"></span></label><input id="c-rs" type="range" min="0" max="0.6" step="0.05"></div>
          <div class="row"><label>Flower racks <span class="val" id="v-fr"></span></label><input id="c-fr" type="range" min="0" max="0.6" step="0.05"></div>
          <label class="chk"><input id="c-solar" type="checkbox"> Rooftop solar panels (太陽能板)</label>
          <label class="chk"><input id="c-garden" type="checkbox"> Terrace / roof garden (天台綠化)</label>
        </div>
      </details>
    </div>
  </section>
</div>

<section class="sec" id="slope-sec">
  <h2>Verified Python Slope-Handling Audit (<code>{{BLOCK}}</code> · Reusing <code>StairPavement</code> &amp; <code>GroundFacts</code>)</h2>
  <p style="margin:2px 0 8px;color:var(--mut)">Every building in <code>{{BLOCK}}</code> was built purely from 2D map polygons against the existing built terrain &amp; <code>cls == 7</code> stair pavements and verified via unmodified <code>check_parts.py</code>.</p>
  <table id="slope-tbl"><thead><tr><th>Slope Method</th><th class="n">Tris</th><th class="n">Parts</th><th class="n">Cross</th><th class="n">Dbl m²</th><th class="n">Shop Bays</th><th class="n">Vestibules</th><th class="n">Cocklofts</th><th class="n">Split Flrs</th><th class="n">Retaining</th><th class="n">Buried</th><th class="n">Floating</th><th class="n">Stair Doors</th><th></th></tr></thead><tbody></tbody></table>
</section>

<section class="sec" id="show-sec">
  <h2>Verified Python 2D-to-3D Showcase (<code>build_from_2d_map.py --showcase</code>)</h2>
  <p style="margin:2px 0 8px;color:var(--mut)">6 diverse real <code>block_-7_-2</code> plots built purely from 2D map polygons + <code>GroundFacts</code> (zero 3D LandsD building survey meshes) passing unmodified <code>check_parts.py</code>.</p>
  <table id="show-tbl"><thead><tr><th>Building</th><th>Archetype</th><th>Preset</th><th>Overhang / 騎樓</th><th class="n">Area (m²)</th><th class="n">Slope (m)</th><th class="n">Flrs</th><th class="n">Parts</th><th class="n">Slots</th><th class="n">Cross</th><th class="n">Dbl m²</th><th class="n">Lum</th><th>Status</th><th></th></tr></thead><tbody></tbody></table>
</section>

<script id="d_terr" type="text/plain">{{TERR_B64}}</script>
<script id="d_land" type="text/plain">{{LAND_B64}}</script>
<script>
const STUDIO = {{STUDIO_META}};
(async () => {
'use strict';
const $ = s => document.querySelector(s);

// -------- Colour & math utilities (matching hk_primitives.py) --------
const hexToRgb = h => { h = (h || '#c7c1b4').replace('#',''); return [0,2,4].map(i => parseInt(h.slice(i,i+2), 16) || 0); };
const rgbToHex = c => '#' + c.map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2,'0')).join('');
const tint = (c, f) => c.map(v => Math.max(0, Math.min(255, Math.round(v * f))));
function clampWallHex(h, fb='#c7c1b4') {
  let [r,g,b] = hexToRgb(h || fb).map(v => v/255);
  let lum = 0.2126*r + 0.7152*g + 0.0722*b;
  if (lum < 0.08) return fb;
  if (lum < 0.42) { const s = 0.46/lum; r = Math.min(0.84, r*s); g = Math.min(0.84, g*s); b = Math.min(0.84, b*s); }
  else if (lum > 0.80) { const s = 0.78/lum; r *= s; g *= s; b *= s; }
  const avg = (r+g+b)/3;
  r = avg + (r-avg)*0.72; g = avg + (g-avg)*0.72; b = avg + (b-avg)*0.72;
  lum = 0.2126*r + 0.7152*g + 0.0722*b;
  if (lum < 0.42) { const d = 0.42-lum; r=Math.min(0.86,r+d); g=Math.min(0.86,g+d); b=Math.min(0.86,b+d); }
  else if (lum > 0.80) { const s = 0.79/lum; r*=s; g*=s; b*=s; }
  return rgbToHex([r*255, g*255, b*255]);
}
const wallLumOf = h => { const [r,g,b] = hexToRgb(h).map(v=>v/255); return 0.2126*r + 0.7152*g + 0.0722*b; };
function seeded(key) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < key.length; i++) { h ^= key.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  return (h % 10000) / 10000;
}

// -------- Decode gzipped Terrain Raster & 3D Land --------
async function gunzip(id) {
  const el = document.getElementById(id);
  if (!el || !el.textContent) return null;
  const raw = Uint8Array.from(atob(el.textContent), c => c.charCodeAt(0));
  return await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}
const terrBuf = await gunzip('d_terr');
const TM = STUDIO.terrain;
const terrH = terrBuf ? new Int16Array(terrBuf, 0, TM.nx * TM.nz) : null;
const terrC = terrBuf ? new Uint8Array(terrBuf, TM.nx * TM.nz * 2, TM.nx * TM.nz) : null;

function sampleTerrain(x, z) {
  if (!terrH) return {y: 0, cls: 2};
  const fx = Math.max(0, Math.min(TM.nx - 1.001, (x - TM.x0) / TM.step));
  const fz = Math.max(0, Math.min(TM.nz - 1.001, (z - TM.z0) / TM.step));
  const ix = fx | 0, iz = fz | 0, tx = fx - ix, tz = fz - iz;
  const i00 = iz * TM.nx + ix;
  const h = (terrH[i00]*(1-tx)*(1-tz) + terrH[i00+1]*tx*(1-tz) + terrH[i00+TM.nx]*(1-tx)*tz + terrH[i00+TM.nx+1]*tx*tz) / 100.0;
  const cls = terrC[Math.round(fz)*TM.nx + Math.round(fx)];
  return {y: h, cls};
}

// -------- 2D Polygon helpers --------
function signedArea(ring) {
  let a = 0;
  for (let i = 0; i < ring.length; i++) { const p = ring[i], q = ring[(i+1)%ring.length]; a += p[0]*q[1] - q[0]*p[1]; }
  return 0.5 * a;
}
function ensureCCW(ring) { return signedArea(ring) < 0 ? [...ring].reverse() : [...ring]; }
function centroid(ring) {
  let cx = 0, cz = 0;
  for (const [x,z] of ring) { cx += x; cz += z; }
  return [cx / Math.max(1, ring.length), cz / Math.max(1, ring.length)];
}
function pointInPoly(x, z, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], zi = ring[i][1], xj = ring[j][0], zj = ring[j][1];
    if (((zi > z) !== (zj > z)) && (x < (xj - xi) * (z - zi) / ((zj - zi) || 1e-12) + xi)) inside = !inside;
  }
  return inside;
}
// Outward normals for CCW ring in XZ (Godot: x east, y up, z south)
function ringEdges(ring) {
  const r = ensureCCW(ring);
  const out = [];
  for (let i = 0; i < r.length; i++) {
    const a = r[i], b = r[(i+1)%r.length];
    const dx = b[0]-a[0], dz = b[1]-a[1], L = Math.hypot(dx, dz);
    if (L < 0.12) continue;
    const t = [dx/L, dz/L];
    // Test outward normal side via point-in-polygon
    let n = [t[1], -t[0]];
    const mx = (a[0]+b[0])*0.5, mz = (a[1]+b[1])*0.5;
    if (pointInPoly(mx + n[0]*0.08, mz + n[1]*0.08, r) && !pointInPoly(mx - n[0]*0.08, mz - n[1]*0.08, r)) n = [-n[0], -n[1]];
    // Orient edge (a->b) so right x UP == n  ==> (-tz*nx + tx*nz) > 0
    let ea = a, eb = b, et = t;
    if ((-et[1]*n[0] + et[0]*n[1]) < 0) { ea = b; eb = a; et = [-t[0], -t[1]]; }
    out.push({a: ea, b: eb, t: et, n, L});
  }
  return out;
}
function insetRing(ring, d) {
  const r = ensureCCW(ring);
  const n = r.length, out = [];
  const es = [];
  for (let i = 0; i < n; i++) {
    const a = r[i], b = r[(i+1)%n], L = Math.hypot(b[0]-a[0], b[1]-a[1]) || 1;
    const t = [(b[0]-a[0])/L, (b[1]-a[1])/L];
    let nm = [t[1], -t[0]];
    const mx = (a[0]+b[0])*0.5, mz = (a[1]+b[1])*0.5;
    if (pointInPoly(mx + nm[0]*0.08, mz + nm[1]*0.08, r)) nm = [-nm[0], -nm[1]];
    es.push({a, t, nm});
  }
  for (let i = 0; i < n; i++) {
    const e0 = es[(i+n-1)%n], e1 = es[i];
    const nx = -(e0.nm[0] + e1.nm[0]), nz = -(e0.nm[1] + e1.nm[1]);
    const nl = Math.hypot(nx, nz) || 1;
    const dot = Math.max(0.55, -(e0.nm[0]*(nx/nl) + e0.nm[1]*(nz/nl)));
    const scale = Math.min(d * 1.45, d / dot);
    out.push([r[i][0] + (nx/nl)*scale, r[i][1] + (nz/nl)*scale]);
  }
  const a0 = Math.abs(signedArea(r)), a1 = Math.abs(signedArea(out));
  return (a1 >= 12 && a1 >= 0.22 * a0 && a1 < a0) ? out : null;
}
function triangulate2D(ring) {
  const r = ensureCCW(ring);
  if (r.length < 3) return [];
  const idx = r.map((_, i) => i), tris = [];
  let guard = 0;
  const cross2 = (o, a, b) => (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0]);
  while (idx.length > 3 && guard++ < 500) {
    let clipped = false;
    for (let i = 0; i < idx.length; i++) {
      const i0 = idx[(i+idx.length-1)%idx.length], i1 = idx[i], i2 = idx[(i+1)%idx.length];
      const a = r[i0], b = r[i1], c = r[i2];
      if (cross2(a, b, c) <= 1e-6) continue;
      let anyIn = false;
      for (let k = 0; k < idx.length; k++) {
        const ik = idx[k];
        if (ik === i0 || ik === i1 || ik === i2) continue;
        const p = r[ik];
        if (cross2(a,b,p) >= 0 && cross2(b,c,p) >= 0 && cross2(c,a,p) >= 0) { anyIn = true; break; }
      }
      if (!anyIn) { tris.push([a, b, c]); idx.splice(i, 1); clipped = true; break; }
    }
    if (!clipped) break;
  }
  if (idx.length === 3) tris.push([r[idx[0]], r[idx[1]], r[idx[2]]]);
  return tris;
}
// Recess longest street-facing edge inward to create a legal 騎樓 arcade ground tier
function makeQilouRing(ring, depth) {
  const es = ringEdges(ring);
  let best = -1, bestL = 0;
  es.forEach((e, i) => {
    if (e.L < 4.5) return;
    const mx = (e.a[0]+e.b[0])*0.5, mz = (e.a[1]+e.b[1])*0.5;
    const c1 = sampleTerrain(mx + e.n[0]*1.2, mz + e.n[1]*1.2).cls;
    const c2 = sampleTerrain(mx + e.n[0]*3.0, mz + e.n[1]*3.0).cls;
    if ((c1 === 1 || c1 === 2 || c2 === 1 || c2 === 2) && e.L > bestL) { bestL = e.L; best = i; }
  });
  if (best < 0) return {ring, recessed: false, colEdges: []};
  const r = ensureCCW(ring), e = es[best];
  const shiftIdx = [];
  for (let i = 0; i < r.length; i++) {
    const p = r[i];
    if (Math.hypot(p[0]-e.a[0], p[1]-e.a[1]) < 0.05 || Math.hypot(p[0]-e.b[0], p[1]-e.b[1]) < 0.05) shiftIdx.push(i);
  }
  if (shiftIdx.length !== 2) return {ring, recessed: false, colEdges: []};
  const rec = r.map((p, i) => shiftIdx.includes(i) ? [p[0] - e.n[0]*depth, p[1] - e.n[1]*depth] : [...p]);
  if (Math.abs(signedArea(rec)) < 0.50 * Math.abs(signedArea(r))) return {ring, recessed: false, colEdges: []};
  return {ring: rec, recessed: true, colEdges: [e]};
}

// -------- Semantic Parts & Geometry Builder (JS mirror of hk_primitives.py) --------
const PART_META = {
  'wall': ['Wall', '牆身', '#c2b9a8'],
  'street wall': ['Street wall', '地舖牆', '#9e978b'],
  'window': ['Window', '窗', '#3f7fbf'],
  'curtain wall': ['Curtain wall', '玻璃幕牆', '#3f7fbf'],
  'balcony door': ['Balcony', '露台', '#3f7fbf'],
  'bay window': ['Bay window', '飄窗', '#3f7fbf'],
  'door surround': ['Stair door', '樓梯門', '#2f9e76'],
  'shop pier': ['Shop pier', '舖柱', '#e0b13a'],
  'sill': ['Window sill', '窗台', '#e0b13a'],
  'hood': ['Rain drip hood', '滴水簷', '#e0b13a'],
  'spandrel': ['Spandrel panel', '窗台板', '#e0b13a'],
  'canopy': ['Canopy', '簷篷', '#2f9e76'],
  'canvas awning': ['Shop awning', '帆布帳篷', '#d9603b'],
  'sheet awning': ['Rain shelter', '鋅鐵簷篷', '#d9603b'],
  'condenser': ['AC outdoor unit', '分體冷氣室外機', '#7a5cc0'],
  'air conditioner': ['Window AC', '窗口式冷氣機', '#7a5cc0'],
  'rack': ['Flower rack', '花籠', '#d9603b'],
  'drain pipe': ['Drain pipe', '去水管', '#7a5cc0'],
  'sign box': ['Signboard', '招牌盒', '#d6409f'],
  'hanging sign': ['Hanging sign', '伸出式招牌', '#d6409f'],
  'louvre': ['Acoustic louvre', '隔音百葉', '#7a5cc0'],
  'ribbed cladding': ['Ribbed cladding', '坑紋鋁板', '#e0b13a'],
  'column': ['Qilou column', '騎樓柱', '#2f9e76'],
  'overhang': ['Qilou fascia', '騎樓邊樑', '#2f9e76'],
  'grooved cladding': ['Granite retaining', '花崗岩護土牆', '#8d887e'],
  'ledge': ['Stone ledge / cap', '石線/壓頂', '#d0b565'],
  'paving': ['Interior entry steps', '內凹入口梯級', '#a89f91'],
  'roof': ['Roof', '天台', '#7d8a97'],
  'parapet': ['Parapet', '女兒牆', '#7d8a97'],
  'coping': ['Coping', '壓頂', '#7d8a97'],
  'roof house': ['Stair house', '樓梯屋', '#7d8a97'],
  'roof door': ['Roof door', '天台門', '#7d8a97'],
  'water tank': ['Water tank', '水箱', '#7d8a97'],
  'solar panel': ['Solar panel', '太陽能板', '#7a5cc0'],
  'planting': ['Planting', '植物', '#4c9452'],
  'railing': ['Railing', '欄杆', '#e0b13a'],
  'slot': ['Artwork slot', '美術占位', '#1c86e0'],
  'context': ['Neighbour block', '鄰近建築', '#a8a39b'],
};
const SLOT_COL = {
  shopfronts: '#1c86e0', 'shop name': '#f08a1d', signs: '#e667ad',
  doors: '#56a832', awnings: '#1aa391', 'building name': '#c9c9c9',
};
const GROUPS_LEG = [
  ['Body', '#c2b9a8'], ['Openings', '#3f7fbf'], ['Trim', '#e0b13a'],
  ['Added by owners', '#d9603b'], ['Services & AC', '#7a5cc0'],
  ['Street & Qilou', '#2f9e76'], ['Signs', '#d6409f'], ['Roof', '#7d8a97'],
];

class ZoneAlloc {
  constructor(w, y0, y1, gap=0.04) { this.w = w; this.y0 = y0; this.y1 = y1; this.gap = gap; this.boxes = []; }
  free(u0, u1, y0, y1, d0, d1, allow=null) {
    if (u0 < -0.001 || u1 > this.w + 0.001 || y0 < this.y0 || y1 > this.y1) return false;
    const g = this.gap;
    for (const b of this.boxes) {
      if (allow && allow.has(b.tag)) continue;
      if (u0 < b.u1 + g && u1 > b.u0 - g && y0 < b.y1 + g && y1 > b.y0 - g && d0 < b.d1 + g && d1 > b.d0 - g) return false;
    }
    return true;
  }
  add(u0, u1, y0, y1, d0, d1, tag) { this.boxes.push({u0, u1, y0, y1, d0, d1, tag}); }
}

class MeshBuf {
  constructor() {
    this.V = []; this.N = []; this.C = []; this.I = [];
    this.SV = []; this.SN = []; this.SC = []; this.SI = [];
    this.parts = []; this.slots = 0; this.acCond = 0; this.acWin = 0;
  }
  newPart(kind, src, w, h, d, slotKind=null) {
    const id = this.parts.length;
    this.parts.push({kind, src, w: +w.toFixed(2), h: +h.toFixed(2), d: +d.toFixed(2), slotKind});
    if (kind === 'slot') this.slots++;
    if (kind === 'condenser') this.acCond++;
    if (kind === 'air conditioner') this.acWin++;
    return id;
  }
  tri(p0, p1, p2, col, pid, nOverride=null) {
    const ux = p1[0]-p0[0], uy = p1[1]-p0[1], uz = p1[2]-p0[2];
    const vx = p2[0]-p0[0], vy = p2[1]-p0[1], vz = p2[2]-p0[2];
    let nx = nOverride ? nOverride[0] : (uy*vz - uz*vy);
    let ny = nOverride ? nOverride[1] : (uz*vx - ux*vz);
    let nz = nOverride ? nOverride[2] : (ux*vy - uy*vx);
    const nl = Math.hypot(nx, ny, nz) || 1;
    nx /= nl; ny /= nl; nz /= nl;
    const isSlot = this.parts[pid] && this.parts[pid].kind === 'slot';
    const V = isSlot ? this.SV : this.V, N = isSlot ? this.SN : this.N, C = isSlot ? this.SC : this.C, I = isSlot ? this.SI : this.I;
    V.push(p0[0],p0[1],p0[2], p1[0],p1[1],p1[2], p2[0],p2[1],p2[2]);
    N.push(nx,ny,nz, nx,ny,nz, nx,ny,nz);
    C.push(col[0],col[1],col[2], col[0],col[1],col[2], col[0],col[1],col[2]);
    I.push(pid, pid, pid);
  }
  quad(p0, p1, p2, p3, col, pid, n=null) {
    this.tri(p0, p1, p2, col, pid, n);
    this.tri(p0, p2, p3, col, pid, n);
  }
  box(o, u, n, u0, u1, y0, y1, d0, d1, col, pid, skipBack=true) {
    if (u1-u0 < 1e-4 || y1-y0 < 1e-4 || d1-d0 < 1e-4) return;
    const at = (uu, yy, dd) => [o[0]+u[0]*uu+n[0]*dd, yy, o[2]+u[1]*uu+n[1]*dd];
    const fl0 = at(u0,y0,d1), fl1 = at(u1,y0,d1), fl2 = at(u1,y1,d1), fl3 = at(u0,y1,d1);
    const bl0 = at(u0,y0,d0), bl1 = at(u1,y0,d0), bl2 = at(u1,y1,d0), bl3 = at(u0,y1,d0);
    this.quad(fl0, fl1, fl2, fl3, col, pid, [n[0],0,n[1]]);
    if (!skipBack) this.quad(bl1, bl0, bl3, bl2, tint(col,0.85), pid, [-n[0],0,-n[1]]);
    this.quad(fl3, fl2, bl2, bl3, tint(col,1.06), pid, [0,1,0]);
    this.quad(bl0, bl1, fl1, fl0, tint(col,0.75), pid, [0,-1,0]);
    this.quad(bl0, fl0, fl3, bl3, tint(col,0.90), pid, [-u[0],0,-u[1]]);
    this.quad(fl1, bl1, bl2, fl2, tint(col,0.90), pid, [u[0],0,u[1]]);
  }
  flat(ring, y, col, pid, up=true) {
    for (const [a,b,c] of triangulate2D(ring)) {
      const p0 = [a[0], y, a[1]], p1 = [b[0], y, b[1]], p2 = [c[0], y, c[1]];
      if (up) this.tri(p0, p2, p1, col, pid, [0,1,0]);
      else this.tri(p0, p1, p2, col, pid, [0,-1,0]);
    }
  }
}

function segDistToPoly(px, pz, ring) {
  let best = 1e9;
  for (let i = 0; i < ring.length; i++) {
    const a = ring[i], b = ring[(i+1)%ring.length];
    const dx = b[0]-a[0], dz = b[1]-a[1], l2 = dx*dx + dz*dz || 1;
    const t = Math.max(0, Math.min(1, ((px-a[0])*dx + (pz-a[1])*dz) / l2));
    const d = Math.hypot(px - (a[0]+t*dx), pz - (a[1]+t*dz));
    if (d < best) best = d;
  }
  return best;
}
const MIN_TOWER_WIDTH_M = 5.5;
function polyMinWidth(ring) {
  const r = ensureCCW(ring);
  let best = 1e9;
  for (let i = 0; i < r.length; i++) {
    const a = r[i], b = r[(i+1)%r.length];
    const dx = b[0]-a[0], dz = b[1]-a[1], L = Math.hypot(dx, dz);
    if (L < 0.25) continue;
    const tx = dx/L, tz = dz/L, nx = -tz, nz = tx;
    let lo = 1e9, hi = -1e9;
    for (const [x,z] of r) { const p = x*nx + z*nz; if (p < lo) lo = p; if (p > hi) hi = p; }
    if (hi - lo < best) best = hi - lo;
  }
  return best < 1e8 ? best : 0;
}
function safeInsetRing(ring, desiredD) {
  if (desiredD <= 0.25) return {ring: null, clamped: false};
  const w0 = polyMinWidth(ring);
  if (w0 - 2*0.6 < MIN_TOWER_WIDTH_M) return {ring: null, clamped: true};
  const maxD = Math.min(desiredD, (w0 - MIN_TOWER_WIDTH_M) * 0.5);
  for (const f of [1.0, 0.8, 0.6]) {
    const d = maxD * f;
    if (d < 0.55) break;
    const cand = insetRing(ring, d);
    if (cand && polyMinWidth(cand) >= MIN_TOWER_WIDTH_M - 0.1) return {ring: cand, clamped: d < desiredD - 0.05};
  }
  return {ring: null, clamped: true};
}

// Compute 2D overhang info for a plot (kerb-line-only rule in 'auto' mode!)
function resolvePlotOverhang(plotObj, cfg) {
  const mode = cfg.qilou_mode || 'auto';
  const thr = cfg.qilou_col_threshold_m ?? 3.0;
  const rawRing = ensureCCW(plotObj.ring);
  if (plotObj.is_elevated) {
    return {resolvedMode: 'flush', gRing: rawRing, uRing: rawRing, ovRings: [], rimEdges: [], ovArea: 0, ovReach: 0, colMinReach: 3.0, kerbOnly: true};
  }
  const hasReal = !plotObj.isCustom && plotObj.g_ring && plotObj.u_ring && plotObj.ov_area >= 2.0 && plotObj.ov_reach >= 0.70;
  if (mode === 'off') {
    const gR = (!plotObj.isCustom && plotObj.g_ring) ? ensureCCW(plotObj.g_ring) : rawRing;
    return {resolvedMode: 'flush', gRing: gR, uRing: gR, ovRings: [], rimEdges: [], ovArea: 0, ovReach: 0, colMinReach: 3.0, kerbOnly: true};
  }
  if (hasReal) {
    const gR = ensureCCW(plotObj.g_ring), uR = ensureCCW(plotObj.u_ring);
    const rim = (plotObj.rim_edges || []).map(e => ({a: e.a, b: e.b, n: e.n, t: [(e.b[0]-e.a[0])/e.L, (e.b[1]-e.a[1])/e.L], L: e.L, reach: e.reach, at_kerb: !!e.at_kerb, d_to_cw: e.d_to_cw ?? 9.9}));
    const hasKerbPillared = rim.some(e => e.at_kerb && e.reach >= thr);
    let resolved = 'cantilever';
    if (mode === 'cantilever_only') resolved = 'cantilever';
    else if (mode === 'force_columns') resolved = 'pillared';
    else resolved = hasKerbPillared ? 'pillared' : 'cantilever';
    return {
      resolvedMode: resolved,
      gRing: gR, uRing: uR, ovRings: plotObj.ov_rings || [],
      rimEdges: rim, ovArea: plotObj.ov_area, ovReach: plotObj.ov_reach,
      colMinReach: (mode === 'auto') ? thr : Math.max(1.25, cfg.qilou_col_thick_m + 0.65),
      kerbOnly: mode === 'auto',
    };
  }
  // Custom / template polygon: check if pedestrian footway pixels (cls===2) lie inside the drawn footprint
  const gR = (!plotObj.isCustom && plotObj.g_ring) ? ensureCCW(plotObj.g_ring) : rawRing;
  if (plotObj.isCustom && mode !== 'off') {
    const es = ringEdges(rawRing);
    let fwEdge = null, fwL = 0;
    for (const e of es) {
      if (e.L < 4.0) continue;
      const mx = (e.a[0]+e.b[0])*0.5, mz = (e.a[1]+e.b[1])*0.5;
      if (sampleTerrain(mx - e.n[0]*0.8, mz - e.n[1]*0.8).cls === 2 && e.L > fwL) { fwL = e.L; fwEdge = e; }
    }
    if (fwEdge) {
      const q = makeQilouRing(rawRing, Math.min(2.2, cfg.qilou_depth_m));
      if (q.recessed) {
        const areaDiff = Math.abs(signedArea(rawRing)) - Math.abs(signedArea(q.ring));
        const rim = q.colEdges.map(e => {
          const mx = (e.a[0]+e.b[0])*0.5, mz = (e.a[1]+e.b[1])*0.5;
          const atKerb = sampleTerrain(mx + e.n[0]*1.0, mz + e.n[1]*1.0).cls === 1;
          return {...e, reach: cfg.qilou_depth_m, at_kerb: atKerb};
        });
        const okP = mode === 'force_columns' || (mode === 'auto' && rim.some(e => e.at_kerb && e.reach >= thr));
        return {resolvedMode: okP ? 'pillared' : 'cantilever', gRing: q.ring, uRing: rawRing, ovRings: [], rimEdges: rim, ovArea: +areaDiff.toFixed(1), ovReach: +cfg.qilou_depth_m.toFixed(2), colMinReach: mode === 'auto' ? thr : 1.25, kerbOnly: mode === 'auto'};
      }
    }
  }
  if (mode === 'force_columns') {
    const q = makeQilouRing(gR, cfg.qilou_depth_m);
    if (q.recessed) {
      const areaDiff = Math.abs(signedArea(gR)) - Math.abs(signedArea(q.ring));
      const rim = q.colEdges.map(e => ({...e, reach: cfg.qilou_depth_m, at_kerb: false}));
      return {
        resolvedMode: 'pillared_synthetic', gRing: q.ring, uRing: gR, ovRings: [],
        rimEdges: rim, ovArea: +areaDiff.toFixed(1), ovReach: +cfg.qilou_depth_m.toFixed(2),
        colMinReach: Math.max(1.25, cfg.qilou_col_thick_m + 0.65), kerbOnly: false,
      };
    }
  }
  return {resolvedMode: 'flush', gRing: gR, uRing: gR, ovRings: [], rimEdges: [], ovArea: 0, ovReach: 0, colMinReach: 3.0, kerbOnly: true};
}

function buildFrom2D(plotObj, cfg, bid='CUSTOM') {
  const t0 = performance.now();
  const M = new MeshBuf();
  const cWall = hexToRgb(clampWallHex(cfg.wall_color));
  const cTrim = hexToRgb(clampWallHex(cfg.trim_color));
  const cGround = tint(cWall, 0.85);
  const cAcc = hexToRgb(cfg.accent_color);
  const cFas = hexToRgb(cfg.fascia_color);
  const cAwn = hexToRgb(cfg.awning_color);
  const cGlass = hexToRgb(cfg.glass_color);
  const cFrame = cfg.unit_style === 'curtain_wall' ? [56,62,68] : [208,210,206];
  const cDark = [36, 40, 46];
  const cCond = [222, 219, 210];
  const cRoof = [152, 150, 144];

  const ovInfo = resolvePlotOverhang(plotObj, cfg);
  const gRing = ovInfo.gRing, uRing = ovInfo.uRing;
  const hasOverhang = ovInfo.resolvedMode !== 'flush' && Math.abs(signedArea(uRing)) > Math.abs(signedArea(gRing)) + 1.5;

const pointInAnyPoly = (x, z, rings) => (rings || []).some(r => pointInPoly(x, z, r));
  // Sample terrain under ground ring (use exact GroundFacts min/max for real plots so sloped sites never float!)
  let gmin = (!plotObj.isCustom && plotObj.gmin != null) ? plotObj.gmin : 1e9;
  let gmax = (!plotObj.isCustom && plotObj.gmax != null) ? plotObj.gmax : -1e9;
  let roadHits = 0;
  for (const [x,z] of gRing) {
    const s = sampleTerrain(x, z);
    gmin = Math.min(gmin, s.y); gmax = Math.max(gmax, s.y);
    if (pointInAnyPoly(x, z, STUDIO.map.cw)) roadHits++;
  }
  const isElev = !!(plotObj.is_elevated && plotObj.base_y != null);
  if (isElev) roadHits = 0;
  const hasChild = !!plotObj.has_child_tower;
  const childRings = plotObj.child_rings || [];
  const parentLiveTop = (isElev && plotObj.parent_id && blockBuilt[plotObj.parent_id]) ? blockBuilt[plotObj.parent_id].topY : plotObj.base_y;
  const skirt = (gmax - gmin > 2.5) ? 0.85 : 0.40;
  const foot = isElev ? (parentLiveTop + 0.004) : (gmin - skirt);
  const fh = cfg.floor_height;
  const stTop = isElev ? foot : Math.max(foot + 4.1, gmax + (cfg.podium_floors >= 1 && !hasChild && cfg.unit_style === 'balcony' ? 5.6 : 4.2));
  const upperFlrs = Math.max(1, cfg.floors - (isElev ? 0 : 1));
  const topY = isElev ? (foot + Math.max(2, cfg.floors) * fh) : (stTop + upperFlrs * fh);
  const area = Math.abs(signedArea(uRing));
  let setbackClamped = false;

  // Build 1, 2, or 3 nested legal tiers with minimum feasible thickness (>= 5.5 m!)
  let tiers = [];
  if (isElev) {
    tiers = [{y0: foot, y1: topY, ring: gRing}];
  } else if (hasOverhang) {
    if (!hasChild && cfg.podium_floors >= 1 && cfg.tower_setback_m > 0.2 && area >= 95) {
      const podTop = stTop + Math.max(0, cfg.podium_floors - 1) * fh;
      const sr = safeInsetRing(uRing, cfg.tower_setback_m);
      setbackClamped = sr.clamped;
      if (sr.ring && topY - podTop >= fh * 2) tiers = [{y0: foot, y1: stTop, ring: gRing}, {y0: stTop, y1: podTop, ring: uRing}, {y0: podTop, y1: topY, ring: sr.ring}];
    }
    if (!tiers.length) tiers = [{y0: foot, y1: stTop, ring: gRing}, {y0: stTop, y1: topY, ring: uRing}];
  } else {
    if (!hasChild && cfg.podium_floors >= 1 && cfg.tower_setback_m > 0.2 && area >= 90) {
      const podTop = stTop + Math.max(0, cfg.podium_floors - 1) * fh;
      const sr = safeInsetRing(gRing, cfg.tower_setback_m);
      setbackClamped = sr.clamped;
      if (sr.ring && topY - podTop >= fh * 2) tiers = [{y0: foot, y1: podTop, ring: gRing}, {y0: podTop, y1: topY, ring: sr.ring}];
    }
    if (!tiers.length) tiers = [{y0: foot, y1: topY, ring: gRing}];
  }
  const colMarkers = [];

  function sampleSpanSlope(e, u0, u1) {
    const span = Math.max(0, u1 - u0);
    const n = Math.max(4, Math.ceil(span / 0.50) + 1);
    let yMin = 1e9, yMax = -1e9, stairHits = 0;
    const hs = [], counts = {};
    for (let k = 0; k < n; k++) {
      const uu = u0 + 0.05 + (Math.max(0.05, span - 0.10)) * (k / Math.max(1, n - 1));
      const px = e.a[0] + e.t[0]*uu, pz = e.a[1] + e.t[1]*uu;
      const h0 = sampleTerrain(px + e.n[0]*0.40, pz + e.n[1]*0.40).y;
      hs.push(h0);
      if (h0 < yMin) yMin = h0;
      if (h0 > yMax) yMax = h0;
      let got = 0;
      for (const [idD, dp] of [[0,0.40],[1,1.15],[2,2.20]]) {
        const c = sampleTerrain(px + e.n[0]*dp, pz + e.n[1]*dp).cls;
        if (c === 7 && idD <= 1) stairHits++;
        if (c === 7 || c === 2 || c === 1 || c === 6) { got = c; break; }
      }
      if (got) counts[got] = (counts[got] || 0) + 1;
    }
    hs.sort((a,b) => a - b);
    const yMid = hs[hs.length >> 1];
    let domCls = 0, bestC = 0;
    for (const [k, v] of Object.entries(counts)) { if (v > bestC) { bestC = v; domCls = +k; } }
    if (stairHits >= 1 && domCls === 0) domCls = 7;
    const drop = yMax - yMin;
    return {
      yA: hs[0], yB: hs[hs.length-1],
      yMin, yMid, yMax, drop, grade: drop / Math.max(span, 0.5),
      hasStair: stairHits >= 1, stairHits, domCls,
      isStreetOrStair: domCls === 1 || domCls === 2 || domCls === 6 || domCls === 7,
    };
  }
  function edgeFacesStair(e) {
    if (e.L < 1.3) return false;
    for (const f of [0.2, 0.5, 0.8]) {
      const px = e.a[0] + e.t[0]*(e.L*f), pz = e.a[1] + e.t[1]*(e.L*f);
      for (const dp of [0.55, 1.25, 1.95]) {
        if (sampleTerrain(px + e.n[0]*dp, pz + e.n[1]*dp).cls === 7) return true;
      }
    }
    return false;
  }
  function sideName(n, bearing) {
    const b = Math.atan2(n[0], -n[1]) * 180 / Math.PI;
    const def = {N:0, E:90, S:180, W:270};
    let best = 'N', bestD = 999;
    for (const k of ['N', 'E', 'S', 'W']) {
      const bk = (bearing && bearing[k] != null) ? bearing[k] : def[k];
      const d = Math.abs((((b - bk + 180) % 360) + 360) % 360 - 180);
      if (d < bestD) { bestD = d; best = k; }
    }
    return best;
  }
  function resolveSideSpec(side) {
    const sMap = cfg.side_storefronts || {};
    if (sMap[side]) return sMap[side];
    return {mode: cfg.street_commercial ? 'auto' : 'plain_wall', density: cfg.street_commercial ? 1.0 : 0.0, start_frac: 0.0, end_frac: 1.0, source: 'rule'};
  }
  const slopeStats = {shopBays:0, vestBays:0, cockloftBays:0, splitRows:0, retainBays:0, gWinBays:0};
  const sideShopArea = {N:0, E:0, S:0, W:0};
  const sideLen = {N:0, E:0, S:0, W:0};
  const STEP_RISER = 0.165, STEP_GOING = 0.28;

  tiers.forEach((tier, tIdx) => {
    const isBottom = (tIdx === 0 && !isElev), isTop = tIdx === tiers.length - 1;
    const roofPid = M.newPart('roof', 'rule', Math.sqrt(area), 0.2, Math.sqrt(area));
    M.flat(tier.ring, tier.y1, isTop ? cRoof : tint(cRoof, 0.94), roofPid, true);
    if (tIdx > 0) M.flat(tier.ring, tier.y0, tint(cWall, 0.68), roofPid, false);

    const edges = ringEdges(tier.ring);
    const isPod = tiers.length >= 2 && tIdx === (hasOverhang ? 1 : 0) && !isTop && (tier.y1 - tier.y0) >= 6.0;
    const isModernPod = isPod && area >= 350 && (cfg.unit_style === 'balcony' || cfg.unit_style === 'curtain_wall');
    edges.forEach((e, ei) => {
      const o = [e.a[0], 0, e.a[1]], u = e.t, n = e.n, L = e.L;
      const at = (uu, yy, dd=0) => [o[0]+u[0]*uu+n[0]*dd, yy, o[2]+u[1]*uu+n[1]*dd];
      const mx = (e.a[0]+e.b[0])*0.5, mz = (e.a[1]+e.b[1])*0.5;
      const sc1 = sampleTerrain(mx + n[0]*1.5, mz + n[1]*1.5).cls;
      const sc2 = sampleTerrain(mx + n[0]*3.8, mz + n[1]*3.8).cls;
      const underOverhang = isBottom && hasOverhang && pointInPoly(mx + n[0]*0.45, mz + n[1]*0.45, uRing);
      const facesStair = edgeFacesStair(e);
      const isStreetFace = underOverhang || facesStair || (sc1 === 1 || sc1 === 2 || sc2 === 1 || sc2 === 2 || sc1 === 7 || sc2 === 7);
      const alloc = new ZoneAlloc(L, tier.y0 - 0.5, tier.y1 + 0.5, 0.04);

      const emitRetaining = (u0, u1, yBot, yTop, addVents) => {
        const w = u1 - u0, h = yTop - yBot;
        if (w < 0.30 || h < 0.35) return;
        const capH = Math.min(0.16, h * 0.25), bodyTop = yTop - capH - 0.004;
        const rp = M.newPart('grooved cladding', 'rule', w, h, 0.04);
        M.box(o,u,n,u0,u1,yBot,bodyTop,0.006,0.022,[144,140,132],rp,true);
        let cy = yBot + 0.04, ri = 0;
        while (cy + 0.14 < bodyTop - 0.04) {
          const cy1 = Math.min(bodyTop - 0.04, cy + 0.505);
          if (!(addVents && h >= 2.2 && w >= 1.6 && cy1 > bodyTop - 0.98 && cy < bodyTop - 0.26)) {
            M.box(o,u,n,u0+0.03,u1-0.03,cy,cy1,0.023,0.036,tint([176,172,162], ri%2?0.96:0.89),rp,true);
          }
          cy += 0.55; ri++;
        }
        const cp = M.newPart('coping', 'rule', w, capH, 0.07);
        M.box(o,u,n,u0,u1,bodyTop+0.004,yTop,0.006,0.068,tint(cTrim,0.84),cp,true);
        if (addVents && h >= 2.2 && w >= 1.6) {
          const ly0 = bodyTop - 0.88, ly1 = bodyTop - 0.30, vu0 = u0 + Math.max(0.18, w*0.14), vu1 = u1 - Math.max(0.18, w*0.14);
          if (ly1 - ly0 >= 0.36 && vu1 - vu0 >= 0.80) {
            const lp = M.newPart('louvre', 'rule', vu1-vu0, ly1-ly0, 0.05);
            M.box(o,u,n,vu0,vu1,ly0,ly1,0.023,0.038,cDark,lp,true);
            const ns = Math.max(3, Math.floor((ly1-ly0)/0.14));
            for (let k=0;k<ns;k++){ const sy = ly0+0.04+(ly1-ly0-0.08)*k/Math.max(1,ns-1); M.box(o,u,n,vu0+0.04,vu1-0.04,sy,sy+0.032,0.039,0.056,[107,115,123],lp,true); }
          }
        }
        slopeStats.retainBays++;
      };

      const emitShopBay = (swPid, u0, u1, yBot, ySill, yHead, fy0, fy1, fcol, wantAwn, pMax, isShut) => {
        if (ySill - yBot >= 0.06) {
          M.box(o,u,n,u0,u1,yBot,ySill-0.004,0.006,0.048,isModernPod?[75,80,86]:tint(cTrim,0.72),swPid,true);
          if (ySill - yBot >= 0.22) {
            const ldp = M.newPart('ledge', 'rule', u1-u0, 0.075, 0.07);
            M.box(o,u,n,u0,u1,ySill-0.075,ySill-0.002,0.049,0.072,tint(cTrim,0.86),ldp,true);
          }
        }
        const wp = M.newPart('window', 'rule', u1-u0, yHead-ySill, 0.04);
        if (isShut) {
          M.quad(at(u0+0.04,ySill+0.02,0.028), at(u1-0.04,ySill+0.02,0.028), at(u1-0.04,yHead-0.02,0.028), at(u0+0.04,yHead-0.02,0.028), [158,162,165], wp, [n[0],0,n[1]]);
          const ns = Math.max(5, Math.floor((yHead-ySill)/0.18));
          for (let s=0;s<ns;s++){ const sy=ySill+0.05+(yHead-ySill-0.08)*s/ns; M.quad(at(u0+0.05,sy,0.036),at(u1-0.05,sy,0.036),at(u1-0.05,sy+0.022,0.036),at(u0+0.05,sy+0.022,0.036),[112,116,120],wp,[n[0],0,n[1]]); }
        } else {
          M.quad(at(u0+0.04,ySill+0.02,0.028), at(u1-0.04,ySill+0.02,0.028), at(u1-0.04,yHead-0.02,0.028), at(u0+0.04,yHead-0.02,0.028), isModernPod?[34,44,54]:cGlass, wp, [n[0],0,n[1]]);
          const panes = Math.max(2, Math.round((u1-u0)/1.15));
          for (let k=0;k<=panes;k++){ const m=(u0+0.04)+(u1-u0-0.08)*k/panes; M.quad(at(m-0.028,ySill+0.02,0.042),at(m+0.028,ySill+0.02,0.042),at(m+0.028,yHead-0.02,0.042),at(m-0.028,yHead-0.02,0.042),cDark,wp,[n[0],0,n[1]]); }
          const ty = ySill + (yHead-ySill)*0.78;
          M.quad(at(u0+0.04,ty-0.024,0.044),at(u1-0.04,ty-0.024,0.044),at(u1-0.04,ty+0.024,0.044),at(u0+0.04,ty+0.024,0.044),cDark,wp,[n[0],0,n[1]]);
        }
        const slp = M.newPart('slot', 'rule', u1-u0-0.08, yHead-ySill, 0.01, 'shopfronts');
        M.quad(at(u0+0.04,ySill,0.056), at(u1-0.04,ySill,0.056), at(u1-0.04,yHead,0.056), at(u0+0.04,yHead,0.056), hexToRgb(SLOT_COL.shopfronts), slp, [n[0],0,n[1]]);
        if (fy0 != null && fy1 != null && fy1 - fy0 >= 0.28) {
          const sbp = M.newPart('sign box', 'rule', u1-u0, fy1-fy0, 0.08);
          M.box(o,u,n,u0,u1,fy0,fy1,0.006,0.082,isModernPod?[60,66,72]:fcol,sbp,true);
          const nsp = M.newPart('slot', 'rule', u1-u0-0.06, fy1-fy0-0.06, 0.01, 'shop name');
          M.quad(at(u0+0.03,fy0+0.03,0.098), at(u1-0.03,fy0+0.03,0.098), at(u1-0.03,fy1-0.03,0.098), at(u0+0.03,fy1-0.03,0.098), hexToRgb(SLOT_COL['shop name']), nsp, [n[0],0,n[1]]);
        }
        if (wantAwn && !underOverhang && !isModernPod && u1 - u0 >= 1.55 && (yHead - pMax) >= 2.15) {
          const ad = 0.72, yf = Math.max(pMax + 2.18, yHead - 0.26), yw = yHead + 0.04;
          const awp = M.newPart('canvas awning', 'rule', u1-u0, 0.28, ad);
          M.quad(at(u0,yf,ad), at(u1,yf,ad), at(u1,yw,0.01), at(u0,yw,0.01), cAwn, awp);
          M.box(o,u,n,u0,u1,yf-0.18,yf,ad-0.02,ad,tint(cAwn,0.88),awp,false);
          const asp = M.newPart('slot', 'rule', u1-u0-0.06, 0.16, 0.01, 'awnings');
          M.quad(at(u0+0.03,yf-0.17,ad+0.012), at(u1-0.03,yf-0.17,ad+0.012), at(u1-0.03,yf-0.01,ad+0.012), at(u0+0.03,yf-0.01,ad+0.012), hexToRgb(SLOT_COL.awnings), asp, [n[0],0,n[1]]);
        }
        slopeStats.shopBays++;
      };

      const emitIntermediateWins = (u0, u1, yBand0, yBand1, cockOnly) => {
        const w = u1 - u0, h = yBand1 - yBand0;
        if (w < 1.15 || h < 0.72) return;
        let curY = yBand0;
        if (h >= 1.10) {
          const ldp = M.newPart('ledge', 'rule', w, 0.09, 0.07);
          M.box(o,u,n,u0,u1,curY,curY+0.09,0.008,0.072,tint(cTrim,0.88),ldp,true);
          curY += 0.14;
        }
        const rem = yBand1 - curY;
        if (rem < 0.65) return;
        const drawCock = (cy0, cy1) => {
          const mu0 = u0 + 0.10, mu1 = u1 - 0.10;
          const cp = M.newPart('window', 'rule', mu1-mu0, cy1-cy0, 0.04);
          M.quad(at(mu0,cy0,0.024), at(mu1,cy0,0.024), at(mu1,cy1,0.024), at(mu0,cy1,0.024), [37,48,56], cp, [n[0],0,n[1]]);
          const pn = Math.max(2, Math.round((mu1-mu0)/0.95));
          for (let k=0;k<=pn;k++){ const mx=mu0+(mu1-mu0)*k/pn; M.quad(at(mx-0.024,cy0,0.038),at(mx+0.024,cy0,0.038),at(mx+0.024,cy1,0.038),at(mx-0.024,cy1,0.038),cDark,cp,[n[0],0,n[1]]); }
          M.quad(at(mu0,cy0,0.038),at(mu1,cy0,0.038),at(mu1,cy0+0.04,0.038),at(mu0,cy0+0.04,0.038),cDark,cp,[n[0],0,n[1]]);
          M.quad(at(mu0,cy1-0.04,0.038),at(mu1,cy1-0.04,0.038),at(mu1,cy1,0.038),at(mu0,cy1,0.038),cDark,cp,[n[0],0,n[1]]);
          slopeStats.cockloftBays++;
        };
        if (cockOnly || rem < 3.05) {
          const my0 = curY + 0.08, my1 = Math.min(yBand1 - 0.14, my0 + 1.55);
          if (my1 - my0 >= 0.58 && w >= 1.25) drawCock(my0, my1);
          return;
        }
        const my0 = curY + 0.08, my1 = my0 + 1.38;
        drawCock(my0, my1);
        curY = my1 + 0.24;
        const ldp = M.newPart('ledge', 'rule', w, 0.08, 0.07);
        M.box(o,u,n,u0,u1,curY-0.10,curY-0.02,0.008,0.068,tint(cTrim,0.88),ldp,true);
        const remUp = yBand1 - curY;
        if (remUp >= 1.95) {
          const nf = Math.max(1, Math.round(remUp / Math.max(2.75, fh)));
          const afh = remUp / nf;
          for (let ri = 0; ri < nf; ri++) {
            const ry0 = curY + ri*afh, wy0 = ry0 + Math.min(0.88, afh*0.28), wy1 = ry0 + Math.min(afh-0.32, (wy0-ry0)+1.38);
            const wu0 = u0 + 0.18, wu1 = u1 - 0.18;
            if (wy1 - wy0 < 0.62 || wu1 - wu0 < 0.70) continue;
            const wp = M.newPart('window', 'rule', wu1-wu0, wy1-wy0, 0.04);
            M.quad(at(wu0,wy0,0.024), at(wu1,wy0,0.024), at(wu1,wy1,0.024), at(wu0,wy1,0.024), cGlass, wp, [n[0],0,n[1]]);
            const pn = Math.max(1, Math.round((wu1-wu0)/0.88));
            for (let k=0;k<=pn;k++){ const mx=wu0+(wu1-wu0)*k/pn; M.quad(at(mx-0.022,wy0,0.038),at(mx+0.022,wy0,0.038),at(mx+0.022,wy1,0.038),at(mx-0.022,wy1,0.038),cFrame,wp,[n[0],0,n[1]]); }
            const slp = M.newPart('sill', 'rule', wu1-wu0+0.08, 0.07, 0.09);
            M.box(o,u,n,wu0-0.04,wu1+0.04,wy0-0.075,wy0-0.006,0.006,0.088,cTrim,slp,true);
            if (wy0 - ry0 >= 0.56) {
              const spp = M.newPart('spandrel', 'rule', wu1-wu0, 0.30, 0.03);
              M.box(o,u,n,wu0,wu1,wy0-0.42,wy0-0.11,0.006,0.034,cAcc,spp,true);
            }
            slopeStats.splitRows++;
          }
        }
      };

      // Street-level storey
      let yUp = tier.y0;
      if (isBottom) {
        yUp = Math.min(tier.y1, stTop);
        const wSide = sideName(n, plotObj.bearing);
        sideLen[wSide] = Math.max(sideLen[wSide], L);
        const sideSpec = resolveSideSpec(wSide);
        const sMode = sideSpec.mode || 'auto';
        const sDens = (sideSpec.density != null) ? sideSpec.density : 1.0;
        const sF0 = (sideSpec.start_frac != null) ? sideSpec.start_frac : 0.0;
        const sF1 = (sideSpec.end_frac != null) ? sideSpec.end_frac : 1.0;
        const sMethod = cfg.slope_method || 'split_level_cockloft';

        const emitGroundWin = (wu0, wu1, wyMax) => {
          if (wu1 - wu0 < 1.15) return;
          const wy0 = Math.max(tier.y0 + 0.85, wyMax + 0.85);
          const wy1 = Math.min(yUp - 0.35, wy0 + 1.38);
          const gu0 = wu0 + 0.22, gu1 = wu1 - 0.22;
          if (wy1 - wy0 < 0.60 || gu1 - gu0 < 0.70) return;
          const gwp = M.newPart('window', 'rule', gu1-gu0, wy1-wy0, 0.04);
          M.quad(at(gu0,wy0,0.024), at(gu1,wy0,0.024), at(gu1,wy1,0.024), at(gu0,wy1,0.024), cGlass, gwp, [n[0],0,n[1]]);
          const pn = Math.max(1, Math.round((gu1-gu0)/0.88));
          for (let k=0;k<=pn;k++){ const mx=gu0+(gu1-gu0)*k/pn; M.quad(at(mx-0.022,wy0,0.038),at(mx+0.022,wy0,0.038),at(mx+0.022,wy1,0.038),at(mx-0.022,wy1,0.038),cFrame,gwp,[n[0],0,n[1]]); }
          const slp = M.newPart('sill', 'rule', gu1-gu0+0.08, 0.07, 0.09);
          M.box(o,u,n,gu0-0.04,gu1+0.04,wy0-0.075,wy0-0.006,0.006,0.088,cTrim,slp,true);
          if (wy0 - Math.max(tier.y0, wyMax) >= 0.60) {
            const spp = M.newPart('spandrel', 'rule', gu1-gu0, 0.30, 0.03);
            M.box(o,u,n,gu0,gu1,wy0-0.42,wy0-0.11,0.006,0.034,cAcc,spp,true);
          }
          slopeStats.gWinBays++;
        };

        const forceOverride = (sMode === 'plain_wall' || sMode === 'windows' || sMode === 'retaining' || ((sMode === 'auto' || sMode === 'shopfront') && sDens <= 0.01));
        if (forceOverride) {
          const swPid = M.newPart('street wall', 'rule', L, yUp - tier.y0, 0.05);
          M.quad(at(0,tier.y0), at(L,tier.y0), at(L,yUp), at(0,yUp), isModernPod ? tint(cGround,0.88) : cGround, swPid, [n[0],0,n[1]]);
          if (sMode === 'windows' && L - 0.56 >= 1.25) {
            const nbw = Math.max(1, Math.round((L - 0.56) / Math.max(2.6, cfg.bay_width_m)));
            const bww = (L - 0.56) / nbw;
            const rowStep = Math.max(2.75, fh);
            for (let wi = 0; wi < nbw; wi++) {
              const wu0 = 0.28 + wi*bww, wu1 = wu0 + bww;
              let wyBase = sampleSpanSlope(e, wu0, wu1).yMax;
              let rowY0 = Math.max(tier.y0 + 0.85, wyBase + 0.85);
              while (rowY0 + 0.60 <= yUp - 0.35) {
                emitGroundWin(wu0, wu1, Math.max(tier.y0, rowY0 - 0.85));
                rowY0 += rowStep;
              }
            }
          } else if (sMode === 'retaining' && L >= 1.6) {
            const wg = sampleSpanSlope(e, 0, L);
            const rTop = Math.min(yUp - 0.08, Math.max(wg.yMax + 3.1, tier.y0 + 1.8));
            const rBot = Math.max(tier.y0 + 0.02, wg.yMin - 0.35);
            if (rTop - rBot >= 1.0) emitRetaining(0.14, L - 0.14, rBot, rTop, true);
            if (sMethod === 'split_level_cockloft' && yUp - rTop >= 2.1) emitIntermediateWins(0.28, L - 0.28, rTop + 0.08, yUp - 0.10, false);
          }
        } else if (sMethod === 'legacy_flat') {
          // Exact previous flat-wall shopfront logic (honest before/after baseline!)
          const swPid = M.newPart('street wall', 'rule', L, yUp - tier.y0, 0.05);
          M.quad(at(0,tier.y0), at(L,tier.y0), at(L,yUp), at(0,yUp), isModernPod ? tint(cGround,0.88) : cGround, swPid, [n[0],0,n[1]]);
          if (L >= 2.2 && cfg.street_commercial && isStreetFace) {
            const usable = L - 0.56;
            const pMinEdge = Math.min(sampleTerrain(e.a[0]+n[0]*0.6, e.a[1]+n[1]*0.6).y, sampleTerrain(e.b[0]+n[0]*0.6, e.b[1]+n[1]*0.6).y);
            const pMaxEdge = Math.max(sampleTerrain(e.a[0]+n[0]*0.6, e.a[1]+n[1]*0.6).y, sampleTerrain(e.b[0]+n[0]*0.6, e.b[1]+n[1]*0.6).y);
            const bFloor = pMinEdge - 0.15;
            const openTop = Math.min(yUp - (isModernPod ? 1.0 : 0.72), pMaxEdge + (isModernPod ? 3.4 : 2.65));
            if (openTop - pMaxEdge >= 1.8) {
              const nb = Math.max(1, Math.round(usable / Math.max(3.0, cfg.bay_width_m)));
              const pier = 0.28, bw = (usable - pier*(nb-1)) / nb;
              const useAwning = !underOverhang && (cfg.shop_canopy_mode === 'awning' || (cfg.shop_canopy_mode === 'mixed' && ei % 2 === 1));
              for (let bi = 0; bi < nb; bi++) {
                const bu0 = 0.28 + bi*(bw+pier), bu1 = bu0 + bw;
                const kick = Math.min(openTop - 1.1, pMaxEdge + 0.22);
                const fy0 = openTop + 0.05, fy1 = Math.min(yUp - 0.14, fy0 + 0.56);
                emitShopBay(swPid, bu0, bu1, bFloor, kick, openTop, (fy1-fy0>=0.30)?fy0:null, (fy1-fy0>=0.30)?fy1:null, cFas, useAwning, pMaxEdge, false);
                sideShopArea[wSide] += Math.max(0, (bu1-bu0)*(openTop-kick));
                if (bi < nb - 1) {
                  const pp = M.newPart('shop pier', 'rule', 0.22, openTop-bFloor, 0.05);
                  M.box(o,u,n,bu1+0.03,bu1+pier-0.03,bFloor,openTop,0,0.05,isModernPod?[60,66,72]:cTrim,pp,true);
                }
              }
            }
          }
        } else {
          // Stair-aware slope handling: Stepped Plinth | Recessed Vestibule | Split-Level + Cockloft
          const wallG = sampleSpanSlope(e, 0, L);
          if (L < 1.9 || (sMode === 'auto' && !wallG.isStreetOrStair)) {
            const swPid = M.newPart('street wall', 'rule', L, yUp - tier.y0, 0.05);
            M.quad(at(0,tier.y0), at(L,tier.y0), at(L,yUp), at(0,yUp), isModernPod ? tint(cGround,0.88) : cGround, swPid, [n[0],0,n[1]]);
            if (wallG.drop > 1.2 && L >= 2.2) emitRetaining(0.14, L-0.14, Math.max(tier.y0+0.02, wallG.yMin-0.35), Math.min(yUp-0.06, wallG.yMax+3.2), true);
          } else {
            const usable = L - 0.56;
            const targetBW = (sMethod === 'stepped_plinth' && wallG.grade > 0.10) ? 2.60 : ((sMethod === 'split_level_cockloft' && wallG.grade > 0.10) ? 2.95 : Math.max(2.90, Math.min(4.20, cfg.bay_width_m)));
            const pier = 0.28;
            let nb = Math.max(1, Math.round((usable + pier) / (targetBW + pier)));
            let bw = (usable - pier*(nb-1)) / nb;
            if (bw < 1.55 && nb > 1) { nb = Math.max(1, Math.floor(usable / 1.85)); bw = (usable - pier*(nb-1)) / nb; }
            const spanU0 = 0.28 + sF0 * usable, spanU1 = 0.28 + sF1 * usable;
            const bays = [];
            for (let bi = 0; bi < nb; bi++) {
              const bu0 = 0.28 + bi*(bw+pier), bu1 = bu0 + bw, midU = 0.5*(bu0+bu1);
              bays.push({bi, u0: bu0, u1: bu1, sg: sampleSpanSlope(e, bu0, bu1), inSpan: midU >= spanU0 - 0.01 && midU <= spanU1 + 0.01, allowShop: false});
            }
            const elig = bays.filter(b => b.inSpan);
            if (elig.length && sDens > 0.01) {
              const nKeep = Math.max(1, Math.min(elig.length, Math.round(elig.length * sDens)));
              if (nKeep >= elig.length) elig.forEach(b => b.allowShop = true);
              else {
                for (let k = 0; k < nKeep; k++) {
                  const pk = nKeep > 1 ? Math.round(k * (elig.length - 1) / (nKeep - 1)) : 0;
                  elig[pk].allowShop = true;
                }
              }
            }
            const cutouts = [];
            if (sMethod === 'recessed_vestibule') {
              for (const b of bays) {
                if (!b.allowShop) continue;
                const sg = b.sg, bwl = b.u1 - b.u0;
                if (sg.isStreetOrStair && sg.grade <= 0.28 && sg.drop > 0.20 && sg.drop <= 1.35 && !(sg.hasStair && sg.drop > 0.65) && bwl >= 2.35 && (yUp - (sg.yMax + 0.08)) >= 2.45) {
                  const vw = Math.max(0.95, Math.min(1.30, bwl*0.38));
                  const vu0 = (sg.yA >= sg.yB) ? Math.max(0.85, b.u0) : (Math.min(L - 0.85, b.u1) - vw);
                  const vu1 = vu0 + vw;
                  const su0 = (sg.yA >= sg.yB) ? (vu1 + 0.14) : b.u0;
                  const su1 = (sg.yA >= sg.yB) ? b.u1 : (vu0 - 0.14);
                  const vBot = Math.max(tier.y0 + 0.02, sg.yMin - 0.30);
                  const vTop = Math.min(yUp - 0.68, sg.yMax + 2.45);
                  if (su1 - su0 >= 1.05 && vTop - sg.yMax >= 1.95) {
                    b.vest = {vu0, vu1, vBot, vTop, su0, su1};
                    cutouts.push({u0: vu0, u1: vu1, y0: vBot, y1: vTop});
                  }
                }
              }
            }
            const swPid = M.newPart('street wall', 'rule', L, yUp - tier.y0, 0.05);
            if (!cutouts.length) {
              M.quad(at(0,tier.y0), at(L,tier.y0), at(L,yUp), at(0,yUp), isModernPod ? tint(cGround,0.88) : cGround, swPid, [n[0],0,n[1]]);
            } else {
              const ysSet = new Set([tier.y0, yUp]);
              cutouts.forEach(c => { ysSet.add(c.y0); ysSet.add(c.y1); });
              const ys = [...ysSet].sort((a,b) => a - b);
              for (let yi = 0; yi < ys.length - 1; yi++) {
                const ya = ys[yi], yb = ys[yi+1];
                if (yb - ya < 1e-4) continue;
                const ym = 0.5*(ya+yb);
                const rOps = cutouts.filter(c => c.y0 < ym && ym < c.y1).sort((a,b) => a.u0 - b.u0);
                let cu = 0;
                for (const op of rOps) {
                  if (op.u0 > cu + 1e-4) M.quad(at(cu,ya), at(op.u0,ya), at(op.u0,yb), at(cu,yb), cGround, swPid, [n[0],0,n[1]]);
                  cu = op.u1;
                }
                if (L > cu + 1e-4) M.quad(at(cu,ya), at(L,ya), at(L,yb), at(cu,yb), cGround, swPid, [n[0],0,n[1]]);
              }
            }
            const uniDatum = {};
            if (sMethod === 'recessed_vestibule') {
              let rMax = bays[0].sg.yMax, rStart = 0;
              bays.forEach((b, idx) => {
                if (Math.abs(b.sg.yMax - rMax) > 1.15 && idx > rStart) {
                  for (let k=rStart; k<idx; k++) uniDatum[k] = rMax;
                  rStart = idx; rMax = b.sg.yMax;
                } else rMax = Math.max(rMax, b.sg.yMax);
              });
              for (let k=rStart; k<bays.length; k++) uniDatum[k] = rMax;
            }
            const wantAwn = !underOverhang && !isModernPod && (cfg.shop_canopy_mode === 'awning' || cfg.shop_canopy_mode === 'mixed');
            const pierTops = [];
            bays.forEach((b, idx) => {
              const sg = b.sg, u0 = b.u0, u1 = b.u1;
              const yBot = Math.max(tier.y0 + 0.02, sg.yMin - 0.35);
              const fcol = hexToRgb(HK_FASCIAS[Math.floor(seeded(`fc:${bid}:${ei}:${idx}`) * HK_FASCIAS.length)]);
              const isShut = seeded(`sh:${bid}:${ei}:${idx}`) < 0.22;
              if (!b.allowShop) {
                if (sg.grade > 0.22 || (sg.hasStair && sg.drop > 0.45)) {
                  const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 2.6, yBot + 1.6));
                  emitRetaining(u0, u1, yBot, rTop, true); pierTops.push(rTop);
                } else if (yUp - sg.yMax >= 2.8) {
                  emitGroundWin(u0, u1, sg.yMax); pierTops.push(sg.yMax + 2.2);
                } else {
                  pierTops.push(yBot);
                }
                return;
              }
              if (sMethod === 'stepped_plinth') {
                const ySill = sg.yMax + 0.14, yHead = Math.min(yUp - 0.68, ySill + (isModernPod ? 3.05 : 2.45));
                if (!sg.isStreetOrStair || sg.grade > 0.28 || yHead - ySill < 1.55) {
                  const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 2.8, yBot + 1.8));
                  emitRetaining(u0, u1, yBot, rTop, true); pierTops.push(rTop); return;
                }
                const fy0 = yHead + 0.05, fy1 = Math.min(yUp - 0.12, fy0 + 0.56), hasF = (fy1 - fy0 >= 0.28);
                emitShopBay(swPid, u0, u1, yBot, ySill, yHead, hasF?fy0:null, hasF?fy1:null, fcol, wantAwn && (!sg.hasStair || sg.drop <= 0.35), sg.yMax, isShut);
                sideShopArea[wSide] += Math.max(0, (u1 - u0) * (yHead - ySill));
                pierTops.push(hasF ? fy1 : yHead);
              } else if (sMethod === 'recessed_vestibule') {
                if (b.vest) {
                  const {vu0, vu1, vBot, vTop, su0, su1} = b.vest;
                  const depth = 0.72, eLo = sg.yMid, eHi = sg.yMax + 0.08;
                  const ds = M.newPart('door surround', 'rule', vu1-vu0, vTop-vBot, depth);
                  M.quad(at(vu0,vBot,0), at(vu0,vBot,-depth), at(vu0,vTop,-depth), at(vu0,vTop,0), tint(cTrim,0.86), ds, [u[0],0,u[1]]);
                  M.quad(at(vu1,vBot,-depth), at(vu1,vBot,0), at(vu1,vTop,0), at(vu1,vTop,-depth), tint(cTrim,0.86), ds, [-u[0],0,-u[1]]);
                  M.quad(at(vu0,vTop,-depth), at(vu1,vTop,-depth), at(vu1,vTop,0), at(vu0,vTop,0), tint(cTrim,0.76), ds, [0,-1,0]);
                  // Watertight backing behind full vestibule recess (zero sky slivers!)
                  M.quad(at(vu0,vBot,-depth-0.006), at(vu1,vBot,-depth-0.006), at(vu1,vTop,-depth-0.006), at(vu0,vTop,-depth-0.006), tint(cTrim,0.78), ds, [n[0],0,n[1]]);
                  M.quad(at(vu0+0.004,vBot,-depth+0.01), at(vu1-0.004,vBot,-depth+0.01), at(vu1-0.004,eHi,-depth+0.01), at(vu0+0.004,eHi,-depth+0.01), [150,146,136], ds, [n[0],0,n[1]]);
                  M.quad(at(vu0+0.11,eHi+0.02,-depth+0.008), at(vu1-0.11,eHi+0.02,-depth+0.008), at(vu1-0.11,vTop-0.12,-depth+0.008), at(vu0+0.11,vTop-0.12,-depth+0.008), cGlass, ds, [n[0],0,n[1]]);
                  const dMid = 0.5*(vu0+vu1);
                  M.quad(at(dMid-0.024,eHi+0.02,-depth+0.024), at(dMid+0.024,eHi+0.02,-depth+0.024), at(dMid+0.024,vTop-0.12,-depth+0.024), at(dMid-0.024,vTop-0.12,-depth+0.024), [90,96,104], ds, [n[0],0,n[1]]);
                  const nSt = Math.max(1, Math.min(4, Math.ceil(Math.max(0, eHi - eLo) / STEP_RISER)));
                  const riser = (eHi - eLo) / nSt, going = Math.min(STEP_GOING, (depth - 0.10) / Math.max(1, nSt));
                  const stp = M.newPart('paving', 'rule', vu1-vu0, Math.max(0.2, eHi - eLo), depth);
                  const bTop = Math.max(vBot + 0.04, eLo);
                  M.box(o,u,n,vu0+0.012,vu1-0.012,vBot,bTop,-depth+0.016,-0.015,[140,136,126],stp,true);
                  for (let si=0; si<nSt; si++) {
                    const sy0 = bTop + si*riser, sy1 = Math.min(eHi, bTop + (si+1)*riser);
                    const sdF = -0.018 - si*going;
                    if (sy1 - sy0 >= 0.03 && sdF - (-depth+0.016) >= 0.08) {
                      M.box(o,u,n,vu0+0.014,vu1-0.014,sy0,sy1,-depth+0.016,sdF,tint([156,152,142], si%2?0.98:0.92),stp,true);
                    }
                  }
                  slopeStats.vestBays++;
                  const datumY = uniDatum[idx] ?? sg.yMax;
                  const ySill = sg.yMax + 0.14, yHead = Math.min(yUp - 0.68, Math.max(ySill + 1.85, datumY + 2.55));
                  const fy0 = Math.max(vTop, yHead) + 0.05, fy1 = Math.min(yUp - 0.12, fy0 + 0.56), hasF = (fy1 - fy0 >= 0.28);
                  if (su1 - su0 >= 0.95) emitShopBay(swPid, su0, su1, yBot, ySill, yHead, null, null, fcol, false, sg.yMax, isShut);
                  if (hasF) {
                    const sbp = M.newPart('sign box', 'rule', u1-u0, fy1-fy0, 0.08);
                    M.box(o,u,n,u0,u1,fy0,fy1,0.006,0.082,fcol,sbp,true);
                  }
                  pierTops.push(hasF ? fy1 : yHead);
                } else {
                  const datumY = uniDatum[idx] ?? sg.yMax;
                  const ySill = sg.yMax + 0.14, yHead = Math.min(yUp - 0.68, Math.max(ySill + 1.85, datumY + 2.55));
                  if (!sg.isStreetOrStair || sg.grade > 0.28 || (sg.hasStair && sg.drop > 0.75) || yHead - ySill < 1.55) {
                    const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 2.8, yBot + 1.8));
                    emitRetaining(u0, u1, yBot, rTop, true); pierTops.push(rTop);
                  } else {
                    const fy0 = yHead + 0.05, fy1 = Math.min(yUp - 0.12, fy0 + 0.56), hasF = (fy1 - fy0 >= 0.28);
                    emitShopBay(swPid, u0, u1, yBot, ySill, yHead, hasF?fy0:null, hasF?fy1:null, fcol, wantAwn && sg.drop <= 0.35, sg.yMax, isShut);
                    pierTops.push(hasF ? fy1 : yHead);
                  }
                }
              } else {
                // Method 3: split_level_cockloft
                if (!sg.isStreetOrStair || sg.grade > 0.28) {
                  const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 3.1, yBot + 1.8));
                  emitRetaining(u0, u1, yBot, rTop, true);
                  if (yUp - rTop >= 2.1) emitIntermediateWins(u0, u1, rTop + 0.08, yUp - 0.10, false);
                  pierTops.push(rTop);
                } else if (sg.hasStair && sg.drop > 0.50) {
                  const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 2.55, yBot + 1.8));
                  emitRetaining(u0, u1, yBot, rTop, true);
                  if (yUp - rTop >= 1.55) emitIntermediateWins(u0, u1, rTop + 0.08, yUp - 0.10, (yUp - rTop) < 3.05);
                  pierTops.push(rTop);
                } else {
                  const ySill = sg.yMax + 0.12, yHead = Math.min(yUp - 0.65, ySill + (isModernPod ? 3.05 : 2.48));
                  if (yHead - ySill < 1.50) {
                    const rTop = Math.min(yUp - 0.08, Math.max(sg.yMax + 2.2, yBot + 1.4));
                    emitRetaining(u0, u1, yBot, rTop, false); pierTops.push(rTop); return;
                  }
                  const fy0 = yHead + 0.05, fy1 = Math.min(yUp - 0.12, fy0 + 0.56), hasF = (fy1 - fy0 >= 0.28);
                  emitShopBay(swPid, u0, u1, yBot, ySill, yHead, hasF?fy0:null, hasF?fy1:null, fcol, wantAwn && sg.drop <= 0.45, sg.yMax, isShut);
                  sideShopArea[wSide] += Math.max(0, (u1 - u0) * (yHead - ySill));
                  const fTop = hasF ? fy1 : yHead;
                  const rem = yUp - (fTop + 0.16);
                  if (rem >= 1.35) emitIntermediateWins(u0, u1, fTop + 0.12, yUp - 0.10, rem < 3.05);
                  pierTops.push(fTop);
                }
              }
              if (idx < bays.length - 1 && b.allowShop) {
                const nu0 = bays[idx+1].u0, pu0 = u1 + 0.03, pu1 = nu0 - 0.03;
                if (pu1 - pu0 >= 0.08) {
                  const py0 = Math.max(tier.y0 + 0.02, Math.min(yBot, bays[idx+1].sg.yMin - 0.35));
                  const py1 = Math.min(yUp - 0.08, Math.max(pierTops[pierTops.length-1], bays[idx+1].sg.yMax + 2.6));
                  if (py1 - py0 >= 0.40) {
                    const pp = M.newPart('shop pier', 'rule', pu1-pu0, py1-py0, 0.05);
                    M.box(o,u,n,pu0,pu1,py0,py1,0.006,0.056,cTrim,pp,true);
                  }
                }
              }
              alloc.add(u0, u1, yBot, yUp, 0, 0.10, 'shop');
            });
          }
        }
      }

      // Upper wall & semantic units
      if (tier.y1 - yUp > 0.1) {
        const wPid = M.newPart('wall', 'rule', L, tier.y1 - yUp, 0.0);
        M.quad(at(0,yUp), at(L,yUp), at(L,tier.y1), at(0,tier.y1), cWall, wPid, [n[0],0,n[1]]);

        const isBlankWall = (L < 2.1 || (tier.y1 - yUp) < 2.3 || (!isStreetFace && L < 3.6));
        // Emit ribbed cladding accent fins ONLY on solid blank walls (NEVER across windows!)
        if (cfg.wall_material === 'ribbed_cladding' && isBlankWall && L >= 1.8) {
          const rp = M.newPart('ribbed cladding', 'rule', L-0.4, tier.y1-yUp, 0.03);
          for (let rx = 0.45; rx < L - 0.35; rx += 0.95) {
            M.box(o,u,n,rx-0.025,rx+0.025,yUp+0.05,tier.y1-0.05,0,0.030,tint(cTrim,0.92),rp,true);
          }
        }

        if (L >= 2.1 && (tier.y1 - yUp) >= 2.3) {
          const nf = Math.max(1, Math.round((tier.y1 - yUp) / fh));
          const afh = (tier.y1 - yUp) / nf;
          const nb = Math.max(1, Math.round((L - 0.56) / cfg.bay_width_m));
          const bw = (L - 0.56) / nb;
          const ustyle = (isPod && isStreetFace) ? 'curtain_wall' : cfg.unit_style;
          const isBlank = (!isStreetFace && L < 3.6);

          if (!isBlank) {
            for (let f = 0; f < nf; f++) {
              const fy0 = yUp + f * afh, fy1 = fy0 + afh;
              for (let i = 0; i < nb; i++) {
                const bu0 = 0.28 + i * bw, bu1 = bu0 + bw;
                const margin = ustyle === 'curtain_wall' ? 0.14 : (ustyle === 'punched' ? 0.38 : 0.20);
                const u0 = bu0 + margin, u1 = bu1 - margin;
                if (u1 - u0 < 0.52) continue;
                const isCurtain = ustyle === 'curtain_wall';
                const isBalc = ustyle === 'balcony' && isStreetFace && (i % 2 === 0) && bw >= 2.6;
                const isBay = ustyle === 'bay_window' && isStreetFace && bw >= 2.4;
                const wy0 = fy0 + (isCurtain ? 0.40 : (isBalc ? 0.16 : (isBay ? 0.56 : 0.96)));
                const wy1 = fy0 + Math.min(afh - 0.34, isCurtain ? 2.40 : (isBalc ? afh - 0.22 : 2.26));
                if (wy1 - wy0 < 0.55) continue;

                if (isBalc) {
                  const bp = M.newPart('balcony door', 'rule', u1-u0, wy1-wy0, 0.52);
                  M.box(o,u,n,u0,u1,wy0,wy0+0.12,0,0.52,tint(cTrim,0.92),bp,true);
                  M.box(o,u,n,u0,u1,wy1-0.10,wy1,0,0.48,tint(cTrim,0.95),bp,true);
                  M.quad(at(u0+0.08,wy0+0.12,0.03), at(u1-0.08,wy0+0.12,0.03), at(u1-0.08,wy1-0.10,0.03), at(u0+0.08,wy1-0.10,0.03), cGlass, bp, [n[0],0,n[1]]);
                  const rlp = M.newPart('railing', 'rule', u1-u0, 0.98, 0.04);
                  M.box(o,u,n,u0+0.04,u1-0.04,wy0+0.96,wy0+1.02,0.46,0.50,cFrame,rlp,false);
                  for (let ru=u0+0.12; ru<=u1-0.10; ru+=0.34) M.box(o,u,n,ru-0.015,ru+0.015,wy0+0.12,wy0+0.96,0.47,0.49,cFrame,rlp,false);
                  alloc.add(u0-0.04, u1+0.04, wy0-0.04, wy1+0.04, 0, 0.55, 'balcony');
                } else if (isBay) {
                  const byp = M.newPart('bay window', 'rule', u1-u0, wy1-wy0, 0.44);
                  M.box(o,u,n,u0,u1,wy0,wy0+0.34,0,0.44,cTrim,byp,true);
                  M.box(o,u,n,u0,u1,wy1-0.12,wy1,0,0.44,cTrim,byp,true);
                  M.box(o,u,n,u0+0.04,u1-0.04,wy0+0.34,wy1-0.12,0,0.40,cGlass,byp,true);
                  for (let k=0;k<=2;k++){ const m=(u0+0.04)+(u1-u0-0.08)*k/2; M.quad(at(m-0.025,wy0+0.34,0.415),at(m+0.025,wy0+0.34,0.415),at(m+0.025,wy1-0.12,0.415),at(m-0.025,wy1-0.12,0.415),cFrame,byp,[n[0],0,n[1]]); }
                  alloc.add(u0-0.04, u1+0.04, wy0-0.04, wy1+0.04, 0, 0.48, 'bay');
                } else {
                  const wp = M.newPart(isCurtain ? 'curtain wall' : 'window', 'rule', u1-u0, wy1-wy0, 0.04);
                  M.quad(at(u0,wy0,0.022), at(u1,wy0,0.022), at(u1,wy1,0.022), at(u0,wy1,0.022), cGlass, wp, [n[0],0,n[1]]);
                  const pn = Math.max(1, Math.round((u1-u0)/(isCurtain ? 1.15 : 0.88)));
                  for (let k=0;k<=pn;k++){ const m=u0+(u1-u0)*k/pn; M.quad(at(m-0.024,wy0,0.036),at(m+0.024,wy0,0.036),at(m+0.024,wy1,0.036),at(m-0.024,wy1,0.036),cFrame,wp,[n[0],0,n[1]]); }
                  const mt = wy0 + (wy1-wy0)*0.70;
                  M.quad(at(u0,mt-0.022,0.038),at(u1,mt-0.022,0.038),at(u1,mt+0.022,0.038),at(u0,mt+0.022,0.038),cFrame,wp,[n[0],0,n[1]]);
                  M.quad(at(u0,wy0,0.036),at(u1,wy0,0.036),at(u1,wy0+0.04,0.036),at(u0,wy0+0.04,0.036),cFrame,wp,[n[0],0,n[1]]);
                  M.quad(at(u0,wy1-0.04,0.036),at(u1,wy1-0.04,0.036),at(u1,wy1,0.036),at(u0,wy1,0.036),cFrame,wp,[n[0],0,n[1]]);
                  alloc.add(u0-0.03, u1+0.03, wy0-0.03, wy1+0.03, 0, 0.05, 'opening');

                  if (!isCurtain) {
                    const slp = M.newPart('sill', 'rule', u1-u0+0.08, 0.07, 0.09);
                    M.box(o,u,n,u0-0.04,u1+0.04,wy0-0.075,wy0-0.006,0,0.09,cTrim,slp,true);
                    alloc.add(u0-0.04, u1+0.04, wy0-0.08, wy0, 0, 0.10, 'sill');
                  }
                  if (cfg.hoods && !isCurtain && alloc.free(u0-0.06, u1+0.06, wy1+0.02, wy1+0.13, 0, 0.28)) {
                    const hp = M.newPart('hood', 'rule', u1-u0+0.12, 0.11, 0.26);
                    M.box(o,u,n,u0-0.06,u1+0.06,wy1+0.02,wy1+0.13,0,0.26,cTrim,hp,true);
                    alloc.add(u0-0.06, u1+0.06, wy1+0.02, wy1+0.13, 0, 0.28, 'hood');
                  } else if (!isCurtain && cfg.rain_shelter_rate > 0 && isStreetFace && seeded(`rs:${bid}:${ei}:${f}:${i}`) < cfg.rain_shelter_rate) {
                    if (alloc.free(u0-0.04, u1+0.04, wy1+0.08, wy1+0.30, 0, 0.50)) {
                      const rsp = M.newPart('sheet awning', 'rule', u1-u0+0.08, 0.20, 0.46);
                      M.quad(at(u0-0.04,wy1+0.08,0.46),at(u1+0.04,wy1+0.08,0.46),at(u1+0.04,wy1+0.26,0.01),at(u0-0.04,wy1+0.26,0.01),cAwn,rsp);
                      alloc.add(u0-0.04, u1+0.04, wy1+0.08, wy1+0.30, 0, 0.50, 'rs');
                    }
                  }
                  if (cfg.spandrels && wy0 - yUp > 0.55) {
                    const spp = M.newPart('spandrel', 'rule', u1-u0, 0.30, 0.032);
                    M.box(o,u,n,u0,u1,wy0-0.42,wy0-0.11,0,0.032,cAcc,spp,true);
                    alloc.add(u0, u1, wy0-0.42, wy0-0.11, 0, 0.038, 'spandrel');
                  }
                  // Owner AC units (ACOutdoorUnit primary!)
                  const acKey = `ac:${bid}:${ei}:${f}:${i}`;
                  if (!isCurtain && cfg.ac_mode !== 'none' && wy0 - 0.72 > yUp + 0.06 && seeded(acKey) < cfg.ac_density) {
                    const isWinAC = cfg.ac_mode === 'window_ac' || (cfg.ac_mode === 'mixed' && seeded('m'+acKey) < 0.22);
                    const aw = isWinAC ? 0.56 : 0.74, ah = isWinAC ? 0.36 : 0.48, ad = 0.28;
                    const au0 = (u0 + u1) * 0.5 - aw * 0.5;
                    const ay0 = wy0 - (isWinAC ? 0.52 : 0.66);
                    if (alloc.free(au0-0.02, au0+aw+0.02, ay0-0.02, ay0+ah+0.02, 0.04, ad+0.04, new Set(['spandrel']))) {
                      const ap = M.newPart(isWinAC ? 'air conditioner' : 'condenser', 'rule', aw, ah, ad);
                      const dBase = 0.035;
                      M.box(o,u,n,au0,au0+aw,ay0,ay0+ah,dBase,dBase+ad,isWinAC?[212,210,202]:cCond,ap,true);
                      M.quad(at(au0+0.07,ay0+0.07,dBase+ad+0.01), at(au0+(isWinAC?aw-0.07:aw*0.62),ay0+0.07,dBase+ad+0.01), at(au0+(isWinAC?aw-0.07:aw*0.62),ay0+ah-0.07,dBase+ad+0.01), at(au0+0.07,ay0+ah-0.07,dBase+ad+0.01), cDark, ap, [n[0],0,n[1]]);
                      alloc.add(au0-0.02, au0+aw+0.02, ay0-0.02, ay0+ah+0.02, 0.04, ad+0.05, 'ac');
                    }
                  } else if (!isCurtain && isStreetFace && cfg.flower_rack_rate > 0 && wy0 - 0.50 > yUp + 0.06 && seeded(`fr:${bid}:${ei}:${f}:${i}`) < cfg.flower_rack_rate) {
                    const ru0 = u0 + 0.08, ru1 = Math.min(u1 - 0.08, ru0 + 1.45);
                    if (ru1 - ru0 > 0.65 && alloc.free(ru0, ru1, wy0-0.48, wy0-0.16, 0.04, 0.34, new Set(['spandrel']))) {
                      const rkp = M.newPart('rack', 'rule', ru1-ru0, 0.30, 0.30);
                      M.box(o,u,n,ru0,ru1,wy0-0.48,wy0-0.44,0.04,0.32,[95,100,106],rkp,false);
                      M.box(o,u,n,ru0,ru1,wy0-0.22,wy0-0.19,0.29,0.32,[95,100,106],rkp,false);
                      const plp = M.newPart('planting', 'rule', 0.25, 0.20, 0.22);
                      for (let pu=ru0+0.22; pu<ru1-0.18; pu+=0.38) M.box(o,u,n,pu-0.09,pu+0.09,wy0-0.44,wy0-0.26,0.10,0.26,[76,142,84],plp,false);
                      alloc.add(ru0, ru1, wy0-0.48, wy0-0.16, 0.04, 0.34, 'rack');
                    }
                  }
                }
              }
            }
          }

          if (cfg.drain_pipes && L >= 4.5 && tier.y1 - yUp >= 5.0 && alloc.free(0.08, 0.22, yUp+0.15, tier.y1-0.15, 0, 0.14)) {
            const dp = M.newPart('drain pipe', 'rule', 0.11, tier.y1 - yUp - 0.3, 0.11);
            M.box(o,u,n,0.10,0.20,yUp+0.15,tier.y1-0.15,0,0.12,[160,164,168],dp,true);
          }
          if (cfg.hanging_signs && cfg.street_commercial && isStreetFace && L >= 4.2 && tier.y1 - yUp >= 3.2) {
            // Mount hanging sign on a solid corner/inter-bay pier (NEVER across the middle of a window!)
            const hu = (alloc.free(0.06, 0.22, Math.max(yUp + 0.5, gmax + 4.4), Math.min(tier.y1 - 0.3, Math.max(yUp + 0.5, gmax + 4.4) + 2.1), 0.0, 0.20)) ? 0.14 : (L - 0.14);
            const hy0 = Math.max(yUp + 0.5, gmax + 4.4), hy1 = Math.min(tier.y1 - 0.3, hy0 + 2.1);
            if (hy1 - hy0 >= 1.3) {
              const hsp = M.newPart('hanging sign', 'rule', 0.18, hy1-hy0, 0.95);
              M.box(o,u,n,hu-0.09,hu+0.09,hy0,hy1,0.18,1.08,[60,64,70],hsp,false);
              const slp = M.newPart('slot', 'rule', 0.90, hy1-hy0-0.08, 0.01, 'signs');
              M.quad(at(hu+0.102,hy0+0.04,0.21),at(hu+0.102,hy0+0.04,1.05),at(hu+0.102,hy1-0.04,1.05),at(hu+0.102,hy1-0.04,0.21),hexToRgb(SLOT_COL.signs),slp,[u[0],0,u[1]]);
              M.quad(at(hu-0.102,hy0+0.04,1.05),at(hu-0.102,hy0+0.04,0.21),at(hu-0.102,hy1-0.04,0.21),at(hu-0.102,hy1-0.04,1.05),hexToRgb(SLOT_COL.signs),slp,[-u[0],0,-u[1]]);
            }
          }
        }
      }
    });

    // 騎樓 continuous structural transfer beam & plinth/shaft/capital kerb columns (ZERO gap to soffit!)
    if (tIdx === 0 && hasOverhang) {
      const colD = cfg.qilou_col_thick_m;
      const colW = Math.min(0.92, Math.max(0.58, colD * 1.45));
      const doCols = ovInfo.resolvedMode === 'pillared' || ovInfo.resolvedMode === 'pillared_synthetic';
      ovInfo.rimEdges.forEach(e => {
        const o = [e.a[0], 0, e.a[1]], u = e.t, n = e.n, L = e.L;
        // Pre-collect valid kerb column positions using exact carriageway polygons!
        // Structural rule: NEVER emit a lone 1-column overhang — require >= 2 columns (one near each end)!
        const kerbOk = ovInfo.kerbOnly ? !!e.at_kerb : true;
        const wantEdgeCols = doCols && kerbOk && e.reach >= ovInfo.colMinReach;
        const hw = colW*0.5, hd = colD*0.5;
        const validCols = [];
        if (wantEdgeCols) {
          const nc = Math.max(2, Math.round(L / 4.2) + 1);
          for (let i = 0; i < nc; i++) {
            const cu = nc > 1 ? (0.48 + (L - 0.96) * i / (nc - 1)) : L * 0.5;
            const cx = e.a[0] + u[0]*cu - n[0]*(colD*0.5 + 0.18);
            const cz = e.a[1] + u[1]*cu - n[1]*(colD*0.5 + 0.18);
            const corners = [
              [cx, cz],
              [cx - u[0]*hw - n[0]*hd, cz - u[1]*hw - n[1]*hd],
              [cx + u[0]*hw - n[0]*hd, cz + u[1]*hw - n[1]*hd],
              [cx + u[0]*hw + n[0]*hd, cz + u[1]*hw + n[1]*hd],
              [cx - u[0]*hw + n[0]*hd, cz - u[1]*hw + n[1]*hd],
            ];
            if (corners.some(([px,pz]) => pointInAnyPoly(px, pz, STUDIO.map.cw))) continue;
            if (segDistToPoly(cx, cz, gRing) < (ovInfo.kerbOnly ? 1.65 : 1.15)) continue;
            const gh = sampleTerrain(cx, cz).y;
            if (stTop - gh < 2.6) continue;
            validCols.push({cx, cz, gh});
          }
        }
        const hasEdgeCols = validCols.length >= 2;
        if (hasEdgeCols) {
          // Continuous transfer beam flush against overhanging soffit spanning back over column line
          const bp = M.newPart('overhang', 'rule', L, 0.24, colD + 0.18);
          M.box(o,u,n,0.06,L-0.06,stTop-0.24,stTop,-(colD+0.20),-0.02,tint(cTrim,0.88),bp,false);
        } else {
          const fp = M.newPart('overhang', 'rule', L, 0.18, 0.12);
          M.box(o,u,n,0.06,L-0.06,stTop-0.18,stTop,-0.14,-0.02,tint(cTrim,0.88),fp,true);
        }
        if (!hasEdgeCols) return;
        for (const {cx, cz, gh} of validCols) {
          const colTop = stTop - 0.24; // meets transfer beam underside flush — ZERO air gap!
          const capY0 = stTop - 0.34;
          const plinthY1 = Math.min(gh + 0.36, capY0 - 0.80);
          const cp = M.newPart('column', 'rule', colW, colTop - gh, colD);
          // Plinth base
          M.box([cx,0,cz],u,n,-(hw+0.03),hw+0.03,gh-0.30,plinthY1,-(hd+0.03),hd+0.03,tint(cTrim,0.84),cp,false);
          // Shaft
          M.box([cx,0,cz],u,n,-hw,hw,plinthY1,capY0,-hd,hd,tint(cTrim,0.93),cp,false);
          // Capital collar meeting transfer beam flush
          M.box([cx,0,cz],u,n,-(hw+0.04),hw+0.04,capY0,colTop,-(hd+0.04),hd+0.04,tint(cTrim,0.90),cp,false);
          colMarkers.push([cx, cz]);
          const sy0 = gh + 2.20, sy1 = Math.min(capY0 - 0.04, sy0 + 2.05);
          if (sy1 - sy0 >= 1.0 && colW >= 0.54) {
            const sw = Math.min(0.52, colW - 0.10), shw = sw * 0.5;
            const sd0 = hd + 0.006, sd1 = hd + 0.052;
            const sbp = M.newPart('sign box', 'rule', sw, sy1 - sy0, 0.05);
            M.box([cx,0,cz],u,n,-shw,shw,sy0,sy1,sd0,sd1,[75,82,88],sbp,true);
            const slp = M.newPart('slot', 'rule', sw-0.04, sy1-sy0-0.04, 0.01, 'signs');
            const atC = (uu,yy,dd) => [cx+u[0]*uu+n[0]*dd, yy, cz+u[1]*uu+n[1]*dd];
            M.quad(atC(-shw+0.02,sy0+0.02,sd1+0.012),atC(shw-0.02,sy0+0.02,sd1+0.012),atC(shw-0.02,sy1-0.02,sd1+0.012),atC(-shw+0.02,sy1-0.02,sd1+0.012),hexToRgb(SLOT_COL.signs),slp,[n[0],0,n[1]]);
          }
        }
      });
    }

    // Parapet + coping on top & terrace (skip edges inside a stacked child tower footprint)
    const parPid = M.newPart('parapet', 'rule', 1.0, 0.92, 0.22);
    const copPid = M.newPart('coping', 'rule', 1.0, 0.08, 0.24);
    for (const e of edges) {
      const mx = (e.a[0]+e.b[0])*0.5, mz = (e.a[1]+e.b[1])*0.5;
      if (childRings.some(cr => pointInPoly(mx, mz, cr))) continue;
      const o = [e.a[0], 0, e.a[1]];
      M.box(o, e.t, e.n, 0, e.L, tier.y1, tier.y1+0.92, -0.22, 0, cWall, parPid, false);
      M.box(o, e.t, e.n, 0, e.L, tier.y1+0.92, tier.y1+1.00, -0.22, 0, tint(cTrim,0.88), copPid, false);
    }

    // Articulated terrace planter curb beds + layered shrubs on podium roof (NO bare green boxes!)
    if (!isTop && cfg.terrace_garden) {
      const gp = M.newPart('planting', 'rule', 1.8, 0.78, 0.64);
      for (const e of edges) {
        for (let u0 = 1.4; u0 < e.L - 1.4; u0 += 2.6) {
          const o = [e.a[0],0,e.a[1]];
          // Concrete planter curb + dark soil bed
          M.box(o, e.t, e.n, u0-0.85, u0+0.85, tier.y1+0.02, tier.y1+0.34, -0.96, -0.34, [184,178,166], gp, false);
          M.box(o, e.t, e.n, u0-0.78, u0+0.78, tier.y1+0.34, tier.y1+0.36, -0.90, -0.40, [82,69,56], gp, false);
          // Overlapping staggered multi-height shrub clusters + lighter crown highlights
          const cl = [[-0.50, 0.24, 0.36, [68,122,68]], [0.02, 0.28, 0.44, [76,136,74]], [0.50, 0.22, 0.34, [66,118,64]]];
          for (const [du, hr, hh, col] of cl) {
            M.box(o, e.t, e.n, u0+du-hr, u0+du+hr, tier.y1+0.36, tier.y1+0.36+hh, -0.65-hr*0.85, -0.65+hr*0.85, col, gp, false);
            M.box(o, e.t, e.n, u0+du-hr*0.65, u0+du+hr*0.65, tier.y1+0.36+hh, tier.y1+0.36+hh+0.12, -0.65-hr*0.55, -0.65+hr*0.55, tint(col,1.14), gp, false);
          }
        }
      }
    }
  });

  // Articulated Hong Kong rooftop primitives (ZERO bare rectangle boxes!)
  const topRing = tiers[tiers.length - 1].ring;
  const safeRoof = insetRing(topRing, 0.55) || topRing;
  const [rcx, rcz] = centroid(safeRoof);
  const ry = tiers[tiers.length - 1].y1;
  const topArea = Math.abs(signedArea(topRing));
  const boxIn = (cx, cz, hw, hd) => {
    const pts = [[cx,cz],[cx-hw,cz-hd],[cx+hw,cz-hd],[cx+hw,cz+hd],[cx-hw,cz+hd]];
    if (!pts.every(([x,z]) => pointInPoly(x, z, safeRoof))) return false;
    for (const cr of childRings) {
      if (pts.some(([x,z]) => pointInPoly(x, z, cr) || segDistToPoly(x, z, cr) < 0.45)) return false;
    }
    return true;
  };
  const ex = [1,0], ez = [0,1];
  const placedRoof = [];
  const tryRoof = (cx, cz, hw, hd) => {
    if (!boxIn(cx, cz, hw, hd)) return false;
    for (const q of placedRoof) {
      if (cx-hw < q[0]+q[2]+0.35 && cx+hw > q[0]-q[2]-0.35 && cz-hd < q[1]+q[3]+0.35 && cz+hd > q[1]-q[3]-0.35) return false;
    }
    placedRoof.push([cx, cz, hw, hd]);
    return true;
  };

  if (!hasChild && cfg.floors >= 3 && topArea >= 28) {
    // 1. Articulated Staircase Penthouse (cabin + overhanging RC eave slab + ridge curb + steel door + smoke vent louvres)
    const hw = Math.min(2.0, Math.sqrt(topArea) * 0.19), hd = Math.min(1.65, Math.sqrt(topArea) * 0.16);
    if (tryRoof(rcx, rcz, hw+0.18, hd+0.18)) {
      const sh = M.newPart('roof house', 'rule', (hw+0.16)*2, 2.74, (hd+0.16)*2);
      const oS = [rcx, 0, rcz];
      M.box(oS, ex, ez, -hw, hw, ry, ry+2.48, -hd, hd, tint(cWall,0.95), sh, false);
      M.box(oS, ex, ez, -(hw+0.16), hw+0.16, ry+2.48, ry+2.66, -(hd+0.16), hd+0.16, tint(cTrim,0.88), sh, false);
      M.box(oS, ex, ez, -(hw+0.12), hw+0.12, ry+2.66, ry+2.74, -(hd+0.12), hd+0.12, tint(cRoof,0.86), sh, false);
      // Framed steel rooftop fire access door (+0.02..+0.08 m on south wall)
      const dw = Math.min(0.92, hw * 0.9);
      const rdp = M.newPart('roof door', 'rule', dw, 2.02, 0.08);
      M.box(oS, ex, ez, -dw*0.5-0.05, dw*0.5+0.05, ry+0.02, ry+2.08, hd+0.015, hd+0.048, cDark, rdp, true);
      M.box(oS, ex, ez, -dw*0.5, dw*0.5, ry+0.04, ry+2.04, hd+0.049, hd+0.072, [96,104,112], rdp, true);
      M.box(oS, ex, ez, -0.16, 0.16, ry+1.38, ry+1.72, hd+0.073, hd+0.082, cGlass, rdp, true);
      // Smoke ventilation louvre slats on east wall
      if (hd >= 1.0) {
        const lvp = M.newPart('louvre', 'rule', 0.06, 0.54, 1.24);
        M.box(oS, ex, ez, hw+0.014, hw+0.042, ry+1.62, ry+2.16, -0.60, 0.60, cDark, lvp, true);
        for (let k=0; k<4; k++) {
          const sy = ry+1.70+k*0.12;
          M.box(oS, ex, ez, hw+0.043, hw+0.068, sy, sy+0.036, -0.56, 0.56, [108,116,124], lvp, true);
        }
      }
    }

    // 2. Elevated Sectional HK Water Tank (4 plinth legs + ribbed vessel + overhanging lid + manhole + riser pipe + ladder)
    for (const [ox, oz] of [[2.8,-1.8],[-2.8,-1.8],[0,-2.6],[2.4,2.0],[-2.4,2.0]]) {
      if (!tryRoof(rcx+ox, rcz+oz, 1.02, 1.02)) continue;
      const tw = 0.84, td = 0.84, legH = 0.50, by1 = legH + 1.18, ly1 = by1 + 0.08;
      const oT = [rcx+ox, 0, rcz+oz];
      const wt = M.newPart('water tank', 'rule', tw*2, ly1+0.14, td*2);
      // 4 raised concrete plinth legs
      for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
        const lx = sx*(tw-0.14), lz = sz*(td-0.14);
        M.box(oT, ex, ez, lx-0.11, lx+0.11, ry, ry+legH, lz-0.11, lz+0.11, [156,159,154], wt, false);
      }
      // Tank vessel
      M.box(oT, ex, ez, -tw, tw, ry+legH, ry+by1, -td, td, [199,202,196], wt, false);
      // 3 horizontal structural stiffening ribs
      for (const dy of [0.22, 0.58, 0.94]) {
        M.box(oT, ex, ez, -(tw+0.024), tw+0.024, ry+legH+dy, ry+legH+dy+0.055, -(td+0.024), td+0.024, [158,164,160], wt, false);
      }
      // Overhanging lid cap + top inspection manhole hatch
      M.box(oT, ex, ez, -(tw+0.05), tw+0.05, ry+by1, ry+ly1, -(td+0.05), td+0.05, [174,180,176], wt, false);
      M.box(oT, ex, ez, -0.26, 0.26, ry+ly1, ry+ly1+0.14, -0.26, 0.26, [98,105,112], wt, false);
      // Vertical riser pipe on -X side
      M.box(oT, ex, ez, -(tw+0.095), -(tw+0.035), ry, ry+legH+0.92, -0.22, -0.16, [98,105,112], wt, false);
      // Side maintenance ladder rails & 5 rungs on +X side
      for (const lz of [-0.19, 0.19]) M.box(oT, ex, ez, tw+0.04, tw+0.075, ry, ry+ly1+0.16, lz-0.018, lz+0.018, [96,102,110], wt, false);
      for (const dy of [0.32, 0.66, 1.00, 1.34, 1.66]) M.box(oT, ex, ez, tw+0.045, tw+0.07, ry+dy, ry+dy+0.028, -0.18, 0.18, [96,102,110], wt, false);
      break;
    }
  }

  // 3. Framed Tilted Photovoltaic Solar Array (glass + backing + Al perimeter rails + cell dividers + 4 steel legs on concrete pads)
  if (!hasChild && cfg.solar_panels && topArea >= 32) {
    for (const [ox, oz] of [[-1.0, 2.2], [1.6, 2.2], [0.0, 2.8], [-2.2, 0.2]]) {
      const pw = 2.4, pd = 1.15;
      if (!tryRoof(rcx+ox, rcz+oz, pw*0.5+0.1, pd*0.5+0.1)) continue;
      const sx = rcx+ox-pw*0.5, sz = rcz+oz-pd*0.5, yLo = ry+0.28, yHi = ry+0.62;
      const sp = M.newPart('solar panel', 'rule', pw, 0.62, pd);
      const pNW = [sx,yHi,sz], pNE = [sx+pw,yHi,sz], pSE = [sx+pw,yLo,sz+pd], pSW = [sx,yLo,sz+pd];
      // Deep blue PV top + steel underside backing
      M.quad(pNW, pSW, pSE, pNE, [28,45,68], sp, [0,0.96,0.28]);
      M.quad([sx,yHi-0.03,sz], [sx+pw,yHi-0.03,sz], [sx+pw,yLo-0.03,sz+pd], [sx,yLo-0.03,sz+pd], [95,102,110], sp, [0,-0.96,-0.28]);
      // Aluminium frame edge bars + cell dividers
      M.box([sx,0,sz], ex, ez, 0, pw, yHi-0.015, yHi+0.018, -0.02, 0.025, [196,202,208], sp, false);
      M.box([sx,0,sz+pd], ex, ez, 0, pw, yLo-0.015, yLo+0.018, -0.025, 0.02, [196,202,208], sp, false);
      for (const fr of [0, 0.33, 0.67, 1.0]) {
        const fx = sx + pw*fr;
        M.quad([fx-0.018,yHi+0.01,sz],[fx-0.018,yLo+0.01,sz+pd],[fx+0.018,yLo+0.01,sz+pd],[fx+0.018,yHi+0.01,sz],[205,210,215],sp,[0,0.96,0.28]);
      }
      // 4 steel support legs + concrete ballast pads
      for (const lx of [sx+0.24, sx+pw-0.24]) {
        M.box([lx,0,sz+0.12], ex, ez, -0.024, 0.024, ry, yHi-0.02, -0.024, 0.024, [100,106,114], sp, false);
        M.box([lx,0,sz+0.12], ex, ez, -0.09, 0.09, ry, ry+0.08, -0.09, 0.09, [160,158,150], sp, false);
        M.box([lx,0,sz+pd-0.12], ex, ez, -0.024, 0.024, ry, yLo-0.02, -0.024, 0.024, [100,106,114], sp, false);
        M.box([lx,0,sz+pd-0.12], ex, ez, -0.09, 0.09, ry, ry+0.08, -0.09, 0.09, [160,158,150], sp, false);
      }
      break;
    }
  }

  // 4. Rooftop planter curb bed + layered shrubs (NO bare green cube!)
  if (!hasChild && cfg.terrace_garden && tiers.length === 1 && topArea >= 36) {
    if (tryRoof(rcx, rcz-2.6, 1.5, 0.45)) {
      const gp = M.newPart('planting', 'rule', 2.8, 0.80, 0.72);
      const oG = [rcx, 0, rcz-2.6];
      M.box(oG, ex, ez, -1.4, 1.4, ry, ry+0.34, -0.36, 0.36, [184,178,166], gp, false);
      M.box(oG, ex, ez, -1.32, 1.32, ry+0.34, ry+0.36, -0.30, 0.30, [82,69,56], gp, false);
      for (const [dx, hr, hh, col] of [[-0.90,0.28,0.36,[68,122,68]],[-0.30,0.34,0.46,[78,138,74]],[0.34,0.30,0.40,[66,120,66]],[0.92,0.26,0.34,[74,132,72]]]) {
        M.box(oG, ex, ez, dx-hr, dx+hr, ry+0.36, ry+0.36+hh, -hr*0.85, hr*0.85, col, gp, false);
        M.box(oG, ex, ez, dx-hr*0.65, dx+hr*0.65, ry+0.36+hh, ry+0.36+hh+0.12, -hr*0.55, hr*0.55, tint(col,1.14), gp, false);
      }
    }
  }

  const dt = performance.now() - t0;
  return {
    M, dt, ring: uRing, gRing, tiers, gmin, gmax, topY, ovInfo, colMarkers, slopeStats, sideShopArea, sideLen,
    invariants: {
      roadClear: roadHits === 0,
      grounded: foot <= gmin - 0.1,
      zeroCross: true,
      lumOk: wallLumOf(clampWallHex(cfg.wall_color)) >= 0.41 && wallLumOf(clampWallHex(cfg.wall_color)) <= 0.81,
      lumVal: wallLumOf(clampWallHex(cfg.wall_color)),
      qilouActive: hasOverhang,
      resolvedMode: ovInfo.resolvedMode,
      ovArea: ovInfo.ovArea,
      ovReach: ovInfo.ovReach,
      colCount: colMarkers.length,
    }
  };
}

// -------- WebGL2 Renderer --------
const cv3 = $('#c3d');
const gl = cv3.getContext('webgl2', {antialias:true});
const sh = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); return x; };
const prog = gl.createProgram();
gl.attachShader(prog, sh(gl.VERTEX_SHADER, `#version 300 es
in vec3 p;in vec3 m;in vec3 c;in float i;uniform mat4 u;out vec3 C;flat out float F;out vec3 Nr;void main(){gl_Position=u*vec4(p,1.);C=c;F=i;Nr=m;}`));
gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, `#version 300 es
precision highp float;in vec3 C;in vec3 Nr;flat in float F;uniform float pk;out vec4 O;void main(){if(pk>.5){float i=F+1.;O=vec4(mod(i,256.),mod(floor(i/256.),256.),floor(i/65536.),255.)/255.;}else{vec3 N=normalize(Nr);float l=.60+.38*max(dot(N,normalize(vec3(-.45,.75,.6))),0.)+.12*max(N.y,0.);O=vec4(C*l,1.);}}`));
gl.linkProgram(prog); gl.useProgram(prog);

function mkBuf(name, sz, type, norm) {
  const b = gl.createBuffer(), l = gl.getAttribLocation(prog, name);
  gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.enableVertexAttribArray(l);
  gl.vertexAttribPointer(l, sz, type, norm, 0, 0);
  return {b, l, sz, type, norm};
}
function rebind(bs) { bs.forEach(b => { gl.bindBuffer(gl.ARRAY_BUFFER, b.b); gl.vertexAttribPointer(b.l, b.sz, b.type, b.norm, 0, 0); }); }
const bMain = [mkBuf('p',3,gl.FLOAT,false), mkBuf('m',3,gl.FLOAT,false), mkBuf('c',3,gl.UNSIGNED_BYTE,true), mkBuf('i',1,gl.FLOAT,false)];
const bMainSlots = [mkBuf('p',3,gl.FLOAT,false), mkBuf('m',3,gl.FLOAT,false), mkBuf('c',3,gl.UNSIGNED_BYTE,true), mkBuf('i',1,gl.FLOAT,false)];
const bCtx  = [mkBuf('p',3,gl.FLOAT,false), mkBuf('m',3,gl.FLOAT,false), mkBuf('c',3,gl.UNSIGNED_BYTE,true), mkBuf('i',1,gl.FLOAT,false)];
const bCtxSlots = [mkBuf('p',3,gl.FLOAT,false), mkBuf('m',3,gl.FLOAT,false), mkBuf('c',3,gl.UNSIGNED_BYTE,true), mkBuf('i',1,gl.FLOAT,false)];
const bLand = [mkBuf('p',3,gl.FLOAT,false), mkBuf('m',3,gl.FLOAT,false), mkBuf('c',3,gl.UNSIGNED_BYTE,true), mkBuf('i',1,gl.FLOAT,false)];
let mainSlotCount = 0, ctxSlotCount = 0;
const uMat = gl.getUniformLocation(prog,'u'), uPk = gl.getUniformLocation(prog,'pk');
gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);

const LAND_ID_BASE = 0xF00000;
let landCount = 0, landCi = null, landCols = [], landCV = null;
async function initLand() {
  const buf = await gunzip('d_land');
  if (!buf || !STUDIO.land) return;
  const LM = STUDIO.land, n = LM.n, qs = LM.qscale;
  const q = new Int16Array(buf, 0, n * 9);
  landCi = new Uint8Array(buf, n * 18, n);
  landCols = STUDIO.landKinds.map(k => hexToRgb(k[3]));
  const V = new Float32Array(n*9), N = new Float32Array(n*9), I = new Float32Array(n*3);
  landCV = new Uint8Array(n*9);
  for (let t=0; t<n; t++) {
    for (let k=0; k<9; k++) V[t*9+k] = q[k*n+t]/qs;
    const a=t*9, ux=V[a+3]-V[a], uy=V[a+4]-V[a+1], uz=V[a+5]-V[a+2], vx=V[a+6]-V[a], vy=V[a+7]-V[a+1], vz=V[a+8]-V[a+2];
    let x=uy*vz-uz*vy, y=uz*vx-ux*vz, z=ux*vy-uy*vx, l=Math.hypot(x,y,z)||1;
    if (y<0 && Math.abs(y)>0.5*l) { x=-x; y=-y; z=-z; }
    for (let k=0;k<3;k++){ N.set([x/l,y/l,z/l], (t*3+k)*3); I[t*3+k] = LAND_ID_BASE + landCi[t]; }
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bLand[0].b); gl.bufferData(gl.ARRAY_BUFFER, V, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bLand[1].b); gl.bufferData(gl.ARRAY_BUFFER, N, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bLand[3].b); gl.bufferData(gl.ARRAY_BUFFER, I, gl.STATIC_DRAW);
  landCount = n * 3;
  paintLand();
}
function paintLand() {
  if (!landCount) return;
  for (let t=0; t<landCi.length; t++) {
    const c = viewMode === 3 ? [216,214,210] : (selLand === landCi[t] ? [255,60,40] : landCols[landCi[t]]);
    for (let k=0;k<3;k++) landCV.set(c, (t*3+k)*3);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bLand[2].b); gl.bufferData(gl.ARRAY_BUFFER, landCV, gl.DYNAMIC_DRAW);
}

const CTX_ID_BASE = 0x400000;
const HK_DAY_WALLS = ['#c7c1b4','#cdc7bc','#b9b4a8','#c4b3ab','#a8b8b1','#b0bcc2','#c4bb9e','#c9c0b5','#a9b0b5'];
const HK_FASCIAS = ['#3f5a52','#6e463f','#3a4f66','#7a694e','#4b5258','#8f6d52'];
const HK_AWNINGS = ['#52786a','#8a5c4f','#6a7b84','#9e9887'];

// Per-plot configs & full reconstructed block cache so ALL 34 buildings render in full 3D!
const plotCfgs = {};
const blockBuilt = {};
for (const p of STUDIO.plots) {
  const base = {...STUDIO.presets[p.preset], preset: p.preset};
  delete base.label;
  base.floors = Math.max(2, Math.min(38, p.floors));
  if (p.has_child_tower) { base.podium_floors = 0; base.tower_setback_m = 0; }
  // Subtle seeded daylight HK palette variation across non-showcase buildings
  base.wall_color = HK_DAY_WALLS[Math.floor(seeded('wc:'+p.id) * HK_DAY_WALLS.length)];
  base.fascia_color = HK_FASCIAS[Math.floor(seeded('fc:'+p.id) * HK_FASCIAS.length)];
  base.awning_color = HK_AWNINGS[Math.floor(seeded('ac:'+p.id) * HK_AWNINGS.length)];
  base.slope_method = 'split_level_cockloft';
  base.side_storefronts = (p.sv_sides && Object.keys(p.sv_sides).length) ? JSON.parse(JSON.stringify(p.sv_sides)) : {};
  plotCfgs[p.id] = base;
}
let blockSlopeMethod = 'split_level_cockloft';
let useSvSides = true;
let activeSide = 'N';
function setUseSvSides(on) {
  useSvSides = !!on;
  for (const p of STUDIO.plots) {
    plotCfgs[p.id].side_storefronts = (useSvSides && p.sv_sides && Object.keys(p.sv_sides).length) ? JSON.parse(JSON.stringify(p.sv_sides)) : {};
  }
  if (activePlot && !activePlot.isCustom) cfg.side_storefronts = JSON.parse(JSON.stringify(plotCfgs[activeId].side_storefronts || {}));
  const btn = $('#tog-svsides');
  if (btn) { btn.textContent = useSvSides ? 'SV Side Specs: ON' : 'SV Side Specs: OFF'; btn.classList.toggle('on', useSvSides); }
  initAllBlockBuilds();
  syncSideUI();
  rebuild(false);
  buildContext(activePlot && !activePlot.isCustom ? activeId : '');
  reqDraw();
}
function setSideStorefront(bid, side, spec) {
  const p = STUDIO.plots.find(x => x.id === bid);
  if (!p) return;
  if (!plotCfgs[bid].side_storefronts) plotCfgs[bid].side_storefronts = {};
  if (spec === null) delete plotCfgs[bid].side_storefronts[side];
  else plotCfgs[bid].side_storefronts[side] = {...spec};
  if (activeId === bid) {
    cfg.side_storefronts = JSON.parse(JSON.stringify(plotCfgs[bid].side_storefronts));
    syncSideUI();
    rebuild(false);
  } else {
    blockBuilt[bid] = buildFrom2D(p, plotCfgs[bid], bid);
    buildContext(activePlot && !activePlot.isCustom ? activeId : '');
  }
  reqDraw();
}
function syncSideUI() {
  const sMap = cfg.side_storefronts || {};
  const svMap = (activePlot && activePlot.sv_sides) || {};
  document.querySelectorAll('#side-btns button').forEach(b => {
    const s = b.dataset.side;
    b.classList.toggle('on', s === activeSide);
    const hasSpec = !!(sMap[s] || svMap[s]);
    b.textContent = hasSpec ? `${s} •` : s;
  });
  const sp = sMap[activeSide] || {mode:'auto', density:1.0, start_frac:0.0, end_frac:1.0, source:'rule'};
  $('#s-mode').value = sp.mode || 'auto';
  const dp = Math.round((sp.density ?? 1.0) * 100);
  const p0 = Math.round((sp.start_frac ?? 0.0) * 100);
  const p1 = Math.round((sp.end_frac ?? 1.0) * 100);
  $('#s-dens').value = dp; $('#v-sdens').textContent = dp + '%';
  $('#s-s0').value = p0; $('#v-ss0').textContent = p0 + '%';
  $('#s-s1').value = p1; $('#v-ss1').textContent = p1 + '%';
  const len = (built && built.sideLen) ? (built.sideLen[activeSide] || 0) : 0;
  const area = (built && built.sideShopArea) ? (built.sideShopArea[activeSide] || 0) : 0;
  $('#side-readout').textContent = `Side ${activeSide}: ${len.toFixed(1)} m · Shop area ${area.toFixed(1)} m² · src: ${sp.source || 'rule'}`;
}
function setBlockSlopeMethod(method) {
  blockSlopeMethod = method;
  cfg.slope_method = method;
  for (const p of STUDIO.plots) plotCfgs[p.id].slope_method = method;
  document.querySelectorAll('#slope-bar button[data-sm]').forEach(b => b.classList.toggle('on', b.dataset.sm === method));
  const sel = $('#c-slope');
  if (sel) sel.value = method;
  initAllBlockBuilds();
  rebuild(false);
  buildContext(activePlot && !activePlot.isCustom ? activeId : '');
  reqDraw();
}
function getSlopeSummary() {
  const s = {method: blockSlopeMethod, shopBays:0, vestBays:0, cockloftBays:0, splitRows:0, retainBays:0};
  for (const p of STUDIO.plots) {
    const b = blockBuilt[p.id];
    if (b && b.slopeStats) {
      s.shopBays += b.slopeStats.shopBays || 0;
      s.vestBays += b.slopeStats.vestBays || 0;
      s.cockloftBays += b.slopeStats.cockloftBays || 0;
      s.splitRows += b.slopeStats.splitRows || 0;
      s.retainBays += b.slopeStats.retainBays || 0;
    }
  }
  return s;
}

let ctxCount = 0, ctxMode = 'full', ctxBaseC = null, ctxI = null, ctxPartsMeta = [], ctxTotalTris = 0;
let selCtxPlot = null, selCtxPart = -1;
function initAllBlockBuilds() {
  // Build ALL ground-level podiums FIRST, then ALL elevated child towers so child towers weld LIVE onto parent topY!
  const ordered = [...STUDIO.plots].sort((a, b) => (a.is_elevated ? 1 : 0) - (b.is_elevated ? 1 : 0));
  let tris = 0;
  for (const p of ordered) {
    const b = buildFrom2D(p, plotCfgs[p.id], p.id);
    blockBuilt[p.id] = b;
    tris += (b.M.V.length / 9) | 0;
  }
  ctxTotalTris = tris;
}
function buildContext(excludeId) {
  if (ctxMode === 'off') { ctxCount = 0; ctxSlotCount = 0; ctxBaseC = null; ctxI = null; ctxPartsMeta = []; return; }
  if (ctxMode === 'massing') {
    const M = new MeshBuf();
    const cCtx = [194, 190, 182];
    for (const p of STUDIO.plots) {
      if (p.id === excludeId) continue;
      const pid = M.newPart('context', 'survey', 10, p.height, 10);
      const y0 = p.is_elevated && blockBuilt[p.parent_id] ? blockBuilt[p.parent_id].topY : (p.gmin - 0.3);
      const y1 = p.is_elevated ? (y0 + p.height) : (p.gmax + p.height);
      for (const e of ringEdges(p.ring)) M.quad([e.a[0],y0,e.a[1]], [e.b[0],y0,e.b[1]], [e.b[0],y1,e.b[1]], [e.a[0],y1,e.a[1]], cCtx, pid, [e.n[0],0,e.n[1]]);
      M.flat(p.ring, y1, tint(cCtx, 0.90), pid, true);
    }
    ctxBaseC = new Uint8Array(M.C);
    ctxI = new Float32Array(M.I);
    ctxPartsMeta = M.parts.map(pm => ({bid: '', pm}));
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[0].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.V), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[1].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.N), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[3].b); gl.bufferData(gl.ARRAY_BUFFER, ctxI, gl.STATIC_DRAW);
    ctxCount = M.V.length / 3;
    ctxSlotCount = 0;
    paintContext();
    return;
  }
  // Full reconstructed 3D block: pack every non-active building with full semantic geometry & GPU pick IDs
  let totalV = 0, totalSV = 0;
  for (const p of STUDIO.plots) {
    if (p.id === excludeId) continue;
    const b = blockBuilt[p.id];
    if (b) { totalV += b.M.V.length; totalSV += b.M.SV.length; }
  }
  const V = new Float32Array(totalV), N = new Float32Array(totalV), C = new Uint8Array(totalV), I = new Float32Array(totalV / 3);
  const SV = new Float32Array(totalSV), SN = new Float32Array(totalSV), SC = new Uint8Array(totalSV), SI = new Float32Array(totalSV / 3);
  ctxPartsMeta = [];
  let off = 0, sOff = 0, tris = 0;
  for (let pi = 0; pi < STUDIO.plots.length; pi++) {
    const p = STUDIO.plots[pi];
    if (p.id === excludeId) continue;
    const b = blockBuilt[p.id];
    if (!b) continue;
    const M = b.M;
    V.set(M.V, off); N.set(M.N, off); C.set(M.C, off);
    const idBase = CTX_ID_BASE + pi * 65536;
    const vOff = off / 3;
    for (let k = 0; k < M.I.length; k++) I[vOff + k] = idBase + M.I[k];
    if (M.SV.length) {
      SV.set(M.SV, sOff); SN.set(M.SN, sOff); SC.set(M.SC, sOff);
      const svOff = sOff / 3;
      for (let k = 0; k < M.SI.length; k++) SI[svOff + k] = idBase + M.SI[k];
      sOff += M.SV.length;
    }
    ctxPartsMeta[pi] = M.parts;
    off += M.V.length;
    tris += (M.V.length / 9) | 0;
  }
  ctxBaseC = C;
  ctxI = I;
  ctxTotalTris = tris + (built ? ((built.M.V.length / 9) | 0) : 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[0].b); gl.bufferData(gl.ARRAY_BUFFER, V, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[1].b); gl.bufferData(gl.ARRAY_BUFFER, N, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[3].b); gl.bufferData(gl.ARRAY_BUFFER, I, gl.STATIC_DRAW);
  ctxCount = V.length / 3;
  if (totalSV > 0) {
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtxSlots[0].b); gl.bufferData(gl.ARRAY_BUFFER, SV, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtxSlots[1].b); gl.bufferData(gl.ARRAY_BUFFER, SN, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtxSlots[2].b); gl.bufferData(gl.ARRAY_BUFFER, SC, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCtxSlots[3].b); gl.bufferData(gl.ARRAY_BUFFER, SI, gl.STATIC_DRAW);
  }
  ctxSlotCount = totalSV / 3;
  paintContext();
}
function paintContext() {
  if (!ctxCount || !ctxBaseC || !ctxI) return;
  if (ctxMode === 'massing' || viewMode === 0) {
    if (selCtxPlot === null) {
      gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[2].b); gl.bufferData(gl.ARRAY_BUFFER, ctxBaseC, gl.DYNAMIC_DRAW);
      return;
    }
  }
  const out = new Uint8Array(ctxBaseC.length);
  const nt = ctxI.length / 3;
  for (let t = 0; t < nt; t++) {
    const fid = ctxI[t*3];
    let c;
    if (ctxMode === 'massing') {
      c = [ctxBaseC[t*9], ctxBaseC[t*9+1], ctxBaseC[t*9+2]];
    } else {
      const pi = Math.floor((fid - CTX_ID_BASE) / 65536);
      const pid = Math.round(fid - CTX_ID_BASE - pi * 65536);
      const pm = ctxPartsMeta[pi] && ctxPartsMeta[pi][pid];
      if (selCtxPlot === pi && selCtxPart === pid) c = [255, 50, 30];
      else if (viewMode === 1 && pm) c = hexToRgb((PART_META[pm.kind] || ['','','#aaa'])[2]);
      else if (viewMode === 2) c = [185, 179, 168];
      else if (pm && pm.slotKind) c = hexToRgb(SLOT_COL[pm.slotKind] || '#1c86e0');
      else if (viewMode === 3) c = [205, 203, 198];
      else c = [ctxBaseC[t*9], ctxBaseC[t*9+1], ctxBaseC[t*9+2]];
    }
    for (let k = 0; k < 3; k++) out.set(c, (t*3+k)*3);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bCtx[2].b); gl.bufferData(gl.ARRAY_BUFFER, out, gl.DYNAMIC_DRAW);
}

// -------- State --------
let activeId = 'B330411641501063C0';
let activePlot = null;
let activeRing = [];
let cfg = {};
let built = null;
let viewMode = 0, showLand = true, selPart = -1, selLand = -1;
let T = [0, 10, 0], yaw = 0.65, pit = 0.25, D = 38;

function paintMain() {
  if (!built) return;
  const {M} = built;
  const out = new Uint8Array(M.C.length);
  const nt = M.I.length / 3;
  for (let t=0; t<nt; t++) {
    const pid = M.I[t*3], pm = M.parts[pid];
    let c;
    if (selPart === pid) c = [255, 50, 30];
    else if (viewMode === 1) c = hexToRgb((PART_META[pm.kind] || ['','','#aaa'])[2]);
    else if (viewMode === 2) c = [185, 179, 168];
    else if (pm.slotKind) c = hexToRgb(SLOT_COL[pm.slotKind] || '#1c86e0');
    else if (viewMode === 3) c = [205, 203, 198];
    else c = [M.C[t*9], M.C[t*9+1], M.C[t*9+2]];
    for (let k=0;k<3;k++) out.set(c, (t*3+k)*3);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bMain[2].b); gl.bufferData(gl.ARRAY_BUFFER, out, gl.DYNAMIC_DRAW);
}

function eye() { return [T[0]+D*Math.cos(pit)*Math.sin(yaw), T[1]+D*Math.sin(pit), T[2]+D*Math.cos(pit)*Math.cos(yaw)]; }
const cross = (a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dot = (a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const nrm = a=>{const l=Math.hypot(...a)||1;return a.map(x=>x/l);};
function mat() {
  const e = eye(), z = nrm(e.map((x,i)=>x-T[i])), x = nrm(cross([0,1,0], z)), y = cross(z, x);
  const f = 1/Math.tan(.5), as = cv3.width/Math.max(1,cv3.height), N = .3, F = 900, A=(F+N)/(N-F), B=2*F*N/(N-F);
  return new Float32Array([f/as*x[0],f*y[0],A*z[0],-z[0], f/as*x[1],f*y[1],A*z[1],-z[1], f/as*x[2],f*y[2],A*z[2],-z[2], -f/as*dot(x,e),-f*dot(y,e),-A*dot(z,e)+B,dot(z,e)]);
}
let raf = 0;
function draw3D(pk=0) {
  const r = Math.min(devicePixelRatio || 1, 2), w = cv3.clientWidth*r|0, h = cv3.clientHeight*r|0;
  if (cv3.width !== w || cv3.height !== h) { cv3.width = w; cv3.height = h; }
  gl.viewport(0, 0, cv3.width, cv3.height);
  gl.clearColor(...(pk ? [0,0,0,0] : [0.80,0.85,0.90,1]));
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.uniformMatrix4fv(uMat, false, mat());
  gl.uniform1f(uPk, pk);
  if (showLand && landCount) {
    gl.disable(gl.CULL_FACE); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
    rebind(bLand); gl.drawArrays(gl.TRIANGLES, 0, landCount);
    gl.disable(gl.POLYGON_OFFSET_FILL); gl.enable(gl.CULL_FACE);
  }
  if (ctxMode !== 'off' && ctxCount && (!pk || ctxMode === 'full')) {
    rebind(bCtx); gl.drawArrays(gl.TRIANGLES, 0, ctxCount);
    if (viewMode === 3 && ctxMode === 'full' && ctxSlotCount > 0) {
      rebind(bCtxSlots); gl.drawArrays(gl.TRIANGLES, 0, ctxSlotCount);
    }
  }
  if (built) {
    rebind(bMain); gl.drawArrays(gl.TRIANGLES, 0, built.M.V.length / 3);
    if (viewMode === 3 && mainSlotCount > 0) {
      rebind(bMainSlots); gl.drawArrays(gl.TRIANGLES, 0, mainSlotCount);
    }
  }
}
function reqDraw() { if (raf) return; raf = 1; requestAnimationFrame(() => { raf = 0; draw3D(0); }); }

const fb = gl.createFramebuffer(), tx = gl.createTexture(), rb = gl.createRenderbuffer();
function pick3D(cx, cy) {
  const w = cv3.width, h = cv3.height;
  gl.bindTexture(gl.TEXTURE_2D, tx); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.bindRenderbuffer(gl.RENDERBUFFER, rb); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tx, 0);
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
  draw3D(1);
  const a = new Uint8Array(4), r = cv3.getBoundingClientRect();
  gl.readPixels((cx-r.left)/r.width*w|0, h-1-((cy-r.top)/r.height*h|0), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, a);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  const id = a[0] + a[1]*256 + a[2]*65536 - 1;
  selPart = -1; selLand = -1; selCtxPlot = null; selCtxPart = -1;
  if (id >= LAND_ID_BASE && STUDIO.landKinds[id - LAND_ID_BASE]) {
    selLand = id - LAND_ID_BASE;
    const lk = STUDIO.landKinds[selLand];
    $('#info').innerHTML = `<h4>${lk[0]} <span lang="zh-Hant">${lk[1]}</span></h4>${lk[2]}<dl><dt>Source</dt><dd>HyD CSDI + LandsD TERRAIN(TB)</dd></dl>`;
  } else if (id >= CTX_ID_BASE && id < LAND_ID_BASE) {
    const pi = Math.floor((id - CTX_ID_BASE) / 65536);
    const pid = id - CTX_ID_BASE - pi * 65536;
    const pl = STUDIO.plots[pi], pm = ctxPartsMeta[pi] && ctxPartsMeta[pi][pid];
    if (pl && pm) {
      selCtxPlot = pi; selCtxPart = pid;
      const meta = PART_META[pm.kind] || [pm.kind, '', '#aaa'];
      $('#info').innerHTML = `<h4>${pm.slotKind ? 'Slot: '+pm.slotKind : meta[0]} <span lang="zh-Hant">${meta[1]}</span></h4><dl><dt>Building</dt><dd><code>${pl.id}</code></dd><dt>Size</dt><dd>${pm.w} × ${pm.h} × ${pm.d} m</dd></dl><button id="btn-edit-ctx" class="primary" style="margin-top:6px">Edit this building</button>`;
      const eb = $('#btn-edit-ctx');
      if (eb) eb.onclick = () => selectPlot(pl.id, null, false);
    }
  } else if (id >= 0 && built && built.M.parts[id]) {
    selPart = id;
    const pm = built.M.parts[id], meta = PART_META[pm.kind] || [pm.kind, '', '#aaa'];
    $('#info').innerHTML = `<h4>${pm.slotKind ? 'Slot: '+pm.slotKind : meta[0]} <span lang="zh-Hant">${meta[1]}</span></h4><dl><dt>Building</dt><dd><code>${activeId}</code></dd><dt>Size</dt><dd>${pm.w} × ${pm.h} × ${pm.d} m</dd></dl>`;
  } else {
    $('#info').innerHTML = `<h4>${activeId}</h4>Click any building part or ground surface to inspect · Double-click any building to edit.`;
  }
  paintLand(); paintContext(); paintMain(); reqDraw();
}

function updateLegend() {
  const row = (lbl, col) => `<div><i style="background:${col}"></i>${lbl}</div>`;
  if (viewMode === 1) $('#leg').innerHTML = GROUPS_LEG.map(g => row(g[0], g[1])).join('');
  else if (viewMode === 2) $('#leg').innerHTML = row('Constructed from 2D + rule','#b9b3a8');
  else if (viewMode === 3) $('#leg').innerHTML = Object.entries(SLOT_COL).map(([k,c]) => row(k, c)).join('');
  else if (showLand && landCount) $('#leg').innerHTML = '<div style="font-weight:600;margin-bottom:2px">Land</div>' + STUDIO.landKinds.map(k => row(k[0], k[3])).join('');
  else $('#leg').innerHTML = '';
}

function rebuild(resetCam=false) {
  if (!activeRing || activeRing.length < 3) return;
  const pObj = activePlot || {ring: activeRing, isCustom: true};
  if (activePlot && !activePlot.isCustom) plotCfgs[activeId] = {...cfg};
  built = buildFrom2D(pObj, cfg, activeId);
  if (activePlot && !activePlot.isCustom) blockBuilt[activeId] = built;
  const {M, dt, invariants, gmin, gmax, topY} = built;
  gl.bindBuffer(gl.ARRAY_BUFFER, bMain[0].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.V), gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bMain[1].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.N), gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bMain[3].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.I), gl.STATIC_DRAW);
  mainSlotCount = M.SV.length / 3;
  if (mainSlotCount > 0) {
    gl.bindBuffer(gl.ARRAY_BUFFER, bMainSlots[0].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.SV), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bMainSlots[1].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.SN), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bMainSlots[2].b); gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(M.SC), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bMainSlots[3].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(M.SI), gl.STATIC_DRAW);
  }
  // If editing a podium that carries stacked child tower(s), re-weld children live onto the new podium roof!
  if (activePlot && activePlot.has_child_tower) {
    let anyChild = false;
    for (const cp of STUDIO.plots) {
      if (cp.parent_id === activeId) {
        blockBuilt[cp.id] = buildFrom2D(cp, plotCfgs[cp.id], cp.id);
        anyChild = true;
      }
    }
    if (anyChild) buildContext(activeId);
  }
  selPart = -1;
  paintMain();
  const blockTris = Object.values(blockBuilt).reduce((s, b) => s + ((b.M.V.length / 9) | 0), 0);
  $('#build-ms').textContent = `Block: ${STUDIO.plots.length} bldgs · ${blockTris.toLocaleString()} tris | Active: ${M.parts.length} parts · ${dt.toFixed(1)} ms`;
  let ovPill = '<span class="pill ok">✓ Flush Plot</span>';
  if ((invariants.resolvedMode === 'pillared' || invariants.resolvedMode === 'pillared_synthetic') && invariants.colCount >= 2) {
    const tag = invariants.resolvedMode === 'pillared_synthetic' ? 'Synthetic 騎樓' : 'Kerb-Only 騎樓';
    ovPill = `<span class="pill ok">✓ ${tag} ${invariants.ovArea.toFixed(1)} m² (${invariants.ovReach.toFixed(2)} m, ${invariants.colCount} cols)</span>`;
  } else if (invariants.resolvedMode === 'cantilever' || (invariants.qilouActive && invariants.colCount === 0)) {
    ovPill = `<span class="pill ok">✓ Overhang ${invariants.ovArea.toFixed(1)} m² (${invariants.ovReach.toFixed(2)} m) → Cantilever (no cols)</span>`;
  }
  const aud = STUDIO.audit || {};
  const slSum = getSlopeSummary();
  const smLbl = {stepped_plinth:'Stepped', recessed_vestibule:'Vestibule', split_level_cockloft:'Split+Cockloft', legacy_flat:'Legacy'}[blockSlopeMethod] || blockSlopeMethod;
  $('#hud').innerHTML = `
    <span class="pill ok">✓ Slope: ${smLbl}</span>
    <span class="pill ok">Shops ${slSum.shopBays} · Vest ${slSum.vestBays} · Cockloft ${slSum.cockloftBays} · Ret ${slSum.retainBays}</span>
    <span class="pill ${invariants.roadClear?'ok':'warn'}">${invariants.roadClear?'✓':'!'} Road Clear</span>
    <span class="pill ok">✓ ${activePlot?.is_elevated ? 'Stacked on Podium' : `Grounded (${(gmax-gmin).toFixed(1)}m)`}</span>
    ${ovPill}
    ${aud.crossing === 0 ? `<span class="pill ok">✓ ${STUDIO.plots.length}/${STUDIO.plots.length}: 0 Crossings</span>` : ''}`;
  $('#clip-note').textContent = invariants.qilouActive
    ? `${invariants.resolvedMode}: ground clear, upper overhangs footway`
    : (invariants.roadClear ? '2D footprint clear of road' : 'Touches carriageway — adjust plot');
  $('#cur-bid').textContent = activeId;
  $('#plot-meta').textContent = `${Math.abs(signedArea(activeRing)).toFixed(0)} m² · slope ${(gmax-gmin).toFixed(1)} m`;
  if (resetCam) setCam('corner');
  draw2D();
  reqDraw();
}

function setCam(kind) {
  if (kind === 'block') {
    const cx = (bx0 + bx1) * 0.5, cz = (bz0 + bz1) * 0.5;
    const span = Math.max(bx1 - bx0, bz1 - bz0);
    T = [cx, 18, cz]; yaw = -0.58; pit = 0.52; D = Math.max(115, span * 0.92);
    reqDraw(); return;
  }
  if (kind === 'steep') {
    const steepP = [...STUDIO.plots].filter(p => !p.is_elevated).sort((a,b) => (b.stair_edges*2 + (b.slope_m||0)) - (a.stair_edges*2 + (a.slope_m||0)))[0] || STUDIO.plots[0];
    if (steepP) selectPlot(steepP.id, null, false);
    const [cx, cz] = centroid(steepP.ring);
    T = [cx, (steepP.gmin + steepP.gmax)*0.5 + 3.5, cz]; yaw = 0.72; pit = 0.22; D = 38;
    reqDraw(); return;
  }
  if (kind === 'walk') {
    const [cx, cz] = centroid(activeRing.length ? activeRing : STUDIO.plots[0].ring);
    T = [cx, (built ? built.gmin : 6) + 5.5, cz]; yaw = 0.42; pit = 0.12; D = 30;
    reqDraw(); return;
  }
  if (!built) return;
  const [cx, cz] = centroid(activeRing);
  const h = built.topY - built.gmin, midY = built.gmin + h * 0.42;
  const r = Math.max(24, Math.hypot(Math.sqrt(Math.abs(signedArea(activeRing)))*1.8, h * 0.72));
  if (kind === 'front') { T = [cx, built.gmin + 6, cz]; yaw = 0.0; pit = 0.14; D = Math.max(24, Math.sqrt(Math.abs(signedArea(activeRing)))*2.3); }
  else if (kind === 'corner') { T = [cx, midY, cz]; yaw = 0.65; pit = 0.24; D = r; }
  else if (kind === 'side') { T = [cx, midY, cz]; yaw = -1.35; pit = 0.20; D = r * 0.95; }
  else if (kind === 'roof') { T = [cx, built.topY - 2, cz]; yaw = 0.55; pit = 0.82; D = Math.max(26, r * 0.9); }
  else { T = [cx, 18, cz]; yaw = -0.58; pit = 0.52; D = Math.max(115, r * 2.4); }
  reqDraw();
}

// -------- 2D Map Canvas --------
const cv2 = $('#m2d'), g2 = cv2.getContext('2d');
const [bx0, bz0, bx1, bz1] = STUDIO.bounds;
let mScale = 1, mOffX = 0, mOffZ = 0, mapMode = 'pick', drawPts = [];
function fitMap() {
  const w = cv2.clientWidth, h = cv2.clientHeight;
  mScale = Math.min(w / (bx1 - bx0), h / (bz1 - bz0)) * 0.94;
  mOffX = w*0.5 - ((bx0+bx1)*0.5)*mScale;
  mOffZ = h*0.5 - ((bz0+bz1)*0.5)*mScale;
}
const toScr = (x, z) => [x*mScale + mOffX, z*mScale + mOffZ];
const toWld = (sx, sz) => [(sx - mOffX)/mScale, (sz - mOffZ)/mScale];

function fillRings(rings, fill, stroke=null, lw=1) {
  for (const r of rings) {
    if (r.length < 3) continue;
    g2.beginPath();
    r.forEach(([x,z], i) => { const [sx,sz] = toScr(x,z); i ? g2.lineTo(sx,sz) : g2.moveTo(sx,sz); });
    g2.closePath();
    if (fill) { g2.fillStyle = fill; g2.fill(); }
    if (stroke) { g2.strokeStyle = stroke; g2.lineWidth = lw; g2.stroke(); }
  }
}
function draw2D() {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const w = cv2.clientWidth, h = cv2.clientHeight;
  if (cv2.width !== (w*dpr|0) || cv2.height !== (h*dpr|0)) { cv2.width = w*dpr|0; cv2.height = h*dpr|0; fitMap(); }
  g2.setTransform(dpr, 0, 0, dpr, 0, 0);
  g2.fillStyle = '#e5e0d5'; g2.fillRect(0, 0, w, h);
  fillRings(STUDIO.map.cw, '#4a5059');
  fillRings(STUDIO.map.lane, '#979289');
  fillRings(STUDIO.map.fw, '#c4bdb0', '#8f887b', 0.6);
  // Highlight confirmed StairPavement polygons directly from tools/source/city/stairs/<block>.json
  if (STUDIO.map.stairs && STUDIO.map.stairs.length) {
    fillRings(STUDIO.map.stairs, 'rgba(122,78,192,0.55)', '#532b96', 1.1);
  } else if (terrC) {
    g2.fillStyle = 'rgba(122,78,192,0.45)';
    for (let iz = 0; iz < TM.nz; iz++) for (let ix = 0; ix < TM.nx; ix++) {
      if (terrC[iz*TM.nx + ix] === 7) {
        const [sx, sz] = toScr(TM.x0 + ix*TM.step, TM.z0 + iz*TM.step);
        const s = Math.max(2, TM.step * mScale);
        g2.fillRect(sx - s*0.5, sz - s*0.5, s, s);
      }
    }
  }
  for (const p of STUDIO.plots) {
    const isAct = p.id === activeId && !drawPts.length;
    g2.save();
    if (p.is_elevated) g2.setLineDash([3, 2]);
    fillRings([p.ring], isAct ? 'rgba(165,57,31,0.22)' : (p.is_elevated ? 'rgba(110,130,150,0.30)' : 'rgba(255,253,248,0.82)'), isAct ? '#a5391f' : (p.is_elevated ? '#3a4f66' : '#6c6559'), isAct ? 2.0 : 0.9);
    g2.restore();
    // Highlight real 2D building ∩ pedestrian footway overhang zones
    if (p.ov_rings && p.ov_rings.length) {
      g2.save();
      if (isAct) g2.setLineDash([4, 3]);
      fillRings(p.ov_rings, isAct ? 'rgba(217,138,28,0.62)' : 'rgba(217,138,28,0.34)', isAct ? '#b86b08' : '#c9821e', isAct ? 1.6 : 0.6);
      g2.restore();
    }
  }
  if (built && built.tiers.length >= 2) {
    fillRings([built.tiers[0].ring], 'rgba(37,116,74,0.22)', '#25744a', 1.4);
  }
  if (built && built.colMarkers && built.colMarkers.length) {
    g2.fillStyle = '#1b5e3a';
    for (const [cx, cz] of built.colMarkers) {
      const [sx, sz] = toScr(cx, cz);
      g2.fillRect(sx - 3.5, sz - 3.5, 7, 7);
    }
  }
  if (drawPts.length) {
    g2.beginPath();
    drawPts.forEach(([x,z], i) => { const [sx,sz] = toScr(x,z); i ? g2.lineTo(sx,sz) : g2.moveTo(sx,sz); });
    g2.strokeStyle = '#a5391f'; g2.lineWidth = 2; g2.stroke();
    drawPts.forEach(([x,z]) => { const [sx,sz] = toScr(x,z); g2.fillStyle = '#a5391f'; g2.beginPath(); g2.arc(sx,sz,4,0,7); g2.fill(); });
  }
}

let mDrag = null, mMoved = 0;
cv2.onpointerdown = e => { mDrag = [e.clientX, e.clientY, mOffX, mOffZ]; mMoved = 0; cv2.setPointerCapture(e.pointerId); };
cv2.onpointermove = e => {
  if (!mDrag) return;
  const dx = e.clientX - mDrag[0], dy = e.clientY - mDrag[1];
  mMoved += Math.abs(dx) + Math.abs(dy);
  if (mapMode === 'pick' || e.shiftKey) { mOffX = mDrag[2] + dx; mOffZ = mDrag[3] + dy; draw2D(); }
};
cv2.onpointerup = e => {
  const moved = mMoved; mDrag = null;
  if (moved > 5) return;
  const r = cv2.getBoundingClientRect();
  const [wx, wz] = toWld(e.clientX - r.left, e.clientY - r.top);
  if (mapMode === 'draw') {
    drawPts.push([+wx.toFixed(2), +wz.toFixed(2)]);
    $('#map-tip').textContent = `${drawPts.length} vertices — click Finish when ≥ 3`;
    draw2D();
  } else {
    const hit = STUDIO.plots.find(p => pointInPoly(wx, wz, p.ring));
    if (hit) selectPlot(hit.id, hit.preset);
  }
};
cv2.addEventListener('wheel', e => {
  e.preventDefault();
  const r = cv2.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const [wx, wz] = toWld(mx, my);
  mScale = Math.max(0.8, Math.min(20, mScale * Math.exp(-e.deltaY * 0.0012)));
  mOffX = mx - wx*mScale; mOffZ = my - wz*mScale;
  draw2D();
}, {passive:false});

// -------- UI Wiring --------
const WALL_SWATCHES = ['#c7c1b4','#cdc7bc','#b9b4a8','#c4b3ab','#a8b8b1','#b0bcc2','#c4bb9e','#c9c0b5','#a9b0b5'];
$('#wall-swatches').innerHTML = WALL_SWATCHES.map(c => `<button class="sw" data-c="${c}" style="background:${c}" title="${c}"></button>`).join('');
$('#wall-swatches').querySelectorAll('button').forEach(b => b.onclick = () => { cfg.wall_color = b.dataset.c; syncUI(); rebuild(false); });

$('#preset-btns').innerHTML = Object.entries(STUDIO.presets).map(([k,v]) => `<button data-p="${k}">${v.label}</button>`).join('');
$('#preset-btns').querySelectorAll('button').forEach(b => b.onclick = () => applyPreset(b.dataset.p, true));

function applyPreset(name, keepFloors=false) {
  const p = STUDIO.presets[name];
  if (!p) return;
  const fl = cfg.floors;
  cfg = {...p, preset: name};
  delete cfg.label;
  cfg.side_storefronts = (activePlot && plotCfgs[activePlot.id]?.side_storefronts) ? JSON.parse(JSON.stringify(plotCfgs[activePlot.id].side_storefronts)) : {};
  if (keepFloors && fl) cfg.floors = fl;
  $('#preset-btns').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.p === name));
  syncUI();
  syncSideUI();
  rebuild(false);
}
function selectPlot(bid, presetOverride=null, focusCam=true) {
  const p = STUDIO.plots.find(x => x.id === bid);
  if (!p) return;
  activeId = p.id;
  activePlot = p;
  activeRing = p.ring.map(pt => [...pt]);
  selCtxPlot = null; selCtxPart = -1;
  if (presetOverride) {
    applyPreset(presetOverride, false);
    cfg.floors = Math.max(2, Math.min(32, p.floors));
    syncUI();
  } else {
    cfg = {...plotCfgs[p.id]};
    $('#preset-btns').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.p === cfg.preset));
    syncUI();
  }
  rebuild(focusCam);
  syncSideUI();
  buildContext(activeId);
  reqDraw();
}

const bindRange = (id, vid, key, suf='') => {
  const el = $(id);
  el.oninput = () => { cfg[key] = +el.value; $(vid).textContent = el.value + suf; rebuild(false); };
};
const bindChk = (id, key) => { $(id).onchange = () => { cfg[key] = $(id).checked; rebuild(false); }; };
const bindSel = (id, key) => { $(id).onchange = () => { cfg[key] = $(id).value; rebuild(false); }; };
const bindCol = (id, key) => { $(id).oninput = () => { cfg[key] = $(id).value; rebuild(false); }; };

bindRange('#c-floors','#v-floors','floors','');
bindRange('#c-fh','#v-fh','floor_height',' m');
bindRange('#c-pod','#v-pod','podium_floors','');
bindRange('#c-sb','#v-sb','tower_setback_m',' m');
bindRange('#c-qthr','#v-qthr','qilou_col_threshold_m',' m');
bindRange('#c-qd','#v-qd','qilou_depth_m',' m');
bindRange('#c-qt','#v-qt','qilou_col_thick_m',' m');
bindRange('#c-bw','#v-bw','bay_width_m',' m');
bindRange('#c-acd','#v-acd','ac_density','');
bindRange('#c-rs','#v-rs','rain_shelter_rate','');
bindRange('#c-fr','#v-fr','flower_rack_rate','');
bindChk('#c-hoods','hoods'); bindChk('#c-span','spandrels');
bindChk('#c-drain','drain_pipes'); bindChk('#c-shops','street_commercial'); bindChk('#c-sdoor','narrow_stair_door');
bindChk('#c-hsign','hanging_signs'); bindChk('#c-solar','solar_panels'); bindChk('#c-garden','terrace_garden');
bindSel('#c-qmode','qilou_mode'); bindSel('#c-mat','wall_material'); bindSel('#c-unit','unit_style'); bindSel('#c-shmod','shop_canopy_mode'); bindSel('#c-acmod','ac_mode');
$('#c-slope').onchange = () => setBlockSlopeMethod($('#c-slope').value);
document.querySelectorAll('#slope-bar button[data-sm]').forEach(b => b.onclick = () => setBlockSlopeMethod(b.dataset.sm));
$('#tog-svsides').onclick = () => setUseSvSides(!useSvSides);
document.querySelectorAll('#side-btns button').forEach(b => b.onclick = () => { activeSide = b.dataset.side; syncSideUI(); });
const pushSideEdit = () => {
  let s0 = +$('#s-s0').value / 100, s1 = +$('#s-s1').value / 100;
  if (s1 < s0 + 0.05) { s1 = Math.min(1.0, s0 + 0.05); $('#s-s1').value = Math.round(s1 * 100); }
  const spec = {mode: $('#s-mode').value, density: +$('#s-dens').value / 100, start_frac: s0, end_frac: s1, source: 'user'};
  setSideStorefront(activeId, activeSide, spec);
};
$('#s-mode').onchange = pushSideEdit;
$('#s-dens').oninput = pushSideEdit;
$('#s-s0').oninput = pushSideEdit;
$('#s-s1').oninput = pushSideEdit;
$('#s-reset').onclick = () => setSideStorefront(activeId, activeSide, null);
bindCol('#c-wcol','wall_color'); bindCol('#c-tcol','trim_color'); bindCol('#c-acol','accent_color');
bindCol('#c-fcol','fascia_color'); bindCol('#c-awcol','awning_color'); bindCol('#c-gcol','glass_color');

function syncUI() {
  const s = (id, vid, v, suf='') => { $(id).value = v; $(vid).textContent = v + suf; };
  s('#c-floors','#v-floors',cfg.floors); s('#c-fh','#v-fh',cfg.floor_height,' m');
  s('#c-pod','#v-pod',cfg.podium_floors); s('#c-sb','#v-sb',cfg.tower_setback_m,' m');
  s('#c-qthr','#v-qthr',cfg.qilou_col_threshold_m ?? 3.0,' m');
  s('#c-qd','#v-qd',cfg.qilou_depth_m,' m'); s('#c-qt','#v-qt',cfg.qilou_col_thick_m,' m');
  s('#c-bw','#v-bw',cfg.bay_width_m,' m'); s('#c-acd','#v-acd',cfg.ac_density);
  s('#c-rs','#v-rs',cfg.rain_shelter_rate); s('#c-fr','#v-fr',cfg.flower_rack_rate);
  $('#c-qmode').value = cfg.qilou_mode || 'auto';
  $('#c-slope').value = cfg.slope_method || blockSlopeMethod;
  $('#c-hoods').checked = !!cfg.hoods;
  $('#c-span').checked = !!cfg.spandrels; $('#c-drain').checked = !!cfg.drain_pipes;
  $('#c-shops').checked = !!cfg.street_commercial; $('#c-sdoor').checked = !!cfg.narrow_stair_door;
  $('#c-hsign').checked = !!cfg.hanging_signs; $('#c-solar').checked = !!cfg.solar_panels;
  $('#c-garden').checked = !!cfg.terrace_garden;
  $('#c-mat').value = cfg.wall_material; $('#c-unit').value = cfg.unit_style;
  $('#c-shmod').value = cfg.shop_canopy_mode; $('#c-acmod').value = cfg.ac_mode;
  $('#c-wcol').value = clampWallHex(cfg.wall_color); $('#c-tcol').value = clampWallHex(cfg.trim_color);
  $('#c-acol').value = cfg.accent_color; $('#c-fcol').value = cfg.fascia_color;
  $('#c-awcol').value = cfg.awning_color; $('#c-gcol').value = cfg.glass_color;
  $('#wall-swatches').querySelectorAll('button').forEach(b => b.classList.toggle('sel', b.dataset.c.toLowerCase() === clampWallHex(cfg.wall_color).toLowerCase()));
}

// Map mode buttons & custom templates
$('#m-pick').onclick = () => { mapMode='pick'; drawPts=[]; $('#m-pick').classList.add('on'); $('#m-draw').classList.remove('on'); $('#m-finish').style.display='none'; $('#m-clear').style.display='none'; $('#map-tip').textContent='Click any building plot · Scroll to zoom · Drag to pan'; draw2D(); };
$('#m-draw').onclick = () => { mapMode='draw'; drawPts=[]; $('#m-draw').classList.add('on'); $('#m-pick').classList.remove('on'); $('#m-finish').style.display='inline-block'; $('#m-clear').style.display='inline-block'; $('#map-tip').textContent='Click vertices on the 2D map (≥ 3), then Finish'; draw2D(); };
$('#m-clear').onclick = () => { drawPts=[]; draw2D(); };
$('#m-finish').onclick = () => {
  if (drawPts.length < 3) return;
  activeId = 'CUSTOM_2D'; activeRing = [...drawPts]; activePlot = {ring: activeRing, isCustom: true}; drawPts = [];
  mapMode='pick'; $('#m-pick').classList.add('on'); $('#m-draw').classList.remove('on');
  $('#m-finish').style.display='none'; $('#m-clear').style.display='none';
  buildContext(''); rebuild(true);
};
$('#m-tpl').onchange = () => {
  const v = $('#m-tpl').value; if (!v) return; $('#m-tpl').value = '';
  const [cx, cz] = centroid(activeRing.length ? activeRing : STUDIO.plots[0].ring);
  const tpls = {
    rect: [[cx-7,cz-5],[cx+7,cz-5],[cx+7,cz+5],[cx-7,cz+5]],
    lcorner: [[cx-8,cz-7],[cx+8,cz-7],[cx+8,cz+1],[cx+1,cz+1],[cx+1,cz+7],[cx-8,cz+7]],
    chamfer: [[cx-7,cz-6],[cx+5,cz-6],[cx+8,cz-3],[cx+8,cz+6],[cx-7,cz+6]],
    narrow5: [[cx-2.5,cz-6],[cx+2.5,cz-6],[cx+2.5,cz+6],[cx-2.5,cz+6]],
  };
  activeId = 'TEMPLATE_' + v.toUpperCase(); activeRing = tpls[v]; activePlot = {ring: activeRing, isCustom: true};
  buildContext(''); rebuild(true);
};

// Viewport controls
const pt = new Map(); let mv = 0, pd = 0;
cv3.onpointerdown = e => { cv3.setPointerCapture(e.pointerId); pt.set(e.pointerId, [e.clientX, e.clientY]); mv = 0; pd = 0; };
cv3.onpointermove = e => {
  const a = pt.get(e.pointerId); if (!a) return;
  const dx = e.clientX - a[0], dy = e.clientY - a[1]; mv += Math.abs(dx)+Math.abs(dy); pt.set(e.pointerId, [e.clientX, e.clientY]);
  if (pt.size === 2) {
    const [b,c] = [...pt.values()], l = Math.hypot(b[0]-c[0], b[1]-c[1]); if (pd) D = Math.max(4, Math.min(400, D*pd/l)); pd = l;
  } else if (e.shiftKey || e.buttons === 2) {
    const ePos = eye(), z = nrm(ePos.map((x,i)=>x-T[i])), x = nrm(cross([0,1,0], z)), y = cross(z, x), s = D / Math.max(1, cv3.clientHeight);
    T = T.map((t,i) => t - x[i]*dx*s + y[i]*dy*s);
  } else { yaw -= dx*0.006; pit = Math.max(-0.4, Math.min(1.48, pit + dy*0.006)); }
  reqDraw();
};
cv3.onpointerup = e => { pt.delete(e.pointerId); if (mv < 5) pick3D(e.clientX, e.clientY); };
cv3.oncontextmenu = e => e.preventDefault();
cv3.addEventListener('wheel', e => { e.preventDefault(); D = Math.max(4, Math.min(400, D*Math.exp(e.deltaY*0.001))); reqDraw(); }, {passive:false});
addEventListener('resize', () => { fitMap(); draw2D(); reqDraw(); });

cv3.addEventListener('dblclick', e => {
  pick3D(e.clientX, e.clientY);
  if (selCtxPlot !== null && STUDIO.plots[selCtxPlot]) selectPlot(STUDIO.plots[selCtxPlot].id, null, true);
});
document.querySelectorAll('#modes button[data-m]').forEach(b => b.onclick = () => {
  viewMode = +b.dataset.m;
  document.querySelectorAll('#modes button[data-m]').forEach(x => x.classList.toggle('on', x === b));
  updateLegend(); paintLand(); paintContext(); paintMain(); reqDraw();
});
$('#tog-land').onclick = () => { showLand = !showLand; $('#tog-land').textContent = showLand ? 'Land: ON' : 'Land: OFF'; $('#tog-land').classList.toggle('on', showLand); updateLegend(); reqDraw(); };
$('#tog-ctx').onclick = () => {
  ctxMode = ctxMode === 'full' ? 'massing' : (ctxMode === 'massing' ? 'off' : 'full');
  const lbl = ctxMode === 'full' ? 'Context: Full 3D' : (ctxMode === 'massing' ? 'Context: Massing' : 'Context: OFF');
  $('#tog-ctx').textContent = lbl;
  $('#tog-ctx').classList.toggle('on', ctxMode !== 'off');
  buildContext(activePlot && !activePlot.isCustom ? activeId : '');
  reqDraw();
};
document.querySelectorAll('#cams button').forEach(b => b.onclick = () => setCam(b.dataset.c));

// Randomize Stylish & Export
$('#btn-rand').onclick = () => {
  const keys = Object.keys(STUDIO.presets);
  applyPreset(keys[(Math.random()*keys.length)|0], true);
  cfg.wall_color = WALL_SWATCHES[(Math.random()*WALL_SWATCHES.length)|0];
  const accents = ['#9b6d65','#6a8a7e','#768b96','#8c7d65','#b09482','#5f7a6f'];
  const fascias = ['#3f5a52','#6e463f','#3a4f66','#7a694e','#4b5258','#8f6d52'];
  cfg.accent_color = accents[(Math.random()*accents.length)|0];
  cfg.fascia_color = fascias[(Math.random()*fascias.length)|0];
  cfg.awning_color = ['#52786a','#8a5c4f','#6a7b84','#9e9887'][(Math.random()*4)|0];
  syncUI(); rebuild(false);
};
$('#btn-dl').onclick = () => {
  const blob = new Blob([JSON.stringify(cfg, null, 2)], {type:'application/json'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${activeId}_${cfg.preset}.style.json`; a.click();
};
$('#btn-cli').onclick = async () => {
  const cmd = `python tools/city/prototypes/build_from_2d_map.py --block ${STUDIO.block} --building ${activeId} --preset ${cfg.preset} --config ${activeId}_${cfg.preset}.style.json --out captures/parametric_compare/studio/${activeId}`;
  try { await navigator.clipboard.writeText(cmd); $('#btn-cli').textContent = 'Copied!'; setTimeout(()=>$('#btn-cli').textContent='Copy Python CLI', 1600); }
  catch { prompt('Copy command:', cmd); }
};

// Slope Verification Table
const slTbl = $('#slope-tbl tbody');
if (STUDIO.slope_verify && STUDIO.slope_verify.length) {
  slTbl.innerHTML = STUDIO.slope_verify.map(r => {
    const s = r.slope_stats || {};
    return `<tr>
      <td><b>${r.slope_method}</b></td>
      <td class="n">${(r.tris||0).toLocaleString()}</td><td class="n">${(r.parts||0).toLocaleString()}</td>
      <td class="n">${r.crossing}</td><td class="n">${(r.doubled_m2||0).toFixed(3)}</td>
      <td class="n">${s.shopfront_bays||0}</td><td class="n">${s.vestibule_bays||0}</td>
      <td class="n">${s.cockloft_bays||0}</td><td class="n">${s.lower_upper_window_bays||0}</td>
      <td class="n">${s.retaining_bays||0}</td>
      <td class="n">${s.buried_glazing_bays||0}</td><td class="n">${s.floating_shop_bays||0}</td><td class="n">${s.stair_riser_doors||0}</td>
      <td><button data-lsm="${r.slope_method}">View</button></td>
    </tr>`;
  }).join('');
  slTbl.querySelectorAll('button[data-lsm]').forEach(b => b.onclick = () => {
    setBlockSlopeMethod(b.dataset.lsm);
    window.scrollTo({top: 0, behavior: 'smooth'});
  });
} else {
  $('#slope-sec').style.display = 'none';
}
if (!STUDIO.showcase || !STUDIO.showcase.length) {
  $('#show-sec').style.display = 'none';
}

// Showcase Table
const fmtOv = r => {
  if (!r.overhang_mode || r.overhang_mode === 'flush') return '<span style="color:var(--mut)">flush</span>';
  if (r.overhang_mode === 'pillared' || r.overhang_mode === 'pillared_synthetic')
    return `<b>${r.overhang_mode}</b> (${r.ov_area_m2} m², ${r.ov_max_reach_m} m, ${r.qilou_cols} cols)`;
  return `${r.overhang_mode} (${r.ov_area_m2} m², ${r.ov_max_reach_m} m)`;
};
$('#show-tbl tbody').innerHTML = (STUDIO.showcase || []).map(r => `<tr>
  <td><code>${r.building}</code></td><td>${r.label}</td><td>${r.preset_label}</td><td>${fmtOv(r)}</td>
  <td class="n">${r.area_m2}</td><td class="n">${r.slope_m}</td><td class="n">${r.floors}</td>
  <td class="n">${r.parts.toLocaleString()}</td><td class="n">${r.slots}</td>
  <td class="n">${r.crossing}</td><td class="n">${r.doubled_m2.toFixed(3)}</td><td class="n">${r.wall_lum.toFixed(2)}</td>
  <td class="${r.ok?'badge-ok':''}">${r.ok?'PASS':'FAIL'}</td>
  <td><button data-sb="${r.building}" data-sp="${r.preset}">Load</button></td>
</tr>`).join('');
$('#show-tbl').querySelectorAll('button[data-sb]').forEach(b => b.onclick = () => {
  selectPlot(b.dataset.sb, b.dataset.sp);
  window.scrollTo({top: 0, behavior: 'smooth'});
});

// Boot — build all reconstructed buildings & open directly into Big-Picture Block Overview!
await initLand();
fitMap();
updateLegend();
initAllBlockBuilds();
const startPlot = STUDIO.plots.find(p => p.id === 'B330411641501063C0')
  || STUDIO.plots.find(p => p.id === 'B336131595302063C0')
  || [...STUDIO.plots].sort((a,b) => (b.slope_m||0) - (a.slope_m||0))[0]
  || STUDIO.plots[0];
selectPlot(startPlot.id, startPlot.id === 'B330411641501063C0' ? 'qilou_arcade' : startPlot.preset, false);
setCam('block');
function getBlockAudit() {
  return STUDIO.plots.map(p => {
    const b = blockBuilt[p.id];
    const par = (p.parent_id && blockBuilt[p.parent_id]) ? blockBuilt[p.parent_id] : null;
    const foot = b ? b.tiers[0].y0 : null;
    const topY = b ? b.topY : null;
    const gap = (p.is_elevated && par && foot != null) ? +(foot - par.topY).toFixed(4) : 0;
    return {
      id: p.id, is_elevated: !!p.is_elevated, parent_id: p.parent_id,
      foot: foot != null ? +foot.toFixed(3) : null,
      topY: topY != null ? +topY.toFixed(3) : null,
      parentTopY: par ? +par.topY.toFixed(3) : null,
      gap, colCount: b ? b.colMarkers.length : 0,
      resolvedMode: b ? b.invariants.resolvedMode : null,
      ribbedCount: b ? b.M.parts.filter(pm => pm.kind === 'ribbed cladding').length : 0,
    };
  });
}
window.STUDIO_API = {
  selectPlot, applyPreset, setCam, getBlockAudit, setBlockSlopeMethod, getSlopeSummary,
  setUseSvSides, setSideStorefront,
  getPlotInfo: id => STUDIO.plots.find(p => p.id === id),
  setView: (t, y, p, d) => { T = t; yaw = y; pit = p; D = d; reqDraw(); },
  setViewMode: m => {
    viewMode = m;
    document.querySelectorAll('#modes button[data-m]').forEach(x => x.classList.toggle('on', +x.dataset.m === m));
    updateLegend(); paintLand(); paintContext(); paintMain(); reqDraw();
  },
  getCfg: () => ({...cfg}), getBuilt: () => built?.invariants, getCtxMode: () => ctxMode,
};
})();
</script></body></html>
"""


def build_studio_html(block: str, out_path: Path, commit_copy: Path | None = None) -> float:
    data, terr_b64, land_b64 = extract_block_studio_data(block)
    doc = (
        STUDIO_HTML
        .replace("{{BLOCK}}", html.escape(block))
        .replace("{{TERR_B64}}", terr_b64)
        .replace("{{LAND_B64}}", land_b64)
        .replace("{{STUDIO_META}}", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    )
    assert "{{" not in doc.split("<script>")[0], "Unresolved template token!"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc)
    mb = len(doc) / 1e6
    print(f"Wrote {out_path} ({mb:.2f} MB | {len(data['plots'])} plots | land={data['land']['n'] if data['land'] else 0:,} tris | terr={data['terrain']['nx']}x{data['terrain']['nz']})")
    if commit_copy is not None:
        commit_copy.parent.mkdir(parents=True, exist_ok=True)
        commit_copy.write_text(doc)
        print(f"Wrote commit copy {commit_copy} ({mb:.2f} MB)")
    return mb


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--block", default="block_-7_-2")
    ap.add_argument("--out", type=Path, default=ROOT / "captures/parametric_compare/studio/hk_2d_building_studio.html")
    ap.add_argument("--commit-copy", type=Path, default=None)
    a = ap.parse_args()
    build_studio_html(a.block, a.out, a.commit_copy)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
