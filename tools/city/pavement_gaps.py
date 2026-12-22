#!/usr/bin/env python3
"""Places along a road edge where the pavement breaks off for 2 to 15 m and the official map shows nothing.

The Highways Department polygons and the survey say where a gap is and how wide the pavement beside it is; a photo only
answers one question: what is here? Answers and outlines are kept in tools/source/city/pavement_gaps.json. The ground builder
fills the outline as footway for "pavement" and as a dropped-kerb crossing for "car entrance" (ground_tiles.gap_fills).
Every other answer ("road", "stairs", "planter", "crossing", "unclear") builds nothing. "build": false, with the reason in "note", keeps a gap open although the photo shows pavement.

  pavement_gaps.py find <block> ...     add the gaps of these blocks to the file (answers already given are kept)
  pavement_gaps.py photos [<id> ...]    two Street View pictures and a map for every gap without an answer
  pavement_gaps.py pairs                same-camera list for every filled gap, for capture_matched_streetview.gd
  pavement_gaps.py list
"""
import argparse, collections, json, math, sys, urllib.parse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/facades")]
import build_csdi_roads as R
import find_empty_lots as E
import stair_pavements as P
from ground_facts import GroundFacts

FILE = ROOT / "tools/source/city/pavement_gaps.json"
SHEETS = ROOT / "captures/pavement_gaps"
GAP = (2, 15)      # m of road edge without pavement, with pavement on both sides
NEAR, REACH = 1.0, 8.0   # m from the road edge within which pavement counts, and how far its width is measured
WALL = 0.6         # m, survey step beside the road from which the ground there is a wall or a drop, not a pavement
HOLE = 30.0        # m2, a bare patch closed in on all sides is filled whole
FILLS = ("pavement", "car entrance")
_G = None


def load():
    return json.loads(FILE.read_text()) if FILE.exists() else {"source": "gaps between Highways Department pavement polygons along the road edge; answers from Street View, yes or no only", "gaps": []}


def save(d):
    FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def _init():
    global _G
    _G = (R.polystore(), *E.buildings())


def gaps(b):
    """Every gap of one block: what the map shows behind it, and the strip that would close it (as wide as the pavement at its two ends)."""
    if _G is None: _init()
    S, _, g, tree = _G; out = []
    x0, z0 = (100 * int(v) for v in b.split("_")[1:]); tile = box(x0, z0, x0 + 100, z0 + 100); area = tile.buffer(15)
    by = collections.defaultdict(list); [by[f["role"]].append(f["poly"]) for f in S.resolve(S.query(area))]; cw = unary_union(by[1]).intersection(area)
    if cw.is_empty: return out
    fw, lane, ru = (unary_union(by[k]) for k in (2, 6, 7)); bd = unary_union([g[i] for i in tree.query(area)]); mapped = unary_union([cw, fw, lane, ru, *R.tram_fill_in(area)])
    holes = [h for h in R._polys(tile.buffer(15).difference(mapped.buffer(.02))) if h.area < HOLE and not h.intersects(area.exterior)]
    paver = lambda q: next((S.items[k]["paver"] for k in sorted(S.tree.query(q.buffer(12), predicate="intersects"), key=lambda k: S.items[k]["geom"].distance(q)) if R.ROLE[S.items[k]["ft"]] == 2), "")
    for p, ring in [(p, r) for p in getattr(cw, "geoms", [cw]) if p.geom_type == "Polygon" for r in (p.exterior, *p.interiors)]:
        n = int(ring.length)
        if n < 4: continue
        t = np.arange(n) + .5; a, c = (shapely.get_coordinates(shapely.line_interpolate_point(ring, t + s)) for s in (-.3, .3)); d = c - a; d /= np.maximum(np.hypot(*d.T)[:, None], 1e-6)
        m = (a + c) / 2; N = np.c_[-d[:, 1], d[:, 0]]; N[shapely.contains_xy(p, *(m + N * .15).T)] *= -1; inside = shapely.contains_xy(tile, *m.T)
        q = m[:, None] + N[:, None] * np.arange(.25, REACH, .25)[None, :, None]; f = shapely.contains_xy(fw, q[..., 0], q[..., 1]); has = f[:, :int(NEAR / .25)].any(1)
        w = np.array([0 if not h else (len(r) - np.argmax(r) if r[np.argmax(r):].all() else np.argmin(r[np.argmax(r):])) * .25 for h, r in zip(has, f)]); k = np.flatnonzero(has)
        for i, j in zip(k, k[1:]):
            mi = (i + j) // 2
            if not (GAP[0] <= j - i - 1 <= GAP[1] and inside[mi]): continue
            pt = Point(q[mi, 3]); what = "lane" if lane.distance(pt) < .6 else "car entrance" if ru.distance(pt) < .6 else "building" if bd.contains(pt) else "road" if cw.distance(pt) < .3 else "nothing mapped"
            ends = [float(np.median(v[h])) for v, h in ((w[max(0, i - 3):i + 1], has[max(0, i - 3):i + 1]), (w[j:j + 4], has[j:j + 4]))]
            s = np.arange(i, j + 1); ww = np.interp(s, [i, j], ends)[:, None]
            hole = next((h for h in holes if h.distance(pt) < .3), None)      # closed in by road and pavement, like the tip of an island
            strip = hole if hole is not None else Polygon(np.r_[m[s] - N[s] * .3, (m[s] + N[s] * ww)[::-1]]).buffer(0).difference(mapped).buffer(-.05).buffer(.05)
            out.append({"block": b, "map": what, "length_m": int(j - i - 1), "width_m": ends, "at": np.round(m[mi], 1).tolist(), "out": np.round(N[mi], 3).tolist(), "in_building_m2": round(strip.intersection(bd).area, 1),
                        "outline": [o for p in R._polys(strip) if p.area >= .3 for o in trim(np.round(shapely.get_coordinates(p.exterior), 2).tolist(), cw)], "paver": paver(pt)})
    return out


def trim(outline, road):
    """The part of a strip that lies level with the road beside it: cut where the survey stands or falls away like a wall."""
    P = Polygon(outline); x0, z0, x1, z1 = P.bounds; V = R.SurveyRaster((x0 - 6, z0 - 6, x1 + 6, z1 + 6), res=.25)
    X, Z = (q.ravel() for q in np.meshgrid(np.arange(x0 - .5, x1 + .5, .25), np.arange(z0 - .5, z1 + .5, .25))); m = shapely.contains_xy(P.buffer(.3), X, Z); X, Z = X[m], Z[m]
    edge = shapely.get_coordinates(shapely.line_interpolate_point(shapely.shortest_line(shapely.points(X, Z), road.buffer(-.5)), 1, normalized=True))
    bad = np.abs(V.sample(X, Z) - V.sample(*edge.T)) > WALL
    if not bad.any(): return [outline]
    cut = P.difference(unary_union(shapely.box(X[bad] - .125, Z[bad] - .125, X[bad] + .125, Z[bad] + .125)).buffer(.35).simplify(.2)).buffer(-.2).buffer(.2)
    return [np.round(shapely.get_coordinates(p.exterior), 2).tolist() for p in R._polys(cut) if p.area >= 1]


def find(blocks):
    d = load(); n = 0
    with ProcessPoolExecutor(8, initializer=_init) as ex: got = [g for r in ex.map(gaps, blocks) for g in r if g["map"] == "nothing mapped"]
    for g in got:
        if any(math.dist(g["at"], o["at"]) < 2 for o in d["gaps"]): continue
        n += 1; k = sum(o["block"] == g["block"] for o in d["gaps"]) + 1; d["gaps"].append({"id": f"{g['block']} G{k:02d}", **g, "answer": None, "seen": ""})
    save(d); print(f"{len(got)} unmapped gaps in {len(blocks)} blocks, {n} new, {sum(g['answer'] is None for g in d['gaps'])} without an answer")


def _stretch(g, gf):
    c = np.array(g["at"]) + np.array(g["out"]) * max(.5, sum(g["width_m"]) / 4)
    return {"center": [c[0], float(gf.height([c[0]], [c[1]])[0]), c[1]], "uphill": g["out"], "length_m": 4.0}


def _pictures(g, fov, size, name):
    """[(file, panorama data, position, heading, pitch, distance)] of the two best panoramas."""
    import block_sv_compare as S
    gf = GroundFacts(); key = S.key(); r = _stretch(g, gf); db = ROOT / "tools/source/city/streetview_db/gaps"; db.mkdir(parents=True, exist_ok=True); out = []
    for m, q, al, D in P.panos(r, S, key):
        v = np.array([r["center"][0], r["center"][2]]) - q; gy = float(gf.height([q[0]], [q[1]])[0]); hd = round(math.degrees(math.atan2(v[0], -v[1])) % 360, 1); pt = round(min(10, max(-35, math.degrees(math.atan2(r["center"][1] + .3 - gy - S.EYE, D)))), 1)
        f = db / f"{name}_{g['id'].replace(' ', '_')}_{m['pano_id'][-6:]}_{hd:.0f}_{pt:.0f}.jpg"
        if not f.exists():
            f.write_bytes(S.get(S.API + "?" + urllib.parse.urlencode({"size": size, "pano": m["pano_id"], "heading": hd, "pitch": pt, "fov": fov, "return_error_code": "true", "key": key}), binary=True))
        out.append((f, m, q, hd, pt, D, gy))
    return out


def _map(g, px=480, half=14.0):
    """Plan, north up: road grey, pavement tan, car entrance yellow, buildings brown, gap red, cameras blue."""
    from PIL import Image, ImageDraw
    c = np.array(g["at"]); area = box(*(c - half), *(c + half)); im = Image.new("RGB", (px, px), (238, 238, 232)); dr = ImageDraw.Draw(im); T = lambda p: [tuple((np.array(q) - c + half) * px / half / 2) for q in p]
    S, _, bg, tree = _G
    for col, geoms in ([((150, 130, 120), [bg[i] for i in tree.query(area)])] + [({1: (110, 114, 122), 2: (222, 190, 150), 7: (240, 214, 90), 6: (170, 200, 170)}[f["role"]], [f["poly"]]) for f in sorted(S.resolve(S.query(area)), key=lambda f: f["role"])]):
        for p in geoms:
            for q in R._polys(p.intersection(area)): dr.polygon(T(q.exterior.coords), fill=col)
    for o in g["outline"]: dr.line(T(o), fill=(220, 20, 20), width=3)
    return im, dr, T


def photos(ids):
    from PIL import Image, ImageDraw
    _init(); d = load(); todo = [g for g in d["gaps"] if (g["id"] in ids if ids else not g["answer"])]
    with ThreadPoolExecutor(6) as ex: got = list(ex.map(lambda g: _pictures(g, 80, "640x480", "look"), todo))
    SHEETS.mkdir(parents=True, exist_ok=True); [p.unlink() for p in SHEETS.glob("sheet_*.jpg")]
    for k in range(0, len(todo), 4):
        part = list(zip(todo, got))[k:k + 4]; sh = Image.new("RGB", (1764, 502 * len(part))); dr = ImageDraw.Draw(sh)
        for y, (g, pics) in enumerate(part):
            im, md, T = _map(g); dr.text((4, 502 * y + 5), f"{g['id']}  {g['length_m']} m long, pavement {g['width_m'][0]:.1f} / {g['width_m'][1]:.1f} m wide at the ends", fill="yellow")
            for x, (f, m, q, hd, pt, D, _) in enumerate(pics):
                xy = T([q])[0]; md.ellipse([xy[0] - 5, xy[1] - 5, xy[0] + 5, xy[1] + 5], fill=(40, 80, 220)); md.line([xy, T([g["at"]])[0]], fill=(40, 80, 220)); md.text((xy[0] + 7, xy[1] - 5), "AB"[x], fill=(20, 40, 160))
                sh.paste(Image.open(f).convert("RGB"), (482 + 642 * x, 502 * y + 20)); dr.text((486 + 642 * x, 502 * y + 5), f"{'AB'[x]}  {D:.0f} m away, {m.get('date', '')}", fill="yellow")
            sh.paste(im, (0, 502 * y + 20)); g["photo"] = [{"date": m.get("date", ""), "metres": round(D, 1)} for _, m, _, _, _, D, _ in pics] or None
        sh.save(SHEETS / f"sheet_{k // 4 + 1:02d}.jpg", quality=88)
    save(d); print(f"{len(todo)} gaps, {sum(not p for p in got)} without a photo, sheets in {SHEETS.relative_to(ROOT)}")


def pairs():
    import block_sv_compare as S
    d = load(); fov = 60; todo = [g for g in d["gaps"] if g["answer"] in FILLS and g["outline"] and g.get("build", True)]; by = collections.defaultdict(list)
    with ThreadPoolExecutor(6) as ex: got = list(ex.map(lambda g: _pictures(g, round(S.fov_h(fov), 1), f"{S.W}x{S.H}", "pair"), todo))
    for g, pics in zip(todo, got):
        for k, (f, m, q, hd, pt, D, gy) in enumerate(pics):
            by[g["block"]].append({"id": f"{g['id'].split()[1]}_{'ab'[k]}", "label": g["id"], "lat": m["location"]["lat"], "lon": m["location"]["lng"], "heading": hd, "pitch": pt, "fov": fov, "eye_height_m": S.EYE, "ground_y": round(gy, 2), "ref_image": str(f.relative_to(ROOT)), "kind": "street view match", "hour": 14.5, "capture_date": m.get("date", "")})
    for b, shots in by.items():
        out = P.SHEETS / b; out.mkdir(parents=True, exist_ok=True); (out / "shots_gaps.json").write_text(json.dumps({"block": b, "origin_latlon": [S.OLAT, S.OLON], "shots": shots}, indent=1))
    print(f"{len(todo)} filled gaps, {sum(map(len, by.values()))} cameras; blocks: {' '.join(by)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("find", "photos", "pairs", "list")); ap.add_argument("names", nargs="*"); a = ap.parse_args()
    if a.what == "find": find(a.names)
    elif a.what == "photos": photos(set(a.names))
    elif a.what == "pairs": pairs()
    else: [print(f"{g['id']:18} {g['length_m']:2d} m  {g['answer'] or 'NO ANSWER':12} {g['seen']}") for g in load()["gaps"]]


if __name__ == "__main__":
    main()
