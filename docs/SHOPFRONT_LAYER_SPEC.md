# Shopfront and sign layers (L2, L3, L4): what to build

**Status:** pilot on `block_-7_-3`, December 2026. Rules: [per-block guideline](CITY_BLOCK_GUIDELINE.md) sections 2 and 5, decision 6.

## Input

- `tools/source/city/frontage/<block>.json`: the census. Per street side (`<building>:<side>`), bays in metres along the socket's axis, each `shop`, `lobby`, `stair`, `wall` or `garage`, with trade, sign, awning, blade sign, goods, evidence and confidence. **Never add, move, widen or drop a bay.**
- `assets/city/frontage/<block>_sockets.json`: where each side is in the world (origin, axis, outward normal, pavement height, kerb distance).
- `tools/source/city/facades/hk_brands.json` and `docs/BRAND_ALTERNATIVES.md`: fictional names. Real names in photos are never copied, in either script.

## Output

- `tools/city/build_frontage.py <block> [--out DIR]` writes `assets/city/frontage/<block>_shops.glb` (fronts, awnings, doors, goods) and `<block>_signs.glb` (fascia boards, blade signs), with their texture sheets beside them, and adds both paths to the block's entry in `assets/city/city_index.json`. Same input, same output, byte for byte.
- `tools/city/check_frontage.py <block> [--dir DIR]`: the checks below, exit code 1 on failure.

## Look

- **No modelled interiors.** A front is a flat panel 3 to 6 cm in front of the wall, with a thin frame and a plinth. Depth comes from the artwork and the parallax style.
- Four window styles: `sticker` (posters and price tags on lit glass), `shadow` (warm frosted glass with silhouettes), `parallax` (two-layer paper theatre), `display` (open front with stacked goods, the usual look of dried seafood and herbal shops). The first three come from the [shopfront skill](../.agents/skills/hk-comical-shopfronts/SKILL.md); `display` is what the 2017 photos show most. Spread them evenly; neighbours never share one; open-fronted trades prefer `display` where that rule allows.
- Every shop also has a **closed look**: a roller shutter, some with a shutter joke from the skill. The clock switches between them: opening hours by trade with a small fixed offset per shop. A shop marked `shutter: true` in the census was closed when photographed; it still opens by the clock.
- Trades must read at a glance from a bus: jars, dried fish and red price cards for dried seafood; drawers and scales for herbs; rate boards for money changers; wall clocks for the clock shop; washing machines for the laundry, and so on. Crisp Traditional Chinese lettering, no missing glyphs, no grime.
- Fascia boards: a shallow box in the census colour with large characters, Chinese first and a smaller English line, sized to the board. Gold on brown wood, red on white, white on red, gold on dark green all appear in the photos. Blade signs hang from a bracket, square to the wall.
- Awnings: a sloping canvas with a valance, striped if the census says so.
- Goods: low models outside the shops that the census lists: stacked cartons, white sacks, glass jars on a table, wooden ladders, a green flat hand trolley.
- `lobby`: glass doors in a stone or metal surround. `stair`: a narrow dark doorway with a metal gate and letter boxes. `garage`: a dark opening with a barrier. `wall`: nothing, except a `detail` (cash machine, stone plaque, poster panel with the project's "Ads to be added" art).
- **Beams and overhangs:** a board never sits behind a surveyed beam, ledge or arcade lintel. It hangs just under it, at least 2.15 m above the pavement, and gets lower if it must. An arcade column may stand in front of up to 35 % of a board; it is listed.
- **Signs must not block each other (owner review, 2026-12-22; to build in pass 2):**
  1. A blade sign hangs at the edge between two shops, never in front of a name board, its own or a neighbour's.
  2. A surveyed blade stands where the real one does. If it falls inside a board, our shop edge is the guess: move the edge to the blade, unless a photo shows the edge.
  3. An awning hangs below the name board, or is left out. It never covers any part of the board from the bus's eye height.
  4. `check_frontage.py` must fail on all three, seen from both driving directions.

  Known faults on 2026-12-22: six surveyed blades hang in front of boards (four in `block_-7_-3`, two in `block_-7_-2`), and `build_frontage.py` hangs every awning above its board (`v_lo` starts from the board's top). Views: 3298416570_S_driveF, 3300616562_S_driveF, 3301216524_E_driveF.
- **Names:** `names_for(block)` gives each block one of four word sets, so touching blocks never share a shop name. Banks are chains and repeat.
- **Draw calls:** one mesh per layer with one surface per material; the node's `parts` list says which triangles belong to which bay.
- **Survey sign boxes:** the survey mesh often holds the real projecting signs and air conditioners as plain boxes fused to the street storey. Don't leave them bare and don't cover a shop name with them. A thin upright box square to the wall becomes a blade sign at the surveyed place and size; a small block becomes an air conditioner. They count before the blade signs in the census, which are only read from photos.
- Night: sign faces and open shop glass glow, and the artwork stays readable: no large area turns white. Closed shops are dark. Day emission is 8 % for signs and about 30 % for open shop glass, because the photos show shop lights on in daytime.
- Artwork fits the trade: no price stickers or cartons in a bank, money changer or property agency.

## Limits

- At most 150 triangles per bay on average, 260 for one bay with goods. At most 4 materials per file. Texture sheets at most 4096 px, fronts at 100 to 130 px per metre, sign lettering at 160 px per metre or more.
- Nothing lower than 2.3 m over the pavement projects more than 1.0 m from the wall, or comes closer than 0.5 m to the kerb. Awnings and signs keep 0.3 m inside the kerb below 6 m. Goods leave at least 1.2 m of pavement clear; if there is no room, leave them out and say so.
- No collision. Hidden beyond about 350 m (goods beyond 120 m).

## Checks

1. Every bay in the census is built, at the census position within 2 cm, and nothing else is.
2. Panels stand in front of the shell wall and not inside it: at a grid of points per panel, no shell surface lies in front of it, and the wall behind is no more than 0.4 m away (list the exceptions; they are survey findings).
3. The clearances above, from the socket's kerb distance and the ground facts.
4. Triangles, materials, texture size and lettering size within the limits.
5. No neighbouring shops share a style; style counts differ by at most two within a street, unless a rule above forces it (say which).
6. Every character drawn exists in its font. No name equals a real shop name in the evidence photos or a rejected name in `docs/BRAND_ALTERNATIVES.md`.
7. Day and night renders from both driving directions, looked at by a person or the reviewing agent.
