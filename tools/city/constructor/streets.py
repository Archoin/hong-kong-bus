"""The game's own streets for the constructor page: carriageways, pavements, kerbs, stairs, street walls, railings and road markings.

Nothing is modelled here. The tiles in assets/city/ground/ are what the game draws (scripts/city_ground.gd), built from the Highways Department
pavement polygons and the Lands Department survey (docs/CITY_GROUND_STAGE1.md); markings from the Transport Department (docs/ROAD_MARKINGS.md).
Which paving lies where comes from the same three pictures the game uses (docs/GROUND_MATERIALS.md).
"""
import base64
import json
import re
import struct
import zlib
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import binary_opening, gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parents[3]
GROUND = ROOT / "assets/city/ground"
PAGE = {"cw_asphalt": 20, "fw_clay_brick": 21, "fw_stone_slab": 21, "fw_concrete": 21, "survey_ground": 22, "WhitePaint": 24, "YellowPaint": 24}      # how the page draws it; all others 23, plain
KIND = {"b": ("i1", 1), "B": ("u1", 1), "h": ("<i2", 2), "H": ("<u2", 2), "I": ("<u4", 4), "f": ("<f4", 4)}
CODE = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}


def pack(a):
    return base64.b64encode(zlib.compress(a.tobytes(), 9)).decode()


def colours():
    """Surface colours of the game."""
    text = (ROOT / "scripts/city_ground.gd").read_text()
    return {k: tuple(bytes.fromhex(c)) for k, c in re.findall(r'"(\w+)": \[Color\("([0-9a-f]{6})"\)', text)}


def surfaces(path):
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    g, body = json.loads(raw[20:20 + n]), raw[28 + n:]

    def read(i):
        a = g["accessors"][i]
        v, (t, size), k = g["bufferViews"][a["bufferView"]], KIND[CODE[a["componentType"]]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        out = np.ndarray((a["count"], k), t, body, v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or size * k, size))
        return out / np.iinfo(t).max if a.get("normalized") else out.copy()
    assert not any(x.get(k) for x in g["nodes"] for k in ("translation", "rotation", "scale", "matrix")), path
    for m in g["meshes"]:
        for q in m["primitives"]:
            yield g["materials"][q["material"]]["name"], read(q["attributes"]["POSITION"]), read(q["attributes"]["NORMAL"]), read(q["indices"]).ravel()


def settle(name, p, n, land, x0, z0):
    """Under a building the land lies level with the land beside it (ground() in make_page.py). Changes p and n in place, says which corners moved."""
    if name not in ("survey_ground", "retaining_concrete"):
        return np.zeros(0, int)
    u = np.flatnonzero(shapely.contains_xy(land["built"], p[:, 0], p[:, 2]))
    dot = (p[u, 2] - z0) * 2, (p[u, 0] - x0) * 2
    look = lambda k, o=1: map_coordinates(land[k], dot, order=o, mode="nearest")
    old, side, by = p[u, 1].copy(), look("side", 0), look("edge") < .7          # by: beside a pavement, where a skirt runs from its edge down to the old land
    if name == "survey_ground":
        p[u, 1] = np.where(by, np.minimum(old, side), look("h"))
        n[u] = 0, 1, 0
    else:
        p[u, 1] = np.where(by, np.minimum(old, side), old)
    return u


def paved(tiles, x, z):
    """Height and class (2 pavement, 6 lane, 7 steps; 0 none) of the drawn paving at world points."""
    y, kind = np.zeros(len(x)), np.zeros(len(x), np.uint8)
    for i, j in tiles:
        f = GROUND / f"block_{i}_{j}.glb"
        here = np.flatnonzero((x >= 100 * i) & (x < 100 * i + 100) & (z >= 100 * j) & (z < 100 * j + 100))
        if not len(here) or not f.exists():
            continue
        for name, p, _, t in surfaces(f):
            k = 2 if name.startswith("fw_") else {"lane_concrete": 6, "stairs_granite": 7}.get(name)
            if not k:
                continue
            q = p[t].reshape(-1, 3, 3).astype(float)
            n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
            up = np.abs(n[:, 1]) > .3 * np.linalg.norm(n, axis=1)
            q, n = q[up], n[up]
            at, tri = shapely.STRtree(shapely.polygons(q[..., [0, 2]])).query(shapely.points(x[here], z[here]), predicate="intersects")
            at = here[at]
            v = q[tri, 0, 1] - (n[tri, 0] * (x[at] - q[tri, 0, 0]) + n[tri, 2] * (z[at] - q[tri, 0, 2])) / n[tri, 1]
            better = (kind[at] == 0) | (v > y[at])
            y[at[better]], kind[at[better]] = v[better], k
    return y, kind


def flights(tiles, cx, cz):
    """The flights of steps as drawn, seen from above: rings, each with the height of its lowest and highest tread."""
    out = []
    for i, j in tiles:
        f = GROUND / f"block_{i}_{j}.glb"
        for name, p, _, x in surfaces(f) if f.exists() else ():
            if name != "stairs_granite":
                continue
            t = p[x].reshape(-1, 3, 3) - [cx, 0, cz]
            n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            t = t[np.abs(n[:, 1]) > .7 * np.linalg.norm(n, axis=1)]
            if not len(t):
                continue
            flat = shapely.polygons(t[..., [0, 2]])
            whole = shapely.union_all(shapely.buffer(flat, .02)).buffer(-.02).simplify(.03)
            for q in getattr(whole, "geoms", [whole]):
                y = t[shapely.intersects(q, flat)][..., 1]
                if q.area > .1:
                    out.append({"ring": np.round(np.array(q.exterior.coords)[:-1], 2).tolist(), "y": [round(float(y.min()), 2), round(float(y.max()), 2)]})
    return out


def ledges(tiles, cx, cz, land, x0, z0):
    """Where a pavement ends in the open at another level without steps: thin rings along the edge, with its direction. 0.1 m counts between two pavements, 0.3 m down to anything else.
    Under a building the height of the land comes from `land`, not from the drawing: settle_ground.py moves it there, and the shops must come out the same before and after that."""
    T, walk = [], []
    for i, j in tiles:
        f = GROUND / f"block_{i}_{j}.glb"
        for name, p, _, x in surfaces(f) if f.exists() else ():
            if name.startswith(("rail", "riser", "retaining", "kerb")):
                continue
            t = p[x].reshape(-1, 3, 3) - [cx, 0, cz]
            n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            t = t[np.abs(n[:, 1]) > .3 * np.linalg.norm(n, axis=1) + 1e-9]
            T.append(t)
            walk.append(np.full(len(t), 2 if name.startswith("fw_") else 1 if name == "stairs_granite" else -1 if name == "survey_ground" else 0))
    if not T:
        return []
    T, walk = np.concatenate(T), np.concatenate(walk)
    tree, out = shapely.STRtree(shapely.polygons(T[..., [0, 2]])), []
    W = T[walk == 2]
    a, b, c = W.reshape(-1, 3), np.roll(W, -1, 1).reshape(-1, 3), np.roll(W, -2, 1).reshape(-1, 3)      # an edge and the corner across from it
    A, B = np.rint(a * 100).astype(int), np.rint(b * 100).astype(int)
    swap = (A[:, 0] > B[:, 0]) | (A[:, 0] == B[:, 0]) & ((A[:, 2] > B[:, 2]) | (A[:, 2] == B[:, 2]) & (A[:, 1] > B[:, 1]))
    key = np.where(swap[:, None], np.hstack([B, A]), np.hstack([A, B]))
    _, back, count = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    size = np.hypot(*(b - a)[:, [0, 2]].T)
    k = np.flatnonzero((count[back.ravel()] == 1) & (size > .03))
    a, b, c, size = a[k], b[k], c[k], size[k]
    d = (b - a)[:, [0, 2]] / size[:, None]
    n = np.stack([d[:, 1], -d[:, 0]], 1)
    n *= -np.sign(((c - a)[:, [0, 2]] * n).sum(1))[:, None]                      # out of the triangle
    m = np.maximum(1, np.ceil(size / .2)).astype(int)
    e = np.repeat(np.arange(len(m)), m)
    q = (np.arange(len(e)) - np.repeat(np.cumsum(m) - m, m) + .5) / m[e]
    p = a[e] + (b - a)[e] * q[:, None]
    o = p[:, [0, 2]] + n[e] * .06
    at, tri = tree.query(shapely.points(o), predicate="intersects")
    u, v, w = T[tri].transpose(1, 0, 2)
    s = np.cross(v - u, w - u)
    y = u[:, 1] - (s[:, 0] * (o[at, 0] - u[:, 0]) + s[:, 2] * (o[at, 1] - u[:, 2])) / s[:, 1]
    k = np.flatnonzero(walk[tri] < 0)
    k = k[shapely.contains_xy(land["built"], T[tri[k]][..., 0], T[tri[k]][..., 2]).any(1)]       # with a corner that it moves
    y[k] = map_coordinates(land["h"], ((o[at[k], 1] - z0) * 2, (o[at[k], 0] - x0) * 2), order=1, mode="nearest")
    top, paved = np.full(len(e), -np.inf), np.full(len(e), -np.inf)
    np.maximum.at(top, at, y)
    np.maximum.at(paved, at[walk[tri] > 0], y[walk[tri] > 0])
    other = np.where(np.isfinite(paved), paved, top)
    bad = np.isfinite(other) & np.where(np.isfinite(paved), np.abs(p[:, 1] - other) > .1, p[:, 1] - other > .3)
    start = np.flatnonzero(bad & ~(np.r_[False, bad[:-1]] & np.r_[False, e[1:] == e[:-1]]))
    for i in start:
        j = i
        while j + 1 < len(e) and bad[j + 1] and e[j + 1] == e[i]:
            j += 1
        g, half = e[i], size[e[i]] / m[e[i]] / 2
        r, l, s = p[i, [0, 2]] - d[g] * half, p[j, [0, 2]] + d[g] * half, n[g] * .04
        lo, hi = sorted((float(p[i, 1]), float(other[i])))
        out.append({"ring": np.round([r - s, l - s, l + s, r + s], 2).tolist(), "y": [round(lo, 2), round(hi, 2)], "along": np.round(d[g], 2).tolist()})
    return out


def streets(tiles, cx, cz, x0, z0, land):
    """tiles: [(i, j)]. One mesh: positions in whole millimetres, each as the step from the one before, which packs well."""
    colour, P, N, C, X, at, parts = colours(), [], [], [], [], 0, []
    for i, j in tiles:
        first = sum(map(len, X)), len(P)
        files = [GROUND / f"block_{i}_{j}.glb", GROUND / f"paint/block_{i}_{j}_paint.glb"]
        for f in files:
            if not f.exists():
                continue
            for name, p, n, x in surfaces(f):
                n = n[:, :3] / np.maximum(np.linalg.norm(n[:, :3], axis=1, keepdims=True), 1e-9)
                p = p - [cx, 0, cz]
                settle(name, p, n, land, x0, z0)
                P.append(np.rint(p * 1000).astype("<i4"))
                N.append(np.rint(n * 127).astype("i1"))
                C.append(np.tile(np.array([*colour[name], PAGE.get(name, 23)], "u1"), (len(p), 1)))
                X.append(x.astype("<i4") + at)
                at += len(p)
        if len(P) > first[1]:
            q = np.concatenate(P[first[1]:]) / 1000
            parts.append([first[0], sum(map(len, X)) - first[0], *np.round([*q.min(0), *q.max(0)], 1).tolist()])      # which triangles this tile has, and its box
    P, N, C, X = map(np.concatenate, (P, N, C, X))
    d = np.diff(P, axis=0, prepend=np.zeros((1, 3), "<i4")).astype("<i4")
    split = lambda a: np.frombuffer(a.tobytes(), "u1").reshape(-1, 4).T.copy()      # all first bytes, then all second bytes ...
    return {"n": len(P), "x": len(X), "tiles": parts, "p": pack(split(d.T.copy())), "nrm": pack(N.T.copy()), "c": pack(C.T.copy()), "i": pack(split(np.diff(X, prepend=0).astype("<i4")))}


def paving(x0, z0, x1, z1, cx, cz, land):
    """The game's paving pictures, cut to the map: code, direction, planted, concrete road; one dot every half metre."""
    from PIL import Image
    text = (ROOT / "assets/shaders/pbr_surface.gdshader").read_text()
    ox, oz = map(float, re.search(r"map_origin = vec2\(([-\d.]+), ([-\d.]+)\)", text).groups())
    w, h = map(float, re.search(r"map_size = vec2\(([-\d.]+), ([-\d.]+)\)", text).groups())
    Image.MAX_IMAGE_PIXELS = None
    code, angle, mix = (Image.open(GROUND / f"{n}.png") for n in ("surface_code", "paving_angle", "ground_mix"))
    nx, nz = round((x1 - x0) * 2), round((z1 - z0) * 2)

    def cut(im, how):
        s = im.width / w
        return np.asarray(im.resize((nx, nz), how, ((x0 - ox) * s, (z0 - oz) * s, (x1 - ox) * s, (z1 - oz) * s)))
    m = cut(mix, Image.BILINEAR).copy()
    disc = np.hypot(*np.mgrid[-3:4, -3:4]) <= 3.2                               # 3 m wide, as in surface_map.py: no strip of green between a pavement and a wall
    free = (m[..., 0] > 127) & ~land["under"][:nz, :nx] & (land["c"][:nz, :nx] == 0)
    m[..., 0] = np.rint(gaussian_filter(binary_opening(free, disc).astype(float), 1.0) * 255)
    out = np.dstack([cut(code, Image.NEAREST), cut(angle, Image.NEAREST), m[..., 0], m[..., 1]]).astype("u1")
    return {"x0": x0 - cx, "z0": z0 - cz, "w": nx, "h": nz, "t": pack(out)}
