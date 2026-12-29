#!/usr/bin/env python3
"""Construct always-correct Hong Kong buildings purely from 2D map polygons + tunable style config.

Inputs (ZERO 3D building survey meshes required):
  - 2D building footprint polygon (from manifest, GeoJSON, or custom user-drawn polygon)
  - 2D carriageway / footway / lane polygons (from ground_floors._street)
  - 2D terrain elevation & surface-class facts (GroundFacts)
  - Tunable BuildingStyleConfig JSON (6 curated HK daylight presets)

Outputs:
  - Semantic Ledger (part_kit.KINDS) + TodoMark artwork slots
  - Optional GLB / _parts.json / _slots.json / _view.npz export
  - Self-verified via unmodified check_parts.py + fuzz_primitives soundness checks

usage:
  .venv-city/bin/python tools/city/prototypes/build_from_2d_map.py --showcase
  .venv-city/bin/python tools/city/prototypes/build_from_2d_map.py --block block_-7_-2 --building B330411641501063C0 --preset qilou_arcade --out DIR
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_shells as B  # noqa: E402
import check_parts as CP  # noqa: E402
import ground_floors as GF  # noqa: E402
import hk_primitives as HK  # noqa: E402
import part_kit as K  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

UP = HK.UP
rgb = HK.rgb


@dataclass
class BuildingStyleConfig:
    """Tunable parametric style configuration for 2D-map-to-3D Hong Kong building generation."""
    preset: str = "tong_lau_classic"
    # Massing & 騎樓 (automatic 2D building ∩ footway overhang + smart columns)
    floors: int = 7
    floor_height: float = 3.05
    podium_floors: int = 0
    tower_setback_m: float = 0.0
    qilou_mode: str = "auto"              # auto | cantilever_only | force_columns | off
    qilou_col_threshold_m: float = 3.00   # kerb-line overhang reach >= threshold triggers pillared columns
    qilou_arcade: bool = False            # legacy alias (maps to force_columns if qilou_mode unset)
    qilou_depth_m: float = 1.55           # fallback synthetic recess depth when force_columns on flush plot
    qilou_col_thick_m: float = 0.58
    # Materials & daylight palette (wall colors auto-clamped to sRGB luminance [0.42, 0.80])
    wall_material: str = "plain"          # plain | small_tile | stone_panel | ribbed_cladding
    wall_color: str = "#c7c1b4"
    trim_color: str = "#b5afa3"
    accent_color: str = "#6a8a7e"
    fascia_color: str = "#3f5a52"
    awning_color: str = "#52786a"
    glass_color: str = "#3b4852"
    # Unit / facade style
    unit_style: str = "casement_strip"    # casement_strip | punched | balcony | bay_window | curtain_wall
    bay_width_m: float = 3.2
    hoods: bool = True
    spandrels: bool = True
    drain_pipes: bool = True
    # Street & owner-added layer
    street_commercial: bool = True
    shop_canopy_mode: str = "awning"      # awning | canopy | mixed | none
    narrow_stair_door: bool = True
    hanging_signs: bool = True
    ac_mode: str = "condenser"            # condenser | window_ac | mixed | none
    ac_density: float = 0.58
    rain_shelter_rate: float = 0.22
    flower_rack_rate: float = 0.24
    washing_rate: float = 0.10
    solar_panels: bool = True
    terrace_garden: bool = False

    def sanitized(self) -> "BuildingStyleConfig":
        """Clamp every tunable parameter to always-correct geometric & daylight bounds."""
        d = asdict(self)
        d["floors"] = int(np.clip(d["floors"], 1, 45))
        d["floor_height"] = float(np.clip(d["floor_height"], 2.80, 3.80))
        d["podium_floors"] = int(np.clip(d["podium_floors"], 0, min(5, d["floors"] - 1)))
        d["tower_setback_m"] = float(np.clip(d["tower_setback_m"], 0.0, 5.0))
        if d["qilou_mode"] not in ("auto", "cantilever_only", "force_columns", "off"):
            d["qilou_mode"] = "auto"
        d["qilou_col_threshold_m"] = float(np.clip(d["qilou_col_threshold_m"], 1.60, 4.50))
        d["qilou_depth_m"] = float(np.clip(d["qilou_depth_m"], 0.90, 2.50))
        d["qilou_col_thick_m"] = float(np.clip(d["qilou_col_thick_m"], 0.35, 0.85))
        d["bay_width_m"] = float(np.clip(d["bay_width_m"], 2.4, 5.2))
        d["ac_density"] = float(np.clip(d["ac_density"], 0.0, 0.90))
        d["rain_shelter_rate"] = float(np.clip(d["rain_shelter_rate"], 0.0, 0.65))
        d["flower_rack_rate"] = float(np.clip(d["flower_rack_rate"], 0.0, 0.65))
        d["washing_rate"] = float(np.clip(d["washing_rate"], 0.0, 0.45))
        if d["wall_material"] not in ("plain", "small_tile", "stone_panel", "ribbed_cladding"):
            d["wall_material"] = "plain"
        if d["unit_style"] not in ("casement_strip", "punched", "balcony", "bay_window", "curtain_wall"):
            d["unit_style"] = "casement_strip"
        if d["shop_canopy_mode"] not in ("awning", "canopy", "mixed", "none"):
            d["shop_canopy_mode"] = "awning"
        if d["ac_mode"] not in ("condenser", "window_ac", "mixed", "none"):
            d["ac_mode"] = "condenser"
        d["wall_color"] = HK.clamp_wall_hex(d["wall_color"], "#c7c1b4")
        d["trim_color"] = HK.clamp_wall_hex(d["trim_color"], "#b5afa3")
        return BuildingStyleConfig(**d)


MIN_TOWER_WIDTH_M = 5.50
MAX_TOWER_ASPECT = 4.50


def poly_inscribed_diam(poly) -> tuple[float, float, float]:
    """Return (mrr_min_m, mrr_max_m, max_inscribed_diam_m) for a 2D polygon."""
    ps = B.polys(HK.safe_geom(poly))
    if not ps:
        return 0.0, 0.0, 0.0
    p = max(ps, key=lambda q: q.area)
    mrr = p.minimum_rotated_rectangle
    cs = list(mrr.exterior.coords)
    if len(cs) < 5:
        return 0.0, 0.0, 0.0
    lens = sorted([math.hypot(cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1]) for i in range(4)])
    lo, hi = 0.0, lens[0] * 0.6
    for _ in range(12):
        mid = 0.5 * (lo + hi)
        if not p.buffer(-mid).is_empty:
            lo = mid
        else:
            hi = mid
    return float(lens[0]), float(lens[2]), float(2.0 * lo)


def default_preset_for_plot(bid: str, area: float, height: float, mrr_min: float | None = None) -> str:
    """Pick a structurally feasible HK preset purely from 2D footprint area, width, and height."""
    for s_bid, s_preset, _ in SHOWCASE_PLOTS:
        if s_bid == bid:
            return s_preset
    if mrr_min is not None and mrr_min < 8.0 and height < 45.0:
        return "qilou_arcade" if area < 85.0 else "tong_lau_classic"
    if area >= 380.0 and height < 45.0:
        return "modern_podium_tower"
    if height >= 55.0:
        return "curtain_commercial"
    if height >= 32.0 and (mrr_min is None or mrr_min >= 8.0):
        return "stepped_composite"
    if area < 85.0:
        return "qilou_arcade"
    return "tong_lau_classic"


STYLE_PRESETS: dict[str, dict] = {
    "tong_lau_classic": {
        "label": "Tong Lau Classic (唐樓)",
        "floors": 7, "floor_height": 3.05, "podium_floors": 0, "tower_setback_m": 0.0,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.58,
        "wall_material": "small_tile", "wall_color": "#c7c1b4", "trim_color": "#b5afa3",
        "accent_color": "#6a8a7e", "fascia_color": "#3f5a52", "awning_color": "#52786a", "glass_color": "#3b4852",
        "unit_style": "casement_strip", "bay_width_m": 3.2, "hoods": True, "spandrels": True, "drain_pipes": True,
        "street_commercial": True, "shop_canopy_mode": "awning", "narrow_stair_door": True, "hanging_signs": True,
        "ac_mode": "mixed", "ac_density": 0.62, "rain_shelter_rate": 0.24, "flower_rack_rate": 0.24, "washing_rate": 0.12,
        "solar_panels": True, "terrace_garden": False,
    },
    "qilou_arcade": {
        "label": "Qilou Arcade (騎樓)",
        "floors": 6, "floor_height": 3.15, "podium_floors": 0, "tower_setback_m": 0.0,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.58,
        "wall_material": "plain", "wall_color": "#cdc7bc", "trim_color": "#b9b4a8",
        "accent_color": "#8c7d65", "fascia_color": "#6e463f", "awning_color": "#8a5c4f", "glass_color": "#3a454d",
        "unit_style": "punched", "bay_width_m": 3.0, "hoods": True, "spandrels": False, "drain_pipes": True,
        "street_commercial": True, "shop_canopy_mode": "awning", "narrow_stair_door": True, "hanging_signs": True,
        "ac_mode": "condenser", "ac_density": 0.54, "rain_shelter_rate": 0.16, "flower_rack_rate": 0.30, "washing_rate": 0.08,
        "solar_panels": True, "terrace_garden": False,
    },
    "stepped_composite": {
        "label": "Stepped Composite (商住綜合)",
        "floors": 10, "floor_height": 3.05, "podium_floors": 2, "tower_setback_m": 1.8,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.58,
        "wall_material": "small_tile", "wall_color": "#c4bb9e", "trim_color": "#b2aba0",
        "accent_color": "#768b96", "fascia_color": "#3a4f66", "awning_color": "#6a7b84", "glass_color": "#3b4a56",
        "unit_style": "casement_strip", "bay_width_m": 3.4, "hoods": False, "spandrels": True, "drain_pipes": True,
        "street_commercial": True, "shop_canopy_mode": "canopy", "narrow_stair_door": True, "hanging_signs": True,
        "ac_mode": "condenser", "ac_density": 0.52, "rain_shelter_rate": 0.10, "flower_rack_rate": 0.22, "washing_rate": 0.08,
        "solar_panels": True, "terrace_garden": True,
    },
    "modern_podium_tower": {
        "label": "Modern Podium Tower (現代基座塔樓)",
        "floors": 16, "floor_height": 3.15, "podium_floors": 3, "tower_setback_m": 2.4,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.62,
        "wall_material": "stone_panel", "wall_color": "#c9c0b5", "trim_color": "#9ca0a2",
        "accent_color": "#4b5258", "fascia_color": "#3d4248", "awning_color": "#52585e", "glass_color": "#2f414d",
        "unit_style": "balcony", "bay_width_m": 3.8, "hoods": False, "spandrels": True, "drain_pipes": False,
        "street_commercial": True, "shop_canopy_mode": "canopy", "narrow_stair_door": False, "hanging_signs": False,
        "ac_mode": "condenser", "ac_density": 0.36, "rain_shelter_rate": 0.0, "flower_rack_rate": 0.08, "washing_rate": 0.0,
        "solar_panels": True, "terrace_garden": True,
    },
    "curtain_commercial": {
        "label": "Curtain Office (玻璃幕牆)",
        "floors": 22, "floor_height": 3.35, "podium_floors": 2, "tower_setback_m": 1.4,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.62,
        "wall_material": "ribbed_cladding", "wall_color": "#b0bcc2", "trim_color": "#8e989e",
        "accent_color": "#4a5a66", "fascia_color": "#343b42", "awning_color": "#48545e", "glass_color": "#3e5361",
        "unit_style": "curtain_wall", "bay_width_m": 2.8, "hoods": False, "spandrels": True, "drain_pipes": False,
        "street_commercial": True, "shop_canopy_mode": "canopy", "narrow_stair_door": False, "hanging_signs": False,
        "ac_mode": "none", "ac_density": 0.0, "rain_shelter_rate": 0.0, "flower_rack_rate": 0.0, "washing_rate": 0.0,
        "solar_panels": True, "terrace_garden": True,
    },
    "stylish_pastel_walkup": {
        "label": "Stylish Pastel Walk-up (精品粉彩唐樓)",
        "floors": 8, "floor_height": 3.10, "podium_floors": 0, "tower_setback_m": 0.0,
        "qilou_mode": "auto", "qilou_col_threshold_m": 3.00, "qilou_arcade": False, "qilou_depth_m": 1.55, "qilou_col_thick_m": 0.58,
        "wall_material": "plain", "wall_color": "#a8b8b1", "trim_color": "#d4cec2",
        "accent_color": "#9b6d65", "fascia_color": "#3f5a52", "awning_color": "#8a5c4f", "glass_color": "#36464f",
        "unit_style": "bay_window", "bay_width_m": 3.5, "hoods": False, "spandrels": True, "drain_pipes": True,
        "street_commercial": True, "shop_canopy_mode": "awning", "narrow_stair_door": True, "hanging_signs": True,
        "ac_mode": "condenser", "ac_density": 0.42, "rain_shelter_rate": 0.14, "flower_rack_rate": 0.36, "washing_rate": 0.04,
        "solar_panels": True, "terrace_garden": True,
    },
}

SHOWCASE_PLOTS = [
    ("B329821646801063C0", "tong_lau_classic", "Narrow 60 m² Tong Lau"),
    ("B330411641501063C0", "qilou_arcade", "Corner 騎樓 Arcade"),
    ("B330341642101063C0", "stylish_pastel_walkup", "Sloped Hillside Walk-up"),
    ("B330551650302063C0", "stepped_composite", "Wide Composite Corner"),
    ("B329891649402063C0", "modern_podium_tower", "Soho 189 Modern Podium"),
    ("B329921648201063C0", "curtain_commercial", "Tall Curtain Tower"),
]


def load_style_config(preset: str = "tong_lau_classic", config_path: Path | None = None) -> BuildingStyleConfig:
    base = {k: v for k, v in STYLE_PRESETS.get(preset, STYLE_PRESETS["tong_lau_classic"]).items() if k != "label"}
    base["preset"] = preset if preset in STYLE_PRESETS else "tong_lau_classic"
    if config_path and config_path.is_file():
        over = json.loads(config_path.read_text())
        for k, v in over.items():
            if k in BuildingStyleConfig.__dataclass_fields__:
                base[k] = v
        # Backwards compat: older style.json setting qilou_arcade=True without explicit qilou_mode
        if over.get("qilou_arcade") and "qilou_mode" not in over:
            base["qilou_mode"] = "force_columns"
    return BuildingStyleConfig(**base).sanitized()


def _make_qilou_ground_tier_from_gf(gf, fp, depth: float) -> object:
    """Recess longest eligible street-front edge inward by depth m to form a synthetic 騎樓 overhang."""
    if fp.is_empty or fp.area < 28.0:
        return fp
    edges = HK.wall_edges(fp)
    cands = []
    for a, b, n, L in edges:
        if L < 5.0:
            continue
        mid = (a + b) * 0.5
        c_near = HK.ground_cls(gf, float(mid[0] + n[0] * 1.2), float(mid[1] + n[1] * 1.2))
        c_far = HK.ground_cls(gf, float(mid[0] + n[0] * 3.5), float(mid[1] + n[1] * 3.5))
        if c_near in (1, 2) or c_far in (1, 2):
            cands.append((L, a, b, n))
    if not cands:
        return fp
    L, a, b, n = max(cands, key=lambda x: x[0])
    t_vec = (b - a) / L
    strip = Polygon([
        a - t_vec * 0.5 + n * 0.25,
        b + t_vec * 0.5 + n * 0.25,
        b + t_vec * 0.5 - n * depth,
        a - t_vec * 0.5 - n * depth,
    ])
    recessed = HK.clean_poly(HK.safe_diff(fp, strip), tol=0.10, min_area=12.0)
    if recessed.is_empty or len(B.polys(recessed)) != 1 or recessed.area < 0.55 * fp.area:
        return fp
    return recessed


def _measure_overhang_polys(ground_poly, upper_poly, gf, carriageway_poly, footway_poly, neighbours=None):
    """Compute filtered overhang polygons (upper - ground), area, avg depth, max reach, and outer rim edges."""
    ov_diff = HK.safe_diff(upper_poly, ground_poly)
    ov_polys = [
        p for p in B.polys(HK.safe_geom(ov_diff))
        if p.area >= 1.5 and p.buffer(0.15).intersects(ground_poly)
    ]
    if not ov_polys:
        return [], 0.0, 0.0, 0.0, []
    ov_area = float(sum(p.area for p in ov_polys))
    shared_len = float(sum(p.boundary.intersection(ground_poly.buffer(0.12)).length for p in ov_polys))
    avg_depth = ov_area / max(shared_len, 0.5)
    max_reach = 0.0
    for p in ov_polys:
        ext = LineString(p.exterior.coords)
        n_samp = max(2, int(math.ceil(ext.length / 0.5)))
        for k in range(n_samp + 1):
            pt = ext.interpolate(min(ext.length, k * 0.5))
            d = float(ground_poly.distance(pt))
            if d > max_reach:
                max_reach = d
    nbr_polys = [op for _, _, _, op in (neighbours or [])]
    rim_edges = []
    for p in ov_polys:
        for a, b, n, L in HK.wall_edges(p):
            if L < 2.2:
                continue
            mid = (a + b) * 0.5
            if ground_poly.buffer(0.25).contains(Point(mid)):
                continue
            p_out = mid + n * 0.8
            c_out = HK.ground_cls(gf, float(p_out[0]), float(p_out[1]))
            in_street = (
                c_out in (1, 2, 6)
                or carriageway_poly.buffer(0.20).contains(Point(p_out))
                or footway_poly.buffer(0.20).contains(Point(p_out))
            )
            if not in_street:
                continue
            if any(op.buffer(0.35).contains(Point(mid + n * 0.35)) for op in nbr_polys):
                continue
            d_to_cw = float(carriageway_poly.distance(Point(mid)))
            out_cls_1m = HK.ground_cls(gf, float(mid[0] + n[0] * 1.0), float(mid[1] + n[1] * 1.0))
            # Only edges sitting right at the kerb between pedestrian and carriageway may carry auto columns
            at_kerb = bool(d_to_cw <= 0.65 and out_cls_1m == 1)
            rim_edges.append({
                "a": a,
                "b": b,
                "n": n,
                "L": float(L),
                "reach": float(ground_poly.distance(Point(mid))),
                "d_to_cw": round(d_to_cw, 2),
                "at_kerb": at_kerb,
            })
    return ov_polys, ov_area, avg_depth, max_reach, rim_edges


def analyze_2d_footprint_overhang(
    raw_fp,
    footway_poly,
    carriageway_poly,
    lane_poly,
    gf,
    qilou_mode: str = "auto",
    col_threshold_m: float = 3.00,
    fallback_depth_m: float = 1.55,
    neighbours: list[tuple[str, float, float, object]] | None = None,
    forced_ground_poly=None,
    forced_upper_poly=None,
) -> dict:
    """Split a raw 2D building footprint into ground (clear of street/footway) and upper (keeps fp ∩ footway).

    Kerb-line-only rule in 'auto' mode:
      - flush: no meaningful pedestrian overlap (or qilou_mode == 'off')
      - cantilever: overhang exists, OR reach < col_threshold_m, OR outer rim is NOT at carriageway kerb
      - pillared: outer rim sits at kerb (d_to_cw <= 0.65 m, out_cls_1m == 1) AND reach >= col_threshold_m
      - pillared_synthetic: qilou_mode == 'force_columns' on a flush plot using fallback_depth_m
    """
    fp_clean = HK.clean_poly(HK.strip_fins(HK.safe_geom(raw_fp), 0.25), tol=0.10, min_area=4.0)
    if fp_clean.is_empty:
        fp_clean = HK.safe_geom(raw_fp)
    fw = HK.safe_geom(footway_poly)
    cw = HK.safe_geom(carriageway_poly)
    ln = HK.safe_geom(lane_poly)
    street_all = HK.safe_union([cw, fw, ln])
    cw_ln = HK.safe_union([cw, ln])

    if forced_ground_poly is not None:
        ground_poly = HK.safe_geom(forced_ground_poly)
    else:
        ground_poly = HK.clean_poly(HK.strip_fins(HK.safe_diff(fp_clean, street_all.buffer(0.05)), 0.25), tol=0.10, min_area=6.0)
        if ground_poly.is_empty or ground_poly.area < 0.30 * fp_clean.area:
            ground_poly = fp_clean

    if forced_upper_poly is not None:
        upper_cand = HK.safe_geom(forced_upper_poly)
    else:
        # Build upper candidate without a 5 cm slit along the footway boundary
        upper_raw = HK.safe_diff(fp_clean, cw_ln.buffer(0.05))
        upper_cand = HK.clean_poly(HK.strip_fins(HK.safe_union([ground_poly, upper_raw]), 0.25), tol=0.10, min_area=6.0)
        if upper_cand.is_empty:
            upper_cand = ground_poly

    ov_polys, ov_area, avg_depth, max_reach, rim_edges = _measure_overhang_polys(
        ground_poly, upper_cand, gf, cw, fw, neighbours
    )

    has_kerb_pillared_edge = any(re.get("at_kerb", False) and re["reach"] >= col_threshold_m for re in rim_edges)
    if qilou_mode == "off":
        resolved_mode = "flush"
        upper_poly = ground_poly
        ov_polys, ov_area, avg_depth, max_reach, rim_edges = [], 0.0, 0.0, 0.0, []
    elif ov_area >= 2.0 and max_reach >= 0.70:
        upper_poly = upper_cand
        if qilou_mode == "cantilever_only":
            resolved_mode = "cantilever"
        elif qilou_mode == "force_columns":
            resolved_mode = "pillared"
        elif has_kerb_pillared_edge:
            resolved_mode = "pillared"
        else:
            resolved_mode = "cantilever"
    else:
        if qilou_mode == "force_columns":
            recessed = _make_qilou_ground_tier_from_gf(gf, ground_poly, fallback_depth_m)
            if not recessed.is_empty and recessed.area < ground_poly.area - 2.0:
                upper_poly = ground_poly
                ground_poly = recessed
                ov_polys, ov_area, avg_depth, max_reach, rim_edges = _measure_overhang_polys(
                    ground_poly, upper_poly, gf, cw, fw, neighbours
                )
                resolved_mode = "pillared_synthetic"
            else:
                resolved_mode = "flush"
                upper_poly = ground_poly
                ov_polys, ov_area, avg_depth, max_reach, rim_edges = [], 0.0, 0.0, 0.0, []
        else:
            resolved_mode = "flush"
            upper_poly = ground_poly
            ov_polys, ov_area, avg_depth, max_reach, rim_edges = [], 0.0, 0.0, 0.0, []

    return {
        "ground_poly": ground_poly,
        "upper_poly": upper_poly,
        "overhang_polys": ov_polys,
        "ov_area": round(float(ov_area), 2),
        "avg_depth": round(float(avg_depth), 2),
        "max_reach": round(float(max_reach), 2),
        "rim_edges": rim_edges,
        "resolved_mode": resolved_mode,
    }


def _safe_setback_tower_fp(base_fp, desired_sb: float) -> tuple[object | None, float]:
    """Compute a structurally feasible setback tower polygon (>= 5.5 m inscribed diameter, aspect <= 4.5)."""
    if desired_sb <= 0.25 or base_fp.area < 95.0:
        return None, 0.0
    _, _, diam = poly_inscribed_diam(base_fp)
    max_sb = max(0.0, (diam - MIN_TOWER_WIDTH_M) * 0.5)
    if max_sb < 0.60:
        return None, 0.0
    eff_sb = min(float(desired_sb), max_sb)
    tow_fp = HK.clean_poly(base_fp.buffer(-eff_sb, join_style=2), tol=0.12, min_area=24.0)
    if tow_fp.is_empty or tow_fp.area < 0.25 * base_fp.area:
        return None, 0.0
    wmin, wmax, tdiam = poly_inscribed_diam(tow_fp)
    if tdiam < MIN_TOWER_WIDTH_M - 0.10 or (wmax / max(wmin, 0.1)) > MAX_TOWER_ASPECT:
        return None, 0.0
    return tow_fp, round(eff_sb, 2)


def _make_tiers_from_2d(
    site: HK.LegalSite,
    cfg: BuildingStyleConfig,
    ov_info: dict,
    base_y_override: float | None = None,
    is_elevated_tower: bool = False,
    has_child_tower: bool = False,
) -> tuple[list[tuple[float, float, object]], bool]:
    """Generate 1-3 clean nested legal tiers with feasible structural thickness & podium-tower stacking."""
    g_fp = ov_info["ground_poly"]
    u_fp = ov_info["upper_poly"]
    fh = float(cfg.floor_height)

    if is_elevated_tower and base_y_override is not None:
        # Elevated tower stacked cleanly flush (+5 mm seam) on parent podium roof
        y0 = float(base_y_override) + 0.005
        top_y = y0 + max(2, cfg.floors) * fh
        return [(y0, top_y, g_fp)], False

    has_overhang = (ov_info["resolved_mode"] != "flush" and u_fp.area > g_fp.area + 1.5)
    foot = float(site.foot)
    st_top = max(foot + 4.1, site.gmax + 4.2)
    upper_floors = max(1, cfg.floors - 1)
    top_y = st_top + upper_floors * fh

    allow_setback = (not has_child_tower) and cfg.podium_floors >= 1 and cfg.tower_setback_m > 0.25

    if has_overhang:
        if allow_setback:
            pod_top = max(st_top + (cfg.podium_floors - 1) * fh, site.gmax + 4.2 + (cfg.podium_floors - 1) * fh)
            if top_y - pod_top >= fh * 2:
                tow_fp, _ = _safe_setback_tower_fp(u_fp, cfg.tower_setback_m)
                if tow_fp is not None:
                    return [(foot, st_top, g_fp), (st_top, pod_top, u_fp), (pod_top, top_y, tow_fp)], True
        return [(foot, st_top, g_fp), (st_top, top_y, u_fp)], True

    if allow_setback:
        pod_top = max(st_top + (cfg.podium_floors - 1) * fh, site.gmax + 4.2 + (cfg.podium_floors - 1) * fh)
        if top_y - pod_top >= fh * 2:
            tow_fp, _ = _safe_setback_tower_fp(g_fp, cfg.tower_setback_m)
            if tow_fp is not None:
                return [(foot, pod_top, g_fp), (pod_top, top_y, tow_fp)], False

    return [(foot, top_y, g_fp)], False


def resolve_block_2d_layout(
    rows: list[dict],
    gf,
    carriageway_poly,
    footway_poly,
    lane_poly,
) -> tuple[dict[str, dict], dict]:
    """Resolve stacked podium+tower pairs & clip same-floor 2D overlaps across an entire block.

    Returns (layout_by_id, summary_dict).
    """
    cw = HK.safe_geom(carriageway_poly)
    fw = HK.safe_geom(footway_poly)
    ln = HK.safe_geom(lane_poly)
    street_all = HK.safe_union([cw, fw, ln])
    cw_ln = HK.safe_union([cw, ln])

    items = {}
    for r in rows:
        bid = r["id"]
        fp_raw = HK.clean_poly(HK.strip_fins(HK.safe_geom(shape(r["footprint_geometry"]).buffer(0)), 0.25), tol=0.10, min_area=4.0)
        if fp_raw.is_empty:
            continue
        p_main = max(B.polys(fp_raw), key=lambda q: q.area)
        gmin, _, gmax = HK.sample_ground_grid(gf, p_main, float(r["ground"]))
        wmin, wmax, diam = poly_inscribed_diam(p_main)
        h = float(r["height"])
        preset = default_preset_for_plot(bid, float(p_main.area), h, wmin)
        cfg = load_style_config(preset)
        floors = max(2, min(40, int(round(h / cfg.floor_height))))
        cfg.floors = floors
        foot = gmin - 0.40
        st_top = max(foot + 4.1, gmax + 4.2)
        est_top = st_top + max(1, floors - 1) * cfg.floor_height
        items[bid] = {
            "id": bid,
            "row": r,
            "fp_raw": p_main,
            "gmin": float(gmin),
            "gmax": float(gmax),
            "foot": float(foot),
            "st_top": float(st_top),
            "raw_top": float(r["ground"] + h),
            "est_top": float(est_top),
            "height": h,
            "wmin": round(wmin, 2),
            "wmax": round(wmax, 2),
            "inscr_d": round(diam, 2),
            "preset": preset,
            "cfg": cfg,
            "floors": floors,
            "parent_id": None,
            "is_elevated_tower": False,
            "has_child_tower": False,
            "child_ids": [],
            "base_y_override": None,
        }

    # Rule A: Detect stacked podium + tower complexes purely from 2D containment + height
    bids = sorted(items.keys())
    stacked_pairs = []
    for bid_t in bids:
        t = items[bid_t]
        best_p = None
        best_frac = 0.0
        for bid_p in bids:
            if bid_p == bid_t:
                continue
            p = items[bid_p]
            if p["fp_raw"].area <= t["fp_raw"].area * 1.15:
                continue
            if t["raw_top"] <= p["raw_top"] + 1.0:
                continue
            inter = p["fp_raw"].intersection(t["fp_raw"]).area
            frac = inter / max(t["fp_raw"].area, 1e-6)
            if frac >= 0.55 and frac > best_frac:
                best_frac = frac
                best_p = p
        if best_p is not None:
            t["parent_id"] = best_p["id"]
            t["is_elevated_tower"] = True
            t["base_y_override"] = best_p["est_top"]
            # Keep tower floors realistic above podium roof
            rem_h = max(6.2, t["raw_top"] - best_p["est_top"])
            t["floors"] = max(2, min(38, int(round(rem_h / t["cfg"].floor_height))))
            t["cfg"].floors = t["floors"]
            t["est_top"] = best_p["est_top"] + 0.005 + t["floors"] * t["cfg"].floor_height
            best_p["has_child_tower"] = True
            best_p["child_ids"].append(bid_t)
            best_p["cfg"].podium_floors = 0
            best_p["cfg"].tower_setback_m = 0.0
            stacked_pairs.append((best_p["id"], bid_t, round(best_frac, 2)))

    # Rule B: Clip same-floor adjacent building overlaps (0.00 m2 same-floor overlap)
    # Process ground-level buildings first (largest area first), then elevated towers (largest area first)
    ground_order = sorted(
        [b for b in bids if not items[b]["is_elevated_tower"]],
        key=lambda b: (-items[b]["fp_raw"].area, b),
    )
    elev_order = sorted(
        [b for b in bids if items[b]["is_elevated_tower"]],
        key=lambda b: (-items[b]["fp_raw"].area, b),
    )

    claimed_g = []
    claimed_u = []
    clipped_pairs = []
    for bid in ground_order:
        it = items[bid]
        fp = it["fp_raw"]
        g_raw = HK.clean_poly(HK.strip_fins(HK.safe_diff(fp, street_all.buffer(0.05)), 0.25), tol=0.10, min_area=6.0)
        if g_raw.is_empty or g_raw.area < 0.30 * fp.area:
            g_raw = fp
        u_raw = HK.clean_poly(HK.strip_fins(HK.safe_union([g_raw, HK.safe_diff(fp, cw_ln.buffer(0.05))]), 0.25), tol=0.10, min_area=6.0)
        if u_raw.is_empty:
            u_raw = g_raw

        orig_ga, orig_ua = g_raw.area, u_raw.area
        for cid, cy0, cy1, cg in claimed_g:
            if min(it["est_top"], cy1) - max(it["foot"], cy0) > 0.2:
                if g_raw.intersects(cg):
                    diff_g = HK.clean_poly(HK.safe_diff(g_raw, cg.buffer(0.05)), tol=0.02, min_area=6.0)
                    if not diff_g.is_empty:
                        g_raw = max(B.polys(diff_g), key=lambda q: q.area)
                        clipped_pairs.append((cid, bid, round(orig_ga - g_raw.area, 2)))
        for cid, cy0, cy1, cu in claimed_u:
            if min(it["est_top"], cy1) - max(it["st_top"], cy0) > 0.2:
                if u_raw.intersects(cu):
                    diff_u = HK.clean_poly(HK.safe_diff(u_raw, cu.buffer(0.05)), tol=0.02, min_area=6.0)
                    if not diff_u.is_empty:
                        u_raw = max(B.polys(diff_u), key=lambda q: q.area)
        # Ensure ground_poly remains subset of upper_poly without re-simplifying into neighbours
        u_raw = HK.clean_poly(HK.safe_union([g_raw, u_raw]), tol=0.01, min_area=6.0)
        u_raw = max(B.polys(u_raw), key=lambda q: q.area)
        it["ground_poly"] = g_raw
        it["upper_poly"] = u_raw
        it["fp_clipped"] = u_raw
        claimed_g.append((bid, it["foot"], it["est_top"], g_raw))
        claimed_u.append((bid, it["st_top"], it["est_top"], u_raw))

    claimed_elev = []
    for bid in elev_order:
        it = items[bid]
        fp = it["fp_raw"]
        for cid, cy0, cy1, cu in claimed_u:
            if cid == it["parent_id"]:
                continue
            if min(it["est_top"], cy1) - max(it["base_y_override"], cy0) > 0.2:
                if fp.intersects(cu):
                    diff_e = HK.clean_poly(HK.safe_diff(fp, cu.buffer(0.05)), tol=0.02, min_area=6.0)
                    if not diff_e.is_empty:
                        fp = max(B.polys(diff_e), key=lambda q: q.area)
        for cid, cy0, cy1, ce in claimed_elev:
            if min(it["est_top"], cy1) - max(it["base_y_override"], cy0) > 0.2:
                if fp.intersects(ce):
                    diff_e = HK.clean_poly(HK.safe_diff(fp, ce.buffer(0.05)), tol=0.02, min_area=6.0)
                    if not diff_e.is_empty:
                        fp = max(B.polys(diff_e), key=lambda q: q.area)
        it["ground_poly"] = fp
        it["upper_poly"] = fp
        it["fp_clipped"] = fp
        claimed_elev.append((bid, it["base_y_override"], it["est_top"], fp))

    # Build resolved neighbours & overhang analysis per building
    for bid, it in items.items():
        if it["is_elevated_tower"]:
            nbrs = [
                (oid, o["base_y_override"] if o["is_elevated_tower"] else o["foot"], o["est_top"], o["upper_poly"])
                for oid, o in items.items()
                if oid != bid and oid != it["parent_id"]
            ]
            ov = {
                "ground_poly": it["ground_poly"],
                "upper_poly": it["upper_poly"],
                "overhang_polys": [],
                "ov_area": 0.0,
                "avg_depth": 0.0,
                "max_reach": 0.0,
                "rim_edges": [],
                "resolved_mode": "flush",
            }
        else:
            nbrs = [
                (oid, o["base_y_override"] if o["is_elevated_tower"] else o["foot"], o["est_top"], o["upper_poly"])
                for oid, o in items.items()
                if oid != bid and (not o["is_elevated_tower"] or o["parent_id"] != bid)
            ]
            ov = analyze_2d_footprint_overhang(
                raw_fp=it["fp_clipped"],
                footway_poly=fw,
                carriageway_poly=cw,
                lane_poly=ln,
                gf=gf,
                qilou_mode=it["cfg"].qilou_mode,
                col_threshold_m=it["cfg"].qilou_col_threshold_m,
                fallback_depth_m=it["cfg"].qilou_depth_m,
                neighbours=nbrs,
                forced_ground_poly=it["ground_poly"],
                forced_upper_poly=it["upper_poly"],
            )
        it["ov_info"] = ov
        it["neighbours_resolved"] = nbrs
        it["child_fps"] = [items[cid]["fp_clipped"] for cid in it["child_ids"] if cid in items]

    summary = {
        "total_buildings": len(items),
        "stacked_pairs": stacked_pairs,
        "clipped_overlaps": len(clipped_pairs),
        "auto_pillared": [b for b, it in items.items() if it["ov_info"]["resolved_mode"] == "pillared"],
        "auto_cantilever": [b for b, it in items.items() if it["ov_info"]["resolved_mode"] == "cantilever"],
        "auto_flush": [b for b, it in items.items() if it["ov_info"]["resolved_mode"] == "flush"],
    }
    return items, summary


def _emit_sheltered_street_storey(
    wf: HK.WallFrame,
    foot_y: float,
    top_y: float,
    is_commercial: bool,
    bay_width: float,
    narrow_stair_door: bool,
) -> dict:
    """Emit ground-floor shopfronts tucked safely underneath an overhanging 騎樓 soffit (zero canopies/awnings)."""
    mb = wf.mb
    c = wf.site.palette.lin()
    info = {"street_top": float(top_y), "canopy_top": None, "has_canopy": False, "n_shops": 0, "has_awning": False}
    with mb.part("street wall", "rule", wf.site.bid, side=wf.side, w=round(wf.L, 2), h=round(top_y - foot_y, 2)) as sw_id:
        wf.rect("V4Ground", 0.0, wf.L, foot_y, top_y, 0.0, c["ground"])
    if wf.role == "party_wall" or wf.L < 1.9:
        return info
    usable = wf.L - 0.60
    if usable < 1.3:
        return info
    pier = 0.30
    glass_col = rgb("#313d46")
    shutter_col = rgb(HK.HK_SHUTTER_GREY)
    trim_col = c["trim"]
    bay_specs = []
    if is_commercial and narrow_stair_door and 4.0 <= wf.L <= 7.2 and HK.seeded(f"tdoor:{wf.site.bid}:{wf.side}") < 0.65:
        dw = 1.15
        if usable - pier - dw >= 2.0:
            bay_specs = [(0.30, 0.30 + dw, "stair"), (0.30 + dw + pier, wf.L - 0.30, "shop")]
    if not bay_specs:
        nb = max(1, int(round(usable / max(2.8, bay_width))))
        bw = (usable - pier * (nb - 1)) / nb
        if bw < 1.4:
            nb, bw = 1, usable
        for i in range(nb):
            u0 = 0.30 + i * (bw + pier)
            u1 = u0 + bw
            if is_commercial and narrow_stair_door and i == nb - 1 and nb >= 2 and bw >= 1.6 and HK.seeded(f"stair:{wf.site.bid}:{wf.side}") < 0.55:
                bay_specs.append((u0, u1, "stair"))
            elif is_commercial:
                bay_specs.append((u0, u1, "shop"))
            else:
                bay_specs.append((u0, u1, "door"))
    wall_pmax = max(wf.classify_span_pavement(u0, u1)[1] for u0, u1, _ in bay_specs)
    head_pad = 0.48 if (top_y - wall_pmax) < 3.6 else 0.92
    open_top = min(top_y - head_pad, wall_pmax + 2.65)
    for i, (u0, u1, btype) in enumerate(bay_specs):
        lpmin, lpmax, _ = wf.classify_span_pavement(u0, u1)
        if (lpmax - lpmin) > 1.35 or open_top - lpmax < 1.85:
            continue
        bay_floor = lpmin - 0.20
        fy0 = open_top + 0.05
        fy1 = min(top_y - 0.14, fy0 + 0.60)
        has_fascia = (fy1 - fy0) >= 0.30
        if btype == "stair":
            du0, du1 = (u0, u1) if (u1 - u0) <= 1.45 else (u0 + 0.15, min(u1 - 0.15, u0 + 1.85))
            HK._emit_stair_door(wf, sw_id, du0, du1, bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(du0, du1, bay_floor, open_top, 0.0, 0.08, "door")
        elif btype == "shop":
            is_shut = HK.seeded(f"shut:{wf.site.bid}:{wf.side}:{i}") < 0.22
            fcol = rgb(HK.HK_FASCIA_TONES[int(HK.seeded(f"fcol:{wf.site.bid}:{wf.side}:{i}") * (len(HK.HK_FASCIA_TONES) - 0.01))])
            HK._emit_shopfront_bay(
                wf, sw_id, u0, u1, bay_floor, lpmax, open_top,
                fy0 if has_fascia else None, fy1 if has_fascia else None,
                glass_col, fcol, trim_col, shutter_col if is_shut else None,
            )
            wf.alloc.reserve(u0, u1, bay_floor, fy1 if has_fascia else open_top, 0.0, 0.10, "shopfront")
            info["n_shops"] += 1
        else:
            HK._emit_stair_door(wf, sw_id, u0 + 0.15, min(u1 - 0.15, u0 + 2.15), bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(u0 + 0.15, min(u1 - 0.15, u0 + 2.15), bay_floor, open_top, 0.0, 0.08, "door")
        if i < len(bay_specs) - 1:
            nu0 = bay_specs[i + 1][0]
            pu0, pu1 = u1 + 0.03, nu0 - 0.03
            if pu1 - pu0 >= 0.10:
                with mb.part("shop pier", "rule", wf.site.bid, side=wf.side):
                    wf.box("V4Trim", pu0, pu1, bay_floor, fy1 if has_fascia else open_top, 0.0, 0.05, trim_col, skip_back=True)
                wf.alloc.reserve(pu0, pu1, bay_floor, fy1 if has_fascia else open_top, 0.0, 0.05, "shop pier")
    return info


def _emit_2d_qilou_structure(
    mb: K.Ledger,
    site: HK.LegalSite,
    tiers: list[tuple[float, float, object]],
    ov_info: dict,
    cfg: BuildingStyleConfig,
    carriageway_poly,
    world_clear: HK.WorldClearance,
    slots_out: list[dict],
) -> int:
    """Emit crisp underside 騎樓 fascia beams and smart kerb columns strictly clear of carriageway & walkways."""
    mode = ov_info["resolved_mode"]
    if mode not in ("cantilever", "pillared", "pillared_synthetic") or len(tiers) < 2:
        return 0
    gpoly = ov_info["ground_poly"]
    soffit_y = float(tiers[1][0])
    if soffit_y - site.gmax < 2.6:
        return 0

    trim_col = HK.P.tint(site.palette.lin()["trim"], 0.88)
    cw_buf = HK.safe_geom(carriageway_poly).buffer(0.10)
    col_d = float(cfg.qilou_col_thick_m)
    col_w = min(0.92, max(0.58, col_d * 1.45))
    min_walk_reach = float(cfg.qilou_col_threshold_m) if (cfg.qilou_mode == "auto" and mode == "pillared") else max(1.25, col_d + 0.65)
    min_gpoly_gap = 1.65 if (cfg.qilou_mode == "auto" and mode == "pillared") else 0.72
    cols_placed = 0

    for re in ov_info["rim_edges"]:
        a, b, n, L = re["a"], re["b"], re["n"], re["L"]
        t_vec = (b - a) / L
        side = HK.side_name(n, site.bearing)
        t3 = np.array([t_vec[0], 0.0, t_vec[1]], dtype=np.float64)
        n3 = np.array([n[0], 0.0, n[1]], dtype=np.float64)

        # Pre-collect valid kerb column positions BEFORE emitting beam or columns.
        # Structural rule: NEVER emit a lone 1-column overhang — require >= 2 columns (one near each end)!
        kerb_ok = bool(re.get("at_kerb", False)) if (cfg.qilou_mode == "auto") else True
        want_edge_cols = (mode in ("pillared", "pillared_synthetic") and kerb_ok and re["reach"] >= min_walk_reach)
        valid_cols = []
        hw, hd = col_w * 0.5, col_d * 0.5
        col_top = soffit_y - 0.244  # meets underside of transfer beam (soffit_y - 0.24) with zero air gap
        cap_y0 = soffit_y - 0.34
        if want_edge_cols:
            n_cols = max(2, int(round(L / 4.2)) + 1)
            for i in range(n_cols):
                u = 0.48 + (L - 0.96) * i / max(1, n_cols - 1) if n_cols > 1 else L * 0.5
                c_xy = a + t_vec * u - n * (col_d * 0.5 + 0.18)
                cpoly = Polygon([
                    c_xy - t_vec * hw - n * hd,
                    c_xy + t_vec * hw - n * hd,
                    c_xy + t_vec * hw + n * hd,
                    c_xy - t_vec * hw + n * hd,
                ])
                if gpoly.buffer(min_gpoly_gap).intersects(cpoly):
                    continue
                if cw_buf.intersects(cpoly):
                    continue
                gh = HK.ground_h(site.gf, float(c_xy[0]), float(c_xy[1]), site.gmin)
                if soffit_y - gh < 2.6:
                    continue
                if not world_clear.can_place(cpoly, gh - 0.30, col_top, allow_tags=("overhang",)):
                    continue
                valid_cols.append((c_xy, cpoly, gh))
        has_edge_cols = (len(valid_cols) >= 2)

        # 1. Underside 騎樓 soffit fascia lip OR continuous structural transfer beam over column line
        if has_edge_cols:
            beam_d0 = -(col_d + 0.20)
            beam_y0 = soffit_y - 0.24
            bpoly = Polygon([
                a + n * beam_d0,
                b + n * beam_d0,
                b - n * 0.02,
                a - n * 0.02,
            ])
            if world_clear.can_place(bpoly, beam_y0, soffit_y - 0.004):
                with mb.part("overhang", "rule", site.bid, side=side, what="qilou_transfer_beam", w=round(L, 2)):
                    mb.add_box(
                        "V4Trim", HK.v3(a, 0.0), t3, n3, UP,
                        0.06, L - 0.06, beam_y0, soffit_y - 0.004, beam_d0, -0.02,
                        trim_col, skip_back=False,
                    )
                world_clear.add("overhang", bpoly, beam_y0, soffit_y - 0.004)
        else:
            fpoly = Polygon([
                a - n * 0.14,
                b - n * 0.14,
                b - n * 0.02,
                a - n * 0.02,
            ])
            if world_clear.can_place(fpoly, soffit_y - 0.18, soffit_y - 0.004):
                with mb.part("overhang", "rule", site.bid, side=side, what="qilou_fascia", w=round(L, 2)):
                    mb.add_box(
                        "V4Trim", HK.v3(a, 0.0), t3, n3, UP,
                        0.06, L - 0.06, soffit_y - 0.18, soffit_y - 0.004, -0.14, -0.02,
                        trim_col, skip_back=True,
                    )
                world_clear.add("overhang", fpoly, soffit_y - 0.18, soffit_y - 0.004)

        # 2. Emit validated kerb columns (>= 2 per edge!)
        if not has_edge_cols:
            continue
        for c_xy, cpoly, gh in valid_cols:
            plinth_y1 = min(gh + 0.36, cap_y0 - 0.80)
            with mb.part("column", "rule", site.bid, side=side, what="qilou_colonnade", h=round(col_top - gh, 1)) as col_id:
                o3c = HK.v3(c_xy, 0.0)
                # Plinth base (slightly wider & darker)
                mb.add_box("V4Trim", o3c, t3, n3, UP, -(hw + 0.03), hw + 0.03, gh - 0.30, plinth_y1, -(hd + 0.03), hd + 0.03, HK.P.tint(trim_col, 0.84), skip_back=False)
                # Main shaft
                mb.add_box("V4Trim", o3c, t3, n3, UP, -hw, hw, plinth_y1, cap_y0, -hd, hd, trim_col, skip_back=False)
                # Capital collar meeting transfer beam flush
                mb.add_box("V4Trim", o3c, t3, n3, UP, -(hw + 0.04), hw + 0.04, cap_y0, col_top, -(hd + 0.04), hd + 0.04, HK.P.tint(trim_col, 0.90), skip_back=False)
            world_clear.add("column", cpoly, gh - 0.30, col_top)
            cols_placed += 1

            # Vertical street-facing "signs" placeholder cleanly offset outside column shaft below capital
            sy0 = gh + 2.20
            sy1 = min(cap_y0 - 0.04, sy0 + 2.05)
            if sy1 - sy0 >= 1.0 and col_w >= 0.54:
                sw = min(0.52, col_w - 0.10)
                shw = sw * 0.5
                sd0 = hd + 0.006
                sd1 = hd + 0.052
                spoly = Polygon([
                    c_xy - t_vec * shw + n * sd0,
                    c_xy + t_vec * shw + n * sd0,
                    c_xy + t_vec * shw + n * sd1,
                    c_xy - t_vec * shw + n * sd1,
                ])
                if world_clear.can_place(spoly, sy0, sy1, allow_tags=("column", "overhang")):
                    o3 = HK.v3(c_xy, 0.0)
                    with mb.within(col_id), mb.part("sign box", "rule", site.bid, side=side, artwork="signs", w=round(sw, 2), h=round(sy1 - sy0, 2)) as sb_id:
                        mb.add_box("V4Fascia", o3, t3, n3, UP, -shw, shw, sy0, sy1, sd0, sd1, rgb("#4b5258"), skip_back=True)
                    slots_out.append({
                        "building": site.bid,
                        "side": f"{site.bid}:{side}",
                        "kind": "signs",
                        "mount": "flat on the front",
                        "corner": o3 - t3 * (shw - 0.02) + UP * (sy0 + 0.02) + n3 * (sd1 + 0.012),
                        "right": t3,
                        "normal": n3,
                        "w": float(sw - 0.04),
                        "h": float(sy1 - sy0 - 0.04),
                        "pavement": float(gh),
                        "body": sb_id,
                    })
                    world_clear.add("sign box", spoly, sy0, sy1)
    return cols_placed


def _emit_2d_roof_crown(
    mb: K.Ledger,
    site: HK.LegalSite,
    roof_poly,
    roof_y: float,
    world_clear: HK.WorldClearance,
    add_stair_house: bool = True,
    add_water_tank: bool = True,
    add_solar: bool = True,
    add_terrace_garden: bool = False,
    higher_poly=None,
) -> None:
    """Articulated HK rooftop primitives (zero bare rectangle boxes!):

    - Parapet + slim coping cap (neighbor- and upper-tier-trimmed)
    - Staircase penthouse: cabin + overhanging RC eave slab + framed steel fire door + smoke vent louvres
    - Elevated sectional water tank: 4 plinth legs + ribbed vessel + overhanging lid + top hatch + riser pipe + ladder
    - Framed tilted solar array (via HK.emit_rooftop_solar_panels) when add_solar=True
    - Masonry planter curb trough with dark soil + organic K.hedge foliage clusters
    """
    c = site.palette.lin()
    rp = HK.safe_geom(roof_poly)
    if rp.is_empty or rp.area < 4.0:
        return
    parapet_h = 0.92
    inner = rp.buffer(-0.22, join_style=2)
    ring = HK.safe_diff(rp, inner) if rp.area >= 32.0 else Polygon()
    if ring.area > 0.4:
        if higher_poly is not None and not higher_poly.is_empty:
            ring = HK.safe_diff(ring, higher_poly.buffer(0.24, join_style=2))
        for _, obase, otop, opoly in site.neighbours:
            if otop >= roof_y - 0.1 and obase <= roof_y + parapet_h + 0.2:
                pad = 0.24 if otop > roof_y + 0.5 else 0.08
                ring = HK.safe_diff(ring, opoly.buffer(pad, join_style=2))
        if ring.area > 0.35:
            with mb.part("parapet", "rule", site.bid, h=parapet_h):
                for p in B.polys(ring):
                    for a, b, n, L in HK.wall_edges(p):
                        HK.F.quad_wall(mb, "V4Wall", a, b, roof_y, roof_y + parapet_h, n, c["wall"])
            with mb.part("coping", "rule", site.bid):
                for p in B.polys(ring):
                    HK.F.flat(mb, "V4Trim", p, roof_y + parapet_h + 0.08, HK.P.tint(c["trim"], 0.88), up=True)
                    for a, b, n, L in HK.wall_edges(p):
                        HK.F.quad_wall(mb, "V4Trim", a, b, roof_y + parapet_h, roof_y + parapet_h + 0.08, n, HK.P.tint(c["trim"], 0.88))

    usable = HK.safe_geom(rp.buffer(-0.95, join_style=2))
    if usable.is_empty or usable.area < 8.0:
        return
    main_poly = max(B.polys(usable), key=lambda g: g.area)
    if higher_poly is not None and not higher_poly.is_empty:
        main_poly = HK.safe_diff(main_poly, higher_poly.buffer(0.55))
    for _, _, otop, opoly in site.neighbours:
        if otop > roof_y + 0.5:
            main_poly = HK.safe_diff(main_poly, opoly.buffer(0.4))
    if main_poly.is_empty or main_poly.area < 6.0:
        return
    main_poly = max(B.polys(main_poly), key=lambda g: g.area)
    placed_polys: list[object] = []

    def try_pack(rect_poly) -> bool:
        if not main_poly.contains(rect_poly):
            return False
        if any(rect_poly.buffer(0.35).intersects(pp) for pp in placed_polys):
            return False
        placed_polys.append(rect_poly)
        return True

    cx, cz = main_poly.centroid.x, main_poly.centroid.y
    ex = np.array([1.0, 0.0, 0.0], dtype=np.float64)
    ez = np.array([0.0, 0.0, 1.0], dtype=np.float64)

    # 1. Articulated Staircase Penthouse (cabin + overhanging RC eave slab + framed roof door + smoke louvres)
    if add_stair_house and main_poly.area >= 24.0:
        hw = min(2.2, math.sqrt(main_poly.area) * 0.21)
        hd = min(1.8, math.sqrt(main_poly.area) * 0.17)
        sh_poly = shapely.box(cx - hw - 0.18, cz - hd - 0.18, cx + hw + 0.18, cz + hd + 0.18)
        if try_pack(sh_poly):
            cab_h = 2.48
            eave_top = cab_h + 0.18
            o_sh = np.array([cx, 0.0, cz], dtype=np.float64)
            with mb.part("roof house", "rule", site.bid, what="stair_penthouse", h=eave_top) as rh_id:
                mb.add_box("V4Wall", o_sh, ex, ez, UP, -hw, hw, roof_y, roof_y + cab_h, -hd, hd, HK.P.tint(c["wall"], 0.95), skip_back=False)
                # Overhanging concrete eave slab (+0.16 m relief on all 4 sides)
                mb.add_box("V4Trim", o_sh, ex, ez, UP, -(hw + 0.16), hw + 0.16, roof_y + cab_h, roof_y + eave_top, -(hd + 0.16), hd + 0.16, HK.P.tint(c["trim"], 0.88), skip_back=False)
                # Low roof curb lip
                mb.add_box("V4Trim", o_sh, ex, ez, UP, -(hw + 0.12), hw + 0.12, roof_y + eave_top, roof_y + eave_top + 0.08, -(hd + 0.12), hd + 0.12, HK.P.tint(c["roof"], 0.86), skip_back=False)
            # Framed steel fire access door on south face (offset +0.02..+0.055 m)
            dw = min(0.92, hw * 0.9)
            with mb.within(rh_id), mb.part("roof door", "rule", site.bid, w=round(dw, 2), h=2.02):
                mb.add_box("V4Frame", o_sh, ex, ez, UP, -dw * 0.5 - 0.05, dw * 0.5 + 0.05, roof_y + 0.02, roof_y + 2.08, hd + 0.015, hd + 0.048, K.DARK, skip_back=True)
                mb.add_box("V4Frame", o_sh, ex, ez, UP, -dw * 0.5, dw * 0.5, roof_y + 0.04, roof_y + 2.04, hd + 0.049, hd + 0.072, K.STEEL, skip_back=True)
                mb.add_box("V4Glass", o_sh, ex, ez, UP, -0.16, 0.16, roof_y + 1.38, roof_y + 1.72, hd + 0.073, hd + 0.082, rgb("#25333d"), skip_back=True)
            # Smoke ventilation louvre band on east wall
            if hd >= 1.1:
                with mb.within(rh_id), mb.part("louvre", "rule", site.bid, what="stair_smoke_vent"):
                    ly0, ly1 = roof_y + 1.62, roof_y + 2.16
                    mb.add_box("V4Frame", o_sh, ex, ez, UP, hw + 0.014, hw + 0.042, ly0, ly1, -0.62, 0.62, K.DARK, skip_back=True)
                    for k in range(4):
                        sy = ly0 + 0.08 + k * 0.12
                        mb.add_box("V4Trim", o_sh, ex, ez, UP, hw + 0.043, hw + 0.068, sy, sy + 0.036, -0.58, 0.58, rgb("#6b737b"), skip_back=True)

    # 2. Elevated Sectional HK Water Tank (4 plinth legs + ribbed vessel + lid + manhole hatch + riser pipe + ladder)
    if add_water_tank and main_poly.area >= 18.0:
        for ox, oz in ((2.8, -1.9), (-2.8, -1.9), (0.0, -2.7), (2.5, 2.0), (-2.5, 2.0)):
            tp = shapely.box(cx + ox - 1.05, cz + oz - 1.05, cx + ox + 1.05, cz + oz + 1.05)
            if not try_pack(tp):
                continue
            o_t = np.array([cx + ox, 0.0, cz + oz], dtype=np.float64)
            tw, td = 0.86, 0.86
            leg_h = 0.52
            body_y1 = leg_h + 1.20
            lid_y1 = body_y1 + 0.08
            tank_col = rgb("#c7cac4")
            rib_col = rgb("#9ea4a0")
            with mb.part("water tank", "rule", site.bid, what="elevated_sectional_tank", h=round(lid_y1 + 0.14, 2)):
                # 4 raised concrete plinth legs lifting tank off the roof slab
                for sx in (-1.0, 1.0):
                    for sz in (-1.0, 1.0):
                        lx = sx * (tw - 0.14)
                        lz = sz * (td - 0.14)
                        mb.add_box("V4Trim", o_t, ex, ez, UP, lx - 0.11, lx + 0.11, roof_y, roof_y + leg_h, lz - 0.11, lz + 0.11, rgb("#9c9f9a"), skip_back=False)
                # Tank vessel
                mb.add_box("V4Trim", o_t, ex, ez, UP, -tw, tw, roof_y + leg_h, roof_y + body_y1, -td, td, tank_col, skip_back=False)
                # 3 horizontal structural stiffening ribs (+0.022 m relief on all sides, non-overlapping)
                for ry in (roof_y + leg_h + 0.24, roof_y + leg_h + 0.60, roof_y + leg_h + 0.96):
                    mb.add_box("V4Trim", o_t, ex, ez, UP, -(tw + 0.024), tw + 0.024, ry, ry + 0.055, -(td + 0.024), td + 0.024, rib_col, skip_back=False)
                # Overhanging lid cap + top inspection manhole hatch
                mb.add_box("V4Trim", o_t, ex, ez, UP, -(tw + 0.05), tw + 0.05, roof_y + body_y1, roof_y + lid_y1, -(td + 0.05), td + 0.05, rgb("#aeb4b0"), skip_back=False)
                mb.add_box("V4Frame", o_t, ex, ez, UP, -0.28, 0.28, roof_y + lid_y1, roof_y + lid_y1 + 0.14, -0.28, 0.28, K.STEEL, skip_back=False)
                # Vertical riser pipe down to roof slab on -X side
                mb.add_box("V4Frame", o_t, ex, ez, UP, -(tw + 0.095), -(tw + 0.035), roof_y, roof_y + leg_h + 0.92, -0.24, -0.18, K.STEEL, skip_back=False)
                # Side maintenance ladder stiles & rungs on +X face
                for lz in (-0.20, 0.20):
                    mb.add_box("V4Frame", o_t, ex, ez, UP, tw + 0.04, tw + 0.075, roof_y, roof_y + lid_y1 + 0.18, lz - 0.018, lz + 0.018, K.STEEL, skip_back=False)
                for rung_y in (0.32, 0.68, 1.04, 1.40, 1.72):
                    mb.add_box("V4Frame", o_t, ex, ez, UP, tw + 0.045, tw + 0.07, roof_y + rung_y, roof_y + rung_y + 0.028, -0.18, 0.18, K.STEEL, skip_back=False)
            break

    # 3. Framed tilted photovoltaic solar array (only when enabled)
    if add_solar and main_poly.area >= 22.0:
        HK.emit_rooftop_solar_panels(mb, site, main_poly, roof_y, try_pack)

    # 4. Masonry planter curb trough + organic K.hedge foliage clusters
    if add_terrace_garden and main_poly.area >= 30.0:
        ring_coords = list(main_poly.exterior.coords)
        if len(ring_coords) >= 2:
            a2 = np.array(ring_coords[0][:2], float)
            b2 = np.array(ring_coords[1][:2], float)
            L = float(np.hypot(*(b2 - a2)))
            if L >= 3.2:
                d2 = (b2 - a2) / L
                n2 = np.array([d2[1], -d2[0]])
                if main_poly.contains(Point((a2 + b2) * 0.5 + n2 * 0.2)):
                    n2 = -n2
                span = min(L - 0.8, 5.2)
                o_p = HK.v3(a2 + d2 * 0.4, 0.0)
                u_p = np.array([d2[0], 0.0, d2[1]], dtype=np.float64)
                n_p = np.array([n2[0], 0.0, n2[1]], dtype=np.float64)
                p_strip = Polygon([
                    a2 + d2 * 0.4 - n2 * 0.42,
                    a2 + d2 * (0.4 + span) - n2 * 0.42,
                    a2 + d2 * (0.4 + span) + n2 * 0.42,
                    a2 + d2 * 0.4 + n2 * 0.42,
                ])
                if higher_poly is not None and not higher_poly.is_empty and higher_poly.buffer(0.35).intersects(p_strip):
                    return
                with mb.part("planting", "rule", site.bid, what="planter_bed"):
                    mb.add_box("V4Trim", o_p, u_p, n_p, UP, 0.0, span, roof_y, roof_y + 0.34, -0.32, 0.32, rgb("#b8b2a6"), skip_back=False)
                    mb.add_box("V4Ground", o_p, u_p, n_p, UP, 0.06, span - 0.06, roof_y + 0.34, roof_y + 0.36, -0.26, 0.26, rgb("#4f4337"), skip_back=False)
                pts = [HK.v3(a2 + d2 * u, roof_y + 0.36) for u in np.linspace(0.65, 0.4 + span - 0.25, max(3, int(span / 0.65) + 1))]
                rnd = np.random.default_rng(int(HK.seeded(f"tg:{site.bid}:{roof_y:.1f}") * 1e6))
                with mb.part("planting", "rule", site.bid):
                    K.hedge(mb, pts, n_p, 0.64, 0.30, rnd, wall=False)


def _emit_styled_wall(
    wf: HK.WallFrame,
    cfg: BuildingStyleConfig,
    is_street: bool,
    is_podium: bool,
    has_refuge: bool,
    want_title: bool,
    under_overhang: bool = False,
) -> bool:
    site = wf.site
    y0, y1 = wf.y0, wf.y1
    street_info = {"street_top": y0, "canopy_top": None}
    is_modern_pod = bool(is_podium and float(site.omega_ground.area) >= 350.0 and cfg.unit_style in ("balcony", "curtain_wall"))

    if is_street:
        street_top = min(y1, max(y0 + 4.0, site.gmax + (5.8 if is_modern_pod else 4.2)))
        if under_overhang:
            # Ground wall sheltered underneath an overhanging 騎樓 Tier 1: suppress protruding canopies & awnings
            street_info = _emit_sheltered_street_storey(
                wf,
                foot_y=y0,
                top_y=street_top,
                is_commercial=cfg.street_commercial,
                bay_width=max(3.2, cfg.bay_width_m),
                narrow_stair_door=cfg.narrow_stair_door,
            )
        else:
            has_canopy = cfg.shop_canopy_mode in ("canopy", "mixed")
            if cfg.shop_canopy_mode == "none":
                has_canopy = False
            street_info = HK.emit_street_storey(
                wf,
                foot_y=y0,
                top_y=street_top,
                is_commercial=cfg.street_commercial,
                bay_width=max(3.2, cfg.bay_width_m),
                has_canopy=has_canopy,
                add_arcade=False,
                is_modern_podium=is_modern_pod,
            )
        y_upper0 = street_top
    else:
        y_upper0 = y0

    if y1 - y_upper0 < 2.2:
        if y1 > y_upper0 + 0.05:
            with wf.mb.part("wall", "rule", site.bid, side=wf.side):
                wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return False

    if wf.role == "party_wall" or wf.L < 2.20:
        with wf.mb.part("wall", "rule", site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return False

    fh = cfg.floor_height
    n_floors = max(1, int(round((y1 - y_upper0) / fh)))
    actual_fh = (y1 - y_upper0) / n_floors
    if actual_fh < 2.50:
        n_floors = max(1, int((y1 - y_upper0) // 2.65))
        actual_fh = (y1 - y_upper0) / n_floors

    # Refuge floor at mid-height on tall towers > 60 m
    refuge_idx = (n_floors // 2) if (has_refuge and n_floors >= 10) else -1
    segments = []
    if refuge_idx >= 0:
        ry0 = y_upper0 + refuge_idx * actual_fh
        ry1 = ry0 + actual_fh
        segments.append((y_upper0, ry0, range(0, refuge_idx)))
        rwf = HK.WallFrame(
            mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L, y0=ry0, y1=ry1,
            side=wf.side, role=wf.role, tier_polys=wf.tier_polys, world_clear=wf.world_clear,
            is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
        )
        HK.emit_refuge_storey(rwf)
        segments.append((ry1, y1, range(refuge_idx + 1, n_floors)))
    else:
        segments.append((y_upper0, y1, range(0, n_floors)))

    ustyle = "curtain_wall" if (is_podium and wf.role in ("street_front", "corner_return")) else cfg.unit_style
    is_front = wf.role in ("street_front", "corner_return")
    title_ok = False

    for seg_idx, (seg_y0, seg_y1, floor_rng) in enumerate(segments):
        if seg_y1 - seg_y0 < 0.5:
            continue
        swf = HK.WallFrame(
            mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L, y0=seg_y0, y1=seg_y1,
            side=wf.side, role=wf.role, tier_polys=wf.tier_polys, world_clear=wf.world_clear,
            is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
        )
        usable = swf.L - 0.56
        n_bays = max(1, int(round(usable / cfg.bay_width_m)))
        bw = usable / n_bays
        openings = []
        bay_win_reqs = []
        floor_ys = []

        for f in floor_rng:
            fy0 = y_upper0 + f * actual_fh
            fy1 = fy0 + actual_fh
            floor_ys.append(fy0)
            for i in range(n_bays):
                bu0 = 0.28 + i * bw
                bu1 = bu0 + bw
                if ustyle == "balcony" and is_front and (i % 2 == 0) and bw >= 2.6:
                    bop = HK.emit_balcony_bay(swf, bu0 + 0.22, bu1 - 0.22, fy0, fy1, metal_rail=True, allow_condenser=(cfg.ac_mode != "none"))
                    if bop and swf.opening_is_clear(bop["u0"], bop["u1"], bop["y0"], bop["y1"]):
                        openings.append({**bop, "tok": "balcony"})
                        continue
                if ustyle == "bay_window" and is_front and bw >= 2.4:
                    wy0, wy1 = fy0 + 0.55, fy0 + min(actual_fh - 0.38, 2.28)
                    bw0, bw1 = bu0 + 0.28, bu1 - 0.28
                    if swf.opening_is_clear(bw0, bw1, wy0, wy1):
                        if (not (swf.is_concave_left and bw0 < 1.3)) and (not (swf.is_concave_right and bw1 > swf.L - 1.3)) and swf.clear_front_distance(bw0, bw1, wy0, wy1, 1.4) >= 1.3:
                            bay_win_reqs.append((bw0, bw1, wy0, wy1))
                            continue
                if ustyle == "curtain_wall":
                    wy0, wy1 = fy0 + 0.40, fy0 + min(actual_fh - 0.32, 2.42)
                    cu0, cu1 = bu0 + 0.14, bu1 - 0.14
                    if swf.opening_is_clear(cu0, cu1, wy0, wy1):
                        openings.append({"u0": cu0, "u1": cu1, "y0": wy0, "y1": wy1, "kind": "curtain wall", "panes": max(2, round((cu1 - cu0) / 1.15)), "transom": 0.72, "tok": "curtain"})
                elif ustyle == "casement_strip":
                    wy0, wy1 = fy0 + 0.96, fy0 + min(actual_fh - 0.42, 2.26)
                    wu0, wu1 = bu0 + 0.20, bu1 - 0.20
                    if swf.opening_is_clear(wu0, wu1, wy0, wy1):
                        openings.append({"u0": wu0, "u1": wu1, "y0": wy0, "y1": wy1, "kind": "window", "panes": max(2, round((wu1 - wu0) / 0.85)), "transom": 0.70, "tok": "strip"})
                else:  # punched
                    wy0, wy1 = fy0 + 0.96, fy0 + min(actual_fh - 0.42, 2.24)
                    wu0, wu1 = bu0 + 0.38, bu1 - 0.38
                    if swf.opening_is_clear(wu0, wu1, wy0, wy1):
                        openings.append({"u0": wu0, "u1": wu1, "y0": wy0, "y1": wy1, "kind": "window", "panes": max(1, round((wu1 - wu0) / 0.85)), "transom": 0.68, "tok": "punched"})

        created = HK.emit_wall_with_openings(swf, openings, wall_kind="wall", reveal_depth=0.14)
        for op, oid in created:
            swf.alloc.reserve(op["u0"] - 0.04, op["u1"] + 0.04, op["y0"] - 0.04, op["y1"] + 0.04, -0.78 if op.get("balcony") else -0.20, 0.06, "opening", owner_part=oid)

        for bw0, bw1, wy0, wy1 in bay_win_reqs:
            HK.emit_bay_window_opening(swf, bw0, bw1, wy0, wy1, depth=0.46)

        if seg_idx == 0 and want_title:
            ct = street_info.get("canopy_top")
            title_ok = HK.emit_building_title(swf, y_hint=max(swf.y0 + 0.14, (ct + 0.16) if ct else swf.y0 + 0.14))

        for op, oid in created:
            u0, u1, wy0, wy1 = op["u0"], op["u1"], op["y0"], op["y1"]
            if op.get("balcony"):
                HK.finish_balcony_geometry(swf, oid, op)
                continue
            if op["kind"] == "window":
                HK.emit_sill(swf, oid, u0, u1, wy0, depth=0.08)
            got_hood = HK.emit_hood(swf, oid, u0, u1, wy1, depth=0.26) if (cfg.hoods and op["kind"] == "window") else False
            if cfg.spandrels and (wy0 - seg_y0) > 0.55 and op.get("tok") in ("strip", "curtain"):
                HK.emit_spandrel(swf, oid, u0, u1, wy0 - 0.42, wy0 - 0.11)
            if op.get("tok") != "curtain":
                HK.dress_window_owner_items(
                    swf, oid, op,
                    allow_awning=(not got_hood and is_front and cfg.rain_shelter_rate > 0),
                    allow_rack=(is_front and cfg.flower_rack_rate > 0),
                    allow_washing=(is_front and cfg.washing_rate > 0),
                    has_hood=got_hood,
                )

        if cfg.drain_pipes and swf.L >= 5.0 and (seg_y1 - seg_y0) >= 6.0:
            for cand in (0.38, swf.L - 0.38):
                if HK.emit_drain_pipe(swf, cand, seg_y0 + 0.15, seg_y1 - 0.15, floor_ys):
                    break

        if seg_idx == 0 and cfg.hanging_signs and cfg.street_commercial and is_front:
            HK.emit_hanging_sign(swf, street_top=street_info["street_top"], canopy_top=street_info.get("canopy_top"))
        if seg_idx == 0:
            HK.emit_billboard_ad(swf)
        wf.slots.extend(swf.slots)

    return title_ok


def build_building_from_2d(
    bid: str,
    raw_fp_2d,
    gf,
    street_poly,
    footway_poly,
    neighbours_2d: list[tuple[str, float, float, object]],
    cfg: BuildingStyleConfig,
    mb: K.Ledger | None = None,
    world_clear: HK.WorldClearance | None = None,
    slots_out: list[dict] | None = None,
    carriageway_poly=None,
    lane_poly=None,
    base_y_override: float | None = None,
    is_elevated_tower: bool = False,
    has_child_tower: bool = False,
    child_fps: list | None = None,
    ov_info_override: dict | None = None,
) -> tuple[K.Ledger, HK.LegalSite, list[dict], dict]:
    """Build one always-correct HK building purely from 2D map polygons + BuildingStyleConfig."""
    cfg = cfg.sanitized()
    if mb is None:
        mb = K.Ledger(HK.F.MATS)
    if world_clear is None:
        world_clear = HK.WorldClearance(gap=0.06)
    if slots_out is None:
        slots_out = []

    fp = HK.safe_geom(raw_fp_2d)
    if carriageway_poly is None:
        carriageway_poly = HK.safe_geom(GF._street(fp.buffer(8.0), (1,)))
    if lane_poly is None:
        lane_poly = HK.safe_geom(GF._street(fp.buffer(8.0), (6,)))

    if ov_info_override is not None:
        ov_info = ov_info_override
    elif is_elevated_tower:
        ov_info = {
            "ground_poly": fp, "upper_poly": fp, "overhang_polys": [],
            "ov_area": 0.0, "avg_depth": 0.0, "max_reach": 0.0, "rim_edges": [], "resolved_mode": "flush",
        }
    else:
        ov_info = analyze_2d_footprint_overhang(
            raw_fp=fp,
            footway_poly=footway_poly,
            carriageway_poly=carriageway_poly,
            lane_poly=lane_poly,
            gf=gf,
            qilou_mode=cfg.qilou_mode,
            col_threshold_m=cfg.qilou_col_threshold_m,
            fallback_depth_m=cfg.qilou_depth_m,
            neighbours=neighbours_2d,
        )

    gmin, _, gmax = HK.sample_ground_grid(gf, fp, 0.0)
    est_top = (base_y_override + cfg.floors * cfg.floor_height) if (is_elevated_tower and base_y_override is not None) else (gmax + 4.2 + max(1, cfg.floors - 1) * cfg.floor_height)
    dom_map = {"casement_strip": "strip", "punched": "punched", "balcony": "balcony", "bay_window": "bay", "curtain_wall": "curtain"}
    fin_name = "small_tile" if cfg.wall_material == "small_tile" else ("stone_panel" if cfg.wall_material == "stone_panel" else "plain")

    site = HK.build_legal_site(
        bid=bid, raw_fp=fp, base=(base_y_override if is_elevated_tower and base_y_override is not None else gmin), top=est_top, gf=gf,
        neighbours=neighbours_2d, street_poly=street_poly, footway_poly=footway_poly,
        dominant=dom_map[cfg.unit_style], fh=cfg.floor_height,
        wall_hint=cfg.wall_color, finish_name=fin_name,
    )
    # Apply user-tuned daylight palette & owner rates directly
    site.palette = HK.Palette(
        wall=HK.clamp_wall_hex(cfg.wall_color, site.palette.wall),
        trim=HK.clamp_wall_hex(cfg.trim_color, site.palette.trim),
        accent=cfg.accent_color,
        ground=HK.clamp_wall_hex(HK.shade_hex(cfg.wall_color, 0.84), site.palette.ground),
        glass=cfg.glass_color,
        roof="#9a9992",
        frame="#383d42" if cfg.unit_style == "curtain_wall" else "#d0d2cf",
        awning=cfg.awning_color,
        fascia=cfg.fascia_color,
        finish=B.MATERIALS.get(fin_name, 0),
    )
    if cfg.ac_mode == "none":
        site.ac_pref = "condenser"
        ac_rate = 0.0
    elif cfg.ac_mode == "window_ac":
        site.ac_pref = "window_ac"
        ac_rate = cfg.ac_density
    elif cfg.ac_mode == "mixed":
        site.ac_pref = "window_ac" if HK.seeded(f"m2dac:{bid}") < 0.25 else "condenser"
        ac_rate = cfg.ac_density
    else:
        site.ac_pref = "condenser"
        ac_rate = cfg.ac_density
    site.owner_rates = {
        "ac": ac_rate,
        "awning": cfg.rain_shelter_rate,
        "rack": cfg.flower_rack_rate,
        "washing": cfg.washing_rate,
        "open": 0.12,
    }
    mb.rulers[bid] = (site.right, site.zero)

    tiers, has_qilou = _make_tiers_from_2d(
        site, cfg, ov_info,
        base_y_override=base_y_override,
        is_elevated_tower=is_elevated_tower,
        has_child_tower=has_child_tower,
    )
    if is_elevated_tower:
        mb.floors[bid] = [(tiers[-1][1] - 0.1, 1e9, "roof")]
    else:
        mb.floors[bid] = [(-1e9, min(tiers[0][1], site.gmax + 4.2), "street"), (tiers[-1][1] - 0.1, 1e9, "roof")]
    title_done = False
    upper_poly = ov_info["upper_poly"]

    for idx, (ty0, ty1, tpoly) in enumerate(tiers):
        lower = tiers[idx - 1][2] if idx > 0 else None
        upper = tiers[idx + 1][2] if idx + 1 < len(tiers) else None
        HK.emit_tier_envelope_flats(mb, site, tpoly, ty0, ty1, (idx == 0 and not is_elevated_tower), idx == len(tiers) - 1, lower, upper)
        edges = HK.wall_edges(tpoly)
        is_podium = (len(tiers) >= 2 and idx == (1 if has_qilou else 0) and ty1 - ty0 >= 6.0 and idx < len(tiers) - 1)
        is_top_tier = (idx == len(tiers) - 1)
        roles = [HK.detect_wall_role(site, a, b, n, L, ty0, ty1) for a, b, n, L in edges]
        primary_ei = max((i for i, r in enumerate(roles) if r == "street_front" and edges[i][3] >= 4.0), key=lambda i: edges[i][3], default=-1)
        for ei, (a, b, n, L) in enumerate(edges):
            side = HK.side_name(n, site.bearing)
            cl, cr = HK.is_concave_corner(edges, ei)
            wf = HK.WallFrame(
                mb=mb, site=site, a=a, b=b, n=n, L=L, y0=ty0, y1=ty1,
                side=side, role=roles[ei], tier_polys=tiers, world_clear=world_clear,
                is_concave_left=cl, is_concave_right=cr,
            )
            mb.side = side
            mid = (a + b) * 0.5
            under_ov = bool(idx == 0 and has_qilou and upper_poly.buffer(-0.15).contains(Point(mid + n * 0.45)))
            want_t = (not is_elevated_tower and not title_done and idx <= 1 and ei == primary_ei)
            if _emit_styled_wall(
                wf, cfg,
                is_street=(idx == 0 and not is_elevated_tower),
                is_podium=is_podium,
                has_refuge=(is_top_tier and (tiers[-1][1] - site.gmax) > 60.0),
                want_title=want_t,
                under_overhang=under_ov,
            ):
                title_done = True
            slots_out.extend(wf.slots)
        mb.side = None

    qilou_cols = 0
    if has_qilou and not is_elevated_tower:
        qilou_cols = _emit_2d_qilou_structure(mb, site, tiers, ov_info, cfg, carriageway_poly, world_clear, slots_out)

    top_y, top_poly = tiers[-1][1], tiers[-1][2]
    child_union = HK.safe_union(child_fps) if child_fps else None
    _emit_2d_roof_crown(
        mb, site, top_poly, top_y, world_clear,
        add_stair_house=(cfg.floors >= 3 and not has_child_tower),
        add_water_tank=(cfg.floors >= 3 and not has_child_tower),
        add_solar=(cfg.solar_panels and not has_child_tower),
        add_terrace_garden=(cfg.terrace_garden and len(tiers) == 1),
        higher_poly=child_union,
    )
    if len(tiers) >= 2 and cfg.terrace_garden:
        terrace = HK.safe_diff(tiers[-2][2], tiers[-1][2])
        if terrace.area > 20.0:
            hp_t = HK.safe_union([tiers[-1][2], child_union]) if child_union is not None else tiers[-1][2]
            _emit_2d_roof_crown(
                mb, site, terrace, tiers[-2][1], world_clear,
                add_stair_house=False, add_water_tank=False, add_solar=False, add_terrace_garden=True,
                higher_poly=hp_t,
            )
    return mb, site, slots_out, {
        "tiers": len(tiers),
        "has_qilou": has_qilou,
        "overhang_mode": ov_info["resolved_mode"],
        "ov_area_m2": ov_info["ov_area"],
        "ov_avg_depth_m": ov_info["avg_depth"],
        "ov_max_reach_m": ov_info["max_reach"],
        "qilou_cols": qilou_cols,
        "is_elevated_tower": is_elevated_tower,
        "has_child_tower": has_child_tower,
        "tier_widths_m": [round(poly_inscribed_diam(tp)[2], 2) for _, _, tp in tiers],
        "top_y": round(float(top_y), 2),
    }


def verify_built_building(mb: K.Ledger, site: HK.LegalSite, tmp_dir: Path, name: str) -> dict:
    """Validate built 2D-map building via unmodified check_parts.py + geometry invariants."""
    V_list, C_list, O_list, M_names = [], [], [], []
    for mat_name, p in mb.prims.items():
        if p["idx"]:
            idx = np.array(p["idx"]).reshape(-1, 3)
            V_list.append(np.array(p["pos"], float)[idx])
            C_list.append(np.array(p["col"], float)[idx][..., :3])
            O_list.append(np.array(mb.own[mat_name], dtype=np.int32))
            M_names.extend([mat_name] * len(idx))
    V = np.concatenate(V_list)
    C = np.concatenate(C_list)
    O = np.concatenate(O_list)
    parts = [dict(p) | {"id": i} for i, p in enumerate(mb.parts)]
    invalid_kinds = [p["kind"] for p in parts if p["kind"] not in K.KINDS]

    (tmp_dir / f"{name}_parts.json").write_text(json.dumps({"block": name, "parts": parts}))
    np.savez(tmp_dir / f"{name}_view.npz", V=V.astype(np.float32), C=C.astype(np.float32), O=O.astype(np.int32))
    CP.where.clear()
    _, crossing, doubled = CP.check(name, tmp_dir)
    dbl_m2 = float(sum(doubled.values()))

    min_y = float(V[:, :, 1].min())
    hanging = min_y > site.gmin + 0.05
    wall_mask = np.array([m == "V4Wall" for m in M_names], dtype=bool)
    med_lum = 0.62
    if wall_mask.any():
        lin = C[wall_mask].mean(1)
        srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(np.clip(lin, 0, 1), 1 / 2.4) - 0.055)
        lum = 0.2126 * srgb[:, 0] + 0.7152 * srgb[:, 1] + 0.0722 * srgb[:, 2]
        med_lum = float(np.median(lum))

    kinds = Counter(p["kind"] for p in parts)
    ok = (len(invalid_kinds) == 0 and len(crossing) == 0 and dbl_m2 <= 0.05 and (not hanging) and 0.35 <= med_lum <= 0.88)
    return {
        "ok": ok,
        "tris": int(len(V)),
        "parts": len(parts),
        "crossing": len(crossing),
        "doubled_m2": round(dbl_m2, 3),
        "hanging": bool(hanging),
        "wall_lum": round(med_lum, 3),
        "invalid_kinds": len(invalid_kinds),
        "condenser": int(kinds.get("condenser", 0)),
        "window_ac": int(kinds.get("air conditioner", 0)),
        "shopfronts": int(kinds.get("shop pier", 0)) + 1 if kinds.get("sign box") else 0,
        "solar_panels": int(kinds.get("solar panel", 0)),
        "crossing_pairs": [tuple(sorted((parts[i]["kind"], parts[j]["kind"]))) for i, j, _ in crossing[:5]],
    }


def run_showcase(block: str = "block_-7_-2", out_json: Path | None = None) -> list[dict]:
    """Build and verify 6 diverse real block_-7_-2 2D plots with 6 HK presets (ZERO 3D survey meshes)."""
    man = B.placements.manifest(block)
    gf = GroundFacts()
    rows = {r["id"]: r for r in man["buildings"]}
    all_fps = [shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]]
    all_u = HK.safe_union(all_fps)
    street_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (1, 2, 6)))
    carriageway_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (1,)))
    footway_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (2,)))
    lane_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (6,)))
    nbrs_all = [(r["id"], float(r["ground"]), float(r["ground"] + r["height"]), HK.safe_geom(shape(r["footprint_geometry"]))) for r in man["buildings"]]

    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for bid, preset, label in SHOWCASE_PLOTS:
            r = rows[bid]
            fp = shape(r["footprint_geometry"]).buffer(0)
            cfg = load_style_config(preset)
            # Match plot storey count naturally to real block heights while showcasing preset style
            if preset in ("tong_lau_classic", "qilou_arcade", "stylish_pastel_walkup"):
                cfg.floors = max(5, min(10, int(round(r["height"] / cfg.floor_height))))
            elif preset == "stepped_composite":
                cfg.floors = max(6, min(12, int(round(r["height"] / cfg.floor_height))))
            elif preset == "modern_podium_tower":
                cfg.floors = max(10, min(16, int(round(r["height"] / cfg.floor_height))))
            elif preset == "curtain_commercial":
                cfg.floors = max(16, min(32, int(round(r["height"] / cfg.floor_height))))
            t0 = time.time()
            nbrs = [n for n in nbrs_all if n[0] != bid]
            mb, site, slots, meta = build_building_from_2d(
                bid, fp, gf, street_poly, footway_poly, nbrs, cfg,
                carriageway_poly=carriageway_poly, lane_poly=lane_poly,
            )
            chk = verify_built_building(mb, site, tmp, bid)
            dt = round(time.time() - t0, 2)
            slot_kinds = Counter(s["kind"] for s in slots)
            rec = {
                "building": bid,
                "label": label,
                "preset": preset,
                "preset_label": STYLE_PRESETS[preset]["label"],
                "area_m2": round(float(fp.area), 1),
                "slope_m": round(float(site.gmax - site.gmin), 2),
                "floors": cfg.floors,
                "slots": len(slots),
                "slot_kinds": dict(slot_kinds),
                "has_qilou": meta["has_qilou"],
                "overhang_mode": meta["overhang_mode"],
                "ov_area_m2": meta["ov_area_m2"],
                "ov_avg_depth_m": meta["ov_avg_depth_m"],
                "ov_max_reach_m": meta["ov_max_reach_m"],
                "qilou_cols": meta["qilou_cols"],
                "seconds": dt,
                **chk,
            }
            results.append(rec)
            status = "PASS" if rec["ok"] else "FAIL"
            print(
                f"  [{status}] {bid} ({preset:21s} | {rec['overhang_mode']:10s} ov={rec['ov_area_m2']:5.1f}m2 r={rec['ov_max_reach_m']:.2f}m cols={rec['qilou_cols']}): "
                f"tris={rec['tris']:,} parts={rec['parts']:,} slots={rec['slots']} "
                f"cross={rec['crossing']} dbl={rec['doubled_m2']:.3f} hang={rec['hanging']} "
                f"lum={rec['wall_lum']:.3f} AC={rec['condenser']}/{rec['window_ac']} ({dt}s)"
            )
            if not rec["ok"]:
                print(f"     FAIL DETAILS: {rec}")

    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps({"block": block, "results": results}, indent=1))
        print(f"Wrote {out_json}")
    return results


def run_block_verification(block: str = "block_-7_-2", out_json: Path | None = None) -> dict:
    """Build ALL buildings in a block together in one shared Ledger & verify zero same-floor intersections, feasible thickness, and kerb-only columns."""
    man = B.placements.manifest(block)
    gf = GroundFacts()
    not_bldgs = set(json.loads((ROOT / "tools/source/city/not_buildings.json").read_text())["models"])
    rows = [r for r in man["buildings"] if r["id"] not in not_bldgs]
    all_fps = [HK.safe_geom(shape(r["footprint_geometry"]).buffer(0)) for r in rows]
    all_u = HK.safe_union(all_fps)
    street_poly = HK.safe_geom(GF._street(all_u.buffer(8.0), (1, 2, 6)))
    carriageway_poly = HK.safe_geom(GF._street(all_u.buffer(8.0), (1,)))
    footway_poly = HK.safe_geom(GF._street(all_u.buffer(8.0), (2,)))
    lane_poly = HK.safe_geom(GF._street(all_u.buffer(8.0), (6,)))

    layout, summary = resolve_block_2d_layout(rows, gf, carriageway_poly, footway_poly, lane_poly)
    print(f"=== Block Layout ({block}) ===")
    print(f"  Buildings: {summary['total_buildings']} | Stacked podium+tower pairs: {len(summary['stacked_pairs'])} | Clipped overlaps: {summary['clipped_overlaps']}")
    for pid, tid, frac in summary["stacked_pairs"]:
        print(f"    STACKED: {tid} on top of {pid} (containment={frac:.2f})")
    print(f"  Auto pillared (kerb-only >= 3.0m): {summary['auto_pillared']}")
    print(f"  Auto cantilever: {len(summary['auto_cantilever'])} | Auto flush: {len(summary['auto_flush'])}")

    # Check same-floor 2D overlap across ALL resolved ground & upper tiers
    built_metas = []
    mb = K.Ledger(HK.F.MATS)
    world_clear = HK.WorldClearance(gap=0.06)
    slots_all = []
    thin_setback_towers = []
    max_2d_overlap = 0.0
    ov_2d_pairs = []
    bids = sorted(layout.keys())
    # Verify 2D same-floor overlap between resolved footprints
    for i in range(len(bids)):
        a = layout[bids[i]]
        ya0 = a["base_y_override"] if a["is_elevated_tower"] else a["foot"]
        ya1 = a["est_top"]
        for j in range(i + 1, len(bids)):
            b = layout[bids[j]]
            yb0 = b["base_y_override"] if b["is_elevated_tower"] else b["foot"]
            yb1 = b["est_top"]
            if min(ya1, yb1) - max(ya0, yb0) <= 0.2:
                continue
            ov_u = float(a["upper_poly"].intersection(b["upper_poly"]).area)
            if ov_u > max_2d_overlap:
                max_2d_overlap = ov_u
            if ov_u > 0.05:
                ov_2d_pairs.append((a["id"], b["id"], round(ov_u, 2)))

    t0 = time.time()
    for bid in bids:
        it = layout[bid]
        _, site, slots, meta = build_building_from_2d(
            bid, it["fp_clipped"], gf, street_poly, footway_poly, it["neighbours_resolved"], it["cfg"],
            mb=mb, world_clear=world_clear, slots_out=slots_all,
            carriageway_poly=carriageway_poly, lane_poly=lane_poly,
            base_y_override=it["base_y_override"],
            is_elevated_tower=it["is_elevated_tower"],
            has_child_tower=it["has_child_tower"],
            child_fps=it["child_fps"],
            ov_info_override=it["ov_info"],
        )
        built_metas.append((bid, meta))
        if len(meta["tier_widths_m"]) >= 2 and meta["tier_widths_m"][-1] < MIN_TOWER_WIDTH_M - 0.15:
            # Exclude 2-tier qilou where tier 1 is the full upper body on a naturally narrow 4.2-4.5 m tong lau plot
            if not (meta["has_qilou"] and len(meta["tier_widths_m"]) == 2):
                thin_setback_towers.append((bid, meta["tier_widths_m"]))

    # Run unmodified check_parts.py across ALL 34 buildings together!
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        V_list, C_list, O_list = [], [], []
        for mat_name, p in mb.prims.items():
            if p["idx"]:
                idx = np.array(p["idx"]).reshape(-1, 3)
                V_list.append(np.array(p["pos"], float)[idx])
                C_list.append(np.array(p["col"], float)[idx][..., :3])
                O_list.append(np.array(mb.own[mat_name], dtype=np.int32))
        V = np.concatenate(V_list)
        C = np.concatenate(C_list)
        O = np.concatenate(O_list)
        parts = [dict(p) | {"id": i} for i, p in enumerate(mb.parts)]
        (tmp / f"{block}_parts.json").write_text(json.dumps({"block": block, "parts": parts}))
        np.savez(tmp / f"{block}_view.npz", V=V.astype(np.float32), C=C.astype(np.float32), O=O.astype(np.int32))
        CP.where.clear()
        _, crossing, doubled = CP.check(block, tmp)
        dbl_m2 = float(sum(doubled.values()))
        cross_details = [
            (parts[i]["building"], parts[i]["kind"], parts[j]["building"], parts[j]["kind"])
            for i, j, _ in crossing[:12]
        ]

    # Audit every placed column (confirm kerb-line placement & >= 2 columns per building!)
    mid_ped_cols = 0
    single_col_buildings = [bid for bid, m in built_metas if m["qilou_cols"] == 1]
    total_cols = sum(m["qilou_cols"] for _, m in built_metas)
    for bid in summary["auto_pillared"]:
        it = layout[bid]
        for re in it["ov_info"]["rim_edges"]:
            if re["reach"] >= it["cfg"].qilou_col_threshold_m and not re.get("at_kerb", False):
                mid_ped_cols += 1
    dt = round(time.time() - t0, 2)
    print(f"=== Full-Block 3D Check ({dt}s) ===")
    print(f"  Tris: {len(V):,} | Parts: {len(parts):,} | Slots: {len(slots_all)}")
    print(f"  Max same-floor 2D overlap: {max_2d_overlap:.3f} m2 ({len(ov_2d_pairs)} pairs >0.05m2)")
    if ov_2d_pairs:
        print(f"    2D OVERLAPS: {ov_2d_pairs[:8]}")
    print(f"  Full-block check_parts crossings: {len(crossing)} | doubled_m2: {dbl_m2:.3f}")
    if cross_details:
        print(f"    CROSSING SAMPLE: {cross_details}")
    print(f"  Thin setback towers (<{MIN_TOWER_WIDTH_M}m): {len(thin_setback_towers)} {thin_setback_towers}")
    print(f"  Auto 騎樓 columns placed: {total_cols} (mid-pedestrian violations: {mid_ped_cols}, single-col violations: {len(single_col_buildings)} {single_col_buildings})")
    report = {
        "block": block,
        **summary,
        "tris": int(len(V)),
        "parts": len(parts),
        "slots": len(slots_all),
        "max_2d_overlap_m2": round(max_2d_overlap, 3),
        "crossing": len(crossing),
        "doubled_m2": round(dbl_m2, 3),
        "thin_setback_towers": thin_setback_towers,
        "total_auto_cols": total_cols,
        "mid_ped_cols": mid_ped_cols,
        "single_col_buildings": single_col_buildings,
        "crossing_sample": cross_details,
    }
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=1))
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--block", default="block_-7_-2")
    ap.add_argument("--building", default=None)
    ap.add_argument("--footprint-json", type=Path, default=None, help="Optional GeoJSON polygon in world XZ coords")
    ap.add_argument("--preset", default="tong_lau_classic", choices=list(STYLE_PRESETS))
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--showcase", action="store_true")
    ap.add_argument("--showcase-out", type=Path, default=ROOT / "captures/parametric_compare/studio/showcase_metrics.json")
    ap.add_argument("--verify-block", default=None, help="Build & verify all buildings in a block together")
    ap.add_argument("--verify-out", type=Path, default=ROOT / "captures/parametric_compare/studio/block_verify.json")
    a = ap.parse_args()

    if a.verify_block:
        rep = run_block_verification(a.verify_block, a.verify_out)
        ok = (
            rep["max_2d_overlap_m2"] <= 0.05
            and rep["crossing"] == 0
            and len(rep["thin_setback_towers"]) == 0
            and rep["mid_ped_cols"] == 0
            and len(rep["single_col_buildings"]) == 0
        )
        return 0 if ok else 1

    if a.showcase:
        res = run_showcase(a.block, a.showcase_out)
        return 0 if all(r["ok"] for r in res) else 1

    man = B.placements.manifest(a.block)
    gf = GroundFacts()
    all_fps = [shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]]
    all_u = HK.safe_union(all_fps)
    street_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (1, 2, 6)))
    carriageway_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (1,)))
    footway_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (2,)))
    lane_poly = HK.safe_geom(GF._street(all_u.buffer(6.0), (6,)))
    nbrs_all = [(r["id"], float(r["ground"]), float(r["ground"] + r["height"]), HK.safe_geom(shape(r["footprint_geometry"]))) for r in man["buildings"]]

    if a.footprint_json and a.footprint_json.is_file():
        fp = shape(json.loads(a.footprint_json.read_text())).buffer(0)
        bid = a.building or "CUSTOM_2D"
        nbrs = nbrs_all
    elif a.building:
        row = next(r for r in man["buildings"] if r["id"] == a.building)
        fp = shape(row["footprint_geometry"]).buffer(0)
        bid = row["id"]
        nbrs = [n for n in nbrs_all if n[0] != bid]
    else:
        raise SystemExit("Provide --showcase, --building BID, or --footprint-json PATH")

    cfg = load_style_config(a.preset, a.config)
    mb, site, slots, meta = build_building_from_2d(
        bid, fp, gf, street_poly, footway_poly, nbrs, cfg,
        carriageway_poly=carriageway_poly, lane_poly=lane_poly,
    )
    out_dir = a.out or (ROOT / "captures/parametric_compare/studio" / bid)
    stats = HK.write_outputs(bid, out_dir, man, mb, slots, np.array(man["center"], float), {bid: site.palette.finish}, {"preset": a.preset, "config": asdict(cfg), **meta})
    print(f"Built {bid} from 2D map ({a.preset}): {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
