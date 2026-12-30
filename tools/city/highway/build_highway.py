#!/usr/bin/env python3
"""Build an elevated road from its parameters: swept decks, parapets, medians, columns, ramps and lane paint. Reads no survey mesh.

usage: .venv-city/bin/python tools/city/highway/build_highway.py <site> [--out DIR | --game] [--no-edits]
Writes <out>/<site>.glb (nodes Near_0, Near_1, ... and Far_0, ..., one per 100 m) and <site>_checks.json. Default out: captures/highway/<site>.
--game writes assets/city/highways/<site>.glb and <site>.json. Then import, and run tools/build_city.gd (collision, and the old flat flyovers it replaces).
Surface names are those of scripts/city_ground.gd, so the game's own road and concrete materials apply.
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import split

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).parent)]
import build_road_paint as paint  # noqa: E402
from alignment import SITES, Axis, at, bring, curve, lead, load, site_axis, ties  # noqa: E402
from cutting import Cutting  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

PIECE = 3.0       # m, one straight cast piece of wall; photos of March 2022 and February 2024 show joints about this far apart
STEP = {"Near": PIECE, "Far": 4 * PIECE}
PART = 100.0      # m of road per node
GAME = ROOT / "assets/city/highways"
WALL = 0.32                     # the strip of deck a side wall stands on, m
THICK = 0.25                    # a wall above its sloped foot, m; two back to back make the 0.5 m barrier of the survey cuts
JOINT = 0.04                    # the dark gap between two cast pieces, m, from the photos
CHEVRON = 1.0                   # m along the road that a painted chevron fills; the map draws only its outline. Estimated on one photo (Google, undated, seen 2026-12-28)
LIFT = 0.02                     # lane paint above the road
FOOT = 0.4                      # columns and ramp walls go this far into the ground
RAIL = {"height": 0.35, "post": PIECE}   # steel rail on the parapet, checked on one photo; to be replaced by the HyD top rail drawings SSD143/144
UPSTAND, RAILS = 0.3, (0.3, 0.55, 0.8)   # m, a steel railing in place of a cast wall: a low concrete upstand and three rails above it (Street View at Arsenal Street and Magazine Gap Road, seen 2026-12-30; heights estimated)
HEADROOM = 5.1                  # m over a carriageway, TPDM volume 2 table 3.5.1.1
LOOK = {"deck_asphalt": ((0.069, 0.074, 0.08), 0.92, 0), "highway_concrete": ((0.417, 0.434, 0.440), 0.9, 0), "WhitePaint": ((0.72, 0.72, 0.69), 0.75, 0),
        "rail_galvanised": ((0.266, 0.296, 0.305), 0.45, 0.6), "rail_green": ((0.10, 0.32, 0.24), 0.5, 0.3), "riser_shadow": ((0.25, 0.24, 0.22), 0.9, 0),
        "retaining_concrete": ((0.33, 0.32, 0.29), 0.9, 0), "fw_concrete": ((0.36, 0.35, 0.32), 0.9, 0)}


class Mesh:
    def __init__(self):
        self.parts, self.tri = {}, {}

    def part(self, s):
        """What is added next belongs to the stretch of road around s, so the game can switch levels of detail stretch by stretch."""
        self.tri = self.parts.setdefault(int(s // PART), {})

    def quad(self, name, a, b, c, d, out):
        """Two triangles whose front faces the direction `out`."""
        q = np.array([a, b, c, d], float)
        n = np.cross(q[2] - q[0], q[3] - q[1])
        if n @ out < 0:
            q = q[::-1]
        self.add(name, q[[0, 1, 2]], q[[0, 2, 3]])

    def add(self, name, *tris):
        """Where two edges run together a face shrinks to a line. Such a triangle has no direction and must not reach the game."""
        self.tri.setdefault(name, []).extend(t for t in tris if ((np.cross(t[1] - t[0], t[2] - t[0]) ** 2).sum()) > 1e-10)

    def fan(self, name, ring, out):
        ring = np.array(ring, float)
        for i in range(1, len(ring) - 1):
            t = ring[[0, i, i + 1]]
            self.add(name, t if np.cross(t[1] - t[0], t[2] - t[0]) @ out >= 0 else t[::-1])

    def count(self):
        return sum(len(v) for tri in self.parts.values() for v in tri.values())


def cover(t, y, ends):
    """The straight line across a road that lies on or just above the heights y, as its two end heights."""
    ok = np.isfinite(y)
    k = np.polyfit(t[ok], y[ok], 1)
    return np.polyval(k, ends) + max(0.0, float((y[ok] - np.polyval(k, t[ok])).max()))


class TurnedAxis:
    """An axis seen from its other end."""

    def __init__(self, axis):
        self.a, self.length = axis, axis.length

    def frame(self, s):
        o, f, r = self.a.frame(self.length - s)
        return o, -f, -r

    def point(self, s, t):
        return self.a.point(self.length - s, -t)

    def locate(self, xz):
        q = self.a.locate(xz)
        return np.c_[self.length - q[:, 0], -q[:, 1]]


def turned(d, length):
    """A deck's or carriageway's parameters seen from the other end of the axis: left is right, and from is to."""
    flip = lambda v, sign=1: np.array([[length - s, sign * x] for s, x in v[::-1]], float)
    e = {**d, "from": length - d["to"], "to": length - d["from"]}
    for k in ("left", "z_left", "lip_left", "web_left", "depth_left"):
        o = k.replace("left", "right")
        if k in d:
            e[k], e[o] = flip(d[o], -1 if k == "left" else 1), flip(d[k], -1 if k == "left" else 1)
    if "z_left" in d:
        e["joint_from"], e["joint_to"], e["wall_from"], e["inner"] = d.get("joint_to"), d.get("joint_from"), [None, None], []
        e["parapet"], e["foot"], e["solid"] = d["parapet"][::-1], d.get("foot", (0, 0))[::-1], [[length - b, length - a] for a, b in d["solid"]]
        e["rail"] = [{"left": "right", "right": "left"}.get(k, k) for k in d.get("rail", [])]
    return e


def run_out(M, ground, rim, ahead_, own=1.5, most=12.0, only_street=False):
    """The edge of a road laid out onto the street: from every point of the rim (x, y, z) straight ahead until it lies on the street's own asphalt, at least `own` metres, never under the ground between. Where there is no street ahead it is only the short run."""
    f, n = np.asarray(ahead_, float), 9
    reach = []
    for p in rim:
        w = np.arange(own, most + 0.01, 0.5)
        on = ground.cls(p[0] + f[0] * w, p[2] + f[1] * w) == 1
        reach.append(float(w[on.argmax()]) + 0.5 if on.any() else np.nan)
    seen = np.flatnonzero(np.isfinite(reach))
    if only_street and not len(seen):
        return []
    full = np.interp(np.arange(len(rim)), seen, np.array(reach)[seen]) if len(seen) else np.full(len(rim), own)
    rows = []
    for i, p in enumerate(rim):
        k = int(np.clip(i, seen[0], seen[-1])) if len(seen) else i      # past the street's own edge the run-out narrows to it
        w = np.linspace(0, 1, n)
        x, z = p[0] + (rim[k][0] + f[0] * full[k] - p[0]) * w, p[2] + (rim[k][2] + f[1] * full[k] - p[2]) * w
        g = ground.height(x, z)
        y = p[1] + (g[-1] + 0.01 - p[1]) * w
        y[1:] = np.maximum(y[1:], g[1:] + 0.012)
        rows.append([np.array([a, b, c]) for a, b, c in zip(x, y, z)])
    for A, B in zip(rows, rows[1:]):
        for i in range(n - 1):
            M.quad("deck_asphalt", A[i], A[i + 1], B[i + 1], B[i], np.array([0, 1.0, 0]))
    return rows


def wing(M, V, k, edge, level, part):
    """The wall beside a drop runs on from the end of a ramp along the edge of its run-out, to the street."""
    P = np.array(edge[::-1])                                  # from the street up to the ramp
    way = np.r_[0, np.cumsum(np.hypot(*np.diff(P[:, [0, 2]], axis=0).T))]
    if way[-1] < 1:
        return
    a, b = P[0, [0, 2]], P[-1, [0, 2]]
    line = Axis([a, (a + b) / 2, b])
    road = type("Road", (), {"road": staticmethod(lambda s, t: float(np.interp(s, way, P[:, 1])))})
    foot = V.d.get("foot", (0, 0))[k]
    wall(M, road, pieces(0, line.length, level), lambda s: 0.0, 1 - 2 * k, lambda s: (V.d["parapet"][k] * float(np.interp(s, *RISE)), foot), lambda s: THICK, level, line, lambda p: part)


class Approach:
    """A road on a bank that leads to a ramp: asphalt laid on the game's ground between the map's edges, ending on the ramp's road."""

    def __init__(self, d, ground, ramp, main):
        self.d, self.axis, self.ground, self.main, self.ramp = dict(d), Axis(d["axis"]), ground, main, ramp
        self.sides = [self.side(k) for k in (0, 1)]
        for k, q in enumerate(self.sides) if d.get("walls") else ():      # where a wall stands beside the road, the asphalt reaches its foot: no strip of ground between them
            if q:
                key, out = ("left", "right")[k], 2 * k - 1
                old, more = d[key], max(0.0, abs(q[1](self.axis.length) - float(at(d[key], self.axis.length))) - WALL)
                at_ = np.unique(np.r_[[v[0] for v in old], max(0.0, q[0] - 4), q[0]])
                self.d[key] = [[float(v), float(at(old, v)) + out * more * float(v >= q[0])] for v in at_]
        d = self.d
        S = np.r_[np.arange(0, self.axis.length, 2.0), self.axis.length]
        z = []
        for s in S:
            l, r = float(at(d["left"], s)), float(at(d["right"], s))
            t = np.linspace(l + 0.4, r - 0.4, 9)
            z.append(cover(t, ground.height(*np.array([self.axis.point(s, v) for v in t]).T) + 0.03, (l, r)))
        z = np.array(z)
        pad = np.pad(z, ((4, 4), (0, 0)), mode="edge")        # 16 m running mean, then lifted back over the ground where it cuts through
        low = np.array([pad[i:i + 9].mean(0) for i in range(len(z))])
        gap = np.pad(np.maximum(z - low, 0), ((3, 3), (0, 0)), mode="edge")
        low += np.array([gap[i:i + 7].max(0) for i in range(len(z))])
        self.S, self.z = S, low
        self.polygon = Polygon([self.axis.point(s, at(d["left"], s)) for s in S] + [self.axis.point(s, at(d["right"], s)) for s in S[::-1]]).buffer(0)

    def height(self, s, t):
        l, r = at(self.d["left"], s), at(self.d["right"], s)
        y = [np.interp(s, self.S, self.z[:, c]) for c in (0, 1)]
        y = float(y[0] + (t - l) / (r - l) * (y[1] - y[0]))
        (a, b), = self.ramp.axis.locate(self.axis.point(s, t))
        k = np.clip((a - self.ramp.d["from"] + 24) / 24, 0, 1)   # over the last 24 m onto the ramp's road, just under it
        u = max(a, self.ramp.d["from"])                        # beside the ramp's narrow mouth: its edge height, not its tilt carried on
        y = y if k == 0 else (1 - k) * y + k * (float(self.ramp.road(u, np.clip(b, at(self.ramp.d["left"], u), at(self.ramp.d["right"], u)))) - 0.03)
        if a < self.ramp.d["from"] + 1:                          # the bank bulges between the samples: never let it through
            p = np.array([self.axis.point(s, t)]).T
            y = max(y, float(self.ground.height(*p)[0]) + 0.02)
        return y

    def build(self, M, step):
        S = spans(0, self.axis.length, [k for q in ("left", "right") for k, _ in self.d[q]], step)
        up = np.array([0, 1.0, 0])
        M.part(0.0)                                           # the street ends at a slant: run back onto it, so no bare ground shows between
        (o, f, r), T = self.axis.frame(0), np.linspace(at(self.d["left"], 0), at(self.d["right"], 0), 5)
        back = [o + r * t - f * 2 * FLARE for t in T]
        A = [np.array([p[0], float(self.ground.height(*np.array([p]).T)[0]) + 0.01, p[1]]) for p in back]
        B = [np.array([p[0], self.height(0, t), p[1]]) for t in T for p in (self.axis.point(0, t),)]
        for i in range(4):
            M.quad("deck_asphalt", A[i], B[i], B[i + 1], A[i + 1], up)
        for s0, s1 in zip(S, S[1:]):
            M.part(self.place(self.axis.point((s0 + s1) / 2, 0)))
            row = lambda s: [(lambda p, t=t: np.array([p[0], self.height(s, t), p[1]]))(self.axis.point(s, t)) for t in np.linspace(at(self.d["left"], s), at(self.d["right"], s), 13)]
            A, B = row(s0), row(s1)
            for i in range(12):
                M.quad("deck_asphalt", A[i], B[i], B[i + 1], A[i + 1], up)
            if s1 == S[-1]:                                    # beside the ramp's mouth the road opens onto the street
                a, d = self.ramp.d["from"], self.ramp.d
                beside = [not at(d["left"], a) - 0.1 < t < at(d["right"], a) + 0.1 for _, t in self.ramp.axis.locate(np.array([(p[0], p[2]) for p in B]))]
                for i in range(12):
                    if beside[i] or beside[i + 1]:
                        run_out(M, self.ground, B[i:i + 2], self.axis.frame(s1)[1])
            for i, sign in ((0, -1), (12, 1)):
                v = np.array([B[i][0] - A[i][0], B[i][2] - A[i][2]])
                f, r = self.axis.frame((s0 + s1) / 2)[1:]
                if abs(v @ r) > 0.5 * abs(v @ f):              # its edge runs off at a slant: another road joins there
                    n_ = np.array([v[1], -v[0]]) / np.hypot(*v)
                    n_ = n_ if n_ @ r * sign > 0 else -n_
                    rim = [A[i] + (B[i] - A[i]) * q for q in np.linspace(0, 1, max(2, int(np.hypot(*v) / 1.5) + 1))]
                    run_out(M, self.ground, [(p[0], max(p[1], float(self.ground.height([p[0]], [p[2]])[0]) + 0.012), p[2]) for p in rim], n_, own=0.5, most=6.0, only_street=True)
                r = self.axis.frame(s0)[2] * sign
                M.quad("riser_shadow", A[i], B[i], B[i] - up * 0.5, A[i] - up * 0.5, np.array([r[0], 0, r[1]]))
                a, b = self.shoulder(s0, A[i], sign), self.shoulder(s1, B[i], sign)
                if a is not None and b is not None:
                    M.quad("deck_asphalt", A[i], B[i], b, a, up)

    def place(self, p):
        """Where a point lies along the site's own axis."""
        return max(0.0, float(self.main.locate(p)[0, 0]))

    def side(self, k):
        """The back of the wall along one edge, and how far from the ramp it stands: until the map widens the road there, where another road joins. The walls of the ramp run on in their own line."""
        d, L, sign = self.d, self.axis.length, 1 - 2 * k
        edge = lambda s: float(at(d[("left", "right")[k]], s))
        s = L
        while s > 2 and abs(edge(s - 2) - edge(s)) < 0.5:
            s -= 2
        end = self.ramp.axis.locate(self.axis.point(L, edge(L)))[0, 1]
        deck = float(at(self.ramp.d[("left", "right")[k]], self.ramp.d["from"]))
        off = (end - deck) * sign                             # from the back of the ramp's wall in to the painted edge
        line_ = d[("left", "right")[k]]
        return (s if s > 2 else 0.0, lambda q: float(at(line_, q)) - sign * off) if 0 < off < 2.5 else None

    def reach(self, k):
        """How far past the end of its line the road must run to touch the end of the ramp at one edge."""
        L = self.axis.length
        return max(0.0, self.ramp.d["from"] - float(self.ramp.axis.locate(self.axis.point(L, at(self.d[("left", "right")[k]], L)))[0, 0])) + 0.02

    def walls(self, M, level, others):
        """Cast walls beside the road, and what fills the strip between it and the next road on the bank: a barrier where they lie close, a low island where there is room for one."""
        base = lambda s, t: self.height(s, float(np.clip(t, at(self.d["left"], s), at(self.d["right"], s))))
        flat = type("Road", (), {"road": staticmethod(base)})
        L, up = self.axis.length, np.array([0, 1.0, 0])
        for k in (0, 1):
            q = self.sides[k]
            if q:
                S = pieces(q[0], L, level)
                S[-1] = L + self.reach(k)
                rise = lambda s: float(np.interp(s - q[0], *RISE)) if q[0] > 0 else 1.0
                v = [q[1](s) for s in S]
                wall(M, flat, S, lambda s: float(np.interp(s, S, v)), 1 - 2 * k, lambda s: (self.ramp.d["parapet"][k] * rise(s), 1.0), lambda s: THICK, level, self.axis, self.place)
        for o in others:                                       # the neighbour on the right, if there is one
            S = np.r_[np.arange(0, L, STEP[level]), L + self.reach(1)]
            tall = self.ramp.D.d if isinstance(self.ramp, Turned) else self.ramp.d
            tall = tall.get("median") if o.ramp.d["id"] == self.ramp.d["id"] and tall.get("median") else 1.0      # the barrier between two roads on one ramp runs on at the same height
            rows = []
            for s in S:
                a = float(at(self.d["right"], s))
                u, v = o.axis.locate(self.axis.point(s, a))[0]
                g = float(at(o.d["left"], u)) - v if 0 < u < o.axis.length or abs(s - L) < 6 else np.nan
                b = a + g if 0.05 < g < ISLAND else np.nan
                p = [self.axis.point(s, x) for x in (a, b)] if np.isfinite(b) else None
                rows.append(p and [(p[0][0], base(s, a), p[0][1]), (p[1][0], o.height(u, float(at(o.d["left"], u))), p[1][1]), g])
            if rows[-1] and self.noses:                         # over the last 9 m the barrier is led onto the end of the median on the ramp
                last = [np.array([q[0], q[2]]) for q in rows[-1][:2]]
                nose = min((n for m in self.noses for n in (m, m[::-1])), key=lambda n: sum(np.hypot(*(np.asarray(v) - w)) for v, w in zip(n, last)))
                if all(np.hypot(*(np.asarray(v) - w)) < 1.5 for v, w in zip(nose, last)):
                    for i, s in enumerate(S):
                        k = max(0.0, 1 - (S[-1] - s) / 9)
                        if k and rows[i]:
                            rows[i] = [(q[0] + (v[0] - w[0]) * k, q[1], q[2] + (v[1] - w[1]) * k) for q, v, w in zip(rows[i][:2], nose, last)] + [rows[i][2]]
            for s0, s1, A, B in zip(S, S[1:], rows, rows[1:]):
                if not A or not B:
                    continue
                M.part(self.place(self.axis.point((s0 + s1) / 2, 0)))
                h = tall if max(A[2], B[2]) < 1.6 else 0.15
                r = self.axis.frame(s0)[2]
                r, y = np.array([r[0], 0, r[1]]), np.array([0, h, 0])
                a0, a1, b0, b1 = (np.array(v, float) for v in (A[0], B[0], A[1], B[1]))
                W = np.linspace(0, 1, 2 if h == tall else 7)      # a wide island follows the ground where that bulges up between the roads
                top = [[p0 + y + (p1 - p0) * w for w in W] for p0, p1 in ((a0, b0), (a1, b1))]
                for row in top if h != tall else ():
                    for p in row[1:-1]:
                        p[1] = max(p[1], float(self.ground.height([p[0]], [p[2]])[0]) + 0.05)
                for i in range(len(W) - 1):
                    M.quad("highway_concrete", top[0][i], top[1][i], top[1][i + 1], top[0][i + 1], up)
                for p0, p1, o_ in ((a0, a1, -r), (b0, b1, r)):
                    M.quad("highway_concrete", p0 - y / h * 0.3, p1 - y / h * 0.3, p1 + y, p0 + y, o_)
                f = self.axis.frame(s0)[1]
                for p0, p1, e in ((a0, b0, -1), (a1, b1, 1)):
                    M.quad("highway_concrete", p0, p1, p1 + y, p0 + y, e * np.array([f[0], 0, f[1]]))

    def shoulder(self, s, p, sign):
        """Where the edge lies a hand's breadth above the street beside it, the asphalt slopes down into it: traffic crosses there. None where it is a real bank."""
        r = self.axis.frame(s)[2] * sign
        ground = lambda w: float(self.ground.height([p[0] + r[0] * w], [p[2] + r[1] * w])[0])
        w = float(np.clip(6 * (p[1] - ground(0.3)), 0.3, 1.5))
        g = ground(w)
        return np.array([p[0] + r[0] * w, g - 0.02, p[2] + r[1] * w]) if -0.02 < p[1] - g < 0.25 else None


# the road side of every wall: m out from its face, m above the road (None: its full height); from survey cuts, and the photos show the same sloped foot
SIDE = ((0.30, 0.0), (0.20, 0.2), (0.05, 0.42), (-0.02, None))
CAP = 1.5                       # two walls whose backs are closer than this are closed on top, m. The survey closes them at about 0.6; a pocket this narrow only looks like a gap
EASE = 30.0                     # m over which a deck eases from the heights of the decks before it into its own
RISE = ((0.0, 5.0), (0.2, 1.0))     # an open wall end starts at kerb height and is full height after 5 m (Street View, February 2024, at the foot of the ramp at 22.28880, 114.13922, looking 60 degrees)
ISLAND = 6.0                    # m, two roads on a bank that are closer than this have a paved island between them, not a scrap of ground
LIP, DEEP = 0.15, 0.8           # m, the least thickness of a deck at its edge and over its web
DROP = 1.5                      # m the ground may fall away beside the end of a ramp; past that its wall is full height from the end and runs on to the street (Street View at the Robinson Road Flyover's north-west arm, February 2024)
LEVEL = 10.0                    # m, the longest stretch at a ramp's foot that counts as street still, with no wall of its own
LANE = 4.3                      # m clear beside the nose between two roads: a 2.5 m bus that turns
TOUCH = 25.0                    # m that two walls may run on past a merge to close in on each other
FLARE = 1.5                     # m over which an open ramp mouth runs out to the height of the street


class Deck:
    """One deck: every value as a function of s."""

    def __init__(self, d, ground, axis, alone=False, cutting=False):
        self.cutting = cutting                                # where the ground stands above it, the ground gives way and not the road (cutting.py)
        self.alone = alone                                    # a single road of its own, uphill: slopes stand close beside it
        for k in ("left", "right", "z_left", "z_right", "lip_left", "lip_right", "web_left", "web_right", "depth_left", "depth_right"):
            d[k] = np.array(d[k], float)
        self.d, self.g, self.axis = d, ground, axis
        self.ease = min(EASE, (d["to"] - d["from"]) / 2)
        self.foot = self.foot_to = self.eased = self.eased_to = None          # how far the road is lifted onto the street, where it leaves the street and where it comes back to it
        self.parts = []                                       # decks it parts into
        self.walled = set()                                   # ends where the road on the bank carries the walls on
        self.before = []                                      # decks this one takes over from, left to right
        self.into = {}                                        # ends that run into the side of another road: {"from" or "to": Into}
        self.gaps = [[], []]                                  # stretches without a side wall, where other roads run in: [from s, to s, that deck, which end]
        self._lie = {}
        self.stop = {}                                        # a side wall that ends before its deck does, where it meets the wall of the road beside it: {(end, side): s}
        self.drops = set()                                    # ends where the ground falls away beside the wall: (end, side)
        self.beside = None                                    # past the crossing of two walls: (the other road, side it lies on, s of the crossing)
        self.bump = None                                      # how far a stretch on the ground is lifted over the ground's own bumps
        if not d.get("joint_from") and any(a - d["from"] < 1 for a, _ in d["solid"]):
            self.foot = self.meet_ground()
        if not d.get("joint_to") and any(d["to"] - b < 1 for _, b in d["solid"]):
            self.foot_to = Turned(self).meet_ground()

    def clear_ground(self, stretches):
        """A road that lies on the ground between two decks: where the ground bulges up through it, both edges are lifted until it lies on top, by at most 3 cm a metre."""
        d = self.d
        S = np.arange(d["from"], d["to"] + 0.5, 1.0)
        lift = np.zeros(len(S))
        for i, s in enumerate(S):
            if any(a - 3 <= s <= b + 9 for a, b in stretches):
                t = np.linspace(at(d["left"], s) + 0.1, at(d["right"], s) - 0.1, 25)
                up_ = self.g.height(*np.array([self.axis.point(s, v) for v in t]).T) - self.road(s, t)
                up_ = up_[(up_ > -0.5) & (up_ < 0.5)]         # not a bank that stands beside it
                lift[i] = max(0.0, float(up_.max()) + 0.04) if len(up_) > 5 else 0.0
        if lift.max() > 0.09:                                 # less is within what the ground itself is known to
            for i in range(1, len(S)):
                lift[i] = max(lift[i], lift[i - 1] - 0.03)
            for i in range(len(S) - 2, -1, -1):
                lift[i] = max(lift[i], lift[i + 1] - 0.03)
            pad = np.pad(lift, 4, mode="edge")
            top = np.array([pad[i:i + 9].max() for i in range(len(S))])
            pad = np.pad(top, 4, mode="edge")
            self.bump = S, np.array([pad[i:i + 9].mean() for i in range(len(S))])

    def street_ends(self, stretches):
        """Where the walls of a ramp begin at the street. A short stretch at its foot that only the map shows is street still: no wall where the ground beside it is level. Beside a drop the wall stands at full height from the end."""
        for V in self.feet():
            end = "to" if isinstance(V, Turned) else "from"
            a = V.d["from"]
            for k, side in enumerate(("left", "right")):
                def fall(s):
                    p = [V.axis.point(s, float(at(V.d[side], s)) + (2 * k - 1) * w) for w in (0.6, 1.5, 2.5)]
                    return float(V.road(s, float(at(V.d[side], s)))) - float(np.nanmax(self.g.height(*np.array(p).T)))
                if fall(a) > DROP:
                    self.drops.add((end, k if end == "from" else 1 - k))
                    self.walled.add((end, k if end == "from" else 1 - k))
                    continue
                for p, q in stretches:
                    p, q = (p, q) if end == "from" else (self.axis.length - q, self.axis.length - p)
                    if p - 1 < a + 1 and 2 < q - a <= LEVEL and end == "from" and all(-0.1 < fall(s) < 0.6 for s in np.arange(a, q, 1.0)):
                        w = list(self.d.get("wall_from") or (None, None))
                        w[k] = w[k] if w[k] is not None else float(q)
                        self.d["wall_from"] = w

    def feet(self):
        """This deck seen from the street, once for every end that stands on it."""
        return ([self] if self.foot else []) + ([Turned(self)] if self.foot_to else [])

    def meet_ground(self):
        """Where a ramp leaves the street, the game's ground can lie above the survey's road by up to half a metre and slope otherwise. Lift both edges there until the road lies on top; up the ramp the lift fades by 3 cm a metre, so the road has no hump."""
        S = np.arange(self.d["from"], min(self.d["from"] + 100, self.d["to"] - 8), 1.0)
        if self.cutting:                                      # the bank beside it is cut away and must not lift it: it starts at the street's own height, up or down, and is on its own after 10 m
            s = self.d["from"]
            l, r = float(at(self.d["left"], s)), float(at(self.d["right"], s))
            t = np.linspace(l + 0.2 * (r - l), r - 0.2 * (r - l), 15)
            y = self.g.height(*np.array([self.axis.point(s, v) for v in t]).T) - self.road(s, t)
            return [[[float(s), round(float(v) + 0.05, 3)], [float(s) + 10, 0.0], [float(S[-1]) + 4, 0.0]] for v in np.polyval(np.polyfit(t, y, 1), (l, r))]
        need = []
        for s in S:
            t = np.linspace(at(self.d["left"], s) + 0.1, at(self.d["right"], s) - 0.1, 25)     # right up to the walls
            g = self.g.height(*np.array([self.axis.point(s, v) for v in t]).T)
            up_ = g - self.road(s, t)
            if not self.alone:
                need.append(cover(t, up_, (float(at(self.d["left"], s)), float(at(self.d["right"], s)))))
                continue
            up_ = np.where((up_ > -0.8) & (up_ < 0.8), up_, np.nan)      # only the street it leaves: not a bank that falls away under it, nor a slope that rises beside it
            ends_ = float(at(self.d["left"], s)), float(at(self.d["right"], s))
            need.append(np.minimum(cover(t, up_, ends_), np.nanmax(up_) + 0.3) if np.isfinite(up_).sum() > 8 else np.full(2, np.nanmax(up_) if np.isfinite(up_).any() else -1.0))
        need = np.array(need)
        up = need.max(1) > -0.02
        last = int(np.flatnonzero(up).max()) if up.any() else 0
        need = np.where(np.arange(len(S))[:, None] <= last, np.maximum(need, 0) + 0.05, 0)
        k = np.arange(0, len(S), 4)                           # a knot every 4 m, no lower than its neighbourhood
        out = []
        for c in (0, 1):
            h = [float(need[max(0, i - 4):i + 5, c].max()) for i in k]
            for j in range(1, len(h)):
                h[j] = max(h[j], h[j - 1] - 0.03 * 4)
            out.append([[float(S[i]), round(v, 3)] for i, v in zip(k, h)] + [[float(S[-1]) + 4, 0.0]])
        return out

    def take_over(self, before):
        """Where decks merge or part, start at exactly the heights the ones before end at: no step can occur. Kept as differences over places across the deck, 0 to 1."""
        s = self.d["from"]
        l, r = float(at(self.d["left"], s)), float(at(self.d["right"], s))
        u, dz = [], []
        self.before = [p for p in sorted(before, key=lambda p: at(p.d["left"], s)) if min(r, at(p.d["right"], s)) - max(l, at(p.d["left"], s)) > 1]
        for p in self.before:
            a, b = max(l, float(at(p.d["left"], s))), min(r, float(at(p.d["right"], s)))
            if b - a > 1:
                u += [(a - l) / (r - l), (b - l) / (r - l)]
                dz += [float(p.road(s, t) - self.road(s, t)) for t in (a, b)]
        u, dz = [list(v) for v in zip(*sorted(zip(u, dz)))] if u else (u, dz)      # two that overlap
        if u and max(map(abs, dz)) > 0.002:
            self.eased = np.array(u), np.array(dz)

    def hand_over(self, after):
        """The same where a deck parts in two: its surface folds along the line where they part, and ends at exactly the heights they begin at."""
        s = self.d["to"]
        self.parts = sorted(after, key=lambda p: at(p.d["left"], s))
        l, r = float(at(self.d["left"], s)), float(at(self.d["right"], s))
        u, dz = [], []
        for p in sorted(after, key=lambda p: at(p.d["left"], s)):
            a, b = max(l, float(at(p.d["left"], s))), min(r, float(at(p.d["right"], s)))
            if b - a > 1:
                u += [(a - l) / (r - l), (b - l) / (r - l)]
                dz += [float(p.road(s, t) - self.road(s, t)) for t in (a, b)]
        if len(u) > 2:
            self.eased_to = np.array(u), np.array(dz)

    def folds(self, s0, s1):
        """Places across the deck where its surface has a fold between s0 and s1."""
        if any(q.near(s0, s1) for q in self.into.values()):
            return [k / 16 for k in range(1, 16)]             # led to another road's edge: not flat across
        if self.beside and s1 > self.beside[2] - 0.5:
            return [k / 16 for k in range(1, 16)]
        near = [q for q, on in ((self.eased, s0 < self.d["from"] + self.ease), (self.eased_to, s1 > self.d["to"] - self.ease)) if q and on]
        return sorted(u for q in near for u in q[0] if 0.001 < u < 0.999)

    def road(self, s, t):
        d = self.d
        l, r = at(d["left"], s), at(d["right"], s)
        zl, zr = curve(d["z_left"], s), curve(d["z_right"], s)
        if self.foot:
            zl, zr = zl + at(self.foot[0], s), zr + at(self.foot[1], s)
        if self.foot_to:
            zl, zr = zl + at(self.foot_to[1], self.axis.length - s), zr + at(self.foot_to[0], self.axis.length - s)
        if self.bump:
            lift = float(np.interp(s, *self.bump))
            zl, zr = zl + lift, zr + lift
        u = (np.asarray(t, float) - l) / (r - l)
        z = zl + u * (zr - zl)
        if self.eased and s < d["from"] + self.ease:
            z = z + np.interp(u, *self.eased) * (1 - (s - d["from"]) / self.ease)
        if self.eased_to and s > d["to"] - self.ease:
            z = z + np.interp(u, *self.eased_to) * (1 - (d["to"] - s) / self.ease)
        if self.beside:
            z = self.lie_on(s, t, z)
        for q in self.into.values():
            z = q.height(s, t, u, z)
        return z

    def lie_on(self, s, t, z):
        """Where this road's edge runs over the road beside it, before their joint, both are one surface: that one's. Led to it over the 12 m before their walls cross; the rest of the way across it leans over to its own far edge."""
        E, k, cross = self.beside
        w = float(np.clip((s - cross + 12) / 12, 0, 1))
        if w == 0:
            return z
        l, r = float(at(self.d["left"], s)), float(at(self.d["right"], s))
        near, far = (l, r) if k == 0 else (r, l)

        def other(v):                                          # its height there, carried on level outside its edge, and how far inside that edge it is
            q = E.axis.locate(np.array([self.axis.point(s, x) for x in v]))
            a, side = np.clip(q[:, 0], E.d["from"], E.d["to"]), "right" if k == 0 else "left"
            edge = at(E.d[side], a)
            return np.array([float(E.road(x, y)) for x, y in zip(a, np.minimum(q[:, 1], edge) if k == 0 else np.maximum(q[:, 1], edge))]), (edge - q[:, 1]) * (1 if k == 0 else -1)
        if round(s, 3) not in self._lie:
            v = np.linspace(near, far, 17)
            _, deep = other(v)
            m = float(np.interp(0, -deep, v)) if deep[0] > 0 else near
            own = float(self.flat(s, m))
            self._lie[round(s, 3)] = m, float(other([m])[0][0]) - own
        m, dz = self._lie[round(s, 3)]
        v = np.atleast_1d(np.asarray(t, float))
        out = np.atleast_1d(np.array(z, float)).copy()
        inside = (v < m) if k == 0 else (v > m)
        lean = dz * np.clip(1 - (v - m) / (far - m), 0, 1)
        out = out + w * lean
        if inside.any():
            out[inside] = (1 - w) * np.atleast_1d(np.asarray(z, float))[inside] + w * (other(v[inside])[0] - 0.01)
        return out if np.ndim(t) else float(out[0])

    def flat(self, s, t):
        """The surface without the road beside it."""
        keep, self.beside = self.beside, None
        z = self.road(s, t)
        self.beside = keep
        return z

    def under(self, s):
        """The underside's four corners as (t, height), left to right."""
        d = self.d
        l, r = float(at(d["left"], s)), float(at(d["right"], s))
        a, b = l + at(d["web_left"], s), r - at(d["web_right"], s)
        thick = lambda key, least: max(least, float(at(d[key], s)))      # no cut through a joint may leave the deck thinner than it can be
        c = [(l, self.road(s, l) - thick("lip_left", LIP)), (a, self.road(s, a) - thick("depth_left", DEEP)),
             (b, self.road(s, b) - thick("depth_right", DEEP)), (r, self.road(s, r) - thick("lip_right", LIP))]
        for q in self.into.values():                          # inside another road it stays inside that one's deck
            c = [(t, q.lowest(s, t, (t - l) / (r - l), y)) for t, y in c]
        return c

    def soffit(self, s, t):
        c = np.array(self.under(s), float)
        return float(np.interp(t, c[:, 0], c[:, 1]))

    def floor(self, s, t):
        x, z = self.axis.point(s, t)
        g = self.g.height([x], [z])[0]
        return float(g) if np.isfinite(g) else 4.0

    def wall(self, k, s):
        """Height of a side wall and how far its foot slopes out (0 to 1). It takes over from the wall before it within one cast piece, and an open end rises within one piece."""
        d = self.d
        if any(a + 0.01 < s < b - 0.01 for a, b, *_ in self.gaps[k]):
            return 0.0, 0.0                                    # another road runs in here
        if s > self.stop.get(("to", k), np.inf) + 0.01 or s < self.stop.get(("from", k), -np.inf) - 0.01:
            return 0.0, 0.0                                    # it has met the other road's wall
        a, h, f = (d.get("wall_from") or (None, None))[k], d["parapet"][k], d.get("foot", (0, 0))[k]
        a = d["from"] if a is None and self.foot and ("from", k) not in self.walled else a
        if a is not None:
            h = h * float(np.interp(s - a, *RISE)) if s >= a - 1e-6 else 0.0
        if self.foot_to and ("to", k) not in self.walled:
            h = h * float(np.interp(d["to"] - s, *RISE))
        if a is not None:
            return h, f
        if self.before and s < d["from"] + PIECE:
            u, p = (s - d["from"]) / PIECE, self.before[-k]
            return tuple(float(x + (y - x) * u) for x, y in zip(p.wall(k, p.d["to"]), (h, f)))
        return h, f

    def railing(self, k):
        """Whether this side has a steel railing on a low upstand in place of a cast wall."""
        return ("left", "right")[k] in self.d.get("railing", [])

    def parapet(self, s):
        """Heights of the two side walls. A ramp can open diagonally, with one wall starting later."""
        return [self.wall(k, s)[0] for k in (0, 1)]

    def solid(self, s):
        return any(a <= s <= b for a, b in self.d["solid"])


class Turned(Deck):
    """A deck seen from its other end, for what happens at its foot."""

    def __init__(self, D):
        self.alone, self.cutting = D.alone, D.cutting
        self.D, self.d, self.g, self.axis = D, turned(D.d, D.axis.length), D.g, TurnedAxis(D.axis)
        self.foot, self.foot_to, self.eased, self.eased_to, self.before, self.walled = D.foot_to, D.foot, None, None, [], {("from" if e == "to" else "to", 1 - k) for e, k in D.walled}
        L = D.axis.length
        self.bump = self.beside = None
        self.stop = {("from" if e == "to" else "to", 1 - k): L - s for (e, k), s in D.stop.items()}
        self.drops = {("from" if e == "to" else "to", 1 - k) for e, k in D.drops}
        self.into, self.gaps = {}, [[(L - b, L - a, *q) for a, b, *q in D.gaps[1 - k]] for k in (0, 1)]

    def road(self, s, t):
        return self.D.road(self.D.axis.length - s, -np.asarray(t, float))


class Into:
    """The end of a deck that runs into the side of another road. The deck runs on a little way inside that road, just under its surface; over the last metres before the edge its own surface is led to the height of the other one, so there is no step. Its walls stop at that edge, and the other road has no wall in between."""
    LEAD = 14.0                                               # m over which the heights are led together
    UNDER = 0.03                                              # m its surface lies below the other road's inside it

    def __init__(self, D, end, others):
        self.D, self.sign = D, 1 if end == "to" else -1
        d = D.d
        self.u = np.linspace(0, 1, 9)
        inner = np.arange(0, min(d["to"] - d["from"] - 4, 60), 0.2)
        S = [d[end] - self.sign * v for v in inner]
        P = [[D.axis.point(s, at(d["left"], s) + u * (at(d["right"], s) - at(d["left"], s))) for u in self.u] for s in S]
        found = []
        for E in others:                                      # the deck of the other road that most of this end lies in
            q = E.axis.locate(np.array(P).reshape(-1, 2))
            ok = (q[:, 0] > E.d["from"]) & (q[:, 0] < E.d["to"]) & (q[:, 1] > at(E.d["left"], q[:, 0])) & (q[:, 1] < at(E.d["right"], q[:, 0]))
            found.append((int(ok.reshape(len(S), 9).any(0).sum()), E))
        n, self.E = max(found, key=lambda v: v[0])
        if n < 5:
            raise SystemExit("%s %s does not reach into the other road" % (d["id"], end))
        E = self.E
        self.s, self.dz, self.at = np.zeros(9), np.zeros(9), []
        q = E.axis.locate(np.array(P).reshape(-1, 2)).reshape(len(S), 9, 2)
        inside = (q[..., 1] > at(E.d["left"], q[..., 0])) & (q[..., 1] < at(E.d["right"], q[..., 0])) & (q[..., 0] > E.d["from"]) & (q[..., 0] < E.d["to"])
        for i in range(9):
            run = np.flatnonzero(inside[:, i])                 # the first place inside, coming from outside; a road can run on across the other one and out again
            k = min(int(run.max()) + 1, len(S) - 1) if len(run) else 0
            self.s[i] = S[k]
            a, b = q[k, i]
            self.at.append((float(a), float(b)))
        out_ = [("left", "right")[i // 8] for i in (0, 8) if not inside[:, i].any()]
        if out_:                                              # its wall would stop short of the other road's and leave a hole
            raise SystemExit("%s: the %s edge never reaches into %s: carry its axis further along that road" % (d["id"], " and ".join(out_), E.d["id"]))
        self.side = int(np.median([b for _, b in self.at]) > (at(E.d["left"], self.at[4][0]) + at(E.d["right"], self.at[4][0])) / 2)
        last = max(self.sign * self.s) + 1.0                   # no further into the other road than it takes to be inside all across
        new = self.sign * min(last, self.sign * d[end])
        d["solid"] = [[max(a, new) if self.sign < 0 else a, min(b, new) if self.sign > 0 else b] for a, b in d["solid"] if (a < new if self.sign > 0 else b > new)]
        d[end] = new

    def settle(self):
        """Once the other road's heights are final."""
        l, r = (at(self.D.d[k], self.s) for k in ("left", "right"))
        self.dz = np.zeros(9)
        self.dz = np.array([self.over(s, a + u * (b - a)) - float(self.D.road(s, a + u * (b - a))) for s, a, b, u in zip(self.s, l, r, self.u)])
        self.ready = True

    ready = False

    def over(self, s, t):
        """The other road's surface at a place of this deck, its edge carried on outwards."""
        (a, b), = self.E.axis.locate(self.D.axis.point(s, t))
        a = float(np.clip(a, self.E.d["from"], self.E.d["to"]))
        return float(self.E.road(a, np.clip(b, at(self.E.d["left"], a), at(self.E.d["right"], a))))

    def height(self, s, t, u, z):
        if not self.ready:
            return z
        u, t = np.broadcast_arrays(np.asarray(u, float), np.asarray(t, float))
        past = (s - np.interp(u, self.u, self.s)) * self.sign  # m beyond the other road's edge
        if past.max() < -self.LEAD:
            return z
        x = np.clip(1 + past / self.LEAD, 0, 1)
        z = np.array(z + np.interp(u, self.u, self.dz) * x * x * (3 - 2 * x), float)
        for i in np.ndindex(z.shape):
            if past[i] > 0:
                z[i] = self.over(s, float(t[i])) - self.UNDER * min(1.0, float(past[i]) / 0.6)
        return z if z.shape else float(z)

    def near(self, s0, s1):
        """Whether a stretch lies where the surface is led to the other road."""
        return max((v - w) * self.sign for v in (s0, s1) for w in self.s) > -self.LEAD

    def lowest(self, s, t, u, y):
        """The underside, kept within the other road's deck where this one runs inside it."""
        if not self.ready or (s - np.interp(u, self.u, self.s)) * self.sign < 0:
            return y
        (a, b), = self.E.axis.locate(self.D.axis.point(s, t))
        a = float(np.clip(a, self.E.d["from"], self.E.d["to"])); b = float(np.clip(b, at(self.E.d["left"], a), at(self.E.d["right"], a)))
        return min(max(y, self.E.soffit(a, b) + 0.05), self.over(s, t) - 0.12)

    def wall_end(self, k):
        """Where this deck's own wall stops: just inside the back of the other road's wall."""
        return float(self.s[0 if k == 0 else -1]) + self.sign * 0.15


class Beyond:
    """The deck on the other side of a cross-section shared by two sites, in this site's coordinates. Only read at that cross-section."""

    def __init__(self, D, s, own, shift, fit):
        k = lambda v: [[own, float(at(v, s)) + shift]]
        self.D, self.s, self.shift, self.fit = D, s, shift, fit
        self.d = {"id": D.d["id"], "from": own, "to": own, "left": k(D.d["left"]), "right": k(D.d["right"]), "rail": D.d.get("rail", []), "parapet": D.d["parapet"]}

    def road(self, s, t):
        return self.D.road(self.s, np.asarray(t, float) - self.shift)

    def wall(self, k, s):
        return self.D.wall(k, self.s)


class Site:
    """Everything known about one site: its file with the hand edits laid over it, its axis, its decks."""

    def __init__(self, name, ground, edits=True):
        self.name, self.spec = name, load(name)
        self.axis = site_axis(name, self.spec)
        fit = self.spec["fit"]
        for e in self.spec["edits"] if edits else []:
            spots, hit = self.axis.locate(e["at"]), set()
            for d in fit["decks"]:
                for n, (s, t) in enumerate(spots):
                    if d["from"] <= s <= d["to"] and at(d["left"], s) < t < at(d["right"], s):
                        d.update(e["set"]); hit.add(n)
            if len(hit) < len(spots):
                raise SystemExit("%s: an edit meets no deck: %s" % (name, e["at"]))
        self.decks = {d["id"]: Deck(d, ground, self.axis, bool(self.spec["site"].get("alone")), bool(self.spec["site"].get("covered"))) for d in fit["decks"]}
        self.slips = []
        for q in fit.get("approaches", []):
            D, end = self.decks[q["deck"]], q.get("end", "from")
            a = Approach(q, ground, D if end == "from" else Turned(D), self.axis)
            self.slips.append(a)
            on = sorted([c for c in fit["carriageways"] if abs(c[end] - D.d[end]) < 1], key=lambda c: at(c["left"], D.d[end]))
            a.noses = [[self.axis.point(D.d[end], float(at(c[k], D.d[end]))) for c, k in ((x, "right"), (y, "left"))] for x, y in zip(on, on[1:])] if D.d.get("median") else []
            for k in (0, 1) if q.get("walls") else ():
                if a.sides[k]:
                    D.walled.add((end, k if end == "from" else 1 - k))
        ground_ = self.spec["site"].get("ground", [])
        for D in self.decks.values():
            if "from" in self.spec["site"].get("open", []) and D.d["from"] == min(E.d["from"] for E in self.decks.values()):
                D.foot = None                                 # the road goes on there, but the game has solid ground in its way: it stops at an open end
            on_ = ground_ + ([[D.d["from"], D.d["from"] + 20]] if D.foot and D.alone else []) + ([[D.d["to"] - 20, D.d["to"]]] if D.foot_to and D.alone else [])
            if on_ and not D.cutting:
                D.clear_ground(on_)
            if self.spec["site"].get("alone"):                # the others have the starts of their walls from the survey
                D.street_ends(ground_)


def network(ground, edits=True):
    """All sites, joined where they share a cross-section: the deck that starts there takes over the line, the height and the walls of the one that ends there."""
    sites = {f.stem: Site(f.stem, ground, edits) for f in sorted(SITES.glob("*.json")) if load(f.stem)["fit"]}
    links = [q for a, s, b, u, dt in ties() for q in ((a, s, b, u, dt), (b, u, a, s, -dt))]      # this site, s, the other one, s there, t there minus t here
    for S in sites.values():
        for D in sorted(S.decks.values(), key=lambda D: D.d["from"]):
            D.after = []
        for D in sorted(S.decks.values(), key=lambda D: D.d["from"]):
            if D.d.get("joint_from"):
                D.first = [p for p in S.decks.values() if p.d.get("joint_to") and abs(p.d["to"] - D.d["from"]) < 0.1]
    done = set()
    order = [S.name for S in sites.values()]
    for name, s, other, u, dt in links:                       # lines first: heights are taken over along them
        if name not in sites or other not in sites:
            continue
        for D in sites[name].decks.values():
            if D.d.get("joint_from") and abs(D.d["from"] - s) < 0.1:
                for p in sites[other].decks.values():
                    if p.d.get("joint_to") and abs(p.d["to"] - u) < 0.1:
                        B = Beyond(p, u, D.d["from"], -dt, sites[other].spec["fit"])
                        l, r = (float(at(D.d[k], s)) for k in ("left", "right"))
                        if min(r, at(B.d["right"], s)) - max(l, at(B.d["left"], s)) < 1:
                            continue
                        for k in ("left", "right"):          # both walls are led to one place and one direction at the joint, read a few metres inside on either side
                            X, Y = sites[name].axis, sites[other].axis
                            b0, b1 = (np.asarray(Y.point(u - w, float(at(p.d[k], u - w)))) for w in (9.0, 3.0))
                            d0, d1 = (np.asarray(X.point(s + w, float(at(D.d[k], s + w)))) for w in (3.0, 9.0))
                            unit = lambda v: v / np.hypot(*v)
                            o, f_, r_ = X.frame(s)
                            v = float((b1 + 3 * unit(b1 - b0) - o) @ r_)
                            step, first = abs(v - float((d0 - 3 * unit(d1 - d0) - o) @ r_)), min if k == "left" else max
                            twins = [q.d[k] for q in sites[name].decks.values() if q.d.get("joint_from") and abs(q.d["from"] - s) < 0.1] + [[[0, float(at(q.d[k], u)) - dt]] for q in sites[other].decks.values() if q.d.get("joint_from") and abs(q.d["from"] - u) < 0.1]
                            outer = abs(at(D.d[k], s) - first(float(at(q, s)) for q in twins)) < 0.01
                            if step < (3.0 if outer else 1.0):
                                run = unit(unit(b1 - b0) + unit(d1 - d0))
                                for axis_, q, e, t_, sign, room in ((Y, p, u, v + dt, -1, u - p.d["from"]), (X, D, D.d["from"], v, 1, D.d["to"] - s)):
                                    _, f_, r_ = axis_.frame(e)
                                    w0, w1 = (np.asarray(axis_.point(e + h, t_)) for h in (-0.25, 0.25))
                                    slope = float(run @ r_ / (run @ f_)) * float(np.hypot(*(w1 - w0))) / 0.5
                                    q.d[k] = np.array(bring(np.asarray(q.d[k]).tolist(), e, sign, t_, slope, room / 2))
                            else:                             # a wall that starts here: straight from the first place where the cut is whole
                                D.d[k] = np.array(bring(np.asarray(D.d[k]).tolist(), D.d["from"], 1, *lead(D.d[k], D.d["from"], 1), (D.d["to"] - s) / 2))
                        B = Beyond(p, u, D.d["from"], -dt, sites[other].spec["fit"])
                        D.first = D.first + [B]; p.after.append(Beyond(D, D.d["from"], u, dt, sites[name].spec["fit"]))
    for S in sites.values():
        for D in S.decks.values():
            D.hand_over([q for q in S.decks.values() if any(p is D for p in getattr(q, "first", []))] + D.after)

    for S in sites.values():                                  # roads that run into the side of another one
        for end, other in S.spec["site"].get("onto", {}).items():
            D = max(S.decks.values(), key=lambda D: D.d["to"] if end == "to" else -D.d["from"])
            q = D.into[end] = Into(D, end, list(sites[other].decks.values()))
            D.d["joint_" + end] = "side"
            if end == "from":
                D.foot = None
            else:
                D.foot_to = None
            D.drops = {q_ for q_ in D.drops if q_[0] != end}
            u = sorted(q.at[i][0] for i in (0, -1))
            q.E.gaps[q.side].append([u[0] + THICK / 2, u[1] - THICK / 2, D, end])

    for S in sites.values():
        for E in S.decks.values():
            close_noses(E)

    def take(D):                                              # in the order the road runs, across sites
        if id(D) in done:
            return
        done.add(id(D))
        for p in getattr(D, "first", []):
            take(getattr(p, "D", p))
        if getattr(D, "first", None):
            D.take_over(D.first)
    for n in order:
        for D in sites[n].decks.values():
            take(D)
    waiting = [q for S in sites.values() for D in S.decks.values() for q in D.into.values()]
    while waiting:                                            # first the ones onto a road that waits for nothing itself
        ready = [q for q in waiting if all(p.ready for p in q.E.into.values())]
        for q in ready or waiting:
            q.settle()
        waiting = [q for q in waiting if not q.ready]
    return sites


def close_noses(E):
    """Where two roads run into one, the walls between them meet. If they cross before the joint, both stop at the crossing: the rest would stand in the other road's lanes. If they do not touch by then, both run straight on until they do."""
    s0 = E.d["from"]
    before = sorted(getattr(E, "first", []), key=lambda p: at(p.d["left"], p.d["to"]))
    for a, b in zip(before, before[1:]):
        A, B = (getattr(p, "D", p) for p in (a, b))
        if E.d.get("inner") or not (min(at(E.d["right"], s0), at(b.d["right"], s0)) - max(at(E.d["left"], s0), at(a.d["left"], s0)) > 1):
            continue
        ends = [(X, X.d["to"], side) for X, side in ((A, "right"), (B, "left"))]
        gap = float(at(b.d["left"], s0) - at(a.d["right"], s0))
        if gap < 0.05:
            S = [np.arange(max(X.d["from"], s - 60), s + 0.01, 0.25) for X, s, _ in ends]
            P = [np.array([X.axis.point(v, float(at(X.d[side], v))) for v in q]) for (X, _, side), q in zip(ends, S)]
            hit = LineString(P[0]).intersection(LineString(P[1]))
            if hit.is_empty:
                continue
            hit = min(getattr(hit, "geoms", [hit]), key=lambda g: g.distance(LineString(P[0][:2])))      # the first place, coming along the road
            hit = np.array(hit.coords[0])
            for (X, s, side), q, p in zip(ends, S, P):
                v = float(q[np.hypot(*(p - hit).T).argmin()])
                if s - v > 0.5:
                    X.stop["to", int(side == "right")] = v
            wide = [float(at(X.d["right"], s) - at(X.d["left"], s)) for X, s, _ in ends]
            k = int(wide[1] < wide[0])                         # the narrower road lies on the other one
            X, Y = ends[k][0], ends[1 - k][0]
            if ("to", 1 - k) in X.stop:
                X.beside = Y, 1 - k, X.stop["to", 1 - k]
            continue
        lines = []                                            # both walls straight on, in this deck's coordinates
        for X, s, side in ends:
            p, q = (np.asarray(X.axis.point(v, float(at(X.d[side], v)))) for v in (s - 6, s - 0.01))
            w = (q - p) / np.hypot(*(q - p))
            r_ = E.axis.locate(np.array([q + w * m for m in np.arange(0, TOUCH + 1, 0.5)]))
            lines.append(r_[np.argsort(r_[:, 0])])
        S = np.arange(s0, min(s0 + TOUCH, E.d["to"] - 4), 0.5)
        l, r = (np.interp(S, v[:, 0], v[:, 1]) for v in lines)
        met = np.flatnonzero(r - l < 0.02)
        if not len(met):
            print("%s: the walls between two roads do not close within %.0f m" % (E.d["id"], TOUCH))
            continue
        n = int(met[0]) + 1
        if n < 4:
            continue
        room = np.minimum(l - at(E.d["left"], S), at(E.d["right"], S) - r)[:n] - 2 * WALL      # clear width of the lanes beside the nose
        tight = np.flatnonzero(room < LANE)
        blunt = len(tight) > 0 and tight[0] > 3
        if blunt:
            n = int(tight[0])                                  # a blunt nose rather than a lane too narrow for a bus
        else:
            l[n - 1] = r[n - 1] = (l[n - 1] + r[n - 1]) / 2
        E.d["inner"], E.d["median"] = [{"from": s0, "to": float(S[n - 1]), "height": 1.0, "solid": blunt, "left": [[float(u), float(v) - WALL] for u, v in zip(S[:n], l)], "right": [[float(u), float(v) + WALL] for u, v in zip(S[:n], r)]}], None


def spans(lo, hi, breaks, step):
    s = np.unique(np.round(np.r_[np.arange(lo, hi, step), hi, [b for b in breaks if lo < b < hi]], 2))
    return s[np.r_[True, np.diff(s) > 0.05]]


def build(site, level, ground):
    axis, fit, decks, M = site.axis, site.spec["fit"], site.decks, Mesh()
    at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
    slips = site.slips
    led = {(q["deck"], q.get("end", "from")) for q in fit.get("approaches", [])}
    for D in decks.values():
        d = D.d
        breaks = ([d["from"] + D.ease] if D.eased else []) + ([d["to"] - D.ease] if D.eased_to else [])
        if level == "Near":                                    # where the surface eases and folds, a cut every metre: paint lies close on it
            breaks += (np.arange(d["from"], d["from"] + D.ease, 1.0).tolist() if D.eased else []) + (np.arange(d["to"] - D.ease, d["to"], 1.0).tolist() if D.eased_to else [])
        breaks += [b[0] for key in ("left", "right") for a, b, c in zip(d[key], d[key][1:], d[key][2:]) if abs((c[1] - b[1]) / (c[0] - b[0]) - (b[1] - a[1]) / (b[0] - a[0])) > 0.15]      # the corners of a slanted mouth
        breaks += [k for k in np.arange(d["from"], d["from"] + 50, 1.0) if k < d["to"]] if D.foot and level == "Near" else []      # close over the ground it leaves
        breaks += [k for k in np.arange(d["to"] - 50, d["to"], 1.0) if k > d["from"]] if D.foot_to and level == "Near" else []
        breaks += [k for k in np.arange(0, d["to"], PART)] + [k for k in d.get("wall_from") or () if k]
        breaks += [k for ab in d["solid"] for k in ab] + [k for q in fit["carriageways"] for k in (q["from"], q["to"])]
        breaks += [k for side in D.gaps for q in side for k in q[:2]]      # a side wall opens for another road
        breaks += list(D.stop.values())
        if D.beside and level == "Near":
            breaks += np.arange(D.beside[2] - 12, d["to"], 1.0).tolist()
        for q in D.into.values():                             # close cuts where the surface is led to another road's edge
            a, b = sorted((min(q.s * q.sign) * q.sign, d["to" if q.sign > 0 else "from"]))
            breaks += np.arange(a, b, 0.5 if level == "Near" else 1.0).tolist() + np.arange(a - q.LEAD, b + q.LEAD, 1.0 if level == "Near" else 3.0).tolist()
        S = spans(d["from"], d["to"], breaks, STEP[level])
        for n, (s0, s1) in enumerate(zip(S, S[1:])):
            mid = (s0 + s1) / 2
            M.part(mid)
            hp = D.parapet(mid)
            solid = D.solid(mid)
            up, f = np.array([0, 1.0, 0]), axis.frame(mid)
            right = np.array([f[2][0], 0, f[2][1]])

            def ring(s):
                c = D.under(s)
                if solid:                                     # a ramp: plain walls down into the ground
                    c = [(t, min(D.floor(s, t) - FOOT, D.road(s, t) - 0.3)) for t in (c[0][0], c[0][0], c[3][0], c[3][0])]
                l, r = c[0][0], c[3][0]                       # the walls stand on top of this box
                zl, zr = D.road(s, l), D.road(s, r)
                return [(l + WALL, D.road(s, l + WALL)), (l, zl), (l, zl)] + c + [(r, zr), (r, zr), (r - WALL, D.road(s, r - WALL))]
            A, B = ring(s0), ring(s1)
            faces = [up, up, -right, None, None, None, right, up, up]
            for k in range(len(A) - 1):
                o = faces[k]
                if o is None:                                 # lower faces: outward is away from the middle of the box
                    t, y = (A[k][0] + A[k + 1][0]) / 2, (A[k][1] + A[k + 1][1]) / 2
                    m = (A[2][0] + A[7][0]) / 2
                    o = right * (t - m) * (0.2 if k != 4 else 0) - up * 0.5
                low = "highway_concrete" if hp[0 if k < 4 else 1] else "deck_asphalt" if k in (0, 1, 7, 8) else "riser_shadow"      # an open side: road to the edge, no wall to bump into
                if abs(A[k][0] - A[k + 1][0]) + abs(A[k][1] - A[k + 1][1]) > 1e-3 or abs(B[k][0] - B[k + 1][0]) + abs(B[k][1] - B[k + 1][1]) > 1e-3:
                    M.quad(low, at3(s0, *A[k]), at3(s1, *B[k]), at3(s1, *B[k + 1]), at3(s0, *A[k + 1]), o)
            for s, R, sign, edge in ((s0, A, -1, n == 0 or solid != D.solid(s0 - 0.5)), (s1, B, 1, n == len(S) - 2 or solid != D.solid(s1 + 0.5))):
                if edge and not (s in (S[0], S[-1]) and ("from" if s == S[0] else "to") in D.into):      # close the end of the box
                    out = sign * np.array([f[1][0], 0, f[1][1]])
                    hidden = 0.0 if s in (S[0], S[-1]) and not d.get("joint_from" if s == S[0] else "joint_to") else 0.15      # an edge level with the asphalt would catch the bus
                    M.fan("riser_shadow" if (D.foot and s == S[0]) or (D.foot_to and s == S[-1]) else "highway_concrete", [at3(s, R[k][0], R[k][1] - (hidden if k in (0, 9) else 0)) for k in (3, 4, 5, 6, 9, 0)], out)
            if D.foot and (d["id"], "from") not in led:      # an open mouth runs out onto the street
                ground_ = lambda s, t: at3(s, t, float(D.g.height(*np.array([axis.point(s, t)]).T)[0]) + 0.01)
                for k, side, sign in ((0, "left", -1), (1, "right", 1)):
                    e0, e1 = at(d[side], s0), at(d[side], s1)
                    joined = any(a - 0.01 < mid < b + 0.01 for a, b, *_ in D.gaps[k]) or any(q[1] == k and (mid - v) * (1 if q[0] == "to" else -1) > 0 for q, v in D.stop.items())
                    paved = D.alone and D.g.cls(*np.array([axis.point(s_, e_ + sign * v) for s_, e_ in ((s0, e0), (s1, e1)) for v in (0.5, FLARE)]).T).tolist() != [1] * 4      # a pavement beside it: the asphalt stops at the kerb
                    if not hp[k] and not joined and not paved and max(D.road(s_, e_) - ground_(s_, e_)[1] for s_, e_ in ((s0, e0), (s1, e1))) < DROP:      # not where another road joins, nor up in the air
                        M.quad("deck_asphalt", at3(s0, e0, D.road(s0, e0)), at3(s1, e1, D.road(s1, e1)), ground_(s1, e1 + sign * FLARE), ground_(s0, e0 + sign * FLARE), up)
            # the road: asphalt from wall to wall (photos of March 2022), a raised median between two mapped carriageways
            lo, hi = (lambda s: at(d["left"], s) + WALL), (lambda s: at(d["right"], s) - WALL)
            own = sorted((q for q in fit["carriageways"] if q["from"] <= mid <= q["to"] and lo(mid) - 1 < (at(q["left"], mid) + at(q["right"], mid)) / 2 < hi(mid) + 1), key=lambda q: at(q["left"], mid))
            edges = [lo] + [(lambda s, q=q, k=k: float(np.clip(at(q[k], s), lo(s), hi(s)))) for q in own for k in ("left", "right")] + [hi]
            if not own:
                edges = [lo, lo, hi, hi]
            strips = []
            for k in range(len(edges) - 1):                   # a strip is drawn in pieces where the deck is folded under it
                cut = [edges[k]]
                for u in D.folds(s0, s1):
                    e = lambda s, u=u, k=k: float(np.clip(at(d["left"], s) + u * (at(d["right"], s) - at(d["left"], s)), edges[k](s), edges[k + 1](s)))
                    if not (len(edges) - 2 > k > 0 == k % 2 and d.get("median")):
                        cut.append(e)
                cut.append(edges[k + 1])
                strips += [(k, a, b) for a, b in zip(cut, cut[1:])]
            for k, a, b in strips:
                if b(s0) - a(s0) < 1e-3 and b(s1) - a(s1) < 1e-3:
                    continue
                median = k % 2 == 0 and 0 < k < len(edges) - 2 and d.get("median") and b(mid) - a(mid) > 0.25
                name = "highway_concrete" if median else "deck_asphalt"
                h = d["median"] if median else 0.0
                P = [at3(s, e(s), D.road(s, e(s)) + h) for s, e in ((s0, a), (s1, a), (s1, b), (s0, b))]
                M.quad(name, *P, up)
                if median:
                    for (p, q), o, e in (((P[0], P[1]), -right, a), ((P[3], P[2]), right, b)):
                        M.quad(name, p, q, at3(s1, e(s1), D.road(s1, e(s1))), at3(s0, e(s0), D.road(s0, e(s0))), o)
                    for s, sign, (p, q) in ((s0, -1, (P[0], P[3])), (s1, 1, (P[1], P[2]))):
                        M.quad(name, p, q, at3(s, b(s), D.road(s, b(s))), at3(s, a(s), D.road(s, a(s))), sign * np.array([f[1][0], 0, f[1][1]])) if s in (S[0], S[-1]) or any(abs(s - q_[e_]) < 0.1 for q_ in fit["carriageways"] for e_ in ("from", "to")) else None
        if level == "Near":
            for end in ("from", "to"):                        # movement joint where decks take over from one another
                if d.get("joint_" + end) and end not in D.into:
                    s = d[end]; M.part(s + (0.1 if end == "from" else -0.1)); s2 = s + (0.1 if end == "from" else -0.1)
                    l, r = at(d["left"], s) + WALL, at(d["right"], s) - WALL
                    M.quad("riser_shadow", *(at3(q, t, D.road(q, t) + 0.012) for q, t in ((s, l), (s2, l), (s2, r), (s, r))), np.array([0, 1.0, 0]))
        for V, end in ([(D, "from")] if D.foot else []) + ([(Turned(D), "to")] if D.foot_to else []):
            if (d["id"], end) not in led:                     # the end of the road runs out onto the street
                e, s0, x = V.d, V.d["from"], V.axis
                M.part(d[end] + (0.1 if end == "from" else -0.1))
                hp = [h if ("from", k) not in V.drops else 0.0 for k, h in enumerate(V.parapet(s0 + 0.01))]
                T_ = np.linspace(at(e["left"], s0) + (WALL if hp[0] else 0), at(e["right"], s0) - (WALL if hp[1] else 0), 13)
                rim = [(lambda p, t=t: (p[0], float(V.road(s0, t)), p[1]))(x.point(s0, t)) for t in T_]
                rows = run_out(M, V.g, rim, -np.asarray(x.frame(s0)[1]), most=4.0 if D.cutting else 12.0)      # a road in a cutting starts level with its street: no long strip over the pavement beside it
                for _, k in sorted(q for q in V.drops if q[0] == "from"):
                    wing(M, V, k, rows[-k], level, d[end] + (0.1 if end == "from" else -0.1))
        walls(M, D, decks, level, axis)
    for q in cuttings(site, ground):
        q.build(M)
    for q in slips:
        D, s = q.ramp, q.ramp.d["from"]                       # the ramp's first edge runs out onto the bank road, so the bus meets no step
        lo, hi = at(D.d["left"], s) + WALL, at(D.d["right"], s) - WALL
        if len([o for o in slips if o.d["deck"] == q.d["deck"] and o.d.get("end") == q.d.get("end")]) > 1:      # two roads share this ramp: each its own part
            u = sorted(D.axis.locate(q.axis.point(q.axis.length, at(q.d[k], q.axis.length)))[0, 1] for k in ("left", "right"))
            lo, hi = max(lo, u[0]), min(hi, u[1])
        T_ = np.linspace(lo, hi, 7)
        def bank(t):
            p = D.axis.point(s - FLARE, t)
            return p[0], q.height(*q.axis.locate(p)[0]) - 0.01, p[1]
        M.part(q.place(D.axis.point(s, float(T_.mean()))))
        on_ = lambda t: (lambda p: (p[0], float(D.road(s, t)), p[1]))(D.axis.point(s, t))
        for a, b in zip(T_, T_[1:]):
            M.quad("deck_asphalt", bank(a), on_(a), on_(b), bank(b), np.array([0, 1.0, 0]))
        q.build(M, STEP[level] / 2)
        if q.d.get("walls"):
            q.walls(M, level, [o for o in slips if o is not q])
    for c in fit["columns"]:
        M.part(c["s"])
        column(M, c, decks[c["deck"]], ground)
    if level == "Near":
        lanes(M, site, slips)
    return M, slips


def cuttings(site, ground):
    """Where the game's ground stands above a road of this site. Worked out once, when all heights are final."""
    if not hasattr(site, "cuttings"):
        site.cuttings = [Cutting(site, D, ground, pieces) for D in site.decks.values()] if site.spec["site"].get("cutting") else []
    return site.cuttings


def pieces(lo, hi, level):
    """Ends of the straight pieces a wall is cast in, the last one longer if need be."""
    s = np.arange(lo, hi - STEP[level] / 2, STEP[level])
    if level == "Far" and hi - lo > PIECE:                    # keep the short piece in which a wall takes over from the one before it
        s = np.unique(np.r_[s, lo + PIECE])
    return [float(v) for v in s if hi - v > 0.5] + [float(hi)]


def walls(M, D, decks, level, axis):
    """Every wall on one deck: the two along its sides, and the ones that run on from the decks before it. A row of straight cast pieces, so a wall can only bend at a joint."""
    d, up = D.d, np.array([0, 1.0, 0])

    def line(S, f):                                           # straight from joint to joint
        v = [float(f(s)) for s in S]
        return lambda q: float(np.interp(q, S, v))

    after = [q for q in decks.values() if D in q.before] + D.after
    at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
    ahead = lambda s, sign: sign * np.array([axis.frame(s)[1][0], 0, axis.frame(s)[1][1]])
    for k, side in enumerate(("left", "right")):
        lo = (d.get("wall_from") or (None, None))[k]
        lo, hi = D.into["from"].wall_end(k) if "from" in D.into else d["from"] if lo is None else lo, D.into["to"].wall_end(k) if "to" in D.into else d["to"]
        lo, hi = max(lo, D.stop.get(("from", k), lo)), min(hi, D.stop.get(("to", k), hi))
        runs = []
        for a, b, *_ in sorted(D.gaps[k], key=lambda q: q[0]):
            runs.append((lo, min(a, hi))); lo = max(b, lo)
        for lo, hi in [q for q in runs + [(lo, hi)] if q[1] - q[0] > 0.6]:
            S = pieces(lo, hi, level) if hi - lo > 1 else [lo, hi]
            back = line(S, lambda s: at(d[side], s))
            if D.railing(k):
                wall(M, D, S, back, 1 - 2 * k, lambda s: (UPSTAND * min(1.0, D.wall(k, s)[0]), 0.0), lambda s: THICK, level, axis)
                for h in RAILS:
                    rail(M, D, S, lambda s: back(s) + (1 - 2 * k) * THICK / 2, lambda s: D.road(s, back(s)) + UPSTAND * min(1.0, D.wall(k, s)[0]), axis, False, False, d.get("rail_look", "rail_galvanised"), h, level == "Near" and h == max(RAILS))
                continue
            wall(M, D, S, back, 1 - 2 * k, lambda s: D.wall(k, s), lambda s: THICK, level, axis)
            if level == "Near" and side in d.get("rail", []):
                on = lambda q, s: side in q.d.get("rail", []) and abs(float(at(q.d[side], s)) - back(s)) < 0.4
                rail(M, D, S, lambda s: back(s) + (1 - 2 * k) * THICK / 2, lambda s: D.road(s, back(s)) + D.wall(k, s)[0], axis,
                     any(on(q, S[0]) for q in D.before), any(on(q, S[-1]) for q in after), d.get("rail_look", "rail_galvanised"))
    for a, b in zip(D.parts, D.parts[1:]):                    # between two roads that part, a wall across the end of the deck, from one road's wall to the other's
        s1 = d["to"]
        t0, t1 = float(at(a.d["right"], s1)) - THICK, float(at(b.d["left"], s1)) + THICK
        if t1 - t0 > 2 * THICK + 0.1:
            M.part(s1 - 0.1)
            T_ = np.linspace(t0, t1, max(2, int(np.ceil((t1 - t0) / PIECE)) + 1))
            low = lambda s, t: at3(s, t, float(D.road(s1, t)))
            for x, y in zip(T_, T_[1:]):
                h = np.array([0, 1.0, 0])
                P, Q = [np.array(low(s, t), float) for s, t in ((s1 - THICK, x), (s1 - THICK, y))], [np.array(low(s, t), float) for s, t in ((s1 + 0.02, x), (s1 + 0.02, y))]
                M.quad("highway_concrete", P[0], P[1], P[1] + h, P[0] + h, ahead(s1, -1))
                M.quad("highway_concrete", Q[0] - h * 0.6, Q[1] - h * 0.6, Q[1] + h, Q[0] + h, ahead(s1, 1))
                M.quad("highway_concrete", P[0] + h, P[1] + h, Q[1] + h, Q[0] + h, up)
    for q in d.get("inner", []):
        S = pieces(q["from"], q["to"], level)
        a, b = D.before[0], D.before[1]
        for a, b in zip(D.before, D.before[1:]):              # the two decks whose walls these are
            if abs(at(a.d["right"], S[0]) - THICK - at(q["left"], S[0])) < 0.1:
                break
        face = [line(S, lambda s: at(q[side], s)) for side in ("left", "right")]
        thick = lambda s: min(THICK, (face[1](s) - face[0](s)) / 2)
        back = [lambda s: face[0](s) + thick(s), lambda s: face[1](s) - thick(s)]
        gap = lambda s: back[1](s) - back[0](s)
        for k, p in ((0, a), (1, b)):
            first = p.wall(1 - k, p.d["to"])
            own = (q["height"], 1.0)
            wall(M, D, S, back[k], -1 if k == 0 else 1, lambda s: tuple(x + (y - x) * min(1, (s - S[0]) / PIECE) for x, y in zip(first, own)), thick, level, axis)
        H = lambda s: q["height"] + (min(p.wall(j, p.d["to"])[0] for p, j in ((a, 1), (b, 0))) - q["height"]) * max(0, 1 - (s - S[0]) / PIECE)
        on = lambda s, k, h: at3(s, back[k](s), float(D.road(s, back[k](s))) + h)
        shut = [bool(q.get("solid")) or gap(s0) < CAP and gap(s1) < CAP for s0, s1 in zip(S, S[1:])]
        shut = [v and all(shut[i:]) for i, v in enumerate(shut)]      # closed on top from the first piece where they stand close for good
        for i, (s0, s1) in enumerate(zip(S, S[1:])):
            M.part((s0 + s1) / 2)
            if gap(s0) > 0.01 or gap(s1) > 0.01:              # closed on top, or a low concrete floor between them
                h = H if shut[i] else (lambda s: 0.1)
                M.quad("highway_concrete", on(s0, 0, h(s0)), on(s1, 0, h(s1)), on(s1, 1, h(s1)), on(s0, 1, h(s0)), up)
            for s, sign, end in ((s0, -1, i == 0 or shut[i] != shut[i - 1]), (s1, 1, i == len(S) - 2)):
                if end and gap(s) > 0.01:                     # a cross wall from one to the other: before the drop at the joint, where the top closes, and at the nose
                    t = sign * THICK if not shut[i] else 0.0
                    y = H(s)
                    s += sign * 0.02 if i == 0 and sign < 0 else 0      # just in front of the end of the deck below, and well down over it
                    M.quad("highway_concrete", on(s, 0, -0.6), on(s, 1, -0.6), on(s, 1, y), on(s, 0, y), ahead(s, sign))
                    if t:
                        M.quad("highway_concrete", on(s - t, 0, 0), on(s - t, 1, 0), on(s - t, 1, y), on(s - t, 0, y), ahead(s, -sign))
                        M.quad("highway_concrete", on(s, 0, y), on(s, 1, y), on(s - t, 1, y), on(s - t, 0, y), up)
        if level == "Near" and "barrier" in d.get("rail", []) and gap(S[-1]) < 0.6:      # one rail where they stand back to back; on open walls there is none
            s = [v for v in S if all(gap(x) < 0.6 for x in S if x >= v)]
            mid = lambda v: (back[0](v) + back[1](v)) / 2
            rail(M, D, s, mid, lambda v: float(D.road(v, mid(v))) + q["height"], axis, False, False)


def wall(M, D, S, back, sign, shape, thick, level, axis, place=None):
    """One wall: upright at the back, a sloped foot towards the road, straight from joint to joint, a thin dark gap between the pieces."""
    def ring(s):
        h, foot = shape(s)
        b, t = back(s), thick(s)
        pts = [(b, 0.0), (b, h)] + [(b + sign * max(0.02, t + u * (foot if u > 0 else 1)), h if y is None else min(y, h) or -0.04) for u, y in reversed(SIDE)]
        out = []
        for u, y in pts:
            p = axis.point(s, u)
            out.append((float(p[0]), float(D.road(s, u)) + y, float(p[1])))
        return out
    up = np.array([0, 1.0, 0])
    for i, (s0, s1) in enumerate(zip(S, S[1:])):
        M.part(place(axis.point((s0 + s1) / 2, 0)) if place else (s0 + s1) / 2)
        r = axis.frame((s0 + s1) / 2)[2]
        r = np.array([r[0], 0, r[1]]) * sign
        cut = [s0, s1, s1] if level == "Far" or i == len(S) - 2 else [s0, s1 - JOINT, s1]
        for a, b, name in ((cut[0], cut[1], "highway_concrete"), (cut[1], cut[2], "deck_asphalt")):
            if b - a > 1e-6:
                A, B = ring(a), ring(b)
                for j in range(len(A) - 1):
                    M.quad(name, A[j], B[j], B[j + 1], A[j + 1], -r if j == 0 else up if j == 1 else r + up * 0.3)
        for s, e, end in ((s0, -1, i == 0), (s1, 1, i == len(S) - 2)):
            if end:
                f, R = axis.frame(s)[1], ring(s)
                out = e * np.array([f[0], 0, f[1]])           # in level bands: back edge, road side
                low = lambda y, k: tuple(np.array(R[0]) + (np.array(R[1]) - np.array(R[0])) * y)
                h = max(1e-6, R[1][1] - R[0][1])
                side = R[2:]
                backs = [tuple(np.array(R[0]) + (np.array(R[1]) - np.array(R[0])) * float(np.clip((p[1] - R[0][1]) / h, 0, 1))) for p in side]
                for j in range(len(side) - 1):
                    M.quad("highway_concrete", backs[j], side[j], side[j + 1], backs[j + 1], out)


def rail(M, D, S, t, base, axis, on_before, on_after, name="rail_galvanised", h=RAIL["height"], posts=True):
    """One steel rail on short posts beside the joints of a wall. It runs on where the next deck carries it on, and otherwise turns down onto the wall: it never ends in the air."""
    up = np.array([0, 1.0, 0])
    if S[-1] - S[0] < 1.6:
        return
    lo, hi = S[0] + (0 if on_before else 0.3), S[-1] - (0 if on_after else 0.3)
    Q = [(lo, 1.0)] if on_before else [(lo, 0.0), (lo + 0.5, 1.0)]
    Q += [(s, 1.0) for s in S if lo + 0.8 < s < hi - 0.8]
    Q += [(hi, 1.0)] if on_after else [(hi - 0.5, 1.0), (hi, 0.0)]
    at3 = lambda s, u, y: (lambda p: (float(p[0]), float(y), float(p[1])))(axis.point(s, u))
    for (s0, k0), (s1, k1) in zip(Q, Q[1:]):
        M.part((s0 + s1) / 2)
        r = axis.frame((s0 + s1) / 2)[2]
        r = np.array([r[0], 0, r[1]])
        ring = lambda s, k: [at3(s, t(s) + a, base(s) + b + (k - 1) * (h - 0.06)) for a, b in ((-0.05, h - 0.08), (-0.05, h), (0.05, h), (0.05, h - 0.08))]
        A, B = ring(s0, k0), ring(s1, k1)
        for i, o in enumerate((-r, up, r, -up)):
            M.quad(name, A[i], B[i], B[(i + 1) % 4], A[(i + 1) % 4], o)
    for s in S if posts else ():
        s += 0.25
        if lo + 0.5 <= s <= hi - 0.4:
            M.part(s)
            box(M, name, at3(s, t(s), base(s) - 0.02), axis.frame(s)[2], 0.05, 0.03, h - 0.06)


def box(M, name, p, across, half_w, half_d, h):
    p, a = np.array(p, float), np.array([across[0], 0, across[1]])
    b, up = np.array([-a[2], 0, a[0]]), np.array([0, h, 0])
    for u, v, wu, wv in ((a, b, half_w, half_d), (-a, b, half_w, half_d), (b, a, half_d, half_w), (-b, a, half_d, half_w)):
        q = [p + u * wu + v * wv, p + u * wu - v * wv]
        M.quad(name, q[0], q[1], q[1] + up, q[0] + up, u)


def column(M, c, D, ground):
    """A column drawn from the front (across the road) and given its depth. The head, if any, opens in a quarter ellipse and ends in the soffit."""
    w, depth = c["stem"]
    r = np.array([math.cos(math.radians(c["turn"])), math.sin(math.radians(c["turn"]))])
    o, _, right = D.axis.frame(c["s"])
    mid = D.axis.point(c["s"], c["t"])
    top = lambda u: D.soffit(c["s"], c["t"] + u * (r @ right)) + 0.05
    foot = float(np.nanmin(ground.height(*(mid + r * np.array([[-w / 2], [w / 2]])).T))) - FOOT
    side = [(w / 2, foot)]
    if c["head"]:
        H, (y0, y1) = c["head"] / 2, c["flare"]
        lowest = min(top(-H), top(H)) - 0.3
        if y1 > lowest:                                       # the head must open below the deck
            y0, y1 = y0 - (y1 - lowest), lowest
        side += [(w / 2 + (H - w / 2) * (1 - math.sqrt(1 - u * u)), y0 + (y1 - y0) * u) for u in (0, 0.35, 0.6, 0.78, 0.9, 0.97, 1)]
    e = side[-1][0]
    front = [(u, y) for u, y in side] + [(e, top(e)), (-e, top(-e))] + [(-u, y) for u, y in reversed(side)]
    fwd = np.array([-r[1], 0, r[0]])
    if c.get("round"):                                        # an oval stem straight up to the soffit
        A = [2 * math.pi * i / 16 for i in range(17)]
        p = lambda a, y: np.array([mid[0] + r[0] * w / 2 * math.cos(a), y, mid[1] + r[1] * w / 2 * math.cos(a)]) + fwd * depth / 2 * math.sin(a)
        for a, b in zip(A, A[1:]):
            m = (a + b) / 2
            M.quad("highway_concrete", p(a, foot), p(b, foot), p(b, top(w / 2 * math.cos(b))), p(a, top(w / 2 * math.cos(a))), p(m, 0) - np.array([mid[0], 0, mid[1]]))
        return
    at = lambda u, y, k: np.array([mid[0] + r[0] * u, y, mid[1] + r[1] * u]) + fwd * depth / 2 * k
    n = len(side)
    for k in (-1, 1):
        for i in range(n):                                    # front and back in level bands, so the flare stays convex per band
            a, b = front[i], front[i + 1]
            a2, b2 = front[-1 - i], front[-2 - i]
            M.quad("highway_concrete", at(*a, k), at(*b, k), at(*b2, k), at(*a2, k), fwd * k)
    for i in range(n):
        for sgn, (a, b) in ((1, (front[i], front[i + 1])), (-1, (front[-1 - i], front[-2 - i]))):
            nrm = np.array([r[0] * (b[1] - a[1]), 0, r[1] * (b[1] - a[1])]) * sgn + np.array([0, -abs(b[0] - a[0]), 0])
            M.quad("highway_concrete", at(*a, -1), at(*b, -1), at(*b, 1), at(*a, 1), nrm)


def lanes(M, site, slips):
    """White paint of the Transport Department's drawings. Level tag A01 = first level above ground; ramps on a bank and the roads to them carry no tag."""
    decks, axis = site.decks, site.axis
    rows = [r for g in ("line", "line_pattern") for r in paint.data()[g] if r["level"] in ("A01", None) and r["code"] in paint.LINES]
    arrows = [r for r in paint.data()["symbol_point"] if r["level"] in ("A01", None) and r["code"] in paint.ARROWS]
    pts = np.array([axis.frame(s)[0] for s in np.arange(0, axis.length, 10)])
    near = lambda p: (((pts - np.asarray(p)) ** 2).sum(1).min() < 45 ** 2)
    quads = []
    for r in rows:
        v = np.array(r["lines"][0], float) if len(r["lines"]) == 1 and len(r["lines"][0]) == 3 and r["code"] == "RM1109" and r["level"] else None
        if v is not None and near(v[1]) and abs((v[1] - v[0]) @ (v[2] - v[1])) < 0.2 * np.hypot(*(v[1] - v[0])) * np.hypot(*(v[2] - v[1])):
            f = axis.frame(axis.locate(v[1:2])[0, 0])[1] * CHEVRON / 2      # a chevron between two lines: solid white
            quads += [([a - f, a + f, b + f, b - f], r["level"]) for a, b in zip(v, v[1:])]
            continue
        for g in paint.parts([r]):
            if near(g.interpolate(0.5, normalized=True).coords[0]) or near(g.coords[0]) or near(g.coords[-1]):
                for off, mark, gap, width in paint.LINES[r["code"]]:
                    for piece in (paint.dashes(g, mark, gap, width, off) if gap else [None]):
                        quads += [(q, r["level"]) for q in (paint.stripes(g, (off,), width, step=4.0) if piece is None else (piece if isinstance(piece, list) else [piece]))]
    for r in arrows:
        p = r["lines"][0][0]
        if near(p):
            quads += [(q, r["level"]) for part in paint.ARROWS[r["code"]] for q in paint.fill(Polygon(paint.place(np.array(part), p, r["angle"])).buffer(0), cell=9)]
    if not quads:
        return
    n = 0
    for q, level in quads:
        q = np.asarray(q, float)
        st = axis.locate(q)
        s, t = st.mean(0)
        D = next((D for D in decks.values() if D.d["from"] <= s <= D.d["to"] and at(D.d["left"], s) + 0.2 < t < at(D.d["right"], s) - 0.2 and (level or D.solid(s))), None)
        if D is not None and any(E.d["from"] <= a <= E.d["to"] and at(E.d["left"], a) < b < at(E.d["right"], a) for S in site.others for a, b in S.axis.locate(q.mean(0)) for E in S.decks.values()):
            long = max(np.diff(np.r_[q, q[:1]], axis=0), key=lambda v: v @ v)      # one road over another, with the same level tag on both: paint runs along its own road
            if abs(long @ axis.frame(s)[1]) < 0.7 * np.hypot(*long):
                continue
        slip = next((a for a in slips if a.polygon.contains(Polygon(q))), None) if D is None and level is None else None
        if slip:
            M.part(s)
            M.fan("WhitePaint", [(x, slip.height(a, b) + LIFT, z) for (x, z), (a, b) in zip(q, slip.axis.locate(q))], np.array([0, 1.0, 0]))
            continue
        if D is None or not 0.5 < s < axis.length - 0.5 or any((s - q_.s.min()) * q_.sign > 0 and (s - q_.s.max()) * q_.sign > -1 for q_ in D.into.values()):      # inside another road: that one has the paint
            continue
        M.part(s)
        n += 1
        a, b = st[:, 0].min(), st[:, 0].max()
        folds = D.folds(a, b)
        if not folds and b - a < 5:
            M.fan("WhitePaint", [(x, float(D.road(u, v)) + LIFT, z) for (x, z), (u, v) in zip(q, st)], np.array([0, 1.0, 0]))
            continue
        cells = [Polygon(st).buffer(0)]                       # cut along the folds of the road and every 2 m, so it lies on it everywhere
        S = np.linspace(a - 1, b + 1, max(2, int((b - a + 2) / 2) + 1))
        for line in [LineString([(u, float(at(D.d["left"], u)) * (1 - f) + float(at(D.d["right"], u)) * f) for u in S]) for f in folds] + [LineString([(u, -99), (u, 99)]) for u in S[1:-1]]:
            cells = [g for c in cells for g in (split(c, line).geoms if c.intersects(line) else [c])]
        for c in cells:
            if c.area > 1e-4:
                M.fan("WhitePaint", [(lambda p, u=u, v=v: (p[0], float(D.road(u, v)) + LIFT, p[1]))(axis.point(u, v)) for u, v in list(c.exterior.coords)[:-1]], np.array([0, 1.0, 0]))


def checks(site, ground, slips):
    """What could look broken or be wrong, measured on the parameters themselves."""
    spec, decks, axis = site.spec, site.decks, site.axis
    out = {"columns_on_carriageway": [], "columns_through_deck": [], "least_headroom": None, "decks_overlap_m": 0.0, "column_head_outside_deck": []}
    for c in spec["fit"]["columns"]:
        x, z = axis.point(c["s"], c["t"])
        if int(ground.cls([x], [z])[0]) == 1:
            out["columns_on_carriageway"].append([c["s"], c["t"]])
        D, h = decks[c["deck"]], (c["head"] or c["stem"][0]) / 2
        for S in site.others:
            (s, t), = S.axis.locate([(x, z)])
            for E in S.decks.values():
                if E.d["from"] < s < E.d["to"] and at(E.d["left"], s) < t < at(E.d["right"], s) and E.road(s, t) < D.soffit(c["s"], c["t"]):
                    out["columns_through_deck"].append([round(float(x), 1), round(float(z), 1), S.name])
        if c["t"] - h < at(D.d["left"], c["s"]) or c["t"] + h > at(D.d["right"], c["s"]):
            out["column_head_outside_deck"].append([c["s"], c["t"]])
    low = (99, None)
    for D in decks.values():
        for s in np.arange(D.d["from"], D.d["to"], 2):
            if D.solid(s) or D.solid(s - 15) or D.solid(s + 15):      # just before a ramp lands the street below is its own
                continue
            for t in np.arange(at(D.d["left"], s) + 0.3, at(D.d["right"], s), 1.0):
                x, z = axis.point(s, t)
                if int(ground.cls([x], [z])[0]) == 1:
                    low = min(low, (round(D.soffit(s, t) - float(ground.height([x], [z])[0]), 2), [round(float(x), 1), round(float(z), 1), D.d["id"]]))
                for S in site.others:                         # and over the decks of the roads it crosses
                    if S.box[0] < x < S.box[2] and S.box[1] < z < S.box[3]:
                        (a, b), = S.axis.locate([(x, z)])
                        for E in S.decks.values():
                            if E.d["from"] + 1 < a < E.d["to"] - 1 and at(E.d["left"], a) + WALL < b < at(E.d["right"], a) - WALL and D.road(s, t) - E.road(a, b) > 1:
                                low = min(low, (round(float(D.soffit(s, t) - E.road(a, b)), 2), [round(float(x), 1), round(float(z), 1), D.d["id"], "over " + S.name + " " + E.d["id"]]))
    for a in slips:
        for s in np.arange(0, a.axis.length, 2):
            for t in np.linspace(at(a.d["left"], s), at(a.d["right"], s), 5):
                (u, v), = axis.locate(a.axis.point(s, t))
                for D in decks.values():
                    if u > 0.1 and not D.solid(u) and D.d["id"] != a.d["deck"] and D.d["from"] <= u <= D.d["to"] and at(D.d["left"], u) < v < at(D.d["right"], u):
                        low = min(low, (round(D.soffit(u, v) - a.height(s, t), 2), [round(float(k), 1) for k in a.axis.point(s, t)] + [D.d["id"]]))
    through = (0.0, None)                                      # ground or street that comes up through a road, a hand's breadth inside its walls
    for D in decks.values():
        for s in np.arange(D.d["from"] + 0.5, D.d["to"], 1.0):
            t = np.linspace(at(D.d["left"], s) + WALL + 0.1, at(D.d["right"], s) - WALL - 0.1, 9)
            if any(a <= s <= b for q in getattr(site, "cuttings", []) if q.D is D for a, b in q.runs):
                continue                                      # taken out of the ground
            h = ground.height(*np.array([axis.point(s, v) for v in t]).T) - D.road(s, t)
            if np.isfinite(h).any() and np.nanmax(h) > through[0]:
                through = (round(float(np.nanmax(h)), 2), [round(float(s), 1), round(float(t[np.nanargmax(h)]), 1), D.d["id"]])
    out["ground_through_road_m"] = through
    out["least_headroom"] = {"m": low[0], "at": low[1], "needed": HEADROOM}
    L = list(decks.values())
    for i, a in enumerate(L):
        for b in L[i + 1:]:
            for s in np.arange(max(a.d["from"], b.d["from"]), min(a.d["to"], b.d["to"]), 1):
                out["decks_overlap_m"] = max(out["decks_overlap_m"], round(float(min(at(a.d["right"], s), at(b.d["right"], s)) - max(at(a.d["left"], s), at(b.d["left"], s))), 2))
    return out


def write(path, levels):
    blobs, views, acc, meshes, off = [], [], [], [], 0
    levels = {"%s_%d" % (level, k): tri for level, M in levels.items() for k, tri in sorted(M.parts.items())}
    names = sorted({n for tri in levels.values() for n in tri})
    for level, surfaces in levels.items():
        prims = []
        for name, tri in sorted(surfaces.items()):
            p = np.array(tri, np.float64)
            n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
            size = np.linalg.norm(n, axis=1)
            p, n = p[size > 1e-7], (n / np.maximum(size, 1e-12)[:, None])[size > 1e-7]
            pos, nrm = p.reshape(-1, 3).astype(np.float32), np.repeat(n, 3, 0).astype(np.float32)
            for a in (pos, nrm):
                b = a.tobytes()
                views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)}); blobs.append(b); off += len(b)
                acc.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(a), "type": "VEC3", "min": a.min(0).tolist(), "max": a.max(0).tolist()})
            prims.append({"attributes": {"POSITION": len(acc) - 2, "NORMAL": len(acc) - 1}, "material": names.index(name)})
        meshes.append({"name": level, "primitives": prims})
    doc = {"asset": {"version": "2.0", "generator": "tools/city/highway/build_highway.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(meshes)))}],
           "nodes": [{"name": k, "mesh": i} for i, k in enumerate(levels)], "meshes": meshes, "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": off}],
           "materials": [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [*LOOK[n][0], 1], "roughnessFactor": LOOK[n][1], "metallicFactor": LOOK[n][2]}} for n in names]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + off) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", off, 0x004E4942) + b"".join(blobs))


def plan(site, slips):
    """What the game needs to know besides the mesh: the outline of each deck and each road on a bank seen from above, the open ends where the rebuilt road stops in the air, and lines to drive (tests/test_highway.gd)."""
    decks, axis = site.decks, site.axis
    P = lambda s, t, D: [round(float(v), 2) for v in (lambda p: (p[0], D.road(s, t), p[1]))(axis.point(s, t))]
    out = {"decks": [], "open_ends": [], "climbs": [], "guards": []}
    for D in decks.values():
        S = np.unique(np.r_[np.arange(D.d["from"], D.d["to"], 8), D.d["to"]])
        out["decks"].append([[p[0], p[2]] for side in ((S, "left"), (S[::-1], "right")) for p in (P(s, at(D.d[side[1]], s), D) for s in side[0])])
        for k, side in enumerate(("left", "right")):
            if D.railing(k):                                   # steel rails are thin: the game gets a plain surface to stop the bus
                out["guards"].append([P(s, at(D.d[side], s), D) for s in S if D.wall(k, s)[0] > 0.9])
        for end, foot in (("from", D.foot), ("to", D.foot_to)):
            if not D.d.get("joint_" + end) and not foot:
                if site.spec["site"].get("alone") and end not in site.spec["site"].get("open", []):
                    raise SystemExit("%s %s ends in the air: carry its span on to the street, or mark the end as open" % (site.name, end))
                out["open_ends"].append([P(D.d[end], at(D.d[k], D.d[end]), D) for k in ("left", "right")])
    cuts = [c for q in getattr(site, "cuttings", []) for c in q.plan()]
    if cuts:
        out["cuts"] = cuts                                    # what tools/build_city.gd takes out of the game's ground
    out["decks"] += [[[round(x, 2), round(z, 2)] for x, z in a.polygon.exterior.coords[:-1]] for a in slips]
    if site.spec["site"].get("closed"):
        out["closed"] = site.spec["site"]["closed"]           # not for the bus yet, and why
        return out
    driven = set()                                            # every ramp up from the street, on until a road already driven that way
    for D in decks.values():
        for V in D.feet():
            sign = -1 if isinstance(V, Turned) else 1
            slip = next((a for a in slips if a.d["deck"] == D.d["id"] and (a.d.get("end", "from") == "to") == (sign < 0)), None)
            if slip:
                line = [[float(p[0]), slip.height(s, 0), float(p[1])] for s in np.arange(4, slip.axis.length - 12, 6) for p in (slip.axis.point(s, 0),)]
            else:
                line = along_street(V, [E for S in [site] + site.others for E in S.decks.values() if E is not D])
            outer = "right" if V.d.get("wall_from", [None])[0] is None and at(V.d["left"], V.d["from"]) > 0 else "left"
            u = V.d["from"] + 14
            t = float(at(V.d[outer], u)) + (4.7 if outer == "left" else -4.7)
            if slip:
                t = float(np.clip(t, *sorted(V.axis.locate(slip.axis.point(slip.axis.length, at(slip.d[k], slip.axis.length)))[0, 1] + m for k, m in (("left", 3.0), ("right", -3.0)))))
            if not slip:                                       # in through the middle of the mouth, then over to its own side
                m = [float(at(V.d["left"], s) + at(V.d["right"], s)) / 2 for s in np.arange(V.d["from"] + 0.5, u - 2, 3)]
                line += [[float(p[0]), float(V.road(s, q)), float(p[1])] for s, v in zip(np.arange(V.d["from"] + 0.5, u - 2, 3), m) for q in (v + (t - v) * ((s - V.d["from"]) / 14) ** 2,) for p in (V.axis.point(s, q),)]
            path, end, last = follow(site, sign, u if sign > 0 else axis.length - u, sign * t, driven)
            bank = [a for S in [site] + site.others for a in S.slips if S.decks.get(a.d["deck"]) is last] if end == "street" else []
            if bank:                                          # and over the road on the bank
                a = min(bank, key=lambda a: np.hypot(*(np.asarray(a.axis.point(a.axis.length, 0)) - (path[-1][0], path[-1][2]))))
                path = path[:-1] + [[float(p[0]), a.height(s, 0), float(p[1])] for s in np.arange(a.axis.length - 12, 4, -6) for p in (a.axis.point(s, 0),)]
            out["climbs"].append({"ramp": D.d["id"] + ("" if sign > 0 else " east"), "ends": end, "line": [[round(v, 2) for v in p] for p in line + path]})
    return out


def over(D, p, y, near=2.5):
    """Whether a deck lies at a place in the street, not high above it."""
    (s, t), = D.axis.locate(np.array([p]))
    s_ = float(np.clip(s, D.d["from"], D.d["to"]))
    l, r = float(at(D.d["left"], s_)), float(at(D.d["right"], s_))
    return abs(s - s_) < near and l - near < t < r + near and float(D.road(s_, np.clip(t, l, r))) < y + 4


def along_street(V, others=()):
    """Up to 40 m of the street that leads to the foot of a ramp, in the middle of its own asphalt: the ramp's axis carried on backwards can run over a pavement or a drop."""
    o, f, r_ = V.axis.frame(V.d["from"])
    p = o + r_ * float(at(V.d["left"], V.d["from"]) + at(V.d["right"], V.d["from"])) / 2
    W, out, missed = np.arange(-9, 9.01, 0.25), [], 0
    for _ in range(13):
        q, n = p - f * 3, np.array([-f[1], f[0]])
        on = V.g.cls(*(q + n * W[:, None]).T) == 1
        runs_ = [g for g in np.split(np.arange(len(W)), np.flatnonzero(np.diff(on.astype(int))) + 1) if on[g[0]] and len(g) > 12]
        if not runs_:
            missed += 1
            if missed > 2:
                break
            w = 0.0
        else:
            missed = 0
            a, b = min(((W[g[0]], W[g[-1]]) for g in runs_), key=lambda e: max(e[0], -e[1], 0))
            w = float(np.clip(0, a + 2, b - 2)) if b - a > 4 else (a + b) / 2
        q = q + n * float(np.clip(w, -1.4, 1.4))
        h = float(V.g.height([q[0]], [q[1]])[0])
        if not abs(h - (out[-1][1] if out else float(V.road(V.d["from"], 0)))) < 1 or any(over(o_, q, h) for o_ in others):      # another street far below, or the next ramp
            break
        g = (p - q) / np.hypot(*(p - q))
        f = f + (g - f) * 0.5
        f, p = f / np.hypot(*f), q
        out.append([float(p[0]), h, float(p[1])])
    return out[:len(out) - missed if len(out) > missed else 1][::-1]


def lane(D, fit, s, t):
    """The room to drive in around t on a deck: between its walls, and between whatever stands on it."""
    d = D.d
    if isinstance(D, Beyond):                                 # the next site's road, as far beyond the shared cross-section
        u = float(np.clip(D.s + abs(s - D.d["from"]) * (1 if D.D.d["from"] >= D.s - 0.1 else -1), D.D.d["from"], D.D.d["to"]))
        return tuple(v + D.shift for v in lane(D.D, D.fit, u, t - D.shift))
    parts = [(float(at(d["left"], s)) + WALL, float(at(d["right"], s)) - WALL)]
    stands = [(float(at(q["left"], s)), float(at(q["right"], s))) for q in d.get("inner", []) if q["from"] - 1 <= s <= q["to"] + 1]
    if d.get("median"):
        on = sorted((float(at(c["left"], s)), float(at(c["right"], s))) for c in fit["carriageways"] if c["from"] <= s <= c["to"])
        stands += [(x[1], y[0]) for x, y in zip(on, on[1:]) if y[0] - x[1] > 0.3]
    for l, r in stands:
        parts = [q for a, b in parts for q in ([(a, b)] if r <= a or l >= b else [(a, l), (r, b)])]
    return min((q for q in parts if q[1] - q[0] > 3.3), key=lambda q: max(q[0] - t, t - q[1]), default=max(parts, key=lambda q: q[1] - q[0]))


def follow(site, sign, s, t, driven):
    """Drive on from a place on one site's deck to the street, and over to the next site where the road goes there. Straight on, but 48 m ahead of a split, a wall or a narrowing the line begins to move over."""
    E = next(e for e in site.decks.values() if e.d["from"] <= s <= e.d["to"] and at(e.d["left"], s) < t < at(e.d["right"], s))
    line, again = [], 0
    while True:
        end = E.d["to"] if sign > 0 else E.d["from"]
        ahead = E.parts if sign > 0 else getattr(E, "first", [])
        nxt = min(ahead, key=lambda q: max(at(q.d["left"], end) - t, t - at(q.d["right"], end)), default=None)
        lo, hi = [], []
        for d in np.arange(0, 49, 6.0):
            x = s + sign * d
            D, x = (E, x) if (end - x) * sign >= 0 else (nxt, x if nxt is None or isinstance(nxt, Beyond) or nxt.d["from"] <= x <= nxt.d["to"] else end)
            if D is None:
                break
            a, b = lane(D, site.spec["fit"], x, t)
            m = min(2.3, (b - a) / 2)
            lo.append(a + m - 0.12 * d); hi.append(b - m + 0.12 * d)
        l, h = lo[0], hi[0]                                    # what is near comes first: what lies further ahead only narrows it
        for a, b in zip(lo[1:], hi[1:]):
            if a > h or b < l:
                l = h = h if a > h else l
                break
            l, h = max(l, a), min(h, b)
        t = float(np.clip(t, l, h))
        p = site.axis.point(s, t)
        line.append([float(p[0]), float(E.road(s, t)), float(p[1])])
        key = (site.name, E.d["id"], sign)
        again = again + 6 if key in driven else 0
        if again > 90:
            return line, "driven", E
        if (end - s) * sign > 6:
            s += 6 * sign
            continue
        driven.add(key)
        q = E.into.get("to" if sign > 0 else "from")
        if q:                                                  # into the side of another road, and on along it the way this one bends
            d0, (a, b) = E.axis.frame(s)[1] * sign, q.E.axis.locate(site.axis.point(s, t))[0]
            site = next(S for S in [site] + site.others if q.E in S.decks.values())
            E, s, sign = q.E, float(a), 1 if d0 @ q.E.axis.frame(a)[1] > 0 else -1
            l, r = lane(E, site.spec["fit"], s, b)
            t = float(np.clip(b, l + 2.3, r - 2.3)) if r - l > 4.6 else (l + r) / 2
            continue
        if nxt is None:
            return line, "street" if (E.foot_to if sign > 0 else E.foot) else "open", E
        if isinstance(nxt, Beyond):
            site = next(S for S in [site] + site.others if nxt.D in S.decks.values())
            E, s, t = nxt.D, nxt.s, t - nxt.shift
        else:
            E, s = nxt, end


def joint_steps(decks):
    """The largest step in the road where one deck takes over from another. The bus stops at one of a few centimetres."""
    worst = 0.0
    for D in decks.values():
        e = D.d["to"]
        for q in D.parts:
            T = np.linspace(max(at(D.d["left"], e), at(q.d["left"], e)), min(at(D.d["right"], e), at(q.d["right"], e)), 25)
            if T[-1] - T[0] > 1:
                worst = max(worst, max(abs(float(q.road(e, t) - D.road(e, t))) for t in T))
    return round(worst, 3)


def sharpest_corner(decks):
    """The sharpest corner of any wall, in degrees, and where: how much more the wall turns from one cast piece to the next than from the pieces before and after. On a curve all pieces turn alike, however tight it is; a corner looks broken."""
    lines = [(D, D.d["id"] + " " + k, D.d[k], (D.d.get("wall_from") or (None, None))[i] or D.d["from"], D.d["to"]) for D in decks.values() for i, k in enumerate(("left", "right"))]
    lines += [(D, D.d["id"] + " inner " + k, q[k], q["from"], q["to"]) for D in decks.values() for q in D.d.get("inner", []) for k in ("left", "right")]
    worst = (0.0, None, None)
    for D, name, v, a, b in lines:
        S = np.arange(a, b, PIECE)
        if len(S) > 5:
            run = np.diff([D.axis.point(s, float(at(v, s))) for s in S], axis=0)
            turn = np.degrees(np.diff(np.unwrap(np.arctan2(run[:, 1], run[:, 0]))))
            off = np.abs(turn[1:-1] - (turn[:-2] + turn[2:]) / 2)
            worst = max(worst, (round(float(off.max()), 2), name, float(S[2 + off.argmax()])))
    return {"degrees": worst[0], "at": worst[1:], "allowed": 1.5}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("site"); ap.add_argument("--out"); ap.add_argument("--no-edits", action="store_true")
    ap.add_argument("--game", action="store_true", help="write into assets/city/highways, for tools/build_city.gd and scripts/city_ground.gd")
    a = ap.parse_args()
    ground, out = GroundFacts(), Path(a.out) if a.out else GAME if a.game else ROOT / "captures/highway" / a.site
    sites = network(ground, not a.no_edits)
    site = sites.pop(a.site)
    site.others = list(sites.values())
    for S in [site] + site.others:
        S.others = [q for q in [site] + list(sites.values()) if q is not S]
        x = np.array([S.axis.point(s, t) for s in np.arange(0, S.axis.length, 20) for t in (-45, 45)])
        S.box = [*x.min(0), *x.max(0)]
    decks, axis, spec, levels = site.decks, site.axis, site.spec, {}
    for level in STEP:
        levels[level], slips = build(site, level, ground)
    write(out / (a.site + ".glb"), levels)
    if a.game:
        (out / (a.site + ".json")).write_text(json.dumps(plan(site, slips), separators=(",", ":")) + "\n")
    res = checks(site, ground, slips)
    res["step_at_a_joint_m"] = joint_steps(decks)
    res["sharpest_wall_corner"] = sharpest_corner(decks)
    res["triangles"] = {k: M.count() for k, M in levels.items()} | {"Near by surface": {n: sum(len(tri.get(n, ())) for tri in levels["Near"].parts.values()) for n in LOOK}}
    res["ramp_foot_lift_m"] = {k + e: max(v for side in f for _, v in side) for k, D in decks.items() for e, f in (("", D.foot), (" east", D.foot_to)) if f}
    (ROOT / "captures/highway" / a.site).mkdir(parents=True, exist_ok=True)
    ((ROOT / "captures/highway" / a.site if a.game else out) / (a.site + "_checks.json")).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
