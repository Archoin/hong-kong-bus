#!/usr/bin/env python3
"""Build a self-contained interactive HTML comparison report for a block's progressive
facade layers (v2 Baseline | Layer 1 | Layer 1+2 | Layer 1+2+3), Day & Night, plus
LandsD Photo Reference and Google Street View cross-references.

Usage:
  .venv-city/bin/python tools/city/facades/build_html_report.py block_-1_-2
"""
import argparse
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", help="Block name, e.g. block_-1_-2")
    parser.add_argument("--gsv-dir", default="", help="Optional directory containing streetview screenshots")
    args = parser.parse_args()

    review_dir = ROOT / "captures/facade_review" / args.block
    cameras = json.loads((review_dir / "cameras.json").read_text())
    atlas_meta = json.loads((ROOT / "assets/city/facades" / f"{args.block}_atlas.json").read_text())
    const_path = ROOT / "assets/city/facades" / f"{args.block}_construction.json"
    const_meta = json.loads(const_path.read_text()) if const_path.exists() else {"sites": []}

    # Optionally copy local Street View shots into git-ignored gsv_ref/ so HTML relative paths work
    gsv_map = {}
    gsv_ref = review_dir / "gsv_ref"
    gsv_ref.mkdir(parents=True, exist_ok=True)
    if args.gsv_dir:
        src = Path(args.gsv_dir)
        mapping = {
            "east_street": "step_16.png",
            "south_street": "step_30.png",
            "north_street": "step_49.png",
            "west_street": "step_55.png",
        }
        for cname, fname in mapping.items():
            if (src / fname).exists():
                dest = gsv_ref / f"gsv_{cname}.png"
                shutil.copy2(src / fname, dest)
                gsv_map[cname] = f"gsv_ref/{dest.name}"
    else:
        for cname in cameras:
            for ext in ("jpg", "png"):
                p = gsv_ref / f"gsv_{cname}.{ext}"
                if p.exists():
                    gsv_map[cname] = f"gsv_ref/{p.name}"
                    break

    stages = [
        ("v2", "Baseline (v2)", "Clean flat parametric atlas + connected-island classifier"),
        ("layer1", "Layer 1", "+ Normal map, glass sky-gradient & recess shadows, bilingual HK shopfronts & building titles, clean tile/stone/metal micro-textures"),
        ("layer12", "Layer 1 + 2", "+ Lightweight 3D facade relief: glowing HK blade signs, concrete window hoods, tidy AC clusters, rooftop tanks & masts"),
        ("layer123", "Layer 1 + 2 + 3", "+ Missing OSM building filled with HK under-construction model (bamboo scaffolding, green netting, catch-fans, hoarding, tower crane)"),
    ]

    # Filter to stages that exist
    active_stages = [s for s in stages if (review_dir / "stages" / s[0]).exists()]

    sections_html = []
    nav_links = []
    cam_data_js = {}

    for cname, cspec in cameras.items():
        label = cspec["label"]
        nav_links.append(f'<a href="#cam-{cname}">{html.escape(label.split("(")[0].strip())}</a>')

        ref_landsd = f"ref_view_{cname}.png"
        ref_gsv = gsv_map.get(cname, "")

        cam_data_js[cname] = {
            "label": label,
            "ref_landsd": ref_landsd,
            "ref_gsv": ref_gsv,
            "stages": {
                sid: {
                    "day": f"stages/{sid}/clean_day_{cname}.png",
                    "night": f"stages/{sid}/clean_night_{cname}.png",
                }
                for sid, _, _ in active_stages
            },
        }

        ref_cards = f"""
        <div class="ref-card">
          <div class="card-head">LandsD Textured GLTF Reference</div>
          <img src="{ref_landsd}" loading="lazy" onclick="openLightbox('{cname}', 'ref_landsd')" alt="LandsD ref">
        </div>"""
        if ref_gsv:
            ref_cards += f"""
        <div class="ref-card">
          <div class="card-head">Google Street View Reference (local visual check)</div>
          <img src="{ref_gsv}" loading="lazy" onclick="openLightbox('{cname}', 'ref_gsv')" alt="GSV ref">
        </div>"""

        stage_cards_day = []
        stage_cards_night = []
        for sid, stitle, sdesc in active_stages:
            day_src = f"stages/{sid}/clean_day_{cname}.png"
            ngt_src = f"stages/{sid}/clean_night_{cname}.png"
            stage_cards_day.append(f"""
            <div class="stage-card">
              <div class="card-head"><span class="badge badge-{sid}">{html.escape(stitle)}</span> <span class="sub">Day</span></div>
              <img src="{day_src}" loading="lazy" onclick="openLightbox('{cname}', '{sid}', 'day')" alt="{stitle} day">
              <div class="card-desc">{html.escape(sdesc)}</div>
            </div>""")
            stage_cards_night.append(f"""
            <div class="stage-card">
              <div class="card-head"><span class="badge badge-{sid}">{html.escape(stitle)}</span> <span class="sub">Night</span></div>
              <img src="{ngt_src}" loading="lazy" onclick="openLightbox('{cname}', '{sid}', 'night')" alt="{stitle} night">
              <div class="card-desc">{html.escape(sdesc)}</div>
            </div>""")

        sections_html.append(f"""
        <section class="cam-section" id="cam-{cname}">
          <div class="cam-header">
            <h2>{html.escape(label)}</h2>
            <button class="slider-btn" onclick="openSlider('{cname}')">Compare with Split Slider</button>
          </div>
          <div class="ref-row">{ref_cards}</div>
          <div class="stage-grid mode-day">{"".join(stage_cards_day)}</div>
          <div class="stage-grid mode-night">{"".join(stage_cards_night)}</div>
        </section>
        """)

    sites_txt = ", ".join(f"{s['name'] or s['osm_id']} ({s['area_m2']} m², {s['height_m']} m)" for s in const_meta.get("sites", [])) or "None"

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(args.block)} — Facade Layer Comparison Report</title>
<style>
  :root {{
    --bg: #0f1319; --panel: #171c26; --card: #1d2431; --border: #2b3547;
    --text: #eef2f8; --muted: #9aa7bd; --accent: #4aa3df;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; background: var(--bg); color: var(--text); }}
  header {{
    position: sticky; top: 0; z-index: 40; background: rgba(15,19,25,0.95);
    backdrop-filter: blur(8px); border-bottom: 1px solid var(--border);
    padding: 12px 20px; display: flex; flex-wrap: wrap; align-items: center; gap: 14px; justify-content: space-between;
  }}
  header h1 {{ margin: 0; font-size: 18px; letter-spacing: 0.2px; }}
  .controls {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .btn-group button {{
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    padding: 6px 12px; cursor: pointer; font-size: 13px; border-radius: 6px;
  }}
  .btn-group button.active {{ background: var(--accent); color: #07131d; border-color: var(--accent); font-weight: 600; }}
  nav.cam-nav {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  nav.cam-nav a {{ color: var(--muted); text-decoration: none; font-size: 12px; padding: 4px 8px; background: var(--panel); border: 1px solid var(--border); border-radius: 5px; }}
  nav.cam-nav a:hover {{ color: var(--text); border-color: var(--accent); }}
  .summary {{ max-width: 1720px; margin: 16px auto 0; padding: 0 20px; display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }}
  .summary-box {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; font-size: 13px; color: var(--muted); }}
  .summary-box strong {{ color: var(--text); display: block; margin-bottom: 4px; font-size: 14px; }}
  main {{ max-width: 1720px; margin: 14px auto 60px; padding: 0 20px; }}
  .cam-section {{ margin-top: 28px; padding: 18px; background: var(--panel); border: 1px solid var(--border); border-radius: 12px; }}
  .cam-header {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }}
  .cam-header h2 {{ margin: 0; font-size: 18px; }}
  .slider-btn {{ background: #26354d; color: #dbeafe; border: 1px solid #3c567e; padding: 6px 12px; border-radius: 6px; cursor: pointer; font-size: 13px; }}
  .slider-btn:hover {{ background: #334a6b; }}
  .ref-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; margin-bottom: 14px; }}
  .stage-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 12px; margin-bottom: 12px; }}
  .ref-card, .stage-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; display: flex; flex-direction: column; }}
  .card-head {{ padding: 8px 10px; font-size: 13px; font-weight: 600; background: #141923; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }}
  .card-head .sub {{ color: var(--muted); font-weight: 400; font-size: 12px; }}
  .ref-card img, .stage-card img {{ width: 100%; height: auto; display: block; cursor: zoom-in; background: #0a0d12; }}
  .ref-card img {{ max-height: 360px; object-fit: contain; }}
  .card-desc {{ padding: 8px 10px; font-size: 12px; color: var(--muted); line-height: 1.4; }}
  .badge {{ padding: 2px 7px; border-radius: 4px; font-size: 12px; }}
  .badge-v2 {{ background: #334155; color: #e2e8f0; }}
  .badge-layer1 {{ background: #1e40af; color: #dbeafe; }}
  .badge-layer12 {{ background: #7c2d12; color: #ffedd5; }}
  .badge-layer123 {{ background: #065f46; color: #d1fae5; }}
  body.view-day .mode-night {{ display: none; }}
  body.view-night .mode-day {{ display: none; }}
  /* Lightbox & Split Slider Modal */
  .modal {{ display: none; position: fixed; inset: 0; z-index: 100; background: rgba(6,8,12,0.94); align-items: center; justify-content: center; flex-direction: column; padding: 20px; }}
  .modal.open {{ display: flex; }}
  .modal-bar {{ width: 100%; max-width: 1400px; display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; gap: 12px; flex-wrap: wrap; }}
  .modal-bar select, .modal-bar button {{ background: var(--card); color: var(--text); border: 1px solid var(--border); padding: 6px 10px; border-radius: 6px; font-size: 13px; cursor: pointer; }}
  #lb-img {{ max-width: 96vw; max-height: 84vh; border-radius: 6px; border: 1px solid var(--border); }}
  .split-wrap {{ position: relative; width: min(1280px, 94vw); aspect-ratio: 16 / 9; overflow: hidden; border-radius: 8px; border: 1px solid var(--border); user-select: none; background: #000; }}
  .split-wrap img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }}
  .split-overlay {{ position: absolute; inset: 0; overflow: hidden; width: 50%; border-right: 2px solid #fff; }}
  .split-overlay img {{ width: min(1280px, 94vw); max-width: none; height: 100%; object-fit: cover; }}
  .split-range {{ width: min(1280px, 94vw); margin-top: 10px; accent-color: var(--accent); }}
  .split-tags {{ position: absolute; top: 12px; left: 12px; right: 12px; display: flex; justify-content: space-between; pointer-events: none; z-index: 5; }}
  .split-tags span {{ background: rgba(15,19,25,0.82); padding: 4px 10px; border-radius: 5px; font-size: 13px; border: 1px solid var(--border); }}
</style>
</head>
<body class="view-day">
<header>
  <div>
    <h1>Hong Kong City Block Review — {html.escape(args.block)}</h1>
  </div>
  <nav class="cam-nav">{"".join(nav_links)}</nav>
  <div class="controls btn-group">
    <button id="btn-day" class="active" onclick="setMode('day')">Day</button>
    <button id="btn-night" onclick="setMode('night')">Night</button>
    <button id="btn-both" onclick="setMode('both')">Day + Night</button>
  </div>
</header>

<div class="summary">
  <div class="summary-box"><strong>Layer 1 — Richer 2D Atlas + Normal Map</strong>{atlas_meta['width']}×{atlas_meta['height']} at {atlas_meta['ppm']} px/m. Adds baked tangent-space normal map, recessed glass sky-gradients &amp; blinds, bilingual HK shopfront signage &amp; podium titles, clean tile/stone/metal materiality.</div>
  <div class="summary-box"><strong>Layer 1 + 2 — Lightweight 3D Facade Relief</strong>Adds non-colliding 3D projecting HK blade signs (above 5.5 m clearance, lit at night), Dawning House concrete window hoods, tidy split-unit AC clusters on flat walls, and rooftop tanks/masts.</div>
  <div class="summary-box"><strong>Layer 1 + 2 + 3 — Under-Construction Fill</strong>Missing OSM lot(s) filled: {html.escape(sites_txt)}. Bamboo scaffolding, emerald-green safety netting, catch-fan decks, red/cream street hoarding, and rooftop yellow tower crane.</div>
</div>

<main>{"".join(sections_html)}</main>

<!-- Full-res Lightbox -->
<div class="modal" id="lb-modal" onclick="if(event.target===this) closeModals()">
  <div class="modal-bar">
    <strong id="lb-title"></strong>
    <div style="display:flex;gap:8px;">
      <button onclick="stepLightbox(-1)">← Prev Stage</button>
      <button onclick="stepLightbox(1)">Next Stage →</button>
      <button onclick="closeModals()">Close (Esc)</button>
    </div>
  </div>
  <img id="lb-img" src="" alt="">
</div>

<!-- Split-Screen Slider Modal -->
<div class="modal" id="split-modal" onclick="if(event.target===this) closeModals()">
  <div class="modal-bar">
    <strong id="split-title"></strong>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
      <label>Left: <select id="sel-left" onchange="updateSplit()"></select></label>
      <label>Right: <select id="sel-right" onchange="updateSplit()"></select></label>
      <label>Time: <select id="sel-time" onchange="updateSplit()"><option value="day">Day</option><option value="night">Night</option></select></label>
      <button onclick="closeModals()">Close (Esc)</button>
    </div>
  </div>
  <div class="split-wrap" id="split-wrap">
    <div class="split-tags"><span id="tag-left"></span><span id="tag-right"></span></div>
    <img id="split-img-right" src="">
    <div class="split-overlay" id="split-overlay"><img id="split-img-left" src=""></div>
  </div>
  <input class="split-range" id="split-range" type="range" min="0" max="100" value="50" oninput="setSplitPos(this.value)">
</div>

<script>
const CAMS = {json.dumps(cam_data_js)};
const STAGE_ORDER = {json.dumps([s[0] for s in active_stages])};
const STAGE_LABELS = {json.dumps({s[0]: s[1] for s in active_stages})};
let lbState = {{ cam: null, idx: 0, time: 'day' }};
let splitCam = null;

function setMode(m) {{
  document.body.className = 'view-' + m;
  ['day','night','both'].forEach(k => document.getElementById('btn-' + k).classList.toggle('active', k === m));
}}

function openLightbox(cam, key, time='day') {{
  const c = CAMS[cam];
  const img = document.getElementById('lb-img');
  const title = document.getElementById('lb-title');
  if (key === 'ref_landsd' || key === 'ref_gsv') {{
    lbState = {{ cam, idx: -1, time }};
    img.src = c[key];
    title.textContent = c.label + ' — ' + (key === 'ref_landsd' ? 'LandsD Reference' : 'Google Street View Reference');
  }} else {{
    const idx = Math.max(0, STAGE_ORDER.indexOf(key));
    lbState = {{ cam, idx, time }};
    img.src = c.stages[STAGE_ORDER[idx]][time];
    title.textContent = `${{c.label}} — ${{STAGE_LABELS[STAGE_ORDER[idx]]}} (${{time}})`;
  }}
  document.getElementById('lb-modal').classList.add('open');
}}

function stepLightbox(delta) {{
  if (!lbState.cam || lbState.idx < 0) return;
  lbState.idx = (lbState.idx + delta + STAGE_ORDER.length) % STAGE_ORDER.length;
  openLightbox(lbState.cam, STAGE_ORDER[lbState.idx], lbState.time);
}}

function openSlider(cam) {{
  splitCam = cam;
  const opts = [['ref_landsd', 'LandsD Reference'], ...STAGE_ORDER.map(s => [s, STAGE_LABELS[s]])];
  const sl = document.getElementById('sel-left');
  const sr = document.getElementById('sel-right');
  sl.innerHTML = opts.map(([k,v]) => `<option value="${{k}}">${{v}}</option>`).join('');
  sr.innerHTML = opts.map(([k,v]) => `<option value="${{k}}">${{v}}</option>`).join('');
  sl.value = STAGE_ORDER[0] || 'v2';
  sr.value = STAGE_ORDER[STAGE_ORDER.length - 1] || 'layer123';
  document.getElementById('split-title').textContent = CAMS[cam].label;
  updateSplit();
  setSplitPos(50);
  document.getElementById('split-modal').classList.add('open');
}}

function resolveSrc(cam, key, time) {{
  if (key === 'ref_landsd') return CAMS[cam].ref_landsd;
  return CAMS[cam].stages[key][time];
}}

function updateSplit() {{
  if (!splitCam) return;
  const l = document.getElementById('sel-left').value;
  const r = document.getElementById('sel-right').value;
  const t = document.getElementById('sel-time').value;
  document.getElementById('split-img-left').src = resolveSrc(splitCam, l, t);
  document.getElementById('split-img-right').src = resolveSrc(splitCam, r, t);
  document.getElementById('tag-left').textContent = l === 'ref_landsd' ? 'LandsD Ref' : `${{STAGE_LABELS[l]}} (${{t}})`;
  document.getElementById('tag-right').textContent = r === 'ref_landsd' ? 'LandsD Ref' : `${{STAGE_LABELS[r]}} (${{t}})`;
}}

function setSplitPos(val) {{
  document.getElementById('split-overlay').style.width = val + '%';
  document.getElementById('split-range').value = val;
}}

function closeModals() {{
  document.getElementById('lb-modal').classList.remove('open');
  document.getElementById('split-modal').classList.remove('open');
}}

document.addEventListener('keydown', e => {{
  if (e.key === 'Escape') closeModals();
  if (document.getElementById('lb-modal').classList.contains('open')) {{
    if (e.key === 'ArrowLeft') stepLightbox(-1);
    if (e.key === 'ArrowRight') stepLightbox(1);
  }}
}});
</script>
</body>
</html>
"""
    out_html = review_dir / "layer_comparison.html"
    out_html.write_text(doc)
    print("WROTE_HTML", out_html.relative_to(ROOT))


if __name__ == "__main__":
    main()
