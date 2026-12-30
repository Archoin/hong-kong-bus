"""Street level of a trial block (used by fit_parametric.py --street).

  clear_shop_walls  the survey carries the side walls of many houses out to the line of the overhanging upper floors, up to 2.8 m in front of
                    the shops. Photos show none there. They go, up to the underside of the overhang; the shop's wall and the ceiling are closed.
  flat_fronts       behind marked shops and doors: one flat wall down into the pavement, nothing hanging down in front of it
  clear_bumps       only for a storey too low for a template (fit_parametric.template_storey builds all others, without the survey's boxes and stubs):
                    its small boxes and stubs on the walls go, if no marked sign or ad is on them
  paving            the bare strip between such a front and the mapped pavement
  todo_panels       "TODO: ..." panels where the real fronts have a shop, name board, sign, ad, door or awning (tools/source/city/marks/<block>.json)
  pergola           a garden pergola with planting, for a model that tools/source/city/not_buildings.json lists as one
"""
import json
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, shape

import build_shells as B
import free_space as FS
import integrity as I

UP, frames, pavement = I.UP, I.frames, I.pavement
GROUND = "ShellGround"
FILL = 0.03          # m the new ceiling and wall lie behind the edges of the cut, so that no gap shows


def outside(tri, planes):
    """The parts of a triangle (corners with any attributes, position first) outside the convex body {x: n.x <= d for (n, d) in planes}."""
    out, poly = [], list(tri)
    for n, d in planes:
        h = [float(p[:3] @ n) - d for p in poly]
        keep, rest = [], []
        for p, q, a, b in zip(poly, poly[1:] + poly[:1], h, h[1:] + h[:1]):
            (rest if a > 0 else keep).append(p)
            if (a > 0) != (b > 0):
                x = p + (q - p) * (a / (a - b))
                keep.append(x), rest.append(x)
        out += [np.array([rest[0], rest[i], rest[i + 1]]) for i in range(1, len(rest) - 1)]
        poly = keep
        if len(poly) < 3:
            break
    return [t for t in out if np.linalg.norm(np.cross(t[1, :3] - t[0, :3], t[2, :3] - t[0, :3])) > 1e-7]


def carve(A, mat, own, body, centre, reach, facing=None):
    """Cuts the convex body out of the triangles A near centre; facing: only those that look that way or stand square to it (no decks, no backs)."""
    T = A[..., :3]
    hit = np.where((np.linalg.norm(T.mean(1) - centre, axis=1) < reach) & np.all([(T @ m).min(1) < d - 1e-4 for m, d in body], axis=0))[0]
    if facing is not None:
        N = np.cross(T[hit, 1] - T[hit, 0], T[hit, 2] - T[hit, 0])
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        hit = hit[(N[:, 1] < 0.5) & (N @ facing > -0.3)]
    parts = [outside(A[i], body) for i in hit]
    n = [len(p) for p in parts]
    keep = np.ones(len(A), bool)
    keep[hit] = False
    more = [t for p in parts for t in p]
    return np.concatenate([A[keep], np.array(more).reshape(-1, *A.shape[1:])]), np.r_[mat[keep], np.repeat(mat[hit], n)], np.r_[own[keep], np.repeat(own[hit], n)]


def square(like, corners, normal):
    """Two triangles from four (position, uv), facing normal, with the other attributes of the corner like[0]."""
    q = []
    for x, uv in corners:
        v = like[0].copy()
        v[:3], v[3:6], v[6:8] = x, normal, uv
        q.append(v)
    out = [np.array([q[i] for i in t]) for t in ((0, 1, 2), (0, 2, 3))]
    return np.array([t if np.cross(t[1, :3] - t[0, :3], t[2, :3] - t[0, :3]) @ normal > 0 else t[::-1] for t in out])


def clear_shop_walls(M, own, rows, block):
    """Removes those walls from the street storey M (corners with attributes, material, owner). Returns the owner list and what was done."""
    fronts, number = I.shop_fronts(block), {r["id"]: k for k, r in enumerate(rows)}
    todo = [(number[b], f) for b, L in fronts.items() if b in number for f in L]
    A, mat, own, done, blocked = M.corners, M.mat.copy(), own.copy(), [], {}
    for b, f in todo:
        for w in I.shop_walls(A[..., :3], f):
            blocked.setdefault((b, f[5]), []).append(w)
    for (b, bay), walls in blocked.items():
        f = next(f for k, f in todo if f[5] == bay)
        o, a, n, u0, u1 = f[:5]
        for p, q, d0, far in walls:
            T = A[..., :3]
            now = I.shop_walls(T, f)                                          # the shop next door may have cleared it already
            if not any(min(q, x[1]) - max(p, x[0]) > 0.02 for x in now):
                continue
            at = lambda u, out, y: o + a * u + n * (d0 + out) + UP * y
            # The underside of the overhang on either side of the wall, halfway out: the wall goes up to the lower one.
            tops = [I.cast(T, at(u, k * (far - d0), 1.5), UP)[0] + 1.5 for u in (p - 0.25, q + 0.25) for k in (0.35, 0.7)]
            tops = [t for t in tops if t < 8]
            if not tops:
                continue
            top, out = min(tops), far - d0
            _, k = I.cast(T, at((u0 + u1) / 2, 3.0, 1.0), -n)                 # the shop's wall lends its material
            p, q = p - 0.03, q + 0.03
            body = [(-a, -(o + a * (p - 0.12)) @ a), (a, (o + a * (q + 0.12)) @ a), (-n, -(o + n * (d0 + 0.02)) @ n), (n, (o + n * (far + 0.2)) @ n), (UP, o[1] + top)]
            c = T.mean(1) - at((p + q) / 2, out / 2, top / 2)
            hit = np.where((np.linalg.norm(c, axis=1) < 12) & np.all([(T @ m).min(1) < d - 1e-4 for m, d in body], axis=0))[0]
            new, new_m, new_o = [], [], []
            for i in hit:
                L = outside(A[i], body)
                new += L
                new_m += [mat[i]] * len(L)
                new_o += [own[i]] * len(L)
            like = A[k][0]

            def face(corners, normal):
                q4 = []
                for uu, oo, yy in corners:
                    v = like.copy()
                    v[:3], v[3:6], v[6:8] = at(uu, oo, yy), normal, (uu, yy if abs(normal[1]) < 0.5 else oo)
                    q4.append(v)
                for t in ((0, 1, 2), (0, 2, 3)):
                    t = np.array([q4[x] for x in t])
                    if np.cross(t[1, :3] - t[0, :3], t[2, :3] - t[0, :3]) @ normal < 0:
                        t = t[::-1]
                    new.append(t), new_m.append(mat[k]), new_o.append(b)
            face([(p - FILL, 0.02, -0.4), (q + FILL, 0.02, -0.4), (q + FILL, 0.02, top + FILL), (p - FILL, 0.02, top + FILL)], n)
            face([(p - FILL, 0, top), (q + FILL, 0, top), (q + FILL, out, top), (p - FILL, out, top)], -UP)
            keep = np.ones(len(A), bool)
            keep[hit] = False
            A = np.concatenate([A[keep], np.array(new)])
            mat, own = np.r_[mat[keep], new_m], np.r_[own[keep], new_o]
            done.append({"bay": bay, "wide_m": round(q - p, 2), "out_m": round(out, 2), "high_m": round(top, 2)})
    M.corners, M.T, M.mat = A, A[..., :3], mat
    return own, done


def flat_fronts(M, own, rows, block, gf, level):
    """The street storey behind the marked shops and doors (without marks: the shops of the frontage record) becomes one flat wall that runs down into the pavement: no piers, niches, steps or
    wall ends of the survey behind a panel or in front of it. The wall ends at the first ceiling (overhang, canopy, deep name board), else with
    the storey. Pillars of an arcade stay. level: {building: top of its street storey}. Returns the owner list and what was done."""
    number, done, walls = {r["id"]: k for k, r in enumerate(rows)}, [], []
    A, mat = M.corners, M.mat.copy()
    st = 0.05
    marked = (B.ROOT / f"tools/source/city/marks/{block}.json").exists()
    for f in frames(block):
        fronts = sorted(m[1:] for m in f["marks"] if m[0] in ("shopfronts", "doors") and m[3] < 1)
        if not marked:                                                         # a block nobody has marked yet: the shops of the frontage record
            fronts = sorted((u0 + 0.1, u1 - 0.1, foot, 2.6) for u0, u1, foot, _ in f["shops"])
        if not fronts or f["building"] not in number:
            continue
        o, r, n, w, b = f["o"], f["right"], f["n"], f["w"], number[f["building"]]
        at = lambda u, out, y: o + r * u + n * out + UP * y
        storey = level.get(f["building"], o[1] + 4.5) - o[1] + 0.3
        near = np.linalg.norm(A[..., :3].mean(1) - at(w / 2, 0, 0), axis=1) < w / 2 + 25
        own_wall = A[near]
        T = own_wall[..., :3]
        D = I.depth_map(T, o, r, n, (0, w), (0.3, 7))
        band = lambda u0, u1, y1: D[:max(1, int((y1 - 0.3) / st)), int(u0 / st):max(int(u0 / st) + 1, int(u1 / st))]
        mid = lambda x: float(np.median(x[np.isfinite(x)])) if np.isfinite(x).any() else None

        def stands(x):                                                         # the frame round an opening counts, not a niche in it
            x = x[np.isfinite(x)]
            if not len(x):
                return None
            m, q = np.median(x), np.quantile(x, 0.85)
            return float(q if q < m + 1.4 else m)
        depth = [stands(band(u0, u1, y1 - 0.1)) for u0, u1, _, y1 in fronts]
        # A shop or door whose wall lies over 2 m behind the next one's, or has none, is an opening the survey found in a closed front.
        line, closed = [d for d in depth if d is not None], set()
        for i, d in enumerate(depth):
            beside = [depth[j] for j in (i - 1, i + 1) if 0 <= j < len(depth) and depth[j] is not None]
            if line and beside and (d is None or max(beside) - d > 2):
                depth[i] = max(beside)
                closed.add(fronts[i])
        # Fronts within a metre of each other in depth are one wall.
        runs = []
        for m, d in zip(fronts, depth):
            if d is None:
                continue
            if runs and abs(d - runs[-1][-1][1]) < 1.0 and m[0] - runs[-1][-1][0][1] < 2.5:
                runs[-1].append((m, d))
            else:
                runs.append([(m, d)])
        down = T[(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])[:, 1] < 0) & (np.ptp(T[..., 1], axis=1) < 0.4)]          # undersides
        for i, run in enumerate(runs):
            lo, hi = run[0][0][0], max(m[1] for m, _ in run)
            lo, hi = 0.0 if lo < 0.9 and i == 0 else lo - 0.05, w if w - hi < 0.9 and i == len(runs) - 1 else hi + 0.05
            # The side can be longer than the wall at street level (it is as long as the floors above): the front ends where the wall does.
            some = [int((m[0] + m[1]) / 2 / st) for m, _ in run]
            wall = np.isfinite(D[:34]).mean(0) > 0.5
            i0, i1 = int(lo / st), min(D.shape[1], int(np.ceil(hi / st)))
            for j in range(max(some), i1):
                if not wall[j:j + 6].any() and run[-1][0] not in closed:
                    hi = max(j * st, run[-1][0][0] + 0.5)
                    break
            for j in range(min(some), i0, -1):
                if not wall[max(j - 5, 0):j + 1].any() and run[0][0] not in closed:
                    lo = min((j + 1) * st, run[0][0][1] - 0.5)
                    break
            if hi - lo < 0.6:                                                  # no wall there at street level: nothing to put a front on
                continue
            head = max(m[3] for m, _ in run)
            d = max(x for _, x in run)
            piers = np.array([mid(D[:38, k:k + 1]) if np.isfinite(D[:38, k]).any() else -9 for k in range(int(lo / st), min(D.shape[1], int(hi / st)))])
            d = max([d, *piers[(piers < d + 0.6)]])                            # flush with the piers
            # But the front stays off the mapped pavement, where the survey leaves that free.
            back = min([x for _, x in run] + [x for m, _ in run if m not in closed and (x := mid(band(m[0], m[1], m[3] - 0.1))) is not None and x > d - 1])
            u_ = np.arange(lo + 0.1, hi, 0.25)
            for k in np.arange(d, back, -0.05):
                X = np.array([at(u, k - 0.03, 0) for u in u_])
                if (np.asarray(gf.cls(X[:, 0], X[:, 2])).astype(int) > 0).mean() < 0.15:
                    break
                d = float(max(k - 0.05, back))
            foot = pavement(f, gf, lo, hi, d)[0] - 0.5
            # What is over each stretch of the front; a beam or board less deep than this goes flat with it.
            us = np.arange(lo + 0.1, hi, 0.2)
            top = np.array([min(storey, head - 0.3 + I.cast(down, at(u, d + 0.85, head - 0.3), UP)[0]) for u in us])
            low = np.r_[True, np.abs(np.diff(top)) > 0.06, True]               # a bracket or the end of a board less than 0.9 m wide is no ceiling
            for s, e in zip(np.where(low[:-1])[0], np.where(low[1:])[0] + 1):
                sides = [top[k] for k in (s - 1, e) if 0 <= k < len(top)]
                if e - s < 5 and sides and top[s] < min(sides) and e - s < len(top):
                    top[s:e] = min(sides)
            cuts = [lo]
            for k in range(1, len(us)):
                if abs(top[k] - top[k - 1]) > 0.06 and us[k] - 0.1 - cuts[-1] > 0.25:
                    cuts.append(us[k] - 0.1)
            cuts.append(hi)
            for p, q in zip(cuts, cuts[1:]):
                k = (us > p) & (us < q)
                if not k.any():
                    continue
                y = float(top[k].min())
                like = own_wall[I.cast(own_wall[..., :3], at((p + q) / 2, d + 0.9, 1.2), -n)[1]]
                # Behind the wall the cut narrows by 45 degrees at both ends, so that the wall round a corner stays.
                ends = [(-(r + n), -at(p + 0.03, d, 0) @ (r + n))] if p == lo else []
                ends += [(r - n, at(q - 0.03, d, 0) @ (r - n))] if q == hi else []
                bodies = [[*ends, (-r, -at(p, 0, 0) @ r), (r, at(q, 0, 0) @ r), (-n, -at(0, d - 1.6, 0) @ n), (n, at(0, d + 0.005, 0) @ n), (UP, at(0, 0, y)[1])],
                          [(-r, -at(p - 0.02, 0, 0) @ r), (r, at(q + 0.02, 0, 0) @ r), (-n, -at(0, d + 0.005, 0) @ n), (n, at(0, d + 0.9, 0) @ n), (UP, at(0, 0, y)[1])]]
                # Nothing hangs down in front of the shops either; pillars and next walls that reach the ground stay.
                e = [-0.3 if p == 0 else p, w + 0.3 if q == w else q]
                X = I.depth_map(T, o, r, n, e, (0.3, 2.0))
                free = np.r_[False, ~(X > d + 0.9).all(0), False].astype(int)
                for i0, i1 in zip(np.where(np.diff(free) == 1)[0], np.where(np.diff(free) == -1)[0]):
                    if i1 - i0 > 4:
                        bodies.append([(-r, -at(e[0] + i0 * st, 0, 0) @ r), (r, at(e[0] + i1 * st, 0, 0) @ r), (-n, -at(0, d + 0.8, 0) @ n), (n, at(0, d + 3.5, 0) @ n),
                                       (UP, at(0, 0, y)[1])])
                for i, body in enumerate(bodies):                              # behind the wall a sunken terrace keeps its floor
                    A, mat, own = carve(A, mat, own, body, at((p + q) / 2, d, 1.5), (q - p) / 2 + 10, n if i == 0 else None)
                new = [square(like, [(at(u, d, v), (u, v)) for u, v in ((p, foot), (q, foot), (q, y), (p, y))], n)]
                if y >= storey - 1e-6:                                         # nothing above: the wall gets a top
                    new.append(square(like, [(at(u, v, y), (u, v)) for u, v in ((p, d - 0.8), (q, d - 0.8), (q, d), (p, d))], UP))
                for u, side, k in ((lo, -1, p == lo), (hi, 1, q == hi)):       # its ends, where the next wall lies further back
                    j = int(u / st) + (0 if side > 0 else -1)
                    beside = mid(D[:38, j:j + 1]) if 0 <= j < D.shape[1] else piers[-1 if side > 0 else 0]
                    if k and beside is not None and -4 < beside < d - 0.03:
                        new.append(square(like, [(at(u, v, z), (v, z)) for v, z in ((beside - 0.02, foot), (d, foot), (d, y), (beside - 0.02, y))], r * side))
                # Boards the cut went through get an underside.
                N = I.depth_map(A[np.linalg.norm(A[..., :3].mean(1) - at((p + q) / 2, 0, y), axis=1) < q - p + 12][..., :3], o, r, n, (e[0], e[1]), (y + 0.02, y + 0.07))[0]
                under = A[(np.cross(A[:, 1, :3] - A[:, 0, :3], A[:, 2, :3] - A[:, 0, :3])[:, 1] < 0)][..., :3]
                under = under[np.linalg.norm(under.mean(1) - at((p + q) / 2, 0, y), axis=1) < q - p + 12]
                on = np.r_[False, (N > d + 0.03) & (N < d + 3.6), False].astype(int)
                for i0, i1 in zip(np.where(np.diff(on) == 1)[0], np.where(np.diff(on) == -1)[0]):
                    out = float(np.median(N[i0:i1]))
                    if I.cast(under, at(e[0] + (i0 + i1) / 2 * st, (d + out) / 2, y - 0.1), UP)[0] > 0.2:
                        new.append(square(like, [(at(e[0] + u * st, v, y), (u * st, v)) for u, v in ((i0, d), (i1, d), (i1, out), (i0, out))], -UP))
                walls += [(t, b) for q4 in new for t in q4]
            done.append({"side": f["id"], "from": round(lo, 2), "to": round(hi, 2), "stands_out": round(d, 2), "plan": shapely.Polygon([at(u, k, 0)[[0, 2]] for u, k in ((lo - 0.05, d), (hi + 0.05, d), (hi + 0.05, d + 0.9), (lo - 0.05, d + 0.9))]), "top": sorted(set(np.round(top, 1).tolist()))})
    if walls:                                                                  # last, so that no cut for the next side touches them
        A = np.concatenate([A, [t for t, _ in walls]])
        mat, own = np.r_[mat, np.full(len(walls), M.names.index(GROUND))], np.r_[own, [b for _, b in walls]]
    M.corners, M.T, M.mat = A, A[..., :3], mat
    return own, done


def small_things(T, f, high, st=0.05):
    """What stands out from the wall of side f between 0.3 m and high: under 2.6 m wide and 2.2 m high, 8 cm or more in front of what is round it, not
    standing on the ground, without a marked sign, ad, name board or awning on it. T: the triangles of the house.
    Gives (place in the maps, its cells, map of the wall without it, depth map, from, to, bottom, top)."""
    from scipy import ndimage as nd
    w = f["w"]
    D = I.depth_map(T, f["o"], f["right"], f["n"], (-0.6, w + 0.6), (0.3, high), near=5, back=-3)       # 0.6 m past the corners: a stub may go round
    Z, side = np.where(np.isfinite(D), D, -3.0), int(round(0.6 / st))
    Y = Z[:, side:-side]
    E = np.pad(np.pad(Y, ((60, 0), (0, 0)), mode="edge"), ((0, 60), (60, 60)), constant_values=-3.0)       # down it goes on; a stub under an overhang ends with the storey
    wide, tall = (nd.grey_opening(E, size=k)[60:-60, 60:-60] for k in ((1, int(2.6 / st)), (int(2.2 / st), 1)))
    base = np.pad(np.maximum(wide, tall), ((0, 0), (side, side)), mode="edge")
    lab, _ = nd.label(Z - base > 0.08)
    for k, s in enumerate(nd.find_objects(lab), 1):
        m = lab[s] == k
        y0, y1, u0, u1 = (0.3 + s[0].start * st, 0.3 + s[0].stop * st, s[1].start * st - 0.6, s[1].stop * st - 0.6)
        if m.sum() * st * st < 0.01 or y0 < 0.65 or np.median(base[s][m]) < -2.5:
            continue
        if (u1 <= 0.02 or u0 >= w - 0.02) and (u0 < -0.57 or u1 > w + 0.57):        # past the corner, and it goes on: the next side of the house
            continue
        on = sum(max(0, min(u1, q[2]) - max(u0, q[1])) * max(0, min(y1, q[4]) - max(y0, q[3])) for q in f["marks"] if q[0] not in ("shopfronts", "doors"))
        if on <= 0.4 * (u1 - u0) * (y1 - y0):
            yield s, m, base, Z, u0, u1, y0, y1


def clear_bumps(M, own, rows, block, level, only=None):
    """Takes the small things off the walls of the street storey that the survey left standing out: boxes, stubs of brackets, bits of boards. Almost
    none is part of a house; the signs among them come back as signs of their own (build_frontage.py, todo_panels). Small: under 2.6 m wide and
    2.2 m high, 8 cm or more in front of what is round it, and not standing on the ground. What carries a marked sign, ad, name board or awning stays.
    Returns the owner list and [(side, from, to, bottom, top, how far it stood out)]."""
    number, done, st = {r["id"]: k for k, r in enumerate(rows)}, [], 0.05
    A, mat = M.corners, M.mat.copy()
    for f in frames(block):
        if f["building"] not in number or only is not None and f["building"] not in only:
            continue
        o, r, n, w, b = f["o"], f["right"], f["n"], f["w"], number[f["building"]]
        at = lambda u, y, out: o + r * u + UP * y + n * out
        high = level.get(f["building"], o[1] + 5.0) - o[1] + 0.3
        for _ in range(2):                                                    # one thing may stand on another
            near = np.linalg.norm(A[..., :3].mean(1) - at(w / 2, 0, 0), axis=1) < w / 2 + 25
            mine = near & (own == b)
            bodies = []
            for s, m, base, Z, u0, u1, y0, y1 in small_things(A[mine][..., :3], f, high):
                # What is behind it changes along it (the head of a pillar reaches past the pillar on both sides): one cut for each stretch.
                cols = np.where(m.any(0))[0]
                deep = np.array([float(np.quantile(base[s][:, k][m[:, k]], 0.9)) for k in cols])
                far = float(Z[s][m].max())
                deep = np.where(far - deep > 1.5, -99.0, deep)
                ends = np.r_[0, np.where(np.abs(np.diff(deep)) > 0.12)[0] + 1, len(cols)]
                for a_, b_ in zip(ends, ends[1:]):
                    back = float(np.median(deep[a_:b_]))
                    e0, e1 = u0 + cols[a_] * st - (0.04 if a_ == 0 else 0), u0 + (cols[b_ - 1] + 1) * st + (0.04 if b_ == len(cols) else 0)
                    bodies.append((e0, e1, y0 - 0.04, y1 + 0.04, back if back > -50 else far - 1.5, far, back > -50))
            if not bodies:
                break
            for u0, u1, y0, y1, back, far, wall in bodies:
                here = A[np.linalg.norm(A[..., :3].mean(1) - at((u0 + u1) / 2, (y0 + y1) / 2, 0), axis=1) < 15]
                like = here[I.cast(here[..., :3], at((u0 + u1) / 2, (y0 + y1) / 2, far + 0.5), -n)[1]]
                body = [(-r, -at(u0, 0, 0) @ r), (r, at(u1, 0, 0) @ r), (-UP, -at(0, y0, 0)[1]), (UP, at(0, y1, 0)[1]), (-n, -at(0, 0, back + 0.03) @ n), (n, at(0, 0, far + 0.1) @ n)]
                A, mat, own = carve(A, mat, own, body, at((u0 + u1) / 2, (y0 + y1) / 2, back), 12)
                X = I.depth_map(A[np.linalg.norm(A[..., :3].mean(1) - at((u0 + u1) / 2, (y0 + y1) / 2, 0), axis=1) < 15][..., :3], o, r, n, (u0, u1), (y0, y1), near=5, back=-5)
                if wall and (X[:, max(0, int(-u0 / st) + 1):max(1, int((min(u1, w) - u0) / st))] < back - 0.06).any():                                   # the thing was the wall: close it
                    q = square(like, [(at(u, y, back + 0.028), (u, y)) for u, y in ((max(u0, 0), y0), (min(u1, w), y0), (min(u1, w), y1), (max(u0, 0), y1))], n)
                    A, mat, own = np.concatenate([A, q]), np.r_[mat, [M.names.index(GROUND)] * len(q)], np.r_[own, [b] * len(q)]
                done.append((f["id"], round(u0, 2), round(u1, 2), round(y0, 2), round(y1, 2), round(far - back, 2)))
    M.corners, M.T, M.mat = A, A[..., :3], mat
    return own, done


PAVING = {"C": "#9c6a5b"}                                                       # clay brick; else slabs (colours: scripts/city_ground.gd)


def paving(block, made, gf, rgb):
    """The bare strip between a flat front and the mapped pavement, paved like that pavement and level with its inner edge: [surface of join].
    In the game itself tools/city/ground_floors.py does this once the walls are final."""
    F, P, C = {f["id"]: f for f in frames(block)}, [], []
    for m in made:
        f, d = F[m["side"]], m["stands_out"]
        at = lambda u, out: f["o"] + f["right"] * u + f["n"] * out
        steps, row = np.arange(0.05, 4.5, 0.05), []
        us = np.linspace(m["from"], m["to"], max(2, int((m["to"] - m["from"]) / 0.4) + 1))
        for u in us:
            X = np.array([at(min(max(u, m["from"] + 0.05), m["to"] - 0.05), d + k) for k in steps])
            kind, h = np.asarray(gf.cls(X[:, 0], X[:, 2])).astype(int), np.asarray(gf.height(X[:, 0], X[:, 2]), float)
            k = np.where(kind > 0)[0]
            row.append((steps[k[0]] + 0.12, float(np.nanmax(h[k[0]:k[0] + 5]))) if len(k) and k[0] > 1 and kind[k[0]] == 2 and np.isfinite(h[k[0]:k[0] + 5]).any() else None)
        for i, x in enumerate(row):                                            # a gap of a step or two between paved stretches is paved too
            if x is None:
                k = [j for j in range(max(0, i - 2), min(len(row), i + 3)) if row[j]]
                row[i] = tuple(row[min(k, key=lambda j: abs(j - i))]) if k and i not in k else None
        us = us.copy()
        us[0], us[-1] = us[0] - 0.12, us[-1] + 0.12                            # and the joint with the next house
        near = shapely.Polygon([at(u, k)[[0, 2]] for u, k in ((us[0], d), (us[-1], d), (us[-1], d + 5), (us[0], d + 5))])
        colour = rgb(PAVING.get(B.ground_floors._paver(near), "#9e9c97"))
        for a, b, p, q in zip(us, us[1:], row, row[1:]):
            if p and q:
                k = [at(u, x) * [1, 0, 1] + UP * (y + lift) for u, x, y, lift in ((a, d - 0.03, p[1], 0.0), (b, d - 0.03, q[1], 0.0), (b, d + q[0], q[1], 0.008), (a, d + p[0], p[1], 0.008))]
                t = np.array([k[i] for i in (0, 1, 2, 0, 2, 3)])
                P.append(t if np.cross(t[1] - t[0], t[2] - t[0])[1] > 0 else t[[0, 2, 1, 3, 5, 4]])
                C.append(np.tile([*colour, 1.0], (6, 1)))
    if not P:
        return []
    P = np.concatenate(P)
    n = len(P)
    return [("V4Trim", P, np.tile(UP, (n, 1)).astype(np.float32), P[:, [0, 2]].astype(np.float32), np.zeros((n, 2), np.float32), np.concatenate(C), np.arange(n))]


def hanging_signs(f, D, st, u_, y_):
    """The survey's hanging signs of a side that are signs: [(left, right, bottom, top, from, to)]. The survey tool also calls blade: the end of
    a wide board, a bracket under half a metre high, and the end of a wall (found from 2.2 m up, where that tool starts to look)."""
    groups = []
    for c in f["blades"]:
        g = next((g for g in groups if abs(g[-1][2] - c[2]) < 0.05 and abs(g[-1][3] - c[3]) < 0.05 and c[0] - g[-1][1] < 0.06), None)
        g.append(c) if g else groups.append([c])
    out = []
    for g in groups:
        u0, u1, v0, v1, w0, w1 = g[0][0], g[-1][1], g[0][2], g[0][3], g[0][4], max(c[5] for c in g)
        if v0 < 2.25 or v1 - v0 < 0.5 or w1 - w0 < 0.3:
            continue
        rows = D[max(0, int((v0 + 0.1 - y_) / st)):max(1, int((v1 - 0.1 - y_) / st))]
        mass = np.median(np.where(np.isfinite(rows), rows, -9), axis=0) > w0 + 0.6 * (w1 - w0)
        if len(g) < 3:                                                         # as thick as it really is; a metre and more is a board
            i, j = max(0, int((u0 - u_) / st)), min(len(mass) - 1, int((u1 - u_) / st))
            while i > 0 and mass[i - 1]:
                i -= 1
            while j < len(mass) - 1 and mass[j + 1]:
                j += 1
            if mass[i:j + 1].any():
                u0, u1 = min(u0, u_ + i * st), max(u1, u_ + (j + 1) * st)
            if u1 - u0 > 0.7:
                continue
        out.append((g, u0, u1, v0, v1, w0, w1))
    return out


def beside_shops(u, v0, fronts, w):
    """Where a hanging sign at u goes so that it does not cut through a shop front or name board: the nearest gap between two shops or end of
    the row (a sign wholly above everything at its place stays)."""
    if not any(a + 0.25 < u < b - 0.25 and v0 < top for a, b, top in fronts):
        return u
    e = sorted((a, b) for a, b, _ in fronts)
    gaps = [max(e[0][0] - 0.1, 0.1), min(max(b for _, b in e) + 0.1, w - 0.1)]
    gaps += [(b + c) / 2 for (_, b), (c, _) in zip(e, e[1:]) if c > b - 0.05 and not any(p + 0.05 < (b + c) / 2 < q - 0.05 for p, q in e)]
    return min(gaps, key=lambda g: abs(g - u))


def fit_board(D, z, box, st, u_, y_, taken, w):
    """A mark on a board that stands out: the whole face of the board, up to the next mark. On a flat wall: the mark as measured."""
    k = [int(round((box[0] - u_) / st)), int(round((box[1] - u_) / st)), int(round((box[2] - y_) / st)), int(round((box[3] - y_) / st))]
    same = np.abs(np.where(np.isfinite(D), D, -99) - z) < 0.05

    def line(side, i):
        a = same[max(k[2], 0):k[3], i] if side < 2 else same[i, max(k[0], 0):k[1]]
        return float(a.mean()) if a.size else 0.0

    def edge(side, limit):
        step, end = (-1, 1, -1, 1)[side], D.shape[1 if side < 2 else 0]
        i = k[side] - (1 if step > 0 else 0)                                   # the outermost line inside the mark
        while line(side, i) < 0.6 and abs(i - k[side]) < limit:
            i -= step
        else_ = i
        while 0 <= i + step < end and line(side, i + step) >= 0.6 and abs(i + step - k[side]) <= limit:
            if side < 2 and taken[max(k[2], 0):k[3], i + step].any():
                return i + (1 if step > 0 else 0), True
            i += step
        found = abs(i + step - k[side]) <= limit or not 0 <= i + step < end
        return (i if found else else_) + (1 if step > 0 else 0), found
    lo, a = edge(2, int(0.9 / st))
    hi, b = edge(3, int(0.9 / st))
    if not (a and b):
        return box
    k[2], k[3] = lo, hi
    k[0], k[1] = (edge(i, int(2.0 / st))[0] for i in (0, 1))
    if k[1] - k[0] < 4 or k[3] - k[2] < 4:
        return box
    return max(u_ + k[0] * st, 0.0), min(u_ + k[1] * st, w), y_ + k[2] * st, y_ + k[3] * st


def todo_panels(block, T, rgb, gf, plain=(), slots=None):
    """Surfaces of the "TODO: ..." panels in the form of fit_parametric.join. T: everything built.
    A shop or door panel stands on the pavement (its foot runs into a sloping one), a name board, sign or ad covers the whole face of the board
    it is on, a board beside a name board without a mark of its own gets a sign (not in the plain buildings, whose storey comes from templates and has no
    boards), a hanging sign keeps clear of the shops.
    Each goes where there is room for it (free_space.py): it moves out from the wall or gives up a strip at its edge until it cuts through nothing and
    nothing hides it. One that fits nowhere is left out.
    slots: a list that gets every panel's place and size, {"building", "side", "kind", "corner" (lower left, as one reads it), "right", "normal", "w", "h"}."""
    P, N, UV, UV2, C, count = [], [], [], [], [], {}
    st, u_, y_ = 0.05, -1.0, -1.5

    def panel(o, right, n, w, h, kind):                                       # o: lower left corner as one reads it
        k, colour = B.MARKS[kind]
        uv = np.array([[0, 0], [w, 0], [w, h], [0, 0], [w, h], [0, h]], float)
        P.append(o + uv[:, :1] * right + uv[:, 1:] * UP)
        N.append(np.tile(n, (6, 1)))
        UV.append(uv)
        UV2.append(np.tile([B.STEP_ID * k + w, h], (6, 1)))
        C.append(np.tile([*rgb(colour), 1.0], (6, 1)))
        count[kind] = count.get(kind, 0) + 1
        if slots is not None:
            slots.append({"building": f["building"], "side": f["id"], "kind": kind, "corner": o, "right": right, "normal": n, "w": w, "h": h, "pavement": float(f["o"][1])})
    centre = np.array(B.placements.manifest(block)["center"], float)
    import overlaps
    sp, bodies, left = FS.Space(np.concatenate([T, FS.surroundings(block, overlaps.walls, centre)[1] + centre])), [], []
    placed = []

    def put(f, u0, u1, y0, y1, z, kind, walk=-9.0):
        """The panel at its measured place, or as near to it as there is room."""
        o, r, n = f["o"], f["right"], f["n"]
        at, best = lambda u, y, out: o + r * u + UP * y + n * out, None
        stands = kind in ("shopfronts", "doors")
        spans = [(u0, u1)]
        run = sp.open_run(at(u0, y0 + 0.4 * stands, z + 0.02), r, n, u1 - u0, y1 - y0 - 0.4 * stands)
        if run and run[1] - run[0] < u1 - u0 - 0.05 and run[1] - run[0] > 0.5 * (u1 - u0):
            spans.insert(0, (u0 + run[0], u0 + run[1]))
        ups = [(0, k) for k in (0, 0.06, 0.12, 0.2, 0.35, 0.6)] if stands else [(0, 0), (0.1, 0), (0, 0.1), (0.2, 0), (0, 0.2), (0.35, 0), (0, 0.35)]
        for s0, s1 in spans:
            for c0, c1 in ((0, 0), (0.06, 0), (0, 0.06), (0.06, 0.06), (0.15, 0), (0, 0.15), (0.15, 0.15), (0.35, 0), (0, 0.35), (0.35, 0.35), (0.7, 0), (0, 0.7)):
                for b0, b1 in ups:
                    a, b, p, q = s0 + c0, s1 - c1, y0 + b0, y1 - b1
                    lost = 1 - (b - a) * (q - p) / ((u1 - u0) * (y1 - y0))
                    if b - a < 0.4 or q - p < 0.3 or lost > 0.6 or best and best[0] <= lost:
                        continue
                    for out in (0, 0.03, 0.07, 0.12, 0.2, 0.3, 0.45):
                        c = at(a, p, z + out)
                        t = np.array([c, c + r * (b - a), c + r * (b - a) + UP * (q - p), c + UP * (q - p)])[[0, 1, 2, 0, 2, 3]].reshape(2, 3, 3)
                        if best and best[0] <= lost + 0.4 * out:
                            break
                        if len(sp.crosses(t, r, n, foot=o[1] + max(p, walk) if stands else None)):
                            continue
                        lift = 0.35 if stands else 0.0                          # paving and a step may stand before its foot
                        if sp.hidden(c + UP * lift, r, n, b - a, q - p - lift)[0] > 0.03:
                            continue
                        best = (lost + 0.4 * out, c, a, b, p, q, t)
                        break
        if best is None:
            left.append((f["id"], kind, round(u0, 1), round(u1, 1)))
            return
        _, c, a, b, p, q, t = best
        for c0, r0, n0, w0, h0 in placed:                                         # a side of the next house right behind this one: the first panel stays
            d = c + r * (b - a) / 2 + UP * (q - p) / 2 - c0
            if n @ n0 > 0.8 and 0.02 < d @ n0 < 3 and -(b - a) / 2 < d @ r0 < w0 + (b - a) / 2 and -(q - p) / 2 < d[1] < h0 + (q - p) / 2:
                if min(w0, d @ r0 + (b - a) / 2) - max(0, d @ r0 - (b - a) / 2) > 0.15 * w0:
                    left.append((f["id"], kind, round(u0, 1), round(u1, 1)))
                    return
        placed.append((c, r, n, b - a, q - p))
        sp.add(t)
        panel(c, r, n, b - a, q - p, kind)
    for f in frames(block):
        o, r, n, w = f["o"], f["right"], f["n"], f["w"]
        if not f["marks"] and not f["blades"]:
            continue
        hung = []
        near = T[np.linalg.norm(T.mean(1) - (o + r * w / 2), axis=1) < w / 2 + 30]
        D = I.depth_map(near, o, r, n, (u_, w + 1.0), (y_, max([8.0, *(m[4] + 1.5 for m in f["marks"])])), near=7.0)
        cells = lambda u0, u1, y0, y1: (slice(max(0, int((y0 - y_) / st)), max(1, int((y1 - y_) / st))), slice(max(0, int((u0 - u_) / st)), max(1, int((u1 - u_) / st))))
        taken = np.zeros(D.shape, bool)
        ordered = sorted(f["marks"], key=lambda m: m[0] not in ("shopfronts", "doors"))
        for m in ordered:
            taken[cells(*m[1:])] = True
        names, wall = [], []
        for kind, u0, u1, y0, y1 in ordered:
            d = D[cells(u0, u1, y0, y1)]
            d = d[np.isfinite(d) & (d > -3.6)]                              # a shop can stand 3.5 m back under the floors above
            if not len(d):
                print(f"  {f['id']} {kind}: no wall there")
                continue
            z = float(np.median(np.round(d / 0.02) * 0.02))
            if kind in ("shopfronts", "doors") and y0 < 1:
                X = D[cells(u0, u1, y0 + 0.3, 2.0)]                            # the house next door may stand in front of the end of the shop
                seen = np.where((np.isfinite(X) & (X < z + 0.5)).any(0))[0]
                u0, u1 = (u0 + seen[0] * st, u1 - (X.shape[1] - 1 - seen[-1]) * st) if len(seen) else (u0, u1)
                y0 = pavement(f, gf, u0, u1, z)[0] - 0.05
                walk = max(pavement(f, gf, u0, u1, z + k)[1] for k in (0, 0.4))
                wall.append((u0, u1, z, y1))
            elif y0 > 1:
                taken[cells(u0, u1, y0, y1)] = False
                u0, u1, y0, y1 = fit_board(D, z, (u0, u1, y0, y1), st, u_, y_, taken, w)
                taken[cells(u0, u1, y0, y1)] = True
                names.append((u0, u1, y0, y1, z, kind))
                if kind in ("shop name", "awnings", "signs"):                  # no name hangs down before a shop
                    wall.append((u0, u1, z, y1))
            near_z = d[d <= z + 0.5]
            put(f, u0, u1, y0, y1, max(z, float(near_z.max()) if kind not in ("shopfronts", "doors") else z) + 0.06, kind, walk if kind in ("shopfronts", "doors") and y0 < 1 else -9.0)
        # A board beside a name board, at the same height and as far out, that has no mark.
        for u0, u1, y0, y1, z, kind in [x for x in names if x[5] == "shop name" and f["building"] not in plain]:
            for a, b in ((u0 - 1.6, u0), (u1, u1 + 1.6)):
                rows_ = cells(0, 1, y0 - 0.4, y1 + 0.4)
                a, b = max(a, 0), min(b, w)
                if b - a < 0.4:
                    continue
                X, off = D[rows_[0], cells(a, b, 0, 1)[1]], rows_[0].start
                free = (np.abs(np.where(np.isfinite(X), X, -99) - z) < 0.3) & ~taken[rows_[0], cells(a, b, 0, 1)[1]]
                cols = np.where(free.mean(0) > 0.3)[0]
                lines = np.where(free[:, cols].mean(1) > 0.8)[0] if len(cols) else cols
                base = max([x[2] for x in wall if x[0] < (a + b) / 2 < x[1]], default=None)
                if len(cols) * st < 0.4 or len(lines) * st < 0.35 or base is None or z - min(x[2] for x in wall) < 0.25:
                    continue
                p, q = a + cols[0] * st, a + (cols[-1] + 1) * st
                g, h = y_ + (off + lines[0]) * st, y_ + (off + lines[-1] + 1) * st
                if len(lines) == free.shape[0]:                                # part of a taller face, no board
                    continue
                if abs(g - y0) < 0.15 and abs(h - y1) < 0.15 and abs(float(np.median(X[lines][:, cols])) - z) < 0.05:       # the name board itself
                    continue
                zz = float(np.median(X[lines][:, cols]))
                put(f, p, q, g, h, zz + 0.06, "signs")
                taken[cells(p, q, g, h)] = True
        fronts = [(a, b, top) for a, b, _, top in wall]
        for g, u0, u1, v0, v1, w0, w1 in hanging_signs(f, D, st, u_, y_):
            u, half, best = (u0 + u1) / 2, min(max(0.06, (u1 - u0) / 2), 0.2), None
            far = o + r * u + n * w0
            wall = I.cast(near, far + UP * (v0 + v1) / 2 + n * 3.0, -n)[0]
            wall = w0 + 3.0 - wall if np.isfinite(wall) and wall < 4.5 else w0
            a, e = max(w0, wall) + 0.12, max(w0, wall) + 0.12 + min(max(w1 - w0, 0.4), 1.2)
            spots = [beside_shops(u, v0, fronts, w) if fronts else u, u]
            spots += [k + d for x in fronts for k, d in ((x[0], -half - 0.05), (x[1], half + 0.05))]
            for to in sorted(dict.fromkeys(spots), key=lambda k: abs(k - spots[0])):
                if abs(to - u) > 2.5 or not 0 <= to <= w or any(abs(to - k) < 0.9 and v0 < h1 and v1 > h0 for k, h0, h1 in hung):        # two side by side would hide each other
                    continue
                for up in (0.0, 0.2, 0.4, 0.8):
                    body = FS.box(o, r, n, (to - half, to + half), (v0 + up, v1 + up), (a, e))
                    if fronts and any(x[0] + 0.25 < to < x[1] - 0.25 and v0 + up < x[2] for x in fronts) or len(sp.crosses(body, r, n)):
                        continue
                    side = [(o + r * (to + k * (half + 0.012)) + UP * (v0 + up) + n * (a if np.cross(-r * k, UP) @ n > 0 else e), np.cross(-r * k, UP), r * k) for k in (1, -1)]
                    if any(sp.hidden(c, x, m, e - a, v1 - v0, ahead=0.6)[0] > 0.03 for c, x, m in side):
                        continue
                    best = side, body
                    break
                if best:
                    break
            if best is None:
                left.append((f["id"], "hanging sign", round(u, 1), round(v0, 1)))
                continue
            hung.append((to, v0 + up, v1 + up))
            for c, x, m in best[0]:
                panel(c, x, m, e - a, v1 - v0, "signs")
            count["signs"] -= 1
            sp.add(best[1])
            bodies.append(best[1])
            arm = [FS.box(o, r, n, (to - 0.015, to + 0.015), (v1 + up - 0.12, v1 + up - 0.09), (k, a)) for k in (a - 0.12, a - 0.05)]      # its bracket, from the wall or from the board there
            bodies += [k for k in arm if not len(sp.crosses(k, r, n))][:1]
    if left:
        print("panels left out, no room for them:", *left, sep="\n  ")
    if not P:
        return [], count
    more = []
    if bodies:
        X = np.concatenate(bodies)
        m = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
        inside = (m * (X.mean(1) - np.repeat([b.reshape(-1, 3).mean(0) for b in bodies], 12, axis=0))).sum(1) < 0
        X[inside] = X[inside][:, ::-1]
        m = np.where(inside[:, None], -m, m)
        m = np.repeat(m / np.linalg.norm(m, axis=1, keepdims=True), 3, axis=0).astype(np.float32)
        k = 3 * len(X)
        more = [("V4Trim", X.reshape(-1, 3), m, np.zeros((k, 2), np.float32), np.zeros((k, 2), np.float32), np.tile([*rgb("#6f6d69"), 1.0], (k, 1)), np.arange(k))]
    return more + [("TodoMark", np.concatenate(P), *(np.concatenate(x).astype(np.float32) for x in (N, UV, UV2)), np.concatenate(C), np.arange(6 * len(P)))], count


# ---------------------------------------------------------------- the garden

def _ball():
    g = (1 + 5 ** 0.5) / 2
    V = np.array([[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g], [0, 1, -g], [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]]) / (1 + g * g) ** 0.5
    F = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
    T = V[np.array(F)]
    m = [(T[:, i] + T[:, (i + 1) % 3]) / 2 for i in range(3)]
    T = np.concatenate([np.stack(x, 1) for x in ((T[:, 0], m[0], m[2]), (T[:, 1], m[1], m[0]), (T[:, 2], m[2], m[1]), (m[0], m[1], m[2]))])
    return T / np.linalg.norm(T, axis=2, keepdims=True)


BALL = _ball()


def pergola(mb, row, T, base, others, gf, rgb):
    """Posts where the survey has them, slats instead of the survey's solid slab, climbers on top, and a planted border with a low wall round it.
    References: tools/source/city/not_buildings.json. Invented: where exactly the bare slats and the bushes are, and the width of the border."""
    rnd = np.random.default_rng(B.seed_of(row["id"]))
    fp = shape(row["footprint_geometry"]).buffer(0)
    wood, dark, leaf = rgb("#b98f5c"), rgb("#7d5a3a"), [rgb(c) for c in ("#4f7a2c", "#5f8f33", "#3f6a2a", "#73a03c", "#4a7331")]
    top = float(T[..., 1].max())
    for t in T[(T[..., 1].max(1) < top - 0.1)]:                                # the posts, and the underside of the slab, which goes
        if not np.allclose(t[:, 1], t[0, 1]):
            mb.add_tri("V4Trim", *t, wood)

    def bar(p, q, w, y0, y1, c):
        d = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        s = np.array([-d[1], d[0]]) * w / 2
        k = [np.array([x[0], 0, x[1]]) for x in (p + s, q + s, q - s, p - s)]
        mid = sum(k) / 4
        for i in range(4):
            e, f = k[i], k[(i + 1) % 4]
            m = (e + f) / 2 - mid
            mb.add_quad("V4Trim", e + UP * y0, f + UP * y0, f + UP * y1, e + UP * y1, c, m / np.linalg.norm(m))
        mb.add_quad("V4Trim", *(v + UP * y1 for v in k), c, UP)
        mb.add_quad("V4Trim", *(v + UP * y0 for v in k), c, -UP)

    def leaves(x, z, y, r, flat=0.7):
        turn = rnd.uniform(0, 2 * math.pi)
        R = np.array([[math.cos(turn), 0, math.sin(turn)], [0, 1, 0], [-math.sin(turn), 0, math.cos(turn)]])
        V, inv = np.unique(np.round(BALL.reshape(-1, 3), 4), axis=0, return_inverse=True)
        V = V * rnd.uniform(0.8, 1.15, (len(V), 1)) * [r, r * flat, r]
        c = np.array(leaf[rnd.integers(len(leaf))])
        for t in (V @ R.T)[inv.reshape(-1)].reshape(-1, 3, 3) + [x, y, z]:
            mb.add_tri("V4Trim", *t, tuple(c * rnd.uniform(0.85, 1.1)))
    rim = fp.simplify(0.03).exterior
    pts = np.array(rim.segmentize(1.0).coords)
    for p, q in zip(pts[:-1], pts[1:]):
        bar(p, q, 0.12, top - 0.22, top - 0.08, wood)
    x0, z0, x1, z1 = fp.bounds
    for s in np.arange(x0 + z0 - 2, x1 + z1 + 2, 0.45 * 2 ** 0.5):             # slats at 45 degrees to the map, square to the long arm
        cut = LineString([(s - z0 + 3, z0 - 3), (s - z1 - 3, z1 + 3)]).intersection(fp)
        for g in getattr(cut, "geoms", [cut]):
            if g.geom_type == "LineString" and g.length > 0.3:
                e = np.array(g.coords)
                bar(e[0], e[-1], 0.07, top - 0.08, top, dark)
    inner = fp.buffer(-0.15)
    bare = Point(*np.array(fp.representative_point().coords[0])).buffer(1.6)     # one stretch without climbers, as on the photo model
    for x in np.arange(x0, x1, 0.62):
        for z in np.arange(z0, z1, 0.62):
            p = Point(x + rnd.uniform(-.2, .2), z + rnd.uniform(-.2, .2))
            if inner.contains(p) and not bare.contains(p):
                leaves(p.x, p.y, top + rnd.uniform(0.0, 0.12), rnd.uniform(0.42, 0.62), 0.45)
    # The border: a ring outside the pergola, open towards the playground, clear of the houses and of the mapped lanes.
    lane = B.ground_floors._street(fp.buffer(6), I.STREET)
    ring = fp.convex_hull.buffer(2.0, join_style=2).difference(fp.convex_hull.buffer(0.25)).difference(shapely.union_all(others).buffer(1.4)).difference(lane.buffer(0.1))
    cx, cz = fp.centroid.coords[0]
    ring = ring.difference(shapely.Polygon([(cx, cz), (cx - 12, cz - 12), (cx - 12, cz + 1)]))
    stone, soil = rgb("#b5ada0"), rgb("#54422f")
    for g in B.polys(ring):
        if g.area < 1.5:
            continue
        g = g.simplify(0.05)
        e = np.array(g.exterior.segmentize(1.5).coords)
        y = np.asarray(gf.height(e[:, 0], e[:, 1]), float)
        y = np.where(np.isfinite(y), y, base)
        level = float(y.max()) + 0.38
        for i in range(len(e) - 1):
            bar(e[i], e[i + 1], 0.16, float(min(y[i], y[i + 1])) - 0.2, level, stone)
        for t in B.triangulate(g.buffer(-0.06)):
            t = np.asarray(t, float).reshape(-1, 2)
            mb.add_tri("V4Trim", *(np.array([v[0], level - 0.08, v[1]]) for v in t), soil, UP)
        bx0, bz0, bx1, bz1 = g.bounds
        for x in np.arange(bx0, bx1, 0.75):
            for z in np.arange(bz0, bz1, 0.75):
                p = Point(x + rnd.uniform(-.25, .25), z + rnd.uniform(-.25, .25))
                if g.buffer(-0.5).contains(p):                                 # bushes in two or three layers, up to about 2.5 m
                    y0, r = level + 0.35, rnd.uniform(0.5, 0.62)
                    for k in range(rnd.integers(2, 4)):
                        leaves(p.x + rnd.uniform(-.15, .15), p.y + rnd.uniform(-.15, .15), y0, r, 1.0)
                        y0, r = y0 + 0.85 * r, r * 0.88
