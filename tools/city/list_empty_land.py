#!/usr/bin/env python3
"""List every piece of empty land in the map area once, for docs/EMPTY_LAND.md.

Same idea as find_empty_lots.py (land with no road, pavement or surveyed building), but over the whole area at once, so a
lot that crosses blocks is counted once. Openings under 4 m are dropped, and so are lots under 150 m2, land that stage 1
paved, and tiles without survey. What each lot is comes from tools/source/city/empty_land_review.json: a person or agent
looked at the Lands Department aerial photo and wrote it down. Its "idea" field is for game content and is never touched here.

usage: list_empty_land.py            writes tools/source/city/empty_land.json and docs/EMPTY_LAND.md
       list_empty_land.py --sheets DIR   also writes numbered aerial sheets of the lots nobody has looked at yet"""
import argparse, json, math, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union
import find_empty_lots as F
from find_empty_lots import GF, ROOT, polys
OUT = ROOT / "tools/source/city/empty_land.json"
REVIEW = ROOT / "tools/source/city/empty_land_review.json"
OPEN, MIN_AREA = 4.0, 150.0
KINDS = {"building_site": "Building site", "cleared": "Cleared or vacant land", "car_park": "Car park", "yard": "Yard or works area", "waterfront": "Waterfront", "park": "Park or playground",
         "sports": "Sports ground or pool", "plaza": "Plaza or podium", "slope": "Slope or hillside", "campus": "School, hospital or other grounds", "verge": "Road verge or leftover strip", "gap": "Gap between buildings",
         "building": "Has a building the survey misses", "road": "Road the polygons miss", "sea": "Water", "unclear": "Could not tell"}
PICKS = ("building_site", "cleared", "car_park", "yard", "waterfront", "park", "sports", "plaza")


def osm_names():
    out, seen = [], set()
    for f in (ROOT / "tools/map_source/sheung_wan.osm", ROOT / "tools/map_source/osm_raw/north_shore.osm"):
        r = ET.parse(f).getroot(); nd = {n.get("id"): F.world(float(n.get("lon")), float(n.get("lat"))) for n in r.iter("node") if n.get("lon")}
        for w in r.iter("way"):
            t = {x.get("k"): x.get("v") for x in w.iter("tag")}; ref = [n.get("ref") for n in w.iter("nd")]
            what = next((f"{k}={t[k]}" for k in ("building", "leisure", "amenity", "landuse", "man_made", "natural", "tourism", "place") if k in t), None)
            if w.get("id") in seen or not what or len(ref) < 4 or ref[0] != ref[-1] or any(k not in nd for k in ref): continue
            seen.add(w.get("id")); g = Polygon([nd[k] for k in ref]).buffer(0)
            if 50 < g.area < 4e5: out.append((what, t.get("name:en") or t.get("name") or "", g))
    return out


def find():
    tiles = [tuple(int(v) for v in f.stem.split("_")[1:]) for f in (ROOT / "tools/source/city/blocks").glob("block_*.json")]
    region = unary_union([box(i * 100, j * 100, i * 100 + 100, j * 100 + 100) for i, j in tiles])
    free = region.difference(unary_union(F.pavement()[0])).difference(unary_union(F.buildings()[1]).buffer(0.3))
    free = free.buffer(-OPEN / 2, join_style=2).buffer(OPEN / 2, join_style=2)
    sn, sg, st = F.streets(); named = [k for k, n in enumerate(sn) if n != "unnamed"]; nt = STRtree([sg[k] for k in named])
    N = osm_names(); ot = STRtree([g for *_, g in N])
    D = json.loads((ROOT / "assets/map_data/district.json").read_text()); stops = [(s["name"], s["position"][0], s["position"][2]) for s in D["stops"] + D["roam_stops"]]
    pav = unary_union([p for p in F.pavement()[0]]).buffer(0.6); shapely.prepare(pav)
    out = []
    for p in polys(free):
        if p.area < MIN_AREA: continue
        x0, z0, x1, z1 = p.bounds; s = max(1.0, math.sqrt(p.area / 4000)); X, Z = (a.ravel() for a in np.meshgrid(np.arange(x0, x1, s) + s / 2, np.arange(z0, z1, s) + s / 2))
        m = shapely.contains_xy(p, X, Z); X, Z = X[m], Z[m]
        if not len(X): continue
        c = np.asarray(GF.cls(X, Z)); h = np.asarray(GF.height(X, Z), float); bare = np.isin(c, (0, 8))
        if np.isin(c, (1, 2, 6, 7)).mean() > 0.4 or bare.mean() < 0.4: continue
        gx = np.asarray(GF.height(X + 2, Z), float) - np.asarray(GF.height(X - 2, Z), float); gz = np.asarray(GF.height(X, Z + 2), float) - np.asarray(GF.height(X, Z - 2), float)
        sl = np.hypot(gx, gz) / 4; sl = sl[np.isfinite(sl)]; h = h[np.isfinite(h)]
        run = sum(sg[k].intersection(p).length for k in st.query(p)) * 7 / p.area
        q = p.centroid if p.contains(p.centroid) else p.representative_point()
        tags = sorted(((round(N[k][2].intersection(p).area / p.area, 2), N[k][0], N[k][1]) for k in ot.query(p, predicate="intersects")), reverse=True)
        near = min(stops, key=lambda s: math.hypot(s[1] - q.x, s[2] - q.y))
        out.append({"id": f"E{round(q.x)}_{round(q.y)}", "block": f"block_{math.floor(q.x / 100)}_{math.floor(q.y / 100)}", "area_m2": round(p.area), "frontage_m": round(p.exterior.intersection(pav).length),
                    "flat": round(float((sl < 0.08).mean()), 2) if len(sl) else 0, "rise_m": round(float(np.percentile(h, 95) - np.percentile(h, 5)), 1) if len(h) else 0, "road_share": round(run, 2),
                    "street": sn[named[int(nt.nearest(q))]], "stop": near[0], "stop_m": round(math.hypot(near[1] - q.x, near[2] - q.y)), "centre": [round(q.x, 1), round(q.y, 1)],
                    "lat_lon": [round(F.OLAT - q.y / F.ZM, 6), round(F.OLON + q.x / F.XM, 6)], "osm": [f"{a:.0%} {b} {n}".strip() for a, b, n in tags[:4] if a >= 0.1],
                    "ring": [[round(x, 1), round(z, 1)] for x, z in p.simplify(0.3).exterior.coords]})
    return sorted(out, key=lambda r: (r["centre"][0] // 400, -r["area_m2"]))


def sheets(rows, folder, n=30, px=300):
    from PIL import Image, ImageDraw
    ix = json.loads((ROOT / "assets/city/ortho/ortho_index.json").read_text())["sheets"]; cache = {}
    def crop(x0, z0, w):
        im = Image.new("RGB", (px, px), (40, 40, 60))
        for s in ix:
            o, u, v = s["origin"], s["u_axis"], s["v_axis"]
            if x0 > o[0] + u[0] or x0 + w < o[0] or z0 > o[1] + v[1] or z0 + w < o[1]: continue
            S = cache.setdefault(s["sheet"], Image.open(ROOT / s["texture"].replace("res://", "")).convert("RGB")); W, H = S.size
            a, b = W / u[0], H / v[1]; k = w / px
            t = S.transform((px, px), Image.AFFINE, (a * k, 0, (x0 - o[0]) * a, 0, b * k, (z0 - o[1]) * b), Image.BILINEAR)
            mask = Image.new("L", S.size, 255).transform((px, px), Image.AFFINE, (a * k, 0, (x0 - o[0]) * a, 0, b * k, (z0 - o[1]) * b)); im.paste(t, (0, 0), mask)
        return im
    folder.mkdir(parents=True, exist_ok=True); made = []
    for a in range(0, len(rows), n):
        R = rows[a:a + n]; I = Image.new("RGB", (6 * px, -(-len(R) // 6) * (px + 26))); d = ImageDraw.Draw(I)
        for k, r in enumerate(R):
            P = np.array(r["ring"]); lo, hi = P.min(0), P.max(0); w = max(40.0, float((hi - lo).max()) * 1.35); x0, z0 = (lo + hi) / 2 - w / 2; im = crop(x0, z0, w); v = np.asarray(im, float) / 255; m = max(0.12, float(v[px // 5:-px // 5, px // 5:-px // 5].mean())); im = Image.fromarray((np.clip(v, 0, 1) ** min(1.0, math.log(0.42) / math.log(m)) * 255).astype(np.uint8))  # lift the shadow of the towers
            ImageDraw.Draw(im).line([tuple((q - [x0, z0]) * px / w) for q in P], fill=(255, 40, 40), width=2)
            X, Y = k % 6 * px, k // 6 * (px + 26); I.paste(im, (X, Y + 26)); d.text((X + 3, Y + 1), f'#{a + k} {r["id"]} {r["area_m2"]}m2 flat{r["flat"]:.0%}', fill="white"); d.text((X + 3, Y + 13), (r["osm"][0] if r["osm"] else "-")[:48].encode("latin-1", "replace").decode("latin-1"), fill="yellow")
        f = folder / f"sheet_{a // n:02d}.jpg"; I.save(f, quality=82); made.append(f)
    return made


def worth_a_look(r):
    """Flat, reachable and big enough for something to happen on it."""
    return r["flat"] >= 0.4 and r["area_m2"] >= 300 and r["frontage_m"] >= 5 and r["road_share"] < 0.3


def by_rule(r):
    return ("Mostly road surface" if r["road_share"] >= 0.3 else "Steep: slope or stepped ground" if r["flat"] < 0.4 else "No street access" if r["frontage_m"] < 5 else "Small, under 300 m2")


def doc(rows, rev):
    seen = [(r, rev[r["id"]]) for r in rows if r["id"] in rev]; rest = [r for r in rows if r["id"] not in rev]
    link = lambda r: f'[{r["id"]}](https://www.openstreetmap.org/?mlat={r["lat_lon"][0]}&mlon={r["lat_lon"][1]}#map=19/{r["lat_lon"][0]}/{r["lat_lon"][1]})'
    def table(L):
        return ["| Lot | Block | What is there | Size | Street | Nearest game stop | Idea |", "|---|---|---|---:|---|---|---|"] + [
            f'| {link(r)} | {r["block"][6:]} | {v["note"]} | {r["area_m2"]:,} m² | {r["street"]} | {r["stop"]}, {r["stop_m"]} m | {v.get("idea", "")} |' for r, v in L]
    bus = [q for q in seen if q[1].get("bus_base")]; picks = [q for q in seen if q[1].get("pick")]; miss = [q for q in seen if q[1]["kind"] == "building"]
    o = ["# Empty land: places for game content", "",
         f"Every piece of land in the map area with no road, pavement or surveyed building: {len(rows)} pieces of 150 m² or more. Made by `tools/city/list_empty_land.py`; don't edit the tables here. "
         "Write ideas in the `idea` field of `tools/source/city/empty_land_review.json` and run the script again.", "",
         f"- **{len(seen)}** pieces are flat, reachable from a street and at least 300 m². Each was looked at on the Lands Department aerial photo.",
         f"- **{len(rest)}** are steep, tiny, cut off or mostly road. They are sorted by rule only; nobody has looked at them.", "",
         "**How far to trust it.** The aerial photo may be some years old, and many lots are in the shadow of towers. Names come from OpenStreetMap. Before building on a lot, check it again (photo or Street View yes/no). "
         "Sizes come from the survey; waterfront sizes include some water. No tower cranes on building sites (owner, 2026-12-22).", "",
         "Outlines and coordinates: `tools/source/city/empty_land.json`. Lot names link to the map.", "",
         f"## Room for the player's bus base ({len(bus)})", "", "Decision 8 in [the block guideline](CITY_BLOCK_GUIDELINE.md) is still open. These are bus or coach parks in the photo, or paved ground big enough for one.", ""] + table(sorted(bus, key=lambda q: -q[0]["area_m2"]))
    o += ["", f"## Best places for content ({len(picks)})", "", "Open, flat, easy to recognise, and next to a street.", ""]
    for k in PICKS:
        L = [q for q in picks if q[1]["kind"] == k]
        if L: o += [f"### {KINDS[k]} ({len(L)})", ""] + table(sorted(L, key=lambda q: -q[0]["area_m2"])) + [""]
    o += [f"## Not empty: buildings the survey is missing ({len(miss)})", "", "The survey has no model here, but the map or the photo shows a building. These are holes to fill in pass 1, not places for content.", ""] + table(miss)
    others = [q for q in seen if not q[1].get("pick") and not q[1].get("bus_base") and q[1]["kind"] != "building"]
    o += ["", f"## Everything else that was looked at ({len(others)})", ""]
    for k in KINDS:
        L = [q for q in others if q[1]["kind"] == k]
        if L: o += [f"### {KINDS[k]} ({len(L)})", ""] + table(L) + [""]
    o += [f"## Sorted by rule, not looked at ({len(rest)})", ""]
    for k in ("Steep: slope or stepped ground", "Small, under 300 m2", "No street access", "Mostly road surface"):
        L = sorted((r for r in rest if by_rule(r) == k), key=lambda r: -r["area_m2"])
        if L: o += [f"### {k.replace('m2', 'm²')} ({len(L)})", "", ", ".join(f'{link(r)} {r["area_m2"]:,} m²' for r in L), ""]
    (ROOT / "docs/EMPTY_LAND.md").write_text("\n".join(o).rstrip() + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--sheets", type=Path); ap.add_argument("--doc", action="store_true", help="only rewrite the doc from the last list"); a = ap.parse_args()
    if (a.sheets or a.doc) and OUT.exists(): rows = json.loads(OUT.read_text())      # sheets of the last list
    else: rows = find()
    OUT.write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n")
    rev = json.loads(REVIEW.read_text())["lots"] if REVIEW.exists() else {}
    todo = [r for r in rows if r["id"] not in rev and worth_a_look(r)]; print(len(rows), "pieces of land,", sum(map(worth_a_look, rows)), "worth a look,", len(todo), "of them not looked at")
    if a.sheets: print(*sheets(todo, a.sheets), sep="\n")
    doc(rows, rev)
