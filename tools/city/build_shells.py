#!/usr/bin/env python3
"""Stage 2: build the L1 building shells and frontage sockets of one or more blocks.

The shape is the Lands Department survey mesh itself, at its own surveyed level (glTF matrix[13]):
no box fitting, no moving a building to suit the terrain. Each flat wall is cut into
  windows   whole window cells only, drawn as recessed openings by shell_facade.gdshader
  wall      everything else: edges, parapets, party walls
  ground    the street storey, left flat and plain for the storefront layer
Rules and overrides: tools/source/city/shells/<block>.json (see docs/CITY_BLOCK_GUIDELINE.md, section 2).

usage: .venv-city/bin/python tools/city/build_shells.py block_-7_-3 [more blocks] [--out DIR]
Writes <out>/<block>.glb (block-local, centre = the manifest's centre) and
assets/city/frontage/<block>_sockets.json, <block>_shells.json (facts for check_shells.py).
"""
from __future__ import annotations

import argparse
import fcntl
import functools
import hashlib
import json
import math
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box, shape
from shapely.affinity import scale, translate
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
import ground_floors  # noqa: E402
import placements  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402
from landsd_to_blender import read_arrays  # noqa: E402

BLOCKS = ROOT / "tools/source/city/blocks"
RULES = ROOT / "tools/source/city/shells"
OUT = ROOT / "assets/city/blocks"
FRONT = ROOT / "assets/city/frontage"

# Window styles: storey height and bay width in metres. The opening's shape is in the shader's table.
STYLES = {
    "tenement": {"floor": 3.1, "bay": 2.6},     # wide steel windows between slab bands
    "punched": {"floor": 3.0, "bay": 2.7},      # separate windows in a flat wall
    "ribbon": {"floor": 3.5, "bay": 3.0},       # near-continuous strips
    "ribbon_green": {"floor": 3.5, "bay": 3.0},    # the same with sea-green glass (1980s and 90s offices)
    "tenement_green": {"floor": 3.1, "bay": 2.6},  # dark green panels under the windows
    "curtain": {"floor": 3.6, "bay": 1.5},      # all glass
    "podium": {"floor": 4.2, "bay": 3.6},       # large panes
}
PALETTE = {  # neutral defaults; a building with photo evidence gets its colour from the rules file
    "tenement": ["#b9b2a4", "#a9a69c", "#c4bba9", "#b3aca6"],
    "punched": ["#c9c5bb", "#bfc2c1", "#cbbfb0", "#b7b9b4"],
    "ribbon": ["#b8b3a8", "#a7a9a8", "#c0b8aa"],
    "ribbon_green": ["#94816f"],
    "tenement_green": ["#a3a39d"],
    "curtain": ["#6f7c80", "#7a8486"],
    "podium": ["#a8a39a", "#9a9c9b"],
}
# Window looks and wall materials added since are data that the game reads too (docs/WALL_MATERIALS.md).
LOOKS = json.loads((ROOT / "assets/city/shell_looks.json").read_text())["looks"]
STYLES |= {k: {"floor": v["floor"], "bay": v["bay"]} for k, v in LOOKS.items()}
MATERIALS = {m["name"]: m["id"] for m in json.loads((ROOT / "assets/city/wall_materials.json").read_text())["materials"]}
CURTAINS = {w["name"]: w for w in json.loads((ROOT / "assets/city/curtain_walls.json").read_text())["walls"]}
# "TODO: ..." panels: number (the words are in assets/shaders/shell_todo.gdshader) and colour.
MARKS = {"ads": (0, "#e8c23a"), "shopfronts": (1, "#4a90d9"), "shop name": (2, "#e8823a"), "signs": (3, "#e06aa8"),
         "doors": (4, "#6db35f"), "garage": (5, "#a08be0"), "awnings": (6, "#3db5ab"), "building name": (7, "#e6e2d6"),
         "street window": (8, "#efc02e")}
STEP_ID = 32.0       # UV2 carries the wall material (x) and the window look (y) as this times their number, on top of the cell's size; no cell is that large, m
assert len({v["id"] for v in LOOKS.values()}) == len(LOOKS) and all(0 < v["id"] < 48 for v in LOOKS.values())       # LOOKS in shell_facade.gdshader
assert len(set(MATERIALS.values())) == len(MATERIALS) and all(0 <= i < 32 for i in MATERIALS.values())                # MATERIALS there
assert all(max(v["bay"], v["floor"]) < 20 for v in LOOKS.values())
MIN_WALL_W = 1.9
MIN_STOREY, MAX_STOREY = 2.6, 5.5   # m; no storey outside this range
MIN_BAND = 1.8       # a one-storey wall strip between slabs may be this low, m
STEP = 0.02          # a window cell may bridge a survey step this small, m
EDGE = 0.35          # plain wall kept at each end of a wall, m
STAND = 1.5          # a street-storey wall whose lower edge is this near the highest ground in front stands on it (survey base vs ground differ on slopes), m
CARRY = 6.0          # a wall is carried down to the ground at most this far, m (more is left open, as surveyed)
PLINTH = 1.0         # a wall no higher than this holds no shop, m
OPEN_FOOT = 0.6      # a wall foot this far above the pavement, with a wall of the building behind it, is an overhang, m
WALK_UNDER = 2.2     # an overhang this high can be walked under: an arcade, whose shop wall may stand further back, m
RAISED = 1.0         # a wall that ends this far above both the ground and the survey's own base is open below, not cut short on a slope, m
ARCADE = 6.0         # depth behind such an overhang within which that wall is looked for, m
SIDE_LINE = 3.0       # walls facing one way within this depth of each other are one street side (a stepped front), m
STREET_REACH = 4.0   # a wall faces the street if pavement or road lies this close in front, m


def srgb(hexs: str):
    c = np.array([int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def seed_of(bid: str) -> int:
    return int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)


def load(row, raw=False, lettered=False):
    """World-space triangles (x east, y up, z south), wound outward, plus the surveyed base level. The street storey is set back
    or a whole front moved where tools/source/city/setbacks.json says so; raw: exactly as surveyed ("moved": without the set-back);
    lettered: with the real lettering that the rules drop."""
    verts, idx = read_arrays(row)
    base = float(json.loads((ROOT / row["file"]).read_text())["nodes"][0]["matrix"][13])
    v = np.array(verts, float)
    V = np.c_[row["x"] + v[:, 0], base + v[:, 2] - v[:, 2].min(), row["z"] - v[:, 1]]
    if row["id"] in no_podium():                              # its lower storeys are missing: the feet of its walls go down to the ground
        low = V[:, 1] < base + 2
        base = row["terrain_min"] - 0.5
        V[low, 1] = base
    T = V[np.array(idx).reshape(-1, 3)]
    if row["id"] in no_podium():
        T = T[(T[..., 1] > base).any(1)]                      # not the floor that now lies in the ground
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    T = T[np.linalg.norm(n, axis=1) > 1e-7]
    C = T - T.reshape(-1, 3).mean(0)
    if np.einsum("ij,ij->i", C[:, 0], np.cross(C[:, 1], C[:, 2])).sum() < 0:
        T = T[:, ::-1]
    for e in [] if lettered else dropped().get(row["id"], []):
        T = T[~lettering(row, T, base, e)]
    return (T if raw is True else ground_floors.apply(row, T, cut=not raw)), base


@functools.lru_cache(None)
def no_podium():
    return json.loads((ROOT / "tools/source/city/missing_podiums.json").read_text())["buildings"]


@functools.lru_cache(None)
def dropped():
    """{building id: "drop" of its rules}, over all blocks."""
    rules = [json.loads(p.read_text())["buildings"] for p in sorted((ROOT / "tools/source/city/shells").glob("block_*.json"))]
    return {bid: [{"axis_deg": b.get("axis_deg", 0.0), **e} for e in b["drop"]] for r in rules for bid, b in r.items() if b.get("drop")}


def lettering(row, T, base, e):
    """Which triangles are raised letters or an emblem: the small ones that lie wholly in the box and stand on a flat wall, no more than 0.4 m deep."""
    z, k, b = Zones(row, e, base), 0 if e["face"] in "ns" else 1, e["box"]
    q = z.turn(T - z.o)
    out = q[..., 1 - k] * (1 if e["face"] in "ne" else -1)
    a, h = q[..., k], q[..., 2]
    on = (a > b[0]).all(1) & (a < b[1]).all(1) & (h > b[2]).all(1) & (h < b[3]).all(1) & (np.ptp(a, axis=1) < 1.2) & (np.ptp(h, axis=1) < 1.2)
    if on.any():
        on &= (out > out[on].max() - 0.4).all(1)
    return on


class Zones:
    """Parts of one building with their own colour or glass (a landmark), from "zones" in its rules. The shape never changes.
    A zone is a box in the survey model's own metres, turned by "axis_deg": x along the model, y to its north, z up from its base.
    The first box that holds the middle of a face wins. "faces" (e, n, w, s, or several) limits it to walls looking that way;
    "glass": {"style", "bay", "row"} covers the whole wall with window cells about bay x row metres; with "at": [[from, to, sill,
    head], ...] only those windows are glass (metres along the wall, the model's x or y, and up) and the rest is wall; "join": windows the survey split are one.
    "look": the zone has its own window grid in that style, storeys counted from the zone's lowest wall; "windows": false: none.
    "material": the zone's wall material. A wall that spans two zones is divided at the building's "cuts" (heights in the same metres)
    and "cuts_x" ([x, height above which]).
    "marks" (beside the zones) puts a "TODO: ..." panel where the photos show something that is still to be made: {"kind": one of MARKS,
    "face", "box": [from, to, bottom, top], "note"}, or "at": [along, up] of one point instead of the box if the board is a wall piece of
    its own. The panel lies 4 cm in front of the outermost wall there. Whoever builds the real thing removes the mark.
    "curtain" (beside the zones): glass walls, upright or sloping (class Curtain).
    "drop" (beside the zones): [{"face", "box": [from, to, bottom, top]}] raised lettering or emblems of a real brand in the survey. They are left
    out of the shell, of its collision and of the checks. The wall behind them must be whole (lettering() above).
    "smooth": degrees (beside the zones): round walls are lit as round where their strips meet at less than this angle (smooth()).
    "measured" (beside the zones) places windows that were measured on the building: {"face", "look", "storey": height of a storey,
    "sill": height of any one sill, "cols": [[from, to] of each window along the wall], "up": [from, to] if it holds for part of the
    height only}. Such a side gets these windows and no others; no cols: a blank wall. "storey" alone sets the height for the other sides.
    "clip": the walls inside the box are cut along its edges, so the zone is exactly the box. "at": [along, up]: the pattern of a local
    material (LOCAL) is drawn from this point, for an arch with "arch": [radius, width of its surround]; numbers in the model's metres."""

    def __init__(self, row, ov, base):
        a = math.radians(ov.get("axis_deg", 0.0))
        self.o, self.c, self.s = np.array([row["x"], base, row["z"]]), math.cos(a), math.sin(a)
        self.zones = ov.get("zones", [])

    def turn(self, v):
        """World directions or offsets (x east, y up, z south) to the model's (x, y north, z up)."""
        e, n = v[..., 0], -v[..., 2]
        return np.stack([self.c * e + self.s * n, -self.s * e + self.c * n, v[..., 1]], -1)

    def of(self, p, normal):
        q, n = self.turn(np.asarray(p, float) - self.o), self.turn(np.asarray(normal, float))
        side = "flat" if abs(n[2]) > 0.7 else ("e" if n[0] > 0 else "w") if abs(n[0]) > abs(n[1]) else ("n" if n[1] > 0 else "s")
        for z in self.zones:
            b = z["box"]
            if all(b[2 * i] <= q[i] <= b[2 * i + 1] for i in range(3)) and side in z.get("faces", side):
                return z
        return None

    def back(self, v):
        """The model's directions or offsets to the world's; the reverse of turn."""
        return np.stack([self.c * v[..., 0] - self.s * v[..., 1], v[..., 2], -self.s * v[..., 0] - self.c * v[..., 1]], -1)

    def local(self, zone, P, normal):
        """Pattern coordinates of world points in a zone with a point "at": metres along the wall (on a roof: along the model, then across)
        and up from that point."""
        q, n = self.turn(np.asarray(P, float) - self.o), self.turn(np.asarray(normal, float))
        if abs(n[2]) > 0.7:
            return q[:, [1, 0]] - np.array(zone["at"])
        return q[:, [1 if abs(n[0]) > abs(n[1]) else 0, 2]] - np.array(zone["at"])

    def clip(self, walls):
        """The walls cut along the edges of the zones that ask for it."""
        for z in self.zones:
            if not z.get("clip"):
                continue
            b, out = z["box"], []
            for poly, pl in walls:
                u, m, d = pl[:3]
                n, a = self.turn(m), self.turn(u)
                across = 0 if abs(n[0]) > abs(n[1]) else 1
                along = 1 - across
                side = ("e" if n[0] > 0 else "w") if across == 0 else ("n" if n[1] > 0 else "s")
                q = self.turn(d * m - self.o)
                depth = q[across] + ((b[2 * along] + b[2 * along + 1]) / 2 - q[along]) / a[along] * a[across]
                if side not in z.get("faces", side) or not b[2 * across] <= depth <= b[2 * across + 1]:
                    out.append((poly, pl))
                    continue
                x0, x1 = sorted((b[2 * along + i] - q[along]) / a[along] for i in (0, 1))
                r = box(x0, b[4] + self.o[1], x1, b[5] + self.o[1])
                out += [(p, pl) for g in (poly.intersection(r), poly.difference(r)) for p in polys(g) if p.area > 1e-4]
            walls = out
        return walls

    def trims(self, items):
        """Small raised parts the survey lacks, seen in the references: "outline" [[along, up], ...] on face "face", from depth "from"
        out to "to"; "open": edges (by number) that need no side. Yields triangles, normal, colour and material."""
        for t in items:
            f, axis = t["face"], 0 if t["face"] in "ns" else 1
            at = lambda p, d: self.o + self.back(np.array([p[0], d, p[1]] if axis == 0 else [d, p[0], p[1]], float))
            front = self.back(np.array({"n": [0, 1, 0], "s": [0, -1, 0], "e": [1, 0, 0], "w": [-1, 0, 0]}[f], float))
            o = t["outline"]
            mid = at(np.mean(o, 0), t["to"])
            faces = [[at(p, t["to"]) for p in o]]
            for i, p in enumerate(o):
                if i not in t.get("open", []):
                    q = o[(i + 1) % len(o)]
                    faces.append([at(p, t["from"]), at(q, t["from"]), at(q, t["to"]), at(p, t["to"])])
            for k, face in enumerate(faces):
                g = np.array(face)
                n = np.cross(g[1] - g[0], g[2] - g[0])
                n /= np.linalg.norm(n)
                if n @ (front if k == 0 else g.mean(0) - mid) < 0:
                    g, n = g[::-1], -n
                yield np.concatenate([g[[0, i, i + 1]] for i in range(1, len(g) - 1)]), n, t


def flatten(walls, tol=0.025, lap=0.012):
    """For a finely modelled landmark: touching pieces that lie within tol of a bigger one's plane become part of it. The survey
    crumples such walls by a cm or two, which shows as creases, pinholes and jagged glass. Every piece then laps lap over its neighbours."""
    ends = []
    for poly, (u, m, d, s_, _) in walls:
        q = shapely.get_coordinates(poly)
        ends.append(q[:, :1] * u + np.c_[np.zeros(len(q)), q[:, 1], np.zeros(len(q))] + (d + s_ * q[:, 1:]) * m)
    left, out = set(range(len(walls))), []
    for i in sorted(left, key=lambda i: -walls[i][0].area):
        if i not in left:
            continue
        left.discard(i)
        poly, (u, m, d, s_, n) = walls[i]
        near = {}
        for j in left:
            if walls[j][1][1] @ m > 0.98 and np.abs(ends[j] @ m - d - s_ * ends[j][:, 1]).max() < tol:
                pj, (uj, mj, dj, sj, _) = walls[j]
                near[j] = shapely.transform(pj, lambda q, a=uj @ u, b=mj @ u, dj=dj, sj=sj: np.c_[q[:, 0] * a + (dj + sj * q[:, 1]) * b, q[:, 1]]).buffer(0.008, join_style="mitre")
        group, grew = [poly.buffer(0.008, join_style="mitre")], True
        whole = group[0]
        while grew and near:
            grew = False
            for j in [j for j, g in near.items() if g.intersects(whole)]:
                group.append(near.pop(j))
                left.discard(j)
                grew = True
            whole = unary_union(group)
        out += [(p, walls[i][1]) for p in polys(whole.simplify(0.006).buffer(lap - 0.008, join_style="mitre")) if p.area > 0.002]
    return out


def divide(walls, heights, plumb=()):
    """Walls cut at level lines, so that the parts above and below can have a look of their own; plumb: [(plan point, direction,
    height above which)] cuts the walls that run that way by an upright line too."""
    for y in heights:
        out = []
        for poly, pl in walls:
            u0, v0, u1, v1 = poly.bounds
            if not v0 + 0.05 < y < v1 - 0.05:
                out.append((poly, pl))
                continue
            for b in (box(u0 - 1, v0 - 1, u1 + 1, y), box(u0 - 1, y, u1 + 1, v1 + 1)):
                out += [(p, pl) for p in polys(poly.intersection(b)) if p.area > 1e-4]
        walls = out
    for at, way, above in plumb:
        out = []
        for poly, pl in walls:
            u0, v0, u1, v1 = poly.bounds
            c = pl[0] @ way
            a = (at - pl[2] * pl[1]) @ way / c if abs(c) > 0.9 else u0
            if v0 < above - 0.1 or not u0 + 0.05 < a < u1 - 0.05:
                out.append((poly, pl))
                continue
            for b in (box(u0 - 1, v0 - 1, a, v1 + 1), box(a, v0 - 1, u1 + 1, v1 + 1)):
                out += [(p, pl) for p in polys(poly.intersection(b)) if p.area > 1e-4]
        walls = out
    return walls


def window(look):
    """(material name, what to add to the cell height) of a window style. The looks from the file share one material, so a block
    with many of them costs one draw call."""
    return ("ShellWindow_look", STEP_ID * LOOKS[look]["id"]) if look in LOOKS else (f"ShellWindow_{look}", 0.0)


def polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for q in getattr(g, "geoms", []) for p in polys(q)]


def main_roof(T, base, top):
    """Level of the main roof: the highest up-facing level holding a third of all roof area above it."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(n, axis=1) / 2
    up = n[:, 1] > 1.6 * a
    lv, ar = T[up][:, :, 1].mean(1), a[up]
    if not len(lv):
        return top
    keep = lv > base + 0.35 * (top - base)
    if not keep.any():
        keep = lv > base - 1
    lv, ar = lv[keep], ar[keep]
    o = np.argsort(-lv)
    c = np.cumsum(ar[o])
    return float(lv[o][np.searchsorted(c, 0.34 * c[-1])])


def tidy(g, exact=False):
    """Drop the cm-sized jags of the survey. Some outlines touch themselves, which the snapping step refuses."""
    try:
        return g.simplify(0.0005) if exact else shapely.set_precision(g, 0.002).simplify(0.008)
    except shapely.errors.GEOSException:
        return shapely.make_valid(g.simplify(0.008)).buffer(0)


def unsnap(poly, corners):
    """The 2 mm snap of tidy() moves a nearly level sloping edge far along any level cut through it (1 mm of height is 0.2 m of
    outline at 1 in 200). Where that shift passes 4 cm, put the edge's end back on the surveyed corner."""
    def ring(r):
        q = np.array(r.coords)[:-1]
        d = np.roll(q, -1, 0) - q
        for i in np.where((np.abs(d[:, 0]) > 1) & (np.abs(d[:, 1]) > 1e-9))[0]:
            slope = abs(d[i, 1] / d[i, 0])
            for j in (i, (i + 1) % len(q)):
                c = corners[np.argmin(((corners - q[j]) ** 2).sum(1))]
                if np.abs(c - q[j]).max() <= 0.0015 and abs(c[1] - q[j, 1]) > 0.04 * slope:
                    q[j] = c
        return q
    out = Polygon(ring(poly.exterior), [ring(r) for r in poly.interiors])
    return out if out.is_valid else poly


def straight(poly):
    """Without the points that lie on a straight side (a ring's first point survives simplify): each makes a sliver that shows as a line."""
    def ring(r):
        q = [np.array(c) for c in r.coords[:-1]]
        i = 0
        while i < len(q) and len(q) > 3:
            a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
            e = c - a
            if np.hypot(*e) > 0 and abs(e[0] * (b - a)[1] - e[1] * (b - a)[0]) / np.hypot(*e) < 0.001 and (b - a) @ (c - b) > 0:
                q.pop(i)
                i = max(i - 1, 0)
            else:
                i += 1
        return q
    out = Polygon(ring(poly.exterior), [ring(r) for r in poly.interiors])
    return out if out.is_valid else poly


def facets(T, joints=None, fresh=None, exact=False):
    """Walls as flat pieces in their own (along, up) metres, each with its plane (u, m, d, s, n). A piece grows from its largest triangle over touching
    triangles whose corners all lie within 2 cm of that triangle's plane, so a wall is never bent, however far it runs.
    joints: a list that receives the strips which close the hairlines between touching pieces (see seam).
    fresh: which triangles a set-back or a move has made. Pieces without one are as surveyed and need no strips between them.
    exact: keep the outlines to half a millimetre. For a finely modelled landmark, whose many small pieces would show hairlines."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    wall = np.abs(n[:, 1]) < 0.12
    W, nw, aw = T[wall], n[wall], area[wall]
    new = np.ones(len(W), bool) if fresh is None else fresh[wall]
    vid = np.unique(np.round(W.reshape(-1, 3), 3), axis=0, return_inverse=True)[1].reshape(-1, 3)
    edges, near = defaultdict(list), defaultdict(set)
    for k, tri in enumerate(vid):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            edges[tuple(sorted((tri[a], tri[b])))].append(k)
    for ks in edges.values():
        for i in ks:
            near[i].update(j for j in ks if j != i)
    # Moving or cutting a wall leaves triangles a few mm wide; their own direction means nothing, so they go with the wall they lie in.
    thin = 2 * aw < 0.02 * np.linalg.norm(W - np.roll(W, 1, 1), axis=2).max(1) if joints is not None else np.zeros(len(W), bool)
    label = np.full(len(W), -1)
    out, lost, plane, rim, touched = [], [], {}, {}, set()
    for seed in np.argsort(-aw):
        if label[seed] >= 0:
            continue
        region, todo = [seed], [seed]
        label[seed] = seed
        while todo:
            for j in near[todo.pop()]:
                if label[j] < 0 and (nw[j] @ nw[seed] > math.cos(math.radians(0.5)) or (thin[j] and nw[j] @ nw[seed] > 0)) \
                        and np.abs((W[j] - W[seed][0]) @ nw[seed]).max() < 0.02:
                    label[j] = seed
                    region.append(j)
                    todo.append(j)
        if new[region].any():
            touched.add(seed)
        n3 = nw[seed]                                        # true normal: tower walls lean by up to 0.1 degree
        m = n3 * [1, 0, 1]
        m /= np.linalg.norm(m)
        u = np.array([m[2], 0, -m[0]])                       # right-hand side seen from outside
        s_ = -n3[1] / np.hypot(n3[0], n3[2])                 # depth along m = d + s * height
        P = W[region].reshape(-1, 3)
        d = float(np.mean(P[:, [0, 2]] @ m[[0, 2]] - s_ * P[:, 1]))
        g = unary_union([Polygon(np.c_[t @ u, t[:, 1]]).buffer(0.004, join_style="mitre") for t in W[region]]).buffer(-0.004, join_style="mitre")
        if g.area < 0.9 * aw[region].sum():                  # GEOS' mitre erosion collapses some acute outlines; a bevel does not
            g = unary_union([Polygon(np.c_[t @ u, t[:, 1]]).buffer(0.004, join_style="mitre") for t in W[region]]).buffer(-0.004, join_style="bevel")
        # Drop the cm-sized jags of the survey (they make long sliver triangles); the outline moves under 1 cm.
        corners = np.c_[P @ u, P[:, 1]]
        # A lone triangle has none, and along a nearly level edge those 8 mm would open a gap of 0.2 m.
        lone = Polygon(corners) if len(region) == 1 and len(polys(g)) == 1 and g.area > 0.002 else None
        kept = [lone] if lone is not None and lone.is_valid else [unsnap(p, corners) for p in polys(tidy(g, exact)) if p.area > 0.002]
        if joints is not None and seed in touched:
            kept = [straight(p) for p in kept]
        out += [(p, (u, m, d, s_, n3)) for p in kept]
        if not kept:                                         # a survey sliver too thin to be a wall: keep its triangles as surveyed
            lost.append(W[region])
        else:
            plane[seed] = (m, d, s_, u, unary_union(kept).buffer(0.01))
            rim[seed] = unary_union([p.boundary for p in kept])
    if joints is not None:
        def meets(tri, ids, shared, seed):                   # the piece still reaches the edge the survey drew
            u = plane[seed][3]
            return all(rim[seed].distance(Point(tri[k] @ u, tri[k][1])) < 0.002 for k in range(3) if ids[k] in shared)
        for ks in edges.values():
            for i, j in ((i, j) for x, i in enumerate(ks) for j in ks[x + 1:]):
                a, b = label[i], label[j]
                shared = set(vid[i]) & set(vid[j])
                if a == b or not {a, b} & touched or a not in plane or b not in plane or nw[i] @ nw[j] <= -0.5 \
                        or not len(set(vid[i])) == len(set(vid[j])) == 3 or len(shared) != 2:
                    continue
                if new[i] or new[j] or not (meets(W[i], vid[i], shared, a) and meets(W[j], vid[j], shared, b)):
                    joints.extend(seam(W[i], W[j], vid[i], vid[j], plane[a], plane[b]))
    return out, np.concatenate([T[~wall]] + lost)


def seam(ti, tj, vi, vj, pi, pj):
    """Strips 4 mm behind the edge two wall triangles share: the flat pieces they belong to meet only to within a cm or so, and daylight
    shows through the hairline. Across a slight bend one strip, up to 6 cm to either side (it must also hide the step seen along the wall);
    at a corner one along each wall, 1.5 cm wide."""
    a, b = [k for k in range(3) if vi[k] in vj][:2]
    p, q = ti[a], ti[b]
    e = (q - p) / np.linalg.norm(q - p)
    bend = pi[0] @ pj[0] > 0.87

    def side(t, v, plane):
        m, d, s_, u, face = plane
        w = t[[k for k in range(3) if v[k] not in (vi[a], vi[b])][0]] - p
        w = w - (w @ e) * e
        on = lambda x: x + (d + s_ * x[1] - 0.004 - x @ m) * m
        h, w = np.linalg.norm(w), w / np.linalg.norm(w)
        room = [k for k in (0.06, 0.03) if bend and all(face.contains(Point(x @ u, x[1])) for x in (p + k * w, q + k * w))]
        w = w * (room[0] if room else min(0.015, h / 2))
        return [on(p + w), on(q + w), on(p - 0.4 * w), on(q - 0.4 * w)]
    (a0, a1, a2, a3), (b0, b1, b2, b3) = side(ti, vi, pi), side(tj, vj, pj)
    quads = [([a0, a1, b1, b0], pi[0] + pj[0])] if bend else [([a0, a1, a3, a2], pi[0]), ([b0, b1, b3, b2], pj[0])]
    return [np.array(x if np.cross(x[1] - x[0], x[2] - x[0]) @ out > 0 else x[::-1]) for x, out in quads]


def outward(walls, T):
    """Turn round the walls the survey wound inside out; seen from the street they would be missing. The building's own section
    at three heights on the wall decides: solid in front and open air behind. A height where the mesh is open says nothing; at
    least two must say so and none anything else. (The footprint cannot tell: a ground storey set back under an overhang lies
    inside it on both sides.)"""
    cuts, out = {}, []
    for poly, pl in walls:
        u, m, d, s_, n = pl
        u0, v0, u1, v1 = poly.bounds
        votes = []
        for f in (0.25, 0.5, 0.75) if poly.area > 0.05 else ():
            y = round(v0 + f * (v1 - v0), 1)
            line = max(shapely.get_parts(poly.intersection(LineString([(u0 - 1, y), (u1 + 1, y)]))), key=lambda g: g.length, default=None)
            if line is None or line.length < 0.05:
                continue
            a = (line.bounds[0] + line.bounds[2]) / 2
            if y not in cuts:
                cuts[y] = slice_at(T, y)
            votes.append(tuple(bool(cuts[y].contains(Point(*((d + s_ * y + o) * m[[0, 2]] + a * u[[0, 2]])))) for o in (0.15, -0.15)))
        said = [v for v in votes if any(v)]
        if len(said) >= 2 and set(said) == {(True, False)}:
            # A parapet on top of such a wall may be wound right: that stretch stays.
            V = T.reshape(-1, 3)
            V = V[(np.abs(V @ m - d - s_ * V[:, 1]) < 1) & (V[:, 1] > v0) & (V[:, 1] < v1)]      # where the parapet's inner face begins and ends
            at, right = V @ u, []
            levels = np.unique(np.round(np.r_[shapely.get_coordinates(poly)[:, 1], V[:, 1]], 2))
            ends = np.unique(np.round(np.r_[np.linspace(u0, u1, max(1, round((u1 - u0) / 0.5)) + 1), shapely.get_coordinates(poly)[:, 0], at[(at > u0) & (at < u1)]], 2))
            stays = np.zeros(len(ends) - 1, bool)
            for lo, hi in zip(levels[:-1], levels[1:]):                # upwards; where the mesh is open a stretch goes with the one below it
                y = (lo + hi) / 2
                if hi - lo < 0.02:
                    continue
                if y not in cuts:
                    cuts[y] = slice_at(T, y)
                for k, a in enumerate((ends[:-1] + ends[1:]) / 2):
                    q = (d + s_ * y) * m[[0, 2]] + a * u[[0, 2]]
                    front, back = (bool(cuts[y].contains(Point(*(q + o * m[[0, 2]])))) for o in (0.15, -0.15))
                    stays[k] = back if front != back else stays[k]
                right += [box(ends[k], lo, ends[k + 1], hi) for k in np.where(stays)[0]]
            right = unary_union(right).buffer(0.01, join_style="mitre")
            out += [(p, pl) for p in polys(poly.intersection(right)) if p.area > 0.002]
            out += [(scale(p, -1, 1, origin=(0, 0)), (-u, -m, -d, -s_, -n)) for p in polys(poly.difference(right)) if p.area > 0.002]
            continue
        out.append((poly, pl))
    return out


def chains(walls):
    """Walls that continue each other (touching ends, under 25 degrees apart, overlapping in height) share one window
    grid, so windows run round a curved corner. Returns lists of (wall index, offset): a wall's along-coordinate plus its
    offset is the position along the chain."""
    ends = []
    for poly, (u, m, d, s_, _) in walls:
        u0, v0, u1, v1 = poly.bounds
        ends.append([(d + s_ * (v0 + v1) / 2) * m[[0, 2]] + a * u[[0, 2]] for a in (u0, u1)])
    nxt, prev = {}, {}
    if walls:
        E, bnd, M_ = np.array(ends), np.array([p.bounds for p, _ in walls]), np.array([pl[1] for _, pl in walls])
        free = np.ones(len(walls), bool)       # not yet the continuation of another wall
    for i in range(len(walls)):
        hi = np.minimum(bnd[i, 3], bnd[:, 3]) - np.maximum(bnd[i, 1], bnd[:, 1])
        ok = free & (hi > 2.0) & (np.linalg.norm(E[i, 1] - E[:, 0], axis=1) < 0.05) & (M_ @ M_[i] > math.cos(math.radians(25)))
        ok[i] = False
        if ok.any():
            nxt[i] = int(np.argmax(np.where(ok, hi, -np.inf)))
            free[nxt[i]] = False
        if i in nxt:
            prev[nxt[i]] = i
    out, seen = [], set()
    for i in sorted(range(len(walls)), key=lambda i: i in prev):      # chain starts first, then any closed ring
        if i in seen:
            continue
        chain, off, k = [], 0.0, i
        while k is not None and k not in seen:
            seen.add(k)
            u0, _, u1, _ = walls[k][0].bounds
            chain.append((k, off - u0))
            off += u1 - u0
            k = nxt.get(k)
        out.append(chain)
    return out


class Mesh:
    def __init__(self):
        self.p, self.n, self.uv, self.uv2, self.c = ([] for _ in range(5))

    def add(self, P, N, uv, uv2, rgba):
        # A needle thinner than the file's precision can turn over when stored; it covers nothing, so leave it out.
        Q = np.round(np.asarray(P, np.float32), 5).astype(float).reshape(-1, 3, 3)
        qn = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])
        L = np.linalg.norm(qn, axis=1)
        N = np.broadcast_to(N, (len(P), 3))
        keep = (L <= 1e-9) | (np.einsum("ij,ij->i", qn, N.reshape(-1, 3, 3).mean(1)) >= 0.99 * L)
        if not keep.all():
            k3 = np.repeat(keep, 3)
            P, N, uv = P[k3], N[k3], uv[k3]
        k = len(P)
        self.p.append(P); self.n.append(np.broadcast_to(N, (k, 3))); self.uv.append(uv)
        self.uv2.append(np.broadcast_to(uv2, (k, 2))); self.c.append(np.broadcast_to(rgba, (k, 4)))

    def tris(self):
        return sum(len(p) for p in self.p) // 3


def smooth(M, start, angle):
    """Round walls: the survey builds a cylinder from flat strips, and each strip had one normal, so every edge showed. At a point where
    strips meet at less than this angle (degrees) they share the mean normal and light runs over the edge. Only the pieces added since
    start = {surface: pieces before}. The outline stays the survey's polygon. COLOR.a = 1 tells the shader to take the wall pattern from UV."""
    parts = [(M[k], i) for k in ("ShellWall", "ShellGround", "ShellRoof") if k in M for i in range(start.get(k, 0), len(M[k].p)) if len(M[k].p[i])]
    if not parts:
        return
    T = np.concatenate([m.p[i] for m, i in parts]).reshape(-1, 3, 3).astype(float)
    own = np.concatenate([m.n[i] for m, i in parts]).reshape(-1, 3, 3)[:, 0].astype(float)
    lo, hi, out = T.min(1) - 0.02, T.max(1) + 0.02, np.repeat(own[:, None], 3, 1)
    limit = math.cos(math.radians(angle))
    for i, t in enumerate(T):
        for j, p in enumerate(t):
            near = np.flatnonzero(((p >= lo) & (p <= hi)).all(1) & (own @ own[i] > limit) & (np.abs(((p - T[:, 0]) * own).sum(1)) < 0.02))
            hits = [own[i]]
            for k in near:
                a = T[k]
                inside = all(np.cross(a[(e + 1) % 3] - a[e], p - a[e]) @ own[k] > -0.02 * np.linalg.norm(a[(e + 1) % 3] - a[e]) for e in range(3))
                if inside and all(own[k] @ h < 0.9995 for h in hits):
                    hits.append(own[k])
            n = np.sum(hits, 0)
            out[i, j] = n / np.linalg.norm(n)
    bent, at = (np.einsum("ijk,ik->ij", out, own) < 0.9999).any(1), 0
    for m, i in parts:
        k = len(m.p[i])
        m.n[i] = out[at:at + k // 3].reshape(-1, 3)
        c = np.array(m.c[i], float)
        c[np.repeat(bent[at:at + k // 3], 3), 3] = 1.0
        m.c[i], at = c, at + k // 3


def undersides(row, T, gf, nb):
    """What the survey leaves out: the underside of a part that hangs over the street or past the podium it stands on. Its walls simply end,
    and from the pavement one looks up into an empty building. At every height where walls end in the air this closes the plan that
    begins there, except where the survey has an underside, another building stands below, or the ground does."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    flat = np.abs(n[:, 1]) > 0.5 * np.linalg.norm(n, axis=1)               # facing up or down: the game draws both sides
    V, count, on = np.round(T, 2).tolist(), Counter(), {}
    for t in V:
        for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            if abs(t[a][1] - t[b][1]) < 0.03 and t[a] != t[b]:
                k = tuple(sorted((tuple(t[a]), tuple(t[b]))))
                count[k] += 1
                h = t[c][1] - t[a][1]
                on[k] = h > 0.03
    ends = [(p, q, on[p, q]) for (p, q), m in count.items() if m % 2]
    at = np.array([[[p[0], p[2]], [(p[0] + q[0]) / 2, (p[2] + q[2]) / 2], [q[0], q[2]]] for p, q, _ in ends]).reshape(-1, 2)
    g = np.asarray(gf.height(at[:, 0], at[:, 1]), float).reshape(-1, 3).min(1) if len(ends) else np.zeros(0)
    ends = [e for e, h in zip(ends, g) if not e[0][1] < h + 0.3]             # walls that end at the ground need nothing
    heights = []
    for e in sorted(ends, key=lambda e: e[0][1] + e[1][1]):
        if not heights or e[0][1] - heights[-1][-1][0][1] > 0.05:
            heights.append([e])
        else:
            heights[-1].append(e)
    todo = []
    for h in heights:                                                        # a wall above, and neither wall nor floor that goes on from its foot
        line = lambda up: shapely.union_all([LineString([(p[0], p[2]), (q[0], q[2])]) for p, q, above in h if above == up])
        free = line(True).difference(line(False).buffer(0.03))
        if free.length > 1:
            y = [v for p, q, above in h if above for v in (p[1], q[1])]
            todo.append((min(y), max(y), free))
    out = []
    for low, high, free in todo:
        above = [slice_at(T, high + d).buffer(0) for d in (0.06, 0.6, 1.2)]     # an uneven foot has no closed section right above it
        above = next(c for c in above if c.area >= 0.5 * max(v.area for v in above))
        begins = above.difference(slice_at(T, low - 0.06).buffer(0.01))
        near = T[flat & (np.abs(T[..., 1].mean(1) - low) < 0.3)]
        if len(near):
            begins = begins.difference(unary_union([Polygon(t[:, [0, 2]]).buffer(0.02) for t in near]))
        begins = begins.buffer(-0.03, join_style="mitre").buffer(0.03, join_style="mitre")
        for p in polys(begins):
            if p.area < 0.3 or free.intersection(p.buffer(0.1)).length < min(1, 0.2 * p.length):
                continue
            q = p.representative_point()
            ring = np.array(p.exterior.segmentize(2).coords)
            g = np.r_[np.asarray(gf.height(ring[:, 0], ring[:, 1]), float), np.asarray(gf.height(q.x, q.y), float)]
            if np.isfinite(g).any() and np.nanmin(g) > low - 1.5:             # below eye level nobody looks up into it
                continue
            for k in nb.tree.query(p, predicate="intersects"):
                bid, _, base, _ = nb.items[k]
                if bid != row["id"] and base < low - 0.5:
                    p = p.difference(max((slice_at(load(nb.rows[k])[0], low - d).buffer(0) for d in (0.1, 0.4, 1.0)), key=lambda s: s.area).buffer(-0.3))
            out += [np.c_[t[:, 0], np.full(3, low), t[:, 1]] for t in triangulate(p.simplify(0.1)) if len(t)]
    if not out:
        return np.zeros((0, 3, 3))
    out = np.array(out)
    n = np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0])
    out, n = out[np.abs(n[:, 1]) > 0.1], n[np.abs(n[:, 1]) > 0.1]            # no crumbs under 0.05 m2
    out[n[:, 1] > 0] = out[n[:, 1] > 0][:, ::-1]
    return out


def triangulate(poly):
    """Triangles of a polygon with holes, counter-clockwise in (u, v)."""
    out = []
    for p in polys(poly):
        for t in shapely.constrained_delaunay_triangles(p).geoms:
            q = np.array(t.exterior.coords)[:3]
            cr = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])
            if abs(cr) > 1e-7:
                out.append(q if cr > 0 else q[::-1])
    return np.array(out) if out else np.zeros((0, 3, 2))


def runs(cells):
    """Merge kept (column, storey) cells into few rectangles."""
    left, out = set(cells), []
    while left:
        i, j = min(left, key=lambda c: (c[1], c[0]))
        w = 1
        while (i + w, j) in left:
            w += 1
        h = 1
        while all((i + k, j + h) in left for k in range(w)):
            h += 1
        left -= {(i + a, j + b) for a in range(w) for b in range(h)}
        out.append((i, j, w, h))
    return out


HELD = 0.3       # a raised building with less of its plan on or among lower ones would float


class Neighbours:
    """Every surveyed building near the block, to tell party walls from open walls."""

    def __init__(self, block):
        _, i, j = block.split("_")
        self.items, self.rows, low = [], [], {}
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                f = BLOCKS / f"block_{int(i) + di}_{int(j) + dj}.json"
                if not f.exists():
                    continue
                for r in placements.manifest(f.stem)["buildings"]:
                    T, base = load(r)
                    top = T[:, :, 1].max()
                    self.items.append((r["id"], shape(r["footprint_geometry"]).buffer(0), base, main_roof(T, base, top)))
                    self.rows.append(r)
                    if top - base < 6:
                        low[len(self.items) - 1] = top
        # A low shed with a sloping roof hides what is behind it up to its top; a podium with a tower on it only up to its roof.
        for k, top in low.items():
            bid, g, base, roof = self.items[k]
            if not any(b > base + 1 and abs(b - roof) < 1.5 and h.intersects(g) for n, h, b, _ in self.items if n != bid):
                self.items[k] = (bid, g, base, top)
        self.tree = STRtree([g for _, g, _, _ in self.items])

    def held(self, bid):
        """Share of a raised building's plan that lower buildings hold or close in. A podium whose survey leaves a hole where the tower stands counts."""
        n = next(k for k, e in enumerate(self.items) if e[0] == bid)
        plan, base = self.items[n][1], self.items[n][2]
        under = [self.items[k][1].buffer(1) for k in self.tree.query(plan.buffer(2))
                 if k != n and self.items[k][2] < base - 0.5 and load(self.rows[k])[0][..., 1].max() > base - 3]
        return unary_union([Polygon(p.exterior) for p in polys(unary_union(under))]).intersection(plan).area / plan.area if under else 0.0

    def cover(self, bid, x, z, y):
        pt = Point(x, z)
        return any(self.items[k][0] != bid and self.items[k][2] - 1 < y < self.items[k][3]
                   for k in self.tree.query(pt, predicate="intersects"))


def style_for(height, podium, on_podium):
    if podium:
        return "podium"
    if on_podium or height > 45:
        return "punched"
    return "tenement"


def cut(a, b, y):
    a, b = (a, b) if tuple(a) < tuple(b) else (b, a)
    p = a + (b - a) * (y - a[1]) / (b[1] - a[1])
    return (round(float(p[0]), 3), round(float(p[2]), 3))


def slice_at(T, y):
    """Cross-section of the closed survey mesh at height y. Of the areas the walls enclose, one is solid if most of the wall
    round it (by length) faces outwards and open (a courtyard, a roof behind its parapet) if most of it faces inwards, so a
    few walls wound inside out do no harm."""
    d = T[:, :, 1] - y
    sel = (d.min(1) < 0) & (d.max(1) >= 0)
    segs, keep = [], []
    y = float(y)
    Ts = T[sel]
    for k, (t, s) in enumerate(zip(Ts.tolist(), d[sel].tolist())):
        # Cut each edge from its lower-sorted end, so two triangles sharing it give the very same point.
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (s[i] < 0) != (s[j] < 0):
                a, b = (t[i], t[j]) if t[i] < t[j] else (t[j], t[i])
                h, w = y - a[1], b[1] - a[1]
                pts.append((round(a[0] + (b[0] - a[0]) * h / w, 3), round(a[2] + (b[2] - a[2]) * h / w, 3)))
        if len(pts) == 2:
            segs.append(pts)
            keep.append(k)
    normals = np.cross(Ts[keep, 1] - Ts[keep, 0], Ts[keep, 2] - Ts[keep, 0])[:, [0, 2]] if keep else []
    if not segs:
        return Polygon()
    raw = shapely.set_precision(MultiLineString(segs), 0.02)                   # snap the survey's mm gaps shut
    try:
        lines = shapely.node(raw)
    except shapely.errors.GEOSException:                                       # noding by snap rounding always ends
        lines = shapely.unary_union(raw, grid_size=0.02)
    faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(lines)))
    P = np.array(segs, float)
    mid, length = P.mean(1), np.linalg.norm(P[:, 1] - P[:, 0], axis=1)
    N = np.array(normals)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    tree, solid = STRtree(shapely.points(mid)), []
    for f in faces:
        rim = shapely.LineString(f.exterior.coords)
        k = tree.query(rim, predicate="dwithin", distance=0.03)
        inwards = shapely.contains(Polygon(f.exterior), shapely.points(mid[k] + 0.05 * N[k]))
        if not len(k) or length[k][~inwards].sum() >= length[k][inwards].sum():
            solid.append(f)
    return unary_union(solid)


def convex_pieces(g, min_area=0.05):
    """Split a polygon into few convex pieces: constrained triangles, then merge neighbours while convex."""
    parts = [t for p in polys(g) for t in shapely.constrained_delaunay_triangles(p).geoms]
    B = np.array([p.bounds for p in parts]).reshape(-1, 4)
    uid, serial, failed = list(range(len(parts))), len(parts), set()

    def union(i, j):
        if (uid[i], uid[j]) in failed:
            return None
        if parts[i].intersection(parts[j]).length > 1e-6:
            u = parts[i].union(parts[j])
            if u.geom_type == "Polygon" and u.convex_hull.area - u.area < 1e-6:
                return u
        failed.add((uid[i], uid[j]))
        return None

    def near(k, lo, hi):
        o = B[lo:hi]
        return (np.flatnonzero((o[:, 0] <= B[k, 2]) & (o[:, 2] >= B[k, 0]) & (o[:, 1] <= B[k, 3]) & (o[:, 3] >= B[k, 1])) + lo).tolist()

    def merge(i, j, u):
        nonlocal B, serial
        parts[i], B[i], uid[i] = u, u.bounds, serial
        serial += 1
        del parts[j], uid[j]
        B = np.delete(B, j, 0)

    i = 0
    while i < len(parts):
        found = next(((j, u) for j in near(i, i + 1, len(parts)) if (u := union(i, j)) is not None), None)
        if found is None:
            i += 1
            continue
        merge(i, *found)
        while True:                              # only the new piece can make an earlier row merge
            back = next(((k, u) for k in near(i, 0, i) if (u := union(k, i)) is not None), None)
            if back is None:
                break
            merge(back[0], i, back[1])
            i = back[0]
    return [orient(p.simplify(0.001)) for p in parts if p.area > min_area]


def collision(gf, bid, T, fp, base, gmin, gmax, on_podium, open_round=False):
    """Convex pieces (ring, y0, y1) in world metres. Below 5.1 m above the pavement only the real cross-section
    between 0.5 and 5 m counts, and never on a level-0 carriageway; above it the full outline, so upper floors
    may overhang the street. open_round: people can walk everywhere the survey is open, not only on mapped pavement."""
    top = float(T[:, :, 1].max())
    x0, z0, x1, z1 = fp.bounds
    # The ground facts are nodes every 0.5 m at multiples of 0.5; each node's cell reaches 0.25 m, cleared here with 2 cm to spare.
    X, Z = np.meshgrid(np.arange(math.floor((x0 - 1) / 0.5) * 0.5, x1 + 1, 0.5), np.arange(math.floor((z0 - 1) / 0.5) * 0.5, z1 + 1, 0.5))
    X, Z = X.ravel(), Z.ravel()
    road = gf.cls(X, Z) == 1
    cw = unary_union(list(shapely.box(X[road] - 0.27, Z[road] - 0.27, X[road] + 0.27, Z[road] + 0.27))) if road.any() else Polygon()
    under = np.asarray(gf.height(X[road], Z[road]), float)[fp.buffer(0).intersects(shapely.points(X[road], Z[road])) if road.any() else []]
    over = float(np.nanmax(under)) if len(under) and not np.isnan(under).all() else -math.inf
    if on_podium:                                  # it may lean out over the road beside the podium
        return [(p, min(max(base, over + 5.1 + 0.05), top - 0.5), top) for p in convex_pieces(fp)]
    y_full = max(gmax, over) + 5.1 + 0.05
    body = unary_union([slice_at(T, y) for y in np.arange(gmin + 0.513, y_full - 0.1, 1.0)]).intersection(fp)
    if body.area < 0.6 * fp.area:                  # the survey mesh is open at street level here: use the outline
        body = fp
    body = body.difference(cw)
    low = []
    for p, y in passages(gf, T, body, fp.buffer(1) if open_round else ground_floors._street(fp.buffer(1), (1, 2, 6))):       # people walk under here
        if y < min(y_full - 0.1, top) - 0.1:
            low += [(c, y, min(y_full - 0.1, top)) for c in convex_pieces(p)]
        body = body.difference(p)
    for plan, y in ground_floors.ceilings(bid):    # a ground floor set back: open below the ceiling
        if y < min(y_full - 0.1, top) - 0.1:
            low += [(p, y, min(y_full - 0.1, top)) for p in convex_pieces(body.intersection(plan))]
        body = body.difference(plan)
    for p, foot, y in doorsteps(gf, T, body, ground_floors._street(fp.buffer(1), (1, 2, 6))):
        low += [(c, gmin - 0.3, h) for q, h in foot for c in convex_pieces(q)]
        if y < min(y_full - 0.1, top) - 0.1:
            low += [(c, y, min(y_full - 0.1, top)) for c in convex_pieces(p)]
        body = body.difference(p)
    low += [(p, gmin - 0.3, min(y_full - 0.1, top)) for p in convex_pieces(body)]
    return low + ([(p, y_full, top) for p in convex_pieces(fp)] if top > y_full + 0.1 else [])   # a building under 5.1 m has no upper part


@functools.cache
def elevated_roads():
    """[(outline, points of its lanes)] of the rebuilt elevated roads and their ramps (tools/city/highway)."""
    out = []
    for f in sorted((ROOT / "assets/city/highways").glob("*.json")):
        plan = json.loads(f.read_text())
        lanes = np.array([p for c in plan["climbs"] for p in c["line"]], float).reshape(-1, 3)
        out += [(Polygon(d).buffer(0), lanes) for d in plan["decks"] if len(lanes)]
    return out


def clear_roads(T, pieces):
    """The collision pieces without what stands in an elevated road where the survey has nothing: an outline is a guess, and there it would stop the bus in the open."""
    for deck, lanes in elevated_roads():
        out = []
        for ring, y0, y1 in pieces:
            p = ring if isinstance(ring, Polygon) else Polygon(ring)
            x = p.intersection(deck)
            y = float(lanes[np.hypot(lanes[:, 0] - x.centroid.x, lanes[:, 2] - x.centroid.y).argmin(), 1]) if x.area > 0.02 else 0.0
            if x.area > 0.02 and y0 < y + 5.1 and y1 > y + 0.3:
                x = x.difference(unary_union([slice_at(T, y + v) for v in np.arange(0.5, 5.1, 0.5)]).buffer(0.1))
                if x.area > 0.02:
                    out += [(c, y0, y1) for c in convex_pieces(p.difference(x))]
                    out += [(c, a, b) for c in convex_pieces(x) for a, b in ((y0, y - 0.5), (y + 5.1, y1)) if b - a > 0.1]
                    continue
            out.append((ring, y0, y1))
        pieces = out
    return pieces


def wall_lines(T, gf, h):
    """Where the walls T stand h above the ground, as lines in plan."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    T = T[np.abs(n[:, 1]) < 0.5 * np.linalg.norm(n, axis=1)]
    H = T[..., 1] - np.asarray(gf.height(T[..., 0].ravel(), T[..., 2].ravel()), float).reshape(-1, 3) - h
    out = []
    for t, v in zip(T, H):
        q = [(t[i] + v[i] / (v[i] - v[j]) * (t[j] - t[i]))[[0, 2]] for i, j in ((0, 1), (1, 2), (2, 0)) if (v[i] < 0) != (v[j] < 0) and np.isfinite(v[i] + v[j])]
        if len(q) == 2:
            out.append(LineString(q))
    return unary_union(out) if out else LineString()


def passages(gf, T, body, street, cell=4.0):
    """[(plan, height of the ceiling)] of the mapped street under upper floors where the survey is open at walking height."""
    clean = lambda g: unary_union([p for p in polys(shapely.set_precision(g.buffer(0), 0.001)) if p.area > 1e-4] or [Polygon()])      # sections and the street meet edge on edge
    body, street = clean(body), clean(street)
    near = clean(body.intersection(street.buffer(1.0)))
    if near.area < 0.3:
        return []
    cuts, found = {}, []

    def at(y):
        y = round(float(y), 1)
        if y not in cuts:
            cuts[y] = clean(slice_at(T, y))
        return cuts[y]
    x0, z0, x1, z1 = near.bounds
    todo = [(x, z, cell) for x in np.arange(x0, x1, cell) for z in np.arange(z0, z1, cell)]
    while todo:
        x, z, size = todo.pop()
        part = clean(near.intersection(box(x, z, x + size, z + size)))
        if part.area < 0.05:
            continue
        walked = clean(part.intersection(street))
        c = shapely.get_coordinates(walked if walked.area > 0.05 else part)      # the ground people stand on, not the water below a quay
        h = np.asarray(gf.height(c[:, 0], c[:, 1]), float)
        if np.isnan(h).all():
            continue
        lo, hi = np.nanmin(h), np.nanmax(h)
        if hi - lo > 0.3 and size > 1 or hi - lo > 1 and size > 0.5:      # a slope, a quay's edge: the low side must not hide what is open on the high side
            todo += [(x + i * size / 2, z + j * size / 2, size / 2) for i in (0, 1) for j in (0, 1)]
            continue
        lo = max(lo, hi - 0.3)                     # the edge itself: people stand on the high side
        free = clean(part.difference(unary_union([at(y) for y in np.arange(lo + 0.5, hi + 2.1, 0.4)]).buffer(0.02)))
        if free.area > 0.05:
            over = next((y for y in np.arange(hi + 2.1, hi + 9, 0.2) if at(y).intersection(free).area > 0.3 * free.area), math.inf)      # or nothing above it
            found.append((free, round(float(over), 1)))
    if not found:
        return []
    lines, out = wall_lines(T, gf, 1.3).buffer(0.12), []
    for p in polys(unary_union([f.buffer(0.01) for f, _ in found]).buffer(-0.1, join_style="mitre").buffer(0.1, join_style="mitre")):
        # Free on some side, or the survey mesh is only broken here and a wall that is seen would not stop anybody.
        if p.area > 0.3 and p.intersection(street).area > 0.1 and p.buffer(0.05).exterior.difference(lines).length > 0.8:
            q = clean(p.intersection(body))
            for f, y in sorted(found, key=lambda v: v[1]):       # each stretch under its own ceiling: a street climbs
                part = clean(q.intersection(f.buffer(0.02, join_style="mitre")))
                q = clean(q.difference(part))
                if part.area > 1e-3:
                    out.append((part, y))
            if not q.is_empty:                                   # a hairline left between two stretches
                out.append((q, max(v for f, v in found if f.distance(p) < 0.1)))
    return out


def doorsteps(gf, T, body, street):
    """[(plan, [(plan, top)], height of the ceiling)] of what passages() leaves on the mapped street although nothing stands there between 0.7
    and 2.1 m: steps at a door, a plinth, a strip under a low ledge. Steps stop people only as high as they are, not up to the canopy above."""
    clean = lambda g: unary_union([p for p in polys(shapely.set_precision(g.buffer(0), 0.001)) if p.area > 1e-4] or [Polygon()])
    near = clean(clean(body).intersection(clean(street)))
    if near.area < 0.3:
        return []
    cuts, found = {}, []

    def at(y):
        y = round(float(y), 1)
        if y not in cuts:
            cuts[y] = clean(slice_at(T, y))
        return cuts[y]
    x0, z0, x1, z1 = near.bounds
    for x in np.arange(x0, x1, 1.0):
        for z in np.arange(z0, z1, 1.0):
            part = clean(near.intersection(box(x, z, x + 1, z + 1)))
            if part.area < 0.02:
                continue
            c = shapely.get_coordinates(part)
            g = np.asarray(gf.height(c[:, 0], c[:, 1]), float)
            if np.isnan(g).all():
                continue
            g = float(np.nanmean(g))
            free = clean(part.difference(unary_union([at(g + v) for v in (0.7, 0.9, 1.3, 1.7, 2.1)]).buffer(0.02)))
            if free.area > 0.02:
                found.append((free, g))
    if not found:
        return []
    lines, out = wall_lines(T, gf, 1.3).buffer(0.12), []
    for p in polys(unary_union([f.buffer(0.01) for f, _ in found]).buffer(-0.1, join_style="mitre").buffer(0.1, join_style="mitre")):
        if p.area < 0.3 or p.buffer(0.05).exterior.difference(lines).length < 0.8:      # closed all round: only a broken mesh
            continue
        q, g = clean(p.intersection(body)), float(np.mean([v for f, v in found if f.distance(p) < 0.1]))
        foot, low = [], q
        for v in (0.6, 0.4, 0.2):                  # the highest step first, each part once
            step = clean(low.intersection(at(g + v)))
            if step.area > 0.05:
                foot.append((step, round(g + v + 0.05, 2)))
                low = clean(low.difference(step))
        over = next((y for y in np.arange(g + 2.1, g + 9, 0.2) if at(y).intersection(q).area > 0.3 * q.area), math.inf)
        out.append((q, foot, round(float(over), 1)))
    return out


def foot_at(piece, a):
    """The lower edge of a wall piece at `a` along it."""
    hit = piece.intersection(LineString([(a, -1e3), (a, 1e3)]))
    return hit.bounds[1] if not hit.is_empty else np.nan


def walkway(piece, al, gz, base, street, bare):
    """Which columns of a street-storey piece people walk under: the survey has nothing below it although the building itself goes down
    further, and somewhere along the opening there is headroom over the mapped street (street[i]). The side of an arcade or of an
    overhanging floor crosses the pavement; carried down to the ground it would wall the pavement off (owner, 2026-12-23). With less headroom
    only what hangs free counts (bare[i]: nothing solid beside it at walking height): a sign, a canopy, the side of an outdoor stair."""
    n = len(al) - 1
    e = [min(0.004, (al[i + 1] - al[i]) / 3) for i in range(n)]      # just inside the column, clear of a jamb that leans a millimetre (as in skirt)
    feet = np.array([(foot_at(piece, al[i] + e[i]), foot_at(piece, al[i + 1] - e[i])) for i in range(n)]).reshape(-1, 2)
    foot, high = feet.min(1), np.nan_to_num(feet.max(1) - np.maximum(gz[:-1], gz[1:]), nan=-1.0)
    room = foot - np.maximum(gz[:-1], gz[1:])
    up = np.nan_to_num(np.minimum(room, foot - base), nan=-1.0) > RAISED
    out = np.zeros(n, bool)
    i = 0
    while i < n:
        j = i
        while j < n and up[j]:
            j += 1
        out[i:j] = np.any(high[i:j] > WALK_UNDER) and any(street[i:j])      # the whole opening, also where a slope or a stair above leaves less room
        i = j + 1
    return out | (np.asarray(street, bool) & np.asarray(bare, bool) & (np.nan_to_num(room, nan=-1.0) > OPEN_FOOT) & (np.nan_to_num(foot, nan=-1e3) - base > RAISED))


def skirt(piece, al, gz, base, road, under):
    """The wall carried from the lower edge of a street-storey piece down to 0.5 m below the ground, column by column,
    so a sloping edge or sloping street leaves no gap and no wall the survey does not have. Never more than CARRY m,
    never over a carriageway (road[i]: the wall stands more than 0.3 m inside it: that overhang is as surveyed), and
    not where another wall of the building already stands below the piece (under(i, y))."""
    gz = np.where(np.isnan(gz), base, gz)
    quads = []
    for i in range(len(al) - 1):
        e = min(0.004, (al[i + 1] - al[i]) / 3)              # just inside the column: the edge steps at a door jamb, which may lean a millimetre
        t0, t1 = foot_at(piece, al[i] + e), foot_at(piece, al[i + 1] - e)
        if np.isnan(t0) or np.isnan(t1) or min(t0 - gz[i], t1 - gz[i + 1]) > CARRY or road[i] or road[i + 1] or under(i, min(t0, t1) - 0.3):
            continue
        if abs(t1 - t0) > 2 * (al[i + 1] - al[i]) and max(t0 - gz[i], t1 - gz[i + 1]) > OPEN_FOOT:
            continue                                         # far steeper than any street: a pillar that widens upwards, open beside its foot
        b0, b1 = min(gz[i], t0) - 0.5, min(gz[i + 1], t1) - 0.5
        quads.append(Polygon([(al[i], b0), (al[i + 1], b1), (al[i + 1], t1 + 0.02), (al[i], t0 + 0.02)]).buffer(0))
    return unary_union(quads).simplify(0.03) if quads else Polygon()


def storeys(roof, ground, st, ground_h):
    """(top of the street storey, number of upper storeys); every storey is 2.6-5.5 m high."""
    h = roof - ground
    if h - ground_h < MIN_STOREY:                  # too low for a shop storey plus a floor above
        if h < 2 * MIN_STOREY:
            return roof, 0                         # one storey
        ground_h = h / 2                           # two low storeys
    rest = roof - ground - ground_h
    n = max(1, round(rest / st["floor"]))
    n = max(min(n, int(rest // MIN_STOREY)), math.ceil(rest / MAX_STOREY))
    return ground + ground_h, n


class Curtain:
    """One glass face of a building, from "curtain" in its rules: {"look": a wall of assets/city/curtain_walls.json, "axis_deg", "face": the face
    looks n, e, s or w in a model turned by axis_deg (each face may have its own: a face cut at 45 degrees gets its own axis_deg), "box": [from, to,
    bottom, top] of the part of the building's outline it covers, seen square on from that side, "at": [along, up] of one crossing of two bars,
    "bars": [{"from": [along, up], "to": [along, up], "width"}] the broad metal members (corner posts, diagonals, edges), "patches": [{"box": [from,
    to, bottom, top], "colour", "material"}] other parts in the glass (louvres)}. All numbers as elevation.py shows them, heights upright also on a
    sloping face. "panes": [[from, to, bottom, top]] for windows of this glass in a plain wall: all the rest is frame, and the grid starts anew at
    the lower corner of each. Optional: "frame_colour", "frame_material", "depth": [from, to] if two faces look the same way."""

    def __init__(self, row, e, base):
        self.e, self.base, self.zones = e, base, Zones(row, e, base)
        self.look, self.along = CURTAINS[e["look"]], 0 if e["face"] in "ns" else 1
        self.out = np.array({"n": [0, 1], "s": [0, -1], "e": [1, 0], "w": [-1, 0]}[e["face"]], float)
        self.hits = 0
        lines = [LineString([b["from"], b["to"]]).buffer(b["width"] / 2, cap_style="square") for b in e.get("bars", [])]
        patches = [(box(p["box"][0], p["box"][2], p["box"][1], p["box"][3]), p["colour"], p["material"]) for p in e.get("patches", [])]
        self.panes = [(box(p[0], p[2], p[1], p[3]), (p[0], p[2])) for p in e.get("panes", [])]
        frame = box(-1e4, -1e4, 1e4, 1e4) if self.panes else unary_union(lines)
        frame = frame.difference(unary_union([g for g, *_ in patches + self.panes]))
        if self.panes:
            holes = unary_union([g for g, _ in self.panes])
            patches = [(g.difference(holes), c, m) for g, c, m in patches]
        self.parts = patches + [(frame, e.get("frame_colour", self.look["frame_colour"]), e.get("frame_material", self.look["frame_material"]))]

    def holds(self, p, normal):
        n = self.zones.turn(np.asarray(normal, float))
        flat = np.linalg.norm(n[:2])
        if flat < 0.2 or n[:2] @ self.out < 0.92 * flat:
            return False
        q, b = self.zones.turn(np.asarray(p, float) - self.zones.o), self.e["box"]
        lo, hi = self.e.get("depth", [-1e9, 1e9])
        return b[0] <= q[self.along] <= b[1] and b[2] <= q[2] <= b[3] and lo <= q[1 - self.along] <= hi

    def cut(self, poly, o, u, w):
        """A piece of the face, in metres along u and w from the world point o: its parts as (triangles in the world, normal, metres on the grid,
        colour and material, or None for the glass)."""
        z, k = self.zones, self.along
        q, du, dw = z.turn(o - z.o), z.turn(u), z.turn(w)
        A = np.array([[du[k], dw[k]], [du[2], dw[2]]])            # (along u, along w) to (along, up)
        I = np.linalg.inv(A)
        off = -I @ np.array([q[k], q[2]])
        here = lambda g: shapely.affinity.affine_transform(g, [I[0, 0], I[0, 1], I[1, 0], I[1, 1], off[0], off[1]])
        n, left = np.cross(u, w), poly
        n = n / np.linalg.norm(n)
        self.hits += 1
        glass = [(g, None, at) for g, at in self.panes] or [(None, None, self.e.get("at", [0, 0]))]
        for g, colour, material in self.parts + glass:
            at = material if colour is None else (0, 0)
            g = left if g is None else poly.intersection(here(g))
            if colour is not None:
                left = left.difference(g)
            t = triangulate(g).reshape(-1, 2)
            if len(t):
                up = np.c_[t @ A[0] + q[k] - at[0], t @ A[1] + q[2] - at[1]]      # rows by height, so they meet round the corners; panes get longer on a slope
                yield o + t[:, :1] * u + t[:, 1:] * w, n, up, None if colour is None else (colour, material)


def panels(marks, walls, zones, base, bid):
    """The "TODO: ..." panels of a building: corners, normal, metres on the panel, its number and size, colour (Zones, "marks")."""
    for mark in marks:
        kind, colour = MARKS[mark["kind"]]
        side, along = mark["face"], 0 if mark["face"] in "ns" else 1
        name = f"{bid}: the mark \"{mark['kind']}\" {mark.get('box') or mark['at']} on side {side}"
        planes = []
        for poly, (u, m, d, s_, _) in walls:
            n = zones.turn(m)
            if side == (("e" if n[0] > 0 else "w") if abs(n[0]) > abs(n[1]) else ("n" if n[1] > 0 else "s")):
                planes.append((poly.buffer(0.02), poly, u, m, d, s_))

        def outermost(a, y):                     # the wall one sees at this point: how far out it is, the point, the wall
            best = None
            for grown, poly, u, m, d, s_ in planes:
                x = (a - zones.turn((d + s_ * (y + base)) * m - zones.o)[along]) / zones.turn(u)[along]
                if grown.contains(Point(x, y + base)):
                    q = x * u + (d + s_ * (y + base)) * m
                    out = zones.turn(q - zones.o)[1 - along] * (1 if side in "ne" else -1)
                    if best is None or out > best[0]:
                        best = (out, q, (poly, u, m, d))
            return best

        def straight(run):                       # no point more than 0.25 m off the line between the ends
            p, u = run[0][1], run[-1][1] - run[0][1]
            off = np.cross(np.array([h[1] - p for h in run]), u / max(np.linalg.norm(u), 1e-9))
            return np.linalg.norm(off, axis=1).max() < 0.25

        if "at" in mark:                         # the whole piece of wall
            hit = outermost(*mark["at"])
            if hit:
                poly, u, m, d = hit[2]
                x0, lo, x1, hi = poly.bounds
                p, q = x0 * u + d * m, x1 * u + d * m
        else:
            # Only as wide as its own wall can be seen: a panel never runs behind a pillar, round a corner or across an opening.
            a0, a1, lo, hi = mark["box"]
            run, hit, last = [], [], None
            for a in np.linspace(a0, a1, max(3, int((a1 - a0) / 0.1))):
                h = outermost(a, (lo + hi) / 2)
                if h and last and abs(h[0] - last[0]) < 0.12 and straight([*run, h]):       # still the same wall, or a slightly bent one
                    run.append(h)
                else:
                    run = [h] if h else []
                hit, last = max(hit, run, key=len), h
            if len(hit) > 1:
                p, q, m = hit[0][1], hit[-1][1], hit[0][2][2]
                if np.linalg.norm(q - p) < 0.9 * (a1 - a0):
                    print(f"  {name} is only {np.linalg.norm(q - p):.1f} of {a1 - a0:.1f} m wide: its wall ends there")
                u = (q - p) / np.linalg.norm(q - p)
                m = np.array([-u[2], 0.0, u[0]]) * np.sign(np.array([-u[2], 0.0, u[0]]) @ m)
                if np.cross(u, [0, 1, 0]) @ m < 0:                                    # read from the left
                    p, q, u = q, p, -u
                lift = max((h[1] - p) @ m for h in hit) * m                          # clear of a wall that bulges
                p, q = p + lift, q + lift
            else:
                hit = None
            lo, hi = lo + base, hi + base
        if not hit:
            print(f"  {name}: no wall there")
            continue
        w, h = float(np.linalg.norm(q - p)), hi - lo
        assert w < STEP_ID, f"{name} is wider than {STEP_ID} m"
        uv = np.array([[0, 0], [w, 0], [w, h], [0, 0], [w, h], [0, h]], float)
        corners = p + uv[:, :1] * (q - p) / w + np.c_[np.zeros(6), lo + uv[:, 1], np.zeros(6)] + 0.04 * m
        yield corners, m, uv, [STEP_ID * kind + w, h], colour


def build(block: str, out_dir: Path):
    man = placements.manifest(block)
    rf = RULES / f"{block}.json"
    rules = json.loads(rf.read_text())["buildings"] if rf.exists() else {}
    centre = np.array(man["center"], float)
    gf, nb = GroundFacts(), Neighbours(block)
    fp = {r["id"]: shape(r["footprint_geometry"]).buffer(0) for r in man["buildings"]}
    M = defaultdict(Mesh)
    facts, sockets, solids = [], [], []

    for r in man["buildings"]:
        bid = r["id"]
        T, base = load(r)
        top = float(T[:, :, 1].max())
        ov = rules.get(bid, {})
        ring = fp[bid].buffer(0.5).exterior if fp[bid].geom_type == "Polygon" else fp[bid].convex_hull.buffer(0.5).exterior
        pts = [ring.interpolate(t, normalized=True) for t in np.linspace(0, 1, max(24, int(ring.length)), endpoint=False)]
        gh = np.asarray(gf.height([p.x for p in pts], [p.y for p in pts]), float)
        gmin, gmax = float(np.nanmin(gh)), float(np.nanmax(gh))
        on_podium = base > gmax + 2.5 or (base > gmax + 1.5 and any(       # or above head height, standing on a roof that holds it
            i != bid and b < base - 1 and abs(h - base) < 0.3 and g.intersection(fp[bid]).area > 0.9 * fp[bid].area for i, g, b, h in nb.items))
        carries = [i for i, g, b, _ in nb.items if i != bid and b > base + 5 and g.intersection(fp[bid]).area > 0.5 * g.area]
        roof = float(ov.get("roof", main_roof(T, base, top)))
        style = ov.get("style") or style_for(top - base, bool(carries), on_podium)
        st = {**STYLES[style], **({"floor": ov["storey"]} if "storey" in ov else {})}
        sd = seed_of(bid)
        wall = ov.get("wall") or PALETTE[style][sd % len(PALETTE[style])]
        seed = 0.05 + 0.9 * (sd % 997) / 997
        before = {k: len(m.p) for k, m in M.items()}
        wall_c = np.r_[srgb(wall), seed]
        ground_c = np.r_[srgb(ov.get("ground", "#8f8b84")), seed]
        wall_m = MATERIALS[ov.get("material", "plain")]
        ground_m = MATERIALS[ov.get("ground_material", ov.get("material", "plain"))]
        # The street storey ends one shop height above the highest pavement around the building.
        g_top, floors = storeys(roof, base if on_podium else gmax, st, 0.0 if on_podium else
                                float(ov.get("ground_h", 4.6 if roof - gmax > 9 else 3.6)))
        if "floors" in ov:
            floors = int(ov["floors"])
        fh = (roof - g_top) / floors if floors else roof - g_top
        reworked = ground_floors.data()["buildings"].get(bid, {})
        joints = [] if reworked.get("move") or reworked.get("cut") else None
        fresh = None
        if joints is not None:
            corners = lambda tris: [tuple(sorted(map(tuple, t))) for t in np.round(tris, 3).tolist()]
            surveyed = set(corners(load(r, raw=True)[0]))
            fresh = np.array([t not in surveyed for t in corners(T)])
        walls, rest = facets(T, joints, fresh, bool(ov.get("exact")))
        walls = outward(walls, T)
        if ov.get("exact"):
            walls = flatten(walls)
        zones = Zones(r, ov, base)
        curtains = [Curtain(r, e, base) for e in ov.get("curtain", [])]
        east = np.array([zones.c, 0.0, -zones.s])            # the model's x axis in the world
        walls = divide(walls, [base + z for z in ov.get("cuts", [])], [(zones.o + x * east, east, base + z) for x, z in ov.get("cuts_x", [])])
        walls = zones.clip(walls)
        nwin = 0

        boxes, wide = [p.bounds for p, _ in walls], {}

        def widened(j):
            if j not in wide:
                wide[j] = walls[j][0].buffer(0.05)
                shapely.prepare(wide[j])
            return wide[j]

        def below(k, xz, y):
            """Another wall of this building stands at plan point xz at height y (within 15 cm of its plane)."""
            for j, (pj, (uj, mj, dj, sj, _)) in enumerate(walls):
                a = xz[0] * uj[0] + xz[1] * uj[2]
                b = boxes[j]
                if j != k and b[0] - 0.05 <= a <= b[2] + 0.05 and b[1] - 0.05 <= y <= b[3] + 0.05 \
                        and abs(xz[0] * mj[0] + xz[1] * mj[2] - (dj + sj * y)) < 0.15 and widened(j).contains(Point(a, y)):
                    return True
            return False

        def behind(k, xz, m, y, reach=SIDE_LINE):
            """Another wall of this building, facing the same way, stands 0.3 m to reach behind plan point xz at height y."""
            for j, (pj, (uj, mj, dj, sj, _)) in enumerate(walls):
                c = mj @ m
                b = boxes[j]
                if j == k or c < 0.7 or not b[1] <= y <= b[3]:
                    continue
                o = (xz[0] * mj[0] + xz[1] * mj[2] - (dj + sj * y)) / c        # along the look back from xz to the wall's plane
                a = (xz[0] - o * m[0]) * uj[0] + (xz[1] - o * m[2]) * uj[2]
                if 0.3 <= o <= reach and b[0] - 0.05 <= a <= b[2] + 0.05 and widened(j).contains(Point(a, y)):
                    return True
            return False

        plans = {}

        def hangs(xz, m, y):
            """Nothing of the building is solid within 0.3 m of plan point xz at walking height over the ground y."""
            y = round(float(y) + 1.3, 1)
            if y not in plans:
                plans[y] = slice_at(T, y).buffer(0)
            return plans[y].area > 5 and not any(plans[y].contains(Point(*(xz + o * m[[0, 2]]))) for o in (-0.3, 0.3))

        def emit(mat, tri2, pl, uvf, uv2, rgba):
            if not len(tri2):
                return
            (u, m, d, s_, n3), q = pl, tri2.reshape(-1, 2)
            P = q[:, :1] * u + np.c_[np.zeros(len(q)), q[:, 1], np.zeros(len(q))] + (d + s_ * q[:, 1:]) * m
            # glTF front faces are counter-clockwise; (along, up) already is, seen from outside.
            M[mat].add(P - centre, n3, uvf(q), uv2, rgba)

        # Window cells per chain of walls; each run is then cut into one flat rectangle per wall it crosses.
        grid = defaultdict(list)

        def zone_of(k):
            """The zone that holds the middle of wall k."""
            poly, (u, m, d, s_, _) = walls[k]
            c = poly.representative_point()
            return zones.of(c.x * u + np.array([0, c.y, 0]) + (d + s_ * c.y) * m, m) if zones.zones else None

        def whole(k, zone):
            """The outline, in wall k's own axes, of the window it is part of: the survey often splits one into pieces a few mm apart."""
            u, m = walls[k][1][:2]
            flat = lambda j: translate(walls[j][0], (walls[j][1][2] * walls[j][1][1]) @ u) if j != k else walls[k][0]
            near = [j for j in range(len(walls)) if j == k or (walls[j][1][1] @ m > 0.99 and zone_of(j) is zone and abs(walls[j][1][2] - walls[k][1][2]) < 0.4)]
            group, grew = walls[k][0].buffer(0.05), True
            left = {j: flat(j).buffer(0.05) for j in near if j != k}
            while grew:
                grew = False
                for j in [j for j, g in left.items() if g.intersects(group)]:
                    group, grew = group.union(left.pop(j)), True
            return group.buffer(-0.05).bounds

        def looks(chain):
            """The chain cut where the window look changes, each part with its style (None: no windows) and its own storeys or None."""
            if not any("look" in z or "windows" in z for z in zones.zones):
                return [(chain, style, None)]
            parts = []
            for k, off in chain:
                z = zone_of(k)
                key = z if z and ("look" in z or "windows" in z) else None
                if not parts or parts[-1][0] is not key:
                    parts.append((key, []))
                parts[-1][1].append((k, off))
            return [(c, style, None) if z is None else (c, z.get("look", style) if z.get("windows", True) else None, z if "look" in z else None) for z, c in parts]

        glazed = [None] * len(walls)
        for k, (poly, (u, m, d, s_, _)) in enumerate(walls if curtains else []):
            c = poly.representative_point()
            glazed[k] = next((c_ for c_ in curtains if c_.holds(c.x * u + np.array([0, c.y, 0]) + (d + s_ * c.y) * m, m)), None)

        def side(k):
            """The measured windows that hold for wall k; None if its side was not measured."""
            if glazed[k]:
                return []
            if not ov.get("measured"):
                return None
            poly, (u, m, *_) = walls[k]
            n, v0, v1 = zones.turn(m), poly.bounds[1] - base, poly.bounds[3] - base
            f = ("e" if n[0] > 0 else "w") if abs(n[0]) > abs(n[1]) else ("n" if n[1] > 0 else "s")
            found = [e for e in ov["measured"] if e["face"] == f and min(v1, e.get("up", [-99, 999])[1]) - max(v0, e.get("up", [-99, 999])[0]) > min(0.5, 0.5 * (v1 - v0))]
            return found or None

        def unmeasured(chain):
            part = []
            for k, off in chain:
                if side(k) is None:
                    part.append((k, off))
                elif part:
                    yield part
                    part = []
            if part:
                yield part

        placed, asked = defaultdict(float), {}
        for k, (poly, pl) in enumerate(walls):
            for e in side(k) or []:
                u, m, d = pl[:3]
                along = 0 if e["face"] in "ns" else 1
                t, at0 = zones.turn(u)[along], zones.turn(d * m - zones.o)[along]
                ox0, ox1, oy0, _ = LOOKS[e["look"]]["opening"] if e["look"] in LOOKS else (0.03, 0.97, 0.06, 0.94)
                h = e["storey"]
                first = base + e["sill"] - oy0 * h                       # lower edge of the cell with that sill
                x0, v0, x1, v1 = poly.bounds
                lo = max(v0, g_top - 0.3 if not on_podium else v0, base + e.get("up", [-99, 999])[0])
                hi = min(v1, roof + 0.3, base + e.get("up", [-99, 999])[1])          # none on roof boxes
                j0, j1 = math.floor((lo - first) / h), math.ceil((hi - first) / h)
                fat = poly.buffer(0.04, join_style="mitre")
                for c, col in enumerate(e["cols"]):
                    n = max(1, round((col[1] - col[0]) / STYLES[e["look"]]["bay"]))
                    cw = (col[1] - col[0]) / (n - ox0 - (1 - ox1))
                    p, q = sorted((v - at0) / t for v in (col[0] - ox0 * cw, col[1] + (1 - ox1) * cw))
                    a, b = max(p, x0), min(q, x1)
                    if b - a < 0.05:
                        continue
                    row, part = [], []
                    for j in range(j0, j1):
                        # Where a ledge or a step in the wall cuts the cell, it may lose wall below the sill or above the head, never glass.
                        y, y1 = first + j * h, first + (j + 1) * h
                        sill, head = y + oy0 * h, y + (LOOKS[e["look"]]["opening"][3] if e["look"] in LOOKS else 0.94) * h
                        if sill < lo - 0.02 or head > hi + 0.02:
                            continue
                        fits = next((q for q in ((y, y1), (sill - 0.02, y1), (y, head + 0.02), (sill - 0.02, head + 0.02)) if fat.contains(box(a, max(q[0], v0), b, min(q[1], v1)))), None)
                        if fits is None:
                            continue
                        wx, wz = (d + pl[3] * (y + y1) / 2 + 0.9) * m[[0, 2]] + (a + b) / 2 * u[[0, 2]]
                        if nb.cover(bid, wx, wz, (y + y1) / 2):
                            continue
                        if fits == (y, y1):
                            row.append(j)
                        else:
                            part.append((j, *fits))
                    runs_ = []
                    for j in row:
                        if runs_ and runs_[-1][1] == j:
                            runs_[-1][1] = j + 1
                        else:
                            runs_.append([j, j + 1])
                    for r0, r1, y, y1 in [(r0, r1, first + r0 * h, first + r1 * h) for r0, r1 in runs_] + [(j, j + 1, y, y1) for j, y, y1 in part]:
                        grid[k].append((a, max(y, v0), b, min(y1, v1), -p, cw, first + r0 * h, h, e["look"]))
                        placed[(id(e), c)] += (r1 - r0) * (b - a) / (q - p)
                        nwin += (r1 - r0) * n
        for e in ov.get("measured", []):
            for c, col in enumerate(e["cols"]):
                if not placed[(id(e), c)]:
                    print(f"  {bid}: no wall takes the measured window {col} on side {e['face']}")

        for chain, look, own in (x for c in chains(walls) for part in unmeasured(c) for x in looks(part)):
            if look is None:
                continue
            st = {**STYLES[look], **({"floor": ov["storey"]} if "storey" in ov and look == style else {})}
            U = unary_union([translate(walls[k][0], off) for k, off in chain])
            u0, v0, u1, v1 = U.bounds
            if not (u1 - u0 >= MIN_WALL_W and v1 - max(v0, g_top) >= MIN_BAND and ov.get("windows", True)):
                continue
            bays = max(1, round((u1 - u0 - 2 * EDGE) / st["bay"]))
            bw = (u1 - u0 - 2 * EDGE) / bays
            fat = U.buffer(STEP)
            shapely.prepare(fat)
            # The building-wide storey grid first; a wall that is itself one storey high (the survey cuts slab-and-band
            # facades into such strips) gets one row fitted to its own bottom and top instead.
            band = MIN_BAND <= v1 - v0 <= MAX_STOREY and v0 >= g_top - 0.3
            low_y = max(v0, g_top) if own else 0.0
            rows = max(1, round((v1 - low_y) / st["floor"]))
            for y_ref, h_row, n_rows in [(low_y, (v1 - low_y) / rows, rows)] if own else ([(g_top, fh, floors)] if floors else []) + ([(v0, v1 - v0, 1)] if band else []):
                cells = []
                for j in range(n_rows):
                    y0 = y_ref + j * h_row
                    if y0 + h_row < v0 or y0 > v1:
                        continue
                    for i in range(bays):
                        a = u0 + EDGE + i * bw
                        if not fat.contains(box(a, y0, a + bw, y0 + h_row)):
                            continue
                        k, off = next(((k, off) for k, off in chain if walls[k][0].bounds[0] + off <= a + bw / 2 <= walls[k][0].bounds[2] + off), (None, 0))
                        if k is None:
                            continue
                        wu, wm, wd, ws, _ = walls[k][1]
                        x, z = (wd + ws * g_top + 0.9) * wm[[0, 2]] + (a + bw / 2 - off) * wu[[0, 2]]
                        if not nb.cover(bid, x, z, y0 + h_row / 2):
                            cells.append((i, j))
                nwin += len(cells)
                for i, j, w, h in runs(cells):
                    a, t = u0 + EDGE + i * bw, y_ref + (j + h) * h_row
                    t = v1 if abs(t - v1) < 0.03 else t   # no sliver of wall between a window and the parapet
                    for k, off in chain:
                        x0, x1 = max(a, walls[k][0].bounds[0] + off), min(a + w * bw, walls[k][0].bounds[2] + off)
                        if x1 - x0 > 1e-3:
                            grid[k].append((x0 - off, y_ref + j * h_row, x1 - off, t, off - u0 - EDGE, bw, y_ref, h_row, look))
                if cells:
                    break

        mapped = ground_floors._street(fp[bid].buffer(2), (1, 2, 6))
        shapely.prepare(mapped)
        opened = [(strip.buffer(-0.06), c) for strip, c in ground_floors.ceilings(bid)]
        for k, (poly, pl) in enumerate(walls):
            u, m, d = pl[:3]
            u0, v0, u1, v1 = poly.bounds
            at = lambda a, o, y=g_top: (d + pl[3] * y + o) * m[[0, 2]] + a * u[[0, 2]]
            low = not on_podium and v0 < g_top - 0.3 and not (bid in no_podium() and u1 - u0 < 1.5)      # nor on the slats of a round column
            zone = zone_of(k)
            wall_z, ground_z = (np.r_[srgb(zone["colour"]), seed],) * 2 if zone else (wall_c, ground_c)
            mat_w, mat_g = (MATERIALS[zone["material"]],) * 2 if zone and "material" in zone else (wall_m, ground_m)
            mw, mg = STEP_ID * mat_w, STEP_ID * mat_g
            street = box(u0 - 1, v0 - 1, u1 + 1, g_top) if low else Polygon()
            upper = poly.difference(street)
            wins = []
            for x0, y, x1, t, shift, bw, y_ref, h_row, look in grid[k]:
                wins.append(box(x0, y, x1, t))
                q = np.array([[x0, y], [x1, y], [x1, t], [x0, y], [x1, t], [x0, t]])
                emit(window(look)[0], q[None].reshape(-1, 3, 2), pl,
                     lambda q, c=shift, bw=bw, y_ref=y_ref, h_row=h_row: np.c_[(q[:, 0] + c) / bw, (q[:, 1] - y_ref) / h_row + round(y_ref)],
                     [bw + mw, h_row + window(look)[1]], wall_z)
            plain = upper.difference(unary_union(wins)) if wins else upper
            metric = lambda q: q.copy()
            size = [0.0, 0.0]
            if zone and "at" in zone:
                size = zone.get("arch", size)
                metric = lambda q, u=u, m=m, d=d, s=pl[3], z=zone: zones.local(z, q[:, :1] * u + np.c_[np.zeros(len(q)), q[:, 1], np.zeros(len(q))] + (d + s * q[:, 1:]) * m, m)
            glass = zone.get("glass") if zone else None
            if glass and "at" in glass:
                along = 0 if abs(zones.turn(u)[0]) > 0.7 else 1
                def place(q, y):       # the model's metres to this wall's own axes
                    t = zones.turn(u)[along]
                    return (q - zones.turn(d * m - zones.o)[along]) / t, y + base
                for a, b, lo, hi in glass["at"]:
                    (p0, q0), (p1, q1) = place(a, lo), place(b, hi)
                    w = box(min(p0, p1), q0, max(p0, p1), q1)
                    if not poly.buffer(0.02).covers(w):
                        raise SystemExit(f"{bid}: window {a, b, lo, hi} of '{zone['part']}' does not fit its wall")
                    x0, y0, x1, y1 = w.bounds
                    nx, ny = max(1, round((x1 - x0) / glass["bay"])), max(1, round((y1 - y0) / glass["row"]))
                    emit(window(glass["style"])[0], triangulate(w), pl, lambda q, x0=x0, y0=y0, cw=(x1 - x0) / nx, ch=(y1 - y0) / ny: np.c_[(q[:, 0] - x0) / cw, (q[:, 1] - y0) / ch],
                         [(x1 - x0) / nx + mw, (y1 - y0) / ny + window(glass["style"])[1]], wall_z)
                    plain, nwin = plain.difference(w), nwin + 1
                glass = None
                emit("ShellWall", triangulate(plain), pl, metric, [mw, 0], wall_z)
            elif glazed[k]:
                for Q, n, uv, part in glazed[k].cut(poly, d * m, u, np.array([0, 1, 0]) + pl[3] * m):
                    M["ShellWall" if part else "ShellGlass"].add(Q - centre, np.repeat(n[None], len(Q), 0), uv,
                                                                 [STEP_ID * MATERIALS[part[1]], 0] if part else [glazed[k].look["id"], 0], np.r_[srgb(part[0] if part else "#ffffff"), seed])
                nwin += 1
            elif glass:
                p0, q0, p1, q1 = whole(k, zone) if glass.get("join") else (u0, v0, u1, v1)
                cw, ch = ((hi - lo) / max(1, round((hi - lo) / size)) for lo, hi, size in ((p0, p1, glass["bay"]), (q0, q1, glass["row"])))
                emit(window(glass["style"])[0], triangulate(poly), pl, lambda q, cw=cw, ch=ch, a=p0, b=q0: np.c_[(q[:, 0] - a) / cw, (q[:, 1] - b) / ch], [cw + mw, ch + window(glass["style"])[1]], wall_z)
                nwin += 1
            else:
                emit("ShellWall", triangulate(plain), pl, metric, [mw + size[0], size[1]], wall_z)
            if low:
                g = poly.intersection(street)
                if not glass:
                    emit("ShellGround", triangulate(g), pl, metric, [mg + size[0], size[1]], ground_z)
                for q in polys(g):
                    a0, b0, a1, _ = q.bounds
                    # Ground beside this piece, 0.5 m out: where the street storey stands.
                    al = np.linspace(a0 + 1e-3, a1 - 1e-3, max(2, int((a1 - a0) / 0.5)))
                    jambs = [x for x, _ in shapely.get_coordinates(q) if a0 + 0.02 < x < a1 - 0.02]     # columns end where the lower edge turns
                    al = np.unique(np.r_[al[[all(abs(x - j) > 0.006 for j in jambs) for x in al]], jambs])     # exact: a column never reaches across a jamb
                    al = al[np.r_[True, np.diff(al) > 0.005]]
                    gz = np.asarray(gf.height(*np.array([at(a, 0.5) for a in al]).T), float)
                    if np.isnan(gz).all():
                        gz = np.full(len(al), base)
                    mids = np.array([at((a + b) / 2, 0) for a, b in zip(al[:-1], al[1:])]).reshape(-1, 2)
                    street_at = shapely.contains_xy(mapped, mids[:, 0], mids[:, 1])
                    walk = walkway(q, al, gz, base, street_at, [s and hangs(xz, m, y) for s, xz, y in zip(street_at, mids, np.maximum(gz[:-1], gz[1:]))])
                    if q.area >= 1.0 and a1 - a0 >= 0.3:     # narrow facets of a curved front merge into one side; merge_sockets drops sides under 1 m
                        # A shop front stands where the street within reach in front is no more than STAND below its foot (a ramp or steps
                        # may rise towards it beyond the 0.5 m the skirt looks at).
                        far = [float(np.ravel(gf.height(*at(a, o)))[0]) for a in al for o in np.arange(0.5, STREET_REACH + 0.1, 0.5)
                               if int(gf.cls(*at(a, o))[0]) in (1, 2, 6, 7)]
                        if b0 < np.nanmax(gz) + STAND or (far and b0 < max(far) + STAND - 0.1):
                            # A plinth or kerb wall (nowhere 1 m above the ground at its foot) is a side only where a wall stands behind it.
                            plinth = poly.bounds[3] <= np.nanmax(gz) + PLINTH
                            # No shop stands across a walkway: only where the shop wall runs behind the opening does the side go on.
                            across = [walk[i] and not behind(k, at((al[i] + al[i + 1]) / 2, 0), m, max(gz[i], gz[i + 1]) + 1.0, ARCADE) for i in range(len(walk))]
                            ends = [0] + [i for i in range(1, len(across)) if across[i] != across[i - 1]] + [len(across)]
                            for e0, e1 in zip(ends[:-1], ends[1:]):
                                if across[e0]:
                                    continue
                                for x in socket(gf, nb, bid, pl, a0 if e0 == 0 else al[e0], a1 if e1 == len(across) else al[e1], b0, g_top, top):
                                    sockets += backed(x, below) if plinth else [x]
                    if bid not in no_podium() and b0 < np.nanmax(gz) + STAND and q.area >= (0.3 if ov.get("exact") else 1.0):   # the wall stands on the ground (not a survey sliver): carry it below the pavement
                        wp = np.array([at(a, 0) for a in al])
                        road = np.nan_to_num(np.asarray(gf.kerb_dist(wp[:, 0], wp[:, 1]), float)) < -0.3

                        def under(i, y, k=k, m=m, at=at, al=al, gz=gz, wp=wp, walk=walk):
                            if walk[i]:
                                return True
                            # On a leaning wall the plane at height y is not where it is at g_top: another wall that stands there
                            # and reaches the ground, at both ends of the column, also makes a skirt needless.
                            def carried(j):
                                c = at(al[j], 0, y)
                                return below(k, c, y) and below(k, c, gz[j])
                            if below(k, (wp[i] + wp[i + 1]) / 2, y) or (carried(i) and carried(i + 1)):
                                return True
                            # An overhang: the wall's foot is clear of the pavement and the building's own wall stands behind it on the
                            # ground (a recessed entrance, an arcade). Leave it open as surveyed; a wall here would hide the entrance.
                            foot, g_hi = y + 0.3, max(gz[i], gz[i + 1])
                            if ov.get("open_as_surveyed") and foot - g_hi > OPEN_FOOT:     # a checked model: its open passages are real
                                return True
                            mid = (at(al[i], 0, foot) + at(al[i + 1], 0, foot)) / 2
                            # An upper floor over a ground floor we set back: the strip below it stays open.
                            if any(foot > c - 0.1 and shapely.contains_xy(strip, *mid) for strip, c in opened):
                                return True
                            if foot - g_hi > WALK_UNDER and any(behind(k, mid, m, g_hi + h, ARCADE) for h in (0.3, 1.0)):
                                return True
                            return foot - g_hi > OPEN_FOOT and behind(k, mid, m, g_hi + 0.3)

                        emit("ShellGround", triangulate(skirt(q, al, gz, base, road, under)), pl, metric, [mg + size[0], size[1]], ground_z)
        for quad in joints or []:
            n = np.cross(quad[1] - quad[0], quad[2] - quad[0])
            if np.linalg.norm(n) < 1e-7:
                continue
            up = np.array([0.0, 1.0, 0.0])
            for part, mat, col, num in zip(ground_floors._clip(quad, up, base - 1e3 if on_podium else g_top), ("ShellGround", "ShellWall"), (ground_c, wall_c), (ground_m, wall_m)):
                if part is not None:
                    P = np.concatenate([part[[0, i, i + 1]] for i in range(1, len(part) - 1)])
                    M[mat].add(P - centre, n / np.linalg.norm(n), np.c_[P[:, 0] + P[:, 2], P[:, 1]], [STEP_ID * num, 0], col)
        for ring, y0, y1 in clear_roads(T, collision(gf, bid, T, fp[bid], base, gmin, gmax, on_podium, bool(ov.get("open_as_surveyed")))):
            solids.append({"building": bid, "y0": math.ceil(y0 * 100) / 100, "y1": math.floor(y1 * 100) / 100,   # rounded inwards: never nearer the road
                           "ring": [[round(x, 2), round(z, 2)] for x, z in ring.exterior.coords[:-1]]})
        rn = np.cross(rest[:, 1] - rest[:, 0], rest[:, 2] - rest[:, 0])
        rn /= np.linalg.norm(rn, axis=1, keepdims=True)
        roofc = np.r_[srgb(ov.get("roof_colour", "#8a8780")), seed]
        if "material" in ov:                                 # slivers too thin for a wall piece keep the wall's look, not the roof's
            thin = np.abs(rn[:, 1]) < 0.12
            if ov.get("exact"):                              # a sliver lying on a wall that was flattened would show as a scratch
                def lies(t, n):
                    c = t.mean(0)
                    return any(pl[1] @ n > 0.9 and abs(pl[1] @ c - pl[2] - pl[3] * c[1]) < 0.05 and widened(j).contains(Point(pl[0] @ c, c[1])) for j, (_, pl) in enumerate(walls))
                keep = np.array([not (f and lies(t, n)) for f, t, n in zip(thin, rest, rn)])
                rest, rn, thin = rest[keep], rn[keep], thin[keep]
            for t, n in zip(rest[thin], rn[thin]):
                z = zones.of(t.mean(0), n) if zones.zones else None
                own = z is not None and "at" in z
                M["ShellWall"].add(t - centre, np.repeat(n[None], 3, 0), zones.local(z, t, n) if own else np.c_[t[:, 0] + t[:, 2], t[:, 1]],
                                   [STEP_ID * (MATERIALS[z["material"]] if z and "material" in z else wall_m) + (z.get("arch", [0, 0])[0] if own else 0), z.get("arch", [0, 0])[1] if own else 0],
                                   np.r_[srgb(z["colour"]), seed] if z else wall_c)
            rest, rn = rest[~thin], rn[~thin]
        for c_ in curtains:                                    # sloping glass: the survey's triangles of one plane together
            on = np.array([c_.holds(t.mean(0), n) for t, n in zip(rest, rn)], bool) if len(rest) else np.zeros(0, bool)
            planes = defaultdict(list)
            for t, n in zip(rest[on], rn[on]):
                planes[next((key for key in planes if np.dot(key[:3], n) > 0.9999 and abs(np.dot(key[:3], t.mean(0)) - key[3]) < 0.02), (*n, float(n @ t.mean(0))))].append(t)
            for key, ts in planes.items():
                n = np.array(key[:3])
                u = np.cross([0, 1, 0], n)
                u /= np.linalg.norm(u)
                w = np.cross(n, u)
                o = key[3] * n
                poly = unary_union([Polygon(np.c_[(t - o) @ u, (t - o) @ w]).buffer(0) for t in ts])
                for Q, _, uv, part in c_.cut(poly, o, u, w):
                    M["ShellWall" if part else "ShellGlass"].add(Q - centre, np.repeat(n[None], len(Q), 0), uv,
                                                                 [STEP_ID * MATERIALS[part[1]], 0] if part else [c_.look["id"], 0], np.r_[srgb(part[0] if part else "#ffffff"), seed])
                nwin += 1
            rest, rn = rest[~on], rn[~on]
            if not c_.hits:
                print(f"  {bid}: no wall takes the glass on side {c_.e['face']} (axis {c_.e.get('axis_deg', 0)}), {c_.e['box']}")
        hung = undersides(r, T, gf, nb)
        if len(hung):
            rest, rn = np.concatenate([rest, hung]), np.concatenate([rn, np.repeat([[0.0, -1.0, 0.0]], len(hung), 0)])
        if bid in no_podium() or len(hung):                  # room for the new faces: roof slivers under 3 mm wide go
            side = np.linalg.norm(rest - np.roll(rest, 1, 1), axis=-1).max(1)
            keep = np.linalg.norm(np.cross(rest[:, 1] - rest[:, 0], rest[:, 2] - rest[:, 0]), axis=1) / side > 0.003
            rest, rn = rest[keep], rn[keep]
        P = rest.reshape(-1, 3)
        found = [zones.of(t.mean(0), n) for t, n in zip(rest, rn)] if zones.zones else []
        for z in {id(z): z for z in found if z}.values():
            k = np.array([f is z for f in found])
            q = rest[k].reshape(-1, 3)
            uv, num = (np.concatenate([zones.local(z, t, n) for t, n in zip(rest[k], rn[k])]), STEP_ID * MATERIALS[z["material"]]) if "at" in z else (q[:, [0, 2]], 0)
            M["ShellRoof"].add(q - centre, np.repeat(rn[k], 3, 0), uv, [num, 0], np.r_[srgb(z["colour"]), seed])
        for q, n, uv, num, colour in panels(ov.get("marks", []), walls, zones, base, bid):
            M["TodoMark"].add(q - centre, np.repeat(n[None], 6, 0), uv, num, np.r_[srgb(colour), seed])
        for g, n, t in zones.trims(ov.get("trims", [])):
            M["ShellWall"].add(g - centre, np.repeat(n[None], len(g), 0), np.c_[g[:, 0] + g[:, 2], g[:, 1]], [STEP_ID * MATERIALS[t["material"]], 0], np.r_[srgb(t["colour"]), seed])
        k = np.array([f is None for f in found]) if found else np.ones(len(rest), bool)
        M["ShellRoof"].add(rest[k].reshape(-1, 3) - centre, np.repeat(rn[k], 3, 0), rest[k].reshape(-1, 3)[:, [0, 2]], [0, 0], roofc)
        if ov.get("smooth"):
            smooth(M, before, ov["smooth"])
        facts.append({"id": bid, "style": style, "wall": wall, "colour_evidence": ov.get("evidence"), "base": round(base, 3),
                      "top": round(top, 3), "main_roof": round(roof, 3), "ground_min": round(gmin, 3), "ground_max": round(gmax, 3),
                      "on_podium": bool(on_podium), "storeys": max(1, floors + (0 if on_podium else 1)), "storey_h": round(fh, 2),
                      "windows": nwin, "survey_tris": len(load(r, lettered=True)[0]) if ov.get("drop") else len(T)})

    socks = merge_sockets(sockets)
    for mesh in M.values():
        assert mesh.tris()
    write_glb(out_dir / f"{block}.glb", M)
    (out_dir / f"{block}_collision.json").write_text(json.dumps({"block": block, "pieces": solids}, separators=(",", ":")) + "\n")
    front = FRONT if out_dir == OUT else out_dir   # a trial build (--out) leaves the game's files alone
    front.mkdir(parents=True, exist_ok=True)
    (front / f"{block}_sockets.json").write_text(json.dumps({"block": block, "sockets": socks}, indent=1) + "\n")
    (front / f"{block}_shells.json").write_text(json.dumps({"block": block, "center": man["center"], "buildings": facts,
        "triangles": {k: m.tris() for k, m in sorted(M.items())}}, indent=1) + "\n")
    if out_dir == OUT:
        update_index(block, man["center"], (out_dir / f"{block}.glb").stat().st_size, sum(m.tris() for m in M.values()), len(facts))
    print(f"{block}: {len(facts)} buildings, {len(solids)} collision pieces, {sum(m.tris() for m in M.values())} triangles "
          f"({sum(f['survey_tris'] for f in facts)} in the survey), {sum(f['windows'] for f in facts)} windows, {len(socks)} sockets")


def update_index(block, centre, size, tris, buildings):
    """Register the block in assets/city/city_index.json, which scenes/city/district_blocks.tscn is assembled from."""
    f = ROOT / "assets/city/city_index.json"
    lock = ROOT / "tools/cache/city_index.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "w") as held:                  # several blocks may be built at once (rebuild_blocks.py --apply)
        fcntl.flock(held, fcntl.LOCK_EX)
        idx = json.loads(f.read_text())
        idx["version"] = 3
        idx.pop("note", None)
        entry = {"name": block, "path": f"res://assets/city/blocks/{block}.glb", "center": centre, "bytes": size,
                 "triangles": tris, "buildings": buildings,
                 "manifest": f"res://assets/city/frontage/{block}_shells.json",
                 "sockets": f"res://assets/city/frontage/{block}_sockets.json",
                 "collision": f"res://assets/city/blocks/{block}_collision.json"}
        old = next((b for b in idx["blocks"] if b["name"] == block), {})
        entry.update({k: old[k] for k in ("shops", "signs") if k in old})   # written by build_frontage.py
        idx["blocks"] = sorted([b for b in idx["blocks"] if b["name"] != block] + [entry], key=lambda b: b["name"])
        f.write_text(json.dumps(idx, indent=1, ensure_ascii=False) + "\n")


def socket(gf, nb, bid, pl, a0, a1, y0, g_top, top):
    """The street-facing stretches of a piece of ground-floor wall (pavement or road within STREET_REACH in front, no other
    building there): a list of raw sockets, empty if it faces a yard or another building."""
    u, m, d, s_, _ = pl
    xy = lambda a, o: (d + s_ * g_top + o) * m[[0, 2]] + a * u[[0, 2]]
    n = max(2, int((a1 - a0) / 0.5))
    al = np.linspace(a0 + 0.2, a1 - 0.2, n)
    keep = np.zeros(n, bool)
    for i, a in enumerate(al):          # walking away from the wall: street before any other building = street-facing
        for o in np.arange(0.5, STREET_REACH + 0.1, 0.5):
            q = xy(a, o)
            if nb.cover(bid, *q, max(y0, float(np.ravel(gf.height(*q))[0])) + 2):
                break
            if int(gf.cls(*q)[0]) in (1, 2, 6, 7) and float(np.ravel(gf.height(*q))[0]) > y0 - 2.0:   # not a street far below the wall's foot
                keep[i] = top - float(np.ravel(gf.height(*q))[0]) > PLINTH    # a building that low above the street holds no shop
                break
    if keep.any() and a1 - a0 < 2.0:
        keep[:] = True                                 # a short return wall is one side, not cut where the street leaves the reach
    out, i = [], 0
    while i < n:                                       # runs of street-facing samples; a gap of one metre or less does not split one
        if not keep[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and keep[j + 1:j + 3].any():
            j += 1 if keep[j + 1] else 2
        lo, hi = max(a0, al[i] - 0.25), min(a1, al[j] + 0.25)
        out.append({"bid": bid, "m": m, "p0": xy(lo, 0), "p1": xy(hi, 0), "g_top": g_top, "gf": gf})
        i = j + 1
    return out


def backed(x, below):
    """The stretches of raw socket x with a wall of the building PLINTH above the ground, on its line or up to SIDE_LINE behind it."""
    L = float(np.linalg.norm(x["p1"] - x["p0"]))
    n = max(1, round(L / 0.5))
    m, out = x["m"][[0, 2]], []
    for i in range(n):
        a, b = (x["p0"] + (x["p1"] - x["p0"]) * j / n for j in (i, i + 1))
        c = (a + b) / 2
        y = float(np.ravel(x["gf"].height(*c))[0]) + PLINTH
        if any(below(None, c - o * m, y) for o in np.arange(0, SIDE_LINE, 0.25)):
            if out and out[-1]["end"] == i:
                out[-1]["p1"], out[-1]["end"] = b, i + 1
            else:
                out.append({**x, "p0": a, "p1": b, "end": i + 1})
    return out


def merge_sockets(raw):
    """One socket per street side: stretches of one building facing the same way (within 12 degrees of the longest), on one
    line (within SIDE_LINE, so a stepped front is one side) and at most 2 m apart along it merge. A smaller side that then
    overlaps a bigger one (a curved front cut into facets) is absorbed by it. Sides under 1 m get no socket."""
    groups, lines = [], []
    ax_of = lambda m: np.array([m[2], 0, -m[0]])[[0, 2]]
    for s in sorted(raw, key=lambda s: -np.linalg.norm(s["p1"] - s["p0"])):       # lines: same way, same line
        for ln in lines:                                    # both ends: half of a long bent front is a side of its own
            h = ln[0]
            if h["bid"] == s["bid"] and h["m"] @ s["m"] > math.cos(math.radians(12)) and max(abs((p - h["p0"]) @ h["m"][[0, 2]]) for p in (s["p0"], s["p1"])) < SIDE_LINE:
                ln.append(s)
                break
        else:
            lines.append([s])
    for ln in lines:                                    # sides: stretches of a line at most 2 m apart (not scattered facets)
        h = ln[0]
        span = sorted(((min(t), max(t), s) for s in ln for t in [[(p - h["p0"]) @ ax_of(h["m"]) for p in (s["p0"], s["p1"])]]), key=lambda x: x[0])
        for lo, hi, s in span:
            if groups and groups[-1]["line"] is h and lo - groups[-1]["hi"] < 2:
                groups[-1]["raw"].append(s)
                groups[-1]["hi"] = max(groups[-1]["hi"], hi)
            else:
                groups.append({"line": h, "raw": [s], "lo": lo, "hi": hi})
    for g in groups:                                    # plan origin, axis and extent of each side, on the plane of its own longest wall
        h = g["head"] = max(g["raw"], key=lambda s: np.linalg.norm(s["p1"] - s["p0"]))
        t = [(p - h["p0"]) @ ax_of(h["m"]) for s in g["raw"] for p in (s["p0"], s["p1"])]
        g["lo"], g["hi"] = min(t), max(t)
        g["ax"] = ax_of(h["m"])
        g["o"] = h["p0"] + g["lo"] * g["ax"]
        g["w"] = g["hi"] - g["lo"]
    changed = True
    while changed:                                      # a smaller side that overlaps a bigger one is part of it
        changed = False
        groups.sort(key=lambda g: -g["w"])
        for i, g in enumerate(groups):
            for h in groups[:i]:
                if g["head"]["bid"] != h["head"]["bid"] or g["head"]["m"] @ h["head"]["m"] <= math.cos(math.radians(12)):
                    continue
                if abs((g["o"] - h["o"]) @ h["head"]["m"][[0, 2]]) > SIDE_LINE:
                    continue
                t0 = (g["o"] - h["o"]) @ h["ax"]
                t1 = t0 + g["w"] * (g["ax"] @ h["ax"])
                if min(max(t0, t1), h["w"]) - max(min(t0, t1), 0) > 0.1:
                    lo, hi = min(0.0, t0, t1), max(h["w"], t0, t1)
                    h["raw"] += g["raw"]
                    h["o"], h["w"] = h["o"] + lo * h["ax"], hi - lo
                    groups.pop(i)
                    changed = True
                    break
            if changed:
                break
    for i, g in enumerate(groups):                      # two buildings meeting on one front overlap by a few cm: share the overlap
        for h in groups[i + 1:]:
            if g["head"]["bid"] == h["head"]["bid"] or g["head"]["m"] @ h["head"]["m"] <= math.cos(math.radians(12)) \
                    or abs((h["o"] - g["o"]) @ g["head"]["m"][[0, 2]]) > SIDE_LINE or g["ax"] @ h["ax"] <= 0:
                continue
            t0 = (h["o"] - g["o"]) @ g["ax"]
            ov = min(g["w"], t0 + h["w"]) - max(0.0, t0)
            if 0 < ov < 1.0 and (t0 > 0) == (t0 + h["w"] > g["w"]):
                if t0 > 0:                                  # h starts inside the end of g
                    g["w"] -= ov / 2
                    h["o"], h["w"] = h["o"] + ov / 2 * h["ax"], h["w"] - ov / 2
                else:                                       # h ends inside the start of g
                    h["w"] -= ov / 2
                    g["o"], g["w"] = g["o"] + ov / 2 * g["ax"], g["w"] - ov / 2

    def pieces(g):
        """What is left of side g where another building's side, facing the same way, does not stand in front of it: that one is
        what the street sees. Of two on one plane the longer one is in front."""
        free = [(0.0, g["w"])]
        for h in groups:
            m = h["head"]["m"][[0, 2]]
            if h is g or g["head"]["bid"] == h["head"]["bid"] or g["head"]["m"] @ h["head"]["m"] <= math.cos(math.radians(12)):
                continue
            t0, t1 = sorted(((h["o"] - g["o"]) @ g["ax"], (h["o"] + h["w"] * h["ax"] - g["o"]) @ g["ax"]))
            t0, t1 = max(t0, 0.0), min(t1, g["w"])
            if t1 - t0 <= 0.1:
                continue
            ahead = (h["o"] - (g["o"] + (h["o"] - g["o"]) @ g["ax"] * g["ax"])) @ m
            if abs((h["o"] - g["o"]) @ g["head"]["m"][[0, 2]]) > SIDE_LINE or not (ahead > 0.02 or (abs(ahead) <= 0.02 and (h["w"], h["head"]["bid"]) > (g["w"], g["head"]["bid"]))):
                continue
            free = [(a, b) for lo, hi in free for a, b in ((lo, min(hi, t0)), (max(lo, t1), hi)) if b - a > 1e-6]
        return [g] if free == [(0.0, g["w"])] else [{**g, "o": g["o"] + a * g["ax"], "w": b - a} for a, b in free]

    groups = [p for g in groups for p in pieces(g)]

    def stub(g):
        """A side under 1.5 m lying wholly on another building's longer side: that side serves it."""
        for h in groups:
            if g["w"] < 1.5 and h["w"] > g["w"] and g["head"]["bid"] != h["head"]["bid"] \
                    and g["head"]["m"] @ h["head"]["m"] > math.cos(math.radians(12)) and abs((g["o"] - h["o"]) @ h["head"]["m"][[0, 2]]) <= SIDE_LINE:
                t0, t1 = (g["o"] - h["o"]) @ h["ax"], (g["o"] + g["w"] * g["ax"] - h["o"]) @ h["ax"]
                if min(t0, t1) >= -0.1 and max(t0, t1) <= h["w"] + 0.1:
                    return True
        return False

    groups = [g for g in groups if not stub(g)]
    out, count = [], defaultdict(int)
    for g in groups:
        if g["w"] < 0.9:                                # the checker asks for sides of 1.5 m or more; 1 m leaves room for measuring
            continue
        h, W = g["head"], g["w"]
        ax = np.array([h["m"][2], 0, -h["m"][0]])
        o = np.array([g["o"][0], 0, g["o"][1]])
        side = "ESWN"[round(math.degrees(math.atan2(h["m"][2], h["m"][0])) / 90) % 4]
        count[h["bid"], side] += 1
        k = count[h["bid"], side]
        nb = max(1, round(W / 4.5))
        mid = [o + (i + 0.5) * W / nb * ax + 0.5 * h["m"] for i in range(nb)]
        zb = h["gf"].height([p[0] for p in mid], [p[2] for p in mid])
        kd = h["gf"].kerb_dist([p[0] for p in mid], [p[2] for p in mid])
        out.append({"socket_id": f"{h['bid']}:{side}{k if k > 1 else ''}", "building": h["bid"],
                    "origin": [round(float(o[0]), 3), round(float(np.nanmin(zb)), 3), round(float(o[2]), 3)],
                    "axis": [round(float(v), 5) for v in ax], "normal": [round(float(v), 5) for v in h["m"]],
                    "width": round(float(W), 3), "bays": [round(float(i * W / nb), 3) for i in range(nb + 1)],
                    "bays_from": "even split near 4.5 m; replace with the photographed columns in stage 3",
                    "z_base": [round(float(v), 3) for v in zb], "shop_top": round(float(max(s["g_top"] for s in g["raw"])), 3),
                    "kerb_dist": [round(float(v) + 0.5, 2) for v in kd]})
    return sorted(out, key=lambda s: s["socket_id"])


def write_glb(path: Path, M):
    surfaces = []
    for name in sorted(M):
        m = M[name]
        A = np.hstack([np.vstack(c).astype(np.float32) for c in (m.p, m.n, m.uv, m.uv2, m.c)]).round(5)
        A, inv = np.unique(A, axis=0, return_inverse=True)
        p, n, uv, uv2, c = (np.ascontiguousarray(x.astype(np.float32)) for x in np.split(A, [3, 6, 8, 10], 1))
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        surfaces.append((name, p, n, uv, uv2, c, inv.reshape(-1)))
    save_glb(path, surfaces)


def save_glb(path: Path, surfaces):
    """Colours are stored in 16 bits (the engine keeps 8) and indices in 16 bits where they fit: the files go into git."""
    chunks, views, accs, mats, prims, size = [], [], [], [], [], 0

    def acc(a, typ, comp=5126, bounds=False):
        nonlocal size
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        views.append({"buffer": 0, "byteOffset": size, "byteLength": len(b), "target": 34963 if typ == "SCALAR" else 34962})
        chunks.append(b)
        size += len(b)
        e = {"bufferView": len(views) - 1, "componentType": comp, "count": len(a), "type": typ}
        if bounds:
            e |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        if comp == 5123 and typ != "SCALAR":
            e["normalized"] = True
        accs.append(e)
        return len(accs) - 1

    for name, p, n, uv, uv2, c, idx in surfaces:
        assert c.min() >= 0 and c.max() <= 1, "a colour outside 0 to 1 does not fit"
        small = len(p) < 65535
        mats.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}})
        prims.append({"attributes": {"POSITION": acc(p, "VEC3", bounds=True), "NORMAL": acc(n, "VEC3"), "TEXCOORD_0": acc(uv, "VEC2"),
                                     "TEXCOORD_1": acc(uv2, "VEC2"), "COLOR_0": acc(np.rint(c * 65535).astype(np.uint16), "VEC4", 5123)},
                      "indices": acc(idx.astype(np.uint16 if small else np.uint32), "SCALAR", 5123 if small else 5125), "material": len(mats) - 1})
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_shells.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": "Shells", "mesh": 0}], "meshes": [{"name": "Shells", "primitives": prims}], "materials": mats,
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": size}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + size) + struct.pack("<II", len(js), 0x4E4F534A) + js
                     + struct.pack("<II", size, 0x004E4942) + b"".join(chunks))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="+")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    for b in a.blocks:
        build(b, a.out)
