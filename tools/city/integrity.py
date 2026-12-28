#!/usr/bin/env python3
"""Does a building look broken? Measures the visible result (triangles and materials) of any generator and scores it 0-100.

    .venv-city/bin/python tools/city/integrity.py <block> [--dir DIR] [--json OUT] [--jobs N] [--storeys ID]
    .venv-city/bin/python tools/city/integrity.py --selftest

--dir holds <block>.glb of a trial build (default assets/city/blocks). score(block, glb_path) returns the same as --json writes.
Nothing here asks how a building was made. A material whose name holds Glass or Window is a window, one with Todo is a placeholder
and left out, every other one is solid. Triangles go to buildings by position. Detail neither earns nor costs points.

The player sits in a bus: eye 2.5 m up, walls 5 to 60 m away, about 1100 pixels to the radian (75 degree view, 1080 lines). So 5 cm is
11 pixels at 5 m, 2 at 25 m and 1 at 55 m. Thresholds follow from that; each says why where it is set.

 1 holes      m2 of the inside of walls in sight (watertight.py)
 2 floating   m2 of pieces that touch nothing that stands on the ground; m of wall foot hanging over the ground; m sunk into it
 3 poking     m2 of details cut by a neighbour, running past the end of their wall, or crossing each other at a corner
 4 flicker    m2 where two different surfaces lie in one plane
 5 windows    cut windows, panes with a ledge or canopy running across them, storeys left blank in a wall that has windows, rows that jump
 6 crumpled   m2 of leaning, uneven or shard-like wall and roof
 7 pavement   m2 of mapped street blocked below head height where the survey leaves it open
 8 shape      section against the survey, metre by metre, and the height
10 support    a building that begins in the air with nothing below it in the game, neighbours included (--support: the whole game in a minute)
 9 shops      shop fronts with a wall standing out beside or before them (blocks with a frontage record only; loose arcade columns are fine),
              off the ground, with something hanging in front, on an uneven wall, with a name board half covered, or missing (shop_faults)
"""
from __future__ import annotations

import argparse
import functools
import json
import multiprocessing
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shells as B  # noqa: E402
import watertight  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

EYE = 2.5            # m, a seat in the bus
FAR = 60.0           # m, how far off a wall is still looked at
RES = 0.2            # m between lines of sight
STEP = 0.35          # m between the points that stand for a surface; with 0.2 m2 windows and 0.5 m wall cells nothing that counts falls between
TOUCH = 0.05         # m; a wider gap is seen: 11 pixels at 5 m, 2 at 25 m
CRUMB = 0.03         # m2; a loose piece smaller than this (17 x 17 cm) is under 4 x 4 pixels at 50 m
SAME = 0.001         # m; tested in this game (Godot 4.6 Forward+, near 0.2, far 16000, at x = -650): layers 0 mm apart fight at 20 to 500 m, 0.2 mm apart never
CLOSE = 0.015        # m; layers this close are listed, for renderers with a coarser depth buffer, but cost nothing
UP = np.array([0.0, 1.0, 0.0])
CELL = 0.1           # m, grid of the sections
SEAT = 0.5           # m; a big part this near what carries it is taken as resting on it: the crack cannot be seen from the street
CANT = 0.05          # m a face has to lean over its own height before it shows: 1 pixel at 55 m
SHARD = 0.3          # m; narrower facets read as crumbs
PAST = 0.3           # m past the end of a wall: 13 pixels at 25 m; less is the ordinary overlap of an awning
JUMP = 0.25          # m between the rows of neighbouring windows: 11 pixels at 25 m
LOW = 30.0           # m above the street: up to here a slab through a window (30 to 50 cm thick) is over 10 pixels from across the road
SHOP_FOOT = 0.1      # m the game's shop models reach below the floor height of the frontage record (measured on all 45 of block -7_-2)
FIN = 1.0            # m a wall stands out beside a shop front before it hides the shop from a bus that comes along the street
FIN_WIDE = 2.0       # m; a wider one is a building that stands further forward, not a wall in front of a shop
FIN_NEAR = 0.8       # m to either side of a shop front in which it belongs to it
STREET = (1, 2, 6)   # carriageway, footway, lane
OPEN = (0, 1, 2, 6, 7, 8)

# Points lost, and the amount at which all of them are lost. A fault grows linearly up to there.
#             points  from   full
PENALTY = {
    "holes": (40, 0.0, 4.0),            # m2: 2 x 2 m of missing wall is a wreck however large the building
    "floating": (30, 0.0, 6.0),         # m2 in the air: a balcony with its rail, or a shop's awning
    "hanging": (20, 0.0, 8.0),          # m of wall foot with daylight under it: one house front
    "sunk": (20, 0.3, 3.0),             # m: one storey under the street
    "poking": (20, 0.0, 8.0),           # m2 of cut or stray details: two or three awnings
    "flicker": (30, 0.0, 10.0),         # % of the visible surface
    "windows_cut": (15, 0.0, 10.0),     # % of the windows in sight
    "windows_blank": (15, 0.0, 25.0),   # % of the upper wall seen from the street
    "windows_jump": (8, 0.0, 20.0),     # % of the windows in sight
    "crumpled": (15, 1.0, 20.0),        # % of the visible surface; 1 % is an odd ledge
    "pavement": (20, 0.0, 4.0),         # m2 of plan: a wall across a 2 m pavement
    "shops": (30, 0.0, 3.0),            # shop fronts behind such a wall
    "shops_wrong": (30, 0.0, 2.0),      # shop fronts off the ground, with something hanging before them, or missing
    "shops_untidy": (10, 0.0, 3.0),     # shop fronts on a wall that steps in and out; name boards half covered
    "shape": (30, 4.0, 40.0),           # % of the surveyed section; 4 % is the grid and a flush facade detail
    "height": (10, 0.5, 6.0),           # m of the top: two storeys
}
BROKEN_CAP = 40.0    # integrity of a broken building, at most
PASS, PASS_LANDMARK = 75.0, 95.0


def combine(integrity, accuracy, broken):
    """The score of a building: 60 % integrity, 40 % the accuracy rows of docs/CITY_BLOCK_GUIDELINE.md. A broken one cannot pass."""
    s = 0.6 * integrity + 0.4 * accuracy
    return round(min(s, 50.0) if broken else s, 1)


# ------------------------------------------------------------------ reading

@functools.lru_cache(None)
def _openings():
    """Openings the shell shader draws in a UV cell, by style and by look number: left, right, sill, head."""
    src = (B.ROOT / "scripts/render_modes.gd").read_text()
    src = src[src.find("const SHELL_STYLES"):]
    src = src[:src.find("\n}")]
    style = {k: tuple(float(x) for x in v.split(",")) for k, v in re.findall(r'"(\w+)":\s*\{"opening": Vector4\(([^)]*)\)', src)}
    return style, {v["id"]: tuple(v["opening"]) for v in B.LOOKS.values()}


class Mesh:
    """All triangles of a build in world space, whatever the materials are called."""

    def __init__(self, surfaces):
        """surfaces: [(material, positions (n,3), indices (m,3), colours or None, uv or None, uv2 or None)]"""
        T, mat, col, uv, uv2, self.names = [], [], [], [], [], []
        for name, P, I, C, U, V in surfaces:
            if "todo" in name.lower() or not len(I):
                continue
            T.append(np.asarray(P, float)[I])
            mat.append(np.full(len(I), len(self.names)))
            col.append(np.asarray(C, float)[I][..., :3].mean(1) if C is not None else np.ones((len(I), 3)))
            uv.append(np.asarray(U, float)[I] if U is not None else np.full((len(I), 3, 2), np.nan))
            uv2.append(np.asarray(V, float)[I[:, 0]] if V is not None else np.full((len(I), 2), np.nan))
            self.names.append(name)
        self.T, self.mat, self.col, self.uv, self.uv2 = (np.concatenate(a) for a in (T, mat, col, uv, uv2))
        n = np.cross(self.T[:, 1] - self.T[:, 0], self.T[:, 2] - self.T[:, 0])
        size = np.linalg.norm(n, axis=1)
        ok = size > 1e-8
        self.T, self.mat, self.col, self.uv, self.uv2, n, size = (a[ok] for a in (self.T, self.mat, self.col, self.uv, self.uv2, n, size))
        self.n, self.area = n / size[:, None], size / 2
        self.window = np.array([bool(re.search("glass|window", k, re.I)) for k in self.names])[self.mat]
        # Pieces: triangles that share a corner (to 2 mm).
        _, v = np.unique(np.round(self.T.reshape(-1, 3) * 500).astype(np.int64), axis=0, return_inverse=True)
        v = v.reshape(-1, 3)
        g = coo_matrix((np.ones(2 * len(v)), (np.r_[v[:, 0], v[:, 0]], np.r_[v[:, 1], v[:, 2]])), shape=(v.max() + 1,) * 2)
        self.piece = np.unique(connected_components(g, directed=False)[1][v[:, 0]], return_inverse=True)[1]


def read(path, centre):
    b = Path(path).read_bytes()
    size = struct.unpack("<I", b[12:16])[0]
    js, blob = json.loads(b[20:20 + size]), b[28 + size:]

    def get(i):
        a = js["accessors"][i]
        v = js["bufferViews"][a["bufferView"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        t = np.dtype({5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]])
        at, wide = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", 0) or k * t.itemsize
        raw = np.ndarray((a["count"], k), t, blob, at, (wide, t.itemsize))
        return raw / np.iinfo(t).max if a.get("normalized") else raw

    out = []
    for m in js["meshes"]:
        for p in m["primitives"]:
            q = p["attributes"]
            name = js["materials"][p["material"]].get("name", "") if "material" in p else ""
            P = get(q["POSITION"]) + np.asarray(centre, float)
            I = get(p["indices"]).reshape(-1, 3).astype(int) if "indices" in p else np.arange(len(P)).reshape(-1, 3)
            out.append((name, P, I, *(get(q[k]) if k in q else None for k in ("COLOR_0", "TEXCOORD_0", "TEXCOORD_1"))))
    return Mesh(out)


# ------------------------------------------------------------------ small geometry

def points_on(T, step=STEP):
    """Points spread evenly over each triangle, at least one: (points, triangle of each, m2 each stands for)."""
    u, v = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    area = np.linalg.norm(np.cross(u, v), axis=1) / 2
    k = np.maximum(1, np.ceil(np.sqrt(area / (step * step / 2)))).astype(int)
    P, who, m2 = [], [], []
    for q in np.unique(k):
        t = np.where(k == q)[0]
        i, j = np.meshgrid(np.arange(q), np.arange(q))
        a, b = i + j <= q - 1, i + j <= q - 2
        w = np.r_[np.c_[i[a] + 1 / 3, j[a] + 1 / 3], np.c_[i[b] + 2 / 3, j[b] + 2 / 3]] / q
        P.append((T[t, 0][:, None] + w[None, :, :1] * u[t][:, None] + w[None, :, 1:] * v[t][:, None]).reshape(-1, 3))
        who.append(np.repeat(t, len(w)))
        m2.append(np.repeat(area[t] / len(w), len(w)))
    return np.concatenate(P), np.concatenate(who), np.concatenate(m2)


def rim_points(T, step):
    """Points along the edges of the triangles, corners included, and the triangle of each."""
    a = T.reshape(-1, 3)
    b = np.roll(T, -1, axis=1).reshape(-1, 3)
    k = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / step)).astype(int)
    at = np.repeat(np.arange(len(a)), k)
    f = (np.arange(len(at)) - np.repeat(np.cumsum(k) - k, k)) / k[at]
    return a[at] + f[:, None] * (b - a)[at], at // 3


def far(P, T):
    """Distance from each point to the triangle of the same row."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    n = np.cross(b - a, c - a)
    L = np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    n = n / L
    h = ((P - a) * n).sum(1)
    q = P - h[:, None] * n
    inside, edge = np.ones(len(P), bool), np.full(len(P), np.inf)
    for u, v in ((a, b), (b, c), (c, a)):
        d = v - u
        inside &= (np.cross(d, q - u) * n).sum(1) >= 0
        t = np.clip(((P - u) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        edge = np.minimum(edge, np.linalg.norm(u + t[:, None] * d - P, axis=1))
    return np.where(inside, np.abs(h), edge)


def basis(n):
    """Along and up a plane with normal n; for a wall: level, and vertical."""
    s = np.cross([0.0, 1.0, 0.0], n)
    s = s / np.linalg.norm(s) if np.linalg.norm(s) > 1e-3 else np.array([1.0, 0.0, 0.0])
    return s, np.cross(n, s)


def spots(P, w, N=None, apart=5.0, most=3):
    """Up to three places worth a look, the weightiest first, each with the way the surface faces (east, up, south)."""
    out = []
    if not len(P):
        return out
    w = np.asarray(w, float)
    k = np.round(P / 2).astype(int)                     # by weight gathered in 2 m cells
    _, c = np.unique(k, axis=0, return_inverse=True)
    c = c.ravel()
    total = np.bincount(c, w)
    for g in np.argsort(-total):
        m = np.where(c == g)[0]
        i = m[np.argmin(np.linalg.norm(P[m] - np.average(P[m], axis=0, weights=w[m] + 1e-9), axis=1))]
        if all(np.linalg.norm(P[i] - q["at"]) > apart for q in out):
            out.append({"at": np.round(P[i], 2).tolist(), **({"faces": np.round(N[i], 2).tolist()} if N is not None else {}), "size": round(float(total[g]), 2)})
        if len(out) == most:
            break
    return out


# ------------------------------------------------------------------ what can be seen

SIDES = [(az, el) for el in (8, -8, -20, -38, -58) for az in range(0, 360, 30)]       # from the bus: level to steeply up
ABOVE = [(az, 35) for az in range(15, 360, 60)] + [(15, 89)]                          # and from above, for roofs


def _first_hit(X, right, up, look, lo, size):
    """Nearest triangle along each line of sight."""
    P = np.stack([X @ right, X @ up, X @ look], -1)
    P[..., :2] = (P[..., :2] - lo) / RES
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    p0 = np.maximum(np.ceil(P[..., :2].min(1)), 0).astype(int)
    p1 = np.minimum(np.floor(P[..., :2].max(1)), np.array(size) - 1).astype(int)
    s = np.maximum(p1 - p0 + 1, 0)
    many = s[:, 0] * s[:, 1] * (np.abs(det) > 1e-6)
    near, who = np.full(size[0] * size[1], np.inf), np.full(size[0] * size[1], -1)
    todo = np.where(many > 0)[0]
    for part in np.split(todo, np.searchsorted(np.cumsum(many[todo]), np.arange(3e6, many.sum(), 3e6))):
        if not len(part):
            continue
        k = np.repeat(part, many[part])
        i = np.arange(len(k)) - np.repeat(np.cumsum(many[part]) - many[part], many[part])
        x, y = p0[k, 0] + i // s[k, 1], p0[k, 1] + i % s[k, 1]
        w1 = ((x - a[k, 0]) * (c[k, 1] - a[k, 1]) - (y - a[k, 1]) * (c[k, 0] - a[k, 0])) / det[k]
        w2 = ((b[k, 0] - a[k, 0]) * (y - a[k, 1]) - (b[k, 1] - a[k, 1]) * (x - a[k, 0])) / det[k]
        ok = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6)
        k, at = k[ok], (x * size[1] + y)[ok]
        z = a[k, 2] + w1[ok] * (b[k, 2] - a[k, 2]) + w2[ok] * (c[k, 2] - a[k, 2])
        np.minimum.at(near, at, z)
        hit = z <= near[at]
        who[at[hit]] = k[hit]
    with np.errstate(all="ignore"):
        gx = ((b[:, 2] - a[:, 2]) * (c[:, 1] - a[:, 1]) - (c[:, 2] - a[:, 2]) * (b[:, 1] - a[:, 1])) / det
        gy = ((c[:, 2] - a[:, 2]) * (b[:, 0] - a[:, 0]) - (b[:, 2] - a[:, 2]) * (c[:, 0] - a[:, 0])) / det
    return who, a, gx, gy


def _see(k):
    """For one view: which points are the first thing in sight, and which of those from a bus on a carriageway."""
    X, P, N, h, gf, mine = _W["see"]
    az, el = (SIDES + ABOVE)[k]
    a, e = np.radians(az + 3.1), np.radians(el)         # 3.1: never exactly along a wall that stands square to the grid
    look = np.array([np.cos(e) * np.sin(a), -np.sin(e), -np.cos(e) * np.cos(a)])
    right = np.array([np.cos(a), 0.0, np.sin(a)])
    up = np.cross(right, look)
    corners = X[:mine].reshape(-1, 3)
    q = np.c_[corners @ right, corners @ up]
    lo = q.min(0) - 0.037
    size = tuple(np.ceil((q.max(0) - lo) / RES).astype(int) + 1)
    who, o, gx, gy = _first_hit(X, right, up, look, lo, size)
    i = np.where((N @ look < -0.02) & (P[:, 1] > h))[0]
    p = (np.c_[P[i] @ right, P[i] @ up] - lo) / RES
    c = np.clip(np.rint(p).astype(int), 0, np.array(size) - 1)
    t = who[c[:, 0] * size[1] + c[:, 1]]
    with np.errstate(all="ignore"):
        front = o[t, 2] + gx[t] * (p[:, 0] - o[t, 0]) + gy[t] * (p[:, 1] - o[t, 1])      # that triangle's plane, at the point itself
    i = i[(t < 0) | (P[i] @ look <= front + 0.015)]
    seen, bus = np.zeros(len(P), bool), np.zeros(len(P), bool)
    seen[i] = True
    if k < len(SIDES):
        E, g = P[i].copy(), h[i]
        for _ in range(3):                              # back along the line of sight to eye height over the ground there
            s = (P[i, 1] - g - EYE) / look[1]
            E = P[i] - s[:, None] * look
            r = np.asarray(gf.height(E[:, 0], E[:, 2]), float)
            g = np.where(np.isfinite(r), r, g)
        bus[i[(s > 0) & (s * np.cos(e) < FAR) & (gf.cls(E[:, 0], E[:, 2]) == 1)]] = True
    return np.packbits(seen), np.packbits(bus)


# ------------------------------------------------------------------ sections

def cut(T, y):
    """Where the plane at height y cuts the triangles: ends (m,2,2) in plan and the way each piece faces."""
    d = T[:, :, 1] - y
    s = d < 0
    k = np.where(s.any(1) & ~s.all(1))[0]
    if not len(k):
        return np.zeros((0, 2, 2)), np.zeros((0, 2))
    t, d, s = T[k], d[k], s[k]
    lone = np.where(s.sum(1) == 1, s.argmax(1), (~s).argmax(1))
    r = np.arange(len(k))
    out = []
    for o in (1, 2):
        j = (lone + o) % 3
        f = d[r, lone] / (d[r, lone] - d[r, j])
        out.append((t[r, lone] + f[:, None] * (t[r, j] - t[r, lone]))[:, [0, 2]])
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, [0, 2]]
    return np.stack(out, 1), n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


class Body:
    """The solid of one building by height, from any mesh: areas its walls close in and face away from. A crack up to 0.2 m does not
    open it. Both the build and the survey go through this, so its rounding cancels out."""

    def __init__(self, T, box):
        self.T, self.lo = T, np.floor(np.array(box[:2]) - 3)
        self.size = tuple(np.ceil((np.array(box[2:]) + 3 - self.lo) / CELL).astype(int))
        self._raw, self._core, self._line = {}, {}, {}

    def raw(self, y):
        """(solid cells, is the section sound: do its walls close at all)"""
        y = round(float(y) * 4) / 4
        if y not in self._raw:
            self._line[y] = np.zeros(self.size, bool)
            self._raw[y] = self._solid(y + 0.013, self._line[y])
        return self._raw[y]

    def _solid(self, y, m):
        """m: takes the cells the walls themselves pass through."""
        S, N = cut(self.T, y)
        if not len(S):
            return m.copy(), True
        L = np.linalg.norm(S[:, 1] - S[:, 0], axis=1)
        k = np.maximum(1, np.ceil(L / 0.05)).astype(int)
        i = np.repeat(np.arange(len(S)), k)
        f = (np.arange(len(i)) - np.repeat(np.cumsum(k) - k, k) + 0.5) / k[i]
        P, w = S[i, 0] + f[:, None] * (S[i, 1] - S[i, 0]), (L / k)[i]

        def cell(p):
            c = np.floor((p - self.lo) / CELL).astype(int)
            return np.clip(c, 0, np.array(self.size) - 1)
        c = cell(P)
        m[c[:, 0], c[:, 1]] = True
        line = ndimage.binary_dilation(m, np.ones((3, 3)))
        area, count = ndimage.label(~line)
        if not count:
            return m & False, False
        out, inn = (area[tuple(cell(P + d * 0.3 * N[i]).T)] for d in (1, -1))
        opened, closed = np.bincount(out, w, count + 1), np.bincount(inn, w, count + 1)
        solid = closed > opened
        rim = np.unique(np.r_[area[0], area[-1], area[:, 0], area[:, -1]])
        solid[rim], solid[0] = False, False
        lost = w[np.isin(inn, rim) & np.isin(out, rim) & (inn > 0)].sum()
        m = solid[area]
        return ndimage.binary_dilation(m, np.ones((3, 3))) & (m | line), lost < 0.5 * w.sum()

    def plain(self, y):
        """Without anything thinner than half a metre: rails, fins, pipes and cooler boxes are detail, not shape."""
        return ndimage.binary_opening(self.raw(y)[0], np.ones((5, 5)))

    def core(self, y):
        """The building's mass: solid here and also a metre higher or lower, so without canopies and balcony slabs."""
        y = round(float(y) * 2) / 2
        if y not in self._core:
            a, b, c = self.plain(y), self.plain(y - 1), self.plain(y + 1)
            self._core[y] = a & (b | c)
        return self._core[y]

    def sound(self, P):
        """At which points the walls of the section close at all; where they do not, nothing can be said about inside and outside."""
        level = np.round(P[:, 1] * 2) / 2
        good = {y: self.raw(y)[1] and self.raw(y)[0].any() for y in np.unique(level)}
        return np.array([good[y] for y in level], bool)

    def has(self, P, grid="core", grow=0):
        """Which points lie in the mass ("core"), in anything solid ("raw") or in that or a surface ("any"); grow < 0: at least that many cells deep."""
        out = np.zeros(len(P), bool)
        c = np.floor((P[:, [0, 2]] - self.lo) / CELL).astype(int)
        ok = ((c >= 0) & (c < self.size)).all(1)
        level = np.round(P[:, 1] * 2) / 2
        for y in np.unique(level[ok]):
            k = ok & (level == y)
            m = self.core(y) if grid == "core" else self.raw(y)[0] if grid == "raw" else self.raw(y)[0] | self._line[round(y * 4) / 4]
            if grow and m.any():
                m = (ndimage.binary_dilation if grow > 0 else ndimage.binary_erosion)(m, np.ones((3, 3)), abs(grow))
            out[k] = m[c[k, 0], c[k, 1]]
        return out


# ------------------------------------------------------------------ block-wide measurements

def block_shift(M, S):
    """How far the whole build stands off the survey (east, south). Used only to tell whose wall is whose: in a terrace a build that is
    0.9 m off would otherwise hand each party wall to the next house. The shape is judged where it stands."""
    def walls(T):
        P, t, a = points_on(T, 1.0)
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None]
        k = (np.abs(n[t][:, 1]) < 0.1) & (a > 0.2)
        return np.c_[P[k][:, [0, 2]], 3 * n[t][k][:, [0, 2]]]
    Q, tree = walls(M.T), cKDTree(walls(np.concatenate(S)))
    if len(Q) < 10:
        return np.zeros(2)
    Q = Q[:: max(1, len(Q) // 4000)]
    cost = lambda d: float(np.minimum(tree.query(Q - [*d, 0, 0], distance_upper_bound=1.0)[0], 1.0).mean())
    best = here = (cost((0, 0)), 0.0, 0.0)
    for step, reach in ((0.4, 1.6), (0.1, 0.3)):
        _, x, z = best
        for a in np.arange(x - reach, x + reach + 1e-6, step):
            for b in np.arange(z - reach, z + reach + 1e-6, step):
                best = min(best, (cost((a, b)), float(a), float(b)))
    return np.array(best[1:]) if best[0] < 0.8 * here[0] else np.zeros(2)


def owners(M, rows, S, shift=(0.0, 0.0)):
    """Which building each triangle belongs to: the one just behind its surface, the upper one where a tower stands on a podium.
    A small piece goes as a whole to the building most of it belongs to; a stray bit of a large piece goes with the rest."""
    P = M.T.mean(1) - 0.3 * M.n - [shift[0], 0, shift[1]]
    pts = shapely.points(P[:, [0, 2]])
    base, top = np.array([s[..., 1].min() for s in S]), np.array([s[..., 1].max() for s in S])
    tree = shapely.STRtree([r["fp"] for r in rows])
    best, own = np.full(len(P), np.inf), np.zeros(len(P), int)
    p, b = tree.query(pts, predicate="dwithin", distance=2.0)
    d = shapely.distance(pts[p], tree.geometries[b])
    level = np.maximum(base[b] - 0.35 - P[p, 1], P[p, 1] - top[b] - 0.5).clip(0)       # m outside the height range of that building
    cost = d + 2 * level - 1e-3 * base[b]
    order = np.argsort(-cost, kind="stable")
    own[p[order]], best[p[order]] = b[order], cost[order]
    left = ~np.isfinite(best)
    if left.any():
        own[left] = tree.query_nearest(pts[left], all_matches=False)[1]
    k = M.piece.max() + 1
    votes = np.zeros((k, len(rows)))
    np.add.at(votes, (M.piece, own), M.area)
    total = votes.sum(1)
    lo, hi = np.full((k, 3), np.inf), np.full((k, 3), -np.inf)
    np.minimum.at(lo, M.piece, M.T.min(1))
    np.maximum.at(hi, M.piece, M.T.max(1))
    small = (hi - lo).max(1) < 15
    winner = votes.argmax(1)
    whole = votes.max(1) > 0.7 * total
    stray = votes[M.piece, own] < 0.15 * total[M.piece]
    return np.where((small & whole)[M.piece] | (whole[M.piece] & stray), winner[M.piece], own)


def layers(M):
    """Pairs of triangles that differ in look, face one way and overlap in one plane: (i, j, m2, point, gap)."""
    lo = M.T.reshape(-1, 3).mean(0)
    C = M.T - lo
    d = (C.mean(1) * M.n).sum(1)
    found = {}
    for sh in (0.0, 0.5):                                # two offset sortings, so no pair is split by a class limit
        key = np.c_[np.floor(M.n * 500 + sh), np.floor(d / 0.1 + sh)].astype(np.int64)
        _, g, n = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        g = g.ravel()
        order = np.argsort(g, kind="stable")
        ends = np.cumsum(n)
        for e, c in zip(ends, n):
            if c < 2:
                continue
            t = order[e - c:e]
            if len(set(M.mat[t])) == 1 and np.ptp(M.col[t], axis=0).max() < 0.04:
                continue
            a, b = basis(M.n[t[0]])
            poly = shapely.polygons(np.stack([C[t] @ a, C[t] @ b], -1))
            tree = shapely.STRtree(poly)
            i, j = tree.query(poly, predicate="intersects")
            k = i < j
            i, j = i[k], j[k]
            ti, tj = t[i], t[j]
            k = (M.mat[ti] != M.mat[tj]) | (np.abs(M.col[ti] - M.col[tj]).max(1) > 0.04)       # one look twice: nothing to see
            i, j, ti, tj = i[k], j[k], ti[k], tj[k]
            if not len(i):
                continue
            x = shapely.intersection(poly[i], poly[j])
            m2 = shapely.area(x)
            k = m2 > 1e-4
            c2 = shapely.get_coordinates(shapely.centroid(x[k]))
            ti, tj, m2 = ti[k], tj[k], m2[k]
            Q = c2[:, :1] * a + c2[:, 1:] * b + d[t[0]] * M.n[t[0]]
            gap = np.abs(((Q - C[ti, 0]) * M.n[ti]).sum(1) - ((Q - C[tj, 0]) * M.n[tj]).sum(1))
            for r in np.where(gap < CLOSE)[0]:
                found[min(ti[r], tj[r]), max(ti[r], tj[r])] = (m2[r], Q[r] + lo, gap[r])
    if not found:
        return np.zeros((0, 2), int), np.zeros(0), np.zeros((0, 3)), np.zeros(0)
    return np.array(list(found)), np.array([v[0] for v in found.values()]), np.array([v[1] for v in found.values()]), np.array([v[2] for v in found.values()])


def _touching(P, of, T, own, reach):
    """Pairs (piece of a point, piece of a triangle) within reach of each other. In 3 m slabs, or every storey of a tower would be compared."""
    out = []
    a, b = np.floor((T[..., 1].min(1) - reach) / 3).astype(int), np.floor((T[..., 1].max(1) + reach) / 3).astype(int)
    at = np.floor(P[:, 1] / 3).astype(int)
    flat = shapely.convex_hull(shapely.multipoints(T[..., [0, 2]]))
    for y in np.unique(at):
        t, p = np.where((a <= y) & (b >= y))[0], np.where(at == y)[0]
        if not len(t):
            continue
        tree = shapely.STRtree(flat[t])
        for q in np.array_split(p, len(p) // 20000 + 1):
            i, j = tree.query(shapely.points(P[q][:, [0, 2]]), predicate="dwithin", distance=reach)
            i, j = q[i], t[j]
            k = (of[i] != own[j]) & (P[i, 1] > T[j, :, 1].min(1) - reach) & (P[i, 1] < T[j, :, 1].max(1) + reach)
            i, j = i[k], j[k]
            k = far(P[i], T[j]) <= reach
            if k.any():
                out.append(np.unique(np.c_[of[i[k]], own[j[k]]], axis=0))
    return np.concatenate(out) if out else np.zeros((0, 2), int)


def loose(M, own, rows, S, X, gf):
    """Clusters of touching pieces that nothing carries: (cluster of each triangle, is it loose)."""
    k = M.piece.max() + 1
    T, of = np.concatenate([M.T, X]), np.r_[M.piece, np.full(len(X), k)]       # k: the surveyed buildings of the next blocks, which stand
    V, first = np.unique(np.c_[np.round(M.T.reshape(-1, 3), 3), np.repeat(M.piece, 3)], axis=0, return_index=True)
    P, p_of = V[:, :3], V[:, 3].astype(int)
    pairs = _touching(P, p_of, T, of, TOUCH)
    g = np.asarray(gf.height(P[:, 0], P[:, 2]), float)
    low = np.full(k + 1, np.inf)
    np.minimum.at(low, p_of, P[:, 1])
    stands = np.zeros(k + 1, bool)
    np.logical_or.at(stands, p_of, P[:, 1] <= np.where(np.isfinite(g), g, np.nanmin(np.r_[g, 1e9])) + 0.1)
    stands[k] = True
    home = np.zeros(k + 1, int)
    home[M.piece] = own
    for b, (r, s) in enumerate(zip(rows, S)):            # a tower whose podium the survey puts under it, in this block or the next
        base = s[..., 1].min()
        if base > r["ground"][1] + 2.5:
            stands[:k] |= (home[:k] == b) & (low[:k] <= base + 0.3)

    def groups():
        return connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(k + 1,) * 2), directed=False)[1]
    m2 = np.bincount(M.piece, M.area, k + 1)
    for reach, step, size in ((TOUCH, 0.05, 0), (SEAT, 0.25, 50)):       # what no corner touches: along the edges; then the big parts, more loosely
        c = groups()
        held = np.bincount(c, stands) > 0
        big = np.bincount(c, m2) >= size
        t = np.where(~held[c[M.piece]] & big[c[M.piece]])[0]
        if len(t):
            E, e = rim_points(M.T[t], step)
            pairs = np.concatenate([pairs, _touching(E, M.piece[t][e], T, of, reach)])
            if size:                                      # and from the other side: corners of what stands near a face of the big part
                Q = held[c[p_of]]
                pairs = np.concatenate([pairs, _touching(P[Q], p_of[Q], M.T[t], M.piece[t], reach)])
    c = groups()
    return c[M.piece], ~(np.bincount(c, stands) > 0)[c[M.piece]]


# ------------------------------------------------------------------ windows

def windows(M, own):
    """Every window as a rectangle on its wall, whether the shell shader draws it or it is modelled glass:
    dict of arrays: centre c, normal n, along s, half width w, half height h, building b, clipped share."""
    style, look = _openings()
    out, halves = [], []
    t = np.where(M.window & (np.abs(M.n[:, 1]) < 0.5))[0]
    drawn = np.array(["shellwindow" in k.lower() for k in M.names])[M.mat[t]] & np.isfinite(M.uv[t]).all((1, 2))
    a = t[drawn]
    if len(a):
        # Quads: triangles that share a corner in space and in UV.
        v = np.unique(np.c_[np.round(M.T[a].reshape(-1, 3) * 500), np.round(M.uv[a].reshape(-1, 2) * 200)].astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
        g = coo_matrix((np.ones(2 * len(v)), (np.r_[v[:, 0], v[:, 0]], np.r_[v[:, 1], v[:, 2]])), shape=(v.max() + 1,) * 2)
        q = connected_components(g, directed=False)[1][v[:, 0]]
        for k in np.unique(q):
            r = a[q == k]
            name, num = M.names[M.mat[r[0]]], int((M.uv2[r[0], 1] + 0.5) // 32) if np.isfinite(M.uv2[r[0], 1]) else 0
            o = look.get(num) if num else style.get(name.split("_", 1)[-1], (0.12, 0.88, 0.28, 0.82))
            if o is None or o[3] - o[2] < 0.05:
                continue
            sheet = shapely.union_all(shapely.polygons(M.uv[r]))
            big = r[np.argmax(M.area[r])]
            J, *_ = np.linalg.lstsq(np.c_[M.uv[big], np.ones(3)], M.T[big], rcond=None)     # UV to world
            u0, v0, u1, v1 = sheet.bounds
            i, j = (x.ravel() for x in np.meshgrid(np.arange(np.floor(u0 + 1e-3), np.ceil(u1 - 1e-3)), np.arange(np.floor(v0 + 1e-3), np.ceil(v1 - 1e-3))))
            if not len(i) or len(i) > 20000:
                continue
            box = shapely.box(i + o[0], j + o[2], i + o[1], j + o[3])
            part = shapely.area(shapely.intersection(box, sheet)) / shapely.area(box)
            C = np.c_[i + (o[0] + o[1]) / 2, j + (o[2] + o[3]) / 2, np.ones(len(i))] @ J
            flat = bool((M.n[r] @ M.n[big] > 0.9986).all())             # 3 degrees
            for m in np.where(part > 0.05)[0]:
                pane = (C[m], M.n[big], np.linalg.norm(J[0]) * (o[1] - o[0]) / 2, np.linalg.norm(J[1]) * (o[3] - o[2]) / 2, own[big], 1 - part[m], flat)
                if part[m] > 0.95:
                    out.append(pane)
                else:
                    x = shapely.get_coordinates(shapely.intersection(box[m], sheet))
                    halves.append((pane, np.c_[x, np.ones(len(x))] @ J))
    # An opening drawn across the seam of two facets (a round corner) is one window: its parts touch and add up to a whole.
    if halves:
        x = np.concatenate([q for _, q in halves])
        at = np.repeat(np.arange(len(halves)), [len(q) for _, q in halves])
        k = cKDTree(x).query_pairs(0.05, output_type="ndarray")
        g = connected_components(coo_matrix((np.ones(len(k)), (at[k[:, 0]], at[k[:, 1]])), shape=(len(halves),) * 2), directed=False)[1]
        for q in np.unique(g):
            m = np.where(g == q)[0]
            have = sum(1 - halves[i][0][5] for i in m)
            best = halves[min(m, key=lambda i: halves[i][0][5])][0]
            out.append((*best[:5], max(0.0, 1 - have) if have < 0.95 or len(m) == 1 else 0.0, best[6] and len(m) == 1))
    a = t[~drawn]
    if len(a):
        # A pane: glass triangles of one plane that share corners with each other. Through a frame or a reveal they do not join, or all
        # the panes of a wall welded to their openings would be one window. The plane is part of the corner's key.
        v = np.c_[np.round(M.T[a].reshape(-1, 3) * 500), np.repeat(np.round(M.n[a] * 20), 3, 0) + 0.0].astype(np.int64)
        v = np.unique(v, axis=0, return_inverse=True)[1].reshape(-1, 3)
        g = coo_matrix((np.ones(2 * len(v)), (np.r_[v[:, 0], v[:, 0]], np.r_[v[:, 1], v[:, 2]])), shape=(v.max() + 1,) * 2)
        key = connected_components(g, directed=False)[1][v[:, 0]]
        for k in np.argsort(key, kind="stable")[np.r_[0, np.where(np.diff(np.sort(key)))[0] + 1]]:
            r = a[key == key[k]]
            n = np.average(M.n[r], axis=0, weights=M.area[r])
            n /= np.linalg.norm(n)
            s, up = basis(n)
            Q = M.T[r].reshape(-1, 3)
            x, y = Q @ s, Q @ up
            w, h = np.ptp(x) / 2, np.ptp(y) / 2
            if min(w, h) < 0.1:                           # a glazing strip, no window
                continue
            out.append((s * (x.min() + w) + up * (y.min() + h) + n * (Q @ n).mean(), n, w, h, own[r[0]], 0.0, True))
    if not out:
        return {k: np.zeros((0, 3) if k in "cn" else 0) for k in ("c", "n", "w", "h", "b", "clip", "flat")}
    c, n, w, h, b, clip, flat = zip(*out)
    return {"c": np.array(c), "n": np.array(n), "w": np.array(w), "h": np.array(h), "b": np.array(b), "clip": np.array(clip), "flat": np.array(flat)}


# ------------------------------------------------------------------ one building

def _planes(T, n, area, use):
    """Flat faces: triangles of one plane that lie together, joined across any seams. Yields (triangles, polygon, normal)."""
    t = np.where(use)[0]
    if not len(t):
        return
    d = (T[t].mean(1) * n[t]).sum(1)
    key = np.unique(np.c_[np.round(n[t] * 60), np.round(d / 0.04)].astype(np.int64), axis=0, return_inverse=True)[1].ravel()      # 1 degree, 4 cm
    order = np.argsort(key, kind="stable")
    for r in np.split(t[order], np.where(np.diff(key[order]))[0] + 1):
        m = np.average(n[r], axis=0, weights=area[r])
        m /= np.linalg.norm(m)
        s, up = basis(m)
        poly = shapely.polygons(np.stack([T[r] @ s, T[r] @ up], -1))
        parts = shapely.get_parts(shapely.union_all(shapely.buffer(poly, 0.02, join_style="mitre", mitre_limit=2)))
        if len(parts) == 1:
            yield r, parts[0], m
            continue
        at = shapely.STRtree(parts).query_nearest(shapely.centroid(poly), all_matches=False)[1]
        for k in np.unique(at):
            yield r[at == k], parts[k], m


def judge(b):
    """All measurements of building number b."""
    W = _W["ctx"]
    M, rows, S, own, gf, street = (W[k] for k in ("M", "rows", "S", "own", "gf", "street"))
    P, P_t, P_a, vis, bus = (W[k] for k in ("P", "P_t", "P_a", "vis", "bus"))
    row, sv = rows[b], S[b]
    t = np.where(own == b)[0]
    raw, where, notes = {}, {}, []
    glow, ghigh = row["ground"]
    out = {"id": row["id"], "footprint_m2": round(row["fp"].area, 1), "height_m": round(float(np.ptp(sv[..., 1])), 1)}
    if not len(t) or M.area[t].sum() < 5:
        return {**out, "missing": True, "raw": {}, "where": {}, "notes": ["nothing built here"], "storeys": []}
    mine = own[P_t] == b
    p, pt, pa, pv, pb = P[mine], P_t[mine], P_a[mine], vis[mine], bus[mine]
    pn = M.n[pt]
    seen = float(pa[pv].sum())
    raw["visible_m2"], raw["triangles"] = seen, len(t)
    seen = max(seen, 1.0)
    x0, z0, x1, z1 = row["fp"].bounds
    q = M.T[t].reshape(-1, 3)
    box = (max(x0 - 4, min(x0, q[:, 0].min())), max(z0 - 4, min(z0, q[:, 2].min())), min(x1 + 4, max(x1, q[:, 0].max())), min(z1 + 4, max(z1, q[:, 2].max())))
    body = Body(M.T[t], box)

    # 1 holes ------------------------------------------------------
    h = W["holes"].get(row["id"])
    raw["hole_m2"] = h[0] if h else 0.0
    where["holes"] = [{"at": list(h[2]), "size": h[0], "seen_from_azimuth": h[1][0], "elevation": h[1][1]}] if h else []

    # 2 floating ---------------------------------------------------
    c = W["cluster"][pt]
    f = W["loose"][pt] & pv
    size = np.bincount(c[f], pa[f], W["cluster"].max() + 1)
    f &= size[c] > CRUMB
    raw["floating_m2"], raw["floating_pieces"] = float(pa[f].sum()), len(np.unique(c[f]))
    where["floating"] = spots(p[f], pa[f], pn[f])
    raw["hanging_m"], raw["sunk_m"] = 0.0, 0.0
    where["hanging"] = []
    if sv[..., 1].min() < ghigh + 2.5:                    # not a tower on a podium
        low = t[M.T[t][..., 1].min(1) < ghigh + 3]
        E, e = rim_points(M.T[low], 0.2)
        g = np.asarray(gf.height(E[:, 0], E[:, 2]), float)
        ok = np.isfinite(g)
        E, e, g = E[ok], e[ok], g[ok]
        cell = np.floor(E[:, [0, 2]] / 0.5).astype(int)
        if len(cell):
            cell -= cell.min(0) - 1
            H = np.full(cell.max(0) + 2, np.inf)
            np.minimum.at(H, (cell[:, 0], cell[:, 1]), E[:, 1] - g)
            H = ndimage.minimum_filter(H, 3, mode="constant", cval=np.inf)      # a plinth just behind the wall closes the gap
            wall = np.abs(M.n[low][e][:, 1]) < 0.3
            tall = np.full(H.shape, -np.inf)
            np.maximum.at(tall, (cell[wall, 0], cell[wall, 1]), M.T[low][e[wall]][..., 1].max(1) - g[wall])
            G = tall - H > 1.0                            # a wall, not the rim of a canopy or a step
            # A crack under 10 cm is the shadow of the wall; over 1.5 m it is an arcade or an overhang.
            G &= (H > 0.1) & (H < 1.5)
            k = wall & G[cell[:, 0], cell[:, 1]] & np.isin(gf.cls(E[:, 0], E[:, 2]), OPEN)
            k &= ~body.has(np.c_[E[:, 0], g + 0.5, E[:, 2]], grow=-3)
            k &= E[:, 1] - g < 1.5
            foot = np.zeros(H.shape, bool)
            foot[cell[k, 0], cell[k, 1]] = True
            lab, n_ = ndimage.label(foot, np.ones((3, 3)))
            for j_, at in enumerate(ndimage.find_objects(lab)):      # a post under a canopy is no wall: a foot is over 1 m long
                if max(v.stop - v.start for v in at) < 3:
                    foot[lab == j_ + 1] = False
            k &= foot[cell[:, 0], cell[:, 1]]
            raw["hanging_m"] = 0.5 * len(np.unique(cell[k], axis=0))
            where["hanging"] = spots(E[k], np.ones(k.sum()), M.n[low][e[k]])
    s_p, s_t, s_a = points_on(sv)
    s_n = np.cross(sv[:, 1] - sv[:, 0], sv[:, 2] - sv[:, 0])
    s_n /= np.linalg.norm(s_n, axis=1)[:, None]
    flat_b, flat_s = pn[:, 1] > 0.5, s_n[s_t][:, 1] > 0.5
    top, s_top = _top(p[flat_b, 1], pa[flat_b]), _top(s_p[flat_s, 1], s_a[flat_s])       # the highest square metre one could stand on, so no aerial counts
    if not np.isfinite(s_top):                                                 # a survey model without a square metre of flat roof
        s_top = float(sv[..., 1].max())
    raw["top_difference_m"] = float(top - s_top) if np.isfinite(top + s_top) else 0.0
    if sv[..., 1].min() < ghigh + 2.5:
        raw["sunk_m"] = float(max(0.0, min(-raw["top_difference_m"], glow - q[:, 1].min() - 1.5)))      # foundations go 0.5 to 1 m down

    # 8 shape ------------------------------------------------------
    survey = Body(sv, box)
    ys = np.arange(max(sv[..., 1].min(), glow) + 0.5, max(s_top, top if np.isfinite(top) else s_top), 1.0)
    storeys, extra, missing, total, skipped, off, worst = [], 0.0, 0.0, 0.0, 0, [], (0.0, [])
    for y in ys:
        a, s1 = survey.raw(y)
        d, s2 = body.raw(y)
        a, d = survey.plain(y), body.plain(y)
        line = {"y0": round(float(y) - 0.5, 2), "y1": round(float(y) + 0.5, 2)}
        if not (s1 and s2) or (a.sum() == 0 and y < s_top - 0.5):
            storeys.append({**line, "iou": None})         # an open section says nothing about the shape; an open build shows up as a hole
            skipped += 1
            continue
        both, one = (a & d).sum(), (a | d).sum()
        m, e = (a & ~d).sum() * CELL ** 2, (d & ~a).sum() * CELL ** 2
        storeys.append({**line, "iou": round(float(both / one), 3) if one else 1.0, "missing_m2": round(float(m), 1), "extra_m2": round(float(e), 1)})
        missing, extra, total = missing + m, extra + e, total + a.sum() * CELL ** 2
        if a.any() and d.any() and both > 0.5 * a.sum():
            off.append(np.array(ndimage.center_of_mass(d)) - ndimage.center_of_mass(a))
        if m + e > worst[0]:
            k = ndimage.binary_opening(a ^ d, np.ones((3, 3)))
            k = np.argwhere(k if k.any() else a ^ d)
            k = k[len(k) // 2] * CELL + body.lo
            worst = (m + e, [{"at": [round(float(k[0]), 2), round(float(y), 2), round(float(k[1]), 2)], "size": round(float(m + e), 1)}])
    raw["shape_missing_pct"], raw["shape_extra_pct"] = (100 * v / max(total, 1.0) for v in (missing, extra))
    raw["shape_difference_pct"] = raw["shape_missing_pct"] + raw["shape_extra_pct"]
    raw["heights_without_section"], raw["heights"] = skipped, len(ys)
    if len(ys) and skipped > 0.6 * len(ys):               # open at the party walls nobody sees: the few heights left cannot stand for the whole
        raw["shape_difference_pct"] = 0.0
        notes.append(f"shape not judged: {skipped} of {len(ys)} heights have no closed section")
    raw["shift_m"] = float(np.linalg.norm(np.median(off, axis=0)) * CELL) if off else 0.0
    where["shape"] = worst[1]
    if raw["shift_m"] > 0.3:
        dx, dz = np.median(off, axis=0) * CELL
        notes.append(f"the build stands {raw['shift_m']:.2f} m off the survey ({dx:+.2f} east, {dz:+.2f} south)")

    # 3 poking through ---------------------------------------------
    near = [k for k, r in enumerate(rows) if k != b and r["fp"].distance(row["fp"]) < 3]
    others = [Body(M.T[own == k], rows[k]["fp"].bounds) for k in near if (own == k).any()]
    others += [Body(s, f.bounds) for f, s in W["beside"] if f.distance(row["fp"]) < 3]
    n_piece = M.piece.max() + 1
    outside = ~body.has(p, grow=1)
    count = np.bincount(M.piece[pt], pa, n_piece)
    share = np.bincount(M.piece[pt], pa * outside, n_piece) / np.maximum(count, 1e-9)
    detail = (share > 0.6) & (count > 0) & (count < 0.25 * M.area[t].sum())      # stands out from the building's mass
    in_detail = detail[M.piece[pt]]
    look = np.where(in_detail & pv)[0]
    k = np.where(in_detail)[0]
    inside = np.zeros(len(p), bool)
    for o in others:
        inside[k] |= o.has(p[k], grow=-2)                 # 0.2 m deep: resting against the next house is fine
    part = np.bincount(M.piece[pt], pa * inside, n_piece) / np.maximum(count, 1e-9)
    bad = {}
    for c_ in np.unique(M.piece[pt][look]):
        if 0.08 < part[c_] < 0.95:                        # less touches it, more is swallowed and out of sight
            bad[c_] = "cut by a neighbour"
    lo, hi = np.full((n_piece, 3), np.inf), np.full((n_piece, 3), -np.inf)
    np.minimum.at(lo, M.piece[t], M.T[t].min(1))
    np.maximum.at(hi, M.piece[t], M.T[t].max(1))
    facing, ends = {}, {}
    by = {c_: v for c_, v in _groups(M.piece[pt], detail)}
    for c_, v in by.items():
        if not pv[v].any() or (hi[c_] - lo[c_])[[0, 2]].max() < 0.4:
            continue
        frame = _wall_behind(body, p[v], M, t)
        if frame is None:
            continue
        n2, s2 = frame
        facing[c_] = n2
        corners = M.T[t[M.piece[t] == c_]].reshape(-1, 3)
        a, d = corners[:, [0, 2]] @ s2, corners[:, [0, 2]] @ n2
        y = float(np.median(corners[:, 1]))
        at = np.arange(a.min() + 0.05, a.max(), 0.1)
        if not len(at):
            continue
        g = np.stack([at[:, None] * s2 + (d.min() - r) * n2 for r in np.arange(0.05, 0.65, 0.1)], 1).reshape(-1, 2)
        back = np.zeros(len(at), bool)
        for level in (y, y + 1, y - 1):
            back |= body.has(np.c_[g[:, 0], np.full(len(g), level), g[:, 1]]).reshape(len(at), -1).any(1)
        if not back.any():
            continue
        first, last = at[back][0], at[back][-1]
        for over, side in ((first - at[0], -1), (at[-1] - last, 1)):
            if over <= PAST:
                continue
            end = first if side < 0 else last
            # It may turn the corner: then something of the building stands out from the next wall at the same height.
            o = outside & (np.abs(p[:, 1] - y) < 0.6 + (hi[c_] - lo[c_])[1] / 2)
            o[o] = (side * (p[o][:, [0, 2]] @ s2 - end) > 0.05) & (p[o][:, [0, 2]] @ n2 < d.min() - 0.3) & (side * (p[o][:, [0, 2]] @ s2 - end) < over + 0.5)
            if not (o & pv).any():
                bad.setdefault(c_, f"{over:.1f} m past the end of its wall")
                ends.setdefault(c_, (s2, side, end))
    crossed = _crossings(M, t, facing, lo, hi, np.bincount(pt, pv, len(M.T)) > 0, body)
    for c_ in crossed:
        bad.setdefault(c_, "crosses another at a corner")
    # What the survey has in the same place is really there: a ledge or canopy that does run on. (Any generator; its block-wide offset is taken off first.)
    if bad:
        T_s = np.concatenate([S[k] for k in [b, *near]])
        real = cKDTree(points_on(T_s, 0.25)[0])
        for c_ in list(bad):
            v = np.where(M.piece[pt] == c_)[0]
            if (real.query(p[v] - [W["shift"][0], 0, W["shift"][1]])[0] < 0.3).mean() > 0.7:
                del bad[c_]
    # Only the part near the fault counts, not all of a cornice that is wrong at one end.
    k = np.zeros(len(p), bool)
    for c_ in bad:
        v = np.where((M.piece[pt] == c_) & pv)[0]
        if "past" in bad[c_]:
            s2, side, end = ends[c_]
            v = v[side * (p[v][:, [0, 2]] @ s2 - end) > 0]
        else:
            x = np.array(crossed[c_]) if c_ in crossed and "crosses" in bad[c_] else p[(M.piece[pt] == c_) & inside]
            v = v[cKDTree(x).query(p[v])[0] < 1.0] if len(x) else v
        k[v] = True
    raw["poking_m2"], raw["poking_pieces"] = float(pa[k].sum()), len(np.unique(M.piece[pt][k]))
    where["poking"] = []
    m2 = np.bincount(M.piece[pt][k], pa[k], n_piece)
    for c_ in sorted(bad, key=lambda c: -m2[c]):          # the three largest, each at the point in sight nearest its middle
        v = np.where(k & (M.piece[pt] == c_))[0]
        if len(v) and len(where["poking"]) < 3:
            i = v[np.argmin(np.linalg.norm(p[v] - p[v].mean(0), axis=1))]
            where["poking"].append({"at": np.round(p[i], 2).tolist(), "faces": np.round(pn[i], 2).tolist(), "size": round(float(m2[c_]), 2), "why": bad[c_],
                                    "from": np.round(lo[c_], 1).tolist(), "to": np.round(hi[c_], 1).tolist()})
    kinds = {}
    for c_ in np.unique(M.piece[pt][k]):
        w = "past the end of its wall" if "past" in bad[c_] else bad[c_]
        kinds[w] = kinds.get(w, 0) + 1
    raw["poking_kinds"] = kinds

    # 4 flicker ----------------------------------------------------
    L = W["layers"]
    k = (own[L["pair"][:, 0]] == b) & L["vis"]
    k2 = k & (L["gap"] < SAME)
    raw["flicker_m2"], raw["close_layers_m2"] = float(L["m2"][k2].sum()), float(L["m2"][k].sum())
    raw["flicker_pct"] = 100 * raw["flicker_m2"] / seen
    where["flicker"] = spots(L["at"][k2], L["m2"][k2], M.n[L["pair"][k2, 0]])

    # 5 windows ----------------------------------------------------
    F = W["windows"]
    i = np.where((F["b"] == b) & F["vis"])[0] if len(F["b"]) else np.zeros(0, int)
    raw["windows"], raw["windows_built"] = len(i), int((F["b"] == b).sum())
    cutw, cause = np.zeros(len(i)), np.zeros(len(i), int)
    for r, k in enumerate(i):
        s, up = basis(F["n"][k])
        a = np.linspace(-0.9, 0.9, int(np.clip(2 * F["w"][k] / 0.3, 4, 30))) * F["w"][k]
        e = np.linspace(-0.9, 0.9, int(np.clip(2 * F["h"][k] / 0.3, 4, 30))) * F["h"][k]
        a, e = (v.ravel() for v in np.meshgrid(a, e))
        Q = F["c"][k] + a[:, None] * s + e[:, None] * up
        hid = np.zeros(len(Q), bool)
        for o in [body, *others]:
            hid |= o.has(Q + 0.25 * F["n"][k])            # just in front; the mass leaves out whatever is thinner than 0.5 m or lower than a storey: frames, sills, coolers, hoods, rails
        # Nothing of any building within 3 m behind it: not the room, nor the other side of a bay. Nor in front, as with the inner face of a glass bay.
        bare = np.abs(e) < max(F["h"][k] - 0.25, 0.2)     # sections are 0.5 m apart, so they may miss what is as low as the pane itself
        for back in np.r_[0.15:3.05:0.1, -3.05:-0.1:0.1]:                       # 0.15: past the cell of the pane
            if not bare.any():
                break
            for o in [body, *others]:
                bare[bare] = ~o.has(Q[bare] - back * F["n"][k], "any")
        bare &= body.sound(Q)                             # a wall is missing there: that is a hole, not a cut window
        gone = hid.mean() > 0.95                          # quite buried: nobody sees it
        if not F["flat"][k] or F["clip"][k] > 0.05:
            hid[:], bare[:] = False, False                # drawn round a curve: its place is only known roughly. Clipped: the lost part is not there to be hidden, and counts below
        if 2 * F["h"][k] > 1.0:                           # sections are 0.5 m apart: at the very top of a wall the last one may miss it
            bare &= e < F["h"][k] - 0.5
        f = 1 - (1 - (hid | bare).mean()) * (1 - F["clip"][k])
        cutw[r] = 0 if gone else f
        cause[r] = np.argmax([hid.mean(), bare.mean(), F["clip"][k]])
    slab = _slabs(F, i, M, own, [b, *near])
    crossed_ = slab > 0.4                                 # less is a canopy that only starts beside or before the window
    cutw[crossed_], cause[crossed_] = np.maximum(cutw[crossed_], slab[crossed_]), 3
    raw["windows_crossed"], raw["windows_crossed_bus"] = int(crossed_.sum()), int((crossed_ & F["bus"][i] & (4 * F["w"][i] * F["h"][i] > 1) & (F["c"][i][:, 1] < ghigh + LOW)).sum())
    where["windows_crossed"] = spots(F["c"][i[crossed_]], slab[crossed_], F["n"][i[crossed_]])
    cw = cutw > 0.1                                       # a tenth of a 1.5 m window is 15 cm: 6 pixels at 25 m
    raw["windows_cut"], raw["windows_cut_pct"] = int(cw.sum()), 100 * float(cw.mean()) if len(i) else 0.0
    raw["windows_cut_kinds"] = {n: int((cw & (cause == k)).sum()) for k, n in enumerate(("a wall stands in the pane", "the pane runs past its wall", "the pattern ends inside an opening", "a ledge or canopy runs across the pane")) if (cw & (cause == k)).any()}
    raw["windows_struck"] = int((cw & (cause != 2)).sum())
    where["windows_cut"] = spots(F["c"][i[cw]], cutw[cw], F["n"][i[cw]])
    j = _jumps(F, i)
    raw["window_jumps"], raw["window_jump_pct"] = len(j), 100 * len(j) / max(len(i), 1)
    where["windows_jump"] = spots(F["c"][j], np.ones(len(j)), F["n"][j])
    m2, wall, pts, faces = _blank(p, pn, pa, pb, M.mat[pt], F, b, ghigh)
    raw["blank_m2"], raw["blank_pct"], raw["upper_wall_seen_m2"] = m2, 100 * m2 / max(wall, 1.0), wall
    where["windows_blank"] = spots(pts, np.ones(len(pts)), faces, apart=8)

    # 6 crumpled ---------------------------------------------------
    can = np.bincount(pt, pa * pv, len(M.T))              # m2 in sight, by triangle
    crumpled, spots_ = 0.0, []
    kinds = {"leaning wall": 0.0, "uneven roof": 0.0, "shards": 0.0}
    for r, poly, n in _planes(M.T, M.n, M.area, (own == b) & (can > 0) & ~detail[M.piece]):
        a = can[r].sum()
        lean = np.degrees(np.arcsin(min(1.0, abs(n[1]))))        # off vertical
        Q = M.T[r].reshape(-1, 3)
        kind = None
        if 1 < lean < 15 and np.ptp(Q[:, 1]) * np.tan(np.radians(lean)) > CANT:
            kind = "leaning wall"
        elif n[1] > 0 and 1 < 90 - lean < 10 and a < 30:         # a large flat slope is a shed roof
            s, up = basis(n)
            if np.ptp(Q[:, 1]) > CANT:
                kind = "uneven roof"
        if kind is None and poly.area > 1e-3:
            rect = poly.minimum_rotated_rectangle
            if rect.area > 1e-3:
                x, y = rect.exterior.coords.xy
                wide = min(np.hypot(x[1] - x[0], y[1] - y[0]), np.hypot(x[2] - x[1], y[2] - y[1])) - 0.04
                skew = 1 < lean < 89
                if wide < SHARD and (poly.area < 0.65 * rect.area or skew):
                    kind = "shards"
        if kind:
            crumpled += a
            kinds[kind] += float(a)
            spots_.append((Q.mean(0), a, n))
    raw["crumpled_m2"], raw["crumpled_pct"] = crumpled, 100 * crumpled / seen
    raw["crumpled_kinds"] = {k: round(v, 1) for k, v in kinds.items() if v > 0.05}
    where["crumpled"] = spots(*(np.array(v) for v in zip(*spots_))) if spots_ else []

    # 7 pavement ---------------------------------------------------
    raw["pavement_m2"], raw["pavement_low_m2"], raw["pavement_with_survey_m2"], where["pavement"] = 0.0, 0.0, 0.0, []
    if street is not None:
        E, e = rim_points(M.T[t[M.T[t][..., 1].min(1) < ghigh + 2.5]], 0.2)
        E = np.concatenate([E, p])
        g = np.asarray(gf.height(E[:, 0], E[:, 2]), float)
        E = E[(E[:, 1] > g + 0.3) & (E[:, 1] < g + 2.5)]          # over a kerb or a doorstep, under a bus door
        E = E[shapely.contains_xy(street, E[:, 0], E[:, 2])]
        cells = lambda q: 0.25 * len(np.unique(np.floor(q[:, [0, 2]] / 0.5).astype(int), axis=0))
        raw["pavement_with_survey_m2"] = cells(E)
        if len(E):
            Q = np.concatenate([points_on(S[k], 0.2)[0] for k in [b, *near]])
            g = np.asarray(gf.height(Q[:, 0], Q[:, 2]), float)
            Q = Q[(Q[:, 1] < g + 3) | (Q[:, 1] < sv[..., 1].min() + B.RAISED)]       # survey walls that come down, or are carried down a slope
            if len(Q):
                E = E[cKDTree(Q[:, [0, 2]]).query(E[:, [0, 2]])[0] > 0.35]
        raw["pavement_m2"] = cells(E)
        raw["pavement_low_m2"] = cells(E[E[:, 1] < np.asarray(gf.height(E[:, 0], E[:, 2]), float) + 2.0])      # nobody walks under this
        where["pavement"] = spots(E, np.ones(len(E)))

    # 9 shops ------------------------------------------------------
    hit = [(f, w) for f in row.get("fronts", []) for w in [shop_walls(M.T, f)] if w]
    raw["shops"], raw["shops_blocked"] = len(row.get("fronts", [])), len(hit)
    for k in ("floating", "across", "rough", "bare", "missing"):
        where[f"shops_{k}"] = row.get("shop_level", {}).get(k, [])
        raw[f"shops_{k}"] = len(where[f"shops_{k}"])
    where["shops_blocked"] = [{"bay": f[5], "at": np.round(f[0] + f[1] * (w[0][0] + w[0][1]) / 2 + f[2] * w[0][3], 2).tolist(), "out_m": round(max(q[3] - q[2] for q in w), 2)} for f, w in hit]
    return {**out, "missing": False, "raw": raw, "where": where, "notes": notes, "storeys": storeys}


def _top(y, a):
    """Height of the highest square metre of the surface given by points at y that stand for a m2 each."""
    if a.sum() < 1.01:
        return float("nan")
    o = np.argsort(-y)
    return float(y[o][np.searchsorted(np.cumsum(a[o]), 1.0)])


def _groups(of, wanted):
    order = np.argsort(of, kind="stable")
    for r in np.split(order, np.where(np.diff(of[order]))[0] + 1):
        if len(r) and wanted[of[r[0]]]:
            yield of[r[0]], r


def _wall_behind(body, p, M, t):
    """The wall a detail is fixed to: (outward, along) in plan, or None."""
    y = float(np.median(p[:, 1]))
    m = body.core(y) | body.core(y + 1) | body.core(y - 1)
    if not m.any():
        return None
    c = np.clip(np.floor((p[:, [0, 2]] - body.lo) / CELL).astype(int), 0, np.array(body.size) - 1)
    a, b = np.maximum(c.min(0) - 25, 0), c.max(0) + 26
    m = m[a[0]:b[0], a[1]:b[1]]
    if not m.any():
        return None
    idx = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
    c = c - a
    v = (c - np.stack([idx[0][c[:, 0], c[:, 1]], idx[1][c[:, 0], c[:, 1]]], 1)) * CELL
    L = np.linalg.norm(v, axis=1)
    if (L > 0.05).sum() < 1:
        return None
    v = v[L > 0.05] / L[L > 0.05][:, None]
    turn = np.round(np.degrees(np.arctan2(v[:, 1], v[:, 0])) / 10) % 36
    k = np.bincount(turn.astype(int), minlength=36).argmax()
    # The exact direction comes from the building's own walls.
    n = M.n[t][np.abs(M.n[t][:, 1]) < 0.1]
    w = M.area[t][np.abs(M.n[t][:, 1]) < 0.1]
    guess = np.array([np.cos(np.radians(10 * k)), np.sin(np.radians(10 * k))])
    d = n[:, [0, 2]] @ guess
    best = d > np.cos(np.radians(15))
    if best.any():
        u, i = np.unique(np.round(n[best][:, [0, 2]], 2), axis=0, return_inverse=True)
        guess = u[np.bincount(i.ravel(), w[best]).argmax()]
        guess = guess / np.linalg.norm(guess)
    return guess, np.array([-guess[1], guess[0]])


def _crossings(M, t, facing, lo, hi, seen, body):
    """Details of two different walls that run through each other: an edge of one comes 5 cm or more out of a face of the other that is in sight.
    Two cornices of one profile that overlap in the corner square do not: their outer faces are flush. Nor do two that meet in an inner
    corner, where one simply ends in the other: only what crosses beyond the ends of both walls counts. {piece: points}"""
    ids = sorted(facing)
    if len(ids) < 2:
        return {}
    boxes = shapely.box(lo[ids, 0], lo[ids, 2], hi[ids, 0], hi[ids, 2])
    i, j = shapely.STRtree(boxes).query(boxes, predicate="intersects")
    bad = {}
    for a, b in zip(i, j):
        a, b = ids[a], ids[b]
        if a == b or min(hi[a, 1], hi[b, 1]) <= max(lo[a, 1], lo[b, 1]) or abs(facing[a] @ facing[b]) > 0.87:      # less than 30 degrees apart: one wall
            continue
        A, F = M.T[t[M.piece[t] == a]], M.T[t[(M.piece[t] == b) & seen[t]]]
        if not len(F):
            continue
        p, q = A.reshape(-1, 3), np.roll(A, -1, axis=1).reshape(-1, 3)
        n = np.cross(F[:, 1] - F[:, 0], F[:, 2] - F[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None]
        d0, d1 = (np.einsum("ek,fk->ef", v, n) - (F[:, 0] * n).sum(1) for v in (p, q))
        e, f = np.where((d0 * d1 < 0) & (np.minimum(np.abs(d0), np.abs(d1)) > 0.05))
        if not len(e):
            continue
        x = p[e] + (d0[e, f] / (d0[e, f] - d1[e, f]))[:, None] * (q - p)[e]
        x = x[far(x, F[f]) < 1e-3]
        for w in (a, b):
            for back in np.arange(0.1, 1.65, 0.1):
                x = x[~body.has(x - back * np.array([facing[w][0], 0, facing[w][1]]))] if len(x) else x
        for c in (a, b) if len(x) else ():
            bad.setdefault(c, []).extend(x)
    return bad


def _slabs(F, i, M, own, near):
    """Share of each window's width that a ledge, canopy or floor slab runs across: a level face at least 0.3 m deep that starts within a metre
    of the glass, at a height well inside the pane. Hoods and sills lie at its edge, rails and parapets are thinner, a cooler is a small piece."""
    lo, hi = np.full((M.piece.max() + 1, 3), np.inf), np.full((M.piece.max() + 1, 3), -np.inf)
    np.minimum.at(lo, M.piece, M.T.min(1))
    np.maximum.at(hi, M.piece, M.T.max(1))
    large = (hi - lo)[:, [0, 2]].max(1) > 1.0
    T = M.T[np.isin(own, near) & ~M.window & (np.abs(M.n[:, 1]) > 0.7) & large[M.piece]]
    out = np.zeros(len(i))
    if not len(T):
        return out
    a0, a1 = T.min(1), T.max(1)
    BINS = 24
    for r, k in enumerate(i):
        c, n, w, h = F["c"][k], F["n"][k], F["w"][k], F["h"][k]
        s, _ = basis(n)
        reach = w + 1.5
        inside = h - max(0.1, 0.12 * 2 * h)
        q = T[((a0 < c + [reach, inside, reach]) & (a1 > c - [reach, inside, reach])).all(1)]
        if not len(q) or inside <= 0:
            continue
        d = (q - c) @ n
        hit = {}
        for off in (0.2, 0.5, 0.8, 1.1):
            e = d - off
            t = np.where((e.min(1) < 0) & (e.max(1) > 0))[0]
            cover = np.zeros(BINS, bool)
            for v, g in zip(q[t], e[t]):
                x = [v[a] + (v[b] - v[a]) * g[a] / (g[a] - g[b]) for a, b in ((0, 1), (1, 2), (2, 0)) if (g[a] < 0) != (g[b] < 0)]
                if len(x) == 2 and abs((x[0] + x[1])[1] / 2 - c[1]) < inside:
                    u = np.sort([(x[0] - c) @ s, (x[1] - c) @ s])
                    m = (np.arange(BINS) + 0.5) / BINS * 2 * w - w
                    cover |= (m >= u[0]) & (m <= u[1])
            hit[off] = cover
        out[r] = max((hit[a] & hit[b]).mean() for a, b in ((0.2, 0.5), (0.5, 0.8), (0.8, 1.1)))
    return out


def cast(T, o, d):
    """Distance along d from o to the first of the triangles T, and which one (inf, -1: none)."""
    if not len(T):
        return np.inf, -1
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-9
    a = np.where(ok, a, 1.0)
    s = o - T[:, 0]
    q = np.cross(s, e1)
    u, v, t = (s * h).sum(1) / a, (q @ d) / a, (e2 * q).sum(1) / a
    t = np.where(ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-6), t, np.inf)
    k = int(np.argmin(t))
    return (float(t[k]), k) if np.isfinite(t[k]) else (np.inf, -1)


def depth_map(T, o, right, n, u, y, near=6.0, back=-4.0, step=0.05):
    """How far the triangles T stand out along n, seen square on: one value per cell of step metres, rows from y[0] up, columns from u[0] on
    (-inf: nothing there). o: a point of the front, right: along it."""
    size = int(np.ceil((y[1] - y[0]) / step - 1e-6)), int(np.ceil((u[1] - u[0]) / step - 1e-6))
    D = np.full(size, -np.inf)
    P = np.stack([(T - o) @ right - u[0], T[..., 1] - o[1] - y[0], (T - o) @ n], -1)
    lo, hi = P.min(1), P.max(1)
    for a, b, c in P[(hi[:, 0] > 0) & (lo[:, 0] < u[1] - u[0]) & (hi[:, 1] > 0) & (lo[:, 1] < y[1] - y[0]) & (lo[:, 2] < near) & (hi[:, 2] > back)]:
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-7:
            continue
        i0, i1 = max(0, int(min(a[0], b[0], c[0]) / step - 0.5)), min(size[1], int(max(a[0], b[0], c[0]) / step + 0.5) + 1)
        j0, j1 = max(0, int(min(a[1], b[1], c[1]) / step - 0.5)), min(size[0], int(max(a[1], b[1], c[1]) / step + 0.5) + 1)
        if i1 <= i0 or j1 <= j0:
            continue
        X, Y = np.meshgrid((np.arange(i0, i1) + 0.5) * step - a[0], (np.arange(j0, j1) + 0.5) * step - a[1])
        p, q = (X * (c[1] - a[1]) - (c[0] - a[0]) * Y) / det, ((b[0] - a[0]) * Y - X * (b[1] - a[1])) / det
        z = a[2] + p * (b[2] - a[2]) + q * (c[2] - a[2])
        cell = D[j0:j1, i0:i1]
        np.maximum(cell, np.where((p >= -1e-6) & (q >= -1e-6) & (p + q <= 1 + 1e-6) & (z < near) & (z > back), z, -np.inf), out=cell)
    return D


def shop_fronts(block):
    """{building id: [(corner on the pavement, along, outward, from, to, bay id)]} of the frontage record, {} if the block has none."""
    d = B.ROOT / "assets/city/frontage"
    f, k = d / f"{block}_frontage.json", d / f"{block}_sockets.json"
    if not f.exists() or not k.exists():
        return {}
    so, out = {s["socket_id"]: s for s in json.loads(k.read_text())["sockets"]}, {}
    for b in json.loads(f.read_text())["bays"]:
        s = so.get(b["side"])
        if b["kind"] == "shop" and s:
            o = np.array(s["origin"], float)
            o[1] = b["ground"]
            out.setdefault(s["building"], []).append((o, np.array(s["axis"], float), np.array(s["normal"], float), b["from"], b["to"], b["id"]))
    return out


def frames(block):
    """The street sides of a block, each as one sees it from the street: [{id, building, o (left end at pavement height), right, n, w, marks}].
    shops: the frontage record's shops in the same frame, [(left, right, foot, id)]; gates: its stair and lobby doors.
    marks: what tools/source/city/marks/<block>.json says is on the front, [(kind, left, right, bottom, top)] in metres from o."""
    d, src = B.ROOT / "assets/city/frontage", B.ROOT / f"tools/source/city/marks/{block}.json"
    if not (d / f"{block}_sockets.json").exists() or not (src.exists() or (d / f"{block}_frontage.json").exists()):
        return []
    marks = json.loads(src.read_text())["sides"] if src.exists() else {}
    record = d / f"{block}_frontage.json"                                     # a block without finished shops has only the marks, with its hanging signs
    bays, out = json.loads(record.read_text())["bays"] if record.exists() else [], []
    for s in json.loads((d / f"{block}_sockets.json").read_text())["sockets"]:
        mine = [b for b in bays if b["side"] == s["socket_id"]]
        o, a, n = (np.array(s[k], float) for k in ("origin", "axis", "normal"))
        o[1] = np.median([b["ground"] for b in mine]) if mine else o[1]
        right, w = np.cross(-n, UP), s["width"]
        turned = a @ right < 0                                                # the side is measured from its other end
        side = marks.get(s["socket_id"], {"marks": [], "pavement": 0})
        blades = [(*((w - q["u"][1], w - q["u"][0]) if turned else q["u"]), *q["v"], *q["w"]) for b in mine for q in b.get("survey", []) if q["kind"] == "blade" and not q.get("owner")]      # a shop's own signs are build_frontage.py's
        blades += [tuple(q) for q in side.get("hanging", [])]
        shops, gates = ([(*((w - b["to"], w - b["from"]) if turned else (b["from"], b["to"])), b["ground"] - o[1], b["id"]) for b in mine if b["kind"] in kinds] for kinds in (("shop",), ("stair", "lobby")))
        out.append({"id": s["socket_id"], "shops": shops, "gates": gates, "building": s["building"], "o": o + a * w if turned else o, "right": right, "n": n, "w": w, "blades": sorted(blades),
                    "marks": [(m["kind"], max(m["box"][0], 0.0), min(m["box"][1], w), m["box"][2] - side["pavement"], m["box"][3] - side["pavement"]) for m in side["marks"]]})
    return out


def pavement(f, gf, u0, u1, out):
    """(lowest, highest) pavement along a front from u0 to u1, against the frame's own height; out: how far the front stands out."""
    u = np.linspace(u0, u1, max(3, int((u1 - u0) / 0.5) + 2))[:, None]
    P = np.concatenate([f["o"] + f["right"] * u + f["n"] * (out + k) for k in (0.1, 0.4)])
    g = np.asarray(gf.height(P[:, 0], P[:, 2]), float) - f["o"][1]
    g = g[np.isfinite(g)]
    return (float(g.min()), float(g.max())) if len(g) else (0.0, 0.0)


def placeholders(path, centre):
    """The "TODO: ..." panels of a build: [(kind, corners (6,3), normal)]."""
    kinds, out = {v[0]: k for k, v in B.MARKS.items()}, []
    b = Path(path).read_bytes()
    k = struct.unpack("<I", b[12:16])[0]
    js, blob = json.loads(b[20:20 + k]), b[28 + k:]
    for q in (q for m in js["meshes"] for q in m["primitives"] if "todo" in js["materials"][q["material"]]["name"].lower()):
        get = {}
        if "TEXCOORD_1" not in q["attributes"]:            # a model without the second texture layer has no panels
            continue
        for name, i, width in (("p", q["attributes"]["POSITION"], 3), ("u", q["attributes"]["TEXCOORD_1"], 2), ("i", q["indices"], 1)):
            a = js["accessors"][i]
            v = js["bufferViews"][a["bufferView"]]
            get[name] = np.frombuffer(blob, {5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]], a["count"] * width, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width)
        P, U = get["p"][get["i"].ravel()].astype(float) + centre, get["u"][get["i"].ravel()]
        for c, u in zip(P[:len(P) // 6 * 6].reshape(-1, 6, 3), U[:len(P) // 6 * 6].reshape(-1, 6, 2)):
            n = np.cross(c[1] - c[0], c[2] - c[0])
            out.append((kinds.get(int(u[0, 0] // B.STEP_ID), "?"), c, n / max(np.linalg.norm(n), 1e-9)))
    return out


def shop_faults(f, T, shops, boards, gf, hanging=()):
    """What is wrong with the shops of one street side: {fault: [shop]}.
    f: a frame; shops: [(left, right, foot, top, id)]; boards: the placeholders [(kind, left, right, bottom, top)]; hanging: triangles of hanging signs.
      floating  daylight under the shop front, more than 10 cm over the pavement at its lowest end (22 pixels at 5 m, 4 at 25 m)
      across    something hangs down in front of it (pillars that stand on the ground do not count), or a hanging sign sticks out
                of its glass or name board more than 0.3 m inside its ends (thin from the front, so the first test misses it)
      rough     the wall behind it steps in and out by more than 25 cm: geometry nobody needs, and a gap at the edge of a flat front
      bare      a name board's face is not covered by its placeholder, 0.35 m2 or more
      missing   a shop is marked there on the real front and there is none"""
    st, lo, out = 0.05, -1.0, {k: [] for k in ("floating", "across", "rough", "bare", "missing")}
    o, r, n, w = f["o"], f["right"], f["n"], f["w"]
    near = lambda X: X[np.linalg.norm(X.mean(1) - (o + r * w / 2), axis=1) < w / 2 + 25] if len(X) else X
    if shops or boards:
        T = near(T)
        D = depth_map(T, o, r, n, (lo, w + 1), (-1.5, 9), near=7)
        H = np.maximum(D, depth_map(near(hanging), o, r, n, (lo, w + 1), (-1.5, 9), near=7)) if len(hanging) else D
    row, col = lambda y: int(np.clip(round((y + 1.5) / st), 0, 210)), lambda u: int(np.clip(round((u - lo) / st), 0, D.shape[1]))
    stick = [((t - o) @ r).mean().tolist() for t in hanging]
    stick = [(u, t[:, 1].min() - o[1], ((t - o) @ n).min(), ((t - o) @ n).max()) for u, t in zip(stick, hanging)]
    for u0, u1, foot, top, name in shops:
        c = slice(col(u0 + 0.15), max(col(u1 - 0.15), col(u0 + 0.15) + 1))
        X, Y = D[row(foot + 0.3):row(top - 0.1), c], H[row(foot + 0.3):row(top - 0.1), c]
        if not np.isfinite(X).any():
            out["floating"].append(name)
            continue
        up = np.median(X[np.isfinite(X)])
        pier = (X > up + 0.45).mean(0) > 0.95                                  # from the ground up: a pier, or a pillar that stands free
        far = pier & ((X > up + 0.9).mean(0) > 0.95)
        X, Y, pier = X[:, ~far], Y[:, ~far], pier[~far]
        ok = np.isfinite(X)
        z = float(np.median(X[ok])) if ok.any() else 0.0
        if foot - pavement(f, gf, u0, u1, z)[0] > 0.1:
            out["floating"].append(name)
        most = max([top] + [y1 for k, a, b, _, y1 in boards if k == "shop name" and min(b, u1) - max(a, u0) > 0.5 * (u1 - u0)])
        signs = any(u0 + 0.3 < u < u1 - 0.3 and y < most - 0.1 and near_ < z + 1.5 and far_ > z + 0.3 for u, y, near_, far_ in stick)
        if signs or (Y > z + 0.45)[:, ~pier].sum() * st * st > 0.08:
            out["across"].append(name)
        still = ok & ((X < z + 0.45) | pier)
        if (~ok).mean() > 0.05 or still.any() and np.quantile(X[still], 0.95) - np.quantile(X[still], 0.05) > 0.25:
            out["rough"].append(name)
    cover = np.zeros(D.shape, bool) if shops or boards else None
    for _, u0, u1, y0, y1 in boards:
        cover[row(y0):row(y1), col(u0):col(u1)] = True
    for kind, u0, u1, y0, y1 in boards:
        if kind != "shop name":
            continue
        X = D[row(y0):row(y1), col(u0):col(u1)]
        if not np.isfinite(X).any():
            continue
        z = float(np.median(X[np.isfinite(X)]))
        a, b, c, d = row(y0 - 0.9), row(y1 + 0.9), col(max(u0 - 1.6, 0)), col(min(u1 + 1.6, w))
        lab, _ = ndimage.label(np.abs(np.where(np.isfinite(D), D, -99) - z)[a:b, c:d] < 0.05)
        i = lab[row((y0 + y1) / 2) - a, col((u0 + u1) / 2) - c]
        if i and not (lab[0] == i).any() and not (lab[-1] == i).any() and ((lab == i) & ~cover[a:b, c:d]).sum() * st * st > 0.35:
            out["bare"].append(f"{f['id']} {u0:.1f}")
    for kind, u0, u1, *_ in f["marks"]:
        if kind == "shopfronts" and sum(max(0.0, min(u1, b) - max(u0, a)) for a, b, *_ in shops) < 0.5 * (u1 - u0):
            out["missing"].append(f"{f['id']} {u0:.1f}")
    return out


def shop_level(block, path, centre, T, gf):
    """{building: {fault: [shops]}} for the shops a player sees: the placeholders of this build, or, where it has none, the game's own shops."""
    marks, sides, out = placeholders(path, centre), frames(block), {}
    mine = {f["id"]: [] for f in sides}
    for kind, c, n in marks:
        near = []
        for f in sides:
            if n @ f["n"] > 0.95:
                q = np.c_[(c - f["o"]) @ f["right"], c[:, 1] - f["o"][1], (c - f["o"]) @ f["n"]]
                if 0 < q[:, 0].mean() < f["w"] and -4.5 < q[0, 2] < 7.5:
                    near.append((abs(q[0, 2]), f["id"], (kind, q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max())))
        if near:
            mine[min(near)[1]].append(min(near)[2])
    for f in sides:
        hang = [c for k, c, n in marks if k == "signs" and abs(n @ f["n"]) < 0.5]
        if marks:
            shops = [(u0, u1, y0, y1, f"{f['id']} {u0:.1f}") for k, u0, u1, y0, y1 in mine[f["id"]] if k in ("shopfronts", "doors") and y0 < 1]
        else:
            shops = [(u0, u1, foot - SHOP_FOOT, foot + 2.4, i) for u0, u1, foot, i in f["shops"]]
        got = shop_faults(f, T, shops, mine[f["id"]], gf, np.concatenate(hang).reshape(-1, 3, 3) if hang else np.zeros((0, 3, 3)))
        have = out.setdefault(f["building"], {k: [] for k in got})
        for k, v in got.items():
            have[k] += v
    return out


def shop_walls(T, front, reach=6.0, up=1.5):
    """Walls that stand out beside or before one shop front and hang on to its wall: [(from, to, how far out the shop's wall is, how far out they come)]."""
    o, a, n, u0, u1 = front[:5]
    o = o + [0, up, 0]
    mid = o + a * (u0 + u1) / 2
    T = T[(T[..., 1].min(1) < mid[1] + 0.1) & (T[..., 1].max(1) > mid[1] - 0.1)]
    T = T[(np.linalg.norm((T.max(1) + T.min(1)) / 2 - mid, axis=1) - np.linalg.norm(np.ptp(T, axis=1), axis=1) / 2) < reach + u1 - u0 + 2]
    us = np.arange(u0 - FIN_NEAR - FIN_WIDE, u1 + FIN_NEAR + FIN_WIDE + 0.01, 0.05)
    d = np.array([reach - cast(T, o + a * u + n * reach, -n)[0] for u in us])
    inside = (us > u0 + 0.2) & (us < u1 - 0.2)
    if not np.isfinite(d[inside]).any():
        return []
    d0 = float(np.median(d[inside][np.isfinite(d[inside])]))
    out, on = [], np.r_[False, d > d0 + FIN, False]
    for i, j in zip(np.where(on[1:] & ~on[:-1])[0], np.where(~on[1:] & on[:-1])[0]):
        p, q, far = us[i] - 0.025, us[j - 1] + 0.025, float(d[i:j].max())
        if q - p > FIN_WIDE or i == 0 or j == len(us) or q < u0 - FIN_NEAR or p > u1 + FIN_NEAR:
            continue
        # A column of an arcade stands alone; this one is a wall if it also blocks the way close to the shop.
        if all(cast(T, o + a * (p - 0.05) + n * (d0 + f * (far - d0)), a)[0] < q - p + 0.1 or cast(T, o + a * (q + 0.05) + n * (d0 + f * (far - d0)), -a)[0] < q - p + 0.1 for f in (0.2, 0.5, 0.8)):
            out.append((p, q, d0, far))
    return out


def _jumps(F, i):
    """Windows whose neighbour on the same flat wall sits higher or lower, head and sill both."""
    out = []
    if len(i) < 2:
        return np.zeros(0, int)
    turn = np.round(np.degrees(np.arctan2(F["n"][i][:, 2], F["n"][i][:, 0])) / 3).astype(int)
    for a in np.unique(turn):
        k = i[turn == a]
        n = F["n"][k[0]]
        s, _ = basis(n)
        d, x, y = F["c"][k] @ n, F["c"][k] @ s, F["c"][k][:, 1]
        w, h = F["w"][k], F["h"][k]
        for r in range(len(k)):
            gap = (x - w) - (x[r] + w[r])
            lap = np.minimum(y + h, y[r] + h[r]) - np.maximum(y - h, y[r] - h[r])
            # Within 4 m and at the same storey: the overlap is a third of the lower one. A stair window half a storey off is no jump.
            ok = np.where((np.abs(d - d[r]) < 0.15) & (gap > -0.05) & (gap < 4) & (lap > np.minimum(h, h[r]) * 2 / 3))[0]
            if not len(ok):
                continue
            q = ok[np.argmin(gap[ok] + 0.5 * np.abs(y[ok] - y[r]))]
            head, sill = (y[q] + h[q]) - (y[r] + h[r]), (y[q] - h[q]) - (y[r] - h[r])
            if min(abs(head), abs(sill)) > JUMP and head * sill > 0:
                out.append(k[r])
    return np.array(out, int)


def _blank(p, pn, pa, pb, mat, F, b, ground):
    """Storeys without a window, seen from the street, in a stretch of wall that has windows above or below: (m2, m2 of upper wall, points, faces).
    A stretch blank from bottom to top is a party wall, a stair or a lift shaft and no fault."""
    CW = 0.5
    k = pb & (np.abs(pn[:, 1]) < 0.2) & (p[:, 1] > ground + 5)         # above the shops
    wall = float(pa[k].sum())
    bad, pts, faces = 0.0, [], []
    if not k.any() or not len(F["b"]):
        return bad, wall, np.zeros((0, 3)), np.zeros((0, 3))
    p, pn, pa, mat = p[k], pn[k], pa[k], mat[k]
    left = np.ones(len(p), bool)
    mine = np.where(F["b"] == b)[0]
    while left.any() and pa[left].sum() > 10:
        u, r = np.unique(np.round(pn[left][:, [0, 2]], 1), axis=0, return_inverse=True)
        n = u[np.bincount(r.ravel(), pa[left]).argmax()]
        n = np.array([n[0], 0, n[1]]) / np.linalg.norm(n)
        side = left & (pn @ n > 0.98)
        if not side.any():
            break
        left &= ~side
        s, _ = basis(n)
        d = p[side] @ n
        cuts = np.sort(d)
        cuts = cuts[1:][np.diff(cuts) > B.SIDE_LINE]                   # walls within 3 m of depth are one side
        g = np.searchsorted(cuts, d, side="right")
        w = mine[F["n"][mine] @ n > 0.98]
        gw = np.searchsorted(cuts, F["c"][w] @ n + 0.3, side="right")
        for a in np.unique(g):
            Q, v, kind, m2 = p[side][g == a], w[gw == a], mat[side][g == a], pa[side][g == a]
            if not len(v):
                continue
            x, y = Q @ s, Q[:, 1]
            lo = np.array([x.min(), y.min()]) - 1
            size = np.ceil((np.array([x.max(), y.max()]) + 1 - lo) / CW).astype(int) + 1
            W_ = np.zeros(size, bool)
            c = np.floor((np.c_[x, y] - lo) / CW).astype(int)
            W_[c[:, 0], c[:, 1]] = True
            W_ = ndimage.binary_closing(W_, np.ones((3, 3)))
            G = np.zeros(size, bool)
            wx = F["c"][v] @ s
            for x_, y_, a_, h_ in zip(wx, F["c"][v][:, 1], F["w"][v], F["h"][v]):
                i0, i1 = np.floor((np.array([x_ - a_, x_ + a_]) - lo[0]) / CW).astype(int)
                j0, j1 = np.floor((np.array([y_ - h_, y_ + h_]) - lo[1]) / CW).astype(int)
                G[max(i0, 0):max(i1 + 1, 0), max(j0, 0):max(j1 + 1, 0)] = True
            if not G.any():
                continue
            # A field of another material at least 1 m high and 1.5 m wide (louvres of a plant floor, a panel, a shutter) is not blank wall either.
            other = np.zeros(size, bool)
            k = kind != np.bincount(kind, m2).argmax()
            other[c[k, 0], c[k, 1]] = True
            G |= ndimage.binary_opening(other, np.ones((3, 2)))
            R, up = int(2.5 / CW), 3                                   # wall within 2.5 m beside and 1.5 m over or under a window is ordinary
            wide = ndimage.binary_dilation(G, np.ones((2 * R + 1, 1)))
            taken = ndimage.binary_dilation(wide, np.ones((1, 2 * up + 1)))
            rest = W_ & ~taken & wide.any(1)[:, None]
            # The parapet over the top row and the wall under the lowest one are no storeys unless a whole storey is missing there.
            lab, m = ndimage.label(rest)
            for q in range(1, m + 1):
                e = np.argwhere(lab == q)
                i0, j0 = e.min(0)
                i1, j1 = e.max(0)
                over = not wide[i0:i1 + 1, j1 + 1:].any()
                under = not wide[i0:i1 + 1, :j0].any()
                need = 3.0 if over or under else 1.0                   # m left over: with the 1.5 m a storey takes, a missing one
                if (i1 - i0 + 1) * CW < 3 or (j1 - j0 + 1) * CW < need:
                    continue
                m2 = len(e) * CW ** 2 * (1 + (1 if over or under else 2) * up / (j1 - j0 + 1))      # with the strip next to the windows it is a whole storey
                bad += m2
                X = Q[lab[c[:, 0], c[:, 1]] == q]
                pts.append(X)
                faces.append(np.repeat(n[None], len(X), 0))
    return bad, wall, np.concatenate(pts) if pts else np.zeros((0, 3)), np.concatenate(faces) if faces else np.zeros((0, 3))

# ------------------------------------------------------------------ 10 support: what stands under it in the game

DROP = 4.0           # m of air under a building before it counts: a covered pavement is 3 to 4 m high
CARRIED = 0.6        # share of a building's section that may have air below; more and it does not stand, however well it matches the survey
LEAST = 60.0         # m2 of underside with air below it; smaller is a balcony or a canopy


LEFT_OUT = set()                                            # blocks the self-test takes away


def in_game(block):
    """The building files the game shows for a block: the detailed one if there is one, else the shell."""
    if block in LEFT_OUT:
        return None
    near = B.ROOT / f"assets/city/near/{block}.glb"
    shell = B.OUT / f"{block}.glb"
    return near if near.exists() else shell if shell.exists() else None


def _section(T, y):
    """m2 inside the walls at height y (their outward sides are known, so no outline has to be put together)."""
    e, n = cut(T, y)
    if not len(e):
        return 0.0
    mid = e.mean(1) - e.mean((0, 1))
    return abs(float(0.5 * (mid * n).sum(1) @ np.linalg.norm(e[:, 1] - e[:, 0], axis=1)))


def _inside(walls, y, P):
    """Which points lie inside any building at height y: walls crossed on the way east, outward ones less inward ones."""
    e, n = cut(walls, y)
    turn = np.zeros(len(P))
    order = np.argsort(P[:, 1])
    z = P[order, 1]
    a, b = np.searchsorted(z, e[..., 1].min(1), "right"), np.searchsorted(z, e[..., 1].max(1), "right")
    for s, (i, j) in enumerate(zip(a, b)):
        if i < j:
            (x0, z0), (x1, z1) = e[s]
            q = order[i:j]
            x = x0 + (P[q, 1] - z0) * (x1 - x0) / (z1 - z0)
            turn[q] += (x > P[q, 0]) * np.sign(n[s, 0])
    return turn > 0.5


def on_nothing(block, M=None, own=None, gf=None):
    """[(building, m2 of its section, share of it that nothing carries, m of air, height above the ground, whether the whole building begins there)].
    The last one is a building that floats. Without it something is only raised: a tower on columns or a core, a deck, a roof frame.

    Compared with everything the game holds in this block and the eight round it, not with the survey: a tower whose podium is a separate
    model matches the survey perfectly and still hangs in the air when that podium is not in the game (Shun Tak Centre, 2026-12-28)."""
    man = B.placements.manifest(block)
    rows = [{"id": r["id"], "fp": shape(r["footprint_geometry"]).buffer(0)} for r in man["buildings"]]
    if M is None:
        M = read(in_game(block), man["center"])
    if own is None:
        own = owners(M, rows, [B.load(r)[0] for r in man["buildings"]])
    gf = gf or GroundFacts()
    under = np.where(M.n[:, 1] < -0.7)[0]
    P, of, share = points_on(M.T[under], 1.0) if len(under) else (np.zeros((0, 3)), np.zeros(0, int), np.zeros(0))
    own_p = own[under][of]
    begins = np.zeros(len(P), bool)
    # A survey model can be open at the bottom, with no underside to look at: take the plan where the building begins.
    for w in np.unique(own):
        T = M.T[own == w]
        lo, hi = T.min((0, 1)), T.max((0, 1))
        y0 = next((y for y in np.arange(lo[1], hi[1], 1.0) if _section(T, y + 0.5) > LEAST), None)
        g = gf.height([(lo[0] + hi[0]) / 2], [(lo[2] + hi[2]) / 2])[0]
        if y0 is None or (np.isfinite(g) and y0 < g + DROP):
            continue
        x, z = np.meshgrid(np.arange(lo[0] + 0.5, hi[0]), np.arange(lo[2] + 0.5, hi[2]))
        q = np.c_[x.ravel(), np.full(x.size, y0), z.ravel()]
        q = q[_inside(T, y0 + 0.5, q[:, [0, 2]])]
        P, share, own_p, begins = np.r_[P, q], np.r_[share, np.ones(len(q))], np.r_[own_p, np.full(len(q), w)], np.r_[begins, np.ones(len(q), bool)]
    if not len(P):
        return []
    land = np.asarray(gf.height(P[:, 0], P[:, 2]), float)
    air = P[:, 1] - np.where(np.isfinite(land), land, P[:, 1])
    high = air > DROP
    P, share, own_p, air, begins = P[high], share[high], own_p[high], air[high], begins[high]
    if not len(P):
        return []
    # Tops of everything in the game round here, in cells of 1 m.
    _, i, j = block.split("_")
    tops, walls = [], []
    lo, hi = P[:, [0, 2]].min(0) - 2, P[:, [0, 2]].max(0) + 2
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            name = f"block_{int(i) + a}_{int(j) + b}"
            f = in_game(name)
            if f is None:
                continue
            Q = M if name == block else read(f, B.placements.manifest(name)["center"])
            box = Q.T[:, :, [0, 2]]
            k = (np.abs(Q.n[:, 1]) > 0.3) & (box.max(1) > lo).all(1) & (box.min(1) < hi).all(1)
            if k.any():
                tops.append(points_on(Q.T[k], 0.7)[0])
            k = (np.abs(Q.n[:, 1]) < 0.7) & (box[..., 1].max(1) > lo[1]) & (box[..., 1].min(1) < hi[1]) & (box[..., 0].max(1) > lo[0])
            walls.append(Q.T[k])
    tops, walls = np.concatenate(tops), np.concatenate(walls)
    tops = tops[((tops[:, [0, 2]] > lo) & (tops[:, [0, 2]] < hi)).all(1)]
    wide = int(hi[1] - lo[1]) + 2
    cell = lambda X: (np.floor(X[:, 0] - lo[0]).astype(int) * wide + np.floor(X[:, 2] - lo[1]).astype(int))
    c = cell(tops)
    order = np.lexsort((tops[:, 1], c))
    key = c[order] * 1e4 + tops[order, 1]
    at = np.searchsorted(key, cell(P) * 1e4 + P[:, 1] - 0.3) - 1                      # the highest thing under this point
    hit = (at >= 0) & (c[order][at.clip(0)] == cell(P))
    gap = np.where(hit, np.minimum(P[:, 1] - tops[order, 1][at.clip(0)], air), air)
    out = []
    for w in np.unique(own_p):
        k = own_p == w
        level = np.round(P[k, 1])
        for y in np.unique(level):
            q = np.abs(P[k, 1] - y) <= 0.75
            loose_ = float(share[k][q & (gap[k] > DROP)].sum())
            if loose_ < LEAST:
                continue
            area = _section(M.T[own == w], y + 1.3)
            if area <= LEAST or loose_ <= CARRIED * area:
                continue
            g = np.where(q & (gap[k] > DROP))[0]
            free = np.zeros(len(g), bool)
            for d in (0.6, 2.0, DROP - 0.5):                                          # open somewhere in the 4 m below: nobody's walls go on there
                free |= ~_inside(walls, y - d, P[k][g][:, [0, 2]])
            part = min(1.0, float(share[k][g][free].sum()) / area)
            if part > CARRIED:
                g = g[free]
                out.append((rows[w]["id"], round(area), round(part, 2), round(float(np.median(gap[k][g])), 1), round(float(np.median(air[k][g])), 1), bool(part > 0.9 and begins[k][g].any())))
    best = {}
    for r in out:
        if r[0] not in best or r[1] > best[r[0]][1]:
            best[r[0]] = r
    return list(best.values())


def _support(block):
    return block, on_nothing(block)


def whole_city(jobs):
    """Every block of the game: buildings that stand on nothing. Under a minute."""
    names = sorted(set(re.findall(r"assets/city/blocks/(block_-?\d+_-?\d+)\.glb", (B.ROOT / "scenes/city/district_blocks.tscn").read_text())))
    with multiprocessing.Pool(jobs) as pool:
        return names, {b: r for b, r in pool.imap_unordered(_support, names) if r}




# ------------------------------------------------------------------ the score

def verdict(r):
    """Penalties, integrity, broken and why."""
    if r["missing"]:
        return {**r, "penalties": {}, "integrity": 0.0, "broken": True, "reasons": ["the building is missing"]}
    m = r["raw"]
    x = {"holes": m["hole_m2"], "floating": m["floating_m2"], "hanging": m["hanging_m"], "sunk": m["sunk_m"], "poking": m["poking_m2"], "flicker": m["flicker_pct"],
         "windows_cut": m["windows_cut_pct"], "windows_blank": m["blank_pct"], "windows_jump": m["window_jump_pct"], "crumpled": m["crumpled_pct"],
         "pavement": m["pavement_m2"], "shops": m["shops_blocked"], "shops_wrong": m["shops_floating"] + m["shops_across"] + m["shops_missing"], "shops_untidy": m["shops_rough"] + m["shops_bare"], "shape": m["shape_difference_pct"], "height": abs(m["top_difference_m"])}
    pen = {k: round(p * float(np.clip((x[k] - a) / (b - a), 0, 1)), 1) for k, (p, a, b) in PENALTY.items()}
    why = []
    if m["hole_m2"] > 1:
        why.append(f"{m['hole_m2']:.1f} m2 of the inside is in sight")
    if m["floating_m2"] > max(6.0, 0.02 * m["visible_m2"]):                 # a whole awning or balcony; on a large tower 2 % of what is seen
        why.append(f"{m['floating_m2']:.1f} m2 hang in the air")
    if m.get("on_nothing_m2"):                                              # owner, 2026-12-28
        why.append(f"the whole building hangs {m['on_nothing_gap_m']:.0f} m in the air: what carries it is not in the game")
    if m["hanging_m"] > 8:
        why.append(f"{m['hanging_m']:.0f} m of wall end above the ground")
    if m["sunk_m"] > 2:
        why.append(f"sunk {m['sunk_m']:.1f} m into the ground")
    if m["flicker_pct"] > 10:
        why.append(f"{m['flicker_pct']:.0f} % of the surface flickers")
    # An opening that only ends early costs points but breaks nothing: in the pictures it reads as a narrower window.
    if m["windows_struck"] > 3 and m["windows_struck"] > 0.25 * m["windows"]:
        why.append(f"{m['windows_struck']} of {m['windows']} windows have a wall through them or hang past their wall")
    # One is enough: a canopy through the middle of a window is the first thing one sees (owner, 2026-12-27).
    if m["windows_crossed_bus"]:
        why.append(f"a ledge or canopy runs across {m['windows_crossed_bus']} windows low enough to see from the bus")
    if m["shops_blocked"]:                                                  # owner, 2026-12-27
        why.append(f"walls stand out in front of {m['shops_blocked']} of {m['shops']} shop fronts")
    for k, text in (("floating", "do not reach the ground"), ("across", "have something hanging in front of them"), ("missing", "of the real street are missing")):
        if m[f"shops_{k}"]:                                                 # owner, 2026-12-27
            why.append(f"{m[f'shops_{k}']} shop fronts {text}")
    if m["blank_pct"] > 40:
        why.append(f"{m['blank_pct']:.0f} % of the upper wall has lost its windows")
    if m["pavement_low_m2"] > 6:                                            # an awning at 2.3 m is a fault, not a wreck
        why.append(f"{m['pavement_low_m2']:.1f} m2 of pavement blocked")
    if m["shape_difference_pct"] > 60:
        why.append(f"section {m['shape_difference_pct']:.0f} % off the survey")
    s = max(0.0, 100 - sum(pen.values()))
    raw = {k: round(float(v), 2) if isinstance(v, (float, np.floating)) else v for k, v in m.items()}
    return {**r, "raw": raw, "penalties": pen, "integrity": round(min(s, BROKEN_CAP) if why else s, 1), "broken": bool(why), "reasons": why}


_W = {}


def _pool(fn, items, jobs):
    if jobs <= 1:
        return [fn(i) for i in items]
    with multiprocessing.get_context("fork").Pool(jobs) as p:       # fork: the workers read the mesh, nothing is copied
        return p.map(fn, items, chunksize=1)


def evaluate(M, rows, S, beside, gf, street, holes, jobs=6):
    """rows: [{id, fp (footprint polygon)}], S: survey triangles of each, beside: [(footprint, survey triangles)] of the next blocks."""
    for r in rows:
        ring = np.array(shapely.segmentize(r["fp"].buffer(0.5).convex_hull.exterior, 3).coords)
        g = np.asarray(gf.height(ring[:, 0], ring[:, 1]), float)
        g = g[np.isfinite(g)]
        r["ground"] = (float(g.min()), float(g.max())) if len(g) else (float(S[rows.index(r)][..., 1].min()),) * 2
    shift = block_shift(M, S)
    own = owners(M, rows, S, shift)
    X = np.concatenate([s for _, s in beside]) if beside else np.zeros((0, 3, 3))
    F = windows(M, own)
    pair, m2, at, gap = layers(M)
    P, P_t, P_a = points_on(M.T)
    # Also ask about the middle and the corners of each window, and each overlap.
    fw = np.zeros((0, 3))
    if len(F["b"]):
        su = np.array([basis(n) for n in F["n"]])
        fw = np.concatenate([F["c"] + a * F["w"][:, None] * su[:, 0] + b * F["h"][:, None] * su[:, 1] for a, b in ((0, 0), (-.7, -.7), (.7, -.7), (-.7, .7), (.7, .7))])
    Q = np.concatenate([P, fw, at + 0.002 * M.n[pair[:, 0]] if len(pair) else at])
    N = np.concatenate([M.n[P_t], np.tile(F["n"], (5, 1)) if len(fw) else fw, M.n[pair[:, 0]] if len(pair) else at])
    h = np.asarray(gf.height(Q[:, 0], Q[:, 2]), float)
    h = np.where(np.isfinite(h), h, min(s[..., 1].min() for s in S))
    _W["see"] = np.concatenate([M.T, X]), Q, N, h, gf, len(M.T)
    vis, bus = np.zeros(len(Q), bool), np.zeros(len(Q), bool)
    for a, b in _pool(_see, range(len(SIDES + ABOVE)), jobs):
        vis |= np.unpackbits(a, count=len(Q)).astype(bool)
        bus |= np.unpackbits(b, count=len(Q)).astype(bool)
    n = len(P)
    F["vis"], F["bus"] = (v[n:n + len(fw)].reshape(5, -1).any(0) if len(fw) else np.zeros(0, bool) for v in (vis, bus))
    cluster, free = loose(M, own, rows, S, X, gf)
    _W["ctx"] = dict(M=M, rows=rows, S=S, own=own, gf=gf, street=street, P=P, P_t=P_t, P_a=P_a, vis=vis[:n], bus=bus[:n], windows=F, beside=beside,
                     cluster=cluster, loose=free, shift=shift, holes=holes, layers={"pair": pair, "m2": m2, "at": at, "gap": gap, "vis": vis[n + len(fw):]})
    order = np.argsort(-np.bincount(own, minlength=len(rows)))
    got = dict(zip(order.tolist(), _pool(judge, order.tolist(), jobs)))
    _W.clear()
    return [verdict(got[k]) for k in range(len(rows))], shift


def ground(block, man):
    """The ground facts, or an error: without them hanging walls, blocked pavement and what is seen from the street would all read as faultless."""
    gf = GroundFacts()
    _, i, j = block.split("_")
    if gf.tile(int(i), int(j)) is None:
        raise SystemExit(f"integrity.py: no ground facts for {block} in {gf.cache_dir}. Build or copy tools/cache/ground_facts first; without it the score would be wrong.")
    blind = []
    for r in man["buildings"]:
        ring = np.array(shape(r["footprint_geometry"]).buffer(1).convex_hull.exterior.coords)
        if not np.isfinite(np.asarray(gf.height(ring[:, 0], ring[:, 1]), float)).any():
            blind.append(r["id"])
    if blind:
        raise SystemExit(f"integrity.py: no ground height anywhere round {', '.join(blind)}: a neighbouring tile of {block} is missing in {gf.cache_dir}.")
    return gf


def score(block, glb_path=None, jobs=6):
    t0 = time.time()
    path = Path(glb_path) if glb_path else B.OUT / f"{block}.glb"
    man = B.placements.manifest(block)
    M = read(path, man["center"])
    gf = ground(block, man)
    rows = [{"id": r["id"], "fp": shape(r["footprint_geometry"]).buffer(0)} for r in man["buildings"]]
    fronts, level = shop_fronts(block), shop_level(block, path, man["center"], M.T, gf)
    for r in rows:
        r["fronts"] = fronts.get(r["id"], [])
        r["shop_level"] = level.get(r["id"], {})
    S = [B.load(r)[0] for r in man["buildings"]]
    all_ = shapely.union_all([r["fp"] for r in rows])
    _, i, j = block.split("_")
    beside = []
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            f = B.BLOCKS / f"block_{int(i) + a}_{int(j) + b}.json"
            if (a or b) and f.exists():
                for r in B.placements.manifest(f.stem)["buildings"]:
                    fp = shape(r["footprint_geometry"]).buffer(0)
                    if fp.distance(all_) < 25:            # across the street they hide what lies behind
                        beside.append((fp, B.load(r)[0]))
    street = B.ground_floors._street(all_.buffer(4), STREET)
    street = shapely.set_precision(street.buffer(-B.ground_floors.TOLERANCE), 0.001)
    shapely.prepare(street)
    out, shift = evaluate(M, rows, S, beside, gf, street, watertight.holes(block, M.T, gf), jobs)
    air = {i: (m2, gap) for i, m2, _, gap, _, floats in on_nothing(block, M, gf=gf) if floats}
    out = [r if r["missing"] or r["id"] not in air else verdict({**r, "raw": {**r["raw"], "on_nothing_m2": air[r["id"]][0], "on_nothing_gap_m": air[r["id"]][1]}}) for r in out]
    other = not_buildings()
    left_out, out = [r["id"] for r in out if r["id"] in other], [r for r in out if r["id"] not in other]
    w = np.array([r["raw"].get("visible_m2", r["footprint_m2"]) for r in out])
    v = np.array([r["integrity"] for r in out])
    add = lambda k: round(float(sum(r["raw"].get(k, 0) for r in out)), 1)
    total = {"buildings": len(out), "broken": int(sum(r["broken"] for r in out)), "shift_m": np.round(shift, 2).tolist(), "integrity_mean": round(float(v.mean()), 1), "integrity_median": round(float(np.median(v)), 1),
             "integrity_by_visible_area": round(float((v * w).sum() / w.sum()), 1),
             **{k: add(k) for k in ("hole_m2", "floating_m2", "floating_pieces", "hanging_m", "poking_m2", "poking_pieces", "flicker_m2", "close_layers_m2", "windows", "windows_cut",
                                    "window_jumps", "blank_m2", "crumpled_m2", "pavement_m2", "visible_m2", "windows_crossed", "shops", "shops_blocked", "shops_floating", "shops_across", "shops_rough", "shops_bare", "shops_missing")}, "not_buildings": left_out,
             "penalties_mean": {k: round(float(np.mean([r["penalties"].get(k, 0) for r in out])), 1) for k in PENALTY}}
    return {"block": block, "glb": str(path), "seconds": round(time.time() - t0, 1), "totals": total, "buildings": out}


@functools.lru_cache(None)
def not_buildings():
    """{id: what it is} of the models in the building set that are no buildings: pergolas and the like."""
    f = B.ROOT / "tools/source/city/not_buildings.json"
    return json.loads(f.read_text())["models"] if f.exists() else {}


HEAD = [("holes", "hole_m2"), ("float", "floating_m2"), ("hang", "hanging_m"), ("sunk", "sunk_m"), ("poke", "poking_m2"), ("flick%", "flicker_pct"), ("wcut%", "windows_cut_pct"), ("blank%", "blank_pct"),
        ("jump%", "window_jump_pct"), ("crump%", "crumpled_pct"), ("pave", "pavement_m2"), ("shops", "shops_blocked"), ("shape%", "shape_difference_pct"), ("top m", "top_difference_m"), ("shift", "shift_m")]


def table(res):
    print(f"{res['block']}  {res['glb']}  ({res['seconds']} s)")
    print(f"{'building':20}{'score':>6} {'':7}" + "".join(f"{h:>8}" for h, _ in HEAD))
    for r in sorted(res["buildings"], key=lambda r: r["integrity"]):
        print(f"{r['id']:20}{r['integrity']:6.1f} {'BROKEN' if r['broken'] else '':7}" + "".join(f"{r['raw'].get(k, 0):8.1f}" for _, k in HEAD))
    print(f"{'mean points lost':34}" + "".join(f"{res['totals']['penalties_mean'].get(k, 0):8.1f}" for k in
          ("holes", "floating", "hanging", "sunk", "poking", "flicker", "windows_cut", "windows_blank", "windows_jump", "crumpled", "pavement", "shape", "height")))
    for r in res["buildings"]:
        for w in r["reasons"]:
            print(f"  BROKEN {r['id']}: {w}")
    for r in res["buildings"]:
        for w in r["notes"]:
            print(f"  note   {r['id']}: {w}")
    print(json.dumps(res["totals"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block", nargs="?")
    ap.add_argument("--dir")
    ap.add_argument("--json")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--storeys", metavar="ID", help="also print this building's section against the survey, metre by metre")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--support", action="store_true", help="the whole game: buildings that stand on nothing")
    a = ap.parse_args()
    if a.selftest:
        return selftest(min(a.jobs, 6))
    if a.support:
        names, bad = whole_city(a.jobs)
        rows = [(b, *r) for b in sorted(bad) for r in bad[b]]
        for floats, word in ((True, "FLOATS"), (False, "raised")):
            for b, i, m2, part, gap, high, f in rows:
                if f == floats:
                    print(f"{word} {b} {i}: {part:.0%} of {m2} m2 has nothing below it: {gap} m of air, {high} m above the ground")
        n = sum(r[-1] for r in rows)
        print(f"SUPPORT: {len(names)} blocks, {n} buildings float, {len(rows) - n} are raised on columns or a podium")
        return 1 if n else 0
    if not a.block:
        ap.error("name a block")
    res = score(a.block, Path(a.dir) / f"{a.block}.glb" if a.dir else None, min(a.jobs, 6))
    table(res)
    for r in res["buildings"]:
        if r["id"] == a.storeys:
            for s in r["storeys"][::-1]:
                print(f"  {s['y0']:7.1f}-{s['y1']:<7.1f} iou {s['iou']}  missing {s.get('missing_m2', '-')}  extra {s.get('extra_m2', '-')}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    return 0


# ------------------------------------------------------------------ self-test

class _Flat:
    """Level ground at 0 with a footway round the buildings and carriageway further out."""
    cache_dir = None

    def __init__(self, solid):
        self.solid = solid
        self.near = solid.buffer(3)

    def height(self, x, z):
        return np.zeros(np.shape(np.atleast_1d(x)))

    def cls(self, x, z):
        return np.where(shapely.contains_xy(self.near, np.atleast_1d(x), np.atleast_1d(z)), 2, 1).astype(np.uint8)


class _Toy:
    """A mesh put together from quads."""

    def __init__(self):
        self.q, self.uv = {}, {}

    def quad(self, mat, o, a, b, uv=None):
        """Corner o, sides a and b; it faces a x b."""
        o, a, b = (np.asarray(v, float) for v in (o, a, b))
        self.q.setdefault(mat, []).append([o, o + a, o + a + b, o + b])
        self.uv.setdefault(mat, []).append(uv or [[np.nan] * 2] * 4)

    def box(self, mat, x0, y0, z0, x1, y1, z1, bottom=True):
        X, Y, Z = np.array([x1 - x0, 0, 0]), np.array([0, y1 - y0, 0]), np.array([0, 0, z1 - z0])
        self.quad(mat, [x0, y0, z1], X, Y)
        self.quad(mat, [x1, y0, z0], -X, Y)
        self.quad(mat, [x1, y0, z1], -Z, Y)
        self.quad(mat, [x0, y0, z0], Z, Y)
        self.quad(mat, [x0, y1, z1], X, -Z)
        if bottom:
            self.quad(mat, [x0, y0, z0], X, Z)

    def mesh(self):
        out = []
        for m, q in self.q.items():
            P = np.array(q).reshape(-1, 3)
            I = (np.arange(len(q))[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])[None]).reshape(-1, 3)
            U = np.array(self.uv[m], float).reshape(-1, 2)
            out.append((m, P, I, None, U, np.tile([3.0, 3.0], (len(P), 1))))
        return Mesh(out)


FLOORS, FLOOR, BASE, SKIRT = 6, 3.2, 4.0, 0.3
TOP = BASE + FLOORS * FLOOR


def _house(t, x0=0.0, z0=0.0, w=16.0, d=12.0, kind="modelled", blank=(), lift=0.0, no_wall=None, step=None, lean=0.0, roof=True):
    """A plain building: shop storey, six storeys of windows on every side, flat roof.
    kind: modelled = recessed panes that share every corner with their reveals and the wall; strip = a loose pane 3 cm before a flat wall;
    drawn = one quad with window cells, as the shell shader has it."""
    y0, y1 = -SKIRT + lift, TOP + lift
    sides = [([x0, z0 + d], [1, 0], w), ([x0 + w, z0 + d], [0, -1], d), ([x0 + w, z0], [-1, 0], w), ([x0, z0], [0, 1], d)]
    for k, (o, a, L) in enumerate(sides):
        o, a = np.array([o[0], 0, o[1]], float), np.array([a[0], 0, a[1]], float)
        n = np.cross(a, [0, 1, 0])
        at = lambda s, y, out=0.0: o + a * s + np.array([0, y, 0]) + n * (out + (lean * (y - BASE - lift) if k == 0 and y > BASE + lift else 0.0))

        def put(m, s0, s1, a0, a1, out=0.0, uv=None):
            t.quad(m, at(s0, a0, out), at(s1, a0, out) - at(s0, a0, out), at(s0, a1, out) - at(s0, a0, out), uv)
        put("Wall", 0, L, y0, BASE + lift)
        bays = int(L // 4)
        for f in range(FLOORS):
            b0, b1 = BASE + lift + f * FLOOR, BASE + lift + (f + 1) * FLOOR
            if k == 0 and no_wall and f == 2:                      # a hole of no_wall metres in the third storey
                h = min(no_wall, FLOOR)
                put("Wall", no_wall, L, b0, b1)
                if h < FLOOR:
                    put("Wall", 0, no_wall, b0 + h, b1)
                continue
            if k == 0 and f in blank:
                put("Wall", 0, L, b0, b1)
                continue
            if kind == "drawn":
                put("ShellWindow_punched", 0, bays * 4, b0, b1, uv=[[0, f], [bays, f], [bays, f + 1], [0, f + 1]])
                if L > bays * 4:
                    put("Wall", bays * 4, L, b0, b1)
                continue
            if kind == "strip":
                put("Wall", 0, L, b0, b1)
            for i in range(bays):
                up = step if step and k == 0 and i >= bays // 2 else 0.0
                s0, s1, w0, w1 = i * 4.0, (i + 1) * 4.0 if i < bays - 1 else L, b0 + 0.8 + up, b0 + 2.4 + up
                p0, p1 = i * 4 + 1.2, i * 4 + 2.8
                if kind == "strip":
                    put("Glass", p0, p1, w0, w1, 0.03)
                    continue
                put("Wall", s0, p0, b0, b1), put("Wall", p1, s1, b0, b1)
                put("Wall", p0, p1, b0, w0), put("Wall", p0, p1, w1, b1)
                put("Glass", p0, p1, w0, w1, -0.2)
                q = lambda s, y, e: at(s, y, e)
                t.quad("Wall", q(p0, w0, 0), q(p0, w0, -0.2) - q(p0, w0, 0), [0, w1 - w0, 0])
                t.quad("Wall", q(p1, w0, -0.2), q(p1, w0, 0) - q(p1, w0, -0.2), [0, w1 - w0, 0])
                t.quad("Wall", q(p0, w0, 0), q(p1, w0, 0) - q(p0, w0, 0), q(p0, w0, -0.2) - q(p0, w0, 0))
                t.quad("Wall", q(p0, w1, -0.2), q(p1, w1, 0) - q(p0, w1, 0), q(p0, w1, 0) - q(p0, w1, -0.2))
    if roof:
        t.quad("Roof", [x0, y1, z0 + d], [w, 0, 0], [0, 0, -d])
    return t


def _solid(x0, y0, z0, x1, y1, z1):
    t = _Toy()
    t.box("Wall", x0, y0, z0, x1, y1, z1)
    return t.mesh().T


def _trial(build, jobs, gap=2.5, front=12.0):
    """Measures the test house (16 x 12 m) with a second one `gap` metres to its east, whose front stands at `front`; build(toy) makes the first."""
    t = _Toy()
    build(t)
    x0 = 16 + gap
    _house(t, x0=x0, d=front)
    M = t.mesh()
    fp = [shapely.box(0, 0, 16, 12), shapely.box(x0, 0, x0 + 16, front)]
    S = [_solid(0, -SKIRT, 0, 16, TOP, 12), _solid(x0, -SKIRT, 0, x0 + 16, TOP, front)]
    rows = [{"id": k, "fp": f} for k, f in zip("AB", fp)]
    rows[0]["fronts"] = [(np.array([4.0 * i, 0, 12]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 0.3, 3.7, f"shop {i}") for i in range(4)]
    gf = _Flat(shapely.union_all(fp))
    street = shapely.box(-20, -20, 60, 40).difference(shapely.union_all(fp).buffer(0.3))
    # watertight.py reads its buildings by block; here it is handed the two test houses.
    man = {"buildings": [{"id": r["id"], "footprint_geometry": shapely.geometry.mapping(r["fp"])} for r in rows]}
    keep = B.placements.manifest, B.load
    B.placements.manifest, B.load = lambda *a, **k: man, lambda r, *a, **k: (S["AB".index(r["id"])], -SKIRT)
    try:
        h = watertight.holes("block_900_900", M.T, gf)
    finally:
        B.placements.manifest, B.load = keep
    return evaluate(M, rows, S, [], gf, street, h, jobs)[0][0]


def selftest(jobs=6):
    H = _house

    def plus(f, **kw):
        return lambda t: (H(t, **kw), f(t))

    def awning(t, x0, x1, drop=0.8, deep=1.2):              # sloping sheet with a front and an underside, on the south wall
        for m, o, a, b in (("Awning", [x0, 3.7, 12], [x1 - x0, 0, 0], [0, -drop, deep]),):
            t.quad(m, np.add(o, b), a, np.negative(b))
            t.quad(m, o, a, b)
            t.quad(m, np.add(o, b) - [0, 0.2, 0], a, [0, 0.2, 0])

    def east(t, z0, z1, drop=0.8, deep=1.2):                # the same on the west wall
        o, a, b = np.array([0, 3.7, z0]), np.array([0, 0, z1 - z0]), np.array([-deep, -drop, 0])
        t.quad("Awning", o + b, a, -b)
        t.quad("Awning", o, a, b)
        t.quad("Awning", o + b - [0, 0.2, 0], a, [0, 0.2, 0])

    def crumple(t, n):                                      # n pyramids of shards, 1 m wide and 8 cm high, on the south wall between the panes
        for i in range(n):
            c, y = 4.0 + 4 * (i % 3), BASE + 0.4 + 3.2 * (i // 3)
            tip = np.array([c, y + 1.2, 12.10])
            q = [np.array(v, float) for v in ([c - 1, y, 12.004], [c + 1, y, 12.004], [c + 1, y + 2.4, 12.004], [c - 1, y + 2.4, 12.004])]
            for a, b in zip(q, q[1:] + q[:1]):
                t.q.setdefault("Wall", []).append([a, b, tip, tip])
                t.uv.setdefault("Wall", []).append([[np.nan] * 2] * 4)

    def fins(t, n):                                         # a wall through the middle of n columns of panes
        for i in range(n):
            t.box("Wall", 4 * i + 1.9, BASE, 11.5, 4 * i + 2.6, TOP, 13.0)

    # Ordinary things that must cost nothing.
    def dressed(t):
        awning(t, 1, 15)
        t.box("Trim", -0.4, BASE - 0.3, -0.4, 16.4, BASE, 12.4)                                                # a cornice round the corners
        for f in range(FLOORS):
            y = BASE + f * FLOOR
            t.box("AC", 1.5, y + 0.8, 11.7, 2.1, y + 1.2, 12.4)                                                # a cooler standing in a pane
            t.box("Trim", 5.1, y + 2.45, 12, 6.9, y + 2.55, 12.5)                                              # a hood
            t.box("Trim", 5.1, y + 0.65, 12, 6.9, y + 0.78, 12.15)                                             # a sill
            t.box("Frame", 5.98, y + 0.8, 11.78, 6.02, y + 2.4, 11.84)                                         # a bar across a pane
            t.box("Trim", 8.8, y + 0.0, 12, 11.2, y + 0.15, 13)                                                # a balcony
            t.box("Trim", 8.8, y + 0.15, 12.9, 11.2, y + 1.1, 13), t.box("Trim", 8.8, y + 0.15, 12, 8.9, y + 1.1, 12.95), t.box("Trim", 11.1, y + 0.15, 12, 11.2, y + 1.1, 12.95)

    def bays(t):                                            # bay windows: glass on three sides, half a metre deep
        for f in range(FLOORS):
            for x in (1.0, 5.0, 9.0):
                y = BASE + f * FLOOR
                t.box("Trim", x, y + 0.55, 12, x + 2, y + 0.75, 12.5), t.box("Trim", x, y + 2.45, 12, x + 2, y + 2.6, 12.5)
                t.quad("Glass", [x, y + 0.75, 12.5], [2, 0, 0], [0, 1.7, 0])
                t.quad("Glass", [x + 2, y + 0.75, 12.5], [0, 0, -0.5], [0, 1.7, 0])
                t.quad("Glass", [x, y + 0.75, 12], [0, 0, 0.5], [0, 1.7, 0])

    clean = {"recessed panes welded to wall": lambda t: H(t), "panes on a flat wall": lambda t: H(t, kind="strip"), "windows drawn by the shader": lambda t: H(t, kind="drawn"),
             "awning, cornice, coolers, hoods, sills, balconies": plus(dressed), "bay windows": plus(bays, blank=range(FLOORS))}
    # name: (measurement, small, large, what else may rise with it)
    faults = {
        "hole in the wall": ("hole_m2", lambda t: H(t, no_wall=2.0), lambda t: H(t, no_wall=6.0), ("floating_m2", "blank_m2")),
        "piece in the air": ("floating_m2", plus(lambda t: t.box("Trim", 6, 9, 13, 7, 9.5, 13.5)), plus(lambda t: t.box("Trim", 5, 9, 13, 9, 10, 14)), ()),
        "building over the ground": ("hanging_m", None, lambda t: H(t, lift=0.3 + 0.4), ("shape_difference_pct", "top_difference_m", "hole_m2", "floating_m2")),
        "building sunk": ("sunk_m", lambda t: H(t, lift=-2.0), lambda t: H(t, lift=-3.2), ("shape_difference_pct", "top_difference_m", "pavement_m2")),
        "awning past the wall": ("poking_m2", plus(lambda t: awning(t, 8, 16.8)), plus(lambda t: awning(t, 8, 18.5)), ()),
        "balcony into the next house": ("poking_m2", plus(lambda t: t.box("Trim", 13, 8, 12, 17, 9, 12.6)), plus(lambda t: t.box("Trim", 10, 8, 12, 17, 9, 13.5)), ("windows_cut", "windows_crossed")),
        "awnings crossing at a corner": ("poking_m2", plus(lambda t: (awning(t, -0.6, 6), east(t, 6, 12.6))), plus(lambda t: (awning(t, -1.2, 6, 0.8, 1.6), east(t, 6, 13.2, 0.5, 1.6))), ()),
        "two surfaces in one plane": ("flicker_pct", plus(lambda t: t.quad("Accent", [0, 0, 12], [6, 0, 0], [0, 3, 0])), plus(lambda t: (t.quad("Accent", [0, 0, 12], [16, 0, 0], [0, 4, 0]), t.quad("Accent", [0, TOP, 12], [16, 0, 0], [0, 0, -12]))), ()),
        "a wall across panes": ("windows_cut", plus(lambda t: fins(t, 1)), plus(lambda t: fins(t, 3)), ("shape_difference_pct",)),
        "a canopy across panes": ("windows_crossed", plus(lambda t: t.box("Trim", 5, BASE + 1.5, 12, 7, BASE + 1.9, 13)), plus(lambda t: t.box("Trim", 0.5, BASE + 1.5, 12, 15.5, BASE + 1.9, 13)), ("windows_cut",)),
        "storeys without windows": ("blank_m2", lambda t: H(t, blank=(3,)), lambda t: H(t, blank=(2, 3, 4)), ()),
        "rows that jump": ("window_jump_pct", None, lambda t: H(t, step=0.5), ()),
        "leaning front": ("crumpled_pct", None, lambda t: H(t, lean=0.05), ("shape_difference_pct", "hole_m2")),
        "crumpled front": ("crumpled_pct", plus(lambda t: crumple(t, 3)), plus(lambda t: crumple(t, 15)), ()),
        "wall across the pavement": ("pavement_m2", plus(lambda t: t.box("Wall", 5, -0.3, 11.9, 5.3, 2.4, 14)), plus(lambda t: t.box("Wall", 5, -0.3, 11.9, 12, 2.4, 15)), ("shape_difference_pct", "shops_blocked")),
        "walls out beside the shops": ("shops_blocked", plus(lambda t: t.box("Wall", -0.1, -0.3, 11.9, 0.2, 3, 13.4)), plus(lambda t: [t.box("Wall", 4 * i - 0.1, -0.3, 11.9, 4 * i + 0.2, 3, 13.4) for i in range(4)]), ("pavement_m2", "shape_difference_pct")),
        "storeys missing or added": ("shape_difference_pct", plus(lambda t: t.box("Wall", 0, 8, 11.9, 16, 16, 14)), plus(lambda t: t.box("Wall", 0, 6, 11.9, 16, TOP, 15)), ("windows_cut", "windows_crossed")),
    }
    #            no more than this in a clean building
    quiet = {"hole_m2": 0.0, "floating_m2": 0.0, "hanging_m": 0.0, "sunk_m": 0.0, "poking_m2": 0.1, "flicker_pct": 0.1, "windows_cut": 0, "windows_crossed": 0, "blank_m2": 0.0, "window_jump_pct": 0.0,
             "crumpled_pct": 0.3, "pavement_m2": 0.0, "shops_blocked": 0, "shape_difference_pct": 4.0, "top_difference_m": 0.3}
    wrong = 0

    def say(ok, text):
        nonlocal wrong
        wrong += not ok
        print(("ok    " if ok else "WRONG ") + text, flush=True)

    want = {"recessed panes welded to wall": 84, "panes on a flat wall": 84, "windows drawn by the shader": 84}      # 4 + 3 + 4 + 3 bays, 6 storeys
    for name, f in clean.items():
        r = _trial(f, jobs)
        loud = {k: round(float(r["raw"][k]), 2) for k, v in quiet.items() if abs(r["raw"][k]) > v}
        n = r["raw"]["windows_built"]
        say(r["integrity"] >= 97 and not r["broken"] and not loud and n == want.get(name, n), f"clean, {name}: score {r['integrity']}, {n} windows {loud or ''}")
    for name, (key, small, large, also) in faults.items():
        got = [_trial(f, jobs, *((0.0, 16.0) if "next house" in name else ())) if f else None for f in (small, large)]
        v = [abs(float(r["raw"][key])) if r else 0.0 for r in got]
        loud = {k: round(float(r["raw"][k]), 2) for r in got if r for k, q in quiet.items() if k != key and k not in also and abs(r["raw"][k]) > q}
        s = [r["integrity"] if r else 100.0 for r in got]
        ok = v[1] > v[0] and (small is None or v[0] > quiet[key]) and v[1] > quiet[key] and s[1] <= s[0] and s[1] < 100 and not loud
        say(ok, f"{name}: {key} {v[0]:.1f} -> {v[1]:.1f}, score {s[0]} -> {s[1]}{'  BROKEN' if got[1]['broken'] else ''} {('also: ' + str(loud)) if loud else ''}")
    t = _Toy()                                              # a real arcade: columns 2 m out that carry a slab, open behind
    t.box("Wall", 0, -SKIRT, 0, 16, TOP, 12), t.box("Trim", 0, 3.4, 12, 16, 3.8, 14.5)
    for x in (-0.2, 3.8, 7.8, 11.8):
        t.box("Trim", x, -0.3, 14, x + 0.4, 3.4, 14.5)
    say(not any(shop_walls(t.mesh().T, (np.array([4.0 * i, 0, 12]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 0.3, 3.7)) for i in range(4)), "arcade columns before the shops are no walls")
    # One shop on a flat wall; then the same with each of the faults of the shop level.
    f = {"id": "S", "o": np.array([0.0, 0, 12]), "right": np.array([1.0, 0, 0]), "n": np.array([0, 0, 1.0]), "w": 16.0, "marks": [("shopfronts", 2, 6, 0, 2.6), ("shop name", 2, 6, 2.9, 3.9)]}
    shop, name, flat = (2, 6, -0.1, 2.6, "shop"), [("shop name", 2, 6, 2.9, 3.9)], _Flat(shapely.box(0, 0, 16, 12))

    def level(build=lambda t: None, shops=(shop,), boards=name, wall=True, sign=None):
        t = _Toy()
        if wall:
            t.box("Wall", 0, -SKIRT, 0, 16, TOP, 12)
        build(t)
        return {k for k, v in shop_faults(f, t.mesh().T, list(shops), list(boards), flat, () if sign is None else np.array([[[sign[0], y, 12], [sign[0], y, 13.2], [sign[0], y + 1.2, 13.2]] for y in sign[1:]])).items() if v}

    def niche(t):
        t.box("Wall", 0, -SKIRT, 0, 16, TOP, 11.4), t.box("Wall", 0, 2.8, 11, 16, TOP, 12), t.box("Wall", 3.5, -SKIRT, 11, 4.5, 2.8, 12)
    board = lambda t: t.box("Trim", 1.9, 2.8, 12, 7.1, 4, 12.5)
    for text, got, wanted in (("a flat shop front on the ground", level(), set()), ("pillars before a shop front", level(lambda t: t.box("Trim", 3, -SKIRT, 14, 3.4, 5, 14.4)), set()),
                              ("a shop front off the ground", level(shops=[(2, 6, 0.3, 2.6, "shop")]), {"floating"}), ("a sign hanging before a shop front", level(lambda t: t.box("Trim", 3.9, 1.8, 12, 4.1, 3.4, 13)), {"across"}),
                              ("a thin sign out of the name board", level(sign=(4.0, 3.1)), {"across"}), ("a thin sign at the edge of the shop", level(sign=(5.9, 3.1)), set()), ("a thin sign above the name board", level(sign=(4.0, 4.2)), set()),
                              ("piers and niches behind a shop front", level(niche, wall=False), {"rough"}), ("a name board half covered", level(board), {"bare"}),
                              ("a covered name board", level(board, boards=[("shop name", 1.9, 7.1, 2.8, 4)]), set()), ("a missing shop", level(shops=()), {"missing"})):
        say(got == wanted, f"{text}: {', '.join(got) or 'no fault'}")
    tower = "B336071657401063C0"                            # Shun Tak Centre stands on a podium that belongs to the next block
    floats = lambda: tower in {i for i, *_, f in on_nothing("block_-1_-3") if f}
    with_podium = floats()
    LEFT_OUT.add("block_0_-3")
    say(not with_podium and floats(), "a tower whose podium is taken out of the game floats, with the podium it does not")
    LEFT_OUT.clear()
    say(combine(100, 100, True) == 50 and combine(90, 60, False) == 78, "a broken building cannot pass")
    print("self-test " + ("passed" if not wrong else f"FAILED: {wrong}"))
    return int(wrong > 0)


if __name__ == "__main__":
    sys.exit(main())
