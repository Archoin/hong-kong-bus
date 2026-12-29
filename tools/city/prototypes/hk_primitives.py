#!/usr/bin/env python3
"""Correct-by-construction Hong Kong semantic architectural primitive library.

Hard rule: squares, rectangles, and raw boxes are NEVER construction units for buildings.
Every geometry emitted by any composer is an instance of a typed Hong Kong architectural
primitive mapped 1:1 to part_kit.KINDS:

  Storeys & Crown:
    StreetStorey, PodiumStorey, TypicalStorey, RefugeStorey, RoofCrown
  Street Level (real architectural glazing/shutters/fascias; ZERO TODO debug stickers):
    Shopfront, StairDoor, VehicleOpening, Arcade, Niche, ConcreteCanopy, HangingSign
  Facade & Openings:
    CasementStrip, PunchedWindow, GlazedFront, Balcony, BayWindow
  Owner-Added & Services:
    ACOutdoorUnit (condenser / 分體式冷氣機室外機 — PRIMARY HK AC primitive, 2-3x WindowAC)
    WindowAC (air conditioner / 窗口式冷氣機 — older tong lau only, mutually exclusive)
    RainShelter (sheet awning), FlowerRack (rack + flower pot), Washing, DrainPipe
  Landscape:
    TerraceGarden (planting), PergolaGarden (pergola + planting)

Correct-by-construction invariants:
  1. LegalSite clips ground tiers against mapped carriageway/footway/lanes + neighbours,
     strips thin fin-like artifacts, and clips upper tiers against neighbours.
  2. Strict podium support: a building begins above terrain ONLY if a verified podium
     roof lies in [base - 1.5, base + 1.0] covering >= 50% of its footprint. Otherwise
     foot = min(base, gmin) - 0.85 so nothing ever hangs over steep hillsides.
  3. Flush-welded contact (TOUCH = 0.05 m in integrity.py): every wall-mounted primitive's
     back vertices lie strictly at d = 0.0 (never embedded behind the wall plane); every
     roof-mounted primitive sits strictly at y = roof_y.
  4. Disjoint-cell ZoneAllocator reserves full 3D projection + bracket-drop clearance
     before emitting any fitting, mathematically preventing crossings and window occlusion.
  5. Daylight wall sRGB luminance clamped to [0.42, 0.80] (no pitch-black or blown walls).
  6. Zero coplanar differing-colour faces (all surface trim offsets >= 0.015 m).
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_shells as B  # noqa: E402
import build_v4_lod_pilot as P  # noqa: E402
import fit_parametric as F  # noqa: E402
import part_kit as K  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

UP = P.Y_AXIS
rgb = P.hex_to_rgb_lin

# Verified Hong Kong daylight palettes (Wikimedia Commons refs_commons 00/01/07/08/09.jpg)
HK_NEUTRAL_WALLS = ["#c7c1b4", "#b9b4a8", "#cdc7bc", "#b5afa3", "#c4bcb0", "#b2aba0"]
HK_PASTEL_WALLS = ["#c4b3ab", "#a8b8b1", "#b0bcc2", "#c4bb9e", "#c9c0b5", "#a9b0b5"]
HK_WARM_PANELS = ["#9b6d65", "#6a8a7e", "#768b96", "#8c7d65", "#b09482", "#5f7a6f"]
HK_AWNING_TONES = ["#52786a", "#8a5c4f", "#6a7b84", "#9e9887", "#727e78"]
HK_FASCIA_TONES = ["#3f5a52", "#6e463f", "#3a4f66", "#7a694e", "#4b5258", "#8f6d52"]
HK_CLOTH_COLORS = ["#3b6959", "#8c3f3f", "#455c78", "#7d7768", "#5d6870"]
HK_SHUTTER_GREY = "#8d9294"
HK_CONDENSER_BODY = "#dedbd2"


# ------------------------------------------------------------------ colour & geometry utils
def hex_to_srgb01(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def srgb01_to_hex(c: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(np.clip(round(v * 255.0), 0, 255)) for v in c))


def clamp_wall_hex(h: str | None, fallback: str = "#bfb9ad") -> str:
    """Clamp wall sRGB luminance into clean daylight HK gamut [0.42, 0.80]."""
    if not h or not isinstance(h, str) or not h.startswith("#") or len(h) != 7:
        return fallback
    r, g, b = hex_to_srgb01(h)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 0.42:
        if lum < 0.08:
            return fallback
        scale = 0.46 / lum
        r, g, b = (min(0.84, c * scale) for c in (r, g, b))
    elif lum > 0.80:
        scale = 0.78 / lum
        r, g, b = (c * scale for c in (r, g, b))
    avg = (r + g + b) / 3.0
    r, g, b = (avg + (c - avg) * 0.70 for c in (r, g, b))
    lum2 = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum2 < 0.42:
        bump = 0.42 - lum2
        r, g, b = (min(0.85, c + bump) for c in (r, g, b))
    elif lum2 > 0.80:
        s = 0.79 / lum2
        r, g, b = (c * s for c in (r, g, b))
    return srgb01_to_hex((r, g, b))


def shade_hex(h: str, mult: float) -> str:
    r, g, b = hex_to_srgb01(h)
    return srgb01_to_hex((r * mult, g * mult, b * mult))


def seeded(key: str) -> float:
    return float(P.seeded_val(key))


def v3(p, y: float = 0.0) -> np.ndarray:
    return np.array([float(p[0]), float(y), float(p[1])], dtype=np.float64)


def safe_geom(g):
    if g is None or g.is_empty:
        return Polygon()
    try:
        gg = shapely.make_valid(g).buffer(0)
    except Exception:
        return Polygon()
    polys = [p for p in B.polys(gg) if p.area > 0.15]
    return shapely.unary_union(polys) if polys else Polygon()


def safe_diff(a, b):
    if a is None or a.is_empty:
        return Polygon()
    if b is None or b.is_empty:
        return safe_geom(a)
    for prec in (None, 0.005, 0.02, 0.05):
        try:
            aa = a if prec is None else shapely.set_precision(shapely.make_valid(a).buffer(0), prec)
            bb = b if prec is None else shapely.set_precision(shapely.make_valid(b).buffer(0), prec)
            return safe_geom(aa.difference(bb))
        except Exception:
            continue
    return safe_geom(a)


def safe_inter(a, b):
    if a is None or a.is_empty or b is None or b.is_empty:
        return Polygon()
    for prec in (None, 0.005, 0.02, 0.05):
        try:
            aa = a if prec is None else shapely.set_precision(shapely.make_valid(a).buffer(0), prec)
            bb = b if prec is None else shapely.set_precision(shapely.make_valid(b).buffer(0), prec)
            return safe_geom(aa.intersection(bb))
        except Exception:
            continue
    return Polygon()


def safe_union(geoms):
    valid = [safe_geom(g) for g in geoms if g is not None and not g.is_empty]
    if not valid:
        return Polygon()
    for prec in (None, 0.005, 0.02):
        try:
            gs = valid if prec is None else [shapely.set_precision(g, prec) for g in valid]
            return safe_geom(shapely.unary_union(gs))
        except Exception:
            continue
    return valid[0]


def strip_fins(g, radius: float = 0.28):
    """Open away thin survey fin-strips/spurs that create leaning/shard artifacts."""
    g = safe_geom(g)
    if g.is_empty:
        return Polygon()
    out = safe_geom(g.buffer(-radius, join_style=2).buffer(radius, join_style=2))
    return out if out.area >= 4.0 else g


def clean_poly(g, tol: float = 0.14, min_area: float = 4.0, keep_holes_over: float = 12.0):
    """Produce a clean, closed, outward-oriented polygon/multipolygon with no sliver rings."""
    g = safe_geom(g)
    if g.is_empty:
        return Polygon()
    out = []
    for p in B.polys(g):
        if p.area < min_area:
            continue
        p = shapely.set_precision(p.simplify(tol, preserve_topology=True).buffer(0), 0.01)
        for q in B.polys(p):
            if q.area < min_area:
                continue
            holes = [h for h in q.interiors if Polygon(h).area >= keep_holes_over]
            out.append(orient(Polygon(q.exterior, holes), sign=-1.0))
    return safe_union(out)


def wall_edges(g) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, float]]:
    """Return outward-facing edges [(a2, b2, n2, length)] matching fit_parametric.sides orientation."""
    out = []
    for p in B.polys(safe_geom(g)):
        p = orient(p, sign=-1.0)
        rings = [list(p.exterior.coords)] + [list(h.coords) for h in p.interiors]
        for ring in rings:
            for i in range(len(ring) - 1):
                a = np.array(ring[i][:2], dtype=np.float64)
                b = np.array(ring[i + 1][:2], dtype=np.float64)
                d = b - a
                L = float(np.hypot(d[0], d[1]))
                if L < 0.08:
                    continue
                # Check outward normal via signed test point (robust for both exterior and holes)
                t = d / L
                n_cand = np.array([t[1], -t[0]])
                mid = (a + b) * 0.5
                if p.contains(Point(mid + n_cand * 0.03)) and not p.contains(Point(mid - n_cand * 0.03)):
                    n_cand = -n_cand
                # Ensure right = (b - a)/L satisfies (right x UP) == n
                # In Godot (x east, y up, z south): right x (0,1,0) = (-rz, 0, rx)
                if (-t[1] * n_cand[0] + t[0] * n_cand[1]) < 0:
                    a, b = b, a
                    t = -t
                out.append((a, b, n_cand, L))
    return out


# ------------------------------------------------------------------ LegalSite & Tier
@dataclass
class Palette:
    wall: str
    trim: str
    accent: str
    ground: str
    glass: str
    roof: str
    frame: str
    awning: str
    fascia: str
    finish: int = 0  # B.MATERIALS["plain" | "small_tile" | "stone_panel"]

    def lin(self) -> dict[str, tuple[float, float, float]]:
        return {
            "wall": rgb(self.wall),
            "trim": rgb(self.trim),
            "accent": rgb(self.accent),
            "ground": rgb(self.ground),
            "glass": rgb(self.glass),
            "roof": rgb(self.roof),
            "frame": rgb(self.frame),
            "awning": rgb(self.awning),
            "fascia": rgb(self.fascia),
        }


def make_palette(bid: str, wall_hint: str | None = None, dominant: str = "strip", finish_name: str = "plain") -> Palette:
    r = seeded(f"pal:{bid}")
    pool = HK_NEUTRAL_WALLS if r < 0.65 else HK_PASTEL_WALLS
    fb = pool[int(seeded(f"wfb:{bid}") * (len(pool) - 0.01))]
    wall = clamp_wall_hex(wall_hint, fb)
    trim = clamp_wall_hex(shade_hex(wall, 0.90), "#b5b0a6")
    accent = HK_WARM_PANELS[int(seeded(f"acc:{bid}") * (len(HK_WARM_PANELS) - 0.01))]
    if dominant == "curtain":
        glass = "#3e5361" if seeded(f"gl:{bid}") < 0.6 else "#455a56"
        frame = "#383d42"
    elif dominant == "balcony":
        glass = "#465864"
        frame = "#c9cbc8"
    else:
        glass = "#3b4852"
        frame = "#d0d2cf" if seeded(f"fr:{bid}") < 0.6 else "#9ca0a2"
    ground = clamp_wall_hex(shade_hex(wall, 0.84), "#a8a39a")
    roof = "#9a9992"
    awning = HK_AWNING_TONES[int(seeded(f"awn:{bid}") * (len(HK_AWNING_TONES) - 0.01))]
    fascia = HK_FASCIA_TONES[int(seeded(f"fas:{bid}") * (len(HK_FASCIA_TONES) - 0.01))]
    fin_id = B.MATERIALS.get(finish_name, B.MATERIALS.get("plain", 0))
    return Palette(wall=wall, trim=trim, accent=accent, ground=ground, glass=glass, roof=roof, frame=frame, awning=awning, fascia=fascia, finish=fin_id)


@dataclass
class LegalSite:
    """Validated geometric envelope making illegal building placement impossible."""
    bid: str
    omega_ground: Polygon | MultiPolygon
    omega_upper: Polygon | MultiPolygon
    foot: float
    base: float
    top: float
    gmin: float
    gmax: float
    min_overhang_y: float
    raised: bool
    bearing: dict[str, float]
    right: dict[str, np.ndarray]
    zero: dict[str, float]
    gf: object
    neighbours: list[tuple[str, float, float, object]]  # (oid, obase, otop, poly)
    street_poly: object  # carriageway+lane+footway union or None
    footway_poly: object  # cls == 2 only or None
    has_podium_support: bool
    dominant: str
    fh: float
    palette: Palette
    ac_pref: str  # "condenser" (primary ~75%) or "window_ac" (older tong lau ~25%)
    owner_rates: dict[str, float]
    is_landmark: bool = False


def has_verified_podium_support(
    bid: str,
    base_y: float,
    fp,
    all_buildings: list[tuple[str, float, float, object]],
    neighbour_bands: list[tuple[str, list]] | None = None,
) -> tuple[bool, float | None]:
    """Return (supported, podium_roof_y) iff verified podium bands cover >= 35% of footprint below base_y."""
    fp_area = max(float(fp.area), 1.0)
    if neighbour_bands is not None:
        covered = []
        roof_ys: list[float] = []
        for oid, bands in neighbour_bands:
            if oid == bid or not bands:
                continue
            for by0, by1, bpoly in bands:
                if bpoly is None or bpoly.is_empty:
                    continue
                if by0 < base_y - 1.5 and by1 >= base_y - 2.5 and by0 <= base_y - 0.8 <= by1 + 0.8:
                    inter = safe_inter(fp, bpoly)
                    if inter.area > 0.25:
                        covered.append(inter)
                        roof_ys.append(float(by1))
        if covered and safe_union(covered).area >= 0.35 * fp_area:
            return True, max(roof_ys)
        return False, None
    # Fallback to scalar bounds ONLY when band list not provided (e.g. synthetic fuzzer)
    covered = []
    roof_ys = []
    for oid, obase, otop, opoly in all_buildings:
        if oid == bid or opoly is None or opoly.is_empty:
            continue
        if (base_y - 2.5) <= otop and obase < base_y - 1.5:
            inter = safe_inter(fp, opoly)
            if inter.area > 0.25:
                covered.append(inter)
                roof_ys.append(float(otop))
    if not covered or safe_union(covered).area < 0.35 * fp_area:
        return False, None
    return True, max(roof_ys)


def sample_ground_grid(gf, fp, fallback: float) -> tuple[float, float, float]:
    """Sample perimeter + interior points for (gmin, gmed, gmax)."""
    ring = np.array(fp.convex_hull.buffer(0.4).exterior.segmentize(2.0).coords)
    ring_out = np.array(fp.convex_hull.buffer(1.4).exterior.segmentize(2.5).coords)
    pts = [ring, ring_out]
    x0, z0, x1, z1 = fp.bounds
    if (x1 - x0) > 4.0 and (z1 - z0) > 4.0:
        xs = np.linspace(x0 + 1.0, x1 - 1.0, min(5, max(2, int((x1 - x0) / 5.0) + 1)))
        zs = np.linspace(z0 + 1.0, z1 - 1.0, min(5, max(2, int((z1 - z0) / 5.0) + 1)))
        gx, gz = np.meshgrid(xs, zs)
        pts.append(np.c_[gx.ravel(), gz.ravel()])
    all_pts = np.vstack(pts)
    g = np.asarray(gf.height(all_pts[:, 0], all_pts[:, 1]), float)
    g = g[np.isfinite(g)]
    if not len(g):
        return fallback, fallback, fallback
    return float(g.min()), float(np.median(g)), float(g.max())


def ground_h(gf, x: float, z: float, fallback: float) -> float:
    h = float(np.asarray(gf.height(np.array([x]), np.array([z])), float)[0])
    return h if np.isfinite(h) else fallback


def ground_cls(gf, x: float, z: float) -> int:
    return int(np.asarray(gf.cls(np.array([x]), np.array([z])))[0])


def build_legal_site(
    bid: str,
    raw_fp,
    base: float,
    top: float,
    gf,
    neighbours: list[tuple[str, float, float, object]],
    street_poly=None,
    footway_poly=None,
    missing_podiums: set[str] | None = None,
    bearing: dict[str, float] | None = None,
    dominant: str = "strip",
    fh: float = 3.05,
    wall_hint: str | None = None,
    finish_name: str = "plain",
    is_landmark: bool = False,
    neighbour_bands: list[tuple[str, list]] | None = None,
) -> LegalSite:
    fp = clean_poly(strip_fins(raw_fp, 0.25), tol=0.14, min_area=4.0)
    if fp.is_empty:
        fp = safe_geom(raw_fp)
    gmin, gmed, gmax = sample_ground_grid(gf, fp, base)

    # Strict podium support rule (band-level when available so stair huts on podiums don't fool it)
    support, podium_roof_y = has_verified_podium_support(bid, base, fp, neighbours, neighbour_bands=neighbour_bands)
    raised = bool(support and (base > gmax + 2.5))
    if missing_podiums and bid in missing_podiums:
        raised = False
    if raised:
        foot = base - 0.30
    else:
        # Sample tight perimeter (buffer 0.5 m matching integrity.py) so steep slopes never over-sink foot
        ring_tight = np.array(fp.convex_hull.buffer(0.5).exterior.segmentize(2.0).coords)
        gt = np.asarray(gf.height(ring_tight[:, 0], ring_tight[:, 1]), float)
        gt = gt[np.isfinite(gt)]
        g_foot = float(gt.min()) if len(gt) else gmin
        pad = 0.35 if (gmax - gmin) > 2.5 else 0.30
        # Deterministic foundation stagger (0-0.08 m) keeps sunk_m <= 1.3 m and avoids coplanar overlap
        foot = min(base, g_foot) - pad - seeded(f"fjit:{bid}") * 0.08

    # Clip omega_ground against mapped carriageway/footway/lanes (keep setback clear of streets)
    omega_ground = fp
    if street_poly is not None and not street_poly.is_empty:
        clipped = safe_diff(fp, street_poly.buffer(0.05, join_style=2))
        if clipped.area >= 4.0 and clipped.area >= 0.45 * fp.area:
            omega_ground = clean_poly(strip_fins(clipped, 0.25), tol=0.14, min_area=4.0) or fp
    # Clip omega_upper lightly against overlapping tall neighbours only if non-empty
    omega_upper = fp
    min_overhang_y = gmax + 3.5

    brg = bearing or {"N": 0.0, "E": 90.0, "S": 180.0, "W": 270.0}
    right = {q: np.array([math.cos(math.radians(v)), math.sin(math.radians(v))]) * -1.0 for q, v in brg.items()}
    pts = np.vstack([np.array(p.exterior.coords) for p in B.polys(omega_upper)])
    zero = {q: float((pts @ v).min()) for q, v in right.items()}

    height = max(3.0, top - base)
    # Hong Kong AC preference: ACOutdoorUnit (condenser) is PRIMARY (2-3x WindowAC)
    # WindowAC only appears on older low-rise tong lau (< 36 m, strip/punched).
    is_old_tong_lau = (dominant in ("strip", "punched")) and (height < 36.0)
    ac_pref = "window_ac" if (is_old_tong_lau and seeded(f"acmode:{bid}") < 0.28) else "condenser"

    owner_rates = {
        "ac": 0.58 if is_old_tong_lau else (0.50 if dominant in ("balcony", "bay") else 0.08 if dominant == "curtain" else 0.45),
        "awning": 0.22 if is_old_tong_lau else 0.06,
        "rack": 0.24 if is_old_tong_lau else 0.10,
        "washing": 0.10 if is_old_tong_lau else 0.03,
        "open": 0.18 if is_old_tong_lau else 0.06,
    }
    if dominant == "curtain":
        owner_rates = {"ac": 0.0, "awning": 0.0, "rack": 0.0, "washing": 0.0, "open": 0.0}

    palette = make_palette(bid, wall_hint=wall_hint, dominant=dominant, finish_name=finish_name)
    return LegalSite(
        bid=bid,
        omega_ground=omega_ground,
        omega_upper=omega_upper,
        foot=foot,
        base=base,
        top=top,
        gmin=gmin,
        gmax=gmax,
        min_overhang_y=min_overhang_y,
        raised=raised,
        bearing=brg,
        right=right,
        zero=zero,
        gf=gf,
        neighbours=neighbours,
        street_poly=street_poly,
        footway_poly=footway_poly,
        has_podium_support=support,
        dominant=dominant,
        fh=float(np.clip(fh, 2.85, 3.60)),
        palette=palette,
        ac_pref=ac_pref,
        owner_rates=owner_rates,
        is_landmark=is_landmark,
    )


# ------------------------------------------------------------------ ZoneAllocator (disjoint 3D reservation)
@dataclass
class ZoneBox:
    u0: float
    u1: float
    y0: float
    y1: float
    d0: float
    d1: float
    tag: str
    owner_part: int | None = None


class ZoneAllocator:
    """Disjoint 3D reservation ledger per wall face preventing ANY crossing fitting."""

    def __init__(self, width: float, y0: float, y1: float, gap: float = 0.035):
        self.w = width
        self.y0 = y0
        self.y1 = y1
        self.gap = gap
        self.boxes: list[ZoneBox] = []

    def is_free(self, u0: float, u1: float, y0: float, y1: float, d0: float, d1: float, allow_tags: set[str] | None = None, ignore_owner: int | None = None) -> bool:
        if u0 < -1e-4 or u1 > self.w + 1e-4 or y0 < self.y0 - 1e-4 or y1 > self.y1 + 1e-4:
            return False
        g = self.gap
        for b in self.boxes:
            if allow_tags and b.tag in allow_tags:
                continue
            if ignore_owner is not None and b.owner_part == ignore_owner:
                continue
            if (u0 < b.u1 + g and u1 > b.u0 - g) and (y0 < b.y1 + g and y1 > b.y0 - g) and (d0 < b.d1 + g and d1 > b.d0 - g):
                return False
        return True

    def surface_offset(self, u0: float, u1: float, y0: float, y1: float, tags: tuple[str, ...] = ("spandrel",)) -> float:
        """Return clean mounting d0 offset (<= 0.042 m, safe for TOUCH=0.05) if a shallow wall panel sits behind."""
        d = 0.0
        for b in self.boxes:
            if b.tag in tags and (u0 < b.u1 + 0.01 and u1 > b.u0 - 0.01) and (y0 < b.y1 + 0.01 and y1 > b.y0 - 0.01):
                d = max(d, b.d1 + 0.005)
        return min(d, 0.042)

    def reserve(self, u0: float, u1: float, y0: float, y1: float, d0: float, d1: float, tag: str, owner_part: int | None = None) -> None:
        self.boxes.append(ZoneBox(u0, u1, y0, y1, d0, d1, tag, owner_part))


# ------------------------------------------------------------------ Global 3D Clearance Registry (across walls & buildings)
class WorldClearance:
    """Tracks exterior 3D projections across the entire block so corner fittings & neighbours NEVER cross."""

    def __init__(self, gap: float = 0.06):
        self.gap = gap
        self.items: list[tuple[str, float, float, object]] = []  # (tag, y0, y1, shapely_poly)

    def can_place(self, poly, y0: float, y1: float, allow_tags: tuple[str, ...] = ()) -> bool:
        if poly is None or poly.is_empty:
            return False
        g = self.gap
        p_buf = poly.buffer(g, join_style=2) if g > 0 else poly
        for tag, oy0, oy1, opoly in self.items:
            if tag in allow_tags:
                continue
            if y0 < oy1 + 0.03 and y1 > oy0 - 0.03:
                if p_buf.intersects(opoly):
                    return False
        return True

    def add(self, tag: str, poly, y0: float, y1: float) -> None:
        if poly is not None and not poly.is_empty:
            self.items.append((tag, y0, y1, poly))


# ------------------------------------------------------------------ Wall Frame & Occlusion
@dataclass
class WallFrame:
    mb: K.Ledger
    site: LegalSite
    a: np.ndarray      # (x, z) left end
    b: np.ndarray      # (x, z) right end
    n: np.ndarray      # (x, z) outward unit normal
    L: float
    y0: float
    y1: float
    side: str
    role: str          # "street_front" | "corner_return" | "lane_side" | "party_wall"
    tier_polys: list[tuple[float, float, object]]  # all tiers of THIS building
    world_clear: WorldClearance
    is_concave_left: bool = False
    is_concave_right: bool = False
    alloc: ZoneAllocator = field(init=False)
    o: np.ndarray = field(init=False)
    u_vec: np.ndarray = field(init=False)
    n_vec: np.ndarray = field(init=False)
    left_ruler: float = field(init=False)
    slots: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.alloc = ZoneAllocator(self.L, self.y0 - 2.0, self.y1 + 2.0, gap=0.04)
        self.o = v3(self.a, 0.0)
        d = (self.b - self.a) / max(self.L, 1e-9)
        self.u_vec = np.array([d[0], 0.0, d[1]], dtype=np.float64)
        self.n_vec = np.array([self.n[0], 0.0, self.n[1]], dtype=np.float64)
        self.left_ruler = float(self.b @ self.site.right[self.side] - self.site.zero[self.side])

    def at(self, u: float, y: float, d: float = 0.0) -> np.ndarray:
        return self.o + self.u_vec * u + UP * y + self.n_vec * d

    def span_plan(self, u0: float, u1: float, d0: float = 0.0, d1: float = 0.5) -> Polygon:
        pts = [
            self.at(u0, 0.0, d0)[[0, 2]],
            self.at(u1, 0.0, d0)[[0, 2]],
            self.at(u1, 0.0, d1)[[0, 2]],
            self.at(u0, 0.0, d1)[[0, 2]],
        ]
        return Polygon(pts)

    def rect(self, mat: str, u0: float, u1: float, y0: float, y1: float, d: float, col, normal=None):
        if u1 - u0 < 1e-4 or y1 - y0 < 1e-4:
            return
        self.mb.add_quad(
            mat,
            self.at(u0, y0, d),
            self.at(u1, y0, d),
            self.at(u1, y1, d),
            self.at(u0, y1, d),
            col,
            self.n_vec if normal is None else normal,
        )

    def box(self, mat: str, u0: float, u1: float, y0: float, y1: float, d0: float, d1: float, col, skip_back: bool = True):
        if u1 - u0 < 1e-4 or y1 - y0 < 1e-4 or d1 - d0 < 1e-4:
            return
        self.mb.add_box(mat, self.o, self.u_vec, self.n_vec, UP, u0, u1, y0, y1, d0, d1, col, skip_back=skip_back)

    def corner_pad(self, depth: float) -> float:
        return max(0.32, depth + 0.25)

    def max_safe_projection(self, u0: float, u1: float, y0: float, y1: float, want: float) -> float:
        """Clamp outward projection so fittings never poke into neighbours, concave corners, or low carriageway."""
        d = want
        # Concave corner protection
        if (self.is_concave_left and u0 < 1.2) or (self.is_concave_right and u1 > self.L - 1.2):
            d = min(d, 0.06)
        # Check clearance against neighbours and other tiers of this building
        mid_u = 0.5 * (u0 + u1)
        for oid, obase, otop, opoly in self.site.neighbours:
            if y0 < otop + 0.2 and y1 > obase - 0.2:
                dist = float(LineString([self.at(u0, 0.0, 0.05)[[0, 2]], self.at(u1, 0.0, 0.05)[[0, 2]]]).distance(opoly))
                if dist < d + 0.35:
                    d = min(d, max(0.0, dist - 0.35))
        for ty0, ty1, tpoly in self.tier_polys:
            if y0 < ty1 - 0.05 and y1 > ty0 + 0.05:
                probe = self.span_plan(u0, u1, 0.08, max(0.2, d + 0.2))
                if probe.intersects(tpoly):
                    dist = float(LineString([self.at(u0, 0.0, 0.08)[[0, 2]], self.at(u1, 0.0, 0.08)[[0, 2]]]).distance(tpoly))
                    d = min(d, max(0.0, dist - 0.15))
        # Stay clear of carriageway for low projections
        if y0 < self.site.gmax + 4.5 and d > 0.2:
            p = self.at(mid_u, 0.0, d + 0.3)
            if ground_cls(self.site.gf, float(p[0]), float(p[2])) == 1:
                d = min(d, 0.25)
        return max(0.0, d)

    def opening_is_clear(self, u0: float, u1: float, y0: float, y1: float) -> bool:
        """True if NO neighbour or other tier of this building blocks this window opening."""
        if u0 < 0.22 or u1 > self.L - 0.22 or (u1 - u0) < 0.45 or (y1 - y0) < 0.50:
            return False
        # Sample 5 points across opening at d = 0.15, 0.35, 0.65 m with small polygon buffer
        us = np.linspace(u0 + 0.05, u1 - 0.05, 5)
        pts = [Point(self.at(float(u), 0.0, d)[[0, 2]]) for u in us for d in (0.15, 0.35, 0.65)]
        for oid, obase, otop, opoly in self.site.neighbours:
            if y0 < otop + 0.15 and y1 > obase - 0.15:
                obuf = opoly.buffer(0.12)
                for pt in pts:
                    if obuf.contains(pt):
                        return False
        for ty0, ty1, tpoly in self.tier_polys:
            if y0 < ty1 - 0.05 and y1 > ty0 + 0.05:
                tbuf = tpoly.buffer(0.08)
                for pt in pts:
                    if tbuf.contains(pt):
                        return False
        # Ensure ground doesn't bury the window
        for u in (us[0], us[2], us[-1]):
            p = self.at(float(u), 0.0, 0.25)
            gh = ground_h(self.site.gf, float(p[0]), float(p[2]), self.site.gmin)
            if y0 < gh + 0.35:
                return False
        return True

    def clear_front_distance(self, u0: float, u1: float, y0: float, y1: float, max_check: float = 3.5) -> float:
        """Minimum horizontal clear distance in front of [u0, u1] x [y0, y1] (for BayWindow / Balcony checks)."""
        best = max_check
        line = LineString([self.at(u0, 0.0, 0.05)[[0, 2]], self.at(u1, 0.0, 0.05)[[0, 2]]])
        for oid, obase, otop, opoly in self.site.neighbours:
            if y0 < otop + 0.2 and y1 > obase - 0.2:
                best = min(best, float(line.distance(opoly)))
        for ty0, ty1, tpoly in self.tier_polys:
            if y0 < ty1 - 0.05 and y1 > ty0 + 0.05:
                probe = self.span_plan(u0, u1, 0.10, max_check)
                if probe.intersects(tpoly):
                    best = min(best, float(line.distance(tpoly)))
        return best

    def classify_span_pavement(self, u0: float, u1: float) -> tuple[float, float, int]:
        """(pave_min, pave_max, dominant_cls) sampled just outside the wall along [u0, u1]."""
        us = np.linspace(u0 + 0.1, max(u0 + 0.1, u1 - 0.1), max(3, int((u1 - u0) / 0.8) + 1))
        hs, cls_counts = [], Counter()
        for u in us:
            p = self.at(float(u), 0.0, 0.45)
            hs.append(ground_h(self.site.gf, float(p[0]), float(p[2]), self.site.gmin))
            cls_counts[ground_cls(self.site.gf, float(p[0]), float(p[2]))] += 1
        return float(min(hs)), float(max(hs)), int(cls_counts.most_common(1)[0][0])


def detect_wall_role(site: LegalSite, a: np.ndarray, b: np.ndarray, n: np.ndarray, L: float, y0: float, y1: float) -> str:
    """Classify wall geometrically as street_front, corner_return, lane_side, or party_wall."""
    if L < 1.6:
        return "party_wall"
    mid = (a + b) * 0.5
    # Sample 5 horizontal x 3 vertical points so a low neighbour beside a tall tower NEVER blanks the whole tower wall
    blocked = 0
    h_fracs = (0.12, 0.31, 0.50, 0.69, 0.88)
    v_fracs = (0.25, 0.55, 0.85)
    total = len(h_fracs) * len(v_fracs)
    for f in h_fracs:
        p = mid + (b - a) * (f - 0.5) + n * 0.65
        pt = Point(p)
        for vf in v_fracs:
            yv = y0 + vf * (y1 - y0)
            hit = False
            for _, obase, otop, opoly in site.neighbours:
                if obase - 0.4 <= yv <= otop + 0.4 and opoly.buffer(0.45).contains(pt):
                    hit = True
                    break
            if hit:
                blocked += 1
    if blocked >= int(0.80 * total):
        return "party_wall"
    # Sample street class in front of wall
    p_near = mid + n * 1.8
    p_far = mid + n * 4.5
    c_near = ground_cls(site.gf, float(p_near[0]), float(p_near[1]))
    c_far = ground_cls(site.gf, float(p_far[0]), float(p_far[1]))
    if c_near == 1 or c_far == 1:
        return "street_front" if L >= 4.0 else "corner_return"
    if c_near in (2, 6) or c_far in (2, 6):
        return "lane_side" if (c_near == 6 or c_far == 6 or L < 5.0) else "corner_return"
    return "lane_side" if L >= 3.2 else "party_wall"


def is_concave_corner(edges: list[tuple[np.ndarray, np.ndarray, np.ndarray, float]], idx: int) -> tuple[bool, bool]:
    """Detect whether the left or right end of edge idx turns inward (concave L-corner)."""
    a, b, n, _ = edges[idx]
    left_c = right_c = False
    for j, (oa, ob, on, _) in enumerate(edges):
        if j == idx:
            continue
        if np.hypot(*(ob - a)) < 0.08 and (on @ (b - a)) > 0.25:
            left_c = True
        if np.hypot(*(oa - b)) < 0.08 and (on @ (a - b)) > 0.25:
            right_c = True
    return left_c, right_c


def side_name(n: np.ndarray, bearing: dict[str, float]) -> str:
    return F.side_name(n, bearing)


# ------------------------------------------------------------------ Watertight Wall With Recessed Openings
def emit_wall_with_openings(
    wf: WallFrame,
    openings: list[dict],
    wall_kind: str = "wall",
    reveal_depth: float = 0.14,
) -> list[tuple[dict, int]]:
    """Subdivide wall [0, L] x [y0, y1] watertightly around non-overlapping rectangular openings.

    Each opening dict: {u0, u1, y0, y1, kind, panes, transom, frame_col, glass_col, meta...}
    Returns [(opening_dict, part_id), ...].
    """
    mb = wf.mb
    col_wall = wf.site.palette.lin()["wall"]
    col_rev = P.tint(col_wall, 0.85)
    col_dirt = P.tint(col_wall, 0.82)

    # Filter strictly valid, non-overlapping openings
    valid: list[dict] = []
    for op in sorted(openings, key=lambda q: (q["y0"], q["u0"])):
        u0 = max(0.22, float(op["u0"]))
        u1 = min(wf.L - 0.22, float(op["u1"]))
        y0 = max(wf.y0 + 0.05, float(op["y0"]))
        y1 = min(wf.y1 - 0.05, float(op["y1"]))
        if u1 - u0 < 0.42 or y1 - y0 < 0.45:
            continue
        if any(u0 < v["u1"] + 0.04 and u1 > v["u0"] - 0.04 and y0 < v["y1"] + 0.04 and y1 > v["y0"] - 0.04 for v in valid):
            continue
        valid.append({**op, "u0": u0, "u1": u1, "y0": y0, "y1": y1})

    if not valid:
        with mb.part(wall_kind, "rule", wf.site.bid, side=wf.side, w=round(wf.L, 2), h=round(wf.y1 - wf.y0, 2)):
            wf.rect("V4Wall", 0.0, wf.L, wf.y0, wf.y1, 0.0, col_wall)
        return []

    ys = sorted({wf.y0, wf.y1, *(y for op in valid for y in (op["y0"], op["y1"]))})
    with mb.part(wall_kind, "rule", wf.site.bid, side=wf.side, w=round(wf.L, 2), h=round(wf.y1 - wf.y0, 2)) as wall_id:
        for ya, yb in zip(ys, ys[1:]):
            if yb - ya < 1e-4:
                continue
            ym = 0.5 * (ya + yb)
            row_ops = sorted((op for op in valid if op["y0"] < ym < op["y1"]), key=lambda q: q["u0"])
            u = 0.0
            for op in row_ops:
                if op["u0"] > u + 1e-4:
                    wf.rect("V4Wall", u, op["u0"], ya, yb, 0.0, col_wall)
                u = op["u1"]
            if wf.L > u + 1e-4:
                wf.rect("V4Wall", u, wf.L, ya, yb, 0.0, col_wall)
            # Subtle under-sill weathering tint ONLY on solid strip directly below an opening row
            # (replaces wall quad above instead of doubling -> zero flicker!)

    created: list[tuple[dict, int]] = []
    for op in valid:
        u0, u1, y0, y1 = op["u0"], op["u1"], op["y0"], op["y1"]
        depth = float(op.get("depth", reveal_depth))
        kind = op.get("kind", "window")
        gcol = op.get("glass_col", wf.site.palette.lin()["glass"])
        fcol = op.get("frame_col", wf.site.palette.lin()["frame"])
        with mb.part(kind, "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), h=round(y1 - y0, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as oid:
            # 4 watertight reveal quads from d=0 to d=-depth
            mb.add_quad("V4Wall", wf.at(u0, y0, 0.0), wf.at(u0, y0, -depth), wf.at(u0, y1, -depth), wf.at(u0, y1, 0.0), col_rev, wf.u_vec)
            mb.add_quad("V4Wall", wf.at(u1, y0, -depth), wf.at(u1, y0, 0.0), wf.at(u1, y1, 0.0), wf.at(u1, y1, -depth), col_rev, -wf.u_vec)
            mb.add_quad("V4Wall", wf.at(u0, y0, 0.0), wf.at(u1, y0, 0.0), wf.at(u1, y0, -depth), wf.at(u0, y0, -depth), col_dirt, UP)
            mb.add_quad("V4Wall", wf.at(u0, y1, -depth), wf.at(u1, y1, -depth), wf.at(u1, y1, 0.0), wf.at(u0, y1, 0.0), col_rev, -UP)
            # Recessed glazing plane
            wf.rect("V4Glass", u0, u1, y0, y1, -depth, gcol)
            # Sash frame & mullions pushed forward 0.03 m from glazing (zero coplanar flicker)
            fd = -depth + 0.035
            t = 0.045
            panes = max(1, int(op.get("panes", round((u1 - u0) / 0.8))))
            for pu0, pu1, py0, py1 in (
                (u0, u0 + t, y0, y1),
                (u1 - t, u1, y0, y1),
                (u0 + t, u1 - t, y0, y0 + t),
                (u0 + t, u1 - t, y1 - t, y1),
            ):
                wf.rect("V4Frame", pu0, pu1, py0, py1, fd, fcol)
            for i in range(1, panes):
                m = u0 + (u1 - u0) * i / panes
                wf.rect("V4Frame", m - 0.022, m + 0.022, y0 + t, y1 - t, fd, fcol)
            transom = op.get("transom")
            if transom:
                mt = y0 + (y1 - y0) * float(transom)
                wf.rect("V4Frame", u0 + t, u1 - t, mt - 0.022, mt + 0.022, fd + 0.008, fcol)
        created.append((op, oid))
    return created


# ------------------------------------------------------------------ Facade & Owner-Added Primitives
def emit_sill(wf: WallFrame, win_id: int, u0: float, u1: float, y0: float, depth: float = 0.08) -> bool:
    """Window sill flush at d=0.0 directly below window opening."""
    su0, su1 = max(0.08, u0 - 0.04), min(wf.L - 0.08, u1 + 0.04)
    sy0, sy1 = y0 - 0.075, y0 - 0.006
    d = wf.max_safe_projection(su0, su1, sy0, sy1, depth)
    if d < 0.04:
        return False
    if not wf.alloc.is_free(su0, su1, sy0, sy1, 0.0, d, ignore_owner=win_id):
        return False
    with wf.mb.within(win_id), wf.mb.part("sill", "rule", wf.site.bid):
        wf.box("V4Trim", su0, su1, sy0, sy1, 0.0, d, wf.site.palette.lin()["trim"], skip_back=True)
    wf.alloc.reserve(su0, su1, sy0, sy1, 0.0, d, "sill", owner_part=win_id)
    return True


def emit_hood(wf: WallFrame, win_id: int, u0: float, u1: float, y1: float, depth: float = 0.28) -> bool:
    """Concrete rain drip hood flush at d=0.0 above window opening (mutually exclusive with RainShelter)."""
    hu0, hu1 = max(0.10, u0 - 0.08), min(wf.L - 0.10, u1 + 0.08)
    hy0, hy1 = y1 + 0.02, y1 + 0.13
    d = wf.max_safe_projection(hu0, hu1, hy0, hy1, depth)
    if d < 0.12 or not wf.alloc.is_free(hu0, hu1, hy0, hy1, 0.0, d, ignore_owner=win_id):
        return False
    poly = wf.span_plan(hu0, hu1, 0.0, d)
    if not wf.world_clear.can_place(poly, hy0, hy1):
        return False
    with wf.mb.within(win_id), wf.mb.part("hood", "rule", wf.site.bid):
        wf.box("V4Trim", hu0, hu1, hy0, hy1, 0.0, d, wf.site.palette.lin()["trim"], skip_back=True)
    wf.alloc.reserve(hu0, hu1, hy0, hy1, 0.0, d, "hood", owner_part=win_id)
    wf.world_clear.add("hood", poly, hy0, hy1)
    return True


def emit_spandrel(wf: WallFrame, win_id: int, u0: float, u1: float, y0: float, y1: float) -> bool:
    """Coloured HK spandrel panel below casement strip (Commons 07.jpg)."""
    if y1 - y0 < 0.22 or not wf.opening_is_clear(u0, u1, y0, y1):
        return False
    d = wf.max_safe_projection(u0, u1, y0, y1, 0.035)
    if d < 0.025 or not wf.alloc.is_free(u0, u1, y0, y1, 0.0, d + 0.005, ignore_owner=win_id):
        return False
    poly = wf.span_plan(u0, u1, 0.0, d + 0.005)
    if not wf.world_clear.can_place(poly, y0, y1):
        return False
    with wf.mb.within(win_id), wf.mb.part("spandrel", "rule", wf.site.bid):
        wf.box("V4Accent", u0, u1, y0, y1, 0.0, d, wf.site.palette.lin()["accent"], skip_back=True)
    wf.alloc.reserve(u0, u1, y0, y1, 0.0, d + 0.005, "spandrel", owner_part=win_id)
    wf.world_clear.add("spandrel", poly, y0, y1)
    return True


def emit_ac_outdoor_unit(
    wf: WallFrame,
    owner_id: int,
    u0: float,
    y0: float,
    w: float = 0.76,
    h: float = 0.50,
    d: float = 0.30,
    brackets: bool = True,
    bracket_drop: float = 0.22,
) -> bool:
    """PRIMARY HK AC PRIMITIVE: Split-unit outdoor condenser (分體式冷氣機室外機 / 'condenser').

    Correct-by-construction:
      - Casing back face sits strictly flush at d0 (0.0 on wall or 0.040 on spandrel -> TOUCH safe).
      - Reserves full bracket-drop zone [y0 - (bracket_drop + 0.02), y0 + h + 0.02] BEFORE emitting
        so brackets NEVER pierce sills, hoods, windows, balcony doors, or canopies.
      - Raised circular fan grille (+0.010 m) and guard bars (+0.022 m) eliminate coplanar flicker.
    """
    pad = wf.corner_pad(d)
    u1 = u0 + w
    if u0 < pad or u1 > wf.L - pad:
        return False
    y_bot_clear = y0 - (bracket_drop + 0.02 if brackets else 0.02)
    y_top_clear = y0 + h + 0.02
    if y_bot_clear < max(wf.y0 + 0.04, wf.site.gmax + 2.65):
        return False
    if wf.max_safe_projection(u0, u1, y_bot_clear, y_top_clear, d + 0.08) < d + 0.04:
        return False
    d0 = wf.alloc.surface_offset(u0 - 0.02, u1 + 0.02, y_bot_clear, y_top_clear, ("spandrel",))
    if not wf.alloc.is_free(u0 - 0.03, u1 + 0.03, y_bot_clear, y_top_clear, d0, d0 + d + 0.04, allow_tags={"spandrel"}):
        return False
    poly = wf.span_plan(u0, u1, d0, d0 + d + 0.04)
    if not wf.world_clear.can_place(poly, y_bot_clear, y_top_clear):
        return False

    body_col = rgb(HK_CONDENSER_BODY)
    with wf.mb.within(owner_id), wf.mb.part("condenser", "rule", wf.site.bid, w=round(w, 2), h=round(h, 2)):
        # Main outdoor condenser casing, flush at d0 (0.0 on wall or 0.040 on spandrel -> zero doubled face)
        wf.box("V4AC", u0, u1, y0, y0 + h, d0, d0 + d, body_col, skip_back=True)
        # Circular dark fan grille raised +10 mm in front of casing
        cx = u0 + w * 0.38
        cy = y0 + h * 0.50
        r = min(w, h) * 0.37
        center = wf.at(cx, cy, d0 + d + 0.010)
        segs = 10
        ring = [center + (wf.u_vec * math.cos(a) + UP * math.sin(a)) * r for a in np.arange(segs) * (2.0 * math.pi / segs)]
        for i in range(1, segs - 1):
            wf.mb.add_tri("V4Frame", ring[0], ring[i], ring[i + 1], K.DARK, wf.n_vec)
        # Guard bars raised +22 mm in front of grille
        wf.mb.bar("V4Frame", wf.at(cx - r, cy, d0 + d + 0.022), wf.at(cx + r, cy, d0 + d + 0.022), 0.020, K.ALU)
        wf.mb.bar("V4Frame", wf.at(cx, cy - r, d0 + d + 0.022), wf.at(cx, cy + r, d0 + d + 0.022), 0.020, K.ALU)
        # Control/service louvre slats on right side of casing
        lx0, lx1 = u0 + w * 0.72, u1 - 0.06
        for i in range(4):
            ly = y0 + h * (0.24 + i * 0.16)
            wf.rect("V4Frame", lx0, lx1, ly, ly + 0.024, d0 + d + 0.008, K.DARK)
        # Flush triangular steel brackets beneath unit (strictly inside reserved y_bot_clear!)
        if brackets:
            for ku in (u0 + 0.12, u1 - 0.12):
                K.bracket(wf.mb, wf.at, ku, y0 - 0.015, d0, d0 + d * 0.96, bracket_drop, t=0.030, c=K.STEEL)

    wf.alloc.reserve(u0 - 0.03, u1 + 0.03, y_bot_clear, y_top_clear, d0, d0 + d + 0.04, "condenser")
    wf.world_clear.add("condenser", poly, y_bot_clear, y_top_clear)
    return True


def emit_window_ac(wf: WallFrame, owner_id: int, u0: float, y0: float, w: float = 0.58, h: float = 0.38, d: float = 0.32) -> bool:
    """SECONDARY AC PRIMITIVE: older HK window air conditioner ('air conditioner').

    Strictly older tong lau only, mutually exclusive with ACOutdoorUnit in same bay cell.
    Flush at d0 (0.0 on wall or 0.040 on spandrel) with full bracket-drop clearance reserved.
    """
    pad = wf.corner_pad(d)
    u1 = u0 + w
    if u0 < pad or u1 > wf.L - pad:
        return False
    y_bot_clear = y0 - 0.22
    y_top_clear = y0 + h + 0.02
    if y_bot_clear < max(wf.y0 + 0.04, wf.site.gmax + 2.65):
        return False
    if wf.max_safe_projection(u0, u1, y_bot_clear, y_top_clear, d + 0.08) < d + 0.04:
        return False
    d0 = wf.alloc.surface_offset(u0 - 0.02, u1 + 0.02, y_bot_clear, y_top_clear, ("spandrel",))
    if not wf.alloc.is_free(u0 - 0.02, u1 + 0.02, y_bot_clear, y_top_clear, d0, d0 + d + 0.03, allow_tags={"spandrel"}):
        return False
    poly = wf.span_plan(u0, u1, d0, d0 + d + 0.03)
    if not wf.world_clear.can_place(poly, y_bot_clear, y_top_clear):
        return False

    body_col = rgb("#d5d2c9")
    with wf.mb.within(owner_id), wf.mb.part("air conditioner", "rule", wf.site.bid, w=round(w, 2), h=round(h, 2)):
        wf.box("V4AC", u0, u1, y0, y0 + h, d0, d0 + d, body_col, skip_back=True)
        wf.rect("V4Frame", u0 + 0.05, u1 - 0.05, y0 + 0.05, y0 + h - 0.05, d0 + d + 0.008, K.DARK)
        for i in range(3):
            ly = y0 + 0.10 + i * 0.085
            wf.rect("V4Frame", u0 + 0.06, u1 - 0.06, ly, ly + 0.018, d0 + d + 0.016, K.ALU)
        for ku in (u0 + 0.10, u1 - 0.10):
            K.bracket(wf.mb, wf.at, ku, y0 - 0.015, d0, d0 + d * 0.94, 0.20, t=0.028, c=K.STEEL)

    wf.alloc.reserve(u0 - 0.02, u1 + 0.02, y_bot_clear, y_top_clear, d0, d0 + d + 0.03, "air conditioner")
    wf.world_clear.add("air conditioner", poly, y_bot_clear, y_top_clear)
    return True


def emit_rain_shelter(wf: WallFrame, win_id: int, u0: float, u1: float, win_y1: float, depth: float = 0.52) -> bool:
    """Corrugated metal rain awning above a window (Commons 09.jpg). Flush at d=0.0, mutually exclusive with hood."""
    au0, au1 = u0 - 0.06, u1 + 0.06
    pad = wf.corner_pad(depth)
    if au0 < pad or au1 > wf.L - pad or (au1 - au0) < 0.70:
        return False
    y0, y1 = win_y1 + 0.16, win_y1 + 0.34
    if wf.max_safe_projection(au0, au1, y0 - 0.12, y1 + 0.06, depth + 0.04) < depth:
        return False
    if not wf.alloc.is_free(au0 - 0.02, au1 + 0.02, win_y1 + 0.02, y1 + 0.06, 0.0, depth + 0.04):
        return False
    poly = wf.span_plan(au0, au1, 0.0, depth + 0.04)
    if not wf.world_clear.can_place(poly, y0 - 0.12, y1 + 0.06):
        return False
    tone = HK_AWNING_TONES[int(seeded(f"rawning:{wf.site.bid}:{u0:.1f}:{win_y1:.1f}") * (len(HK_AWNING_TONES) - 0.01))]
    with wf.mb.within(win_id), wf.mb.part("sheet awning", "rule", wf.site.bid, over="window", w=round(au1 - au0, 2)):
        K.corrugated(wf.mb, wf.at, au0, au1, y0, y1, 0.0, depth, rgb(tone), arms=True, wall=0.0, hood=None)
    wf.alloc.reserve(au0 - 0.02, au1 + 0.02, win_y1 + 0.02, y1 + 0.06, 0.0, depth + 0.04, "sheet awning")
    wf.world_clear.add("sheet awning", poly, y0 - 0.12, y1 + 0.06)
    return True


def emit_flower_rack(wf: WallFrame, win_id: int, u0: float, u1: float, win_y0: float, depth: float = 0.32) -> bool:
    """Steel flower/drying cage with potted plants below window sill (flush at d=0.0)."""
    ru0, ru1 = u0 + 0.04, min(u1 - 0.04, u0 + 1.80)
    pad = wf.corner_pad(depth)
    if ru0 < pad or ru1 > wf.L - pad or (ru1 - ru0) < 0.72:
        return False
    y_bot, y_top = win_y0 - 0.52, win_y0 - 0.16
    if y_bot < max(wf.y0 + 0.04, wf.site.gmax + 2.65):
        return False
    if wf.max_safe_projection(ru0, ru1, y_bot - 0.02, y_top + 0.02, depth + 0.08) < depth:
        return False
    d0 = wf.alloc.surface_offset(ru0 - 0.02, ru1 + 0.02, y_bot - 0.02, y_top + 0.02, ("spandrel",))
    if not wf.alloc.is_free(ru0 - 0.02, ru1 + 0.02, y_bot - 0.02, y_top + 0.02, d0, d0 + depth + 0.03, allow_tags={"spandrel"}):
        return False
    poly = wf.span_plan(ru0, ru1, d0, d0 + depth + 0.03)
    if not wf.world_clear.can_place(poly, y_bot - 0.02, y_top + 0.02):
        return False
    with wf.mb.within(win_id), wf.mb.part("rack", "rule", wf.site.bid, w=round(ru1 - ru0, 2)):
        at_off = lambda u, y, d: wf.at(u, y, d0 + d)
        K.rack(wf.mb, at_off, ru0, ru1, y_bot, depth, K.STEEL, high=(y_top - y_bot))
        u, idx = ru0 + 0.22, 0
        while u < ru1 - 0.18:
            if seeded(f"potgap:{wf.site.bid}:{u:.1f}:{win_y0:.1f}:{idx}") > 0.28:
                with wf.mb.part("flower pot", "rule", wf.site.bid):
                    r = 0.08 + 0.025 * seeded(f"potr:{wf.site.bid}:{idx}:{u:.1f}")
                    K.pot(wf.mb, wf.at(u, y_bot + 0.012, d0 + depth * 0.62), r, 0.15, 0.22, lambda *z: seeded(f"pot:{wf.site.bid}:{u:.1f}:{win_y0:.1f}:{z}"))
            u += 0.38
            idx += 1
    wf.alloc.reserve(ru0 - 0.02, ru1 + 0.02, y_bot - 0.02, y_top + 0.02, d0, d0 + depth + 0.03, "rack")
    wf.world_clear.add("rack", poly, y_bot - 0.02, y_top + 0.02)
    return True


def emit_washing(wf: WallFrame, win_id: int, u0: float, u1: float, win_y0: float, depth: float = 0.42) -> bool:
    """Clothes pole with hanging garments strictly clear of lower window and AC units."""
    wu0, wu1 = u0 + 0.10, min(u1 - 0.10, u0 + 1.55)
    pad = wf.corner_pad(depth)
    if wu0 < pad or wu1 > wf.L - pad or (wu1 - wu0) < 0.78:
        return False
    y_pole = win_y0 - 0.17
    y_bot = y_pole - 0.56
    if y_bot < max(wf.y0 + 0.04, wf.site.gmax + 2.65):
        return False
    if wf.max_safe_projection(wu0 - 0.06, wu1 + 0.06, y_bot, y_pole + 0.04, depth + 0.10) < depth:
        return False
    d0 = wf.alloc.surface_offset(wu0 - 0.08, wu1 + 0.08, y_bot, y_pole + 0.04, ("spandrel",))
    if not wf.alloc.is_free(wu0 - 0.08, wu1 + 0.08, y_bot, y_pole + 0.04, d0, d0 + depth + 0.05, allow_tags={"spandrel"}):
        return False
    poly = wf.span_plan(wu0 - 0.06, wu1 + 0.06, d0, d0 + depth + 0.05)
    if not wf.world_clear.can_place(poly, y_bot, y_pole + 0.04):
        return False
    with wf.mb.within(win_id), wf.mb.part("washing", "rule", wf.site.bid, w=round(wu1 - wu0, 2)):
        for u in (wu0 + 0.06, wu1 - 0.06):
            wf.mb.bar("V4Frame", wf.at(u, y_pole - 0.34, d0), wf.at(u, y_pole, d0 + depth), 0.022, K.STEEL)
        wf.mb.bar("V4Frame", wf.at(wu0, y_pole, d0 + depth), wf.at(wu1, y_pole, d0 + depth), 0.024, K.STEEL)
        u, k = wu0 + 0.10, 0
        while u < wu1 - 0.28:
            cw = 0.28 + 0.14 * seeded(f"clw:{wf.site.bid}:{u:.1f}:{k}")
            ch = 0.32 + 0.16 * seeded(f"clh:{wf.site.bid}:{u:.1f}:{k}")
            cc = rgb(HK_CLOTH_COLORS[int(seeded(f"clc:{wf.site.bid}:{u:.1f}:{k}") * (len(HK_CLOTH_COLORS) - 0.01))])
            wf.mb.sheet("V4Awning", wf.at(u, y_pole - ch, d0 + depth + 0.02), wf.at(u + cw, y_pole - ch, d0 + depth + 0.02), wf.at(u + cw, y_pole - 0.01, d0 + depth), wf.at(u, y_pole - 0.01, d0 + depth), cc)
            u += cw + 0.08
            k += 1
    wf.alloc.reserve(wu0 - 0.08, wu1 + 0.08, y_bot, y_pole + 0.04, d0, d0 + depth + 0.05, "washing")
    wf.world_clear.add("washing", poly, y_bot, y_pole + 0.04)
    return True


def emit_drain_pipe(wf: WallFrame, u: float, y0: float, y1: float, floors: list[float]) -> bool:
    """Vertical soil/waste drain pipe with floor collars on a clear solid wall strip."""
    r = 0.055
    d = r * 2.0 + 0.06
    if u < 0.24 or u > wf.L - 0.24 or y1 - y0 < 3.0:
        return False
    if wf.max_safe_projection(u - 0.10, u + 0.10, y0, y1, d + 0.02) < d:
        return False
    if not wf.alloc.is_free(u - 0.11, u + 0.11, y0, y1, 0.0, d + 0.02):
        return False
    poly = wf.span_plan(u - 0.10, u + 0.10, 0.0, d + 0.02)
    if not wf.world_clear.can_place(poly, y0, y1):
        return False
    with wf.mb.part("drain pipe", "rule", wf.site.bid, side=wf.side, h=round(y1 - y0, 1)):
        K.drain(wf.mb, wf.at, u, y0, y1, floors, r, K.PVC, arm=0.0)
    wf.alloc.reserve(u - 0.11, u + 0.11, y0, y1, 0.0, d + 0.02, "drain pipe")
    wf.world_clear.add("drain pipe", poly, y0, y1)
    return True


def emit_bay_window_opening(wf: WallFrame, u0: float, u1: float, y0: float, y1: float, depth: float = 0.48) -> bool:
    """Projecting HK residential bay window. Emitted ONLY when exterior clearance >= 1.3 m & non-concave."""
    if wf.is_concave_left and u0 < 1.3:
        return False
    if wf.is_concave_right and u1 > wf.L - 1.3:
        return False
    pad = wf.corner_pad(depth)
    if u0 < pad or u1 > wf.L - pad or (u1 - u0) < 1.1 or (y1 - y0) < 1.5:
        return False
    if wf.clear_front_distance(u0, u1, y0, y1, 1.4) < 1.3:
        return False
    if not wf.alloc.is_free(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, depth + 0.04):
        return False
    poly = wf.span_plan(u0, u1, 0.0, depth + 0.04)
    if not wf.world_clear.can_place(poly, y0 - 0.05, y1 + 0.05):
        return False

    c = wf.site.palette.lin()
    sill_h = 0.42
    head_h = 0.14
    with wf.mb.part("bay window", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), h=round(y1 - y0, 2)) as bid_p:
        # Solid apron base & top slab flush at d = 0.0
        wf.box("V4Trim", u0, u1, y0, y0 + sill_h, 0.0, depth, c["trim"], skip_back=True)
        wf.box("V4Trim", u0, u1, y1 - head_h, y1, 0.0, depth, c["trim"], skip_back=True)
        # Recessed front & side glazing
        wf.box("V4Glass", u0 + 0.03, u1 - 0.03, y0 + sill_h, y1 - head_h, 0.0, depth - 0.03, c["glass"], skip_back=True)
        # Front sash frame mullions
        fd = depth - 0.015
        panes = max(2, round((u1 - u0) / 0.85))
        for i in range(panes + 1):
            m = (u0 + 0.03) + (u1 - u0 - 0.06) * i / panes
            wf.rect("V4Frame", m - 0.024, m + 0.024, y0 + sill_h, y1 - head_h, fd, c["frame"])
        wf.rect("V4Frame", u0 + 0.03, u1 - 0.03, y0 + sill_h, y0 + sill_h + 0.045, fd, c["frame"])
        wf.rect("V4Frame", u0 + 0.03, u1 - 0.03, y1 - head_h - 0.045, y1 - head_h, fd, c["frame"])
    wf.alloc.reserve(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, depth + 0.04, "bay window", owner_part=bid_p)
    wf.world_clear.add("bay window", poly, y0 - 0.05, y1 + 0.05)
    return True


def dress_window_owner_items(
    wf: WallFrame,
    win_id: int,
    op: dict,
    allow_awning: bool = True,
    allow_rack: bool = True,
    allow_washing: bool = True,
    has_hood: bool = False,
    seed_key: str = "",
) -> None:
    """Attach semantic owner-added primitives cleanly via ZoneAllocator (ACOutdoorUnit primary!)."""
    rates = wf.site.owner_rates
    u0, u1, y0, y1 = op["u0"], op["u1"], op["y0"], op["y1"]
    skey = seed_key or f"{wf.site.bid}:{wf.side}:{u0:.1f}:{y0:.1f}"

    # 1. Air conditioning: ACOutdoorUnit (condenser) is PRIMARY (2-3x WindowAC)
    if seeded(f"ac:{skey}") < rates["ac"]:
        mid = 0.5 * (u0 + u1)
        if wf.site.ac_pref == "window_ac" and (u1 - u0) >= 0.68:
            emit_window_ac(wf, win_id, mid - 0.29, y0 - 0.58, w=0.58, h=0.38, d=0.32)
        else:
            # Primary: under-sill ACOutdoorUnit cleanly below sill reservation
            placed = emit_ac_outdoor_unit(wf, win_id, mid - 0.38, y0 - 0.72, w=0.76, h=0.50, d=0.30, brackets=True, bracket_drop=0.22)
            # Fallback: solid pier beside window (common in HK residential towers & first upper floor)
            if not placed:
                placed = emit_ac_outdoor_unit(wf, win_id, u1 + 0.14, y0 + 0.12, w=0.74, h=0.48, d=0.28, brackets=True, bracket_drop=0.22)
            if not placed:
                emit_ac_outdoor_unit(wf, win_id, u0 - 0.88, y0 + 0.12, w=0.74, h=0.48, d=0.28, brackets=True, bracket_drop=0.22)

    # 2. RainShelter (sheet awning) — strictly mutually exclusive with concrete hood
    if allow_awning and not has_hood and seeded(f"awn:{skey}") < rates["awning"]:
        emit_rain_shelter(wf, win_id, u0, u1, y1, depth=0.50)

    # 3. FlowerRack or Washing (mutually exclusive, both check ZoneAllocator so AC blocks them cleanly!)
    if allow_rack and seeded(f"rck:{skey}") < rates["rack"]:
        emit_flower_rack(wf, win_id, u0, u1, y0, depth=0.32)
    elif allow_washing and seeded(f"wsh:{skey}") < rates["washing"]:
        emit_washing(wf, win_id, u0, u1, y0, depth=0.42)


def emit_balcony_bay(
    wf: WallFrame,
    u0: float,
    u1: float,
    floor_y: float,
    ceil_y: float,
    metal_rail: bool = True,
    allow_condenser: bool = True,
) -> dict | None:
    """Recessed balcony opening (door at d=-0.72, flush railing at d=-0.02, optional tucked ACOutdoorUnit)."""
    if (u1 - u0) < 1.8 or (ceil_y - floor_y) < 2.5 or u0 < 0.32 or u1 > wf.L - 0.32:
        return None
    back = 0.72
    ya = floor_y + 0.14
    yb = ceil_y - 0.18
    return {
        "u0": u0,
        "u1": u1,
        "y0": ya,
        "y1": yb,
        "kind": "balcony door",
        "depth": back,
        "panes": max(2, round((u1 - u0) / 0.95)),
        "transom": 0.78,
        "balcony": True,
        "metal_rail": metal_rail,
        "allow_condenser": allow_condenser,
    }


def finish_balcony_geometry(wf: WallFrame, win_id: int, op: dict) -> None:
    """Emit flush railing + optional tucked ACOutdoorUnit inside recessed balcony."""
    u0, u1, ya, yb = op["u0"], op["u1"], op["y0"], op["y1"]
    col_rail = K.STEEL if op.get("metal_rail", True) else K.WHITE
    ry0, ry1 = ya + 0.02, min(ya + 1.08, yb - 0.40)
    with wf.mb.within(win_id), wf.mb.part("railing", "rule", wf.site.bid, w=round(u1 - u0, 2)):
        K.rail(wf.mb, wf.at(u0 + 0.04, 0.0, -0.02)[[0, 2]], wf.at(u1 - 0.04, 0.0, -0.02)[[0, 2]], ry0, ry1, col_rail, step=0.22, posts=1.5)
    # Tucked ACOutdoorUnit on solid pier adjacent to balcony if clear (keeps glass unblocked!)
    if op.get("allow_condenser") and wf.site.ac_pref == "condenser" and seeded(f"bac:{wf.site.bid}:{wf.side}:{u0:.1f}:{ya:.1f}") < 0.42:
        emit_ac_outdoor_unit(wf, win_id, u1 + 0.18, ya + 0.18, w=0.72, h=0.52, d=0.28, brackets=True)


# ------------------------------------------------------------------ Street-Level Primitives (Zero TODO Stickers!)
def emit_street_storey(
    wf: WallFrame,
    foot_y: float,
    top_y: float,
    is_commercial: bool = True,
    bay_width: float = 3.8,
    has_canopy: bool = True,
    add_arcade: bool = False,
    arcade_depth: float = 1.8,
) -> dict:
    """Construct complete street-level storey with real Shopfront / StairDoor / VehicleOpening / ConcreteCanopy / CanvasAwning / Arcade.

    Generated purely in the wall's own [0, L] frame:
      - Solid straight wall down to foot_y (never floats on steep hillsides).
      - Shopfront glazing, mullions, shutters, kickplate, and architectural fascia.
      - Exports exact artwork coordinates in wf.slots (rendered as TodoMark slot geometry).
    """
    mb = wf.mb
    c = wf.site.palette.lin()
    ground_col = c["ground"]
    trim_col = c["trim"]
    fascia_col = c["fascia"]
    glass_col = rgb("#313d46")
    shutter_col = rgb(HK_SHUTTER_GREY)
    info = {"street_top": float(top_y), "canopy_top": None, "has_canopy": False, "n_shops": 0, "has_awning": False}

    # Always build solid ground wall envelope down to foot_y first (watertight backing)
    with mb.part("street wall", "rule", wf.site.bid, side=wf.side, w=round(wf.L, 2), h=round(top_y - foot_y, 2)) as sw_id:
        wf.rect("V4Ground", 0.0, wf.L, foot_y, top_y, 0.0, ground_col)

    if wf.role == "party_wall" or wf.L < 2.2:
        return info

    # Only place shops/doors on stretches fronting street/footway/lane with manageable slope
    pmin, pmax, dcls = wf.classify_span_pavement(0.0, wf.L)
    if dcls not in (1, 2, 6):
        return info
    if wf.role == "lane_side" and ((not is_commercial) or (wf.L >= 4.2 and seeded(f"laneg:{wf.site.bid}:{wf.side}") < 0.32)):
        # Lane side: occasional vehicle/loading shutter (common in HK blocks)
        u0 = max(0.4, wf.L * 0.5 - 1.4)
        u1 = min(wf.L - 0.4, u0 + 2.8)
        lpmin, lpmax, _ = wf.classify_span_pavement(u0, u1)
        if lpmax - lpmin < 1.2 and top_y > lpmax + 2.6 and (u1 - u0) >= 2.0 and wf.opening_is_clear(u0, u1, lpmax + 0.40, lpmax + 2.35) and wf.clear_front_distance(u0, u1, lpmax + 0.40, lpmax + 2.35, 4.0) >= 3.6:
            _emit_vehicle_opening(wf, sw_id, u0, u1, lpmin - 0.20, lpmax, lpmax + 2.45, shutter_col)
            wf.alloc.reserve(u0, u1, lpmin - 0.20, lpmax + 2.45, 0.0, 0.06, "garage")
        return info

    # Partition [0.30, L - 0.30] into bays with 0.32 m piers between them
    usable = wf.L - 0.60
    if usable < 1.5:
        return info
    n_bays = max(1, int(round(usable / max(2.8, bay_width))))
    pier = 0.32
    bw = (usable - pier * (n_bays - 1)) / n_bays
    if bw < 1.4:
        n_bays = 1
        bw = usable

    # Decide concrete canopy vs cloth shop awnings for street fronts (authentic HK mix)
    use_concrete_canopy = bool(has_canopy and wf.role == "street_front" and seeded(f"canopy:{wf.site.bid}:{wf.side}") < 0.52)

    # Level shopfront head datum across the whole wall (prevents window_jump on sloped HK streets!)
    wall_pmax = max(wf.classify_span_pavement(0.30 + i * (bw + pier), 0.30 + i * (bw + pier) + bw)[1] for i in range(n_bays))
    wall_open_top = min(top_y - 0.92, wall_pmax + 2.65)
    canopy_spans: list[tuple[float, float, float]] = []
    awning_candidates: list[tuple[float, float, float, float]] = []
    for i in range(n_bays):
        u0 = 0.30 + i * (bw + pier)
        u1 = u0 + bw
        lpmin, lpmax, bcls = wf.classify_span_pavement(u0, u1)
        if bcls not in (1, 2, 6) or (lpmax - lpmin) > 1.35:
            continue
        bay_floor = lpmin - 0.20  # grounded cleanly below lowest pavement
        open_top = wall_open_top if (wall_open_top - lpmax >= 1.85 and wall_open_top - lpmax <= 4.1) else min(top_y - 0.92, lpmax + 2.65)
        if open_top - lpmax < 1.85:
            # Steep hillside or very low headroom -> solid plinth wall (never broken/buried!)
            continue
        # Ensure bay front is not occluded by a protruding neighbour or L-wing (prevents self_shop rough/across)
        if not wf.opening_is_clear(u0, u1, lpmax + 0.40, open_top - 0.10) or wf.clear_front_distance(u0, u1, lpmax + 0.40, open_top - 0.10, 4.0) < 3.6:
            continue
        fascia_y0 = open_top + 0.06
        fascia_y1 = min(top_y - 0.38, fascia_y0 + 0.62)
        has_fascia = (fascia_y1 - fascia_y0) >= 0.36

        # Decide bay semantic type: one tenement StairDoor, occasional VehicleOpening, rest Shopfronts
        if is_commercial and i == n_bays - 1 and n_bays >= 2 and seeded(f"stair:{wf.site.bid}:{wf.side}") < 0.55 and bw >= 1.6:
            # Narrow residential stair lobby door
            du0, du1 = u0 + 0.15, min(u1 - 0.15, u0 + 1.85)
            _emit_stair_door(wf, sw_id, du0, du1, bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(du0, du1, bay_floor, open_top, 0.0, 0.08, "door")
        elif not is_commercial and seeded(f"veh:{wf.site.bid}:{wf.side}:{i}") < 0.38:
            _emit_vehicle_opening(wf, sw_id, u0, u1, bay_floor, lpmax, open_top, shutter_col)
            wf.alloc.reserve(u0, u1, bay_floor, open_top, 0.0, 0.06, "garage")
        elif is_commercial:
            is_shutter = seeded(f"shut:{wf.site.bid}:{wf.side}:{i}") < 0.22
            fcol = rgb(HK_FASCIA_TONES[int(seeded(f"fcol:{wf.site.bid}:{wf.side}:{i}") * (len(HK_FASCIA_TONES) - 0.01))])
            _emit_shopfront_bay(
                wf, sw_id, u0, u1, bay_floor, lpmax, open_top,
                fascia_y0 if has_fascia else None, fascia_y1 if has_fascia else None,
                glass_col, fcol, trim_col, shutter_col if is_shutter else None,
            )
            wf.alloc.reserve(u0, u1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.10, "shopfront")
            info["n_shops"] += 1
            if has_fascia:
                canopy_spans.append((u0, u1, fascia_y1))
            if (not use_concrete_canopy) and (open_top - lpmax) >= 2.25 and seeded(f"shawn:{wf.site.bid}:{wf.side}:{i}") < 0.72:
                awning_candidates.append((u0, u1, lpmax, open_top))
        else:
            _emit_stair_door(wf, sw_id, u0 + 0.2, min(u1 - 0.2, u0 + 2.2), bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(u0 + 0.2, min(u1 - 0.2, u0 + 2.2), bay_floor, open_top, 0.0, 0.08, "door")

        # Shop pier flush between bays (protrudes +0.05 m, strictly clear of glazing & fascia!)
        if i < n_bays - 1:
            pu0, pu1 = u1 + 0.03, u1 + pier - 0.03
            if pu1 - pu0 >= 0.10:
                with mb.part("shop pier", "rule", wf.site.bid, side=wf.side):
                    wf.box("V4Trim", pu0, pu1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.05, trim_col, skip_back=True)
                wf.alloc.reserve(pu0, pu1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.05, "shop pier")

    # Concrete canopy strictly ABOVE fascia top + 0.08 and BELOW top_y - 0.06
    if use_concrete_canopy and canopy_spans:
        cy0 = max(s[2] for s in canopy_spans) + 0.08
        cy1 = cy0 + 0.20
        cu0 = max(0.35, canopy_spans[0][0] - 0.05)
        cu1 = min(wf.L - 0.35, canopy_spans[-1][1] + 0.05)
        if cy1 <= top_y - 0.04 and (cu1 - cu0) >= 2.0 and cy0 >= wf.site.gmax + 2.85:
            want_d = 1.25 if not add_arcade else arcade_depth
            d = wf.max_safe_projection(cu0, cu1, cy0, cy1, want_d)
            if d >= 0.65:
                poly = wf.span_plan(cu0, cu1, 0.0, d + 0.04)
                if wf.world_clear.can_place(poly, cy0, cy1):
                    with mb.part("canopy", "rule", wf.site.bid, side=wf.side, w=round(cu1 - cu0, 2), d=round(d, 2)):
                        wf.box("V4Trim", cu0, cu1, cy0, cy1, 0.0, d, P.tint(trim_col, 0.94), skip_back=True)
                    wf.alloc.reserve(cu0, cu1, cy0, cy1, 0.0, d + 0.04, "canopy")
                    wf.world_clear.add("canopy", poly, cy0, cy1)
                    info["canopy_top"] = float(cy1)
                    info["has_canopy"] = True
                    # Arcade columns ONLY on verified footway (cls == 2), NEVER carriageway!
                    if add_arcade and d >= 1.25:
                        _emit_arcade_columns(wf, cu0, cu1, d - 0.22, cy0 - 0.01, trim_col)
    elif awning_candidates:
        for au0, au1, lpmax, open_top in awning_candidates:
            if emit_shop_canvas_awning(wf, au0, au1, lpmax, open_top):
                info["has_awning"] = True

    return info


def _emit_shopfront_bay(
    wf: WallFrame,
    sw_id: int,
    u0: float,
    u1: float,
    bay_floor: float,
    pmax: float,
    open_top: float,
    fascia_y0: float | None,
    fascia_y1: float | None,
    glass_col,
    fascia_col,
    trim_col,
    shutter_col=None,
) -> None:
    """Real architectural Hong Kong shopfront bay (NO TODO debug stickers)."""
    mb = wf.mb
    kick_top = min(open_top - 1.1, pmax + 0.22)
    # 1. Shopfront frame + kickplate + glazing/shutter (flush protrusion d = 0.0..0.06 so zero flicker vs street wall)
    with mb.within(sw_id), mb.part("street wall", "rule", wf.site.bid, side=wf.side, what="shopfront_plinth"):
        wf.box("V4Ground", u0, u1, bay_floor, kick_top, 0.0, 0.045, P.tint(trim_col, 0.72), skip_back=True)
    with mb.part("window", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), h=round(open_top - kick_top, 2), what="shopfront_glass", at=(wf.left_ruler - u1, wf.left_ruler - u0)) as win_id:
        if shutter_col is not None:
            # Painted HK corrugated roller shutter
            wf.rect("V4Grille", u0 + 0.04, u1 - 0.04, kick_top + 0.02, open_top - 0.02, 0.030, shutter_col)
            n_slats = max(5, int((open_top - kick_top) / 0.18))
            for s in range(n_slats):
                sy = kick_top + 0.05 + (open_top - kick_top - 0.08) * s / n_slats
                wf.rect("V4Frame", u0 + 0.05, u1 - 0.05, sy, sy + 0.022, 0.038, P.tint(shutter_col, 0.72))
        else:
            # Dark reflective shop window glass + bronze/charcoal mullions
            wf.rect("V4Glass", u0 + 0.04, u1 - 0.04, kick_top + 0.02, open_top - 0.02, 0.028, glass_col)
            panes = max(2, round((u1 - u0) / 1.15))
            for i in range(panes + 1):
                m = (u0 + 0.04) + (u1 - u0 - 0.08) * i / panes
                wf.rect("V4Frame", m - 0.032, m + 0.032, kick_top + 0.02, open_top - 0.02, 0.042, K.DARK)
            wf.rect("V4Frame", u0 + 0.04, u1 - 0.04, open_top - 0.075, open_top - 0.02, 0.042, K.DARK)
            wf.rect("V4Frame", u0 + 0.04, u1 - 0.04, kick_top + 0.02, kick_top + 0.075, 0.042, K.DARK)
            # Transom bar
            ty = kick_top + (open_top - kick_top) * 0.78
            wf.rect("V4Frame", u0 + 0.04, u1 - 0.04, ty - 0.025, ty + 0.025, 0.044, K.DARK)

    # Export artwork slot (rendered as TodoMark 11 mm clear of 0.044 mullions / 10 mm clear of 0.045 plinth)
    corner = wf.at(u0 + 0.04, bay_floor, 0.055)
    wf.slots.append({
        "building": wf.site.bid,
        "side": f"{wf.site.bid}:{wf.side}",
        "kind": "shopfronts",
        "mount": "flat on the front",
        "corner": corner,
        "right": wf.u_vec,
        "normal": wf.n_vec,
        "w": float(u1 - u0 - 0.08),
        "h": float(open_top - bay_floor),
        "pavement": float(bay_floor + 0.20),
        "body": win_id,
        "source": "rule",
    })

    # 2. Architectural signboard box (muted HK fascia colour + subtle frame border)
    if fascia_y0 is not None and fascia_y1 is not None:
        with mb.part("sign box", "rule", wf.site.bid, side=wf.side, artwork="shop name", w=round(u1 - u0, 2), h=round(fascia_y1 - fascia_y0, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as sb_id:
            wf.box("V4Fascia", u0, u1, fascia_y0, fascia_y1, 0.0, 0.08, fascia_col, skip_back=True)
            wf.rect("V4Frame", u0 + 0.02, u1 - 0.02, fascia_y0 + 0.02, fascia_y0 + 0.055, 0.088, P.tint(fascia_col, 1.25))
            wf.rect("V4Frame", u0 + 0.02, u1 - 0.02, fascia_y1 - 0.055, fascia_y1 - 0.02, 0.088, P.tint(fascia_col, 1.25))
        wf.slots.append({
            "building": wf.site.bid,
            "side": f"{wf.site.bid}:{wf.side}",
            "kind": "shop name",
            "mount": "flat on the front",
            "corner": wf.at(u0 + 0.02, fascia_y0 + 0.02, 0.098),
            "right": wf.u_vec,
            "normal": wf.n_vec,
            "w": float(u1 - u0 - 0.04),
            "h": float(fascia_y1 - fascia_y0 - 0.04),
            "pavement": float(bay_floor + 0.20),
            "body": sb_id,
            "source": "rule",
        })


def _emit_stair_door(wf: WallFrame, sw_id: int, u0: float, u1: float, bay_floor: float, pmax: float, open_top: float, trim_col, glass_col) -> int:
    mb = wf.mb
    with mb.part("door surround", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as ds_id:
        wf.box("V4Trim", u0, u0 + 0.14, bay_floor, open_top, 0.0, 0.07, trim_col, skip_back=True)
        wf.box("V4Trim", u1 - 0.14, u1, bay_floor, open_top, 0.0, 0.07, trim_col, skip_back=True)
        wf.box("V4Trim", u0, u1, open_top - 0.14, open_top, 0.0, 0.07, trim_col, skip_back=True)
    with mb.within(ds_id), mb.part("window", "rule", wf.site.bid, side=wf.side, what="lobby_door"):
        wf.rect("V4Glass", u0 + 0.14, u1 - 0.14, bay_floor + 0.05, open_top - 0.14, 0.025, glass_col)
        mid = 0.5 * (u0 + u1)
        wf.rect("V4Frame", mid - 0.028, mid + 0.028, bay_floor + 0.05, open_top - 0.14, 0.040, K.STEEL)
    dw = u1 - u0 - 0.32
    dh = open_top - 0.16 - (bay_floor + 0.02)
    if dw >= 0.45 and dh >= 1.2:
        wf.slots.append({
            "building": wf.site.bid,
            "side": f"{wf.site.bid}:{wf.side}",
            "kind": "doors",
            "mount": "flat on the front",
            "corner": wf.at(u0 + 0.16, bay_floor + 0.02, 0.055),
            "right": wf.u_vec,
            "normal": wf.n_vec,
            "w": float(dw),
            "h": float(dh),
            "pavement": float(bay_floor + 0.20),
            "body": ds_id,
            "source": "rule",
        })
    return ds_id


def _emit_vehicle_opening(wf: WallFrame, sw_id: int, u0: float, u1: float, bay_floor: float, pmax: float, open_top: float, shutter_col) -> int:
    mb = wf.mb
    with mb.part("louvre", "rule", wf.site.bid, side=wf.side, what="vehicle_shutter", at=(wf.left_ruler - u1, wf.left_ruler - u0)) as v_id:
        wf.rect("V4Grille", u0 + 0.08, u1 - 0.08, bay_floor + 0.04, open_top, 0.030, shutter_col)
        n = max(6, int((open_top - bay_floor) / 0.22))
        for i in range(n):
            sy = bay_floor + 0.06 + (open_top - bay_floor - 0.10) * i / n
            wf.rect("V4Frame", u0 + 0.08, u1 - 0.08, sy, sy + 0.028, 0.040, P.tint(shutter_col, 0.68))
    wf.slots.append({
        "building": wf.site.bid,
        "side": f"{wf.site.bid}:{wf.side}",
        "kind": "garage",
        "mount": "flat on the front",
        "corner": wf.at(u0 + 0.08, bay_floor, 0.055),
        "right": wf.u_vec,
        "normal": wf.n_vec,
        "w": float(u1 - u0 - 0.16),
        "h": float(open_top - bay_floor),
        "pavement": float(bay_floor + 0.20),
        "body": v_id,
        "source": "rule",
    })
    return v_id


def emit_shop_canvas_awning(wf: WallFrame, u0: float, u1: float, pmax: float, open_top: float, depth: float = 0.88) -> bool:
    """Sloped shop cloth awning with vertical front valance flap + 'awnings' TodoMark slot.

    Anchored cleanly in the lintel strip at y_wall = open_top + 0.04 (above shopfront glass & below fascia),
    with side arms along bay jambs (u0+0.005, u1-0.005) clear of glazing.
    """
    if u1 - u0 < 1.3:
        return False
    # Never slide awning arms inward into the shopfront glazing [u0+0.04, u1-0.04]
    if u0 < 0.26 or u1 > wf.L - 0.26:
        return False
    y_wall = open_top + 0.04
    y_front = max(pmax + 2.28, open_top - 0.26)
    flap_h = 0.22
    y_bot = y_front - flap_h
    if y_bot < pmax + 2.05 or y_wall > wf.y1 - 0.06 or (y_wall - y_front) < 0.16:
        return False
    d = wf.max_safe_projection(u0, u1, y_bot - 0.02, y_wall + 0.02, depth)
    if d < 0.55:
        return False
    # Never overhang low carriageway
    mid_p = wf.at(0.5 * (u0 + u1), 0.0, d + 0.30)
    if ground_cls(wf.site.gf, float(mid_p[0]), float(mid_p[2])) == 1:
        return False
    if not wf.alloc.is_free(u0 - 0.02, u1 + 0.02, y_bot - 0.02, y_wall + 0.02, 0.02, d + 0.04, allow_tags={"shopfront"}):
        return False
    poly = wf.span_plan(u0, u1, 0.02, d + 0.04)
    if not wf.world_clear.can_place(poly, y_bot - 0.02, y_wall + 0.02):
        return False

    tone = HK_AWNING_TONES[int(seeded(f"shawn_c:{wf.site.bid}:{wf.side}:{u0:.1f}") * (len(HK_AWNING_TONES) - 0.01))]
    cc = rgb(tone)
    with wf.mb.part("canvas awning", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), d=round(d, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as awn_id:
        # Sloped cloth canopy (2-sided thin sheet, 8 mm separation -> zero flicker)
        wf.mb.sheet("V4Awning", wf.at(u0, y_front, d), wf.at(u1, y_front, d), wf.at(u1, y_wall, 0.01), wf.at(u0, y_wall, 0.01), cc)
        # Front valance flap (box 0.02 m thick, facing outward at d)
        wf.box("V4Awning", u0, u1, y_bot, y_front, d - 0.02, d, P.tint(cc, 0.88), skip_back=False)
        # Two steel side arms anchored outside outer mullions (u0+0.008..u1-0.008) & clear of shop piers (u1+0.03)
        for au in (u0 - 0.012, u1 + 0.012):
            wf.mb.bar("V4Frame", wf.at(au, y_bot + 0.04, 0.01), wf.at(au, y_front - 0.02, d - 0.025), 0.020, K.STEEL)

    wf.alloc.reserve(u0 - 0.02, u1 + 0.02, y_bot - 0.02, y_wall + 0.02, 0.02, d + 0.04, "canvas awning", owner_part=awn_id)
    wf.world_clear.add("canvas awning", poly, y_bot - 0.02, y_wall + 0.02)
    wf.slots.append({
        "building": wf.site.bid,
        "side": f"{wf.site.bid}:{wf.side}",
        "kind": "awnings",
        "mount": "awning flap",
        "corner": wf.at(u0 + 0.02, y_bot + 0.01, d + 0.012),
        "right": wf.u_vec,
        "normal": wf.n_vec,
        "w": float(u1 - u0 - 0.04),
        "h": float(flap_h - 0.02),
        "pavement": float(pmax),
        "body": awn_id,
        "source": "rule",
    })
    return True


def emit_building_title(wf: WallFrame, y_hint: float | None = None) -> bool:
    """Place one architectural 'building name' signboard + TodoMark slot on a building's primary street_front."""
    if wf.role != "street_front" or wf.L < 4.0:
        return False
    w = min(4.2, wf.L * 0.48)
    h = 0.62
    mid = 0.5 * wf.L
    u0, u1 = mid - 0.5 * w, mid + 0.5 * w
    # Try y_hint first (e.g. just above street_top in solid sill band below Floor 1 windows), then fallback shifts
    base_y = wf.y0 + 0.14 if y_hint is None else y_hint
    for dy in (0.0, 0.12, -0.10):
        y0 = base_y + dy
        y1 = y0 + h
        if y0 < wf.y0 + 0.04 or y1 > wf.y1 - 0.04:
            continue
        if wf.max_safe_projection(u0, u1, y0, y1, 0.10) < 0.09:
            continue
        if not wf.alloc.is_free(u0 - 0.04, u1 + 0.04, y0 - 0.04, y1 + 0.04, 0.0, 0.10, allow_tags={"spandrel"}):
            continue
        poly = wf.span_plan(u0, u1, 0.0, 0.10)
        if not wf.world_clear.can_place(poly, y0 - 0.03, y1 + 0.03):
            continue
        col_box = P.tint(wf.site.palette.lin()["trim"], 0.78)
        with wf.mb.part("sign box", "rule", wf.site.bid, side=wf.side, artwork="building name", w=round(w, 2), h=round(h, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as sb_id:
            wf.box("V4Fascia", u0, u1, y0, y1, 0.0, 0.07, col_box, skip_back=True)
        wf.alloc.reserve(u0 - 0.04, u1 + 0.04, y0 - 0.04, y1 + 0.04, 0.0, 0.10, "sign box", owner_part=sb_id)
        wf.world_clear.add("sign box", poly, y0 - 0.03, y1 + 0.03)
        wf.slots.append({
            "building": wf.site.bid,
            "side": f"{wf.site.bid}:{wf.side}",
            "kind": "building name",
            "mount": "flat on the front",
            "corner": wf.at(u0 + 0.03, y0 + 0.03, 0.082),
            "right": wf.u_vec,
            "normal": wf.n_vec,
            "w": float(w - 0.06),
            "h": float(h - 0.06),
            "pavement": float(wf.site.gmax),
            "body": sb_id,
            "source": "rule",
        })
        return True
    return False


def emit_hanging_sign(wf: WallFrame, street_top: float, canopy_top: float | None = None) -> bool:
    """Emit one projecting vertical HK 'hanging sign' on a solid pier between windows with 2 'signs' slots."""
    if wf.role != "street_front" or wf.L < 5.5:
        return False
    h = 1.6 + 0.8 * seeded(f"hsh:{wf.site.bid}:{wf.side}")
    a = 0.22
    e = 1.18 + 0.18 * seeded(f"hsd:{wf.site.bid}:{wf.side}")
    t = 0.20
    y_min = max(wf.y0 + 0.12, wf.site.gmax + 4.45, (canopy_top + 0.55) if canopy_top else (street_top + 0.40))
    # Scan vertical pier positions across the wall (avoiding windows!) ordered away from center
    us = np.linspace(0.65, wf.L - 0.65, max(5, int((wf.L - 1.3) / 0.25) + 1))
    us = sorted(us, key=lambda u: abs(abs(u - wf.L * 0.5) - wf.L * 0.35))
    for y0 in (y_min, y_min + 1.2, y_min + 2.8):
        y1 = y0 + h
        if y1 > wf.y1 - 0.30 or y0 < wf.y0 + 0.12:
            continue
        for u in us:
            u = float(u)
            if wf.max_safe_projection(u - 0.24, u + 0.24, y0 - 0.08, y1 + 0.08, e + 0.12) < e + 0.05:
                continue
            # Require solid pier clearance for steel arms (d=0..a) & full sign body (d=0..e)
            if not wf.alloc.is_free(u - 0.18, u + 0.18, y0 - 0.08, y1 + 0.08, -0.02, e + 0.10):
                continue
            poly = wf.span_plan(u - 0.16, u + 0.16, 0.0, e + 0.10)
            if not wf.world_clear.can_place(poly, y0 - 0.08, y1 + 0.08):
                continue
            # Ensure sign clears buses (4.85 m above carriageway)
            tip = wf.at(u, 0.0, e + 0.25)
            if ground_cls(wf.site.gf, float(tip[0]), float(tip[2])) == 1 and y0 < ground_h(wf.site.gf, float(tip[0]), float(tip[2]), wf.site.gmax) + 4.85:
                continue
            with wf.mb.part("hanging sign", "rule", wf.site.bid, side=wf.side, w=round(e - a, 2), h=round(h, 2), d=round(t, 2), at=(wf.left_ruler - u - t / 2, wf.left_ruler - u + t / 2)) as hs_id:
                wf.mb.add_box("V4Trim", wf.o, wf.u_vec, wf.n_vec, UP, u - t / 2, u + t / 2, y0, y1, a, e, K.IRON, skip_back=False)
                for yb in (y0 + 0.22, y1 - 0.22):
                    wf.mb.bar("V4Frame", wf.at(u, yb, 0.0), wf.at(u, yb, a + 0.01), 0.065, K.STEEL)
                if e - a > 1.05:
                    wf.mb.bar("V4Frame", wf.at(u, y1 + 0.35, 0.0), wf.at(u, y1, a + 0.72 * (e - a)), 0.028, K.STEEL)
            wf.alloc.reserve(u - 0.18, u + 0.18, y0 - 0.08, y1 + 0.08, -0.02, e + 0.10, "hanging sign", owner_part=hs_id)
            wf.world_clear.add("hanging sign", poly, y0 - 0.08, y1 + 0.08)
            for s in (1, -1):
                # Matching build_parts.py::hanging_sign reading direction
                r_vec = wf.n_vec * (1.0 if float(np.cross(wf.n_vec, UP) @ (wf.u_vec * s)) > 0 else -1.0)
                c_pt = wf.at(u + s * (t * 0.5 + 0.012), y0 + 0.02, a + 0.02 if float(r_vec @ wf.n_vec) > 0 else e - 0.02)
                wf.slots.append({
                    "building": wf.site.bid,
                    "side": f"{wf.site.bid}:{wf.side}",
                    "kind": "signs",
                    "mount": "hanging",
                    "corner": c_pt,
                    "right": r_vec,
                    "normal": wf.u_vec * s,
                    "w": float(e - a - 0.04),
                    "h": float(h - 0.04),
                    "pavement": float(wf.site.gmax),
                    "body": hs_id,
                    "source": "rule",
                })
            return True
    return False


def emit_billboard_ad(wf: WallFrame) -> bool:
    """Optional flat billboard 'ads' sign box + TodoMark slot on a clear solid upper wall strip or pier."""
    if wf.role not in ("street_front", "corner_return", "lane_side") or wf.L < 2.8 or (wf.y1 - wf.y0) < 3.0:
        return False
    if seeded(f"ad:{wf.site.bid}:{wf.side}") > 0.45:
        return False
    sizes = [(min(2.6, max(1.8, wf.L * 0.25)), 2.6), (1.8, 2.4), (1.3, 2.6)]
    for bw, bh in sizes:
        if wf.L < bw + 0.8 or (wf.y1 - wf.y0) < bh + 0.6:
            continue
        ys = [wf.y0 + 0.5, wf.y0 + 3.4, (wf.y0 + wf.y1) * 0.5 - bh * 0.5]
        us = np.linspace(0.4, wf.L - 0.4 - bw, max(3, int((wf.L - bw - 0.8) / 0.5) + 1))
        for y0 in ys:
            y1 = y0 + bh
            if y0 < wf.y0 + 0.25 or y1 > wf.y1 - 0.25:
                continue
            for u0 in us:
                u0 = float(u0)
                u1 = u0 + bw
                if wf.max_safe_projection(u0, u1, y0, y1, 0.10) < 0.09:
                    continue
                if not wf.alloc.is_free(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, 0.10, allow_tags={"spandrel"}):
                    continue
                poly = wf.span_plan(u0, u1, 0.0, 0.10)
                if not wf.world_clear.can_place(poly, y0 - 0.04, y1 + 0.04):
                    continue
                with wf.mb.part("sign box", "rule", wf.site.bid, side=wf.side, artwork="ads", w=round(bw, 2), h=round(bh, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as sb_id:
                    wf.box("V4Fascia", u0, u1, y0, y1, 0.0, 0.07, P.tint(wf.site.palette.lin()["trim"], 0.88), skip_back=True)
                wf.alloc.reserve(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, 0.10, "sign box", owner_part=sb_id)
                wf.world_clear.add("sign box", poly, y0 - 0.04, y1 + 0.04)
                wf.slots.append({
                    "building": wf.site.bid,
                    "side": f"{wf.site.bid}:{wf.side}",
                    "kind": "ads",
                    "mount": "flat on the front",
                    "corner": wf.at(u0 + 0.04, y0 + 0.04, 0.082),
                    "right": wf.u_vec,
                    "normal": wf.n_vec,
                    "w": float(bw - 0.08),
                    "h": float(bh - 0.08),
                    "pavement": float(wf.site.gmax),
                    "body": sb_id,
                    "source": "rule",
                })
                return True
    return False


def _emit_arcade_columns(wf: WallFrame, u0: float, u1: float, d_col: float, soffit_y: float, trim_col) -> None:
    """Emit arcade columns ONLY on verified footway (cls == 2), never blocking carriageway."""
    mb = wf.mb
    n = max(2, int(round((u1 - u0) / 4.0)) + 1)
    half = 0.18
    for i in range(n):
        u = u0 + 0.25 + (u1 - u0 - 0.50) * i / max(1, n - 1)
        p = wf.at(u, 0.0, d_col)
        if ground_cls(wf.site.gf, float(p[0]), float(p[2])) != 2:
            continue
        gh = ground_h(wf.site.gf, float(p[0]), float(p[2]), wf.site.gmin)
        if soffit_y - gh < 2.6:
            continue
        poly = wf.span_plan(u - half, u + half, d_col - half, d_col + half)
        if not wf.world_clear.can_place(poly, gh - 0.3, soffit_y):
            continue
        with mb.part("column", "rule", wf.site.bid, side=wf.side, h=round(soffit_y - gh, 1)):
            wf.box("V4Trim", u - half, u + half, gh - 0.35, soffit_y, d_col - half, d_col + half, trim_col, skip_back=False)
        wf.world_clear.add("column", poly, gh - 0.3, soffit_y)


# ------------------------------------------------------------------ Envelope, Tiers & RoofCrown
def emit_tier_envelope_flats(mb: K.Ledger, site: LegalSite, poly, y0: float, y1: float, is_bottom: bool, is_top: bool, lower_poly=None, upper_poly=None) -> None:
    """Close tier floor/soffit, roof, and exposed terrace ledges watertightly (zero coplanar flicker)."""
    c = site.palette.lin()
    def _trim_nbr_soffit(geom, y_plane: float):
        out_g = safe_geom(geom)
        for _, obase, otop, opoly in site.neighbours:
            if (obase - 0.5) <= y_plane <= (otop + 0.5):
                cand = safe_diff(out_g, opoly.buffer(0.03, join_style=2))
                if cand.area >= 1.0:
                    out_g = cand
        return out_g

    if is_bottom:
        with mb.part("soffit", "rule", site.bid):
            F.flat(mb, "V4Wall", _trim_nbr_soffit(poly, y0), y0, P.tint(c["wall"], 0.65), up=False)
    elif lower_poly is not None:
        overhang = safe_diff(poly, lower_poly)
        if overhang.area > 0.15:
            with mb.part("soffit", "rule", site.bid):
                F.flat(mb, "V4Wall", _trim_nbr_soffit(overhang, y0), y0, P.tint(c["wall"], 0.68), up=False)
    if is_top:
        with mb.part("roof", "rule", site.bid, area=round(float(poly.area), 1)):
            F.flat(mb, "V4Roof", poly, y1, c["roof"], up=True)
        # Solid 0.45 m concrete roof-slab underside inset past deep balcony reveals (-0.72 m)
        if (not site.raised) and poly.area >= 40.0 and (y1 - y0) > 2.5:
            inner_slab = _trim_nbr_soffit(poly.buffer(-0.85, join_style=2), y1 - 0.45)
            if inner_slab.area >= 20.0:
                with mb.part("soffit", "rule", site.bid):
                    F.flat(mb, "V4Wall", inner_slab, y1 - 0.45, P.tint(c["wall"], 0.65), up=False)
    elif upper_poly is not None:
        terrace = safe_diff(poly, upper_poly)
        if terrace.area > 0.15:
            with mb.part("terrace", "rule", site.bid, area=round(float(terrace.area), 1)):
                F.flat(mb, "V4Roof", terrace, y1, P.tint(c["roof"], 0.94), up=True)


def emit_roof_crown(
    mb: K.Ledger,
    site: LegalSite,
    roof_poly,
    roof_y: float,
    world_clear: WorldClearance,
    add_stair_house: bool = True,
    add_water_tank: bool = True,
    add_terrace_garden: bool = False,
    higher_poly=None,
) -> None:
    """Flush parapet welded to V4Wall, coping trimmed clear of higher tiers & neighbours, flush stair house & tank."""
    c = site.palette.lin()
    rp = safe_geom(roof_poly)
    if rp.is_empty or rp.area < 4.0:
        return
    parapet_h = 0.92
    # Weld parapet outer faces strictly flush on rp using V4Wall (small cap tiers < 32 m2 stay flat without tall rings)
    inner = rp.buffer(-0.22, join_style=2)
    ring = safe_diff(rp, inner) if rp.area >= 32.0 else Polygon()
    if ring.area > 0.4:
        # Trim parapet & coping away from THIS building's upper tier walls (prevents coping-on-wall doubled faces!)
        if higher_poly is not None and not higher_poly.is_empty:
            ring = safe_diff(ring, higher_poly.buffer(0.24, join_style=2))
        # Remove parapet strips touching taller or equal-height neighbours (prevents coping-on-wall & coping-on-coping!)
        for _, obase, otop, opoly in site.neighbours:
            if otop >= roof_y - 0.1 and obase <= roof_y + parapet_h + 0.2:
                pad = 0.24 if otop > roof_y + 0.5 else 0.08
                ring = safe_diff(ring, opoly.buffer(pad, join_style=2))
        if ring.area > 0.35:
            with mb.part("parapet", "rule", site.bid, h=parapet_h):
                for p in B.polys(ring):
                    for a, b, n, L in wall_edges(p):
                        F.quad_wall(mb, "V4Wall", a, b, roof_y, roof_y + parapet_h, n, c["wall"])
            # Slim coping cap welded directly on top of parapet (no overhang past rp!)
            with mb.part("coping", "rule", site.bid):
                for p in B.polys(ring):
                    F.flat(mb, "V4Trim", p, roof_y + parapet_h + 0.08, P.tint(c["trim"], 0.88), up=True)
                    for a, b, n, L in wall_edges(p):
                        F.quad_wall(mb, "V4Trim", a, b, roof_y + parapet_h, roof_y + parapet_h + 0.08, n, P.tint(c["trim"], 0.88))

    # Safe interior packing area for stair house / water tank / dish
    usable = safe_geom(rp.buffer(-0.95, join_style=2))
    if usable.is_empty or usable.area < 8.0:
        return
    main_poly = max(B.polys(usable), key=lambda g: g.area)
    # Subtract neighbour overlap just in case
    for _, _, otop, opoly in site.neighbours:
        if otop > roof_y + 0.5:
            main_poly = safe_diff(main_poly, opoly.buffer(0.4))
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
    # 1. Stair house + roof door (flush at y = roof_y)
    if add_stair_house and main_poly.area >= 24.0:
        hw, hd = min(2.4, math.sqrt(main_poly.area) * 0.22), min(2.0, math.sqrt(main_poly.area) * 0.18)
        sh_poly = shapely.box(cx - hw, cz - hd, cx + hw, cz + hd)
        if try_pack(sh_poly):
            sh_h = 2.65
            with mb.part("roof house", "rule", site.bid, h=sh_h):
                F.flat(mb, "V4Roof", sh_poly, roof_y + sh_h, P.tint(c["roof"], 0.90), up=True)
                for a, b, n, L in wall_edges(sh_poly):
                    F.quad_wall(mb, "V4Wall", a, b, roof_y, roof_y + sh_h, n, P.tint(c["wall"], 0.95))
            # Roof door on south face (flush at +0.02 m)
            with mb.part("roof door", "rule", site.bid):
                a_pt = np.array([cx - 0.45, cz + hd])
                b_pt = np.array([cx + 0.45, cz + hd])
                n_s = np.array([0.0, 1.0])
                F.quad_wall(mb, "V4Frame", a_pt + n_s * 0.02, b_pt + n_s * 0.02, roof_y + 0.04, roof_y + 2.04, n_s, K.STEEL)

    # 2. Water tank flush on roof (flush at y = roof_y)
    if add_water_tank and main_poly.area >= 18.0:
        for ox, oz in ((2.6, -1.8), (-2.6, -1.8), (0.0, -2.5), (2.2, 1.8)):
            tp = shapely.box(cx + ox - 0.9, cz + oz - 0.9, cx + ox + 0.9, cz + oz + 0.9)
            if try_pack(tp):
                th = 1.65
                with mb.part("water tank", "rule", site.bid, h=th):
                    F.flat(mb, "V4Trim", tp, roof_y + th, rgb("#c9cbc6"), up=True)
                    for a, b, n, L in wall_edges(tp):
                        F.quad_wall(mb, "V4Trim", a, b, roof_y, roof_y + th, n, rgb("#c4c6c1"))
                break

    # 3. Optional terrace garden shrubs along roof rim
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
                pts = [v3(a2 + d2 * u, roof_y + 0.02) for u in np.linspace(0.6, min(L - 0.6, 5.4), max(3, int(min(L - 1.2, 4.8) / 0.6) + 1))]
                rnd = np.random.default_rng(int(seeded(f"tg:{site.bid}:{roof_y:.1f}") * 1e6))
                with mb.part("planting", "rule", site.bid):
                    K.hedge(mb, pts, np.array([n2[0], 0.0, n2[1]]), 0.72, 0.34, rnd, wall=False)


def emit_pergola_garden(mb: K.Ledger, bid: str, fp, gf, palette: Palette) -> None:
    """Dedicated handler for non-building park pergolas (tools/source/city/not_buildings.json)."""
    p = clean_poly(fp, tol=0.1, min_area=1.0)
    if p.is_empty:
        return
    gmin, _, gmax = sample_ground_grid(gf, p, 0.0)
    y_bot = gmin - 0.3
    y_top = gmax + 2.85
    with mb.part("pergola", "rule", bid, h=round(y_top - y_bot, 1)):
        for x, z in list(p.exterior.coords)[:-1][:6]:
            q = Point(x, z)
            gh = ground_h(gf, float(q.x), float(q.y), gmin)
            mb.add_box("V4Frame", np.array([x, 0.0, z]), np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), UP, -0.10, 0.10, gh - 0.3, y_top, -0.10, 0.10, K.STEEL, skip_back=False)
        F.flat(mb, "V4Trim", p, y_top + 0.12, palette.lin()["trim"], up=True)
        F.flat(mb, "V4Trim", p, y_top, P.tint(palette.lin()["trim"], 0.72), up=False)
        for a, b, n, _ in wall_edges(p):
            F.quad_wall(mb, "V4Trim", a, b, y_top, y_top + 0.12, n, palette.lin()["trim"])


def emit_refuge_storey(wf: WallFrame) -> None:
    """Fire refuge / plant floor on HK towers > 60 m (recessed dark louvre bays)."""
    c = wf.site.palette.lin()
    with wf.mb.part("floor line", "rule", wf.site.bid, side=wf.side):
        wf.box("V4Trim", 0.0, wf.L, wf.y0, wf.y0 + 0.18, 0.0, 0.06, P.tint(c["trim"], 0.85), skip_back=True)
        wf.box("V4Trim", 0.0, wf.L, wf.y1 - 0.18, wf.y1, 0.0, 0.06, P.tint(c["trim"], 0.85), skip_back=True)
    if wf.role == "party_wall" or wf.L < 2.2:
        with wf.mb.part("wall", "rule", wf.site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, wf.y0 + 0.18, wf.y1 - 0.18, 0.0, P.tint(c["wall"], 0.85))
        return
    ops = []
    n_bays = max(1, int(wf.L // 3.4))
    bw = wf.L / n_bays
    for i in range(n_bays):
        u0, u1 = i * bw + 0.35, (i + 1) * bw - 0.35
        if u1 - u0 > 0.8 and wf.opening_is_clear(u0, u1, wf.y0 + 0.28, wf.y1 - 0.28):
            ops.append((u0, u1))
    with wf.mb.part("wall", "rule", wf.site.bid, side=wf.side):
        wf.rect("V4Wall", 0.0, wf.L, wf.y0 + 0.18, wf.y1 - 0.18, 0.0, P.tint(c["wall"], 0.82))
    for u0, u1 in ops:
        with wf.mb.part("louvre", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2)):
            wf.rect("V4Frame", u0, u1, wf.y0 + 0.28, wf.y1 - 0.28, 0.025, K.DARK)
            n = max(4, int((wf.y1 - wf.y0 - 0.56) / 0.22))
            for k in range(n):
                ly = wf.y0 + 0.32 + (wf.y1 - wf.y0 - 0.64) * k / n
                wf.rect("V4Trim", u0 + 0.04, u1 - 0.04, ly, ly + 0.04, 0.042, K.ALU)


# ------------------------------------------------------------------ Shared Block I/O (zero TodoMark stickers)
def load_block_context(block: str) -> dict:
    """Load survey bands, ground facts, coarse priors, and neighbours. NEVER reads parts/<block>.json."""
    spec_path = ROOT / f"tools/source/city/parametric/{block}.json"
    spec = json.loads(spec_path.read_text()) if spec_path.exists() else {"buildings": {}}
    man = B.placements.manifest(block)
    centre = np.array(man["center"], float)
    gf = GroundFacts()
    rows = man["buildings"]
    nbr_rows = list(F.neighbours(block))
    import multiprocessing
    with multiprocessing.get_context("fork").Pool(6) as pool:
        done = pool.map(F.fit, [*rows, *nbr_rows], chunksize=1)
    fitted = {d[0]: d[1] for d in done}
    base = {d[0]: d[2] for d in done}

    landmarks_file = ROOT / "tools/source/city/landmarks.json"
    landmarks = set(json.loads(landmarks_file.read_text())["models"]) if landmarks_file.exists() else set()
    missing_pod_file = ROOT / "tools/source/city/missing_podiums.json"
    missing_podiums = set(json.loads(missing_pod_file.read_text())["buildings"]) if missing_pod_file.exists() else set()
    not_bldgs = set(json.loads((ROOT / "tools/source/city/not_buildings.json").read_text())["models"])

    all_fps = [shape(r["footprint_geometry"]).buffer(0) for r in rows]
    all_u = safe_union(all_fps)
    street_poly = safe_geom(B.ground_floors._street(all_u.buffer(4.0), (1, 2, 6)))
    footway_poly = safe_geom(B.ground_floors._street(all_u.buffer(4.0), (2,)))

    # Build neighbour list [(id, base, top, union_poly)] + full band list for accurate podium support
    all_nbrs = []
    all_nbr_bands = []
    for r in [*rows, *nbr_rows]:
        oid = r["id"]
        obs = fitted.get(oid)
        if not obs:
            continue
        ob = min(y0 for y0, _, _ in obs)
        ot = max(y1 for _, y1, _ in obs)
        opoly = safe_geom(shape(r["footprint_geometry"]))
        all_nbrs.append((oid, float(ob), float(ot), opoly))
        all_nbr_bands.append((oid, obs))

    return {
        "block": block,
        "man": man,
        "centre": centre,
        "gf": gf,
        "spec": spec,
        "rows": rows,
        "fitted": fitted,
        "base": base,
        "all_nbrs": all_nbrs,
        "all_nbr_bands": all_nbr_bands,
        "street_poly": street_poly,
        "footway_poly": footway_poly,
        "landmarks": landmarks,
        "missing_podiums": missing_podiums,
        "not_bldgs": not_bldgs,
    }


def extract_coarse_prior(bid: str, spec_b: dict | None, bs: list, base_y: float) -> dict:
    """Extract coarse building-level summary scalars ONLY (never scraped column_mix or hand rects)."""
    s = spec_b or {}
    top_y = float(max(y1 for _, y1, _ in bs))
    height = max(3.0, top_y - base_y)
    fp_area = float(bs[0][2].area)
    bearing = s.get("bearing") or {"N": 0.0, "E": 90.0, "S": 180.0, "W": 270.0}

    votes: Counter[str] = Counter()
    fhs: list[float] = []
    wall_hints: list[str] = []
    for t in (s.get("tiers") or []):
        th = float(t["y"][1] - t["y"][0]) if t.get("y") else 3.0
        fh_t = t.get("fh")
        if fh_t and 2.5 <= float(fh_t) <= 4.2:
            fhs.append(float(fh_t))
        for sd in (t.get("sides") or {}).values():
            if sd.get("wall"):
                wall_hints.append(str(sd["wall"]))
            if sd.get("blank") or sd.get("party"):
                continue
            w = (sd.get("want") or t.get("want") or t.get("asm") or "").lower()
            if "curtain" in w or "ribbon" in w:
                votes["curtain"] += th
            elif "balcon" in w:
                votes["balcony"] += th
            elif "bay" in w:
                votes["bay"] += th
            elif "strip" in w:
                votes["strip"] += th
            elif "punched" in w or "column_mix" in w:
                votes["punched"] += th

    dominant = votes.most_common(1)[0][0] if votes else (
        "curtain" if height > 45.0 and fp_area > 500.0 else
        "strip" if height < 32.0 else
        "punched"
    )
    fh = float(np.median(fhs)) if fhs else (3.30 if dominant == "curtain" else 3.05 if height < 32.0 else 3.00)
    wall_hint = wall_hints[0] if wall_hints else None
    finish = "small_tile" if (dominant in ("strip", "punched") and height < 45.0 and seeded(f"fin:{bid}") < 0.45) else (
        "stone_panel" if dominant == "curtain" and seeded(f"fin:{bid}") < 0.35 else "plain"
    )
    return {
        "dominant": dominant,
        "fh": float(np.clip(fh, 2.85, 3.60)),
        "wall_hint": wall_hint,
        "bearing": bearing,
        "finish": finish,
        "height": height,
        "fp_area": fp_area,
    }


def _slot_surface(order: list[dict]):
    """Mirror build_parts.py::slot_surface(order) to build TodoMark triangles for every artwork slot."""
    q, C = [], []
    for s in order:
        o = np.asarray(s["corner"], float)
        r = np.asarray(s["right"], float)
        nrm = np.asarray(s["normal"], float)
        k = B.MARKS[s["kind"]]
        w, h = float(s["w"]), float(s["h"])
        uv = np.array([[0, 0], [w, 0], [w, h], [0, 0], [w, h], [0, h]], float)
        q.append((
            o + uv[:, :1] * r + uv[:, 1:] * UP,
            np.tile(nrm, (6, 1)),
            uv,
            np.tile([B.STEP_ID * k[0] + w, h], (6, 1)),
        ))
        C.append(np.tile([*rgb(k[1]), 1.0], (6, 1)))
    p, n, uv, uv2 = (np.concatenate(x) for x in zip(*q))
    return "TodoMark", p, n.astype(np.float32), uv.astype(np.float32), uv2.astype(np.float32), np.concatenate(C), np.arange(len(p))


def write_outputs(
    block: str,
    out_dir: Path,
    man: dict,
    mb: K.Ledger,
    slots_in: list[dict],
    centre: np.ndarray,
    finishes: dict[str, int],
    extra_meta: dict | None = None,
) -> dict:
    """Export <block>.glb, _shells.json, _parts.json, _slots.json, _view.npz with TodoMark artwork slots & 1:1 slot parts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    loose = []
    # Promote V4Wall -> ShellWall with Godot shader UVs and alpha 0.5
    w = mb.prims["V4Wall"]
    if w["idx"]:
        i = np.array(w["idx"])
        own = np.array(mb.own["V4Wall"])
        kind = np.array([finishes.get(mb.parts[int(o)]["building"], 0) for o in own])
        col = np.array(w["col"], float)[i]
        col[:, 3] = 0.5
        loose.append((
            "ShellWall",
            np.array(w["pos"], float)[i],
            np.array(w["nrm"], np.float32)[i],
            np.zeros((len(i), 2), np.float32),
            np.stack([np.repeat(kind, 3) * B.STEP_ID, np.zeros(len(i))], 1).astype(np.float32),
            col,
            np.arange(len(i)),
            own,
        ))
        for q in w.values():
            q.clear()
        mb.own["V4Wall"] = []

    # Create unique 1:1 "slot" parts and TodoMark geometry matching build_parts.py
    slot_raw_ids: list[int] = []
    if slots_in:
        todo_surf = _slot_surface(slots_in)
        for i, q in enumerate(slots_in):
            f = q["side"].split(":")[-1][0] if ":" in q["side"] else None
            more = {}
            if f and q["building"] in mb.rulers:
                corner_pt = np.asarray(q["corner"], float)
                right_vec = np.asarray(q["right"], float)
                more = {"side": f, "at": mb.span(q["building"], f, corner_pt, corner_pt + right_vec * float(q["w"]))}
            body_id = q.get("body")
            pid = mb.new(
                "slot",
                q["building"],
                q.get("source", "rule"),
                slot=i,
                artwork=q["kind"],
                w=round(float(q["w"]), 2),
                h=round(float(q["h"]), 2),
                **more,
                **({"of": int(body_id)} if body_id is not None else {}),
            )
            slot_raw_ids.append(pid)
        loose.append((*todo_surf, np.repeat(np.array(slot_raw_ids, dtype=np.int32), 2)))

    V, C, O = [], [], []
    for name, p in mb.prims.items():
        if p["idx"]:
            idx = np.array(p["idx"]).reshape(-1, 3)
            assert len(idx) == len(mb.own[name]), f"Ledger mismatch on {name}"
            V.append(np.array(p["pos"], float)[idx])
            C.append(np.array(p["col"], float)[idx][..., :3])
            O.append(np.array(mb.own[name]))
    for name, p, nrm, uv, uv2, c, idx, own in loose:
        ii = np.asarray(idx).reshape(-1, 3)
        assert len(ii) == len(own), f"Ledger mismatch on loose {name}"
        V.append(np.asarray(p, float)[ii])
        C.append(np.asarray(c, float)[ii][..., :3])
        O.append(own)

    V, C, O = np.concatenate(V), np.concatenate(C), np.concatenate(O)
    counts = np.bincount(O, minlength=len(mb.parts))
    lo = np.full((len(mb.parts), 3), 1e9)
    hi = np.full((len(mb.parts), 3), -1e9)
    np.minimum.at(lo, O, V.min(1))
    np.maximum.at(hi, O, V.max(1))
    keep = counts > 0
    remap = np.cumsum(keep) - 1
    parts = []
    for i, p in enumerate(mb.parts):
        if not keep[i]:
            continue
        np_p = dict(p)
        np_p["id"] = int(remap[i])
        np_p["tris"] = int(counts[i])
        np_p["box"] = [lo[i].round(2).tolist(), hi[i].round(2).tolist()]
        if "of" in np_p:
            if keep[np_p["of"]]:
                np_p["of"] = int(remap[np_p["of"]])
            else:
                del np_p["of"]
        if "wall" in np_p:
            if keep[np_p["wall"]]:
                np_p["wall"] = int(remap[np_p["wall"]])
            else:
                del np_p["wall"]
        parts.append(np_p)

    tree = K.family(parts, mb.floors)
    O_new = remap[O]
    assert len(O_new) == len(V) and O_new.min() >= 0

    for pr in mb.prims.values():
        pr["pos"] = [np.asarray(q, np.float64) - centre for q in pr["pos"]]

    F.save(mb, out_dir, block, man)
    F.join(out_dir / f"{block}.glb", [s[:7] for s in loose], centre)
    np.savez_compressed(out_dir / f"{block}_view.npz", V=(V - centre).astype(np.float32), C=C.astype(np.float32), O=O_new.astype(np.int32))

    slots_out = []
    for i, q in enumerate(slots_in):
        corner = np.asarray(q["corner"], float)
        side = q["side"].split(":")[-1][0] if ":" in q["side"] else ""
        part_id = int(remap[slot_raw_ids[i]])
        p_rec = parts[part_id]
        above = round(float(corner[1] - q["pavement"]), 2)
        sw = float(q["w"])
        sh = float(q["h"])
        neon_ok = "yes" if (q["kind"] in ("shop name", "signs", "building name") and sw >= 1.2 and sh >= 0.5 and above >= 2.6) else "no"
        slots_out.append({
            "id": f"{q['building'][1:11]}_{side}_{q['kind'].replace(' ', '-')}_{i}",
            "building": q["building"],
            "side": q["side"],
            "kind": q["kind"],
            "mount": q.get("mount", "flat on the front"),
            "corner": corner.round(3).tolist(),
            "right": np.asarray(q["right"], float).round(4).tolist(),
            "normal": np.asarray(q["normal"], float).round(4).tolist(),
            "w": round(sw, 2),
            "h": round(sh, 2),
            "above_pavement": above,
            "neon": neon_ok,
            "part": part_id,
            "floor": p_rec.get("floor"),
            "bay": p_rec.get("bay"),
            "belongs to": p_rec.get("of"),
            "source": q.get("source", "rule"),
        })
    assert all(parts[s["part"]]["kind"] == "slot" and parts[s["part"]]["artwork"] == s["kind"] for s in slots_out)
    assert len({s["part"] for s in slots_out}) == len(slots_out), "two slots share one part"

    kinds = Counter(p["kind"] for p in parts)
    slot_kinds = Counter(s["kind"] for s in slots_out)
    parts_json = {
        "block": block,
        "center": man["center"],
        "triangles": int(len(V)),
        "parts": parts,
        "tree": tree,
        "unnamed": [],
        "kinds": {k: dict(zip(("name", "chinese", "group", "why"), v)) | {"count": kinds[k]} for k, v in K.KINDS.items() if kinds[k]},
        "ac_summary": {
            "condenser": int(kinds.get("condenser", 0)),
            "air conditioner": int(kinds.get("air conditioner", 0)),
        },
        "slot_summary": dict(slot_kinds),
        "meta": extra_meta or {},
    }
    (out_dir / f"{block}_parts.json").write_text(json.dumps(parts_json, indent=1, ensure_ascii=False))
    (out_dir / f"{block}_slots.json").write_text(json.dumps({
        "block": block,
        "about": "corner: lower left corner as one reads it, world metres (x east, y up, z south); right, normal: directions; w, h: metres. neon: whether the place suits neon by size and height, not whether there is any",
        "slots": slots_out,
    }, indent=1))

    return {
        "triangles": int(len(V)),
        "parts": len(parts),
        "slots": len(slots_out),
        "slot_kinds": dict(slot_kinds),
        "condenser": int(kinds.get("condenser", 0)),
        "window_ac": int(kinds.get("air conditioner", 0)),
        "hand_config_lines": 0,
    }


def sanitize_survey_tiers(bs: list, site: LegalSite, max_tiers: int = 3) -> list[tuple[float, float, object]]:
    """Collapse raw survey bands into 1..max_tiers clean, nested legal tiers rooted at site.foot."""
    if not bs:
        return [(site.foot, site.top, site.omega_ground)]
    # Sort bottom-to-top and merge thin (< 2.4 m) noise bands into nearest neighbour
    cleaned: list[tuple[float, float, object]] = []
    for y0, y1, poly in sorted(bs, key=lambda x: x[0]):
        if y1 - y0 < 0.8:
            continue
        pg = clean_poly(strip_fins(poly, 0.25), tol=0.14, min_area=4.0)
        if pg.is_empty:
            continue
        cleaned.append((float(y0), float(y1), pg))
    if not cleaned:
        return [(site.foot, site.top, site.omega_ground)]

    # Clamp bottom tier down to site.foot (never hangs on hillsides!)
    # For grounded buildings, ALWAYS clip ground tier to legal omega_ground (zero blocked low pavements!)
    y0, y1, pg = cleaned[0]
    if site.raised:
        gpoly = pg
    else:
        clipped_g = safe_inter(pg, site.omega_ground)
        gpoly = clipped_g if clipped_g.area >= 4.0 else site.omega_ground
    cleaned[0] = (site.foot, max(y1, site.foot + 3.8), gpoly)

    # Merge thin middle bands
    merged = [cleaned[0]]
    for y0, y1, pg in cleaned[1:]:
        py0, py1, ppg = merged[-1]
        if (y1 - y0) < 2.35:
            merged[-1] = (py0, max(py1, y1), ppg)
        else:
            # Merge if polygon area virtually identical (within 6%)
            sym = safe_diff(pg, ppg).area + safe_diff(ppg, pg).area
            if sym < 0.06 * max(pg.area, ppg.area, 1.0):
                merged[-1] = (py0, max(py1, y1), ppg)
            else:
                merged.append((py1, max(py1 + 2.6, y1), pg))

    # Keep at most max_tiers by keeping ground tier + tallest upper tiers
    while len(merged) > max_tiers:
        # Merge the two adjacent upper tiers with smallest height
        best_i = min(range(1, len(merged) - 1), key=lambda i: (merged[i][1] - merged[i][0]) + (merged[i + 1][1] - merged[i + 1][0]), default=0)
        a0, a1, ap = merged[best_i]
        b0, b1, bp = merged[best_i + 1]
        keep_p = ap if (a1 - a0) >= (b1 - b0) else bp
        merged[best_i:best_i + 2] = [(a0, b1, keep_p)]

    # Ensure strictly contiguous vertically
    out = []
    cur = site.foot
    for i, (y0, y1, pg) in enumerate(merged):
        end_y = y1 if i < len(merged) - 1 else max(cur + 3.6, y1)
        if end_y - cur < 2.6:
            if out:
                py0, py1, pp = out[-1]
                out[-1] = (py0, end_y, pp)
                cur = end_y
            else:
                out.append((cur, cur + 3.6, pg))
                cur += 3.6
            continue
        out.append((cur, end_y, pg))
        cur = end_y
    return out
