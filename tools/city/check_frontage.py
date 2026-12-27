#!/usr/bin/env python3
"""Checks for the shopfront and sign layers (docs/SHOPFRONT_LAYER_SPEC.md, "Checks" 1 to 6; 7 is looking at renders).

usage: .venv-city/bin/python tools/city/check_frontage.py <block> [--dir DIR] [--no-rebuild]
Exit code 1 if a check fails. Survey findings (a canopy, a wall closer to the kerb than the rules allow) are listed, not failed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
import build_frontage as F  # noqa: E402
import frontage_paint as P  # noqa: E402

TOL = 0.02
results = []


def report(n, name, ok, lines=()):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {n}. {name}")
    for ln in list(lines)[:40]:
        print("       " + ln)
    if len(lines) > 40:
        print(f"       ... and {len(lines) - 40} more")


def info(lines):
    for ln in lines[:40]:
        print("       " + ln)
    if len(lines) > 40:
        print(f"       ... and {len(lines) - 40} more")


def main(block, d: Path, rebuild=True):
    man = json.loads((d / f"{block}_frontage.json").read_text())
    socks = {s["socket_id"]: s for s in json.loads((F.FRONT / f"{block}_sockets.json").read_text())["sockets"]}
    census = F.load_census(block, socks)
    centre = np.array(man["center"], float)
    shops = F.read_glb(d / f"{block}_shops.glb")
    signs = F.read_glb(d / f"{block}_signs.glb")
    near = ROOT / f"assets/city/near/{block}.glb"                # the walls the game shows from close by, where the block has them
    tris = F.near_walls(near) if near.exists() else F.shell_triangles(block)

    def on_wall(r, q):
        """Which corners of a sign mesh belong to the name board (the rest are its hanging signs)."""
        keep = np.ones(len(q), bool)
        for h in r.get("blades") or []:
            t = h["thick"] / 2 + 0.01
            keep &= ~((np.abs(q[:, 0] - h["at"]) < t) & (q[:, 1] > h["v"][0] - 0.01) & (q[:, 1] < h["v"][1] + 0.01) & ((q[:, 2] > h["w"][0] - 0.01) | (np.abs(q[:, 0] - h["at"]) < 0.02)))
        return keep if keep.any() else np.ones(len(q), bool)
    recs = {r["id"]: r for r in man["bays"]}

    def frame_of(r):
        s = socks[r["side"]]
        o = np.array(s["origin"], float) - centre
        return F.Frame([o[0], 0, o[2]], s["axis"], s["normal"], r["ground"] - centre[1])

    def uvw(fr, pos):
        dd = pos - fr.o
        return np.stack([dd @ fr.a, pos[:, 1] - fr.y0, dd @ fr.n], 1)

    by_node = {}
    for part in shops + signs:
        by_node.setdefault(part["node"], []).append(part)

    # 1. every census bay, at its position, and nothing else -------------------------------------------------
    bad = []
    census_ids = {}
    for sk, side in census["sides"].items():
        for i, b in enumerate(side["bays"]):
            census_ids[f"{sk.replace(':', '_')}_{i:02d}"] = (sk, i, b)
    if set(recs) != set(census_ids):
        bad.append(f"manifest bays differ from census: missing {sorted(set(census_ids) - set(recs))[:3]}, extra {sorted(set(recs) - set(census_ids))[:3]}")
    for bid, (sk, i, b) in census_ids.items():
        r = recs.get(bid)
        if r is None:
            continue
        if abs(r["from"] - b["from"]) > 1e-6 or abs(r["to"] - b["to"]) > 1e-6 or r["kind"] != b["kind"]:
            bad.append(f"{bid}: manifest does not match the census")
        want_front = b["kind"] in ("shop", "lobby", "stair", "garage") or (b["kind"] == "wall" and b.get("detail"))
        got = r["nodes"]
        if r.get("left_out"):                                    # no room for it (build_frontage.settle), and the record says so
            if got or not any("left out" in n for n in r["notes"]):
                bad.append(f"{bid}: left out without a note, or built all the same")
            continue
        b = b | dict(zip(("from", "to"), r.get("built", (b["from"], b["to"]))))      # narrower than the census where something stands in the way
        if not (census["sides"][sk]["bays"][i]["from"] - TOL <= b["from"] < b["to"] <= census["sides"][sk]["bays"][i]["to"] + TOL):
            bad.append(f"{bid}: built outside its bay")
        if bool(want_front) != ("front" in got):
            bad.append(f"{bid}: {b['kind']} {'should' if want_front else 'must not'} have a front node")
        if (b["kind"] == "shop") != ("sign" in got):
            bad.append(f"{bid}: sign node {'missing' if b['kind'] == 'shop' else 'on a non-shop'}")
        if b.get("goods") and "goods" not in got and not any("goods" in n and "left out" in n for n in r["notes"]):
            bad.append(f"{bid}: census goods {b['goods']} neither built nor explained")
        if not b.get("goods") and "goods" in got:
            bad.append(f"{bid}: goods built where the census lists none")
        fr = frame_of(r)
        for kind, nm in got.items():
            parts = by_node.get(nm)
            if not parts:
                bad.append(f"{bid}: node {nm} not in the GLB")
                continue
            q = uvw(fr, np.concatenate([p["pos"] for p in parts]))
            if kind == "sign":
                q = q[on_wall(r, q)]
            lo, hi = q[:, 0].min(), q[:, 0].max()
            exact = kind in ("front", "sign") and b["kind"] in ("shop", "lobby", "stair", "garage")
            tol_ = 0.4 if kind == "survey" else TOL   # sign art over a survey box may overhang the bay edge by its 2 cm margin
            if exact and (abs(lo - b["from"]) > TOL or abs(hi - b["to"]) > TOL):
                bad.append(f"{bid} {kind}: spans {lo:.3f} to {hi:.3f}, census {b['from']} to {b['to']}")
            if not exact and (lo < b["from"] - tol_ or hi > b["to"] + tol_):
                bad.append(f"{bid} {kind}: spans {lo:.3f} to {hi:.3f}, outside census {b['from']} to {b['to']}")
    stray = [n for n in by_node if n not in {v for r in recs.values() for v in r["nodes"].values()}]
    if stray:
        bad.append(f"nodes that belong to no census bay: {stray[:5]}")
    n_built = sum(1 for r in recs.values() if r["nodes"])
    report(1, f"every census bay built at its position ({len(census_ids)} bays, {n_built} with geometry, plain walls bare)", not bad, bad)

    # 2. panels stand in front of the wall, nothing of the shell in front -----------------------------------------
    obstructed, far, inside_bad = [], [], []
    npts = 0
    for bid, r in sorted(recs.items()):
        fr = frame_of(r)
        panels = []
        for part in by_node.get(r["nodes"].get("front", ""), []):
            if part["material"] == "ShopFront":
                panels.append(("front", part["pos"]))
        sn = by_node.get(r["nodes"].get("sign", ""), [])
        if sn and r.get("fascia"):
            q = uvw(fr, np.concatenate([p["pos"] for p in sn]))
            a, b_ = r["fascia"]["v"]
            m = (q[:, 1] >= a - 1e-3) & (q[:, 1] <= b_ + 1e-3) & on_wall(r, q)
            pos = np.concatenate([p["pos"] for p in sn])[m]
            qq = q[m]
            panels.append(("fascia", pos[qq[:, 2] >= qq[:, 2].max() - 1e-3]))
        for kind, pos in panels:
            q = uvw(fr, pos)
            u0, u1, v0, v1, w = q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max(), q[:, 2].max()
            pts = [fr.p(u, v, w) for u in np.linspace(u0 + .05, u1 - .05, 6) for v in np.linspace(v0 + .05, v1 - .05, 5)]
            n = fr.n
            ahead = F.ray_hits(tris, [p + n * 1e-3 for p in pts], n)
            behind = F.ray_hits(tris, [p - n * 1e-3 for p in pts], -n)
            npts += len(pts)
            fa = int((ahead < 2.0).sum())
            inside = int((ahead < 0.3).sum())
            fb = int((~(behind <= 0.4)).sum())
            if inside > 0.4 * len(pts):
                inside_bad.append(f"{bid} {kind}: shell surface within 0.3 m in front of {inside} of {len(pts)} points: the panel sits inside the shell")
            if fa:
                obstructed.append(f"{bid} {kind}: shell surface in front at {fa} of {len(pts)} points (nearest {np.min(ahead):.2f} m)")
            if fb:
                far.append(f"{bid} {kind}: wall not within 0.4 m behind at {fb} of {len(pts)} points" + (f" (nearest {np.min(behind):.2f} m)" if np.isfinite(behind).any() else " (no wall found)"))
    report(2, f"panels stand in front of the shell wall ({npts} grid points; fails if over 40 % of a panel's points have shell within 0.3 m in front)",
           not inside_bad, inside_bad)
    if obstructed:
        print("       survey findings (shell surface within 2 m in front of a few grid points: ledges, survey signs, wall steps):")
        info(obstructed)
    if far:
        print("       exceptions (wall more than 0.4 m behind a panel or fascia: survey findings):")
        info(far)

    # 3. clearances --------------------------------------------------------------------------------------------
    viol, exc = [], []
    for bid, r in sorted(recs.items()):
        fr = frame_of(r)
        s = socks[r["side"]]
        wp, kerb = r["wall_offset"], r["kerb"]
        for kind, nm in r["nodes"].items():
            if kind == "survey":   # covers follow the survey's own boxes: not ours to move
                continue
            for part in by_node.get(nm, []):
                q = uvw(fr, part["pos"])
                wall = q[:, 2] - wp          # distance from the wall
                low = q[:, 1] < 2.3
                if kind == "goods":
                    worst = q[:, 2].max()
                    if worst > kerb - F.GOODS_CLEAR + 0.01:
                        viol.append(f"{bid} goods reach {worst:.2f} m from the socket plane, kerb {kerb:.2f} m: pavement left {kerb - worst:.2f} m (< 1.2)")
                    if (wall[low] > 1.0 + 0.01).any():
                        viol.append(f"{bid} goods project {wall[low].max():.2f} m")
                    continue
                if (wall[low] > 1.0 + 0.01).any():
                    viol.append(f"{bid} {kind}: {wall[low].max():.2f} m out at v<2.3 (limit 1.0)")
                tight = low & (q[:, 2] > kerb - 0.5 + 1e-3)
                if tight.any():
                    deep = wall[tight].max()
                    (exc if deep <= 0.12 else viol).append(
                        f"{bid} {kind}: {'wall-hugging parts' if deep <= 0.12 else 'parts'} below 2.3 m within 0.5 m of the kerb (kerb {kerb:.2f} m from the plane, parts {deep:.2f} m off the wall)")
                high = (q[:, 1] >= 2.3) & (q[:, 1] < 6.0 - (r["ground"] - r["ground"]))
                over = high & (q[:, 2] > kerb - 0.3 + 1e-3) & (wall > 0.12)
                if over.any():
                    msg = f"{bid} {kind}: {q[over, 2].max():.2f} m from the plane, kerb {kerb:.2f} m (needs 0.3 m inside)"
                    (exc if r.get("canopy") else viol).append(msg + (" [rides on a surveyed canopy]" if r.get("canopy") else ""))
    report(3, "clearances (1.0 m projection under 2.3 m, kerb gaps, goods leave 1.2 m)", not viol, viol)
    if exc:
        print("       survey findings (the shell wall or canopy itself is that close to the kerb):")
        info(sorted(set(exc)))

    # 4. budgets -----------------------------------------------------------------------------------------------
    lines = []
    nb = len(recs)
    total = sum(sum(r["tris"].values()) for r in recs.values())
    avg = total / nb
    bad = []
    if avg > 150:
        bad.append(f"average {avg:.1f} triangles per bay (limit 150)")
    for bid, r in recs.items():
        t = sum(r["tris"].values())
        lim = 260 if r["tris"]["goods"] else 150
        if t > lim and r["tris"]["goods"] == 0 and t <= 260:
            lines.append(f"{bid}: {t} triangles, no goods (above the 150 average but within 260; the average is what is limited)")
        if t > 260:
            bad.append(f"{bid}: {t} triangles")
    for fname, parts in (("shops", shops), ("signs", signs)):
        mats = {p["material"] for p in parts}
        if len(mats) > 4:
            bad.append(f"{fname}.glb has {len(mats)} materials")
    sizes = {}
    for n in ("shops_sheet", "shops_deep", "signs_sheet"):
        w, h = Image.open(d / f"{block}_{n}.png").size
        sizes[n] = (w, h)
        if max(w, h) > 4096:
            bad.append(f"{n}.png is {w}x{h}")
    # texel density measured from the GLB: uv extent x sheet size over metres
    dens_f, dens_s = [], []
    for bid, r in recs.items():
        fr = frame_of(r)
        for part in by_node.get(r["nodes"].get("front", ""), []):
            if part["material"] == "ShopFront":
                q = uvw(fr, part["pos"])
                du = part["uv"][:, 0].max() - part["uv"][:, 0].min()
                wm = q[:, 0].max() - q[:, 0].min()
                dens_f.append((du * sizes["shops_sheet"][0] / wm, bid, r["kind"]))
        for part in by_node.get(r["nodes"].get("sign", ""), []):
            q = uvw(fr, part["pos"])
            a, b_ = r["fascia"]["v"]
            band = (q[:, 1] >= a - 1e-3) & (q[:, 1] <= b_ + 1e-3) & on_wall(r, q)
            front = band & (q[:, 2] >= q[band][:, 2].max() - 1e-3) & (np.abs(q[:, 1] - a) < 1e-3)
            lo, hi = q[front][:, 0].min(), q[front][:, 0].max()
            ends = [part["uv"][front & (np.abs(q[:, 0] - x) < 1e-3)][:, 0] for x in (lo, hi)]
            want = r["fascia"]["tile_px"][0] / sizes["signs_sheet"][0]
            span = min((abs(x - y) for x in ends[1] for y in ends[0]), key=lambda d_: abs(d_ - want))
            dens_s.append((span * sizes["signs_sheet"][0] / (hi - lo), bid))
    for dv, bid, k in dens_f:
        if not 100 <= dv <= 130:
            bad.append(f"{bid} ({k}) front texture {dv:.0f} px/m (100 to 130)")
    for dv, bid in dens_s:
        if not dv >= 160:
            bad.append(f"{bid} fascia lettering {dv:.0f} px/m (at least 160)")
    lines.insert(0, f"{total} triangles in {nb} bays: average {avg:.1f}; shops.glb {man['triangles']['shops']}, signs.glb {man['triangles']['signs']}; "
                 f"max bay {max(sum(r['tris'].values()) for r in recs.values())}")
    lines.insert(1, f"sheets: shops {sizes['shops_sheet']}, deep {sizes['shops_deep']}, signs {sizes['signs_sheet']}; fronts {min(x[0] for x in dens_f):.0f} to "
                 f"{max(x[0] for x in dens_f):.0f} px/m, fascias {min(x[0] for x in dens_s):.0f} to {max(x[0] for x in dens_s):.0f} px/m; "
                 f"materials shops {sorted({p['material'] for p in shops})}, signs {sorted({p['material'] for p in signs})}")
    report(4, "triangles, materials, sheets, texel density", not bad, bad)
    info(lines)

    # hours live in the vertices
    bad = []
    for bid, r in recs.items():
        if r["kind"] != "shop":
            continue
        for part in by_node[r["nodes"]["front"]]:
            if part["material"] == "ShopFront":
                col = part["color"][0]
                if abs(col[0] * 24 - r["hours"][0]) > 0.01 or abs(col[1] * 24 - r["hours"][1]) > 0.01:
                    bad.append(f"{bid}: vertex hours {col[0] * 24:.2f}-{col[1] * 24:.2f}, manifest {r['hours']}")
    report("4b", "opening hours are in the front vertices", not bad, bad)

    # 5. styles -----------------------------------------------------------------------------------------------
    bad, lines = [], []
    seq = {}
    for bid, r in sorted(recs.items()):
        if r["kind"] == "shop":
            seq.setdefault(r["side"], []).append(r)
    for side, rs in seq.items():
        for a, b_ in zip(rs, rs[1:]):
            if a["style"] == b_["style"]:
                bad.append(f"{a['id']} and {b_['id']} share {a['style']}")
    counts = {s: 0 for s in P.STYLES}
    for rs in seq.values():
        for r in rs:
            counts[r["style"]] += 1
    if max(counts.values()) - min(counts.values()) > 2:
        bad.append(f"style counts differ by more than 2: {counts}")
    lines.append(f"style counts over the block: {counts}")
    for side, rs in sorted(seq.items()):
        c = {s: sum(1 for r in rs if r["style"] == s) for s in P.STYLES}
        lines.append(f"  {side}: {c}  {[r['style'][:3] for r in rs]}")
    report(5, "no neighbouring shops share a style; counts differ by at most two", not bad, bad)
    info(lines)

    # 6. glyphs and names --------------------------------------------------------------------------------------
    bad = []
    texts = []
    for r in recs.values():
        if r["kind"] == "shop":
            texts += [(r["name_zh"], P.FONT_FOR.get(r["trade"], "heiti")), (r["name_en"], "en"), (P.TRADES[r["trade"]]["tag"], "heiti")]
    texts += [(t, "heiti") for t in P.STICKER_TEXT] + [(t, "heiti") for pair in P.JOKES for t in pair]
    texts += [("服務時間網上理財外幣兌換營業時間租售服務歡迎查詢", "heiti"), ("美元歐羅日圓英鎊澳元人民幣", "heiti"), ("廣告招租", "heiti"), ("推 PUSH歡迎財新貨歡迎參觀減價特貨二送一", "heiti"),
              ("Ads to be added USDEURJPYGBPAUDCNY0123456789.$/", "en"), ("萬", "heiti")]
    for side in census["sides"].values():
        for b in side["bays"]:
            if b.get("name"):
                texts += [(b["name"][0], "songti"), (b["name"][1], "en")]
    for t, style in texts:
        for ch in P.missing_glyphs(t, style):
            bad.append(f"no glyph for {ch!r} (U+{ord(ch):04X}) in {style}: {t!r}")
    bl = (ROOT / "docs/BRAND_ALTERNATIVES.md").read_text()
    rejected = set(re.findall(r"`([^`]+)`", [ln for ln in bl.splitlines() if "Respect the final-review exclusions" in ln][0]))
    originals = set()
    for ln in bl.splitlines():
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if ln.startswith("|") and len(cells) >= 4 and not cells[0].startswith(("原名称", "---")):
            originals.add(cells[0])
            originals.update(re.findall(r"\(([^)]+)\)", cells[0]))
            originals.add(re.sub(r"\s*\(.*\)", "", cells[0]))
    names = [(r["name_zh"], r["name_en"]) for r in recs.values() if r["kind"] == "shop"]
    for zh, en in names:
        for real in P.REAL_NAMES:
            if real.lower() in zh.lower() or real.lower() in en.lower():
                bad.append(f"{zh} / {en} contains the real name {real!r}")
        for o in originals | rejected:
            if len(o) >= 3 and (o.lower() == zh.lower() or o.lower() == en.lower()):
                bad.append(f"{zh} / {en} equals a real or rejected name {o!r}")
    own = [r["name_zh"] for r in recs.values() if r["kind"] == "shop" and not r.get("same_as")]   # one shop may have several fronts
    if len(set(own)) != len(own):
        bad.append("a shop name is used twice")
    report(6, f"every glyph exists in its font, no real or rejected names ({len(names)} names, {len(texts)} text runs)", not bad, bad)

    # 7. no bare survey box in front of a board ---------------------------------------------------------------
    bad, notes = [], []
    cov = {}
    for r in recs.values():
        for sv in r.get("survey", []) if not near.exists() else []:    # the detailed walls have no such boxes: the signs are pieces of their own
            if sv["kind"] in ("blade", "ac"):
                cb = sv.get("cover_box")
                if cb is None:
                    notes.append(f"{r['id']}: {sv['kind']} box at u {sv['u']} v {sv['v']} has no owner on its side: left as surveyed")
                    continue
                cov.setdefault(r["side"], []).append((cb, r["id"]))
                # the cover must really be in the sign mesh and exceed the box by 2 cm all round
                fr = frame_of(r)
                pts = np.concatenate([p["pos"] for nm in (r["nodes"].get("survey"),) if nm for p in by_node.get(nm, [])] or [np.zeros((0, 3))])
                q = uvw(fr, pts) if len(pts) else np.zeros((0, 3))
                inb = (q[:, 0] > sv["u"][0] - 0.1) & (q[:, 0] < sv["u"][1] + 0.1) & (q[:, 1] > sv["v"][0] - 0.1) & (q[:, 1] < sv["v"][1] + 0.1) & (q[:, 2] > sv["w"][1] - 0.1)
                if inb.sum() < 4:
                    bad.append(f"{r['id']}: {sv['kind']} box at u {sv['u']} v {sv['v']} has no cover in the sign mesh")
                    continue
                qq = q[inb]
                ex = [sv["u"][0] - qq[:, 0].min(), qq[:, 0].max() - sv["u"][1], sv["v"][0] - qq[:, 1].min(), qq[:, 1].max() - sv["v"][1], qq[:, 2].max() - sv["w"][1]]
                if min(ex) < 0.02 - 1e-3:
                    bad.append(f"{r['id']}: {sv['kind']} cover is only {min(ex) * 100:.1f} cm larger than the surveyed box (needs 2 cm)")
    # fresh survey of the shell: a box that is not covered and stands in front of a fascia hides the name
    hid = 0
    for sk in sorted({r["side"] for r in recs.values()}):
        sr = [r for r in recs.values() if r["side"] == sk and r.get("fascia")]
        if not sr:
            continue
        s = socks[sk]
        allr = sorted((r for r in recs.values() if r["side"] == sk), key=lambda r: r["from"])
        u_lo, u_hi = allr[0]["from"], allr[-1]["to"]
        U, W, Y = F.side_arrays(tris, s, centre, None)
        g = min(r["ground"] for r in allr) - centre[1]
        _, yc, D = F.depth_map(U, W, Y, u_lo, u_hi, g + 0.8, g + 8.0, 6.0)
        for r in sr:
            fa = r["fascia"]
            gy = r["ground"] - centre[1]
            i0, i1 = int((fa["u"][0] - u_lo) / F.STEP + 1), int((fa["u"][1] - u_lo) / F.STEP - 1)
            j0, j1 = int((gy + fa["v"][0] - (g + 0.8)) / F.STEP + 1), int((gy + fa["v"][1] - (g + 0.8)) / F.STEP - 1)
            sub = D[i0:i1, j0:j1]
            front = sub > fa["w"] + 0.03
            # an arcade column (it also stands there all the way from 0.8 to 2.0 m) is not a box in front of the board: allowed
            # over at most 35 % of the width, and listed
            jl = int(1.2 / F.STEP)
            column = (D[i0:i1, :jl] > fa["w"] + 0.03).all(1)
            if column.any() and column.mean() <= 0.35:
                column = np.convolve(column, np.ones(11), "same") > 0     # 25 cm either side: a column's head is a little wider than its shaft
                front &= ~column[:, None]
                notes.append(f"{r['id']}: a surveyed column stands in front of {column.mean():.0%} of the board")
            ii, jj = np.nonzero(front)
            uu = u_lo + (ii + i0 + .5) * F.STEP
            vv = (g + 0.8 + (jj + j0 + .5) * F.STEP) - gy
            open_ = 0
            for u_, v_ in zip(uu, vv):
                ok = any(c["u"][0] - 0.06 <= u_ <= c["u"][1] + 0.06 and c["v"][0] - 0.06 <= v_ <= c["v"][1] + 0.06 for c, _ in cov.get(sk, []))
                open_ += not ok
            if open_ > max(2, 0.03 * sub.size):            # the generator's own limit: 3 % of the face, a corner behind the head of a pillar
                hid += 1
                bad.append(f"{r['id']}: {open_} cells ({open_ * F.STEP ** 2:.2f} m2) of the fascia face have bare survey geometry in front of them")
    report(7, f"survey boxes covered with sign art 2 cm over, and no bare survey box in front of a fascia ({sum(len(v) for v in cov.values())} covered)", not bad, bad)
    info(notes)

    # 8. night glass is not blown out ----------------------------------------------------------------------------
    bad, notes = [], []
    shots_f = F.ROOT / "captures/block_review" / block / "shots_close_night.json"
    img_d = F.ROOT / "captures/block_review" / block / "close_night"
    if shots_f.exists() and img_d.exists():
        sh = json.loads(shots_f.read_text())["shots"]
        n_chk, worst = 0, (0.0, "")
        for s_ in sh:
            png = img_d / f"{s_['id']}_game.png"
            bid = next((k for k in recs if s_["id"].startswith(k + "_")), None)
            if not png.exists() or bid is None or not recs[bid].get("panel"):
                continue
            im = np.asarray(Image.open(png).convert("RGB")).astype(np.float32) / 255
            Hh, Ww = im.shape[:2]
            r = recs[bid]
            fr = frame_of(r)
            pn = r["panel"]
            corners = np.array([fr.p(pn["u"][0], pn["v"][0], pn["w"]), fr.p(pn["u"][1], pn["v"][0], pn["w"]), fr.p(pn["u"][1], pn["v"][1], pn["w"]), fr.p(pn["u"][0], pn["v"][1], pn["w"])]) + centre
            la, lo = s_["lat"], s_["lon"]
            cam = np.array([(lo - 114.1515) * 103004.81, s_["ground_y"] + s_["eye_height_m"], (22.2858 - la) * 111320.0])
            h_ = math.radians(s_["heading"])
            pit = math.radians(s_["pitch"])
            fwd = np.array([math.sin(h_) * math.cos(pit), math.sin(pit), -math.cos(h_) * math.cos(pit)])
            right = np.array([math.cos(h_), 0, math.sin(h_)])
            up = np.cross(right, fwd)
            ty = math.tan(math.radians(s_["fov"]) / 2)
            px = []
            for c in corners:
                dv = c - cam
                z = dv @ fwd
                px.append((Ww / 2 + (dv @ right) / z / (ty * Ww / Hh) * Ww / 2, Hh / 2 - (dv @ up) / z / ty * Hh / 2) if z > 0.1 else None)
            if any(q is None for q in px):
                continue
            m = Image.new("L", (Ww, Hh), 0)
            from PIL import ImageDraw
            ImageDraw.Draw(m).polygon([tuple(q) for q in px], fill=255)
            mk = np.asarray(m) > 0
            if mk.sum() < 400:
                notes.append(f"{s_['id']}: panel covers only {int(mk.sum())} pixels in the close-up: not measured")
                continue
            luma = im @ np.array([.2126, .7152, .0722], np.float32)
            frac = float((luma[mk] > 0.95).mean())
            n_chk += 1
            if frac > worst[0]:
                worst = (frac, bid)
            if frac >= 0.02:
                bad.append(f"{bid}: {frac * 100:.1f} % of the panel is above 0.95 brightness at night")
        report(8, f"night close-ups: under 2 % of each shop panel above 0.95 brightness ({n_chk} panels measured, worst {worst[0] * 100:.2f} % {worst[1]})", not bad, bad)
        info(notes)
    else:
        print("[SKIP] 8. night close-ups not rendered yet (captures/block_review/<block>/close_night)")

    # determinism ----------------------------------------------------------------------------------------------
    if rebuild:
        with tempfile.TemporaryDirectory() as td:
            F.build(block, Path(td))
            bad = []
            for fn in (f"{block}_shops.glb", f"{block}_signs.glb", f"{block}_shops_sheet.png", f"{block}_shops_deep.png", f"{block}_signs_sheet.png",
                       f"{block}_frontage.json"):
                a = hashlib.sha256((d / fn).read_bytes()).hexdigest()
                b = hashlib.sha256((Path(td) / fn).read_bytes()).hexdigest()
                if a != b:
                    bad.append(f"{fn} differs after a rebuild")
        report("D", "same input, same output (rebuilt into a temporary folder, byte for byte)", not bad, bad)
    return all(results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--dir", type=Path, default=F.FRONT)
    ap.add_argument("--no-rebuild", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if main(a.block, a.dir, not a.no_rebuild) else 1)
