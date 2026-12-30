#!/usr/bin/env python3
"""Makes the landings of the stepped pavements level (rule 21).

  .venv-city/bin/python tools/city/constructor/landings.py <block> [more]

The pavements with steps were drawn with landings that fall 1 in 20, and where one stair ends and the next begins there was a piece of ordinary
sloping pavement. A level shop floor cannot stand on that. Here every landing between two flights lies level at the height of its upper end, and the
flight below it climbs the rest: the same steps a little higher, or more steps at its top where one would be higher than RISER. So a landing is never
lower than it was and the edge beside a sloping road grows downhill, as on Peel Street.

Which pavements have steps comes from the confirmed stretches (tools/source/city/stairs), the flights from each tile's meta file. Lanes keep their
surveyed levels. Changes assets/city/ground/<tile>.glb: treads, risers, landings, their edges and railings. Run it before aprons.py. Each tile keeps
the list of the stairs that are done, so a second run changes nothing. The collision keeps the old heights.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aprons as A  # noqa: E402
import streets as S  # noqa: E402
from aprons import R  # noqa: E402

RISER = 0.18                                                                    # m, highest step (RISER_MAX of the ground builder)
LONG = 8.0                                                                      # m; a longer piece between two flights is a sloping pavement, not a landing
REST = 0.9                                                                      # m of landing that new steps leave free
SIDE = 4.0                                                                      # m to each side in which the pavement between two stairs is levelled
WALL_AT = 0.6                                                                   # m; a higher edge is a concrete wall instead of a kerb
polys = R._polys


class Stair:
    def __init__(self, key, poly, axis, flights):
        self.key, self.poly, self.flights = key, poly, flights
        self.mean, self.u = np.array(poly.centroid.coords[0]), np.array(axis, float)
        self.t = np.array([-self.u[1], self.u[0]])
        a = (np.array(poly.exterior.coords) - self.mean) @ self.t
        self.lo, self.hi = a.min(), a.max()

    def s(self, p):
        return (np.asarray(p) - self.mean) @ self.u

    def at(self, s, a=0.):
        return self.mean + self.u * s + self.t * a

    def slab(self, a, b, side=60):
        return Polygon([self.at(a, -side), self.at(b, -side), self.at(b, side), self.at(a, side)])


def tile_of(f):
    return tuple(map(int, re.findall(r"-?\d+", f.stem)))


def stairs(blocks):
    """The stepped pavements that touch the blocks, with their flights as built."""
    zone = shapely.union_all([shapely.box(100 * i, 100 * j, 100 * i + 100, 100 * j + 100) for i, j in blocks]).buffer(3)
    out = {}
    for r in R.stair_regions(zone):
        key = f"{r['file'].stem} {r['rec']['id']}"
        x0, z0, x1, z1 = r["poly"].bounds
        for i in range(int(x0 // 100), int(x1 // 100) + 1):
            for j in range(int(z0 // 100), int(z1 // 100) + 1):
                m = S.GROUND / f"block_{i}_{j}_meta.json"
                for l in json.loads(m.read_text())["lanes"] if m.exists() else ():
                    if l.get("stair_pavement") == key and l["flights"]:
                        out[key] = Stair(key, r["poly"], r["axis"], l["flights"])
    return list(out.values())


def height(tris, p):
    """Level of the highest drawn surface at each point, NaN where there is none."""
    out = np.full(len(p), np.nan)
    if not len(tris):
        return out
    i, k = shapely.STRtree(shapely.polygons(tris[..., [0, 2]])).query(shapely.points(p), predicate="intersects")
    a, b, c = tris[k, 0], tris[k, 1], tris[k, 2]
    n = np.cross(b - a, c - a)
    ok = np.abs(n[:, 1]) > 1e-9
    y = a[ok, 1] - (n[ok, 0] * (p[i[ok], 0] - a[ok, 0]) + n[ok, 2] * (p[i[ok], 1] - a[ok, 2])) / n[ok, 1]
    np.fmax.at(out, i[ok], y)
    return out


def minus(t, n, hole):
    """Triangles without what lies in `hole`, on their own planes."""
    flat = shapely.polygons(t[..., [0, 2]])
    k = shapely.intersects(hole, flat) & (shapely.area(flat) > 1e-7)
    k[k] = shapely.area(shapely.intersection(flat[k], hole)) > 1e-5
    keep = [[t[~k], n[~k]]]
    for tri, nor, g in zip(t[k], n[k], shapely.difference(flat[k], hole)):
        q = np.array(R._triangles(polys(g), min_piece=1e-3))
        if len(q):
            w = np.c_[q.reshape(-1, 2), np.ones(q.size // 2)] @ np.linalg.inv(np.c_[tri[:, [0, 2]], np.ones(3)])
            q, m = (w @ tri).reshape(-1, 3, 3), (w @ nor).reshape(-1, 3, 3)
            flip = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 1] < 0
            q[flip], m[flip] = q[flip][:, ::-1], m[flip][:, ::-1]
            keep.append([q, m])
    return [np.concatenate(x) for x in zip(*keep)]


def joined(all_, foot):
    """{stair: (the next stair uphill, the pavement between them)} where the piece between is short enough for a landing."""
    out = {}
    for a in all_:
        end = a.flights[-1]["s_b"]
        for b in all_:
            p = b.at(b.flights[0]["s_a"], (b.lo + b.hi) / 2)
            gap, side = a.s(p) - end, (p - a.mean) @ a.t
            if a is b or a.u @ b.u < .9 or not 0 < gap <= LONG or not a.lo - 1 < side < a.hi + 1 or b.flights[0]["y_a"] < a.flights[-1]["y_b"]:
                continue
            wide = LineString([a.at(end, a.lo - SIDE), a.at(end, a.hi + SIDE)]).buffer(LONG + 2)
            g = foot.intersection(a.slab(end, end + LONG + 2)).intersection(b.slab(b.flights[0]["s_a"] - LONG - 2, b.flights[0]["s_a"])).intersection(wide)
            g = [q for q in polys(g) if q.distance(a.poly) < .02 and q.distance(b.poly) < .02 and q.distance(Point(p)) < 1]
            if g and (a.key not in out or gap < out[a.key][2]):
                out[a.key] = b, max(g, key=lambda q: q.area), gap
    return out


def plan(all_, foot):
    """[(Stair, [(flat piece, level, step or landing)], old and new line of the nosings)]"""
    out, link = [], joined(all_, foot)
    for a in all_:
        F, bands, new, note = a.flights, [], [], []
        for k, f in enumerate(F):
            last = k + 1 == len(F)
            if last and a.key not in link:
                continue
            to, long_, up = (link[a.key][0].flights[0]["y_a"], link[a.key][2], None) if last else (F[k + 1]["y_a"], F[k + 1]["s_a"] - f["s_b"], F[k + 1]["s_a"])
            if not 0 <= to - f["y_b"] or long_ > LONG or f["y_b"] < f["y_a"]:
                note.append(f"{long_:.1f} m long, left as it is")
                continue
            n, go, rise = f["risers"], (f["s_b"] - f["s_a"]) / f["risers"], to - f["y_a"]
            while rise / n > RISER + 1e-3 and long_ - (n + 1 - f["risers"]) * max(go, .28) > REST:
                n += 1
            top = f["s_b"] + (n - f["risers"]) * max(go, .28)
            go = (top - f["s_a"]) / n
            cuts = [f["s_a"], *(f["s_a"] + (np.arange(n) + .5) * go), top]
            bands += [(a.slab(u, v).intersection(a.poly), f["y_a"] + rise * i / n, "step") for i, (u, v) in enumerate(zip(cuts[:-1], cuts[1:]))]
            if last:
                bands.append((link[a.key][1].union(a.slab(f["s_b"], f["s_b"] + LONG + 2).intersection(a.poly)).difference(a.slab(f["s_a"], top)).intersection(link[a.key][1]), to, "landing"))
                over = link[a.key][1].intersection(a.slab(f["s_b"] - .01, top))                     # new steps go over the whole width of what is levelled
                for i, (u, v) in enumerate(zip(cuts[:-1], cuts[1:])):
                    if v > f["s_b"] + 1e-6:
                        bands.append((over.intersection(a.slab(max(u, f["s_b"]), v)).difference(a.poly), f["y_a"] + rise * i / n, "step"))
            else:
                bands.append((a.slab(top, up).intersection(a.poly), to, "landing"))
            new.append((f, top, to, n))
            note.append(f"{long_:.1f} m, fell {to - f['y_b']:.2f} m{' (joined)' if last else ''}: {f['risers']} steps of {f['riser_m']:.3f} -> {n} of {rise / n:.3f}")
        out.append((a, [(p, y, k) for g, y, k in bands for p in polys(g) if p.area > 1e-4], new, note))
    return out


def level(blocks):
    all_ = stairs(blocks)
    files = {f for a in all_ for i in range(int((a.poly.bounds[0] - 8) // 100), int((a.poly.bounds[2] + 8) // 100) + 1)
             for j in range(int((a.poly.bounds[1] - 8) // 100), int((a.poly.bounds[3] + 8) // 100) + 1) if (f := S.GROUND / f"block_{i}_{j}.glb").exists()}
    extra = {f: A.extras(f) for f in sorted(files)}
    was = set().union(*[x.get("level", []) for x in extra.values()])
    if not [a for a in all_ if a.key not in was]:
        print("done before")
        return
    if any(x.get("paved_to") for x in extra.values()):
        print("note: some of these tiles are already paved to the walls; aprons there keep their old level")
    data = {f: A.read(f) for f in extra}
    zone = shapely.union_all([a.poly for a in all_]).buffer(9)
    shapely.prepare(zone)

    def collect(names):
        t, k = [np.zeros((0, 3, 3))], []
        for d in data.values():
            for n in names:
                if n in d:
                    q = d[n][0][shapely.intersects_xy(zone, *d[n][0].mean(1)[:, [0, 2]].T)]
                    t.append(q)
                    k += [n] * len(q)
        return np.concatenate(t), np.array(k, object)
    W, kind = collect(A.WALK)
    W, kind = W[~(u := A.upright(W))], kind[~u]
    flat = shapely.polygons(W[..., [0, 2]])
    foot = shapely.union_all(shapely.buffer(flat[kind != "lane_concrete"], .004, join_style="mitre")).buffer(-.004, join_style="mitre")
    todo = [p for p in plan(all_, foot) if p[0].key not in was]
    others = sorted({n for d in data.values() for n in d} - {"riser_shadow", "rail_galvanised", *A.FACE})
    O, _ = collect(others)
    O = O[~A.upright(O)]
    faces, _ = collect(A.FACE)
    faces = faces[A.upright(faces)]
    ftree = shapely.STRtree([LineString(q[:, [0, 2]]) for q in faces])
    new, moved, tall, most, rose = {}, [], 0.0, 0.0, 0.0

    def add(name, t, n):
        new.setdefault(name, []).append((t, n))
    done_, holes = [], []
    for a, bands, flights, note in todo:
        print(f"{a.key}: " + "; ".join(note), flush=True)
        done_.append(a.key)
        if not bands:
            continue
        bands = [(q, y, k) for g, y, k in bands for q in polys(g.intersection(foot)) if q.area > 1e-3]
        hole = shapely.union_all([g.buffer(.002, join_style="mitre") for g, _, _ in bands]).buffer(-.002, join_style="mitre")
        holes.append(hole)
        on = shapely.contains(hole.buffer(.01), shapely.points(shapely.get_coordinates(shapely.centroid(flat))))
        tree = shapely.STRtree([g for g, _, _ in bands])
        for g, y, k in bands:
            name = "stairs_granite"
            if k == "landing":
                in_ = on & (kind != "stairs_granite") & shapely.intersects(flat, g)
                size = {n: shapely.area(shapely.intersection(flat[in_ & (kind == n)], g)).sum() for n in np.unique(kind[in_])}
                name = max(size, key=size.get) if size else "fw_stone_slab"
            t = np.array(R._triangles(polys(shapely.segmentize(g, 1.0)), min_piece=1e-5))
            if not len(t):
                continue
            q = np.stack([t[..., 0], np.full(t.shape[:2], y), t[..., 1]], -1)
            flip = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 1] < 0
            q[flip] = q[flip][:, ::-1]
            add(name, q, np.broadcast_to([0., 1., 0.], q.shape).copy())
            old = height(W, t.mean(1))
            rose, most = max(rose, np.nanmax(y - old, initial=0)), max(most, np.nanmax(old - y, initial=0))
        for i, j in zip(*tree.query([g for g, _, _ in bands], predicate="intersects")):
            (g, y, _), (h, z, _) = bands[i], bands[j]
            if i == j or y - z < .005:
                continue
            for u, v in A.segments(g.boundary.intersection(h.buffer(.0015))):   # g is the higher one
                d = (v - u) / np.hypot(*(v - u))
                n = np.array([-d[1], d[0]])
                n = -n if g.buffer(1e-3).contains(Point((u + v) / 2 + n * .01)) else n
                add("riser_shadow", *A.quad(u, v, y, y, z, z, n))
        for g, y, k in bands:                                                   # the outside: down to the ground, or to where the old edge ended
            rim = g.boundary.difference(shapely.union_all([bands[j][0].buffer(.002) for j in tree.query(g) if bands[j][0] is not g] or [Point(0, 0)]))
            for u, v in A.segments(rim, 1.0):
                c, d = (u + v) / 2, (v - u) / np.hypot(*(v - u))
                n = np.array([-d[1], d[0]])
                n = -n if g.buffer(1e-3).contains(Point(c + n * .01)) else n
                beside = height(O, np.array([u, v]) + n * .06)
                near = [faces[q][:, 1].min() for q in ftree.query(Point(c).buffer(.05), predicate="intersects")]
                low = min([y - .3, *near, *(beside[~np.isnan(beside)] - .3)])
                drop = y - np.nanmin(np.r_[beside, y])
                tall = max(tall, drop)
                add("retaining_concrete" if drop > WALL_AT else "kerb_granite", *A.quad(u - d * .003, v + d * .003, y, y, low, low, n))      # over the joint with the next one
        moved.append((a, flights, hole.buffer(.35)))
    if holes:
        hole = shapely.union_all(holes)
        fat, rim = hole.buffer(.012), shapely.union_all([h.boundary for h in holes]).buffer(.015)
        for g in (fat, rim, hole):
            shapely.prepare(g)
        for f, d in data.items():
            i, j = tile_of(f)
            if not hole.intersects(shapely.box(100 * i, 100 * j, 100 * i + 100, 100 * j + 100)):
                continue
            for name in A.WALK:
                if name in d:
                    t, n = d[name]
                    up = A.upright(t)
                    a, b = minus(t[~up], n[~up], hole)
                    d[name] = [np.concatenate([t[up], a]), np.concatenate([n[up], b])]
            for name in ("riser_shadow", *A.FACE):
                if name not in d:
                    continue
                t, n = d[name]
                all_in = shapely.contains_xy(fat, *t.reshape(-1, 3)[:, [0, 2]].T).reshape(-1, 3).all(1) & A.upright(t)
                if name != "riser_shadow":                                      # an edge that goes down from the pavement goes; one that goes up to higher land stays and reaches lower
                    c = t[all_in].mean(1)
                    k = np.flatnonzero(all_in)
                    near = shapely.shortest_line(shapely.points(c[:, [0, 2]]), hole.buffer(-.03))
                    surf = height(W, np.array([l.coords[-1] for l in near]).reshape(-1, 2))
                    up = t[k][:, :, 1].min(1) > np.nan_to_num(surf, nan=1e9) - .2     # an edge reaches at least .25 m below its pavement
                    for q, y in zip(k[up], surf[up]):
                        t[q, t[q, :, 1] < y + .1, 1] -= .15                     # its foot stands on the old pavement; its top may slope
                    all_in[k[up]] = False
                d[name] = [t[~all_in], n[~all_in]]
            if "rail_galvanised" in d:                                          # a railing follows the line of the nosings
                p = d["rail_galvanised"][0].reshape(-1, 3)
                for a, flights, around in moved:
                    k = np.flatnonzero(shapely.contains_xy(around, p[:, 0], p[:, 2]))
                    s = a.s(p[k][:, [0, 2]])
                    if not len(k):
                        continue

                    def nose(s, new):                                           # the line of the nosings, as built or as it is now
                        y = np.full(len(s), np.nan)
                        for q, top, to, _ in flights:
                            nxt = [x["s_a"] for x in a.flights if x["s_a"] > q["s_a"] + .01]
                            end = nxt[0] if nxt else a.s(np.array(a.poly.exterior.coords)).max() + LONG
                            in_ = (s >= q["s_a"] - 1e-6) & (s <= end)
                            line = ([q["s_a"], top, end], [q["y_a"], to, to]) if new else ([q["s_a"], q["s_b"], end], [q["y_a"], q["y_b"], to])
                            y[in_] = np.interp(s, *line)[in_]
                        return y
                    foot_ = p[k, 1] < nose(s, False) - .1                       # posts go .18 m into the ground: they move, and what is between two posts goes with them
                    posts = np.unique(np.round(s[foot_], 1))
                    if not len(posts):
                        continue
                    dy = np.interp(s, posts, np.nan_to_num(nose(posts, True) - nose(posts, False)), left=0, right=0)
                    p[k, 1] += dy
                d["rail_galvanised"][0] = p.reshape(-1, 3, 3)
            for name, got in new.items():
                t, n = (np.concatenate(x) for x in zip(*got))
                t, n, _ = R.clip_tris(t, n, np.zeros(len(t), int), (100 * i, 100 * j, 100 * i + 100, 100 * j + 100))
                if len(t):
                    d[name] = [np.concatenate(x) for x in zip(d[name], [t, n])] if name in d else [t, n]
            ground = {"survey_ground": d.pop("survey_ground")} if "survey_ground" in d else {}
            R.write_glb(f, {"Roads": d, "Ground": ground}, dict(R.MAT_COLORS, survey_ground=R.GROUND_COLOR))
    for f, x in extra.items():
        A.extras(f, {**x, "level": sorted({*x.get("level", []), *done_})})
    print(f"{len(done_)} stairs, {shapely.union_all(holes).area if holes else 0:.0f} m2 levelled; highest rise {rose:.2f} m, deepest drop {most:.2f} m; highest edge {tall:.2f} m")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    level([tuple(map(int, re.findall(r"-?\d+", b))) for b in sys.argv[1:]])
