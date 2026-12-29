#!/usr/bin/env python3
"""End-to-end Round 2 runner:
  fuzz     -> 102-scene correct-by-construction fuzz gate
  build    -> build approach1_typology, approach2_grammar, approach3_bay_assembly on 3 blocks
  score    -> run decoupled tools/city/soundness.py on all 5 systems x 3 blocks
  cameras  -> pick 3 unobstructed carriageway cameras per block (verified clear of target + 8 neighbours)
  sv       -> fetch exact-pose Street View matches via block_sv_compare.py (gitignored local only)
  render   -> render all 5 systems at those exact pano poses in Godot (max 2 concurrent)
  reports  -> generate:
                * captures/parametric_compare/report.html  (gitignored 6-way local report w/ Street View)
                * docs/PARAMETRIC_APPROACHES_REVIEW.html   (committed 5-way report, ZERO Street View)
                * captures/parametric_compare/mobile_images_v2/*.jpg (5-way strips, ZERO Street View)

usage: .venv-city/bin/python tools/city/prototypes/run_full_comparison.py [--steps all|fuzz,build,score,cameras,sv,render,reports]
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, shape

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_shells as B  # noqa: E402
import fit_bay_assembly as A3  # noqa: E402
import fit_grammar as A2  # noqa: E402
import fit_typology as A1  # noqa: E402
import fuzz_primitives as FZ  # noqa: E402
import soundness as SND  # noqa: E402
from frontage_shots import LAT0, LON0, heading, latlon  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

PY = Path(sys.executable)
GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
CMP = ROOT / "captures/parametric_compare"
REFS_COMMONS = Path("/Users/yahanzhou/Projects/hong-kong-bus/captures/parametric/refs_commons")
HTML_LOCAL = CMP / "report.html"
HTML_COMMITTED = ROOT / "docs/PARAMETRIC_APPROACHES_REVIEW.html"
MOBILE_IMG_OUT = CMP / "mobile_images_v2"

BLOCKS = [
    ("block_-7_-2", "Trial block (Queen's Rd W / Des Voeux Rd W) — 34 scored bldgs + 1 pergola, 31.3 m slope; baseline has 1,041-line hand JSON"),
    ("block_-6_-2", "Unseen adjacent mixed block — 26 scored bldgs, 17.3 m slope, 0 hand JSON"),
    ("block_-1_5", "Unseen steep Mid-Levels hillside — 34 scored bldgs, 53.7 m slope, missing podium B335961573801063C0"),
]

SYSTEMS = [
    ("in_game_near", "In-Game (assets/city/near)", "#b39ddb"),
    ("baseline", "Commit 829fa628 (build_parts)", "#a4abb6"),
    ("approach1_typology", "A1: Typology Composer", "#63c08a"),
    ("approach2_grammar", "A2: Split-Grammar Composer", "#8ab8f5"),
    ("approach3_bay_assembly", "A3: Structural-Bay Composer", "#e8b366"),
]

BUILDERS = {
    "approach1_typology": A1.build_block,
    "approach2_grammar": A2.build_block,
    "approach3_bay_assembly": A3.build_block,
}

REF_NOTES = {
    "00.jpg": "Row of tong lau tenements on Queen's Road West showing consistent horizontal rhythms, narrow bays, rain awnings, and ground-floor canopies.",
    "01.jpg": "Paired casement windows separated by structural piers, plain plastered walls, and under-sill AC units & racks.",
    "07.jpg": "131 Queen's Road West: floor slab ledge, painted spandrel panel below casement strips, and crisp parapet.",
    "08.jpg": "Queen's Road West at Eastern Street: continuous red concrete drip hood over each storey's strip windows.",
    "09.jpg": "Corrugated metal rain awnings on triangular steel brackets, casement strips, and AC units/laundry poles.",
}


def step_fuzz() -> dict:
    print("\n=== STEP: FUZZ GATE ===", flush=True)
    res = FZ.run_fuzz(102, CMP / "fuzz_results.json")
    if res["broken"] > 0:
        raise SystemExit(f"FUZZ GATE FAILED: {res['broken']} broken scenes! Fix hk_primitives.py first.")
    return res


def step_build(blocks: list[str], apps: list[str]) -> dict:
    print("\n=== STEP: BUILD APPROACHES ===", flush=True)
    out_meta = {}
    for b in blocks:
        # Ensure baseline exists
        base_dir = CMP / b / "baseline"
        if not (base_dir / f"{b}.glb").exists():
            print(f"  Building baseline {b}...", flush=True)
            subprocess.run([str(PY), "tools/city/prototypes/build_parts.py", b, "--out", str(base_dir)], cwd=str(ROOT), check=True)
        for app in apps:
            if app not in BUILDERS:
                continue
            print(f"  Building {b} / {app}...", flush=True)
            st = BUILDERS[app](b, CMP / b / app)
            out_meta[f"{b}/{app}"] = st
            print(f"    -> {st}", flush=True)
    return out_meta


def step_score(blocks: list[str], build_meta: dict | None = None, only_systems: list[str] | None = None) -> dict:
    print("\n=== STEP: SOUNDNESS BENCHMARK ===", flush=True)
    bench_p = CMP / "benchmark_v2.json"
    data = json.loads(bench_p.read_text()) if bench_p.exists() else {"blocks": blocks, "systems": [s[0] for s in SYSTEMS], "runs": {}}
    if build_meta:
        data.setdefault("build_meta", {}).update(build_meta)

    for b in blocks:
        for sys_id, label, _ in SYSTEMS:
            if only_systems and sys_id not in only_systems:
                continue
            print(f"  Scoring {b} / {sys_id}...", flush=True)
            if sys_id == "in_game_near":
                glb = ROOT / f"assets/city/near/{b}.glb"
                res = SND.score(b, glb, folder=None, jobs=4)
            else:
                folder = CMP / b / sys_id
                glb = folder / f"{b}.glb"
                res = SND.score(b, glb, folder=folder, jobs=4)
            SND.print_report(res)
            # Keep compact per-block summary + broken building list
            data["runs"][f"{b}/{sys_id}"] = {
                "seconds": res["seconds"],
                "totals": res["totals"],
                "check_parts": res["check_parts"],
                "self_shops": res["self_shops"],
                "legacy_totals": res["legacy_totals"],
                "broken_buildings": [
                    {"id": x["id"], "soundness": x["soundness"], "fidelity": x["fidelity"], "reasons": x["reasons"]}
                    for x in res["buildings"] if x["broken"]
                ],
                "legacy_broken_buildings": [
                    {"id": x["id"], "legacy_integrity": x["legacy_integrity"], "legacy_reasons": x.get("legacy_reasons", [])}
                    for x in res["buildings"] if x["legacy_broken"]
                ],
            }
    bench_p.write_text(json.dumps(data, indent=1))
    print(f"  Wrote {bench_p}", flush=True)
    return data


def _load_block_and_neighbour_fps(block: str) -> list[tuple[str, object]]:
    """Load footprint polygons for target block AND all 8 neighbouring blocks."""
    _, si, sj = block.split("_")
    fps = []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            name = f"block_{int(si) + di}_{int(sj) + dj}"
            if not (B.BLOCKS / f"{name}.json").exists():
                continue
            try:
                man = B.placements.manifest(name)
            except Exception:
                continue
            for r in man.get("buildings", []):
                try:
                    fps.append((f"{name}:{r['id']}", shape(r["footprint_geometry"]).buffer(0)))
                except Exception:
                    pass
    return fps


def step_cameras(blocks: list[str]) -> None:
    print("\n=== STEP: UNOBSTRUCTED CARRIAGEWAY CAMERAS (TARGET + 8 NEIGHBOURS) ===", flush=True)
    gf = GroundFacts()
    for block in blocks:
        socks_path = ROOT / f"assets/city/frontage/{block}_sockets.json"
        socks = json.loads(socks_path.read_text())["sockets"]
        marks_path = ROOT / f"tools/source/city/marks/{block}.json"
        marks_sides = json.loads(marks_path.read_text()).get("sides", {}) if marks_path.exists() else {}
        all_fps = _load_block_and_neighbour_fps(block)

        def sock_key(s):
            has_shops = any(m["kind"] == "shopfronts" for m in marks_sides.get(s["socket_id"], {}).get("marks", []))
            return (not has_shops, -float(s["width"]))

        shots = []
        used = []
        for s in sorted(socks, key=sock_key):
            if len(shots) >= 3:
                break
            o = np.array(s["origin"], float)[[0, 2]]
            a = np.array(s["axis"], float)[[0, 2]]
            n = np.array(s["normal"], float)[[0, 2]]
            w = float(s["width"])
            mid = o + a * (w * 0.5)
            target_bid = f"{block}:{s['building']}"

            best = None
            for sign in (1, -1):
                for r in (13.0, 11.0, 15.5, 9.5, 18.0, 8.0):
                    p = mid + n * r - a * sign * (r / math.tan(math.radians(42.0)))
                    cls = int(gf.cls([p[0]], [p[1]])[0])
                    if cls not in (1, 6):
                        continue
                    gy = float(gf.height([p[0]], [p[1]])[0])
                    if not np.isfinite(gy):
                        continue
                    # Ensure camera point itself is outside EVERY building (+1.5 m margin)
                    cam_pt = Point(float(p[0]), float(p[1]))
                    if any(fp.distance(cam_pt) < 1.5 for _, fp in all_fps):
                        continue
                    # Ensure ray from camera to target socket front point (mid + n*0.5) hits NO other building (target OR 8 neighbours!)
                    ray = LineString([p, mid + n * 0.5])
                    blocked = False
                    for fid, fp in all_fps:
                        if fid == target_bid:
                            continue
                        if ray.intersects(fp):
                            blocked = True
                            break
                    if blocked:
                        continue
                    look_dir = (mid - p)
                    look_dir /= max(np.linalg.norm(look_dir), 1e-9)
                    best = (p, look_dir, gy)
                    break
                if best is not None:
                    break

            if best is None:
                continue
            p, d, gy = best
            if any(np.hypot(*(p - qp)) < 24.0 and float(d @ qd) > 0.3 for qp, qd in used):
                continue
            used.append((p, d))
            la, lo = latlon(float(p[0]), float(p[1]))
            idx = len(shots) + 1
            sid = f"{block.replace('block_', 'b')}_cam{idx}"
            shots.append({
                "id": sid,
                "label": f"{block} — View {idx} ({s['building'][1:11]})",
                "lat": round(la, 7),
                "lon": round(lo, 7),
                "heading": round(heading(d), 1),
                "pitch": 17.0,
                "fov": 68.0,
                "eye_height_m": 2.5,
                "ground_y": round(gy, 2),
                "hour": 14.5,
                "ref_image": "",
                "note": f"Ray-clear carriageway view of {s['socket_id']} ({w:.1f} m wide), checked against target + 8 neighbours.",
            })

        rev_dir = ROOT / f"captures/block_review/{block}"
        rev_dir.mkdir(parents=True, exist_ok=True)
        (rev_dir / "shots_compare.json").write_text(json.dumps({"block": block, "origin_latlon": [LAT0, LON0], "shots": shots}, indent=1))
        print(f"  {block}: wrote {len(shots)} clear cameras -> {[s['id'] for s in shots]}", flush=True)


def step_sv(blocks: list[str]) -> None:
    print("\n=== STEP: FETCH STREET VIEW MATCHES (GITIGNORED LOCAL ONLY) ===", flush=True)
    for block in blocks:
        proc = subprocess.run(
            [str(PY), "tools/city/facades/block_sv_compare.py", block, "--sets", "compare", "--max-offset", "15"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        print(f"  {block}: rc={proc.returncode} | {proc.stdout.strip()} {proc.stderr.strip()[-200:]}", flush=True)


def _manifest_for_block(block: str) -> Path:
    sv = ROOT / f"captures/block_review/{block}/shots_sv.json"
    if sv.exists():
        d = json.loads(sv.read_text())
        if d.get("shots"):
            return sv
    return ROOT / f"captures/block_review/{block}/shots_compare.json"


def _render_one(block: str, sys_id: str) -> tuple[str, str, bool, float, str]:
    manifest = _manifest_for_block(block)
    out_rel = f"../../parametric_compare/{block}/{sys_id}_renders_v2"
    out_abs = CMP / block / f"{sys_id}_renders_v2"
    out_abs.mkdir(parents=True, exist_ok=True)
    cmd = [
        GODOT, "--path", ".",
        "--script", "tools/city/facades/capture_matched_streetview.gd",
        "--", block,
        "--manifest", str(manifest.relative_to(ROOT)),
        "--out", out_rel,
        "--survey-streets", "--no-mute",
    ]
    if sys_id != "in_game_near":
        app_dir = CMP / block / sys_id
        if not (app_dir / f"{block}.glb").exists():
            return block, sys_id, False, 0.0, f"missing {app_dir / (block + '.glb')}"
        cmd += ["--no-shops", "--extra-shells", str(app_dir.relative_to(ROOT))]

    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=180)
    dt = round(time.time() - t0, 1)
    (out_abs / "godot_render.log").write_text(proc.stdout + "\n--- STDERR ---\n" + proc.stderr)
    ok = proc.returncode == 0 and f"MATCHED_SV_COMPLETE {block}" in proc.stdout
    return block, sys_id, ok, dt, ("" if ok else (proc.stderr[-300:] or proc.stdout[-300:]))


def step_render(blocks: list[str]) -> None:
    print("\n=== STEP: GODOT RENDERS (5 SYSTEMS x 3 BLOCKS, MAX 2 CONCURRENT) ===", flush=True)
    jobs = [(b, s[0]) for b in blocks for s in SYSTEMS]
    failed = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(_render_one, b, s): (b, s) for b, s in jobs}
        for fut in as_completed(futs):
            b, s, ok, dt, err = fut.result()
            print(f"  [{'OK' if ok else 'FAIL'}] {b} / {s} ({dt:.1f}s){' :: ' + err if err else ''}", flush=True)
            if not ok:
                failed += 1
    if failed:
        print(f"  WARNING: {failed} render jobs failed!", flush=True)


def _img_webp_b64(path: Path, max_w: int = 720, quality: int = 78) -> str:
    if not path.is_file():
        return ""
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=quality, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _fmt_zero(val, decimals: int = 1, na: str = "N/A") -> str:
    if val is None:
        return f'<span class="dim">{na}</span>'
    txt = f"{val}" if isinstance(val, int) else f"{val:.{decimals}f}"
    cls = "good" if val == 0 else ("warn" if val <= 2 else "bad")
    return f'<span class="{cls}">{txt}</span>'


def _make_mobile_5way_strip(block: str, shot_id: str) -> Path | None:
    """Create a clean labelled 5-way composite (NO Street View!) for mobile review."""
    paths = [CMP / block / f"{sys_id}_renders_v2" / f"{shot_id}_game.png" for sys_id, _, _ in SYSTEMS]
    if not all(p.is_file() for p in paths):
        return None
    tw, th, bh = 540, 304, 30
    gap = 6
    # Row 1: In-Game | Baseline ; Row 2: A1 | A2 | A3
    cw = max(tw * 2 + gap, tw * 3 + gap * 2)
    ch = (th + bh) * 2 + gap
    canvas = Image.new("RGB", (cw, ch), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
    except Exception:
        font = ImageFont.load_default()
    row1_x0 = (cw - (tw * 2 + gap)) // 2
    coords = [
        (row1_x0, 0),
        (row1_x0 + tw + gap, 0),
        (0, th + bh + gap),
        (tw + gap, th + bh + gap),
        (2 * (tw + gap), th + bh + gap),
    ]
    for (gx, gy), (sys_id, label, color), p in zip(coords, SYSTEMS, paths):
        with Image.open(p) as im:
            canvas.paste(im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS), (gx, gy + bh))
        draw.rectangle([gx, gy, gx + tw, gy + bh], fill=(28, 32, 39))
        draw.text((gx + 10, gy + 6), label, fill=color, font=font)
    MOBILE_IMG_OUT.mkdir(parents=True, exist_ok=True)
    out = MOBILE_IMG_OUT / f"{block}_{shot_id}_5way.jpg"
    canvas.save(out, format="JPEG", quality=86)
    return out


def _agg_system(bench: dict, sys_id: str) -> dict:
    tb = tbrk = tlbrk = txc = 0
    tdbl = thol = tflt = thng = tsnk = tpk = tpv = tflk = 0.0
    tshps = twcb = tlum_bad = tac_c = tac_w = 0
    has_cp = has_ss = True
    s_means, f_means, l_means, s_area, vis_sum = [], [], [], [], 0.0
    shapes, tops = [], []
    for b, _ in BLOCKS:
        r = bench["runs"].get(f"{b}/{sys_id}")
        if not r:
            continue
        t = r["totals"]
        n = int(t["buildings"])
        tb += n
        tbrk += int(t["broken"])
        tlbrk += int(t["legacy_broken"])
        if t["crossing"] is None:
            has_cp = False
        else:
            txc += int(t["crossing"])
            tdbl += float(t["doubled_m2"])
            tac_c += int(t.get("ac_condenser_count") or 0)
            tac_w += int(t.get("ac_window_count") or 0)
        if t["self_shop_faults"] is None:
            has_ss = False
        else:
            tshps += int(t["self_shop_faults"])
        thol += float(t["hole_m2"])
        tflt += float(t["floating_m2"])
        thng += float(t["hanging_m"])
        tsnk += float(t["sunk_m"])
        tpk += float(t["poking_m2"])
        tpv += float(t["pavement_low_m2"])
        tflk += float(t["flicker_m2"])
        twcb += int(t["windows_crossed_bus"])
        tlum_bad += int(t["wall_lum_bad"])
        vis = float(r["legacy_totals"].get("visible_m2", n))
        vis_sum += vis
        s_means.append((float(t["soundness_mean"]), n))
        s_area.append((float(t["soundness_area_wt"]), vis))
        f_means.append((float(t["fidelity_mean"]), n))
        l_means.append((float(t["legacy_integrity_mean"]), n))
        shapes.append((float(t["shape_diff_pct_mean"]), n))
        tops.append((float(t["top_diff_m_abs_mean"]), n))
    wavg = lambda xs: round(sum(v * w for v, w in xs) / max(1e-9, sum(w for _, w in xs)), 1)
    return {
        "buildings": tb, "broken": tbrk, "legacy_broken": tlbrk,
        "soundness_mean": wavg(s_means), "soundness_area": wavg(s_area),
        "fidelity_mean": wavg(f_means), "legacy_mean": wavg(l_means),
        "crossing": txc if has_cp else None,
        "doubled_m2": round(tdbl, 2) if has_cp else None,
        "hole_m2": round(thol, 1), "floating_m2": round(tflt, 1),
        "hanging_m": round(thng, 1), "sunk_m": round(tsnk, 1),
        "poking_m2": round(tpk, 1), "pavement_low_m2": round(tpv, 1),
        "flicker_m2": round(tflk, 1), "windows_crossed_bus": twcb,
        "self_shop_faults": tshps if has_ss else None,
        "wall_lum_bad": tlum_bad,
        "shape_diff": wavg(shapes), "top_diff": wavg(tops),
        "ac_condenser": tac_c if has_cp else None,
        "ac_window": tac_w if has_cp else None,
    }


def _build_html(bench: dict, fuzz: dict, include_sv: bool) -> str:
    aggs = {s[0]: _agg_system(bench, s[0]) for s in SYSTEMS}

    # Commons references (always included in committed; optional context in local)
    ref_cards = []
    sources_p = REFS_COMMONS / "sources.json"
    if sources_p.exists():
        sources = {x["file"]: x for x in json.loads(sources_p.read_text())}
        for fname, note in REF_NOTES.items():
            src = sources.get(fname, {})
            b64 = _img_webp_b64(REFS_COMMONS / fname, max_w=600, quality=74)
            if not b64:
                continue
            ref_cards.append(f"""
            <figure class="refcard"><img src="{b64}" alt="{html.escape(fname)}">
              <figcaption><b>{html.escape(fname)}</b> — {html.escape(note)}<br>
              <small><a href="{html.escape(src.get('url', ''))}" target="_blank">{html.escape(src.get('title', ''))}</a> · {html.escape(src.get('by', ''))} · {html.escape(src.get('lic', ''))}</small></figcaption>
            </figure>""")

    agg_rows = ""
    for sys_id, label, color in SYSTEMS:
        a = aggs[sys_id]
        ac_str = (
            f"<b>{a['ac_condenser']}</b> / {a['ac_window']}"
            if a["ac_condenser"] is not None else '<span class="dim">N/A</span>'
        )
        agg_rows += f"""
        <tr>
          <td><span class="dot" style="background:{color}"></span><b>{html.escape(label)}</b></td>
          <td><b>{a['soundness_mean']:.1f}</b></td>
          <td>{_fmt_zero(a['broken'])} / {a['buildings']}</td>
          <td>{_fmt_zero(a['crossing'])}</td>
          <td>{_fmt_zero(a['doubled_m2'], 2)}</td>
          <td>{_fmt_zero(a['hole_m2'])}</td>
          <td>{_fmt_zero(a['floating_m2'])}</td>
          <td>{_fmt_zero(a['hanging_m'])}</td>
          <td>{_fmt_zero(a['poking_m2'])}</td>
          <td>{_fmt_zero(a['pavement_low_m2'])}</td>
          <td>{_fmt_zero(a['flicker_m2'])}</td>
          <td>{_fmt_zero(a['windows_crossed_bus'])}</td>
          <td>{_fmt_zero(a['self_shop_faults'])}</td>
          <td>{_fmt_zero(a['wall_lum_bad'])}</td>
          <td>{ac_str}</td>
          <td class="dim">{a['fidelity_mean']:.1f}</td>
          <td class="dim">{a['shape_diff']:.1f}%</td>
          <td class="dim">{a['legacy_mean']:.1f}</td>
        </tr>"""

    block_secs = ""
    for block, desc in BLOCKS:
        rows_html = ""
        broken_notes = ""
        for sys_id, label, color in SYSTEMS:
            r = bench["runs"].get(f"{block}/{sys_id}")
            if not r:
                continue
            t = r["totals"]
            ac_str = (
                f"{t['ac_condenser_count']} / {t['ac_window_count']}"
                if t["ac_condenser_count"] is not None else '<span class="dim">N/A</span>'
            )
            rows_html += f"""
            <tr>
              <td><span class="dot" style="background:{color}"></span><b>{html.escape(label)}</b></td>
              <td><b>{t['soundness_mean']:.1f}</b></td>
              <td>{_fmt_zero(int(t['broken']))} / {t['buildings']}</td>
              <td>{_fmt_zero(t['crossing'])}</td>
              <td>{_fmt_zero(t['doubled_m2'], 2)}</td>
              <td>{_fmt_zero(t['hole_m2'])}</td>
              <td>{_fmt_zero(t['floating_m2'])}</td>
              <td>{_fmt_zero(t['hanging_m'])}</td>
              <td>{_fmt_zero(t['poking_m2'])}</td>
              <td>{_fmt_zero(t['pavement_low_m2'])}</td>
              <td>{_fmt_zero(t['flicker_m2'])}</td>
              <td>{_fmt_zero(int(t['windows_crossed_bus']))}</td>
              <td>{_fmt_zero(t['self_shop_faults'])}</td>
              <td>{_fmt_zero(int(t['wall_lum_bad']))}</td>
              <td>{ac_str}</td>
              <td class="dim">{t['fidelity_mean']:.1f}</td>
              <td class="dim">{t['legacy_integrity_mean']:.1f}</td>
            </tr>"""
            bb = r.get("broken_buildings", [])
            if bb:
                items = "; ".join(f"<code>{x['id']}</code> ({', '.join(x['reasons'][:2])})" for x in bb[:3])
                broken_notes += f"<li><b>{html.escape(label)} ({len(bb)}):</b> {items}</li>"

        manifest_p = _manifest_for_block(block)
        shots = json.loads(manifest_p.read_text()).get("shots", []) if manifest_p.exists() else []
        cams_html = ""
        for s in shots:
            sid = s["id"]
            if not include_sv:
                _make_mobile_5way_strip(block, sid)
            figs = ""
            if include_sv:
                ref_rel = s.get("ref_image", "")
                ref_p = (ROOT / ref_rel) if ref_rel else Path("/nonexistent")
                b64 = _img_webp_b64(ref_p, max_w=640, quality=76)
                tag = f'<img src="{b64}" alt="Street View">' if b64 else '<div class="missing">No SV pano</div>'
                figs += f'<figure>{tag}<figcaption><span class="dot" style="background:#f28b82"></span><b>Matched Reference (SV)</b></figcaption></figure>'
            for sys_id, label, color in SYSTEMS:
                rp = CMP / block / f"{sys_id}_renders_v2" / f"{sid}_game.png"
                b64 = _img_webp_b64(rp, max_w=680, quality=78)
                tag = f'<img src="{b64}" alt="{html.escape(label)}">' if b64 else '<div class="missing">Missing</div>'
                figs += f'<figure>{tag}<figcaption><span class="dot" style="background:{color}"></span><b>{html.escape(label)}</b></figcaption></figure>'
            gcls = "grid6" if include_sv else "grid5"
            date_note = f" · pano {html.escape(s.get('capture_date', ''))}" if include_sv and s.get("capture_date") else ""
            cams_html += f"""
            <h3>{html.escape(s.get('label', sid))}{date_note}</h3>
            <div class="{gcls}">{figs}</div>"""

        b_box = f'<div class="notebox"><b>Broken buildings (Soundness gate):</b><ul>{broken_notes}</ul></div>' if broken_notes else '<div class="notebox okbox"><b>Zero broken buildings across all systems on this block.</b></div>'
        block_secs += f"""
        <section>
          <h2>{html.escape(block)}</h2>
          <p class="dim">{html.escape(desc)}</p>
          <div class="wrap"><table>
            <thead><tr><th>System</th><th>Sound</th><th>Broken</th><th>Cross</th><th>Dbl m²</th><th>Hole</th><th>Float</th><th>Hang</th><th>Poke</th><th>Pave</th><th>Flick</th><th>W.XBus</th><th>ShopF</th><th>LumBad</th><th>AC Out/Win</th><th>Fidel.</th><th>Legacy</th></tr></thead>
            <tbody>{rows_html}</tbody>
          </table></div>
          {b_box}
          {cams_html}
        </section>"""

    title = "6-Way Local Review (incl. Street View)" if include_sv else "5-Way Parametric Review (Committed — No Street View)"
    sv_banner = (
        '<div class="warnbox"><b>LOCAL ONLY (GITIGNORED):</b> Includes temporary Google Street View matches for visual comparison only. Never commit or redistribute this file.</div>'
        if include_sv else
        '<div class="notebox okbox"><b>CLEAN COMMITTABLE REPORT:</b> Contains only in-game renders and licensed Wikimedia Commons references (<code>refs_commons/</code>). Zero Street View images embedded.</div>'
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} — HK Parametric Primitives</title>
<style>
:root{{--bg:#121418;--card:#1a1e24;--card2:#21262e;--line:#2f3640;--ink:#e9ebee;--dim:#9ea6b2;--good:#63c08a;--warn:#e8b366;--bad:#ea8073;--hi:#8ab8f5}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14.5px/1.5 -apple-system,BlinkMacSystemFont,Segoe UI,system-ui,sans-serif}}
main{{max-width:1680px;margin:0 auto;padding:24px 18px 80px}}
h1{{font-size:28px;margin:0 0 6px}} h2{{font-size:21px;margin:40px 0 8px;border-bottom:1px solid var(--line);padding-bottom:6px}} h3{{font-size:15px;margin:20px 0 6px}}
a{{color:var(--hi)}} code{{background:#242a33;padding:1px 5px;border-radius:4px;font-size:12.5px}}
.dim{{color:var(--dim)}} .good{{color:var(--good);font-weight:600}} .warn{{color:var(--warn);font-weight:600}} .bad{{color:var(--bad);font-weight:600}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:middle}}
.notebox,.warnbox,.verdict{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:12px 0 18px;font-size:13.5px}}
.okbox,.verdict{{border-left:4px solid var(--good)}} .warnbox{{border-left:4px solid var(--bad)}}
.notebox ul{{margin:6px 0 0 18px;padding:0}}
.wrap{{overflow-x:auto;margin:8px 0 16px}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;background:var(--card);border-radius:8px;overflow:hidden}}
th,td{{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap;font-size:12.5px}}
th:first-child,td:first-child{{text-align:left}} th{{background:var(--card2);color:var(--dim);font-weight:600;font-size:12px}}
.refs{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:10px 0 20px}}
.refcard{{margin:0;background:var(--card);border:1px solid var(--line);border-radius:6px;overflow:hidden}}
.refcard img{{width:100%;height:140px;object-fit:cover;display:block;cursor:zoom-in}} .refcard figcaption{{padding:7px;font-size:11.5px;color:var(--dim)}}
.grid6{{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin:6px 0 22px}}
.grid5{{display:grid;grid-template-columns:repeat(5,1fr);gap:7px;margin:6px 0 22px}}
.grid6 figure,.grid5 figure{{margin:0;background:var(--card);border:1px solid var(--line);border-radius:6px;overflow:hidden}}
.grid6 img,.grid5 img{{width:100%;display:block;aspect-ratio:16/9;object-fit:cover;cursor:zoom-in;background:#000}}
.grid6 figcaption,.grid5 figcaption{{padding:5px 7px;font-size:11.5px}}
.missing{{padding:40px 8px;text-align:center;color:var(--bad);font-size:12px}}
dialog{{border:0;padding:0;background:#000;max-width:96vw;max-height:96vh;border-radius:6px}} dialog img{{max-width:96vw;max-height:92vh;display:block}} dialog::backdrop{{background:rgba(0,0,0,.85)}}
@media(max-width:1280px){{.grid6{{grid-template-columns:repeat(3,1fr)}}.grid5{{grid-template-columns:repeat(3,1fr)}}.refs{{grid-template-columns:repeat(2,1fr)}}}}
@media(max-width:720px){{.grid6,.grid5,.refs{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<main>
  <h1>{html.escape(title)} — Semantic HK Architectural Primitives</h1>
  <p class="dim">Comparing existing in-game (<code>assets/city/near</code>), commit <code>829fa628</code>, and 3 correct-by-construction semantic-primitive composers across 94 scored Hong Kong buildings (0 lines of per-block <code>parts/*.json</code> for Approaches 1–3). Plan: <code>docs/PARAMETRIC_BUILDING_PLAN.md</code>.</p>
  {sv_banner}

  <div class="verdict">
    <b>Fuzz Gate Result (<code>fuzz_primitives.py</code>):</b> {fuzz.get('passed', 0)} / {fuzz.get('total_scenes', 0)} synthetic stress scenes passed ·
    broken: {_fmt_zero(fuzz.get('broken', -1))} ·
    crossings: {_fmt_zero(fuzz.get('total_crossings', -1))} ·
    max doubled: {_fmt_zero(fuzz.get('max_doubled_m2', -1), 3)} m² ·
    ACOutdoorUnit vs WindowAC: <b>{fuzz.get('condenser_total', 0)}</b> vs {fuzz.get('window_ac_total', 0)} ({fuzz.get('condenser_to_window_ratio', 0)}×)
  </div>

  <h2>Aggregate Scoreboard (All 3 Blocks — Decoupled Soundness vs Fidelity)</h2>
  <div class="wrap"><table>
    <thead><tr><th>System</th><th>Sound Mean</th><th>Broken</th><th>Cross</th><th>Dbl m²</th><th>Hole m²</th><th>Float m²</th><th>Hang m</th><th>Poke m²</th><th>PaveLow</th><th>Flick m²</th><th>W.XBus</th><th>ShopF</th><th>LumBad</th><th>AC Out/Win</th><th>Fidel.</th><th>Shape%</th><th>Legacy</th></tr></thead>
    <tbody>{agg_rows}</tbody>
  </table></div>
  <p class="dim"><small><b>Sound Mean / Broken</b> = hard zero-tolerance structural &amp; visual soundness gate (<code>tools/city/soundness.py</code>). <b>Fidel. / Shape%</b> = informational survey fidelity (never triggers broken). <b>Legacy</b> = unmodified <code>integrity.py</code>. <b>AC Out/Win</b> = primary <code>ACOutdoorUnit</code> (<code>condenser</code>) vs secondary <code>WindowAC</code> (<code>air conditioner</code>). <b>ShopF</b> = self-consistent shopfront soundness against generated <code>slots.json</code>.</small></p>

  <h2>Hong Kong Reference Grounding (Wikimedia Commons)</h2>
  <div class="refs">{''.join(ref_cards)}</div>

  {block_secs}
</main>
<dialog id="lb" onclick="this.close()"><img id="lbi" alt=""></dialog>
<script>
const lb=document.getElementById('lb'),lbi=document.getElementById('lbi');
document.querySelectorAll('figure img').forEach(im=>im.addEventListener('click',()=>{{lbi.src=im.src;lb.showModal();}}));
</script>
</body>
</html>"""


def step_reports() -> None:
    print("\n=== STEP: GENERATE HTML REPORTS (6-WAY LOCAL + 5-WAY COMMITTED) ===", flush=True)
    bench = json.loads((CMP / "benchmark_v2.json").read_text())
    fuzz = json.loads((CMP / "fuzz_results.json").read_text())

    HTML_LOCAL.write_text(_build_html(bench, fuzz, include_sv=True))
    print(f"  Wrote local 6-way report: {HTML_LOCAL} ({HTML_LOCAL.stat().st_size / 1e6:.2f} MB)", flush=True)

    HTML_COMMITTED.write_text(_build_html(bench, fuzz, include_sv=False))
    print(f"  Wrote committed 5-way report: {HTML_COMMITTED} ({HTML_COMMITTED.stat().st_size / 1e6:.2f} MB)", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--steps", default="all", help="Comma-separated: fuzz,build,score,cameras,sv,render,reports or all")
    ap.add_argument("--blocks", nargs="*", default=[b[0] for b in BLOCKS])
    ap.add_argument("--apps", nargs="*", default=list(BUILDERS.keys()))
    ap.add_argument("--systems", nargs="*", default=None, help="Limit score step to these system ids")
    a = ap.parse_args()
    steps = {"fuzz", "build", "score", "cameras", "sv", "render", "reports"} if a.steps == "all" else set(a.steps.split(","))

    build_meta = None
    if "fuzz" in steps:
        step_fuzz()
    if "build" in steps:
        build_meta = step_build(a.blocks, a.apps)
    if "score" in steps:
        step_score(a.blocks, build_meta, only_systems=a.systems)
    if "cameras" in steps:
        step_cameras(a.blocks)
    if "sv" in steps:
        step_sv(a.blocks)
    if "render" in steps:
        step_render(a.blocks)
    if "reports" in steps:
        step_reports()
    print("\nALL REQUESTED STEPS COMPLETE.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
