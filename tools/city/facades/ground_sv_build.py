#!/usr/bin/env python3
"""Fetch Street View stills for ground review shots and write per-block matched-pose manifests.
Key from GOOGLE_MAPS_API_KEY (never written anywhere). Images go under tools/source/city/streetview_db/ground_review/.
usage: ground_sv_build.py locations.json
locations.json: list of {id, kind, lat, lon, shots:[{suffix, rel_heading_deg|heading, pitch, fov}]}  (lat/lon = probed pano)"""
import json, math, os, sys, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts
OLAT, OLON, XM, ZM = 22.2858, 114.1515, 103004.81, 111320.0
gf = GroundFacts()

def road_bearing(x, z, r=35):
    pts = [(x+dx, z+dz) for dx in range(-r, r+1, 3) for dz in range(-r, r+1, 3)]
    c = gf.cls([p[0] for p in pts], [p[1] for p in pts])
    sel = [p for p, k in zip(pts, c) if k in (1, 6, 7)]
    if len(sel) < 6: return None, len(sel)
    mx = sum(p[0] for p in sel)/len(sel); mz = sum(p[1] for p in sel)/len(sel)
    sxx = sum((p[0]-mx)**2 for p in sel); szz = sum((p[1]-mz)**2 for p in sel); sxz = sum((p[0]-mx)*(p[1]-mz) for p in sel)
    ang = 0.5*math.atan2(2*sxz, sxx-szz)  # direction in (x,z)
    return math.degrees(math.atan2(math.cos(ang), -math.sin(ang))) % 180, len(sel)  # heading of axis (north=-z)

def fetch(lat, lon, heading, pitch, fov, out):
    q = urllib.parse.urlencode({"size": "640x640", "location": f"{lat:.6f},{lon:.6f}", "heading": f"{heading%360:.1f}", "pitch": pitch, "fov": fov,
        "source": "outdoor", "radius": 25, "return_error_code": "true", "key": os.environ["GOOGLE_MAPS_API_KEY"]})
    with urllib.request.urlopen("https://maps.googleapis.com/maps/api/streetview?" + q, timeout=30) as r:
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(r.read())

if __name__ == "__main__":
    locs = json.load(open(sys.argv[1])); blocks = {}; nreq = 0; info = []
    for L in locs:
        x = (L["lon"]-OLON)*XM; z = -(L["lat"]-OLAT)*ZM
        i, j = math.floor(x/100), math.floor(z/100); bn = f"block_{i}_{j}"
        gy = round(float(gf.height([x], [z])[0]), 2)
        ax, n = road_bearing(x, z)
        L["_ax"] = ax
        for s in L["shots"]:
            if "heading" in s: h = s["heading"]
            else:
                a = L.get("axis", ax if ax is not None else 0)
                h = (a + s["rel"]) % 360
            sid = f'{L["id"]}_{s["suffix"]}'
            img = ROOT / f"tools/source/city/streetview_db/ground_review/{bn}/{sid}.jpg"
            if not img.exists() or os.environ.get("REFETCH"):
                fetch(L["lat"], L["lon"], h, s.get("pitch", 0), s.get("fov", 80), img); nreq += 1
            blocks.setdefault(bn, []).append({"id": sid, "label": sid, "capture_date": L.get("date", ""), "lat": L["lat"], "lon": L["lon"],
                "heading": round(h, 1), "pitch": s.get("pitch", 0), "fov": s.get("fov", 80), "eye_height_m": 2.5,
                "ref_image": str(img.relative_to(ROOT)), "ground_y": gy, "kind": L["kind"], "hour": 14.5})
        info.append((L["id"], bn, x, z, gy, ax))
    for bn, shots in blocks.items():
        d = ROOT / "captures/ground_checks/streetview" / bn; d.mkdir(parents=True, exist_ok=True)
        (d / "shots.json").write_text(json.dumps({"block": bn, "origin_latlon": [OLAT, OLON], "shots": shots}, indent=1))
    for r in info: print(r)
    print("SV_REQUESTS", nreq)
