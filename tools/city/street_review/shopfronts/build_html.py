"""Compile all 36 Godot 3D renders (9 scenes x Day/Night x Left/Right angles) and
exact triangle stats into a self-contained interactive review HTML at docs/SHOPFRONT_IDEAS.html.
"""
import base64, io, json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
STUDY = ROOT / "captures/shopfront_study"
FRAMES = STUDY / "frames"
OUT_HTML = ROOT / "docs/SHOPFRONT_IDEAS.html"

stats = json.loads((STUDY / "stats.json").read_text())
base_tris = stats["baseline"]["tris_per_bay"]

def encode_jpg(path: Path, max_w: int = 1120, quality: int = 84) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        nh = int(round(im.height * (max_w / im.width)))
        im = im.resize((max_w, nh), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

SCENES_META = [
    {
        "id": "baseline",
        "num": "Baseline · Reference",
        "title": "Current 3D Recessed Interiors (Control)",
        "tag": "5,684 tris / bay · Reference",
        "shader": "Standard PBR",
        "vibe": "Tidy miniature rooms with 3D shelves, jars, tables & stools",
        "pitch": "This is the current ground-floor approach from <code>street_review/build.py</code>: each 5 m shop bay carves 3.5 m inward with 3D shelves, jars, cash register, tables, and chairs. Crisp up close, but costs <strong>22,736 triangles across just 4 bays</strong>.",
        "bullets": [
            "Every bay builds walls, floor, ceiling, counter, 24+ back-shelf boxes, and 50+ front display cylinders/items.",
            "Compare against the 7 ideas below—all rendered in this exact same street, signs, camera & lighting!"
        ],
        "pros": ["True physical parallax inside doorways", "Familiar architectural look"],
        "watch": ["5,684 tris/bay burns polygon budget fast", "Half-empty shelves feel quiet rather than hectic HK"],
    },
    {
        "id": "idea1",
        "num": "Idea 01 · Pure 2D Atlas",
        "title": "Sticker-Bombed Glass (\"You Literally Can't See Inside!\")",
        "tag": "Pure 2D texture · 0 shader work",
        "shader": "Standard PBR",
        "vibe": "Deadpan hyper-real HK promo chaos",
        "pitch": "Real busy HK shops bury their windows under overlapping fluorescent starburst tags, crooked A4 menus, and cardboard boxes pressed right against the glass. Zero interior needed because <em>the flyers ARE the storefront</em>.",
        "bullets": [
            "<strong>Contradictory promos:</strong> <code>執笠大清貨!!</code> (Closing Sale) taped right next to <code>新張誌慶!</code> (Grand Opening), and <code>最後3天! (貼咗3年)</code>.",
            "<strong>Bus-driver Easter eggs:</strong> <code>巴士司機加底免費!</code> &amp; <code>唔收一千元紙!</code>, plus a sleeping orange cat on top of cardboard boxes.",
            "<strong>Drop-in pipeline fit:</strong> Can be stamped procedurally in <code>build_facade_atlas.py</code> with zero geometry or shader changes."
        ],
        "pros": ["99.5% fewer triangles (26/bay incl. awning)", "Unmistakably authentic Hong Kong energy", "Zero shader complexity"],
        "watch": ["Best with crisp ground-floor texel density", "Mix with calmer bays so a whole street doesn't feel uniformly papered"],
    },
    {
        "id": "idea2",
        "num": "Idea 02 · Backlit Frosted Glass",
        "title": "Shadow-Puppet Frosted Glass (\"Silhouette Comedy Theater\")",
        "tag": "Backlit silhouette · Incredible at night!",
        "shader": "Optional 4-frame UV flipbook",
        "vibe": "Slapstick living cartoon shadow theater",
        "pitch": "Turn steamed/ribbed glass into a warm backlit shadow-puppet stage! Even as a still render it immediately reads as bustling activity—and in Godot a tiny 4-frame UV flipbook makes the cleaver chop, tea tower wobble, and cauldron bubble at near-zero GPU cost.",
        "bullets": [
            "<strong>Cloud Crane Antiques:</strong> Panicking owner holding a wobbling vase tower while a cat knocks over a Ming jar.",
            "<strong>Tsui Wan Cafe:</strong> Hanging roast ducks, giant chopping cleaver, and a waiter balancing a 5-cup wobbling milk-tea tower.",
            "<strong>Wexsons &amp; Hour25:</strong> Pharmacist tossing giant capsules into a cauldron; convenience cashier scanning a towering cup-noodle stack."
        ],
        "pros": ["99.5% fewer triangles (26/bay)", "Steals the show at night—glowing warmth spills onto the sidewalk", "Instant storytelling at 50 km/h"],
        "watch": ["Daytime contrast is softer than night—best paired with bright awnings/signs", "Keep animated bays to ~30% of a street so motion feels special"],
    },
    {
        "id": "idea3",
        "num": "Idea 03 · 25 cm Exterior Bas-Relief",
        "title": "The \"Sidewalk Spillover\" Wall (All Comedy Outside!)",
        "tag": "0 cm inward · +30 cm sidewalk props",
        "shader": "Standard PBR (MultiMesh)",
        "vibe": "Cheeky Hong Kong 阻街 street clutter",
        "pitch": "Keep the building wall 100% flat and move all 3D geometry <strong>outside</strong> into a 30–60 cm non-colliding sidewalk strip! Hong Kong shops notoriously invade the pavement—and exterior silhouettes cast real shadows along the street.",
        "bullets": [
            "<strong>Bickering A-Frames:</strong> Tsui Wan's yellow board (<code>全港最平! CHEAPEST IN HK!! &gt;&gt;</code>) arguing with Wexsons' red board (<code>&lt;&lt; 隔離講大話 我先係最平!</code>).",
            "<strong>Leaning Tower of Toilet Paper:</strong> Four precarious packs stacked outside Wexsons, held together by one diagonal strip of red packing tape.",
            "<strong>Crates &amp; Red Stools:</strong> Foam fresh-goods crates (<code>生猛鮮貨!!</code>), antique warning boxes, and HK plastic red stools."
        ],
        "pros": ["98.5% fewer triangles (87/bay)", "Real 3D sidewalk silhouettes &amp; cast shadows", "Zero cuts into LandsD building hulls"],
        "watch": ["Flat dark windows behind look quiet unless paired with stickers/shadows/parallax", "Keep props raycast-clipped clear of road kerbs"],
    },
    {
        "id": "idea4",
        "num": "Idea 04 · Flat Corrugated Shutters",
        "title": "Roll-Up Shutter Gags &amp; Peeking Shop Cat (貓店長)",
        "tag": "Lowest poly of all · 14 tris / bay!",
        "shader": "Standard PBR",
        "vibe": "Dry HK street humor + peeking cats",
        "pitch": "On real Sheung Wan &amp; Central streets, 30–40% of ground-floor bays have corrugated shutters. Vary shutter heights between <strong>closed excuse notes</strong>, <strong>half-open slippers</strong>, and a <strong>glowing peeking cat gap</strong>!",
        "bullets": [
            "<strong>Bay 0 (Closed):</strong> Stenciled <code>請勿泊車!</code> + giant taped notice: <code>老闆中咗六合彩 今日休息 · 聽日再睇心情</code>.",
            "<strong>Bay 1 (Peeking Cat):</strong> Shutter pulled 65% down with warm light + black <code>貓店長當值中</code> staring out under <code>去咗飲茶 15分鐘返 (已貼足四個鐘)</code>.",
            "<strong>Bay 2 &amp; 3:</strong> Red plastic slippers + legs visible under half-open shutter; glowing night slit with two pairs of cat eyes."
        ],
        "pros": ["99.8% fewer triangles (14/bay!)", "Already supported by existing shutter logic in <code>build_facade_atlas.py</code>", "Breaks visual repetition between bright open shops"],
        "watch": ["Too many closed shutters in a row can feel sleepy—use on ~25–35% of bays for rhythm"],
    },
    {
        "id": "idea5",
        "num": "Idea 05 · Stylized Graphic-Novel Atlas",
        "title": "HK Comic / Pop-Art Window (\"Embrace the Flatness!\")",
        "tag": "Bold ink outlines · 50 km/h punch",
        "shader": "Standard PBR",
        "vibe": "Old Master Q / McDull / arcade pop",
        "pitch": "Stop pretending a flat texture is a photorealistic interior—turn each ground-floor window into a <strong>bold, stylized Hong Kong comic panel</strong> with thick ink outlines, halftone bursts, oversized icons, and cheeky speech bubbles.",
        "bullets": [
            "<strong>Antiques:</strong> Smug blue-and-white Ming vase wearing golden sunglasses (<code>真定假? 唔話你知!</code>).",
            "<strong>Cafe:</strong> Colossal pineapple bun with thick melting butter slab (<code>新鮮出爐!! 燙嘴!</code>).",
            "<strong>Pharmacy &amp; Mart:</strong> Giant bespectacled eyes watching the bus (<code>睇唔清條路? 買支眼藥水啦!</code>) &amp; wide-awake 25:00 clock with curry fishballs."
        ],
        "pros": ["99.5% fewer triangles (26/bay)", "Unbeatable 0.2-second readability at high driving speed", "Instant signature art identity"],
        "watch": ["Strongly stylized—check if the contrast with semi-realistic upper tong lau apartments feels intentional to your eye"],
    },
    {
        "id": "idea6",
        "num": "Idea 06 · Real Godot 2-Layer Parallax Shader",
        "title": "Paper-Theater Parallax Shadowbox (2-Tri Depth Illusion!)",
        "tag": "Toggle Left ↔ Right angle to see 3D shift!",
        "shader": "Custom 25-line Godot Spatial Shader",
        "vibe": "Paper Mario / Wes Anderson miniature diorama",
        "pitch": "Literally a <strong>single flat 2-triangle quad per bay</strong> running a real Godot tangent-space parallax shader! As the bus drives past, the white-bordered waving golden Lucky Cat, hanging roast ducks, smiling cardboard boss, and live horse-racing TV shift smoothly behind the glossy glass. <em>Click Left ↔ Right Angle below to see the real 3D shift!</em>",
        "bullets": [
            "<strong>3 texture layers, 1 flat quad:</strong> Front glass decals (<code>推 PUSH</code>, sheen) stay pinned while mid paper cutouts &amp; back HK tile walls slide with view angle.",
            "<strong>Intentional cardboard comedy:</strong> Crisp white die-cut borders around the waving Lucky Cat &amp; grinning boss lean right into Neon Bus's Tilt-Shift Miniature Diorama aesthetic.",
            "<strong>True 3D feel for 26 tris/bay:</strong> Zero interior rooms, zero z-fighting, looks genuinely deep from both sides of the street."
        ],
        "pros": ["99.5% fewer triangles (26/bay)", "Feels genuinely 3D as the bus moves past!", "Perfect match for Tilt-Shift Diorama mode"],
        "watch": ["Needs 3 texture lookups per shop window (still super cheap on M-series / Forward+)", "Keep parallax depth modest (~0.22) so extreme grazing angles stay tidy"],
    },
    {
        "id": "idea7",
        "num": "Idea 07 · Kinetic Exterior Gimmicks",
        "title": "Kinetic Street Gimmicks (\"Forget Inside—Look OUTSIDE!\")",
        "tag": "LED Tickers · Awning Mascots · Tube Man",
        "shader": "UV scroll + vertex wave",
        "vibe": "Loud HK / Osaka neon arcade joy",
        "pitch": "Leave the window flat and dark-reflective, and spend a small exterior prop budget on loud, kinetic Hong Kong street landmarks bolted to the outside: glowing red <strong>LED tickers (走馬燈)</strong>, oversized <strong>3D awning mascots</strong>, a spinning barber pole, and a goofy <strong>pink inflatable tube man</strong>!",
        "bullets": [
            "<strong>LED Ticker Strips (走馬燈):</strong> Bright emissive dot-matrix bands along the canopy lip (<code>巴士司機凍飲免費!!</code>, <code>最後一件(倉仲有500件)</code>).",
            "<strong>Oversized Mascots:</strong> Steaming 3D Silk-Stocking Milk Tea cup perched on Tsui Wan's awning; glowing 3D green cross beacon on Wexsons.",
            "<strong>Wacky Inflatable Tube Man:</strong> Goofy pink air-dancer waving outside Hour25 Mart (in Godot, 3 lines of vertex shader make it flail continuously!)."
        ],
        "pros": ["98.0% fewer triangles than Baseline (111/bay using 8-sided rings=0 cylinders)", "Electric, unmistakable street energy at night", "Great hero landmarks for key intersections"],
        "watch": ["Best used as 1–2 hero accents per block so they don't compete with projecting neon signs"],
    },
    {
        "id": "mix",
        "num": "Recommended · Best-Of Mix",
        "title": "Curated Street Mix (4 Distinct Tricks on One Block!)",
        "tag": "97.9% fewer tris · Maximum HK street rhythm",
        "shader": "Parallax + PBR + Emissive",
        "vibe": "Cohesive, hilarious, unmistakably alive HK street",
        "pitch": "The real secret to a believable Hong Kong street is <strong>variety</strong>—not every shop doing the same trick. Here all 4 bays use zero interior geometry while mixing our strongest ideas side-by-side:",
        "bullets": [
            "<strong>Bay 0 (Antiques):</strong> Peeking <strong>Shop-Cat Shutter</strong> (Idea 04) + stacked wooden crates (Idea 03).",
            "<strong>Bay 1 (Tsui Wan Cafe):</strong> Glowing <strong>Shadow-Puppet Frosted Glass</strong> (Idea 02) + <strong>Giant Milk-Tea Cup &amp; LED Ticker</strong> (Idea 07).",
            "<strong>Bay 2 (Wexsons):</strong> <strong>Paper-Theater Parallax Lucky Cat</strong> (Idea 06) + <strong>Leaning Toilet Paper Tower &amp; Arguing A-Frame</strong> (Idea 03).",
            "<strong>Bay 3 (Hour25 Mart):</strong> <strong>Sticker-Bombed Glass</strong> (Idea 01) + <strong>LED Ticker &amp; Mini Inflatable Tube Man</strong> (Idea 07)."
        ],
        "pros": ["97.9% fewer triangles than Baseline (118/bay avg: Antique 76, Cafe 138, Pharmacy 108, Convenience 150)", "Every shop has its own gag and silhouette", "Reads vibrantly in both Day and Night!"],
        "watch": ["Pick 2–3 core systems from this mix to standardize first so authoring stays fast across blocks"],
    },
]

# Pre-encode all 36 frames as compact data URIs
img_map = {}
for s in SCENES_META:
    sid = s["id"]
    img_map[sid] = {
        "d0": encode_jpg(FRAMES / f"{sid}_d0.jpg"),
        "d1": encode_jpg(FRAMES / f"{sid}_d1.jpg"),
        "n0": encode_jpg(FRAMES / f"{sid}_n0.jpg"),
        "n1": encode_jpg(FRAMES / f"{sid}_n1.jpg"),
    }

# Build scene cards HTML
cards_html = []
for s in SCENES_META:
    sid = s["id"]
    st = stats[sid]
    tpb = st["tris_per_bay"]
    tot = st["total_shop_tris"]
    pct = 0.0 if sid == "baseline" else (1.0 - tpb / base_tris) * 100.0
    savings_badge = (
        f'<span class="badge warn">Baseline · {tpb:,} tris/bay</span>'
        if sid == "baseline"
        else f'<span class="badge good">{tpb:,} tris/bay (−{pct:.1f}%)</span>'
    )
    extra_cls = " hero-mix" if sid == "mix" else (" baseline-card" if sid == "baseline" else "")
    pick_btn = (
        '<button class="pick-btn" onclick="loadIntoCompare(\'' + sid + '\')">⚖ Compare vs Baseline</button>'
        if sid == "baseline"
        else f'<div class="card-actions"><button class="mini-btn" onclick="loadIntoCompare(\'{sid}\')">⚖ Wipe Compare</button><button class="pick-btn" onclick="togglePick(\'{sid}\')">☆ Pick Idea</button></div>'
    )
    bullets_li = "".join(f"<li>{b}</li>" for b in s["bullets"])
    pros_li = "".join(f"<li>{p}</li>" for p in s["pros"])
    watch_li = "".join(f"<li>{w}</li>" for w in s["watch"])

    cards_html.append(f"""
    <article class="idea-card{extra_cls}" data-sid="{sid}" data-title="{s['title']}">
      <div class="idea-head">
        <div>
          <span class="idea-num">{s['num']}</span>
          <h3>{s['title']}</h3>
          <div class="badges">
            {savings_badge}
            <span class="badge">{tot:,} tris total (4 bays)</span>
            <span class="badge pink">{s['tag']}</span>
          </div>
        </div>
        {pick_btn}
      </div>
      <div class="idea-body">
        <div class="render-col">
          <div class="render-frame" onclick="openLightbox('{sid}')">
            <img id="img-{sid}" data-sid="{sid}" alt="{s['title']}">
            <div class="render-pill" id="pill-{sid}">NIGHT · LEFT BUS APPROACH · CLICK TO ZOOM</div>
          </div>
          <div class="card-bar">
            <div class="btn-group">
              <button class="mini-btn card-time on" data-sid="{sid}" data-t="n" onclick="setCardState('{sid}','n',null)">☾ Night</button>
              <button class="mini-btn card-time" data-sid="{sid}" data-t="d" onclick="setCardState('{sid}','d',null)">☀ Day</button>
            </div>
            <div class="btn-group">
              <button class="mini-btn card-ang on" data-sid="{sid}" data-a="0" onclick="setCardState('{sid}',null,'0')">← Left Approach</button>
              <button class="mini-btn card-ang" data-sid="{sid}" data-a="1" onclick="setCardState('{sid}',null,'1')">→ Right Approach</button>
            </div>
            <span class="hint">Click image for full-res lightbox</span>
          </div>
        </div>
        <div class="info-col">
          <p>{s['pitch']}</p>
          <div class="gag-list">
            <b>What's Baked in This 3D Scene:</b>
            <ul>{bullets_li}</ul>
          </div>
          <div class="pros-cons">
            <div class="pc-box">
              <h4>Why It Works</h4>
              <ul>{pros_li}</ul>
            </div>
            <div class="pc-box watch">
              <h4>Watch Out</h4>
              <ul>{watch_li}</ul>
            </div>
          </div>
        </div>
      </div>
    </article>
    """)

# Build cost matrix table rows
table_rows = []
for s in SCENES_META:
    sid = s["id"]
    st = stats[sid]
    tpb = st["tris_per_bay"]
    pct_str = "Reference (0%)" if sid == "baseline" else f'<strong style="color:var(--mint)">−{(1.0 - tpb / base_tris) * 100:.1f}%</strong>'
    table_rows.append(f"""
      <tr>
        <td><strong>{s['title']}</strong></td>
        <td><code>{tpb:,}</code></td>
        <td><code>{st['total_shop_tris']:,}</code></td>
        <td>{pct_str}</td>
        <td>{s['shader']}</td>
        <td>{s['vibe']}</td>
      </tr>
    """)

compare_opts = "".join(
    f'<button class="mini-btn{" on" if s["id"] == "mix" else ""}" data-cmp="{s["id"]}" onclick="setCompareRight(\'{s["id"]}\', this)">{s["num"].split(" · ")[0]}</button>'
    for s in SCENES_META if s["id"] != "baseline"
)

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>3D Rendered Comical Shopfronts • Neon Bus HK</title>
<style>
  :root {{
    --bg: #0c121d;
    --bg-elev: #141e2e;
    --bg-card: #172335;
    --border: #2a3a52;
    --text: #f3efe4;
    --muted: #b5c3d6;
    --coral: #ff7363;
    --mint: #7fe3d5;
    --gold: #ffcb70;
    --pink: #ff69b4;
  }}
  body.day {{
    --bg: #eee9de;
    --bg-elev: #e3dccd;
    --bg-card: #faf7f0;
    --border: #cdc3b0;
    --text: #1b2230;
    --muted: #4f5b6d;
    --coral: #c83a2b;
    --mint: #0b6d62;
    --gold: #9c6200;
    --pink: #a82065;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font: 15px/1.55 -apple-system, BlinkMacSystemFont, "PingFang HK", "Noto Sans CJK TC", Arial, sans-serif;
    transition: background .2s ease, color .2s ease;
  }}
  .wrap {{ max-width: 1440px; margin: 0 auto; padding: 0 3.5vw 100px; }}
  code {{
    font: 600 12.5px/1 ui-monospace, SFMono-Regular, Menlo, monospace;
    background: color-mix(in srgb, var(--mint) 14%, transparent);
    color: var(--mint); padding: 2px 6px; border-radius: 5px;
  }}

  /* Sticky Nav */
  nav {{
    position: sticky; top: 0; z-index: 40;
    background: color-mix(in srgb, var(--bg) 90%, transparent);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
  }}
  .nav-inner {{
    max-width: 1440px; margin: 0 auto; padding: 12px 3.5vw;
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  }}
  .brand {{ font-weight: 800; letter-spacing: .04em; margin-right: auto; font-size: 14px; }}
  .brand span {{ color: var(--coral); }}
  nav a {{ color: var(--muted); text-decoration: none; font-size: 13px; font-weight: 600; }}
  nav a:hover {{ color: var(--mint); }}
  .pill-btn {{
    font: 700 12.5px/1 inherit; padding: 8px 14px; border-radius: 999px;
    border: 1px solid var(--border); background: var(--bg-card); color: var(--text); cursor: pointer;
  }}
  .pill-btn:hover {{ border-color: var(--mint); }}
  .pill-btn.active {{ background: var(--mint); color: #091a22; border-color: transparent; }}

  header {{
    padding: 40px 0 28px;
    display: grid; grid-template-columns: 1.25fr 1fr; gap: 32px; align-items: end;
    border-bottom: 1px solid var(--border);
  }}
  .eyebrow {{
    font: 700 11.5px/1.4 ui-monospace, monospace; letter-spacing: .1em;
    text-transform: uppercase; color: var(--mint);
  }}
  h1 {{
    margin: 10px 0 14px; font-size: clamp(34px, 4.4vw, 62px);
    line-height: 1.03; letter-spacing: -.04em;
  }}
  h1 span {{ color: var(--coral); }}
  h2 {{ margin: 8px 0 12px; font-size: clamp(23px, 2.5vw, 34px); letter-spacing: -.025em; }}
  h3 {{ margin: 0 0 8px; font-size: 19.5px; line-height: 1.25; }}
  p {{ margin: 0 0 12px; color: var(--muted); }}
  strong {{ color: var(--text); }}

  .hero-stats {{
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px;
  }}
  .stat-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 12px; }}
  .stat {{ background: var(--bg-elev); border: 1px solid var(--border); border-radius: 10px; padding: 11px; }}
  .stat b {{ display: block; font-size: 21px; color: var(--gold); }}
  .stat span {{ font-size: 11.5px; color: var(--muted); }}

  section {{ margin-top: 48px; }}

  /* Interactive A/B Wipe Comparator */
  .compare-box {{
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 16px;
    padding: 18px 20px;
  }}
  .compare-bar {{
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px;
  }}
  .wipe-stage {{
    position: relative; width: 100%; aspect-ratio: 1280 / 820; max-height: 640px;
    margin: 0 auto; border-radius: 12px; overflow: hidden;
    border: 1px solid var(--border); background: #090d14; user-select: none; cursor: ew-resize;
  }}
  .wipe-stage img {{
    position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block;
    pointer-events: none;
  }}
  .wipe-top {{ clip-path: inset(0 50% 0 0); }}
  .wipe-line {{
    position: absolute; top: 0; bottom: 0; left: 50%; width: 3px;
    background: var(--gold); box-shadow: 0 0 14px rgba(0,0,0,.9); pointer-events: none;
  }}
  .wipe-knob {{
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: 40px; height: 40px; border-radius: 50%;
    background: var(--gold); color: #1a1200; font-weight: 900; font-size: 14px;
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 4px 14px rgba(0,0,0,.55); pointer-events: none;
  }}
  .wipe-tag {{
    position: absolute; top: 14px; padding: 6px 12px; border-radius: 999px;
    font: 700 11.5px/1 ui-monospace, monospace; background: rgba(11,17,28,.86);
    color: #fff; border: 1px solid rgba(255,255,255,.22); pointer-events: none;
  }}
  .wipe-tag.left {{ left: 14px; color: var(--gold); }}
  .wipe-tag.right {{ right: 14px; color: var(--mint); }}

  /* Cards */
  .idea-card {{
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 16px;
    overflow: hidden; margin-bottom: 26px; transition: border-color .2s, box-shadow .2s;
  }}
  .idea-card.picked {{ border-color: var(--gold); box-shadow: 0 0 0 1px var(--gold); }}
  .idea-card.hero-mix {{ border-color: var(--mint); box-shadow: 0 0 0 1px color-mix(in srgb, var(--mint) 45%, transparent); }}
  .idea-head {{
    padding: 18px 22px 14px; border-bottom: 1px solid var(--border);
    display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; flex-wrap: wrap;
  }}
  .idea-num {{
    display: inline-block; font: 700 11px/1 ui-monospace, monospace;
    padding: 5px 9px; border-radius: 6px;
    background: color-mix(in srgb, var(--coral) 18%, transparent);
    color: var(--coral); margin-bottom: 7px; letter-spacing: .08em; text-transform: uppercase;
  }}
  .hero-mix .idea-num {{ background: color-mix(in srgb, var(--mint) 20%, transparent); color: var(--mint); }}
  .badges {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }}
  .badge {{
    font: 600 11.5px/1 ui-monospace, monospace; padding: 5px 9px; border-radius: 999px;
    background: var(--bg-elev); border: 1px solid var(--border); color: var(--muted);
  }}
  .badge.good {{ color: var(--mint); border-color: color-mix(in srgb, var(--mint) 45%, var(--border)); }}
  .badge.warn {{ color: var(--gold); }}
  .badge.pink {{ color: var(--pink); }}
  .card-actions {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .pick-btn {{
    font: 700 13px/1 inherit; padding: 9px 15px; border-radius: 999px;
    border: 1px solid var(--border); background: var(--bg-elev); color: var(--text); cursor: pointer;
  }}
  .pick-btn.on {{ background: var(--gold); color: #1a1200; border-color: transparent; }}

  .idea-body {{ display: grid; grid-template-columns: 1.42fr 1fr; }}
  .render-col {{
    padding: 16px; background: var(--bg-elev); border-right: 1px solid var(--border);
    display: flex; flex-direction: column; gap: 10px;
  }}
  .render-frame {{
    position: relative; width: 100%; aspect-ratio: 1280 / 820; border-radius: 10px;
    overflow: hidden; background: #090d14; cursor: zoom-in; border: 1px solid var(--border);
  }}
  .render-frame img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .render-pill {{
    position: absolute; left: 10px; bottom: 10px; padding: 5px 10px; border-radius: 999px;
    font: 700 10.5px/1 ui-monospace, monospace; letter-spacing: .05em;
    background: rgba(11,17,28,.82); color: var(--mint); border: 1px solid rgba(255,255,255,.15);
  }}
  .card-bar {{
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }}
  .btn-group {{ display: flex; gap: 5px; }}
  .mini-btn {{
    font: 600 12px/1 inherit; padding: 6px 11px; border-radius: 999px;
    border: 1px solid var(--border); background: var(--bg-card); color: var(--text); cursor: pointer;
  }}
  .mini-btn.on {{ background: var(--coral); color: #fff; border-color: transparent; }}
  .hint {{ margin-left: auto; font-size: 11.5px; color: var(--muted); }}

  .info-col {{ padding: 18px 22px; display: flex; flex-direction: column; gap: 12px; }}
  .gag-list {{
    background: color-mix(in srgb, var(--coral) 7%, var(--bg-elev));
    border: 1px dashed color-mix(in srgb, var(--coral) 45%, var(--border));
    border-radius: 10px; padding: 11px 14px; font-size: 13.5px;
  }}
  .gag-list b {{ color: var(--gold); }}
  .gag-list ul {{ margin: 6px 0 0; padding-left: 17px; color: var(--text); }}
  .gag-list li {{ margin: 5px 0; }}
  .pros-cons {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
  .pc-box {{
    background: var(--bg-elev); border: 1px solid var(--border); border-radius: 10px; padding: 11px 13px; font-size: 13px;
  }}
  .pc-box h4 {{
    margin: 0 0 5px; font: 700 11px/1.3 ui-monospace, monospace; text-transform: uppercase;
    letter-spacing: .07em; color: var(--mint);
  }}
  .pc-box.watch h4 {{ color: var(--gold); }}
  .pc-box ul {{ margin: 0; padding-left: 15px; color: var(--muted); }}
  .pc-box li {{ margin: 4px 0; }}

  /* Matrix & Shortlist */
  .table-wrap {{ overflow-x: auto; border: 1px solid var(--border); border-radius: 14px; background: var(--bg-card); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ padding: 12px 15px; text-align: left; border-bottom: 1px solid var(--border); }}
  th {{ font: 700 11px/1.3 ui-monospace, monospace; text-transform: uppercase; letter-spacing: .07em; color: var(--mint); background: var(--bg-elev); }}
  tr:last-child td {{ border-bottom: none; }}
  .summary-drawer {{
    margin-top: 24px; background: var(--bg-elev); border: 1px solid var(--gold);
    border-radius: 14px; padding: 16px 20px; display: flex; align-items: center;
    justify-content: space-between; gap: 16px; flex-wrap: wrap;
  }}
  .summary-text {{ font-family: ui-monospace, monospace; font-size: 13px; color: var(--text); }}

  /* Lightbox Dialog */
  dialog {{
    padding: 14px; background: #0c121d; color: #f3efe4; border: 1px solid #384a66;
    border-radius: 14px; max-width: 96vw; max-height: 94vh;
  }}
  dialog::backdrop {{ background: rgba(4, 7, 13, 0.88); backdrop-filter: blur(4px); }}
  .dlg-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }}
  .dlg-head b {{ margin-right: auto; font-size: 15px; }}
  dialog img {{ max-width: 92vw; max-height: 80vh; display: block; border-radius: 8px; }}

  @media (max-width: 1000px) {{
    header, .idea-body {{ grid-template-columns: 1fr; }}
    .render-col {{ border-right: none; border-bottom: 1px solid var(--border); }}
    .pros-cons {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>

<nav>
  <div class="nav-inner">
    <div class="brand">NEON BUS &nbsp;/&nbsp; <span>3D SHOPFRONT RENDER STUDY</span></div>
    <a href="#compare">Wipe Compare</a>
    <a href="#gallery">All 3D Renders</a>
    <a href="#matrix">Measured Tris</a>
    <button class="pill-btn active" id="globalTimeBtn" onclick="toggleGlobalTime()">☾ Showing: Night (Switch to Day)</button>
    <button class="pill-btn" id="globalAngBtn" onclick="toggleGlobalAng()">↔ Angle: Left Approach</button>
  </div>
</nav>

<div class="wrap">
  <header>
    <div>
      <div class="eyebrow">Godot 4.6 Forward+ · Real 3D Street Renders (Day + Night · 2 Angles)</div>
      <h1>7 comical shopfronts,<br><span>baked in 3D.</span></h1>
      <p>Every idea from our brainstorm is now built and rendered directly inside the real Hong Kong tong lau street scene (same road, neon signs, upper apartments, MSAA 4x, SSAO, and Day/Night lighting as <code>street_review</code>)—with <strong>0 carved interior rooms</strong>.</p>
      <p>Use the top bar to flip all 9 scenes simultaneously between <strong>Day / Night</strong> and <strong>Left / Right Bus Approach</strong> (especially cool on <strong>Idea 06 Parallax</strong>!), or drag the A/B wipe slider below against the current 5,684-tri/bay baseline.</p>
    </div>
    <div class="hero-stats">
      <div class="eyebrow">Measured Directly From Godot ArrayMesh</div>
      <h3 style="margin-top:6px">Up to 99.8% Fewer Triangles</h3>
      <p style="font-size:13.5px;margin-bottom:0">Replacing the 3D interior rooms (shelves, jars, counters, tables) with comical 2D/shader/exterior gags drops 4 shop bays from <strong>22,736 tris</strong> down to <strong>56–348 tris</strong>.</p>
      <div class="stat-row">
        <div class="stat"><b>5,684</b><span>Baseline tris/bay</span></div>
        <div class="stat"><b>14–26</b><span>Flat / Parallax tris</span></div>
        <div class="stat"><b>−99.5%</b><span>Geometry saved</span></div>
      </div>
    </div>
  </header>

  <section id="compare">
    <div class="eyebrow">Apples-to-Apples Interactive Comparison</div>
    <h2>Drag to Wipe: Current 3D Interiors vs Zero-Interior Ideas</h2>
    <div class="compare-box">
      <div class="compare-bar">
        <span style="font-size:12.5px;font-weight:700;color:var(--muted)">Compare Baseline against:</span>
        {compare_opts}
      </div>
      <div class="wipe-stage" id="wipeStage">
        <img id="wipeRight" alt="Candidate">
        <img id="wipeLeft" class="wipe-top" alt="Baseline">
        <div class="wipe-line" id="wipeLine"></div>
        <div class="wipe-knob" id="wipeKnob">↔</div>
        <div class="wipe-tag left" id="wipeTagL">BASELINE · 5,684 tris/bay</div>
        <div class="wipe-tag right" id="wipeTagR">BEST-OF MIX · 118 tris/bay (−97.9%)</div>
      </div>
    </div>
  </section>

  <section id="gallery">
    <div class="eyebrow">Full 3D Scene Gallery · Click Any Image to Inspect Full-Screen</div>
    <h2>Baseline, All 7 Ideas &amp; Best-Of Street Mix</h2>
    {"".join(cards_html)}
  </section>

  <section id="matrix">
    <div class="eyebrow">Exact Godot Geometry Measurements</div>
    <h2>Measured Cost &amp; Trade-Off Matrix</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Scene</th>
            <th>Tris / Bay</th>
            <th>Total (4 Bays)</th>
            <th>vs Baseline</th>
            <th>Godot Shader</th>
            <th>Comical Direction</th>
          </tr>
        </thead>
        <tbody>
          {"".join(table_rows)}
        </tbody>
      </table>
    </div>

    <div class="summary-drawer">
      <div>
        <div class="eyebrow">Your Shortlist</div>
        <div class="summary-text" id="pickSummary">Click "☆ Pick Idea" on any cards above to build your shortlist.</div>
      </div>
      <button class="pill-btn active" onclick="copyPicks()">Copy Selection Summary</button>
    </div>
  </section>
</div>

<dialog id="lightbox">
  <div class="dlg-head">
    <b id="dlgTitle"></b>
    <button class="mini-btn" id="dlgTimeBtn" onclick="toggleDlgTime()">☾ Night / ☀ Day</button>
    <button class="mini-btn" id="dlgAngBtn" onclick="toggleDlgAng()">↔ Flip Angle</button>
    <button class="mini-btn" onclick="document.getElementById('lightbox').close()">✕ Close</button>
  </div>
  <img id="dlgImg" alt="Zoomed 3D render">
</dialog>

<script>
  const IMGS = {json.dumps(img_map)};
  const STATS = {json.dumps(stats)};

  let globalTime = 'n'; // 'n' or 'd'
  let globalAng = '0';  // '0' (left) or '1' (right)
  let compareRight = 'mix';
  const cardState = {{}};
  Object.keys(IMGS).forEach(sid => cardState[sid] = {{ t: 'n', a: '0' }});

  function renderCard(sid) {{
    const st = cardState[sid];
    const key = st.t + st.a;
    document.getElementById('img-' + sid).src = IMGS[sid][key];
    document.getElementById('pill-' + sid).textContent =
      (st.t === 'n' ? 'NIGHT' : 'DAY') + ' · ' +
      (st.a === '0' ? 'LEFT BUS APPROACH' : 'RIGHT BUS APPROACH') + ' · CLICK TO ZOOM';
    document.querySelectorAll(`.card-time[data-sid="${{sid}}"]`).forEach(b => b.classList.toggle('on', b.dataset.t === st.t));
    document.querySelectorAll(`.card-ang[data-sid="${{sid}}"]`).forEach(b => b.classList.toggle('on', b.dataset.a === st.a));
  }}

  function setCardState(sid, t, a) {{
    if (t !== null) cardState[sid].t = t;
    if (a !== null) cardState[sid].a = a;
    renderCard(sid);
  }}

  function renderCompare() {{
    const key = globalTime + globalAng;
    document.getElementById('wipeLeft').src = IMGS['baseline'][key];
    document.getElementById('wipeRight').src = IMGS[compareRight][key];
    const st = STATS[compareRight];
    const pct = ((1 - st.tris_per_bay / STATS.baseline.tris_per_bay) * 100).toFixed(1);
    document.getElementById('wipeTagL').textContent = `BASELINE · ${{STATS.baseline.tris_per_bay.toLocaleString()}} tris/bay`;
    document.getElementById('wipeTagR').textContent = `${{st.title.toUpperCase()}} · ${{st.tris_per_bay.toLocaleString()}} tris/bay (−${{pct}}%)`;
  }}

  function setCompareRight(sid, btn) {{
    compareRight = sid;
    document.querySelectorAll('[data-cmp]').forEach(b => b.classList.toggle('on', b.dataset.cmp === sid));
    renderCompare();
  }}

  function loadIntoCompare(sid) {{
    if (sid !== 'baseline') setCompareRight(sid);
    document.getElementById('compare').scrollIntoView({{ behavior: 'smooth' }});
  }}

  function toggleGlobalTime() {{
    globalTime = globalTime === 'n' ? 'd' : 'n';
    document.body.classList.toggle('day', globalTime === 'd');
    document.getElementById('globalTimeBtn').textContent =
      globalTime === 'n' ? '☾ Showing: Night (Switch to Day)' : '☀ Showing: Day (Switch to Night)';
    Object.keys(IMGS).forEach(sid => {{ cardState[sid].t = globalTime; renderCard(sid); }});
    renderCompare();
  }}

  function toggleGlobalAng() {{
    globalAng = globalAng === '0' ? '1' : '0';
    document.getElementById('globalAngBtn').textContent =
      globalAng === '0' ? '↔ Angle: Left Approach' : '↔ Angle: Right Approach';
    Object.keys(IMGS).forEach(sid => {{ cardState[sid].a = globalAng; renderCard(sid); }});
    renderCompare();
  }}

  // Wipe slider interaction
  const wipeStage = document.getElementById('wipeStage');
  let wiping = false;
  function updateWipe(clientX) {{
    const r = wipeStage.getBoundingClientRect();
    const p = Math.max(2, Math.min(98, ((clientX - r.left) / r.width) * 100));
    document.getElementById('wipeLeft').style.clipPath = `inset(0 ${{100 - p}}% 0 0)`;
    document.getElementById('wipeLine').style.left = p + '%';
    document.getElementById('wipeKnob').style.left = p + '%';
  }}
  wipeStage.addEventListener('pointerdown', e => {{ wiping = true; wipeStage.setPointerCapture(e.pointerId); updateWipe(e.clientX); }});
  wipeStage.addEventListener('pointermove', e => {{ if (wiping) updateWipe(e.clientX); }});
  wipeStage.addEventListener('pointerup', () => {{ wiping = false; }});

  // Lightbox
  let dlgSid = 'mix';
  function renderDlg() {{
    const st = cardState[dlgSid];
    document.getElementById('dlgImg').src = IMGS[dlgSid][st.t + st.a];
    document.getElementById('dlgTitle').textContent =
      STATS[dlgSid].title + ' — ' + (st.t === 'n' ? 'Night' : 'Day') + ' · ' + (st.a === '0' ? 'Left Approach' : 'Right Approach');
  }}
  function openLightbox(sid) {{
    dlgSid = sid;
    renderDlg();
    document.getElementById('lightbox').showModal();
  }}
  function toggleDlgTime() {{
    cardState[dlgSid].t = cardState[dlgSid].t === 'n' ? 'd' : 'n';
    renderCard(dlgSid);
    renderDlg();
  }}
  function toggleDlgAng() {{
    cardState[dlgSid].a = cardState[dlgSid].a === '0' ? '1' : '0';
    renderCard(dlgSid);
    renderDlg();
  }}

  // Shortlist picks
  const picked = new Set();
  function togglePick(sid) {{
    const card = document.querySelector(`.idea-card[data-sid="${{sid}}"]`);
    const btn = card.querySelector('.pick-btn');
    if (picked.has(sid)) {{
      picked.delete(sid);
      card.classList.remove('picked');
      btn.classList.remove('on');
      btn.textContent = '☆ Pick Idea';
    }} else {{
      picked.add(sid);
      card.classList.add('picked');
      btn.classList.add('on');
      btn.textContent = '★ Picked!';
    }}
    const el = document.getElementById('pickSummary');
    if (!picked.size) {{
      el.textContent = 'Click "☆ Pick Idea" on any cards above to build your shortlist.';
    }} else {{
      el.textContent = 'Shortlisted: ' + [...picked].map(id => STATS[id].title).join('  +  ');
    }}
  }}
  function copyPicks() {{
    const txt = document.getElementById('pickSummary').textContent;
    if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => alert('Copied!\\n\\n' + txt));
    else alert(txt);
  }}

  // Init all images
  Object.keys(IMGS).forEach(renderCard);
  renderCompare();
</script>
</body>
</html>
"""

OUT_HTML.write_text(html, encoding="utf-8")
print(f"Wrote {OUT_HTML} ({OUT_HTML.stat().st_size / 1024 / 1024:.2f} MB)")
