#!/usr/bin/env python3
"""Fetch HyD CSDI Pavement Polygons for the whole city (stage 1 input, docs/CITY_GROUND_STAGE1.md).

Query extent = the tile plan (tools/source/city/ground_tiles.json) plus 200 m on every side,
converted to WGS84 with the district.json projection. All features, fields and levels are kept,
deduplicated by OBJECTID and sorted by it.

Writes tools/source/city/csdi/hyd_pavement_polygons_city.geojson and ...city.source.json.
Usage: .venv-city/bin/python tools/city/fetch_csdi_pavement.py
"""
from __future__ import annotations

import datetime
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAYER = "https://portal.csdi.gov.hk/server/rest/services/common/hyd_rcd_1632210918434_60749/FeatureServer"
URL = LAYER + "/0/query"
MARGIN_M = 200
OUT = ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.geojson"
SRC = ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.source.json"


def get(url, params, tries=6):
    q = url + "?" + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": "city-ground-fetch"}), timeout=120) as r:
                d = json.loads(r.read())
            if isinstance(d, dict) and "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # noqa: BLE001
            wait = 2 ** (k + 1)
            print(f"retry {k + 1}/{tries} after {e!r}; sleeping {wait}s", file=sys.stderr)
            time.sleep(wait)
    sys.exit(f"CSDI request failed after {tries} tries: {q}")


def main():
    plan = json.loads((ROOT / "tools/source/city/ground_tiles.json").read_text())["tiles"]
    x0 = min(t["rect"][0] for t in plan) - MARGIN_M
    z0 = min(t["rect"][1] for t in plan) - MARGIN_M
    x1 = max(t["rect"][2] for t in plan) + MARGIN_M
    z1 = max(t["rect"][3] for t in plan) + MARGIN_M
    pr = json.loads((ROOT / "assets/map_data/district.json").read_text())["projection"]
    lon0, lat0 = pr["origin"]
    # x = (lon-lon0)*mx ; z = -(lat-lat0)*mz
    west, east = lon0 + x0 / pr["x_m_per_deg"], lon0 + x1 / pr["x_m_per_deg"]
    south, north = lat0 - z1 / pr["z_m_per_deg"], lat0 - z0 / pr["z_m_per_deg"]
    env = f"{west:.6f},{south:.6f},{east:.6f},{north:.6f}"
    meta = get(LAYER + "/0", {"f": "json"})
    svc = get(LAYER, {"f": "json"})
    page = min(int(meta.get("maxRecordCount") or 1000), 2000)
    base = {"f": "geojson", "where": "1=1", "outFields": "*", "outSR": 4326, "inSR": 4326,
            "geometry": env, "geometryType": "esriGeometryEnvelope", "spatialRel": "esriSpatialRelIntersects",
            "orderByFields": "OBJECTID", "resultRecordCount": page}
    feats, off = {}, 0
    while True:
        d = get(URL, dict(base, resultOffset=off))
        got = d.get("features", [])
        for f in got:
            feats[f["properties"]["OBJECTID"]] = f
        print(f"offset {off}: {len(got)} features (total {len(feats)})", file=sys.stderr)
        off += len(got)
        if not got or not (d.get("properties", {}).get("exceededTransferLimit") or d.get("exceededTransferLimit") or len(got) >= page):
            break
        time.sleep(1.0)
    ordered = [feats[k] for k in sorted(feats)]
    body = '{"type":"FeatureCollection","features":[\n' + ",\n".join(json.dumps(f, separators=(",", ":"), sort_keys=True) for f in ordered) + "\n]}\n"
    OUT.write_text(body)
    SRC.write_text(json.dumps({
        "url": URL, "layer": LAYER + "/0", "layer_name": meta.get("name"),
        "service_description": svc.get("description") or svc.get("serviceDescription"),
        "parameters": {k: v for k, v in base.items()} | {"resultOffset": "0, page, 2*page, ..."},
        "fetch_date": datetime.date.today().isoformat(),
        "feature_count": len(ordered),
        "extent_wgs84": {"west": west, "south": south, "east": east, "north": north},
        "extent_game_m": {"x0": x0, "z0": z0, "x1": x1, "z1": z1, "margin_m": MARGIN_M},
        "max_record_count": meta.get("maxRecordCount"),
        "copyright_text_layer": meta.get("copyrightText"),
        "copyright_text_service": svc.get("copyrightText"),
        "licence_note": "The service metadata carries no copyright or licence text (copyrightText is blank). "
                        "Terms are not confirmed; the owner must confirm them (spec task T9).",
    }, indent=2, sort_keys=True) + "\n")
    print(f"wrote {len(ordered)} features, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
