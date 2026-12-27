"""Is there room for it? What stands around a storefront, sign or ad, and whether a piece put there runs into it or is hidden by it.
Used by build_frontage.py and prototypes/street_level.py to place things, and by overlaps.py to test the finished block.

  crosses  a piece cuts through something. It is mounted on its wall, so touching does not count: it is tested 2 cm smaller all round.
  hidden   something stands in front of its face, within 4 m, seen square on (over the face: 0 to 1). A face inside a wall is hidden too.
"""
import json
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[2]
SKIN, AHEAD = 0.02, 4.0
UP = np.array([0.0, 1.0, 0.0])


def _x(a, b):
    """np.cross for rows of three, without its overhead."""
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1], a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2], a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], -1)


def shrink(T, right, n, skin=SKIN):
    """Triangles made smaller by skin on every side, along right, up and n; a flat piece moves 5 mm off its wall."""
    Q = np.stack([right, UP, n])
    L = T @ Q.T
    lo, hi = L.reshape(-1, 3).min(0), L.reshape(-1, 3).max(0)
    mid, half = (lo + hi) / 2, (hi - lo) / 2
    k = np.where(half > 2 * skin, (half - skin) / np.maximum(half, 1e-9), np.where(half > 1e-6, 0.5, 0.0))
    L = mid + (L - mid) * k
    L[..., 2] += 0.005 * (half[2] <= 1e-6)
    return L @ Q


def cross(A, T, tree=None):
    """Which pairs (triangle of A, triangle of T) cut through each other: index arrays."""
    if not len(A) or not len(T):
        return np.zeros(0, int), np.zeros(0, int)
    lo, hi = A.min(1), A.max(1)
    i, j = (tree or flat_tree(T)).query(shapely.box(lo[:, 0], lo[:, 2], hi[:, 0], hi[:, 2]))
    k = (T[j][..., 1].min(1) <= hi[i, 1]) & (T[j][..., 1].max(1) >= lo[i, 1])
    i, j = i[k], j[k]
    if not len(i):
        return i, j
    hit = np.zeros(len(i), bool)
    for P, Q in ((A[i], T[j]), (T[j], A[i])):                          # the edges of one through the face of the other
        e1, e2 = Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]
        for a in range(3):
            o, d = P[:, a], P[:, (a + 1) % 3] - P[:, a]
            h = _x(d, e2)
            det = (e1 * h).sum(1)
            ok = np.abs(det) > 1e-9
            s = o - Q[:, 0]
            inv = 1 / np.where(ok, det, 1)
            u = (s * h).sum(1) * inv
            q = _x(s, e1)
            v = (d * q).sum(1) * inv
            t = (e2 * q).sum(1) * inv
            hit |= ok & (u > 0) & (v > 0) & (u + v < 1) & (t > 0) & (t < 1)
    return i[hit], j[hit]


def flat_tree(T):
    return shapely.STRtree(shapely.box(T[..., 0].min(1), T[..., 2].min(1), T[..., 0].max(1), T[..., 2].max(1)))


class Space:
    """The triangles something is placed among, in one frame (metres). tags: what each belongs to (any integer), so that a piece can ignore its own."""

    def __init__(self, T, tags=None):
        self.T, self.tags = T, np.zeros(len(T), int) if tags is None else np.asarray(tags)
        self.tree, self.new, self.new_tags = flat_tree(T), [], []

    def add(self, T, tag=1):
        """What has been placed: the next piece keeps clear of it."""
        self.new.append(np.asarray(T, float).reshape(-1, 3, 3)), self.new_tags.append(np.full(len(self.new[-1]), tag))

    def _sets(self):
        yield self.T, self.tags, self.tree
        if self.new:
            T = np.concatenate(self.new)
            yield T, np.concatenate(self.new_tags), flat_tree(T)

    def crosses(self, A, right, n, skip=None, foot=None):
        """The tags of what the piece A (triangles) cuts through. foot: the height it stands at; paving and steps up to 0.35 m over that do not count."""
        A, out = shrink(np.asarray(A, float).reshape(-1, 3, 3), right, n), []
        for T, tags, tree in self._sets():
            _, j = cross(A, T, tree)
            if foot is not None and len(j):
                X = T[j]
                m = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
                j = j[~((X[..., 1].max(1) < foot + 0.35) & (m[:, 1] > 0.7 * np.linalg.norm(m, axis=1)))]
            out.append(tags[j])
        out = np.concatenate(out)
        return np.unique(out[~np.isin(out, np.atleast_1d(skip))]) if skip is not None else np.unique(out)

    def view(self, corner, right, n, w, h, ahead=AHEAD, skip=()):
        """Looks straight out from a face (lower left corner, its right, its normal, width, height): what is hidden, one cell per 12 cm
        (columns along the face, rows up), and [(tag of what stands there, cells)]."""
        u, y = (np.linspace(0.04, 0.96, max(3, min(48, int(x / 0.12) + 1))) * x for x in (w, h))
        P = ((corner + right * u[:, None])[:, None] + UP * y[None, :, None] + n * 1e-3).reshape(-1, 3)
        far = np.concatenate([P, P + n * ahead])
        box = shapely.box(*far[:, [0, 2]].min(0), *far[:, [0, 2]].max(0))
        hit, who = np.zeros(len(P), bool), []
        for T, tags, tree in self._sets():
            j = tree.query(box)
            j = j[~np.isin(tags[j], np.atleast_1d(skip))] if np.size(skip) else j
            X = T[j]
            k = (X[..., 1].max(1) > far[:, 1].min()) & (X[..., 1].min(1) < far[:, 1].max())
            X, g = X[k], tags[j][k]
            if not len(X):
                continue
            e1, e2 = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]
            q = _x(np.broadcast_to(n, e2.shape), e2)
            det = (e1 * q).sum(1)
            ok = np.abs(det) > 1e-9
            X, g, e1, e2, q, det = X[ok], g[ok], e1[ok], e2[ok], q[ok], det[ok]
            s = P[None] - X[:, None, 0]                                 # triangles x points
            a = (s @ q[:, :, None])[..., 0] / det[:, None]
            c = _x(s, np.broadcast_to(e1[:, None], s.shape))
            b, t = c @ n / det[:, None], (c @ e2[:, :, None])[..., 0] / det[:, None]
            on = (a >= 0) & (b >= 0) & (a + b <= 1) & (t > 0) & (t < ahead)
            hit |= on.any(0)
            who += [(int(t_), int(m)) for t_, m in zip(g, on.sum(1)) if m]
        return hit.reshape(len(u), len(y)), who

    def hidden(self, corner, right, n, w, h, ahead=AHEAD, skip=()):
        """The part of a face that something stands in front of (0 to 1), and what."""
        hit, who = self.view(corner, right, n, w, h, ahead, skip)
        return float(hit.mean()), who

    def open_run(self, corner, right, n, w, h, ahead=AHEAD, skip=()):
        """(from, to) along a face: its longest stretch with nothing in front, such as the gap between two pillars. None if there is none."""
        hit, _ = self.view(corner, right, n, w, h, ahead, skip)
        free = np.r_[False, hit.mean(1) < 0.12, False].astype(int)
        runs = list(zip(np.where(np.diff(free) == 1)[0], np.where(np.diff(free) == -1)[0]))
        if not runs:
            return None
        a, b = max(runs, key=lambda r: r[1] - r[0])
        u = np.linspace(0.04, 0.96, len(hit)) * w
        return 0.0 if a == 0 else float((u[a - 1] + u[a]) / 2 + 0.16), w if b == len(hit) else float((u[b - 1] + u[b]) / 2 - 0.16)


def box(o, right, n, u, v, w):
    """The twelve triangles of a box: o: a point of the front at foot height; u, v, w: (from, to) along right, up and out."""
    K = np.array([o + right * a + UP * b + n * c for c in w for b in v for a in u])
    q = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
    return K[np.array([t for a, b, c, d in q for t in ((a, b, c), (a, c, d))])]


def surroundings(block, tris, centre):
    """What stands round a block, in the block's own frame: its walls as the game shows them from close by (assets/city/near, else the shell), and
    the walls of the blocks beside it. tris: reads the triangles of a model by its path, without "TODO: ..." panels."""
    x, z = (int(v) for v in block.split("_")[1:])
    near = ROOT / f"assets/city/near/{block}.glb"
    out = [tris(near if near.exists() else ROOT / f"assets/city/blocks/{block}.glb")]
    for e in json.loads((ROOT / "assets/city/city_index.json").read_text())["blocks"]:
        a, b = (int(v) for v in e["name"].split("_")[1:3]) if e["name"].count("_") == 2 else (99, 99)
        if max(abs(a - x), abs(b - z)) == 1:
            T = tris(ROOT / f"assets/city/blocks/{e['name']}.glb") + np.array(e["center"], float) - centre
            c = T.mean(1)
            m = shapely.box(*(out[0][..., [0, 2]].reshape(-1, 2).min(0) - 6), *(out[0][..., [0, 2]].reshape(-1, 2).max(0) + 6)).bounds
            out.append(T[(c[:, 0] > m[0]) & (c[:, 0] < m[2]) & (c[:, 2] > m[1]) & (c[:, 2] < m[3])])
    return out[0], np.concatenate(out[1:]) if len(out) > 1 else np.zeros((0, 3, 3))
