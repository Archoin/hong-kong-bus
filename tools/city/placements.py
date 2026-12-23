#!/usr/bin/env python3
"""Buildings whose survey model stands in the wrong place, and the moves that correct them.

The Lands Department models and the Highways Department ground come from two surveys. Where they disagree a building can stand
on the carriageway. `propose` finds these buildings and fits the smallest move that clears the road; nothing is moved until a
person or a reviewing agent has looked at the place and written the move into tools/source/city/placements.json with its evidence.
Before moving one, look along its wall: the survey carries the widest floor down to the ground, so a house whose upper floors hang
over the pavement looks misplaced and is not. The answers so far are in tools/source/city/on_road_review.json.

    python tools/city/placements.py propose [block ...] [--out FILE] [--open-pavement ID ...]     (no block: every block)

Every tool that reads a block manifest for building geometry reads it through `manifest`, so shells, neighbours, checks and
collision agree about where a building stands.
"""
import argparse
import json
import sys
from functools import partial
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = ROOT / "tools/source/city/blocks"
FILE = ROOT / "tools/source/city/placements.json"
ON_ROAD = 1.5        # a building with this much carriageway under its street storey is looked at, m2
CLEARED = 0.5        # and is cleared when no more than this is left, m2
MAX_MOVE = 6.0       # a model further out than this is not misplaced but something else, m
SQUARE = 4.0         # m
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


def manifest(block, blocks=BLOCKS, walls="moved"):
    """The block's manifest with the grid correction and every agreed move applied, without buildings the survey holds twice.
    walls="survey": outlines before any front wall was moved back to the pavement (ground_floors.py)."""
    import ground_floors
    from shapely.geometry import mapping, shape
    man = json.loads((blocks / f"{block}.json").read_text())
    mv = moves()
    man["buildings"] = [r for r in man["buildings"] if "duplicate_of" not in mv.get(r["id"], {})]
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
        if walls == "moved" and ground_floors.data()["buildings"].get(r["id"], {}).get("move"):
            r["footprint_geometry"] = mapping(ground_floors.moved(r["id"], shape(r["footprint_geometry"]).buffer(0)))
    return man


def solid(row, gf, raw=False):
    """What stands 1.5 m above the ground: the building's cross-section there, cut in SQUARE m squares so that it follows a slope.
    The models have no floor, so below the highest ground round a building the walls enclose nothing there: such squares take the
    lowest section that is whole."""
    import shapely
    import build_shells as B
    from shapely.geometry import shape
    T, base = B.load(row, raw)
    fp = shape(row["footprint_geometry"]).buffer(0)
    x0, z0, x1, z1 = fp.bounds
    sq = [shapely.box(x, z, x + SQUARE, z + SQUARE) for x in np.arange(x0, x1, SQUARE) for z in np.arange(z0, z1, SQUARE)]
    sq = [q for q in sq if q.intersects(fp)]
    c = np.array([q.intersection(fp).representative_point().coords[0] for q in sq])
    h = np.asarray(gf.height(c[:, 0], c[:, 1]), float)
    if not np.isfinite(h).any():
        return shapely.Polygon()
    y = np.round((np.where(np.isfinite(h), h, np.nanmedian(h)) + 1.5) * 4) / 4
    cut = {v: B.slice_at(T, float(v)).buffer(0) for v in np.unique(y)}
    full, v = 0.5 * fp.area, float(y.max())
    whole = next((c for k in range(13) for c in [cut.get(v + k / 4) or B.slice_at(T, v + k / 4).buffer(0)] if c.area > full), None)
    if whole is not None:
        cut = {v: c if c.area > 0.5 * whole.area else whole for v, c in cut.items()}
    return shapely.union_all([cut[v].intersection(q) for v, q in zip(y, sq) if not cut[v].is_empty]).buffer(0)


def fit(row, others, gf, reach=MAX_MOVE, open_pavement=False):
    """Road, pavement and neighbours under a building's street storey (m2), now and after the best small move. Measured on the
    official outlines themselves: on the 0.5 m ground grid a wall that stands right at the kerb counts as standing on the road.
    open_pavement: a photo shows an open pavement in front of the building, so the move has to clear that too."""
    import shapely
    import build_csdi_roads as R
    from shapely.affinity import translate
    from shapely.geometry import shape
    S, fp = R.polystore(), shape(row["footprint_geometry"]).buffer(0)
    items = [S.items[i] for i in S.query(fp.buffer(reach))]
    cw, fw = (shapely.union_all([i["geom"] for i in items if R.ROLE[i["ft"]] == k] or [shapely.Polygon()]) for k in (1, 2))
    if cw.intersection(fp).area < ON_ROAD:
        return None
    s = solid(row, gf)
    on = s.intersection(cw)
    if on.area < ON_ROAD:
        return None
    near = shapely.union_all(others) if len(others) else shapely.Polygon()
    box = shapely.box(*s.buffer(reach).bounds)
    cw, fw, near = (g.intersection(box) for g in (cw, fw, near))
    [shapely.prepare(g) for g in (cw, fw, near)]

    def cost(dx, dz):
        g = translate(s, dx, dz)
        return tuple(float(g.intersection(o).area) for o in (cw, fw, near))

    now = cost(0, 0)
    paved = 1.0 if open_pavement else now[1] + 1
    good = lambda q: q[0] <= CLEARED and q[1] <= paved and q[2] <= now[2] + 1
    # the shortest move that clears the road; if there is none, the one that leaves least
    score = lambda q, d: (0, d) if good(q) else (1, 3 * q[0] + q[1] + q[2] + 2.5 * d)
    best = (score(now, 0), 0.0, 0.0, now)
    for step, cx, cz, r in ((0.5, 0.0, 0.0, reach), (0.1, None, None, 0.6), (0.05, None, None, 0.1)):
        cx, cz = (best[1], best[2]) if cx is None else (cx, cz)
        for dx in np.arange(cx - r, cx + r + 1e-6, step):
            for dz in np.arange(cz - r, cz + r + 1e-6, step):
                d = float(np.hypot(dx, dz))
                if d <= reach and (best[0][0] or d < best[0][1]):
                    q = cost(dx, dz)
                    best = min(best, (score(q, d), round(float(dx), 2), round(float(dz), 2), q))
    _, dx, dz, aft = best
    lo, hi = 0.0, 20.0                                            # how far in: the widest circle in the overlap
    for _ in range(11):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if not on.buffer(-m).is_empty else (lo, m)
    big = max(getattr(on, "geoms", [on]), key=lambda g: g.area)
    return {"now": now, "move": [dx, dz], "after": aft, "clears": bool(good(aft)), "deep_m": round(2 * lo, 2), "spot": [round(v, 1) for v in big.representative_point().coords[0]]}


def _block(block, only=(), open_pavement=False):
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
        if only and r["id"] not in only:
            continue
        g = geo[r["id"]]
        # not the tower on this podium or the podium under this tower
        near = [o for k, o in geo.items() if k != r["id"] and o.distance(g) < MAX_MOVE and o.intersection(g).area < 0.5 * min(o.area, g.area)]
        q = fit(r, near, gf, open_pavement=open_pavement)
        if q:
            out.append({"block": block, "id": r["id"], "height": r["height"], "footprint_m2": round(g.area), "at": [round(g.centroid.x, 1), round(g.centroid.y, 1)],
                        **{k: [round(v, 1) for v in q[k]] if k in ("now", "after") else q[k] for k in q}})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["propose"])
    ap.add_argument("blocks", nargs="*")
    ap.add_argument("--open-pavement", nargs="+", default=[], metavar="ID", help="only these buildings of the named blocks, in front of which a photo shows an open pavement: clear the pavement as well as the road")
    ap.add_argument("--out")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    from multiprocessing import Pool
    blocks = a.blocks or sorted(f.stem for f in BLOCKS.glob("block_*.json"))
    with Pool(a.jobs) as p:
        rows = [r for q in p.imap_unordered(partial(_block, only=a.open_pavement, open_pavement=bool(a.open_pavement)), blocks) for r in q]
    rows.sort(key=lambda r: -r["now"][0])
    for r in rows:
        print(f"{r['block']:14} {r['id']} h {r['height']:5.1f}  {r['deep_m']:5.2f} m deep  road/pavement/neighbours {r['now']} -> {r['after']}  move {r['move']} ({np.hypot(*r['move']):.1f} m)  {'clears' if r['clears'] else 'LOOK: no small move clears it'}")
    print(f"{len(blocks)} blocks: {len(rows)} buildings on the carriageway, {sum(r['clears'] for r in rows)} cleared by a move of {MAX_MOVE:g} m or less")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
