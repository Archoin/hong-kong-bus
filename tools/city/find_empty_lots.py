#!/usr/bin/env python3
"""Find empty lots: land inside a street block with no road, no pavement and no surveyed building.

The survey leaves nothing where a building was pulled down, so the game shows a hole. The older rule
(facades/prepare_block_extras.py) only filled lots that OpenStreetMap still draws a building on.
This one looks at the ground itself:

  lot = tile area - Highways Department road and pavement polygons - surveyed building footprints,
        opened by 2 m (light wells and back lanes go), at least 150 m2, with 5 m or more on a pavement or road.

OpenStreetMap then sorts them: construction / open space (park, playground, pitch, garden) / street (a road the
road polygons leave out: a surface gap for stage 1) / unknown. Tram tracks that stage 1 already paved are skipped.
An unknown lot is a question, not a building site: many are podium gardens, yards and slopes. Decide it from
Mapillary photos, or a Street View yes/no look, and record it in tools/source/city/sites/<block>.json.
A lot belongs to the block that holds its middle.

usage: find_empty_lots.py block_i_j [...]   or --all     [--json out.json]"""
import argparse, json, math, sys, xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts
from placements import manifest  # noqa: E402
OLAT, OLON, XM, ZM = 22.2858, 114.1515, 103004.8115745915, 111320.0
MARGIN, OPEN, MIN_AREA, MIN_FRONT = 80.0, 2.0, 150.0, 5.0
world = lambda lon, lat, *_: ((lon - OLON) * XM, -(lat - OLAT) * ZM)
polys = lambda g: [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
GF = GroundFacts()


@lru_cache(None)
def pavement():
    d = json.loads((ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson").read_text())
    g = [shapely.transform(shape(f["geometry"]), lambda a: np.c_[(a[:, 0] - OLON) * XM, -(a[:, 1] - OLAT) * ZM]).buffer(0) for f in d["features"] if f.get("geometry") and f["properties"].get("LVL") in (0, None)]
    return g, STRtree(g)


@lru_cache(None)
def buildings():
    ids, g = [], []
    for f in sorted((ROOT / "tools/source/city/blocks").glob("block_*.json")):
        for r in manifest(f.stem)["buildings"]:
            if r.get("footprint_geometry"):
                ids.append(r["id"]); g.append(shape(r["footprint_geometry"]).buffer(0))
    return ids, g, STRtree(g)


@lru_cache(None)
def osm_areas():
    """[(kind, tag, polygon)] of closed ways that say what an empty lot is."""
    out, seen = [], set()
    for f in (ROOT / "tools/map_source/sheung_wan.osm", ROOT / "tools/map_source/osm_raw/north_shore.osm"):
        if not f.exists() or f.stat().st_size < 1000:
            continue
        r = ET.parse(f).getroot()
        nd = {n.get("id"): world(float(n.get("lon")), float(n.get("lat"))) for n in r.iter("node") if n.get("lon")}
        for w in r.iter("way"):
            t = {x.get("k"): x.get("v") for x in w.iter("tag")}
            kind = ("construction" if t.get("landuse") == "construction" or t.get("building") == "construction" else
                    "open_space" if t.get("leisure") in ("park", "playground", "garden", "pitch", "track", "recreation_ground", "dog_park") or
                    t.get("landuse") in ("grass", "recreation_ground", "flowerbed", "forest") else None)
            ref = [n.get("ref") for n in w.iter("nd")]
            if not kind or w.get("id") in seen or len(ref) < 4 or ref[0] != ref[-1] or any(k not in nd for k in ref):
                continue
            seen.add(w.get("id"))
            out.append((kind, f'way/{w.get("id")} ' + (t.get("name") or t.get("landuse") or t.get("leisure") or ""), Polygon([nd[k] for k in ref]).buffer(0)))
    return out


@lru_cache(None)
def streets():
    d = json.loads((ROOT / "assets/map_data/district.json").read_text())
    e = [(e.get("name") or "unnamed", LineString([e["a"][::2], e["b"][::2]])) for e in d["edges"] if e["a"] != e["b"]]
    return [n for n, _ in e], [g for _, g in e], STRtree([g for _, g in e])


def paved(p):
    """Share of the lot that stage 1 already built as road, pavement or lane (tram tracks are in no polygon)."""
    x0, z0, x1, z1 = p.bounds
    X, Z = np.meshgrid(np.arange(x0, x1, 1.0) + 0.5, np.arange(z0, z1, 1.0) + 0.5)
    X, Z = X.ravel(), Z.ravel(); m = shapely.contains_xy(p, X, Z)
    return float(np.isin(GF.cls(X[m], Z[m]), (1, 2, 6, 7)).mean()) if m.any() else 0.0


def lots(block):
    i, j = (int(v) for v in block.split("_")[1:])
    tile = box(i * 100, j * 100, i * 100 + 100, j * 100 + 100)
    win = tile.buffer(MARGIN, join_style=2)
    pg, pt = pavement(); ids, bg, bt = buildings()
    pav = unary_union([pg[k] for k in pt.query(win)])
    near = [bg[k] for k in bt.query(win)]
    free = win.difference(pav).difference(unary_union(near).buffer(0.3) if near else Polygon())
    free = free.buffer(-OPEN / 2, join_style=2).buffer(OPEN / 2, join_style=2)
    out = []
    for p in polys(free):
        c = p.centroid if p.contains(p.centroid) else p.representative_point()
        if p.area < MIN_AREA or not tile.contains(c):
            continue
        open_end = p.intersects(win.exterior)        # runs out of the window: a park, a slope or the sea
        front = p.exterior.intersection(pav.buffer(0.6)).length
        if front < MIN_FRONT:
            continue
        if paved(p) > 0.4:
            continue
        tags, kind = [], "unknown"
        sn, sg, st = streets()
        run = {}
        for k in st.query(p):
            run[sn[k]] = run.get(sn[k], 0) + sg[k].intersection(p).length
        run = {k: v for k, v in run.items() if v > 15}
        for k, tag, g in osm_areas():
            a = g.intersection(p).area / p.area
            if a > 0.25:
                tags.append(f"{k} {a:.0%} {tag}".strip()); kind = k if kind == "unknown" or k == "construction" else kind
        if kind == "unknown" and run:        # a street the road polygons leave out: a surface gap, not a lot
            kind = "street"; tags += [f"{v:.0f} m of {k} runs through it" for k, v in run.items()]
        p = p.simplify(0.15)
        out.append({"lot": f"L{round(c.x)}_{round(c.y)}", "area_m2": round(p.area), "frontage_m": round(front, 1), "kind": kind, "osm": tags,
                    "runs_out_of_window": open_end, "centre": [round(c.x, 1), round(c.y, 1)], "ring": [[round(x, 2), round(z, 2)] for x, z in p.exterior.coords]})
    return sorted(out, key=lambda r: -r["area_m2"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="*"); ap.add_argument("--all", action="store_true"); ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    names = [f.stem for f in sorted((ROOT / "tools/source/city/blocks").glob("block_*.json"))] if a.all else a.blocks
    res = {b: lots(b) for b in names}
    for b, L in res.items():
        site = ROOT / f"tools/source/city/sites/{b}.json"
        done = {s["lot"] for s in json.loads(site.read_text())["lots"]} if site.exists() else set()
        for r in L if not a.all else []:
            print(f'{b} {r["lot"]:12s} {r["area_m2"]:5d} m2  frontage {r["frontage_m"]:5.1f} m  {r["kind"]:12s} {"decided" if r["lot"] in done else "TO DECIDE" if r["kind"] != "open_space" else "-"}  {"; ".join(r["osm"])}{"  (runs out of the window)" if r["runs_out_of_window"] else ""}')
    n = [r for L in res.values() for r in L]
    print(f'{len(res)} blocks, {len(n)} empty lots: ' + ", ".join(f'{sum(r["kind"] == k for r in n)} {k}' for k in ("construction", "open_space", "street", "unknown")))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n")
