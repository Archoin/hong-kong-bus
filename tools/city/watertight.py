"""Can you see into a building? Looks at the built block from many sides, also up from the street, and finds the spots where the first thing
in sight is the inside of a wall and the eye already is within the building there: a missing floor, roof or wall.

    python tools/city/watertight.py <block> [--dir DIR]      lists the holes, by building
check_shells.py runs the same test. The back of a thin wall that stands in the open (a parapet) is no hole: shell_facade.gdshader draws both sides.
Counting open edges would not do: a wall is made of many panels that share no edges."""
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shells as B  # noqa: E402

CELL = 0.2          # metres between two lines of sight
SLACK = 0.12        # an outside this close behind an inside closes it (two walls back to back)
SEAM = 0.01         # cells (2 mm): seams between two pieces of wall narrower than this are closed
PARAPET = 3.0       # m above a roof up to which one stands on it, not in the building
LEAST = 1.0         # m2 seen from one side: smaller spots are the crumbs of the survey
VIEWS = [(az, el) for el in (-50, -20, 35) for az in range(0, 360, 60)] + [(15, -89), (15, 89)]       # el < 0: looking up


def _depths(T, right, up, look, lo, n):
    """For each line of sight the nearest outside, the nearest inside and the triangle that shows it."""
    P = np.stack([T @ right, T @ up, T @ look], -1)
    P[..., :2] = (P[..., :2] - lo) / CELL
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    p0 = np.maximum(np.ceil(P[..., :2].min(1) - SEAM), 0).astype(int)
    p1 = np.minimum(np.floor(P[..., :2].max(1) + SEAM), np.array(n) - 1).astype(int)
    size = np.maximum(p1 - p0 + 1, 0)
    edge = np.minimum(SEAM * np.ptp(P[..., :2], axis=1).max(1) / np.maximum(np.abs(det), 1e-6), 0.1)      # so a line of sight along a seam hits it
    many = size[:, 0] * size[:, 1] * (np.abs(det) > 1e-6)
    near = np.full((2, n[0] * n[1]), np.inf)
    who = np.full(n[0] * n[1], -1)
    todo = np.where(many > 0)[0]
    for part in np.split(todo, np.searchsorted(np.cumsum(many[todo]), np.arange(3e6, many.sum(), 3e6))):
        if not len(part):
            continue
        k = np.repeat(part, many[part])
        i = np.arange(len(k)) - np.repeat(np.cumsum(many[part]) - many[part], many[part])
        x, y = p0[k, 0] + i // size[k, 1], p0[k, 1] + i % size[k, 1]
        w1 = ((x - a[k, 0]) * (c[k, 1] - a[k, 1]) - (y - a[k, 1]) * (c[k, 0] - a[k, 0])) / det[k]
        w2 = ((b[k, 0] - a[k, 0]) * (y - a[k, 1]) - (b[k, 1] - a[k, 1]) * (x - a[k, 0])) / det[k]
        ok = (w1 >= -edge[k]) & (w2 >= -edge[k]) & (w1 + w2 <= 1 + edge[k])
        k, at = k[ok], (x * n[1] + y)[ok]
        z = a[k, 2] + w1[ok] * (b[k, 2] - a[k, 2]) + w2[ok] * (c[k, 2] - a[k, 2])
        out = det[k] > 0
        np.minimum.at(near[0], at[out], z[out])
        np.minimum.at(near[1], at[~out], z[~out])
        hit = z[~out] <= near[1][at[~out]]
        who[at[~out][hit]] = k[~out][hit]
    return near, who


def _insides(block, T, gf):
    """For each view its direction and the points where the inside of a wall is the first thing in sight."""
    _, i, j = block.split("_")
    mine = B.placements.manifest(block)["buildings"]
    all_mine = shapely.union_all([shape(r["footprint_geometry"]).buffer(0) for r in mine])
    others = []
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            f = B.BLOCKS / f"block_{int(i) + a}_{int(j) + b}.json"
            others += [r for r in B.placements.manifest(f.stem)["buildings"] if shape(r["footprint_geometry"]).distance(all_mine) < 1] if (a or b) and f.exists() else []
    beside = [B.load(r)[0] for r in others]
    S = {r["id"]: B.load(r) for r in mine}
    sea = min(b for _, b in S.values())

    def ground(x, z):                                         # where no ground is mapped (piers, the sea): the foot of the lowest building
        h = np.asarray(gf.height(x, z), float)
        return np.where(np.isfinite(h), h, sea)

    # Where a line of sight leaves the ground inside a building nobody stands: only what starts in the open counts.
    solid, nb = [], B.Neighbours(block)
    for r, V in [*[(r, S[r["id"]][0]) for r in mine], *zip(others, beside)]:
        plan, base = shape(r["footprint_geometry"]).buffer(0), V[..., 1].min()
        ring = np.array(plan.convex_hull.buffer(0.5).exterior.segmentize(3).coords)
        h = ground(ring[:, 0], ring[:, 1])
        low, high = h.min(), h.max()
        if base > high + 2.5 and nb.held(r["id"]) >= B.HELD:
            continue
        cuts = [B.slice_at(V, y).buffer(0) for y in np.unique(np.round(np.maximum([low + 0.3, low + 1, high + 0.3, high + 1, high + 2], base + 0.1), 2))]
        whole = [c for c in cuts if c.area > 0.5 * plan.area]
        solid += [c.buffer(0.3) for c in cuts] + ([] if len(whole) == len(cuts) else [plan])      # an open survey mesh has no sound section: its footprint
    solid = shapely.union_all([shapely.Polygon(p.exterior) for p in B.polys(shapely.union_all(solid))])      # nor in a yard closed all round
    shapely.prepare(solid)
    X = np.vstack([T, *beside, *[V[:, ::-1] for V in beside]])      # a neighbour hides from both sides and is judged with its own block
    lines = X.reshape(-1, 3)
    for az, el in VIEWS:
        a, e = np.radians(az), np.radians(el)
        look = np.array([np.cos(e) * np.sin(a), -np.sin(e), -np.cos(e) * np.cos(a)])
        right = np.array([np.cos(a), 0.0, np.sin(a)])
        up = np.cross(right, look)
        q = np.c_[lines[: 3 * len(T)] @ right, lines[: 3 * len(T)] @ up]
        lo = q.min(0) - 0.037
        n = tuple(np.ceil((q.max(0) - lo) / CELL).astype(int) + 1)
        near, who = _depths(X, right, up, look, lo, n)
        at = np.where((near[1] < near[0] - SLACK) & (who < len(T)))[0]
        if not len(at):
            continue
        P = np.outer(at // n[1] * CELL + lo[0], right) + np.outer(at % n[1] * CELL + lo[1], up) + np.outer(near[1][at], look)
        ok = P[:, 1] > ground(P[:, 0], P[:, 2]) + 0.1
        if el < 0:                                            # back along the line of sight to the ground, in the open?
            F, seen = P.copy(), ok.copy()                     # from the hole towards the viewer, in steps of 2 m
            for _ in range(int(500 / look[1] / 2)):
                go = seen & (F[:, 1] > ground(F[:, 0], F[:, 2]) + 0.05)
                if not go.any():
                    break
                F[go] -= 2 * look
            for step in (1, 0.5, 0.25, 0.125):                # the last step went through the ground: back to its surface
                under = F[:, 1] < ground(F[:, 0], F[:, 2])
                F += np.where(under, step, -step)[:, None] * look
            ok &= ~shapely.contains_xy(solid, F[:, 0], F[:, 2])
        yield (az, el), look, P[ok]


def holes(block, T, gf):
    """{building: (m2 seen from the worst side, that side (azimuth, elevation), a point in it)} for the block's built triangles T."""
    mine = B.placements.manifest(block)["buildings"]
    S = {r["id"]: (*B.load(r), shape(r["footprint_geometry"]).buffer(0.6)) for r in mine}
    found, cuts = {}, {}

    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    flat = T[np.abs(n[:, 1]) > 0.5 * np.maximum(np.linalg.norm(n, axis=1), 1e-9)]
    n = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])
    tree = shapely.STRtree(shapely.polygons(flat[..., [0, 2]]))

    def within(bid, Q, look):
        """Which of the points Q lie in the solid part of the building. On a roof, behind its parapet, one is not inside."""
        out, level = np.zeros(len(Q), bool), (np.floor if look[1] > 0 else np.ceil)(Q[:, 1] * 4) / 4      # rounded towards the viewer: just under a coping is not inside
        for y in np.unique(level):
            if (bid, y) not in cuts:
                cuts[bid, y] = B.slice_at(S[bid][0], y + 0.013).buffer(-0.2)
                shapely.prepare(cuts[bid, y])
            k = level == y
            out[k] = shapely.contains_xy(cuts[bid, y], Q[k][:, 0], Q[k][:, 2])
        q, t = tree.query(shapely.points(Q[:, [0, 2]]), predicate="dwithin", distance=0.1)
        up = Q[q, 1] - flat[t, 0, 1] + ((Q[q] - flat[t, 0])[:, [0, 2]] * n[t][:, [0, 2]]).sum(1) / n[t, 1]
        out[q[(up > 0) & (up < PARAPET)]] = False
        return out

    for side, look, P in _insides(block, T, gf):
        left = np.ones(len(P), bool)
        for bid in sorted(S, key=lambda b: -S[b][1]):         # the upper building first
            V, base, plan = S[bid]
            m = left & (P[:, 1] > base - 0.6) & (P[:, 1] < V[..., 1].max() + 0.5)
            m[m] = shapely.contains_xy(plan, P[m][:, 0], P[m][:, 2])
            left &= ~m
            if m.sum() * CELL ** 2 > max(LEAST, found.get(bid, (0,))[0]):
                m[m] = within(bid, P[m] - 0.5 * look, look)         # just before the eye meets the wall
            size = m.sum() * CELL ** 2
            if size > max(LEAST, found.get(bid, (0,))[0]):
                found[bid] = (round(float(size), 1), side, tuple(np.round(P[m][m.sum() // 2], 1).tolist()))
    return found


if __name__ == "__main__":
    import check_shells as C
    from ground_facts import GroundFacts
    name = sys.argv[1]
    where = Path(sys.argv[sys.argv.index("--dir") + 1]) if "--dir" in sys.argv else B.OUT
    mid = np.array(B.placements.manifest(name)["center"], float)
    tris = np.vstack([(v[0] + mid)[v[2]] for k, v in C.read_glb(where / f"{name}.glb").items() if k != "TodoMark"])
    for i, (size, side, p) in sorted(holes(name, tris, GroundFacts()).items(), key=lambda e: -e[1][0]):
        print(f"{name} {i}: {size} m2 seen from azimuth {side[0]}, elevation {side[1]}, near {p}")
