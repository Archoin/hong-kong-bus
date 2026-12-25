"""Build self-contained HTML report: docs/VEHICLE_DESIGN_REVIEW.html (v5).

6 categories x 3 significantly different silhouettes = 18 purchasable vehicles:
  - 2 authentic Hong Kong designs (grounded in dated Wikimedia Commons photos + Cap. 374)
  - 1 imaginative or iconic world-style unlock (explicit creative departure, trademark-safe)
"""
import base64
import io
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CAP = ROOT / "captures/vehicle_design"
RENDERS = CAP / "renders"
REFS = ROOT / "docs/research/vehicles"
OUT_HTML = ROOT / "docs/VEHICLE_DESIGN_REVIEW.html"

ALL_IDS = (
    "m1", "m2", "m3",
    "k1", "k2", "k3",
    "b1", "b2", "b3",
    "t1", "t2", "t3",
    "o1", "o2", "o3",
    "s1", "s2", "s3",
)


def img_uri(path: Path, max_w: int = 800, quality: int = 82) -> str:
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

    fleet_lineup = img_uri(RENDERS / "fleet_lineup.png", 1280, 84)
    fleet_side = img_uri(RENDERS / "fleet_side.png", 1400, 84)

    mock_imgs = {}
    for vid in ALL_IDS:
        mock_imgs[vid] = {
            "front": img_uri(RENDERS / f"{vid}_front.png", 800, 82),
            "rear": img_uri(RENDERS / f"{vid}_rear.png", 800, 82),
            "night": img_uri(RENDERS / f"{vid}_night.png", 800, 82),
        }

    # 26 dated Wikimedia Commons reference photo cards (22 HK + 4 half-cab / world classic refs added for v5)
    ref_cards = [
        ("minibus_red_2026", "Red Minibus (RMB) — Dec 2026", "Modern 19-seat proportions, projecting roof destination pod, white cantrail statutory text, bi-fold nearside door, compact wheel size."),
        ("minibus_red_classic", "Classic Unwrapped Red Minibus — 2005", "Pure custard-cream lower body + red roof without ad wrap; clear view of nearside dropped kerb-view quarter window & sliding panes."),
        ("minibus_green_2026", "HK Island Green Minibus (GMB 33M) — May 2026", "Emerald-green roof + cream body, LED roof box, front fare card in windscreen, narrow 2.08 m street footprint."),
        ("minibus_optare_2020", "Low-Floor Swept-Nose Minibus (Optare Solo SR) — 2020", "Reference for M2: steep curved panoramic windscreen, ultra-low floor, corner-tucked axles, flush brow matrix, dark wrap-around glazing."),
        ("kmb_red_night", "KMB Red Double-Decker at Night (Causeway Bay) — 2018", "Tri-axle HK Island cross-harbour presence, bright warm interior cabin lighting at night, upper/lower continuous window bands."),
        ("kmb_gold", "KMB Champagne Gold (Enviro500 MMC) — 2022", "Metallic champagne gold body, continuous dark glazing, glowing amber bilingual LED route matrix, between-deck rectangular side ad frame."),
        ("kmb_ev_2023", "KMB Electric Double-Deckers (BYD / E500EV) — 2023", "Contemporary electric fleet styling reference, full-height glossy black front visor, flush aero roof battery cowling."),
        ("kmb_hotdog_s3bl_2024", "1980s Non-A/C 'Hot Dog' Decker (S3BL438) — Jun 2024", "Reference for K2: custard-beige body, crimson dome roof & lower valance, NO rooftop A/C, split windscreens, black slatted grille, round headlamps, silver half-drop windows."),
        ("routemaster_rm8", "AEC Routemaster RM8 (Half-Cab Front) — Jun 1995", "Reference for K3 front rebuild: broad domed bonnet, wide rounded chrome-rimmed mesh grille, curved front wings with flush round headlamps & lower vents, integrated half-cab & upper-corner left mirror."),
        ("kmb_daimler_cvg6_1962", "KMB Daimler CVG6 Half-Cab (HK Archive) — 1962", "Reference for K3 boarding layout: historical Hong Kong half-cab pairing a nearside passenger doorway directly behind the front wheel arch with rear platform access."),
        ("citybus_starferry", "Citybus Classic Yellow (Star Ferry Central) — 2017", "Iconic HK Island sunny yellow body, dual nearside doors, continuous upper glazing (red headlamp 'smile' & C-arrow excluded as IP)."),
        ("citybus_rear_2024", "Citybus Unified Fleet Rear (Route 101) — May 2024", "Modern yellow/blue/red colour-blocking, rear engine louvers & yellow rear HK plate (diagonal red slash excluded as trade dress)."),
        ("citybus_evening", "Citybus on Des Voeux Road Central (Evening) — 2010", "Direct corridor context inside our game map: vertical presence next to Sheung Wan/Central podiums and tramway streetscape."),
        ("citybus_single_2026", "Citybus 12M Single-Decker (Queen's Rd Central) — Dec 2026", "Reference for B2: low twin-axle hillside single-decker, tall panoramic glass, cobalt rear engine bay, coral divider dash, louvered white roof A/C pod, V-cheek lamps."),
        ("taxi_sedan_2020", "HK Urban Red Taxi (Classic 3-Box Sedan) — 2020", "Statutory crimson body + metallic silver roof & pillars, black wraparound bumpers, green '4 SEATS' badge, white '的士 TAXI' door text, red FOR HIRE flag."),
        ("taxi_hybrid_2026", "HK Urban Red Taxi (Tall-Wagon Hybrid) — Dec 2026", "Dominant modern Central/Wan Chai silhouette: tall flat-roof MPV, matte charcoal bumper, silver upper wrap, forward fender mirrors, sliding door."),
        ("taxi_overhead_2026", "HK Urban Red Taxi (Elevated Chase Angle) — Jun 2026", "Exact gameplay chase-camera sightline: full silver roof crown, illuminated TAXI roof lantern, yellow rear plate, rear seats plate, whip antenna."),
        ("checker_marathon_nyc", "Checker Marathon 4-Door Cab (Side Proportions) — Nov 2007", "Reference for T3 cabin stretch: generous 4-door greenhouse fitting 2 full seat rows, front vent-window divider bar, quad round headlamps, chrome wraparound bumper."),
        ("opentop_h1_rickshaw_2018", "Half-Open Sightseeing Bus (NWFB H1) — Jun 2018", "Reference for O1: 3-axle 12 m body, enclosed front ~36% glazed pavilion, open rear ~64% deck with painted modesty walls, chrome safety rails, stowed canvas canopy."),
        ("opentop_hk1_2026", "Night Half-Open Sightseeing Bus (HK1) — Dec 2026", "Reference for O1 night pass: glowing amber/white matrix LED display, warm lit front pavilion grab poles, ambient edge lighting along the open upper deck."),
        ("opentop_citybus_221", "Full Roofless Open-Top Decker (Citybus 221) — Nov 2014", "Reference for O2: completely roofless upper deck behind a curved front wind deflector with slim corner posts and open sky across the full length."),
        ("opentop_vintage_22", "Heritage Open-Top Bus (#22 Cultural Centre) — Dec 2018", "Context reference for O3: compact heritage open-top proportions, upright posts/rails over enclosed lower saloon, bi-fold glazed nearside doors."),
        ("school_nanny_van", "HK Yellow & Purple Nanny Van (Sheung Wan) — Nov 2014", "Reference for S1: compact sloped-nose commuter nanny van, sunflower yellow body/roof, statutory purple waist band wrapping across front hood."),
        ("school_minibus_yellow", "HK School Private Light Bus (13 SEATS) — Jan 2022", "Reference for S1: straight purple band with white 'SCHOOL PRIVATE LIGHT BUS / 學校私家小巴' lettering, sliding door track, '13 SEATS' quarter decal."),
        ("school_coach_2024", "HK High-Deck School Tour Coach (HK Island) — Apr 2024", "Reference for S2: elevated floor, huge panoramic windscreen, slim A-pillars, swept-forward 'rabbit-ear' wing mirrors, upward-sweeping window belt, route card."),
        ("us_schoolbus_ic_ce", "American Conventional School Bus (IC CE) — Apr 2010", "Reference for S3 wheel-arch alignment: front tire centered inside sculpted yellow fender arch with black rubber flare, rear wheel arch cutout breaking lower black rub-rail."),
    ]
    ref_html = "".join(
        f'<figure class="ref-card"><img src="{img_uri(REFS / f"{rid}.jpg", 480, 78)}" alt="{title}">'
        f'<figcaption><b>{title}</b><p>{note}</p><small>Reference only · {cite(rid)}</small></figcaption></figure>'
        for rid, title, note in ref_cards
    )

    categories = [
        {
            "id": "minibus",
            "title": "4.1 Hong Kong Minibus (公共小巴 · 卡波客車 Kapozen 19)",
            "lead": "Two authentic Hong Kong silhouettes (classic slimline RMB + Optare-inspired low-floor electric GMB) plus one iconic retro world surf microbus unlock. All share slim A-pillars with unobstructed wing-mirror sightlines and statutory white-front / yellow-rear HK plates.",
            "items": [
                {
                    "id": "m1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Starter · Free",
                    "name": "M1 · Classic Slimline Red Roof (19-Seat)",
                    "tagline": "True-to-survey 6.92 × 2.08 m Hong Kong red-roof public light bus with continuous conformal bi-fold door.",
                    "for": "Slim ~11 cm A-pillars, dropped nearside kerb-view window, transparent cantrail lettering, wiper-clear fare card, and authentic narrow-lane proportions for Central & Sheung Wan.",
                    "against": "Nostalgic high-floor boxy profile rather than low-floor modern EV styling.",
                    "use": "Default starter player minibus and core Red Minibus (RMB) traffic.",
                },
                {
                    "id": "m2", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$1,400",
                    "name": "M2 · Low-Floor Swept-Nose E-Minibus (22S)",
                    "tagline": "Optare Solo SR-inspired low-floor electric minibus (z0=0.22 m) with corner-tucked axles and swept panoramic nose.",
                    "for": "Totally distinct silhouette from M1: dramatically raked curved windscreen, flush integrated LED brow, wide 1.20 m glazed wheelchair door between axles, triple LED projectors, and emerald/ivory/mint EV livery.",
                    "against": "Longer 7.25 m wheelbase requires slightly wider sweeps on tight Mid-Levels hairpins.",
                    "use": "Upgrade slot for the Jade Express / Green Minibus electric fleet.",
                },
                {
                    "id": "m3", "origin": "world", "origin_label": "World Classic", "tier": "Tier 3 · HK$3,800",
                    "name": "M3 · 1960s Panorama 'Samba' Surf Microbus",
                    "tagline": "Two-tone mint-turquoise & cream retro microbus with split safari windscreen, roof skylights, and surfboard rack.",
                    "for": "Unmistakable joyful garage unlock: V-chevron nose with round medallion, 8 curved roof clerestory skylights, chrome/wood roof rack carrying a coral surfboard, and whitewall dish-hubcap tires.",
                    "against": "Intentional playful world departure from real HK public light buses — keep as player unlock rather than common AI traffic.",
                    "use": "Signature coastal / Repulse Bay collector vehicle in the garage.",
                },
            ],
        },
        {
            "id": "meowbus",
            "title": "4.2 MeowBus / 貓巴 (Cross-Harbour Double-Decker Fleet)",
            "lead": "Two authentic Hong Kong cross-harbour double-deckers (modern crimson tri-axle + 1980s non-A/C 'Hot Dog' heritage) plus an iconic London-style half-cab rear-platform red decker. Original cat-ears crest per <code>docs/BRAND_ALTERNATIVES.md</code>.",
            "items": [
                {
                    "id": "k1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 1 · Fleet Base",
                    "name": "K1 · Vermilion City-Pulse (Modern 12 m Tri-Axle)",
                    "tagline": "Contemporary Hong Kong red tri-axle double-decker with satin silver roof cap and vertical twin LED pods.",
                    "for": "Instant HK cross-harbour readability, bay-snapped mullions/doors dead-level at 2.20 m, twin silver pinstripes, and slimmed A-pillars framing a wide flush visor.",
                    "against": "Clean flank without side billboard is tidier than ad-wrapped real-world buses.",
                    "use": "Core ambient MeowBus model across Des Voeux, Connaught & Hennessy roads.",
                },
                {
                    "id": "k2", "origin": "hk", "origin_label": "HK Heritage", "tier": "Tier 2 · HK$2,600",
                    "name": "K2 · 1980s 'Hot Dog' Non-A/C Decker (11 m Tri-Axle)",
                    "tagline": "Nostalgic custard-beige & crimson non-A/C workhorse with NO rooftop A/C, split windscreens, and evenly distributed silver half-drop windows.",
                    "for": "Grounded directly in S3BL438 reference: rounded crimson dome roof with pop-up vents, linen white-on-black roller blind, slatted black grille, round chrome headlamps, 6 evenly spaced driver-side lower bays matching upper pillars, and framed 月光杯 Moonmug side banner.",
                    "against": "Individual painted pillars look busier than flush modern glass (true to 1980s heritage!).",
                    "use": "Heritage collector unlock & occasional nostalgic corridor spawn.",
                },
                {
                    "id": "k3", "origin": "world", "origin_label": "World Classic", "tier": "Tier 3 · HK$5,400",
                    "name": "K3 · London Half-Cab Rear-Platform Decker (9.6 m)",
                    "tagline": "Scarlet & cream 2-axle classic featuring a rebuilt curved-bonnet RM8 half-cab, nearside bi-fold passenger door, and lit rear open platform.",
                    "for": "Grounded in RM8 Routemaster & 1962 KMB Daimler CVG6 archive refs: broad domed bonnet, wide chrome-rimmed mesh radiator grille, sculpted curved wings with flush round headlamps & lower vents, integrated glazed half-cab, unmistakable nearside front boarding door, and warmly lit rear open platform.",
                    "against": "Open-platform British icon adapted creatively with bilingual HK roller blind — clearly a heritage/world special.",
                    "use": "High-prestige garage unlock for heritage cross-harbour runs.",
                },
            ],
        },
        {
            "id": "boroughbus",
            "title": "4.3 BoroughBus / 埠巴 (HK Island Double & Single-Decker Fleet)",
            "lead": "Two authentic Hong Kong Island vehicles (12 m sunny yellow/cobalt flagship + compact 10.4 m twin-axle hillside single-decker) plus one imaginative Neo-Tokyo bullet-nose cyber double-decker. Original hexagonal harbour-arch crest per <code>docs/BRAND_ALTERNATIVES.md</code>.",
            "items": [
                {
                    "id": "b1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 1 · Fleet Base",
                    "name": "B1 · Harbour Ribbon (12 m Tri-Axle Yellow/Cobalt)",
                    "tagline": "Signature Hong Kong Island yellow hull anchored by a cobalt skirt, horizontal coral stripe, and stepped rear block.",
                    "for": "High-visibility sunny presence along Central & Sheung Wan streets with zero Citybus C-arrow or S-wave IP overlap.",
                    "against": "12 m length needs generous turning clearance on steep hillside junctions.",
                    "use": "Flagship ambient BoroughBus on flat Island trunk corridors.",
                },
                {
                    "id": "b2", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$2,200",
                    "name": "B2 · Peak Runner (10.4 m Twin-Axle Single-Decker)",
                    "tagline": "Low, nimble single-deck hillside bus (3.22 m hull) with tall panoramic glass, cobalt rear bay, and coral diagonal divider.",
                    "for": "Directly echoes Queen's Rd Central Route 12M reference: dramatically lower profile than K1/B1, louvered white A/C pod, V-cheek triple lamps, Hour25 Mart side ad, and ultra-lean triangle count.",
                    "against": "Single-deck capacity trades passenger volume for hillside agility.",
                    "use": "Mid-Levels / tight-street Island routes and agile mid-tier garage purchase.",
                },
                {
                    "id": "b3", "origin": "world", "origin_label": "Imaginative", "tier": "Tier 3 · HK$6,800",
                    "name": "B3 · Neo-Tokyo Bullet-Nose Cyber-Liner (12.4 m)",
                    "tagline": "28° wedge-nose double-decker in obsidian slate & harbour teal with glowing neon-cyan LED blades and twin rear tail-fins.",
                    "for": "Showstopper night silhouette matching Neon Bus's cyberpunk mood: semi-skirted 3-axle aero fairings, continuous neon-cyan & amber LED strips, glass rooftop observatory strip, and boomerang camera mirrors.",
                    "against": "Purely speculative sci-fi design — keep strictly as a rare prestige player unlock.",
                    "use": "Flagship night-express endgame garage unlock.",
                },
            ],
        },
        {
            "id": "taxi",
            "title": "4.4 Taxi (市區的士 · HK Statutory Red & World Icon)",
            "lead": "Two authentic Hong Kong Urban Red Taxis (classic 3-box sedan + tall-wagon hybrid MPV) plus an iconic 1950s NYC checkered tailfin cruiser. All HK taxis keep exact Cap. 374 statutory markings with zero automaker emblems.",
            "items": [
                {
                    "id": "t1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Starter · Traffic Pool",
                    "name": "T1 · Classic 3-Box Heritage Sedan (5 SEATS)",
                    "tagline": "Timeless 4.68 × 1.72 m boxy red sedan with unified metallic silver greenhouse, black rub-strips, and whip antenna.",
                    "for": "Instant classic Hong Kong cinema recognition from every chase angle; crisp wipers, balanced lantern glow, and unclipped FOR HIRE windscreen flag.",
                    "against": "Real 2026 streets mix sedans with taller hybrids — pair with T2 for authenticity.",
                    "use": "50% of ambient HK Island urban taxi traffic & starter taxi choice.",
                },
                {
                    "id": "t2", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$1,200",
                    "name": "T2 · Tall-Wagon Hybrid MPV (4 SEATS)",
                    "tagline": "Modern 2018–2026 Central standard (4.42 × 1.72 × 1.75 m) with flat roofline, sliding door track, and forward fender mirrors.",
                    "for": "Directly matches Dec 2026 Wan Chai/Central references; tall upright silhouette and silver-wrapped D-pillars differentiate immediately beside T1.",
                    "against": "Boxy upright rear reads taller than classic sedans from dead behind.",
                    "use": "Other 50% of ambient urban taxi traffic & mid-tier unlock.",
                },
                {
                    "id": "t3", "origin": "world", "origin_label": "World Classic", "tier": "Tier 3 · HK$3,200",
                    "name": "T3 · 1950s NYC Checkered Tailfin Cruiser",
                    "tagline": "Sculpted 5.10 m amber-yellow cruiser stretched to roomy 4-door Checker Marathon proportions (2.56 m cabin / 1.82 m roof) with twin tailfins.",
                    "for": "Iconic movie-star silhouette fitting 2 generous seat rows: chrome front vent-window bars, quad round chrome-bezel headlamps, Dagmar bumper overriders, crisp square-tile checkerboard band, ruby bullet taillights, and backlit amber roof lantern.",
                    "against": "World classic unlock — intentionally larger and chrome-heavy compared to compact HK taxis.",
                    "use": "Collector unlock in the Taxi bay.",
                },
            ],
        },
        {
            "id": "sightseeing",
            "title": "4.5 Open-Top Sightseeing Bus (開篷觀光巴士) — NEW Category",
            "lead": "Added for panoramic Victoria Harbour tours: two authentic Hong Kong open-top typologies (half-open with enclosed front pavilion + full roofless SkyDeck) plus an imaginative HK × San Francisco Pagoda Lantern Trolley-Bus.",
            "items": [
                {
                    "id": "o1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$3,500",
                    "name": "O1 · HarbourView Half-Open Sightseeing Bus (12 m)",
                    "tagline": "Crimson & champagne-gold tri-axle tourer with 36% enclosed front glazed pavilion, glowing upper front windscreen, and 7-row open rear deck.",
                    "for": "Grounded directly in H1/HK1 references: split lower/raked upper visor revealing bright night upper windscreen, ergonomically reclined open-deck seats, chrome safety rails, stowed accordion canopy, and warm amber edge lighting.",
                    "against": "Slightly higher triangle count (~12.9k tris) due to open seating and railings.",
                    "use": "Signature Central/Star Ferry/Peak sightseeing route bus & AI harbour tourer.",
                },
                {
                    "id": "o2", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$4,200",
                    "name": "O2 · SkyDeck Full Roofless Panoramic Tourer (11.5 m)",
                    "tagline": "Completely roofless burgundy & gold upper deck behind a curved tinted-acrylic wind deflector, with 10 reclined rows and yellow stairwell rails.",
                    "for": "Aerial/chase cameras see straight into the 2+2 navy seating, open sky, chrome side wind-wings, and visible descending stairwell — unmistakable silhouette!",
                    "against": "Translucent acrylic deflector renders best in Forward+ / EEVEE alpha blending.",
                    "use": "Premium clear-weather open-top harbour tour unlock.",
                },
                {
                    "id": "o3", "origin": "world", "origin_label": "Imaginative", "tier": "Tier 3 · HK$7,200",
                    "name": "O3 · Harbour Pagoda Lantern Trolley-Bus (10.2 m)",
                    "tagline": "Teak, jade & lacquer-crimson 2-axle heritage trolley crowned with a double-eave upturned pagoda canopy and 10 glowing lanterns.",
                    "for": "Unforgettable HK × SF cultural mashup: front door moved 46 cm clear ahead of front wheel arch, framed teak wheel-arch eyebrows, reclined upper seats, brass trolley bell, cowcatcher fender, and warm festival lanterns at night!",
                    "against": "Whimsical festival centerpiece — keep strictly as a signature player unlock.",
                    "use": "Mid-Autumn / Lunar New Year & harbour-promenade prestige unlock.",
                },
            ],
        },
        {
            "id": "schoolbus",
            "title": "4.6 School Bus (校巴 / 保姆車) — NEW Category",
            "lead": "Two authentic Hong Kong statutory yellow school vehicles (13-seat yellow+purple nanny van + 60-seat high-deck school tour coach) plus an iconic American long-nose yellow school bus with folding STOP arm.",
            "items": [
                {
                    "id": "s1", "origin": "hk", "origin_label": "HK Authentic", "tier": "Starter · HK$950",
                    "name": "S1 · HK 13-Seat Yellow & Purple Nanny Van (保姆車)",
                    "tagline": "Compact 5.25 × 1.88 m sloped-nose commuter van in statutory sunflower yellow with continuous purple waist stripe.",
                    "for": "Matches Sheung Wan & Tuen Mun references down to the 'SCHOOL PRIVATE LIGHT BUS / 學校私家小巴' band text, rear slide-door track, '13 SEATS' quarter decals, and windscreen route card.",
                    "against": "Modest passenger capacity vs full coach — authentic morning-run starter!",
                    "use": "Daily HK Island school-run traffic & affordable starter school vehicle.",
                },
                {
                    "id": "s2", "origin": "hk", "origin_label": "HK Authentic", "tier": "Tier 2 · HK$2,900",
                    "name": "S2 · High-Deck 60-Seat School Tour Coach (HarbourSun)",
                    "tagline": "Pearl-white, maritime-navy & gold elevated coach with 4 recessed luggage lockers, sweeping panoramic glass, and rabbit-ear mirrors.",
                    "for": "Distinct elevated coach profile matching HK Island school-charter references: upward-sweeping side window band, full-length streamlined rooftop A/C spine, pneumatic front door, and emergency rear-right exit.",
                    "against": "Long 11.4 m overhang ahead of front axle takes wider turns on Mid-Levels slopes.",
                    "use": "Mid-tier high-capacity school charter unlock & ambient morning/afternoon coach.",
                },
                {
                    "id": "s3", "origin": "world", "origin_label": "World Classic", "tier": "Tier 3 · HK$4,800",
                    "name": "S3 · Classic American Long-Nose School Bus (10.2 m)",
                    "tagline": "Amber-yellow conventional bus with 1.95 m projecting truck hood, sculpted curved fender arches, white roof, and folding octagonal STOP arm.",
                    "for": "Instantly recognizable pop-culture silhouette: front/rear wheels centered inside black rubber arch flares on matched full-width track, chrome grille, gunmetal steel rims, crossing mirrors, brow warning lamps, and non-blooming STOP arm.",
                    "against": "Adapted with left-side HK curb door alongside the iconic driver-side STOP arm; clearly a fun world unlock.",
                    "use": "Iconic world-fleet collector unlock in the School Bus bay.",
                },
            ],
        },
    ]

    def build_mock_card(item):
        vid = item["id"]
        st = stats[vid]
        imgs = mock_imgs[vid]
        origin_cls = "hk" if item["origin"] == "hk" else "world"
        return f'''
<article class="mock-card" data-vid="{vid}">
  <div class="mock-head">
    <div>
      <span class="pill {origin_cls}">{item["origin_label"]}</span>
      <span class="tier-chip">{item["tier"]}</span>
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
      <canvas class="gl-canvas" width="800" height="500" data-vid="{vid}" tabindex="0" aria-label="Interactive 3D model of {item["name"]}. Drag or use arrow keys to rotate."></canvas>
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
  vec3 L1 = normalize(vec3(-0.55, 0.85, 0.72));
  vec3 L2 = normalize(vec3(0.75, 0.45, -0.4));
  vec3 hemi = mix(vec3(0.24, 0.25, 0.28), vec3(0.56, 0.60, 0.68), N.y * 0.5 + 0.5);
  float diff1 = max(dot(N, L1), 0.0);
  float diff2 = max(dot(N, L2), 0.0);
  float spec = pow(max(dot(N, normalize(L1 + V)), 0.0), 42.0) * 0.35;
  vec3 day = c * (hemi + vec3(1.0, 0.96, 0.88) * 0.82 * diff1 + vec3(0.76, 0.88, 1.0) * 0.35 * diff2) + vec3(spec);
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
off.width = 800; off.height = 500;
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
    const P = persp(0.62, 800 / 500, 0.2, 80.0);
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
      gl.viewport(0, 0, 800, 500);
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
<title>Hong Kong Vehicle Fleet Expansion Review (v5 — 18 Mocks) — Neon Bus: Hong Kong</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#101319;color:#e9e6de;font:16.5px/1.62 -apple-system,"PingFang HK","Noto Sans HK",Arial,sans-serif;overflow-x:hidden}}
main{{max-width:1420px;margin:auto;padding:28px 24px 96px}}
h1{{font-size:clamp(28px,4vw,44px);line-height:1.12;margin:0 0 10px;letter-spacing:-0.015em}}
h2{{font-size:27px;margin:58px 0 14px;padding-top:22px;border-top:1px solid #303848;color:#fff}}
h3{{font-size:22px;margin:40px 0 8px;color:#ffd28a}}
h4{{font-size:18px;margin:6px 0 4px;color:#fff}}
p,li{{max-width:78ch}}
a{{color:#ffb35c;text-decoration:none}}
a:hover{{text-decoration:underline}}
code{{background:#1c222e;padding:2px 6px;border-radius:4px;font-size:0.9em;color:#ffd79a}}
small{{color:#9aa3b2;font-size:13.5px}}
.subtitle{{color:#b6becb;font-size:18px;max-width:82ch;margin:0 0 18px}}
nav.toc{{position:sticky;top:0;z-index:10;background:#101319f0;backdrop-filter:blur(8px);padding:11px 0;border-bottom:1px solid #262d3a;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}}
nav.toc a{{font-size:14.5px;font-weight:600;color:#d6dce6}}
nav.toc a:hover{{color:#ffb35c}}
.summary-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin:20px 0 26px}}
.sum-card{{background:#171c26;border:1px solid #2a3242;border-radius:10px;padding:15px 17px}}
.sum-card b{{color:#ffb35c;display:block;font-size:15px;margin-bottom:4px}}
.sum-card p{{margin:4px 0 0;font-size:14px;color:#cdd3de}}
.callout{{background:#181f2c;border-left:4px solid #ffb35c;padding:14px 18px;border-radius:0 8px 8px 0;margin:18px 0;max-width:92ch}}
.callout.ok{{border-left-color:#49c484;background:#15221d}}
.wrap{{overflow-x:auto;margin:16px 0}}
table{{border-collapse:collapse;width:100%;min-width:720px;font-size:14.5px;background:#151922;border:1px solid #283040;border-radius:8px;overflow:hidden}}
th,td{{text-align:left;vertical-align:top;padding:10px 14px;border-bottom:1px solid #252c3a}}
th{{background:#1d2330;color:#b8c2d2;font-weight:600}}
td b{{color:#ffd28a}}
.tag-safe{{display:inline-block;background:#183a2a;color:#72e0a4;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
.tag-ban{{display:inline-block;background:#3e1b20;color:#ff8b8b;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
.tag-draft{{display:inline-block;background:#3a2f18;color:#ffd070;padding:2px 8px;border-radius:99px;font-size:12.5px;font-weight:600}}
figure{{margin:0;background:#171c26;border:1px solid #2a3242;border-radius:10px;overflow:hidden}}
figure img{{display:block;width:100%;height:auto}}
figcaption{{padding:11px 14px 13px;font-size:14px;color:#cdd3de}}
figcaption b{{color:#fff;display:block;margin-bottom:3px}}
figcaption p{{margin:4px 0 6px;font-size:13.5px}}
.refs-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:15px;margin:18px 0}}
.ref-card img{{aspect-ratio:4/3;object-fit:cover}}
.global-bar{{position:sticky;top:46px;z-index:9;background:#141923f2;border:1px solid #2c3546;border-radius:10px;padding:10px 14px;display:flex;flex-wrap:wrap;gap:10px 22px;align-items:center;margin:20px 0}}
.global-bar .grp{{display:flex;align-items:center;gap:6px;flex-wrap:wrap}}
.global-bar span{{font-size:13.5px;color:#9aa3b2;font-weight:600;margin-right:4px}}
button{{font:inherit;font-size:14px;padding:6px 12px;border:1px solid #495468;border-radius:6px;background:#1c222f;color:#e9e6de;cursor:pointer;transition:background .12s,color .12s}}
button:hover{{border-color:#ffb35c}}
button[aria-pressed=true]{{background:#ffb35c;color:#14161c;border-color:#ffb35c;font-weight:600}}
button:focus-visible,canvas:focus-visible{{outline:3px solid #6fc3ff;outline-offset:2px}}
.cat-section{{margin-top:44px}}
.cat-lead{{color:#c4cbd8;max-width:88ch}}
.mock-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,410px),1fr));gap:20px;margin:18px 0 36px}}
.mock-card{{background:#171c26;border:1px solid #2b3344;border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:10px}}
.mock-head{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}}
.pill{{display:inline-block;font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:99px;margin-right:6px}}
.pill.hk{{background:#1b4d38;color:#8ef0b8;border:1px solid #2f805e}}
.pill.world{{background:#3b2654;color:#dfc2ff;border:1px solid #6a4499}}
.tier-chip{{display:inline-block;font-size:11.5px;font-weight:600;color:#14161c;background:#ffb35c;padding:2px 9px;border-radius:99px}}
.specs-chip{{font-size:12px;color:#b4becf;background:#10141d;border:1px solid #2b3344;padding:4px 9px;border-radius:6px;font-variant-numeric:tabular-nums}}
.tagline{{margin:0;color:#d6dce6;font-size:14.5px}}
.view-tabs{{display:flex;flex-wrap:wrap;gap:6px}}
.view-tabs button{{font-size:13px;padding:5px 10px}}
.stage{{background:#0d1017;border:1px solid #262e3d;border-radius:8px;overflow:hidden;position:relative}}
.stage img{{display:block;width:100%;height:auto}}
.gl-canvas{{display:block;width:100%;height:auto;cursor:grab;touch-action:pan-y}}
.gl-canvas:active{{cursor:grabbing}}
.gl-hint{{font-size:12.5px;color:#9aa3b2;padding:6px 10px;background:#121620;border-top:1px solid #222938;text-align:center}}
.mock-notes p{{margin:5px 0;font-size:13.8px;color:#cdd3de}}
.mock-notes b{{color:#f2e8d2}}
.asset-path{{font-size:12px;color:#8e98a8;margin-top:8px!important}}
.decision-list li{{margin:10px 0}}
@media(max-width:720px){{nav.toc,.global-bar{{position:static}}}}
</style>
</head>
<body>
<main>
<h1>Hong Kong Vehicle Fleet Expansion Review — v5 (18 Mocks)</h1>
<p class="subtitle">6 categories × 3 significantly different silhouettes = <b>18 purchasable vehicles</b> for <i>Neon Bus: Hong Kong</i>. Every category pairs <b>2 authentic Hong Kong designs</b> (grounded in 22 HK + 4 half-cab/world Wikimedia Commons photos &amp; Cap. 374 statutes) with <b>1 imaginative or iconic world-style unlock</b>. Built in Blender 5.2.6 LTS (EEVEE + AgX) with interactive WebGL 2 orbit viewers. Updated 25 December 2026.</p>

<nav class="toc" aria-label="Report sections">
  <a href="#summary">Summary</a>
  <a href="#survey">1. Reference Survey (26 Photos)</a>
  <a href="#ip-rules">2. Trademark &amp; IP Safety</a>
  <a href="#lineup">3. Fleet Scale Lineup</a>
  <a href="#mocks">4. 18 Blender 3D Mocks</a>
  <a href="#decisions">5. Decisions Needed</a>
</nav>

<section id="summary">
  <div class="summary-grid">
    <div class="sum-card"><b>1. Minibus · 卡波客車</b><p>M1 Classic 19-Seat (HK) · M2 Low-Floor Swept-Nose E-Minibus (HK) · M3 1960s 'Samba' Surf Microbus (World).</p></div>
    <div class="sum-card"><b>2. MeowBus · 貓巴</b><p>K1 Red Pulse 12 m (HK) · K2 1980s 'Hot Dog' Non-A/C (HK) · K3 London Half-Cab Rear-Platform (World).</p></div>
    <div class="sum-card"><b>3. BoroughBus · 埠巴</b><p>B1 Harbour Ribbon 12 m (HK) · B2 10.4 m Twin-Axle Single-Decker (HK) · B3 Neo-Tokyo Cyber-Liner (Imaginative).</p></div>
    <div class="sum-card"><b>4. Taxi · 市區的士</b><p>T1 Classic 3-Box Sedan (HK) · T2 Tall-Wagon Hybrid MPV (HK) · T3 1950s NYC Checkered Tailfin (World).</p></div>
    <div class="sum-card"><b>5. Open-Top Sightseeing</b><p>O1 HarbourView Half-Open (HK) · O2 SkyDeck Full Roofless (HK) · O3 Pagoda Lantern Trolley-Bus (Imaginative).</p></div>
    <div class="sum-card"><b>6. School Bus · 校巴</b><p>S1 13-Seat Yellow+Purple Nanny Van (HK) · S2 High-Deck 60-Seat Coach (HK) · S3 US Long-Nose School Bus (World).</p></div>
  </div>
  <div class="callout ok">
    <b>Nothing has been imported into Godot yet.</b> Baseline v4 was committed as <code>77bf2166</code>. v5 fixes emissive night front windscreens (including <code>O1</code>'s previously buried upper glass), <code>K2</code> even offside windows, full <code>K3</code> RM8-style front head rebuild + nearside boarding door, stretched 4-door <code>T3</code> cabin, backward-reclined open-top seats (<code>O1–O3</code>), <code>O3</code> wheel/door clearance, and <code>S3</code> wheel-arch alignment. All 18 mocks pass <code>z_min == 0.000</code> and <code>tris &lt;= 15,000</code> and Neon visual QA review.
  </div>
</section>

<h2 id="survey">1. Reference Survey (Real Streets, Archive Half-Cabs &amp; Cap. 374)</h2>
<p>Per <code>AGENTS.md</code>, all Hong Kong and world-classic silhouettes were researched using 26 dated, freely licensed Wikimedia Commons photographs (1962–2026) and Transport Department regulations (<b>Cap. 374</b> / <b>374A</b> / <b>374D</b>) before modeling.</p>

<div class="wrap">
<table>
  <thead><tr><th>Real HK Class</th><th>Typical Real Dimensions (L × W × H)</th><th>Axles &amp; Wheel Ø</th><th>Key Visual &amp; Statutory Cues Observed</th></tr></thead>
  <tbody>
    <tr>
      <td><b>Public Light Bus (Minibus)</b><br><small>RMB, GMB &amp; Optare Solo SR</small></td>
      <td>6.99–7.25 × 2.08–2.18 × 2.63–2.76 m</td>
      <td>2 axles · Ø 0.70–0.73 m</td>
      <td>Cream + red/green roof (Cap. 374), projecting pod (M1) or swept low-floor nose with flush brow (M2), white cantrail text, dropped kerb-view window, bi-fold or wide wheelchair door, white front / yellow rear plate.</td>
    </tr>
    <tr>
      <td><b>KMB Cross-Harbour Decker</b><br><small>Modern Tri-Axle &amp; 1980s S3BL</small></td>
      <td>11.00–12.00 × 2.48–2.55 × 4.34–4.40 m</td>
      <td>3 axles · Ø 0.98–1.00 m</td>
      <td>Modern crimson tri-axle + warm night cabins (K1); 1980s custard-beige/crimson non-A/C 'Hot Dog' with NO roof A/C, split windscreens, roller blind, round headlamps &amp; silver half-drop frames (K2).</td>
    </tr>
    <tr>
      <td><b>Citybus HK Island Fleet</b><br><small>12 m Double-Decker &amp; 10.4 m Single-Decker</small></td>
      <td>DD: 12.00 × 2.52 × 4.36 m<br>SD: 10.40 × 2.46 × 3.22 m</td>
      <td>DD: 3 axles · SD: 2 axles</td>
      <td>Sunny yellow + cobalt blue + coral accents, rear engine louvers, louvered white roof A/C pod on agile low-floor single-deckers (Route 12M).</td>
    </tr>
    <tr>
      <td><b>HK Urban Red Taxi</b><br><small>Sedan &amp; Tall-Wagon Hybrid</small></td>
      <td>Sedan: 4.68 × 1.72 × 1.51 m<br>Hybrid: 4.42 × 1.72 × 1.75 m</td>
      <td>2 axles · Ø 0.62–0.64 m</td>
      <td>Crimson lower + metallic silver roof &amp; pillars, TAXI/的士 roof lantern, white door text, green 4/5 SEATS badge, FOR HIRE flag, forward fender mirrors on tall hybrid MPVs.</td>
    </tr>
    <tr>
      <td><b>Open-Top Sightseeing Bus</b><br><small>H1 / HK1 Half-Open &amp; Full Open-Top</small></td>
      <td>11.50–12.00 × 2.52 × 4.18–4.26 m</td>
      <td>3 axles · Ø 1.00 m</td>
      <td>Half-open front ~36% glazed pavilion with stowed rain canopy + open rear ~64% deck with chrome rails (O1); full roofless upper deck behind curved acrylic wind deflector (O2); warm night edge strips.</td>
    </tr>
    <tr>
      <td><b>School Bus (校巴 / 保姆車)</b><br><small>13-Seat Nanny Van &amp; 60-Seat Coach</small></td>
      <td>Van: 5.25 × 1.88 × 2.34 m<br>Coach: 11.40 × 2.52 × 3.58 m</td>
      <td>2 axles · Ø 0.66–1.00 m</td>
      <td>Statutory sunflower-yellow + purple horizontal waist stripe ('SCHOOL PRIVATE LIGHT BUS / 學校私家小巴') with sliding track &amp; '13 SEATS' (S1); elevated high-deck school coach with luggage lockers &amp; rabbit-ear mirrors (S2).</td>
    </tr>
  </tbody>
</table>
</div>

<h3>Inspected Reference Photographs (26 Wikimedia Commons Sources)</h3>
<p>Real photos stay strictly inside <code>docs/research/vehicles/</code> as reference evidence — real commercial marks are never shipped in game assets.</p>
<div class="refs-grid">{ref_html}</div>

<div class="callout">
  <b>Evidence vs. Creative &amp; World Departures (<code>AGENTS.md</code> Audit Record):</b>
  <ul>
    <li><b>Directly grounded in HK photos &amp; Cap. 374 statutes (12 HK designs):</b> <code>M1, M2, K1, K2, B1, B2, T1, T2, O1, O2, S1, S2</code> — dimensions, axles, RHD nearside doors, low-floor Optare-inspired rake, 1980s Hot Dog non-A/C dome roof &amp; half-drop frames, single-deck 12M profile, half-open &amp; full open-top sightseeing decks, statutory yellow+purple school nanny van band, and high-deck school coach luggage bays.</li>
    <li><b>Intentional Creative / World Unlocks (6 non-HK designs):</b> <b>M3</b> (1960s Panorama 'Samba' Surf Microbus), <b>K3</b> (London-style Half-Cab Rear-Platform Decker), <b>B3</b> (Neo-Tokyo Bullet-Nose Cyber-Liner), <b>T3</b> (1950s NYC Checkered Tailfin Cruiser), <b>O3</b> (HK×SF Harbour Pagoda Lantern Trolley-Bus), and <b>S3</b> (Classic American Long-Nose Yellow School Bus). Each is tagged <i>World Classic</i> or <i>Imaginative</i> so players earn them as distinctive garage unlocks without diluting street authenticity.</li>
    <li><b>Minor structural adaptations &amp; remaining gaps:</b> (1) <code>M2</code> places its wide wheelchair door between the axles for clean wheel clearance rather than rear overhang. (2) <code>O1</code> parks its folded canvas canopy bellows at the pavilion rear edge. (3) <code>S3</code> pairs the iconic LHD driver-side <code>STOP</code> arm with a nearside <code>-X</code> boarding door to match HK kerbside gameplay. (4) Opening doors, scrolling LEDs, and spinning wheels are static here and will be rigged in Godot once approved.</li>
  </ul>
</div>

<h2 id="ip-rules">2. Trademark &amp; Copyright Safety Matrix</h2>
<div class="wrap">
<table>
  <thead><tr><th>Category / Element</th><th>Status</th><th>Rule for <i>Neon Bus: Hong Kong</i></th><th>Verified Implementation (18 Mocks)</th></tr></thead>
  <tbody>
    <tr>
      <td><b>HKSAR Statutory Markings</b><br><small>Red/green minibus roofs, Urban Red+Silver taxi, yellow+purple school bus band, <code>TAXI / 的士</code>, <code>13 SEATS</code>, white/yellow plates</small></td>
      <td><span class="tag-safe">SAFE · Statutory</span></td>
      <td>Mandated under Cap. 374A/374D as public regulatory identification, not private trademarks.</td>
      <td>Accurately reproduced across M1–M2, T1–T2, S1–S2 and all HK registration plates.</td>
    </tr>
    <tr>
      <td><b>KMB → 貓巴 / MeowBus · Citybus → 埠巴 / BoroughBus · Coaster → 卡波客車</b></td>
      <td><span class="tag-safe">VETTED · Brand Guide</span></td>
      <td>Follows <code>docs/BRAND_ALTERNATIVES.md</code>. <span class="tag-ban">BAN:</span> real operator acronyms, Heartbeat wave, red C-arrow, S-wave, diagonal red slash, Toyota/ADL/Optare/Volvo badges.</td>
      <td>Original cat-ears emblem (K1–K3), harbour hexagon (B1–B3), twin-chevron Kapozen 19 badge (M1–M3), original fascias &amp; fictional ads (<code>月光杯 Moonmug</code>, <code>廿五時便利 Hour25 Mart</code>).</td>
    </tr>
    <tr>
      <td><b>Sightseeing &amp; School Fleets</b><br><small><code>HarbourView 維港觀光</code>, <code>SkyDeck 天際觀光</code>, <code>Pavilion 彩燈涼亭</code>, <code>HarbourSun 港晴校巴</code></small></td>
      <td><span class="tag-safe">ORIGINAL · Safe</span></td>
      <td><span class="tag-ban">BAN:</span> Big Bus Tours, Rickshaw Sightseeing Bus brand marks, real HK school names (e.g. St. Clare's) or real coach operators.</td>
      <td>All original crests &amp; fictional route cards (<code>港島線 A</code>, <code>海晴中學 E線</code>, <code>H1/S2/H8</code>).</td>
    </tr>
    <tr>
      <td><b>World Classics &amp; Imaginative Unlocks</b><br><small>M3, K3, B3, T3, O3, S3</small></td>
      <td><span class="tag-draft">UNBADGED · Archetype</span></td>
      <td><span class="tag-ban">BAN:</span> VW badge, Checker Motors logo, Routemaster/TfL roundel, Blue Bird / Thomas trademarks.</td>
      <td>100% generic unbadged archetype geometry using fictional HK plates, original crests (<code>貓巴倫敦號</code>, <code>埠巴幻影 NEO</code>, <code>彩燈涼亭</code>), and Kapozen/generic plates.</td>
    </tr>
  </tbody>
</table>
</div>

<h2 id="lineup">3. Fleet Scale Lineup (All 6 Categories + 1.68 m Passenger)</h2>
<p>Both studio renders below place representative vehicles from all 6 categories beside the chosen <b>1.68 m Ball-and-Cone passenger (#11)</b> to verify authentic street-scale hierarchy.</p>
<figure style="margin-bottom:18px">
  <img src="{fleet_lineup}" alt="3/4 Fleet scale lineup across 6 categories">
  <figcaption><b>3/4 Studio Scale Lineup (Left to Right):</b> MeowBus K1 (12.0 m) · Open-Top Sightseeing O1 (12.0 m) · High-Deck School Coach S2 (11.4 m) · Single-Decker B2 (10.4 m) · Minibus M1 (6.92 m) · Yellow Nanny Van S1 (5.25 m) · Urban Taxi T1 (4.68 m) · 1.68 m Passenger.</figcaption>
</figure>
<figure>
  <img src="{fleet_side}" alt="Orthographic side elevation scale comparison">
  <figcaption><b>True Orthographic Side-Elevation Scale Chart (Left to Right):</b> 1.68 m Passenger · T1 Sedan (4.68 m) · S1 Nanny Van (5.25 m) · M1 Minibus (6.92 m) · S3 US Long-Nose School Bus (10.20 m) · O1 Half-Open Sightseeing (12.00 m) · K1 MeowBus Double-Decker (12.00 m).</figcaption>
</figure>

<h2 id="mocks">4. All 18 Blender 3D Vehicle Mocks (6 Categories × 3 Designs)</h2>
<p>Use the tabs on any card — or the sticky global bar below — to flip between <b>Front 3/4</b>, <b>Rear 3/4</b>, <b>Night Glow</b>, and an <b>Interactive WebGL 2 3D Orbit Viewer</b>.</p>

<div class="global-bar" role="region" aria-label="Global mock display controls">
  <div class="grp">
    <span>Switch all 18 mocks:</span>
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

<h2 id="decisions">5. Decisions Needed Before Godot Integration</h2>
<ol class="decision-list">
  <li><b>Approve Silhouettes &amp; Mix:</b> Confirm which vehicles from the 6×3 lineup should ship as <b>Starter / Ambient HK Traffic</b> (recommended: <code>M1, M2, K1, K2, B1, B2, T1, T2, O1, S1, S2</code>) vs. <b>Player-Only Garage Unlocks</b> (recommended: <code>M3, K3, B3, T3, O2, O3, S3</code>).</li>
  <li><b>Pricing &amp; Garage Tiers:</b> Confirm or adjust the draft HK$ unlock ladder shown on each card (extending the existing Jade Express HK$1,400 upgrade model).</li>
  <li><b>Any Tweak Requests:</b> Flag any proportion, color, decal, or night-glow tweak on individual mocks before we rig wheels/doors and export final game GLBs.</li>
  <li><b>Commit Sign-off:</b> Phase 2–5 changes are left uncommitted on <code>feat/vehicle-design-survey</code> for your review (clean v3 is safely committed at <code>0d22f680</code>). Reply to approve commit + Godot integration.</li>
</ol>

<hr style="border:0;border-top:1px solid #283040;margin:48px 0 18px">
<p><small>Generated 25 December 2026 by <code>tools/vehicles/build_report.py</code> · Blender 5.2.6 LTS scene: <code>captures/vehicle_design/vehicle_mocks.blend</code> · Individual GLBs: <code>captures/vehicle_design/models/*.glb</code> · Reference metadata: <code>docs/research/vehicles/sources.json</code>.</small></p>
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
