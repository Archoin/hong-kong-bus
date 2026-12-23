"""Pavement the official map leaves out: the answered gaps of tools/source/city/pavement_gaps.json (see pavement_gaps.py) and the
strips in front of ground floors that were set back (see ground_floors.py).
Read by the ground builder and by check_ground.py, so both judge the same shapes."""
import json
from pathlib import Path

from shapely.geometry import MultiPolygon, Polygon

FILE = Path(__file__).resolve().parents[2] / "tools/source/city/pavement_gaps.json"
FEAT = {"pavement": 2, "car entrance": 7}    # Highways Department FEAT_TYPE each answer is built as; every other answer builds nothing
SEAM = 0.03    # m the outline reaches under its neighbours, so no hairline stays open (mapped polygons keep their ground)


def gap_fills():
    """[{"uid", "ft", "paver", "geom"}] in game xz."""
    import ground_floors
    if not FILE.exists():
        return ground_floors.pavement()
    return [{"uid": f"gap {g['id']}", "ft": FEAT[g["answer"]], "paver": g.get("paver", ""), "geom": MultiPolygon([Polygon(o) for o in g["outline"]]).buffer(SEAM, join_style="mitre")}
            for g in json.loads(FILE.read_text())["gaps"] if g["answer"] in FEAT and g["outline"] and g.get("build", True)] + ground_floors.pavement()
