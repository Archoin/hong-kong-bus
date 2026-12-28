"""The axis of an elevated road: a smooth line through a few points, in game metres. s runs along it, t to its right (y up, z south)."""
import numpy as np
from scipy.interpolate import CubicSpline


class Axis:
    def __init__(self, points):
        p = np.asarray(points, float)
        k = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        self._c = CubicSpline(k, p)
        u = np.linspace(0, k[-1], 4001)
        q = self._c(u)
        self._s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        self._u, self._q, self.length = u, q, self._s[-1]

    def stations(self, step):
        return [round(float(s), 3) for s in np.arange(0, self.length, step)] + [round(float(self.length), 3)]

    def frame(self, s):
        """Point, forward and right at s."""
        u = np.interp(s, self._s, self._u)
        d = self._c(u, 1)
        f = d / np.hypot(*d)
        return self._c(u), f, np.array([-f[1], f[0]])

    def point(self, s, t):
        o, _, r = self.frame(s)
        return o + r * t

    def locate(self, xz):
        """(s, t) of game points."""
        out = []
        for p in np.atleast_2d(xz):
            s = self._s[int(((self._q - p) ** 2).sum(1).argmin())]
            for _ in range(4):
                o, f, _ = self.frame(s)
                s = float(np.clip(s + (p - o) @ f, 0, self.length))
            o, _, r = self.frame(s)
            out.append((s, float((p - o) @ r)))
        return np.array(out)


def at(knots, s):
    k = np.asarray(knots, float)
    return np.interp(s, k[:, 0], k[:, 1])


def curve(knots, s):
    """Heights: the natural cubic spline through the knots."""
    k = np.asarray(knots, float)
    return CubicSpline(k[:, 0], k[:, 1], bc_type="natural")(np.clip(s, k[0, 0], k[-1, 0]))
