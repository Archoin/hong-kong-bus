#!/usr/bin/env python3
"""Which big parts each building has at street level: the list to make before building any of them.

  measure  cut the survey at several heights and write what it proves: road or pavement covered, overhang, free-standing
           columns, a wide lower part, the ground's fall along each street side. Asks one set of yes/no questions per side.
  photos   fetch two Street View pictures per street side (up at the wall, down at the pavement) and lay them out on numbered sheets.
  check    every question answered and every answer backed by a dated picture; prints the work list, part by part.

Street View answers yes, no or unclear and nothing else: no size, position, colour or count is ever taken from it. Its pictures
stay in git-ignored folders. Where a photo shows a part the survey lacks, the work list says so; its size then comes from the
survey, a licensed photo or a written building rule, or it stays unbuilt.

File: tools/source/city/census/<block>.json (answers are kept when "measure" is run again).
usage: part_census.py measure|photos|check block_i_j [...] --sockets DIR   (DIR: build_shells.py --out folder)"""
import argparse, json, math, re, sys, urllib.parse
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import shape
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/facades")]
import build_shells as B
import placements
from ground_facts import GroundFacts
CENSUS, SHEETS = ROOT / "tools/source/city/census", ROOT / "captures/block_review"
MIN_SIDE = 4.0                                      # shorter street sides are asked about with the building's longer ones, m
QUESTIONS = {
    "building_there": "Does a building stand on this side, roughly as tall as 'height' says?",
    "glass": "Is most of the wall above the street storey glass (a curtain wall), not separate windows in a solid wall?",
    "podium": "Is there a lower part that looks clearly different from the tower above it (other material, few or no windows, or it sticks out)?",
    "columns": "Do free-standing columns stand in front of the ground-floor wall, so that people can walk behind them?",
    "canopy": "Does a fixed slab or canopy of the building itself (not a cloth awning or a sign) stick out over the pavement?",
    "steps": "Are there steps or a ramp between the pavement and a door or shop on this side?",
    "vehicle_opening": "Is there an opening for cars or lorries (garage door, car park, loading bay)?",
    "wide_entrance": "Is there a wide main entrance (mall, office, hotel or residential lobby), clearly more than a shop door?",
    "stair_pavement": "Is any of the pavement on this side itself a flight of steps?",
}
ANSWERS = ("yes", "no", "unclear")
GF = None


def gf():
    global GF
    GF = GF or GroundFacts()
    return GF


def cells(poly):
    if poly.is_empty: return np.zeros((0, 2)), np.zeros(0, int)
    x0, z0, x1, z1 = poly.bounds
    X, Z = (a.ravel() for a in np.meshgrid(np.arange(x0 + .25, x1, .5), np.arange(z0 + .25, z1, .5)))
    m = shapely.contains_xy(poly, X, Z); X, Z = X[m], Z[m]
    return np.c_[X, Z], np.asarray(gf().cls(X, Z)) if len(X) else np.zeros(0, int)


def free_columns(S):
    """Small solids apart from the main section, 0.2 to 3.5 m wide and not long and thin."""
    ps = sorted(B.polys(S), key=lambda p: -p.area); out = []
    for p in ps[1:]:
        if not .05 <= p.area <= 9: continue
        e = np.array(p.minimum_rotated_rectangle.exterior.coords); w = sorted((np.hypot(*(e[1] - e[0])), np.hypot(*(e[2] - e[1]))))
        if w[0] >= .2 and w[1] <= min(3.5, 3 * w[0]): out.append([round(p.centroid.x, 1), round(p.centroid.y, 1), round(float(w[0]), 1), round(float(w[1]), 1)])
    return out


def survey_facts(r, sides):
    T, base = B.load(r); top = base + r["height"]; mid = [(s["mid"][0], s["mid"][1]) for s in sides]
    g = float(np.median([np.ravel(gf().height(*(np.array(m) + 1.0 * np.array(s["normal"]))))[0] for m, s in zip(mid, sides)]))
    low = B.slice_at(T, max(g, base) + 1.5); f = {"height": round(float(T[:, :, 1].max() - g), 1), "survey_moved": r["moved"]}
    hs = [h for h in (4, 6, 8, 10, 13, 16, 20, 25, 30, 40) if g + h < top - 1.5]
    cut = {h: B.slice_at(T, g + h) for h in hs}
    q, c = cells(low); f["road_m2"] = round(.25 * int((c == 1).sum()), 1); f["pavement_m2"] = round(.25 * int((c == 2).sum()), 1)
    up = cut.get(8) or cut.get(6)
    over = up.difference(low.buffer(.1)).buffer(-.4).buffer(.4) if up is not None and not up.is_empty else shapely.Polygon()
    q, c = cells(over); f["overhang_m2"] = {"pavement": round(.25 * int((c == 2).sum()), 1), "other_ground": round(.25 * int((c != 2).sum()), 1)}
    f["columns_in_survey"] = [c_ for c_ in free_columns(low) if up is not None and up.buffer(.5).contains(shapely.Point(c_[:2]))]
    f["podium"] = None
    if len(hs) > 2:                                 # the first height above which the section is under 80 % of the one at 4 m
        a = {h: cut[h].area for h in hs}; full = max(a[h] for h in hs[:3])
        step = next((h for h in hs[1:] if a[h] < .8 * full and max(a[k] for k in hs if k >= h) < .85 * full), None)
        if step: f["podium"] = {"top_between_m": [hs[hs.index(step) - 1], step], "tower_share_of_podium_area": round(a[step] / full, 2)}
    return f


def measure(block, sockets):
    old = json.loads((CENSUS / f"{block}.json").read_text()) if (CENSUS / f"{block}.json").exists() else {}
    keep = {(b["id"], s["side"]): s for b in old.get("buildings", []) for s in b["sides"]}
    man = {r["id"]: r for r in placements.manifest(block)["buildings"]}; by = {}
    for s in json.loads((sockets / f"{block}_sockets.json").read_text())["sockets"]: by.setdefault(s["building"], []).append(s)
    up = [f["id"] for f in json.loads((sockets / f"{block}_shells.json").read_text())["buildings"] if f["on_podium"]]; out = []
    fp = {i: shape(m["footprint_geometry"]).buffer(0) for i, m in man.items()}
    for bid, ss in sorted(by.items(), key=lambda kv: -max(s["width"] for s in kv[1])):
        ss = sorted(ss, key=lambda s: -s["width"]); ss = [s for s in ss if s["width"] >= MIN_SIDE][:4] or ss[:1]; sides = []
        for s in ss:
            o, ax, n = (np.array([s[k][0], s[k][2]]) for k in ("origin", "axis", "normal")); m = o + ax * s["width"] / 2; k = s["socket_id"].split(":")[1]
            z = [v for v in s["z_base"] if v is not None]
            prev = keep.get((bid, k), {})
            sides.append({"side": k, "width": s["width"], "mid": [round(float(v), 2) for v in m], "normal": [round(float(v), 4) for v in n],
                          "pavement_falls_m": round(max(z) - min(z), 2) if z else None,
                          "photo": prev.get("photo"), "answers": prev.get("answers", {q: None for q in QUESTIONS}), "note": prev.get("note", "")})
        out.append({"id": bid, "survey": survey_facts(man[bid], sides) | {"towers_standing_on_it": [u for u in up if u != bid and fp[u].intersection(fp[bid]).area > .5 * fp[u].area]}, "sides": sides})
    CENSUS.mkdir(parents=True, exist_ok=True)
    (CENSUS / f"{block}.json").write_text(json.dumps({"block": block, "questions": QUESTIONS, "answers_allowed": ANSWERS,
        "rule": "Street View answers yes, no or unclear only. Never write a size, position, colour, count or shop name taken from it.", "buildings": out}, indent=1) + "\n")
    print(f"{block}: {len(out)} buildings, {sum(len(b['sides']) for b in out)} street sides to ask about, {len(man) - len(out)} buildings without a street side")


def photos(block):
    import block_sv_compare as S
    from PIL import Image, ImageDraw
    p = CENSUS / f"{block}.json"; d = json.loads(p.read_text()); key = S.key(); db = ROOT / "tools/source/city/streetview_db/census" / block; db.mkdir(parents=True, exist_ok=True)
    tiles, k = [], 0
    for b in d["buildings"]:
        for s in b["sides"]:
            k += 1; m, n = np.array(s["mid"]), np.array(s["normal"]); t = np.array([-n[1], n[0]]); best = None
            for go, off in ((8, 0), (8, 6), (8, -6), (15, 0), (15, 8), (15, -8), (8, 12), (8, -12)):    # a pano on the open side, 3 to 22 m away, within 50 degrees of facing the wall
                cam = m + go * n + off * t; la, lo = S.OLAT - cam[1] / S.ZM, S.OLON + cam[0] / S.XM
                r = S.get(S.API + "/metadata?" + urllib.parse.urlencode({"location": f"{la:.7f},{lo:.7f}", "radius": 15, "source": "outdoor", "key": key}))
                if r.get("status") != "OK" or not re.fullmatch(r"© (\d{4} )?Google(, Inc\.)?", r.get("copyright", "").strip()): continue
                q = np.array(S.xz(r["location"]["lat"], r["location"]["lng"])); v = q - m; dist = float(np.hypot(*v))
                if 3 <= dist <= 22 and v @ n / dist > .64: best = (r, q); break
            if not best: s["photo"] = None; print(f"{k:3} {b['id']}:{s['side']} no Street View in front"); continue
            r, q = best; h = math.degrees(math.atan2(m[0] - q[0], -(m[1] - q[1]))) % 360; f = [db / f"{b['id'][1:11]}_{s['side']}_{r['pano_id'][-6:]}_{w}.jpg" for w in ("up", "down")]
            for f_, pitch in zip(f, (26, -8)):      # one look up at the wall, one down at the doors and the pavement
                if f_.exists(): continue
                f_.write_bytes(S.get(S.API + "?" + urllib.parse.urlencode({"size": "640x480", "pano": r["pano_id"], "heading": f"{h:.1f}", "pitch": pitch, "fov": 95, "return_error_code": "true", "key": key}), binary=True))
            s["photo"] = {"nr": k, "source": "Google Street View", "date": r.get("date", ""), "metres_from_wall": round(float(np.hypot(*(q - m))), 1)}
            tiles.append((f"{k}  {b['id'][1:11]} {s['side']}  {s['width']:.0f} m wide, {b['survey']['height']:.0f} m high   {r.get('date', '')}", f))
    p.write_text(json.dumps(d, indent=1) + "\n"); out = SHEETS / block / "census"; out.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(tiles), 3):                # one row a side: looking up, looking down
        T = tiles[i:i + 3]; im = Image.new("RGB", (1280, 500 * len(T))); dr = ImageDraw.Draw(im)
        for j, (txt, f) in enumerate(T):
            dr.text((4, 500 * j + 5), txt, fill="yellow")
            for x, f_ in zip((0, 640), f):
                im.paste(Image.open(f_).convert("RGB").resize((640, 480)), (x, 500 * j + 20)); dr.line([(x + 320, 500 * j + 20), (x + 320, 500 * j + 32)], fill="red", width=3)
        im.save(out / f"sheet_{i // 3 + 1:02d}.jpg", quality=88)
    for old in list(out.glob("sheet_*.jpg"))[:]:
        if int(old.stem[6:]) > math.ceil(len(tiles) / 3): old.unlink()
    print(f"{block}: {len(tiles)} sides on {math.ceil(len(tiles) / 3)} sheets in {out.relative_to(ROOT)}")


def check(block):
    d = json.loads((CENSUS / f"{block}.json").read_text()); bad, work = [], {}
    add = lambda part, line: work.setdefault(part, []).append(line)
    for b in d["buildings"]:
        v = b["survey"]; got = {q: [s["answers"][q] for s in b["sides"]] for q in QUESTIONS}; name = b["id"][1:11]
        for s in b["sides"]:
            w = f"{name}:{s['side']}"; a = s["answers"]
            if set(a) != set(QUESTIONS): bad.append(f"{w}: questions changed"); continue
            for q, x in a.items():
                if x not in ANSWERS: bad.append(f"{w}: {q} is not answered")
                if x in ("yes", "no") and not (s["photo"] or {}).get("date"): bad.append(f"{w}: {q} answered without a dated picture")
            if re.search(r"\d", s["note"]): bad.append(f"{w}: the note holds a number (sizes and counts never come from Street View)")
            if a["building_there"] == "no": add("1 building not as surveyed", w)
            for q, part in (("glass", "2 glass wall"), ("steps", "4 steps at a door"), ("vehicle_opening", "5 vehicle opening"), ("wide_entrance", "5 wide entrance"), ("stair_pavement", "4 stair pavement")):
                if a[q] == "yes": add(part, f"{w} ({s['width']:.0f} m side, pavement falls {s['pavement_falls_m']} m)")
        if v["road_m2"] >= 3: add("1 stands on the road", f"{name}: {v['road_m2']} m2")
        if "yes" in got["columns"]:
            n = len(v["columns_in_survey"]); add("1 columns", f"{name}: photo yes, " + (f"the survey has {n} (kept by the shell builder)" if n else "the survey has none: TO BUILD"))
        elif v["columns_in_survey"] and "no" in got["columns"]: add("1 columns", f"{name}: the survey has {len(v['columns_in_survey'])}, the photo shows none: look again")
        if v["overhang_m2"]["pavement"] >= 6: add("1 stands over the pavement", f"{name}: {v['overhang_m2']['pavement']} m2")
        if "yes" in got["podium"] or v["podium"] or v["towers_standing_on_it"]: add("3 podium", f"{name}: photo {'yes' if 'yes' in got['podium'] else 'no' if 'no' in got['podium'] else 'unclear'}, survey " + (f"steps in between {v['podium']['top_between_m'][0]} and {v['podium']['top_between_m'][1]} m" if v["podium"] else "has a tower standing on it" if v["towers_standing_on_it"] else "has no step"))
    n = sum(len(b["sides"]) for b in d["buildings"]); un = sum(x == "unclear" for b in d["buildings"] for s in b["sides"] for x in s["answers"].values()); nop = sum(not s["photo"] for b in d["buildings"] for s in b["sides"])
    print(f"{'FAIL' if bad else 'PASS'}  {block}: {len(d['buildings'])} buildings, {n} sides, {n * len(QUESTIONS)} answers, {un} unclear, {nop} sides without a picture")
    for x in bad[:20]: print("      " + x)
    for part in sorted(work):
        print(f"{part}: {len(work[part])}")
        for x in work[part]: print("      " + x)
    return not bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("measure", "photos", "check")); ap.add_argument("blocks", nargs="+"); ap.add_argument("--sockets", type=Path, default=B.FRONT); a = ap.parse_args(); ok = True
    for b in a.blocks:
        r = {"measure": lambda: measure(b, a.sockets), "photos": lambda: photos(b), "check": lambda: check(b)}[a.what](); ok &= r is not False
    sys.exit(0 if ok else 1)
