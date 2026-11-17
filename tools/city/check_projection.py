#!/usr/bin/env python3
"""Audit cross-sheet duplicates and validate LandsD placement against local OSM."""
import json
import statistics

from shapely.geometry import Polygon
from shapely.strtree import STRtree

from export_blocks import ROOT, footprint
from landsd_index import SHEETS

MAX_MEDIAN_OFFSET = 3.0


def best_osm_match(poly, tree):
    if poly.is_empty or poly.area == 0:
        return None
    areas = [
        (poly.intersection(tree.geometries[i]).area, int(i))
        for i in tree.query(poly)
    ]
    if not areas:
        return None
    area, index = max(areas)
    coverage = area / poly.area
    if area < 1 or coverage < 0.2:
        return None
    return coverage, poly.centroid.distance(tree.geometries[index].centroid)


def audit_seams(rows, polygons):
    tree = STRtree(polygons)
    # Keep the larger survey piece, breaking ties by building ID. Consider
    # cross-sheet pairs only, since podiums and towers can overlap legitimately.
    kept = set()
    seams = []
    order = sorted(range(len(rows)), key=lambda i: (-polygons[i].area, rows[i][1]["id"]))
    for i in order:
        poly = polygons[i]
        matches = []
        for j in tree.query(poly):
            if j not in kept or rows[i][0] == rows[j][0]:
                continue
            other = polygons[j]
            ratio = poly.intersection(other).area / max(poly.area, other.area)
            if ratio > 0.5:
                matches.append((ratio, int(j)))
        if not matches:
            kept.add(i)
            continue
        ratio, j = max(matches)
        seams.append({
            "discarded_sheet": rows[i][0], "discarded_id": rows[i][1]["id"],
            "kept_sheet": rows[j][0], "kept_id": rows[j][1]["id"],
            "overlap_fraction_of_larger": round(ratio, 4),
        })
    return kept, seams


def main():
    map_dir = ROOT / "assets/map_data"
    district = json.loads((map_dir / "district.json").read_text())
    osm_tree = STRtree([Polygon(b["points"]).buffer(0) for b in district["buildings"]])
    rows = [
        (sheet, row)
        for sheet in SHEETS
        for row in json.loads((map_dir / f"landsd_{sheet}_index.json").read_text())["buildings"]
    ]
    if len({row["id"] for _, row in rows}) != len(rows):
        raise SystemExit("Duplicate ID in combined LandsD indices")

    polygons = [footprint(row) for _, row in rows]
    kept, seams = audit_seams(rows, polygons)
    failed = []
    summaries = {}
    for sheet in SHEETS:
        indices = [i for i, (source, _) in enumerate(rows) if source == sheet]
        matches = [
            match for i in indices if i in kept
            if (match := best_osm_match(polygons[i], osm_tree)) is not None
        ]
        offset = statistics.median(m[1] for m in matches) if matches else None
        if offset is None or offset > MAX_MEDIAN_OFFSET:
            failed.append(sheet)
        summaries[sheet] = {
            "indexed": len(indices),
            "seam_duplicates": sum(i not in kept for i in indices),
            "osm_matches": len(matches),
            "median_osm_overlap_fraction": round(statistics.median(m[0] for m in matches), 4)
            if matches else None,
            "median_centroid_offset_m": round(offset, 4) if offset is not None else None,
        }

    result = {
        "method": "Maximum polygon overlap with local OSM, at least 1 m² and 20% of the "
                  "LandsD footprint. Many-to-one matches allowed. Offset is planar centroid "
                  "distance in game metres and can reflect differences in footprint outlines.",
        "seam_method": "Cross-sheet overlap greater than 50% of both footprints. Keep the larger "
                       "footprint, breaking area ties by building ID.",
        "maximum_median_offset_m": MAX_MEDIAN_OFFSET,
        "unique_ids": len(rows),
        "sheets": summaries,
        "seams": seams,
        "failed_sheets": failed,
    }
    path = ROOT / "docs/city_projection_validation.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    for sheet, summary in summaries.items():
        print(sheet, summary)
    print(f"{len(seams)} seam duplicates. Report: {path.relative_to(ROOT)}")
    if failed:
        raise SystemExit("Projection gate failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
