#!/usr/bin/env python3
"""Fetch the Transport Department's Traffic Aids Drawings (2nd generation) from CSDI for the whole map area.

Surveyed centre lines of every painted marking, with its road marking code (LINETYPE). Same extent and licence question
as fetch_csdi_pavement.py. Writes tools/source/city/csdi/td_road_markings_city.json (game metres, rounded to 1 cm) and
td_road_markings_city.source.json. Dataset page: https://data.gov.hk/en-data/dataset/hk-td-tis_16-traffic-aids-drawings-v2
usage: fetch_road_markings.py"""
import datetime, json, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SVC = "https://portal.csdi.gov.hk/server/rest/services/common/td_rcd_1638928986276_39755/FeatureServer"
LAYERS = {36: "restriction", 19: "yellow_box", 21: "crossing", 24: "line", 25: "line_pattern", 26: "symbol_line", 27: "symbol_point", 18: "railing"}
OUT = ROOT / "tools/source/city/csdi/td_road_markings_city.json"
OLAT, OLON, XM, ZM = 22.2858, 114.1515, 103004.8115745915, 111320.0


def get(url, **q):
    for n in range(5):
        try:
            with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=60) as r:
                d = json.load(r)
            if "error" not in d:
                return d
        except Exception:
            pass
        time.sleep(1.5 * (n + 1))
    sys.exit(f"CSDI did not answer: {url}")


def layer(i, env):
    got, off = {}, 0
    while True:
        d = get(f"{SVC}/{i}/query", f="geojson", where="1=1", outFields="*", outSR=4326, inSR=4326, geometry=env, geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", orderByFields="OBJECTID", resultRecordCount=1000, resultOffset=off)
        f = d.get("features", [])
        for a in f:
            got[a["properties"]["OBJECTID"]] = a
        off += len(f)
        if len(f) < 1000:
            break
    w = lambda p: [round((p[0] - OLON) * XM, 2), round(-(p[1] - OLAT) * ZM, 2)]
    rows = []
    for k in sorted(got):
        g, p = got[k]["geometry"], got[k]["properties"]
        if not g:
            continue
        parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"] if g["type"] == "MultiLineString" else [[g["coordinates"]]]
        rows.append({"id": k, "code": p.get("LINETYPE") or p.get("REFNAME"), "level": p.get("ELEVATION"), "lines": [[w(q) for q in l] for l in parts]}
                    | ({"angle": p["ANGLE"]} if p.get("ANGLE") is not None else {}))
    return LAYERS[i], rows


if __name__ == "__main__":
    ext = json.loads((ROOT / "tools/source/city/csdi/hyd_pavement_polygons_city.source.json").read_text())["extent_wgs84"]
    env = ",".join(f"{ext[k]:.6f}" for k in ("west", "south", "east", "north"))
    with ThreadPoolExecutor(4) as ex:
        data = dict(ex.map(lambda i: layer(i, env), LAYERS))
    OUT.write_text("{\n" + ",\n".join(f'"{k}":[\n' + ",\n".join(json.dumps(r, separators=(",", ":")) for r in v) + "\n]" for k, v in data.items()) + "\n}\n")
    OUT.with_suffix(".source.json").write_text(json.dumps({
        "service": SVC, "layers": {str(k): v for k, v in LAYERS.items()}, "fetch_date": datetime.date.today().isoformat(), "extent_wgs84": ext,
        "counts": {k: len(v) for k, v in data.items()}, "publisher": "Transport Department, Traffic Aids Drawings (2nd generation), via CSDI",
        "licence_note": "Terms are not confirmed; the owner must confirm them with the other CSDI data (spec task T9)."}, indent=2) + "\n")
    print({k: len(v) for k, v in data.items()}, f"{OUT.stat().st_size / 1e6:.1f} MB")
