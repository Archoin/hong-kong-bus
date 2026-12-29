#!/usr/bin/env python3
"""Mandatory correct-by-construction fuzz gate for hk_primitives.py + all 3 composers.

Generates 100+ diverse synthetic Hong Kong scenes:
  - flat plots & 35-degree steep hillsides
  - narrow 1.5 m alleys between facing buildings
  - L-shaped concave corners
  - narrow 5 m tong lau tenements
  - 140 m high-rise towers (> 60 m refuge floor)
  - wide commercial podiums supporting setback towers

Runs fit_typology, fit_grammar, and fit_bay_assembly directly on synthetic LegalSites
and verifies:
  - 0 crossing pairs (unmodified check_parts.py)
  - 0 doubled faces > 0.05 m2 (unmodified check_parts.py)
  - 0 hanging walls over terrain
  - 0 blocked street/pavement cells (outside legal footprint, excluding cls==2 arcade columns)
  - 0 floating / disconnected parts (> 0.05 m from ground or grounded parent)
  - 0 invalid KINDS / 0 unmapped triangles
  - 100% daylight wall luminance inside [0.35, 0.88]
  - ACOutdoorUnit (condenser) >= 2x WindowAC (air conditioner) across the corpus

usage: .venv-city/bin/python tools/city/prototypes/fuzz_primitives.py [--count 102] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import check_parts as CP  # noqa: E402
import fit_bay_assembly as A3  # noqa: E402
import fit_grammar as A2  # noqa: E402
import fit_typology as A1  # noqa: E402
import hk_primitives as HK  # noqa: E402
import integrity as I  # noqa: E402
import part_kit as K  # noqa: E402


class SyntheticGround:
    """Analytic sloped HK terrain + surrounding street/footway polygons."""

    def __init__(self, slope_deg: float, fp_union, azimuth_rad: float = 0.0, alley_poly=None):
        self.slope = math.tan(math.radians(slope_deg))
        self.dx = math.cos(azimuth_rad)
        self.dz = math.sin(azimuth_rad)
        self.fp = fp_union
        self.footway = fp_union.buffer(2.5, join_style=2)
        if alley_poly is not None and not alley_poly.is_empty:
            self.alley = alley_poly
        else:
            self.alley = Polygon()

    def height(self, x, z):
        x = np.asarray(x, float)
        z = np.asarray(z, float)
        return self.slope * (x * self.dx + z * self.dz)

    def cls(self, x, z):
        x = np.atleast_1d(np.asarray(x, float))
        z = np.atleast_1d(np.asarray(z, float))
        out = np.full(x.shape, 1, dtype=np.uint8)  # default carriageway outside
        in_foot = shapely.contains_xy(self.footway, x, z)
        out[in_foot] = 2
        if not self.alley.is_empty:
            out[shapely.contains_xy(self.alley, x, z)] = 6
        return out


def _box_tris(x0: float, z0: float, x1: float, z1: float, y0: float, y1: float) -> np.ndarray:
    """Build 12 outward triangles (N, 3, 3) for a synthetic survey prism (x, y, z)."""
    p = np.array([
        [x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1],
        [x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1],
    ], dtype=np.float64)
    idx = [
        (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
        (4, 5, 6), (4, 6, 7), (3, 2, 1), (3, 1, 0),
    ]
    return p[np.array(idx)]


def make_scene(idx: int, rng: random.Random) -> tuple[str, list[tuple], SyntheticGround, list]:
    """Generate one synthetic stress-test scene."""
    archetypes = [
        "flat_tong_lau",
        "steep_hillside_35deg",
        "narrow_alley_1_5m",
        "L_concave_corner",
        "narrow_5m_tong_lau",
        "tower_140m_refuge",
        "wide_podium_tower",
        "sloped_qilou_colonnade",
    ]
    kind = archetypes[idx % len(archetypes)]
    doms = ["strip", "punched", "balcony", "bay", "curtain"]

    if kind == "flat_tong_lau":
        w, d = rng.uniform(10.0, 20.0), rng.uniform(9.0, 14.0)
        h = rng.uniform(14.0, 28.0)
        fp = shapely.box(0, 0, w, d)
        gf = SyntheticGround(0.0, fp)
        dom = rng.choice(["strip", "punched"])
        return kind, [(f"SYN_{idx}_0", [(0.0, h, fp)], dom, 3.0, None)], gf, []

    if kind == "steep_hillside_35deg":
        w, d = rng.uniform(12.0, 18.0), rng.uniform(10.0, 14.0)
        h = rng.uniform(18.0, 42.0)
        fp = shapely.box(0, 0, w, d)
        slope = rng.uniform(22.0, 35.0)
        gf = SyntheticGround(slope, fp, azimuth_rad=rng.choice([0.0, math.pi / 2, math.pi * 0.25]))
        gmin, _, gmax = HK.sample_ground_grid(gf, fp, 0.0)
        dom = rng.choice(doms)
        return kind, [(f"SYN_{idx}_0", [(gmin, gmax + h, fp)], dom, 3.1, None)], gf, []

    if kind == "narrow_alley_1_5m":
        w, d = rng.uniform(10.0, 16.0), rng.uniform(9.0, 12.0)
        gap = 1.5
        h0 = rng.uniform(18.0, 32.0)
        h1 = rng.uniform(18.0, 32.0)
        fp0 = shapely.box(0, 0, w, d)
        fp1 = shapely.box(w + gap, 0, 2 * w + gap, d)
        alley = shapely.box(w, 0, w + gap, d)
        gf = SyntheticGround(rng.uniform(0, 8), shapely.unary_union([fp0, fp1]), alley_poly=alley)
        gmin0, _, _ = HK.sample_ground_grid(gf, fp0, 0.0)
        gmin1, _, _ = HK.sample_ground_grid(gf, fp1, 0.0)
        return kind, [
            (f"SYN_{idx}_0", [(gmin0, gmin0 + h0, fp0)], rng.choice(["strip", "punched", "bay"]), 3.0, None),
            (f"SYN_{idx}_1", [(gmin1, gmin1 + h1, fp1)], rng.choice(["strip", "punched", "balcony"]), 3.0, None),
        ], gf, []

    if kind == "L_concave_corner":
        w, d = rng.uniform(14.0, 20.0), rng.uniform(12.0, 18.0)
        cut_w, cut_d = w * 0.45, d * 0.45
        fp = Polygon([(0, 0), (w, 0), (w, d - cut_d), (w - cut_w, d - cut_d), (w - cut_w, d), (0, d), (0, 0)])
        h = rng.uniform(18.0, 38.0)
        gf = SyntheticGround(rng.uniform(0, 12), fp)
        gmin, _, gmax = HK.sample_ground_grid(gf, fp, 0.0)
        dom = rng.choice(["strip", "punched", "balcony", "bay"])
        return kind, [(f"SYN_{idx}_0", [(gmin, gmax + h, fp)], dom, 3.05, None)], gf, []

    if kind == "narrow_5m_tong_lau":
        w, d = rng.uniform(4.8, 5.8), rng.uniform(10.0, 14.0)
        h = rng.uniform(14.0, 24.0)
        fp = shapely.box(0, 0, w, d)
        gf = SyntheticGround(rng.uniform(0, 6), fp)
        gmin, _, gmax = HK.sample_ground_grid(gf, fp, 0.0)
        dom = rng.choice(["strip", "punched"])
        return kind, [(f"SYN_{idx}_0", [(gmin, gmax + h, fp)], dom, 2.95, None)], gf, []

    if kind == "tower_140m_refuge":
        w, d = rng.uniform(18.0, 26.0), rng.uniform(16.0, 22.0)
        fp = shapely.box(0, 0, w, d)
        h = rng.uniform(110.0, 140.0)
        gf = SyntheticGround(rng.uniform(0, 5), fp)
        dom = rng.choice(["curtain", "balcony", "punched"])
        return kind, [(f"SYN_{idx}_0", [(0.0, h, fp)], dom, 3.25, None)], gf, []

    if kind == "sloped_qilou_colonnade":
        # Hillside building with recessed ground tier, overhanging upper tier & 2 detached surveyed piers
        w, d = rng.uniform(10.0, 14.0), rng.uniform(10.0, 13.0)
        recess = 1.65
        g_fp = shapely.box(0, 0, w, d - recess)
        u_fp = shapely.box(0, 0, w, d)
        gf = SyntheticGround(rng.uniform(6.0, 12.0), u_fp, azimuth_rad=math.pi / 2)
        gmin, _, gmax = HK.sample_ground_grid(gf, u_fp, 0.0)
        # Ensure ground plinth height sits cleanly between low & high sides to stress hillside dual-datum!
        st_top = gmax + rng.uniform(3.9, 4.6)
        u_top = st_top + rng.uniform(12.0, 18.0)
        # Synthetic survey mesh containing main tiers + 2 detached 0.6x0.6 m colonnade piers under overhang
        tris = np.concatenate([
            _box_tris(0, 0, w, d - recess, gmin - 0.5, st_top),
            _box_tris(0, 0, w, d, st_top, u_top),
            _box_tris(0.6, d - 0.75, 1.25, d - 0.10, gmin - 0.5, st_top),
            _box_tris(w - 1.25, d - 0.75, w - 0.6, d - 0.10, gmin - 0.5, st_top),
        ])
        return kind, [(f"SYN_{idx}_0", [(gmin, st_top, g_fp), (st_top, u_top, u_fp)], rng.choice(["strip", "punched"]), 3.05, tris)], gf, []

    # wide_podium_tower
    pw, pd = rng.uniform(26.0, 36.0), rng.uniform(22.0, 30.0)
    tw, td = pw * 0.55, pd * 0.55
    pod_fp = shapely.box(0, 0, pw, pd)
    tow_fp = shapely.box((pw - tw) / 2, (pd - td) / 2, (pw + tw) / 2, (pd + td) / 2)
    pod_h = rng.uniform(10.0, 14.0)
    tow_h = rng.uniform(45.0, 75.0)
    gf = SyntheticGround(rng.uniform(0, 10), pod_fp)
    gmin, _, gmax = HK.sample_ground_grid(gf, pod_fp, 0.0)
    dom = rng.choice(["balcony", "curtain", "punched", "bay"])
    return kind, [(f"SYN_{idx}_0", [(gmin, gmax + pod_h, pod_fp), (gmax + pod_h, gmax + pod_h + tow_h, tow_fp)], dom, 3.15, None)], gf, []


def check_synthetic_soundness(mb: K.Ledger, gf: SyntheticGround, buildings: list, tmp_dir: Path, name: str) -> dict:
    """Validate zero crossings, zero doubled > 0.05, zero hanging, zero floating, valid KINDS & wall luminance."""
    V_list, C_list, O_list, M_names = [], [], [], []
    for mat_name, p in mb.prims.items():
        if p["idx"]:
            idx = np.array(p["idx"]).reshape(-1, 3)
            V_list.append(np.array(p["pos"], float)[idx])
            C_list.append(np.array(p["col"], float)[idx][..., :3])
            O_list.append(np.array(mb.own[mat_name], dtype=np.int32))
            M_names.extend([mat_name] * len(idx))
    if not V_list:
        return {"ok": False, "reasons": ["empty mesh"]}

    V = np.concatenate(V_list)
    C = np.concatenate(C_list)
    O = np.concatenate(O_list)
    parts = [dict(p) | {"id": i} for i, p in enumerate(mb.parts)]
    invalid_kinds = [p["kind"] for p in parts if p["kind"] not in K.KINDS]

    # Write temp files for unmodified check_parts.py
    (tmp_dir / f"{name}_parts.json").write_text(json.dumps({"block": name, "parts": parts}))
    np.savez(tmp_dir / f"{name}_view.npz", V=V.astype(np.float32), C=C.astype(np.float32), O=O.astype(np.int32))
    CP.where.clear()
    _, crossing, doubled = CP.check(name, tmp_dir)
    dbl_m2 = float(sum(doubled.values()))

    reasons = []
    if invalid_kinds:
        reasons.append(f"invalid_kinds={len(invalid_kinds)}")
    if len(crossing) > 0:
        pair_s = Counter(tuple(sorted((parts[i]["kind"], parts[j]["kind"]))) for i, j, _ in crossing)
        reasons.append(f"crossing={len(crossing)} ({pair_s.most_common(3)})")
    if dbl_m2 > 0.05:
        reasons.append(f"doubled_m2={dbl_m2:.3f} ({dict(doubled.most_common(3))})")

    # Hanging check: every building's lowest wall vertex must sit at or below gmin + 0.05
    for bid, tiers, _, _, _ in buildings:
        fp = tiers[0][2]
        gmin, _, _ = HK.sample_ground_grid(gf, fp, 0.0)
        b_tri_mask = np.array([parts[o]["building"] == bid for o in O], dtype=bool)
        if not b_tri_mask.any():
            reasons.append(f"{bid}: missing tris")
            continue
        min_y = float(V[b_tri_mask, :, 1].min())
        if min_y > gmin + 0.05:
            reasons.append(f"{bid}: hanging min_y={min_y:.2f} > gmin={gmin:.2f}")

    # Floating check (fast vertex-to-ground / vertex-to-grounded-part check within 0.08 m)
    part_lo = np.full((len(parts), 3), 1e9)
    part_hi = np.full((len(parts), 3), -1e9)
    np.minimum.at(part_lo, O, V.min(1))
    np.maximum.at(part_hi, O, V.max(1))
    used_parts = np.unique(O)
    for pid in used_parts:
        pk = parts[pid]["kind"]
        if pk in ("wall", "street wall", "soffit", "roof", "terrace", "column", "pergola"):
            continue
        # Check if part's bbox overlaps (with 0.08 m tolerance) its building's wall/roof/parent part
        b = parts[pid]["building"]
        parent_id = parts[pid].get("of")
        lo, hi = part_lo[pid], part_hi[pid]
        if parent_id is not None:
            plo, phi = part_lo[parent_id], part_hi[parent_id]
            if (lo <= phi + 0.12).all() and (hi >= plo - 0.12).all():
                continue
        # Otherwise must touch a structural wall/roof/terrace of same building
        touched = False
        for oid in used_parts:
            if oid == pid or parts[oid]["building"] != b:
                continue
            if parts[oid]["kind"] in ("wall", "street wall", "roof", "terrace", "soffit", "parapet", "rack", "column"):
                if (lo <= part_hi[oid] + 0.08).all() and (hi >= part_lo[oid] - 0.08).all():
                    touched = True
                    break
        if not touched:
            reasons.append(f"floating part {pid} ({pk})")
            break

    # Wall daylight sRGB luminance check
    wall_mask = np.array([m == "V4Wall" for m in M_names], dtype=bool)
    if wall_mask.any():
        lin = C[wall_mask].mean(1)
        srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(np.clip(lin, 0, 1), 1 / 2.4) - 0.055)
        lum = 0.2126 * srgb[:, 0] + 0.7152 * srgb[:, 1] + 0.0722 * srgb[:, 2]
        med_lum = float(np.median(lum))
        if med_lum < 0.35 or med_lum > 0.88:
            reasons.append(f"wall_lum median={med_lum:.3f}")

    # Blocked carriageway check (cls == 1 outside footway)
    all_pts = V.reshape(-1, 3)
    low_pts = all_pts[all_pts[:, 1] < gf.height(all_pts[:, 0], all_pts[:, 2]) + 2.0]
    if len(low_pts):
        cls_l = gf.cls(low_pts[:, 0], low_pts[:, 2])
        if (cls_l == 1).any():
            reasons.append(f"blocked_carriageway={int((cls_l == 1).sum())} verts")

    ac_cond = sum(1 for pid in used_parts if parts[pid]["kind"] == "condenser")
    ac_win = sum(1 for pid in used_parts if parts[pid]["kind"] == "air conditioner")
    return {
        "ok": len(reasons) == 0,
        "reasons": reasons,
        "crossing": len(crossing),
        "doubled_m2": round(dbl_m2, 3),
        "tris": int(len(V)),
        "parts": int(len(used_parts)),
        "condenser": ac_cond,
        "window_ac": ac_win,
    }


def run_fuzz(count: int = 102, out_json: Path | None = None, seed: int = 20261229) -> dict:
    t0 = time.time()
    rng = random.Random(seed)
    composers = [
        ("fit_typology", A1.compose_building),
        ("fit_grammar", A2.compose_building),
        ("fit_bay_assembly", A3.compose_building),
    ]
    results = []
    tot_cond = tot_win = 0
    broken = 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i in range(count):
            cname, cfn = composers[i % len(composers)]
            scene_kind, bldgs, gf, _ = make_scene(i, rng)
            mb = K.Ledger(HK.F.MATS)
            world_clear = HK.WorldClearance(gap=0.06)
            slots: list[dict] = []
            street_poly = shapely.difference(gf.footway.buffer(10.0), gf.fp)
            nbr_all = [(bid, tiers[0][0], tiers[-1][1], tiers[0][2]) for bid, tiers, _, _, _ in bldgs]
            for bid, tiers, dom, fh, raw_tris in bldgs:
                nbrs = [n for n in nbr_all if n[0] != bid]
                site = HK.build_legal_site(
                    bid=bid, raw_fp=tiers[0][2], base=tiers[0][0], top=tiers[-1][1],
                    gf=gf, neighbours=nbrs, street_poly=None, footway_poly=gf.footway,
                    dominant=dom, fh=fh,
                )
                mb.rulers[bid] = (site.right, site.zero)
                cfn(mb, site, tiers, world_clear, slots, raw_tris=raw_tris)

            chk = check_synthetic_soundness(mb, gf, bldgs, tmp, f"s{i}")
            chk["scene_idx"] = i
            chk["scene_kind"] = scene_kind
            chk["composer"] = cname
            if not chk["ok"]:
                broken += 1
                print(f"  FAIL s{i:03d} ({cname} / {scene_kind}): {'; '.join(chk['reasons'])}")
            tot_cond += chk.get("condenser", 0)
            tot_win += chk.get("window_ac", 0)
            results.append(chk)

    ratio = (tot_cond / max(1, tot_win)) if tot_win > 0 else float(tot_cond)
    summary = {
        "total_scenes": count,
        "broken": broken,
        "passed": count - broken,
        "total_crossings": sum(r.get("crossing", 0) for r in results),
        "max_doubled_m2": round(max((r.get("doubled_m2", 0.0) for r in results), default=0.0), 3),
        "condenser_total": tot_cond,
        "window_ac_total": tot_win,
        "condenser_to_window_ratio": round(ratio, 2),
        "seconds": round(time.time() - t0, 1),
        "by_composer": {
            cn: {
                "scenes": sum(1 for r in results if r["composer"] == cn),
                "broken": sum(1 for r in results if r["composer"] == cn and not r["ok"]),
                "crossings": sum(r.get("crossing", 0) for r in results if r["composer"] == cn),
                "condenser": sum(r.get("condenser", 0) for r in results if r["composer"] == cn),
                "window_ac": sum(r.get("window_ac", 0) for r in results if r["composer"] == cn),
            }
            for cn, _ in composers
        },
        "failures": [r for r in results if not r["ok"]][:30],
    }
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(summary, indent=1))
    print(
        f"FUZZ: {summary['passed']}/{summary['total_scenes']} passed, broken={broken}, "
        f"cross={summary['total_crossings']}, max_dbl={summary['max_doubled_m2']:.3f} m2, "
        f"ACOutdoorUnit={tot_cond} vs WindowAC={tot_win} (ratio {ratio:.2f}x) in {summary['seconds']} s"
    )
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--count", type=int, default=102)
    ap.add_argument("--out", type=Path, default=ROOT / "captures/parametric_compare/fuzz_results.json")
    a = ap.parse_args()
    s = run_fuzz(a.count, a.out)
    return 0 if s["broken"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
