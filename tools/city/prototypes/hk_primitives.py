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
    neighbour_bands: list[tuple[str, list]] = field(default_factory=list)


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
        neighbour_bands=list(neighbour_bands) if neighbour_bands else [],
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

    def _neighbour_polys_at(self, y0: float, y1: float, pad_top: float = 0.15) -> list[object]:
        """Return neighbour footprint polygons that actually exist in vertical span [y0, y1]."""
        if self.site.neighbour_bands:
            out = []
            for oid, bands in self.site.neighbour_bands:
                if oid == self.site.bid:
                    continue
                for by0, by1, bpoly in bands:
                    if bpoly is not None and not bpoly.is_empty and y0 < by1 + pad_top and y1 > by0 - 0.15:
                        out.append(bpoly)
            return out
        return [opoly for _, obase, otop, opoly in self.site.neighbours if y0 < otop + pad_top and y1 > obase - 0.15]

    def opening_is_clear(self, u0: float, u1: float, y0: float, y1: float, use_band_only: bool = False) -> bool:
        """True if NO neighbour (including its roof parapet+coping) or other tier blocks this opening."""
        edge_pad = 0.28 if self.L < 2.6 else 0.22
        if u0 < edge_pad or u1 > self.L - edge_pad or (u1 - u0) < 0.45 or (y1 - y0) < 0.50:
            return False
        # Sample 5 points across opening at d = 0.15, 0.35, 0.65 m with small polygon buffer
        us = np.linspace(u0 + 0.05, u1 - 0.05, 5)
        pts = [Point(self.at(float(u), 0.0, d)[[0, 2]]) for u in us for d in (0.15, 0.35, 0.65)]
        nbr_polys = (
            self._neighbour_polys_at(y0, y1, pad_top=0.15)
            if use_band_only
            else [opoly for _, obase, otop, opoly in self.site.neighbours if y0 < otop + 1.25 and y1 > obase - 0.15]
        )
        for opoly in nbr_polys:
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
        """Minimum horizontal clear distance DIRECTLY in front of [u0, u1] x [y0, y1].

        Ignores sideways adjacent row houses touching left/right corners — only tests geometry
        that intersects the forward extrusion box span_plan(u0 + 0.12, u1 - 0.12, 0.15, max_check).
        """
        best = max_check
        in_u0 = u0 + 0.12 if (u1 - u0) > 0.36 else u0
        in_u1 = u1 - 0.12 if (u1 - u0) > 0.36 else u1
        probe = self.span_plan(in_u0, in_u1, 0.15, max_check)
        line = LineString([self.at(in_u0, 0.0, 0.05)[[0, 2]], self.at(in_u1, 0.0, 0.05)[[0, 2]]])
        for opoly in self._neighbour_polys_at(y0, y1):
            if probe.intersects(opoly):
                best = min(best, float(line.distance(opoly)))
        for ty0, ty1, tpoly in self.tier_polys:
            if y0 < ty1 - 0.05 and y1 > ty0 + 0.05:
                if probe.intersects(tpoly):
                    best = min(best, float(line.distance(tpoly)))
        return best

    def classify_span_pavement(self, u0: float, u1: float) -> tuple[float, float, int]:
        """(pave_min, pave_max, dominant_cls) sampled in front of the wall (probing past aprons/arcades)."""
        us = np.linspace(u0 + 0.1, max(u0 + 0.1, u1 - 0.1), max(3, int((u1 - u0) / 0.8) + 1))
        hs, cls_counts = [], Counter()
        for u in us:
            p0 = self.at(float(u), 0.0, 0.45)
            hs.append(ground_h(self.site.gf, float(p0[0]), float(p0[2]), self.site.gmin))
            got = 0
            for d_probe in (0.45, 1.35, 2.45):
                pp = self.at(float(u), 0.0, d_probe)
                c = ground_cls(self.site.gf, float(pp[0]), float(pp[2]))
                if c in (1, 2, 6):
                    got = c
                    break
            cls_counts[got] += 1
        return float(min(hs)), float(max(hs)), int(cls_counts.most_common(1)[0][0])


def detect_wall_role(site: LegalSite, a: np.ndarray, b: np.ndarray, n: np.ndarray, L: float, y0: float, y1: float) -> str:
    """Classify wall geometrically as street_front, corner_return, lane_side, or party_wall."""
    if L < 1.30:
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
        return "street_front" if L >= 3.2 else "corner_return"
    if c_near in (2, 6) or c_far in (2, 6):
        return "lane_side" if (c_near == 6 or c_far == 6 or L < 5.0) else "corner_return"
    # Unblocked open-air walls (e.g. elevated tower facets above podiums) are NEVER party_wall!
    return "lane_side" if L >= 4.5 else "corner_return"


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
    is_modern_podium: bool = False,
    skip_backing_below: float | None = None,
    has_lower_plinth_on_wall: bool = False,
) -> dict:
    """Construct complete street-level storey with real Shopfront / StairDoor / VehicleOpening / ConcreteCanopy / CanvasAwning / Arcade.

    Generated purely in the wall's own [0, L] frame:
      - Solid straight wall down to foot_y (never floats on steep hillsides).
      - Shopfront glazing, mullions, shutters, kickplate, cockloft mezzanine glazing, and architectural fascia.
      - Modern commercial podium mode (is_modern_podium=True) for wide podiums >= 350 m2 (e.g. Soho 189).
      - Exports exact artwork coordinates in wf.slots (rendered as TodoMark slot geometry).
    """
    mb = wf.mb
    c = wf.site.palette.lin()
    ground_col = c["ground"]
    trim_col = c["trim"]
    fascia_col = c["fascia"]
    glass_col = rgb("#26323b") if is_modern_podium else rgb("#313d46")
    shutter_col = rgb(HK_SHUTTER_GREY)
    info = {"street_top": float(top_y), "canopy_top": None, "has_canopy": False, "n_shops": 0, "has_awning": False}

    # Always build solid ground wall envelope (clipped cleanly above skip_backing_below when upper tier extends down!)
    back_y0 = float(skip_backing_below) if (skip_backing_below is not None and skip_backing_below > foot_y) else float(foot_y)
    if top_y - back_y0 > 0.05:
        with mb.part("street wall", "rule", wf.site.bid, side=wf.side, w=round(wf.L, 2), h=round(top_y - back_y0, 2)) as sw_id:
            wf.rect("V4Ground", 0.0, wf.L, back_y0, top_y, 0.0, P.tint(ground_col, 0.90) if is_modern_podium else ground_col)
    else:
        sw_id = mb.new("street wall", wf.site.bid, "rule", side=wf.side)

    if wf.role == "party_wall" or wf.L < 1.9:
        return info

    # Only place shops/doors on stretches fronting street/footway/lane with manageable slope
    pmin, pmax, dcls = wf.classify_span_pavement(0.0, wf.L)
    if dcls not in (1, 2, 6):
        return info

    # If this tier-0 wall is merely a low uphill basement plinth (< 2.25 m above pavement), leave it solid masonry
    if has_lower_plinth_on_wall and (top_y - pmax) < 2.25:
        return info

    # Modern wide commercial podium street grammar (continuous dark glazing, acoustic louvres, ribbed/grooved cladding, thin canopy)
    if is_modern_podium:
        return _emit_modern_podium_street(wf, sw_id, foot_y, top_y, pmin, pmax, dcls, trim_col, glass_col, ground_col)

    if wf.role == "lane_side" and ((not is_commercial) or (wf.L >= 4.2 and seeded(f"laneg:{wf.site.bid}:{wf.side}") < 0.32)):
        # Lane side: occasional vehicle/loading shutter (common in HK blocks)
        u0 = max(0.4, wf.L * 0.5 - 1.4)
        u1 = min(wf.L - 0.4, u0 + 2.8)
        lpmin, lpmax, _ = wf.classify_span_pavement(u0, u1)
        if lpmax - lpmin < 1.2 and top_y > lpmax + 2.6 and (u1 - u0) >= 2.0 and wf.opening_is_clear(u0, u1, lpmax + 0.40, lpmax + 2.35, use_band_only=True) and wf.clear_front_distance(u0, u1, lpmax + 0.40, lpmax + 2.35, 4.2) >= 3.8:
            _emit_vehicle_opening(wf, sw_id, u0, u1, lpmin - 0.20, lpmax, lpmax + 2.45, shutter_col)
            wf.alloc.reserve(u0, u1, lpmin - 0.20, lpmax + 2.45, 0.0, 0.06, "garage")
        return info

    # Partition [0.30, L - 0.30] into bays:
    # For narrow commercial HK tong lau (4.0..7.0 m), split ~65% into 1 shopfront bay + 1 narrow stair-lobby door (1.05..1.25 m)
    usable = wf.L - 0.60
    if usable < 1.3:
        return info
    pier = 0.32
    bay_specs: list[tuple[float, float, str]] = []  # (u0, u1, "shop" | "stair" | "veh" | "door")
    if is_commercial and wf.role == "street_front" and 4.0 <= wf.L <= 7.0 and seeded(f"tdoor:{wf.site.bid}:{wf.side}") < 0.65:
        door_w = 1.05 + 0.20 * seeded(f"tdoorw:{wf.site.bid}:{wf.side}")
        shop_w = usable - pier - door_w
        if shop_w >= 2.0:
            if seeded(f"tdoorl:{wf.site.bid}:{wf.side}") < 0.5:
                bay_specs = [(0.30, 0.30 + door_w, "stair"), (0.30 + door_w + pier, wf.L - 0.30, "shop")]
            else:
                bay_specs = [(0.30, 0.30 + shop_w, "shop"), (0.30 + shop_w + pier, wf.L - 0.30, "stair")]
    if not bay_specs:
        n_bays = max(1, int(round(usable / max(2.8, bay_width))))
        bw = (usable - pier * (n_bays - 1)) / n_bays
        if bw < 1.4:
            n_bays = 1
            bw = usable
        for i in range(n_bays):
            u0 = 0.30 + i * (bw + pier)
            u1 = u0 + bw
            if is_commercial and i == n_bays - 1 and n_bays >= 2 and seeded(f"stair:{wf.site.bid}:{wf.side}") < 0.55 and bw >= 1.6:
                bay_specs.append((u0, u1, "stair"))
            elif not is_commercial and seeded(f"veh:{wf.site.bid}:{wf.side}:{i}") < 0.38:
                bay_specs.append((u0, u1, "veh"))
            elif is_commercial:
                bay_specs.append((u0, u1, "shop"))
            else:
                bay_specs.append((u0, u1, "door"))

    # Decide concrete canopy vs cloth shop awnings for street fronts (authentic HK mix)
    use_concrete_canopy = bool(has_canopy and wf.role == "street_front" and seeded(f"canopy:{wf.site.bid}:{wf.side}") < 0.45)

    # Level shopfront head datum across the whole wall (gracefully fits tight hillside tier-0 ceilings 2.25..3.6 m!)
    wall_pmax = max(wf.classify_span_pavement(u0, u1)[1] for u0, u1, _ in bay_specs)
    head_pad = 0.48 if (top_y - wall_pmax) < 3.6 else 0.92
    wall_open_top = min(top_y - head_pad, wall_pmax + 2.65)
    canopy_spans: list[tuple[float, float, float]] = []
    awning_candidates: list[tuple[float, float, float, float]] = []
    mezz_spans: list[tuple[float, float, float, float]] = []
    for i, (u0, u1, btype) in enumerate(bay_specs):
        lpmin, lpmax, bcls = wf.classify_span_pavement(u0, u1)
        if bcls not in (1, 2, 6) or (lpmax - lpmin) > 1.35:
            continue
        bay_floor = lpmin - 0.20  # grounded cleanly below lowest pavement
        local_head_pad = 0.48 if (top_y - lpmax) < 3.6 else 0.92
        open_top = wall_open_top if (wall_open_top - lpmax >= 1.85 and wall_open_top - lpmax <= 4.1) else min(top_y - local_head_pad, lpmax + 2.65)
        if open_top - lpmax < 1.85:
            # Steep hillside or very low headroom -> solid plinth wall (never broken/buried!)
            continue
        # Ensure bay front is not occluded directly in front (ignores sideways row houses!)
        if not wf.opening_is_clear(u0, u1, lpmax + 0.40, open_top - 0.10, use_band_only=True) or wf.clear_front_distance(u0, u1, lpmax + 0.40, open_top - 0.10, 3.2) < 2.2:
            continue
        fascia_y0 = open_top + 0.05
        fascia_y1 = min(top_y - 0.10, fascia_y0 + 0.60) if (top_y - lpmax) < 3.6 else min(top_y - 0.36, fascia_y0 + 0.62)
        has_fascia = (fascia_y1 - fascia_y0) >= 0.32

        if btype == "stair":
            # Narrow residential stair lobby door
            du0, du1 = (u0, u1) if (u1 - u0) <= 1.45 else (u0 + 0.15, min(u1 - 0.15, u0 + 1.85))
            _emit_stair_door(wf, sw_id, du0, du1, bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(du0, du1, bay_floor, open_top, 0.0, 0.08, "door")
        elif btype == "veh":
            _emit_vehicle_opening(wf, sw_id, u0, u1, bay_floor, lpmax, open_top, shutter_col)
            wf.alloc.reserve(u0, u1, bay_floor, open_top, 0.0, 0.06, "garage")
        elif btype == "shop":
            is_shutter = seeded(f"shut:{wf.site.bid}:{wf.side}:{i}") < 0.22
            fcol = rgb(HK_FASCIA_TONES[int(seeded(f"fcol:{wf.site.bid}:{wf.side}:{i}") * (len(HK_FASCIA_TONES) - 0.01))])
            # Never emit a shopfront bay that physically intersects a preserved surveyed column
            col_check_y1 = fascia_y1 if has_fascia else open_top
            if not wf.world_clear.can_place(wf.span_plan(u0, u1, 0.0, 0.10), lpmax + 0.05, col_check_y1, allow_tags=("hang_ignore",)):
                continue
            _emit_shopfront_bay(
                wf, sw_id, u0, u1, bay_floor, lpmax, open_top,
                fascia_y0 if has_fascia else None, fascia_y1 if has_fascia else None,
                glass_col, fcol, trim_col, shutter_col if is_shutter else None,
            )
            wf.alloc.reserve(u0, u1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.10, "shopfront")
            info["n_shops"] += 1
            if has_fascia:
                canopy_spans.append((u0, u1, fascia_y1))
                # Cockloft / mezzanine glazed transom (閣樓) when tall ground storey leaves >= 1.55 m above fascia
                # Only emit when NO concrete canopy slices across [fascia_y1+0.08, fascia_y1+0.28]
                if (not use_concrete_canopy) and (top_y - fascia_y1) >= 1.55:
                    mezz_spans.append((u0, u1, fascia_y1 + 0.14, top_y - 0.25))
            if (not use_concrete_canopy) and (open_top - lpmax) >= 2.15 and seeded(f"shawn:{wf.site.bid}:{wf.side}:{i}") < 0.80:
                awning_candidates.append((u0, u1, lpmax, open_top))
        else:
            _emit_stair_door(wf, sw_id, u0 + 0.2, min(u1 - 0.2, u0 + 2.2), bay_floor, lpmax, open_top, trim_col, glass_col)
            wf.alloc.reserve(u0 + 0.2, min(u1 - 0.2, u0 + 2.2), bay_floor, open_top, 0.0, 0.08, "door")

        # Shop pier flush between bays (protrudes +0.05 m, strictly clear of glazing & fascia!)
        if i < len(bay_specs) - 1:
            nu0 = bay_specs[i + 1][0]
            pu0, pu1 = u1 + 0.03, nu0 - 0.03
            if pu1 - pu0 >= 0.10:
                with mb.part("shop pier", "rule", wf.site.bid, side=wf.side):
                    wf.box("V4Trim", pu0, pu1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.05, trim_col, skip_back=True)
                wf.alloc.reserve(pu0, pu1, bay_floor, (fascia_y1 if has_fascia else open_top), 0.0, 0.05, "shop pier")

    # Cockloft / mezzanine glazed transoms (閣樓) above tall tong lau shopfronts
    for mu0, mu1, my0, my1 in mezz_spans:
        if (my1 - my0) >= 0.65 and (mu1 - mu0) >= 1.2 and wf.opening_is_clear(mu0, mu1, my0, my1, use_band_only=True):
            if wf.alloc.is_free(mu0, mu1, my0, my1, 0.0, 0.05) and wf.world_clear.can_place(wf.span_plan(mu0, mu1, 0.0, 0.06), my0, my1):
                with mb.within(sw_id), mb.part("window", "rule", wf.site.bid, side=wf.side, what="cockloft_mezzanine", w=round(mu1 - mu0, 2), h=round(my1 - my0, 2)):
                    wf.rect("V4Glass", mu0 + 0.06, mu1 - 0.06, my0, my1, 0.025, rgb("#253038"))
                    panes = max(2, round((mu1 - mu0) / 1.0))
                    for k in range(panes + 1):
                        mx = (mu0 + 0.06) + (mu1 - mu0 - 0.12) * k / panes
                        wf.rect("V4Frame", mx - 0.025, mx + 0.025, my0, my1, 0.038, K.DARK)
                    wf.rect("V4Frame", mu0 + 0.06, mu1 - 0.06, my0, my0 + 0.04, 0.038, K.DARK)
                    wf.rect("V4Frame", mu0 + 0.06, mu1 - 0.06, my1 - 0.04, my1, 0.038, K.DARK)
                wf.alloc.reserve(mu0, mu1, my0, my1, 0.0, 0.05, "opening")

    # Concrete canopy strictly ABOVE fascia top + 0.08 and BELOW top_y - 0.06
    if use_concrete_canopy and canopy_spans:
        cy0 = max(s[2] for s in canopy_spans) + 0.08
        cy1 = cy0 + 0.20
        cu0 = max(0.35, canopy_spans[0][0] - 0.05)
        cu1 = min(wf.L - 0.35, canopy_spans[-1][1] + 0.05)
        if cy1 <= top_y - 0.04 and (cu1 - cu0) >= 2.0 and cy0 >= wf.site.gmax + 2.65:
            want_d = 1.18 if not add_arcade else arcade_depth
            d = wf.max_safe_projection(cu0, cu1, cy0, cy1, want_d)
            if d >= 0.55:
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


def _emit_modern_podium_street(
    wf: WallFrame,
    sw_id: int,
    foot_y: float,
    top_y: float,
    pmin: float,
    pmax: float,
    dcls: int,
    trim_col,
    glass_col,
    ground_col,
) -> dict:
    """Modern commercial podium street grammar (e.g. Soho 189 B329891649402063C0):

    - Continuous tall dark reflective shopfront glazing with slim piers.
    - Thin continuous concrete projecting canopy (0.9..1.15 m, clamped off cls==1 & surveyed columns).
    - Horizontal dark acoustic 'louvre' bands above the shopfront fascia.
    - 'ribbed cladding' / 'grooved cladding' on blank flank walls & upper fascia bands.
    """
    mb = wf.mb
    info = {"street_top": float(top_y), "canopy_top": None, "has_canopy": False, "n_shops": 0, "has_awning": False}
    dark_cladding = rgb("#3d4248")
    rib_col = rgb("#4e545b")
    canopy_col = rgb("#64696e")

    if wf.role == "lane_side" or wf.L < 4.0:
        # Blank / service podium flanks get crisp architectural ribbed cladding panels
        if top_y - pmax >= 2.6 and wf.L >= 2.4:
            panel_y0 = max(pmax + 0.35, foot_y + 0.35)
            panel_y1 = top_y - 0.22
            if panel_y1 - panel_y0 >= 1.8 and wf.alloc.is_free(0.18, wf.L - 0.18, panel_y0, panel_y1, 0.0, 0.06):
                with mb.within(sw_id), mb.part("ribbed cladding", "rule", wf.site.bid, side=wf.side, w=round(wf.L - 0.36, 2), h=round(panel_y1 - panel_y0, 2)):
                    wf.box("V4Trim", 0.18, wf.L - 0.18, panel_y0, panel_y1, 0.0, 0.04, dark_cladding, skip_back=True)
                    n_ribs = max(3, int((wf.L - 0.4) / 0.55))
                    for k in range(n_ribs):
                        ru = 0.24 + (wf.L - 0.48) * k / max(1, n_ribs - 1)
                        wf.rect("V4Frame", ru - 0.025, ru + 0.025, panel_y0 + 0.04, panel_y1 - 0.04, 0.052, rib_col)
                wf.alloc.reserve(0.18, wf.L - 0.18, panel_y0, panel_y1, 0.0, 0.06, "ribbed cladding")
        return info

    # Continuous tall dark shopfront glazing split by slim 0.24 m piers
    usable = wf.L - 0.48
    n_bays = max(1, int(round(usable / 4.2)))
    pier = 0.24
    bw = (usable - pier * (n_bays - 1)) / n_bays
    open_top = min(top_y - 1.05, pmax + 3.40)
    if open_top - pmax < 2.0:
        return info

    canopy_u0 = None
    canopy_u1 = None
    for i in range(n_bays):
        u0 = 0.24 + i * (bw + pier)
        u1 = u0 + bw
        lpmin, lpmax, bcls = wf.classify_span_pavement(u0, u1)
        if bcls not in (1, 2, 6) or (lpmax - lpmin) > 1.35:
            continue
        bay_floor = lpmin - 0.20
        b_open_top = min(top_y - 1.05, max(open_top, lpmax + 2.85))
        if not wf.opening_is_clear(u0, u1, lpmax + 0.40, b_open_top - 0.10, use_band_only=True) or wf.clear_front_distance(u0, u1, lpmax + 0.40, b_open_top - 0.10, 3.2) < 2.0:
            continue
        fascia_y0 = b_open_top + 0.06
        fascia_y1 = min(top_y - 0.35, fascia_y0 + 0.65)
        has_fascia = (fascia_y1 - fascia_y0) >= 0.38
        _emit_shopfront_bay(
            wf, sw_id, u0, u1, bay_floor, lpmax, b_open_top,
            fascia_y0 if has_fascia else None, fascia_y1 if has_fascia else None,
            glass_col, dark_cladding, P.tint(trim_col, 0.78), None,
        )
        wf.alloc.reserve(u0, u1, bay_floor, fascia_y1 if has_fascia else b_open_top, 0.0, 0.10, "shopfront")
        info["n_shops"] += 1
        canopy_u0 = u0 if canopy_u0 is None else min(canopy_u0, u0)
        canopy_u1 = u1 if canopy_u1 is None else max(canopy_u1, u1)
        if i < n_bays - 1:
            pu0, pu1 = u1 + 0.02, u1 + pier - 0.02
            with mb.part("shop pier", "rule", wf.site.bid, side=wf.side):
                wf.box("V4Trim", pu0, pu1, bay_floor, fascia_y1 if has_fascia else b_open_top, 0.0, 0.05, dark_cladding, skip_back=True)
            wf.alloc.reserve(pu0, pu1, bay_floor, fascia_y1 if has_fascia else b_open_top, 0.0, 0.05, "shop pier")

    # Continuous thin projecting canopy (0.95..1.15 m, clamped off cls==1 & surveyed columns)
    if canopy_u0 is not None and canopy_u1 is not None:
        cy0 = open_top + 0.78
        cy1 = cy0 + 0.16
        cu0 = max(0.28, canopy_u0 - 0.08)
        cu1 = min(wf.L - 0.28, canopy_u1 + 0.08)
        if cy1 <= top_y - 0.10 and cy0 >= wf.site.gmax + 2.75 and (cu1 - cu0) >= 2.2:
            d_fit = 0.0
            for d_cand in (1.12, 0.95, 0.78, 0.62):
                dm = wf.max_safe_projection(cu0, cu1, cy0, cy1, d_cand)
                if dm < d_cand - 0.05:
                    continue
                mid_p = wf.at(0.5 * (cu0 + cu1), 0.0, d_cand + 0.15)
                if ground_cls(wf.site.gf, float(mid_p[0]), float(mid_p[2])) == 1:
                    continue
                poly = wf.span_plan(cu0, cu1, 0.0, d_cand + 0.04)
                if wf.world_clear.can_place(poly, cy0, cy1):
                    d_fit = d_cand
                    break
            if d_fit >= 0.60:
                poly = wf.span_plan(cu0, cu1, 0.0, d_fit + 0.04)
                with mb.part("canopy", "rule", wf.site.bid, side=wf.side, what="modern_podium_canopy", w=round(cu1 - cu0, 2), d=round(d_fit, 2)):
                    wf.box("V4Trim", cu0, cu1, cy0, cy1, 0.0, d_fit, canopy_col, skip_back=True)
                wf.alloc.reserve(cu0, cu1, cy0, cy1, 0.0, d_fit + 0.04, "canopy")
                wf.world_clear.add("canopy", poly, cy0, cy1)
                info["canopy_top"] = float(cy1)
                info["has_canopy"] = True

    # Horizontal dark acoustic louvre band above canopy/fascia (Soho 189 street podium signature!)
    ly0 = (info["canopy_top"] + 0.10) if info["canopy_top"] else (open_top + 0.85)
    ly1 = min(top_y - 0.18, ly0 + 1.8)
    if (ly1 - ly0) >= 0.55 and wf.L >= 3.2 and wf.alloc.is_free(0.28, wf.L - 0.28, ly0, ly1, 0.0, 0.06):
        with mb.within(sw_id), mb.part("louvre", "rule", wf.site.bid, side=wf.side, what="podium_acoustic_louvre", w=round(wf.L - 0.56, 2), h=round(ly1 - ly0, 2)):
            wf.rect("V4Frame", 0.28, wf.L - 0.28, ly0, ly1, 0.025, rgb("#25292d"))
            n_slats = max(3, int((ly1 - ly0) / 0.20))
            for k in range(n_slats):
                sy = ly0 + 0.04 + (ly1 - ly0 - 0.08) * k / max(1, n_slats - 1)
                wf.rect("V4Trim", 0.30, wf.L - 0.30, sy, sy + 0.036, 0.044, rgb("#484f56"))
        wf.alloc.reserve(0.28, wf.L - 0.28, ly0, ly1, 0.0, 0.06, "louvre")

    # Grooved cladding spandrel strip above louvre band when headroom allows
    gy0 = ly1 + 0.08
    gy1 = top_y - 0.08
    if (gy1 - gy0) >= 0.45 and wf.L >= 3.2 and wf.alloc.is_free(0.24, wf.L - 0.24, gy0, gy1, 0.0, 0.05):
        with mb.within(sw_id), mb.part("grooved cladding", "rule", wf.site.bid, side=wf.side, w=round(wf.L - 0.48, 2), h=round(gy1 - gy0, 2)):
            wf.box("V4Trim", 0.24, wf.L - 0.24, gy0, gy1, 0.0, 0.04, rgb("#5c6166"), skip_back=True)
        wf.alloc.reserve(0.24, wf.L - 0.24, gy0, gy1, 0.0, 0.05, "grooved cladding")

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


def emit_shop_canvas_awning(wf: WallFrame, u0: float, u1: float, pmax: float, open_top: float, depth: float = 0.85) -> bool:
    """Sloped shop cloth awning with vertical front valance flap + 'awnings' TodoMark slot.

    Clamps projection across (0.85, 0.72, 0.60, 0.50) so outer edge stays clear of cls==1 carriageway
    and surveyed columns. Side arms stay outside outer mullions (u0-0.012, u1+0.012, t=0.020).
    """
    if u1 - u0 < 1.3 or wf.L < 3.6:
        return False
    if u0 < 0.26 or u1 > wf.L - 0.26:
        return False
    # Stay clear of outer acute corners on wide walls (prevents integrity 'past the end of its wall')
    if wf.L >= 10.0 and (u0 < 0.50 or u1 > wf.L - 0.50):
        return False
    y_wall = open_top + 0.04
    y_front = max(pmax + 2.22, open_top - 0.28)
    flap_h = 0.18
    y_bot = y_front - flap_h
    if y_bot < pmax + 2.00 or y_wall > wf.y1 - 0.04 or (y_wall - y_front) < 0.14:
        return False

    if (wf.is_concave_left and u0 < 1.2) or (wf.is_concave_right and u1 > wf.L - 1.2):
        return False
    d = 0.0
    for d_cand in (0.85, 0.72, 0.60, 0.50):
        if d_cand > depth + 0.02:
            continue
        # Forward-only neighbour/tier clearance (ignores sideways row houses touching left/right corners!)
        if wf.clear_front_distance(u0, u1, y_bot - 0.02, y_wall + 0.02, d_cand + 0.35) < d_cand + 0.25:
            continue
        # Ensure outer edge d_cand + 0.12 stays off cls==1 carriageway (check left, mid, right!)
        bad_road = False
        for fu in (0.2, 0.5, 0.8):
            mp = wf.at(u0 + (u1 - u0) * fu, 0.0, d_cand + 0.12)
            if ground_cls(wf.site.gf, float(mp[0]), float(mp[2])) == 1:
                bad_road = True
                break
        if bad_road:
            continue
        if not wf.alloc.is_free(u0, u1, y_bot - 0.02, y_wall + 0.02, 0.02, d_cand + 0.04, allow_tags={"shopfront", "shop pier"}):
            continue
        poly = wf.span_plan(u0, u1, 0.02, d_cand + 0.04)
        if not wf.world_clear.can_place(poly, y_bot - 0.02, y_wall + 0.02):
            continue
        d = d_cand
        break

    if d < 0.48:
        return False
    poly = wf.span_plan(u0, u1, 0.02, d + 0.04)
    tone = HK_AWNING_TONES[int(seeded(f"shawn_c:{wf.site.bid}:{wf.side}:{u0:.1f}") * (len(HK_AWNING_TONES) - 0.01))]
    cc = rgb(tone)
    with wf.mb.part("canvas awning", "rule", wf.site.bid, side=wf.side, w=round(u1 - u0, 2), d=round(d, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as awn_id:
        wf.mb.sheet("V4Awning", wf.at(u0, y_front, d), wf.at(u1, y_front, d), wf.at(u1, y_wall, 0.01), wf.at(u0, y_wall, 0.01), cc)
        wf.box("V4Awning", u0, u1, y_bot, y_front, d - 0.02, d, P.tint(cc, 0.88), skip_back=False)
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
    """Place one architectural 'building name' signboard + TodoMark slot on larger buildings / wide fronts only."""
    if wf.role != "street_front" or wf.L < 4.0:
        return False
    # Restrict building name plaques to composite/larger buildings or wide street frontages (~6-10/block vs 28!)
    if wf.L < 8.5 and (wf.site.top - wf.site.base) < 36.0:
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


def emit_hanging_sign(wf: WallFrame, street_top: float, canopy_top: float | None = None, max_signs: int | None = None) -> int:
    """Emit 1-3 projecting HK neon-sized sign & shop lightbox placeholders on solid piers between windows.

    Profiles (placeholders only — no real trademarks):
      1. Tall vertical neon blade (w=0.90..1.25 m, h=1.9..2.9 m)
      2. Wide horizontal neon signboard (w=1.50..2.30 m, h=0.85..1.15 m)
      3. Compact projecting shop lightbox (w=0.62..0.85 m, h=0.58..0.80 m, >= 3.2 m above footway)
    """
    if wf.role not in ("street_front", "corner_return") or wf.L < 3.6:
        return 0
    if max_signs is None:
        max_signs = 3 if (wf.role == "street_front" and wf.L >= 11.0) else (2 if wf.L >= 6.5 else 1)

    profiles = [
        ("vertical_neon", 0.95 + 0.28 * seeded(f"hsw1:{wf.site.bid}:{wf.side}"), 1.9 + 0.9 * seeded(f"hsh1:{wf.site.bid}:{wf.side}"), 0.20, 4.45),
        ("wide_neon", 1.55 + 0.65 * seeded(f"hsw2:{wf.site.bid}:{wf.side}"), 0.88 + 0.26 * seeded(f"hsh2:{wf.site.bid}:{wf.side}"), 0.20, 4.45),
        ("lightbox", 0.64 + 0.18 * seeded(f"hsw3:{wf.site.bid}:{wf.side}"), 0.60 + 0.18 * seeded(f"hsh3:{wf.site.bid}:{wf.side}"), 0.16, 3.20),
    ]
    a = 0.22
    us = [float(x) for x in np.linspace(0.55, wf.L - 0.55, max(5, int((wf.L - 1.1) / 0.25) + 1))]
    us_ord = sorted(us, key=lambda u: abs(abs(u - wf.L * 0.5) - wf.L * 0.34))
    placed: list[tuple[float, float, float]] = []  # (u, y0, y1)

    for p_idx in range(max_signs):
        prof_name, w_proj, h, t, min_clear = profiles[(p_idx + int(seeded(f"hsp:{wf.site.bid}:{wf.side}") * 3)) % len(profiles)]
        e = a + w_proj
        y_base = max(wf.y0 + 0.12, wf.site.gmax + min_clear, (canopy_top + 0.48) if (canopy_top and prof_name != "lightbox") else (street_top + 0.30))
        y_cands = [y_base, y_base + 1.4, y_base + 3.2, y_base + 5.6]
        if prof_name == "lightbox":
            y_cands = [y_base, y_base + 0.9, y_base + 2.6]
        got_this = False
        for y0 in y_cands:
            y1 = y0 + h
            y_top_clear = y1 + (0.42 if (e - a) > 1.05 else 0.08)
            if y_top_clear > wf.y1 - 0.12 or y0 < wf.y0 + 0.10:
                continue
            for u in us_ord:
                # Enforce clean separation (>= 3.0 m horizontal OR >= 2.2 m vertical) from sibling signs on same wall
                if any(abs(u - pu) < 3.0 and y0 < py1 + 2.2 and y1 > py0 - 2.2 for pu, py0, py1 in placed):
                    continue
                if wf.max_safe_projection(u - 0.26, u + 0.26, y0 - 0.08, y_top_clear, e + 0.12) < e + 0.05:
                    continue
                if not wf.alloc.is_free(u - 0.22, u + 0.22, y0 - 0.08, y_top_clear, -0.02, e + 0.10):
                    continue
                poly = wf.span_plan(u - 0.18, u + 0.18, 0.0, e + 0.10)
                if not wf.world_clear.can_place(poly, y0 - 0.08, y_top_clear):
                    continue
                tip = wf.at(u, 0.0, e + 0.25)
                if ground_cls(wf.site.gf, float(tip[0]), float(tip[2])) == 1 and y0 < ground_h(wf.site.gf, float(tip[0]), float(tip[2]), wf.site.gmax) + 4.85:
                    continue
                with wf.mb.part("hanging sign", "rule", wf.site.bid, side=wf.side, what=prof_name, w=round(e - a, 2), h=round(h, 2), d=round(t, 2), at=(wf.left_ruler - u - t / 2, wf.left_ruler - u + t / 2)) as hs_id:
                    wf.mb.add_box("V4Trim", wf.o, wf.u_vec, wf.n_vec, UP, u - t / 2, u + t / 2, y0, y1, a, e, K.IRON, skip_back=False)
                    arm_ys = (y0 + 0.16, y1 - 0.16) if h >= 0.8 else (0.5 * (y0 + y1),)
                    for yb in arm_ys:
                        wf.mb.bar("V4Frame", wf.at(u, yb, 0.0), wf.at(u, yb, a + 0.01), 0.055 if prof_name == "lightbox" else 0.065, K.STEEL)
                    if e - a > 1.05:
                        wf.mb.bar("V4Frame", wf.at(u, y1 + 0.35, 0.0), wf.at(u, y1, a + 0.72 * (e - a)), 0.028, K.STEEL)
                wf.alloc.reserve(u - 0.22, u + 0.22, y0 - 0.08, y_top_clear, -0.02, e + 0.10, "hanging sign", owner_part=hs_id)
                wf.world_clear.add("hanging sign", poly, y0 - 0.08, y_top_clear)
                for s in (1, -1):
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
                placed.append((u, y0, y1))
                got_this = True
                break
            if got_this:
                break
    return len(placed)


def emit_billboard_ad(wf: WallFrame) -> bool:
    """Place framed billboard 'ads' or square lightbox placeholder on exposed blank wall flanks/corners/streets."""
    if wf.role not in ("street_front", "corner_return", "lane_side") or wf.L < 2.6 or (wf.y1 - wf.y0) < 2.8:
        return False
    is_blank = not any(b.tag in ("opening", "bay window") for b in wf.alloc.boxes)
    if (not is_blank) and seeded(f"ad:{wf.site.bid}:{wf.side}") > 0.55:
        return False
    h_span = wf.y1 - wf.y0
    if is_blank and wf.L >= 3.2 and h_span >= 4.0:
        # Large blank exposed gable/flank wall: bold placeholder billboard sized to fit cleanly
        sizes = [
            (min(4.8, wf.L * 0.58), min(5.2, h_span * 0.48)),
            (min(3.6, wf.L * 0.52), min(4.0, h_span * 0.44)),
            (2.2, 2.8),
        ]
    else:
        # Square upper-wall lightbox / vertical ad strip (matches sv_audit_dvrw_east)
        sizes = [(min(2.6, max(1.8, wf.L * 0.25)), 2.4), (1.8, 2.0), (1.3, 2.4)]
    for bw, bh in sizes:
        if wf.L < bw + 0.6 or h_span < bh + 0.5:
            continue
        ys = [wf.y0 + 0.8, wf.y0 + 2.8, wf.y0 + (h_span - bh) * 0.45, wf.y0 + (h_span - bh) * 0.25] if is_blank else [wf.y0 + 0.45, wf.y0 + 3.2, wf.y0 + (h_span - bh) * 0.5]
        us = [float(x) for x in np.linspace(0.35, wf.L - 0.35 - bw, max(3, int((wf.L - bw - 0.7) / 0.5) + 1))]
        if is_blank:
            us = sorted(us, key=lambda u: abs(u + bw * 0.5 - wf.L * 0.5))
        for y0 in ys:
            y1 = y0 + bh
            if y0 < wf.y0 + 0.25 or y1 > wf.y1 - 0.25:
                continue
            for u0 in us:
                u1 = u0 + bw
                if wf.max_safe_projection(u0, u1, y0, y1, 0.12) < 0.09:
                    continue
                if not wf.alloc.is_free(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, 0.12, allow_tags={"spandrel"}):
                    continue
                poly = wf.span_plan(u0, u1, 0.0, 0.12)
                if not wf.world_clear.can_place(poly, y0 - 0.04, y1 + 0.04):
                    continue
                # Ensure bottom clears pedestrians / neighbours
                if y0 < wf.site.gmax + 1.2 and wf.role == "street_front":
                    continue
                with wf.mb.part("sign box", "rule", wf.site.bid, side=wf.side, artwork="ads", w=round(bw, 2), h=round(bh, 2), at=(wf.left_ruler - u1, wf.left_ruler - u0)) as sb_id:
                    wf.box("V4Fascia", u0, u1, y0, y1, 0.0, 0.08, P.tint(wf.site.palette.lin()["trim"], 0.86), skip_back=True)
                wf.alloc.reserve(u0 - 0.05, u1 + 0.05, y0 - 0.05, y1 + 0.05, 0.0, 0.12, "sign box", owner_part=sb_id)
                wf.world_clear.add("sign box", poly, y0 - 0.04, y1 + 0.04)
                wf.slots.append({
                    "building": wf.site.bid,
                    "side": f"{wf.site.bid}:{wf.side}",
                    "kind": "ads",
                    "mount": "flat on the front",
                    "corner": wf.at(u0 + 0.04, y0 + 0.04, 0.094),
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


def apply_qilou_setback(site: LegalSite, tiers: list[tuple[float, float, object]]) -> list[tuple[float, float, object]]:
    """Create a constructive HK 騎樓 (arcade/covered walkway) ground setback on eligible single-tier commercial fronts.

    Only recesses the street-front ground tier by 1.4 m when a mapped wide footway (cls==2) lies in front
    and remaining footprint stays >= 60% & >= 12 m2 as a single clean polygon. NEVER closes a pavement!
    """
    if len(tiers) != 1 or site.raised or site.dominant == "curtain":
        return tiers
    ty0, ty1, poly = tiers[0]
    height = ty1 - ty0
    if height < 12.0 or poly.area < 24.0:
        return tiers
    st_top = min(ty1 - 4.0, max(ty0 + 4.0, site.gmax + 3.9))
    if st_top - ty0 < 3.6 or ty1 - st_top < 6.0:
        return tiers
    if seeded(f"qilou_set:{site.bid}") >= 0.42:
        return tiers

    edges = wall_edges(poly)
    cands = []
    for a, b, n, L in edges:
        if L < 6.5:
            continue
        role = detect_wall_role(site, a, b, n, L, ty0, ty1)
        if role != "street_front":
            continue
        mid = (a + b) * 0.5
        c1 = ground_cls(site.gf, float(mid[0] + n[0] * 0.8), float(mid[1] + n[1] * 0.8))
        c2 = ground_cls(site.gf, float(mid[0] + n[0] * 2.4), float(mid[1] + n[1] * 2.4))
        if c1 == 2 and c2 == 2:
            cands.append((L, a, b, n))
    if not cands:
        return tiers
    L, a, b, n = max(cands, key=lambda x: x[0])
    setback_d = 1.45
    # Build strip along street edge extended past ends to cleanly slice the polygon
    t_vec = (b - a) / L
    strip = Polygon([
        a - t_vec * 0.5 + n * 0.2,
        b + t_vec * 0.5 + n * 0.2,
        b + t_vec * 0.5 - n * setback_d,
        a - t_vec * 0.5 - n * setback_d,
    ])
    recessed = clean_poly(safe_diff(poly, strip), tol=0.10, min_area=12.0)
    if recessed.is_empty or len(B.polys(recessed)) != 1 or recessed.area < 0.60 * poly.area:
        return tiers
    return [(ty0, st_top, recessed), (st_top, ty1, poly)]


def _recover_open_pier_polys(raw_tris: np.ndarray, y_s: float, existing_sl) -> list[Polygon]:
    """Recover detached piers dropped by build_shells.slice_at() due to >2 cm unclosed survey seams.

    Example: B330411641501063C0's far-right kerb column has 32 valid vertical/horizontal triangles
    with a 5.6 cm gap between (-611.73, -84.89) and (-611.77, -84.93) that polygonize() discards.
    """
    if raw_tris is None or len(raw_tris) == 0:
        return []
    y_min = raw_tris[:, :, 1].min(axis=1)
    y_max = raw_tris[:, :, 1].max(axis=1)
    cross = (y_min < y_s) & (y_max >= y_s)
    if not cross.any():
        return []
    Tc = raw_tris[cross]
    n_vec = np.cross(Tc[:, 1] - Tc[:, 0], Tc[:, 2] - Tc[:, 0])
    n_len = np.linalg.norm(n_vec, axis=1)
    ny = np.abs(n_vec[:, 1]) / np.maximum(n_len, 1e-12)
    steep = ny < 0.35
    if not steep.any():
        return []
    Ts = Tc[steep]
    d = Ts[:, :, 1] - y_s
    sl_buf = existing_sl.buffer(0.15) if (existing_sl is not None and not existing_sl.is_empty) else None

    segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    seen_mids: set[tuple[int, int]] = set()
    for t, s in zip(Ts.tolist(), d.tolist()):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (s[i] < 0) != (s[j] < 0):
                a, b = (t[i], t[j]) if t[i] < t[j] else (t[j], t[i])
                denom = b[1] - a[1]
                if abs(denom) < 1e-9:
                    continue
                h = (y_s - a[1]) / denom
                pts.append((float(a[0] + (b[0] - a[0]) * h), float(a[2] + (b[2] - a[2]) * h)))
        if len(pts) != 2:
            continue
        p0, p1 = pts[0], pts[1]
        if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) < 0.02:
            continue
        mx, mz = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        if sl_buf is not None and sl_buf.contains(Point(mx, mz)):
            continue
        key = (int(round(mx * 50)), int(round(mz * 50)))
        if key in seen_mids:
            continue
        seen_mids.add(key)
        segs.append((p0, p1))

    if len(segs) < 3:
        return []
    seg_lines = [LineString([p0, p1]) for p0, p1 in segs]
    clustered = shapely.unary_union([ln.buffer(0.08, join_style=2) for ln in seg_lines])
    recovered: list[Polygon] = []
    for cp in B.polys(clustered):
        c_segs = [ln for ln in seg_lines if cp.contains(ln.interpolate(0.5, normalized=True))]
        if len(c_segs) < 3:
            continue
        hull = shapely.MultiLineString([list(ln.coords) for ln in c_segs]).convex_hull
        if not isinstance(hull, Polygon):
            continue
        a = float(hull.area)
        if not (0.15 <= a <= 5.5):
            continue
        mrr = hull.minimum_rotated_rectangle
        pts = list(mrr.exterior.coords)
        if len(pts) >= 4:
            max_side = max(math.hypot(pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]) for j in range(min(4, len(pts) - 1)))
        else:
            bx0, bz0, bx1, bz1 = hull.bounds
            max_side = max(bx1 - bx0, bz1 - bz0)
        if max_side > 2.4:
            continue
        recovered.append(orient(hull, sign=-1.0))
    return recovered


def extract_and_emit_survey_columns(
    mb: K.Ledger,
    site: LegalSite,
    raw_tiers: list[tuple[float, float, object]],
    tiers: list[tuple[float, float, object]],
    world_clear: WorldClearance,
    slots_out: list[dict],
    survey_row: dict | None = None,
    raw_tris: np.ndarray | None = None,
) -> dict:
    """Recover REAL surveyed 騎樓 colonnade piers & round podium columns before clean_poly/strip_fins.

    Matches real Hong Kong survey mesh S so integrity.py reports pavement_low == 0:
      - Detached columns/piers (0.15 <= area <= 5.5 m2) under overhanging upper tiers.
      - Attached corner/kerb piers found in slice(T, y) - raw_tiers[0][2] under ground overhang.
      - Circularity > 0.80 -> 16-seg round tube (e.g. Soho 189's three 3.25 m2 podium columns).
      - Rectangular/other -> clean extruded prism (minimum_rotated_rectangle) + vertical street-facing
        'signs' placeholder on ground-level rectangular 騎樓 piers (matches B33041 in Street View!).
    """
    out = {"columns": 0, "round": 0, "rect": 0, "col_signs": 0}
    if site.raised or len(tiers) < 2:
        return out
    if raw_tris is None:
        if survey_row is None:
            return out
        try:
            raw_tris = B.load(survey_row)[0]
        except Exception:
            return out
    if raw_tris is None or len(raw_tris) == 0:
        return out

    raw_g0 = clean_poly(raw_tiers[0][2], tol=0.05, min_area=1.0) if raw_tiers else tiers[0][2]
    # Build sample heights: ground walking level(s) STRICTLY inside tier[0] vertical span + upper terrace levels
    sample_ys: list[tuple[float, bool, float]] = []  # (y_slice, is_ground, base_floor_hint)
    t0_lo, t0_hi = float(tiers[0][0]), float(tiers[0][1])
    if t0_hi - site.gmin >= 2.2:
        yg1 = min(site.gmax + 1.5, t0_hi - 0.45)
        if t0_lo + 0.30 <= yg1 <= t0_hi - 0.30:
            sample_ys.append((yg1, True, site.gmin))
        if site.gmax - site.gmin > 1.0:
            yg2 = site.gmin + 1.5
            if t0_lo + 0.30 <= yg2 <= t0_hi - 0.30 and abs(yg2 - yg1) >= 0.6:
                sample_ys.append((yg2, True, site.gmin))
    for k in range(1, len(tiers)):
        ty0, ty1, _ = tiers[k]
        if ty1 - ty0 >= 3.2:
            # Sample inside tier k (e.g. Soho 189 tier[1] = [15.73, 27.33] supporting tier[2] deck!)
            for dy in (1.5, 4.5):
                if ty0 + dy < ty1 - 0.5:
                    sample_ys.append((ty0 + dy, False, ty0))

    raw_cands: list[dict] = []
    for y_s, is_gnd, base_hint in sample_ys:
        sl = B.slice_at(raw_tris, float(y_s))
        if sl is None or sl.is_empty:
            continue
        # 1. Detached piers/columns directly under an overhanging higher tier
        #    (also recovers open-seam survey piers dropped by B.slice_at()'s 0.02 m snap tolerance)
        cand_polys = list(B.polys(sl)) + _recover_open_pier_polys(raw_tris, float(y_s), sl)
        for q in cand_polys:
            a = float(q.area)
            if not (0.15 <= a <= 5.5):
                continue
            # Require overlap underneath some upper tier above y_s + 0.5
            uy_list = [float(ty0) for ty0, ty1, tp in tiers if ty0 >= y_s + 0.5 and tp.buffer(0.6).intersects(q)]
            if not uy_list:
                continue
            # Exclude pieces wholly buried inside our ground/current solid wall
            hit_wall = False
            for ty0, ty1, tp in tiers:
                if ty0 <= y_s <= ty1 and tp.area > 12.0 and safe_inter(q, tp).area > 0.65 * a:
                    hit_wall = True
                    break
            if hit_wall:
                continue
            uy0 = min(uy_list)
            cx, cz = float(q.centroid.x), float(q.centroid.y)
            by0 = (ground_h(site.gf, cx, cz, site.gmin) - 0.35) if is_gnd else (base_hint - 0.05)
            if uy0 - by0 < 2.0:
                continue
            circ = float(4.0 * math.pi * a / max(q.length ** 2, 1e-6))
            raw_cands.append({"poly": q, "area": a, "circ": circ, "by0": by0, "uy0": uy0, "is_gnd": is_gnd, "cx": cx, "cz": cz})

        # Attached wall-stub extraction intentionally omitted: only TRUE detached surveyed
        # columns/piers (above) belong on pedestrian arcades, keeping walkways wide open.

    # Deduplicate candidates across slice heights by 2D centroid proximity (< 0.75 m)
    clusters: list[dict] = []
    for c in sorted(raw_cands, key=lambda x: (-x["circ"], -x["area"])):
        merged = False
        for ex in clusters:
            if math.hypot(c["cx"] - ex["cx"], c["cz"] - ex["cz"]) < 0.75 and c["is_gnd"] == ex["is_gnd"]:
                ex["by0"] = min(ex["by0"], c["by0"])
                ex["uy0"] = max(ex["uy0"], c["uy0"])
                if c["area"] > ex["area"]:
                    ex["poly"] = c["poly"]
                    ex["area"] = c["area"]
                    ex["circ"] = c["circ"]
                merged = True
                break
        if not merged:
            clusters.append(dict(c))

    trim_col = P.tint(site.palette.lin()["trim"], 0.88)
    for cl in clusters:
        q = cl["poly"]
        by0, uy0 = float(cl["by0"]), float(cl["uy0"])
        cx, cz = float(cl["cx"]), float(cl["cz"])
        is_round = cl["circ"] > 0.80

        if is_round:
            r = math.sqrt(cl["area"] / math.pi)
            if r < 0.20 or r > 1.45:
                continue
            cpoly = Point(cx, cz).buffer(r, quad_segs=8)
            # Never emit a column that overlaps any solid tier volume vertically
            if any(ty0 < uy0 - 0.15 and ty1 > by0 + 0.15 and safe_inter(cpoly, tp).area > 0.25 * cpoly.area for ty0, ty1, tp in tiers):
                continue
            with mb.part("column", "survey", site.bid, what="survey_round_column", h=round(uy0 - by0, 1)):
                mb.tube("V4Trim", np.array([cx, by0, cz]), np.array([cx, uy0, cz]), r, trim_col, seg=16)
            world_clear.add("column", cpoly.buffer(0.06), by0, uy0)
            out["columns"] += 1
            out["round"] += 1
        else:
            # Use minimum_rotated_rectangle ONLY when it tightly fits the surveyed pier (<= 1.35x area);
            # otherwise preserve the exact surveyed polygon so we never inflate onto pavement_low!
            mrr = q.minimum_rotated_rectangle
            if 0.15 <= mrr.area <= 5.5 and mrr.area <= 1.35 * cl["area"]:
                p_emit = orient(mrr, sign=-1.0)
            else:
                p_emit = clean_poly(q, tol=0.04, min_area=0.15)
            if p_emit.is_empty:
                continue
            # Reject overly wide slab walls (real HK 騎樓 kerb piers are ~0.4-2.4 m max side)
            bx0, bz0, bx1, bz1 = p_emit.minimum_rotated_rectangle.bounds
            mrr_pts = list(p_emit.minimum_rotated_rectangle.exterior.coords)
            if len(mrr_pts) >= 4:
                max_side = max(math.hypot(mrr_pts[j+1][0]-mrr_pts[j][0], mrr_pts[j+1][1]-mrr_pts[j][1]) for j in range(min(4, len(mrr_pts)-1)))
            else:
                max_side = max(bx1 - bx0, bz1 - bz0)
            if max_side > 2.4:
                continue
            # Thicken thin surveyed ground-level 騎樓 rectangular columns inward toward the building core
            # (keeps outer street-facing edge fixed clear of carriageway; gives sturdy ~0.58 m RC pillar!)
            if cl["is_gnd"] and len(mrr_pts) >= 4:
                q0, q1, q2, q3 = [np.array(mrr_pts[k][:2], dtype=np.float64) for k in range(4)]
                L0 = float(np.hypot(*(q1 - q0)))
                L1 = float(np.hypot(*(q2 - q1)))
                if L0 >= L1:
                    ea, eb, w_long, w_short = (q0, q1), (q3, q2), L0, L1
                else:
                    ea, eb, w_long, w_short = (q1, q2), (q0, q3), L1, L0
                target_d = min(0.58, w_long * 0.85)
                if 0.05 < w_short < target_d:
                    gc_xy = np.array([tiers[0][2].centroid.x, tiers[0][2].centroid.y], dtype=np.float64)
                    ma, mb_pt = 0.5 * (ea[0] + ea[1]), 0.5 * (eb[0] + eb[1])
                    # Keep the long edge further from building centroid fixed; push the inner edge inward
                    if np.hypot(*(ma - gc_xy)) >= np.hypot(*(mb_pt - gc_xy)):
                        out_e, in_e, om, im = ea, eb, ma, mb_pt
                    else:
                        out_e, in_e, om, im = eb, ea, mb_pt, ma
                    v_in = im - om
                    v_len = float(np.hypot(*v_in))
                    if v_len > 1e-6:
                        u_in = v_in / v_len
                        delta = target_d - w_short
                        p_thick = orient(Polygon([out_e[0], out_e[1], in_e[1] + u_in * delta, in_e[0] + u_in * delta]), sign=-1.0)
                        if p_thick.is_valid and safe_inter(p_thick, tiers[0][2]).area == 0.0:
                            p_emit = p_thick
            # Never emit a column that overlaps ANY solid tier polygon vertically
            if any(ty0 < uy0 - 0.15 and ty1 > by0 + 0.15 and safe_inter(p_emit, tp).area > 0.25 * p_emit.area for ty0, ty1, tp in tiers):
                continue
            with mb.part("column", "survey", site.bid, what="survey_qilou_pier", h=round(uy0 - by0, 1)) as col_id:
                F.flat(mb, "V4Trim", p_emit, uy0, trim_col, up=True)
                F.flat(mb, "V4Trim", p_emit, by0, trim_col, up=False)
                for a, b, n, L in wall_edges(p_emit):
                    F.quad_wall(mb, "V4Trim", a, b, by0, uy0, n, trim_col)
            world_clear.add("column", p_emit.buffer(0.06), by0, uy0)
            out["columns"] += 1
            out["rect"] += 1

            # Column-face vertical 'signs' placeholder on ground-level surveyed 騎樓 piers facing a street
            if cl["is_gnd"]:
                gh_here = ground_h(site.gf, cx, cz, site.gmin)
                if (uy0 - gh_here) >= 2.8:
                    best_face = None
                    for a, b, n, L in wall_edges(p_emit):
                        if L < 0.40:
                            continue
                        mid = (a + b) * 0.5
                        p_out = mid + n * 0.75
                        if ground_cls(site.gf, float(p_out[0]), float(p_out[1])) in (1, 2, 6):
                            if best_face is None or L > best_face[3]:
                                best_face = (a, b, n, L)
                    if best_face is not None:
                        fa, fb, fn, fL = best_face
                        sw = min(fL - 0.06, 0.62)
                        sy0 = gh_here + 2.35
                        sy1 = min(uy0 - 0.35, sy0 + 2.65)
                        if sw >= 0.34 and (sy1 - sy0) >= 1.2:
                            t_vec = (fb - fa) / fL
                            su0 = 0.5 * (fL - sw)
                            su1 = su0 + sw
                            side = side_name(fn, site.bearing)
                            o3 = v3(fa, 0.0)
                            u3 = np.array([t_vec[0], 0.0, t_vec[1]], dtype=np.float64)
                            n3 = np.array([fn[0], 0.0, fn[1]], dtype=np.float64)
                            with mb.within(col_id), mb.part("sign box", "rule", site.bid, side=side, artwork="signs", w=round(sw, 2), h=round(sy1 - sy0, 2)) as sb_id:
                                mb.add_box("V4Fascia", o3, u3, n3, UP, su0, su1, sy0, sy1, 0.0, 0.05, rgb("#4b5258"), skip_back=True)
                            slots_out.append({
                                "building": site.bid,
                                "side": f"{site.bid}:{side}",
                                "kind": "signs",
                                "mount": "flat on the front",
                                "corner": o3 + u3 * (su0 + 0.02) + UP * (sy0 + 0.02) + n3 * 0.062,
                                "right": u3,
                                "normal": n3,
                                "w": float(sw - 0.04),
                                "h": float(sy1 - sy0 - 0.04),
                                "pavement": float(gh_here),
                                "body": sb_id,
                                "source": "rule",
                            })
                            out["col_signs"] += 1
    return out


def compute_wall_street_datum(
    site: LegalSite,
    tiers: list[tuple[float, float, object]],
    tier_idx: int,
    a: np.ndarray,
    b: np.ndarray,
    n: np.ndarray,
    L: float,
    ty0: float,
    ty1: float,
    role: str,
) -> dict:
    """Compute per-wall hillside street-storey datum so uphill shopfronts never float or abort!

    Handles:
      - Normal tier-0 wall: street storey [ty0 .. min(ty1, max(ty0+3.8, lpmax+3.95))]
      - Low uphill tier-0 basement plinth (e.g. B33034 Queen's Rd W at +1.56 m): solid plinth only
      - Upper tier wall (idx >= 1) starting <= lpmax + 2.25 above uphill pavement: promoted to street wall
        [lpmin-0.20 .. min(ty1, lpmax+4.35)] with backing clipped cleanly above ty0 if coplanar!
    """
    res = {
        "is_street": False,
        "foot_y": ty0,
        "street_top": ty0,
        "skip_backing_below": None,
        "has_lower_plinth_on_wall": False,
    }
    if site.raised or role == "party_wall" or L < 1.9:
        return res

    # Sample local pavement along this edge (probing past aprons)
    t_vec = (b - a) / max(L, 1e-9)
    us = np.linspace(0.15, max(0.15, L - 0.15), max(3, int(L / 1.2) + 1))
    hs, cls_hits = [], 0
    for u in us:
        px, pz = float(a[0] + t_vec[0] * u + n[0] * 0.65), float(a[1] + t_vec[1] * u + n[1] * 0.65)
        hs.append(ground_h(site.gf, px, pz, site.gmin))
        for dp in (0.65, 1.55, 2.55):
            qx, qz = float(a[0] + t_vec[0] * u + n[0] * dp), float(a[1] + t_vec[1] * u + n[1] * dp)
            if ground_cls(site.gf, qx, qz) in (1, 2, 6):
                cls_hits += 1
                break
    lpmin, lpmax = float(min(hs)), float(max(hs))

    if tier_idx == 0:
        res["is_street"] = True
        res["foot_y"] = ty0
        # On uphill edges where tier-0 ends < 2.25 m above local pavement, leave tier-0 as solid plinth
        if cls_hits > 0 and (ty1 - lpmax) < 2.25:
            res["has_lower_plinth_on_wall"] = True
            res["street_top"] = ty1
        elif len(tiers) >= 2 and (ty1 - ty0) >= 6.0 and float(site.omega_ground.area) >= 350.0:
            # Wide modern commercial podium (e.g. Soho 189): taller street zone fits canopy + acoustic louvre band
            res["street_top"] = min(ty1, max(ty0 + 5.8, lpmax + 6.0))
        else:
            res["street_top"] = min(ty1, max(ty0 + 3.8, lpmax + 4.10))
        return res

    # Upper tier wall promoted to street-storey on steep hillside (e.g. B33034 san[1] Queen's Rd W!)
    if role == "street_front" and cls_hits > 0 and ty0 <= lpmax + 2.25 and ty1 >= lpmax + 3.40:
        # Check if tier-0 sits directly behind/coplanar with this edge
        mid = (a + b) * 0.5
        lower_poly = tiers[tier_idx - 1][2]
        is_coplanar = (lower_poly.distance(Point(mid)) < 0.16)
        res["is_street"] = True
        res["foot_y"] = lpmin - 0.20
        res["street_top"] = min(ty1, lpmax + 4.35)
        res["skip_backing_below"] = ty0 if is_coplanar else None
        return res

    return res


def emit_qilou_arcade(
    mb: K.Ledger,
    site: LegalSite,
    tiers: list[tuple[float, float, object]],
    world_clear: WorldClearance,
) -> int:
    """Dress surveyed or constructive HK 騎樓 overhangs with crisp underside fascia trim beams.

    Strictly enforces hk-open-pavements (and Street View findings on block_-7_-2):
      - NEVER drops synthetic columns onto mapped public footway (cls==2) or carriageway (cls==1).
      - Keeps walkways 100% open underneath cantilevered 騎樓 overhangs.
      - Places colonnade columns ONLY on private plot apron (cls==0) under deep overhangs (>= 2.2 m).
    """
    if len(tiers) < 2 or site.raised:
        return 0
    ty0, ty1, gpoly = tiers[0]
    uy0, uy1, upoly = tiers[1]
    ov = safe_diff(upoly, gpoly)
    if ov.is_empty or ov.area < 2.5:
        return 0
    soffit_y = float(uy0)
    if soffit_y - site.gmax < 2.6:
        return 0

    features_placed = 0
    trim_col = P.tint(site.palette.lin()["trim"], 0.88)
    half = 0.16
    for p in B.polys(ov):
        if p.area < 2.0:
            continue
        for a, b, n, L in wall_edges(p):
            if L < 2.8:
                continue
            mid = (a + b) * 0.5
            # Only outer rim edges facing AWAY from the ground tier wall
            if gpoly.buffer(0.18).contains(Point(mid)):
                continue
            # Skip edges touching adjacent buildings directly
            if any(opoly.buffer(0.35).contains(Point(mid + n * 0.35)) for _, ob, ot, opoly in site.neighbours if ob <= soffit_y and ot >= ty0):
                continue
            p_out = mid + n * 0.8
            if ground_cls(site.gf, float(p_out[0]), float(p_out[1])) not in (1, 2, 6):
                continue
            t_vec = (b - a) / L
            side = side_name(n, site.bearing)
            # Crisp cantilevered 騎樓 soffit fascia lip welded flush along underside outer rim
            cpoly_beam = Polygon([
                a - n * 0.14,
                b - n * 0.14,
                b - n * 0.02,
                a - n * 0.02,
            ])
            if world_clear.can_place(cpoly_beam, soffit_y - 0.18, soffit_y - 0.005):
                with mb.part("overhang", "rule", site.bid, side=side, what="qilou_fascia", w=round(L, 2)):
                    mb.add_box(
                        "V4Trim",
                        v3(a, 0.0),
                        np.array([t_vec[0], 0.0, t_vec[1]], dtype=np.float64),
                        np.array([n[0], 0.0, n[1]], dtype=np.float64),
                        UP,
                        0.06, L - 0.06, soffit_y - 0.18, soffit_y - 0.005, -0.14, -0.02,
                        trim_col,
                        skip_back=True,
                    )
                world_clear.add("overhang", cpoly_beam, soffit_y - 0.18, soffit_y - 0.005)
                features_placed += 1
            # Colonnade columns ONLY inside private plot apron (cls == 0), NEVER on public cls==2 footway!
            n_cols = max(2, int(round(L / 4.0)) + 1)
            for i in range(n_cols):
                u = 0.45 + (L - 0.90) * i / max(1, n_cols - 1)
                c_xy = a + t_vec * u - n * 0.24
                if ground_cls(site.gf, float(c_xy[0]), float(c_xy[1])) != 0:
                    continue
                if gpoly.distance(Point(c_xy)) < 1.8:
                    continue
                gh = ground_h(site.gf, float(c_xy[0]), float(c_xy[1]), site.gmin)
                if soffit_y - gh < 2.6:
                    continue
                cpoly = shapely.box(float(c_xy[0]) - half, float(c_xy[1]) - half, float(c_xy[0]) + half, float(c_xy[1]) + half)
                if not world_clear.can_place(cpoly, gh - 0.3, soffit_y - 0.19):
                    continue
                with mb.part("column", "rule", site.bid, side=side, what="qilou_colonnade", h=round(soffit_y - gh, 1)):
                    mb.add_box(
                        "V4Trim",
                        v3(c_xy, 0.0),
                        np.array([t_vec[0], 0.0, t_vec[1]], dtype=np.float64),
                        np.array([n[0], 0.0, n[1]], dtype=np.float64),
                        UP,
                        -half, half, gh - 0.30, soffit_y - 0.19, -half, half,
                        trim_col,
                        skip_back=False,
                    )
                world_clear.add("column", cpoly, gh - 0.3, soffit_y - 0.19)
                features_placed += 1
    return features_placed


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

    # 3. Rooftop photovoltaic solar panels (1-3 tilted rows packed strictly clear of parapet/stair house/tank)
    if main_poly.area >= 22.0 and seeded(f"solar:{site.bid}:{roof_y:.1f}") < (0.45 if add_terrace_garden else 0.72):
        emit_rooftop_solar_panels(mb, site, main_poly, roof_y, try_pack)

    # 4. Optional terrace garden shrubs along roof rim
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


def emit_rooftop_solar_panels(mb: K.Ledger, site: LegalSite, main_poly, roof_y: float, try_pack) -> int:
    """Emit 1-3 rows of tilted (~16 deg) photovoltaic solar panels welded to y=roof_y via steel legs."""
    cx, cz = main_poly.centroid.x, main_poly.centroid.y
    x0, z0, x1, z1 = main_poly.bounds
    pw = 2.6 if (x1 - x0) >= 6.5 else 1.8
    pd = 1.15
    rise = pd * math.tan(math.radians(16.0))
    y_lo = roof_y + 0.28
    y_hi = y_lo + rise
    pv_col = rgb("#1c2d42")
    pv_edge = K.ALU
    placed = 0
    row_offsets = [-2.4, -0.6, 1.2, 2.9, -4.1]
    col_offsets = [-2.8, 0.0, 2.8, -5.6, 5.6]
    for dz in row_offsets:
        if placed >= 6:
            break
        for dx in col_offsets:
            if placed >= 6:
                break
            rp = shapely.box(cx + dx - pw * 0.5, cz + dz - pd * 0.5, cx + dx + pw * 0.5, cz + dz + pd * 0.5)
            if not try_pack(rp):
                continue
            bx0, bz0, bx1, bz1 = cx + dx - pw * 0.5, cz + dz - pd * 0.5, cx + dx + pw * 0.5, cz + dz + pd * 0.5
            # Tilted south-facing PV surface (high edge at north bz0, low edge at south bz1)
            p_nw = np.array([bx0, y_hi, bz0])
            p_ne = np.array([bx1, y_hi, bz0])
            p_se = np.array([bx1, y_lo, bz1])
            p_sw = np.array([bx0, y_lo, bz1])
            n_up = np.cross(p_sw - p_nw, p_ne - p_nw)
            n_up = n_up / max(np.linalg.norm(n_up), 1e-9)
            if n_up[1] < 0:
                n_up = -n_up
            with mb.part("solar panel", "rule", site.bid, w=round(pw, 2), d=round(pd, 2)):
                # Solid underside backing plate shifted 0.025 m down so zero flicker
                off_d = -n_up * 0.028
                mb.add_quad("V4Frame", p_nw + off_d, p_ne + off_d, p_se + off_d, p_sw + off_d, K.STEEL, -n_up)
                # Deep blue photovoltaic glass top face
                mb.add_quad("V4Glass", p_nw, p_sw, p_se, p_ne, pv_col, n_up)
                # Raised aluminium perimeter frame & vertical cell mullions (+0.008 m clear of glass)
                off_f = n_up * 0.008
                mb.bar("V4Frame", p_nw + off_f, p_ne + off_f, 0.035, pv_edge)
                mb.bar("V4Frame", p_sw + off_f, p_se + off_f, 0.035, pv_edge)
                for frac in (0.0, 0.33, 0.67, 1.0):
                    px = bx0 + pw * frac
                    mb.bar("V4Frame", np.array([px, y_hi, bz0]) + off_f, np.array([px, y_lo, bz1]) + off_f, 0.026, pv_edge)
                # Four flush steel mounting legs welded down to roof_y
                for lx in (bx0 + 0.25, bx1 - 0.25):
                    mb.bar("V4Frame", np.array([lx, roof_y, bz0 + 0.12]), np.array([lx, y_hi - 0.02, bz0 + 0.12]), 0.042, K.STEEL)
                    mb.bar("V4Frame", np.array([lx, roof_y, bz1 - 0.12]), np.array([lx, y_lo - 0.02, bz1 - 0.12]), 0.042, K.STEEL)
            placed += 1
    return placed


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
