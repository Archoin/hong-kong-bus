#!/usr/bin/env python3
"""Approach 2 — Split-Grammar Composer (part_kit.cut() + semantic HK primitives).

Preserves 1-3 sanitized nested legal tiers (podiums, setbacks, overhangs, roof huts),
assigns geometric wall roles (street_front, corner_return, lane_side, party_wall), and
applies 8 reusable Hong Kong split grammars built on part_kit.cut() emitting exclusively
hk_primitives.py semantic parts (ACOutdoorUnit primary, RainShelter, FlowerRack, Washing,
DrainPipe, Balcony, CasementStrip, PunchedWindow, GlazedFront, Shopfront, ConcreteCanopy).

Zero lines of per-block hand-authored parts/*.json.

usage: .venv-city/bin/python tools/city/prototypes/fit_grammar.py <block> --out DIR
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import hk_primitives as HK  # noqa: E402
import part_kit as K  # noqa: E402

# 8 reusable Hong Kong split grammars using part_kit.cut() (flexible ~ weights + repeat)
HK_GRAMMARS = {
    "tong_lau_panel_strip": {"repeat": 3.4, "x": [[0.32, "wall"], ["~", "strip_spandrel"], [0.32, "wall"]]},
    "tong_lau_hood_strip": {"repeat": 3.4, "x": [[0.28, "wall"], ["~", "strip_hood"], [0.28, "wall"]]},
    "tong_lau_twin_punched": {"repeat": 3.6, "x": [[0.36, "wall"], ["~", "punched"], [0.42, "wall"], ["~", "punched"], [0.36, "wall"]]},
    "tong_lau_shaded_strip": {"repeat": 3.2, "x": [[0.30, "wall"], ["~", "strip_awning"], [0.30, "wall"]]},
    "composite_ribbon": {"repeat": 4.2, "x": [[0.26, "wall"], ["~", "ribbon"], [0.26, "wall"]]},
    "tower_recessed_balcony": {"repeat": 6.4, "x": [[0.36, "wall"], ["~2", "balcony"], [0.48, "wall"], ["~1", "punched"], [0.36, "wall"]]},
    "tower_punched_grid": {"repeat": 3.4, "x": [[0.42, "wall"], ["~", "punched"], [0.42, "wall"]]},
    "office_curtain": {"repeat": 2.8, "x": [[0.18, "wall"], ["~", "curtain"], [0.18, "wall"]]},
}


def pick_grammar(site: HK.LegalSite, role: str, is_podium: bool) -> str:
    h = site.top - site.base
    if is_podium:
        return "composite_ribbon" if role in ("street_front", "corner_return") else "tong_lau_twin_punched"
    if site.dominant == "curtain":
        return "office_curtain"
    if site.dominant == "balcony" and role in ("street_front", "corner_return"):
        return "tower_recessed_balcony"
    if site.dominant == "bay":
        return "tower_punched_grid"
    if h < 34.0:
        r = HK.seeded(f"gram:{site.bid}")
        if site.dominant == "punched":
            return "tong_lau_twin_punched"
        return (
            "tong_lau_panel_strip" if r < 0.34 else
            "tong_lau_hood_strip" if r < 0.68 else
            "tong_lau_shaded_strip"
        )
    return "composite_ribbon" if site.dominant == "strip" else "tower_punched_grid"


def _compose_grammar_wall(
    wf: HK.WallFrame,
    is_street_tier: bool,
    is_podium: bool,
    want_title: bool = False,
    street_datum: dict | None = None,
    is_modern_podium: bool = False,
) -> tuple[str, bool]:
    site = wf.site
    y0, y1 = wf.y0, wf.y1
    street_info = {"street_top": y0, "canopy_top": None}
    is_comm = site.dominant in ("strip", "punched", "curtain", "balcony", "bay")
    sd = street_datum or {"is_street": is_street_tier, "foot_y": y0, "street_top": min(y1, max(y0 + 3.8, site.gmax + 3.8)), "skip_backing_below": None, "has_lower_plinth_on_wall": False}
    if sd["is_street"]:
        street_top = float(sd["street_top"])
        street_info = HK.emit_street_storey(
            wf, foot_y=float(sd["foot_y"]), top_y=street_top, is_commercial=is_comm,
            bay_width=3.8, has_canopy=is_comm, add_arcade=False,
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
        return "plain", False

    if wf.role == "party_wall" or wf.L < 2.20:
        with wf.mb.part("wall", "rule", site.bid, side=wf.side):
            wf.rect("V4Wall", 0.0, wf.L, y_upper0, y1, 0.0, site.palette.lin()["wall"])
        return "party_wall", False

    gname = pick_grammar(site, wf.role, is_podium)
    rule = HK_GRAMMARS[gname]
    if gname == "tower_recessed_balcony" and wf.L < 4.5:
        gname = "tower_punched_grid"
        rule = HK_GRAMMARS[gname]

    n_floors = max(1, int(round((y1 - y_upper0) / site.fh)))
    actual_fh = (y1 - y_upper0) / n_floors
    if actual_fh < 2.50:
        n_floors = max(1, int((y1 - y_upper0) // 2.65))
        actual_fh = (y1 - y_upper0) / n_floors

    uwf = HK.WallFrame(
        mb=wf.mb, site=site, a=wf.a, b=wf.b, n=wf.n, L=wf.L,
        y0=y_upper0, y1=y1, side=wf.side, role=wf.role,
        tier_polys=wf.tier_polys, world_clear=wf.world_clear,
        is_concave_left=wf.is_concave_left, is_concave_right=wf.is_concave_right,
    )

    # Apply part_kit.cut() horizontally inside safe margins [0.26, L - 0.26]
    cells = K.cut(rule, 0.26, uwf.L - 0.26, 0.0, 1.0)
    openings = []
    floor_ys = []
    for f in range(n_floors):
        fy0 = y_upper0 + f * actual_fh
        fy1 = fy0 + actual_fh
        floor_ys.append(fy0)
        for u0, u1, _, _, tok in cells:
            if tok == "balcony":
                bop = HK.emit_balcony_bay(uwf, u0, u1, fy0, fy1, metal_rail=True, allow_condenser=True)
                if bop and uwf.opening_is_clear(bop["u0"], bop["u1"], bop["y0"], bop["y1"]):
                    openings.append({**bop, "tok": tok, "floor_idx": f})
                continue
            if tok in ("curtain", "ribbon"):
                wy0, wy1 = fy0 + 0.42, fy0 + min(actual_fh - 0.34, 2.42)
                kind, panes, transom = "curtain wall", max(2, round((u1 - u0) / 1.25)), 0.72
            else:
                wy0, wy1 = fy0 + 0.96, fy0 + min(actual_fh - 0.42, 2.26)
                kind, panes, transom = "window", max(1, round((u1 - u0) / 0.85)), 0.70
            if u1 - u0 >= 0.55 and uwf.opening_is_clear(u0, u1, wy0, wy1):
                openings.append({
                    "u0": u0, "u1": u1, "y0": wy0, "y1": wy1,
                    "kind": kind, "panes": panes, "transom": transom,
                    "tok": tok, "floor_idx": f,
                })

    created = HK.emit_wall_with_openings(uwf, openings, wall_kind="wall", reveal_depth=0.14)
    for op, oid in created:
        uwf.alloc.reserve(op["u0"] - 0.04, op["u1"] + 0.04, op["y0"] - 0.04, op["y1"] + 0.04, -0.78 if op.get("balcony") else -0.20, 0.06, "opening", owner_part=oid)

    # Building title placed before owner items so windows/AC stay clear
    title_ok = False
    if want_title:
        ct = street_info.get("canopy_top")
        title_ok = HK.emit_building_title(uwf, y_hint=max(uwf.y0 + 0.14, (ct + 0.16) if ct else uwf.y0 + 0.14))

    # Emit semantic parts on each opening
    is_front = wf.role in ("street_front", "corner_return")
    for op, oid in created:
        tok = op.get("tok", "punched")
        u0, u1, wy0, wy1 = op["u0"], op["u1"], op["y0"], op["y1"]
        if op.get("balcony"):
            HK.finish_balcony_geometry(uwf, oid, op)
            continue
        if op["kind"] == "window":
            HK.emit_sill(uwf, oid, u0, u1, wy0, depth=0.08)
        got_hood = False
        if tok == "strip_hood":
            got_hood = HK.emit_hood(uwf, oid, u0, u1, wy1, depth=0.28)
        if tok in ("strip_spandrel", "ribbon") and (wy0 - y_upper0) > 0.55:
            HK.emit_spandrel(uwf, oid, u0, u1, wy0 - 0.44, wy0 - 0.11)
        if tok != "curtain" and tok != "ribbon":
            # Richer HK owner layer on front/corner; lighter on lane sides
            HK.dress_window_owner_items(
                uwf, oid, op,
                allow_awning=(tok == "strip_awning" and is_front),
                allow_rack=is_front,
                allow_washing=(is_front and tok in ("strip_panel", "strip_hood", "punched")),
                has_hood=got_hood,
            )

    # Add 1-2 vertical drain pipes on clear solid strips (never crossing windows or AC)
    if wf.role != "party_wall" and uwf.L >= 5.0 and (y1 - y_upper0) >= 6.0:
        for cand in (0.45, uwf.L - 0.45):
            if HK.emit_drain_pipe(uwf, cand, y_upper0 + 0.15, y1 - 0.15, floor_ys):
                break
    if is_comm and wf.role in ("street_front", "corner_return"):
        HK.emit_hanging_sign(uwf, street_top=street_info["street_top"], canopy_top=street_info.get("canopy_top"))
    HK.emit_billboard_ad(uwf)
    wf.slots.extend(uwf.slots)
    return gname, title_ok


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
            if afh < 2.50:
                nf = max(1, int((ty1 - fy_start) // 2.65))
                afh = (ty1 - fy_start) / nf
            for f in range(nf):
                floor_bands.append((fy_start + f * afh, fy_start + (f + 1) * afh, floor_num))
                floor_num += 1
    floor_bands.append((tiers[-1][1] - 0.1, 1e9, "roof"))
    mb.floors[site.bid] = floor_bands
    grammars_used = set()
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
            gname, t_ok = _compose_grammar_wall(
                wf, is_street_tier=sd["is_street"], is_podium=is_podium,
                want_title=want_t, street_datum=sd, is_modern_podium=(is_modern_podium and idx == 0),
            )
            if t_ok:
                title_done = True
            grammars_used.add(gname)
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
    return {"grammars": sorted(grammars_used), "tiers": len(tiers), "survey_cols": col_stats}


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

    stats = HK.write_outputs(block, out_dir, ctx["man"], mb, slots_all, ctx["centre"], finishes, {"approach": "fit_grammar", "buildings": meta_b})
    stats["seconds"] = round(time.time() - t0, 2)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    stats = build_block(a.block, a.out)
    print(f"fit_grammar {a.block}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
