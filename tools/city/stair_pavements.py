#!/usr/bin/env python3
"""Which steep pavements are stairs? The survey finds the steep stretches; a person or agent looks at Street View and answers.

The official pavement polygons do not say where a pavement has steps, and the survey is too coarse to tell a step from a
ramp. So the work is split:
  find    steep stretches of footway (more than 1 in 5, 3 m or longer, from the ground facts) -> tools/source/city/stairs/<block>.json
  photos  for each stretch without an answer: Street View from downhill where possible (steps cannot be seen from above),
          with the stretch outlined -> captures/block_review/<block>/stairs/sheet_*.jpg (gitignored)
  (look)  write "answer": "stairs" | "no stairs" | "unclear" and "seen": what the photo shows, by hand
          also by hand, yes or no from the photo: "raised": true when the stair leads to a walkway held above the road by a wall;
          "landing": true when the photo shows a landing part-way up a steep stair; "rails": any of "left", "right" (looking uphill), "centre"
  walkway for raised stairs: how far the raised walkway goes on, from the survey
  pairs   after building: the same-camera Street View and game cameras for the review
  list    what is answered and what the builder will do
build_csdi_roads.py builds steps only where the answer is "stairs". Everything else stays a smooth pavement.

Street View answers yes or no, nothing else: where the stairs are, how long, how wide and how high comes from the survey and
the official polygon. Images are for temporary local inspection: never committed, reused, measured or used for training.

usage: stair_pavements.py find|photos|walkway|list|pairs block_i_j [...]"""
import argparse, json, math, re, sys, urllib.parse, xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/facades")]
import build_csdi_roads as R  # noqa: E402
from find_empty_lots import world  # noqa: E402
from ground_facts import CLS, GroundFacts  # noqa: E402

STAIRS = ROOT / "tools/source/city/stairs"
SHEETS = ROOT / "captures/block_review"
OSM = [ROOT / "tools/map_source/sheung_wan.osm", ROOT / "tools/map_source/osm_raw/north_shore.osm"]
STEEP, MIN_LEN, MIN_RISE, MIN_AREA, RES, REACH = 0.20, 3.0, 0.6, 4.0, 0.5, 40
WIDE, STAIR_W, SECTION, WALL_MIN, DROP, JUMP = 5.0, 3.0, 12.0, 0.25, 0.15, 0.30


def walkway(block):
    """For stairs marked "raised": how far the walkway beyond them stays more than WALL_MIN above the road beside it, from the
    survey -> walkway_m."""
    d = load(block); st = R.polystore()
    for r in d["stretches"]:
        if not r.get("raised") or "walkway_m" in r: continue
        u = np.array(r["uphill"]); t = np.array([-u[1], u[0]]); q = np.array(r["outline"], float); c = np.array([r["center"][0], r["center"][2]]); s1 = ((q - c) @ u).max(); near = Polygon(q).buffer(25); F = st.resolve(st.query(near)); road, foot = (unary_union([f["poly"] for f in F if f["role"] == k]) for k in (1, 2))
        side = np.abs((q - c) @ t).max() + 3; V = R.SurveyRaster((c[0] - 30, c[1] - 30, c[0] + 30, c[1] + 30), res=.25); a = np.arange(-6, 6.01, .25); end, top = 0.0, -1e9
        for s in np.arange(-1, 20, .25):
            p = c + u * (s1 + s) + t * a[:, None]; pt = shapely.points(p); h = V.sample(*p.T); on = shapely.contains(foot, pt) & (abs(a) < side); by = shapely.contains(road, pt) & (shapely.distance(foot, pt) > .5) & (shapely.distance(foot, pt) < 2.5)
            crest = np.percentile(h[on], 85) if on.any() else top
            if s >= 0 and (top - crest > DROP or crest - top > JUMP): break    # it comes down again by itself, or something else stands there
            top = max(top, crest)                                    # the walkway stays level until the road reaches it
            if s >= 0 and (not on.any() or not by.any() or top - np.median(h[by]) < WALL_MIN): break
            end = max(end, s)
        r["walkway_m"] = round(float(end), 2); print(block, r["id"], "raised walkway", r["walkway_m"], "m")
    save(block, d)


def direction(P, slope):
    """Uphill along the pavement. Steps run square across it, so the direction comes from the official shape round the stretch;
    only where that shape is not longer than wide does the slope itself decide."""
    g = unary_union([f["poly"] for f in R.polystore().resolve(R.polystore().query(P.buffer(4))) if f["role"] == 2]).buffer(.01).intersection(P.buffer(4))
    parts = [q for q in shapely.get_parts(g) if q.intersects(P)]
    if parts:
        c = np.array(max(parts, key=lambda q: q.intersection(P).area).minimum_rotated_rectangle.exterior.coords)[:3]; e = np.diff(c, axis=0); n = np.hypot(*e.T); k = int(np.argmax(n)); d = e[k] / n[k]
        if n[k] > 1.3 * n[1 - k] and abs(d @ slope) > .35:
            return d * np.sign(d @ slope)
    return slope


def stretches(block):
    """Connected patches of footway steeper than STEEP whose middle lies in the block, longest first. A stretch is measured on the
    slope itself: direction uphill, length along it, mean width, rise, and how far the surface strays from an even slope."""
    gf = GroundFacts(); i, j = (int(v) for v in block.split("_")[1:])
    X, Z = np.meshgrid(np.arange(100 * i - REACH, 100 * i + 100 + REACH, RES), np.arange(100 * j - REACH, 100 * j + 100 + REACH, RES))
    c = np.asarray(gf.cls(X.ravel(), Z.ravel())).reshape(X.shape); h = np.asarray(gf.height(X.ravel(), Z.ravel()), float).reshape(X.shape)
    core = ndimage.binary_erosion(c == CLS["footway"])          # the outer half metre leans on kerbs and walls
    w = ndimage.uniform_filter(core.astype(float), 3)
    s = np.where(w > .3, ndimage.uniform_filter(np.where(core, h, 0), 3) / np.maximum(w, 1e-6), np.nan)
    g = np.hypot(*np.gradient(s, RES)); steep = ndimage.binary_closing(core & (g > STEEP) & (g < 1.2), iterations=2) & core
    lab, _ = ndimage.label(steep, np.ones((3, 3))); out = []
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        q = lab[sl] == k; x, z, y = X[sl][q], Z[sl][q], h[sl][q]; area = len(x) * RES * RES; cx, cz = x.mean(), z.mean()
        if area < MIN_AREA or not (100 * i <= cx < 100 * i + 100 and 100 * j <= cz < 100 * j + 100):
            continue
        A = np.c_[x - cx, z - cz, np.ones(len(x))]; co = np.linalg.lstsq(A, y, rcond=None)[0]; d = co[:2] / max(np.hypot(*co[:2]), 1e-9)
        shp = unary_union([box(a - RES / 2, b - RES / 2, a + RES / 2, b + RES / 2) for a, b in zip(x, z)]).buffer(RES).simplify(.3); shp = max(shapely.get_parts(shp), key=lambda p: p.area)
        d = direction(shp, d); s_ = (x - cx) * d[0] + (z - cz) * d[1]; grade = float(np.polyfit(s_, y, 1)[0])
        L = float(np.ptp(s_) + RES); rise = float(np.percentile(y, 98) - np.percentile(y, 2))
        if L < MIN_LEN or rise < MIN_RISE or grade < .9 * STEEP:
            continue
        out.append({"center": [round(float(cx), 1), round(float(y.mean()), 1), round(float(cz), 1)], "uphill": [round(float(v), 3) for v in d], "length_m": round(L, 1),
                    "width_m": round(area / L, 1), "rise_m": round(rise, 1), "grade": round(grade, 2), "uneven_m": round(float(np.std(y - A @ co)), 2),
                    "outline": [[round(a, 1), round(b, 1)] for a, b in shp.exterior.coords[:-1]]})
    return sorted(out, key=lambda r: -r["length_m"])


@lru_cache(None)
def osm_steps():
    """[(way id, line, number of steps or None)] of nearly straight step paths in OpenStreetMap, in game xz."""
    out, seen = [], set()
    for f in OSM:
        if not f.exists(): continue
        r = ET.parse(f).getroot(); nd = {n.get("id"): world(float(n.get("lon")), float(n.get("lat"))) for n in r.iter("node") if n.get("lon")}
        for w in r.iter("way"):
            if w.get("id") in seen or not any(t.get("k") == "highway" and t.get("v") == "steps" for t in w.iter("tag")): continue
            seen.add(w.get("id")); p = [nd[n.get("ref")] for n in w.iter("nd") if n.get("ref") in nd]
            if len(p) > 1 and math.dist(p[0], p[-1]) > .97 * LineString(p).length: n = next((t.get("v") for t in w.iter("tag") if t.get("k") == "step_count" and t.get("v").isdigit()), None); out.append((w.get("id"), LineString([p[0], p[-1]]), int(n) if n else None))
    return out


def with_osm(block, rows):
    """OpenStreetMap places the stair in two cases the slope cannot settle:
      a step path that runs along one official pavement shape: one stretch for the whole path, instead of its steep patches;
      a short step path inside a much longer steep stretch: asked about on its own;
      a steep patch wider than any stair (WIDE) with a step path in it: a stair STAIR_W wide on that path."""
    gf = GroundFacts(); i, j = (int(v) for v in block.split("_")[1:]); st = R.polystore(); rows = list(rows)
    for way, ln, count in osm_steps():
        m = ln.interpolate(.5, normalized=True)
        if not (100 * i <= m.x < 100 * i + 100 and 100 * j <= m.y < 100 * j + 100): continue
        foot = [f["poly"] for f in st.resolve(st.query(ln)) if f["role"] == 2]
        if not foot or max(ln.intersection(p.buffer(.5)).length for p in foot) < .8 * ln.length: continue
        host = max(foot, key=lambda p: ln.intersection(p.buffer(.5)).length); e = np.array(ln.coords); h = np.asarray(gf.height(*e.T), float)
        if h[0] > h[1]: e, h = e[::-1], h[::-1]
        L = ln.length; u = (e[1] - e[0]) / L; rise = float(h[1] - h[0])
        if rise < MIN_RISE: continue
        wide = [r for r in rows if r["width_m"] > WIDE and Polygon(r["outline"]).buffer(1).contains(m)]; mine = [r for r in rows if Polygon(r["outline"]).buffer(-.3).difference(ln.buffer(4)).area < .3 * Polygon(r["outline"]).buffer(-.3).area]
        around = [r for r in rows if not wide and r["length_m"] > 1.6 * L and Polygon(r["outline"]).buffer(1).contains(m)]
        w = STAIR_W if wide else round(host.intersection(ln.buffer(4, cap_style="flat")).area / L, 1); band = host.intersection(ln.buffer(w / 2 + .5 if wide else 4, cap_style="flat"))
        if not wide and (not (mine or around) or w > WIDE): continue                    # nothing steep on it, or an open square
        rows = [r for r in rows if r not in wide and r not in mine]; c = e.mean(0); band = max(shapely.get_parts(band), key=lambda p: p.area).simplify(.1)
        rows.append({"center": [round(float(c[0]), 1), round(float(h.mean()), 1), round(float(c[1]), 1)], "uphill": [round(float(v), 3) for v in u], "length_m": round(L, 1), "width_m": w, "rise_m": round(rise, 1), "grade": round(rise / L, 2), "uneven_m": 0.0,
                     "outline": [[round(a, 1), round(b, 1)] for a, b in band.exterior.coords[:-1]], "osm_way": way,
                     **({"line": [[round(float(v), 1) for v in p] for p in e], "line_width_m": STAIR_W, "note": "position and length from OpenStreetMap; width is our choice, no source gives it"} if wide else {"line": [[round(float(v), 1) for v in p] for p in e], "line_width_m": round(w + 1, 1), "note": "a short mapped flight inside a longer steep stretch", **({"steps": count} if count else {})} if around else {})})
    return sorted(rows, key=lambda r: -r["length_m"])


def sections(r):
    """A stretch longer than 1.5 SECTION is asked about in pieces: a pavement can be stepped at the foot and smooth above.
    The builder joins neighbouring pieces that are both stairs."""
    n = round(r["length_m"] / SECTION)
    if r["length_m"] <= 1.5 * SECTION or r.get("line"):
        return [r]
    P, u, c = Polygon(r["outline"]).buffer(0), np.array(r["uphill"]), np.array([r["center"][0], r["center"][2]]); t = np.array([-u[1], u[0]]); s = (np.array(P.exterior.coords) - c) @ u
    cut = np.linspace(s.min(), s.max(), n + 1); gf = GroundFacts(); out = []
    for a, b in zip(cut[:-1], cut[1:]):
        q = P.intersection(Polygon([c + u * i + t * j for i, j in ((a, -20), (b, -20), (b, 20), (a, 20))]))
        if q.is_empty: continue
        q = max(shapely.get_parts(q), key=lambda p: p.area); m = np.array(q.representative_point().coords[0]); m = m + u * ((a + b) / 2 - (m - c) @ u); ya, yb = (float(gf.height(*[[v] for v in m + u * k * (b - a) / 2])[0]) for k in (-1, 1))
        out.append({**r, "center": [round(float(m[0]), 1), round((ya + yb) / 2, 1), round(float(m[1]), 1)], "length_m": round(float(b - a), 1), "rise_m": round(yb - ya, 1), "grade": round((yb - ya) / (b - a), 2), "width_m": round(q.area / (b - a), 1),
                    "outline": [[round(x, 1), round(z, 1)] for x, z in q.exterior.coords[:-1]]})
    return out


def load(block):
    p = STAIRS / f"{block}.json"
    return json.loads(p.read_text()) if p.exists() else {"block": block, "source": "steep footway in the stage 1 ground (Lands Department terrain on Highways Department pavement polygons); answers from Street View, yes or no only", "stretches": []}


def save(block, d):
    STAIRS.mkdir(parents=True, exist_ok=True); (STAIRS / f"{block}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def find(block):
    """Adds new stretches; one that is already on file (also when built as stairs since) is kept with its answer."""
    d = load(block); i, j = (int(v) for v in block.split("_")[1:]); near = [q for a in (-1, 0, 1) for b in (-1, 0, 1) for q in load(f"block_{i + a}_{j + b}")["stretches"]]     # a stretch on a block edge may be on the neighbour's file
    old = [shape({"type": "Polygon", "coordinates": [r["outline"] + r["outline"][:1]]}) for r in near]; new = 0
    for r in with_osm(block, stretches(block)):
        P = Polygon(r["outline"])
        if any(P.intersection(o).area > .3 * min(P.area, o.area) for o in old):
            continue
        new += 1; n = max([int(q["id"][1:3]) for q in d["stretches"]], default=0) + 1; parts = sections(r)
        d["stretches"] += [{"id": f"S{n:02d}" + ("abcdefghijklmnop"[k] if len(parts) > 1 else ""), **q, "answer": None, "seen": "", "photo": None} for k, q in enumerate(parts)]
    if d["stretches"]: save(block, d)
    print(f"{block}: {len(d['stretches'])} steep stretches on file, {new} new, {sum(r['answer'] is None for r in d['stretches'])} without an answer")


def panos(r, S, key):
    """The two best Google panoramas for a stretch: [(metadata, position, metres downhill of the middle, distance)], the view up the steps first."""
    c = np.array([r["center"][0], r["center"][2]]); u = np.array(r["uphill"]); t = np.array([-u[1], u[0]]); got = {}
    for a, b in [(-L, o) for L in (r["length_m"] / 2 + 4, r["length_m"] / 2 + 9, 2) for o in (0, 4, -4)] + [(0, 6), (0, -6), (r["length_m"] / 2 + 4, 0)]:
        at = c + a * u + b * t; la, lo = S.OLAT - at[1] / S.ZM, S.OLON + at[0] / S.XM
        m = S.get(S.API + "/metadata?" + urllib.parse.urlencode({"location": f"{la:.7f},{lo:.7f}", "radius": 12, "source": "outdoor", "key": key}))
        if m.get("status") != "OK" or m["pano_id"] in got or not re.fullmatch(r"© (\d{4} )?Google(, Inc\.)?", m.get("copyright", "").strip()):
            continue
        q = np.array(S.xz(m["location"]["lat"], m["location"]["lng"])); v = c - q
        if 2.5 <= np.hypot(*v) <= r["length_m"] / 2 + 16:
            got[m["pano_id"]] = (m, q, float(v @ u), float(np.hypot(*v)))
    return sorted(got.values(), key=lambda g: (g[2] < 1, abs(g[3] - max(6, r["length_m"] / 2 + 3))))[:2]


def pairs(block):
    """Same-camera comparison of every stretch built as stairs: the Street View picture, then the game camera at the panorama's own
    position, heading, pitch and lens -> captures/block_review/<block>/shots_stairs.json for capture_matched_streetview.gd."""
    import block_sv_compare as S
    gf = GroundFacts(); key = S.key(); db = ROOT / "tools/source/city/streetview_db/stairs" / block; db.mkdir(parents=True, exist_ok=True); shots = []; fov = 60; fh = round(S.fov_h(fov), 1)
    for r in load(block)["stretches"]:
        if r["answer"] != "stairs": continue
        for k, (m, q, al, D) in enumerate(panos(r, S, key)):
            gy = float(gf.height([q[0]], [q[1]])[0]); v = np.array([r["center"][0], r["center"][2]]) - q; hd = round(math.degrees(math.atan2(v[0], -v[1])) % 360, 1); pt = round(min(10, max(-35, math.degrees(math.atan2(r["center"][1] + .5 - gy - S.EYE, D)))), 1)
            f = db / f"pair_{r['id']}_{m['pano_id'][-6:]}_{hd:.0f}_{pt:.0f}.jpg"
            if not f.exists():
                f.write_bytes(S.get(S.API + "?" + urllib.parse.urlencode({"size": f"{S.W}x{S.H}", "pano": m["pano_id"], "heading": hd, "pitch": pt, "fov": fh, "return_error_code": "true", "key": key}), binary=True))
            shots.append({"id": f"{r['id']}_{'ab'[k]}", "label": r["id"], "lat": m["location"]["lat"], "lon": m["location"]["lng"], "heading": hd, "pitch": pt, "fov": fov, "eye_height_m": S.EYE, "ground_y": round(gy, 2),
                          "ref_image": str(f.relative_to(ROOT)), "kind": "street view match", "hour": 14.5, "capture_date": m.get("date", ""), "from": "downhill" if al > 1 else "uphill" if al < -1 else "beside"})
    out = SHEETS / block; out.mkdir(parents=True, exist_ok=True); (out / "shots_stairs.json").write_text(json.dumps({"block": block, "origin_latlon": [S.OLAT, S.OLON], "shots": shots}, indent=1)); print(f"{block}: {len(shots)} cameras in {(out / 'shots_stairs.json').relative_to(ROOT)}")


def photos(block, again=False):
    import block_sv_compare as S
    from PIL import Image, ImageDraw
    gf = GroundFacts(); d = load(block); key = S.key(); db = ROOT / "tools/source/city/streetview_db/stairs" / block; db.mkdir(parents=True, exist_ok=True); tiles = []
    for r in d["stretches"]:
        if r["answer"] and not again:
            continue
        c = np.array([r["center"][0], r["center"][2]]); best = panos(r, S, key)
        r["photo"] = [{"date": m.get("date", ""), "from": "downhill" if al > 1 else "uphill" if al < -1 else "beside", "metres": round(D, 1)} for m, _, al, D in best] or None
        row = []
        for m, q, al, D in best:
            eye = float(gf.height([q[0]], [q[1]])[0]) + S.EYE; v = c - q; hd = math.degrees(math.atan2(v[0], -v[1])) % 360; pt = max(-45, math.degrees(math.atan2(r["center"][1] - eye, D))); fov = 70
            f = db / f"{r['id']}_{m['pano_id'][-6:]}_{hd:.0f}_{pt:.0f}.jpg"
            if not f.exists():
                f.write_bytes(S.get(S.API + "?" + urllib.parse.urlencode({"size": "640x480", "pano": m["pano_id"], "heading": f"{hd:.1f}", "pitch": f"{pt:.1f}", "fov": fov, "return_error_code": "true", "key": key}), binary=True))
            im = Image.open(f).convert("RGB"); dr = ImageDraw.Draw(im); F = 320 / math.tan(math.radians(fov / 2)); H, T = math.radians(hd), math.radians(pt)
            fw = np.array([math.sin(H) * math.cos(T), math.sin(T), -math.cos(H) * math.cos(T)]); rt = np.array([math.cos(H), 0, math.sin(H)]); up = np.cross(rt, fw); pts = []
            for x, z in np.array(Polygon(r["outline"]).segmentize(.7).exterior.coords):
                p = np.array([x, float(gf.height([x], [z])[0]), z]) - [q[0], eye, q[1]]; w = p @ fw
                pts.append((320 + F * (p @ rt) / w, 240 - F * (p @ up) / w) if w > .5 else None)
            for a, b in zip(pts, pts[1:]):       # the outline is a pointer only: the car's GPS is often 2 to 5 m off
                if a and b: dr.line([a, b], fill=(255, 60, 60), width=1)
            row.append((im, f"{r['id']}  {r['length_m']:.0f} x {r['width_m']:.1f} m, rises {r['rise_m']:.1f} m ({r['grade']:.0%})   from {'downhill' if al > 1 else 'uphill' if al < -1 else 'beside'}, {D:.0f} m, {m.get('date', '')}"))
        if row: tiles.append(row)
        else: print(f"  {r['id']}: no Street View near it")
    save(block, d); out = SHEETS / block / "stairs"; out.mkdir(parents=True, exist_ok=True); [p.unlink() for p in out.glob("sheet_*.jpg")]
    for k in range(0, len(tiles), 3):
        T = tiles[k:k + 3]; sh = Image.new("RGB", (1284, 502 * len(T))); dr = ImageDraw.Draw(sh)
        for y, row in enumerate(T):
            for x, (im, txt) in enumerate(row): sh.paste(im, (644 * x, 502 * y + 20)); dr.text((644 * x + 4, 502 * y + 5), txt, fill="yellow")
        sh.save(out / f"sheet_{k // 3 + 1:02d}.jpg", quality=88)
    print(f"{block}: {len(tiles)} stretches on {math.ceil(len(tiles) / 3)} sheets in {out.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("find", "photos", "walkway", "list", "pairs")); ap.add_argument("blocks", nargs="+"); ap.add_argument("--again", action="store_true", help="photos: also stretches that have an answer")
    a = ap.parse_args()
    for b in a.blocks:
        if a.what == "find": find(b)
        elif a.what == "photos": photos(b, a.again)
        elif a.what == "pairs": pairs(b)
        elif a.what == "walkway": walkway(b)
        else:
            print(b); [print(f"  {r['id']} {r['length_m']:5.1f} x {r['width_m']:.1f} m  rise {r['rise_m']:4.1f}  {r['grade']:.0%}  {r['answer'] or 'NO ANSWER':9} {r['seen']}") for r in load(b)["stretches"]]


if __name__ == "__main__":
    main()
