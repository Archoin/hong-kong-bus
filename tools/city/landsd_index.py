#!/usr/bin/env python3
"""Index a downloaded Lands Department non-textured glTF sheet in game coordinates.

Reads tools/map_source/landsd/extracted/<SHEET>/BUILDING/*/*.gltf (never re-downloads),
converts each building's HK1980 Grid position to the game's projection (see
assets/map_data/district.json "projection"), and writes
assets/map_data/landsd_<SHEET>_index.json.

Usage: python3 -I tools/city/landsd_index.py --all
       python3 -I tools/city/landsd_index.py 11-SW-8A 11-SW-8B
Data (c) Lands Department, HKSAR Government, via DATA.GOV.HK. See tools/map_source/landsd/SOURCE.md.
"""
import argparse
import glob
import json
import math
import os
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SHEETS = ("11-SW-2D", "11-SW-6D", "11-SW-7A", "11-SW-7B", "11-SW-7C", "11-SW-7D", "11-SW-8A", "11-SW-8B", "11-SW-8C", "11-SW-8D", "11-SW-9A", "11-SW-9C", "11-SW-9D", "11-SW-13B", "11-SW-14A", "11-SW-14B")
# HK1980 Grid (EPSG:2326): transverse Mercator, International 1924 ellipsoid.
A, F = 6378388.0, 1 / 297.0
E2 = 2 * F - F * F
EP2 = E2 / (1 - E2)
K0, FE, FN = 0.99996, 836694.05, 819069.80
LAT0 = math.radians(22 + 18 / 60 + 43.68 / 3600)
LON0 = 114 + 10 / 60 + 42.80 / 3600
# HK1980 -> WGS84 approximation (validated against OSM footprints: residual ~0.5-1 m median).
D_LAT, D_LON = -5.5 / 3600, +8.8 / 3600


def _meridian(phi):
    e4, e6 = E2 * E2, E2 ** 3
    return A * ((1 - E2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
                - (3 * E2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * phi)
                + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * phi)
                - (35 * e6 / 3072) * math.sin(6 * phi))


M0 = _meridian(LAT0)


def hk80_to_wgs84(e, n):
    m = M0 + (n - FN) / K0
    mu = m / (A * (1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
    p1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
          + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
          + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    c1, t1 = EP2 * math.cos(p1) ** 2, math.tan(p1) ** 2
    n1 = A / math.sqrt(1 - E2 * math.sin(p1) ** 2)
    r1 = A * (1 - E2) / (1 - E2 * math.sin(p1) ** 2) ** 1.5
    d = (e - FE) / (n1 * K0)
    lat = p1 - (n1 * math.tan(p1) / r1) * (d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * EP2) * d ** 4 / 24
          + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * EP2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = math.radians(LON0) + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
          + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * EP2 + 24 * t1 ** 2) * d ** 5 / 120) / math.cos(p1)
    return math.degrees(lat) + D_LAT, math.degrees(lon) + D_LON


def to_game(lat, lon, proj):
    """Game x/z (north is -z). Stored metres/degree ALREADY include 0.8.

    Applying projection.scale again moves roots toward the map origin while
    leaving mesh dimensions at 0.8, breaking parcel alignment.
    """
    return ((lon - proj["origin"][0]) * proj["x_m_per_deg"],
            -(lat - proj["origin"][1]) * proj["z_m_per_deg"])


def ensure_extracted(sheet):
    """Unzip tools/map_source/landsd/raw/<sheet>_GLTF0.zip (tracked in Git LFS) if not yet extracted."""
    out = os.path.join(ROOT, "tools/map_source/landsd/extracted", sheet)
    if os.path.isdir(os.path.join(out, "BUILDING")):
        return
    zip_path = os.path.join(ROOT, "tools/map_source/landsd/raw", sheet + "_GLTF0.zip")
    if not os.path.exists(zip_path) or os.path.getsize(zip_path) < 1000:
        sys.exit("Missing or LFS-pointer zip %s: run `git lfs pull`" % zip_path)
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(out)      # zipfile rejects path traversal
    print("extracted", zip_path, "->", out)


def index_sheet(sheet, proj):
    ensure_extracted(sheet)
    base = os.path.join(ROOT, "tools/map_source/landsd/extracted", sheet, "BUILDING")
    rows = []
    for path in sorted(glob.glob(os.path.join(base, "*", "*.gltf"))):
        try:
            g = json.load(open(path))
        except ValueError:
            # A few source files ship zero-filled inside valid zips; skip and report them.
            print("SKIP unreadable source glTF", os.path.relpath(path, ROOT))
            continue
        m = g["nodes"][0]["matrix"]          # translation = (Easting, ground height, -Northing)
        pos = g["accessors"][0]
        lat, lon = hk80_to_wgs84(m[12], -m[14])
        x, z = to_game(lat, lon, proj)
        rows.append({"id": os.path.basename(path)[:-5], "x": round(x, 2), "z": round(z, 2),
                     "ground": round(m[13], 2), "height": round(pos["max"][2] - pos["min"][2], 2),
                     "tris": g["accessors"][3]["count"] // 3,
                     "file": os.path.relpath(path, ROOT)})
    if not rows:
        sys.exit(f"No buildings found in {sheet}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheets", nargs="*")
    parser.add_argument("--all", action="store_true", help="Index the six committed sheets")
    args = parser.parse_args()
    if args.all and args.sheets:
        parser.error("Choose --all or a list of sheets")
    sheets = SHEETS if args.all else tuple(dict.fromkeys(args.sheets or ["11-SW-8A"]))
    with open(os.path.join(ROOT, "assets/map_data/district.json")) as file:
        proj = json.load(file)["projection"]
    indices = {sheet: index_sheet(sheet, proj) for sheet in sheets}
    occurrences = {}
    for sheet, rows in indices.items():
        for row in rows:
            occurrences.setdefault(row["id"], []).append(sheet)
    duplicates = {key: value for key, value in occurrences.items() if len(value) > 1}
    if duplicates:
        sys.exit("Duplicate building IDs: " + json.dumps(duplicates, sort_keys=True))
    for sheet, rows in indices.items():
        out = os.path.join(ROOT, f"assets/map_data/landsd_{sheet}_index.json")
        with open(out, "w") as file:
            json.dump({"sheet": sheet, "source": "Lands Department, HKSAR Government, via DATA.GOV.HK",
                       "buildings": rows}, file, separators=(",", ":"))
        print("wrote", out, len(rows), "buildings")


if __name__ == "__main__":
    main()
