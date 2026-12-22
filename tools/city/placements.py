#!/usr/bin/env python3
"""Buildings whose survey model stands in the wrong place, and the moves that correct them.

The Lands Department models and the Highways Department ground come from two surveys. Where they disagree a building can stand
on the carriageway. `propose` finds these buildings and fits the smallest move that clears the road; nothing is moved until a
person or a reviewing agent has looked at the place and written the move into tools/source/city/placements.json with its evidence.

    python tools/city/placements.py propose [block ...] [--out FILE]     (no block: every block)

Every tool that reads a block manifest for building geometry reads it through `manifest`, so shells, neighbours, checks and
collision agree about where a building stands.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = ROOT / "tools/source/city/blocks"
FILE = ROOT / "tools/source/city/placements.json"
ON_ROAD = 3.0        # a building with this much carriageway under its street storey is looked at, m2
CLEARED = 1.0        # and is cleared when no more than this is left (the ground grid is 0.5 m), m2
MAX_MOVE = 6.0       # a model further out than this is not misplaced but something else, m
CELL = 0.5
# tools/city/landsd_index.py turns Hong Kong 1980 grid positions into latitude and longitude with the rounded constants; the CSDI
# service, from which pavements and road markings come, uses the exact transformation. The same official polygons fetched both ways
# lie this far apart (x, z in m; within 0.05 m from Kennedy Town to Wan Chai, measured 2026-12-22), so buildings are moved by it,
# and so is the survey ground (survey_surface.survey_affine).
DATUM = (0.91, 0.19)
GEOMS = ("footprint_geometry", "ground_geometry", "clipped_geometry")


def moves():
    return json.loads(FILE.read_text())["buildings"] if FILE.exists() else {}


def _shift_geometry(g, d):
    from shapely.affinity import translate
    from shapely.geometry import mapping, shape
    return mapping(translate(shape(g), d[0], d[1]))         # any kind, collections included


def _shift(c, d):
    return [round(c[0] + d[0], 4), round(c[1] + d[1], 4)] if isinstance(c[0], (int, float)) else [_shift(q, d) for q in c]


def manifest(block, blocks=BLOCKS):
    """The block's manifest with the grid correction and every agreed move applied."""
    man = json.loads((blocks / f"{block}.json").read_text())
    mv = moves()
    for r in man["buildings"]:
        m = mv.get(r["id"], {}).get("move", (0.0, 0.0))
        d = [DATUM[0] + m[0], DATUM[1] + m[1]]
        r["x"], r["z"] = r["x"] + d[0], r["z"] + d[1]
        for k in GEOMS:
            if r.get(k):
                r[k] = _shift_geometry(r[k], d)
        for k in ("collision_pieces", "anchor"):
            if r.get(k):
                r[k] = _shift(r[k], d)
        r["moved"] = list(m)
    return man


def fit(row, others, gf, reach=MAX_MOVE):
    """Road, pavement and neighbours under a building's street storey (m2), now and after the best small move."""
    import shapely
    import build_shells as B
    from shapely.geometry import shape
    T, base = B.load(row)
    top = float(T[:, :, 1].max())
    fp = shape(row["footprint_geometry"]).buffer(0)
    x0, z0, x1, z1 = fp.bounds
    X, Z = (a.ravel() for a in np.meshgrid(np.arange(x0 + CELL / 2, x1, CELL), np.arange(z0 + CELL / 2, z1, CELL)))
    m = shapely.contains_xy(fp, X, Z)
    X, Z = X[m], Z[m]
    if not len(X) or not (np.isin(gf.cls(X, Z), (1,))).any():
        return None
    # solid[level]: cells inside the building at that height; a cell is judged 1.5 m above the ground it stands on
    lo = max(base, float(np.nanmin(gf.height(X, Z))) - 2)
    ys = np.arange(lo + 0.7, min(top, float(np.nanmax(gf.height(X, Z))) + 6), 1.0)
    if not len(ys):
        return None
    solid = []
    for y in ys:
        s = B.slice_at(T, float(y))
        solid.append(shapely.contains_xy(s, X, Z) if not s.is_empty else np.zeros(len(X), bool))
    solid = np.array(solid)
    if not len(others):
        near = None
    else:
        near = shapely.union_all(others)
        shapely.prepare(near)

    def cost(dx, dz):
        x, z = X + dx, Z + dz
        lv = np.nan_to_num((np.asarray(gf.height(x, z), float) + 1.5 - ys[0]), nan=-9).round().astype(int)
        ok = (lv >= 0) & (lv < len(ys))
        s = np.zeros(len(X), bool)
        s[ok] = solid[lv[ok], np.where(ok)[0]]
        c = gf.cls(x, z)
        nb = CELL ** 2 * float((s & shapely.contains_xy(near, x, z)).sum()) if near is not None else 0.0
        return CELL ** 2 * float((s & (c == 1)).sum()), CELL ** 2 * float((s & (c == 2)).sum()), nb

    now = cost(0, 0)
    if now[0] < ON_ROAD:
        return None
    score = lambda q, d: 3 * q[0] + q[1] + q[2] + 2.5 * d        # the shortest move that does the job
    best = (score(now, 0), 0.0, 0.0, now)
    for step, cx, cz, r in ((1.0, 0.0, 0.0, reach), (0.25, None, None, 0.75)):
        cx, cz = (best[1], best[2]) if cx is None else (cx, cz)
        for dx in np.arange(cx - r, cx + r + 1e-6, step):
            for dz in np.arange(cz - r, cz + r + 1e-6, step):
                d = float(np.hypot(dx, dz))
                if d <= reach:
                    q = cost(dx, dz)
                    best = min(best, (score(q, d), round(float(dx), 2), round(float(dz), 2), q))
    _, dx, dz, aft = best
    clears = aft[0] <= CLEARED and aft[1] <= now[1] + 1 and aft[2] <= now[2] + 1
    return {"now": now, "move": [dx, dz], "after": aft, "clears": bool(clears)}


def _block(block):
    sys.path.insert(0, str(ROOT / "tools/city"))
    from ground_facts import GroundFacts
    from shapely.geometry import shape
    _, i, j = block.split("_")
    gf, rows = GroundFacts(), []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            f = BLOCKS / f"block_{int(i) + di}_{int(j) + dj}.json"
            if f.exists():
                rows += manifest(f.stem)["buildings"]
    geo = {r["id"]: shape(r["footprint_geometry"]).buffer(0) for r in rows}
    out = []
    for r in manifest(block)["buildings"]:
        g = geo[r["id"]]
        # not the tower on this podium or the podium under this tower
        near = [o for k, o in geo.items() if k != r["id"] and o.distance(g) < MAX_MOVE and o.intersection(g).area < 0.5 * min(o.area, g.area)]
        q = fit(r, near, gf)
        if q:
            out.append({"block": block, "id": r["id"], "height": r["height"], "footprint_m2": round(g.area), "at": [round(g.centroid.x, 1), round(g.centroid.y, 1)],
                        **{k: [round(v, 1) for v in q[k]] if k in ("now", "after") else q[k] for k in q}})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["propose"])
    ap.add_argument("blocks", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    from multiprocessing import Pool
    blocks = a.blocks or sorted(f.stem for f in BLOCKS.glob("block_*.json"))
    with Pool(a.jobs) as p:
        rows = [r for q in p.imap_unordered(_block, blocks) for r in q]
    rows.sort(key=lambda r: -r["now"][0])
    for r in rows:
        print(f"{r['block']:14} {r['id']} h {r['height']:5.1f}  road/pavement/neighbours {r['now']} -> {r['after']}  move {r['move']} ({np.hypot(*r['move']):.1f} m)  {'clears' if r['clears'] else 'LOOK: no small move clears it'}")
    print(f"{len(blocks)} blocks: {len(rows)} buildings on the carriageway, {sum(r['clears'] for r in rows)} cleared by a move of {MAX_MOVE:g} m or less")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
