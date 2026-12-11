#!/usr/bin/env python3
"""Build an interactive HTML comparison dashboard for the Godot 4.6 rendering experiment.

Outputs:
  captures/render_experiment/<block>/render_comparison.html
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

SETUP_META = [
    ("baseline", "1. Baseline PBR", "Current render_modes.gd: Sky IBL + SSR + SSAO + SSIL"),
    ("probes", "2. + ReflectionProbes", "7 box-projected street-canyon probes (360° facade & neon reflections)"),
    ("voxelgi", "3. + Prebaked VoxelGI", "256³ two-bounce prebaked VoxelGI + ReflectionProbes (architectural & neon bounce)"),
    ("sdfgi", "4. + Real-Time SDFGI", "4-cascade streaming SDFGI + occlusion + ReflectionProbes (zero per-block bake)"),
    ("tiltshift", "5. Direction C: Tilt-Shift", "Depth-aware Scheimpflug focal plane + 24-tap HDR bokeh + miniature grade (on VoxelGI)"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("block", default="block_-1_-2", nargs="?")
    args = parser.parse_args()

    out_dir = ROOT / "captures/render_experiment" / args.block
    metrics = json.loads((out_dir / "metrics.json").read_text())
    shots = metrics["shots"]
    results = metrics["results"]
    bake_ms = metrics.get("bake_ms", {})

    shots_js = json.dumps(shots)
    setups_js = json.dumps([{"id": s[0], "title": s[1], "desc": s[2]} for s in SETUP_META])
    results_js = json.dumps(results)
    bake_js = json.dumps(bake_ms)

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Godot 4.6 Rendering Experiment — {args.block}</title>
<style>
  :root {{
    --bg: #0e1117; --card: #161b24; --border: #283142;
    --text: #e6edf3; --muted: #93a1b5; --accent: #f5b942; --accent2: #38bdf8;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", sans-serif;
          background: var(--bg); color: var(--text); padding: 20px 26px 64px; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px;
            border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  .sub {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  button, select {{
    background: var(--card); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 8px 14px; font-size: 13px; cursor: pointer; font-weight: 600;
  }}
  button.active {{ background: var(--accent); color: #111; border-color: var(--accent); }}
  .metrics {{ display: grid; grid-template-columns: repeat(5, minmax(170px, 1fr)); gap: 10px; margin-bottom: 24px; }}
  .mcard {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }}
  .mcard h3 {{ margin: 0 0 4px; font-size: 13px; color: var(--accent); }}
  .mcard .desc {{ font-size: 11.5px; color: var(--muted); line-height: 1.4; min-height: 32px; }}
  .mcard .stat {{ margin-top: 8px; font-size: 12.5px; font-family: ui-monospace, SFMono-Regular, monospace; color: #cde6ff; }}
  .section {{ margin-bottom: 30px; }}
  .section-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }}
  .section h2 {{ margin: 0; font-size: 16px; }}
  .tag {{ font-size: 11px; padding: 2px 8px; border-radius: 99px; background: #222c3c; color: var(--accent2); }}
  .grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }}
  @media (max-width: 1280px) {{ .grid, .metrics {{ grid-template-columns: repeat(2, 1fr); }} }}
  .tile {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; cursor: zoom-in; transition: transform .12s; }}
  .tile:hover {{ transform: translateY(-2px); border-color: var(--accent); }}
  .tile img {{ width: 100%; display: block; aspect-ratio: 16/9; object-fit: cover; background: #000; }}
  .tile .cap {{ padding: 7px 10px; font-size: 12px; display: flex; justify-content: space-between; color: var(--muted); }}
  .tile .cap strong {{ color: var(--text); }}

  /* Split-screen interactive slider */
  .slider-panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 26px; }}
  .slider-controls {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 12px; font-size: 13px; }}
  .compare-wrap {{ position: relative; width: 100%; max-width: 1180px; margin: 0 auto; aspect-ratio: 16/9;
                   overflow: hidden; border-radius: 8px; user-select: none; cursor: ew-resize; border: 1px solid var(--border); }}
  .compare-wrap img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }}
  .compare-top {{ position: absolute; inset: 0; overflow: hidden; }}
  .compare-line {{ position: absolute; top: 0; bottom: 0; width: 2px; background: var(--accent); pointer-events: none; }}
  .compare-badge {{ position: absolute; top: 12px; padding: 4px 10px; border-radius: 6px;
                    background: rgba(14,17,23,.82); font-size: 12px; font-weight: 600; pointer-events: none; }}
  .badge-l {{ left: 12px; color: var(--accent); }}
  .badge-r {{ right: 12px; color: var(--accent2); }}

  /* Lightbox */
  #lightbox {{ position: fixed; inset: 0; background: rgba(0,0,0,.92); display: none; align-items: center;
               justify-content: center; flex-direction: column; z-index: 999; padding: 20px; }}
  #lightbox img {{ max-width: 94vw; max-height: 84vh; border-radius: 8px; border: 1px solid #444; }}
  #lightbox .lcap {{ margin-top: 12px; color: #ddd; font-size: 14px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Godot 4.6 Forward+ Rendering Experiment — <code>{args.block}</code></h1>
    <div class="sub">Identical camera poses &amp; Day (14:30) / Night (21:30) sun/sky lighting across Baseline, ReflectionProbes, Prebaked VoxelGI, Real-Time SDFGI, and Direction C Tilt-Shift.</div>
  </div>
  <div class="controls">
    <button id="btn-day" class="active" onclick="setTime('day')">Day (14:30)</button>
    <button id="btn-night" onclick="setTime('night')">Night (21:30)</button>
  </div>
</header>

<div id="metrics" class="metrics"></div>

<div class="slider-panel">
  <div class="slider-controls">
    <strong>Interactive Split-Screen Compare:</strong>
    <label>Camera: <select id="sel-shot" onchange="updateSlider()"></select></label>
    <label>Left: <select id="sel-left" onchange="updateSlider()"></select></label>
    <label>Right: <select id="sel-right" onchange="updateSlider()"></select></label>
  </div>
  <div id="compare-wrap" class="compare-wrap">
    <img id="cmp-right" alt="Right" />
    <div id="cmp-top" class="compare-top"><img id="cmp-left" alt="Left" /></div>
    <div id="cmp-line" class="compare-line"></div>
    <div id="badge-l" class="compare-badge badge-l"></div>
    <div id="badge-r" class="compare-badge badge-r"></div>
  </div>
</div>

<div id="gallery"></div>

<div id="lightbox" onclick="this.style.display='none'">
  <img id="lb-img" alt="Zoom" />
  <div id="lb-cap" class="lcap"></div>
</div>

<script>
const SHOTS = {shots_js};
const SETUPS = {setups_js};
const RESULTS = {results_js};
const BAKE_MS = {bake_js};
let curTime = 'day';
let splitPos = 0.5;

function imgPath(setup, time, shot) {{ return `${{setup}}_${{time}}_${{shot}}.png`; }}

function initSelectors() {{
  const sShot = document.getElementById('sel-shot');
  SHOTS.forEach(s => {{
    const o = document.createElement('option'); o.value = s.id; o.textContent = s.label; sShot.appendChild(o);
  }});
  const sL = document.getElementById('sel-left'), sR = document.getElementById('sel-right');
  SETUPS.forEach(st => {{
    const o1 = document.createElement('option'); o1.value = st.id; o1.textContent = st.title; sL.appendChild(o1);
    const o2 = document.createElement('option'); o2.value = st.id; o2.textContent = st.title; sR.appendChild(o2);
  }});
  sShot.value = 'diorama_ne';
  sL.value = 'baseline';
  sR.value = 'tiltshift';
}}

function renderMetrics() {{
  const el = document.getElementById('metrics');
  el.innerHTML = SETUPS.map(st => {{
    const r = RESULTS[`${{st.id}}_${{curTime}}`] || {{}};
    let extra = '';
    if (st.id === 'voxelgi' || st.id === 'tiltshift') {{
      extra = ` · bake ${{BAKE_MS['voxelgi_' + curTime] || 0}}ms`;
    }}
    return `<div class="mcard">
      <h3>${{st.title}}</h3>
      <div class="desc">${{st.desc}}</div>
      <div class="stat">${{r.median_frame_ms ?? '?'}} ms (${{r.est_fps ?? '?'}} FPS) · ${{r.draw_calls ?? '?'}} DC${{extra}}</div>
    </div>`;
  }}).join('');
}}

function renderGallery() {{
  const g = document.getElementById('gallery');
  g.innerHTML = SHOTS.map(sh => `
    <div class="section">
      <div class="section-head">
        <h2>${{sh.label}}</h2>
        <span class="tag">FOV ${{sh.fov}}° · ${{curTime.toUpperCase()}}</span>
      </div>
      <div class="grid">
        ${{SETUPS.map(st => {{
          const src = imgPath(st.id, curTime, sh.id);
          const r = RESULTS[`${{st.id}}_${{curTime}}`] || {{}};
          return `<div class="tile" onclick="openLightbox('${{src}}', '${{sh.label}} — ${{st.title}} (${{curTime.toUpperCase()}})')">
            <img src="${{src}}" loading="lazy" />
            <div class="cap"><strong>${{st.title}}</strong><span>${{r.median_frame_ms ?? '?'}} ms</span></div>
          </div>`;
        }}).join('')}}
      </div>
    </div>
  `).join('');
}}

function applySplit(p) {{
  splitPos = Math.max(0.02, Math.min(0.98, p));
  const pct = (splitPos * 100).toFixed(2) + '%';
  document.getElementById('cmp-top').style.clipPath = `inset(0 ${{(100 - splitPos*100).toFixed(2)}}% 0 0)`;
  document.getElementById('cmp-line').style.left = pct;
}}

function updateSlider() {{
  const sh = document.getElementById('sel-shot').value;
  const l = document.getElementById('sel-left').value;
  const r = document.getElementById('sel-right').value;
  document.getElementById('cmp-left').src = imgPath(l, curTime, sh);
  document.getElementById('cmp-right').src = imgPath(r, curTime, sh);
  document.getElementById('badge-l').textContent = SETUPS.find(x => x.id === l).title;
  document.getElementById('badge-r').textContent = SETUPS.find(x => x.id === r).title;
  applySplit(splitPos);
}}

function setTime(t) {{
  curTime = t;
  document.getElementById('btn-day').classList.toggle('active', t === 'day');
  document.getElementById('btn-night').classList.toggle('active', t === 'night');
  renderMetrics();
  renderGallery();
  updateSlider();
}}

function openLightbox(src, cap) {{
  document.getElementById('lb-img').src = src;
  document.getElementById('lb-cap').textContent = cap;
  document.getElementById('lightbox').style.display = 'flex';
}}

const wrap = document.getElementById('compare-wrap');
let dragging = false;
wrap.addEventListener('pointerdown', e => {{ dragging = true; wrap.setPointerCapture(e.pointerId); const b = wrap.getBoundingClientRect(); applySplit((e.clientX - b.left) / b.width); }});
wrap.addEventListener('pointermove', e => {{ if (!dragging) return; const b = wrap.getBoundingClientRect(); applySplit((e.clientX - b.left) / b.width); }});
wrap.addEventListener('pointerup', () => dragging = false);
document.addEventListener('keydown', e => {{ if (e.key === 'Escape') document.getElementById('lightbox').style.display = 'none'; }});

initSelectors();
setTime('day');
</script>
</body>
</html>
"""
    out_html = out_dir / "render_comparison.html"
    out_html.write_text(html)
    print("WROTE_RENDER_REPORT", out_html.relative_to(ROOT))


if __name__ == "__main__":
    main()
