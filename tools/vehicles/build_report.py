"""Build self-contained HTML report: docs/VEHICLE_DESIGN_REVIEW.html.

Combines:
  - As-Is review of existing assets/models/minibus.glb & assets/city/roads/traffic.glb
  - Dated, freely licensed Hong Kong reference photo survey (docs/research/vehicles/)
  - Trademark & copyright safety clearance matrix (synced with docs/BRAND_ALTERNATIVES.md)
  - Full fleet scale lineup (Day 3/4 + Ortho Side Elevation with 1.68m Ball-and-Cone person)
  - All 12 original Blender 3D mocks (3 each for Minibus, MeowBus, BoroughBus, Urban Taxi)
    with Day Front / Day Rear / Night Glow studio renders AND interactive WebGL 2 3D turntables!
  - Grounded guide on Google Antigravity's Gemini Orchestrator and how it helps this pipeline.
"""
import base64
import io
import json
import os
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CAP = ROOT / "captures/vehicle_design"
RENDERS = CAP / "renders"
REFS = ROOT / "docs/research/vehicles"
OUT_HTML = ROOT / "docs/VEHICLE_DESIGN_REVIEW.html"


def img_uri(path: Path, max_w: int = 960, quality: int = 86) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        h = int(round(im.height * max_w / im.width))
        im = im.resize((max_w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    stats = json.loads((CAP / "stats.json").read_text())
    webgl = json.loads((CAP / "meshes_webgl.json").read_text())
    sources = {r["id"]: r for r in json.loads((REFS / "sources.json").read_text())}

    def cite(ref_id):
        r = sources[ref_id]
        dt = r["date"][:10] if r["date"] else "undated"
        return f'<a href="{r["page"]}" target="_blank" rel="noopener">{dt}</a> · {r["by"]} · {r["licence"]}'

    # Encode all renders
    as_is_imgs = {
        k: img_uri(RENDERS / f"{k}_front.png", 860, 86)
        for k in ("current_minibus", "current_deck", "current_taxi")
    }
    fleet_lineup = img_uri(RENDERS / "fleet_lineup.png", 1400, 88)
    fleet_side = img_uri(RENDERS / "fleet_side.png", 1480, 88)

    mock_imgs = {}
    for vid in ("m1", "m2", "m3", "k1", "k2", "k3", "b1", "b2", "b3", "t1", "t2", "t3"):
        mock_imgs[vid] = {
            "front": img_uri(RENDERS / f"{vid}_front.png", 880, 86),
            "rear": img_uri(RENDERS / f"{vid}_rear.png", 880, 86),
            "night": img_uri(RENDERS / f"{vid}_night.png", 880, 86),
        }

    # Optional Before vs. After Line-Cleanup gallery (enabled when BEFORE_DIR is supplied)
    before_dir_env = os.environ.get("BEFORE_DIR", "").strip()
    before_after_html = ""
    if before_dir_env and Path(before_dir_env).is_dir():
        bdir = Path(before_dir_env)
        ba_specs = [
            (
                "Minibus M1 · Conformal Waist, Tumblehome Door & Cantrail",
                "17_M1_Authentic_Slimline_Classic_Red_Roof_front_3_4_day_render.jpeg",
                RENDERS / "m1_front.png",
                "Eliminated protruding front waist-band wings, matched the upper bi-fold door to the exact cabin tumblehome slope, replaced the floating dark-red cantrail box with seamless transparent lettering, refined the kerb-view window, and cleared the fare card from the wipers.",
            ),
            (
                "MeowBus K1 · Grid-Aligned Bays, Flush Visor & Pinstripes",
                "27_K1_Vermilion_City-Pulse_Red_Tri-Axle_12_m_rear_3_4_day_rende.jpeg",
                RENDERS / "k1_rear.png",
                "Tucked the front visor strictly below the roof brow, aligned front/mid door tops dead-level with lower-deck windows (2.20 m), stopped the offside silver pinstripes cleanly ahead of the transparent MeowBus emblem, and aligned rear tail clusters with engine louvers.",
            ),
            (
                "BoroughBus B3 · Conformal Cab Wrap & Mullion-Snapped Split",
                "41_B3_Harbour_Breeze_EV_Cyan-Yellow_Geometric_12_m_front_3_4_da.jpeg",
                RENDERS / "b3_front.png",
                "Replaced oversized boxy cab wraps with a conformal HullProfile loft (eliminating the protruding yellow front corner wings), snapped the yellow/cyan split cleanly to a window mullion, sealed the upper crown to the roof cap, and separated the skylight from the A/C pod.",
            ),
            (
                "BoroughBus B2 · Clean Beltline Clearance & Front Contrast",
                "38_B2_Peak_Runner_Compact_Twin-Axle_10_8_m_Ad_Banner_front_3_4_.jpeg",
                RENDERS / "b2_front.png",
                "Dropped the navy lower deck and coral waist ribbon cleanly below z = 2.31 m so the coral stripe no longer slices across the BoroughBus emblem, 12A side LED, or Hour25 Mart ad banner; switched the front nose emblem to high-contrast gold ink.",
            ),
            (
                "Urban Taxi T2 · Unified Silver Greenhouse & Tucked Tail Lamps",
                "48_T2_Tall-Wagon_Hybrid_MPV_2018_2026_Street_Standard_rear_3_4_.jpeg",
                RENDERS / "t2_rear.png",
                "Replaced glued-on pillar rods and overhanging roof cap with a single continuous metallic silver greenhouse + exact coplanar window insets (zero floating D-pillars), tucked rear tail lamps strictly below the red beltline, and switched '的士 TAXI' to transparent silk-screened lettering.",
            ),
            (
                "Urban Taxi T3 · Seamless C-Pillar & Unclipped FOR HIRE Flag",
                "50_T3_Stylized_Tilt-Shift_Sedan_Ball-and-Cone_Cohesive_front_3_.jpeg",
                RENDERS / "t3_front.png",
                "Unified the silver greenhouse so C-pillars never poke past the roof crown, aligned front grille/headlamps/indicators to one horizontal datum, matched bumper width to the tapered nose, and mapped the FOR HIRE flag parallel to the exact windscreen normal.",
            ),
        ]
        ba_cards = []
        for title, bfile, apath, note in ba_specs:
            bp = bdir / bfile
            if bp.is_file() and apath.is_file():
                ba_cards.append(
                    f'<article class="ba-card"><h4>{title}</h4>'
                    f'<div class="ba-pair">'
                    f'<figure><span class="ba-tag before">Before (v1)</span><img src="{img_uri(bp, 760, 84)}" alt="Before: {title}"></figure>'
                    f'<figure><span class="ba-tag after">After (v2 Aligned)</span><img src="{img_uri(apath, 760, 86)}" alt="After: {title}"></figure>'
                    f'</div><p class="ba-note">{note}</p></article>'
                )
        if ba_cards:
            before_after_html = (
                '<h2 id="cleanup">0. Line-Alignment Cleanup Pass (Before vs. After)</h2>'
                '<p>This iteration rebuilt all 12 vehicles around shared geometric datums (<code>HullProfile</code> conformal wraps, unified sculpted greenhouse shells, grid-snapped window bays &amp; door heights, and transparent RGBA decals) to eliminate overhanging corners, crooked pillar rods, stripe collisions, and sticker patches.</p>'
                '<div class="ba-grid">' + "".join(ba_cards) + '</div>'
            )

    # Reference photo cards grouped cleanly by vehicle
    ref_cards = [
        ("minibus_red_2026", "Red Minibus (RMB) — Dec 2026", "Modern 19-seat/16-seat proportions, projecting roof destination pod, white cantrail statutory text, bi-fold nearside door, compact wheel size."),
        ("minibus_red_classic", "Classic Unwrapped Red Minibus — 2005", "Pure custard-cream lower body + red roof without full ad wrap; clear view of nearside dropped kerb-view quarter window & sliding panes."),
        ("minibus_green_2026", "Hong Kong Island Green Minibus (GMB 33M) — May 2026", "Emerald-green roof + cream upper body, LED roof box, front route/fare card in windscreen, narrow 2.08 m street footprint."),
        ("kmb_red_night", "KMB Red Double-Decker at Night (Causeway Bay) — 2018", "Tri-axle HK Island cross-harbour presence, bright warm interior cabin lighting at night, upper/lower continuous window bands."),
        ("kmb_gold", "KMB Champagne Gold (Enviro500 MMC) — 2022", "Metallic champagne gold body, continuous dark glazing, glowing amber bilingual LED route matrix, between-deck rectangular side ad frame."),
        ("kmb_ev_2023", "KMB Electric Double-Deckers (BYD B12D & E500EV) — 2023", "Contemporary electric lime-green fleet direction, full-height glossy black front visor, flush aero roof battery cowling."),
        ("citybus_starferry", "Citybus Classic Yellow (Central Star Ferry) — 2017", "Iconic HK Island sunny chrome-yellow body, dual nearside doors, continuous upper glazing. Note: red headlamp 'smile' & C-arrow are excluded IP."),
        ("citybus_rear_2024", "Citybus Unified Post-Merger Fleet (Route 101) — May 2024", "Modern yellow/blue/red colour-blocking and rear engine louvers + yellow rear HK plate. Note: diagonal red slash is excluded as Citybus trade dress."),
        ("citybus_evening", "Citybus on Des Voeux Road Central (Evening) — 2010", "Direct corridor context inside our game map: vertical presence next to Sheung Wan/Central podiums and tramway streetscape."),
        ("taxi_sedan_2020", "HK Urban Red Taxi (Classic 3-Box Sedan) — 2020", "Statutory crimson body + metallic silver roof & A/B/C pillars, black wraparound bumpers, green semicircular '4 SEATS' badge, white '的士 TAXI' door text, red FOR HIRE flag."),
        ("taxi_hybrid_2026", "HK Urban Red Taxi (Tall-Wagon Hybrid) — Dec 2026", "Dominant modern Central/Wan Chai silhouette: tall flat-roof MPV, matte charcoal front bumper, silver upper wrap, forward fender-mounted mirrors, rear sliding door."),
        ("taxi_overhead_2026", "HK Urban Red Taxi (Elevated Chase Angle) — Jun 2026", "Exact gameplay chase-camera sightline: full silver roof crown, illuminated TAXI roof lantern, yellow rear licence plate, rear green seats plate, boot whip antenna."),
    ]
    ref_html = "".join(
        f'<figure class="ref-card"><img src="{img_uri(REFS / f"{rid}.jpg", 560, 82)}" alt="{title}">'
        f'<figcaption><b>{title}</b><p>{note}</p><small>Reference only (real marks stay out of game) · {cite(rid)}</small></figcaption></figure>'
        for rid, title, note in ref_cards
    )

    # All 12 mock catalog specs
    categories = [
        {
            "id": "minibus",
            "title": "5.1 Hong Kong Minibus (公共小巴 · 卡波客車 Kapozen 19)",
            "lead": "The player's hero vehicle and rival fleet. Our audit showed the current <code>minibus.glb</code> is 16% too wide (2.42 m vs real 2.08 m) with oversized 1.08 m tires and wrong amber front plates. All three mocks below fix the proportions, add the nearside dropped kerb-view window and proper white-front / yellow-rear HK plates, and use the vetted fictional maker <b>卡波客車 Kapozen 19</b> (zero Toyota badges or Coaster grille copy).",
            "items": [
                {
                    "id": "m1", "badge": "Recommended — Free Roam PBR",
                    "name": "M1 · Authentic Slimline Classic (Red Roof)",
                    "tagline": "True-to-survey 6.92 × 2.08 m Hong Kong 19-seat proportion for realistic Central & Sheung Wan lanes.",
                    "for": "Slides cleanly down narrow Queen's Road / Hollywood Road lanes without scraping kerbs; unmistakable cream-and-red HK silhouette, dropped kerb-view window, dark green illuminated roof box, and realistic 0.73 m tires.",
                    "against": "Slightly less cartoonishly chunky from very high diorama camera angles compared to M2.",
                    "use": "Best default player & AI minibus for the active Free Roam PBR + Tilt-Shift experience.",
                },
                {
                    "id": "m2", "badge": "Recommended — Stylized / Arcade Option",
                    "name": "M2 · Tilt-Shift Hero Retro (Chunky Classic)",
                    "tagline": "Slightly compressed 6.24 × 2.24 m playful silhouette tuned to harmonize with the Ball-and-Cone passengers.",
                    "for": "Super readable under Tilt-Shift miniature optics; charming chrome bumper with overriders, twin retro rounded headlamps (zero Toyota resemblance), bright white-backed destination plaque, and bold shoulder bevels.",
                    "against": "Slightly wider than real HK minibuses (2.24 m vs 2.08 m), though still noticeably trimmer than current 2.42 m.",
                    "use": "Ideal if you want the player's minibus to lean slightly more stylized and toy-diorama to match Ball-and-Cone #11.",
                },
                {
                    "id": "m3", "badge": "Recommended — Jade Express / GMB Variant",
                    "name": "M3 · Next-Gen E-Minibus / Jade Express (Green Roof)",
                    "tagline": "Contemporary 2024–2026 low-floor electric green minibus with flush LED destination brow and mint EV trim.",
                    "for": "Makes the purchasable Jade Express garage upgrade (and ambient Green Minibus traffic) a genuinely distinct modern silhouette rather than a plain green recolour of the red bus!",
                    "against": "Sleeker aero nose feels less nostalgic than M1/M2 if used as the starter vehicle.",
                    "use": "Perfect as the unlockable Jade Express (23-seat) vehicle AND scheduled Green Minibus AI traffic.",
                },
            ],
        },
        {
            "id": "meowbus",
            "title": "5.2 MeowBus / 貓巴 (KMB Cross-Harbour Double-Decker Analogue)",
            "lead": "Cross-harbour KMB double-deckers pour through Connaught Road Central, Des Voeux Road, and Hennessy Road every minute. Following <code>docs/BRAND_ALTERNATIVES.md</code>, the in-game brand is <b>貓巴 / MeowBus</b> (never <code>MWB</code>). All mocks feature our original geometric cat-ears emblem, original front lamp pods (zero ADL Enviro500 / Volvo B8L smile copy), and original stripe geometry.",
            "items": [
                {
                    "id": "k1", "badge": "Recommended — Primary Cross-Harbour Fleet",
                    "name": "K1 · Vermilion City-Pulse (Red Tri-Axle 12 m)",
                    "tagline": "Contemporary HK red double-decker presence with satin silver roof cap, twin crisp silver pinstripes, and stacked vertical LED pods.",
                    "for": "Immediately reads as Hong Kong's flagship red cross-harbour double-decker at driving speed while avoiding KMB's parallelogram logo, Heartbeat wave, and cropped skirt typography.",
                    "against": "Clean livery without side billboard looks tidy, though real HK buses often carry side ads (see K2).",
                    "use": "Core ambient MeowBus model for Central, Sheung Wan, and Wan Chai cross-harbour corridors.",
                },
                {
                    "id": "k2", "badge": "Recommended — Heritage Fleet Variety",
                    "name": "K2 · Champagne Heritage + Fictional Ad (Gold Tri-Axle 12 m)",
                    "tagline": "Metallic champagne-gold body with espresso continuous window bands, brick-red valance, and framed 月光杯 Moonmug side banner.",
                    "for": "Captures Hong Kong's nostalgic gold double-decker colour harmony and demonstrates how vetted fictional ads from BRAND_ALTERNATIVES.md sit cleanly on the between-deck belt without blocking doors or windows.",
                    "against": "Slightly lower daylight contrast against pale granite Central podiums than K1's crimson.",
                    "use": "Mix 30–40% K2 into MeowBus spawns (with swappable fictional ad banners) for authentic street variety.",
                },
                {
                    "id": "k3", "badge": "Recommended — Modern EV Accent",
                    "name": "K3 · Volt-Cat E-Decker (Electric Green 11.3 m Tri-Axle)",
                    "tagline": "Compact 11.3 m Island-friendly electric double-decker in vivid lime-jade, obsidian roof cap, LED blades, and flush roof battery pod.",
                    "for": "Reflects 2023–2026 HK electric double-deckers, adds a fresh vivid green pop to busy Central traffic, and its shorter 11.3 m chassis handles tight HK Island turns more easily.",
                    "against": "Bright electric green stands out strongly — best kept as a rarer (~15–20%) modern fleet sighting rather than the whole fleet.",
                    "use": "Modern zero-emission variant in the MeowBus traffic pool.",
                },
            ],
        },
        {
            "id": "boroughbus",
            "title": "5.3 BoroughBus / 埠巴 (Citybus Hong Kong Island Double-Decker Analogue)",
            "lead": "The dominant Hong Kong Island franchised operator across Kennedy Town, Sheung Wan, Central, and Wan Chai. Following <code>docs/BRAND_ALTERNATIVES.md</code>, the in-game brand is <b>埠巴 / BoroughBus</b>. All mocks capture the joyful sunny yellow-and-blue HK Island transit energy while avoiding Citybus's red C-arrow, winged circle, sweeping lower S-wave, and 2023 diagonal red-slash split.",
            "items": [
                {
                    "id": "b1", "badge": "Recommended — Primary HK Island Fleet",
                    "name": "B1 · Harbour Ribbon (Sunny Yellow / Cobalt / Coral 12 m)",
                    "tagline": "Signature Hong Kong Island yellow hull anchored by a deep cobalt lower skirt, crisp horizontal coral stripe, and hexagonal 埠巴 crest.",
                    "for": "Instant Hong Kong Island recognition from 100 m away; architectural horizontal banding + stepped rear blue pillar block is cleanly distinct from Citybus's S-wave and diagonal red slash.",
                    "against": "12.0 m length requires careful path radius tuning on narrow Mid-Levels / Wyndham Street corners.",
                    "use": "Flagship BoroughBus model for Des Voeux Road, Connaught Road, and Hennessy Road trunks.",
                },
                {
                    "id": "b2", "badge": "Recommended — Hillside / Tight-Street Cruiser",
                    "name": "B2 · Peak Runner (Compact Twin-Axle 10.8 m + Ad Banner)",
                    "tagline": "Shorter 10.8 m twin-axle hillside bus with two-tone yellow upper deck, deep harbour-navy lower body, coral waist, and 廿五時便利 Hour25 Mart banner.",
                    "for": f"Purpose-built for tight Central/Mid-Levels curves (like real routes 12A/15), lowest triangle count of the deckers ({stats['b2']['tris']:,} tris), and playful twin-round headlamps read warmly in Tilt-Shift mode.",
                    "against": "Twin-axle silhouette is slightly less iconic than Hong Kong's signature tri-axle 12 m workhorses if used alone.",
                    "use": "Pair alongside B1 for hillside / inner-street Island routes and mid-tier LOD/traffic variety.",
                },
                {
                    "id": "b3", "badge": "Recommended — Zero-Emission Island Flagship",
                    "name": "B3 · Harbour Breeze EV (Cyan-Yellow Geometric 12 m)",
                    "tagline": "Contemporary 2025–2026 zero-emission livery pairing sunny yellow cab & upper crown with harbour-cyan body and rooftop skylight strip.",
                    "for": "Fresh modern Island identity echoing Hong Kong's new electric/hydrogen bus rollouts while staying 100% original in colour blocking and LED blade face.",
                    "against": "More blue/cyan than classic all-yellow Island buses — strongest as a ~20% modern showcase tier alongside B1.",
                    "use": "Modern eco-flagship variant on waterfront Connaught Road and Wan Chai corridors.",
                },
            ],
        },
        {
            "id": "taxi",
            "title": "5.4 Hong Kong Urban Red Taxi (市區的士)",
            "lead": "Hong Kong Island is Urban Red Taxi territory. Every mock strictly preserves the <b>statutory HKSAR Transport Department markings</b> (crimson lower body, full metallic silver roof & A/B/C pillars, illuminated white/red <code>TAXI / 的士</code> roof lantern, white <code>的士 / TAXI</code> rear-door text, green <code>4/5 SEATS</code> bumper badges, glowing red <code>FOR HIRE / 空車</code> windscreen flag, white front / yellow rear plates) while using <b>100% original, unbadged body & grille geometry</b> (zero Toyota Crown / JPN Taxi logos or grilles).",
            "items": [
                {
                    "id": "t1", "badge": "Recommended — Classic Street Icon (50% Mix)",
                    "name": "T1 · Classic 3-Box Heritage Sedan (LPG Icon)",
                    "tagline": "Timeless 4.68 × 1.72 m boxy HK sedan with silver-wrapped pillars, black rub-strips, original twin-slot grille, 5 SEATS badge, and boot whip antenna.",
                    "for": "Immediately evokes classic Hong Kong cinema & real Central streets from every angle — especially the elevated chase camera where the silver crown, TAXI lantern, yellow rear plate, and whip antenna shine.",
                    "against": "Real 2025–2026 HK streets now feature both sedans and tall hybrids; using T1 alone misses modern street realism.",
                    "use": "Half of the urban taxi traffic pool (classic nostalgic Hong Kong identity).",
                },
                {
                    "id": "t2", "badge": "Recommended — Modern Central Standard (50% Mix)",
                    "name": "T2 · Tall-Wagon Hybrid MPV (2018–2026 Street Standard)",
                    "tagline": "Contemporary 4.42 × 1.72 × 1.75 m tall boxy wagon with matte charcoal utility bumpers, rear sliding door track, 4 SEATS badge, and iconic forward fender mirrors.",
                    "for": "Matches our Dec 2026 Wikimedia reference photos of modern Central & Wan Chai streets; tall upright silhouette and fender-mounted stalk mirrors create unmistakable visual variety next to T1!",
                    "against": "Higher roofline (1.95 m with lantern) reads slightly closer to a mini-van from dead-behind if the red/silver split isn't crisp (our silver D-pillar wrap solves this).",
                    "use": "Other half of the urban taxi pool — mixing T1 + T2 looks effortlessly like real 2026 Hong Kong!",
                },
                {
                    "id": "t3", "badge": "Optional — Stylized Cohesive Direction",
                    "name": "T3 · Stylized Tilt-Shift Sedan (Ball-and-Cone Cohesive)",
                    "tagline": "Slightly shorter, wider (4.46 × 1.80 m) friendly sedan with fuller chamfered shoulders, round-in-bezel headlamps, and oversized TAXI roof lantern.",
                    "for": "Reads crisply from distant diorama / elevated camera angles and visually bridges realistic PBR streets with our stylized Ball-and-Cone passengers and Minibus M2.",
                    "against": "Slightly less razor-accurate in real-world width (1.80 m vs 1.70 m) if you prefer strict 1:1 PBR architectural realism.",
                    "use": "Choose T3 + M2 if you commit to a slightly chunkier stylized vehicle family across the whole game.",
                },
            ],
        },
    ]

    def build_mock_card(item):
        vid = item["id"]
        st = stats[vid]
        imgs = mock_imgs[vid]
        return f'''
<article class="mock-card" data-vid="{vid}">
  <div class="mock-head">
    <div>
      <span class="pill">{item["badge"]}</span>
      <h4>{item["name"]}</h4>
    </div>
    <div class="specs-chip">{st["length_m"]:.2f}m L × {st["width_m"]:.2f}m W × {st["height_m"]:.2f}m H · {st["tris"]:,} tris</div>
  </div>
  <p class="tagline">{item["tagline"]}</p>
  <div class="view-tabs" role="tablist" aria-label="View mode for {item["name"]}">
    <button class="vtab" data-mode="front" aria-pressed="true">Front 3/4 (Day)</button>
    <button class="vtab" data-mode="rear" aria-pressed="false">Rear 3/4 (Day)</button>
    <button class="vtab" data-mode="night" aria-pressed="false">Night Glow</button>
    <button class="vtab" data-mode="3d" aria-pressed="false">Interactive 3D Orbit</button>
  </div>
  <div class="stage">
    <img class="render-img" data-role="front" src="{imgs["front"]}" alt="{item["name"]} front 3/4 day render">
    <img class="render-img" data-role="rear" src="{imgs["rear"]}" alt="{item["name"]} rear 3/4 day render" hidden>
    <img class="render-img" data-role="night" src="{imgs["night"]}" alt="{item["name"]} night glow render" hidden>
    <div class="gl-wrap" data-role="3d" hidden>
      <canvas class="gl-canvas" width="880" height="550" data-vid="{vid}" tabindex="0" aria-label="Interactive 3D model of {item["name"]}. Drag or use arrow keys to rotate."></canvas>
      <div class="gl-hint">Drag to orbit · Arrow keys to turn · Toggle Day/Night in toolbar above</div>
    </div>
  </div>
  <div class="mock-notes">
    <p><b>Strengths:</b> {item["for"]}</p>
    <p><b>Trade-offs:</b> {item["against"]}</p>
    <p><b>Best fit:</b> {item["use"]}</p>
    <p class="asset-path">Blender export: <code>captures/vehicle_design/models/{vid}.glb</code> · Collection <code>Mock_{vid.upper()}</code> in <code>vehicle_mocks.blend</code></p>
  </div>
</article>'''

    sections_html = ""
    for cat in categories:
        cards = "".join(build_mock_card(it) for it in cat["items"])
        sections_html += f'''
<section id="{cat["id"]}" class="cat-section">
  <h3>{cat["title"]}</h3>
  <p class="cat-lead">{cat["lead"]}</p>
  <div class="mock-grid">{cards}</div>
</section>'''

    # Compact WebGL 2 shader + turntable script (zero external dependencies, runs offline!)
    webgl_js = r'''
const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec4 nrm;
layout(location=2) in vec4 col;
uniform mat4 mvp;
uniform mat3 nmat;
out vec3 vN, vCol, vW;
out float vEmit;
void main(){
  vec3 p = pos / 2048.0;
  vN = normalize(nmat * nrm.xyz);
  vCol = col.rgb;
  vEmit = col.a;
  vW = p;
  gl_Position = mvp * vec4(p, 1.0);
}`;
const FS = `#version 300 es
precision highp float;
in vec3 vN, vCol, vW;
in float vEmit;
uniform float uNight;
uniform vec3 uEye;
out vec4 o;
void main(){
  vec3 c = pow(vCol, vec3(2.2));
  vec3 N = normalize(vN);
  vec3 V = normalize(uEye - vW);
  // Day studio 3-point
  vec3 L1 = normalize(vec3(-0.55, 0.85, 0.72));
  vec3 L2 = normalize(vec3(0.75, 0.45, -0.4));
  vec3 hemi = mix(vec3(0.24, 0.25, 0.28), vec3(0.56, 0.60, 0.68), N.y * 0.5 + 0.5);
  float diff1 = max(dot(N, L1), 0.0);
  float diff2 = max(dot(N, L2), 0.0);
  float spec = pow(max(dot(N, normalize(L1 + V)), 0.0), 42.0) * 0.35;
  vec3 day = c * (hemi + vec3(1.0, 0.96, 0.88) * 0.82 * diff1 + vec3(0.76, 0.88, 1.0) * 0.35 * diff2) + vec3(spec);
  // Night HK warm lamp + neon cyan/coral rim + self-emissive lights
  vec3 Ln = normalize(vec3(-0.3, 0.9, 0.45));
  vec3 Lc = normalize(vec3(0.85, 0.35, 0.5));
  vec3 Lp = normalize(vec3(-0.85, 0.3, -0.5));
  vec3 night = c * (vec3(0.06, 0.08, 0.13)
    + vec3(1.0, 0.78, 0.46) * 0.65 * max(dot(N, Ln), 0.0)
    + vec3(0.22, 0.78, 1.0) * 0.55 * max(dot(N, Lc), 0.0)
    + vec3(1.0, 0.28, 0.38) * 0.45 * max(dot(N, Lp), 0.0));
  night += c * vEmit * 1.45;
  vec3 fin = mix(day, night, uNight);
  fin = fin / (fin + vec3(0.85)) * 1.15;
  o = vec4(pow(clamp(fin, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}`;

const b64ToBuf = s => {
  const bin = atob(s);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return arr;
};

let glNight = 0;
const off = document.createElement('canvas');
off.width = 880; off.height = 550;
const gl = off.getContext('webgl2', { antialias: true, preserveDrawingBuffer: true });
const gpuMeshes = {};
let prog = null, locs = {};

if (gl) {
  const mkSh = (t, src) => {
    const sh = gl.createShader(t); gl.shaderSource(sh, src); gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(sh));
    return sh;
  };
  prog = gl.createProgram();
  gl.attachShader(prog, mkSh(gl.VERTEX_SHADER, VS));
  gl.attachShader(prog, mkSh(gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  ['mvp','nmat','uNight','uEye'].forEach(k => locs[k] = gl.getUniformLocation(prog, k));
  gl.enable(gl.DEPTH_TEST);
}

const getMesh = vid => {
  if (!gl || gpuMeshes[vid]) return gpuMeshes[vid];
  const d = WEBGL_MESHES[vid];
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const vb = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vb);
  gl.bufferData(gl.ARRAY_BUFFER, b64ToBuf(d.v), gl.STATIC_DRAW);
  const ib = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, b64ToBuf(d.i), gl.STATIC_DRAW);
  // Stride = 14 bytes: int16*3 (0..5), int8*4 (6..9), uint8*4 (10..13)
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 14, 0);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.BYTE, true, 14, 6);
  gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 4, gl.UNSIGNED_BYTE, true, 14, 10);
  return gpuMeshes[vid] = { vao, count: d.t * 3 };
};

const mul4 = (a, b) => {
  const r = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let row = 0; row < 4; row++) {
    r[c*4+row] = a[row]*b[c*4] + a[4+row]*b[c*4+1] + a[8+row]*b[c*4+2] + a[12+row]*b[c*4+3];
  }
  return r;
};
const persp = (fovy, asp, n, f) => {
  const t = 1 / Math.tan(fovy / 2), nf = 1 / (n - f);
  return new Float32Array([t/asp,0,0,0, 0,t,0,0, 0,0,(f+n)*nf,-1, 0,0,2*f*n*nf,0]);
};
const lookAt = (e, at, up) => {
  const sub = (a,b) => [a[0]-b[0],a[1]-b[1],a[2]-b[2]];
  const nrm = v => { const l = Math.hypot(...v)||1; return v.map(x=>x/l); };
  const cr = (a,b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
  const dt = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const z = nrm(sub(e, at)), x = nrm(cr(up, z)), y = cr(z, x);
  return new Float32Array([
    x[0],y[0],z[0],0, x[1],y[1],z[1],0, x[2],y[2],z[2],0,
    -dt(x,e),-dt(y,e),-dt(z,e),1
  ]);
};

const viewers = [...document.querySelectorAll('.gl-canvas')].map(c => {
  const vid = c.dataset.vid;
  const st = VEHICLE_STATS[vid];
  const rad = Math.hypot(st.length_m*0.5, st.width_m*0.5, st.height_m*0.5);
  return { c, vid, yaw: -0.68, pitch: 0.28, dist: rad * 2.55, cy: st.height_m * 0.44, spin: 0.22, drag: false, active: false };
});

viewers.forEach(v => {
  v.c.onpointerdown = e => { v.drag = true; v.spin = 0; v.c.setPointerCapture(e.pointerId); };
  v.c.onpointermove = e => {
    if (!v.drag) return;
    v.yaw -= e.movementX * 0.011;
    v.pitch = Math.max(0.06, Math.min(1.15, v.pitch + e.movementY * 0.008));
  };
  v.c.onpointerup = v.c.onpointercancel = () => { v.drag = false; };
  v.c.onkeydown = e => {
    if (e.key === 'ArrowLeft') { v.yaw -= 0.22; v.spin = 0; e.preventDefault(); }
    if (e.key === 'ArrowRight') { v.yaw += 0.22; v.spin = 0; e.preventDefault(); }
    if (e.key === 'ArrowUp') { v.pitch = Math.min(1.15, v.pitch + 0.12); e.preventDefault(); }
    if (e.key === 'ArrowDown') { v.pitch = Math.max(0.06, v.pitch - 0.12); e.preventDefault(); }
  };
});

let lastT = 0;
const tick = t => {
  t /= 1000; const dt = Math.min(0.05, t - lastT); lastT = t;
  if (gl) {
    const P = persp(0.62, 880 / 550, 0.2, 80.0);
    for (const v of viewers) {
      if (!v.active) continue;
      v.yaw += v.spin * dt;
      const m = getMesh(v.vid);
      if (!m) continue;
      const ex = Math.sin(v.yaw) * Math.cos(v.pitch) * v.dist;
      const ey = v.cy + Math.sin(v.pitch) * v.dist;
      const ez = Math.cos(v.yaw) * Math.cos(v.pitch) * v.dist;
      const V = lookAt([ex, ey, ez], [0, v.cy, 0], [0, 1, 0]);
      const mvp = mul4(P, V);
      gl.viewport(0, 0, 880, 550);
      const bg = glNight ? [0.04, 0.05, 0.09] : [0.18, 0.21, 0.26];
      gl.clearColor(bg[0], bg[1], bg[2], 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(prog);
      gl.bindVertexArray(m.vao);
      gl.uniformMatrix4fv(locs.mvp, false, mvp);
      gl.uniformMatrix3fv(locs.nmat, false, new Float32Array([1,0,0, 0,1,0, 0,0,1]));
      gl.uniform1f(locs.uNight, glNight);
      gl.uniform3f(locs.uEye, ex, ey, ez);
      gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0);
      v.c.getContext('2d').drawImage(off, 0, 0);
    }
  }
  requestAnimationFrame(tick);
};
requestAnimationFrame(tick);

// Per-card tab switching & global toolbar controls
function setCardMode(card, mode) {
  card.querySelectorAll('.vtab').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === mode ? 'true' : 'false'));
  card.querySelectorAll('[data-role]').forEach(el => {
    const show = el.dataset.role === mode;
    el.hidden = !show;
  });
  const v = viewers.find(x => x.vid === card.dataset.vid);
  if (v) v.active = (mode === '3d');
}

document.querySelectorAll('.mock-card').forEach(card => {
  card.querySelectorAll('.vtab').forEach(btn => {
    btn.addEventListener('click', () => setCardMode(card, btn.dataset.mode));
  });
});

document.querySelectorAll('.global-mode').forEach(btn => {
  btn.addEventListener('click', () => {
    const m = btn.dataset.mode;
    document.querySelectorAll('.global-mode').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
    document.querySelectorAll('.mock-card').forEach(c => setCardMode(c, m));
  });
});

document.querySelectorAll('.gl-light-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    glNight = +btn.dataset.night;
    document.querySelectorAll('.gl-light-btn').forEach(b => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
  });
});
'''

    html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hong Kong Vehicle Design Review, 3D Blender Mocks &amp; Gemini Orchestrator Guide — Neon Bus: Hong Kong</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#101319;color:#e9e6de;font:16.5px/1.62 -apple-system,"PingFang HK","Noto Sans HK",Arial,sans-serif;overflow-x:hidden}}
main{{max-width:1400px;margin:auto;padding:28px 24px 96px}}
h1{{font-size:clamp(28px,4vw,44px);line-height:1.12;margin:0 0 10px;letter-spacing:-0.015em}}
h2{{font-size:27px;margin:58px 0 14px;padding-top:22px;border-top:1px solid #303848;color:#fff}}
h3{{font-size:22px;margin:40px 0 8px;color:#ffd28a}}
h4{{font-size:18.5px;margin:4px 0 4px;color:#fff}}
p,li{{max-width:78ch}}
a{{color:#ffb35c;text-decoration:none}}
a:hover{{text-decoration:underline}}
code{{background:#1c222e;padding:2px 6px;border-radius:4px;font-size:0.9em;color:#ffd79a}}
small{{color:#9aa3b2;font-size:13.5px}}
.subtitle{{color:#b6becb;font-size:18px;max-width:80ch;margin:0 0 18px}}
nav.toc{{position:sticky;top:0;z-index:10;background:#101319f0;backdrop-filter:blur(8px);padding:11px 0;border-bottom:1px solid #262d3a;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}}
nav.toc a{{font-size:14.5px;font-weight:600;color:#d6dce6}}
nav.toc a:hover{{color:#ffb35c}}
.summary-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin:20px 0 28px}}
.sum-card{{background:#171c26;border:1px solid #2a3242;border-radius:10px;padding:16px 18px}}
.sum-card b{{color:#ffb35c;display:block;font-size:15px;margin-bottom:4px}}
.sum-card p{{margin:4px 0 0;font-size:14.5px;color:#cdd3de}}
.callout{{background:#181f2c;border-left:4px solid #ffb35c;padding:14px 18px;border-radius:0 8px 8px 0;margin:18px 0;max-width:90ch}}
.callout.warn{{border-left-color:#ef5b5b;background:#22181c}}
.callout.ok{{border-left-color:#49c484;background:#15221d}}
.wrap{{overflow-x:auto;margin:16px 0}}
table{{border-collapse:collapse;width:100%;min-width:680px;font-size:15px;background:#151922;border:1px solid #283040;border-radius:8px;overflow:hidden}}
th,td{{text-align:left;vertical-align:top;padding:10px 14px;border-bottom:1px solid #252c3a}}
th{{background:#1d2330;color:#b8c2d2;font-weight:600}}
td b{{color:#ffd28a}}
.tag-safe{{display:inline-block;background:#183a2a;color:#72e0a4;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
.tag-ban{{display:inline-block;background:#3e1b20;color:#ff8b8b;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
.tag-draft{{display:inline-block;background:#3a2f18;color:#ffd070;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
.grid3{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;margin:18px 0}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:18px;margin:18px 0}}
figure{{margin:0;background:#171c26;border:1px solid #2a3242;border-radius:10px;overflow:hidden}}
figure img{{display:block;width:100%;height:auto}}
figcaption{{padding:11px 14px 13px;font-size:14.5px;color:#cdd3de}}
figcaption b{{color:#fff;display:block;margin-bottom:3px}}
figcaption p{{margin:4px 0 6px;font-size:14px}}
.refs-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;margin:18px 0}}
.ref-card img{{aspect-ratio:4/3;object-fit:cover}}
.global-bar{{position:sticky;top:46px;z-index:9;background:#141923f2;border:1px solid #2c3546;border-radius:10px;padding:10px 14px;display:flex;flex-wrap:wrap;gap:10px 22px;align-items:center;margin:20px 0}}
.global-bar .grp{{display:flex;align-items:center;gap:6px;flex-wrap:wrap}}
.global-bar span{{font-size:13.5px;color:#9aa3b2;font-weight:600;margin-right:4px}}
button{{font:inherit;font-size:14px;padding:6px 12px;border:1px solid #495468;border-radius:6px;background:#1c222f;color:#e9e6de;cursor:pointer;transition:background .12s,color .12s}}
button:hover{{border-color:#ffb35c}}
button[aria-pressed=true]{{background:#ffb35c;color:#14161c;border-color:#ffb35c;font-weight:600}}
button:focus-visible,canvas:focus-visible{{outline:3px solid #6fc3ff;outline-offset:2px}}
.cat-section{{margin-top:42px}}
.cat-lead{{color:#c4cbd8;max-width:86ch}}
.mock-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,415px),1fr));gap:20px;margin:18px 0 36px}}
.mock-card{{background:#171c26;border:1px solid #2b3344;border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:10px}}
.mock-head{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}}
.pill{{display:inline-block;font-size:12px;font-weight:700;color:#14161c;background:#ffb35c;padding:2px 9px;border-radius:99px;margin-bottom:4px}}
.specs-chip{{font-size:12.5px;color:#b4becf;background:#10141d;border:1px solid #2b3344;padding:4px 9px;border-radius:6px;font-variant-numeric:tabular-nums}}
.tagline{{margin:0;color:#d6dce6;font-size:14.5px}}
.view-tabs{{display:flex;flex-wrap:wrap;gap:6px}}
.view-tabs button{{font-size:13px;padding:5px 10px}}
.stage{{background:#0d1017;border:1px solid #262e3d;border-radius:8px;overflow:hidden;position:relative}}
.stage img{{display:block;width:100%;height:auto}}
.gl-canvas{{display:block;width:100%;height:auto;cursor:grab;touch-action:pan-y}}
.gl-canvas:active{{cursor:grabbing}}
.gl-hint{{font-size:12.5px;color:#9aa3b2;padding:6px 10px;background:#121620;border-top:1px solid #222938;text-align:center}}
.mock-notes p{{margin:5px 0;font-size:14px;color:#cdd3de}}
.mock-notes b{{color:#f2e8d2}}
.asset-path{{font-size:12.5px;color:#8e98a8;margin-top:8px!important}}
.orch-box{{background:#151a25;border:1px solid #2f3a4f;border-radius:12px;padding:22px 24px;margin:18px 0}}
.orch-svg{{width:100%;max-width:960px;height:auto;display:block;margin:16px auto}}
.ba-grid{{display:grid;grid-template-columns:1fr;gap:20px;margin:18px 0 32px}}
.ba-card{{background:#171c26;border:1px solid #2b3344;border-radius:12px;padding:16px}}
.ba-card h4{{margin:0 0 10px;color:#ffd28a}}
.ba-pair{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}}
.ba-pair figure{{position:relative}}
.ba-tag{{position:absolute;top:8px;left:8px;padding:3px 9px;border-radius:99px;font-size:12px;font-weight:700;letter-spacing:0.01em}}
.ba-tag.before{{background:#3e1b20e6;color:#ff9b9b;border:1px solid #ff6b6b55}}
.ba-tag.after{{background:#143828e6;color:#72e0a4;border:1px solid #49c48466}}
.ba-note{{margin:10px 0 0;font-size:14px;color:#cdd3de}}
.decision-list li{{margin:10px 0}}
@media(max-width:720px){{nav.toc,.global-bar{{position:static}}.ba-pair{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<main>
<h1>Hong Kong Vehicle Design Review &amp; 3D Blender Mocks (v2 — Aligned Lines)</h1>
<p class="subtitle">Survey-grounded review of <b>Minibus</b>, <b>MeowBus (KMB analogue)</b>, <b>BoroughBus (Citybus analogue)</b>, and <b>Urban Red Taxi</b> for <i>Neon Bus: Hong Kong</i> — updated with full geometric line-alignment cleanup across all 12 Blender 5.2.6 LTS 3D mocks, Before/After visual comparisons, Day/Night lighting checks, and interactive WebGL 2 orbit viewers. Prepared 25 December 2026.</p>

<nav class="toc" aria-label="Report sections">
  <a href="#summary">Summary</a>
  <a href="#cleanup">0. Line Cleanup (Before/After)</a>
  <a href="#as-is">1. Current Assets Review</a>
  <a href="#survey">2. HK Reference Survey</a>
  <a href="#ip-rules">3. Trademark &amp; IP Safety</a>
  <a href="#lineup">4. Fleet Scale Lineup</a>
  <a href="#mocks">5. 12 Blender 3D Mocks</a>
  <a href="#orchestrator">6. Gemini Orchestrator Guide</a>
  <a href="#decisions">7. Decisions Needed</a>
</nav>

<section id="summary">
  <div class="summary-grid">
    <div class="sum-card">
      <b>Minibus · 卡波客車 Kapozen 19</b>
      <p>Conformal waist &amp; EV stripes (zero nose wings), tumblehome-matched bi-fold door, seamless transparent cantrail text, refined kerb-view window, and wiper-clear fare card. Recommend <b>M1 Slimline</b> (or <b>M2 Retro</b>) + <b>M3 E-Minibus</b>.</p>
    </div>
    <div class="sum-card">
      <b>MeowBus · 貓巴 (KMB Analogue)</b>
      <p>Flush front visor below roof brow, door tops dead-level with lower windows (2.20 m), bay-snapped mullions/ads, clean pinstripe stops, and aligned rear louvers &amp; tail lamps. Recommend <b>K1 Red</b> + <b>K2 Gold</b> + <b>K3 EV</b> mix.</p>
    </div>
    <div class="sum-card">
      <b>BoroughBus · 埠巴 (Citybus Analogue)</b>
      <p>Conformal <code>HullProfile</code> cab/skirt/crown wraps (zero protruding B3 yellow wings), mullion-snapped livery splits, clear beltline below coral waist on B2, and separated B3 skylight. Recommend <b>B1 12 m</b> + <b>B2 10.8 m</b>.</p>
    </div>
    <div class="sum-card">
      <b>HK Urban Taxi · 市區的士</b>
      <p>Single continuous sculpted metallic silver greenhouse with exact coplanar window insets (zero floating pillar rods or roof overhangs), tucked T2 tail lamps below beltline, unclipped <code>FOR HIRE</code> flag, and silk-screened <code>的士 TAXI</code> text.</p>
    </div>
  </div>
  <div class="callout ok">
    <b>Nothing in the playable game has been overwritten yet.</b> All 12 cleaned-up 3D mocks live in <code>captures/vehicle_design/vehicle_mocks.blend</code> and individual GLBs under <code>captures/vehicle_design/models/</code>, built reproducibly by <code>tools/vehicles/decals.py</code> and <code>tools/vehicles/build_vehicle_mocks.py</code>.
  </div>
</section>

{before_after_html}

<h2 id="as-is">1. Review of Current In-Game Vehicles ("As-Is" Audit)</h2>
<p>Before designing replacements, we inspected and re-rendered the existing vehicle assets on the same Blender 5.2 AgX studio stage (<code>assets/models/minibus.glb</code> from <code>tools/build_bus.py</code>, and <code>Deck</code> / <code>Taxi</code> from <code>assets/city/roads/traffic.glb</code> via <code>tools/city/build_traffic.py</code>, plus <code>scripts/bus.gd</code> and <code>scripts/ambient_trams.gd</code>).</p>

<div class="grid3">
  <figure>
    <img src="{as_is_imgs["current_minibus"]}" alt="Existing minibus.glb rendered in Blender">
    <figcaption><b>Current Player Minibus (<code>assets/models/minibus.glb</code>)</b>
    <p>{stats["current_minibus"]["length_m"]:.2f}m L × {stats["current_minibus"]["width_m"]:.2f}m W (incl. mirrors; 2.42 m body) × {stats["current_minibus"]["height_m"]:.2f}m H · {stats["current_minibus"]["tris"]:,} tris.</p></figcaption>
  </figure>
  <figure>
    <img src="{as_is_imgs["current_deck"]}" alt="Existing PV traffic Deck bus rendered in Blender">
    <figcaption><b>Current PV Double-Decker (<code>traffic.glb :: Deck</code>)</b>
    <p>{stats["current_deck"]["length_m"]:.2f}m L × {stats["current_deck"]["width_m"]:.2f}m W (2.46 m body) × {stats["current_deck"]["height_m"]:.2f}m H · {stats["current_deck"]["tris"]:,} tris. PV trailer only.</p></figcaption>
  </figure>
  <figure>
    <img src="{as_is_imgs["current_taxi"]}" alt="Existing PV traffic Taxi rendered in Blender">
    <figcaption><b>Current PV Urban Taxi (<code>traffic.glb :: Taxi</code>)</b>
    <p>{stats["current_taxi"]["length_m"]:.2f}m L × {stats["current_taxi"]["width_m"]:.2f}m W (1.76 m body) × {stats["current_taxi"]["height_m"]:.2f}m H · {stats["current_taxi"]["tris"]:,} tris. PV trailer only.</p></figcaption>
  </figure>
</div>

<div class="wrap">
<table>
  <thead><tr><th>Vehicle</th><th>Where it lives now</th><th>Key Strengths</th><th>Concrete Issues Found in Review</th></tr></thead>
  <tbody>
    <tr>
      <td><b>Minibus</b></td>
      <td><code>tools/build_bus.py</code> → <code>assets/models/minibus.glb</code> + <code>scripts/bus.gd</code></td>
      <td>Charming custard/red palette, dashboard lucky pineapple, working sliding door &amp; front steering rig in <code>bus.gd</code>, zero Toyota trademarks.</td>
      <td>
        1. <b>Oversized proportions:</b> 2.42 m body width is nearly full double-decker width (real Coaster is 2.08 m); 1.08 m diameter tires are 50% oversized (real ~0.72 m), making it tower over taxis.<br>
        2. <b>Missing HK details:</b> No nearside dropped kerb-view quarter window; front number plate is amber instead of statutory HK <b>white front / yellow rear</b>; flat cube primitives with exposed floating window mullions.<br>
        3. <b>Jade Express variant:</b> Only swaps roof colour in <code>bus.gd</code> rather than providing a distinct green-minibus / modern silhouette.<br>
        4. <b>Material mismatch:</b> <code>bus.gd</code> overrides materials with <code>toon.gdshader</code>, then <code>render_modes.gd</code> converts them generically to roughness 0.35 in PBR mode instead of dedicated clearcoat paint, glossy glass, and matte rubber.
      </td>
    </tr>
    <tr>
      <td><b>MeowBus (KMB) &amp; BoroughBus (Citybus)</b></td>
      <td>Only generic teal <code>Deck</code> in <code>tools/city/build_traffic.py</code> (PV-only)</td>
      <td>Correct 3-axle HK footprint (11.4 × 2.46 × 4.4 m) and nearside twin-door placement in <code>traffic.glb</code>.</td>
      <td>
        1. <b>Zero operator identity:</b> Neither <code>MeowBus (貓巴)</code> nor <code>BoroughBus (埠巴)</code> exists as a model or livery.<br>
        2. <b>No gameplay integration:</b> <code>traffic.glb</code> is only loaded by <code>tools/pv/pv_traffic.gd</code>, not in Free Roam.<br>
        3. <b>Primitive construction:</b> Sharp extruded slab hull with no front brow sculpting, no side ad frames, and generic teal paint that matches neither real HK Island bus operator.
      </td>
    </tr>
    <tr>
      <td><b>HK Urban Taxi</b></td>
      <td><code>Taxi</code> in <code>tools/city/build_traffic.py</code> (PV-only)</td>
      <td>Reasonable 4.66 × 1.76 m footprint, correct white-front / yellow-rear HK plate colours, red body + silver roof cap.</td>
      <td>
        1. <b>Incomplete statutory HK markings:</b> Missing silver A/B/C pillars wrapping to beltline, missing white <code>的士 / TAXI</code> door lettering, missing green <code>4/5 SEATS</code> bumper plates, missing glowing red <code>FOR HIRE</code> flag.<br>
        2. <b>Single silhouette only:</b> Lacks the tall-wagon Hybrid MPV taxi now ubiquitous across Central &amp; Wan Chai (2018–2026).<br>
        3. <b>Primitive wheels &amp; glass:</b> Flat stacked cylinders and boxy unframed cabin.
      </td>
    </tr>
    <tr>
      <td><i>Context: Trams &amp; Van</i></td>
      <td><code>scripts/ambient_trams.gd</code> &amp; <code>traffic.glb :: Van</code></td>
      <td>Iconic Des Voeux Road ding-dings already run in gameplay.</td>
      <td>Kept out of scope for this 4-vehicle pass, though their scale (2.15 m W × 4.35 m H trams) aligns cleanly with our new 2.08 m minibus and 2.52 m double-deckers.</td>
    </tr>
  </tbody>
</table>
</div>

<h2 id="survey">2. Hong Kong Reference Survey (Real Streets &amp; Regulations)</h2>
<p>Per project rules (<code>AGENTS.md</code>), all 3D modeling began with dated, freely licensed Hong Kong photographs (2005–2026, focusing on Hong Kong Island: Kennedy Town, Sheung Wan, Central, Causeway Bay, and Wan Chai) and Hong Kong Transport Department legislation (<b>Cap. 374</b> Road Traffic Ordinance, <b>Cap. 374A</b> 2020 light-bus length amendment to 7.5 m / 8.5 t, and <b>Cap. 374D</b> Public Service Vehicles Regulations).</p>

<div class="wrap">
<table>
  <thead><tr><th>Real HK Class</th><th>Typical Real Dimensions (L × W × H)</th><th>Axles &amp; Wheel Ø</th><th>Key Visual &amp; Statutory Cues Observed in Photos</th></tr></thead>
  <tbody>
    <tr>
      <td><b>Public Light Bus (Minibus)</b><br><small>Red RMB &amp; Green GMB</small></td>
      <td>6.99 × 2.08 × 2.63 m<br><small>(~2.95 m w/ roof pod; Cap. 374A max 7.5 m)</small></td>
      <td>2 axles<br>Ø ~0.72 m (R 0.36 m)</td>
      <td>Custard-cream body + <b>red roof</b> (non-scheduled RMB) or <b>emerald-green roof</b> (scheduled GMB); projecting front roof destination box; white cantrail lettering (<code>PUBLIC LIGHT BUS 19 SEATS 公共小型巴士十九座位</code>); <b>nearside dropped kerb-view window</b>; bi-fold left door; in-windscreen fare plaque; white front / yellow rear plate.</td>
    </tr>
    <tr>
      <td><b>KMB Cross-Harbour Double-Decker</b><br><small>Routes 101, 104, 115, 905, 960, 968 on HK Island</small></td>
      <td>12.00 m (or 11.3 / 12.8 m) × 2.55 × 4.40 m</td>
      <td><b>3 axles</b> (1 steer + twin rear bogie)<br>Ø ~1.00 m (R 0.50 m)</td>
      <td>Contemporary deep crimson-red fleet + metallic champagne-gold older fleet + electric lime-green BYD/E500EV additions; chamfered tree-deflector roof crown; rooftop A/C fairing; dual nearside doors (front + mid); glowing amber bilingual LED route matrix; brightly lit warm cabin decks at night.</td>
    </tr>
    <tr>
      <td><b>Citybus HK Island Double-Decker</b><br><small>Dominant HK Island operator post-2023 NWFB merger</small></td>
      <td>12.00 m (11.3 / 10.8 m hillside) × 2.55 × 4.40 m</td>
      <td>3 axles (12 m / 11.3 m) or 2 axles (short hillside)<br>Ø ~1.00 m</td>
      <td>High-visibility sunny chrome-yellow presence paired with deep cobalt blue and coral-red accents (plus newer electric/hydrogen blue-yellow variants); continuous dark upper glazing; rectangular between-deck side ad frame; dual nearside doors.</td>
    </tr>
    <tr>
      <td><b>HK Urban Red Taxi</b><br><small>Classic Sedan + Modern Hybrid MPV</small></td>
      <td>Sedan: 4.695 × 1.695 × 1.525 m<br>Hybrid MPV: 4.40 × 1.695 × 1.75 m</td>
      <td>2 axles<br>Ø ~0.62–0.64 m (R 0.31–0.32 m)</td>
      <td>Statutory crimson lower body + <b>metallic silver roof wrapping all A/B/C(/D) pillars to the beltline</b>; illuminated white/red <code>TAXI / 的士</code> roof sign; white <code>的士 / TAXI</code> on rear doors; green semicircular <code>4 SEATS</code> / <code>5 SEATS</code> front &amp; rear plates; glowing red <code>FOR HIRE</code> dashboard flag; white front / yellow rear plates; forward fender mirrors on tall Hybrid MPVs.</td>
    </tr>
  </tbody>
</table>
</div>

<h3>Inspected Hong Kong Reference Photographs (Wikimedia Commons)</h3>
<p>All reference photos below are retained locally in <code>docs/research/vehicles/</code> (with <code>sources.json</code>) strictly as visual design evidence — real photos and commercial marks are <b>never</b> shipped into game assets.</p>
<div class="refs-grid">{ref_html}</div>

<div class="callout">
  <b>Evidence vs. Creative Departures (<code>AGENTS.md</code> Audit Record):</b>
  <ul>
    <li><b>Directly grounded in photos &amp; Cap. 374 statutes:</b> Vehicle dimensions, tri-axle double-decker wheel spacing, RHD nearside-left door layouts, minibus red/green roof &amp; cream lower split, dropped kerb-view window, taxi silver-pillar wrap, green 4/5 SEATS badges, white-front / yellow-rear HK plates, glowing amber bus LEDs, and brightly lit night bus decks.</li>
    <li><b>Intentional creative departures &amp; trademark-safe inventions:</b> All 4 vehicle faces (grilles, headlamp pods, bumpers), all operator emblems (<code>貓巴 MeowBus</code> cat-ears, <code>埠巴 BoroughBus</code> harbour hexagon, <code>卡波客車 Kapozen 19</code> chevron), all bus stripe geometries, stylized proportion alternatives (<b>M2</b> and <b>T3</b>), simplified dark tinted glass (zero carved interior seats/passengers per <code>ART_STYLE_GUIDE.md</code>), and fictional side ads (<code>月光杯 Moonmug</code>, <code>廿五時便利 Hour25 Mart</code>).</li>
    <li><b>Remaining gaps / uncertainties:</b> (1) Hong Kong's 2025–2026 licensed Premium Taxi Fleets introduced non-red custom fleet colours — we intentionally focused on statutory Urban Red taxis since they define iconic HK Island readability. (2) Dynamic destination text / scrolling LEDs and opening door animations are modeled structurally here and will be rigged in Godot once you choose the winning mock per class.</li>
  </ul>
</div>

<h2 id="ip-rules">3. Trademark &amp; Copyright Safety Matrix</h2>
<p>The core IP principle for Hong Kong street vehicles is distinguishing <b>non-exclusive government-mandated public transport identification</b> (safe and essential for Hong Kong authenticity) from <b>private operator trademarks, distinctive commercial trade dress, and automaker industrial design</b> (strictly excluded).</p>

<div class="wrap">
<table>
  <thead><tr><th>Element</th><th>Status</th><th>Rule for <i>Neon Bus: Hong Kong</i></th><th>Verified Implementation in Our 12 Mocks</th></tr></thead>
  <tbody>
    <tr>
      <td><b>HKSAR Statutory Livery &amp; Signage</b><br><small>Red/Green minibus roofs, Urban Red+Silver taxi, <code>TAXI / 的士</code>, <code>4/5 SEATS</code>, <code>PUBLIC LIGHT BUS 19 SEATS</code>, white front / yellow rear plates</small></td>
      <td><span class="tag-safe">SAFE · Statutory</span></td>
      <td>Mandated under Cap. 374A/374D as public regulatory identification, not private corporate trademarks. Keep accurate for authentic HK street readability.</td>
      <td>Preserved accurately across M1–M3 and T1–T3 (fixing the current game's amber front plate bug!).</td>
    </tr>
    <tr>
      <td><b>KMB → 貓巴 / MeowBus</b></td>
      <td><span class="tag-safe">VETTED · Brand Guide</span></td>
      <td>Use <b>貓巴</b> (Traditional Chinese) and <b>MeowBus</b> per <code>docs/BRAND_ALTERNATIVES.md</code>. <span class="tag-ban">BAN:</span> <code>KMB</code>, <code>九巴</code>, <code>MWB</code>, KMB red/white parallelogram mark, Heartbeat wave graphic, giant cropped lower-skirt <code>KMB</code> text.</td>
      <td>Original geometric cat-ears emblem + original twin silver pinstripes (K1), classic espresso bands (K2), and lime-jade EV stripe (K3).</td>
    </tr>
    <tr>
      <td><b>Citybus → 埠巴 / BoroughBus</b></td>
      <td><span class="tag-safe">VETTED · Brand Guide</span></td>
      <td>Use <b>埠巴</b> and <b>BoroughBus</b> per <code>docs/BRAND_ALTERNATIVES.md</code>. <span class="tag-ban">BAN:</span> <code>Citybus</code>, <code>城巴</code>, <code>NWFB</code>, red C-arrow, winged-circle logo, curved S-wave, 2023 diagonal red-slash yellow-to-blue split.</td>
      <td>Original hexagonal harbour-arch icon + original horizontal cobalt/coral ribbon (B1), two-tone navy lower deck (B2), and vertical cab colour-block EV (B3).</td>
    </tr>
    <tr>
      <td><b>Minibus Maker → 卡波客車 / Kapozen 19</b></td>
      <td><span class="tag-safe">VETTED · Brand Guide</span></td>
      <td>Use <b>卡波客車 / Kapozen 19</b> (19-seat Easter egg). <span class="tag-ban">BAN:</span> Toyota oval emblem, <code>Coaster</code>, <code>Hoko</code>/<code>鴻馳</code>, exact Coaster headlamp/grille mouldings.</td>
      <td>Original twin-chevron <code>KAPOZEN 19</code> nose badge + original recessed dual-bar, retro-round, and EV-blade front fascias.</td>
    </tr>
    <tr>
      <td><b>Automaker &amp; Bus Builder Chassis Design</b><br><small>Toyota Crown Comfort / JPN Taxi, ADL Enviro500 MMC, Volvo B8L, Wright, BYD</small></td>
      <td><span class="tag-ban">EXCLUDE OEM IP</span></td>
      <td>Never copy OEM badges, trademarked grille profiles (e.g. Crown crest, Toyota oval), ADL's curved red headlamp "smile", or distinctive proprietary bumper stampings.</td>
      <td>Every chassis uses original architectural front masks, headlamp pods, wheel spoke patterns, and smooth clean silhouettes.</td>
    </tr>
    <tr>
      <td><b>Taxi Maker / Fleet Branding</b></td>
      <td><span class="tag-draft">DRAFT · Optional</span></td>
      <td>Urban taxis need <b>no</b> automaker or private fleet logo to read 100% as Hong Kong. <span class="tag-ban">BAN:</span> Real taxi fleet brands (SynCab, Big Boss, Joie, etc.) and Toyota badges. If a fictional car badge is ever desired later, propose <code>維星 VicStar</code> or <code>港駿 HarbourMoto</code> pending clearance.</td>
      <td>T1–T3 ship cleanly unbadged on the grille (zero third-party trademark surface area).</td>
    </tr>
    <tr>
      <td><b>Bus-Side Advertisements</b></td>
      <td><span class="tag-safe">FICTIONAL ONLY</span></td>
      <td>Populate bus T-banners strictly from <code>docs/BRAND_ALTERNATIVES.md</code> (e.g. <code>月光杯 Moonmug</code>, <code>廿五時便利 Hour25 Mart</code>) or leave clean unpainted fleet panels.</td>
      <td>Demonstrated on K2 (Moonmug), B2 (Hour25 Mart), and K3 (MeowBus EV); K1, B1, B3 stay clean-flank.</td>
    </tr>
  </tbody>
</table>
</div>
<p><small>Legal note: This matrix applies practical game-art trademark hygiene consistent with <code>docs/SIGNS_AND_BRANDS_REVIEW.html</code>. Before public commercial launch, have an IP lawyer perform a final clearance check on the chosen final liveries and fictional marks.</small></p>

<h2 id="lineup">4. Fleet Scale Lineup &amp; Proportion Comparison</h2>
<p>Both renders below place our new mocks directly beside the <b>current <code>minibus.glb</code></b> and a <b>true-scale 1.68 m Ball-and-Cone passenger (#11)</b> so you can judge street scale immediately. Notice how shrinking the minibus width from 2.42 m down to true 2.08 m (<b>M1</b>) and fixing tire diameter from 1.08 m to 0.73 m immediately restores the unmistakable Hong Kong hierarchy: <b>Pedestrian → Taxi → Nimble Minibus → Towering Double-Decker</b>.</p>

<figure style="margin-bottom:18px">
  <img src="{fleet_lineup}" alt="3/4 Fleet scale lineup">
  <figcaption><b>3/4 Studio Scale Lineup (Left to Right):</b> MeowBus K1 (12.0 m) · BoroughBus B1 (12.0 m) · <i>Existing As-Is Minibus (oversized 2.42 m W / giant tires)</i> · New M1 Slimline Minibus (2.08 m W) · T2 Tall-Wagon Hybrid Taxi · T1 Classic Sedan Taxi · Chosen Ball-and-Cone Passenger (#11, 1.68 m).</figcaption>
</figure>
<figure>
  <img src="{fleet_side}" alt="Orthographic side elevation scale comparison">
  <figcaption><b>True Orthographic Side-Elevation Scale Chart (Left to Right):</b> 1.68 m Passenger · T1 Classic Sedan (4.68 m) · T2 Hybrid MPV (4.42 m) · New M1 Minibus (6.92 m) · <i>Existing As-Is Minibus (bloated wheels &amp; squat 6.10 m hull)</i> · MeowBus K1 Tri-Axle Double-Decker (12.00 m).</figcaption>
</figure>

<h2 id="mocks">5. All 12 Blender 3D Vehicle Mocks (3 Per Vehicle Class)</h2>
<p>Every mock below was sculpted and rendered in <b>Blender 5.2.2 LTS (EEVEE + AgX)</b> with clean PBR materials, beveled hulls, UV-mapped Traditional Chinese / English signage, and Day + Hong Kong Night lighting passes. Use the tabs on any card — or the sticky global bar below — to flip between <b>Front 3/4</b>, <b>Rear 3/4</b>, <b>Night Glow</b>, and an <b>Interactive WebGL 2 3D Orbit Viewer</b>.</p>

<div class="global-bar" role="region" aria-label="Global mock display controls">
  <div class="grp">
    <span>Switch all 12 mocks:</span>
    <button class="global-mode" data-mode="front" aria-pressed="true">Front 3/4 (Day)</button>
    <button class="global-mode" data-mode="rear" aria-pressed="false">Rear 3/4 (Day)</button>
    <button class="global-mode" data-mode="night" aria-pressed="false">Night Glow</button>
    <button class="global-mode" data-mode="3d" aria-pressed="false">Interactive 3D Orbit</button>
  </div>
  <div class="grp">
    <span>3D Orbit Lighting:</span>
    <button class="gl-light-btn" data-night="0" aria-pressed="true">Day Studio</button>
    <button class="gl-light-btn" data-night="1" aria-pressed="false">HK Neon Night</button>
  </div>
</div>

{sections_html}

<h2 id="orchestrator">6. What Is the Gemini Orchestrator — And How It Can Help This Project</h2>
<div class="orch-box">
  <p><b>Gemini Orchestrator</b> (available in Google Antigravity App, CLI, and Mobile) is a <b>dynamic, bidirectional two-model mode inside a single conversation</b> — not a simple one-shot prompt router. Instead of paying flagship reasoning latency and token quota on every routine edit, or manually switching models back and forth, Orchestrator pairs a top-tier <b>Planner (Orchestrator Model)</b> with a fast <b>Executor Model</b> and hands off seamlessly within each turn.</p>

  <svg class="orch-svg" viewBox="0 0 920 235" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Gemini Orchestrator workflow diagram showing Planner and Executor handoff loop">
    <defs>
      <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,1 L10,5 L0,9 z" fill="#ffb35c"/>
      </marker>
      <marker id="arr2" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,1 L10,5 L0,9 z" fill="#6cc4ff"/>
      </marker>
    </defs>
    <rect x="14" y="24" width="250" height="142" rx="12" fill="#1d2434" stroke="#ffb35c" stroke-width="2"/>
    <text x="139" y="54" fill="#ffb35c" font-size="16" font-weight="700" text-anchor="middle">1. Planner (Orchestrator Model)</text>
    <text x="139" y="78" fill="#e9e6de" font-size="13.5" text-anchor="middle">Gemini Neon (default) / Gemini Carbon</text>
    <text x="139" y="102" fill="#b4becf" font-size="12.5" text-anchor="middle">• Read-only codebase &amp; asset survey</text>
    <text x="139" y="122" fill="#b4becf" font-size="12.5" text-anchor="middle">• Writes concrete plan &amp; gates</text>
    <text x="139" y="142" fill="#b4becf" font-size="12.5" text-anchor="middle">• Reviews progress &amp; settles design</text>

    <rect x="340" y="24" width="250" height="142" rx="12" fill="#1b2632" stroke="#6cc4ff" stroke-width="2"/>
    <text x="465" y="54" fill="#6cc4ff" font-size="16" font-weight="700" text-anchor="middle">2. Executor Model</text>
    <text x="465" y="78" fill="#e9e6de" font-size="13.5" text-anchor="middle">Gemini Helium (default) / Hydrogen</text>
    <text x="465" y="102" fill="#b4becf" font-size="12.5" text-anchor="middle">• Fast code &amp; Blender script edits</text>
    <text x="465" y="122" fill="#b4becf" font-size="12.5" text-anchor="middle">• Runs Blender exports &amp; Godot tests</text>
    <text x="465" y="142" fill="#b4becf" font-size="12.5" text-anchor="middle">• Verifies outputs against the plan</text>

    <rect x="666" y="24" width="240" height="142" rx="12" fill="#182722" stroke="#49c484" stroke-width="2"/>
    <text x="786" y="54" fill="#72e0a4" font-size="16" font-weight="700" text-anchor="middle">3. Verified Delivery</text>
    <text x="786" y="78" fill="#e9e6de" font-size="13.5" text-anchor="middle">Single-conversation output</text>
    <text x="786" y="102" fill="#b4becf" font-size="12.5" text-anchor="middle">• Near-frontier quality</text>
    <text x="786" y="122" fill="#b4becf" font-size="12.5" text-anchor="middle">• Faster turnaround loops</text>
    <text x="786" y="142" fill="#b4becf" font-size="12.5" text-anchor="middle">• Significantly lower token cost</text>

    <line x1="264" y1="74" x2="336" y2="74" stroke="#ffb35c" stroke-width="2.5" marker-end="url(#arr)"/>
    <text x="300" y="64" fill="#ffd28a" font-size="12" text-anchor="middle">Plan + gates</text>

    <path d="M 465 166 C 465 212, 139 212, 139 170" fill="none" stroke="#6cc4ff" stroke-width="2.2" stroke-dasharray="6,4" marker-end="url(#arr2)"/>
    <text x="302" y="218" fill="#9cd6ff" font-size="12.5" text-anchor="middle">Auto re-plan if verification fails 2×, interface surprises, or design is unsettled</text>

    <line x1="590" y1="95" x2="662" y2="95" stroke="#ffb35c" stroke-width="2.5" marker-end="url(#arr)"/>
    <text x="626" y="85" fill="#72e0a4" font-size="12" text-anchor="middle">Checks pass</text>
  </svg>

  <h3>How Roles &amp; Models Map (Verified from Live Antigravity Docs)</h3>
  <div class="wrap">
  <table>
    <thead><tr><th>Role</th><th>Responsibilities</th><th>Supported Models</th></tr></thead>
    <tbody>
      <tr>
        <td><b>Orchestrator Model (Planner)</b></td>
        <td>Explores repo in read-only mode, writes a concrete plan with re-planning triggers, answers design/review questions directly, and repairs the plan if friction hits.</td>
        <td><b>Gemini Neon</b> (default), <b>Gemini Carbon</b>, <b>Gemini Argon</b> <i>(Enterprise only)</i>, or Claude Opus 5.5</td>
      </tr>
      <tr>
        <td><b>Executor Model</b></td>
        <td>Carries out searches, file edits, asset builds, Blender/Godot CLI runs, and test verification rapidly against the plan.</td>
        <td><b>Gemini Helium</b> (default), <b>Gemini Hydrogen</b> <i>(fallback)</i>, <b>Gemini Neon</b>, or Claude Sonnet 5.5</td>
      </tr>
    </tbody>
  </table>
  </div>

  <h3>How to Select &amp; Configure It</h3>
  <ul>
    <li><b>Antigravity App:</b> Click the model selector under the prompt box and pick <b>Orchestrator</b> (or hover it to override the planner for one conversation). Configure defaults under <b>Settings → Models → Orchestrator Settings</b>.</li>
    <li><b>Antigravity CLI (<code>agy</code>):</b> Run <code>/model</code>, highlight <b>Orchestrator</b>, use arrow keys + <code>Tab</code> to choose Planner, Executor, and effort levels — or launch directly via <code>agy --model gemini-pro-orchestrator</code>.</li>
    <li><b>Antigravity Mobile:</b> Pick preset <b>Orchestrator (Neon)</b> or <b>Orchestrator (Carbon)</b> on Remote runs, or customize roles on paired Remote Control runs.</li>
  </ul>

  <h3>How Gemini Orchestrator Directly Helps <i>Neon Bus: Hong Kong</i></h3>
  <p>Look at this repo's own history in <code>docs/WORK_PLAN_2026-12-23.md</code> — previously you had to manually split work as <i>"Planner reviews, cheaper worker implements, escalate back after 2 failed attempts."</i> <b>Orchestrator builds that exact discipline natively into a single conversation:</b></p>
  <ol>
    <li><b>Vehicle Production &amp; Rig Integration:</b> Once you pick your favourite mocks from Section 5, the <b>Planner (Neon/Carbon)</b> locks the exact collision box dimensions, Godot <code>Minibus</code> wheel-pivot/door-slide node names, PBR material slots, and trademark rules; the <b>Executor (Helium/Hydrogen)</b> then iterates rapidly through Blender script tweaks, LOD generation, GLB exports, <code>scripts/bus.gd</code> + <code>tools/pv/pv_traffic.gd</code> updates, and <code>./tests/run_checks.sh</code> — automatically escalating back to the Planner if a wheel pivot tilts or a clearance test fails twice!</li>
    <li><b>Multi-Livery &amp; Fictional Ad Rollout:</b> Generating 8–12 bus-side fictional ad variants (<code>Hour25 Mart</code>, <code>Moonmug</code>, <code>GrinBurger</code>, <code>WDBK</code>, <code>ZOGU</code>) across MeowBus and BoroughBus meshes is ideal Executor grunt work supervised by Planner design rules, saving substantial quota compared to running a flagship reasoning model on every texture/JSON edit.</li>
    <li><b>City Block + Traffic Verification Loops:</b> When rebuilding city blocks or adding live Free Roam AI traffic (taxis + MeowBus + BoroughBus yielding to trams and minibuses on surveyed roads), Orchestrator keeps architectural invariants (road clearance, left-hand lanes, triangle budgets) anchored in the Planner while the Executor iterates rapidly on fixes and Godot captures.</li>
  </ol>

  <h3>Quick Rule of Thumb: Orchestrator vs. Standalone vs. Parallel Agents</h3>
  <div class="wrap">
  <table>
    <thead><tr><th>Choose...</th><th>Best For</th></tr></thead>
    <tbody>
      <tr><td><b>Orchestrator</b> <i>(recommended default)</i></td><td>Day-to-day multi-step feature work, vehicle/block asset pipelines, bug fixing, and refactoring where you want frontier planning + fast, quota-efficient execution inside one thread.</td></tr>
      <tr><td><b>Standalone Gemini Neon / Carbon</b></td><td>Deep single-thread design challenges where every intermediate step needs maximum reasoning (e.g. subtle driving physics/slope math, complex architecture from scratch).</td></tr>
      <tr><td><b>Standalone Gemini Helium / Hydrogen</b></td><td>Fast self-contained tasks needing no planning phase (quick utility scripts, boilerplate decals, doc updates).</td></tr>
      <tr><td><b>Subagents / Swarm / Boost / Teamwork</b></td><td><b>Parallel</b> work across independent tracks (e.g. building 4 different vehicle rigs or auditing 10 city blocks simultaneously) — Orchestrator runs one agent at a time, whereas subagents/swarm fan out concurrently.</td></tr>
    </tbody>
  </table>
  </div>
</div>

<h2 id="decisions">7. Decisions Needed to Move to Godot Production</h2>
<p>To wire your chosen vehicles cleanly into Free Roam gameplay and PV traffic, let me know your preferences on these four choices:</p>
<ol class="decision-list">
  <li><b>Minibus Hero Style:</b> Prefer <b>M1 Slimline Realistic (2.08 m W)</b> for 1:1 PBR Central streets, or <b>M2 Tilt-Shift Hero Retro (2.24 m W)</b> to harmonize with the stylized Ball-and-Cone passengers? (And confirm <b>M3 E-Minibus</b> for the Jade Express upgrade &amp; Green Minibuses!)</li>
  <li><b>Double-Decker Fleet Mix:</b> Confirm spawning a mixed traffic pool of <b>MeowBus (K1 Red + K2 Gold + K3 EV)</b> and <b>BoroughBus (B1 Yellow/Cobalt + B2 Compact 10.8 m + B3 EV)</b>, or should we start with just one flagship each (<b>K1 + B1</b>)?</li>
  <li><b>Taxi Street Mix:</b> Confirm a 50/50 mix of <b>T1 Classic Sedan</b> + <b>T2 Tall-Wagon Hybrid MPV</b> (most authentic to 2026 Central), or switch to <b>T3 Stylized Sedan</b> if pairing with M2?</li>
  <li><b>Next Engineering Step:</b> Once approved, should we (a) replace <code>assets/models/minibus.glb</code> + update <code>scripts/bus.gd</code> for PBR clearcoat/night-glow + wheel/door rig, and (b) replace <code>assets/city/roads/traffic.glb</code> + add live ambient MeowBus, BoroughBus, and Taxi traffic into Free Roam?</li>
</ol>

<hr style="border:0;border-top:1px solid #283040;margin:48px 0 18px">
<p><small>Generated 25 December 2026 by <code>tools/vehicles/build_report.py</code> · Blender 5.2.2 LTS scene: <code>captures/vehicle_design/vehicle_mocks.blend</code> · Individual exports: <code>captures/vehicle_design/models/*.glb</code> · Reference metadata: <code>docs/research/vehicles/sources.json</code>.</small></p>
</main>

<script>
const WEBGL_MESHES = {json.dumps(webgl)};
const VEHICLE_STATS = {json.dumps(stats)};
{webgl_js}
</script>
</body>
</html>'''

    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"WROTE {OUT_HTML} ({len(html)/1e6:.2f} MB)")


if __name__ == "__main__":
    main()
