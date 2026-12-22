#!/usr/bin/env python3
"""Street cameras for looking at a block that has shells but no shops yet (pass 1).

Writes captures/block_review/<block>/shots_shell_day.json. Then tools/city/facades/block_sv_compare.py <block> --sets shell_day
finds the Street View pano nearest each camera and writes the matched game cameras.
Each camera stands on a carriageway near a street side and looks along it at 40 degrees, a little up. Sides of the
buildings named with --look come first, then the widest sides, at most --max in all.
usage: shell_shots.py <block> [--look <building id> ...] [--max 4] [--sockets DIR]"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts
from frontage_shots import latlon, heading, LAT0, LON0


def main(block, look, most, folder):
    gf = GroundFacts(); socks = json.loads((folder / f"{block}_sockets.json").read_text())["sockets"]; out, used = [], []
    first = lambda s: not any(b in s["socket_id"] for b in look)
    for s in sorted(socks, key=lambda s: (first(s), -s["width"])):
        if len(out) >= most: break
        o, a, n = (np.array(s[k], float)[[0, 2]] for k in ("origin", "axis", "normal")); mid = o + a * s["width"] / 2; best = None
        for sign in (1, -1):
            for r in (8, 10, 6, 12, 15, 18):
                p = mid + n * r - a * sign * r / math.tan(math.radians(40))
                if int(gf.cls([p[0]], [p[1]])[0]) in (1, 6): best = (p, a * sign * math.cos(math.radians(40)) - n * math.sin(math.radians(40))); break
            if best: break
        if best is None or any(np.hypot(*(best[0] - q)) < 8 and d @ best[1] > 0.8 for q, d in used): continue
        used.append(best); la, lo = latlon(*best[0]); y = float(gf.height([best[0][0]], [best[0][1]])[0])
        out.append({"id": s["socket_id"][1:].replace(":", "_"), "label": s["socket_id"], "lat": la, "lon": lo, "heading": round(heading(best[1]), 1), "pitch": 12, "fov": 70, "eye_height_m": 2.5,
                    "ground_y": round(y, 2), "ref_image": "", "kind": "shell review", "hour": 14.5})
    d = ROOT / "captures/block_review" / block; d.mkdir(parents=True, exist_ok=True)
    (d / "shots_shell_day.json").write_text(json.dumps({"block": block, "origin_latlon": [LAT0, LON0], "shots": out}, indent=1)); print(block, len(out), "cameras", [q["id"] for q in out])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("block"); ap.add_argument("--look", nargs="*", default=[]); ap.add_argument("--max", type=int, default=4)
    ap.add_argument("--sockets", type=Path, default=ROOT / "assets/city/frontage"); a = ap.parse_args(); main(a.block, a.look, a.max, a.sockets)
