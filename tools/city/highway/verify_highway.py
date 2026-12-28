#!/usr/bin/env python3
"""Compare the finished parameters (joints, standard sizes and edits included) with the survey cuts again. Says how far off the model is; changes nothing.

usage: .venv-city/bin/python tools/city/highway/verify_highway.py <site> [out.json]"""
import json
import sys

import numpy as np

import fit_highway as F
from alignment import Axis, at
from build_highway import Deck
from ground_facts import GroundFacts

spec = json.loads((F.ROOT / "tools/source/city/highways" / (sys.argv[1] + ".json")).read_text())
for e in spec["edits"]:
    for d in spec["fit"]["decks"]:
        if d["id"] in e["decks"]:
            d.update(e["set"])
axis, grid = Axis(spec["site"]["axis"]), np.arange(-45, 45, F.GRID)
T = np.concatenate([(lambda V, t: V[t])(*F.model(*m)) for m in spec["site"]["survey"]])
mid = axis.frame(axis.length / 2)[0]
T = T[np.abs(T[:, :, [0, 2]] - mid).max((1, 2)) < axis.length / 2 + 80]
decks = [Deck(d, GroundFacts(), axis) for d in spec["fit"]["decks"]]
err, sections = {"road height": [], "deck edge": [], "underside": [], "parapet top": []}, {}
for s in np.arange(3.3, axis.length - 3, 7.0):
    o, f, r = axis.frame(s)
    lo, hi = F.section(F.cut(T, np.array([o[0], 0, o[1]]), np.array([f[0], 0, f[1]])), o, r, grid)
    for D in decks:
        if not D.d["from"] + 1 < s < D.d["to"] - 1:
            continue
        l, rr = float(at(D.d["left"], s)), float(at(D.d["right"], s))
        lanes = [q for q in spec["fit"]["carriageways"] if q["from"] <= s <= q["to"] and l < (at(q["left"], s) + at(q["right"], s)) / 2 < rr]
        for q in lanes:
            for t in np.linspace(max(at(q["left"], s), l) + 0.8, min(at(q["right"], s), rr) - 0.8, 5):      # a mapped road can run on over the next deck
                over = np.interp(t, grid, hi) - D.road(s, t)
                if not over > 3:                                 # higher than that is a sign gantry over the deck
                    err["road height"].append(over)
        ok = np.isfinite(hi) & (grid > l - 1.5) & (grid < rr + 1.5)
        inner = grid[ok]
        for edge, k, z in ((l, 0, D.road(s, l)), (rr, 1, D.road(s, rr))):
            side = inner[np.abs(inner - edge) < 1.4]
            if len(side):
                gap = side[np.r_[True, np.diff(side) > F.GRID * 1.5]] if k == 0 else side[np.r_[np.diff(side) > F.GRID * 1.5, True]]
                err["deck edge"].append(gap[np.abs(gap - edge).argmin()] - edge)
            top = np.interp(edge + (0.15 if k == 0 else -0.15), grid, hi) - z
            if top < 3:                                          # higher than that is a sign gantry over the deck
                err["parapet top"].append(top - D.parapet(s)[k])
        if not D.solid(s) and not any(abs(c["s"] - s) < 2.5 for c in spec["fit"]["columns"]):
            for t in np.linspace(l + 2.5, rr - 2.5, 5):
                err["underside"].append(np.interp(t, grid, lo) - D.soffit(s, t))
res = {}
for k, v in err.items():
    v = np.abs(np.array(v, float)); v = v[np.isfinite(v)]
    res[k] = {"samples": len(v), "mean_m": round(float(v.mean()), 3), "p95_m": round(float(np.percentile(v, 95)), 3), "worst_m": round(float(v.max()), 2)}
    print(k, res[k])
if len(sys.argv) > 2:
    json.dump(res, open(sys.argv[2], "w"), indent=1)
