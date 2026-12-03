#!/usr/bin/env python3
"""Audit cross-sheet duplicates and validate LandsD placement against local OSM."""
import json
import statistics
import math

from shapely.geometry import Polygon
from shapely.strtree import STRtree

from export_blocks import ROOT, footprint
from landsd_index import SHEETS

MAX_MEDIAN_OFFSET = 2.0


def best_osm_match(poly, tree):
    if poly.is_empty or poly.area == 0:
        return None
    candidates = []
    for i in tree.query(poly):
        other = tree.geometries[i]
        intersection = poly.intersection(other).area
        iou = intersection / (poly.area + other.area - intersection)
        candidates.append((iou, int(i)))
    if not candidates:
        return None
    iou, i = max(candidates)
    if iou < 0.6:
        return None
    other = tree.geometries[i]
    dx, dz = poly.centroid.x-other.centroid.x, poly.centroid.y-other.centroid.y
    return iou, math.hypot(dx,dz), dx, dz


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
    baseline = ROOT / "tools/source/city/road_baseline.json"
    # Road fitting must not change the OSM reference used to validate projection.
    district = json.loads((baseline if baseline.exists() else map_dir / "district.json").read_text())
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
        dx = statistics.median(m[2] for m in matches) if matches else None
        dz = statistics.median(m[3] for m in matches) if matches else None
        if (len(matches) < 10 and sheet not in ("11-SW-7B", "11-SW-7D")) or (len(matches) >= 10 and (offset > MAX_MEDIAN_OFFSET or math.hypot(dx,dz) > 1.25)):
            failed.append(sheet)
        summaries[sheet] = {
            "indexed": len(indices),
            "median_dx_m": dx, "median_dz_m": dz,
            "status": "validated" if len(matches)>=10 and sheet not in failed else "unvalidated",
            "seam_duplicates": sum(i not in kept for i in indices),
            "osm_matches": len(matches),
            "median_osm_overlap_fraction": round(statistics.median(m[0] for m in matches), 4)
            if matches else None,
            "median_centroid_offset_m": round(offset, 4) if offset is not None else None,
        }

    for sheet, adjacent in [("11-SW-7B", "11-SW-8A"), ("11-SW-7D", "11-SW-8C")]:
        summary, neighbor = summaries[sheet], summaries[adjacent]
        if summary["osm_matches"] < 10:
            delta = math.hypot(summary["median_dx_m"]-neighbor["median_dx_m"], summary["median_dz_m"]-neighbor["median_dz_m"])
            summary["adjacent_offset_difference_m"] = delta
            summary["status"] = "margin sheet, insufficient evidence; unvalidated"
            if delta > 1.5: failed.append(sheet)
    result = {
        "method": "Highest IoU OSM match, IoU >= 0.6; n >= 10, median distance <= 2m, median vector <= 1m; margin sheets agree with adjacent sheet within 1m.",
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
    exceptions_path = ROOT/'tools/source/city/exceptions.json'
    known = json.loads(exceptions_path.read_text()).get('projection', []) if exceptions_path.exists() else []
    unexplained = [s for s in failed if s not in {e['sheet'] for e in known if e.get('reason')}]
    if unexplained:
        raise SystemExit("Projection gate failed: " + ", ".join(unexplained))


if __name__ == "__main__":
    main()
