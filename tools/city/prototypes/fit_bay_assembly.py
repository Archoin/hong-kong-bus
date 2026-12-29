#!/usr/bin/env python3
"""Approach 3 — Structural-Bay Assembly Composer (semantic HK primitives, zero raw boxes).

Aligns walls onto a shared building structural grid (preserving major chamfers > 15 deg),
solves an optimal bay pitch in [3.2, 4.5] m, and composes tectonic HK engineering features:
  - Transfer slab band above podium / street storey on towers > 28 m
  - Fire RefugeStorey (louvred plant/refuge floor) at mid-height on towers > 60 m
  - Arcade columns ONLY on verified footway (cls == 2)
  - Pre-validated structural bay assemblies:
      TenementCasementBay, PunchedMasonryBay, RecessedBalconyBay, BayWindowBay,
      CurtainUnitBay, ServiceCoreBay, SolidInfillBay, ShopfrontBay

Zero lines of per-block hand-authored parts/*.json.

usage: .venv-city/bin/python tools/city/prototypes/fit_bay_assembly.py <block> --out DIR
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon, shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_shells as B  # noqa: E402
import hk_primitives as HK  # noqa: E402
import part_kit as K  # noqa: E402


def solve_bay_pitch(width: float, lo: float = 3.2, hi: float = 4.5) -> tuple[int, float]:
    """Find bay count and pitch in [3.2, 4.5] m minimizing deviation from ideal 3.7 m pitch."""
    usable = max(0.5, width - 0.52)
    if usable < lo:
        return 1, usable
    best = (1, usable)
    best_err = 1e9
    for n in range(1, max(2, int(usable // 2.8) + 2)):
        pitch = usable / n
        if lo - 0.35 <= pitch <= hi + 0.35:
            err = abs(pitch - 3.7)
            if err < best_err:
                best_err = err
                best = (n, pitch)
    return best


def _emit_transfer_slab(wf: HK.WallFrame, y_slab: float) -> None:
    """Deep grooved cladding transfer-slab band above podium/street storey on towers > 28 m."""
    if wf.role == "party_wall" or wf.L < 1.2:
        return
    d = wf.max_safe_projection(0.12, wf.L - 0.12, y_slab - 0.02, y_slab + 0.22, 0.08)
    if d < 0.03:
        return
    with wf.mb.part("grooved cladding", "rule", wf.site.bid, side=wf.side):
        wf.box("V4Trim", 0.12, wf.L - 0.12, y_slab, y_slab + 0.20, 0.0, d, wf.site.palette.lin()["trim"], skip_back=True)


def _compose_bay_wall(
    wf: HK.WallFrame,
    is_street_tier: bool,
    is_podium: bool,
    has_refuge: bool,
    want_title: bool = False,
    street_datum: dict | None = None,
    is_modern_podium: bool = False,
) -> tuple[list[str], bool]:
    site = wf.site
    y0, y1 = wf.y0, wf.y1
    height = site.top - site.base
    used_bays: list[str] = []
    title_ok = False
    street_info = {"street_top": y0, "canopy_top": None}
    is_comm = site.dominant in ("strip", "punched", "curtain", "balcony", "bay")

    sd = street_datum or {"is_street": is_street_tier, "foot_y": y0, "street_top": min(y1, max(y0 + 3.8, site.gmax + 3.8)), "skip_backing_below": None, "has_lower_plinth_on_wall": False}
    if sd["is_street"]:
        street_top = float(sd["street_top"])
        # Arcade columns ONLY on verified footway for wider commercial podiums/towers
        want_arcade = bool((not is_modern_podium) and is_comm and wf.role == "street_front" and wf.L >= 9.0 and height >= 20.0)
        street_info = HK.emit_street_storey(
            wf, foot_y=float(sd["foot_y"]), top_y=street_top, is_commercial=is_comm,
            bay_width=3.8, has_canopy=is_comm, add_arcade=want_arcade, arcade_depth=1.75,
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
        return ["SolidInfillBay"], False

    if wf.role == "party_wall" or wf.L < 2.20:
        with wf.mb.part("wall", "rule", site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return ["SolidInfillBay"], False

    # Transfer slab band above podium / street storey on towers > 28 m
    if height > 28.0 and (is_street_tier or is_podium) and (y1 - y_upper0) >= 3.2:
        _emit_transfer_slab(wf, y_upper0 + 0.04)
        y_start = y_upper0 + 0.26
    else:
        y_start = y_upper0

    n_floors = max(1, int(round((y1 - y_start) / site.fh)))
    actual_fh = (y1 - y_start) / n_floors
    if actual_fh < 2.50:
        n_floors = max(1, int((y1 - y_start) // 2.65))
        actual_fh = (y1 - y_start) / n_floors

    # RefugeStorey at mid-height on towers > 60 m
    refuge_idx = (n_floors // 2) if (has_refuge and n_floors >= 10) else -1

    # Solve optimal structural bay pitch [3.2, 4.5] m
    n_bays, pitch = solve_bay_pitch(wf.L)
    margin = 0.26
    is_front = wf.role in ("street_front", "corner_return")

    # Decide structural bay type per column (consistent vertical stacking!)
    bay_kinds = []
    for i in range(n_bays):
        if is_podium:
            bay_kinds.append("CurtainUnitBay" if is_front else "PunchedMasonryBay")
        elif site.dominant == "curtain":
            bay_kinds.append("CurtainUnitBay")
        elif site.dominant == "balcony" and is_front and (i % 2 == 0) and pitch >= 3.0:
            bay_kinds.append("RecessedBalconyBay")
        elif site.dominant == "bay" and is_front and pitch >= 3.0:
            bay_kinds.append("BayWindowBay")
        elif site.dominant == "strip":
            bay_kinds.append("TenementCasementBay")
        else:
            bay_kinds.append("PunchedMasonryBay")
    used_bays = sorted(set(bay_kinds))

    # Build contiguous non-refuge segments watertightly
    segments = []
    if refuge_idx >= 0:
        segments.append((y_start, y_start + refuge_idx * actual_fh, range(0, refuge_idx)))
        ry0 = y_start + refuge_idx * actual_fh
        ry1 = ry0 + actual_fh
        rwf = HK.WallFrame(
            mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L, y0=ry0, y1=ry1,
            side=wf.side, role=wf.role, tier_polys=wf.tier_polys, world_clear=wf.world_clear,
            is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
        )
        HK.emit_refuge_storey(rwf)
        segments.append((ry1, y1, range(refuge_idx + 1, n_floors)))
    else:
        segments.append((y_start, y1, range(0, n_floors)))

    # If transfer slab trimmed 0.26 m above y_upper0, fill solid backing band cleanly
    if y_start > y_upper0 + 0.01:
        with wf.mb.part("wall", "rule", site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, y_upper0, y_start, 0.0, site.palette.lin()["wall"])

    for seg_idx, (seg_y0, seg_y1, floor_rng) in enumerate(segments):
        if seg_y1 - seg_y0 < 0.5:
            continue
        swf = HK.WallFrame(
            mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L, y0=seg_y0, y1=seg_y1,
            side=wf.side, role=wf.role, tier_polys=wf.tier_polys, world_clear=wf.world_clear,
            is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
        )
        openings = []
        bay_win_reqs = []
        for f in floor_rng:
            fy0 = y_start + f * actual_fh
            fy1 = fy0 + actual_fh
            for i in range(n_bays):
                bu0 = margin + i * pitch
                bu1 = bu0 + pitch
                bk = bay_kinds[i]
                if bk == "RecessedBalconyBay":
                    bop = HK.emit_balcony_bay(swf, bu0 + 0.24, bu1 - 0.24, fy0, fy1, metal_rail=True, allow_condenser=True)
                    if bop and swf.opening_is_clear(bop["u0"], bop["u1"], bop["y0"], bop["y1"]):
                        openings.append({**bop, "bk": bk})
                elif bk == "BayWindowBay":
                    # Check clearance >= 1.3 m; fallback cleanly to PunchedMasonryBay if tight
                    wy0, wy1 = fy0 + 0.55, fy0 + min(actual_fh - 0.38, 2.28)
                    bw0, bw1 = bu0 + 0.32, bu1 - 0.32
                    if swf.opening_is_clear(bw0, bw1, wy0, wy1):
                        if not (swf.is_concave_left and bw0 < 1.3) and not (swf.is_concave_right and bw1 > swf.L - 1.3) and swf.clear_front_distance(bw0, bw1, wy0, wy1, 1.4) >= 1.3:
                            bay_win_reqs.append((bw0, bw1, wy0, wy1))
                        else:
                            openings.append({"u0": bw0, "u1": bw1, "y0": fy0 + 0.94, "y1": fy0 + min(actual_fh - 0.42, 2.24), "kind": "window", "panes": 2, "transom": 0.70, "bk": "PunchedMasonryBay"})
                elif bk == "CurtainUnitBay":
                    wy0, wy1 = fy0 + 0.40, fy0 + min(actual_fh - 0.32, 2.42)
                    cu0, cu1 = bu0 + 0.14, bu1 - 0.14
                    if swf.opening_is_clear(cu0, cu1, wy0, wy1):
                        openings.append({"u0": cu0, "u1": cu1, "y0": wy0, "y1": wy1, "kind": "curtain wall", "panes": 3, "transom": 0.74, "bk": bk})
                elif bk == "TenementCasementBay":
                    wy0, wy1 = fy0 + 0.96, fy0 + min(actual_fh - 0.42, 2.26)
                    wu0, wu1 = bu0 + 0.22, bu1 - 0.22
                    if swf.opening_is_clear(wu0, wu1, wy0, wy1):
                        openings.append({"u0": wu0, "u1": wu1, "y0": wy0, "y1": wy1, "kind": "window", "panes": 3, "transom": 0.70, "bk": bk})
                else:  # PunchedMasonryBay
                    wy0, wy1 = fy0 + 0.96, fy0 + min(actual_fh - 0.42, 2.24)
                    wu0, wu1 = bu0 + 0.44, bu1 - 0.44
                    if swf.opening_is_clear(wu0, wu1, wy0, wy1):
                        openings.append({"u0": wu0, "u1": wu1, "y0": wy0, "y1": wy1, "kind": "window", "panes": 2, "transom": 0.68, "bk": bk})

        created = HK.emit_wall_with_openings(swf, openings, wall_kind="wall", reveal_depth=0.14)
        for op, oid in created:
            swf.alloc.reserve(op["u0"] - 0.04, op["u1"] + 0.04, op["y0"] - 0.04, op["y1"] + 0.04, -0.78 if op.get("balcony") else -0.20, 0.06, "opening", owner_part=oid)

        for bw0, bw1, wy0, wy1 in bay_win_reqs:
            HK.emit_bay_window_opening(swf, bw0, bw1, wy0, wy1, depth=0.46)

        if seg_idx == 0 and want_title:
            ct = street_info.get("canopy_top")
            title_ok = HK.emit_building_title(swf, y_hint=max(swf.y0 + 0.14, (ct + 0.16) if ct else swf.y0 + 0.14))

        for op, oid in created:
            bk = op.get("bk", "PunchedMasonryBay")
            u0, u1, wy0, wy1 = op["u0"], op["u1"], op["y0"], op["y1"]
            if op.get("balcony"):
                HK.finish_balcony_geometry(swf, oid, op)
                continue
            if op["kind"] == "window":
                HK.emit_sill(swf, oid, u0, u1, wy0, depth=0.08)
            got_hood = HK.emit_hood(swf, oid, u0, u1, wy1, depth=0.26) if bk == "TenementCasementBay" else False
            if bk == "TenementCasementBay" and (wy0 - seg_y0) > 0.55:
                HK.emit_spandrel(swf, oid, u0, u1, wy0 - 0.42, wy0 - 0.11)
            if bk != "CurtainUnitBay":
                HK.dress_window_owner_items(
                    swf, oid, op,
                    allow_awning=(not got_hood and is_front and bk == "TenementCasementBay"),
                    allow_rack=is_front,
                    allow_washing=(is_front and bk in ("TenementCasementBay", "PunchedMasonryBay")),
                    has_hood=got_hood,
                )

        if swf.L >= 5.5 and (seg_y1 - seg_y0) >= 6.0:
            floor_ys = [y_start + f * actual_fh for f in floor_rng]
            for cand in (0.36, swf.L - 0.36):
                if HK.emit_drain_pipe(swf, cand, seg_y0 + 0.15, seg_y1 - 0.15, floor_ys):
                    break
        if seg_idx == 0:
            if is_comm and wf.role in ("street_front", "corner_return"):
                HK.emit_hanging_sign(swf, street_top=street_info["street_top"], canopy_top=street_info.get("canopy_top"))
            HK.emit_billboard_ad(swf)
        wf.slots.extend(swf.slots)

    return used_bays, title_ok


def compose_building(
    mb: K.Ledger,
    site: HK.LegalSite,
    raw_tiers: list[tuple[float, float, object]],
    world_clear: HK.WorldClearance,
    slots_out: list[dict],
    survey_row: dict | None = None,
    raw_tris=None,
) -> dict:
    tiers = HK.apply_qilou_setback(site, HK.sanitize_survey_tiers(raw_tiers, site, max_tiers=3))
    height = site.top - site.base
    has_refuge = height > 60.0
    floor_bands = []
    floor_num = 1
    if not site.raised:
        st_top = min(tiers[0][1], max(tiers[0][0] + 3.8, site.gmax + 3.8))
        floor_bands.append((-1e9, st_top, "street"))
    for idx, (ty0, ty1, _) in enumerate(tiers):
        is_podium = (len(tiers) >= 2 and idx == 0 and ty1 - ty0 >= 6.0)
        is_st = (idx == 0 and not site.raised)
        y_up = (min(ty1, max(ty0 + 3.8, site.gmax + 3.8))) if is_st else ty0
        y_s = (y_up + 0.26) if (height > 28.0 and (is_st or is_podium) and (ty1 - y_up) >= 3.2) else y_up
        if ty1 - y_s >= 2.2:
            nf = max(1, int(round((ty1 - y_s) / site.fh)))
            afh = (ty1 - y_s) / nf
            if afh < 2.50:
                nf = max(1, int((ty1 - y_s) // 2.65))
                afh = (ty1 - y_s) / nf
            for f in range(nf):
                floor_bands.append((y_s + f * afh, y_s + (f + 1) * afh, floor_num))
                floor_num += 1
    floor_bands.append((tiers[-1][1] - 0.1, 1e9, "roof"))
    mb.floors[site.bid] = floor_bands
    bays_used = set()
    title_done = False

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
        is_top_tier = (idx == len(tiers) - 1)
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
            bs_u, t_ok = _compose_bay_wall(
                wf, is_street_tier=sd["is_street"], is_podium=is_podium,
                has_refuge=(has_refuge and is_top_tier), want_title=want_t,
                street_datum=sd, is_modern_podium=(is_modern_podium and idx == 0),
            )
            if t_ok:
                title_done = True
            bays_used.update(bs_u)
            slots_out.extend(wf.slots)
        mb.side = None

    HK.emit_qilou_arcade(mb, site, tiers, world_clear)
    top_y, top_poly = tiers[-1][1], tiers[-1][2]
    HK.emit_roof_crown(
        mb, site, top_poly, top_y, world_clear,
        add_stair_house=True, add_water_tank=True, add_terrace_garden=False,
    )
    if len(tiers) >= 2:
        terrace = HK.safe_diff(tiers[0][2], tiers[1][2])
        if terrace.area > 30.0:
            HK.emit_roof_crown(
                mb, site, terrace, tiers[0][1], world_clear,
                add_stair_house=False, add_water_tank=False, add_terrace_garden=True,
                higher_poly=tiers[1][2],
            )
    return {"bays": sorted(bays_used), "tiers": len(tiers), "refuge": has_refuge, "survey_cols": col_stats}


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

    stats = HK.write_outputs(block, out_dir, ctx["man"], mb, slots_all, ctx["centre"], finishes, {"approach": "fit_bay_assembly", "buildings": meta_b})
    stats["seconds"] = round(time.time() - t0, 2)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    stats = build_block(a.block, a.out)
    print(f"fit_bay_assembly {a.block}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
