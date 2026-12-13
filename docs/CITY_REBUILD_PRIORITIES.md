# City Rebuild Priorities — General Guideline

**Status:** Active general guideline (source sheet: [city_rebuild_priorities.csv](city_rebuild_priorities.csv)).  
**Scope:** Applies across all Hong Kong city reconstruction, block polishing, street-level prop authoring, and world-building work (alongside [CITY_BUILD_GUIDE.md](CITY_BUILD_GUIDE.md) and [CITY_GEOMETRY_GUIDE.md](CITY_GEOMETRY_GUIDE.md)).

## How to Use These Priorities

- **Sequence work from P1 → P2 → P3.** Establish P1 accuracy and road/street readability first before investing time in P2 polish or P3 ambient detail.
- **Protect P1 budgets.** Never sacrifice P1 reconstruction accuracy, road/signage legibility, or frame-time headroom for P2/P3 additions.
- **Scale detail gracefully.** When optimizing draw calls, triangles, or authoring time, trim or defer P3 items first, then P2 items.
- **Keep the CSV and this guide in sync.** Update both [city_rebuild_priorities.csv](city_rebuild_priorities.csv) and this file if priorities change.

---

## P1 — Core (Must-Have)

Foundational city fidelity, drivable road network, street-level identity, minibus infrastructure, and horizon framing:

- Landmark reconstruction accuracy (95%+)
- Regular building reconstruction accuracy (75%+)
- Roads
- Streetview, storefronts, signs, and neon lights
- Road markings and restricted zones (double/single yellow lines, yellow box junctions, lane arrows)
- Minibus stands & Public Transport Interchanges (PTIs)
- Overhead directional gantries & bilingual street signs
- Tunnels and major flyovers
- Other vehicles (low traffic: taxis, double-decker buses, vans)
- Hills & terrain blockout (low-poly gradients & horizon backdrop)

## P2 — Secondary (Polish & Atmosphere)

Surrounding transit/pedestrian corridors, signature Hong Kong street fixtures, waterfront, and atmospheric finish:

- Highways
- Pedestrian zones
- Pedestrian bridges (dense districts)
- Trees and plants near streets
- Street lamps
- The harbor and sea
- Sidewalk guardrails & street furniture (railings, orange rubbish bins, bus shelters, roadwork barriers)
- MTR station entrances
- Tram tracks and overhead wires
- Weather, lighting, and wet-road reflections

## P3 — Nice-to-Have (Late Detail)

Living ambience, dense environmental detail, and extra clutter to add once P1/P2 targets are solid (and first to simplify or defer under performance constraints):

- Pedestrians (half-transparent)
- Traffic signals
- Forests
- Hills (detailed)
- Harbor vessels (Star Ferries, barges, small boats)
- Urban facade clutter (window AC units, bamboo scaffolding, market stalls / dai pai dongs)
- Double-parked delivery vans
