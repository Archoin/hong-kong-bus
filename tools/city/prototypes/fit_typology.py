#!/usr/bin/env python3
"""Approach 1 — Clean Typology Composer (semantic HK primitives, zero raw boxes).

Classifies each building into 1 of 6 HK typologies using coarse building-level priors only:
  - utilitarian_low          (height < 18 m, compact/service)
  - commercial_curtain       (curtain wall dominant or tall office > 45 m)
  - podium_tower_residential (tall residential tower > 36 m on wider podium)
  - stepped_composite        (mixed podium + shaft commercial/residential)
  - tong_lau_strip           (low/mid-rise tenement with continuous casement strips)
  - tong_lau_punched         (low/mid-rise tenement with paired punched masonry windows)

Massing collapses to 2-3 clean nested legal tiers. Emits exclusively via hk_primitives.py.
Zero lines of per-block hand-authored parts/*.json.

usage: .venv-city/bin/python tools/city/prototypes/fit_typology.py <block> --out DIR
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_v4_lod_pilot as P  # noqa: E402
import hk_primitives as HK  # noqa: E402
import part_kit as K  # noqa: E402


def classify_typology(site: HK.LegalSite, tiers: list[tuple[float, float, object]]) -> str:
    h = site.top - site.base
    fp_a = float(site.omega_ground.area)
    if site.dominant == "curtain" or (h > 45.0 and fp_a > 500.0):
        return "commercial_curtain"
    if h < 16.0 and fp_a < 180.0:
        return "utilitarian_low"
    if len(tiers) >= 2 and h > 36.0 and site.dominant in ("balcony", "bay", "punched"):
        return "podium_tower_residential"
    if len(tiers) >= 2 and h > 22.0:
        return "stepped_composite"
    if site.dominant == "punched":
        return "tong_lau_punched"
    return "tong_lau_strip"


def _place_typology_wall(
    wf: HK.WallFrame,
    typology: str,
    is_street_tier: bool,
    is_podium: bool,
    want_title: bool = False,
    street_datum: dict | None = None,
    is_modern_podium: bool = False,
) -> bool:
    """Compose one wall face of one tier exclusively from semantic HK primitives."""
    site = wf.site
    y0, y1 = wf.y0, wf.y1
    h_span = y1 - y0
    if h_span < 0.5:
        return False

    # Street-storey composition (per-wall hillside datum + TodoMark artwork slots)
    street_info = {"street_top": y0, "canopy_top": None}
    is_comm = typology in ("commercial_curtain", "stepped_composite", "tong_lau_strip", "tong_lau_punched", "podium_tower_residential")
    sd = street_datum or {"is_street": is_street_tier, "foot_y": y0, "street_top": min(y1, max(y0 + 3.8, site.gmax + 3.8)), "skip_backing_below": None, "has_lower_plinth_on_wall": False}
    if sd["is_street"]:
        street_top = float(sd["street_top"])
        street_info = HK.emit_street_storey(
            wf,
            foot_y=float(sd["foot_y"]),
            top_y=street_top,
            is_commercial=is_comm,
            bay_width=4.0 if typology == "commercial_curtain" else 3.6,
            has_canopy=(is_comm and typology != "utilitarian_low"),
            add_arcade=False,
            is_modern_podium=is_modern_podium,
            skip_backing_below=sd.get("skip_backing_below"),
            has_lower_plinth_on_wall=bool(sd.get("has_lower_plinth_on_wall")),
        )
        y_upper0 = street_top
    else:
        y_upper0 = y0

    if y1 - y_upper0 < 2.2:
        if y1 > y_upper0 + 0.05:
            with wf.mb.part("wall", "rule", site.bid, side=wf.side):
                wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return False

    # Party walls or ultra-narrow returns stay plain top-to-bottom (zero blank_pct penalty)
    if wf.role == "party_wall" or wf.L < 2.20 or (y1 - y_upper0) < 2.2:
        with wf.mb.part("wall", "rule", site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return False

    # Single building-wide uniform storey height & window vertical rhythm (0 window_jump)
    fh = site.fh
    n_floors = max(1, int(round((y1 - y_upper0) / fh)))
    actual_fh = (y1 - y_upper0) / n_floors
    if actual_fh < 2.45:
        n_floors = max(1, int((y1 - y_upper0) // 2.6))
        actual_fh = (y1 - y_upper0) / n_floors

    # Build temporary sub-frame spanning only upper wall [y_upper0, y1]
    uwf = HK.WallFrame(
        mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L,
        y0=y_upper0, y1=y1, side=wf.side, role=wf.role,
        tier_polys=wf.tier_polys, world_clear=wf.world_clear,
        is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
    )

    if typology == "commercial_curtain":
        sill_rel, head_rel = 0.38, min(actual_fh - 0.32, 2.45)
        bay_w, margin = 2.6, 0.28
        kind, panes, transom = "curtain wall", 2, 0.72
        use_hood, use_spandrel, dress_owner = False, True, False
    elif typology in ("tong_lau_strip", "stepped_composite") and not is_podium:
        sill_rel, head_rel = 0.96, min(actual_fh - 0.42, 2.26)
        bay_w, margin = 3.2, 0.38
        kind, panes, transom = "window", 3, 0.70
        use_hood, use_spandrel, dress_owner = True, True, True
    elif typology == "podium_tower_residential" and not is_podium:
        sill_rel, head_rel = 0.94, min(actual_fh - 0.40, 2.24)
        bay_w, margin = 3.0, 0.56
        kind, panes, transom = "window", 2, 0.70
        use_hood, use_spandrel, dress_owner = False, False, True
    elif is_podium:
        sill_rel, head_rel = 0.75, min(actual_fh - 0.38, 2.35)
        bay_w, margin = 3.2, 0.45
        kind, panes, transom = "curtain wall", 3, 0.74
        use_hood, use_spandrel, dress_owner = False, True, False
    else:  # tong_lau_punched / utilitarian_low
        sill_rel, head_rel = 0.96, min(actual_fh - 0.42, 2.24)
        bay_w, margin = 2.8, 0.52
        kind, panes, transom = "window", 2, 0.68
        use_hood, use_spandrel, dress_owner = False, False, (typology != "utilitarian_low")

    n_bays = max(1, int(round((uwf.L - 0.60) / bay_w)))
    bw = (uwf.L - 0.60) / n_bays
    openings = []
    for f in range(n_floors):
        fy0 = y_upper0 + f * actual_fh
        wy0, wy1 = fy0 + sill_rel, fy0 + head_rel
        for i in range(n_bays):
            u0 = 0.30 + i * bw + margin * 0.5
            u1 = 0.30 + (i + 1) * bw - margin * 0.5
            if u1 - u0 >= 0.55 and uwf.opening_is_clear(u0, u1, wy0, wy1):
                openings.append({
                    "u0": u0, "u1": u1, "y0": wy0, "y1": wy1,
                    "kind": kind, "panes": max(1, panes), "transom": transom,
                    "floor_idx": f, "bay_idx": i, "bay_u0": 0.30 + i * bw, "bay_u1": 0.30 + (i + 1) * bw,
                })

    created = HK.emit_wall_with_openings(uwf, openings, wall_kind="wall", reveal_depth=0.14)
    # Reserve every opening first so NO fitting can ever touch or cross glazing
    for op, oid in created:
        uwf.alloc.reserve(op["u0"] - 0.04, op["u1"] + 0.04, op["y0"] - 0.04, op["y1"] + 0.04, -0.20, 0.06, "opening", owner_part=oid)

    # Building title placed before owner items so windows/AC stay clear
    title_ok = False
    if want_title:
        ct = street_info.get("canopy_top")
        title_ok = HK.emit_building_title(uwf, y_hint=max(uwf.y0 + 0.14, (ct + 0.16) if ct else uwf.y0 + 0.14))

    for op, oid in created:
        u0, u1, wy0, wy1 = op["u0"], op["u1"], op["y0"], op["y1"]
        if kind == "window":
            HK.emit_sill(uwf, oid, u0, u1, wy0, depth=0.08)
        got_hood = HK.emit_hood(uwf, oid, u0, u1, wy1, depth=0.26) if use_hood else False
        if use_spandrel and (wy0 - y_upper0) > 0.55:
            HK.emit_spandrel(uwf, oid, u0, u1, wy0 - 0.42, wy0 - 0.11)
        if dress_owner:
            # Conservative Typology dressing: primary ACOutdoorUnit + occasional FlowerRack
            HK.dress_window_owner_items(
                uwf, oid, op,
                allow_awning=(not got_hood and typology == "tong_lau_strip"),
                allow_rack=(typology != "commercial_curtain"),
                allow_washing=False,
                has_hood=got_hood,
            )

    if is_comm and wf.role in ("street_front", "corner_return"):
        HK.emit_hanging_sign(uwf, street_top=street_info["street_top"], canopy_top=street_info.get("canopy_top"))
    HK.emit_billboard_ad(uwf)
    wf.slots.extend(uwf.slots)
    return title_ok


def compose_building(
    mb: K.Ledger,
    site: HK.LegalSite,
    raw_tiers: list[tuple[float, float, object]],
    world_clear: HK.WorldClearance,
    slots_out: list[dict],
    survey_row: dict | None = None,
    raw_tris=None,
) -> dict:
    """Compose one complete building from semantic HK primitives (used by real blocks AND fuzzer)."""
    tiers = HK.apply_qilou_setback(site, HK.sanitize_survey_tiers(raw_tiers, site, max_tiers=3))
    typology = classify_typology(site, tiers)
    floor_bands = []
    floor_num = 1
    if not site.raised:
        st_top = min(tiers[0][1], max(tiers[0][0] + 3.8, site.gmax + 3.8))
        floor_bands.append((-1e9, st_top, "street"))
    for idx, (ty0, ty1, _) in enumerate(tiers):
        fy_start = (min(ty1, max(ty0 + 3.8, site.gmax + 3.8))) if (idx == 0 and not site.raised) else ty0
        if ty1 - fy_start >= 2.2:
            nf = max(1, int(round((ty1 - fy_start) / site.fh)))
            afh = (ty1 - fy_start) / nf
            if afh < 2.45:
                nf = max(1, int((ty1 - fy_start) // 2.6))
                afh = (ty1 - fy_start) / nf
            for f in range(nf):
                floor_bands.append((fy_start + f * afh, fy_start + (f + 1) * afh, floor_num))
                floor_num += 1
    floor_bands.append((tiers[-1][1] - 0.1, 1e9, "roof"))
    mb.floors[site.bid] = floor_bands
    title_done = False

    # Step 1: recover real surveyed 騎樓 colonnade piers & round podium columns BEFORE emitting street fixtures
    # so awnings/canopies/signs automatically respect their AABBs in world_clear!
    col_stats = HK.extract_and_emit_survey_columns(
        mb, site, raw_tiers, tiers, world_clear, slots_out,
        survey_row=survey_row, raw_tris=raw_tris,
    )

    for idx, (ty0, ty1, tpoly) in enumerate(tiers):
        lower = tiers[idx - 1][2] if idx > 0 else None
        upper = tiers[idx + 1][2] if idx + 1 < len(tiers) else None
        HK.emit_tier_envelope_flats(mb, site, tpoly, ty0, ty1, idx == 0, idx == len(tiers) - 1, lower, upper)
        edges = HK.wall_edges(tpoly)
        is_podium = (len(tiers) >= 2 and idx == 0 and ty1 - ty0 >= 6.0)
        is_modern_podium = bool(is_podium and float(site.omega_ground.area) >= 350.0)
        is_roof_cap = (idx > 0 and tpoly.area < 22.0)
        roles = ["party_wall" if is_roof_cap else HK.detect_wall_role(site, a, b, n, L, ty0, ty1) for a, b, n, L in edges]
        primary_ei = max((i for i, r in enumerate(roles) if r == "street_front" and edges[i][3] >= 4.0), key=lambda i: edges[i][3], default=-1)
        for ei, (a, b, n, L) in enumerate(edges):
            side = HK.side_name(n, site.bearing)
            role = roles[ei]
            cl, cr = HK.is_concave_corner(edges, ei)
            sd = HK.compute_wall_street_datum(site, tiers, idx, a, b, n, L, ty0, ty1, role)
            wf = HK.WallFrame(
                mb=mb, site=site, a=a, b=b, n=n, L=L, y0=ty0, y1=ty1,
                side=side, role=role, tier_polys=tiers, world_clear=world_clear,
                is_concave_left=cl, is_concave_right=cr,
            )
            mb.side = side
            want_t = (not title_done and idx <= 1 and not site.raised and ei == primary_ei)
            if _place_typology_wall(
                wf, typology, is_street_tier=sd["is_street"], is_podium=is_podium,
                want_title=want_t, street_datum=sd, is_modern_podium=(is_modern_podium and idx == 0),
            ):
                title_done = True
            slots_out.extend(wf.slots)
        mb.side = None

    # Crown on top tier + optional terrace garden on lower exposed roofs + Qilou overhang fascia beams
    HK.emit_qilou_arcade(mb, site, tiers, world_clear)
    top_y, top_poly = tiers[-1][1], tiers[-1][2]
    HK.emit_roof_crown(
        mb, site, top_poly, top_y, world_clear,
        add_stair_house=(typology != "utilitarian_low"),
        add_water_tank=(typology != "utilitarian_low"),
        add_terrace_garden=False,
    )
    if len(tiers) >= 2:
        terrace = HK.safe_diff(tiers[0][2], tiers[1][2])
        if terrace.area > 35.0:
            HK.emit_roof_crown(
                mb, site, terrace, tiers[0][1], world_clear,
                add_stair_house=False, add_water_tank=False, add_terrace_garden=True,
                higher_poly=tiers[1][2],
            )
    return {"typology": typology, "tiers": len(tiers), "survey_cols": col_stats}


def build_block(block: str, out_dir: Path) -> dict:
    t0 = time.time()
    ctx = HK.load_block_context(block)
    mb = K.Ledger(HK.F.MATS)
    world_clear = HK.WorldClearance(gap=0.06)
    slots_all: list[dict] = []
    finishes: dict[str, int] = {}
    meta_b: dict[str, dict] = {}

    for row in ctx["rows"]:
        bid = row["id"]
        if bid in ctx["not_bldgs"]:
            pal = HK.make_palette(bid, dominant="strip")
            HK.emit_pergola_garden(mb, bid, shape(row["footprint_geometry"]), ctx["gf"], pal)
            continue
        bs = ctx["fitted"].get(bid)
        if not bs:
            continue
        base_y = float(ctx["base"][bid])
        top_y = float(max(y1 for _, y1, _ in bs))
        prior = HK.extract_coarse_prior(bid, ctx["spec"].get("buildings", {}).get(bid), bs, base_y)
        nbrs = [n for n in ctx["all_nbrs"] if n[0] != bid]
        site = HK.build_legal_site(
            bid=bid, raw_fp=bs[0][2], base=base_y, top=top_y, gf=ctx["gf"],
            neighbours=nbrs, street_poly=ctx["street_poly"], footway_poly=ctx["footway_poly"],
            missing_podiums=ctx["missing_podiums"], bearing=prior["bearing"],
            dominant=prior["dominant"], fh=prior["fh"], wall_hint=prior["wall_hint"],
            finish_name=prior["finish"], is_landmark=(bid in ctx["landmarks"]),
            neighbour_bands=[nb for nb in ctx["all_nbr_bands"] if nb[0] != bid],
        )
        mb.rulers[bid] = (site.right, site.zero)
        finishes[bid] = site.palette.finish
        meta_b[bid] = compose_building(mb, site, bs, world_clear, slots_all, survey_row=row)

    stats = HK.write_outputs(block, out_dir, ctx["man"], mb, slots_all, ctx["centre"], finishes, {"approach": "fit_typology", "buildings": meta_b})
    stats["seconds"] = round(time.time() - t0, 2)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    stats = build_block(a.block, a.out)
    print(f"fit_typology {a.block}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
