#!/usr/bin/env python3
"""Compare the finished parameters (joints, standard sizes and edits included) with the survey cuts again. Says how far off the model is; changes nothing.

usage: .venv-city/bin/python tools/city/highway/verify_highway.py <site> [out.json]"""
import json
import sys

import numpy as np

import fit_highway as F
from alignment import at
from build_highway import network
from ground_facts import GroundFacts

site = network(GroundFacts())[sys.argv[1]]
spec, axis, decks, grid = site.spec, site.axis, list(site.decks.values()), np.arange(-45, 45, F.GRID)
models = [(lambda V, t: V[t])(*F.model(sheet, name)) for sheet, name, *_ in spec["site"]["survey"]]
raw = F.cuts((axis, [float(s) for s in np.arange(3.3, axis.length - 3, 7.0)], [(t, q[2] if len(q) > 2 else None) for t, q in zip(models, spec["site"]["survey"])], grid))
err, sections = {"road height": [], "deck edge": [], "underside": [], "parapet top": []}, {}
for s in np.arange(3.3, axis.length - 3, 7.0):
    lo, hi = raw[float(s)]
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
