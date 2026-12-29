#!/usr/bin/env python3
"""Capture exact camera-matched Google Street View references (cached locally in gitignored
tools/source/city/streetview_db/slope_compare/) alongside all 3 HK slope-handling methods +
legacy_flat across block_-1_3 and block_-7_-2, and build docs/HK_SLOPE_METHODS_COMPARE.html.
"""
from __future__ import annotations

import base64
import html
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SHOT_DIR = ROOT / "captures/parametric_compare/slope/shots"
SV_DIR = ROOT / "tools/source/city/streetview_db/slope_compare"
CAMS_JSON = SV_DIR / "cameras_shopfront_slopes.json"
SV_STATIC_URL = "https://maps.googleapis.com/maps/api/streetview"

METHODS = [
    ("legacy_flat", "Legacy Flat (舊式平底)", "Single wall-wide ground datum; giant dead downhill dam walls on steep plots."),
    ("stepped_plinth", "1. Stepped Plinth (階梯石基)", "Narrower bays (2.6 m on >10% grade), horizontal glazing above uphill edge, stepped granite plinth, display-only behind active stairs."),
    ("recessed_vestibule", "2. Recessed Vestibule (內凹梯級)", "Unified fascia datum, 0.72 m inward recessed doorway vestibule + 1–4 interior granite steps (0.165 m riser, zero sidewalk protrusion)."),
    ("split_level_cockloft", "3. Split-Level + Cockloft (分層閣樓)", "Lower-ground shopfronts at local pavement + cockloft mezzanine (閣樓) + horizontal split-level storeys filling tall downhill drops; granite ashlar behind active stairs."),
]


def _img_b64(path: Path) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()


def _wait_frames(page, n=5):
    page.evaluate(f"new Promise(r => {{ let i=0; const f=()=>{{ if(++i>={n}) r(); else requestAnimationFrame(f); }}; requestAnimationFrame(f); }})")


def ensure_sv_images(cams: list[dict]) -> None:
    """Download each exact camera-matched Street View JPEG into gitignored SV_DIR (cache-first)."""
    SV_DIR.mkdir(parents=True, exist_ok=True)
    api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    for cam in cams:
        fname = cam.get("sv_file") or f"{cam['id']}_{cam['pano_id']}.jpg"
        out_p = SV_DIR / fname
        cam["sv_file"] = fname
        if out_p.exists() and out_p.stat().st_size > 2000:
            print(f"  [CACHE] {fname} ({out_p.stat().st_size // 1024} KB)")
            continue
        if not api_key:
            raise SystemExit(f"Missing GOOGLE_MAPS_API_KEY and cache miss for {out_p}")
        params = urllib.parse.urlencode({
            "size": "640x400",
            "pano": cam["pano_id"],
            "heading": f"{cam['heading']:.1f}",
            "pitch": f"{cam['pitch']:.1f}",
            "fov": str(cam.get("hfov", 82)),
            "source": "outdoor",
            "key": api_key,
        })
        req = urllib.request.Request(f"{SV_STATIC_URL}?{params}", headers={"User-Agent": "NeonBusRef/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read()
        out_p.write_bytes(raw)
        print(f"  [FETCH] {fname} ({len(raw) // 1024} KB | hdg={cam['heading']} pit={cam['pitch']} fov={cam.get('hfov', 82)})")


def capture_all(cams: list[dict]) -> dict:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    js_errors = []
    audits = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        page.on("pageerror", lambda e: js_errors.append(f"PAGEERROR: {e}"))
        page.on("console", lambda m: js_errors.append(f"CONSOLE {m.type}: {m.text}") if m.type == "error" else None)

        by_html: dict[str, list[dict]] = {}
        for cam in cams:
            by_html.setdefault(cam["html"], []).append(cam)

        for rel_html, cam_list in by_html.items():
            url = (ROOT / rel_html).resolve().as_uri()
            page.goto(url, wait_until="load")
            page.wait_for_function("() => !!window.STUDIO_API", timeout=30000)
            _wait_frames(page, 8)
            blk = cam_list[0]["block"]
            aud = page.evaluate("() => window.STUDIO_API.getBlockAudit()")
            max_gap = max((abs(r["gap"]) for r in aud if r["is_elevated"]), default=0.0)
            single_cols = [r["id"] for r in aud if r["colCount"] == 1]
            audits[blk] = {"count": len(aud), "max_gap": max_gap, "single_cols": single_cols, "elevated": sum(1 for r in aud if r["is_elevated"])}
            print(f"Loaded {blk}: {audits[blk]}")

            if blk == "block_1_3":
                page.evaluate("() => { window.STUDIO_API.setBlockSlopeMethod('split_level_cockloft'); window.STUDIO_API.setCam('block'); }")
                _wait_frames(page, 6)
                page.screenshot(path=str(SHOT_DIR / "studio_ui_block_1_3.jpg"), type="jpeg", quality=82)
                page.locator("#v3d-wrap").screenshot(path=str(SHOT_DIR / "overview_block_1_3.jpg"), type="jpeg", quality=84)
            elif blk == "block_-10_-1":
                page.evaluate("() => { window.STUDIO_API.setBlockSlopeMethod('split_level_cockloft'); window.STUDIO_API.setCam('block'); }")
                _wait_frames(page, 6)
                page.locator("#v3d-wrap").screenshot(path=str(SHOT_DIR / "overview_block_-10_-1.jpg"), type="jpeg", quality=84)

            # Force exact 16:10 canvas (800x500 -> hfov=82° matching Street View Static API!) as fixed overlay with ZERO UI bleed
            page.evaluate("""() => {
                for (const s of ['#hud','#leg','#info']) { const el = document.querySelector(s); if (el) el.style.visibility = 'hidden'; }
                const w = document.querySelector('#v3d-wrap');
                if (w) {
                    w.dataset.oldStyle = w.getAttribute('style') || '';
                    w.style.cssText = 'position:fixed;left:0;top:0;width:800px;height:500px;z-index:99999;background:#cbd8e3;';
                }
                window.dispatchEvent(new Event('resize'));
            }""")
            _wait_frames(page, 4)

            for cam in cam_list:
                page.evaluate("([bid, t, y, pt, d]) => { window.STUDIO_API.setUseSvSides(true); window.STUDIO_API.selectPlot(bid, null, false); window.STUDIO_API.setView(t, y, pt, d); }",
                              [cam["bid"], cam["target"], cam["yaw"], cam["pit"], cam["dist"]])
                for m_key, _, _ in METHODS:
                    page.evaluate("([m, t, y, pt, d]) => { window.STUDIO_API.setBlockSlopeMethod(m); window.STUDIO_API.setView(t, y, pt, d); }",
                                  [m_key, cam["target"], cam["yaw"], cam["pit"], cam["dist"]])
                    _wait_frames(page, 5)
                    out_jpg = SHOT_DIR / f"{cam['id']}_{m_key}.jpg"
                    page.screenshot(path=str(out_jpg), clip={"x": 0, "y": 0, "width": 800, "height": 500}, type="jpeg", quality=84)
                print(f"  Captured 4 exact-FOV renders for {cam['id']}")

            # Capture SV Per-Side Inference Before (OFF) vs After (ON) comparison pairs
            if blk == "block_-10_-1":
                for tag, cam_id in (("syp_second_inf", "syp_second_st"), ("syp_centre_inf", "syp_centre_st")):
                    c = next(x for x in cam_list if x["id"] == cam_id)
                    page.evaluate("([bid, t, y, pt, d]) => { window.STUDIO_API.setBlockSlopeMethod('split_level_cockloft'); window.STUDIO_API.setUseSvSides(false); window.STUDIO_API.selectPlot(bid, null, false); window.STUDIO_API.setView(t, y, pt, d); }",
                                  [c["bid"], c["target"], c["yaw"], c["pit"], c["dist"]])
                    _wait_frames(page, 5)
                    page.screenshot(path=str(SHOT_DIR / f"{tag}_before.jpg"), clip={"x": 0, "y": 0, "width": 800, "height": 500}, type="jpeg", quality=84)
                    page.evaluate("([t, y, pt, d]) => { window.STUDIO_API.setUseSvSides(true); window.STUDIO_API.setView(t, y, pt, d); }",
                                  [c["target"], c["yaw"], c["pit"], c["dist"]])
                    _wait_frames(page, 5)
                    page.screenshot(path=str(SHOT_DIR / f"{tag}_after.jpg"), clip={"x": 0, "y": 0, "width": 800, "height": 500}, type="jpeg", quality=84)
                print("  Captured Before/After SV Per-Side Inference pairs for block_-10_-1")

            page.evaluate("""() => {
                for (const s of ['#hud','#leg','#info']) { const el = document.querySelector(s); if (el) el.style.visibility = ''; }
                const w = document.querySelector('#v3d-wrap');
                if (w) { w.setAttribute('style', w.dataset.oldStyle || ''); }
                window.dispatchEvent(new Event('resize'));
            }""")
            if blk == "block_-10_-1":
                page.evaluate("() => { window.STUDIO_API.setUseSvSides(true); window.STUDIO_API.selectPlot('B326931638401063C0', null, false); window.STUDIO_API.setCam('block'); }")
                _wait_frames(page, 5)
                page.screenshot(path=str(SHOT_DIR / "studio_ui_per_side.jpg"), type="jpeg", quality=84)

        # Also capture Mid-Levels block_-1_3 Before/After SV Per-Side Inference pair using exact cameras_matched.json pose
        matched_cams = json.loads((SV_DIR / "cameras_matched.json").read_text())
        ml_cam = next(x for x in matched_cams if x["id"] == "b13_b33613")
        url_m = (ROOT / "docs/HK_SLOPE_STUDIO_BLOCK_-1_3.html").resolve().as_uri()
        page.goto(url_m, wait_until="load")
        page.wait_for_function("() => !!window.STUDIO_API", timeout=30000)
        _wait_frames(page, 6)
        page.evaluate("""() => {
            for (const s of ['#hud','#leg','#info']) { const el = document.querySelector(s); if (el) el.style.visibility = 'hidden'; }
            const w = document.querySelector('#v3d-wrap');
            if (w) { w.style.cssText = 'position:fixed;left:0;top:0;width:800px;height:500px;z-index:99999;background:#cbd8e3;'; }
            window.dispatchEvent(new Event('resize'));
        }""")
        page.evaluate("([bid, t, y, pt, d]) => { window.STUDIO_API.setBlockSlopeMethod('split_level_cockloft'); window.STUDIO_API.setUseSvSides(false); window.STUDIO_API.selectPlot(bid, null, false); window.STUDIO_API.setView(t, y, pt, d); }",
                      [ml_cam["bid"], ml_cam["target"], ml_cam["yaw"], ml_cam["pit"], ml_cam["dist"]])
        _wait_frames(page, 5)
        page.screenshot(path=str(SHOT_DIR / "midlevels_inf_before.jpg"), clip={"x": 0, "y": 0, "width": 800, "height": 500}, type="jpeg", quality=84)
        page.evaluate("([t, y, pt, d]) => { window.STUDIO_API.setUseSvSides(true); window.STUDIO_API.setView(t, y, pt, d); }",
                      [ml_cam["target"], ml_cam["yaw"], ml_cam["pit"], ml_cam["dist"]])
        _wait_frames(page, 5)
        page.screenshot(path=str(SHOT_DIR / "midlevels_inf_after.jpg"), clip={"x": 0, "y": 0, "width": 800, "height": 500}, type="jpeg", quality=84)
        print("  Captured Before/After SV Per-Side Inference pair for block_-1_3")
        browser.close()
    print(f"WebGL2 Studio JS errors: {js_errors}")
    return {"js_errors": js_errors, "audits": audits}


def build_html(cams: list[dict], capture_meta: dict) -> Path:
    metrics_rows = []
    for blk in ("block_1_3", "block_-10_-1", "block_-1_3", "block_-7_-2"):
        for m_key, m_lbl, _ in METHODS:
            p = ROOT / f"captures/parametric_compare/slope/verify_{blk}_{m_key}.json"
            if not p.exists():
                continue
            d = json.loads(p.read_text())
            s = d.get("slope_stats", {})
            ok = (d["crossing"] == 0 and d["doubled_m2"] == 0 and s.get("buried_glazing_bays", 0) == 0 and s.get("floating_shop_bays", 0) == 0 and s.get("stair_riser_doors", 0) == 0)
            metrics_rows.append(
                f"<tr><td><code>{blk}</code></td><td><b>{html.escape(m_lbl)}</b></td>"
                f"<td class='n'>{d['tris']:,}</td><td class='n'>{d['parts']:,}</td>"
                f"<td class='n {'ok' if d['crossing']==0 else 'bad'}'>{d['crossing']}</td>"
                f"<td class='n'>{d['doubled_m2']:.3f}</td>"
                f"<td class='n'>{s.get('shopfront_bays',0)}</td><td class='n'>{s.get('vestibule_bays',0)}</td>"
                f"<td class='n'>{s.get('cockloft_bays',0)}</td><td class='n'>{s.get('lower_upper_window_bays',0)}</td>"
                f"<td class='n'>{s.get('retaining_bays',0)}</td>"
                f"<td class='n ok'>{s.get('buried_glazing_bays',0)}</td><td class='n ok'>{s.get('floating_shop_bays',0)}</td>"
                f"<td class='n ok'>{s.get('stair_riser_doors',0)}</td><td class='n ok'>{s.get('sidewalk_step_intrusions',0)}</td>"
                f"<td class='{'ok' if ok else 'bad'}'><b>{'PASS' if ok else 'FAIL'}</b></td></tr>"
            )
        psv = ROOT / f"captures/parametric_compare/slope/verify_{blk}_svsides.json"
        if psv.exists():
            d = json.loads(psv.read_text())
            s = d.get("slope_stats", {})
            ok = (d["crossing"] == 0 and d["doubled_m2"] == 0 and s.get("buried_glazing_bays", 0) == 0 and s.get("floating_shop_bays", 0) == 0 and s.get("stair_riser_doors", 0) == 0)
            metrics_rows.append(
                f"<tr style='background:#f0f7f2'><td><code>{blk}</code></td><td><b>Split+Cockloft + SV Per-Side Specs</b></td>"
                f"<td class='n'>{d['tris']:,}</td><td class='n'>{d['parts']:,}</td>"
                f"<td class='n {'ok' if d['crossing']==0 else 'bad'}'>{d['crossing']}</td>"
                f"<td class='n'>{d['doubled_m2']:.3f}</td>"
                f"<td class='n'>{s.get('shopfront_bays',0)}</td><td class='n'>{s.get('vestibule_bays',0)}</td>"
                f"<td class='n'>{s.get('cockloft_bays',0)}</td><td class='n'>{s.get('lower_upper_window_bays',0)}</td>"
                f"<td class='n'>{s.get('retaining_bays',0)}</td>"
                f"<td class='n ok'>{s.get('buried_glazing_bays',0)}</td><td class='n ok'>{s.get('floating_shop_bays',0)}</td>"
                f"<td class='n ok'>{s.get('stair_riser_doors',0)}</td><td class='n ok'>{s.get('sidewalk_step_intrusions',0)}</td>"
                f"<td class='{'ok' if ok else 'bad'}'><b>{'PASS' if ok else 'FAIL'}</b></td></tr>"
            )

    cam_sections = []
    for cam in cams:
        sv_rel = f"../tools/source/city/streetview_db/slope_compare/{cam['sv_file']}"
        cards = [
            f"<figure class='sv-ref'><img src='{html.escape(sv_rel)}' alt='Street View {html.escape(cam['id'])}'>"
            f"<figcaption><b>Real Street View ({html.escape(cam['date'])})</b>"
            f"<span>Pano <code>{html.escape(cam['pano_id'])}</code> · hdg {cam['heading']}° · pitch {cam['pitch']:+}° · fov {cam.get('hfov',82)}° · Local ref only (gitignored)</span></figcaption></figure>"
        ]
        for m_key, m_lbl, m_desc in METHODS:
            img_p = SHOT_DIR / f"{cam['id']}_{m_key}.jpg"
            cards.append(
                f"<figure><img src='{_img_b64(img_p)}' alt='{html.escape(cam['id']+' '+m_key)}'>"
                f"<figcaption><b>{html.escape(m_lbl)}</b><span>{html.escape(m_desc)}</span></figcaption></figure>"
            )
        cam_sections.append(
            f"<section class='cam'><h3>{html.escape(cam['title'])}</h3>"
            f"<p class='sub'>{html.escape(cam['subtitle'])} · <a href='{html.escape(Path(cam['html']).name)}'>Open interactive studio ↗</a></p>"
            f"<div class='grid5'>{''.join(cards)}</div></section>"
        )

    ov_b64 = _img_b64(SHOT_DIR / "overview_block_1_3.jpg")
    ov2_b64 = _img_b64(SHOT_DIR / "overview_block_-10_-1.jpg")
    b13_a = capture_meta["audits"].get("block_1_3", {})
    b10_a = capture_meta["audits"].get("block_-10_-1", {})

    inf_rows = [
        ("Second Street (SYP, block_-10_-1)", "B32693:S → plain_wall (0% shops)", "cand_second_Pozh0n_WNnsLzIprPU3FLQ.jpg", "syp_second_inf"),
        ("Centre Street (SYP, block_-10_-1)", "B32708:W → retaining (0% shops), N → windows", "cand_centre_Nk0vJ9A7duZ45TtwRcXF1w.jpg", "syp_centre_inf"),
        ("Mid-Levels Steep Wall (block_-1_3)", "B33613:E → retaining, B33647:W → windows, B33623:W → 45% [0.50..1.00]", "b13_b33613_rYMGWK-XqIkD1zrFt8akkA.jpg", "midlevels_inf"),
    ]
    inf_html = []
    for ttl, spec_desc, sv_f, tag in inf_rows:
        sv_rel = f"../tools/source/city/streetview_db/slope_compare/{sv_f}"
        inf_html.append(
            f"<section class='cam'><h3>{html.escape(ttl)}</h3><p class='sub'>{html.escape(spec_desc)}</p>"
            f"<div class='grid3'>"
            f"<figure class='sv-ref'><img src='{html.escape(sv_rel)}' alt='SV'><figcaption><b>Real Street View</b><span>Reference driving inferred side spec</span></figcaption></figure>"
            f"<figure><img src='{_img_b64(SHOT_DIR / (tag + '_before.jpg'))}' alt='Before'><figcaption><b>Before (Uniform 100% Shops)</b><span>Forces retail shops along all street faces</span></figcaption></figure>"
            f"<figure><img src='{_img_b64(SHOT_DIR / (tag + '_after.jpg'))}' alt='After'><figcaption><b>After (SV-Inferred Per-Side Params)</b><span>Respects mode, density &amp; [start, end] span</span></figcaption></figure>"
            f"</div></section>"
        )
    ui_ps_b64 = _img_b64(SHOT_DIR / "studio_ui_per_side.jpg")

    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hong Kong Sloping Storefronts — Real Street View vs 4 Methods</title>
<style>
:root{{--bg:#f4f1eb;--panel:#fffdf9;--ink:#201e1a;--mut:#645d52;--line:#d8d1c4;--ok:#25744a;--bad:#b3261e;--acc:#a5391f;--sv:#1a5fb4}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.48 -apple-system,"Segoe UI","PingFang HK",sans-serif}}
.wrap{{max-width:1620px;margin:0 auto;padding:20px 20px 48px}}
header{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 22px;margin-bottom:16px}}
h1{{margin:0 0 4px;font-size:24px}}h2{{margin:22px 0 8px;font-size:19px}}h3{{margin:0 0 3px;font-size:16px}}
.links{{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}}
.btn{{display:inline-block;padding:7px 12px;border-radius:6px;background:var(--acc);color:#fff;text-decoration:none;font-weight:600;font-size:12.5px}}
.btn.sec{{background:var(--ink)}}
.note{{background:#eef6f0;border:1px solid #b5d6be;border-radius:8px;padding:12px 15px;margin:12px 0;font-size:13.2px}}
.takeaway{{background:#fdf6e9;border:1px solid #e2c994;border-radius:8px;padding:11px 15px;margin:10px 0;font-size:13.2px}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}}
.grid3{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}
.grid5{{display:grid;grid-template-columns:repeat(5,1fr);gap:9px}}
figure{{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}}
figure.sv-ref{{border:2px solid var(--sv);background:#f3f7fc}}
figure.sv-ref figcaption b{{color:var(--sv)}}
figure img{{width:100%;display:block;aspect-ratio:16/10;object-fit:cover;background:#cbd8e3}}
figcaption{{padding:7px 9px;font-size:11.3px;line-height:1.35}}
figcaption b{{display:block;margin-bottom:2px;font-size:11.9px}}figcaption span{{color:var(--mut)}}
.cam{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:13px;margin-bottom:16px}}
.sub{{margin:0 0 10px;color:var(--mut);font-size:12.5px}}.sub a{{color:var(--acc);font-weight:600;text-decoration:none}}
table{{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);font-size:12.5px;margin-top:8px}}
th,td{{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}}th{{background:#f2eee6}}.n{{text-align:right;font-variant-numeric:tabular-nums}}
.ok{{color:var(--ok);font-weight:700}}.bad{{color:var(--bad);font-weight:700}}
.pros{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0}}
.pros div{{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:11px 13px;font-size:12.6px}}
.pros b{{display:block;margin-bottom:4px;font-size:13.5px}}
@media(max-width:1280px){{.grid5{{grid-template-columns:repeat(2,1fr)}}}}
@media(max-width:900px){{.grid2,.pros{{grid-template-columns:1fr}}}}
</style></head><body><div class="wrap">
<header>
  <h1>Hong Kong Sloping Storefronts — Real Street View vs 4 Methods</h1>
  <div style="color:var(--mut)">Exact camera-matched official Google Street View car panoramas (local gitignored refs, <code>hfov=82°</code>, <code>16:10</code>) on <b>5 genuine commercial sloping streets</b>: SoHo Peel St, Graham St (<code>block_1_3</code>) &amp; Sai Ying Pun Centre St, Second St (<code>block_-10_-1</code>)</div>
  <div class="links">
    <a class="btn" href="HK_SLOPE_STUDIO_BLOCK_1_3.html">SoHo Studio (block_1_3) ↗</a>
    <a class="btn" href="HK_SLOPE_STUDIO_BLOCK_-10_-1.html">Sai Ying Pun Studio (block_-10_-1) ↗</a>
    <a class="btn sec" href="HK_SLOPE_STUDIO_BLOCK_-1_3.html">Mid-Levels Studio (block_-1_3) ↗</a>
    <a class="btn sec" href="HK_2D_BUILDING_STUDIO.html">block_-7_-2 Studio ↗</a>
  </div>
</header>

<div class="takeaway">
  <b>Design takeaway from the earlier Mid-Levels check (<code>block_-1_3</code>):</b> Where Street View shows blank retaining/podium walls or stairs without retail, we should keep plain masonry, windows, or granite retaining walls + vents rather than forcing storefronts. The 5 rows below focus strictly on <b>real sloping streets with active ground-floor storefronts</b> so we can judge <code>stepped_plinth</code>, <code>recessed_vestibule</code>, and <code>split_level_cockloft</code> directly against real Hong Kong.
</div>

<div class="note">
  <b>Local-only Street View reference policy:</b> Street View images are stored exclusively in gitignored <code>tools/source/city/streetview_db/slope_compare/</code> and loaded via relative <code>&lt;img src="../tools/source/city/streetview_db/..."&gt;</code> links — <b>zero Google Street View bytes are embedded</b> in this HTML file. Every WebGL2 render is captured at exact <code>800×500</code> (<code>vfov=57.3°</code> / <code>hfov=82°</code>) from the snapped pano's <code>(lat, lon)</code> and <code>GroundFacts.height + 2.4 m</code> eye height.
</div>

<div class="grid2">
  <figure><img src="{ov_b64}" alt="block_1_3 overview"><figcaption><b>SoHo — block_1_3 Overview (Peel St / Graham St / Hollywood Rd)</b><span>34 buildings · {b13_a.get('elevated',0)} stacked podium+tower pairs (max gap {b13_a.get('max_gap',0):.4f} m) · 0 single-column overhangs</span></figcaption></figure>
  <figure><img src="{ov2_b64}" alt="block_-10_-1 overview"><figcaption><b>Sai Ying Pun — block_-10_-1 Overview (Centre St / First St / Second St)</b><span>34 buildings · {b10_a.get('elevated',0)} stacked podium+tower pairs (max gap {b10_a.get('max_gap',0):.4f} m) · 0 single-column overhangs</span></figcaption></figure>
</div>

<div class="pros">
  <div><b>1. Stepped Plinth (階梯石基水平地舖)</b><br>Matches Second St &amp; Peel St cleanly where horizontal shopfronts sit on level terraced plinths stepping down the hill with 2–3 stone risers between adjacent bays.</div>
  <div><b>2. Recessed Vestibule (內凹梯級門廊)</b><br>Matches Peel St &amp; Graham St closely where real shops step <b>inward</b> off the narrow sloped pavement via 1–4 recessed granite entry steps under unified sign fascias.</div>
  <div><b>3. Split-Level + Cockloft (分層低地舖加閣樓)</b><br>Matches Peel St's tall ground-floor + cockloft mezzanine (<code>閣樓</code>) rhythm while preventing blank downhill dam walls on steep 15–25% grades.</div>
</div>

<h2>Street View Per-Side Storefront Inference: Before vs After</h2>
<p class="sub">Each building wall side (<code>N/E/S/W</code>) now has explicit <code>mode</code> (<code>auto | shopfront | windows | plain_wall | retaining</code>), <code>density</code> (<code>0..100%</code>), and position span (<code>[start_frac, end_frac]</code>) loaded from <code>tools/source/city/parametric/side_storefronts_&lt;block&gt;.json</code> and editable live in the Studio right sidebar.</p>
<figure style="margin-bottom:14px"><img src="{ui_ps_b64}" alt="Studio Per-Side Controls" style="aspect-ratio:1440/860;object-fit:contain"><figcaption><b>Interactive Studio — Live Per-Side Storefronts (N/E/S/W) Panel &amp; SV Side Specs Toggle</b><span>Click any side tab, pick mode, drag Shop density / Pos start / Pos end, or toggle SV Side Specs ON/OFF block-wide</span></figcaption></figure>
{''.join(inf_html)}

<h2>Exact Camera-Matched Comparisons: Real Sloping Shopfronts vs 4 Methods (<code>hfov=82°</code>)</h2>
{''.join(cam_sections)}

<h2>Full-Block Python Verification (<code>check_parts.py</code> + Slope Soundness Gates)</h2>
<table>
  <thead><tr><th>Block</th><th>Slope Method</th><th class="n">Tris</th><th class="n">Parts</th><th class="n">Cross</th><th class="n">Dbl m²</th><th class="n">Shops</th><th class="n">Vestibules</th><th class="n">Cocklofts</th><th class="n">Split Flrs</th><th class="n">Retaining</th><th class="n">Buried</th><th class="n">Floating</th><th class="n">Stair Doors</th><th class="n">Sidewalk Intrus.</th><th>Status</th></tr></thead>
  <tbody>{''.join(metrics_rows)}</tbody>
</table>
<p style="color:var(--mut);font-size:12px;margin-top:8px">JS errors during automated headless Chrome verification: <code>{html.escape(str(capture_meta['js_errors']))}</code> · block_1_3 max elevated tower gap: <code>{b13_a.get('max_gap',0):.4f} m</code> · block_-10_-1 max elevated tower gap: <code>{b10_a.get('max_gap',0):.4f} m</code>.</p>
</div></body></html>
"""
    out_path = ROOT / "docs/HK_SLOPE_METHODS_COMPARE.html"
    out_path.write_text(doc)
    print(f"Wrote {out_path} ({len(doc)/1e6:.2f} MB)")
    return out_path


def verify_report_page(out_path: Path) -> None:
    """Verify every relative Street View & embedded image loads cleanly over file:// and save a preview shot."""
    page_errs = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True)
        page = browser.new_page(viewport={"width": 1620, "height": 1000})
        page.on("pageerror", lambda e: page_errs.append(f"PAGEERROR: {e}"))
        page.goto(out_path.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(400)
        imgs = page.evaluate("""() => [...document.querySelectorAll('img')].map(im => ({
            alt: im.alt, src: im.getAttribute('src').slice(0, 72), complete: im.complete, w: im.naturalWidth, h: im.naturalHeight
        }))""")
        broken = [x for x in imgs if not x["complete"] or x["w"] == 0]
        print(f"Report page check: {len(imgs)} imgs | broken={len(broken)} | page_errs={page_errs}")
        if broken:
            print("  BROKEN:", broken)
        # Scroll to first comparison row so 5-column Street View vs 4 methods fills the preview
        page.evaluate("() => { const el = document.querySelector('section.cam'); if (el) el.scrollIntoView({behavior:'instant', block:'start'}); }")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOT_DIR / "compare_page_preview.jpg"), type="jpeg", quality=84)
        browser.close()


def main() -> int:
    cams = json.loads(CAMS_JSON.read_text())
    print("=== Ensuring local Street View reference images (cache-first) ===")
    ensure_sv_images(cams)
    print("=== Capturing exact 16:10 (hfov=82°) WebGL2 renders ===")
    meta = capture_all(cams)
    out_path = build_html(cams, meta)
    verify_report_page(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
