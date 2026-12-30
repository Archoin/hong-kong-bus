#!/usr/bin/env python3
"""Looks for faults in the finished game files of the constructor's blocks: the drawn buildings against the drawn ground.

  .venv-city/bin/python tools/city/constructor/check_game.py <block> [more] [--list]

  covered   a shop front or marked door with ground more than 0.15 m above its foot, by the metre of front
  hanging   a shop front or marked door more than 1.2 m above the ground in front of it
  open      a wall whose foot does not reach the ground, by the metre: one can look under the building
  empty     a marked place for a shop in a block that has its shops: rule 22 did not run on it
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
    ground, found = Ground(i, j), defaultdict(list)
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
    facts = GroundFacts()
    for s, r in zip(solid, rings):
        x, z = np.array(r.representative_point().coords[0])
        y = float(facts.height([x], [z])[0])
        if facts.cls([x], [z])[0] == 1 and s["y0"] < y + 4.5 and s["y1"] > y + .5:
            found["solid"].append(("over a road", s["building"], round(x, 1), round(z, 1)))
    return found, foot(near, centre, ground)


def foot(near, centre, ground):
    """Metres of outer wall whose lowest edge is above the ground."""
    P, normal = (np.concatenate([near[k][i] for k in ("ShellWall", "TodoMark", "V4Frame", "RoomWall") if k in near]) for i in (0, 1))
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
            print(f"{b}: covered {sum(q[0] for q in c):.1f} m in {len(c)} places | hanging {len(f['hanging'])} | open {len(o) * .5:.1f} m | solid {len(f['solid'])}" + (f" | empty {len(f['empty'])}" if "empty" in f else ""))
            if "--list" in sys.argv:
                for k, v in {**f, "open": o}.items():
                    print("   ", k, sorted(v, key=lambda q: -q[0] if isinstance(q[0], float) else 0)[:8])
