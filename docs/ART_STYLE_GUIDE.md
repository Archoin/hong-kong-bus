# Neon Bus: Hong Kong — Art Style Guide

**Status:** Active project art direction (created 15 December 2026)  
**Companion docs:** [AGENTS.md](../AGENTS.md) (Hong Kong reference-first rule), [BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md), [CITY_REBUILD_PRIORITIES.md](CITY_REBUILD_PRIORITIES.md), [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md)

---

## Core Visual Pillar: Clean PBR Hong Kong Exteriors + Comical Stylized Interiors

Our visual identity is an intentional **blend of physically based (PBR) Hong Kong realism outside and playful, comical stylization inside**:

### 1. Exteriors — Accurate, Recognizable Hong Kong
- **Reference-first:** Always verify real Hong Kong buildings, streets, proportions, podium/tower splits, colors, signage placement, and street furniture against Street View, Lands Department 4-side sheets, and real photographs before designing or modeling ([AGENTS.md](../AGENTS.md)).
- **Physical PBR readability:** Rely on crisp architectural silhouette, true-to-life color blocks, and clear physical material contrast (reflective glass, brushed/anodized metal, honed granite, ceramic tile, smooth precast stone, matte concrete) lit by real sunlight, sky reflections, and night neon/street-lamp bounce.
- **Trademark safety:** Keep public street names real; always fictionalize commercial brands, building titles, and shop names using [BRAND_ALTERNATIVES.md](BRAND_ALTERNATIVES.md) (`docs/brand_alternatives.csv`).

### 2. Storefronts & Interiors — Comical, Stylized, Zero-Carved-Geometry
- **Never waste triangle budgets carving 3D interior rooms.**
- **Never pre-render signage text or comical storefront illustrations into the low-res per-block building atlas.** The per-block building atlas (`<= 4096×4096`) is strictly for architectural wall zones, window openings, spandrels, and frames.
- Render all **bilingual signage text and comical storefront art** via dedicated high-resolution signboards / 2-tri shopfront quads (`>= 64–128 px/m` or crisp Godot `Label3D` / shared high-res shopfront textures from [hk-comical-shopfronts](../.agents/skills/hk-comical-shopfronts/SKILL.md): Sticker-Bombed Glass, Shadow-Puppet Frosted Glass, Paper-Theater 2-Layer Parallax, Roll-Up Shutter Gags with Shop Cats, Sidewalk Spillover Bas-Relief, and Kinetic Exterior Gimmicks).
- Storefronts should read immediately at bus driving speed with razor-sharp bilingual Traditional Chinese + English fascias, humorous visual gags, and vivid color — never blurry low-res atlas text or dead empty boxes.

### 3. Textures — Clean, Crisp, Never "Dirty"
- **Clean architectural surfaces only.** Do **not** add grime, rain streaks, rust stains, soot, chipped paint, or noisy photo grunge just to make surfaces look "real".
- Subtle, tidy architectural structure (clean panel joints, crisp tile grids, subtle brushed sheen) is welcome; visual noise and dirt are not.

### 4. The Simplification & Structural Soundness Rule
- **When choosing between oversimplification and overcomplication, always choose oversimplification.**
- **For non-landmark (regular) buildings (75%+ target), structural soundness takes priority over literal reconstruction accuracy.** Clean, solid, plausible architectural geometry beats preserving photogrammetry quirks: prune or suppress floating/dangling survey stubs, overhanging photogrammetry sign boxes, and broken half-pillars from visual meshes (keeping collision hulls invariant), and never let windows or 3D relief overlap or clip into canopies, columns, or setbacks.
- A clean, well-proportioned, readable surface with accurate color and material response always beats noisy, over-detailed, or half-baked micro-geometry/textures.
- If reference evidence for a minor detail is missing, keep it clean and simple rather than inventing clutter.

---

## Locked Art-Direction Decisions

1. **Upper-floor window interiors (offices & residential) — Simple & Stylized:**
   - **Day:** Crisp, clean tinted reflective glass (low roughness + Fresnel sky/city reflections) — no noisy faux-3D room clutter.
   - **Night:** Soft, coherent suite-grouped glow (3–8 contiguous office bays; per-flat residential warmth) with minimal, clean stylized blinds or subtle silhouettes — favoring readability and simplicity over fake 3D ceiling grids.
2. **Close-up material relief — Smooth & Subtle:**
   - Keep architectural materials (`granite_ashlar`, `precast_stone`, `anodized_metal_cassette`, `hk_mosaic_tile`, `painted_concrete`, `plaster`, `curtain_wall_spandrel`, `red_brick`) **smooth and tidy**: light, crisp panel seams and strong roughness/metallic contrast, with **low normal-map bump** (never lumpy or over-embossed close up).
3. **Central commercial podiums vs. retail bays — Reference-Matched Split:**
   - Match real Hong Kong street usage: keep **sleek glass/granite lobbies** where real Central towers have office lobbies, and apply the **comical Best-Of Mix shopfront treatments** (sticker-bombed glass, paper-theater parallax, shutter gags with shop cats, bold bilingual fascias) to actual street-level retail, cafe, and dining bays.
4. **Night lighting mood — Warm Cozy Hong Kong Night:**
   - Favor **warm golden/amber interior glows and vivid HK signage/neon** contrasting against a cool deep-blue night sky (with occasional soft neutral-warm office floors for variety — never harsh clinical all-white fluorescent walls).
5. **QA Review Camera Clarity:**
   - Street-level review passes should be rendered **sharp and clear** (no heavy tilt-shift blur obscuring the target facades) with dynamic street lamps following the camera; reserve Tilt-Shift miniature optics for elevated diorama / PV showcase shots.
