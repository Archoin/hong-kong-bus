"""The axis of an elevated road: a smooth line through a few points, in game metres. s runs along it, t to its right (y up, z south)."""
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

SITES = Path(__file__).resolve().parents[3] / "tools/source/city/highways"


class Axis:
    def __init__(self, points, ties=()):
        """ties: (number of a point, the direction in which the line must run there)."""
        p = np.asarray(points, float)
        k = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        self._c = Tied(k, p, ties) if ties else CubicSpline(k, p)
        u = np.linspace(0, k[-1], 4001)
        q = self._c(u)
        self._s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        self._u, self._q, self.length = u, q, float(self._s[-1])
        self._near, self._known = cKDTree(q), {}

    def stations(self, step):
        return [round(float(s), 3) for s in np.arange(0, self.length, step)] + [round(float(self.length), 3)]

    def frame(self, s):
        """Point, forward and right at s."""
        s = float(s)
        if s not in self._known:
            u = np.interp(s, self._s, self._u)
            d = self._c(u, 1)
            f = d / np.hypot(*d)
            self._known[s] = self._c(u), f, np.array([-f[1], f[0]])
        return self._known[s]

    def point(self, s, t):
        o, _, r = self.frame(s)
        return o + r * t

    def locate(self, xz):
        """(s, t) of game points."""
        p = np.atleast_2d(np.asarray(xz, float))
        s = self._s[self._near.query(p)[1]]
        for k in range(5):
            u = np.interp(s, self._s, self._u)
            d = self._c(u, 1)
            f, v = d / np.hypot(d[:, 0], d[:, 1])[:, None], p - self._c(u)
            if k < 4:
                s = np.clip(s + (v * f).sum(1), 0, self.length)
        return np.c_[s, v[:, 1] * f[:, 0] - v[:, 0] * f[:, 1]]


class Tied:
    """Smooth lines that meet at some of the points, each in one given direction."""

    def __init__(self, k, p, ties):
        free, ties = (2, np.zeros(2)), dict(ties)
        cuts = sorted({0, len(k) - 1} | set(ties))
        end = lambda i: (1, ties[i]) if i in ties else free
        self.parts = [CubicSpline(k[a:b + 1], p[a:b + 1], bc_type=(end(a), end(b))) for a, b in zip(cuts, cuts[1:])]
        self.k = [k[i] for i in cuts[1:-1]]

    def __call__(self, u, n=0):
        u = np.asarray(u, float)
        out = self.parts[-1](u, n)
        for k, part in reversed(list(zip(self.k, self.parts))):
            out = np.where((u < k)[..., None], part(u, n), out)
        return out


def load(site):
    return json.loads((SITES / (site + ".json")).read_text())


def tied(q):
    """The ties of a site: none, one, or a list of them."""
    e = q.get("tie", [])
    return [e] if isinstance(e, dict) else e


def site_axis(site, spec=None):
    """The axis of a site. A road that leaves another one, or runs into it, has one cross-section in common with it, the tie: there both axes stand at right angles to the same line, so decks cut apart meet without a wedge.
    "tie": {"site", "s", "t": the place on the other axis, "i": which point of this axis lies there}, or a list of them for a road from one to another."""
    q = (spec or load(site))["site"]
    p, turns = [list(v) for v in q["axis"]], []
    for e in tied(q):
        other = site_axis(e["site"])
        p[e["i"]] = other.point(e["s"], e["t"]).tolist()
        turns.append((e["i"] % len(p), other.frame(e["s"])[1]))
    return Axis(p, turns)


def ties():
    """Every shared cross-section: (site, s) and (other site, s there), and how much larger t is on the other axis."""
    out = []
    for f in sorted(SITES.glob("*.json")):
        q = load(f.stem)
        a = site_axis(f.stem, q) if tied(q["site"]) else None
        for e in tied(q["site"]):
            out.append((f.stem, float(a.locate(site_axis(e["site"]).point(e["s"], e["t"]))[0, 0]), e["site"], float(e["s"]), float(e["t"])))
    return out


def at(knots, s):
    k = np.asarray(knots, float)
    return np.interp(s, k[:, 0], k[:, 1])


_curves = {}


def curve(knots, s):
    """Heights: the natural cubic spline through the knots."""
    if isinstance(knots, np.ndarray):                         # a finished deck's knots do not change: its spline is made once
        if id(knots) not in _curves:
            _curves[id(knots)] = CubicSpline(knots[:, 0], knots[:, 1], bc_type="natural"), knots
        return _curves[id(knots)][0](np.clip(s, knots[0, 0], knots[-1, 0]))
    k = np.asarray(knots, float)
    return CubicSpline(k[:, 0], k[:, 1], bc_type="natural")(np.clip(s, k[0, 0], k[-1, 0]))


def lead(line, s, away):
    """Where a wall's line would meet the joint at s and how it runs there, read 3 to 6 m inside: a joint cut at a slant throws the last cuts off by a metre."""
    a, b = float(at(line, s + 3 * away)), float(at(line, s + 6 * away))
    slope = (b - a) / 3 * away
    return a - 3 * away * slope, slope


def bring(line, s, away, value, slope, room):
    """The line led to a given place and direction at the joint s. The difference fades out along the road, slowly enough that no cast piece turns by more than about a degree against the next one; past that the line is its own."""
    v0, k0 = lead(line, s, away)
    dv, dk = value - v0, (slope - k0) * away
    far = min(max(12.0, 32 * abs(dv) ** 0.5, 170 * abs(dk)), room)
    q = np.unique(np.r_[np.arange(0, far, 1.5), far])
    x = q / far
    own = np.where(q < 3, v0 + k0 * away * q, at(line, s + away * q))
    new = own + dv * (1 + 2 * x) * (1 - x) ** 2 + dk * far * x * (1 - x) ** 2
    near = [[round(float(s + away * a), 3), round(float(b), 3)] for a, b in zip(q, new)]
    rest = [list(k) for k in line if (k[0] - s) * away > far]
    return near + rest if away > 0 else rest + near[::-1]
