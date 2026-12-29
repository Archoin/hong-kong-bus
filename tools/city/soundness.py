#!/usr/bin/env python3
"""Decoupled building soundness & fidelity checker.

Leaves tools/city/integrity.py and tools/city/prototypes/check_parts.py untouched.
Reports three independent axes for every building and block:

  1. soundness (0-100) + hard `broken` boolean (ZERO tolerance for defects):
       - holes, check_parts crossings, check_parts doubled faces, flicker
       - floating pieces, un-supported buildings (on_nothing), hanging walls, sunk walls
       - poking details, blocked low pavement
       - crossed windows, cut windows, jumping window rows, blank upper walls
       - self-consistent shopfront soundness against generated <block>_slots.json (when present)
       - 100% part_kit.KINDS semantic coverage (when <block>_parts.json is present)
       - wall daylight sRGB luminance in [0.35, 0.88] (no pitch-black or blown-out walls)
  2. fidelity (0-100, informational only — NEVER triggers `broken`):
       - survey section difference (shape_difference_pct)
       - top height difference (top_difference_m)
       - legacy marks/*.json shop matching
  3. legacy_integrity (0-100): exact score from unmodified integrity.py

Supports both trial build directories (--dir DIR) and standalone installed GLBs (--glb PATH).

usage:
  .venv-city/bin/python tools/city/soundness.py <block> --dir DIR [--json OUT] [--jobs N]
  .venv-city/bin/python tools/city/soundness.py <block> --glb assets/city/near/<block>.glb [--json OUT] [--jobs N]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/prototypes")]

import build_shells as B  # noqa: E402
import check_parts as CP  # noqa: E402
import integrity as I  # noqa: E402
import part_kit as K  # noqa: E402

# Hard zero-tolerance thresholds (any single violation marks broken = True)
THRESH = {
    "hole_m2": 0.2,
    "crossing": 0,
    "doubled_m2": 0.1,
    "flicker_pct": 1.0,
    "floating_m2": 0.5,
    "hanging_m": 1.0,
    "sunk_m": 1.5,
    "poking_m2": 0.5,
    "pavement_low_m2": 0.5,
    "windows_crossed_bus": 0,
    "windows_cut_pct": 5.0,
    "window_jump_pct": 5.0,
    "blank_pct": 35.0,
    "wall_lum_min": 0.35,
    "wall_lum_max": 0.88,
}

# Soundness penalties (independent of survey accuracy)
SOUND_PENALTY = {
    "hole_m2": (40.0, 0.0, 2.0),
    "crossing": (35.0, 0.0, 5.0),
    "doubled_m2": (20.0, 0.0, 1.0),
    "flicker_pct": (30.0, 0.0, 5.0),
    "floating_m2": (30.0, 0.0, 4.0),
    "hanging_m": (25.0, 0.0, 4.0),
    "sunk_m": (20.0, 0.5, 3.0),
    "poking_m2": (25.0, 0.0, 4.0),
    "pavement_low_m2": (25.0, 0.0, 3.0),
    "windows_crossed_bus": (25.0, 0.0, 2.0),
    "windows_cut_pct": (20.0, 0.0, 15.0),
    "window_jump_pct": (15.0, 0.0, 15.0),
    "blank_pct": (15.0, 5.0, 40.0),
    "self_shop_faults": (25.0, 0.0, 3.0),
    "wall_lum_bad": (20.0, 0.0, 1.0),
}

SOUND_BROKEN_CAP = 40.0


def lin_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def wall_luminance_by_building(M: I.Mesh, own: np.ndarray, rows: list[dict]) -> dict[str, dict]:
    """Compute daylight sRGB wall luminance per building (ignores glass/dark frames/roof/trim)."""
    wall_mats = np.array([
        ("wall" in nm.lower() and "curtain" not in nm.lower() and "window" not in nm.lower() and "glass" not in nm.lower() and "todo" not in nm.lower())
        for nm in M.names
    ], dtype=bool)
    out = {}
    for bi, r in enumerate(rows):
        sel = (own == bi) & wall_mats[M.mat] & (np.abs(M.n[:, 1]) < 0.35)
        area = float(M.area[sel].sum())
        if area < 10.0:
            out[r["id"]] = {"median_lum": None, "dark_pct": 0.0, "area_m2": round(area, 1), "bad": False}
            continue
        srgb = lin_to_srgb(M.col[sel])
        lum = 0.2126 * srgb[:, 0] + 0.7152 * srgb[:, 1] + 0.0722 * srgb[:, 2]
        w = M.area[sel]
        order = np.argsort(lum)
        cw = np.cumsum(w[order])
        med = float(lum[order][np.searchsorted(cw, 0.5 * cw[-1])])
        dark_pct = 100.0 * float(w[lum < 0.22].sum()) / max(area, 1e-9)
        bad = (med < THRESH["wall_lum_min"]) or (med > THRESH["wall_lum_max"]) or (dark_pct > 25.0)
        out[r["id"]] = {
            "median_lum": round(med, 3),
            "dark_pct": round(dark_pct, 1),
            "area_m2": round(area, 1),
            "bad": bool(bad),
        }
    return out


def check_parts_by_building(block: str, folder: Path) -> tuple[dict | None, dict[str, int], dict[str, float]]:
    """Run unmodified check_parts.py and attribute crossings/doubled m2 to buildings."""
    parts_p = folder / f"{block}_parts.json"
    view_p = folder / f"{block}_view.npz"
    if not (parts_p.exists() and view_p.exists()):
        return None, {}, {}

    CP.where.clear()
    P, crossing, doubled = CP.check(block, folder)
    cross_by_b: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for i, j, _ in crossing:
        bi = P[i]["building"]
        bj = P[j]["building"]
        cross_by_b[bi] += 1
        if bj != bi:
            cross_by_b[bj] += 1
        pair_counts[tuple(sorted((P[i]["kind"], P[j]["kind"])))] += 1

    dbl_by_b: dict[str, float] = {}
    for k, s in doubled.items():
        # CP.where[k] entries are (area, part_a, part_b)
        for area, pa, pb in CP.where.get(k, ()):
            ba = P[pa]["building"]
            dbl_by_b[ba] = dbl_by_b.get(ba, 0.0) + float(area)

    # Validate 100% part_kit.KINDS semantic coverage
    invalid_kinds = [p["kind"] for p in P if p.get("kind") not in K.KINDS]
    meta = json.loads(parts_p.read_text())
    total_tris = int(meta.get("triangles", 0))
    mapped_tris = int(sum(p.get("tris", 0) for p in P))
    ac_counts = {
        "condenser": sum(1 for p in P if p.get("kind") == "condenser"),
        "air conditioner": sum(1 for p in P if p.get("kind") == "air conditioner"),
    }
    kind_counts = dict(Counter(p["kind"] for p in P))

    summary = {
        "available": True,
        "crossing": len(crossing),
        "doubled_m2": round(float(sum(doubled.values())), 3),
        "top_crossings": [f"{n}x {a} x {b}" for (a, b), n in pair_counts.most_common(8)],
        "top_doubled": [f"{s:.2f} m2 {a} on {b}" for (a, b), s in doubled.most_common(8)],
        "parts_total": len(P),
        "invalid_kinds": len(invalid_kinds),
        "total_tris": total_tris,
        "mapped_tris": mapped_tris,
        "unmapped_tris": max(0, total_tris - mapped_tris),
        "ac_counts": ac_counts,
        "kind_counts": kind_counts,
    }
    return summary, dict(cross_by_b), {k: round(v, 3) for k, v in dbl_by_b.items()}


def self_shop_soundness(block: str, folder: Path, M: I.Mesh, gf) -> tuple[dict | None, dict[str, dict]]:
    """Verify generated shopfront/door slots are self-consistent on the built mesh (floating, across, rough)."""
    slots_p = folder / f"{block}_slots.json"
    if not slots_p.exists():
        return None, {}
    data = json.loads(slots_p.read_text())
    slots = data.get("slots", [])
    shop_slots = [s for s in slots if s.get("kind") in ("shopfronts", "doors", "garage") and s.get("above_pavement", 99.0) < 1.2]
    if not shop_slots:
        return {"available": True, "checked": 0, "floating": 0, "across": 0, "rough": 0}, {}

    name_slots = [s for s in slots if s.get("kind") == "shop name"]
    awning_slots = [s for s in slots if s.get("kind") == "awnings"]
    hang_slots = [s for s in slots if s.get("mount") == "hanging"]
    per_b: dict[str, dict] = {}
    tot_flt = tot_acr = tot_rgh = 0

    for s in shop_slots:
        bid = s["building"]
        rec = per_b.setdefault(bid, {"checked": 0, "floating": 0, "across": 0, "rough": 0, "details": []})
        rec["checked"] += 1
        c = np.asarray(s["corner"], float)
        r = np.asarray(s["right"], float)
        n = np.asarray(s["normal"], float)
        w = float(s["w"])
        h = float(s["h"])
        if w < 0.3 or h < 0.5:
            continue

        # Check ground contact at lowest pavement along the shop span
        us = np.linspace(0.1, max(0.1, w - 0.1), max(3, int(w / 0.6) + 1))
        pts = np.array([c + r * u + n * 0.25 for u in us])
        g = np.asarray(gf.height(pts[:, 0], pts[:, 2]), float)
        g = g[np.isfinite(g)]
        if len(g) and (c[1] - float(g.min())) > 0.15:
            rec["floating"] += 1
            tot_flt += 1
            rec["details"].append(f"{s['id']}: floating {c[1] - float(g.min()):.2f} m")

        # Check solid geometry protruding across the shopfront bay or fascia
        mid = c + r * (w * 0.5)
        T = M.T[np.linalg.norm(M.T.mean(1) - mid, axis=1) < (w * 0.5 + 8.0)]
        if len(T):
            st = 0.08
            o = np.array([c[0], c[1], c[2]])
            top_check = h
            for ns in name_slots:
                if ns["building"] == bid and abs(np.dot(ns["normal"], n)) > 0.9:
                    nc = np.asarray(ns["corner"], float)
                    du = float(np.dot(nc - c, r))
                    if du < w and du + float(ns["w"]) > 0:
                        top_check = max(top_check, float(nc[1] + float(ns["h"]) - c[1]))
            # Exclude shop's own canvas awning overhanging the top of its opening
            top_across = h - 0.12
            for aw in awning_slots:
                if aw["building"] == bid and abs(float(np.dot(aw["normal"], n))) > 0.9:
                    ac = np.asarray(aw["corner"], float)
                    du = float(np.dot(ac - c, r))
                    if du < w and du + float(aw["w"]) > 0:
                        top_across = min(top_across, float(ac[1] - c[1] - 0.08))
            D = I.depth_map(T, o, r, n, (0.0, w), (0.0, top_check + 0.2), near=4.0, back=-2.0, step=st)
            y0i = min(D.shape[0] - 1, max(0, int(0.35 / st)))
            y1i = min(D.shape[0], max(y0i + 1, int(max(0.45, top_across) / st)))
            x0i = min(D.shape[1] - 1, max(0, int(0.20 / st)))
            x1i = min(D.shape[1], max(x0i + 1, int((w - 0.20) / st)))
            X = D[y0i:y1i, x0i:x1i]
            ok = np.isfinite(X)
            if ok.any():
                z = float(np.median(X[ok]))
                # Exclude full-height columns/piers (> 92% of opening height)
                pier = (X > z + 0.45).mean(0) > 0.92
                if (~pier).any():
                    protrude_m2 = float(((X[:, ~pier] > z + 0.45).sum()) * st * st)
                    if protrude_m2 > 0.12:
                        rec["across"] += 1
                        tot_acr += 1
                        rec["details"].append(f"{s['id']}: across {protrude_m2:.2f} m2")
                # Check roughness of backing plane (ignore thin mullion/frame steps <= 0.25 m)
                still = ok & ((X < z + 0.45) | pier)
                if still.any():
                    spread = float(np.quantile(X[still], 0.95) - np.quantile(X[still], 0.05))
                    if spread > 0.30:
                        rec["rough"] += 1
                        tot_rgh += 1
                        rec["details"].append(f"{s['id']}: rough {spread:.2f} m")

        # Hanging sign cutting into shop opening
        for hs in hang_slots:
            if hs["building"] != bid:
                continue
            hc = np.asarray(hs["corner"], float)
            hr = np.asarray(hs["right"], float)
            if abs(float(np.dot(hr, n))) < 0.7:
                continue
            du = float(np.dot(hc - c, r))
            if 0.35 < du < w - 0.35 and hc[1] < c[1] + h - 0.1:
                depth = float(np.dot(hc - c, n))
                if -0.2 < depth < 1.2:
                    rec["across"] += 1
                    tot_acr += 1
                    rec["details"].append(f"{s['id']}: hanging sign across")

    return {"available": True, "checked": len(shop_slots), "floating": tot_flt, "across": tot_acr, "rough": tot_rgh}, per_b


def score_building_soundness(r: dict, cross: int, dbl_m2: float, self_shop: dict, lum_info: dict, has_parts: bool) -> dict:
    """Compute decoupled soundness (0-100 + hard broken bool) and fidelity (0-100 informational)."""
    if r.get("missing"):
        return {
            "id": r["id"],
            "missing": True,
            "soundness": 0.0,
            "broken": True,
            "reasons": ["the building is missing"],
            "fidelity": 0.0,
            "legacy_integrity": 0.0,
            "legacy_broken": True,
            "raw": {},
        }

    m = dict(r["raw"])
    m["crossing"] = cross if has_parts else None
    m["doubled_m2"] = round(dbl_m2, 3) if has_parts else None
    m["self_shop_floating"] = self_shop.get("floating", 0)
    m["self_shop_across"] = self_shop.get("across", 0)
    m["self_shop_rough"] = self_shop.get("rough", 0)
    m["self_shop_faults"] = m["self_shop_floating"] + m["self_shop_across"] + m["self_shop_rough"]
    m["wall_median_lum"] = lum_info.get("median_lum")
    m["wall_dark_pct"] = lum_info.get("dark_pct", 0.0)
    m["wall_lum_bad"] = 1 if lum_info.get("bad") else 0

    why = []
    if m.get("hole_m2", 0.0) > THRESH["hole_m2"]:
        why.append(f"holes {m['hole_m2']:.2f} m2 > {THRESH['hole_m2']}")
    if has_parts and cross > THRESH["crossing"]:
        why.append(f"crossing {cross} pairs > 0")
    if has_parts and dbl_m2 > THRESH["doubled_m2"]:
        why.append(f"doubled {dbl_m2:.2f} m2 > {THRESH['doubled_m2']}")
    if m.get("flicker_pct", 0.0) > THRESH["flicker_pct"]:
        why.append(f"flicker {m['flicker_pct']:.2f}% > {THRESH['flicker_pct']}%")
    if m.get("floating_m2", 0.0) > THRESH["floating_m2"]:
        why.append(f"floating {m['floating_m2']:.2f} m2 > {THRESH['floating_m2']}")
    if m.get("on_nothing_m2", 0.0) > 0:
        why.append(f"on_nothing: hangs {m.get('on_nothing_gap_m', 0):.1f} m in air")
    if m.get("hanging_m", 0.0) > THRESH["hanging_m"]:
        why.append(f"hanging {m['hanging_m']:.1f} m > {THRESH['hanging_m']}")
    if m.get("sunk_m", 0.0) > THRESH["sunk_m"]:
        why.append(f"sunk {m['sunk_m']:.1f} m > {THRESH['sunk_m']}")
    if m.get("poking_m2", 0.0) > THRESH["poking_m2"]:
        why.append(f"poking {m['poking_m2']:.2f} m2 > {THRESH['poking_m2']}")
    if m.get("pavement_low_m2", 0.0) > THRESH["pavement_low_m2"]:
        why.append(f"pavement_low {m['pavement_low_m2']:.2f} m2 > {THRESH['pavement_low_m2']}")
    if m.get("windows_crossed_bus", 0) > THRESH["windows_crossed_bus"]:
        why.append(f"windows_crossed_bus {m['windows_crossed_bus']} > 0")
    if m.get("windows_cut_pct", 0.0) > THRESH["windows_cut_pct"]:
        why.append(f"windows_cut {m['windows_cut_pct']:.1f}% > {THRESH['windows_cut_pct']}%")
    if m.get("window_jump_pct", 0.0) > THRESH["window_jump_pct"]:
        why.append(f"window_jump {m['window_jump_pct']:.1f}% > {THRESH['window_jump_pct']}%")
    if m.get("blank_pct", 0.0) > THRESH["blank_pct"]:
        why.append(f"blank {m['blank_pct']:.1f}% > {THRESH['blank_pct']}%")
    if m["self_shop_faults"] > 0:
        why.append(f"self_shop_faults {m['self_shop_faults']} ({self_shop.get('details', [])[:2]})")
    if lum_info.get("bad"):
        why.append(f"wall_lum median={lum_info['median_lum']} dark={lum_info['dark_pct']}%")

    lost = 0.0
    for k, (pts, a, b) in SOUND_PENALTY.items():
        val = m.get(k)
        if val is None:
            continue
        lost += pts * float(np.clip((float(val) - a) / max(b - a, 1e-9), 0.0, 1.0))
    sound = max(0.0, 100.0 - lost)
    sound = round(min(sound, SOUND_BROKEN_CAP) if why else sound, 1)

    # Informational fidelity (NEVER triggers broken)
    shape_diff = float(m.get("shape_difference_pct", 0.0))
    top_diff = abs(float(m.get("top_difference_m", 0.0)))
    legacy_shop_miss = float(m.get("shops_missing", 0) + m.get("shops_blocked", 0) + m.get("shops_floating", 0) + m.get("shops_across", 0))
    fid_lost = (
        50.0 * float(np.clip((shape_diff - 4.0) / 36.0, 0.0, 1.0))
        + 25.0 * float(np.clip((top_diff - 0.5) / 5.5, 0.0, 1.0))
        + 25.0 * float(np.clip(legacy_shop_miss / 3.0, 0.0, 1.0))
    )
    fidelity = round(max(0.0, 100.0 - fid_lost), 1)

    return {
        "id": r["id"],
        "missing": False,
        "soundness": sound,
        "broken": bool(why),
        "reasons": why,
        "fidelity": fidelity,
        "legacy_integrity": float(r["integrity"]),
        "legacy_broken": bool(r["broken"]),
        "legacy_reasons": list(r.get("reasons", [])),
        "raw": m,
    }


def score(block: str, glb_path: Path, folder: Path | None = None, jobs: int = 6) -> dict:
    """Score a block build (folder with parts.json/view.npz/slots.json) or standalone GLB."""
    t0 = time.time()
    glb_path = Path(glb_path)
    legacy = I.score(block, glb_path, jobs=jobs)
    man = B.placements.manifest(block)
    M = I.read(glb_path, man["center"])
    gf = I.ground(block, man)
    from shapely.geometry import shape
    rows = [{"id": r["id"], "fp": shape(r["footprint_geometry"]).buffer(0)} for r in man["buildings"]]
    S = [B.load(r)[0] for r in man["buildings"]]
    shift = I.block_shift(M, S)
    own = I.owners(M, rows, S, shift)
    lums = wall_luminance_by_building(M, own, rows)

    if folder is not None:
        cp_sum, cross_b, dbl_b = check_parts_by_building(block, folder)
        ss_sum, ss_b = self_shop_soundness(block, folder, M, gf)
    else:
        cp_sum, cross_b, dbl_b = None, {}, {}
        ss_sum, ss_b = None, {}

    has_parts = cp_sum is not None
    buildings = []
    for r in legacy["buildings"]:
        bid = r["id"]
        buildings.append(score_building_soundness(
            r,
            cross_b.get(bid, 0),
            dbl_b.get(bid, 0.0),
            ss_b.get(bid, {"checked": 0, "floating": 0, "across": 0, "rough": 0}),
            lums.get(bid, {"median_lum": None, "dark_pct": 0.0, "bad": False}),
            has_parts,
        ))

    # Block-level check for unmapped triangles or invalid KINDS
    block_why = []
    if has_parts:
        if cp_sum["invalid_kinds"] > 0:
            block_why.append(f"{cp_sum['invalid_kinds']} parts have invalid KINDS")
        if cp_sum["unmapped_tris"] > 0:
            block_why.append(f"{cp_sum['unmapped_tris']} triangles unmapped to named parts")

    s_vals = np.array([b["soundness"] for b in buildings], float)
    f_vals = np.array([b["fidelity"] for b in buildings], float)
    l_vals = np.array([b["legacy_integrity"] for b in buildings], float)
    vis_w = np.array([max(1.0, float(b["raw"].get("visible_m2", 1.0))) for b in buildings], float)
    add = lambda k: round(float(sum(b["raw"].get(k, 0.0) or 0.0 for b in buildings)), 2)

    totals = {
        "buildings": len(buildings),
        "broken": int(sum(b["broken"] for b in buildings)),
        "legacy_broken": int(sum(b["legacy_broken"] for b in buildings)),
        "soundness_mean": round(float(s_vals.mean()), 1) if len(s_vals) else 0.0,
        "soundness_min": round(float(s_vals.min()), 1) if len(s_vals) else 0.0,
        "soundness_area_wt": round(float((s_vals * vis_w).sum() / vis_w.sum()), 1) if len(s_vals) else 0.0,
        "fidelity_mean": round(float(f_vals.mean()), 1) if len(f_vals) else 0.0,
        "legacy_integrity_mean": round(float(l_vals.mean()), 1) if len(l_vals) else 0.0,
        "crossing": cp_sum["crossing"] if has_parts else None,
        "doubled_m2": cp_sum["doubled_m2"] if has_parts else None,
        "hole_m2": add("hole_m2"),
        "floating_m2": add("floating_m2"),
        "hanging_m": add("hanging_m"),
        "sunk_m": add("sunk_m"),
        "poking_m2": add("poking_m2"),
        "pavement_m2": add("pavement_m2"),
        "pavement_low_m2": add("pavement_low_m2"),
        "flicker_m2": add("flicker_m2"),
        "windows_crossed_bus": int(sum(int(b["raw"].get("windows_crossed_bus", 0) or 0) for b in buildings)),
        "windows_cut_pct_mean": round(float(np.mean([b["raw"].get("windows_cut_pct", 0.0) for b in buildings])), 2) if buildings else 0.0,
        "window_jump_pct_mean": round(float(np.mean([b["raw"].get("window_jump_pct", 0.0) for b in buildings])), 2) if buildings else 0.0,
        "blank_pct_mean": round(float(np.mean([b["raw"].get("blank_pct", 0.0) for b in buildings])), 2) if buildings else 0.0,
        "shape_diff_pct_mean": round(float(np.mean([b["raw"].get("shape_difference_pct", 0.0) for b in buildings])), 2) if buildings else 0.0,
        "top_diff_m_abs_mean": round(float(np.mean([abs(b["raw"].get("top_difference_m", 0.0)) for b in buildings])), 2) if buildings else 0.0,
        "legacy_shop_faults": int(
            legacy["totals"].get("shops_blocked", 0)
            + legacy["totals"].get("shops_floating", 0)
            + legacy["totals"].get("shops_across", 0)
            + legacy["totals"].get("shops_rough", 0)
            + legacy["totals"].get("shops_missing", 0)
        ),
        "self_shop_faults": (ss_sum["floating"] + ss_sum["across"] + ss_sum["rough"]) if ss_sum else None,
        "wall_lum_bad": int(sum(1 for b in buildings if b["raw"].get("wall_lum_bad"))),
        "wall_lum_median": round(float(np.median([b["raw"]["wall_median_lum"] for b in buildings if b["raw"].get("wall_median_lum") is not None])), 3)
        if any(b["raw"].get("wall_median_lum") is not None for b in buildings) else None,
        "block_reasons": block_why,
        "ac_condenser_count": cp_sum["ac_counts"]["condenser"] if has_parts else None,
        "ac_window_count": cp_sum["ac_counts"]["air conditioner"] if has_parts else None,
    }

    return {
        "block": block,
        "glb": str(glb_path),
        "seconds": round(time.time() - t0, 1),
        "totals": totals,
        "check_parts": cp_sum,
        "self_shops": ss_sum,
        "legacy_totals": legacy["totals"],
        "buildings": buildings,
    }


def print_report(res: dict) -> None:
    t = res["totals"]
    cp_txt = f"cross={t['crossing']} dbl={t['doubled_m2']}" if t["crossing"] is not None else "cross=N/A dbl=N/A"
    ss_txt = f"self_shop={t['self_shop_faults']}" if t["self_shop_faults"] is not None else "self_shop=N/A"
    print(f"{res['block']}  {res['glb']}  ({res['seconds']} s)")
    print(
        f"  SOUNDNESS={t['soundness_mean']:.1f} (min {t['soundness_min']:.1f}, area {t['soundness_area_wt']:.1f}) "
        f"broken={t['broken']}/{t['buildings']} | {cp_txt} {ss_txt} lum_bad={t['wall_lum_bad']} (med {t['wall_lum_median']})"
    )
    print(
        f"  FIDELITY={t['fidelity_mean']:.1f} (shape {t['shape_diff_pct_mean']:.1f}%, top {t['top_diff_m_abs_mean']:.2f} m, legacy_shops {t['legacy_shop_faults']}) "
        f"| LEGACY_INTEGRITY={t['legacy_integrity_mean']:.1f} (broken {t['legacy_broken']})"
    )
    if t["ac_condenser_count"] is not None:
        print(f"  AC units: condenser(ACOutdoorUnit)={t['ac_condenser_count']}  window_ac={t['ac_window_count']}")
    for r in sorted(res["buildings"], key=lambda x: (not x["broken"], x["soundness"])):
        if r["broken"]:
            print(f"  BROKEN {r['id']} sound={r['soundness']:.1f} fid={r['fidelity']:.1f}: {'; '.join(r['reasons'])}")
    for w in t["block_reasons"]:
        print(f"  BLOCK_FAULT: {w}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--dir", type=Path, help="Trial directory containing <block>.glb, _parts.json, _view.npz, _slots.json")
    ap.add_argument("--glb", type=Path, help="Standalone GLB path (e.g. assets/city/near/<block>.glb)")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    if bool(a.dir) == bool(a.glb):
        ap.error("Specify exactly one of --dir or --glb")
    glb_path = (a.dir / f"{a.block}.glb") if a.dir else a.glb
    res = score(a.block, glb_path, folder=a.dir, jobs=min(a.jobs, 6))
    print_report(res)
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
