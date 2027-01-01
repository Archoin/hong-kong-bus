#!/usr/bin/env python3
"""Looks for faults in the finished game files of the constructor's blocks: the drawn buildings against the drawn ground.

  .venv-city/bin/python tools/city/constructor/check_game.py <block> [more] [--list]

  covered   a shop front or door with ground more than 0.15 m above its foot, by the metre of front
  hanging   a shop front or door more than 1.2 m above the ground in front of it
  open      a wall whose foot does not reach the ground, by the metre: one can look under the building
  empty     a marked place for a shop or a door in a block that has them: rule 22 or 25 did not run on it
  slope     a door along which the drawn pavement falls more than 0.6 m (rule 25)
  loose     an arm of a hanging sign that does not end at a wall, or ends at a window (rule 24)
  through   a hanging sign with a piece of a building or another sign inside it
  low       a hanging sign less than 5.8 m over a road or 2.8 m over a pavement (rule 24)
  hidden    a hanging sign whose middle is behind other signs when one comes along the road (rule 24)
  solid     a wall without a solid wall behind it, or a solid wall over a road
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "tools/city")]
import build_near as N  # noqa: E402
import streets as S  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

SHOP, DOOR = 1, 4                                                               # kinds of marked place in shell_todo.gdshader
FILLED = (1, 2, 6, 8)                                                           # kinds that shops.py replaces: shop front, shop name, awning, street window


class Ground:
    """The drawn ground of a block and those round it."""

    def __init__(self, i, j):
        T = []
        for a in (-1, 0, 1):
            for c in (-1, 0, 1):
                f = S.GROUND / f"block_{i + a}_{j + c}.glb"
                for name, p, _, x in S.surfaces(f) if f.exists() else ():
                    if not name.startswith(("rail", "wall")):
                        T.append(p[x].reshape(-1, 3, 3))
        T = np.concatenate(T)
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        self.T = T[np.abs(n[:, 1]) > 1e-9]
        self.tree = shapely.STRtree(shapely.polygons(self.T[..., [0, 2]]))

    def top(self, x, z):
        """The highest drawn ground at each point."""
        p, t = self.tree.query(shapely.points(x, z), predicate="intersects")
        a, b, c = self.T[t].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        y = a[:, 1] - (n[:, 0] * (x[p] - a[:, 0]) + n[:, 2] * (z[p] - a[:, 2])) / n[:, 1]
        out = np.full(len(x), -np.inf)
        np.maximum.at(out, p, y)
        return out


def check(block):
    i, j = map(int, re.findall(r"-?\d+", block))
    centre = np.array(N.B.placements.manifest(block)["center"], float)
    raw = ROOT / f"assets/city/near/{block}.glb"
    near = read(raw)
    ground, found, doors = Ground(i, j), defaultdict(list), []
    fronts, kind = [], np.zeros(0, int)                                         # the foot of every shop front and door, and which way it looks
    if "TodoMark" in near:
        P, normal, uv2 = near["TodoMark"]
        kind = np.floor(uv2[::6, 0] / 32 + 1e-3).astype(int)
        fronts += [(w[0], w[1], n) for w, n, k in zip(P.reshape(-1, 6, 3) + centre, normal[::6], kind) if k in (SHOP, DOOR)]
    if "RoomSign" in near:
        shops = json.loads((ROOT / f"tools/source/city/shops/{block}.json").read_text())["stores"]
        for s in (s for t in shops for s in t["sections"] if s["kind"] == "shopfronts"):
            a = np.array(s["corner"])
            fronts.append((a, a + np.array(s["right"]) * s["w"], np.array(s["normal"])))
        found["empty"] = kind[np.isin(kind, FILLED)].tolist()
    if "StreetDoor" in near:                                                    # rule 25
        found["empty"] += kind[kind == DOOR].tolist()
        doors = json.loads((ROOT / f"tools/source/city/doors/{block}.json").read_text())["doors"]
        for d in doors:
            a, r, m = (np.array(d[k]) for k in ("corner", "right", "normal"))
            fronts.append((a, a + r * d["w"], m))
            at = a + r * d["w"] * np.linspace(.03, .97, 7)[:, None] + m * .3
            y = ground.top(at[:, 0], at[:, 2])
            if np.ptp(y) > .6:
                found["slope"].append((round(float(np.ptp(y)), 2), d["kind"], *np.round(a, 1).tolist()))
        found["slope"] += []                                                    # so that a clean block says 0
    for a, b, n in fronts:
        l = np.hypot(*(b - a)[[0, 2]])
        u = np.arange(.15, max(l - .1, .16), .25)
        at = a + (b - a) * (u / l)[:, None]
        high = np.max([ground.top(at[:, 0] + n[0] * d, at[:, 2] + n[2] * d) for d in (.1, .3, .6)], 0)
        over = high - a[1]
        if (over > .15).any():
            found["covered"].append((round(float((over > .15).sum() * .25), 2), round(float(over.max()), 2), *np.round(at[int(over.argmax())], 1).tolist()))
        if (over < -1.2).all():
            found["hanging"].append((round(float(-over.max()), 2), *np.round((a + b) / 2, 1).tolist()))
    solid = json.loads((ROOT / f"assets/city/near/{block}_collision.json").read_text())["pieces"]
    rings = [shapely.Polygon(s["ring"]) for s in solid]
    P, normal, _ = near["ShellWall"]
    T, n = P.reshape(-1, 3, 3) + centre, normal[::3]
    e = T[np.abs(n[:, 1]) < .1]
    m = n[np.abs(n[:, 1]) < .1]
    lo, up = e[..., 1].min(1), np.ptp(e[..., 1], 1)
    wide = np.linalg.norm(np.ptp(e[..., [0, 2]], 1), axis=1)
    mid = e.mean(1)
    here = ground.top(mid[:, 0] + m[:, 0] * .15, mid[:, 2] + m[:, 2] * .15)
    low = {}
    for x, z, y, g, w, h in zip(mid[:, 0], mid[:, 2], lo, here, wide, up):      # the lowest wall at each half metre of front
        key = round(x * 2), round(z * 2)
        if h > .3 and np.isfinite(g) and (key not in low or y < low[key][0]):
            low[key] = y, g
    tree = shapely.STRtree(rings)
    big = (up > 1.5) & (wide > 1.5) & (lo < here + 2.5) & (lo > here - 6) & np.isfinite(here)
    inside = mid[big] - m[big] * .4
    hit = set(tree.query(shapely.points(inside[:, 0], inside[:, 2]), predicate="intersects")[0].tolist())
    for k in set(range(int(big.sum()))) - hit:
        found["solid"].append(tuple(np.round(mid[big][k], 1).tolist()))
    if "HangSign" in near:
        signs = json.loads((ROOT / f"tools/source/city/shops/{block}.json").read_text())["signs"]
        found["loose"], found["through"], found["low"], found["hidden"] = loose(near, centre, signs), through(near, centre, signs), low_signs(ground, signs), hidden(ground, signs)
    facts = GroundFacts()
    for s, r in zip(solid, rings):
        x, z = np.array(r.representative_point().coords[0])
        y = float(facts.height([x], [z])[0])
        if facts.cls([x], [z])[0] == 1 and s["y0"] < y + 4.5 and s["y1"] > y + .5:
            found["solid"].append(("over a road", s["building"], round(x, 1), round(z, 1)))
    return found, foot(near, centre, ground, doors)


def loose(near, centre, signs):
    """The arms of the signs over the street (rule 24): from 0.6 m out, is the first thing on the way in a wall, and does the arm reach it?"""
    out, parts = [], []
    for k in ("ShellWall", "ArchGlassV4"):
        if k in near:
            T = near[k][0].reshape(-1, 3, 3) + centre
            parts.append((T, np.full(len(T), k != "ShellWall")))
    T, pane = (np.concatenate(x) for x in zip(*parts))
    for i, s in enumerate(signs):
        r, foot_ = np.array(s["right"]), np.array(s["corner"]) - np.array(s["right"]) * s["reach"]
        for y in s["arms"]:
            o = np.array([foot_[0], y, foot_[2]]) + r * min(0.6, s["reach"])
            by = ((T.min(1) < o + 1) & (T.max(1) > o - 1)).all(1)
            t, p = T[by], pane[by]
            a, b, c = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]             # ray and triangle, Moeller and Trumbore
            h = np.cross(-r, c)
            det = np.einsum("ij,ij->i", b, h)
            ok = np.abs(det) > 1e-9
            q = np.where(ok, 1 / np.where(ok, det, 1), 0)
            u = np.einsum("ij,ij->i", o - a, h) * q
            w = np.cross(o - a, b)
            v, far = w @ -r * q, np.einsum("ij,ij->i", c, w) * q
            hit = ok & (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6) & (far > 0)
            gap = far[hit].min() - min(0.6, s["reach"]) if hit.any() else np.inf
            if gap > 0.03 or gap < -0.3 or p[hit][far[hit].argmin()]:
                out.append((round(float(min(gap, 99)), 2), s["building"], i, s["sign"], round(y, 1), *np.round(foot_[[0, 2]], 1).tolist()))
    return out


def through(near, centre, signs):
    """Signs with something in them: the box of a sign, 1 cm smaller on each side, against every triangle of the block except those of the signs and their steel."""
    T, out = np.concatenate([near[k][0].reshape(-1, 3, 3) for k in near if k not in ("HangSign", "RoomWall")]) + centre, []
    local = lambda s, P: np.stack([(P - s["corner"]) @ np.array(s["right"]), P[..., 1] - s["corner"][1], (P - s["corner"]) @ np.array(s["normal"])], -1)
    for i, s in enumerate(signs):
        half = np.array([s["w"] / 2, s["h"] / 2, s["d"] / 2]) - 0.01
        t = T[((T.min(1) < s["corner"] + np.array(12)) & (T.max(1) > s["corner"] - np.array(12))).all(1)]
        q = local(s, t) - [s["w"] / 2, s["h"] / 2, 0]
        e = np.stack([q[:, 1] - q[:, 0], q[:, 2] - q[:, 1], q[:, 0] - q[:, 2]], 1)
        axes = [np.broadcast_to(a, (len(q), 3)) for a in np.eye(3)] + [np.cross(e[:, 0], e[:, 1])] + [np.cross(e[:, j], np.eye(3)[k]) for j in range(3) for k in range(3)]
        apart = np.zeros(len(q), bool)
        for a in axes:                                                          # a plane between box and triangle, if there is one
            p, r = np.einsum("ijk,ik->ij", q, a), np.abs(a) @ half
            apart |= (p.min(1) > r) | (p.max(1) < -r)
        if (~apart).any():
            out.append((int((~apart).sum()), s["building"], i, s["sign"], *np.round(s["corner"], 1).tolist()))
        for j, o in enumerate(signs[:i]):
            if o["corner"][1] < s["corner"][1] + s["h"] and s["corner"][1] < o["corner"][1] + o["h"]:
                a, b = (shapely.LineString([np.array(v["corner"])[[0, 2]], (np.array(v["corner"]) + np.array(v["right"]) * v["w"])[[0, 2]]]).buffer(v["d"] / 2, cap_style="flat") for v in (s, o))
                if a.intersection(b).area > 1e-4:
                    out.append((1, "sign", i, s["sign"], j, o["sign"], *np.round(s["corner"], 1).tolist()))
    return out


def low_signs(ground, signs):
    facts, out = GroundFacts(), []
    for i, s in enumerate(signs):
        u = np.linspace(0, s["w"], 9)
        x, z = s["corner"][0] + s["right"][0] * u, s["corner"][2] + s["right"][2] * u
        y, road = ground.top(x, z), facts.cls(x, z) == 1
        air = s["corner"][1] - y - np.where(road, 5.8, 2.8)
        if air.min() < -0.05:
            out.append((round(float(-air.min()), 2), i, s["sign"], *np.round(s["corner"], 1).tolist()))
    return out


def hidden(ground, signs, most=0.25, once=0.5):
    """Signs one cannot read for other signs. Lines of sight to 12 x 12 points in the middle of the sign, from over the road, a car and an upper deck, both ways, at 3, 5, 8 and 12 times its size.
    And signs at one spot of the street (1.5 m) that cover any of each other.
    hang.js allows a little less (HIDE, ONCE), as it works with rectangles. Only signs up to 14 m in front count: those further off one passes first."""
    if not signs:
        return []
    C, R, N = (np.array([s[k] for s in signs], float) for k in ("corner", "right", "normal"))
    W, H = (np.array([s[k] for s in signs]) for k in "wh")
    g, out = .2 + .6 * (np.arange(12) + .5) / 12, []
    U, V = (x.ravel()[:, None] for x in np.meshgrid(g, g))
    feet = C - R * np.array([s["reach"] for s in signs])[:, None]
    base = ground.top(feet[:, 0] + R[:, 0] * .5, feet[:, 2] + R[:, 2] * .5)
    for i, s in enumerate(signs):
        for j in range(i):
            u = sorted([(C[j] - C[i]) @ R[i], (C[j] + R[j] * W[j] - C[i]) @ R[i]])
            if abs((C[j] + R[j] * W[j] / 2 - C[i]) @ N[i]) < 1.5 and u[0] < W[i] - .02 and u[1] > .02 and C[i][1] < C[j][1] + H[j] - .02 and C[j][1] < C[i][1] + H[i] - .02:
                out.append((1.0, i, s["sign"], "same spot as", signs[j]["sign"], *np.round(C[i], 1).tolist()))
        P, size = C[i] + U * W[i] * R[i] + V * H[i] * np.array([0, 1, 0]), max(W[i], H[i])
        for side in (1, -1):
            ahead = (C + R * W[:, None] / 2 - C[i]) @ N[i] * side
            for D in np.clip(np.array([3, 5, 8, 12]) * size, 8, 45):
                shares, who = [], set()
                for lateral in (.35, .65):
                    for up in (2.6, 6.5):
                        E = feet[i] + R[i] * lateral * s.get("wide", 17) + N[i] * side * D
                        E[1] = base[i] + up
                        behind = np.zeros(len(P), bool)
                        for j in np.nonzero((ahead > .02) & (ahead < min(14, .6 * D)))[0]:
                            d = P - E
                            t = (C[j] - E) @ N[j] / (d @ N[j])
                            Q = E + d * t[:, None] - C[j]
                            hit = (t > 0) & (t < 1) & (Q @ R[j] > 0) & (Q @ R[j] < W[j]) & (Q[:, 1] > 0) & (Q[:, 1] < H[j])
                            behind |= hit
                            if hit.any():
                                who.add(signs[j]["sign"])
                        shares.append(behind.mean())
                if np.mean(shares) > most or max(shares) > once:
                    out.append((round(float(np.mean(shares)), 2), i, s["sign"], "behind", *sorted(who), round(float(D)), *np.round(C[i], 1).tolist()))
                    break
            else:
                continue
            break
    return out


def foot(near, centre, ground, doors=()):
    """Metres of outer wall whose lowest edge is above the ground."""
    near = dict(near)
    if "StreetDoor" in near:                                                    # only what stands in the wall: the hall behind has a floor of its own
        T, n = near["StreetDoor"][0].reshape(-1, 3, 3) + centre, near["StreetDoor"][1]
        keep = np.zeros(len(T), bool)
        for d in doors:
            q = T.mean(1) - np.array(d["corner"])
            u, z = q @ np.array(d["right"]), q @ np.array(d["normal"])
            keep |= (u > -.1) & (u < d["w"] + .1) & (np.abs(z) < .35)
        near["StreetDoor"] = (T[keep] - centre).reshape(-1, 3), n.reshape(-1, 3, 3)[keep].reshape(-1, 3)
    P, normal = (np.concatenate([near[k][i] for k in ("ShellWall", "TodoMark", "V4Frame", "RoomWall", "StreetDoor") if k in near]) for i in (0, 1))
    T, n = P.reshape(-1, 3, 3) + centre, normal[::3]
    k = (np.abs(n[:, 1]) < .1) & (np.ptp(T[..., 1], 1) > .5)
    lowest = defaultdict(lambda: (np.inf, 0, 0))
    for t, m in zip(T[k], n[k]):                                                # along every edge, as a foot on a slope is not level
        for a, b in ((0, 1), (1, 2), (2, 0)):
            for f in np.linspace(.02, .98, max(2, int(np.hypot(*(t[b] - t[a])[[0, 2]]) / .3))):
                x, y, z = t[a] + (t[b] - t[a]) * f
                key = round(x * 2), round(z * 2)
                if y < lowest[key][0]:
                    lowest[key] = y, x + m[0] * .1, z + m[2] * .1
    y, x, z = np.array([(min(lowest[a + i, b + j][0] for i in range(-2, 3) for j in range(-2, 3) if (a + i, b + j) in lowest), *v[1:]) for (a, b), v in list(lowest.items())]).T      # panels hang in front of the wall that carries them
    g = ground.top(x, z)
    return [(round(float(a - b), 2), round(float(c), 1), round(float(d), 1)) for a, b, c, d in zip(y, g, x, z) if np.isfinite(b) and .1 < a - b < 2]


def read(path):
    import struct
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    g, body = json.loads(raw[20:20 + n]), raw[28 + n:]

    def get(i):
        a = g["accessors"][i]
        v, (t, size), k = g["bufferViews"][a["bufferView"]], S.KIND[S.CODE[a["componentType"]]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        x = np.ndarray((a["count"], k), t, body, v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or size * k, size))
        return x / np.iinfo(t).max if a.get("normalized") else x
    out = {}
    for q in next(m for m in g["meshes"] if m["name"] == "Near")["primitives"]:
        i, at = get(q["indices"]).ravel(), q["attributes"]
        out[g["materials"][q["material"]]["name"]] = tuple(get(at[k])[i].astype(float) if k in at else None for k in ("POSITION", "NORMAL", "TEXCOORD_1"))
    return out


if __name__ == "__main__":
    blocks = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not blocks:
        raise SystemExit(__doc__)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(5) as pool:
        for b, (f, o) in zip(blocks, pool.map(check, blocks)):
            c = f["covered"]
            print(f"{b}: covered {sum(q[0] for q in c):.1f} m in {len(c)} places | hanging {len(f['hanging'])} | open {len(o) * .5:.1f} m | solid {len(f['solid'])}" + (f" | empty {len(f['empty'])}" if "empty" in f else "")
                  + "".join(f" | {k} {len(f[k])}" for k in ("slope", "loose", "through", "low", "hidden") if k in f))
            if "--list" in sys.argv:
                for k, v in {**f, "open": o}.items():
                    print("   ", k, sorted(v, key=lambda q: -q[0] if isinstance(q[0], float) else 0)[:8])
