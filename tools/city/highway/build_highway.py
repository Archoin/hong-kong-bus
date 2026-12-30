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
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).parent)]
import build_road_paint as paint  # noqa: E402
from alignment import Axis, at, curve  # noqa: E402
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
HEADROOM = 5.1                  # m over a carriageway, TPDM volume 2 table 3.5.1.1
LOOK = {"deck_asphalt": ((0.069, 0.074, 0.08), 0.92, 0), "highway_concrete": ((0.417, 0.434, 0.440), 0.9, 0), "WhitePaint": ((0.72, 0.72, 0.69), 0.75, 0),
        "rail_galvanised": ((0.266, 0.296, 0.305), 0.45, 0.6), "riser_shadow": ((0.25, 0.24, 0.22), 0.9, 0)}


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


class Approach:
    """A road on a bank that leads to a ramp: asphalt laid on the game's ground between the map's edges, ending on the ramp's road."""

    def __init__(self, d, ground, ramp):
        self.d, self.axis, self.ground = d, Axis(d["axis"]), ground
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
        self.ramp = ramp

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
            M.part(max(0.0, float(self.ramp.axis.locate(self.axis.point((s0 + s1) / 2, 0))[0, 0])))
            row = lambda s: [(lambda p, t=t: np.array([p[0], self.height(s, t), p[1]]))(self.axis.point(s, t)) for t in np.linspace(at(self.d["left"], s), at(self.d["right"], s), 13)]
            A, B = row(s0), row(s1)
            for i in range(12):
                M.quad("deck_asphalt", A[i], B[i], B[i + 1], A[i + 1], up)
            for i, sign in ((0, -1), (12, 1)):
                r = self.axis.frame(s0)[2] * sign
                M.quad("riser_shadow", A[i], B[i], B[i] - up * 0.5, A[i] - up * 0.5, np.array([r[0], 0, r[1]]))
                a, b = self.shoulder(s0, A[i], sign), self.shoulder(s1, B[i], sign)
                if a is not None and b is not None:
                    M.quad("deck_asphalt", A[i], B[i], b, a, up)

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
FLARE = 1.5                     # m over which an open ramp mouth runs out to the height of the street


class Deck:
    """One deck: every value as a function of s."""

    def __init__(self, d, ground, axis):
        self.d, self.g, self.axis = d, ground, axis
        self.foot = self.eased = None
        self.before = []                                      # decks this one takes over from, left to right
        if not d.get("joint_from") and any(a - d["from"] < 1 for a, _ in d["solid"]):
            self.foot = self.meet_ground()

    def meet_ground(self):
        """Where a ramp leaves the street, the game's ground can lie above the survey's road by up to half a metre and slope otherwise. Lift both edges there until the road lies on top."""
        S = np.arange(self.d["from"], self.d["from"] + 48, 1.0)
        need = []
        for s in S:
            t = np.linspace(at(self.d["left"], s) + 0.1, at(self.d["right"], s) - 0.1, 25)     # right up to the walls
            g = self.g.height(*np.array([self.axis.point(s, v) for v in t]).T)
            need.append(cover(t, g - self.road(s, t), (float(at(self.d["left"], s)), float(at(self.d["right"], s)))))
        need = np.array(need)
        up = need.max(1) > -0.02
        last = int(np.flatnonzero(up).max()) if up.any() else 0
        need = np.where(np.arange(len(S))[:, None] <= last, np.maximum(need, 0) + 0.05, 0)
        k = np.arange(0, len(S), 4)                           # a knot every 4 m, no lower than its neighbourhood
        return [[[float(S[i]), round(float(need[max(0, i - 4):i + 5, c].max()), 3)] for i in k] + [[float(S[-1]) + 4, 0.0]] for c in (0, 1)]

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
        if u and max(map(abs, dz)) > 0.002:
            self.eased = np.array(u), np.array(dz)

    def folds(self, s0, s1):
        """Places across the deck where its surface has a fold between s0 and s1."""
        return [u for u in self.eased[0] if 0.001 < u < 0.999] if self.eased and s0 < self.d["from"] + EASE else []

    def road(self, s, t):
        d = self.d
        l, r = at(d["left"], s), at(d["right"], s)
        zl, zr = curve(d["z_left"], s), curve(d["z_right"], s)
        if self.foot:
            zl, zr = zl + at(self.foot[0], s), zr + at(self.foot[1], s)
        u = (np.asarray(t, float) - l) / (r - l)
        z = zl + u * (zr - zl)
        if self.eased and s < d["from"] + EASE:
            z = z + np.interp(u, *self.eased) * (1 - (s - d["from"]) / EASE)
        return z

    def under(self, s):
        """The underside's four corners as (t, height), left to right."""
        d = self.d
        l, r = float(at(d["left"], s)), float(at(d["right"], s))
        a, b = l + at(d["web_left"], s), r - at(d["web_right"], s)
        return [(l, self.road(s, l) - at(d["lip_left"], s)), (a, self.road(s, a) - at(d["depth_left"], s)),
                (b, self.road(s, b) - at(d["depth_right"], s)), (r, self.road(s, r) - at(d["lip_right"], s))]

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
        a, h, f = (d.get("wall_from") or (None, None))[k], d["parapet"][k], d.get("foot", (0, 0))[k]
        a = d["from"] if a is None and self.foot else a
        if a is not None:
            return h * float(np.clip(0.4 + 0.6 * (s - a) / PIECE, 0.4, 1)) if s >= a - 1e-6 else 0.0, f
        if self.before and s < d["from"] + PIECE:
            u, p = (s - d["from"]) / PIECE, self.before[-k]
            return tuple(float(x + (y - x) * u) for x, y in zip(p.wall(k, p.d["to"]), (h, f)))
        return h, f

    def parapet(self, s):
        """Heights of the two side walls. A ramp can open diagonally, with one wall starting later."""
        return [self.wall(k, s)[0] for k in (0, 1)]

    def solid(self, s):
        return any(a <= s <= b for a, b in self.d["solid"])


def spans(lo, hi, breaks, step):
    s = np.unique(np.round(np.r_[np.arange(lo, hi, step), hi, [b for b in breaks if lo < b < hi]], 2))
    return s[np.r_[True, np.diff(s) > 0.05]]


def build(spec, level, ground):
    axis, fit, M = Axis(spec["site"]["axis"]), spec["fit"], Mesh()
    at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
    decks = {d["id"]: Deck(d, ground, axis) for d in fit["decks"]}
    for D in sorted(decks.values(), key=lambda D: D.d["from"]):
        if D.d.get("joint_from"):
            D.take_over([p for p in decks.values() if p.d.get("joint_to") and abs(p.d["to"] - D.d["from"]) < 0.1])
    slips = [Approach(q, ground, decks[q["deck"]]) for q in fit.get("approaches", [])]
    for D in decks.values():
        d = D.d
        breaks = [d["from"] + EASE] if D.eased else []
        breaks += [b[0] for key in ("left", "right") for a, b, c in zip(d[key], d[key][1:], d[key][2:]) if abs((c[1] - b[1]) / (c[0] - b[0]) - (b[1] - a[1]) / (b[0] - a[0])) > 0.15]      # the corners of a slanted mouth
        breaks += [k for k in np.arange(d["from"], d["from"] + 50, 1.0) if k < d["to"]] if D.foot and level == "Near" else []      # close over the ground it leaves
        breaks += [k for k in np.arange(0, d["to"], PART)] + [k for k in d.get("wall_from") or () if k]
        breaks += [k for ab in d["solid"] for k in ab] + [k for q in fit["carriageways"] for k in (q["from"], q["to"])]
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
                if edge:                                      # close the end of the box
                    out = sign * np.array([f[1][0], 0, f[1][1]])
                    hidden = 0.0 if s in (S[0], S[-1]) and not d.get("joint_from" if s == S[0] else "joint_to") else 0.15      # an edge level with the asphalt would catch the bus
                    M.fan("riser_shadow" if D.foot and s == S[0] else "highway_concrete", [at3(s, R[k][0], R[k][1] - (hidden if k in (0, 9) else 0)) for k in (3, 4, 5, 6, 9, 0)], out)
            if D.foot and d["id"] not in {q["deck"] for q in fit.get("approaches", [])}:      # an open mouth runs out onto the street
                ground_ = lambda s, t: at3(s, t, float(D.g.height(*np.array([axis.point(s, t)]).T)[0]) + 0.01)
                for k, side, sign in ((0, "left", -1), (1, "right", 1)):
                    if not hp[k]:
                        e0, e1 = at(d[side], s0), at(d[side], s1)
                        M.quad("deck_asphalt", at3(s0, e0, D.road(s0, e0)), at3(s1, e1, D.road(s1, e1)), ground_(s1, e1 + sign * FLARE), ground_(s0, e0 + sign * FLARE), up)
                if n == 0:
                    T_ = np.linspace(at(d["left"], s0) + (WALL if hp[0] else -FLARE), at(d["right"], s0) + (-WALL if hp[1] else FLARE), 5)
                    edge_ = lambda t: float(np.clip(t, at(d["left"], s0), at(d["right"], s0)))
                    for a, b in zip(T_, T_[1:]):
                        M.quad("deck_asphalt", ground_(s0 - FLARE, a), at3(s0, edge_(a), D.road(s0, edge_(a))), at3(s0, edge_(b), D.road(s0, edge_(b))), ground_(s0 - FLARE, b), up)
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
                if d.get("joint_" + end):
                    s = d[end]; M.part(s + (0.1 if end == "from" else -0.1)); s2 = s + (0.1 if end == "from" else -0.1)
                    l, r = at(d["left"], s) + WALL, at(d["right"], s) - WALL
                    M.quad("rail_galvanised", *(at3(q, t, D.road(q, t) + 0.012) for q, t in ((s, l), (s2, l), (s2, r), (s, r))), np.array([0, 1.0, 0]))
        walls(M, D, decks, level, axis)
    for q in slips:
        D, s = q.ramp, q.ramp.d["from"]                       # the ramp's first edge runs out onto the bank road, so the bus meets no step
        T_ = np.linspace(at(D.d["left"], s) + WALL, at(D.d["right"], s) - WALL, 7)
        def bank(t):
            p = axis.point(s - FLARE, t)
            return p[0], q.height(*q.axis.locate(p)[0]) - 0.01, p[1]
        M.part(s)
        for a, b in zip(T_, T_[1:]):
            M.quad("deck_asphalt", bank(a), at3(s, a, float(D.road(s, a))), at3(s, b, float(D.road(s, b))), bank(b), np.array([0, 1.0, 0]))
        q.build(M, STEP[level] / 2)
    for c in fit["columns"]:
        M.part(c["s"])
        column(M, c, decks[c["deck"]], ground)
    if level == "Near":
        lanes(M, decks, axis, slips)
    return M, decks, axis, slips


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

    after = [q for q in decks.values() if D in q.before]
    at3 = lambda s, t, y: (lambda p: (p[0], y, p[1]))(axis.point(s, t))
    ahead = lambda s, sign: sign * np.array([axis.frame(s)[1][0], 0, axis.frame(s)[1][1]])
    for k, side in enumerate(("left", "right")):
        lo = (d.get("wall_from") or (None, None))[k]
        S = pieces(d["from"] if lo is None else lo, d["to"], level)
        back = line(S, lambda s: at(d[side], s))
        wall(M, D, S, back, 1 - 2 * k, lambda s: D.wall(k, s), lambda s: THICK, level, axis)
        if level == "Near" and side in d.get("rail", []):
            on = lambda q, s: side in q.d.get("rail", []) and abs(float(at(q.d[side], s)) - back(s)) < 0.4
            rail(M, D, S, lambda s: back(s) + (1 - 2 * k) * THICK / 2, lambda s: D.road(s, back(s)) + D.wall(k, s)[0], axis,
                 any(on(q, S[0]) for q in D.before), any(on(q, S[-1]) for q in after))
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
        shut = [gap(s0) < CAP and gap(s1) < CAP for s0, s1 in zip(S, S[1:])]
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


def wall(M, D, S, back, sign, shape, thick, level, axis):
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
        M.part((s0 + s1) / 2)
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


def rail(M, D, S, t, base, axis, on_before, on_after):
    """One steel rail on short posts beside the joints of a wall. It runs on where the next deck carries it on, and otherwise turns down onto the wall: it never ends in the air."""
    h, up = RAIL["height"], np.array([0, 1.0, 0])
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
            M.quad("rail_galvanised", A[i], B[i], B[(i + 1) % 4], A[(i + 1) % 4], o)
    for s in S:
        s += 0.25
        if lo + 0.5 <= s <= hi - 0.4:
            M.part(s)
            box(M, "rail_galvanised", at3(s, t(s), base(s) - 0.02), axis.frame(s)[2], 0.05, 0.03, h - 0.06)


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


def lanes(M, decks, axis, slips):
    """White paint of the Transport Department's drawings. Level tag A01 = first level above ground; ramps on a bank and the roads to them carry no tag."""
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
        slip = next((a for a in slips if a.polygon.contains(Polygon(q))), None) if D is None and level is None else None
        if slip:
            M.part(s)
            M.fan("WhitePaint", [(x, slip.height(a, b) + LIFT, z) for (x, z), (a, b) in zip(q, slip.axis.locate(q))], np.array([0, 1.0, 0]))
            continue
        if D is None or not 0.5 < s < axis.length - 0.5:
            continue
        P = [(x, float(D.road(a, b)) + LIFT, z) for (x, z), (a, b) in zip(q, st)]
        M.part(s)
        M.fan("WhitePaint", P, np.array([0, 1.0, 0])); n += 1


def checks(spec, decks, axis, ground, slips):
    """What could look broken or be wrong, measured on the parameters themselves."""
    out = {"columns_on_carriageway": [], "least_headroom": None, "decks_overlap_m": 0.0, "column_head_outside_deck": []}
    for c in spec["fit"]["columns"]:
        x, z = axis.point(c["s"], c["t"])
        if int(ground.cls([x], [z])[0]) == 1:
            out["columns_on_carriageway"].append([c["s"], c["t"]])
        D, h = decks[c["deck"]], (c["head"] or c["stem"][0]) / 2
        if c["t"] - h < at(D.d["left"], c["s"]) or c["t"] + h > at(D.d["right"], c["s"]):
            out["column_head_outside_deck"].append([c["s"], c["t"]])
    low = (99, None)
    for D in decks.values():
        for s in np.arange(D.d["from"], D.d["to"], 2):
            if D.solid(s):
                continue
            for t in np.arange(at(D.d["left"], s) + 0.3, at(D.d["right"], s), 1.0):
                x, z = axis.point(s, t)
                if int(ground.cls([x], [z])[0]) == 1:
                    low = min(low, (round(D.soffit(s, t) - float(ground.height([x], [z])[0]), 2), [round(float(x), 1), round(float(z), 1), D.d["id"]]))
    for a in slips:
        for s in np.arange(0, a.axis.length, 2):
            for t in np.linspace(at(a.d["left"], s), at(a.d["right"], s), 5):
                (u, v), = axis.locate(a.axis.point(s, t))
                for D in decks.values():
                    if u > 0.1 and D.d["id"] != a.d["deck"] and D.d["from"] <= u <= D.d["to"] and at(D.d["left"], u) < v < at(D.d["right"], u):
                        low = min(low, (round(D.soffit(u, v) - a.height(s, t), 2), [round(float(k), 1) for k in a.axis.point(s, t)] + [D.d["id"]]))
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


def plan(spec, decks, axis, slips):
    """What the game needs to know besides the mesh: each deck's outline seen from above, the open ends where the rebuilt road stops in the air, and a line up every ramp (tests/test_highway.gd drives them)."""
    P = lambda s, t, D: [round(float(v), 2) for v in (lambda p: (p[0], D.road(s, t), p[1]))(axis.point(s, t))]
    out = {"decks": [], "open_ends": [], "climbs": []}
    for D in decks.values():
        S = np.unique(np.r_[np.arange(D.d["from"], D.d["to"], 8), D.d["to"]])
        out["decks"].append([[p[0], p[2]] for side in ((S, "left"), (S[::-1], "right")) for p in (P(s, at(D.d[side[1]], s), D) for s in side[0])])
        for end in ("from", "to"):
            if not D.d.get("joint_" + end) and not (end == "from" and D.foot):
                out["open_ends"].append([P(D.d[end], at(D.d[k], D.d[end]), D) for k in ("left", "right")])
        if D.foot:                                            # 4.7 m in from the outer wall, on over the joints to the last deck
            outer = "right" if D.d.get("wall_from", [None])[0] is None and at(D.d["left"], D.d["from"]) > 0 else "left"
            slip = next((a for a in slips if a.d["deck"] == D.d["id"]), None)
            if slip:
                line = [[float(p[0]), slip.height(s, 0), float(p[1])] for s in np.arange(4, slip.axis.length - 12, 6) for p in (slip.axis.point(s, 0),)]
            else:
                line = [[float(p[0]), float(D.g.height([p[0]], [p[1]])[0]), float(p[1])] for s in np.arange(max(4, D.d["from"] - 40), D.d["from"], 6) for p in (axis.point(s, (at(D.d["left"], D.d["from"]) + at(D.d["right"], D.d["from"])) / 2),)]
            s = D.d["from"] + 14
            t, q = float(at(D.d[outer], s)) + (4.7 if outer == "left" else -4.7), None
            while s < axis.length:
                if q is None or s > q["to"]:                   # the road it is on, or runs into; keep the distance to its nearer edge, so a merge never throws the line sideways
                    on = [c for c in spec["fit"]["carriageways"] if c["from"] <= s <= c["to"]]
                    if not on:
                        break
                    q = min(on, key=lambda c: max(at(c["left"], s) - t, t - at(c["right"], s)))
                    side = min(("left", "right"), key=lambda k: abs(at(q[k], s) - t))
                    off = t - float(at(q[side], s))
                a, b = float(at(q["left"], s)), float(at(q["right"], s))
                t = float(np.clip(float(at(q[side], s)) + off, a + min(3.0, (b - a) / 2), b - min(3.0, (b - a) / 2)))
                E = next((e for e in decks.values() if e.d["from"] <= s < e.d["to"] and at(e.d["left"], s) < t < at(e.d["right"], s)), None)
                if E is None:
                    break
                line.append(P(s, t, E)); s += 6
            out["climbs"].append({"ramp": D.d["id"], "line": [[round(v, 2) for v in p] for p in line]})
    return out


def sharpest_bend(decks):
    """The largest turn of any wall at one joint, in degrees, and where. A cast wall turns by a fraction of a degree; more than one or two looks bent."""
    lines = [(D.d["id"] + " " + k, D.d[k], (D.d.get("wall_from") or (None, None))[i] or D.d["from"], D.d["to"]) for D in decks.values() for i, k in enumerate(("left", "right"))]
    lines += [(D.d["id"] + " inner " + k, q[k], q["from"], q["to"]) for D in decks.values() for q in D.d.get("inner", []) for k in ("left", "right")]
    worst = (0.0, None, None)
    for name, v, a, b in lines:
        S = np.arange(a, b, PIECE)
        if len(S) > 3:
            turn = np.abs(np.diff(np.degrees(np.arctan(np.diff([float(at(v, s)) for s in S]) / PIECE))))
            worst = max(worst, (round(float(turn.max()), 2), name, float(S[1 + turn.argmax()])))
    return {"degrees": worst[0], "at": worst[1:], "allowed": 1.5}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("site"); ap.add_argument("--out"); ap.add_argument("--no-edits", action="store_true")
    ap.add_argument("--game", action="store_true", help="write into assets/city/highways, for tools/build_city.gd and scripts/city_ground.gd")
    a = ap.parse_args()
    spec = json.loads((ROOT / "tools/source/city/highways" / (a.site + ".json")).read_text())
    if not a.no_edits:
        for e in spec["edits"]:
            for d in spec["fit"]["decks"]:
                if d["id"] in e["decks"]:
                    d.update(e["set"])
    ground, out = GroundFacts(), Path(a.out) if a.out else GAME if a.game else ROOT / "captures/highway" / a.site
    levels = {}
    for level in STEP:
        levels[level], decks, axis, slips = build(spec, level, ground)
    write(out / (a.site + ".glb"), levels)
    if a.game:
        (out / (a.site + ".json")).write_text(json.dumps(plan(spec, decks, axis, slips), separators=(",", ":")) + "\n")
    res = checks(spec, decks, axis, ground, slips)
    res["sharpest_wall_bend"] = sharpest_bend(decks)
    res["triangles"] = {k: M.count() for k, M in levels.items()} | {"Near by surface": {n: sum(len(tri.get(n, ())) for tri in levels["Near"].parts.values()) for n in LOOK}}
    res["ramp_foot_lift_m"] = {k: max(v for side in D.foot for _, v in side) for k, D in decks.items() if D.foot}
    (ROOT / "captures/highway" / a.site).mkdir(parents=True, exist_ok=True)
    ((ROOT / "captures/highway" / a.site if a.game else out) / (a.site + "_checks.json")).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
