---
name: hk-comical-shopfronts
description: >-
  Author low-poly, zero-interior-geometry comical Hong Kong ground-floor shopfronts
  using the locked-in Best-Of Mix strategy (Sticker-Bombed Glass, Shadow-Puppet Frosted
  Glass, Paper-Theater 2-Layer Parallax, Roll-Up Shutter Gags with Shop Cats, Sidewalk
  Spillover Bas-Relief, and Kinetic Exterior Gimmicks), strictly gated by shop_kind,
  trademark-safe HK brands, and Godot 4.6 Forward+ performance budgets. Use whenever
  designing, generating, re-texturing, or reviewing ground-floor storefronts on HK streets.
---

# Hong Kong Comical Shopfronts (Locked-In "Best-Of Mix" Workflow)

> **2026-12-21:** the old building models, specs and approvals were removed (tag `city-before-building-purge`). Follow [the per-block guideline](../../../docs/CITY_BLOCK_GUIDELINE.md) first. Do not restore anything from before that tag.

This skill governs how ground-floor Hong Kong storefronts are authored for **Neon Bus** (companion to `.agents/skills/city-block-retexture/SKILL.md`, `docs/BRAND_ALTERNATIVES.md`, and `docs/CITY_REBUILD_PRIORITIES.md`).

Visual benchmark & interactive 3D Day/Night comparison: `docs/SHOPFRONT_IDEAS.html`.

---

## Core Design Mandate: Zero Carved Interior Geometry

**Never model recessed 3D store interiors** (interior rooms, shelves, jars, cash registers, indoor tables/stools). In our Godot 4.6 Forward+ benchmark (`docs/SHOPFRONT_IDEAS.html`), recessed 3D interiors cost **5,684 tris/bay (22,736 tris per 4 bays)** while reading as quiet, half-empty boxes at 30–55 km/h bus speeds.

Instead, keep the surveyed LandsD building facade **100% flat (`0 cm` inward cut)** and convey a **bustling, comical Hong Kong street** using our locked-in **Best-Of Mix**—cutting shopfront geometry by **93%–99.8%** while making every block feel dramatically funnier, warmer, and more unmistakably Hong Kong.

---

## The Locked-In "Best-Of Mix" Palette (5 Building Blocks)

Every multi-bay street frontage should mix these 5 lightweight treatments so adjacent bays never feel repetitive:

### 1. Sticker-Bombed Glass (`~2–26 tris/bay`)
- **Concept:** Real busy HK shops plaster windows with overlapping fluorescent starburst tags, crooked A4 laser-printed promos, and stacked boxes pressed flush against the glass—you don't need an interior because you physically can't see past the promos.
- **Visual recipe:** Warm interior gradient behind glass + pressed cardboard boxes along the bottom sill (with optional sleeping orange shop cat `zZz`) + overlapping matte paper stickers (`roughness ~0.85`) over glossy glass gaps (`roughness ~0.05–0.15`, diagonal specular sheen).
- **Signature HK comedy:** Contradictory promos (`執笠大清貨!!` next to `新張誌慶!`), eternal countdowns (`最後3天! (貼咗3年)`), bus-driver Easter eggs (`巴士司機加底免費!`, `巴士司機凍飲免費!`), deadpan rules (`唔收一千元紙!`, `凍飲加$3 走冰唔減價!`).

### 2. Shadow-Puppet Frosted Glass (`~2–26 tris/bay`)
- **Concept:** Backlit ribbed/frosted glass acting as a glowing slapstick silhouette theater. Reads instantaneously at 50 km/h and anchors the warm glow of night driving.
- **Visual recipe:** Warm vertical backlit gradient + heavily stylized dark silhouettes blurred (`GaussianBlur radius ~6px` at 1024px) behind vertical frosted-glass ribbing + optional 4-frame UV flipbook animation in Godot driven by `TIME` + per-bay phase offset.
- **Night emission:** High warm emissive multiplier (`~0.85–1.0` at night, `~0.12` by day) so golden light visibly lights the bay without needing heavy interior meshes.

### 3. Paper-Theater 2-Layer Parallax Shadowbox (`~2–26 tris/bay` + Spatial Shader)
- **Concept:** A single **2-triangle flat quad** running a lightweight tangent-space UV-offset shader (`references/paper_theater_parallax.gdshader`) that leans directly into Neon Bus's **Tilt-Shift Miniature Diorama** aesthetic.
- **Visual recipe (3 texture layers, 1 quad):**
  - `front_tex` (`depth = 0.0`): Glass mullions, door handles, specular sheen, pinned `推 PUSH` & corner promo decals.
  - `mid_tex` (`depth = 0.11`): Intentionally flat **white-bordered cardboard cutouts** (waving golden Lucky Cat `招財貓`, trade goods, smiling shopkeeper cutout).
  - `back_tex` (`depth = 0.22`): Retro HK tiled lower wall, hanging vertical menu/trade plaques, warm ceiling strips, and trade backdrop.
- **Angle safety:** Clamp tangent-space ray (`clamp(view_ts.xy / max(0.28, view_ts.z), -1.2, 1.2)`) and UVs (`0.01..0.99`) so extreme glancing angles never tear or bleed.

### 4. Roll-Up Shutter Gags & Peeking Shop Cat (`~2–14 tris/bay`)
- **Concept:** Corrugated metal shutters at varying heights break visual fatigue between bright open shops while delivering dry HK street humor.
- **Height states:**
  - **Closed (`~95%` down):** Corrugated metal ribs + stenciled HK notices (`通渠`, `請勿泊車 放氣!`) + crooked taped A4 excuse (`老闆中咗六合彩 今日休息`, `睇波唔開門!`).
  - **Peeking Shop Cat (`~65%` down):** Warm golden glow leaking out the bottom gap + black `貓店長` (Shop Cat) silhouette with glowing yellow eyes + `貓店長當值中` sign + `去咗飲茶 15分鐘返 (已貼足四個鐘)`.
  - **Half-Open (`~50%` down):** Only lower legs in red plastic slippers + stacked merchandise cartons visible beneath the shutter lip.

### 5. Exterior Bas-Relief Spillover & Kinetic Hero Gimmicks (`+12 to +140 tris/bay`, Strictly Outside)
- **Concept:** Move all 3D silhouette comedy *outside* the flat facade into a strictly non-colliding exterior sidewalk strip (`z = +0.15 m .. +0.70 m` from wall, always raycast-clipped clear of road kerbs and pedestrian paths; overhead mascots/signs clear of `> 6.0 m` bus headroom where protruding over carriageway).
- **Spillover Bas-Relief Props (`12–87 tris/bay`, MultiMesh-instanced):**
  - Leaning 4-pack **Tower of Toilet Paper** with diagonal red packing tape.
  - **Arguing Neighbor A-Frame Boards** (`全港最平! >>` paired on an adjacent bay with `<< 隔離講大話 我先係最平!`).
  - Trade-matched sidewalk stacks: wooden antique crates, plastic red stools, beverage crate stacks, or wet-market foam boxes with cardboard price spikes.
- **Kinetic Hero Gimmicks (Cap at `1–2` per block!):**
  - **Scrolling LED Ticker (`走馬燈`, `14 tris`):** Thin dark housing + emissive dot-matrix strip on the awning valance (`UV.x += TIME * speed`) running bilingual promos & bus-driver jokes.
  - **Oversized Awning Mascot (`40–100 tris`, low-poly `CylinderMesh` with `radial_segments = 8, rings = 0, cap_bottom = false` → `24 tris/cylinder`):** Mounted on the outer front corner of the awning so it **never occludes the shop fascia lettering** (e.g., steaming milk-tea cup, glowing green pharmacy cross).
  - **Wacky Waving Inflatable Tube Man (`~110 tris`, 4× `radial_segments = 8, rings = 0, cap_bottom = false` tubes + vertex sine-wave sway):** Reserved for loud retail/convenience/electronics promotions only.
  - **Godot 4 `CylinderMesh` Gotcha (Mandatory!):** Godot's default `CylinderMesh` uses `rings = 4` (intermediate height rings) and `radial_segments = 64` (or `16` → `192 tris` each!), silently blowing past budgets on simple tubes. Always explicitly set **`radial_segments = 8`**, **`rings = 0`**, and **`cap_bottom = false`** (when seated/tucked) so every straight tube stays at **`24 tris`** (8× cheaper than `192 tris`).

---

## Strict `shop_kind` Type-Safety Matrix (Mandatory!)

**Never mix mismatched trade gags onto the wrong shop type** (e.g., never bolt a barber pole onto an antique shop, never put seafood crates outside a convenience store, and never put roast ducks in a pharmacy). Always gate every texture, silhouette, parallax cutout, spillover prop, and mascot by the shop's `kind` from `tools/source/city/facades/hk_brands.json` or `docs/BRAND_ALTERNATIVES.md`:

| `shop_kind` | Allowed Base Window Treatments | Allowed Exterior Spillover & Hero Gimmicks | Strictly Forbidden |
|---|---|---|---|
| **`cafe`** (Cha chaan teng, roast meat, bakery, fast food) | Shadow-puppet (roast ducks + cleaver, wobbling milk-tea tower), Paper-Theater parallax (hanging geese, menu plaques, horse-racing TV), Sticker-Bombed (`今日特餐`, `菠蘿油`, `凍飲加$3`), Peeking-cat shutter (`去咗飲茶`) | Red plastic stools, folded table, A-frame menu/price war, awning **Giant Milk-Tea Cup / Pineapple Bun** mascot, LED ticker (`巴士司機凍飲免費!!`) | Toilet-paper towers, pharmacy crosses, barber poles, foam seafood crates |
| **`pharmacy` / `herbs`** (Drugstore, dispensary, herbalist) | Sticker-Bombed (`最後3天!`, `$10/3件`, `會員雙倍積分`), Shadow-puppet (herbal cauldron / tossing capsules), Paper-Theater parallax (herb jars / product plaques + shop cat), Peeking-cat shutter (`貓店長`) | **Leaning Tower of Toilet Paper**, arguing A-frame (`<< 隔離講大話`), glowing **Green Cross** awning beacon, LED ticker | Hanging roast ducks, red cafe stools, barber poles, seafood crates |
| **`convenience` / `grocery`** (24h mart, supermarket) | Sticker-Bombed (`25小時唔打烊`, `咖喱魚蛋`, `八達通增值`), Shadow-puppet (scanning cup-noodle tower), Paper-Theater parallax (snack plaques & drink fridges) | Stacked beverage crates, LED ticker, **Mini Inflatable Tube Man** (promo hero, max 1 per block) | Antique vases, barber poles, closed-all-day lottery shutters, wet-market crab crates |
| **`seafood`** (Dried seafood, wet market, produce) | Paper-Theater parallax (dried abalone/scallop jars, red/gold plaques), Peeking-cat shutter (`貓店長當值`), Sticker-Bombed (`燕窩鮑參`, `斤両十足`) | **Foam crates** + cardboard spikes (`生猛鮮貨!!`), wicker baskets, red plastic stools | Modern chain promo stickers, glowing electronics tickers, inflatable tube men |
| **`hollywood_displays`** (Antiques, art gallery, tea, ceramics, incense) | **Roll-Up Shutter Gags** (`老闆中咗六合彩`, `貓店長`), Shadow-puppet (wobbling Ming vase + cat knocking jar), Paper-Theater parallax (calligraphy & porcelain cutouts), Wry minimal stickers (`真古董!(應該係)`) | Wooden crates (`秘製古玩箱 請勿大力搖!`), vintage stool | Barber poles, inflatable tube men, fluorescent `$10/3件` starbursts, LED tickers |
| **`exchange` / `pawn`** (Money changer, pawn shop) | Shadow-puppet (cash-counter banknote fountain + glowing LED rate board), Heavy grille / shutter gags (`恕不找贖`), Crisp rate-board window | Compact wall-mounted LED rate ticker only (keep entrance clean & secure) | Sidewalk merchandise piles, stools, inflatable tube men |
| **`retail`** (Optical, electronics, tailor, jewellery, salon) | Sticker-Bombed (electronics/optical promos), Paper-Theater parallax (watches/glasses/suits), Shadow-puppet (tailor mannequin / giant glasses) | LED ticker (`爆Mon維修`), A-frame board, **Spinning Barber Pole (salon ONLY!)**, inflatable tube man (electronics/promo ONLY) | Food steam, roast ducks, seafood crates, toilet-paper towers |

---

## Street Composition & Rhythm Rules

When populating a multi-bay street frontage (e.g., 4–8 bays along Des Voeux Rd, Queen's Rd, Wing Lok St, or Hollywood Rd):

1. **No Twin Neighbors:** Never assign the exact same primary window treatment to two adjacent bays.
2. **Distribution (owner decision, 2026-12-21; replaces the old fixed mix per 4 bays):** follow section 5 of [the per-block guideline](../../../docs/CITY_BLOCK_GUIDELINE.md).
   - Evidence decides where shops, lobbies, blank walls, signs and awnings are. Never add a shop to fill the mix.
   - Spread the four window treatments evenly across the real shops of a street.
   - **Sidewalk props:** only where photos show goods or signs outside that shop, or elsewhere on the same street when the shop has no clear photo (record it as invented). Real street props first: stacked cartons, white sacks, hand trolleys, goods displays.
   - **Jokes and kinetic gimmicks** are occasional accents: **1–2 kinetic extras max per block**, never over a shop name.
3. **Triangle Budget Targets:**
   - Flat/Parallax/Shutter bay (with simple 2-box awning): **`14–26 tris/bay`**
   - Bay with Sidewalk Spillover props: **`60–110 tris/bay`**
   - Hero bay with LED Ticker + low-poly (`radial_segments = 8, rings = 0`) Mascot/Tube Man: **`110–180 tris/bay`** (verified Best-Of Mix: Antique `76`, Café `138`, Pharmacy `108`, Convenience `150` → **`118 tris/bay` average**)
   - **Whole-block average target:** **`<= 150 tris/bay`** (a **>97.5% reduction** vs the 5,684 tris/bay recessed-interior baseline).

---

## Typography, Glyph Safety & Trademark Rules

1. **Trademark safety (Zero Exceptions):** Follow `docs/BRAND_ALTERNATIVES.md` (`docs/brand_alternatives.csv`) for all chains and `tools/source/city/facades/hk_brands.json` for generic local businesses. Keep public street names real.
2. **Traditional Hong Kong Chinese Fonts (macOS PIL):**
   - Sans / Bold signage: `/System/Library/Fonts/STHeiti Medium.ttc` (index `0`)
   - Classic Serif / Heritage: `/System/Library/Fonts/Supplemental/Songti.ttc` (index `2` — **never** index `0`, which is Simplified Chinese)
   - Rounded / Cafe: `/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc` (index `0` or `1`)
   - English / Numbers: `/System/Library/Fonts/Helvetica.ttc` (index `1`)
3. **Zero Tofu Boxes (`□`) Rule:** Never pass emoji or symbols unsupported by STHeiti/Helvetica (`❄`, `⚠`, `→`, `←`, `🐎`, `🐱`) into PIL `draw.text()`. Draw simple PIL shapes or use safe punctuation (`>>`, `<<`, `!!`, `★`, `•`) instead.
4. **Texel Density:** Render ground-floor shopfront textures at **`>= 16–32 px/m`** (or dedicated `1024×540` per 5 m bay for hero/parallax/sticker sheets) so Cantonese punchlines stay sharp from bus-eye view.

---

## Step-by-Step Authoring & Verification Procedure

1. **Classify Each Bay's `shop_kind`:** Read the building's facade spec (`tools/source/city/facades/<BID>.json`) and resolve each ground-floor bay's trademark-safe brand + `shop_kind`.
2. **Assign the looks** (shops, lobbies and blank walls are already fixed by evidence; see the distribution rule above): Pick a non-repeating sequence of primary treatments (Shutter / Shadow-Puppet / Parallax / Sticker) and trade-valid spillover/kinetic accents strictly from the `shop_kind` table above.
3. **Generate Textures & Materials:**
   - Generate crisp Traditional Chinese + English albedo/emissive/roughness textures (checking for zero missing glyphs).
   - For Parallax bays, emit `back`, `mid` (RGBA with thick white die-cut cutout borders), and `front` (RGBA glass frame + decals + sheen) textures and bind `references/paper_theater_parallax.gdshader`.
   - For Exterior Spillover & Kinetic props, keep all meshes strictly non-colliding, raycast-clipped clear of road carriageways, and positioned so awning mascots sit clear of fascia sign lettering.
4. **3D Godot QA Pass (Mandatory Before Porting/Commit):**
   - Render both **Day** and **Night** from **two opposite bus-approach angles** (Left Approach + Right Approach) in Godot 4.6 Forward+.
   - Verify all items in the QA Checklist below visually on the rendered frames.

---

## QA Checklist

- [ ] **Zero carved interior rooms & zero default cylinder bloat:** Every bay uses flat 2-tri glazing/shutter/parallax quads; all `CylinderMesh` props explicitly set `radial_segments = 8, rings = 0` (`cap_bottom = false` where hidden); measured average shopfront budget is `<= 150 tris/bay` with hard ceiling `<= 220 tris/bay` on hero gimmick bays.
- [ ] **Strict `shop_kind` fit:** Every sticker, silhouette, parallax cutout, spillover prop, and mascot authentically matches its store's trade.
- [ ] **Zero missing glyphs (`□`):** Every Traditional Chinese character and punctuation mark renders crisply with no tofu boxes.
- [ ] **Parallax verified from both angles:** Left vs Right bus-approach renders confirm smooth depth shift on Paper-Theater bays with zero edge tearing.
- [ ] **No sign occlusion or road intrusion:** Awning mascots and LED tickers sit clear of fascia text; sidewalk spillover stays strictly non-colliding and clear of kerbs.
- [ ] **Day & Night readability:** Night glow highlights Shadow-Puppet bays, Parallax interiors, Peeking Shop-Cat gaps, and LED tickers without blowing out; Day shots stay vivid and crisp.
- [ ] **100% trademark-safe:** Zero real commercial/chain trademarks appear anywhere on fascias, stickers, A-frames, or tickers.
