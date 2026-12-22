#!/usr/bin/env python3
"""Street View beside the game, for a block review.

For each review camera in captures/block_review/<block>/shots_<set>.json:
  1. ask Street View for the same place, heading, pitch and field of view (it snaps to the nearest pano);
  2. read where that pano really stands from the metadata endpoint;
  3. write a game camera at the pano's position with the same heading, pitch and field of view.
Then render with capture_matched_streetview.gd and the pair matches pixel for pixel in framing.

Field of view: Street View's fov is horizontal; Godot's camera keeps height. The image is
requested at 640x360 (the game's 16:9) with fov_h = 2*atan(tan(fov_v/2)*16/9), so the game keeps fov_v.

Images go to tools/source/city/streetview_db/block_review/<block>/ (gitignored). Street View terms:
fetched solely for temporary local visual inspection; never committed, redistributed, used as
textures, cached long-term, or used to train models. Never take colours, sizes or positions from them.
The key comes from GOOGLE_MAPS_API_KEY and is never printed or written.

usage: block_sv_compare.py block_i_j [--sets front_day close_day] [--max-offset 12] [--every 1]
writes captures/block_review/<block>/shots_sv.json and sv_pairs.json"""
import argparse, re, json, math, os, sys, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts

OLAT, OLON, XM, ZM = 22.2858, 114.1515, 103004.81, 111320.0
API = "https://maps.googleapis.com/maps/api/streetview"
EYE = 2.5          # Street View car camera height above the road (approximate)
W, H = 640, 360


def key():
    k = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not k:
        sys.exit("GOOGLE_MAPS_API_KEY is not set")
    return k


def get(url, binary=False):
    with urllib.request.urlopen(url, timeout=30) as r:
        data = r.read()
    return data if binary else json.loads(data)


def xz(lat, lon):
    return (lon - OLON) * XM, -(lat - OLAT) * ZM


def fov_h(fov_v):
    return math.degrees(2 * math.atan(math.tan(math.radians(fov_v) / 2) * W / H))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("block")
    ap.add_argument("--sets", nargs="+", default=["front_day", "close_day"])
    ap.add_argument("--max-offset", type=float, default=12.0, help="skip a camera whose nearest pano is further than this (m)")
    ap.add_argument("--every", type=int, default=1, help="use every n-th camera of each set")
    a = ap.parse_args()
    k = key(); gf = GroundFacts()
    rev = ROOT / "captures/block_review" / a.block
    db = ROOT / "tools/source/city/streetview_db/block_review" / a.block
    db.mkdir(parents=True, exist_ok=True)
    shots, pairs, seen, nimg, skipped = [], [], set(), 0, []
    for st in a.sets:
        src = json.load(open(rev / f"shots_{st}.json"))["shots"][:: a.every]
        for s in src:
            fh = round(fov_h(s["fov"]), 1)
            q = {"location": f'{s["lat"]:.7f},{s["lon"]:.7f}', "radius": 25, "source": "outdoor", "key": k}
            m = get(API + "/metadata?" + urllib.parse.urlencode(q))
            if m.get("status") != "OK":
                skipped.append((s["id"], m.get("status"))); continue
            if not re.fullmatch(r"© (\d{4} )?Google(, Inc\.)?", m.get("copyright", "").strip()):      # a visitor's upload (some are signed "... Google 360"): often indoors, and its position and heading are unreliable
                skipped.append((s["id"], "nearest pano is a visitor's upload")); continue
            pla, plo = m["location"]["lat"], m["location"]["lng"]
            sx, sz = xz(s["lat"], s["lon"]); px, pz = xz(pla, plo)
            off = math.hypot(px - sx, pz - sz)
            if off > a.max_offset:
                skipped.append((s["id"], f"nearest pano {off:.1f} m away")); continue
            dedupe = (m["pano_id"], round(s["heading"] / 10), s["fov"])
            if dedupe in seen:
                skipped.append((s["id"], "same pano and view as an earlier camera")); continue
            seen.add(dedupe)
            sid = f'sv_{s["id"]}'
            n = 2
            while any(x["id"] == sid for x in shots):   # review shot ids can repeat (two sockets with the same short name)
                sid = f'sv_{s["id"]}_{n}'; n += 1
            img = db / f'{sid}_{m["pano_id"][-6:]}_{s["heading"] % 360:.0f}_{s["pitch"]:g}_{fh:g}.jpg'   # a moved camera never reuses an old photo
            if not img.exists() or os.environ.get("REFETCH"):
                iq = {"size": f"{W}x{H}", "pano": m["pano_id"], "heading": f'{s["heading"] % 360:.1f}', "pitch": s["pitch"],
                      "fov": fh, "return_error_code": "true", "key": k}
                img.write_bytes(get(API + "?" + urllib.parse.urlencode(iq), binary=True)); nimg += 1
            gy = round(float(gf.height([px], [pz])[0]), 2)
            shots.append({"id": sid, "label": sid, "lat": pla, "lon": plo, "heading": s["heading"], "pitch": s["pitch"],
                          "fov": s["fov"], "eye_height_m": EYE, "ground_y": gy, "ref_image": str(img.relative_to(ROOT)),
                          "kind": "street view match", "hour": 14.5, "capture_date": m.get("date", "")})
            pairs.append({"id": sid, "from_shot": s["id"], "set": st, "pano_date": m.get("date", ""),
                          "requested": [s["lat"], s["lon"]], "pano": [pla, plo], "offset_m": round(off, 2),
                          "heading": s["heading"], "pitch": s["pitch"], "fov_v": s["fov"], "fov_h": fh, "eye_m": EYE, "ground_y": gy,
                          "ref_image": str(img.relative_to(ROOT))})
    json.dump({"block": a.block, "origin_latlon": [OLAT, OLON], "shots": shots}, open(rev / "shots_sv.json", "w"), indent=1)
    json.dump({"pairs": pairs, "skipped": skipped}, open(rev / "sv_pairs.json", "w"), indent=1)
    print(f"{a.block}: {len(pairs)} pairs, {nimg} images fetched, {len(skipped)} skipped")
    print("SV_COMPARE_DONE")


if __name__ == "__main__":
    main()
