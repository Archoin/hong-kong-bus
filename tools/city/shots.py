"""Camera positions round one building, as a list for facades/capture_matched_streetview.gd.

    python tools/city/shots.py <block> <building id> <out.json> name,bearing,distance[,height,pitch,fov,hour] ...

bearing: where the camera stands, seen from the building (0 = north, 90 = east); it looks back at the building. Defaults: eye 1.7 m above the
ground, pitch 20, lens 65, noon."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import placements  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402


def main():
    block, bid, out, *asked = sys.argv[1:]
    r = next(b for b in placements.manifest(block)["buildings"] if b["id"] == bid)
    ground, shots = GroundFacts(), []
    for a in asked:
        name, *v = a.split(",")
        bearing, dist, eye, pitch, fov, hour = [*map(float, v), *[1.7, 20.0, 65.0, 12.0][len(v) - 2:]]
        x, z = r["x"] + dist * math.sin(math.radians(bearing)), r["z"] - dist * math.cos(math.radians(bearing))
        y = float(ground.height([x], [z])[0])
        if math.isnan(y):
            print(f"{name}: no ground there; the camera stands at the building's own level")
            y = r.get("ground_y", 5.0)
        shots.append({"id": name, "label": name, "lat": 22.2858 - z / 111320, "lon": 114.1515 + x / 103004.81, "heading": (bearing + 180) % 360,
                "pitch": pitch, "fov": fov, "eye_height_m": eye, "ground_y": y, "kind": "top", "hour": hour})
    Path(out).write_text(json.dumps({"block": block, "origin_latlon": [22.2858, 114.1515], "shots": shots}, indent=1))
    print(f"{len(shots)} shots -> {out}")


if __name__ == "__main__":
    main()
