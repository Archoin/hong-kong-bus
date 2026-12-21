#!/usr/bin/env python3
"""Write tests/data/dvrw_bus_path.json: positions of a bus-sized box (2.5 wide, 4.4 high, 12 long) along both lanes of
Des Voeux Road West in block_-7_-3, kept only where the whole footprint lies on level-0 carriageway (ground facts class 1).
Used by tests/test_city_collision.gd and tests/test_shell_collision.py."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts  # noqa: E402

gf = GroundFacts()
tg = np.array([1, 0.0655]) / np.hypot(1, 0.0655)       # the road runs east, rising 3.7 degrees to the south
nr = np.array([-tg[1], tg[0]])
out = []
for lat in (-4.0, 4.0):
    for x in np.arange(-678, -600, 2.0):
        c = np.array([x, -227.6 + 0.0655 * (x + 690)]) + nr * lat
        pts = np.array([c + tg * a + nr * b for a in np.linspace(-6, 6, 7) for b in (-1.25, 0, 1.25)])
        if (gf.cls(pts[:, 0], pts[:, 1]) != 1).any():
            continue
        h = float(np.nanmax(gf.height(pts[:, 0], pts[:, 1])))
        out.append({"x": round(float(c[0]), 2), "z": round(float(c[1]), 2), "ground_y": round(h, 3),
                    "dir": [round(float(tg[0]), 5), round(float(tg[1]), 5)]})
(ROOT / "tests/data/dvrw_bus_path.json").write_text(json.dumps({"box": [2.5, 4.4, 12.0], "positions": out}) + "\n")
print(len(out), "positions")
