#!/usr/bin/env python3
"""Probe Street View metadata (free endpoint) for candidate lat/lon, report pano position, date and
stage 1 ground facts. Key comes from GOOGLE_MAPS_API_KEY and is never printed.
usage: ground_sv_probe.py cands.json   (list of {name, lat, lon})"""
import json, os, sys, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ground_facts import GroundFacts
OLAT, OLON, XM, ZM = 22.2858, 114.1515, 103004.81, 111320.0
def xz(lat, lon): return (lon-OLON)*XM, -(lat-OLAT)*ZM
def meta(lat, lon, radius=25):
    q = urllib.parse.urlencode({"location": f"{lat:.6f},{lon:.6f}", "radius": radius, "source": "outdoor", "key": os.environ["GOOGLE_MAPS_API_KEY"]})
    with urllib.request.urlopen("https://maps.googleapis.com/maps/api/streetview/metadata?"+q, timeout=30) as r:
        return json.load(r)
if __name__ == "__main__":
    gf = GroundFacts()
    for c in json.load(open(sys.argv[1])):
        m = meta(c["lat"], c["lon"])
        if m.get("status") != "OK":
            print(c["name"], m.get("status")); continue
        la, lo = m["location"]["lat"], m["location"]["lng"]
        x, z = xz(la, lo)
        print(f'{c["name"]}: pano {la:.6f},{lo:.6f} date {m.get("date")} x={x:.1f} z={z:.1f} tile=({int(x//100)},{int(z//100)}) h={float(gf.height([x],[z])[0]):.2f} cls={int(gf.cls([x],[z])[0])}')
